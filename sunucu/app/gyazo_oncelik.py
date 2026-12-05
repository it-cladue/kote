# -*- coding: utf-8 -*-
"""2.6.0-Q — Gyazo öncelikli kanıt: kayıt başına Gyazo durumu, otomatik yükleme kuyruğu ve kalıcı sunucu kopyası.

Amaç: her kanıtın hem Gyazo bağlantısı hem kalıcı sunucu kopyası olsun.

Kayıt alanları (kayitlar; yalnız ekleme, bayrak core_schema_260_gyazo):
  gyazo_durum     NULL (eski / bilinmiyor) | 'yok' (yükleme istenmiyor) | 'bekliyor' | 'yukleniyor' | 'tamam' | 'hatali'
  gyazo_deneme    başarısız deneme sayısı (GYAZO_HATALI_ESIK'te 'hatali')
  gyazo_son_hata  son hata (en çok 300 karakter, guvenli_log ile süzülmüş; sağlayıcı gövdesi yazılmaz)
  gyazo_kontrol   son deneme zamanı
  gorsel_kopya    kalıcı kopyanın GORSEL_KLASOR'a göreli yolu (gyazo_kopya/<kimlik>.jpg); dışarı (API, aktarım) VERİLMEZ
  gorsel2_kopya   aynısı, ikinci görsel için

Ağ çağrısı hiçbir zaman veritabanı transaction'ı içinde yapılmaz. Kalıcı kopya hiçbir koşulda silinmez.
Sır (GYAZO_TOKEN) hiçbir sayfaya, günlüğe ya da belgeye yazılmaz; yalnız "anahtar var/yok" bilgisi kullanılır.
"""
from __future__ import annotations

import os
import sqlite3
import time
from datetime import datetime, timedelta

from . import db

BAYRAK = 'core_schema_260_gyazo'
ANAHTAR_YOK = 'Gyazo anahtarı kurulu değil'
HATALI_NOTU = 'Panelden "Gyazo linki hatalı" işaretlendi.'
GORSEL_YOK = 'Sunucuda bu kaydın görseli yok.'
DURUMLAR = ('yok', 'bekliyor', 'yukleniyor', 'tamam', 'hatali')
SUZGECLER = (('bekliyor', 'Gyazo bekliyor'), ('hatali', 'Gyazo linki açılmıyor'), ('kopyasiz', 'Sunucu kopyası yok'))
TARAMA_ISARETI = 'is:gyazo_tarama'
ANAHTAR_ISARETI = 'is:gyazo_anahtar'   # taramanın anahtarı ilk gördüğü an (bekleyiş yaşı en erken buradan sayılır)
TARAMA_ARALIK_SN = 60
KOPYA_SURE_SN = 10            # tek taramada kalıcı kopya indirmeye ayrılan en çok süre (web işçisini bloke etmez)
KOPYA_TARAMA_EN_COK = 5       # tek taramada en çok bu kadar kayıt (GYAZO_INDIRME_DAKIKA daha küçükse o)
ACIK_IS = ('bekliyor', 'tekrar', 'calisiyor', 'verify')
KOMUT = ('cd /opt/kanit-paneli && sudo .venv/bin/python deploy/configure-gyazo.py; '
         'sudo systemctl restart kanit-web kanit-bot; '
         'cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-yukle --bekleyenler')

_KAYIT_SUTUNLARI = (('gyazo_durum', 'TEXT'), ('gyazo_deneme', 'INTEGER NOT NULL DEFAULT 0'), ('gyazo_son_hata', 'TEXT'),
                    ('gyazo_kontrol', 'TEXT'), ('gorsel_kopya', 'TEXT'), ('gorsel2_kopya', 'TEXT'))


# ------------------------------------------------------------------ şema
def sema_260(conn):
    """Yalnız ekleme: PRAGMA ile 'yoksa ekle'. Mevcut satırlara dokunulmaz (NULL / 0 kalır). Bayrağı kendisi yazar."""
    mevcut = {r['name'] for r in conn.execute('PRAGMA table_info(kayitlar)')}
    for ad, tur in _KAYIT_SUTUNLARI:
        if ad not in mevcut:
            conn.execute('ALTER TABLE kayitlar ADD COLUMN ' + ad + ' ' + tur)
    from . import donusum_isleri
    donusum_isleri.ensure_schema(conn)  # expected_link, tetikleyen
    conn.execute('CREATE INDEX IF NOT EXISTS ix_kayit_gyazo ON kayitlar(gyazo_durum)')
    db.ayar_yaz(conn, BAYRAK, '1')


def sutunlar_var(conn):
    try:
        return 'gyazo_durum' in {r['name'] for r in conn.execute('PRAGMA table_info(kayitlar)')}
    except sqlite3.Error:
        return False


# ------------------------------------------------------------------ ayarlar
def anahtar_var():
    """Sunucuda Gyazo anahtarı tanımlı mı (yalnız evet/hayır)."""
    return bool(os.environ.get('GYAZO_TOKEN', '').strip())


def _ham(ad, varsayilan, conn=None):
    try:
        from . import ayarlar
        d = ayarlar.deger(ad, varsayilan, conn=conn)
        return str(varsayilan if d is None else d)
    except Exception:
        return str(os.getenv(ad, varsayilan) or varsayilan)


def ayar_tam(ad, varsayilan, lo, hi, conn=None):
    try:
        return max(lo, min(hi, int(str(_ham(ad, str(varsayilan), conn)).strip())))
    except (TypeError, ValueError):
        return varsayilan


def ayar_acik(ad, varsayilan='1', conn=None):
    return _ham(ad, varsayilan, conn).strip().lower() not in ('0', 'false', 'hayir', 'hayır', 'kapali', 'kapalı', 'off', 'no')


def kanit_modu(conn=None):
    m = _ham('TELEGRAM_KANIT_MODU', 'gorsel', conn).strip().lower()  # 2.6.1: varsayılan 'gorsel'
    return m if m in ('gorsel', 'gyazo_once', 'yalniz_gyazo', 'serbest') else 'gorsel'


# ------------------------------------------------------------------ yardımcılar
def _simdi():
    return datetime.now()


def _metin(an):
    return an.strftime('%Y-%m-%d %H:%M:%S')


def sunucu_gorseli(cozucu, kayit):
    """Sunucudaki görsel yolu: yerel dosya → kalıcı kopya → Gyazo önbelleği. Yoksa None (ağa çıkmaz)."""
    if cozucu is None or kayit is None:
        return None
    d = dict(kayit)
    try:
        yol, _ = cozucu.yerel_dosya(d)
        if yol:
            return yol
        kimlik = cozucu.gyazo_kimlik(d)
        return cozucu._gyazo_onbellek(kimlik) if kimlik else None
    except Exception:
        return None


def sunucu_kopyasi_var(kayit):
    """'Sunucu kopyası: Var' tek tanımı (panel JSON, API, veri aktarımı, 'kopyasiz' süzgeci ve kopya taraması aynı ölçü):
    kayıtta yerel dosya (gorsel_dosya) ya da kalıcı Gyazo kopyası (gorsel_kopya) yazılı."""
    if kayit is None:
        return False
    d = dict(kayit) if not isinstance(kayit, dict) else kayit
    return bool(d.get('gorsel_dosya') or d.get('gorsel_kopya'))


def is_sayisi(conn, kid):
    return int(conn.execute('SELECT COUNT(*) FROM donusum_isleri WHERE record_id=?', (int(kid),)).fetchone()[0])


def acik_is(conn, kid):
    return conn.execute("SELECT * FROM donusum_isleri WHERE record_id=? AND durum IN ('bekliyor','tekrar','calisiyor','verify') "
                        "ORDER BY id DESC LIMIT 1", (int(kid),)).fetchone()


def is_ac(conn, cozucu, kid, kim, tetikleyen, yol=None):
    """Kaydın sunucudaki görselinden Gyazo yükleme işi açar (ağ yok; çağıranın transaction'ında çalışabilir).
    Dönüş: (iş satırı | None, neden). Anahtar yoksa iş AÇILMAZ; kayıt 'bekliyor' (ya da 'hatali' işaretliyse 'hatali' kalır) ve son
    hata 'Gyazo anahtarı kurulu değil' olur; anahtar kurulunca dakikalık tarama bu kaydı alır (_BEKLEYEN_SQL).
    gyazo_kontrol şimdiye çekilir: Sistem durumundaki bekleyiş yaşı buradan sayılır."""
    from . import donusum_isleri
    r = conn.execute('SELECT * FROM kayitlar WHERE id=?', (int(kid),)).fetchone()
    if not r:
        return None, 'Kayıt bulunamadı.'
    yol = yol or sunucu_gorseli(cozucu, r)
    if not yol:
        return None, GORSEL_YOK
    if not anahtar_var():
        # 2.6.0-Q düzeltme: 'hatali' işareti ezilmez (yoksa "link açılmıyor" kaybolur ve tarama kaydı hiç almazdı).
        conn.execute("UPDATE kayitlar SET gyazo_durum=CASE WHEN gyazo_durum='hatali' THEN 'hatali' ELSE 'bekliyor' END,"
                     "gyazo_son_hata=?,gyazo_kontrol=? WHERE id=?", (ANAHTAR_YOK, db.simdi(), int(kid)))
        return None, ANAHTAR_YOK
    var = acik_is(conn, kid)
    if var:
        return dict(var), 'Bu kayıt için Gyazo işi zaten sürüyor.'
    anahtar = 'gyazo:%d:%d' % (int(kid), is_sayisi(conn, kid) + 1)
    beklenen = r['gorsel_dosya'] if r['gorsel_dosya'] else None
    is_ = donusum_isleri.enqueue(conn, int(kid), kim, local_path=str(yol), job_key=anahtar, expected_gorsel=beklenen,
                                 tetikleyen=tetikleyen)
    conn.execute("UPDATE kayitlar SET gyazo_durum=CASE WHEN gyazo_durum='hatali' THEN 'hatali' ELSE 'bekliyor' END,"
                 "gyazo_son_hata=CASE WHEN gyazo_son_hata=? THEN NULL ELSE gyazo_son_hata END,gyazo_kontrol=? WHERE id=?",
                 (ANAHTAR_YOK, db.simdi(), int(kid)))
    return is_, ''


# Yüklenecek (yenilenecek) kayıtlar; parametreler _BEKLEYEN_PAR. İki dal:
#  1) 'bekliyor' + sunucuda görsel (gorsel_dosya / gorsel_kopya). Gyazo bağlantısıyla gelen kayıt 'tamam' yazıldığı için
#     bağlantılı 'bekliyor' yalnız yenilenmesi istenen kayıttır (ör. anahtarsız sunucuda "görsel iste" yanıtıyla gelen dosya).
#  2) 'hatali' + son hata ANAHTAR_YOK ya da HATALI_NOTU (panelde "Gyazo linki hatalı" denmiş, anahtar yokmuş) + işaretten sonra
#     açılmış iş yok. Sunucu görseli is_ac'ta aranır (önbellek dahil); bulunamazsa son hata GORSEL_YOK olur ve kayıt daldan çıkar.
# Açık işi olan ve son işi 'belirsiz' biten kayıt alınmaz (çift yükleme koruması).
_BEKLEYEN_SQL = ("FROM kayitlar k WHERE COALESCE(k.silindi,0)=0 AND ("
                 "(k.gyazo_durum='bekliyor' AND (k.gorsel_dosya IS NOT NULL OR k.gorsel_kopya IS NOT NULL) "
                 "AND COALESCE(k.gyazo_son_hata,'')!=?) "
                 "OR (k.gyazo_durum='hatali' AND k.gyazo_son_hata IN (?,?) AND NOT EXISTS (SELECT 1 FROM donusum_isleri j "
                 "WHERE j.record_id=k.id AND j.olusturma>=COALESCE(k.gyazo_kontrol,'')))) "
                 "AND NOT EXISTS (SELECT 1 FROM donusum_isleri j WHERE j.record_id=k.id AND j.durum IN ('bekliyor','tekrar','calisiyor','verify')) "
                 "AND NOT EXISTS (SELECT 1 FROM donusum_isleri j WHERE j.record_id=k.id AND j.durum='belirsiz' "
                 "AND j.id=(SELECT MAX(x.id) FROM donusum_isleri x WHERE x.record_id=k.id))")
_BEKLEYEN_PAR = (GORSEL_YOK, ANAHTAR_YOK, HATALI_NOTU)


def _is_ac_ya_da_isaretle(conn, cozucu, kid, kim, tetikleyen):
    """Tarama / CLI için is_ac: sunucuda görseli bulunamayan kayıt son hata GORSEL_YOK ile işaretlenir ki her dakika yeniden
    seçilip sırayı tıkamasın. 'bekliyor' ise 'yok' olur (yüklenecek bir şey yok); 'hatali' işareti korunur."""
    is_, neden = is_ac(conn, cozucu, kid, kim, tetikleyen)
    if not is_ and neden == GORSEL_YOK:
        conn.execute("UPDATE kayitlar SET gyazo_durum=CASE WHEN gyazo_durum='bekliyor' THEN 'yok' ELSE gyazo_durum END,"
                     "gyazo_son_hata=?,gyazo_kontrol=? WHERE id=?", (GORSEL_YOK, db.simdi(), int(kid)))
    return is_


def son_dakika_is(conn, an=None):
    """Son 60 saniyede açılan Gyazo işi sayısı (veritabanı tabanlı; bütün süreçler için ortak sayaç)."""
    an = an or _simdi()
    return int(conn.execute('SELECT COUNT(*) FROM donusum_isleri WHERE olusturma>=?', (_metin(an - timedelta(seconds=60)),)).fetchone()[0])


def yukleme_taramasi(conn, cozucu, an=None, en_cok=None):
    """Gyazo bekleyen kayıtlara yükleme işi açar (dakikada en çok GYAZO_YUKLEME_DAKIKA). 'belirsiz' biten iş otomatik
    tekrarlanmaz. Anahtar yoksa hiçbir şey yapmaz. Dönüş: açılan iş sayısı."""
    if not anahtar_var() or not sutunlar_var(conn):
        return 0
    sinir = ayar_tam('GYAZO_YUKLEME_DAKIKA', 20, 1, 60, conn)
    kalan = max(0, sinir - son_dakika_is(conn, an))
    if en_cok is not None:
        kalan = min(kalan, int(en_cok))
    if not kalan:
        return 0
    acilan = 0
    with db.transaction(conn):
        for r in conn.execute('SELECT k.id ' + _BEKLEYEN_SQL + ' ORDER BY k.id LIMIT ?', _BEKLEYEN_PAR + (kalan,)).fetchall():
            if _is_ac_ya_da_isaretle(conn, cozucu, r['id'], 'sistem', 'otomatik'):
                acilan += 1
    return acilan


def kopya_hatasi(conn, kid, durum):
    """Kalıcı kopya indirilemedi: deneme +1, son hata; 404/410 tek denemede, öteki hatalar GYAZO_HATALI_ESIK'te 'hatali'."""
    from .gorsel import _gyazo_sebep
    esik = ayar_tam('GYAZO_HATALI_ESIK', 3, 1, 20, conn)
    sebep = ('indirilen dosya geçerli bir görsel değil (bozuk, çok büyük ya da görsel olmayan içerik)' if durum == 'bozuk'
             else _gyazo_sebep(durum))
    conn.execute("UPDATE kayitlar SET gyazo_deneme=COALESCE(gyazo_deneme,0)+1,gyazo_son_hata=?,gyazo_kontrol=?,"
                 "gyazo_durum=CASE WHEN ? OR COALESCE(gyazo_deneme,0)+1>=? THEN 'hatali' ELSE gyazo_durum END WHERE id=?",
                 (('Sunucu kopyası: ' + sebep)[:300], db.simdi(), 1 if durum in (404, 410) else 0, esik, int(kid)))


def kopya_taramasi(conn, cozucu, an=None, en_cok=None, sure_sn=KOPYA_SURE_SN):
    """10 dakikayı geçmiş, kopyasız Gyazo kayıtlarına kalıcı kopya bağlar (tarama başına en çok KOPYA_TARAMA_EN_COK kayıt ve
    KOPYA_SURE_SN saniye; GYAZO_INDIRME_DAKIKA daha küçükse o). Tazelik max(tarih, guncelleme) ile ölçülür: bağlantısı az önce
    değişen eski kayıt da 10 dakika bekler. En uzun süredir denenmeyen önce (gyazo_kontrol): açılmayan bir bağlantı sırayı
    tıkamaz. Yerel disk hataları ('yazma', 'okuma') ve geçici durumlar (429, meşgul, kapalı) deneme sayılmaz. Ağ çağrısı
    transaction dışında. Dönüş: bağlanan sayısı."""
    if cozucu is None or not getattr(cozucu, 'gyazo_acik', False) or not sutunlar_var(conn):
        return 0
    if not ayar_acik('GYAZO_KOPYA_OTOMATIK', '1', conn):
        return 0
    from . import gorsel as _g  # GYAZO_TAZE_SN (Takım P) yoksa 600 sn
    an = an or _simdi()
    taze = int(getattr(_g, 'GYAZO_TAZE_SN', 600) or 600)
    sinir = (min(KOPYA_TARAMA_EN_COK, ayar_tam('GYAZO_INDIRME_DAKIKA', 60, 1, 300, conn)) if en_cok is None else int(en_cok))
    adaylar = conn.execute("SELECT id FROM kayitlar WHERE link_turu='gyazo' AND gorsel_kopya IS NULL AND gorsel_dosya IS NULL "
                           "AND COALESCE(silindi,0)=0 AND COALESCE(gyazo_durum,'')!='hatali' "
                           "AND MAX(COALESCE(tarih,''),COALESCE(guncelleme,''))<=? "
                           "ORDER BY COALESCE(gyazo_kontrol,''),id LIMIT ?", (_metin(an - timedelta(seconds=taze)), sinir)).fetchall()
    bitis = time.monotonic() + max(1, sure_sn)
    baglanan = 0
    for r in adaylar:
        if time.monotonic() > bitis:
            break
        sonuc = cozucu.kalici_kopyala({'id': r['id']}, conn=conn, simdi=an)
        if sonuc.get('durum') == 'baglandi':
            baglanan += 1
        elif sonuc.get('durum') == 'hata':
            http = sonuc.get('http')
            with db.transaction(conn):
                if http in (None, 429, 'kapali', 'yazma', 'okuma'):
                    # Geçici ya da sunucunun kendi sorunu (disk dolu / izin): bağlantı sağlam olabilir, deneme sayılmaz.
                    conn.execute('UPDATE kayitlar SET gyazo_kontrol=? WHERE id=?', (db.simdi(), r['id']))
                else:
                    kopya_hatasi(conn, r['id'], http)
            if http in ('yazma', 'okuma'):
                print('Gyazo sunucu kopyası: yerel disk hatası (%s), kayıt %d; deneme sayılmadı.' % (http, int(r['id'])), flush=True)
    return baglanan


def dakikalik_tarama(conn, cozucu, an=None, zorla=False):
    """Web işçisinin dakikalık turu: bekleyenlere yükleme işi açar ve kopyasız Gyazo kayıtlarına kalıcı kopya bağlar.
    Zamanlayıcı veritabanındadır (ayarlar 'is:gyazo_tarama'): birden çok süreç aynı dakikada iki kez taramaz."""
    an = an or _simdi()
    with db.transaction(conn):
        son = db.ayar_al(conn, TARAMA_ISARETI)
        try:
            gecen = (an - datetime.strptime(str(son)[:19], '%Y-%m-%d %H:%M:%S')).total_seconds() if son else None
        except ValueError:
            gecen = None
        if not zorla and gecen is not None and 0 <= gecen < TARAMA_ARALIK_SN:
            return None
        db.ayar_yaz(conn, TARAMA_ISARETI, _metin(an))
        # Anahtarın görüldüğü ilk an: anahtarsız biriken kayıtların bekleyiş yaşı buradan başlar (yanlış "durmuş" alarmı olmaz).
        if anahtar_var():
            if not db.ayar_al(conn, ANAHTAR_ISARETI):
                db.ayar_yaz(conn, ANAHTAR_ISARETI, _metin(an))
        elif db.ayar_al(conn, ANAHTAR_ISARETI):
            db.ayar_yaz(conn, ANAHTAR_ISARETI, '')
    return {'yukleme': yukleme_taramasi(conn, cozucu, an), 'kopya': kopya_taramasi(conn, cozucu, an)}


# ------------------------------------------------------------------ özet, rozet, sistem durumu
def ozet(conn):
    """{'bekliyor', 'hatali', 'kopyasiz', 'yukleniyor', 'belirsiz', 'anahtar_bekleyen', 'en_eski'} (silinenler hariç).

    bekliyor        gyazo_durum='bekliyor' (yükleme bekleyen; Gyazo bağlantısıyla gelen kayıt 'tamam' yazılır, burada sayılmaz)
    kopyasiz        Gyazo bağlantılı ama sunucu kopyası olmayan (ayrı izlenir; Sistem durumunu kırmızıya çevirmez)
    belirsiz        bekleyen olup son işi 'belirsiz' biten (otomatik denenmez; Yeniden dene ile)
    anahtar_bekleyen anahtar kurulunca yüklenecekler ('bekliyor' + 'hatali' ve son hata ANAHTAR_YOK)
    en_eski         "durmuş" adayı bekleyenlerin (açık işi yok, son işi belirsiz değil) bekleyişe başladığı en eski an:
                    max(gyazo_kontrol, tarih) — kayıt tarihi değil (eski kayda iş açmak yanlış alarm üretmez)."""
    bos = {'bekliyor': 0, 'hatali': 0, 'kopyasiz': 0, 'yukleniyor': 0, 'belirsiz': 0, 'anahtar_bekleyen': 0, 'en_eski': None}
    if not sutunlar_var(conn):
        return bos
    r = conn.execute("SELECT COALESCE(SUM(gyazo_durum='bekliyor'),0) bekliyor,COALESCE(SUM(gyazo_durum='hatali'),0) hatali,"
                     "COALESCE(SUM(link_turu='gyazo' AND gorsel_kopya IS NULL AND gorsel_dosya IS NULL),0) kopyasiz,"
                     "COALESCE(SUM(gyazo_durum='hatali' AND gyazo_son_hata=?),0) hatali_anahtarsiz "
                     "FROM kayitlar WHERE COALESCE(silindi,0)=0", (ANAHTAR_YOK,)).fetchone()
    d = dict(bos, bekliyor=int(r['bekliyor']), hatali=int(r['hatali']), kopyasiz=int(r['kopyasiz']),
             anahtar_bekleyen=int(r['bekliyor']) + int(r['hatali_anahtarsiz']))
    try:
        d['yukleniyor'] = int(conn.execute("SELECT COUNT(*) FROM donusum_isleri WHERE durum IN ('bekliyor','tekrar','calisiyor','verify')")
                              .fetchone()[0])
        b = conn.execute(
            "SELECT COALESCE(SUM(son='belirsiz'),0) belirsiz,"
            "MIN(CASE WHEN son IS NULL OR son!='belirsiz' THEN MAX(COALESCE(gyazo_kontrol,''),COALESCE(tarih,'')) END) en_eski "
            "FROM (SELECT k.gyazo_kontrol,k.tarih,(SELECT x.durum FROM donusum_isleri x WHERE x.record_id=k.id ORDER BY x.id DESC LIMIT 1) son "
            "FROM kayitlar k WHERE k.gyazo_durum='bekliyor' AND COALESCE(k.silindi,0)=0 AND NOT EXISTS (SELECT 1 FROM donusum_isleri j "
            "WHERE j.record_id=k.id AND j.durum IN ('bekliyor','tekrar','calisiyor','verify')))").fetchone()
        d['belirsiz'] = int(b['belirsiz'])
        d['en_eski'] = b['en_eski'] or None
    except sqlite3.Error:
        pass
    return d


def kuyruk_ozeti(conn, an=None):
    """Bot sayfası satırı: bekleyen, yükleniyor, son 24 saatte tamam ve hata."""
    an = an or _simdi()
    o = ozet(conn)
    sinir = _metin(an - timedelta(hours=24))
    try:
        r = conn.execute("SELECT COALESCE(SUM(durum='tamam'),0) tamam,COALESCE(SUM(durum IN ('hata','belirsiz')),0) hata "
                         "FROM donusum_isleri WHERE guncelleme>=?", (sinir,)).fetchone()
        tamam, hata = int(r['tamam']), int(r['hata'])
    except sqlite3.Error:
        tamam = hata = 0
    return {'bekleyen': o['bekliyor'], 'yukleniyor': o['yukleniyor'], 'tamam_24s': tamam, 'hata_24s': hata,
            'metin': 'Gyazo kuyruğu: bekleyen %d, yükleniyor %d, son 24 saatte tamam %d, hata %d' % (o['bekliyor'], o['yukleniyor'], tamam, hata)}


def rozet(d, anahtar=None):
    """Kayıt penceresindeki tek satır: (renk, metin). Yalnız yöneticiye gösterilir."""
    anahtar = anahtar_var() if anahtar is None else anahtar
    durum = d.get('gyazo_durum')
    deneme = int(d.get('gyazo_deneme') or 0)
    gyazo_link = d.get('link_turu') == 'gyazo' and bool(d.get('link'))
    if durum == 'hatali':
        return 'kirmizi', 'Gyazo: Link açılmıyor'
    if durum in ('bekliyor', 'yukleniyor'):
        if not anahtar and (not gyazo_link or d.get('gyazo_son_hata') == ANAHTAR_YOK):
            return 'sari', 'Gyazo: Bekliyor (anahtar kurulu değil)'
        if deneme:
            return 'sari', 'Gyazo: Bekliyor (%d. deneme)' % (deneme + 1)
        return 'sari', 'Gyazo: Bekliyor'
    if durum == 'tamam' or (durum is None and gyazo_link):
        return 'yesil', 'Gyazo: Tamam'
    return 'gri', 'Gyazo: Yok'


def durum_satiri(conn, an=None):
    """Sistem durumu 'gyazo' satırı (durum.py).
    Gri: anahtar yok, anahtar bekleyen yok. Sarı: anahtar yok ve anahtar bekleyen var; 1 saatten eski bekleyen; sonucu belirsiz
    kalan; linki açılmayan. Kırmızı (anahtar varken): son 24 saatte 401/403 ya da 24 saatten eski DURMUŞ bekleyen.
    Bekleyiş yaşı kayıt tarihinden değil bekleyişin başladığı andan (ozet en_eski; taramanın anahtarı ilk gördüğü andan erken
    değil) ölçülür. Açık işi olan (yükleniyor) ve 'belirsiz' biten kayıt "durmuş" sayılmaz. Sunucu kopyası olmayan Gyazo kayıtları
    yalnız sayı olarak yazılır, rengi değiştirmez."""
    from .durum import _satir, _zaman, sure_metni
    an = an or _simdi()
    o = ozet(conn)
    anahtar = anahtar_var()
    eski = _zaman(o['en_eski'])
    if eski and anahtar:
        gordu = _zaman(db.ayar_al(conn, ANAHTAR_ISARETI) or None)
        if gordu and gordu > eski:
            eski = gordu
    yas = (an - eski).total_seconds() if eski else 0
    deger = '%d kayıt bekliyor · %d kayıtta link açılmıyor' % (o['bekliyor'], o['hatali'])
    if o['belirsiz']:
        deger += ' · %d sonucu belirsiz' % o['belirsiz']
    if o['kopyasiz']:
        deger += ' · %d kayıtta sunucu kopyası yok' % o['kopyasiz']
    deger += ' · anahtar %s' % ('kurulu' if anahtar else 'yok')
    if not anahtar:
        if not o['anahtar_bekleyen']:
            return _satir('gyazo', 'Gyazo', 'gri', 'Anahtar kurulu değil', 'Gyazo anahtarı yok; görseller sunucuda saklanıyor.', KOMUT)
        return _satir('gyazo', 'Gyazo', 'sari', 'Anahtar kurulu değil · %d kayıt bekliyor' % o['anahtar_bekleyen'],
                      'Anahtar kurulup servisler yeniden başlatılınca bekleyenler kendiliğinden Gyazo\'ya yüklenir (dakikada 20).', KOMUT)
    try:
        red = conn.execute('SELECT COUNT(*) FROM donusum_isleri WHERE http_status IN (401,403) AND guncelleme>=?',
                           (_metin(an - timedelta(hours=24)),)).fetchone()[0]
    except sqlite3.Error:
        red = 0
    if red:
        return _satir('gyazo', 'Gyazo', 'kirmizi', deger, 'Gyazo anahtarı reddedildi (401/403); anahtarı yenileyin.', KOMUT)
    if eski and yas >= 24 * 3600:
        return _satir('gyazo', 'Gyazo', 'kirmizi', deger, '%s önceden beri işlenmeyen bekleyen kayıt var; yükleme durmuş olabilir.' % sure_metni(yas), KOMUT)
    if eski and yas >= 3600:
        return _satir('gyazo', 'Gyazo', 'sari', deger, '1 saatten eski bekleyen kayıt var.', KOMUT)
    if o['belirsiz']:
        return _satir('gyazo', 'Gyazo', 'sari', deger, 'Sonucu belirsiz kalan yükleme kendiliğinden denenmez (aynı görsel iki kez '
                      'yüklenmesin): Kayıtlar → Gyazo → kayıt → Yeniden dene.')
    if o['hatali']:
        return _satir('gyazo', 'Gyazo', 'sari', deger, 'Bağlantısı açılmayan kayıtlar Kayıtlar → Gelişmiş filtreler → Gyazo ile bulunur.')
    return _satir('gyazo', 'Gyazo', 'yesil', deger, 'Gyazo yüklemeleri düzenli.')


# ------------------------------------------------------------------ CLI
def durum_doldur(conn, cozucu, kuru=False):
    """Eski kayıtlarda yalnız NULL gyazo_durum'u doldurur: Gyazo bağlantısı + sunucuda görsel → 'tamam'; Gyazo bağlantısı var,
    kopya yok → NULL kalır (gece işi doldurur); bağlantı yok + yerel dosya → 'yok'. Dönüş: {'tamam': n, 'yok': n, 'bos': n}."""
    sayi = {'tamam': 0, 'yok': 0, 'bos': 0}
    yazilacak = []
    for r in conn.execute('SELECT * FROM kayitlar WHERE gyazo_durum IS NULL AND COALESCE(silindi,0)=0 ORDER BY id').fetchall():
        gyazo = r['link_turu'] == 'gyazo' and bool(r['link'])
        if gyazo and sunucu_gorseli(cozucu, r):
            yazilacak.append((r['id'], 'tamam'))
        elif not gyazo and r['gorsel_dosya']:
            yazilacak.append((r['id'], 'yok'))
        else:
            sayi['bos'] += 1
    for kid, d in yazilacak:
        sayi[d] += 1
    if not kuru and yazilacak:
        with db.transaction(conn):
            conn.executemany('UPDATE kayitlar SET gyazo_durum=? WHERE id=? AND gyazo_durum IS NULL', [(d, k) for k, d in yazilacak])
    return sayi


def bekleyenleri_yukle(conn, cozucu, en_cok=0, kayit=None, tarih_den=None, kuru=False, an=None):
    """CLI gyazo-yukle --bekleyenler: bekleyenlere (ve --tarih-den ile eski yerel-yalnız Telegram kayıtlarına) iş açar; dakika
    sınırına uyar. Ağ yok (yüklemeyi web/bot işçisi yapar). Dönüş: {'aday', 'acilan', 'kalan'}."""
    kosul, par = [], []
    if kayit:
        kosul.append('k.id=?'); par.append(int(kayit))
    eski = ''
    if tarih_den:
        datetime.strptime(tarih_den, '%Y-%m-%d')
        eski = (" OR (k.gyazo_durum IS NULL OR k.gyazo_durum='yok') AND k.gorsel_dosya IS NOT NULL AND COALESCE(k.silindi,0)=0 "
                "AND (k.link IS NULL OR k.link='' OR COALESCE(k.link_turu,'')!='gyazo') AND k.kaynak='telegram' AND k.tarih>=?")
        par_eski = [tarih_den]
    else:
        par_eski = []
    sql = ('SELECT k.id FROM kayitlar k WHERE ((k.id IN (SELECT k.id ' + _BEKLEYEN_SQL + '))' + eski + ')'
           + (' AND ' + ' AND '.join(kosul) if kosul else '') + ' ORDER BY k.id')
    adaylar = [r['id'] for r in conn.execute(sql, list(_BEKLEYEN_PAR) + par_eski + par).fetchall()]
    if en_cok:
        adaylar_sinirli = adaylar[:int(en_cok)]
    else:
        adaylar_sinirli = adaylar
    if kuru:
        return {'aday': len(adaylar), 'acilan': 0, 'kalan': len(adaylar)}
    sinir = max(0, ayar_tam('GYAZO_YUKLEME_DAKIKA', 20, 1, 60, conn) - son_dakika_is(conn, an))
    acilan = 0
    with db.transaction(conn):
        for kid in adaylar_sinirli[:sinir]:
            if _is_ac_ya_da_isaretle(conn, cozucu, kid, 'cli', 'cli'):
                acilan += 1
    return {'aday': len(adaylar), 'acilan': acilan, 'kalan': max(0, len(adaylar) - acilan)}
