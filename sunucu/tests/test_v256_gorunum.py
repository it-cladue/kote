"""2.5.6 (Takım N): site geneli görünüm tutarlılığı.

Operatörün şikâyeti: "sitede çok fazla kayıklık var; bazılarında yetkiler görünürken kutucuk, fazla yetkisi olanın daha
küçük; her şey orantılı ve düzgün olacak." Bu dosya:
  * tohum(a): ekran görüntüleri ve tarayıcı senaryosu için ortak örnek veri (üç proje, kayıtlar, talepler, Telegram
    kişileri, farklı yetkili hesaplar);
  * CSS üzerinde ölçek denetimleri (tek çip/rozet sistemi, belirteçler);
  * tests/v256_gorunum_tarayici.js: Kullanıcılar sayfasında çip/etiket yükseklikleri ve genişlikleri, 390 px'te 10 sayfada
    yatay taşma yok, sayfalar konsol hatasız (Node + Playwright yoksa atlanır).
"""
import os
import re
import shutil
import subprocess
import threading
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app import db, kullanicilar
from tests.test_web import web  # noqa: F401

KOK = Path(__file__).resolve().parents[1]
STIL = KOK / 'app' / 'static' / 'stil.css'
TARAYICI_BETIK = Path(__file__).with_name('v256_gorunum_tarayici.js')
SIFRE = 'Test-Password-123!'

# Ekran/ölçüm için hesaplar: yetkisi az olan da çok olan da aynı yükseklikte çip görmeli.
HESAPLAR = [
    ('sahip1', 'sahip', 'Sistem Sahibi'),
    ('yonetici', 'superadmin', 'Firma Yöneticisi'),
    ('okur', 'OF:oku', 'Okur Ayşe'),
    ('onayci', 'OF:oku,gorsel,kt;GA:oku,gorsel,kt', 'Onaycı Mehmet'),
    ('genis', 'OF:oku,gorsel,kt,duzenle,sil;GA:oku,gorsel,kt,duzenle;PA:oku,gorsel,kt,sil', 'Geniş Yetkili Zeynep'),
    ('ozel', 'OF:oku,duzenle;PA:oku,gorsel,kt,duzenle,sil', 'Özel Yetkili Ali'),
    ('cok', 'PP:oku,duzenle;PA:oku,kt,duzenle;OF:oku,gorsel,kt,sil;HI:oku,duzenle,sil;VI:oku,kt;GA:oku,gorsel,duzenle,sil;BETA:oku,kt,duzenle',
     'Çok Projeli Ekip Lideri Hatice Karaosmanoğlu'),
]


def _sql(a, sql, par=()):
    c = db.baglan(a['DB'])
    try:
        with db.transaction(c):
            return c.execute(sql, par).lastrowid
    finally:
        c.close()


def tohum(a, kayit_sayisi=18):
    """Örnek veri: üç proje (OF/GA/PA), görselli ve görselsiz kayıtlar (bir kısmı onaylı), bir talep, Telegram kişileri,
    yorum ve farklı yetkili panel hesapları. Hesapların hepsinde 2FA zorunluluğu kapalıdır (ekranlar kurulum sayfasına
    düşmesin)."""
    from PIL import Image
    from app import talep
    an = datetime.now().replace(microsecond=0)
    for ad, yetki_metni, gorunen in HESAPLAR:
        if not kullanicilar.bul(a, ad):
            kullanicilar.ekle(a, ad, yetki_metni, SIFRE, gorunen_ad=gorunen, iki_adim_zorunlu=0)
        kullanicilar.guncelle(a, ad, sifre_degistir=0)
    kullanicilar.guncelle(a, 'testadmin', iki_adim_zorunlu=0)
    for i, (tg, kul, ad) in enumerate([('5001', 'ayse_tg', 'Ayşe'), ('5002', 'mehmet_tg', 'Mehmet'), ('5003', '', 'Zeynep Uzunsoyadlıoğlu')]):
        _sql(a, 'INSERT OR IGNORE INTO tg_kullanicilar(id,username,first_name,onayli,last_seen) VALUES(?,?,?,?,?)',
             (tg, kul, ad, 1 if i < 2 else 0, db.simdi()))
    renkler = [(220, 38, 38), (22, 163, 74), (37, 99, 235)]
    projeler = ('OF', 'GA', 'PA')
    kategoriler = ('HGST', 'Bonus', 'Çekim', 'Yatırım')
    ids = []
    for i in range(kayit_sayisi):
        yol = None
        if i % 4 != 3:
            yol = Path(a['GORSEL_KLASOR']) / ('v256_%d.png' % i)
            Image.new('RGB', (96, 64), renkler[i % 3]).save(yol, 'PNG')
        tarih = (an - timedelta(hours=3 * i + 1)).strftime('%Y-%m-%d %H:%M:%S')
        kid = _sql(a, 'INSERT INTO kayitlar(anahtar,proje,personel,uye_id,kategori,gorsel_dosya,kaynak,giris_tipi,ekleyen_ad,ekleyen_id,'
                      'aciklama,tarih,guncelleme,kt,kt_kim,kt_zaman) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   ('tg:v256:%d' % i, projeler[i % 3], 'P%03d' % (i % 5), '00%04d' % (100 + i), kategoriler[i % 4],
                    yol.name if yol else None, 'telegram', 'resim' if yol else 'yazili', ('ayse_tg', 'mehmet_tg', 'Zeynep Uzunsoyadlıoğlu')[i % 3],
                    ('5001', '5002', '5003')[i % 3], 'Örnek açıklama %d — müşteri ödeme kanıtı' % i, tarih, tarih,
                    1 if i % 3 == 0 else 0, 'yonetici' if i % 3 == 0 else None, tarih if i % 3 == 0 else None))
        c = db.baglan(a['DB'])
        try:
            with db.transaction(c):
                db.bildirim_uret(c, kid)
        finally:
            c.close()
        ids.append(kid)
    c = db.baglan(a['DB'])
    try:
        r = c.execute('SELECT * FROM kayitlar WHERE id=?', (ids[1],)).fetchone()
        try:
            talep.ac(c, r, 'sil', {'sebep': 'Mükerrer kayıt; aynı görsel iki kez gönderilmiş.'}, 'onayci')
        except Exception:
            pass
        with db.transaction(c):
            c.execute('INSERT INTO yorumlar(kayit_id,kullanici,metin,zaman) VALUES(?,?,?,?)', (ids[0], 'yonetici', 'Kontrol edildi, uygun.', db.simdi()))
            db.denetim_yaz(c, 'yonetici', 'kt', 'OF', 'tg:v256:0', '0', '1', '127.0.0.1')
    finally:
        c.close()
    return ids


# ================================================================ CSS denetimleri (tarayıcısız)
def _kural(css, secici):
    """'secici {...}' kuralının gövdesi (ilk eşleşme)."""
    m = re.search(r'(?m)^' + re.escape(secici) + r'\s*\{([^}]*)\}', css)
    return m.group(1) if m else None


def test_cip_rozet_belirtecleri_tanimli():
    css = STIL.read_text(encoding='utf-8')
    kok = css[css.index(':root {'):css.index('}', css.index(':root {'))]
    for b in ('--cip-yukseklik', '--cip-dolgu', '--cip-yazi', '--b05', '--b15', '--dugme-yukseklik', '--dugme-kucuk-yukseklik'):
        assert b in kok, b


def test_tek_cip_sistemi_ayni_olcu():
    """.proje-cip, .durum-etiket, .rozet, .sayi-rozet, .kategori-rozet ortak kuralda: aynı yükseklik/dolgu/yazı boyu."""
    css = STIL.read_text(encoding='utf-8')
    m = re.search(r'/\* ---------- çip ve rozet sistemi[^\n]*\n(.*?)/\* ---------- ', css, re.S)
    assert m, 'stil.css içinde "çip ve rozet sistemi" bölümü yok'
    blok = m.group(1)
    for s in ('.proje-cip', '.durum-etiket', '.rozet', '.sayi-rozet', '.kategori-rozet'):
        assert s in blok, s
    assert 'min-height: var(--cip-yukseklik)' in blok and 'font-size: var(--cip-yazi)' in blok


def test_proje_cipi_kesilmez():
    """Fazla yetkili hesabın çipi (uzun metin) '…' ile kesilmez. Asıl denetim tarayıcıda: dar hücreye sıkıştırılan uzun çip
    taşmaz ve kısa çipten dar olmaz (tests/v256_gorunum_tarayici.js, kullanicilarAyrinti)."""
    css = STIL.read_text(encoding='utf-8')
    for govde in re.findall(r'\.proje-cip(?:[\s,][^{]*)?\{([^}]*)\}', css):
        assert 'text-overflow: ellipsis' not in govde, govde


def test_superadmin_cipi_tum_yetkiler_demez():
    """Süperadmin her yetkiye sahip değildir (API anahtarı, süperadmin ve IP yönetimi yalnız sahipte); Projeler çipinde
    yalnız "Tüm projeler" yazar. Proje yetkisi olmayan hesap da kutucukla görünür."""
    html = (KOK / 'app' / 'templates' / 'kullanicilar.html').read_text(encoding='utf-8')
    assert 'tüm yetkiler' not in html
    assert '<span class="proje-cip tum-cip">Tüm projeler</span>' in html
    assert '<span class="proje-cip bos-cip">Proje yetkisi yok</span>' in html


def test_kullanici_tablosu_hucreleri_ortada():
    css = STIL.read_text(encoding='utf-8')
    govde = _kural(css, '.kullanici-tablosu td')
    assert govde and 'vertical-align: middle' in govde, govde


# ================================================================ Tarayıcı (Node + Playwright yoksa atlanır)
def _playwright_var():
    if not shutil.which('node'):
        return False
    try:
        return subprocess.run(['node', '-e', "require('playwright')"], capture_output=True, timeout=60).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@pytest.mark.skipif(not _playwright_var(), reason='Node + Playwright yok; tarayıcı testi atlandı')
def test_tarayicida_cipler_esit_tasma_yok_konsol_temiz(web, tmp_path):
    from waitress.server import create_server
    from app import panel
    c, a = web
    tohum(a)
    sunucu = create_server(panel.app, host='127.0.0.1', port=0, threads=6)
    threading.Thread(target=sunucu.run, daemon=True).start()
    klasor = os.getenv('KANIT_EKRAN_KLASORU') or '/tmp/kanit-ekran/p256-N'
    try:
        os.makedirs(klasor, exist_ok=True)
    except OSError:
        klasor = str(tmp_path)
    try:
        ortam = dict(os.environ, PANEL_URL='http://127.0.0.1:%s' % sunucu.effective_port, EKRAN_KLASORU=klasor)
        r = subprocess.run(['node', str(TARAYICI_BETIK)], capture_output=True, text=True, timeout=400, env=ortam, cwd=str(tmp_path))
        cikti = r.stdout + r.stderr
        print(cikti[-3000:])
        assert r.returncode == 0 and 'TAMAM' in r.stdout, cikti[-5000:]
    finally:
        try:
            sunucu.close()
        except Exception:
            pass
