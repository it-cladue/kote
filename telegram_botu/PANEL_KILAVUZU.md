# Telegram Kampanya Botu — Web Yönetim Paneli Kullanım Kılavuzu

Sürüm: 9.0 (bot) · Panel 1.0 · Aralık 2026

Bu kılavuz, botun yanında gelen **web yönetim panelini** kurma, güvenli kullanma ve günlük işleri (bildirim gönderme, açılış ekranını değiştirme, telefon menüsünü düzenleme) tarayıcıdan yapma adımlarını anlatır. Telegram içindeki `/admin` paneli aynen çalışmaya devam eder; web paneli onun üstüne gelir ve aynı veritabanını kullanır.

## 1. Hızlı başlangıç

### 1.1 Gerekenler

- Python 3.10 veya üstü (Windows'ta `py` komutu, Linux'ta `python3`).
- BotFather'dan alınmış bot token'ı.
- Kendi sayısal Telegram ID'niz (`@userinfobot` ile öğrenebilirsiniz).

### 1.2 Kurulum adımları

1. Klasörü ZIP'ten çıkarın (örn. `C:\telegram_botu` veya `/opt/telegram_botu`).
2. `admins.txt` dosyasına yalnızca kendi sayısal Telegram ID'nizi yazın (her satıra bir yönetici).
3. Yönetici parolası özeti üretin:

```
py sifre_hash_olustur.py        (Windows)
python3 sifre_hash_olustur.py   (Linux)
```

   Çıkan `pbkdf2_sha256$...` değerini `config.txt` içindeki `PASSWORD_HASH=` satırına yapıştırın.
4. Aynı aracı bir kez daha çalıştırıp **panele özel** ikinci bir parola üretin; değeri `PANEL_PASSWORD_HASH=` satırına yapıştırın. (Boş bırakılırsa bot yönetici parolası kullanılır; panel bunu uyarıyla gösterir.)
5. `config.txt` içindeki `TOKEN=` satırına bot token'ınızı yazın. Linkleri (`REGISTER_LINK`, `LOGIN_LINK`, `ACTIVATE_LINK`, `SUPPORT_LINK`) sitenize göre doldurun.
6. Başlatın:

```
BASLAT.bat        (Windows — çift tıklayın)
./baslat.sh       (Linux)
```

7. Konsolda şu satırı görürsünüz: `🌐 Web paneli açık: http://127.0.0.1:8088/`. Tarayıcıda bu adresi açın.
8. Kullanıcı adı `admin` (config `PANEL_USER`), parola: panel parolanız. Ardından Telegram'da yöneticilere gelen **6 haneli kodu** girin.

> Not: Bu klasör daha önce ZIP olarak paylaşıldıysa BotFather'dan `/revoke` ile yeni token alın. Eski token başkalarının elinde olabilir.

### 1.3 Önemli dosyalar

| Dosya / klasör | Ne işe yarar |
|---|---|
| `bot.py` | Botun kendisi. Panel de bu süreç içinde açılır. |
| `web_panel.py` | Web paneli (yalnızca Python standart kütüphanesi; ek paket gerekmez). |
| `panel_static/` | Panelin CSS ve JavaScript dosyaları (harici kaynak kullanılmaz). |
| `config.txt` | Token, parola özetleri, linkler, panel ayarları. |
| `admins.txt` | Yönetici Telegram ID beyaz listesi. 2FA kodları buradaki kişilere gider. |
| `hitbet_bot.db` | Veritabanı (kullanıcılar, ayarlar, kampanyalar, gönderim geçmişi). |
| `panel_cache/` | Panelde önizleme için Telegram'dan indirilen medya kopyaları. |
| `backups/` | Haftalık ve elle alınan yedekler. |
| `bot.log` | Çalışma ve güvenlik günlüğü. |

## 2. Panel güvenliği

Panel varsayılan ayarlarıyla **yalnızca botun çalıştığı bilgisayardan** (127.0.0.1) açılabilir. Bu bilinçli bir tercihtir: tek kişilik bir yönetim aracı için en güvenli yol budur.

### 2.1 Koruma katmanları

| Katman | Davranış |
|---|---|
| Parola | PBKDF2-SHA256 (600.000 tur) özet; düz parola hiçbir yerde saklanmaz. |
| Telegram 2. adım | Parola doğruysa 6 haneli kod `admins.txt` yöneticilerine gönderilir; 5 dk geçerli, 3 yanlış denemede baştan. |
| Deneme sınırı | 5 hatalı giriş / 15 dk → IP 15 dk kilitlenir; kullanıcı adı başına 8 deneme → 30 dk. Her hatalı deneme güvenlik logundadır. |
| İstek hız sınırı | IP başına 240 istek/dk; aşımda 429. |
| Oturum | Sunucu tarafında tutulur. HttpOnly + SameSite=Strict çerez (HTTPS'de Secure). 30 dk boşta kalma, 12 saat mutlak süre. Çerez başka tarayıcıdan/IP'den kullanılırsa oturum düşer. |
| CSRF | Her formda oturuma bağlı gizli belirteç + tarayıcının Origin / Sec-Fetch-Site başlıkları denetlenir. |
| Tarayıcı başlıkları | CSP (yalnızca kendi dosyaları), X-Frame-Options DENY, nosniff, Referrer-Policy, Cache-Control no-store, HTTPS'de HSTS. |
| Girdi temizliği | Botla aynı temizleyiciler (HTML kaçışı, URL doğrulama, kontrol karakteri silme). Yüklenen dosyanın içeriği (imzası) uzantıyla karşılaştırılır. |
| Dosya erişimi | Ekran görüntüsü ve medya dosyaları yalnızca kendi klasörleri içinde sunulur (yol kaçışı engellenir). |
| Denetim izi | Her panel işlemi `admin_logs` tablosuna `panel:` ön ekiyle, kullanıcı adı ve IP ile yazılır (Loglar sayfası). |

### 2.2 Uzaktan erişim (başka bilgisayardan / telefondan)

Üç güvenli seçenek vardır; **doğrudan 0.0.0.0 + HTTP** kullanmayın.

1. **SSH tüneli (önerilen):** Kendi bilgisayarınızdan `ssh -L 8088:127.0.0.1:8088 kullanici@sunucu` çalıştırın, ardından tarayıcıda `http://127.0.0.1:8088` açın. Sunucuda hiçbir port açmanız gerekmez.
2. **HTTPS ters vekil:** nginx veya Caddy ile `panel.siteniz.com` → `127.0.0.1:8088`. `config.txt` içinde `PANEL_TRUST_PROXY=1` yapın ki gerçek IP'ler loglansın ve IP kilidi doğru çalışsın. Ters vekilde ayrıca IP kısıtlaması / temel kimlik doğrulama eklemek iyi olur.
3. **Doğrudan HTTPS:** `PANEL_HOST=0.0.0.0`, `PANEL_TLS_CERT=/yol/cert.pem`, `PANEL_TLS_KEY=/yol/key.pem` ve mutlaka `PANEL_ALLOWED_IPS=...` (sadece sizin IP'leriniz).

### 2.3 Güvenlik sayfası

Panelde **Güvenlik** sayfasından:

- Panel parolasını değiştirebilirsiniz (yeni parola en az 14 karakter, 3 karakter sınıfı). Değişince diğer oturumlar kapanır.
- Açık oturumlarınızı görür, diğerlerini tek tıkla kapatırsınız.
- Dinlenen adres, HTTPS, 2FA, IP listesi gibi güvenlik durumunu özet tabloda görürsünüz.

### 2.4 config.txt panel ayarları

| Anahtar | Varsayılan | Açıklama |
|---|---|---|
| `PANEL_ENABLED` | 1 | 0 yapılırsa panel hiç açılmaz. |
| `PANEL_HOST` | 127.0.0.1 | Dinlenen adres. |
| `PANEL_PORT` | 8088 | Port. |
| `PANEL_USER` | admin | Giriş kullanıcı adı. |
| `PANEL_PASSWORD_HASH` | (boş) | Panele özel parola özeti. Boşsa bot parolası. |
| `PANEL_2FA_TELEGRAM` | 1 | Telegram kodu ile ikinci adım. |
| `PANEL_SESSION_MINUTES` | 30 | Boşta kalma süresi. |
| `PANEL_ALLOWED_IPS` | (boş) | Virgülle IP beyaz listesi. |
| `PANEL_TLS_CERT` / `PANEL_TLS_KEY` | (boş) | PEM sertifika + anahtar → HTTPS. |
| `PANEL_TRUST_PROXY` | 0 | Ters vekil arkasında 1. |
| `PANEL_PUBLIC_URL` | (boş) | Konsolda gösterilecek dış adres. |

## 3. Panel sayfaları

Sol menüdeki sayfalar ve ne işe yaradıkları:

| Sayfa | Amaç |
|---|---|
| 📊 Özet | Kullanıcı sayıları, yeni şikayet/ekran görüntüsü, bekleyen zamanlı mesaj, son gönderimler, hızlı işlemler. |
| 📣 Bildirim Gönder | Toplu mesaj / duyuru oluşturma, canlı önizleme, hemen gönder / test / zamanla / şablon. |
| 📅 Zamanlı & Geçmiş | Bekleyen zamanlı mesajları yönetme (saat değiştir, şimdi gönder, iptal), gönderim geçmişi, şablonlar. |
| 🚀 Açılış Ekranı | START öncesi bot profili + /start sonrası karşılama, kampanya vitrini, akış seçenekleri. |
| 📱 Telefon Menüsü | Sol alt buton (PLAY/⌘), alt klavye, "/" komut listesi, ana menü ızgarası. |
| 🔗 Linkler & Metinler | Tüm linkler, buton yazıları, destek kanalları, ekran görüntüsü ayarları, özellik anahtarları. |
| 🖼 Medya Kütüphanesi | Foto/video yükleme, kampanya veya karşılama medyası seçme, silme. |
| 🎯 Kampanya / Duyuru / SSS | Kampanya/turnuva, duyuru ve SSS oluşturma, düzenleme, aktif/pasif, silme. |
| 👥 Kullanıcılar | Arama, segment atama, ban / ban kaldırma. |
| 🆔 Site ID Kayıtları | Arama, CSV / Excel indirme. |
| 📨 Şikayetler | Listeleme ve "çözüldü" işaretleme. |
| 📸 Ekran Görüntüleri | Kayıtları görme, dosyayı açma, "incelendi" işaretleme. |
| 🧾 Loglar | Yönetici işlemleri, güvenlik olayları, bot.log son satırları. |
| 💾 Yedekler | Yedek listesi, anında yedek alma. |
| 🔐 Güvenlik | Parola değiştirme, oturumlar, güvenlik durumu. |

Sağ üstteki yeşil rozet botun Telegram'a bağlı olduğunu gösterir; kırmızıysa token veya ağ sorunu vardır (bot.log'a bakın).

## 4. Bildirim (toplu mesaj) paylaşım sistemi

**Bildirim Gönder** sayfası, Telegram'daki `/bildirim` sihirbazının tamamını tek formda sunar.

### 4.1 Mesaj içeriği

- **Başlık:** kalın görünür.
- **Metin:** 3000 karaktere kadar. Vurgular: `**kalın**`, `__italik__`, `++altı çizili++`, `~~üstü çizili~~`, `||gizli||`. Tıklanabilir yazı: `[[TIKLA|https://site.com]]` — kullanıcı yalnızca TIKLA yazısını görür.
- **Promosyon kodları:** her satıra bir kod (harf, rakam, `-`, `_`). "Kopyalanabilir" kodlar dokununca kopyalanır; "Gizli" kodlar dokununca açılır.
- **Medya:** kütüphaneden foto/video. Medyalı mesajlarda açıklama en fazla 1024 karakter olabilir (Telegram kuralı; panel uyarır).
- **Butonlar:** en fazla 2 link butonu; her biri için yazı + https link gerekir.

Sağdaki **canlı önizleme** yazdıkça güncellenir. Cihaz seçiciden **Telefon / Tablet / PC (Telegram Desktop)** görünümüne, "Koyu tema" ile karanlık moda geçebilirsiniz.

### 4.2 Hedef kitle

| Seçenek | Kime gider |
|---|---|
| Herkes | Bota /start yazmış, engelli olmayan herkes. |
| Son 24 saat aktif | Son 24 saatte botla etkileşen kullanıcılar. |
| Site ID bağlı üyeler | Profilinde Site ID kayıtlı olanlar. |
| Yeni Üyeler / Aktif Kullanıcılar | Otomatik segmentler (ilk 7 gün / son 48 saat). |
| Platin, Altın, Gümüş, Bronz | Elle atanmış VIP segmentleri. |
| Site ID listesi | Yazdığınız Site ID'lere bağlı kullanıcılar (virgül veya satır ile ayırın). |
| Telegram ID listesi | Yazdığınız Telegram ID'ler. |

Engelli kullanıcılar ve bota hiç /start yazmamış kişiler hiçbir listeye girmez (Telegram botların davet edilmeden mesaj atmasına izin vermez).

### 4.3 Ne yapılsın?

- **Şimdi gönder:** gönderim arka planda başlar; sayfa hemen Geçmiş'e döner. Bitince yöneticilere Telegram'dan "PANEL GÖNDERİMİ TAMAMLANDI" raporu gelir (başarılı / başarısız / engellemiş kişi sayısı).
- **Önce bana test gönder:** mesaj yalnızca `admins.txt` yöneticilerine gider. Gerçek gönderimden önce her zaman önerilir.
- **Zamanla:** tarih ve saat seçin. Zamanlayıcı her dakika kontrol eder; gönderimden 5 dk önce (config `SCHED_NOTIFY_MINUTES`) yöneticilere önizlemeli hatırlatma gider. Bekleyen kayıtları **Zamanlı & Geçmiş** sayfasından iptal edebilir, saatini değiştirebilir veya hemen gönderebilirsiniz.
- **Şablon olarak kaydet:** aynı mesajı tekrar kullanmak için. Şablonlar sayfasından "Düzenle & gönder" ile forma geri yüklenir.

**Hızlı bildirimler:** "Hızlı: giriş adresi değişti" ve "Hızlı: Mini App güncellendi" bağlantıları formu hazır metin ve güncel linkle doldurur; kontrol edip gönderirsiniz.

## 5. Açılış ekranını değiştirme

**Açılış Ekranı** sayfası kullanıcının gördüğü her şeyi üç bölümde toplar. Sağdaki önizlemede **START öncesi** ve **START sonrası** sekmeleri vardır.

### 5.1 START'a basmadan önce görünen

Telegram, kullanıcı bota ilk girdiğinde bot profilini ve "Bu bot ne yapabilir?" kutusunu gösterir; altında BAŞLAT düğmesi vardır. Panelden:

- **Bot adı** (isteğe bağlı; Telegram günde sınırlı değişikliğe izin verir),
- **Kısa tanıtım** (profil kartında, 120 karakter),
- **"Bu bot ne yapabilir?" metni** (512 karakter)

alanlarını düzenleyip **Kaydet + Telegram profilini güncelle** düğmesine basın. Sonuç satırları sayfanın üstünde görünür (✅ / ⚠️).

### 5.2 /start sonrası karşılama

- Karşılama metni (`{name}` kullanıcının adıyla değişir), karşılama medyası (kütüphaneden veya https URL),
- Üye Ol / Giriş / Konsol butonları (yazı + link),
- Kanal linki ve mesajı (boş bırakılırsa kanal mesajı gönderilmez).

### 5.3 Günün kampanyası

Karşılamanın hemen ardından gelen medya + açıklama: başlık, açıklama, tıklanabilir yazı, kampanya kodu (kopyalanabilir/gizli), Aktif Et butonu. Medyayı kütüphaneden seçin ya da https URL verin; ikisi de boşsa `images/promo.jpg` kullanılır.

### 5.4 Akış seçenekleri

- **Açılışta Site ID sor:** açıksa kayıtsız kullanıcıya önce Site ID sorulur, onaylandıktan sonra kampanya akışı başlar (önizleme bu akışı gösterir).
- **Açılışta büyük ANA MENÜ mesajını gönder:** kapalıyken menü yalnızca alt klavyede / `/menu` komutundadır.

Metin ve link değişiklikleri **anında** geçerlidir; bot yeniden başlatılmaz.

## 6. Telefon menüsünü A'dan Z'ye düzenleme

**Telefon Menüsü** sayfası, kullanıcının telefonunda gördüğü dört menü öğesini yönetir. Önizlemede **Alt klavye / "/" komutları / Ana menü** sekmeleri vardır.

### A) Sol alt buton

- **⌘ Komut menüsü:** Telegram'ın standart komut simgesi; komut listesi her istemcide görünür.
- **🎮 PLAY:** yazı alanının yanında büyük bir web-app butonu. Yazısı ve açacağı https link ayarlanır (boşsa güncel giriş linki). Dikkat: PLAY modunda Telegram ⌘ simgesini gizler; komutlar "/" yazınca yine açılır.

### B) Alt klavye (kalıcı buton menüsü)

Satır ekleyin, satıra buton ekleyin, yazıyı değiştirin, ok tuşlarıyla sırayı değiştirin, ✕ ile kaldırın. Bir satırda en fazla 4 buton, en fazla 12 satır. Buton yazısı serbesttir ama botun o butonu tanıması için bilinen kelimelerden biri geçmelidir (menü, giriş, bonus, slot, spor, para yatır, para çek, duyuru, sss, destek, profil, ekran görüntüsü…). Tanınmayan bir yazı kaydedilirken sarı uyarı verilir.

### C) Komut menüsü

"/" yazınca ve ⌘ simgesinde çıkan liste. Komut adı küçük harf/rakam/alt çizgi; açıklama serbest (emoji kullanılabilir). Sıra burada nasılsa menüde öyle görünür. Yalnızca botta tanımlı komutlar çalışır (start, menu, giris, miniapp, bonuslar, yeniuye, slot, spor, banaozel, turnuvalar, parayatir, paracek, duyurular, sss, destek, profil, ekran, iptal).

### D) Ana menü ızgarası

`/menu` ile veya alt klavyedeki "Ana Menü" ile açılan inline buton tablosu. Her satırda en fazla 3 buton. Her butonun **işlevi** (Siteye Giriş, Mini App, Güncel Bonuslar, … Canlı Destek) açılır listeden seçilir, **yazısı** istenirse değiştirilir. Başlık ve açıklama metni de buradan.

### Kaydetme

- **Kaydet:** alt klavye ve ana menü yeni mesajlarda hemen geçerli olur; sol alt buton anında güncellenir.
- **Kaydet + Telegram'a uygula:** komut listesini ve sol alt butonu Telegram'a kaydeder, sonucu satır satır gösterir.
- **Varsayılanlara dön:** tüm menü ayarları `config.txt` değerlerine döner.

Kullanıcılar değişikliği bir sonraki `/start` veya `/menu` yazdıklarında görür; Telegram istemcisi komut listesini birkaç dakika önbelleğe alabilir.

## 7. Diğer günlük işler

- **Medya yükleme:** Medya Kütüphanesi'nde dosya seçip Yükle'ye basın. Dosya, seçtiğiniz yöneticinin Telegram sohbetine gönderilir (Telegram'da saklanır) ve kütüphaneye düşer. Ardından "Kampanya medyası yap" veya "Karşılama medyası yap". Aktif kampanya medyası silinemez.
- **Kullanıcılar:** Telegram ID, @kullanıcı adı veya ad ile arayın. Segment atayın, banlayın (yöneticiler banlanamaz) veya banı kaldırın.
- **Site ID kayıtları:** CSV ve Excel dosyaları veritabanından anlık üretilir; formül enjeksiyonuna karşı korumalıdır.
- **Ekran görüntüleri:** kullanıcıların gönderdiği kayıtlar; dosya adı kategori + tarih + girilen bilgilerden oluşur. Dosyayı panelden açabilir, "İncelendi" işaretleyebilirsiniz.
- **Kampanya / duyuru / SSS:** Telegram'daki `/admin` sihirbazlarının web karşılığıdır. Sayfanın altındaki **Yeni kampanya / turnuva**, **Yeni duyuru**, **Yeni SSS** sekmelerinden birini seçip formu doldurun; tablodaki **Düzenle** ile mevcut kaydı aynı formda güncelleyin. Kampanya formunda kategori (Güncel Bonuslar, Yeni Üye, Slot, Spor, Özel, Turnuvalar), hedef kitle (herkes / yeni / aktif / segment), medya (kütüphaneden), buton yazısı + linki, ödül havuzu, katılım şartları ve bitiş tarihi bulunur. Bitiş verilen kampanya süresi dolunca otomatik yayından kalkar ve bot son gün / son 2 saat hatırlatması gönderir. Metinlerde `**kalın**`, `__italik__`, `[[TIKLA|https://...]]` kullanılabilir; HTML etiketleri güvenlik için düz yazıya çevrilir.
- **Yedek:** Yedekler sayfasında "Şimdi yedek al". Haftalık otomatik yedek de alınır. `backups/` klasörünü düzenli olarak başka bir diske kopyalayın.

## 8. Sorun giderme

| Belirti | Çözüm |
|---|---|
| Panel adresi açılmıyor | Konsolda "Web paneli açık" satırı var mı? `PANEL_ENABLED=1` mi? Port başka programda kullanılıyorsa `PANEL_PORT` değiştirin. |
| "Doğrulama kodu gönderilemedi" | Bot Telegram'a bağlı değil (token, internet) ya da yönetici bota hiç /start yazmamış. Geçici olarak `PANEL_2FA_TELEGRAM=0` yapıp botu yeniden başlatabilirsiniz. |
| Kod gelmiyor | Kod `admins.txt` içindeki ID'lere gider; her yönetici bota en az bir kez /start yazmış olmalı. |
| "Hesap geçici olarak kilitli" | 15 dk bekleyin veya botu yeniden başlatın (kilitler bellekte tutulur). |
| Gönderim 0 kişiye gitti | Hedef kitlede kimse yok: kullanıcılar bota /start yazmamış ya da engelli. |
| Komut listesi telefonda değişmedi | Telegram istemcisi önbelleğe alır; sohbeti kapatıp açın veya birkaç dakika bekleyin. "Kaydet + Telegram'a uygula" sonucunda ✅ satırı olmalı. |
| Önizlemede medya çıkmıyor | Panel medyayı Telegram'dan indirir; ilk açılışta birkaç saniye sürebilir. `panel_cache/` klasörü yazılabilir olmalı. |
| Sayfa 403 "Güvenlik belirteci geçersiz" | Sayfa uzun süre açık kalmış; yenileyip tekrar deneyin. |

## 9. Sürüm notları — v9.0 (web paneli)

- Yeni: Web yönetim paneli (`web_panel.py`, `panel_static/`). Harici paket gerektirmez; bot ile aynı süreçte açılır.
- Yeni: Bildirim paylaşım sistemi — canlı önizleme, telefon/tablet/PC görünümü, koyu tema, test gönderimi, zamanlama, şablonlar, geçmiş.
- Yeni: Açılış ekranı editörü — START öncesi bot profili (ad, kısa tanıtım, "bu bot ne yapabilir") ve /start akışı tek sayfada.
- Yeni: Telefon menüsü editörü — sol alt buton, alt klavye, "/" komutları ve ana menü ızgarası sürükle-bırak benzeri düzenleme.
- Bot: menü, komut, açılış ve tanıtım ayarları artık veritabanından canlı okunur; yeniden başlatma gerekmez. `main_menu_layout`, `user_commands`, `reply_menu_buttons`, `menu_button_mode`, `bot_name/description` ayarları eklendi.
- Bot: toplu gönderimde `tgids:` hedefi (Telegram ID listesi) ve `get_users_by_ids`.
- Güvenlik: panel için Telegram 2FA, deneme kilidi, CSRF, CSP, oturum bağlama, denetim izi; `config.txt`'ye `PANEL_*` anahtarları.
- Yeni: Kampanya / Duyuru / SSS sayfasında web formuyla oluşturma ve düzenleme (kategori, hedef kitle, medya, buton, ödül havuzu, şartlar, bitiş). Telegram sihirbazlarıyla aynı veritabanı alanları kullanılır.
- Testler: `test_panel.py` (kimlik doğrulama, CSRF, hız sınırı, ayar kaydı, gönderim, medya yükleme, içerik oluşturma/düzenleme, 2FA akışı). Mevcut `test_bot.py` korunuyor.
