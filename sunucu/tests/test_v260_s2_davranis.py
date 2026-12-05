# -*- coding: utf-8 -*-
"""2.6.0 (Takım S, paket S2) — ana sayfa / Bekleyen onaylar / Rapor / Çıktı / Bildirimler / Liste karşılaştırma / İşlem Geçmişi.

Sunucu tarafı davranış ve metin düzeltmeleri (görünüm ölçümleri tests/v260_s2_tarayici.js içinde):
  S2-03 Bekleyen onaylar 'Projeye göre geciken': sütun 'Onay yetkilileri'; kilitli hesap yok; görünen ad; bekleyeni 0 olan proje
        satırı yok (adları altta tek satırda).
  S2-04 'Bugün' tek anlamda: Bekleyen bandı 'Son 24 saat'; ana sayfa 'Bugün eklenen / onaylanan' İstanbul gün başlangıcından
        (kisi_kisit.gun_baslangici, Kişiler sayfasıyla aynı).
  S2-05 İşlem Geçmişi hücrelerinde data-etiket (telefonda kart görünümü).
  S2-06 İşlem Geçmişi ayrıntısı okunur: kategori kapsamı katalog adlarıyla, iki adım zorunlu Evet/Hayır, rol seviye adıyla,
        çıktı işlemleri 'CSV · 5 kişi' gibi (sayfa ve CSV).
  S2-07 Liste karşılaştırma: eşleştirme hatası 3. bölümde (Alan eşleştirmesi) gösterilir, 1. bölümde değil.
  S2-08 Bildirimler: tek terim 'Tümünü okundu işaretle'; 'Yeni kanıt eklendi' gövdesi tekrar edilmez; iki eylem düğmesi aynı stil;
        zildeki tür satırının başlığı 'Hangi bildirimlerde:'.
  S2-09 Çıktı: 'Arama' etiketi tek satır (açıklama alanın altında); kısa yer tutucu; Kayıtlar'daki gibi noktalı proje çipi.
  S2-10 Rapor: toplamı 0 olan kategori sütunu yok; onay oranı rozeti eşiğe göre renk sınıfı alır.
  S2-11 Ana sayfa: 'Bana yöneltilmiş açık soru' kartı yalnız soru alabilen (onay yetkili) hesaplarda.
  S2-12 CSV yanıtlarında Content-Type tek charset: 'text/csv; charset=utf-8'.
  Devir: Çıktı (/disa-aktar) formu Kayıtlar ve Rapor gibi 'Bu ay' ile açılır."""
import csv
import io
import re
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from app import db, kisi_kisit, kullanicilar, panel
from tests.test_web import web, login, csrf, seed  # noqa: F401

SIFRE = 'Test-Password-123!'
IST = ZoneInfo('Europe/Istanbul')
ROOT = Path(__file__).resolve().parents[1]


def hesap(a, ad, yetki_metni, gorunen=None):
    kullanicilar.ekle(a, ad, yetki_metni, SIFRE, gorunen_ad=gorunen, iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def sql(a, metin, par=()):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            return c.execute(metin, par).lastrowid
    finally:
        c.close()


_N = [0]


def kayit(a, proje='OF', tarih=None, kategori='HGST', personel=None, kt=0, kt_zaman=None):
    _N[0] += 1
    return sql(a, 'INSERT INTO kayitlar(anahtar,proje,personel,kategori,kaynak,tarih,guncelleme,kt,kt_zaman) VALUES(?,?,?,?,?,?,?,?,?)',
               ('s2:%d' % _N[0], proje, personel or 'P%03d' % _N[0], kategori, 'telegram', tarih or db.simdi(), db.simdi(), kt, kt_zaman))


def cikis(c):
    c.post('/cikis', data={'csrf': csrf(c)})


# ================================================================ S2-03
def test_s2_03_geciken_onay_yetkilileri(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt', 'Onay Kişi')
    hesap(a, 'kilitli', 'OF:oku,kt,duzenle,sil', 'Kilitli Kişi')
    sql(a, "UPDATE panel_kullanicilari SET kilit_bitis='2099-01-01 12:00:00',hatali_giris=5 WHERE kullanici_adi='kilitli'")
    hesap(a, 'eskikilit', 'OF:oku,kt', 'Eski Kilit')  # süresi dolmuş kilit: listede kalır
    sql(a, "UPDATE panel_kullanicilari SET kilit_bitis='2000-01-01 00:00:00' WHERE kullanici_adi='eskikilit'")
    kayit(a, 'OF', tarih=(datetime.now() - timedelta(days=4)).strftime('%Y-%m-%d %H:%M:%S'))
    login(c)
    html = c.get('/bekleyen').get_data(as_text=True)
    tablo = html.split('id="bo-geciken"', 1)[1].split('</details>', 1)[0]
    assert '>Onay yetkilileri</th>' in tablo and 'Proje adminleri' not in html
    satir = re.search(r'<tr data-geciken-proje="OF">(.*?)</tr>', tablo).group(1)
    assert 'Onay Kişi' in satir and 'Eski Kilit' in satir
    assert 'Kilitli' not in satir and 'onayci' not in satir  # kilitli hesap yok; kullanıcı adı değil görünen ad
    # bekleyeni olmayan projeler satır olarak gösterilmez, adları altta tek notta
    assert 'data-geciken-proje="GA"' not in tablo
    assert 'data-geciken-bos' in tablo and 'GA' in tablo.split('data-geciken-bos', 1)[1]


# ================================================================ S2-04
def test_s2_04_bekleyen_bandi_son_24_saat(web):
    from app import bekleyen
    c, a = web
    assert bekleyen.BANT_ADLARI['bugun'] == 'Son 24 saat'
    assert dict(bekleyen.SUZGEC_BANTLARI)['bugun'] == 'Son 24 saat'
    kayit(a, 'OF')
    login(c)
    html = c.get('/bekleyen').get_data(as_text=True)
    assert 'data-bo-bant-sec="bugun"' in html and 'Son 24 saat <b data-bo-sayi="bugun">' in html
    assert '<span>Son 24 saat</span>' in c.get('/').get_data(as_text=True)
    js = (ROOT / 'app' / 'static' / 'bekleyen.js').read_text(encoding='utf-8')
    assert "'bugun': 'Son 24 saat'" in js


def test_s2_04_ana_kpi_istanbul_gun_baslangici(web, monkeypatch):
    c, a = web
    an = datetime(2030, 1, 2, 10, 0, 0, tzinfo=IST)
    monkeypatch.setattr(kisi_kisit, '_an', lambda: an)
    bas = kisi_kisit.gun_baslangici(an)
    once = (datetime.strptime(bas, '%Y-%m-%d %H:%M:%S') - timedelta(hours=1)).strftime('%Y-%m-%d %H:%M:%S')
    sonra = (datetime.strptime(bas, '%Y-%m-%d %H:%M:%S') + timedelta(hours=9)).strftime('%Y-%m-%d %H:%M:%S')
    kayit(a, 'OF', tarih=sonra)
    kayit(a, 'OF', tarih=once)
    kayit(a, 'OF', tarih=once, kt=1, kt_zaman=sonra)
    login(c)
    html = c.get('/').get_data(as_text=True)
    assert '<b>1</b><span>Bugün eklenen</span>' in html, re.findall(r'<b>\d+</b><span>Bugün[^<]*', html)
    assert '<b>1</b><span>Bugün onaylanan</span>' in html
    assert 'tarih1=2030-01-02' in html and 'tarih2=2030-01-02' in html


# ================================================================ S2-05 / S2-06
def _denetim_yaz(a, *args, **kw):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            db.denetim_yaz(c, *args, **kw)
    finally:
        c.close()


def test_s2_05_denetim_hucre_etiketleri(web):
    c, a = web
    _denetim_yaz(a, 'testadmin', 'kullanici_guncelle', anahtar='x', eski={'aktif': 1}, yeni={'aktif': 0}, hedef_turu='hesap', hedef_id='x')
    login(c)
    html = c.get('/denetim').get_data(as_text=True)
    govde = html.split('<tbody>', 1)[1].split('</tbody>', 1)[0]
    satir = govde.split('<tr', 2)[1]
    for et in ('Zaman', 'Kullanıcı', 'İşlem', 'Hedef', 'Proje', 'Sonuç', 'Ayrıntı'):
        assert 'data-etiket="%s"' % et in satir, et


def test_s2_06_denetim_ayrintisi_okunur(web):
    c, a = web
    _denetim_yaz(a, 'testadmin', 'kullanici_guncelle', anahtar='pp1', eski={'kategoriler': {}},
                 yeni={'kategoriler': {'OF': ['__manuel__', 'cvpsz', 'dds']}}, hedef_turu='hesap', hedef_id='pp1')
    _denetim_yaz(a, 'testadmin', 'kullanici_ekle', anahtar='pp2', yeni={'ad': 'PP 2', 'yetki': 'GA:oku,gorsel,duzenle', 'aktif': 1, 'iki_adim_zorunlu': 0},
                 hedef_turu='hesap', hedef_id='pp2')
    _denetim_yaz(a, 'testadmin', 'kullanici_guncelle', anahtar='pp3', eski={'yetki': 'OF:oku,gorsel', 'iki_adim_zorunlu': 1},
                 yeni={'yetki': 'OF:oku,gorsel,kt,duzenle,sil', 'iki_adim_zorunlu': 0}, hedef_turu='hesap', hedef_id='pp3')
    _denetim_yaz(a, 'testadmin', 'rapor_aktar', yeni='csv:5')
    _denetim_yaz(a, 'testadmin', 'denetim_aktar', yeni='csv:12', hedef_turu='sistem')
    _denetim_yaz(a, 'testadmin', 'rapor_aktar', yeni='xlsx:3')
    kullanicilar.guncelle(a, 'testadmin', yetki='sahip')  # denetim_aktar teknik işlem: yalnız sahip görür
    login(c)
    html = c.get('/denetim').get_data(as_text=True)
    assert 'Kategori kapsamı: yok (bütün kategoriler) → OF: Manuel kayıt, CVPS, DDS' in html, re.findall(r'Kategori kapsamı[^<]*', html)
    assert "{'OF'" not in html and '__manuel__' not in html.split('<details', 1)[0]
    assert 'İki adımlı doğrulama zorunlu: Hayır' in html and 'iki adim zorunlu' not in html
    assert 'İki adımlı doğrulama zorunlu: Evet → Hayır' in html
    assert 'Rol: GA: Düzenleyici' in html and 'Rol: OF: Görüntüleyici → OF: Proje admini' in html
    assert 'Rapor dosyası: CSV · 5 kişi' in html and 'Rapor dosyası: Excel (XLSX) · 3 kişi' in html
    assert 'İşlem Geçmişi dosyası: CSV · 12 satır' in html
    assert 'Yeni: csv:' not in html
    r = c.get('/denetim.csv')
    metin = r.data.decode('utf-8-sig')
    assert 'Rapor dosyası: CSV · 5 kişi' in metin and 'csv:5' not in metin.replace('csv:5 ', '')
    assert 'Kategori kapsamı: yok (bütün kategoriler) → OF: Manuel kayıt, CVPS, DDS' in metin


# ================================================================ S2-07
def test_s2_07_eslestirme_hatasi_ucuncu_bolumde(web):
    c, a = web
    login(c)
    r = c.post('/excel-kontrol', data={'csrf': csrf(c), 'islem': 'yukle', 'excel': (io.BytesIO(b'personel;uye\nP1;1\n'), 'liste.csv')},
               content_type='multipart/form-data')
    assert r.status_code == 200
    r = c.post('/excel-kontrol', data={'csrf': csrf(c), 'islem': 'kontrol', 'header_row': '1', 'kolon_personel': '', 'alan': 'personel',
                                       'project': '', 'kt': 'hepsi', 'encoding': 'auto', 'delimiter': 'auto'})
    html = r.get_data(as_text=True)
    assert 'sütun eşleştirmesi eksik' in html
    bolum1 = html.split('id="yukleme-baslik"', 1)[1].split('</section>', 1)[0]
    bolum3 = html.split('id="eslestirme-baslik"', 1)[1].split('</section>', 1)[0]
    assert 'sütun eşleştirmesi eksik' not in bolum1
    assert 'id="eslestirme-hata"' in bolum3 and 'sütun eşleştirmesi eksik' in bolum3
    assert 'data-eslestirme-hata' in html  # sayfa açılınca hata alanına kaydırılır (script)
    # Dosya hatası yine 1. bölümde kalır
    r = c.post('/excel-kontrol', data={'csrf': csrf(c), 'islem': 'yukle', 'excel': (io.BytesIO(b'x'), 'liste.pdf')}, content_type='multipart/form-data')
    html = r.get_data(as_text=True)
    assert 'XLSX, ODS, CSV, TSV veya TXT' in html.split('id="yukleme-baslik"', 1)[1].split('</section>', 1)[0]


# ================================================================ S2-08
def test_s2_08_bildirim_terimleri_ve_govde(web):
    c, a = web
    kid = seed(a)
    login(c)
    ana = c.get('/').get_data(as_text=True)
    assert 'id="bildirim-temizle">Tümünü okundu işaretle</button>' in ana and 'okundu say' not in ana
    html = c.get('/bildirimler').get_data(as_text=True)
    satir = html.split('class="bildirim-satir', 1)[1].split('</article>', 1)[0]
    assert 'Yeni kanıt' in satir and 'Yeni kanıt eklendi' not in satir  # başlık tekrar edilmez
    assert re.search(r'<a class="btn kucuk ikincil" href="[^"]*" data-bildirim-link', satir)
    assert '<button class="btn kucuk ikincil" type="button" data-bildirim-okundu=' in satir
    assert 'data-okunmamis-sayi' in html  # S2-01: sayfa sayacı canlı güncellenir
    js = (ROOT / 'app' / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert 'Hangi bildirimlerde:' in js and "<span>Ses:</span>" not in js
    assert 'Tüm bildirimler okundu sayıldı' not in js
    assert kid


# ================================================================ S2-09 ve devir (varsayılan dönem)
def test_s2_09_cikti_formu(web):
    c, a = web
    login(c)
    html = c.get('/disa-aktar').get_data(as_text=True)
    assert re.search(r'<label for="cikti-q">Arama<input', html), re.findall(r'<label for="cikti-q">.{0,80}', html)
    assert 'aria-describedby="cikti-q-aciklama"' in html and 'id="cikti-q-aciklama"' in html
    assert 'placeholder="Telegram adı veya ID"' in html
    assert 'class="cikti-ekleyen"' in html
    assert re.search(r'<label class="cip cikti-proje-cip"[^>]*><input type="checkbox" name="proje" value="OF"[^>]*><span><i class="cip-nokta" aria-hidden="true"></i>OF</span>', html)


def test_cikti_varsayilan_donem_bu_ay(web, monkeypatch):
    c, a = web
    monkeypatch.setattr(panel, '_donem_simdi', lambda: datetime(2026, 11, 15, 10, 0, 0))
    login(c)
    html = c.get('/disa-aktar').get_data(as_text=True)
    assert 'id="cikti-tarih1" type="date" name="tarih1" value="2026-11-01"' in html
    assert 'id="cikti-tarih2" type="date" name="tarih2" value="2026-11-15"' in html
    assert 'data-aktif="bu_ay"' in html  # hızlı seçimde "Bu ay" işaretlenir (panel.js hizliDonemKur)
    # Başka sayfadan gelen koşullar (önceden dolu form) değişmez
    html = c.get('/disa-aktar?ekleyen=ayse').get_data(as_text=True)
    assert 'id="cikti-tarih1" type="date" name="tarih1" value=""' in html


# ================================================================ S2-10
def test_s2_10_rapor_sifir_sutunlar_ve_oran_rozeti(web):
    c, a = web
    kayit(a, 'OF', kategori='HGST', personel='SIFIRCI')
    kayit(a, 'OF', kategori='HGST', personel='ONAYCI', kt=1, kt_zaman=db.simdi())
    login(c)
    html = c.get('/rapor/personel?donem=hepsi').get_data(as_text=True)
    basliklar = re.findall(r'<th scope="col" class="po-sayi po-kat"[^>]*title="([^"]+)"', html)
    assert basliklar == ['HGST'], basliklar
    assert re.search(r'class="po-oran oran-dusuk"[^>]*>%0 onaylı', html)
    assert re.search(r'class="po-oran oran-iyi"[^>]*>%100 onaylı', html)


# ================================================================ S2-11
def test_s2_11_acik_soru_karti_yalniz_soru_alabilene(web):
    c, a = web
    hesap(a, 'gor', 'OF:oku')
    hesap(a, 'duz', 'OF:oku,duzenle')
    hesap(a, 'onay', 'OF:oku,kt')
    for ad, gorunur in (('gor', False), ('duz', False), ('onay', True), ('testadmin', True)):
        login(c, ad)
        html = c.get('/').get_data(as_text=True)
        assert ('Bana yöneltilmiş açık soru' in html) == gorunur, ad
        cikis(c)


# ================================================================ S2-12
def test_s2_12_csv_tek_charset(web):
    c, a = web
    kayit(a, 'OF')
    login(c)
    for yol in ('/denetim.csv', '/rapor/personel.csv?donem=hepsi'):
        r = c.get(yol)
        assert r.status_code == 200
        assert r.headers['Content-Type'] == 'text/csv; charset=utf-8', (yol, r.headers['Content-Type'])
        assert list(csv.reader(io.StringIO(r.data.decode('utf-8-sig')), delimiter=';'))
