# -*- coding: utf-8 -*-
"""2.6.0-Q — Gyazo öncelikli kanıt: Telegram akışı (gyazo_once / yalniz_gyazo / serbest), otomatik yükleme ve bekleyen kuyruğu,
kalıcı sunucu kopyası (10 dakika kuralı, link değişince bağlamama), expected_link, belirsiz/hata kuralları, gece işi, şema, CLI.
Telegram ve Gyazo tamamen sahte; hiçbir testte dış ağ çağrısı yok."""
from __future__ import annotations

import io
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

from app import bot as bot_modul
from app import db, donusum_isleri, gorsel, gyazo, gyazo_oncelik as go
from tests.test_bot import FakeResponse, callback, feed, message, session
from tests.test_v240_bot import foto, giris, q, yap_bot

KIM = "0123456789abcdef0123456789abcdef"
KIM2 = "fedcba9876543210fedcba9876543210"
GYAZO = "https://gyazo.com/" + KIM
ROOT = Path(__file__).resolve().parents[1]


def jpeg(renk=(200, 30, 30)):
    b = io.BytesIO()
    Image.new("RGB", (8, 8), renk).save(b, "JPEG")
    return b.getvalue()


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("BOT_PASSWORD", "parola")
    monkeypatch.setenv("ADMIN_PASSWORD", "yonetici")
    monkeypatch.setenv("ADMIN_IDS", "1")
    for key in ("BOT_GYAZO_SOR", "BOT_ONAY_BILDIRIMI", "BOT_SILME_BILDIRIMI", "BOT_SORU_BILDIRIMI", "BOT_BILDIRIM_MAX_DENEME",
                "GYAZO_TOKEN", "TELEGRAM_KANIT_MODU", "TELEGRAM_GYAZO_OTOMATIK", "GYAZO_KOPYA_OTOMATIK", "GYAZO_YUKLEME_DAKIKA",
                "GYAZO_INDIRME_DAKIKA", "GYAZO_HATALI_ESIK", "TELEGRAM_GYAZO_SONUC_BILDIR"):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("BOT_ONAY_TOPLAMA_SN", "0")
    # 2.6.1: varsayılan mod 'gorsel' oldu; bu dosya gyazo_once akışını sınar (ayar açıkça yazılı). gorsel modu:
    # tests/test_v261_gorsel_modu.py. Modu değiştiren testler (yalniz_gyazo, serbest) bunu kendileri ezer.
    monkeypatch.setenv("TELEGRAM_KANIT_MODU", "gyazo_once")


@pytest.fixture
def setup(tmp_path, env, monkeypatch):
    ayar = {"DB": str(tmp_path / "panel.db"), "BOT_KLASOR": str(tmp_path), "GORSEL_KLASOR": str(tmp_path / "medya"),
            "LOG_DOSYA": str(tmp_path / "bot.log"), "MAX_GORSEL_BYTES": 10 * 1024 * 1024, "ONBELLEK": str(tmp_path / "tmp"),
            "PROJELER": ["PP", "PA", "OF", "HI", "VI", "GA"]}
    fake, bot = yap_bot(ayar)
    tetik = []
    monkeypatch.setattr(bot, "_gyazo_kopya_tetikle", lambda kid: tetik.append(int(kid)))
    return ayar, fake, bot, tetik


def akis(ayar, bot, uid0):
    """proje → HGST → personel → üye → (özet) Onayla."""
    s = session(ayar, bot)
    feed(bot, callback(uid0, s["ui_message_id"], "p:PP"))
    s = session(ayar, bot)
    feed(bot, callback(uid0 + 1, s["ui_message_id"], "k:hgst"))
    feed(bot, message(uid0 + 2, uid0 + 2, "P-1"))
    feed(bot, message(uid0 + 3, uid0 + 3, "ÜYE-%d" % uid0))
    s = session(ayar, bot)
    assert s["step"] == "summary", s
    return s


def onayla(bot, ayar, s, uid):
    feed(bot, callback(uid, s["ui_message_id"], "confirm"))


def yeni_cozucu(ayar):
    for k, v in (("ARSIV_KLASOR", str(Path(ayar["BOT_KLASOR"]) / "telegram_gorseller")), ("GYAZO_PROXY", "1")):
        ayar.setdefault(k, v)
    Path(ayar["GORSEL_KLASOR"]).mkdir(parents=True, exist_ok=True)
    return gorsel.GorselCozucu(ayar, ayar["ONBELLEK"])


def kayit_ekle(ayar, **cols):
    cols.setdefault("anahtar", "test:%s" % os.urandom(4).hex())
    cols.setdefault("proje", "PP")
    cols.setdefault("tarih", (datetime.now() - timedelta(hours=1)).strftime("%Y-%m-%d %H:%M:%S"))
    conn = db.baglan(ayar["DB"])
    try:
        with db.transaction(conn):
            return conn.execute("INSERT INTO kayitlar(" + ",".join(cols) + ") VALUES(" + ",".join("?" * len(cols)) + ")",
                                list(cols.values())).lastrowid
    finally:
        conn.close()


def tek(ayar, kid):
    return q(ayar, "SELECT * FROM kayitlar WHERE id=?", kid)[0]


# ------------------------------------------------------------------ 1-2: Gyazo bağlantısıyla kanıt
def test_gyazo_link_ile_kanit_baslar(setup):
    ayar, fake, bot, tetik = setup
    giris(bot)
    assert bot_modul.KARSILAMA_GYAZO_ONCE in fake.texts()[-1]  # gyazo_once karşılaması (2.6.1'de açıkça seçilen mod)
    feed(bot, message(10, 10, GYAZO))
    s = session(ayar, bot)
    assert (s["source_type"], s["step"], s["gyazo_link"]) == ("gyazo", "project", GYAZO)
    assert "Gyazo bağlantısı alındı" in fake.texts()[-1]
    s = akis(ayar, bot, 11)
    assert "Gyazo bağlantısı (sunucuya da kopyalanacak)" in fake.texts()[-1]
    onayla(bot, ayar, s, 20)
    k = q(ayar, "SELECT * FROM kayitlar")[0]
    # Bağlantıyla gelen kayıt 'tamam' (yüklenecek şey yok); sunucu kopyası eksikliği 'kopyasiz' ile ayrı izlenir (koordinatör kararı 1).
    assert (k["link"], k["link_turu"], k["gorsel_dosya"], k["giris_tipi"], k["gyazo_durum"]) == (GYAZO, "gyazo", None, "gyazo", "tamam")
    assert tetik == [k["id"]]  # kopya commit sonrası (transaction dışında) tetiklendi
    assert any("panele işlendi" in t and "Kayıt: <code>%d</code>" % k["id"] in t for t in fake.texts())
    assert q(ayar, "SELECT COUNT(*) n FROM donusum_isleri")[0]["n"] == 0  # ağ işi yok


@pytest.mark.parametrize("metin", ["https://gyazo.com/abc", "http://gyazo.com/" + KIM, "https://notgyazo.com/" + KIM,
                                   "gyazo.com/" + KIM, "https://gyazo.com/" + KIM[:31]])
def test_gecersiz_gyazo_link_reddedilir(setup, metin):
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(10, 10, metin))
    assert fake.texts()[-1] == bot_modul.GYAZO_GECERSIZ
    s = session(ayar, bot)
    assert not s or s.get("source_type") != "gyazo"


def test_ayni_gyazo_baglantisi_mukerrer_uyarisi(setup):
    ayar, fake, bot, _ = setup
    eski = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", tarih=db.simdi())
    giris(bot)
    feed(bot, message(10, 10, GYAZO))
    s = session(ayar, bot)
    feed(bot, callback(11, s["ui_message_id"], "p:PP"))
    s = session(ayar, bot)
    feed(bot, callback(12, s["ui_message_id"], "k:hgst"))
    feed(bot, message(13, 13, "P-1"))
    feed(bot, message(14, 14, "ÜYE-YENI"))
    assert session(ayar, bot)["step"] == "dup_warn"
    assert "Bu Gyazo bağlantısı #%d kaydında zaten var. Yine de kaydet?" % eski in fake.texts()[-1]


def test_gyazo_link_dogrula_ortak_islev():
    assert gorsel.gyazo_link_dogrula(GYAZO) == (GYAZO, KIM)
    assert gorsel.gyazo_link_dogrula("https://i.gyazo.com/%s.png" % KIM.upper()) == (GYAZO, KIM)
    assert gorsel.gyazo_link_dogrula("https://t.gyazo.com/teams/x/%s" % KIM) == (GYAZO, KIM)
    for kotu in ("http://gyazo.com/" + KIM, "https://img.snappark.net/s/abc/raw/", "https://gyazo.com/" + KIM + '"><svg>',
                 "https://user@gyazo.com/" + KIM, "https://teamzone.gyazo.com/" + KIM, None, ""):
        assert gorsel.gyazo_link_dogrula(kotu) is None, kotu


# ------------------------------------------------------------------ 3-4: kalıcı kopya ve 10 dakika kuralı
def _sahte_indir(c, govde=None, durum=200, yan_etki=None):
    istekler = []

    def getir(url):
        istekler.append(url)
        if yan_etki:
            yan_etki()
        c._gyazo_son_durum = durum
        return govde if durum == 200 else None
    c._gyazo_getir = getir
    return istekler


def test_kalici_kopya_on_dakika_kurali_ve_surum_degismez(setup):
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    istek = _sahte_indir(c, jpeg())
    taze = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", tarih=db.simdi(), gyazo_durum="bekliyor", surum=1, guncelleme="2026-01-01 00:00:00")
    conn = db.baglan(ayar["DB"])
    try:
        assert c.kalici_kopyala({"id": taze}, conn=conn)["durum"] == "taze"   # 10 dakikadan yeni: bağlanmaz
        assert tek(ayar, taze)["gorsel_kopya"] is None and len(istek) == 1     # yalnız geçici görüntü (önbellek)
        an = datetime.now() + timedelta(minutes=11)
        sonuc = c.kalici_kopyala({"id": taze}, conn=conn, simdi=an)
        # Taze dönemde önbelleğe inen dosya kalıcı kopyaya kaynak OLMAZ (Ç4; görsel henüz hazır olmayabilir): yeniden indirilir.
        assert sonuc["durum"] == "baglandi" and len(istek) == 2
    finally:
        conn.close()
    k = tek(ayar, taze)
    assert k["gorsel_kopya"] == "gyazo_kopya/%s.jpg" % KIM and k["gyazo_durum"] == "tamam"
    assert (k["surum"], k["guncelleme"]) == (1, "2026-01-01 00:00:00")      # kanıt değişmedi
    assert (Path(ayar["GORSEL_KLASOR"]) / "gyazo_kopya" / (KIM + ".jpg")).is_file()
    # yerel_dosya sırası: kopya yerel kaynak sayılır
    assert c.yerel_dosya(dict(k))[0].endswith(KIM + ".jpg")


def test_kopya_link_degisince_baglanmaz(setup):
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    kid = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", gyazo_durum="bekliyor")

    def degistir():
        x = db.baglan(ayar["DB"])
        with db.transaction(x):
            x.execute("UPDATE kayitlar SET link=? WHERE id=?", ("https://gyazo.com/" + KIM2, kid))
        x.close()
    _sahte_indir(c, jpeg(), yan_etki=degistir)
    conn = db.baglan(ayar["DB"])
    try:
        assert c.kalici_kopyala({"id": kid}, conn=conn)["durum"] == "kopyalandi"
    finally:
        conn.close()
    assert tek(ayar, kid)["gorsel_kopya"] is None


def test_kopya_taramasi_on_dakika_sonra_baglar_ve_hata_sayar(setup, monkeypatch):
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    _sahte_indir(c, jpeg())
    yeni = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", tarih=db.simdi())
    eski = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo")
    conn = db.baglan(ayar["DB"])
    try:
        assert go.kopya_taramasi(conn, c) == 1
        assert tek(ayar, eski)["gorsel_kopya"] and tek(ayar, yeni)["gorsel_kopya"] is None
        assert go.kopya_taramasi(conn, c, an=datetime.now() + timedelta(minutes=11)) == 1
        assert tek(ayar, yeni)["gorsel_kopya"]
        # açılmayan bağlantı: 404 tek denemede 'hatali'
        olu = kayit_ekle(ayar, link="https://gyazo.com/" + KIM2, link_turu="gyazo")
        _sahte_indir(c, durum=404)
        go.kopya_taramasi(conn, c)
        assert tek(ayar, olu)["gyazo_durum"] == "hatali" and "404" in tek(ayar, olu)["gyazo_son_hata"]
        # GYAZO_KOPYA_OTOMATIK=0: tarama kopyalamaz
        monkeypatch.setenv("GYAZO_KOPYA_OTOMATIK", "0")
        kayit_ekle(ayar, link="https://gyazo.com/" + "1" * 32, link_turu="gyazo")
        assert go.kopya_taramasi(conn, c) == 0
    finally:
        conn.close()


def test_gyazo_kopya_dizini_indekse_ve_budamaya_girmez(setup):
    ayar, _, _, _ = setup
    ayar["GYAZO_ONBELLEK_MB"] = 0
    c = yeni_cozucu(ayar)
    kopya = Path(ayar["GORSEL_KLASOR"]) / "gyazo_kopya"
    kopya.mkdir(parents=True)
    (kopya / (KIM + ".jpg")).write_bytes(jpeg())
    c._dosya_zaman = c._indeks_zaman = 0
    c._yenile()
    assert (KIM + ".jpg") not in c._dosya_haritasi   # ad eşleştirme indeksine girmedi (D8)
    assert c.yerel_dosya({"link": GYAZO, "proje": "PP"}) == (None, "yok")
    c.gyazo_sinir_bayt = 1
    c.onbellek_temizle(zorla=True)
    assert (kopya / (KIM + ".jpg")).is_file()          # önbellek budaması kalıcı kopyaya dokunmaz


def test_yedek_kapsami_gorseller_klasoru():
    satir = [s for s in (ROOT / "deploy" / "kanit-yedek.sh").read_text(encoding="utf-8").splitlines() if "telegram_gorseller" in s]
    assert any("gorseller" in s.replace("telegram_gorseller", "") for s in satir)  # GORSEL_KLASOR/gyazo_kopya yedeğe girer
    assert gorsel.KOPYA_DIZINI == "gyazo_kopya"


# ------------------------------------------------------------------ 5-7: fotoğraf, anahtar, tarama
def _sahte_gyazo(monkeypatch, kimlik=KIM):
    cagri = []

    def upload(path, token=None, http=None):
        cagri.append(str(path))
        return {"ok": True, "image_id": kimlik, "image_url": "https://i.gyazo.com/%s.png" % kimlik, "http_status": 200}

    def verify(image_id, image_url, http=None):
        return {"ok": True, "url": "https://gyazo.com/" + image_id, "http_status": 200}
    monkeypatch.setattr(gyazo, "upload", upload)
    monkeypatch.setattr(gyazo, "verify", verify)
    return cagri


def test_foto_gyazo_once_anahtar_var(setup, monkeypatch):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-anahtar")
    cagri = _sahte_gyazo(monkeypatch)
    giris(bot)
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    assert s["step"] == "project" and s["save_mode"] == "gyazo" and s["conversion_job_key"]  # soru sorulmadı
    assert "Gyazo'ya biz yükleyeceğiz" in fake.texts()[-1]
    s = akis(ayar, bot, 11)
    onayla(bot, ayar, s, 20)
    k = q(ayar, "SELECT * FROM kayitlar")[0]
    assert k["gyazo_durum"] == "bekliyor" and k["gorsel_dosya"] and k["link"] is None
    # Koordinatör kararı 6: başarı bildirilmeyeceği için onay "sonucu ayrıca bildirilecek" demez.
    onay = [t for t in fake.texts() if "Kayıt: <code>%d</code>" % k["id"] in t][-1]
    assert "sonucu ayrıca bildirilecek" not in onay
    assert onay.endswith("Görseliniz sunucuda saklandı; Gyazo bağlantısı arka planda eklenecek.")
    n = len(fake.texts())
    bot.process_conversion_jobs()
    k = tek(ayar, k["id"])
    assert (k["link"], k["link_turu"], k["gyazo_durum"]) == (GYAZO, "gyazo", "tamam") and k["gorsel_dosya"] and cagri
    assert (Path(ayar["GORSEL_KLASOR"]) / k["gorsel_dosya"]).is_file()  # yerel dosya korunur
    bot.process_outbox()
    assert not any("kayda eklendi" in t for t in fake.texts()[n:])  # TELEGRAM_GYAZO_SONUC_BILDIR=0: başarı sessiz


def test_foto_anahtar_yok_bekliyor(setup):
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    assert s["save_mode"] == "local" and s.get("gyazo_anahtar_yok") and "Gyazo" not in fake.texts()[-1]
    s = akis(ayar, bot, 11)
    onayla(bot, ayar, s, 20)
    k = q(ayar, "SELECT * FROM kayitlar")[0]
    assert (k["gyazo_durum"], k["gyazo_son_hata"]) == ("bekliyor", go.ANAHTAR_YOK)
    assert q(ayar, "SELECT COUNT(*) n FROM donusum_isleri")[0]["n"] == 0   # iş açılmadı, 'hata'ya düşmedi
    son = [t for t in fake.texts() if "Kayıt: <code>%d</code>" % k["id"] in t][-1]
    assert "Görseliniz sunucuda saklandı." in son and "anahtar" not in son.lower() and "gyazo" not in son.lower()


def test_anahtar_kurulunca_tarama_yukler_ve_dakika_sinirina_uyar(setup, monkeypatch):
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    dosya = Path(ayar["GORSEL_KLASOR"]) / "a.jpg"
    dosya.write_bytes(jpeg())
    idler = [kayit_ekle(ayar, gorsel_dosya="a.jpg", gyazo_durum="bekliyor", gyazo_son_hata=go.ANAHTAR_YOK) for _ in range(3)]
    conn = db.baglan(ayar["DB"])
    try:
        assert go.yukleme_taramasi(conn, c) == 0                         # anahtar yok: iş açılmaz
        assert donusum_isleri.worker_step(conn, "w") is None               # anahtarsız işçi yükleme almaz
        monkeypatch.setenv("GYAZO_TOKEN", "sahte")
        monkeypatch.setenv("GYAZO_YUKLEME_DAKIKA", "2")
        assert go.yukleme_taramasi(conn, c) == 2
        assert go.yukleme_taramasi(conn, c) == 0                         # aynı dakika: sınır doldu (DB tabanlı sayaç)
        conn.execute("UPDATE donusum_isleri SET olusturma=?", ((datetime.now() - timedelta(minutes=2)).strftime("%Y-%m-%d %H:%M:%S"),))
        assert go.yukleme_taramasi(conn, c) == 1
        assert go.yukleme_taramasi(conn, c, an=datetime.now() + timedelta(minutes=5)) == 0  # açık işi olan kayda ikinci iş yok
        assert all(r["tetikleyen"] == "otomatik" for r in conn.execute("SELECT * FROM donusum_isleri"))
        assert tek(ayar, idler[0])["gyazo_son_hata"] is None
        # dakikalık tarama veritabanı zamanlayıcısıyla bir dakikada bir çalışır
        assert go.dakikalik_tarama(conn, c) is not None and go.dakikalik_tarama(conn, c) is None
    finally:
        conn.close()


def test_claim_anahtarsiz_yukleme_almaz_verify_alir(setup):
    ayar, _, _, _ = setup
    conn = db.baglan(ayar["DB"])
    try:
        donusum_isleri.enqueue(conn, None, "x", local_path="/tmp/yok.png", job_key="a")
        assert donusum_isleri.claim(conn, "w", upload_izinli=False) is None
        assert donusum_isleri.claim(conn, "w")["job_key"] == "a"
    finally:
        conn.close()


def test_retry_after_429(monkeypatch, tmp_path):
    yol = tmp_path / "a.png"
    Image.new("RGB", (4, 4)).save(yol)

    class Http:
        def post(self, *a, **k):
            r = FakeResponse({}, status=429)
            r.headers = {"Retry-After": "120"}
            r.close = lambda: None
            return r
    sonuc = gyazo.upload(yol, token="t", http=Http())
    assert sonuc["retryable"] and sonuc["retry_after"] == 120
    conn = db.baglan(str(tmp_path / "p.db"))
    try:
        job = donusum_isleri.enqueue(conn, None, "x", local_path=str(yol), job_key="r")
        donusum_isleri.worker_step(conn, "w", upload=lambda p: dict(sonuc), verify=lambda *a: {})
        row = conn.execute("SELECT * FROM donusum_isleri WHERE id=?", (job["id"],)).fetchone()
        assert row["durum"] == "tekrar" and row["next_try"] >= (datetime.now() + timedelta(seconds=100)).strftime("%Y-%m-%d %H:%M:%S")
    finally:
        conn.close()


# ------------------------------------------------------------------ 8-9: modlar
def test_yalniz_gyazo_modu_ciplak_foto_red_aciklamali_kabul(setup, monkeypatch):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("TELEGRAM_KANIT_MODU", "yalniz_gyazo")
    giris(bot)
    assert bot_modul.KARSILAMA_YALNIZ_GYAZO in fake.texts()[-1]
    feed(bot, foto(10, 10))
    assert fake.texts()[-1] == bot_modul.YALNIZ_GYAZO_RED
    assert session(ayar, bot) is None or session(ayar, bot).get("step") in (None, "idle")
    assert not list((Path(ayar["GORSEL_KLASOR"]) / "pending").glob("*.png"))  # geçici dosya silindi
    assert q(ayar, "SELECT COUNT(*) n FROM kayitlar")[0]["n"] == 0
    upd = foto(20, 20, "f2", "u2")
    upd["message"]["caption"] = "kanıt " + GYAZO
    feed(bot, upd)
    s = session(ayar, bot)
    assert s["save_mode"] == "gyazo" and s["gyazo_url"] == GYAZO and not s.get("conversion_job_key")
    s = akis(ayar, bot, 21)
    onayla(bot, ayar, s, 30)
    k = q(ayar, "SELECT * FROM kayitlar")[0]
    assert (k["link"], k["giris_tipi"], k["gyazo_durum"]) == (GYAZO, "gyazo", "tamam") and k["gorsel_dosya"]


def test_serbest_mod_2_5_7_ile_ayni(setup, monkeypatch):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("TELEGRAM_KANIT_MODU", "serbest")
    monkeypatch.setenv("BOT_GYAZO_SOR", "1")
    giris(bot)
    assert fake.texts()[-1] == "<b>Hoş geldiniz.</b> Görsel gönderin veya Lead ID yazın."
    feed(bot, message(5, 5, "/start"))
    assert fake.texts()[-1] == "Başlamak için görsel gönderin veya Lead ID yazın. /iptal ile mevcut akışı iptal edebilirsiniz."
    feed(bot, message(6, 6, GYAZO))
    assert "Bu akışta Gyazo linkinden otomatik görsel çekmiyorum" in fake.texts()[-1]
    feed(bot, message(7, 7, "/yardim"))
    assert fake.texts()[-1] == bot_modul.YARDIM_METNI
    feed(bot, foto(10, 10))
    assert session(ayar, bot)["step"] == "storage"  # 2.5.7: BOT_GYAZO_SOR=1 saklama sorusu


def test_gyazo_once_yardim_metni_dosya_olarak_onerir(setup):
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(5, 5, "/yardim"))
    t = fake.texts()[-1]
    assert "KISA REHBER" in t and "Gyazo bağlantısını" in t and "dosya olarak" in t and "/yanit" in t


def test_basarisiz_sonuc_bildirimi_kisa(setup, monkeypatch):
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-anahtar")
    monkeypatch.setattr(gyazo, "upload", lambda path, token=None, http=None: {"ok": False, "error": "Gyazo erişim anahtarı reddedildi.", "http_status": 403})
    giris(bot)
    feed(bot, foto(10, 10))
    s = akis(ayar, bot, 11)
    onayla(bot, ayar, s, 20)
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    bot.process_conversion_jobs()
    bot.process_outbox()
    beklenen = bot_modul.GYAZO_HENUZ_EKLENEMEDI.format(kid=kid)
    assert beklenen == "Kayıt <code>%d</code>: Gyazo bağlantısı henüz eklenemedi; görseliniz sunucuda güvende. Sizin bir şey yapmanız gerekmez." % kid
    assert beklenen in fake.texts()
    k = tek(ayar, kid)
    assert k["gyazo_durum"] == "bekliyor" and k["gyazo_deneme"] == 1 and "reddedildi" in k["gyazo_son_hata"]


# ------------------------------------------------------------------ 10-12: expected_link, belirsiz, hata eşiği, gece işi
def test_kopyadan_link_yenile_expected_link(setup, monkeypatch):
    ayar, _, _, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte")
    c = yeni_cozucu(ayar)
    kopya = Path(ayar["GORSEL_KLASOR"]) / "gyazo_kopya"
    kopya.mkdir(parents=True)
    (kopya / (KIM + ".jpg")).write_bytes(jpeg())
    a = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", gorsel_kopya="gyazo_kopya/%s.jpg" % KIM, gyazo_durum="hatali")
    b = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", gorsel_kopya="gyazo_kopya/%s.jpg" % KIM, gyazo_durum="hatali")
    conn = db.baglan(ayar["DB"])
    try:
        with db.transaction(conn):
            ja, _ = go.is_ac(conn, c, a, "testadmin", "panel")
            jb, _ = go.is_ac(conn, c, b, "testadmin", "panel")
        assert ja["expected_link"] == GYAZO and ja["expected_gorsel"] is None and ja["local_path"].endswith(KIM + ".jpg")
        with db.transaction(conn):  # b'nin bağlantısı arada değişti
            conn.execute("UPDATE kayitlar SET link='https://gyazo.com/%s' WHERE id=?" % ("2" * 32), (b,))
        up = lambda p: {"ok": True, "image_id": KIM2, "image_url": "https://i.gyazo.com/%s.jpg" % KIM2}
        ve = lambda i, u: {"ok": True, "url": "https://gyazo.com/" + i}
        for _ in range(4):
            donusum_isleri.worker_step(conn, "w", upload=up, verify=ve)
    finally:
        conn.close()
    ka, kb = tek(ayar, a), tek(ayar, b)
    assert (ka["link"], ka["gyazo_durum"], ka["gyazo_deneme"]) == ("https://gyazo.com/" + KIM2, "tamam", 0)
    assert kb["link"] == "https://gyazo.com/" + "2" * 32 and kb["gyazo_durum"] == "hatali"
    assert q(ayar, "SELECT uygulama_durumu FROM donusum_isleri WHERE record_id=?", b)[0]["uygulama_durumu"] == "uygulanmadi"


def test_belirsiz_otomatik_tekrar_yok_ve_uc_hata_sonra_hatali(setup, monkeypatch):
    ayar, _, _, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte")
    monkeypatch.setenv("GYAZO_YUKLEME_DAKIKA", "60")
    c = yeni_cozucu(ayar)
    (Path(ayar["GORSEL_KLASOR"]) / "a.jpg").write_bytes(jpeg())
    belirsiz = kayit_ekle(ayar, gorsel_dosya="a.jpg", gyazo_durum="bekliyor")
    conn = db.baglan(ayar["DB"])
    try:
        assert go.yukleme_taramasi(conn, c) == 1
        donusum_isleri.worker_step(conn, "w", upload=lambda p: {"ok": False, "error": "zaman aşımı", "ambiguous": True}, verify=lambda *a: {})
        assert tek(ayar, belirsiz)["gyazo_deneme"] == 1 and tek(ayar, belirsiz)["gyazo_durum"] == "bekliyor"
        assert go.yukleme_taramasi(conn, c, an=datetime.now() + timedelta(minutes=5)) == 0  # belirsiz: otomatik tekrar YOK
        conn.execute("DELETE FROM donusum_isleri")
        hatali = kayit_ekle(ayar, gorsel_dosya="a.jpg", gyazo_durum="bekliyor")
        conn.execute("UPDATE kayitlar SET gyazo_durum='yok' WHERE id=?", (belirsiz,))
        for tur in range(3):
            an = datetime.now() + timedelta(minutes=2 * (tur + 1))
            assert go.yukleme_taramasi(conn, c, an=an) == 1
            donusum_isleri.worker_step(conn, "w", upload=lambda p: {"ok": False, "error": "Gyazo erişim anahtarı reddedildi.", "http_status": 401},
                                       verify=lambda *a: {})
        k = tek(ayar, hatali)
        assert (k["gyazo_durum"], k["gyazo_deneme"]) == ("hatali", 3)
        assert go.yukleme_taramasi(conn, c, an=datetime.now() + timedelta(minutes=30)) == 0  # hatali: otomatik deneme durur
    finally:
        conn.close()


def test_gece_isi_hatali_isaretler_ve_kopya_baglar(setup):
    from tests.test_gyazo_toplu import SahteOturum, SahteYanit
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    k404 = kayit_ekle(ayar, link="https://gyazo.com/" + "4" * 32, link_turu="gyazo")
    k503 = kayit_ekle(ayar, link="https://gyazo.com/" + "5" * 32, link_turu="gyazo")
    iyi = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", surum=3)
    conn = db.baglan(ayar["DB"])
    try:
        for tur in range(3):
            c._http = SahteOturum({"4" * 32: [SahteYanit(404)], "5" * 32: [SahteYanit(503), SahteYanit(503)],
                                   KIM: [SahteYanit(200, jpeg())]})
            r = gorsel.gyazo_toplu_indir(conn, c, ayar, uyku=lambda s: None, bekleme_sn=0)
            assert Path(r["rapor"]).is_file()  # CSV raporu sürer
            if tur == 0:
                assert tek(ayar, k404)["gyazo_durum"] == "hatali"            # 404 tek denemede
                assert tek(ayar, k503)["gyazo_durum"] != "hatali"            # 503 eşiğe kadar değil
                assert tek(ayar, iyi)["gorsel_kopya"] == "gyazo_kopya/%s.jpg" % KIM and tek(ayar, iyi)["surum"] == 3
    finally:
        conn.close()
    assert tek(ayar, k503)["gyazo_durum"] == "hatali" and tek(ayar, k503)["gyazo_deneme"] == 3  # GYAZO_HATALI_ESIK (3)


# ------------------------------------------------------------------ 19, 21: şema ve CLI
def test_sema_ekleme_idempotent(tmp_path):
    yol = str(tmp_path / "eski.db")
    conn = db.baglan(yol)
    with db.transaction(conn):
        conn.execute("INSERT INTO kayitlar(anahtar,proje,personel) VALUES('x','PP','ESKI')")
        conn.execute("DELETE FROM ayarlar WHERE anahtar='core_schema_260_gyazo'")
    conn.close()
    for _ in range(2):
        conn = db.baglan(yol)
        sut = {r["name"] for r in conn.execute("PRAGMA table_info(kayitlar)")}
        assert {"gyazo_durum", "gyazo_deneme", "gyazo_son_hata", "gyazo_kontrol", "gorsel_kopya", "gorsel2_kopya"} <= sut
        assert {"expected_link", "tetikleyen"} <= {r["name"] for r in conn.execute("PRAGMA table_info(donusum_isleri)")}
        assert db.ayar_al(conn, "core_schema_260_gyazo") == "1"
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='ix_kayit_gyazo'").fetchone()
        r = conn.execute("SELECT * FROM kayitlar WHERE anahtar='x'").fetchone()
        assert (r["personel"], r["gyazo_durum"], r["gyazo_deneme"], r["gorsel_kopya"]) == ("ESKI", None, 0, None)
        conn.close()


def _cli(monkeypatch, ayar, capsys, *argv):
    from app import cli
    monkeypatch.setattr(cli, "AYAR", dict(cli.AYAR, DB=ayar["DB"], GORSEL_KLASOR=ayar["GORSEL_KLASOR"], ONBELLEK=ayar["ONBELLEK"],
                                          BOT_KLASOR=ayar["BOT_KLASOR"], ARSIV_KLASOR=ayar.get("ARSIV_KLASOR", ayar["BOT_KLASOR"]),
                                          EK_GORSEL_KLASORLERI=[]))
    monkeypatch.setattr(sys, "argv", ["app.cli", *argv])
    kod = 0
    try:
        cli.main()
    except SystemExit as e:
        kod = e.code if isinstance(e.code, int) else 1
    cikti = capsys.readouterr()
    return kod, cikti.out + cikti.err


def test_cli_gyazo_yukle_ve_durum_doldur(setup, monkeypatch, capsys):
    ayar, _, _, _ = setup
    yeni_cozucu(ayar)
    (Path(ayar["GORSEL_KLASOR"]) / "a.jpg").write_bytes(jpeg())
    for _ in range(3):
        kayit_ekle(ayar, gorsel_dosya="a.jpg", gyazo_durum="bekliyor")
    eski = kayit_ekle(ayar, gorsel_dosya="a.jpg", kaynak="telegram", tarih="2025-06-01 10:00:00")
    kod, out = _cli(monkeypatch, ayar, capsys, "gyazo-yukle", "--bekleyenler")
    assert kod == 2 and "GYAZO_TOKEN kurulu değil" in out and "sahte" not in out
    monkeypatch.setenv("GYAZO_TOKEN", "sahte-gizli-deger")
    kod, out = _cli(monkeypatch, ayar, capsys, "gyazo-yukle", "--bekleyenler", "--kuru")
    assert kod == 0 and "3 kayıt" in out and q(ayar, "SELECT COUNT(*) n FROM donusum_isleri")[0]["n"] == 0
    monkeypatch.setenv("GYAZO_YUKLEME_DAKIKA", "2")
    kod, out = _cli(monkeypatch, ayar, capsys, "gyazo-yukle", "--bekleyenler")
    assert kod == 0 and "GYAZO_YUKLE_DEVAM: kalan 1" in out and "sahte-gizli-deger" not in out
    monkeypatch.setenv("GYAZO_YUKLEME_DAKIKA", "60")
    kod, out = _cli(monkeypatch, ayar, capsys, "gyazo-yukle", "--bekleyenler")
    assert "GYAZO_YUKLE_TAMAM" in out
    assert tek(ayar, eski)["gyazo_durum"] is None                         # eski yerel kayıt kendiliğinden yüklenmez
    kod, out = _cli(monkeypatch, ayar, capsys, "gyazo-yukle", "--bekleyenler", "--tarih-den", "2025-01-01")
    assert "GYAZO_YUKLE_TAMAM" in out and tek(ayar, eski)["gyazo_durum"] == "bekliyor"
    # durum doldur: yalnız NULL alanlar
    yerel = kayit_ekle(ayar, gorsel_dosya="a.jpg")
    baglantili = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo")
    kod, out = _cli(monkeypatch, ayar, capsys, "gyazo-durum-doldur", "--kuru")
    assert "ÖNİZLEME" in out and tek(ayar, yerel)["gyazo_durum"] is None
    kod, out = _cli(monkeypatch, ayar, capsys, "gyazo-durum-doldur")
    assert tek(ayar, yerel)["gyazo_durum"] == "yok" and tek(ayar, baglantili)["gyazo_durum"] is None


# ------------------------------------------------------------------ panelin "görsel iste" mesajına Telegram yanıtı
def test_gorsel_iste_yaniti_baglanti_ve_gorsel(setup, monkeypatch):
    from app import bot_bildirim
    ayar, fake, bot, tetik = setup
    giris(bot)
    feed(bot, message(10, 10, GYAZO))
    s = akis(ayar, bot, 11)
    onayla(bot, ayar, s, 20)
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE kayitlar SET gyazo_durum='hatali' WHERE id=?", (kid,))
        bot_bildirim.gorsel_iste_kuyruga(conn, conn.execute("SELECT * FROM kayitlar WHERE id=?", (kid,)).fetchone())
    conn.close()
    bot.process_bildirimler()
    istek = [p for m, p in fake.calls if m == "sendMessage" and "için Gyazo bağlantısı açılmıyor" in p.get("text", "")]
    assert istek and istek[-1]["text"].startswith("<b>Kayıt %d</b> için Gyazo bağlantısı açılmıyor." % kid)
    mid = q(ayar, "SELECT message_id FROM bot_giden WHERE tur='gorsel_iste'")[0]["message_id"]
    yanit = message(30, 30, "https://gyazo.com/" + KIM2)
    yanit["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, yanit)
    assert fake.texts()[-1] == "Teşekkürler, kayıt %d güncellendi." % kid
    k = tek(ayar, kid)
    # Bağlantıyla gelen kayıt 'tamam' (koordinatör kararı 1); deneme sıfırlanır; kopya commit sonrası tetiklenir.
    assert k["link"] == "https://gyazo.com/" + KIM2 and (k["gyazo_durum"], k["gyazo_deneme"]) == ("tamam", 0) and tetik[-1] == kid
    # İstek ilk başarılı yanıtta kapandı: aynı mesaja yeni yanıt kaydı değiştirmez.
    yanit = message(31, 31, "https://gyazo.com/" + "1" * 32)
    yanit["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, yanit)
    assert "daha önce alındı" in fake.texts()[-1] and tek(ayar, kid)["link"] == "https://gyazo.com/" + KIM2
    # ikinci istek; görselle yanıt: yerel dosya yazılır, anahtar yoksa iş açılmaz
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        conn.execute("UPDATE kayitlar SET gyazo_durum='hatali' WHERE id=?", (kid,))
        bot_bildirim.gorsel_iste_kuyruga(conn, conn.execute("SELECT * FROM kayitlar WHERE id=?", (kid,)).fetchone())
    conn.close()
    bot.process_bildirimler()
    mid = q(ayar, "SELECT message_id FROM bot_giden WHERE tur='gorsel_iste' ORDER BY id DESC")[0]["message_id"]
    yanit = foto(40, 40, "f3", "u3")
    yanit["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, yanit)
    k = tek(ayar, kid)
    assert k["gorsel_dosya"] and (Path(ayar["GORSEL_KLASOR"]) / k["gorsel_dosya"]).is_file()
    assert (k["gyazo_durum"], k["gyazo_son_hata"]) == ("bekliyor", go.ANAHTAR_YOK)
    assert fake.texts()[-1] == "Teşekkürler, kayıt %d güncellendi." % kid
    assert q(ayar, "SELECT COUNT(*) n FROM kayitlar")[0]["n"] == 1   # yeni kanıt başlamadı


# ================================================================== 2.6.0-Q düzeltme turu: inceleme bulgularının gerileme testleri
def _istek_gonder(ayar, bot, kid):
    from app import bot_bildirim
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        bot_bildirim.gorsel_iste_kuyruga(conn, conn.execute("SELECT * FROM kayitlar WHERE id=?", (kid,)).fetchone())
    conn.close()
    bot.process_bildirimler()
    return q(ayar, "SELECT message_id FROM bot_giden WHERE tur='gorsel_iste' ORDER BY id DESC")[0]["message_id"]


def test_gorsel_iste_gorsel_yaniti_anahtarsiz_sonra_anahtar_kurulunca_yuklenir(setup, monkeypatch):
    """Bulgu: ölü Gyazo bağlantılı kayda anahtarsız sunucuda görselle yanıt → kayıt sonsuza dek 'bekliyor' kalıyordu."""
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(10, 10, GYAZO)); s = akis(ayar, bot, 11); onayla(bot, ayar, s, 20)
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    conn = db.baglan(ayar["DB"])
    conn.execute("UPDATE kayitlar SET gyazo_durum='hatali' WHERE id=?", (kid,))
    conn.close()
    mid = _istek_gonder(ayar, bot, kid)
    y = foto(40, 40, "f3", "u3"); y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    k = tek(ayar, kid)
    assert (k["link_turu"], k["gyazo_durum"], k["gyazo_son_hata"]) == ("gyazo", "bekliyor", go.ANAHTAR_YOK) and k["gorsel_dosya"]
    monkeypatch.setenv("GYAZO_TOKEN", "sahte")       # sahip anahtarı kurdu
    c = yeni_cozucu(ayar)
    conn = db.baglan(ayar["DB"])
    try:
        assert go.bekleyenleri_yukle(conn, c, kuru=True)["aday"] == 1   # CLI de görür
        assert go.yukleme_taramasi(conn, c) == 1
        is_ = conn.execute("SELECT * FROM donusum_isleri WHERE record_id=?", (kid,)).fetchone()
        assert is_["expected_gorsel"] == k["gorsel_dosya"] and is_["tetikleyen"] == "otomatik"
    finally:
        conn.close()


def test_gorsel_iste_engelli_reddedilir_ve_istek_kapanir(setup):
    from app import kisi_kisit
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(10, 10, GYAZO)); s = akis(ayar, bot, 11); onayla(bot, ayar, s, 20)
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    mid = _istek_gonder(ayar, bot, kid)
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        kisi_kisit.ensure_schema(conn)
        kisi_kisit.ayar_yaz(conn, "1", "test", askida=1, askiya_sebep="deneme")
    conn.close()
    y = message(30, 30, "https://gyazo.com/" + KIM2); y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    assert tek(ayar, kid)["link"] == GYAZO and "güncellendi" not in fake.texts()[-1]   # askıdaki kişi kaydı değiştiremez
    conn = db.baglan(ayar["DB"])
    with db.transaction(conn):
        kisi_kisit.ayar_yaz(conn, "1", "test", askida=0)
    conn.close()
    y = message(31, 31, GYAZO); y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    assert "zaten var ve açılmıyor" in fake.texts()[-1]                                  # aynı ölü bağlantı: istek açık kalır
    y = message(32, 32, "https://gyazo.com/" + KIM2); y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    assert fake.texts()[-1] == "Teşekkürler, kayıt %d güncellendi." % kid
    assert q(ayar, "SELECT durum FROM bot_giden WHERE tur='gorsel_iste'")[0]["durum"] == "yanitlandi"


def test_serbest_anahtarsiz_gyazo_secimi_2_5_7_gibi_hata_bildirir(setup, monkeypatch):
    """Bulgu: serbest + BOT_GYAZO_SOR=1 + anahtar yok → iş 'bekliyor'da kalıyor, kişiye sonuç gitmiyordu (2.5.7'den sapma)."""
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("TELEGRAM_KANIT_MODU", "serbest")
    monkeypatch.setenv("BOT_GYAZO_SOR", "1")
    giris(bot)
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    feed(bot, callback(11, s["ui_message_id"], "storage:gyazo"))
    s = akis(ayar, bot, 12); onayla(bot, ayar, s, 20)
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    for _ in range(3):
        bot.process_conversion_jobs(); bot.process_outbox()
    assert q(ayar, "SELECT durum FROM donusum_isleri")[0]["durum"] == "hata"
    assert any(t.startswith("<b>Gyazo bağlantısı eklenemedi.</b> Yerel görsel korunuyor.") and "<code>%d</code>" % kid in t
               for t in fake.texts())


@pytest.mark.parametrize("metin", ["kanıt " + GYAZO, GYAZO + " P-1", "bakınız: " + GYAZO + ".", GYAZO + " ve " + GYAZO])
def test_metin_icindeki_gyazo_baglantisi_kanit_baslatir(setup, metin):
    """Bulgu: yanında sözcük olan Gyazo bağlantısı Lead ID onayına düşüyordu."""
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(10, 10, metin))
    s = session(ayar, bot)
    assert (s["source_type"], s["step"], s["gyazo_link"]) == ("gyazo", "project", GYAZO)


@pytest.mark.parametrize("metin", ["kanıt gyazo.com/abc", "https://gyazo.com/" + KIM + " https://gyazo.com/" + KIM2,
                                   "bağlantı https://gyazo.com/kisa"])
def test_metin_icinde_gecersiz_gyazo_lead_id_olmaz(setup, metin):
    ayar, fake, bot, _ = setup
    giris(bot)
    feed(bot, message(10, 10, metin))
    assert fake.texts()[-1] == bot_modul.GYAZO_GECERSIZ
    s = session(ayar, bot) or {}
    assert s.get("step") != "lead_confirm" and s.get("source_type") not in ("yazili", "gyazo")


def test_on_dakika_kurali_baglanti_degisiminde_de_uygulanir(setup):
    """Bulgu: kalici_kopyala tazeliği yalnız kayıt tarihinden ölçüyordu; bağlantısı az önce değişen eski kayıt hemen bağlanıyordu."""
    from app import kayit_islem
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    istek = _sahte_indir(c, jpeg())
    eski = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
    kid = kayit_ekle(ayar, link="https://gyazo.com/" + KIM2, link_turu="gyazo", tarih=eski, guncelleme=eski, surum=1, gyazo_durum="hatali")
    conn = db.baglan(ayar["DB"])
    try:
        with db.transaction(conn):
            r = conn.execute("SELECT * FROM kayitlar WHERE id=?", (kid,)).fetchone()
            kayit_islem.gorsel_link_degistir(conn, r, GYAZO, "gyazo", "link", "test")   # Düzenle / talep / bot yanıtı ortak yolu
        assert tek(ayar, kid)["gyazo_durum"] == "tamam"                                  # bağlantıyla gelen kayıt: tamam
        assert c.kalici_kopyala({"id": kid}, conn=conn)["durum"] == "taze"
        assert go.kopya_taramasi(conn, c) == 0                                           # tarama adayı da değil
        assert tek(ayar, kid)["gorsel_kopya"] is None
        sonra = datetime.now() + timedelta(minutes=11)
        assert go.kopya_taramasi(conn, c, an=sonra) == 1
        # taze dönemde inen önbellek dosyası kaynak olmadı: kalıcı kopya için yeniden indirildi
        assert len(istek) == 2 and tek(ayar, kid)["gorsel_kopya"] == "gyazo_kopya/%s.jpg" % KIM
    finally:
        conn.close()


def test_on_dakika_kurali_bot_gorsel_iste_baglanti_yaniti(setup, monkeypatch):
    ayar, fake, bot, tetik = setup
    giris(bot)
    feed(bot, message(10, 10, "https://gyazo.com/" + KIM2)); s = akis(ayar, bot, 11); onayla(bot, ayar, s, 20)
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    eski = (datetime.now() - timedelta(days=3)).strftime("%Y-%m-%d %H:%M:%S")
    conn = db.baglan(ayar["DB"])
    conn.execute("UPDATE kayitlar SET tarih=?,guncelleme=?,gyazo_durum='hatali' WHERE id=?", (eski, eski, kid))
    conn.close()
    mid = _istek_gonder(ayar, bot, kid)
    y = message(30, 30, GYAZO); y["message"]["reply_to_message"] = {"message_id": mid}
    feed(bot, y)
    assert tetik[-1] == kid
    c = yeni_cozucu(ayar)
    _sahte_indir(c, jpeg())
    conn = db.baglan(ayar["DB"])
    try:
        assert c.kalici_kopyala({"id": kid}, conn=conn)["durum"] == "taze"   # bot tetiğiyle aynı çağrı: hemen bağlanmaz
    finally:
        conn.close()


def test_kopya_taramasi_disk_hatasi_deneme_sayilmaz_bozuk_dogru_metin(setup, monkeypatch):
    """Bulgu: yerel yazma/okuma hatası 3 taramada kaydı 'Link açılmıyor' yapıyordu."""
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    _sahte_indir(c, jpeg())
    kid = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", gyazo_durum="tamam")
    monkeypatch.setattr(c, "_atomik_yaz", lambda klasor, ad, veri, onek="": None)
    conn = db.baglan(ayar["DB"])
    try:
        for i in range(4):
            assert go.kopya_taramasi(conn, c, an=datetime.now() + timedelta(minutes=i)) == 0
        k = tek(ayar, kid)
        assert (k["gyazo_durum"], k["gyazo_deneme"], k["gyazo_son_hata"]) == ("tamam", 0, None) and k["gyazo_kontrol"]
        monkeypatch.undo()
        _sahte_indir(c, b"gorsel-degil")
        go.kopya_taramasi(conn, c)
        assert tek(ayar, kid)["gyazo_son_hata"].startswith("Sunucu kopyası: indirilen dosya geçerli bir görsel değil")
        assert tek(ayar, kid)["gyazo_deneme"] == 1
    finally:
        conn.close()


def test_kopya_taramasi_tarama_basina_ust_sinir(setup):
    """Kopya taraması web işçisini bloke etmez: tarama başına en çok KOPYA_TARAMA_EN_COK kayıt (ve KOPYA_SURE_SN)."""
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    _sahte_indir(c, jpeg())
    for i in range(go.KOPYA_TARAMA_EN_COK + 2):
        kayit_ekle(ayar, link="https://gyazo.com/%032x" % (i + 1), link_turu="gyazo", gyazo_durum="tamam")
    assert go.KOPYA_TARAMA_EN_COK == 5 and go.KOPYA_SURE_SN == 10
    conn = db.baglan(ayar["DB"])
    try:
        assert go.kopya_taramasi(conn, c) == 5
        assert go.kopya_taramasi(conn, c) == 2
    finally:
        conn.close()


def test_durum_satiri_tarih_den_sonrasi_kirmizi_degil(setup, monkeypatch):
    """Bulgu: bekleyiş yaşı kayıt tarihinden ölçülüyordu; --tarih-den ile eski kayda iş açmak satırı hemen kırmızı yapıyordu."""
    ayar, _, _, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte")
    c = yeni_cozucu(ayar)
    (Path(ayar["GORSEL_KLASOR"]) / "e.jpg").write_bytes(jpeg())
    kid = kayit_ekle(ayar, gorsel_dosya="e.jpg", kaynak="telegram", tarih="2025-06-01 10:00:00", gyazo_durum="yok")
    conn = db.baglan(ayar["DB"])
    try:
        assert go.durum_satiri(conn)["renk"] == "yesil"
        assert go.bekleyenleri_yukle(conn, c, tarih_den="2025-01-01")["acilan"] == 1
        assert go.durum_satiri(conn)["renk"] == "yesil"                                   # iş açık: yükleniyor, durmuş değil
        # iş 'belirsiz' bitti: otomatik denenmez, durmuş sayılmaz; sarı ve Yeniden dene yolu yazılır
        conn.execute("UPDATE donusum_isleri SET durum='belirsiz' WHERE record_id=?", (kid,))
        s = go.durum_satiri(conn, datetime.now() + timedelta(days=3))
        assert s["renk"] == "sari" and "Yeniden dene" in s["aciklama"] and "1 sonucu belirsiz" in s["deger"]
    finally:
        conn.close()


def test_durum_satiri_anahtarsiz_birikenler_anahtar_kurulunca_kirmizi_degil(setup, monkeypatch):
    ayar, _, _, _ = setup
    c = yeni_cozucu(ayar)
    (Path(ayar["GORSEL_KLASOR"]) / "e.jpg").write_bytes(jpeg())
    for _ in range(2):
        kayit_ekle(ayar, gorsel_dosya="e.jpg", gyazo_durum="bekliyor", gyazo_son_hata=go.ANAHTAR_YOK, tarih="2025-06-01 10:00:00")
    conn = db.baglan(ayar["DB"])
    try:
        assert go.durum_satiri(conn)["renk"] == "sari"                                    # anahtar yok: sarı
        monkeypatch.setenv("GYAZO_TOKEN", "sahte")
        monkeypatch.setenv("GYAZO_YUKLEME_DAKIKA", "1")
        assert go.dakikalik_tarama(conn, c)["yukleme"] == 1                               # anahtarı ilk gören tarama; 1 iş açar
        assert go.durum_satiri(conn)["renk"] == "yesil"                                   # sıradaki aylar önceki kayıt: alarm yok
        assert go.durum_satiri(conn, datetime.now() + timedelta(hours=25))["renk"] == "kirmizi"  # gerçekten durursa alarm
    finally:
        conn.close()


def test_gorseli_olmayan_bekleyen_sirayi_tikamaz(setup, monkeypatch):
    ayar, _, _, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte")
    monkeypatch.setenv("GYAZO_YUKLEME_DAKIKA", "1")
    c = yeni_cozucu(ayar)
    (Path(ayar["GORSEL_KLASOR"]) / "e.jpg").write_bytes(jpeg())
    kayip = kayit_ekle(ayar, gorsel_dosya="silinmis.jpg", gyazo_durum="bekliyor")
    iyi = kayit_ekle(ayar, gorsel_dosya="e.jpg", gyazo_durum="bekliyor")
    conn = db.baglan(ayar["DB"])
    try:
        assert go.yukleme_taramasi(conn, c) == 0
        assert (tek(ayar, kayip)["gyazo_durum"], tek(ayar, kayip)["gyazo_son_hata"]) == ("yok", go.GORSEL_YOK)
        assert go.yukleme_taramasi(conn, c) == 1 and conn.execute("SELECT record_id FROM donusum_isleri").fetchone()[0] == iyi
    finally:
        conn.close()


def test_baglantili_kayit_bekleyen_sayilmaz_kopya_kapaliyken_kirmizi_olmaz(setup, monkeypatch):
    """Bulgu: Gyazo bağlantısıyla gelen kayıt 'bekliyor' yazılıyor, kopya kapalıyken 24 saat sonra satır kırmızıya dönüyordu."""
    ayar, fake, bot, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte")
    monkeypatch.setenv("GYAZO_KOPYA_OTOMATIK", "0")
    giris(bot)
    feed(bot, message(10, 10, GYAZO)); s = akis(ayar, bot, 11); onayla(bot, ayar, s, 20)
    kid = q(ayar, "SELECT id FROM kayitlar")[0]["id"]
    assert tek(ayar, kid)["gyazo_durum"] == "tamam"
    conn = db.baglan(ayar["DB"])
    try:
        go.dakikalik_tarama(conn, yeni_cozucu(ayar), zorla=True)
        s = go.durum_satiri(conn, datetime.now() + timedelta(days=2))
        o = go.ozet(conn)
    finally:
        conn.close()
    assert (o["bekliyor"], o["kopyasiz"]) == (0, 1)
    assert s["renk"] == "yesil" and "1 kayıtta sunucu kopyası yok" in s["deger"]


def test_verify_429_retry_after():
    class Yanit:
        status_code = 429
        headers = {"Retry-After": "90", "Content-Type": "text/plain"}

        def close(self):
            pass

    class Http:
        def get(self, *a, **k):
            return Yanit()
    sonuc = gyazo.verify(KIM, "https://i.gyazo.com/%s.png" % KIM, http=Http())
    assert sonuc["retryable"] and sonuc["retry_after"] == 90


def test_bagli_kayit_yenileme_hatasi_baglantiyi_bozmaz_yenilenecek_yeniden_denenir(setup, monkeypatch):
    """'tamam' bağlantılı kaydın yenileme yüklemesi başarısızsa bağlantı "açılmıyor" olmaz; yenilenmesi istenen ('bekliyor')
    bağlantılı kayıt ise tarama tarafından eşiğe kadar yeniden denenir (sonsuza dek 'bekliyor' kalmaz)."""
    ayar, _, _, _ = setup
    monkeypatch.setenv("GYAZO_TOKEN", "sahte")
    c = yeni_cozucu(ayar)
    (Path(ayar["GORSEL_KLASOR"]) / "y.jpg").write_bytes(jpeg())
    saglam = kayit_ekle(ayar, link=GYAZO, link_turu="gyazo", gorsel_dosya="y.jpg", gyazo_durum="tamam")
    yenilenecek = kayit_ekle(ayar, link="https://gyazo.com/" + KIM2, link_turu="gyazo", gorsel_dosya="y.jpg", gyazo_durum="bekliyor")
    conn = db.baglan(ayar["DB"])
    try:
        for _ in range(3):
            donusum_isleri.kayit_gyazo_basarisiz(conn, saglam, "Gyazo sunucu hatası")
        donusum_isleri.kayit_gyazo_basarisiz(conn, yenilenecek, "Gyazo sunucu hatası")
        k = tek(ayar, saglam)
        assert (k["gyazo_durum"], k["gyazo_deneme"], k["gyazo_son_hata"]) == ("tamam", 0, "Gyazo sunucu hatası")
        assert (tek(ayar, yenilenecek)["gyazo_durum"], tek(ayar, yenilenecek)["gyazo_deneme"]) == ("bekliyor", 1)
        assert go.yukleme_taramasi(conn, c) == 1
        assert conn.execute("SELECT record_id FROM donusum_isleri").fetchone()[0] == yenilenecek
    finally:
        conn.close()
