# -*- coding: utf-8 -*-
"""2.6.0 (Takım S, paket S1) — Kayıtlar sayfası ve kayıt penceresi: davranış ve metin kusurları.

  S1-01  Düzenle'de personel kodu boşaltılamaz (sunucu 400; pencere formu da göndermeden uyarır).
  S1-04  "+N … onay bekleyen daha" notu yalnız Onay bekleyen sekmesinde; metin toplamı yanlış okutmaz.
  S1-05  Onay / soru yetkisi olmayan role "onaylayın, soru sorun" yazılmaz; pencerenin kısayol ipucu ve taslak notu yetkiye bağlı.
  S1-07  Kategori sütununda katalog kategorileri (kaynağı ne olursa olsun) aynı çip; Manuel kayıt ek sınıfla ayrılır.
  S1-08  Kategorisi boş kayıt Kayıtlar'da (tablo, kart, galeri, pencere) Bekleyen onaylar'la aynı adla: "Kategori yok".
  S1-14  Kategori ipucu ve 403 metni menüdeki adı söyler: "Yönetim → Proje / Kategoriler".
  Devir  Dönem satırında "· inceleme bekliyor" yerine "N kayıt inceleme bekliyor" (bağlamlı, tek parça);
         yeni kayıtta görsel alanı "eski Gyazo" demez (Takım P'nin "Link açılmıyor" diliyle aynı).
Görünüm kusurları (S1-02, 03, 06, 09, 10, 11, 12, 13) tests/test_v260_s1_gorunum.py + tests/v260_s1_tarayici.js'te."""
import re
from pathlib import Path

from app import db, kullanicilar
from tests.test_web import web, login, csrf, seed  # noqa: F401
from tests.test_kayitlar_v22 import insert

KOK = Path(__file__).resolve().parents[1]
PW = 'Test-Password-123!'


def _oku(yol):
    return (KOK / 'app' / yol).read_text(encoding='utf-8')


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, PW, iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def cikis(c):
    with c.session_transaction() as s:
        s.clear()


def _kayit(a, kid):
    con = db.baglan(a['DB'])
    try:
        return dict(con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone())
    finally:
        con.close()


# ---------------------------------------------------------------- S1-01
def test_s1_01_personel_bosaltilamaz(web):
    c, a = web
    kid = seed(a)
    hesap(a, 'duz', 'OF:oku,duzenle')
    for ad in ('testadmin', 'duz'):
        login(c, ad)
        once = _kayit(a, kid)
        for deger in ('', '   '):
            r = c.post('/kayit/%d/duzenle' % kid, data={'csrf': csrf(c), 'personel': deger, 'uye_id': 'X1'})
            assert r.status_code == 400 and r.json['hata'] == 'Personel kodu boş bırakılamaz.', (ad, r.status_code, r.json)
        sonra = _kayit(a, kid)
        assert sonra['personel'] == '00123' and sonra['uye_id'] == once['uye_id'] and sonra['surum'] == once['surum'], ad
        cikis(c)
    # Personel kodu zaten boş olan (eski) kayıt düzenlenebilir: kural yalnız dolu kodun silinmesini engeller.
    bos = insert(a, personel='', uye_id='U1')
    login(c)
    r = c.post('/kayit/%d/duzenle' % bos, data={'csrf': csrf(c), 'personel': '', 'uye_id': 'U2'})
    assert r.status_code == 200 and r.json['ok'] and _kayit(a, bos)['uye_id'] == 'U2'
    # Personel alanı gönderilmeyen düzenleme etkilenmez; kod değiştirmek serbest.
    assert c.post('/kayit/%d/duzenle' % kid, data={'csrf': csrf(c), 'uye_id': 'U9'}).json['ok']
    assert c.post('/kayit/%d/duzenle' % kid, data={'csrf': csrf(c), 'personel': '777'}).json['ok'] and _kayit(a, kid)['personel'] == '777'


def test_s1_01_duzeltme_talebi_de_personeli_bosaltamaz(web):
    """Düzeltme talebinin "Uygula"sı da aynı gövdeyi (kayit_islem.duzenle) çalıştırır."""
    from app import kayit_islem
    c, a = web
    kid = seed(a)
    con = db.baglan(a['DB'])
    try:
        r = con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone()
        try:
            kayit_islem.duzenle(con, r, {'personel': ''}, 'testadmin', admin=True)
        except kayit_islem.IslemHatasi as h:
            assert h.args and 'Personel kodu boş bırakılamaz.' in str(h.args)
        else:
            raise AssertionError('boş personel kabul edildi')
    finally:
        con.close()


def test_s1_01_pencere_formu_personeli_zorunlu_tutar():
    js = _oku('static/panel.js')
    modal = _oku('templates/_kayit_modal.html')
    assert '<label>Personel kodu<input name="personel" maxlength="500" required aria-required="true"></label>' in modal
    assert "Personel kodu boş bırakılamaz." in js
    assert re.search(r"function validateEdit\(d\)\{.*?if\(!d\.personel&&acikKayit&&String\(acikKayit\.personel\|\|''\)\.trim\(\)\)", js, re.S)


# ---------------------------------------------------------------- S1-04
def test_s1_04_goruntuleme_notu_yalniz_bekleyen_sekmesinde(web):
    c, a = web
    hesap(a, 'karma', 'OF:oku,kt;PA:oku')
    for i in range(2):
        insert(a, personel='OF%d' % i)
    for i in range(3):
        insert(a, proje='PA', personel='PA%d' % i)
    login(c, 'karma')
    html = c.get('/kayitlar?durum=bekleyen&donem=hepsi').get_data(as_text=True)
    m = re.search(r'<a class="bekleyen-disi-not[^"]*" id="bekleyen-disi-not"[^>]*>([^<]*)</a>', html)
    assert m and m.group(1) == '+3 onay bekleyen daha: PA (yalnız görüntüleme)', m and m.group(1)
    for durum in ('onayli', 'silinen', 'hepsi'):
        html = c.get('/kayitlar?donem=hepsi&durum=' + durum).get_data(as_text=True)
        assert 'id="bekleyen-disi-not"' not in html, durum


# ---------------------------------------------------------------- S1-05
def test_s1_05_metinler_yetkiye_gore(web):
    c, a = web
    seed(a)
    hesap(a, 'gor', 'OF:oku')
    hesap(a, 'duz', 'OF:oku,duzenle')
    hesap(a, 'lider', 'OF:oku,kt,duzenle,sil')
    for ad, onay in (('gor', False), ('duz', False), ('lider', True), ('testadmin', True)):
        login(c, ad)
        ana = c.get('/').get_data(as_text=True)
        kay = c.get('/kayitlar').get_data(as_text=True)
        if onay:
            assert 'Burada kayıtları kontrol edin, onaylayın, soru sorun ve takip edin.' in ana, ad
            assert 'Burada kayıtları inceleyin, onaylayın ve işlem yapın.' in kay, ad
        else:
            assert 'onaylayın' not in ana and 'soru sorun' not in ana, ad
            assert 'Burada kayıtları kontrol edin ve takip edin.' in ana, ad
            assert 'onaylayın' not in kay and 'Burada kayıtları inceleyin ve yetkinizin olduğu işlemleri yapın.' in kay, ad
        cikis(c)
    modal = _oku('templates/_kayit_modal.html')
    for anahtar in ('kt', 'yorum', 'duzenle', 'sil'):
        assert 'data-kisayol="%s"' % anahtar in modal
    assert '<span id="m-taslak-notu"> Taslak, siz gönderene veya silene kadar bu kayıt için korunur.</span>' in modal
    js = _oku('static/panel.js')
    assert 'function kisayolIzinleri(k)' in js and "var t=document.getElementById('m-taslak-notu');if(t)t.classList.toggle('gizli',!k.izin_yorum);" in js
    assert 'yf.classList.toggle(\'gizli\',!k.izin_yorum);kisayolIzinleri(k);' in js


# ---------------------------------------------------------------- S1-07 / S1-08
def test_s1_07_08_kategori_sutunu_tek_bicim(web):
    c, a = web
    login(c)
    katalog = insert(a, personel='K1', kategori='HGST', kaynak='telegram')
    panelden = insert(a, personel='K2', kategori='SMS', kaynak='panel', ekleyen_ad='testadmin')
    manuel = insert(a, personel='K3', kategori='CD', kaynak='legacy_excel')
    bos = insert(a, personel='K4', kategori='', kaynak='telegram')
    tablo = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo').get_data(as_text=True)

    def hucre(kid):
        return re.search(r'data-id="%d".*?<td class="k-kategori"[^>]*>(.*?)</td>' % kid, tablo, re.S).group(1)
    assert hucre(katalog) == '<span class="kategori-rozet">HGST</span>'
    assert hucre(panelden) == '<span class="kategori-rozet">SMS</span>'
    assert hucre(manuel).startswith('<span class="kategori-manuel">Manuel kayıt</span>')
    assert hucre(bos) == '<span class="kategori-yok">Kategori yok</span>'
    kart = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=kart').get_data(as_text=True)
    assert '<span class="kat kategori-rozet" title="HGST">HGST</span>' in kart and '<span class="kat kategori-rozet" title="SMS">SMS</span>' in kart
    assert '<span class="kat" title=""><span class="kategori-yok">Kategori yok</span></span>' in kart
    galeri = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=galeri').get_data(as_text=True)
    assert '<span class="kategori-yok">Kategori yok</span> · ' in galeri
    js = _oku('static/panel.js')
    assert "var KATEGORI_YOK='Kategori yok';" in js
    assert "mk.classList.toggle('kategori-rozet',!!k.kategori_basligi&&!k.kategori_manuel)" in js
    css = _oku('static/kayit.css')
    assert '.kategori-yok {' in css


# ---------------------------------------------------------------- S1-14
def test_s1_14_menu_adi(web):
    js = _oku('static/panel.js')
    islem = _oku('kayit_islem.py')
    assert 'Yönetim → Katalog' not in js and 'Yönetim → Katalog' not in islem
    assert js.count('Yönetim → Proje / Kategoriler') >= 2 and 'Yönetim → Proje / Kategoriler' in islem
    c, a = web
    kid = seed(a)
    login(c)
    r = c.post('/kayit/%d/duzenle' % kid, data={'csrf': csrf(c), 'kategori': 'YOKBOYLE'})
    assert r.status_code == 400 and 'Yönetim → Proje / Kategoriler' in r.json['hata']
    base = _oku('templates/base.html')
    assert 'Proje / Kategoriler' in base  # menüdeki ad (metin bu adla eşleşmeli)


# ---------------------------------------------------------------- devredilenler
def test_devir_donem_satiri_inceleme_bekliyor_baglamli(web):
    c, a = web
    seed(a)
    login(c)
    html = c.get('/kayitlar?durum=bekleyen').get_data(as_text=True)
    ozet = re.search(r'<p class="sonuc-ozeti">(.*?)</p>', html, re.S).group(1)
    assert '· inceleme bekliyor' not in ozet
    assert '<span class="sonuc-sayi" id="sonuc-sayi"><b>1</b> kayıt inceleme bekliyor</span>' in ozet
    onayli = c.get('/kayitlar?durum=onayli&donem=hepsi').get_data(as_text=True)
    assert '<span class="sonuc-sayi" id="sonuc-sayi"><b>0</b> kayıt</span>' in onayli


def test_devir_yeni_kayitta_eski_gyazo_denmez():
    js = _oku('static/panel.js')
    sablon = _oku('templates/kayitlar.html')
    assert 'eski Gyazo' not in js and 'Eski Gyazo' not in sablon
    assert '<b>Görsel yok (Gyazo linki açılmıyor)</b>' in js


# ---------------------------------------------------------------- inceleme düzeltmeleri (S1-08 ve S1-07 kalanı)
def test_s1_08_kayitlar_suzgecinde_bos_kategori_kategori_yok_adiyla(web):
    """Kayıtlar süzgecindeki boş kategori seçeneği de tablo/kart/galeri/pencere ile aynı adı taşır ("Kategori yok");
    süzgeç değeri (__bos__) veri sözleşmesi olarak değişmez."""
    c, a = web
    login(c)
    insert(a, personel='K4', kategori='', kaynak='telegram')
    html = c.get('/kayitlar?durum=hepsi&donem=hepsi&kategori=__bos__').get_data(as_text=True)
    secim = re.search(r'<select id="filtre-kategori".*?</select>', html, re.S).group(0)
    secenek = re.search(r'<option value="__bos__"[^>]*>(.*?)</option>', secim).group(1)
    assert secenek.startswith('Kategori yok'), secenek
    assert '(boş)' not in secim


def test_s1_07_galeri_katalog_kategorisi_cip(web):
    """Galeri kartının meta satırında katalog kategorisi de tablo/kart gibi .kategori-rozet çipi (Manuel kayıt çipiyle aynı biçim)."""
    c, a = web
    login(c)
    insert(a, personel='K1', kategori='HGST', kaynak='telegram')
    galeri = c.get('/kayitlar?durum=hepsi&donem=hepsi&gorunum=galeri').get_data(as_text=True)
    assert '<span class="kategori-rozet">HGST</span> · ' in galeri
