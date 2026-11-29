"""2.5.0 (Takım E) — Veri aktarımı: göç (guncelleme doldurma), bot/yorum guncelleme, ZIP paketi (izin listesi, CSV, JSONL,
görseller, tahmin, artımlı), SQL dökümleri (sqlite / mysql / postgresql), /api/v1/degisiklikler imleci, ETag, sahip sayfası,
iş parçacığı, saklama, İşlem Geçmişi ve CLI."""
import base64
import csv
import glob
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

from app import api, api_anahtarlari as aa, cli, db, discussion, kullanicilar, veri_aktarimi as va
from test_web import web, login, csrf  # noqa: F401
from test_bot import env, setup, authorize, feed, message, callback, session  # noqa: F401

ESKI = '2026-01-05 10:00:00'
GIZLI_TOTP = 'JBSWY3DPEHPK3PXPGIZLITOTP'
GIZLI_IP = '203.0.113.77'
GIZLI_CHAT = '-100987654321'
GIZLI_FILE_ID = 'AgACAgFILEIDGIZLI'
GIZLI_TG_VERI = 'HAM_TELEGRAM_GUNCELLEMESI_GIZLI'
GIZLI_ANAHTAR = 'tg:777:' + GIZLI_CHAT + ':55'


@pytest.fixture(autouse=True)
def _api_sinir(monkeypatch):
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    monkeypatch.delenv('API_ACIK', raising=False); monkeypatch.delenv('API_DAKIKA_SINIRI', raising=False)
    monkeypatch.delenv('DISA_SAKLA', raising=False); monkeypatch.delenv('DISA_SAKLA_GUN', raising=False)
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def ekle(a, **cols):
    cols.setdefault('proje', 'OF'); cols.setdefault('anahtar', 'e:' + str(time.time_ns())); cols.setdefault('kaynak', 'telegram')
    cols.setdefault('personel', 'ali'); cols.setdefault('tarih', ESKI); cols.setdefault('guncelleme', ESKI); cols.setdefault('kategori', 'HGST')
    c = db.baglan(a['DB'])
    with db.transaction(c):
        kid = c.execute('INSERT INTO kayitlar(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')', list(cols.values())).lastrowid
    c.close()
    return kid


def sql(a, q, *p):
    c = db.baglan(a['DB'])
    try:
        if q.lstrip().upper().startswith('SELECT'):
            return [dict(r) for r in c.execute(q, p)]
        with db.transaction(c):
            c.execute(q, p)
    finally:
        c.close()


def suz(**kw):
    return va.suzgec_coz(kw)


def paket(a, **kw):
    from app import panel
    return va.aktar(a, suz(**kw), cozucu=panel.COZUCU)


def zip_oku(yol):
    with zipfile.ZipFile(yol) as z:
        return {i.filename: z.read(i.filename) for i in z.infolist()}, {i.filename: i.compress_type for i in z.infolist()}


def jsonl(veri):
    return [json.loads(s) for s in veri.decode('utf-8').splitlines() if s.strip()]


def sahip_ol(c, a, ad='testadmin'):
    kullanicilar.guncelle(a, ad, yetki='sahip')
    return login(c, ad)


def B(k):
    return {'Authorization': 'Bearer ' + k}


def api_anahtari(a, **kw):
    c = db.baglan(a['DB'])
    try:
        return aa.olustur(c, kw.pop('ad', 'Dış panel'), kw.pop('projeler', '*'), olusturan='testadmin', **kw)[1]
    finally:
        c.close()


# =============================================================== E1 — göç, bot, yorum

def test_gecis_bos_guncellemeyi_sunucu_saatiyle_doldurur_ve_dizin_kurar(web):
    _, a = web
    gelecek = (datetime.now() + timedelta(days=400)).strftime('%Y-%m-%d %H:%M:%S')
    ids = dict(onay=ekle(a, guncelleme=None, kt=1, kt_zaman='2026-03-01 09:00:00', ilk_gorulme='2026-02-01 08:00:00', tarih='2026-01-01 07:00:00'),
               ilk=ekle(a, guncelleme=None, ilk_gorulme='2026-02-02 08:00:00', tarih='2026-01-02 07:00:00'),
               gun=ekle(a, guncelleme=None, tarih='2026-01-03'),
               ileri=ekle(a, guncelleme=None, tarih=gelecek),
               bozuk=ekle(a, guncelleme=None, tarih='17.11.2026', kt_zaman='dün'),
               dolu=ekle(a, guncelleme='2026-04-04 04:04:04'))
    c = db.baglan(a['DB'])
    with db.transaction(c):
        c.execute("DELETE FROM ayarlar WHERE anahtar='core_schema_250_aktarim'")
        c.execute('DROP INDEX IF EXISTS ix_kayit_guncelleme')
        c.execute('UPDATE kayitlar SET guncelleme=NULL WHERE id!=?', (ids['dolu'],))
        surumler = {r['id']: r['surum'] for r in c.execute('SELECT id,surum FROM kayitlar')}
    c.close()
    once = db.simdi()
    c = db.baglan(a['DB'])  # bayrak yok → göç bir kez koşar
    try:
        g = {r['id']: r['guncelleme'] for r in c.execute('SELECT id,guncelleme FROM kayitlar')}
        assert g[ids['onay']] == '2026-03-01 09:00:00', 'önce kt_zaman (son bilinen değişiklik)'
        assert g[ids['ilk']] == '2026-02-02 08:00:00', 'sonra ilk_gorulme (sunucu saati), kanıt tarihi değil'
        assert g[ids['gun']] == '2026-01-03 00:00:00', 'yalnız gün → 00:00:00'
        assert once <= g[ids['ileri']] <= db.simdi(), 'ileri tarih göç anına kırpılır (dış imleç ileri itilmesin)'
        assert once <= g[ids['bozuk']] <= db.simdi()
        assert g[ids['dolu']] == '2026-04-04 04:04:04'
        assert {r['id']: r['surum'] for r in c.execute('SELECT id,surum FROM kayitlar')} == surumler, 'surum değişmez'
        dizin = [r[2] for r in c.execute("PRAGMA index_info('ix_kayit_guncelleme')")]
        assert dizin == ['guncelleme', 'id'] and db.ayar_al(c, 'core_schema_250_aktarim') == '1'
        assert {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} >= {'veri_aktarimlari'}
        assert c.execute('SELECT COUNT(*) FROM kayitlar WHERE guncelleme IS NULL').fetchone()[0] == 0
    finally:
        c.close()
    # bayrak yazılı: ikinci açılış yeniden doldurmaz (sonradan NULL yazılan satır olduğu gibi kalır)
    sql(a, 'UPDATE kayitlar SET guncelleme=NULL WHERE id=?', ids['dolu'])
    assert sql(a, 'SELECT guncelleme FROM kayitlar WHERE id=?', ids['dolu'])[0]['guncelleme'] is None


def test_bot_kaydi_guncelleme_yazar(setup):  # noqa: F811
    ayar, _, bot = setup
    authorize(ayar, bot)
    feed(bot, message(10, 10, 'LEAD-1'))
    s = session(ayar, bot); feed(bot, callback(11, s['ui_message_id'], 'lead:ok'))
    s = session(ayar, bot); feed(bot, callback(12, s['ui_message_id'], 'p:GA'))
    s = session(ayar, bot); feed(bot, callback(13, s['ui_message_id'], 'k:lpst'))
    feed(bot, message(14, 14, 'P')); feed(bot, message(15, 15, 'ANA'))
    s = session(ayar, bot); feed(bot, callback(16, s['ui_message_id'], 'confirm'))
    c = db.baglan(ayar['DB'])
    try:
        r = c.execute('SELECT tarih,guncelleme,surum FROM kayitlar').fetchone()
        assert r['guncelleme'] and r['guncelleme'] == r['tarih'] and r['surum'] == 1
    finally:
        c.close()


def test_yeni_yorum_kaydin_guncellemesini_ilerletir_surum_degismez(web):
    _, a = web
    kid = ekle(a, guncelleme=ESKI, surum=3)
    c = db.baglan(a['DB'])
    try:
        discussion.add(c, kid, 'testadmin', 'Bu kanıt eksik mi?')
    finally:
        c.close()
    r = sql(a, 'SELECT guncelleme,surum FROM kayitlar WHERE id=?', kid)[0]
    assert r['guncelleme'] > ESKI and r['surum'] == 3


# =============================================================== E2 — paket içeriği

def _gizli_tohum(a):
    """Sırlar ve iç alanlar: hiçbiri pakette görünmemeli."""
    k = api_anahtari(a)
    c = db.baglan(a['DB'])
    with db.transaction(c):
        c.execute('UPDATE panel_kullanicilari SET iki_adim_sir=?,iki_adim_acik=1 WHERE kullanici_adi=?', (GIZLI_TOTP, 'testadmin'))
        c.execute('INSERT INTO denetim(zaman,kullanici,islem,ip) VALUES(?,?,?,?)', (db.simdi(), 'testadmin', 'giris', GIZLI_IP))
        c.execute('INSERT INTO api_gunlugu(anahtar_id,zaman,uc,ip) VALUES(1,?,?,?)', (db.simdi(), 'GET /x', GIZLI_IP))
        c.execute("INSERT INTO iki_adim_cihazlar(kullanici_adi,ozet,olusturma,bitis,son_ip) VALUES('testadmin','cihazozetigizli',?,?,?)",
                  (db.simdi(), db.simdi(), GIZLI_IP))
        c.execute("INSERT INTO tg_gelen(bot_id,update_id,veri) VALUES('777',1,?)", (GIZLI_TG_VERI,))
        c.execute("INSERT INTO tg_oturumlar(bot_id,user_id,veri) VALUES('777','5551',?)", (GIZLI_TG_VERI + '_OTURUM',))
        c.execute("INSERT OR REPLACE INTO tg_kullanicilar(id,username,first_name,onayli,engel_sebep) VALUES('5551','ahmet_tg','Ahmet',1,'GIZLI_NOT_ENGEL')")
        c.execute("INSERT INTO ayarlar(anahtar,deger) VALUES('IZINLI_IPLER',?)", (GIZLI_IP,))
        sifre = c.execute("SELECT sifre_hash FROM panel_kullanicilari WHERE kullanici_adi='testadmin'").fetchone()[0]
        ozet = c.execute('SELECT ozet FROM api_anahtarlari').fetchone()[0]
    c.close()
    kid = ekle(a, anahtar=GIZLI_ANAHTAR, chat_id=GIZLI_CHAT, file_id=GIZLI_FILE_ID, file_unique_id='UNIQGIZLI', message_id=987654,
               telegram_bot_id='777', ekleyen_id='5551', ekleyen_ad='Ahmet', bekleyen_islem='GIZLI_BEKLEYEN')
    return dict(kid=kid, gizliler=[sifre, ozet, k, GIZLI_TOTP, GIZLI_IP, GIZLI_CHAT, GIZLI_FILE_ID, GIZLI_TG_VERI, 'GIZLI_NOT_ENGEL',
                                   'GIZLI_BEKLEYEN', 'UNIQGIZLI', GIZLI_ANAHTAR, 'cihazozetigizli'])


YASAK_SUTUNLAR = ('sifre_hash', 'iki_adim_sir', 'iki_adim_son_sayac', 'kod_hash', 'session_version', 'hesap_surumu', 'izinli_ipler',
                  'son_ip', 'file_id', 'file_unique_id', 'chat_id', 'message_id', 'telegram_bot_id', 'bekleyen_islem', 'bekleyen_id',
                  'panel_uygulama', 'engel_sebep', 'tg_oturumlar', 'tg_gelen', 'panel_kullanicilari', 'api_anahtarlari', 'api_gunlugu',
                  'kilit_bitis', 'hatali_giris')


@pytest.mark.parametrize('dil', ['sqlite', 'mysql', 'postgresql'])
def test_izin_listesi_sir_ve_ic_alan_hicbir_dosyada_yok(web, dil):
    _, a = web
    t = _gizli_tohum(a)
    sonuc = paket(a, durum='silinenler', sql=dil, gorseller=True)
    dosyalar, _ = zip_oku(sonuc['yol'])
    assert {'README_VERI.md', 'manifest.json', 'kayitlar.jsonl', 'kayitlar.csv', 'yorumlar.jsonl', 'yorumlar.csv', 'projeler.csv',
            'kategoriler.csv', 'kisiler.csv', 'gorsel_eksik.csv', 'veritabani-%s.sql' % dil} <= set(dosyalar)
    tum = b'\n'.join(dosyalar.values())
    for gizli in t['gizliler']:
        assert str(gizli).encode() not in tum, gizli
    metin = tum.decode('utf-8', 'replace')
    for ad in YASAK_SUTUNLAR:
        assert not re.search(r'\b' + ad + r'\b', metin), ad
    kayit = jsonl(dosyalar['kayitlar.jsonl'])[0]
    assert kayit['anahtar_ozet'] == va._anahtar_ozet(GIZLI_ANAHTAR) and kayit['ekleyen_id'] == '5551'
    kisiler = list(csv.DictReader(io.StringIO(dosyalar['kisiler.csv'].decode('utf-8-sig')), delimiter=';'))
    assert kisiler == [{'id': '5551', 'ad': 'Ahmet', 'kullanici_adi': 'ahmet_tg', 'ana_proje': '', 'onayli': '1', 'engelli': '0'}]
    # Kaynak okumada SELECT * yok (izin listesi)
    kaynak = Path(va.__file__).read_text(encoding='utf-8')
    assert not re.search(r'SELECT\s+\*', kaynak) and not re.search(r'SELECT\s+[a-z]\.\*', kaynak)


def test_csv_bom_noktali_virgul_crlf_ve_formul_guvenligi(web):
    _, a = web
    kid = ekle(a, personel='=HYPERLINK("http://kotu","tikla")', aciklama='+90 555; "alıntı"\nikinci satır', uye_id='-12', lead_id='@SUM(A1)',
               ek_not='\tsekme', tarih='2026-11-20 14:05:00')
    d, _ = zip_oku(paket(a)['yol'])
    ham = d['kayitlar.csv']
    assert ham.startswith(b'\xef\xbb\xbf') and ham[3:].split(b'\r\n', 1)[0].startswith(b'id;anahtar_ozet;proje;')
    assert b'\r\n' in ham and ham.count(b'\r\n') >= 2
    satir = list(csv.DictReader(io.StringIO(ham.decode('utf-8-sig'), newline=''), delimiter=';'))[0]
    assert satir['id'] == str(kid)
    assert satir['personel'] == '\'=HYPERLINK("http://kotu","tikla")'
    assert satir['aciklama'] == '\'+90 555; "alıntı"\nikinci satır'
    assert satir['uye_id'] == "'-12" and satir['lead_id'] == "'@SUM(A1)" and satir['ek_not'] == "'\tsekme"
    assert satir['tarih'] == '2026-11-20 14:05:00' and satir['durum'] == 'bekliyor' and satir['onayli'] == '0'
    for ad in ('yorumlar.csv', 'projeler.csv', 'kategoriler.csv', 'kisiler.csv'):
        assert d[ad].startswith(b'\xef\xbb\xbf') and b';' in d[ad].split(b'\r\n')[0], ad
    assert va.csv_hucre(None) == '' and va.csv_hucre(5) == '5' and va.csv_hucre('normal') == 'normal'


def test_jsonl_gidis_donus_tarih_iso_ve_ek_sorular(web):
    _, a = web
    zor = 'O\'Brien \\ "tırnak" ✓ 😀\nyeni satır'
    k1 = ekle(a, personel=zor, tarih='2026-11-20 14:05:00', kt=1, kt_kim='lider', kt_zaman='2026-11-20 15:00:00',
              soru_anlik_json=json.dumps({'questions': [{'key': 'q1', 'label': 'Arandı mı?'}]}), cevaplar_json=json.dumps({'q1': 'Evet'}))
    k2 = ekle(a, proje='PA', tarih='2026-11-21', tarih_ham='21.11.2026', silindi=1, silen='lider', silme_zamani='2026-11-22 10:00:00')
    c = db.baglan(a['DB'])
    discussion.add(c, k1, 'testadmin', 'İlk yorum'); c.close()
    sonuc = paket(a, durum='silinenler')
    d, _ = zip_oku(sonuc['yol'])
    kayitlar = {x['id']: x for x in jsonl(d['kayitlar.jsonl'])}
    assert set(kayitlar) == {k1, k2} and list(kayitlar[k1]) == [s for s, _, _ in va.KAYIT_DOSYA_SUTUNLARI]  # 2.5.1 (H): kategori_basligi sonda
    x = kayitlar[k1]
    assert x['personel'] == zor and x['onayli'] == 1 and x['durum'] == 'onayli' and x['onaylayan'] == 'lider'
    assert x['tarih_iso'] == '2026-11-20T14:05:00+03:00' and x['yorum_sayisi'] == 1 and x['surum'] == 1
    assert json.loads(x['ek_sorular_json']) == [{'soru': 'q1', 'etiket': 'Arandı mı?', 'cevap': 'Evet'}]
    y = kayitlar[k2]
    assert y['tarih'] == '2026-11-21 00:00:00' and y['tarih_ham'] == '21.11.2026' and y['silindi'] == 1 and y['durum'] == 'silindi'
    yorum = jsonl(d['yorumlar.jsonl'])
    assert [(r['kayit_id'], r['metin'], r['tur']) for r in yorum] == [(k1, 'İlk yorum', 'yorum')]
    man = json.loads(d['manifest.json'])
    assert man['sayilar']['kayit'] == 2 and man['sayilar']['yorum'] == 1 and man['imlec']['sonraki_sonra'] == sonuc['imlec']['sonraki_sonra']
    import hashlib
    assert man['dosyalar']['kayitlar.jsonl']['sha256'] == hashlib.sha256(d['kayitlar.jsonl']).hexdigest()
    readme = d['README_VERI.md'].decode('utf-8')
    for parca in ('## Alan sözlüğü', 'Bu pakette OLMAYANLAR', 'Europe/Istanbul', 'mysql', 'psql -d', 'silindi=1', '| guncelleme |', '--sonra'):
        assert parca in readme, parca
    for s, _, _ in va.KAYIT_SUTUNLARI + va.YORUM_SUTUNLARI:
        assert '| %s |' % s in readme, s
    # süzgeçler: durum hepsi silineni almaz; proje ve tarih
    assert {r['id'] for r in jsonl(zip_oku(paket(a)['yol'])[0]['kayitlar.jsonl'])} == {k1}
    assert {r['id'] for r in jsonl(zip_oku(paket(a, durum='silinenler', projeler='PA')['yol'])[0]['kayitlar.jsonl'])} == {k2}
    assert {r['id'] for r in jsonl(zip_oku(paket(a, durum='silinenler', baslangic='2026-11-21', bitis='2026-11-21')['yol'])[0]['kayitlar.jsonl'])} == {k2}
    assert {r['id'] for r in jsonl(zip_oku(paket(a, durum='onayli')['yol'])[0]['kayitlar.jsonl'])} == {k1}
    assert {r['id'] for r in jsonl(zip_oku(paket(a, durum='bekleyen')['yol'])[0]['kayitlar.jsonl'])} == set()


def _png(yol, renk=(255, 0, 0)):
    Path(yol).parent.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (8, 8), renk).save(yol, 'PNG')
    return yol


def test_gorseller_kalici_adlarla_eksikler_listede_tahmin_dogru(web):
    _, a = web
    g = Path(a['GORSEL_KLASOR'])
    k1 = ekle(a, gorsel_dosya=str(_png(g / 'OF' / 'a.png')), gorsel2_dosya=str(_png(g / 'OF' / 'b.png', (0, 255, 0))))
    gid = 'a' * 32
    k2 = ekle(a, link='https://gyazo.com/' + gid, link_turu='gyazo')
    _png(Path(a['ONBELLEK']) / 'gyazo' / (gid + '.png'))
    k3 = ekle(a, link='https://gyazo.com/' + 'b' * 32, link_turu='gyazo')  # önbellekte yok → eksik (ağa çıkılmaz)
    k4 = ekle(a)  # görselsiz
    from app import panel
    t = va.tahmin(db.baglan(a['DB']), suz(gorseller=True), panel.COZUCU)
    assert (t['kayit'], t['gorsel'], t['eksik_gorsel']) == (4, 3, 1) and t['gorsel_bayt'] > 0
    assert re.fullmatch(r'yaklaşık 4 kayıt, 3 görsel, ~\d+,\d MB \(1 görselin sunucuda kopyası yok; listesi pakette\)', t['metin'])
    sonuc = paket(a, gorseller=True)
    d, tur = zip_oku(sonuc['yol'])
    assert {n for n in d if n.startswith('gorseller/')} == {'gorseller/%d.png' % k1, 'gorseller/%d-2.png' % k1, 'gorseller/%d.png' % k2}
    assert all(tur[n] == zipfile.ZIP_STORED for n in d if n.startswith('gorseller/')) and tur['kayitlar.csv'] == zipfile.ZIP_DEFLATED
    assert d['gorseller/%d.png' % k1] == (g / 'OF' / 'a.png').read_bytes()
    kayit = {x['id']: x for x in jsonl(d['kayitlar.jsonl'])}
    assert kayit[k1]['gorsel_dosya'] == 'gorseller/%d.png' % k1 and kayit[k1]['gorsel2_dosya'] == 'gorseller/%d-2.png' % k1
    assert kayit[k3]['gorsel_dosya'] is None and kayit[k4]['gorsel_dosya'] is None and kayit[k3]['gorsel_baglanti'].endswith('b' * 32)
    eksik = list(csv.reader(io.StringIO(d['gorsel_eksik.csv'].decode('utf-8-sig')), delimiter=';'))
    assert eksik[0] == ['kayit_id', 'gorsel', 'baglanti', 'neden'] and [r[:2] for r in eksik[1:]] == [[str(k3), '1']]
    assert (sonuc['gorsel'], sonuc['eksik_gorsel']) == (3, 1)
    # görselsiz pakette gorseller/ yok, tahmin görsel saymaz
    d2, _ = zip_oku(paket(a)['yol'])
    assert not [n for n in d2 if n.startswith('gorseller/')] and 'gorsel_eksik.csv' not in d2
    assert va.tahmin(db.baglan(a['DB']), suz(), panel.COZUCU)['gorsel'] == 0


def test_artimli_aktarim_yalniz_duzenleme_silme_ve_yeni_yorumu_icerir(web):
    _, a = web
    ids = [ekle(a, personel='P%d' % i) for i in range(6)]
    c = db.baglan(a['DB'])
    eski_yorum = discussion.add(c, ids[0], 'testadmin', 'eski yorum'); c.close()
    sql(a, 'UPDATE kayitlar SET guncelleme=? WHERE id=?', ESKI, ids[0])
    sql(a, 'UPDATE yorumlar SET zaman=? WHERE id=?', ESKI, eski_yorum)
    ilk = paket(a)
    imlec = ilk['imlec']['sonraki_sonra']
    assert ilk['kayit'] == 6
    duzenlenen, silinen, yorumlanan = ids[1], ids[2], ids[3]
    # panelin düzenleme ve silme işlemleriyle aynı yazımlar (surum+1, guncelleme=şimdi)
    sql(a, 'UPDATE kayitlar SET personel=?,surum=surum+1,guncelleme=? WHERE id=?', 'Yeni Ad', db.simdi(), duzenlenen)
    sql(a, "UPDATE kayitlar SET silindi=1,silen='testadmin',silme_zamani=?,surum=surum+1,guncelleme=? WHERE id=?", db.simdi(), db.simdi(), silinen)
    c = db.baglan(a['DB'])
    yeni_yorum = discussion.add(c, yorumlanan, 'testadmin', 'yeni yorum'); c.close()
    ikinci = paket(a, sonra=imlec)
    d, _ = zip_oku(ikinci['yol'])
    kayitlar = {x['id']: x for x in jsonl(d['kayitlar.jsonl'])}
    assert set(kayitlar) == {duzenlenen, silinen, yorumlanan}
    assert kayitlar[duzenlenen]['personel'] == 'Yeni Ad' and kayitlar[duzenlenen]['surum'] == 2
    assert kayitlar[silinen]['silindi'] == 1 and kayitlar[silinen]['silen'] == 'testadmin'
    assert kayitlar[yorumlanan]['surum'] == 1 and kayitlar[yorumlanan]['yorum_sayisi'] == 1
    assert [y['id'] for y in jsonl(d['yorumlar.jsonl'])] == [yeni_yorum]
    assert len(list(csv.reader(io.StringIO(d['kayitlar.csv'].decode('utf-8-sig')), delimiter=';'))) == 4
    # artımlıda durum süzgeci uygulanmaz: yalnız-onaylı artımlıda da değişen her kayıt (silinen tombstone dahil) gelir
    assert {x['id'] for x in jsonl(zip_oku(paket(a, sonra=imlec, durum='onayli')['yol'])[0]['kayitlar.jsonl'])} == {duzenlenen, silinen, yorumlanan}
    with pytest.raises(ValueError, match='biçiminde'):
        suz(sonra='20.11.2026')


# =============================================================== SQL dökümleri

def _mysql_sqlite_e_cevir(metin):
    """MySQL dökümünü (ters bölü kaçışlı dizgiler + ON DUPLICATE KEY) sqlite'ın çalıştırabileceği biçime çevirir: dizgi kaçışlarının
    MySQL kurallarına göre doğru yazıldığını sınar."""
    cik, i, n = [], 0, len(metin)
    kac = {'n': '\n', 't': '\t', 'r': '\r', '0': '\x00', 'Z': '\x1a', '\\': '\\', "'": "'", '"': '"'}
    while i < n:
        ch = metin[i]
        if ch == "'":
            i += 1; parca = []
            while True:
                ch = metin[i]
                if ch == '\\':
                    parca.append(kac[metin[i + 1]]); i += 2; continue
                if ch == "'":
                    if i + 1 < n and metin[i + 1] == "'":
                        parca.append("'"); i += 2; continue
                    i += 1; break
                parca.append(ch); i += 1
            cik.append("'" + ''.join(parca).replace("'", "''") + "'")
            continue
        cik.append(ch); i += 1
    s = ''.join(cik)
    s = re.sub(r'(?m)^SET .*$', '', s)
    s = s.replace('START TRANSACTION;', 'BEGIN;').replace('INSERT INTO', 'INSERT OR REPLACE INTO')
    s = re.sub(r'\nON DUPLICATE KEY UPDATE [^;]*;', ';', s)
    s = s.replace(') ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;', ');')
    return s


ZOR_METIN = "O'Brien \\ C:\\yol\\n değil; \"çift\" -- yorum değil /* */ ✓😀\nikinci\tsekme"


def _sql_tohum(a):
    # tip serbest metindir (panel 500 karaktere kadar kabul eder): VARCHAR(191) sütunu PostgreSQL / MySQL yüklemesini keserdi
    k = [ekle(a, personel=ZOR_METIN, aciklama="'; DROP TABLE kp_kayitlar; --", kt=1, kt_zaman='2026-11-20 15:00:00', tip='T' * 300,
              kt_kaynak='K' * 250),
         ekle(a, proje='PA', tarih='2026-11-21', silindi=1, silme_zamani='2026-11-22 10:00:00'), ekle(a, tarih='bozuk tarih')]
    c = db.baglan(a['DB'])
    discussion.add(c, k[0], 'testadmin', ZOR_METIN); c.close()
    sql(a, "INSERT OR REPLACE INTO tg_kullanicilar(id,username,first_name,onayli) VALUES('5551','u',?,1)", "Ali'nin ✓")
    sql(a, "UPDATE kayitlar SET ekleyen_id='5551' WHERE id=?", k[0])
    return k


def _sqlite_yukle(metin, hedef):
    c = sqlite3.connect(hedef)
    try:
        c.executescript(metin)
        return {t: c.execute('SELECT COUNT(*) FROM ' + t).fetchone()[0] for t, _, _ in va.SQL_TABLOLARI}, c.execute(
            'SELECT personel,aciklama,tarih,tarih_ham,silindi,onayli FROM kp_kayitlar ORDER BY id').fetchall(), c.execute(
            'SELECT metin FROM kp_yorumlar').fetchall(), c.execute('SELECT ad FROM kp_kisiler').fetchall()
    finally:
        c.close()


@pytest.mark.parametrize('dil', ['sqlite', 'postgresql', 'mysql'])
def test_sql_dokumu_iki_kez_yuklenince_ayni_sayilar_ve_degerler(web, tmp_path, dil):
    _, a = web
    k = _sql_tohum(a)
    sonuc = paket(a, durum='silinenler', sql=dil)
    metin = zip_oku(sonuc['yol'])[0]['veritabani-%s.sql' % dil].decode('utf-8')
    assert not metin.startswith('\ufeff')
    q = '`' if dil == 'mysql' else '"'
    for t, _, _ in va.SQL_TABLOLARI:
        assert 'CREATE TABLE IF NOT EXISTS %s%s%s (' % (q, t, q) in metin
    if dil == 'mysql':
        assert 'SET NAMES utf8mb4;' in metin and 'ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci' in metin
        assert 'NO_BACKSLASH_ESCAPES' in metin and 'ON DUPLICATE KEY UPDATE `anahtar_ozet`=VALUES(`anahtar_ozet`), `proje`=VALUES(`proje`)' in metin
        assert ', `personel`=VALUES(`personel`),' in metin and '`mod`=VALUES(`mod`)' in metin
        assert "'O\\'Brien \\\\ C:\\\\yol\\\\n değil; \"çift\" -- yorum değil /* */ ✓😀\\nikinci\\tsekme'" in metin
        assert 'DATETIME NULL' in metin and 'START TRANSACTION;' in metin and 'INSERT OR REPLACE' not in metin
        yuklenecek = _mysql_sqlite_e_cevir(metin)
    elif dil == 'postgresql':
        assert "SET client_encoding = 'UTF8';" in metin and 'SET standard_conforming_strings = on;' in metin
        assert 'ON CONFLICT ("id") DO UPDATE SET "anahtar_ozet"=EXCLUDED."anahtar_ozet"' in metin and ', "personel"=EXCLUDED."personel",' in metin and 'ON CONFLICT ("kod") DO UPDATE' in metin
        assert "'O''Brien \\ C:\\yol\\n değil;" in metin and 'TIMESTAMP' in metin and 'E\'' not in metin
        yuklenecek = re.sub(r'(?m)^SET .*$', '', metin)  # sqlite PostgreSQL upsert sözdizimini de çalıştırır
    else:
        assert 'INSERT OR REPLACE INTO "kp_kayitlar"' in metin and 'PRAGMA foreign_keys=OFF;' in metin
        yuklenecek = metin
    hedef = str(tmp_path / ('hedef-%s.db' % dil))
    bir = _sqlite_yukle(yuklenecek, hedef)
    iki = _sqlite_yukle(yuklenecek, hedef)  # ikinci kez: çoğalma yok, hata yok
    assert bir == iki
    sayilar, kayitlar, yorumlar, kisiler = bir
    assert sayilar['kp_kayitlar'] == 3 and sayilar['kp_yorumlar'] == 1 and sayilar['kp_kisiler'] == 1 and sayilar['kp_aktarim'] == 1
    assert sayilar['kp_projeler'] >= 2 and sayilar['kp_kategoriler'] >= 1
    assert kayitlar[0][0] == ZOR_METIN and kayitlar[0][1] == "'; DROP TABLE kp_kayitlar; --" and kayitlar[0][5] == 1
    assert kayitlar[1][2] == '2026-11-21 00:00:00' and kayitlar[1][4] == 1
    assert kayitlar[2][2] is None and kayitlar[2][3] is None, 'okunamayan tarih NULL (DATETIME katı modda reddedilmez)'
    assert yorumlar == [(ZOR_METIN,)] and kisiler == [("Ali'nin ✓",)]
    # toplu INSERT: 500 satırda bir yeni ifade
    assert va.SQL_TOPLU_SATIR == 500 and va.SQL_TOPLU_BAYT == 512 * 1024


def test_sql_toplu_ifade_sinirlari(monkeypatch):
    akis = io.StringIO()
    monkeypatch.setattr(va, 'SQL_TOPLU_SATIR', 2)
    n = va._sql_veri(akis, 'postgresql', 'kp_projeler', va.PROJE_SUTUNLARI, 'kod',
                     [{'kod': 'P%d' % i, 'ad': 'x', 'renk': '#fff', 'sira': i, 'aktif': 1} for i in range(5)])
    assert n == 5 and akis.getvalue().count('INSERT INTO "kp_projeler"') == 3 and akis.getvalue().count('COMMIT;') == 3
    assert va.sql_metin(None, 'mysql') == 'NULL' and va.sql_metin(7, 'postgresql') == '7' and va.sql_metin('a\x00b', 'sqlite') == "'ab'"


def _pg_bin():
    adaylar = sorted(glob.glob('/usr/lib/postgresql/*/bin/initdb'))
    return Path(adaylar[-1]).parent if adaylar else None


@pytest.mark.skipif(not _pg_bin() or os.geteuid() != 0 or not shutil.which('runuser'), reason='PostgreSQL sunucusu (initdb) yok')
def test_postgresql_dokumu_gercek_sunucuda_iki_kez_yuklenir(web):
    _, a = web
    import pwd
    try:
        pwd.getpwnam('postgres')
    except KeyError:
        pytest.skip('postgres hesabı yok')
    _sql_tohum(a)
    metin = zip_oku(paket(a, durum='silinenler', sql='postgresql')['yol'])[0]['veritabani-postgresql.sql']
    kok = tempfile.mkdtemp(prefix='kp-pg-', dir='/tmp')
    os.chmod(kok, 0o777)
    dosya = Path(kok) / 'd.sql'; dosya.write_bytes(metin); os.chmod(dosya, 0o644)
    pg, veri, port = _pg_bin(), Path(kok) / 'veri', str(54000 + os.getpid() % 1000)

    def pgc(*args, **kw):
        return subprocess.run(['runuser', '-u', 'postgres', '--', *args], capture_output=True, text=True, timeout=120, **kw)
    try:
        assert pgc(str(pg / 'initdb'), '-D', str(veri), '-E', 'UTF8', '--locale=C.UTF-8').returncode == 0
        r = pgc(str(pg / 'pg_ctl'), '-D', str(veri), '-o', '-k %s -p %s -c listen_addresses=' % (kok, port), '-w', 'start', '-l', str(Path(kok) / 'log'))
        assert r.returncode == 0, r.stderr
        try:
            for _ in range(2):
                r = pgc(str(pg / 'psql'), '-h', kok, '-p', port, '-d', 'postgres', '-v', 'ON_ERROR_STOP=1', '-q', '-f', str(dosya))
                assert r.returncode == 0, r.stderr
            r = pgc(str(pg / 'psql'), '-h', kok, '-p', port, '-d', 'postgres', '-At', '-c',
                    'SELECT (SELECT COUNT(*) FROM kp_kayitlar),(SELECT COUNT(*) FROM kp_yorumlar),(SELECT personel FROM kp_kayitlar ORDER BY id LIMIT 1)')
            assert r.returncode == 0 and r.stdout.startswith('3|1|' + ZOR_METIN.split('\n')[0]), r.stdout + r.stderr
        finally:
            pgc(str(pg / 'pg_ctl'), '-D', str(veri), '-m', 'immediate', 'stop')
    finally:
        shutil.rmtree(kok, ignore_errors=True)


# =============================================================== anlık kopya, saklama, iş

def test_anlik_kopya_basari_ve_hatada_silinir_is_satiri_ve_denetim(web, monkeypatch):
    _, a = web
    ekle(a)
    dizin = va.disa_dizini(a)
    c = db.baglan(a['DB'])
    f = suz(sql='sqlite')
    is_id = va.is_baslat(c, f, 'testadmin', 'cli')
    with pytest.raises(va.AktarimHatasi, match='Başka bir aktarım sürüyor'):
        va.is_baslat(c, f, 'testadmin', 'cli')
    sonuc = va.is_calistir(a, is_id, f, 'testadmin')
    assert not [p for p in os.listdir(dizin) if p.startswith('.')], 'geçici kopya ve .part kalmamalı'
    assert oct(os.stat(sonuc['yol']).st_mode & 0o777) == '0o600' and oct(os.stat(dizin).st_mode & 0o777) == '0o700'
    r = c.execute('SELECT * FROM veri_aktarimlari WHERE id=?', (is_id,)).fetchone()
    assert r['durum'] == 'tamam' and r['dosya'] == sonuc['dosya'] and r['kayit_sayisi'] == 1 and r['boyut'] == sonuc['boyut'] and r['imlec']
    d = c.execute("SELECT * FROM denetim WHERE islem='veri_aktarimi'").fetchall()
    assert len(d) == 1 and d[0]['sonuc'] == 'ok' and d[0]['hedef_turu'] == 'sistem' and sonuc['sha256'] in d[0]['yeni']
    # hata: anlık kopya yine silinir, satır 'hata', denetim sonuc=hata
    monkeypatch.setattr(va, '_Katalog', lambda conn: (_ for _ in ()).throw(RuntimeError('patladı')))
    is2 = va.is_baslat(c, f, 'testadmin', 'cli')
    with pytest.raises(va.AktarimHatasi, match='Beklenmeyen hata: RuntimeError'):
        va.is_calistir(a, is2, f, 'testadmin')
    assert not [p for p in os.listdir(dizin) if p.startswith('.')]
    assert c.execute('SELECT durum FROM veri_aktarimlari WHERE id=?', (is2,)).fetchone()[0] == 'hata'
    assert c.execute("SELECT sonuc FROM denetim WHERE islem='veri_aktarimi' ORDER BY id DESC").fetchone()[0] == 'hata'
    # ölü süreçten kalan 'calisiyor' satırı yarıda sayılır; ölü süreç geçici dosyası temizlenir
    with db.transaction(c):
        c.execute("INSERT INTO veri_aktarimlari(baslangic,durum,surec) VALUES(?,'calisiyor',?)", (db.simdi(), va._surec().rsplit(':', 1)[0] + ':999999'))
    (dizin / '.snap-999999-1.db').write_bytes(b'x')
    assert va.gecicileri_temizle(a) == 1
    is3 = va.is_baslat(c, f, 'testadmin', 'cli')
    assert c.execute("SELECT COUNT(*) FROM veri_aktarimlari WHERE durum='yarida'").fetchone()[0] == 1 and is3
    c.close()


def test_saklama_son_bes_ve_yedi_gun(web):
    _, a = web
    dizin = va.disa_dizini(a); dizin.mkdir(exist_ok=True)
    an = datetime(2026, 11, 28, 12, 0, 0)
    adlar = ['kanit-aktarim-%s.zip' % (an - timedelta(days=g)).strftime('%Y%m%d-%H%M%S') for g in (0, 1, 2, 3, 4, 5, 6)]
    adlar += ['kanit-aktarim-20261001-000000.zip', 'baska-dosya.zip']
    for ad in adlar:
        (dizin / ad).write_bytes(b'PK')
    silinen = va.saklama_uygula(a, simdi=an)
    kalan = sorted(p for p in os.listdir(dizin) if p.startswith('kanit-aktarim'))
    assert kalan == sorted(adlar[:5]) and 'baska-dosya.zip' in os.listdir(dizin) and len(silinen) == 3
    # yalnız tek ve çok eski paket: en yenisi her durumda kalır
    for p in kalan[:-1]:
        (dizin / p).unlink()
    assert va.saklama_uygula(a, simdi=an + timedelta(days=60)) == [] and len(list(dizin.glob('kanit-aktarim-*.zip'))) == 1


# =============================================================== E3 — sahip sayfası

UCLAR = [('get', '/yonetim/veri-aktarimi'), ('get', '/yonetim/veri-aktarimi/tahmin.json'), ('post', '/yonetim/veri-aktarimi/baslat'),
         ('get', '/yonetim/veri-aktarimi/durum.json'), ('get', '/yonetim/veri-aktarimi/1/indir'), ('post', '/yonetim/veri-aktarimi/1/sil')]


def test_sayfa_yalniz_sahip_superadmin_ve_proje_kullanicisi_403(web):
    c, a = web
    kullanicilar.ekle(a, 'lider', 'OF:oku,kt', 'Test-Password-123!'); kullanicilar.guncelle(a, 'lider', sifre_degistir=0)
    for ad in ('testadmin', 'lider'):  # testadmin = süperadmin (admin)
        login(c, ad)
        for yontem, yol in UCLAR:
            r = getattr(c, yontem)(yol, data={'csrf': csrf(c)} if yontem == 'post' else None)
            assert r.status_code == 403, (ad, yol, r.status_code)
        assert 'Veri aktarımı' not in c.get('/').data.decode()
        c.post('/cikis', data={'csrf': csrf(c)})
    assert c.get('/yonetim/veri-aktarimi').status_code == 302  # girişsiz → giriş sayfası
    sahip_ol(c, a)
    html = c.get('/yonetim/veri-aktarimi').data.decode()
    assert 'Aktarımı başlat' in html and 'Boyutu tahmin et' in html and 'Son aktarımlar' in html
    ana = c.get('/').data.decode()
    assert 'href="/yonetim/veri-aktarimi"' in ana and '>Veri aktarımı</a>' in ana
    assert 'class="aktif">Veri aktarımı' in html


def test_sayfadan_aktarim_arka_planda_durum_indir_range_ve_sil(web):
    c, a = web
    k1 = ekle(a, kt=1); ekle(a)
    sahip_ol(c, a)
    t = c.get('/yonetim/veri-aktarimi/tahmin.json?durum=onayli&sql=mysql').get_json()
    assert t['ok'] and t['kayit'] == 1 and t['metin'].startswith('yaklaşık 1 kayıt, 0 görsel, ~')
    assert c.get('/yonetim/veri-aktarimi/tahmin.json?durum=x').status_code == 400
    r = c.post('/yonetim/veri-aktarimi/baslat', data={'csrf': csrf(c), 'durum': 'onayli', 'sql': 'mysql'},
               headers={'X-Requested-With': 'fetch', 'Accept': 'application/json'})
    assert r.status_code == 200 and r.get_json()['ok'], r.data
    va.AKTIF_IS['thread'].join(30)
    d = c.get('/yonetim/veri-aktarimi/durum.json').get_json()
    assert d['suren'] is None and d['isler'][0]['durum'] == 'tamam' and d['isler'][0]['kayit_sayisi'] == 1
    is_id = d['isler'][0]['id']; indir = d['isler'][0]['indir_url']
    assert indir == '/yonetim/veri-aktarimi/%d/indir' % is_id
    tam = c.get(indir)
    assert tam.status_code == 200 and tam.headers['Content-Type'] == 'application/zip' and tam.headers.get('Accept-Ranges') == 'bytes'
    assert 'attachment' in tam.headers['Content-Disposition'] and zipfile.ZipFile(io.BytesIO(tam.data)).testzip() is None
    parca = c.get(indir, headers={'Range': 'bytes=10-19'})
    assert parca.status_code == 206 and parca.data == tam.data[10:20]
    assert {x['id'] for x in jsonl(zipfile.ZipFile(io.BytesIO(tam.data)).read('kayitlar.jsonl'))} == {k1}
    den = sql(a, "SELECT islem,kullanici,hedef_id FROM denetim WHERE islem LIKE 'veri_aktarimi%' ORDER BY id")
    assert [x['islem'] for x in den] == ['veri_aktarimi', 'veri_aktarimi_indir'], 'Range devamı ikinci indirme satırı yazmaz'
    assert all(x['kullanici'] == 'testadmin' and x['hedef_id'] == str(is_id) for x in den)
    html = c.get('/yonetim/veri-aktarimi').data.decode()
    assert 'İndir</a>' in html and 'Son aktarım' in html
    assert d['isler'][0]['imlec'] is None and 'eşitleme noktası değil' in html, 'yalnız onaylı paket eşitleme noktası değildir'
    # süren aktarım varken ikinci başlatma 409
    sql(a, "INSERT INTO veri_aktarimlari(baslangic,durum,surec,kim) VALUES(?,'calisiyor',?,'baska')", db.simdi(), va._surec())
    r = c.post('/yonetim/veri-aktarimi/baslat', data={'csrf': csrf(c)}, headers={'X-Requested-With': 'fetch'})
    assert r.status_code == 409 and 'Başka bir aktarım sürüyor' in r.get_json()['hata']
    sql(a, "UPDATE veri_aktarimlari SET durum='yarida' WHERE durum='calisiyor'")
    # CSRF'siz başlatma reddedilir; sil
    assert c.post('/yonetim/veri-aktarimi/baslat', data={}).status_code == 400
    r = c.post('/yonetim/veri-aktarimi/%d/sil' % is_id, data={'csrf': csrf(c)})
    assert r.status_code == 302 and c.get(indir).status_code == 404
    assert sql(a, 'SELECT durum FROM veri_aktarimlari WHERE id=?', is_id)[0]['durum'] == 'silindi'
    assert sql(a, "SELECT COUNT(*) n FROM denetim WHERE islem='veri_aktarimi_sil'")[0]['n'] == 1
    assert 'Veri aktarımı' in c.get('/denetim?islem=veri_aktarimi').data.decode()


# =============================================================== E4 — CLI

def _cli(monkeypatch, capsys, a, *argv):
    monkeypatch.setattr(cli, 'AYAR', a)
    monkeypatch.setattr(sys, 'argv', ['app.cli', *argv])
    cli.main()
    return capsys.readouterr()


def test_cli_disa_aktar_yol_ipucu_json_artimli_ve_sahip_kapisi(web, monkeypatch, capsys, tmp_path):
    _, a = web
    kid = ekle(a, kt=1)
    out = _cli(monkeypatch, capsys, a, 'disa-aktar', '--durum', 'hepsi', '--sql', 'mysql')
    satirlar = out.out.strip().splitlines()
    yol = Path(satirlar[0])
    assert yol.is_file() and yol.parent == va.disa_dizini(a) and va.AD_RX.match(yol.name)
    assert satirlar[1].startswith('VERI_AKTARIMI_TAMAM: 1 kayıt, 0 yorum') and '--sonra "' in satirlar[1]
    assert satirlar[2] == 'Yükleme: unzip %s && mysql --default-character-set=utf8mb4 -u KULLANICI -p VERITABANI < veritabani-mysql.sql' % yol.name
    assert 'veritabani-mysql.sql' in zipfile.ZipFile(yol).namelist()
    assert sql(a, "SELECT kaynak,kim FROM veri_aktarimlari ORDER BY id DESC LIMIT 1")[0] == {'kaynak': 'cli', 'kim': 'sunucu-cli'}
    # --json + --cikti + --son-aktarimdan (değişiklik yok → 0 kayıt)
    out = _cli(monkeypatch, capsys, a, 'disa-aktar', '--son-aktarimdan', '--json', '--cikti', str(tmp_path))
    j = json.loads(out.out)
    assert j['kayit'] == 0 and Path(j['kopya']).is_file() and Path(j['kopya']).parent == tmp_path and j['suzgec']['sonra']
    sql(a, 'UPDATE kayitlar SET personel=?,guncelleme=? WHERE id=?', 'X', db.simdi(), kid)
    j = json.loads(_cli(monkeypatch, capsys, a, 'disa-aktar', '--son-aktarimdan', '--json').out)
    assert j['kayit'] == 1
    t = _cli(monkeypatch, capsys, a, 'disa-aktar', '--tahmin', '--gorseller').out
    assert t.startswith('Tahmin: yaklaşık 1 kayıt, 0 görsel')
    # sahip kapısı: süperadmin adına aktarım yok
    with pytest.raises(SystemExit, match='yalnız sahibe açık'):
        _cli(monkeypatch, capsys, a, 'disa-aktar', '--kim', 'testadmin')
    kullanicilar.guncelle(a, 'testadmin', yetki='sahip')
    _cli(monkeypatch, capsys, a, 'disa-aktar', '--kim', 'testadmin')
    with pytest.raises(SystemExit, match='Hata: Başlangıç tarihi'):
        _cli(monkeypatch, capsys, a, 'disa-aktar', '--baslangic', '01.11.2026')


# =============================================================== E5 — API

def test_kayitlar_ucunda_guncelleme_ve_surum(web):
    c, a = web
    kid = ekle(a, kt=1, surum=4, guncelleme='2026-11-20 15:10:00')
    k = api_anahtari(a)
    x = c.get('/api/v1/kayitlar', headers=B(k)).get_json()['kayitlar'][0]
    assert x['id'] == kid and x['guncelleme'] == '2026-11-20 15:10:00' and x['surum'] == 4


def _ac(imlec):
    return base64.urlsafe_b64decode(imlec + '=' * (-len(imlec) % 4)).decode()


def test_degisiklikler_imlec_tombstone_ve_eszamanli_duzenlemede_bosluk_yok(web, monkeypatch):
    c, a = web
    k = api_anahtari(a, yalniz_onayli=False)
    ids = [ekle(a, guncelleme=g, personel='p%d' % i) for i, g in enumerate(
        ['2026-11-01 10:00:00', '2026-11-01 10:00:00', '2026-11-01 10:00:00', '2026-11-02 09:00:00', '2026-11-03 08:00:00'])]
    yerel = {}

    def cek(imlec, limit=2):
        r = c.get('/api/v1/degisiklikler', query_string={'sonra': imlec, 'limit': limit}, headers=B(k))
        assert r.status_code == 200, r.data
        d = r.get_json()
        for x in d['eklenen_guncellenen']:
            assert {'guncelleme', 'surum', 'silindi', 'gorsel2', 'ek_not', 'cevaplar_json'} <= set(x)
            yerel[x['id']] = ('var', x['surum'], x['personel'])
        for x in d['silinenler']:
            yerel[x['id']] = ('silindi', x['surum'], None)
        return d
    d = cek('')
    assert [x['id'] for x in d['eklenen_guncellenen']] == ids[:2] and d['devam'] is True
    assert _ac(d['sonraki_imlec']) == '2026-11-01 10:00:00|%d' % ids[1]
    imlec = d['sonraki_imlec']
    # sayfalar arasında: okunmuş kaydı düzenle, okunmamışı sil, yeni kayıt ekle (şimdiki saatle)
    sql(a, 'UPDATE kayitlar SET personel=?,surum=surum+1,guncelleme=? WHERE id=?', 'duzenlendi', db.simdi(), ids[0])
    sql(a, 'UPDATE kayitlar SET silindi=1,silme_zamani=?,surum=surum+1,guncelleme=? WHERE id=?', db.simdi(), db.simdi(), ids[3])
    yeni = ekle(a, guncelleme=db.simdi(), personel='yeni')
    while True:
        d = cek(imlec)
        imlec = d['sonraki_imlec']
        if not d['devam']:
            break
    # Gecikme penceresi: son DEGISIKLIK_GECIKME_SN saniyedeki yazımlar henüz verilmez (aynı saniyede geç biten yazım kaçmasın)
    assert ids[0] in yerel and yerel[ids[0]][2] == 'p0' and yeni not in yerel and d['gecikme_sn'] == api.DEGISIKLIK_GECIKME_SN
    assert d['devam'] is False and d['sonraki_imlec'] == imlec
    monkeypatch.setattr(api, 'DEGISIKLIK_GECIKME_SN', -60)  # zaman geçti
    while True:
        d = cek(imlec)
        imlec = d['sonraki_imlec']
        if not d['devam']:
            break
    sunucu = {r['id']: ('silindi' if r['silindi'] else 'var', r['surum'], None if r['silindi'] else r['personel'])
              for r in sql(a, 'SELECT id,silindi,surum,personel FROM kayitlar')}
    assert yerel == sunucu, 'dış kopya sunucuyla birebir aynı (atlanan ya da eski kalan yok)'
    assert yerel[ids[3]][0] == 'silindi'
    # boş sayfa imleci korur; bozuk imleç 400
    d = cek(imlec)
    assert d['adet'] == 0 and d['sonraki_imlec'] == imlec and d['devam'] is False
    assert c.get('/api/v1/degisiklikler?sonra=%%%%', headers=B(k)).status_code == 400
    assert c.get('/api/v1/degisiklikler?limit=501', headers=B(k)).status_code == 400
    assert c.get('/api/v1/degisiklikler').status_code == 401


def test_degisiklikler_yalniz_onayli_anahtar_kapsam_disi_ve_proje(web, monkeypatch):
    c, a = web
    monkeypatch.setattr(api, 'DEGISIKLIK_GECIKME_SN', -60)
    onayli = ekle(a, kt=1, kt_zaman=ESKI)
    hic_onaylanmamis = ekle(a, kt=0)
    kaldirilan = ekle(a, kt=0, kt_zaman='2026-01-06 10:00:00')
    pa = ekle(a, proje='PA', kt=1)
    k = api_anahtari(a, projeler=['OF'])  # yalnız onaylı (varsayılan), yalnız OF
    d = c.get('/api/v1/degisiklikler', headers=B(k)).get_json()
    assert [x['id'] for x in d['eklenen_guncellenen']] == [onayli]
    assert [x['id'] for x in d['kapsam_disi']] == [kaldirilan] and d['kapsam_disi'][0]['neden'] == 'onay_kaldirildi'
    tum = {x['id'] for x in d['eklenen_guncellenen']} | {x['id'] for x in d['kapsam_disi']} | {x['id'] for x in d['silinenler']}
    assert hic_onaylanmamis not in tum and pa not in tum
    assert c.get('/api/v1/degisiklikler?proje=PA', headers=B(k)).status_code == 403


def test_yorumlar_projeler_kategoriler_uclari(web):
    c, a = web
    k1 = ekle(a, kt=1); k2 = ekle(a, proje='PA', kt=1); sil = ekle(a, kt=1, silindi=1)
    con = db.baglan(a['DB'])
    y = [discussion.add(con, k1, 'testadmin', 'bir'), discussion.add(con, k2, 'testadmin', 'iki'), discussion.add(con, k1, 'testadmin', 'üç')]
    con.close()
    sql(a, "INSERT INTO yorumlar(kayit_id,kullanici,metin,zaman) VALUES(?,'x','silinmiş kayıt',?)", sil, db.simdi())
    k = api_anahtari(a, projeler=['OF'])
    d = c.get('/api/v1/yorumlar?limit=1', headers=B(k)).get_json()
    assert [x['id'] for x in d['yorumlar']] == [y[0]] and d['devam'] is True and d['sonraki_sonra_id'] == y[0]
    d = c.get('/api/v1/yorumlar?sonra_id=%d' % y[0], headers=B(k)).get_json()
    assert [x['metin'] for x in d['yorumlar']] == ['üç'] and d['devam'] is False
    assert set(d['yorumlar'][0]) == {'id', 'kayit_id', 'kullanici', 'tur', 'metin', 'zaman', 'yanit_id'}
    p = c.get('/api/v1/projeler', headers=B(k))
    assert [x['kod'] for x in p.get_json()['projeler']] == ['OF'] and p.headers['ETag'].startswith('W/"p')
    assert c.get('/api/v1/projeler', headers=dict(B(k), **{'If-None-Match': p.headers['ETag']})).status_code == 304
    kat = c.get('/api/v1/kategoriler', headers=B(k)).get_json()['kategoriler']
    assert kat and all(x['projeler'] == ['OF'] for x in kat) and {'kod', 'ad', 'mod', 'aktif', 'projeler'} == set(kat[0])
    tum = c.get('/api/v1/projeler', headers=B(api_anahtari(a, ad='Hepsi'))).get_json()['projeler']
    assert {'OF', 'PA'} <= {x['kod'] for x in tum}


def test_kayit_etag_surum_ve_yorumla_degisir_304(web):
    c, a = web
    kid = ekle(a, kt=1, surum=2)
    k = api_anahtari(a)
    r = c.get('/api/v1/kayit/%d' % kid, headers=B(k))
    etag = r.headers['ETag']
    # 2.5.1 (H): sonuna kategori başlığının kısa özeti eklenir (-b…), katalog adı değişince ETag de değişir
    assert r.status_code == 200 and etag.startswith('W/"k%d-s2-y0-b' % kid) and r.headers['Cache-Control'] == 'private, no-cache'
    r2 = c.get('/api/v1/kayit/%d' % kid, headers=dict(B(k), **{'If-None-Match': etag}))
    assert r2.status_code == 304 and r2.data == b'' and r2.headers['ETag'] == etag
    con = db.baglan(a['DB']); discussion.add(con, kid, 'testadmin', 'yorum'); con.close()
    r3 = c.get('/api/v1/kayit/%d' % kid, headers=dict(B(k), **{'If-None-Match': etag}))
    assert r3.status_code == 200 and r3.headers['ETag'].startswith('W/"k%d-s2-y1-b' % kid) and r3.get_json()['kayit']['yorumlar']
    sql(a, 'UPDATE kayitlar SET surum=surum+1 WHERE id=?', kid)
    assert c.get('/api/v1/kayit/%d' % kid, headers=dict(B(k), **{'If-None-Match': r3.headers['ETag']})).status_code == 200
    assert 'no-store' in c.get('/api/v1/ozet', headers=B(k)).headers['Cache-Control']


# =============================================================== 2.5.0-E düzeltmeleri (gözden geçirme bulguları)

# MySQL 8.0 / MariaDB / PostgreSQL ayrılmış kelimelerinden, bu paketteki sütun adlarıyla çakışabilecekler (MOD: MySQL'de ayrılmış).
AYRILMIS = {'mod', 'key', 'order', 'desc', 'group', 'select', 'from', 'where', 'table', 'user', 'range', 'rank', 'row', 'rows',
            'level', 'match', 'index', 'interval', 'div', 'read', 'release', 'condition'}


@pytest.mark.parametrize('dil', ['sqlite', 'mysql', 'postgresql'])
def test_sql_tanimlayicilar_her_dilde_tirnakli_mod_ayrilmis_kelime(dil):
    tirnak = '`' if dil == 'mysql' else '"'
    assert any(s == 'mod' for s, _, _ in va.KATEGORI_SUTUNLARI) and 'mod' in AYRILMIS
    for tablo, sutunlar, anahtar in va.SQL_TABLOLARI:
        ddl = va._sql_tablo(dil, tablo, sutunlar, anahtar)
        assert ddl.startswith('CREATE TABLE IF NOT EXISTS %s%s%s (' % (tirnak, tablo, tirnak)), ddl[:80]
        govde = [s for s in ddl.splitlines()[1:-1]]
        assert len(govde) == len(sutunlar)
        for satir, (ad, _, _) in zip(govde, sutunlar):
            assert satir.startswith('  %s%s%s ' % (tirnak, ad, tirnak)), satir
        akis = io.StringIO()
        va._sql_veri(akis, dil, tablo, sutunlar, anahtar, [{s: None for s, _, _ in sutunlar}])
        ifade = akis.getvalue()
        for ad, _, _ in sutunlar:
            # sütun adı hiçbir yerde tırnaksız geçmez (ör. "mod=VALUES(mod)")
            assert not re.search(r'(?<![`"\w])%s(?![`"\w])' % re.escape(ad), ifade.split(' VALUES\n')[0].split('(', 1)[1]), (dil, ad)
    akis = io.StringIO()
    va._sql_veri(akis, 'mysql', 'kp_kategoriler', va.KATEGORI_SUTUNLARI, 'kod', [{s: 'x' for s, _, _ in va.KATEGORI_SUTUNLARI}])
    if dil == 'mysql':
        assert '`mod`=VALUES(`mod`)' in akis.getvalue() and ' mod=' not in akis.getvalue()


@pytest.mark.parametrize('dil', ['mysql', 'postgresql'])
def test_sql_kisa_metin_sinirli_degil_yalniz_anahtarlar_varchar(dil):
    for tablo, sutunlar, anahtar in va.SQL_TABLOLARI:
        for satir, (ad, tur, _) in zip(va._sql_tablo(dil, tablo, sutunlar, anahtar).splitlines()[1:-1], sutunlar):
            if 'VARCHAR' in satir:
                assert ad == anahtar and 'PRIMARY KEY' in satir, (tablo, satir)
    assert 'VARCHAR' not in va.SQL_TURLERI[dil]['kod']


def test_zip_artimli_imlec_geri_payli_gec_biten_yazim_kacmaz(web):
    _, a = web
    ekle(a)
    an = datetime.now().replace(microsecond=0)
    ilk = paket_an(a, an)
    imlec = ilk['imlec']['sonraki_sonra']
    assert imlec == (an - timedelta(seconds=va.ARTIMLI_GERI_PAY_SN)).strftime('%Y-%m-%d %H:%M:%S') and va.ARTIMLI_GERI_PAY_SN >= 5
    # yazıcı guncelleme'yi paketten 1 sn önce damgaladı ama anlık kopyadan SONRA bitirdi
    gec = ekle(a, guncelleme=(an - timedelta(seconds=1)).strftime('%Y-%m-%d %H:%M:%S'))
    ikinci = paket(a, sonra=imlec)
    assert gec in {x['id'] for x in jsonl(zip_oku(ikinci['yol'])[0]['kayitlar.jsonl'])}
    d = zip_oku(ilk['yol'])[0]
    assert json.loads(d['manifest.json'])['imlec']['sonraki_sonra'] == imlec and imlec in d['README_VERI.md'].decode()


def paket_an(a, an, **kw):
    from app import panel
    return va.aktar(a, suz(**kw), cozucu=panel.COZUCU, simdi=an)


def test_artimli_onayli_onayi_kaldirilan_ve_sonradan_onaylananin_eski_yorumlari_gelir(web):
    _, a = web
    onayli = ekle(a, kt=1, kt_zaman=ESKI)
    bekleyen = ekle(a, kt=0)
    c = db.baglan(a['DB'])
    eski_yorum = discussion.add(c, bekleyen, 'testadmin', 'onaydan önce soru'); c.close()
    sql(a, 'UPDATE yorumlar SET zaman=? WHERE id=?', ESKI, eski_yorum)
    sql(a, 'UPDATE kayitlar SET guncelleme=? WHERE id IN (?,?)', ESKI, onayli, bekleyen)
    ilk = paket(a, durum='onayli')
    assert {x['id'] for x in jsonl(zip_oku(ilk['yol'])[0]['kayitlar.jsonl'])} == {onayli}
    assert ilk['imlec']['sonraki_sonra'] is None, 'yalnız onaylı paket eşitleme noktası değildir'
    imlec = paket(a)['imlec']['sonraki_sonra']  # eşitleme noktası: süzgeçsiz paket
    sql(a, 'UPDATE kayitlar SET kt=0,kt_zaman=?,surum=surum+1,guncelleme=? WHERE id=?', db.simdi(), db.simdi(), onayli)
    sql(a, 'UPDATE kayitlar SET kt=1,kt_zaman=?,surum=surum+1,guncelleme=? WHERE id=?', db.simdi(), db.simdi(), bekleyen)
    d = zip_oku(paket(a, durum='onayli', sonra=imlec)['yol'])[0]
    kayit = {x['id']: x for x in jsonl(d['kayitlar.jsonl'])}
    assert set(kayit) == {onayli, bekleyen}, 'onayı kaldırılan da gelir; hedef onayli=0 görüp karar verir'
    assert kayit[onayli]['onayli'] == 0 and kayit[onayli]['durum'] == 'bekliyor' and kayit[bekleyen]['onayli'] == 1
    assert [y['id'] for y in jsonl(d['yorumlar.jsonl'])] == [eski_yorum], 'pakete giren kaydın bütün yorumları'
    assert 'onay' in d['README_VERI.md'].decode() and 'durum süzgeci' in d['README_VERI.md'].decode()


def test_degisiklikler_kayitla_birlikte_butun_yorumlari_verir_onaydan_once_yazilan_kaybolmaz(web, monkeypatch):
    c, a = web
    monkeypatch.setattr(api, 'DEGISIKLIK_GECIKME_SN', -60)
    kid = ekle(a, kt=0); diger = ekle(a, kt=1)
    con = db.baglan(a['DB'])
    y1 = discussion.add(con, kid, 'testadmin', 'onaydan önce'); y2 = discussion.add(con, diger, 'testadmin', 'onaylıda'); con.close()
    k = api_anahtari(a)  # yalnız onaylı
    d = c.get('/api/v1/degisiklikler', headers=B(k)).get_json()
    assert [x['id'] for x in d['eklenen_guncellenen']] == [diger]
    assert [y['id'] for y in d['eklenen_guncellenen'][0]['yorumlar']] == [y2]
    imlec = d['sonraki_imlec']
    sonra = (datetime.now() + timedelta(seconds=2)).strftime('%Y-%m-%d %H:%M:%S')  # onay, ilk çekimden sonraki bir saniyede
    sql(a, 'UPDATE kayitlar SET kt=1,kt_zaman=?,surum=surum+1,guncelleme=? WHERE id=?', sonra, sonra, kid)
    assert c.get('/api/v1/yorumlar', query_string={'sonra_id': y2}, headers=B(k)).get_json()['yorumlar'] == [], \
        '/yorumlar id imleci y1i çoktan geçti (bu yüzden yorumlar kayıtla birlikte verilir)'
    d = c.get('/api/v1/degisiklikler', query_string={'sonra': imlec}, headers=B(k)).get_json()
    x = d['eklenen_guncellenen'][0]
    assert x['id'] == kid and [y['id'] for y in x['yorumlar']] == [y1]
    assert set(x['yorumlar'][0]) == {'id', 'kayit_id', 'kullanici', 'tur', 'metin', 'zaman', 'yanit_id'}


def test_gorsel_ucu_no_store_kalir_etagli_json_no_cache(web):
    c, a = web
    yol = Path(a['GORSEL_KLASOR']) / 'e-cc.png'; Image.new('RGB', (8, 8), (0, 0, 255)).save(yol, 'PNG')
    kid = ekle(a, kt=1, gorsel_dosya=str(yol))
    k = api_anahtari(a, gorsel_izni=True)
    r = c.get('/api/v1/gorsel/%d' % kid, headers=B(k))
    assert r.status_code == 200 and r.headers.get('ETag') and 'no-store' in r.headers['Cache-Control'], r.headers['Cache-Control']
    assert c.get('/api/v1/kayit/%d' % kid, headers=B(k)).headers['Cache-Control'] == 'private, no-cache'


def test_sayfa_artimli_alani_bos_gelir_son_imlec_dugmeyle(web):
    c, a = web
    ekle(a)
    sahip_ol(c, a)
    paket(a)
    sql(a, "INSERT INTO veri_aktarimlari(baslangic,bitis,durum,kim,imlec,kayit_sayisi) VALUES(?,?,'tamam','testadmin','2026-11-20 10:00:00',1)",
        db.simdi(), db.simdi())
    html = c.get('/yonetim/veri-aktarimi').data.decode()
    alan = re.search(r'<input[^>]*id="va-sonra"[^>]*>', html).group(0)
    assert 'value=""' in alan or 'value=' not in alan, alan
    assert 'data-imlec="2026-11-20 10:00:00"' in html and 'Yalnız son aktarımdan beri değişenler' in html
    assert "querySelectorAll('form[data-onay]')" not in html, 'onay penceresi panel.js tarafından bir kez açılır'
    assert '.va-tablo td::before' in html


# =============================================================== Eşitleme noktası: süzgeçli tek seferlik paket imleci ilerletmez

def _paket_idleri(yol):
    return {x['id'] for x in jsonl(zip_oku(yol)[0]['kayitlar.jsonl'])}


def _is(a, kim='sunucu-cli', kaynak='cli', **kw):
    f = suz(**kw)
    c = db.baglan(a['DB'])
    try:
        is_id = va.is_baslat(c, f, kim, kaynak)
    finally:
        c.close()
    va.is_calistir(a, is_id, f, kim)
    return is_id


def test_suzgecli_tek_seferlik_aktarim_esitleme_imlecini_ilerletmez(web, monkeypatch, capsys):
    _, a = web
    ekle(a)
    ilk = _is(a, durum='hepsi')  # eşitleme: tam paket
    geri = (datetime.now() - timedelta(hours=3)).strftime('%Y-%m-%d %H:%M:%S')
    sql(a, 'UPDATE veri_aktarimlari SET imlec=? WHERE id=?', geri, ilk)  # aradan zaman geçmiş gibi
    kid = ekle(a, proje='PA', kt=0, guncelleme=(datetime.now() - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S'))
    _is(a, kim='testadmin', kaynak='panel', durum='onayli', projeler='OF')  # sahibin tek seferlik süzgeçli paketi
    j = json.loads(_cli(monkeypatch, capsys, a, 'disa-aktar', '--son-aktarimdan', '--json').out)
    assert j['suzgec']['sonra'] == geri, 'imleç süzgeçli işten değil, son eşitleme noktasından alınır'
    assert kid in _paket_idleri(j['yol']), 'iki eşitleme arasında değişen PA kaydı hedefe hiç gitmezdi'


def test_esitleme_noktasi_yalniz_suzgecsiz_iste_imlec_saklanir(web):
    _, a = web
    ekle(a, kt=1)
    imlec = lambda i: sql(a, 'SELECT imlec FROM veri_aktarimlari WHERE id=?', i)[0]['imlec']  # noqa: E731
    assert imlec(_is(a, durum='hepsi'))
    assert imlec(_is(a, durum='onayli')) is None
    assert imlec(_is(a, projeler='OF')) is None
    assert imlec(_is(a, baslangic='2026-01-01')) is None
    assert imlec(_is(a, bitis='2026-12-31')) is None
    assert imlec(_is(a, durum='onayli', sonra='2026-01-01 00:00:00')), 'artımlıda durum uygulanmaz: eşitleme noktasıdır'
    assert imlec(_is(a, sonra='2026-01-01 00:00:00', projeler='OF')) is None
    assert va.esitleme_noktasi_mi(suz(durum='hepsi', gorseller=True, sql='mysql'))
    assert not va.esitleme_noktasi_mi(suz(durum='bekleyen'))


def test_cli_son_aktarimdan_suzgecle_ve_esitleme_noktasi_yokken_reddedilir(web, monkeypatch, capsys):
    _, a = web
    ekle(a)
    _is(a, durum='onayli')  # süzgeçli iş eşitleme noktası değildir
    with pytest.raises(SystemExit) as e:
        _cli(monkeypatch, capsys, a, 'disa-aktar', '--son-aktarimdan')
    assert str(e.value).startswith('Hata: ') and 'eşitleme noktası' in str(e.value) and '--durum hepsi' in str(e.value)
    _is(a, durum='hepsi')
    n = sql(a, 'SELECT COUNT(*) n FROM veri_aktarimlari')[0]['n']
    for ek in (['--proje', 'OF'], ['--baslangic', '2026-01-01'], ['--bitis', '2026-12-31']):
        with pytest.raises(SystemExit) as e:
            _cli(monkeypatch, capsys, a, 'disa-aktar', '--son-aktarimdan', *ek)
        assert str(e.value).startswith('Hata: ') and 'eşitleme noktası' in str(e.value), str(e.value)
    assert sql(a, 'SELECT COUNT(*) n FROM veri_aktarimlari')[0]['n'] == n, 'reddedilen komut iş açmaz'
    j = json.loads(_cli(monkeypatch, capsys, a, 'disa-aktar', '--son-aktarimdan', '--durum', 'onayli', '--json').out)
    assert j['suzgec']['sonra']


def test_sayfa_son_imlec_esitleme_noktasindan_suzgecli_is_isaretli_durum_kilitli(web):
    c, a = web
    sahip_ol(c, a)
    html = c.get('/yonetim/veri-aktarimi').data.decode()
    assert 'data-imlec=' not in html, 'eşitleme noktası yokken düğme çıkmaz'
    hepsi = json.dumps(suz(durum='hepsi'), sort_keys=True); onayli = json.dumps(suz(durum='onayli', projeler='OF'), sort_keys=True)
    sql(a, "INSERT INTO veri_aktarimlari(baslangic,bitis,durum,kim,kaynak,imlec,kayit_sayisi,parametreler_json) "
        "VALUES(?,?,'tamam','sunucu-cli','cli','2026-11-20 10:00:00',1,?)", db.simdi(), db.simdi(), hepsi)
    sql(a, "INSERT INTO veri_aktarimlari(baslangic,bitis,durum,kim,kaynak,imlec,kayit_sayisi,parametreler_json) "
        "VALUES(?,?,'tamam','testadmin','panel',NULL,1,?)", db.simdi(), db.simdi(), onayli)
    html = c.get('/yonetim/veri-aktarimi').data.decode()
    assert 'data-imlec="2026-11-20 10:00:00"' in html, 'son_imlec en yeni süzgeçli işten değil eşitleme noktasından gelir'
    assert 'eşitleme noktası değil' in html
    assert 'id="va-artimli-durum"' in html and 'Durum seçimi uygulanmaz' in html
    assert re.search(r"durumR\[i\]\.disabled\s*=\s*!!v", html), 'artımlı alan doluyken Durum seçenekleri kapalı'


def test_suzgecli_paket_readme_sonraki_sonra_onermez(web):
    _, a = web
    ekle(a)
    d = zip_oku(paket(a, projeler='OF')['yol'])[0]
    readme = d['README_VERI.md'].decode(); man = json.loads(d['manifest.json'])
    assert '--sonra "' not in readme and 'eşitleme noktası değil' in readme and '--durum hepsi' in readme
    assert man['imlec']['esitleme_noktasi'] is False and man['imlec']['sonraki_sonra'] is None
    d = zip_oku(paket(a)['yol'])[0]
    man = json.loads(d['manifest.json'])
    assert man['imlec']['esitleme_noktasi'] is True and ('--sonra "%s"' % man['imlec']['sonraki_sonra']) in d['README_VERI.md'].decode()
