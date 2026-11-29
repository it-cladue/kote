"""2.5.1 (G) — İnceleme kilidi: bir kaydı biri incelerken başkası o kaydı değiştiremez.

Kural (sade):
- Kayıt penceresi (Kayıtlar, Bekleyen onaylar, bildirim ya da doğrudan bağlantı ile açılan pencere) açıldığında, kayıt üzerinde
  iş görebilen kişi (kaydın projesinde onay, düzenleme ya da silme hakkı olan proje kullanıcısı; süperadmin; sahip) kaydı
  kilitler. Yalnız görüntüleme ('oku') hakkı olan kişi kilit almaz.
- Kilit pencere açık ve sekme görünür olduğu sürece tarayıcının "nabız" isteğiyle (30 saniyede bir) tazelenir. Son nabızdan bu
  yana KILIT_NABIZ_SN saniye (varsayılan 90) geçtiyse kilit "bayat" sayılır: yok gibi davranılır, ilk gelen üzerine yazar.
- Pencere kapanınca, başka kayda geçilince ya da sekme kapanınca kilit hemen bırakılır. Pencerede INCELEME_KILIT_DK dakika
  (varsayılan 10) fare / klavye hareketi olmazsa tarayıcı nabzı keser; unutulan sekmenin kilidi en geç ~90 saniye sonra düşer.
- Başkasının taze kilidi varken onay, onay kaldırma, düzenleme, kategori, görsel bağlantısı, silme, geri alma, projeye taşıma,
  düzeltme talebi uygulama ve Bekleyen onaylar satır onayı 409 ile reddedilir. Yorum / soru ve düzeltme talebi AÇMAK serbesttir.
- Süperadmin ve sahip "Kilidi kaldır" ile kilidi kendilerine alabilir (İşlem Geçmişi'ne 'kilit_kaldir' yazılır). Proje
  adminlerinin böyle bir hakkı yoktur; beklerler.
- Kilit alma / bırakma / nabız İşlem Geçmişi'ne YAZILMAZ (gürültü olur); yalnız 'kilit_kaldir' yazılır.
- 2.5.2: Hareketsizlik sınırı sunucuda da uygulanır (tarayıcı araçlarıyla nabız döngüsü kurana karşı). Tarayıcı, son nabızdan bu
  yana fare / klavye hareketi olduysa nabızla birlikte hareket=1 gönderir; sunucu o anı 'baslangic' alanına yazar (alan artık
  "kilidin alındığı ya da son hareketin bildirildiği an" demektir). Son hareketten bu yana INCELEME_KILIT_DK dakika geçmişse
  hareket=1'siz nabız kilidi tazelemez, kilidi hemen bırakır (yanıtta durgun=True).
- 2.5.2: Bir kişi aynı anda en çok KILIT_EN_COK (3) kaydı kilitleyebilir; yeni bir kilit alınınca kişinin en eski kilitleri
  bırakılır (arayüz tek pencere açar; birkaç sekme için pay bırakılmıştır).

Tablo kayit_kilitleri eklemelidir (mevcut tablolara dokunulmaz); bayrak core_schema_251_kilit. API (/api/v1) ve Excel çıktısı
kilide bakmaz, kilit almaz.
"""
from datetime import datetime, timedelta

from . import db

BAYRAK = 'core_schema_251_kilit'
NABIZ_VARSAYILAN = 90
INCELEME_VARSAYILAN = 10
NABIZ_ARALIGI_SN = 30          # tarayıcı nabzı (KILIT_NABIZ_SN küçükse onun üçte biri)
YOKLAMA_SN = 10                # kilitli kayıtta tarayıcı bu aralıkla bakar
KILIT_EN_COK = 3               # 2.5.2: bir kişinin aynı anda tutabileceği taze kilit sayısı
KALDIRMA_IZI_SN = 15 * 60      # "Kilidiniz X tarafından kaldırıldı" bilgisi bu kadar süre geriye bakar

_ZAMAN = '%Y-%m-%d %H:%M:%S'


def ensure_schema(conn):
    """Eklemeli şema: kayit_kilitleri tablosu ve bayrak. db.baglan() geçiş transaction'ı içinde çağırır."""
    conn.execute('CREATE TABLE IF NOT EXISTS kayit_kilitleri (kayit_id INTEGER PRIMARY KEY, kullanici_adi TEXT NOT NULL, '
                 'ad TEXT, baslangic TEXT NOT NULL, son_nabiz TEXT NOT NULL)')
    if db.ayar_al(conn, BAYRAK) != '1':
        db.ayar_yaz(conn, BAYRAK, '1')


# ---------------------------------------------------------------- ayarlar (yeniden başlatma gerekmez)
def _tam(conn, ad, varsayilan, en_az, en_cok):
    from . import ayarlar
    try:
        deger = int(float(str(ayarlar.deger(ad, conn=conn)).strip()))
    except (TypeError, ValueError, OverflowError):
        return varsayilan
    if deger < en_az:
        return varsayilan
    return min(deger, en_cok)


def nabiz_sn(conn):
    """KILIT_NABIZ_SN: son nabızdan bu yana bu kadar saniye geçen kilit bayattır (varsayılan 90)."""
    return _tam(conn, 'KILIT_NABIZ_SN', NABIZ_VARSAYILAN, 30, 3600)


def inceleme_dk(conn):
    """INCELEME_KILIT_DK: pencerede bu kadar dakika hareket yoksa tarayıcı nabzı keser (varsayılan 10)."""
    return _tam(conn, 'INCELEME_KILIT_DK', INCELEME_VARSAYILAN, 1, 240)


def _simdi():
    return datetime.now()


def _metin(an):
    return an.strftime(_ZAMAN)


def _esik(conn, an=None):
    return _metin((an or _simdi()) - timedelta(seconds=nabiz_sn(conn)))


def _gorunen_ad(conn, kullanici_adi, ad=None):
    if ad:
        return str(ad)
    try:
        r = conn.execute('SELECT ad FROM panel_kullanicilari WHERE kullanici_adi=?', (kullanici_adi,)).fetchone()
    except Exception:
        r = None
    return (r['ad'] if r and r['ad'] else None) or str(kullanici_adi or '')


# ---------------------------------------------------------------- okuma
def satir(conn, kid):
    """Kaydın TAZE kilit satırı (dict) ya da None (yok / bayat)."""
    r = conn.execute('SELECT * FROM kayit_kilitleri WHERE kayit_id=? AND son_nabiz>=?', (int(kid), _esik(conn))).fetchone()
    return dict(r) if r else None


def durum(conn, kid, kullanici_adi=None, satir_=None, oku=True):
    """GET /kayit/<id> ve /kayit/<id>/kilit için: {var, bende, kullanici_adi, ad, kalan_sn, nabiz_sn, inceleme_dk, ...}.
    var: taze kilit var mı (kimin olursa olsun); bende: kilit bu kullanıcının mı."""
    s = satir(conn, kid) if oku else satir_
    nabiz = nabiz_sn(conn)
    sonuc = dict(var=False, bende=False, kullanici_adi=None, ad=None, kalan_sn=0, baslangic=None, nabiz_sn=nabiz,
                 inceleme_dk=inceleme_dk(conn), nabiz_aralik_sn=max(5, min(NABIZ_ARALIGI_SN, nabiz // 3)), yoklama_sn=YOKLAMA_SN)
    if s:
        try:
            gecen = (_simdi() - datetime.strptime(s['son_nabiz'], _ZAMAN)).total_seconds()
        except (TypeError, ValueError):
            gecen = 0
        sonuc.update(var=True, bende=bool(kullanici_adi) and s['kullanici_adi'] == kullanici_adi, kullanici_adi=s['kullanici_adi'],
                     ad=s['ad'] or s['kullanici_adi'], kalan_sn=max(0, int(nabiz - gecen)), baslangic=s['baslangic'])
    return sonuc


def baskasinin(conn, kid, kullanici_adi):
    """Kayıtta BAŞKASININ taze kilidi varsa satırı (dict), yoksa None."""
    s = satir(conn, kid)
    if s and s['kullanici_adi'] != kullanici_adi:
        return s
    return None


def tazeler(conn, ids, haric=None):
    """Liste sayfaları için tek sorgu: {kayit_id: görünen ad} — yalnız taze kilitler; 'haric' kullanıcının kendi kilitleri dahil
    edilmez (kendi açtığı kaydın satırında "siz inceliyorsunuz" rozeti gerekmez)."""
    ids = [int(x) for x in ids if x is not None]
    if not ids:
        return {}
    sonuc = {}
    esik = _esik(conn)
    for i in range(0, len(ids), 500):
        parca = ids[i:i + 500]
        for r in conn.execute('SELECT kayit_id,kullanici_adi,ad FROM kayit_kilitleri WHERE son_nabiz>=? AND kayit_id IN (' +
                              ','.join('?' for _ in parca) + ')', [esik, *parca]):
            if haric and r['kullanici_adi'] == haric:
                continue
            sonuc[r['kayit_id']] = r['ad'] or r['kullanici_adi']
    return sonuc


def mesaj(s):
    return 'Bu kaydı şu an %s inceliyor; bitmesini bekleyin.' % ((s or {}).get('ad') or (s or {}).get('kullanici_adi') or 'başka biri')


def denetle(conn, r, kim):
    """Değiştiren işlemlerin ortak denetimi (kayit_islem yardımcıları çağırır): başkasının taze kilidi varsa
    kayit_islem.IslemHatasi(409). r: kayıt satırı (id alanı yeter); kim: işlemi yapanın kullanıcı adı."""
    from .kayit_islem import IslemHatasi
    try:
        kid = r['id']
    except (KeyError, IndexError, TypeError):
        return
    try:
        s = baskasinin(conn, kid, kim)
    except Exception:
        # Tablo yoksa (çok eski bir bağlantı) denetim işlemi engellemez.
        return
    if s:
        raise IslemHatasi(409, mesaj(s), kilit=dict(var=True, bende=False, kullanici_adi=s['kullanici_adi'], ad=s['ad'] or s['kullanici_adi']))


# ---------------------------------------------------------------- yazma
def al(conn, kid, kullanici_adi, ad=None, yalniz_tazele=False, hareket=False):
    """Kilidi alır ya da tazeler (nabız). Başkasının taze kilidi varsa dokunmaz. Dönüş: durum() sözlüğü (+ 'alindi').
    Başkası kilidi 'Kilidi kaldır' ile bu kişiden aldıysa 'kaldiran' alanı (görünen ad) döner.
    yalniz_tazele=True (tarayıcının 30 sn'lik nabzı): yalnız kişinin VAR OLAN taze kilidini tazeler, yeni kilit açmaz. Böylece sekme
    kapanırken yoldaki bir nabız, sendBeacon ile bırakılmış kilidi yeniden kuramaz (kilit 90 sn boyunca boşuna durmaz).
    hareket=True (2.5.2): tarayıcı son nabızdan bu yana fare / klavye hareketi bildirdi; 'baslangic' şimdiye çekilir. hareket'siz
    nabızda son hareketten bu yana INCELEME_KILIT_DK dakika geçtiyse kilit bırakılır (durgun=True). Yeni kilit alınınca kişinin
    KILIT_EN_COK'tan fazla kilidi kalmaz (en eskileri bırakılır)."""
    ad = _gorunen_ad(conn, kullanici_adi, ad)
    simdi = _simdi()
    an = _metin(simdi)
    with db.transaction(conn):
        mevcut = conn.execute('SELECT * FROM kayit_kilitleri WHERE kayit_id=?', (int(kid),)).fetchone()
        taze = bool(mevcut) and mevcut['son_nabiz'] >= _esik(conn)
        if taze and mevcut['kullanici_adi'] != kullanici_adi:
            sonuc = durum(conn, kid, kullanici_adi, satir_=dict(mevcut), oku=False)
            sonuc['alindi'] = False
            kaldiran = _kaldiran(conn, kid, kullanici_adi, mevcut['kullanici_adi'])
            if kaldiran:
                sonuc['kaldiran'] = kaldiran
            return sonuc
        if yalniz_tazele and not (taze and mevcut['kullanici_adi'] == kullanici_adi):
            sonuc = durum(conn, kid, kullanici_adi, satir_=None, oku=False)
            sonuc['alindi'] = False
            return sonuc
        kendi = taze and mevcut['kullanici_adi'] == kullanici_adi
        if kendi and yalniz_tazele and not hareket:
            try:
                durgun = (simdi - datetime.strptime(mevcut['baslangic'], _ZAMAN)).total_seconds() > inceleme_dk(conn) * 60
            except (TypeError, ValueError):
                durgun = False
            if durgun:
                # Sunucu tarafı hareketsizlik sınırı: yalnız nabızla kilit uzatılamaz; kilit hemen bırakılır.
                conn.execute('DELETE FROM kayit_kilitleri WHERE kayit_id=? AND kullanici_adi=?', (int(kid), kullanici_adi))
                sonuc = durum(conn, kid, kullanici_adi, satir_=None, oku=False)
                sonuc.update(alindi=False, durgun=True)
                return sonuc
        baslangic = mevcut['baslangic'] if (kendi and not hareket) else an
        conn.execute('INSERT INTO kayit_kilitleri(kayit_id,kullanici_adi,ad,baslangic,son_nabiz) VALUES(?,?,?,?,?) '
                     'ON CONFLICT(kayit_id) DO UPDATE SET kullanici_adi=excluded.kullanici_adi,ad=excluded.ad,'
                     'baslangic=excluded.baslangic,son_nabiz=excluded.son_nabiz', (int(kid), kullanici_adi, ad, baslangic, an))
        if not kendi:
            # Kilit sayısı sınırı: kişinin bu kayıt dışındaki kilitlerinden en yeni KILIT_EN_COK-1 tanesi kalır.
            conn.execute('DELETE FROM kayit_kilitleri WHERE kullanici_adi=? AND kayit_id<>? AND kayit_id NOT IN ('
                         'SELECT kayit_id FROM kayit_kilitleri WHERE kullanici_adi=? AND kayit_id<>? AND son_nabiz>=? '
                         'ORDER BY son_nabiz DESC, kayit_id DESC LIMIT ?)',
                         (kullanici_adi, int(kid), kullanici_adi, int(kid), _esik(conn, simdi), KILIT_EN_COK - 1))
        satir_ = dict(kayit_id=int(kid), kullanici_adi=kullanici_adi, ad=ad, baslangic=baslangic, son_nabiz=an)
    sonuc = durum(conn, kid, kullanici_adi, satir_=satir_, oku=False)
    sonuc['alindi'] = True
    return sonuc


def _kaldiran(conn, kid, kullanici_adi, yeni_sahip):
    """Bu kişinin kilidini yakın zamanda yeni_sahip 'Kilidi kaldır' ile aldıysa yeni sahibin görünen adı."""
    esik = _metin(_simdi() - timedelta(seconds=KALDIRMA_IZI_SN))
    r = conn.execute("SELECT kullanici FROM denetim WHERE islem='kilit_kaldir' AND hedef_id=? AND eski=? AND kullanici=? AND zaman>=? "
                     'ORDER BY id DESC LIMIT 1', (str(int(kid)), str(kullanici_adi), str(yeni_sahip), esik)).fetchone()
    return _gorunen_ad(conn, yeni_sahip) if r else None


def birak(conn, kid, kullanici_adi):
    """Kişinin kendi kilidini bırakır (başkasınınkine dokunmaz). Dönüş: silindiyse True."""
    with db.transaction(conn):
        return conn.execute('DELETE FROM kayit_kilitleri WHERE kayit_id=? AND kullanici_adi=?', (int(kid), kullanici_adi)).rowcount > 0


def kaldir(conn, r, kim, ad=None, ip=None):
    """Süperadmin / sahip: başkasının taze kilidini kaldırır ve kilidi kendisine alır (aynı transaction). İşlem Geçmişi'ne
    'kilit_kaldir' (eski = kilit sahibinin kullanıcı adı, açıklama = sahibinin görünen adı) yazılır. Dönüş: (eski satır|None, durum)."""
    kid = int(r['id'])
    with db.transaction(conn):
        s = baskasinin(conn, kid, kim)
        if s:
            conn.execute('DELETE FROM kayit_kilitleri WHERE kayit_id=?', (kid,))
            db.denetim_yaz(conn, kim, 'kilit_kaldir', r['proje'], r['anahtar'], eski=s['kullanici_adi'], yeni=kim, ip=ip,
                           hedef_turu='kayit', hedef_id=kid,
                           aciklama='%s adlı kişinin inceleme kilidi kaldırıldı.' % (s['ad'] or s['kullanici_adi']))
        yeni = al(conn, kid, kim, ad)
    return s, yeni


ISLEM_ADLARI = {'kilit_kaldir': 'İnceleme kilidini kaldırdı'}
DENETIM_ADLARI = {'kilit_kaldir': 'İnceleme kilidi kaldırma'}


# ---------------------------------------------------------------- web uçları
def kaydet(app, panel):
    """panel.py'den çağrılır. Uçlar (hepsi oturum ister; POST'lar CSRF ister — X-CSRF başlığı ya da gövdede csrf alanı):
      POST /kayit/<id>/kilit          kilidi al / tazele. Gövdede nabiz=1 (30 sn'lik nabız) varsa yalnız var olan kendi kilidini
                                      tazeler, yeni kilit açmaz. hareket=1: son nabızdan beri fare / klavye hareketi oldu (2.5.2). Yalnız görüntüleyen kişi için kilit alınmaz (alindi=False).
      GET  /kayit/<id>/kilit          durum (kilitli kayıtta tarayıcı 10 sn'de bir bakar).
      POST /kayit/<id>/kilit-birak    kendi kilidini bırak (pencere kapanınca; sekme kapanınca navigator.sendBeacon ile).
      POST /kayit/<id>/kilit-kaldir   süperadmin / sahip: başkasının kilidini kaldırır, kilidi kendisi alır (İşlem Geçmişi)."""
    from flask import g, jsonify, request

    def _ad():
        return g.k.get('ad') or g.k['kullanici_adi']

    def kilit_al(kid):
        c = panel.baglanti()
        r = panel._kayit_al(kid, 'oku')
        if not panel.kilit_olur(r['proje']):
            d = durum(c, kid, g.k['kullanici_adi'])
            d['alindi'] = False
            return jsonify(ok=True, kilit=d, kilit_olur=False)
        nabiz = str(request.form.get('nabiz') or (request.get_json(silent=True) or {}).get('nabiz') or '') == '1'
        hareket = str(request.form.get('hareket') or (request.get_json(silent=True) or {}).get('hareket') or '') == '1'
        return jsonify(ok=True, kilit=al(c, kid, g.k['kullanici_adi'], _ad(), yalniz_tazele=nabiz, hareket=hareket), kilit_olur=True)

    def kilit_durumu(kid):
        panel._kayit_al(kid, 'oku')
        return jsonify(ok=True, kilit=durum(panel.baglanti(), kid, g.k['kullanici_adi']))

    def kilit_birak(kid):
        # Kayıt silinmiş / yetki değişmiş olsa da kişi kendi kilidini bırakabilir (yalnız kendi satırı silinir).
        birakildi = birak(panel.baglanti(), kid, g.k['kullanici_adi'])
        return jsonify(ok=True, birakildi=birakildi)

    def kilit_kaldir(kid):
        if not g.yk.get('admin'):
            panel._json_hata(403, 'İnceleme kilidini yalnız süperadmin ya da sahip kaldırabilir; kilit kalkana kadar bekleyin.')
        c = panel.baglanti()
        r = panel._kayit_al(kid, 'oku')
        eski, yeni = kaldir(c, r, g.k['kullanici_adi'], _ad(), panel.ip())
        if eski:
            m = '%s adlı kişinin kilidi kaldırıldı; kayıt artık sizde.' % (eski['ad'] or eski['kullanici_adi'])
        else:
            m = 'Kayıtta başkasının kilidi yoktu; kayıt sizde.'
        return jsonify(ok=True, kilit=yeni, kaldirildi=bool(eski), mesaj=m)

    giris = panel.giris_gerekli
    for yol, ad, islev, yontem in (
            ('/kayit/<int:kid>/kilit', 'kayit_kilit_al', kilit_al, ['POST']),
            ('/kayit/<int:kid>/kilit', 'kayit_kilit_durum', kilit_durumu, ['GET']),
            ('/kayit/<int:kid>/kilit-birak', 'kayit_kilit_birak', kilit_birak, ['POST']),
            ('/kayit/<int:kid>/kilit-kaldir', 'kayit_kilit_kaldir', kilit_kaldir, ['POST'])):
        app.add_url_rule(yol, ad, giris(islev), methods=yontem)
    panel.ISLEM_ADLARI.update(ISLEM_ADLARI)
    panel.DENETIM_ADLARI.update(DENETIM_ADLARI)
