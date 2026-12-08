"""İki süreç/çok oturum: WAL, kısa transaction, idempotent additive geçiş."""
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime

SEMA = '''
CREATE TABLE IF NOT EXISTS kayitlar (
 id INTEGER PRIMARY KEY, anahtar TEXT UNIQUE NOT NULL, proje TEXT NOT NULL,
 kategori TEXT, personel TEXT, uye_id TEXT, ana_uye_id TEXT, tip TEXT,
 link TEXT, link_turu TEXT, gorsel_dosya TEXT, tarih TEXT, tarih_ham TEXT,
 excel_satir INTEGER, excel_durum TEXT DEFAULT 'var', kt INTEGER DEFAULT 0,
 kt_kaynak TEXT DEFAULT 'panel', kt_kim TEXT, kt_zaman TEXT, aciklama TEXT,
 gorsel2 TEXT, gorsel2_dosya TEXT, ek_not TEXT, ekleyen_id TEXT, ekleyen_ad TEXT,
 ekleyen_guven TEXT, silindi INTEGER DEFAULT 0, silen TEXT, silme_zamani TEXT,
 bekleyen_islem TEXT, bekleyen_id TEXT, bekleyen_hata TEXT, panel_uygulama TEXT,
 ilk_gorulme TEXT, son_gorulme TEXT, guncelleme TEXT, kaynak TEXT DEFAULT 'telegram',
 giris_tipi TEXT, lead_id TEXT, telegram_bot_id TEXT, file_id TEXT,
 file_unique_id TEXT, message_id INTEGER, chat_id TEXT, kategori_code TEXT,
 kategori_mode TEXT, surum INTEGER DEFAULT 1,
 red INTEGER NOT NULL DEFAULT 0, red_kim TEXT, red_zaman TEXT, red_neden TEXT
);
CREATE TABLE IF NOT EXISTS panel_kullanicilari (
 id INTEGER PRIMARY KEY, kullanici_adi TEXT UNIQUE NOT NULL, ad TEXT,
 sifre_hash TEXT NOT NULL, yetki TEXT NOT NULL DEFAULT '', aktif INTEGER DEFAULT 1,
 hatali_giris INTEGER DEFAULT 0, kilit_bitis TEXT, sifre_degistir INTEGER DEFAULT 0,
 olusturma TEXT, son_giris TEXT, session_version INTEGER DEFAULT 1, hesap_surumu INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS denetim (
 id INTEGER PRIMARY KEY,zaman TEXT,kullanici TEXT,islem TEXT,proje TEXT,
 anahtar TEXT,eski TEXT,yeni TEXT,ip TEXT
);
CREATE TABLE IF NOT EXISTS ice_aktarim (
 id INTEGER PRIMARY KEY,zaman TEXT,sure_ms INTEGER,sayfalar TEXT,
 yeni INTEGER,degisen INTEGER,silinen INTEGER,hata TEXT
);
CREATE TABLE IF NOT EXISTS ayarlar (anahtar TEXT PRIMARY KEY,deger TEXT);
CREATE TABLE IF NOT EXISTS islem_sonuclari (
 id TEXT PRIMARY KEY,zaman TEXT,op TEXT,ozet TEXT,kullanici TEXT,
 durum TEXT DEFAULT 'ok',mesaj TEXT,sonuc_zaman TEXT
);
CREATE TABLE IF NOT EXISTS tg_kullanicilar (
 id TEXT PRIMARY KEY,username TEXT DEFAULT '',first_name TEXT DEFAULT '',
 onayli INTEGER DEFAULT 0,engelli INTEGER DEFAULT 0,engel_sebep TEXT,
 onay_tarihi TEXT,last_seen TEXT,deneme INTEGER DEFAULT 0,kayit_sayisi INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS kategoriler (
 code TEXT PRIMARY KEY,label TEXT NOT NULL,mode TEXT NOT NULL,aktif INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS tg_oturumlar (
 bot_id TEXT NOT NULL,user_id TEXT NOT NULL,veri TEXT NOT NULL,guncelleme TEXT,
 PRIMARY KEY(bot_id,user_id)
);
CREATE TABLE IF NOT EXISTS tg_gelen (
 bot_id TEXT NOT NULL,update_id INTEGER NOT NULL,veri TEXT NOT NULL,
 durum TEXT DEFAULT 'bekliyor',deneme INTEGER DEFAULT 0,hata TEXT,
 olusturma TEXT,guncelleme TEXT,PRIMARY KEY(bot_id,update_id)
);
CREATE TABLE IF NOT EXISTS tg_durum (
 bot_id TEXT PRIMARY KEY,offset INTEGER DEFAULT 0,heartbeat TEXT,username TEXT,hata TEXT
);
CREATE TABLE IF NOT EXISTS arsiv_dosyalar (
 id INTEGER PRIMARY KEY,yol TEXT UNIQUE NOT NULL,ad TEXT,proje TEXT,
 kimlik TEXT,kayit_id INTEGER,guncelleme TEXT
);
CREATE TABLE IF NOT EXISTS bildirimler (
 id INTEGER PRIMARY KEY,kullanici_adi TEXT NOT NULL,kayit_id INTEGER NOT NULL,
 proje TEXT NOT NULL,zaman TEXT NOT NULL,okundu INTEGER DEFAULT 0,
 UNIQUE(kullanici_adi,kayit_id),FOREIGN KEY(kayit_id) REFERENCES kayitlar(id)
);
CREATE TABLE IF NOT EXISTS yorumlar (
 id INTEGER PRIMARY KEY,kayit_id INTEGER NOT NULL,kullanici TEXT NOT NULL,
 metin TEXT NOT NULL,zaman TEXT NOT NULL,yanit_id INTEGER,alici TEXT,tur TEXT DEFAULT 'yorum',
 FOREIGN KEY(kayit_id) REFERENCES kayitlar(id)
);
CREATE TABLE IF NOT EXISTS tg_girisler (
 bot_id TEXT NOT NULL,user_id TEXT NOT NULL,zaman TEXT,PRIMARY KEY(bot_id,user_id)
);
CREATE TABLE IF NOT EXISTS tg_tema (user_id TEXT PRIMARY KEY,renkli INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS mesaj_bildirimleri (
 id INTEGER PRIMARY KEY,kullanici_adi TEXT NOT NULL,kayit_id INTEGER NOT NULL,
 proje TEXT NOT NULL,olay TEXT NOT NULL,tur TEXT NOT NULL,kim TEXT NOT NULL,
 metin TEXT,zaman TEXT NOT NULL,okundu INTEGER DEFAULT 0,
 UNIQUE(kullanici_adi,olay),FOREIGN KEY(kayit_id) REFERENCES kayitlar(id)
);
CREATE TABLE IF NOT EXISTS api_anahtarlari (
 id INTEGER PRIMARY KEY,ad TEXT NOT NULL,onek TEXT NOT NULL,ozet TEXT UNIQUE NOT NULL,
 projeler TEXT NOT NULL DEFAULT '*',yalniz_onayli INTEGER NOT NULL DEFAULT 1,sql_izni INTEGER NOT NULL DEFAULT 0,
 gorsel_izni INTEGER NOT NULL DEFAULT 0,son_kullanma TEXT,olusturan TEXT,olusturma TEXT,
 iptal INTEGER NOT NULL DEFAULT 0,iptal_eden TEXT,iptal_zamani TEXT,
 son_kullanim TEXT,son_ip TEXT,istek_sayisi INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS api_gunlugu (
 id INTEGER PRIMARY KEY,anahtar_id INTEGER,zaman TEXT NOT NULL,uc TEXT,ip TEXT,
 durum INTEGER,sure_ms INTEGER,satir INTEGER
);
CREATE TABLE IF NOT EXISTS hatirlatma_isaret (
 kayit_id INTEGER NOT NULL,kullanici_adi TEXT NOT NULL,tur TEXT NOT NULL,zaman TEXT,
 PRIMARY KEY(kayit_id,kullanici_adi,tur)
);
CREATE TABLE IF NOT EXISTS iki_adim_kurtarma (
 id INTEGER PRIMARY KEY,kullanici_adi TEXT NOT NULL,kod_hash TEXT NOT NULL,olusturma TEXT,kullanildi TEXT
);
CREATE TABLE IF NOT EXISTS iki_adim_cihazlar (
 id INTEGER PRIMARY KEY,kullanici_adi TEXT NOT NULL,ozet TEXT UNIQUE NOT NULL,olusturma TEXT NOT NULL,bitis TEXT NOT NULL,
 son_kullanim TEXT,son_ip TEXT,tarayici TEXT
);
CREATE INDEX IF NOT EXISTS ix_iki_adim_kurtarma ON iki_adim_kurtarma(kullanici_adi);
CREATE INDEX IF NOT EXISTS ix_iki_adim_cihaz ON iki_adim_cihazlar(kullanici_adi);
CREATE INDEX IF NOT EXISTS ix_kayit_proje ON kayitlar(proje,silindi,kt);
CREATE INDEX IF NOT EXISTS ix_kayit_tarih ON kayitlar(tarih);
CREATE INDEX IF NOT EXISTS ix_kayit_personel ON kayitlar(personel);
CREATE INDEX IF NOT EXISTS ix_kayit_ekleyen ON kayitlar(ekleyen_id,proje,id);
CREATE INDEX IF NOT EXISTS ix_kayit_uye ON kayitlar(proje,uye_id,silindi);
CREATE INDEX IF NOT EXISTS ix_kayit_ana_uye ON kayitlar(proje,ana_uye_id,silindi);
CREATE INDEX IF NOT EXISTS ix_kayit_lead ON kayitlar(proje,lead_id,silindi);
CREATE INDEX IF NOT EXISTS ix_denetim_zaman ON denetim(zaman);
CREATE INDEX IF NOT EXISTS ix_denetim_proje ON denetim(proje,id);
CREATE INDEX IF NOT EXISTS ix_denetim_anahtar ON denetim(anahtar,id);
CREATE INDEX IF NOT EXISTS ix_bildirim_kullanici ON bildirimler(kullanici_adi,okundu,id);
CREATE INDEX IF NOT EXISTS ix_mesaj_alici ON mesaj_bildirimleri(kullanici_adi,okundu,id);
CREATE INDEX IF NOT EXISTS ix_api_gunlugu_anahtar ON api_gunlugu(anahtar_id,id);
CREATE INDEX IF NOT EXISTS ix_api_gunlugu_zaman ON api_gunlugu(zaman);
'''
DEFAULT_CATEGORIES = [
 ('ark','ARK','ark_ana'),('dds','DDS','sessiz_tip'),('ddt','DDT','sessiz_tip'),
 ('hgst','HGST','tek_uye'),('prcst','PRCST','tek_uye'),('lpst','LPST','ana_only'),
 ('cvpsz','CVPS','tek_uye'),('btagsz','btagsz','tek_uye'),('30gn','30gün','tek_uye'),
 ('sark','S.ARK','ark_ana'),
]
_MIGRATION_LOCK = threading.RLock()
# 2.6.3: "onay bekleyen" kaydın TEK tanımı. Reddedilen kayıt (red=1) bekleyen sayılmaz: Kayıtlar sekmesi, menü, zil, Bekleyen onaylar,
# hatırlatmalar, ana sayfa kartı, API ve raporlar bu koşulu kullanır. Alias'lı sorgular için bekleyen_sql('k').
BEKLEYEN_SQL = 'kt=0 AND silindi=0 AND red=0'
RED_ALANLARI = (('red', 'INTEGER NOT NULL DEFAULT 0'), ('red_kim', 'TEXT'), ('red_zaman', 'TEXT'), ('red_neden', 'TEXT'))


def bekleyen_sql(alias=''):
    """BEKLEYEN_SQL'in tablo takma adlı biçimi: bekleyen_sql('k') → 'k.kt=0 AND k.silindi=0 AND k.red=0'."""
    a = (alias + '.') if alias else ''
    return '%skt=0 AND %ssilindi=0 AND %sred=0' % (a, a, a)


def simdi():
    return datetime.now().strftime('%Y-%m-%d %H:%M:%S')


_KONTROL_KARAKTERLERI = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')


def metin_temizle(metin, en_cok=None):
    """Serbest metin alanları (yorum, mesaj bildirimi, silme sebebi, görünen ad) için tek yardımcı:
    NUL ve kontrol karakterleri silinir (satır sonu ve sekme kalır), satır sonları \n'e indirgenir, isteğe bağlı uzunluk kesilir."""
    if metin is None:
        return ''
    text = str(metin).replace('\r\n', '\n').replace('\r', '\n')
    text = _KONTROL_KARAKTERLERI.sub('', text)
    return text[:en_cok] if en_cok else text


@contextmanager
def transaction(conn):
    if conn.in_transaction:
        yield conn
        return
    conn.execute('BEGIN IMMEDIATE')
    try:
        yield conn
    except BaseException:
        conn.rollback()
        raise
    else:
        conn.commit()


def ayar_al(conn, anahtar, varsayilan=None):
    row = conn.execute('SELECT deger FROM ayarlar WHERE anahtar=?', (anahtar,)).fetchone()
    return row['deger'] if row else varsayilan


def ayar_yaz(conn, anahtar, deger):
    conn.execute('INSERT INTO ayarlar(anahtar,deger) VALUES(?,?) ON CONFLICT(anahtar) DO UPDATE SET deger=excluded.deger',
                 (anahtar, str(deger)))


def _ready(conn):
    try:
        # 2.3.1: hesap_surumu sütunu; bayrak yükseltilmeden _add_columns canlı (core_schema_21=1 yazılı) DB'de hiç çalışmazdı.
        # 2.3.2: api_anahtarlari / api_gunlugu tabloları (core_schema_24). İki bayrak birlikte aranır: biri eksikse geçiş yeniden koşar.
        # 2.3.3: hatirlatma_isaret tablosu (2 saat hatırlatmasının kime hangi kayıt için gittiği; core_schema_25).
        # 2.4.0 (B1): api_anahtarlari.izinli_ipler sütunu (anahtar başına IP listesi; core_schema_240_erisim).
        # 2.4.1: iki adımlı doğrulama sütunları ve iki_adim_kurtarma / iki_adim_cihazlar tabloları (core_schema_241_iki_adim).
        # 2.4.2: hesap başına iki adımlı doğrulama zorunluluğu, panel_kullanicilari.iki_adim_zorunlu (core_schema_242_iki_adim_hesap).
        # 2.5.0 (B): düzeltme talepleri tablosu, app/talep.py (core_schema_250_talep).
        # 2.5.0 (C): Telegram kişi kısıtları, tg_kisi_ayar / tg_kisi_proje (core_schema_250_kisi; app/kisi_kisit.py).
        # 2.5.0 (E): veri aktarımı — veri_aktarimlari tablosu, boş guncelleme doldurma, ix_kayit_guncelleme (core_schema_250_aktarim).
        return (ayar_al(conn, 'core_schema_23') == '1' and ayar_al(conn, 'core_schema_24') == '1'
                and ayar_al(conn, 'core_schema_25') == '1' and ayar_al(conn, 'core_schema_240_erisim') == '1'
                and ayar_al(conn, 'core_schema_241_iki_adim') == '1'
                and ayar_al(conn, 'core_schema_242_iki_adim_hesap') == '1'
                and ayar_al(conn, 'core_schema_250_talep') == '1'
                and ayar_al(conn, 'core_schema_250_kisi') == '1'
                and ayar_al(conn, 'core_schema_250_aktarim') == '1'
                and ayar_al(conn, 'core_schema_250_bekleyen') == '1'  # 2.5.0 (D): bekleyen_tercih + eski hatırlatmalar okundu
                and ayar_al(conn, 'core_schema_251_kilit') == '1'  # 2.5.1 (G): kayit_kilitleri (inceleme kilidi; app/kilit.py)
                and ayar_al(conn, 'core_schema_251_iki_adim_herkes') == '1'  # 2.5.1 (I): mevcut hesaplar 2FA zorunlu
                and ayar_al(conn, 'core_schema_256_kategori') == '1'  # 2.5.6 (M): panel_kullanici_kategori (kategori kapsamı)
                and ayar_al(conn, 'core_schema_260_sifre') == '1'  # 2.6.0 (R): belirlenen şifrenin şifreli kopyası
                and ayar_al(conn, 'core_schema_260_gyazo') == '1'  # 2.6.0-Q: kayitlar/donusum_isleri Gyazo sütunları
                and ayar_al(conn, 'core_schema_263_red') == '1')  # 2.6.3: kayitlar.red, red_kim, red_zaman, red_neden
    except sqlite3.OperationalError:
        return False


def _add_columns(conn, table, definitions):
    columns = {r['name'] for r in conn.execute('PRAGMA table_info(' + table + ')')}
    for name, kind in definitions:
        if name not in columns:
            conn.execute('ALTER TABLE ' + table + ' ADD COLUMN ' + name + ' ' + kind)


def _sema_260_sifre(conn):
    """2.6.0 (R): panel_kullanicilari'na yalnız ekleme: belirlenen_sifre_sakli (sifre_kasasi ile şifreli kopya),
    belirlenen_sifre_zaman, belirlenen_sifre_kim. Mevcut satırlar NULL kalır; giriş ve davranış değişmez. Tekrarlanabilir."""
    _add_columns(conn, 'panel_kullanicilari', [('belirlenen_sifre_sakli', 'TEXT'), ('belirlenen_sifre_zaman', 'TEXT'),
                                               ('belirlenen_sifre_kim', 'TEXT')])
    ayar_yaz(conn, 'core_schema_260_sifre', '1')


def _sema_263_red(conn):
    """2.6.3: kayitlar'a yalnız ekleme: red (0/1), red_kim, red_zaman, red_neden. Mevcut satırlar 0/NULL kalır; davranış
    değişmez. Tekrarlanabilir."""
    _add_columns(conn, 'kayitlar', RED_ALANLARI)
    ayar_yaz(conn, 'core_schema_263_red', '1')


def baglan(yol):
    path = os.path.abspath(yol)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=30, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.create_collation('UNICODE_NOCASE', lambda a, b: (a.casefold() > b.casefold()) - (a.casefold() < b.casefold()))
    conn.execute('PRAGMA journal_mode=WAL')
    conn.execute('PRAGMA synchronous=FULL')
    conn.execute('PRAGMA foreign_keys=ON')
    conn.execute('PRAGMA busy_timeout=30000')
    if _ready(conn):
        return conn
    try:
        with _MIGRATION_LOCK, transaction(conn):
            if _ready(conn):
                return conn
            existing = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='kategoriler'").fetchone()
            for statement in SEMA.split(';'):
                if statement.strip():
                    conn.execute(statement)
            if not existing:
                conn.executemany('INSERT OR IGNORE INTO kategoriler(code,label,mode) VALUES(?,?,?)', DEFAULT_CATEGORIES)
            _add_columns(conn, 'yorumlar', [('yanit_id','INTEGER'),('alici','TEXT'),('tur',"TEXT DEFAULT 'yorum'")])
            _add_columns(conn, 'tg_kullanicilar', [('ana_proje','TEXT')])
            _add_columns(conn, 'panel_kullanicilari', [('hesap_surumu','INTEGER DEFAULT 1')])  # iyimser kilit sayacı; çıkış bunu artırmaz
            _add_columns(conn, 'denetim', [('sonuc',"TEXT DEFAULT 'ok'"),('hedef_turu','TEXT'),('hedef_id','TEXT'),('aciklama','TEXT')])
            _add_columns(conn, 'api_anahtarlari', [('izinli_ipler','TEXT')])  # 2.4.0: boş = anahtar için ek IP sınırı yok
            # 2.4.1: iki adımlı doğrulama; mevcut hesaplarda kapalı (0) başlar, kullanıcı kurana kadar giriş değişmez.
            _add_columns(conn, 'panel_kullanicilari', [('iki_adim_acik','INTEGER DEFAULT 0'),('iki_adim_sir','TEXT'),
                                                        ('iki_adim_son_sayac','INTEGER DEFAULT 0'),('iki_adim_tarih','TEXT')])
            # 2.4.2: hesap başına zorunluluk. NULL = politikaya göre (mevcut hesaplar böyle kalır), 1 = zorunlu, 0 = zorunlu değil.
            _add_columns(conn, 'panel_kullanicilari', [('iki_adim_zorunlu','INTEGER')])
            from . import katalog, donusum_isleri, yetki, kisi_kisit
            katalog.ensure_schema(conn)
            kisi_kisit.ensure_schema(conn)  # 2.5.0 (C): satır yoksa bugünkü davranış
            donusum_isleri.ensure_schema(conn)
            from . import talep
            talep.ensure_schema(conn)  # 2.5.0 (B): düzeltme talepleri
            yetki.eski_wildcardlari_sabitle(conn, [p['code'] for p in katalog.list_projects(conn)])
            ayar_yaz(conn, 'core_schema_21', '1'); ayar_yaz(conn, 'core_schema_23', '1'); ayar_yaz(conn, 'core_schema_24', '1')
            ayar_yaz(conn, 'core_schema_25', '1')
            ayar_yaz(conn, 'core_schema_240_erisim', '1')
            ayar_yaz(conn, 'core_schema_241_iki_adim', '1')
            ayar_yaz(conn, 'core_schema_242_iki_adim_hesap', '1')
            ayar_yaz(conn, 'core_schema_250_talep', '1')
            ayar_yaz(conn, 'core_schema_250_kisi', '1')
            from . import veri_aktarimi  # 2.5.0 (E): kendi bayrağını (core_schema_250_aktarim) yazar
            veri_aktarimi.ensure_schema(conn)
            from . import bekleyen
            bekleyen.ensure_schema(conn)  # 2.5.0 (D): bayrağı (core_schema_250_bekleyen) kendisi yazar
            from . import kilit
            kilit.ensure_schema(conn)  # 2.5.1 (G): inceleme kilidi; bayrağı (core_schema_251_kilit) kendisi yazar
            # 2.5.6 (M): proje kullanıcısının proje başına kategori kapsamı. (hesap, proje) için satır yoksa o projede bütün
            # kategoriler görünür (eski davranış; mevcut hesaplar değişmez). 'kategori': katalog kodu ya da '__manuel__' / '__bos__'.
            conn.execute('CREATE TABLE IF NOT EXISTS panel_kullanici_kategori (kullanici_adi TEXT NOT NULL,proje TEXT NOT NULL,'
                         'kategori TEXT NOT NULL,PRIMARY KEY(kullanici_adi,proje,kategori))')
            ayar_yaz(conn, 'core_schema_256_kategori', '1')
            # 2.5.1 (I): "politikaya göre" (NULL) hesaplar bir kez "zorunlu" olur; bayrağı (core_schema_251_iki_adim_herkes) kendisi yazar.
            from . import iki_adim
            if ayar_al(conn, 'core_schema_251_iki_adim_herkes') != '1':
                iki_adim.herkese_zorunlu_gecisi(conn)
            _sema_260_sifre(conn)  # 2.6.0 (R): belirlenen şifre sütunları
            # 2.6.0-Q: Gyazo durumu ve kalıcı sunucu kopyası sütunları (yalnız ekleme); bayrağı (core_schema_260_gyazo) kendisi yazar.
            from . import gyazo_oncelik
            gyazo_oncelik.sema_260(conn)
            _sema_263_red(conn)  # 2.6.3: kaydı reddetme (Reddet / Reddi geri al)
        return conn
    except BaseException:
        conn.close()
        raise


def denetim_yaz(conn, kullanici, islem, proje=None, anahtar=None, eski=None, yeni=None, ip=None,
                *, sonuc=None, hedef_turu=None, hedef_id=None, aciklama=None):
    from .guvenli_log import serialize, text
    action = text(islem)[:80]
    if sonuc is None:
        sonuc = 'hata' if 'hata' in action or 'basarisiz' in action else ('uyari' if 'yerel_korundu' in action else 'ok')
    if hedef_turu is None:
        hedef_turu = 'kayit' if proje and anahtar else ('kategori' if 'kategori' in action else 'hesap' if 'kullanici' in action or 'yetki' in action else 'sistem')
    conn.execute('INSERT INTO denetim(zaman,kullanici,islem,proje,anahtar,eski,yeni,ip,sonuc,hedef_turu,hedef_id,aciklama) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                 (simdi(), text(kullanici)[:120], action, proje, anahtar, serialize(eski), serialize(yeni), ip,
                  sonuc, hedef_turu, str(hedef_id) if hedef_id is not None else anahtar, text(aciklama)[:1000] if aciklama else None))


def degisti(conn):
    ayar_yaz(conn, 'son_degisiklik', datetime.now().isoformat(timespec='microseconds'))


def bildirim_uret(conn, kayit_id, haric=None):
    """Yeni kanıt bildirimi: projede onay (kt) yetkisi olan etkin panel kullanıcılarına. 2.3.6: haric = kaydı panelden
    ekleyen kullanıcı (kendi eklediği kayıt için bildirim almaz)."""
    from . import yetki, kullanicilar
    row = conn.execute('SELECT proje,kategori,kategori_code FROM kayitlar WHERE id=?', (kayit_id,)).fetchone()
    if not row:
        return
    for user in conn.execute('SELECT kullanici_adi,yetki FROM panel_kullanicilari WHERE aktif=1').fetchall():
        if haric and user['kullanici_adi'] == haric:
            continue
        # 2.5.6 (M): kategori kapsamı olan hesap kapsam dışı kayıt için bildirim almaz.
        if yetki.izin(yetki.coz(user['yetki']), row['proje'], 'kt') and kullanicilar.kayit_kapsamda(conn, user['kullanici_adi'], row):
            conn.execute('INSERT OR IGNORE INTO bildirimler(kullanici_adi,kayit_id,proje,zaman) VALUES(?,?,?,?)',
                         (user['kullanici_adi'], kayit_id, row['proje'], simdi()))


def mesaj_bildir(conn, kayit_id, alici, tur, kim, metin, olay):
    from . import yetki, kullanicilar
    if not alici or alici == kim:
        return
    record = conn.execute('SELECT proje,kategori,kategori_code FROM kayitlar WHERE id=?', (kayit_id,)).fetchone()
    user = conn.execute('SELECT yetki FROM panel_kullanicilari WHERE kullanici_adi=? AND aktif=1', (alici,)).fetchone()
    if not record or not user or not yetki.izin(yetki.coz(user['yetki']), record['proje'], 'oku'):
        return
    if not kullanicilar.kayit_kapsamda(conn, alici, record):  # 2.5.6 (M): kapsam dışı kayıt için bildirim yok
        return
    conn.execute('INSERT OR IGNORE INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES(?,?,?,?,?,?,?,?)',
                 (alici, kayit_id, record['proje'], olay, tur, kim, metin_temizle(metin, 300), simdi()))
