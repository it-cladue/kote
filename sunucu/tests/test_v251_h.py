# -*- coding: utf-8 -*-
"""2.5.1 (H) — "Manuel kayıt" başlığı: katalogda olmayan kategori yazımları panelde tek başlık altında gösterilir, veritabanındaki
metin değişmez. Yardımcı eşleme (ad, kod, harf/boşluk, boş, pasif kategori), Kayıtlar süzgeci/satırları/penceresi/Excel'i,
personel raporu (sütun, süzgeç, Durumlar, Excel), ana sayfa kutuları, Bekleyen onaylar (süzgeç ve gizli sayılar), API alanı,
veri aktarımı sütunu, Kategori temizliği notu ve Playwright ekran görüntüleri (Node + Playwright yoksa tarayıcı testi atlanır)."""
import csv
import html as _html
import io
import json
import os
import re
import subprocess
import threading
import time
import zipfile
from pathlib import Path

import openpyxl
import pytest

from app import api, api_anahtarlari as aa, bekleyen, db, katalog, kategori_baslik as kb, panel, personel_ozeti as po
from app import veri_aktarimi as va
from tests.test_web import web, login, sahip_web  # noqa: F401
from tests.test_personel_ozet_234 import _playwright_var

ROOT = Path(__file__).resolve().parents[1]
EKRAN_KLASOR = '/tmp/kanit-ekran/p251-H'
M = kb.MANUEL

# (proje, kategori, kategori_code, personel, kt, silindi, beklenen başlık)
TOHUM = [
    ('OF', 'BTAGSZ', None, 'ali', 1, 0, 'btagsz'), ('OF', 'BTAGSZ', None, 'ali', 0, 0, 'btagsz'), ('OF', 'BTAGSZ', None, 'veli', 1, 0, 'btagsz'),
    ('OF', 'btagsz', 'btagsz', 'veli', 0, 0, 'btagsz'), ('OF', 'BTAGSIZ', None, 'ali', 0, 0, M),
    ('OF', '30GÜN', None, 'ali', 1, 0, '30gün'), ('OF', '30GÜN', None, 'veli', 0, 0, '30gün'), ('OF', '30 GÜN', None, 'ali', 0, 0, M),
    ('OF', 'SMS KANIT', None, 'veli', 0, 0, M), ('OF', 'SMS', 'sms', 'veli', 1, 0, 'SMS'),
    ('OF', 'DDS', 'dds', 'ali', 1, 0, 'DDS'), ('OF', 'DDS', None, 'ali', 0, 0, 'DDS'), ('OF', 'DDT', 'ddt', 'veli', 0, 0, 'DDT'),
    ('OF', 'DDST', None, 'veli', 0, 0, M), ('OF', 'CD', None, 'ali', 0, 0, M), ('OF', 'CD', None, 'veli', 1, 0, M),
    ('OF', 'cd', None, 'ali', 0, 0, M), ('OF', ' HGST ', None, 'ali', 0, 0, 'HGST'), ('OF', '', None, 'ali', 0, 0, kb.BOS),
    ('OF', None, None, 'veli', 0, 0, kb.BOS), ('OF', 'Eski Sessiz', 'dds', 'veli', 0, 0, 'DDS'), ('OF', 'cvpsz', None, 'ali', 0, 0, 'CVPS'),
    ('OF', 'CD', None, 'ali', 0, 1, M), ('PA', 'TLSKRT', None, 'ayse', 0, 0, M), ('PA', 'ARK', 'ark', 'ayse', 1, 0, 'ARK'),
]
MANUEL_HAM = {'BTAGSIZ', '30 GÜN', 'SMS KANIT', 'DDST', 'CD', 'cd', 'TLSKRT'}


@pytest.fixture(autouse=True)
def _api_sinir(monkeypatch):
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    monkeypatch.delenv('API_ACIK', raising=False)
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def tohumla(a):
    c = db.baglan(a['DB'])
    ids = []
    with db.transaction(c):
        for i, (p, kat, kod, per, kt, sil, _) in enumerate(TOHUM):
            ids.append(c.execute('INSERT INTO kayitlar(anahtar,proje,kategori,kategori_code,personel,tarih,kt,silindi,kaynak,ekleyen_ad,guncelleme) '
                                 'VALUES(?,?,?,?,?,?,?,?,?,?,?)', ('h251:%d:%d' % (i, time.time_ns()), p, kat, kod, per, db.simdi(), kt, sil,
                                                                  'legacy_excel', 'tg_%s' % per, db.simdi())).lastrowid)
    c.close()
    return ids


def ham_durum(a):
    c = db.baglan(a['DB'])
    try:
        return [tuple(r) for r in c.execute('SELECT id,kategori,kategori_code,surum,guncelleme FROM kayitlar ORDER BY id')]
    finally:
        c.close()


def beklenen_idler(ids, kosul):
    return {kid for kid, t in zip(ids, TOHUM) if kosul(t)}


def liste_idleri(c, **q):
    q.setdefault('durum', 'hepsi'); q.setdefault('gorunum', 'tablo'); q.setdefault('boy', '96')
    html = c.get('/kayitlar', query_string=q).get_data(as_text=True)
    return {int(x) for x in re.findall(r'<tr class="kayit[^"]*" data-id="(\d+)"', html)}, html


def secenek_degerleri(html, secici_id):
    blok = re.search(r'<select id="%s"[^>]*>(.*?)</select>' % secici_id, html, re.S).group(1)
    return [(_html.unescape(v), _html.unescape(re.sub('<[^>]+>', '', t)).strip()) for v, t in re.findall(r'<option value="([^"]*)"[^>]*>(.*?)</option>', blok)]


# ---------------------------------------------------------------- 1. yardımcı

def test_yardimci_eslemesi_ad_kod_harf_bosluk_bos_pasif(web):
    _, a = web
    c = db.baglan(a['DB'])
    try:
        katalog.save_category(c, 'eskikat', 'EskiKat', mode='tek_uye', projects=['OF'], questions=None, actor='test')
        kat = katalog.get_category(c, 'eskikat')
        katalog.save_category(c, 'eskikat', 'EskiKat', mode='tek_uye', projects=['OF'], questions=None, actor='test', active=False,
                              expected_revision=kat['revision'])
        h = kb.baslik_haritasi(c)
        for (ham, kod), beklenen in {('BTAGSZ', None): 'btagsz', (' btagsz\t', None): 'btagsz', ('30GÜN', None): '30gün',
                                     ('30 GÜN', None): M, ('BTAGSIZ', None): M, ('SMS KANIT', None): M, ('sms', None): 'SMS',
                                     ('DDS', None): 'DDS', ('DDT', None): 'DDT', ('DDST', None): M, ('CD', None): M,
                                     ('cvpsz', None): 'CVPS', ('SARK', None): 'S.ARK', ('s.ark', None): 'S.ARK',
                                     ('Eski Sessiz', 'dds'): 'DDS', ('Eski Sessiz', 'yok'): M, ('', 'dds'): kb.BOS, (None, None): kb.BOS,
                                     ('   ', None): kb.BOS, ('eskikat', None): 'EskiKat', ('ESKİKAT\xa0', None): M}.items():
            assert h.baslik(ham, kod) == beklenen, (ham, kod)
            assert kb.kategori_basligi(ham, kod, h) == beklenen
        # DDS (sessiz) ve DDT (telesekreter) ayrı başlık kalır
        assert h.baslik('DDS') != h.baslik('DDT')
        assert kb.kanonik('manuel KAYIT', h) == kb.MANUEL_DEGER and kb.kanonik('(BOŞ)', h) == kb.BOS_DEGER
        assert kb.kanonik('BTAGSZ', h) == 'btagsz' and kb.kanonik('cvpsz', h) == 'CVPS' and kb.kanonik('CD', h) == 'CD'
        assert kb.gosterim('CD', M) == 'Manuel kayıt (kayıttaki yazım: CD)' and kb.gosterim('DDS', 'DDS') == 'DDS'
        assert kb.gosterim('BTAGSZ', 'btagsz') == 'btagsz (kayıttaki yazım: BTAGSZ)' and kb.gosterim(None, kb.BOS) == ''
        assert kb.deger_adi(kb.MANUEL_DEGER) == M and kb.deger_adi(kb.BOS_DEGER) == kb.BOS
    finally:
        c.close()


def test_sql_kosulu_python_eslemesiyle_birebir(web):
    """Her seçenek için SQL süzgeci tam olarak Python'daki başlığı o olan kayıtları verir (tek kural)."""
    _, a = web
    ids = tohumla(a)
    c = db.baglan(a['DB'])
    try:
        h = kb.baslik_haritasi(c)
        satirlar = {r['id']: h.baslik(r['kategori'], r['kategori_code']) for r in c.execute('SELECT id,kategori,kategori_code FROM kayitlar')}
        assert satirlar == dict(zip(ids, (t[6] for t in TOHUM)))
        for deger in [x for x in h.sira] + [kb.MANUEL_DEGER, kb.BOS_DEGER]:
            sql, par = kb.filtre_sql(kb.kanonik(deger, h), h)
            bulunan = {r[0] for r in c.execute('SELECT id FROM kayitlar WHERE ' + sql, par)}
            hedef = {kb.MANUEL_DEGER: M, kb.BOS_DEGER: kb.BOS}.get(deger, deger)
            assert bulunan == {k for k, b in satirlar.items() if b == hedef}, deger
        # katalogda olmayan ham değer (eski bağlantı): eskisi gibi metne eşit kayıtlar
        sql, par = kb.filtre_sql('cd', h)
        assert {r[0] for r in c.execute('SELECT id FROM kayitlar WHERE ' + sql, par)} == beklenen_idler(ids, lambda t: (t[1] or '').casefold() == 'cd')
    finally:
        c.close()


# ---------------------------------------------------------------- 2. Kayıtlar

def test_kayitlar_suzgec_secenekleri_ve_manuel_suzgec(web):
    c, a = web
    ids = tohumla(a)
    once = ham_durum(a)
    login(c)
    hepsi, html = liste_idleri(c)
    secenekler = secenek_degerleri(html, 'filtre-kategori')
    degerler = [v for v, _ in secenekler]
    assert degerler[0] == '' and kb.MANUEL_DEGER in degerler and kb.BOS_DEGER in degerler
    assert ('__manuel__', 'Manuel kayıt') in secenekler
    for ham in MANUEL_HAM | {'BTAGSZ', '30GÜN', ' HGST ', 'Eski Sessiz', 'cvpsz'}:
        assert ham not in degerler, ham  # ham yazımlar artık seçenek değil
    for ad in ('btagsz', '30gün', 'DDS', 'DDT', 'CVPS', 'HGST', 'SMS', 'S.ARK', 'ARK'):
        assert ad in degerler, ad
    # Manuel kayıt: katalogda olmayan, boş olmayan kayıtlar (silinmiş dahil "hepsi"de; silinmemiş=1 ile hariç)
    bulunan, sayfa = liste_idleri(c, kategori=kb.MANUEL_DEGER)
    assert bulunan == beklenen_idler(ids, lambda t: t[6] == M)
    assert '<option value="__manuel__" selected>Manuel kayıt</option>' in sayfa
    assert liste_idleri(c, kategori=kb.MANUEL_DEGER, silinmemis='1')[0] == beklenen_idler(ids, lambda t: t[6] == M and not t[5])
    assert liste_idleri(c, kategori='Manuel kayıt')[0] == bulunan  # yazılan ad da işarete çevrilir
    # (boş) değişmedi
    assert liste_idleri(c, kategori=kb.BOS_DEGER)[0] == beklenen_idler(ids, lambda t: t[6] == kb.BOS)
    # katalog başlığı: bütün yazımlar (BTAGSZ + btagsz), BTAGSIZ hariç; kod eşleşmesi (Eski Sessiz → DDS)
    assert liste_idleri(c, kategori='btagsz')[0] == beklenen_idler(ids, lambda t: t[6] == 'btagsz')
    assert liste_idleri(c, kategori='DDS')[0] == beklenen_idler(ids, lambda t: t[6] == 'DDS')
    assert liste_idleri(c, kategori='DDT')[0] == beklenen_idler(ids, lambda t: t[6] == 'DDT')
    # eski bağlantı (ham yazım) çalışmaya devam eder
    eski, eski_html = liste_idleri(c, kategori='DDST')
    assert eski == beklenen_idler(ids, lambda t: t[1] == 'DDST') and 'DDST' in eski_html
    # arama kutusu ham metinde arar
    assert liste_idleri(c, q='DDST')[0] == beklenen_idler(ids, lambda t: t[1] == 'DDST')
    assert hepsi == set(ids)
    assert ham_durum(a) == once  # veritabanındaki metin değişmedi


def test_kayitlar_satirlari_baslik_ve_ham_yazim(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    for gorunum in ('tablo', 'kart', 'galeri'):
        html = c.get('/kayitlar', query_string=dict(durum='hepsi', gorunum=gorunum, boy='96')).get_data(as_text=True)
        assert html.count('class="kategori-manuel"') == sum(1 for t in TOHUM if t[6] == M), gorunum
        assert 'Manuel kayıt</span> <small class="kategori-ham">·&nbsp;DDST</small>' in html, gorunum
    html = liste_idleri(c, kategori='btagsz')[1]
    satir = re.search(r'<tr class="kayit[^"]*" data-id="%d".*?</tr>' % ids[0], html, re.S).group(0)
    assert 'title="BTAGSZ"' in satir and '>btagsz<' in satir  # başlık görünür, ham yazım title'da


def test_kayit_penceresi_json_alanlari(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    cd = c.get('/kayit/%d' % ids[14], headers={'X-Requested-With': 'XMLHttpRequest'}).get_json()
    cd = cd.get('kayit', cd)
    assert cd['kategori'] == 'CD' and cd['kategori_basligi'] == M and cd['kategori_manuel'] is True
    assert cd['kategori_gosterim'] == 'Manuel kayıt (kayıttaki yazım: CD)'
    dds = c.get('/kayit/%d' % ids[10], headers={'X-Requested-With': 'XMLHttpRequest'}).get_json()
    dds = dds.get('kayit', dds)
    assert dds['kategori_basligi'] == 'DDS' and dds['kategori_manuel'] is False and dds['kategori_gosterim'] == 'DDS'
    bos = c.get('/kayit/%d' % ids[18], headers={'X-Requested-With': 'XMLHttpRequest'}).get_json()
    bos = bos.get('kayit', bos)
    assert bos['kategori_basligi'] == '' and bos['kategori_gosterim'] == ''
    js = (ROOT / 'app' / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert "['Kategori',k.kategori_gosterim||k.kategori||KATEGORI_YOK]" in js  # 2.6.0-S1 (S1-08): boş kategori "Kategori yok"


def test_kayitlar_excel_ham_sutun_ayni_baslik_sutunu_sonda(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    r = c.get('/disa-aktar.xlsx', query_string=dict(durum='hepsi', kapsam='kayitlar'))
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    ws = wb['Kayıtlar']
    satirlar = list(ws.iter_rows(values_only=True))
    baslik = list(satirlar[0])
    eski = ['Kayıt ID', 'Proje', 'Kategori', 'Personel', 'Üye ID', 'Ana üye ID', 'Sessiz / Telesekreter', 'Lead ID', 'Tarih', 'Durum',
            'Takım lideri onayı', 'Onaylayan', 'Onay zamanı', 'Reddeden', 'Red zamanı', 'Red nedeni',  # 2.6.3: red sütunları onay zamanından sonra
            'Ekleyen', 'Ekleyen Telegram ID', 'Giriş tipi', 'Kaynak', 'Görsel bağlantısı',
            '2. görsel bağlantısı', 'Görsel dosyası', 'Açıklama', 'Ek not', 'Ek sorular', 'Yorum sayısı', 'Son yorum', 'Silen', 'Silme zamanı',
            'Eski Excel satırı', 'Panel bağlantısı']
    assert baslik == eski + ['Kategori başlığı']
    beklenen = {kid: t for kid, t in zip(ids, TOHUM)}
    for s in satirlar[1:]:
        t = beklenen[s[0]]
        assert (s[2] or '') == (t[1] or '')            # ham Kategori sütunu aynen
        assert s[-1] == t[6]                          # kategorisiz: '(boş)' (paneldeki süzgeç adı)
    # Manuel kayıt süzgeciyle Excel: yalnız manuel satırlar; Bilgi sayfasında okunur ad
    r = c.get('/disa-aktar.xlsx', query_string=dict(durum='hepsi', kategori=kb.MANUEL_DEGER, kapsam='kayitlar'))
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    assert {s[0] for s in list(wb['Kayıtlar'].iter_rows(values_only=True))[1:]} == beklenen_idler(ids, lambda t: t[6] == M)
    bilgi = {s[0]: s[1] for s in wb['Bilgi'].iter_rows(values_only=True)}
    assert bilgi['Kategori'] == M


def test_disa_aktar_formu_basliklari_sunar(web):
    c, a = web
    tohumla(a)
    login(c)
    html = c.get('/disa-aktar').get_data(as_text=True)
    degerler = [v for v, _ in secenek_degerleri(html, 'cikti-kategori')]
    assert kb.MANUEL_DEGER in degerler and 'DDST' not in degerler and 'btagsz' in degerler and 'BTAGSZ' not in degerler


# ---------------------------------------------------------------- 3. Rapor + ana sayfa

def test_rapor_manuel_sutunu_suzgec_durumlar_ve_excel(web):
    c, a = web
    ids = tohumla(a)
    con = db.baglan(a['DB'])
    try:
        f, _, _ = po.filtre_coz(dict(donem='hepsi'), ['OF', 'PA'])
        o = po.personel_ozeti(con, ['OF', 'PA'], None, f)
        assert M in o['sutunlar'] and not (MANUEL_HAM | {'BTAGSZ', 'Eski Sessiz', 'cvpsz'}) & set(o['sutunlar'])
        assert o['sutunlar'][-2:] == [M, po.BOS]
        canli = [t for t in TOHUM if not t[5]]
        assert o['toplam']['sutunlar'][M] == sum(1 for t in canli if t[6] == M)
        assert o['toplam']['sutunlar']['btagsz'] == 4 and o['toplam']['sutunlar']['DDS'] == 3 and o['toplam']['sutunlar']['CVPS'] == 1
        ali = next(x for x in o['satirlar'] if x['personel'] == 'ali')
        assert ali['sutunlar'][M] == sum(1 for t in canli if t[6] == M and t[3] == 'ali')
        assert sum(o['toplam']['sutunlar'].values()) == o['toplam']['toplam'] == len(canli)
        manuel = next(b for b in o['sutun_bilgi'] if b['ad'] == M)
        assert manuel['deger'] == kb.MANUEL_DEGER and not manuel['katalog'] and set(manuel['yazimlar']) >= {'CD', 'DDST', 'TLSKRT'}
        # süzgeç: yalnız Manuel kayıt sütunu
        f, _, _ = po.filtre_coz(dict(donem='hepsi', kategori='__manuel__'), ['OF', 'PA'])
        sec = po.kategori_secenekleri(con, ['OF', 'PA'])
        assert [s['deger'] for s in sec][-2:] == [kb.MANUEL_DEGER, kb.BOS_DEGER] and 'DDST' not in [s['deger'] for s in sec]
        o2 = po.personel_ozeti(con, ['OF', 'PA'], None, f)
        assert o2['sutunlar'] == [M] and o2['kategori_adi'] == M and o2['toplam']['toplam'] == o['toplam']['sutunlar'][M]
        # Durumlar sütun adları başlıklardan gelir
        d = po.durumlar(o, None, 50, f)
        for grp in d['tum_gruplar'] if 'tum_gruplar' in d else d['gruplar']:
            for x in grp['ogeler']:
                assert x['sutun'] is None or x['sutun'] in o['sutunlar']
    finally:
        con.close()
    login(c)
    html = c.get('/rapor/personel?donem=hepsi').get_data(as_text=True)
    assert '<option value="__manuel__"' in html and '>DDST<' not in html
    assert 'kategori=__manuel__' in _html.unescape(html)   # sütun/hücre bağlantıları işaretle açılır
    html = c.get('/rapor/personel?donem=hepsi&kategori=__manuel__').get_data(as_text=True)
    assert 'Kategori: Manuel kayıt' in html
    # Rapor bağlantısı Kayıtlar'da aynı sayıyı verir
    assert liste_idleri(c, kategori=kb.MANUEL_DEGER, silinmemis='1')[0] == beklenen_idler(ids, lambda t: t[6] == M and not t[5])
    r = c.get('/rapor/personel.xlsx?donem=hepsi')
    ws = openpyxl.load_workbook(io.BytesIO(r.data))['Özet']
    baslik = [x.value for x in ws[1]]
    assert M in baslik and 'DDST' not in baslik and 'CD' not in baslik
    r = c.get('/rapor/personel.csv?donem=hepsi&kategori=__manuel__')
    rows = list(csv.reader(io.StringIO(r.data.decode('utf-8-sig')), delimiter=';'))
    assert rows[0][-1] == M and 'manuel' in r.headers['Content-Disposition']


def test_ana_sayfa_kutulari_baslik(web):
    c, a = web
    tohumla(a)
    login(c)
    html = c.get('/?donem=hepsi').get_data(as_text=True)
    assert 'Manuel kayıt' in html and 'kategori=__manuel__' in _html.unescape(html)
    for ham in ('DDST', 'TLSKRT', 'BTAGSIZ', 'SMS KANIT'):
        assert '>%s<' % ham not in html and '>%s ' % ham not in html, ham


# ---------------------------------------------------------------- 4. Bekleyen onaylar

def test_bekleyen_suzgec_basliklari_ve_gizli_sayilar(web, monkeypatch):
    c, a = web
    ids = tohumla(a)
    monkeypatch.setattr(bekleyen, 'GRUP_SINIRI', 1)
    login(c)
    html = c.get('/bekleyen').get_data(as_text=True)
    degerler = [v for v, _ in secenek_degerleri(html, 'bo-kategori')]
    assert kb.MANUEL_DEGER in degerler and M not in degerler and not MANUEL_HAM & set(degerler) and 'BTAGSZ' not in degerler and 'btagsz' in degerler
    gm = json.loads(_html.unescape(re.search(r"data-gosterilmeyen='([^']*)'", html).group(1)))
    say = {}
    for x in gm:
        say[(x['p'], x['k'])] = say.get((x['p'], x['k']), 0) + x['n']
    for m in re.finditer(r'data-proje="([A-Z]+)" data-bant="[^"]*" data-kategori="([^"]*)"', html):
        say[(m.group(1), m.group(2))] = say.get((m.group(1), m.group(2)), 0) + 1
    beklenen = {}
    for t in TOHUM:
        if not t[4] and not t[5]:
            k = (t[0], bekleyen.suzgec_degeri(t[6]))
            beklenen[k] = beklenen.get(k, 0) + 1
    assert say == beklenen
    assert {x['k'] for x in gm} <= set(degerler) | {''}
    # satırdaki başlık çipi + ham yazım title'da
    m = re.search(r'<span class="bo-kategori kategori-manuel" title="([^"]*)">Manuel kayıt</span>', html)
    assert m and _html.unescape(m.group(1)) in MANUEL_HAM


# ---------------------------------------------------------------- 5. API, veri aktarımı, temizlik notu, belgeler

def test_api_kategori_basligi_alani(web):
    c, a = web
    ids = tohumla(a)
    con = db.baglan(a['DB'])
    try:
        _, k = aa.olustur(con, 'Rapor', '*', olusturan='testadmin', yalniz_onayli=False)
    finally:
        con.close()
    d = c.get('/api/v1/kayitlar?adet=500', headers={'Authorization': 'Bearer ' + k}).get_json()
    beklenen = {kid: t for kid, t in zip(ids, TOHUM)}
    gorulen = 0
    for x in d['kayitlar']:
        t = beklenen[x['id']]
        assert x['kategori'] == t[1] and x['kategori_basligi'] == (None if t[6] == kb.BOS else t[6]); gorulen += 1
    assert gorulen
    tek = c.get('/api/v1/kayit/%d' % ids[13], headers={'Authorization': 'Bearer ' + k}).get_json()
    tek = tek.get('kayit', tek)
    assert tek['kategori'] == 'DDST' and tek['kategori_basligi'] == M
    doc = (ROOT / 'API_KULLANIM.md').read_text(encoding='utf-8')
    assert 'kategori_basligi' in doc


def test_veri_aktarimi_kategori_basligi_son_sutun(web):
    _, a = web
    ids = tohumla(a)
    sonuc = va.aktar(a, va.suzgec_coz(dict(durum='hepsi', sql='sqlite')), cozucu=panel.COZUCU)
    with zipfile.ZipFile(sonuc['yol']) as z:
        d = {i.filename: z.read(i.filename) for i in z.infolist()}
    satirlar = [json.loads(s) for s in d['kayitlar.jsonl'].decode('utf-8').splitlines() if s.strip()]
    beklenen = {kid: t for kid, t in zip(ids, TOHUM)}
    for x in satirlar:
        # 2.6.0-Q: kategori_basligi'ndan sonra yalnız dosyaya özel gyazo_durum ve sunucu_kopyasi eklendi; 2.6.3: red alanları sonda
        assert list(x)[-7:] == ['kategori_basligi', 'gyazo_durum', 'sunucu_kopyasi', 'reddedildi', 'reddeden', 'red_zamani', 'red_nedeni']
        t = beklenen[x['id']]
        assert x['kategori_basligi'] == (None if t[6] == kb.BOS else t[6])
    rows = list(csv.reader(io.StringIO(d['kayitlar.csv'].decode('utf-8-sig')), delimiter=';'))
    assert rows[0][-7:] == ['kategori_basligi', 'gyazo_durum', 'sunucu_kopyasi', 'reddedildi', 'reddeden', 'red_zamani', 'red_nedeni'] \
        and rows[0][:-7] == [s for s, _, _ in va.KAYIT_SUTUNLARI]  # 2.6.3: dosyaya özel red alanları sonda
    readme = d['README_VERI.md'].decode('utf-8')
    assert '| kategori_basligi |' in readme
    # SQL dökümü değişmedi: eski paketlerle kurulmuş hedef tabloya artımlı paket hata vermeden yüklenir
    sqlm = d['veritabani-sqlite.sql'].decode('utf-8')
    assert 'kategori_basligi' not in sqlm


def test_kategori_temizligi_notu_ve_degismeyen_sayfa(web):
    c, a = web
    tohumla(a)
    sahip_web(a)
    login(c)
    html = c.get('/yonetim/katalog/kategori-temizligi').get_data(as_text=True)
    assert 'Manuel kayıt' in html and 'birleştirmek isteğe bağlıdır' in html
    assert '>DDST<' in html or 'DDST' in html  # gruplar eskisi gibi ham yazımlarla listelenir


def test_belgeler_ve_dosya_listesi():
    belge = (ROOT / 'DEGISIKLIKLER_v2.5.1-H.md').read_text(encoding='utf-8')
    for parca in ('Manuel kayıt', 'veritabanı', '## Koordinatör için', 'kategori_baslik.py', 'DDST', 'Kategori başlığı'):
        assert parca in belge, parca


# ---------------------------------------------------------------- 6. tarayıcı

@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_kayitlar_suzgec_manuel_satir_ve_rapor_sutunu(web, tmp_path):
    from waitress.server import create_server
    c, a = web
    tohumla(a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=4)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ekran = os.environ.get('KP_EKRAN_KLASOR', EKRAN_KLASOR)
        Path(ekran).mkdir(parents=True, exist_ok=True)
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASOR=ekran)
        r = subprocess.run(['node', str(Path(__file__).with_name('kategori_baslik_tarayici.js'))], capture_output=True, text=True,
                           timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass


# ---------------------------------------------------------------- 7. inceleme düzeltmeleri

def test_temizlik_baglantisi_toplam_sutunuyla_ayni(web):
    """Kategori temizliği 'Kayıtlarda gör' bağlantısı yalnız o yazım grubunu açar (başlık süzgeci kod eşleşmelerini de alırdı)."""
    from urllib.parse import urlsplit, parse_qs
    c, a = web
    ids = tohumla(a)
    sahip_web(a)
    login(c)
    html = c.get('/yonetim/katalog/kategori-temizligi').get_data(as_text=True)
    baglantilar = re.findall(r'<a class="kucukyazi" href="([^"]*)"[^>]*>Kayıtlarda gör</a>', html)
    assert baglantilar
    gorulen = set()
    for href in baglantilar:
        q = {k: v[0] for k, v in parse_qs(urlsplit(_html.unescape(href)).query, keep_blank_values=True).items()}
        yazim = q.get('kategori_yazim', q.get('kategori'))
        beklenen = {kid for kid, t in zip(ids, TOHUM) if not t[5] and (t[1] or '').strip(' ').casefold() == yazim.casefold()}
        assert liste_idleri(c, **q)[0] == beklenen, (yazim, q)
        gorulen.add(yazim.casefold())
    assert 'dds' in gorulen   # 'Eski Sessiz' (kodu dds) DDS grubunun bağlantısına karışmaz
    # sayfa süzgeci gösterir ve form gönderiminde korur
    _, sayfa = liste_idleri(c, kategori_yazim='DDS', silinmemis='1')
    assert 'name="kategori_yazim" value="DDS"' in sayfa and 'Kayıttaki yazım: DDS' in sayfa


def _api_anahtar(a):
    con = db.baglan(a['DB'])
    try:
        return aa.olustur(con, 'Rapor', '*', olusturan='testadmin', yalniz_onayli=False)[1]
    finally:
        con.close()


def test_api_kategori_basligi_suzgeci_personel_ozetle_ayni(web):
    c, a = web
    ids = tohumla(a)
    k = _api_anahtar(a)
    h = {'Authorization': 'Bearer ' + k}
    for deger in ('DDS', 'CVPS', 'btagsz', 'BTAGSZ', kb.MANUEL_DEGER, M, kb.BOS_DEGER, 'ARK'):
        ks = c.get('/api/v1/kayitlar', query_string=dict(kategori_basligi=deger, adet=500), headers=h).get_json()
        oz = c.get('/api/v1/personel-ozet', query_string=dict(kategori=deger, donem='hepsi', durum='hepsi'), headers=h).get_json()
        assert ks['ok'] and ks['toplam'] == oz['kayit_sayisi'], (deger, ks.get('toplam'), oz.get('kayit_sayisi'))
        hedef = kb.kanonik(deger, kb.Harita(katalog.list_categories(db.baglan(a['DB']), active_only=False)))
        beklenen = {kid for kid, t in zip(ids, TOHUM) if not t[5] and (
            t[6] == M if hedef == kb.MANUEL_DEGER else t[6] == kb.BOS if hedef == kb.BOS_DEGER else t[6] == hedef)}
        assert {x['id'] for x in ks['kayitlar']} == beklenen, deger
    # eski 'kategori' süzgeci değişmedi: ham yazıma harf duyarsız eşit
    ks = c.get('/api/v1/kayitlar', query_string=dict(kategori='DDS', adet=500), headers=h).get_json()
    assert ks['toplam'] == 2
    doc = (ROOT / 'API_KULLANIM.md').read_text(encoding='utf-8')
    assert '`kategori_basligi`' in doc and 'personel-ozet' in doc and 'farklı' in doc


def test_api_kayit_etag_katalog_degisince_degisir(web):
    c, a = web
    ids = tohumla(a)
    h = {'Authorization': 'Bearer ' + _api_anahtar(a)}
    url = '/api/v1/kayit/%d' % ids[20]   # 'Eski Sessiz', kodu dds → DDS
    r1 = c.get(url, headers=h)
    assert r1.get_json()['kayit']['kategori_basligi'] == 'DDS'
    etag = r1.headers['ETag']
    assert c.get(url, headers=dict(h, **{'If-None-Match': etag})).status_code == 304
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE kategoriler SET label='DDS sessiz' WHERE code='dds'")
    con.close()
    r2 = c.get(url, headers=dict(h, **{'If-None-Match': etag}))
    assert r2.status_code == 200 and r2.get_json()['kayit']['kategori_basligi'] == 'DDS sessiz'


def test_bekleyen_kararli_isaret_katalog_sirasi_ve_ham_yazim(web, monkeypatch):
    c, a = web
    ids = tohumla(a)
    monkeypatch.setattr(bekleyen, 'GRUP_SINIRI', 1)
    login(c)
    html = c.get('/bekleyen').get_data(as_text=True)
    sec = secenek_degerleri(html, 'bo-kategori')[1:]
    assert sec[-1] == (kb.MANUEL_DEGER, M)
    con = db.baglan(a['DB'])
    try:
        sira = kb.proje_katalog_adlari(con, ['OF', 'PA'])
    finally:
        con.close()
    katalog_sec = [v for v, _ in sec[:-1]]
    assert katalog_sec == [x for x in sira if x in katalog_sec], katalog_sec
    assert 'data-kategori="%s"' % kb.MANUEL_DEGER in html and 'data-kategori="Manuel kayıt"' not in html
    gm = json.loads(_html.unescape(re.search(r"data-gosterilmeyen='([^']*)'", html).group(1)))
    assert M not in {x['k'] for x in gm}
    # telefonda da okunur: ham yazım küçük yazıyla satırda
    assert re.search(r'Manuel kayıt</span>\s*<small class="kategori-ham">·&nbsp;(DDST|CD|cd|TLSKRT|BTAGSIZ|30 GÜN|SMS KANIT)</small>', html)
    js = (ROOT / 'app' / 'static' / 'bekleyen.js').read_text(encoding='utf-8')
    assert 'secenekBul' in js   # eski kayıtlı değer ('BTAGSZ', 'Manuel kayıt') harf duyarsız seçeneğe eşlenir


def test_kayitlar_ham_yazim_ayirac_kirilmaz_ve_excel_bos_baslik(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    for gorunum in ('tablo', 'kart', 'galeri'):
        html = c.get('/kayitlar', query_string=dict(durum='hepsi', gorunum=gorunum, boy='96')).get_data(as_text=True)
        assert '<small class="kategori-ham">·&nbsp;DDST</small>' in html, gorunum
    r = c.get('/disa-aktar.xlsx', query_string=dict(durum='hepsi', kapsam='kayitlar'))
    satirlar = list(openpyxl.load_workbook(io.BytesIO(r.data))['Kayıtlar'].iter_rows(values_only=True))
    bos = {s[0]: s[-1] for s in satirlar[1:] if not (s[2] or '').strip()}
    assert bos and set(bos.values()) == {kb.BOS}


def test_kayit_duzenleme_sonrasi_satir_basligi_js(web):
    """panel.js: kaydettikten sonra satırdaki kategori hücresi ham metinle değil başlık işaretlemesiyle yenilenir."""
    js = (ROOT / 'app' / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert "kt.textContent=d.kategori||'—'" not in js
    assert 'function kategoriHucre(' in js and "k.kategori_manuel" in js


def test_durumlar_manuel_sutunu_kiyaslanmaz(web):
    """2.5.1 (H): 'Manuel kayıt' sütunu Durumlar kıyaslarına girmez (hiç eklemedi / ortalama altı / öne çıkan); kişinin toplamı
    manuel kayıtları içerir."""
    _, a = web
    con = db.baglan(a['DB'])
    try:
        with db.transaction(con):
            n = 0
            for per, manuel in (('p1', 6), ('p2', 6), ('p3', 0)):
                for kat in ['ARK'] * 3 + ['CD', 'DDST'] * (manuel // 2):
                    n += 1
                    con.execute('INSERT INTO kayitlar(anahtar,proje,kategori,personel,tarih,kt,silindi,kaynak,guncelleme) VALUES(?,?,?,?,?,1,0,?,?)',
                                ('h251d:%d' % n, 'OF', kat, per, db.simdi(), 'legacy_excel', db.simdi()))
        f, _, _ = po.filtre_coz(dict(donem='hepsi'), ['OF'])
        o = po.personel_ozeti(con, ['OF'], None, f)
        assert o['toplam']['sutunlar'][M] == 12
        toplamlar = {x['personel']: x['toplam'] for x in o['satirlar']}
        assert toplamlar == {'p1': 9, 'p2': 9, 'p3': 3}
        d = po.durumlar(o, None, 50, f)
        for grp in d['gruplar']:
            for x in grp['ogeler']:
                assert x['sutun'] != M, (grp['kod'], x)
    finally:
        con.close()


# ---------------------------------------------------------------- 8. 2.5.1-H2: Düzenle listesi yalnız katalog
# Operatör: "sadece ana başlıklar kalsın". Kayıt penceresindeki Düzenle kategori listesi, talep formları ve Projeye taşı yalnız
# projenin katalog kategorilerini sunar; düzenlenen kaydın kendi (katalog adıyla birebir olmayan) yazımı tek ek seçenek olarak
# seçili gelir. Sunucu katalogda olmayan ve kaydın kendi yazımı olmayan kategoriyi 400 "Kategori katalogdan seçilmeli." ile reddeder.
KATALOG_ADLARI = ['ARK', 'DDS', 'DDT', 'HGST', 'PRCST', 'LPST', 'CVPS', 'btagsz', '30gün', 'S.ARK', 'SMS']
XHR = {'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'}
KATALOGDAN = 'Kategori katalogdan seçilmeli.'


def _csrf(c):
    with c.session_transaction() as s:
        return s['csrf']


def _post(c, url, **data):
    data.setdefault('csrf', _csrf(c))
    return c.post(url, data=data, headers=XHR)


def _kayit_satiri(a, kid):
    con = db.baglan(a['DB'])
    try:
        return dict(con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone())
    finally:
        con.close()


def _duzenle_listesi(c, proje, kid=None):
    r = c.get('/kategoriler.json?proje=' + proje + ('&kayit=%d' % kid if kid else ''))
    assert r.status_code == 200, r.get_data(as_text=True)
    return r.get_json()


def test_h2_duzenle_listesi_manuel_kayit_katalog_ve_kendi_yazimi(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    d = _duzenle_listesi(c, 'OF', ids[14])                       # 'CD' (Manuel kayıt)
    assert d['kategoriler'] == KATALOG_ADLARI                    # eski alan: yalnız katalog adları, katalog sırası
    sec = d['secenekler']
    assert [s['deger'] for s in sec] == KATALOG_ADLARI + ['CD']
    assert all(s['katalog'] and not s['kayittaki'] and not s['secili'] for s in sec[:-1])
    assert sec[-1] == dict(deger='CD', ad='CD (kayıttaki yazım — Manuel kayıt)', katalog=False, kayittaki=True, secili=True, baslik=M)
    tum = json.dumps(d, ensure_ascii=False)
    for ham in MANUEL_HAM - {'CD'}:
        assert '"%s"' % ham not in tum, ham
    # kayıt belirtilmeyen istek: yalnız katalog
    d2 = _duzenle_listesi(c, 'OF')
    assert d2['kategoriler'] == KATALOG_ADLARI and [s['deger'] for s in d2['secenekler']] == KATALOG_ADLARI


def test_h2_duzenle_listesi_katalog_kategorili_kayit_ek_secenek_yok(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    d = _duzenle_listesi(c, 'OF', ids[10])                       # 'DDS' (katalog adı birebir)
    assert [s['deger'] for s in d['secenekler']] == KATALOG_ADLARI
    assert [s['deger'] for s in d['secenekler'] if s['secili']] == ['DDS'] and not any(s['kayittaki'] for s in d['secenekler'])
    # katalog adından farklı yazılmış katalog kaydı (BTAGSZ → btagsz): yazım korunur, başlığıyla etiketlenir
    d = _duzenle_listesi(c, 'OF', ids[0])
    assert d['secenekler'][-1] == dict(deger='BTAGSZ', ad='BTAGSZ (kayıttaki yazım — btagsz)', katalog=False, kayittaki=True,
                                       secili=True, baslik='btagsz')
    assert [s['deger'] for s in d['secenekler'] if s['secili']] == ['BTAGSZ']
    # kategorisiz kayıt: ek seçenek yok, hiçbiri seçili değil
    d = _duzenle_listesi(c, 'OF', ids[18])
    assert [s['deger'] for s in d['secenekler']] == KATALOG_ADLARI and not any(s['secili'] for s in d['secenekler'])


def test_h2_proje_kendi_kategori_alt_kumesi(web):
    c, a = web
    ids = tohumla(a)
    con = db.baglan(a['DB'])
    try:
        katalog.save_category(con, 'paozel', 'PA Özel', mode='tek_uye', projects=['PA'], questions=None, actor='test')
        with db.transaction(con):
            con.execute('UPDATE proje_kategorileri SET aktif=0 WHERE proje_code=? AND kategori_code=?', ('PA', 'hgst'))
    finally:
        con.close()
    login(c)
    of = _duzenle_listesi(c, 'OF', ids[14])
    pa = _duzenle_listesi(c, 'PA', ids[23])                      # PA 'TLSKRT' (Manuel kayıt)
    assert 'PA Özel' not in of['kategoriler'] and 'HGST' in of['kategoriler']
    assert 'PA Özel' in pa['kategoriler'] and 'HGST' not in pa['kategoriler']
    assert [s['deger'] for s in pa['secenekler']] == pa['kategoriler'] + ['TLSKRT']
    # talep formları ve Projeye taşı aynı kaynak: hedef projenin etkin katalog kategorileri
    assert [k['label'] for k in c.get('/talep/kategoriler.json?proje=PA').get_json()['kategoriler']] == pa['kategoriler']
    assert [k['label'] for k in c.get('/talep/kategoriler.json?proje=OF').get_json()['kategoriler']] == of['kategoriler']
    m = c.get('/kayit/%d' % ids[14], headers=XHR).get_json()
    assert [k['label'] for k in m['talep_kategoriler']] == of['kategoriler']
    # Düzenle: PA kaydına PA'da kapatılmış HGST ya da başka kaydın yazımı verilemez
    once = _kayit_satiri(a, ids[23])
    for kat in ('HGST', 'CD'):
        r = _post(c, '/kayit/%d/duzenle' % ids[23], kategori=kat)
        assert r.status_code == 400 and KATALOGDAN in r.get_json()['hata'], (kat, r.get_json())
    assert _kayit_satiri(a, ids[23]) == once
    assert _post(c, '/kayit/%d/duzenle' % ids[23], kategori='PA Özel').get_json()['ok']
    k = _kayit_satiri(a, ids[23])
    assert (k['kategori'], k['kategori_code']) == ('PA Özel', 'paozel')


def test_h2_kategoriye_dokunmadan_kaydetmek_ham_yazimi_korur(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    for i, gonderilen in ((14, 'CD'), (17, 'HGST'), (0, 'BTAGSZ'), (4, 'BTAGSIZ'), (7, '30 GÜN')):
        once = _kayit_satiri(a, ids[i])
        # tarayıcı alanları kırpar: ' HGST ' kaydı formdan 'HGST' olarak gelir
        r = _post(c, '/kayit/%d/duzenle' % ids[i], kategori=gonderilen, personel=once['personel'], aciklama='h2 açıklama %d' % i,
                  surum=str(once['surum']))
        assert r.status_code == 200 and r.get_json()['ok'], r.get_json()
        sonra = _kayit_satiri(a, ids[i])
        assert sonra['kategori'].encode() == once['kategori'].encode(), (i, sonra['kategori'])
        assert sonra['kategori_code'] == once['kategori_code'] and sonra['kategori_mode'] == once['kategori_mode']
        assert sonra['aciklama'] == 'h2 açıklama %d' % i
        # yalnız kaydın kendi yazımı gönderilirse değişiklik yok
        r = _post(c, '/kayit/%d/duzenle' % ids[i], kategori=gonderilen)
        assert r.get_json()['ok'] and r.get_json()['degisiklik'] is False, (i, r.get_json())
        assert _kayit_satiri(a, ids[i])['surum'] == sonra['surum']


def test_h2_katalogda_olmayan_baska_yazim_400_ve_yazilmaz(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    once = ham_durum(a)
    for kid, kat in ((ids[14], 'DDST'), (ids[14], 'BTAGSIZ'), (ids[10], 'CD'), (ids[10], '30 GÜN'), (ids[18], 'YENIYAZIM'),
                     (ids[16], 'CD')):
        r = _post(c, '/kayit/%d/duzenle' % kid, kategori=kat, aciklama='yazılmamalı')
        assert r.status_code == 400, (kid, kat, r.get_json())
        assert r.get_json()['hata'].startswith(KATALOGDAN), r.get_json()
    assert ham_durum(a) == once
    # katalog kategorisi seçmek çalışır (ad + kod + mod birlikte)
    assert _post(c, '/kayit/%d/duzenle' % ids[14], kategori='DDT').get_json()['ok']
    k = _kayit_satiri(a, ids[14])
    assert (k['kategori'], k['kategori_code']) == ('DDT', 'ddt')
    # kategoriyi boşaltmak (yeni yazım üretmez) eskisi gibi serbest
    assert _post(c, '/kayit/%d/duzenle' % ids[15], kategori='').get_json()['ok']
    assert _kayit_satiri(a, ids[15])['kategori'] == ''


def test_h2_talep_kategori_uygula_katalog_disi_kod_reddedilir(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    r = _post(c, '/kayit/%d/talep' % ids[14], tur='kategori', kategori_code='dds', sebep='Yanlış girilmiş.')
    assert r.get_json()['ok'], r.get_json()
    tid = r.get_json()['talep']
    once = ham_durum(a)
    for kod in ('CD', 'DDST', 'yok'):
        r = _post(c, '/talep/%d/uygula' % tid, kategori_code=kod)
        assert r.status_code == 400 and r.get_json()['hata'].startswith(KATALOGDAN), (kod, r.get_json())
    assert ham_durum(a) == once
    # talep açarken de katalog dışı kod kabul edilmez
    assert _post(c, '/kayit/%d/talep' % ids[15], tur='kategori', kategori_code='CD', sebep='x').status_code == 400
    assert _post(c, '/talep/%d/uygula' % tid).get_json()['ok']
    assert _kayit_satiri(a, ids[14])['kategori_code'] == 'dds'


def test_h2_projeye_tasi_hedef_kategori_katalogdan(web):
    c, a = web
    ids = tohumla(a)
    login(c)
    once = ham_durum(a)
    for kod in ('CD', 'TLSKRT', 'BTAGSIZ'):
        r = _post(c, '/kayit/%d/tasi' % ids[10], hedef_proje='PA', hedef_kategori=kod, telegram='0')
        assert r.status_code == 400 and r.get_json()['hata'].startswith(KATALOGDAN), (kod, r.get_json())
    # kaydın manuel yazımı hedef projede katalogda olmadığı için kategori seçmeden taşınamaz
    assert _post(c, '/kayit/%d/tasi' % ids[14], hedef_proje='PA', telegram='0').status_code == 400
    assert ham_durum(a) == once
    assert _post(c, '/kayit/%d/tasi' % ids[14], hedef_proje='PA', hedef_kategori='ark', telegram='0').get_json()['ok']
    k = _kayit_satiri(a, ids[14])
    assert (k['proje'], k['kategori'], k['kategori_code']) == ('PA', 'ARK', 'ark')


def test_h2_panel_js_ve_belge():
    js = (ROOT / 'app' / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert "'/kategoriler.json?proje='+encodeURIComponent(k.proje||'')+'&kayit='+encodeURIComponent(k.id)" in js
    assert 'd.secenekler' in js and 'x.kayittaki' in js
    belge = (ROOT / 'DEGISIKLIKLER_v2.5.1-H.md').read_text(encoding='utf-8')
    assert '## Düzenle listesi' in belge and KATALOGDAN in belge and 'Operatöre sorulacak (yapılmadı)' not in belge
