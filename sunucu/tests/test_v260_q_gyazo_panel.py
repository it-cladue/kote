# -*- coding: utf-8 -*-
"""2.6.0-Q — Panelde Gyazo: rol kuralı (yalnız süperadmin ve sahip), proje kullanıcısına gizleme (rozet, durum, ham hata, eylem),
403'ün kilit 409'undan önce gelmesi, yükle / linki hatalı / görsel iste uçları (CSRF, version_check, inceleme kilidi, denetim),
Kayıtlar süzgeci, ana sayfa uyarısı, Sistem durumu satırı, Bot sayfası satırı, API ve veri aktarımı ek alanları, panelden kanıt
eklemede kopya tetiği. Sondaki tarayıcı testi (tests/v260_q_gyazo_tarayici.js) Node + Playwright yoksa atlanır.
Ağ çağrısı yok: Gyazo yüklemesi kuyruğa yazılır, işlenmez; kopya tetiği sahtedir."""
import json
import os
import re
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from PIL import Image

from app import api, api_anahtarlari as aa, db, durum, gyazo_oncelik as go, gyazo_web, kullanicilar, panel, veri_aktarimi
from tests.test_web import web, login, csrf, sahip_web  # noqa: F401
from tests.test_personel_ozet_234 import _playwright_var

SIFRE = 'Test-Password-123!'
XHR = {'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'}
KIM = '0123456789abcdef0123456789abcdef'
GYAZO = 'https://gyazo.com/' + KIM
PROJE_ADMINI = 'OF:oku,kt,duzenle,sil,gorsel'
_SIRA = [0]


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    for k in ('GYAZO_TOKEN', 'TELEGRAM_KANIT_MODU', 'GYAZO_KOPYA_OTOMATIK', 'GYAZO_YUKLEME_DAKIKA', 'API_ACIK'):
        monkeypatch.delenv(k, raising=False)
    # 2.6.1: varsayılan 'gorsel'; bu dosyadaki "görsel iste" metni gyazo_once metnidir (ayar açıkça yazılı).
    monkeypatch.setenv('TELEGRAM_KANIT_MODU', 'gyazo_once')
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, SIFRE)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def istemci(ad='testadmin'):
    c = panel.app.test_client()
    assert login(c, ad).status_code == 302
    return c


def post(c, url, **data):
    data.setdefault('csrf', csrf(c))
    return c.post(url, data=data, headers=XHR)


def kayit(a, **cols):
    _SIRA[0] += 1
    cols.setdefault('anahtar', 'tg:1:260:%d' % _SIRA[0]); cols.setdefault('kaynak', 'telegram'); cols.setdefault('proje', 'OF')
    cols.setdefault('personel', 'P%03d' % _SIRA[0]); cols.setdefault('ekleyen_id', '555'); cols.setdefault('chat_id', '555')
    cols.setdefault('tarih', (datetime.now() - timedelta(hours=2)).strftime('%Y-%m-%d %H:%M:%S'))
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            return c.execute('INSERT INTO kayitlar(' + ','.join(cols) + ') VALUES(' + ','.join('?' * len(cols)) + ')',
                             list(cols.values())).lastrowid
    finally:
        c.close()


def sorgu(a, sql, *p):
    c = db.baglan(a['DB'])
    try:
        return [dict(r) for r in c.execute(sql, p)]
    finally:
        c.close()


def gorsel_dosyasi(a, ad='k.png'):
    yol = Path(a['GORSEL_KLASOR']) / ad
    Image.new('RGB', (8, 8), (1, 2, 3)).save(yol, 'PNG')
    return str(yol)


@pytest.fixture
def ortam(web):
    c, a = web
    hesap(a, 'padmin', PROJE_ADMINI)
    hesap(a, 'izleyici', 'OF:oku,gorsel')
    hesap(a, 'ikinci', 'admin')
    return a


# ------------------------------------------------------------------ 13: proje kullanıcısı göremez
def test_proje_admini_gyazo_eylemi_goremez(ortam, monkeypatch):
    a = ortam
    monkeypatch.setenv('GYAZO_TOKEN', 'gizli-anahtar-123')
    kid = kayit(a, gorsel_dosya=gorsel_dosyasi(a), link=GYAZO, link_turu='gyazo', gyazo_durum='hatali',
                gyazo_son_hata='GIZLI-HAM-HATA-METNI 401')
    for ad in ('padmin', 'izleyici'):
        c = istemci(ad)
        r = c.get('/kayit/%d' % kid, headers=XHR)
        d = r.json
        assert d['izin_gyazo'] is False and d['gyazo_hazir'] is False and d['gyazo_bekliyor'] is False and d['gyazo_is'] is None
        for alan in ('gyazo_durum', 'gyazo_son_hata', 'sunucu_kopyasi', 'gyazo_rozet', 'gorsel_kopya', 'gyazo_deneme'):
            assert alan not in d, (ad, alan)
        govde = r.get_data(as_text=True)
        assert 'GIZLI-HAM-HATA-METNI' not in govde and 'gizli-anahtar-123' not in govde
        assert d['gorsel_url'] and d['dis_link'] == GYAZO  # görsel ve bağlantı görünür
        for url in ('/kayit/%d/gyazo', '/kayit/%d/gyazo-hatali', '/kayit/%d/gyazo-gorsel-iste'):
            r = post(c, url % kid, surum=str(d['surum']))
            assert r.status_code == 403 and r.json['hata'] == 'Gyazo işlemleri yalnız süperadmin ve sahipte.', (ad, url)
        r = c.get('/kayit/%d/gyazo-durum' % kid, headers=XHR)
        assert r.status_code == 403 and r.json['hata'] == gyazo_web.YETKI_YOK
    assert sorgu(a, 'SELECT * FROM donusum_isleri') == []
    assert not sorgu(a, "SELECT 1 FROM sqlite_master WHERE name='bot_giden'") or sorgu(a, 'SELECT * FROM bot_giden') == []


def test_proje_admini_403_kilit_409_dan_once(ortam, monkeypatch):
    a = ortam
    monkeypatch.setenv('GYAZO_TOKEN', 'x')
    kid = kayit(a, gorsel_dosya=gorsel_dosyasi(a), link=GYAZO, link_turu='gyazo')
    ci = istemci('ikinci')
    assert post(ci, '/kayit/%d/kilit' % kid).json['kilit']['bende']
    cp = istemci('padmin')
    for url in ('/kayit/%d/gyazo', '/kayit/%d/gyazo-hatali', '/kayit/%d/gyazo-gorsel-iste'):
        assert post(cp, url % kid).status_code == 403
    ca = istemci()  # süperadmin: kilidi başkası tutuyor → 409
    for url in ('/kayit/%d/gyazo', '/kayit/%d/gyazo-hatali', '/kayit/%d/gyazo-gorsel-iste'):
        r = post(ca, url % kid)
        assert r.status_code == 409 and 'inceliyor' in r.json['hata'], url
    assert sorgu(a, 'SELECT * FROM donusum_isleri') == []
    # olmayan kayıt da proje kullanıcısına 403 (varlığı söylenmez)
    assert post(cp, '/kayit/999999/gyazo-hatali').status_code == 403


# ------------------------------------------------------------------ 14-15: süperadmin ve sahip eylemleri
def test_superadmin_ve_sahip_gyazo_eylemleri(ortam, monkeypatch):
    a = ortam
    k = istemci()
    # anahtar yokken: rozet "Bekliyor (anahtar kurulu değil)", düğmeler devre dışı bilgisi
    kid = kayit(a, gorsel_dosya=gorsel_dosyasi(a), gyazo_durum='bekliyor', gyazo_son_hata=go.ANAHTAR_YOK)
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['izin_gyazo'] is True and d['gyazo_hazir'] is False and d['sunucu_kopyasi'] is True
    assert d['gyazo_rozet'] == {'renk': 'sari', 'metin': 'Gyazo: Bekliyor (anahtar kurulu değil)'}
    assert d['gyazo_anahtar_yok_title'] == ('Gyazo anahtarı kurulu değil; sahip anahtarı kurup servisleri yeniden başlatınca '
                                           'bekleyenler kendiliğinden yüklenir.')
    r = post(k, '/kayit/%d/gyazo' % kid, surum=str(d['surum']))
    assert r.status_code == 400 and r.json['hata'] == 'Gyazo anahtarı yapılandırılmadı. Sistem sahibi sunucuda deploy/configure-gyazo.py ile eklemeli.'
    # anahtar var: yükle
    monkeypatch.setenv('GYAZO_TOKEN', 'x')
    r = post(k, '/kayit/%d/gyazo' % kid, surum=str(d['surum']))
    assert r.status_code == 200 and r.json['pending']
    is_ = sorgu(a, 'SELECT * FROM donusum_isleri')[0]
    assert is_['tetikleyen'] == 'panel' and is_['record_id'] == kid
    assert sorgu(a, "SELECT COUNT(*) n FROM denetim WHERE islem='gyazo_istek'")[0]['n'] == 1
    # CSRF yok → reddedilir; bayat sürüm → 409
    assert k.post('/kayit/%d/gyazo-hatali' % kid, data={'surum': str(d['surum'])}, headers=XHR).status_code in (400, 403)
    assert post(k, '/kayit/%d/gyazo-hatali' % kid, surum='999').status_code == 409
    # sahip de aynı eylemleri görür
    sahip_web(a, 'ikinci')
    d2 = istemci('ikinci').get('/kayit/%d' % kid, headers=XHR).json
    assert d2['izin_gyazo'] is True and 'gyazo_rozet' in d2


def test_hatali_isaret_gorsel_varsa_yeniler(ortam, monkeypatch):
    a = ortam
    monkeypatch.setenv('GYAZO_TOKEN', 'x')
    kid = kayit(a, gorsel_dosya=gorsel_dosyasi(a), link=GYAZO, link_turu='gyazo', gyazo_durum='tamam')
    k = istemci()
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    r = post(k, '/kayit/%d/gyazo-hatali' % kid, surum=str(d['surum']))
    assert r.status_code == 200 and r.json['pending'] is True and 'yeni Gyazo bağlantısı' in r.json['mesaj']
    assert sorgu(a, 'SELECT gyazo_durum FROM kayitlar WHERE id=?', kid)[0]['gyazo_durum'] == 'hatali'
    assert len(sorgu(a, 'SELECT * FROM donusum_isleri WHERE record_id=?', kid)) == 1
    den = sorgu(a, "SELECT * FROM denetim WHERE islem='gyazo_hatali_isaret'")
    assert den and den[0]['kullanici'] == 'testadmin'
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gyazo_rozet']['metin'] == 'Gyazo: Link açılmıyor' and d['gyazo_bekliyor'] is True


def test_hatali_isaret_gorsel_yoksa_telegram_istegi(ortam):
    a = ortam
    kid = kayit(a, link=GYAZO, link_turu='gyazo')
    kid2 = kayit(a, link='https://gyazo.com/' + 'f' * 32, link_turu='gyazo')
    k = istemci()
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gyazo_sunucu_gorsel'] is False and d['gyazo_tg_ekleyen'] is True and d['sunucu_kopyasi'] is False
    r = post(k, '/kayit/%d/gyazo-hatali' % kid, surum=str(d['surum']))
    assert r.json['gorsel_iste_olur'] is True and 'Ekleyenden görsel iste (Telegram)' in r.json['mesaj']
    assert sorgu(a, 'SELECT * FROM donusum_isleri') == []
    for x in (kid, kid2):
        dx = k.get('/kayit/%d' % x, headers=XHR).json
        r = post(k, '/kayit/%d/gyazo-gorsel-iste' % x, surum=str(dx['surum']))
        assert r.status_code == 200 and r.json['ok']
    satir = sorgu(a, "SELECT * FROM bot_giden WHERE tur='gorsel_iste' ORDER BY id")
    assert len(satir) == 2 and satir[0]['chat_id'] == '555'
    assert satir[0]['metin'] == ('<b>Kayıt %d</b> için Gyazo bağlantısı açılmıyor.\nYeni Gyazo bağlantısını ya da görseli bu mesaja '
                                 '<b>yanıt olarak</b> gönderin.' % kid)
    assert satir[1]['sonraki_deneme'] > satir[0]['sonraki_deneme']  # saniyede en çok 1 mesaj
    assert len(sorgu(a, "SELECT * FROM denetim WHERE islem='gyazo_gorsel_iste'")) == 2
    # Telegram ile eklenmemiş kayıt: istenemez
    pkid = kayit(a, anahtar='panel:x1', kaynak='panel', ekleyen_id='panel:testadmin', chat_id=None, link=GYAZO, link_turu='gyazo')
    dp = k.get('/kayit/%d' % pkid, headers=XHR).json
    assert post(k, '/kayit/%d/gyazo-gorsel-iste' % pkid, surum=str(dp['surum'])).status_code == 400


# ------------------------------------------------------------------ 16-18 ve diğer yüzeyler
def test_durum_gyazo_satiri(ortam, monkeypatch):
    a = ortam
    c = db.baglan(a['DB'])
    try:
        assert durum.gyazo_satiri(c, datetime.now())['renk'] == 'gri'
        kid = kayit(a, gorsel_dosya='x.png', gyazo_durum='bekliyor')
        s = durum.gyazo_satiri(c, datetime.now())
        assert s['renk'] == 'sari' and 'Anahtar kurulu değil · 1 kayıt bekliyor' == s['deger'] and 'configure-gyazo.py' in s['komut']
        assert 'gyazo-yukle --bekleyenler' in s['komut'] and 'runuser -u kanit' in s['komut']
        # koordinatör kararı 10: anahtar ancak servisler yeniden başlatılınca okunur; komut sırası configure → restart → yükle
        assert s['komut'].index('configure-gyazo.py') < s['komut'].index('sudo systemctl restart kanit-web kanit-bot') < s['komut'].index('gyazo-yukle')
        assert 'servisler yeniden başlatılınca' in s['aciklama']
        monkeypatch.setenv('GYAZO_TOKEN', 'x')
        assert durum.gyazo_satiri(c, datetime.now())['renk'] == 'sari'   # anahtar var, 2 saatlik bekleyen: ≥ 1 saat sarı
    finally:
        c.close()


def test_durum_gyazo_satiri_esikleri(ortam, monkeypatch):
    a = ortam
    monkeypatch.setenv('GYAZO_TOKEN', 'x')
    c = db.baglan(a['DB'])
    try:
        kid = kayit(a, gorsel_dosya='x.png', gyazo_durum='bekliyor', tarih=(datetime.now() - timedelta(minutes=10)).strftime('%Y-%m-%d %H:%M:%S'))
        assert durum.gyazo_satiri(c, datetime.now())['renk'] == 'yesil'
        assert durum.gyazo_satiri(c, datetime.now() + timedelta(hours=2))['renk'] == 'sari'
        assert durum.gyazo_satiri(c, datetime.now() + timedelta(hours=25))['renk'] == 'kirmizi'
        with db.transaction(c):
            c.execute('UPDATE kayitlar SET gyazo_durum=NULL WHERE id=?', (kid,))
            from app import donusum_isleri
            j = donusum_isleri.enqueue(c, kid, 'x', local_path='/x.png', job_key='k1')
            c.execute("UPDATE donusum_isleri SET durum='hata',http_status=401 WHERE id=?", (j['id'],))
        s = durum.gyazo_satiri(c, datetime.now())
        assert s['renk'] == 'kirmizi' and '401/403' in s['aciklama']
        kodlar = [r['kod'] for r in durum.satirlar(c, a, '2.6.0', komut_satiri=True)]
        assert kodlar[-1] == 'gyazo'
        # kırmızı satır sahip bildirimine dönüşür
        sahip_web(a, 'ikinci')
        assert durum.uyari_uret(c, [s]) == 1
        assert sorgu(a, "SELECT COUNT(*) n FROM mesaj_bildirimleri WHERE olay LIKE 'sistem:gyazo:%'")[0]['n'] == 1
    finally:
        c.close()


def test_kayitlar_gyazo_suzgeci_yalniz_yonetici(ortam):
    a = ortam
    h = kayit(a, personel='GYZHATALI', link=GYAZO, link_turu='gyazo', gyazo_durum='hatali')
    b = kayit(a, personel='GYZBEKLER', gorsel_dosya='x.png', gyazo_durum='bekliyor')
    t = kayit(a, personel='GYZTAMAM', link=GYAZO, link_turu='gyazo', gorsel_kopya='gyazo_kopya/%s.jpg' % KIM, gyazo_durum='tamam')
    k = istemci()
    sayfa = k.get('/kayitlar?durum=hepsi&donem=hepsi&gyazo=hatali').get_data(as_text=True)
    assert 'GYZHATALI' in sayfa and 'GYZBEKLER' not in sayfa and 'GYZTAMAM' not in sayfa and 'id="filtre-gyazo"' in sayfa
    sayfa = k.get('/kayitlar?durum=hepsi&donem=hepsi&gyazo=kopyasiz').get_data(as_text=True)
    assert 'GYZHATALI' in sayfa and 'GYZTAMAM' not in sayfa and 'GYZBEKLER' not in sayfa
    sayfa = k.get('/kayitlar?durum=hepsi&donem=hepsi&gyazo=bekliyor').get_data(as_text=True)
    assert 'GYZBEKLER' in sayfa and 'GYZHATALI' not in sayfa
    p = istemci('padmin')
    sayfa = p.get('/kayitlar?durum=hepsi&donem=hepsi&gyazo=hatali').get_data(as_text=True)
    assert 'GYZHATALI' in sayfa and 'GYZBEKLER' in sayfa and 'id="filtre-gyazo"' not in sayfa  # yok sayılır, alan yok


def test_ana_sayfa_uyarisi_yalniz_yonetici(ortam):
    a = ortam
    kayit(a, gorsel_dosya='x.png', gyazo_durum='bekliyor')
    kayit(a, link=GYAZO, link_turu='gyazo', gyazo_durum='hatali')
    sayfa = istemci().get('/').get_data(as_text=True)
    assert 'id="ana-gyazo-uyari"' in sayfa and 'Gyazo: 1 kayıt bekliyor, 1 kayıtta link açılmıyor' in sayfa and 'gyazo=hatali' in sayfa
    assert 'ana-gyazo-uyari' not in istemci('padmin').get('/').get_data(as_text=True)


def test_bot_sayfasi_kuyruk_satiri(ortam):
    a = ortam
    kayit(a, gorsel_dosya='x.png', gyazo_durum='bekliyor')
    sahip_web(a)
    sayfa = istemci().get('/bot').get_data(as_text=True)
    assert 'Gyazo kuyruğu: bekleyen 1, yükleniyor 0, son 24 saatte tamam 0, hata 0' in sayfa


def test_veri_aktarimi_ve_api_yeni_alanlar(ortam):
    a = ortam
    kid = kayit(a, link=GYAZO, link_turu='gyazo', gorsel_kopya='gyazo_kopya/%s.jpg' % KIM, gyazo_durum='tamam')
    c = db.baglan(a['DB'])
    try:
        _, anahtar = aa.olustur(c, 'Test', '*', olusturan='testadmin', yalniz_onayli=False)
    finally:
        c.close()
    cl = panel.app.test_client()
    r = cl.get('/api/v1/kayit/%d' % kid, headers={'Authorization': 'Bearer ' + anahtar})
    d = r.json.get('kayit', r.json)
    assert d['gyazo_durum'] == 'tamam' and d['sunucu_kopyasi'] is True and d['link'] == GYAZO
    assert 'gyazo_kopya' not in r.get_data(as_text=True) and 'gorsel_kopya' not in d
    adlar = [x[0] for x in veri_aktarimi.KAYIT_DOSYA_SUTUNLARI]
    assert adlar[-6:-4] == ['gyazo_durum', 'sunucu_kopyasi'] and 'gorsel_kopya' not in adlar  # 2.6.3: arkasından dört red alanı
    assert 'gyazo_durum' not in [x[0] for x in veri_aktarimi.KAYIT_SUTUNLARI]  # SQL dökümü değişmedi


def test_panelden_kanit_ekle_kopya_tetigi(ortam, monkeypatch):
    from tests.test_panel_kanit_ekle_236 import jeton
    a = ortam
    cagri = []
    monkeypatch.setattr(gyazo_web, 'kopya_tetikle', lambda kid: cagri.append(kid))
    k = istemci()
    r = k.post('/kayit/yeni', data={'csrf': csrf(k), 'jeton': jeton(k), 'proje': 'OF', 'personel': 'P-1', 'link': GYAZO}, headers=XHR)
    assert r.status_code == 200, r.data[:300]
    kid = r.json['id']
    # bağlantıyla gelen kayıt 'tamam' (koordinatör kararı 1); kopya eksikliği 'kopyasiz' süzgeciyle izlenir
    assert cagri == [kid] and sorgu(a, 'SELECT gyazo_durum FROM kayitlar WHERE id=?', kid)[0]['gyazo_durum'] == 'tamam'
    # test istemcisinde gerçek tetik ağ çağrısı yapmaz
    monkeypatch.undo()
    assert gyazo_web.kopya_tetikle(kid) is False


def test_giris_tipi_ve_islem_adlari():
    assert panel.GIRIS_TIPI_ADLARI['gyazo'] == 'Telegram (Gyazo bağlantısı)'
    for ad in ('gyazo_istek', 'gyazo_hatali_isaret', 'gyazo_gorsel_iste'):
        assert ad in panel.ISLEM_ADLARI and ad in panel.DENETIM_ADLARI


def test_ayarlar_telegram_ve_gyazo_grubu():
    from app import ayarlar
    assert 'Telegram ve Gyazo' in ayarlar.GRUPLAR
    beklenen = {'TELEGRAM_KANIT_MODU': 'gorsel', 'TELEGRAM_GYAZO_OTOMATIK': '1', 'GYAZO_KOPYA_OTOMATIK': '1',  # 2.6.1: varsayılan gorsel
                'GYAZO_YUKLEME_DAKIKA': '20', 'GYAZO_INDIRME_DAKIKA': '60', 'GYAZO_HATALI_ESIK': '3', 'TELEGRAM_GYAZO_SONUC_BILDIR': '0'}
    for ad, v in beklenen.items():
        assert ayarlar.SOZLUK[ad].varsayilan == v and ayarlar.SOZLUK[ad].grup == 'Telegram ve Gyazo'
    assert ayarlar.dogrula('TELEGRAM_KANIT_MODU', 'serbest') == 'serbest'
    with pytest.raises(ValueError):
        ayarlar.dogrula('GYAZO_YUKLEME_DAKIKA', '61')


def test_kayit_link_degisince_kopya_bagi_bosalir(ortam):
    from app import kayit_islem
    a = ortam
    kid = kayit(a, link=GYAZO, link_turu='gyazo', gorsel_kopya='gyazo_kopya/%s.jpg' % KIM)
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            r = c.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone()
            kayit_islem.gorsel_link_degistir(c, r, 'https://gyazo.com/' + 'e' * 32, 'gyazo', 'link', 'testadmin')
        r = c.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone()
        assert r['gorsel_kopya'] is None
        den = c.execute("SELECT eski FROM denetim WHERE islem='duzenle' ORDER BY id DESC").fetchone()
        assert 'gyazo_kopya/' in den['eski']
    finally:
        c.close()


# ------------------------------------------------------------------ tarayıcı
@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_gyazo_rozet_ve_eylemler(ortam, tmp_path, monkeypatch):
    from waitress.server import create_server
    a = ortam
    monkeypatch.setenv('GYAZO_TOKEN', 'x')
    hatali = kayit(a, personel='TARAYICI.HATALI', link=GYAZO, link_turu='gyazo', gyazo_durum='hatali', gyazo_deneme=3,
                   gyazo_son_hata='Gece işi: Gyazo\'da görsel yok (404)')
    yuklenecek = kayit(a, personel='TARAYICI.YUKLE', gorsel_dosya=gorsel_dosyasi(a, 'y.png'), gyazo_durum='bekliyor')
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ekran = os.environ.get('KP_EKRAN_KLASOR', '/tmp/kanit-ekran/p260-q')
        Path(ekran).mkdir(parents=True, exist_ok=True)
        ortam_ = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASOR=ekran,
                      HATALI_KAYIT=str(hatali), YUKLE_KAYIT=str(yuklenecek))
        betik = Path(__file__).with_name('v260_q_gyazo_tarayici.js')
        r = subprocess.run(['node', str(betik)], capture_output=True, text=True, timeout=300, env=ortam_, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
    assert sorgu(a, "SELECT COUNT(*) n FROM bot_giden WHERE tur='gorsel_iste'")[0]['n'] == 1
    assert sorgu(a, 'SELECT COUNT(*) n FROM donusum_isleri WHERE record_id=?', yuklenecek)[0]['n'] == 1


# ================================================================== 2.6.0-Q düzeltme turu: inceleme bulgularının gerileme testleri
def test_hatali_isaret_anahtarsiz_korunur_anahtar_kurulunca_yuklenir(ortam, monkeypatch):
    """Bulgu: anahtar yokken "Gyazo linki hatalı" işareti is_ac'ta 'bekliyor'a eziliyor, anahtar kurulunca da hiç yüklenmiyordu.
    Ayrıca is_ac'ın 'anahtar yoksa iş açma' dalını sabitler (mutasyon M19)."""
    a = ortam
    kopya = Path(a['GORSEL_KLASOR']) / 'gyazo_kopya'
    kopya.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (8, 8), (1, 2, 3)).save(kopya / (KIM + '.png'), 'PNG')
    kid = kayit(a, link=GYAZO, link_turu='gyazo', gorsel_kopya='gyazo_kopya/%s.png' % KIM, gyazo_durum='tamam')
    k = istemci()
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    r = post(k, '/kayit/%d/gyazo-hatali' % kid, surum=str(d['surum']))
    assert r.status_code == 200 and r.json['pending'] is False and gyazo_web.ANAHTAR_YOK_TITLE in r.json['mesaj']
    satir = sorgu(a, 'SELECT gyazo_durum,gyazo_son_hata FROM kayitlar WHERE id=?', kid)[0]
    assert satir == {'gyazo_durum': 'hatali', 'gyazo_son_hata': go.ANAHTAR_YOK}     # işaret korunur
    assert sorgu(a, 'SELECT * FROM donusum_isleri') == []                             # anahtar yok: iş açılmaz
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gyazo_rozet']['metin'] == 'Gyazo: Link açılmıyor'
    monkeypatch.setenv('GYAZO_TOKEN', 'x')                                            # sahip anahtarı kurdu, servisler yeniden başladı
    c = db.baglan(a['DB'])
    try:
        assert go.bekleyenleri_yukle(c, panel.COZUCU, kuru=True)['aday'] == 1
        assert go.yukleme_taramasi(c, panel.COZUCU) == 1
        assert go.yukleme_taramasi(c, panel.COZUCU, an=datetime.now() + timedelta(minutes=5)) == 0  # ikinci iş açılmaz
    finally:
        c.close()
    isler = sorgu(a, 'SELECT * FROM donusum_isleri WHERE record_id=?', kid)
    assert len(isler) == 1 and isler[0]['expected_link'] == GYAZO and isler[0]['local_path'].endswith(KIM + '.png')


def test_is_ac_anahtar_yoksa_is_acmaz(ortam):
    """is_ac: anahtar yoksa iş açılmaz; 'bekliyor' kayıt 'bekliyor + anahtar yok', 'hatali' kayıt 'hatali' kalır."""
    a = ortam
    yol = gorsel_dosyasi(a, 'ia.png')
    b = kayit(a, gorsel_dosya='ia.png', gyazo_durum='yok')
    h = kayit(a, gorsel_dosya='ia.png', gyazo_durum='hatali')
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            assert go.is_ac(c, panel.COZUCU, b, 'x', 'panel', yol=yol) == (None, go.ANAHTAR_YOK)
            assert go.is_ac(c, panel.COZUCU, h, 'x', 'panel', yol=yol) == (None, go.ANAHTAR_YOK)
    finally:
        c.close()
    assert sorgu(a, 'SELECT * FROM donusum_isleri') == []
    assert [(r['gyazo_durum'], r['gyazo_son_hata']) for r in sorgu(a, 'SELECT * FROM kayitlar WHERE id IN (?,?) ORDER BY id', b, h)] == \
        [('bekliyor', go.ANAHTAR_YOK), ('hatali', go.ANAHTAR_YOK)]


def test_duzenle_ile_gyazo_baglantisi_tamam_ve_on_dakika(ortam, tmp_path):
    """Bulgu: Düzenle ile eklenen yeni Gyazo bağlantısı (eski kayıt) hemen kalıcı kopyaya bağlanıyordu; durum 'tamam' olmalı."""
    from app import gorsel
    a = ortam
    eski = (datetime.now() - timedelta(days=3)).strftime('%Y-%m-%d %H:%M:%S')
    kid = kayit(a, anahtar='panel:dz1', kaynak='panel', ekleyen_id='panel:testadmin', chat_id=None, tarih=eski, guncelleme=eski,
                surum=1)
    k = istemci()
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    r = k.post('/kayit/%d/duzenle' % kid, data=dict(csrf=csrf(k), surum=d['surum'], personel=d['personel'], link=GYAZO), headers=XHR)
    assert r.status_code == 200 and r.json['degisiklik'] is True, r.json
    satir = sorgu(a, 'SELECT link_turu,gyazo_durum,gyazo_deneme FROM kayitlar WHERE id=?', kid)[0]
    assert satir == {'link_turu': 'gyazo', 'gyazo_durum': 'tamam', 'gyazo_deneme': 0}
    ayar = dict(a, GYAZO_PROXY='1', ONBELLEK=str(tmp_path / 'onb'))
    cz = gorsel.GorselCozucu(ayar, ayar['ONBELLEK'])
    cz._gyazo_getir = lambda url: None
    c = db.baglan(a['DB'])
    try:
        assert cz.kalici_kopyala({'id': kid}, conn=c)['durum'] == 'taze'
    finally:
        c.close()


def test_sunucu_kopyasi_tek_tanim(ortam):
    """Panel JSON, API ve veri aktarımı aynı ölçü: gorsel_dosya ya da gorsel_kopya yazılı."""
    a = ortam
    var = kayit(a, link=GYAZO, link_turu='gyazo', gorsel_kopya='gyazo_kopya/%s.png' % KIM, gyazo_durum='tamam')
    yok = kayit(a, link='https://gyazo.com/' + 'e' * 32, link_turu='gyazo', gyazo_durum='tamam')
    k = istemci()
    assert k.get('/kayit/%d' % var, headers=XHR).json['sunucu_kopyasi'] is True
    assert k.get('/kayit/%d' % yok, headers=XHR).json['sunucu_kopyasi'] is False
    satirlar = {r['id']: r for r in sorgu(a, 'SELECT * FROM kayitlar WHERE id IN (?,?)', var, yok)}
    assert go.sunucu_kopyasi_var(satirlar[var]) and not go.sunucu_kopyasi_var(satirlar[yok])
    filtre = gyazo_web.suzgec_sql('kopyasiz')
    assert [r['id'] for r in sorgu(a, 'SELECT id FROM kayitlar WHERE ' + filtre + ' AND id IN (?,?)', var, yok)] == [yok]
