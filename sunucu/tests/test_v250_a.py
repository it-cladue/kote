# -*- coding: utf-8 -*-
"""2.5.0 (Takım A) — Rol katmanları ve teknik yüzey.

Üç katman (saklanan değerler değişmedi): Sahip (sistem sahibi, teknik) · Süperadmin ('admin', firma yöneticisi) · proje
kullanıcıları (Proje admini / Düzenleyici / Görüntüleyici). Kapsam: teknik uçların 403/200 matrisi (sahip, süperadmin,
proje admini, görüntüleyici); İşlem Geçmişi ve CSV'de IP ile teknik olayların yalnız sahibe görünmesi; ana sayfa "Son
işlemler" süzgeci; 'sistem' bildirimlerinin yalnız sahibe gitmesi (eski satırların temizlenmesi); panelden sahip ataması
kuralı; 2FA zorunluluğu hedef kuralı; Yönetim menüsünün iki başlığı; etiketler; kategori temizliğinde teknik metinler;
tarayıcı senaryosu (tests/roller_tarayici.js; Node + Playwright yoksa atlanır; ekranlar /tmp/kanit-ekran/p250-A/)."""
import csv
import io
import os
import re
import sys
from datetime import datetime
from pathlib import Path

import pytest
from PIL import Image

from app import db, durum, kullanicilar, teknik_yuzey, yetki
from tests.test_web import web, token, login, csrf, seed  # noqa: F401

PW = 'Test-Password-123!'


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, PW)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def satirlar(a, sql, par=()):
    c = db.baglan(a['DB'])
    try:
        return [dict(r) for r in c.execute(sql, par)]
    finally:
        c.close()


def calistir(a, sql, par=()):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            return c.execute(sql, par).lastrowid
    finally:
        c.close()


def cikis(c):
    c.post('/cikis', data={'csrf': csrf(c)})


# Rol adı → hesap. 'testadmin' (test_web fikstürü) süperadmindir; diğerleri burada açılır.
ROLLER = {'sahip': ('sahip1', 'sahip'), 'admin': ('testadmin', None), 'kt': ('lider', 'OF:oku,kt'), 'oku': ('bakan', 'OF:oku')}


def rolleri_ac(a):
    for _rol, (ad, metin) in ROLLER.items():
        if metin:
            hesap(a, ad, metin)


def arsiv_satiri(a):
    yol = Path(a['ARSIV_KLASOR']) / 'IMG_9.jpg'
    Image.new('RGB', (12, 12), (1, 2, 3)).save(yol, 'JPEG')
    return calistir(a, 'INSERT INTO arsiv_dosyalar(yol,ad,proje,guncelleme) VALUES(?,?,?,?)', (str(yol.resolve()), 'IMG_9.jpg', 'OF', db.simdi()))


# ================================================================ A2: teknik uçlar — 403/200 matrisi

TEKNIK_GET = ['/bot', '/bot/islemler.json', '/bot/kullanici/77', '/arsiv', '/arsiv/gorsel/{aid}', '/arsiv/gorsel/{aid}?kucuk=1',
              '/yonetim/yedekler', '/yonetim/ayarlar', '/yonetim/sistem-durumu.json', '/durum.json', '/manus-routes.json',
              '/yonetim/api-anahtarlari', '/yonetim/erisim']
TEKNIK_POST = [('/bot', {'islem': 'bakim_ac'}), ('/bot', {'islem': 'yedek'}), ('/arsiv', {'islem': 'tara'}),
               ('/yonetim/yedekler', {'islem': 'yedek_al'}), ('/yonetim/ayarlar', {'ad': 'HATIRLATMA_GUN', 'deger': '5'})]


@pytest.mark.parametrize('rol', list(ROLLER))
def test_teknik_uclar_yalniz_sahibe_acik(web, rol):
    c, a = web
    rolleri_ac(a)
    calistir(a, "INSERT INTO tg_kullanicilar(id,username) VALUES('77','tester')")
    aid = arsiv_satiri(a)
    login(c, ROLLER[rol][0])
    beklenen = 200 if rol == 'sahip' else 403
    for url in TEKNIK_GET:
        url = url.format(aid=aid)
        r = c.get(url)
        assert r.status_code == beklenen, (rol, url, r.status_code)
        if beklenen == 403 and url == '/bot':
            assert 'yalnız sistem sahibine açıktır' in r.data.decode()  # açıklayıcı 403 metni
    for url, veri in TEKNIK_POST:
        r = c.post(url, data={'csrf': csrf(c), **veri})
        if rol == 'sahip':
            assert r.status_code in (200, 302), (rol, url, r.status_code)
        else:
            assert r.status_code == 403, (rol, url, r.status_code)
    if rol != 'sahip':
        # Hiçbir teknik işlem yapılmadı: bakım kapalı, yedek alınmadı, ayar yazılmadı
        assert not satirlar(a, "SELECT 1 FROM denetim WHERE islem IN ('bot_bakim','bot_yedek','ayar_degistir')")
    # İş sayfaları açık kalır (süperadmin: katalog, kullanıcılar; herkes: kayıtlar). 2.6.0 (R): İşlem Geçmişi yalnız
    # süperadmin ve sahipte; proje kullanıcısına 403.
    for url in ('/', '/kayitlar', '/bildirimler'):
        assert c.get(url).status_code == 200, (rol, url)
    for url in ('/denetim', '/denetim.csv'):
        assert c.get(url).status_code == (200 if rol in ('sahip', 'admin') else 403), (rol, url)
    for url in ('/yonetim/katalog', '/yonetim/kullanicilar', '/yonetim/katalog/kategori-temizligi'):
        assert c.get(url).status_code == (200 if rol in ('sahip', 'admin') else 403), (rol, url)


def test_sahip_gerekli_kumesi_ve_teknik_mi():
    from app import panel  # noqa: F401  (uçlar içe aktarılınca kaydolur)
    for uc in ('bot_sayfasi', 'bot_islemler_json', 'bot_kullanici_detay', 'arsiv', 'arsiv_gorsel', 'durum_json', 'route_manifest',
               'yonetim_api_anahtarlari', 'yonetim_erisim', 'isletim.yedekler', 'isletim.ayarlar', 'isletim.sistem_durumu_json'):
        assert uc in yetki.SAHIP_GEREKLI_EYLEMLER, uc
    # isletim işlev adları önek olmadan kümeye girmez (aynı adlı başka uç kapanmasın)
    assert not {'yedekler', 'ayarlar', 'sistem_durumu_json'} & yetki.SAHIP_GEREKLI_EYLEMLER
    assert yetki.teknik_mi('sahip') and not yetki.teknik_mi('admin') and not yetki.teknik_mi('OF:oku,kt')
    assert yetki.teknik_mi(yetki.coz('sahip')) and not yetki.teknik_mi(yetki.coz('admin')) and not yetki.teknik_mi(None)


# ================================================================ A3: İşlem Geçmişi — IP ve teknik olaylar

TEKNIK_ORNEK = ['erisim_red', 'erisim_ayar', 'csrf_hata', 'sunucu_hata', 'ayar_degistir', 'ayar_varsayilan', 'api_anahtar_olustur',
                'api_anahtar_ip', 'telegram_admin_giris', 'telegram_admin_giris_hata', 'giris_kilit', 'yedek_al', 'bot_yedek',
                'bot_bakim_ac', 'bot_bakim', 'bot_kontrol', 'denetim_aktar', 'veri_aktarimi', 'veri_aktarimi_indir']
HESAP_ORNEK = ['2fa_ac', '2fa_sifirla', 'kullanici_ekle', 'kullanici_guncelle', 'giris', 'bot_onayla']


def test_teknik_islem_sinifi():
    for kod in TEKNIK_ORNEK:
        assert teknik_yuzey.teknik_islem_mi(kod), kod
    for kod in HESAP_ORNEK + ['onayla', 'sil', 'yorum_ekle', 'sahip_atama', '', None]:
        assert not teknik_yuzey.teknik_islem_mi(kod), kod
    import sqlite3
    c = sqlite3.connect(':memory:')
    c.execute('CREATE TABLE d(islem TEXT)')
    c.executemany('INSERT INTO d VALUES(?)', [(k,) for k in TEKNIK_ORNEK + HESAP_ORNEK] + [(None,), ('apixanahtar_x',)])
    sql, par = teknik_yuzey.sql_disla('islem')
    kalan = sorted(str(r[0]) for r in c.execute('SELECT islem FROM d WHERE ' + sql, par))
    # LIKE kullanılmadığı için '_' joker değil: 'apixanahtar_x' teknik sayılmaz; NULL satır da kalır
    assert kalan == sorted([str(k) for k in HESAP_ORNEK] + ['None', 'apixanahtar_x'])


def _denetim_tohumla(a):
    kid = seed(a)
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            for kod in TEKNIK_ORNEK:
                db.denetim_yaz(c, 'sistemci', kod, ip='203.0.113.9', hedef_turu='sistem', aciklama='teknik-' + kod)
            for kod in HESAP_ORNEK:
                db.denetim_yaz(c, 'testadmin', kod, ip='198.51.100.7', hedef_turu='hesap', hedef_id='okur', aciklama='hesap-' + kod)
            db.denetim_yaz(c, 'testadmin', 'onayla', proje='OF', anahtar='tg:1:2:3', ip='198.51.100.7', aciklama='kayit-onay')
    finally:
        c.close()
    return kid


def _csv(c, url='/denetim.csv'):
    r = c.get(url)
    assert r.status_code == 200
    return list(csv.reader(io.StringIO(r.data.decode('utf-8-sig')), delimiter=';'))


def test_superadmin_ip_ve_teknik_olaylari_gormez_sahip_gorur(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    _denetim_tohumla(a)
    login(c)  # süperadmin
    html = c.get('/denetim').data.decode()
    assert '<th>IP</th>' not in html and '203.0.113.9' not in html and '198.51.100.7' not in html
    assert 'teknik-' not in html, 'teknik olay satırı süperadmine görünmemeli'
    for kod in ('2fa_ac', 'kullanici_ekle'):
        assert 'hesap-' + kod in html, kod  # hesap olayları görünür
    assert 'kayit-onay' in html
    assert 'Kayıt no, personel, kullanıcı, açıklama"' in html  # arama ipucunda IP yok
    # IP ile arama süperadminde sonuç vermez; işlem süzgeci teknik kodu açmaz
    assert 'hesap-' not in c.get('/denetim?q=198.51.100.7').data.decode()
    assert 'teknik-' not in c.get('/denetim?islem=erisim_red').data.decode()
    assert 'teknik-' not in c.get('/denetim?q=teknik').data.decode()
    satir = _csv(c)
    assert satir[0][-1] != 'IP' and 'IP' not in satir[0]
    kodlar = {s[3] for s in satir[1:]}
    assert not {k for k in kodlar if teknik_yuzey.teknik_islem_mi(k)}, kodlar
    assert {'2fa_ac', 'kullanici_ekle', 'onayla'} <= kodlar
    assert not any('203.0.113.9' in h or '198.51.100.7' in h for s in satir for h in s)
    # Ana sayfa "Son işlemler": teknik olay adı yok, hesap olayı var
    ana = c.get('/').data.decode()
    assert 'İzinsiz adresten erişim engellendi' not in ana and 'Çalışma ayarını değiştirdi' not in ana
    assert 'İşlem Geçmişi CSV indirdi' not in ana
    cikis(c)
    # Sahip: IP sütunu, IP araması, teknik olaylar ve CSV'de IP sütunu
    login(c, 'sahip1')
    html = c.get('/denetim').data.decode()
    assert '<th>IP</th>' in html and '203.0.113.9' in html and 'teknik-' in html
    assert 'teknik-erisim_red' in c.get('/denetim?q=203.0.113.9').data.decode()
    satir = _csv(c, '/denetim.csv?islem=erisim_red')
    assert satir[0][-1] == 'IP' and len(satir) == 2 and satir[1][3] == 'erisim_red' and satir[1][-1] == '203.0.113.9'
    kodlar = {s[3] for s in _csv(c)[1:]}
    assert set(TEKNIK_ORNEK) <= kodlar
    # süperadminin CSV indirmesi (denetim_aktar) sahibe görünür
    assert satirlar(a, "SELECT COUNT(*) n FROM denetim WHERE islem='denetim_aktar' AND kullanici='testadmin'")[0]['n'] >= 1


def test_ana_sayfa_son_islemler_sahipte_teknik_olaylari_gosterir(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    con = db.baglan(a['DB'])
    try:
        db.denetim_yaz(con, 'sistemci', 'erisim_red', ip='203.0.113.9', hedef_turu='sistem')
        db.denetim_yaz(con, 'sistemci', 'ayar_degistir', hedef_turu='sistem')
    finally:
        con.close()
    login(c, 'sahip1')
    ana = c.get('/').data.decode()
    assert 'İzinsiz adresten erişim engellendi' in ana and 'Çalışma ayarını değiştirdi' in ana
    cikis(c); login(c)
    ana = c.get('/').data.decode()
    assert 'İzinsiz adresten erişim engellendi' not in ana and 'Çalışma ayarını değiştirdi' not in ana


# ================================================================ A2: 'sistem' bildirimleri yalnız sahibe

KIRMIZI = [{'kod': 'yedek', 'ad': 'Son yedek', 'renk': 'kirmizi', 'aciklama': 'Yedek yok.', 'komut': 'sudo /usr/local/sbin/kanit-yedek.sh'}]


def test_sistem_bildirimi_yalniz_sahibe_eski_satirlar_temizlenir(web):
    c, a = web
    seed(a)
    hesap(a, 'sahip1', 'sahip'); hesap(a, 'ikinci', 'admin'); hesap(a, 'lider', 'OF:oku,kt')
    # 2.4.x'ten kalan: süperadmine yazılmış eski 'sistem' bildirimi
    kid = satirlar(a, 'SELECT id FROM kayitlar LIMIT 1')[0]['id']
    calistir(a, "INSERT INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES(?,?,?,?,?,?,?,?)",
             ('testadmin', kid, '', 'sistem:yedek:2026-01-01', 'sistem', 'sistem', 'Sistem: eski Komut: sudo x', db.simdi()))
    assert durum._alicilar(db.baglan(a['DB'])) == ['sahip1']
    con = db.baglan(a['DB'])
    try:
        assert durum.uyari_uret(con, KIRMIZI, datetime(2026, 11, 26, 15, 0)) == 1
    finally:
        con.close()
    sistem = satirlar(a, "SELECT kullanici_adi FROM mesaj_bildirimleri WHERE tur='sistem'")
    assert [s['kullanici_adi'] for s in sistem] == ['sahip1'], 'süperadmin ve proje admini sistem bildirimi almaz; eski satır silinir'
    login(c)
    j = c.get('/bildirim.json').get_json()
    assert not [b for b in j['bildirimler'] if b['tur'] == 'sistem']
    assert 'Sistem:' not in c.get('/bildirimler').data.decode()
    cikis(c); login(c, 'sahip1')
    assert [b for b in c.get('/bildirim.json').get_json()['bildirimler'] if b['tur'] == 'sistem']
    # Kırmızı satır yokken de eski satırlar temizlenir (her tur)
    calistir(a, "INSERT INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES(?,?,?,?,?,?,?,?)",
             ('ikinci', kid, '', 'sistem:bot:2026-01-02', 'sistem', 'sistem', 'Sistem: eski', db.simdi()))
    con = db.baglan(a['DB'])
    try:
        assert durum.uyari_uret(con, [dict(KIRMIZI[0], renk='yesil')]) == 0
    finally:
        con.close()
    assert not satirlar(a, "SELECT 1 FROM mesaj_bildirimleri WHERE tur='sistem' AND kullanici_adi='ikinci'")


def test_ana_sayfa_sistem_karti_ve_bot_durumu_yalniz_sahip(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    login(c)
    html = c.get('/').data.decode()
    assert 'id="sistem-durumu"' not in html and 'data-bot-durumu' not in html and 'Bot çalışıyor' not in html
    assert 'data-surum-satiri' in html
    cikis(c); login(c, 'sahip1')
    html = c.get('/').data.decode()
    assert 'id="sistem-durumu"' in html and 'data-bot-durumu' in html and 'Yalnız sahip' in html


# ================================================================ A4: sahip ataması ve 2FA zorunluluğu hedef kuralı

def test_sahip_ata_ilk_kurulumda_superadmine_acik(web):
    c, a = web
    login(c)
    assert 'id="sahip-ata"' in c.get('/yonetim/kullanicilar').data.decode()
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'sahip_ata', 'ad': 'testadmin', 'onay': 'testadmin'})
    assert r.status_code == 302 and kullanicilar.bul(a, 'testadmin')['yetki'] == 'sahip'


@pytest.mark.parametrize('gecmis', ['pasif_sahip', 'dusurulmus_sahip', 'atama_kaydi'])
def test_sahip_ata_sahip_gecmisi_varsa_superadmine_403(web, gecmis):
    c, a = web
    hesap(a, 'eski', 'sahip')
    if gecmis == 'pasif_sahip':
        calistir(a, "UPDATE panel_kullanicilari SET aktif=0 WHERE kullanici_adi='eski'")  # kilitli/pasif bırakılmış sahip
    elif gecmis == 'dusurulmus_sahip':
        calistir(a, "UPDATE panel_kullanicilari SET yetki='admin' WHERE kullanici_adi='eski'")  # denetimde kullanici_ekle → sahip kalır
    else:
        calistir(a, "UPDATE panel_kullanicilari SET yetki='admin' WHERE kullanici_adi='eski'")
        calistir(a, "DELETE FROM denetim")
        con = db.baglan(a['DB'])
        try:
            db.denetim_yaz(con, 'x', 'sahip_atama', anahtar='eski', yeni={'yetki': 'sahip'})
        finally:
            con.close()
    assert not kullanicilar.aktif_sahip_var(a) and kullanicilar.sahip_gecmisi_var(a)
    login(c)
    html = c.get('/yonetim/kullanicilar').data.decode()
    assert 'id="sahip-ata"' not in html
    r = c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'sahip_ata', 'ad': 'testadmin', 'onay': 'testadmin'})
    assert r.status_code == 403 and 'yalnız sahip yapar' in r.data.decode() and 'kullanici-rol' in r.data.decode()
    assert kullanicilar.bul(a, 'testadmin')['yetki'] == 'admin'
    # Kurtarma sunucuda: CLI kullanici-rol (kullanicilar.guncelle) çalışmaya devam eder
    from app import cli
    import contextlib
    eski_argv, eski_ayar = sys.argv, cli.AYAR
    try:
        sys.argv = ['app.cli', 'kullanici-rol', 'testadmin', 'sahip']; cli.AYAR = a
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main()
    finally:
        sys.argv, cli.AYAR = eski_argv, eski_ayar
    assert kullanicilar.bul(a, 'testadmin')['yetki'] == 'sahip'


def test_sahip_gecmisi_yokken_bos_kurulum(web):
    c, a = web
    hesap(a, 'ikinci', 'admin')
    assert not kullanicilar.sahip_gecmisi_var(a)
    con = db.baglan(a['DB'])
    try:
        assert not kullanicilar.sahip_gecmisi_var(con)
    finally:
        con.close()


def test_iki_adim_zorunlu_hedef_kurali(web):
    c, a = web
    hesap(a, 'ikinci', 'admin'); hesap(a, 'sahip1', 'sahip'); hesap(a, 'okur', 'OF:oku')
    for ad in ('ikinci', 'sahip1', 'okur'):
        kullanicilar.guncelle(a, ad, iki_adim_zorunlu=0)
    login(c)

    def zorunlu(ad, deger):
        return c.post('/yonetim/kullanicilar', data={'csrf': csrf(c), 'islem': 'iki_adim_zorunlu', 'ad': ad, 'iki_adim_zorunlu': deger})
    assert zorunlu('ikinci', '1').status_code == 403 and kullanicilar.bul(a, 'ikinci')['iki_adim_zorunlu'] == 0
    assert zorunlu('sahip1', '1').status_code == 403 and kullanicilar.bul(a, 'sahip1')['iki_adim_zorunlu'] == 0
    assert zorunlu('okur', '1').status_code == 302 and kullanicilar.bul(a, 'okur')['iki_adim_zorunlu'] == 1
    assert zorunlu('testadmin', 'politika').status_code == 302 and kullanicilar.bul(a, 'testadmin')['iki_adim_zorunlu'] is None
    cikis(c); login(c, 'sahip1')
    assert zorunlu('ikinci', '1').status_code == 302 and kullanicilar.bul(a, 'ikinci')['iki_adim_zorunlu'] == 1


# ================================================================ A5: Yönetim menüsü ve etiketler

TEKNIK_MENU = ('href="/bot"', 'href="/arsiv"', 'href="/yonetim/yedekler"', 'href="/yonetim/ayarlar"',
               'href="/yonetim/api-anahtarlari"', 'href="/yonetim/erisim"')


def test_menu_gruplari_role_gore(web):
    c, a = web
    rolleri_ac(a)
    login(c)
    html = c.get('/').data.decode()
    assert 'data-yonetim-grup="firma"' in html and 'data-yonetim-grup="sahip"' not in html
    assert 'href="/yonetim/katalog"' in html and 'href="/yonetim/kullanicilar"' in html
    assert 'Süperadmin — firma yöneticisi' in html and 'data-rol="Süperadmin"' in html
    for t in TEKNIK_MENU:
        assert t not in html, t
    cikis(c); login(c, 'sahip1')
    html = c.get('/').data.decode()
    menu = html.split('id="yonetim-acilir"', 1)[1].split('</nav>', 1)[0]
    firma = menu.split('data-yonetim-grup="firma"', 1)[1].split('data-yonetim-grup="sahip"', 1)[0]
    sahip = menu.split('data-yonetim-grup="sahip"', 1)[1]
    assert '>Firma<' in firma and 'href="/yonetim/katalog"' in firma and 'href="/yonetim/kullanicilar"' in firma
    assert '>Yalnız sahip<' in sahip
    for t in TEKNIK_MENU:
        assert t in sahip and t not in firma, t
    assert 'Sahip — sistem sahibi (teknik)' in html and 'data-rol="Sahip"' in html
    for ad, etiket in (('lider', 'Proje admini'), ('bakan', 'Görüntüleyici')):
        cikis(c); login(c, ad)
        html = c.get('/').data.decode()
        assert 'id="yonetim-acilir"' not in html and ('data-rol="%s"' % etiket) in html, ad


def test_etiketler_ve_rol_secici_aciklamalari(web):
    assert yetki.ROL_ADLARI == {'sahip': 'Sahip', 'superadmin': 'Süperadmin', 'proje': 'Proje kullanıcısı'}
    assert yetki.rol_etiketi(yetki.coz('OF:oku,kt')) == 'Proje admini'
    assert yetki.rol_etiketi(yetki.coz('OF:oku,duzenle')) == 'Düzenleyici'
    assert yetki.rol_etiketi(yetki.coz('OF:oku')) == 'Görüntüleyici'
    assert 'firma yöneticisi' in yetki.ozet('admin') and 'sistem sahibi, teknik' in yetki.ozet('sahip')
    assert yetki.rol_alt_etiketi(yetki.coz('admin')) == 'Süperadmin — firma yöneticisi'
    assert yetki.rol_alt_etiketi(yetki.coz('sahip')) == 'Sahip — sistem sahibi (teknik)'
    # saklanan değerler değişmedi
    assert yetki.kanonikle('Süperadmin') == 'admin' and yetki.kanonikle('sahip') == 'sahip'
    c, a = web
    hesap(a, 'okur', 'OF:oku')
    login(c)
    html = c.get('/yonetim/kullanicilar').data.decode()
    # 2.5.1 (I): rol seçicide rol sınıfı adları; hesap etiketi (Görüntüleyici / Düzenleyici / Proje admini) proje seviyesinden gelir.
    # Sahip seçeneği yalnız sahibe görünür (süperadmin zaten atayamaz).
    assert '<b>Proje kullanıcısı</b>' in html and '<b>Süperadmin — firma yöneticisi</b>' in html and 'Yalnız sahip atayabilir.' in html
    assert 'name="rol" value="sahip"' not in html
    assert 'firma yöneticisi · tüm projeler' in html
    assert "var adlar={admin:'Proje kullanıcısı',superadmin:'Süperadmin',sahip:'Sahip'}" in html


def test_kategori_temizligi_superadminde_teknik_metin_yok(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    login(c)
    html = c.get('/yonetim/katalog/kategori-temizligi').data.decode()
    assert 'sudo' not in html and 'kanit-yedek.sh' not in html and 'action="/yonetim/yedekler"' not in html
    assert 'data-yedek-sahipte' in html and 'Sistem sahibinden yedek almasını isteyin' in html
    assert 'python -m app.cli' not in html
    cikis(c); login(c, 'sahip1')
    html = c.get('/yonetim/katalog/kategori-temizligi').data.decode()
    assert 'kanit-yedek.sh' in html and 'action="/yonetim/yedekler"' in html and 'data-yedek-sahipte' not in html


def test_telegram_profilinde_bot_durumu_baglantisi_yalniz_sahip(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    seed(a)
    calistir(a, "UPDATE kayitlar SET ekleyen_id='77'")
    calistir(a, "INSERT INTO tg_kullanicilar(id,username) VALUES('77','tester')")
    login(c)
    html = c.get('/telegram/kullanici/77/kanitlar').data.decode()
    assert 'href="/bot/kullanici/77"' not in html
    cikis(c); login(c, 'sahip1')
    assert 'href="/bot/kullanici/77"' in c.get('/telegram/kullanici/77/kanitlar').data.decode()


# ================================================================ Tarayıcı (Node + Playwright yoksa atlanır)

TARAYICI_BETIK = Path(__file__).with_name('roller_tarayici.js')


def _playwright_var():
    import shutil
    import subprocess
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_roller_menu_ana_sayfa_islem_gecmisi(web, tmp_path):
    import subprocess
    import threading
    from waitress.server import create_server
    from app import panel
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    seed(a)
    con = db.baglan(a['DB'])
    try:
        db.denetim_yaz(con, 'sistemci', 'erisim_red', ip='203.0.113.9', hedef_turu='sistem', aciklama='teknik-erisim')
        db.denetim_yaz(con, 'testadmin', '2fa_ac', ip='198.51.100.7', hedef_turu='hesap', hedef_id='testadmin', aciklama='hesap-2fa')
    finally:
        con.close()
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p250-A'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=240, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-4000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass


# ================================================================ 2.5.0-A düzeltmeleri (inceleme bulguları)

def _eski_sistem_satiri(a, kime, metin):
    kid = satirlar(a, 'SELECT id FROM kayitlar LIMIT 1')[0]['id']
    calistir(a, "INSERT INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES(?,?,?,?,?,?,?,?)",
             (kime, kid, '', 'sistem:yedek:2026-01-01', 'sistem', 'sistem', metin, db.simdi()))


def test_eski_sistem_bildirimi_temizlik_beklenmeden_superadmine_gorunmez(web):
    """Temizlik turu (uyari_uret) hiç çalışmasa bile (HATIRLATMA_KONTROL_DK=0) okuma tarafı 'sistem' türünü süzer."""
    c, a = web
    seed(a)
    hesap(a, 'sahip1', 'sahip')
    _eski_sistem_satiri(a, 'testadmin', 'Sistem: eski Komut: sudo gizli-komut')
    _eski_sistem_satiri(a, 'sahip1', 'Sistem: sahip Komut: sudo sahip-komut')
    login(c)
    j = c.get('/bildirim.json').get_json()
    assert not [b for b in j['bildirimler'] if b['tur'] == 'sistem'] and 'gizli-komut' not in str(j)
    html = c.get('/bildirimler').data.decode()
    assert 'gizli-komut' not in html and "value=\"sistem\"" not in html
    assert 'gizli-komut' not in c.get('/bildirimler?tur=sistem').data.decode()
    cikis(c); login(c, 'sahip1')
    assert [b for b in c.get('/bildirim.json').get_json()['bildirimler'] if b['tur'] == 'sistem']
    html = c.get('/bildirimler').data.decode()
    assert 'sahip-komut' in html and 'value="sistem"' in html


def test_eski_sistem_bildirimi_acilista_temizlenir_is_kapaliyken_de(web, monkeypatch):
    from app import panel, hatirlatma
    c, a = web
    seed(a)
    _eski_sistem_satiri(a, 'testadmin', 'Sistem: eski Komut: sudo x')
    monkeypatch.setattr(hatirlatma, 'ayarlar', lambda *x, **k: {'kontrol_dk': 0})
    assert panel._start_hatirlatma_isi() is None
    assert not satirlar(a, "SELECT 1 FROM mesaj_bildirimleri WHERE tur='sistem'")


def test_denetim_islem_onerileri_superadminde_teknik_kod_yok(web):
    c, a = web
    hesap(a, 'sahip1', 'sahip')
    login(c)
    liste = c.get('/denetim').data.decode().split('id="islem-listesi"', 1)[1].split('</datalist>', 1)[0]
    for kod in ('erisim_red', 'erisim_ayar', 'csrf_hata', 'denetim_aktar', 'ayar_degistir'):
        assert ('value="%s"' % kod) not in liste, kod
    assert 'value="kullanici_ekle"' in liste or 'value="kt"' in liste
    cikis(c); login(c, 'sahip1')
    liste = c.get('/denetim').data.decode().split('id="islem-listesi"', 1)[1].split('</datalist>', 1)[0]
    assert 'value="erisim_red"' in liste


def test_proje_kullanicisi_hesap_etiketi_gercek_yetkiden(web):
    c, a = web
    hesap(a, 'bakan', 'OF:oku'); hesap(a, 'lider', 'OF:oku,kt'); hesap(a, 'duzen', 'OF:oku,duzenle')
    assert kullanicilar.onay_gerekli({'yetki': 'OF:oku', 'aktif': 1}, 'admin') == 'Rol değişikliği: Görüntüleyici → Süperadmin'
    assert kullanicilar.onay_gerekli({'yetki': 'OF:oku,kt', 'aktif': 1}, 'admin') == 'Rol değişikliği: Proje admini → Süperadmin'
    assert kullanicilar.onay_gerekli({'yetki': 'admin', 'aktif': 1}, 'OF:oku,duzenle') == 'Rol değişikliği: Süperadmin → Düzenleyici'
    login(c)  # sahip hiç atanmamış: sahip adayı listesi görünür
    html = c.get('/yonetim/kullanicilar').data.decode()
    # 2.6.0-S3 (S3-06): listede (sahip adayı seçimi dahil) Projeler sütunuyla aynı seviye adı: yalnız onay yetkisi "Onay"
    assert 'bakan · Görüntüleyici' in html and 'lider · Onay' in html and 'duzen · Düzenleyici' in html
    assert 'bakan · Proje admini' not in html


def test_onay_metinleri_proje_admini_adiyla(web):
    for yol in ('app/templates/kayitlar.html', 'app/templates/telegram_kayitlari.html'):
        metin = (Path(__file__).resolve().parents[1] / yol).read_text(encoding='utf-8')
        assert 'akım lideri onay' not in metin and 'akım liderinin onay' not in metin, yol
