# -*- coding: utf-8 -*-
"""2.5.0 (Takım C) — Telegram kişi kısıtları ve Kişiler sayfası.

Bot: izinsiz proje düğmesi reddi, tek izinli projede otomatik seçim (geri/iptal → proje gizli), günlük sınır akış başında
ve kayıt anında, albümün 2. görseli sayılmaz, İstanbul gece yarısı sıfırlama, askı sebebi ve parolasız yeniden açma, /kimim,
⚡ Son kullanılan kısayolunun kısıtı aşamaması. Panel: /kisiler yetkileri (proje admini başka projeyi göremez/değiştiremez,
günlük sınırı değiştiremez), İşlem Geçmişi satırları, iyimser kilit (409), bot işlemleri. Telegram sahte istemcidir; dış ağ yok."""
from __future__ import annotations

import os
import time
from datetime import datetime
from pathlib import Path

import pytest

from app import db, kisi_kisit, kullanicilar
from tests.test_bot import callback, feed, message, session
from tests.test_v240_bot import env, setup, foto, giris, kanit, q  # noqa: F401
from tests.test_web import web, login, csrf  # noqa: F401

SIFRE = 'Test-Password-123!'


def kural(ayar, uid='1', **kw):
    """Doğrudan kısıt yazar: izinli=[..], yasak=[..], sinir=int, askida='sebep'."""
    conn = db.baglan(ayar['DB'])
    try:
        with db.transaction(conn):
            for p in kw.get('izinli', []):
                kisi_kisit.kural_yaz(conn, uid, p, 'izinli', 'test')
            for p in kw.get('yasak', []):
                kisi_kisit.kural_yaz(conn, uid, p, 'yasak', 'test')
            alanlar = {'proje_secili': 1} if kw.get('izinli') else {}
            if 'sinir' in kw:
                alanlar['gunluk_sinir'] = kw['sinir']
            if 'askida' in kw:
                alanlar.update(askida=1 if kw['askida'] else 0, askiya_sebep=kw['askida'] or None)
            kisi_kisit.ayar_yaz(conn, uid, 'test', **alanlar)
    finally:
        conn.close()


def son_klavye(fake):
    payload = [p for m, p in fake.calls if m == 'sendMessage'][-1]
    return [b['callback_data'] for row in (payload.get('reply_markup') or {}).get('inline_keyboard', []) for b in row]


def kayit_ekle(ayar, uid='1', proje='OF', tarih=None, n=1, anahtar=None):
    conn = db.baglan(ayar['DB'])
    try:
        with db.transaction(conn):
            for i in range(n):
                conn.execute("INSERT INTO kayitlar(anahtar,proje,kategori,ekleyen_id,ekleyen_ad,ekleyen_guven,tarih,kaynak) VALUES(?,?,?,?,?,?,?,?)",
                             (anahtar or f'tg:999:{uid}:{proje}:{time.time_ns()}:{i}', proje, 'HGST', str(uid), 'u' + str(uid), 'telegram',
                              tarih or db.simdi(), 'telegram'))
    finally:
        conn.close()


# ------------------------------------------------------------------ bot
def test_satir_yoksa_eski_davranis_tum_projeler_ve_kimim_ek_satirsiz(setup):
    ayar, fake, bot = setup
    giris(bot)
    feed(bot, foto(10, 10))
    datas = son_klavye(fake)
    assert {d for d in datas if d.startswith('p:')} == {'p:PP', 'p:PA', 'p:OF', 'p:HI', 'p:VI', 'p:GA', 'p:BETA'}
    feed(bot, message(11, 11, '/kimim'))
    assert 'İzinli projeler' not in fake.texts()[-1]
    conn = db.baglan(ayar['DB'])
    try:
        assert not kisi_kisit.durum(conn, '1').var
        assert db.ayar_al(conn, 'core_schema_250_kisi') == '1'
    finally:
        conn.close()


def test_yasak_proje_klavyede_yok_ve_elle_gonderilen_p_callback_reddedilir(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, yasak=['PP'])
    feed(bot, foto(10, 10))
    datas = son_klavye(fake)
    assert 'p:PP' not in datas and 'p:GA' in datas
    s = session(ayar, bot)
    feed(bot, callback(11, s['ui_message_id'], 'p:PP'))  # eski / elle üretilmiş düğme
    s = session(ayar, bot)
    assert s['step'] == 'project' and not s.get('project')
    assert 'Bu projeye kanıt gönderme izniniz yok. İzinli projeleriniz: PA, OF, HI, VI, GA, BETA.' in fake.texts()[-1]
    red = q(ayar, "SELECT * FROM denetim WHERE islem='telegram_proje_red'")
    assert red and red[0]['hedef_turu'] == 'tg_kisi' and red[0]['hedef_id'] == '1' and red[0]['proje'] == 'PP'


def test_tek_izinli_proje_otomatik_secilir_geri_ve_iptal_projeye_gizli(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, izinli=['GA'])
    feed(bot, foto(10, 10))
    s = session(ayar, bot)
    assert (s['step'], s['project'], s.get('proje_otomatik')) == ('category', 'GA', 1)
    assert 'size tanımlı tek proje, otomatik seçildi' in fake.texts()[-1]
    datas = son_klavye(fake)
    assert 'back:project' not in datas and not any(d.startswith('p:') for d in datas) and 'k:lpst' in datas
    # Yeniden oynatılan back:project yine otomatik seçimle kategoriye döner.
    feed(bot, callback(11, s['ui_message_id'], 'back:project'))
    s = session(ayar, bot)
    assert (s['step'], s['project']) == ('category', 'GA')
    feed(bot, callback(12, s['ui_message_id'], 'k:lpst'))
    feed(bot, message(13, 13, 'P-1')); feed(bot, message(14, 14, 'ANA-1'))
    s = session(ayar, bot)
    assert s['step'] == 'summary'
    feed(bot, callback(15, s['ui_message_id'], 'cancel'))
    datas = son_klavye(fake)
    assert 'cancel:project' not in datas and 'cancel:category' in datas
    s = session(ayar, bot)
    feed(bot, callback(16, s['ui_message_id'], 'cancel:category'))
    s = session(ayar, bot); feed(bot, callback(17, s['ui_message_id'], 'k:lpst'))
    feed(bot, message(18, 18, 'P-1')); feed(bot, message(19, 19, 'ANA-1'))
    s = session(ayar, bot); feed(bot, callback(20, s['ui_message_id'], 'confirm'))
    rows = q(ayar, 'SELECT proje FROM kayitlar')
    assert rows == [{'proje': 'GA'}]
    # Lead akışı da aynı yardımcıdan geçer.
    feed(bot, message(30, 30, 'LEAD-9'))
    s = session(ayar, bot); feed(bot, callback(31, s['ui_message_id'], 'lead:ok'))
    s = session(ayar, bot)
    assert (s['step'], s['project']) == ('category', 'GA')


def test_hic_izinli_proje_kalmazsa_akis_kapanir(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, izinli=['GA'], yasak=['PP'])
    conn = db.baglan(ayar['DB'])
    try:
        with db.transaction(conn):
            kisi_kisit.kural_yaz(conn, '1', 'GA', 'yasak', 'test')
    finally:
        conn.close()
    feed(bot, foto(10, 10))
    assert session(ayar, bot) is None
    assert 'Size tanımlı etkin bir proje yok' in fake.texts()[-1]
    assert not any((Path(ayar['GORSEL_KLASOR']) / 'pending').glob('*'))


def test_gunluk_sinir_akis_basinda_durdurur_ve_gorsel_silinir(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, sinir=1)
    kanit(ayar, bot, 10)
    assert len(q(ayar, 'SELECT id FROM kayitlar')) == 1
    feed(bot, foto(20, 20, 'f2', 'u2'))
    assert session(ayar, bot) is None
    assert fake.texts()[-1] == 'Bugünkü gönderim sınırınız doldu (1). Yarın devam edebilirsiniz.'
    assert not any((Path(ayar['GORSEL_KLASOR']) / 'pending').glob('*'))
    # Lead ile de başlatılamaz.
    feed(bot, message(21, 21, 'LEAD-1'))
    assert session(ayar, bot) is None and 'sınırınız doldu' in fake.texts()[-1]


def test_gunluk_sinir_kayit_aninda_yeniden_denetlenir(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, sinir=1)
    feed(bot, foto(10, 10))
    s = session(ayar, bot); feed(bot, callback(11, s['ui_message_id'], 'p:PP'))
    s = session(ayar, bot); feed(bot, callback(12, s['ui_message_id'], 'k:hgst'))
    feed(bot, message(13, 13, 'P-1')); feed(bot, message(14, 14, 'ÜYE-1'))
    s = session(ayar, bot)
    assert s['step'] == 'summary'
    kayit_ekle(ayar, proje='OF')  # açık oturum sürerken başka yoldan gelen kayıt sınırı doldurdu
    feed(bot, callback(15, s['ui_message_id'], 'confirm'))
    assert len(q(ayar, 'SELECT id FROM kayitlar')) == 1
    assert session(ayar, bot) is None
    assert 'Bugünkü gönderim sınırınız doldu (1)' in fake.texts()[-1]
    medya = Path(ayar['GORSEL_KLASOR'])
    assert not [p for p in medya.rglob('*') if p.is_file()]  # ne kalıcı kopya ne geçici görsel kaldı
    assert q(ayar, "SELECT durum FROM tg_gelen WHERE update_id=15")[0]['durum'] == 'tamam'  # yeniden denenmez
    assert q(ayar, "SELECT hedef_turu FROM denetim WHERE islem='telegram_kisi_red'")[0]['hedef_turu'] == 'tg_kisi'


def test_kayit_aninda_yasaklanan_proje_proje_adimina_doner(setup):
    ayar, fake, bot = setup
    giris(bot)
    feed(bot, foto(10, 10))
    s = session(ayar, bot); feed(bot, callback(11, s['ui_message_id'], 'p:PP'))
    s = session(ayar, bot); feed(bot, callback(12, s['ui_message_id'], 'k:hgst'))
    feed(bot, message(13, 13, 'P-1')); feed(bot, message(14, 14, 'ÜYE-1'))
    s = session(ayar, bot)
    kural(ayar, yasak=['PP'])
    feed(bot, callback(15, s['ui_message_id'], 'confirm'))
    assert q(ayar, 'SELECT id FROM kayitlar') == []
    s = session(ayar, bot)
    assert s['step'] == 'project' and not s.get('project') and s['pending_path']
    assert 'Bu projeye kanıt gönderme izniniz yok' in fake.texts()[-1]
    assert 'p:PP' not in son_klavye(fake)


def test_album_ikinci_gorseli_sayilmaz(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, sinir=1)
    feed(bot, foto(10, 10, 'f1', 'u1', group='alb'))
    feed(bot, foto(11, 11, 'f2', 'u2', group='alb'))
    s = session(ayar, bot)
    assert s['pending2_path'] and 'sınırınız' not in ' '.join(fake.texts())
    feed(bot, callback(12, s['ui_message_id'], 'p:PP'))
    s = session(ayar, bot); feed(bot, callback(13, s['ui_message_id'], 'k:hgst'))
    feed(bot, message(14, 14, 'P')); feed(bot, message(15, 15, 'U'))
    s = session(ayar, bot); feed(bot, callback(16, s['ui_message_id'], 'confirm'))
    rows = q(ayar, 'SELECT gorsel_dosya,gorsel2_dosya FROM kayitlar')
    assert len(rows) == 1 and rows[0]['gorsel2_dosya']
    conn = db.baglan(ayar['DB'])
    try:
        d = kisi_kisit.durum(conn, '1')
        assert (d.bugun, d.sinir_doldu) == (1, True)
    finally:
        conn.close()


def test_istanbul_gece_yarisi_sifirlanir(tmp_path, monkeypatch):
    monkeypatch.setenv('TZ', 'UTC'); time.tzset()
    try:
        from zoneinfo import ZoneInfo
        ist = ZoneInfo('Europe/Istanbul')
    except Exception:
        pytest.skip('tzdata yok')
    try:
        ayar = {'DB': str(tmp_path / 'p.db')}
        kural(ayar, sinir=2)
        kayit_ekle(ayar, tarih='2026-11-27 20:59:59', anahtar='tg:1:1:a')  # İstanbul 23:59:59 (dün)
        kayit_ekle(ayar, tarih='2026-11-27 21:00:00', anahtar='tg:1:1:b')  # İstanbul 00:00:00 (bugün)
        kayit_ekle(ayar, tarih='2026-11-27 22:00:00', anahtar='panel:x')  # panel kaydı sayılmaz
        conn = db.baglan(ayar['DB'])
        try:
            gece = datetime(2026, 11, 28, 0, 30, tzinfo=ist)
            assert kisi_kisit.gun_baslangici(gece) == '2026-11-27 21:00:00'
            assert kisi_kisit.durum(conn, '1', an=gece).bugun == 1
            aksam = datetime(2026, 11, 27, 23, 59, tzinfo=ist)
            d = kisi_kisit.durum(conn, '1', an=aksam)
            assert d.bugun == 2 and d.sinir_doldu
            assert kisi_kisit.gun_baslangici(gece, ay_basi=True) == '2026-10-31 21:00:00'
        finally:
            conn.close()
    finally:
        monkeypatch.delenv('TZ'); time.tzset()


def test_aski_sebebi_gosterilir_ve_kaldirilinca_parolasiz_devam(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, askida='Eğitim <tamamlanana> kadar')
    feed(bot, foto(10, 10))
    assert session(ayar, bot) is None
    metin = fake.texts()[-1]
    assert 'Kanıt gönderiminiz yöneticiniz tarafından durduruldu' in metin and 'Sebep: Eğitim &lt;tamamlanana&gt; kadar' in metin
    # Askı onayı / bot girişini silmez; /son çalışır.
    assert q(ayar, "SELECT onayli,engelli FROM tg_kullanicilar WHERE id='1'") == [{'onayli': 1, 'engelli': 0}]
    feed(bot, message(11, 11, '/kimim'))
    assert 'durduruldu' in fake.texts()[-1]
    kural(ayar, askida='')
    feed(bot, foto(12, 12, 'f2', 'u2'))
    s = session(ayar, bot)
    assert s and s['step'] == 'project'
    assert not any('parola' in t.lower() for t in fake.texts()[-2:])


def test_kimim_kisitlari_gosterir(setup):
    ayar, fake, bot = setup
    giris(bot)
    kural(ayar, izinli=['GA', 'PP'], yasak=['OF'], sinir=5)
    feed(bot, message(10, 10, '/kimim'))
    metin = fake.texts()[-1]
    assert '<b>Telegram ID:</b> <code>1</code>' in metin
    assert '<b>İzinli projeler:</b> PP, GA' in metin and '<b>Günlük sınır:</b> bugün 0/5' in metin


def test_son_kullanilan_kisayolu_kisiti_asamaz(setup):
    ayar, fake, bot = setup
    giris(bot)
    kanit(ayar, bot, 10)  # PP / HGST
    kural(ayar, yasak=['PP'])
    feed(bot, foto(20, 20, 'f2', 'u2'))
    assert 'son:kullan' not in son_klavye(fake)
    s = session(ayar, bot)
    feed(bot, callback(21, s['ui_message_id'], 'son:kullan'))
    s = session(ayar, bot)
    assert s['step'] == 'project' and not s.get('project')


# ------------------------------------------------------------------ panel
def kisi(a, uid, proje, n=1, ad=None):
    conn = db.baglan(a['DB'])
    try:
        with db.transaction(conn):
            conn.execute("INSERT OR IGNORE INTO tg_kullanicilar(id,username,first_name,onayli) VALUES(?,?,?,1)", (uid, ad or 'k' + uid, 'Ad' + uid))
    finally:
        conn.close()
    if proje:
        kayit_ekle(a, uid=uid, proje=proje, n=n)


def proje_admini(a, ad='lider', yetki='OF:oku,kt;PP:oku'):
    kullanicilar.ekle(a, ad, yetki, SIFRE, iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, ad, sifre_degistir=0)


def sayfa_surumu(c, tg_id):
    import re
    html = c.get('/kisiler/' + tg_id).get_data(as_text=True)
    return re.search(r'name="surum" value="(\d+)"', html).group(1)


def test_yonetici_dizin_duzenle_proje_sinir_aski_ve_denetim(web):
    c, a = web
    kisi(a, '1001', 'OF', n=3, ad='ayse')
    kisi(a, '1002', 'GA')
    login(c)
    html = c.get('/kisiler').get_data(as_text=True)
    assert '@ayse' in html and '1002' in html and 'Tüm projeler' in html and '>3<' in html
    assert 'href="/kisiler"' in c.get('/').get_data(as_text=True)  # Yönetim menüsünde
    r = c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001'),
                                      'izinli': ['OF'], 'yasak': ['GA'], 'bildir': '1'})
    assert r.status_code == 302
    rows = {r['proje']: r['kural'] for r in q(a, "SELECT proje,kural FROM tg_kisi_proje WHERE tg_id='1001'")}
    assert rows == {'OF': 'izinli', 'GA': 'yasak'}
    den = q(a, "SELECT * FROM denetim WHERE islem='tg_kisi_proje' ORDER BY id")
    assert {(d['proje'], d['hedef_turu'], d['hedef_id']) for d in den} == {('OF', 'tg_kisi', '1001'), ('GA', 'tg_kisi', '1001')}
    giden = q(a, "SELECT chat_id,metin,tur FROM bot_giden")
    assert giden and giden[0]['chat_id'] == '1001' and 'İzinli projeler:</b> OF' in giden[0]['metin']
    r = c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'sinir', 'surum': sayfa_surumu(c, '1001'), 'gunluk_sinir': '5'})
    assert r.status_code == 302
    assert q(a, "SELECT gunluk_sinir FROM tg_kisi_ayar WHERE tg_id='1001'")[0]['gunluk_sinir'] == 5
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'askiya_al', 'surum': sayfa_surumu(c, '1001'), 'sebep': ''}).status_code == 400
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'askiya_al', 'surum': sayfa_surumu(c, '1001'), 'sebep': 'İnceleme'}).status_code == 302
    html = c.get('/kisiler').get_data(as_text=True)
    assert 'Askıda' in html and '>3/5<' in html
    html = c.get('/kisiler/1001').get_data(as_text=True)
    assert 'Değişiklik geçmişi' in html and 'gönderimini durdurdu' not in html  # DENETIM_ADLARI kısa ad
    assert 'Kişi: gönderim durduruldu' in html and 'Kişi: günlük sınır' in html
    assert c.get('/kisiler?durum=askida').get_data(as_text=True).count('data-kisi=') == 1
    assert c.get('/kisiler?q=ayse').get_data(as_text=True).count('data-kisi=') == 1
    # İşlem Geçmişi'nde de görünür.
    assert 'Telegram kişisi' in c.get('/denetim?islem=tg_kisi').get_data(as_text=True)


def test_iyimser_kilit_409(web):
    c, a = web
    kisi(a, '1001', 'OF')
    login(c)
    eski = sayfa_surumu(c, '1001')
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'sinir', 'surum': eski, 'gunluk_sinir': '3'}).status_code == 302
    r = c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'sinir', 'surum': eski, 'gunluk_sinir': '9'})
    assert r.status_code == 409 and 'başka biri tarafından değiştirildi' in r.get_data(as_text=True)
    assert q(a, "SELECT gunluk_sinir FROM tg_kisi_ayar WHERE tg_id='1001'")[0]['gunluk_sinir'] == 3


def test_proje_admini_yalniz_kendi_projesi(web):
    c, a = web
    kisi(a, '1001', 'OF')   # lider'in projesinde kanıtı var
    kisi(a, '1002', 'GA')   # yalnız başka projede
    kisi(a, '1003', 'PP')   # lider PP'yi yalnız okur (kt yok)
    proje_admini(a)
    login(c)  # yönetici GA için izinli kuralı koyar
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001'),
                                         'izinli': ['GA', 'OF']}).status_code == 302
    c.post('/cikis', data={'csrf': csrf(c)})
    login(c, 'lider')
    html = c.get('/kisiler').get_data(as_text=True)
    assert 'data-kisi="1001"' in html and 'data-kisi="1002"' not in html and 'data-kisi="1003"' not in html
    assert 'href="/kisiler"' in c.get('/').get_data(as_text=True)  # proje admini menüsü
    assert c.get('/kisiler/1002').status_code == 403
    assert c.get('/kisiler/1003').status_code == 403
    html = c.get('/kisiler/1001').get_data(as_text=True)
    assert 'data-proje="OF"' in html and 'data-proje="GA"' not in html and 'name="gunluk_sinir"' not in html
    assert 'name="izinli"' not in html and 'Bot erişimi' not in html
    assert 'bugün (projelerinizde)' in html  # sayı yalnız kendi projeleri; genel sınırla karıştırılmasın
    surum = sayfa_surumu(c, '1001')
    for veri in ({'islem': 'projeler', 'yasak': ['GA']}, {'islem': 'sinir', 'gunluk_sinir': '1'},
                 {'islem': 'askiya_al', 'sebep': 'x'}, {'islem': 'engelle'}, {'islem': 'projeler', 'izinli': ['OF']}):
        assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'surum': surum, **veri}).status_code == 403, veri
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': surum, 'yasak': ['OF']}).status_code == 302
    rows = {r['proje']: r['kural'] for r in q(a, "SELECT proje,kural FROM tg_kisi_proje WHERE tg_id='1001'")}
    assert rows == {'GA': 'izinli', 'OF': 'yasak'}  # yöneticinin GA kuralı korundu
    assert q(a, "SELECT gunluk_sinir,askida FROM tg_kisi_ayar WHERE tg_id='1001'")[0] == {'gunluk_sinir': None, 'askida': 0}
    # 2.6.0 (R): İşlem Geçmişi proje adminine kapalı (403); kişi bazlı geçmiş kişi sayfasında kalır.
    assert c.get('/denetim').status_code == 403
    html = c.get('/kisiler/1001').get_data(as_text=True)
    assert html.count('Kişi: proje kuralı') == 2 and '>GA<' not in html
    # İşlem Geçmişi'nde kişi kuralı satırları ve okunur etiketleri süperadmin oturumunda görünür (liderin OF yasağı dahil).
    yon = c.application.test_client(); login(yon)
    den = yon.get('/denetim').get_data(as_text=True)
    assert den.count('Kişi: proje kuralı') >= 2 and 'kural yok → izinli' in den and 'izinli → gönderemez' in den
    conn = db.baglan(a['DB'])
    try:  # yönetici modu korunur: yasak, kişiyi tüm projelere açmaz (yalnız GA kalır)
        assert kisi_kisit.durum(conn, '1001').izinli_projeler(['PP', 'OF', 'GA']) == ['GA']
    finally:
        conn.close()
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001')}).status_code == 302
    rows = {r['proje']: r['kural'] for r in q(a, "SELECT proje,kural FROM tg_kisi_proje WHERE tg_id='1001'")}
    assert rows == {'GA': 'izinli', 'OF': 'izinli'}  # yasak kaldırılınca önceki izinli kural geri geldi
    # Yalnız okuma yetkisi olan kullanıcı sayfayı açamaz.
    c.post('/cikis', data={'csrf': csrf(c)})
    kullanicilar.ekle(a, 'okur', 'OF:oku', SIFRE, iki_adim_zorunlu=0); kullanicilar.guncelle(a, 'okur', sifre_degistir=0)
    login(c, 'okur')
    assert c.get('/kisiler').status_code == 403 and c.get('/kisiler/1001').status_code == 403
    assert 'href="/kisiler"' not in c.get('/').get_data(as_text=True)


def test_yonetici_tum_projelere_acinca_eski_izinli_geri_gelmez(web):
    """Proje admininin saklı 'izinli'si, yönetici kişiyi tüm projelere açtıktan sonra geri gelip kişiyi kilitlememeli."""
    c, a = web
    kisi(a, '1001', 'OF')
    proje_admini(a)
    tum = ['PP', 'OF', 'GA', 'PA']
    login(c)
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001'),
                                         'izinli': ['GA', 'OF']}).status_code == 302
    c.post('/cikis', data={'csrf': csrf(c)})
    login(c, 'lider')
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001'),
                                         'yasak': ['OF']}).status_code == 302
    c.post('/cikis', data={'csrf': csrf(c)})
    login(c)  # yönetici: tüm projeler, yalnız OF gönderemez
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001'),
                                         'yasak': ['OF']}).status_code == 302
    conn = db.baglan(a['DB'])
    try:
        assert kisi_kisit.durum(conn, '1001').izinli_projeler(tum) == ['PP', 'GA', 'PA']
    finally:
        conn.close()
    c.post('/cikis', data={'csrf': csrf(c)})
    login(c, 'lider')  # proje admini yasağını kaldırır: kişi tüm projelere açık kalmalı
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'projeler', 'surum': sayfa_surumu(c, '1001')}).status_code == 302
    assert q(a, "SELECT proje,kural FROM tg_kisi_proje WHERE tg_id='1001'") == []
    conn = db.baglan(a['DB'])
    try:
        assert kisi_kisit.durum(conn, '1001').izinli_projeler(tum) == tum
    finally:
        conn.close()


def test_surum_alani_eksikse_409(web):
    c, a = web
    kisi(a, '1001', 'OF')
    login(c)
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'sinir', 'surum': sayfa_surumu(c, '1001'), 'gunluk_sinir': '3'}).status_code == 302
    r = c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'sinir', 'gunluk_sinir': '5'})
    assert r.status_code == 409
    assert q(a, "SELECT gunluk_sinir FROM tg_kisi_ayar WHERE tg_id='1001'")[0]['gunluk_sinir'] == 3


def test_yalniz_beklenen_projeye_sinirla_ve_bot_islemleri(web):
    c, a = web
    kisi(a, '1001', 'OF')
    conn = db.baglan(a['DB'])
    try:
        conn.execute("UPDATE tg_kullanicilar SET ana_proje='OF' WHERE id='1001'")
    finally:
        conn.close()
    login(c)
    html = c.get('/kisiler/1001').get_data(as_text=True)
    assert 'Yalnız beklenen projeye sınırla' in html
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'yalniz_beklenen', 'proje': 'OF',
                                         'surum': sayfa_surumu(c, '1001')}).status_code == 302
    assert q(a, "SELECT proje,kural FROM tg_kisi_proje WHERE tg_id='1001'") == [{'proje': 'OF', 'kural': 'izinli'}]
    assert q(a, "SELECT ana_proje FROM tg_kullanicilar WHERE id='1001'")[0]['ana_proje'] == 'OF'  # göç yok, gösterge kalır
    assert 'Yalnız beklenen projeye sınırla' not in c.get('/kisiler/1001').get_data(as_text=True)
    s = sayfa_surumu(c, '1001')
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'engelle', 'surum': s, 'sebep': 'yanlış kişi'}).status_code == 302
    assert q(a, "SELECT engelli,engel_sebep FROM tg_kullanicilar WHERE id='1001'")[0] == {'engelli': 1, 'engel_sebep': 'yanlış kişi'}
    den = q(a, "SELECT hedef_turu,hedef_id FROM denetim WHERE islem='bot_engelle'")
    assert den == [{'hedef_turu': 'tg_kisi', 'hedef_id': '1001'}]
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'engel_kaldir', 'surum': s}).status_code == 302
    assert c.post('/kisiler/1001', data={'csrf': csrf(c), 'islem': 'tam_sifirla', 'surum': s}).status_code == 302
    assert q(a, "SELECT onayli,engelli FROM tg_kullanicilar WHERE id='1001'")[0] == {'onayli': 0, 'engelli': 0}
    html = c.get('/kisiler/1001').get_data(as_text=True)
    assert 'Bot: engelleme' in html and 'Bot: tam sıfırlama' in html
    # Teknik veri yok: oturum, günlük, IP.
    assert 'Açık oturumlar' not in html and '127.0.0.1' not in html
    assert c.get('/kisiler/abc').status_code == 404 and c.get('/kisiler/999999').status_code == 404


# ------------------------------------------------------------------ tarayıcı (Node + Playwright yoksa atlanır)
TARAYICI_BETIK = Path(__file__).with_name('kisiler_tarayici.js')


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
def test_tarayicida_kisiler_1366_ve_390(web, tmp_path):
    import subprocess
    import threading
    from waitress.server import create_server
    from app import panel
    c, a = web
    kisi(a, '1001', 'OF', ad='ayse')
    kisi(a, '1002', 'GA')
    kisi(a, '1003', 'PP')
    conn = db.baglan(a['DB'])
    try:
        conn.execute("UPDATE tg_kullanicilar SET ana_proje='OF' WHERE id='1001'")
    finally:
        conn.close()
    proje_admini(a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KISILER_EKRAN_KLASORU') or str(tmp_path)
    os.makedirs(klasor, exist_ok=True)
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
