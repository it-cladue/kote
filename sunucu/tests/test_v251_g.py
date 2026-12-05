# -*- coding: utf-8 -*-
"""2.5.1 (G) — İnceleme kilidi: kaydı biri incelerken başkası o kaydı değiştiremez; ikinci kişi bekler.

Kapsam: şema + bayrak (eklemeli), kilit alma / nabız / bırakma, bayat kilidin yok sayılması, görüntüleyicinin kilit almaması,
ikinci kişiye kilit bilgisi ve onay / onay kaldırma / düzenleme / kategori / görsel / sil / geri al / taşı / talep uygula /
Bekleyen onaylar satır onayında 409, kilit sahibinin kendi işlemleri, toplu onayda atlama iletisi, süperadmin ve sahibin
"Kilidi kaldır"ı (İşlem Geçmişi), proje admininin 403'ü, ayarlar, liste satırlarındaki kilit_kim, API'nin kilitten etkilenmemesi.
Sondaki tarayıcı testi (tests/kilit_tarayici.js, iki ayrı tarayıcı oturumu) Node + Playwright yoksa atlanır.
"""
import os
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

from app import api, api_anahtarlari as aa, db, kilit, kullanicilar, panel
from test_web import web, login, csrf  # noqa: F401  (ortak fixture/yardımcılar)

SIFRE = 'Test-Password-123!'
XHR = {'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'}
GYAZO = 'https://gyazo.com/' + 'b' * 32
ONAYCI = 'OF:oku,kt,duzenle,sil;PA:oku,kt,duzenle,sil'


def hesap(a, ad, rol, gorunen=None):
    kullanicilar.ekle(a, ad, rol, SIFRE)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)
    if gorunen:
        c = db.baglan(a['DB'])
        try:
            with db.transaction(c):
                c.execute('UPDATE panel_kullanicilari SET ad=? WHERE kullanici_adi=?', (gorunen, ad))
        finally:
            c.close()


def istemci(ad):
    c = panel.app.test_client()
    assert login(c, ad).status_code == 302
    return c


def post(c, url, **data):
    data.setdefault('csrf', csrf(c))
    return c.post(url, data=data, headers=XHR)


_SIRA = [0]


def kayit(a, proje='OF', **cols):
    _SIRA[0] += 1
    cols.setdefault('anahtar', 'tg:1:251:%d' % _SIRA[0]); cols.setdefault('kaynak', 'telegram')
    cols.setdefault('personel', 'P%03d' % _SIRA[0]); cols.setdefault('kategori', 'HGST')
    cols.setdefault('kategori_code', 'hgst'); cols.setdefault('kategori_mode', 'tek_uye'); cols.setdefault('tarih', db.simdi())
    cols['proje'] = proje
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            return c.execute('INSERT INTO kayitlar(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')',
                             list(cols.values())).lastrowid
    finally:
        c.close()


def sorgu(a, sql, *par):
    c = db.baglan(a['DB'])
    try:
        return [dict(r) for r in c.execute(sql, par)]
    finally:
        c.close()


def satir(a, kid):
    return sorgu(a, 'SELECT * FROM kayitlar WHERE id=?', kid)[0]


def yaslandir(a, kid, saniye):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            c.execute('UPDATE kayit_kilitleri SET son_nabiz=? WHERE kayit_id=?',
                      ((datetime.now() - timedelta(seconds=saniye)).strftime('%Y-%m-%d %H:%M:%S'), kid))
    finally:
        c.close()


@pytest.fixture
def iki(web):
    """İki onaycı (aynı proje), bir görüntüleyici. A kaydı açmış (kilit A'da)."""
    c, a = web
    hesap(a, 'ayse', ONAYCI, 'Ayşe Yılmaz')
    hesap(a, 'mehmet', ONAYCI, 'Mehmet Kaya')
    hesap(a, 'izleyici', 'OF:oku')
    return a


# =============================================================== şema
def test_sema_ve_bayrak(iki):
    a = iki
    c = db.baglan(a['DB'])
    try:
        assert db.ayar_al(c, 'core_schema_251_kilit') == '1'
        sutunlar = {r['name'] for r in c.execute('PRAGMA table_info(kayit_kilitleri)')}
        assert sutunlar == {'kayit_id', 'kullanici_adi', 'ad', 'baslangic', 'son_nabiz'}
        # eklemeli: kayitlar tablosu değişmedi (kilit sütunu yok)
        assert 'kilit' not in ' '.join(r['name'] for r in c.execute('PRAGMA table_info(kayitlar)'))
    finally:
        c.close()


def test_bayraksiz_canli_veritabani_tabloyu_kurar(iki):
    a = iki
    c = db.baglan(a['DB'])
    with db.transaction(c):
        c.execute('DROP TABLE kayit_kilitleri')
        c.execute("DELETE FROM ayarlar WHERE anahtar='core_schema_251_kilit'")
    c.close()
    c = db.baglan(a['DB'])
    try:
        assert c.execute("SELECT 1 FROM sqlite_master WHERE name='kayit_kilitleri'").fetchone()
        assert db.ayar_al(c, 'core_schema_251_kilit') == '1'
    finally:
        c.close()


# =============================================================== alma / nabız / bırakma
def test_al_nabiz_birak(iki):
    a = iki
    kid = kayit(a)
    ca = istemci('ayse')
    r = post(ca, '/kayit/%d/kilit' % kid)
    assert r.status_code == 200 and r.json['kilit']['bende'] and r.json['kilit']['var'] and r.json['kilit']['alindi']
    assert r.json['kilit']['ad'] == 'Ayşe Yılmaz' and r.json['kilit']['kalan_sn'] > 60
    bas = sorgu(a, 'SELECT * FROM kayit_kilitleri WHERE kayit_id=?', kid)[0]
    assert bas['kullanici_adi'] == 'ayse'
    yaslandir(a, kid, 40)
    r = post(ca, '/kayit/%d/kilit' % kid)   # nabız
    son = sorgu(a, 'SELECT * FROM kayit_kilitleri WHERE kayit_id=?', kid)[0]
    assert r.json['kilit']['bende'] and son['baslangic'] == bas['baslangic'] and son['son_nabiz'] > (datetime.now() - timedelta(seconds=10)).strftime('%Y-%m-%d %H:%M:%S')
    j = ca.get('/kayit/%d' % kid, headers=XHR).json
    assert j['kilit']['var'] and j['kilit']['bende'] and j['kilit_olur'] and not j['kilit_kaldirabilir']
    assert ca.get('/kayit/%d/kilit' % kid, headers=XHR).json['kilit']['bende']
    # kapatınca bırakılır; ikinci kişi hemen görür
    assert post(ca, '/kayit/%d/kilit-birak' % kid).json['birakildi']
    assert sorgu(a, 'SELECT * FROM kayit_kilitleri') == []
    cm = istemci('mehmet')
    assert not cm.get('/kayit/%d/kilit' % kid, headers=XHR).json['kilit']['var']
    # kilit / işlem kaydı İşlem Geçmişi'ne yazılmaz
    assert sorgu(a, "SELECT * FROM denetim WHERE islem LIKE 'kilit%'") == []


def test_birak_baskasinin_kilidine_dokunmaz_ve_sendbeacon_gibi_csrf_govdede(iki):
    a = iki
    kid = kayit(a)
    ca, cm = istemci('ayse'), istemci('mehmet')
    post(ca, '/kayit/%d/kilit' % kid)
    assert not post(cm, '/kayit/%d/kilit-birak' % kid).json['birakildi']
    assert sorgu(a, 'SELECT kullanici_adi FROM kayit_kilitleri')[0]['kullanici_adi'] == 'ayse'
    # navigator.sendBeacon başlık gönderemez: csrf form gövdesinde, X-Requested-With yok
    r = ca.post('/kayit/%d/kilit-birak' % kid, data={'csrf': csrf(ca)})
    assert r.status_code == 200 and r.json['birakildi']
    # csrf'siz bırakma reddedilir
    post(ca, '/kayit/%d/kilit' % kid)
    assert ca.post('/kayit/%d/kilit-birak' % kid, data={}).status_code == 400
    assert sorgu(a, 'SELECT COUNT(*) n FROM kayit_kilitleri')[0]['n'] == 1


def test_bayat_kilit_yok_sayilir_ve_uzerine_yazilir(iki):
    a = iki
    kid = kayit(a)
    ca, cm = istemci('ayse'), istemci('mehmet')
    post(ca, '/kayit/%d/kilit' % kid)
    yaslandir(a, kid, 91)   # varsayılan KILIT_NABIZ_SN = 90
    d = cm.get('/kayit/%d' % kid, headers=XHR).json['kilit']
    assert not d['var']
    assert post(cm, '/kayit/%d/kt' % kid, deger='1').json['ok']   # bayat kilit engel değil
    r = post(cm, '/kayit/%d/kilit' % kid)
    assert r.json['kilit']['bende'] and sorgu(a, 'SELECT kullanici_adi FROM kayit_kilitleri')[0]['kullanici_adi'] == 'mehmet'
    # A'nın geç gelen nabzı B'nin taze kilidini ezmez
    r = post(ca, '/kayit/%d/kilit' % kid)
    assert r.json['kilit']['var'] and not r.json['kilit']['bende'] and r.json['kilit']['ad'] == 'Mehmet Kaya' and not r.json['kilit']['alindi']


def test_goruntuleyici_kilit_almaz(iki):
    a = iki
    kid = kayit(a, kt=1)
    ci = istemci('izleyici')
    r = post(ci, '/kayit/%d/kilit' % kid)
    assert r.status_code == 200 and not r.json['kilit']['alindi'] and not r.json['kilit_olur']
    assert sorgu(a, 'SELECT * FROM kayit_kilitleri') == []
    assert not ci.get('/kayit/%d' % kid, headers=XHR).json['kilit_olur']
    # yalnız görüntüleyenin açtığı kayıt ötekileri engellemez
    cm = istemci('mehmet')
    assert post(cm, '/kayit/%d/kt' % kid, deger='0').json['ok']


# =============================================================== ikinci kişi: bilgi ve 409
def _kilitli_kayit(a, **cols):
    kid = kayit(a, **cols)
    ca = istemci('ayse')
    assert post(ca, '/kayit/%d/kilit' % kid).json['kilit']['bende']
    return kid, ca


def _beklenen_409(r):
    assert r.status_code == 409, (r.status_code, r.get_data(as_text=True)[:300])
    assert r.json['hata'] == 'Bu kaydı şu an Ayşe Yılmaz inceliyor; bitmesini bekleyin.'
    assert r.json['kilit']['ad'] == 'Ayşe Yılmaz'


def test_ikinci_kisi_kilit_bilgisini_gorur(iki):
    a = iki
    kid, _ = _kilitli_kayit(a)
    cm = istemci('mehmet')
    d = cm.get('/kayit/%d' % kid, headers=XHR).json['kilit']
    assert d['var'] and not d['bende'] and d['kullanici_adi'] == 'ayse' and d['ad'] == 'Ayşe Yılmaz' and 0 < d['kalan_sn'] <= 90
    r = post(cm, '/kayit/%d/kilit' % kid)
    assert r.json['kilit']['var'] and not r.json['kilit']['bende'] and not r.json['kilit']['alindi']
    assert sorgu(a, 'SELECT kullanici_adi FROM kayit_kilitleri')[0]['kullanici_adi'] == 'ayse'


def test_ikinci_kisi_degistiremez_409(iki):
    a = iki
    kid, ca = _kilitli_kayit(a)
    cm = istemci('mehmet')
    once = satir(a, kid)
    _beklenen_409(post(cm, '/kayit/%d/kt' % kid, deger='1', surum=str(once['surum'])))   # Onayla / Bekleyen onaylar satır onayı
    _beklenen_409(post(cm, '/kayit/%d/duzenle' % kid, personel='X1', surum=str(once['surum'])))
    _beklenen_409(post(cm, '/kayit/%d/duzenle' % kid, kategori='DDS'))                    # kategori (Düzenle içinde)
    _beklenen_409(post(cm, '/kayit/%d/sil' % kid, sebep='deneme'))
    sonra = satir(a, kid)
    assert sonra['kt'] == 0 and sonra['personel'] == once['personel'] and sonra['silindi'] == 0 and sonra['surum'] == once['surum']
    # geri al: silinmiş kayıt da kilitlenebilir
    kid2, _ = _kilitli_kayit(a, silindi=1, silen='testadmin')
    _beklenen_409(post(cm, '/kayit/%d/geri-al' % kid2))
    assert satir(a, kid2)['silindi'] == 1
    # onay kaldırma ("Geri al" tostu da bu ucu kullanır)
    kid3, _ = _kilitli_kayit(a, kt=1)
    _beklenen_409(post(cm, '/kayit/%d/kt' % kid3, deger='0'))
    assert satir(a, kid3)['kt'] == 1


def test_superadmin_tasi_ve_talep_uygulama_409(iki):
    a = iki
    cs = istemci('testadmin')   # süperadmin: kilidi kaldırmadıkça o da bekler
    kid, ca = _kilitli_kayit(a)
    _beklenen_409(post(cs, '/kayit/%d/tasi' % kid, hedef_proje='PA', sebep='Yanlış proje'))
    assert satir(a, kid)['proje'] == 'OF'
    # düzeltme talepleri: kategori, görsel, bilgi, sil — açmak serbest, uygulamak kilitte 409
    cm = istemci('mehmet')
    talepler = {}
    for tur, alan in (('kategori', dict(kategori_code='dds')), ('gorsel', dict(yeni_link=GYAZO)),
                      ('bilgi', dict(alan_personel='1', personel='Y9')), ('sil', {})):
        k = kayit(a)
        assert post(ca, '/kayit/%d/kilit' % k).json['kilit']['bende']
        r = post(cm, '/kayit/%d/talep' % k, tur=tur, sebep='Yanlış girilmiş.', **alan)   # talep açmak kilitte de serbest
        assert r.status_code == 200, r.get_data(as_text=True)[:300]
        talepler[tur] = (k, r.json['talep'])
    for tur, (k, tid) in talepler.items():
        # 2.5.2: bir kişi en çok kilit.KILIT_EN_COK kayıt kilitler; Ayşe'nin bu kayıttaki kilidi düşmüş olabilir, yeniden alır
        assert post(ca, '/kayit/%d/kilit' % k).json['kilit']['bende']
        once = satir(a, k)
        _beklenen_409(post(cs, '/talep/%d/uygula' % tid))
        assert satir(a, k) == once, tur
        assert sorgu(a, 'SELECT durum FROM talepler WHERE id=?', tid)[0]['durum'] == 'acik'
    # kilit kalkınca aynı talep uygulanır
    k, tid = talepler['kategori']
    post(ca, '/kayit/%d/kilit-birak' % k)
    assert post(cs, '/talep/%d/uygula' % tid).json['ok']
    assert satir(a, k)['kategori_code'] == 'dds'


def test_gyazo_donusumu_de_kilide_uyar(iki, monkeypatch):
    a = iki
    yol = Path(a['GORSEL_KLASOR']) / 'k.png'
    Image.new('RGB', (8, 8), (1, 2, 3)).save(yol, 'PNG')
    kid, _ = _kilitli_kayit(a, gorsel_dosya=str(yol))
    monkeypatch.setenv('GYAZO_TOKEN', 'test-token')
    # 2.6.0-Q: Gyazo eylemi yalnız süperadmin ve sahipte; proje admini (mehmet) 403 alır, kilit 409'unu süperadmin görür.
    assert post(istemci('mehmet'), '/kayit/%d/gyazo' % kid).status_code == 403
    cm = istemci('testadmin')
    _beklenen_409(post(cm, '/kayit/%d/gyazo' % kid))
    assert sorgu(a, 'SELECT * FROM donusum_isleri') == []


def test_kilit_sahibinin_kendi_islemleri_gecer(iki):
    a = iki
    kid, ca = _kilitli_kayit(a)
    s = satir(a, kid)['surum']
    assert post(ca, '/kayit/%d/duzenle' % kid, personel='YENI', surum=str(s)).json['degisiklik']
    assert post(ca, '/kayit/%d/kt' % kid, deger='1').json['ok']
    assert post(ca, '/kayit/%d/kt' % kid, deger='0').json['ok']
    assert post(ca, '/kayit/%d/sil' % kid, sebep='x').json['degisiklik']
    assert post(ca, '/kayit/%d/geri-al' % kid).json['degisiklik']
    # yorum / soru herkese serbest
    cm = istemci('mehmet')
    r = post(cm, '/kayit/%d/yorum' % kid, yorum='Görsel net değil mi?')
    assert r.status_code == 200 and r.json['ok']


def test_toplu_onay_kilitli_satirlari_atlar(iki):
    a = iki
    k1, ca = _kilitli_kayit(a)
    k2, k3 = kayit(a), kayit(a)
    cm = istemci('mehmet')
    r = post(cm, '/kayitlar/toplu-kt', ids=[str(k1), str(k2), str(k3)], deger='1')
    j = r.json
    assert j['degisen'] == 2 and j['kilitli'] == 1 and j['kilitli_adlar'] == ['Ayşe Yılmaz'] and j['kilitli_ids'] == [k1]
    assert '1 kayıt başkası incelediği için atlandı (Ayşe Yılmaz)' in j['mesaj']
    assert satir(a, k1)['kt'] == 0 and satir(a, k2)['kt'] == 1
    # JSON gövdeli (Bekleyen onaylar) toplu onay da aynı
    k4 = kayit(a)
    post(ca, '/kayit/%d/kilit' % k4)
    r = cm.post('/kayitlar/toplu-kt', json={'ids': [k4], 'deger': '1', 'surumler': {str(k4): satir(a, k4)['surum']}},
                headers=dict(XHR, **{'X-CSRF': csrf(cm)}))
    assert r.json['kilitli'] == 1 and r.json['degisen'] == 0 and satir(a, k4)['kt'] == 0


def _temizlik_formu(a, istemci_, anahtar_sec):
    """Kategori temizliği: verilen gruplar için ilk hedefi seçip Önizle; damgalı Uygula form verisini döndürür."""
    import re
    from app import kategori_temizlik as kt
    c = db.baglan(a['DB'])
    try:
        gruplar, hedef = kt.gruplar(c), kt.hedefler(c)[0]['code']
    finally:
        c.close()
    grp = [x for x in gruplar if x['anahtar'] == anahtar_sec][0]
    d = dict(g=grp['anahtar'], h=hedef, islem='onizle', csrf=csrf(istemci_))
    on = istemci_.post('/yonetim/katalog/kategori-temizligi', data=d)
    d.update(islem='uygula', damga=re.search(r'name="damga" value="([^"]+)"', on.get_data(as_text=True)).group(1))
    return d


def test_kategori_temizligi_kilitli_kaydi_atlar(iki):
    """Toplu kategori birleştirme (süperadmin) başkasının incelediği kayda dokunmaz; atlananları adlarıyla bildirir."""
    a = iki
    kid, ca = _kilitli_kayit(a, kategori='hgst ', kategori_code=None)
    serbest = kayit(a, kategori='HGST ', kategori_code=None)
    cs = istemci('testadmin')
    d = _temizlik_formu(a, cs, 'hgst')
    r = cs.post('/yonetim/katalog/kategori-temizligi', data=d)
    sayfa = r.get_data(as_text=True)
    assert r.status_code == 200, sayfa[:500]
    assert satir(a, kid)['kategori'] == 'hgst ', 'kilitli kayıt kategori temizliğiyle değişti'
    assert satir(a, serbest)['kategori'] != 'HGST '
    assert '1 kayıt başkası incelediği için atlandı (Ayşe Yılmaz)' in sayfa
    # kilit kalkınca aynı temizlik kalanı da düzeltir
    post(ca, '/kayit/%d/kilit-birak' % kid)
    d = _temizlik_formu(a, cs, 'hgst')
    cs.post('/yonetim/katalog/kategori-temizligi', data=d)
    assert satir(a, kid)['kategori'] != 'hgst '


def test_arsiv_esle_kilitli_kayda_dokunmaz(iki):
    """Arşiv → İlişkilendir (sahip) başkasının incelediği kaydın görselini değiştirmez; kilit iletisini gösterir."""
    a = iki
    kid, ca = _kilitli_kayit(a)
    hesap(a, 'patron', 'sahip')
    yol = Path(a['ARSIV_KLASOR']) / 'x.png'
    Image.new('RGB', (8, 8)).save(yol, 'PNG')
    c = db.baglan(a['DB'])
    with db.transaction(c):
        aid = c.execute("INSERT INTO arsiv_dosyalar(ad,yol,guncelleme) VALUES('x.png',?,?)", (str(yol), db.simdi())).lastrowid
    c.close()
    cp = istemci('patron')
    r = cp.post('/arsiv', data={'csrf': csrf(cp), 'islem': 'esle', 'arsiv_id': aid, 'kayit_id': kid}, follow_redirects=True)
    assert satir(a, kid)['gorsel_dosya'] is None, 'kilitli kayıt arşiv eşleme ile değişti'
    assert 'Bu kaydı şu an Ayşe Yılmaz inceliyor' in r.get_data(as_text=True)
    assert not sorgu(a, "SELECT * FROM arsiv_dosyalar WHERE kayit_id IS NOT NULL")
    post(ca, '/kayit/%d/kilit-birak' % kid)
    cp.post('/arsiv', data={'csrf': csrf(cp), 'islem': 'esle', 'arsiv_id': aid, 'kayit_id': kid})
    assert satir(a, kid)['gorsel_dosya'] == str(yol.resolve())


def test_nabiz_birakilan_kilidi_yeniden_kurmaz(iki):
    """Sekme kapanırken yoldaki nabız (nabiz=1), sendBeacon ile bırakılmış kilidi yeniden açmaz; normal alma açar."""
    a = iki
    kid, ca = _kilitli_kayit(a)
    assert post(ca, '/kayit/%d/kilit' % kid, nabiz='1').json['kilit']['bende']          # var olan kilit tazelenir
    assert ca.post('/kayit/%d/kilit-birak' % kid, data={'csrf': csrf(ca)}).status_code == 200
    j = post(ca, '/kayit/%d/kilit' % kid, nabiz='1').json['kilit']
    assert not j['bende'] and not j['var'] and j['alindi'] is False
    assert not sorgu(a, 'SELECT * FROM kayit_kilitleri')
    # bayat kilit de nabızla tazelenmez (tarayıcı normal yolla yeniden alır)
    assert post(ca, '/kayit/%d/kilit' % kid).json['kilit']['bende']
    yaslandir(a, kid, 600)
    assert not post(ca, '/kayit/%d/kilit' % kid, nabiz='1').json['kilit']['bende']
    assert post(ca, '/kayit/%d/kilit' % kid).json['kilit']['bende']


def test_bekleyen_kilitli_satirin_onayla_dugmesi_soluk(iki):
    a = iki
    kid, ca = _kilitli_kayit(a, tarih=(datetime.now() - timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S'))
    serbest = kayit(a, tarih=(datetime.now() - timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S'))
    sayfa = istemci('mehmet').get('/bekleyen').get_data(as_text=True)
    import re
    d1 = re.search(r'<button[^>]*data-bo-onayla="%d"[^>]*>' % kid, sayfa).group(0)
    d2 = re.search(r'<button[^>]*data-bo-onayla="%d"[^>]*>' % serbest, sayfa).group(0)
    assert 'kilitli' in d1 and 'Ayşe Yılmaz inceliyor' in d1
    assert 'kilitli' not in d2


# =============================================================== Kilidi kaldır
def test_kilidi_kaldir_superadmin_ve_sahip_islem_gecmisi(iki):
    a = iki
    kid, ca = _kilitli_kayit(a)
    cs = istemci('testadmin')
    assert cs.get('/kayit/%d' % kid, headers=XHR).json['kilit_kaldirabilir']
    r = post(cs, '/kayit/%d/kilit-kaldir' % kid)
    assert r.status_code == 200 and r.json['kaldirildi'] and r.json['kilit']['bende']
    assert 'Ayşe Yılmaz' in r.json['mesaj']
    d = sorgu(a, "SELECT * FROM denetim WHERE islem='kilit_kaldir'")
    assert len(d) == 1 and d[0]['kullanici'] == 'testadmin' and d[0]['eski'] == 'ayse' and 'Ayşe Yılmaz' in d[0]['aciklama']
    assert d[0]['hedef_id'] == str(kid)
    # sahibin bir sonraki nabzı: kilit artık onda değil, kim kaldırdığı yazar
    hb = post(ca, '/kayit/%d/kilit' % kid).json['kilit']
    assert hb['var'] and not hb['bende'] and hb['kaldiran'] == 'testadmin'
    _beklenen = 'Bu kaydı şu an testadmin inceliyor; bitmesini bekleyin.'
    r = post(ca, '/kayit/%d/kt' % kid, deger='1')
    assert r.status_code == 409 and r.json['hata'] == _beklenen
    assert post(cs, '/kayit/%d/kt' % kid, deger='1').json['ok']
    # İşlem Geçmişi: iş olayı, süperadmin görür (teknik değil) ve Türkçe adı var
    from app import teknik_yuzey
    assert not teknik_yuzey.teknik_islem_mi('kilit_kaldir')
    assert panel.ISLEM_ADLARI['kilit_kaldir'] and panel.DENETIM_ADLARI['kilit_kaldir']
    sayfa = cs.get('/denetim').get_data(as_text=True)
    assert panel.ISLEM_ADLARI['kilit_kaldir'] in sayfa or panel.DENETIM_ADLARI['kilit_kaldir'] in sayfa
    # sahip de kaldırabilir
    hesap(a, 'patron', 'sahip')
    kid2, _ = _kilitli_kayit(a)
    cp = istemci('patron')
    assert post(cp, '/kayit/%d/kilit-kaldir' % kid2).json['kaldirildi']


def test_proje_admini_kilidi_kaldiramaz(iki):
    a = iki
    kid, ca = _kilitli_kayit(a)
    cm = istemci('mehmet')
    assert not cm.get('/kayit/%d' % kid, headers=XHR).json['kilit_kaldirabilir']
    r = post(cm, '/kayit/%d/kilit-kaldir' % kid)
    assert r.status_code == 403 and 'süperadmin' in r.json['hata']
    assert sorgu(a, 'SELECT kullanici_adi FROM kayit_kilitleri')[0]['kullanici_adi'] == 'ayse'
    assert sorgu(a, "SELECT * FROM denetim WHERE islem='kilit_kaldir'") == []


# =============================================================== ayarlar
def test_ayarlar_yeniden_baslatmasiz_okunur(iki):
    from app import ayarlar
    a = iki
    assert ayarlar.SOZLUK['KILIT_NABIZ_SN'].varsayilan == '90' and ayarlar.SOZLUK['INCELEME_KILIT_DK'].varsayilan == '10'
    assert ayarlar.SOZLUK['KILIT_NABIZ_SN'].grup in ayarlar.GRUPLAR
    kid, ca = _kilitli_kayit(a)
    d = ca.get('/kayit/%d/kilit' % kid, headers=XHR).json['kilit']
    assert d['nabiz_sn'] == 90 and d['inceleme_dk'] == 10 and d['nabiz_aralik_sn'] == 30 and d['yoklama_sn'] == 10
    c = db.baglan(a['DB'])
    try:
        ayarlar.yaz(c, 'KILIT_NABIZ_SN', '300', 'testadmin')
        ayarlar.yaz(c, 'INCELEME_KILIT_DK', '3', 'testadmin')
        with pytest.raises(ValueError):
            ayarlar.dogrula('KILIT_NABIZ_SN', '5')
    finally:
        c.close()
    yaslandir(a, kid, 200)   # 300 sn'de bayatlar: hâlâ taze
    d = ca.get('/kayit/%d/kilit' % kid, headers=XHR).json['kilit']
    assert d['var'] and d['nabiz_sn'] == 300 and d['inceleme_dk'] == 3
    cm = istemci('mehmet')
    assert post(cm, '/kayit/%d/kt' % kid, deger='1').status_code == 409


# =============================================================== liste satırları
def test_liste_satirlarinda_kilit_kim(iki):
    a = iki
    kid, ca = _kilitli_kayit(a)
    diger = kayit(a)
    cm = istemci('mehmet')
    html = cm.get('/kayitlar?durum=bekleyen').get_data(as_text=True)
    assert '🔒 Ayşe Yılmaz inceliyor' in html and html.count('data-kilit-kim="Ayşe Yılmaz"') == 1
    html = cm.get('/bekleyen').get_data(as_text=True)
    assert '🔒 Ayşe Yılmaz inceliyor' in html
    # kendi kilidi için rozet yok; bayat kilit için rozet yok
    assert 'data-kilit-kim' not in ca.get('/kayitlar?durum=bekleyen').get_data(as_text=True)
    yaslandir(a, kid, 120)
    assert 'data-kilit-kim' not in cm.get('/bekleyen').get_data(as_text=True)
    con = db.baglan(a['DB'])
    try:
        post(ca, '/kayit/%d/kilit' % diger)
        assert kilit.tazeler(con, [kid, diger]) == {diger: 'Ayşe Yılmaz'}
        assert kilit.tazeler(con, [kid, diger], haric='ayse') == {}
    finally:
        con.close()


# =============================================================== API ve Excel çıktısı etkilenmez
def test_api_kilitten_etkilenmez(iki):
    a = iki
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    kid, ca = _kilitli_kayit(a, kt=1)
    con = db.baglan(a['DB'])
    try:
        _, anahtar = aa.olustur(con, 'Test', '*', olusturan='testadmin')
    finally:
        con.close()
    c = panel.app.test_client()
    h = {'Authorization': 'Bearer ' + anahtar}
    r = c.get('/api/v1/kayit/%d' % kid, headers=h)
    assert r.status_code == 200 and 'kilit' not in r.json['kayit']
    assert c.get('/api/v1/kayitlar', headers=h).status_code == 200
    assert c.post('/kayit/%d/kilit' % kid, headers=h).status_code in (302, 400, 401)   # API anahtarı panel oturumu değildir
    assert sorgu(a, 'SELECT kullanici_adi FROM kayit_kilitleri') == [{'kullanici_adi': 'ayse'}]
    cs = istemci('testadmin')
    assert cs.get('/disa-aktar.xlsx?durum=hepsi').status_code == 200
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def test_kilit_yardimcilari_flasksiz(iki):
    a = iki
    kid = kayit(a)
    con = db.baglan(a['DB'])
    try:
        d = kilit.al(con, kid, 'ayse')
        assert d['bende'] and d['ad'] == 'Ayşe Yılmaz'
        assert kilit.al(con, kid, 'mehmet')['bende'] is False
        from app import kayit_islem
        r = con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone()
        with pytest.raises(kayit_islem.IslemHatasi) as e:
            with db.transaction(con):
                kayit_islem.kt_uygula(con, r, 1, 'mehmet')
        assert e.value.kod == 409
        assert kilit.birak(con, kid, 'ayse') and kilit.durum(con, kid)['var'] is False
    finally:
        con.close()


# =============================================================== tarayıcı (iki ayrı oturum)
def _playwright_var():
    import shutil
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60,
                              cwd=str(Path(__file__).parent)).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _bos_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayici_iki_onayci(iki):
    from waitress.server import create_server
    a = iki
    renkler = [(220, 38, 38), (22, 163, 74), (37, 99, 235)]
    ids = []
    renkler.append((202, 138, 4))
    for i in range(4):
        yol = Path(a['GORSEL_KLASOR']) / ('kl%d.png' % i)
        Image.new('RGB', (64, 48), renkler[i]).save(yol, 'PNG')
        ids.append(kayit(a, gorsel_dosya=yol.name, uye_id='00777%d' % i, tarih=(datetime.now() - timedelta(days=2, hours=i)).strftime('%Y-%m-%d %H:%M:%S')))
    port = _bos_port()
    sunucu = create_server(panel.app, host='127.0.0.1', port=port, threads=6)
    th = threading.Thread(target=sunucu.run, daemon=True); th.start()
    try:
        ekran = os.environ.get('KANIT_EKRAN', '/tmp/kanit-ekran/p251-G')
        Path(ekran).mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PANEL_URL='http://127.0.0.1:%d' % port, EKRAN_KLASOR=ekran, KAYIT_IDLER=','.join(str(x) for x in ids))
        r = subprocess.run(['node', str(Path(__file__).with_name('kilit_tarayici.js'))], env=env, capture_output=True, text=True,
                           timeout=400, cwd=str(Path(__file__).parent))
        assert r.returncode == 0, r.stdout[-5000:] + r.stderr[-5000:]
        assert 'TAMAM' in r.stdout
    finally:
        sunucu.close()
    assert satir(a, ids[-1])['kt'] == 1 and satir(a, ids[-1])['kt_kim'] == 'mehmet'
    # Ek adımlar: süperadminin "Kilidi kaldır"ı İşlem Geçmişi'nde, kilit sahibinin adıyla
    import json as _json, re as _re
    ek = _json.loads(_re.search(r'^EK (.*)$', r.stdout, _re.M).group(1))
    y = int(ek['Y'])
    iz = sorgu(a, "SELECT kullanici,eski,aciklama FROM denetim WHERE islem='kilit_kaldir' AND hedef_id=?", str(y))
    assert iz and iz[0]['kullanici'] == 'testadmin' and iz[0]['eski'] == 'ayse' and 'Ayşe Yılmaz' in iz[0]['aciklama']
    assert satir(a, y)['kt'] == 0 and satir(a, int(ek['X']))['kt'] == 1 and satir(a, int(ek['Z']))['kt'] == 1
    assert not sorgu(a, 'SELECT * FROM kayit_kilitleri WHERE son_nabiz>=?', (datetime.now() - timedelta(seconds=90)).strftime('%Y-%m-%d %H:%M:%S'))
