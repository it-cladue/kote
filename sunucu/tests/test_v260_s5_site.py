# -*- coding: utf-8 -*-
"""2.6.0 (Takım S5) — site geneli: koyu tema kontrastı, 1280 px menü, ilk giriş şifre ekranı, şifre/parola terimi, 403 metni
ve tanımsız proje, "İçeriğe atla", menü etkin öğe.

  S5-01  koyu temada beyaz yazı + açık yeşil/turuncu/kırmızı zemin (yeşil düğme, tost, Onaylar ve zil sayacı) 4,5:1'in altında;
         bekleyen.css'teki sayfaya özel yama kaldırılır, kural stil.css'te herkese uygulanır (tarayıcı ölçümü).
  S5-02  süperadmin/sahip menüsü 1280 px'te iki satıra düşüyordu: "Liste karşılaştırma" ve "İşlem Geçmişi" de kısa etiket alır.
  S5-03  geçici şifreli hesap /sifre'de tam menü ve zil görüyordu (her bağlantı /sifre'ye dönüyordu), "Vazgeç" işe yaramıyordu.
  S5-04  giriş ve şifre değiştirme iletilerinde "parola" yerine "şifre".
  S5-05  403 metni yönetim sayfalarında ve süperadminde "süperadminden proje yetkisi isteyin" diyordu; tanımsız ?proje=ZZZ
         Kayıtlar ve Rapor'da 403 veriyordu (Bekleyen ve Çıktı'da yok sayılıyordu).
  S5-06  "İçeriğe atla" bağlantısı.
  S5-07  Yeni kullanıcı, Kanıt ekle ve Telegram kişi kanıtları sayfalarında menüde etkin öğe.
Tarayıcı senaryosu: tests/v260_s5_tarayici.js (Node + Playwright yoksa atlanır)."""
import os
import re
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from app import kullanicilar
from tests.test_web import web, login, csrf, seed  # noqa: F401

KOK = Path(__file__).resolve().parents[1]
SIFRE = 'Test-Password-123!'


def _sablon(ad):
    return (KOK / 'app' / 'templates' / ad).read_text(encoding='utf-8')


def _cikis(c):
    c.post('/cikis', data={'csrf': csrf(c)})


def _hesap(a, ad, rol, gecici=False):
    kullanicilar.ekle(a, ad, rol, SIFRE, iki_adim_zorunlu=0)
    if not gecici:
        kullanicilar.guncelle(a, ad, sifre_degistir=0)


def _menu(html):
    m = re.search(r'<nav class="menu" id="ana-menu".*?</nav>', html, re.S)
    return m.group(0) if m else ''


# ---------------------------------------------------------------- S5-01 (CSS kaynağı; ölçüm tarayıcıda)
def test_s501_bekleyen_sayfasina_ozel_yama_kalkti_kural_stilde():
    bek = (KOK / 'app' / 'static' / 'bekleyen.css').read_text(encoding='utf-8')
    assert '.bekleyen-sayfa .btn.basari' not in bek
    css = (KOK / 'app' / 'static' / 'stil.css').read_text(encoding='utf-8')
    blok = css[css.index('2.6.0 (S5)'):]
    assert '[data-theme="dark"] .btn.basari' in blok and '[data-theme="dark"] .menu-sayi' in blok


# ---------------------------------------------------------------- S5-02
def test_s502_uzun_menu_ogelerinin_kisa_etiketi_var(web):
    c, a = web
    login(c)
    menu = _menu(c.get('/kayitlar').data.decode())
    assert '<span class="menu-genis">Liste karşılaştırma</span><span class="menu-dar">Karşılaştırma</span>' in menu
    assert '<span class="menu-genis">İşlem Geçmişi</span><span class="menu-dar">Geçmiş</span>' in menu
    # Başlık (title) tam adı söyler; ekran okuyucu ve fare ipucu kısaltmadan etkilenmez.
    assert 'title="Liste karşılaştırma"' in menu and 'title="İşlem Geçmişi"' in menu


# ---------------------------------------------------------------- S5-03
def test_s503_gecici_sifreli_hesapta_menu_zil_ve_vazgec_yok(web):
    c, a = web
    _hesap(a, 'gecici', 'OF:oku', gecici=True)
    login(c, 'gecici')
    r = c.get('/')
    assert r.status_code == 302 and r.headers['Location'].endswith('/sifre')
    html = c.get('/sifre').data.decode()
    assert 'id="ana-menu"' not in html and 'id="zil"' not in html and 'id="bildirim-kutu"' not in html
    assert '>Vazgeç<' not in html
    assert 'Geçici şifre ile girdiniz' in html and 'name="yeni"' in html and "action=\"/cikis\"" in html
    # /sifre'ye dönen kartlar (iki adım, bekleyen hatırlatması) ilk girişte gösterilmez; bildirim sorgusu da başlatılmaz.
    assert 'id="sifre-iki-adim"' not in html and 'Panel.bildirimler()' not in html
    # Şifre değişince normal görünüm geri gelir.
    r = c.post('/sifre', data={'csrf': csrf(c), 'eski': SIFRE, 'yeni': 'Yepyeni-Sifre-77!', 'yeni2': 'Yepyeni-Sifre-77!'})
    assert r.status_code == 302
    html = c.get('/sifre').data.decode()
    assert 'id="ana-menu"' in html and 'id="zil"' in html and '>Vazgeç<' in html and 'id="sifre-iki-adim"' in html


# ---------------------------------------------------------------- S5-04
def test_s504_iletilerde_sifre_terimi(web):
    c, a = web
    r = c.post('/giris', data={'csrf': _token(c), 'kullanici': 'testadmin', 'sifre': 'yanlis-sifre-1'})
    metin = r.data.decode()
    assert 'Kullanıcı adı veya şifre hatalı.' in metin and 'parola' not in metin.lower()
    login(c)
    r = c.post('/sifre', data={'csrf': csrf(c), 'eski': 'yanlis', 'yeni': 'Yepyeni-Sifre-77!', 'yeni2': 'Yepyeni-Sifre-77!'})
    assert 'Mevcut şifreniz yanlış.' in r.data.decode()
    r = c.post('/sifre', data={'csrf': csrf(c), 'eski': SIFRE, 'yeni': 'Yepyeni-Sifre-77!', 'yeni2': 'Baska-Sifre-77!'})
    assert 'Yeni şifreler aynı değil.' in r.data.decode()
    r = c.post('/sifre', data={'csrf': csrf(c), 'eski': SIFRE, 'yeni': SIFRE, 'yeni2': SIFRE})
    assert 'Yeni şifre eskisiyle aynı olamaz.' in r.data.decode()
    r = c.post('/sifre', data={'csrf': csrf(c), 'eski': SIFRE, 'yeni': 'Yepyeni-Sifre-77!', 'yeni2': 'Yepyeni-Sifre-77!'}, follow_redirects=True)
    assert 'Şifre değiştirildi.' in r.data.decode()
    sayfa = c.get('/sifre').data.decode()
    assert 'parola' not in sayfa.lower()
    # Şifre kuralı iletileri (panelde kullanıcı formu ve /sifre aynı kaynağı kullanır)
    for yeni in ('kisa', 'password', 'testadmin-uzun-1'):
        hata = kullanicilar.parola_politikasi('testadmin', yeni)
        assert hata and 'parola' not in hata.lower() and 'şifre' in hata.lower(), hata
    assert 'parola' not in kullanicilar.GENEL_HATA.lower()


def test_s504_iki_adim_siniri_ve_islem_gecmisi_etiketlerinde_sifre(web):
    """İnceleme: iki adım kapatma/yeniden kurma akışındaki sınır iletisi ve İşlem Geçmişi etiketleri 'parola' diyordu.
    Telegram bot parolası ayrı kavramdır (telegram_admin_giris_hata etiketleri değişmez)."""
    c, a = web
    from app import panel, ayarlar
    with panel.app.test_request_context('/iki-adim'):
        for _ in range(panel.SIFRE_HATA_SINIRI):
            panel.db.denetim_yaz(panel.baglanti(), 'testadmin', 'sifre_hata', ip='127.0.0.1', hedef_turu='hesap', hedef_id='testadmin')
        with pytest.raises(ValueError) as hata:
            panel._iki_adim_parola('testadmin', 'yanlis')
    assert 'şifre' in str(hata.value) and 'parola' not in str(hata.value).lower(), hata.value
    for sozluk, kod in ((panel.ISLEM_ADLARI, 'sifre_degisti'), (panel.ISLEM_ADLARI, 'sifre_hata'), (panel.DENETIM_ADLARI, 'sifre_hata'),
                        (panel.DENETIM_ALAN_ADLARI, 'parola_degisti')):
        assert 'parola' not in sozluk[kod].lower() and 'şifre' in sozluk[kod].lower(), (kod, sozluk[kod])
    assert 'parola' in panel.ISLEM_ADLARI['telegram_admin_giris_hata']  # bot parolası ayrı kavram
    guven = next(x for x in ayarlar.KAYIT if x.ad == 'IKI_ADIM_GUVEN_GUN')
    assert 'parola' not in guven.yardim.lower(), guven.yardim


def _token(c):
    c.get('/giris')
    with c.session_transaction() as s:
        return s['csrf']


# ---------------------------------------------------------------- S5-05
def test_s505_403_metni_role_gore(web):
    c, a = web
    _hesap(a, 'okur', 'OF:oku')
    login(c, 'okur')
    r = c.get('/yonetim/kullanicilar')
    metin = r.data.decode()
    assert r.status_code == 403 and 'yalnız süperadmin ve sistem sahibine açıktır' in metin and 'proje yetkisi isteyin' not in metin
    r = c.get('/yonetim/kullanicilar', headers={'Accept': 'application/json'})
    assert r.status_code == 403 and 'yalnız süperadmin ve sistem sahibine açıktır' in r.json['hata']
    # Proje yetkisi olmayan projede eski öneri (süperadminden yetki iste) proje kullanıcısında kalır.
    r = c.get('/kayitlar?proje=GA')
    assert r.status_code == 403 and 'süperadminden proje yetkisi isteyin' in r.data.decode()
    _cikis(c)
    login(c)  # süperadmin
    # Süperadmin/sahip (yetkinin kaynağı kendisi) 403 alırsa "süperadminden yetki isteyin" görmez.
    from flask import g
    from werkzeug.exceptions import Forbidden
    from app import panel
    for yk in ({'admin': True, 'sahip': False}, {'admin': True, 'sahip': True}):
        with panel.app.test_request_context('/kayitlar', headers={'Accept': 'application/json'}):
            g.k = {'kullanici_adi': 'testadmin'}
            g.yk = yk
            yanit, kod = panel.handle_error(Forbidden())
            metin = yanit.get_json()['hata']
            assert kod == 403 and 'proje yetkisi isteyin' not in metin and 'yetkisi yok' in metin, metin


def test_s505_tanimsiz_proje_superadminde_yok_sayilir_uyari_verilir(web):
    c, a = web
    seed(a, 'OF')
    login(c)
    for yol in ('/kayitlar', '/rapor/personel', '/'):
        r = c.get(yol + '?proje=ZZZ')
        metin = r.data.decode()
        assert r.status_code == 200, (yol, r.status_code)
        assert 'Tanımsız proje yok sayıldı: ZZZ' in metin, yol
    # Tanımlı proje ile birlikte gelirse süzgeç tanımlı olanla çalışır.
    r = c.get('/kayitlar?proje=OF&proje=ZZZ&durum=hepsi')
    assert r.status_code == 200 and 'Tanımsız proje yok sayıldı: ZZZ' in r.data.decode()
    # İnceleme: dosya uçlarında uyarı şeridi yok; tanımsız proje sessizce düşerse dosya bütün projeleri kapsardı → 400 ve açık ileti.
    for yol in ('/rapor/personel.xlsx', '/rapor/personel.csv', '/disa-aktar.xlsx'):
        r = c.get(yol + '?proje=ZZZ')
        assert r.status_code == 400 and 'Tanımsız proje: ZZZ' in r.data.decode() and 'Dosya indirilmedi' in r.data.decode(), (yol, r.status_code)
        assert c.get(yol + '?proje=OF').status_code == 200, yol
    r = c.get('/disa-aktar.xlsx?proje=ZZZ&sayim=1')
    assert r.status_code == 400 and 'Tanımsız proje: ZZZ' in r.json['hata']
    _cikis(c)
    # Proje kullanıcısında tanımsız ve yetkisiz proje ayırt edilmez (var olan projeler sızmaz): ikisi de 403.
    _hesap(a, 'okur', 'OF:oku')
    login(c, 'okur')
    assert c.get('/kayitlar?proje=ZZZ').status_code == 403
    assert c.get('/kayitlar?proje=GA').status_code == 403


# ---------------------------------------------------------------- S5-06
def test_s506_icerige_atla_baglantisi(web):
    c, a = web
    base = _sablon('base.html')
    assert '<a class="icerige-atla" href="#icerik">İçeriğe atla</a>' in base
    assert base.index('İçeriğe atla') < base.index('<header')
    assert '<main class="icerik" id="icerik" tabindex="-1">' in base
    login(c)
    html = c.get('/kayitlar').data.decode()
    govde = html[html.index('<body>'):]
    ilk_baglanti = re.search(r'<(a|button)\b[^>]*>', govde).group(0)
    assert 'href="#icerik"' in ilk_baglanti


# ---------------------------------------------------------------- S5-07
def test_s507_menude_etkin_oge(web):
    c, a = web
    login(c)
    html = c.get('/yonetim/kullanicilar/yeni').data.decode()
    assert re.search(r'<button type="button" class="menu-baglanti aktif"', html), 'Yeni kullanıcı: Yönetim etkin'
    assert re.search(r'<a href="/yonetim/kullanicilar" class="aktif"', html), 'Yeni kullanıcı: Kullanıcılar etkin'
    for yol in ('/kayit/yeni', '/telegram/kullanici/5001/kanitlar'):
        r = c.get(yol)
        assert r.status_code == 200, (yol, r.status_code)
        menu = _menu(r.data.decode())
        assert re.search(r'<a href="/kayitlar" class="aktif" aria-current="page">Kayıtlar</a>', menu), yol


# ================================================================ Tarayıcı (Node + Playwright yoksa atlanır)
TARAYICI_BETIK = Path(__file__).with_name('v260_s5_tarayici.js')


def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_kontrast_menu_ilk_giris_icerige_atla(web, tmp_path):
    from waitress.server import create_server
    from app import panel
    from tests.test_v256_gorunum import tohum
    c, a = web
    tohum(a)
    _hesap(a, 'gecici', 'OF:oku', gecici=True)
    # 2.6.0-S5 (inceleme): en geniş kullanıcı alanı — kimlik 180 px'e kadar dolan uzun görünen ad
    _hesap(a, 'uzunad', 'superadmin')
    kullanicilar.guncelle(a, 'uzunad', gorunen_ad='Abdurrahman Karaosmanoğlu Yönetici')
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p260-S5'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=500, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-4000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-6000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
