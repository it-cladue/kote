"""Web paneli otomatik testleri: kimlik dogrulama, CSRF, hiz siniri, ayar kaydi, gonderim.

Calistirma: python3 test_panel.py  (bot.py ile ayni klasorde; Telegram'a baglanmaz)
"""
from datetime import datetime, timedelta
import asyncio
import http.client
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
                       "PANEL_2FA_TELEGRAM": "0", "PANEL_SESSION_MINUTES": "30"})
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

    # 14) 2FA akisi: kod Telegram'a gider, yanlis kod reddedilir, dogru kod oturum acar
    panel.require_2fa = True
    c2 = Client(port)
    fake.calls.clear()
    st, body, h = c2.req("POST", "/login", {"kullanici": "admin", "parola": YENI, "sonraki": "/"})
    assert st == 303 and h["location"] == "/login/kod", (st, h)
    kod_msg = [kw for k, kw in fake.calls if k == "message" and "PANEL GIRIS KODU" in kw.get("text", "")]
    assert kod_msg and kw_chat(kod_msg) == 777001
    kod = re.search(r"Kod: <code>(\d{6})</code>", kod_msg[0]["text"]).group(1)
    st, body, h = c2.req("POST", "/login/kod", {"kod": "000000"})
    assert st == 200 and "hatalı" in body
    st, body, h = c2.req("POST", "/login/kod", {"kod": kod})
    assert st == 303 and "set-cookie" in h, (st, h)
    st, body, h = c2.req("GET", "/guvenlik")
    assert st == 200 and "panele özel" in body
    # oturum baska istemciden (farkli UA) kullanilamaz
    st, body, h = c2.req("GET", "/", headers={"User-Agent": "baska"})
    assert st == 303
    panel.require_2fa = False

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
