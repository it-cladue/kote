# -*- coding: utf-8 -*-
"""2.5.0 (Takım C): Telegram kişi kısıtları.

Kişi başına iki tablo:
  tg_kisi_ayar  — gönderimi durdurma (askıda + sebep), günlük gönderim sınırı, yönetici notu, iyimser kilit sayacı (surum).
  tg_kisi_proje — proje başına kural: 'izinli' (kişi yalnız bu projelere gönderir) ya da 'yasak' (bu projeye gönderemez).

Kural: etkin projeler = ('yalnız seçilenler' modunda — proje_secili=1 ya da izinli satırı varsa — yalnız izinliler,
yoksa tüm etkin projeler) − yasaklar. Proje admini yöneticinin izinli projesine 'yasak' koyarsa mod korunur (kişi diğer
projelere açılmaz); yasak kaldırılınca önceki 'izinli' kuralı geri gelir (tg_kisi_proje.onceki).
Satır yoksa bugünkü davranış aynen sürer (tüm etkin projeler, sınır yok, askı yok).
'askida' ayrı bir durumdur: engelden farklı olarak onay ve bot girişi silinmez; kaldırılınca kişi parola girmeden devam eder.

Bot (app/bot.py) ve panel (app/kisiler.py) aynı durum() nesnesini kullanır; günlük sayım İstanbul gece yarısından başlar.
"""
from __future__ import annotations

import html
from datetime import datetime
from typing import Any, Iterable, Optional

from . import db

SEMA = """
CREATE TABLE IF NOT EXISTS tg_kisi_ayar (
 tg_id TEXT PRIMARY KEY, askida INTEGER NOT NULL DEFAULT 0, askiya_sebep TEXT, gunluk_sinir INTEGER,
 not_metni TEXT, surum INTEGER NOT NULL DEFAULT 1, guncelleme TEXT, guncelleyen TEXT,
 proje_secili INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS tg_kisi_proje (
 tg_id TEXT NOT NULL, proje TEXT NOT NULL, kural TEXT NOT NULL CHECK (kural IN ('izinli','yasak')),
 kim TEXT, zaman TEXT, onceki TEXT, PRIMARY KEY (tg_id, proje)
);
CREATE INDEX IF NOT EXISTS ix_tg_kisi_proje_proje ON tg_kisi_proje(proje, kural)
"""

BAYRAK = 'core_schema_250_kisi'
GUNLUK_SINIR_EN_COK = 1000
SEBEP_EN_COK = 300
NOT_EN_COK = 1000


def ensure_schema(conn) -> None:
    """İdempotent ek tablolar (db.baglan geçişi içinden çağrılır; bayrak orada yazılır)."""
    for statement in SEMA.split(';'):
        if statement.strip():
            conn.execute(statement)


# ---- zaman ----------------------------------------------------------------------------------
def _istanbul():
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo('Europe/Istanbul')
    except Exception:  # tzdata yoksa sunucu saati kullanılır (Docker'da TZ=Europe/Istanbul)
        return None


def _an() -> datetime:
    """Şu an (testlerde değiştirilebilir). Dilimli datetime döndürür; dilim bulunamazsa yerel naive saat."""
    tz = _istanbul()
    return datetime.now(tz) if tz else datetime.now()


def gun_baslangici(an: Optional[datetime] = None, ay_basi: bool = False) -> str:
    """Bugünün (ay_basi=True: bu ayın ilk gününün) İstanbul gece yarısı, kayitlar.tarih ile aynı biçimde
    (sunucu yerel saati, '%Y-%m-%d %H:%M:%S')."""
    an = an or _an()
    tz = _istanbul()
    sifir = dict(hour=0, minute=0, second=0, microsecond=0)
    if ay_basi:
        sifir['day'] = 1
    if an.tzinfo is None or tz is None:
        return an.replace(**sifir).strftime('%Y-%m-%d %H:%M:%S')
    gece = an.astimezone(tz).replace(**sifir)
    return gece.astimezone().replace(tzinfo=None).strftime('%Y-%m-%d %H:%M:%S')


def bugunku_sayi(conn, tg_id: Any, an: Optional[datetime] = None) -> int:
    """Bugün (İstanbul) Telegram'dan açılan kayıt sayısı. Silinenler de sayılır: sil-yeniden gönder sınırı aşamaz.
    Albümün 2. görseli aynı kaydın parçasıdır, ayrıca sayılmaz."""
    row = conn.execute("SELECT COUNT(*) FROM kayitlar WHERE ekleyen_id=? AND anahtar LIKE 'tg:%' AND tarih>=?",
                       (str(tg_id), gun_baslangici(an))).fetchone()
    return int(row[0] or 0)


# ---- durum ----------------------------------------------------------------------------------
class Durum:
    """Bir kişinin etkin kısıtları. Bot akışı ve panel aynı nesneyi kullanır."""

    def __init__(self, tg_id: str, ayar: Optional[dict], kurallar: dict, bugun: int):
        ayar = ayar or {}
        self.tg_id = tg_id
        self.var = bool(ayar) or bool(kurallar)
        self.askida = bool(ayar.get('askida'))
        self.sebep = str(ayar.get('askiya_sebep') or '')
        self.gunluk_sinir = int(ayar['gunluk_sinir']) if ayar.get('gunluk_sinir') is not None else None
        self.not_metni = str(ayar.get('not_metni') or '')
        self.surum = int(ayar.get('surum') or 0)
        self.guncelleme = ayar.get('guncelleme')
        self.guncelleyen = ayar.get('guncelleyen')
        self.kurallar = dict(kurallar)  # proje -> 'izinli' | 'yasak'
        izinli = {p for p, k in kurallar.items() if k == 'izinli'}
        self.secili = bool(ayar.get('proje_secili')) or bool(izinli)
        self.izinli = izinli if self.secili else None  # None = tüm projeler
        self.yasak = {p for p, k in kurallar.items() if k == 'yasak'}
        self.bugun = int(bugun)

    @property
    def kalan(self) -> Optional[int]:
        return None if self.gunluk_sinir is None else max(0, self.gunluk_sinir - self.bugun)

    @property
    def sinir_doldu(self) -> bool:
        return self.gunluk_sinir is not None and self.bugun >= self.gunluk_sinir

    @property
    def proje_kisitli(self) -> bool:
        return self.secili or bool(self.yasak)

    @property
    def kisitli(self) -> bool:
        return self.askida or self.gunluk_sinir is not None or self.proje_kisitli

    def proje_izinli(self, proje: Any) -> bool:
        code = str(proje or '').upper()
        if code in self.yasak:
            return False
        return self.izinli is None or code in self.izinli

    def izinli_projeler(self, aktif: Iterable[Any]) -> list[str]:
        """Etkin proje kodlarından (sıra korunur) kişinin gönderebildikleri."""
        return [str(p).upper() for p in aktif if self.proje_izinli(p)]

    def red_nedeni(self) -> Optional[str]:
        """Akış başında / kayıt anında kişiye gösterilecek Türkçe neden; gönderebiliyorsa None."""
        if self.askida:
            return ('<b>Kanıt gönderiminiz yöneticiniz tarafından durduruldu.</b>'
                    + (f'\nSebep: {html.escape(self.sebep)}' if self.sebep else '')
                    + '\nBilgi için yöneticinize başvurun.')
        if self.sinir_doldu:
            return f'Bugünkü gönderim sınırınız doldu ({self.gunluk_sinir}). Yarın devam edebilirsiniz.'
        return None


def durum(conn, tg_id: Any, an: Optional[datetime] = None) -> Durum:
    uid = str(tg_id or '')
    try:
        row = conn.execute('SELECT * FROM tg_kisi_ayar WHERE tg_id=?', (uid,)).fetchone()
        kurallar = {str(r['proje']).upper(): str(r['kural']) for r in
                    conn.execute('SELECT proje,kural FROM tg_kisi_proje WHERE tg_id=?', (uid,))}
    except Exception as exc:  # geçiş henüz çalışmadıysa (eski veritabanı) bugünkü davranış
        if 'no such table' not in str(exc):
            raise
        row, kurallar = None, {}
    ayar = dict(row) if row else None
    bugun = bugunku_sayi(conn, uid, an) if ayar and ayar.get('gunluk_sinir') is not None else 0
    return Durum(uid, ayar, kurallar, bugun)


def proje_red_metni(d: Durum, aktif: Iterable[Any]) -> str:
    izinli = d.izinli_projeler(aktif)
    if not izinli:
        return bos_proje_metni()
    return 'Bu projeye kanıt gönderme izniniz yok. İzinli projeleriniz: ' + ', '.join(html.escape(p) for p in izinli) + '.'


def bos_proje_metni() -> str:
    return 'Size tanımlı etkin bir proje yok; şu an kanıt gönderemezsiniz. Bilgi için yöneticinize başvurun.'


def ozet_satirlari(d: Durum, aktif: Iterable[Any]) -> list[str]:
    """/kimim ve 'izinleriniz güncellendi' bildirimi için kısa Türkçe satırlar (HTML güvenli)."""
    aktif = list(aktif)
    satirlar = []
    if d.askida:
        satirlar.append('<b>Gönderim:</b> durduruldu' + (f' (Sebep: {html.escape(d.sebep)})' if d.sebep else ''))
    if d.proje_kisitli:
        izinli = d.izinli_projeler(aktif)
        satirlar.append('<b>İzinli projeler:</b> ' + (', '.join(html.escape(p) for p in izinli) if izinli else 'yok'))
    else:
        satirlar.append('<b>İzinli projeler:</b> tüm projeler')
    if d.gunluk_sinir is not None:
        satirlar.append(f'<b>Günlük sınır:</b> bugün {d.bugun}/{d.gunluk_sinir}')
    else:
        satirlar.append('<b>Günlük sınır:</b> yok')
    return satirlar


# ---- yazma (panel) --------------------------------------------------------------------------
class Cakisma(Exception):
    """İyimser kilit: sayfa açıldıktan sonra başka biri değiştirdi (HTTP 409)."""


def _ayar_satiri(conn, uid: str) -> dict:
    row = conn.execute('SELECT * FROM tg_kisi_ayar WHERE tg_id=?', (uid,)).fetchone()
    return dict(row) if row else {'tg_id': uid, 'askida': 0, 'askiya_sebep': None, 'gunluk_sinir': None,
                                  'not_metni': None, 'surum': 0, 'proje_secili': 0}


def surum_denetle(conn, uid: str, beklenen: Any) -> dict:
    """beklenen None ise denetim yok (ör. API dışı iç çağrı); farklıysa Cakisma."""
    ayar = _ayar_satiri(conn, uid)
    if beklenen is not None:
        try:
            beklenen = int(beklenen)
        except (TypeError, ValueError):
            raise Cakisma('Sayfa sürümü okunamadı; sayfayı yenileyip yeniden deneyin.')
        if int(ayar.get('surum') or 0) != beklenen:
            raise Cakisma('Bu kişinin ayarları siz sayfayı açtıktan sonra başka biri tarafından değiştirildi. '
                          'Sayfayı yenileyip yeniden deneyin.')
    return ayar


def ayar_yaz(conn, uid: str, kim: str, **alanlar) -> int:
    """Ayar satırını (yoksa oluşturarak) günceller ve surum'u bir artırır. Dönüş: yeni surum."""
    izinli = {'askida', 'askiya_sebep', 'gunluk_sinir', 'not_metni', 'proje_secili'}
    if set(alanlar) - izinli:
        raise ValueError('Bilinmeyen alan.')
    ayar = _ayar_satiri(conn, uid)
    ayar.update(alanlar)
    yeni_surum = int(ayar.get('surum') or 0) + 1
    conn.execute(
        'INSERT INTO tg_kisi_ayar(tg_id,askida,askiya_sebep,gunluk_sinir,not_metni,surum,guncelleme,guncelleyen,proje_secili) '
        'VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(tg_id) DO UPDATE SET askida=excluded.askida,askiya_sebep=excluded.askiya_sebep,'
        'gunluk_sinir=excluded.gunluk_sinir,not_metni=excluded.not_metni,surum=excluded.surum,'
        'guncelleme=excluded.guncelleme,guncelleyen=excluded.guncelleyen,proje_secili=excluded.proje_secili',
        (uid, 1 if ayar.get('askida') else 0, ayar.get('askiya_sebep'), ayar.get('gunluk_sinir'), ayar.get('not_metni'),
         yeni_surum, db.simdi(), str(kim)[:120], 1 if ayar.get('proje_secili') else 0))
    return yeni_surum


def kural_getir(conn, uid: str, proje: str) -> Optional[dict]:
    row = conn.execute('SELECT * FROM tg_kisi_proje WHERE tg_id=? AND proje=?', (uid, str(proje).upper())).fetchone()
    return dict(row) if row else None


def kural_yaz(conn, uid: str, proje: str, kural: Optional[str], kim: str, onceki: Optional[str] = None) -> None:
    """kural None → satırı sil (o projede kural yok). onceki: proje admininin 'yasak'ı kaldırılınca dönülecek kural."""
    proje = str(proje).upper()
    if kural is None:
        conn.execute('DELETE FROM tg_kisi_proje WHERE tg_id=? AND proje=?', (uid, proje))
        return
    if kural not in ('izinli', 'yasak'):
        raise ValueError('Geçersiz proje kuralı.')
    conn.execute('INSERT INTO tg_kisi_proje(tg_id,proje,kural,kim,zaman,onceki) VALUES(?,?,?,?,?,?) '
                 'ON CONFLICT(tg_id,proje) DO UPDATE SET kural=excluded.kural,kim=excluded.kim,zaman=excluded.zaman,onceki=excluded.onceki',
                 (uid, proje, kural, str(kim)[:120], db.simdi(), onceki))


def gunluk_sinir_coz(deger: Any) -> Optional[int]:
    metin = str(deger or '').strip()
    if not metin:
        return None
    if not metin.isdigit() or not 1 <= int(metin) <= GUNLUK_SINIR_EN_COK:
        raise ValueError(f'Günlük sınır 1 ile {GUNLUK_SINIR_EN_COK} arasında bir sayı olmalı (boş = sınırsız).')
    return int(metin)
