# -*- coding: utf-8 -*-
"""2.6.0 (Takım R) — İşlem Geçmişi ve teknik görünümler yalnız süperadmin ve sahipte.

Operatör isteği: "İşlemler kısmı gereksiz, adminlerde olmasın." Proje kullanıcıları (Görüntüleyici, Düzenleyici, Proje admini):
  - üst menüde "İşlem Geçmişi" yok; /denetim ve /denetim.csv 403,
  - ana sayfada "Son işlemler" kartı yok (sorgu da yapılmaz; "Sık kullanılan sayfalar" tek sütun),
  - kayıt penceresinde "İşlem geçmişi" bölümü yok (gecmis=[] ve gecmis_olur=False),
  - otomatik işlem hata şeridinde ham hata metni yok (sunucuda süzülür), kayıp görsel metni Arşiv'i yalnız sahibe söyler.
Kişi sayfasındaki kişi geçmişi proje admininde kalır. Gyazo düğmesi/durum kutusu Takım Q'nundur (burada sınanmaz).
Tarayıcı senaryosu: tests/v260_r_tarayici.js (Node + Playwright yoksa atlanır)."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from app import db, kullanicilar
from tests.test_web import web, login, csrf, seed  # noqa: F401
from tests.test_v241_iki_adim import PW, satirlar, cikis  # noqa: F401

PROJE_ROLLERI = {'gor': 'OF:oku', 'duz': 'OF:oku,duzenle', 'lider': 'OF:oku,kt,duzenle,sil'}


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, PW, iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def roller(a):
    for ad, rol in PROJE_ROLLERI.items():
        hesap(a, ad, rol)
    hesap(a, 'sahip1', 'sahip')
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)


def test_proje_kullanicisi_menude_islem_gecmisi_yok(web):
    c, a = web
    roller(a)
    kid = seed(a)
    login(c)
    assert c.post('/kayit/%d/yorum' % kid, data={'csrf': csrf(c), 'yorum': 'Denetim satırı'}).json['ok']
    cikis(c)
    for ad in PROJE_ROLLERI:
        login(c, ad)
        html = c.get('/').data.decode()
        assert '>İşlem Geçmişi<' not in html and 'son-islemler-baslik' not in html and 'href="/denetim' not in html, ad
        assert 'class="ana-alt-izgara tek"' in html and 'Sık kullanılan sayfalar' in html, ad
        cikis(c)
    for ad in ('testadmin', 'sahip1'):
        login(c, ad)
        html = c.get('/').data.decode()
        assert '>İşlem Geçmişi<' in html and 'son-islemler-baslik' in html and 'href="/denetim"' in html, ad
        assert 'class="ana-alt-izgara"' in html, ad
        cikis(c)
    css = (Path(__file__).resolve().parents[1] / 'app' / 'static' / 'stil.css').read_text(encoding='utf-8')
    assert '.ana-alt-izgara.tek { grid-template-columns: 1fr; }' in css


def test_son_islemler_proje_kullanicisinda_sorgulanmaz(web, monkeypatch):
    c, a = web
    roller(a)
    from app import panel
    cagri = []
    asil = panel._son_islemler
    monkeypatch.setattr(panel, '_son_islemler', lambda *x, **k: cagri.append(1) or asil(*x, **k))
    login(c, 'lider'); assert c.get('/').status_code == 200 and not cagri
    cikis(c); login(c); assert c.get('/').status_code == 200 and cagri


def test_denetim_proje_kullanicisina_403(web):
    c, a = web
    roller(a)
    for ad in PROJE_ROLLERI:
        login(c, ad)
        for url in ('/denetim', '/denetim?q=x', '/denetim.csv', '/denetim.csv?proje=OF'):
            assert c.get(url).status_code == 403, (ad, url)
        cikis(c)
    assert not satirlar(a, "SELECT 1 FROM denetim WHERE islem='denetim_aktar'")
    for ad in ('testadmin', 'sahip1'):
        login(c, ad)
        assert c.get('/denetim').status_code == 200 and c.get('/denetim.csv').status_code == 200, ad
        cikis(c)


def test_kayit_penceresi_gecmis_proje_kullanicisinda_bos(web):
    c, a = web
    roller(a)
    kid = seed(a)
    login(c)
    assert c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '1'}).json['ok']
    d = c.get('/kayit/%d' % kid).json
    assert d['gecmis'] and d['gecmis_olur'] is True
    cikis(c)
    for ad in PROJE_ROLLERI:
        login(c, ad)
        d = c.get('/kayit/%d' % kid).json
        assert d['gecmis'] == [] and d['gecmis_olur'] is False, ad
        assert d.get('kt') == 1  # onay bilgisi özette (m-onay-ozet) kalır
        cikis(c)
    modal = (Path(__file__).resolve().parents[1] / 'app' / 'templates' / '_kayit_modal.html').read_text(encoding='utf-8')
    assert '<details class="bolum-acilir gizli" id="m-gecmis-kutu">' in modal
    js = (Path(__file__).resolve().parents[1] / 'app' / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert "getElementById('m-gecmis-kutu').classList.toggle('gizli',!k.gecmis_olur)" in js


def test_ham_hata_ve_arsiv_metni_rol_suzgeci(web):
    c, a = web
    roller(a)
    kid = seed(a)
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE kayitlar SET bekleyen_hata=? WHERE id=?", ('HAM-HATA /srv/gizli/yol Traceback', kid))
    con.close()
    for ad in PROJE_ROLLERI:
        login(c, ad)
        r = c.get('/kayit/%d' % kid)
        assert 'HAM-HATA' not in r.data.decode() and '/srv/gizli' not in r.data.decode(), ad
        d = r.json
        assert d['bekleyen_hata'] == 'Otomatik işlem tamamlanamadı; yöneticinize bildirin.' and d['ham_hata_olur'] is False and d['arsiv_olur'] is False, ad
        cikis(c)
    login(c)
    d = c.get('/kayit/%d' % kid).json
    assert d['bekleyen_hata'] == 'HAM-HATA /srv/gizli/yol Traceback' and d['ham_hata_olur'] is True and d['arsiv_olur'] is False
    cikis(c); login(c, 'sahip1')
    d = c.get('/kayit/%d' % kid).json
    assert d['ham_hata_olur'] is True and d['arsiv_olur'] is True
    js = (Path(__file__).resolve().parents[1] / 'app' / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert 'Bu kayıtta otomatik bir işlem tamamlanamadı; yöneticinize bildirin.' in js
    assert 'Görsel dosyası sunucuda bulunamadı. Sistem sahibine bildirin ya da düzeltme talebi açın.' in js
    assert "Arşiv\\'den yeniden ilişkilendirebilirsiniz." in js


def test_ham_hata_liste_ve_bekleyen_sayfasinda_da_suzulur(web):
    """2.6.0 (R) düzeltme: ham otomatik işlem hatası Kayıtlar listesindeki "İşlem hatası" rozetinin title'ından ve Bekleyen
    sayfasından da proje kullanıcısına gitmez (süzme kayit_sozluk'te, sunucu tarafında); yönetici ham metni görür."""
    c, a = web
    roller(a)
    kid = seed(a)
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE kayitlar SET bekleyen_hata=? WHERE id=?", ('HAM-HATA /srv/gizli/yol Traceback', kid))
    con.close()
    adresler = ('/kayitlar', '/kayitlar?proje=OF&durum=tumu', '/kayitlar?durum=tumu&gorunum=kart', '/bekleyen', '/')
    for ad in PROJE_ROLLERI:
        login(c, ad)
        liste = c.get('/kayitlar?proje=OF&durum=tumu').data.decode()
        assert 'İşlem hatası' in liste, ad  # rozet kalır, yalnız ham metin gitmez; ipucu genel cümleyi yazar
        assert 'title="Otomatik işlem tamamlanamadı; yöneticinize bildirin."' in liste, ad
        for adres in adresler:
            html = c.get(adres).data.decode()
            assert 'HAM-HATA' not in html and '/srv/gizli' not in html, (ad, adres)
        cikis(c)
    for ad in ('testadmin', 'sahip1'):
        login(c) if ad == 'testadmin' else login(c, ad)
        assert 'HAM-HATA /srv/gizli/yol Traceback' in c.get('/kayitlar?proje=OF&durum=tumu').data.decode(), ad
        cikis(c)


def test_proje_kullanicisina_denetim_baglantisi_kalmaz():
    """Bildirim ve şablonlardaki /denetim bağlantıları yalnız yönetici görünümlerinde kalır."""
    kok = Path(__file__).resolve().parents[1] / 'app'
    ana = (kok / 'templates' / 'ana.html').read_text(encoding='utf-8')
    assert ana.count("url_for('denetim')") == 1
    assert re.search(r'\{% if yk\.admin %\}\s*<section class="kart" aria-labelledby="son-islemler-baslik">', ana)
    base = (kok / 'templates' / 'base.html').read_text(encoding='utf-8')
    satir = [x for x in base.splitlines() if "url_for('denetim')" in x]
    assert len(satir) == 1 and satir[0].strip().startswith('{% if yk.admin %}')
    # Diğer /denetim bağlantıları yalnız yönetici/sahip sayfalarında (erisim, veri_aktarimi, kategori_temizligi).
    for dosya in list((kok / 'static').glob('*.js')) + [kok / 'bildirim_gecmisi.py', kok / 'talep_web.py', kok / 'hatirlatma.py']:
        metin = dosya.read_text(encoding='utf-8')
        assert "'/denetim" not in metin and '"/denetim' not in metin, dosya


def test_kisi_gecmisi_proje_admininde_kalir(web):
    from tests.test_v250_c import kisi, proje_admini, sayfa_surumu
    c, a = web
    kisi(a, '1001', 'OF')
    proje_admini(a)
    login(c, 'lider')
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001'), 'yasak': ['OF']}).status_code == 302
    html = c.get('/kisiler/1001').get_data(as_text=True)
    assert 'Değişiklik geçmişi' in html and 'Kişi: proje kuralı' in html
    assert c.get('/denetim').status_code == 403


# ================================================================ Tarayıcı (Node + Playwright yoksa atlanır)

TARAYICI_BETIK = Path(__file__).with_name('v260_r_tarayici.js')


def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_sifre_goster_ve_gorunurluk(web, tmp_path):
    import threading
    from waitress.server import create_server
    from app import panel
    c, a = web
    roller(a)
    hesap(a, 'okur', 'OF:oku')
    kid = seed(a)
    login(c); c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '1'}); cikis(c)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p260-R'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor, KAYIT_ID=str(kid))
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
    assert satirlar(a, "SELECT 1 FROM denetim WHERE islem='sifre_goruntule' AND hedef_id='okur'")
