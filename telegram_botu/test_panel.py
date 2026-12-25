"""Web paneli otomatik testleri: kimlik dogrulama, CSRF, hiz siniri, ayar kaydi, gonderim.

Calistirma: python3 test_panel.py  (bot.py ile ayni klasorde; Telegram'a baglanmaz)
"""
from datetime import datetime, timedelta
import asyncio
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import re
import threading
import time
import urllib.parse
from types import SimpleNamespace

import bot
import web_panel


class FakeTgBot:
    """Telegram Bot API'sini taklit eder; cagrilari kaydeder."""

    def __init__(self):
        self.calls = []

    async def get_me(self):
        return SimpleNamespace(username="test_bot", first_name="Test Bot", id=1)

    async def send_message(self, **kw):
        self.calls.append(("message", kw)); return SimpleNamespace(message_id=1)

    async def send_photo(self, **kw):
        self.calls.append(("photo", kw)); return SimpleNamespace(photo=[SimpleNamespace(file_id="FILE123")])

    async def send_video(self, **kw):
        self.calls.append(("video", kw)); return SimpleNamespace(video=SimpleNamespace(file_id="VID123"))

    async def get_my_commands(self, **kw):
        return [SimpleNamespace(command="start")]

    async def get_my_name(self, **kw):
        return SimpleNamespace(name="Test Bot")

    def __getattr__(self, name):
        async def _generic(*a, **kw):
            self.calls.append((name, kw)); return True
        return _generic


class FakeAIHandler(BaseHTTPRequestHandler):
    """OpenAI uyumlu /chat/completions ve /models taklidi + webhook alicisi."""
    istekler = []
    webhooks = []

    def log_message(self, *a):
        pass

    def _json(self, code, data):
        body = json.dumps(data).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)

    def do_GET(self):
        if self.path.endswith("/models"):
            if self.headers.get("Authorization") != "Bearer sk-test-123":
                return self._json(401, {"error": "bad key"})
            return self._json(200, {"data": [{"id": "test-model"}]})
        self._json(404, {})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0") or 0)
        body = json.loads(self.rfile.read(n) or b"{}")
        if self.path.startswith("/hook"):
            FakeAIHandler.webhooks.append((dict(self.headers), body))
            return self._json(200, {"alindi": True})
        if self.headers.get("Authorization") != "Bearer sk-test-123":
            return self._json(401, {"error": {"message": "Incorrect API key"}})
        FakeAIHandler.istekler.append(body)
        soru = body["messages"][-1]["content"]
        return self._json(200, {"choices": [{"message": {"role": "assistant", "content": f"Sahte cevap: {soru[:40]}"}}],
                                "model": body.get("model")})


class Client:
    def __init__(self, port):
        self.port = port
        self.cookie = ""

    def req(self, method, path, data=None, headers=None, raw=None, ctype=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        h = {"Host": f"127.0.0.1:{self.port}", "User-Agent": "test-agent"}
        if self.cookie:
            h["Cookie"] = self.cookie
        body = None
        if data is not None:
            body = urllib.parse.urlencode(data, doseq=True).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
            h["Origin"] = f"http://127.0.0.1:{self.port}"
            h["Sec-Fetch-Site"] = "same-origin"
        if raw is not None:
            body = raw
            h["Content-Type"] = ctype
            h["Origin"] = f"http://127.0.0.1:{self.port}"
        h.update(headers or {})
        conn.request(method, path, body=body, headers=h)
        r = conn.getresponse()
        text = r.read().decode("utf-8", "replace")
        sc = r.getheader("Set-Cookie")
        if sc:
            self.cookie = sc.split(";")[0]
        hdrs = {k.lower(): v for k, v in r.getheaders()}
        conn.close()
        return r.status, text, hdrs

    def csrf(self, html):
        m = re.search(r'name="csrf" value="([^"]+)"', html)
        return m.group(1) if m else ""


def main():
    # Test ortami: 2FA kapali, bilinen parola, rastgele port
    PW = "Test-Parola-123456"
    bot.config.update({"PANEL_ENABLED": "1", "PANEL_HOST": "127.0.0.1", "PANEL_PORT": "0",
                       "PANEL_USER": "admin", "PANEL_PASSWORD_HASH": web_panel.make_password_hash(PW, 200_000),
                       "PANEL_SESSION_MINUTES": "30"})
    bot.ADMIN_IDS[:] = [777001]
    bot.db.set_setting("panel_password_hash", "")
    fake = FakeTgBot()
    app = SimpleNamespace(bot=fake)
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    panel = web_panel.Panel(bot, app, loop)
    panel.port = 0
    server = panel.make_server()
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
    c = Client(port)

    # 1) Giris yapilmadan korumali sayfa -> login'e yonlendirme; guvenlik basliklari
    st, body, h = c.req("GET", "/")
    assert st == 303 and h["location"].startswith("/login"), (st, h)
    assert "content-security-policy" in h and "frame-ancestors 'none'" in h["content-security-policy"]
    assert h.get("x-frame-options") == "DENY" and h.get("x-content-type-options") == "nosniff"
    assert "server" not in h or h["server"] == "Panel"
    st, body, h = c.req("GET", "/static/panel.css")
    assert st == 200 and "text/css" in h["content-type"]
    st, body, h = c.req("GET", "/static/../bot.py")
    assert st in (404, 400), st

    # 2) POST oturumsuz -> 401
    st, body, h = c.req("POST", "/ayarlar", {"x": "1"})
    assert st == 401, st

    # 3) Hatali parola -> 200 login formu, hata mesaji; 5 denemede kilit
    for i in range(5):
        st, body, h = c.req("POST", "/login", {"kullanici": "admin", "parola": "yanlis" + str(i), "sonraki": "/"})
        assert st == 200 and ("hatalı" in body or "kilitli" in body.lower()), (st, body[:200])
    st, body, h = c.req("POST", "/login", {"kullanici": "admin", "parola": PW, "sonraki": "/"})
    assert st == 200 and "kilitli" in body.lower(), "kilit calismadi"
    panel.login_limit_ip.reset("127.0.0.1"); panel.login_limit_user.reset("admin")
    ev = bot.db.exe("SELECT COUNT(*) c FROM security_events WHERE event_type='panel_login_basarisiz'")[0]["c"]
    assert ev >= 5, ev

    # 4) Dogru parola -> cerez + yonlendirme
    st, body, h = c.req("POST", "/login", {"kullanici": "admin", "parola": PW, "sonraki": "/menu"})
    assert st == 303 and h["location"] == "/menu", (st, h)
    assert "HttpOnly" in h["set-cookie"] and "SameSite=Strict" in h["set-cookie"]
    st, body, h = c.req("GET", "/")
    assert st == 200 and "Hızlı işlemler" in body
    csrf = c.csrf(body)
    assert csrf

    # 5) CSRF: belirtec yok -> 403; capraz kaynak -> 403
    st, body, h = c.req("POST", "/ayarlar", {"giris_link": "https://x.com"})
    assert st == 403, st
    st, body, h = c.req("POST", "/ayarlar", {"csrf": csrf, "giris_link": "https://x.com"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert st == 403, st

    # 6) Ayar kaydi: gecerli link kaydedilir, gecersiz reddedilir
    st, body, h = c.req("POST", "/ayarlar", {"csrf": csrf, "giris_link": "https://site.example/giris",
                                              "register_link": "https://site.example/kayit", "giris_btn_text": "<b>Giriş</b>"})
    assert st == 303, (st, body[:200])
    assert bot.db.get_setting("giris_link") == "https://site.example/giris"
    assert bot.db.get_setting("giris_btn_text") == "&lt;b&gt;Giriş&lt;/b&gt;", bot.db.get_setting("giris_btn_text")
    st, body, h = c.req("POST", "/ayarlar", {"csrf": csrf, "giris_link": "javascript:alert(1)"})
    st2, body2, _ = c.req("GET", "/ayarlar")
    assert "Gecersiz link" in body2 or "https://" in body2
    assert bot.db.get_setting("giris_link") == "https://site.example/giris"

    # 7) Menu kaydi: alt klavye + komutlar + ana menu duzeni; bot bunlari canli okur
    layout = json.dumps([[{"id": "giris", "label": "🏠 Giriş Yap"}, {"id": "destek", "label": "💬 Destek"}], [{"id": "bonus", "label": ""}]])
    st, body, h = c.req("POST", "/menu", {"csrf": csrf, "menu_button_mode": "play", "menu_button_text": "🎮 OYNA",
                                           "play_link": "https://site.example/app",
                                           "reply_menu_buttons": "🏠 Siteye Giriş|🤴 Profil,💬 Canlı Destek",
                                           "reply_menu_prompt": "Menü hazır",
                                           "user_commands": "start:🚀 Başla, profil:🤴 Profilim, destek:💬 Destek",
                                           "main_menu_title": "MENÜ", "main_menu_text": "Seç", "main_menu_layout": layout})
    assert st == 303, (st, body[:300])
    kb = bot._build_reply_menu()
    assert [len(r) for r in kb.keyboard] == [2, 1] and kb.keyboard[0][1].text == "🤴 Profil"
    # Alt klavye davranisi: varsayilan katlanir (one_time), acik = kalici, kapali = klavye yok
    assert bot._reply_menu_mode() == "katlanir" and kb.one_time_keyboard is True and not kb.is_persistent
    bot.db.set_setting("reply_menu_mode", "acik")
    kb2 = bot._build_reply_menu(); assert kb2.is_persistent is True and not kb2.one_time_keyboard
    bot.db.set_setting("reply_menu_mode", "kapali"); assert bot._build_reply_menu() is None
    bot.db.set_setting("reply_menu_mode", "katlanir")
    st, body, h = c.req("GET", "/menu"); assert 'id="replyMenuMode"' in body and "Katlanır" in body
    st, body, h = c.req("POST", "/menu", {"csrf": csrf, "menu_button_mode": "play", "menu_button_text": "🎮 OYNA",
                                           "reply_menu_buttons": "🏠 Siteye Giriş|🤴 Profil,💬 Canlı Destek", "reply_menu_prompt": "Menü hazır",
                                           "reply_menu_mode": "yanlis", "user_commands": "start:🚀 Başla", "main_menu_title": "MENÜ", "main_menu_text": "Seç", "main_menu_layout": layout})
    assert bot.db.get_setting("reply_menu_mode") == "katlanir"   # gecersiz deger kaydedilmez
    cmds = bot._parse_user_commands()
    assert [x.command for x in cmds] == ["start", "profil", "destek"], [x.command for x in cmds]
    assert bot._menu_button_mode() == "play"
    original_db_get = bot.db.get_setting
    mm = bot.build_main_menu().inline_keyboard
    assert mm[0][0].text == "🏠 Giriş Yap" and mm[0][1].text == "💬 Destek" and mm[1][0].text == bot.CAMPAIGN_CATEGORIES["bonus"], [[b.text for b in r] for r in mm]
    assert any(call[0] == "set_chat_menu_button" for call in fake.calls), "play butonu uygulanmadi"
    # taninmayan buton uyarisi
    st, body, h = c.req("POST", "/menu", {"csrf": csrf, "menu_button_mode": "menu", "menu_button_text": "x", "play_link": "",
                                           "reply_menu_buttons": "Bilinmeyen Tus", "reply_menu_prompt": "", "user_commands": "",
                                           "main_menu_title": "", "main_menu_text": "", "main_menu_layout": ""})
    st, body, h = c.req("GET", "/menu")
    assert "taninmayacak" in body, "uyari yok"
    assert bot.main_menu_layout()[0][0]["id"] == "giris"  # bos duzen -> varsayilan
    # varsayilana don
    st, body, h = c.req("POST", "/menu", {"csrf": csrf, "varsayilan": "1"})
    assert bot._menu_button_mode() == bot.MENU_BUTTON_MODE

    # 8) Acilis ekrani kaydi + Telegram'a uygula (sahte bot)
    st, body, h = c.req("POST", "/acilis", {"csrf": csrf, "bot_name": "Kampanya Botu", "bot_short_description": "Kısa",
                                             "bot_description": "Uzun <açıklama>", "welcome_text": "Merhaba {name}\nHoş geldin",
                                             "register_link": "https://site.example/kayit", "giris_link": "https://site.example/giris",
                                             "channel_link": "https://t.me/kanal", "channel_text": "Kanal", "campaign_title": "Günün",
                                             "promo_caption": "Aktif et", "campaign_code": "BONUS50", "campaign_code_style": "spoiler",
                                             "bonus_link": "https://site.example/bonus", "bonus_btn_text": "Aktif Et",
                                             "site_id_on_start": "1", "site_id_prompt": "Site ID gir", "uygula": "1"})
    assert st == 303, (st, body[:300])
    assert bot._flag("site_id_on_start", False) is True
    assert bot.db.get_setting("welcome_text") == "Merhaba {name}\nHoş geldin"
    assert bot.db.get_setting("bot_description") == "Uzun <açıklama>"  # profil alani duz metin
    assert bot.db.get_setting("campaign_code") == "BONUS50"
    assert any(call[0] == "set_my_name" for call in fake.calls) and any(call[0] == "set_my_description" for call in fake.calls)
    st, body, h = c.req("GET", "/acilis")
    assert st == 200 and 'id="previewState"' in body and "Kampanya Botu" in body
    # gecersiz kod reddi
    st, body, h = c.req("POST", "/acilis", {"csrf": csrf, "giris_link": "https://site.example/giris", "campaign_code": "KÖTÜ KOD"})
    assert bot.db.get_setting("campaign_code") == "BONUS50"

    # 9) Bildirim: test gonderimi (yoneticiye), sablon, zamanlama, dogrulamalar
    bot.db.add_user(777001, "admin", "Admin", "", "tr")
    bot.db.add_user(5001, "uye1", "Uye", "", "tr")
    fake.calls.clear()
    st, body, h = c.req("POST", "/bildirim/gonder", {"csrf": csrf, "baslik": "Deneme", "metin": "**Kalın** [[TIKLA|https://x.com]]",
                                                      "kodlar": "KOD1\nKOD2", "kod_stili": "copy", "btn1_text": "Git", "btn1_url": "https://x.com",
                                                      "hedef": "all", "eylem": "test"})
    assert st == 303 and h["location"] == "/bildirim/gecmis", (st, h)
    for _ in range(50):
        if any(k == "message" and kw.get("chat_id") == 777001 and "Deneme" in kw.get("text", "") for k, kw in fake.calls):
            break
        time.sleep(0.1)
    msgs = [kw for k, kw in fake.calls if k == "message" and kw.get("chat_id") == 777001]
    assert any("<b>Deneme</b>" in m["text"] and "<code>KOD1</code>" in m["text"] and 'href="https://x.com"' in m["text"] for m in msgs), msgs
    assert not any(kw.get("chat_id") == 5001 for k, kw in fake.calls), "test gonderimi uyeye gitti!"
    time.sleep(0.3)
    logs = bot.db.list_broadcast_logs(5)
    assert logs and "Test" in logs[0]["kind"] and logs[0]["ok"] == 1, logs[0]
    # bos icerik reddi
    st, body, h = c.req("POST", "/bildirim/gonder", {"csrf": csrf, "baslik": "", "metin": "", "hedef": "all", "eylem": "simdi"})
    assert h["location"] == "/bildirim"
    # buton yazisi var link yok -> hata
    st, body, h = c.req("POST", "/bildirim/gonder", {"csrf": csrf, "metin": "x", "btn1_text": "Git", "hedef": "all", "eylem": "simdi"})
    assert h["location"] == "/bildirim"
    # sablon
    st, body, h = c.req("POST", "/bildirim/gonder", {"csrf": csrf, "metin": "Sablon metni", "hedef": "siteid", "eylem": "sablon", "sablon_adi": "Haftalik"})
    assert h["location"] == "/bildirim/sablonlar" and bot.db.get_templates()[0]["name"] == "Haftalik"
    tid = bot.db.get_templates()[0]["id"]
    st, body, h = c.req("GET", f"/bildirim?sablon={tid}")
    assert "Sablon metni" in body
    # zamanlama
    gelecek = (time.strftime("%Y-%m-%dT%H:%M", time.localtime(time.time() + 3600)))
    st, body, h = c.req("POST", "/bildirim/gonder", {"csrf": csrf, "metin": "Yarın", "hedef": "tgids", "tgid_liste": "777001, 5001",
                                                      "eylem": "zamanla", "zaman": gelecek})
    assert h["location"] == "/bildirim/zamanli"
    sc = bot.db.get_pending_scheduled()[0]
    assert sc["target"] == "tgids:777001,5001" and json.loads(sc["payload"])["text"] == "Yarın"
    assert len(bot.resolve_audience(sc["target"])) == 2
    st, body, h = c.req("POST", "/bildirim/zamanli", {"csrf": csrf, "id": str(sc["id"]), "islem": "iptal"})
    assert bot.db.get_scheduled(sc["id"])["status"] == "iptal"
    # gecersiz Site ID listesi
    st, body, h = c.req("POST", "/bildirim/gonder", {"csrf": csrf, "metin": "x", "hedef": "ids", "siteid_liste": "ab cd; <x>", "eylem": "simdi"})
    assert h["location"] == "/bildirim"

    # 10) Kullanici islemleri, Site ID indir, icerik, loglar, yedek, guvenlik sayfalari
    st, body, h = c.req("POST", "/kullanicilar", {"csrf": csrf, "id": "5001", "islem": "ban", "neden": "test"})
    assert bot.db.is_banned(5001)
    st, body, h = c.req("POST", "/kullanicilar", {"csrf": csrf, "id": "777001", "islem": "ban", "neden": "x"})
    assert not bot.db.is_banned(777001), "yonetici banlandi"
    st, body, h = c.req("POST", "/kullanicilar", {"csrf": csrf, "id": "5001", "islem": "unban"})
    assert not bot.db.is_banned(5001)
    bot.db.upsert_site_id(5001, "uye1", "Uye", "", "SITE77")
    st, body, h = c.req("GET", "/siteid/indir?f=csv")
    assert st == 200 and "SITE77" in body and "attachment" in h["content-disposition"]
    st, body, h = c.req("GET", "/siteid/indir?f=xlsx")
    assert st == 200 and "spreadsheetml" in h["content-type"]
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "sss", "islem": "kaydet", "soru": "Soru?", "cevap": "Cevap."})
    fid = [q for q in bot.db.list_faqs(only_active=False) if q["question"] == "Soru?"][0]["id"]
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "sss", "islem": "kaydet", "id": str(fid), "soru": "Soru2?", "cevap": "Cevap2."})
    assert bot.db.get_faq(fid)["question"] == "Soru2?" and bot.db.get_faq(fid)["answer"] == "Cevap2."
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "sss", "islem": "pasif", "id": str(fid)})
    assert bot.db.get_faq(fid)["active"] == 0
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "faqs; DROP", "islem": "sil", "id": str(fid)})
    assert st == 400
    # 10b) Kampanya / duyuru olusturma + duzenleme (web sihirbazi)
    onceki = len(bot.db.list_campaigns_admin())
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "islem": "kaydet", "kategori": "slot", "segment": "",
                                             "baslik": "Panel Slot <b>Turnuva</b>", "metin": "**Katil** kazan", "medya": "",
                                             "btn_text": "KATIL", "btn_url": "https://ornek.com/t", "odul": "100.000 TL",
                                             "sartlar": "Min 100 TL", "bitis": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")})
    assert st == 303, (st, body[:200])
    camps = bot.db.list_campaigns_admin()
    assert len(camps) == onceki + 1
    kamp = [x for x in camps if "Panel Slot" in x["title"]][0]
    assert kamp["category"] == "slot" and kamp["btn_url"] == "https://ornek.com/t" and kamp["prize_pool"] == "100.000 TL"
    assert kamp["expires_at"] and "T" in kamp["expires_at"] and kamp["active"] == 1
    assert "<b>" not in kamp["title"] and "&lt;b&gt;" in kamp["title"]  # HTML kacirildi (bot sihirbazi ile ayni)
    # gecmis bitis / yarim buton / gecersiz kategori reddedilir
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "islem": "kaydet", "kategori": "slot", "baslik": "X", "bitis": "2001-01-01T00:00"})
    assert st == 303 and len(bot.db.list_campaigns_admin()) == onceki + 1
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "islem": "kaydet", "kategori": "slot", "baslik": "X", "btn_text": "TIKLA"})
    assert len(bot.db.list_campaigns_admin()) == onceki + 1
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "islem": "kaydet", "kategori": "yok", "baslik": "X"})
    assert len(bot.db.list_campaigns_admin()) == onceki + 1
    st, body, h = c.req("GET", "/icerik")
    assert "Panel Slot" in body and "HATA" in body.upper() or "Gecersiz" in body or "hata" in body.lower()
    # duzenleme formu dolu gelir ve guncelleme calisir
    st, body, h = c.req("GET", f"/icerik?duzenle=kampanya:{kamp['id']}")
    assert st == 200 and 'value="Panel Slot &lt;b&gt;Turnuva&lt;/b&gt;"' in body and "Güncelle" in body
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "islem": "kaydet", "id": str(kamp["id"]), "kategori": "turnuva",
                                             "segment": "platin", "baslik": "Panel Slot v2", "metin": "", "btn_text": "", "btn_url": "",
                                             "odul": "", "sartlar": "", "bitis": ""})
    k2 = bot.db.get_campaign(kamp["id"])
    assert k2["title"] == "Panel Slot v2" and k2["category"] == "turnuva" and k2["segment"] == "platin" and not k2["expires_at"] and not k2["btn_text"]
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "islem": "kaydet", "id": str(kamp["id"]), "kategori": "turnuva", "segment": "uzayli", "baslik": "Z"})
    assert bot.db.get_campaign(kamp["id"])["title"] == "Panel Slot v2"
    bot.db.delete_campaign(kamp["id"])
    # duyuru
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "duyuru", "islem": "kaydet", "baslik": "Panel Duyuru", "metin": "__merhaba__", "medya": ""})
    ann = [a for a in bot.db.list_announcements(only_active=False, limit=100) if a["title"] == "Panel Duyuru"][0]
    st, body, h = c.req("GET", f"/icerik?duzenle=duyuru:{ann['id']}")
    assert st == 200 and "__merhaba__" in body
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "duyuru", "islem": "kaydet", "id": str(ann["id"]), "baslik": "Panel Duyuru 2", "metin": "x", "medya": "999999"})
    assert bot.db.get_announcement(ann["id"])["title"] == "Panel Duyuru"  # olmayan medya -> reddedildi
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "duyuru", "islem": "kaydet", "id": str(ann["id"]), "baslik": "Panel Duyuru 2", "metin": "x", "medya": ""})
    assert bot.db.get_announcement(ann["id"])["title"] == "Panel Duyuru 2"
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "duyuru", "islem": "sil", "id": str(ann["id"])})
    assert bot.db.get_announcement(ann["id"]) is None
    st, body, h = c.req("GET", "/icerik?duzenle=duyuru:999999")
    assert st == 200 and "Yeni — kampanya" in body
    for path in ("/kullanicilar", "/siteid", "/sikayetler", "/ekranlar", "/loglar", "/loglar?s=guvenlik", "/loglar?s=botlog",
                 "/yedek", "/guvenlik", "/medya", "/icerik", "/bildirim/gecmis", "/bildirim/sablonlar", "/durum"):
        st, body, h = c.req("GET", path)
        assert st == 200, (path, st)
    st, body, h = c.req("GET", "/medya/goster/999999")
    assert st == 404
    st, body, h = c.req("GET", "/ekranlar/dosya/999999")
    assert st == 404

    # 11) Medya yukleme (multipart) -> sahte bot send_photo -> kutuphane
    boundary = "----panelTest"
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    parts = [f"--{boundary}\r\nContent-Disposition: form-data; name=\"csrf\"\r\n\r\n{csrf}\r\n",
             f"--{boundary}\r\nContent-Disposition: form-data; name=\"ad\"\r\n\r\nTest Görsel\r\n",
             f"--{boundary}\r\nContent-Disposition: form-data; name=\"admin\"\r\n\r\n777001\r\n"]
    raw = "".join(parts).encode() + f"--{boundary}\r\nContent-Disposition: form-data; name=\"dosya\"; filename=\"a.png\"\r\nContent-Type: image/png\r\n\r\n".encode() + png + f"\r\n--{boundary}--\r\n".encode()
    st, body, h = c.req("POST", "/medya/yukle", raw=raw, ctype=f"multipart/form-data; boundary={boundary}")
    assert st == 303, (st, body[:200])
    medya = [m for m in bot.db.list_campaign_media() if m["media_id"] == "FILE123"]
    assert medya and medya[0]["name"] == "Test Görsel"
    st, body, h = c.req("GET", f"/medya/goster/{medya[0]['id']}")
    assert st == 200 and h["content-type"] == "image/png"
    st, body, h = c.req("POST", "/medya", {"csrf": csrf, "id": str(medya[0]["id"]), "islem": "kampanya"})
    assert bot.db.get_setting("campaign_media_id") == "FILE123"
    st, body, h = c.req("POST", "/medya", {"csrf": csrf, "id": str(medya[0]["id"]), "islem": "sil"})
    assert bot.db.get_campaign_media(medya[0]["id"]) is not None, "aktif medya silinmemeli"
    # uzanti sahteciligi
    raw2 = "".join(parts).encode() + f"--{boundary}\r\nContent-Disposition: form-data; name=\"dosya\"; filename=\"a.png\"\r\nContent-Type: image/png\r\n\r\n".encode() + b"<html>" + f"\r\n--{boundary}--\r\n".encode()
    st, body, h = c.req("POST", "/medya/yukle", raw=raw2, ctype=f"multipart/form-data; boundary={boundary}")
    assert len([m for m in bot.db.list_campaign_media() if m["media_id"] == "FILE123"]) == 1

    # 12) Parola degistirme: zayif reddedilir, guclu kabul edilir ve eski parola calismaz
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "parola", "eski": PW, "yeni": "kisa", "yeni2": "kisa"})
    assert not bot.db.get_setting("panel_password_hash")
    YENI = "Yeni-Guclu-Parola-2026!"
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "parola", "eski": PW, "yeni": YENI, "yeni2": YENI})
    assert bot.db.get_setting("panel_password_hash", ).startswith("pbkdf2_sha256$")
    assert web_panel.verify_password_hash(panel.password_hash(), YENI) and not web_panel.verify_password_hash(panel.password_hash(), PW)
    assert not panel.uses_bot_password()

    # 13) Cikis -> oturum gecersiz
    st, body, h = c.req("POST", "/logout", {"csrf": csrf})
    assert st == 303
    st, body, h = c.req("GET", "/")
    assert st == 303 and "/login" in h["location"]

    # 15) Icerik onizleme + arac cubugu isaretcileri; kod tokeni (yeniden giris: yonetici)
    c = Client(port)
    st, body, h = c.req("POST", "/login", {"kullanici": "admin", "parola": YENI, "sonraki": "/"})
    assert st == 303 and h["location"] == "/"
    st, body, h = c.req("GET", "/")
    csrf = c.csrf(body)
    st, body, h = c.req("GET", "/icerik?yeni=kampanya")
    assert st == 200 and 'id="contentPreview"' in body and 'class="fmt-bar"' in body and 'data-wrap="`"' in body
    assert bot.render_rich_tokens("x `KOD1` y") == "x <code>KOD1</code> y"

    # 16) Panel kullanicilari ve roller
    bot.db.exe("DELETE FROM panel_users"); bot.db.exe("DELETE FROM api_keys"); bot.db.exe("DELETE FROM ai_logs")
    FakeAIHandler.istekler.clear(); FakeAIHandler.webhooks.clear()
    st, body, h = c.req("GET", "/guvenlik")
    assert "Panel kullanıcıları" in body and "Entegrasyonlar" in body  # yonetici menude gorur
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_ekle", "kullanici": "ab", "rol": "editor"})
    assert not bot.db.exe("SELECT id FROM panel_users WHERE username='ab'")  # kisa ad reddedildi
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_ekle", "kullanici": "editor1", "rol": "editor", "tg_id": "555001"})
    st, body, h = c.req("GET", "/guvenlik")
    m = re.search(r"Gecici parola \(bir kez gosterilir\): ([A-Za-z0-9-]+)", body)
    assert m, body[:300]
    gecici = m.group(1)
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_ekle", "kullanici": "izleyici1", "rol": "izleyici", "parola": "Izleyici-Parola-99"})
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_ekle", "kullanici": "editor1", "rol": "editor"})
    st, body, h = c.req("GET", "/guvenlik")
    assert "zaten var" in body
    # editor: gecici parola ile giris -> /guvenlik'e yonlendirilir, parolasini degistirir
    ce = Client(port)
    st, body, h = ce.req("POST", "/login", {"kullanici": "editor1", "parola": gecici, "sonraki": "/"})
    assert st == 303 and h["location"] == "/guvenlik", (st, h)
    st, body, h = ce.req("GET", "/guvenlik")
    assert "Geçici parola" in body or "Parolamı değiştir" in body
    assert "Panel kullanıcıları" not in body and "Entegrasyonlar" not in body  # yonetim karti ve menu yok
    ecsrf = ce.csrf(body)
    st, body, h = ce.req("POST", "/guvenlik", {"csrf": ecsrf, "islem": "parola", "eski": gecici, "yeni": "Editor-Yeni-Parola-77", "yeni2": "Editor-Yeni-Parola-77"})
    assert bot.db.exe("SELECT must_change FROM panel_users WHERE username='editor1'")[0]["must_change"] == 0
    # editor icerik yazabilir, kullanici banlayamaz, entegrasyon goremez, siteid indiremez
    st, body, h = ce.req("POST", "/icerik", {"csrf": ecsrf, "tur": "sss", "islem": "kaydet", "soru": "Editor sorusu?", "cevap": "Evet."})
    assert st == 303 and [q for q in bot.db.list_faqs(only_active=False) if q["question"] == "Editor sorusu?"]
    st, body, h = ce.req("POST", "/kullanicilar", {"csrf": ecsrf, "islem": "ban", "id": "100777", "neden": "x"})
    assert st == 403 and not bot.db.is_banned(100777)
    st, body, h = ce.req("GET", "/entegrasyon")
    assert st == 403
    st, body, h = ce.req("GET", "/siteid/indir?f=csv")
    assert st == 403
    st, body, h = ce.req("GET", "/kullanicilar")
    assert st == 200  # goruntuleme serbest
    st, body, h = ce.req("POST", "/guvenlik", {"csrf": ecsrf, "islem": "kullanici_ekle", "kullanici": "hacker", "rol": "yonetici", "parola": "Hacker-Parola-12345"})
    assert st == 403 and not bot.db.exe("SELECT id FROM panel_users WHERE username='hacker'")
    # izleyici: hicbir POST yapamaz, kendi parolasini degistirebilir
    ci = Client(port)
    st, body, h = ci.req("POST", "/login", {"kullanici": "izleyici1", "parola": "Izleyici-Parola-99", "sonraki": "/"})
    assert st == 303 and h["location"] == "/"
    st, body, h = ci.req("GET", "/bildirim")
    icsrf = ci.csrf(body)
    assert "İzleyici rolündesiniz" in body
    st, body, h = ci.req("POST", "/bildirim/gonder", {"csrf": icsrf, "baslik": "x", "metin": "y", "eylem": "test", "hedef": "all"})
    assert st == 403
    st, body, h = ci.req("POST", "/guvenlik", {"csrf": icsrf, "islem": "parola", "eski": "Izleyici-Parola-99", "yeni": "Izleyici-Parola-100", "yeni2": "Izleyici-Parola-100"})
    assert st == 303
    # yonetici: rol degistirince editor oturumu duser; pasife alinan giremez; sil
    eid = bot.db.exe("SELECT id FROM panel_users WHERE username='editor1'")[0]["id"]
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_rol", "id": str(eid), "rol": "destek"})
    st, body, h = ce.req("GET", "/")
    assert st == 303  # oturum kapatildi
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_durum", "id": str(eid)})
    st, body, h = ce.req("POST", "/login", {"kullanici": "editor1", "parola": "Editor-Yeni-Parola-77", "sonraki": "/"})
    assert st == 200 and "hatalı" in body  # pasif hesap
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_sil", "id": str(eid)})
    assert not bot.db.exe("SELECT id FROM panel_users WHERE id=?", (eid,))
    # denetim izinde kullanici:rol var
    son = bot.db.exe("SELECT details FROM admin_logs WHERE action='panel:kullanici_sil' ORDER BY id DESC LIMIT 1")[0]["details"]
    assert son.startswith("[admin:yonetici@")

    # 16b) Bot token'i degistirme: bicim, Telegram dogrulamasi (sahte), config.txt yazimi, yeniden baslatma cagrisi
    import tempfile, os as _os
    tmpcfg = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    tmpcfg.write("# yorum\nBOT_NAME=Test\nTOKEN=111111:ESKI_TOKEN_DEGERI_xxxxxxxxxxxxxxxxxxxx\nPANEL_PORT=8088\n"); tmpcfg.close()
    panel.config_path = tmpcfg.name
    yeniden = {"n": 0}
    panel.restart_fn = lambda: yeniden.__setitem__("n", yeniden["n"] + 1)
    sorgular = []
    def sahte_getme(tok):
        sorgular.append(tok)
        if tok.startswith("999999:"):
            return True, {"id": 999999, "username": "yeni_test_bot", "name": "Yeni"}
        return False, "Telegram bu token'i tanimiyor (HTTP 401)."
    panel.token_checker = sahte_getme
    st, body, h = c.req("GET", "/guvenlik")
    assert "Bot token'ını değiştir" in body
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "token_degistir", "token": "kisa"})
    assert st == 303 and not sorgular  # bicim hatasi: Telegram'a sorulmadi
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "token_degistir", "token": "123456789:AAHyanlisTokenDegeriBurada_1234567890abc"})
    cfg = open(tmpcfg.name, encoding="utf-8").read()
    assert len(sorgular) == 1 and "TOKEN=111111:" in cfg and yeniden["n"] == 0  # reddedildi, dosya ve bot dokunulmadi
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "token_dogrula", "token": "999999:AAHgecerliYeniTokenDegeri_abcdefghijklmnop"})
    st, body, h = c.req("GET", "/guvenlik")
    assert "Token gecerli: @yeni_test_bot" in body and "Kaydedilmedi" in body
    assert "TOKEN=111111:" in open(tmpcfg.name, encoding="utf-8").read()
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "token_degistir", "token": "999999:AAHgecerliYeniTokenDegeri_abcdefghijklmnop", "yeniden_baslat": "1"})
    cfg = open(tmpcfg.name, encoding="utf-8").read()
    assert "TOKEN=999999:AAHgecerliYeniTokenDegeri_abcdefghijklmnop" in cfg and "TOKEN=111111" not in cfg
    assert "BOT_NAME=Test" in cfg and "PANEL_PORT=8088" in cfg and cfg.startswith("# yorum")  # diger satirlar korundu
    assert _os.path.exists(tmpcfg.name + ".bak") and "TOKEN=111111:" in open(tmpcfg.name + ".bak", encoding="utf-8").read()
    assert yeniden["n"] == 1
    st, body, h = c.req("GET", "/guvenlik")
    assert "FARKLI bir bot" in body and "yeniden baslatiliyor" in body.lower()
    # izleyici token degistiremez
    st, body, h = ci.req("POST", "/guvenlik", {"csrf": icsrf, "islem": "token_degistir", "token": "999999:AAHgecerliYeniTokenDegeri_abcdefghijklmnop"})
    assert st == 403 and len(sorgular) == 3
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "yeniden_baslat"})
    assert yeniden["n"] == 2
    _os.unlink(tmpcfg.name); _os.unlink(tmpcfg.name + ".bak")
    panel.config_path = _os.path.join(bot.BASE_DIR, "config.txt"); panel.token_checker = web_panel.telegram_get_me; panel.restart_fn = panel.restart_process
    panel.restart_pending = False

    # 16c) Yayin plani, hatirlatma saatleri, sabitleme, Sabitle sayfasi, deneme ekrani, gecmis onizleme
    bot.db.add_user(900001, "deneme1", "Deneme", "Bir"); bot.db.add_user(900002, "deneme2", "Deneme", "Iki")
    bot.db.exe("DELETE FROM pins"); bot.db.exe("DELETE FROM campaigns WHERE title IN ('Sabit Kampanya','API Planli')"); bot.db.exe("DELETE FROM announcements WHERE title='Planli Duyuru'")
    CTX = SimpleNamespace(bot=fake)
    fake.calls.clear()
    bitis = (datetime.now() + timedelta(hours=1, minutes=30)).strftime("%Y-%m-%dT%H:%M")
    kform = {"csrf": csrf, "tur": "kampanya", "islem": "kaydet", "id": "", "kategori": "bonus", "segment": "", "baslik": "Sabit Kampanya",
             "metin": "Kod: ||SABIT50||", "medya": "", "bitis": bitis, "btn_text": "", "btn_url": "", "odul": "", "sartlar": "",
             "yayin": "simdi", "hatirlat": ["72", "2"], "hatirlat_var": "1", "sabitle": "1"}
    st, body, h = c.req("POST", "/icerik", kform)
    assert st == 303 and h["location"] == "/icerik", (st, h)
    camp = bot.db.exe("SELECT * FROM campaigns WHERE title='Sabit Kampanya'")[0]
    assert camp["pin"] == 1 and camp["remind_hours"] == "72,2" and camp["publish_at"], camp
    for _ in range(100):  # yayin arka planda calisir
        if bot.db.get_campaign(camp["id"])["published"] == 1 and len([1 for k, kw in fake.calls if k == "pin_chat_message"]) >= 2:
            break
        time.sleep(0.05)
    pins = [kw for k, kw in fake.calls if k == "pin_chat_message"]
    assert len(pins) >= 2 and all(kw.get("disable_notification") for kw in pins), pins
    assert bot.db.count_pins() >= 2 and bot.db.pin_groups()[0]["source"] == "kampanya"
    gonder = [kw for k, kw in fake.calls if k == "message" and "Sabit Kampanya" in kw.get("text", "") and kw.get("chat_id") in (900001, 900002)]
    assert gonder and "<tg-spoiler>SABIT50</tg-spoiler>" in gonder[0]["text"]
    for _ in range(100):
        if any("KAMPANYA YAYINLANDI" in kw.get("text", "") for k, kw in fake.calls if k == "message"):
            break
        time.sleep(0.05)
    assert any("KAMPANYA YAYINLANDI" in kw.get("text", "") for k, kw in fake.calls if k == "message")
    st, body, h = c.req("GET", "/icerik")
    assert "📌" in body and "📣✓" in body and "panel v" not in body
    st, body, h = c.req("GET", f"/icerik?duzenle=kampanya:{camp['id']}")
    assert 'name="sabitle" value="1" checked' in body and 'name="hatirlat" value="72"' in body and '3 gün kala' in body and 'value="24"' not in body.split('hat-list')[1].split('hat-bos')[0]
    # Hatirlatma: bitise 1.5 saat var -> 72 ve 2 saatlik vadesi gelmis; TEK mesaj, en yakin baslikla
    fake.calls.clear()
    panel.run(bot._scheduler_job(CTX))
    hat = [kw for k, kw in fake.calls if k == "message" and "SON 2 SAAT" in kw.get("text", "")]
    assert hat and bot.db.get_campaign(camp["id"])["reminded"] == "72,2", (hat, bot.db.get_campaign(camp["id"]))
    assert not [1 for k, kw in fake.calls if k == "message" and "SON 3 GÜN" in kw.get("text", "")]
    fake.calls.clear(); panel.run(bot._scheduler_job(CTX))
    assert not [1 for k, kw in fake.calls if k == "message" and "SON 2 SAAT" in kw.get("text", "")]  # tekrar gitmez
    # Sabitle sayfasi: grup listelenir, kaldirilir
    st, body, h = c.req("GET", "/sabitle")
    assert st == 200 and "Sabit Kampanya" in body and "kişi" in body
    fake.calls.clear()
    st, body, h = c.req("POST", "/sabitle", {"csrf": csrf, "islem": "kaldir", "kaynak": "kampanya", "kaynak_id": str(camp["id"])})
    assert st == 303, (st, h)
    assert bot.db.count_pins() == 0 and len([1 for k, kw in fake.calls if k == "unpin_chat_message"]) >= 2
    # Hizli sabit mesaj
    fake.calls.clear()
    st, body, h = c.req("POST", "/sabitle", {"csrf": csrf, "islem": "sabitle", "metin": "**Bakım** 02:00-03:00", "hedef": "all"})
    assert st == 303
    for _ in range(200):
        if bot.db.count_pins() >= 4:   # 900001, 900002, 5001 ve admin: gonderim tamamen bitsin (sonraki bolumlere sizmasin)
            break
        time.sleep(0.05)
    time.sleep(0.2)
    assert bot.db.count_pins() >= 2 and bot.db.pin_groups()[0]["source"] == "sabit"
    assert any("<b>Bakım</b>" in kw.get("text", "") for k, kw in fake.calls if k == "message")
    # pasife alinca kampanya sabiti cozulur
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "id": str(camp["id"]), "islem": "aktif"})
    bot.db.add_pin(900001, 55, "kampanya", camp["id"], "x")
    fake.calls.clear()
    st, body, h = c.req("POST", "/icerik", {"csrf": csrf, "tur": "kampanya", "id": str(camp["id"]), "islem": "pasif"})
    for _ in range(100):
        if not bot.db.pins_for("kampanya", camp["id"]):
            break
        time.sleep(0.05)
    assert not bot.db.pins_for("kampanya", camp["id"]) and any(k == "unpin_chat_message" for k, kw in fake.calls)
    # Planli yayin (duyuru, su zamanda)
    gelecek = (datetime.now() + timedelta(hours=5)).strftime("%Y-%m-%dT%H:%M")
    dform = {"csrf": csrf, "tur": "duyuru", "islem": "kaydet", "id": "", "baslik": "Planli Duyuru", "metin": "x", "medya": "",
             "yayin": "zaman", "yayin_zaman": gelecek, "sabitle": "0"}
    st, body, h = c.req("POST", "/icerik", dform)
    assert st == 303 and h["location"] == "/icerik", (st, h)
    ann = bot.db.exe("SELECT * FROM announcements WHERE title='Planli Duyuru'")[0]
    assert ann["published"] == 0 and ann["publish_at"].startswith(gelecek[:13]) and ann["pin"] == 0
    st, body, h = c.req("GET", "/bildirim/zamanli")
    assert "Planli Duyuru" in body and "Şimdi yayınla" in body
    fake.calls.clear(); panel.run(bot._scheduler_job(CTX))
    assert not any("Planli Duyuru" in kw.get("text", "") for k, kw in fake.calls if k == "message")  # vakti gelmedi
    bot.db.set_plan("duyuru", ann["id"], publish_at=(datetime.now() - timedelta(minutes=1)).isoformat(timespec="seconds"))
    panel.run(bot._scheduler_job(CTX))
    assert bot.db.get_announcement(ann["id"])["published"] == 1
    assert any("Planli Duyuru" in kw.get("text", "") and kw.get("chat_id") == 900001 for k, kw in fake.calls if k == "message")
    assert not any(k == "pin_chat_message" for k, kw in fake.calls)  # sabitle secilmemisti
    # yeniden planla -> iptal et
    dform.update({"id": str(ann["id"])})
    st, body, h = c.req("POST", "/icerik", dform)
    assert bot.db.get_announcement(ann["id"])["published"] == 0
    st, body, h = c.req("POST", "/bildirim/zamanli", {"csrf": csrf, "islem": "yayin_iptal", "tur": "duyuru", "id": str(ann["id"])})
    assert st == 303 and bot.db.get_announcement(ann["id"])["publish_at"] == ""
    # gecersiz yayin zamani reddedilir
    dform.update({"yayin_zaman": "2000-01-01T00:00"})
    st, body, h = c.req("POST", "/icerik", dform)
    st, body, h = c.req("GET", "/icerik")
    assert "gelecekte olmali" in body
    # Bildirim gonderirken sabitle
    fake.calls.clear()
    st, body, h = c.req("POST", "/bildirim/gonder", {"csrf": csrf, "baslik": "Sabit Bildirim", "metin": "m", "eylem": "simdi", "hedef": "all", "sabitle": "1"})
    assert st == 303
    for _ in range(100):
        if any("PANEL GONDERIMI TAMAMLANDI" in kw.get("text", "") for k, kw in fake.calls if k == "message"):
            break
        time.sleep(0.05)
    assert bot.db.pin_groups()[0]["source"] == "bildirim" and len(bot.db.pins_for("bildirim", bot.db.pin_groups()[0]["source_id"])) >= 2
    # Gecmis: "nasil gorundu" dugmesi + pencere
    st, body, h = c.req("GET", "/bildirim/gecmis")
    assert "data-preview=" in body and 'id="previewModal"' in body and "&quot;pin&quot;: 1" in body
    # Deneme ekrani: gercek kullanici gozuyle, Telegram'a hicbir sey gitmez
    st, body, h = c.req("GET", "/deneme")
    assert st == 200 and 'id="simChat"' in body
    fake.calls.clear()
    P = {"csrf": csrf, "ad": "Veli", "segment": "", "site_id": "1"}
    st, body, h = c.req("POST", "/deneme/adim", dict(P, girdi="/start"))
    d = json.loads(body); assert st == 200 and d["ok"] and len(d["mesajlar"]) >= 2 and "Veli" in d["mesajlar"][0]["html"], body[:300]
    bot.db.set_campaign_active(camp["id"], True)
    st, body, h = c.req("POST", "/deneme/adim", dict(P, girdi="cb:um_cat_bonus"))
    d = json.loads(body)
    btn = [b for r in d["mesajlar"][0]["kb"] for b in r if b["t"] == "Sabit Kampanya"]
    assert btn and btn[0]["cb"].startswith("um_camp_"), d
    st, body, h = c.req("POST", "/deneme/adim", dict(P, girdi="cb:" + btn[0]["cb"]))
    d = json.loads(body); assert 'class="tg-spoiler"' in d["mesajlar"][0]["html"] and any(b["t"] == "🏠 Ana Menü" for r in d["mesajlar"][0]["kb"] for b in r)
    st, body, h = c.req("POST", "/deneme/adim", dict(P, girdi="param gelmedi"))
    d = json.loads(body); assert "PARA ÇEKİM" in d["mesajlar"][0]["html"]
    st, body, h = c.req("POST", "/deneme/adim", dict(P, girdi="/menu"))
    d = json.loads(body); assert "ANA MENÜ" in d["mesajlar"][0]["html"] and d["mesajlar"][0]["kb"]
    assert not fake.calls  # deneme ekrani Telegram'a dokunmaz
    # Deneme: katlanir modda /start klavyeyi katlanmis isaretler; kanal linki yoksa kisa mesajla tasinir
    bot.db.set_setting("channel_link", "")
    st, body, h = c.req("POST", "/deneme/adim", {"csrf": csrf, "girdi": "/start", "ad": "Veli", "segment": "", "site_id": "1"})
    msgs = json.loads(body)["mesajlar"]
    kbm = [m for m in msgs if m.get("reply_kb")]
    assert kbm and kbm[-1].get("reply_collapsed") is True and kbm[-1]["html"] == bot._live("reply_menu_prompt", bot.REPLY_MENU_PROMPT)
    bot.db.set_setting("channel_link", "https://t.me/ornekkanal")
    st, body, h = c.req("POST", "/deneme/adim", {"csrf": csrf, "girdi": "/start", "ad": "Veli", "segment": "", "site_id": "1"})
    msgs = json.loads(body)["mesajlar"]
    kbm = [m for m in msgs if m.get("reply_kb")]
    assert kbm and "ornekkanal" in kbm[-1]["html"] and kbm[-1].get("reply_collapsed") is True and len(kbm) == 1   # ayri mesaj yok
    bot.db.set_setting("reply_menu_mode", "kapali")
    st, body, h = c.req("POST", "/deneme/adim", {"csrf": csrf, "girdi": "/start", "ad": "Veli", "segment": "", "site_id": "1"})
    msgs = json.loads(body)["mesajlar"]
    assert all(not m.get("reply_kb") for m in msgs) and any(m.get("reply_kb") == [] for m in msgs)   # klavye kaldirilir
    bot.db.set_setting("reply_menu_mode", ""); bot.db.set_setting("channel_link", "")
    # segment disi kampanya gorunmez
    bot.db.update_campaign_field(camp["id"], "segment", "vip")
    st, body, h = c.req("POST", "/deneme/adim", dict(P, girdi="cb:um_cat_bonus"))
    assert "Sabit Kampanya" not in body
    st, body, h = c.req("POST", "/deneme/adim", dict(P, girdi="cb:um_cat_bonus", segment="vip"))
    assert "Sabit Kampanya" in body
    # izleyici deneme yapabilir, sabitleyemez
    st, body, h = ci.req("POST", "/deneme/adim", {"csrf": icsrf, "girdi": "/menu"})
    assert st == 200
    st, body, h = ci.req("POST", "/sabitle", {"csrf": icsrf, "islem": "tumunu_kaldir"})
    assert st == 403
    # ayarlar sayfasinda "nerede gorunur" rozetleri
    st, body, h = c.req("GET", "/ayarlar")
    assert "📍 Ana menü 🏠 Siteye Giriş" in body
    bot.db.exe("DELETE FROM pins"); bot.db.exe("DELETE FROM campaigns WHERE title='Sabit Kampanya'")
    bot.db.exe("DELETE FROM announcements WHERE title='Planli Duyuru'"); bot.db.exe("DELETE FROM users WHERE user_id IN (900001, 900002)")

    # 16c-ek) Hatirlatma degerini kullanici belirler: dakika/gun karisik, siralama ve etiket
    assert bot.parse_remind_hours("0.5, 48, 2, abc, 0, 99999") == [48, 2, 0.5]
    assert bot.remind_label(0.5) == "30 dakika" and bot.remind_label(48) == "2 gün" and bot.remind_label(24) == "Son gün"
    assert bot._remind_title(0.5) == "⏳ SON 30 DAKİKA!" and bot._remind_title(72) == "📅 SON 3 GÜN!"
    assert bot.parse_remind_hours("") == [] and bot.parse_remind_hours("yok") == []
    st, body, h = c.req("GET", "/icerik")
    assert "hat-ekle" in body and "hat-birim" in body and "Henüz hatırlatma yok" in body

    # 16d) Duz yazi parola (config PASSWORD / PANEL_PASSWORD)
    assert bot.ADMIN_PASSWORD_HASH.startswith("pbkdf2_sha256$") and bot.verify_admin_password("htest123") and not bot.verify_admin_password("yanlis")
    _eski = dict(panel.cfg); panel.cfg["PANEL_PASSWORD_HASH"] = ""; panel.cfg["PANEL_PASSWORD"] = "Panel-Ozel-1"
    assert web_panel.verify_password_hash(panel._cfg_panel_hash(), "Panel-Ozel-1") and not panel.uses_bot_password()
    assert panel._cfg_panel_hash() == panel._cfg_panel_hash()  # onbellek: tekrar hesaplanmaz
    panel.cfg.clear(); panel.cfg.update(_eski)

    # 17) Entegrasyonlar: sahte OpenAI uyumlu sunucu + webhook alicisi
    fake_srv = HTTPServer(("127.0.0.1", 0), FakeAIHandler)
    fport = fake_srv.server_address[1]
    threading.Thread(target=fake_srv.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True).start()
    st, body, h = c.req("GET", "/entegrasyon")
    assert st == 200 and "Yapay zeka asistanı" in body and "REST API anahtarları" in body
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "ai_kaydet", "ai_enabled": "1", "ai_base_url": f"http://127.0.0.1:{fport}/v1",
                                                 "ai_model": "test-model", "ai_api_key": "sk-test-123", "ai_instructions": "Sen test asistanisin.",
                                                 "ai_use_knowledge": "1", "ai_max_tokens": "200", "ai_temperature": "0.2", "ai_timeout": "10",
                                                 "ai_user_hourly_limit": "2", "ai_daily_limit": "100"})
    assert st == 303 and bot.AI.enabled() and bot.db.get_setting("ai_api_key") == "sk-test-123"
    st, body, h = c.req("GET", "/entegrasyon")
    assert "sk-test-123" not in body and "sk-*" in body  # anahtar maskeli
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "ai_test"})
    st, body, h = c.req("GET", "/entegrasyon")
    assert "Baglanti basarili" in body, body[:400]
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "ai_dene", "soru": "Para çekme ne kadar sürer?"})
    st, body, h = c.req("GET", "/entegrasyon")
    assert "Sahte cevap" in body
    sistem = FakeAIHandler.istekler[-1]["messages"][0]["content"]
    assert "Sen test asistanisin." in sistem and "SIK SORULAN SORULAR" in sistem and "Editor sorusu?" in sistem  # talimat + bilgi bankasi (pasif SSS dahil edilmez)
    # bot tarafi: SSS'de olmayan soru -> yapay zeka cevabi -> ai_logs
    r = bot.AI.ask("Bilinmeyen bir soru?", bot.ai_knowledge(), user_id=42)
    assert r["ok"] and r["answer"].startswith("Sahte cevap")
    r2 = bot.AI.ask("Ikinci soru?", "", user_id=42); r3 = bot.AI.ask("Ucuncu soru?", "", user_id=42)
    assert r2["ok"] and not r3["ok"] and r3["error"] == "saatlik_sinir"  # kullanici basina 2/saat
    bot.db.add_ai_log(42, "Bilinmeyen bir soru?", r["answer"], "test-model", 5, True)
    lid = bot.db.list_ai_logs(1)[0]["id"]
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "ai_sss", "id": str(lid)})
    assert st == 303 and h["location"].startswith("/icerik?duzenle=sss:")
    assert [q for q in bot.db.list_faqs(only_active=False) if q["question"] == "Bilinmeyen bir soru?"]
    # yanlis anahtar -> test basarisiz
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "ai_kaydet", "ai_enabled": "1", "ai_base_url": f"http://127.0.0.1:{fport}/v1",
                                                 "ai_model": "test-model", "ai_api_key": "sk-yanlis"})
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "ai_test"})
    st, body, h = c.req("GET", "/entegrasyon")
    assert "reddedildi" in body or "HTTP 401" in body
    # webhook: ayar + test + imza
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "webhook_kaydet", "webhook_url": f"http://127.0.0.1:{fport}/hook",
                                                 "webhook_secret": "gizli-123", "webhook_events": ["site_id", "sikayet"]})
    assert bot.db.get_setting("webhook_events") == "site_id,sikayet"
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "webhook_test", "webhook_url": f"http://127.0.0.1:{fport}/hook",
                                                 "webhook_secret": "gizli-123", "webhook_events": ["site_id", "sikayet"]})
    st, body, h = c.req("GET", "/entegrasyon")
    assert "Webhook testi: basarili" in body
    hdr, payload = FakeAIHandler.webhooks[-1]
    assert payload["olay"] == "test" and hdr.get("X-Olay") == "test"
    import hmac as _hmac, hashlib as _hl
    beklenen = "sha256=" + _hmac.new(b"gizli-123", json.dumps(payload, ensure_ascii=False).encode("utf-8"), _hl.sha256).hexdigest()
    assert hdr.get("X-Imza") == beklenen
    # bot olayi: site_id secili -> gider; yeni_kullanici secili degil -> gitmez
    n0 = len(FakeAIHandler.webhooks)
    assert bot.webhook_event("site_id", user_id=1, site_id="ABC") is True
    assert bot.webhook_event("yeni_kullanici", user_id=1) is False
    for _ in range(50):
        if len(FakeAIHandler.webhooks) > n0:
            break
        time.sleep(0.05)
    assert FakeAIHandler.webhooks[-1][1]["veri"]["site_id"] == "ABC"

    # 18) REST API
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "api_ekle", "ad": "CRM", "scopes": ["oku", "icerik", "bildirim"]})
    st, body, h = c.req("GET", "/entegrasyon")
    m = re.search(r"gosterilmez: (kp_[0-9a-f]+)", body)
    assert m, body[:300]
    api_key = m.group(1)
    assert api_key not in json.dumps(bot.db.exe("SELECT * FROM api_keys"))  # yalnizca ozet saklanir
    api = Client(port)
    st, body, h = api.req("GET", "/api/v1/durum")
    assert st == 401 and json.loads(body)["ok"] is False
    st, body, h = api.req("GET", "/api/v1/durum", headers={"Authorization": "Bearer kp_yanlis"})
    assert st == 401
    H = {"Authorization": f"Bearer {api_key}"}
    st, body, h = api.req("GET", "/api/v1/durum", headers=H)
    assert st == 200 and json.loads(body)["kullanici"]["toplam"] >= 1 and "set-cookie" not in h
    st, body, h = api.req("POST", "/api/v1/kampanyalar", raw=json.dumps({"kategori": "spor", "baslik": "API Kampanya", "metin": "**api** `KOD`",
                                                                         "odul": "500 TL", "bitis": (datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M")}).encode(),
                          ctype="application/json", headers=H)
    d = json.loads(body); assert st == 201 and d["ok"] and d["kayit"]["category"] == "spor", body
    kid = d["id"]
    st, body, h = api.req("POST", f"/api/v1/kampanyalar/{kid}", raw=json.dumps({"baslik": "API Kampanya 2"}).encode(), ctype="application/json", headers=H)
    d = json.loads(body); assert st == 200 and d["kayit"]["title"] == "API Kampanya 2" and d["kayit"]["prize_pool"] == "500 TL"  # diger alanlar korundu
    st, body, h = api.req("POST", f"/api/v1/kampanyalar/{kid}", raw=json.dumps({"aktif": 0}).encode(), ctype="application/json", headers=H)
    assert bot.db.get_campaign(kid)["active"] == 0
    st, body, h = api.req("GET", "/api/v1/kampanyalar?aktif=1", headers=H)
    assert kid not in [k["id"] for k in json.loads(body)["kayitlar"]]
    st, body, h = api.req("POST", "/api/v1/kampanyalar", raw=json.dumps({"kategori": "yok", "baslik": "x"}).encode(), ctype="application/json", headers=H)
    assert st == 422
    st, body, h = api.req("POST", "/api/v1/sss", raw=json.dumps({"soru": "API soru?", "cevap": "API cevap"}).encode(), ctype="application/json", headers=H)
    assert st == 201
    # plan alanlari API'den: yayin zaman + hatirlat listesi + sabitle
    zam = (datetime.now() + timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M")
    st, body, h = api.req("POST", "/api/v1/kampanyalar", raw=json.dumps({"kategori": "slot", "baslik": "API Planli", "yayin": "zaman", "yayin_zaman": zam,
                                                                         "hatirlat": [24, 1], "sabitle": True,
                                                                         "bitis": (datetime.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")}).encode(),
                          ctype="application/json", headers=H)
    d = json.loads(body); assert st == 201 and d["kayit"]["pin"] == 1 and d["kayit"]["remind_hours"] == "24,1" and d["kayit"]["publish_at"].startswith(zam[:13]) and d["kayit"]["published"] == 0, body
    bot.db.exe("DELETE FROM campaigns WHERE title='API Planli'")
    st, body, h = api.req("POST", f"/api/v1/kampanyalar/{kid}", raw=json.dumps({"sil": 1}).encode(), ctype="application/json", headers=H)
    assert bot.db.get_campaign(kid) is None
    ornek_uid = bot.db.exe("SELECT user_id FROM users ORDER BY user_id LIMIT 1")[0]["user_id"]
    st, body, h = api.req("GET", f"/api/v1/kullanicilar?arama={ornek_uid}", headers=H)
    assert st == 200 and json.loads(body)["adet"] >= 1, body[:200]
    st, body, h = api.req("GET", f"/api/v1/kullanicilar/{ornek_uid}", headers=H)
    assert st == 200 and "site_id" in json.loads(body)["kullanici"]
    st, body, h = api.req("POST", f"/api/v1/kullanicilar/{ornek_uid}", raw=json.dumps({"segment": "platin"}).encode(), ctype="application/json", headers=H)
    assert st == 403  # 'kullanici' yetkisi yok
    fake.calls.clear()
    st, body, h = api.req("POST", "/api/v1/bildirim", raw=json.dumps({"baslik": "API", "metin": "Kod: `X1`", "hedef": "all", "test": 1}).encode(), ctype="application/json", headers=H)
    assert st == 202 and json.loads(body)["test"] is True
    for _ in range(50):
        if any(k == "message" and "API" in kw.get("text", "") for k, kw in fake.calls):
            break
        time.sleep(0.05)
    assert any(k == "message" and kw.get("chat_id") == 777001 and "<code>X1</code>" in kw.get("text", "") for k, kw in fake.calls)
    st, body, h = api.req("GET", "/api/v1/bilinmeyen", headers=H)
    assert st == 404
    # anahtar askiya -> 401
    akid = bot.db.exe("SELECT id FROM api_keys WHERE name='CRM'")[0]["id"]
    st, body, h = c.req("POST", "/entegrasyon", {"csrf": csrf, "islem": "api_durum", "id": str(akid)})
    st, body, h = api.req("GET", "/api/v1/durum", headers=H)
    assert st == 401
    fake_srv.shutdown()
    for k in ("ai_enabled", "ai_api_key", "ai_base_url", "ai_model", "ai_instructions", "webhook_url", "webhook_secret", "webhook_events"):
        bot.db.set_setting(k, "")
    bot.db.exe("DELETE FROM panel_users"); bot.db.exe("DELETE FROM api_keys"); bot.db.exe("DELETE FROM ai_logs")

    # 14) Google Authenticator (TOTP): RFC 6238 test vektoru, pencere, tekrar kullanim
    import time as _t
    assert web_panel.totp_code("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", 59 // 30) == "287082"   # RFC 6238 SHA1 (T=59)
    _sec = web_panel.totp_new_secret(); _now = _t.time(); _ctr = int(_now // 30)
    assert web_panel.totp_verify(_sec, web_panel.totp_code(_sec, _ctr), 0, now=_now) == _ctr
    assert web_panel.totp_verify(_sec, web_panel.totp_code(_sec, _ctr - 1), 0, now=_now) == _ctr - 1   # 1 adim tolerans
    assert web_panel.totp_verify(_sec, web_panel.totp_code(_sec, _ctr), _ctr, now=_now) is None         # ayni kod ikinci kez olmaz
    assert web_panel.totp_verify(_sec, "12345", 0, now=_now) is None
    # Kurulum: Guvenlik sayfasindan kur -> QR + anahtar -> kodla dogrula
    st, body, h = c.req("GET", "/guvenlik")
    assert "Google Authenticator kur" in body and "totp_baslat" in body
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "totp_baslat"})
    st, body, h = c.req("GET", "/guvenlik")
    assert "Google Authenticator kurulumu" in body and 'class="qr"' in body and "<svg" in body and 'name="kod"' in body
    _key = re.search(r'<code class="key">([A-Z2-7 ]+)</code>', body).group(1).replace(" ", "")
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "totp_dogrula", "kod": "000000"})
    st, body, h = c.req("GET", "/guvenlik"); assert "eslesmedi" in body
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "totp_dogrula", "kod": web_panel.totp_code(_key, int(_t.time() // 30))})
    st, body, h = c.req("GET", "/guvenlik"); assert "Google Authenticator etkin" in body and "✅ <b>Açık.</b>" in body
    assert bot.db.get_setting("panel_totp_admin_secret") == _key
    # Giris: parola -> /login/kod -> yanlis kod reddedilir -> dogru kod oturum acar; ayni kod tekrar kabul edilmez
    c2 = Client(port)
    st, body, h = c2.req("POST", "/login", {"kullanici": "admin", "parola": YENI, "sonraki": "/"})
    assert st == 303 and h["location"] == "/login/kod", (st, h)
    st, body, h = c2.req("GET", "/login/kod"); assert st == 200 and "Google Authenticator" in body
    st, body, h = c2.req("POST", "/login/kod", {"kod": "000000"})
    assert st == 200 and "hatalı" in body
    _kod = web_panel.totp_code(_key, int(_t.time() // 30) + 1)   # bir sonraki adim (henuz kullanilmadi)
    st, body, h = c2.req("POST", "/login/kod", {"kod": _kod})
    assert st == 303 and "set-cookie" in h, (st, h)
    st, body, h = c2.req("GET", "/guvenlik")
    assert st == 200 and "panele özel" in body
    st, body, h = c2.req("GET", "/", headers={"User-Agent": "baska"})
    assert st == 303   # oturum baska istemciden kullanilamaz
    c3 = Client(port)
    st, body, h = c3.req("POST", "/login", {"kullanici": "admin", "parola": YENI, "sonraki": "/"})
    st, body, h = c3.req("POST", "/login/kod", {"kod": _kod})
    assert st == 200 and "hatalı" in body   # tekrar kullanim
    # Kaldir: yanlis parola reddedilir, dogru parola kaldirir; giris tek adima doner
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "totp_kaldir", "parola": "yanlis"})
    assert bot.db.get_setting("panel_totp_admin_secret") == _key
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "totp_kaldir", "parola": YENI})
    assert not bot.db.get_setting("panel_totp_admin_secret")
    c4 = Client(port)
    st, body, h = c4.req("POST", "/login", {"kullanici": "admin", "parola": YENI, "sonraki": "/"})
    assert st == 303 and "set-cookie" in h and h["location"] == "/"
    # Yeni kullanici: 2FA zorunlu -> ilk giriste kurulum sayfasi -> kod -> oturum; yonetici sifirlar
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_ekle", "kullanici": "zorunlu.kisi", "rol": "editor",
                                              "parola": "Zorunlu-Kisi-Parola-1", "totp_zorunlu": "1"})
    st, body, h = c.req("GET", "/guvenlik"); assert "⏳ ilk girişte kurulacak" in body
    c5 = Client(port)
    st, body, h = c5.req("POST", "/login", {"kullanici": "zorunlu.kisi", "parola": "Zorunlu-Kisi-Parola-1", "sonraki": "/"})
    assert st == 303 and h["location"] == "/login/kurulum", (st, h)
    st, body, h = c5.req("GET", "/login/kurulum")
    assert st == 200 and "Google Authenticator kurulumu" in body and "<svg" in body
    _key2 = re.search(r'<code class="key">([A-Z2-7 ]+)</code>', body).group(1).replace(" ", "")
    st, body, h = c5.req("POST", "/login/kurulum", {"kod": web_panel.totp_code(_key2, int(_t.time() // 30))})
    assert st == 303 and "set-cookie" in h, (st, h)
    assert bot.db.exe("SELECT totp_secret FROM panel_users WHERE username='zorunlu.kisi'")[0]["totp_secret"] == _key2
    _uid = bot.db.exe("SELECT id FROM panel_users WHERE username='zorunlu.kisi'")[0]["id"]
    st, body, h = c.req("GET", "/guvenlik"); assert "✅ kurulu" in body and "kullanici_2fa_sifirla" in body
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_2fa_sifirla", "id": str(_uid)})
    assert bot.db.exe("SELECT totp_secret FROM panel_users WHERE id=?", (_uid,))[0]["totp_secret"] == ""
    st, body, h = c.req("POST", "/guvenlik", {"csrf": csrf, "islem": "kullanici_2fa_zorunlu", "id": str(_uid)})
    assert bot.db.exe("SELECT totp_required FROM panel_users WHERE id=?", (_uid,))[0]["totp_required"] == 0
    c6 = Client(port)
    st, body, h = c6.req("POST", "/login", {"kullanici": "zorunlu.kisi", "parola": "Zorunlu-Kisi-Parola-1", "sonraki": "/"})
    assert st == 303 and h["location"] == "/" and "set-cookie" in h   # istege bagli + kurulu degil = tek adim
    bot.db.exe("DELETE FROM panel_users WHERE username='zorunlu.kisi'")
    # PANEL_2FA_REQUIRED=1: config admin'i de ilk giriste kurulum ekranina gider
    panel.totp_required_all = True
    c7 = Client(port)
    st, body, h = c7.req("POST", "/login", {"kullanici": "admin", "parola": YENI, "sonraki": "/"})
    assert st == 303 and h["location"] == "/login/kurulum", (st, h)
    panel.totp_required_all = False

    # Temizlik: testin yazdigi ayarlar bot testlerini etkilemesin
    for k in ("menu_button_mode", "menu_button_text", "reply_menu_buttons", "reply_menu_prompt", "user_commands",
              "main_menu_title", "main_menu_text", "main_menu_layout", "site_id_on_start", "send_main_menu_on_start",
              "panel_password_hash", "bot_name", "bot_description", "bot_short_description", "campaign_code", "welcome_text"):
        bot.db.set_setting(k, "")
    server.shutdown()
    loop.call_soon_threadsafe(loop.stop)
    print("Panel testleri basarili.")


def kw_chat(msgs):
    return msgs[0].get("chat_id")


if __name__ == "__main__":
    main()
