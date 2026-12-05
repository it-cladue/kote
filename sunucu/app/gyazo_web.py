# -*- coding: utf-8 -*-
"""2.6.0-Q — Paneldeki Gyazo yüzeyi: kayıt penceresi rozeti ve eylemleri, ana sayfa uyarısı, Kayıtlar süzgeci, Bot sayfası satırı.

Gyazo eylemleri ve ayrıntılı Gyazo durumu YALNIZ süperadmin ve sahipte (yetki.gorsel_yonetimi_mi). Proje kullanıcısına
(Görüntüleyici, Düzenleyici, Proje admini) rozet, durum, ham hata metni ve eylem hiç gönderilmez; yalnız görsel ve bağlantı.
Yeni uçlar (CSRF genel before_request'te; version_check ve inceleme kilidi burada):
  POST /kayit/<id>/gyazo-hatali       "Gyazo linki hatalı": kayıt 'hatali' olur; sunucuda görsel varsa yenileme işi açılır
  POST /kayit/<id>/gyazo-gorsel-iste  "Ekleyenden görsel iste (Telegram)": ekleyene bot_giden kuyruğundan mesaj
Mevcut /kayit/<id>/gyazo ve /gyazo-durum uçları panel.py'de kalır (aynı rol kuralıyla).
"""
import threading

from flask import g, jsonify, url_for

from . import db, gyazo_oncelik as go, yetki

YETKI_YOK = 'Gyazo işlemleri yalnız süperadmin ve sahipte.'
ANAHTAR_YOK_TITLE = 'Gyazo anahtarı kurulu değil; sahip anahtarı kurup servisleri yeniden başlatınca bekleyenler kendiliğinden yüklenir.'
HATALI_NOTU = go.HATALI_NOTU
_GIZLI = ('gyazo_durum', 'gyazo_deneme', 'gyazo_son_hata', 'gyazo_kontrol', 'gorsel_kopya', 'gorsel2_kopya')
P = None  # ilk kaydedilen panel modülü (istek bağlamı dışı yedek)
_EKLENTI = 'kp_gyazo_panel'


def _p():
    """İsteği karşılayan uygulamanın panel modülü. 'python -m app.panel' (ve testteki runpy provası) panel modülünü ikinci kez
    çalıştırabilir; her uygulama kendi modülüne bağlı kalır (kilit.py'deki kapanış kalıbının eşdeğeri)."""
    try:
        from flask import current_app, has_app_context
        if has_app_context():
            return current_app.extensions.get(_EKLENTI) or P
    except Exception:
        pass
    return P


def yonetici():
    try:
        return yetki.gorsel_yonetimi_mi(g.get('yk'))
    except RuntimeError:  # istek bağlamı yok
        return False


def _yonetici_degilse_403():
    """_kayit_al'dan ÖNCE: proje kullanıcısı kaydın varlığını ya da kilit durumunu bile öğrenmez."""
    if not yonetici():
        _p()._json_hata(403, YETKI_YOK)


# ------------------------------------------------------------------ kayıt sözlüğü / JSON
def sozluk_alanlari(d, row=None):
    """kayit_sozluk sonu: ham Gyazo sütunları ve kopya yolu her zaman çıkarılır; yöneticiye süzülmüş durum, rozet ve
    'sunucu_kopyasi' eklenir. Proje kullanıcısında gyazo_durum, gyazo_son_hata ve sunucu_kopyasi alanları hiç yoktur.
    sunucu_kopyasi API ve veri aktarımıyla aynı ölçüdür (go.sunucu_kopyasi_var: gorsel_dosya ya da gorsel_kopya yazılı)."""
    ham = {k: d.pop(k, None) for k in _GIZLI}
    if not yonetici():
        return d
    from .guvenli_log import text
    d['gyazo_durum'] = ham['gyazo_durum']
    d['gyazo_deneme'] = int(ham['gyazo_deneme'] or 0)
    d['gyazo_son_hata'] = (text(str(ham['gyazo_son_hata']))[:300] or None) if ham['gyazo_son_hata'] else None
    d['sunucu_kopyasi'] = go.sunucu_kopyasi_var(row if row is not None else dict(d, gorsel_kopya=ham['gorsel_kopya']))
    renk, metin = go.rozet(dict(d, gyazo_durum=ham['gyazo_durum'], gyazo_deneme=ham['gyazo_deneme'], gyazo_son_hata=ham['gyazo_son_hata']))
    d['gyazo_rozet'] = {'renk': renk, 'metin': metin}
    return d


def json_alanlari(d, r):
    """kayit_json: yönetici değilse gyazo_hazir=False, gyazo_bekliyor=False, gyazo_is=None (başka Gyazo alanı yok)."""
    if not yonetici():
        d.update(gyazo_hazir=False, gyazo_bekliyor=False, gyazo_is=None)
        return d
    from . import bot_bildirim
    d['gyazo_hazir'] = go.anahtar_var()
    try:
        job = _p().baglanti().execute('SELECT * FROM donusum_isleri WHERE record_id=? ORDER BY id DESC LIMIT 1', (r['id'],)).fetchone()
        d['gyazo_bekliyor'] = bool(job and job['durum'] not in ('tamam', 'hata', 'belirsiz', 'iptal') and job['expected_gorsel'] == r['gorsel_dosya'])
        d['gyazo_is'] = _p()._gyazo_result(job, r) if job else None
    except Exception:
        d['gyazo_bekliyor'] = False
        d['gyazo_is'] = None
    d['gyazo_sunucu_gorsel'] = bool(go.sunucu_gorseli(_p().COZUCU, r))
    d['gyazo_tg_ekleyen'] = bool(bot_bildirim.tg_hedef(r))
    d['gyazo_anahtar_yok_title'] = ANAHTAR_YOK_TITLE
    return d


# ------------------------------------------------------------------ uçlar
def _kilit(c, kid):
    from . import kilit
    sahip = kilit.baskasinin(c, kid, g.k['kullanici_adi'])
    if sahip:
        _p()._json_hata(409, kilit.mesaj(sahip), kilit=dict(var=True, bende=False, kullanici_adi=sahip['kullanici_adi'],
                                                          ad=sahip['ad'] or sahip['kullanici_adi']))


def gyazo_hatali(kid):
    _yonetici_degilse_403()
    from . import bot_bildirim
    c = _p().baglanti()
    r = _p()._kayit_al(kid, 'oku')
    _p().version_check(r)
    if r['silindi']:
        _p()._json_hata(400, 'Silinen kayıtta Gyazo işlemi yapılmaz; önce geri alın.')
    yol = go.sunucu_gorseli(_p().COZUCU, r)
    kad = g.k['kullanici_adi']
    pending = False
    with db.transaction(c):
        cur = _p()._kayit_al(kid, 'oku')
        _p().version_check(cur)
        _kilit(c, kid)
        c.execute("UPDATE kayitlar SET gyazo_durum='hatali',gyazo_son_hata=?,gyazo_kontrol=? WHERE id=?", (HATALI_NOTU, db.simdi(), kid))
        gorsel_iste_olur = False
        if yol:
            is_, neden = go.is_ac(c, _p().COZUCU, kid, kad, 'panel', yol=yol)
            if is_:
                pending = True
                mesaj = 'Kayıt "link açılmıyor" olarak işaretlendi; sunucudaki görselden yeni Gyazo bağlantısı oluşturuluyor.'
            elif neden == go.ANAHTAR_YOK:
                mesaj = 'Kayıt "link açılmıyor" olarak işaretlendi. ' + ANAHTAR_YOK_TITLE
            else:
                mesaj = 'Kayıt "link açılmıyor" olarak işaretlendi. ' + neden
        else:
            gorsel_iste_olur = bool(bot_bildirim.tg_hedef(cur))
            mesaj = ('Kayıt "link açılmıyor" olarak işaretlendi. Sunucuda görsel yok; ' +
                     ('"Ekleyenden görsel iste (Telegram)" ile yenisini isteyin.' if gorsel_iste_olur
                      else 'görseli Düzenle ya da düzeltme talebiyle yeniden ekleyin.'))
        db.denetim_yaz(c, kad, 'gyazo_hatali_isaret', cur['proje'], cur['anahtar'], yeni={'yenileme': pending},
                       ip=_p().ip(), hedef_turu='kayit', hedef_id=kid)
        db.degisti(c)
    return jsonify(ok=True, mesaj=mesaj, pending=pending, gorsel_iste_olur=gorsel_iste_olur, damga=_p()._degisiklik_damgasi())


def gyazo_gorsel_iste(kid):
    _yonetici_degilse_403()
    from . import bot_bildirim
    c = _p().baglanti()
    r = _p()._kayit_al(kid, 'oku')
    _p().version_check(r)
    if r['silindi']:
        _p()._json_hata(400, 'Silinen kayıtta Gyazo işlemi yapılmaz; önce geri alın.')
    if not bot_bildirim.tg_hedef(r):
        _p()._json_hata(400, 'Bu kaydı Telegram ile ekleyen biri yok; görseli Düzenle ya da düzeltme talebiyle ekleyin.')
    with db.transaction(c):
        cur = _p()._kayit_al(kid, 'oku')
        _p().version_check(cur)
        _kilit(c, kid)
        bot_bildirim.gorsel_iste_kuyruga(c, cur)
        db.denetim_yaz(c, g.k['kullanici_adi'], 'gyazo_gorsel_iste', cur['proje'], cur['anahtar'], ip=_p().ip(),
                       hedef_turu='kayit', hedef_id=kid)
        db.degisti(c)
    return jsonify(ok=True, mesaj='Ekleyene Telegram\'dan görsel isteği gönderildi. Yanıt gelince kayıt kendiliğinden güncellenir.',
                   damga=_p()._degisiklik_damgasi())


# ------------------------------------------------------------------ Kayıtlar süzgeci, ana sayfa, Bot sayfası
def suzgec_sql(deger):
    return {'bekliyor': "gyazo_durum='bekliyor'", 'hatali': "gyazo_durum='hatali'",
            'kopyasiz': "(link_turu='gyazo' AND gorsel_kopya IS NULL AND gorsel_dosya IS NULL)"}.get(str(deger or '').strip())


def suzgec_olur():
    return bool(g.get('k')) and yonetici()


def ana_uyari():
    """Ana sayfa (yalnız yönetici): 'Gyazo: N kayıt bekliyor, M kayıtta link açılmıyor' ve süzgece bağlantı; ikisi de 0 ise yok."""
    if not suzgec_olur():
        return None
    try:
        o = go.ozet(_p().baglanti())
    except Exception:
        return None
    if not (o['bekliyor'] or o['hatali']):
        return None
    return {'bekliyor': o['bekliyor'], 'hatali': o['hatali'],
            'metin': 'Gyazo: %d kayıt bekliyor, %d kayıtta link açılmıyor' % (o['bekliyor'], o['hatali']),
            'url': url_for('kayitlar', durum='hepsi', donem='hepsi', gyazo='hatali' if o['hatali'] else 'bekliyor')}


def kuyruk_satiri():
    try:
        return go.kuyruk_ozeti(_p().baglanti())
    except Exception:
        return None


def kopya_tetikle(kid):
    """Panelden eklenen Gyazo bağlantılı kayıt: INSERT sonrası, transaction dışında arka planda indirme (istek beklemez).
    Kayıt 10 dakikadan yeni olduğundan yalnız geçici görüntü oluşur; kalıcı kopyayı dakikalık tarama bağlar.
    Test istemcisinde (TESTING) ağ çağrısı yapılmaz."""
    if _p().app.config.get('TESTING') and not _p().app.config.get('GYAZO_TETIK_TEST'):
        return False
    if not go.ayar_acik('GYAZO_KOPYA_OTOMATIK', '1'):
        return False
    cozucu, yol = _p().COZUCU, _p().AYAR['DB']

    def is_():
        conn = None
        try:
            conn = db.baglan(yol)
            cozucu.kalici_kopyala({'id': int(kid)}, conn=conn)
        except Exception:
            pass
        finally:
            if conn is not None:
                conn.close()
    try:
        threading.Thread(target=is_, name='kanit-gyazo-kopya', daemon=True).start()
        return True
    except Exception:
        return False


def kaydet(app, panel):
    global P
    if P is None:
        P = panel
    app.extensions[_EKLENTI] = panel
    app.add_url_rule('/kayit/<int:kid>/gyazo-hatali', 'kayit_gyazo_hatali', panel.giris_gerekli(gyazo_hatali), methods=['POST'])
    app.add_url_rule('/kayit/<int:kid>/gyazo-gorsel-iste', 'kayit_gyazo_gorsel_iste', panel.giris_gerekli(gyazo_gorsel_iste),
                     methods=['POST'])
    app.jinja_env.globals.update(gyazo_ana_uyari=ana_uyari, gyazo_suzgec_olur=suzgec_olur, gyazo_suzgecleri=lambda: go.SUZGECLER,
                                 gyazo_kuyruk_satiri=kuyruk_satiri)
