# -*- coding: utf-8 -*-
"""2.6.0-P — Ara kutusunda personel kodu tam eşleşmesi.

Kural: q kırpılır; yalnız rakamsa ve görünürlük tabanında (seçili projeler + gizli/kapsam koşulu; sekme, dönem, silindi ve
kt koşulları HARİÇ) kırpılmış personeli q'ya eşit en az bir kayıt varsa yalnız o personelin kayıtları gelir. Yoksa eski 8
sütunlu parça araması sürer. 'arama=genis' tam eşleşmeyi kapatır. '0115' ile '115' ayrıdır.
API q'su değişmez: tests/test_v255_api_personel.py:108-109 bu sözleşmeyi zaten sabitler."""
import io
import re
import time

import openpyxl

from app import db, kullanicilar
from tests.test_web import web, login  # noqa: F401

PW = 'Test-Password-123!'


def ekle(a, **cols):
    cols.setdefault('proje', 'OF'); cols.setdefault('anahtar', 'p260:' + str(time.time_ns()))
    cols.setdefault('tarih', db.simdi())
    c = db.baglan(a['DB'])
    with db.transaction(c):
        kid = c.execute('INSERT INTO kayitlar(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')', list(cols.values())).lastrowid
    c.close(); return kid


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, PW); kullanicilar.guncelle(a, ad, sifre_degistir=0, iki_adim_zorunlu=0)


def satir_idleri(html):
    return {int(x) for x in re.findall(r'<tr class="kayit [^"]*" data-id="(\d+)"', html)}


def sayac(html, durum):
    return int(re.search(r'id="sayac-%s">(\d+)<' % durum, html).group(1))


def tohum(a):
    return dict(
        p115=ekle(a, personel='115', aciklama='asıl'),
        p1150=ekle(a, personel='1150'),
        p2115=ekle(a, personel='2115'),
        u115=ekle(a, personel='77', uye_id='U115'),
        x115=ekle(a, personel='78', aciklama='x115 notu'),
    )


def test_rakam_tam_personel_eslesir_yalniz_o_personel(web):
    c, a = web; login(c); ids = tohum(a)
    html = c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)
    assert satir_idleri(html) == {ids['p115']}
    assert '(personel kodu — tam eşleşme)' in html and 'id="arama-genis"' in html and 'Tüm alanlarda ara' in html
    genis = re.search(r'id="arama-genis" href="([^"]+)"', html).group(1).replace('&amp;', '&')
    assert 'arama=genis' in genis and 'q=115' in genis
    # "Aramayı temizle" q ve arama'yı birlikte kaldırır
    temizle = re.search(r'href="([^"]+)" class="arama-temizle"', html).group(1).replace('&amp;', '&')
    assert 'q=' not in temizle and 'arama=' not in temizle
    # boşluklu yazım: q kırpılır
    assert satir_idleri(c.get('/kayitlar?durum=hepsi&q=+115+').get_data(as_text=True)) == {ids['p115']}


def test_eslesme_yoksa_parca_aramasi(web):
    c, a = web; login(c); tohum(a)
    u = ekle(a, personel='12', uye_id='00990')
    html = c.get('/kayitlar?durum=hepsi&q=99').get_data(as_text=True)
    assert u in satir_idleri(html) and '(personel kodu' not in html and 'id="arama-genis"' not in html
    assert 'Arama: <b>99</b>' in html


def test_harfli_q_eskisi_gibi(web):
    c, a = web; login(c); ids = tohum(a)
    h = ekle(a, personel='EYL01', aciklama='ekran görüntüsü')
    for q in ('EYL01', 'ekran', 'eyl'):
        html = c.get('/kayitlar?durum=hepsi&q=' + q).get_data(as_text=True)
        assert h in satir_idleri(html) and '(personel kodu' not in html, q
    # harf içeren q tam eşleşmeye girmez: parça araması
    assert satir_idleri(c.get('/kayitlar?durum=hepsi&q=x115').get_data(as_text=True)) == {ids['x115']}


def test_arama_genis_kacisi(web):
    c, a = web; login(c); ids = tohum(a)
    html = c.get('/kayitlar?durum=hepsi&q=115&arama=genis').get_data(as_text=True)
    assert satir_idleri(html) == set(ids.values())
    assert '(tüm alanlarda)' in html and 'Yalnız personel kodu' in html and 'id="arama-genis"' not in html
    # sekme/görünüm bağlantıları (url_degistir) arama=genis taşır; süzgeç formu gizli alan olarak TAŞIMAZ
    sekme = re.search(r'class="sekme [^"]*bekleyen[^"]*" href="([^"]+)"', html).group(1).replace('&amp;', '&')
    assert 'arama=genis' in sekme
    form = html[html.index('id="filtre-form"'):html.index('</form>', html.index('id="filtre-form"'))]
    assert 'name="arama"' not in form
    geri = re.search(r'href="([^"]+)"[^>]*>Yalnız personel kodu', html).group(1).replace('&amp;', '&')
    assert 'arama=' not in geri and 'q=115' in geri
    # etkin süzgeç sayısına katılmaz (yalnız q sayılır)
    assert 'Süzgeçler (1 etkin)' in html



def test_harfli_q_arama_genis_ile_parca(web):
    """İnceleme sonrası: harfli q'da arama=genis kararı verilmez; mod 'parca', çip "Yalnız personel kodu" bağlantısı göstermez."""
    c, a = web; login(c); tohum(a)
    h = ekle(a, personel='ALI7', aciklama='not')
    from app import panel
    with panel.app.test_request_context('/kayitlar?q=ali&arama=genis'):
        assert panel._q_personel_modu({'arama': 'genis'}, 'ali', ['OF']) == 'parca'
        assert panel._q_personel_modu({'arama': 'genis'}, '115', ['OF']) == 'genis'
    html = c.get('/kayitlar?durum=hepsi&q=ali&arama=genis').get_data(as_text=True)
    assert h in satir_idleri(html)
    cip = re.search(r'<span class="arama-rozet" id="arama-rozet">.*?</span>', html, re.S).group(0)
    assert 'Arama: <b>ali</b>' in cip and 'Yalnız personel kodu' not in cip and '(tüm alanlarda)' not in cip

def test_sekme_sayaclari_tutarli(web):
    c, a = web; login(c)
    sil = ekle(a, personel='115', silindi=1, silme_zamani=db.simdi())
    onay = ekle(a, personel='115', kt=1)
    bek = ekle(a, personel='115')
    ekle(a, personel='1150')  # bekleyen; parça aramasında gelirdi
    html = c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)
    assert satir_idleri(html) == {sil, onay, bek}
    assert (sayac(html, 'bekleyen'), sayac(html, 'onayli'), sayac(html, 'silinen'), sayac(html, 'hepsi')) == (1, 1, 1, 3)
    # Varlık kontrolü sekmeden bağımsız: yalnız silinmiş bir 777 olsa da Bekleyen'de 7770 gelmez
    s777 = ekle(a, personel='777', silindi=1, silme_zamani=db.simdi()); ekle(a, personel='7770')
    html = c.get('/kayitlar?durum=bekleyen&q=777').get_data(as_text=True)
    assert satir_idleri(html) == set() and sayac(html, 'bekleyen') == 0 and sayac(html, 'silinen') == 1
    assert '(personel kodu' in html
    assert satir_idleri(c.get('/kayitlar?durum=silinen&q=777').get_data(as_text=True)) == {s777}


def test_gizli_kayit_kurali_etkilemez(web):
    c, a = web; a['ONAYSIZ_GORUNUM'] = 'gizle'
    hesap(a, 'okur', 'OF:oku')
    ekle(a, personel='115', kt=0)              # okur göremez (onaysız, kt yetkisi yok)
    gorunur = ekle(a, personel='1150', kt=1)  # parça aramasıyla gelir
    login(c, 'okur')
    html = c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)
    assert satir_idleri(html) == {gorunur} and '(personel kodu' not in html


def test_kategori_kapsami_disi_kayit_etkilemez(web):
    c, a = web
    hesap(a, 'kapsamli', 'OF:oku,kt')
    con = db.baglan(a['DB'])
    with db.transaction(con):
        kullanicilar.kategori_kapsami_yaz(con, 'kapsamli', {'OF': ['dds']}, 'test')
    con.close()
    ekle(a, personel='115', kategori='HGST', kategori_code='hgst')           # kapsam dışı
    gorunur = ekle(a, personel='1150', kategori='DDS', kategori_code='dds')  # kapsam içi
    login(c, 'kapsamli')
    html = c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)
    assert satir_idleri(html) == {gorunur} and '(personel kodu' not in html


def test_onek_sifir_ayri(web):
    c, a = web; login(c)
    sifirli = ekle(a, personel='0115'); duz = ekle(a, personel='115')
    assert satir_idleri(c.get('/kayitlar?durum=hepsi&q=0115').get_data(as_text=True)) == {sifirli}
    assert satir_idleri(c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)) == {duz}


def test_bosluklu_eski_yazim(web):
    c, a = web; login(c)
    eski = ekle(a, personel=' 115 '); ekle(a, personel='1150')
    html = c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)
    assert satir_idleri(html) == {eski} and '(personel kodu' in html


def test_secili_proje_disindaki_personel_etkilemez(web):
    c, a = web; login(c)
    ekle(a, proje='PA', personel='115'); of1150 = ekle(a, proje='OF', personel='1150')
    html = c.get('/kayitlar?durum=hepsi&proje=OF&q=115').get_data(as_text=True)
    assert satir_idleri(html) == {of1150} and '(personel kodu' not in html


def test_istek_basina_varlik_kontrolu_onbellekte(web, monkeypatch):
    """_filtre_sql bir sayfada birçok kez çağrılır; varlık kontrolü istek başına bir kez çalışır."""
    from app import panel
    c, a = web; login(c); tohum(a)
    sayim = {'n': 0}
    asil = panel._q_personel_var

    def sayan(*k, **kw):
        sayim['n'] += 1
        return asil(*k, **kw)
    monkeypatch.setattr(panel, '_q_personel_var', sayan)
    assert c.get('/kayitlar?durum=hepsi&q=115').status_code == 200
    assert sayim['n'] == 1


def test_excel_bu_gorunum_ayni_kural(web):
    c, a = web; login(c); ids = tohum(a)
    html = c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)
    assert 'arama=' not in re.search(r'href="([^"]*disa-aktar\.xlsx[^"]*)"', html).group(1)
    r = c.get('/disa-aktar.xlsx?kapsam=kayitlar&durum=hepsi&q=115')
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    bilgi = {row[0]: row[1] for row in wb['Bilgi'].iter_rows(values_only=True)}
    assert bilgi['Arama'] == '115 (personel kodu, tam eşleşme)'
    assert wb['Kayıtlar'].max_row - 1 == 1
    # geniş: Excel bağlantısı arama=genis taşır, Bilgi "(tüm alanlarda)"
    html = c.get('/kayitlar?durum=hepsi&q=115&arama=genis').get_data(as_text=True)
    assert 'arama=genis' in re.search(r'href="([^"]*disa-aktar\.xlsx[^"]*)"', html).group(1)
    r = c.get('/disa-aktar.xlsx?kapsam=kayitlar&durum=hepsi&q=115&arama=genis')
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    bilgi = {row[0]: row[1] for row in wb['Bilgi'].iter_rows(values_only=True)}
    assert bilgi['Arama'] == '115 (tüm alanlarda)' and wb['Kayıtlar'].max_row - 1 == len(ids)


def test_onaysiz_uyari_personel_metni(web):
    c, a = web; a['ONAYSIZ_GORUNUM'] = 'uyar'
    hesap(a, 'okur', 'OF:oku')
    ekle(a, personel='115', kt=0)
    login(c, 'okur')
    html = c.get('/kayitlar?durum=hepsi&q=115').get_data(as_text=True)
    assert 'Aradığınız personel için onaylı kanıt yok; 1 onaysız kayıt listelendi.' in html
    ekle(a, personel='U9', uye_id='U-55', kt=0)
    html = c.get('/kayitlar?durum=hepsi&q=U-55').get_data(as_text=True)
    assert 'Aradığınız ID için onaylı kanıt yok; 1 onaysız kayıt listelendi.' in html


def test_gelismis_personel_alani(web):
    c, a = web; login(c); ids = tohum(a)
    html = c.get('/kayitlar?durum=hepsi').get_data(as_text=True)
    alan = re.search(r'<input id="filtre-personel"[^>]*>', html).group(0)
    assert 'name="personel"' in alan and 'placeholder="örn. 115"' in alan and 'value=""' in alan
    assert 'Personel kodu (tam)' in html
    assert html.index('id="filtre-personel"') < html.index('id="filtre-ekleyen"')
    html = c.get('/kayitlar?durum=hepsi&personel=115').get_data(as_text=True)
    assert satir_idleri(html) == {ids['p115']}
    assert re.search(r'<details class="gelismis-filtre" open', html)
    assert 'value="115"' in re.search(r'<input id="filtre-personel"[^>]*>', html).group(0)
    form = html[html.index('id="filtre-form"'):html.index('</form>', html.index('id="filtre-form"'))]
    assert form.count('name="personel"') == 1  # gizli alan çift basılmaz
    assert 'id="rapor-suzgec-notu"' in html and 'Süzgeç:' in html and 'Rapordan gelen süzgeç:' not in html
    # '__bos__' (rapordaki "(boş)"): görünür alan boş, değer gizli alanla taşınır
    bos = ekle(a, personel='')
    html = c.get('/kayitlar?durum=hepsi&personel=__bos__').get_data(as_text=True)
    assert 'value=""' in re.search(r'<input id="filtre-personel"[^>]*>', html).group(0)
    assert '<input type="hidden" name="personel" value="__bos__">' in html and bos in satir_idleri(html)
    # Düzeltme turu: "(boş)" süzgeci açıkken görünür alana yazılan kod gizli '__bos__' alanını ezer (tarayıcı ikisini birden
    # gönderir: personel=__bos__&personel=115); yazılan kod kaybolmaz.
    html = c.get('/kayitlar?durum=hepsi&personel=__bos__&personel=115').get_data(as_text=True)
    assert satir_idleri(html) == {ids['p115']}
    assert 'value="115"' in re.search(r'<input id="filtre-personel"[^>]*>', html).group(0)
    assert '<input type="hidden" name="personel" value="__bos__">' not in html
    # görünür alan boş gönderilirse "(boş)" süzgeci sürer
    html = c.get('/kayitlar?durum=hepsi&personel=__bos__&personel=').get_data(as_text=True)
    assert bos in satir_idleri(html) and ids['p115'] not in satir_idleri(html)
    # "(boş)" etkinken görünür alan bunu söyler
    alan = re.search(r'<input id="filtre-personel"[^>]*>', c.get('/kayitlar?durum=hepsi&personel=__bos__').get_data(as_text=True)).group(0)
    assert 'placeholder="(boş) süzgeci etkin' in alan
    # rapordan gelen ekleyen_ad süzgeci eski etiketi korur
    html = c.get('/kayitlar?durum=hepsi&ekleyen_ad=x').get_data(as_text=True)
    assert 'Rapordan gelen süzgeç:' in html


def test_arayuz_metinleri(web):
    c, a = web; login(c)
    html = c.get('/kayitlar').get_data(as_text=True)
    assert 'Yalnız rakam yazdığınızda ve bu kodda bir personel varsa yalnız o personelin kayıtları gelir.' in html
    assert 'açıklama, ekleyen ve kategori içinde arar' in html
    ana = c.get('/').get_data(as_text=True)
    assert 'placeholder="Personel kodu, üye ID, lead, açıklama veya ekleyen ile ara"' in ana
    assert 'Yalnız personel kodu yazarsanız o personelin kayıtları gelir' in ana and 'açıklama, ekleyen ve kategori' in ana
