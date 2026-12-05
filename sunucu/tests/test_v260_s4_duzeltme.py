# -*- coding: utf-8 -*-
"""2.6.0 (Takım S4) — inceleme düzeltmeleri.

  D1  Bot işleminden sonra (PRG) adres '#kullanicilar' çapası taşımaz: flash iletisi sayfanın üstünde görünür kalır; hatalı
      işlemde girilen Telegram ID ilgili kartın alanına geri doldurulur (tarayıcı ölçümü: tests/v260_s4_tarayici.js).
  D2  Biçim denetimi (yalnız rakam) yalnız yeni kayıt oluşturan işlemlerde (onayla, engelle): eski sürümde kaydedilmiş
      rakam dışı ID'ler ('abc' gibi) detay sayfasında açılır, onayı/engeli kaldırılır, sıfırlanır, oturumu temizlenir.
  D3  Telegram ID 16 haneye kadar (Telegram kullanıcı ID'leri 52 bite kadar çıkar).
  D4  Sistem durumu çipinin ekran okuyucu metni kısa adı tekrarlamaz.
  D5  Yedekler sayfasında işlevsiz '.yd-sayfa' sarmalayıcısı yok."""
import re

import pytest
from flask import render_template

from app import bot_yonetim, db
from tests.test_web import web, login, csrf  # noqa: F401
from tests.test_v260_s4_sahip import _sahip, _satirlar, _calistir, _flash, _post_bot


# ---------------------------------------------------------------- D1
def test_d1_bot_prg_capa_yok_ve_hatali_id_geri_dolar(web):
    c, a = web
    _sahip(c, a)
    r = c.post('/bot?q=1234&tg_durum=hepsi', data={'csrf': csrf(c), 'islem': 'tam_sifirla', 'tg_id': '987654321'})
    assert r.status_code == 302
    yer = r.headers['Location']
    assert '#' not in yer, yer
    assert yer.startswith('/bot?') and 'q=1234' in yer
    html = c.get(yer).get_data(as_text=True)
    assert 'Hata: Bu ID ile kayıtlı Telegram kullanıcısı yok.' in html
    # Hatalı ID, işlemin kartındaki alana geri doldurulur (yalnız bir kez).
    assert re.search(r'id="sifirla-tg"[^>]*value="987654321"', html), 'Tam sıfırla kartı ID ile doldurulmadı'
    assert not re.search(r'id="onay-tg"[^>]*value="987654321"', html)
    assert 'value="987654321"' not in c.get('/bot').get_data(as_text=True)
    # Başarılı işlemde de çapa yok; alan doldurulmaz.
    r = _post_bot(c, islem='onayla', tg_id='12345678')
    assert '#' not in r.headers['Location']
    html = c.get(r.headers['Location']).get_data(as_text=True)
    assert not re.search(r'id="(onay|engel|sifirla)-tg"[^>]*value=', html)


# ---------------------------------------------------------------- D2
@pytest.mark.parametrize('islem', ['onay_kaldir', 'tam_sifirla', 'oturum_temizle'])
def test_d2_eski_rakam_disi_id_yonetilebilir(web, islem):
    c, a = web
    _calistir(a, "INSERT INTO tg_kullanicilar(id,username,first_name,onayli,engelli) VALUES('abc','u','U',1,0)")
    _sahip(c, a)
    assert c.get('/bot/kullanici/abc').status_code == 200
    r = _post_bot(c, islem=islem, tg_id='abc')
    assert r.status_code == 302
    mesajlar = _flash(c)
    assert mesajlar and not any(m.startswith('Hata') for m in mesajlar), mesajlar
    if islem != 'oturum_temizle':
        assert _satirlar(a, "SELECT onayli FROM tg_kullanicilar WHERE id='abc'")[0]['onayli'] == 0


def test_d2_eski_engelli_id_engeli_kaldirilir_ve_yeni_kayit_yine_reddedilir(web):
    c, a = web
    _calistir(a, "INSERT INTO tg_kullanicilar(id,username,onayli,engelli) VALUES('-5','u',0,1)")
    _sahip(c, a)
    _post_bot(c, islem='engel_kaldir', tg_id='-5')
    assert not any(m.startswith('Hata') for m in _flash(c))
    assert _satirlar(a, "SELECT engelli FROM tg_kullanicilar WHERE id='-5'")[0]['engelli'] == 0
    # Yeni kayıt oluşturan işlemler biçimi hâlâ denetler.
    con = db.baglan(a['DB'])
    try:
        for f in (lambda: bot_yonetim.onayla(a, con, 'xyz', ''), lambda: bot_yonetim.engelle(a, con, 'xyz', '', 'x')):
            with pytest.raises(ValueError, match='yalnız rakam'):
                f()
        # Var olan kişi işlemlerinde gevşek denetim: boş ya da 64 karakterden uzun değer reddedilir.
        for deger in ('', 'x' * 65):
            with pytest.raises(ValueError):
                bot_yonetim.tam_sifirla(a, con, deger)
    finally:
        con.close()
    assert c.get('/bot/kullanici/' + 'x' * 65).status_code == 404


# ---------------------------------------------------------------- D3
def test_d3_on_alti_haneli_id(web):
    c, a = web
    _sahip(c, a)
    _post_bot(c, islem='onayla', tg_id='4503599627370495')  # 2^52 - 1
    assert _satirlar(a, "SELECT onayli FROM tg_kullanicilar WHERE id='4503599627370495'")[0]['onayli'] == 1
    _post_bot(c, islem='onayla', tg_id='1' * 17)
    assert any(m.startswith('Hata') and '16 hane' in m for m in _flash(c))
    html = c.get('/bot').get_data(as_text=True)
    assert 'pattern="[0-9]{1,15}"' not in html and html.count('pattern="[0-9]{1,16}"') == 3


# ---------------------------------------------------------------- D4
def test_d4_sistem_durumu_ekran_okuyucu_tekrarsiz(web):
    from app import panel
    sd = {'ozet': {'genel': 'kirmizi', 'metin': 'Sorun var: kırmızı satırlara bakın'}, 'satirlar': []}
    with panel.app.test_request_context('/'):
        html = render_template('_sistem_durumu.html', yk=True, teknik=True, sistem_durumu=lambda: sd, SURUM='t')
    cip = re.search(r'<span class="durum-etiket[^>]*>(.*?)</span></span>', html, re.S).group(1)
    duz = re.sub(r'<[^>]+>', '', cip)
    assert duz.count('Sorun var') == 1, duz
    assert 'kırmızı satırlara bakın' in duz
    # Kısa adla başlamayan özet tam okunur.
    sd['ozet'] = {'genel': 'sari', 'metin': 'Disk dolmak üzere'}
    with panel.app.test_request_context('/'):
        html = render_template('_sistem_durumu.html', yk=True, teknik=True, sistem_durumu=lambda: sd, SURUM='t')
    duz = re.sub(r'<[^>]+>', '', re.search(r'<span class="durum-etiket[^>]*>(.*?)</span></span>', html, re.S).group(1))
    assert 'Dikkat' in duz and 'Disk dolmak üzere' in duz


# ---------------------------------------------------------------- D5
def test_d5_yedekler_islevsiz_sarmalayici_yok(web):
    c, a = web
    _sahip(c, a)
    html = c.get('/yonetim/yedekler').get_data(as_text=True)
    assert 'yd-sayfa' not in html
    assert '<h1>Yedekler</h1>' in html
