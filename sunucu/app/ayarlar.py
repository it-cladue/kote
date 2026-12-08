"""2.4.0 — Çalışma ayarları: .env'e dokunmadan panelden değiştirilebilen (sır OLMAYAN) ayarlar.

Öncelik (yüksekten düşüğe):
  1. Veritabanı: ayarlar tablosunda 'ayar:<AD>' satırı (panelde /yonetim/ayarlar ya da 'python -m app.cli ayar AD DEGER').
  2. .env / ortam değişkeni (sunucu açılışında okunan değer).
  3. Varsayılan (aşağıdaki KAYIT listesinde).
Veritabanına yalnız doğrulanmış, kanonik değer yazılır. .env değerini okuyucular daha hoşgörülü okur (geçersiz → varsayılan,
bazı üst sınırlar kırpılır, bazıları olduğu gibi kullanılır); ayarlar sayfası okuyucunun GERÇEKTE kullandığı değeri gösterir
(okuyucu_degeri) ve panel kurallarına uymayan .env değerini uyarı olarak yazar. DIS_GORSEL_PROXY .env'de yoksa GYAZO_PROXY geçerlidir. Değişiklik yeniden başlatma gerekmeden bir sonraki istekte / iş turunda geçerlidir
(KAYIT'ta 'yeniden' alanı dolu olanlar hariç; sayfada açıkça yazar).

Sırlar (TELEGRAM/GYAZO anahtarları, parolalar, SESSION_SECRET), dosya yolları, port/dinleme adresi bu listede YOKTUR ve
hiçbir zaman buradan yazılamaz: yaz() yalnız KAYIT'taki adları kabul eder.
"""
import os
import re
import sqlite3
import sys

from . import db

ONEK = 'ayar:'


class Ayar:
    __slots__ = ('ad', 'grup', 'etiket', 'yardim', 'tur', 'varsayilan', 'en_az', 'en_cok', 'secenekler', 'okuyan', 'yeniden', 'sifir')

    def __init__(self, ad, grup, etiket, yardim, tur, varsayilan, en_az=None, en_cok=None, secenekler=None, okuyan='',
                 yeniden='', sifir=''):
        self.ad, self.grup, self.etiket, self.yardim, self.tur = ad, grup, etiket, yardim, tur
        self.varsayilan, self.en_az, self.en_cok = varsayilan, en_az, en_cok
        self.secenekler = secenekler or []
        self.okuyan, self.yeniden, self.sifir = okuyan, yeniden, sifir


# 2.6.0-S4 (S4-09): etkisiz (yalnız geriye uyum için kabul edilen) ayarlar Çalışma ayarları sayfasında listelenmez; CLI
# ('ayar --listele', 'ayar AD DEGER') ve .env okuması değişmez.
PANELDE_GIZLI = frozenset({'BEKLEYEN_OZET_YONETICI'})

GRUPLAR = ('Hatırlatmalar', 'Bildirimler', 'Görünürlük', 'API', 'Görseller', 'Güvenlik', 'Eski kayıt başına hatırlatma')
GRUPLAR += ('Telegram ve Gyazo',)  # 2.6.0-Q
_EVET = [('1', 'Açık'), ('0', 'Kapalı')]

KAYIT = [
    # ---------------------------------------------------------------- Hatırlatmalar (2.5.0: kişi başına tek satır)
    Ayar('HATIRLATMA_VARSAYILAN', 'Hatırlatmalar', 'Proje adminleri için varsayılan hatırlatma',
         'Kişi kendi Şifre sayfasından değiştirebilir. Süperadmin ve sahip için varsayılan gün sonu özetidir.',
         'secim', 'gunluk', secenekler=[('gunluk', 'Günde bir (sabah)'), ('2saat', '2 saatte bir'), ('gun_sonu', 'Gün sonunda'),
                                         ('hic', 'Hiç')], okuyan='Hatırlatma işi'),
    Ayar('HATIRLATMA_SAATI', 'Hatırlatmalar', 'Günlük hatırlatma saati (İstanbul)',
         '"Onayınızı bekleyen N kayıt var" satırı bu saatte, yalnız 1 günden eski bekleyen varsa gider. 0 = kapalı.', 'saat', '09:30',
         okuyan='Hatırlatma işi', sifir='0 = kapalı'),
    Ayar('GUN_SONU_SAAT', 'Hatırlatmalar', 'Gün sonu özeti saati (İstanbul)',
         'Tercihi "gün sonunda" olanlara bu saatte tek satır gider. 0 = kapalı.', 'saat', '18:00',
         okuyan='Hatırlatma işi', sifir='0 = kapalı'),
    Ayar('BEKLEYEN_OZET_SAAT', 'Hatırlatmalar', '"2 saatte bir" seçenlerin aralığı (saat)',
         'Tercihi "2 saatte bir" olanlara bu aralıkla tek satır (öncekinin yerine). 0 = kapalı.', 'tam', '2', 0, 24,
         okuyan='Hatırlatma işi', sifir='0 = kapalı'),
    Ayar('BEKLEYEN_OZET_PENCERE', 'Hatırlatmalar', '"2 saatte bir" saat penceresi (İstanbul)',
         'SS:DD-SS:DD, ör. 08:00-20:00. Boş = bütün gün.', 'pencere', '08:00-20:00', okuyan='Hatırlatma işi'),
    Ayar('HATIRLATMA_KONTROL_DK', 'Hatırlatmalar', 'Hatırlatma işi kaç dakikada bir çalışsın',
         '0 = iş durur (hiç hatırlatma üretilmez).', 'tam', '10', 0, 7 * 24 * 60,
         okuyan='Hatırlatma işi (web süreci)', sifir='0 = kapalı',
         yeniden='Sunucu 0 ile açıldıysa işi yeniden açmak için bir kez: sudo systemctl restart kanit-web'),
    Ayar('HATIRLATMA_GUN', 'Hatırlatmalar', 'Kaç günden eski bekleyen kırmızı görünsün',
         'Kayıtlar\'daki bekleme rozeti bu kadar günde kırmızı olur.', 'tam', '3', 1, 365,
         okuyan='Kayıtlar rozeti; eski kayıt başına hatırlatma'),
    # ---------------------------------------------------------------- Bildirimler
    Ayar('GUN_SONU_ALICILAR', 'Bildirimler', 'Gün sonu özetini ayrıca alacaklar',
         'Virgülle ayrılmış kullanıcı adları; görebildikleri projelerin gün sonu özetini de alırlar (Şifre sayfasında "Hiç" seçen hariç). Boş = ek alıcı yok.',
         'kullanicilar', '', okuyan='Hatırlatma işi'),
    # 2.6.3: BOT_ONAY_BILDIRIMI / BOT_SILME_BILDIRIMI (.env) ile aynı adlandırma; reddedilen kaydın ekleyenine Telegram mesajı.
    Ayar('BOT_RED_BILDIRIMI', 'Bildirimler', 'Reddedilen kaydın ekleyenine Telegram mesajı',
         'Açık: Telegram ile eklenmiş (son 30 gün) kayıt reddedilince ekleyene "⛔ #N kaydın reddedildi. Neden: …" gider (onay mesajı '
         'gibi kısa bir gecikmeyle; bu sürede red geri alınırsa gitmez).', 'evet', '1', secenekler=_EVET, okuyan='Panel (Reddet), Telegram botu'),
    Ayar('BEKLEYEN_OZET_YONETICI', 'Bildirimler', '(Eski) Süperadminler bekleyen özeti alsın',
         '2.5.0\'dan beri kullanılmıyor; her kişi kendi tercihini seçer. Değer kabul edilir, etkisi yoktur.', 'evet', '1',
         secenekler=_EVET, okuyan='—'),
    # ---------------------------------------------------------------- Eski: kayıt başına hatırlatma (2.5.0'dan beri kapalı)
    Ayar('HATIRLATMA_KAYIT_BAZLI', 'Eski kayıt başına hatırlatma', 'Kayıt başına hatırlatma satırları',
         'Önerilmez: her eski kayıt için ayrı zil satırı üretir. Aşağıdaki dört ayar yalnız bu açıkken kullanılır.', 'evet', '0',
         secenekler=_EVET, okuyan='Hatırlatma işi'),
    Ayar('HATIRLATMA_TEKRAR_GUN', 'Eski kayıt başına hatırlatma', 'Aynı kayıt kaç günde bir yeniden hatırlatılsın',
         'Yalnız kayıt başına hatırlatma açıkken.', 'tam', '3', 1, 365, okuyan='Hatırlatma işi'),
    Ayar('HATIRLATMA_GUNLUK_SINIR', 'Eski kayıt başına hatırlatma', 'Kişi başına günlük en çok hatırlatma',
         'Yalnız kayıt başına hatırlatma açıkken; aşan kayıtlar proje özetine katlanır.', 'tam', '50', 1, 10000, okuyan='Hatırlatma işi'),
    Ayar('HATIRLATMA_SAAT', 'Eski kayıt başına hatırlatma', 'Kayıt başına "N saattir bekliyor" (saat)',
         'Yalnız kayıt başına hatırlatma açıkken. 0 = kapalı.', 'tam', '0', 0, 720, okuyan='Hatırlatma işi', sifir='0 = kapalı'),
    Ayar('HATIRLATMA_SAAT_TOPLU', 'Eski kayıt başına hatırlatma', 'Saat bildiriminde toplu satır eşiği',
         'Yalnız kayıt başına hatırlatma açıkken.', 'tam', '5', 1, 1000, okuyan='Hatırlatma işi'),
    # ---------------------------------------------------------------- Görünürlük
    Ayar('ONAYSIZ_GORUNUM', 'Görünürlük', 'Onaysız kayıtlar (onay yetkisi olmayana)',
         '"Uyar": kırmızı rozetle görünür. "Gizle": onay yetkisi olmayan kullanıcı onaysız kaydı liste, arama, ayrıntı ve çıktıda hiç görmez.',
         'secim', 'uyar', secenekler=[('uyar', 'Uyar (görünsün, kırmızı rozet)'), ('gizle', 'Gizle')], okuyan='Panel (her istek)'),
    Ayar('PANEL_EKLEME_KATEGORI', 'Görünürlük', 'Panelden eklenen kanıtların kategorisi',
         'Katalogda yoksa ilk kullanımda oluşturulur (etkin, tüm etkin projelere bağlı).', 'metin', 'SMS', en_cok=120,
         okuyan='Kanıt ekle sayfası'),
    # 2.5.1 (G): inceleme kilidi — kaydı biri incelerken başkası değiştiremez (app/kilit.py)
    Ayar('KILIT_NABIZ_SN', 'Görünürlük', 'İnceleme kilidi: nabız gelmezse kaç saniyede düşsün',
         'Kayıt penceresi açıkken tarayıcı 30 sn\'de bir kilidi tazeler. Bu kadar saniye tazelenmeyen kilit yok sayılır.', 'tam', '90', 30, 3600,
         okuyan='Kayıt penceresi (her istek)'),
    Ayar('INCELEME_KILIT_DK', 'Görünürlük', 'İnceleme kilidi: kaç dakika hareketsizlikte bırakılsın',
         'Pencerede bu kadar dakika fare / klavye hareketi olmazsa kilit tazelenmez; yaklaşık 90 sn sonra başkası işlem yapabilir.',
         'tam', '10', 1, 240, okuyan='Kayıt penceresi (her açılış)'),
    # ---------------------------------------------------------------- API
    Ayar('API_ACIK', 'API', 'API (/api/v1) açık', 'Kapalıyken bütün /api/v1 adresleri 404 döner; anahtarlar silinmez, açınca yeniden çalışır.', 'evet', '1',
         secenekler=_EVET, okuyan='API (her istek)'),
    Ayar('API_DAKIKA_SINIRI', 'API', 'API anahtarı başına dakikada en çok istek', 'Aşan istek 429 alır.', 'tam', '120', 1, 100000,
         okuyan='API (her istek)'),
    # ---------------------------------------------------------------- Görseller
    Ayar('GYAZO_PROXY', 'Görseller', 'Gyazo görsellerini sunucu üzerinden getir',
         'Kapalıysa Gyazo bağlantıları panelde gösterilmez ve gece işi Gyazo\'yu denemez.', 'evet', '1', secenekler=_EVET,
         okuyan='Görsel gösterimi, gece görsel işi', yeniden='Panel görünümü için: sudo systemctl restart kanit-web (gece işi bir sonraki çalışmada uygular)'),
    Ayar('DIS_GORSEL_PROXY', 'Görseller', 'Snappark / Teamzone görsellerini sunucu üzerinden getir',
         'Kapalıysa bu servislerin bağlantıları panelde gösterilmez ve gece işi denemez.', 'evet', '1', secenekler=_EVET,
         okuyan='Görsel gösterimi, gece görsel işi', yeniden='Panel görünümü için: sudo systemctl restart kanit-web (gece işi bir sonraki çalışmada uygular)'),
    # ---------------------------------------------------------------- Güvenlik (2.4.1: iki adımlı doğrulama)
    Ayar('IKI_ADIM_ZORUNLU', 'Güvenlik', 'İki adımlı doğrulama (Google Authenticator) zorunlu mu',
         '"Kapalı": isteyen kendi açar. "Yöneticiler": sahip, süperadmin (firma yöneticisi) ve onay (kt) yetkisi olan herkes (proje adminleri). "Herkes": bütün panel '
         'kullanıcıları. Zorunlu olup henüz kurmamış kişi giriş yapabilir ama kurulumu bitirene kadar yalnız kurulum sayfasını görür '
         '(bekleme süresi yok; siz de kurmadıysanız kaydettiğiniz anda kurulum sayfasına yönlendirilirsiniz). Kimin kurmadığı '
         'Kullanıcılar sayfasındaki "2FA" sütununda görünür. API anahtarları ve Telegram botu etkilenmez. '
         '2.4.2: bu ayar yalnız kendi ayarı "Politikaya göre" olan hesaplara uygulanır (2.4.2 öncesinden kalan hesaplar ya da '
         'Düzenle formunda böyle seçilenler). Kullanıcılar sayfasındaki "Yeni kullanıcı" formundan açılan hesaplar varsayılan '
         'olarak zorunludur (kutu işaretli = zorunlu); kutuyu kaldırmak ya da sonradan "Zorunlu değil" seçmek yalnız süperadmin (firma '
         'yöneticisi; kendi düzenleyebildiği hesaplarda) ve sahibe açıktır. Hesabın kendi ayarı (Zorunlu / Zorunlu değil) bu ayardan önce gelir.',
         'secim', 'kapali', secenekler=[('kapali', 'Kapalı (isteğe bağlı)'), ('yonetici', 'Yöneticiler (sahip, süperadmin, onay yetkilileri)'),
                                         ('hepsi', 'Herkes')], okuyan='Panel (her istek)'),
    Ayar('IKI_ADIM_GUVEN_GUN', 'Güvenlik', '"Bu cihazda sorma" süresi (gün)',
         'Kod adımında "Bu cihazda N gün sorma" kutusu işaretlenirse o tarayıcı bu kadar gün kod istemez (şifre her zaman istenir). '
         'Şifre, rol değişikliği, iki adımlı doğrulamanın kapatılması ya da sıfırlanması bütün güvenilen cihazları iptal eder. '
         'Süreyi kısaltırsanız önceden güvenilen cihazlar da yeni süreye uyar (oluşturma tarihinden sayılır). '
         '0 = özellik kapalı (her girişte kod istenir; mevcut güvenilen cihazlar da kullanılamaz).',
         'tam', '30', 0, 365, okuyan='Giriş (kod adımı)', sifir='0 = kapalı'),
]
# ---------------------------------------------------------------- 2.6.0-Q: Telegram ve Gyazo (Gyazo öncelikli kanıt)
KAYIT += [
    Ayar('TELEGRAM_KANIT_MODU', 'Telegram ve Gyazo', 'Telegram\'da kanıt nasıl başlasın',
         'gorsel (varsayılan): personel görsel gönderir, Gyazo\'ya sunucu yükler, bot Gyazo\'dan hiç söz etmez. '
         'gyazo_once: önce Gyazo bağlantısı istenir (görsel de kabul edilir). '
         'yalniz_gyazo: yalnız bağlantı (açıklamasında Gyazo bağlantısı olan görsel ve panelden istenen görsel hariç). '
         'serbest: 2.5.7 gibi, otomatik yükleme yok.',
         'secim', 'gorsel', secenekler=[('gorsel', 'Görsel (bot Gyazo demez; sunucu yükler)'),
                                         ('gyazo_once', 'Gyazo öncelikli (görsel de kabul)'), ('yalniz_gyazo', 'Yalnız Gyazo bağlantısı'),
                                         ('serbest', 'Serbest (2.5.7 gibi)')], okuyan='Telegram botu (her mesaj)'),
    Ayar('TELEGRAM_GYAZO_OTOMATIK', 'Telegram ve Gyazo', 'Telegram görselini Gyazo\'ya otomatik yükle',
         'Açık: görselle gelen kanıt sunucuda saklanır ve arka planda Gyazo\'ya yüklenir. Kapalı: görsel yalnız sunucuda kalır.',
         'evet', '1', secenekler=_EVET, okuyan='Telegram botu'),
    Ayar('GYAZO_KOPYA_OTOMATIK', 'Telegram ve Gyazo', 'Gyazo bağlantılı kayıtların sunucu kopyası',
         'Açık: Gyazo bağlantılı her kaydın görseli sunucuya da kalıcı olarak kopyalanır (bağlantı ölse de kanıt kalır).',
         'evet', '1', secenekler=_EVET, okuyan='Web süreci (dakikalık tarama), Telegram botu'),
    Ayar('GYAZO_YUKLEME_DAKIKA', 'Telegram ve Gyazo', 'Dakikada en çok Gyazo yüklemesi',
         'Bekleyen görseller bu hızla Gyazo\'ya yüklenir (bütün süreçler için ortak sayılır).', 'tam', '20', 1, 60,
         okuyan='Web süreci (dakikalık tarama)'),
    Ayar('GYAZO_INDIRME_DAKIKA', 'Telegram ve Gyazo', 'Dakikada en çok sunucu kopyası indirme',
         '10 dakikayı geçmiş, sunucu kopyası olmayan Gyazo kayıtları bu hızla kopyalanır.', 'tam', '60', 1, 300,
         okuyan='Web süreci (dakikalık tarama)'),
    Ayar('GYAZO_HATALI_ESIK', 'Telegram ve Gyazo', 'Kaç başarısız denemede "link açılmıyor" sayılsın',
         '404 ve 410 tek denemede sayılır; öteki hatalar (503 dahil) bu kadar denemede.', 'tam', '3', 1, 20,
         okuyan='Gece görsel işi, dakikalık tarama'),
    Ayar('TELEGRAM_GYAZO_SONUC_BILDIR', 'Telegram ve Gyazo', 'Gyazo başarısını personele bildir',
         'Kapalı (önerilen): yalnız başarısızlıkta kısa bir mesaj gider; "gorsel" modunda (varsayılan) hiçbir sonuç bildirilmez. '
         'Açık: başarıda da "bağlantı eklendi" mesajı gider (gorsel modunda da başarı ve başarısızlık bildirilir; onay mesajı yine Gyazo\'dan söz etmez).',
         'evet', '0', secenekler=_EVET, okuyan='Telegram botu'),
]
SOZLUK = {a.ad: a for a in KAYIT}
_KULLANICI = re.compile(r'[a-z0-9_.]{1,40}')
_PENCERE = re.compile(r'(\d{1,2})(?:[:.](\d{2}))?\s*[-–]\s*(\d{1,2})(?:[:.](\d{2}))?')
_EVET_DEGERLER = {'1': '1', 'true': '1', 'evet': '1', 'acik': '1', 'açık': '1', 'on': '1', 'yes': '1',
                  '0': '0', 'false': '0', 'hayir': '0', 'hayır': '0', 'kapali': '0', 'kapalı': '0', 'off': '0', 'no': '0'}


# ---------------------------------------------------------------- okuma

def _istek_baglantisi():
    """Panel isteği içindeysek isteğin bağlantısı (testte panel.AYAR['DB']); değilse None."""
    try:
        from flask import has_request_context
    except Exception:  # pragma: no cover
        return None
    panel = sys.modules.get('app.panel')
    if panel is None or not has_request_context():
        return None
    try:
        return panel.baglanti()
    except Exception:
        return None


def _oku_tablo(conn):
    try:
        return {r[0][len(ONEK):]: r[1] for r in conn.execute("SELECT anahtar,deger FROM ayarlar WHERE anahtar LIKE 'ayar:%'")
                if r[0][len(ONEK):] in SOZLUK}
    except sqlite3.Error:
        return {}


def db_degerleri(conn=None):
    """{AD: kanonik değer} — yalnız veritabanında üzerine yazılmış KAYIT ayarları.
    conn verilmezse: panel isteğinde isteğin bağlantısı (istek boyunca önbellekli), değilse settings'teki veritabanı."""
    if conn is not None:
        return _oku_tablo(conn)
    istek = _istek_baglantisi()
    if istek is not None:
        from flask import g
        onbellek = g.get('_calisma_ayarlari')
        if onbellek is None:
            onbellek = _oku_tablo(istek)
            g._calisma_ayarlari = onbellek
        return onbellek
    from .settings import AYAR
    yol = AYAR.get('DB')
    if not yol or not os.path.exists(yol):
        return {}
    try:
        c = sqlite3.connect('file:' + os.path.abspath(yol) + '?mode=ro', uri=True, timeout=5)
    except sqlite3.Error:
        return {}
    try:
        return _oku_tablo(c)
    finally:
        c.close()


def _onbellegi_bosalt():
    try:
        from flask import g, has_app_context
        if has_app_context():
            g.pop('_calisma_ayarlari', None)
    except Exception:
        pass


def ust(ad, yedek, conn=None):
    """Veritabanında değer varsa o, yoksa 'yedek' (ör. açılışta .env'den okunmuş AYAR değeri)."""
    deger = db_degerleri(conn).get(ad)
    return yedek if deger is None else deger


def deger(ad, varsayilan=None, conn=None):
    """Öncelik: veritabanı > ortam (.env) > varsayilan > KAYIT varsayılanı. Ham metin döner (okuyucu kendi doğrulamasını yapar)."""
    d = db_degerleri(conn).get(ad)
    if d is not None:
        return d
    ortam = _ortam_ham(ad)
    if ortam is not None and str(ortam).strip() != '':
        return ortam
    if varsayilan is not None:
        return varsayilan
    a = SOZLUK.get(ad)
    return a.varsayilan if a else None


def _ortam_ham(ad):
    """Ortam değeri; DIS_GORSEL_PROXY tanımsızsa settings.py gibi GYAZO_PROXY'ye düşer."""
    ham = os.getenv(ad)
    if ham is None and ad == 'DIS_GORSEL_PROXY':
        ham = os.getenv('GYAZO_PROXY')
    return ham


def birlesik(ayar, conn=None):
    """ayar sözlüğünün (AYAR) kopyası; veritabanındaki KAYIT değerleri üstüne yazılmış olarak."""
    sonuc = dict(ayar or {})
    sonuc.update(db_degerleri(conn))
    return sonuc


# ---------------------------------------------------------------- doğrulama

def dogrula(ad, ham, conn=None):
    """Girdiyi kanonik metne çevirir; geçersizse Türkçe açıklamalı ValueError."""
    a = SOZLUK.get(ad)
    if a is None:
        raise ValueError('Bu ayar panelden değiştirilemez: %s. Değiştirilebilenler: python -m app.cli ayar --listele' % str(ad)[:60])
    metin = db.metin_temizle(ham, 400).strip()
    if a.tur == 'tam':
        try:
            sayi = int(metin)
        except (TypeError, ValueError):
            raise ValueError('%s: tam sayı girin (%d ile %d arası).' % (a.etiket, a.en_az, a.en_cok)) from None
        if sayi < a.en_az or sayi > a.en_cok:
            raise ValueError('%s: %d ile %d arasında olmalı (girilen: %d).' % (a.etiket, a.en_az, a.en_cok, sayi))
        return str(sayi)
    if a.tur == 'evet':
        sonuc = _EVET_DEGERLER.get(metin.casefold())
        if sonuc is None:
            raise ValueError('%s: Açık (1) ya da Kapalı (0) seçin.' % a.etiket)
        return sonuc
    if a.tur == 'secim':
        izinli = [k for k, _ in a.secenekler]
        if metin.lower() not in izinli:
            raise ValueError('%s: şunlardan biri olmalı: %s.' % (a.etiket, ', '.join(izinli)))
        return metin.lower()
    if a.tur == 'saat':
        if metin.casefold() in ('', '0', 'kapali', 'kapalı'):
            return '0'
        m = re.fullmatch(r'(\d{1,2})[:.](\d{2})', metin)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise ValueError('%s: SS:DD biçiminde girin (ör. 18:00) ya da kapatmak için 0.' % a.etiket)
        return '%02d:%02d' % (int(m.group(1)), int(m.group(2)))
    if a.tur == 'pencere':
        if metin == '':
            return ''
        m = _PENCERE.fullmatch(metin)
        if m:
            bas = _dk(m.group(1), m.group(2))
            bit = _dk(m.group(3), m.group(4))
            if bas is not None and bit is not None and bas < bit and bas < 24 * 60:
                return '%02d:%02d-%02d:%02d' % (bas // 60, bas % 60, bit // 60, bit % 60)
        raise ValueError('%s: SS:DD-SS:DD biçiminde ve başlangıç bitişten önce olmalı (ör. 08:00-20:00); bütün gün için boş bırakın.' % a.etiket)
    if a.tur == 'kullanicilar':
        adlar = []
        for parca in metin.split(','):
            parca = parca.strip()
            if not parca:
                continue
            if not _KULLANICI.fullmatch(parca):
                raise ValueError('%s: "%s" geçerli bir kullanıcı adı değil (küçük harf, rakam, _ ve .).' % (a.etiket, parca[:40]))
            if parca not in adlar:
                adlar.append(parca)
        if conn is not None and adlar:
            var = {r[0] for r in conn.execute('SELECT kullanici_adi FROM panel_kullanicilari WHERE aktif=1')}
            eksik = [x for x in adlar if x not in var]
            if eksik:
                raise ValueError('%s: etkin panel kullanıcısı bulunamadı: %s.' % (a.etiket, ', '.join(eksik)))
        return ','.join(adlar)
    if a.tur == 'metin':
        metin = metin.replace('\n', ' ').strip()
        if not metin:
            raise ValueError('%s: boş olamaz.' % a.etiket)
        if a.en_cok and len(metin) > a.en_cok:
            raise ValueError('%s: en çok %d karakter.' % (a.etiket, a.en_cok))
        return metin
    raise ValueError('Bilinmeyen ayar türü.')  # pragma: no cover


def _dk(saat, dakika):
    saat, dakika = int(saat), int(dakika or 0)
    if dakika > 59 or saat > 24 or (saat == 24 and dakika):
        return None
    return saat * 60 + dakika


# ---------------------------------------------------------------- yazma

def yaz(conn, ad, ham, kim, ip=None):
    """Doğrular, veritabanına yazar, İşlem Geçmişi'ne eski/yeni değerle satır ekler. Dönüş: kanonik değer."""
    yeni = dogrula(ad, ham, conn)
    with db.transaction(conn):
        eski = db.ayar_al(conn, ONEK + ad)
        if eski == yeni:
            return yeni
        db.ayar_yaz(conn, ONEK + ad, yeni)
        db.denetim_yaz(conn, kim, 'ayar_degistir', eski={'ad': ad, 'deger': eski, 'kaynak': 'veritabanı' if eski is not None else _env_kaynak(ad)},
                       yeni={'ad': ad, 'deger': yeni}, ip=ip, hedef_turu='ayar', hedef_id=ad)
    _onbellegi_bosalt()
    return yeni


def sil(conn, ad, kim, ip=None):
    """Veritabanındaki değeri siler (varsayılana / .env'e dön). Dönüş: silindiyse True."""
    if ad not in SOZLUK:
        dogrula(ad, '')  # Türkçe hata
    with db.transaction(conn):
        eski = db.ayar_al(conn, ONEK + ad)
        if eski is None:
            return False
        conn.execute('DELETE FROM ayarlar WHERE anahtar=?', (ONEK + ad,))
        db.denetim_yaz(conn, kim, 'ayar_varsayilan', eski={'ad': ad, 'deger': eski}, yeni={'ad': ad, 'deger': None, 'kaynak': _env_kaynak(ad)},
                       ip=ip, hedef_turu='ayar', hedef_id=ad)
    _onbellegi_bosalt()
    return True


def _env_kaynak(ad):
    ham = _ortam_ham(ad)
    return '.env' if ham is not None and (str(ham).strip() != '' or getattr(SOZLUK.get(ad), 'tur', '') in ('pencere', 'kullanicilar', 'saat')) else 'varsayılan'


# ---------------------------------------------------------------- sayfa / CLI görünümü

# Okuyucuların .env değerine gerçekte ne yaptığı (settings.py + hatirlatma.ayarlar + api + katalog + gorsel ile aynı kurallar).
# Ayarlar sayfası "Şu an geçerli değer" sütununu buna göre gösterir; panelden kaydetme ise dogrula() ile katıdır.
_UST_KIRPAN = {'HATIRLATMA_KONTROL_DK', 'HATIRLATMA_SAAT', 'BEKLEYEN_OZET_SAAT', 'KILIT_NABIZ_SN', 'INCELEME_KILIT_DK'}  # üst sınırı aşan değer sınıra indirilir
_EVET_BEYAZ = {'API_ACIK': ('1', 'true', 'evet', 'acik', 'açık', 'on', 'yes'),
               'GYAZO_PROXY': ('1', 'true', 'evet'), 'DIS_GORSEL_PROXY': ('1', 'true', 'evet')}


def okuyucu_degeri(ad, ham):
    """.env'deki ham metin için okuyucunun kullandığı kanonik değer ve kural: (değer, 'aynen'|'varsayilan'|'kirpildi'|'serbest')."""
    a = SOZLUK[ad]
    metin = str(ham).strip()
    if a.tur == 'tam':
        try:
            # API_DAKIKA_SINIRI doğrudan int() ile okunur; diğerleri settings.py'de int(float()) ile.
            sayi = int(metin) if ad == 'API_DAKIKA_SINIRI' else int(float(metin))
        except (TypeError, ValueError, OverflowError):
            return a.varsayilan, 'varsayilan'
        if ad == 'HATIRLATMA_KONTROL_DK' and sayi < 0:
            sayi = 0  # settings.py: negatif → 0 (iş kapalı)
        if sayi < a.en_az:
            return a.varsayilan, 'varsayilan'
        if sayi > a.en_cok:
            return (str(a.en_cok), 'kirpildi') if ad in _UST_KIRPAN else (str(sayi), 'serbest')
        return str(sayi), 'aynen'
    if a.tur == 'evet':
        kucuk = metin.lower()
        if ad in _EVET_BEYAZ:  # tanınmayan değer = kapalı (boş API_ACIK açık sayılır)
            if ad == 'API_ACIK' and kucuk == '':
                return '1', 'aynen'
            return ('1' if kucuk in _EVET_BEYAZ[ad] else '0'), 'aynen'
        return ('0' if metin.casefold() in ('0', 'false', 'hayir', 'hayır', 'no', 'kapali', 'kapalı') else '1'), 'aynen'
    if a.tur == 'secim':
        if ad == 'ONAYSIZ_GORUNUM':
            return ('gizle' if metin.lower() == 'gizle' else 'uyar'), 'aynen'
        izinli = [k for k, _ in a.secenekler]
        return (metin.lower(), 'aynen') if metin.lower() in izinli else (a.varsayilan, 'varsayilan')
    if a.tur == 'saat':
        if metin in ('', '0'):
            return '0', 'aynen'
        m = re.fullmatch(r'(\d{1,2})[:.](\d{2})', metin)
        if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
            return '%02d:%02d' % (int(m.group(1)), int(m.group(2))), 'aynen'
        return a.varsayilan, 'varsayilan'
    if a.tur == 'kullanicilar':
        adlar = []
        for parca in metin.split(','):
            parca = parca.strip()
            if parca and parca not in adlar:
                adlar.append(parca)
        return ','.join(adlar), 'aynen'
    if a.tur == 'metin':
        temiz = db.metin_temizle(metin, 200).replace('\n', ' ').strip()
        return (temiz, 'aynen') if temiz else (a.varsayilan, 'varsayilan')
    try:
        return dogrula(ad, metin), 'aynen'
    except ValueError:
        return a.varsayilan, 'varsayilan'


def _sinir_metni(a):
    return ' Panelden kaydederken %d–%d arası girin.' % (a.en_az, a.en_cok) if a.tur == 'tam' else ''


def tablo(conn):
    """Ayarlar sayfası ve CLI için satırlar: her ayarın GERÇEKTE kullanılan değeri ve nereden geldiği."""
    dbd = db_degerleri(conn)
    satirlar = []
    for a in KAYIT:
        ortam = _ortam_ham(a.ad)
        # Boş değer yalnız boşluğun anlamlı olduğu türlerde (pencere = bütün gün, alıcılar = tümü, saat = kapalı) ve görsel
        # anahtarlarında (boş = kapalı) 'tanımlı' sayılır.
        bos_anlamli = a.tur in ('pencere', 'kullanicilar', 'saat') or a.ad in ('GYAZO_PROXY', 'DIS_GORSEL_PROXY')
        ortam = None if ortam is None or (str(ortam).strip() == '' and not bos_anlamli) else str(ortam).strip()
        ortam_uyari, ortam_degeri, kural = None, None, None
        if ortam is not None:
            ortam_degeri, kural = okuyucu_degeri(a.ad, ortam)
            try:
                dogrula(a.ad, ortam)
                kati_gecerli = True
            except ValueError:
                kati_gecerli = False
            if kural == 'varsayilan':
                ortam_uyari = '.env değeri geçersiz (%r); okuyucu varsayılanı (%s) kullanıyor.%s' % (ortam[:40], a.varsayilan or '(boş)', _sinir_metni(a))
            elif kural == 'kirpildi':
                ortam_uyari = '.env değeri sınırın üstünde (%r); okuyucu %s ile sınırlıyor.%s' % (ortam[:40], ortam_degeri, _sinir_metni(a))
            elif kural == 'serbest':
                ortam_uyari = ('.env değeri panel sınırlarının dışında (%r); okuyucu yine de %s kullanıyor.%s'
                               % (ortam[:40], ortam_degeri, _sinir_metni(a)))
            elif not kati_gecerli:
                ortam_uyari = ('.env değeri panelin kabul ettiği biçimde değil (%r); okuyucu bunu %s olarak kullanıyor.'
                               % (ortam[:40], gosterim(dict(tur=a.tur, gecerli=ortam_degeri, secenekler=a.secenekler, sifir=a.sifir)) or '(boş)'))
            if a.ad == 'DIS_GORSEL_PROXY' and os.getenv('DIS_GORSEL_PROXY') is None:
                ortam_uyari = ((ortam_uyari + ' ') if ortam_uyari else '') + '.env\'de DIS_GORSEL_PROXY yok; GYAZO_PROXY değeri kullanılıyor.'
        if a.ad in dbd:
            gecerli, kaynak = dbd[a.ad], 'DB'
        elif ortam is not None and kural != 'varsayilan':
            gecerli, kaynak = ortam_degeri, '.env'
        else:
            gecerli, kaynak = a.varsayilan, 'varsayılan'
        satirlar.append(dict(ad=a.ad, grup=a.grup, etiket=a.etiket, yardim=a.yardim, tur=a.tur, varsayilan=a.varsayilan,
                             en_az=a.en_az, en_cok=a.en_cok, secenekler=a.secenekler, okuyan=a.okuyan, yeniden=a.yeniden, sifir=a.sifir,
                             gecerli=gecerli, kaynak=kaynak, db=dbd.get(a.ad), ortam=ortam, ortam_uyari=ortam_uyari))
        satirlar[-1]['varsayilan_gosterim'] = gosterim(dict(satirlar[-1], gecerli=a.varsayilan)) if a.varsayilan != '' else '(boş)'
    return satirlar


def gosterim(satir):
    """Değerin insan okur metni (boş pencere = bütün gün vb.)."""
    d = satir['gecerli']
    if satir['tur'] == 'evet':
        return 'Açık' if d == '1' else 'Kapalı'
    if satir['tur'] == 'secim':
        return dict(satir['secenekler']).get(d, d)
    if satir['tur'] == 'pencere' and d == '':
        return 'bütün gün'
    if satir['tur'] == 'kullanicilar' and d == '':
        return 'tüm süperadminler'
    if satir['tur'] in ('tam', 'saat') and str(d) == '0' and satir['sifir']:
        return '0 (kapalı)'
    return d
