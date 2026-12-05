"""SQL hesapları: hash'li parola, kalıcı kilit, kanonik rol ve oturum sürümü."""
import re
import secrets
from datetime import datetime, timedelta
from contextlib import contextmanager
from werkzeug.security import generate_password_hash, check_password_hash
from . import db, yetki


@contextmanager
def connection(ayar):
    conn = db.baglan(ayar['DB'])
    try:
        yield conn
    finally:
        conn.close()


def yol(ayar):
    return ayar['DB']


def var_mi(ayar):
    with connection(ayar) as conn:
        return bool(conn.execute('SELECT 1 FROM panel_kullanicilari LIMIT 1').fetchone())


def bul(ayar, ad):
    with connection(ayar) as conn:
        row = conn.execute('SELECT * FROM panel_kullanicilari WHERE kullanici_adi=?', ((ad or '').strip().lower(),)).fetchone()
        return dict(row) if row else None


def hepsi(ayar):
    with connection(ayar) as conn:
        return [dict(r) for r in conn.execute('SELECT * FROM panel_kullanicilari ORDER BY kullanici_adi')]


def _canonical(conn, role):
    codes = [r[0] for r in conn.execute('SELECT code FROM projeler')]
    return yetki.kanonikle(role, codes)


def _iki_adim_zorunlu_dogrula(deger):
    """2.4.2: hesap başına zorunluluk yalnız None (politikaya göre), 0 (zorunlu değil) ya da 1 (zorunlu) olabilir."""
    if deger is None:
        return None
    if deger in (0, 1, False, True) and not isinstance(deger, str):
        return int(deger)
    raise ValueError('İki adımlı doğrulama zorunluluğu için geçersiz değer.')


def iki_adim_zorunlu_adi(deger):
    return {None: 'politikaya göre', 1: 'zorunlu', 0: 'zorunlu değil'}.get(deger, 'politikaya göre')


def ekle(ayar, ad, yetki_metni, sifre, gorunen_ad=None, olusturan=None, ip=None, iki_adim_zorunlu=None, kategoriler=None,
         belirlenen_sifre_sakli=None):
    """iki_adim_zorunlu (2.4.2): None = politikaya göre (CLI / ilk kurulum / doğrudan çağrılar), 0 = zorunlu değil,
    1 = zorunlu. Kullanıcılar sayfasındaki form varsayılan olarak 1 gönderir (kutu işaretli); 0 yalnız süperadmin/sahip
    kutuyu kaldırınca gelir.
    belirlenen_sifre_sakli (2.6.0 R): panelden açılan hesapta şifrenin sifre_kasasi ile şifreli kopyası (sahip görebilsin);
    zaman ve kim (olusturan) birlikte yazılır. Denetim satırına girmez."""
    iki_adim_zorunlu = _iki_adim_zorunlu_dogrula(iki_adim_zorunlu)
    ad = (ad or '').strip().lower()
    if not re.fullmatch(r'[a-z0-9_.]{1,40}', ad):
        raise ValueError('Kullanıcı adı a-z, rakam, nokta/alt çizgi olmalı.')
    if len(sifre or '') < 8:
        raise ValueError('Şifre en az 8 karakter olmalı.')
    hash_value = generate_password_hash(sifre)
    with connection(ayar) as conn, db.transaction(conn):
        role = _canonical(conn, yetki_metni)
        if conn.execute('SELECT 1 FROM panel_kullanicilari WHERE kullanici_adi=?', (ad,)).fetchone():
            raise ValueError('Bu kullanıcı adı zaten var.')
        kapsam = kategori_kapsami_dogrula(conn, role, kategoriler)  # 2.5.6 (M): isteğe bağlı kategori kapsamı
        conn.execute('INSERT INTO panel_kullanicilari(kullanici_adi,ad,sifre_hash,yetki,olusturma,sifre_degistir,iki_adim_zorunlu) VALUES(?,?,?,?,?,1,?)',
                     (ad, (gorunen_ad or ad)[:120], hash_value, role, db.simdi(), iki_adim_zorunlu))
        if belirlenen_sifre_sakli:  # 2.6.0 (R): ayrı UPDATE; session_version / hesap_surumu artmaz
            conn.execute('UPDATE panel_kullanicilari SET belirlenen_sifre_sakli=?,belirlenen_sifre_zaman=?,belirlenen_sifre_kim=? WHERE kullanici_adi=?',
                         (belirlenen_sifre_sakli, db.simdi(), olusturan or 'sunucu-cli', ad))
        yeni = {'ad': gorunen_ad or ad, 'yetki': role, 'aktif': 1, 'iki_adim_zorunlu': iki_adim_zorunlu}
        if kapsam:
            _kapsami_yaz_ham(conn, ad, kapsam)
            yeni['kategoriler'] = _kapsam_json(kapsam)
        db.denetim_yaz(conn, olusturan or 'sunucu-cli', 'kullanici_ekle', anahtar=ad, ip=ip,
                       yeni=yeni,
                       hedef_turu='hesap', hedef_id=ad,
                       aciklama='2FA zorunluluğu: ' + iki_adim_zorunlu_adi(iki_adim_zorunlu))
        db.degisti(conn)


# 2.6.0 (R): belirlenen şifrenin şifreli kopyası (app/sifre_kasasi.py) ve meta alanları. Denetime, şablona ve CLI çıktısına gitmez.
BELIRLENEN_ALANLAR = ('belirlenen_sifre_sakli', 'belirlenen_sifre_zaman', 'belirlenen_sifre_kim')
GIZLI_HESAP_ALANLARI = ('sifre_hash', 'iki_adim_sir', 'belirlenen_sifre_sakli')


def guncelle(ayar, ad, expected_version=None, islem_yapan=None, ip=None, **alanlar):
    ad = str(ad or '').strip().lower()
    if 'gorunen_ad' in alanlar:
        # 'ad' konumsal parametre kullanıcı adıdır; görünen ad alanı 'gorunen_ad' anahtarıyla gelir.
        alanlar['ad'] = str(alanlar.pop('gorunen_ad') or ad)[:120]
    # 2.5.6 (M): kategoriler = {PROJE: değerler} (verilen haritadaki projeler kapsamlı, diğerleri kapsamsız); None = dokunma.
    kategoriler = alanlar.pop('kategoriler', None)
    password_changed = 'sifre' in alanlar
    if password_changed:
        if len(alanlar['sifre'] or '') < 8:
            raise ValueError('Şifre en az 8 karakter olmalı.')
        alanlar['sifre_hash'] = generate_password_hash(alanlar.pop('sifre'))
        # 2.6.0 (R): şifre panelin "Şifre belirle" eylemi dışında bir yoldan (/sifre, CLI, Düzenle'deki sifre alanı)
        # değişiyorsa saklanan şifreli kopya silinir. sifre_degistir 1 → 0 olması tek başına SİLMEZ.
        if 'belirlenen_sifre_sakli' not in alanlar:
            alanlar.update(belirlenen_sifre_sakli=None, belirlenen_sifre_zaman=None, belirlenen_sifre_kim=None)
    allowed = {'sifre_hash', 'yetki', 'aktif', 'sifre_degistir', 'ad', 'iki_adim_zorunlu'} | set(BELIRLENEN_ALANLAR)
    if any(k not in allowed for k in alanlar):
        raise ValueError('Geçersiz hesap alanı.')
    if 'iki_adim_zorunlu' in alanlar:
        alanlar['iki_adim_zorunlu'] = _iki_adim_zorunlu_dogrula(alanlar['iki_adim_zorunlu'])
    with connection(ayar) as conn, db.transaction(conn):
        user = conn.execute('SELECT * FROM panel_kullanicilari WHERE kullanici_adi=?', (ad,)).fetchone()
        if not user:
            raise ValueError('Kullanıcı bulunamadı.')
        # İyimser kilit ayrı sayaçta (hesap_surumu): yalnız bu fonksiyon artırır; kullanıcının çıkışı (session_version+1) admin formunu düşürmez.
        if expected_version is not None and str(user['hesap_surumu']) != str(expected_version):
            raise ValueError('Hesap başka bir admin tarafından değiştirildi; sayfayı yenileyin.')
        if 'yetki' in alanlar:
            alanlar['yetki'] = _canonical(conn, alanlar['yetki'])
        for flag in ('aktif', 'sifre_degistir'):
            if flag in alanlar and alanlar[flag] not in (0, 1, False, True):
                raise ValueError('Geçersiz hesap durumu.')
        was_admin = yetki.coz(user['yetki'])['admin'] and user['aktif']
        will_admin = yetki.coz(alanlar.get('yetki', user['yetki']))['admin'] and alanlar.get('aktif', user['aktif'])
        if was_admin and not will_admin:
            count = sum(yetki.coz(r['yetki'])['admin'] for r in conn.execute('SELECT yetki FROM panel_kullanicilari WHERE aktif=1'))
            if count <= 1:
                raise ValueError('Son süperadmin kapatılamaz veya yetkisi kaldırılamaz.')
        # 2.4.0: son etkin sahip de kapatılamaz/düşürülemez (sahip hiç yoksa kural uygulanmaz; ilk atama ayrı adımdır).
        was_sahip = yetki.coz(user['yetki'])['sahip'] and user['aktif']
        will_sahip = yetki.coz(alanlar.get('yetki', user['yetki']))['sahip'] and alanlar.get('aktif', user['aktif'])
        if was_sahip and not will_sahip and aktif_sahip_sayisi(conn) <= 1:
            raise ValueError('Son sahip hesabı kapatılamaz veya rolü düşürülemez. Önce başka bir hesabı sahip yapın.')
        changed = {key: value for key, value in alanlar.items() if user[key] != value}
        # 2.5.6 (M): kategori kapsamı. Verilmediyse eski kapsam korunur; ancak rol süperadmin/sahip olursa ya da proje yetkiden
        # çıkarılırsa o projenin kapsamı da kalkar (satır kalmaz).
        yeni_yetki = alanlar.get('yetki', user['yetki'])
        eski_kapsam = kategori_kapsami_oku(conn, ad)
        if kategoriler is not None:
            yeni_kapsam = kategori_kapsami_dogrula(conn, yeni_yetki, kategoriler)
        else:
            yp = yetki.coz(yeni_yetki)
            yeni_kapsam = {} if yp['admin'] else {p: v for p, v in eski_kapsam.items() if p in yp['projeler']}
        kapsam_degisti = yeni_kapsam != eski_kapsam
        if kapsam_degisti:
            _kapsami_yaz_ham(conn, ad, yeni_kapsam)
        # 2.4.2: yalnız 2FA zorunluluğu gönderildiyse (ayrı küçük form / CLI) açık oturum düşmez ve giriş kilidi elenmez;
        # bir sonraki istekte kurulum kilidi yeni değere göre çalışır.
        yalniz_2fa = set(alanlar) == {'iki_adim_zorunlu'}
        # "Kaydet" kilidi de açar: hiçbir alan değişmese bile kilitli ya da hatalı giriş sayacı dolu hesap sıfırlanır (Kullanıcılar sayfası etiketi bunu söyler).
        kilit_acilir = not yalniz_2fa and (bool(user['kilit_bitis']) or (user['hatali_giris'] or 0) > 0)
        if changed:
            sets = ','.join(key + '=?' for key in changed)
            ek = ',hesap_surumu=hesap_surumu+1' if yalniz_2fa else ',session_version=session_version+1,hesap_surumu=hesap_surumu+1,hatali_giris=0,kilit_bitis=NULL'
            conn.execute('UPDATE panel_kullanicilari SET ' + sets + ek + ' WHERE kullanici_adi=?',
                         (*changed.values(), ad))
            # 2.6.0 (R): şifreli kopya, zamanı ve belirleyen denetime HİÇ yazılmaz (sifre_hash gibi).
            public_keys = [key for key in changed if key != 'sifre_hash' and key not in BELIRLENEN_ALANLAR]
            before = {key: user[key] for key in public_keys}
            after = {key: changed[key] for key in public_keys}
            if password_changed:
                after['parola_degisti'] = True
            aciklama = None
            if 'iki_adim_zorunlu' in changed:
                aciklama = '2FA zorunluluğu: %s → %s' % (iki_adim_zorunlu_adi(user['iki_adim_zorunlu']),
                                                        iki_adim_zorunlu_adi(changed['iki_adim_zorunlu']))
            if kapsam_degisti:
                before['kategoriler'] = _kapsam_json(eski_kapsam); after['kategoriler'] = _kapsam_json(yeni_kapsam)
            db.denetim_yaz(conn, islem_yapan or ad, 'kullanici_guncelle', anahtar=ad, ip=ip,
                           eski=before, yeni=after, hedef_turu='hesap', hedef_id=ad, aciklama=aciklama)
            # 2.4.1: parola, rol ya da etkinlik değişince iki adımlı doğrulamanın güvenilen cihazları da geçersiz olur.
            if {'sifre_hash', 'yetki', 'aktif'} & set(changed):
                _guvenilen_cihazlari_kaldir(conn, ad, islem_yapan or ad, ip,
                                            'parola değişti' if 'sifre_hash' in changed else 'rol değişti' if 'yetki' in changed else 'hesap durumu değişti')
            db.degisti(conn)
        elif kapsam_degisti:
            # Yalnız kategori kapsamı değişti: oturum düşmez (kapsam her istekte veritabanından okunur), hesap sürümü artar.
            conn.execute('UPDATE panel_kullanicilari SET hesap_surumu=hesap_surumu+1 WHERE kullanici_adi=?', (ad,))
            db.denetim_yaz(conn, islem_yapan or ad, 'kullanici_guncelle', anahtar=ad, ip=ip, eski={'kategoriler': _kapsam_json(eski_kapsam)},
                           yeni={'kategoriler': _kapsam_json(yeni_kapsam)}, hedef_turu='hesap', hedef_id=ad,
                           aciklama=kapsam_aciklamasi(yeni_kapsam))
            db.degisti(conn)
        if kilit_acilir and not changed:
            conn.execute('UPDATE panel_kullanicilari SET hatali_giris=0,kilit_bitis=NULL WHERE kullanici_adi=?', (ad,))
        if kilit_acilir:
            aciklama = ('%d hatalı deneme sayacı sıfırlandı' % (user['hatali_giris'] or 0)) + ('; kilit %s kadar sürecekti' % user['kilit_bitis'][11:16] if kilitli_mi(user) else '')
            db.denetim_yaz(conn, islem_yapan or ad, 'kilit_ac', anahtar=ad, ip=ip, eski={'hatali_giris': user['hatali_giris'], 'kilit_bitis': user['kilit_bitis']},
                           yeni={'hatali_giris': 0, 'kilit_bitis': None}, hedef_turu='hesap', hedef_id=ad, aciklama=aciklama)
            db.degisti(conn)
    return bul(ayar, ad)


# Var olmayan/pasif/kilitli kullanıcı için de aynı hash maliyeti ödenir; yanıt süresi ve mesaj kullanıcı adının varlığını
# ya da kilidi açık etmez (kilit yalnız İşlem Geçmişi'nde ve Kullanıcılar sayfasında görünür).
_SAHTE_HASH = generate_password_hash(secrets.token_hex(16))
GENEL_HATA = 'Kullanıcı adı veya şifre hatalı.'  # 2.6.0-S5: arayüzde tek terim: şifre
KILIT_DAKIKA = 15
KILIT_DENEME = 5

# Yeni parola belirlenirken reddedilen çok yaygın parolalar (küçük harfle karşılaştırılır). Mevcut girişleri etkilemez.
YAYGIN_PAROLALAR = frozenset("""
123456 1234567 12345678 123456789 1234567890 12345 123123 123321 111111 000000 654321 987654321 password password1 password123
passw0rd parola parola1 parola123 sifre sifre123 sifre1234 qwerty qwerty123 qwertyuiop asdfgh asdf1234 zxcvbnm abc123 abcd1234
admin admin1 admin123 admin1234 administrator root toor letmein welcome welcome1 iloveyou monkey dragon football baseball master
sunshine princess superman trustno1 telecc telecc1 telecc123 telecc1234 kanit kanit123 kanit1234 panel123 panel1234 deneme123 test123
test1234 1q2w3e4r 1qaz2wsx 123qwe 159753 112233 a123456 qwe123 pass123 pass1234 passwort changeme default guest12345
""".split())


def parola_politikasi(ad, yeni, eski=None):
    """Yeni parola kuralları; hata metni ya da None. Yalnız parola BELİRLENİRKEN uygulanır, giriş akışını etkilemez."""
    yeni = yeni or ''
    ad = (ad or '').strip().lower()
    if len(yeni) < 8:
        return 'Şifre en az 8 karakter olmalı.'  # 2.6.0-S5: iletilerde "şifre"
    if len(yeni) > 200:
        return 'Şifre en çok 200 karakter olabilir.'
    if eski is not None and yeni == eski:
        return 'Yeni şifre eskisiyle aynı olamaz.'
    if len(ad) >= 3 and ad in yeni.lower():
        return 'Şifre kullanıcı adını içeremez.'
    duz = yeni.lower().strip()
    if duz in YAYGIN_PAROLALAR or duz.rstrip('!.?*') in YAYGIN_PAROLALAR:
        return 'Bu şifre çok yaygın; tahmin edilmesi kolay. Harf, rakam ve işaret karışımı daha uzun bir şifre seçin.'
    return None


_GECICI_HARFLER = 'abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789'  # karışan 0/O, 1/l/I yok


def gecici_parola_uret():
    """2.5.1 (I): Yeni kullanıcı formunda önceden doldurulan, okunması ve yazdırılması kolay geçici parola:
    dört gruplu 'Abcd-Efgh-2jkm-Npqr' biçimi (16 rastgele karakter, ~90 bit). Küçük harf, büyük harf ve rakam
    her zaman bulunur; parola_politikasi'ndan geçer (yaygın değildir; 3+ harfli kullanıcı adını içerme olasılığı
    ihmal edilebilir ve sunucu kaydederken yine denetler)."""
    while True:
        ham = ''.join(secrets.choice(_GECICI_HARFLER) for _ in range(16))
        if re.search('[a-z]', ham) and re.search('[A-Z]', ham) and re.search('[0-9]', ham):
            return '-'.join(ham[i:i + 4] for i in range(0, 16, 4))


def parola_dogru(ayar, ad, sifre):
    """Oturumu açık kullanıcının mevcut parolasını doğrular; kilit sayacına DOKUNMAZ (/sifre sayfası için).
    Olmayan/pasif hesapta da hash maliyeti ödenir."""
    user = bul(ayar, ad)
    if not user or not user['aktif']:
        check_password_hash(_SAHTE_HASH, sifre or '')
        return False
    return check_password_hash(user['sifre_hash'], sifre or '')


def kilitli_mi(user):
    return bool(user and user['kilit_bitis'] and user['kilit_bitis'] > db.simdi())


def dogrula(ayar, ad, sifre, ip=None):
    """(kullanıcı, hata) döndürür. Kilitli, pasif veya olmayan hesapta da aynı genel mesaj ve aynı hash maliyeti.
    Kilit: 5 hatalı deneme → 15 dakika; süresi dolan kilidin sayacı sıfırdan başlar (süresiz kilit DoS'u yok)."""
    ad = (ad or '').strip().lower()
    with connection(ayar) as conn, db.transaction(conn):
        user = conn.execute('SELECT * FROM panel_kullanicilari WHERE kullanici_adi=?', (ad,)).fetchone()
        if not user:
            check_password_hash(_SAHTE_HASH, sifre or '')
            return None, GENEL_HATA
        if kilitli_mi(user):
            # Kilitliyken doğru parola da kabul edilmez; sayaç ve kilit süresi değişmez (kilit kendiliğinden biter).
            check_password_hash(_SAHTE_HASH, sifre or '')
            return None, GENEL_HATA
        if user['aktif'] and check_password_hash(user['sifre_hash'], sifre or ''):
            conn.execute('UPDATE panel_kullanicilari SET hatali_giris=0,kilit_bitis=NULL,son_giris=? WHERE id=?', (db.simdi(), user['id']))
            return dict(user), None
        if not user['aktif']:
            check_password_hash(_SAHTE_HASH, sifre or '')
        # Süresi dolmuş kilidin (kilit_bitis dolu ama geçmişte) sayacı sıfırlanır; aksi hâlde tek hatalı deneme kilidi süresiz uzatır.
        attempts = (0 if user['kilit_bitis'] else user['hatali_giris']) + 1
        until = (datetime.now() + timedelta(minutes=KILIT_DAKIKA)).strftime('%Y-%m-%d %H:%M:%S') if attempts >= KILIT_DENEME else None
        conn.execute('UPDATE panel_kullanicilari SET hatali_giris=?,kilit_bitis=? WHERE id=?', (attempts, until, user['id']))
        if until:
            db.denetim_yaz(conn, ad, 'giris_kilit', ip=ip, sonuc='uyari', hedef_turu='hesap', hedef_id=ad,
                           aciklama='%d hatalı deneme; %d dakika kilit' % (KILIT_DENEME, KILIT_DAKIKA))
        return None, GENEL_HATA


# ------------------------------------------------------------------ 2.4.0: sahip rolü, yönetim izinleri ve yazılı onaylar

class Yasak(PermissionError):
    """İşlemi yapanın rolü bu işleme yetmiyor (panel 403 döner)."""


SAHIP_GEREKLI_MESAJ = ('Bu işlemi yalnız sahip yapabilir: süperadmin/sahip hesaplarını ekleme, düzenleme, pasife alma, '
                       'şifre sıfırlama ve bu rollere yükseltme ya da bu rollerden düşürme.')


def _yonetici_rolu(metin):
    return yetki.rol_kodu(metin) in ('sahip', 'superadmin')


def yonetim_denetimi(islem_yapan_yk, hedef=None, yeni_yetki=None):
    """Süperadmin/sahip hesaplarına ve bu rollere geçişe dokunan her işlem yalnız sahibe açıktır (aksi hâlde Yasak).
    hedef: mevcut hesap satırı (ekleme için None); yeni_yetki: kanonik yeni yetki metni (yetki değişmiyorsa None)."""
    if yetki.sahip_mi(islem_yapan_yk):
        return
    if hedef is not None and _yonetici_rolu(hedef.get('yetki')):
        raise Yasak(SAHIP_GEREKLI_MESAJ)
    if yeni_yetki is not None and _yonetici_rolu(yeni_yetki):
        raise Yasak(SAHIP_GEREKLI_MESAJ)


def _rol_adi(metin):
    """2.5.0: hesabın görünen rol adı (proje kullanıcısı için Proje admini / Düzenleyici / Görüntüleyici)."""
    return yetki.rol_etiketi(yetki.coz(metin))


def onay_gerekli(hedef, yeni_yetki=None, yeni_aktif=None):
    """Yazılı onay (hedef kullanıcı adını yazma) isteyen tehlikeli değişiklik mi? Açıklama metni ya da None.
    Kurallar: rol sınıfı değişikliği (proje kullanıcısı ↔ süperadmin ↔ sahip) ve süperadmin/sahip hesabını pasife alma."""
    eski_rol = yetki.rol_kodu(hedef.get('yetki'))
    if yeni_yetki is not None:
        yeni_rol = yetki.rol_kodu(yeni_yetki)
        if yeni_rol != eski_rol:
            return 'Rol değişikliği: %s → %s' % (_rol_adi(hedef.get('yetki')), _rol_adi(yeni_yetki))
    if yeni_aktif is not None and not yeni_aktif and hedef.get('aktif') and eski_rol != 'proje':
        return '%s hesabını pasife alma' % _rol_adi(hedef.get('yetki'))
    return None


def onay_dogru(beklenen, yazilan):
    """Yazılı onay: baş/son boşluk ve büyük-küçük harf önemsiz, aksi hâlde birebir aynı olmalı."""
    return bool(str(beklenen or '').strip()) and str(yazilan or '').strip().casefold() == str(beklenen).strip().casefold()


def aktif_sahip_sayisi(conn):
    return sum(1 for r in conn.execute('SELECT yetki FROM panel_kullanicilari WHERE aktif=1') if yetki.coz(r['yetki'])['sahip'])


def aktif_sahip_var(ayar):
    with connection(ayar) as conn:
        return aktif_sahip_sayisi(conn) > 0


SAHIP_ATA_YASAK_MESAJ = ('Sahip atamasını yalnız sahip yapar. Bu kurulumda daha önce bir sahip hesabı tanımlanmış; '
                         'sahip hesabı pasif ya da kilitliyse sistem sahibi sunucuda "python -m app.cli kullanici-rol <ad> sahip" '
                         'komutuyla düzeltir.')


def sahip_gecmisi_var(ayar_veya_conn):
    """2.5.0: bu kurulumda hiç sahip hesabı olmuş mu? (pasif dahil herhangi bir 'sahip' satırı ya da İşlem Geçmişi'nde
    sahip ataması / sahibe yükseltme). Panelden ilk sahip ataması yalnız bu False iken süperadmine açıktır."""
    def bak(conn):
        if conn.execute("SELECT 1 FROM panel_kullanicilari WHERE yetki='sahip' LIMIT 1").fetchone():
            return True
        return bool(conn.execute(
            "SELECT 1 FROM denetim WHERE islem='sahip_atama' OR (islem IN ('kullanici_ekle','kullanici_guncelle') "
            "AND yeni LIKE '%\"yetki\": \"sahip\"%') LIMIT 1").fetchone())
    if isinstance(ayar_veya_conn, dict):
        with connection(ayar_veya_conn) as conn:
            return bak(conn)
    return bak(ayar_veya_conn)


def sahip_ata(ayar, ad, islem_yapan, ip=None):
    """İlk sahip ataması (kurulum adımı): etkin sahip yokken bir süperadmin TEK bir hesabı (kendisi dahil) sahip yapar.
    Etkin sahip varsa ValueError. İşlem İşlem Geçmişi'ne 'sahip_atama' olarak yazılır; hedef hesabın oturumu düşer."""
    ad = str(ad or '').strip().lower()
    with connection(ayar) as conn, db.transaction(conn):
        if aktif_sahip_sayisi(conn):
            raise ValueError('Zaten etkin bir sahip hesabı var; yeni sahip atamasını yalnız sahip, Kullanıcılar listesinden yapar.')
        user = conn.execute('SELECT * FROM panel_kullanicilari WHERE kullanici_adi=?', (ad,)).fetchone()
        if not user or not user['aktif']:
            raise ValueError('Sahip yapılacak hesap bulunamadı ya da pasif.')
        conn.execute("UPDATE panel_kullanicilari SET yetki='sahip',session_version=session_version+1,hesap_surumu=hesap_surumu+1 "
                     "WHERE kullanici_adi=?", (ad,))
        _guvenilen_cihazlari_kaldir(conn, ad, islem_yapan or 'sunucu-cli', ip, 'rol değişti')
        db.denetim_yaz(conn, islem_yapan or 'sunucu-cli', 'sahip_atama', anahtar=ad, ip=ip, eski={'yetki': user['yetki']},
                       yeni={'yetki': 'sahip'}, hedef_turu='hesap', hedef_id=ad, aciklama='İlk sahip ataması (etkin sahip yokken)')
        db.degisti(conn)
    return bul(ayar, ad)


def _guvenilen_cihazlari_kaldir(conn, ad, kim, ip, neden):
    """2.4.1: hesabın iki adımlı doğrulama güvenilen cihazlarını siler (açık işlem içinde); en az bir cihaz silindiyse denetime yazar."""
    n = conn.execute('DELETE FROM iki_adim_cihazlar WHERE kullanici_adi=?', (ad,)).rowcount
    if n:
        db.denetim_yaz(conn, kim, '2fa_cihaz_kaldir', ip=ip, hedef_turu='hesap', hedef_id=ad,
                       aciklama='%d güvenilen cihaz kaldırıldı: %s' % (n, neden))
    return n


# ------------------------------------------------------------------ 2.5.6 (M): kategori kapsamı (proje kullanıcısı)

class KapsamHatasi(ValueError):
    """Kategori kapsamı doğrulama hatası (panel 400 döner)."""


def kategori_kapsami_oku(conn, ad):
    """{PROJE: {saklanan değer, …}} — satırı olmayan proje sözlükte yoktur (o projede bütün kategoriler)."""
    sonuc = {}
    for r in conn.execute('SELECT proje,kategori FROM panel_kullanici_kategori WHERE kullanici_adi=? ORDER BY proje,kategori',
                          (str(ad or '').strip().lower(),)):
        sonuc.setdefault(r['proje'], set()).add(r['kategori'])
    return sonuc


def kategori_kapsami_yukle(conn, ad, yk, harita=None):
    """İstek başında (panel.before) ve arka plan işlerinde: yk'ye 'kategoriler' (saklanan değerler) ve 'kategori_basliklari'
    (etkin başlıklar) ekler; sahip / süperadmin ve kapsamsız hesapta ikisi de boş sözlüktür. yk'yi döndürür."""
    yk['kategoriler'], yk['kategori_basliklari'] = {}, {}
    if not yk.get('admin') and ad:
        ham = kategori_kapsami_oku(conn, ad)
        ham = {p: v for p, v in ham.items() if p in (yk.get('projeler') or {})}
        if ham:
            from . import kategori_baslik
            yk['kategoriler'] = {p: frozenset(v) for p, v in ham.items()}
            yk['kategori_basliklari'] = kategori_baslik.kapsam_basliklari(conn, ham, harita)
    return yk


def kullanici_yk(conn, ad, yetki_metni, harita=None):
    """Arka plan işleri için: yetki metni + kategori kapsamı yüklü yk."""
    return kategori_kapsami_yukle(conn, ad, yetki.coz(yetki_metni), harita)


def kayit_kapsamda(conn, ad, kayit, harita=None, yk=None):
    """Kayıt (proje, kategori, kategori_code alanları) hesabın kategori kapsamında mı? Kapsam yoksa True."""
    if yk is None:
        ham = kategori_kapsami_oku(conn, ad)
        p = str(kayit['proje'] or '').upper()
        if p not in ham:
            return True
        yk = {'admin': False, 'projeler': {p: set()}}
        kategori_kapsami_yukle(conn, ad, yk, harita)
        yk['projeler'] = {}
    kapsam = yetki.kategori_kapsami(yk, kayit['proje'])
    if kapsam is None:
        return True
    from . import kategori_baslik
    h = harita or kategori_baslik.baslik_haritasi(conn)
    return h.baslik(kayit['kategori'], kayit['kategori_code']) in kapsam


def kategori_kapsami_dogrula(conn, yetki_metni, kapsam):
    """{PROJE: değerler | None} → {PROJE: set(saklanan değer)} (None ya da boş anahtar = kapsam yok). Kurallar: yalnız proje
    kullanıcısı; proje hesabın yetkisinde olmalı; 'Seçili' için en az bir kategori; bilinmeyen değer KapsamHatasi."""
    from . import kategori_baslik
    temiz = {}
    if not kapsam:
        return temiz
    parsed = yetki.coz(yetki_metni)
    for proje, degerler in kapsam.items():
        if degerler is None:
            continue
        p = str(proje or '').strip().upper()
        if parsed['admin']:
            raise KapsamHatasi('Kategori kapsamı yalnız proje kullanıcılarına verilir; süperadmin ve sahip her şeyi görür.')
        if p not in parsed['projeler']:
            raise KapsamHatasi('Kategori kapsamı yalnız hesabın seçili projelerine verilir (%s seçili değil).' % p)
        kume = set()
        for d in degerler:
            if not str(d or '').strip():
                continue
            kod = kategori_baslik.kapsam_kodu_coz(conn, p, d)
            if kod is None:
                raise KapsamHatasi('Bilinmeyen kategori: "%s" (%s projesinde tanımlı değil).' % (str(d)[:60], p))
            kume.add(kod)
        if not kume:
            raise KapsamHatasi('%s için "Seçili" kategoriler seçildi; en az bir kategori işaretleyin ya da "Tümü"nü seçin.' % p)
        temiz[p] = kume
    return temiz


def _kapsam_json(kapsam):
    return {p: sorted(v) for p, v in sorted((kapsam or {}).items())}


def _kapsami_yaz_ham(conn, ad, kapsam):
    conn.execute('DELETE FROM panel_kullanici_kategori WHERE kullanici_adi=?', (ad,))
    conn.executemany('INSERT INTO panel_kullanici_kategori(kullanici_adi,proje,kategori) VALUES(?,?,?)',
                     [(ad, p, k) for p, v in sorted(kapsam.items()) for k in sorted(v)])


def kategori_kapsami_yaz(conn, ad, kapsam, kim, ip=None):
    """Hesabın bütün kategori kapsamını değiştirir (açık işlem içinde çağrılır). kapsam: {PROJE: değerler}; verilmeyen projede
    kapsam kalkar. Değiştiyse İşlem Geçmişi'ne 'kullanici_guncelle' (eski/yeni 'kategoriler') yazılır. Dönüş: değişti mi."""
    ad = str(ad or '').strip().lower()
    user = conn.execute('SELECT * FROM panel_kullanicilari WHERE kullanici_adi=?', (ad,)).fetchone()
    if not user:
        raise ValueError('Kullanıcı bulunamadı.')
    yeni = kategori_kapsami_dogrula(conn, user['yetki'], kapsam)
    eski = kategori_kapsami_oku(conn, ad)
    if eski == yeni:
        return False
    _kapsami_yaz_ham(conn, ad, yeni)
    conn.execute('UPDATE panel_kullanicilari SET hesap_surumu=hesap_surumu+1 WHERE kullanici_adi=?', (ad,))
    db.denetim_yaz(conn, kim or 'sunucu-cli', 'kullanici_guncelle', anahtar=ad, ip=ip, eski={'kategoriler': _kapsam_json(eski)},
                   yeni={'kategoriler': _kapsam_json(yeni)}, hedef_turu='hesap', hedef_id=ad, aciklama=kapsam_aciklamasi(yeni))
    db.degisti(conn)
    return True


def kapsam_aciklamasi(kapsam):
    """İşlem Geçmişi / CLI metni: 'Kategori kapsamı: OF → dds, __manuel__' ya da 'Kategori kapsamı: yok (bütün kategoriler)'."""
    if not kapsam:
        return 'Kategori kapsamı: yok (bütün kategoriler)'
    return 'Kategori kapsamı: ' + '; '.join('%s → %s' % (p, ', '.join(sorted(v))) for p, v in sorted(kapsam.items()))
