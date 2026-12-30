#!/usr/bin/env python3
"""
Slack kanallarındaki TÜM mesajları (thread yanıtları dahil) kanal başına ayrı
Excel dosyasına aktarır. Dosya adı = kanal ID (örn. C0123ABCD.xlsx).

Kurulum:
    pip install requests pandas openpyxl

Kullanım:
    # Windows PowerShell
    $env:SLACK_TOKEN = "xoxb-..."      # veya xoxp-... (user token)
    python slack/export_slack_channels.py

    # Linux / macOS
    export SLACK_TOKEN="xoxb-..."
    python slack/export_slack_channels.py

    # Kanal ID'lerini koda yazmak yerine komut satırından da verebilirsin:
    python slack/export_slack_channels.py C0AAAA C0BBBB C0CCCC

Gereken scope'lar (api.slack.com/apps > OAuth & Permissions):
    Bot token (xoxb)  : channels:history  groups:history  channels:read  groups:read  users:read
                        (DM/grup DM de çekeceksen: im:history  mpim:history  im:read  mpim:read)
    User token (xoxp) : aynı isimler, "User Token Scopes" altına eklenir.
  - Bot token kullanıyorsan botu her kanala /invite @botadi ile eklemen gerekir.
    Özel (private) kanallarda bu zorunludur; bot üye değilse "not_in_channel" döner.
  - User token kullanıyorsan senin üye olduğun tüm kanallar invite'sız çekilir.
  - Scope ekledikten sonra "Reinstall to Workspace" yapmayı unutma.

Excel düzeni:
    Her ana mesajın hemen altında, o mesaja yazılan thread yanıtları girintili ve
    gri zeminli satırlar olarak gelir. "Tür" sütunu "Mesaj" / "Thread yanıtı" der.
    "Thread ID" sütunu, yanıtın hangi ana mesaja ait olduğunu (ana mesajın ts'i) gösterir.
"""

import os
import re
import sys
import time
from datetime import datetime

import requests
import pandas as pd
from openpyxl.styles import Alignment, Font, PatternFill

# ---------------------------------------------------------------------------
# AYARLAR
# ---------------------------------------------------------------------------
SLACK_TOKEN = os.environ.get("SLACK_TOKEN", "").strip()

# Buraya 8 kanalın ID'sini yaz (Slack'te kanala sağ tık > "View channel details"
# > en altta "Channel ID"). Komut satırından ID verilirse bu liste yok sayılır.
CHANNEL_IDS = [
    "C0XXXXXXXX1",
    "C0XXXXXXXX2",
    "C0XXXXXXXX3",
    "C0XXXXXXXX4",
    "C0XXXXXXXX5",
    "C0XXXXXXXX6",
    "C0XXXXXXXX7",
    "C0XXXXXXXX8",
]

OUT_DIR = os.environ.get("SLACK_EXPORT_DIR", "slack_export")   # Excel'lerin yazılacağı klasör
SKIP_JOIN_LEAVE = True          # "X kanala katıldı / ayrıldı" sistem mesajlarını atla
PAGE_SIZE = 200                 # Slack'in izin verdiği max 1000, 200 güvenli
LOCAL_TZ = None                 # None = bilgisayarın saat dilimi. Örn: "Europe/Istanbul"

API = "https://slack.com/api/"
session = requests.Session()
session.headers["Authorization"] = f"Bearer {SLACK_TOKEN}"

# Slack hata kodlarının Türkçe açıklaması
ERROR_HELP = {
    "not_in_channel":  "Bot bu kanala üye değil. Kanalda /invite @botadi yaz.",
    "channel_not_found": "Kanal ID yanlış ya da token bu workspace'e ait değil.",
    "missing_scope":   "Token'da gerekli scope yok (channels:history / groups:history / users:read). Scope ekleyip Reinstall yap.",
    "invalid_auth":    "Token geçersiz veya süresi dolmuş.",
    "not_authed":      "Token gönderilmedi. SLACK_TOKEN ortam değişkenini ayarla.",
    "account_inactive": "Token'ın sahibi app/kullanıcı devre dışı.",
    "token_revoked":   "Token iptal edilmiş; app'i yeniden kur.",
}


# ---------------------------------------------------------------------------
# YARDIMCILAR
# ---------------------------------------------------------------------------
def slack_get(method: str, **params) -> dict:
    """Slack Web API çağrısı. 429 (rate limit) gelirse Retry-After kadar bekleyip tekrar dener."""
    url = API + method
    for attempt in range(10):
        try:
            resp = session.get(url, params=params, timeout=60)
        except requests.RequestException as exc:
            wait = 2 ** attempt
            print(f"    ! ağ hatası ({exc}), {wait}s sonra tekrar", flush=True)
            time.sleep(wait)
            continue

        if resp.status_code == 429:
            wait = int(resp.headers.get("Retry-After", "30"))
            print(f"    ! rate limit, {wait}s bekleniyor...", flush=True)
            time.sleep(wait + 1)
            continue

        data = resp.json()
        if not data.get("ok"):
            err = data.get("error", "bilinmeyen_hata")
            if err in ("ratelimited", "internal_error", "service_unavailable"):
                time.sleep(5 * (attempt + 1))
                continue
            help_text = ERROR_HELP.get(err, "")
            raise RuntimeError(f"{method} -> {err}. {help_text}".strip())
        return data
    raise RuntimeError(f"{method}: 10 denemede başarılı olunamadı.")


def ts_to_datetime(ts: str) -> datetime:
    dt = datetime.fromtimestamp(float(ts))
    if LOCAL_TZ:
        from zoneinfo import ZoneInfo
        dt = datetime.fromtimestamp(float(ts), tz=ZoneInfo(LOCAL_TZ)).replace(tzinfo=None)
    return dt


def load_users() -> dict:
    """users.list -> {user_id: görünen isim}. Deaktif kullanıcılar da dahil (eski mesajlar için)."""
    users = {}
    cursor = None
    while True:
        params = {"limit": 200}
        if cursor:
            params["cursor"] = cursor
        data = slack_get("users.list", **params)
        for u in data.get("members", []):
            profile = u.get("profile", {}) or {}
            name = (
                profile.get("real_name")
                or u.get("real_name")
                or profile.get("display_name")
                or u.get("name")
                or u["id"]
            )
            if u.get("deleted"):
                name += " (ayrılmış)"
            users[u["id"]] = name
        cursor = (data.get("response_metadata") or {}).get("next_cursor") or None
        if not cursor:
            break
    return users


_user_cache: dict = {}


def user_name(user_id: str) -> str:
    """Haritada yoksa (Slack Connect / başka workspace) users.info ile tek tek dener."""
    if not user_id:
        return ""
    if user_id in _user_cache:
        return _user_cache[user_id]
    try:
        info = slack_get("users.info", user=user_id)["user"]
        profile = info.get("profile", {}) or {}
        name = profile.get("real_name") or info.get("real_name") or info.get("name") or user_id
    except RuntimeError:
        name = user_id
    _user_cache[user_id] = name
    return name


def sender_of(msg: dict) -> str:
    """Mesajı kimin attığını döndürür (kullanıcı, bot veya webhook)."""
    if msg.get("user"):
        return user_name(msg["user"])
    bp = msg.get("bot_profile") or {}
    if bp.get("name"):
        return f"{bp['name']} (bot)"
    if msg.get("username"):
        return f"{msg['username']} (bot)"
    if msg.get("bot_id"):
        return f"{msg['bot_id']} (bot)"
    return ""


_MENTION_RE = re.compile(r"<@([UW][A-Z0-9]+)(?:\|[^>]*)?>")
_CHANNEL_RE = re.compile(r"<#([CG][A-Z0-9]+)\|([^>]*)>")
_LINK_RE = re.compile(r"<((?:https?|mailto):[^>|]+)\|([^>]*)>")
_BARE_LINK_RE = re.compile(r"<((?:https?|mailto):[^>|]+)>")
_SPECIAL_RE = re.compile(r"<!(channel|here|everyone)(?:\|[^>]*)?>")
_SUBTEAM_RE = re.compile(r"<!subteam\^[A-Z0-9]+\|@?([^>]*)>")


def clean_text(text: str) -> str:
    """Slack'in <@U123>, <#C123|genel>, <http://x|etiket> biçimlerini okunur hale getirir."""
    if not text:
        return ""
    text = _MENTION_RE.sub(lambda m: "@" + user_name(m.group(1)), text)
    text = _CHANNEL_RE.sub(lambda m: "#" + (m.group(2) or m.group(1)), text)
    text = _LINK_RE.sub(lambda m: f"{m.group(2)} ({m.group(1)})", text)
    text = _BARE_LINK_RE.sub(lambda m: m.group(1), text)
    text = _SPECIAL_RE.sub(lambda m: "@" + m.group(1), text)
    text = _SUBTEAM_RE.sub(lambda m: "@" + m.group(1), text)
    return (
        text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
    )


def message_text(msg: dict) -> str:
    """Metin boşsa (sadece dosya / attachment paylaşımı vb.) yine de anlamlı bir şey döndür."""
    text = clean_text(msg.get("text", ""))
    extras = []
    for att in msg.get("attachments", []) or []:
        piece = att.get("text") or att.get("fallback") or att.get("title") or ""
        if piece:
            extras.append(clean_text(piece))
    if extras:
        text = (text + "\n" if text else "") + "\n".join(extras)
    return text


def files_of(msg: dict) -> str:
    out = []
    for f in msg.get("files", []) or []:
        name = f.get("name") or f.get("title") or f.get("id", "")
        link = f.get("url_private") or f.get("permalink") or ""
        out.append(f"{name} ({link})" if link else name)
    return "\n".join(out)


def reactions_of(msg: dict) -> str:
    return ", ".join(
        f":{r['name']}: x{r.get('count', 0)}" for r in (msg.get("reactions") or [])
    )


# ---------------------------------------------------------------------------
# VERİ ÇEKME
# ---------------------------------------------------------------------------
def fetch_history(channel_id: str) -> list:
    """Kanaldaki TÜM ana mesajları (tarih sınırı yok) eskiden yeniye döndürür."""
    messages = []
    cursor = None
    page = 0
    while True:
        params = {"channel": channel_id, "limit": PAGE_SIZE}
        if cursor:
            params["cursor"] = cursor
        data = slack_get("conversations.history", **params)
        batch = data.get("messages", [])
        messages.extend(batch)
        page += 1
        print(f"    sayfa {page}: {len(batch)} mesaj (toplam {len(messages)})", flush=True)
        cursor = (data.get("response_metadata") or {}).get("next_cursor") or None
        if not cursor or not data.get("has_more", False):
            break
    messages.sort(key=lambda m: float(m["ts"]))
    return messages


def fetch_replies(channel_id: str, thread_ts: str) -> list:
    """Bir thread'in yanıtlarını (ana mesaj hariç) eskiden yeniye döndürür."""
    replies = []
    cursor = None
    while True:
        params = {"channel": channel_id, "ts": thread_ts, "limit": PAGE_SIZE}
        if cursor:
            params["cursor"] = cursor
        data = slack_get("conversations.replies", **params)
        for m in data.get("messages", []):
            if m.get("ts") != thread_ts:          # ilk eleman ana mesajın kendisi
                replies.append(m)
        cursor = (data.get("response_metadata") or {}).get("next_cursor") or None
        if not cursor or not data.get("has_more", False):
            break
    replies.sort(key=lambda m: float(m["ts"]))
    return replies


def is_join_leave(msg: dict) -> bool:
    return msg.get("subtype") in (
        "channel_join", "channel_leave", "group_join", "group_leave",
        "channel_purpose", "channel_topic", "channel_name", "channel_archive",
        "channel_unarchive", "bot_add", "bot_remove",
    )


def build_rows(channel_id: str, channel_name: str) -> list:
    rows = []
    history = fetch_history(channel_id)
    thread_parents = [m for m in history if m.get("reply_count", 0) > 0]
    print(f"    {len(history)} ana mesaj, {len(thread_parents)} thread bulundu", flush=True)

    thread_no = 0
    for idx, msg in enumerate(history, 1):
        if SKIP_JOIN_LEAVE and is_join_leave(msg):
            continue
        is_parent = msg.get("reply_count", 0) > 0
        if is_parent:
            thread_no += 1

        rows.append({
            "Sıra": len(rows) + 1,
            "Kanal ID": channel_id,
            "Kanal": channel_name,
            "Tarih": ts_to_datetime(msg["ts"]),
            "Gönderen": sender_of(msg),
            "Tür": "Mesaj",
            "Mesaj": message_text(msg),
            "Thread No": thread_no if is_parent else "",
            "Yanıt Sayısı": msg.get("reply_count", 0) if is_parent else "",
            "Reaksiyonlar": reactions_of(msg),
            "Dosyalar": files_of(msg),
            "Thread ID": msg["ts"] if is_parent else "",
            "Mesaj ts": msg["ts"],
        })

        if is_parent:
            replies = fetch_replies(channel_id, msg["ts"])
            for r in replies:
                rows.append({
                    "Sıra": len(rows) + 1,
                    "Kanal ID": channel_id,
                    "Kanal": channel_name,
                    "Tarih": ts_to_datetime(r["ts"]),
                    "Gönderen": sender_of(r),
                    "Tür": "Thread yanıtı",
                    "Mesaj": "    ↳ " + message_text(r).replace("\n", "\n       "),
                    "Thread No": thread_no,
                    "Yanıt Sayısı": "",
                    "Reaksiyonlar": reactions_of(r),
                    "Dosyalar": files_of(r),
                    "Thread ID": msg["ts"],
                    "Mesaj ts": r["ts"],
                })
            if idx % 20 == 0 or len(replies) > 50:
                print(f"    thread {thread_no}/{len(thread_parents)} işlendi ({len(replies)} yanıt)", flush=True)
    return rows


# ---------------------------------------------------------------------------
# EXCEL
# ---------------------------------------------------------------------------
def write_excel(rows: list, path: str, channel_name: str):
    columns = ["Sıra", "Kanal ID", "Kanal", "Tarih", "Gönderen", "Tür", "Mesaj",
               "Thread No", "Yanıt Sayısı", "Reaksiyonlar", "Dosyalar", "Thread ID", "Mesaj ts"]
    df = pd.DataFrame(rows, columns=columns)

    # Excel hücre sınırı 32767 karakter
    for col in ("Mesaj", "Dosyalar", "Reaksiyonlar"):
        df[col] = df[col].astype(str).str.slice(0, 32000)

    sheet = re.sub(r"[\[\]\*\?/\\:]", "_", channel_name)[:31] or "Mesajlar"
    with pd.ExcelWriter(path, engine="openpyxl", datetime_format="yyyy-mm-dd hh:mm:ss") as xw:
        df.to_excel(xw, sheet_name=sheet, index=False)
        ws = xw.sheets[sheet]

        widths = {"A": 7, "B": 14, "C": 20, "D": 19, "E": 24, "F": 14, "G": 90,
                  "H": 10, "I": 12, "J": 22, "K": 40, "L": 18, "M": 18}
        for col_letter, w in widths.items():
            ws.column_dimensions[col_letter].width = w

        header_fill = PatternFill("solid", fgColor="1F4E78")
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(vertical="center", horizontal="center", wrap_text=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions

        reply_fill = PatternFill("solid", fgColor="EDEDED")
        parent_font = Font(bold=True)
        type_col = columns.index("Tür") + 1
        msg_col = columns.index("Mesaj") + 1
        replies_col = columns.index("Yanıt Sayısı") + 1
        for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
            kind = row[type_col - 1].value
            for cell in row:
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if kind == "Thread yanıtı":
                    cell.fill = reply_fill
            if kind == "Mesaj" and row[replies_col - 1].value not in ("", None):
                row[msg_col - 1].font = parent_font   # thread başlatan mesaj kalın
            if kind == "Thread yanıtı":
                row[msg_col - 1].alignment = Alignment(vertical="top", wrap_text=True, indent=2)


# ---------------------------------------------------------------------------
# ANA AKIŞ
# ---------------------------------------------------------------------------
def main():
    if not SLACK_TOKEN:
        sys.exit('SLACK_TOKEN yok. Önce:  $env:SLACK_TOKEN = "xoxb-..."  (PowerShell)  veya  export SLACK_TOKEN=...')

    channel_ids = [a.strip() for a in sys.argv[1:] if a.strip()] or CHANNEL_IDS
    channel_ids = [c for c in channel_ids if not c.startswith("C0XXXXXXXX")]
    if not channel_ids:
        sys.exit("Kanal ID girilmedi. CHANNEL_IDS listesini doldur veya argüman olarak ver.")

    who = slack_get("auth.test")
    print(f"Workspace: {who.get('team')}  |  Token sahibi: {who.get('user')}  |  {len(channel_ids)} kanal")

    print("Kullanıcı listesi çekiliyor...", flush=True)
    try:
        _user_cache.update(load_users())
        print(f"  {len(_user_cache)} kullanıcı yüklendi")
    except RuntimeError as exc:
        print(f"  ! users.list alınamadı ({exc}); isimler users.info ile tek tek çözülecek")

    os.makedirs(OUT_DIR, exist_ok=True)
    summary = []
    for cid in channel_ids:
        print(f"\n[{cid}] çekiliyor...", flush=True)
        try:
            info = slack_get("conversations.info", channel=cid)["channel"]
            cname = info.get("name") or cid
        except RuntimeError as exc:
            print(f"  ! conversations.info: {exc}")
            cname = cid

        try:
            rows = build_rows(cid, cname)
        except RuntimeError as exc:
            print(f"  !! HATA: {exc}")
            summary.append((cid, cname, "HATA: " + str(exc)))
            continue

        path = os.path.join(OUT_DIR, f"{cid}.xlsx")
        write_excel(rows, path, cname)
        n_reply = sum(1 for r in rows if r["Tür"] == "Thread yanıtı")
        print(f"  -> {path}  ({len(rows) - n_reply} mesaj + {n_reply} thread yanıtı)")
        summary.append((cid, cname, f"{len(rows) - n_reply} mesaj, {n_reply} yanıt"))

    print("\n=== ÖZET ===")
    for cid, cname, result in summary:
        print(f"  {cid:<14} #{cname:<25} {result}")


if __name__ == "__main__":
    main()
