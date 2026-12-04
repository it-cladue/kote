"""2.5.7 (Takım O): Kullanıcılar listesinde her hesabın satırı aynı yükseklikte.

Operatörün şikâyeti (2.5.6 sonrası): "düzelmemiş, hâlâ bozuk; biri büyük kutucuk diğeri küçük". 7 projeli hesap her projeyi
tam seviye metniyle ayrı çipte gösterdiği için 5 satır boyundaydı, 2 projeli hesap tek satırdı. Bu dosya:
  * tohum_v257(a): tests/test_v256_gorunum.tohum() verisine ek olarak proje yetkisi olmayan bir hesap ve kategori kapsamlı
    bir hesap ekler (0, 1, 2, 3, 7 projeli hesaplar, sahip, süperadmin ve kapsamlı hesap aynı listede);
  * şablon denetimleri (tarayıcısız): Projeler hücresi seviyeye göre gruplu, çipte yalnız proje kodu, "+N proje" düğmesi;
  * tests/v257_esit_satirlar_tarayici.js: 1366 ve 1920 px'te satır yükseklikleri ±6 px içinde eşit, "+N proje" aç/kapa,
    çipte seviye metni tekrarı yok, kapsamlı çipte sayı ve data-kategori-kapsami, notlar tek satır, 390 px'te yatay
    taşma yok (Node + Playwright yoksa atlanır).
"""
import os
import re
import subprocess
import threading
from pathlib import Path

import pytest

from app import db, kullanicilar
from tests.test_web import web, login  # noqa: F401
from tests.test_v256_gorunum import tohum, _playwright_var, SIFRE

TARAYICI_BETIK = Path(__file__).with_name('v257_esit_satirlar_tarayici.js')


def tohum_v257(a):
    """tohum() + 'kapsamli' (OF'de yalnız 3 kategori, GA görüntüleyici) + 'tekseviye' (7 proje, hepsi "Onay + Düzenleme") +
    'yetkisiz' (proje yetkisi kalmamış, 2FA zorunlu ama kurmamış hesap: en uzun 2FA etiketi ve "İlk girişte şifre" notu) +
    'karma' (operatörün "Barlas H" deseni; şifre değiştirecek ve son girişi var) + 'kilitli' (kilitli, uzun adlı, üç seviye)."""
    ids = tohum(a)
    if not kullanicilar.bul(a, 'kapsamli'):
        kullanicilar.ekle(a, 'kapsamli', 'OF:oku,gorsel,kt,duzenle,sil;GA:oku,gorsel', SIFRE, gorunen_ad='Kapsamlı Can', iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, 'kapsamli', sifre_degistir=0)
    if not kullanicilar.bul(a, 'tekseviye'):  # yedi projenin hepsi aynı seviyede: tek grup, iki satıra sığar
        kullanicilar.ekle(a, 'tekseviye', ';'.join(p + ':oku,gorsel,kt,duzenle' for p in ('BETA', 'GA', 'HI', 'OF', 'PA', 'PP', 'VI')), SIFRE,
                          gorunen_ad='Tek Seviyeli Ceylin', iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, 'tekseviye', sifre_degistir=0)
    if not kullanicilar.bul(a, 'yetkisiz'):
        kullanicilar.ekle(a, 'yetkisiz', 'OF:oku', SIFRE, gorunen_ad='Yetkisiz Deniz', iki_adim_zorunlu=1)
    # 2.5.7 (O) düzeltme: operatörün ekranındaki "Barlas H" deseni (5 proje "Onay + Düzenleme", GA Düzenleyici, HI Proje
    # admini); yönetici şifresini sıfırladığı için ilk girişte şifre değiştirecek ama daha önce giriş yapmış.
    if not kullanicilar.bul(a, 'karma'):
        kullanicilar.ekle(a, 'karma', 'BETA:oku,gorsel,kt,duzenle;GA:oku,gorsel,duzenle;HI:oku,gorsel,kt,duzenle,sil;OF:oku,gorsel,kt,duzenle;'
                          'PA:oku,gorsel,kt,duzenle;PP:oku,gorsel,kt,duzenle;VI:oku,gorsel,kt,duzenle', SIFRE, gorunen_ad='Karma Seviyeli Barış', iki_adim_zorunlu=0)
    # Kilitli hesap (üç tek projeli grup: Görüntüleyici, Düzenleyici, Proje admini), şifre değiştirecek, daha önce giriş yapmış
    if not kullanicilar.bul(a, 'kilitli'):
        kullanicilar.ekle(a, 'kilitli', 'OF:oku,gorsel;GA:oku,gorsel,duzenle;PA:oku,gorsel,kt,duzenle,sil', SIFRE,
                          gorunen_ad='Kilitli Abdurrahman Karaosmanoğlu Büyükçekmeceli', iki_adim_zorunlu=0)
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            kullanicilar.kategori_kapsami_yaz(c, 'kapsamli', {'OF': {'dds', 'cvpsz', '__manuel__'}}, 'test')
            # Proje yetkisi kalmamış (eski/bozuk) hesap: listede "Proje yetkisi yok" kutucuğu
            c.execute("UPDATE panel_kullanicilari SET yetki='' WHERE kullanici_adi='yetkisiz'")
            c.execute("UPDATE panel_kullanicilari SET sifre_degistir=1,son_giris='2026-12-03 11:36:08' WHERE kullanici_adi='karma'")
            c.execute("UPDATE panel_kullanicilari SET sifre_degistir=1,son_giris='2026-12-02 08:15:44',kilit_bitis='2099-01-01 12:00:00' "
                      "WHERE kullanici_adi='kilitli'")
    finally:
        c.close()
    return ids


def _satir(html, ad):
    return html.split('id="kullanici-%s"' % ad, 1)[1].split('</tr>', 1)[0]


def _duz(metin):
    return re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', metin)).strip()


def test_projeler_hucresi_seviyeye_gore_gruplu(web):
    c, a = web
    tohum_v257(a)
    login(c)
    html = c.get('/yonetim/kullanicilar').data.decode()
    # 7 projeli hesap: her seviye bir satır (grup), proje kodları kısa çiplerde; seviye metni çipte tekrarlanmaz
    cok = _satir(html, 'cok')
    gruplar = re.findall(r'<span class="yetki-grup-ad"[^>]*>([^<]*)</span>', cok)
    assert len(gruplar) == len(set(gruplar)) >= 3, gruplar
    cipler = re.findall(r'<span class="proje-cip kod-cip[^"]*"[^>]*>(.*?)</span>', cok, re.S)
    assert len(cipler) == 7, cipler
    for metin in cipler:
        assert re.fullmatch(r'[A-Z0-9]+( ·\d+)?', _duz(metin)), metin
    assert 'Özel:' not in cok
    assert re.search(r'data-proje-ac[^>]*>\+\d+ proje<', cok), 'yedi projeli satırda "+N proje" düğmesi yok'
    # Özel seviyenin kısa adı "Onay + Düzenleme"; tam metin başlıkta (title) kalır
    assert 'Onay + Düzenleme' in cok and 'title="BETA: Onay, Düzenleme"' in cok
    # Tek / iki seviye grubu olan hesapta düğme sunucudan gizli gelir (panel.js gerçek genişliğe göre gerekirse gösterir)
    for ad in ('okur', 'onayci', 'ozel', 'kapsamli'):
        assert re.search(r'<button[^>]*data-proje-ac[^>]*\bhidden>', _satir(html, ad)), ad
    assert 'data-proje-ac' not in _satir(html, 'yonetici') and 'data-proje-ac' not in _satir(html, 'yetkisiz')
    # Sahip / süperadmin "Tüm projeler", proje yetkisi olmayan "Proje yetkisi yok"
    assert 'Tüm projeler' in _satir(html, 'yonetici') and 'Tüm projeler' in _satir(html, 'sahip1')
    assert 'Proje yetkisi yok' in _satir(html, 'yetkisiz')


def test_kapsamli_cip_sayi_ve_isaret(web):
    c, a = web
    tohum_v257(a)
    login(c)
    satir = _satir(c.get('/yonetim/kullanicilar').data.decode(), 'kapsamli')
    m = re.search(r'<span class="proje-cip kod-cip[^"]*"[^>]*data-kategori-kapsami="3"[^>]*>(.*?)</span>', satir, re.S)
    assert m, satir
    assert _duz(m.group(1)) == 'OF ·3'
    assert re.search(r'title="OF: Onay, Düzenleme, Silme · yalnız 3 kategori: [^"]*CVPS', satir), satir


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_satirlar_esit(web, tmp_path):
    from waitress.server import create_server
    from app import panel
    c, a = web
    tohum_v257(a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or str(tmp_path)
    os.makedirs(klasor, exist_ok=True)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-4000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-5000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
