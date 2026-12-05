# -*- coding: utf-8 -*-
"""2.5.0 (B ekibi) — düzeltme talepleri (talep) ve kaydı başka projeye taşıma.
Tarayıcı senaryosu tests/talep_tarayici.js (Node + Playwright yoksa tarayıcı testi atlanır)."""
import json
import os
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from app import api, api_anahtarlari as aa, db, kayit_islem, panel, talep
from test_web import web, seed, login, csrf  # noqa: F401  (ortak fixture/yardımcılar)
from test_bildirim_231 import account, insert, rows, logout

TARAYICI_BETIK = Path(__file__).with_name('talep_tarayici.js')
EKRAN_KLASOR = '/tmp/kanit-ekran/p250-B'
XHR = {'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'}
GYAZO = 'https://gyazo.com/' + 'a' * 32


def post(c, url, **data):
    data.setdefault('csrf', csrf(c))
    return c.post(url, data=data, headers=XHR)


def kayit(a, kid):
    return rows(a, 'SELECT * FROM kayitlar WHERE id=?', kid)[0]


def ac(c, kid, tur, **alan):
    alan.setdefault('sebep', 'Yanlış girilmiş.')
    return post(c, '/kayit/%d/talep' % kid, tur=tur, **alan)


def talep_satiri(a, tid):
    return rows(a, 'SELECT * FROM talepler WHERE id=?', tid)[0]


def kategori_bagini_kapat(a, proje, kod):
    c = db.baglan(a['DB'])
    with db.transaction(c):
        c.execute('UPDATE proje_kategorileri SET aktif=0 WHERE proje_code=? AND kategori_code=?', (proje, kod))
    c.close()


def tg_kayit(a, **cols):
    cols.setdefault('anahtar', 'tg:77:5001:%d' % (len(rows(a, 'SELECT id FROM kayitlar')) + 10))
    cols.setdefault('ekleyen_id', '5001'); cols.setdefault('chat_id', '5001'); cols.setdefault('tarih', db.simdi())
    cols.setdefault('kategori', 'HGST'); cols.setdefault('kategori_code', 'hgst'); cols.setdefault('kategori_mode', 'tek_uye')
    return insert(a, **cols)


# =============================================================== şema
def test_sema_bayragi_ve_tekil_acik_dizini(web):
    c, a = web
    con = db.baglan(a['DB'])
    try:
        assert db.ayar_al(con, 'core_schema_250_talep') == '1'
        sutunlar = {r['name'] for r in con.execute('PRAGMA table_info(talepler)')}
        assert {'id', 'kayit_id', 'tur', 'istenen_json', 'sebep', 'acan', 'acilis', 'durum', 'cozen', 'cozum_zamani',
                'cozum_notu', 'surum'} <= sutunlar
        dizinler = {r['name'] for r in con.execute("SELECT name FROM sqlite_master WHERE type='index' AND tbl_name='talepler'")}
        assert {'ix_talep_durum', 'ix_talep_kayit', 'ix_talep_acan', 'ux_talep_acik'} <= dizinler
    finally:
        con.close()


def test_canli_veritabani_bayraksiz_ise_gecis_tabloyu_kurar(web):
    c, a = web
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute('DROP TABLE talepler')
        con.execute("DELETE FROM ayarlar WHERE anahtar='core_schema_250_talep'")
    con.close()
    con = db.baglan(a['DB'])
    try:
        assert con.execute("SELECT 1 FROM sqlite_master WHERE name='talepler'").fetchone()
        assert db.ayar_al(con, 'core_schema_250_talep') == '1'
    finally:
        con.close()


# =============================================================== taşıma
def test_tasima_numara_anahtar_tarih_onay_ve_gorsel_korunur(web):
    c, a = web
    kid = seed(a)  # mutlak yol (eski kayıt biçimi) gorsel_dosya'da
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE kayitlar SET kt=1,kt_kim='lider',kt_zaman='2026-11-01 10:00:00',tarih='2026-11-01 09:00:00',"
                    "ilk_gorulme='2026-11-01 09:00:00' WHERE id=?", (kid,))
    con.close()
    once = kayit(a, kid)
    login(c)
    r = post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA', sebep='Yanlış proje', surum=str(once['surum']))
    assert r.status_code == 200 and r.json['ok'], r.data
    sonra = kayit(a, kid)
    for alan in ('id', 'anahtar', 'tarih', 'ilk_gorulme', 'kt', 'kt_kim', 'kt_zaman', 'gorsel_dosya', 'link'):
        assert sonra[alan] == once[alan], alan
    assert sonra['proje'] == 'PA' and sonra['surum'] == once['surum'] + 1
    assert sonra['kategori'] == 'HGST' and sonra['kategori_code'] == 'hgst' and sonra['kategori_mode'] == 'tek_uye'
    assert c.get('/gorsel/%d' % kid).status_code == 200 and c.get('/kucuk/%d' % kid).status_code == 200
    d = c.get('/kayit/%d' % kid).json
    assert d['proje'] == 'PA' and d['gorsel_var']
    den = rows(a, "SELECT * FROM denetim WHERE islem='proje_tasi'")
    assert len(den) == 1 and json.loads(den[0]['eski'])['proje'] == 'OF' and json.loads(den[0]['yeni'])['proje'] == 'PA'
    assert den[0]['anahtar'] == once['anahtar'] and den[0]['aciklama'] == 'Yanlış proje' and den[0]['hedef_id'] == str(kid)
    # sürüm denetimi: eski sürümle ikinci taşıma 409
    assert post(c, '/kayit/%d/tasi' % kid, hedef_proje='OF', surum=str(once['surum'])).status_code == 409


def test_tasima_eski_onedrive_gorselini_sabitler(web):
    """<kök>/<PROJE>/<ad> düzeninden bulunan eski görsel taşımadan sonra da aynı dosyayı gösterir (hedef projedeki aynı adlı
    dosyaya kaymaz)."""
    c, a = web
    for proje, renk in (('OF', (255, 0, 0)), ('PA', (0, 0, 255))):
        Path(a['GORSEL_KLASOR'], proje).mkdir()
        Image.new('RGB', (8, 8), renk).save(Path(a['GORSEL_KLASOR'], proje, 'kanit.png'))
    kid = insert(a, link='https://x.sharepoint.com/personal/onedrive.aspx?id=/a/b/kanit.png', link_turu='onedrive', kategori='HGST', tarih=db.simdi())
    yol_once, _ = panel.COZUCU.yerel_dosya(kayit(a, kid))
    assert yol_once and yol_once.endswith(os.path.join('OF', 'kanit.png'))
    login(c)
    assert post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA').json['ok']
    sonra = kayit(a, kid)
    assert sonra['gorsel_dosya'] == yol_once
    yol_sonra, _ = panel.COZUCU.yerel_dosya(sonra)
    assert yol_sonra == yol_once
    assert c.get('/gorsel/%d' % kid).status_code == 200


def test_tasima_hedef_onaycilarina_bildirir_eskileri_kapatir(web):
    c, a = web
    account(a, 'ofadmin', 'OF:oku,kt'); account(a, 'paadmin', 'PA:oku,kt')
    kid = tg_kayit(a)
    con = db.baglan(a['DB'])
    with db.transaction(con):
        db.bildirim_uret(con, kid)
        con.execute("INSERT INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES('ofadmin',?,'OF',?,'hatirlatma','sistem','x',?)",
                    (kid, 'hatirlatma:%d:x' % kid, db.simdi()))
    con.close()
    assert {r['kullanici_adi'] for r in rows(a, 'SELECT kullanici_adi FROM bildirimler WHERE kayit_id=? AND okundu=0', kid)} == {'ofadmin', 'testadmin'}
    login(c)
    r = post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA')
    assert r.json['ok'] and r.json['telegram'] is True
    acik = {r['kullanici_adi'] for r in rows(a, 'SELECT kullanici_adi FROM bildirimler WHERE kayit_id=? AND okundu=0', kid)}
    assert acik == {'paadmin', 'testadmin'}
    assert rows(a, "SELECT okundu FROM mesaj_bildirimleri WHERE tur='hatirlatma' AND kayit_id=?", kid)[0]['okundu'] == 1
    logout(c); login(c, 'paadmin')
    assert c.get('/bildirim.json').json['okunmamis'] == 1
    logout(c); login(c, 'ofadmin')
    assert c.get('/bildirim.json').json['okunmamis'] == 0
    assert c.get('/kayit/%d' % kid).status_code == 403
    giden = rows(a, "SELECT * FROM bot_giden WHERE tur='tasima'")
    assert len(giden) == 1 and giden[0]['chat_id'] == '5001' and 'OF projesinden PA projesine' in giden[0]['metin']


def test_onayli_kayit_tasininca_bildirim_uretilmez_ve_telegram_istege_bagli(web):
    c, a = web
    account(a, 'paadmin', 'PA:oku,kt')
    kid = tg_kayit(a, kt=1)
    login(c)
    r = post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA', telegram='0')
    assert r.json['ok'] and r.json['telegram'] is False
    assert rows(a, 'SELECT * FROM bildirimler WHERE kayit_id=?', kid) == []
    assert rows(a, "SELECT * FROM sqlite_master WHERE name='bot_giden'") == [] or rows(a, "SELECT * FROM bot_giden WHERE tur='tasima'") == []


def test_gecersiz_kategori_ve_proje_reddedilir(web):
    c, a = web
    kid = tg_kayit(a)
    kategori_bagini_kapat(a, 'PA', 'hgst')
    login(c)
    r = post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA')
    assert r.status_code == 400 and 'PA projesinde tanımlı değil' in r.json['hata']
    r = post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA', hedef_kategori='hgst')
    assert r.status_code == 400 and 'kataloğunda yok' in r.json['hata']
    assert post(c, '/kayit/%d/tasi' % kid, hedef_proje='YOK').status_code == 400
    assert post(c, '/kayit/%d/tasi' % kid, hedef_proje='OF').status_code == 400   # aynı proje
    assert kayit(a, kid)['proje'] == 'OF'
    r = post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA', hedef_kategori='dds')
    assert r.json['ok']
    k = kayit(a, kid)
    assert (k['proje'], k['kategori'], k['kategori_code'], k['kategori_mode']) == ('PA', 'DDS', 'dds', 'sessiz_tip')


def test_dogrudan_tasima_yalniz_yonetici_katmani(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt,duzenle,sil;PA:oku,kt,duzenle,sil')
    kid = tg_kayit(a)
    login(c, 'lider')
    assert post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA').status_code == 403
    assert kayit(a, kid)['proje'] == 'OF'
    assert c.get('/kayit/%d' % kid).json['tasima_olur'] is False


def test_kategori_duzenlemesi_kodu_ve_modu_da_yazar(web):
    """Hata düzeltmesi: panel 'Düzenle' ile kategori değişince kategori_code / kategori_mode eski kalıyordu."""
    c, a = web
    kid = tg_kayit(a)
    login(c)
    assert post(c, '/kayit/%d/duzenle' % kid, kategori='DDS').json['ok']
    k = kayit(a, kid)
    assert (k['kategori'], k['kategori_code'], k['kategori_mode']) == ('DDS', 'dds', 'sessiz_tip')


# =============================================================== talep açma / yetki
def test_talep_acma_yetki_matrisi(web):
    c, a = web
    account(a, 'okur', 'OF:oku'); account(a, 'lider', 'OF:oku,kt'); account(a, 'duzen', 'OF:oku,duzenle')
    account(a, 'silici', 'OF:oku,sil'); account(a, 'pa', 'PA:oku,kt')
    kid = tg_kayit(a, kt=1)
    beklenen = {'okur': 403, 'pa': 403, 'lider': 200, 'duzen': 200, 'silici': 200}
    for ad, kod in beklenen.items():
        login(c, ad)
        d = c.get('/kayit/%d' % kid)
        if ad == 'pa':
            assert d.status_code == 403
        else:
            assert d.json['talep_olur'] is (kod == 200), ad
        r = ac(c, kid, 'diger', sebep='Not %s' % ad)
        assert r.status_code == kod, (ad, r.data)
        if kod == 200:
            tid = r.json['talep']
            assert post(c, '/talep/%d/geri-cek' % tid).json['ok']
        logout(c)


def test_her_tur_icin_bir_acik_talep_409(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider')
    r1 = ac(c, kid, 'proje_tasi', hedef_proje='PA')
    assert r1.status_code == 200
    r2 = ac(c, kid, 'proje_tasi', hedef_proje='HI')
    assert r2.status_code == 409 and 'zaten var' in r2.json['hata']
    assert ac(c, kid, 'kategori', kategori_code='dds').status_code == 200   # başka tür açılabilir
    assert post(c, '/talep/%d/geri-cek' % r1.json['talep']).json['ok']
    assert ac(c, kid, 'proje_tasi', hedef_proje='HI').status_code == 200      # geri çekilince yeniden açılır
    # açıklama zorunlu, geçersiz tür ve geçersiz hedef
    assert ac(c, kid, 'sil', sebep='').status_code == 400
    assert ac(c, kid, 'yok').status_code == 400
    assert ac(c, kid, 'bilgi').status_code == 400


def test_geri_cekme_yalniz_acan(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt'); account(a, 'lider2', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'sil').json['talep']; logout(c)
    login(c, 'lider2')
    assert post(c, '/talep/%d/geri-cek' % tid).status_code == 403
    logout(c); login(c, 'lider')
    assert post(c, '/talep/%d/geri-cek' % tid).json['ok']
    assert post(c, '/talep/%d/geri-cek' % tid).status_code == 409
    assert talep_satiri(a, tid)['durum'] == 'geri_cekildi'


# =============================================================== çözüm
def _ac_ve_coz(c, a, kid, tur, acan='lider', cozum=None, **alan):
    login(c, acan)
    r = ac(c, kid, tur, **alan)
    assert r.status_code == 200, r.data
    tid = r.json['talep']
    logout(c); login(c)
    r = post(c, '/talep/%d/uygula' % tid, surum=str(kayit(a, kid)['surum']), **(cozum or {}))
    assert r.status_code == 200, r.data
    return tid


def test_her_talep_turu_dogru_uygulanir(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt,duzenle,sil')
    # proje_tasi
    k1 = tg_kayit(a)
    t1 = _ac_ve_coz(c, a, k1, 'proje_tasi', hedef_proje='PA', hedef_kategori='dds')
    assert (kayit(a, k1)['proje'], kayit(a, k1)['kategori_code']) == ('PA', 'dds')
    assert talep_satiri(a, t1)['durum'] == 'yapildi' and json.loads(talep_satiri(a, t1)['uygulanan_json'])['proje'] == 'PA'
    logout(c)
    # kategori
    k2 = tg_kayit(a)
    _ac_ve_coz(c, a, k2, 'kategori', kategori_code='ddt')
    k = kayit(a, k2)
    assert (k['kategori'], k['kategori_code'], k['kategori_mode']) == ('DDT', 'ddt', 'sessiz_tip')
    logout(c)
    # bilgi (çözen değeri formda değiştirebilir)
    k3 = tg_kayit(a, uye_id='111', personel='P1')
    _ac_ve_coz(c, a, k3, 'bilgi', alan_uye_id='1', uye_id='222', cozum={'uye_id': '333'})
    assert (kayit(a, k3)['uye_id'], kayit(a, k3)['personel']) == ('333', 'P1')
    logout(c)
    # mukerrer
    asil = tg_kayit(a)
    k4 = tg_kayit(a)
    _ac_ve_coz(c, a, k4, 'mukerrer', asil_kayit_id=str(asil))
    assert kayit(a, k4)['silindi'] == 1 and kayit(a, asil)['silindi'] == 0
    assert 'mükerrer' in rows(a, "SELECT aciklama FROM denetim WHERE islem='sil' ORDER BY id DESC LIMIT 1")[0]['aciklama']
    logout(c)
    # gorsel
    k5 = seed(a, key='tg:9:9:9')
    _ac_ve_coz(c, a, k5, 'gorsel', yeni_link=GYAZO)
    k = kayit(a, k5)
    assert k['link'] == GYAZO and k['link_turu'] == 'gyazo' and k['gorsel_dosya'] is None
    logout(c)
    # sil
    k6 = tg_kayit(a)
    _ac_ve_coz(c, a, k6, 'sil', sebep='Tamamen yanlış')
    assert kayit(a, k6)['silindi'] == 1
    logout(c)
    # diger: Uygula değil Yapıldı
    k7 = tg_kayit(a)
    login(c, 'lider'); t7 = ac(c, k7, 'diger', sebep='Ek not düzeltilsin').json['talep']; logout(c); login(c)
    assert post(c, '/talep/%d/uygula' % t7).status_code == 400
    assert post(c, '/talep/%d/yapildi' % t7, **{'not': 'Elle düzeltildi'}).json['ok']
    assert talep_satiri(a, t7)['durum'] == 'yapildi' and talep_satiri(a, t7)['cozum_notu'] == 'Elle düzeltildi'


def test_gecersiz_gorsel_baglantisi_ve_mukerrer_hedefi_reddedilir(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    pa = tg_kayit(a, proje='PA')
    login(c, 'lider')
    assert ac(c, kid, 'gorsel', yeni_link='http://evil.example/x.png').status_code == 400
    assert ac(c, kid, 'mukerrer', asil_kayit_id=str(kid)).status_code == 400
    r = ac(c, kid, 'mukerrer', asil_kayit_id=str(pa))   # okuma yetkisi olmayan projedeki kayıt: varlığı da söylenmez
    assert r.status_code == 400 and 'bulunamadı ya da görme yetkiniz yok' in r.json['hata']


def test_cift_cozum_409_ve_reddet_not_ister(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'proje_tasi', hedef_proje='PA').json['talep']; t2 = ac(c, kid, 'sil').json['talep']; logout(c)
    login(c)
    assert post(c, '/talep/%d/uygula' % tid).json['ok']
    r = post(c, '/talep/%d/uygula' % tid)
    assert r.status_code == 409
    assert post(c, '/talep/%d/reddet' % tid, **{'not': 'x'}).status_code == 409
    assert kayit(a, kid)['proje'] == 'PA' and len(rows(a, "SELECT * FROM denetim WHERE islem='proje_tasi'")) == 1
    assert post(c, '/talep/%d/reddet' % t2).status_code == 400
    assert post(c, '/talep/%d/reddet' % t2, **{'not': 'Kayıt doğru'}).json['ok']
    assert talep_satiri(a, t2)['durum'] == 'reddedildi' and kayit(a, kid)['silindi'] == 0
    assert post(c, '/talep/%d/uygula' % t2).status_code == 409


def test_uygulama_kayit_surumu_degistiyse_409_ve_hicbir_sey_yazilmaz(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'proje_tasi', hedef_proje='PA').json['talep']; logout(c)
    login(c)
    eski = str(kayit(a, kid)['surum'])
    assert post(c, '/kayit/%d/duzenle' % kid, personel='YENI').json['ok']
    r = post(c, '/talep/%d/uygula' % tid, surum=eski)
    assert r.status_code == 409
    assert kayit(a, kid)['proje'] == 'OF' and talep_satiri(a, tid)['durum'] == 'acik'


def test_uygulama_hatasi_talebi_acik_birakir(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'proje_tasi', hedef_proje='PA').json['talep']; logout(c)
    kategori_bagini_kapat(a, 'PA', 'hgst')
    login(c)
    r = post(c, '/talep/%d/uygula' % tid)
    assert r.status_code == 400 and talep_satiri(a, tid)['durum'] == 'acik'
    assert post(c, '/talep/%d/uygula' % tid, hedef_kategori='dds').json['ok']


def test_proje_kullanicisi_cozemez(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt,duzenle,sil')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'sil').json['talep']
    for uc in ('uygula', 'reddet', 'yapildi'):
        assert post(c, '/talep/%d/%s' % (tid, uc), **{'not': 'x'}).status_code == 403, uc
    assert talep_satiri(a, tid)['durum'] == 'acik'
    sayfa = c.get('/talepler?sekme=acik').get_data(as_text=True)   # proje kullanıcısı yalnız kendi taleplerini görür
    assert 'data-talep-sekme="acik"' not in sayfa and 'Talep #%d' % tid in sayfa and 'talep_uygula' not in sayfa
    assert '/uygula' not in sayfa


def test_sahip_de_cozer(web):
    c, a = web
    account(a, 'sahip1', 'sahip'); account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'sil').json['talep']; logout(c)
    login(c, 'sahip1')
    assert post(c, '/talep/%d/uygula' % tid).json['ok']


# =============================================================== bildirimler
def test_acilis_bildirimi_yoneticilere_sonuc_bildirimi_acana(web):
    c, a = web
    account(a, 'sahip1', 'sahip'); account(a, 'lider', 'OF:oku,kt'); account(a, 'lider2', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'proje_tasi', hedef_proje='PA', sebep='PA olmalı').json['talep']; logout(c)
    acilis = rows(a, "SELECT kullanici_adi,olay,okundu FROM mesaj_bildirimleri WHERE tur='talep'")
    assert {r['kullanici_adi'] for r in acilis} == {'testadmin', 'sahip1'} and all(r['olay'] == 'talep:%d:acik' % tid for r in acilis)
    login(c)
    d = c.get('/bildirim.json').json
    assert d['talep_acik'] == 1
    n = [x for x in d['bildirimler'] if x['tur'] == 'talep'][0]
    assert n['url'].startswith('/talepler?sekme=acik') and n['url'].endswith('#talep-%d' % tid) and n['etiket'] == 'Düzeltme talebi'
    sayfa = c.get('/').get_data(as_text=True)
    assert 'data-talep-rozet' in sayfa and '<span data-talep-sayi>1</span>' in sayfa and 'Düzeltme talepleri' in sayfa
    # rozet ayrı bir üst menü bağlantısı değil; 'Yönetim' düğmesinde ve 'Düzeltme talepleri' satırında durur
    assert 'Talepler (' not in sayfa and 'talep-rozet-baglanti' not in sayfa
    yonetim = sayfa.split('data-acilir="yonetim-acilir"', 1)[1].split('</button>', 1)[0]
    assert 'data-talep-rozet' in yonetim and 'data-talep-sayi>1<' in yonetim
    assert 'Talep #%d · Kayıt #%d' % (tid, kid) in n['metin']
    assert post(c, '/talep/%d/uygula' % tid).json['ok']
    assert c.get('/bildirim.json').json['talep_acik'] == 0
    assert all(r['okundu'] == 1 for r in rows(a, "SELECT okundu FROM mesaj_bildirimleri WHERE olay=?", 'talep:%d:acik' % tid))
    logout(c)
    # açan kişi kayıt artık PA'da olsa (PA yetkisi yok) da sonucu görür; kayıt ayrıntısı verilmez
    login(c, 'lider')
    assert c.get('/kayit/%d' % kid).status_code == 403
    d = c.get('/bildirim.json').json
    assert d['talep_acik'] == 0
    sonuc = [x for x in d['bildirimler'] if x['tur'] == 'talep']
    assert len(sonuc) == 1 and 'uygulandı' in sonuc[0]['metin'] and sonuc[0]['personel'] == ''
    assert sonuc[0]['url'].startswith('/talepler?sekme=benim') and sonuc[0]['proje'] == 'OF'
    sayfa = c.get('/bildirimler').get_data(as_text=True)
    assert 'Talebiniz uygulandı' in sayfa
    assert 'data-talep-rozet' not in c.get('/').get_data(as_text=True)
    # okundu işaretlenebilir
    assert c.post('/bildirimler/okundu', json={'ids': [sonuc[0]['bildirim_id']]}, headers={'X-CSRF': csrf(c)}).json['degisen'] == 1
    assert c.get('/bildirim.json').json['okunmamis'] == 0
    benim = c.get('/talepler').get_data(as_text=True)
    assert 'Talep #%d' % tid in benim and 'Kayıt şu an sizin projelerinizde görünmüyor' in benim
    logout(c); login(c, 'lider2')
    assert [x for x in c.get('/bildirim.json').json['bildirimler'] if x['tur'] == 'talep'] == []


def test_red_bildirimi_notu_tasir(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'sil').json['talep']; logout(c)
    login(c); assert post(c, '/talep/%d/reddet' % tid, **{'not': 'Kanıt doğru görünüyor'}).json['ok']; logout(c)
    m = rows(a, "SELECT * FROM mesaj_bildirimleri WHERE olay=?", 'talep:%d:sonuc' % tid)
    assert len(m) == 1 and m[0]['kullanici_adi'] == 'lider' and 'reddedildi' in m[0]['metin'] and 'Kanıt doğru görünüyor' in m[0]['metin']


def test_talepler_formunda_telegram_kutusu_bos_ise_bildirim_gitmez(web):
    """Tarayıcı işaretsiz onay kutusunu forma hiç koymaz; alan yoksa Telegram notu kuyruğa girmemeli."""
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    k1, k2 = tg_kayit(a), tg_kayit(a)
    login(c, 'lider'); t1 = ac(c, k1, 'proje_tasi', hedef_proje='PA').json['talep']; t2 = ac(c, k2, 'proje_tasi', hedef_proje='PA').json['talep']; logout(c)
    login(c)
    tasima = "SELECT * FROM bot_giden WHERE tur='tasima'"
    r = c.post('/talep/%d/uygula' % t1, data=dict(csrf=csrf(c), surum=str(kayit(a, k1)['surum']), hedef_proje='PA', hedef_kategori=''))
    assert r.status_code == 303 and kayit(a, k1)['proje'] == 'PA'
    assert rows(a, "SELECT * FROM sqlite_master WHERE name='bot_giden'") == [] or rows(a, tasima) == []
    assert json.loads(talep_satiri(a, t1)['uygulanan_json'])['telegram'] is False
    # kutu işaretliyken (telegram=1) not gönderilir
    r = c.post('/talep/%d/uygula' % t2, data=dict(csrf=csrf(c), surum=str(kayit(a, k2)['surum']), hedef_proje='PA', hedef_kategori='', telegram='1'))
    assert r.status_code == 303 and len(rows(a, tasima)) == 1


def test_degistirilerek_uygulanan_talep_acana_gercek_sonucu_soyler(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt,duzenle')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'proje_tasi', hedef_proje='PA', sebep='PA olmalı').json['talep']; logout(c)
    login(c)
    assert post(c, '/talep/%d/uygula' % tid, surum=str(kayit(a, kid)['surum']), hedef_proje='HI').json['ok']
    assert kayit(a, kid)['proje'] == 'HI'
    m = rows(a, "SELECT metin FROM mesaj_bildirimleri WHERE olay=?", 'talep:%d:sonuc' % tid)[0]['metin']
    assert 'OF → HI' in m and 'değiştirilerek uygulandı' in m and 'Talep #%d' % tid in m, m
    t = talep.getir(db.baglan(a['DB']), tid)
    assert t['uygulanan_ozet'].startswith('OF → HI')
    assert 'Uygulanan (değiştirilerek):' in c.get('/talepler?sekme=sonuclanan').get_data(as_text=True)
    logout(c)
    # istenen gibi uygulanan talepte ek 'değiştirilerek' ibaresi yok; bilgi türünde değer değişirse görünür
    k2 = tg_kayit(a, uye_id='111')
    login(c, 'lider'); t2 = ac(c, k2, 'proje_tasi', hedef_proje='PA').json['talep']; t3 = ac(c, k2, 'bilgi', alan_uye_id='1', uye_id='222').json['talep']; logout(c)
    login(c)
    assert post(c, '/talep/%d/uygula' % t2, surum=str(kayit(a, k2)['surum'])).json['ok']
    assert post(c, '/talep/%d/uygula' % t3, surum=str(kayit(a, k2)['surum']), uye_id='333').json['ok']
    m2 = rows(a, "SELECT metin FROM mesaj_bildirimleri WHERE olay=?", 'talep:%d:sonuc' % t2)[0]['metin']
    m3 = rows(a, "SELECT metin FROM mesaj_bildirimleri WHERE olay=?", 'talep:%d:sonuc' % t3)[0]['metin']
    assert 'değiştirilerek' not in m2 and 'OF → PA' in m2
    assert 'Üye ID: 333' in m3 and 'değiştirilerek uygulandı' in m3
    logout(c)
    login(c, 'lider')
    d = c.get('/kayit/%d' % k2)
    assert d.status_code == 403  # kayıt PA'da; ayrıntı verilmez, sonuç bildirimi yine görünür


def test_talep_bildirim_satiri_kayit_tarihini_ve_onayini_vermez(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); ac(c, kid, 'diger', sebep='Not düzeltilsin').json['talep']; logout(c)
    login(c)
    n = [x for x in c.get('/bildirim.json').json['bildirimler'] if x['tur'] == 'talep'][0]
    assert n.get('tarih') in (None, '') and n.get('kt') in (None, '') and n.get('personel') in (None, '')
    sayfa = c.get('/bildirimler').get_data(as_text=True)
    assert 'Talebi aç' in sayfa


def test_kayit_penceresi_gecmis_ve_talepler(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); tid = ac(c, kid, 'kategori', kategori_code='dds').json['talep']
    d = c.get('/kayit/%d' % kid).json
    assert d['talep_olur'] and d['talep_yonetici'] is False and [t['id'] for t in d['talepler']] == [tid]
    assert d['talepler'][0]['benim'] and d['talepler'][0]['durum'] == 'acik' and 'DDS' in d['talepler'][0]['ozet']
    assert {t['kod'] for t in d['talep_turleri']} == set(talep.TURLER) and 'OF' not in [p['code'] for p in d['talep_projeler']]
    assert d['gecmis'] == [] and d['gecmis_olur'] is False  # 2.6.0 (R): proje kullanıcısında İşlem geçmişi yok
    logout(c); login(c)
    assert any(h['islem'] == 'talep_ac' for h in c.get('/kayit/%d' % kid).json['gecmis'])
    assert post(c, '/talep/%d/uygula' % tid).json['ok']
    d = c.get('/kayit/%d' % kid).json
    islemler = [h['islem'] for h in d['gecmis']]
    assert 'talep_yapildi' in islemler and 'kategori_duzelt' in islemler


# =============================================================== ONAYSIZ_GORUNUM=gizle
def test_gizle_modunda_talepler_gizli_kaydi_sizdirmaz(web, monkeypatch):
    c, a = web
    a['ONAYSIZ_GORUNUM'] = 'gizle'
    account(a, 'duzen', 'OF:oku,duzenle')
    bekleyen = tg_kayit(a, personel='GIZLI-PERSONEL')
    onayli = tg_kayit(a, kt=1, personel='ONAYLI-PERSONEL')
    login(c, 'duzen')
    assert ac(c, bekleyen, 'sil').status_code == 403        # görmediği kayda talep açamaz
    tid = ac(c, onayli, 'sil').json['talep']
    assert 'ONAYLI-PERSONEL' in c.get('/talepler').get_data(as_text=True)
    logout(c); login(c)
    assert post(c, '/kayit/%d/kt' % onayli, deger='0').json['kt'] == 0     # kayıt artık onaysız → 'duzen' göremez
    logout(c); login(c, 'duzen')
    sayfa = c.get('/talepler').get_data(as_text=True)
    assert 'Talep #%d' % tid in sayfa and 'ONAYLI-PERSONEL' not in sayfa and '/kucuk/%d' % onayli not in sayfa
    assert 'GIZLI-PERSONEL' not in sayfa
    assert c.get('/talepler?sekme=acik').get_data(as_text=True).count('data-talep="') == 1   # yalnız kendi talebi


# =============================================================== işlem adları ve API
def test_islem_adlari_kayitli(web):
    for kod in ('talep_ac', 'talep_geri_cek', 'talep_yapildi', 'talep_reddet', 'proje_tasi', 'kategori_duzelt'):
        assert kod in panel.ISLEM_ADLARI and kod in panel.DENETIM_ADLARI
    js = (Path(panel.__file__).parent / 'static' / 'panel.js').read_text(encoding='utf-8')
    for kod in ('talep_ac:', 'talep_geri_cek:', 'talep_yapildi:', 'talep_reddet:', 'proje_tasi:', 'kategori_duzelt:'):
        assert kod in js


def test_denetim_satirlari(web):
    c, a = web
    account(a, 'lider', 'OF:oku,kt')
    kid = tg_kayit(a)
    login(c, 'lider'); t1 = ac(c, kid, 'sil').json['talep']; post(c, '/talep/%d/geri-cek' % t1)
    t2 = ac(c, kid, 'proje_tasi', hedef_proje='PA').json['talep']; t3 = ac(c, kid, 'diger').json['talep']; logout(c)
    login(c)
    post(c, '/talep/%d/uygula' % t2); post(c, '/talep/%d/reddet' % t3, **{'not': 'gerek yok'})
    satirlar = rows(a, "SELECT islem,kullanici,hedef_turu,hedef_id,anahtar FROM denetim WHERE islem LIKE 'talep_%' OR islem='proje_tasi' ORDER BY id")
    assert [(r['islem'], r['kullanici']) for r in satirlar] == [
        ('talep_ac', 'lider'), ('talep_geri_cek', 'lider'), ('talep_ac', 'lider'), ('talep_ac', 'lider'),
        ('proje_tasi', 'testadmin'), ('talep_yapildi', 'testadmin'), ('talep_reddet', 'testadmin')]
    assert all(r['anahtar'] == kayit(a, kid)['anahtar'] for r in satirlar)
    assert [r['hedef_id'] for r in satirlar if r['hedef_turu'] == 'talep'] == [str(t1), str(t1), str(t2), str(t3), str(t2), str(t3)]
    assert 'Talep açma' in c.get('/denetim').get_data(as_text=True)


def test_api_etkilenmez(web):
    c, a = web
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    kid = tg_kayit(a, kt=1)
    con = db.baglan(a['DB'])
    try:
        _, anahtar = aa.olustur(con, 'Test', '*', sql_izni=True, olusturan='testadmin')
    finally:
        con.close()
    h = {'Authorization': 'Bearer ' + anahtar}
    login(c); assert post(c, '/kayit/%d/tasi' % kid, hedef_proje='PA').json['ok']; logout(c)
    r = c.get('/api/v1/kayit/%d' % kid, headers=h)
    assert r.status_code == 200 and r.json['kayit']['proje'] == 'PA' and 'talepler' not in r.json['kayit']
    r = c.post('/api/v1/sorgu', json={'sql': 'SELECT * FROM talepler'}, headers=h)
    assert r.status_code == 403
    assert c.post('/kayit/%d/talep' % kid, data={'tur': 'sil', 'sebep': 'x'}, headers=h).status_code in (302, 400, 401)   # API anahtarı panel oturumu değildir
    assert rows(a, 'SELECT * FROM talepler') == []
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def test_yardimcilar_flasksiz_calisir(web):
    """kayit_islem yardımcıları istek bağlamı olmadan da çalışır (CLI / gelecekteki işler için)."""
    c, a = web
    kid = tg_kayit(a)
    con = db.baglan(a['DB'])
    try:
        with db.transaction(con):
            r = con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone()
            kayit_islem.kayit_tasi(con, r, 'PA', '', 'cli', 'deneme')
        with pytest.raises(kayit_islem.IslemHatasi):
            with db.transaction(con):
                r = con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone()
                kayit_islem.kayit_tasi(con, r, 'PA', '', 'cli')
    finally:
        con.close()
    assert kayit(a, kid)['proje'] == 'PA'


# =============================================================== tarayıcı
def _playwright_var():
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node.js + Playwright yok; tarayıcı testi atlandı')
def test_tarayici_talep_akisi(web, tmp_path):
    import threading
    from waitress.server import create_server
    c, a = web
    account(a, 'lider', 'OF:oku,kt,duzenle,sil')
    k1 = seed(a, key='tg:tb:1')
    k2 = tg_kayit(a, personel='TB2', uye_id='112233')
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ekran = os.environ.get('KP_EKRAN_KLASOR', EKRAN_KLASOR)
        Path(ekran).mkdir(parents=True, exist_ok=True)
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, KAYIT1=str(k1), KAYIT2=str(k2), EKRAN_KLASOR=ekran)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
    k = kayit(a, k1)
    assert (k['proje'], k['kategori_code']) == ('PA', 'dds')
    assert [t['durum'] for t in rows(a, 'SELECT durum FROM talepler ORDER BY id')] == ['yapildi', 'acik']
