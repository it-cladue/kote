# -*- coding: utf-8 -*-
"""2.5.1 (Takım I) — Kullanıcılar sayfası, herkese iki adımlı doğrulama ve süperadminin 2FA sıfırlaması.

Operatör isteği: "2FA zorunlu olmalı; daha önceden ekli olanlar girdiğinde 2FA tanımlama zorunluluğu getir; yeni hesapları
oluştururken çok garipti, düzgün yap, görünüm güzel ve basit olsun; 2FA'yı admin hesap sıfırlayabilsin."

Kapsam:
  1. Bir kerelik geçiş (core_schema_251_iki_adim_herkes): hesap ayarı "Politikaya göre" (NULL) olan her hesap "Zorunlu" (1)
     olur; 0 ve 1 olduğu gibi kalır; geçiş tekrarlanabilir; eski (2.4.1 biçimli) veritabanında da çalışır. Mevcut hesap bir
     sonraki girişte (geçici şifre değişiminden sonra) yalnız kurulum sayfasını görür; zorunluluk yine kaldırılabilir.
  2. Süperadmin (firma yöneticisi) sahip hesapları dışındaki her hesabın (proje kullanıcıları, diğer süperadminler, kendisi)
     2FA'sını sıfırlar ve güvenilen cihazlarını iptal eder; sahip herkesinkini. Yazılı onay, denetim satırı ve hedefin
     oturumlarının düşmesi 2.4.1'deki gibi; sahip hedefinde 403.
  3. Kullanıcılar sayfası: sade liste (Kullanıcı / Rol / Projeler / 2FA / Durum / Düzenle), ayrı "Yeni kullanıcı" sayfası
     (/yonetim/kullanicilar/yeni; hazır yetki seviyeleri, ayrıntılı yetkiler, üretilmiş geçici şifre, 2FA kutusu), başarı kartı,
     hazır seviye → saklanan yetki → etiket döngüsü, Düzenle paneli ve İşlemler, telefon (kart) görünümü kancaları.
Tarayıcı senaryosu: tests/kullanicilar_tarayici.js (Node + Playwright yoksa atlanır; ekranlar /tmp/kanit-ekran/p251-I/)."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app import db, iki_adim, kullanicilar, yetki
from tests.test_web import web, token, login, csrf  # noqa: F401
from tests.test_v241_iki_adim import PW, hesap, satirlar, baglanti, ayar, sahip_yap, saat, kur, cikis, oturum_var  # noqa: F401

BAYRAK = 'core_schema_251_iki_adim_herkes'
STIL = Path(__file__).resolve().parents[1] / 'app' / 'static' / 'stil.css'


def gecisi_yeniden_ac(a):
    """Canlı sunucudaki 2.5.0 → 2.5.1 güncellemesini taklit eder: bayrak silinir, bir sonraki bağlantı geçişi çalıştırır."""
    c = db.baglan(a['DB'])
    try:
        c.execute('DELETE FROM ayarlar WHERE anahtar=?', (BAYRAK,))
    finally:
        c.close()
    db.baglan(a['DB']).close()


def satir_paneli(html, ad):
    return html.split('id="duzenle-%s"' % ad)[1].split('</tr>')[0]


def liste_satiri(html, ad):
    return html.split('id="kullanici-%s"' % ad)[1].split('</tr>')[0]


def yeni_sayfa(c):
    r = c.get('/yonetim/kullanicilar/yeni')
    assert r.status_code == 200, r.status_code
    return r.data.decode()


def yeni_form_verisi(c, ad, **ek):
    veri = {'csrf': csrf(c), 'ad': ad, 'gorunen_ad': ad.title(), 'rol': 'admin', 'projeler': ['OF'], 'seviye_OF': 'goruntuleyici',
            'sifre': 'Hazir-Gecici-Parola-71', 'sifre_kaynak': 'uretildi', 'iki_adim_alan': '1', 'iki_adim_zorunlu': '1'}
    veri.update(ek)
    return veri


# ================================================================ 1. Geçiş: mevcut hesaplar zorunlu

def test_gecis_null_bir_olur_sifir_ve_bir_kalir_tekrarlanabilir(tmp_path):
    yol = str(tmp_path / 'p.db')
    c = db.baglan(yol)
    assert db.ayar_al(c, BAYRAK) == '1'  # yeni kurulum: bayrak ilk bağlantıda yazılır (boş tabloda iş yok)
    for ad, deger in (('pol', None), ('degil', 0), ('zor', 1), ('pasif', None)):
        c.execute('INSERT INTO panel_kullanicilari(kullanici_adi,sifre_hash,yetki,iki_adim_zorunlu,aktif) VALUES(?,?,?,?,?)',
                  (ad, 'x', 'OF:oku', deger, 0 if ad == 'pasif' else 1))
    c.execute('DELETE FROM ayarlar WHERE anahtar=?', (BAYRAK,))
    c.close()
    c = db.baglan(yol)
    degerler = {r['kullanici_adi']: r['iki_adim_zorunlu'] for r in c.execute('SELECT kullanici_adi,iki_adim_zorunlu FROM panel_kullanicilari')}
    assert degerler == {'pol': 1, 'degil': 0, 'zor': 1, 'pasif': 1}
    assert db.ayar_al(c, BAYRAK) == '1'
    d = [dict(r) for r in c.execute("SELECT * FROM denetim WHERE kullanici='sunucu-gecis' AND islem='kullanici_guncelle' ORDER BY anahtar")]
    assert [x['anahtar'] for x in d] == ['pasif', 'pol'] and all('politikaya göre → zorunlu' in x['aciklama'] for x in d)
    # Geçişten sonra açılan "politikaya göre" hesap (CLI) dokunulmadan kalır; bağlantı yeniden açılınca geçiş tekrar koşmaz
    c.execute("INSERT INTO panel_kullanicilari(kullanici_adi,sifre_hash,yetki) VALUES('sonra','x','OF:oku')")
    c.close()
    c = db.baglan(yol)
    assert c.execute("SELECT iki_adim_zorunlu FROM panel_kullanicilari WHERE kullanici_adi='sonra'").fetchone()[0] is None
    # Bayrak elle silinip geçiş yeniden koşsa da sonuç aynı (0 → 0, 1 → 1); yalnız yeni NULL'lar 1 olur
    c.execute('DELETE FROM ayarlar WHERE anahtar=?', (BAYRAK,))
    c.close()
    c = db.baglan(yol)
    degerler = {r['kullanici_adi']: r['iki_adim_zorunlu'] for r in c.execute('SELECT kullanici_adi,iki_adim_zorunlu FROM panel_kullanicilari')}
    assert degerler == {'pol': 1, 'degil': 0, 'zor': 1, 'pasif': 1, 'sonra': 1}
    assert iki_adim.herkese_zorunlu_gecisi(c) == 0  # doğrudan çağrı da güvenli
    c.close()


def test_gecis_eski_2_4_1_semasinda_iki_gecis_birlikte(tmp_path):
    """2.4.1 veritabanı (iki_adim_zorunlu sütunu hiç yok): 2.4.2 sütunu ekler (NULL), 2.5.1 hemen 1 yapar."""
    yol = str(tmp_path / 'eski241.db')
    c = db.baglan(yol)
    c.execute('ALTER TABLE panel_kullanicilari DROP COLUMN iki_adim_zorunlu')
    c.execute("DELETE FROM ayarlar WHERE anahtar IN ('core_schema_242_iki_adim_hesap', ?)", (BAYRAK,))
    c.execute("INSERT INTO panel_kullanicilari(kullanici_adi,sifre_hash,yetki,iki_adim_acik,iki_adim_sir) VALUES('kurulu','x','admin',1,'JBSWY3DPEHPK3PXP')")
    c.execute("INSERT INTO panel_kullanicilari(kullanici_adi,sifre_hash,yetki) VALUES('eski','x','OF:oku')")
    c.close()
    c = db.baglan(yol)
    u = {r['kullanici_adi']: dict(r) for r in c.execute('SELECT * FROM panel_kullanicilari')}
    assert u['eski']['iki_adim_zorunlu'] == 1 and u['kurulu']['iki_adim_zorunlu'] == 1
    assert iki_adim.durum_etiketi(u['eski'], 'kapali') == 'zorunlu_bekliyor'
    assert iki_adim.durum_etiketi(u['kurulu'], 'kapali') == 'acik'  # kurmuş hesap pratikte etkilenmez
    assert db.ayar_al(c, 'core_schema_242_iki_adim_hesap') == '1' and db.ayar_al(c, BAYRAK) == '1'
    c.close()


def test_gecis_sonrasi_mevcut_hesap_ilk_giriste_kurar_kaldirma_calisir(web, saat):
    c, a = web
    hesap(a, 'eski', 'OF:oku')
    kullanicilar.ekle(a, 'gecici', 'OF:oku', PW)  # geçici şifreli (sifre_degistir=1)
    hesap(a, 'kurmus', 'OF:oku')
    login(c, 'kurmus'); kur(c, a, saat, 'kurmus'); cikis(c)
    assert kullanicilar.bul(a, 'eski')['iki_adim_zorunlu'] is None
    gecisi_yeniden_ac(a)
    assert [kullanicilar.bul(a, x)['iki_adim_zorunlu'] for x in ('eski', 'gecici', 'kurmus', 'testadmin')] == [1, 1, 1, 1]
    # eski: parolayla girer, yalnız kurulum sayfası açılır
    r = login(c, 'eski')
    assert r.status_code == 302 and oturum_var(c)
    for yol in ('/', '/kayitlar', '/sifre'):
        r = c.get(yol)
        assert r.status_code == 302 and r.headers['Location'].endswith('/profil/iki-adim'), yol
    assert 'Yönetici kararıyla iki adımlı doğrulama hesabınız için zorunlu' in c.get('/profil/iki-adim').data.decode()
    kur(c, a, saat, 'eski')
    assert c.get('/kayitlar').status_code == 200
    cikis(c)
    # gecici: önce şifre değişimi, sonra kurulum
    login(c, 'gecici')
    assert c.get('/').headers['Location'].endswith('/sifre')
    assert c.post('/sifre', data={'csrf': csrf(c), 'eski': PW, 'yeni': 'Yeni-Parola-8812!', 'yeni2': 'Yeni-Parola-8812!'}).status_code == 302
    assert c.get('/').headers['Location'].endswith('/profil/iki-adim')
    cikis(c)
    # kurmuş hesap: her zamanki gibi kod sorulur, kurulum sayfasına zorlanmaz
    r = login(c, 'kurmus')
    assert r.headers['Location'].endswith('/giris/dogrulama') and not oturum_var(c)
    # süperadmin önce kendisi kurar, sonra bir hesabın zorunluluğunu kaldırabilir (2.4.2 kuralı aynen)
    c2 = c.application.test_client()
    login(c2)
    assert c2.get('/yonetim/kullanicilar').headers['Location'].endswith('/profil/iki-adim')
    kur(c2, a, saat, 'testadmin')
    hesap(a, 'serbest', 'OF:oku'); kullanicilar.guncelle(a, 'serbest', iki_adim_zorunlu=1)
    r = c2.post('/yonetim/kullanicilar', data={'csrf': csrf(c2), 'islem': 'iki_adim_zorunlu', 'ad': 'serbest', 'iki_adim_zorunlu': '0'})
    assert r.status_code == 302 and kullanicilar.bul(a, 'serbest')['iki_adim_zorunlu'] == 0
    c3 = c.application.test_client()
    login(c3, 'serbest')
    assert c3.get('/kayitlar').status_code == 200


# ================================================================ 2. Süperadmin 2FA sıfırlar (sahip hariç)

def _hepsi_kurar(c, a, saat, adlar):
    for ad in adlar:
        login(c, ad); kur(c, a, saat, ad); cikis(c)


def sifirla(c, ad, onay=None):
    return c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'iki_adim_sifirla', 'ad': ad, 'onay': ad if onay is None else onay})


def test_superadmin_sifirlar_proje_kullanicisi_diger_superadmin_ve_kendisi(web, saat):
    c, a = web
    hesap(a, 'okur', 'OF:oku'); hesap(a, 'ikinci', 'admin'); hesap(a, 'sahip1', 'sahip')
    _hepsi_kurar(c, a, saat, ('okur', 'ikinci', 'sahip1'))
    # testadmin kurar ve oturumu açık kalır
    login(c); kur(c, a, saat)
    # okur'un açık oturumu (kod adımıyla)
    okur = c.application.test_client()
    from tests.test_v241_iki_adim import parola_adimi, kod_adimi
    sir_okur = kullanicilar.bul(a, 'okur')['iki_adim_sir']
    parola_adimi(okur, 'okur'); kod_adimi(okur, saat(sir_okur), guven=True)
    assert okur.get('/kayitlar').status_code == 200
    assert satirlar(a, "SELECT 1 FROM iki_adim_cihazlar WHERE kullanici_adi='okur'")
    # yazılı onay olmadan reddedilir
    r = sifirla(c, 'okur', onay='yanlis')
    assert r.status_code == 200 and 'yazılı onay ister' in r.data.decode() and kullanicilar.bul(a, 'okur')['iki_adim_acik'] == 1
    # cihaz iptali
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'iki_adim_cihazlar', 'ad': 'okur'})
    assert r.status_code == 302 and not satirlar(a, "SELECT 1 FROM iki_adim_cihazlar WHERE kullanici_adi='okur'")
    d = satirlar(a, "SELECT kullanici,aciklama FROM denetim WHERE islem='2fa_cihaz_kaldir' AND hedef_id='okur'")
    assert d[-1]['kullanici'] == 'testadmin' and 'süperadmin iptal etti' in d[-1]['aciklama']
    sv = kullanicilar.bul(a, 'okur')['session_version']
    r = sifirla(c, 'okur', onay=' OKUR ')
    assert r.status_code == 302
    u = kullanicilar.bul(a, 'okur')
    assert not u['iki_adim_acik'] and u['iki_adim_sir'] is None and u['session_version'] == sv + 1
    assert not satirlar(a, "SELECT 1 FROM iki_adim_kurtarma WHERE kullanici_adi='okur'")
    d = satirlar(a, "SELECT * FROM denetim WHERE islem='2fa_sifirla' AND hedef_id='okur'")
    assert len(d) == 1 and d[0]['kullanici'] == 'testadmin'
    assert okur.get('/kayitlar').status_code == 302 and not oturum_var(okur)  # hedefin oturumu düştü
    assert 'sıfırlandı' in c.get('/yonetim/kullanicilar').data.decode()
    # diğer süperadmin
    assert sifirla(c, 'ikinci').status_code == 302 and not kullanicilar.bul(a, 'ikinci')['iki_adim_acik']
    # kendisi: oturumda kalır (sahibin kendi için bugünkü kuralı gibi); zorunluysa sonraki istekte kurulum sayfası
    assert sifirla(c, 'testadmin').status_code == 302 and not kullanicilar.bul(a, 'testadmin')['iki_adim_acik']
    assert oturum_var(c)
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    assert c.get('/kayitlar').status_code == 200
    # sahip hedefi: 403, hiçbir şey değişmez
    for islem in ('iki_adim_sifirla', 'iki_adim_cihazlar'):
        r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': islem, 'ad': 'sahip1', 'onay': 'sahip1'})
        assert r.status_code == 403 and "Sahibin 2FA’sını yalnız sahip sıfırlar" in r.data.decode(), islem
    assert kullanicilar.bul(a, 'sahip1')['iki_adim_acik'] == 1
    assert not satirlar(a, "SELECT 1 FROM denetim WHERE islem='2fa_sifirla' AND hedef_id='sahip1'")


def test_sahip_herkesi_sifirlar_proje_admini_403(web, saat):
    c, a = web
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'lider', 'OF:oku,kt'); hesap(a, 'okur', 'OF:oku')
    _hepsi_kurar(c, a, saat, ('sahip1', 'okur', 'testadmin'))
    kullanicilar.guncelle(a, 'lider', iki_adim_zorunlu=0)
    login(c, 'lider')
    for islem in ('iki_adim_sifirla', 'iki_adim_cihazlar'):
        assert c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': islem, 'ad': 'okur', 'onay': 'okur'}).status_code == 403
    assert kullanicilar.bul(a, 'okur')['iki_adim_acik'] == 1
    cikis(c)
    sahip_yap(a, 'testadmin')  # sahip2 olarak testadmin
    from tests.test_v241_iki_adim import parola_adimi, kod_adimi
    parola_adimi(c, 'testadmin'); kod_adimi(c, saat(kullanicilar.bul(a, 'testadmin')['iki_adim_sir']))
    assert sifirla(c, 'sahip1').status_code == 302 and not kullanicilar.bul(a, 'sahip1')['iki_adim_acik']
    assert sifirla(c, 'okur').status_code == 302
    d = satirlar(a, "SELECT kullanici FROM denetim WHERE islem='2fa_sifirla' ORDER BY id")
    assert [x['kullanici'] for x in d] == ['testadmin', 'testadmin']


def test_satir_arayuzu_sifirlama_izinleri(web, saat):
    c, a = web
    hesap(a, 'okur', 'OF:oku'); hesap(a, 'ikinci', 'admin'); hesap(a, 'sahip1', 'sahip')
    _hepsi_kurar(c, a, saat, ('okur', 'ikinci', 'sahip1'))
    login(c); kur(c, a, saat)
    html = c.get('/yonetim/kullanicilar').data.decode()
    for ad in ('okur', 'ikinci', 'testadmin'):
        panel_ = satir_paneli(html, ad)
        assert 'data-iki-adim-sifirla><input' in panel_ and 'value="iki_adim_sifirla"' in panel_, ad
        assert 'data-beklenen="%s"' % ad in panel_, ad
    panel_ = satir_paneli(html, 'sahip1')
    assert 'data-iki-adim-sifirla' not in panel_ and "Sahibin 2FA’sını yalnız sahip sıfırlar" in panel_
    assert 'yalnız <b>sahip</b> düzenleyebilir' in panel_


# ================================================================ 3. Yeni kullanıcı sayfası

def test_yeni_kullanici_sayfasi_sade_alanlar_sirali(web):
    c, a = web
    login(c)
    html = c.get('/yonetim/kullanicilar').data.decode()
    assert 'href="/yonetim/kullanicilar/yeni"' in html and '>Yeni kullanıcı</a>' in html
    assert not re.search(r'<form[^>]*data-yeni-form', html)  # liste sayfasında form yok
    html = yeni_sayfa(c)
    form = html.split('data-yeni-form', 1)[1].split('</form>', 1)[0]
    sira = ['name="ad"', 'name="gorunen_ad"', 'name="rol"', 'name="projeler"', 'name="seviye_OF"', 'name="sifre"',
            'name="iki_adim_zorunlu"', '>Kaydet</button>']
    konumlar = [form.index(s) for s in sira]
    assert konumlar == sorted(konumlar), list(zip(sira, konumlar))
    # Rol: Proje kullanıcısı (seçili), Süperadmin (süperadmin için kapalı), Sahip yok
    assert re.search(r'<input type="radio" name="rol" value="admin" checked', form)
    assert re.search(r'<input type="radio" name="rol" value="superadmin" disabled', form)
    assert 'value="sahip"' not in form and 'Süperadmin — firma yöneticisi' in form and 'Proje kullanıcısı' in form
    # Hazır seviyeler (kt hiç görünmez), ayrıntılı yetkiler açılır kutusu
    sec = re.search(r'<select name="seviye_OF"[^>]*>(.*?)</select>', form, re.S).group(1)
    assert [m for m in re.findall(r'<option value="([a-z_]+)"', sec)] == ['goruntuleyici', 'duzenleyici', 'proje_admini', 'ozel']
    assert '>Görüntüleyici</option>' in sec and '>Düzenleyici</option>' in sec and '>Proje admini</option>' in sec and '>Özel</option>' in sec
    assert '<summary>Ayrıntılı yetkiler</summary>' in form and 'name="eylemler_OF" value="kt"' in form
    gorunen = re.sub(r'<[^>]+>', ' ', form)
    assert not re.search(r'\bkt\b', gorunen) and 'Onay / yorum' in gorunen
    for p in ('OF', 'PA'):
        assert 'name="projeler" value="%s"' % p in form
    # Geçici şifre: üretilmiş, okunur alan, Kopyala ve Kendim yazayım
    alan = re.search(r'<input[^>]*name="sifre"[^>]*>', form).group(0)
    sifre = re.search(r'value="([^"]+)"', alan).group(1)
    assert 'type="text"' in alan and 'readonly' in alan and kullanicilar.parola_politikasi('herhangi', sifre) is None
    assert '>Kopyala</button>' in form and 'Kendim yazayım' in form and 'name="sifre_kaynak" value="uretildi"' in form
    assert yeni_sayfa(c).count(sifre) == 0  # her açılışta yeni şifre
    # 2FA kutusu varsayılan işaretli, 2.4.2 alan işareti
    assert '<input type="hidden" name="iki_adim_alan" value="1">' in form
    kutu = re.search(r'<input type="checkbox" name="iki_adim_zorunlu"[^>]*>', form).group(0)
    assert 'checked' in kutu and 'value="1"' in kutu
    assert 'İki adımlı doğrulama zorunlu' in form and 'Google Authenticator' in form


def test_yeni_kullanici_sayfasi_sahipte_sahip_secenegi_proje_kullanicisina_kapali(web):
    c, a = web
    sahip_yap(a); hesap(a, 'lider', 'OF:oku,kt'); kullanicilar.guncelle(a, 'lider', iki_adim_zorunlu=0)
    login(c)
    form = yeni_sayfa(c).split('data-yeni-form', 1)[1].split('</form>', 1)[0]
    assert re.search(r'<input type="radio" name="rol" value="sahip"', form) and not re.search(r'value="superadmin" disabled', form)
    cikis(c); login(c, 'lider')
    assert c.get('/yonetim/kullanicilar/yeni').status_code == 403
    assert c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'kacak')).status_code == 403
    assert kullanicilar.bul(a, 'kacak') is None


@pytest.mark.parametrize('seviye,saklanan,etiket', [
    ('goruntuleyici', 'OF:oku,gorsel', 'Görüntüleyici'),
    ('duzenleyici', 'OF:oku,gorsel,duzenle', 'Düzenleyici'),
    ('proje_admini', 'OF:oku,gorsel,kt,duzenle,sil', 'Proje admini'),
])
def test_hazir_seviye_saklanan_yetki_etiket_dongusu(web, seviye, saklanan, etiket):
    c, a = web
    login(c)
    # Ayrıntılı kutular hazır seviyeyle çelişse de hazır seviye geçerlidir (JS kapalı tarayıcıda da doğru sonuç)
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'kisi', seviye_OF=seviye, eylemler_OF=['sil']))
    assert r.status_code == 302 and r.headers['Location'].endswith('/yonetim/kullanicilar#gecici-sifre'), r.data[:400]
    u = kullanicilar.bul(a, 'kisi')
    assert u['yetki'] == saklanan and yetki.rol_etiketi(yetki.coz(u['yetki'])) == etiket
    assert yetki.proje_seviyesi(yetki.coz(u['yetki'])['projeler']['OF']) == seviye
    html = c.get('/yonetim/kullanicilar').data.decode()
    satir = liste_satiri(html, 'kisi')
    # 2.5.7 (O): Projeler hücresi seviyeye göre gruplu (grup adı + kod çipi)
    assert ('data-rol-etiketi="%s"' % etiket) in satir and ('<span class="yetki-grup-ad">%s</span>' % etiket) in satir
    assert re.search(r'yetki-grup-ad">%s</span><span class="yetki-grup-kodlar"><span class="proje-cip kod-cip"[^>]*><i class="proje-nokta" aria-hidden="true"></i>OF</span>' % etiket, satir)
    sec = re.search(r'<select name="seviye_OF"[^>]*>(.*?)</select>', satir_paneli(html, 'kisi'), re.S).group(1)
    assert re.search(r'<option value="%s" selected>' % seviye, sec)
    assert '<details class="ayrinti-yetki" data-ayrinti open>' not in satir_paneli(html, 'kisi').split('name="seviye_OF"')[1].split('</details>')[0]


def test_ozel_yetki_duzenle_formunda_ozel_ve_ayrinti_acik(web):
    c, a = web
    login(c)
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'ozel.kisi', seviye_OF='ozel', eylemler_OF=['kt']))
    assert r.status_code == 302
    assert kullanicilar.bul(a, 'ozel.kisi')['yetki'] == 'OF:oku,gorsel,kt'
    html = c.get('/yonetim/kullanicilar').data.decode()
    panel_ = satir_paneli(html, 'ozel.kisi')
    proje = panel_.split('data-proje-satiri="OF"', 1)[1].split('</details>', 1)[0]
    assert re.search(r'<option value="ozel" selected>Özel</option>', proje)
    assert '<details class="ayrinti-yetki" data-ayrinti open>' in proje
    assert re.search(r'name="eylemler_OF" value="kt" checked', proje) and not re.search(r'name="eylemler_OF" value="sil" checked', proje)
    satir = liste_satiri(html, 'ozel.kisi')
    # 2.5.7 (O): "Özel:" yalnız formda; listede grup adı "Onay" ve hemen ardından OF kod çipi (proje ile seviye bağı korunur)
    # 2.6.0-S3 (S3-06): Rol sütunu Projeler grubuyla aynı adı yazar ("Onay"; eskiden yalnız Onay olan hesap "Proje admini" görünüyordu)
    assert 'data-rol-etiketi="Onay"' in satir and 'title="OF: Onay"' in satir
    assert re.search(r'yetki-grup-ad">Onay</span><span class="yetki-grup-kodlar"><span class="proje-cip kod-cip"[^>]*><i class="proje-nokta" aria-hidden="true"></i>OF</span>', satir)
    # Bilinmeyen seviye reddedilir
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'kotu', seviye_OF='hepsi'))
    assert r.status_code == 200 and 'Hata:' in r.data.decode() and kullanicilar.bul(a, 'kotu') is None


def test_basari_karti_sifre_bir_kez_ve_cumle(web):
    c, a = web
    login(c)
    html = yeni_sayfa(c)
    sifre = re.search(r'<input[^>]*name="sifre"[^>]*value="([^"]+)"', html) or re.search(r'value="([^"]+)"[^>]*name="sifre"', html)
    sifre = sifre.group(1)
    veri = yeni_form_verisi(c, 'ayse.k', gorunen_ad='Ayşe Kaya', seviye_OF='proje_admini', sifre=sifre)
    assert c.post('/yonetim/kullanicilar/yeni', data=veri).status_code == 302
    u = kullanicilar.bul(a, 'ayse.k')
    assert u['sifre_degistir'] == 1 and u['iki_adim_zorunlu'] == 1 and u['ad'] == 'Ayşe Kaya'
    assert kullanicilar.parola_dogru(a, 'ayse.k', sifre)
    html = c.get('/yonetim/kullanicilar').data.decode()
    kart = html.split('id="gecici-sifre"', 1)[1].split('</section>', 1)[0]
    assert 'data-yeni-hesap' in kart and 'ayse.k' in kart and sifre in kart and 'data-kopyala="%s"' % sifre in kart
    assert 'İlk girişte şifresini değiştirir ve Google Authenticator kurar.' in kart and 'Üretilen geçici şifre' in kart
    again = c.get('/yonetim/kullanicilar').data.decode()
    assert 'id="gecici-sifre"' not in again and sifre not in again
    # Kutu kaldırılırsa cümle Authenticator demez; kendi yazdığı şifre "İlk giriş şifresi" olarak görünür
    veri = yeni_form_verisi(c, 'serbest', sifre='Kendi-Yazdigim-44!', sifre_kaynak='elle')
    veri.pop('iki_adim_zorunlu')
    assert c.post('/yonetim/kullanicilar/yeni', data=veri).status_code == 302
    kart = c.get('/yonetim/kullanicilar').data.decode().split('id="gecici-sifre"', 1)[1].split('</section>', 1)[0]
    assert 'İlk girişte şifresini değiştirir.' in kart and 'Google Authenticator' not in kart and 'İlk giriş şifresi' in kart
    assert kullanicilar.bul(a, 'serbest')['iki_adim_zorunlu'] == 0


def test_yeni_sayfa_hata_degerleri_korur_ve_kurallar_ayni(web):
    c, a = web
    hesap(a, 'var.olan', 'OF:oku')
    login(c)
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'var.olan', gorunen_ad='Başka Kişi', projeler=['OF', 'PA'],
                                                                     seviye_PA='duzenleyici'))
    html = r.data.decode()
    assert r.status_code == 200 and 'Hata: Bu kullanıcı adı zaten var.' in html and 'data-yeni-form' in html
    assert 'value="var.olan"' in html and 'value="Başka Kişi"' in html
    pa = html.split('data-proje-satiri="PA"', 1)[1].split('</details>', 1)[0]
    assert 'name="projeler" value="PA" checked' in pa and '<option value="duzenleyici" selected>' in pa
    # Zayıf / kullanıcı adını içeren şifre reddedilir
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'mehmet', sifre='mehmet12345', sifre_kaynak='elle'))
    assert r.status_code == 200 and 'kullanıcı adını içeremez' in r.data.decode() and kullanicilar.bul(a, 'mehmet') is None
    # Süperadmin süperadmin açamaz (403); proje seçmeden proje kullanıcısı açılamaz
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'yeni.super', rol='superadmin', onay='yeni.super'))
    assert r.status_code == 403 and 'yalnız sahip' in r.data.decode()
    veri = yeni_form_verisi(c, 'projesiz'); veri.pop('projeler')
    r = c.post('/yonetim/kullanicilar/yeni', data=veri)
    assert r.status_code == 200 and 'en az bir' in r.data.decode() and kullanicilar.bul(a, 'projesiz') is None
    # CSRF
    veri = yeni_form_verisi(c, 'csrfsiz'); veri['csrf'] = 'yanlis'
    assert c.post('/yonetim/kullanicilar/yeni', data=veri).status_code in (400, 403)
    assert kullanicilar.bul(a, 'csrfsiz') is None
    # Sahip süperadmin açar: yazılı onay ister
    sahip_yap(a); login(c)
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'yeni.super', rol='superadmin'))
    assert r.status_code == 200 and 'yazılı onay ister' in r.data.decode()
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'yeni.super', rol='superadmin', onay='yeni.super'))
    assert r.status_code == 302 and kullanicilar.bul(a, 'yeni.super')['yetki'] == 'admin'


def test_gecici_parola_uretici_politikaya_uyar():
    for i in range(300):
        p = kullanicilar.gecici_parola_uret()
        assert len(p) >= 14 and kullanicilar.parola_politikasi('ab', p) is None
        assert re.search(r'[a-z]', p) and re.search(r'[A-Z]', p) and re.search(r'[0-9]', p)
        assert not re.search(r'[0O1lI]', p)  # karışan karakter yok


# ================================================================ Liste, Düzenle, İşlemler

def test_liste_sutunlari_ve_2fa_durumlari(web, saat):
    c, a = web
    hesap(a, 'kurmus', 'OF:oku'); hesap(a, 'bekleyen', 'OF:oku,kt'); hesap(a, 'serbest', 'OF:oku,duzenle'); hesap(a, 'pasif', 'OF:oku')
    login(c, 'kurmus'); kur(c, a, saat, 'kurmus'); cikis(c)
    kullanicilar.guncelle(a, 'bekleyen', iki_adim_zorunlu=1); kullanicilar.guncelle(a, 'serbest', iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, 'pasif', aktif=0)
    login(c)
    html = c.get('/yonetim/kullanicilar').data.decode()
    basliklar = re.findall(r'<th[^>]*>([^<]*)</th>', html.split('<thead>', 1)[1].split('</thead>', 1)[0])
    assert [b for b in basliklar if b] == ['Kullanıcı', 'Rol', 'Projeler', '2FA', 'Durum']
    beklenen = {'kurmus': '2FA kurulu', 'bekleyen': 'Henüz kurmadı — ilk girişte kuracak', 'serbest': 'Zorunlu değil'}
    for ad, metin in beklenen.items():
        hucre = re.search(r'<td class="iki-adim-hucre"[^>]*>.*?</td>', liste_satiri(html, ad), re.S).group(0)
        assert metin in hucre, ad
    assert 'Pasif' in liste_satiri(html, 'pasif') and 'Aktif' in liste_satiri(html, 'kurmus')
    assert 'data-rol-etiketi="Süperadmin"' in liste_satiri(html, 'testadmin') and 'Tüm projeler' in liste_satiri(html, 'testadmin')
    # Her satırda tek Düzenle düğmesi; düzenleme paneli varsayılan gizli
    for ad in ('kurmus', 'bekleyen', 'testadmin'):
        assert liste_satiri(html, ad).count('>Düzenle</button>') == 1, ad
        assert re.search(r'<tr id="duzenle-%s" class="duzenle-satiri" hidden>' % re.escape(ad), html), ad
    # Telefon (kart) görünümü kancaları: her hücrenin etiketi
    satir = liste_satiri(html, 'bekleyen')
    for etiket in ('Kullanıcı', 'Rol', 'Projeler', '2FA', 'Durum'):
        assert 'data-etiket="%s"' % etiket in satir, etiket
    css = STIL.read_text(encoding='utf-8')
    assert '.kullanici-listesi .tablo td[data-etiket]::before' in css and '.kullanici-listesi .tablo thead { display: none; }' in css


def test_duzenle_paneli_her_rol_icin(web):
    c, a = web
    hesap(a, 'okur', 'OF:oku'); hesap(a, 'ikinci', 'admin'); hesap(a, 'sahip1', 'sahip')
    for ad in ('okur', 'ikinci', 'sahip1', 'testadmin'):
        kullanicilar.guncelle(a, ad, iki_adim_zorunlu=0)
    login(c)  # süperadmin
    html = c.get('/yonetim/kullanicilar').data.decode()
    p = satir_paneli(html, 'okur')
    assert 'data-kullanici-form' in p and 'data-eski-rol="admin"' in p and 'data-eski-rol-adi="Görüntüleyici"' in p
    assert 'name="expected_version"' in p and 'name="onay"' in p and 'data-onay-alani' in p
    assert 'value="sahip"' not in p and '>Sahip yap</button>' not in p
    islemler = p.split('data-islemler', 1)[1]
    for metin in ('>Kaydet ve göster</button>', 'data-sifre-belirle', '>Pasife al</button>', 'name="islem" value="iki_adim_zorunlu"'):  # 2.6.0 (R): Şifre belirle
        assert metin in islemler, metin
    assert 'Bu hesapta iki adımlı doğrulama kurulu değil' in islemler  # kurulu değilken sıfırlama düğmesi yok
    # kendi satırı: düzenleme formu yok (süperadmini yalnız sahip düzenler), pasife alma yok; 2FA zorunluluğu var
    p = satir_paneli(html, 'testadmin')
    assert 'data-kullanici-form' not in p and '>Pasife al</button>' not in p and 'value="iki_adim_zorunlu"' in p
    assert 'data-kendi-sifre' in p and 'href="/sifre"' in p and 'data-sifre-belirle' not in p  # 2.6.0 (R): kendi şifresi Şifre sayfasından
    for ad in ('ikinci', 'sahip1'):
        p = satir_paneli(html, ad)
        assert 'data-kullanici-form' not in p and 'yalnız <b>sahip</b> düzenleyebilir' in p and '>Kaydet ve göster</button>' not in p, ad
    cikis(c)
    login(c, 'sahip1')
    html = c.get('/yonetim/kullanicilar').data.decode()
    p = satir_paneli(html, 'ikinci')
    assert 'data-kullanici-form' in p and 'data-eski-rol="superadmin"' in p and re.search(r'name="rol" value="superadmin" checked', p)
    assert '>Sahip yap</button>' in p and 'value="yetki"' in p and '>Pasife al</button>' in p
    p = satir_paneli(html, 'okur')
    assert re.search(r'name="rol" value="sahip"', p) and '>Sahip yap</button>' in p
    p = satir_paneli(html, 'sahip1')  # kendisi
    assert '>Sahip yap</button>' not in p and '>Pasife al</button>' not in p and 'data-kullanici-form' in p
    # 2.6.0 (R): sahibin kendi satırında "Şifre belirle" yok (2.5.7'de oturumu düşürüyordu); Şifre sayfası bağlantısı var.
    assert 'data-sifre-belirle' not in p and 'data-kendi-sifre' in p and 'href="/sifre"' in p
    assert 'data-sifre-belirle' in satir_paneli(html, 'ikinci') and '>Kaydet ve göster</button>' in satir_paneli(html, 'okur')


def test_islemler_pasif_aktif_sahip_yap_onayli(web):
    c, a = web
    hesap(a, 'okur', 'OF:oku'); hesap(a, 'ikinci', 'admin')
    sahip_yap(a); login(c)
    v = kullanicilar.bul(a, 'okur')['hesap_surumu']
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'pasif', 'ad': 'okur', 'expected_version': v})
    assert r.status_code == 302 and kullanicilar.bul(a, 'okur')['aktif'] == 0
    html = c.get('/yonetim/kullanicilar').data.decode()
    assert '>Aktifleştir</button>' in satir_paneli(html, 'okur')
    v = kullanicilar.bul(a, 'ikinci')['hesap_surumu']
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'pasif', 'ad': 'ikinci', 'expected_version': v})
    assert r.status_code == 200 and 'yazılı onay ister' in r.data.decode() and kullanicilar.bul(a, 'ikinci')['aktif'] == 1
    p = satir_paneli(html, 'ikinci')
    pasif = p.split('value="pasif"', 1)[1].split('</form>', 1)[0]
    assert 'name="onay"' in pasif and 'data-beklenen="ikinci"' in pasif
    sahipyap = p.split('value="yetki"', 1)[1].split('</form>', 1)[0]
    assert 'name="rol" value="sahip"' in sahipyap and 'data-beklenen="ikinci"' in sahipyap
    v = kullanicilar.bul(a, 'ikinci')['hesap_surumu']
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'yetki', 'ad': 'ikinci', 'rol': 'sahip', 'expected_version': v, 'onay': 'ikinci'})
    assert r.status_code == 302 and kullanicilar.bul(a, 'ikinci')['yetki'] == 'sahip'


def test_duzenle_hazir_seviye_ile_kaydet_ve_hata_satiri_acik(web):
    c, a = web
    hesap(a, 'okur', 'OF:oku')
    login(c)
    v = kullanicilar.bul(a, 'okur')['hesap_surumu']
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'guncelle', 'ad': 'okur', 'expected_version': v, 'rol': 'admin',
                                              'projeler': ['OF', 'PA'], 'seviye_OF': 'proje_admini', 'seviye_PA': 'duzenleyici', 'aktif': '1'})
    assert r.status_code == 302 and kullanicilar.bul(a, 'okur')['yetki'] == 'OF:oku,gorsel,kt,duzenle,sil;PA:oku,gorsel,duzenle'
    # Eski sürümle kaydetme reddedilir ve ilgili satır açık gelir (yeniden açmak gerekmez)
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'guncelle', 'ad': 'okur', 'expected_version': v, 'rol': 'admin',
                                              'projeler': ['OF'], 'seviye_OF': 'goruntuleyici', 'aktif': '1'})
    html = r.data.decode()
    assert 'başka bir admin' in html and re.search(r'<tr id="duzenle-okur" class="duzenle-satiri">', html)


def test_metinlerde_jargon_yok_ve_baslik(web):
    c, a = web
    hesap(a, 'okur', 'OF:oku,kt')
    login(c)
    html = c.get('/yonetim/kullanicilar').data.decode()
    govde = html.split('<main', 1)[1] if '<main' in html else html
    gorunen = re.sub(r'<script.*?</script>', ' ', govde, flags=re.S)
    gorunen = re.sub(r'<[^>]+>', ' ', gorunen)
    assert not re.search(r'\bkt\b', gorunen)
    assert '<h1>Kullanıcılar</h1>' in html


# ================================================================ Tarayıcı (Node + Playwright yoksa atlanır)

TARAYICI_BETIK = Path(__file__).with_name('kullanicilar_tarayici.js')


def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_yeni_kullanici_ve_2fa_sifirlama(web, saat, tmp_path):
    import threading
    from waitress.server import create_server
    from app import panel
    c, a = web
    # Süperadmin 2FA'yı kurmuş olsun ki zorunluluk onu kurulum sayfasına kilitlemesin; okur'un 2FA'sı kurulu (sıfırlanacak)
    hesap(a, 'okur', 'OF:oku')
    login(c, 'okur'); kur(c, a, saat, 'okur'); cikis(c)
    for ad in ('testadmin', 'okur'):
        kullanicilar.guncelle(a, ad, iki_adim_zorunlu=0)
    # Liste kartın altında bir ekrandan uzun olsun: #gecici-sifre atlaması kartı gerçekten en üste kaydırır (üst çubuk denetimi).
    for i in range(14):
        hesap(a, 'ekip%02d' % i, 'OF:oku')
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p251-I'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
    u = kullanicilar.bul(a, 'yeni.admin1366')
    assert u is not None and u['yetki'] == 'OF:oku,gorsel,kt,duzenle,sil' and u['iki_adim_zorunlu'] == 1
    assert not kullanicilar.bul(a, 'okur')['iki_adim_acik']
    assert satirlar(a, "SELECT kullanici FROM denetim WHERE islem='2fa_sifirla' AND hedef_id='okur'")[0]['kullanici'] == 'testadmin'


# ================================================================ Gözden geçirme düzeltmeleri (2.5.1-I)

KOK = Path(__file__).resolve().parents[1]


def _medya_blogu(css, baslik):
    """'@media (max-width: 700px) {' gibi bir bloğun içeriği (iç içe süslü parantez sayılarak)."""
    parcalar = []
    for m in re.finditer(re.escape(baslik), css):
        i = m.end(); derinlik = 1
        while derinlik and i < len(css):
            derinlik += {'{': 1, '}': -1}.get(css[i], 0); i += 1
        parcalar.append(css[m.end():i - 1])
    return '\n'.join(parcalar)


def test_basari_karti_yapiskan_ust_cubugun_altinda_kalmaz(web):
    """Kaydet → /yonetim/kullanicilar#gecici-sifre: kartın başlığı ve "Şifreyi kopyala" yapışkan üst çubuğun (60/56 px)
    altında kalmamalı. .po-durumlar ile aynı kural: scroll-margin-top 76 px, telefonda 72 px; odak kaydırmadan verilir."""
    c, a = web
    login(c)
    r = c.post('/yonetim/kullanicilar/yeni', data=yeni_form_verisi(c, 'kart.kisi'))
    assert r.status_code == 302 and r.headers['Location'].endswith('/yonetim/kullanicilar#gecici-sifre')
    html = c.get('/yonetim/kullanicilar').data.decode()
    assert 'id="gecici-sifre" data-yeni-hesap' in html
    assert 'kart.focus({preventScroll:true})' in html and "kart.scrollIntoView({block:'start'})" in html
    css = STIL.read_text(encoding='utf-8')
    assert re.search(r'#gecici-sifre\s*\{[^}]*scroll-margin-top:\s*76px', css)
    assert re.search(r'#gecici-sifre\s*\{[^}]*scroll-margin-top:\s*72px', _medya_blogu(css, '@media (max-width: 700px) {'))


def test_kilavuzlar_superadmin_2fa_sifirlama_kuralini_soyler():
    firma = (KOK / 'FIRMA_KILAVUZU.md').read_text(encoding='utf-8')
    sahip = (KOK / 'SAHIP_KILAVUZU.md').read_text(encoding='utf-8')
    assert '2FA sıfırlama yalnız sahipte' not in firma
    assert "sahibin 2FA'sını yalnız\n  sahip sıfırlar" in firma or "sahibin 2FA'sını yalnız sahip sıfırlar" in firma
    for metin in ('Yeni kullanıcı', 'Görüntüleyici', 'Düzenleyici', 'Proje admini', 'bir kez', '2.5.1 güncellemesinden sonra'):
        assert metin in firma, metin
    assert 'haklarını (Onay / Düzenleme / Silme)' not in firma
    assert 'yeni süperadmin, 2FA sıfırlama.' not in sahip
    assert '2FA sıfırlamayı 2.5.1' in sahip and '2.5.1 güncellemesinden sonra' in sahip


def test_kurulum_kilidi_ve_kod_sayfasi_sahibe_dogru_yolu_soyler(web, saat):
    """Süperadmin sahibin 2FA'sını sıfırlayamaz (403); kilitli sahibe "firma yöneticinize başvurun" denmemeli."""
    c, a = web
    hesap(a, 'patron', 'sahip'); hesap(a, 'calisan', 'OF:oku')
    for ad in ('patron', 'calisan'):
        kullanicilar.guncelle(a, ad, iki_adim_zorunlu=1)
    login(c, 'patron')
    html = c.get('/profil/iki-adim').data.decode()
    kilit = html.split('id="iki-adim-zorunlu"')[1].split('</div>')[0]
    assert 'başka bir sahibe' in kilit and '2fa-sifirla' in kilit and 'firma yöneticinize' not in kilit
    kur(c, a, saat, 'patron'); cikis(c)
    login(c, 'calisan')
    kilit = c.get('/profil/iki-adim').data.decode().split('id="iki-adim-zorunlu"')[1].split('</div>')[0]
    assert 'firma yöneticinize (süperadmin) başvurun' in kilit and 'başka bir sahibe' not in kilit
    kur(c, a, saat, 'calisan'); cikis(c)
    # Giriş kodu sayfası (telefon kaybı metni)
    r = login(c, 'patron')
    assert r.headers['Location'].endswith('/giris/dogrulama')
    alt = c.get('/giris/dogrulama').data.decode().split('class="giris-alt"')[1].split('</p>')[0]
    assert 'başka bir sahibe' in alt and 'firma yöneticinize' not in alt
    c2 = c.application.test_client()
    assert login(c2, 'calisan').headers['Location'].endswith('/giris/dogrulama')
    alt = c2.get('/giris/dogrulama').data.decode().split('class="giris-alt"')[1].split('</p>')[0]
    assert 'firma yöneticinize (süperadmin) ya da sahibe' in alt and 'başka bir sahibe' not in alt
    # Kural aynı: süperadmin sahibin 2FA'sını sıfırlayamaz
    c3 = c.application.test_client()
    login(c3); kur(c3, a, saat, 'testadmin')
    assert sifirla(c3, 'patron').status_code == 403


def test_hesap_ayari_notu_yalniz_istisnada_ve_bekleyen_sayisi(web):
    """Geçişten sonra herkes "zorunlu": her satırda "hesap ayarı: zorunlu" tekrar edilmez; başlıkta ad listesi yerine sayı,
    adlar açılır listede."""
    c, a = web
    adlar = ['kisi%02d' % i for i in range(12)]
    for ad in adlar:
        hesap(a, ad, 'OF:oku')
    hesap(a, 'serbest', 'OF:oku')
    gecisi_yeniden_ac(a)
    kullanicilar.guncelle(a, 'serbest', iki_adim_zorunlu=0); kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    login(c)
    html = c.get('/yonetim/kullanicilar').data.decode()
    for ad in adlar:
        hucre = re.search(r'<td class="iki-adim-hucre".*?</td>', liste_satiri(html, ad), re.S).group(0)
        assert 'Henüz kurmadı — ilk girişte kuracak' in hucre and 'hesap ayarı' not in hucre and 'data-iki-adim-hesap="zorunlu"' in hucre, ad
    hucre = re.search(r'<td class="iki-adim-hucre".*?</td>', liste_satiri(html, 'serbest'), re.S).group(0)
    # 2.6.0-S3 (S3-06): "Zorunlu değil" + "hesap ayarı: zorunlu değil" tekrarı yerine tek etiket
    assert 'Zorunlu değil · hesap ayarı' in hucre and 'hesap ayarı: zorunlu değil' not in hucre and 'data-iki-adim-hesap="degil"' in hucre
    ozet = html.split('class="kucukyazi liste-ozeti"')[1].split('</p>')[0]
    assert 'Henüz kurmayan: 12 kişi' in ozet and 'kisi00' not in ozet
    liste = html.split('data-bekleyen-listesi')[1].split('</details>')[0]
    assert re.findall(r'data-bekleyen-ad="([^"]+)"', liste) == adlar
    assert 'href="#kullanici-kisi00"' in liste


def test_pasif_satirda_duzenle_dugmesi_soluk_degil():
    css = STIL.read_text(encoding='utf-8')
    assert re.search(r'\.kullanici-satiri\.soluk\s*\{\s*opacity:\s*1;', css)
    assert re.search(r'\.kullanici-satiri\.soluk > td:not\(\.islem-hucre\)\s*\{\s*opacity:\s*\.6;', css)


def test_yeni_hesap_onay_metni_hesap_acma_der(web):
    """Yeni kullanıcı sayfasında süperadmin/sahip seçilince gerekçe "Rol değişikliği: Proje kullanıcısı → …" değil
    "… hesabı açma" olmalı; Düzenle formlarında rol değişikliği metni aynen kalır."""
    c, a = web
    sahip_yap(a)
    login(c)
    html = yeni_sayfa(c)
    betik = html.split('<script nonce=')[-1]
    assert "if(f.hasAttribute('data-yeni-form'))return yeni==='admin'?'':(adlar[yeni]+' hesabı açma');" in betik
    assert betik.index("hesabı açma") < betik.index("'Rol değişikliği: '")


def test_cli_admin_ekle_varsayilani_zorunlu(tmp_path):
    """2.5.1: sunucudan açılan hesap da varsayılan olarak 2FA zorunlu; --iki-adim hayir / politika ile istisna."""
    from tests.test_genel_v22 import _cli
    from app import kullanicilar
    config = {'DB': str(tmp_path / 'veri' / 'panel.db')}
    r = _cli(tmp_path, 'admin-ekle', 'cli.zorunlu', '--password-env', 'KANIT_PW', env={'KANIT_PW': 'Guclu-Parola-77'})
    assert r.returncode == 0, r.stderr
    assert kullanicilar.bul(config, 'cli.zorunlu')['iki_adim_zorunlu'] == 1
    r = _cli(tmp_path, 'admin-ekle', 'cli.politika', '--iki-adim', 'politika', '--password-env', 'KANIT_PW', env={'KANIT_PW': 'Guclu-Parola-77'})
    assert r.returncode == 0, r.stderr
    assert kullanicilar.bul(config, 'cli.politika')['iki_adim_zorunlu'] is None
    r = _cli(tmp_path, 'admin-ekle', 'cli.hayir', '--iki-adim', 'hayir', '--yetki', 'OF:oku,kt', '--password-env', 'KANIT_PW', env={'KANIT_PW': 'Guclu-Parola-77'})
    assert r.returncode == 0, r.stderr
    assert kullanicilar.bul(config, 'cli.hayir')['iki_adim_zorunlu'] == 0
    yardim = _cli(tmp_path, 'admin-ekle', '--help')
    duz = ' '.join(yardim.stdout.split())  # argparse yardım metnini satırlara böler
    assert '--iki-adim' in duz and 'varsayılanı evet' in duz

