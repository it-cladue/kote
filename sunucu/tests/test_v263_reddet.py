# -*- coding: utf-8 -*-
"""2.6.3 — Kaydı reddetme (Reddet / Reddi geri al).

Operatör isteği: "onayla var da reddet yok onu da ekleyelim sisteme." Takım lideri bir kanıtı geçersiz sayacaksa artık silmek
zorunda değil: kalıcı, nedenli, geri alınabilir bir RED durumu (kayitlar.red, red_kim, red_zaman, red_neden; yalnız ekleme).

Kapsam: (a) göç — 2.6.2 (509d874) koduyla oluşturulmuş DB'yi yeni kod açınca sütunlar ve bayrak eklenir, mevcut kayıtlar red=0 kalır;
(b) /kayit/<id>/red rotası: reddet, geri al, reddedilmişi onayla, 400'ler, 403, 409 (sürüm ve kilit), neden 300'e kırpılır;
(c) bekleyen sayıları (Kayıtlar sekmesi, menü, zil, Bekleyen onaylar ve özeti, hatırlatma, ana sayfa kartı, API /ozet) red sonrası düşer,
geri almada geri gelir; (d) Kayıtlar 'Reddedilen' sekmesi, pencere JSON'u, Excel sütunları / özet satırı / dosya adı; (e) Telegram
kuyruğu ve bot düzeltme engeli; (f) API alanları ve durum=reddedilen; (g) veri aktarımı; (h) personel raporu; (i) kaynak tarama;
(j) Playwright (Node + Playwright yoksa atlanır)."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import openpyxl
import pytest

from app import api, api_anahtarlari as aa, bekleyen, bot_bildirim, db, hatirlatma, kilit, kullanicilar, panel
from app import personel_ozeti as po
from app import veri_aktarimi as va
from test_web import web, login, csrf  # noqa: F401

SUNUCU = Path(__file__).resolve().parents[1]
APP = SUNUCU / 'app'
SIFRE = 'Test-Password-123!'
ESKI_SURUM = '509d874'  # 2.6.2 (canlıda kurulu)


@pytest.fixture(autouse=True)
def _ortam(monkeypatch):
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()
    for k in ('API_ACIK', 'API_DAKIKA_SINIRI', 'BOT_ONAY_BILDIRIMI', 'BOT_SILME_BILDIRIMI', 'BOT_RED_BILDIRIMI', 'BOT_ONAY_TOPLAMA_SN'):
        monkeypatch.delenv(k, raising=False)
    yield
    api.HIZ.sifirla(); api.YETKISIZ_HIZ.sifirla()


def hesap(a, ad, rol):
    kullanicilar.ekle(a, ad, rol, SIFRE); kullanicilar.guncelle(a, ad, sifre_degistir=0)


_SIRA = [0]


def ekle(a, proje='OF', gun=2, **cols):
    _SIRA[0] += 1
    tarih = (datetime.now() - timedelta(days=gun)).strftime('%Y-%m-%d %H:%M:%S')
    cols.setdefault('anahtar', 'v263:%d:%d' % (_SIRA[0], os.getpid())); cols.setdefault('kaynak', 'telegram')
    cols.setdefault('personel', 'P%03d' % _SIRA[0]); cols.setdefault('kategori', 'HGST'); cols.setdefault('kategori_code', 'hgst')
    cols.setdefault('tarih', tarih); cols.setdefault('guncelleme', tarih)
    cols['proje'] = proje
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            return c.execute('INSERT INTO kayitlar(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')',
                             list(cols.values())).lastrowid
    finally:
        c.close()


def tg_kayit(a, chat='1', gun=0):
    return ekle(a, gun=gun, anahtar='tg:123:%s:%d' % (chat, _SIRA[0] + 1000), ekleyen_id=chat, ekleyen_ad='Ali', chat_id=chat,
                telegram_bot_id='123')


def sorgu(a, sql, *par):
    c = db.baglan(a['DB'])
    try:
        return [dict(r) for r in c.execute(sql, par)]
    finally:
        c.close()


def satir(a, kid):
    return sorgu(a, 'SELECT * FROM kayitlar WHERE id=?', kid)[0]


def reddet(c, kid, deger='1', **ek):
    return c.post('/kayit/%d/red' % kid, data=dict(csrf=csrf(c), deger=deger, **ek))


def cikis(c):
    c.post('/cikis', data={'csrf': csrf(c)})


def anahtar(a, **kw):
    c = db.baglan(a['DB'])
    try:
        return aa.olustur(c, kw.pop('ad', 'Red testi'), kw.pop('projeler', '*'), olusturan='testadmin', **kw)[1]
    finally:
        c.close()


def B(k):
    return {'Authorization': 'Bearer ' + k}


XHR = {'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'}


# =============================================================== (a) göç
def _eski_kod(hedef):
    """509d874'ün sunucu/app ağacı (git archive). git ya da commit yoksa None."""
    kok = Path(os.environ.get("KANIT_DEPO_KOKU") or SUNUCU.parent)  # dışarıdaki bir kopyada koşarken depo kökü
    if not shutil.which('git'):
        return None
    arsiv = subprocess.run(['git', '-C', str(kok), 'archive', ESKI_SURUM, 'sunucu/app'], capture_output=True, timeout=120)
    if arsiv.returncode != 0:
        return None
    import tarfile
    with tarfile.open(fileobj=io.BytesIO(arsiv.stdout)) as t:
        t.extractall(hedef)
    return Path(hedef) / 'sunucu'


def test_a_goc_eski_db_sutun_bayrak_ve_sayilar(tmp_path):
    eski = _eski_kod(tmp_path / 'eski')
    if eski is None:
        pytest.skip('git ya da %s yok' % ESKI_SURUM)
    yol = tmp_path / 'veri' / 'panel.db'
    betik = (
        "import sys; sys.path.insert(0, %r)\n"
        "from app import db\n"
        "c = db.baglan(%r)\n"
        "with db.transaction(c):\n"
        "    for i, (kt, sil) in enumerate([(0, 0), (0, 0), (1, 0), (0, 1)]):\n"
        "        c.execute(\"INSERT INTO kayitlar(anahtar,proje,kategori,kt,silindi,tarih) VALUES(?,?,?,?,?,'2026-11-20 10:00:00')\", ('e:%%d' %% i, 'OF', 'HGST', kt, sil))\n"
        "cols = {r[1] for r in c.execute('PRAGMA table_info(kayitlar)')}\n"
        "print('RED_YOK' if 'red' not in cols else 'RED_VAR')\n"
    ) % (str(eski), str(yol))
    r = subprocess.run([sys.executable, '-I', '-c', betik], capture_output=True, text=True, timeout=120, cwd=str(tmp_path))
    assert r.returncode == 0, r.stderr[-2000:]
    assert 'RED_YOK' in r.stdout  # 2.6.2 şemasında sütun yok
    c = db.baglan(str(yol))
    try:
        cols = {x['name']: x for x in c.execute('PRAGMA table_info(kayitlar)')}
        for ad in ('red', 'red_kim', 'red_zaman', 'red_neden'):
            assert ad in cols, ad
        assert cols['red']['notnull'] == 1 and str(cols['red']['dflt_value']) == '0'
        assert db.ayar_al(c, 'core_schema_263_red') == '1'
        assert [r[0] for r in c.execute('SELECT red FROM kayitlar ORDER BY id')] == [0, 0, 0, 0]
        assert c.execute('SELECT COUNT(*) FROM kayitlar WHERE ' + db.BEKLEYEN_SQL).fetchone()[0] == 2  # eski tanımla aynı
        assert c.execute('SELECT COUNT(*) FROM kayitlar WHERE kt=0 AND silindi=0').fetchone()[0] == 2
    finally:
        c.close()
    c = db.baglan(str(yol)); c.close()  # ikinci açılış zararsız (tekrarlanabilir)


def test_a_bekleyen_sql_tek_tanim():
    assert db.BEKLEYEN_SQL == 'kt=0 AND silindi=0 AND red=0'
    assert db.bekleyen_sql('k') == 'k.kt=0 AND k.silindi=0 AND k.red=0' and db.bekleyen_sql() == db.BEKLEYEN_SQL


# =============================================================== (b) rota
def test_b_reddet_geri_al_ve_onayla(web):
    c, a = web
    login(c)
    kid = ekle(a)
    r = reddet(c, kid, sebep='Görsel başka üyeye ait', surum='1')
    assert r.status_code == 200 and r.json['ok'] and r.json['red'] == 1 and r.json['degisiklik'] is True and 'damga' in r.json
    s = satir(a, kid)
    assert (s['red'], s['red_kim'], s['red_neden'], s['kt'], s['silindi'], s['surum']) == (1, 'testadmin', 'Görsel başka üyeye ait', 0, 0, 2)
    assert s['red_zaman']
    # Aynı duruma ikinci kez: değişiklik yok
    assert reddet(c, kid).json['degisiklik'] is False
    # Pencere JSON'u
    d = c.get('/kayit/%d' % kid, headers=XHR).json
    assert d['red'] == 1 and d['reddedildi'] is True and d['red_kim'] == 'testadmin' and d['red_neden'] == 'Görsel başka üyeye ait'
    assert d['bekleme'] is None and d['izin_kt'] is True
    # Denetim: 'reddet', açıklama = neden
    den = sorgu(a, "SELECT islem,aciklama,eski,yeni FROM denetim WHERE islem IN ('reddet','red_kaldir') ORDER BY id")
    assert den[0]['islem'] == 'reddet' and den[0]['aciklama'] == 'Görsel başka üyeye ait'
    # Reddi geri al: bekleyene döner, alanlar temizlenir
    r = reddet(c, kid, '0', surum='2')
    assert r.status_code == 200 and r.json['red'] == 0
    s = satir(a, kid)
    assert (s['red'], s['red_kim'], s['red_zaman'], s['red_neden'], s['kt']) == (0, None, None, None, 0)
    den = sorgu(a, "SELECT islem,aciklama FROM denetim WHERE islem IN ('reddet','red_kaldir') ORDER BY id")
    assert [x['islem'] for x in den] == ['reddet', 'red_kaldir'] and den[1]['aciklama'] is None  # eski neden 'eski' JSON'unda
    # Yeniden reddet, sonra Onayla (mevcut kt yolu): red temizlenir, denetimde 'onayla' + eski red bilgisi
    reddet(c, kid, sebep='tekrar')
    r = c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '1'})
    assert r.status_code == 200 and r.json['kt'] == 1
    s = satir(a, kid)
    assert (s['kt'], s['red'], s['red_kim'], s['red_zaman'], s['red_neden']) == (1, 0, None, None, None)
    son = sorgu(a, "SELECT islem,eski,yeni FROM denetim WHERE islem='onayla' ORDER BY id DESC LIMIT 1")[0]
    assert json.loads(son['eski'])['red_neden'] == 'tekrar' and str(son['yeni']) == '1'
    # Onaylı kayıt reddedilemez (önce onayı kaldır)
    r = reddet(c, kid)
    assert r.status_code == 400 and r.json['hata'] == 'Onaylı kayıt reddedilemez; önce onayı kaldırın.'
    # İşlem Geçmişi adları
    assert panel.ISLEM_ADLARI['reddet'] == 'Kaydı reddetti' and panel.ISLEM_ADLARI['red_kaldir'] == 'Reddi geri aldı'
    assert panel.DENETIM_ADLARI['reddet'] == 'Red' and panel.DENETIM_ADLARI['red_kaldir'] == 'Red geri alma'


def test_b_toplu_kt_reddedilmisle(web):
    c, a = web
    login(c)
    k1, k2 = ekle(a), ekle(a)
    reddet(c, k1); reddet(c, k2)
    r = c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(k1)], 'deger': '0'}).json
    assert r['zaten'] == 1 and r['degisen'] == 0  # reddedilmişte onay kaldırma 'zaten'
    r = c.post('/kayitlar/toplu-kt', data={'csrf': csrf(c), 'ids': [str(k1), str(k2)], 'deger': '1'}).json
    assert r['degisen'] == 2
    assert [(x['kt'], x['red'], x['red_kim']) for x in sorgu(a, 'SELECT kt,red,red_kim FROM kayitlar WHERE id IN (?,?) ORDER BY id', k1, k2)] == [(1, 0, None)] * 2


def test_b_silinmis_ve_sil_geri_al(web):
    c, a = web
    login(c)
    kid = ekle(a)
    assert c.post('/kayit/%d/sil' % kid, data={'csrf': csrf(c)}).json['ok']
    r = reddet(c, kid)
    assert r.status_code == 400 and r.json['hata'] == 'Silinen kayıt reddedilemez; önce geri alın.'
    c.post('/kayit/%d/geri-al' % kid, data={'csrf': csrf(c)})
    assert reddet(c, kid).status_code == 200
    # Reddedilmiş kayıt silinebilir; silme geri alınırsa red korunur
    assert c.post('/kayit/%d/sil' % kid, data={'csrf': csrf(c)}).json['degisiklik'] is True
    assert c.post('/kayit/%d/geri-al' % kid, data={'csrf': csrf(c)}).json['degisiklik'] is True
    s = satir(a, kid)
    assert (s['silindi'], s['red'], s['red_kim']) == (0, 1, 'testadmin')
    d = c.get('/kayit/%d' % kid, headers=XHR).json
    assert d['reddedildi'] is True


def test_b_yetki_surum_kilit_ve_neden_kirpma(web):
    c, a = web
    hesap(a, 'okur', 'OF:oku'); hesap(a, 'onayci', 'OF:oku,kt')
    kid = ekle(a)
    login(c, 'okur')
    assert reddet(c, kid).status_code == 403
    cikis(c); login(c, 'onayci')
    assert reddet(c, kid, surum='7').status_code == 409  # sürüm uyuşmazlığı
    con = db.baglan(a['DB'])
    with db.transaction(con):
        kilit.al(con, kid, 'testadmin')  # başkası inceliyor
    con.close()
    r = reddet(c, kid)
    assert r.status_code == 409 and 'inceliyor' in r.json['hata']
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute('DELETE FROM kayit_kilitleri')
    con.close()
    uzun = 'x' * 450 + '\x00\x07'
    assert reddet(c, kid, sebep=uzun).status_code == 200
    assert satir(a, kid)['red_neden'] == 'x' * 300


# =============================================================== (c) bekleyen sayıları
def _sayilar(c, a):
    html_k = c.get('/kayitlar?donem=hepsi').get_data(as_text=True)
    sekme = {d: int(re.search(r'id="sayac-%s">(\d+)<' % d, html_k).group(1)) for d in ('bekleyen', 'onayli', 'reddedilen', 'silinen', 'hepsi')}
    ana = c.get('/').get_data(as_text=True)
    menu = re.search(r'data-bekleyen-menu-sayi>(\d+)<', ana)
    kart = re.search(r'<b data-bo-toplam>(\d+)</b>', ana)
    zil = (c.get('/bildirim.json').json.get('bekleyen') or {}).get('toplam', 0)
    bo = c.get('/bekleyen/ozet.json').json['toplam']
    sayfa = c.get('/bekleyen').get_data(as_text=True)
    bo_sayfa = int(re.search(r'<b data-bo-sayi="toplam">(\d+)</b>', sayfa).group(1))
    return dict(sekme=sekme, menu=int(menu.group(1)) if menu else 0, kart=int(kart.group(1)) if kart else 0, zil=zil, bo=bo, bo_sayfa=bo_sayfa,
                satir=len(re.findall(r'class="kayit bo-satir"', sayfa)))


def test_c_bekleyen_sayilari_duser_ve_geri_gelir(web):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    k1 = ekle(a, gun=5); ekle(a, gun=4); ekle(a, gun=1)
    login(c, 'onayci')
    once = _sayilar(c, a)
    assert once['sekme']['bekleyen'] == 3 and once['menu'] == 3 and once['kart'] == 3 and once['zil'] == 3 and once['bo'] == 3
    assert once['bo_sayfa'] == 3 and once['satir'] == 3 and once['sekme']['reddedilen'] == 0
    k = anahtar(a, yalniz_onayli=False)
    assert c.get('/api/v1/ozet', headers=B(k)).json['bekleyen'] == 3
    assert reddet(c, k1, sebep='geçersiz').status_code == 200
    sonra = _sayilar(c, a)
    assert sonra['sekme']['bekleyen'] == 2 and sonra['sekme']['reddedilen'] == 1 and sonra['sekme']['hepsi'] == 3
    assert (sonra['menu'], sonra['kart'], sonra['zil'], sonra['bo'], sonra['bo_sayfa'], sonra['satir']) == (2, 2, 2, 2, 2, 2)
    oz = c.get('/api/v1/ozet', headers=B(k)).json
    assert oz['bekleyen'] == 2 and oz['reddedilen'] == 1 and oz['toplam'] == 3 and oz['projeler'][0]['reddedilen'] == 1
    # hatırlatma adayları ve istatistik
    con = db.baglan(a['DB'])
    try:
        ist = hatirlatma._istatistik(con, datetime.now())
        assert ist['OF']['n'] == 2 and ist['OF']['en_eski_id'] != k1
        assert bekleyen.ozet(con, ['OF'])['toplam'] == 2
        assert k1 not in [r['id'] for r in bekleyen.liste(con, ['OF'])]
    finally:
        con.close()
    rapor = hatirlatma.uret(db.baglan(a['DB']), dict(a, HATIRLATMA_KAYIT_BAZLI='1', HATIRLATMA_GUN=3), bugun=datetime.now().date())
    assert rapor['bekleyen'] == 1  # 3 günden eski bekleyen yalnız 4 günlük (5 günlük reddedildi)
    # Geri al: sayılar geri gelir
    assert reddet(c, k1, '0').status_code == 200
    geri = _sayilar(c, a)
    assert geri['sekme']['bekleyen'] == 3 and geri['sekme']['reddedilen'] == 0 and (geri['menu'], geri['zil'], geri['bo']) == (3, 3, 3)
    assert c.get('/api/v1/ozet', headers=B(k)).json['bekleyen'] == 3


def test_c_bildirim_kapanir_ve_onay_bildirimi(web, monkeypatch):
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt'); hesap(a, 'ikinci', 'OF:oku,kt')
    kid = ekle(a)
    con = db.baglan(a['DB'])
    with db.transaction(con):
        db.bildirim_uret(con, kid)
    con.close()
    assert sorgu(a, 'SELECT COUNT(*) n FROM bildirimler WHERE kayit_id=? AND okundu=0', kid)[0]['n'] >= 2
    monkeypatch.setattr(panel, '_bildirim_onay_acik', lambda: True)
    login(c, 'onayci')
    reddet(c, kid, sebep='neden')
    assert sorgu(a, 'SELECT COUNT(*) n FROM bildirimler WHERE kayit_id=? AND okundu=0', kid)[0]['n'] == 0  # 'Yeni kanıt' kapanır
    m = sorgu(a, "SELECT kullanici_adi,tur,metin FROM mesaj_bildirimleri WHERE tur='red'")
    assert {x['kullanici_adi'] for x in m} >= {'ikinci'} and 'onayci' not in {x['kullanici_adi'] for x in m}
    assert any(x['metin'] == 'Kanıt reddedildi. Neden: neden' for x in m)
    # reddedilmiş kayıt başka projeye taşınınca yeniden 'Yeni kanıt' üretilmez
    from app import katalog, kayit_islem
    con = db.baglan(a['DB'])
    try:
        hedef = next((p['code'] for p in katalog.list_projects(con) if p['code'] != 'OF' and p.get('aktif')), None)
        if hedef and kayit_islem.katalog_kategorisi(con, hedef, code='hgst'):
            with db.transaction(con):
                kayit_islem.kayit_tasi(con, con.execute('SELECT * FROM kayitlar WHERE id=?', (kid,)).fetchone(), hedef, 'hgst', 'testadmin')
            assert con.execute('SELECT COUNT(*) FROM bildirimler WHERE kayit_id=? AND okundu=0', (kid,)).fetchone()[0] == 0
    finally:
        con.close()


# =============================================================== (d) Kayıtlar sekmesi, pencere, Excel
def test_d_kayitlar_reddedilen_sekmesi_ve_excel(web):
    c, a = web
    login(c)
    k_bek = ekle(a); k_red = ekle(a); k_onay = ekle(a, kt=1, kt_kim='x', kt_zaman='2026-11-20 10:00:00'); k_sil = ekle(a, silindi=1)
    k_red_sil = ekle(a)
    reddet(c, k_red, sebep='Yanlış üye'); reddet(c, k_red_sil)
    c.post('/kayit/%d/sil' % k_red_sil, data={'csrf': csrf(c)})
    html = c.get('/kayitlar?donem=hepsi&durum=reddedilen').get_data(as_text=True)
    assert 'aria-current="page"' in html and re.search(r'class="sekme aktif reddedilen"', html)
    idler = set(int(x) for x in re.findall(r'<tr class="kayit[^"]*" data-id="(\d+)"', html))
    assert idler == {k_red}
    assert 'durum-rozet reddedildi' in html and 'data-red="1"' in html
    # sekme sırası: Reddedilen, Silinen'den önce; kısa ad "Red"
    sira = re.findall(r'id="sayac-(\w+)"', html)
    assert sira == ['bekleyen', 'onayli', 'reddedilen', 'silinen', 'hepsi']
    assert '<span class="sekme-ad-kisa">Red</span>' in html
    bek = c.get('/kayitlar?donem=hepsi&durum=bekleyen').get_data(as_text=True)
    assert set(int(x) for x in re.findall(r'<tr class="kayit[^"]*" data-id="(\d+)"', bek)) == {k_bek}
    hep = c.get('/kayitlar?donem=hepsi&durum=hepsi').get_data(as_text=True)
    assert set(int(x) for x in re.findall(r'<tr class="kayit[^"]*" data-id="(\d+)"', hep)) == {k_bek, k_red, k_onay, k_sil, k_red_sil}
    # Excel (bu görünüm) aynı süzgeç
    r = c.get('/disa-aktar.xlsx', query_string=dict(durum='reddedilen', kapsam='kayitlar', donem='hepsi'))
    assert r.status_code == 200 and 'kanit-kayitlari-reddedilen' in r.headers['Content-Disposition']
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    rows = list(wb['Kayıtlar'].iter_rows(values_only=True))
    hdr = list(rows[0])
    assert len(hdr) == 33
    i = hdr.index('Onay zamanı')
    assert hdr[i + 1:i + 4] == ['Reddeden', 'Red zamanı', 'Red nedeni']
    assert [x[0] for x in rows[1:]] == [k_red]
    x = dict(zip(hdr, rows[1]))
    assert x['Durum'] == 'Reddedildi' and x['Takım lideri onayı'] == 'Reddedildi' and x['Reddeden'] == 'testadmin'
    assert x['Red nedeni'] == 'Yanlış üye' and isinstance(x['Red zamanı'], datetime)
    bilgi = {s[0]: s[1] for s in wb['Bilgi'].iter_rows(values_only=True)}
    assert bilgi['Durum'] == 'Reddedilen'
    # Hepsi: durum metinleri ve özet satırları
    r = c.get('/disa-aktar.xlsx', query_string=dict(durum='hepsi'))
    wb = openpyxl.load_workbook(io.BytesIO(r.data))
    rows = list(wb['Kayıtlar'].iter_rows(values_only=True)); hdr = list(rows[0])
    durum = {s[0]: (s[hdr.index('Durum')], s[hdr.index('Takım lideri onayı')]) for s in rows[1:]}
    assert durum[k_bek] == ('Bekliyor', 'YOK') and durum[k_red] == ('Reddedildi', 'Reddedildi') and durum[k_onay] == ('Onaylı', 'Onaylı')
    assert durum[k_sil] == ('Silindi', 'Silindi') and durum[k_red_sil] == ('Silindi', 'Silindi')
    ozet = list(wb['Proje özeti'].iter_rows(values_only=True))
    etiket = {s[0]: s[1] for s in ozet if s and s[0]}
    assert etiket['Takım lideri onayı YOK (raporlamada kullanılmaz)'] == 1  # yalnız bekleyen; reddedilen girmez
    assert etiket['Reddedilen (raporlamada kullanılmaz)'] == 1
    assert ozet[-1][0].startswith('Takım lideri onayı YOK')


def test_d_dosya_adi_onaysiz_reddedilenleri_saymaz(web):
    c, a = web  # ONAYSIZ_GORUNUM varsayılanı 'uyar': onay yetkisi olmayan okur onaysızları görür, dosya adı sayar
    hesap(a, 'okur', 'OF:oku')
    k1, k2 = ekle(a), ekle(a)
    login(c)
    reddet(c, k1)
    cikis(c); login(c, 'okur')
    r = c.get('/disa-aktar.xlsx', query_string=dict(durum='hepsi', proje='OF'))
    assert r.status_code == 200
    assert r.headers['Content-Disposition'].endswith('kanit-kayitlari-OF-hepsi-ONAYSIZ-1.xlsx'), r.headers['Content-Disposition']
    assert panel.cikti_dosya_adi({'durum': 'reddedilen', 'proje': ['OF']}) == 'kanit-kayitlari-OF-reddedilen.xlsx'
    assert k2


def test_d_sablon_ve_js_isaretleri():
    modal = (APP / 'templates' / '_kayit_modal.html').read_text(encoding='utf-8')
    assert 'id="m-red"' in modal and 'data-kisayol="red"' in modal and 'R reddet' in modal
    js = (APP / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert "data-islem=\"reddet\"" in js and "data-islem=\"red-geri\"" in js and "'/kayit/'+k.id+'/red'" in js
    assert "sebep:'Red nedeni (isteğe bağlı)'" in js and 'sebepUzunluk:300' in js and "tus==='r'||tus==='R'" in js
    assert "Reddeden: " in js and "Neden: " in js and "reddet:'Reddedildi'" in js
    assert "durumFiltresi==='reddedilen'" in js and 'Reddi geri al' in js
    css = (APP / 'static' / 'kayit.css').read_text(encoding='utf-8')
    assert '.durum-rozet.reddedildi' in css and '.btn.uyari' in css
    bjs = (APP / 'static' / 'bekleyen.js').read_text(encoding='utf-8')
    assert "'/kayit/' + id + '/red'" in bjs and "deger: '0'" in bjs and 'toastGeriAl' in bjs and 'data-bo-reddet' in bjs
    assert 'toplu' not in re.search(r'function tekRed\(\)[\s\S]*?\n  }\n', bjs).group(0)  # toplu red yok
    bh = (APP / 'templates' / 'bekleyen.html').read_text(encoding='utf-8')
    assert 'data-bo-reddet' in bh and 'id="bo-onay-sebep"' in bh and 'maxlength="300"' in bh


# =============================================================== (e) Telegram
def test_e_bot_kuyrugu_metin_gecikme_iptal_ve_kapali(web, monkeypatch):
    c, a = web
    login(c)
    monkeypatch.setenv('BOT_ONAY_TOPLAMA_SN', '20')
    kid = tg_kayit(a, '1')
    reddet(c, kid, sebep='Yanlış <b>üye</b>')
    rows = sorgu(a, "SELECT * FROM bot_giden WHERE tur='red'")
    assert len(rows) == 1 and rows[0]['metin'] == '⛔ #%d kaydın reddedildi. Neden: Yanlış &lt;b&gt;üye&lt;/b&gt;' % kid
    assert rows[0]['chat_id'] == '1' and rows[0]['kayit_id'] == kid and rows[0]['durum'] == 'bekliyor'
    gecikme = (datetime.strptime(rows[0]['sonraki_deneme'], '%Y-%m-%d %H:%M:%S') - datetime.strptime(rows[0]['olusturma'], '%Y-%m-%d %H:%M:%S')).total_seconds()
    assert 15 <= gecikme <= 25
    # geri al: gönderilmemiş mesaj silinir
    reddet(c, kid, '0')
    assert not sorgu(a, "SELECT 1 FROM bot_giden WHERE tur='red'")
    # nedensiz
    reddet(c, kid)
    assert sorgu(a, "SELECT metin FROM bot_giden WHERE tur='red'")[0]['metin'] == '⛔ #%d kaydın reddedildi.' % kid
    # gönderilmişse geri almada ek mesaj yok
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE bot_giden SET durum='gonderildi',gonderildi=1 WHERE tur='red'")
    con.close()
    reddet(c, kid, '0')
    assert [x['durum'] for x in sorgu(a, 'SELECT durum FROM bot_giden')] == ['gonderildi']
    # anahtar kapalı
    monkeypatch.setenv('BOT_RED_BILDIRIMI', '0')
    k2 = tg_kayit(a, '2')
    reddet(c, k2)
    assert not sorgu(a, "SELECT 1 FROM bot_giden WHERE chat_id='2'")
    monkeypatch.delenv('BOT_RED_BILDIRIMI')
    # eski (30 günden eski) kayıt: mesaj yok
    eski = tg_kayit(a, '3', gun=40)
    reddet(c, eski)
    assert not sorgu(a, "SELECT 1 FROM bot_giden WHERE chat_id='3'")
    # panel kaydı (Telegram ekleyeni yok): mesaj yok
    pk = ekle(a, kaynak='panel', anahtar='panel:x:%d' % os.getpid())
    reddet(c, pk)
    assert sorgu(a, 'SELECT COUNT(*) n FROM bot_giden')[0]['n'] == 1


def test_e_red_anahtari_ayarlarda():
    from app import ayarlar
    x = ayarlar.SOZLUK['BOT_RED_BILDIRIMI']
    assert x.varsayilan == '1' and x.grup in ayarlar.GRUPLAR and x.tur == 'evet'
    assert bot_bildirim.red_acik() is True


def test_e_cli_listele_red_anahtarini_gosterir(tmp_path):
    veri = tmp_path / 'veri'; veri.mkdir()
    from app import ayarlar
    ortam = dict(os.environ, PANEL_VERI=str(veri), GYAZO_WORKER='0')
    for k in [k for k in ortam if k in ayarlar.SOZLUK]:
        ortam.pop(k)
    cli = lambda *x: subprocess.run([sys.executable, '-m', 'app.cli', *x], cwd=str(SUNUCU), env=ortam, capture_output=True, text=True, timeout=120)
    assert cli('veritabani-kur').returncode == 0
    r = cli('ayar', '--listele')
    assert r.returncode == 0 and 'BOT_RED_BILDIRIMI' in r.stdout, r.stdout + r.stderr


def test_e_bot_duzeltme_ve_son_listesi(web):
    c, a = web
    from tests.test_v240_bot import web_bot
    kid = tg_kayit(a, '1')
    login(c)
    reddet(c, kid)
    fake, bot = web_bot(a)
    con = bot._conn()  # botun kendi şeması (tg_giden) kurulur
    try:
        assert bot._duzeltilebilir(con, '1', kid) is None  # kişi reddedilmiş kaydı düzeltemez
        ok, metin = bot._duzelt_kaydet(con, '1', {'duzelt_kayit': kid, 'answers': {'personel': 'YENI'}, 'questions': []})
        assert ok is False and 'reddedilmiş' in metin
        with db.transaction(con):
            bot._outbox_context = {'conn': con, 'update_id': 990001, 'sequence': 0, 'prepared_final': None, 'prepared_final2': None}
            bot._duzelt_baslat(con, '1', '1', kid, None)
            bot._son_kayitlar(con, '1', '1')
        bot._outbox_context = None
        giden = [dict(r) for r in con.execute("SELECT metin,klavye FROM tg_giden WHERE source_update_id=990001 ORDER BY id")]
    finally:
        con.close()
    assert 'düzeltilemez: kayıt size ait değil, onaylanmış, reddedilmiş ya da silinmiş.' in giden[0]['metin']
    assert '⛔ reddedildi' in giden[1]['metin'] and 'duzelt:%d' % kid not in (giden[1]['klavye'] or '')
    # yarışta: oturum açıkken reddedilen kayıt UPDATE koşulunda da korunur
    assert 'AND COALESCE(red,0)=0' in (APP / 'bot.py').read_text(encoding='utf-8')
    assert satir(a, kid)['personel'] != 'YENI'


# =============================================================== (f) API
def test_f_api_alanlar_ve_durum(web):
    c, a = web
    login(c)
    k_bek, k_red, k_onay = ekle(a), ekle(a), ekle(a, kt=1, kt_kim='x', kt_zaman='2026-11-20 10:00:00')
    reddet(c, k_red, sebep='geçersiz')
    k = anahtar(a, yalniz_onayli=False)
    kayit = c.get('/api/v1/kayit/%d' % k_red, headers=B(k)).json['kayit']
    assert kayit['reddedildi'] is True and kayit['reddeden'] == 'testadmin' and kayit['red_nedeni'] == 'geçersiz' and kayit['red_zamani']
    assert kayit['onayli'] is False and 'red' not in kayit and 'red_kim' not in kayit

    def idler(durum):
        r = c.get('/api/v1/kayitlar', query_string={'durum': durum}, headers=B(k))
        assert r.status_code == 200, r.json
        return {x['id'] for x in r.json['kayitlar']}
    assert idler('reddedilen') == {k_red} and idler('bekleyen') == {k_bek} and idler('onayli') == {k_onay}
    assert idler('hepsi') == {k_bek, k_red, k_onay}
    r = c.get('/api/v1/kayitlar', query_string={'durum': 'yok'}, headers=B(k))
    assert r.status_code == 400 and 'reddedilen' in r.json['hata']
    # yalnız onaylı anahtar: davranış ve uyarı değişmez
    k2 = anahtar(a, ad='Onaylı', yalniz_onayli=True)
    r = c.get('/api/v1/kayitlar', query_string={'durum': 'reddedilen'}, headers=B(k2)).json
    assert {x['id'] for x in r['kayitlar']} == {k_onay} and r['uyari'].startswith('Bu anahtar yalnız onaylı kayıtları görür; durum süzgeci yok sayıldı.')
    # değişiklik akışı red alanlarını taşır (son 5 sn'de değişenler bir sonraki çekime kalır: guncelleme geri alınır)
    con = db.baglan(a['DB'])
    with db.transaction(con):
        con.execute("UPDATE kayitlar SET guncelleme='2026-01-01 00:00:00'")
    con.close()
    r = c.get('/api/v1/degisiklikler', headers=B(k)).json
    x = {e['id']: e for e in r['eklenen_guncellenen']}[k_red]
    assert x['reddedildi'] is True and x['red_nedeni'] == 'geçersiz' and x['reddeden'] == 'testadmin'
    # /ozet: hepsi reddedilenleri de sayar, bekleyen saymaz
    oz = c.get('/api/v1/ozet', headers=B(k)).json
    assert (oz['toplam'], oz['onayli'], oz['bekleyen'], oz['reddedilen']) == (3, 1, 1, 1)
    oz2 = c.get('/api/v1/ozet', headers=B(k2)).json
    assert oz2['toplam'] == 1 and oz2['reddedilen'] == 0  # yalnız onaylı anahtar reddedileni görmez


# =============================================================== (g) veri aktarımı
def test_g_veri_aktarimi_alanlar(web):
    c, a = web
    login(c)
    k_bek, k_red = ekle(a), ekle(a)
    reddet(c, k_red, sebep='nedeni burada')
    sonuc = va.aktar(a, va.suzgec_coz(dict(durum='hepsi')), cozucu=panel.COZUCU)
    with zipfile.ZipFile(sonuc['yol']) as z:
        d = {i.filename: z.read(i.filename) for i in z.infolist()}
    satirlar = {x['id']: x for x in (json.loads(s) for s in d['kayitlar.jsonl'].decode('utf-8').splitlines() if s.strip())}
    assert satirlar[k_red]['durum'] == 'reddedildi' and satirlar[k_red]['reddedildi'] == 1 and satirlar[k_red]['reddeden'] == 'testadmin'
    assert satirlar[k_red]['red_nedeni'] == 'nedeni burada' and satirlar[k_red]['red_zamani'] and satirlar[k_red]['onayli'] == 0
    assert satirlar[k_bek]['durum'] == 'bekliyor' and satirlar[k_bek]['reddedildi'] == 0 and satirlar[k_bek]['reddeden'] is None
    readme = d['README_VERI.md'].decode('utf-8')
    for alan in ('reddedildi', 'reddeden', 'red_zamani', 'red_nedeni'):
        assert '| ' + alan + ' |' in readme, alan
    assert "'reddedildi'" in readme
    # 'bekleyen' süzgeci reddedileni almaz
    sonuc = va.aktar(a, va.suzgec_coz(dict(durum='bekleyen')), cozucu=panel.COZUCU)
    with zipfile.ZipFile(sonuc['yol']) as z:
        ids = {json.loads(s)['id'] for s in z.read('kayitlar.jsonl').decode('utf-8').splitlines() if s.strip()}
    assert ids == {k_bek}


# =============================================================== (h) personel raporu
def test_h_personel_raporu_red_disarida_ve_reddedilen_durumu(web):
    c, a = web
    login(c)
    tarih = datetime.now().strftime('%Y-%m-%d 09:00:00')
    k1 = ekle(a, personel='AYSE', tarih=tarih); ekle(a, personel='AYSE', tarih=tarih, kt=1, kt_kim='x', kt_zaman=tarih)
    reddet(c, k1)
    con = db.baglan(a['DB'])
    try:
        f, hatalar, _ = po.filtre_coz({'donem': 'hepsi'}, ['OF'], bugun=datetime.now().date())
        oz = po.personel_ozeti(con, ['OF'], None, f)
        assert oz['toplam']['toplam'] == 1 and oz['toplam']['onayli'] == 1 and oz['toplam']['onay_orani'] == 100
        f, hatalar, _ = po.filtre_coz({'donem': 'hepsi', 'durum': 'reddedilen'}, ['OF'], bugun=datetime.now().date())
        assert not hatalar and f['durum'] == 'reddedilen'
        oz = po.personel_ozeti(con, ['OF'], None, f)
        assert oz['toplam']['toplam'] == 1 and oz['satirlar'][0]['personel'] == 'AYSE' and oz['toplam']['onayli'] == 0
    finally:
        con.close()
    assert ('reddedilen', 'Reddedilen') in po.DURUMLAR
    html = c.get('/rapor/personel?donem=hepsi&durum=reddedilen').get_data(as_text=True)
    assert 'Reddedilen' in html
    r = c.get('/rapor/personel.xlsx?donem=hepsi&durum=hepsi')
    assert r.status_code == 200
    k = anahtar(a, yalniz_onayli=False)
    j = c.get('/api/v1/personel-ozet', query_string={'donem': 'hepsi'}, headers=B(k)).json
    assert j['toplam']['toplam'] == 1
    j = c.get('/api/v1/personel-ozet', query_string={'donem': 'hepsi', 'durum': 'reddedilen'}, headers=B(k)).json
    assert j['toplam']['toplam'] == 1 and j['filtre']['durum'] == 'reddedilen'
    p = c.get('/api/v1/personeller', headers=B(k)).json
    assert sum(x['toplam'] for x in p['personeller']) == 1 and p['personeller'][0]['bekleyen'] == 0
    p = c.get('/api/v1/personeller', query_string={'durum': 'reddedilen'}, headers=B(k)).json
    assert sum(x['toplam'] for x in p['personeller']) == 1 and p['personeller'][0]['onayli'] == 0


# =============================================================== (i) kaynak tarama
# iki sıra ('kt=0 AND silindi=0' / 'silindi=0 AND kt=0') ve takma adlı biçim ('k.kt=0 AND k.silindi=0')
BEKLEYEN_RE = re.compile(r'\b(?:\w+\.)?kt=0 AND (?:\w+\.)?silindi=0|\b(?:\w+\.)?silindi=0 AND (?:\w+\.)?kt=0\b')


def test_i_bekleyen_tanimi_kaynak_taramasi():
    hatali = []
    for yol in sorted(APP.glob('*.py')):
        for no, s in enumerate(yol.read_text(encoding='utf-8').splitlines(), 1):
            if yol.name == 'panel.py' and 'onaysız = bekleyen + reddedilen' in s:
                continue  # izinli: 'uyar' modundaki onaysız sayımı (bekleyen anlamında değil; Sapmalar)
            if BEKLEYEN_RE.search(s) and 'red=0' not in s and 'BEKLEYEN_SQL' not in s:
                hatali.append('%s:%d' % (yol.name, no))
    assert not hatali, hatali
    # bekleyen anlamındaki tekil kt=0 kullanımları da red'i dışlar
    api_kod = (APP / 'api.py').read_text(encoding='utf-8')
    assert "COALESCE(SUM(kt=0),0)" not in api_kod and "kosul.append('kt=0 AND red=0')" in api_kod
    assert "kosul.append('red=1' if f.get('durum') == 'reddedilen' else 'red=0')" in (APP / 'personel_ozeti.py').read_text(encoding='utf-8')
    assert '"silindi=0", "red=0"' in (APP / 'excel_check.py').read_text(encoding='utf-8')  # Kanıt Kontrolü: hiçbir modda aday değil


# =============================================================== (j) tarayıcı
def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _bos_port():
    import socket
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_j_tarayici_reddet(web):
    from waitress.server import create_server
    c, a = web
    hesap(a, 'onayci', 'OF:oku,kt')
    for i in range(6):
        ekle(a, gun=6 - i, personel='TR%02d' % i, uye_id='U%03d' % i)
    port = _bos_port()
    sunucu = create_server(panel.app, host='127.0.0.1', port=port, threads=4)
    th = threading.Thread(target=sunucu.run, daemon=True); th.start()
    try:
        ekran = os.environ.get('KANIT_EKRAN', '/tmp/kanit-ekran/p263')
        Path(ekran).mkdir(parents=True, exist_ok=True)
        env = dict(os.environ, PANEL_URL='http://127.0.0.1:%d' % port, EKRAN_KLASOR=ekran)
        r = subprocess.run(['node', str(Path(__file__).with_name('v263_reddet_tarayici.js'))], env=env, capture_output=True, text=True, timeout=300)
        assert r.returncode == 0, r.stdout[-4000:] + r.stderr[-4000:]
        assert 'TAMAM' in r.stdout
    finally:
        sunucu.close()
    # tarayıcıdan yapılan işlemler sunucuda: denetimde reddet + red_kaldir
    islemler = [x['islem'] for x in sorgu(a, "SELECT islem FROM denetim WHERE islem IN ('reddet','red_kaldir') ORDER BY id")]
    assert islemler.count('reddet') >= 3 and islemler.count('red_kaldir') >= 2


# =============================================================== (k) inceleme sonrası gerilemeler
def test_k_excel_proje_ozeti_kt_bekleyen_reddedileni_saymaz(web):
    """Proje özeti 'KT bekleyen' sütunu panelle aynı ölçüyle reddedileni saymaz (bekleyen tanımı tek)."""
    c, a = web
    login(c)
    ekle(a); k_red = ekle(a); ekle(a, kt=1, kt_kim='x', kt_zaman='2026-11-20 10:00:00')
    reddet(c, k_red)
    for durum, beklenen in (('hepsi', ('OF', 3, 1, 1)), ('reddedilen', ('OF', 1, 0, 0))):
        r = c.get('/disa-aktar.xlsx', query_string=dict(durum=durum, donem='hepsi'))
        ozet = list(openpyxl.load_workbook(io.BytesIO(r.data))['Proje özeti'].iter_rows(values_only=True))
        assert ozet[0] == ('Proje', 'Kayıt', 'KT onaylı', 'KT bekleyen')
        assert ozet[1] == beklenen, (durum, ozet)


def test_k_kanit_kontrolu_reddedilen_aday_olmaz(web):
    """Kanıt Kontrolü: reddedilen kayıt (silinen gibi) hiçbir modda aday olmaz."""
    from app import excel_check
    c, a = web
    login(c)
    k_red = ekle(a, personel='RED1'); k_bek = ekle(a, personel='BEK1')
    reddet(c, k_red)
    con = db.baglan(a['DB'])
    try:
        for mod in ('hepsi', 'bekleyen', 'onayli'):
            assert excel_check._candidate_rows(con, ['OF'], None, mod, {'personel': 'RED1'}, ['personel'], {}) == [], mod
        assert [r['id'] for r in excel_check._candidate_rows(con, ['OF'], None, 'hepsi', {'personel': 'BEK1'}, ['personel'], {})] == [k_bek]
    finally:
        con.close()


def test_k_red_kaldir_aciklama_bos_ve_gecmis_etiketi(web):
    """'Reddi geri aldı' satırı eski red nedenini 'Neden:' diye göstermez (eski bilgi 'eski' JSON'unda)."""
    c, a = web
    login(c)
    kid = ekle(a)
    reddet(c, kid, sebep='neden A'); reddet(c, kid, '0')
    den = sorgu(a, "SELECT islem,aciklama,eski FROM denetim WHERE islem IN ('reddet','red_kaldir') ORDER BY id")
    assert [(x['islem'], x['aciklama']) for x in den] == [('reddet', 'neden A'), ('red_kaldir', None)]
    assert json.loads(den[1]['eski'])['red_neden'] == 'neden A'
    assert panel._denetim_ayrinti(dict(islem='red_kaldir', eski=den[1]['eski'], yeni=0, aciklama=None))[0] == ['Red geri alındı · Kaldırılan red nedeni: neden A']
    js = (APP / 'static' / 'panel.js').read_text(encoding='utf-8')
    assert "(h.islem==='reddet'||h.islem==='red_kaldir')?'Neden: '" not in js


def test_k_kt_ayni_degerde_islem_yok(web):
    """Tek kayıt /kt: durum zaten istenen gibiyse (ör. reddedilmişte deger=0) hiçbir alan yazılmaz, denetim satırı çıkmaz."""
    c, a = web
    login(c)
    kid = ekle(a)
    reddet(c, kid)
    s0 = satir(a, kid)
    r = c.post('/kayit/%d/kt' % kid, data={'csrf': csrf(c), 'deger': '0'})
    assert r.status_code == 200 and r.json['ok'] and r.json['degisiklik'] is False
    s = satir(a, kid)
    assert (s['red'], s['kt'], s['kt_kim'], s['kt_zaman'], s['surum']) == (1, 0, None, None, s0['surum'])
    assert not sorgu(a, "SELECT 1 FROM denetim WHERE islem='onay_kaldir'")
    k2 = ekle(a, kt=1, kt_kim='x', kt_zaman='2026-11-20 10:00:00')
    assert c.post('/kayit/%d/kt' % k2, data={'csrf': csrf(c), 'deger': '1'}).json['degisiklik'] is False
    assert c.post('/kayit/%d/kt' % k2, data={'csrf': csrf(c), 'deger': '0'}).json['degisiklik'] is True


def test_k_silinmiste_reddi_geri_alma_400(web):
    c, a = web
    login(c)
    kid = ekle(a)
    reddet(c, kid)
    c.post('/kayit/%d/sil' % kid, data={'csrf': csrf(c)})
    r = reddet(c, kid, '0')
    assert r.status_code == 400 and r.json['hata'] == 'Silinen kaydın reddi geri alınamaz; önce geri alın.'
    s = satir(a, kid)
    assert (s['red'], s['silindi']) == (1, 1)


def test_k_kategori_temizligi_reddedileni_ayri_sayar(web):
    from app import kategori_temizlik as kt_
    c, a = web
    login(c)
    ekle(a, kategori='Zz Red'); k_red = ekle(a, kategori='Zz Red')
    reddet(c, k_red)
    con = db.baglan(a['DB'])
    try:
        grp = [g for g in kt_.gruplar(con) if g['anahtar'] == kt_.anahtar('Zz Red')][0]
        assert (grp['toplam'], grp['onayli'], grp['bekleyen'], grp['reddedilen']) == (2, 0, 1, 1)
        k = kt_.plan(con, {kt_.anahtar('Zz Red'): 'hgst'})['kalemler'][0]
        assert (k['degisecek_bekleyen'], k['degisecek_reddedilen']) == (1, 1)
    finally:
        con.close()


def test_k_bekleyen_tanimi_tek_yerde_kullanilir():
    """Bekleyen koşulu yalnız db.py'de metin olarak yazılır; öteki modüller db.BEKLEYEN_SQL / db.bekleyen_sql('k') kullanır."""
    elle = []
    for yol in sorted(APP.glob('*.py')):
        if yol.name == 'db.py':
            continue
        for no, s in enumerate(yol.read_text(encoding='utf-8').splitlines(), 1):
            if re.search(r'\b(\w+\.)?kt=0 AND (\w+\.)?silindi=0 AND (\w+\.)?red=0', s):
                elle.append('%s:%d' % (yol.name, no))
    assert not elle, elle
    assert "bekleyen_sql('k')" in (APP / 'hatirlatma.py').read_text(encoding='utf-8')


def test_k_bekleyen_sayfasi_red_cubugu_ve_giris_metni():
    css = (APP / 'static' / 'bekleyen.css').read_text(encoding='utf-8')
    assert '.bo-onay-cubugu.red' in css
    bjs = (APP / 'static' / 'bekleyen.js').read_text(encoding='utf-8')
    assert "cubuk.classList.toggle('red', !!red)" in bjs
    bh = (APP / 'templates' / 'bekleyen.html').read_text(encoding='utf-8')
    assert 'geçersizse <b>Reddet</b>' in bh
