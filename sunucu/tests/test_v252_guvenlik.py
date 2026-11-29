# -*- coding: utf-8 -*-
"""2.5.2 — Tarayıcı araçlarıyla (F12 / İncele) yapılabilecek kurcalamalara karşı sunucu tarafı denetimler.

İnceleme kilidi (app/kilit.py):
- Hareketsizlik sınırı (INCELEME_KILIT_DK) artık sunucuda da uygulanır: yalnız nabız (nabiz=1) gönderen, fare / klavye hareketi
  bildirmeyen (hareket=1 yok) bir betik kilidi bu süreden uzun tutamaz; süre dolunca nabız kilidi bırakır.
- Bir kişi aynı anda en çok kilit.KILIT_EN_COK (3) kayıt kilitleyebilir; yeni kilit alınca en eski kilitleri bırakılır. Böylece bir
  proje admini konsoldan döngüyle projedeki tüm kayıtları kilitleyip diğer adminlerin işini durduramaz.
"""
from datetime import datetime, timedelta

from app import kilit
from test_v251_g import ONAYCI, hesap, istemci, kayit, post, sorgu
from test_web import web  # noqa: F401  (fixture)

JSON = {'Accept': 'application/json', 'X-Requested-With': 'XMLHttpRequest'}


def _kur(web):
    c, a = web
    hesap(a, 'ayse', ONAYCI, 'Ayşe Yılmaz')
    hesap(a, 'mehmet', ONAYCI, 'Mehmet Kaya')
    return a


def _zaman(monkeypatch, an):
    monkeypatch.setattr(kilit, '_simdi', lambda: an)


def test_yalniz_nabizla_kilit_hareketsizlik_suresinden_uzun_tutulamaz(web, monkeypatch):
    a = _kur(web)
    kid = kayit(a)
    cm, ca = istemci('mehmet'), istemci('ayse')
    bas = datetime.now()
    _zaman(monkeypatch, bas)
    assert post(cm, '/kayit/%d/kilit' % kid).json['kilit']['alindi']
    # DevTools döngüsü: 60 sn'de bir yalnız nabiz=1, hiç hareket bildirmeden 30 dakika
    for adim in range(1, 31):
        _zaman(monkeypatch, bas + timedelta(seconds=60 * adim))
        post(cm, '/kayit/%d/kilit' % kid, nabiz='1')
    j = ca.get('/kayit/%d/kilit' % kid, headers=JSON).json
    assert not (j['kilit']['var'] and j['kilit']['kullanici_adi'] == 'mehmet'), j
    r = post(ca, '/kayitlar/toplu-kt', ids=[str(kid)], deger='1')
    assert r.status_code == 200 and r.json['degisen'] == 1 and r.json['kilitli'] == 0, r.json


def test_hareket_bildiren_gercek_kullanici_kilidi_korur(web, monkeypatch):
    a = _kur(web)
    kid = kayit(a)
    cm = istemci('mehmet')
    bas = datetime.now()
    _zaman(monkeypatch, bas)
    assert post(cm, '/kayit/%d/kilit' % kid).json['kilit']['alindi']
    for adim in range(1, 61):  # 30 dakika, 30 sn'de bir nabız; kullanıcı arada fareyi oynatıyor
        _zaman(monkeypatch, bas + timedelta(seconds=30 * adim))
        d = post(cm, '/kayit/%d/kilit' % kid, nabiz='1', hareket='1').json['kilit']
        assert d['var'] and d['bende'], (adim, d)
    # hareket kesildi: INCELEME_KILIT_DK (10 dk) boyunca nabız kilidi tutar, sonra bırakır
    son = bas + timedelta(seconds=30 * 60)
    for adim in range(1, 20):
        _zaman(monkeypatch, son + timedelta(seconds=30 * adim))
        assert post(cm, '/kayit/%d/kilit' % kid, nabiz='1').json['kilit']['bende'], adim
    _zaman(monkeypatch, son + timedelta(seconds=10 * 60 + 30))
    d = post(cm, '/kayit/%d/kilit' % kid, nabiz='1').json['kilit']
    assert not d['var'] and not d['bende'] and d.get('durgun'), d
    assert sorgu(a, 'SELECT * FROM kayit_kilitleri WHERE kayit_id=?', kid) == []


def test_bir_kisi_ayni_anda_en_cok_uc_kayit_kilitleyebilir(web):
    a = _kur(web)
    ids = [kayit(a) for _ in range(30)]
    cm, ca = istemci('mehmet'), istemci('ayse')
    for k in ids:  # pencere açmadan konsoldan döngüyle kilit
        post(cm, '/kayit/%d/kilit' % k)
    assert getattr(kilit, 'KILIT_EN_COK', None) == 3
    tutulan = sorgu(a, "SELECT kayit_id FROM kayit_kilitleri WHERE kullanici_adi='mehmet'")
    assert {r['kayit_id'] for r in tutulan} == set(ids[-3:]), tutulan  # en yeni üçü kalır
    r = post(ca, '/kayitlar/toplu-kt', ids=[str(k) for k in ids], deger='1')
    assert r.status_code == 200 and r.json['degisen'] == 27 and r.json['kilitli'] == 3, r.json


# =============================================================== 2.5.2 (inceleme düşük bulguları)
import re

import pytest

from app import api, api_anahtarlari as aa, db, iki_adim, katalog, panel
from test_web import csrf as _csrf, login as _login

PW = 'Test-Password-123!'
GYAZO_ID = '0123456789abcdef0123456789abcdef'


def _yaz(a, sql, *par):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            c.execute(sql, par)
    finally:
        c.close()


def _gizli_proje(a, proje='GZ', kod='gzkat', ad='GIZLI-KAMPANYA-X'):
    c = db.baglan(a['DB'])
    try:
        if not katalog.get_project(c, proje):
            katalog.save_project(c, proje, 'Gizli proje ' + proje, '#123456', active=True, actor='testadmin')
        katalog.save_category(c, kod, ad, mode='tek_uye', projects=[proje], questions=None, actor='testadmin')
    finally:
        c.close()


# ---------------------------------------------------------------- 1. /talep/kategoriler.json kapsamı
def test_talep_kategorileri_kapsam_kurali(web):
    c0, a = web
    _gizli_proje(a)
    _gizli_proje(a, 'OF', 'ofozel', 'OF-OZEL')
    hesap(a, 'izleyici', 'OF:oku')          # talep açamaz
    hesap(a, 'onayci', 'OF:oku,kt')         # OF'de talep açabilir, GZ'yi göremez
    # Görüntüleyici: hiçbir projede talep açamaz → 403 (kendi projesi için de)
    gor = istemci('izleyici')
    for p in ('GZ', 'OF', 'PA', ''):
        r = gor.get('/talep/kategoriler.json?proje=' + p, headers=JSON)
        assert r.status_code == 403 and 'yetkisi yok' in r.json['hata'], (p, r.status_code, r.data[:200])
    # Proje kullanıcısı: kendi (oku) projesinin listesi gelir
    onc = istemci('onayci')
    r = onc.get('/talep/kategoriler.json?proje=OF', headers=JSON)
    assert r.status_code == 200 and 'ofozel' in [k['code'] for k in r.json['kategoriler']], r.json
    # Göremediği projenin listesi: kayıtsız istekte verilmez
    r = onc.get('/talep/kategoriler.json?proje=GZ', headers=JSON)
    assert r.status_code == 403 and 'GIZLI' not in r.get_data(as_text=True), r.data[:200]
    # "Projeyi değiştir" formu: kendi projesindeki (talep açabildiği) kayıt için hedef projenin listesi gelir
    kid = kayit(a)
    r = onc.get('/talep/kategoriler.json?proje=GZ&kayit=%d' % kid, headers=JSON)
    assert r.status_code == 200 and [k['code'] for k in r.json['kategoriler']] == ['gzkat'], r.json
    assert set(r.json['kategoriler'][0]) == {'code', 'label'}
    # Silinmiş kayıt, göremediği projedeki kayıt, bozuk / çok büyük numara → 403 / 404
    sil = kayit(a, silindi=1)
    assert onc.get('/talep/kategoriler.json?proje=GZ&kayit=%d' % sil, headers=JSON).status_code == 403
    pa = kayit(a, proje='PA')
    assert onc.get('/talep/kategoriler.json?proje=GZ&kayit=%d' % pa, headers=JSON).status_code == 403
    assert onc.get('/talep/kategoriler.json?proje=GZ&kayit=abc', headers=JSON).status_code == 403
    assert onc.get('/talep/kategoriler.json?proje=GZ&kayit=' + '9' * 30, headers=JSON).status_code == 403
    assert onc.get('/talep/kategoriler.json?proje=GZ&kayit=999999', headers=JSON).status_code == 404
    # Görüntüleyici kayıt numarası verse de alamaz
    assert gor.get('/talep/kategoriler.json?proje=GZ&kayit=%d' % kid, headers=JSON).status_code == 403
    # Bilinmeyen / pasif proje → boş liste
    assert onc.get('/talep/kategoriler.json?proje=YOKPRJ', headers=JSON).json['kategoriler'] == []
    con = db.baglan(a['DB'])
    try:
        katalog.save_project(con, 'GZ', 'Gizli proje GZ', '#123456', active=False, actor='testadmin')
    finally:
        con.close()
    adm = istemci('testadmin')
    assert adm.get('/talep/kategoriler.json?proje=GZ', headers=JSON).json['kategoriler'] == []
    katalog_con = db.baglan(a['DB'])
    try:
        katalog.save_project(katalog_con, 'GZ', 'Gizli proje GZ', '#123456', active=True, actor='testadmin')
    finally:
        katalog_con.close()
    # Süperadmin / sahip: her proje
    r = adm.get('/talep/kategoriler.json?proje=GZ', headers=JSON)
    assert r.status_code == 200 and [k['code'] for k in r.json['kategoriler']] == ['gzkat'], r.json


# ---------------------------------------------------------------- 2. "Yeniden kur" güvenilen cihazları kaldırır
@pytest.fixture
def saat(monkeypatch):
    durum = {'t': 1_800_000_000.0}
    monkeypatch.setattr(iki_adim, '_saat', lambda: durum['t'])

    def kod(sir):
        durum['t'] += iki_adim.ADIM_SN
        return iki_adim.totp(sir, durum['t'])
    return kod


def _iki_adim_kur(c, a, saat, ad, sifre=None):
    veri = {'csrf': _csrf(c), 'islem': 'baslat'}
    if sifre:
        veri['sifre'] = sifre
    assert c.post('/profil/iki-adim', data=veri).status_code == 302
    sir = re.search(r'data-anahtar="([A-Z2-7]+)"', c.get('/profil/iki-adim').data.decode()).group(1)
    r = c.post('/profil/iki-adim', data={'csrf': _csrf(c), 'islem': 'etkinlestir', 'kod': saat(sir)})
    assert r.status_code == 200 and 'kurtarma' in r.data.decode().lower()
    return sir


def _parola(c, ad):
    c.get('/giris')
    return c.post('/giris', data={'csrf': _csrf(c), 'kullanici': ad, 'sifre': PW})


def test_yeniden_kurulum_guvenilen_cihazlari_kaldirir(web, saat):
    c0, a = web
    hesap(a, 'u1', 'OF:oku,kt')
    c = panel.app.test_client(); _login(c, 'u1')
    sir = _iki_adim_kur(c, a, saat, "u1")
    c.post('/cikis', data={'csrf': _csrf(c)})
    # "30 gün bu cihazda sorma" ile giriş → cihaz çerezi
    _parola(c, 'u1')
    r = c.post('/giris/dogrulama', data={'csrf': _csrf(c), 'kod': saat(sir), 'guven': '1'})
    assert r.status_code == 302
    cihaz = c.get_cookie('kanit_cihaz').value
    c.post('/cikis', data={'csrf': _csrf(c)})
    eski = panel.app.test_client(); eski.set_cookie('kanit_cihaz', cihaz)
    assert _parola(eski, 'u1').headers['Location'].endswith('/')          # önce: kod adımı atlanıyor
    # Başka bir tarayıcıda (oturumu açık) kullanıcı "Yeniden kur" yapar
    yeni = panel.app.test_client(); _parola(yeni, 'u1')
    yeni.post('/giris/dogrulama', data={'csrf': _csrf(yeni), 'kod': saat(sir)})
    _iki_adim_kur(yeni, a, saat, "u1", sifre=PW)
    assert sorgu(a, "SELECT * FROM iki_adim_cihazlar WHERE kullanici_adi='u1'") == []
    son = sorgu(a, "SELECT aciklama FROM denetim WHERE islem='2fa_cihaz_kaldir' ORDER BY id DESC LIMIT 1")
    assert son and 'yeniden' in son[0]['aciklama'].lower(), son
    # Yeniden kuran oturum açık kalır; eski oturum (çerezli tarayıcı) kapanır
    assert yeni.get('/profil/iki-adim').status_code == 200
    assert eski.get('/profil/iki-adim').status_code == 302
    # Eski cihaz çerezi artık kod adımını atlatamaz
    sonra = panel.app.test_client(); sonra.set_cookie('kanit_cihaz', cihaz)
    assert _parola(sonra, 'u1').headers['Location'].endswith('/giris/dogrulama')


# ---------------------------------------------------------------- 3. /api/v1/sorgu 'kategoriler' görünümü kapsamlı
@pytest.fixture
def _api_temiz(monkeypatch):
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    monkeypatch.delenv('API_ACIK', raising=False)
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def _anahtar(a, projeler):
    c = db.baglan(a['DB'])
    try:
        return aa.olustur(c, 'Test sistemi', projeler, olusturan='testadmin', sql_izni=True)[1]
    finally:
        c.close()


def _sql(c, k, sql):
    return c.post('/api/v1/sorgu', json={'sql': sql, 'parametreler': []}, headers={'Authorization': 'Bearer ' + k})


def test_sorgu_kategoriler_gorunumu_anahtar_kapsaminda(web, _api_temiz):
    c, a = web
    _gizli_proje(a, 'PA', 'pagizli', 'PA-GIZLI-KAMPANYA')
    _gizli_proje(a, 'OF', 'ofozel', 'OF-OZEL')
    k_of = _anahtar(a, ['OF'])
    r = _sql(c, k_of, "SELECT code,label FROM kategoriler WHERE code IN ('pagizli','ofozel') ORDER BY code")
    assert r.status_code == 200 and r.json['satirlar'] == [['ofozel', 'OF-OZEL']], r.json
    r = _sql(c, k_of, 'SELECT COUNT(*), COUNT(DISTINCT code) FROM kategoriler')
    assert r.status_code == 200 and r.json['satirlar'][0][0] == r.json['satirlar'][0][1], r.json  # tekrar yok
    # Kategoriler ile kayıtlar birleştirilebilir (eski sorgular çalışır)
    assert _sql(c, k_of, 'SELECT k.id FROM kayitlar k JOIN kategoriler c ON c.code=k.kategori_code').status_code == 200
    # Tüm projeler anahtarı değişmedi: her iki kategori görünür
    k_hepsi = _anahtar(a, '*')
    r = _sql(c, k_hepsi, "SELECT code FROM kategoriler WHERE code IN ('pagizli','ofozel') ORDER BY code")
    assert r.status_code == 200 and r.json['satirlar'] == [['ofozel'], ['pagizli']], r.json
    # proje_kategorileri tablosu sorguya doğrudan açılmadı
    assert _sql(c, k_of, 'SELECT * FROM proje_kategorileri').status_code == 403


# ---------------------------------------------------------------- 4. aşırı büyük kimlikler 404, denetim satırı yok
COK_BUYUK = '99999999999999999999'


def test_asiri_buyuk_kimlik_404_ve_denetim_satiri_yazmaz(web, monkeypatch, _api_temiz):
    c0, a = web
    monkeypatch.setitem(panel.app.config, 'PROPAGATE_EXCEPTIONS', False)
    kid = kayit(a)
    hesap(a, 'izleyici', 'OF:oku')
    gor = istemci('izleyici')
    adm = istemci('testadmin')  # Kişiler sayfası görüntüleyiciye kapalı (403); süperadminle denenir
    k = _anahtar(a, ['OF'])
    once = sorgu(a, 'SELECT COUNT(*) n FROM denetim')[0]['n']
    for yol in ('/kayit/' + COK_BUYUK, '/kayit/9223372036854775808', '/gorsel/' + COK_BUYUK, '/kucuk/' + COK_BUYUK,
                '/kayit/' + COK_BUYUK + '/kilit', '/kayit/' + '9' * 5000):
        r = gor.get(yol, headers=JSON)
        assert r.status_code == 404, (yol[:60], r.status_code, r.data[:200])
    for yol in ('/kayit/%s/yorum' % COK_BUYUK, '/talep/%s/geri-cek' % COK_BUYUK, '/kayit/%s/talep' % COK_BUYUK):
        r = post(gor, yol, yorum='x', tur='sil', sebep='x')
        assert r.status_code == 404, (yol, r.status_code, r.data[:200])
    assert adm.get('/kisiler/' + COK_BUYUK, headers=JSON).status_code == 404
    r = post(adm, '/kayitlar/toplu-kt', ids=[COK_BUYUK], deger='1')
    assert r.status_code == 400, (r.status_code, r.data[:200])
    for yol in ('/api/v1/kayit/' + COK_BUYUK, '/api/v1/gorsel/' + COK_BUYUK):
        r = gor.get(yol, headers={'Authorization': 'Bearer ' + k})
        assert r.status_code == 404, (yol, r.status_code, r.data[:200])
    assert sorgu(a, "SELECT * FROM denetim WHERE islem='sunucu_hata'") == []
    assert sorgu(a, 'SELECT COUNT(*) n FROM denetim')[0]['n'] == once, sorgu(a, 'SELECT islem,yeni FROM denetim WHERE id>?', once)
    # sınırın içindeki en büyük kimlik normal 404 (kayıt yok); gerçek kayıt açılır
    assert gor.get('/kayit/9223372036854775807', headers=JSON).status_code == 404
    assert gor.get('/kayit/%d' % kid, headers=JSON).status_code == 200


# ---------------------------------------------------------------- 5. görsel bağlantısında tehlikeli karakterler
KURCALANMIS = ['https://gyazo.com/%s"><svg/onload=alert(1)>' % GYAZO_ID,
               "https://gyazo.com/%s'onmouseover='x" % GYAZO_ID,
               'https://gyazo.com/%s<b>' % GYAZO_ID,
               'https://gyazo.com/%s?a={x}' % GYAZO_ID,
               'https://gyazo.com/%s?a=1|2' % GYAZO_ID,
               'https://gyazo.com/%s?a=`x`' % GYAZO_ID,
               'https://gyazo.com/%s?a=^x' % GYAZO_ID,
               'https://gyazo.com/%s;x' % GYAZO_ID,
               'https://img.snappark.net/s/AbC_12-x/raw/"><img src=x>']
GERCEK = ['https://gyazo.com/' + GYAZO_ID,
          'https://gyazo.com/%s?token=Ab-12_x&utm_source=share' % GYAZO_ID,
          'https://gyazo.com/%s#yorum' % GYAZO_ID,
          'https://i.gyazo.com/%s.png' % GYAZO_ID,
          'https://img.snappark.net/s/AbC_12-x/raw/',
          'https://img.snappark.net/s/AbC_12-x/raw/?v=2&boyut=tam',
          'https://teamzone.gyazo.com/00112233445566778899aabbccddeeff',
          'https://teamzone.gyazo.com/00112233445566778899aabbccddeeff?share=1%20a']


@pytest.mark.parametrize('link', KURCALANMIS)
def test_kurcalanmis_gorsel_baglantisi_reddedilir(link):
    deger, hata = panel._ekleme_linki(link, True)
    assert deger is None and hata and 'Yalnız şu adreslerin' in hata, (link, deger, hata)


@pytest.mark.parametrize('link', GERCEK)
def test_gercek_gorsel_baglantilari_gecer(link):
    deger, hata = panel._ekleme_linki(link, True)
    assert hata is None and deger and deger[0] == link, (link, deger, hata)


def test_kurcalanmis_baglanti_kanit_ekle_ve_talepte_reddedilir(web, _api_temiz):
    c0, a = web
    hesap(a, 'oft', 'OF:oku,kt,duzenle')
    k = istemci('oft')
    kotu = KURCALANMIS[0]
    j = k.get('/kayit/yeni.json', headers=JSON).json['jeton']
    once = sorgu(a, 'SELECT COUNT(*) n FROM kayitlar')[0]['n']
    r = k.post('/kayit/yeni', data=dict(csrf=_csrf(k), jeton=j, proje='OF', personel='p1', link=kotu, onayli='1', yine_de='1'),
               headers=JSON)
    assert r.status_code == 400 and 'Yalnız şu adreslerin' in r.get_data(as_text=True), r.data[:300]
    assert sorgu(a, 'SELECT COUNT(*) n FROM kayitlar')[0]['n'] == once
    kid = kayit(a, link='https://gyazo.com/' + GYAZO_ID, link_turu='gyazo')
    r = post(k, '/kayit/%d/talep' % kid, tur='gorsel', yeni_link=kotu, sebep='Görsel yanlış')
    assert r.status_code == 400 and 'Yalnız şu adreslerin' in r.json['hata'], r.json
    assert sorgu(a, 'SELECT * FROM talepler') == []
    # Panel ve API çıktısında ham yük yok (hiçbir yere saklanmadı)
    assert 'onload=alert' not in k.get('/kayit/%d' % kid, headers=JSON).get_data(as_text=True)
    assert 'onload=alert' not in k.get('/kayitlar').get_data(as_text=True)
    anahtar = _anahtar(a, '*')
    for yol in ('/api/v1/kayitlar', '/api/v1/degisiklikler'):
        r = k.get(yol, headers={'Authorization': 'Bearer ' + anahtar})
        assert r.status_code == 200 and 'onload=alert' not in r.get_data(as_text=True), (yol, r.status_code)
    assert sorgu(a, "SELECT COUNT(*) n FROM kayitlar WHERE link LIKE '%onload%' OR gorsel2 LIKE '%onload%'")[0]['n'] == 0


def test_profil_sayfasinda_asiri_buyuk_sayfa_500_vermez(web, monkeypatch):
    """2.5.2: Telegram ekleyen profili (/telegram/kullanici/<id>/kanitlar) devasa sayfa numarasında 500 vermez ve
    İşlem Geçmişi'ne 'sunucu_hata' satırı yazmaz (öbür sayfalarla aynı 1.000.000 üst sınırı)."""
    c0, a = web
    monkeypatch.setitem(panel.app.config, 'PROPAGATE_EXCEPTIONS', False)
    kayit(a, ekleyen_id='555123')
    hesap(a, 'izleyici', 'OF:oku')
    gor = istemci('izleyici')
    once = sorgu(a, 'SELECT COUNT(*) n FROM denetim')[0]['n']
    for s in (COK_BUYUK, '9223372036854775808', '9' * 5000):
        for alan in ('page', 's'):
            r = gor.get('/telegram/kullanici/555123/kanitlar?%s=%s' % (alan, s))
            assert r.status_code in (200, 400), (alan, s[:30], r.status_code, r.data[:200])  # 500 değil
    assert sorgu(a, "SELECT * FROM denetim WHERE islem='sunucu_hata'") == []
    assert sorgu(a, 'SELECT COUNT(*) n FROM denetim')[0]['n'] == once

