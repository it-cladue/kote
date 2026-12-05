# -*- coding: utf-8 -*-
"""2.6.0 (Takım S, paket S3) — Yönetim sayfaları: Kullanıcılar, Proje / Kategoriler, Düzeltme talepleri, Kişiler, Telegram
ekleyen profili. Rol denetiminde doğrulanan kusurların davranış testleri (S3-01 … S3-15). Görünüm ölçümleri
tests/v260_s3_tarayici.js'tedir (test_v260_s3_tarayici.py çalıştırır).

Her test düzeltmeden önce düşer (taban çıktısı: DEGISIKLIKLER_v2.6.0-S3.md). Ağ çağrısı yok."""
import itertools
import json
import re

import pytest

from app import db, katalog, kullanicilar, user_evidence, yetki
from tests.test_web import web, login, csrf, seed  # noqa: F401
from tests.test_v250_c import kisi, kayit_ekle, proje_admini, sayfa_surumu, q

SIFRE = 'Test-Password-123!'


def hesap(a, ad, yetki_metni, gorunen=None):
    kullanicilar.ekle(a, ad, yetki_metni, SIFRE, gorunen_ad=gorunen, iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def cikis(c):
    c.post('/cikis', data={'csrf': csrf(c)})


def sql(a, metin, par=()):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            return c.execute(metin, par).lastrowid
    finally:
        c.close()


def duz(html):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html)).strip()


_SAYAC = itertools.count(1)


def kayit(a, uid, kategori, proje='OF', kategori_code=None):
    return sql(a, "INSERT INTO kayitlar(anahtar,proje,kategori,kategori_code,ekleyen_id,ekleyen_ad,ekleyen_guven,tarih,kaynak) "
                  "VALUES(?,?,?,?,?,?,?,?,?)",
               ('tg:s3:%s:%d' % (uid, next(_SAYAC)), proje, kategori, kategori_code, uid, 'u' + uid,
                'telegram', db.simdi(), 'telegram'))


# ================================================================ S3-04: Kişi düzenle ?m= iletisi
def test_s3_04_kisi_iletisi_urlden_okunmaz(web):
    c, a = web
    kisi(a, '1001', 'OF', ad='ayse')
    login(c)
    sahte = 'Hesabınız askıya alındı, şifrenizi 0555 numarasına gönderin'
    html = c.get('/kisiler/1001', query_string={'m': sahte}).get_data(as_text=True)
    assert sahte not in html and 'id="kisi-mesaj"' not in html
    r = c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'sinir', 'surum': sayfa_surumu(c, '1001'), 'gunluk_sinir': '4'})
    assert r.status_code == 302
    assert 'm=' not in r.headers['Location'] and r.headers['Location'].endswith('/kisiler/1001')
    html = c.get(r.headers['Location']).get_data(as_text=True)
    assert re.search(r'id="kisi-mesaj"[^>]*>Kaydedildi\.', html), 'kaydetme sonrası ileti yok'
    assert html.count('Kaydedildi.') == 1, 'ileti iki kez basıldı (sayfa + üst şerit)'
    # Yenileyince ileti yeniden çıkmaz; başka kişinin sayfasına da taşınmaz.
    assert 'Kaydedildi.' not in c.get('/kisiler/1001').get_data(as_text=True)


def test_s3_04_ileti_baska_kisiye_tasinmaz(web):
    c, a = web
    kisi(a, '1001', 'OF'); kisi(a, '1002', 'OF')
    login(c)
    r = c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'sinir', 'surum': sayfa_surumu(c, '1001'), 'gunluk_sinir': '4'})
    assert r.status_code == 302
    assert 'Kaydedildi.' not in c.get('/kisiler/1002').get_data(as_text=True)
    assert 'Kaydedildi.' in c.get('/kisiler/1001').get_data(as_text=True)


# ================================================================ S3-03: Telegram ekleyen profili → Kişi ayarları
def test_s3_03_kayitsiz_ekleyende_kisi_ayarlari_yok(web):
    c, a = web
    kayit_ekle(a, uid='777000', proje='OF', n=2)       # tg_kullanicilar satırı yok
    kisi(a, '5001', 'OF', ad='ayse')                  # kayıtlı kişi
    login(c)
    html = c.get('/telegram/kullanici/777000/kanitlar').get_data(as_text=True)
    assert 'href="/kisiler/777000"' not in html
    assert 'data-kisi-kayitsiz' in html and 'Henüz bot ile konuşmadı' in html
    assert c.get('/kisiler/777000').status_code == 404  # uç aynı kalır; yalnız bağlantı gösterilmez
    html = c.get('/telegram/kullanici/5001/kanitlar').get_data(as_text=True)
    assert 'href="/kisiler/5001"' in html and 'data-kisi-kayitsiz' not in html
    p = user_evidence.get_profile(db.baglan(a['DB']), '777000', ['OF'], {}, superadmin=True)
    assert p['kayitli'] is False
    assert user_evidence.get_profile(db.baglan(a['DB']), '5001', ['OF'], {}, superadmin=True)['kayitli'] is True


# ================================================================ S3-01: Düzeltme talepleri menü erişimi ve boş durum
def test_s3_01_talep_acabilen_proje_kullanicisinda_taleplerim(web):
    c, a = web
    hesap(a, 'duz', 'OF:oku,duzenle'); hesap(a, 'lider', 'OF:oku,kt,duzenle,sil'); hesap(a, 'gor', 'OF:oku')
    for ad in ('duz', 'lider'):
        login(c, ad)
        html = c.get('/').get_data(as_text=True)
        assert re.search(r'<a href="/talepler"[^>]*data-taleplerim-menu[^>]*>Taleplerim</a>', html), ad
        sayfa = c.get('/talepler').get_data(as_text=True)
        assert 'aria-current="page"' in sayfa.split('data-taleplerim-menu', 1)[0].rsplit('<a ', 1)[1], ad
        assert 'Düzeltme talebi aç</b> düğmesini kullanın' in sayfa, ad
        cikis(c)
    login(c, 'gor')
    assert 'data-taleplerim-menu' not in c.get('/').get_data(as_text=True)
    sayfa = c.get('/talepler').get_data(as_text=True)
    assert sayfa.count('Düzeltme talebi aç') == 0, 'görüntüleyiciye açamayacağı düğme anlatılıyor'
    assert 'data-talep-yetkisiz' in sayfa and 'proje admininize' in duz(sayfa)
    cikis(c)
    login(c)  # süperadmin: Yönetim menüsündeki bağlantı yerinde, üst menüde ayrıca yok
    html = c.get('/').get_data(as_text=True)
    assert 'data-talep-baglanti' in html and 'data-taleplerim-menu' not in html


def test_s3_01_talebi_olan_goruntuleyici_menude_gorur(web):
    """Yetkisi sonradan daraltılmış (talebi açık kalmış) kişi taleplerinin sonucunu görebilmeli."""
    c, a = web
    hesap(a, 'gor', 'OF:oku,duzenle')
    kid = seed(a)
    login(c, 'gor')
    r = c.post('/kayit/%d/talep' % kid, data={'csrf': csrf(c), 'tur': 'sil', 'sebep': 'Mükerrer kayıt'}, headers={'Accept': 'application/json'})
    assert r.status_code in (200, 201, 303), r.data[:300]
    cikis(c)
    kullanicilar.guncelle(a, 'gor', yetki='OF:oku')
    login(c, 'gor')
    assert 'data-taleplerim-menu' in c.get('/').get_data(as_text=True)


def test_s3_01_taleplerim_menu_istek_basina_bir_kez_hesaplanir(web, monkeypatch):
    """2.6.0-S3 (inceleme): base.html her çizimde taleplerim_menu() çağırır; yetki ve 'SELECT 1 FROM talepler' istek başına
    bir kez çalışmalı (sonuç g üzerinde tutulur), yeni istekte yeniden hesaplanır."""
    from flask import g
    from app import talep_web
    c, a = web
    hesap(a, 'gor', 'OF:oku')
    sayac = []
    monkeypatch.setattr(talep_web, '_talep_acabilir', lambda: sayac.append(1) or False)
    for _ in range(2):
        with c.application.test_request_context('/'):
            g.k = {'kullanici_adi': 'gor', 'yetki': 'OF:oku'}
            g.yk = yetki.coz('OF:oku')
            assert [talep_web.taleplerim_menu() for _ in range(3)] == [False, False, False]
    assert len(sayac) == 2, 'istek başına %d kez hesaplandı' % (len(sayac) / 2)


# ================================================================ S3-02: profil kategori özeti ve süzgeç
def test_s3_02_profil_kategorileri_basliga_gore(web):
    c, a = web
    uid = '6001'
    kisi(a, uid, None, ad='kat')
    for k, kod in (('DDS', None), ('dds', None), (' DDS ', None), ('CD', None), ('Eski Sessiz', None), ('cvpsz', 'cvpsz')):
        kayit(a, uid, k, kategori_code=kod)
    login(c)
    html = c.get('/telegram/kullanici/%s/kanitlar' % uid).get_data(as_text=True)
    tablo = html.split('id="profil-capraz"', 1)[1].split('</table>', 1)[0]
    satirlar = re.findall(r'<tr><td class="sarmal"><b>([^<]*)</b>', tablo)
    assert sorted(satirlar) == sorted(['DDS', 'Manuel kayıt', 'CVPS']), satirlar
    assert re.search(r'<b>DDS</b></td>.*?<b>3</b>', tablo, re.S)
    # Süzgeç serbest metin değil, Kayıtlar'daki gibi başlık seçimi
    assert re.search(r'<select id="profil-kategori" name="kategori"', html), 'kategori süzgeci select değil'
    secenekler = re.findall(r'<option value="([^"]*)"', html.split('id="profil-kategori"', 1)[1].split('</select>', 1)[0])
    assert '' in secenekler and 'DDS' in secenekler and '__manuel__' in secenekler
    html = c.get('/telegram/kullanici/%s/kanitlar?kategori=DDS' % uid).get_data(as_text=True)
    assert '3 filtrelenmiş kayıt' in html
    html = c.get('/telegram/kullanici/%s/kanitlar?kategori=__manuel__' % uid).get_data(as_text=True)
    assert '2 filtrelenmiş kayıt' in html and 'Manuel kayıt' in html
    # Satırlarda da başlık (ham yazım ikinci bilgi)
    html = c.get('/telegram/kullanici/%s/kanitlar' % uid).get_data(as_text=True)
    liste = html.split('aria-label="Telegram kullanıcısının kayıtları"', 1)[1]
    assert '>dds<' not in liste and 'kategori-ham' in liste


def test_s3_02_eski_baglanti_ham_yazim_calisir(web):
    """Eski bağlantıdaki ham yazım (katalogda olmayan) yine harf duyarsız eşleşir ve seçimde görünür."""
    c, a = web
    uid = '6002'
    kisi(a, uid, None)
    kayit(a, uid, 'CD'); kayit(a, uid, 'cd'); kayit(a, uid, 'DDS')
    login(c)
    html = c.get('/telegram/kullanici/%s/kanitlar?kategori=cd' % uid).get_data(as_text=True)
    assert '2 filtrelenmiş kayıt' in html
    secim = html.split('id="profil-kategori"', 1)[1].split('</select>', 1)[0]
    assert re.search(r'<option value="cd" selected>', secim), secim


# ================================================================ S3-05: kilitli hesap
def _kilitle(a, ad, bitis='2099-01-01 12:00:00'):
    sql(a, "UPDATE panel_kullanicilari SET kilit_bitis=?,hatali_giris=5 WHERE kullanici_adi=?", (bitis, ad))


def _satir(html, ad):
    return html.split('id="kullanici-%s"' % ad, 1)[1].split('</tr>', 1)[0]


def _panel(html, ad):
    return html.split('id="duzenle-%s"' % ad, 1)[1].split('</td></tr>', 1)[0]


def test_s3_05_kilitli_hesap_etiket_tarih_ve_kilit_ac(web):
    c, a = web
    hesap(a, 'kilitli', 'OF:oku')
    _kilitle(a, 'kilitli')
    login(c)
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    satir = _satir(html, 'kilitli')
    assert re.search(r'<span class="durum-etiket uyari-etiket"[^>]*data-kilitli>Kilitli</span>', satir), satir
    assert '>Aktif<' not in satir
    assert '01.01.2099 12:00' in duz(satir), duz(satir)
    panel = _panel(html, 'kilitli')
    assert re.search(r'name="islem" value="kilit_ac"', panel) and '>Kilidi aç<' in panel
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'kilit_ac', 'ad': 'kilitli'})
    assert r.status_code == 302
    u = kullanicilar.bul(a, 'kilitli')
    assert u['kilit_bitis'] is None and (u['hatali_giris'] or 0) == 0
    assert q(a, "SELECT 1 FROM denetim WHERE islem='kilit_ac' AND hedef_id='kilitli'")
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    assert 'data-kilitli' not in _satir(html, 'kilitli') and 'value="kilit_ac"' not in _panel(html, 'kilitli')


def test_s3_05_bugun_biten_kilit_yalniz_saat(web):
    from datetime import datetime, timedelta
    c, a = web
    hesap(a, 'kisa', 'OF:oku')
    bitis = (datetime.now() + timedelta(minutes=5)).replace(microsecond=0)
    if bitis.date() != datetime.now().date():
        pytest.skip('gece yarısına 5 dakikadan az var')
    _kilitle(a, 'kisa', bitis.strftime('%Y-%m-%d %H:%M:%S'))
    login(c)
    satir = duz(_satir(c.get('/yonetim/kullanicilar').get_data(as_text=True), 'kisa'))
    assert 'Kilitli: %s kadar' % bitis.strftime('%H:%M') in satir and bitis.strftime('%d.%m.%Y') not in satir


def test_s3_05_superadmin_sahip_kilidini_acamaz(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    _kilitle(a, 'sahip1')
    login(c)
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    assert 'value="kilit_ac"' not in _panel(html, 'sahip1')
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'kilit_ac', 'ad': 'sahip1'})
    assert r.status_code == 403
    assert kullanicilar.bul(a, 'sahip1')['kilit_bitis']


# ================================================================ S3-06: Rol sütunu, 2FA notu ve sıralama
def test_s3_06_rol_etiketi_seviye_adiyla_ayni(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt', 'Onaycı')
    hesap(a, 'yetkisiz', 'OF:oku', 'Yetkisiz')
    sql(a, "UPDATE panel_kullanicilari SET yetki='' WHERE kullanici_adi='yetkisiz'")
    hesap(a, 'lider', 'OF:oku,kt,duzenle,sil;GA:oku', 'Lider')
    login(c)
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    rol = lambda ad: re.search(r'data-rol-etiketi="([^"]*)"', _satir(html, ad)).group(1)  # noqa: E731
    assert rol('onayci') == 'Onay', rol('onayci')
    assert rol('yetkisiz') == 'Proje yetkisi yok'
    assert rol('lider') == 'Proje admini'
    assert yetki.liste_rol_etiketi(yetki.coz('OF:oku,duzenle;GA:oku')) == 'Düzenleyici'


def test_s3_06_iki_adim_notu_tekrar_etmez(web):
    c, a = web
    hesap(a, 'okur', 'OF:oku')  # iki_adim_zorunlu=0 → "Zorunlu değil" etiketi
    login(c)
    satir = _satir(c.get('/yonetim/kullanicilar').get_data(as_text=True), 'okur')
    assert 'Zorunlu değil' in satir and 'hesap ayarı: zorunlu değil' not in satir
    assert 'data-iki-adim-hesap="degil"' in satir  # işaret yine yazılır


def test_s3_06_liste_rol_ve_ada_gore_sirali(web):
    c, a = web
    hesap(a, 'aaa', 'OF:oku', 'Zeki Proje')
    hesap(a, 'zzz', 'sahip', 'Sahip Kişi')
    hesap(a, 'mmm', 'OF:oku', 'Ahmet Proje')
    login(c)
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    sira = re.findall(r'<tr class="kullanici-satiri[^"]*" id="kullanici-([^"]+)"', html)
    assert sira == ['zzz', 'testadmin', 'mmm', 'aaa'], sira


# ================================================================ S3-08: son sahibin kendi formu
def test_s3_08_son_sahip_rol_secemez_ve_ileti_dogru(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    login(c, 'sahip1')
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    panel = _panel(html, 'sahip1')
    for rol in ('admin', 'superadmin'):
        assert re.search(r'name="rol" value="%s"[^>]*disabled' % rol, panel), rol
    assert 'data-son-sahip' in panel and 'Son sahip' in duz(panel)
    # Başka sahibin formu kilitli değil
    hesap(a, 'sahip2', 'sahip')
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    assert 'data-son-sahip' not in _panel(html, 'sahip1') and not re.search(r'name="rol" value="admin"[^>]*disabled', _panel(html, 'sahip1'))
    sql(a, "UPDATE panel_kullanicilari SET aktif=0 WHERE kullanici_adi='sahip2'")
    # Sürüm alanı olmayan istemci: "başka admin değiştirdi" denmez
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'guncelle', 'ad': 'sahip1', 'rol': 'superadmin', 'aktif': '1',
                                              'onay': 'sahip1'})
    metin = r.get_data(as_text=True)
    assert 'başka bir admin' not in metin and 'Hesap sürümü' in metin
    assert yetki.sahip_mi(kullanicilar.bul(a, 'sahip1')['yetki'])


# ================================================================ S3-09: süperadminler arası 2FA cihaz iptali (metin)
def test_s3_09_sayfa_metni_kararla_celismez(web):
    c, a = web
    login(c)
    html = c.get('/yonetim/kullanicilar').get_data(as_text=True)
    ust = duz(html.split('<section class="sayfa-baslik">', 1)[1].split('</section>', 1)[0])
    assert 'yalnız sahip düzenler' in ust
    assert 'iki adımlı doğrulamasını' in ust and 'süperadmin' in ust.split('yalnız sahip düzenler', 1)[1], ust
    assert ust.count('yalnız') == 1 and 'Tek istisna: telefon kaybında' in ust, ust  # inceleme: 'yalnız … yalnız' tekrarı yok


# ================================================================ S3-10: Proje / Kategoriler
def test_s3_10_katalog_tek_ekleme_ve_metinler(web):
    c, a = web
    kayit(a, '7001', 'DDS', proje='OF'); kayit(a, '7001', 'DDS', proje='OF'); kayit(a, '7001', 'ARK', proje='GA')
    sql(a, "UPDATE kayitlar SET silindi=1 WHERE proje='GA'")
    kayit(a, '7001', 'ARK', proje='GA')
    login(c)
    html = c.get('/yonetim/katalog').get_data(as_text=True)
    baslik = html.split('<section class="sayfa-baslik">', 1)[1].split('</section>', 1)[0]
    assert 'href="#yeni-proje"' not in baslik and 'href="#yeni-kategori"' not in baslik
    assert html.count('href="#yeni-proje"') == 0 and 'id="yeni-proje"' in html
    assert 'normal adminlere' not in html and 'proje kullanıcılarına' in html
    assert 'Yeni proje, proje kullanıcılarına otomatik açılmaz' in html and 'proje proje' not in html  # inceleme: virgül
    m = re.findall(r'data-proje-kayit-sayisi="(\d+)" data-proje="([A-Z]+)"', html)
    sayilar = {p: int(n) for n, p in m}
    assert sayilar.get('OF') == 2 and sayilar.get('GA') == 1 and sayilar.get('PP') == 0, sayilar


# ================================================================ S3-11: soru kutusu başlığı
def test_s3_11_hazir_soru_basligi_etiketle():
    js = (katalog.__file__.rsplit('/', 1)[0] + '/static/katalog.js')
    metin = open(js, encoding='utf-8').read()
    assert 'Hazır soru: ${question.preset}' not in metin
    assert re.search(r'Hazır soru: \$\{[^}]*presets\[question\.preset\][^}]*label', metin), 'başlıkta hazır sorunun etiketi yok'


# ================================================================ S3-12: Proje / Kategoriler sunucu hata metinleri
def test_s3_12_bozuk_json_ve_revision_turkce(web):
    c, a = web
    login(c)
    taban = {'csrf': csrf(c), 'islem': 'kategori_kaydet', 'code': 'yeni_k', 'label': 'Yeni', 'mode': 'custom', 'projects': ['OF']}
    r = c.post('/yonetim/katalog', data=dict(taban, questions_json='{bozuk'))
    metin = r.get_data(as_text=True)
    assert r.status_code == 400 and 'Expecting' not in metin and 'Sorular okunamadı' in metin, duz(metin)[:400]
    r = c.post('/yonetim/katalog', data=dict(taban, questions_json='[]', revision='abc'))
    metin = r.get_data(as_text=True)
    assert r.status_code == 400 and 'invalid literal' not in metin and 'Revision' not in metin, duz(metin)[:400]
    r = c.post('/yonetim/katalog', data={'csrf': csrf(c), 'islem': 'proje_kaydet', 'code': 'YENI', 'label': '', 'color': '#112233'})
    metin = r.get_data(as_text=True)
    assert 'Görünen ad zorunludur' in metin and 'etiketi' not in duz(metin).split('Kullanıcı yetkileri', 1)[-1][:300]


@pytest.mark.parametrize('cagri', [
    lambda c: katalog.save_category(c, 'k1', 'K', mode='custom', projects='OF', questions=[], actor='t'),
    lambda c: katalog.save_category(c, 'k1', 'K', mode='custom', projects=['OF'], questions=[], actor='t'),
    lambda c: katalog.save_category(c, 'k1', 'K', mode='custom', projects=['OF'],
                                    questions=[{'key': 'a', 'label': 'A', 'type': 'select', 'options': []}], actor='t'),
    lambda c: katalog.save_category(c, 'k1', 'K', mode='custom', projects=['OF'],
                                    questions=[{'key': 'a', 'label': 'A', 'type': 'xx'}], actor='t'),
    lambda c: katalog.save_category(c, 'k1', 'K', mode='tek_uye', projects=['OF'], actor='t', expected_revision='x'),
    lambda c: katalog.save_project(c, 'YENI', '', '#112233', actor='t'),
])
def test_s3_12_katalog_iletileri_turkce(web, cagri):
    c, a = web
    con = db.baglan(a['DB'])
    try:
        with pytest.raises(ValueError) as e:
            cagri(con)
    finally:
        con.close()
    for yabanci in ('Revision', 'revision', 'projects', 'Custom', 'Select', 'Text ', 'text veya select', 'etiketi'):
        assert yabanci not in str(e.value), str(e.value)


# ================================================================ S3-14: profil üst bölümü (tek ayar girişi)
def test_s3_14_profilde_tek_ayar_girisi(web):
    c, a = web
    kisi(a, '5001', 'OF', ad='ayse')
    login(c)
    html = c.get('/telegram/kullanici/5001/kanitlar').get_data(as_text=True)
    assert 'Profil ayarları' not in html
    assert html.count('ayarları</') == 1 and 'href="/kisiler/5001"' in html
    ozet = html.split('class="profil-ozet kart"', 1)[1].split('</section>', 1)[0]
    assert 'name="op" value="ana_proje"' in ozet, 'beklenen ana proje ataması özet kartında değil'


# ================================================================ S3-15: Kişi düzenle — proje admininde gönderim kartı
def test_s3_15_proje_admini_gonderim_durumu(web):
    c, a = web
    kisi(a, '5001', 'OF', ad='ayse')
    proje_admini(a)
    login(c, 'lider')
    html = c.get('/kisiler/5001').get_data(as_text=True)
    assert 'Gönderimi durdur' not in html and 'Gönderim durumu' in html
    assert 'id="sinir-baslik"' not in html  # sınır bilgisi aynı salt-okunur kartta
    assert 'Günde en çok' in html or 'Sınır yok' in html
    cikis(c)
    login(c)
    html = c.get('/kisiler/5001').get_data(as_text=True)
    assert '>Gönderimi durdur</h2>' in html and 'id="sinir-baslik"' in html
