"""2.6.0 (R): Belirlenen şifrenin sunucuda geri çözülebilir, şifreli kopyası (yalnız standart kütüphane).

Ne için: sahip ya da süperadmin bir kişinin şifresini Kullanıcılar → Düzenle → İşlemler → "Şifre belirle" ile koyunca,
şifrenin hesaba ait bir kopyası bu modülle şifrelenip panel_kullanicilari.belirlenen_sifre_sakli sütununda saklanır;
sahip "Göster" ile kişi şifresini değiştirene kadar görür. Kişinin KENDİ belirlediği şifre hiçbir zaman saklanmaz
(giriş için yalnız tek yönlü özet, scrypt, tutulur).

Kurgu: HMAC-SHA256 ile CTR benzeri akış şifreleme ve encrypt-then-MAC.
  k_enc = HMAC-SHA256(anahtar, 'kanit/belirlenen-sifre/enc/v1'), k_mac = HMAC-SHA256(anahtar, 'kanit/belirlenen-sifre/mac/v1')
  ad = uzunluk(4 bayt) || kullanıcı_adı (uzunluk önekli çerçeve: 'ab' ile 'a' + kaydırılmış bayt karıştırılamaz)
  nonce = 16 rastgele bayt; akış bloğu i = HMAC-SHA256(k_enc, nonce || ad || i)
  etiket = HMAC-SHA256(k_mac, 'v1' || ad || nonce || şifreli_metin); biçim 'v1.' + base64url(nonce || şifreli || etiket)
Kullanıcı adı şifrelemeye ve etikete bağlıdır: değer başka bir hesabın satırına kopyalanırsa (adları birbirinin öneki
olsa ve baytlar yeniden bölünse bile) etiket tutmaz, çözülmez.

SINIRLAR (dürüstçe):
  - Anahtar aynı sunucudadır (.env'deki SESSION_SECRET ya da veri klasöründeki session.key). Sunucuya kök (root) ya da
    'kanit' kullanıcısı erişimi olan kişi anahtarı okuyup saklanan şifreleri çözebilir. Bu modül yalnız veritabanı dosyası,
    yedek ya da veri aktarımı kopyası TEK BAŞINA ele geçerse düz metnin görünmemesini sağlar.
  - SESSION_SECRET değiştirilirse eski anahtar SESSION_SECRET_ESKI'de tutulduğu sürece saklananlar okunur. Eski anahtar
    oradan da kaldırılırsa saklanan şifreler okunamaz (coz None döner; panel "Yeni şifre belirleyin" der). Kullanıcıların
    girişi bundan etkilenmez.
  - coz hiçbir durumda istisna atmaz; bozuk, kısa, başka anahtarla ya da başka hesap için yazılmış değerde None döner."""
import base64
import hashlib
import hmac
import secrets

ONEK = 'v1.'
_NONCE = 16
_ETIKET = 32
_ENC = b'kanit/belirlenen-sifre/enc/v1'
_MAC = b'kanit/belirlenen-sifre/mac/v1'


def _bayt(deger):
    return deger if isinstance(deger, bytes) else str(deger).encode('utf-8')


def _anahtarlar(sir):
    s = _bayt(sir)
    return hmac.new(s, _ENC, hashlib.sha256).digest(), hmac.new(s, _MAC, hashlib.sha256).digest()


def _cerceve(ad):
    """Kullanıcı adını uzunluk önekiyle çerçeveler (değişken uzunluklu alanın sınırı belirsiz kalmasın)."""
    return len(ad).to_bytes(4, 'big') + ad


def _akis(k_enc, nonce, ad, uzunluk):
    ad = _cerceve(ad)
    out = bytearray()
    i = 0
    while len(out) < uzunluk:
        out += hmac.new(k_enc, nonce + ad + i.to_bytes(4, 'big'), hashlib.sha256).digest()
        i += 1
    return bytes(out[:uzunluk])


def _etiket(k_mac, ad, nonce, ct):
    return hmac.new(k_mac, b'v1' + _cerceve(ad) + nonce + ct, hashlib.sha256).digest()


def sifrele(sir, ad, duz):
    """sir: sunucu anahtarı (app.secret_key); ad: kullanıcı adı; duz: düz şifre → 'v1.…' metni."""
    k_enc, k_mac = _anahtarlar(sir)
    adb = _bayt((ad or '').strip().lower())
    veri = _bayt(duz)
    nonce = secrets.token_bytes(_NONCE)
    ct = bytes(x ^ y for x, y in zip(veri, _akis(k_enc, nonce, adb, len(veri))))
    return ONEK + base64.urlsafe_b64encode(nonce + ct + _etiket(k_mac, adb, nonce, ct)).decode('ascii').rstrip('=')


def coz(sirlar, ad, metin):
    """sirlar: denenecek anahtarlar ([app.secret_key] + SECRET_KEY_FALLBACKS). Düz metin ya da None (asla istisna yok)."""
    try:
        if not isinstance(metin, str) or not metin.startswith(ONEK):
            return None
        govde = metin[len(ONEK):]
        ham = base64.urlsafe_b64decode(govde + '=' * (-len(govde) % 4))
        if len(ham) < _NONCE + _ETIKET:
            return None
        nonce, ct, etiket = ham[:_NONCE], ham[_NONCE:-_ETIKET], ham[-_ETIKET:]
        adb = _bayt((ad or '').strip().lower())
        for sir in sirlar or ():
            if not sir:
                continue
            k_enc, k_mac = _anahtarlar(sir)
            if hmac.compare_digest(_etiket(k_mac, adb, nonce, ct), etiket):
                return bytes(x ^ y for x, y in zip(ct, _akis(k_enc, nonce, adb, len(ct)))).decode('utf-8')
        return None
    except Exception:
        return None
