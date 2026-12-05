# -*- coding: utf-8 -*-
"""2.6.0-P — Ölü Gyazo linkinin görünümü, bekleyen küçük resmin yeniden denenmesi, 10 dakika kuralı ve tekrar tarama.

* gorsel_kaynak='gyazo_acilmadi': yerel/kalıcı dosya yok, vekil açık, kimlik geçerli, önbellek yok ve .yok işareti taze.
  gorsel_var False kalır (rota 404 sözleşmesi). Liste "Link açılmıyor", kart/galeri "Gyazo linki açılmıyor".
* gorsel_bekliyor: img'ye data-bekliyor="1"; panel.js 4 sn ve 10 sn sonra fetch(…t=…, no-store) ile yeniden dener.
* GYAZO_TAZE_SN=600: 10 dakikadan yeni kaydın Gyazo verisi kalıcı önbelleğe değil gyazo/gecici/ altına yazılır.
* gyazo-onbellekle --tekrar-tara [--esik 3] [--sil]: aynı SHA-256'yı 3+ kimlikte taşıyan önbellek dosyaları; ağ kullanmaz,
  GORSEL_KLASOR altına (gyazo_kopya dahil) dokunmaz."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app import db, gorsel
from tests.test_web import web, login  # noqa: F401
from tests.test_kayitlar_v22 import FakeGyazo, insert, png_bytes

ROOT = Path(__file__).resolve().parents[1]
GID = 'a1b2c3d4e5f6a7b8c9d0e1f2a3b4c5d6'
OLU = 'f' * 32


def isaret(a, kimlik, yas=0):
    yol = Path(a['ONBELLEK']) / 'gyazo' / (kimlik + '.yok')
    yol.parent.mkdir(parents=True, exist_ok=True); yol.write_text(str(int(time.time())))
    if yas:
        t = time.time() - yas; os.utime(yol, (t, t))
    return yol


@pytest.fixture
def cozucu_ag_yok(web, monkeypatch):
    """Ağ çağrısı yok: arka plan indirmesi sahte (yalnız çağrıldığını kaydeder)."""
    from app import panel
    cagri = []
    panel.COZUCU.gyazo_acik = True
    monkeypatch.setattr(panel.COZUCU, 'arka_planda_indir', lambda k: cagri.append(k) or True)
    return panel.COZUCU, cagri


@pytest.fixture
def sahte_gyazo(web):
    from app import panel
    import requests
    server = FakeGyazo()
    cozucu = panel.COZUCU
    cozucu.gyazo_acik = True
    cozucu.gyazo_kaynak = 'http://127.0.0.1:%d/{id}.jpg' % server.port
    cozucu.gyazo_hostlar = ('127.0.0.1',)
    cozucu.dis_test_host = '127.0.0.1:%d' % server.port
    s = requests.Session(); s.trust_env = False; cozucu._http = s
    yield server, cozucu
    server.close()


# ---------------------------------------------------------------- ölü link görünümü
def test_olumsuz_isaretli_gyazo_acilmadi(web, cozucu_ag_yok):
    c, a = web; login(c)
    isaret(a, OLU)
    kid = insert(a, link='https://gyazo.com/' + OLU, link_turu='gyazo', personel='OLU')
    d = c.get(f'/kayit/{kid}').json
    assert d['gorsel_kaynak'] == 'gyazo_acilmadi' and not d['gorsel_var'] and d['gorsel_url'] is None and d['dis_link']
    assert 0 < d['gyazo_yeniden_sn'] <= 600 and d['gorsel_bekliyor'] is False
    assert c.get(f'/gorsel/{kid}').status_code == 404 and c.get(f'/kucuk/{kid}').status_code == 404  # rota 404 sözleşmesi
    tablo = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo').get_data(as_text=True)
    kutu = re.search(r'<span class="mini-kutu mini-tablo bos acilmadi" title="([^"]+)">Link açılmıyor</span>', tablo)
    assert kutu and kutu.group(1) == ('Gyazo linki şu an açılmıyor (silinmiş ya da Gyazo yanıt vermiyor). '
                                      'Ayrıntıdan linki açabilir veya düzeltme isteyebilirsiniz.')
    satir = re.search(r'<tr class="kayit [^"]*" data-id="%d".*?</tr>' % kid, tablo, re.S).group(0)
    assert 'title="Görsel yok">—<' not in satir
    assert 'Gyazo linki açılmıyor' in c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=kart').get_data(as_text=True)
    assert 'Gyazo linki açılmıyor' in c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=galeri').get_data(as_text=True)


def test_isaret_eskiyince_gyazo_ve_bekliyor(web, cozucu_ag_yok):
    c, a = web; login(c)
    isaret(a, OLU, yas=700)
    kid = insert(a, link='https://gyazo.com/' + OLU, link_turu='gyazo', personel='ESKI')
    d = c.get(f'/kayit/{kid}').json
    assert d['gorsel_kaynak'] == 'gyazo' and d['gorsel_var'] and d['gorsel_bekliyor'] is True and d['gyazo_yeniden_sn'] is None
    html = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo').get_data(as_text=True)
    # İnceleme sonrası: bekleyen küçük resmin adresi '?b=1' ile ayrışır (AJAX "Yenile" eski yer tutucuyu yeniden kullanmasın)
    img = re.search(r'<img class="mini"[^>]*src="/kucuk/%d\?b=1"[^>]*>' % kid, html).group(0)
    assert 'data-bekliyor="1"' in img
    for gorunum in ('kart', 'galeri'):
        html = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=' + gorunum).get_data(as_text=True)
        assert re.search(r'<img[^>]*src="/kucuk/%d\?b=1"[^>]*data-bekliyor="1"' % kid, html), gorunum


def test_proxy_kapaliyken_yok(web, cozucu_ag_yok):
    c, a = web; login(c); cozucu, _ = cozucu_ag_yok
    cozucu.gyazo_acik = False
    isaret(a, OLU)
    kid = insert(a, link='https://gyazo.com/' + OLU, link_turu='gyazo')
    d = c.get(f'/kayit/{kid}').json
    assert d['gorsel_kaynak'] == 'yok' and not d['gorsel_var'] and d['gorsel_bekliyor'] is False


def test_yerel_dosya_varken_acilmadi_olmaz(web, cozucu_ag_yok):
    """Ç3: sunucuda dosya (yerel ya da kalıcı kopya) varsa 'gyazo_acilmadi' hiç oluşmaz."""
    c, a = web; login(c)
    isaret(a, OLU)
    yol = Path(a['GORSEL_KLASOR']) / 'kopya.png'; yol.write_bytes(png_bytes())
    kid = insert(a, link='https://gyazo.com/' + OLU, link_turu='gyazo', gorsel_dosya=str(yol))
    d = c.get(f'/kayit/{kid}').json
    assert d['gorsel_kaynak'] == 'yerel' and d['gorsel_var'] and d['gorsel_bekliyor'] is False
    html = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo').get_data(as_text=True)
    assert 'src="/kucuk/%d"' % kid in html and '/kucuk/%d?b=1' % kid not in html  # hazır görselin adresi ekli değil


def test_gyazo_erisim_degerleri(web, cozucu_ag_yok):
    c, a = web; cozucu, _ = cozucu_ag_yok
    k = {'link': 'https://gyazo.com/' + GID}
    assert cozucu.gyazo_erisim(k) == 'bekliyor' and cozucu.gyazo_mumkun(k)
    isaret(a, GID)
    assert cozucu.gyazo_erisim(k) == 'acilmadi' and not cozucu.gyazo_mumkun(k)
    (Path(a['ONBELLEK']) / 'gyazo' / (GID + '.png')).write_bytes(png_bytes())
    assert cozucu.gyazo_erisim(k) == 'kopya' and cozucu.gyazo_mumkun(k)
    assert cozucu.gyazo_erisim({'link': 'https://example.com/x'}) is None
    cozucu.gyazo_acik = False
    assert cozucu.gyazo_erisim(k) is None and not cozucu.gyazo_mumkun(k)


def test_kucuk_hazirlaniyor_metni(web, cozucu_ag_yok):
    c, a = web; login(c); _, cagri = cozucu_ag_yok
    kid = insert(a, link='https://gyazo.com/' + GID, link_turu='gyazo')
    r = c.get(f'/kucuk/{kid}')
    assert r.status_code == 200 and r.headers['X-Gorsel-Durum'] == 'hazirlaniyor' and 'no-store' in r.headers['Cache-Control']
    govde = r.get_data(as_text=True)
    assert 'kendiliğinden yenilenir' in govde and 'sayfayı yenileyin' not in govde and cagri


def test_css_bekliyor_ve_acilmadi_kurallari():
    css = (ROOT / 'app' / 'static' / 'kayit.css').read_text(encoding='utf-8')
    assert '.mini-kutu:has(img[data-bekliyor]) .mini-etiket' in css and '.mini-kutu.bekliyor .mini-etiket' in css
    assert '.mini-kutu.bos.acilmadi' in css and '[data-theme="dark"] .kayit-sayfa .mini-kutu.bos.acilmadi' in css
    assert "content: 'Link açılmıyor'" in css


def test_panel_js_yeniden_deneme():
    js = (ROOT / 'app' / 'static' / 'panel.js').read_text(encoding='utf-8')
    i = js.index('function bekleyenGorselleriDene')
    govde = js[js.rindex('/* 2.6.0-P', 0, i):js.index('MutationObserver', i) + 200]
    for parca in ('img[data-mini][data-bekliyor]', 'BEK_EN_COK=24', 'BEK_ILK=[4000,10000]', "cache:'no-store'", 'X-Gorsel-Durum',
                  "'hazirlaniyor'", '404', "'acilmadi'", 't=', 'MutationObserver',
                  # düzeltme turu: 10 sn'den sonra da (2 sn'de bir, en çok 4'er) 2 dakikaya kadar sorulur; sonra "Sayfayı yenileyin"
                  'BEK_TUR_MS=2000', 'BEK_TUR_ADET=4', 'BEK_UST_MS=120000', "'gorsel-yenileyin'"):
        assert parca in govde, parca
    assert "content: 'Sayfayı yenileyin'" in (ROOT / 'app' / 'static' / 'kayit.css').read_text(encoding='utf-8')
    # eski error dinleyicisi aynen durur
    assert "document.addEventListener('error',function(e){var img=e.target;if(!img||!img.matches||!img.matches('img[data-mini]'))return;" in js
    # ayrıntı penceresi metni
    assert "Gyazo linki şu an açılmıyor; yaklaşık " in js and "dk sonra yeniden denenecek." in js
    if shutil.which('node'):
        r = subprocess.run(['node', '--check', str(ROOT / 'app' / 'static' / 'panel.js')], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr


# ---------------------------------------------------------------- 10 dakika kuralı
def test_taze_kayit_gecici_yola_yazilir(web, sahte_gyazo):
    c, a = web; server, cozucu = sahte_gyazo
    assert gorsel.GYAZO_TAZE_SN == 600
    kalici = Path(a['ONBELLEK']) / 'gyazo' / (GID + '.png')
    taze = {'link': 'https://gyazo.com/' + GID, 'tarih': db.simdi()}
    yol = cozucu.gyazo_indir(taze)
    assert yol and Path(yol).parent == Path(a['ONBELLEK']) / 'gyazo' / 'gecici' and Path(yol).name == GID + '.png'
    assert not kalici.exists() and server.hits.count('/' + GID + '.jpg') == 1
    # 120 sn içinde yeniden kullanılır (ağa gidilmez); liste küçük resmi de bu kopyayı kullanır
    assert cozucu.gyazo_indir(taze) == yol and server.hits.count('/' + GID + '.jpg') == 1
    assert cozucu.gorsel_yolu(dict(taze), arka_plan=True) == (yol, 'gyazo')
    assert cozucu.gyazo_erisim(taze) == 'kopya'
    # 120 sn'den eski geçici yeniden indirilir
    t = time.time() - 200; os.utime(yol, (t, t))
    assert cozucu.gyazo_indir(taze) == yol and server.hits.count('/' + GID + '.jpg') == 2
    # 11 dakikalık kayıt kalıcı önbelleğe yazılır
    eski = {'link': 'https://gyazo.com/' + GID, 'tarih': (datetime.now() - timedelta(minutes=11)).strftime('%Y-%m-%d %H:%M:%S')}
    assert cozucu.gyazo_indir(eski) == str(kalici) and kalici.is_file()
    # tarihsiz ya da başka biçimli tarih: eski davranış (kalıcı)
    assert cozucu._gyazo_taze_mi({'tarih': '01.02.2023'}) is False and cozucu._gyazo_taze_mi({}) is False
    assert cozucu._gyazo_taze_mi({'tarih': db.simdi()}) is True


def test_eski_gecici_temizlikte_silinir(web):
    from app import panel
    c, a = web; cozucu = panel.COZUCU
    klasor = Path(a['ONBELLEK']) / 'gyazo' / 'gecici'; klasor.mkdir(parents=True, exist_ok=True)
    eski = klasor / (GID + '.png'); eski.write_bytes(b'x'); t = time.time() - 16 * 60; os.utime(eski, (t, t))
    yeni = klasor / (OLU + '.png'); yeni.write_bytes(b'y')
    cozucu._temizlik_zaman = 0
    cozucu._temizlik_gerekirse()
    assert not eski.exists() and yeni.exists()


# ---------------------------------------------------------------- küçük resim yenilemesi
def test_kucuk_resim_kaynak_degisince_yenilenir(web):
    from app import panel
    from PIL import Image
    c, a = web; cozucu = panel.COZUCU
    kaynak = Path(a['ONBELLEK']) / 'gyazo' / (GID + '.png')
    kaynak.write_bytes(png_bytes((255, 0, 0), (40, 30)))
    k = {'anahtar': 'row:1'}
    t1 = cozucu.kucuk(k, str(kaynak))
    assert t1
    m1 = os.path.getmtime(t1)
    time.sleep(0.05)
    cozucu._onbellekte(str(kaynak.parent), GID)  # LRU dokunuşu kaynağın mtime'ını değiştirir: yeniden üretim olmamalı
    assert cozucu.kucuk(k, str(kaynak)) == t1
    with Image.open(t1) as im:
        assert im.getpixel((5, 5))[0] > 200
    # kaynak yeniden yazılır (atomik replace): yeni küçük resim
    gecici = kaynak.with_suffix('.part'); gecici.write_bytes(png_bytes((0, 0, 255), (40, 31))); os.replace(gecici, kaynak)
    t2 = cozucu.kucuk(k, str(kaynak))
    assert t2
    with Image.open(t2) as im:
        assert im.getpixel((5, 5))[2] > 200 and im.getpixel((5, 5))[0] < 60
    assert m1  # yerel dosyalarda mtime ölçütü sürer
    yerel = Path(a['GORSEL_KLASOR']) / 'y.png'; yerel.write_bytes(png_bytes((0, 255, 0)))
    y1 = cozucu.kucuk(k, str(yerel)); t = time.time() + 5; os.utime(yerel, (t, t))
    yerel.write_bytes(png_bytes((255, 255, 0))); os.utime(yerel, (t, t))
    y2 = cozucu.kucuk(k, str(yerel))
    with Image.open(y2) as im:
        assert im.getpixel((2, 2))[0] > 200 and im.getpixel((2, 2))[1] > 200
    assert y1 == y2


# ---------------------------------------------------------------- tekrar tarama
def _kur_tekrar(a):
    on = Path(a['ONBELLEK'])
    ayni = png_bytes((1, 2, 3), (30, 20))
    k3 = ['1' * 32, '2' * 32, '3' * 32]
    for kim in k3:
        (on / 'gyazo').mkdir(parents=True, exist_ok=True); (on / 'gyazo' / (kim + '.png')).write_bytes(ayni)
    iki = png_bytes((9, 9, 9), (30, 20))
    for kim in ('4' * 32, '5' * 32):
        (on / 'gyazo' / (kim + '.png')).write_bytes(iki)
    (on / 'dis').mkdir(parents=True, exist_ok=True); (on / 'dis' / ('6' * 40 + '.png')).write_bytes(ayni)
    kopya = Path(a['GORSEL_KLASOR']) / 'gyazo_kopya'; kopya.mkdir(parents=True, exist_ok=True)
    (kopya / ('7' * 32 + '.png')).write_bytes(ayni)
    return k3, kopya / ('7' * 32 + '.png')


def test_tekrar_tara_rapor_ve_sil(web):
    from app import panel
    c, a = web; cozucu = panel.COZUCU
    k3, kopya = _kur_tekrar(a)
    kids = [insert(a, link='https://gyazo.com/' + kim, link_turu='gyazo', anahtar='row:t%d' % i) for i, kim in enumerate(k3)]
    on = Path(a['ONBELLEK'])
    # panelin ürettiği küçük resimler (aynı ad kuralı)
    thumbs = [cozucu.kucuk({'anahtar': 'row:t%d' % i}, os.path.join(cozucu.gyazo_klasor, kim + '.png')) for i, kim in enumerate(k3)]
    assert all(thumbs)
    con = db.baglan(a['DB'])
    try:
        r = gorsel.tekrar_tara(cozucu, con, esik=3, sil=False)
    finally:
        con.close()
    assert r['esik'] == 3 and len(r['gruplar']) == 1 and not r['sil']
    g = r['gruplar'][0]
    assert g['ozet'] == hashlib.sha256(png_bytes((1, 2, 3), (30, 20))).hexdigest()
    assert g['adet'] == 5 and set(k3) <= set(g['kimlikler']) and g['korunan'] == [str(kopya)]
    assert all((on / 'gyazo' / (k + '.png')).exists() for k in k3) and all(Path(t).exists() for t in thumbs)
    con = db.baglan(a['DB'])
    try:
        r = gorsel.tekrar_tara(cozucu, con, esik=3, sil=True)
    finally:
        con.close()
    assert r['silinen_dosya'] == 4 and r['silinen_kucuk'] == 3
    assert not any((on / 'gyazo' / (k + '.png')).exists() for k in k3) and not (on / 'dis' / ('6' * 40 + '.png')).exists()
    assert not any(Path(t).exists() for t in thumbs)
    assert kopya.exists()  # GORSEL_KLASOR (gyazo_kopya dahil) asla silinmez
    assert (on / 'gyazo' / ('4' * 32 + '.png')).exists() and (on / 'gyazo' / ('5' * 32 + '.png')).exists()  # 2 kopyalı grup raporlanmaz
    con = db.baglan(a['DB'])
    try:
        assert con.execute('SELECT COUNT(*) FROM kayitlar WHERE id IN (%s)' % ','.join('?' * len(kids)), kids).fetchone()[0] == 3
    finally:
        con.close()


def test_cli_tekrar_tara(tmp_path):
    veri = tmp_path / 'veri'
    ortam = dict(os.environ, PANEL_VERI=str(veri), GYAZO_WORKER='0', GYAZO_PROXY='1')
    for ad in ('GORSEL_KLASOR', 'ARSIV_KLASOR'):
        ortam.pop(ad, None)
    kur = subprocess.run([sys.executable, '-m', 'app.cli', 'veritabani-kur'], cwd=str(ROOT), env=ortam, capture_output=True, text=True, timeout=120)
    assert kur.returncode == 0, kur.stderr
    a = {'ONBELLEK': str(veri / 'tmp'), 'GORSEL_KLASOR': str(veri / 'gorseller')}
    k3, kopya = _kur_tekrar(a)
    yardim = subprocess.run([sys.executable, '-m', 'app.cli', 'gyazo-onbellekle', '--help'], cwd=str(ROOT), env=ortam, capture_output=True, text=True, timeout=120).stdout
    assert '--tekrar-tara' in yardim and '--sil' in yardim and '--esik' in yardim
    r = subprocess.run([sys.executable, '-m', 'app.cli', 'gyazo-onbellekle', '--tekrar-tara'], cwd=str(ROOT), env=ortam, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert 'GYAZO_TEKRAR_TARA: 1 grup' in r.stdout and 'silmek için --sil' in r.stdout
    rapor = json.loads((veri / 'gyazo-tekrar-tara.json').read_text(encoding='utf-8'))
    assert len(rapor['gruplar']) == 1 and rapor['gruplar'][0]['adet'] == 5
    assert all((veri / 'tmp' / 'gyazo' / (k + '.png')).exists() for k in k3)
    r = subprocess.run([sys.executable, '-m', 'app.cli', 'gyazo-onbellekle', '--tekrar-tara', '--esik', '6'], cwd=str(ROOT), env=ortam, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and 'GYAZO_TEKRAR_TARA: 0 grup' in r.stdout
    r = subprocess.run([sys.executable, '-m', 'app.cli', 'gyazo-onbellekle', '--tekrar-tara', '--sil'], cwd=str(ROOT), env=ortam, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert not any((veri / 'tmp' / 'gyazo' / (k + '.png')).exists() for k in k3) and kopya.exists()
    r = subprocess.run([sys.executable, '-m', 'app.cli', 'gyazo-onbellekle', '--sil'], cwd=str(ROOT), env=ortam, capture_output=True, text=True, timeout=120)
    assert r.returncode != 0 and '--tekrar-tara' in (r.stderr + r.stdout)


# ---------------------------------------------------------------- tarayıcı
def _playwright_var():
    if not shutil.which('node'):
        return False
    r = subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, text=True, cwd=str(ROOT))
    return r.returncode == 0


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_arama_olu_link_ve_bekleyen_kucuk(web, sahte_gyazo, tmp_path):
    import threading
    from waitress.server import create_server
    from app import panel
    c, a = web
    eski = (datetime.now() - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
    insert(a, personel='115', uye_id='U1', tarih=eski)
    insert(a, personel='1150', uye_id='U2', tarih=eski)
    isaret(a, OLU)
    olu = insert(a, link='https://gyazo.com/' + OLU, link_turu='gyazo', personel='OLU', uye_id='U3', tarih=eski)
    bekleyen = insert(a, link='https://gyazo.com/' + GID, link_turu='gyazo', personel='BEK', uye_id='U4', tarih=eski)
    # İnceleme sonrası: AJAX "Yenile" adımı için ikinci bekleyen görsel (sahte Gyazo 'b'*32'yi aynı PNG'ye yönlendirir).
    bekleyen2 = insert(a, link='https://gyazo.com/' + 'b' * 32, link_turu='gyazo', personel='BEK2', uye_id='U5', tarih=eski)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ekran = os.environ.get('KP_EKRAN_KLASOR', '/tmp/kanit-ekran/p260-p')
        Path(ekran).mkdir(parents=True, exist_ok=True)
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASOR=ekran,
                     OLU_KAYIT=str(olu), BEKLEYEN_KAYIT=str(bekleyen), BEKLEYEN2_KAYIT=str(bekleyen2))
        r = subprocess.run(['node', str(ROOT / 'tests' / 'v260_p_tarayici.js')], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass


# ---------------------------------------------------------------- düzeltme turu (inceleme bulguları)
def test_gece_isi_taze_kaydi_kalici_onbellege_yazmaz(web, sahte_gyazo):
    """Gece işi / CLI (gyazo_toplu_indir) sorgusu 'tarih' sütununu almasa da 10 dakika kuralı uygulanır: gyazo_indir tarihi
    kayıt kimliğinden okur. Taze kaydın verisi gyazo/gecici/ altına gider, kalıcı önbelleğe yazılmaz."""
    c, a = web; server, cozucu = sahte_gyazo
    kid = insert(a, link='https://gyazo.com/' + GID, link_turu='gyazo', tarih=db.simdi())
    con = db.baglan(a['DB'])
    try:
        sonuc = gorsel.gyazo_toplu_indir(con, cozucu, a)
    finally:
        con.close()
    kalici = Path(a['ONBELLEK']) / 'gyazo' / (GID + '.png')
    assert not kalici.exists(), sonuc
    assert (Path(a['ONBELLEK']) / 'gyazo' / 'gecici' / (GID + '.png')).is_file()
    # tarih sütunu verilmeyen kayıt sözlüğü (yalnız id): aynı kural
    assert cozucu._gyazo_kayit_tarihli({'id': kid, 'link': 'x'})['tarih'] == db.baglan(a['DB']).execute('SELECT tarih FROM kayitlar WHERE id=?', (kid,)).fetchone()[0]
    # 11 dakikalık kayıt kalıcıya gider
    eski_t = (datetime.now() - timedelta(minutes=11)).strftime('%Y-%m-%d %H:%M:%S')
    con = db.baglan(a['DB'])
    try:
        with db.transaction(con):
            con.execute('UPDATE kayitlar SET tarih=? WHERE id=?', (eski_t, kid))
        gorsel.gyazo_toplu_indir(con, cozucu, a)
    finally:
        con.close()
    assert kalici.is_file()


def test_tekrar_tara_sil_gorsel_kokune_dusen_onbellege_dokunmaz(tmp_path):
    """ONBELLEK (tmp) sembolik bağla GORSEL_KLASOR içine düşerse --sil oradaki dosyaları silmez (onbellek_temizle ile aynı
    koruma); dosyalar yine raporlanır."""
    gk = tmp_path / 'gorseller'; ic = gk / 'onbellek' / 'gyazo'; ic.mkdir(parents=True)
    on = tmp_path / 'tmp'; os.symlink(str(gk / 'onbellek'), str(on))
    ayni = png_bytes((1, 2, 3), (20, 20))
    for i in '123':
        (ic / (i * 32 + '.png')).write_bytes(ayni)
    cozucu = gorsel.GorselCozucu({'GORSEL_KLASOR': str(gk), 'BOT_KLASOR': str(tmp_path)}, str(on))
    assert cozucu.onbellek_temizle(zorla=True).get('gyazo', {}).get('atlandi')
    r = gorsel.tekrar_tara(cozucu, None, sil=True)
    assert r['silinen_dosya'] == 0 and len(r['gruplar']) == 1
    assert sorted(p.name for p in ic.iterdir()) == sorted(i * 32 + '.png' for i in '123')
    assert r['gruplar'][0]['korunan'] and r.get('guvensiz_klasor')
    # geçici temizliği de aynı korumayı uygular
    g = ic / 'gecici'; g.mkdir(); eski = g / (GID + '.png'); eski.write_bytes(b'x'); t = time.time() - 3600; os.utime(eski, (t, t))
    assert cozucu._gyazo_gecici_temizle() == 0 and eski.exists()


class YavasGyazo:
    """Her 32 haneli kimliğe gecikmeli PNG veren sahte Gyazo; '0' ile başlayan kimlikler 404 (ölü link)."""
    def __init__(self, gecikme=1.0):
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        dis = self
        self.png = png_bytes((10, 160, 40), (48, 32))

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                m = re.fullmatch(r'/([0-9a-f]{32})\.jpg', self.path)
                time.sleep(gecikme)
                if not m or m.group(1).startswith('0'):
                    self.send_response(404); self.end_headers(); return
                self.send_response(200); self.send_header('Content-Type', 'image/png')
                self.send_header('Content-Length', str(len(dis.png))); self.end_headers(); self.wfile.write(dis.png)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H); self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown(); self.server.server_close()


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_cok_bekleyen_kucuk_resim_gelir(web, tmp_path):
    """Düzeltme turu: sayfada çok sayıda önbelleksiz Gyazo görseli varken (sunucu aynı anda 2 indirme yapar) yer tutucular 4/10 sn
    ile sınırlı kalmaz; hepsi sayfa yenilenmeden gelir. Ölü link (404) kutusu "Link açılmıyor" olur."""
    import threading
    import requests
    from waitress.server import create_server
    from app import panel
    c, a = web
    sahte = YavasGyazo(gecikme=1.0)
    cozucu = panel.COZUCU
    cozucu.gyazo_acik = True
    cozucu.gyazo_kaynak = 'http://127.0.0.1:%d/{id}.jpg' % sahte.port
    cozucu.gyazo_hostlar = ('127.0.0.1',)
    cozucu.dis_test_host = '127.0.0.1:%d' % sahte.port
    s = requests.Session(); s.trust_env = False; cozucu._http = s
    eski = (datetime.now() - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
    kimlikler = ['a%031x' % i for i in range(12)]
    for i, kim in enumerate(kimlikler):
        insert(a, link='https://gyazo.com/' + kim, link_turu='gyazo', personel='880', uye_id='C%d' % i, tarih=eski)
    olu = insert(a, link='https://gyazo.com/' + '0' * 31 + '1', link_turu='gyazo', personel='880', uye_id='C-OLU', tarih=eski)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=8)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, OLU_KAYIT=str(olu), BEKLEYEN_ADET=str(len(kimlikler)),
                     EKRAN_KLASOR=os.environ.get('KP_EKRAN_KLASOR', ''))
        r = subprocess.run(['node', str(ROOT / 'tests' / 'v260_p_tarayici_cok.js')], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
        sahte.close()
