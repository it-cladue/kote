# -*- coding: utf-8 -*-
"""2.6.2 — Kayıtlar'da "Giriş tipi" süzgeci (giris=lead | gorselsiz | panel | gorsel).

Operatörün sorusu: Kategori listesinde Lead ID ile (fotoğrafsız) eklenen kayıtlar yok. Lead ID bir kategori değil giriş
tipidir; Kategori açılır listesinin sonuna "Giriş tipi" grubu eklendi (değerler 'giris:<kod>'), adreste doğrudan giris= de
çalışır, API /api/v1/kayitlar?giris= aynı SQL'i kullanır.

Kapsam: (a) dört değerin SQL eşlemesi (NULL giris_tipi, eski Excel satırları, görselsiz panel kaydı, Gyazo bağlantılı kayıt);
(b) kategori=giris:lead → giris süzgeci, liste seçimi, VE birleşimi, geçersiz değer; (c) sekme sayaçları ve toplam; (d) dönem
notu; (e) Excel (bu görünüm); (f) API; (g) tablo "Lead …" satırı, galeri yer tutucusu; (h) proje kullanıcısı kapsamı."""
import io
import re
import time
from datetime import datetime
from urllib.parse import parse_qs, urlparse

import openpyxl
import pytest

from app import api, api_anahtarlari as aa, db, kullanicilar, panel
from test_web import web, login, csrf  # noqa: F401

PW = 'Test-Password-123!'


@pytest.fixture(autouse=True)
def _temiz_sinir(monkeypatch):
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    monkeypatch.delenv('API_ACIK', raising=False); monkeypatch.delenv('API_DAKIKA_SINIRI', raising=False)
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def saat(monkeypatch, *yerel):
    an = datetime(*yerel)
    monkeypatch.setattr(panel, '_donem_simdi', lambda: an, raising=False)
    return an


def ekle(a, ad, **cols):
    cols.setdefault('proje', 'OF'); cols.setdefault('anahtar', 'v262:' + ad + ':' + str(time.time_ns()))
    cols.setdefault('kaynak', 'telegram'); cols.setdefault('tarih', '2026-11-10 10:00:00')
    cols.setdefault('guncelleme', cols['tarih']); cols.setdefault('kategori', 'CVPS'); cols.setdefault('kt', 0)
    cols['personel'] = 'P_' + ad
    c = db.baglan(a['DB'])
    with db.transaction(c):
        kid = c.execute('INSERT INTO kayitlar(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')',
                        list(cols.values())).lastrowid
        db.degisti(c)
    c.close()
    return kid


EKIM = '2026-10-20 10:00:00'
# ad → sütunlar. Lead ID kayıtları yalnız geçen ayda (ekim): bu ay (kasım) varsayılan listede görünmezler.
TOHUM = {
    'leadA': dict(giris_tipi='yazili', lead_id='3983764', uye_id='U-A', tarih=EKIM, kategori='DDS', kategori_code='dds'),
    'leadB': dict(giris_tipi='yazili', lead_id='4100200', uye_id='U-B', tarih='2026-10-05 09:00:00', kt=1, kt_kim='testadmin',
                  kt_zaman='2026-10-06 09:00:00', kategori='HGST', kategori_code='hgst'),
    'excel_yazili': dict(giris_tipi='yazili', kaynak='legacy_excel'),                      # eski Excel, bağlantısız satır
    'excel_resim': dict(giris_tipi='resim', kaynak='legacy_excel', link='https://gyazo.com/aaaa1111'),
    'null_bos': dict(giris_tipi=None),                                                      # NULL tip, hiç görsel izi yok
    'null_dosya': dict(giris_tipi=None, file_id='AgADBAAD1'),                               # NULL tip, Telegram dosya kimliği
    'panel_bos': dict(giris_tipi='panel', kaynak='panel', link='  '),                       # görselsiz panel kaydı (boşluk = boş)
    'panel_link': dict(giris_tipi='panel', kaynak='panel', link='https://gyazo.com/bbbb2222'),
    'gyazo': dict(giris_tipi='gyazo', link='https://gyazo.com/cccc3333'),                   # Gyazo bağlantılı Telegram kaydı
    'resim': dict(giris_tipi='resim', gorsel_dosya='/yok/kanit.jpg'),
    'ikinci': dict(giris_tipi='resim', gorsel2='https://gyazo.com/dddd4444'),
}
BEKLENEN = {
    'lead': {'leadA', 'leadB'},
    'gorselsiz': {'leadA', 'leadB', 'excel_yazili', 'null_bos', 'panel_bos'},
    'panel': {'panel_bos', 'panel_link'},
    'gorsel': {'excel_resim', 'null_dosya', 'panel_link', 'gyazo', 'resim', 'ikinci'},
}


def satir(ad):
    return 'class="k-personel" title="P_%s"' % ad


def gorunen(html):
    return {ad for ad in TOHUM if satir(ad) in html}


def sayfa(c, **qs):
    qs.setdefault('boy', '96')
    r = c.get('/kayitlar', query_string=qs)
    assert r.status_code == 200, (qs, r.status_code, r.data[:300])
    return r.data.decode()


def sorgu(url):
    return {k: v for k, v in parse_qs(urlparse(url.replace('&amp;', '&')).query).items()}


def sayac(html, durum):
    m = re.search(r'id="sayac-%s">(\d+)<' % durum, html)
    assert m, durum
    return int(m.group(1))


def secim_kutusu(html):
    return html.split('id="filtre-kategori"')[1].split('</select>')[0]


@pytest.fixture
def ortam(web, monkeypatch):
    c, a = web
    saat(monkeypatch, 2026, 11, 15, 12, 0)
    ids = {ad: ekle(a, ad, **dict(cols)) for ad, cols in TOHUM.items()}
    login(c)
    return c, a, ids


# ================================================================ (a) SQL eşlemesi
def test_a_dort_degerin_sql_eslemesi(ortam):
    c, a, ids = ortam
    assert hasattr(panel, 'giris_sql'), 'panel.giris_sql yok (2.6.2)'
    con = db.baglan(a['DB'])
    try:
        geri = {v: k for k, v in ids.items()}
        for kod, beklenen in BEKLENEN.items():
            sql = panel.giris_sql(kod)
            bulunan = {geri[r[0]] for r in con.execute('SELECT id FROM kayitlar WHERE ' + sql)}
            assert bulunan == beklenen, (kod, bulunan ^ beklenen)
        assert panel.giris_sql('') is None and panel.giris_sql('xyz') is None and panel.giris_sql(None) is None
        # gorselsiz ↔ gorselsiz_mi (pencere ve Excel'deki Python kuralı) ve gorsel = tersi
        for r in con.execute('SELECT * FROM kayitlar'):
            ad = geri[r['id']]
            assert panel.gorselsiz_mi(r) == (ad in BEKLENEN['gorselsiz']), ad
        assert BEKLENEN['gorsel'] | BEKLENEN['gorselsiz'] == set(TOHUM)
    finally:
        con.close()


def test_a_panelde_dort_deger_dogru_kumeler(ortam):
    c, a, ids = ortam
    for kod, beklenen in BEKLENEN.items():
        html = sayfa(c, durum='hepsi', donem='hepsi', giris=kod)
        assert gorunen(html) == beklenen, (kod, gorunen(html))


# İnceleme bulgusu: kırpma ve harf duyarlılığı. Görselsiz SQL'i gorselsiz_mi ile aynı karakter kümesini kırpar (boşluk, \t, \n,
# \r, NBSP: personel_ozeti.kirp / kirp_sql); kaynak ve giris_tipi API'nin kaynak= süzgeci gibi kırpılıp harf duyarsız karşılaştırılır.
KIRPMA = {
    'satir_sonu': dict(giris_tipi='resim', link='\n'),                           # yalnız satır sonu = boş
    'nbsp': dict(giris_tipi='resim', link='\xa0\t'),                             # NBSP + sekme = boş
    'buyuk_panel': dict(giris_tipi='panel', kaynak='Panel', link='https://gyazo.com/eeee5555'),
    'excel_bosluk': dict(giris_tipi='yazili', kaynak='legacy_excel '),            # eski Excel (sonda boşluk) → Lead ID değil
    'buyuk_yazili': dict(giris_tipi=' Yazili', lead_id='5000001'),                # Lead ID kaydı (yazım farkı)
}
KIRPMA_BEKLENEN = {
    'lead': {'buyuk_yazili'},
    'gorselsiz': {'satir_sonu', 'nbsp', 'excel_bosluk', 'buyuk_yazili'},
    'panel': {'buyuk_panel'},
    'gorsel': {'buyuk_panel'},
}


def test_a_kirpma_ve_harf_duyarsizlik(ortam):
    c, a, _ = ortam
    ids = {ad: ekle(a, ad, **dict(cols)) for ad, cols in KIRPMA.items()}
    geri = {v: k for k, v in ids.items()}
    yer = ','.join(str(i) for i in ids.values())
    con = db.baglan(a['DB'])
    try:
        for kod, beklenen in KIRPMA_BEKLENEN.items():
            bulunan = {geri[r[0]] for r in con.execute('SELECT id FROM kayitlar WHERE id IN (%s) AND %s' % (yer, panel.giris_sql(kod)))}
            assert bulunan == beklenen, (kod, bulunan ^ beklenen)
        for r in con.execute('SELECT * FROM kayitlar WHERE id IN (%s)' % yer):
            assert panel.gorselsiz_mi(r) == (geri[r['id']] in KIRPMA_BEKLENEN['gorselsiz']), geri[r['id']]
    finally:
        con.close()
    # panelde de: büyük harfli 'Panel' kaynağı giris=panel ile gelir
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='panel')
    assert satir('buyuk_panel') in html


# ================================================================ (b) liste ve adres
def test_b_kategori_giris_lead_secenegi(ortam):
    c, a, ids = ortam
    html = sayfa(c, durum='hepsi', donem='hepsi', kategori='giris:lead')
    assert gorunen(html) == {'leadA', 'leadB'}
    kutu = secim_kutusu(html)
    assert '<optgroup label="Giriş tipi">' in kutu
    grup = kutu.split('<optgroup label="Giriş tipi">')[1]
    assert kutu.rstrip().endswith('</optgroup>'), 'optgroup listenin sonunda olmalı'
    for deger, ad in (('giris:lead', 'Lead ID ile eklenenler (görselsiz)'), ('giris:gorselsiz', 'Görselsiz kayıtlar (Lead ID + panel)'),
                      ('giris:panel', 'Panelden eklenenler'), ('giris:gorsel', 'Görselli kayıtlar (fotoğraf / bağlantı)')):
        assert 'value="%s"' % deger in grup and ad in grup, deger
    assert re.search(r'<option value="giris:lead" selected>', grup)
    assert not re.search(r'<option value="giris:(gorselsiz|panel|gorsel)" selected>', grup)
    # "Tüm kategoriler" seçili değil (giriş tipi seçili görünür); kategori boş sayılır
    assert '<option value="" selected' not in kutu
    # Süzgeç notu ve kaldır bağlantısı
    m = re.search(r'<p class="rapor-suzgec-notu[^"]*" id="rapor-suzgec-notu">(.*?)</p>', html, re.S)
    assert m and 'Giriş tipi: Lead ID ile eklenenler' in m.group(1), m and m.group(1)
    kaldir = re.search(r'href="([^"]+)"[^>]*>kaldır<', m.group(1)).group(1)
    q = sorgu(kaldir)
    assert 'giris' not in q and 'kategori' not in q and q.get('durum') == ['hepsi'] and q.get('donem') == ['hepsi'], q
    # Liste her zaman otomatik gönderilir (seçim anında uygulanır)
    assert 'name="kategori" data-otomatik-gonder' in html


def test_b_adreste_giris_tek_basina_ve_kategori_ile_ve(ortam):
    c, a, ids = ortam
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='lead')
    assert gorunen(html) == {'leadA', 'leadB'}
    assert re.search(r'<option value="giris:lead" selected>', secim_kutusu(html))
    # kategori + giris: ikisi birden (VE); liste kategoriyi gösterir, giris gizli alanda taşınır
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='lead', kategori='DDS')
    assert gorunen(html) == {'leadA'}
    kutu = secim_kutusu(html)
    assert re.search(r'<option value="DDS" selected>', kutu) and not re.search(r'value="giris:[a-z]+" selected', kutu)
    assert '<input type="hidden" name="giris" value="lead">' in html
    m = re.search(r'id="rapor-suzgec-notu">(.*?)</p>', html, re.S)
    kaldir = re.search(r'href="([^"]+)"[^>]*>kaldır<', m.group(1)).group(1)
    q = sorgu(kaldir)
    assert 'giris' not in q and q.get('kategori') == ['DDS'], q
    # giris:… seçeneği giriş süzgecini değiştirir (gizli giris alanından önceliklidir)
    html = c.get('/kayitlar?durum=hepsi&donem=hepsi&boy=96&giris=lead&kategori=giris:panel').data.decode()
    assert gorunen(html) == {'panel_bos', 'panel_link'}
    # Geçersiz değer sessizce yok sayılır
    for deger in ('xyz', 'resim', ''):
        html = sayfa(c, durum='hepsi', donem='hepsi', giris=deger)
        assert gorunen(html) == set(TOHUM), deger
        assert 'id="rapor-suzgec-notu"' not in html
    html = sayfa(c, durum='hepsi', donem='hepsi', kategori='giris:yok')
    assert gorunen(html) == set(TOHUM)
    # Mevcut kategori süzgeci değişmedi
    assert gorunen(sayfa(c, durum='hepsi', donem='hepsi', kategori='DDS')) == {'leadA'}


# ================================================================ (c) sayaçlar
def test_c_sekme_sayaclari_ve_toplam(ortam):
    c, a, ids = ortam
    html = sayfa(c, durum='hepsi', donem='hepsi', kategori='giris:lead')
    assert (sayac(html, 'bekleyen'), sayac(html, 'onayli'), sayac(html, 'silinen'), sayac(html, 'hepsi')) == (1, 1, 0, 2)
    assert re.search(r'id="sonuc-sayi"><b>2</b> kayıt', html)
    # Sekme bağlantıları süzgeci taşır
    for d in ('bekleyen', 'onayli'):
        href = re.search(r'<a class="sekme[^"]*%s" href="([^"]+)"' % d, html).group(1)
        assert sorgu(href).get('kategori') == ['giris:lead'], href
    html = sayfa(c, durum='onayli', donem='hepsi', giris='gorselsiz')
    assert gorunen(html) == {'leadB'} and sayac(html, 'onayli') == 1
    # Sayfalama: boy=12 en küçük sayfa boyu değilse bile toplam süzgeçli sayıdır
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='gorsel')
    assert re.search(r'id="sonuc-sayi"><b>6</b> kayıt', html)
    # Telefon süzgeç düğmesi "N etkin" giriş tipini sayar
    assert re.search(r'Süzgeçler \(\d+ etkin\)', sayfa(c, durum='hepsi', giris='lead'))


# ================================================================ (d) dönem notu
def test_d_donem_notu(ortam):
    c, a, ids = ortam
    html = sayfa(c, durum='hepsi', kategori='giris:lead')   # varsayılan dönem: bu ay (kasım); Lead ID kayıtları ekimde
    assert gorunen(html) == set()
    m = re.search(r'<p class="bilgi donem-disi-not[^"]*"[^>]*id="donem-disi-giris">(.*?)</p>', html, re.S)
    assert m, 'giriş tipi dönem notu yok'
    metin = re.sub(r'<[^>]+>', '', m.group(1))
    assert 'Bu ay dışında 2 Lead ID ile eklenen kayıt var' in metin and 'Tümünü göster' in metin, metin
    q = sorgu(re.search(r'href="([^"]+)"', m.group(1)).group(1))
    assert q.get('donem') == ['hepsi'] and q.get('durum') == ['hepsi'] and q.get('kategori') == ['giris:lead'], q
    assert 'tarih1' not in q and 'tarih2' not in q
    # bağlantı iki kaydı da gösterir
    hepsi = c.get(re.search(r'href="([^"]+)"', m.group(1)).group(1).replace('&amp;', '&')).data.decode()
    assert gorunen(hepsi) == {'leadA', 'leadB'} and 'id="donem-disi-giris"' not in hepsi
    # Adreste giris=… ile de; Onay bekleyen sekmesinde iki not aynı sayıyı verir, yalnız giriş tipi notu gösterilir
    html = sayfa(c, giris='lead')
    assert 'id="donem-disi-bekleyen"' not in html and 'id="donem-disi-giris"' in html
    assert 'id="donem-disi-bekleyen"' in sayfa(c)  # giris yokken onay bekleyen notu eskisi gibi
    m = re.search(r'id="donem-disi-giris">(.*?)</p>', html, re.S)
    assert 'Bu ay dışında <b>1</b> Lead ID ile eklenen kayıt var' in m.group(1)
    q = sorgu(re.search(r'href="([^"]+)"', m.group(1)).group(1))
    assert q.get('giris') == ['lead'] and q.get('durum') == ['bekleyen'] and q.get('donem') == ['hepsi']
    # Diğer seçeneklerin adı küçük harf; dönem=hepsi iken not yok; giris yokken not yok
    m = re.search(r'id="donem-disi-giris">(.*?)</p>', sayfa(c, durum='hepsi', giris='gorselsiz'), re.S)
    assert m and 'Bu ay dışında <b>2</b> görselsiz kayıt var' in m.group(1), m and m.group(1)
    assert 'id="donem-disi-giris"' not in sayfa(c, durum='hepsi', donem='hepsi', giris='lead')
    assert 'id="donem-disi-giris"' not in sayfa(c, durum='hepsi')
    assert 'id="donem-disi-giris"' not in sayfa(c, durum='hepsi', giris='panel')  # dönem dışında panel kaydı yok
    # Seçili başka dönem
    m = re.search(r'id="donem-disi-giris">(.*?)</p>', sayfa(c, durum='hepsi', donem='bugun', giris='gorsel'), re.S)
    assert m and 'Seçili dönem dışında' in m.group(1)


# ================================================================ (e) Excel (bu görünüm)
def test_e_excel_bu_gorunum_yalniz_suzulenler(ortam):
    c, a, ids = ortam
    html = sayfa(c, durum='hepsi', donem='hepsi', kategori='giris:lead')
    m = re.search(r'<a class="btn" href="([^"]+)"[^>]*>Excel \(bu görünüm\)', html)
    assert m
    r = c.get(m.group(1).replace('&amp;', '&'))
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    personeller = {row[3] for row in wb['Kayıtlar'].iter_rows(min_row=2, values_only=True)}
    assert personeller == {'P_leadA', 'P_leadB'}, personeller
    bilgi = {row[0]: row[1] for row in wb['Bilgi'].iter_rows(values_only=True)}
    assert bilgi.get('Giriş tipi') == 'Lead ID ile eklenenler (görselsiz)', bilgi
    assert bilgi.get('Kategori') == 'Tüm kategoriler'
    r = c.get('/disa-aktar.xlsx', query_string={'kapsam': 'kayitlar', 'durum': 'hepsi', 'donem': 'hepsi', 'giris': 'panel', 'kategori': ''})
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    assert {row[3] for row in wb['Kayıtlar'].iter_rows(min_row=2, values_only=True)} == {'P_panel_bos', 'P_panel_link'}


# ================================================================ (f) API
def _anahtar(a, **kw):
    con = db.baglan(a['DB'])
    try:
        return aa.olustur(con, 'Dış panel', '*', olusturan='testadmin', **kw)[1]
    finally:
        con.close()


def test_f_api_giris_suzgeci(ortam):
    c, a, ids = ortam
    k = _anahtar(a, yalniz_onayli=False)
    H = {'Authorization': 'Bearer ' + k}
    geri = {v: kk for kk, v in ids.items()}

    def idler(qs):
        r = c.get('/api/v1/kayitlar', query_string=qs, headers=H)
        assert r.status_code == 200, (qs, r.status_code, r.data[:300])
        d = r.get_json()
        return {geri[x['id']] for x in d['kayitlar']}, d

    for kod, beklenen in BEKLENEN.items():
        bulunan, d = idler({'giris': kod, 'adet': 500})
        assert bulunan == beklenen, kod
        assert d['suzgec']['giris'] == kod
    assert idler({'giris': ' LEAD ', 'adet': 500})[0] == {'leadA', 'leadB'}  # baş/son boşluk ve harf
    # mevcut süzgeçlerle VE
    assert idler({'giris': 'gorselsiz', 'kaynak': 'panel'})[0] == {'panel_bos'}
    assert idler({'giris': 'lead', 'durum': 'onayli'})[0] == {'leadB'}
    assert idler({'giris': 'gorsel', 'kaynak': 'excel'})[0] == {'excel_resim'}
    assert idler({'giris': 'lead', 'lead_id': '3983764'})[0] == {'leadA'}
    assert idler({'giris': 'lead', 'tarih1': '2026-10-10'})[0] == {'leadA'}
    _, d = idler({'kaynak': 'panel'})
    assert 'giris' not in d['suzgec']
    r = c.get('/api/v1/kayitlar', query_string={'giris': 'resim'}, headers=H)
    assert r.status_code == 400
    hata = r.get_json()['hata']
    assert 'giris' in hata and 'lead' in hata and 'gorselsiz' in hata and 'panel' in hata and 'gorsel' in hata, hata
    # /personeller uygulamaz, uyari ile söyler
    assert 'giris' in api.PERSONELLER_UYGULANMAYAN
    r = c.get('/api/v1/personeller', query_string={'giris': 'lead'}, headers=H)
    assert r.status_code == 200 and 'giris' in r.get_json().get('uyari', '')


def test_f_belgeler(ortam):
    from pathlib import Path
    from app import api_kilavuz
    kok = Path(__file__).resolve().parents[1]
    belge = (kok / 'API_KULLANIM.md').read_text(encoding='utf-8')
    assert '`giris`' in belge and 'giris=lead' in belge
    uclar = {(u[0], u[1]): u for u in api_kilavuz.UCLAR}
    assert 'giris' in uclar[('GET', '/api/v1/kayitlar')][3]
    ornek = {o['kimlik']: o['metin'] for o in api_kilavuz.ornekler('http://x')}
    assert 'giris=lead' in ornek['curl'] and 'giris=lead' in ornek['powershell']
    kilavuz = (kok / 'FIRMA_KILAVUZU.md').read_text(encoding='utf-8')
    assert 'Giriş tipi' in kilavuz and 'Lead ID ile eklenenler' in kilavuz


# ================================================================ (g) görünümler
def test_g_tablo_lead_satiri_ve_galeri(ortam):
    c, a, ids = ortam
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='lead', gorunum='tablo')
    m = re.search(r'<td class="k-uye"[^>]*>(.*?)</td>', html.split(satir('leadA'))[1], re.S)
    assert m and 'U-A' in m.group(1) and re.search(r'<small class="k-lead"[^>]*>Lead 3983764</small>', m.group(1)), m and m.group(1)
    # lead_id boş kayıtta ikinci satır yok
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='panel', gorunum='tablo')
    assert 'class="k-lead"' not in html
    # Galeri: görselsiz kayıt kartla aynı yer tutucuyu gösterir
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='lead', gorunum='galeri')
    assert html.count('<div class="gorsel-yok-kutu">Görsel yok</div>') == 2
    assert html.count('class="kayit galeri-kart') == 2
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='lead', gorunum='kart')
    assert html.count('<span class="gorsel-yok-yazi">Görsel yok</span>') == 2 and 'Lead 3983764' in html
    # Kayıt penceresi değişmedi (giriş tipi metni)
    d = c.get('/kayit/%d' % ids['leadA']).get_json()
    assert d['gorselsiz'] is True


# ================================================================ (h) rol kapsamı
def _hesap(a, ad, yetki):
    kullanicilar.ekle(a, ad, yetki, PW); kullanicilar.guncelle(a, ad, sifre_degistir=0, iki_adim_zorunlu=0)


def _giris(c, ad):
    c.post('/cikis', data={'csrf': csrf(c)})
    r = login(c, ad)
    assert r.status_code == 302, ad


def test_h_proje_kullanicisi_kapsami(ortam):
    c, a, ids = ortam
    pa = ekle(a, 'pa_lead', proje='PA', giris_tipi='yazili', lead_id='55', tarih=EKIM)
    _hesap(a, 'yalniz_of', 'OF:oku,gorsel,kt')
    _giris(c, 'yalniz_of')
    html = sayfa(c, durum='hepsi', donem='hepsi', kategori='giris:lead')
    assert gorunen(html) == {'leadA', 'leadB'} and 'P_pa_lead' not in html
    assert '<optgroup label="Giriş tipi">' in secim_kutusu(html)
    html = sayfa(c, durum='hepsi', kategori='giris:lead')
    m = re.search(r'id="donem-disi-giris">(.*?)</p>', html, re.S)
    assert m and '<b>2</b>' in m.group(1)  # PA'daki Lead ID kaydı sayılmaz
    # Kategori kapsamı: OF'de yalnız DDS
    _hesap(a, 'kapsamli', 'OF:oku,gorsel,kt;PA:oku,gorsel,kt')
    con = db.baglan(a['DB'])
    with db.transaction(con):
        kullanicilar.kategori_kapsami_yaz(con, 'kapsamli', {'OF': {'dds'}}, 'test')
    con.close()
    _giris(c, 'kapsamli')
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='lead')
    assert gorunen(html) == {'leadA'} and 'P_pa_lead' in html
    assert sayac(html, 'hepsi') == 2
    html = sayfa(c, durum='hepsi', donem='hepsi', giris='gorsel')
    assert gorunen(html) == set()  # OF'deki görselli kayıtlar CVPS: kapsam dışı
    assert '<optgroup label="Giriş tipi">' in secim_kutusu(html)
    assert pa
