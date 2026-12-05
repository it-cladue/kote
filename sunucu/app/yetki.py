"""Kanonik sahip / süperadmin veya açık, sonlu proje izinleri. Hatalı kural fail-closed.

2.4.0: 'sahip' (sistem sahibi) süperadminin üstündedir: admin=True + sahip=True. Süperadminleri, API anahtarlarını ve
erişim (IP) sınırını yalnız sahip yönetir. Saklanan metin tam olarak 'sahip'tir (eş anlamlılar kanonikle()'de çevrilir).

2.5.0: üç katman (saklanan değerler değişmedi) — Sahip (sistem sahibi, teknik), Süperadmin (firma yöneticisi; teknik
hiçbir şey görmez) ve proje kullanıcıları (onay hakkı olan: Proje admini; Düzenleyici; Görüntüleyici). Teknik yüzey:
teknik_mi() == sahip_mi()."""
import re

EYLEMLER = ('oku', 'gorsel', 'kt', 'duzenle', 'sil')
TAM = set(EYLEMLER)
_CODE = re.compile(r'^[A-Z0-9_]{1,24}$')
_ROL_KODLARI = ('ADMIN', 'SUPERADMIN', 'SAHIP', 'OWNER')
SAHIP_ES_ANLAMLILAR = ('sahip', 'owner', 'sistem sahibi', 'sistem_sahibi')

# Yalnız sahibin açabileceği uç noktalar (Flask endpoint adları). panel.before() her istekte bakar; panel.sahip_gerekli
# süsleyicisi kullanıldığı ucu buraya kendiliğinden ekler. Başka modüller kendi uçlarını bu kümeye ekleyebilir.
SAHIP_GEREKLI_EYLEMLER = set()


def _bos(gecerli=True):
    return {'admin': False, 'sahip': False, 'hepsi': None, 'projeler': {}, 'gecerli': gecerli}


def coz(metin):
    result = _bos()
    raw = str(metin or '')
    if not raw:
        return result
    if raw == 'admin':
        result.update(admin=True, hepsi=set(TAM))
        return result
    if raw == 'sahip':
        result.update(admin=True, sahip=True, hepsi=set(TAM))
        return result
    try:
        if raw.strip() != raw or len(raw) > 5000:
            raise ValueError('Kanonik olmayan yetki.')
        for group in re.split(r'[;\s]+', raw):
            if not group:
                continue
            if ':' in group:
                codes, actions = group.split(':', 1)
                actions = actions.split(',')
                if not actions or any(a not in TAM for a in actions):
                    raise ValueError('Geçersiz eylem.')
                allowed = set(actions)
                if 'oku' in allowed:
                    allowed.add('gorsel')
            else:
                codes, allowed = group, set(TAM)
            for code in codes.split(','):
                code = code.upper()
                if not _CODE.fullmatch(code) or code in _ROL_KODLARI:
                    raise ValueError('Geçersiz proje veya rol.')
                result['projeler'].setdefault(code, set()).update(allowed)
    except (ValueError, TypeError):
        return _bos(False)
    return result


def _sade(metin):
    """Rol adı karşılaştırması: Türkçe büyük harfler, büyük-küçük harf ve fazla boşluk önemsizdir."""
    return ' '.join(str(metin or '').replace('İ', 'i').replace('I', 'i').replace('ı', 'i').casefold().split())


def kanonikle(metin, projeler=None):
    # 'superadmin' / 'süperadmin' (büyük-küçük harf fark etmez) 'admin'in eş anlamlısıdır; arayüz ve CLI yardımı süperadmin der.
    # 2.4.0: 'sahip' / 'owner' / 'sistem sahibi' → 'sahip'.
    sade = _sade(metin)
    if sade in ('superadmin', 'süperadmin'):
        metin = 'admin'
    elif sade in SAHIP_ES_ANLAMLILAR:
        metin = 'sahip'
    parsed = coz(metin)
    if not parsed['gecerli'] or (not parsed['admin'] and not parsed['projeler']):
        raise ValueError('Geçerli rol ve en az bir açık proje izni seçin. * veya admin: biçimi kullanılamaz.')
    if parsed['sahip']:
        return 'sahip'
    if parsed['admin']:
        return 'admin'
    if projeler is not None and any(p not in projeler for p in parsed['projeler']):
        raise ValueError('Seçilen projelerden biri tanımlı değil.')
    return ';'.join(p + ':' + ','.join(a for a in EYLEMLER if a in actions)
                    for p, actions in sorted(parsed['projeler'].items()))


def izin(yk, proje, eylem):
    if yk.get('admin'):
        return True
    actions = yk.get('projeler', {}).get(str(proje or '').upper(), set())
    return bool('oku' in actions and eylem in actions)


def izinli_projeler(yk, tum_projeler):
    return [p for p in tum_projeler if izin(yk, p, 'oku')]


# 2.5.6 (M): proje başına isteğe bağlı KATEGORİ KAPSAMI (yalnız proje kullanıcıları; sahip/süperadmin hiçbir zaman). Yetki metni
# değişmez; kapsam panel_kullanici_kategori tablosundadır ve istek başında kullanicilar.kategori_kapsami_yukle ile yk'ye eklenir:
#   yk['kategoriler']        = {PROJE: frozenset(saklanan değerler)}  (katalog kodları, '__manuel__', '__bos__')
#   yk['kategori_basliklari'] = {PROJE: frozenset(başlıklar)}        (etkin kategorilerin görünen adları, 'Manuel kayıt', '(boş)')
# Kapsamı olmayan projede (anahtar yok) bütün kategoriler görünür. Pasif / silinmiş kategori başlıklara girmez (etkisiz).
def kategori_kapsami(yk, proje):
    """Projede görülebilen kategori BAŞLIKLARI (frozenset) ya da None (kapsam yok: hepsi). Sahip / süperadmin: None."""
    yk = yk or {}
    if yk.get('admin'):
        return None
    return (yk.get('kategori_basliklari') or {}).get(str(proje or '').upper())


def kategori_izinli(yk, proje, baslik):
    """Kaydın kategori başlığı (kategori_baslik.Harita.baslik: katalog adı, 'Manuel kayıt' ya da '(boş)') kapsamda mı?"""
    kapsam = kategori_kapsami(yk, proje)
    return kapsam is None or baslik in kapsam


def kapsamli_mi(yk):
    """Hesabın en az bir projede kategori kapsamı var mı?"""
    yk = yk or {}
    return not yk.get('admin') and bool(yk.get('kategori_basliklari'))


def _yk(yk_veya_metin):
    return coz(yk_veya_metin) if yk_veya_metin is None or isinstance(yk_veya_metin, str) else yk_veya_metin


def sahip_mi(yk_veya_metin):
    return bool(_yk(yk_veya_metin).get('sahip'))


def teknik_mi(yk_veya_metin):
    """2.5.0: teknik yüzey (Bot, Arşiv, Yedekler, Çalışma ayarları, Sistem durumu, API anahtarları, Erişim sınırı,
    Veri aktarımı, IP verileri, teknik işlem kayıtları) yalnız sahibe açıktır. Bugün sahip_mi ile aynıdır; ayrı ad,
    'teknik mi?' sorusunu tek yerden değiştirebilmek içindir."""
    return sahip_mi(yk_veya_metin)


def yonetici_mi(yk_veya_metin):
    """Süperadmin ya da sahip (admin=True)."""
    return bool(_yk(yk_veya_metin).get('admin'))


def rol_kodu(metin):
    """'sahip' | 'superadmin' | 'proje' — Kullanıcılar sayfası ve onay kuralları için."""
    parsed = coz(metin)
    return 'sahip' if parsed['sahip'] else 'superadmin' if parsed['admin'] else 'proje'


# 2.5.0: yalnız arayüz adları değişti. Süperadmin = firma yöneticisi, Sahip = sistem sahibi (teknik), proje
# kullanıcıları = Proje admini (onay hakkı) / Düzenleyici / Görüntüleyici (hesap etiketi rol_etiketi'nden). ROL_ADLARI['proje']
# rol sınıfının nötr adıdır (onay metinleri); tek tek hesaplar rol_etiketi ile adlandırılır.
ROL_ADLARI = {'sahip': 'Sahip', 'superadmin': 'Süperadmin', 'proje': 'Proje kullanıcısı'}
ROL_ACIKLAMALARI = {'sahip': 'sistem sahibi (teknik)', 'superadmin': 'firma yöneticisi',
                    'proje': 'seçili projelerde, seçili işlemler'}


def rol_alt_etiketi(yk):
    """Yönetim menüsü başlığı: 'Sahip — sistem sahibi (teknik)' / 'Süperadmin — firma yöneticisi'."""
    yk = yk or {}
    kod = 'sahip' if yk.get('sahip') else 'superadmin' if yk.get('admin') else 'proje'
    return '%s — %s' % (ROL_ADLARI[kod], ROL_ACIKLAMALARI[kod])


def rol_etiketi(yk):
    """Başlıktaki rol etiketi; kişinin gerçek yetkisinden türetilir (herkese aynı metin yazılmaz)."""
    yk = yk or {}
    if yk.get('sahip'):
        return 'Sahip'
    if yk.get('admin'):
        return 'Süperadmin'
    projeler = yk.get('projeler') or {}
    if any('kt' in a for a in projeler.values()):
        return 'Proje admini'
    if any('duzenle' in a for a in projeler.values()):
        return 'Düzenleyici'
    return 'Görüntüleyici'


def liste_rol_etiketi(yk):
    """2.6.0-S3 (S3-06): Kullanıcılar listesinin Rol sütunu. Projeler sütunundaki grup adlarıyla aynı kaynaktan (kisa_seviye_adi):
    hesabın en güçlü proje seviyesi ('Proje admini', 'Onay + Düzenleme', 'Onay', 'Düzenleyici', 'Görüntüleyici'); hiç projesi
    olmayan proje kullanıcısında 'Proje yetkisi yok'. Başlıktaki rol etiketi (rol_etiketi) değişmez."""
    yk = yk or {}
    if yk.get('sahip') or yk.get('admin'):
        return rol_etiketi(yk)
    projeler = yk.get('projeler') or {}
    if not projeler:
        return 'Proje yetkisi yok'
    en_guclu = max(projeler.values(), key=seviye_gucu)
    return kisa_seviye_adi(en_guclu)


# 2.5.1 (I): Kullanıcılar sayfasındaki hazır yetki seviyeleri (proje başına tek seçim). Okuma ve görsel her seviyede vardır
# (formdaki eski kural); seviyeler yalnız ek eylemleri belirler. Etiketler rol_etiketi ile birebir aynıdır: bir hesabın bütün
# projeleri aynı hazır seviyedeyse Rol sütununda da o ad görünür. Hiçbir hazır seviyeye uymayan izin 'ozel' sayılır.
SEVIYELER = (('goruntuleyici', 'Görüntüleyici'), ('duzenleyici', 'Düzenleyici'), ('proje_admini', 'Proje admini'))
SEVIYE_EYLEMLERI = {'goruntuleyici': frozenset(), 'duzenleyici': frozenset({'duzenle'}),
                    'proje_admini': frozenset({'kt', 'duzenle', 'sil'})}
SEVIYE_ADLARI = dict(SEVIYELER, ozel='Özel')
EK_EYLEMLER = ('kt', 'duzenle', 'sil')  # seçilebilen eylemler; 'oku' ve 'gorsel' her seçili projede kendiliğinden verilir


def proje_seviyesi(eylemler):
    """Bir projedeki eylem kümesinin hazır seviyesi: 'goruntuleyici' | 'duzenleyici' | 'proje_admini' | 'ozel'."""
    ek = frozenset(eylemler or ()) & frozenset(EK_EYLEMLER)
    for kod, kume in SEVIYE_EYLEMLERI.items():
        if ek == kume:
            return kod
    return 'ozel'


# 2.5.7 (O): Kullanıcılar listesinde projeler seviyeye göre gruplanır; grubun başındaki KISA ad. Hazır seviyeler kendi adıyla,
# hazır seviyeye uymayan izin ek eylemlerin "+" ile birleşimiyle yazılır ("Onay + Düzenleme"). "Özel: …" ön eki yalnız formda
# (seviye seçiminde) kalır; tam metin liste çipinin başlığında (title) durur.
KISA_EYLEM_ADLARI = {'kt': 'Onay', 'duzenle': 'Düzenleme', 'sil': 'Silme'}


def kisa_seviye_adi(eylemler):
    """Liste grubu adı: 'Görüntüleyici' | 'Düzenleyici' | 'Proje admini' | 'Onay + Düzenleme' gibi."""
    seviye = proje_seviyesi(eylemler)
    if seviye != 'ozel':
        return SEVIYE_ADLARI[seviye]
    ek = set(eylemler or ())
    return ' + '.join(KISA_EYLEM_ADLARI[e] for e in EK_EYLEMLER if e in ek)


# Liste grubunun yetki gücü (büyük önce): Onay en güçlü ek eylem, sonra Silme, sonra Düzenleme. Böylece Proje admini (7) >
# Onay + Silme (6) > Onay + Düzenleme (5) > Onay (4) > Düzenleme + Silme (3) > Silme (2) > Düzenleyici (1) > Görüntüleyici (0).
EYLEM_GUCU = {'kt': 4, 'sil': 2, 'duzenle': 1}


def seviye_gucu(eylemler):
    return sum(EYLEM_GUCU[e] for e in set(eylemler or ()) & set(EYLEM_GUCU))


def seviye_gruplari(proje_eylemleri):
    """{KOD: eylemler} → [(kısa ad, [KOD, …]), …]: aynı seviyedeki projeler tek grupta. Sıra: en güçlü seviye önce (Proje
    admini başta; liste hücresi iki satırla sınırlı olduğundan en önemli yetki hep görünür). Grup içindeki kodlar alfabetik."""
    gruplar, guc = {}, {}
    for kod in sorted(proje_eylemleri):
        ad = kisa_seviye_adi(proje_eylemleri[kod])
        gruplar.setdefault(ad, []).append(kod)
        guc[ad] = seviye_gucu(proje_eylemleri[kod])
    return sorted(gruplar.items(), key=lambda g: (-guc[g[0]], g[1][0]))


def seviye_eylemleri(kod):
    """Hazır seviyenin ek eylemleri (kopya küme). 'ozel' ya da bilinmeyen kod ValueError (çağıran ayrıntılı kutulara bakar)."""
    if kod not in SEVIYE_EYLEMLERI:
        raise ValueError('Geçersiz yetki seviyesi.')
    return set(SEVIYE_EYLEMLERI[kod])


def ozet(metin):
    parsed = coz(metin)
    if parsed['sahip']:
        return 'Sahip (sistem sahibi, teknik) — her şey: teknik sayfalar, süperadminler, API anahtarları, erişim sınırı'
    if parsed['admin']:
        return 'Süperadmin (firma yöneticisi) — tüm projeler ve kayıtlar, proje adminleri; teknik sayfalar yok'
    if not parsed['gecerli']:
        return 'Geçersiz eski yetki; projeleri yeniden seçin'
    return '; '.join(p + ': ' + ('tam' if a == TAM else ', '.join(x for x in EYLEMLER if x in a))
                     for p, a in sorted(parsed['projeler'].items())) or 'Proje yetkisi yok'


def eski_wildcardlari_sabitle(conn, codes):
    """Eski açık '*' niyetini yalnız geçiş anındaki projelere çevirir; yeni proje açılmaz."""
    from . import db
    if db.ayar_al(conn, 'rol_gecis_21') == '1':
        return
    codes = [p for p in codes if _CODE.fullmatch(p) and p not in _ROL_KODLARI]
    for user in conn.execute('SELECT kullanici_adi,yetki FROM panel_kullanicilari').fetchall():
        match = re.fullmatch(r'\*(?::([a-z_,]+))?', user['yetki'] or '')
        if not match:
            continue
        actions = set((match.group(1) or ','.join(EYLEMLER)).split(','))
        if not actions.issubset(TAM):
            continue
        if 'oku' in actions:
            actions.add('gorsel')
        explicit = ';'.join(p + ':' + ','.join(a for a in EYLEMLER if a in actions) for p in codes)
        conn.execute('UPDATE panel_kullanicilari SET yetki=?,session_version=session_version+1 WHERE kullanici_adi=?',
                     (explicit, user['kullanici_adi']))
        db.denetim_yaz(conn, 'sunucu-gecis', 'yetki_kanonik', anahtar=user['kullanici_adi'], eski='*', yeni=explicit,
                       hedef_turu='hesap', hedef_id=user['kullanici_adi'])
    db.ayar_yaz(conn, 'rol_gecis_21', '1')


# ---------------------------------------------------------------- 2.6.0-Q: Gyazo yönetimi
def gorsel_yonetimi_mi(yk):
    """2.6.0-Q: Gyazo eylemleri (yükle, yenile, "link hatalı", ekleyenden görsel iste) ve ayrıntılı Gyazo durumu yalnız
    süperadmin ve sahipte (yk['admin']). Proje kullanıcısı (Görüntüleyici, Düzenleyici, Proje admini) yalnız görseli ve
    bağlantıyı görür."""
    try:
        return bool(yk and yk.get('admin'))
    except AttributeError:
        return False
