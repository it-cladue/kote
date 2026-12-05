# -*- coding: utf-8 -*-
"""2.5.0 (Takım D) — Bekleyen onaylar: tek sayfa, tek ölçü, sakin hatırlatma.

Kapsam: bant hesabı (24/72/168 saat sınırları), gruplama ve sıra, satırda onay + geri al, bant/proje toplu onayı (sürüm denetimi),
süzgeçlerin kişi başına hatırlanması (anahtar), yetkiler (görüntüleyici onaylayamaz, proje admini yalnız kendi projesi, süperadmin hepsi),
ana sayfa kartı = /bekleyen sayıları, zilde tek satır ve onaydan sonra yenilenmesi, pencere kalıntısı yok, hatırlatma politikası
(günde bir satır, özet yerine geçer, gün sonu alıcıları, kişi tercihi), eski satırların göçü, Kayıtlar "Bekleme süresi" süzgeci.
Sondaki tarayıcı testi Node + Playwright yoksa atlanır.
"""
import json
import os
import re
import subprocess
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app import bekleyen, db, hatirlatma, kullanicilar, panel
from test_web import web, login, csrf  # noqa: F401  (ortak fixture/yardımcılar)

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'app' / 'static'
TEMPLATES = ROOT / 'app' / 'templates'
IST = ZoneInfo('Europe/Istanbul')
SIFRE = 'Test-Password-123!'
SIMDI = datetime(2026, 11, 26, 10, 0, 0)  # İstanbul sunucusu


def ts(dt):
    return dt.strftime('%Y-%m-%d %H:%M:%S')


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, SIFRE); kullanicilar.guncelle(a, ad, sifre_degistir=0)


_SIRA = [0]


def ekle(a, proje='OF', yas=None, an=None, **cols):
    """yas: timedelta (an'dan geriye); kayıt başlangıcı = tarih (ilk_gorulme boş)."""
    _SIRA[0] += 1
    an = an or datetime.now()
    cols.setdefault('anahtar', 'v250d:%d' % _SIRA[0]); cols.setdefault('kaynak', 'telegram')
    cols.setdefault('personel', 'P%03d' % _SIRA[0]); cols.setdefault('kategori', 'HGST')
    if yas is not None:
        cols.setdefault('tarih', ts(an - yas))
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


def cikis(c):
    c.post('/cikis', data={'csrf': csrf(c)})


def uret(a, an, **kw):
    ayar = dict(a, GUN_SONU_SAAT='18:00', HATIRLATMA_SAATI='09:30', BEKLEYEN_OZET_SAAT=2, BEKLEYEN_OZET_PENCERE='08:00-20:00')
    ayar.update(kw.pop('ayar', {}))
    c = db.baglan(a['DB'])
    try:
        return hatirlatma.uret(c, ayar, simdi=lambda: an, yerel_tz=IST, tz=IST, **kw)
    finally:
        c.close()


def hat(a, ad=None):
    sql = "SELECT * FROM mesaj_bildirimleri WHERE tur='hatirlatma'" + (' AND kullanici_adi=?' if ad else '') + ' ORDER BY kullanici_adi,id'
    return sorgu(a, sql, *([ad] if ad else []))


# =============================================================== Bant hesabı (tek ölçü)
def test_bant_sinirlari_python_ve_sql_ayni(web):
    c, a = web
    an = SIMDI
    vakalar = [(timedelta(hours=23, minutes=59, seconds=59), 'bugun'), (timedelta(hours=24), '1-2'), (timedelta(hours=71, minutes=59), '1-2'),
               (timedelta(hours=72), '3-6'), (timedelta(hours=167, minutes=59, seconds=59), '3-6'), (timedelta(hours=168), '7+'),
               (timedelta(days=40), '7+'), (timedelta(minutes=1), 'bugun')]
    ids = {}
    for yas, kod in vakalar:
        assert bekleyen.bant_kodu(yas.total_seconds()) == kod, yas
        ids[ekle(a, yas=yas, an=an)] = kod
    con = db.baglan(a['DB'])
    try:
        satirlar = bekleyen.liste(con, ['OF'], an)
        for r in satirlar:
            assert bekleyen.bant_kodu(r['yas']) == ids[r['id']]
        o = bekleyen.ozet(con, ['OF'], an)
        assert o['bantlar'] == {'7+': 2, '3-6': 2, '1-2': 2, 'bugun': 2} and o['toplam'] == 8 and o['eski'] == 4
        assert o['en_eski_sn'] == 40 * 86400 and o['en_eski_bant'] == '7+'
        # Kayıtlar süzgeci aynı sınırları kullanır
        for kod, beklenen in (('bugun', 2), ('1-2', 2), ('3-6', 2), ('7+', 2), ('3+', 4)):
            sql, par = bekleyen.bant_sql(kod, bekleyen.an_metni(an))
            assert con.execute('SELECT COUNT(*) FROM kayitlar WHERE ' + sql, par).fetchone()[0] == beklenen, kod
        assert bekleyen.bant_sql('5', bekleyen.an_metni(an)) is None
    finally:
        con.close()
    # metinler
    assert bekleyen.sure_metni(10 * 86400 + 5) == '10 gün' and bekleyen.sure_metni(5 * 3600) == '5 saat' and bekleyen.sure_metni(30) == '1 dakika'
    assert bekleyen.ozet_cumlesi(24, 11, 10 * 86400) == 'Onayınızı bekleyen 24 kayıt var; 11 tanesi 3 günden eski (en eskisi 10 gün).'
    assert bekleyen.ozet_cumlesi(2, 0, 3600) == 'Onayınızı bekleyen 2 kayıt var (en eskisi 1 saat).'


def test_ilk_gorulme_tarihten_once_gelir(web):
    c, a = web
    kid = ekle(a, tarih=ts(SIMDI - timedelta(hours=1)), ilk_gorulme=ts(SIMDI - timedelta(days=8)))
    con = db.baglan(a['DB'])
    try:
        r = bekleyen.liste(con, ['OF'], SIMDI)[0]
        assert r['id'] == kid and bekleyen.bant_kodu(r['yas']) == '7+'
    finally:
        con.close()


# =============================================================== Sayfa: gruplama, sıra, yetki
def _sayfa_veri(a, an):
    return dict(
        of_on=ekle(a, 'OF', timedelta(days=10), an), of_dort=ekle(a, 'OF', timedelta(days=4), an), of_yeni=ekle(a, 'OF', timedelta(hours=2), an),
        ga_sekiz=ekle(a, 'GA', timedelta(days=8, hours=1), an, kategori='Bonus'), ga_bir=ekle(a, 'GA', timedelta(hours=30), an, kategori='Bonus'),
        pa_iki=ekle(a, 'PA', timedelta(days=2), an), of_onayli=ekle(a, 'OF', timedelta(days=9), an, kt=1),
        of_silik=ekle(a, 'OF', timedelta(days=9), an, silindi=1))


def _sira(html):
    return [int(x) for x in re.findall(r'class="kayit bo-satir" data-id="(\d+)"', html)]


def test_sayfa_gruplama_sira_ve_kapsam(web, monkeypatch):
    c, a = web
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(panel, '_su_an', lambda: an)
    v = _sayfa_veri(a, an)
    hesap(a, 'onayci', 'OF:oku,kt;GA:oku,kt;PA:oku')
    login(c, 'onayci')
    html = c.get('/bekleyen').get_data(as_text=True)
    # yalnız açık kt projeleri: PA yok; en eski projesi önce (OF 10 gün > GA 8 gün), proje içinde bantlar 7+ → bugün
    assert _sira(html) == [v['of_on'], v['of_dort'], v['of_yeni'], v['ga_sekiz'], v['ga_bir']]
    assert 'data-bo-proje="PA"' not in html and str(v['pa_iki']) not in re.findall(r'data-id="(\d+)"', html)
    assert html.index('data-bo-proje="OF"') < html.index('data-bo-proje="GA"')
    assert 'Projeye göre geciken' not in html  # süperadmin özeti yalnız süperadmin/sahip
    assert 'data-suzgec-anahtar="kp.bekleyen.onayci"' in html
    assert '<b data-bo-sayi="toplam">5</b>' in html and '<b data-bo-sayi="7+">2</b>' in html and '<b data-bo-sayi="3-6">1</b>' in html
    assert '<b data-bo-sayi="1-2">1</b>' in html and '<b data-bo-sayi="bugun">1</b>' in html
    assert 'Bekliyor</span>' not in html.split('id="kayit-sonuclari"')[1].split('id="modal"')[0]  # bu sayfada her şey bekliyor: hap yok
    assert 'id="modal"' in html and 'Panel.kayitSayfasi(\'bekleyen\')' in html and 'bekleyen.js' in html
    assert '<span class="menu-genis">Bekleyen onaylar</span><span class="menu-dar">Onaylar</span> <span class="menu-sayi" data-bekleyen-menu-sayi>5</span>' in html
    assert re.search(r'data-bo-onayla="%d"' % v['of_on'], html) and re.search(r'class="btn detay-dugme" data-kayit-id="%d"' % v['of_on'], html)
    # süperadmin: bütün projeler + geciken özeti (proje adminleriyle)
    cikis(c); login(c)
    html = c.get('/bekleyen').get_data(as_text=True)
    assert set(_sira(html)) == {v['of_on'], v['of_dort'], v['of_yeni'], v['ga_sekiz'], v['ga_bir'], v['pa_iki']}
    assert 'Projeye göre geciken' in html
    satir = re.search(r'<tr data-geciken-proje="OF">(.*?)</tr>', html).group(1)
    assert re.findall(r'<td class="sayi[^"]*">(\d+)</td>', satir) == ['3', '2', '1'] and 'onayci' in satir
    satir = re.search(r'<tr data-geciken-proje="PA">(.*?)</tr>', html).group(1)
    assert re.findall(r'<td class="sayi[^"]*">(\d+)</td>', satir) == ['1', '0', '0'] and '<td>—</td>' in satir  # PA'da proje admini yok


def test_goruntuleyici_ve_bos_durum(web):
    c, a = web
    hesap(a, 'okur', 'OF:oku')
    kid = ekle(a, 'OF', timedelta(days=5))
    login(c, 'okur')
    html = c.get('/bekleyen').get_data(as_text=True)
    assert 'Onay yetkiniz olan proje yok' in html and 'bekleyen.js' not in html
    assert 'data-bekleyen-menu' not in c.get('/').get_data(as_text=True)  # menüde yok
    assert c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '1'}).status_code == 403
    r = c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(kid)], 'deger': '1'}).json
    assert r['degisen'] == 0 and r['yetkisiz'] == 1
    cikis(c); login(c)
    c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(kid)], 'deger': '1'})
    assert 'Onay bekleyen kayıt yok. Harika!' in c.get('/bekleyen').get_data(as_text=True)


def test_proje_admini_yalniz_kendi_projesi(web):
    c, a = web
    hesap(a, 'ofadmin', 'OF:oku,kt;GA:oku')
    of_id = ekle(a, 'OF', timedelta(days=4)); ga_id = ekle(a, 'GA', timedelta(days=4))
    login(c, 'ofadmin')
    assert c.post('/kayit/%d/kt' % ga_id, data={'csrf': csrf(c), 'deger': '1'}).status_code == 403
    r = c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(of_id), str(ga_id)], 'deger': '1'}).json
    assert r['degisen'] == 1 and r['yetkisiz'] == 1 and r['ids'] == [of_id]
    assert c.get('/bekleyen/ozet.json').json['toplam'] == 0


# =============================================================== Onay, geri al, toplu (sürüm denetimi)
def test_satirda_onay_ve_geri_al(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    kid = ekle(a, 'OF', timedelta(days=4))
    login(c, 'onayci')
    assert c.get('/bildirim.json').json['bekleyen']['toplam'] == 1
    r = c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '1', 'surum': '1'}).json
    assert r['ok'] and r['kt'] == 1
    assert c.get('/bildirim.json').json['bekleyen'] is None  # zil satırı hemen kalkar
    assert c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '0', 'surum': '1'}).status_code == 409  # eski sürümle geri alınamaz
    r = c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '0', 'surum': '2'}).json  # "Geri al" = mevcut onay kaldırma yolu
    assert r['ok'] and r['kt'] == 0
    assert c.get('/bildirim.json').json['bekleyen']['toplam'] == 1
    islemler = [x['islem'] for x in sorgu(a, 'SELECT islem FROM denetim WHERE islem IN (\'onayla\',\'onay_kaldir\') ORDER BY id')]
    assert islemler == ['onayla', 'onay_kaldir']


def test_toplu_onay_bant_surum_denetimi_ve_geri_al(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    k1 = ekle(a, 'OF', timedelta(days=8)); k2 = ekle(a, 'OF', timedelta(days=9)); k3 = ekle(a, 'OF', timedelta(days=10))
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute('UPDATE kayitlar SET surum=surum+1 WHERE id=?', (k3,))  # başka biri bu arada düzenledi
    con.close()
    login(c, 'onayci')
    r = c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(k1), str(k2), str(k3)], 'deger': '1',
                                           'surumler': ['%d:1' % k1, '%d:1' % k2, '%d:1' % k3]}).json
    assert r['degisen'] == 2 and r['degismis'] == 1 and sorted(r['ids']) == [k1, k2] and 'bu arada' in r['mesaj']
    # JSON biçimi de kabul edilir; geri al (deger=0) yeni sürümlerle
    r = c.post('/kayitlar/toplu-kt', json={'ids': [k1, k2], 'deger': '0', 'surumler': {str(k1): 2, str(k2): 2}},
               headers={'X-CSRF': csrf(c)}).json
    assert r['degisen'] == 2 and r['kt'] == 0
    assert c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(k1)], 'surumler': ['x:y']}).status_code == 400
    # sürüm verilmeyen eski çağrı eskisi gibi çalışır
    assert c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(k3)], 'deger': '1'}).json['degisen'] == 1


def test_js_sayfa_ici_onay_ve_geri_al_yolu():
    js = (STATIC / 'bekleyen.js').read_text(encoding='utf-8')
    assert 'confirm(' not in js and 'toastGeriAl' in js and "'/kayitlar/toplu-kt'" in js and 'surumler' in js
    assert "'kp.bekleyen.'" in js and 'localStorage' in js and 'en_eski' in js and 'PARCA = 300' in js
    assert re.search(r"deger: '0', surum", js)  # tek kayıt geri al: mevcut onay kaldırma yolu
    panel_js = (STATIC / 'panel.js').read_text(encoding='utf-8')
    assert 'zilYenile:zilYenile' in panel_js and 'kayitPost:kayitPost' in panel_js


# =============================================================== Ana sayfa kartı = /bekleyen; zil; pencere yok
def test_ana_sayfa_karti_bekleyen_ile_ayni(web, monkeypatch):
    c, a = web
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(panel, '_su_an', lambda: an)
    _sayfa_veri(a, an)
    hesap(a, 'onayci', 'OF:oku,kt;GA:oku,kt;PA:oku')
    login(c, 'onayci')
    ana = c.get('/').get_data(as_text=True)
    oz = c.get('/bekleyen/ozet.json').json
    assert '<b data-bo-toplam>%d</b>' % oz['toplam'] in ana and oz['toplam'] == 5
    for kod, n in oz['bantlar'].items():
        assert re.search(r'data-bo-bant="%s"><span>[^<]+</span><b>%d</b>' % (re.escape(kod), n), ana), kod
    assert 'en eskisi 10 gün' in ana and 'Onaylamaya başla' in ana and '/bekleyen?bant=en_eski' in ana
    sayfa = c.get('/bekleyen').get_data(as_text=True)
    assert '<b data-bo-sayi="toplam">%d</b>' % oz['toplam'] in sayfa
    # eski yüzeyler yok
    for eski in ('Onay bekleyen kayıt</span>', 'gündür bekleyen', 'geciken-baglanti', 'data-kpi="bekleyen"', 'hatirlatma-popup',
                 'Hatırlatmalar (', 'Bekleyen kontroller hatırlatması', 'Kanıt Kontrolü'):
        assert eski not in ana, eski
    assert 'Liste karşılaştırma' in ana
    assert 'po-cip bekleyen' not in ana  # rapor çipindeki bekleyen sayısı ana sayfada yok
    assert 'po-cip bekleyen' in c.get('/rapor/personel').get_data(as_text=True)  # rapor sayfasında kalır
    # görüntüleyici: kart yok
    cikis(c); hesap(a, 'okur', 'OF:oku'); login(c, 'okur')
    assert 'data-bekleyen-kart' not in c.get('/').get_data(as_text=True)


def test_zil_tek_satir_ve_yenilenir(web, monkeypatch):
    c, a = web
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(panel, '_su_an', lambda: an)
    hesap(a, 'onayci', 'OF:oku,kt')
    eski = ekle(a, 'OF', timedelta(days=10), an); ekle(a, 'OF', timedelta(days=4), an); yeni = ekle(a, 'OF', timedelta(hours=1), an)
    login(c, 'onayci')
    d = c.get('/bildirim.json').json
    assert d['bekleyen'] == dict(toplam=3, eski=2, en_eski_sn=10 * 86400, en_eski_gun=10, en_eski_metni='10 gün',
                                 bantlar={'7+': 1, '3-6': 1, '1-2': 0, 'bugun': 1},
                                 metin='Onayınızı bekleyen 3 kayıt var; 2 tanesi 3 günden eski (en eskisi 10 gün).', url='/bekleyen?bant=en_eski')
    c.post('/kayit/%d/kt' % eski, data={'csrf': csrf(c), 'deger': '1'})
    assert c.get('/bildirim.json').json['bekleyen']['metin'] == 'Onayınızı bekleyen 2 kayıt var; 1 tanesi 3 günden eski (en eskisi 4 gün).'
    base = (TEMPLATES / 'base.html').read_text(encoding='utf-8')
    assert 'id="bildirim-bekleyen"' in base and 'hatirlatma-popup' not in base and 'bildirim-hp-ac' not in base
    js = (STATIC / 'panel.js').read_text(encoding='utf-8')
    for eski_kod in ('hpAc', 'hatirlatma-popup', 'kp.hpGosterildi', 'Hatırlatmalar (', 'pencereAcarMi'):
        assert eski_kod not in js, eski_kod
    assert "n.tur!=='hatirlatma'" in js and 'bildirim-bekleyen' in js
    html = c.get('/').get_data(as_text=True)
    assert 'hp-perde' not in html and 'role="dialog" aria-modal="true" aria-labelledby="hp-baslik"' not in html
    assert yeni


def test_bildirim_hedefleri(web):
    c, a = web
    login(c)
    with panel.app.test_request_context('/'):
        from flask import g
        g.yk = {'admin': True, 'projeler': {}}
        for olay in ('gunluk:2026-11-26', 'bekleyen-ozet:2026-11-26 10:00', 'gun-sonu:2026-11-26'):
            assert panel._bildirim_hedef({'olay': olay, 'proje': 'OF', 'ozet': True}) == '/bekleyen?bant=en_eski'
        assert panel._bildirim_hedef({'olay': 'hatirlatma-ozet:OF:2026-11-26', 'proje': 'OF', 'ozet': True}) == '/bekleyen?proje=OF'


# =============================================================== Hatırlatma politikası
def test_varsayilan_kayit_basina_satir_yok(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    ekle(a, 'OF', timedelta(days=5), SIMDI)
    r = uret(a, SIMDI.replace(hour=8, minute=0), ayar={'HATIRLATMA_SAAT': 2})
    assert r['durum'] == 'kapalı' and r['hatirlatma'] == 0 and r['saat']['durum'] == 'kapalı'
    assert [x for x in hat(a) if x['olay'].startswith(('hatirlatma:', 'hatirlatma-saat'))] == []
    assert 'Kayıt başına hatırlatma: kapalı' in hatirlatma.rapor_metni(r)


def test_kayit_bazli_acikken_suparadmin_almaz(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    ekle(a, 'OF', timedelta(days=5), SIMDI)
    r = uret(a, SIMDI.replace(hour=8), bugun=SIMDI.date(), ayar={'HATIRLATMA_KAYIT_BAZLI': '1', 'HATIRLATMA_GUN': 3})
    assert r['hatirlatma'] == 1
    alicilar = {x['kullanici_adi'] for x in hat(a) if x['olay'].startswith('hatirlatma:')}
    assert alicilar == {'onayci'}  # testadmin (süperadmin) kayıt başına satır almaz


def test_gunluk_satir_gunde_bir_ve_saat(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt'); hesap(a, 'gaci', 'GA:oku,kt')
    dokuz = SIMDI.replace(hour=9)
    ekle(a, 'OF', timedelta(days=10), dokuz); ekle(a, 'OF', timedelta(days=4), dokuz); ekle(a, 'OF', timedelta(hours=3), dokuz)
    ekle(a, 'GA', timedelta(hours=5), dokuz)  # GA'da 1 günden eski yok: gaci satır almaz
    r = uret(a, SIMDI.replace(hour=9, minute=29))
    assert r['gunluk']['durum'] == 'saati gelmedi' and hat(a) == []
    r = uret(a, SIMDI.replace(hour=9, minute=31))
    assert r['gunluk']['bildirim'] == 1 and r['gunluk']['bos'] == 1
    satir = [x for x in hat(a, 'onayci') if x['olay'].startswith('gunluk:')]
    assert len(satir) == 1 and satir[0]['olay'] == 'gunluk:2026-11-26'
    assert satir[0]['metin'] == 'Onayınızı bekleyen 3 kayıt var; 2 tanesi 3 günden eski (en eskisi 10 gün).'
    assert hat(a, 'gaci') == [] and hat(a, 'testadmin') == []  # süperadmin varsayılanı gün sonu
    # aynı gün ikinci çalışma yeni satır yazmaz
    assert uret(a, SIMDI.replace(hour=10, minute=0))['gunluk']['bildirim'] == 0 and len(hat(a, 'onayci')) == 1
    # ertesi gün yeni satır öncekinin YERİNE geçer
    ertesi = SIMDI + timedelta(days=1)
    assert uret(a, ertesi.replace(hour=9, minute=40))['gunluk']['bildirim'] == 2  # GA kaydı da artık 1 günden eski
    assert [x['olay'] for x in hat(a, 'gaci')] == ['gunluk:2026-11-27']
    satirlar = hat(a, 'onayci')
    assert [x['olay'] for x in satirlar] == ['gunluk:2026-11-27'] and 'en eskisi 11 gün' in satirlar[0]['metin']
    # saat penceresi geçtiyse (12:30 sonrası) o gün gönderilmez
    assert uret(a, (SIMDI + timedelta(days=2)).replace(hour=13))['gunluk']['durum'] == 'bugünün saati geçti'
    # kapalı
    assert uret(a, SIMDI.replace(hour=10), ayar={'HATIRLATMA_SAATI': '0'})['gunluk']['durum'] == 'kapalı'


def test_ozet_ve_gun_sonu_tercihe_gore_ve_yerine_gecer(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt'); hesap(a, 'ikisaat', 'OF:oku,kt'); hesap(a, 'okur', 'OF:oku')
    con = db.baglan(a['DB'])
    bekleyen.tercih_yaz(con, 'ikisaat', '2saat'); con.close()
    ekle(a, 'OF', timedelta(days=4), SIMDI)
    r = uret(a, SIMDI.replace(hour=10, minute=5))
    assert r['bekleyen_ozet']['bildirim'] == 1
    assert [x['kullanici_adi'] for x in hat(a) if x['olay'].startswith('bekleyen-ozet:')] == ['ikisaat']
    uret(a, SIMDI.replace(hour=12, minute=5))
    ozet = [x for x in hat(a, 'ikisaat') if x['olay'].startswith('bekleyen-ozet:')]
    assert [x['olay'] for x in ozet] == ['bekleyen-ozet:2026-11-26 12:00']  # birikmez: önceki silindi
    assert ozet[0]['metin'].startswith('Onayınızı bekleyen 1 kayıt var; 1 tanesi 3 günden eski (en eskisi 4 gün).')
    # gün sonu: süperadmin (varsayılan) alır, proje adminleri (varsayılan günlük) almaz, görüntüleyici almaz
    r = uret(a, SIMDI.replace(hour=18, minute=5))
    assert r['gun_sonu']['bildirim'] == 1
    gs = [x for x in hat(a) if x['olay'].startswith('gun-sonu:')]
    assert [x['kullanici_adi'] for x in gs] == ['testadmin']
    assert gs[0]['metin'].startswith('Gün sonu 26.11.2026: onay bekleyen 1 kayıt var; 1 tanesi 3 günden eski (en eskisi 4 gün).')
    assert 'saatten uzun' not in gs[0]['metin']
    # GUN_SONU_ALICILAR ek alıcı; ertesi gün satır öncekinin yerine geçer
    uret(a, (SIMDI + timedelta(days=1)).replace(hour=18, minute=5), ayar={'GUN_SONU_ALICILAR': 'onayci'})
    gs = [(x['kullanici_adi'], x['olay']) for x in hat(a) if x['olay'].startswith('gun-sonu:')]
    assert sorted(gs) == [('onayci', 'gun-sonu:2026-11-27'), ('testadmin', 'gun-sonu:2026-11-27')]
    # yeni satır öncekinden SONRA eklenir: numarası yenidir (tarayıcı yeni özeti "görülmüş" saymaz, kart ve ses gelir)
    once_id = [x['id'] for x in hat(a, 'ikisaat')][0]
    uret(a, (SIMDI + timedelta(days=1)).replace(hour=10, minute=5))
    yeni = [x for x in hat(a, 'ikisaat') if x['olay'].startswith('bekleyen-ozet:')]
    assert len(yeni) == 1 and yeni[0]['id'] > once_id
    # kişi tercihi 'hiç': hiçbir satır
    con = db.baglan(a['DB']); bekleyen.tercih_yaz(con, 'testadmin', 'hic'); con.close()
    uret(a, (SIMDI + timedelta(days=2)).replace(hour=18, minute=5))
    assert not [x for x in hat(a, 'testadmin') if x['olay'] == 'gun-sonu:2026-11-28']
    assert 'okur' not in {x['kullanici_adi'] for x in hat(a)}


def test_tercih_sayfasi_ve_kayit(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    login(c, 'onayci')
    html = c.get('/sifre').get_data(as_text=True)
    assert 'Bekleyen hatırlatması' in html and 'value="gunluk" checked' in html and 'saat 09:30' in html
    for kod in ('gunluk', '2saat', 'gun_sonu', 'hic'):
        assert 'value="%s"' % kod in html
    assert c.post('/profil/hatirlatma', data={'csrf': csrf(c), 'hatirlatma': 'yanlis'}).status_code == 400
    r = c.post('/profil/hatirlatma', data={'csrf': csrf(c), 'hatirlatma': 'hic'})
    assert r.status_code == 302 and r.headers['Location'].endswith('/sifre#bekleyen-hatirlatma')
    assert 'value="hic" checked' in c.get('/sifre').get_data(as_text=True)
    assert sorgu(a, "SELECT eski,yeni FROM denetim WHERE islem='hatirlatma_tercih'") == [{'eski': None, 'yeni': 'hic'}]
    cikis(c); hesap(a, 'okur', 'OF:oku'); login(c, 'okur')
    assert 'Bekleyen hatırlatması' not in c.get('/sifre').get_data(as_text=True)
    cikis(c); login(c)
    assert 'value="gun_sonu" checked' in c.get('/sifre').get_data(as_text=True)  # süperadmin varsayılanı


def test_varsayilan_tercih_ayari(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    ekle(a, 'OF', timedelta(days=4), SIMDI)
    r = uret(a, SIMDI.replace(hour=10, minute=5), ayar={'HATIRLATMA_VARSAYILAN': '2saat'})
    assert r['gunluk']['durum'] == 'alıcı yok' and r['bekleyen_ozet']['bildirim'] == 1
    assert hatirlatma.ayarlar(dict(a, HATIRLATMA_VARSAYILAN='saçma'))['varsayilan'] == 'gunluk'


# =============================================================== Göç
def test_goc_eski_satirlari_okundu_sayar(web):
    c, a = web
    kid = ekle(a, 'OF', timedelta(days=5))
    con = db.baglan(a['DB'])
    try:
        with db.transaction(con):
            for olay in ('hatirlatma:%d:2026-11-20' % kid, 'hatirlatma-ozet:OF:2026-11-20', 'hatirlatma-saat:%d' % kid,
                         'hatirlatma-saat-ozet:OF:2026-11-20 10:00', 'bekleyen-ozet:2026-11-20 10:00', 'gun-sonu:2026-11-20'):
                con.execute("INSERT INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES('testadmin',?,"
                            "'OF',?,'hatirlatma','sistem','x',?)", (kid, olay, db.simdi()))
            con.execute("INSERT INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES('testadmin',?,'OF',"
                        "'yorum:1','yorum','x','soru',?)", (kid, db.simdi()))
            con.execute("DELETE FROM ayarlar WHERE anahtar=?", (bekleyen.BAYRAK,))
        bekleyen._HAZIR.clear()
        assert not db._ready(con)
    finally:
        con.close()
    con = db.baglan(a['DB'])  # açılışta göç
    try:
        assert db.ayar_al(con, bekleyen.BAYRAK) == '1'
        assert con.execute("SELECT COUNT(*) FROM mesaj_bildirimleri WHERE tur='hatirlatma' AND okundu=0").fetchone()[0] == 0
        assert con.execute("SELECT okundu FROM mesaj_bildirimleri WHERE tur='yorum'").fetchone()[0] == 0  # başka türlere dokunulmaz
        assert con.execute("SELECT COUNT(*) FROM mesaj_bildirimleri").fetchone()[0] == 7  # silinmez
        assert con.execute("SELECT name FROM sqlite_master WHERE name='bekleyen_tercih'").fetchone()
        assert bekleyen.goc(con) == 0  # ikinci kez: değişen yok
    finally:
        con.close()


# =============================================================== Kayıtlar "Bekleme süresi", menü, ifadeler
def test_kayitlar_bekleme_suresi_suzgeci(web, monkeypatch):  # 2.5.4 (K2): Kayıtlar varsayılanı bu ay; bu testin kayıtları tarihsiz / günlerce eski → tüm tarihler açıkça istenir
    c, a = web
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(panel, '_su_an', lambda: an)
    v = _sayfa_veri(a, an)
    login(c)
    html = c.get('/kayitlar?donem=hepsi&durum=bekleyen').get_data(as_text=True)
    assert '<span>Bekleme süresi</span><select id="filtre-bant" name="bant"' in html and 'En az … gündür bekleyen' not in html
    def idler(url):
        return set(int(x) for x in re.findall(r'<tr class="kayit [^"]*" data-id="(\d+)"', c.get(url).get_data(as_text=True)))
    assert idler('/kayitlar?donem=hepsi&durum=bekleyen&bant=7%2B') == {v['of_on'], v['ga_sekiz']}
    assert idler('/kayitlar?donem=hepsi&durum=bekleyen&bant=3-6') == {v['of_dort']}
    assert idler('/kayitlar?donem=hepsi&durum=bekleyen&bant=3%2B') == {v['of_on'], v['ga_sekiz'], v['of_dort']}
    assert idler('/kayitlar?donem=hepsi&durum=bekleyen&bant=bugun') == {v['of_yeni']}
    assert idler('/kayitlar?donem=hepsi&durum=bekleyen&bant=1-2') == {v['ga_bir'], v['pa_iki']}
    assert idler('/kayitlar?donem=hepsi&durum=bekleyen&bekleme=3') == {v['of_on'], v['ga_sekiz'], v['of_dort']}  # eski bağlantı: geçen süre
    html = c.get('/kayitlar?donem=hepsi&durum=bekleyen&bant=3-6').get_data(as_text=True)
    assert 'bekleme süresi: 3–6 gün' in html and '<option value="3-6" selected>' in html


def test_menu_ve_ifade_taramasi(web):
    c, a = web
    login(c)
    html = c.get('/').get_data(as_text=True)
    assert '>Liste karşılaştırma</span><span class="menu-dar">Karşılaştırma</span></a>' in html and 'Kanıt Kontrolü' not in html  # 2.6.0-S5: dar ekranda kısa etiket
    assert c.get('/excel-kontrol').status_code == 200  # adres değişmedi
    yasak = ('3 gündür bekleyen', "Bu ID'nin kontrolü", 'Bekleyen kontroller hatırlatması', 'gündür bekleyen:')
    for yol in list(TEMPLATES.glob('*.html')) + list((ROOT / 'app').glob('*.py')) + [STATIC / 'panel.js', STATIC / 'bekleyen.js']:
        metin = yol.read_text(encoding='utf-8')
        for y in yasak:
            assert y not in metin, (yol.name, y)
    from app import ayarlar
    satir = {x.ad: x for x in ayarlar.KAYIT}
    assert satir['HATIRLATMA_KAYIT_BAZLI'].varsayilan == '0' and satir['HATIRLATMA_SAATI'].varsayilan == '09:30'
    assert satir['BEKLEYEN_OZET_SAAT'].varsayilan == '2' and satir['HATIRLATMA_VARSAYILAN'].varsayilan == 'gunluk'
    assert all(len(x.yardim) <= 160 for x in ayarlar.KAYIT if x.grup in ('Hatırlatmalar', 'Eski kayıt başına hatırlatma'))


# =============================================================== Tarayıcı (Node + Playwright yoksa atlanır)
def _playwright_var():
    import shutil
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _bos_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayici_bekleyen_onaylar(web):
    from io import BytesIO
    from PIL import Image
    from waitress.server import create_server
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt;GA:oku,kt;PA:oku')
    an = datetime.now().replace(microsecond=0)
    renkler = [(220, 38, 38), (22, 163, 74), (37, 99, 235)]
    yaslar = [timedelta(days=10), timedelta(days=9), timedelta(days=8), timedelta(days=7, hours=1), timedelta(days=5), timedelta(days=4),
              timedelta(days=3, hours=2), timedelta(days=2), timedelta(hours=40), timedelta(hours=26), timedelta(hours=20), timedelta(hours=5),
              timedelta(hours=2), timedelta(minutes=40)]
    for i, yas in enumerate(yaslar):
        yol = Path(a['GORSEL_KLASOR']) / ('b%d.png' % i)
        Image.new('RGB', (64, 48), renkler[i % 3]).save(yol, 'PNG')
        # bot gibi GORSEL_KLASOR'e göre göreli ad yazılır (sayfa görseli Kayıtlar'daki gibi o klasörden çözer)
        ekle(a, ('OF', 'GA', 'PA')[i % 3], yas, an, gorsel_dosya=yol.name, uye_id='0050%02d' % i, ekleyen_ad=('ayse', 'mehmet', 'zeynep')[i % 3],
             kategori=('HGST', 'Bonus', 'Çekim')[i % 2])
    port = _bos_port()
    sunucu = create_server(panel.app, host='127.0.0.1', port=port, threads=4)
    th = threading.Thread(target=sunucu.run, daemon=True); th.start()
    try:
        ekran = os.environ.get('KANIT_EKRAN', '/tmp/kanit-ekran/p250-D')
        Path(ekran).mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PANEL_URL='http://127.0.0.1:%d' % port, EKRAN_KLASOR=ekran)
        r = subprocess.run(['node', str(Path(__file__).with_name('bekleyen_tarayici.js'))], env=env, capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-4000:]
        assert 'TAMAM' in r.stdout
    finally:
        sunucu.close()


# =============================================================== Düzeltme turu: sınır bant başına, hayalet rozet, ek alıcılar
def _sinir_tohum(a, an):
    """OF'de 7 adet 10 günlük (5 HGST + 2 Bonus) ve 2 adet 4 günlük; GA'da 3 adet 1–3 saatlik kayıt (hepsi en yenilerdir)."""
    ids = dict(of_eski=[], of_dort=[], ga=[])
    for i in range(7):
        ids['of_eski'].append(ekle(a, 'OF', timedelta(days=10, minutes=i), an, kategori='Bonus' if i in (1, 5) else 'HGST'))
    for i in range(2):
        ids['of_dort'].append(ekle(a, 'OF', timedelta(days=4, minutes=i), an))
    for i in range(3):
        ids['ga'].append(ekle(a, 'GA', timedelta(hours=1 + i), an))
    return ids


def test_sinir_bant_basina_her_proje_ve_bant_gorunur(web, monkeypatch):
    c, a = web
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(panel, '_su_an', lambda: an)
    monkeypatch.setattr(bekleyen, 'GRUP_SINIRI', 3)
    ids = _sinir_tohum(a, an)
    login(c)
    html = c.get('/bekleyen').get_data(as_text=True)
    gorunen = [int(x) for x in re.findall(r'data-id="(\d+)"', html)]
    # her proje × bant en eski 3 kaydını gösterir: GA (en yeni kayıtlar) ve OF 3–6 bandı sayfadan düşmez
    assert 'data-bo-proje="GA"' in html and set(ids['ga']) <= set(gorunen)
    assert set(ids['of_dort']) <= set(gorunen) and [x for x in gorunen if x in ids['of_eski']] == ids['of_eski'][6:3:-1]
    # çipler, proje başlığı, bant başlığı ve menü sunucudaki GERÇEK toplamı yazar
    assert '<b data-bo-sayi="toplam">12</b>' in html and '<b data-bo-sayi="7+">7</b>' in html and '<b data-bo-sayi="bugun">3</b>' in html
    assert re.search(r'data-bo-proje="OF".*?<b data-bo-proje-sayi>9</b>', html, re.S)
    assert re.search(r'data-bo-bant="7\+">\s*<h3[^>]*><span class="bo-bant-ad">7\+ gün</span> <span class="bo-bant-sayi" data-bo-bant-sayi>7</span>', html)
    assert 'data-bekleyen-menu-sayi>12<' in html
    # bantta kalanlar için not + Kayıtlar bağlantısı; toplu onay düğmesi yalnız sayfadakileri sayar
    assert 'Bu bantta en eski 3 kayıt gösteriliyor; 4 kayıt daha var.' in html
    assert '/kayitlar?proje=OF&amp;durum=bekleyen&amp;bant=7%2B' in html or '/kayitlar?proje=OF&amp;durum=bekleyen&amp;bant=7+' in html
    assert re.search(r'data-bo-proje="OF".*?<span data-bo-toplu-sayi>5</span>', html, re.S)
    import html as _html
    gm = json.loads(_html.unescape(re.search(r"data-gosterilmeyen='([^']*)'", html).group(1)))
    assert sum(x['n'] for x in gm) == 4 and {(x['p'], x['b']) for x in gm} == {('OF', '7+')}
    # gösterilen + gösterilmeyen kategori sayıları gerçek dağılımla aynı (JS süzgeçte bunları toplar)
    kat = {}
    for x in gm:
        kat[x['k']] = kat.get(x['k'], 0) + x['n']
    for m in re.finditer(r'data-proje="OF" data-bant="7\+" data-kategori="([^"]*)"', html):
        kat[m.group(1)] = kat.get(m.group(1), 0) + 1
    assert kat == {'HGST': 5, '__manuel__': 2}  # 2.5.1 (H): katalogda olmayan 'Bonus' Manuel kayıt işaretiyle sayılır
    # ana sayfa kartı, zil ve /bekleyen aynı sayıyı söyler
    ana = c.get('/').get_data(as_text=True)
    assert '<b data-bo-toplam>12</b>' in ana and c.get('/bildirim.json').json['bekleyen']['toplam'] == 12
    js = (STATIC / 'bekleyen.js').read_text(encoding='utf-8')
    assert "getAttribute('data-gosterilmeyen')" in js and 'yaz(menu, kalanN)' in js and 'yaz(menu, kalan.length)' not in js


def test_sinir_altinda_not_ve_veri_yok(web, monkeypatch):
    c, a = web
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(panel, '_su_an', lambda: an)
    _sinir_tohum(a, an)
    login(c)
    html = c.get('/bekleyen').get_data(as_text=True)
    assert 'bo-bant-eksik' not in html and 'class="kucukyazi bo-eksik"' not in html
    assert "data-gosterilmeyen='[]'" in html and len(re.findall(r'data-id="\d+"', html)) == 12


def test_zil_rozeti_bekleyen_bitince_hayalet_kalmaz(web, monkeypatch):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    kid = ekle(a, 'OF', timedelta(days=4), SIMDI)
    uret(a, SIMDI.replace(hour=9, minute=40))
    assert [x['olay'] for x in hat(a, 'onayci')] == ['gunluk:2026-11-26']
    monkeypatch.setattr(panel, '_su_an', lambda: SIMDI.replace(hour=9, minute=45))
    login(c, 'onayci')
    d = c.get('/bildirim.json').json
    assert d['bekleyen']['toplam'] == 1 and d['okunmamis'] == 1
    assert c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '1'}).status_code == 200
    d = c.get('/bildirim.json').json
    assert d['bekleyen'] is None and d['okunmamis'] == 0 and not [n for n in d['bildirimler'] if n['tur'] == 'hatirlatma']
    assert [x['okundu'] for x in hat(a, 'onayci')] == [1]  # satır silinmez, Bildirimler sayfasında kalır
    # gün sonu satırı (tarihli özet) okundu sayılmaz; sabit satır yokken zil onu normal satır olarak listeler (JS: katla)
    ekle(a, 'OF', timedelta(days=4), SIMDI)
    uret(a, SIMDI.replace(hour=18, minute=5))
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute('UPDATE kayitlar SET kt=1')
    con.close()
    cikis(c); login(c)
    d = c.get('/bildirim.json').json
    assert d['bekleyen'] is None and d['okunmamis'] == 1 and [n['tur'] for n in d['bildirimler']] == ['hatirlatma']
    js = (STATIC / 'panel.js').read_text(encoding='utf-8')
    assert "var katla=!!sonBekleyen" in js and "items=katla?tumu.filter(function(n){return n.tur!=='hatirlatma';}):tumu" in js
    assert 'hatOkunmamis=katla?' in js and 'bekleyenKartiniYenile(data.bekleyen)' in js


def test_gun_sonu_ek_alici_gorebildigi_projeleri_alir(web):
    c, a = web
    hesap(a, 'mudur', 'OF:oku;GA:oku')
    ekle(a, 'OF', timedelta(days=4), SIMDI); ekle(a, 'PA', timedelta(days=4), SIMDI)
    r = uret(a, SIMDI.replace(hour=18, minute=5), ayar={'GUN_SONU_ALICILAR': 'mudur'})
    assert r['gun_sonu']['bildirim'] == 2  # testadmin (varsayılan) + mudur
    satir = [x for x in hat(a, 'mudur') if x['olay'] == 'gun-sonu:2026-11-26']
    assert len(satir) == 1 and 'onay bekleyen 1 kayıt var' in satir[0]['metin'] and satir[0]['proje'] == 'OF'  # PA'yı görmez
    # ONAYSIZ_GORUNUM=gizle: onay yetkisi olmayan projelerin onaysızlarını görmediği için satır yok
    r = uret(a, (SIMDI + timedelta(days=1)).replace(hour=18, minute=5), ayar={'GUN_SONU_ALICILAR': 'mudur', 'ONAYSIZ_GORUNUM': 'gizle'})
    assert not [x for x in hat(a, 'mudur') if x['olay'] == 'gun-sonu:2026-11-27']
    # kişi kendisi 'Hiç' seçtiyse ek alıcı listesi bunu ezmez
    con = db.baglan(a['DB']); bekleyen.tercih_yaz(con, 'mudur', 'hic'); con.close()
    uret(a, (SIMDI + timedelta(days=2)).replace(hour=18, minute=5), ayar={'GUN_SONU_ALICILAR': 'mudur'})
    assert not [x for x in hat(a, 'mudur') if x['olay'] == 'gun-sonu:2026-11-28']


def test_liste_karsilastirma_adi_her_yerde(web):
    c, a = web
    login(c)
    for yol in ('/excel-kontrol', '/disa-aktar', '/bot'):
        html = c.get(yol).get_data(as_text=True)
        assert 'Kanıt Kontrolü' not in html, yol
    assert '<h1 id="kanit-kontrol-baslik">Liste karşılaştırma</h1>' in c.get('/excel-kontrol').get_data(as_text=True)


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayici_sinir_ustunde_sayilar(web, monkeypatch):
    """Sınırın üstünde (GRUP_SINIRI=3) JS sayıları DOM satırlarından değil sunucu toplamından türetir: ana sayfa kartı = çip = menü."""
    from waitress.server import create_server
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt;GA:oku,kt')
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(bekleyen, 'GRUP_SINIRI', 3)
    _sinir_tohum(a, an)
    port = _bos_port()
    sunucu = create_server(panel.app, host='127.0.0.1', port=port, threads=4)
    th = threading.Thread(target=sunucu.run, daemon=True); th.start()
    try:
        env = dict(os.environ, PANEL_URL='http://127.0.0.1:%d' % port,
                   EKRAN_KLASOR=os.environ.get('KANIT_EKRAN', '/tmp/kanit-ekran/p250-D'))
        r = subprocess.run(['node', str(Path(__file__).with_name('bekleyen_sinir_tarayici.js'))], env=env, capture_output=True, text=True,
                           timeout=180)
        assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-4000:]
        assert 'TAMAM' in r.stdout
    finally:
        sunucu.close()


# =============================================================== Son inceleme düzeltmeleri (2. tur)
def _gosterilmeyen_kok(html):
    """#kayit-sonuclari açılış etiketindeki data-gosterilmeyen (yoksa None) ve #bekleyen-sayfa'da kalıp kalmadığı."""
    import html as _html
    kok = re.search(r'<div id="kayit-sonuclari"[^>]*>', html).group(0)
    m = re.search(r"data-gosterilmeyen='([^']*)'", kok)
    sayfa_etiketi = re.search(r'<div [^>]*id="bekleyen-sayfa"[^>]*>', html).group(0)
    return (json.loads(_html.unescape(m.group(1))) if m else None), ('data-gosterilmeyen' in sayfa_etiketi)


def test_gosterilmeyen_sayilar_sonuc_alaninda_ve_yenilenir(web, monkeypatch):
    """"Sonuçları yenile" yalnız #kayit-sonuclari'yı değiştirir: gizli sayılar o alanın içinde gelmeli ve her istekte güncel olmalı."""
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt;GA:oku,kt')
    an = datetime.now().replace(microsecond=0)
    monkeypatch.setattr(panel, '_su_an', lambda: an)
    monkeypatch.setattr(bekleyen, 'GRUP_SINIRI', 3)
    ids = _sinir_tohum(a, an)
    login(c)
    gm, sayfada = _gosterilmeyen_kok(c.get('/bekleyen').get_data(as_text=True))
    assert gm is not None and not sayfada, 'gizli sayılar #kayit-sonuclari üzerinde olmalı (yenilemede yeni değer gelsin)'
    assert sum(x['n'] for x in gm) == 4 and {(x['p'], x['b']) for x in gm} == {('OF', '7+')}
    # başka bir kişi sayfadaki en eski iki OF kaydını onaylar
    c2 = panel.app.test_client()
    login(c2, 'onayci')
    for kid in ids['of_eski'][6:4:-1]:
        assert c2.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c2), 'deger': '1'}).status_code == 200
    html = c.get('/bekleyen', headers={'X-Requested-With': 'XMLHttpRequest'}).get_data(as_text=True)
    gm, _ = _gosterilmeyen_kok(html)
    gorunen = [int(x) for x in re.findall(r'data-id="(\d+)"', html)]
    assert sum(x['n'] for x in gm) == 2 and len(gorunen) == 8  # OF 7+ bandında 5 bekleyen: 3 sayfada, 2 gizli
    assert sum(x['n'] for x in gm) + len(gorunen) == c.get('/bildirim.json').json['bekleyen']['toplam'] == 10
    js = (STATIC / 'bekleyen.js').read_text(encoding='utf-8')
    assert "kokAl().getAttribute('data-gosterilmeyen')" in js and "sayfa.getAttribute('data-gosterilmeyen')" not in js


def test_gun_sonu_listesindeki_okuyan_tercih_kartini_gorur(web, monkeypatch):
    """GUN_SONU_ALICILAR'daki yalnız okuyan kişi Şifre sayfasında kartı görür ve 'Hiç' ile gün sonunu kapatabilir."""
    c, a = web
    hesap(a, 'mudur', 'OF:oku')
    ekle(a, 'OF', timedelta(days=4), SIMDI)
    monkeypatch.setitem(a, 'GUN_SONU_ALICILAR', 'mudur')
    login(c, 'mudur')
    html = c.get('/sifre').get_data(as_text=True)
    assert 'id="bekleyen-hatirlatma"' in html and 'görebildiğiniz projelerin gün sonu özeti' in html
    assert 'value="gun_sonu" checked' in html and 'value="hic"' in html
    assert 'value="gunluk"' not in html and 'value="2saat"' not in html  # onay kapsamı yok: bu seçenekler bir şey göndermez
    r = c.post('/profil/hatirlatma', data={'csrf': csrf(c), 'hatirlatma': 'hic'})
    assert r.status_code == 302
    assert 'value="hic" checked' in c.get('/sifre').get_data(as_text=True)
    uret(a, SIMDI.replace(hour=18, minute=5), ayar={'GUN_SONU_ALICILAR': 'mudur'})
    assert not [x for x in hat(a, 'mudur') if x['olay'].startswith('gun-sonu:')]
    # listede olmayan yalnız okuyan kişi kartı görmez (davranış aynı)
    monkeypatch.delitem(a, 'GUN_SONU_ALICILAR')
    assert 'id="bekleyen-hatirlatma"' not in c.get('/sifre').get_data(as_text=True)
