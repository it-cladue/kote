# -*- coding: utf-8 -*-
"""2.6.1 — TELEGRAM_KANIT_MODU='gorsel' (yeni varsayılan). Saha personeli Telegram'dan yalnız görsel gönderir; bot Gyazo'dan hiç
söz etmez (karşılama, /start, /yardim, fotoğraf sonrası onay, "görsel iste" mesajı ve sonuç bildirimleri), görsel sunucuda
saklanır ve GYAZO_TOKEN varsa arka planda Gyazo'ya yüklenir (gyazo_once ile aynı yol). Gyazo sonucu kişiye yalnız
TELEGRAM_GYAZO_SONUC_BILDIR=1 ise bildirilir. Telegram ve Gyazo tamamen sahte; dış ağ çağrısı yok."""
from __future__ import annotations

from pathlib import Path

import pytest

from app import bot as bot_modul
from app import bot_bildirim, db, gyazo, gyazo_oncelik as go
from tests.test_bot import callback, feed, message, session
from tests.test_v240_bot import foto, giris, q, yap_bot
from tests.test_web import web, login, csrf, sahip_web  # noqa: F401

KIM = "0123456789abcdef0123456789abcdef"
KIM2 = "fedcba9876543210fedcba9876543210"
GYAZO = "https://gyazo.com/" + KIM
_ORTAM = ("BOT_GYAZO_SOR", "BOT_ONAY_BILDIRIMI", "BOT_SILME_BILDIRIMI", "BOT_SORU_BILDIRIMI", "BOT_BILDIRIM_MAX_DENEME",
          "GYAZO_TOKEN", "TELEGRAM_KANIT_MODU", "TELEGRAM_GYAZO_OTOMATIK", "GYAZO_KOPYA_OTOMATIK", "GYAZO_YUKLEME_DAKIKA",
          "GYAZO_INDIRME_DAKIKA", "GYAZO_HATALI_ESIK", "TELEGRAM_GYAZO_SONUC_BILDIR")


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("BOT_PASSWORD", "parola")
    monkeypatch.setenv("ADMIN_PASSWORD", "yonetici")
    monkeypatch.setenv("ADMIN_IDS", "1")
    for key in _ORTAM:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("BOT_ONAY_TOPLAMA_SN", "0")


def yeni_bot(tmp_path, monkeypatch, ad="a"):
    kok = tmp_path / ad
    kok.mkdir()
    ayar = {"DB": str(kok / "panel.db"), "BOT_KLASOR": str(kok), "GORSEL_KLASOR": str(kok / "medya"),
            "LOG_DOSYA": str(kok / "bot.log"), "MAX_GORSEL_BYTES": 10 * 1024 * 1024, "ONBELLEK": str(kok / "tmp"),
            "PROJELER": ["PP", "PA", "OF", "HI", "VI", "GA"]}
    fake, bot = yap_bot(ayar)
    tetik = []
    monkeypatch.setattr(bot, "_gyazo_kopya_tetikle", lambda kid: tetik.append(int(kid)))
    return ayar, fake, bot, tetik


@pytest.fixture
def setup(tmp_path, env, monkeypatch):
    return yeni_bot(tmp_path, monkeypatch)


def sahte_gyazo(monkeypatch, basarili=True):
    cagri = []

    def upload(path, token=None, http=None):
        cagri.append(str(path))
        if not basarili:
            return {"ok": False, "error": "Gyazo erişim anahtarı reddedildi.", "http_status": 403}
        return {"ok": True, "image_id": KIM, "image_url": "https://i.gyazo.com/%s.png" % KIM, "http_status": 200}

    def verify(image_id, image_url, http=None):
        return {"ok": True, "url": "https://gyazo.com/" + image_id, "http_status": 200}
    monkeypatch.setattr(gyazo, "upload", upload)
    monkeypatch.setattr(gyazo, "verify", verify)
    return cagri


def tum_metinler(fake):
    """Kişiye giden bütün metinler (yeni mesaj ve düzenlenen ekranlar)."""
    return [p.get("text", "") for m, p in fake.calls if m in ("sendMessage", "editMessageText") and p.get("text")]


def gyazosuz(metinler):
    """Gyazo sözcüğü geçen metinler (kişinin kendi yazdığı bağlantının yankısı — küçük harfli gyazo.com adresi — sayılmaz)."""
    return [t for t in metinler if "Gyazo" in t or "GYAZO" in t]


def akis(ayar, bot, uid0):
    """proje → HGST → personel → üye → (özet)."""
    s = session(ayar, bot)
    feed(bot, callback(uid0, s["ui_message_id"], "p:PP"))
    s = session(ayar, bot)
    feed(bot, callback(uid0 + 1, s["ui_message_id"], "k:hgst"))
    feed(bot, message(uid0 + 2, uid0 + 2, "P-1"))
    feed(bot, message(uid0 + 3, uid0 + 3, "ÜYE-%d" % uid0))
    s = session(ayar, bot)
    assert s["step"] == "summary", s
    return s


def senaryo(ayar, fake, bot):
    """Karşılama → /start → /yardim → fotoğraf → akış → Onayla → arka plan işleri. Dönüş: kişiye giden metinler."""
    giris(bot)
    feed(bot, message(5, 5, "/start"))
    feed(bot, message(6, 6, "/yardim"))
    feed(bot, foto(10, 10))
    s = akis(ayar, bot, 11)
    feed(bot, callback(20, s["ui_message_id"], "confirm"))
    for _ in range(3):
        bot.process_conversion_jobs()
        bot.process_outbox()
    return tum_metinler(fake)


def tek(ayar, kid):
    return q(ayar, "SELECT * FROM kayitlar WHERE id=?", kid)[0]


# ------------------------------------------------------------------ (a) varsayılan ve geçersiz değer
def test_varsayilan_mod_gorsel_gecersiz_deger_gorsele_duser(env, monkeypatch):
    assert bot_bildirim.KANIT_MODLARI == ("gorsel", "gyazo_once", "yalniz_gyazo", "serbest")
    assert bot_bildirim.kanit_modu() == "gorsel" and go.kanit_modu() == "gorsel"
    for gecersiz in ("xyz", "gyazo", "  ", "GORSEL2"):
        monkeypatch.setenv("TELEGRAM_KANIT_MODU", gecersiz)
        assert bot_bildirim.kanit_modu() == "gorsel" and go.kanit_modu() == "gorsel"
    for mod in ("gorsel", "gyazo_once", "yalniz_gyazo", "serbest"):
        monkeypatch.setenv("TELEGRAM_KANIT_MODU", " %s " % mod.upper())
        assert bot_bildirim.kanit_modu() == mod and go.kanit_modu() == mod


# ------------------------------------------------------------------ (b)+(c) metinler 2.5.7 (serbest) ile birebir; yükleme yine yapılır
def test_gorsel_modu_metinleri_serbest_ile_birebir_ve_yukleme_yapilir(tmp_path, env, monkeypatch):
    # 2.5.7 (serbest, saklama sorusu kapalı) metinleri
    monkeypatch.setenv("TELEGRAM_KANIT_MODU", "serbest")
    a1, f1, b1, _ = yeni_bot(tmp_path, monkeypatch, "serbest")
    eski = senaryo(a1, f1, b1)
    # gorsel (varsayılan; ayar yazılı değil), anahtar kurulu
    monkeypatch.delenv("TELEGRAM_KANIT_MODU")
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-anahtar")
    cagri = sahte_gyazo(monkeypatch)
    a2, f2, b2, _ = yeni_bot(tmp_path, monkeypatch, "gorsel")
    yeni = senaryo(a2, f2, b2)
    assert yeni == eski
    assert "<b>Hoş geldiniz.</b> Görsel gönderin veya Lead ID yazın." in yeni
    assert "Başlamak için görsel gönderin veya Lead ID yazın. /iptal ile mevcut akışı iptal edebilirsiniz." in yeni
    assert bot_modul.YARDIM_METNI in yeni
    assert any(t.startswith("<b>Görsel alındı.</b>\n\n") for t in yeni)
    assert not gyazosuz(yeni)
    # Yükleme yine yapıldı: gyazo_once ile aynı iş ve sonuç
    assert cagri
    k = q(a2, "SELECT * FROM kayitlar")[0]
    assert (k["link"], k["link_turu"], k["gyazo_durum"]) == (GYAZO, "gyazo", "tamam") and k["gorsel_dosya"]
    assert (Path(a2["GORSEL_KLASOR"]) / k["gorsel_dosya"]).is_file()
    assert q(a2, "SELECT durum FROM donusum_isleri")[0]["durum"] == "tamam"
    # serbest tarafında iş açılmadı (2.5.7)
    assert q(a1, "SELECT COUNT(*) n FROM donusum_isleri")[0]["n"] == 0


def test_gorsel_modu_anahtar_varken_onay_oncesi_bekliyor(setup, monkeypatch):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-anahtar")
    sahte_gyazo(monkeypatch)
    giris(bot)
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    assert s["step"] == "project" and s["save_mode"] == "gyazo" and s["conversion_job_key"]  # saklama sorusu yok
    assert fake.texts()[-1].startswith("<b>Görsel alındı.</b>\n\n")
    s = akis(ayar, bot, 11)
    feed(bot, callback(20, s["ui_message_id"], "confirm"))
    k = q(ayar, "SELECT * FROM kayitlar")[0]
    assert k["gyazo_durum"] == "bekliyor" and k["gorsel_dosya"] and k["link"] is None
    onay = [t for t in fake.texts() if "Kayıt: <code>%d</code>" % k["id"] in t][-1]
    assert onay == "<b>✅ Kanıtınız panele işlendi, teşekkürler.</b>\nKayıt: <code>%d</code>" % k["id"]
    bot.process_conversion_jobs()
    bot.process_outbox()
    assert tek(ayar, k["id"])["gyazo_durum"] == "tamam"
    assert not gyazosuz(tum_metinler(fake))


def test_gorsel_modu_anahtar_yokken_bekliyor_ve_sessiz(setup):
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    assert s["save_mode"] == "local" and s.get("gyazo_anahtar_yok")
    s = akis(ayar, bot, 11)
    feed(bot, callback(20, s["ui_message_id"], "confirm"))
    k = q(ayar, "SELECT * FROM kayitlar")[0]
    assert (k["gyazo_durum"], k["gyazo_son_hata"]) == ("bekliyor", go.ANAHTAR_YOK)
    assert q(ayar, "SELECT COUNT(*) n FROM donusum_isleri")[0]["n"] == 0
    onay = [t for t in fake.texts() if "Kayıt: <code>%d</code>" % k["id"] in t][-1]
    assert onay == "<b>✅ Kanıtınız panele işlendi, teşekkürler.</b>\nKayıt: <code>%d</code>" % k["id"]
    bot.process_conversion_jobs()
    bot.process_outbox()
    assert not gyazosuz(tum_metinler(fake))


def test_gorsel_modu_saklama_sorusu_sorulmaz(setup, monkeypatch):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("BOT_GYAZO_SOR", "1")
    giris(bot)
    feed(bot, foto(10, 10))
    assert session(ayar, bot)["step"] == "project"
    assert not gyazosuz(tum_metinler(fake))


# ------------------------------------------------------------------ (d) kişi yine de bağlantı gönderirse kabul edilir
def test_gorsel_modu_metinle_gelen_gyazo_baglantisi_kabul(setup):
    ayar, fake, bot, tetik = setup
    giris(bot)
    feed(bot, message(10, 10, "kanıt " + GYAZO))
    s = session(ayar, bot)
    assert (s["source_type"], s["step"], s["gyazo_link"]) == ("gyazo", "project", GYAZO)
    s = akis(ayar, bot, 11)
    feed(bot, callback(20, s["ui_message_id"], "confirm"))
    k = q(ayar, "SELECT * FROM kayitlar")[0]
    assert (k["link"], k["link_turu"], k["giris_tipi"], k["gyazo_durum"]) == (GYAZO, "gyazo", "gyazo", "tamam")
    assert tetik == [k["id"]]
    assert not gyazosuz(tum_metinler(fake))


def test_gorsel_modu_gecersiz_baglanti_lead_id_olmaz_gyazo_demez(setup):
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(10, 10, "https://gyazo.com/kisa"))
    s = session(ayar, bot) or {}
    assert s.get("step") != "lead_confirm" and s.get("source_type") not in ("yazili", "gyazo")
    assert fake.texts()[-1] and "gyazo" not in fake.texts()[-1].lower()


def test_gorsel_modu_aciklamali_gorsel_ve_yarim_yeni(setup):
    ayar, fake, bot, _ = setup
    giris(bot)
    upd = foto(10, 10)
    upd["message"]["caption"] = GYAZO
    feed(bot, upd)
    s = session(ayar, bot)
    assert s["save_mode"] == "gyazo" and s["gyazo_url"] == GYAZO and not s.get("conversion_job_key")
    # akış ortasında gelen bağlantı: yarım ekranı → "yeni" → Gyazo bağlantılı kanıt
    feed(bot, message(11, 11, "https://gyazo.com/" + KIM2))
    s = session(ayar, bot)
    assert s["step"] == "yarim"
    feed(bot, callback(12, s["ui_message_id"], "yarim:yeni"))
    s = session(ayar, bot)
    assert (s["source_type"], s["gyazo_link"]) == ("gyazo", "https://gyazo.com/" + KIM2)
    s = akis(ayar, bot, 13)
    feed(bot, callback(30, s["ui_message_id"], "confirm"))
    assert q(ayar, "SELECT link FROM kayitlar")[0]["link"] == "https://gyazo.com/" + KIM2
    assert not gyazosuz(tum_metinler(fake))


# ------------------------------------------------------------------ (e) "Ekleyenden görsel iste"
def _istek(ayar, bot, kid):
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE kayitlar SET gyazo_durum='hatali' WHERE id=?", (kid,))
        bot_bildirim.gorsel_iste_kuyruga(conn, conn.execute("SELECT * FROM kayitlar WHERE id=?", (kid,)).fetchone())
    conn.close()
    bot.process_bildirimler()
    return q(ayar, "SELECT message_id FROM bot_giden WHERE tur='gorsel_iste' ORDER BY id DESC")[0]["message_id"]


def test_gorsel_modu_gorsel_iste_gyazo_demez_ve_gorsel_yaniti_islenir(setup, monkeypatch):
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(10, 10, GYAZO))
    s = akis(ayar, bot, 11)
    feed(bot, callback(20, s["ui_message_id"], "confirm"))
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    assert bot_bildirim.gorsel_iste_metni(kid) == ("<b>Kayıt %d</b> için görsel yeniden gerekiyor.\n"
                                                    "Görseli bu mesaja <b>yanıt olarak</b> gönderin." % kid)
    mid = _istek(ayar, bot, kid)
    assert q(ayar, "SELECT metin FROM bot_giden WHERE tur='gorsel_iste'")[0]["metin"] == bot_bildirim.gorsel_iste_metni(kid)
    # bağlantı olmayan metin yanıtı: Gyazo'dan söz etmeden görsel istenir
    y = message(30, 30, "tamam")
    y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    assert "Görseli bu mesaja <b>yanıt olarak</b> gönderin" in fake.texts()[-1]
    # aynı (açılmayan) bağlantı: istek açık kalır, Gyazo sözcüğü yok
    y = message(31, 31, GYAZO)
    y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    assert "zaten var ve açılmıyor" in fake.texts()[-1]
    # görselle yanıt, anahtar kurulu: dosya yazılır, yükleme işi açılır
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-anahtar")
    sahte_gyazo(monkeypatch)
    y = foto(40, 40, "f3", "u3")
    y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    assert fake.texts()[-1] == "Teşekkürler, kayıt %d güncellendi." % kid
    k = tek(ayar, kid)
    assert k["gorsel_dosya"] and (Path(ayar["GORSEL_KLASOR"]) / k["gorsel_dosya"]).is_file() and k["gyazo_durum"] == "bekliyor"
    assert q(ayar, "SELECT COUNT(*) n FROM donusum_isleri WHERE record_id=?", kid)[0]["n"] == 1
    assert q(ayar, "SELECT COUNT(*) n FROM kayitlar")[0]["n"] == 1
    assert not gyazosuz(tum_metinler(fake))


def test_gyazo_once_gorsel_iste_metni_degismez(env, monkeypatch):
    monkeypatch.setenv("TELEGRAM_KANIT_MODU", "gyazo_once")
    assert bot_bildirim.gorsel_iste_metni(7) == ("<b>Kayıt 7</b> için Gyazo bağlantısı açılmıyor.\n"
                                                  "Yeni Gyazo bağlantısını ya da görseli bu mesaja <b>yanıt olarak</b> gönderin.")


# ------------------------------------------------------------------ (g) sonuç bildirimi yalnız TELEGRAM_GYAZO_SONUC_BILDIR=1 ile
@pytest.mark.parametrize("basarili", [True, False])
def test_gorsel_modu_sonuc_bildirimi_varsayilan_sessiz(setup, monkeypatch, basarili):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-anahtar")
    sahte_gyazo(monkeypatch, basarili)
    giris(bot)
    feed(bot, foto(10, 10))
    s = akis(ayar, bot, 11)
    feed(bot, callback(20, s["ui_message_id"], "confirm"))
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    n = len(fake.texts())
    for _ in range(3):
        bot.process_conversion_jobs()
        bot.process_outbox()
    assert fake.texts()[n:] == []
    assert tek(ayar, kid)["gyazo_durum"] == ("tamam" if basarili else "bekliyor")


@pytest.mark.parametrize("basarili", [True, False])
def test_gorsel_modu_sonuc_bildir_acikken_gider(setup, monkeypatch, basarili):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-anahtar")
    monkeypatch.setenv("TELEGRAM_GYAZO_SONUC_BILDIR", "1")
    sahte_gyazo(monkeypatch, basarili)
    giris(bot)
    feed(bot, foto(10, 10))
    s = akis(ayar, bot, 11)
    n = len(fake.texts())
    feed(bot, callback(20, s["ui_message_id"], "confirm"))
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    # 2.6.1 düzeltme: SONUC_BILDIR=1 yalnız sonuç mesajlarını açar; onay yine 2.5.7 metnidir, Gyazo demez.
    onay = fake.texts()[n:]
    assert onay and all("Gyazo" not in t for t in onay)
    assert any(t.startswith("<b>✅ Kanıtınız panele işlendi, teşekkürler.</b>\nKayıt: <code>%d</code>" % kid) for t in onay)
    for _ in range(3):
        bot.process_conversion_jobs()
        bot.process_outbox()
    if basarili:
        assert "<b>Gyazo bağlantısı kayda eklendi.</b>\nKayıt: <code>%d</code>" % kid in fake.texts()
    else:
        assert bot_modul.GYAZO_HENUZ_EKLENEMEDI.format(kid=kid) in fake.texts()


# ------------------------------------------------------------------ (f) Çalışma ayarları
def test_ayarlar_gorsel_secenegi_ve_dogrulama():
    from app import ayarlar
    a = ayarlar.SOZLUK["TELEGRAM_KANIT_MODU"]
    assert a.varsayilan == "gorsel"
    assert [s[0] for s in a.secenekler] == ["gorsel", "gyazo_once", "yalniz_gyazo", "serbest"]
    for mod in ("gorsel", "gyazo_once", "yalniz_gyazo", "serbest"):
        assert ayarlar.dogrula("TELEGRAM_KANIT_MODU", mod) == mod
    with pytest.raises(ValueError):
        ayarlar.dogrula("TELEGRAM_KANIT_MODU", "gyazo")
    for parca in ("gorsel (varsayılan)", "gyazo_once", "yalniz_gyazo", "serbest", "2.5.7"):
        assert parca in a.yardim


def mod(a):
    conn = db.baglan(a["DB"])
    try:
        return go.kanit_modu(conn)
    finally:
        conn.close()


def test_ayarlar_sayfasinda_gorsel_secenegi(web, monkeypatch):
    c, a = web
    monkeypatch.delenv("TELEGRAM_KANIT_MODU", raising=False)
    sahip_web(a)
    login(c)
    html = c.get("/yonetim/ayarlar").get_data(as_text=True)
    assert 'value="gorsel"' in html and "bot Gyazo&#39;dan hiç söz etmez" in html.replace("&#x27;", "&#39;").replace("'", "&#39;")
    r = c.post("/yonetim/ayarlar", data={"csrf": csrf(c), "ad": "TELEGRAM_KANIT_MODU", "deger": "gyazo_once"})
    assert r.status_code == 302
    assert mod(a) == "gyazo_once"
    r = c.post("/yonetim/ayarlar", data={"csrf": csrf(c), "ad": "TELEGRAM_KANIT_MODU", "deger": "gorsel"})
    assert r.status_code == 302 and mod(a) == "gorsel"
    kayitli = db.baglan(a["DB"])
    try:
        assert kayitli.execute("SELECT deger FROM ayarlar WHERE anahtar='ayar:TELEGRAM_KANIT_MODU'").fetchone()[0] == "gorsel"
    finally:
        kayitli.close()
    r = c.post("/yonetim/ayarlar", data={"csrf": csrf(c), "ad": "TELEGRAM_KANIT_MODU", "deger": "baska"})
    assert r.status_code == 400
    r = c.post("/yonetim/ayarlar", data={"csrf": csrf(c), "ad": "TELEGRAM_KANIT_MODU", "islem": "sil"})
    assert r.status_code == 302 and mod(a) == "gorsel"
