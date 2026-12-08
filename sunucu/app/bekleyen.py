"""2.5.0 (Takım D) — Bekleyen onaylar: tek sayfa, tek ölçü, sakin hatırlatma.

Ölçü: kaydın başlangıcından (hatirlatma.BASLANGIC_SQL: ilk görülme, yoksa tarih, yoksa güncelleme) bu yana GEÇEN SÜRE (saniye).
Bant sınırları tam saatlerle: 24 saatten az = Bugün; 24 saat ile 72 saat arası = 1–2 gün; 72 saat ile 7 gün arası = 3–6 gün;
7 gün (168 saat) ve üzeri = 7+ gün. Tam 24 saat '1–2 gün', tam 72 saat '3–6 gün', tam 168 saat '7+ gün' bandındadır.
Ana sayfa kartı, /bekleyen sayfası, zildeki satır, günlük hatırlatma ve Kayıtlar'daki "Bekleme süresi" süzgeci hep bu ölçüyü kullanır.

Kapsam: proje admini (projede açık 'kt' hakkı) yalnız kendi onay projelerini, süperadmin / sahip bütün projeleri görür ve onaylayabilir.
Görüntüleyici (yalnız 'oku') bu sayfada iş göremez.

Kişi tercihi (bekleyen_tercih tablosu): 'gunluk' (günde bir, 09:30), '2saat' (2 saatte bir özet), 'gun_sonu' (gün sonunda), 'hic'.
Satır yoksa varsayılan: süperadmin / sahip 'gun_sonu', proje adminleri HATIRLATMA_VARSAYILAN (varsayılan 'gunluk').
"""
import sys
from datetime import datetime

from flask import Blueprint, abort, flash, g, jsonify, redirect, render_template, request, url_for

from . import db, yetki

BAYRAK = 'core_schema_250_bekleyen'
GUN = 86400
# (kod, ad, alt sınır sn, üst sınır sn) — en eskiden en yeniye (sayfa ve kart bu sırayla gösterir)
BANTLAR = (('7+', '7+ gün', 7 * GUN, None), ('3-6', '3–6 gün', 3 * GUN, 7 * GUN),
           ('1-2', '1–2 gün', GUN, 3 * GUN), ('bugun', 'Son 24 saat', 0, GUN))
# 2.6.0-S2 (S2-04): en yeni bandın adı 'Son 24 saat' ('Bugün' ana sayfada ve Kişiler'de takvim günü demektir; bant ise 24 saatlik
# süredir, dünkü kayıt da bu banda düşebilir). Kod ('bugun') adreslerde ve süzgeçte aynı kalır.
BANT_ADLARI = {k: ad for k, ad, _, _ in BANTLAR}
BANT_KODLARI = tuple(k for k, _, _, _ in BANTLAR)
# Kayıtlar "Bekleme süresi" süzgecinde ek seçenek: 3 günden eski (3–6 + 7+)
SUZGEC_BANTLARI = (('bugun', 'Son 24 saat'), ('1-2', '1–2 gün'), ('3-6', '3–6 gün'), ('7+', '7 gün ve üzeri'),
                   ('3+', '3 günden eski'))
ESKI_SN = 3 * GUN       # "M tanesi 3 günden eski"
GUNLUK_ESIK_SN = GUN    # günlük satır yalnız 1 günden eski kayıt varsa gider
GRUP_SINIRI = 100       # sayfada her proje × bekleme bandı için en çok bu kadar satır (en eskiler); fazlası için o bantta not ve
                        # Kayıtlar bağlantısı gösterilir. Sınır bant başına olduğu için hiçbir proje ve bant sayfadan düşmez; sayılar
                        # her zaman sunucudaki gerçek toplamdır (ana sayfa kartı, zil ve menüyle aynı).

TERCIHLER = (('gunluk', 'Günde bir (sabah)'), ('2saat', '2 saatte bir'), ('gun_sonu', 'Gün sonunda'), ('hic', 'Hiç'))
TERCIH_ADLARI = dict(TERCIHLER)

_BASLANGIC = None


def _baslangic_sql():
    global _BASLANGIC
    if _BASLANGIC is None:
        from .hatirlatma import BASLANGIC_SQL
        _BASLANGIC = BASLANGIC_SQL
    return _BASLANGIC


def yas_sql():
    """Geçen süre (tam saniye) ifadesi; tek parametresi 'şimdi' metnidir ('YYYY-AA-GG SS:DD:SS', sunucu yerel saati).
    strftime('%s') tam sayı verdiği için 24/72/168 saat sınırlarında kayan nokta hatası olmaz."""
    return "(CAST(strftime('%s',?) AS INTEGER)-CAST(strftime('%s'," + _baslangic_sql() + ") AS INTEGER))"


def bant_case(kolon='yas'):
    return ("CASE WHEN {k} IS NULL OR {k}<{g1} THEN 'bugun' WHEN {k}<{g3} THEN '1-2' WHEN {k}<{g7} THEN '3-6' ELSE '7+' END"
            .format(k=kolon, g1=GUN, g3=3 * GUN, g7=7 * GUN))


def bant_kodu(saniye):
    if saniye is None or saniye < GUN:
        return 'bugun'
    if saniye < 3 * GUN:
        return '1-2'
    if saniye < 7 * GUN:
        return '3-6'
    return '7+'


def bant_sql(kod, an_s):
    """Kayıtlar süzgeci için (sql, params): seçilen bant (ya da '3+'); geçersiz kod → None."""
    sinirlar = {'bugun': (None, GUN), '1-2': (GUN, 3 * GUN), '3-6': (3 * GUN, 7 * GUN), '7+': (7 * GUN, None), '3+': (3 * GUN, None)}
    if kod not in sinirlar:
        return None
    alt, ust = sinirlar[kod]
    parca, par = [], []
    if alt is not None:
        parca.append(yas_sql() + '>=?'); par += [an_s, alt]
    if ust is not None:
        parca.append('(' + yas_sql() + '<? OR ' + _baslangic_sql() + ' IS NULL)'); par += [an_s, ust]
    return '(' + ' AND '.join(parca) + ')', par


def an_metni(an=None):
    return (an or datetime.now()).strftime('%Y-%m-%d %H:%M:%S')


def sure_metni(saniye):
    """'10 gün', '5 saat', '45 dakika' (en eskisi … için)."""
    saniye = max(0, int(saniye or 0))
    if saniye >= GUN:
        return '%d gün' % (saniye // GUN)
    if saniye >= 3600:
        return '%d saat' % (saniye // 3600)
    return '%d dakika' % max(1, saniye // 60)


def ozet_cumlesi(toplam, eski, en_eski_sn, sahip='Onayınızı'):
    """Zil satırı, günlük hatırlatma, 2 saatlik özet ve gün sonu için ortak cümle:
    'Onayınızı bekleyen 24 kayıt var; 11 tanesi 3 günden eski (en eskisi 10 gün).'"""
    metin = '%s bekleyen %d kayıt var' % (sahip, toplam)
    ek = 'en eskisi %s' % sure_metni(en_eski_sn) if en_eski_sn is not None else ''
    if eski:
        metin += '; %d tanesi 3 günden eski' % eski
    return metin + (' (%s).' % ek if ek else '.')


# ---------------------------------------------------------------- kapsam ve tercih
def acik_kt(yk, proje):
    """Projede AÇIK onay hakkı (süperadmin/sahip sayılmaz; yetki.izin() yerine): kayıt başına hatırlatma ve 'proje admini' listesi."""
    haklar = (yk.get('projeler') or {}).get(str(proje or '').upper(), set())
    return 'oku' in haklar and 'kt' in haklar


def kapsam(yk, izinli):
    """Bekleyen onaylar kapsamı: süperadmin/sahip görebildiği bütün projeler; diğerleri açık 'kt' hakkı olan projeler."""
    if not yk:
        return []
    if yk.get('admin'):
        return list(izinli)
    return [p for p in izinli if acik_kt(yk, p)]


def varsayilan_tercih(yk, ayar_varsayilan='gunluk'):
    if yk.get('admin'):
        return 'gun_sonu'
    return ayar_varsayilan if ayar_varsayilan in TERCIH_ADLARI else 'gunluk'


def tercih_al(conn, ad, yk, ayar_varsayilan='gunluk'):
    ensure_schema(conn)
    r = conn.execute('SELECT hatirlatma FROM bekleyen_tercih WHERE kullanici_adi=?', (ad,)).fetchone()
    if r and r['hatirlatma'] in TERCIH_ADLARI:
        return r['hatirlatma']
    return varsayilan_tercih(yk, ayar_varsayilan)


def tercihler(conn):
    """{kullanıcı adı: tercih} — yalnız kişinin kendisinin seçtikleri (varsayılanlar dahil değil)."""
    ensure_schema(conn)
    return {r['kullanici_adi']: r['hatirlatma'] for r in conn.execute('SELECT kullanici_adi,hatirlatma FROM bekleyen_tercih')
            if r['hatirlatma'] in TERCIH_ADLARI}


def tercih_yaz(conn, ad, deger, ip=None):
    if deger not in TERCIH_ADLARI:
        raise ValueError('Geçersiz seçim.')
    ensure_schema(conn)
    with db.transaction(conn):
        eski = conn.execute('SELECT hatirlatma FROM bekleyen_tercih WHERE kullanici_adi=?', (ad,)).fetchone()
        conn.execute('INSERT INTO bekleyen_tercih(kullanici_adi,hatirlatma,guncelleme) VALUES(?,?,?) '
                     'ON CONFLICT(kullanici_adi) DO UPDATE SET hatirlatma=excluded.hatirlatma,guncelleme=excluded.guncelleme',
                     (ad, deger, db.simdi()))
        if not eski or eski['hatirlatma'] != deger:
            db.denetim_yaz(conn, ad, 'hatirlatma_tercih', eski=eski['hatirlatma'] if eski else None, yeni=deger, ip=ip,
                           hedef_turu='hesap', hedef_id=ad)


# ---------------------------------------------------------------- şema ve göç
_HAZIR = set()


def ensure_schema(conn):
    """Eklemeli şema: bekleyen_tercih tablosu. Bayrak ilk kez yazılırken eski kayıt başına hatırlatma satırları okundu sayılır
    (zil yeni tek satırın yanında yüzlerce eski satır göstermesin; satırlar silinmez, Bildirimler sayfasında kalır)."""
    try:
        anahtar = conn.execute('PRAGMA database_list').fetchone()[2] or id(conn)
    except Exception:
        anahtar = id(conn)
    if anahtar in _HAZIR:
        return
    conn.execute('CREATE TABLE IF NOT EXISTS bekleyen_tercih (kullanici_adi TEXT PRIMARY KEY,hatirlatma TEXT NOT NULL,'
                 'guncelleme TEXT)')
    if db.ayar_al(conn, BAYRAK) != '1':
        goc(conn)
    if anahtar != '':
        _HAZIR.add(anahtar)


def goc(conn):
    """2.5.0 göçü (bir kez): okunmamış eski hatırlatma satırları okundu olur. Dönüş: okundu sayılan satır."""
    sahip = not conn.in_transaction
    if sahip:
        conn.execute('BEGIN IMMEDIATE')
    try:
        n = conn.execute("UPDATE mesaj_bildirimleri SET okundu=1 WHERE tur='hatirlatma' AND okundu=0 AND ("
                         "olay LIKE 'hatirlatma:%' OR olay LIKE 'hatirlatma-ozet:%' OR olay LIKE 'hatirlatma-saat:%' "
                         "OR olay LIKE 'hatirlatma-saat-ozet:%' OR olay LIKE 'bekleyen-ozet:%' OR olay LIKE 'gun-sonu:%')").rowcount
        db.ayar_yaz(conn, BAYRAK, '1')
        if sahip:
            conn.execute('COMMIT')
    except BaseException:
        if sahip:
            conn.execute('ROLLBACK')
        raise
    return n


# ---------------------------------------------------------------- sorgular
def _yer(liste):
    return ','.join('?' for _ in liste)


def _ek(ek):
    """2.5.6 (M): isteğe bağlı ek koşul (sql, parametreler) — panelin kategori kapsamı (panel._kapsam_kayit_sql)."""
    return (' AND ' + ek[0], list(ek[1])) if ek and ek[0] else ('', [])


def ozet(conn, projeler, an=None, ek=None):
    """TEK GROUP BY (proje, bant). Dönüş: toplam, bantlar {kod: n}, eski (≥3 gün), en_eski_sn, en_eski_bant,
    projeler {p: {toplam, bantlar, eski, yedi, en_eski_sn}}. ek: kategori kapsamı koşulu (2.5.6)."""
    bos = {k: 0 for k in BANT_KODLARI}
    sonuc = dict(toplam=0, bantlar=dict(bos), eski=0, en_eski_sn=None, en_eski_bant=None, projeler={})
    if not projeler:
        return sonuc
    ek_sql, ek_par = _ek(ek)
    sql = ('SELECT proje,' + bant_case() + ' bant,COUNT(*) n,MAX(yas) en_eski FROM (SELECT proje,' + yas_sql() + ' yas FROM kayitlar '
           'WHERE ' + db.BEKLEYEN_SQL + ' AND proje IN (' + _yer(projeler) + ')' + ek_sql + ') GROUP BY proje,bant')
    for r in conn.execute(sql, [an_metni(an), *projeler, *ek_par]):
        p = sonuc['projeler'].setdefault(r['proje'], dict(toplam=0, bantlar=dict(bos), eski=0, yedi=0, en_eski_sn=None))
        p['toplam'] += r['n']; p['bantlar'][r['bant']] += r['n']
        sonuc['toplam'] += r['n']; sonuc['bantlar'][r['bant']] += r['n']
        if r['bant'] in ('3-6', '7+'):
            p['eski'] += r['n']; sonuc['eski'] += r['n']
        if r['bant'] == '7+':
            p['yedi'] += r['n']
        if r['en_eski'] is not None:
            e = max(0, int(r['en_eski']))
            if p['en_eski_sn'] is None or e > p['en_eski_sn']:
                p['en_eski_sn'] = e
            if sonuc['en_eski_sn'] is None or e > sonuc['en_eski_sn']:
                sonuc['en_eski_sn'] = e
    if sonuc['toplam']:
        sonuc['en_eski_bant'] = next(k for k in BANT_KODLARI if sonuc['bantlar'][k])
    return sonuc


def liste(conn, projeler, an=None, sinir=None, ek=None):
    """En eskiden yeniye bekleyen kayıtlar (tam satır + 'yas' saniye + 'bant').
    Sınır proje × bant başınadır (GRUP_SINIRI): her projenin her bandından en eski 'sinir' kayıt gelir."""
    if not projeler:
        return []
    sinir = GRUP_SINIRI if sinir is None else int(sinir)
    ek_sql, ek_par = _ek(ek)
    return conn.execute('SELECT * FROM (SELECT *,ROW_NUMBER() OVER (PARTITION BY proje,bant ORDER BY yas IS NULL,yas DESC,id) bo_sira FROM '
                        '(SELECT *,' + bant_case() + ' bant FROM (SELECT *,' + yas_sql() + ' yas FROM kayitlar WHERE ' + db.BEKLEYEN_SQL + ' '
                        'AND proje IN (' + _yer(projeler) + ')' + ek_sql + '))) WHERE bo_sira<=? ORDER BY yas IS NULL,yas DESC,id',
                        [an_metni(an), *projeler, *ek_par, sinir]).fetchall()


def suzgec_degeri(baslik):
    """2.5.1 (H): Bekleyen onaylar kategori süzgecinin değeri (satırdaki data-kategori, gizli sayılardaki k): katalog adı,
    katalogda olmayan yazımlar için Kayıtlar / Rapor ile aynı kararlı işaret '__manuel__', kategorisizse ''."""
    from . import kategori_baslik as kb
    if not baslik or baslik == kb.BOS:
        return ''
    return kb.MANUEL_DEGER if baslik == kb.MANUEL else baslik


def gosterilmeyenler(conn, projeler, gosterilen, an=None, harita=None, ek=None):
    """Sayfaya sığmayan bekleyenler: [{p, b, k, n}] (proje, bant, kategori başlığı, sayı). gosterilen: {(proje, bant, başlık): n}.
    Sayfa bu sayıları süzgece göre ekler; böylece çipler ve başlıklar hep gerçek toplamı gösterir.
    2.5.1 (H): k kategori başlığının süzgeç değeridir (katalog adı ya da '__manuel__'; kategorisiz ''), satırlardaki data-kategori
    ile aynı (suzgec_degeri)."""
    if not projeler:
        return []
    from . import kategori_baslik as kb
    harita = harita or kb.baslik_haritasi(conn)
    ek_sql, ek_par = _ek(ek)
    sql = ('SELECT proje,bant,kategori,kategori_code,COUNT(*) n FROM (SELECT proje,COALESCE(kategori,\'\') kategori,'
           'COALESCE(kategori_code,\'\') kategori_code,' + bant_case() + ' bant FROM '
           '(SELECT proje,kategori,kategori_code,' + yas_sql() + ' yas FROM kayitlar WHERE ' + db.BEKLEYEN_SQL + ' AND proje IN (' + _yer(projeler) + ')'
           + ek_sql + ')) GROUP BY proje,bant,kategori,kategori_code')
    toplam = {}
    for r in conn.execute(sql, [an_metni(an), *projeler, *ek_par]):
        anahtar = (r['proje'], r['bant'], suzgec_degeri(harita.baslik(r['kategori'], r['kategori_code'])))
        toplam[anahtar] = toplam.get(anahtar, 0) + r['n']
    sonuc = []
    for (p, bant, k), n in toplam.items():
        kalan = n - gosterilen.get((p, bant, k), 0)
        if kalan > 0:
            sonuc.append(dict(p=p, b=bant, k=k, n=kalan))
    return sonuc


def proje_adminleri(conn, projeler, an=None):
    """{proje: [görünen ad, …]} — projede açık onay hakkı olan etkin ve kilitli olmayan kullanıcılar (süperadmin özetinin
    'Onay yetkilileri' sütunu). 2.6.0-S2 (S2-03): kilidi süren hesap (kilit_bitis > şimdi) listelenmez; kullanıcı adı yerine
    görünen ad (yoksa kullanıcı adı) yazılır; sıra görünen ada göre."""
    sonuc = {p: [] for p in projeler}
    simdi = an_metni(an)
    for u in conn.execute('SELECT kullanici_adi,ad,yetki,kilit_bitis FROM panel_kullanicilari WHERE aktif=1 ORDER BY kullanici_adi'):
        if u['kilit_bitis'] and u['kilit_bitis'] > simdi:
            continue
        yk = yetki.coz(u['yetki'])
        for p in projeler:
            if acik_kt(yk, p):
                sonuc[p].append((u['ad'] or u['kullanici_adi']).strip() or u['kullanici_adi'])
    for p in sonuc:
        sonuc[p].sort(key=str.casefold)
    return sonuc


def ozet_satirlarini_kapat(conn, ad):
    """Kişinin onay kapsamında bekleyen kalmayınca okunmamış günlük ('gunluk:') ve 2 saatlik ('bekleyen-ozet:') satırları okundu olur:
    zil rozetinde artık doğru olmayan bir sayı kalmasın. Gün sonu satırı (o günün tarihli özeti) kalır; zilde normal satır görünür."""
    if not conn.execute("SELECT 1 FROM mesaj_bildirimleri WHERE kullanici_adi=? AND tur='hatirlatma' AND okundu=0 AND "
                        "(olay LIKE 'gunluk:%' OR olay LIKE 'bekleyen-ozet:%') LIMIT 1", (ad,)).fetchone():
        return 0
    with db.transaction(conn):
        return conn.execute("UPDATE mesaj_bildirimleri SET okundu=1 WHERE kullanici_adi=? AND tur='hatirlatma' AND okundu=0 AND "
                            "(olay LIKE 'gunluk:%' OR olay LIKE 'bekleyen-ozet:%')", (ad,)).rowcount


def zil_satiri(conn, yk, izinli, an=None, ad=None, ek=None):
    """Zildeki tek sabit satır (yoksa None): {toplam, eski, en_eski_gun, bantlar, metin, url}.
    ad verilirse ve kapsamda bekleyen kalmadıysa kişinin eskiyen özet satırları okundu sayılır (ozet_satirlarini_kapat)."""
    kps = kapsam(yk, izinli)
    if not kps:
        return None
    o = ozet(conn, kps, an, ek)
    if not o['toplam']:
        if ad:
            ozet_satirlarini_kapat(conn, ad)
        return None
    return dict(toplam=o['toplam'], eski=o['eski'], en_eski_sn=o['en_eski_sn'], bantlar=o['bantlar'],
                en_eski_metni=sure_metni(o['en_eski_sn']),
                en_eski_gun=(o['en_eski_sn'] or 0) // GUN, metin=ozet_cumlesi(o['toplam'], o['eski'], o['en_eski_sn']),
                url=url_for('bekleyen.sayfa', bant='en_eski'))


# ---------------------------------------------------------------- web (blueprint)
bp = Blueprint('bekleyen', __name__)
_PANEL = None


def _panel():
    if _PANEL is not None:
        return _PANEL
    m = sys.modules.get('app.panel') or sys.modules.get('__main__')
    if m is None or not hasattr(m, 'kayit_sozluk'):
        raise RuntimeError('panel modülü kayıtlı değil; bekleyen.kaydet(app, panel) çağrılmalı')
    return m


def _giris(f):
    from functools import wraps

    @wraps(f)
    def sarmal(*a, **kw):
        return _panel().giris_gerekli(f)(*a, **kw)
    return sarmal


def _kategori_secenekleri(c, projeler, degerler):
    """2.5.1 (H): [(değer, ad)] — Kayıtlar / Rapor süzgeciyle aynı sıra: seçili projelerin katalog sırası, sonra diğer katalog
    başlıkları (katalog sırası), en sonda 'Manuel kayıt'."""
    from . import kategori_baslik as kb
    harita = kb.baslik_haritasi(c)
    sira = {kb.anahtar(a): i for i, a in enumerate(kb.proje_katalog_adlari(c, list(projeler)))}
    genel = {kb.anahtar(a): i for i, a in enumerate(harita.sira)}

    def anahtar(v):
        if v == kb.MANUEL_DEGER:
            return (2, 0, '')
        a = kb.anahtar(v)
        return (0, sira[a], '') if a in sira else (1, genel.get(a, len(genel)), v.casefold())
    return [(v, kb.MANUEL if v == kb.MANUEL_DEGER else v) for v in sorted(degerler, key=anahtar)]


@bp.route('/bekleyen', endpoint='sayfa')
@_giris
def sayfa():
    panel = _panel()
    c = panel.baglanti(); yk = g.yk; an = panel._su_an()
    izinli = panel._allowed(); kps = kapsam(yk, izinli)
    ek = panel._kapsam_kayit_sql()  # 2.5.6 (M): kategori kapsamı
    o = ozet(c, kps, an, ek)
    satirlar = liste(c, kps, an, ek=ek)
    etiketler = {p['code']: p['label'] for p in panel._all_project_info()}
    gruplar, kategoriler, sayilan = {}, set(), {}
    from . import kilit
    try:  # 2.5.1 (G): başkasının incelediği satırda "🔒 <ad> inceliyor" rozeti (tek sorgu)
        kilitler = kilit.tazeler(c, [r['id'] for r in satirlar], haric=g.k['kullanici_adi'])
    except Exception:
        kilitler = {}
    for r in satirlar:
        d = panel.kayit_sozluk(r)
        d['kilit_kim'] = kilitler.get(r['id'])
        d['yas_sn'] = max(0, int(r['yas'] or 0)); d['bant'] = r['bant']
        # 2.5.1 (H): süzgeç ve gizli sayılar kategori BAŞLIĞIYLA (katalog adı / '__manuel__'); ham yazım satırda küçük yazıyla.
        d['kategori_deger'] = suzgec_degeri(d.get('kategori_basligi'))
        anahtar = (r['proje'], r['bant'], d['kategori_deger'])
        sayilan[anahtar] = sayilan.get(anahtar, 0) + 1
        if d['kategori_deger']:
            kategoriler.add(d['kategori_deger'])
        grp = gruplar.setdefault(d['proje'], dict(proje=d['proje'], etiket=etiketler.get(d['proje'], d['proje']), renk=d['renk'],
                                                  bantlar={k: [] for k in BANT_KODLARI}))
        grp['bantlar'][d['bant']].append(d)
    sirali = []
    for p, grp in gruplar.items():
        po = o['projeler'].get(p) or {}
        pb = po.get('bantlar') or {}
        grp.update(toplam=po.get('toplam', 0), en_eski_sn=po.get('en_eski_sn') or 0, gosterilen=sum(len(v) for v in grp['bantlar'].values()),
                   bant_listesi=[dict(kod=k, ad=BANT_ADLARI[k], kayitlar=grp['bantlar'][k], toplam=pb.get(k, len(grp['bantlar'][k])),
                                      eksik=max(0, pb.get(k, 0) - len(grp['bantlar'][k])))
                                 for k in BANT_KODLARI if grp['bantlar'][k]])
        sirali.append(grp)
    sirali.sort(key=lambda x: (-x['en_eski_sn'], x['proje']))
    geciken = None
    if yk.get('admin'):
        adminler = proje_adminleri(c, izinli, an)
        geciken = [dict(proje=p, etiket=etiketler.get(p, p), renk=panel.renk(p), adminler=adminler.get(p, []),
                        **{k: (o['projeler'].get(p) or {}).get(k, 0) for k in ('toplam', 'eski', 'yedi')},
                        en_eski_sn=(o['projeler'].get(p) or {}).get('en_eski_sn'))
                   for p in kps]
        geciken.sort(key=lambda x: (-x['yedi'], -x['eski'], -x['toplam'], x['proje']))
    gm = gosterilmeyenler(c, kps, sayilan, an, ek=ek) if o['toplam'] > len(satirlar) else []
    kategoriler.update(x['k'] for x in gm if x['k'])
    return render_template('bekleyen.html', kapsam=kps, ozet=o, gruplar=sirali, bantlar=BANTLAR, kategoriler=_kategori_secenekleri(c, kps, kategoriler),
                           geciken=geciken, eksik=max(0, o['toplam'] - len(satirlar)), sure_metni=sure_metni, grup_siniri=GRUP_SINIRI,
                           gosterilmeyen=gm,
                           damga=panel._degisiklik_damgasi() or '', yonetici=bool(yk.get('admin')))


@bp.route('/bekleyen/ozet.json', endpoint='ozet_json')
@_giris
def ozet_json():
    panel = _panel()
    kps = kapsam(g.yk, panel._allowed())
    o = ozet(panel.baglanti(), kps, panel._su_an(), panel._kapsam_kayit_sql())
    return jsonify(toplam=o['toplam'], bantlar=o['bantlar'], eski=o['eski'], en_eski_sn=o['en_eski_sn'],
                   projeler={p: dict(toplam=v['toplam'], bantlar=v['bantlar']) for p, v in o['projeler'].items()})


@bp.route('/profil/hatirlatma', methods=['POST'], endpoint='tercih')
@_giris
def tercih():
    panel = _panel()
    deger = request.form.get('hatirlatma', '')
    if deger not in TERCIH_ADLARI:
        abort(400)
    tercih_yaz(panel.baglanti(), g.k['kullanici_adi'], deger, ip=panel.ip())
    flash('Bekleyen hatırlatması: %s.' % TERCIH_ADLARI[deger].lower())
    return redirect(url_for('sifre_degistir') + '#bekleyen-hatirlatma')


def _menu_sayisi():
    """Üst menüdeki 'Bekleyen onaylar (N)': kapsam yoksa None (menüde gösterilmez)."""
    if not g.get('k') or g.get('iki_adim_kilit'):
        return None
    if '_bekleyen_menu' not in g:
        try:
            panel = _panel()
            kps = kapsam(g.yk, panel._allowed())
            if not kps:
                g._bekleyen_menu = None
            else:
                yer = _yer(kps)
                ek_sql, ek_par = _ek(panel._kapsam_kayit_sql())
                g._bekleyen_menu = panel.baglanti().execute('SELECT COUNT(*) FROM kayitlar WHERE ' + db.BEKLEYEN_SQL + ' AND proje IN (' + yer + ')'
                                                            + ek_sql, [*kps, *ek_par]).fetchone()[0]
        except Exception:
            g._bekleyen_menu = None
    return g._bekleyen_menu


def _kendi_tercihi():
    """Şifre sayfasındaki 'Bekleyen hatırlatması' kartı (yoksa None). Onay kapsamı olan herkes görür; GUN_SONU_ALICILAR'da adı
    yazan kişi onay yetkisi olmasa da görür (görebildiği projelerin gün sonu özetini alır) ve 'Hiç' ile bunu kapatabilir. Onay
    kapsamı olmayan listedeki kişiye yalnız 'Gün sonunda' ve 'Hiç' gösterilir (diğerleri ona bir şey göndermez)."""
    if not g.get('k'):
        return None
    panel = _panel()
    ad = g.k['kullanici_adi']
    from . import hatirlatma
    a = hatirlatma.ayarlar(panel.AYAR, panel.baglanti())
    listede = ad in (a['gun_sonu_alicilar'] or ())
    onayci = bool(kapsam(g.yk, panel._allowed()))
    if not onayci and not listede:
        return None
    deger = tercih_al(panel.baglanti(), ad, g.yk, a['varsayilan'])
    secenekler = TERCIHLER
    if not onayci:
        secenekler = tuple(x for x in TERCIHLER if x[0] in ('gun_sonu', 'hic'))
        deger = 'hic' if deger == 'hic' else 'gun_sonu'
    return dict(deger=deger, secenekler=secenekler, gun_sonu_listesi=listede, onayci=onayci,
                gunluk_saat=a['gunluk_saat'].strftime('%H:%M') if a['gunluk_saat'] else None,
                gun_sonu=a['gun_sonu'].strftime('%H:%M') if a['gun_sonu'] else None, ozet_saat=a['ozet_saat'])


def kaydet(app, panel_modulu=None):
    """panel.py'den çağrılır: blueprint, menü sayacı, İşlem Geçmişi adları."""
    global _PANEL
    if panel_modulu is not None:
        _PANEL = panel_modulu
    panel = _panel()
    app.register_blueprint(bp)

    @app.context_processor
    def _bekleyen_baglam():
        return dict(bekleyen_menu=_menu_sayisi, bekleyen_tercih=_kendi_tercihi, BEKLEYEN_BANTLARI=SUZGEC_BANTLARI)

    for sozluk, ad in ((panel.ISLEM_ADLARI, 'Bekleyen hatırlatması tercihini değiştirdi'), (panel.DENETIM_ADLARI, 'Hatırlatma tercihi')):
        sozluk.setdefault('hatirlatma_tercih', ad)
