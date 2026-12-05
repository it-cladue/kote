# -*- coding: utf-8 -*-
"""2.6.0 (Takım S, paket S3) — Yönetim sayfalarının görünüm ölçümleri (tests/v260_s3_tarayici.js; Node + Playwright yoksa atlanır).

Aynı tohum (bu dosyadaki ``tohumla``) ile sunucu açılır; betik 1366 px açık ve 390 px koyu temada Kullanıcılar, Proje /
Kategoriler, Düzeltme talepleri, Kişi düzenle ve Telegram ekleyen profilini ölçer (S3-01, S3-02, S3-03, S3-04, S3-05, S3-07,
S3-10, S3-11, S3-13, S3-14, S3-15). Ölçümler "yumuşak"tır: her sayfanın ekran görüntüsü alınır, bütün bozukluklar sonda
birlikte raporlanır (taban koşusunda da hepsi görünsün). Ekran klasörü: KANIT_EKRAN_KLASORU (yoksa /tmp/kanit-ekran/p260-S3)."""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app import db, kullanicilar
from tests.test_web import web, login, csrf, seed  # noqa: F401
from tests.test_v250_c import kisi, kayit_ekle

SIFRE = 'Test-Password-123!'
TARAYICI_BETIK = Path(__file__).with_name('v260_s3_tarayici.js')


def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _hesap(a, ad, yetki_metni, gorunen=None):
    kullanicilar.ekle(a, ad, yetki_metni, SIFRE, gorunen_ad=gorunen, iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def _sql(a, metin, par=()):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            c.execute(metin, par)
    finally:
        c.close()


def tohumla(c, a):
    """Sabit tohum: süperadmin (testadmin), sahip (sahip1), kilitli proje kullanıcısı, proje admini (lider), görüntüleyici (gor),
    kayıtlı kişi 5001 (DDS / dds / CD yazımları), kayıtsız ekleyen 777000 ve lider'in açtığı bir düzeltme talebi."""
    _hesap(a, 'sahip1', 'sahip', 'Sahip Kişi')
    _hesap(a, 'kilitli', 'OF:oku', 'Kilitli Kişi')
    _sql(a, "UPDATE panel_kullanicilari SET kilit_bitis='2099-01-01 12:00:00',hatali_giris=5 WHERE kullanici_adi='kilitli'")
    _hesap(a, 'lider', 'OF:oku,kt,duzenle,sil', 'Lider Kişi')
    _hesap(a, 'gor', 'OF:oku', 'Görüntüleyici Kişi')
    kisi(a, '5001', None, ad='ayse')
    for i, k in enumerate(('DDS', 'dds', ' DDS ', 'CD', 'HGST')):
        _sql(a, "INSERT INTO kayitlar(anahtar,proje,kategori,ekleyen_id,ekleyen_ad,ekleyen_guven,tarih,kaynak) VALUES(?,?,?,?,?,?,?,?)",
             ('tg:s3t:5001:%d' % i, 'OF', k, '5001', 'ayse', 'telegram', db.simdi(), 'telegram'))
    kayit_ekle(a, uid='777000', proje='OF', n=2)
    kid = seed(a)
    login(c, 'lider')
    r = c.post('/kayit/%d/talep' % kid, data={'csrf': csrf(c), 'tur': 'sil', 'sebep': 'Mükerrer kayıt'}, headers={'Accept': 'application/json'})
    assert r.status_code in (200, 201, 303), r.data[:300]
    c.post('/cikis', data={'csrf': csrf(c)})
    return kid


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_yonetim_sayfalari_olcumleri(web, tmp_path):
    import threading
    from waitress.server import create_server
    from app import panel
    c, a = web
    tohumla(c, a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p260-S3'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=400, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-6000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-6000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
