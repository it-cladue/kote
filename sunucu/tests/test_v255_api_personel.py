# -*- coding: utf-8 -*-
"""2.5.5 (L) — Başka bir panelin personel bazında veri çekmesi: /api/v1/kayitlar tam eşleşen süzgeçleri (personel, uye_id,
ana_uye_id, lead_id, tip, kaynak), /api/v1/degisiklikler personel süzgeci (kapsam_disi 'personel_disi') ve yeni
/api/v1/personeller ucu (sayılar /kayitlar ve /personel-ozet donem=hepsi ile birebir)."""
import time
from pathlib import Path

import pytest

from app import api, api_anahtarlari as aa, api_kilavuz, db, kullanicilar
from test_web import web, login  # noqa: F401

KOK = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _temiz_sinir(monkeypatch):
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    monkeypatch.delenv('API_ACIK', raising=False); monkeypatch.delenv('API_DAKIKA_SINIRI', raising=False)
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def ekle(a, **cols):
    cols.setdefault('proje', 'OF'); cols.setdefault('anahtar', 'l:' + str(time.time_ns())); cols.setdefault('kaynak', 'telegram')
    cols.setdefault('personel', '210'); cols.setdefault('tarih', '2026-11-10 10:00:00'); cols.setdefault('kategori', 'CVPS')
    cols.setdefault('tip', 'sessiz'); cols.setdefault('guncelleme', '2026-11-10 10:00:00')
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


def anahtar(a, projeler='*', **kw):
    c = db.baglan(a['DB'])
    try:
        return aa.olustur(c, kw.pop('ad', 'Dış panel'), projeler, olusturan='testadmin', **kw)[1]
    finally:
        c.close()


def B(k):
    return {'Authorization': 'Bearer ' + k}


def idler(c, k, qs):
    r = c.get('/api/v1/kayitlar', query_string=qs, headers=B(k))
    assert r.status_code == 200, (qs, r.status_code, r.data[:300])
    d = r.get_json()
    assert d['toplam'] == len(d['kayitlar'])  # testlerde tek sayfa
    return {x['id'] for x in d['kayitlar']}


def tohum(a):
    """Personel kodları birbirinin parçası (21 / 210 / 2100), boşluklu, harf farklı, boş ve NULL; iki proje, onaylı/bekleyen,
    farklı kategori / tip / kaynak / tarih; bir silinmiş kayıt (hiçbir yerde sayılmaz)."""
    return dict(
        p210_a=ekle(a, personel='210', kt=1, uye_id='445566', kategori='CVPS', tarih='2026-11-03 10:00:00', kaynak='telegram'),
        p210_b=ekle(a, personel=' 210 ', kt=0, uye_id='4455661', kategori='DDS', tip='Telesekreter', tarih='2026-11-20 10:00:00', kaynak='panel'),
        p210_pa=ekle(a, personel='210', proje='PA', kt=1, kategori='DDST', tip='SESSIZ', tarih='2026-10-01 09:00:00', kaynak='legacy_excel',
                     lead_id='L-9', ana_uye_id='AB12'),
        p21=ekle(a, personel='21', kt=1, kategori='CVPS', tarih='2026-11-05 10:00:00', kaynak='excel', lead_id='l-9'),
        p2100=ekle(a, personel='2100', kt=0, kategori='', tarih='', kaynak='telegram', ana_uye_id='ab12'),
        ali=ekle(a, personel='Ali', kt=1, kategori='dds', tarih='2026-11-07 10:00:00', uye_id=' 777 '),
        ali_kucuk=ekle(a, personel='ali', kt=1, kategori='CVPS', tarih='2026-11-08 10:00:00'),
        bos=ekle(a, personel='', kt=0, kategori='CVPS', tarih='2026-11-09 10:00:00', uye_id=''),
        null=ekle(a, personel=None, kt=1, kategori='CVPS', tarih='2026-11-09 11:00:00', uye_id=None),
        bosluk=ekle(a, personel='  ', kt=1, kategori='CVPS', tarih='2026-11-09 12:00:00'),
        silinmis=ekle(a, personel='210', kt=1, silindi=1, kategori='CVPS', tarih='2026-11-11 10:00:00'),
    )


# ---------------------------------------------------------------- /kayitlar tam eşleşen süzgeçler

def test_personel_tam_eslesme_kirpma_harf_bos_ve_coklu(web):
    c, a = web
    t = tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    assert idler(c, k, {'personel': '21'}) == {t['p21']}  # 210 ve 2100 parçası değil, tam eşleşme
    assert idler(c, k, {'personel': '210'}) == {t['p210_a'], t['p210_b'], t['p210_pa']}  # kayıttaki baş/son boşluk kırpılır
    assert idler(c, k, {'personel': '  210\t'}) == {t['p210_a'], t['p210_b'], t['p210_pa']}  # istekteki de
    # Büyük/küçük harf: panelin personel süzgeci ve /personel-ozet satırlarıyla aynı (ayrı kişi sayılır)
    assert idler(c, k, {'personel': 'Ali'}) == {t['ali']} and idler(c, k, {'personel': 'ali'}) == {t['ali_kucuk']}
    assert idler(c, k, {'personel': 'ALI'}) == set()
    assert idler(c, k, {'personel': '__bos__'}) == {t['bos'], t['null'], t['bosluk']}
    coklu = {t['p21'], t['p210_a'], t['p210_b'], t['p210_pa']}
    assert idler(c, k, [('personel', '210'), ('personel', '21')]) == coklu
    assert idler(c, k, {'personel': '210,21'}) == coklu and idler(c, k, {'personel': ' 210 , 21 ,,'}) == coklu
    assert idler(c, k, [('personel', '210'), ('personel', '__bos__')]) == {t['p210_a'], t['p210_b'], t['p210_pa'], t['bos'], t['null'], t['bosluk']}
    d = c.get('/api/v1/kayitlar', query_string=[('personel', '210'), ('personel', '21,210')], headers=B(k)).get_json()
    assert d['suzgec']['personel'] == ['210', '21,210']  # liste, tekrarsız, sırası korunur; tekrarlı biçim bölünmez
    d = c.get('/api/v1/kayitlar', query_string={'personel': '210,21,210'}, headers=B(k)).get_json()
    assert d['suzgec']['personel'] == ['210', '21']
    assert idler(c, k, {'personel': '999'}) == set()
    assert idler(c, k, {'personel': ''}) == set(t.values()) - {t['silinmis']}  # boş = süzgeç yok
    # q eskisi gibi parça araması: 21 → 21, 210, 2100 (ve uye/lead parçaları)
    assert {t['p21'], t['p210_a'], t['p2100']} <= idler(c, k, {'q': '21'})


def test_personel_en_cok_50_deger(web):
    c, a = web
    tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    elli = ','.join(str(1000 + i) for i in range(50))
    assert c.get('/api/v1/kayitlar', query_string={'personel': elli}, headers=B(k)).status_code == 200
    r = c.get('/api/v1/kayitlar', query_string={'personel': elli + ',210'}, headers=B(k))
    assert r.status_code == 400 and 'personel' in r.get_json()['hata'] and '50' in r.get_json()['hata']
    r = c.get('/api/v1/kayitlar', query_string=[('personel', str(i)) for i in range(51)], headers=B(k))
    assert r.status_code == 400
    # tekrarlar tek sayılır
    assert c.get('/api/v1/kayitlar', query_string=[('personel', '210')] * 60, headers=B(k)).status_code == 200


def test_uye_ana_uye_lead_tam_harf_duyarsiz_ve_bos(web):
    c, a = web
    t = tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    assert idler(c, k, {'uye_id': '445566'}) == {t['p210_a']}  # 4455661 parçası değil
    assert idler(c, k, {'uye_id': '777'}) == {t['ali']}  # kayıttaki boşluk kırpılır
    assert idler(c, k, {'ana_uye_id': 'ab12'}) == {t['p210_pa'], t['p2100']}  # harf duyarsız
    assert idler(c, k, {'lead_id': 'L-9'}) == {t['p210_pa'], t['p21']}
    assert t['bos'] in idler(c, k, {'uye_id': '__bos__'}) and t['null'] in idler(c, k, {'uye_id': '__bos__'})
    assert t['p210_a'] not in idler(c, k, {'uye_id': '__bos__'})
    d = c.get('/api/v1/kayitlar', query_string={'uye_id': ' 445566 ', 'lead_id': 'x'}, headers=B(k)).get_json()
    assert d['suzgec']['uye_id'] == '445566' and d['suzgec']['lead_id'] == 'x' and d['toplam'] == 0


def test_tip_ve_kaynak_degerleri_ve_400(web):
    c, a = web
    t = tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    canli = set(t.values()) - {t['silinmis']}
    assert idler(c, k, {'tip': 'telesekreter'}) == {t['p210_b']}
    assert idler(c, k, {'tip': 'Sessiz'}) == canli - {t['p210_b']}  # 'SESSIZ' yazımı da
    for kotu in ('sesiz', 'hepsi', '__bos__'):
        r = c.get('/api/v1/kayitlar', query_string={'tip': kotu}, headers=B(k))
        assert r.status_code == 400 and 'tip' in r.get_json()['hata'] and 'sessiz' in r.get_json()['hata']
    assert idler(c, k, {'kaynak': 'panel'}) == {t['p210_b']}
    assert idler(c, k, {'kaynak': 'EXCEL'}) == {t['p210_pa'], t['p21']}  # legacy_excel ve excel
    assert idler(c, k, {'kaynak': 'telegram'}) == canli - {t['p210_b'], t['p210_pa'], t['p21']}
    for kotu in ('legacy_excel', 'bot', 'x'):
        r = c.get('/api/v1/kayitlar', query_string={'kaynak': kotu}, headers=B(k))
        assert r.status_code == 400 and 'kaynak' in r.get_json()['hata'] and 'telegram' in r.get_json()['hata']
    d = c.get('/api/v1/kayitlar', query_string={'tip': 'SESSIZ', 'kaynak': 'Excel'}, headers=B(k)).get_json()
    assert d['suzgec']['tip'] == 'sessiz' and d['suzgec']['kaynak'] == 'excel' and d['toplam'] == 2


def test_suzgecler_digerleriyle_ve_birbiriyle_and(web):
    c, a = web
    t = tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    p210 = {'personel': '210'}
    assert idler(c, k, dict(p210, proje='OF')) == {t['p210_a'], t['p210_b']}
    assert idler(c, k, dict(p210, durum='onayli')) == {t['p210_a'], t['p210_pa']}
    assert idler(c, k, dict(p210, durum='bekleyen')) == {t['p210_b']}
    assert idler(c, k, dict(p210, tarih1='2026-11-01', tarih2='2026-11-10')) == {t['p210_a']}
    assert idler(c, k, dict(p210, kategori_basligi='DDS')) == {t['p210_b']}
    assert idler(c, k, dict(p210, kategori_basligi='__manuel__')) == {t['p210_pa']}
    assert idler(c, k, dict(p210, q='4455661')) == {t['p210_b']}
    assert idler(c, k, dict(p210, kaynak='panel', tip='telesekreter')) == {t['p210_b']}
    assert idler(c, k, dict(p210, kaynak='panel', tip='sessiz')) == set()
    assert idler(c, k, dict(p210, uye_id='445566', proje='OF', durum='onayli')) == {t['p210_a']}
    assert idler(c, k, {'personel': '2100', 'tarihsiz': '1'}) == {t['p2100']}
    assert idler(c, k, {'personel': '__bos__', 'kategori_basligi': 'CVPS', 'durum': 'onayli'}) == {t['null'], t['bosluk']}


def test_kapsam_proje_ve_yalniz_onayli_anahtar(web):
    c, a = web
    t = tohum(a)
    k_of = anahtar(a, ['OF'])  # yalnız onaylı (varsayılan), yalnız OF
    d = c.get('/api/v1/kayitlar', query_string={'personel': '210', 'durum': 'hepsi'}, headers=B(k_of)).get_json()
    assert {x['id'] for x in d['kayitlar']} == {t['p210_a']} and d['suzgec']['durum'] == 'onayli' and 'uyari' in d
    assert c.get('/api/v1/kayitlar', query_string={'personel': '210', 'proje': 'PA'}, headers=B(k_of)).status_code == 403
    k_pa = anahtar(a, ['PA'], yalniz_onayli=False)
    assert idler(c, k_pa, {'personel': '210'}) == {t['p210_pa']}
    assert idler(c, k_pa, {'kaynak': 'excel'}) == {t['p210_pa']}  # OF'taki excel kaydı (21) kapsam dışı


def test_geriye_uyum_suzgec_alanlari_ve_basliklar(web):
    c, a = web
    tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    r = c.get('/api/v1/kayitlar', headers=B(k))
    assert set(r.get_json()['suzgec']) == {'proje', 'durum', 'tarih1', 'tarih2', 'kategori', 'q', 'ekleyen'}  # yeni alan yalnız istenince
    assert 'no-store' in r.headers['Cache-Control'] and r.headers['X-Content-Type-Options'] == 'nosniff' and 'ETag' not in r.headers
    r = c.get('/api/v1/kayitlar?personel=210', headers=B(k))
    assert 'no-store' in r.headers['Cache-Control'] and 'ETag' not in r.headers
    kid = r.get_json()['kayitlar'][0]['id']
    r = c.get('/api/v1/kayit/%d' % kid, headers=B(k))
    assert r.headers.get('ETag') and 'no-cache' in r.headers['Cache-Control'] and 'no-store' not in r.headers['Cache-Control']
    # /ozet yeni süzgeçleri uygulamaz (eskisi gibi yalnız proje / tarih)
    assert c.get('/api/v1/ozet?personel=210', headers=B(k)).get_json()['toplam'] == c.get('/api/v1/ozet', headers=B(k)).get_json()['toplam']


# ---------------------------------------------------------------- /degisiklikler personel süzgeci

def _cek_hepsi(c, k, imlec, personel, limit=1):
    eklenen, silinen, disi, sayfa = {}, set(), {}, 0
    while True:
        qs = [('sonra', imlec), ('limit', limit)] + [('personel', p) for p in personel]
        r = c.get('/api/v1/degisiklikler', query_string=qs, headers=B(k))
        assert r.status_code == 200, r.data[:300]
        d = r.get_json()
        for x in d['eklenen_guncellenen']:
            eklenen[x['id']] = x
        silinen |= {x['id'] for x in d['silinenler']}
        for x in d['kapsam_disi']:
            disi[x['id']] = x['neden']
            assert set(x) == {'id', 'guncelleme', 'neden'}  # başka kişinin kaydının içeriği verilmez
        imlec = d['sonraki_imlec']; sayfa += 1
        if not d['devam']:
            return eklenen, silinen, disi, imlec, sayfa


def test_degisiklikler_personel_suzgeci_imlec_ve_personel_degisince_kapsam_disi(web, monkeypatch):
    c, a = web
    monkeypatch.setattr(api, 'DEGISIKLIK_GECIKME_SN', -60)
    k = anahtar(a, yalniz_onayli=False)
    x1 = ekle(a, personel='210', guncelleme='2026-11-01 10:00:00')
    x2 = ekle(a, personel=' 210', guncelleme='2026-11-01 10:00:00')
    y = ekle(a, personel='280', guncelleme='2026-11-02 10:00:00')
    z = ekle(a, personel='21', guncelleme='2026-11-03 10:00:00')
    sil = ekle(a, personel='210', silindi=1, silme_zamani='2026-11-04 10:00:00', guncelleme='2026-11-04 10:00:00')
    eklenen, silinen, disi, imlec, sayfa = _cek_hepsi(c, k, '', ['210'])
    assert set(eklenen) == {x1, x2} and silinen == {sil} and sayfa >= 5
    assert disi == {y: 'personel_disi', z: 'personel_disi'}
    # İki kişi (tekrarlanan ve virgüllü yazım aynı)
    e2, _, d2, _, _ = _cek_hepsi(c, k, '', ['210,280'], limit=500)
    e3, _, d3, _, _ = _cek_hepsi(c, k, '', ['210', '280'], limit=500)
    assert set(e2) == set(e3) == {x1, x2, y} and d2 == d3 == {z: 'personel_disi'}
    # Kaydın personeli süzgeçten çıkıyor: bir sonraki çekimde kapsam_disi; süzgece giren kayıt tam kayıt olarak gelir
    sql(a, 'UPDATE kayitlar SET personel=?,surum=surum+1,guncelleme=? WHERE id=?', '999', '2026-11-05 10:00:00', x1)
    sql(a, 'UPDATE kayitlar SET personel=?,surum=surum+1,guncelleme=? WHERE id=?', '210', '2026-11-05 11:00:00', y)
    eklenen, silinen, disi, imlec2, _ = _cek_hepsi(c, k, imlec, ['210'])
    assert set(eklenen) == {y} and eklenen[y]['personel'] == '210' and disi == {x1: 'personel_disi'} and not silinen
    # Boş sayfa imleci korur
    _, _, _, imlec3, _ = _cek_hepsi(c, k, imlec2, ['210'])
    assert imlec3 == imlec2
    # __bos__ ve sınır
    bos = ekle(a, personel=None, guncelleme='2026-11-06 10:00:00')
    e4, _, _, _, _ = _cek_hepsi(c, k, imlec2, ['__bos__'], limit=500)
    assert set(e4) == {bos}
    r = c.get('/api/v1/degisiklikler', query_string={'personel': ','.join(str(i) for i in range(51))}, headers=B(k))
    assert r.status_code == 400 and 'personel' in r.get_json()['hata']
    # Süzgeçsiz akış değişmedi: kapsam_disi yok, herkes eklenen_guncellenen'de
    e5, s5, d5, _, _ = _cek_hepsi(c, k, '', [], limit=500)
    assert set(e5) == {x1, x2, y, z, bos} and s5 == {sil} and d5 == {}


def test_degisiklikler_personel_yalniz_onayli_ve_proje(web, monkeypatch):
    c, a = web
    monkeypatch.setattr(api, 'DEGISIKLIK_GECIKME_SN', -60)
    onayli = ekle(a, personel='210', kt=1, kt_zaman='2026-11-01 09:00:00')
    kaldirilan = ekle(a, personel='210', kt=0, kt_zaman='2026-11-01 09:00:00', guncelleme='2026-11-02 10:00:00')
    hic = ekle(a, personel='210', kt=0)
    baska_kaldirilan = ekle(a, personel='280', kt=0, kt_zaman='2026-11-01 09:00:00', guncelleme='2026-11-02 11:00:00')
    pa = ekle(a, personel='210', proje='PA', kt=1, kt_zaman='2026-11-01 09:00:00')
    k = anahtar(a, ['OF'])
    eklenen, _, disi, _, _ = _cek_hepsi(c, k, '', ['210'], limit=500)
    assert set(eklenen) == {onayli} and disi == {kaldirilan: 'onay_kaldirildi', baska_kaldirilan: 'personel_disi'}
    assert hic not in disi and pa not in disi
    assert c.get('/api/v1/degisiklikler?personel=210&proje=PA', headers=B(k)).status_code == 403


# ---------------------------------------------------------------- /personeller

def _personeller(c, k, qs=None):
    r = c.get('/api/v1/personeller', query_string=qs or {}, headers=B(k))
    assert r.status_code == 200, (qs, r.status_code, r.data[:300])
    return r.get_json()


BASLIK_DEGERI = {'(boş)': '__bos__', 'Manuel kayıt': '__manuel__'}


def _kayitlar_toplam(c, k, qs):
    r = c.get('/api/v1/kayitlar', query_string=qs, headers=B(k))
    assert r.status_code == 200, (qs, r.data[:300])
    return r.get_json()['toplam']


def test_personeller_yanit_bicimi_sira_bos_satir_ve_kategoriler(web):
    c, a = web
    t = tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    d = _personeller(c, k)
    assert d['ok'] is True and d['sayfa'] == 1 and d['adet'] == 500 and d['sayfa_sayisi'] == 1
    adlar = [x['personel'] for x in d['personeller']]
    assert adlar == ['210', '21', '2100', 'Ali', 'ali', '(boş)'] and d['toplam_kisi'] == 6
    p = {x['personel']: x for x in d['personeller']}
    assert p['210'] == {'personel': '210', 'bos': False, 'sorgu': 'personel=210', 'toplam': 3, 'onayli': 2, 'bekleyen': 1, 'ilk_tarih': '2026-10-01 09:00:00',
                        'son_tarih': '2026-11-20 10:00:00', 'projeler': ['OF', 'PA'],
                        'kategoriler': {'CVPS': 1, 'DDS': 1, 'Manuel kayıt': 1}}
    assert p['2100']['kategoriler'] == {'(boş)': 1} and p['2100']['ilk_tarih'] is None and p['2100']['son_tarih'] is None
    assert p['(boş)']['bos'] is True and p['(boş)']['toplam'] == 3 and d['personeller'][-1]['bos'] is True
    assert p['Ali']['kategoriler'] == {'DDS': 1}  # 'dds' yazımı katalog başlığına düşer
    assert sum(x['toplam'] for x in d['personeller']) == len(t) - 1  # silinmiş sayılmaz
    assert set(d['suzgec']) >= {'proje', 'durum', 'tarih1', 'tarih2'}


def test_personeller_sayilari_kayitlar_ile_birebir(web, monkeypatch):
    c, a = web
    monkeypatch.setenv('API_DAKIKA_SINIRI', '100000')  # bu test çok sayıda karşılaştırma isteği atar
    tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    for ortak in ({}, {'proje': 'OF'}, {'durum': 'onayli'}, {'durum': 'bekleyen'}, {'tarih1': '2026-11-01', 'tarih2': '2026-11-10'},
                  {'tarihsiz': '1'}, {'proje': 'OF,PA', 'tarih1': '2026-10-01'}):
        d = _personeller(c, k, ortak)
        assert d['toplam_kisi'] == len(d['personeller'])
        assert sum(x['toplam'] for x in d['personeller']) == _kayitlar_toplam(c, k, ortak), ortak
        for x in d['personeller']:
            kisi = dict(ortak, personel='__bos__' if x['bos'] else x['personel'])
            assert x['toplam'] == _kayitlar_toplam(c, k, kisi) == x['onayli'] + x['bekleyen'], (ortak, x)
            if 'durum' not in ortak:
                assert x['onayli'] == _kayitlar_toplam(c, k, dict(kisi, durum='onayli'))
                assert x['bekleyen'] == _kayitlar_toplam(c, k, dict(kisi, durum='bekleyen'))
            for baslik, n in x['kategoriler'].items():
                assert n == _kayitlar_toplam(c, k, dict(kisi, kategori_basligi=BASLIK_DEGERI.get(baslik, baslik))), (ortak, x['personel'], baslik)
            assert sorted(x['kategoriler'].values()) and sum(x['kategoriler'].values()) == x['toplam']
            for p in x['projeler']:
                assert _kayitlar_toplam(c, k, dict(kisi, proje=p)) > 0


def test_personeller_personel_ozet_hepsi_satirlariyla_ayni(web):
    c, a = web
    tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    for proje in ('', 'OF', 'PA'):
        po = c.get('/api/v1/personel-ozet', query_string={'donem': 'hepsi', 'proje': proje}, headers=B(k)).get_json()
        d = _personeller(c, k, {'proje': proje} if proje else {})
        beklenen = {(x['personel'], x['bos']): (x['toplam'], x['onayli'], x['bekleyen'], {s: n for s, n in x['sutunlar'].items() if n})
                    for x in po['satirlar']}
        gelen = {(x['personel'], x['bos']): (x['toplam'], x['onayli'], x['bekleyen'], x['kategoriler']) for x in d['personeller']}
        assert gelen == beklenen, proje
        assert d['toplam_kisi'] == po['kisi_sayisi']


def test_personeller_sayfalama_ve_adet_siniri(web):
    c, a = web
    tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    hepsi = _personeller(c, k)['personeller']
    s1 = _personeller(c, k, {'adet': 4, 'sayfa': 1}); s2 = _personeller(c, k, {'adet': 4, 'sayfa': 2})
    assert s1['sayfa_sayisi'] == 2 and s1['toplam_kisi'] == 6 and len(s1['personeller']) == 4 and len(s2['personeller']) == 2
    assert s1['personeller'] + s2['personeller'] == hepsi
    assert _personeller(c, k, {'adet': 4, 'sayfa': 9})['personeller'] == []
    assert _personeller(c, k, {'adet': 1000})['adet'] == 1000
    for kotu in ({'adet': 0}, {'adet': 1001}, {'adet': 'x'}, {'sayfa': 0}, {'durum': 'silinen'}, {'tarih1': '2026-13-01'},
                 {'tarihsiz': '1', 'tarih1': '2026-11-01'}):
        r = c.get('/api/v1/personeller', query_string=kotu, headers=B(k))
        assert r.status_code == 400 and r.get_json()['ok'] is False, kotu


def test_personeller_kapsam_yalniz_onayli_ve_proje(web):
    c, a = web
    tohum(a)
    k_of = anahtar(a, ['OF'])  # yalnız onaylı
    d = _personeller(c, k_of, {'durum': 'hepsi'})
    assert d['suzgec']['durum'] == 'onayli' and 'yok sayıldı' in d['uyari']
    assert all(x['bekleyen'] == 0 and x['projeler'] == ['OF'] for x in d['personeller'])
    assert {x['personel']: x['toplam'] for x in d['personeller']} == {'210': 1, '21': 1, 'Ali': 1, 'ali': 1, '(boş)': 2}
    assert c.get('/api/v1/personeller?proje=PA', headers=B(k_of)).status_code == 403
    k_pa = anahtar(a, ['PA'], yalniz_onayli=False)
    assert [(x['personel'], x['toplam']) for x in _personeller(c, k_pa)['personeller']] == [('210', 1)]
    assert c.get('/api/v1/personeller').status_code == 401


def test_personeller_basliklar_gunluk_ve_hiz_siniri(web, monkeypatch):
    c, a = web
    tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    r = c.get('/api/v1/personeller', headers=B(k))
    assert 'no-store' in r.headers['Cache-Control'] and r.headers['X-Content-Type-Options'] == 'nosniff' and 'ETag' not in r.headers
    assert 'Set-Cookie' not in r.headers and 'charset=utf-8' in r.headers['Content-Type']
    g = sql(a, "SELECT * FROM api_gunlugu WHERE uc='GET /api/v1/personeller'")
    assert len(g) == 1 and g[0]['durum'] == 200 and g[0]['satir'] == 6
    c.get('/api/v1/kayitlar?personel=210', headers=B(k))
    assert sql(a, "SELECT satir FROM api_gunlugu WHERE uc='GET /api/v1/kayitlar'") == [{'satir': 3}]
    monkeypatch.setenv('API_DAKIKA_SINIRI', '3')
    api.HIZ.sifirla()
    kodlar = [c.get('/api/v1/personeller', headers=B(k)).status_code for _ in range(4)]
    assert kodlar == [200, 200, 200, 429]


# ---------------------------------------------------------------- belge ve kılavuz

def test_belge_ve_kilavuz_yeni_suzgecleri_ve_ucu_anlatir():
    belge = (KOK / 'API_KULLANIM.md').read_text(encoding='utf-8')
    assert '2.5.5' in belge.split('\n', 1)[0]
    for parca in ('/api/v1/personeller', 'personel=210', '`uye_id`', '`ana_uye_id`', '`lead_id`', '`kaynak`', 'personel_disi',
                  '### 3.8', '__bos__'):
        assert parca in belge, parca
    assert 'kendi imlecini' in belge or 'kendi imleci' in belge
    uclar = {(u[0], u[1]): u for u in api_kilavuz.UCLAR}
    assert ('GET', '/api/v1/personeller') in uclar and len(api_kilavuz.UCLAR) == 11
    assert 'personel' in uclar[('GET', '/api/v1/kayitlar')][3] and 'personel' in uclar[('GET', '/api/v1/degisiklikler')][3]
    ornek = {o['kimlik']: o['metin'] for o in api_kilavuz.ornekler('http://x')}
    assert list(ornek)[0] == 'powershell'
    for kimlik in ('curl', 'powershell', 'python'):
        assert 'personel' in ornek[kimlik] and ('personel=210' in ornek[kimlik] or '"personel": "210"' in ornek[kimlik]), kimlik
    assert '/api/v1/personeller' in ornek['curl']


def test_panel_kilavuz_karti_personel_notu_ve_yeni_satir(web):
    c, a = web
    kullanicilar.guncelle(a, 'testadmin', yetki='sahip')
    login(c)
    html = c.get('/yonetim/api-anahtarlari').data.decode()
    assert 'data-api-uc="GET /api/v1/personeller"' in html and 'data-api-personel-notu' in html
    assert '/api/v1/kayitlar?personel=210&amp;adet=500' in html
    # 2.5.4 sırası korunur: PowerShell önce
    assert html.index('id="api-ornek-powershell"') < html.index('id="api-ornek-curl"') < html.index('id="api-ornek-python"')


# ---------------------------------------------------------------- 2.5.5 (L) düzeltmeleri: virgüllü / uzun kod, /personeller süzgeci, belge

def _virgul_tohumu(a):
    return dict(
        ali_veli=ekle(a, personel='Ali, Veli', kt=1), ali=ekle(a, personel='Ali', kt=1), veli=ekle(a, personel='Veli', kt=1),
        cift=ekle(a, personel='210, 280', kt=0), p210=ekle(a, personel='210', kt=1), p280=ekle(a, personel='280', kt=1),
        uzun=ekle(a, personel='X' * 250, kt=1), bos=ekle(a, personel='', kt=1), bos_adli=ekle(a, personel='(boş)', kt=1),
    )


def test_virgul_iceren_personel_kodu_tekrarli_bicimle_tam_cekilir(web, monkeypatch):
    c, a = web
    monkeypatch.setenv('API_DAKIKA_SINIRI', '100000')
    t = _virgul_tohumu(a)
    k = anahtar(a, yalniz_onayli=False)
    # Tek parametre virgülle bölünür (eskisi gibi): iki kişi
    assert idler(c, k, {'personel': 'Ali,Veli'}) == {t['ali'], t['veli']}
    assert idler(c, k, {'personel': '210,280'}) == {t['p210'], t['p280']}
    # Tekrarlanan parametre olduğu gibi alınır: virgüllü kodun kendisi (tek değer için boş ikinci parametre)
    assert idler(c, k, [('personel', 'Ali, Veli'), ('personel', '')]) == {t['ali_veli']}
    assert idler(c, k, [('personel', '210, 280'), ('personel', '210')]) == {t['cift'], t['p210']}
    d = c.get('/api/v1/kayitlar', query_string=[('personel', 'Ali, Veli'), ('personel', 'Ali')], headers=B(k)).get_json()
    assert d['suzgec']['personel'] == ['Ali, Veli', 'Ali'] and {x['id'] for x in d['kayitlar']} == {t['ali_veli'], t['ali']}
    # /degisiklikler aynı kural
    monkeypatch.setattr(api, 'DEGISIKLIK_GECIKME_SN', -60)
    e, _, disi, _, _ = _cek_hepsi(c, k, '', ['Ali, Veli', ''], limit=500)
    assert set(e) == {t['ali_veli']} and t['ali'] in disi and t['veli'] in disi


def test_personeller_sorgu_alani_her_satiri_kayitlarla_birebir_verir(web, monkeypatch):
    c, a = web
    monkeypatch.setenv('API_DAKIKA_SINIRI', '100000')
    _virgul_tohumu(a)
    k = anahtar(a, yalniz_onayli=False)
    d = _personeller(c, k)
    satir = {(x['personel'], x['bos']): x for x in d['personeller']}
    assert satir[('210', False)]['sorgu'] == 'personel=210'
    assert satir[('(boş)', True)]['sorgu'] == 'personel=__bos__'
    assert satir[('Ali, Veli', False)]['sorgu'].endswith('&personel=')  # virgüllü kod tekrarlı biçimle
    assert ('X' * 250, False) in satir
    for x in d['personeller']:
        r = c.get('/api/v1/kayitlar?' + x['sorgu'], headers=B(k))
        assert r.status_code == 200 and r.get_json()['toplam'] == x['toplam'] == 1, (x['personel'], x['bos'], r.get_json().get('toplam'))
        r = c.get('/api/v1/personeller?' + x['sorgu'], headers=B(k)).get_json()
        assert [(y['personel'], y['bos']) for y in r['personeller']] == [(x['personel'], x['bos'])]


def test_uzun_personel_kodu_kirpilmadan_eslesir(web):
    c, a = web
    t = _virgul_tohumu(a)
    k = anahtar(a, yalniz_onayli=False)
    assert idler(c, k, {'personel': 'X' * 250}) == {t['uzun']}
    assert idler(c, k, {'personel': 'X' * 200}) == set()  # ilk 200 karakter başka koddur
    u = ekle(a, personel='P', uye_id='U' * 250)
    assert idler(c, k, {'uye_id': 'u' * 250}) == {u} and idler(c, k, {'uye_id': 'U' * 200}) == set()


def test_personeller_personel_suzgeci_ve_uygulanmayan_parametre_uyarisi(web):
    c, a = web
    tohum(a)
    k = anahtar(a, yalniz_onayli=False)
    d = _personeller(c, k, [('personel', '210'), ('personel', '__bos__')])
    assert [(x['personel'], x['bos']) for x in d['personeller']] == [('210', False), ('(boş)', True)]
    assert d['suzgec']['personel'] == ['210', '__bos__'] and d['toplam_kisi'] == 2 and 'uyari' not in d
    d = _personeller(c, k, {'kategori': 'DDS', 'q': '210', 'tip': 'xyz', 'kaynak': 'kotu', 'kategori_basligi': 'DDS'})
    assert d['toplam_kisi'] == 6  # bu uç onları uygulamaz…
    for ad in ('kategori', 'kategori_basligi', 'q', 'tip', 'kaynak'):
        assert ad in d['uyari'], ad  # …ama sessiz kalmaz
    assert 'yok sayıldı' in d['uyari'] and 'personel' not in d['suzgec']
    assert _personeller(c, k, {'proje': 'OF'}).get('uyari') is None
    r = c.get('/api/v1/personeller', query_string={'personel': ','.join(str(i) for i in range(51))}, headers=B(k))
    assert r.status_code == 400


def test_belge_tek_suzgecli_akis_ve_virgul_kurali():
    belge = (KOK / 'API_KULLANIM.md').read_text(encoding='utf-8')
    assert 'yukarıdaki Python örneği' not in belge and 'aşağıdaki (§3.7.1)' in belge
    assert 'tek süzgeçli akış' in belge and 'aynı tabloya' in belge  # kişi başı ayrı akış uyarısı
    assert 'her kişi için `/api/v1/degisiklikler?personel=<kod>`' not in belge
    assert '`sorgu`' in belge and 'virgül' in belge and 'personel=Ali%2C%20Veli&personel=' in belge
    assert 'İ' in belge.split('### 3.3', 1)[0].split('### 3.2', 1)[1]  # Türkçe İ notu §3.2'de
    assert 'uygulanmaz' in belge.split('### 3.8', 1)[1].split('## 4', 1)[0]
    dg = (KOK / 'DEGISIKLIKLER_v2.5.5-L.md').read_text(encoding='utf-8')
    assert 'tek' in dg and 'aynı tabloya' in dg and 'sorgu' in dg and '§11' in dg
