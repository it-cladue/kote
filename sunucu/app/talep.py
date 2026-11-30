"""2.5.0 (B): düzeltme talepleri (talepler tablosu).

Proje admini (ya da kayıt projesinde onay / düzenleme / silme yetkisi olan kişi) yanlış girilmiş bir kayıt için
talep açar; süperadmin ya da sahip /talepler sayfasından "Uygula" (aynı iç yardımcılar: app/kayit_islem.py),
"Reddet" (not zorunlu) ya da — "Diğer" türü için — "Yapıldı" der. Durumlar: acik → yapildi | reddedildi | geri_cekildi.
Her geçiş "WHERE id=? AND durum='acik'" ile korunur; ikinci çözüm denemesi 409 alır. Aynı kayıtta aynı türden
yalnız bir açık talep olabilir (kısmi tekil dizin).

Bildirimler mesaj_bildirimleri'ne tur='talep' satırları olarak yazılır: açılışta 'talep:<id>:acik' (bütün süperadmin ve
sahiplere), sonuçta 'talep:<id>:sonuc' (açan kişiye; kayıt artık onun projelerinde olmasa da görünür).
Şema yalnız eklemelidir; db.baglan geçişi ensure_schema'yı çağırır (bayrak core_schema_250_talep).
"""
import json
import sqlite3
from datetime import datetime

from . import db, yetki

SEMA = '''
CREATE TABLE IF NOT EXISTS talepler (
 id INTEGER PRIMARY KEY,
 kayit_id INTEGER NOT NULL REFERENCES kayitlar(id),
 proje TEXT NOT NULL,
 tur TEXT NOT NULL,
 istenen_json TEXT,
 sebep TEXT NOT NULL DEFAULT '',
 acan TEXT NOT NULL,
 acilis TEXT NOT NULL,
 durum TEXT NOT NULL DEFAULT 'acik',
 cozen TEXT,
 cozum_zamani TEXT,
 cozum_notu TEXT,
 uygulanan_json TEXT,
 kayit_surum INTEGER,
 surum INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_talep_durum ON talepler(durum,id);
CREATE INDEX IF NOT EXISTS ix_talep_kayit ON talepler(kayit_id,durum);
CREATE INDEX IF NOT EXISTS ix_talep_acan ON talepler(acan,durum,id);
CREATE UNIQUE INDEX IF NOT EXISTS ux_talep_acik ON talepler(kayit_id,tur) WHERE durum='acik'
'''

TURLER = {
    'proje_tasi': 'Projeyi değiştir',
    'kategori': 'Kategoriyi düzelt',
    'bilgi': 'Bilgileri düzelt',
    'mukerrer': 'Mükerrer kayıt',
    'gorsel': 'Görseli değiştir / ekle',  # 2.5.4 (K1): görselsiz kayda görsel de bu türle eklenir
    'sil': 'Kaydı sil',
    'diger': 'Diğer',
}
TUR_ACIKLAMALARI = {
    'proje_tasi': 'Kayıt yanlış projeye gönderilmiş; doğru proje (ve gerekirse kategori) seçilir.',
    'kategori': 'Kayıt doğru projede ama kategorisi yanlış.',
    'bilgi': 'Personel kodu, üye ID, ana üye ID, lead ID ya da sessiz/telesekreter bilgisi yanlış.',
    'mukerrer': 'Aynı kanıt daha önce kaydedilmiş; bu kayıt silinir, asıl kayıt kalır.',
    'gorsel': 'Görsel yanlış ya da hiç yok; yeni Gyazo / Snappark / Teamzone bağlantısı verilir.',  # 2.5.4 (K1): görselsiz kayda görsel de eklenir
    'sil': 'Kayıt tamamen yanlış; silinenlere taşınır.',
    'diger': 'Listede olmayan bir düzeltme; süperadmin elle yapar ve "Yapıldı" der.',
}
DURUMLAR = {'acik': 'Açık', 'yapildi': 'Yapıldı', 'reddedildi': 'Reddedildi', 'geri_cekildi': 'Geri çekildi'}
BILGI_ADLARI = {'personel': 'Personel kodu', 'uye_id': 'Üye ID', 'ana_uye_id': 'Ana üye ID', 'lead_id': 'Lead ID', 'tip': 'Sessiz / Telesekreter'}
SEBEP_SINIRI = 500
NOT_SINIRI = 500

ISLEM_ADLARI = {'talep_ac': 'Düzeltme talebi açtı', 'talep_geri_cek': 'Düzeltme talebini geri çekti',
                'talep_yapildi': 'Düzeltme talebini uyguladı', 'talep_reddet': 'Düzeltme talebini reddetti',
                'proje_tasi': 'Kaydı başka projeye taşıdı', 'kategori_duzelt': 'Kaydın kategorisini düzeltti'}
DENETIM_ADLARI = {'talep_ac': 'Talep açma', 'talep_geri_cek': 'Talep geri çekme', 'talep_yapildi': 'Talep uygulandı',
                  'talep_reddet': 'Talep reddi', 'proje_tasi': 'Proje taşıma', 'kategori_duzelt': 'Kategori düzeltme'}


class TalepHatasi(Exception):
    def __init__(self, kod, mesaj):
        super().__init__(mesaj)
        self.kod = int(kod)
        self.mesaj = str(mesaj)


def ensure_schema(conn):
    for statement in SEMA.split(';'):
        if statement.strip():
            conn.execute(statement)


def _tablo_var(conn):
    return conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='talepler'").fetchone() is not None


def yonetici_mi(yk):
    """Talepleri çözen katman: süperadmin ya da sahip (yetki 'admin'/'sahip')."""
    return bool((yk or {}).get('admin'))


def acabilir_mi(yk, proje):
    """Talep açma: kayıt projesinde okuma + (onay | düzenleme | silme) yetkisi."""
    return yetki.izin(yk, proje, 'oku') and any(yetki.izin(yk, proje, e) for e in ('kt', 'duzenle', 'sil'))


def yonetici_adlari(conn, haric=None):
    out = []
    for u in conn.execute('SELECT kullanici_adi,yetki FROM panel_kullanicilari WHERE aktif=1 ORDER BY kullanici_adi'):
        if u['kullanici_adi'] != haric and yonetici_mi(yetki.coz(u['yetki'])):
            out.append(u['kullanici_adi'])
    return out


def _json(value):
    try:
        out = json.loads(value) if value else {}
    except (ValueError, TypeError):
        out = {}
    return out if isinstance(out, dict) else {}


def _metin(value, sinir):
    text = db.metin_temizle(value if isinstance(value, str) else '', sinir).strip()
    return text


def istenen_ozeti(tur, istenen, kayit=None):
    """Talepte istenen değişikliğin kısa Türkçe özeti ('OF → PA (HGST)', 'Üye ID: 123' …)."""
    ist = istenen or {}
    if tur == 'proje_tasi':
        eski = ist.get('eski_proje') or (kayit or {}).get('proje') or '?'
        out = str(eski) + ' → ' + str(ist.get('proje') or '?')
        if ist.get('kategori_label') or ist.get('kategori_code'):
            out += ' (' + str(ist.get('kategori_label') or ist.get('kategori_code')) + ')'
        return out
    if tur == 'kategori':
        return str(ist.get('eski_kategori') or '—') + ' → ' + str(ist.get('kategori_label') or ist.get('kategori_code') or '?')
    if tur == 'bilgi':
        return ', '.join(BILGI_ADLARI.get(k, k) + ': ' + (str(v) if v else '(boş)') for k, v in (ist.get('alanlar') or {}).items())
    if tur == 'mukerrer':
        return 'Asıl kayıt #' + str(ist.get('asil_kayit_id') or '?')
    if tur == 'gorsel':
        return ('2. görsel' if ist.get('alan') == 'gorsel2' else 'Görsel') + ': ' + str(ist.get('link') or '')
    if tur == 'sil':
        return 'Kayıt silinsin'
    return 'Serbest düzeltme'


def _ayni(a, b):
    return str(a if a is not None else '').strip() == str(b if b is not None else '').strip()


def uygulanan_ozeti(tur, istenen, uygulanan):
    """Yönetici 'Uygula' formunda istenenden farklı değer seçtiyse uygulanan değişikliğin kısa özeti; aynıysa None.
    Açana giden sonuç bildirimi ve talep listeleri bu özeti 'değiştirilerek uygulandı' diye gösterir."""
    ist, u = istenen or {}, uygulanan or {}
    if not u or u.get('elle'):
        return None
    if tur == 'proje_tasi' and u.get('proje'):
        farkli = not _ayni(u.get('proje'), ist.get('proje')) or (
            bool(ist.get('kategori_code')) and 'kategori_code' in u and not _ayni(u.get('kategori_code'), ist.get('kategori_code')))
        if farkli:
            return str(u.get('eski_proje') or ist.get('eski_proje') or '?') + ' → ' + str(u['proje']) + (
                ' (' + str(u['kategori']) + ')' if u.get('kategori') else '')
    elif tur == 'kategori' and 'kategori_code' in u:
        if not _ayni(u.get('kategori_code'), ist.get('kategori_code')):
            return str(ist.get('eski_kategori') or '—') + ' → ' + str(u.get('kategori') or u.get('kategori_code') or '?')
    elif tur == 'bilgi' and isinstance(u.get('degerler'), dict):
        istenen_alanlar = ist.get('alanlar') or {}
        if any(not _ayni(v, istenen_alanlar.get(k)) for k, v in u['degerler'].items()):
            return ', '.join(BILGI_ADLARI.get(k, k) + ': ' + (str(v).strip() if str(v or '').strip() else '(boş)')
                             for k, v in u['degerler'].items())
    elif tur == 'gorsel' and u.get('link'):
        if not _ayni(u.get('link'), ist.get('link')) or (u.get('alan') or 'link') != (ist.get('alan') or 'link'):
            return ('2. görsel' if u.get('alan') == 'gorsel2' else 'Görsel') + ': ' + str(u['link'])
    return None


def satir(row, kayit=None):
    d = dict(row)
    d['istenen'] = _json(d.get('istenen_json'))
    d['uygulanan'] = _json(d.get('uygulanan_json'))
    d['tur_adi'] = TURLER.get(d['tur'], d['tur'])
    d['durum_adi'] = DURUMLAR.get(d['durum'], d['durum'])
    d['ozet'] = istenen_ozeti(d['tur'], d['istenen'], kayit)
    d['uygulanan_ozet'] = uygulanan_ozeti(d['tur'], d['istenen'], d['uygulanan']) if d.get('durum') == 'yapildi' else None
    return d


def getir(conn, tid):
    row = conn.execute('SELECT * FROM talepler WHERE id=?', (int(tid),)).fetchone()
    return satir(row) if row else None


def kayit_talepleri(conn, kid):
    return [satir(r) for r in conn.execute('SELECT * FROM talepler WHERE kayit_id=? ORDER BY id DESC LIMIT 50', (int(kid),))]


def acik_sayisi(conn):
    if not _tablo_var(conn):
        return 0
    return conn.execute("SELECT COUNT(*) FROM talepler WHERE durum='acik'").fetchone()[0]


# ---------------------------------------------------------------- bildirim
def _bildir(conn, alici, talep_id, kayit_id, proje, olay, kim, metin):
    conn.execute('INSERT OR IGNORE INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES(?,?,?,?,?,?,?,?)',
                 (alici, int(kayit_id), str(proje or ''), olay, 'talep', kim, db.metin_temizle(metin, 300), db.simdi()))


def _acik_bildirimlerini_kapat(conn, tid):
    conn.execute("UPDATE mesaj_bildirimleri SET okundu=1 WHERE tur='talep' AND olay=? AND okundu=0", ('talep:%d:acik' % int(tid),))


# ---------------------------------------------------------------- açma
def istenen_dogrula(conn, tur, form, r, link_dogrula=None, asil_gorunur=None):
    """Formdan türün istenen değerlerini doğrular → istenen sözlüğü. Hata: TalepHatasi(400)."""
    from . import katalog, kayit_islem
    get = (lambda k: form.get(k, '') if hasattr(form, 'get') else '')
    if tur == 'proje_tasi':
        hedef = str(get('hedef_proje') or '').strip().upper()
        proje = katalog.get_project(conn, hedef) if hedef else None
        if not proje or not proje.get('aktif'):
            raise TalepHatasi(400, 'Doğru projeyi listeden seçin.')
        if hedef == str(r['proje'] or '').upper():
            raise TalepHatasi(400, 'Kayıt zaten ' + hedef + ' projesinde; başka bir proje seçin.')
        out = {'proje': hedef, 'eski_proje': r['proje']}
        kod = str(get('hedef_kategori') or '').strip()
        if kod:
            kat = kayit_islem.katalog_kategorisi(conn, hedef, code=kod)
            if not kat:
                raise TalepHatasi(400, 'Seçilen kategori ' + hedef + ' projesinin kataloğunda yok.')
            out.update(kategori_code=kat['code'], kategori_label=kat['label'])
        return out
    if tur == 'kategori':
        kod = str(get('kategori_code') or '').strip()
        kat = kayit_islem.katalog_kategorisi(conn, r['proje'], code=kod) if kod else None
        if not kat:
            raise TalepHatasi(400, 'Doğru kategoriyi ' + str(r['proje']) + ' projesinin listesinden seçin.')
        if str(kat['code']).lower() == str(r['kategori_code'] or '').lower() and kat['label'] == (r['kategori'] or ''):
            raise TalepHatasi(400, 'Kayıt zaten bu kategoride.')
        return {'kategori_code': kat['code'], 'kategori_label': kat['label'], 'eski_kategori': r['kategori']}
    if tur == 'bilgi':
        alanlar = {}
        for k in kayit_islem.BILGI_ALANLARI:
            if get('alan_' + k) in ('1', 'on'):
                v = _metin(get(k), 500)
                if kayit_islem.KONTROL_RX.search(v):
                    raise TalepHatasi(400, 'Alanlarda kontrol karakteri kullanılamaz.')
                if v != (r[k] or ''):
                    alanlar[k] = v
        if not alanlar:
            raise TalepHatasi(400, 'Düzeltilecek en az bir alan seçin ve doğru değerini yazın (mevcut değerden farklı olmalı).')
        return {'alanlar': alanlar}
    if tur == 'mukerrer':
        try:
            asil = int(str(get('asil_kayit_id') or '').strip().lstrip('#'))
        except (TypeError, ValueError):
            raise TalepHatasi(400, 'Asıl kaydın numarasını yazın (ör. 1234).') from None
        if asil == int(r['id']):
            raise TalepHatasi(400, 'Asıl kayıt bu kaydın kendisi olamaz.')
        ar = conn.execute('SELECT * FROM kayitlar WHERE id=?', (asil,)).fetchone()
        if not ar or (asil_gorunur is not None and not asil_gorunur(ar)):
            raise TalepHatasi(400, 'Asıl kayıt #%d bulunamadı ya da görme yetkiniz yok.' % asil)
        return {'asil_kayit_id': asil}
    if tur == 'gorsel':
        alan = 'gorsel2' if get('gorsel_alan') == 'gorsel2' else 'link'
        if link_dogrula is None:
            raise TalepHatasi(400, 'Bağlantı doğrulanamadı.')
        sonuc, hata = link_dogrula(get('yeni_link'), True)
        if hata:
            raise TalepHatasi(400, hata)
        return {'alan': alan, 'link': sonuc[0], 'link_turu': sonuc[1]}
    if tur in ('sil', 'diger'):
        return {}
    raise TalepHatasi(400, 'Geçersiz talep türü.')


def ac(conn, r, tur, form, kim, ip=None, link_dogrula=None, asil_gorunur=None):
    """Talep açar (çağıran yetkiyi denetlemiştir). Dönüş: talep satırı. Aynı türde açık talep varsa 409."""
    if tur not in TURLER:
        raise TalepHatasi(400, 'Geçersiz talep türü.')
    if r['silindi']:
        raise TalepHatasi(400, 'Silinen kayıt için talep açılamaz.')
    sebep = _metin(form.get('sebep', ''), SEBEP_SINIRI)
    if not sebep:
        raise TalepHatasi(400, 'Açıklama zorunludur: neyin neden yanlış olduğunu kısaca yazın.')
    istenen = istenen_dogrula(conn, tur, form, r, link_dogrula, asil_gorunur)
    with db.transaction(conn):
        if conn.execute("SELECT 1 FROM talepler WHERE kayit_id=? AND tur=? AND durum='acik'", (r['id'], tur)).fetchone():
            raise TalepHatasi(409, 'Bu kayıt için açık bir "%s" talebi zaten var; sonuçlanmasını bekleyin ya da onu geri çekin.' % TURLER[tur])
        try:
            tid = conn.execute('INSERT INTO talepler(kayit_id,proje,tur,istenen_json,sebep,acan,acilis,durum,kayit_surum,surum) VALUES(?,?,?,?,?,?,?,?,?,1)',
                               (r['id'], r['proje'], tur, json.dumps(istenen, ensure_ascii=False), sebep, kim, db.simdi(), 'acik', r['surum'])).lastrowid
        except sqlite3.IntegrityError:
            raise TalepHatasi(409, 'Bu kayıt için açık bir "%s" talebi zaten var.' % TURLER[tur]) from None
        ozet = istenen_ozeti(tur, istenen, dict(r))
        metin = 'Talep #%d · Kayıt #%d · %s: %s — %s' % (tid, r['id'], TURLER[tur], ozet, sebep)
        for ad in yonetici_adlari(conn, haric=kim):
            _bildir(conn, ad, tid, r['id'], r['proje'], 'talep:%d:acik' % tid, kim, metin)
        db.denetim_yaz(conn, kim, 'talep_ac', r['proje'], r['anahtar'], None,
                       json.dumps(dict(talep=tid, tur=tur, istenen=istenen), ensure_ascii=False), ip,
                       hedef_turu='talep', hedef_id=tid, aciklama=sebep)
        db.degisti(conn)
    return getir(conn, tid)


def geri_cek(conn, tid, kim, ip=None):
    t = getir(conn, tid)
    if not t:
        raise TalepHatasi(404, 'Talep bulunamadı.')
    if t['acan'] != kim:
        raise TalepHatasi(403, 'Talebi yalnız açan kişi geri çekebilir.')
    with db.transaction(conn):
        n = conn.execute("UPDATE talepler SET durum='geri_cekildi',cozen=?,cozum_zamani=?,surum=surum+1 WHERE id=? AND durum='acik'",
                         (kim, db.simdi(), t['id'])).rowcount
        if not n:
            raise TalepHatasi(409, 'Talep artık açık değil (' + DURUMLAR.get(_durum(conn, t['id']), '?') + ').')
        _acik_bildirimlerini_kapat(conn, t['id'])
        k = conn.execute('SELECT proje,anahtar FROM kayitlar WHERE id=?', (t['kayit_id'],)).fetchone()
        db.denetim_yaz(conn, kim, 'talep_geri_cek', k['proje'] if k else t['proje'], k['anahtar'] if k else None,
                       'acik', 'geri_cekildi', ip, hedef_turu='talep', hedef_id=t['id'])
        db.degisti(conn)
    return getir(conn, t['id'])


def _durum(conn, tid):
    row = conn.execute('SELECT durum FROM talepler WHERE id=?', (int(tid),)).fetchone()
    return row['durum'] if row else None


def sonuclandir(conn, t, durum, kim, notu=None, uygulanan=None, ip=None):
    """Açık talebi 'yapildi' ya da 'reddedildi' yapar (çağıranın transaction'ı içinde). İkinci kez → 409.
    Açana sonuç bildirimi doğrudan yazılır (kayıt artık onun projelerinde olmasa da görünür)."""
    n = conn.execute('UPDATE talepler SET durum=?,cozen=?,cozum_zamani=?,cozum_notu=?,uygulanan_json=?,surum=surum+1 WHERE id=? AND durum=?',
                     (durum, kim, db.simdi(), notu or None,
                      json.dumps(uygulanan, ensure_ascii=False) if uygulanan is not None else None, t['id'], 'acik')).rowcount
    if not n:
        raise TalepHatasi(409, 'Bu talep az önce sonuçlandırıldı (' + DURUMLAR.get(_durum(conn, t['id']), '?') + '); sayfayı yenileyin.')
    _acik_bildirimlerini_kapat(conn, t['id'])
    k = conn.execute('SELECT proje,anahtar FROM kayitlar WHERE id=?', (t['kayit_id'],)).fetchone()
    proje = k['proje'] if k else t['proje']
    db.denetim_yaz(conn, kim, 'talep_yapildi' if durum == 'yapildi' else 'talep_reddet', proje, k['anahtar'] if k else None,
                   'acik', json.dumps(dict(durum=durum, uygulanan=uygulanan), ensure_ascii=False) if uygulanan else durum, ip,
                   hedef_turu='talep', hedef_id=t['id'], aciklama=notu or None)
    if t['acan'] != kim:
        sonuc = 'uygulandı' if durum == 'yapildi' else 'reddedildi'
        farkli = uygulanan_ozeti(t['tur'], t['istenen'], uygulanan) if durum == 'yapildi' else None
        ozet = (farkli + '; değiştirilerek uygulandı, istenen: ' + t['ozet']) if farkli else t['ozet']
        metin = 'Talebiniz %s (Talep #%d): Kayıt #%d · %s (%s)%s' % (sonuc, t['id'], t['kayit_id'], t['tur_adi'], ozet,
                                                                  (' — Not: ' + notu) if notu else '')
        # Satırın proje kopyası talebin açıldığı projedir (açanın gördüğü proje; kayıt taşındıysa yenisi ona kapalı olabilir).
        _bildir(conn, t['acan'], t['id'], t['kayit_id'], t['proje'], 'talep:%d:sonuc' % t['id'], kim, metin)


def yas_saniye(t, an=None):
    try:
        bas = datetime.strptime(str(t.get('acilis') or '')[:19], '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return 0
    return max(0, int(((an or datetime.now()) - bas).total_seconds()))
