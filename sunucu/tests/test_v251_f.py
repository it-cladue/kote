# -*- coding: utf-8 -*-
"""2.5.1-F — Panel kategorisi (PANEL_EKLEME_KATEGORI, varsayılan SMS) yalnız panelden eklenir; Telegram botu bu
kategoriyi hiç sunmaz: kategori klavyesi, Lead akışı, ⚡ Son kullanılan kısayolu, /kategori_liste ve elle üretilmiş
'k:' düğmesi. Katalog verisi (SMS etkin + bağlı) ve panelden ekleme değişmez. Telegram sahte istemciyle taklit edilir."""
from __future__ import annotations

import pytest

from app import db, katalog
from tests.test_bot import callback, feed, message, session
from tests.test_v240_bot import foto, giris, yap_bot
from tests.test_web import web, login  # noqa: F401
from tests.test_panel_kanit_ekle_236 import gonder, istemci, kayit


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setenv("BOT_PASSWORD", "parola")
    monkeypatch.setenv("ADMIN_PASSWORD", "yonetici")
    monkeypatch.setenv("ADMIN_IDS", "1")
    monkeypatch.setenv("BOT_ONAY_TOPLAMA_SN", "0")
    for key in ("BOT_GYAZO_SOR", "PANEL_EKLEME_KATEGORI"):
        monkeypatch.delenv(key, raising=False)
    ayar = {"DB": str(tmp_path / "panel.db"), "BOT_KLASOR": str(tmp_path), "GORSEL_KLASOR": str(tmp_path / "medya"),
            "LOG_DOSYA": str(tmp_path / "bot.log"), "MAX_GORSEL_BYTES": 10 * 1024 * 1024,
            "PROJELER": ["PP", "PA", "OF", "HI", "VI", "GA"]}
    fake, bot = yap_bot(ayar)
    return ayar, fake, bot


def son_klavye(fake):
    kb = [p for m, p in fake.calls if m in ("sendMessage", "editMessageText") and p.get("reply_markup")][-1]
    return [b for row in kb["reply_markup"]["inline_keyboard"] for b in row]


def son_metin(fake):
    return [p.get("text", "") for m, p in fake.calls if m in ("sendMessage", "editMessageText")][-1]


def sms_hazir(ayar):
    conn = db.baglan(ayar["DB"])
    try:
        kat = katalog.panel_kategori(conn)
        assert kat["code"] == "sms" and kat["aktif"] == 1  # katalogda etkin ve projeye bağlı kalır
        assert conn.execute("SELECT COUNT(*) FROM proje_kategorileri WHERE kategori_code='sms' "
                            "AND proje_code='HI' AND aktif=1").fetchone()[0] == 1
    finally:
        conn.close()


def kategori_adimina(ayar, fake, bot, base=10, proje="p:HI"):
    giris(bot)
    feed(bot, foto(base, base))
    s = session(ayar, bot)
    assert s["step"] == "project"
    feed(bot, callback(base + 1, s["ui_message_id"], proje))
    s = session(ayar, bot)
    assert s["step"] == "category"
    return s


def test_kategori_klavyesinde_sms_yok_digerleri_var(setup):
    ayar, fake, bot = setup
    kategori_adimina(ayar, fake, bot)
    sms_hazir(ayar)
    datas = [b["callback_data"] for b in son_klavye(fake)]
    etiketler = [b["text"].casefold() for b in son_klavye(fake)]
    assert "k:sms" not in datas and "sms" not in etiketler
    assert "k:hgst" in datas and "k:ark" in datas and "back:project" in datas


def test_elle_k_sms_reddedilir_akis_kategori_adiminda_kalir(setup):
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:sms"))
    s = session(ayar, bot)
    assert s["step"] == "category" and not s.get("category_code")
    assert "Bu kategori yalnız panelden eklenir." in son_metin(fake)
    datas = [b["callback_data"] for b in son_klavye(fake)]
    assert "k:hgst" in datas and "k:sms" not in datas
    # Aynı oturumda başka kategori seçilebilir.
    feed(bot, callback(21, s["ui_message_id"], "k:hgst"))
    assert session(ayar, bot)["category_code"] == "hgst"


def test_son_kullanilan_sms_ise_kisayol_onerilmez(setup):
    ayar, fake, bot = setup
    giris(bot)
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        conn.execute("INSERT INTO kayitlar(anahtar,proje,kategori,kategori_code,ekleyen_id,tarih) VALUES(?,?,?,?,?,?)",
                     ("tg:x:1:999", "HI", "SMS", "sms", "1", "2026-11-01 10:00:00"))
    conn.close()
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    assert s["step"] == "project"
    datas = [b["callback_data"] for b in son_klavye(fake)]
    assert "son:kullan" not in datas
    # Eski bir mesajdaki kısayol düğmesine basılsa da SMS seçilmez.
    feed(bot, callback(11, s["ui_message_id"], "son:kullan"))
    s = session(ayar, bot)
    assert s.get("category_code") != "sms" and s["step"] in ("project", "category")


def test_lead_akisinda_sms_yok(setup):
    ayar, fake, bot = setup
    giris(bot)
    feed(bot, message(10, 10, "LEAD-007"))
    s = session(ayar, bot)
    feed(bot, callback(11, s["ui_message_id"], "lead:ok"))
    s = session(ayar, bot)
    feed(bot, callback(12, s["ui_message_id"], "p:HI"))
    s = session(ayar, bot)
    assert s["step"] == "category"
    datas = [b["callback_data"] for b in son_klavye(fake)]
    assert "k:sms" not in datas and "k:hgst" in datas


def test_kategori_liste_komutunda_sms_yok(setup):
    ayar, fake, bot = setup
    giris(bot)
    feed(bot, message(5, 5, "/admin"))
    feed(bot, message(6, 6, "yonetici"))
    feed(bot, message(7, 7, "/kategori_liste"))
    metin = son_metin(fake)
    assert "KATEGORİLER" in metin and "<code>hgst</code>" in metin and "<code>sms</code>" not in metin


def test_baska_panel_kategorisi_adi_gizlenir_sms_gorunur(setup, monkeypatch):
    ayar, fake, bot = setup
    sms_hazir(ayar)  # SMS önceki sürümden kalmış, etkin ve bağlı
    monkeypatch.setenv("PANEL_EKLEME_KATEGORI", "hgst")
    s = kategori_adimina(ayar, fake, bot)
    datas = [b["callback_data"] for b in son_klavye(fake)]
    assert "k:hgst" not in datas and "k:sms" in datas and "k:ark" in datas
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    assert session(ayar, bot)["step"] == "category"
    assert "Bu kategori yalnız panelden eklenir." in son_metin(fake)


def test_panelden_ekleme_sms_kullanir_ve_katalog_notu(web):
    c, a = web
    k = istemci()
    r = gonder(k)
    assert r.status_code == 200, r.data[:300]
    row = kayit(a, r.json["id"])
    assert (row["kategori"], row["kategori_code"]) == ("SMS", "sms")
    html = k.get("/yonetim/katalog").get_data(as_text=True)
    assert html.count("yalnız panelden eklenir; botta görünmez") == 1
    i = html.index("yalnız panelden eklenir; botta görünmez")
    assert "<code>sms</code>" in html[max(0, i - 600):i]


# ---- 2.5.1-F (2. tur): güncellemeden önce SMS seçilmiş, açık kalmış oturumlar ----------------------------------

def _oturum_yaz(ayar, bot, s):
    import json
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE tg_oturumlar SET veri=? WHERE bot_id=? AND user_id='1'", (json.dumps(s), bot.bot_id))
    conn.close()


def _sms_yap(ayar, bot, **ek):
    """2.5.0 davranışını taklit eder: kategori adımı geçilmiş oturuma SMS yazılır."""
    s = session(ayar, bot)
    s.update({"category_code": "sms", "category_label": "SMS", "category_mode": "tek_uye", "category_revision": 1}, **ek)
    _oturum_yaz(ayar, bot, s)
    return s


def _ilerle(ayar, fake, bot, n, hedef=("summary",)):
    for _ in range(10):
        s = session(ayar, bot)
        if not s or s["step"] in hedef or s["step"] == "category":
            return n
        if s["step"] in ("question", "personel", "member", "ana"):
            feed(bot, message(n, n, "ABC123"))
        elif s["step"] == "tip":
            feed(bot, callback(n, s["ui_message_id"], "t:sessiz"))
        else:
            return n
        n += 1
    return n


def _kategori_adimina_dondu(ayar, fake, bot):
    s = session(ayar, bot)
    assert s["step"] == "category", s["step"]
    for key in ("category_code", "category_label", "category_mode", "category_revision", "questions",
                "question_snapshot", "answers", "question_index", "personel", "uye_id", "ana_uye_id", "tip"):
        assert key not in s, key
    assert s["project"] == "HI"
    assert "Bu kategori yalnız panelden eklenir; başka bir kategori seçin." in son_metin(fake)
    datas = [b["callback_data"] for b in son_klavye(fake)]
    assert "k:sms" not in datas and "k:hgst" in datas
    return s


def _kayit_sayisi(ayar, kod=None):
    conn = db.baglan(ayar["DB"])
    try:
        if kod:
            return conn.execute("SELECT COUNT(*) FROM kayitlar WHERE kategori_code=?", (kod,)).fetchone()[0]
        return conn.execute("SELECT COUNT(*) FROM kayitlar").fetchone()[0]
    finally:
        conn.close()


def _gelen_durumlari(ayar):
    conn = db.baglan(ayar["DB"])
    try:
        return [r[0] for r in conn.execute("SELECT durum FROM tg_gelen")]
    finally:
        conn.close()


def test_ozette_sms_kalmis_oturum_onaylaninca_kategori_adimina_doner(setup):
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    n = _ilerle(ayar, fake, bot, 30)
    assert session(ayar, bot)["step"] == "summary"
    s = _sms_yap(ayar, bot, personel="ABC123", uye_id="ABC123")
    once = _kayit_sayisi(ayar)
    bot._durable_insert([callback(n, s["ui_message_id"], "confirm")])
    assert bot.process_pending() == 1
    s = _kategori_adimina_dondu(ayar, fake, bot)
    assert _kayit_sayisi(ayar) == once and _kayit_sayisi(ayar, "sms") == 0
    assert all(d == "tamam" for d in _gelen_durumlari(ayar)), _gelen_durumlari(ayar)
    import pathlib
    log = pathlib.Path(ayar["LOG_DOSYA"])
    assert "tekrar" not in (log.read_text(encoding="utf-8") if log.exists() else "")
    # Hazırlanan final kopyası kalmaz; bekleyen görsel korunur ve akış başka kategoriyle tamamlanır.
    medya = pathlib.Path(ayar["GORSEL_KLASOR"])
    assert not [p for p in medya.rglob("*") if p.is_file() and p.parent.name != "pending"]
    feed(bot, callback(n + 1, s["ui_message_id"], "k:hgst"))
    n = _ilerle(ayar, fake, bot, n + 2)
    s = session(ayar, bot)
    feed(bot, callback(n, s["ui_message_id"], "confirm"))
    assert session(ayar, bot) is None and _kayit_sayisi(ayar, "hgst") == 1


def test_personel_adiminda_sms_kalmis_oturum_metinde_kategori_adimina_doner(setup):
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    assert session(ayar, bot)["step"] == "personel"
    _sms_yap(ayar, bot)
    feed(bot, message(30, 30, "ABC123"))
    _kategori_adimina_dondu(ayar, fake, bot)
    assert _kayit_sayisi(ayar, "sms") == 0


def test_personel_adiminda_sms_kalmis_oturum_dugmede_kategori_adimina_doner(setup):
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    s = _sms_yap(ayar, bot)
    feed(bot, callback(30, s["ui_message_id"], "cancel"))  # adım dışı düğme bile önce kategoriye döndürür
    _kategori_adimina_dondu(ayar, fake, bot)


def test_yarim_kayit_sms_devam_ve_start_kategori_adimina_doner(setup):
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    n = _ilerle(ayar, fake, bot, 30)
    s = _sms_yap(ayar, bot, step="yarim", yarim_onceki="summary", bekleyen_metin="LEAD-9", bekleyen_mesaj_id=29)
    # Kalıcı yarım kayıt: /start özeti değil kategori adımını gösterir.
    feed(bot, message(n, n, "/start"))
    s = _kategori_adimina_dondu(ayar, fake, bot)
    assert s.get("step") == "category"
    # Yarım ekranından "Devam" seçilse de özete değil kategori adımına dönülür.
    s = _sms_yap(ayar, bot, step="yarim", yarim_onceki="summary", bekleyen_metin="LEAD-9", bekleyen_mesaj_id=29)
    feed(bot, callback(n + 1, s["ui_message_id"], "yarim:devam"))
    _kategori_adimina_dondu(ayar, fake, bot)
    assert _kayit_sayisi(ayar, "sms") == 0


def test_normal_hgst_akisi_etkilenmez(setup):
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    n = _ilerle(ayar, fake, bot, 30)
    s = session(ayar, bot)
    assert s["step"] == "summary" and s["category_code"] == "hgst"
    feed(bot, message(n, n, "/start"))
    assert session(ayar, bot)["step"] == "summary"
    s = session(ayar, bot)
    feed(bot, callback(n + 1, s["ui_message_id"], "confirm"))
    assert session(ayar, bot) is None and _kayit_sayisi(ayar, "hgst") == 1
    assert "panelden" not in son_metin(fake) and "Kanıtınız" in son_metin(fake)


def _etiketleri_degistir(ayar):
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE kategoriler SET label='Kısa Mesaj' WHERE code='sms'")
        conn.execute("UPDATE kategoriler SET label='kısa mesaj' WHERE code='hgst'")
    conn.close()


def test_ayni_adli_gorunur_kategori_engellenmez(setup):
    """Panel kategorisi yeniden adlandırılmış ve botun sunduğu başka bir kategori aynı adı taşıyor olsa da o kategori
    kodla seçilir ve akış sonuna kadar yürür (ad eşleşmesi yalnız çözülemeyen eski kodlar için)."""
    ayar, fake, bot = setup
    _etiketleri_degistir(ayar)
    s = kategori_adimina(ayar, fake, bot)
    datas = [b["callback_data"] for b in son_klavye(fake)]
    assert "k:hgst" in datas and "k:sms" not in datas
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    assert session(ayar, bot)["step"] != "category"
    n = _ilerle(ayar, fake, bot, 30)
    s = session(ayar, bot)
    assert s["step"] == "summary" and s["category_code"] == "hgst", s["step"]
    assert "panelden" not in son_metin(fake)
    feed(bot, callback(n + 1, s["ui_message_id"], "confirm"))
    assert session(ayar, bot) is None and _kayit_sayisi(ayar, "hgst") == 1


def test_eski_kod_ad_eslesmesiyle_yakalanir(setup):
    """Kodu artık katalogda olmayan ama adı panel kategorisi olan eski oturum yine kategori adımına döner."""
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    s = _sms_yap(ayar, bot, category_code="eski_sms_kod", category_label="Sms")
    feed(bot, message(30, 30, "ABC123"))
    _kategori_adimina_dondu(ayar, fake, bot)


def test_cikis_dugmeleri_panel_denetiminden_once_calisir(setup):
    """'İptal et ve yeni başla' ve 'Başa dön' eski akışı terk eder; SMS'li oturumda da kategori adımına hapsolmaz."""
    ayar, fake, bot = setup
    s = kategori_adimina(ayar, fake, bot)
    feed(bot, callback(20, s["ui_message_id"], "k:hgst"))
    n = _ilerle(ayar, fake, bot, 30)
    s = _sms_yap(ayar, bot, step="yarim", yarim_onceki="summary", bekleyen_metin="LEAD-9", bekleyen_mesaj_id=29)
    feed(bot, callback(n + 1, s["ui_message_id"], "yarim:yeni"))
    s = session(ayar, bot)
    assert s is not None and s["step"] not in ("category", "summary", "yarim"), s["step"]  # yeni Lead akışı başladı
    assert "panelden" not in son_metin(fake)
    feed(bot, message(n + 2, n + 2, "/iptal"))
    feed(bot, foto(n + 10, n + 10))  # giriş açık; yeni görselle proje ve kategori adımı
    s = session(ayar, bot)
    feed(bot, callback(n + 11, s["ui_message_id"], "p:HI"))
    s = session(ayar, bot)
    assert s["step"] == "category"
    feed(bot, callback(n + 12, s["ui_message_id"], "k:hgst"))
    s = _sms_yap(ayar, bot, step="cancel_menu")
    feed(bot, callback(n + 13, s["ui_message_id"], "cancel:start"))
    s = session(ayar, bot)
    assert s is None or s["step"] in _basa_don_adimlari(), s
    assert "panelden" not in son_metin(fake)
    assert _kayit_sayisi(ayar) == 0


def _basa_don_adimlari():
    return ("idle", "project", "storage", None, "")

