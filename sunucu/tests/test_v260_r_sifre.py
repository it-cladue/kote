# -*- coding: utf-8 -*-
"""2.6.0 (Takım R) — Şifre belirleme, sahipte görme, şifre kasası ve kendi hesabında sıfırlama hatası.

Operatör isteği: "Sahip ve süperadmin kişinin yeni şifresini kendileri yazabilsin ya da ürettirebilsin; sahip, belirlenen
ve hâlâ geçerli olan şifreyi her zaman görebilsin. Sahip kendi satırında işlem yapınca dışarı atılmasın."

Kapsam:
  1. Kök neden: kendi satırında 'sifre' reddedilir (hiçbir şey değişmez, oturum kalır); kendi 'guncelle' işleminden sonra
     session['sv'] tazelenir (oturum düşmez); kendi satırında "Şifre belirle" yerine Şifre sayfası bağlantısı.
  2. app/sifre_kasasi.py: HMAC-SHA256 CTR + encrypt-then-MAC, kullanıcı adı bağlı, 'v1.' biçimi; çözülemezse None.
  3. Şema (core_schema_260_sifre): belirlenen_sifre_sakli / _zaman / _kim; şifre başka yoldan değişince NULL,
     sifre_degistir 1 → 0 olunca SİLİNMEZ; denetim ve şablon bu değerleri taşımaz.
  4. "Şifre belirle": isteğe bağlı yeni_sifre (boşsa üretilir; doluysa parola kuralı), "Kişi ilk girişte kendi şifresini
     belirlesin" kutusu (varsayılan işaretsiz), denetime 'sifre_belirle' (şifresiz), kart bir kez.
  5. Sahipte görme: POST /yonetim/kullanicilar/sifre-goster (sahip, CSRF, no-store, 404/409, dakikada 1 denetim satırı).
  6. CLI sifre-sifirla --uret.
  7. 2FA sıfırlama matrisi (değişmedi; sabitlenir).
Tarayıcı senaryosu: tests/v260_r_tarayici.js (test_v260_r_gorunurluk.py çalıştırır)."""
import json
import os
import re
import sqlite3
import subprocess
import sys

import pytest

from app import db, kullanicilar, sifre_kasasi
from tests.test_web import web, login, csrf  # noqa: F401
from tests.test_v241_iki_adim import PW, satirlar, cikis, oturum_var  # noqa: F401

GOSTER = '/yonetim/kullanicilar/sifre-goster'
KENDI_MESAJ = 'Kendi şifrenizi buradan değiştiremezsiniz'
BAYRAK = 'core_schema_260_sifre'
ALANLAR = ('belirlenen_sifre_sakli', 'belirlenen_sifre_zaman', 'belirlenen_sifre_kim')


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, PW, iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def u(a, ad):
    return kullanicilar.bul(a, ad)


def panel(html, ad):
    return html.split('id="duzenle-%s"' % ad)[1].split('</tr>')[0]


def belirle(c, a, ad, yeni_sifre='', ilk=False, **ek):
    veri = {'csrf': csrf(c), 'islem': 'sifre', 'ad': ad, 'expected_version': u(a, ad)['hesap_surumu'], 'yeni_sifre': yeni_sifre}
    if ilk:
        veri['ilk_giriste_degissin'] = '1'
    veri.update(ek)
    return c.post('/yonetim/kullanicilar', data=veri)


def goster(c, ad):
    return c.post(GOSTER, data={'ad': ad}, headers={'X-CSRF': csrf(c), 'Accept': 'application/json'})


def anahtarlar():
    from app import panel as p
    return [p.app.secret_key] + list(p.app.config.get('SECRET_KEY_FALLBACKS') or [])


def tum_tablolarda_yok(a, metin):
    """Veritabanındaki HİÇBİR tablo ve sütunda düz metin şifre bulunmamalı (denetim, ayarlar, hesaplar ...)."""
    con = sqlite3.connect(a['DB'])
    try:
        tablolar = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        for t in tablolar:
            for satir in con.execute('SELECT * FROM "%s"' % t):
                for deger in satir:
                    if isinstance(deger, bytes):
                        deger = deger.decode('utf-8', 'replace')
                    assert metin not in str(deger if deger is not None else ''), (t, deger)
    finally:
        con.close()


def kart(html):
    return html.split('id="gecici-sifre"', 1)[1].split('</section>', 1)[0]


# ================================================================ 1. Kök neden: kendi hesabı

def test_kendi_sifre_belirleme_reddedilir_oturum_kalir(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    login(c, 'sahip1')
    once = u(a, 'sahip1')
    r = belirle(c, a, 'sahip1', yeni_sifre='Yepyeni-Sifre-881')
    assert r.status_code == 200 and 'Hata: ' + KENDI_MESAJ in r.data.decode()
    sonra = u(a, 'sahip1')
    for alan in ('session_version', 'sifre_hash', 'hesap_surumu', 'sifre_degistir', 'belirlenen_sifre_sakli'):
        assert sonra[alan] == once[alan], alan
    # Oturum açık kalır (2.5.7'de bir sonraki istek /giris?neden=oturum'a düşüyordu).
    assert c.get('/yonetim/kullanicilar').status_code == 200 and oturum_var(c)
    assert not satirlar(a, "SELECT 1 FROM denetim WHERE islem='sifre_belirle'")
    # Süperadmin kendi hesabında da aynı açıklamayı alır (403 değil, hiçbir şey değişmez).
    cikis(c); login(c)
    r = belirle(c, a, 'testadmin')
    assert r.status_code == 200 and KENDI_MESAJ in r.data.decode() and c.get('/').status_code == 200


def test_kendi_satirinda_sifre_degistir_baglantisi(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    for ad in ('sahip1', 'testadmin'):
        login(c, ad)
        p = panel(c.get('/yonetim/kullanicilar').data.decode(), ad)
        islemler = p.split('data-islemler', 1)[1]
        assert 'data-kendi-sifre' in islemler and 'href="/sifre"' in islemler and '>Şifre değiştir</a>' in islemler, ad
        assert 'Kendi şifrenizi Şifre sayfasından değiştirirsiniz; mevcut şifrenizi sorar, oturumunuz açık kalır.' in islemler
        assert '>Kaydet ve göster</button>' not in islemler and 'data-sifre-belirle' not in islemler, ad
        cikis(c)
    login(c, 'sahip1')
    p = panel(c.get('/yonetim/kullanicilar').data.decode(), 'okur')
    assert 'data-sifre-belirle' in p and '>Kaydet ve göster</button>' in p and 'data-kendi-sifre' not in p


def test_kendi_guncelle_oturumu_dusurmez(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    login(c, 'sahip1')
    once = u(a, 'sahip1')
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'guncelle', 'ad': 'sahip1', 'expected_version': once['hesap_surumu'],
                                              'rol': 'sahip', 'aktif': '1', 'gorunen_ad': 'Yeni Sahip Adı', 'onay': 'sahip1'})
    assert r.status_code == 302
    assert u(a, 'sahip1')['ad'] == 'Yeni Sahip Adı' and u(a, 'sahip1')['session_version'] > once['session_version']
    sayfa = c.get('/yonetim/kullanicilar')
    assert sayfa.status_code == 200 and 'Yeni Sahip Adı' in sayfa.data.decode() and oturum_var(c)
    # Kendi satırında Düzenle formundan şifre gönderilirse reddedilir; oturum yine kalır.
    hash_once = u(a, 'sahip1')['sifre_hash']
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'guncelle', 'ad': 'sahip1', 'expected_version': u(a, 'sahip1')['hesap_surumu'],
                                              'rol': 'sahip', 'aktif': '1', 'gorunen_ad': 'X', 'sifre': 'Baska-Sifre-9911', 'onay': 'sahip1'})
    assert r.status_code == 200 and KENDI_MESAJ in r.data.decode()
    assert u(a, 'sahip1')['sifre_hash'] == hash_once and u(a, 'sahip1')['ad'] == 'Yeni Sahip Adı'
    assert c.get('/').status_code == 200


# ================================================================ 4-5. Şifre belirleme ve sahipte görme

def test_sahip_elle_sifre_belirler_ve_gorur(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    hedef = c.application.test_client(); login(hedef, 'okur'); assert hedef.get('/').status_code == 200
    login(c, 'sahip1')
    sifre = 'Elle-Yazilan-Sifre-42'
    sv = u(a, 'okur')['session_version']
    r = belirle(c, a, 'okur', yeni_sifre=sifre)
    assert r.status_code == 302 and r.headers['Location'].endswith('#gecici-sifre')
    k = u(a, 'okur')
    assert kullanicilar.parola_dogru(a, 'okur', sifre) and k['sifre_degistir'] == 0  # kutu varsayılan işaretsiz: şifre kalıcı
    assert k['session_version'] > sv and hedef.get('/').status_code in (302, 401)  # hedefin oturumu düştü
    assert k['belirlenen_sifre_sakli'].startswith('v1.') and sifre not in k['belirlenen_sifre_sakli']
    assert k['belirlenen_sifre_kim'] == 'sahip1' and k['belirlenen_sifre_zaman']
    html = c.get('/yonetim/kullanicilar').data.decode()
    kk = kart(html)
    assert 'Belirlediğiniz şifre' in kk and sifre in kk and 'data-kopyala="%s"' % sifre in kk
    # Başlık tekrar etmez: üst etiket "Belirlediğiniz şifre", h2 "<ad> için şifre", alan adı "Şifre" (kalıcı şifre "geçici" değil)
    assert kk.count('Belirlediğiniz şifre') == 1 and '<b>okur</b> için şifre</h2>' in kk and '<dt>Şifre</dt>' in kk
    assert 'Bu şifre bu sayfada bir kez görünür.' in kk
    assert "Kişi değiştirene kadar Kullanıcılar → Düzenle → İşlemler'den yeniden görebilirsiniz." in kk
    # İkinci GET: kart yok, düz metin yok; sahipte maskeli "Geçerli şifre" satırı (değer HTML'e gömülmez)
    html = c.get('/yonetim/kullanicilar').data.decode()
    assert 'id="gecici-sifre"' not in html and sifre not in html and k['belirlenen_sifre_sakli'] not in html
    p = panel(html, 'okur')
    assert 'data-sifre-sakli="okur"' in p and '<b>Geçerli şifre</b>' in p and '<code data-sifre-deger>••••••••</code>' in p
    assert '>Göster</button>' in p and '>Kopyala</button>' in p
    assert 'Belirleyen: sahip1 · ' in p and 'Kişi şifresini değiştirince görünmez olur.' in p
    assert p.index('data-sifre-sakli') < p.index('data-sifre-belirle')  # İşlemler bloğunun başında
    satir = html.split('id="kullanici-okur"')[1].split('</tr>')[0]
    assert '>Göster<' not in satir and 'sahipte görülebilir' in satir  # listede düğme yok, yalnız başlık notu
    # Uç
    r = goster(c, 'okur')
    assert r.status_code == 200 and r.json == {'ok': True, 'sifre': sifre}
    assert 'no-store' in r.headers['Cache-Control']
    assert goster(c, 'okur').json['sifre'] == sifre
    assert len(satirlar(a, "SELECT 1 FROM denetim WHERE islem='sifre_goruntule' AND hedef_id='okur'")) == 1  # dakikada en çok 1
    assert c.post(GOSTER, data={'ad': 'okur'}).status_code == 400  # CSRF yok
    # Denetim: şifre yok; kaynak 'elle', ilk girişte değişsin 0
    d = satirlar(a, "SELECT * FROM denetim WHERE islem='sifre_belirle'")
    assert len(d) == 1 and d[0]['kullanici'] == 'sahip1' and d[0]['hedef_id'] == 'okur' and d[0]['hedef_turu'] == 'hesap'
    assert json.loads(d[0]['yeni']) == {'kaynak': 'elle', 'ilk_giriste_degissin': 0}
    for satir in satirlar(a, "SELECT eski,yeni FROM denetim WHERE islem='kullanici_guncelle'"):
        assert 'belirlenen' not in (satir['eski'] or '') + (satir['yeni'] or '')
    tum_tablolarda_yok(a, sifre)
    # İşlem Geçmişi adları
    from app import panel as pm
    assert pm.ISLEM_ADLARI['sifre_belirle'] == 'Şifre belirledi' and pm.DENETIM_ADLARI['sifre_belirle'] == 'Şifre belirleme'
    assert 'Şifre belirleme' in c.get('/denetim').data.decode()
    # Kutu kaldırılınca (sifre_degistir 1 → 0) değer kalır
    belirle(c, a, 'okur', ilk=True)
    assert u(a, 'okur')['sifre_degistir'] == 1 and u(a, 'okur')['belirlenen_sifre_sakli']
    c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'guncelle', 'ad': 'okur', 'expected_version': u(a, 'okur')['hesap_surumu'],
                                          'rol': 'admin', 'projeler': ['OF'], 'seviye_OF': 'goruntuleyici', 'aktif': '1'})
    assert u(a, 'okur')['sifre_degistir'] == 0 and u(a, 'okur')['belirlenen_sifre_sakli']
    assert goster(c, 'okur').json['ok']
    # Pasife alma da silmez
    c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'pasif', 'ad': 'okur', 'expected_version': u(a, 'okur')['hesap_surumu']})
    assert u(a, 'okur')['aktif'] == 0 and u(a, 'okur')['belirlenen_sifre_sakli']


def test_bos_alan_uretir_ve_ilk_giris_kutusu(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    login(c, 'sahip1')
    assert belirle(c, a, 'okur', ilk=True).status_code == 302
    kk = kart(c.get('/yonetim/kullanicilar').data.decode())
    sifre = kk.split('id="gecici-sifre-deger">')[1].split('<')[0]
    assert re.fullmatch(r'[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}-[A-Za-z0-9]{4}', sifre)
    assert kullanicilar.parola_politikasi('okur', sifre) is None and kullanicilar.parola_dogru(a, 'okur', sifre)
    assert u(a, 'okur')['sifre_degistir'] == 1 and 'Belirlediğiniz şifre' not in kk and 'Üretilen şifre' in kk
    assert json.loads(satirlar(a, "SELECT yeni FROM denetim WHERE islem='sifre_belirle'")[0]['yeni']) == {'kaynak': 'uretildi', 'ilk_giriste_degissin': 1}
    assert goster(c, 'okur').json['sifre'] == sifre  # ilk girişte değişecek olsa da kişi değiştirene kadar görünür
    p = panel(c.get('/yonetim/kullanicilar').data.decode(), 'okur')
    form = p.split('data-sifre-belirle', 1)[1].split('</form>', 1)[0]
    for metin in ('<b>Şifre belirle</b>', 'Boş bırakırsanız güçlü bir şifre üretilir. Açık oturumları kapanır.', 'Yeni şifre (isteğe bağlı)',
                  'En az 8 karakter; kullanıcı adını içeremez; yaygın şifreler kabul edilmez.', '>Kaydet ve göster</button>',
                  'name="yeni_sifre"', 'name="ilk_giriste_degissin"', 'Kişi ilk girişte kendi şifresini belirlesin'):
        assert metin in form, metin
    assert not re.search(r'name="ilk_giriste_degissin"[^>]*checked', form)  # varsayılan işaretsiz
    assert 'data-onay="okur için yeni şifre belirlensin mi? Eski şifre geçersiz olur."' in p


@pytest.mark.parametrize('kotu', ['okur-Sifre-1234', 'password123', 'Ab3-xyz'])
def test_politika_reddi_panel_acik_kalir(web, kotu):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    login(c, 'sahip1')
    once = u(a, 'okur')
    r = belirle(c, a, 'okur', yeni_sifre=kotu)
    html = r.data.decode()
    assert r.status_code == 200 and 'Hata: ' in html
    assert u(a, 'okur')['sifre_hash'] == once['sifre_hash'] and u(a, 'okur')['belirlenen_sifre_sakli'] is None
    assert '<tr id="duzenle-okur" class="duzenle-satiri">' in html  # panel açık (hidden yok)
    assert not satirlar(a, "SELECT 1 FROM denetim WHERE islem='sifre_belirle'")


def test_kisi_degistirince_ve_diger_yollarda_silinir(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    login(c, 'sahip1')
    belirle(c, a, 'okur', yeni_sifre='Ilk-Belirlenen-771')
    assert u(a, 'okur')['belirlenen_sifre_sakli']
    # (a) Kişi kendi /sifre sayfasından değiştirir → NULL; uç 404; panelde "görülemez" notu
    k = c.application.test_client()
    k.get('/giris')
    with k.session_transaction() as s:
        tok = s['csrf']
    assert k.post('/giris', data={'csrf': tok, 'kullanici': 'okur', 'sifre': 'Ilk-Belirlenen-771'}).status_code == 302
    assert k.post('/sifre', data={'csrf': csrf(k), 'eski': 'Ilk-Belirlenen-771', 'yeni': 'Kendi-Yeni-Sifrem-55', 'yeni2': 'Kendi-Yeni-Sifrem-55'}).status_code == 302
    assert all(u(a, 'okur')[x] is None for x in ALANLAR)
    r = goster(c, 'okur')
    assert r.status_code == 404 and r.json['ok'] is False and r.json['hata'] == 'Saklanan şifre yok (kişi şifresini değiştirmiş olabilir).'
    p = panel(c.get('/yonetim/kullanicilar').data.decode(), 'okur')
    assert 'Kişi kendi şifresini belirledi; görülemez. Gerekirse yeni şifre belirleyin.' in p and 'data-sifre-sakli=' not in p
    # (b) Düzenle'deki sifre alanı (arka uç) → NULL
    belirle(c, a, 'okur', yeni_sifre='Ikinci-Belirlenen-772')
    assert u(a, 'okur')['belirlenen_sifre_sakli']
    c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'guncelle', 'ad': 'okur', 'expected_version': u(a, 'okur')['hesap_surumu'],
                                          'rol': 'admin', 'projeler': ['OF'], 'seviye_OF': 'goruntuleyici', 'aktif': '1', 'sifre': 'Duzenle-Alani-773'})
    assert kullanicilar.parola_dogru(a, 'okur', 'Duzenle-Alani-773') and all(u(a, 'okur')[x] is None for x in ALANLAR)
    # (c) CLI yolu (kullanicilar.guncelle, islem_yapan='sunucu-cli') → NULL
    belirle(c, a, 'okur', yeni_sifre='Ucuncu-Belirlenen-774')
    kullanicilar.guncelle(a, 'okur', sifre='Cli-Verilen-Sifre-775', sifre_degistir=1, aktif=1, islem_yapan='sunucu-cli')
    assert all(u(a, 'okur')[x] is None for x in ALANLAR)


def test_gorulemez_notu_hesabin_durumuna_gore(web):
    """Saklı değer yokken not, kişinin gerçekten kendi şifresini belirlediği durumla (giriş yapmış, değiştirme zorunluluğu
    yok) sınırlıdır; hiç giriş yapmamış ya da şifresi başka yoldan konmuş hesapta nötr not çıkar."""
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    kullanicilar.ekle(a, 'hicgirmedi', 'OF:oku', PW, iki_adim_zorunlu=0)  # sunucu yolu: saklı değer yok, hiç giriş yok
    login(c, 'sahip1')
    p = panel(c.get('/yonetim/kullanicilar').data.decode(), 'hicgirmedi')
    assert 'data-sifre-gorulemez' in p and 'Kişi kendi şifresini belirledi' not in p
    assert 'Saklanan şifre yok; görülemez' in p and 'Gerekirse yeni şifre belirleyin.' in p


def test_superadmin_belirler_ama_goremez(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    login(c)  # süperadmin
    assert belirle(c, a, 'okur').status_code == 302
    html = c.get('/yonetim/kullanicilar').data.decode()
    kk = kart(html)
    sifre = kk.split('id="gecici-sifre-deger">')[1].split('<')[0]
    assert 'Bu şifre bu sayfada bir kez görünür.' in kk and 'yeniden görebilirsiniz' not in kk  # sahip cümlesi süperadmine yok
    assert goster(c, 'okur').status_code == 403
    html = c.get('/yonetim/kullanicilar').data.decode()
    assert 'data-sifre-sakli="' not in html and '<b>Geçerli şifre</b>' not in html and 'sahipte görülebilir' not in html
    assert u(a, 'okur')['belirlenen_sifre_kim'] == 'testadmin'
    cikis(c); login(c, 'sahip1')
    p = panel(c.get('/yonetim/kullanicilar').data.decode(), 'okur')
    assert 'Belirleyen: testadmin · ' in p
    assert goster(c, 'okur').json['sifre'] == sifre


def test_sifre_goruntule_satiri_yalniz_sahipte(web):
    """Koordinatör kararı (birleştirme): 'sifre_goruntule' teknik olaydır. İşlem Geçmişi'nde "Şifre görüntüleme" satırını
    yalnız sahip görür; süperadmin şifreyi de, sahibin kime baktığını da görmez. 'sifre_belirle' hesap olayıdır (ikisi görür)."""
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    from app import teknik_yuzey
    assert teknik_yuzey.teknik_islem_mi('sifre_goruntule') and not teknik_yuzey.teknik_islem_mi('sifre_belirle')
    login(c, 'sahip1')
    assert belirle(c, a, 'okur', yeni_sifre='Elle-Yazilan-Sifre-42').status_code == 302
    assert goster(c, 'okur').status_code == 200
    assert len(satirlar(a, "SELECT 1 FROM denetim WHERE islem='sifre_goruntule'")) == 1
    den = c.get('/denetim').data.decode()
    assert 'Şifre görüntüleme' in den and 'Şifre belirleme' in den
    csv = c.get('/denetim.csv').data.decode('utf-8', 'replace')
    assert 'Şifre görüntüleme' in csv
    cikis(c); login(c)  # süperadmin
    den = c.get('/denetim').data.decode()
    assert 'Şifre görüntüleme' not in den and 'sifre_goruntule' not in den and 'Şifre belirleme' in den
    csv = c.get('/denetim.csv').data.decode('utf-8', 'replace')
    assert 'Şifre görüntüleme' not in csv and 'sifre_goruntule' not in csv
    ana = c.get('/').data.decode()
    assert 'Belirlenen şifreyi görüntüledi' not in ana


def test_superadmin_yetki_sinirlari(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'ikinci', 'admin')
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    login(c)
    for ad in ('sahip1', 'ikinci'):
        r = belirle(c, a, ad, yeni_sifre='Superadmin-Denemesi-81')
        assert r.status_code == 403 and 'yalnız sahip' in r.data.decode(), ad
        assert u(a, ad)['belirlenen_sifre_sakli'] is None and kullanicilar.parola_dogru(a, ad, PW)
    # Proje kullanıcısı Kullanıcılar sayfasına ve uca hiç erişemez
    hesap(a, 'lider', 'OF:oku,kt')
    cikis(c); login(c, 'lider')
    assert c.get('/yonetim/kullanicilar').status_code == 403
    assert goster(c, 'sahip1').status_code == 403


def test_cozulemeyen_deger_409_ve_olmayan_hesap(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute('UPDATE panel_kullanicilari SET belirlenen_sifre_sakli=?,belirlenen_sifre_zaman=?,belirlenen_sifre_kim=? WHERE kullanici_adi=?',
                    (sifre_kasasi.sifrele('z' * 64, 'okur', 'Eski-Anahtarla-99'), db.simdi(), 'sahip1', 'okur'))
    con.close()
    login(c, 'sahip1')
    r = goster(c, 'okur')
    assert r.status_code == 409 and r.json['hata'] == 'Saklanan şifre okunamıyor (sunucu anahtarı değişmiş). Yeni şifre belirleyin.'
    assert goster(c, 'yok.boyle').status_code == 404


# ================================================================ 2. Şifre kasası (birim)

def test_sifre_kasasi_birim():
    k1, k2 = 'a' * 64, 'b' * 64
    m = sifre_kasasi.sifrele(k1, 'okur', 'Çok-Gizli-Şifre-1')
    assert m.startswith('v1.') and '=' not in m and 'Gizli' not in m
    assert sifre_kasasi.coz([k1], 'okur', m) == 'Çok-Gizli-Şifre-1'
    assert sifre_kasasi.coz([k2, k1], 'okur', m) == 'Çok-Gizli-Şifre-1'  # eski anahtar (SESSION_SECRET_ESKI) ile de çözülür
    assert sifre_kasasi.coz([k2], 'okur', m) is None  # anahtar değişti
    assert sifre_kasasi.coz([k1], 'baska', m) is None  # satır başka hesaba kopyalandı
    assert sifre_kasasi.sifrele(k1, 'okur', 'x' * 20) != sifre_kasasi.sifrele(k1, 'okur', 'x' * 20)  # rastgele nonce
    govde = m[3:]
    bozuk = 'v1.' + govde[:-2] + ('AA' if govde[-2:] != 'AA' else 'BB')
    for deger in (bozuk, 'v1.', 'v1.!!!', 'v2.' + govde, govde, '', None, 123, 'v1.' + 'A' * 10):
        assert sifre_kasasi.coz([k1], 'okur', deger) is None, deger
    assert sifre_kasasi.coz([], 'okur', m) is None and sifre_kasasi.coz([None, ''], 'okur', m) is None
    uzun = 'Q' * 200  # birden çok anahtar akışı bloğu
    assert sifre_kasasi.coz([k1], 'okur', sifre_kasasi.sifrele(k1, 'okur', uzun)) == uzun
    doc = sifre_kasasi.__doc__
    assert 'kök' in doc and 'SESSION_SECRET_ESKI' in doc and 'okunamaz' in doc


def test_sifre_kasasi_kullanici_adi_cerceveli():
    """Kullanıcı adı etiket ve akış girdisine uzunluk önekiyle bağlanır: 'ab' hesabı için yazılmış değerin baytları yeniden
    bölünerek (ad'ın son baytı nonce'a, nonce'un son baytı şifreli metne kaydırılarak) önek ilişkili 'a' hesabı için geçerli
    etiket kurulamaz."""
    import base64
    import hmac
    sir = 'k' * 64
    v = sifre_kasasi.sifrele(sir, 'ab', 'Gizli-Parola-12')
    govde = v[len(sifre_kasasi.ONEK):]
    ham = base64.urlsafe_b64decode(govde + '=' * (-len(govde) % 4))
    nonce, ct, etiket = ham[:16], ham[16:-32], ham[-32:]
    kaydirilmis = b'b' + nonce[:15], bytes([nonce[15]]) + ct
    _, k_mac = sifre_kasasi._anahtarlar(sir)
    assert not hmac.compare_digest(sifre_kasasi._etiket(k_mac, b'a', *kaydirilmis), etiket)
    sahte = sifre_kasasi.ONEK + base64.urlsafe_b64encode(kaydirilmis[0] + kaydirilmis[1] + etiket).decode().rstrip('=')
    assert sifre_kasasi.coz([sir], 'a', sahte) is None
    assert sifre_kasasi.coz([sir], 'ab', v) == 'Gizli-Parola-12'


def test_gecici_ayar_satiri_sifreli_ve_eski_duz_satir(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    login(c, 'sahip1')
    belirle(c, a, 'okur', yeni_sifre='Ayar-Satiri-Sifre-61')
    con = db.baglan(a['DB'])
    try:
        satir = con.execute("SELECT deger FROM ayarlar WHERE anahtar LIKE 'gecici_sifre:%'").fetchone()['deger']
    finally:
        con.close()
    veri = json.loads(satir)
    assert 'Ayar-Satiri-Sifre-61' not in satir and veri['sifre'].startswith('v1.')
    assert sifre_kasasi.coz(anahtarlar(), 'okur', veri['sifre']) == 'Ayar-Satiri-Sifre-61'
    assert 'Ayar-Satiri-Sifre-61' in c.get('/yonetim/kullanicilar').data.decode()
    # Geriye uyum: güncellemeden önce yazılmış düz biçimli satır yine bir kez gösterilir
    tok = 'd' * 32
    con = db.baglan(a['DB'])
    with db.transaction(con):
        db.ayar_yaz(con, 'gecici_sifre:' + tok, json.dumps({'ad': 'okur', 'sifre': 'Eski-Duz-Bicim-62', 'uretildi': True, 'zaman': db.simdi()}))
    con.close()
    with c.session_transaction() as s:
        s['gecici_sifre'] = tok
    assert 'id="gecici-sifre-deger">Eski-Duz-Bicim-62<' in c.get('/yonetim/kullanicilar').data.decode()
    # Şifreli ama çözülemeyen satır: kart gösterilmez, 500 yok
    con = db.baglan(a['DB'])
    with db.transaction(con):
        db.ayar_yaz(con, 'gecici_sifre:' + tok, json.dumps({'ad': 'okur', 'sifre': sifre_kasasi.sifrele('q' * 64, 'okur', 'X-Y-Z-12345'), 'zaman': db.simdi()}))
    con.close()
    with c.session_transaction() as s:
        s['gecici_sifre'] = tok
    r = c.get('/yonetim/kullanicilar')
    assert r.status_code == 200 and 'id="gecici-sifre"' not in r.data.decode()


def test_yeni_kullanicida_deger_saklanir(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    login(c, 'sahip1')
    veri = {'csrf': csrf(c), 'ad': 'yeni.kisi', 'gorunen_ad': 'Yeni', 'rol': 'admin', 'projeler': ['OF'], 'seviye_OF': 'goruntuleyici',
            'sifre': 'Yeni-Hesap-Sifresi-63', 'sifre_kaynak': 'elle', 'iki_adim_alan': '1', 'iki_adim_zorunlu': '1'}
    assert c.post('/yonetim/kullanicilar/yeni', data=veri).status_code == 302
    k = u(a, 'yeni.kisi')
    assert k['sifre_degistir'] == 1 and k['belirlenen_sifre_kim'] == 'sahip1' and k['session_version'] == 1
    kk = kart(c.get('/yonetim/kullanicilar').data.decode())
    assert 'İlk giriş şifresi' in kk and 'data-yeni-hesap' in kk and 'yeniden görebilirsiniz' in kk
    assert goster(c, 'yeni.kisi').json['sifre'] == 'Yeni-Hesap-Sifresi-63'
    tum_tablolarda_yok(a, 'Yeni-Hesap-Sifresi-63')
    d = satirlar(a, "SELECT yeni FROM denetim WHERE islem='kullanici_ekle' AND hedef_id='yeni.kisi'")[0]['yeni']
    assert 'belirlenen' not in d and 'v1.' not in d


# ================================================================ 3. Şema geçişi

def test_sema_gecisi_ekleme_ve_tekrarlanabilir(tmp_path):
    yol = str(tmp_path / 'eski.db')
    a = {'DB': yol}
    kullanicilar.ekle(a, 'eskihesap', 'admin', PW)
    con = sqlite3.connect(yol)
    for alan in ALANLAR:
        con.execute('ALTER TABLE panel_kullanicilari DROP COLUMN ' + alan)
    con.execute('DELETE FROM ayarlar WHERE anahtar=?', (BAYRAK,))
    con.commit(); con.close()
    c = db.baglan(yol)
    try:
        sutunlar = {r['name'] for r in c.execute('PRAGMA table_info(panel_kullanicilari)')}
        assert set(ALANLAR) <= sutunlar and db.ayar_al(c, BAYRAK) == '1'
        assert c.execute('SELECT belirlenen_sifre_sakli FROM panel_kullanicilari').fetchone()[0] is None
    finally:
        c.close()
    db.baglan(yol).close()  # ikinci kez: bayrak var, geçiş koşmaz
    assert kullanicilar.dogrula(a, 'eskihesap', PW)[0]  # mevcut giriş çalışır


# ================================================================ 6. CLI

def _cli(tmp_path, *args, env=None):
    from tests.test_genel_v22 import ROOT
    ortam = dict(os.environ, PANEL_VERI=str(tmp_path / 'veri'), GYAZO_WORKER='0')
    ortam.update(env or {})
    return subprocess.run([sys.executable, '-m', 'app.cli', *args], cwd=str(ROOT), env=ortam, capture_output=True, text=True, timeout=120)


def test_cli_uret_ve_politika(tmp_path):
    r = _cli(tmp_path, 'admin-ekle', 'kisi1', '--yetki', 'OF:oku', '--password-env', 'KANIT_PW', env={'KANIT_PW': 'Baslangic-Sifresi-1'})
    assert r.returncode == 0, r.stderr
    a = {'DB': str(tmp_path / 'veri' / 'panel.db')}
    r = _cli(tmp_path, 'sifre-sifirla', 'kisi1', '--uret')
    assert r.returncode == 0, r.stderr
    m = re.search(r'Geçici şifre: (\S+)  \(ilk girişte değiştirilecek\)', r.stdout)
    assert m and r.stdout.count(m.group(1)) == 1
    k = kullanicilar.bul(a, 'kisi1')
    assert kullanicilar.parola_dogru(a, 'kisi1', m.group(1)) and k['sifre_degistir'] == 1 and k['aktif'] == 1
    assert all(k[x] is None for x in ALANLAR)  # CLI saklamaz
    d = satirlar(a, "SELECT * FROM denetim WHERE islem='sifre_belirle'")
    assert len(d) == 1 and d[0]['kullanici'] == 'sunucu-cli' and d[0]['hedef_id'] == 'kisi1' and m.group(1) not in json.dumps(d)
    tum_tablolarda_yok(a, m.group(1))
    r = _cli(tmp_path, 'sifre-sifirla', 'kisi1', '--uret', '--password-env', 'KANIT_PW', env={'KANIT_PW': 'Baska-Sifre-77'})
    assert r.returncode != 0 and 'birlikte' in (r.stderr + r.stdout)
    r = _cli(tmp_path, 'sifre-sifirla', 'kisi1', '--password-env', 'KANIT_PW', env={'KANIT_PW': 'password123'})
    assert r.returncode != 0 and 'yaygın' in (r.stderr + r.stdout)
    r = _cli(tmp_path, 'sifre-sifirla', 'kisi1', '--password-env', 'KANIT_PW', env={'KANIT_PW': 'kisi1-uzun-sifre'})
    assert r.returncode != 0 and 'kullanıcı adını' in (r.stderr + r.stdout)
    r = _cli(tmp_path, 'sifre-sifirla', 'kisi1', '--password-env', 'KANIT_PW', '--kalici', env={'KANIT_PW': 'Elle-Verilen-Saglam-8'})
    assert r.returncode == 0 and kullanicilar.parola_dogru(a, 'kisi1', 'Elle-Verilen-Saglam-8')
    assert len(satirlar(a, "SELECT 1 FROM denetim WHERE islem='sifre_belirle'")) == 2


# ================================================================ 7. 2FA sıfırlama matrisi (değişmedi)

def test_2fa_sifirlama_matrisi(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'sahip2', 'sahip'); hesap(a, 'super2', 'admin'); hesap(a, 'okur', 'OF:oku'); hesap(a, 'lider', 'OF:oku,kt,duzenle,sil')
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)

    def sifirla(ad):
        return c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'iki_adim_sifirla', 'ad': ad, 'onay': ad}).status_code

    login(c, 'sahip1')
    for ad in ('sahip2', 'super2', 'okur', 'sahip1'):
        assert sifirla(ad) == 302, ad
    assert c.get('/').status_code == 200  # kendini sıfırlayan oturumda kalır
    cikis(c); login(c)
    for ad in ('super2', 'okur', 'testadmin'):
        assert sifirla(ad) == 302, ad
    assert sifirla('sahip1') == 403
    cikis(c); login(c, 'lider')
    assert sifirla('okur') == 403 and c.get('/yonetim/kullanicilar').status_code == 403
