"""2.5.0 (E) — Veri aktarımı: kanıt verisini başka bir panele / veritabanına (MySQL, PostgreSQL, SQLite) taşımak için ZIP paketi.

Tek işlev (``aktar``) iki yerden çağrılır: sunucu komutu ``python -m app.cli disa-aktar`` ve yalnız sahibin gördüğü
``Yönetim → Veri aktarımı`` sayfası (/yonetim/veri-aktarimi). Mevcut Excel çıktısı (/disa-aktar.xlsx, denetim adı 'disa_aktar')
olduğu gibi kalır; bu özellik ayrıdır (denetim adları 'veri_aktarimi', 'veri_aktarimi_indir', 'veri_aktarimi_sil').

Güvenlik kuralları:
- Veri, canlı veritabanının SQLite yedek API'siyle alınmış anlık kopyasından okunur (WAL altında tutarlı tek an; canlı yazıcıları
  kilitlemez). Kopya bütün tabloları (şifre özetleri dahil) içerdiği için 600 izinle açılır ve her durumda (başarı/hata) silinir.
- Yalnız aşağıdaki SÜTUN İZİN LİSTESİ okunur: asla bütün sütunları okuyan sorgu yok. Panel kullanıcıları, şifre / iki adımlı doğrulama bilgileri,
  API anahtarları, IP adresleri, ham Telegram iletileri, oturumlar ve ayarlar hiçbir dosyaya girmez.
- Görseller yalnız sunucuda zaten bulunan dosyalardan alınır (yerel dosya, Gyazo / Snappark / Teamzone önbelleği); ağa çıkılmaz.
  Bulunamayanlar gorsel_eksik.csv'de listelenir.

Paket (kanit-aktarim-YYYYAAGG-SSDDSS.zip, PANEL_VERI/disa/ altında, 600): README_VERI.md, manifest.json, kayitlar.jsonl, kayitlar.csv,
yorumlar.jsonl, yorumlar.csv, projeler.csv, kategoriler.csv, kisiler.csv, isteğe bağlı gorseller/ + gorsel_eksik.csv ve
veritabani-<dil>.sql (sqlite | mysql | postgresql; iki kez çalıştırmak güvenlidir).
"""
import csv
import hashlib
import io
import json
import os
import re
import shutil
import socket
import sqlite3
import threading
import time
import zipfile
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from . import db

BICIM = 1
GECIS_BAYRAGI = 'core_schema_250_aktarim'
DURUMLAR = ('hepsi', 'onayli', 'bekleyen', 'silinenler')
DURUM_ADLARI = {'hepsi': 'Hepsi (onaylı + bekleyen; silinenler hariç)', 'onayli': 'Yalnız onaylı', 'bekleyen': 'Yalnız onay bekleyen',
                'silinenler': 'Hepsi, silinenler dahil'}
SQL_DILLERI = ('sqlite', 'mysql', 'postgresql')
SQL_DIL_ADLARI = {'sqlite': 'SQLite', 'mysql': 'MySQL / MariaDB', 'postgresql': 'PostgreSQL'}
AD_RX = re.compile(r'^kanit-aktarim-(\d{8})-(\d{6})(?:-\d{1,3})?\.zip$')
ZAMAN_RX = re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
TARIH_RX = re.compile(r'^\d{4}-\d{2}-\d{2}$')
GECICI_RX = re.compile(r'^\.(?:snap|kanit-aktarim)-(\d+)-\d+\.(?:db|db-journal|zip\.part)$')
SQL_TOPLU_SATIR = 500
SQL_TOPLU_BAYT = 512 * 1024
# Artımlı paketin 'sonraki_sonra' değeri paket anından bu kadar saniye geridedir (API'deki DEGISIKLIK_GECIKME_SN gibi): guncelleme'yi
# damgalayıp anlık kopyadan hemen sonra biten bir yazım bir sonraki pakete kalır, kaybolmaz. Örtüşen satırlar id'ye göre üst üste yazılır.
ARTIMLI_GERI_PAY_SN = 5
ESKI_IS_SAAT = 12  # bu kadar saatten uzun süren 'calisiyor' satırı yarıda kalmış sayılır
_KILIT = threading.Lock()
AKTIF_IS = {'thread': None}  # testler ve durum sorgusu için son arka plan iş parçacığı

IS_SUTUNLARI = ('id,baslangic,bitis,durum,parametreler_json,dosya,boyut,kayit_sayisi,hata,kim,kaynak,yorum_sayisi,gorsel_sayisi,'
                'eksik_gorsel,imlec,sha256,surec,ilerleme')
SEMA = ('CREATE TABLE IF NOT EXISTS veri_aktarimlari ('
        'id INTEGER PRIMARY KEY, baslangic TEXT NOT NULL, bitis TEXT, durum TEXT NOT NULL DEFAULT \'calisiyor\', '
        'parametreler_json TEXT, dosya TEXT, boyut INTEGER, kayit_sayisi INTEGER, hata TEXT, kim TEXT, kaynak TEXT, '
        'yorum_sayisi INTEGER, gorsel_sayisi INTEGER, eksik_gorsel INTEGER, imlec TEXT, sha256 TEXT, surec TEXT, ilerleme TEXT)')


class AktarimHatasi(Exception):
    """Kullanıcıya gösterilecek Türkçe açıklama."""


# ------------------------------------------------------------------ alan tanımları (tek kaynak: CSV başlığı, JSONL, SQL, README)
# tür: id (tam sayı birincil anahtar), int, bool (0/1), kod (kısa metin), metin (uzun metin), zaman ('YYYY-AA-GG SS:DD:ss' yerel saat)
KAYIT_SUTUNLARI = (
    ('id', 'id', 'Kayıt numarası. Kalıcıdır, hiçbir zaman başka kayda verilmez; dış sistemde birincil anahtar olarak bunu kullanın.'),
    ('anahtar_ozet', 'kod', 'Kaydın iç anahtarının SHA-1 özeti (16 karakter). Kalıcıdır. Ham anahtar Telegram sohbet numarası içerdiği için verilmez.'),
    ('proje', 'kod', 'Proje kodu (projeler.csv → kod).'),
    ('proje_adi', 'metin', 'Projenin bugünkü görünen adı.'),
    ('kategori_kodu', 'kod', 'Kategorinin katalog kodu (kategoriler.csv → kod). Eski kayıtlarda boş olabilir.'),
    ('kategori', 'metin', 'Kayıt anındaki kategori adı (kayıtta yazılı olan).'),
    ('kategori_adi_guncel', 'metin', 'Kategorinin bugünkü katalog adı (kategori_kodu doluysa).'),
    ('personel', 'metin', 'Kanıtın ait olduğu personel (serbest metin).'),
    ('uye_id', 'metin', 'Üye numarası.'),
    ('ana_uye_id', 'metin', 'Ana üye numarası.'),
    ('lead_id', 'metin', 'Lead numarası.'),
    ('tip', 'kod', 'Arama tipi (ör. Sessiz / Telesekreter).'),
    ('tarih', 'zaman', 'Kanıt zamanı, sunucunun yerel saatiyle. Yalnız gün bilinen eski kayıtlarda saat 00:00:00; okunamayan değer boş (ham hâli tarih_ham).'),
    ('tarih_iso', 'kod', 'Aynı zaman, saat dilimi farkıyla ISO 8601 (ör. 2026-11-20T14:05:00+03:00).'),
    ('tarih_ham', 'metin', 'Tarihin ilk girildiği ham hâli (eski Excel aktarımından gelebilir).'),
    ('durum', 'kod', "Durum: 'onayli', 'bekliyor', 'reddedildi' (2.6.3) ya da 'silindi'."),
    ('onayli', 'bool', 'Takım lideri onayı: 1 = onaylı, 0 = bekliyor.'),
    ('onaylayan', 'metin', 'Onaylayan (ya da onayı son değiştiren) panel kullanıcısı.'),
    ('onay_zamani', 'zaman', 'Onayın (ya da onay kaldırmanın) zamanı.'),
    ('onay_kaynagi', 'kod', 'Onayın nereden verildiği (panel, eski Excel ...).'),
    ('ekleyen_id', 'kod', "Ekleyenin Telegram kullanıcı numarası (kisiler.csv → id) ya da panelden eklendiyse 'panel:<kullanıcı adı>'."),
    ('ekleyen_ad', 'metin', 'Ekleyenin görünen adı.'),
    ('kaynak', 'kod', "Kaydın kaynağı: 'telegram', 'panel' ya da 'legacy_excel' (eski Excel aktarımı)."),
    ('giris_tipi', 'kod', 'Giriş tipi (resim, yazılı ...).'),
    ('gorsel_baglanti', 'metin', 'Görselin dış bağlantısı (Gyazo / Snappark / Teamzone) ya da eski dosya yolu; yoksa boş.'),
    ('gorsel_turu', 'kod', 'Görsel bağlantısının türü (gyazo, yerel ...).'),
    ('gorsel2_baglanti', 'metin', 'İkinci görselin bağlantısı (albümle gönderilen ikinci resim); yoksa boş.'),
    ('gorsel_dosya', 'metin', "Pakete konan görsel dosyası (ör. 'gorseller/123.jpg'). Görseller istenmediyse ya da sunucuda bulunamadıysa boş."),
    ('gorsel2_dosya', 'metin', "Pakete konan ikinci görsel (ör. 'gorseller/123-2.jpg'); yoksa boş."),
    ('aciklama', 'metin', 'Açıklama.'),
    ('ek_not', 'metin', 'Ek not.'),
    ('ek_sorular_json', 'metin', 'Kategori sorularının yanıtları, JSON dizisi: [{"soru": kod, "etiket": soru metni, "cevap": yanıt}].'),
    ('yorum_sayisi', 'int', 'Kayda yazılmış yorum sayısı (yorumlar.csv).'),
    ('silindi', 'bool', '1 = kayıt panelde silinmiş (yumuşak silme; geri alınabilir), 0 = etkin.'),
    ('silen', 'metin', 'Silen panel kullanıcısı.'),
    ('silme_zamani', 'zaman', 'Silme zamanı.'),
    ('ilk_gorulme', 'zaman', 'Kaydın sisteme ilk girdiği zaman (eski Excel aktarımında; Telegram kayıtlarında boş olabilir).'),
    ('guncelleme', 'zaman', 'Kaydın son değiştiği zaman (düzenleme, onay, silme, yeni yorum). Artımlı aktarım bu alana göre yapılır.'),
    ('guncelleme_iso', 'kod', 'Aynı zaman, saat dilimi farkıyla ISO 8601.'),
    ('surum', 'int', 'Düzenleme sayacı: kayıt her değiştiğinde 1 artar (yorum eklemek artırmaz).'),
    ('aktarim_zamani', 'zaman', 'Bu paketin oluşturulduğu an.'),
)
# 2.5.1 (H): kayitlar.csv / kayitlar.jsonl'nin SON sütunu. SQL dökümüne (kp_kayitlar) konmaz: döküm "CREATE TABLE IF NOT EXISTS" +
# sütun adlı INSERT kullanır; eski paketle kurulmuş hedef tabloda bu sütun olmadığından artımlı paket yüklenirken hata verirdi.
KAYIT_DOSYA_SUTUNLARI = KAYIT_SUTUNLARI + (
    ('kategori_basligi', 'metin', "Panelde gösterilen kategori başlığı: katalog kategorisinin adı (yazım farkı olsa da) ya da katalogda "
                                  "olmayan yazımlarda 'Manuel kayıt'; kategorisizse boş. Yalnız CSV/JSONL'de (SQL dökümünde yok)."),
    # 2.6.0-Q (yalnız ekleme; SQL dökümüne konmaz, kategori_basligi ile aynı gerekçe)
    ('gyazo_durum', 'kod', "Gyazo durumu: 'tamam', 'bekliyor', 'yukleniyor', 'hatali' (bağlantı açılmıyor), 'yok' ya da boş (eski kayıt). "
                           "Yalnız CSV/JSONL'de."),
    ('sunucu_kopyasi', 'bool', '1 = görselin kalıcı bir kopyası sunucuda var (yerel dosya ya da Gyazo sunucu kopyası). Yalnız CSV/JSONL\'de.'),
    # 2.6.3 (yalnız ekleme; SQL dökümüne konmaz, kategori_basligi ile aynı gerekçe)
    ('reddedildi', 'bool', '1 = takım lideri kaydı reddetti (geçersiz saydı; raporlamada kullanılmaz), 0 = reddedilmedi. Onaylı ile birlikte 1 olmaz. '
                           "Yalnız CSV/JSONL'de."),
    ('reddeden', 'metin', "Reddeden panel kullanıcısı (reddedilmemişse boş). Yalnız CSV/JSONL'de."),
    ('red_zamani', 'zaman', "Reddetme zamanı (reddedilmemişse boş). Yalnız CSV/JSONL'de."),
    ('red_nedeni', 'metin', "Reddetme nedeni (isteğe bağlı, en çok 300 karakter). Yalnız CSV/JSONL'de."),
)
YORUM_SUTUNLARI = (
    ('id', 'id', 'Yorum numarası. Kalıcıdır; yorumlar silinmez ve değiştirilmez (yalnız eklenir).'),
    ('kayit_id', 'int', 'Yorumun ait olduğu kayıt (kayitlar.csv → id).'),
    ('kullanici', 'metin', "Yazan: panel kullanıcı adı ya da 'Telegram: <ad>' (kanıtı ekleyenin Telegram yanıtı)."),
    ('tur', 'kod', "'yorum', 'soru' (birine yöneltilmiş) ya da 'yanit'."),
    ('metin', 'metin', 'Yorum metni.'),
    ('zaman', 'zaman', 'Yazıldığı zaman.'),
    ('yanit_id', 'int', 'Yanıtsa, yanıtlanan yorumun numarası.'),
    ('alici', 'metin', "Soru/yanıt kime yöneltildiyse panel kullanıcı adı; Telegram'daki ekleyene gittiyse 'telegram'."),
)
PROJE_SUTUNLARI = (
    ('kod', 'kod', 'Proje kodu (kalıcı anahtar).'),
    ('ad', 'metin', 'Görünen ad.'),
    ('renk', 'kod', 'Paneldeki renk (#RRGGBB).'),
    ('sira', 'int', 'Sıralama.'),
    ('aktif', 'bool', '1 = etkin, 0 = kapatılmış.'),
)
KATEGORI_SUTUNLARI = (
    ('kod', 'kod', 'Kategori kodu (kalıcı anahtar).'),
    ('ad', 'metin', 'Görünen ad.'),
    ('mod', 'kod', 'Botta hangi bilgilerin sorulduğu (tek_uye, ark_ana, sessiz_tip ...).'),
    ('aktif', 'bool', '1 = etkin, 0 = kapatılmış.'),
    ('projeler', 'metin', 'Bu kategorinin açık olduğu proje kodları, virgülle.'),
    ('sorular_json', 'metin', 'Kategorinin ek soruları, JSON dizisi: [{"soru": kod, "etiket": metin, "tur": tip, "zorunlu": 0/1}].'),
)
KISI_SUTUNLARI = (
    ('id', 'kod', 'Telegram kullanıcı numarası (kayitlar.csv → ekleyen_id).'),
    ('ad', 'metin', 'Telegram görünen adı.'),
    ('kullanici_adi', 'metin', 'Telegram kullanıcı adı (@ olmadan); yoksa boş.'),
    ('ana_proje', 'kod', 'Panelde atanmış beklenen proje; yoksa boş.'),
    ('onayli', 'bool', '1 = botu kullanması onaylanmış.'),
    ('engelli', 'bool', '1 = engellenmiş.'),
)
AKTARIM_SUTUNLARI = (
    ('aktarim', 'kod', 'Paket adı (kanit-aktarim-....zip).'),
    ('olusturma', 'zaman', 'Paketin oluşturulduğu an.'),
    ('sonraki_sonra', 'zaman', 'Bir sonraki artımlı aktarımda --sonra için kullanılacak değer. Süzgeçli (eşitleme noktası olmayan) pakette boştur.'),
    ('kayit_sayisi', 'int', 'Paketteki kayıt sayısı.'),
    ('yorum_sayisi', 'int', 'Paketteki yorum sayısı.'),
    ('suzgec_json', 'metin', 'Uygulanan süzgeçler (JSON).'),
)
# SQL tablosu → (sütunlar, birincil anahtar)
SQL_TABLOLARI = (
    ('kp_projeler', PROJE_SUTUNLARI, 'kod'),
    ('kp_kategoriler', KATEGORI_SUTUNLARI, 'kod'),
    ('kp_kisiler', KISI_SUTUNLARI, 'id'),
    ('kp_kayitlar', KAYIT_SUTUNLARI, 'id'),
    ('kp_yorumlar', YORUM_SUTUNLARI, 'id'),
    ('kp_aktarim', AKTARIM_SUTUNLARI, 'aktarim'),
)
# Anlık kopyadan okunan kaynak sütunlar (izin listesi). Burada olmayan hiçbir sütun okunmaz.
KAYNAK_KAYIT_SUTUNLARI = ('id', 'anahtar', 'proje', 'kategori', 'kategori_code', 'personel', 'uye_id', 'ana_uye_id', 'lead_id', 'tip',
                          'tarih', 'tarih_ham', 'kt', 'kt_kim', 'kt_zaman', 'kt_kaynak', 'ekleyen_id', 'ekleyen_ad', 'kaynak', 'giris_tipi',
                          'link', 'link_turu', 'gorsel_dosya', 'gorsel2', 'gorsel2_dosya', 'aciklama', 'ek_not', 'cevaplar_json',
                          'soru_anlik_json', 'silindi', 'silen', 'silme_zamani', 'ilk_gorulme', 'guncelleme', 'surum')
KAYNAK_KAYIT_SUTUNLARI += ('gyazo_durum', 'gorsel_kopya')  # 2.6.0-Q: yalnız var/yok ve durum için okunur
KAYNAK_KAYIT_SUTUNLARI += ('red', 'red_kim', 'red_zaman', 'red_neden')  # 2.6.3
KAYNAK_YORUM_SUTUNLARI = ('id', 'kayit_id', 'kullanici', 'tur', 'metin', 'zaman', 'yanit_id', 'alici')


# ------------------------------------------------------------------ şema ve göç (db.baglan çağırır)

def ensure_schema(conn, simdi=None):
    """İş tablosu + bir kerelik göç (bayrak core_schema_250_aktarim). Çağıran transaction'ı açıktır (db.baglan)."""
    conn.execute(SEMA)
    conn.execute('CREATE INDEX IF NOT EXISTS ix_veri_aktarim_durum ON veri_aktarimlari(durum,id)')
    if db.ayar_al(conn, GECIS_BAYRAGI) != '1':
        guncelleme_doldur(conn, simdi=simdi)
    # Artımlı aktarım ve /api/v1/degisiklikler imleci (guncelleme, id) bu dizinle okunur; yorumlar kayda göre.
    conn.execute('CREATE INDEX IF NOT EXISTS ix_kayit_guncelleme ON kayitlar(guncelleme,id)')
    conn.execute('CREATE INDEX IF NOT EXISTS ix_yorum_kayit ON yorumlar(kayit_id,id)')
    db.ayar_yaz(conn, GECIS_BAYRAGI, '1')


def zaman_normal(deger):
    """'YYYY-AA-GG SS:DD:ss' ya da None. Yalnız gün → 00:00:00; ISO 'T' ve saniye kesri kabul edilir; okunamayan → None."""
    if deger is None:
        return None
    s = str(deger).strip()
    if not s:
        return None
    if TARIH_RX.match(s):
        s += ' 00:00:00'
    else:
        s = s.replace('T', ' ')[:19]
    if not ZAMAN_RX.match(s):
        return None
    try:
        datetime.strptime(s, '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return None
    return s


def guncelleme_doldur(conn, simdi=None):
    """guncelleme'si boş kayıtları doldurur (2.4.2'ye kadar bot kayıtları bu alanı hiç yazmıyordu).

    Sıra COALESCE(guncelleme, kt_zaman, ilk_gorulme, tarih) — gerekçe: önce SUNUCU SAATİYLE yazılmış zamanlar gelir. kt_zaman
    onay/onay kaldırma anıdır (kaydın bilinen en son değişikliği); ilk_gorulme kaydın sisteme girdiği andır. tarih en sona kalır,
    çünkü kanıt zamanıdır: Telegram/Excel/kullanıcıdan gelir, yalnız gün olabilir, bozuk ya da İLERİ tarihli olabilir. İleri
    tarihli bir guncelleme dış sistemin imlecini gerçek değişikliklerin ötesine iter ve sonraki değişiklikler kaçardı; bu yüzden
    değer ayrıca göç anına kırpılır. Hiçbiri okunamıyorsa göç anı yazılır (kayıt bir sonraki artımlı aktarımda da gelir).
    surum değişmez (iyimser kilit sayacı; düzenleme formları bozulmasın)."""
    an = simdi or db.simdi()
    satirlar = conn.execute("SELECT id,kt_zaman,ilk_gorulme,tarih FROM kayitlar WHERE guncelleme IS NULL OR TRIM(guncelleme)=''").fetchall()
    guncel = []
    for r in satirlar:
        deger = None
        for aday in (r['kt_zaman'], r['ilk_gorulme'], r['tarih']):
            deger = zaman_normal(aday)
            if deger:
                break
        if not deger or deger > an:
            deger = an
        guncel.append((deger, r['id']))
    conn.executemany('UPDATE kayitlar SET guncelleme=? WHERE id=?', guncel)
    return len(guncel)


# ------------------------------------------------------------------ yollar, süzgeç

def disa_dizini(ayar):
    return Path(ayar['BOT_KLASOR']) / 'disa'


def _dizin_hazirla(ayar):
    dizin = disa_dizini(ayar)
    try:
        dizin.mkdir(mode=0o700, exist_ok=True)
    except OSError:
        pass
    if not dizin.is_dir() or not os.access(dizin, os.W_OK | os.X_OK):
        raise AktarimHatasi('Aktarım klasörü %s yok ya da panel hesabı (kanit) yazamıyor. Sunucuda: sudo install -d -m 700 -o kanit -g kanit %s'
                            % (dizin, dizin))
    return dizin


def saat_dilimi():
    return (os.getenv('DISA_SAAT_DILIMI', '') or '').strip() or 'Europe/Istanbul'


def _iso(deger, bolge):
    if not deger:
        return None
    try:
        from zoneinfo import ZoneInfo
        return datetime.strptime(deger, '%Y-%m-%d %H:%M:%S').replace(tzinfo=ZoneInfo(bolge)).isoformat()
    except Exception:
        return deger.replace(' ', 'T')


def suzgec_coz(veri):
    """Form / CLI değerlerinden doğrulanmış süzgeç. ValueError: Türkçe açıklama."""
    veri = veri or {}

    def al(ad, vars_=''):
        v = veri.get(ad, vars_)
        return '' if v is None else v
    projeler = []
    ham = al('projeler', []) or al('proje', [])
    if isinstance(ham, str):
        ham = [ham]
    for parca in ham:
        for p in str(parca).split(','):
            p = p.strip().upper()
            if p and p != 'HEPSI':
                if not re.fullmatch(r'[A-Z0-9_]{1,24}', p):
                    raise ValueError('Geçersiz proje kodu: ' + p[:30])
                projeler.append(p)
    durum = str(al('durum', 'hepsi') or 'hepsi').strip().lower().replace('ı', 'i')
    durum = {'onaylı': 'onayli', 'silinen': 'silinenler', 'silinenler_dahil': 'silinenler', 'silinen-dahil': 'silinenler'}.get(durum, durum)
    if durum not in DURUMLAR:
        raise ValueError('Durum hepsi, onayli, bekleyen ya da silinenler olmalı.')
    baslangic = str(al('baslangic')).strip(); bitis = str(al('bitis')).strip()
    for ad, v in (('Başlangıç', baslangic), ('Bitiş', bitis)):
        if v and not (TARIH_RX.match(v) and zaman_normal(v)):
            raise ValueError(ad + ' tarihi YYYY-AA-GG biçiminde olmalı (ör. 2026-11-01).')
    if baslangic and bitis and baslangic > bitis:
        raise ValueError('Başlangıç tarihi bitişten sonra olamaz.')
    sonra = str(al('sonra')).strip()
    if sonra:
        n = zaman_normal(sonra)
        if not n or not (ZAMAN_RX.match(sonra) or TARIH_RX.match(sonra)):
            raise ValueError("Artımlı aktarım değeri 'YYYY-AA-GG SS:DD:ss' biçiminde olmalı (ör. 2026-11-20 14:05:00).")
        sonra = n
    sql = str(al('sql')).strip().lower()
    sql = {'yok': '', 'hayir': '', 'postgres': 'postgresql', 'pg': 'postgresql', 'mariadb': 'mysql'}.get(sql, sql)
    if sql and sql not in SQL_DILLERI:
        raise ValueError('SQL dili sqlite, mysql ya da postgresql olmalı.')
    gorseller = al('gorseller', False)
    gorseller = gorseller is True or str(gorseller).strip().lower() in ('1', 'true', 'evet', 'on', 'acik')
    return dict(projeler=list(dict.fromkeys(projeler)), durum=durum, baslangic=baslangic, bitis=bitis, sonra=sonra,
                gorseller=gorseller, sql=sql or None)


def esitleme_noktasi_mi(f):
    """Bu süzgeçle biten iş bir EŞİTLEME NOKTASI mı (imleci bir sonraki artımlı aktarımda kullanılabilir mi)?

    Yalnız süzgeçsiz iş: proje ve kanıt tarihi süzgeci yok; durum 'hepsi' (ya da silinmişler dahil 'silinenler') veya iş zaten
    artımlı (artımlıda durum süzgeci uygulanmaz). Süzgeçli tek seferlik paket (yalnız bir proje, bir tarih aralığı, yalnız onaylı)
    imleci ilerletseydi, süzgecinin dışında kalıp bu arada değişen kayıtlar hedef veritabanına hiç gitmezdi."""
    f = f or {}
    if f.get('projeler') or f.get('baslangic') or f.get('bitis'):
        return False
    return bool(f.get('sonra')) or (f.get('durum') or 'hepsi') in ('hepsi', 'silinenler')


ESITLEME_KURALI = ('Eşitleme (yalnız değişenler) için aktarımlar proje ve kanıt tarihi süzgeci olmadan, `--durum hepsi` ile '
                   '(ya da artımlı, `--sonra` / `--son-aktarimdan` ile) alınmalıdır.')


def son_esitleme_noktasi(conn):
    """En yeni eşitleme noktası işi (imleci dolu, başarılı; dosyası saklama ile silinmiş olabilir) ya da None."""
    for r in conn.execute("SELECT id,imlec,parametreler_json FROM veri_aktarimlari WHERE durum IN ('tamam','silindi') "
                          'AND imlec IS NOT NULL ORDER BY id DESC LIMIT 50'):
        try:
            f = json.loads(r['parametreler_json']) if r['parametreler_json'] else None
        except (ValueError, TypeError):
            continue
        if f is None or esitleme_noktasi_mi(f):  # parametresiz eski satır: imleç yalnız eşitleme noktasında yazılır
            return dict(r)
    return None


def suzgec_metni(f):
    parcalar = ['projeler: ' + (', '.join(f['projeler']) if f['projeler'] else 'hepsi'), 'durum: ' + DURUM_ADLARI[f['durum']]]
    if f['baslangic'] or f['bitis']:
        parcalar.append('kanıt tarihi: %s → %s' % (f['baslangic'] or '…', f['bitis'] or '…'))
    if f['sonra']:
        parcalar.append('yalnız şu andan sonra değişenler: ' + f['sonra'] + ' (durum süzgeci uygulanmaz)')
    parcalar.append('görseller: ' + ('evet' if f['gorseller'] else 'hayır'))
    parcalar.append('SQL: ' + (SQL_DIL_ADLARI[f['sql']] if f['sql'] else 'yok'))
    return ' · '.join(parcalar)


def _kosul(f, alias=''):
    a = (alias + '.') if alias else ''
    kosul, par = [], []
    if f['projeler']:
        kosul.append(a + 'proje IN (%s)' % ','.join('?' * len(f['projeler']))); par.extend(f['projeler'])
    durum = {'hepsi': a + 'silindi=0', 'onayli': '(%ssilindi=0 AND %skt=1)' % (a, a), 'bekleyen': '(%ssilindi=0 AND %skt=0 AND %sred=0)' % (a, a, a),  # 2.6.3: reddedilen bekleyen değil
             'silinenler': ''}[f['durum']]
    if f['sonra']:
        # Artımlı aktarımda durum süzgeci uygulanmaz: değişen her kayıt (onayı kaldırılan, sonradan onaylanan, silinen) gelir ve
        # hedef sistem onayli / silindi / durum alanlarına bakarak karar verir. Yoksa 'yalnız onaylı' artımlı pakette onayı kaldırılan
        # kayıt hiç bildirilmez ve hedefte onaylı kalırdı.
        durum = ''
    if durum:
        kosul.append(durum)
    if f['baslangic']:
        kosul.append(a + 'tarih >= ?'); par.append(f['baslangic'])
    if f['bitis']:
        kosul.append(a + 'tarih <= ?'); par.append(f['bitis'] + ' 23:59:59')
    if f['sonra']:
        # >= : aynı saniyedeki değişiklik kaçmasın; tekrar gelen satır upsert sayesinde zararsızdır.
        kosul.append(a + 'guncelleme >= ?'); par.append(f['sonra'])
    return (' AND '.join(kosul) or '1=1'), par


# ------------------------------------------------------------------ görseller (yalnız sunucuda olan dosyalar; ağa çıkmaz)

def _gorsel_bul(cozucu, kayit, ikinci):
    """(yol | None, neden). Yerel dosya → Gyazo önbelleği → Snappark/Teamzone önbelleği."""
    if cozucu is None:
        return None, 'görsel çözücü yok'
    d = dict(kayit)
    if ikinci:
        d['_gorsel2'] = True
        if not (d.get('gorsel2_dosya') or d.get('gorsel2')):
            return None, ''
    elif not (d.get('gorsel_dosya') or d.get('link')):
        return None, ''
    yol = None
    try:
        yol, _ = cozucu.yerel_dosya(d)
        if not yol:
            kimlik = cozucu.gyazo_kimlik(d)
            yol = cozucu._gyazo_onbellek(kimlik) if kimlik else None
        if not yol and cozucu.dis_cozum(d):
            yol = cozucu.dis_onbellek(d)
    except Exception:
        yol = None
    if yol and os.path.isfile(yol):
        try:
            if os.path.getsize(yol) > 0:
                return yol, ''
        except OSError:
            pass
    return None, 'sunucuda kopyası yok (Gyazo/dış görsel önbellekte değil ya da dosya bulunamadı)'


def _uzanti(yol):
    uz = Path(yol).suffix.lower()
    uz = {'.jpeg': '.jpg', '.jpe': '.jpg'}.get(uz, uz)
    return uz if re.fullmatch(r'\.[a-z0-9]{1,5}', uz or '') else '.jpg'


def _gorsel_plani(conn, where, par, cozucu):
    """{kayit_id: [(yol, zip_adi) | None, (yol, zip_adi) | None]}, eksikler listesi, toplam bayt."""
    plan, eksik, toplam = {}, [], 0
    sql = f'SELECT id,proje,anahtar,gorsel_dosya,link,link_turu,gorsel2,gorsel2_dosya,gorsel_kopya,gorsel2_kopya FROM kayitlar WHERE {where} ORDER BY id'
    for r in conn.execute(sql, par):
        d = {k: r[k] for k in r.keys()}
        ogeler = [None, None]
        for i, ikinci in enumerate((False, True)):
            yol, neden = _gorsel_bul(cozucu, d, ikinci)
            if yol:
                ad = 'gorseller/%d%s%s' % (r['id'], '-2' if ikinci else '', _uzanti(yol))
                ogeler[i] = (yol, ad)
                try:
                    toplam += os.path.getsize(yol)
                except OSError:
                    pass
            elif neden:
                eksik.append((r['id'], 2 if ikinci else 1, (d.get('gorsel2') if ikinci else d.get('link')) or '', neden))
        if ogeler[0] or ogeler[1]:
            plan[r['id']] = ogeler
    return plan, eksik, toplam


# ------------------------------------------------------------------ tahmin

def _mb(bayt):
    mb = bayt / 1048576.0
    return ('%.1f' % mb).replace('.', ',') if mb < 100 else '%d' % round(mb)


def tahmin(conn, f, cozucu=None):
    """İndirmeden önce boyut tahmini (canlı veritabanından kısa sayımlar; yazmaz)."""
    where, par = _kosul(f)
    kayit = conn.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {where}', par).fetchone()[0]
    where_k, par_k = _kosul(f, 'k')
    ysql = f'SELECT COUNT(*) FROM yorumlar y JOIN kayitlar k ON k.id=y.kayit_id WHERE {where_k}'
    ypar = list(par_k)  # pakete giren kaydın bütün yorumları (artımlıda da: sonradan kapsama giren kaydın eski yorumları kaybolmasın)
    yorum = conn.execute(ysql, ypar).fetchone()[0]
    gorsel = eksik = gorsel_bayt = 0
    if f['gorseller']:
        plan, eksikler, gorsel_bayt = _gorsel_plani(conn, where, par, cozucu)
        gorsel = sum(1 for v in plan.values() for x in v if x); eksik = len(eksikler)
    metin_bayt = kayit * (2300 + (1500 if f['sql'] else 0)) + yorum * (420 + (250 if f['sql'] else 0)) + 64 * 1024
    bayt = int(metin_bayt * 0.3) + gorsel_bayt  # metin dosyaları sıkıştırılır (~%30); görseller olduğu gibi
    metin = 'yaklaşık %d kayıt, %d görsel, ~%s MB' % (kayit, gorsel, _mb(bayt))
    if eksik:
        metin += ' (%d görselin sunucuda kopyası yok; listesi pakette)' % eksik
    return dict(kayit=kayit, yorum=yorum, gorsel=gorsel, eksik_gorsel=eksik, gorsel_bayt=gorsel_bayt, bayt=bayt, metin=metin)


# ------------------------------------------------------------------ anlık kopya

def _pid_canli(pid):
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, ValueError, OverflowError):
        return True
    return True


def gecicileri_temizle(ayar):
    """Ölü süreçlerden kalan .snap-*.db ve .zip.part dosyalarını siler (canlı süreçlerinkine dokunmaz)."""
    dizin = disa_dizini(ayar)
    silinen = 0
    try:
        adlar = os.listdir(dizin)
    except OSError:
        return 0
    for ad in adlar:
        m = GECICI_RX.match(ad)
        if m and not _pid_canli(m.group(1)):
            try:
                os.unlink(dizin / ad); silinen += 1
            except OSError:
                pass
    return silinen


@contextmanager
def anlik_kopya(db_yolu, dizin):
    """Canlı veritabanının yedek API ile alınmış tutarlı kopyası (salt okunur kaynak; 600). Çıkışta her durumda silinir."""
    yol = Path(dizin) / ('.snap-%d-%d.db' % (os.getpid(), time.monotonic_ns()))
    fd = os.open(yol, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    os.close(fd)
    hedef = None
    try:
        kaynak = sqlite3.connect('file:' + quote(str(Path(db_yolu).resolve())) + '?mode=ro', uri=True, timeout=30)
        try:
            hedef = sqlite3.connect(str(yol), timeout=30)
            kaynak.backup(hedef)
        finally:
            kaynak.close()
        hedef.execute('PRAGMA journal_mode=DELETE')
        hedef.row_factory = sqlite3.Row
        yield hedef
    finally:
        if hedef is not None:
            hedef.close()
        for y in (yol, Path(str(yol) + '-journal')):
            try:
                y.unlink()
            except FileNotFoundError:
                pass


# ------------------------------------------------------------------ satır üreticileri

def _temiz(v):
    if isinstance(v, bytes):
        v = v.decode('utf-8', 'replace')
    if isinstance(v, str):
        return db.metin_temizle(v)
    return v


def _anahtar_ozet(anahtar):
    return hashlib.sha1(str(anahtar or '').encode('utf-8')).hexdigest()[:16]


def _ek_sorular(r):
    try:
        anlik = json.loads(r['soru_anlik_json']) if r['soru_anlik_json'] else []
    except (ValueError, TypeError):
        anlik = []
    if isinstance(anlik, dict):
        anlik = anlik.get('questions', [])
    try:
        cevaplar = json.loads(r['cevaplar_json']) if r['cevaplar_json'] else {}
    except (ValueError, TypeError):
        cevaplar = {}
    if not isinstance(cevaplar, dict):
        cevaplar = {}
    sonuc, gorulen = [], set()
    for q in anlik if isinstance(anlik, list) else []:
        if isinstance(q, dict) and isinstance(q.get('key'), str):
            gorulen.add(q['key'])
            sonuc.append({'soru': q['key'], 'etiket': str(q.get('label') or q['key']), 'cevap': cevaplar.get(q['key'], '')})
    for k, v in cevaplar.items():
        if k not in gorulen:
            sonuc.append({'soru': str(k), 'etiket': str(k), 'cevap': v})
    return json.dumps(sonuc, ensure_ascii=False, separators=(',', ':')) if sonuc else None


class _Katalog:
    def __init__(self, conn):
        tablolar = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.projeler = {}
        if 'projeler' in tablolar:
            for r in conn.execute('SELECT code,label,color,sort_order,aktif FROM projeler ORDER BY sort_order,code'):
                self.projeler[r['code']] = r
        kat_sutun = {r['name'] for r in conn.execute('PRAGMA table_info(kategoriler)')}
        self.kategoriler = {}
        for r in conn.execute('SELECT code,label,mode,aktif FROM kategoriler ORDER BY code' if 'aktif' in kat_sutun else
                              'SELECT code,label,mode,1 aktif FROM kategoriler ORDER BY code'):
            self.kategoriler[r['code']] = r
        from . import kategori_baslik
        self.baslik = kategori_baslik.harita_kur(self.kategoriler.values())
        self.kategori_projeleri, self.sorular = {}, {}
        if 'proje_kategorileri' in tablolar:
            for r in conn.execute('SELECT proje_code,kategori_code FROM proje_kategorileri WHERE aktif=1 ORDER BY sort_order,proje_code'):
                self.kategori_projeleri.setdefault(r['kategori_code'], []).append(r['proje_code'])
        if 'kategori_sorular' in tablolar:
            for r in conn.execute('SELECT kategori_code,soru_key,label,type,required FROM kategori_sorular WHERE aktif=1 ORDER BY sort_order,soru_key'):
                self.sorular.setdefault(r['kategori_code'], []).append(
                    {'soru': r['soru_key'], 'etiket': r['label'], 'tur': r['type'], 'zorunlu': int(r['required'] or 0)})


def _kayit_satiri(r, katalog, yorum_sayilari, plan, bolge, an):
    kt = 1 if r['kt'] else 0
    sil = 1 if r['silindi'] else 0
    red = 1 if 'red' in r.keys() and r['red'] else 0  # 2.6.3
    tarih = zaman_normal(r['tarih'])
    guncelleme = zaman_normal(r['guncelleme'])
    proje = katalog.projeler.get(r['proje'])
    kat = katalog.kategoriler.get(r['kategori_code']) if r['kategori_code'] else None
    gorsel = plan.get(r['id']) or (None, None)
    d = {
        'id': int(r['id']), 'anahtar_ozet': _anahtar_ozet(r['anahtar']), 'proje': r['proje'],
        'proje_adi': proje['label'] if proje else r['proje'], 'kategori_kodu': r['kategori_code'], 'kategori': r['kategori'],
        'kategori_adi_guncel': kat['label'] if kat else None, 'personel': r['personel'], 'uye_id': r['uye_id'],
        'ana_uye_id': r['ana_uye_id'], 'lead_id': r['lead_id'], 'tip': r['tip'], 'tarih': tarih, 'tarih_iso': _iso(tarih, bolge),
        'tarih_ham': r['tarih_ham'], 'durum': 'silindi' if sil else 'reddedildi' if red else ('onayli' if kt else 'bekliyor'), 'onayli': kt,
        'onaylayan': r['kt_kim'], 'onay_zamani': zaman_normal(r['kt_zaman']), 'onay_kaynagi': r['kt_kaynak'],
        'ekleyen_id': r['ekleyen_id'], 'ekleyen_ad': r['ekleyen_ad'], 'kaynak': r['kaynak'], 'giris_tipi': r['giris_tipi'],
        'gorsel_baglanti': r['link'], 'gorsel_turu': r['link_turu'], 'gorsel2_baglanti': r['gorsel2'],
        'gorsel_dosya': gorsel[0][1] if gorsel[0] else None, 'gorsel2_dosya': gorsel[1][1] if gorsel[1] else None,
        'aciklama': r['aciklama'], 'ek_not': r['ek_not'], 'ek_sorular_json': _ek_sorular(r),
        'yorum_sayisi': int(yorum_sayilari.get(r['id'], 0)), 'silindi': sil, 'silen': r['silen'],
        'silme_zamani': zaman_normal(r['silme_zamani']), 'ilk_gorulme': zaman_normal(r['ilk_gorulme']), 'guncelleme': guncelleme,
        'guncelleme_iso': _iso(guncelleme, bolge), 'surum': int(r['surum'] or 1), 'aktarim_zamani': an,
    }
    from . import kategori_baslik
    b = katalog.baslik.baslik(r['kategori'], r['kategori_code'])
    d['kategori_basligi'] = None if b == kategori_baslik.BOS else b
    anahtarlar = r.keys()  # 2.6.0-Q: kopyanın yolu verilmez, yalnız var/yok
    d['gyazo_durum'] = r['gyazo_durum'] if 'gyazo_durum' in anahtarlar else None
    from .gyazo_oncelik import sunucu_kopyasi_var  # panel ve API ile tek tanım
    d['sunucu_kopyasi'] = 1 if sunucu_kopyasi_var(r) else 0
    d['reddedildi'] = red  # 2.6.3
    d['reddeden'] = r['red_kim'] if red else None
    d['red_zamani'] = zaman_normal(r['red_zaman']) if red else None
    d['red_nedeni'] = r['red_neden'] if red else None
    return {k: _temiz(d[k]) for k, _, _ in KAYIT_DOSYA_SUTUNLARI}


def _yorum_satiri(r):
    alici = r['alici']
    if alici and str(alici).startswith('tg:'):
        alici = 'telegram'  # Telegram sohbet numarası verilmez
    d = {'id': int(r['id']), 'kayit_id': int(r['kayit_id']), 'kullanici': r['kullanici'], 'tur': r['tur'] or 'yorum', 'metin': r['metin'],
         'zaman': zaman_normal(r['zaman']), 'yanit_id': int(r['yanit_id']) if r['yanit_id'] is not None else None, 'alici': alici}
    return {k: _temiz(d[k]) for k, _, _ in YORUM_SUTUNLARI}


def _proje_satirlari(katalog):
    for r in katalog.projeler.values():
        yield {'kod': r['code'], 'ad': _temiz(r['label']), 'renk': r['color'], 'sira': int(r['sort_order'] or 0), 'aktif': 1 if r['aktif'] else 0}


def _kategori_satirlari(katalog):
    for kod, r in katalog.kategoriler.items():
        sorular = katalog.sorular.get(kod)
        yield {'kod': kod, 'ad': _temiz(r['label']), 'mod': r['mode'], 'aktif': 1 if r['aktif'] else 0,
               'projeler': ','.join(katalog.kategori_projeleri.get(kod, [])) or None,
               'sorular_json': json.dumps(sorular, ensure_ascii=False, separators=(',', ':')) if sorular else None}


# ------------------------------------------------------------------ CSV / JSONL

def csv_hucre(v):
    """Excel için: None → boş; =, +, -, @, sekme, satır başı ile başlayan metnin başına ' (formül enjeksiyonu engeli)."""
    if v is None:
        return ''
    if isinstance(v, bool):
        return '1' if v else '0'
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if s[:1] in ('=', '+', '-', '@', '\t', '\r'):
        return "'" + s
    return s


class _Ozetli(io.RawIOBase):
    """Yazılan baytları sayar ve SHA-256 özetini tutar (README / manifest için)."""

    def __init__(self, ic):
        super().__init__()
        self.ic, self.ozet, self.bayt = ic, hashlib.sha256(), 0

    def writable(self):
        return True

    def write(self, b):
        b = bytes(b)
        self.ozet.update(b); self.bayt += len(b)
        self.ic.write(b)
        return len(b)

    def close(self):
        if not self.closed:
            self.ic.close()
        super().close()


class _ZipYazici:
    def __init__(self, zf):
        self.zf, self.dosyalar = zf, {}

    @contextmanager
    def metin(self, ad, bom=False):
        ham = _Ozetli(self.zf.open(ad, 'w', force_zip64=True))
        tampon = io.BufferedWriter(ham, 256 * 1024)
        akis = io.TextIOWrapper(tampon, encoding='utf-8-sig' if bom else 'utf-8', newline='')
        try:
            yield akis
        finally:
            akis.close()
            self.dosyalar[ad] = {'bayt': ham.bayt, 'sha256': ham.ozet.hexdigest()}

    def csv(self, ad, sutunlar, satirlar):
        n = 0
        with self.metin(ad, bom=True) as akis:
            w = csv.writer(akis, delimiter=';', lineterminator='\r\n', quoting=csv.QUOTE_MINIMAL)
            w.writerow([s for s, _, _ in sutunlar])
            for d in satirlar:
                w.writerow([csv_hucre(d[s]) for s, _, _ in sutunlar]); n += 1
        return n

    def jsonl(self, ad, satirlar):
        n = 0
        with self.metin(ad) as akis:
            for d in satirlar:
                akis.write(json.dumps(d, ensure_ascii=False, separators=(',', ':')) + '\n'); n += 1
        return n


# ------------------------------------------------------------------ SQL dökümü

# 'kod' (kısa metin) sütunlarının bir kısmı serbest metindir (tip panelde 500 karaktere kadar, eski Excel'de sınırsız): uzunluk sınırı
# konmaz, yoksa tek uzun değer PostgreSQL (ON_ERROR_STOP) ve katı kip MySQL yüklemesini keser. VARCHAR(191) yalnız birincil
# anahtar metin sütunlarında kalır (proje/kategori kodu, Telegram no, paket adı; utf8mb4 dizin sınırı).
SQL_TURLERI = {
    'sqlite': {'id': 'INTEGER PRIMARY KEY', 'int': 'INTEGER', 'bool': 'INTEGER', 'kod': 'TEXT', 'metin': 'TEXT', 'zaman': 'TEXT'},
    'mysql': {'id': 'BIGINT NOT NULL PRIMARY KEY', 'int': 'BIGINT NULL', 'bool': 'TINYINT NULL', 'kod': 'MEDIUMTEXT NULL',
              'metin': 'MEDIUMTEXT NULL', 'zaman': 'DATETIME NULL'},
    'postgresql': {'id': 'BIGINT PRIMARY KEY', 'int': 'BIGINT', 'bool': 'SMALLINT', 'kod': 'TEXT', 'metin': 'TEXT',
                   'zaman': 'TIMESTAMP'},
}


def sql_ad(ad, dil):
    """Tablo / sütun adı her dilde tırnaklanır: MySQL'de `mod` gibi ayrılmış kelimeler (MOD işleci) tırnaksız sözdizimi hatasıdır.
    Adlar küçük harf ve ASCII olduğundan PostgreSQL'de tırnak büyük/küçük harfi değiştirmez (sorgularda tırnaksız da yazılabilir)."""
    if not re.fullmatch(r'[a-z_][a-z0-9_]*', ad):
        raise ValueError(ad)
    return ('`%s`' if dil == 'mysql' else '"%s"') % ad


def sql_metin(v, dil):
    """Dile göre tırnaklanmış SQL değeri. Kontrol karakterleri (NUL dahil) önceden temizlenir."""
    if v is None:
        return 'NULL'
    if isinstance(v, bool):
        return '1' if v else '0'
    if isinstance(v, int):
        return str(v)
    s = db.metin_temizle(str(v))
    if dil == 'mysql':
        # Dosya başında NO_BACKSLASH_ESCAPES kapatılır; ters bölü ve tek tırnak kaçırılır, satır sonu \n olur.
        s = s.replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n').replace('\t', '\\t')
        return "'" + s + "'"
    return "'" + s.replace("'", "''") + "'"  # sqlite ve postgresql (standard_conforming_strings=on): '' kuralı, ters bölü düz karakter


def _sql_tablo(dil, tablo, sutunlar, anahtar):
    turler = SQL_TURLERI[dil]
    satirlar = []
    for ad, tur, _ in sutunlar:
        t = turler[tur]
        if ad == anahtar and tur != 'id':
            t = {'sqlite': 'TEXT PRIMARY KEY', 'mysql': 'VARCHAR(191) NOT NULL PRIMARY KEY', 'postgresql': 'VARCHAR(191) PRIMARY KEY'}[dil]
        satirlar.append('  %s %s' % (sql_ad(ad, dil), t))
    son = ') ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;' if dil == 'mysql' else ');'
    return 'CREATE TABLE IF NOT EXISTS %s (\n%s\n%s' % (sql_ad(tablo, dil), ',\n'.join(satirlar), son)


def _sql_upsert_sonu(dil, sutunlar, anahtar):
    digerleri = [sql_ad(s, dil) for s, _, _ in sutunlar if s != anahtar]
    if dil == 'mysql':
        return 'ON DUPLICATE KEY UPDATE ' + ', '.join('%s=VALUES(%s)' % (s, s) for s in digerleri)
    if dil == 'postgresql':
        return 'ON CONFLICT (%s) DO UPDATE SET ' % sql_ad(anahtar, dil) + ', '.join('%s=EXCLUDED.%s' % (s, s) for s in digerleri)
    return ''


def _sql_veri(akis, dil, tablo, sutunlar, anahtar, satirlar):
    ad_listesi = ', '.join(sql_ad(s, dil) for s, _, _ in sutunlar)
    bas = ('INSERT OR REPLACE INTO %s (%s) VALUES\n' if dil == 'sqlite' else 'INSERT INTO %s (%s) VALUES\n') % (sql_ad(tablo, dil), ad_listesi)
    son = _sql_upsert_sonu(dil, sutunlar, anahtar)
    acik = 'START TRANSACTION;\n' if dil == 'mysql' else 'BEGIN;\n'
    toplu, bayt, n = [], 0, 0

    def bosalt():
        if toplu:
            akis.write(acik + bas + ',\n'.join(toplu) + ('\n' + son if son else '') + ';\nCOMMIT;\n')
            toplu.clear()
    for d in satirlar:
        deger = '(' + ', '.join(sql_metin(d[s], dil) for s, _, _ in sutunlar) + ')'
        toplu.append(deger); bayt += len(deger); n += 1
        if len(toplu) >= SQL_TOPLU_SATIR or bayt >= SQL_TOPLU_BAYT:
            bosalt(); bayt = 0
    bosalt()
    return n


def _sql_baslik(dil, ad, an):
    satirlar = ['-- Kanıt Paneli veri aktarımı — %s dökümü (%s, %s)' % (SQL_DIL_ADLARI[dil], ad, an),
                '-- Tablolar kp_ önekiyle kurulur (CREATE TABLE IF NOT EXISTS); satırlar birincil anahtara göre eklenir ya da güncellenir.',
                '-- Bu dosyayı iki kez çalıştırmak güvenlidir; artımlı paketler sırayla uygulanabilir. Kayıtlar silinmez: silindi=1 olur.']
    if dil == 'mysql':
        satirlar += ['-- Yükleme: mysql --default-character-set=utf8mb4 -u KULLANICI -p VERITABANI < veritabani-mysql.sql',
                     'SET NAMES utf8mb4;',
                     "SET SESSION sql_mode = TRIM(BOTH ',' FROM REPLACE(CONCAT(',', @@SESSION.sql_mode, ','), ',NO_BACKSLASH_ESCAPES,', ','));"]
    elif dil == 'postgresql':
        satirlar += ['-- Yükleme: psql -d VERITABANI -v ON_ERROR_STOP=1 -f veritabani-postgresql.sql',
                     "SET client_encoding = 'UTF8';", 'SET standard_conforming_strings = on;']
    else:
        satirlar += ['-- Yükleme: sqlite3 hedef.db < veritabani-sqlite.sql', 'PRAGMA foreign_keys=OFF;']
    return '\n'.join(satirlar) + '\n\n'


# ------------------------------------------------------------------ README_VERI.md

def _readme(ad, an, f, sayilar, imlec, dosyalar, bolge, surum):
    def tablo(sutunlar):
        tur_adi = {'id': 'tam sayı (anahtar)', 'int': 'tam sayı', 'bool': '0 / 1', 'kod': 'kısa metin', 'metin': 'metin', 'zaman': 'tarih-saat'}
        return '\n'.join(['| Alan | Tür | Anlamı |', '|---|---|---|'] +
                         ['| %s | %s | %s |' % (s, tur_adi[t], a.replace('|', '/')) for s, t, a in sutunlar])
    sql_ad = 'veritabani-%s.sql' % f['sql'] if f['sql'] else None
    b = []
    b.append('# Kanıt Paneli — veri aktarımı paketi\n')
    b.append('Paket: `%s` · oluşturma: %s (%s) · panel sürümü: %s\n' % (ad, an, bolge, surum or '?'))
    b.append('Uygulanan süzgeçler: %s\n' % suzgec_metni(f))
    b.append('Sayılar: %d kayıt, %d yorum, %d proje, %d kategori, %d Telegram kişisi%s.\n' % (
        sayilar['kayit'], sayilar['yorum'], sayilar['proje'], sayilar['kategori'], sayilar['kisi'],
        (', %d görsel (%d görselin sunucuda kopyası yoktu)' % (sayilar['gorsel'], sayilar['eksik_gorsel'])) if f['gorseller'] else ''))
    b.append('\n## Dosyalar\n')
    b.append('| Dosya | İçerik |\n|---|---|')
    aciklama = {'kayitlar.csv': 'Kayıtlar, Excel için (UTF-8 BOM, `;` ayraç, CRLF satır sonu).',
                'kayitlar.jsonl': 'Kayıtlar, satır başına bir JSON nesnesi (UTF-8). Programla okumak için en sağlam biçim.',
                'yorumlar.csv': 'Yorumlar (Excel için).', 'yorumlar.jsonl': 'Yorumlar, satır başına bir JSON.',
                'projeler.csv': 'Projeler.', 'kategoriler.csv': 'Kategoriler, açık oldukları projeler ve ek soruları.',
                'kisiler.csv': 'Bu paketteki kayıtları Telegram botuyla ekleyen kişiler.',
                'gorsel_eksik.csv': 'Pakete konamayan görseller (kayıt, hangi görsel, bağlantı, neden).',
                'manifest.json': 'Makinece okunur özet: sayılar, süzgeçler, imleç, her dosyanın SHA-256 özeti.'}
    if sql_ad:
        aciklama[sql_ad] = '%s veritabanına doğrudan yüklenecek SQL dökümü.' % SQL_DIL_ADLARI[f['sql']]
    for d in sorted(dosyalar):
        b.append('| `%s` | %s |' % (d, aciklama.get(d, '')))
    if f['gorseller']:
        b.append('| `gorseller/` | Görsel dosyaları: `<kayıt id>.<uzantı>`, ikinci görsel `<kayıt id>-2.<uzantı>`. |')
    b.append('| `README_VERI.md` | Bu dosya. |\n')
    b.append('## Temel kurallar\n')
    b.append('- **Kimlik:** `id` kalıcıdır; bir kayıt silinse de numarası başka kayda verilmez. Dış sistemde birincil anahtar olarak `id` kullanın. '
             'Yorumlar da kendi `id`leriyle kalıcıdır ve yalnız eklenir (değişmez, silinmez).')
    b.append('- **Silme:** Panelde silme yumuşaktır: kayıt kalır, `silindi=1`, `durum=silindi` olur, `silen` ve `silme_zamani` dolar; '
             'geri alınınca `silindi=0` olur. Artımlı pakette silinen kayıtlar her zaman yer alır ki hedef sistem de silebilsin ya da işaretlesin.')
    b.append('- **Saat:** Bütün zamanlar sunucunun yerel saatiyle (`%s`), `YYYY-AA-GG SS:DD:ss` biçimindedir (Excel bunu tarih-saat olarak tanır). '
             '`*_iso` alanları aynı zamanı saat dilimi farkıyla verir (ör. `+03:00`). Saniye hassasiyetindedir.' % bolge)
    b.append('- **Değişiklik zamanı:** `guncelleme` kayıt düzenlendiğinde, onaylandığında, silindiğinde ya da kayda yorum yazıldığında değişir. '
             '`surum` yalnız kaydın kendisi değişince artar.')
    b.append("- **Excel güvenliği:** CSV'de `=`, `+`, `-`, `@` ile başlayan metinlerin başına `'` eklenir (Excel formül olarak çalıştırmasın). "
             'Veritabanına yüklerken bu yüzden CSV yerine JSONL ya da SQL dosyasını kullanın; onlarda değerler olduğu gibidir.')
    b.append('- **Görseller:** `gorsel_dosya` / `gorsel2_dosya` paketteki dosyayı gösterir. Görselin asıl kaynağı `gorsel_baglanti` '
             '(Gyazo vb.) olabilir; sunucuda kopyası bulunmayan görseller `gorsel_eksik.csv` dosyasındadır. Bütün görselleri almak için '
             'aktarımdan önce sunucuda `gyazo-onbellekle` komutunu çalıştırın.\n')
    b.append('## Artımlı aktarım (yalnız değişenler)\n')
    if imlec.get('sonraki_sonra'):
        b.append('Bu paket için bir sonraki değer: **`%s`** (paket anından %d saniye geride; o sırada biten yazımlar kaçmasın diye). '
                 'Bir sonraki aktarımda bu değeri verin; yalnız bu andan sonra değişen kayıtlar gelir:\n' % (imlec['sonraki_sonra'], ARTIMLI_GERI_PAY_SN))
        b.append('```\nsudo runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli disa-aktar --durum hepsi --sql mysql --sonra "%s"\n```\n'
                 % imlec['sonraki_sonra'])
    else:
        b.append('**Bu paket süzgeçliydi (proje, kanıt tarihi ya da durum süzgeci); eşitleme noktası değil.** Bir sonraki "yalnız değişenler" '
                 'aktarımı için bu paketin zamanını kullanmayın: süzgecin dışında kalıp bu arada değişen kayıtlar hedefe hiç gitmezdi. '
                 'Sunucudaki `--son-aktarimdan` seçeneği ve paneldeki "Yalnız son aktarımdan beri değişenler" düğmesi de bu paketi atlar, '
                 'en son süzgeçsiz aktarımın değerini kullanır. ' + ESITLEME_KURALI + '\n')
    b.append('- Son birkaç saniyede değişen bir kayıt iki pakette birden görünebilir; satırlar `id` ile eşleştiğinden ve SQL dosyası '
             'ekle-ya-da-güncelle (upsert) yaptığından zararsızdır.')
    b.append('- Artımlı pakette **durum süzgeci uygulanmaz**: "yalnız onaylı" seçilse bile değişen her kayıt gelir (onayı kaldırılan, '
             'sonradan onaylanan, silinen). Hedefte `onayli`, `durum` ve `silindi` alanlarına bakın: örneğin yalnız onaylıları tutuyorsanız '
             '`onayli=0` ya da `silindi=1` gelen kaydı kendi tablonuzdan çıkarın.')
    b.append('- Pakete giren her kaydın **bütün** yorumları gelir (yalnız yenileri değil); böylece sonradan onaylanan kaydın onaydan önce '
             'yazılmış yorumları da eksik kalmaz. Yorumlar `id` ile eşleşir.')
    b.append('- Proje ve kanıt tarihi süzgeçleri artımlıda da uygulanır: başka projeye taşınan kayıt bu süzgeçle bir daha gelmez. '
             'Eşitleme için proje / tarih süzgeci koymayın.')
    b.append('- Sürekli eşitleme için API ucu `/api/v1/degisiklikler` da vardır (API_KULLANIM.md).\n')
    b.append('## Başka bir veritabanına yükleme\n')
    if sql_ad:
        b.append('Önce ZIP dosyasını açın (`unzip %s`). Sonra:\n' % ad)
    else:
        b.append('Bu pakette SQL dökümü yok; aktarımı "SQL dili" seçerek (komutta `--sql mysql|postgresql|sqlite`) yeniden alın. Komutlar:\n')
    b.append('- **MySQL / MariaDB:** veritabanını bir kez açın: `CREATE DATABASE kanit CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;` '
             'sonra `mysql --default-character-set=utf8mb4 -u KULLANICI -p kanit < veritabani-mysql.sql`')
    b.append('- **PostgreSQL:** `createdb kanit` (bir kez), sonra `psql -d kanit -v ON_ERROR_STOP=1 -f veritabani-postgresql.sql`')
    b.append('- **SQLite:** `sqlite3 kanit.db < veritabani-sqlite.sql`')
    b.append('- **Excel:** `kayitlar.csv` dosyasını çift tıklayarak açın (Türkçe karakterler ve `;` ayraç doğru tanınır).')
    b.append('- **Program (Python vb.):** `kayitlar.jsonl` her satırda bir kayıt; `json.loads(satir)` ile okuyun.\n')
    b.append('Tablolar: `kp_kayitlar`, `kp_yorumlar`, `kp_projeler`, `kp_kategoriler`, `kp_kisiler`, `kp_aktarim` (her paket için bir satır). '
             "`kp_` öneki sizin tablolarınızla çakışmasın diye vardır. Kendi panelinize taşırken `kp_kayitlar.id` alanını dış anahtar olarak saklayın. "
             "SQL dosyasında tablo ve sütun adları tırnaklıdır (MySQL'de ters tırnak): `kp_kategoriler.mod` MySQL'de ayrılmış kelime olduğundan "
             "kendi sorgularınızda onu `` `mod` `` diye yazın. Metin sütunlarında uzunluk sınırı yoktur; yalnız metin birincil anahtarlar VARCHAR(191)'dir.\n")
    b.append('## Bu pakette OLMAYANLAR\n')
    b.append('Panel kullanıcı hesapları ve parolaları, iki adımlı doğrulama bilgileri, API anahtarları, IP adresleri, oturum bilgileri, '
             'botun ham Telegram iletileri ve Telegram sohbet/mesaj numaraları, panel ayarları, işlem geçmişi ve bildirimler hiçbir dosyaya '
             'yazılmaz. Telegram kişileri için not/engelleme sebebi gibi açıklamalar da yoktur.\n')
    b.append('## Alan sözlüğü\n')
    for baslik, sutunlar in (('kayitlar.csv / kayitlar.jsonl / kp_kayitlar (kategori_basligi yalnız CSV/JSONL)', KAYIT_DOSYA_SUTUNLARI), ('yorumlar.csv / yorumlar.jsonl / kp_yorumlar', YORUM_SUTUNLARI),
                             ('projeler.csv / kp_projeler', PROJE_SUTUNLARI), ('kategoriler.csv / kp_kategoriler', KATEGORI_SUTUNLARI),
                             ('kisiler.csv / kp_kisiler', KISI_SUTUNLARI), ('kp_aktarim (yalnız SQL)', AKTARIM_SUTUNLARI)):
        b.append('### %s\n' % baslik)
        b.append(tablo(sutunlar) + '\n')
    if f['gorseller']:
        b.append('### gorsel_eksik.csv\n')
        b.append('| Alan | Anlamı |\n|---|---|\n| kayit_id | Kayıt numarası |\n| gorsel | 1 = ana görsel, 2 = ikinci görsel |\n'
                 '| baglanti | Kayıttaki bağlantı |\n| neden | Neden pakete konamadığı |\n')
    b.append('## Dosya özetleri (SHA-256)\n')
    for d in sorted(dosyalar):
        b.append('- `%s`: %s (%d bayt)' % (d, dosyalar[d]['sha256'], dosyalar[d]['bayt']))
    return '\n'.join(b) + '\n'


# ------------------------------------------------------------------ ana işlev

def _disk_denetle(dizin, tahmini):
    bos = shutil.disk_usage(dizin).free
    gerek = int(tahmini * 1.5) + 200 * 1024 * 1024
    if bos < gerek:
        raise AktarimHatasi('Diskte yer yetersiz: %d MB boş, bu aktarım için en az %d MB gerekli. Görselleri çıkarın, süzgeci daraltın '
                            'ya da eski aktarımları silin. Sunucuda: df -h %s' % (bos // 1048576, gerek // 1048576, dizin))


def _yeni_ad(dizin, an):
    taban = 'kanit-aktarim-' + an.strftime('%Y%m%d-%H%M%S')
    ad = taban + '.zip'; i = 2
    while (dizin / ad).exists():
        ad = '%s-%d.zip' % (taban, i); i += 1
    return ad


def aktar(ayar, f, *, cozucu=None, ilerleme=None, simdi=None, surum=None):
    """Paketi oluşturur. Dönüş: {dosya, yol, boyut, sha256, kayit, yorum, gorsel, eksik_gorsel, imlec, ...}. Hata: AktarimHatasi."""
    dizin = _dizin_hazirla(ayar)
    gecicileri_temizle(ayar)
    an_dt = simdi or datetime.now()
    an = an_dt.strftime('%Y-%m-%d %H:%M:%S')
    bolge = saat_dilimi()
    adim = ilerleme or (lambda metin: None)
    adim('Veritabanının anlık kopyası alınıyor')
    with anlik_kopya(ayar['DB'], dizin) as snap:
        where, par = _kosul(f)
        n_kayit = snap.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {where}', par).fetchone()[0]
        plan, eksikler, gorsel_bayt = ({}, [], 0)
        if f['gorseller']:
            adim('Görseller sunucuda aranıyor (%d kayıt)' % n_kayit)
            plan, eksikler, gorsel_bayt = _gorsel_plani(snap, where, par, cozucu)
        _disk_denetle(dizin, n_kayit * 4000 + gorsel_bayt)
        snap.execute('CREATE TEMP TABLE secili(id INTEGER PRIMARY KEY)')
        snap.execute(f'INSERT INTO temp.secili(id) SELECT id FROM kayitlar WHERE {where}', par)
        katalog = _Katalog(snap)
        yorum_sayilari = {r[0]: r[1] for r in snap.execute(
            'SELECT y.kayit_id,COUNT(*) FROM yorumlar y JOIN temp.secili s ON s.id=y.kayit_id GROUP BY y.kayit_id')}
        kayit_sql = 'SELECT %s FROM kayitlar k JOIN temp.secili s ON s.id=k.id ORDER BY k.id' % ','.join('k.' + c for c in KAYNAK_KAYIT_SUTUNLARI)
        ysql = 'SELECT %s FROM yorumlar y JOIN temp.secili s ON s.id=y.kayit_id' % ','.join('y.' + c for c in KAYNAK_YORUM_SUTUNLARI)
        ypar = []  # seçilen kayıtların BÜTÜN yorumları; yorumlar id'leriyle upsert edildiğinden tekrar gelmesi zararsızdır
        ysql += ' ORDER BY y.id'
        kisi_idleri = [r[0] for r in snap.execute('SELECT DISTINCT k.ekleyen_id FROM kayitlar k JOIN temp.secili s ON s.id=k.id '
                                                  'WHERE k.ekleyen_id IS NOT NULL')]
        kisi_sutun = {r['name'] for r in snap.execute('PRAGMA table_info(tg_kullanicilar)')}

        def kayitlar():
            for r in snap.execute(kayit_sql):
                yield _kayit_satiri(r, katalog, yorum_sayilari, plan, bolge, an)

        def yorumlar():
            for r in snap.execute(ysql, ypar):
                yield _yorum_satiri(r)

        def kisiler():
            ana = 'ana_proje' if 'ana_proje' in kisi_sutun else 'NULL ana_proje'
            idler = sorted({str(i) for i in kisi_idleri})
            for i in range(0, len(idler), 500):
                parca = idler[i:i + 500]
                for r in snap.execute('SELECT id,first_name,username,%s,onayli,engelli FROM tg_kullanicilar WHERE id IN (%s) ORDER BY id'
                                      % (ana, ','.join('?' * len(parca))), parca):
                    yield {'id': str(r['id']), 'ad': _temiz(r['first_name']) or None, 'kullanici_adi': _temiz(r['username']) or None,
                           'ana_proje': r['ana_proje'], 'onayli': 1 if r['onayli'] else 0, 'engelli': 1 if r['engelli'] else 0}

        ad = _yeni_ad(dizin, an_dt)
        gecici = dizin / ('.kanit-aktarim-%d-%d.zip.part' % (os.getpid(), time.monotonic_ns()))
        fd = os.open(gecici, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        sayilar = dict(kayit=0, yorum=0, proje=0, kategori=0, kisi=0, gorsel=0, eksik_gorsel=len(eksikler))
        sonraki_sonra = (an_dt.replace(microsecond=0) - timedelta(seconds=ARTIMLI_GERI_PAY_SN)).strftime('%Y-%m-%d %H:%M:%S')
        # Yalnız süzgeçsiz iş eşitleme noktasıdır; süzgeçli pakette bir sonraki değer hiç verilmez (yanlışlıkla kullanılmasın).
        esitleme = esitleme_noktasi_mi(f)
        imlec = {'sonraki_sonra': sonraki_sonra if esitleme else None, 'esitleme_noktasi': esitleme,
                 'en_buyuk_guncelleme': None, 'en_buyuk_yorum_id': None}
        if not esitleme:
            imlec['not'] = 'Süzgeçli paket: eşitleme noktası değil; bir sonraki artımlı aktarım için kullanılmaz.'

        try:
            with os.fdopen(fd, 'wb') as ham, zipfile.ZipFile(ham, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
                z = _ZipYazici(zf)
                adim('Kayıtlar yazılıyor (%d)' % n_kayit)
                sayilar['kayit'] = z.jsonl('kayitlar.jsonl', kayitlar())
                z.csv('kayitlar.csv', KAYIT_DOSYA_SUTUNLARI, kayitlar())
                adim('Yorumlar yazılıyor')
                sayilar['yorum'] = z.jsonl('yorumlar.jsonl', yorumlar())
                z.csv('yorumlar.csv', YORUM_SUTUNLARI, yorumlar())
                sayilar['proje'] = z.csv('projeler.csv', PROJE_SUTUNLARI, _proje_satirlari(katalog))
                sayilar['kategori'] = z.csv('kategoriler.csv', KATEGORI_SUTUNLARI, _kategori_satirlari(katalog))
                sayilar['kisi'] = z.csv('kisiler.csv', KISI_SUTUNLARI, kisiler())
                r = snap.execute('SELECT MAX(k.guncelleme) FROM kayitlar k JOIN temp.secili s ON s.id=k.id').fetchone()
                imlec['en_buyuk_guncelleme'] = r[0]
                r = snap.execute('SELECT MAX(y.id) FROM yorumlar y JOIN temp.secili s ON s.id=y.kayit_id').fetchone()
                imlec['en_buyuk_yorum_id'] = r[0]
                if f['sql']:
                    adim('SQL dökümü yazılıyor (%s)' % SQL_DIL_ADLARI[f['sql']])
                    with z.metin('veritabani-%s.sql' % f['sql']) as akis:
                        akis.write(_sql_baslik(f['sql'], ad, an))
                        for tablo, sutunlar, anahtar in SQL_TABLOLARI:
                            akis.write(_sql_tablo(f['sql'], tablo, sutunlar, anahtar) + '\n')
                        akis.write('\n')
                        _sql_veri(akis, f['sql'], 'kp_projeler', PROJE_SUTUNLARI, 'kod', _proje_satirlari(katalog))
                        _sql_veri(akis, f['sql'], 'kp_kategoriler', KATEGORI_SUTUNLARI, 'kod', _kategori_satirlari(katalog))
                        _sql_veri(akis, f['sql'], 'kp_kisiler', KISI_SUTUNLARI, 'id', kisiler())
                        _sql_veri(akis, f['sql'], 'kp_kayitlar', KAYIT_SUTUNLARI, 'id', kayitlar())
                        _sql_veri(akis, f['sql'], 'kp_yorumlar', YORUM_SUTUNLARI, 'id', yorumlar())
                        _sql_veri(akis, f['sql'], 'kp_aktarim', AKTARIM_SUTUNLARI, 'aktarim', [{
                            'aktarim': ad, 'olusturma': an, 'sonraki_sonra': imlec['sonraki_sonra'], 'kayit_sayisi': sayilar['kayit'], 'yorum_sayisi': sayilar['yorum'],
                            'suzgec_json': json.dumps(f, ensure_ascii=False, sort_keys=True)}])
                if f['gorseller']:
                    with z.metin('gorsel_eksik.csv', bom=True) as akis:
                        w = csv.writer(akis, delimiter=';', lineterminator='\r\n')
                        w.writerow(['kayit_id', 'gorsel', 'baglanti', 'neden'])
                        for e in eksikler:
                            w.writerow([csv_hucre(x) for x in e])
                    toplam = sum(1 for v in plan.values() for x in v if x)
                    for kid in sorted(plan):
                        for oge in plan[kid]:
                            if not oge:
                                continue
                            try:
                                zf.write(oge[0], oge[1], compress_type=zipfile.ZIP_STORED)
                                sayilar['gorsel'] += 1
                            except OSError:
                                sayilar['eksik_gorsel'] += 1
                            if sayilar['gorsel'] % 200 == 0:
                                adim('Görseller pakete ekleniyor (%d/%d)' % (sayilar['gorsel'], toplam))
                manifest = {'bicim': BICIM, 'paket': ad, 'olusturma': an, 'saat_dilimi': bolge, 'panel_surumu': surum, 'suzgec': f,
                            'sayilar': sayilar, 'imlec': imlec, 'dosyalar': dict(z.dosyalar)}
                with z.metin('manifest.json') as akis:
                    akis.write(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + '\n')
                with z.metin('README_VERI.md') as akis:
                    akis.write(_readme(ad, an, f, sayilar, imlec, {k: v for k, v in z.dosyalar.items()}, bolge, surum))
            os.chmod(gecici, 0o600)
            hedef = dizin / ad
            os.replace(gecici, hedef)
        finally:
            try:
                gecici.unlink()
            except FileNotFoundError:
                pass
    ozet = hashlib.sha256()
    with open(hedef, 'rb') as fh:
        for parca in iter(lambda: fh.read(1024 * 1024), b''):
            ozet.update(parca)
    saklama_uygula(ayar, korunan=ad)
    return dict(dosya=ad, yol=str(hedef), boyut=hedef.stat().st_size, sha256=ozet.hexdigest(), kayit=sayilar['kayit'],
                yorum=sayilar['yorum'], gorsel=sayilar['gorsel'], eksik_gorsel=sayilar['eksik_gorsel'], kisi=sayilar['kisi'],
                imlec=imlec, olusturma=an)


# ------------------------------------------------------------------ saklama

def sakla_ayari():
    def sayi(ad, vars_):
        try:
            v = int(str(os.getenv(ad, '') or '').strip() or vars_)
        except ValueError:
            return vars_
        return v if v >= 1 else vars_
    return sayi('DISA_SAKLA', 5), sayi('DISA_SAKLA_GUN', 7)


def _ad_zamani(ad):
    m = AD_RX.match(ad)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1) + m.group(2), '%Y%m%d%H%M%S')
    except ValueError:
        return None


def saklama_uygula(ayar, simdi=None, korunan=None):
    """En yeni DISA_SAKLA (5) paket kalır; DISA_SAKLA_GUN (7) günden eski paketler silinir — en yenisi her durumda kalır."""
    adet, gun = sakla_ayari()
    dizin = disa_dizini(ayar)
    an = simdi or datetime.now()
    try:
        adlar = sorted((a for a in os.listdir(dizin) if AD_RX.match(a)), key=lambda a: (_ad_zamani(a) or datetime.min, a), reverse=True)
    except OSError:
        return []
    silinen = []
    for i, a in enumerate(adlar):
        if a == korunan or i == 0:
            continue
        zaman = _ad_zamani(a) or datetime.min
        if i >= adet or an - zaman > timedelta(days=gun):
            try:
                os.unlink(dizin / a); silinen.append(a)
            except OSError:
                pass
    return silinen


# ------------------------------------------------------------------ iş kaydı (tek seferde bir aktarım)

def _surec():
    return '%s:%d' % (socket.gethostname()[:60], os.getpid())


def _surec_canli(surec):
    try:
        makine, pid = str(surec or '').rsplit(':', 1)
    except ValueError:
        return False
    if makine != socket.gethostname()[:60]:
        return True  # başka makinedeki süreç bilinemez; süre sınırı karar verir
    return _pid_canli(pid)


def yarida_kalanlari_isaretle(conn):
    """Ölü süreçten ya da ESKI_IS_SAAT'ten uzun süren 'calisiyor' satırları 'yarida' olur."""
    esik = (datetime.now() - timedelta(hours=ESKI_IS_SAAT)).strftime('%Y-%m-%d %H:%M:%S')
    n = 0
    for r in conn.execute("SELECT id,surec,baslangic FROM veri_aktarimlari WHERE durum='calisiyor'").fetchall():
        if not _surec_canli(r['surec']) or (r['baslangic'] or '') < esik:
            conn.execute("UPDATE veri_aktarimlari SET durum='yarida',bitis=?,hata=COALESCE(hata,'Süreç durdu; aktarım yarıda kaldı.') WHERE id=?",
                         (db.simdi(), r['id']))
            n += 1
    return n


def is_baslat(conn, f, kim, kaynak):
    """Yeni iş satırı; başka aktarım sürüyorsa AktarimHatasi. Dönüş: iş id."""
    with db.transaction(conn):
        yarida_kalanlari_isaretle(conn)
        suren = conn.execute("SELECT id,kim,baslangic FROM veri_aktarimlari WHERE durum='calisiyor' ORDER BY id DESC LIMIT 1").fetchone()
        if suren:
            raise AktarimHatasi('Başka bir aktarım sürüyor (no %d, %s, başlangıç %s). Bitmesini bekleyin; tek seferde bir aktarım yapılır.'
                                % (suren['id'], suren['kim'] or '?', suren['baslangic']))
        return conn.execute('INSERT INTO veri_aktarimlari(baslangic,durum,parametreler_json,kim,kaynak,surec,ilerleme) VALUES(?,?,?,?,?,?,?)',
                            (db.simdi(), 'calisiyor', json.dumps(f, ensure_ascii=False, sort_keys=True), str(kim)[:120], kaynak, _surec(),
                             'Başlıyor')).lastrowid


def is_calistir(ayar, is_id, f, kim, *, cozucu=None, surum=None, ip=None, ilerleme_cb=None):
    """İşi çalıştırır, satırı ve İşlem Geçmişi'ni günceller. Dönüş: aktar() sonucu; hata AktarimHatasi olarak yeniden atılır."""
    conn = db.baglan(ayar['DB'])
    son_yazim = [0.0]

    def ilerleme(metin):
        if ilerleme_cb:
            ilerleme_cb(metin)
        if time.monotonic() - son_yazim[0] < 0.5:
            return
        son_yazim[0] = time.monotonic()
        try:
            conn.execute('UPDATE veri_aktarimlari SET ilerleme=? WHERE id=?', (str(metin)[:200], is_id))
        except sqlite3.Error:
            pass
    try:
        try:
            with _KILIT:
                sonuc = aktar(ayar, f, cozucu=cozucu, ilerleme=ilerleme, surum=surum)
        except AktarimHatasi:
            raise
        except Exception as hata:
            raise AktarimHatasi('Beklenmeyen hata: %s: %s' % (type(hata).__name__, str(hata)[:300])) from hata
        with db.transaction(conn):
            conn.execute("UPDATE veri_aktarimlari SET durum='tamam',bitis=?,dosya=?,boyut=?,kayit_sayisi=?,yorum_sayisi=?,gorsel_sayisi=?,"
                         'eksik_gorsel=?,imlec=?,sha256=?,ilerleme=?,hata=NULL WHERE id=?',
                         (db.simdi(), sonuc['dosya'], sonuc['boyut'], sonuc['kayit'], sonuc['yorum'], sonuc['gorsel'], sonuc['eksik_gorsel'],
                          sonuc['imlec']['sonraki_sonra'], sonuc['sha256'], 'Tamamlandı', is_id))
            db.denetim_yaz(conn, kim, 'veri_aktarimi', ip=ip, hedef_turu='sistem', hedef_id=str(is_id),
                           yeni={'dosya': sonuc['dosya'], 'kayit': sonuc['kayit'], 'yorum': sonuc['yorum'], 'gorsel': sonuc['gorsel'],
                                 'boyut': sonuc['boyut'], 'sha256': sonuc['sha256'], 'suzgec': f},
                           aciklama='Veri aktarımı paketi: ' + suzgec_metni(f))
        return sonuc
    except AktarimHatasi as hata:
        try:
            with db.transaction(conn):
                conn.execute("UPDATE veri_aktarimlari SET durum='hata',bitis=?,hata=?,ilerleme=? WHERE id=?",
                             (db.simdi(), str(hata)[:1000], 'Hata', is_id))
                db.denetim_yaz(conn, kim, 'veri_aktarimi', ip=ip, sonuc='hata', hedef_turu='sistem', hedef_id=str(is_id),
                               yeni={'suzgec': f}, aciklama=str(hata)[:900])
        except sqlite3.Error:
            pass
        raise
    finally:
        conn.close()


def arka_planda_baslat(ayar, f, kim, *, cozucu=None, surum=None, ip=None):
    """Panel: iş satırını açar ve iş parçacığını başlatır (istek beklemez). Dönüş: iş id."""
    conn = db.baglan(ayar['DB'])
    try:
        if _KILIT.locked():
            raise AktarimHatasi('Başka bir aktarım sürüyor; bitmesini bekleyin.')
        is_id = is_baslat(conn, f, kim, 'panel')
    finally:
        conn.close()

    def calis():
        try:
            is_calistir(ayar, is_id, f, kim, cozucu=cozucu, surum=surum, ip=ip)
        except AktarimHatasi:
            pass
        except Exception as hata:  # iş parçacığı sessizce ölmesin
            print('Veri aktarımı: ' + type(hata).__name__, flush=True)
    t = threading.Thread(target=calis, name='kanit-web-veri-aktarimi', daemon=True)
    AKTIF_IS['thread'] = t
    t.start()
    return is_id


def isler(conn, en_cok=10):
    return [dict(r) for r in conn.execute('SELECT ' + IS_SUTUNLARI + ' FROM veri_aktarimlari ORDER BY id DESC LIMIT ?', (en_cok,))]


def is_json(ayar, r):
    d = {k: r[k] for k in ('id', 'baslangic', 'bitis', 'durum', 'dosya', 'boyut', 'kayit_sayisi', 'yorum_sayisi', 'gorsel_sayisi',
                           'eksik_gorsel', 'hata', 'kim', 'kaynak', 'imlec', 'sha256', 'ilerleme')}
    okunabildi = True
    try:
        d['suzgec'] = json.loads(r['parametreler_json'] or '{}')
        d['suzgec_metni'] = suzgec_metni(suzgec_coz(d['suzgec']))
    except (ValueError, TypeError, KeyError):
        d['suzgec'] = {}; d['suzgec_metni'] = ''; okunabildi = False  # bozuk satır: son_esitleme_noktasi da bu satırı atlar
    d['esitleme_noktasi'] = okunabildi and bool(r['imlec']) and (not d['suzgec'] or esitleme_noktasi_mi(d['suzgec']))
    d['dosya_var'] = bool(r['dosya'] and AD_RX.match(r['dosya']) and (disa_dizini(ayar) / r['dosya']).is_file())
    d['boyut_mb'] = _mb(r['boyut'] or 0) if r['boyut'] else ''
    return d


def dosya_yolu(ayar, r):
    """İş satırının paketi (yalnız disa/ altındaki geçerli ad); yoksa None."""
    ad = str(r['dosya'] or '')
    if not AD_RX.match(ad):
        return None
    yol = disa_dizini(ayar) / ad
    return yol if yol.is_file() else None


# ------------------------------------------------------------------ panel sayfası (yalnız sahip)

def kaydet(app, panel):
    """panel.py'den çağrılır: /yonetim/veri-aktarimi uçları (panel.sahip_gerekli), İşlem Geçmişi adları, açılış temizliği."""
    from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, send_file, url_for
    from . import yetki

    bp = Blueprint('veri_aktarimi', __name__)

    def _ayar():
        return panel.AYAR

    def _form_suzgeci(kaynak):
        return suzgec_coz({'projeler': kaynak.getlist('proje'), 'durum': kaynak.get('durum'), 'baslangic': kaynak.get('baslangic'),
                           'bitis': kaynak.get('bitis'), 'sonra': kaynak.get('sonra'), 'gorseller': kaynak.get('gorseller'),
                           'sql': kaynak.get('sql')})

    def _json_mu():
        return request.headers.get('X-Requested-With') == 'fetch' or 'application/json' in (request.headers.get('Accept') or '')

    def veri_aktarimi_sayfa():
        c = panel.baglanti()
        try:
            with db.transaction(c):
                yarida_kalanlari_isaretle(c)
        except sqlite3.Error:
            pass
        liste = [is_json(_ayar(), r) for r in isler(c, 20)]
        son_tamam = next((x for x in liste if x['durum'] == 'tamam'), None)
        suren = next((x for x in liste if x['durum'] == 'calisiyor'), None)
        adet, gun = sakla_ayari()
        # "Yalnız son aktarımdan beri değişenler": en yeni EŞİTLEME NOKTASI (süzgeçsiz iş), en yeni başarılı iş değil.
        nokta = son_esitleme_noktasi(c)
        return render_template('veri_aktarimi.html', isler=liste, son_tamam=son_tamam, suren=suren, tum_projeler=panel._all_project_info(),
                               DURUM_ADLARI=DURUM_ADLARI, SQL_DIL_ADLARI=SQL_DIL_ADLARI, sakla_adet=adet, sakla_gun=gun,
                               disa_klasoru=str(disa_dizini(_ayar())), son_imlec=(nokta or {}).get('imlec') or '',
                               son_imlec_no=(nokta or {}).get('id'))

    def veri_aktarimi_tahmin():
        try:
            f = _form_suzgeci(request.args)
        except ValueError as hata:
            return jsonify(ok=False, hata=str(hata), kod=400), 400
        return jsonify(ok=True, **tahmin(panel.baglanti(), f, panel.COZUCU))

    def veri_aktarimi_baslat():
        try:
            f = _form_suzgeci(request.form)
            is_id = arka_planda_baslat(_ayar(), f, g.k['kullanici_adi'], cozucu=panel.COZUCU, surum=panel.SURUM, ip=panel.ip())
        except ValueError as hata:
            if _json_mu():
                return jsonify(ok=False, hata=str(hata), kod=400), 400
            flash('Hata: ' + str(hata), 'hata'); return redirect(url_for('veri_aktarimi.sayfa'))
        except AktarimHatasi as hata:
            if _json_mu():
                return jsonify(ok=False, hata=str(hata), kod=409), 409
            flash('Hata: ' + str(hata), 'hata'); return redirect(url_for('veri_aktarimi.sayfa'))
        if _json_mu():
            return jsonify(ok=True, id=is_id, durum_url=url_for('veri_aktarimi.durum'))
        flash('Aktarım başladı (no %d). Bitince "Son aktarımlar" listesinde indirme bağlantısı çıkar.' % is_id)
        return redirect(url_for('veri_aktarimi.sayfa'))

    def veri_aktarimi_durum():
        c = panel.baglanti()
        liste = [is_json(_ayar(), r) for r in isler(c, 20)]
        for x in liste:
            x['indir_url'] = url_for('veri_aktarimi.indir', is_id=x['id']) if x['dosya_var'] else None
        return jsonify(ok=True, suren=next((x for x in liste if x['durum'] == 'calisiyor'), None), isler=liste)

    def veri_aktarimi_indir(is_id):
        c = panel.baglanti()
        r = c.execute('SELECT ' + IS_SUTUNLARI + ' FROM veri_aktarimlari WHERE id=?', (is_id,)).fetchone()
        yol = dosya_yolu(_ayar(), r) if r else None
        if not yol:
            abort(404)
        aralik = request.headers.get('Range', '')
        if not aralik or re.match(r'^bytes=0-', aralik.strip()):
            # Kesilen indirmenin devamı (Range) her parça için yeniden yazılmaz.
            db.denetim_yaz(c, g.k['kullanici_adi'], 'veri_aktarimi_indir', ip=panel.ip(), hedef_turu='sistem', hedef_id=str(is_id),
                           yeni={'dosya': r['dosya'], 'boyut': r['boyut']})
        return send_file(yol, conditional=True, as_attachment=True, download_name=r['dosya'], mimetype='application/zip')

    def veri_aktarimi_sil(is_id):
        c = panel.baglanti()
        r = c.execute('SELECT ' + IS_SUTUNLARI + ' FROM veri_aktarimlari WHERE id=?', (is_id,)).fetchone()
        if not r:
            abort(404)
        if r['durum'] == 'calisiyor':
            flash('Hata: süren aktarım silinemez.', 'hata'); return redirect(url_for('veri_aktarimi.sayfa'))
        yol = dosya_yolu(_ayar(), r)
        if yol:
            try:
                yol.unlink()
            except OSError as hata:
                flash('Hata: dosya silinemedi: ' + type(hata).__name__, 'hata'); return redirect(url_for('veri_aktarimi.sayfa'))
        with db.transaction(c):
            c.execute("UPDATE veri_aktarimlari SET durum=CASE WHEN durum='tamam' THEN 'silindi' ELSE durum END WHERE id=?", (is_id,))
            db.denetim_yaz(c, g.k['kullanici_adi'], 'veri_aktarimi_sil', ip=panel.ip(), hedef_turu='sistem', hedef_id=str(is_id),
                           eski={'dosya': r['dosya']})
        flash('Aktarım dosyası silindi: %s' % (r['dosya'] or ('no %d' % is_id)))
        return redirect(url_for('veri_aktarimi.sayfa'))

    uclar = (('/yonetim/veri-aktarimi', 'sayfa', veri_aktarimi_sayfa, ['GET']),
             ('/yonetim/veri-aktarimi/tahmin.json', 'tahmin', veri_aktarimi_tahmin, ['GET']),
             ('/yonetim/veri-aktarimi/baslat', 'baslat', veri_aktarimi_baslat, ['POST']),
             ('/yonetim/veri-aktarimi/durum.json', 'durum', veri_aktarimi_durum, ['GET']),
             ('/yonetim/veri-aktarimi/<int:is_id>/indir', 'indir', veri_aktarimi_indir, ['GET']),
             ('/yonetim/veri-aktarimi/<int:is_id>/sil', 'sil', veri_aktarimi_sil, ['POST']))
    for kural, ad, islev, yontemler in uclar:
        bp.add_url_rule(kural, ad, panel.sahip_gerekli(islev), methods=yontemler)
        yetki.SAHIP_GEREKLI_EYLEMLER.add('veri_aktarimi.' + ad)
    app.register_blueprint(bp)
    for sozluk, adlar in ((panel.ISLEM_ADLARI, {'veri_aktarimi': 'Veri aktarımı paketi oluşturdu', 'veri_aktarimi_indir': 'Veri aktarımı paketini indirdi',
                                                'veri_aktarimi_sil': 'Veri aktarımı paketini sildi'}),
                          (panel.DENETIM_ADLARI, {'veri_aktarimi': 'Veri aktarımı', 'veri_aktarimi_indir': 'Veri aktarımı indirme',
                                                  'veri_aktarimi_sil': 'Veri aktarımı silme'})):
        for k, v in adlar.items():
            sozluk.setdefault(k, v)
    # Açılış: ölü süreçlerden kalan geçici dosyalar silinir. Yarıda kalan iş satırları sayfa açılışında / yeni işte işaretlenir
    # (içe aktarma sırasında veritabanı açılmaz).
    try:
        gecicileri_temizle(panel.AYAR)
    except Exception as hata:  # açılış temizliği paneli düşürmesin
        print('Veri aktarımı açılış temizliği: ' + type(hata).__name__, flush=True)
    return bp
