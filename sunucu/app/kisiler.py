# -*- coding: utf-8 -*-
"""2.5.0 (Takım C): Telegram 'Kişiler' sayfaları.

/kisiler            — Telegram kişileri dizini (durum, projeler, bugün x/y, bu ay, son gönderim, arama, Düzenle).
/kisiler/<tg_id>    — kişi kartları: Kimlik (not), Projeler (izinli / yasak), Günlük sınır, Gönderimi durdur,
                      onayla / engelle / engel kaldır / tam sıfırla (bot_yonetim yardımcıları) ve değişiklik geçmişi.

Yetki: süperadmin ve sahip (g.yk['admin']) her şeyi görür ve değiştirir. Proje admini (projede 'kt') yalnız kendi
projelerinde kanıtı ya da kuralı olan kişileri görür; yalnız kendi projeleri için 'Bu projeye gönderemez' (yasak)
işaretini açıp kapatabilir, gerisini salt okunur görür (başka projeler hiç gösterilmez). Bu sayfalarda bot günlüğü,
oturum, yapılandırma ya da IP yoktur; onlar sahibin /bot sayfasında kalır.
Her değişiklik İşlem Geçmişi'ne hedef_turu='tg_kisi' ile, proje kapsamlı değişiklikler proje alanıyla yazılır.
panel.py dosyanın sonunda kaydet(app, panel) çağırır.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime
from functools import wraps

from flask import Blueprint, abort, g, redirect, render_template, request, session, url_for

from . import bot_bildirim, db, kisi_kisit, yetki

bp = Blueprint('kisiler', __name__)
_PANEL = None
_TG_ID = re.compile(r'^[0-9]{1,20}$')
LISTE_SINIRI = 500

ISLEM_ADLARI = {
    'tg_kisi_proje': 'Telegram kişisinin proje kuralını değiştirdi', 'tg_kisi_sinir': 'Telegram kişisinin günlük sınırını değiştirdi',
    'tg_kisi_askiya': 'Telegram kişisinin gönderimini durdurdu', 'tg_kisi_askidan': 'Telegram kişisinin gönderimini yeniden açtı',
    'tg_kisi_not': 'Telegram kişisinin notunu değiştirdi', 'telegram_proje_red': 'Telegram: izinsiz proje seçimi reddedildi',
    'telegram_kisi_red': 'Telegram: kişi kısıtı kaydı reddetti',
    'telegram_panel_kategori_red': 'Telegram: yalnız panelden eklenen kategori reddedildi',
}
DENETIM_ADLARI = {
    'tg_kisi_proje': 'Kişi: proje kuralı', 'tg_kisi_sinir': 'Kişi: günlük sınır', 'tg_kisi_askiya': 'Kişi: gönderim durduruldu',
    'tg_kisi_askidan': 'Kişi: gönderim açıldı', 'tg_kisi_not': 'Kişi: not', 'telegram_proje_red': 'Telegram: izinsiz proje',
    'telegram_kisi_red': 'Telegram: kısıt reddi',
    'telegram_panel_kategori_red': 'Telegram: panel kategorisi reddi',
}
ALAN_ADLARI = {'kural': 'Proje kuralı', 'gunluk_sinir': 'Günlük sınır', 'askida': 'Gönderim durduruldu',
               'askiya_sebep': 'Durdurma sebebi', 'not_metni': 'Not'}
KURAL_ADLARI = {'izinli': 'izinli', 'yasak': 'gönderemez', None: 'kural yok'}


def _panel():
    if _PANEL is not None:
        return _PANEL
    m = sys.modules.get('app.panel') or sys.modules.get('__main__')
    if m is None or not hasattr(m, 'giris_gerekli'):
        raise RuntimeError('panel modülü kayıtlı değil; kisiler.kaydet(app, panel) çağrılmalı')
    return m


def _giris_gerekli(f):
    @wraps(f)
    def sarmal(*a, **kw):
        return _panel().giris_gerekli(f)(*a, **kw)
    return sarmal


# ---- yetki ----------------------------------------------------------------------------------
def kt_projeleri():
    """Oturumdaki kullanıcının onay (kt) yetkisi olan projeler; süperadmin/sahip için tüm projeler."""
    yk = g.get('yk') or {}
    tum = _panel().projeler()
    if yk.get('admin'):
        return list(tum)
    return [p for p in tum if yetki.izin(yk, p, 'kt')]


def erisebilir_mi():
    return bool(g.get('k')) and (bool((g.get('yk') or {}).get('admin')) or bool(kt_projeleri()))


def _yonetici():
    return bool(g.yk.get('admin'))


def _kapsam():
    """(yönetici mi, kapsam projeleri). Proje admini için kapsam = kt projeleri; erişimi yoksa 403."""
    if not erisebilir_mi():
        abort(403)
    return _yonetici(), kt_projeleri()


def _yer(n):
    return ','.join('?' for _ in range(n))


def _gorunur_mu(c, tg_id, kapsam):
    """Proje admini yalnız kendi projelerinde kanıtı ya da kuralı olan kişiyi görür (varlık bile sızdırılmaz)."""
    if not kapsam:
        return False
    yer = _yer(len(kapsam))
    k_sql, k_par = _kategori_kosulu()
    return bool(c.execute(
        "SELECT 1 FROM kayitlar WHERE ekleyen_id=? AND anahtar LIKE 'tg:%' AND proje IN (" + yer + ")" + k_sql + " "
        "UNION SELECT 1 FROM tg_kisi_proje WHERE tg_id=? AND proje IN (" + yer + ") LIMIT 1",
        (tg_id, *kapsam, *k_par, tg_id, *kapsam)).fetchone())


def _kategori_kosulu():
    """2.5.6 (M): proje kullanıcısının kategori kapsamı (' AND …', parametreler); kişi sayıları yalnız kapsamdaki kanıtları sayar."""
    k_sql, k_par = _panel()._kapsam_kayit_sql()
    return (' AND ' + k_sql, list(k_par)) if k_sql else ('', [])


# ---- yardımcılar ----------------------------------------------------------------------------
def _aktif_projeler(c):
    from . import katalog
    return [str(p['code']).upper() for p in katalog.list_projects(c, active_only=True)]


def _goreli(tarih):
    if not tarih:
        return ''
    try:
        t = datetime.strptime(str(tarih)[:19], '%Y-%m-%d %H:%M:%S')
    except ValueError:
        return str(tarih)
    fark = (datetime.now() - t).total_seconds()
    if fark < 60:
        return 'az önce'
    if fark < 3600:
        return f'{int(fark // 60)} dk önce'
    if fark < 86400:
        return f'{int(fark // 3600)} saat önce'
    if fark < 86400 * 30:
        return f'{int(fark // 86400)} gün önce'
    return t.strftime('%d.%m.%Y')


def gorunen_ad(u):
    return (('@' + u['username']) if u.get('username') else '') or u.get('first_name') or ('Telegram #' + str(u['id']))


def _durum_cipleri(u, ayar):
    cipler = []
    if u.get('engelli'):
        cipler.append(('silinen', 'Engelli'))
    elif u.get('onayli'):
        cipler.append(('onayli', 'Onaylı'))
    else:
        cipler.append(('notr', 'Onaysız'))
    if ayar and ayar.get('askida'):
        cipler.append(('bekliyor', 'Askıda'))
    return cipler


# ---- dizin ----------------------------------------------------------------------------------
DURUM_SECENEKLERI = [('hepsi', 'Tüm durumlar'), ('onayli', 'Onaylı'), ('askida', 'Askıda'), ('engelli', 'Engelli'),
                     ('onaysiz', 'Onaysız'), ('kisitli', 'Kısıtı olanlar')]


@bp.route('/kisiler')
@_giris_gerekli
def liste():
    yonetici, kapsam = _kapsam()
    c = _panel().baglanti()
    q = request.args.get('q', '').strip()[:100]
    secili_durum = request.args.get('durum', 'hepsi')
    if secili_durum not in dict(DURUM_SECENEKLERI):
        secili_durum = 'hepsi'
    bugun, ay = kisi_kisit.gun_baslangici(), kisi_kisit.gun_baslangici(ay_basi=True)
    kapsam_sql, kapsam_par = ('', [])
    if not yonetici:
        kapsam_sql, kapsam_par = ' AND proje IN (' + _yer(len(kapsam)) + ')', list(kapsam)
        k_sql, k_par = _kategori_kosulu()
        kapsam_sql += k_sql; kapsam_par += k_par
    # Tek GROUP BY: kişi başına bu ay, bugün ve son gönderim (proje admininde yalnız kendi projeleri).
    sayim = ("SELECT ekleyen_id, SUM(CASE WHEN tarih>=? THEN 1 ELSE 0 END) ay, SUM(CASE WHEN tarih>=? THEN 1 ELSE 0 END) bugun, "
             "MAX(tarih) son FROM kayitlar WHERE anahtar LIKE 'tg:%' AND ekleyen_id IS NOT NULL" + kapsam_sql + " GROUP BY ekleyen_id")
    sql = ("SELECT u.id,u.username,u.first_name,u.onayli,u.engelli,u.engel_sebep,u.last_seen,u.ana_proje,"
           "a.askida,a.askiya_sebep,a.gunluk_sinir,a.not_metni,a.proje_secili,COALESCE(s.ay,0) ay,COALESCE(s.bugun,0) bugun,s.son "
           "FROM tg_kullanicilar u LEFT JOIN tg_kisi_ayar a ON a.tg_id=u.id LEFT JOIN (" + sayim + ") s ON s.ekleyen_id=u.id WHERE 1=1")
    par = [ay, bugun, *kapsam_par]
    if not yonetici:
        sql += " AND (s.ekleyen_id IS NOT NULL OR u.id IN (SELECT tg_id FROM tg_kisi_proje WHERE proje IN (" + _yer(len(kapsam)) + ")))"
        par.extend(kapsam)
    if q:
        like = '%' + q.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_') + '%'
        alanlar = ['u.id', 'u.username', 'u.first_name'] + (['a.not_metni'] if yonetici else [])
        sql += ' AND (' + ' OR '.join(a + " LIKE ? ESCAPE '\\'" for a in alanlar) + ')'
        par.extend([like] * len(alanlar))
    if secili_durum == 'onayli':
        sql += ' AND u.onayli=1 AND u.engelli=0'
    elif secili_durum == 'engelli':
        sql += ' AND u.engelli=1'
    elif secili_durum == 'onaysiz':
        sql += ' AND u.onayli=0 AND u.engelli=0'
    elif secili_durum == 'askida':
        sql += ' AND a.askida=1'
    elif secili_durum == 'kisitli':
        sql += (' AND (a.askida=1 OR a.gunluk_sinir IS NOT NULL OR a.proje_secili=1 OR u.id IN (SELECT tg_id FROM tg_kisi_proje'
                + ('' if yonetici else ' WHERE proje IN (' + _yer(len(kapsam)) + ')') + '))')
        if not yonetici:
            par.extend(kapsam)
    sql += " ORDER BY COALESCE(s.son,'') DESC, u.last_seen DESC, u.id LIMIT " + str(LISTE_SINIRI + 1)
    rows = [dict(r) for r in c.execute(sql, par)]
    kesildi = len(rows) > LISTE_SINIRI
    rows = rows[:LISTE_SINIRI]
    kurallar = {}
    if rows:
        ids = [r['id'] for r in rows]
        for i in range(0, len(ids), 500):
            parca = ids[i:i + 500]
            for r in c.execute('SELECT tg_id,proje,kural FROM tg_kisi_proje WHERE tg_id IN (' + _yer(len(parca)) + ') ORDER BY proje', parca):
                kurallar.setdefault(r['tg_id'], {})[str(r['proje']).upper()] = r['kural']
    aktif = _aktif_projeler(c)
    kisiler = []
    for r in rows:
        kural = kurallar.get(r['id'], {})
        d = kisi_kisit.Durum(r['id'], {'askida': r['askida'], 'gunluk_sinir': r['gunluk_sinir'], 'proje_secili': r['proje_secili']}
                             if r['askida'] is not None else None,
                             kural, r['bugun'])
        if yonetici:
            proje_cipleri = None if not d.proje_kisitli else (
                [(p, 'izinli') for p in sorted(d.izinli or [])] + [(p, 'yasak') for p in sorted(d.yasak)])
        else:
            # Proje admini yalnız kendi projelerindeki durumu görür.
            proje_cipleri = [(p, 'izinli' if d.proje_izinli(p) else 'yasak') for p in kapsam if p in aktif or p in kural]
        kisiler.append(dict(r, ad=gorunen_ad(r), durum_cipleri=_durum_cipleri(r, {'askida': r['askida']}),
                            proje_cipleri=proje_cipleri, son_goreli=_goreli(r['son'])))
    ozet = dict(toplam=len(kisiler), askida=sum(1 for k in kisiler if k['askida']),
                kisitli=sum(1 for k in kisiler if k['askida'] or k['gunluk_sinir'] is not None or k['id'] in kurallar))
    return render_template('kisiler.html', kisiler=kisiler, q=q, secili_durum=secili_durum, durum_secenekleri=DURUM_SECENEKLERI,
                           yonetici=yonetici, kapsam=kapsam, kesildi=kesildi, ozet=ozet, LISTE_SINIRI=LISTE_SINIRI)


# ---- kişi sayfası ---------------------------------------------------------------------------
def _gecmis(c, tg_id, yonetici, kapsam):
    p = _panel()
    sql = "SELECT * FROM denetim WHERE hedef_turu='tg_kisi' AND hedef_id=?"
    par = [tg_id]
    if not yonetici:
        sql += ' AND proje IN (' + _yer(len(kapsam)) + ')'
        par.extend(kapsam)
    satirlar = []
    from .guvenli_log import log_row
    for r in c.execute(sql + ' ORDER BY id DESC LIMIT 40', par):
        item = log_row(r)
        item['islem_adi'] = p.islem_adi(item['islem'], p.DENETIM_ADLARI)
        item['okunur'] = p._denetim_okunur(item)
        satirlar.append(item)
    return satirlar


def _bildir(c, tg_id, aktif):
    d = kisi_kisit.durum(c, tg_id)
    metin = '<b>Gönderim izinleriniz güncellendi.</b>\n' + '\n'.join(kisi_kisit.ozet_satirlari(d, aktif))
    bot_bildirim.kuyruga(c, tg_id, metin, 'kisi_kisit')


def _denetim(c, islem, tg_id, proje=None, eski=None, yeni=None, aciklama=None):
    db.denetim_yaz(c, g.k['kullanici_adi'], islem, proje=proje, eski=eski, yeni=yeni, ip=_panel().ip(),
                   hedef_turu='tg_kisi', hedef_id=tg_id, aciklama=aciklama)


def _bot_islemi(c, tg_id, op, sebep):
    """Onayla / engelle / engel kaldır / tam sıfırla: bot_yonetim yardımcıları aynı transaction'da çalışır,
    yazdıkları İşlem Geçmişi satırı bu kişiye bağlanır (hedef_turu='tg_kisi')."""
    from . import bot_yonetim
    ayar, kim = _panel().AYAR, g.k['kullanici_adi']
    islevler = {'onayla': lambda: bot_yonetim.onayla(ayar, c, tg_id, '', kim),
                'engelle': lambda: bot_yonetim.engelle(ayar, c, tg_id, '', sebep or 'panel', kim),
                'engel_kaldir': lambda: bot_yonetim.engel_kaldir(ayar, c, tg_id, kim),
                'tam_sifirla': lambda: bot_yonetim.tam_sifirla(ayar, c, tg_id, kim)}
    islevler[op]()
    c.execute("UPDATE denetim SET hedef_turu='tg_kisi',hedef_id=?,ip=? WHERE id=(SELECT MAX(id) FROM denetim WHERE islem=? AND kullanici=?)",
              (tg_id, _panel().ip(), 'bot_' + op, kim))


def _kaydet(c, tg_id, yonetici, kapsam, aktif, grid):
    """POST işlemi; (mesaj, http durumu). Hatalar ValueError / kisi_kisit.Cakisma."""
    op = request.form.get('islem', '')
    kim = g.k['kullanici_adi']
    bildir = request.form.get('bildir') == '1'
    if op in ('onayla', 'engelle', 'engel_kaldir', 'tam_sifirla'):
        if not yonetici:
            abort(403)
        with db.transaction(c):
            _bot_islemi(c, tg_id, op, (request.form.get('sebep') or '').strip()[:300])
        return {'onayla': 'Kişi onaylandı; bot parolasını bir kez yazınca gönderebilir.', 'engelle': 'Kişi engellendi.',
                'engel_kaldir': 'Engel kaldırıldı.', 'tam_sifirla': 'Kişi tam sıfırlandı; yeniden bot parolası girecek.'}[op]
    with db.transaction(c):
        # Panelde sürüm alanı zorunlu: eksikse (eski önbellekli form, betik) çakışma sayılır; denetimsiz yazım yok.
        ayar = kisi_kisit.surum_denetle(c, tg_id, request.form.get('surum') or '')
        eski = kisi_kisit.durum(c, tg_id)
        degisti = False
        if op == 'projeler':
            secilebilir = grid if yonetici else [p for p in grid if p in kapsam]
            if not yonetici and request.form.getlist('izinli'):
                abort(403)  # proje admini 'izinli' kuralı koyamaz (kişiyi sessizce tek projeye kilitlemesin)
            yasak = {p.upper() for p in request.form.getlist('yasak')}
            izinli = {p.upper() for p in request.form.getlist('izinli')} if yonetici else set()
            if (yasak | izinli) - set(secilebilir):
                abort(403 if not yonetici else 400)
            if yasak & izinli:
                raise ValueError('Bir proje aynı anda hem izinli hem "gönderemez" olamaz.')
            for p in secilebilir:
                onceki = eski.kurallar.get(p)
                geri = None
                if yonetici:
                    yeni = 'yasak' if p in yasak else ('izinli' if p in izinli else None)
                else:
                    # Proje admini yalnız 'yasak' işaretini değiştirir; yöneticinin 'izinli' kuralı saklanır ve yasak
                    # kaldırılınca geri gelir (sunucu tarafı birleştirme; görmediği projelere dokunulmaz).
                    if p in yasak:
                        yeni = 'yasak'
                        geri = 'izinli' if onceki == 'izinli' else ((kisi_kisit.kural_getir(c, tg_id, p) or {}).get('onceki') if onceki == 'yasak' else None)
                    elif onceki == 'yasak':
                        # Saklı 'izinli' yalnız kişi hâlâ 'yalnız seçilenler' modundaysa geri gelir; yönetici kişiyi
                        # tüm projelere açtıysa geri getirmek kişiyi tek projeye kilitlerdi.
                        sakli = (kisi_kisit.kural_getir(c, tg_id, p) or {}).get('onceki')
                        yeni = sakli if (sakli == 'izinli' and ayar.get('proje_secili')) else None
                    else:
                        yeni = onceki
                if yeni != onceki:
                    kisi_kisit.kural_yaz(c, tg_id, p, yeni, kim, onceki=geri)
                    _denetim(c, 'tg_kisi_proje', tg_id, proje=p, eski={'kural': KURAL_ADLARI.get(onceki)}, yeni={'kural': KURAL_ADLARI.get(yeni)})
                    degisti = True
            if yonetici:
                # Yönetici proje kurallarını kendisi belirledi: proje admininin sakladığı eski kurallar geçersiz.
                c.execute('UPDATE tg_kisi_proje SET onceki=NULL WHERE tg_id=? AND onceki IS NOT NULL', (tg_id,))
            if yonetici and bool(izinli) != bool(ayar.get('proje_secili')):
                # 'Yalnız seçilenler' modu: izinli işaretli proje varsa açık, hiç yoksa tüm projeler.
                kisi_kisit.ayar_yaz(c, tg_id, kim, proje_secili=1 if izinli else 0)
                degisti = True
        elif op == 'yalniz_beklenen':
            if not yonetici:
                abort(403)
            hedef = str(request.form.get('proje', '')).upper()
            if hedef not in aktif:
                raise ValueError('Beklenen proje etkin değil.')
            if not ayar.get('proje_secili'):
                kisi_kisit.ayar_yaz(c, tg_id, kim, proje_secili=1)
                degisti = True
            c.execute('UPDATE tg_kisi_proje SET onceki=NULL WHERE tg_id=? AND onceki IS NOT NULL', (tg_id,))
            for p in sorted(set(grid) | set(eski.kurallar)):
                onceki = eski.kurallar.get(p)
                yeni = 'izinli' if p == hedef else (None if onceki == 'izinli' else onceki)
                if p == hedef and onceki == 'yasak':
                    yeni = 'izinli'
                if yeni != onceki:
                    kisi_kisit.kural_yaz(c, tg_id, p, yeni, kim)
                    _denetim(c, 'tg_kisi_proje', tg_id, proje=p, eski={'kural': KURAL_ADLARI.get(onceki)}, yeni={'kural': KURAL_ADLARI.get(yeni)},
                             aciklama='Yalnız beklenen projeye sınırlandı')
                    degisti = True
        elif op == 'sinir':
            if not yonetici:
                abort(403)
            yeni = kisi_kisit.gunluk_sinir_coz(request.form.get('gunluk_sinir'))
            if yeni != ayar.get('gunluk_sinir'):
                kisi_kisit.ayar_yaz(c, tg_id, kim, gunluk_sinir=yeni)
                _denetim(c, 'tg_kisi_sinir', tg_id, eski={'gunluk_sinir': ayar.get('gunluk_sinir') or 'sınırsız'},
                         yeni={'gunluk_sinir': yeni or 'sınırsız'})
                degisti = True
        elif op == 'askiya_al':
            if not yonetici:
                abort(403)
            sebep = db.metin_temizle(request.form.get('sebep', ''), kisi_kisit.SEBEP_EN_COK).strip()
            if not sebep:
                raise ValueError('Gönderimi durdurmak için sebep yazın; sebep kişiye Telegram\'da gösterilir.')
            kisi_kisit.ayar_yaz(c, tg_id, kim, askida=1, askiya_sebep=sebep)
            _denetim(c, 'tg_kisi_askiya', tg_id, eski={'askida': 'evet' if ayar.get('askida') else 'hayır'},
                     yeni={'askida': 'evet', 'askiya_sebep': sebep}, aciklama=sebep)
            degisti = True
        elif op == 'askidan_cikar':
            if not yonetici:
                abort(403)
            if ayar.get('askida'):
                kisi_kisit.ayar_yaz(c, tg_id, kim, askida=0, askiya_sebep=None)
                _denetim(c, 'tg_kisi_askidan', tg_id, eski={'askida': 'evet', 'askiya_sebep': ayar.get('askiya_sebep')}, yeni={'askida': 'hayır'})
                degisti = True
        elif op == 'not':
            if not yonetici:
                abort(403)
            metin = db.metin_temizle(request.form.get('not_metni', ''), kisi_kisit.NOT_EN_COK).strip() or None
            if metin != (ayar.get('not_metni') or None):
                kisi_kisit.ayar_yaz(c, tg_id, kim, not_metni=metin)
                _denetim(c, 'tg_kisi_not', tg_id, eski={'not_metni': ayar.get('not_metni') or ''}, yeni={'not_metni': metin or ''})
                degisti = True
            bildir = False  # not kişiye gösterilmez
        else:
            raise ValueError('Bilinmeyen işlem.')
        if not degisti:
            return 'Değişiklik yok.'
        if op not in ('sinir', 'askiya_al', 'askidan_cikar', 'not'):
            kisi_kisit.ayar_yaz(c, tg_id, kim)  # proje kuralları da iyimser kilit sayacını artırır
        if bildir:
            _bildir(c, tg_id, aktif)
        db.degisti(c)
    return 'Kaydedildi.' + (' Kişiye Telegram\'dan bilgi gönderilecek.' if bildir else '')


@bp.route('/kisiler/<tg_id>', methods=['GET', 'POST'])
@_giris_gerekli
def duzenle(tg_id):
    if not _TG_ID.fullmatch(tg_id or ''):
        abort(404)
    yonetici, kapsam = _kapsam()
    c = _panel().baglanti()
    row = c.execute('SELECT * FROM tg_kullanicilar WHERE id=?', (tg_id,)).fetchone()
    if not row:
        abort(404)
    if not yonetici and not _gorunur_mu(c, tg_id, kapsam):
        abort(403)
    u = dict(row)
    aktif = _aktif_projeler(c)
    mevcut = kisi_kisit.durum(c, tg_id)
    grid = list(dict.fromkeys([*aktif, *sorted(mevcut.kurallar)]))
    mesaj, durum_kodu = None, 200
    if request.method == 'POST':
        try:
            mesaj = _kaydet(c, tg_id, yonetici, kapsam, aktif, grid)
            # 2.6.0-S3 (S3-04): ileti URL'de (?m=) taşınmaz; oturumda bu kişiye bağlı tek seferlik saklanır. Böylece kimse panelin
            # kendi iletisi gibi görünen bir bağlantı hazırlayamaz, sayfa yenilenince de ileti yeniden çıkmaz.
            session['kisi_mesaj'] = [tg_id, mesaj]
            return redirect(url_for('kisiler.duzenle', tg_id=tg_id))
        except kisi_kisit.Cakisma as e:
            mesaj, durum_kodu = 'Hata: ' + str(e), 409
        except ValueError as e:
            mesaj, durum_kodu = 'Hata: ' + str(e), 400
    else:
        bekleyen = session.get('kisi_mesaj')
        if isinstance(bekleyen, list) and len(bekleyen) == 2 and bekleyen[0] == tg_id:
            session.pop('kisi_mesaj', None)
            mesaj = str(bekleyen[1])[:200] or None
    d = kisi_kisit.durum(c, tg_id)
    bugun = kisi_kisit.bugunku_sayi(c, tg_id)
    kapsam_sql = '' if yonetici else ' AND proje IN (' + _yer(len(kapsam)) + ')'
    k_sql, k_par = ('', []) if yonetici else _kategori_kosulu()
    sayi = c.execute("SELECT SUM(CASE WHEN tarih>=? THEN 1 ELSE 0 END) ay, SUM(CASE WHEN tarih>=? THEN 1 ELSE 0 END) bugun, MAX(tarih) son, COUNT(*) toplam "
                     "FROM kayitlar WHERE ekleyen_id=? AND anahtar LIKE 'tg:%'" + kapsam_sql + k_sql,
                     (kisi_kisit.gun_baslangici(ay_basi=True), kisi_kisit.gun_baslangici(), tg_id, *([] if yonetici else kapsam), *k_par)).fetchone()
    proje_satirlari = [dict(code=p, aktif=p in aktif, kural=d.kurallar.get(p), izinli_mi=d.proje_izinli(p),
                     duzenlenebilir=yonetici or p in kapsam) for p in grid if yonetici or p in kapsam]
    beklenen = str(u.get('ana_proje') or '').upper() or None
    oneri = beklenen if (yonetici and beklenen in aktif and d.izinli != {beklenen}) else None
    ayar = c.execute('SELECT * FROM tg_kisi_ayar WHERE tg_id=?', (tg_id,)).fetchone()
    return render_template('kisi_duzenle.html', u=u, ad=gorunen_ad(u), d=d, surum=d.surum, yonetici=yonetici, kapsam=kapsam,
                           proje_satirlari=proje_satirlari, beklenen=beklenen if (yonetici or beklenen in kapsam) else None, oneri=oneri,
                           bugun=bugun, sayi=dict(sayi) if sayi else {}, son_goreli=_goreli(sayi['son'] if sayi else None),
                           durum_cipleri=_durum_cipleri(u, {'askida': d.askida}), gecmis=_gecmis(c, tg_id, yonetici, kapsam),
                           mesaj=mesaj, ayar=dict(ayar) if ayar else None, GUNLUK_SINIR_EN_COK=kisi_kisit.GUNLUK_SINIR_EN_COK), durum_kodu


def kaydet(app, panel_modulu=None):
    """panel.py'den çağrılır: blueprint, İşlem Geçmişi adları ve şablon yardımcısı (menü bağlantısı)."""
    global _PANEL
    if panel_modulu is not None:
        _PANEL = panel_modulu
    panel = _panel()
    app.register_blueprint(bp)
    for k, v in ISLEM_ADLARI.items():
        panel.ISLEM_ADLARI.setdefault(k, v)
    for k, v in DENETIM_ADLARI.items():
        panel.DENETIM_ADLARI.setdefault(k, v)
    for k, v in ALAN_ADLARI.items():
        panel.DENETIM_ALAN_ADLARI.setdefault(k, v)

    @app.context_processor
    def _kisiler_menu():
        try:
            return {'kisiler_menu': erisebilir_mi()}
        except Exception:
            return {'kisiler_menu': False}
