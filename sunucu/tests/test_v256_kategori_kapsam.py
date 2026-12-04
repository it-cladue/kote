# -*- coding: utf-8 -*-
"""2.5.6 (M) — Kategori kapsamlı proje hesapları.

Operatör isteği: "bir proje için (ör. PP) hesap oluşturacağım ama sadece belirli istediğim kategoridekileri görsün istiyorum;
bunu hem sahip hem süperadmin oluşturabilecek."

Aynı veride iki proje kullanıcısı karşılaştırılır: 'kapsamli' (OF'de yalnız DDS + Manuel kayıt; PA'da kapsam yok) ve
'tam' (aynı yetki, kapsamsız). Kapsam dışı kayıt hiçbir yerde görünmez, sayılmaz, açılmaz, işlenmez, dışa aktarılmaz ve
bildirim üretmez: Kayıtlar (satırlar, sekme sayaçları, kategori seçenekleri, arama), kayıt penceresi (404), kayıt işlemleri
(403/404), toplu onay (atlanır ve sayılır), Bekleyen onaylar (sayfa, ana sayfa kartı, menü sayısı), ana sayfa sayıları,
personel raporu, Çıktı (Excel), ekleyen profili, bildirimler (üretilmez / gizlenir), düzeltme talepleri ve Excel kontrolü.
Süperadmin ve sahip kapsamı formdan (Yeni kullanıcı ve Düzenle) ve CLI'dan verir; bilinmeyen kod 400; pasif kategori etkisizdir.
Tarayıcı senaryosu: tests/kategori_kapsam_tarayici.js (Node + Playwright yoksa atlanır)."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import openpyxl
import pytest

from app import db, katalog, kullanicilar, yetki
from tests.test_web import web, login, csrf  # noqa: F401

PW = 'Test-Password-123!'
TG = '777000'
YETKI = 'OF:oku,gorsel,kt,duzenle,sil;PA:oku,gorsel,kt'

# (ad, proje, kategori, kategori_code, kt) — 'kapsamli' OF'de yalnız DDS (her yazımı) ve Manuel kayıt görür.
TOHUM = [
    ('dds1', 'OF', 'DDS', 'dds', 0),
    ('dds2', 'OF', ' dds ', None, 0),          # yazım farkı: yine DDS başlığı
    ('dds3', 'OF', 'Eski Sessiz', 'dds', 1),   # katalog adı değil ama kodu dds → DDS başlığı
    ('man1', 'OF', 'CD', None, 0),             # Manuel kayıt
    ('hgst', 'OF', 'HGST', 'hgst', 0),         # kapsam dışı
    ('cvps', 'OF', 'cvpsz', None, 1),          # kapsam dışı (CVPS kodu)
    ('bos1', 'OF', '', None, 0),               # (boş) — kapsam dışı
    ('pa_h', 'PA', 'HGST', 'hgst', 0),         # PA kapsamsız: görünür
]
GORUNUR = {'dds1', 'dds2', 'dds3', 'man1', 'pa_h'}
GIZLI = {'hgst', 'cvps', 'bos1'}


def hesap(a, ad, rol=YETKI):
    kullanicilar.ekle(a, ad, rol, PW); kullanicilar.guncelle(a, ad, sifre_degistir=0, iki_adim_zorunlu=0)


def kapsam_ver(a, ad, kapsam):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            kullanicilar.kategori_kapsami_yaz(c, ad, kapsam, 'test')
    finally:
        c.close()


def tohumla(a):
    c = db.baglan(a['DB'])
    ids = {}
    with db.transaction(c):
        for ad, p, kat, kod, kt in TOHUM:
            ids[ad] = c.execute('INSERT INTO kayitlar(anahtar,proje,kategori,kategori_code,personel,uye_id,tarih,kt,silindi,kaynak,'
                                'ekleyen_ad,ekleyen_id,guncelleme,ilk_gorulme) VALUES(?,?,?,?,?,?,?,?,0,?,?,?,?,?)',
                                ('tg:%s:%s:%d' % (TG, ad, time.time_ns()), p, kat, kod, 'per_' + ad, 'uye_' + ad, db.simdi(), kt,
                                 'telegram', 'tgekleyen', TG, db.simdi(), db.simdi())).lastrowid
    c.close()
    return ids


def satirlar(a, sql, par=()):
    c = db.baglan(a['DB'])
    try:
        return [dict(r) for r in c.execute(sql, par)]
    finally:
        c.close()


@pytest.fixture
def ortam(web):
    c, a = web
    hesap(a, 'kapsamli'); hesap(a, 'tam')
    kapsam_ver(a, 'kapsamli', {'OF': {'dds', '__manuel__'}})
    ids = tohumla(a)
    return c, a, ids


def gorunen(metin, ids):
    return {ad for ad in ids if ('per_' + ad) in metin}


def giris(c, ad):
    c.post('/cikis', data={'csrf': csrf(c)}) if _oturum(c) else None
    r = login(c, ad)
    assert r.status_code == 302, ad


def _oturum(c):
    with c.session_transaction() as s:
        return bool(s.get('kad'))


# ================================================================ yardımcılar (yetki / kategori_baslik)

def test_yetki_yardimcilari_ve_eski_hesaplar_degismez(ortam):
    c, a, ids = ortam
    con = db.baglan(a['DB'])
    try:
        yk = kullanicilar.kategori_kapsami_yukle(con, 'kapsamli', yetki.coz(YETKI))
        tam = kullanicilar.kategori_kapsami_yukle(con, 'tam', yetki.coz(YETKI))
        adm = kullanicilar.kategori_kapsami_yukle(con, 'testadmin', yetki.coz('admin'))
    finally:
        con.close()
    assert yk['kategoriler'] == {'OF': frozenset({'dds', '__manuel__'})}
    assert yetki.kategori_kapsami(yk, 'OF') == frozenset({'DDS', 'Manuel kayıt'})
    assert yetki.kategori_kapsami(yk, 'PA') is None and yetki.kategori_kapsami(tam, 'OF') is None
    assert yetki.kategori_izinli(yk, 'OF', 'DDS') and yetki.kategori_izinli(yk, 'OF', 'Manuel kayıt')
    assert not yetki.kategori_izinli(yk, 'OF', 'HGST') and not yetki.kategori_izinli(yk, 'OF', '(boş)')
    assert yetki.kategori_izinli(yk, 'PA', 'HGST') and yetki.kategori_izinli(tam, 'OF', 'HGST')
    assert yetki.kategori_kapsami(adm, 'OF') is None and yetki.kategori_izinli(adm, 'OF', 'HGST')
    # Yetki metni biçimi değişmedi; kapsam ayrı tabloda.
    assert kullanicilar.bul(a, 'kapsamli')['yetki'] == 'OF:oku,gorsel,kt,duzenle,sil;PA:oku,gorsel,kt'
    assert satirlar(a, "SELECT deger FROM ayarlar WHERE anahtar='core_schema_256_kategori'")[0]['deger'] == '1'


# ================================================================ Kayıtlar listesi, sayaçlar, süzgeç, arama

def test_kayitlar_satirlar_sayaclar_ve_suzgec(ortam):
    c, a, ids = ortam
    giris(c, 'tam')
    html_tam = c.get('/kayitlar?durum=hepsi&boy=96').data.decode()
    assert gorunen(html_tam, ids) == set(ids)
    giris(c, 'kapsamli')
    html = c.get('/kayitlar?durum=hepsi&boy=96').data.decode()
    assert gorunen(html, ids) == GORUNUR
    # Sekme sayaçları: hepsi 5, bekleyen 4 (dds1, dds2, man1, pa_h), onaylı 1 (dds3)
    for durum, n in (('hepsi', 5), ('bekleyen', 4), ('onayli', 1)):
        h = c.get('/kayitlar?durum=%s&boy=96' % durum).data.decode()
        assert len(gorunen(h, ids)) == n, durum
    # Kategori seçenekleri (yalnız OF): DDS ve Manuel kayıt var; HGST / CVPS / (boş) yok
    h = c.get('/kayitlar?durum=hepsi&proje=OF').data.decode()
    secim = h.split('name="kategori"')[1].split('</select>')[0]
    assert 'value="DDS"' in secim and 'value="__manuel__"' in secim
    assert 'value="HGST"' not in secim and 'value="CVPS"' not in secim and 'value="__bos__"' not in secim
    # Süzgeçle kapsam dışına çıkılamaz: kategori=HGST → OF'de satır yok (PA'nın HGST'si görünür)
    h = c.get('/kayitlar?durum=hepsi&kategori=HGST&boy=96').data.decode()
    assert gorunen(h, ids) == {'pa_h'}
    h = c.get('/kayitlar?durum=hepsi&kategori=__bos__&boy=96').data.decode()
    assert gorunen(h, ids) == set()
    # Arama
    h = c.get('/kayitlar?durum=hepsi&q=uye_hgst&boy=96').data.decode()
    assert gorunen(h, ids) == set()
    h = c.get('/kayitlar?durum=hepsi&q=uye_dds1&boy=96').data.decode()
    assert gorunen(h, ids) == {'dds1'}


# ================================================================ kayıt penceresi ve işlemler

def test_kayit_penceresi_404_ve_islemler_403(ortam):
    c, a, ids = ortam
    giris(c, 'kapsamli')
    assert c.get('/kayit/%d' % ids['dds2']).status_code == 200
    assert c.get('/kayit/%d' % ids['pa_h']).status_code == 200
    for ad in GIZLI:
        assert c.get('/kayit/%d' % ids[ad]).status_code == 404, ad
        assert c.get('/kucuk/%d' % ids[ad]).status_code == 404, ad
        assert c.get('/gorsel/%d' % ids[ad]).status_code == 404, ad
    h = ids['hgst']; t = csrf(c)
    assert c.post('/kayit/%d/kt' % h, data={'csrf': t, 'deger': '1'}).status_code == 403
    assert c.post('/kayit/%d/duzenle' % h, data={'csrf': t, 'personel': 'x'}).status_code == 403
    assert c.post('/kayit/%d/sil' % h, data={'csrf': t}).status_code == 403
    assert c.post('/kayit/%d/geri-al' % h, data={'csrf': t}).status_code == 403
    assert c.post('/kayit/%d/yorum' % h, data={'csrf': t, 'metin': 'merhaba'}).status_code == 403
    assert c.post('/kayit/%d/gyazo' % h, data={'csrf': t}).status_code == 403
    assert c.post('/kayit/%d/talep' % h, data={'csrf': t, 'tur': 'bilgi'}, headers={'Accept': 'application/json'}).status_code in (403, 404)
    for yol in ('/kayit/%d/kilit' % h,):
        assert c.post(yol, data={'csrf': t}).status_code in (403, 404)
    r = satirlar(a, 'SELECT kt,silindi,personel FROM kayitlar WHERE id=?', (h,))[0]
    assert r == {'kt': 0, 'silindi': 0, 'personel': 'per_hgst'}
    assert not satirlar(a, 'SELECT 1 FROM yorumlar WHERE kayit_id=?', (h,))
    # Kapsam içi kayıt çalışır
    d = c.get('/kayit/%d' % ids['dds1']).json
    assert c.post('/kayit/%d/kt' % ids['dds1'], data={'csrf': t, 'deger': '1', 'surum': d['surum']}).json['kt'] == 1
    # Düzenle ile kategori kapsam dışına taşınamaz (HGST listede yok)
    d = c.get('/kayit/%d' % ids['man1']).json
    r = c.post('/kayit/%d/duzenle' % ids['man1'], data={'csrf': t, 'kategori': 'HGST', 'surum': d['surum']})
    assert r.status_code in (400, 403)
    assert satirlar(a, 'SELECT kategori FROM kayitlar WHERE id=?', (ids['man1'],))[0]['kategori'] == 'CD'
    opts = c.get('/kategoriler.json?proje=OF').json['kategoriler']
    assert 'DDS' in opts and 'HGST' not in opts


def test_toplu_onay_kapsam_disini_atlar(ortam):
    c, a, ids = ortam
    giris(c, 'kapsamli')
    r = c.post('/kayitlar/toplu-kt', json={'ids': [ids['dds1'], ids['hgst'], ids['bos1'], ids['pa_h']], 'deger': 1},
               headers={'X-CSRF': csrf(c)}).json
    assert r['degisen'] == 2 and r['yetkisiz'] == 2 and set(r['ids']) == {ids['dds1'], ids['pa_h']}
    assert satirlar(a, 'SELECT kt FROM kayitlar WHERE id=?', (ids['hgst'],))[0]['kt'] == 0


# ================================================================ Bekleyen onaylar, ana sayfa, rapor

def test_bekleyen_ana_sayfa_ve_rapor(ortam):
    c, a, ids = ortam
    giris(c, 'tam')
    tam_toplam = c.get('/bekleyen/ozet.json').json['toplam']
    giris(c, 'kapsamli')
    assert tam_toplam == 6
    o = c.get('/bekleyen/ozet.json').json
    assert o['toplam'] == 4 and o['projeler']['OF']['toplam'] == 3
    html = c.get('/bekleyen').data.decode()
    assert gorunen(html, ids) == {'dds1', 'dds2', 'man1', 'pa_h'}
    ana = c.get('/').data.decode()
    assert not (gorunen(ana, ids) & GIZLI)
    assert 'per_hgst' not in ana and 'per_cvps' not in ana
    # Menüdeki "Bekleyen onaylar (N)"
    assert re.search(r'data-bekleyen-menu-sayi>4<', ana)
    # Zil satırı
    assert c.get('/bildirim.json').json['bekleyen']['toplam'] == 4
    # Personel raporu (CSV) ve ana sayfa kartının veri kaynağı
    csv_metin = c.get('/rapor/personel.csv?donem=hepsi&durum=hepsi').data.decode('utf-8-sig')
    assert 'per_dds1' in csv_metin and 'per_hgst' not in csv_metin and 'per_bos1' not in csv_metin and 'per_cvps' not in csv_metin
    baslik = c.get('/rapor/personel.csv?donem=hepsi&durum=hepsi&proje=OF').data.decode('utf-8-sig').splitlines()[0]
    assert 'DDS' in baslik and 'Manuel kayıt' in baslik and 'HGST' not in baslik and 'CVPS' not in baslik, baslik
    rapor = c.get('/rapor/personel?donem=hepsi&durum=hepsi').data.decode()
    assert 'per_hgst' not in rapor and 'per_dds3' in rapor


def test_cikti_profil_ve_excel_kontrol(ortam):
    c, a, ids = ortam
    giris(c, 'kapsamli')
    r = c.get('/disa-aktar.xlsx?durum=hepsi')
    assert r.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    ws = wb['Kayıtlar']
    personeller = {row[3] for row in ws.iter_rows(min_row=2, values_only=True)}
    assert personeller == {'per_' + x for x in GORUNUR}
    assert c.get('/disa-aktar.xlsx?durum=hepsi&sayim=1').json['adet'] == 5
    prof = c.get('/telegram/kullanici/%s/kanitlar' % TG).data.decode()
    assert 'per_dds1' in prof and 'per_hgst' not in prof and 'per_bos1' not in prof


def test_excel_kontrolu_ve_kisiler_sayilari(ortam):
    from app import excel_check, kategori_baslik as kb
    c, a, ids = ortam
    con = db.baglan(a['DB'])
    try:
        yk = kullanicilar.kategori_kapsami_yukle(con, 'kapsamli', yetki.coz(YETKI))
        ek = kb.kapsam_sql(yk, kb.baslik_haritasi(con))
        assert ek[0] and kb.kapsam_sql(yetki.coz('admin'), kb.baslik_haritasi(con)) == ('', [])
        dosya = Path(a['BOT_KLASOR']) / 'kontrol.csv'
        dosya.write_text('personel\nper_dds1\nper_hgst\nper_bos1\n', encoding='utf-8')
        secenek = {'header_row': 1, 'columns': {'personel': 'A'}, 'match_fields': ['personel'], 'kt': 'hepsi'}
        rep = excel_check.check_source(dosya, con, ['OF', 'PA'], dict(secenek), ek_kosul=ek)
        assert {r['values']['personel']: r['status'] for r in rep['rows']} == {'per_dds1': 'bulundu', 'per_hgst': 'yok', 'per_bos1': 'yok'}
        rep = excel_check.check_source(dosya, con, ['OF', 'PA'], dict(secenek))
        assert {r['values']['personel']: r['status'] for r in rep['rows']}['per_hgst'] == 'bulundu'
    finally:
        con.close()
    # Kişiler sayfası (proje admini): ekleyenin sayıları yalnız kapsamdaki kanıtları sayar.
    con = db.baglan(a['DB'])
    try:
        con.execute('INSERT OR IGNORE INTO tg_kullanicilar(id,first_name,onayli) VALUES(?,?,1)', (TG, 'Ekleyen'))
    finally:
        con.close()
    giris(c, 'tam')
    assert '<b>8</b> toplam (projelerinizde)' in c.get('/kisiler/%s' % TG).data.decode()
    giris(c, 'kapsamli')
    assert '<b>5</b> toplam (projelerinizde)' in c.get('/kisiler/%s' % TG).data.decode()


# ================================================================ bildirimler

def test_bildirimler_uretilmez_ve_gizlenir(ortam):
    c, a, ids = ortam
    # Tohum db.bildirim_uret çağırmadı; şimdi yeni kayıtlarla üretelim.
    con = db.baglan(a['DB'])
    try:
        with db.transaction(con):
            yeni = {}
            for ad, kat, kod in (('yeni_dds', 'DDS', 'dds'), ('yeni_hgst', 'HGST', 'hgst')):
                yeni[ad] = con.execute("INSERT INTO kayitlar(anahtar,proje,kategori,kategori_code,personel,tarih,kt,silindi,guncelleme) "
                                       "VALUES(?,?,?,?,?,?,0,0,?)", ('n:' + ad, 'OF', kat, kod, 'per_' + ad, db.simdi(), db.simdi())).lastrowid
                db.bildirim_uret(con, yeni[ad])
            # Eski (kapsam verilmeden önce yazılmış) bildirim satırı: görünmemeli
            con.execute('INSERT OR IGNORE INTO bildirimler(kullanici_adi,kayit_id,proje,zaman) VALUES(?,?,?,?)',
                        ('kapsamli', ids['hgst'], 'OF', db.simdi()))
            db.mesaj_bildir(con, ids['cvps'], 'kapsamli', 'yorum', 'tam', 'kapsam dışı yorum', 'yorum:999')
            db.mesaj_bildir(con, ids['dds1'], 'kapsamli', 'yorum', 'tam', 'kapsam içi yorum', 'yorum:998')
    finally:
        con.close()
    alan = {(r['kullanici_adi'], r['kayit_id']) for r in satirlar(a, 'SELECT kullanici_adi,kayit_id FROM bildirimler')}
    assert ('tam', yeni['yeni_hgst']) in alan and ('tam', yeni['yeni_dds']) in alan
    assert ('kapsamli', yeni['yeni_dds']) in alan and ('kapsamli', yeni['yeni_hgst']) not in alan
    assert not satirlar(a, "SELECT 1 FROM mesaj_bildirimleri WHERE kullanici_adi='kapsamli' AND kayit_id=?", (ids['cvps'],))
    giris(c, 'kapsamli')
    js = c.get('/bildirim.json').json
    kayitlar = {b.get('kayit_id') for b in js['bildirimler']}
    assert yeni['yeni_dds'] in kayitlar and ids['dds1'] in kayitlar
    assert ids['hgst'] not in kayitlar and yeni['yeni_hgst'] not in kayitlar
    sayfa = c.get('/bildirimler').data.decode()
    assert 'per_hgst' not in sayfa and 'per_yeni_hgst' not in sayfa
    # Soru alıcıları: kapsam dışı kayıtta 'kapsamli' alıcı olarak sunulmaz
    giris(c, 'tam')
    alicilar = {x['kullanici_adi'] for x in c.get('/kayit/%d' % ids['hgst']).json['yorum_alicilari']}
    assert 'kapsamli' not in alicilar
    alicilar = {x['kullanici_adi'] for x in c.get('/kayit/%d' % ids['dds1']).json['yorum_alicilari']}
    assert 'kapsamli' in alicilar


def test_hatirlatma_kapsam_disina_gitmez(ortam):
    from app import hatirlatma
    c, a, ids = ortam
    con = db.baglan(a['DB'])
    try:
        con.execute("UPDATE kayitlar SET ilk_gorulme='2020-01-01 00:00:00',tarih='2020-01-01 00:00:00',kaynak='panel'")
        hatirlatma.uret(con, dict(a, HATIRLATMA_KAYIT_BAZLI='1'), gunluk_zorla=True, gun_sonu_zorla=True, bekleyen_ozet_zorla=True)
    finally:
        con.close()
    gizli = {ids[x] for x in GIZLI}
    k = satirlar(a, "SELECT kayit_id,olay,metin FROM mesaj_bildirimleri WHERE kullanici_adi='kapsamli' AND tur='hatirlatma'")
    t = satirlar(a, "SELECT kayit_id,olay,metin FROM mesaj_bildirimleri WHERE kullanici_adi='tam' AND tur='hatirlatma'")
    assert k and not ({r['kayit_id'] for r in k} & gizli)
    assert {r['kayit_id'] for r in t} & gizli
    # Günlük tek satır kişinin kendi kapsamıyla sayar: kapsamlı 4 (dds1, dds2, man1, pa_h), kapsamsız 6.
    gk = [r['metin'] for r in k if r['olay'].startswith('gunluk:')]
    gt = [r['metin'] for r in t if r['olay'].startswith('gunluk:')]
    assert gk and 'bekleyen 4 kayıt' in gk[0], gk
    assert gt and 'bekleyen 6 kayıt' in gt[0], gt


# ================================================================ düzeltme talepleri

def test_talepler_listesi_kapsam_disini_gostermez(ortam):
    c, a, ids = ortam
    giris(c, 'kapsamli')
    r = c.post('/kayit/%d/talep' % ids['dds1'], data={'csrf': csrf(c), 'tur': 'bilgi', 'alan_personel': '1', 'personel': 'yeni ad', 'sebep': 'yanlış'},
               headers={'Accept': 'application/json'})
    assert r.status_code == 200, r.data
    assert 'per_dds1' in c.get('/talepler').data.decode()
    # Kapsam dışı kategoriye çevirme talebi açılamaz; kapsamdaki kategoriye açılır.
    r = c.post('/kayit/%d/talep' % ids['man1'], data={'csrf': csrf(c), 'tur': 'kategori', 'kategori_code': 'hgst', 'sebep': 'x'},
               headers={'Accept': 'application/json'})
    assert r.status_code == 403
    r = c.post('/kayit/%d/talep' % ids['man1'], data={'csrf': csrf(c), 'tur': 'kategori', 'kategori_code': 'dds', 'sebep': 'x'},
               headers={'Accept': 'application/json'})
    assert r.status_code == 200, r.data
    # Kapsam sonradan daralırsa (yalnız Manuel kayıt) talep satırında kaydın ayrıntısı gösterilmez
    kapsam_ver(a, 'kapsamli', {'OF': {'__manuel__'}})
    html = c.get('/talepler').data.decode()
    assert 'per_dds1' not in html


# ================================================================ yönetim: form, doğrulama, denetim, CLI

def _duzenle_verisi(c, a, ad, **ek):
    u = kullanicilar.bul(a, ad)
    veri = {'csrf': csrf(c), 'islem': 'guncelle', 'ad': ad, 'expected_version': u['hesap_surumu'], 'rol': 'admin',
            'projeler': ['OF', 'PA'], 'seviye_OF': 'proje_admini', 'seviye_PA': 'goruntuleyici', 'aktif': '1', 'gorunen_ad': ad}
    veri.update(ek)
    return veri


@pytest.mark.parametrize('rol', ['superadmin', 'sahip'])
def test_form_ile_kapsam_verilir_ve_gosterilir(web, rol):
    c, a = web
    if rol == 'sahip':
        kullanicilar.guncelle(a, 'testadmin', yetki='sahip')
    hesap(a, 'pp1', 'OF:oku')
    login(c)
    sayfa = c.get('/yonetim/kullanicilar').data.decode()
    assert 'name="kapsam_OF"' in sayfa and 'name="kategori_OF"' in sayfa
    r = c.post('/yonetim/kullanicilar', data=_duzenle_verisi(c, a, 'pp1', kapsam_OF='secili', kategori_OF=['dds', 'cvpsz', '__manuel__'],
                                                             kapsam_PA='tumu'))
    assert r.status_code == 302, r.data.decode()[-2000:]
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp1') == {'OF': {'dds', 'cvpsz', '__manuel__'}}
    finally:
        con.close()
    den = satirlar(a, "SELECT yeni FROM denetim WHERE islem='kullanici_guncelle' AND hedef_id='pp1' ORDER BY id DESC LIMIT 1")[0]
    assert json.loads(den['yeni'])['kategoriler'] == {'OF': ['__manuel__', 'cvpsz', 'dds']}
    sayfa = c.get('/yonetim/kullanicilar').data.decode()
    satir = sayfa.split('id="kullanici-pp1"')[1].split('</tr>')[0]
    # 2.5.7 (O): liste gruplu — "Proje admini" grubunda "OF ·3" kod çipi; kategori adları çipin başlığında
    assert '<span class="yetki-grup-ad">Proje admini</span>' in satir and 'OF <em class="kapsam-sayi">·3</em>' in satir
    assert 'data-kategori-kapsami="3"' in satir and 'CVPS' in satir and 'Manuel kayıt' in satir
    panel_ = sayfa.split('id="duzenle-pp1"')[1].split('</tr>')[0]
    assert re.search(r'name="kapsam_OF" value="secili"[^>]*checked', panel_)
    assert re.search(r'name="kategori_OF" value="dds"[^>]*checked', panel_)
    assert not re.search(r'name="kategori_OF" value="hgst"[^>]*checked', panel_)
    # "Tümü" ile kapsam kalkar
    r = c.post('/yonetim/kullanicilar', data=_duzenle_verisi(c, a, 'pp1', kapsam_OF='tumu', kategori_OF=['dds']))
    assert r.status_code == 302
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp1') == {}
    finally:
        con.close()
    # Yeni kullanıcı sayfası
    r = c.post('/yonetim/kullanicilar/yeni', data={'csrf': csrf(c), 'ad': 'pp.yeni', 'gorunen_ad': 'PP', 'rol': 'admin', 'projeler': ['OF'],
                                                   'seviye_OF': 'goruntuleyici', 'kapsam_OF': 'secili', 'kategori_OF': ['dds', '__bos__'],
                                                   'sifre': 'Hazir-Gecici-Parola-71', 'sifre_kaynak': 'uretildi', 'iki_adim_alan': '1',
                                                   'iki_adim_zorunlu': '1'})
    assert r.status_code == 302, r.data.decode()[-2000:]
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp.yeni') == {'OF': {'dds', '__bos__'}}
    finally:
        con.close()
    den = satirlar(a, "SELECT yeni FROM denetim WHERE islem='kullanici_ekle' AND hedef_id='pp.yeni'")[0]
    assert json.loads(den['yeni'])['kategoriler'] == {'OF': ['__bos__', 'dds']}
    assert 'kategori_OF' in c.get('/yonetim/kullanicilar/yeni').data.decode()


def test_form_dogrulama_hatalari(web):
    c, a = web
    hesap(a, 'pp1', 'OF:oku'); hesap(a, 'super2', 'admin')
    login(c)
    r = c.post('/yonetim/kullanicilar', data=_duzenle_verisi(c, a, 'pp1', kapsam_OF='secili', kategori_OF=['yokboyle']))
    assert r.status_code == 400 and 'Bilinmeyen kategori' in r.data.decode()
    r = c.post('/yonetim/kullanicilar', data=_duzenle_verisi(c, a, 'pp1', kapsam_OF='secili'))
    assert r.status_code == 400 and 'en az bir kategori' in r.data.decode()
    r = c.post('/yonetim/kullanicilar', data=_duzenle_verisi(c, a, 'pp1', kapsam_OF='bilmem'))
    assert r.status_code == 400
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp1') == {}
        # Süperadmin / sahip hesabına kapsam yazılamaz
        with pytest.raises(ValueError):
            with db.transaction(con):
                kullanicilar.kategori_kapsami_yaz(con, 'super2', {'OF': {'dds'}}, 'test')
        # Hesabın yetkisi olmayan projeye kapsam yazılamaz
        with pytest.raises(ValueError):
            with db.transaction(con):
                kullanicilar.kategori_kapsami_yaz(con, 'pp1', {'PA': {'dds'}}, 'test')
    finally:
        con.close()


def test_pasif_kategori_etkisiz_ve_cokmez(ortam):
    c, a, ids = ortam
    kapsam_ver(a, 'kapsamli', {'OF': {'dds', 'hgst'}})
    con = db.baglan(a['DB'])
    try:
        con.execute("UPDATE kategoriler SET aktif=0 WHERE code='hgst'")
    finally:
        con.close()
    giris(c, 'kapsamli')
    html = c.get('/kayitlar?durum=hepsi&boy=96').data.decode()
    assert gorunen(html, ids) == {'dds1', 'dds2', 'dds3', 'pa_h'}
    assert c.get('/kayit/%d' % ids['hgst']).status_code == 404
    giris(c, 'testadmin')
    sayfa = c.get('/yonetim/kullanicilar')
    assert sayfa.status_code == 200
    panel_ = sayfa.data.decode().split('id="duzenle-kapsamli"')[1].split('</tr>')[0]
    assert re.search(r'class="[^"]*kategori-pasif[^"]*"[^>]*>\s*<input[^>]*name="kategori_OF" value="hgst"[^>]*checked', panel_)
    # Tüm kapsamı pasif kalırsa kişi o projede hiçbir şey görmez (açılmaz da)
    con = db.baglan(a['DB'])
    try:
        con.execute("UPDATE kategoriler SET aktif=0 WHERE code='dds'")
    finally:
        con.close()
    giris(c, 'kapsamli')
    html = c.get('/kayitlar?durum=hepsi&boy=96').data.decode()
    assert gorunen(html, ids) == {'pa_h'}


def test_cli_kategori_kapsami(web, monkeypatch, capsys):
    from app import cli
    c, a = web
    monkeypatch.setattr(cli, 'AYAR', a)
    hesap(a, 'pp1', 'OF:oku;PA:oku')

    def calistir(*argv):
        monkeypatch.setattr(sys, 'argv', ['app.cli', *argv])
        cli.main()
        return capsys.readouterr().out

    out = calistir('kullanici-rol', 'pp1', '--kategori', 'OF=CVPS,DDS', '--kategori', 'PA=manuel')
    assert 'Kategori kapsamı' in out
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp1') == {'OF': {'cvpsz', 'dds'}, 'PA': {'__manuel__'}}
    finally:
        con.close()
    out = calistir('kullanici-rol', 'pp1', '--kategori-temizle', 'OF')
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp1') == {'PA': {'__manuel__'}}
    finally:
        con.close()
    with pytest.raises(SystemExit, match='Bilinmeyen kategori'):
        calistir('kullanici-rol', 'pp1', '--kategori', 'OF=YOKBOYLE')
    # Rol değişikliği eskisi gibi; kapsamı olan projeden çıkılınca kapsam satırı da gider
    calistir('kullanici-rol', 'pp1', 'OF:oku')
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp1') == {}
    finally:
        con.close()
    assert any(json.loads(r['yeni'] or '{}').get('kategoriler') is not None
               for r in satirlar(a, "SELECT yeni FROM denetim WHERE islem='kullanici_guncelle' AND hedef_id='pp1'"))


# ================================================================ tarayıcı (Playwright)

TARAYICI_BETIK = Path(__file__).with_name('kategori_kapsam_tarayici.js')


def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_kategori_kapsami_formu(web, tmp_path):
    from waitress.server import create_server
    from app import panel
    c, a = web
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    hesap(a, 'pp1', 'OF:oku')
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or str(tmp_path)
    os.makedirs(klasor, exist_ok=True)
    try:
        ortam_ = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=300, env=ortam_, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp1') == {'OF': {'dds', '__manuel__'}}
    finally:
        con.close()


# ================================================================ 2.5.6 (M) inceleme düzeltmeleri

def test_duzenle_kategoriyi_bosaltarak_kapsam_disina_tasiyamaz(ortam):
    """Düzenle'de '— Kategori yok —' (kategori='') kaydı '(boş)' yapar; '(boş)' kapsamda değilse 403 ve kayıt değişmez."""
    c, a, ids = ortam
    giris(c, 'kapsamli')
    t = csrf(c)
    d = c.get('/kayit/%d' % ids['dds1']).json
    r = c.post('/kayit/%d/duzenle' % ids['dds1'], data={'csrf': t, 'kategori': '', 'surum': d['surum']})
    assert r.status_code == 403, r.data.decode()[:500]
    assert 'kategori yetkinizin dışında' in r.json['hata']
    assert satirlar(a, 'SELECT kategori,kategori_code FROM kayitlar WHERE id=?', (ids['dds1'],))[0] == {'kategori': 'DDS', 'kategori_code': 'dds'}
    assert c.get('/kayit/%d' % ids['dds1']).status_code == 200
    # Düzenle penceresi '— Kategori yok —' seçeneğini bu hesapta göstermez (bos_izinli=False); kapsamsız hesapta gösterir.
    assert c.get('/kategoriler.json?proje=OF&kayit=%d' % ids['dds1']).json['bos_izinli'] is False
    assert c.get('/kategoriler.json?proje=PA&kayit=%d' % ids['pa_h']).json['bos_izinli'] is True
    # Kategoriye dokunmayan düzenleme çalışmaya devam eder
    d = c.get('/kayit/%d' % ids['dds1']).json
    assert c.post('/kayit/%d/duzenle' % ids['dds1'], data={'csrf': t, 'personel': 'per_dds1x', 'surum': d['surum']}).status_code == 200
    giris(c, 'tam')
    assert c.get('/kategoriler.json?proje=OF&kayit=%d' % ids['dds1']).json['bos_izinli'] is True
    # '(boş)' kapsamdaysa kategori boşaltılabilir
    kapsam_ver(a, 'kapsamli', {'OF': {'dds', '__manuel__', '__bos__'}})
    giris(c, 'kapsamli')
    t = csrf(c)
    d = c.get('/kayit/%d' % ids['dds2']).json
    r = c.post('/kayit/%d/duzenle' % ids['dds2'], data={'csrf': t, 'kategori': '', 'surum': d['surum']})
    assert r.status_code == 200 and r.json['degisiklik'] is True
    assert satirlar(a, 'SELECT kategori FROM kayitlar WHERE id=?', (ids['dds2'],))[0]['kategori'] == ''


def test_degisiklik_damgasi_kapsam_disi_yorumu_saymaz(ortam):
    c, a, ids = ortam
    giris(c, 'kapsamli')
    once = c.get('/bildirim.json').json['degisiklik']
    con = db.baglan(a['DB'])
    try:
        con.execute("INSERT INTO yorumlar(kayit_id,kullanici,metin,zaman,tur) VALUES(?,?,?,?,?)", (ids['hgst'], 'tam', 'gizli yorum', db.simdi(), 'yorum'))
    finally:
        con.close()
    assert c.get('/bildirim.json').json['degisiklik'] == once
    con = db.baglan(a['DB'])
    try:
        con.execute("INSERT INTO yorumlar(kayit_id,kullanici,metin,zaman,tur) VALUES(?,?,?,?,?)", (ids['dds1'], 'tam', 'açık yorum', db.simdi(), 'yorum'))
    finally:
        con.close()
    assert c.get('/bildirim.json').json['degisiklik'] != once


def test_kayitlar_kapsam_notu_ve_yetki_disi_secenek(ortam):
    c, a, ids = ortam
    giris(c, 'kapsamli')
    html = c.get('/kayitlar?durum=hepsi').data.decode()
    assert 'id="kapsam-notu"' in html and 'OF projesinde yalnız şu kategorileri görüyorsunuz: DDS, Manuel kayıt.' in html
    html = c.get('/kayitlar?durum=hepsi&proje=PA').data.decode()
    assert 'id="kapsam-notu"' not in html   # PA'da kapsam yok
    html = c.get('/kayitlar?durum=hepsi&proje=OF&kategori=HGST').data.decode()
    assert 'HGST (kategori yetkiniz dışında)' in html and 'HGST (seçili projelerde yok)' not in html
    giris(c, 'tam')
    html = c.get('/kayitlar?durum=hepsi').data.decode()
    assert 'id="kapsam-notu"' not in html


def test_kullanici_formu_secilmemis_projede_kategori_satiri_gizli(ortam):
    c, a, ids = ortam
    giris(c, 'testadmin')
    sayfa = c.get('/yonetim/kullanicilar').data.decode()
    panel_ = sayfa.split('id="duzenle-kapsamli"')[1].split('</tr>')[0]
    satirlar_ = {m.group(1): m.group(0) for m in re.finditer(r'data-proje-satiri="([A-Z0-9]+)".*?</fieldset></div>', panel_, re.S)}
    assert 'OF' in satirlar_ and 'PA' in satirlar_ and len(satirlar_) > 2, list(satirlar_)
    for kod, metin in satirlar_.items():
        gizli = bool(re.search(r'<div class="kategori-hucre"[^>]*\bhidden\b', metin))
        assert gizli == (kod not in ('OF', 'PA')), (kod, metin[:300])
    yeni = c.get('/yonetim/kullanicilar/yeni').data.decode()
    assert re.search(r'<div class="kategori-hucre"[^>]*\bhidden\b', yeni)


def test_liste_cipi_pasif_kategorileri_saymaz(ortam):
    c, a, ids = ortam
    kapsam_ver(a, 'kapsamli', {'OF': {'dds', 'hgst'}})
    con = db.baglan(a['DB'])
    try:
        con.execute("UPDATE kategoriler SET aktif=0 WHERE code='hgst'")
    finally:
        con.close()
    giris(c, 'testadmin')
    satir = c.get('/yonetim/kullanicilar').data.decode().split('id="kullanici-kapsamli"')[1].split('</tr>')[0]
    assert '<span class="yetki-grup-ad">Proje admini</span>' in satir and 'OF <em class="kapsam-sayi">·1 (+1 pasif)</em>' in satir, satir  # 2.5.7 (O)
    con = db.baglan(a['DB'])
    try:
        con.execute("UPDATE kategoriler SET aktif=0 WHERE code='dds'")
    finally:
        con.close()
    satir = c.get('/yonetim/kullanicilar').data.decode().split('id="kullanici-kapsamli"')[1].split('</tr>')[0]
    assert 'OF <em class="kapsam-sayi">· kategori yok (hepsi pasif)</em>' in satir and 'kapsam-uyari' in satir, satir  # 2.5.7 (O)


def test_duzenle_hatasinda_secili_kapsam_korunur(web):
    c, a = web
    hesap(a, 'pp1', 'OF:oku')
    login(c)
    r = c.post('/yonetim/kullanicilar', data=_duzenle_verisi(c, a, 'pp1', kapsam_OF='secili', kategori_OF=['yokboyle', 'dds']))
    assert r.status_code == 400
    panel_ = r.data.decode().split('id="duzenle-pp1"')[1].split('</tr>')[0]
    assert re.search(r'name="kapsam_OF" value="secili"[^>]*checked', panel_), 'Seçili korunmalı'
    assert re.search(r'name="kategori_OF" value="dds"[^>]*checked', panel_)
    assert not re.search(r'data-kategori-listesi hidden', panel_.split('data-proje-satiri="OF"')[1].split('data-proje-satiri=')[0])
    r = c.post('/yonetim/kullanicilar', data=_duzenle_verisi(c, a, 'pp1', kapsam_OF='secili'))
    assert r.status_code == 400
    panel_ = r.data.decode().split('id="duzenle-pp1"')[1].split('</tr>')[0]
    assert re.search(r'name="kapsam_OF" value="secili"[^>]*checked', panel_)


def test_cli_rol_ve_kapsam_birlikte_ya_ikisi_ya_hicbiri(web, monkeypatch, capsys):
    """kullanici-rol <ad> <rol> --kategori …: kapsam reddedilirse rol de yazılmaz ('Hata' = hiçbir şey değişmedi)."""
    from app import cli
    c, a = web
    monkeypatch.setattr(cli, 'AYAR', a)
    hesap(a, 'pp2', 'OF:oku')

    def calistir(*argv):
        monkeypatch.setattr(sys, 'argv', ['app.cli', *argv])
        cli.main()
        return capsys.readouterr().out

    once = kullanicilar.bul(a, 'pp2')['yetki']  # saklanan (kanonik) biçim
    with pytest.raises(SystemExit, match='Hata'):
        calistir('kullanici-rol', 'pp2', 'OF:oku,kt;PA:oku', '--kategori', 'PA=YOKBOYLE')
    assert kullanicilar.bul(a, 'pp2')['yetki'] == once and 'PA' not in once  # rol değişmedi
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp2') == {}
    finally:
        con.close()
    # Geçerli birleşim: ikisi birden yazılır (PA yeni rolle birlikte kapsama girebilir).
    out = calistir('kullanici-rol', 'pp2', 'OF:oku,kt;PA:oku', '--kategori', 'PA=manuel')
    assert 'Rol güncellendi' in out and 'Kategori kapsamı' in out
    yeni = kullanicilar.bul(a, 'pp2')['yetki']
    assert 'PA' in yeni and 'kt' in yeni
    con = db.baglan(a['DB'])
    try:
        assert kullanicilar.kategori_kapsami_oku(con, 'pp2') == {'PA': {'__manuel__'}}
    finally:
        con.close()
