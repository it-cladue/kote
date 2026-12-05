# -*- coding: utf-8 -*-
"""2.6.0 (Takım S, paket S2) — inceleme sonrası düzeltmeler (davranış):
  İşlem Geçmişi 'Excel çıktısı' (disa_aktar) satırı ham '12' yerine 'Excel dosyası: 12 kayıt' (sayfa ve CSV).
  Kullanıcı ekleme / 2FA güncelleme satırında aynı bilgi iki terimle ('2FA zorunluluğu' açıklaması + 'İki adımlı doğrulama
  zorunlu' okunur satırı) tekrar edilmez; tek terim 'İki adımlı doğrulama' kullanılır.
Görünüm düzeltmeleri (zilden okundu işaretleme → Bildirimler sayfası, Çıktı'da seçili 'Bu ay', İşlem Geçmişi kartında boş
'Proje' başlığı, rapor son sütun başlığı 390 px) tests/v260_s2_tarayici.js içinde ölçülür."""
import re

from app import db, kullanicilar
from tests.test_web import web, login  # noqa: F401

SIFRE = 'Test-Password-123!'


def _denetim_yaz(a, *args, **kw):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            db.denetim_yaz(c, *args, **kw)
    finally:
        c.close()


def _govde(html):
    return html.split('<tbody>', 1)[1].split('</tbody>', 1)[0]


def _satir(html, anahtar):
    for tr in _govde(html).split('<tr')[1:]:
        if anahtar in tr:
            return tr
    raise AssertionError(anahtar + ' satırı yok')


def test_s2_disa_aktar_ayrintisi_okunur(web):
    c, a = web
    _denetim_yaz(a, 'testadmin', 'disa_aktar', yeni='12')
    login(c)
    html = c.get('/denetim').get_data(as_text=True)
    tr = _satir(html, 'Excel çıktısı')
    assert 'Excel dosyası: 12 kayıt' in tr, re.sub(r'\s+', ' ', tr)[-600:]
    assert 'Önceki / yeni' not in tr and 'Yeni: 12' not in tr
    metin = c.get('/denetim.csv').data.decode('utf-8-sig')
    assert 'Excel dosyası: 12 kayıt' in metin and 'Yeni: 12' not in metin


def test_s2_iki_adim_tek_terim_tek_satir(web):
    c, a = web
    kullanicilar.ekle(a, 'pp2fa', 'GA:oku', SIFRE, gorunen_ad='PP Deneme', iki_adim_zorunlu=0)
    kullanicilar.guncelle(a, 'pp2fa', iki_adim_zorunlu=1, islem_yapan='testadmin')
    login(c)
    html = c.get('/denetim').get_data(as_text=True)
    for islem in ('Kullanıcı ekleme', 'Kullanıcı güncelleme'):
        trs = [t for t in _govde(html).split('<tr')[1:] if 'pp2fa' in t and islem in t]
        assert trs, islem
        tr = re.sub(r'<details.*?</details>', '', trs[0], flags=re.S)  # 'Ham' açılırı özgün değeri taşır
        assert '2FA' not in tr, (islem, re.sub(r'\s+', ' ', tr)[-700:])
        assert tr.count('İki adımlı doğrulama') == 1, (islem, re.sub(r'\s+', ' ', tr)[-700:])
