# Kanıt Paneli — Sahip (sistem sahibi) kılavuzu

Bu kılavuz, paneli kuran ve işleten kişi (operatör) içindir. Konusu, paneli firmaya teslim etmek ve teslimden sonra
teknik tarafı yalnız sizde tutmaktır.

## Roller kısaca

- **Sahip — sistem sahibi (teknik)**: siz. Her şeyi görür: Bot, Arşiv, Yedekler, Çalışma ayarları, API anahtarları,
  Erişim sınırı, Sistem durumu, IP verileri ve teknik işlem kayıtları. "Sistem" bildirimleri yalnız size gelir.
- **Süperadmin — firma yöneticisi**: firmanın tepe kullanıcısı. Bütün projeler ve kayıtlar, proje adminleri,
  Proje / Kategoriler. Teknik hiçbir şey görmez.
- **Proje admini / Düzenleyici / Görüntüleyici**: firma çalışanları, kendi projelerinde.

Saklanan değerler: `sahip`, `admin` (süperadmin) ve proje metinleri (`OF:oku,kt` gibi).

## Teslim öncesi kontrol listesi

1. **Sahip hesabı sizde.** Sahip olarak giriş yapın; sağ üstte "Sahip", Yönetim menüsünde "Yalnız sahip" başlığı görünmeli.
   Sahip yoksa sunucuda (`/opt/kanit-paneli` içinde):
   `runuser -u kanit -- .venv/bin/python -m app.cli kullanici-rol <sizin_adiniz> sahip`
   Panelden "Sahip yap" yalnız **hiç sahip olmamış** kurulumda süperadmine açıktır. Bir sahip tanımlandıktan sonra
   firma yöneticisi kendini sahip yapamaz; sahip hesabınız pasife alınsa ya da kilitlense bile.
2. **Sahip hesabınızda iki adımlı doğrulama açık.** Üst menü → 2FA. Kurtarma kodlarını panelin dışında saklayın.
   Telefon kaybında sunucuda: `runuser -u kanit -- .venv/bin/python -m app.cli 2fa-sifirla <ad>`.
3. **2FA politikası.** Çalışma ayarları → Güvenlik → "İki adımlı doğrulama zorunlu mu": en az **Yöneticiler**
   önerilir. Formdan açılan yeni hesaplar zaten varsayılan olarak zorunludur.
4. **Firma yöneticisine süperadmin hesabı açın** (Kullanıcılar → Yeni kullanıcı → Süperadmin; yazılı onay ister).
   Kendi sahip hesabınızı ona vermeyin, şifresini paylaşmayın.
5. **`ADMIN_IDS` yalnız sizin Telegram kimliğiniz.** `.env` içindeki `ADMIN_IDS` ve `ADMIN_PASSWORD`, Telegram'daki
   `/admin` komutlarını (yedekle, son hatalar, bakım, botu kapatma, engelleme) açar. Panel rolünden bağımsızdır. Firma
   yöneticisinin Telegram kimliğini **eklemeyin**.
   Kontrol: `grep -E '^ADMIN_IDS=' /opt/kanit-paneli/.env`.
6. **Erişim sınırı (IP izin listesi).** Firma panele sabit ofis adresinden giriyorsa Yönetim → Erişim sınırı'na ofis
   adresini ve kendi adresinizi ekleyin. Kendinizi dışarıda bırakmayın: sunucuda `python -m app.cli erisim-izin --goster`
   ve `--temizle` her zaman çalışır.
7. **Yedekler.** Yönetim → Yedekler'de son gece yedeğinin tarihi bugün ya da dün olmalı. Bir kez "Yedek al"
   deyip geri yükleme adımlarını okuyun. Sistem durumu kartında "Son yedek" yeşil olmalı.
8. **Sistem durumu yeşil.** Ana sayfadaki kartta kırmızı satır kalmamalı. Kırmızı satırın yanında çalıştırılacak komut yazar.
9. **API anahtarları.** Firmanın kullanmayacağı anahtarları iptal edin. Verdiğiniz anahtarlar için IP listesi tanımlayın.
10. **Deneme.** Süperadmin hesabıyla girin: Yönetim menüsünde yalnız "Firma" başlığı olmalı, `/bot` 403 vermeli,
    İşlem Geçmişi'nde IP sütunu olmamalı.

## Firmaya ne verilir

- Panel adresi ve süperadmin kullanıcı adı. Geçici şifreyi ayrı bir kanaldan verin; ilk girişte değişir ve 2FA kurulur.
- **FIRMA_KILAVUZU.md** (roller, günlük akış, neyi görmedikleri, size nasıl başvuracakları).
- Telegram botunun adı ve "kişiler nasıl onaylanır" bilgisi.
- **Verilmez:** sahip hesabı, sunucu (SSH) erişimi, `.env` ve özel ayar dosyası, `ADMIN_PASSWORD`, API anahtarları
  (firma ayrıca istemedikçe), yedek dosyaları.

## Teslimden sonra

- Bir proje kullanıcısını yalnız bazı kategorilerle sınırlamak için (2.5.6): panelde Kullanıcılar → Düzenle → Kategoriler: Seçili; sunucudan
  `runuser -u kanit -- .venv/bin/python -m app.cli kullanici-rol <ad> --kategori PROJE=KAT1,KAT2` (geri: `--kategori-temizle PROJE`).

- "Sistem" bildirimleri yalnız size gelir. Zildeki "Sistem: …" satırı, Sistem durumu kartını açar.
- İşlem Geçmişi'nde IP adreslerini ve teknik olayları (erişim engeli, CSRF, sunucu hatası, ayar, yedek, API anahtarı,
  Telegram yönetici girişi) yalnız siz görürsünüz. Firma yöneticisinin CSV indirmeleri de size "İşlem Geçmişi CSV"
  olarak görünür.
- Firma "bu sayfa teknik" uyarısıyla geldiğinde istenen işi siz yaparsınız: hatırlatma saati, yedekten dönüş, IP
  listesi, yeni süperadmin. 2FA sıfırlamayı 2.5.1'den beri süperadmin de yapar (sahip hesapları hariç); size yalnız
  sahip hesaplarının 2FA'sı ya da tek süperadminin kendi 2FA'sı kalır (sizde veya sunucuda `2fa-sifirla`).
- 2.5.1 güncellemesinden sonra 2FA'sı kurulu olmayan her hesap (sahip dahil) bir sonraki girişinde Google Authenticator
  kurar; kendi sahip hesabınızda 2FA kurulu değilse ilk girişte siz de kurarsınız.
- Firma yöneticisi ayrılırsa: hesabını pasife alın (yalnız sahip yapabilir), yeni süperadmin açın.

### 2.6.0-R: Şifre belirleme, görme ve İşlem Geçmişi

- **Şifre belirle**: Kullanıcılar → kişinin satırında **Düzenle** → İşlemler → **Şifre belirle**. "Yeni şifre (isteğe
  bağlı)" alanına şifreyi kendiniz yazın ya da boş bırakın (güçlü bir şifre üretilir). Kural: en az 8 karakter,
  kullanıcı adını içeremez, yaygın şifreler kabul edilmez. **Kaydet ve göster** deyince şifre ekranda bir kez görünür.
  "Kişi ilk girişte kendi şifresini belirlesin" kutusu varsayılan olarak işaretsizdir; işaretsizse şifre kalıcıdır.
  Kişinin açık oturumları kapanır. Siz her hesaba, süperadmin yalnız proje kullanıcılarına şifre belirler.
- **Geçerli şifreyi görme**: sizin ya da süperadminin belirlediği şifre, kişi değiştirene kadar Düzenle → İşlemler'in
  başında "Geçerli şifre" olarak durur. **Göster** şifreyi açar (30 saniye sonra yeniden gizlenir), **Kopyala** panoya
  alır. "Belirleyen" ve zaman da yazar. Her görüntüleme İşlem Geçmişi'ne "Şifre görüntüleme" olarak yazılır (aynı kişi
  için dakikada en çok bir satır). Şifrenin kendisi yalnız sizde; süperadmin şifreyi göremez. "Şifre görüntüleme"
  satırı teknik olaydır: süperadminin İşlem Geçmişi'nde görünmez, yalnız sizde görünür.
- Kişi şifresini kendisi değiştirirse (Şifre sayfası) ya da şifre sunucuda `sifre-sifirla` ile değişirse saklanan kopya
  silinir ve "Kişi kendi şifresini belirledi; görülemez. Gerekirse yeni şifre belirleyin." yazar. Kişi hiç giriş
  yapmadıysa ya da şifresi 2.6.0'dan önce veya sunucu komutuyla konduysa not "Saklanan şifre yok; görülemez (…)" der.
  Kişinin kendi seçtiği
  şifre hiçbir yerde saklanmaz; girişte yalnız tek yönlü özeti (scrypt) kullanılır. Pasife alma saklanan kopyayı silmez.
- Saklanan kopya, sunucunun oturum anahtarıyla (`.env`'deki `SESSION_SECRET` ya da veri klasöründeki `session.key`)
  şifrelidir. Veritabanı ya da yedek dosyası tek başına ele geçerse şifreler okunmaz; ama sunucuya kök (root) erişimi olan
  biri anahtarı da okuyup çözebilir. `SESSION_SECRET`'ı değiştirirseniz eski değeri bir süre `SESSION_SECRET_ESKI`'de
  tutun; eskisi oradan da silinirse saklanan şifreler okunamaz ("Saklanan şifre okunamıyor ... Yeni şifre belirleyin")
  ama kimsenin girişi etkilenmez, yalnız gerekli kişilere yeniden şifre belirlersiniz.
- **Kendi şifreniz**: Kullanıcılar sayfasındaki kendi satırınızda "Şifre belirle" yoktur (2.5.7'de bu işlem sizi panelden
  atıyordu). Kendi şifrenizi üst menüdeki **Şifre** sayfasından değiştirin; mevcut şifrenizi sorar, oturumunuz açık kalır.
  Şifrenizi unuttuysanız başka bir sahip size şifre belirleyebilir ya da sunucuda:
  `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli sifre-sifirla KULLANICI_ADI --uret`
  Komut güçlü bir geçici şifreyi terminale **bir kez** yazar ("Geçici şifre: …  (ilk girişte değiştirilecek)"); ilk
  girişte değiştirirsiniz. Bu şifre panelde saklanmaz. Kendi şifrenizi vermek isterseniz `--password-env` kullanın;
  yazdığınız şifre panelin kuralından geçer (`--uret` ile birlikte verilemez).
- **2FA sıfırlama** (telefon kaybı): Düzenle → İşlemler → **2FA sıfırla**, onay kutusuna kişinin kullanıcı adını yazın.
  Siz herkesinkini, süperadmin sahip hesapları dışındakileri sıfırlar; proje kullanıcıları bu sayfayı açamaz. Sunucuda:
  `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli 2fa-sifirla KULLANICI_ADI`.
- **İşlem Geçmişi** yalnız süperadmin ve sizde. Proje kullanıcılarında menü bağlantısı, ana sayfadaki "Son işlemler"
  kartı ve kayıt penceresindeki "İşlem geçmişi" bölümü yoktur; `/denetim` ve `/denetim.csv` 403 verir. Kayıt penceresinde,
  Kayıtlar listesindeki "İşlem hatası" rozetinin ipucunda ve Bekleyen sayfasında otomatik işlem hatasının ham metnini ve "Arşiv'den yeniden ilişkilendirebilirsiniz" yönlendirmesini yalnız siz
  görürsünüz (süperadmin hata metnini görür, Arşiv'i görmez).
- **Deneme** (güncellemeden sonra): (1) bir proje admini hesabıyla girin: menüde "İşlem Geçmişi" ve ana sayfada
  "Son işlemler" olmamalı, `/denetim` adresi 403 vermeli, bir kaydı açınca altta "İşlem geçmişi" bölümü olmamalı;
  (2) kendi hesabınızla Kullanıcılar → kendi satırınız → Düzenle: "Şifre belirle" yerine "Şifre değiştir" bağlantısı
  olmalı; (3) bir deneme hesabına şifre belirleyin, sayfayı yenileyin, Düzenle → **Göster** ile aynı şifreyi görün.

### 2.6.0-P: "Link açılmıyor" kutusu ve önbellek tekrar taraması

- Kayıtlar listesinde kırmızı **"Link açılmıyor"** kutusu, kaydın Gyazo linkinin son 10 dakika içinde açılamadığını söyler
  (görsel Gyazo'da silinmiş ya da Gyazo yanıt vermiyor). Bu bir görüntüleme durumudur; veritabanında hiçbir şey değişmez,
  10 dakika sonra link kendiliğinden yeniden denenir. Kalıcı liste için gece işinin `gyazo-acilamayan.csv` raporuna bakın.
  "Görsel yok" (—) yalnız gerçekten görseli olmayan kayıtlarda görünür.
- 10 dakikadan yeni kayıtların Gyazo görseli kalıcı önbelleğe yazılmaz (Gyazo görseli hazırlarken geçici bir resim
  verebilir); geçici kopya `data/tmp/gyazo/gecici/` altında tutulur ve 15 dakika sonra kendiliğinden silinir.
- Daha önce önbelleğe yanlış (hep aynı) görsel yazıldığından şüphelenirseniz sunucuda
  `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-onbellekle --tekrar-tara` çalıştırın;
  aynı görseli 3 ya da daha fazla farklı linkte taşıyan dosyalar listelenir. Silmek için aynı komuta `--sil` ekleyin
  (yalnız önbellek; görsel klasörüne dokunmaz). Ayrıntı: ADMIN_KOMUTLARI.md.

### 2.6.0-Q: Gyazo anahtarı, toplu yükleme, Sistem durumu

- **Anahtar kurmak / yenilemek:** `cd /opt/kanit-paneli && sudo .venv/bin/python deploy/configure-gyazo.py` (anahtar ekrana
  ve günlüğe yazılmaz), ardından `sudo systemctl restart kanit-web kanit-bot`.
- **Bekleyenleri hemen yüklemek:** `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-yukle --bekleyenler`
  (çıktı `GYAZO_YUKLE_TAMAM` ya da `GYAZO_YUKLE_DEVAM: kalan N`; anahtar yoksa çıkış kodu 2). Eski, yalnız sunucuda duran
  Telegram kayıtları kendiliğinden yüklenmez; isterseniz `--tarih-den YYYY-AA-GG` ekleyin. Önce `--kuru` ile sayıya bakın.
- **Eski kayıtların durumunu doldurmak (isteğe bağlı):** `… -m app.cli gyazo-durum-doldur --kuru`, sonra `--kuru`'suz.
- **Sistem durumu → Gyazo** satırı: gri (anahtar yok, bekleyen yok), sarı (anahtar yok ve bekleyen var; 1 saatten eski
  bekleyen; sonucu belirsiz kalan yükleme — Kayıtlar → Gyazo → kayıt → **Yeniden dene**), kırmızı (anahtar reddedildi ya da
  24 saattir hiç işlenmeyen bekleyen; size "Sistem" bildirimi de gelir). Bekleme süresi kaydın eklendiği günden değil,
  beklemenin başladığı andan sayılır: `--tarih-den` ile eski kayıtları yüklemek ya da anahtarı sonradan kurmak alarm üretmez.
  Sunucu kopyası olmayan Gyazo kayıtlarının sayısı satırda ayrıca yazılır, rengi değiştirmez. Satırdaki komut sırası:
  anahtarı kur → `sudo systemctl restart kanit-web kanit-bot` → `gyazo-yukle --bekleyenler`. Bot sayfasında
  "Gyazo kuyruğu: bekleyen N, yükleniyor N, son 24 saatte tamam N, hata N" satırı vardır.
- Ayarlar **Çalışma ayarları → Telegram ve Gyazo**'dadır (TELEGRAM_KANIT_MODU, dakika sınırları, hatalı eşiği).
- **2.6.1:** TELEGRAM_KANIT_MODU'nun varsayılanı `gorsel` oldu: personel görsel gönderir, Gyazo'ya sunucu yükler, bot
  Gyazo'dan söz etmez (Gyazo sonucu da kişiye bildirilmez; yalnız TELEGRAM_GYAZO_SONUC_BILDIR=1 ise). Ayar veritabanında
  açıkça `gyazo_once` yazılıysa o geçerli kalır. Hangisinin geçerli olduğunu görmek (salt okunur):
  `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli ayar --listele 2>/dev/null | grep TELEGRAM_KANIT_MODU`
  (ham değer değil etiket yazar: `Görsel (bot Gyazo deme…` = gorsel, `Gyazo öncelikli (görse…` = gyazo_once; köşeli
  parantezde DB / .env / varsayılan yazar). Varsayılana dönmek: `… -m app.cli ayar TELEGRAM_KANIT_MODU --sil`.

### 2.6.3: Red bildirimi anahtarı (BOT_RED_BILDIRIMI)

Panelde kayıt **Reddet** ile reddedilince, kaydı Telegram'dan eklemiş kişiye (son 30 günün kaydıysa) bot
"⛔ #N kaydın reddedildi. Neden: …" yazar. Mesaj onay bildirimi gibi `BOT_ONAY_TOPLAMA_SN` kadar (varsayılan 20 sn) bekletilir;
bu sürede red geri alınırsa gitmez, gittiyse geri almada ek mesaj gitmez. Anahtar **Çalışma ayarları → Bildirimler →
BOT_RED_BILDIRIMI** (varsayılan açık); `.env`'deki `BOT_ONAY_BILDIRIMI` / `BOT_SILME_BILDIRIMI` ile aynı adlandırmadadır.
Kapatmak: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli ayar BOT_RED_BILDIRIMI 0`
(ya da `.env`'e `BOT_RED_BILDIRIMI=0`); görmek: `… -m app.cli ayar --listele | grep BOT_RED_BILDIRIMI`.
`BILDIRIM_ONAY=1` ise red ve red geri alma, onay gibi öteki proje sorumlularına panel bildirimi olarak da gider.

### 2.6.0-S4: Teknik sayfalarda değişenler

- **Yedek indirme:** Yedek dosyaları (`.db.gz`) güvenlik gereği panelden indirilmez; sunucudan alınır (ör. SSH ile `scp`).
  Dosyada bütün kayıtlar, kullanıcılar ve ayarlar vardır. Yedekler sayfası bunu yazar; geri yükleme komutları listede durur.
- **Bot sayfası:** Onayla ve Engelle Telegram ID'yi yalnız rakam kabul eder (en çok 16 hane). Kayıtlı olmayan ID için "Onayı
  kaldır", "Engeli kaldır" ve "Tam sıfırla" hata verir; ileti sayfanın üstünde görünür, girdiğiniz ID kartta kalır. Eski
  sürümden kalan rakam dışı ID'ler listede görünür ve kaldırılabilir. İşlemden sonra sayfa yenilense de işlem tekrarlanmaz; ileti neyin kime yapıldığını söyler.
  Kişi detay sayfasında da (Bot → kullanıcı ID'si) aynı işlem düğmeleri vardır.
- **API anahtarları:** Yeni anahtar oluşturduktan sonra sayfayı yenilemek ikinci anahtar oluşturmaz (anahtar bir kez gösterilir).
  Dolu bir anahtar IP listesini tamamen boşaltmak için onay kutusuna anahtarın adını yazın.
