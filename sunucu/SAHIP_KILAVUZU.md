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
