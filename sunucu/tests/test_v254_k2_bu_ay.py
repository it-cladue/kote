# -*- coding: utf-8 -*-
"""2.5.4 (K2) — Kayıtlar sayfasında varsayılan dönem "Bu ay" (İstanbul takvimi) ve varsayılan sıra "en yeni önce".

Kapsam: varsayılan dönem (ay sınırı, İstanbul gece yarısı / UTC farkı), dönem kodları, 'hepsi', açık tarihler, arama → tüm
tarihler, ?ac= derin bağlantısı dönem dışında da açılır, her sekmede yeni → eski sıra (sirala=eski çalışır), sekme sayaçları,
"Bu ay dışında N onay bekleyen kayıt var" notu, dönem çipi ve "Tümü" bağlantısı, "N etkin" rozeti, sayı taşıyan
bağlantıların donem=hepsi taşıması (ana sayfa, Bekleyen onaylar, bildirimler), Excel (bu görünüm) çıktısının aynı dönemi
izlemesi. Tarayıcı senaryosu tests/v254_k2_tarayici.js (Node + Playwright yoksa atlanır)."""
import io
import json
import os
import re
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import openpyxl
import pytest

from app import db, kullanicilar, panel
from test_web import web, login, csrf  # noqa: F401  (ortak fixture/yardımcılar)
from test_bildirim_popup_233 import _playwright_var

TARAYICI_BETIK = Path(__file__).with_name('v254_k2_tarayici.js')
ROOT = Path(__file__).resolve().parents[1]


def saat(monkeypatch, *yerel):
    """Dönem hesabının 'şimdi'sini sabitler: sunucu yerel saati (canlıda TZ=Europe/Istanbul; kayıt tarihleri de bu saatle yazılır)."""
    an = datetime(*yerel)
    monkeypatch.setattr(panel, '_donem_simdi', lambda: an, raising=False)  # HEAD'de yok: testler eski davranışa karşı da koşabilsin
    return an


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, 'Test-Password-123!'); kullanicilar.guncelle(a, ad, sifre_degistir=0)


def ekle(a, personel, tarih, **cols):
    cols.setdefault('proje', 'OF'); cols.setdefault('anahtar', 'k2:' + personel + ':' + str(time.time_ns()))
    cols.setdefault('kaynak', 'telegram'); cols.setdefault('guncelleme', tarih or '2026-01-01 00:00:00')
    cols.update(personel=personel, tarih=tarih)
    c = db.baglan(a['DB'])
    with db.transaction(c):
        kid = c.execute('INSERT INTO kayitlar(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')', list(cols.values())).lastrowid
        db.degisti(c)
    c.close(); return kid


def sayfa(c, url, **qs):
    r = c.get(url, query_string=qs) if qs else c.get(url)
    assert r.status_code == 200, (url, qs, r.status_code, r.data[:300])
    return r.data.decode()


def sayac(html, durum):
    m = re.search(r'id="sayac-%s">(\d+)<' % durum, html)
    assert m, durum
    return int(m.group(1))


def satir(personel):
    return 'class="k-personel" title="%s"' % personel


def var(html, personel):
    return satir(personel) in html


def donem_cipi(html):
    m = re.search(r'<span class="donem-cip[^"]*" id="donem-cip"[^>]*>(.*?)</span>', html, re.S)
    assert m, 'dönem çipi yok'
    return m.group(1)


def sorgu(url):
    return {k: v[0] for k, v in parse_qs(urlparse(url.replace('&amp;', '&')).query).items()}


@pytest.fixture
def kasim(web, monkeypatch):
    """15 Kasım 2026 12:00 İstanbul; ekim, kasım ve tarihsiz kayıtlar."""
    c, a = web
    saat(monkeypatch, 2026, 11, 15, 12, 0)
    ids = dict(
        eki31=ekle(a, 'EKI31', '2026-10-31 23:59:00'),
        kas01=ekle(a, 'KAS01', '2026-11-01 00:05:00'),
        kas10=ekle(a, 'KAS10', '2026-11-10 10:00:00', kt=1, kt_kim='testadmin', kt_zaman='2026-11-10 11:00:00'),
        kas14=ekle(a, 'KAS14', '2026-11-14 09:00:00', silindi=1),
        kas15=ekle(a, 'KAS15', '2026-11-15 11:00:00'),
        tarihsiz=ekle(a, 'TARIHSIZ', None),
        eyl01=ekle(a, 'EYL01', '2026-09-01 08:00:00'),
    )
    login(c)
    return c, a, ids


# =============================================================== 1. varsayılan dönem
def test_varsayilan_donem_bu_ay_istanbul(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/kayitlar', durum='hepsi', gorunum='tablo')
    for p in ('KAS01', 'KAS10', 'KAS14', 'KAS15'):
        assert var(html, p), p
    for p in ('EKI31', 'EYL01', 'TARIHSIZ'):
        assert not var(html, p), p
    cip = donem_cipi(html)
    assert 'Bu ay' in cip and '1–15 Kasım' in cip, cip
    # Tümü bağlantısı tek tıkla tüm tarihlere gider; sekme ve diğer süzgeçler korunur.
    tumu = re.search(r'<a [^>]*id="donem-tumu"[^>]*href="([^"]+)"|<a [^>]*href="([^"]+)"[^>]*id="donem-tumu"', html)
    assert tumu, 'Tümü bağlantısı yok'
    q = sorgu(tumu.group(1) or tumu.group(2))
    assert q.get('donem') == 'hepsi' and q.get('durum') == 'hepsi' and 'tarih1' not in q
    hepsi = sayfa(c, '/kayitlar', durum='hepsi', donem='hepsi', gorunum='tablo')
    for p in ('EKI31', 'EYL01', 'TARIHSIZ', 'KAS15'):
        assert var(hepsi, p), p
    assert 'Tüm tarihler' in donem_cipi(hepsi)


def test_ay_siniri_ve_istanbul_gece_yarisi(web, monkeypatch):
    c, a = web
    kasim30 = ekle(a, 'KAS30GECE', '2026-11-30 22:00:00')
    aralik1 = ekle(a, 'ARA01', '2026-12-01 00:10:00')
    ekim31 = ekle(a, 'EKI31SON', '2026-10-31 23:30:00')
    login(c)
    # 1 Aralık 00:30 İstanbul (UTC'ye göre hâlâ 30 Kasım 21:30) → "Bu ay" aralık ayı; 30 Kasım 22:00 kaydı dışarıda.
    saat(monkeypatch, 2026, 12, 1, 0, 30)
    html = sayfa(c, '/kayitlar', durum='hepsi')
    assert var(html, 'ARA01') and not var(html, 'KAS30GECE') and not var(html, 'EKI31SON')
    assert '1 Aralık' in donem_cipi(html)
    # 30 Kasım 23:59 İstanbul → hâlâ kasım.
    saat(monkeypatch, 2026, 11, 30, 23, 59)
    html = sayfa(c, '/kayitlar', durum='hepsi')
    assert var(html, 'KAS30GECE') and not var(html, 'ARA01') and not var(html, 'EKI31SON')
    assert '1–30 Kasım' in donem_cipi(html)
    # 31 Ekim 23:59 İstanbul → ekim.
    saat(monkeypatch, 2026, 10, 31, 23, 59)
    html = sayfa(c, '/kayitlar', durum='hepsi')
    assert var(html, 'EKI31SON') and not var(html, 'KAS30GECE')
    assert '1–31 Ekim' in donem_cipi(html)
    assert {kasim30, aralik1, ekim31}
    # Takvim sunucu saatinden alınır; canlı sunucu İstanbul saatindedir (UTC'de çalışsaydı gece yarısı 3 saat kayardı).
    assert 'TZ=Europe/Istanbul' in (ROOT / 'Dockerfile').read_text(encoding='utf-8')
    assert (ROOT / 'compose.yaml').read_text(encoding='utf-8').count('TZ: Europe/Istanbul') >= 2
    assert '_donem_simdi' in Path(panel.__file__).read_text(encoding='utf-8')


def test_donem_kodlari(web, monkeypatch):
    c, a = web
    # Çarşamba 18 Kasım 2026, 10:00 İstanbul. Bu hafta 16–18, geçen hafta 9–15, geçen ay ekim.
    saat(monkeypatch, 2026, 11, 18, 10, 0)
    for ad, tarih in (('BUGUN', '2026-11-18 08:00:00'), ('PZT', '2026-11-16 08:00:00'), ('GHAFTA', '2026-11-12 08:00:00'),
                      ('AYBASI', '2026-11-02 08:00:00'), ('GECENAY', '2026-10-05 08:00:00'), ('ESKI', '2025-06-01 08:00:00')):
        ekle(a, ad, tarih)
    login(c)
    beklenen = {
        'bugun': {'BUGUN'}, 'bu_hafta': {'BUGUN', 'PZT'}, 'gecen_hafta': {'GHAFTA'},
        'bu_ay': {'BUGUN', 'PZT', 'GHAFTA', 'AYBASI'}, 'gecen_ay': {'GECENAY'},
        'hepsi': {'BUGUN', 'PZT', 'GHAFTA', 'AYBASI', 'GECENAY', 'ESKI'},
    }
    tum = set().union(*beklenen.values())
    adlar = dict(panel.HIZLI_DONEMLER, hepsi='Tüm tarihler')
    for kod, gorunen in beklenen.items():
        html = sayfa(c, '/kayitlar', durum='hepsi', donem=kod)
        assert {p for p in tum if var(html, p)} == gorunen, kod
        assert sayac(html, 'hepsi') == len(gorunen), kod
        assert adlar[kod] in donem_cipi(html), kod
        # Hızlı düğmelerinden etkin olan işaretli (sunucu işaretler; tarayıcı saatine bakılmaz).
        if kod != 'hepsi':
            assert re.search(r'aria-pressed="true"[^>]*data-donem="%s"' % kod, html), kod
    # Geçersiz kod varsayılana döner.
    html = sayfa(c, '/kayitlar', durum='hepsi', donem='yarin')
    assert {p for p in tum if var(html, p)} == beklenen['bu_ay']


def test_acik_tarihler_ve_tarihsiz(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/kayitlar', durum='hepsi', tarih1='2026-10-01', tarih2='2026-10-31')
    assert var(html, 'EKI31') and not var(html, 'KAS01')
    # Tarihler bir hızlı döneme denk gelirse o adla gösterilir (geçen ay).
    cip = donem_cipi(html)
    assert 'Geçen ay' in cip and '1–31 Ekim' in cip, cip
    html = sayfa(c, '/kayitlar', durum='hepsi', tarih1='2026-10-02', tarih2='2026-11-03')
    assert var(html, 'EKI31') and var(html, 'KAS01') and not var(html, 'KAS10')
    cip = donem_cipi(html)
    assert 'Özel aralık' in cip and '2 Ekim – 3 Kasım' in cip, cip
    # Yalnız başlangıç: o günden bugüne değil, o günden sonrası (bitiş yok).
    html = sayfa(c, '/kayitlar', durum='hepsi', tarih1='2026-11-10')
    assert var(html, 'KAS15') and var(html, 'KAS10') and not var(html, 'KAS01')
    # Tarihsiz: yalnız tarihsiz kayıtlar; varsayılan ay eklenmez.
    html = sayfa(c, '/kayitlar', durum='hepsi', tarihsiz='1')
    assert var(html, 'TARIHSIZ') and not var(html, 'KAS15')
    assert 'Yalnız tarihsiz' in donem_cipi(html)
    # Bozuk tarih yine 400; ters tarih yine düzeltilir.
    assert c.get('/kayitlar?durum=hepsi&tarih1=bozuk').status_code == 400
    r = c.get('/kayitlar?durum=hepsi&tarih1=2026-10-31&tarih2=2026-10-01')
    assert r.status_code == 200 and 'yer değiştirildi' in r.data.decode() and var(r.data.decode(), 'EKI31')
    # Tarihler, dönem kodundan önce gelir (Hızlı düğmesi ya da elle girilen tarih).
    html = sayfa(c, '/kayitlar', durum='hepsi', donem='bu_ay', tarih1='2026-09-01', tarih2='2026-09-30')
    assert var(html, 'EYL01') and not var(html, 'KAS15')


def test_arama_tum_tarihlerde(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/kayitlar', durum='hepsi', q='EYL01')
    assert var(html, 'EYL01')
    cip = donem_cipi(html)
    assert 'Tüm tarihler' in cip and 'arama' in cip, cip
    # Aramada dönem açıkça seçilirse ona uyulur.
    html = sayfa(c, '/kayitlar', durum='hepsi', q='EYL01', donem='bu_ay')
    assert not var(html, 'EYL01')
    html = sayfa(c, '/kayitlar', durum='hepsi', q='KAS', donem='bu_ay')
    assert var(html, 'KAS15') and not var(html, 'EYL01')


def test_ac_derin_baglantisi_donem_disinda_acilir(kasim):
    c, a, ids = kasim
    eski = ids['eyl01']
    html = sayfa(c, '/kayitlar', durum='hepsi', proje='OF', ac=str(eski))
    assert 'data-acik="%d"' % eski in html
    # Liste bu ayı gösterir; pencere kaydı listeden bağımsız getirir (/kayit/<id>).
    assert not var(html, 'EYL01')
    r = c.get('/kayit/%d' % eski)
    assert r.status_code == 200 and r.json['personel'] == 'EYL01'
    # Bildirim hedefi (kayda bağlı satır) ?ac= taşır; kayıt dönem dışında olsa da pencere açılır.
    with panel.app.test_request_context():
        url = panel._bildirim_hedef({'proje': 'OF', 'kayit_id': eski, 'olay': 'yeni:1'})
    assert sorgu(url).get('ac') == str(eski)
    assert 'data-acik="%d"' % eski in sayfa(c, url.replace('&amp;', '&'))


# =============================================================== 2. sıralama
def test_varsayilan_sira_her_sekmede_yeni(web, monkeypatch):
    c, a = web
    saat(monkeypatch, 2026, 11, 15, 12, 0)
    ekle(a, 'BEKESKI', '2026-11-02 08:00:00'); ekle(a, 'BEKYENI', '2026-11-12 08:00:00')
    ekle(a, 'ONAYESKI', '2026-11-03 08:00:00', kt=1); ekle(a, 'ONAYYENI', '2026-11-13 08:00:00', kt=1)
    ekle(a, 'SILESKI', '2026-11-04 08:00:00', silindi=1); ekle(a, 'SILYENI', '2026-11-14 08:00:00', silindi=1)
    login(c)
    for durum, (eski, yeni) in (('bekleyen', ('BEKESKI', 'BEKYENI')), ('onayli', ('ONAYESKI', 'ONAYYENI')),
                                ('silinen', ('SILESKI', 'SILYENI')), ('hepsi', ('BEKESKI', 'SILYENI'))):
        html = sayfa(c, '/kayitlar', durum=durum)
        assert html.index(satir(yeni)) < html.index(satir(eski)), durum
        assert 'data-sirala="yeni"' in html, durum
        assert re.search(r'<option [^>]*selected>En yeni önce \(varsayılan\)</option>', html), durum
        assert 'En eski önce (varsayılan)' not in html, durum
        html = sayfa(c, '/kayitlar', durum=durum, sirala='eski')
        assert html.index(satir(eski)) < html.index(satir(yeni)), durum
        assert 'data-sirala="eski"' in html
    assert panel._siralama({}, 'bekleyen') == 'yeni'


# =============================================================== 3. sayaçlar, not, çip, rozet
def test_sekme_sayaclari_donemi_izler(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/kayitlar')
    assert (sayac(html, 'bekleyen'), sayac(html, 'onayli'), sayac(html, 'silinen'), sayac(html, 'hepsi')) == (2, 1, 1, 4)
    html = sayfa(c, '/kayitlar', donem='hepsi')
    assert (sayac(html, 'bekleyen'), sayac(html, 'onayli'), sayac(html, 'silinen'), sayac(html, 'hepsi')) == (5, 1, 1, 7)
    # Sekme bağlantıları dönemi korur.
    html = sayfa(c, '/kayitlar', donem='gecen_ay')
    for m in re.finditer(r'<a class="sekme[^"]*" href="([^"]+)"', html):
        assert sorgu(m.group(1)).get('donem') == 'gecen_ay'


def test_donem_disi_bekleyen_notu(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/kayitlar')  # Onay bekleyen sekmesi
    m = re.search(r'<p [^>]*id="donem-disi-bekleyen"[^>]*>(.*?)</p>', html, re.S)
    assert m, 'not yok'
    metin = re.sub(r'<[^>]+>', '', m.group(1))
    # EKI31, EYL01 ve tarihsiz kayıt bu ayın dışında bekliyor.
    assert 'Bu ay dışında 3 onay bekleyen kayıt var' in metin and 'Tümünü göster' in metin, metin
    link = re.search(r'href="([^"]+)"', m.group(1)).group(1)
    q = sorgu(link)
    assert q.get('donem') == 'hepsi' and q.get('durum', 'bekleyen') == 'bekleyen'
    hedef = sayfa(c, link.replace('&amp;', '&'))
    assert sayac(hedef, 'bekleyen') == 2 + 3
    # Tüm tarihlerde ve dönem dışında bekleyen yokken not çıkmaz; diğer sekmelerde de çıkmaz.
    assert 'id="donem-disi-bekleyen"' not in sayfa(c, '/kayitlar', donem='hepsi')
    assert 'id="donem-disi-bekleyen"' not in sayfa(c, '/kayitlar', durum='onayli')
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE kayitlar SET kt=1 WHERE personel IN ('EKI31','EYL01','TARIHSIZ')")
    con.close()
    assert 'id="donem-disi-bekleyen"' not in sayfa(c, '/kayitlar')
    # Başka dönem seçiliyken metin "Seçili dönem" der.
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE kayitlar SET kt=0 WHERE personel='EYL01'")
    con.close()
    html = sayfa(c, '/kayitlar', donem='bugun')
    assert 'Seçili dönem dışında' in re.sub(r'<[^>]+>', '', html)


def test_etkin_rozeti_ve_temizle(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/kayitlar')
    assert re.search(r'data-etkin="0"', html) and '(1 etkin)' not in html
    assert 'id="donem-cip"' in html
    # Açıkça "bu ay" seçmek de varsayılandır: etkin sayılmaz.
    assert 'data-etkin="0"' in sayfa(c, '/kayitlar', donem='bu_ay')
    for qs in (dict(donem='hepsi'), dict(donem='gecen_ay'), dict(tarih1='2026-11-02', tarih2='2026-11-05')):
        html = sayfa(c, '/kayitlar', **qs)
        assert 'data-etkin="1"' in html and '(1 etkin)' in html, qs
        temizle = re.search(r'<a class="btn" href="([^"]+)">Temizle</a>', html)
        assert temizle, qs
        q = sorgu(temizle.group(1))
        assert not {'donem', 'tarih1', 'tarih2'} & set(q), q
        assert donem_cipi(sayfa(c, temizle.group(1).replace('&amp;', '&'))).count('Bu ay')
    # Arama → tüm tarihler, dönem ayrıca sayılmaz.
    assert 'data-etkin="1"' in sayfa(c, '/kayitlar', q='KAS')


# =============================================================== 4. bağlantılar
def test_ana_sayfa_baglantilari_donem_hepsi(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/')
    # Proje kartlarındaki sayılar tüm zamanı sayar: bağlantılar donem=hepsi taşır.
    kart = [m.group(1).replace('&amp;', '&') for m in re.finditer(r'<a class="(?:sayi-btn [a-z]+|metin-baglanti)" href="(/kayitlar\?[^"]*)"', html)]
    assert len(kart) >= 4, kart
    for link in kart:
        assert sorgu(link).get('donem') == 'hepsi', link
    tum = re.search(r'<a class="btn" href="(/kayitlar\?[^"]*)">Tüm kayıtlar</a>', html).group(1)
    assert sorgu(tum).get('donem') == 'hepsi'
    # Proje kartı sayıları açılan listeyle aynı: OF kartında bekleyen 5 (tüm zaman).
    bek = [l for l in kart if sorgu(l).get('durum') == 'bekleyen' and sorgu(l).get('proje') == 'OF']
    assert bek and sayac(sayfa(c, bek[0]), 'bekleyen') == 5
    assert re.search(r'data-sayac="OF:bekleyen">5<', html)
    # "Bugün eklenen" bugünün tarihlerini, "Bugün onaylanan" onay zamanına göre bugünü açar.
    q = sorgu(re.search(r'<a class="kpi bugun" href="([^"]+)"', html).group(1))
    assert q.get('tarih1') and q.get('tarih1') == q.get('tarih2')
    q = sorgu(re.search(r'<a class="kpi onay" href="([^"]+)"', html).group(1))
    assert q.get('tarih_alani') == 'onay' and q.get('tarih1') and q.get('tarih1') == q.get('tarih2') and q.get('durum') == 'onayli'
    # Menüdeki Kayıtlar bağlantısı varsayılanı kullanır (parametresiz).
    assert re.search(r'<a href="/kayitlar" class="[^"]*"[^>]*>Kayıtlar</a>', html)


def test_personel_karti_baglantisi_tum_zamanda_donem_hepsi(kasim):
    c, a, ids = kasim
    with panel.app.test_request_context():
        url = panel._personel_ozet_kayit_url(dict(durum='hepsi', donem='hepsi', tarih1='', tarih2='', grup='personel'))
        assert sorgu(url).get('donem') == 'hepsi'
        url = panel._personel_ozet_kayit_url(dict(durum='hepsi', donem='ay', tarih1='2026-11-01', tarih2='2026-11-15', grup='personel'))
        q = sorgu(url)
        assert q.get('tarih1') == '2026-11-01' and 'donem' not in q
    html = sayfa(c, '/', donem='hepsi')
    for m in re.finditer(r'href="(/kayitlar\?[^"]*silinmemis=1[^"]*)"', html):
        assert sorgu(m.group(1)).get('donem') == 'hepsi', m.group(1)


def test_bekleyen_ve_bildirim_baglantilari(kasim):
    c, a, ids = kasim
    with panel.app.test_request_context():
        # Bildirim özet satırları ("N gündür bekleyen", 2 saat toplu bildirimi) tüm zamanı açar.
        for row in ({'proje': 'OF', 'olay': 'hatirlatma:OF:1', 'ozet': 1}, {'proje': 'OF', 'olay': 'hatirlatma-saat-ozet:OF'}):
            url = panel._bildirim_hedef(row)
            # Koşulsuz: ya Bekleyen onaylar sayfası (kendi sırası, dönem yok) ya da tüm tarihleri açan Kayıtlar listesi.
            assert url.startswith('/bekleyen') or (url.startswith('/kayitlar') and sorgu(url).get('donem') == 'hepsi'), url
        assert panel._bildirim_hedef({'proje': 'OF', 'olay': 'hatirlatma:OF:1', 'ozet': 1}).startswith('/kayitlar')
        url = panel._bildirim_hedef({'proje': 'OF', 'olay': 'hatirlatma:OF:2', 'ozet': 1})
        assert url.startswith('/kayitlar') and sorgu(url).get('donem') == 'hepsi' and sorgu(url).get('durum') == 'bekleyen'
    sablonlar = Path(panel.__file__).parent / 'templates'
    for ad, parca in (('bekleyen.html', "url_for('kayitlar', proje=grp.proje, durum='bekleyen', bant=bant.kod, donem='hepsi')"),
                      ('bot.html', "url_for('kayitlar',proje=p.proje,durum='hepsi',donem='hepsi')"),
                      ('kategori_temizligi.html', "url_for('kayitlar', durum='hepsi', donem='hepsi', kategori_yazim=grp.gorunen, silinmemis='1')")):
        assert parca in (sablonlar / ad).read_text(encoding='utf-8'), ad
    # Bekleyen onaylar sayfası: "Hepsini Kayıtlar'da aç" bağlantıları donem=hepsi taşır (sayfa en eski kayıtları gösterir).
    html = sayfa(c, '/bekleyen')
    for m in re.finditer(r'href="(/kayitlar\?[^"]*)"', html):
        q = sorgu(m.group(1))
        assert 'ac' in q or q.get('donem') == 'hepsi', m.group(1)
    # Bildirimler sayfası: kayda bağlı satır kaydı açar (ac), diğerleri donem=hepsi taşır.
    con = db.baglan(a['DB'])
    with db.transaction(con):
        db.bildirim_uret(con, ids['eyl01'])
    con.close()
    html = sayfa(c, '/bildirimler')
    hedefler = [m.group(1) for m in re.finditer(r'(?:href|data-bildirim-hedef)="(/kayitlar\?[^"]*)"', html)]
    assert hedefler
    for h in hedefler:
        q = sorgu(h)
        assert 'ac' in q or q.get('donem') == 'hepsi', h


# =============================================================== 5. Excel (bu görünüm)
def test_excel_bu_gorunum_donemi_izler(kasim):
    c, a, ids = kasim
    html = sayfa(c, '/kayitlar', durum='hepsi')
    m = re.search(r'<a class="btn" href="([^"]+)"[^>]*>Excel \(bu görünüm\)', html)
    assert m
    url = m.group(1).replace('&amp;', '&')
    assert sorgu(url).get('donem') == 'bu_ay'
    r = c.get(url)
    assert r.status_code == 200
    ad = r.headers['Content-Disposition']
    assert '2026-11-01_2026-11-15' in ad, ad
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    personeller = {row[3] for row in wb['Kayıtlar'].iter_rows(min_row=2, values_only=True)}
    assert personeller == {'KAS01', 'KAS10', 'KAS14', 'KAS15'}, personeller
    bilgi = {row[0]: row[1] for row in wb['Bilgi'].iter_rows(values_only=True)}
    assert 'Bu ay' in str(bilgi.get('Tarih aralığı')) and '01.11.2026' in str(bilgi.get('Tarih aralığı')), bilgi
    # Dönem parametresi olmadan da (eski "bu görünüm" bağlantısı) Kayıtlar kapsamı varsayılan ayı uygular.
    r = c.get('/disa-aktar.xlsx', query_string={'kapsam': 'kayitlar', 'durum': 'hepsi'})
    assert '2026-11-01_2026-11-15' in r.headers['Content-Disposition']
    # Tüm tarihler.
    r = c.get('/disa-aktar.xlsx', query_string={'kapsam': 'kayitlar', 'durum': 'hepsi', 'donem': 'hepsi'})
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    assert wb['Kayıtlar'].max_row - 1 == 7
    # Çıktı sayfası (kapsam yok) değişmedi: tarih verilmezse tüm tarihler.
    r = c.get('/disa-aktar.xlsx', query_string={'durum': 'hepsi'})
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    assert wb['Kayıtlar'].max_row - 1 == 7
    html = c.get('/disa-aktar').get_data(as_text=True)
    # 2.6.0-S2 (devir): Çıktı formu da Kayıtlar ve Rapor gibi "Bu ay" ile açılır (eskiden son 30 gün).
    assert 'name="tarih1" value="2026-11-01"' in html and 'name="tarih2" value="2026-11-15"' in html and 'data-aktif="bu_ay"' in html


# =============================================================== 5b. inceleme düzeltmeleri (2.5.4 K2 düzeltme turu)
def bilgi_notu(html):
    m = re.search(r'<p [^>]*id="donem-disi-bekleyen"[^>]*>(.*?)</p>', html, re.S)
    return re.sub(r'<[^>]+>', '', m.group(1)) if m else None


def test_onay_olcutu_varsayilan_ayda_bekleyeni_bosaltmaz(web, monkeypatch):
    """Tarih ölçütü 'Onay zamanı' + varsayılan ay: onay bekleyenlerin onay zamanı yoktur; varsayılan ay onlara eklenme tarihiyle
    uygulanır (önceden sekme boşalıyor ve "Bu ay dışında N" notu bu ayın kayıtlarını da sayıyordu). Onaylı sekmesi onay zamanına göre."""
    c, a = web
    saat(monkeypatch, 2026, 12, 1, 0, 30)
    ekle(a, 'YENIBEK', '2026-12-01 00:10:00')
    ekle(a, 'ESKIBEK', '2026-11-30 22:00:00')
    ekle(a, 'TARIHSIZBEK', None)
    ekle(a, 'ONAYARALIK', '2026-11-20 10:00:00', kt=1, kt_kim='testadmin', kt_zaman='2026-12-01 00:20:00')
    ekle(a, 'ONAYKASIM', '2026-12-01 00:05:00', kt=1, kt_kim='testadmin', kt_zaman='2026-11-30 23:00:00')
    ekle(a, 'SILAR', '2026-12-01 00:15:00', silindi=1)
    login(c)
    html = sayfa(c, '/kayitlar', durum='bekleyen', tarih_alani='onay')
    assert var(html, 'YENIBEK') and not var(html, 'ESKIBEK'), 'bu ay eklenen onay bekleyen listelenmeli'
    assert sayac(html, 'bekleyen') == 1
    assert bilgi_notu(html) is not None and 'Bu ay dışında 2 onay bekleyen kayıt var' in bilgi_notu(html), bilgi_notu(html)
    cip = donem_cipi(html)
    assert 'onay zamanına göre' not in cip and 'eklenme tarihine göre' in cip, cip
    # Onay bekleyen sekmesinde onay ölçütü sonucu değiştirmez: etkin sayılmaz.
    assert 'data-etkin="0"' in html
    # Onaylı sekmesi: ölçüt onay zamanı (bu ay onaylanan); sayaçlar sekmelerin gösterdiğiyle aynı.
    html = sayfa(c, '/kayitlar', durum='onayli', tarih_alani='onay')
    assert var(html, 'ONAYARALIK') and not var(html, 'ONAYKASIM')
    assert sayac(html, 'onayli') == 1 and sayac(html, 'bekleyen') == 1 and sayac(html, 'silinen') == 1
    assert 'onay zamanına göre' in donem_cipi(html)
    assert 'data-etkin="1"' in html and '>Temizle</a>' in html
    # Silinen sekmesi: eklenme tarihi (bu ay silinen kayıt görünür).
    html = sayfa(c, '/kayitlar', durum='silinen', tarih_alani='onay')
    assert var(html, 'SILAR')
    # Açık tarihlerle eski davranış sürer (onay zamanına göre yalnız onaylılar).
    html = sayfa(c, '/kayitlar', durum='bekleyen', tarih_alani='onay', tarih1='2026-12-01', tarih2='2026-12-01')
    assert sayac(html, 'bekleyen') == 0


def test_hizli_donem_ayin_ilk_gunu_ve_pazartesi(web, monkeypatch):
    """Aynı aralığa düşen dönemlerde en dar olanın adı gösterilir (1'inde "Bugün" "Bu ay" görünmez); gizli 'donem' alanı
    tıklanan düğmenin kodunu taşır; kullanıcının girdiği tarihler varsayılan aya eşit olsa da etkin süzgeç sayılır."""
    c, a = web
    saat(monkeypatch, 2026, 12, 1, 9, 0)  # salı, ayın 1'i
    ekle(a, 'ARALIK1', '2026-12-01 08:00:00')
    login(c)
    html = sayfa(c, '/kayitlar', durum='hepsi', tarih1='2026-12-01', tarih2='2026-12-01')
    assert 'Bugün · 1 Aralık' in donem_cipi(html), donem_cipi(html)
    assert 'data-etkin="1"' in html and '>Temizle</a>' in html
    # Ana sayfa "Bugün eklenen" bağlantısı da (tarih1=tarih2=bugün) 1'inde "Bugün" der.
    html = sayfa(c, '/kayitlar', durum='hepsi', donem='bu_ay', tarih1='2026-12-01', tarih2='2026-12-01')
    assert 'Bu ay · 1 Aralık' in donem_cipi(html) and 'id="filtre-donem" value="bu_ay"' in html
    saat(monkeypatch, 2026, 11, 30, 10, 0)  # pazartesi
    html = sayfa(c, '/kayitlar', durum='hepsi', tarih1='2026-11-30', tarih2='2026-11-30')
    assert 'Bugün · 30 Kasım' in donem_cipi(html)
    html = sayfa(c, '/kayitlar', durum='hepsi', donem='bu_hafta', tarih1='2026-11-30', tarih2='2026-11-30')
    assert 'Bu hafta · 30 Kasım' in donem_cipi(html), donem_cipi(html)
    assert 'id="filtre-donem" value="bu_hafta"' in html
    basili = re.findall(r'aria-pressed="true"[^>]*data-donem="(\w+)"', html)
    assert basili == ['bu_hafta'], basili
    # Tarihleri bu ayın aralığına elle yazmak da etkin süzgeçtir (Temizle görünür); tarihsiz varsayılan sayılmaz.
    html = sayfa(c, '/kayitlar', durum='hepsi', tarih1='2026-11-01', tarih2='2026-11-30')
    assert 'data-etkin="1"' in html and 'Bu ay · 1–30 Kasım' in donem_cipi(html)
    assert 'data-etkin="0"' in sayfa(c, '/kayitlar', durum='hepsi')


def test_bos_liste_donemi_soyler(web, monkeypatch):
    """Ayın 1'inde liste boşsa boş durum yazısı dönemi söyler ve tüm tarihlere tek tık bağlantı verir (üç görünümde de)."""
    c, a = web
    saat(monkeypatch, 2026, 12, 1, 9, 0)
    ekle(a, 'KASIM20', '2026-11-20 10:00:00', kt=1, kt_kim='testadmin', kt_zaman='2026-11-20 11:00:00')
    login(c)
    for gorunum in ('tablo', 'kart', 'galeri'):
        for durum in ('onayli', 'hepsi', 'silinen'):
            html = sayfa(c, '/kayitlar', durum=durum, gorunum=gorunum)
            m = re.search(r'id="bos-donem"[^>]*>(.*?)</span>', html, re.S)
            assert m, (gorunum, durum)
            metin = re.sub(r'<[^>]+>', '', m.group(1))
            assert 'Bu ay · 1 Aralık' in metin and 'Tüm tarihleri göster' in metin, metin
            q = sorgu(re.search(r'href="([^"]+)"', m.group(1)).group(1))
            assert q.get('donem') == 'hepsi' and q.get('durum') == durum and q.get('gorunum') == gorunum, q
    # Tüm tarihlerde boşsa bu yazı çıkmaz.
    assert 'id="bos-donem"' not in sayfa(c, '/kayitlar', durum='silinen', donem='hepsi')


# =============================================================== 6. tarayıcı
@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_bu_ay(kasim, tmp_path):
    from waitress.server import create_server
    c, a, ids = kasim
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=4)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, KAYITLAR=json.dumps(ids))
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-4000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-5000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_hizli_pazartesi(kasim, tmp_path, monkeypatch):
    """Düzeltme turu: pazartesi "Bu hafta" = "Bugün"; tıklanan düğme çipte ve işarette, girilen tarihler etkin süzgeç."""
    from waitress.server import create_server
    c, a, ids = kasim
    saat(monkeypatch, 2026, 11, 2, 10, 0)
    ekle(a, 'PZT02', '2026-11-02 09:00:00')
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=4)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, KAYITLAR=json.dumps(ids), SENARYO='pazartesi')
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-4000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-5000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass


# =============================================================== 5c. son kontrol düzeltmeleri (koordinatör)
def test_yalniz_goruntulenen_bekleyen_notu_sekme_kuralina_uyar(web, monkeypatch):
    """Varsayılan ay + 'Onay zamanı' ölçütünde "N kayıt yalnız görüntüleyebildiğiniz projelerde" notu da eklenme tarihine
    göre sayar (önceden onay zamanına göre süzüp bekleyenleri hiç saymıyordu)."""
    c, a = web
    saat(monkeypatch, 2026, 12, 1, 0, 30)
    hesap(a, 'karma', 'OF:oku,kt;PA:oku')
    ekle(a, 'PABEK', '2026-12-01 00:10:00', proje='PA')
    ekle(a, 'PAESKI', '2026-11-20 00:10:00', proje='PA')
    ekle(a, 'OFBEK', '2026-12-01 00:12:00')
    login(c, 'karma')
    html = sayfa(c, '/kayitlar', durum='bekleyen', tarih_alani='onay')
    assert sayac(html, 'bekleyen') == 1 and var(html, 'OFBEK')
    assert 'id="bekleyen-disi-not"' in html and '+1 onay bekleyen daha: PA (yalnız görüntüleme)' in html, re.findall(r'bekleyen-disi[^<]*', html)[:3]
    # Ölçütsüz varsayılan ay da aynı sayıyı verir; tüm tarihlerde PA'nın iki bekleyeni sayılır.
    html = sayfa(c, '/kayitlar', durum='bekleyen')
    assert '+1 onay bekleyen daha: PA (yalnız görüntüleme)' in html
    html = sayfa(c, '/kayitlar', durum='bekleyen', donem='hepsi')
    assert '+2 onay bekleyen daha: PA (yalnız görüntüleme)' in html


def test_excel_bu_gorunum_sekmenin_durumunu_tasir(kasim):
    """"Excel (bu görünüm)" açık sekmenin durumunu da taşır: Onay bekleyen sekmesinden alınan dosyada yalnız bekleyenler olur
    (önceden bağlantı durum taşımıyor, çıktı varsayılan 'hepsi' ile onaylı ve silinenleri de içeriyordu)."""
    c, a, ids = kasim
    beklenen = {'bekleyen': {'KAS01', 'KAS15'}, 'onayli': {'KAS10'}, 'silinen': {'KAS14'}, 'hepsi': {'KAS01', 'KAS10', 'KAS14', 'KAS15'}}
    for durum, kisiler in beklenen.items():
        html = sayfa(c, '/kayitlar', durum=durum) if durum != 'bekleyen' else sayfa(c, '/kayitlar')  # varsayılan sekme bekleyen
        m = re.search(r'<a class="btn" href="([^"]+)"[^>]*>Excel \(bu görünüm\)', html)
        assert m, durum
        url = m.group(1).replace('&amp;', '&')
        assert sorgu(url).get('durum') == durum and sorgu(url).get('donem') == 'bu_ay', (durum, url)
        r = c.get(url)
        assert r.status_code == 200, durum
        wb = openpyxl.load_workbook(io.BytesIO(r.data))
        personeller = {row[3] for row in wb['Kayıtlar'].iter_rows(min_row=2, values_only=True)}
        assert personeller == kisiler, (durum, personeller)
        assert len(personeller) == sayac(html, durum), durum
