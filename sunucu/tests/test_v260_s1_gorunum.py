# -*- coding: utf-8 -*-
"""2.6.0 (Takım S, paket S1) — Kayıtlar sayfası ve kayıt penceresi: görünüm kusurları (tarayıcı ölçümü).

tests/v260_s1_tarayici.js (Node + Playwright yoksa atlanır) şunları ölçer; her denetim kendi adıyla raporlanır, ilk hatada durmaz:
  S1-01  Düzenle'de personel kodu silinip Kaydet'e basılınca istek gitmez, formda uyarı çıkar.
  S1-02  Pencerede Tab / Shift+Tab odağı pencerenin içinde tutar (alttaki <summary> öğeleri dahil).
  S1-03  390 px'te durum sekmelerinin hepsi ekranda; ekleyen adı kelime ortasından bölünmez.
  S1-05  Görüntüleyicide pencerenin kısayol ipucunda onay/soru/sil yok; taslak notu yok.
  S1-06  Koyu temada seçili "Tümü" çipi kart zemininden ayırt edilir (ve yazısı okunur).
  S1-07  Kategori çipleri (katalog ve Manuel kayıt) aynı yükseklikte.
  S1-09  Kart görünümünde Bekliyor / ⏱ / Detay satırı aynı hizada; 390 px'te Detay her kartta aynı yerde.
  S1-10  Açık temada galerideki "Görsel yok" kutusu açık zeminli, yazısı okunur.
  S1-11  Toplu onay, pencerede Sil ve Geri al tarayıcının confirm()/prompt() kutusunu açmaz; sayfa içi onay çubuğu çıkar.
  S1-12  Görseli olmayan kayıtta Büyüt/İndir çubuğu yok; görsel bağlantısı pencerede bir kez; görsel sütunu yapışkan.
  S1-13  390 px'te satır seçim kutuları "Sayfadakileri seç" kutusuyla aynı boyda.
  Devir  390 px'te dönem satırında "N kayıt inceleme bekliyor" tek parça; yeni Gyazo kaydında "eski" sözcüğü yok.
Ek: 390 px'te yatay kaydırma yok, konsol hatası yok. Ağ çağrısı yok (Gyazo indirmesi sahte, görsel istekleri tarayıcıda 404)."""
import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path

import pytest

from app import db, kullanicilar
from tests.test_web import web  # noqa: F401
from tests import test_v256_gorunum as v256

TARAYICI_BETIK = Path(__file__).with_name('v260_s1_tarayici.js')
GYAZO_OLU = 'e' * 32
GYAZO_YENI = 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d7'


def _ekle(a, **k):
    con = db.baglan(a['DB'])
    try:
        with db.transaction(con):
            kid = con.execute('INSERT INTO kayitlar(' + ','.join(k) + ') VALUES(' + ','.join('?' for _ in k) + ')', list(k.values())).lastrowid
            db.bildirim_uret(con, kid)
        return kid
    finally:
        con.close()


def tohum_s1(a):
    """2.5.6 (N) örnek verisi + S1 durumları: panelden eklenmiş katalog kategorili kayıt, kategorisiz kayıt, silinmiş kayıt,
    Gyazo linki açılmayan (işaretli) kayıt ve görseli henüz gelmemiş yeni Gyazo kaydı."""
    from PIL import Image
    ids = v256.tohum(a)
    yol = Path(a['GORSEL_KLASOR']) / 's1_panel.png'
    Image.new('RGB', (96, 64), (120, 40, 200)).save(yol, 'PNG')
    an = db.simdi()
    ortak = dict(proje='OF', tarih=an, guncelleme=an, uye_id='009001', aciklama='S1 örnek')
    panelden = _ekle(a, anahtar='s1:panel', personel='S1PANEL', kategori='SMS', kaynak='panel', giris_tipi='resim', gorsel_dosya=yol.name,
                     ekleyen_ad='genis', **ortak)
    bos = _ekle(a, anahtar='s1:bos', personel='S1BOS', kategori='', kaynak='telegram', giris_tipi='resim', gorsel_dosya=yol.name,
                ekleyen_ad='ayse_tg', **ortak)
    silinen = _ekle(a, anahtar='s1:sil', personel='S1SIL', kategori='HGST', kaynak='telegram', giris_tipi='resim', gorsel_dosya=yol.name,
                    ekleyen_ad='ayse_tg', silindi=1, silen='genis', silme_zamani=an, **ortak)
    isaret = Path(a['ONBELLEK']) / 'gyazo' / (GYAZO_OLU + '.yok')
    isaret.parent.mkdir(parents=True, exist_ok=True)
    isaret.write_text(str(int(time.time())))  # Takım P: "Gyazo linki açılmıyor" işareti (yeniden deneme zamanı gelmemiş)
    olu = _ekle(a, anahtar='s1:olu', personel='S1OLU', kategori='SMS', kaynak='panel', giris_tipi='resim', link='https://gyazo.com/' + GYAZO_OLU,
                link_turu='gyazo', ekleyen_ad='genis', **ortak)
    yeni = _ekle(a, anahtar='s1:yeni', personel='S1YENI', kategori='SMS', kaynak='panel', giris_tipi='resim', link='https://gyazo.com/' + GYAZO_YENI,
                 link_turu='gyazo', ekleyen_ad='genis', **ortak)
    return dict(ids=ids, panelden=panelden, bos=bos, silinen=silinen, olu=olu, yeni=yeni, gyazo=[GYAZO_OLU, GYAZO_YENI])


def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_kayitlar_ve_pencere(web, tmp_path, monkeypatch):
    from waitress.server import create_server
    from app import panel
    c, a = web
    panel.COZUCU.gyazo_acik = True
    monkeypatch.setattr(panel.COZUCU, 'arka_planda_indir', lambda k: True)  # ağ yok: arka plan indirmesi sahte
    t = tohum_s1(a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p260-S1'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor, TOHUM=json.dumps(t))
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=500, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-6000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-6000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
    # Tarayıcıda Vazgeç'e basılan işlemler veriye dokunmadı.
    con = db.baglan(a['DB'])
    try:
        assert con.execute('SELECT silindi FROM kayitlar WHERE id=?', (t['silinen'],)).fetchone()[0] == 1
        assert con.execute('SELECT personel FROM kayitlar WHERE id=?', (t['panelden'],)).fetchone()[0] == 'S1PANEL'
    finally:
        con.close()
    assert kullanicilar.bul(a, 'genis')
