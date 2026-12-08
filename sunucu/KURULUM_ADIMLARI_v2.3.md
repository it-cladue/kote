# Kanıt Paneli 2.3.0 — mevcut sunucuda adım adım geçiş

Bu belge, sunucudaki test kurulumunu (v2.2.0, deneme verisi) gerçek kullanıma geçirmek için izlenecek sırayı verir. Her adımı PuTTY'de root olarak, sırayla uygulayın; "Beklenen" satırını görmeden bir sonrakine geçmeyin. Bir adımda hata çıkarsa durun, ekrandaki çıktıyı olduğu gibi gönderin.

Kısaltmalar: `SUNUCU_IP` sunucunuzun IP adresi; `PAKET` açılmış paket dizini, bu kurulumda `/root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0`. Parolalar hiçbir komuta açık yazılmaz; `read -rs` ile sorulduğunda yazılır (ekranda görünmez).

## 0. Paketi yükleyin (Windows PowerShell)

```powershell
pscp C:\Users\IT\Downloads\KanitPaneli_Sunucu_v2.3.0.zip root@SUNUCU_IP:/root/kanit-kurulum/
```

PuTTY'de:

```bash
cd /root/kanit-kurulum && rm -rf KanitPaneli_Sunucu_v2.3.0 && unzip -q KanitPaneli_Sunucu_v2.3.0.zip && cd KanitPaneli_Sunucu_v2.3.0 && sha256sum -c --quiet DOSYA_DOGRULAMA.sha256 && echo PAKET_DOGRU
```

Beklenen: `PAKET_DOGRU`.

## 1. İşletim sistemi güncellemesi ve yeniden başlatma

Bekleyen güncellemeler ve yeniden başlatma var. Plesk'teki site 2-3 dakika kesilir; uygun saatte yapın.

```bash
apt-get update && DEBIAN_FRONTEND=noninteractive apt-get -y upgrade && apt-get -y autoremove
[ -f /var/run/reboot-required ] && echo 'YENIDEN BASLATMA GEREKLI' || echo 'yeniden baslatma gerekmiyor'
reboot
```

2-3 dakika sonra yeniden bağlanın:

```bash
systemctl is-active kanit-web kanit-bot kanit-ip-proxy nginx; curl -fsS http://127.0.0.1:18080/saglik; echo
```

Beklenen: dört satır `active`, sonra `OK`.

## 2. Panel güncellemesi (2.2.0 → 2.3.0)

Önce yalnız okuyan deneme:

```bash
cd /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0
bash deploy/apply-update.sh --dry-run
```

Beklenen: `Pillow 12.3.0->13.0.0`, `pip çözümleme denemesi (--dry-run): TAMAM`, `Servis birim dosyaları güncellenecek ... kanit-web.service kanit-bot.service`, sonda `DRY-RUN_TAMAM`.

Gerçek güncelleme (yaklaşık 1-2 dakika; servisler kısa süre durur):

```bash
bash deploy/apply-update.sh
curl -fsS http://127.0.0.1:18080/saglik; echo; systemctl is-active kanit-web kanit-bot
/opt/kanit-paneli/.venv/bin/python -c 'import PIL; print(PIL.__version__)'
systemd-analyze security kanit-web.service kanit-bot.service --no-pager | grep Overall
journalctl -u kanit-web -u kanit-bot --since '5 min ago' --no-pager | grep -iE 'permitted|SIGSYS|Traceback' || echo 'sertlestirme uyarisi yok'
```

Beklenen: `GÜNCELLEME_TAMAM`, `OK`, iki servis `active`, `13.0.0`, iki birim için `1.x OK`, `sertlestirme uyarisi yok`. Hata olursa betik eski kodu, eski paket sürümlerini ve eski birimleri kendisi geri alır; çıktıyı gönderin.

Tarayıcıda `https://SUNUCU_IP:18443` açın (sertifika uyarısını geçin), `admin` ile girin. Bu sürümden sonra herkes bir kez yeniden giriş yapar.

Servis açılmazsa (çok düşük ihtimal): `/etc/systemd/system/kanit-web.service` içinde önce `MemoryDenyWriteExecute`, olmadı `SystemCallFilter` satırını silip `systemctl daemon-reload && systemctl restart kanit-web`.

Güncelleme bitince bir kez (eski güncellemelerden kalmış olabilecek artıklar için, zararsız): `rm -f /opt/kanit-paneli/data/.kanit-update-snapshot-*.db-wal /opt/kanit-paneli/data/.kanit-update-snapshot-*.db-shm`

## 3. Temiz veritabanı ve gerçek verinin aktarılması

Sunucudaki deneme verisi kenara alınır, gerçek veri eski bot klasöründen bir kez içeri aktarılır.

3a. Servisleri durdurun, deneme veritabanını kenara alın, boş veritabanı ve admin hesabı oluşturun (parola sorulduğunda kararlaştırdığınız panel yönetici parolasını yazın):

```bash
systemctl stop kanit-bot kanit-web
cd /opt/kanit-paneli
mkdir -p /root/kanit-yedek-test && mv data/panel.db /root/kanit-yedek-test/panel.db.test-$(date +%F); rm -f data/panel.db-wal data/panel.db-shm
runuser -u kanit -- .venv/bin/python -m app.cli veritabani-kur
read -rs KANIT_PW; export KANIT_PW
runuser -u kanit -w KANIT_PW -- .venv/bin/python -m app.cli admin-ekle admin --password-env KANIT_PW --kalici
unset KANIT_PW
mkdir -p /opt/kanit-paneli/eski-veri && chown kanit:kanit /opt/kanit-paneli/eski-veri
```

Beklenen: `Veritabanı hazır: ...` ve `Panel hesabı hazır: admin (parola kalıcı)`.

3b. Windows'taki bot klasöründen şu 7 dosyayı yükleyin (PowerShell; `KLASOR` yerine kendi yolunuzu yazın). `config.json` dosyasını **yüklemeyin**:

```powershell
cd KLASOR
pscp telegrambot_gyazo.xlsx onaylilar.txt engellenenler.txt kullanicilar.json kategoriler.json bot_log.txt kayitlar.jsonl root@SUNUCU_IP:/opt/kanit-paneli/eski-veri/
```

3c. Aktarın ve sayın:

```bash
cd /opt/kanit-paneli && chown -R kanit:kanit eski-veri
runuser -u kanit -- .venv/bin/python -m app.cli ice-aktar /opt/kanit-paneli/eski-veri
runuser -u kanit -- .venv/bin/python - <<'EOF2'
import sqlite3; c=sqlite3.connect('file:/opt/kanit-paneli/data/panel.db?mode=ro',uri=True)
print('kayit:',c.execute('select count(*) from kayitlar').fetchone()[0],'| proje:',c.execute('select proje,count(*) from kayitlar group by proje').fetchall())
print('tg kullanici (toplam,onayli,engelli):',c.execute('select count(*),sum(onayli),sum(engelli) from tg_kullanicilar').fetchone())
print('kategori:',c.execute('select count(*) from kategoriler').fetchone()[0])
EOF2
systemctl start kanit-web && curl -fsS http://127.0.0.1:18080/saglik; echo
```

Beklenen (24 Kasım 2026'da gönderdiğiniz `telegramkan123t` arşiviyle provada çıkan değerler; bot o tarihten sonra da çalıştıysa sayılar biraz büyür): raporda `"sayfalar"` GA 1522, BETA 95, VI 709, HI 1260, PA 859, OF 1642, PP 841; `"yeni": 6928`, `"onarilan": 114` (bağlantısı Kategori sütununa kaymış satırlar düzeltilir), kullanıcılar `"onayli": 164, "engelli": 0`, kategoriler 11; sayımda `kayit: 6928`, `tg kullanici (164, 164, 0)`, `kategori: 11`, sonra `OK`. Excel'deki **KT edildi** sütunu panelde onay durumu olur: 6628 kayıt **Onaylı**, 300 kayıt **Bekleyen** (BETA 2, GA 126, HI 18, OF 7, PA 123, PP 2, VI 22). Excel'in **Açıklama** sütunu (127 satır: `M`, `Y`, serbest notlar) kaydın Açıklama alanına gelir; kayıt detayında görünür ve düzenlenebilir. Tarayıcıda Kayıtlar → Bekleyen listesinde bu 300 kaydı görürsünüz; proje sekmelerini kontrol edin. Sorun yoksa `rm -rf /opt/kanit-paneli/eski-veri`. Onaylama ve yorum akışı için 3d'ye bakın.

3d. Aktarımdan sonra onay ve yorum nasıl çalışır (eski Excel'deki "KT edildi" sütununun yerini alır):

1. **Onay durumu Excel'den gelir.** Excel'de `KT edildi` = True olan satırlar panelde **Onaylı**, boş/False olanlar **Bekleyen** olur. Kayıtlar sayfasının üstünde Bekleyen / Onaylı / Silinen / Hepsi sekmeleri ve proje seçimi vardır; "Bekleyen" sekmesi Excel'de işaretlenmemiş kayıtları listeler.
2. **Tek kayıt onaylama:** Kayıtlar → satıra tıklayın → açılan pencerede kaydın bilgileri, görseli, Excel'den gelen **Açıklama** alanı ve onay özeti görünür ("Onay bekliyor" ya da "Eski kaynaktan onaylı aktarıldı"). **Onayla** düğmesi kaydı onaylar; onaylayan kişi ve saat kayda yazılır, İşlem Geçmişi'ne düşer. Yanlışsa aynı pencerede **Onayı kaldır**.
3. **Toplu onay:** Bekleyen listesinde satırların başındaki kutuları işaretleyin; üstte beliren araç çubuğundan seçilenleri tek seferde onaylayın (onay sorusu çıkar).
4. **Yorum / soru / yanıt:** Aynı pencerenin altındaki **Konuşma** bölümüne yorum yazılır. "Soru yönelt" ile projenin sorumlusuna (ya da tüm ilgili sorumlulara) soru gönderilir; soru gelen kişi panelde bildirim alır ve aynı yerden yanıtlar. Yorumlar kayda bağlı kalır, Excel çıktısında ve İşlem Geçmişi'nde görünür.
5. **Excel'deki Açıklama sütunu** (`M`, `Y`, "link iletilen wp patladığı için…" gibi notlar) kaydın Açıklama alanında saklanır; **Düzenle** ile değiştirilebilir. Bu notlar yorum değildir; yorum olarak görünmesini isterseniz kaydı açıp Konuşma bölümüne yazın.
6. **Yetki:** Onaylama ve yorum, kullanıcının o projede "kt" (onay) yetkisi varsa açılır; yalnız görüntüleme yetkisi olan kullanıcı düğmeleri görmez (Kullanıcılar sayfasından proje bazında verilir, örn. `GA:oku,kt`).

Bundan sonra yeni kanıtlar Telegram botundan gelir ve Bekleyen listesine düşer; Excel dosyasına geri yazılmaz, Excel çıktısı panelden "Excel çıktısı" ile alınır.

3e. Gyazo görsellerini sunucuya kopyalama (2.3.1 ile; isteğe bağlı ama önerilir):

Eski kayıtların görselleri Gyazo'da duruyor; panel ilk açılışta indirip saklar, ama Gyazo tarafında silinen görsel kaybolur. 2.3.1'deki gece planı bunları mesai dışında sunucuya kopyalar. Önce 20 bağlantıyla deneme (her bağlantı için satır yazar; Gyazo'ya ulaşılamıyorsa hemen söyler, Ctrl+C gerekmez):

```bash
cd /opt/kanit-paneli
runuser -u kanit -- .venv/bin/python -m app.cli gyazo-onbellekle --en-cok 20
```

Beklenen: `Gyazo erişimi: ulaşıldı (deneme isteği HTTP 503 …)` (var olmayan kimlik için 503/404 normaldir), ardından `1/20 … indirildi (123 KB)` satırları (birkaçı `açılamadı: Gyazo'da görsel yok (404)` olabilir), sonda `GYAZO_ONBELLEK_TAMAM`. `GYAZO_ONBELLEK_YARIM: Gyazo'ya ulaşılamıyor` çıkarsa ya sunucunun dış HTTPS erişimi engellidir ya da Gyazo arızalıdır; mesajdaki `curl` satırını çalıştırın (çıktı 000 ise sunucu Gyazo'dan hiç yanıt alamadı (dış erişim engelli ya da Gyazo asılı); 200/403/503 gibi üç basamaklı başka bir sayı yazarsa erişim var, Gyazo arızalıdır) ve çıktıyı gönderin. Art arda 10 bağlantı `HTTP 503` ya da zaman aşımı verirse komut kalan bağlantıları bir kez daha denemeden geçer ("… bir kez daha denenmeden geçilir" satırı); Gyazo silinmiş görsellere de 503 verdiği için bu tek başına arıza değildir. Görseller yanıt vermeden asılı kalıyorsa bu 20 bağlantılık deneme ~10 dakikaya kadar sürebilir (asılı bağlantı başına ~20 sn, ilk 10'u bir kez daha denendiği için ~40 sn), bekleyin. Gece planında (sınırsız aday) son 30 bağlantının 25'inde hiç yanıt alınamazsa kalan Gyazo bağlantıları denenmeden geçilir, sonda `ARIZA: Gyazo yanıt vermiyor …` satırı çıkar, komut kendiliğinden erken biter ve sonraki gece yeniden dener. Silinmiş görsellerin her gece yeniden denenen 503'leri `ARIZA:` satırı çıkarmaz.

Deneme iyiyse gece zamanlayıcısı (her gece TR 22:30'da başlar, gecede en çok 900 bağlantı indirir, en geç 07:30'da durur, kaldığı yerden sürer; gün içinde çalışmaz):

```bash
bash deploy/setup-gyazo-gece.sh --dry-run
bash deploy/setup-gyazo-gece.sh
```

Beklenen: `DRY-RUN_TAMAM`, sonra `GYAZO_GECE_TAMAM` ve `list-timers` çıktısında bir sonraki çalışma saati. İzlemek: `journalctl -u kanit-gyazo -n 30 --no-pager` (her gece bir özet; `GYAZO_ONBELLEK_DEVAM` kalan sayıyı söyler, iş bitince `GYAZO_ONBELLEK_TAMAM`). Günlükte `GYAZO_ONBELLEK_YARIM: Gyazo'ya ulaşılamıyor` olan gece `systemctl status kanit-gyazo` birimi başarısız (failed, çıkış kodu 1) gösterir; bu durumda mesajdaki `curl` satırını çalıştırın (çıktı 000 ise sunucu Gyazo'dan hiç yanıt alamadı). Zamanlayıcı bozulmaz, sonraki gece kendiliğinden yeniden dener. Açılamayan bağlantılar `data/gyazo-acilamayan.csv` dosyasındadır. Saat/sayı değiştirmek: `bash deploy/setup-gyazo-gece.sh --saat 23:00 --bitis 07:00 --gecelik 600`; kaldırmak: `--kaldir`.

## 4. Botu gerçek hesaba geçirme

Önce Windows'taki eski botu **kapatın**; aynı anahtar iki yerde çalışmaz.

```bash
cd /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0
python3 deploy/configure-bot.py
```

Sorulduğunda gerçek Telegram bot anahtarını ve mevcut bot giriş şifresini (`BOT_PASSWORD`) yazın. Sonra yönetici ayarları (Telegram yönetici kimliğinizi ve bot yönetici parolasını sorar; parola ekranda görünmez, hiçbir yere yazdırılmaz, `.env` dosyası yerinde güncellenir):

```bash
python3 deploy/configure-bot.py --yonetici
grep -E '^(ADMIN_IDS|MAX_DENEME|GYAZO_BAKIM)=' /opt/kanit-paneli/.env
systemctl restart kanit-bot && sleep 5 && systemctl is-active kanit-bot && journalctl -u kanit-bot -n 15 --no-pager
```

Beklenen: `YONETICI_AYARLARI_KAYDEDILDI`, sonra `active`. Birden fazla yönetici kimliği virgülle yazılır (`123456,987654`). Parolada `/`, `&`, `\` gibi karakterler sorun değildir. Bot parolaları (`BOT_PASSWORD`, `ADMIN_PASSWORD`) en az 8 karakter olsun; kısaysa bot açılışta uyarı yazar.

Beklenen: `active`; günlükte hata yok. Telegram'dan bota `/start` yazıp şifreyle girin, bir deneme fotoğrafı gönderin; panelde Kayıtlar'da görünsün. Onaylı 153 kullanıcı yeni botta ilk mesajda şifreyi bir kez yazar. `GYAZO_TOKEN` boş kalır; görseller sunucuda saklanır.

## 5. Otomatik yedek

```bash
cd /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0 && apt-get install -y rsync
bash deploy/setup-backup.sh --dry-run
bash deploy/setup-backup.sh
ls -la /var/backups/kanit-paneli/gunluk/; systemctl list-timers kanit-yedek.timer --no-pager
```

Beklenen: `YEDEK_DOGRULANDI ... integrity=ok ... kayit=5498`, `YEDEK_ZAMANLAYICI_TAMAM`, listede `kanit-yedek.timer`. Her gece 03:17'de çalışır; 14 günlük ve 8 haftalık kopya tutar. Sunucu dışına kopya için README §11'deki örnek.

## 6. IP yolu (18443) için servis ve nginx güncellemesi

Alan adı gelene kadar 18443 kullanılacağı için:

```bash
cd /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0
bash deploy/setup-ip-https.sh --servis-guncelle --dry-run
bash deploy/setup-ip-https.sh --servis-guncelle
bash deploy/nginx-giris-siniri.sh --dry-run
bash deploy/nginx-giris-siniri.sh
curl -sk -o /dev/null -w '%{http_code}\n' https://127.0.0.1:18443/giris
```

Beklenen: `BIRIM_GUNCELLENDI ... sağlık OK` (IP sertifikası dolmuş olsa da çalışır; çıktıda "sertifika dolmuş" bilgi satırı görünür, sorun değildir), nginx yamasında `nginx -t` başarılı ve yeniden yükleme, son komutta `200`.

## 7. Günlük döndürme

```bash
install -m 644 /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0/deploy/logrotate-kanit /etc/logrotate.d/kanit-paneli && logrotate -d /etc/logrotate.d/kanit-paneli 2>&1 | tail -3
```

Beklenen: `error` satırı yok.

## 8. fail2ban (isteğe bağlı; yalnız 18443 açıkken anlamlı)

```bash
cd /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0
python3 -c 'import systemd.journal' 2>/dev/null || apt-get install -y python3-systemd
bash deploy/setup-fail2ban.sh --dry-run
bash deploy/setup-fail2ban.sh
fail2ban-client status kanit-web
```

Beklenen: `FAIL2BAN_TAMAM`, durumda `kanit-web` jail'i. Plesk'in kendi jail'leri aynen kalır.

## 9. Alan adı: Cloudflare turuncu bulut

Cloudflare panelinde:

1. DNS → Records: A kaydı `panel` → sunucu IP'si, Proxy status **Proxied** (turuncu bulut).
2. SSL/TLS → Overview: **Full (strict)**.
3. SSL/TLS → Edge Certificates: **Always Use HTTPS** açık.
4. SSL/TLS → Origin Server → Create Certificate: RSA 2048, 15 yıl, hostname `panel.ALANADINIZ`. Çıkan iki metni Not Defteri ile `origin.pem` (Origin Certificate) ve `origin.key` (Private Key) olarak kaydedip yükleyin:

```powershell
pscp origin.pem origin.key root@SUNUCU_IP:/root/
```

Sunucuda (`panel.ALANADINIZ` yerine gerçek adı yazın):

```bash
cd /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0
bash deploy/setup-cloudflare-https.sh panel.ALANADINIZ --dry-run
bash deploy/setup-cloudflare-https.sh panel.ALANADINIZ --sertifika /root/origin.pem --anahtar /root/origin.key
curl -s https://panel.ALANADINIZ/saglik; echo
printf 'GUVENILEN_HOSTLAR=SUNUCU_IP,panel.ALANADINIZ\n' >> /opt/kanit-paneli/.env && systemctl restart kanit-web
```

Beklenen: dry-run'da `turuncu bulut ✓` ve `DRY-RUN_TAMAM`; kurulumda `CLOUDFLARE_HTTPS_TAMAM`; `OK` (DNS yeni ise 5-10 dakika sonra). Tarayıcıda `https://panel.ALANADINIZ` giriş ekranını açar. Geri almak: `bash deploy/setup-cloudflare-https.sh --kaldir`.

## 10. IP yolunu kapatma (alan adı birkaç gün sorunsuz çalıştıktan sonra)

```bash
systemctl disable --now kanit-ip-proxy; systemctl is-active kanit-ip-proxy
```

Beklenen: `inactive`. Geri açmak: `systemctl enable --now kanit-ip-proxy`.

## 11. Güvenlik duvarı (isteğe bağlı, en son)

```bash
cd /root/kanit-kurulum/KanitPaneli_Sunucu_v2.3.0 && apt-get install -y ufw
bash deploy/setup-firewall.sh            # yalnız plan; SSH portu ve posta/Plesk kararını okuyun
bash deploy/setup-firewall.sh --uygula   # gerekirse --plesk / --posta-kapat
```

Beklenen: her kural için bir satır ve sonda `GUVENLIK_DUVARI_TAMAM`. Uyguladıktan hemen sonra yeni bir PuTTY penceresiyle giriş yapabildiğinizi doğrulayın; giremezseniz açık oturumdan `ufw disable`. Betik bir kuralda hata verip durursa güvenlik duvarı etkinleştirilmemiştir; elle `ufw enable` yazmayın.

## 12. Eski görseller (isteğe bağlı, 2 GB)

Gyazo bağlantılı kayıtlar panelde doğrudan görünür. Bilgisayarda saklanan `telegram_gorseller` klasörünü de panelde görmek isterseniz:

```powershell
pscp -r KLASOR\telegram_gorseller root@SUNUCU_IP:/opt/kanit-paneli/data/
```

```bash
chown -R kanit:kanit /opt/kanit-paneli/data/telegram_gorseller
runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli arsiv-tara
```

## 13. Güncellemeler GitHub'dan (2.3.1 ve sonrası)

Zip taşımaya gerek yok: sunucu paketi doğrudan depodan alır. Her güncellemede (ilk kez de) aynı blok: `git` yoksa kurar, eski kopyayı siler, taze kopyayı indirir ve depo geçmişini (`.git` klasörü: dal adı, yazar ve işleme bilgileri) sunucuda tutmaz; sunucuda yalnız paket dosyaları kalır.

```bash
command -v git >/dev/null || apt-get install -y git
cd /root/kanit-kurulum && rm -rf kote && git clone -q --depth 1 -b claude/busy-feynman-cibo22 https://github.com/it-cladue/kote.git kote && rm -rf kote/.git
cd /root/kanit-kurulum/kote/sunucu && sha256sum -c --quiet DOSYA_DOGRULAMA.sha256 && echo PAKET_DOGRU && grep -n "^SURUM" app/panel.py
```

Beklenen: `PAKET_DOGRU` ve `SURUM = '2.3.2'` (ya da daha yenisi). `git pull` kullanılmaz; her seferinde taze kopya alınır, bu yüzden eski kopyada yapılmış elle değişiklik varsa kaybolur (paket klasöründe elle değişiklik yapılmaz; ayarlar `/opt/kanit-paneli/.env` içindedir).

Güncellemeyi uygulama (her sürümde aynı; veritabanı değişmez, yalnız panel servisleri kısa süre durur):

```bash
cd /root/kanit-kurulum/kote/sunucu
bash deploy/apply-update.sh --dry-run
bash deploy/apply-update.sh
curl -fsS http://127.0.0.1:18080/saglik; echo; systemctl is-active kanit-web kanit-bot
```

Beklenen: `DRY-RUN_TAMAM`, `GÜNCELLEME_TAMAM`, `OK`, iki `active`. 2.3.1'e özel isteğe bağlı ayar: raporlama ekibi onaysız kayıtları hiç görmesin istiyorsanız `/opt/kanit-paneli/.env` dosyasına `ONAYSIZ_GORUNUM=gizle` ekleyip `systemctl restart kanit-web`; yazılmazsa kırmızı uyarı modu geçerlidir. İlk hatırlatmaları beklemeden görmek için: `runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli hatirlatma-uret`. Ayrıntı: `DEGISIKLIKLER_v2.3.1.md`.

2.3.2 ile gelenler (aynı indirme + güncelleme yolu): Snappark/Teamzone görselleri panelde içeride açılır ve gece planı onları da kopyalar; sunucudan kontrol: `curl -sS -o /dev/null -w '%{http_code} %{content_type}\n' --max-time 20 https://img.snappark.net/s/MduBQ4TiGc/raw/` → `200 image/png`. API anahtarları: Yönetim → API anahtarları; kullanım `API_KULLANIM.md`; API'yi kapatmak için `.env`'e `API_ACIK=0`. Ayrıntı: `DEGISIKLIKLER_v2.3.2.md`.

2.3.3 ile gelenler (aynı indirme + güncelleme yolu; veritabanı ve `.env` değişmez, yeni ayar yok): yeni bildirimler sağ üstte zilin altında pop-up kart olarak ve kısa bir sesle gelir; okunmamış hatırlatma varsa ortada "Bekleyen kontroller hatırlatması" penceresi açılır (2.3.4 ile: her hatırlatma için günde en çok bir kez kendiliğinden açılır, sayfa değiştirince yeniden açılmaz; **Kapat** bu hatırlatmalar için kapatır, yeni hatırlatma gelirse açılır; **Daha sonra** bugün pencereyi bir daha kendiliğinden açmaz, yeni hatırlatmalar kart ve zil olarak gelir; **Tümünü okundu say** okundu sayar; elle açmak için zil → **Hatırlatmalar (N)**). Ekibe söylenecekler: ses tarayıcı kuralı gereği sayfaya bir kez tıkladıktan sonra çalar; sesi kapatmak için zil → **Ses**; masaüstü bildirimi için zil → **Masaüstü bildirimlerini aç** → İzin ver. Güncellemeden sonra kontrol: panel açıkken Telegram'dan bir deneme kanıtı ekletin; o projede onay yetkisi olan hesabın panelinde 10 sn içinde sağ üstte kart çıkmalı. Ayrıntı: `DEGISIKLIKLER_v2.3.3.md`.

2.3.3 hatırlatma zamanlaması: ayar gerekmez. Onaylanmayan kayıt 2 saati doldurunca o projede onay yetkisi olanlara bir kez "Kayıt #… 2 saattir onay bekliyor." bildirimi düşer (aynı projeden 5'ten fazla kayıt birlikte dolarsa tek toplu bildirim); her gün İstanbul saatiyle 18:00–18:10 arasında yöneticilere "Gün sonu …: N kayıt onaylanmadı (proje dağılımı)…" özeti gider. Saati ya da alıcıları değiştirmek için `/opt/kanit-paneli/.env` içine örn. `GUN_SONU_SAAT=17:30`, `GUN_SONU_ALICILAR=ali,veli` (boş = tüm yöneticiler), `HATIRLATMA_SAAT=3` yazıp `systemctl restart kanit-web`. Özeti 18:00'i beklemeden denemek için: `runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli hatirlatma-uret --gun-sonu-zorla` (sonda Türkçe özet satırları; aynı gün ikinci kez yeni bildirim üretmez). Dikkat: bu komut o günün özetini o anki sayılarla gönderir; aynı gün 18:00'de ikinci özet gitmez, bu yüzden denemeyi tercihen 18:00'den sonra ya da test sunucusunda yapın. Ayrıntı: `DEGISIKLIKLER_v2.3.3.md`.

2.3.4 ile gelenler (aynı indirme + güncelleme yolu; veritabanı ve `.env` değişmez, yeni ayar yok): ana sayfada "Proje bazında iş yükü"nün altında **Personel bazında kanıtlar** kartı (hangi personel hangi kategoriden kaç kanıt eklemiş; proje / dönem / durum seçimi, ilk 3, ilk 10 kişilik tablo) ve üst menüde **Rapor** sayfası (tüm tablo, Kategori/Tip sütunları, özel tarih aralığı, sütuna göre sıralama, **Excel'e aktar**, **CSV**, **Yazdır**). Sayıya tıklamak o kayıtları Kayıtlar listesinde açar. Dış sistemler için `GET /api/v1/personel-ozet` (`API_KULLANIM.md` §3.6). Güncellemeden sonra kontrol: ana sayfada kartın göründüğünü ve **Rapor → Excel'e aktar** ile dosyanın indiğini görün. Ayrıntı: `DEGISIKLIKLER_v2.3.4.md`.

2.3.5 ile gelenler (aynı indirme + güncelleme yolu; veritabanı ve `.env` değişmez, yeni ayar yok): personel raporunda ve ana sayfa kartında **Kategori** süzgeci; "İlk 3" yerine **her kişi için kart** (ilk 6 görünür, **Daha fazla göster** ile 12'şer açılır) ve kartta "CVPS 68 · ARK 8 · HGST 1" gibi **kategori kutuları** — kutuya tıklamak o kişinin o kategorideki kayıtlarını açar; **Rapor** sayfası son kullanılan süzgeçleri bu tarayıcıda hatırlar ("Varsayılana dön" ile silinir). `GET /api/v1/personel-ozet` `kategori` parametresini alır. Güncellemeden sonra kontrol: **Rapor** sayfasında Kategori seçip bir kişi kartındaki kutuya tıklayın; Kayıtlar listesi kutudaki sayı kadar kayıt göstermeli. Ayrıntı: `DEGISIKLIKLER_v2.3.5.md`.

2.3.7 ile gelenler: (aynı indirme + güncelleme yolu; veritabanı ve `.env` değişmez, yeni ayar yok) **Rapor** sayfasında özet sayıların hemen altında **Durumlar** bölümü: seçili süzgeçlere göre ortalamanın altında kalan kişiler (ör. "210, CVPS kategorisinde ortalamanın yarısından az kayıt ekledi (3 / ort. 8,4 · %36)"), bazı kategorilerde hiç eklemeyenler, önceki döneme göre en az %30 düşenler, onay bekleyeni yüksek olanlar ve öne çıkanlar; her satır tıklanınca o kayıtları açar. **Eşik** düğmeleri (%50 / %75 / %100) "ortalamanın altı" sınırını değiştirir. Ana sayfa kartında tek satırlık özet, Excel çıktısında "Durumlar" sayfası, API'de `durumlar=1` vardır. Güncellemeden sonra kontrol: **Rapor** sayfasını açın, Durumlar bölümünde bir satıra tıklayın; Kayıtlar listesi satırdaki ilk sayı kadar kayıt göstermeli. Ayrıntı: `DEGISIKLIKLER_v2.3.7.md`.

2.3.5 kategori temizliği ve API kılavuzu: (aynı güncelleme yolu; veritabanı şeması ve `.env` değişmez, yeni ayar yok) **Yönetim → API anahtarları** sayfasının altında **Kullanım kılavuzu** kartı: uç tablosu, panelin gerçek adresiyle kopyalanabilir curl / PowerShell / Python / Excel Power Query / Google E-Tablolar örnekleri, örnek yanıtlar, hata kodları ve güvenlik notları. **Yönetim → Proje / Kategoriler → Kategori temizliği**: kayıtlardaki farklı kategori yazımlarını (`30 GÜN`, `BTAGSIZ`, `CD`/`cd` …) katalog kategorilerinde birleştirir; önce **Önizle** (hiçbir şey yazmaz), sonra **Uygula**; her birleştirme İşlem Geçmişi'ne yazılır; geri almanın tek yolu yedekten geri yüklemektir (`kanit-yedek.sh --geri-yukle`, README §11), bu yüzden önce sunucuda `sudo /usr/local/sbin/kanit-yedek.sh` çalıştırıp çıktıdaki `YEDEK_DOGRULANDI: panel-YYYYMMDD.db.gz` dosya adını not edin (Bot sayfasındaki **SQLite yedeği al** dosyası `--geri-yukle` ile geri yüklenemez). Sunucuda aynı işlem: `runuser -u kanit -- .venv/bin/python -m app.cli kategori-temizle --listele` / `--donustur "ESKI=YENI" --onizle`. Katalog sayfasında her kategorinin kayıt sayısı görünür; kullanılmayan kategorinin **Aktif** işaretini kaldırmak botun onu sunmasını durdurur, eski kayıtlar etiketini korur. Adım adım: `DEGISIKLIKLER_v2.3.5.md`.

2.3.6 ile gelenler (aynı indirme + güncelleme yolu; `.env` değişmez, veritabanına yalnız **SMS** kategorisi eklenir — yoksa ilk açılışta, etkin ve tüm etkin projelere bağlı; var olan `sms` kategorisine dokunulmaz): **Panelden kanıt ekleme**. Süperadmin ve bir projede onay (takım lideri) ya da düzenleme yetkisi olan kullanıcılar **Kayıtlar** sayfasındaki mavi **Kanıt ekle** düğmesiyle (ana sayfada da **Kanıt ekle** var) proje seçer, Gyazo / Snappark / Teamzone bağlantısını yapıştırır, personel ve diğer bilgileri doldurur; kategori her zaman **SMS** olur. Takım liderinde **Onaylı olarak ekle** işaretli gelir. Kayıtlar listede "kullanıcı (panel)", ayrıntıda **Kaynak: Panel** görünür; bildirim, hatırlatma, Excel ve API Telegram kayıtlarıyla aynıdır. SMS yalnız panelden eklenir; 2.5.1'den itibaren bot bu kategoriyi hiç göstermez (katalogda etkin ve bağlı kalır, proje bağlarını kaldırmanız gerekmez). Başka kategori adı için isteğe bağlı `.env` anahtarı: `PANEL_EKLEME_KATEGORI=SMS`. Güncellemeden sonra kontrol: süperadmin olarak **Kayıtlar → Kanıt ekle** ile bir deneme kaydı ekleyin; ayrıntıda SMS ve Kaynak: Panel görünmeli. Ayrıntı: `DEGISIKLIKLER_v2.3.6.md`.

2.3.8 ile gelenler (aynı indirme + güncelleme yolu; veritabanı ve `.env` değişmez): **Bekleyen özeti**. Onay yetkisi olan her kullanıcıya (ve süperadminlere) İstanbul saatiyle 08:00, 10:00, …, 20:00'de tek bildirim gelir: "Onay bekleyen 18 kayıt var (GA 12, OF 6); en eskisi 3 gündür bekliyor. Son 2 saatte 4 yeni kayıt geldi." Sayılar yalnız kişinin onaylayabildiği projelerdir; bekleyen yoksa bildirim gelmez. Yeni özet gelince bir öncekisi kendiliğinden okundu sayılır, zilde yalnız en sonuncusu kalır. Özet kart, ses ve zil olarak gelir ama ortadaki hatırlatma penceresini kendiliğinden açmaz; **Bekleyenleri aç** onay bekleyen listeyi açar. Kayıt başına "2 saattir onay bekliyor" bildirimi artık **varsayılan kapalı** (geri açmak için `HATIRLATMA_SAAT=2`); 3 gün hatırlatmaları ve 18:00 gün sonu özeti aynen sürer. İsteğe bağlı ayarlar (`/opt/kanit-paneli/.env`, sonra `systemctl restart kanit-web`): `BEKLEYEN_OZET_SAAT=2` (kaç saatte bir; 0 = kapalı), `BEKLEYEN_OZET_PENCERE=08:00-20:00` (boş = bütün gün), `BEKLEYEN_OZET_YONETICI=1` (0 = süperadminler almaz). Güncellemeden sonra kontrol: `cd /opt/kanit-paneli && runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli hatirlatma-uret --bekleyen-ozet-zorla` → son satırda "Bekleyen özeti (…): N alıcıya gönderildi"; zilde "Onay bekleyen … kayıt var" görünmeli. Ayrıntı: `DEGISIKLIKLER_v2.3.8.md`. Not: daha önce `/opt/kanit-paneli/.env` dosyasına elle `HATIRLATMA_SAAT=…` yazdıysanız o satırı silin (ya da `HATIRLATMA_SAAT=0` yapın) ve `systemctl restart kanit-web`; yoksa kayıt başına 2 saat bildirimi özetle birlikte sürer.

2.4.0 ile gelenler (aynı indirme + güncelleme yolu): kullanıcı gözüyle inceleme turu — bildirim gürültüsü azaldı (onaylanan kaydın bildirimleri herkes için okundu, tür bazlı ses anahtarları), bekleyen liste en eski üstte ve "Bekleme" rozetli, kayıt penceresinde **Onayla ve sonraki** + kısayollar (O/S/D/U), Bugün/Geçen hafta/Geçen ay düğmeleri, Excel adı süzgeçten ve "Bilgi" sayfası; bot personele onay/silme bildirimi gönderir, lider **Ekleyene sor (Telegram)** ile soru sorar, albüm desteği, /son ve /yardim, mükerrer uyarısı; **sahip** rolü (süperadminin üstü: API anahtarları, erişim sınırı, çalışma ayarları), panel ve API için **IP erişim sınırı** (Yönetim → Erişim sınırı; acil durumda `runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli erisim-izin --temizle`), tehlikeli işlemlerde yazılı onay, İşlem Geçmişi'nde arama/IP/CSV; geri yüklenebilir ve saatli yedekler (Yönetim → Yedekler), ana sayfada **Sistem durumu** kartı, Yönetim → **Çalışma ayarları** (yeniden başlatmadan). Güncellemeden sonra bir kez: (1) Kullanıcılar sayfasında kendinizi **sahip** yapın; (2) `cd /root/kanit-kurulum/kote/sunucu && bash deploy/setup-backup.sh` komutunu yeniden çalıştırın; (3) `.env` içinde elle yazılmış `HATIRLATMA_SAAT=` varsa silin. Ayrıntı: `DEGISIKLIKLER_v2.4.0.md`.

2.4.1 ile gelenler: (aynı indirme + güncelleme yolu; `.env` değişmez, veritabanına yalnız eklemeli sütun/tablo — mevcut hesaplarda iki adımlı doğrulama kapalı başlar, giriş değişmez) **İki adımlı doğrulama** (Google Authenticator, Microsoft Authenticator, Authy). Her kullanıcı sağ üstte adının altındaki **2FA** bağlantısından (telefonda menüden) QR kodu okutarak kendisi açar; girişte şifreden sonra 6 haneli kod istenir, "Bu cihazda 30 gün sorma" kutusu o tarayıcıda kodu atlatır (şifreyi değil). Sahip, Yönetim → Çalışma ayarları → **Güvenlik** bölümünden zorunlu kılar (`IKI_ADIM_ZORUNLU`: `kapali` / `yonetici` = sahip, süperadmin ve onay yetkilileri / `hepsi`; bekleme süresi yok, kurmamış kişi yalnız kurulum sayfasını görür) ve güvenilen cihaz süresini ayarlar (`IKI_ADIM_GUVEN_GUN`, varsayılan 30, 0 = kapalı). Kimin kurmadığı Kullanıcılar sayfasındaki **2FA** sütununda görünür; telefonunu kaybedenin iki adımlı doğrulamasını sahip hesabın Düzenle satırından sıfırlar (kullanıcı adını yazarak) ya da güvenilen cihazlarını iptal eder. Acil durum (ör. sahibin telefonu kayıp): `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli 2fa-sifirla KULLANICI_ADI`; durum için `… app.cli 2fa-durum`; politikayı kapatmak için `… app.cli ayar IKI_ADIM_ZORUNLU kapali`. TOTP anahtarları veritabanında düz metin durur: veritabanı dosyası ve yedekler paylaşılmamalı. API anahtarları ve Telegram botu etkilenmez. Ayrıntı ve ekip için kurulum anlatımı: `DEGISIKLIKLER_v2.4.1.md`.

2.4.2 ile gelenler: (aynı indirme + güncelleme yolu; `.env` değişmez, veritabanına yalnız bir eklemeli sütun — mevcut hesaplar "Politikaya göre" kalır, giriş değişmez) **Yeni hesaplarda iki adımlı doğrulama varsayılan olarak zorunlu.** Kullanıcılar → Yeni kullanıcı formundaki "İki adımlı doğrulama zorunlu (ilk girişte kurulum ister)" kutusu her zaman işaretli gelir: işaretli açılan hesap genel politika "Kapalı" olsa da ilk girişte (geçici şifre değiştikten sonra) Google Authenticator kurulumu ister; kutu kaldırılırsa hesap zorunlu tutulmaz. Her hesabın Düzenle satırında "İki adımlı doğrulama zorunluluğu" seçimi vardır: **Zorunlu**, **Zorunlu değil**, **Politikaya göre** (genel `IKI_ADIM_ZORUNLU` karar verir); hesap ayarı politikadan önce gelir, kurulu 2FA kapanmaz. Bu ayarı yalnız süperadmin ve sahip değiştirir ve herkesinkini değiştirebilir (diğer süperadminler, sahip, kendi hesapları dahil); kullanıcı kendisi kaldıramaz. 2FA sütununda "hesap ayarı: zorunlu / zorunlu değil" notu çıkar; "Henüz kurmayan" yalnız gerçekten zorunlu olanları sayar. Sunucudan: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli 2fa-zorunlu KULLANICI_ADI evet|hayir|politika`; `… app.cli 2fa-durum` yeni "HESAP AYARI" sütununu gösterir. Ayrıntı: `DEGISIKLIKLER_v2.4.2.md`.

2.5.0 ile gelenler — **firma teslim sürümü** (aynı indirme + güncelleme yolu; `.env` değişmez, veritabanına yalnız eklemeli tablolar: `talepler`, `tg_kisi_ayar`, `tg_kisi_proje`, `bekleyen_tercih`, `veri_aktarimlari`; mevcut kayıtlara dokunulmaz). Beş bölümden oluşur; her birinin ayrıntısı kendi dosyasındadır, özet `DEGISIKLIKLER_v2.5.0.md`.

**Güncellemeden önce (bir kez):** bir **sahip** hesabınız olduğundan emin olun — Kullanıcılar sayfasında kendinizi sahip yapmadıysanız sunucuda `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli kullanici-rol KULLANICI_ADINIZ sahip`. 2.5.0'da Bot, Arşiv, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı, Sistem durumu ve Veri aktarımı **yalnız sahibe** açılır; süperadmin hesapları bunlara 403 alır. Güncellemeden sonra sahip hesabıyla girip Yönetim menüsünde **Yalnız sahip** başlığını görün. Firmaya hesap vermeden önce `SAHIP_KILAVUZU.md`'deki teslim kontrol listesini uygulayın; firmaya `FIRMA_KILAVUZU.md` verin.

2.5.0 (A — rol katmanları): **Proje admini** (kendi projeleri), **Süperadmin — firma yöneticisi** (bütün projeler ve kayıtlar, teknik hiçbir şey), **Sahip — sistem sahibi** (teknik sayfalar). İşlem Geçmişi süperadmine IP sütununu ve teknik olayları göstermez; "Sistem" bildirimleri yalnız sahibe gider. Telegram `ADMIN_IDS` yalnız sistem sahibinin Telegram kimliği olmalıdır; firma yöneticisinin kimliği eklenmez. Ayrıntı: `DEGISIKLIKLER_v2.5.0-A.md`.

2.5.0 (B — düzeltme talepleri): güncelleme veritabanına `talepler` tablosunu ekler (bayrak `core_schema_250_talep`). Kullanım: proje admini kaydı açıp **Düzeltme talebi aç** der; süperadmin **Yönetim → Düzeltme talepleri** sayfasından (açık talep sayısı Yönetim düğmesinde rozet olarak görünür) **Uygula** / **Reddet** der. Süperadmin kayıt penceresindeki **Projeye taşı** ile talep beklemeden de taşıyabilir. Taşımada kayıt numarası, tarih, onay ve görsel değişmez; kayıt onay bekliyorsa hedef projenin proje adminlerine bildirim gider. Kontrol: `cd /opt/kanit-paneli && runuser -u kanit -- .venv/bin/python -c "import sqlite3;print(sqlite3.connect('file:data/panel.db?mode=ro',uri=True).execute(\"select deger from ayarlar where anahtar='core_schema_250_talep'\").fetchone())"` → `('1',)`. Ayrıntı: `DEGISIKLIKLER_v2.5.0-B.md`.

2.5.0 (C — Telegram kişileri): veritabanına `tg_kisi_ayar` ve `tg_kisi_proje` eklenir; kimse için ayar yazılmadıkça bot bugünkü gibi çalışır. **Yönetim → Kişiler** sayfası: Telegram'dan kanıt gönderen her kişi için durum, izinli projeler, "bugün x/y", bu ay ve son gönderim; **Düzenle** ile kişiyi tek projeye sınırlama (botta proje sorulmaz, otomatik seçilir), günlük sınır, sebepli **Gönderimi durdur** (sebep kişiye gösterilir; kaldırınca parola gerekmez), not ve onayla / engelle / engel kaldır / tam sıfırla. Proje adminleri üst menüdeki **Kişiler**'den yalnız kendi projelerindeki kişileri görür ve yalnız kendi projeleri için "Gönderemez" işaretler. Değişiklikler İşlem Geçmişi'ne "Telegram kişisi" hedefiyle yazılır. Kontrol: Yönetim → Kişiler'de bir deneme kişisini tek projeye sınırlayın; o kişi Telegram'dan görsel gönderince "size tanımlı tek proje, otomatik seçildi" yazmalı; ardından kısıtı kaldırın. Ayrıntı: `DEGISIKLIKLER_v2.5.0-C.md`.

2.5.0 (D — Bekleyen onaylar): güncelleme `bekleyen_tercih` tablosunu ekler ve ilk açılışta okunmamış eski kayıt başına hatırlatma satırlarını okundu sayar (silinmez). Kayıt başına hatırlatmalar artık varsayılan kapalıdır (`HATIRLATMA_KAYIT_BAZLI=0`); proje adminleri günde bir satır (09:30, `HATIRLATMA_SAATI`), süperadmin/sahip gün sonu özeti alır. 2.3.8'deki 2 saatlik özet isteyene açıktır (Şifre sayfası ya da `HATIRLATMA_VARSAYILAN=2saat`). `GUN_SONU_ALICILAR` artık **ek** alıcıdır (önceden varsayılan alıcıların yerine geçiyordu); listedeki adlar görebildikleri projelerin özetini alır, Şifre sayfasında "Hiç" seçen almaz. "Kanıt Kontrolü" sayfasının adı **Liste karşılaştırma** oldu. Doğrulama: menüde "Bekleyen onaylar", ana sayfada tek kart, girişte pencere açılmaz; `runuser -u kanit -- .venv/bin/python -m app.cli hatirlatma-uret` çıktısında "Kayıt başına hatırlatma: kapalı" ve "Günlük hatırlatma" satırları. Ayrıntı: `DEGISIKLIKLER_v2.5.0-D.md`.

2.5.0 (E — Veri aktarımı, yalnız sahip): ek kurulum istemez; güncelleme ilk açılışta `veri_aktarimlari` tablosunu ve `ix_kayit_guncelleme` dizinini ekler, boş `guncelleme` alanlarını bir kez doldurur (büyük veritabanında birkaç saniye sürebilir). Paketler `/opt/kanit-paneli/data/disa/` altına yazılır (kanit 700, dosyalar 600). İsteğe bağlı `.env` ayarları: `DISA_SAKLA` (varsayılan 5 paket), `DISA_SAKLA_GUN` (7), `DISA_SAAT_DILIMI` (Europe/Istanbul). Denemek için: `sudo runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli disa-aktar --tahmin`. Dış veritabanına sürekli eşitleme için eşitleme noktası kuralı ve `--son-aktarimdan` anlatımı `ADMIN_KOMUTLARI.md` → "Veri aktarımı" bölümündedir. Ayrıntı: `DEGISIKLIKLER_v2.5.0-E.md`, `API_KULLANIM.md` §3.7.

2.5.1 ile gelenler — teslim öncesi düzeltme turu (aynı indirme + güncelleme yolu; `.env` değişmez; veritabanına yalnız eklemeli `kayit_kilitleri` tablosu ve bir kerelik 2FA geçişi; mevcut kayıtlara dokunulmaz). Özet `DEGISIKLIKLER_v2.5.1.md`.

**Güncellemeden sonra herkes ilk girişte Google Authenticator kurar.** Güncelleme, 2FA'yı henüz kurmamış bütün panel hesaplarını bir kez "Zorunlu" yapar; kişi bir sonraki girişinde (geçici şifresi varsa önce şifresini değiştirip) yalnız kurulum sayfasını görür ve QR'ı telefonuna okutup 6 haneli kodu yazana kadar panel açılmaz. Kurmuş olanlar etkilenmez; Telegram botu ve API etkilenmez. Ekibe güncellemeden önce "telefonunuza Google Authenticator kurun" diye haber verin. Telefonunu kaybeden kişinin 2FA'sını artık süperadmin de Kullanıcılar → Düzenle → İşlemler → 2FA sıfırla ile sıfırlar (sahibin hesabını yalnız sahip; acil durumda sunucuda `… app.cli 2fa-sifirla KULLANICI_ADI`). Yeni hesaplar Kullanıcılar → **Yeni kullanıcı** sayfasından açılır (kullanıcı adı, ad, rol, her proje için tek seviye, hazır geçici şifre, işaretli 2FA kutusu; şifre kaydedince bir kez görünür). Ayrıntı: `DEGISIKLIKLER_v2.5.1-I.md`.

2.5.1 (F — bot ve SMS): SMS kategorisi yalnız panelden eklenir (Kayıtlar → Kanıt ekle); bot artık SMS'i kategori klavyesinde, Lead akışında, ⚡ Son kullanılan kısayolunda ve `/kategori_liste`'de göstermez, elle gönderilen SMS düğmesi reddedilir. Güncellemeden önce SMS seçip yarım bırakılmış oturumlar kategori adımına döner. Katalogda SMS etkin ve bağlı kalır; 2.3.6'daki "istemiyorsanız proje bağlarını kaldırın" önerisi artık gereksizdir. Kontrol: telefondan bot ile bir görsel gönderip kategori klavyesinde SMS olmadığını görün. Ayrıntı: `DEGISIKLIKLER_v2.5.1-F.md`.

2.5.1 (G — inceleme kilidi): güncelleme yalnız yeni `kayit_kilitleri` tablosunu ekler (bayrak `core_schema_251_kilit`). İki yeni çalışma ayarı Yönetim → Çalışma ayarları → Görünürlük'tedir: `KILIT_NABIZ_SN` (90) ve `INCELEME_KILIT_DK` (10). Doğrulama: iki tarayıcıda aynı projenin iki onaycısıyla aynı kaydı açın; ikincide sarı "… inceliyor — kilitli" şeridi görünmeli, birinci pencereyi kapatınca 10 sn içinde "Kilit kalktı" yazmalı. Şemayı ve açık kilitleri salt okunur görmek için: `cd /opt/kanit-paneli && runuser -u kanit -- .venv/bin/python -c "import sqlite3;c=sqlite3.connect('file:data/panel.db?mode=ro',uri=True);print(c.execute('select * from kayit_kilitleri').fetchall(), c.execute(\"select deger from ayarlar where anahtar='core_schema_251_kilit'\").fetchone())"` → sonda `('1',)`; baştaki liste şu an açık pencereleri gösterir (boş liste = kimse incelemiyor). Ayrıntı: `DEGISIKLIKLER_v2.5.1-G.md`.

2.5.1 (H — kategori başlıkları): veritabanında değişiklik yok, geçiş adımı yok. Katalogda olmayan yazımlar panelde tek "Manuel kayıt" başlığında görünür; kayıttaki yazım değişmez. Güncellemeden sonra Kayıtlar → Kategori süzgecinde "Manuel kayıt" seçeneğini ve Excel'in son sütunu "Kategori başlığı"nı kontrol edin. Kayıt penceresindeki Düzenle listesi yalnız katalog kategorilerini ve kaydın kendi yazımını sunar. Yazımları birleştirmek isterseniz `python -m app.cli kategori-temizle --onizle --donustur "ESKI=YENI"` (önce önizleme). Ayrıntı: `DEGISIKLIKLER_v2.5.1-H.md`.

2.5.2 ile gelenler (aynı indirme + güncelleme yolu; şema ve `.env` değişmez): tarayıcı araçlarıyla (F12 / İncele) kurcalamaya karşı sunucu denetimleri. Bağımsız bir saldırı denetiminde yetki aşımı, kapsam dışı veri ya da 2FA / kilit / onay atlatma bulunmadı; bulunan tek şey ve küçük sertleştirmeler kapatıldı: inceleme kilidinin hareketsizlik sınırı ve kişi başına 3 kilit sınırı sunucuda; taşıma formu kategori listesi ve API SQL `kategoriler` görünümü kapsamlı; 2FA "Yeniden kur" güvenilen cihazları kaldırır; çok büyük kayıt numaraları 404 verir; görsel bağlantısında tehlikeli işaretler reddedilir. Güncellemeden sonra kontrol gerekmez; `/saglik` 2.5.2 döner. Ayrıntı: `DEGISIKLIKLER_v2.5.2.md`.

2.5.3 ile gelenler (aynı indirme + güncelleme yolu; şema ve `.env` değişmez): personelin Telegram bot menüsü beş komuta indi (Başla, Kayıtlarım, Soruları yanıtla, İptal, Yardım); `/gyazo` kalktı, görseller sunucuda saklanır. `/yanit` kişiye yöneltilmiş açık soruları düğme olarak listeler; gelen soru mesajında **Yanıtla** düğmesi vardır; "/yanit 1203 metin" yazımı görünür hiçbir yerde kalmadı (eski alışkanlıkla yazan olursa yine çalışır). Kontrol: güncellemeden sonra telefonda bot sohbetini kapatıp açın, `/` menüsünde yalnız bu beş komut görünmeli (Telegram eski menüyü birkaç dakika gösterebilir); panelden bir kayda **Ekleyene sor (Telegram)** ile soru gönderin, telefonda **Yanıtla**'ya basıp yanıt yazın, yanıt kaydın penceresinde görünmeli. `/saglik` 2.5.3 döner. Ayrıntı: `DEGISIKLIKLER_v2.5.3.md`.

2.5.4 ile gelenler (aynı indirme + güncelleme yolu; şema ve `.env` değişmez, yeni ayar yok): (1) Panelden **Kanıt ekle** (SMS) formunda görsel bağlantısı zorunlu değildir. Kontrol: Kayıtlar → **Kanıt ekle**, yalnız Proje ve Personel doldurup **Kanıtı ekle**; açılan kayıt penceresinde "Bu kayıtta görsel yok (panelden görselsiz eklendi)" yazmalı; **Düzenle**'ye basınca "Görsel bağlantısı" alanı çıkmalı, bir Gyazo bağlantısı yapıştırıp Kaydet deyince bağlantı pencerede görünmeli; Excel çıktısında bu kaydın görsel hücreleri boş olmalı. (2) Kayıtlar sayfası bu ayla ve en yeni kayıt üstte açılır; tüm tarihler için çipteki **Tümü**'ne basın. Kontrol: **Kayıtlar**'ı açın, kayıt sayısının yanında "Bu ay · 1–… <ay>" çipi olmalı ve ilk satır en yeni kayıt olmalı; **Tümü**'ne basınca sayılar ana sayfadaki proje kartlarıyla aynı olmalı; ana sayfadan bir proje kartının **Bekleyen** sayısına tıklayın, açılan listenin sayısı karttaki sayıyla aynı olmalı. (3) JSON yanıtları `charset=utf-8` taşır: Windows PowerShell'de `Invoke-RestMethod` Türkçe karakteri doğru gösterir; API anahtarları sayfasındaki kılavuzda Windows PowerShell örneği ilk sıradadır (PowerShell'de `curl` yazmayın, orada başka komuttur). `/saglik` 2.5.4 döner. Ayrıntı: `DEGISIKLIKLER_v2.5.4.md`.

2.5.5 ile gelenler (aynı indirme + güncelleme yolu; şema, `.env` ve var olan API anahtarları değişmez, yeni anahtar gerekmez): API'ye yalnız ekleme. Yeni `GET /api/v1/personeller` adresi (kapsamdaki personel kodları, sayıları, ilk/son kayıt tarihi, projeler, kategori dağılımı ve her kişi için hazır `sorgu` parçası) ve `/api/v1/kayitlar` için tam eşleşen `personel` (çoklu), `uye_id`, `ana_uye_id`, `lead_id`, `tip`, `kaynak` süzgeçleri; `/api/v1/degisiklikler` de `personel` alır. Dış panel personel bazında veri çekerken bunları kullanır (API_KULLANIM.md §3.2, §3.7, §3.8). Denemek için: `curl -s -H "Authorization: Bearer kp_…" "https://<panel>/api/v1/personeller"` ve `…/api/v1/kayitlar?personel=210&adet=500`. `/saglik` 2.5.5 döner. Ayrıntı: `DEGISIKLIKLER_v2.5.5.md`.

2.5.6 ile gelenler (aynı indirme + güncelleme yolu): (1) **Kategori kapsamlı proje hesabı** — şemaya yalnız ekleme: yeni `panel_kullanici_kategori` tablosu (bayrak `core_schema_256_kategori`, ilk açılışta kendiliğinden oluşur). Mevcut hesaplar ve yetki metinleri değişmez; güncellemeden sonra herkes eskisi gibi bütün kategorileri görür. Kullanıcılar → Düzenle → ilgili projede **Kategoriler: Seçili** ile kısıtlanır (sahip ve süperadmin). Denemek için: `runuser -u kanit -- .venv/bin/python -m app.cli kullanici-rol <proje kullanıcısı> --kategori OF=DDS`, geri almak için aynı komut `--kategori-temizle OF`. (2) **Görünüm düzeltmeleri** — kutucuk, etiket ve düğme boyları eşitlendi, tablo hücreleri hizalandı; veri ve yetkiler değişmez. Stil dosyaları `?v=` sürüm ekiyle kendiliğinden yenilenir; eski görünüm kalırsa sayfayı bir kez Ctrl+F5 ile yenileyin. `/saglik` 2.5.6 döner. Ayrıntı: `DEGISIKLIKLER_v2.5.6.md`.

2.5.7 ile gelenler (aynı indirme + güncelleme yolu): yalnız **Kullanıcılar listesinin görünüşü** düzeltildi. Projeler sütunu seviyeye göre gruplu ("Onay + Düzenleme [BETA] [GA] …"), her hesabın satırı aynı yükseklikte; ikiden fazla satıra sığmayan projeler "+N proje" bağlantısıyla açılır. Yetkiler, formlar ve veritabanı değişmez; göç yoktur, `.env` değişmez. Stil ve betik dosyaları `?v=` sürüm ekiyle kendiliğinden yenilenir; eski görünüm kalırsa sayfayı bir kez Ctrl+F5 ile yenilemek yeter. `/saglik` 2.5.7 döner. Ayrıntı: `DEGISIKLIKLER_v2.5.7.md`.

2.6.0 ile gelenler (aynı indirme + güncelleme yolu): üç büyük parça ve rol denetimi düzeltmeleri; `/saglik` 2.6.0 döner. Şemaya yalnız ekleme yapılır, ilk açılışta kendiliğinden (bayraklar `core_schema_260_gyazo`: `kayitlar` tablosuna Gyazo durumu ve kalıcı kopya sütunları, `donusum_isleri`'ne iki sütun; `core_schema_260_sifre`: `panel_kullanicilari` tablosuna üç sütun). `.env` değişmeden çalışır; stil ve betikler `?v=` ile yenilenir (eski görünüm kalırsa Ctrl+F5). Ayrıntı: `DEGISIKLIKLER_v2.6.0.md`.

- **Gyazo öncelikli kanıt (Q).** Telegram'dan gelen görseli sunucu Gyazo'ya kendisi yükler (2.6.1: bot personele Gyazo'dan söz etmez); her Gyazo görselinin kalıcı kopyası `data/gorseller/gyazo_kopya/` altında. Anahtar kurulu değilse her şey eskisi gibi çalışır, kayıtlar "Gyazo bekliyor" işaretlenir. Anahtarı kurmak için: (1) `cd /opt/kanit-paneli && sudo .venv/bin/python deploy/configure-gyazo.py`, sonra `sudo systemctl restart kanit-web kanit-bot` (anahtar ekrana ve günlüğe yazılmaz). (2) İlk toplu yükleme: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-yukle --bekleyenler --kuru` ile sayıya bakın, sonra `--kuru`'suz çalıştırın; çıktı `GYAZO_YUKLE_DEVAM: kalan N` ise bir dakika sonra yineleyin (web süreci de dakikada 20 kaydı kendiliğinden yükler). Eski, yalnız sunucuda duran Telegram kayıtları için `--tarih-den YYYY-AA-GG`. (3) İsteğe bağlı: `… -m app.cli gyazo-durum-doldur --kuru`, sonra `--kuru`'suz. (4) Kontrol: Telegram'dan bir Gyazo bağlantısı gönderin; 10 dakika sonra kayıt penceresinde (süperadmin/sahip) "Gyazo: Tamam · Sunucu kopyası: Var" görünmeli; Sistem durumu → Gyazo satırı yeşil olmalı. Telegram'dan bir fotoğraf gönderin: botun hiçbir mesajında "Gyazo" geçmemeli; kayıt penceresinde önce "Gyazo: Bekliyor", sonra "Gyazo: Tamam". (5) Ayarlar (Çalışma ayarları → Telegram ve Gyazo): `TELEGRAM_KANIT_MODU` gorsel (varsayılan, 2.6.1: personel görsel gönderir, bot Gyazo demez, sunucu yükler) / gyazo_once (önce Gyazo bağlantısı ister) / yalniz_gyazo / serbest (= 2.5.7 gibi, otomatik yükleme yok); canlıda hangisinin geçerli olduğu: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli ayar --listele 2>/dev/null | grep TELEGRAM_KANIT_MODU` (çıktı etiketi yazar: `Gyazo öncelikli (görse… [DB]` = DB'de gyazo_once yazılı, `… app.cli ayar TELEGRAM_KANIT_MODU --sil` ile varsayılana dönün; `Görsel (bot Gyazo deme… [varsayılan]` = gorsel geçerli); `TELEGRAM_GYAZO_OTOMATIK` 1; `GYAZO_KOPYA_OTOMATIK` 1; `GYAZO_YUKLEME_DAKIKA` 20; `GYAZO_INDIRME_DAKIKA` 60; `GYAZO_HATALI_ESIK` 3; `TELEGRAM_GYAZO_SONUC_BILDIR` 0. (6) Uyarı: Gyazo'ya yüklenen görseller bağlantıyı bilen herkese açıktır (üye ID'li ekran görüntülerinde KVKK açısından değerlendirin).
- **Personel kodu araması ve görseller (P).** Şema, `.env` ya da ayar değişikliği gerektirmez. Güncellemeden sonra Gyazo ve dış görsellerin küçük resimleri ilk görüntülemede bir kez yeniden üretilir (kısa süreli ek işlem). Önbelleğe daha önce yanlış ("hazırlanıyor") görsel yazıldığından şüpheleniyorsanız: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-onbellekle --tekrar-tara` (yalnız rapor), silmek için `--sil` ekleyin (ADMIN_KOMUTLARI.md).
- **Şifre belirleme ve İşlem Geçmişi (R).** **Şifre belirle** ve sahipte **Geçerli şifre / Göster**; kendi satırında işlem yapınca dışarı atılma düzeltildi; İşlem Geçmişi yalnız süperadmin ve sahipte. `SESSION_SECRET`'ı değiştirirseniz eskisini `SESSION_SECRET_ESKI`'de tutun (saklanan şifreler okunabilsin). Deneme: proje admini hesabıyla `/denetim` 403 vermeli ve menüde İşlem Geçmişi olmamalı; sahip hesabıyla bir deneme hesabına şifre belirleyip Düzenle → Göster ile aynı şifre görülmeli.
- **Rol denetimi düzeltmeleri (S1–S5).** Şema, `.env` ve kurulum adımı değişmez. Ana sayfa, Bekleyen onaylar, Bildirimler, İşlem Geçmişi: bildirim sayaçları anında güncellenir, en yeni bekleme bandının adı "Son 24 saat", İşlem Geçmişi telefonda kart görünümünde ve okunur, Çıktı formu "Bu ay" ile açılır. Kayıtlar ve kayıt penceresi: Düzenle'de personel kodu boşaltılamaz, klavye odağı pencerede kalır, telefonda durum sekmeleri sığar, Sil / Geri al / toplu onay sayfa içi onay çubuğuyla sorulur. Yönetim sayfaları: Kişi düzenle iletisi adresten alınmaz, proje kullanıcısına "Taleplerim" menüsü, Kullanıcılar'da "Kilitli" etiketi ve "Kilidi aç". Sahip teknik sayfaları: Bot'ta Telegram ID yalnız rakam, Bot ve API anahtarı işlemleri F5'te tekrarlanmaz (API anahtarı tek seferlik gösterilir), yedekler panelden indirilmez. Site geneli: koyu temada yeşil düğme ve sayaçlar okunur, üst menü tek satır, ilk girişte yalnız şifre formu, iletilerde "şifre" terimi. Deneme: koyu temada Bekleyen onaylar → yeşil "Onayla ve sonraki" düğmesinin yazısı okunmalı; bir proje admini hesabıyla Düzeltme talepleri → "Taleplerim" menüde olmalı; Bot sayfasında "abc" ID'si reddedilmeli.

2.6.2 ile gelenler (aynı indirme + güncelleme yolu): **kurulum adımı yok, güncelleme yeterli.** Şema, `.env` ve bağımlılık değişmez; `/saglik` 2.6.2 döner. Kayıtlar → Kategori listesinin sonuna **Giriş tipi** grubu eklenir (Lead ID ile eklenenler (görselsiz), görselsiz kayıtlar, panelden eklenenler, görselli kayıtlar; adreste `giris=lead|gorselsiz|panel|gorsel`), API'ye `/api/v1/kayitlar?giris=` parametresi gelir. Kontrol: Kayıtlar'da Kategori listesinden "Lead ID ile eklenenler (görselsiz)" seçin; bu ayda yoksa yeşil "Bu ay dışında N Lead ID ile eklenen kayıt var — Tümünü göster" notu çıkmalı. Ayrıntı: `DEGISIKLIKLER_v2.6.2.md`.

2.6.3 ile gelenler (aynı indirme + güncelleme yolu): **kurulum adımı yok, güncelleme yeterli.** Şema yalnız ekleme: `kayitlar.red`, `red_kim`, `red_zaman`, `red_neden` ilk açılışta eklenir (bayrak `core_schema_263_red`; mevcut kayıtlar `red=0`, davranış değişmez); `.env` ve bağımlılık değişmez (isteğe bağlı yeni ayar `BOT_RED_BILDIRIMI`, varsayılan 1); `/saglik` 2.6.3 döner. Kayıt penceresinde ve Bekleyen onaylar satırında **Reddet** (isteğe bağlı neden), Kayıtlar'da **Reddedilen** sekmesi, Excel'de Reddeden / Red zamanı / Red nedeni sütunları, API'de `durum=reddedilen`. Kontrol: bekleyen bir kaydı açıp **Reddet**'e basın; kayıt "Reddedildi" rozetiyle Reddedilen sekmesine geçmeli, Bekleyen sayısı bir düşmeli; **Reddi geri al** eski durumuna döndürür. Ayrıntı: `DEGISIKLIKLER_v2.6.3.md`.

## Sorun çıkarsa

- Güncelleme hatası: betik kendisi geri alır; notu `/var/backups/kanit-paneli/<tarih>/GERI_DONUS_NOTU.txt`.
- Deneme veritabanı: `/root/kanit-yedek-test/` altında durur; gerekirse servisleri durdurup `data/panel.db` yerine kopyalanır.
- Servis günlükleri: `journalctl -u kanit-web -n 50 --no-pager`, `journalctl -u kanit-bot -n 50 --no-pager`.
- Giriş kilidi: Kullanıcılar sayfasında "Kilitli" etiketi; kaydetmek kilidi açar, ya da 15 dakika bekleyin.
