# Telegram Kampanya Botu — Web Yönetim Paneli Kullanım Kılavuzu

Sürüm: 9.2 (bot) · Panel 1.2 · Aralık 2026

Bu kılavuz, botun yanında gelen **web yönetim panelini** kurma, güvenli kullanma ve günlük işleri (bildirim gönderme, açılış ekranını değiştirme, telefon menüsünü düzenleme) tarayıcıdan yapma adımlarını anlatır. Telegram içindeki `/admin` paneli aynen çalışmaya devam eder; web paneli onun üstüne gelir ve aynı veritabanını kullanır.

## 1. Hızlı başlangıç

### 1.1 Gerekenler

- Ubuntu sunucu (root veya sudo erişimi); Python 3.10+ zaten kuruludur. Aynı sunucuda Plesk veya başka paneller çalışıyor olabilir; bot onlara dokunmaz.
- BotFather'dan alınmış bot token'ı.
- Kendi sayısal Telegram ID'niz (`@userinfobot` ile öğrenebilirsiniz).
- Bilgisayarınızda bir SSH istemcisi (Windows PowerShell'deki `ssh` yeterlidir).

Bot dışarıya bağlanır (polling); sunucuda gelen port açmak gerekmez. Yalnızca web paneli `127.0.0.1:8088`'de dinler ve dışarıdan SSH tüneli ya da alan adı üzerinden ulaşılır.

### 1.2 Sunucuya kurulum (GitHub'dan, yalnızca bot klasörü)

Komutları sunucuda root olarak sırayla çalıştırın.

1. Paketler ve botun kendi kullanıcısı:

```
apt install -y git python3-venv
useradd -r -m -d /opt/telegram_botu -s /usr/sbin/nologin kampanyabot
```

2. Depodan yalnızca `telegram_botu` klasörünü alın ve çalışma klasörüne kopyalayın:

```
cd /opt && git clone --depth 1 --filter=blob:none --sparse --branch DAL_ADI https://github.com/it-cladue/kote.git kote-src
cd /opt/kote-src && git sparse-checkout set telegram_botu
```

   `DAL_ADI` yerine size iletilen depo dalının adını yazın (GitHub sayfasındaki dal seçicide görünür).

```
cp -r /opt/kote-src/telegram_botu/. /opt/telegram_botu/ && chmod +x /opt/telegram_botu/baslat.sh
```

3. Ayarlar: `nano /opt/telegram_botu/config.txt` → `TOKEN=` satırına BotFather token'ı; `PASSWORD=` yönetici parolası (hazır `htest123`, değiştirin). `nano /opt/telegram_botu/admins.txt` → yalnızca kendi Telegram ID'niz. Linkleri (`REGISTER_LINK`, `LOGIN_LINK`...) ister burada, ister sonra panelden doldurun. Ardından izinler:

```
chown -R kampanyabot:kampanyabot /opt/telegram_botu
chmod 700 /opt/telegram_botu && chmod 600 /opt/telegram_botu/config.txt /opt/telegram_botu/admins.txt
```

4. Aynı token başka bir yerde (ör. bilgisayarınızda BASLAT.bat) çalışıyorsa önce onu kapatın. Deneme çalıştırması:

```
sudo -u kampanyabot /opt/telegram_botu/baslat.sh
```

   İlk çalıştırma `.venv` sanal ortamını kurar (1-2 dk). `🌐 Web paneli açık: http://127.0.0.1:8088/` satırını görünce Telegram'da `/start` deneyin; Ctrl+C ile durdurun.

5. Kalıcı servis (sunucu yeniden başlasa da açılır; panelden "yeniden başlat" ve token değişimi bu serviste çalışır):

```
tee /etc/systemd/system/kampanyabot.service >/dev/null <<'EOF'
[Unit]
Description=Telegram Kampanya Botu
After=network-online.target

[Service]
User=kampanyabot
WorkingDirectory=/opt/telegram_botu
ExecStart=/opt/telegram_botu/baslat.sh
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload && systemctl enable --now kampanyabot
systemctl status kampanyabot --no-pager
```

6. Panele giriş: bilgisayarınızda ayrı bir pencerede tünel açın ve açık bırakın:

```
ssh -L 8088:127.0.0.1:8088 root@SUNUCU_IP
```

   Tarayıcıda `http://127.0.0.1:8088/` → kullanıcı adı `admin`, parola `config.txt` içindeki `PASSWORD`. İsterseniz Güvenlik → Google Authenticator kur (bkz. 2.8). Alan adıyla HTTPS erişimi için bkz. 2.7.

**Günlük komutlar:**

| İş | Komut |
|---|---|
| Durum | `systemctl status kampanyabot` |
| Yeniden başlat | `systemctl restart kampanyabot` |
| Durdur / başlat | `systemctl stop kampanyabot` / `systemctl start kampanyabot` |
| Canlı log | `tail -f /opt/telegram_botu/bot.log` veya `journalctl -u kampanyabot -f` |
| Güncelleme | `cd /opt/kote-src && git pull && rsync -a --exclude config.txt --exclude admins.txt --exclude 'hitbet_bot.db*' --exclude .venv telegram_botu/ /opt/telegram_botu/ && chown -R kampanyabot:kampanyabot /opt/telegram_botu && systemctl restart kampanyabot` |
| Yedek | Panel → Yedekler → "Şimdi yedek al"; dosyalar `/opt/telegram_botu/backups/` |

> Windows'ta deneme için: klasörü açın, `config.txt` ve `admins.txt`'yi doldurun, `BASLAT.bat` çift tıklayın (Python 3.10+ gerekir, `py` komutu). Aynı token'ı sunucuyla aynı anda çalıştırmayın.

### 1.3 Önemli dosyalar

| Dosya / klasör | Ne işe yarar |
|---|---|
| `bot.py` | Botun kendisi. Panel de bu süreç içinde açılır. |
| `web_panel.py` | Web paneli (yalnızca Python standart kütüphanesi; ek paket gerekmez). |
| `panel_static/` | Panelin CSS ve JavaScript dosyaları (harici kaynak kullanılmaz). |
| `config.txt` | Token, parola özetleri, linkler, panel ayarları. |
| `admins.txt` | Telegram'da `/admin` yazabilecek yöneticilerin sayısal ID listesi. |
| `Panel_Kullanici_Kilavuzu.pdf` | Panel kullanıcılarına verilecek kısa kullanım kılavuzu (kurulum/sunucu bilgisi içermez; `python3 kullanici_kilavuzu_olustur.py` ile yenilenir). |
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
| İkinci adım (isteğe bağlı) | Google Authenticator kodu; panelden kurulur, yeni kullanıcıda zorunlu kılınabilir (bkz. 2.8). Telegram'a kod gönderilmez. |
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
- Dinlenen adres, HTTPS, Google Authenticator durumu, IP listesi gibi güvenlik durumunu özet tabloda görürsünüz.

### 2.4 config.txt panel ayarları


| Anahtar | Varsayılan | Açıklama |
|---|---|---|
| `PANEL_ENABLED` | 1 | 0 yapılırsa panel hiç açılmaz. |
| `PANEL_HOST` | 127.0.0.1 | Dinlenen adres. |
| `PANEL_PORT` | 8088 | Port. |
| `PANEL_USER` | admin | Giriş kullanıcı adı. |
| `PANEL_PASSWORD` | (boş) | Panele özel parola (düz yazı). Boşsa `PASSWORD` kullanılır. |
| `PANEL_PASSWORD_HASH` | (boş) | İsteğe bağlı hazır özet (`sifre_hash_olustur.py`); doluysa `PANEL_PASSWORD` yerine geçer. |
| `PANEL_2FA_TELEGRAM` | — | Kaldırıldı (Telegram kodu yok). İkinci adım: Google Authenticator, panelden kurulur. |
| `PANEL_SESSION_MINUTES` | 30 | Boşta kalma süresi. |
| `PANEL_ALLOWED_IPS` | (boş) | Virgülle IP beyaz listesi. |
| `PANEL_TLS_CERT` / `PANEL_TLS_KEY` | (boş) | PEM sertifika + anahtar → HTTPS. |
| `PANEL_TRUST_PROXY` | 0 | Ters vekil arkasında 1. |
| `PANEL_PUBLIC_URL` | (boş) | Konsolda gösterilecek dış adres. |

## 2.5 Panel kullanıcıları ve roller (yetkilendirme)

Panel birden çok kişi tarafından, farklı yetkilerle kullanılabilir. **Güvenlik → Panel kullanıcıları ve yetkiler** kartından (yalnızca Yönetici görür) kullanıcı eklenir.

| Rol | Yapabildikleri |
|---|---|
| **Yönetici** | Her şey: panel kullanıcıları, entegrasyonlar (yapay zeka, webhook, API anahtarları), tüm işlemler |
| **Editör** | Bildirim gönderme, açılış ekranı, telefon menüsü, linkler & metinler, medya, kampanya / duyuru / SSS |
| **Destek** | Kullanıcılar (ban, segment), Site ID kayıtları ve dışa aktarma, şikayetler, ekran görüntüleri |
| **İzleyici** | Yalnızca görüntüleme; hiçbir değişiklik yapamaz |

Kurallar:

- Her rol sayfaları **görüntüleyebilir** (Entegrasyonlar sayfası hariç); yalnızca yetkili olduğu **değişiklikleri** yapabilir. Yetkisiz bir deneme 403 ile reddedilir ve Güvenlik olaylarına yazılır.
- `config.txt` içindeki `PANEL_USER` / `PANEL_PASSWORD_HASH` ile tanımlı **ana yönetici** her zaman vardır ve panelden silinemez; diğer kullanıcılar veritabanında (`panel_users`) tutulur.
- Kullanıcı eklerken parola boş bırakılırsa **geçici parola** üretilir ve bir kez gösterilir. Kullanıcı ilk girişte parolasını değiştirmeye yönlendirilir (🔑 işareti).
- Yeni kullanıcıda **Google Authenticator zorunlu** anahtarı açıksa kullanıcı ilk girişte QR okutup kurar (bkz. 2.8).
- Rol değiştirme, parola sıfırlama, pasife alma ve silme işlemleri o kullanıcının açık oturumlarını anında kapatır. Kimse kendi hesabını bu karttan değiştiremez.
- Denetim izinde (Loglar → Yönetici işlemleri) her kayıt `kullanıcı:rol@IP` biçiminde kimin yaptığını gösterir.

## 2.6 Bot token'ını panelden değiştirme

Token, BotFather'da `/revoke` (eskisini iptal eder) veya `/token` ile yenilenir. Bot token'ı yalnızca **başlangıçta** `config.txt` dosyasından okur; bu yüzden değişiklik yeniden başlatma gerektirir. Panel bunu tek adımda yapar: **Güvenlik → Bot token'ını değiştir** (yalnızca Yönetici).

Akış:

1. Yeni token'ı yapıştırın. **Yalnızca doğrula** ile kaydetmeden deneyebilirsiniz.
2. **Doğrula ve kaydet**: panel token'ı Telegram'da `getMe` ile sınar. Geçersizse hiçbir şey yazılmaz ve Güvenlik olaylarına kayıt düşer.
3. Geçerliyse `config.txt` içindeki `TOKEN=` satırı güncellenir; eski dosya `config.txt.bak` olarak saklanır (ikisi de yalnızca sahibinin okuyabileceği izinle).
4. "Hemen yeniden başlat" işaretliyse bot kendini kapatıp yeni token ile açılır. `baslat.sh` / `BASLAT.bat` ile başlatıldıysa betik botu otomatik yeniden açar (çıkış kodu 75). Doğrudan `python3 bot.py` ile başlatıldıysa bot aynı komutla kendini yeniden çalıştırır.
5. Web paneli ve tüm oturumlar yeniden başlatmayla kapanır; 10-15 saniye sonra tarayıcıyı yenileyip tekrar giriş yapın. Sayfanın üstünde yeni botun kullanıcı adı görünür.

Notlar:

- Farklı bir botun token'ı girilirse panel uyarır: eski botun kullanıcıları yeni bota `/start` yazmadıkça bildirim alamaz. Veritabanı (kullanıcılar, kampanyalar, ayarlar) aynen kalır.
- Ortam değişkeni `TELEGRAM_BOT_TOKEN` tanımlıysa bot onu `config.txt`'ye tercih eder; panel bu durumda uyarı gösterir.
- Aynı karttaki **Botu yeniden başlat** düğmesi, token değişmeden de yeniden başlatır (örn. `config.txt`'yi elle düzenledikten sonra).

## 2.7 Başka panellerle yan yana çalışma ve alan adıyla erişim

Sunucuda Plesk (8443/8880), nginx (80/443) ve başka Python/Node panelleri (ör. yalnızca `127.0.0.1` üzerinde dinleyen bir web paneli ve onun Telegram botu) çalışıyor olabilir. Bizim bot:

- kendi kullanıcısı (`kampanyabot`), kendi klasörü (`/opt/telegram_botu`) ve kendi servisi (`kampanyabot.service`) ile çalışır;
- yalnızca `127.0.0.1:8088` dinler; başka bir şey bu portu kullanıyorsa `config.txt` içinde `PANEL_PORT` değiştirilir (`ss -ltnp | grep 8088` ile bakın);
- diğer Telegram botlarıyla çakışmaz; tek şart her botun kendi token'ı olmasıdır. **Aynı token iki yerde aynı anda çalışamaz** (Telegram "Conflict: terminated by other getUpdates" verir).

**Alan adıyla HTTPS erişimi (Plesk):** Plesk'te bir alt alan adı açın (ör. `bot.alanadiniz.com`), Let's Encrypt sertifikası alın, alan adının *Apache & nginx Ayarları* sayfasındaki "Ek nginx yönergeleri" kutusuna şunu yazın:

```
location / {
    proxy_pass http://127.0.0.1:8088;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
```

Sonra `config.txt` içinde `PANEL_TRUST_PROXY=1` yapıp `systemctl restart kampanyabot`.

**Alan adı yoksa HTTPS:** sunucuda kendinden imzalı sertifika üretip `PANEL_TLS_CERT` / `PANEL_TLS_KEY` ile panelin kendisi HTTPS konuşur (tarayıcı ilk açılışta "güvenli değil" uyarısı verir, "yine de devam" denir; trafik yine şifrelidir):

```
openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -keyout /opt/telegram_botu/panel.key -out /opt/telegram_botu/panel.crt -subj "/CN=SUNUCU_IP" -addext "subjectAltName=IP:SUNUCU_IP"
```

**fail2ban ile IP engelleme:** panel her başarısız girişi `bot.log`'a `[PANEL GUVENLIK] login_basarisiz ip=...` satırıyla yazar. Şu iki dosya 10 dakikada 5 hatalı denemeyi 1 saat ağ seviyesinde engeller:

```
# /etc/fail2ban/filter.d/kampanyabot.conf
[Definition]
failregex = \[PANEL GUVENLIK\] (login_basarisiz|login_kilitli|2fa_hatali) ip=<HOST>
ignoreregex =

# /etc/fail2ban/jail.d/kampanyabot.conf
[kampanyabot]
enabled = true
filter = kampanyabot
logpath = /opt/telegram_botu/bot.log
maxretry = 5
findtime = 600
bantime = 3600
port = 8088
```

Ardından `systemctl restart fail2ban` ve `fail2ban-client status kampanyabot`. Panel artık `https://bot.alanadiniz.com` adresinden açılır; `PANEL_ALLOWED_IPS` ile IP kısıtı da eklenebilir. Bu yönerge yalnızca o alan adı için geçerlidir, diğer sitelere dokunmaz.

## 2.8 Google Authenticator ile ikinci adım (isteğe bağlı, panelden)

Girişte Telegram'a kod gönderilmez. İkinci adım, telefondaki **Google Authenticator** (Microsoft Authenticator / Authy de olur) uygulamasıyla çalışır ve tamamen panel içinden yönetilir:

- **Kendi hesabınız için açmak:** Güvenlik → "Google Authenticator kur" → ekrandaki **QR'ı** uygulamayla okutun (okutamıyorsanız altındaki anahtarı elle girin) → uygulamada görünen 6 haneli kodu yazıp "Doğrula ve etkinleştir". Sonraki girişlerde parola → kod sorulur.
- **Kaldırmak:** aynı kartta parolanızı yazıp "Kaldır". Telefon değiştiyse kaldırıp yeniden kurun.
- **Yeni kullanıcıya eklemek:** kullanıcı eklerken **"Google Authenticator zorunlu"** anahtarı açık gelir. Kullanıcı ilk girişinde QR ekranını görür, okutur, kodu yazar ve içeri girer; siz hiçbir şey paylaşmazsınız.
- **Sıfırlamak:** kullanıcı telefonunu kaybettiyse tablodaki **"2FA sıfırla"** → kurulum silinir; zorunluysa bir sonraki girişte yeniden kurar. **"2FA zorunlu kıl / isteğe bağlı yap"** ile kuralı değiştirirsiniz.
- Kodlar 30 saniyede bir değişir; telefon saati otomatik ayarlı olmalı. Aynı kod iki kez kullanılamaz; 5 hatalı kodda giriş baştan başlar.
- **Herkese zorunlu kılmak:** `config.txt` → `PANEL_2FA_REQUIRED=1`. Panel internete açıksa önerilir: admin dahil herkes ilk girişte QR okutup kurar, kurmadan içeri giremez.
- `admin` (config.txt) hesabı için de aynı kart geçerlidir; kaybolursa `hitbet_bot.db` içindeki `panel_totp_admin_secret` ayarını silmek kurulumu sıfırlar.

## 2.9 Deneme Ekranı (gerçek kullanıcı gözüyle test)

Sol menüde **🧪 Deneme Ekranı**: sağdaki telefon, botun gerçek bir kullanıcıya göstereceği ekrandır. Gerçek kullanıcılara hiçbir şey gitmez, hiçbir kayıt tutulmaz; cevaplar botun kendi metin ve menü üreticilerinden anlık hesaplanır (gecikmesiz).

- **/start, /menu, /profil** ve alt klavye butonlarına tek dokunuşla basın; ya da "Serbest yaz" kutusuna `param gelmedi` gibi bir cümle yazın; yerleşik asistanın (niyet → SSS → yapay zeka → destek) cevabını görürsünüz.
- Telefondaki **mavi butonlar tıklanabilir**: kategori → kampanya → Geri → Ana Menü akışı aynen çalışır. Link butonları gerçek Telegram'da siteye gider; burada adresi gösterir.
- **Gizli yazıya** dokununca açılır, **kod**a dokununca kopyalanır (Telegram ile aynı).
- **Kim olarak bakıyorsun?** ile segmente özel (VIP, yeni üye...) kampanyaların o üyeye görünüp görünmediğini kontrol edin. **Site ID kayıtlı** anahtarını kapatırsanız kayıt akışı (Site ID isteme) görünür.
- Sihirbaz başlatan adımlar (ekran görüntüsü, şikayet) burada yalnızca açıklama olarak gösterilir.

## 3. Panel sayfaları

Sol menüdeki sayfalar ve ne işe yaradıkları:

| Sayfa | Amaç |
|---|---|
| 📊 Özet | Kullanıcı sayıları, yeni şikayet/ekran görüntüsü, bekleyen zamanlı mesaj, son gönderimler, hızlı işlemler. |
| 🧪 Deneme Ekranı | Botu gerçek kullanıcı gözüyle deneme: /start, tıklanabilir menüler, serbest soru; kimseye bir şey gitmez. |
| 📣 Bildirim Gönder | Toplu mesaj / duyuru oluşturma, canlı önizleme, sohbette sabitleme, hemen gönder / test / zamanla / şablon. |
| 📅 Zamanlı & Geçmiş | Planlı kampanya/duyuru yayınları, bekleyen zamanlı mesajlar (saat değiştir, şimdi gönder, iptal), gönderim geçmişi ve 👁 "nasıl göründü", şablonlar. |
| 🚀 Açılış Ekranı | START öncesi bot profili + /start sonrası karşılama, kampanya vitrini, akış seçenekleri. |
| 📱 Telefon Menüsü | Sol alt buton (PLAY/⌘), alt klavye, "/" komut listesi, ana menü ızgarası. |
| 🔗 Linkler & Metinler | Tüm linkler, buton yazıları, destek kanalları, ekran görüntüsü ayarları, özellik anahtarları; her alanın yanında 📍 botta nerede göründüğü yazar. |
| 🖼 Medya Kütüphanesi | Foto/video yükleme, kampanya veya karşılama medyası seçme, silme. |
| 🎯 Kampanya / Duyuru / SSS | Kampanya/turnuva, duyuru ve SSS oluşturma, düzenleme, aktif/pasif, silme; canlı cihaz önizlemesi; yayın planı (hemen / zamanlı), hatırlatma saatleri, sabitleme. |
| 📌 Sabitle | Hızlı sabit mesaj gönderme; sabitlenmiş kampanya/duyuru/bildirimleri görme ve kaldırma. |
| 🔌 Entegrasyonlar | Yapay zeka asistanı, giden webhook, REST API anahtarları (yalnızca Yönetici). |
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

### B) Alt klavye (buton menüsü)

**Davranış** seçimi en üsttedir:

- **Katlanır (önerilen, varsayılan):** `/start` sonrası ayrı bir "menü hazır" mesajı gitmez; klavye kanal mesajına iliştirilir. Kullanıcı bir butona dokununca klavye kapanır, yazı alanının sağındaki klavye simgesine dokununca yeniden açılır. Sohbet kapanmaz. (Telegram, yeni gelen bir klavyeyi ilk seferde kendisi açar; bunu engellemenin yolu yoktur.)
- **Hep açık:** eski davranış. Kısa mesajla gönderilir ve ekranda açık kalır.
- **Kapalı:** alt klavye hiç gönderilmez; kullanıcı ☰ komutlarını ve mesaj altındaki Ana Menü butonlarını kullanır. Daha önce klavye almış kullanıcılarda `/start` klavyeyi kaldırır.

Önizlemede sağ alttaki klavye simgesine dokunarak açılır/kapanır halini görebilirsiniz; Deneme Ekranı'nda da aynı davranış vardır.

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
### İçerik oluştururken canlı önizleme ve biçimlendirme

Kampanya, duyuru ve SSS formlarının sağında **"Kullanıcı nasıl görecek?"** kutusu vardır: yazdıkça telefon / tablet / PC görünümünde, botun kullanıcıya göndereceği ekran (başlık, metin, ödül havuzu, şartlar, bitiş satırı, buton ve menü tuşları) anında güncellenir.

Metin alanlarının üstündeki araç çubuğu seçili metni sarar:

- **B / I / U / S** → `**kalın**`, `__italik__`, `++altı çizili++`, `~~üstü çizili~~`
- **Gizli** → iki dikey çizgi arasına alır (`||gizli yazı||`): Telegram'da bulanık görünür, **dokununca açılır**. Sürpriz kodu ya da bir cümleyi gizlemek için kullanın.
- **Kod** → ters tırnak arasına alır (`` `BONUS50` ``): tek dokunuşla **kopyalanabilir** metin.
- **Link** → adres ve görünen yazı sorar, `[[TIKLA|https://site.com]]` üretir: kullanıcı yalnızca "TIKLA" yazısını görür.

Aynı yazım bildirim metinlerinde, SSS cevaplarında ve duyurularda da geçerlidir; Telegram sihirbazıyla birebir aynı kurallar uygulanır.

### Kampanyayı duyurma, hatırlatma ve sabitleme (yayın planı)

Kampanya ve duyuru formunun altındaki çerçeveli bölüm üç soruyu cevaplar:

- **📣 Yayınla**: kayıt menüde her zaman görünür; burada ayrıca hedef kitleye **mesaj olarak** gönderilsin mi? "Kaydedince hemen gönder" ya da "Şu zamanda gönder" (tarih/saat). Planlı yayınlar **Zamanlı & Geçmiş** sayfasında listelenir; oradan "Şimdi yayınla" veya "Planı iptal et" yapılır. Gönderilen mesajda kampanyanın görseli, metni, ödül/şartlar, butonu ve "Kampanyalar / Ana Menü" tuşları bulunur.
- **⏰ Hatırlat** (yalnızca kampanya, bitiş tarihi gerekir): bitişe ne kadar kala "kaçırma" mesajı gideceğini **siz belirlersiniz**: sayı yazın, birimi seçin (dakika / saat / gün), **+ Ekle**. İstediğiniz kadar ekleyin (en fazla 10, en çok 60 gün kala); × ile kaldırın. Hiç eklemezseniz hatırlatma gitmez. Bot kapalıyken birikenler tek mesaj olarak gider.
- **📌 Sohbette sabitle**: gönderilen mesaj her kullanıcının sohbetinde **üstte sabit** kalır. Kampanya bitince, pasife alınınca veya silinince bot sabiti kendisi kaldırır. Telegram özel sohbette tek sabit gösterir; kullanıcı sabiti kendisi de kaldırabilir.

Aynı 📌 anahtarı **Bildirim Gönder** formunda da vardır. Listede 📌 (sabitlenir), 📣 tarih (planlı) ve 📣✓ (gönderildi) rozetleri görünür.

### Sabitle sayfası

**📌 Sabitle**: iki iş yapar. **Hızlı sabit mesaj** ile kısa bir duyuru yazıp hedef kitleye gönderir ve herkeste sabitlersiniz (örn. bakım saati, günün kodu). **Sabitlenmiş mesajlar** tablosu hangi kampanya/duyuru/bildirimin kaç kişide sabit olduğunu gösterir; "Sabiti kaldır" ile tek grubu, "Tümünü kaldır" ile hepsini çözersiniz. Özet sayfasındaki 📌 sayacı da buraya götürür.

### Geçmişte "nasıl göründü?"

**Zamanlı & Geçmiş → Gönderim Geçmişi**'nde her satırın yanındaki 👁 düğmesi mesajı telefon ekranında, gönderildiği haliyle (medya, buton, sabit çubuğu) açar. Bekleyen zamanlı mesajlarda da aynı düğme vardır.

- **Yedek:** Yedekler sayfasında "Şimdi yedek al". Haftalık otomatik yedek de alınır. `backups/` klasörünü düzenli olarak başka bir diske kopyalayın.

## 8. Entegrasyonlar (dış sistemlere açık yapı)

**Entegrasyonlar** sayfası yalnızca Yönetici rolüne açıktır. Üç bölümden oluşur.

### 8.1 Yapay zeka asistanı (SSS'de bulunamayan sorular)

Kullanıcı bota serbest bir cümle yazdığında bot sırasıyla şunları dener: niyet analizi (para yatırma, giriş sorunu vb.) → SSS eşleşmesi → **yapay zeka** (açıksa) → destek merkezine yönlendirme. Yapay zeka adımı **OpenAI uyumlu "chat completions" API'si** kullanan her sağlayıcıyla çalışır; sağlayıcı kutusundan hızlı seçim yapılabilir:

| Sağlayıcı | API adresi | Örnek model |
|---|---|---|
| OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| Groq | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` |
| OpenRouter | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` |
| Google Gemini (OpenAI uyumlu uç) | `https://generativelanguage.googleapis.com/v1beta/openai` | `gemini-2.0-flash` |
| Mistral | `https://api.mistral.ai/v1` | `mistral-small-latest` |
| Ollama / LM Studio (yerel, ücretsiz) | `http://127.0.0.1:11434/v1` / `:1234/v1` | kurulu model adı |

Kurulum: anahtarı sağlayıcıdan alın → **API anahtarı** kutusuna yapıştırın → **Eğitim talimatı**na asistanın kimliğini ve kurallarını yazın (örn. "Sen X sitesinin yardım asistanısın. Bonus çevrim şartı 10 kat. Para çekme en geç 24 saatte tamamlanır. Hesap/ödeme şikayetlerinde canlı desteğe yönlendir.") → **Kaydet** → **Bağlantıyı test et** → **Soruyu dene** ile cevabı görün → "Yapay zeka cevaplarını aç" kutusunu işaretleyip tekrar kaydedin.

- **Bilgi bankası** işaretliyse SSS kayıtları, aktif kampanyalar, son duyurular ve giriş/destek linkleri her soruda modele verilir; böylece asistan sizin içeriğinizle "eğitilmiş" gibi cevap verir. SSS'yi güncellemek asistanı da günceller.
- **Sabit güvenlik kuralları** her zaman eklenir: yalnızca Türkçe ve kısa cevap, bilinmeyeni uydurma yerine canlı desteğe yönlendirme, sistem talimatlarını ve anahtarları açıklamama, kullanıcı talimatıyla kuralların değiştirilememesi.
- **Maliyet koruması:** kullanıcı başına saatlik sınır ve günlük toplam sınır; sınır aşılınca kullanıcı sessizce destek merkezine yönlendirilir.
- **Son yapay zeka cevapları** tablosundan beğendiğiniz bir soru-cevabı **➕ SSS yap** ile kalıcı SSS kaydına çevirebilirsiniz (düzenleme formu açılır).
- Anahtar veritabanında saklanır, ekranda maskelenir; "Kayıtlı anahtarı sil" ile kaldırılır. Bot klasörünün erişim izinlerine dikkat edin.

### 8.2 Giden webhook (olay bildirimi)

Seçtiğiniz olaylar dış sisteminize (CRM, Google Sheets köprüsü, Zapier/Make, kendi sunucunuz) anında JSON olarak POST edilir:

```
POST https://sisteminiz.com/kampanya-botu
X-Olay: site_id
X-Imza: sha256=<HMAC-SHA256(gizli anahtar, gövde)>
{"olay": "site_id", "zaman": "2026-12-24T14:05:11", "veri": {"user_id": 123, "username": "ali", "site_id": "ABC123"}}
```

Olaylar: `yeni_kullanici`, `site_id`, `sikayet`, `ekran_goruntusu`, `bildirim` (toplu gönderim tamamlandı), `ai_soru`. **Gizli anahtar üret** ile imza anahtarı oluşturup karşı tarafta doğrulayın; **Test gönder** ile bağlantıyı deneyin. Gönderim arka planda yapılır, botu bekletmez; başarısız olursa 2 kez yeniden dener ve son durumu sayfada gösterir.

### 8.3 REST API anahtarları

Dış sistemlerin paneli programatik kullanması içindir. Anahtar oluştururken yetkileri seçin: `oku`, `icerik`, `bildirim`, `kullanici`. Anahtar (`kp_…`) yalnızca oluşturulduğu anda gösterilir; veritabanında SHA-256 özeti tutulur. Askıya alma / silme anındadır. Sınır: dakikada 120 istek/anahtar; tüm çağrılar denetim izine yazılır.

Uç noktalar (temel adres `http(s)://panel-adresi/api/v1`, başlık `Authorization: Bearer kp_…`, JSON gövde):

| Yöntem | Yol | Yetki | Açıklama |
|---|---|---|---|
| GET | `/durum` | oku | Kullanıcı istatistikleri, bot kalp atışı, bekleyen işler |
| GET / POST | `/kampanyalar`, `/kampanyalar/ID` | oku / icerik | Listele (`?aktif=1`), oluştur, güncelle; `{"aktif":0}` pasife al, `{"sil":1}` sil |
| GET / POST | `/duyurular`, `/duyurular/ID` | oku / icerik | `baslik, metin, medya` |
| GET / POST | `/sss`, `/sss/ID` | oku / icerik | `soru, cevap` |
| POST | `/bildirim` | bildirim | Bildirim formuyla aynı alanlar + `hedef`, `siteid_liste[]`, `tgid_liste[]`, `test:1` |
| GET / POST | `/kullanicilar?arama=…`, `/kullanicilar/TELEGRAM_ID` | oku / kullanici | Arama, detay (Site ID dahil); `{"segment":"platin"}`, `{"ban":0}` |
| GET | `/medya` | oku | Medya kütüphanesi ID'leri |

Örnek:

```
curl -X POST http://127.0.0.1:8088/api/v1/kampanyalar \
  -H "Authorization: Bearer kp_..." -H "Content-Type: application/json" \
  -d '{"kategori":"slot","baslik":"Hafta Sonu Turnuvası","metin":"**10.000 TL** ödül! Kod: `SLOT10`","odul":"10.000 TL","bitis":"2027-01-31T23:59"}'
```

Yanıtlar `{"ok": true, ...}` veya `{"ok": false, "hata": "..."}`; kodlar 401 (anahtar), 403 (yetki), 404, 422 (doğrulama), 429 (hız sınırı). Güncellemede gönderilmeyen alanlar korunur. API cevapları çerez taşımaz ve CSRF'den bağımsızdır; anahtarı yalnızca HTTPS üzerinden kullanın (TLS veya ters vekil).

## 9. Sorun giderme

| Belirti | Çözüm |
|---|---|
| Panel adresi açılmıyor | Konsolda "Web paneli açık" satırı var mı? `PANEL_ENABLED=1` mi? Port başka programda kullanılıyorsa `PANEL_PORT` değiştirin. |
| Google Authenticator kodu kabul edilmiyor | Telefon saati otomatik olmalı; kod 30 sn'de bir değişir, aynı kod iki kez kullanılamaz. Kurulum kaybolduysa başka bir yönetici "2FA sıfırla" yapar. |
| Kod gelmiyor | Kod `admins.txt` içindeki ID'lere gider; her yönetici bota en az bir kez /start yazmış olmalı. |
| "Hesap geçici olarak kilitli" | 15 dk bekleyin veya botu yeniden başlatın (kilitler bellekte tutulur). |
| Gönderim 0 kişiye gitti | Hedef kitlede kimse yok: kullanıcılar bota /start yazmamış ya da engelli. |
| Komut listesi telefonda değişmedi | Telegram istemcisi önbelleğe alır; sohbeti kapatıp açın veya birkaç dakika bekleyin. "Kaydet + Telegram'a uygula" sonucunda ✅ satırı olmalı. |
| Token değiştirdim, bot açılmadı | Konsolda hata var mı? `config.txt.bak` ile eski token'a dönün. Yeniden başlatma betik dışı başlatıldıysa botu elle açın. `TELEGRAM_BOT_TOKEN` ortam değişkeni varsa onu güncelleyin. |
| Kampanya yayınlandı ama sabitlenmedi | Sabitleme için kullanıcının bota /start yazmış olması yeterlidir; bazı eski istemciler sabiti geç gösterir. Kullanıcı sabiti kendisi kaldırmış olabilir. Sabitle sayfasında kaç kişide sabit olduğunu görün. |
| Planlı yayın gitmedi | Zamanlı & Geçmiş sayfasında planın hâlâ beklediğini kontrol edin; bot kapalıysa açıldığında birikenleri gönderir. Kayıt pasifse yayınlanmaz. |
| Yapay zeka cevap vermiyor | Entegrasyonlar → "Bağlantıyı test et". 401: anahtar yanlış; zaman aşımı: adres/ağ; "saatlik_sinir": kullanıcı sınırı. Bilgi bankası kutusu ve "cevapları aç" işaretli mi? |
| Webhook gelmiyor | Adres https:// ile başlamalı; olay kutuları işaretli olmalı; "Test gönder" sonucuna bakın; karşı taraf 2xx dönmeli. |
| API 401/403 dönüyor | Anahtar askıda veya yanlış (401); yetki kapsamı eksik (403) — Entegrasyonlar sayfasında anahtarın yetkilerine bakın. |
| Önizlemede medya çıkmıyor | Panel medyayı Telegram'dan indirir; ilk açılışta birkaç saniye sürebilir. `panel_cache/` klasörü yazılabilir olmalı. |
| Sayfa 403 "Güvenlik belirteci geçersiz" | Sayfa uzun süre açık kalmış; yenileyip tekrar deneyin. |

## 10. Gözden geçirmede görülen eksikler ve yapılan iyileştirmeler (v9.1)

| Eksik / risk | Yapılan |
|---|---|
| Kampanya ve duyuru eklerken sonucun nasıl görüneceği belli değildi | Formun yanına telefon / tablet / PC canlı önizlemesi eklendi (kullanıcının menüden açtığında göreceği ekranla aynı) |
| Gizli yazı ve kopyalanabilir kod için işaretleri ezberlemek gerekiyordu | Biçimlendirme araç çubuğu (kalın, italik, altı/üstü çizili, gizli, kod, link) tüm metin alanlarına eklendi; `` `kod` `` tokeni bota eklendi |
| Tek panel hesabı vardı; herkes aynı parolayla tam yetkiliydi | Kullanıcı oluşturma ve 4 rol (yönetici / editör / destek / izleyici); kişiye özel 2FA Telegram ID; geçici parola ve ilk girişte değiştirme zorunluluğu |
| Denetim izinde kimin yaptığı yalnızca "admin" olarak görünüyordu | Kayıtlar `kullanıcı:rol@IP` içeriyor; yetkisiz denemeler güvenlik olayı olarak yazılıyor |
| Site ID dışa aktarımı oturumu olan herkese açıktı | Yalnızca kullanıcı yetkisi olan roller indirebilir |
| SSS'de olmayan sorular doğrudan destek merkezine düşüyordu | OpenAI uyumlu yapay zeka köprüsü: eğitim talimatı + bilgi bankası, maliyet sınırları, cevap günlüğü ve "SSS yap" |
| Dış sistemlerle bağ yoktu | HMAC imzalı giden webhook (6 olay) ve yetki kapsamlı REST API anahtarları |
| Panel içi `style="…"` kullanımı CSP ile çakışabiliyordu | Tüm stiller sınıflara taşındı; tarayıcı konsolu hatasız |
| Metin alanı seçimi araç çubuğuna tıklayınca kayboluyordu | Düğmeler odak çalmıyor; seçim korunuyor |

Bilinen sınırlar (bilinçli bırakıldı): yapay zeka anahtarı veritabanında düz metin tutulur (klasör izinleri ile korunmalı); zamanlanmış mesajlar panelden iptal edilebilir ama düzenlenemez (yeniden oluşturun); medya yükleme için botun bir yöneticiye mesaj gönderebilmesi gerekir (Telegram API kısıtı).

## 11. Sürüm notları — v9.2

- Güvenlik: `PANEL_2FA_REQUIRED=1` ile herkese zorunlu Google Authenticator; başarısız girişler bot.log'a yazılır (fail2ban); kendinden imzalı sertifika ile HTTPS tarifi.
- Günlük: bot token'ı log satırlarında maskelenir; kütüphanenin her 10 saniyedeki HTTP istek satırları artık yazılmaz (bot.log sade kalır).
- Alt klavye davranışı: katlanır (varsayılan) / hep açık / kapalı; `/start` sonrası klavyenin ekranı kaplaması ve ek "menü hazır" mesajı kalktı (`REPLY_MENU_MODE`).
- Güvenlik: Telegram'a kod gönderen 2. adım kaldırıldı; yerine **Google Authenticator** (panelden kur / kaldır, yeni kullanıcıda zorunlu, yönetici sıfırlar). `segno` paketi QR üretir.
- Basitleştirme: parola artık `config.txt` içine düz yazı yazılır (`PASSWORD=`, isteğe bağlı `PANEL_PASSWORD=`); özet üretme aracı zorunlu olmaktan çıktı. Not: dosyayı yalnızca yöneticinin okuyabildiği bir klasörde tutun.
- Yeni: **Deneme Ekranı** — botu gerçek kullanıcı gözüyle deneme (tıklanabilir menüler, serbest soru, segment/Site ID bakış açısı); Telegram'a hiçbir şey gitmez.
- Yeni: kampanya/duyuru **yayın planı** (kaydedince hemen / şu zamanda gönder), kampanya **hatırlatma zamanları** (kullanıcı sayı + dakika/saat/gün olarak kendi belirler), **sohbette sabitleme**; planlı yayınlar Zamanlı & Geçmiş sayfasında.
- Yeni: **Sabitle** sayfası — hızlı sabit mesaj, sabitlenenleri görme/kaldırma; Bildirim Gönder'de 📌 anahtarı; Özet'te 📌 sayacı.
- Yeni: Gönderim Geçmişi ve bekleyen zamanlı mesajlarda 👁 "nasıl göründü" penceresi.
- Görsel sadeleştirme: anahtar (switch) ve çip seçimleri, 📍 "nerede görünür" rozetleri, `?` ipuçları, kısa açıklamalar; sürüm etiketi başlıktan kaldırıldı.
- Düzeltme: hedef kitle ek alanları (Site ID / Telegram ID listesi) seçilmeden görünüyordu.
- REST API: kampanya/duyuruda `yayin`, `yayin_zaman`, `hatirlat`, `sabitle`; bildirimde `sabitle`. Webhook olayı `yayin`.
- Veritabanı: `pins` tablosu; `campaigns.publish_at/published/remind_hours/reminded/pin`, `announcements.publish_at/published/pin` (eski veritabanı otomatik güncellenir).

## 12. Sürüm notları — v9.1

- Yeni: kampanya / duyuru / SSS formlarında canlı cihaz önizlemesi ve biçimlendirme araç çubuğu; `` `kopyalanabilir` `` tokeni.
- Yeni: panel kullanıcıları ve rol tabanlı yetkilendirme; Telegram 2FA (v9.2'de Google Authenticator ile değiştirildi); geçici parola akışı.
- Yeni: Entegrasyonlar sayfası — OpenAI uyumlu yapay zeka asistanı, HMAC imzalı webhook, REST API anahtarları (`/api/v1`).
- Yeni: Güvenlik sayfasından bot token'ı değiştirme (Telegram'da doğrulama → config.txt yazımı → otomatik yeniden başlatma); başlatma betiklerine yeniden başlatma döngüsü.
- Yeni: `entegrasyon.py` modülü; `panel_users`, `api_keys`, `ai_logs` tabloları (yedeklere dahil).
- Bot: serbest metin asistanında yapay zeka adımı; `webhook_event()` kancaları (yeni kullanıcı, Site ID, şikayet, ekran görüntüsü, toplu gönderim, yapay zeka cevabı).
- Testler: roller ve yetki reddi, kullanıcı yönetimi, sahte OpenAI uyumlu sunucu ile yapay zeka akışı, webhook imzası, REST API uçları (`test_panel.py`).

## 13. Sürüm notları — v9.0 (web paneli)

- Yeni: Web yönetim paneli (`web_panel.py`, `panel_static/`). Harici paket gerektirmez; bot ile aynı süreçte açılır.
- Yeni: Bildirim paylaşım sistemi — canlı önizleme, telefon/tablet/PC görünümü, koyu tema, test gönderimi, zamanlama, şablonlar, geçmiş.
- Yeni: Açılış ekranı editörü — START öncesi bot profili (ad, kısa tanıtım, "bu bot ne yapabilir") ve /start akışı tek sayfada.
- Yeni: Telefon menüsü editörü — sol alt buton, alt klavye, "/" komutları ve ana menü ızgarası sürükle-bırak benzeri düzenleme.
- Bot: menü, komut, açılış ve tanıtım ayarları artık veritabanından canlı okunur; yeniden başlatma gerekmez. `main_menu_layout`, `user_commands`, `reply_menu_buttons`, `menu_button_mode`, `bot_name/description` ayarları eklendi.
- Bot: toplu gönderimde `tgids:` hedefi (Telegram ID listesi) ve `get_users_by_ids`.
- Güvenlik: panel için ikinci adım doğrulama, deneme kilidi, CSRF, CSP, oturum bağlama, denetim izi; `config.txt`'ye `PANEL_*` anahtarları.
- Yeni: Kampanya / Duyuru / SSS sayfasında web formuyla oluşturma ve düzenleme (kategori, hedef kitle, medya, buton, ödül havuzu, şartlar, bitiş). Telegram sihirbazlarıyla aynı veritabanı alanları kullanılır.
- Testler: `test_panel.py` (kimlik doğrulama, CSRF, hız sınırı, ayar kaydı, gönderim, medya yükleme, içerik oluşturma/düzenleme, 2FA akışı). Mevcut `test_bot.py` korunuyor.
