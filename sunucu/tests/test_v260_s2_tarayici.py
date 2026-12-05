# -*- coding: utf-8 -*-
"""2.6.0 (Takım S, paket S2) — ana sayfa / Bekleyen onaylar / Rapor / Çıktı / Bildirimler / Liste karşılaştırma / İşlem Geçmişi
görünüm ölçümleri (tests/v260_s2_tarayici.js; Node + Playwright yoksa atlanır).

Aynı tohum (bu dosyadaki ``tohumla``) ile sunucu açılır; betik 1366 px açık, 1366 px koyu ve 390 px açık temada ölçer (S2-01, S2-02,
S2-03, S2-05, S2-06, S2-07, S2-08, S2-09, S2-10, S2-11, S2-13 ve Çıktı'nın varsayılan dönemi). Ölçümler "yumuşak"tır: her sayfanın
ekran görüntüsü alınır, bütün bozukluklar sonda birlikte raporlanır (taban koşusunda da hepsi görünsün). Ekran klasörü:
KANIT_EKRAN_KLASORU (yoksa /tmp/kanit-ekran/p260-S2)."""
import os
import shutil
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app import db, kullanicilar
from tests.test_web import web  # noqa: F401

SIFRE = 'Test-Password-123!'
TARAYICI_BETIK = Path(__file__).with_name('v260_s2_tarayici.js')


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


def tohumla(a):
    """Sabit tohum: süperadmin (testadmin), onay yetkili 'onayci' (Onay Kişi), kilitli onaycı, görüntüleyici 'gor'; OF'de 0 s–9 gün
    yaşında bekleyenler (her bant), GA'da bir bekleyen, onaylı/onaysız personeller (oran rozetleri), 'onayci' için 5 okunmamış
    yeni kanıt bildirimi ('onayci2' için de; zilden okundu işaretleme yolu) ve İşlem Geçmişi'nde kategori kapsamı / iki adım / rol / CSV satırları."""
    _hesap(a, 'onayci', 'OF:oku,kt', 'Onay Kişi')
    _hesap(a, 'onayci2', 'OF:oku,kt', 'Onay İki')  # zilden okundu işaretleme → Bildirimler sayfası (390 koyu)
    _hesap(a, 'kilitli', 'OF:oku,kt,duzenle,sil', 'Kilitli Kişi')
    _hesap(a, 'gor', 'OF:oku', 'Görüntüleyici Kişi')
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            c.execute("UPDATE panel_kullanicilari SET kilit_bitis='2099-01-01 12:00:00',hatali_giris=5 WHERE kullanici_adi='kilitli'")
            simdi = datetime.now()
            yaslar = [timedelta(hours=2), timedelta(hours=30), timedelta(days=4), timedelta(days=9), timedelta(hours=5)]
            kategoriler = ['HGST', 'DDS', 'HGST', 'CVPS', 'HGST']
            for i, (yas, kat) in enumerate(zip(yaslar, kategoriler)):
                kid = c.execute('INSERT INTO kayitlar(anahtar,proje,personel,kategori,kaynak,tarih,guncelleme) VALUES(?,?,?,?,?,?,?)',
                                ('s2t:of:%d' % i, 'OF', 'P%03d' % i, kat, 'telegram', (simdi - yas).strftime('%Y-%m-%d %H:%M:%S'), db.simdi())).lastrowid
                db.bildirim_uret(c, kid)
            c.execute('INSERT INTO kayitlar(anahtar,proje,personel,kategori,kaynak,tarih,guncelleme) VALUES(?,?,?,?,?,?,?)',
                      ('s2t:ga:1', 'GA', 'G001', 'HGST', 'telegram', (simdi - timedelta(days=2)).strftime('%Y-%m-%d %H:%M:%S'), db.simdi()))
            for i in range(3):
                c.execute('INSERT INTO kayitlar(anahtar,proje,personel,kategori,kaynak,tarih,guncelleme,kt,kt_zaman,kt_kim) VALUES(?,?,?,?,?,?,?,?,?,?)',
                          ('s2t:onay:%d' % i, 'OF', 'ONAYLI', 'HGST', 'telegram', db.simdi(), db.simdi(), 1, db.simdi(), 'testadmin'))
            for i in range(3):
                c.execute('INSERT INTO kayitlar(anahtar,proje,personel,kategori,kaynak,tarih,guncelleme,kt,kt_zaman,kt_kim) VALUES(?,?,?,?,?,?,?,?,?,?)',
                          ('s2t:yari:%d' % i, 'OF', 'YARIM', 'DDS', 'telegram', db.simdi(), db.simdi(), 1 if i < 2 else 0, db.simdi() if i < 2 else None, 'testadmin'))
            db.denetim_yaz(c, 'testadmin', 'kullanici_guncelle', anahtar='onayci', eski={'kategoriler': {}},
                           yeni={'kategoriler': {'OF': ['__manuel__', 'cvpsz', 'dds']}}, hedef_turu='hesap', hedef_id='onayci')
            db.denetim_yaz(c, 'testadmin', 'kullanici_ekle', anahtar='gor', yeni={'ad': 'Görüntüleyici Kişi', 'yetki': 'OF:oku,gorsel', 'aktif': 1,
                           'iki_adim_zorunlu': 0}, hedef_turu='hesap', hedef_id='gor')
            db.denetim_yaz(c, 'testadmin', 'rapor_aktar', yeni='csv:5')
            db.denetim_yaz(c, 'testadmin', 'disa_aktar', yeni='12')
            db.denetim_yaz(c, 'testadmin', 'onayla', 'OF', 's2t:of:0', 0, 1)
            db.degisti(c)
    finally:
        c.close()


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_s2_sayfalari_olcumleri(web, tmp_path):
    import threading
    from waitress.server import create_server
    from app import panel
    c, a = web
    tohumla(a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p260-S2'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=500, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-6000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-6000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
