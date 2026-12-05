# -*- coding: utf-8 -*-
"""2.6.0 (Takım S4) — sahip teknik sayfaları: Bot, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı, Veri aktarımı,
Arşiv, ana sayfa Sistem durumu kartı.

  S4-01  Telegram ID yalnız rakam (en çok 15 hane); 'abc', '-5', 30 hane reddedilir; var olmayan kişiye "Tam sıfırla" /
         "Onayı kaldır" / "Engeli kaldır" başarılı görünmez.
  S4-02  Bot sayfası işlemleri İşlem Geçmişi'ne IP ve hedef kişiyle yazılır.
  S4-03  API anahtarı oluşturma ve Bot işlemleri Post/Redirect/Get: F5 ikinci anahtar / ikinci işlem üretmez; anahtar oturum
         çerezine yazılmaz.
  S4-05  Yedekler: "panelden indirilmez; sunucudan alınır" notu, indirme ucu yok.
  S4-07  Yedek iletisi yalnız dosya adı + boyut; Bot iletileri işleme özgü.
  S4-08  Bot kişi detayında işlemler (aynı makro) ve açıklanan sayaç.
  S4-09  Etkisiz '(Eski) Süperadminler bekleyen özeti alsın' ayarı panel listesinde yok (CLI kabul eder).
  S4-10  Veri aktarımı: komut kartı seçicisi, geçersiz artımlı değer (kaynak denetimi; ölçüm tarayıcıda).
  S4-11  API anahtarının dolu IP listesini boşaltmak yazılı onay ister.
  S4-12  Teknik sayfaların üst etiketi 'Yalnız sahip', <title> h1 ile aynı adla başlar.
  S4-13  Erişim sınırı: liste boşken temizle kartı ve onay alanı yok; temizle yalnız dolu listede.
  S4-14  Arşiv: dosya adına göre sıra, ileti düğme adıyla aynı.
  S4-15  Sistem durumu kartı: alt bağlantılar aynı düğme biçimi, çip kısa.
Görünüm ölçümleri: tests/v260_s4_tarayici.js (Node + Playwright yoksa atlanır)."""
import json
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from app import api_anahtarlari as aa
from app import ayarlar as ca
from app import bot_yonetim, db, kullanicilar
from tests.test_web import web, login, csrf, seed  # noqa: F401

KOK = Path(__file__).resolve().parents[1]


def _sahip(c, a):
    kullanicilar.guncelle(a, 'testadmin', yetki='sahip')
    login(c)


def _satirlar(a, sql, p=()):
    con = db.baglan(a['DB'])
    try:
        return [dict(r) for r in con.execute(sql, p)]
    finally:
        con.close()


def _calistir(a, sql, p=()):
    con = db.baglan(a['DB'])
    try:
        with db.transaction(con):
            con.execute(sql, p)
    finally:
        con.close()


def _flash(c):
    with c.session_transaction() as s:
        return [m for _, m in s.get('_flashes', [])]


def _post_bot(c, **veri):
    return c.post('/bot', data={'csrf': csrf(c), **veri})


# ---------------------------------------------------------------- S4-01
@pytest.mark.parametrize('deger', ['abc', '-5', '1' * 30, '12a45', '0123', ' ', '1.5'])
def test_s401_gecersiz_telegram_id_reddedilir(web, deger):
    c, a = web
    con = db.baglan(a['DB'])
    try:
        with pytest.raises(ValueError, match='yalnız rakam'):
            bot_yonetim.onayla(a, con, deger, '', 'testadmin')
    finally:
        con.close()
    _sahip(c, a)
    r = _post_bot(c, islem='onayla', tg_id=deger)
    assert r.status_code == 302
    assert any(m.startswith('Hata:') for m in _flash(c))
    assert not _satirlar(a, 'SELECT id FROM tg_kullanicilar')
    assert not _satirlar(a, "SELECT 1 FROM denetim WHERE islem='bot_onayla'")


@pytest.mark.parametrize('islem', ['tam_sifirla', 'onay_kaldir', 'engel_kaldir'])
def test_s401_var_olmayan_kisiye_islem_basarili_gorunmez(web, islem):
    c, a = web
    _sahip(c, a)
    r = _post_bot(c, islem=islem, tg_id='987654321')
    assert r.status_code == 302
    mesajlar = _flash(c)
    assert mesajlar == ['Hata: Bu ID ile kayıtlı Telegram kullanıcısı yok.'], mesajlar
    assert not _satirlar(a, 'SELECT 1 FROM islem_sonuclari WHERE op=?', (islem,))
    assert not _satirlar(a, 'SELECT 1 FROM denetim WHERE islem=?', ('bot_' + islem,))
    # Var olan kişide aynı işlem başarılı ve iletisi kişiyi söyler.
    _calistir(a, "INSERT INTO tg_kullanicilar(id,username,first_name,onayli,engelli) VALUES('987654321','u','U',1,1)")
    _post_bot(c, islem=islem, tg_id='987654321')
    assert any('987654321' in m and not m.startswith('Hata') for m in _flash(c))


def test_s401_gecerli_id_onaylanir(web):
    c, a = web
    _sahip(c, a)
    _post_bot(c, islem='onayla', tg_id='123456789012345', ad='Ali')
    assert _satirlar(a, 'SELECT onayli FROM tg_kullanicilar WHERE id=?', ('123456789012345',))[0]['onayli'] == 1


# ---------------------------------------------------------------- S4-02
def test_s402_bot_islemi_ip_ve_hedef_kisiyle_yazilir(web):
    c, a = web
    _sahip(c, a)
    _post_bot(c, islem='onayla', tg_id='12345678')
    _post_bot(c, islem='engelle', tg_id='12345678', sebep='test')
    _post_bot(c, islem='bakim_ac')
    satir = {r['islem']: r for r in _satirlar(a, "SELECT * FROM denetim WHERE islem LIKE 'bot_%'")}
    for ad in ('bot_onayla', 'bot_engelle'):
        assert satir[ad]['ip'], ad
        assert satir[ad]['hedef_turu'] == 'tg_kisi' and satir[ad]['hedef_id'] == '12345678', satir[ad]
    assert satir['bot_bakim']['ip'] and satir['bot_bakim']['hedef_turu'] == 'sistem'
    # İşlem Geçmişi sayfasında hedef "Telegram kişisi: 12345678"
    html = c.get('/denetim').get_data(as_text=True)
    assert 'Telegram kişisi: 12345678' in html


# ---------------------------------------------------------------- S4-03
def test_s403_api_anahtari_prg_yenilemede_ikinci_anahtar_yok(web):
    c, a = web
    _sahip(c, a)
    r = c.post('/yonetim/api-anahtarlari', data={'csrf': csrf(c), 'islem': 'olustur', 'ad': 'Rapor', 'kapsam': 'hepsi'})
    assert r.status_code == 302 and '/yonetim/api-anahtarlari' in r.headers['Location']
    # Anahtar oturum çerezine (imzalı, şifresiz) yazılmaz.
    cerez = ' '.join(r.headers.getlist('Set-Cookie'))
    sayfa = c.get(r.headers['Location']).get_data(as_text=True)
    k = re.search(r'<code>(kp_[A-Za-z0-9]{40})</code>', sayfa).group(1)
    assert k not in cerez
    assert aa.ozet(k) == _satirlar(a, 'SELECT ozet FROM api_anahtarlari')[0]['ozet']
    assert 'Anahtar oluşturuldu' in sayfa
    # Yenileme (GET) anahtarı yeniden göstermez ve yeni anahtar oluşturmaz.
    tekrar = c.get('/yonetim/api-anahtarlari').get_data(as_text=True)
    assert k not in tekrar and 'id="yeni-anahtar-deger"' not in tekrar
    assert len(_satirlar(a, 'SELECT id FROM api_anahtarlari')) == 1
    # Tek kullanımlık kayıt silindi; veritabanında düz anahtar yok.
    assert not _satirlar(a, "SELECT 1 FROM ayarlar WHERE anahtar LIKE 'yeni_api_anahtari:%'")


def test_s403_api_anahtari_baska_kullanicinin_belirteci_ile_gorunmez(web):
    c, a = web
    _sahip(c, a)
    c.post('/yonetim/api-anahtarlari', data={'csrf': csrf(c), 'islem': 'olustur', 'ad': 'Rapor', 'kapsam': 'hepsi'})
    with c.session_transaction() as s:
        token = s['yeni_api_anahtari']
    kullanicilar.ekle(a, 'sahip2', 'sahip', 'Test-Password-123!', iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, 'sahip2', sifre_degistir=0)
    c2 = c.application.test_client()
    login(c2, 'sahip2')
    with c2.session_transaction() as s:
        s['yeni_api_anahtari'] = token
    assert 'id="yeni-anahtar-deger"' not in c2.get('/yonetim/api-anahtarlari').get_data(as_text=True)


def test_s403_bot_islemleri_prg(web):
    c, a = web
    _sahip(c, a)
    r = c.post('/bot?q=1234&tg_durum=hepsi', data={'csrf': csrf(c), 'islem': 'onayla', 'tg_id': '12345678'})
    assert r.status_code == 302
    assert r.headers['Location'].startswith('/bot?') and 'q=1234' in r.headers['Location'] and '#' not in r.headers['Location']  # 2.6.0-S4: çapa yok (flash görünür kalır)
    assert len(_satirlar(a, "SELECT 1 FROM islem_sonuclari WHERE op='onayla'")) == 1
    html = c.get(r.headers['Location']).get_data(as_text=True)
    assert '12345678 onaylandı' in html
    r = _post_bot(c, islem='yedek')
    assert r.status_code == 302 and r.headers['Location'] == '/bot'


# ---------------------------------------------------------------- S4-05
def test_s405_yedekler_indirme_notu_ve_indirme_ucu_yok(web):
    c, a = web
    _sahip(c, a)
    c.post('/yonetim/yedekler', data={'csrf': csrf(c), 'islem': 'yedek_al'})
    html = c.get('/yonetim/yedekler').get_data(as_text=True)
    assert 'Yedek dosyaları güvenlik gereği panelden indirilmez; sunucudan alınır' in html
    assert '/indir' not in html and 'download' not in html
    from app import panel
    assert not [r.rule for r in panel.app.url_map.iter_rules() if 'yedek' in r.rule and 'indir' in r.rule]


# ---------------------------------------------------------------- S4-07
def test_s407_yedek_iletisi_kisa_bot_iletisi_isleme_ozgu(web):
    c, a = web
    _sahip(c, a)
    seed(a)
    c.post('/yonetim/yedekler', data={'csrf': csrf(c), 'islem': 'yedek_al'})
    m = _flash(c)[-1]
    assert re.fullmatch(r'Yedek alındı: panel-\d{8}-\d{6}\.db\.gz \([^)]*1 kayıt, bütünlük: ok\)\. Geri yükleme komutu Yedekler listesinde\.', m), m
    assert '/' not in m and 'sudo' not in m and '--geri-yukle' not in m
    c.get('/yonetim/yedekler')
    _calistir(a, "INSERT INTO tg_kullanicilar(id,username,onayli) VALUES('5551234','x',1)")
    beklenen = {('onay_kaldir', '5551234'): '5551234 kişisinin onayı kaldırıldı.', ('engelle', '5551234'): '5551234 engellendi; bot mesajları işlenmez.',
                ('engel_kaldir', '5551234'): '5551234 kişisinin engeli kaldırıldı.', ('bakim_ac', ''): 'Bakım modu açıldı; kullanıcı akışları bakım iletisi alır.',
                ('bot_duraklat', ''): 'Bot duraklatıldı; Sürdür seçilene kadar mesaj işlenmez.', ('oturum_temizle', ''): 'Tüm açık oturumlar temizlendi.'}
    for (islem, tg), metin in beklenen.items():
        _post_bot(c, islem=islem, tg_id=tg)
        assert _flash(c) == [metin], (islem, _flash(c))
        c.get('/bot')
    assert "mesaj or 'İşlem sunucuya uygulandı.'" not in (KOK / 'app' / 'panel.py').read_text(encoding='utf-8')


# ---------------------------------------------------------------- S4-08
def test_s408_kisi_detayinda_islemler_ve_acik_sayac(web):
    c, a = web
    _sahip(c, a)
    _calistir(a, "INSERT INTO tg_kullanicilar(id,username,first_name,onayli,kayit_sayisi) VALUES('77','tester','Test',1,0)")
    seed(a)
    _calistir(a, "UPDATE kayitlar SET ekleyen_id='77'")
    html = c.get('/bot/kullanici/77').get_data(as_text=True)
    for parca in ('name="islem" value="onay_kaldir"', 'name="islem" value="tam_sifirla"', 'name="islem" value="oturum_temizle"',
                  'name="geri" value="kullanici"', 'action="/bot"', 'Bottan gönderdiği kanıt', 'panelden ya da içe aktarmayla eklenenler sayılmaz',
                  'Paneldeki kanıtları', '>1 kanıt<'):
        assert parca in html, parca
    assert 'Yeni kayıt sayacı' not in html
    r = c.post('/bot', data={'csrf': csrf(c), 'islem': 'onay_kaldir', 'tg_id': '77', 'geri': 'kullanici'})
    assert r.status_code == 302 and r.headers['Location'] == '/bot/kullanici/77'
    assert '77 kişisinin onayı kaldırıldı.' in c.get('/bot/kullanici/77').get_data(as_text=True)
    # Bot sayfası tablosu da aynı makroyu kullanır.
    bot = c.get('/bot').get_data(as_text=True)
    assert 'name="islem" value="onayla"' in bot and 'name="geri"' not in bot


# ---------------------------------------------------------------- S4-09
def test_s409_etkisiz_ayar_panelde_listelenmez(web):
    c, a = web
    _sahip(c, a)
    html = c.get('/yonetim/ayarlar').get_data(as_text=True)
    assert 'id="ayar-BEKLEYEN_OZET_YONETICI"' not in html and 'Süperadminler bekleyen özeti alsın' not in html
    assert 'id="ayar-HATIRLATMA_GUN"' in html
    con = db.baglan(a['DB'])
    try:
        assert ca.yaz(con, 'BEKLEYEN_OZET_YONETICI', '0', 'testadmin') == '0'  # CLI / geriye uyum: değer kabul edilir
    finally:
        con.close()


# ---------------------------------------------------------------- S4-10 (kaynak; ölçüm tarayıcıda)
def test_s410_veri_aktarimi_komut_secicisi_ve_gecersiz_deger(web):
    sablon = (KOK / 'app' / 'templates' / 'veri_aktarimi.html').read_text(encoding='utf-8')
    assert '.va-komut > code{' in sablon and '.va-komut code{' not in sablon
    c, a = web
    _sahip(c, a)
    html = c.get('/yonetim/veri-aktarimi').get_data(as_text=True)
    assert 'id="va-sonra-hata"' in html and "setAttribute('aria-invalid','true')" in html and 'flash-hata' in html


# ---------------------------------------------------------------- S4-11
def test_s411_dolu_ip_listesini_bosaltmak_onay_ister(web):
    c, a = web
    _sahip(c, a)
    con = db.baglan(a['DB'])
    try:
        kid = aa.olustur(con, 'Muhasebe', '*', olusturan='testadmin', izinli_ipler='85.1.2.3')[0]
    finally:
        con.close()
    sayfa = c.get('/yonetim/api-anahtarlari').get_data(as_text=True)
    assert 'data-ip-onay' in sayfa
    r = c.post('/yonetim/api-anahtarlari', data={'csrf': csrf(c), 'islem': 'ip', 'id': kid, 'izinli_ipler': ''})
    assert r.status_code == 400 and 'onay kutusuna anahtarın adını' in r.get_data(as_text=True)
    assert _satirlar(a, 'SELECT izinli_ipler FROM api_anahtarlari')[0]['izinli_ipler'] == '85.1.2.3'
    # Dolu → dolu değişiklik onaysız yapılır.
    assert c.post('/yonetim/api-anahtarlari', data={'csrf': csrf(c), 'islem': 'ip', 'id': kid, 'izinli_ipler': '85.1.2.4'}).status_code == 302
    r = c.post('/yonetim/api-anahtarlari', data={'csrf': csrf(c), 'islem': 'ip', 'id': kid, 'izinli_ipler': '', 'onay': 'muhasebe'})
    assert r.status_code == 302
    assert not _satirlar(a, 'SELECT izinli_ipler FROM api_anahtarlari')[0]['izinli_ipler']
    # Boş listede onay alanı gösterilmez ve boş → boş onaysız.
    assert 'data-ip-onay' not in c.get('/yonetim/api-anahtarlari').get_data(as_text=True)


# ---------------------------------------------------------------- S4-12
@pytest.mark.parametrize('url', ['/bot', '/bot/kullanici/77', '/yonetim/yedekler', '/yonetim/ayarlar', '/yonetim/api-anahtarlari',
                                 '/yonetim/erisim', '/yonetim/veri-aktarimi', '/arsiv'])
def test_s412_ust_etiket_ve_baslik_esit(web, url):
    c, a = web
    _sahip(c, a)
    _calistir(a, "INSERT INTO tg_kullanicilar(id,username,first_name) VALUES('77','tester','Test')")
    html = c.get(url).get_data(as_text=True)
    ust = re.search(r'<section class="sayfa-baslik">\s*<div><p class="ust-etiket">([^<]*)</p>', html)
    assert ust and ust.group(1) == 'Yalnız sahip', (url, ust and ust.group(1))
    baslik = re.search(r'<title>([^<]*) — Kanıt Paneli</title>', html).group(1)
    h1 = re.search(r'<h1[^>]*>([^<]*)</h1>', html).group(1).strip()
    assert baslik == h1, (url, baslik, h1)


@pytest.mark.parametrize('url', ['/yonetim/kullanicilar', '/yonetim/katalog', '/kisiler'])
def test_s412_firma_sayfalari_ust_etiket_ve_baslik_esit(web, url):
    """Koordinatör (birleştirme): S4-12'nin S3'e devredilen üç Firma sayfası — üst etiket "Firma", <title> h1 ile aynı."""
    c, a = web
    _sahip(c, a)
    html = c.get(url).get_data(as_text=True)
    ust = re.search(r'<p class="ust-etiket">([^<]*)</p>\s*<h1', html)
    assert ust and ust.group(1) == 'Firma', (url, ust and ust.group(1))
    baslik = re.search(r'<title>([^<]*) — Kanıt Paneli</title>', html).group(1)
    h1 = re.search(r'<h1[^>]*>([^<]*)</h1>', html).group(1).strip()
    assert baslik == h1, (url, baslik, h1)


# ---------------------------------------------------------------- S4-13
def test_s413_erisim_bos_listede_temizle_ve_onay_yok(web):
    c, a = web
    _sahip(c, a)
    html = c.get('/yonetim/erisim').get_data(as_text=True)
    assert 'id="temizle-baslik"' not in html and 'class="onay-alani"' not in html and 'data-temizle-form' not in html
    assert '<span>Kendi adresimi dışarıda bırakmayı anlıyorum <small>' in html
    assert 'btn kucuk' not in html.split('<main', 1)[-1].split('</main>', 1)[0]
    con = db.baglan(a['DB'])
    try:
        from app import erisim
        erisim.ayar_yaz(con, 'api', '203.0.113.0/24', 'testadmin')
    finally:
        con.close()
    html = c.get('/yonetim/erisim').get_data(as_text=True)
    assert 'id="temizle-baslik"' in html and 'class="onay-alani"' in html
    assert 'name="tur" value="api"' in html and 'name="tur" value="panel"' not in html


# ---------------------------------------------------------------- S4-14
def test_s414_arsiv_sirasi_ve_ileti(web):
    c, a = web
    _sahip(c, a)
    kok = Path(a['ARSIV_KLASOR'])
    for ad in ('c.jpg', 'a.jpg', 'b.jpg'):
        (kok / ad).write_bytes(b'x')
        _calistir(a, 'INSERT INTO arsiv_dosyalar(yol,ad,guncelleme) VALUES(?,?,?)', (str(kok / ad), ad, db.simdi()))
    html = c.get('/arsiv').get_data(as_text=True)
    sira = re.findall(r'<p class="arsiv-ad"><strong>([^<]+)</strong>', html)
    assert sira == ['a.jpg', 'b.jpg', 'c.jpg'], sira
    assert 'dosya adına göre sıralı' in html
    kid = seed(a)
    _calistir(a, "UPDATE kayitlar SET gorsel_dosya='eski.png' WHERE id=?", (kid,))
    aid = _satirlar(a, "SELECT id FROM arsiv_dosyalar WHERE ad='a.jpg'")[0]['id']
    c.post('/arsiv', data={'csrf': csrf(c), 'islem': 'esle', 'arsiv_id': aid, 'kayit_id': kid})
    m = _flash(c)[-1]
    assert 'tekrar "Kayıtla ilişkilendir" deyin' in m, m
    assert '>Kayıtla ilişkilendir</button>' in html


# ---------------------------------------------------------------- S4-15
def test_s415_sistem_durumu_alt_baglantilar_ve_kisa_cip(web):
    c, a = web
    _sahip(c, a)
    html = c.get('/').get_data(as_text=True)
    alt = re.search(r'<div class="sd-alt">(.*?)</div>', html, re.S).group(1)
    siniflar = re.findall(r'<a class="([^"]+)"', alt)
    assert len(siniflar) == 3 and set(siniflar) == {'btn kucuk'}, siniflar
    cip = re.search(r'data-sd-genel="(\w+)"[^>]*>([^<]*)<', html)
    assert cip.group(2) in ('Normal', 'Dikkat', 'Sorun var'), cip.group(2)
    assert 'bot-ust-eylemler' in c.get('/bot').get_data(as_text=True)


# ---------------------------------------------------------------- tarayıcı ölçümü
TARAYICI_BETIK = Path(__file__).with_name('v260_s4_tarayici.js')


def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def tarayici_tohumu(a):
    """Tarayıcı ölçümü için örnek veri (aynı tohum: önce/sonra ekranları karşılaştırılabilir)."""
    from tests.test_v256_gorunum import tohum
    from app import yedek, erisim
    tohum(a)
    con = db.baglan(a['DB'])
    try:
        aa.olustur(con, 'Muhasebe raporu', '*', olusturan='sahip1', izinli_ipler='85.1.2.3')
        aa.olustur(con, 'Rapor', ['OF'], olusturan='sahip1')
        erisim.ayar_yaz(con, 'api', '203.0.113.0/24', 'sahip1')
        disa = Path(a['BOT_KLASOR']) / 'disa'
        disa.mkdir(exist_ok=True)
        (disa / 'kanit-aktarim-20261205-091409.zip').write_bytes(b'PK\x05\x06' + b'\0' * 18)
        with db.transaction(con):
            con.execute("INSERT INTO veri_aktarimlari(baslangic,bitis,durum,parametreler_json,dosya,boyut,kayit_sayisi,kim,kaynak,yorum_sayisi,"
                        "gorsel_sayisi,eksik_gorsel,imlec) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        ('2026-12-05 09:14:09', '2026-12-05 09:14:09', 'tamam', json.dumps({'durum': 'hepsi', 'sql': 'sqlite'}),
                         'kanit-aktarim-20261205-091409.zip', 22, 18, 'sahip1', 'panel', 0, 14, 0, '2026-12-05 09:14:04'))
    finally:
        con.close()
    yedek.yedek_al(a, 'sahip1')


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_sahip_teknik_sayfalari(web, tmp_path):
    from waitress.server import create_server
    from app import panel
    c, a = web
    tarayici_tohumu(a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p260-S4'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=600, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-4000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-6000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
