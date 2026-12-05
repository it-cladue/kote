# -*- coding: utf-8 -*-
"""2.5.4 (K1) — Panelden kanıt eklemede "Görsel bağlantısı" artık isteğe bağlı.

Görselsiz SMS kaydı (link=NULL, link_turu=NULL) her yerde güvenli bir nesnedir: form (JSON ve düz form), yalnız
ikinci alan doluysa birinci görsel sayılması, mükerrer uyarısı, kayıt penceresi JSON'u, liste / galeri / kart, Excel,
API, Gyazo dönüştürme (kibar ret), personel profili, düzeltme talebiyle görsel ekleme, "Düzenle" ile görsel ekleme,
denetim sayfası ve Bekleyen onaylar. Hiçbir yer 500 vermez, 'None' ya da boş <a> göstermez."""
import io
import json
import os
import re
import subprocess
import threading
from pathlib import Path

import openpyxl
import pytest

from app import api, db, panel
from tests.test_web import web, login  # noqa: F401
from tests.test_personel_ozet_234 import anahtar, B, _playwright_var
from tests.test_panel_kanit_ekle_236 import (GYAZO, GYAZO2, SNAPPARK, XHR, csrf, gonder, hesap, istemci, jeton,
                                             kayit, kayit_sayisi, satirlar)


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    monkeypatch.delenv('PANEL_EKLEME_KATEGORI', raising=False)
    monkeypatch.delenv('API_ACIK', raising=False)
    monkeypatch.delenv('GYAZO_TOKEN', raising=False)
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def gorselsiz(k, **alanlar):
    """Görsel bağlantısı boş panel kaydı; kayıt numarası döner."""
    alanlar.setdefault('link', '')
    r = gonder(k, **alanlar)
    assert r.status_code == 200 and r.json['ok'], r.json
    return r.json['id']


def temiz_html(html):
    """'None' ve boş bağlantı (<a> içi boş ya da href'siz) yok."""
    assert '>None<' not in html and '"None"' not in html and ' None ' not in html and 'None</' not in html
    # Boş dış bağlantı yok (sayfa iskeletindeki, JS'in dolduracağı gizli bağlantılar sayılmaz).
    bos = re.search(r'<a\b[^>]*href="https?:[^"]*"[^>]*>\s*</a>', html)
    assert not bos, bos.group(0)
    assert not re.search(r'href="(None)?"', html)


# ---------------------------------------------------------------- 1. form

def test_gorselsiz_json_gonderimi_kayit_olusturur(web):
    c, a = web
    hesap(a, 'lider', 'OF:oku,kt')
    k = istemci('lider')
    r = gonder(k, link='', personel='GORSELSIZ.1', onayli='1')
    assert r.status_code == 200 and r.json['ok'], r.json
    kid = r.json['id']
    k_ = kayit(a, kid)
    assert (k_['link'], k_['link_turu'], k_['gorsel2'], k_['gorsel_dosya'], k_['gorsel2_dosya']) == (None, None, None, None, None)
    assert (k_['personel'], k_['kategori'], k_['kaynak'], k_['kt']) == ('GORSELSIZ.1', 'SMS', 'panel', 1)
    # Denetim: link_turu null; satır okunabilir JSON.
    den = satirlar(a, "SELECT yeni FROM denetim WHERE islem='panel_kanit_ekle'")
    assert len(den) == 1 and json.loads(den[0]['yeni'])['link_turu'] is None


def test_yalniz_personel_dolu_duz_form(web):
    """Her şey boş, yalnız Personel dolu: düz form gönderimi de kabul edilir (yönlendirme)."""
    c, a = web
    k = istemci()
    r = k.post('/kayit/yeni', data=dict(csrf=csrf(k), jeton=jeton(k), proje='OF', link='', gorsel2='', personel='YALNIZ.PERSONEL',
                                        uye_id='', ana_uye_id='', lead_id='', tip='', aciklama=''))
    assert r.status_code == 302, r.data[:500]
    assert kayit_sayisi(a) == 1
    k_ = satirlar(a, 'SELECT * FROM kayitlar')[0]
    assert (k_['link'], k_['link_turu'], k_['personel'], k_['uye_id'], k_['aciklama']) == (None, None, 'YALNIZ.PERSONEL', None, None)
    # Personel yine zorunlu.
    r = gonder(k, link='', personel='')
    assert r.status_code == 400 and 'personel' in r.json['hatalar'] and 'link' not in r.json['hatalar']


@pytest.mark.parametrize('link,parca', [
    ('http://gyazo.com/0123456789abcdef0123456789abcdef', 'https://'),
    ('https://evil.example.com/0123456789abcdef0123456789abcdef', 'Yalnız şu adreslerin'),
    ('https://gyazo.com/kisa', 'görsel kimliği'),
])
def test_baglanti_verilirse_yine_dogrulanir(web, link, parca):
    c, a = web
    r = gonder(istemci(), link=link)
    assert r.status_code == 400 and parca in r.json['hatalar']['link'], r.json
    assert kayit_sayisi(a) == 0


def test_yalniz_ikinci_alan_dolu_birinci_gorsel_olur(web):
    c, a = web
    k = istemci()
    kid = gorselsiz(k, gorsel2=SNAPPARK)
    k_ = kayit(a, kid)
    assert (k_['link'], k_['link_turu'], k_['gorsel2']) == (SNAPPARK, 'snappark', None)
    assert json.loads(satirlar(a, "SELECT yeni FROM denetim WHERE islem='panel_kanit_ekle'")[0]['yeni'])['link_turu'] == 'snappark'
    # İkinci alandaki hatalı bağlantı yine ikinci alanın hatasıdır.
    r = gonder(k, link='', gorsel2='http://i.gyazo.com/x.png')
    assert r.status_code == 400 and 'https://' in r.json['hatalar']['gorsel2'] and 'link' not in r.json['hatalar']


def test_form_isaretleri_zorunlu_degil(web):
    c, a = web
    html = istemci().get('/kayit/yeni').get_data(as_text=True)
    etiket = html.split('for="ekle-link"', 1)[1].split('</label>', 1)[0]
    assert 'class="zorunlu"' not in etiket and ' required' not in etiket.split('<input', 1)[1].split('>', 1)[0]
    assert '(isteğe bağlı)' in etiket
    assert 'görsel isteğe bağlıdır' in etiket
    js = (panel.app.root_path + '/static/panel.js')
    metin = open(js, encoding='utf-8').read()
    assert 'ekleLinkHatasi(link,false,hostlar)' in metin and 'ekleLinkHatasi(link,true,hostlar)' not in metin


# ---------------------------------------------------------------- 2. mükerrer uyarısı

def test_mukerrer_uyarisi_gorselli_ve_gorselsiz(web):
    c, a = web
    k = istemci()
    ilk = gonder(k, link=GYAZO, uye_id='111').json['id']
    # Görselli: aynı bağlantı yine uyarır.
    r = gonder(k, link=GYAZO, uye_id='999', yine_de=None)
    assert r.status_code == 409 and 'Bu bağlantı' in r.json['hata'] and ('#%d' % ilk) in r.json['hata']
    # Görselsiz ve üye ID'siz: uyarı yok, çökme yok.
    r = gonder(k, link='', uye_id='', yine_de=None)
    assert r.status_code == 200 and r.json['ok'], r.json
    # Görselsiz ama aynı üye ID: üye ID ölçütü sürer.
    r = gonder(k, link='', uye_id='111', yine_de=None)
    assert r.status_code == 409 and 'Bu üye ID' in r.json['hata']
    # İkinci görselsiz kayıt da (boş bağlantı) önceki görselsizle 'aynı bağlantı' sayılmaz.
    r = gonder(k, link='', uye_id='', yine_de=None)
    assert r.status_code == 200 and r.json['ok'], r.json


# ---------------------------------------------------------------- 3. görünümler

def test_kayit_penceresi_liste_galeri_kart(web):
    c, a = web
    hesap(a, 'lider', 'OF:oku,kt'); hesap(a, 'okucu', 'OF:oku')
    kid = gorselsiz(istemci('lider'), personel='GORSELSIZ.P', onayli=None)
    for ad in ('lider', 'okucu', 'testadmin'):
        k = istemci(ad)
        d = k.get('/kayit/%d' % kid, headers=XHR).json
        assert d['link'] is None and d['dis_link'] is None and d['gorsel_var'] is False and d['gorsel2_var'] is False
        assert d['gorselsiz'] is True and d['gorsel_kaynak'] == 'yok'
        # 2.6.0-Q: Gyazo eylem izni yalnız süperadmin ve sahipte (görselsiz kayıtta sunucu görseli yok, yükleme düğmesi çıkmaz)
        assert d['izin_gyazo'] is (ad == 'testadmin') and not d.get('gyazo_sunucu_gorsel')
        for gorunum in ('tablo', 'galeri', 'kart'):
            r = k.get('/kayitlar?durum=hepsi&gorunum=' + gorunum)
            assert r.status_code == 200, (ad, gorunum)
            html = r.get_data(as_text=True)
            assert ('data-id="%d"' % kid) in html
            temiz_html(html)
        assert k.get('/gorsel/%d' % kid).status_code == 404
        assert k.get('/kucuk/%d' % kid).status_code == 404
    # Konuşma (yorum / soru) görselsiz kayıtta da çalışır.
    lider = istemci('lider')
    r = lider.post('/kayit/%d/yorum' % kid, data=dict(csrf=csrf(lider), yorum='Görsel nerede?'), headers=XHR)
    assert r.status_code == 200 and r.json['ok'], r.json
    assert any(y.get('metin') == 'Görsel nerede?' or 'Görsel nerede?' in json.dumps(y, ensure_ascii=False)
               for y in lider.get('/kayit/%d' % kid, headers=XHR).json.get('yorumlar') or [])
    # Görselli kayıt için "gorselsiz" yanlış.
    kid2 = gonder(istemci(), link=GYAZO).json['id']
    assert istemci().get('/kayit/%d' % kid2, headers=XHR).json['gorselsiz'] is False
    # Pencere yer tutucusu Türkçe ve açık.
    metin = open(panel.app.root_path + '/static/panel.js', encoding='utf-8').read()
    assert 'Bu kayıtta görsel yok' in metin and 'panelden görselsiz eklendi' in metin
    # Liste satırı "Görsel yok" der.
    html = istemci().get('/kayitlar?durum=hepsi&gorunum=tablo').get_data(as_text=True)
    satir = html.split('data-id="%d"' % kid, 1)[1].split('</tr>', 1)[0]
    assert 'Görsel yok' in satir


def test_bekleyen_ve_ana_sayfa(web):
    c, a = web
    hesap(a, 'lider', 'OF:oku,kt'); hesap(a, 'ekleyen', 'OF:oku,duzenle')
    kid = gorselsiz(istemci('ekleyen'), onayli=None)
    for url in ('/bekleyen', '/', '/bildirimler', '/kayitlar?durum=bekliyor'):
        r = istemci('lider').get(url)
        assert r.status_code == 200, url
        temiz_html(r.get_data(as_text=True))
    assert ('data-id="%d"' % kid) in istemci('lider').get('/bekleyen').get_data(as_text=True)


# ---------------------------------------------------------------- 4. Excel / CSV / API

def test_excel_csv_ve_api(web):
    c, a = web
    k = istemci()
    kid = gorselsiz(k, personel='EXCEL.GORSELSIZ')
    wb = openpyxl.load_workbook(io.BytesIO(k.get('/disa-aktar.xlsx?durum=hepsi').data))
    ws = wb['Kayıtlar']
    baslik = [x.value for x in ws[1]]
    satirlar_ = [dict(zip(baslik, row)) for row in ws.iter_rows(min_row=2, values_only=True)]
    satir = [s for s in satirlar_ if s['Kayıt ID'] == kid][0]
    assert satir['Görsel bağlantısı'] in (None, '') and satir['2. görsel bağlantısı'] in (None, '')
    assert all(v != 'None' for v in satir.values())
    for url in ('/rapor/personel.csv?donem=hepsi&durum=hepsi', '/rapor/personel.xlsx?donem=hepsi&durum=hepsi', '/denetim.csv'):
        r = k.get(url)
        assert r.status_code == 200, url
    assert 'EXCEL.GORSELSIZ' in k.get('/rapor/personel.csv?donem=hepsi&durum=hepsi').get_data(as_text=True)
    _, key = anahtar(a, '*', yalniz_onayli=False, sql_izni=True, gorsel_izni=True)
    js = c.get('/api/v1/kayitlar?durum=hepsi', headers=B(key)).json
    x = [r for r in js['kayitlar'] if r['id'] == kid][0]
    assert 'link' in x and x['link'] is None and x['link_turu'] is None
    tek = c.get('/api/v1/kayit/%d' % kid, headers=B(key))
    assert tek.status_code == 200 and tek.json['kayit']['link'] is None
    g = c.get('/api/v1/gorsel/%d' % kid, headers=B(key))
    assert g.status_code == 404 and 'görseli yok' in g.json['hata']


def test_veri_aktarimi_satiri(web):
    from app import veri_aktarimi
    c, a = web
    kid = gorselsiz(istemci())
    con = db.baglan(a['DB'])
    try:
        r = con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone()
        assert veri_aktarimi._gorsel_bul(panel.COZUCU, r, False) == (None, '')
        assert veri_aktarimi._gorsel_bul(panel.COZUCU, r, True) == (None, '')
    finally:
        con.close()


# ---------------------------------------------------------------- 5. Gyazo dönüştürme

def test_gyazo_donusumu_kibarca_reddedilir(web, monkeypatch):
    c, a = web
    monkeypatch.setenv('GYAZO_TOKEN', 'test-token')
    k = istemci()
    kid = gorselsiz(k)
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    r = k.post('/kayit/%d/gyazo' % kid, data=dict(csrf=csrf(k), surum=d['surum']), headers=XHR)
    assert r.status_code == 400 and r.json['ok'] is False
    assert 'Bu kayıtta görsel yok' in r.json['hata']
    assert satirlar(a, 'SELECT COUNT(*) n FROM donusum_isleri')[0]['n'] == 0
    assert k.get('/kayit/%d/gyazo-durum' % kid, headers=XHR).status_code == 200


# ---------------------------------------------------------------- 6. profil

def test_profil_sayfasi_gorselsiz_telegram_kaydi(web):
    c, a = web
    con = db.baglan(a['DB'])
    with db.transaction(con):
        kid = con.execute("INSERT INTO kayitlar(anahtar,proje,personel,kategori,kaynak,giris_tipi,ekleyen_id,ekleyen_ad,ekleyen_guven,tarih,guncelleme) "
                          "VALUES('tg:1:5001:1','OF','TG.GORSELSIZ','SMS','telegram','yazili','5001','tgkisi','telegram',?,?)",
                          (db.simdi(), db.simdi())).lastrowid
    con.close()
    k = istemci()
    r = k.get('/telegram/kullanici/5001/kanitlar')
    assert r.status_code == 200
    html = r.get_data(as_text=True)
    assert 'TG.GORSELSIZ' in html
    temiz_html(html)
    assert k.get('/kayit/%d' % kid, headers=XHR).json['gorselsiz'] is True


# ---------------------------------------------------------------- 7. sonradan görsel ekleme

def test_duzeltme_talebiyle_gorsel_eklenir(web):
    c, a = web
    hesap(a, 'lider', 'OF:oku,kt')
    kid = gorselsiz(istemci('lider'))
    lider = istemci('lider')
    r = lider.post('/kayit/%d/talep' % kid, data=dict(csrf=csrf(lider), tur='gorsel', yeni_link=GYAZO, sebep='Görsel sonradan bulundu.'), headers=XHR)
    assert r.status_code == 200, r.data
    tid = r.json['talep']
    admin = istemci()
    r = admin.post('/talep/%d/uygula' % tid, data=dict(csrf=csrf(admin), surum=str(kayit(a, kid)['surum'])), headers=XHR)
    assert r.status_code == 200, r.data
    k_ = kayit(a, kid)
    assert (k_['link'], k_['link_turu']) == (GYAZO, 'gyazo')
    d = admin.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gorselsiz'] is False and d['dis_link'] == GYAZO
    # Görselsiz kayda "2. görsel" talebi: ana görsel olarak yazılır (ikinci görsel tek başına kalmaz).
    kid2 = gorselsiz(istemci('lider'))
    r = lider.post('/kayit/%d/talep' % kid2, data=dict(csrf=csrf(lider), tur='gorsel', gorsel_alan='gorsel2', yeni_link=SNAPPARK, sebep='Görsel.'), headers=XHR)
    assert r.status_code == 200, r.data
    r = admin.post('/talep/%d/uygula' % r.json['talep'], data=dict(csrf=csrf(admin), surum=str(kayit(a, kid2)['surum'])), headers=XHR)
    assert r.status_code == 200, r.data
    k_ = kayit(a, kid2)
    assert (k_['link'], k_['link_turu'], k_['gorsel2']) == (SNAPPARK, 'snappark', None)


def test_duzenle_ile_gorsel_eklenir(web):
    c, a = web
    hesap(a, 'duzenleyen', 'OF:oku,duzenle'); hesap(a, 'lider', 'OF:oku,kt')
    kid = gorselsiz(istemci('lider'), personel='DUZENLE.P')
    k = istemci('duzenleyen')
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gorsel_eklenebilir'] is True
    # Hatalı bağlantı: Türkçe 400, kayıt değişmez.
    r = k.post('/kayit/%d/duzenle' % kid, data=dict(csrf=csrf(k), surum=d['surum'], personel='DUZENLE.P', link='http://gyazo.com/x'), headers=XHR)
    assert r.status_code == 400 and 'https://' in r.json['hata']
    assert kayit(a, kid)['link'] is None
    # Boş bağlantı: görsel eklenmez, diğer alanlar düzenlenir.
    r = k.post('/kayit/%d/duzenle' % kid, data=dict(csrf=csrf(k), surum=d['surum'], personel='DUZENLE.Q', link=''), headers=XHR)
    assert r.status_code == 200 and r.json['degisiklik'] is True
    assert (kayit(a, kid)['personel'], kayit(a, kid)['link']) == ('DUZENLE.Q', None)
    # Geçerli bağlantı: görsel eklenir, işlem geçmişine yazılır.
    surum = kayit(a, kid)['surum']
    r = k.post('/kayit/%d/duzenle' % kid, data=dict(csrf=csrf(k), surum=surum, personel='DUZENLE.Q', link=GYAZO2), headers=XHR)
    assert r.status_code == 200 and r.json['degisiklik'] is True, r.json
    k_ = kayit(a, kid)
    assert (k_['link'], k_['link_turu'], k_['gorsel_dosya']) == (GYAZO2, 'gyazo', None)
    den = satirlar(a, "SELECT eski,yeni FROM denetim WHERE islem='duzenle' AND anahtar=? ORDER BY id", k_['anahtar'])
    assert json.loads(den[-1]['yeni'])['link'] == GYAZO2 and json.loads(den[-1]['eski'])['link'] is None
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gorselsiz'] is False and d['gorsel_eklenebilir'] is False and d['dis_link'] == GYAZO2
    # Görseli olan kayıtta Düzenle görseli değiştirmez (talep yolu): 400.
    r = k.post('/kayit/%d/duzenle' % kid, data=dict(csrf=csrf(k), surum=k_['surum'], link=GYAZO), headers=XHR)
    assert r.status_code == 400 and 'düzeltme talebi' in r.json['hata']
    assert kayit(a, kid)['link'] == GYAZO2
    # Düzenleme yetkisi olmayan (yalnız kt): Düzenle zaten 403.
    lider = istemci('lider')
    kid3 = gorselsiz(lider)
    r = lider.post('/kayit/%d/duzenle' % kid3, data=dict(csrf=csrf(lider), surum=kayit(a, kid3)['surum'], link=GYAZO), headers=XHR)
    assert r.status_code == 403 and kayit(a, kid3)['link'] is None
    # Pencerede düzenleme formunda görsel alanı var (yalnız görselsiz kayıtta gösterilir).
    html = istemci().get('/kayitlar?durum=hepsi').get_data(as_text=True)
    assert 'id="m-duzenle-link"' in html


def test_telegram_gorselli_kayitta_duzenle_baglanti_kabul_etmez(web):
    """Eski / Telegram kaydı yerel dosyalıysa (link boş olsa bile) Düzenle ile bağlantı eklenmez."""
    from tests.test_web import seed
    c, a = web
    kid = seed(a)
    k = istemci()
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gorsel_eklenebilir'] is False and d['gorselsiz'] is False
    r = k.post('/kayit/%d/duzenle' % kid, data=dict(csrf=csrf(k), surum=d['surum'], link=GYAZO), headers=XHR)
    assert r.status_code == 400
    assert kayit(a, kid)['link'] is None


def test_lider_icin_talep_yolu_gosterilir(web):
    """Düzenle yetkisi olmayan takım lideri (OF:oku,kt) pencerede görsel eklemenin yolunu görür: düzeltme talebi."""
    from app import talep
    c, a = web
    hesap(a, 'lider', 'OF:oku,kt')
    kid = gorselsiz(istemci('lider'))
    d = istemci('lider').get('/kayit/%d' % kid, headers=XHR).json
    assert d['gorselsiz'] is True and d['gorsel_eklenebilir'] is False and d['talep_olur'] is True
    assert talep.TURLER['gorsel'] == 'Görseli değiştir / ekle'
    tur = [t for t in d['talep_turleri'] if t['kod'] == 'gorsel'][0]
    assert tur['ad'] == 'Görseli değiştir / ekle'
    metin = open(panel.app.root_path + '/static/panel.js', encoding='utf-8').read()
    yer = metin.split('function gorselPlaceholder', 1)[1].split('function gorselGoster', 1)[0]
    assert 'k.talep_olur' in yer and '“Düzeltme talebi aç”' in yer and '“Görseli değiştir / ekle”' in yer


def test_giris_tipi_gorselsiz_panel_kaydi(web):
    """Görselsiz panel kaydı 'Panel (görselsiz)'; bağlantılı panel kaydı eskisi gibi 'Panel (bağlantı)'."""
    c, a = web
    k = istemci()
    kid = gorselsiz(k, personel='GIRIS.YOK')
    kid2 = gonder(k, link=GYAZO, personel='GIRIS.VAR').json['id']
    assert k.get('/kayit/%d' % kid, headers=XHR).json['giris_tipi_metni'] == 'Panel (görselsiz)'
    assert k.get('/kayit/%d' % kid2, headers=XHR).json['giris_tipi_metni'] == 'Panel (bağlantı)'
    wb = openpyxl.load_workbook(io.BytesIO(k.get('/disa-aktar.xlsx?durum=hepsi').data))
    ws = wb['Kayıtlar']
    baslik = [x.value for x in ws[1]]
    satir = {r[0]: dict(zip(baslik, r)) for r in ws.iter_rows(min_row=2, values_only=True)}
    assert satir[kid]['Giriş tipi'] == 'Panel (görselsiz)' and satir[kid2]['Giriş tipi'] == 'Panel (bağlantı)'


def test_telegram_yazili_kayitta_duzenle_gorsel_alani_yok(web):
    """Düzenle ile görsel ekleme yalnız panel kaydı içindir; Telegram'dan yazılı gelen eski kayıt eskisi gibi kalır."""
    c, a = web
    con = db.baglan(a['DB'])
    with db.transaction(con):
        kid = con.execute("INSERT INTO kayitlar(anahtar,proje,personel,kategori,kaynak,giris_tipi,ekleyen_id,ekleyen_ad,ekleyen_guven,tarih,guncelleme) "
                          "VALUES('tg:1:5002:1','OF','TG.YAZILI','SMS','telegram','lead','5002','tgkisi','telegram',?,?)",
                          (db.simdi(), db.simdi())).lastrowid
    con.close()
    k = istemci()
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    assert d['gorselsiz'] is True and d['gorsel_eklenebilir'] is False
    r = k.post('/kayit/%d/duzenle' % kid, data=dict(csrf=csrf(k), surum=d['surum'], personel='TG.YAZILI', link=GYAZO), headers=XHR)
    assert r.status_code == 400 and 'düzeltme talebi' in r.json['hata']
    assert kayit(a, kid)['link'] is None


def test_hatali_formda_ikinci_alan_yerinde_kalir(web):
    """Başka alan hatalıyken yalnız 2. alana yazılan bağlantı yeniden çizilen formda 2. alanda kalır."""
    c, a = web
    k = istemci()
    r = k.post('/kayit/yeni', data=dict(csrf=csrf(k), jeton=jeton(k), proje='OF', link='', gorsel2=SNAPPARK, personel=''))
    assert r.status_code == 400
    html = r.get_data(as_text=True)
    alan1 = re.search(r'<input id="ekle-link"[^>]*>', html).group(0)
    alan2 = re.search(r'<input id="ekle-gorsel2"[^>]*>', html).group(0)
    assert 'value=""' in alan1 and ('value="%s"' % SNAPPARK) in alan2
    # JSON yolunda da hata yanıtı ikinci alanı birinciye taşımaz; hatasız gönderimde taşınır (ayrı test).
    assert kayit_sayisi(a) == 0


def test_form_ipucu_kategori_adini_kullanir(web, monkeypatch):
    monkeypatch.setenv('PANEL_EKLEME_KATEGORI', 'Kısa Mesaj')
    html = istemci().get('/kayit/yeni').get_data(as_text=True)
    ipucu = html.split('id="ekle-link-ipucu"', 1)[1].split('</small>', 1)[0]
    assert 'Kısa Mesaj kanıtında görsel isteğe bağlıdır' in ipucu and 'SMS' not in ipucu


# ---------------------------------------------------------------- 8. denetim

def test_denetim_sayfasi(web):
    c, a = web
    k = istemci()
    gorselsiz(k)
    for url in ('/denetim', '/denetim?islem=panel_kanit_ekle', '/'):
        r = k.get(url)
        assert r.status_code == 200, url
        temiz_html(r.get_data(as_text=True))
    assert 'Panelden kanıt' in k.get('/denetim').get_data(as_text=True)


def test_belge():
    yol = Path(__file__).resolve().parents[1] / 'DEGISIKLIKLER_v2.5.4-K1.md'
    metin = yol.read_text(encoding='utf-8')
    for parca in ('isteğe bağlı', 'Görsel yok', 'Excel', 'API', 'Düzenle', '## Koordinatör için', 'Zorunlu alanlar artık yalnız',
                  'Panel (görselsiz)', 'Görseli değiştir / ekle'):
        assert parca in metin, parca
    assert '(eskisi gibi)' not in metin.split('Zorunlu alan', 1)[1].split('\n', 1)[0]


# ---------------------------------------------------------------- 9. tarayıcı

@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_gorselsiz_kanit_ve_duzenle(web, tmp_path):
    from waitress.server import create_server
    c, a = web
    hesap(a, 'lider', 'OF:oku,kt')
    lkid = gorselsiz(istemci('lider'), personel='LIDER.GORSELSIZ', onayli=None)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    try:
        ekran = os.environ.get('KP_EKRAN_KLASOR', '/tmp/kanit-ekran/p254-k1')
        Path(ekran).mkdir(parents=True, exist_ok=True)
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASOR=ekran, LIDER_KAYIT=str(lkid))
        betik = Path(__file__).with_name('v254_k1_gorselsiz_tarayici.js')
        r = subprocess.run(['node', str(betik)], capture_output=True, text=True, timeout=300, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
    kid = int(re.search(r'KAYIT (\d+)', r.stdout).group(1))
    k_ = kayit(a, kid)
    assert (k_['personel'], k_['link'], k_['link_turu']) == ('GORSELSIZ.TARAYICI', 'https://gyazo.com/fedcba9876543210fedcba9876543210', 'gyazo')


def test_gyazo_anahtarsiz_sunucuda_da_gorsel_yok_der(web, monkeypatch):
    """GYAZO_TOKEN tanımlı olmayan sunucuda görselsiz kayda dönüştürme isteği 'anahtar yok' değil 'bu kayıtta görsel yok' der."""
    c, a = web
    monkeypatch.delenv('GYAZO_TOKEN', raising=False)
    k = istemci()
    kid = gorselsiz(k)
    d = k.get('/kayit/%d' % kid, headers=XHR).json
    r = k.post('/kayit/%d/gyazo' % kid, data=dict(csrf=csrf(k), surum=d['surum']), headers=XHR)
    assert r.status_code == 400 and 'Bu kayıtta görsel yok' in r.json['hata']
