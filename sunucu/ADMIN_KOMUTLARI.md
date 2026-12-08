# Süperadmin yönetim karşılıkları

Panelde `admin` yetkisi süper admindir. Takım admini (`OF`, `OF:oku,kt` gibi) kendi kanıtlarını kontrol eder/onaylar/yorumlar; bot ve hesap yönetimine giremez. Yeni kanıt yalnız Telegram’dan eklenir. Şifre ve token panelde gösterilmez.

| Eski Telegram komutu | Site karşılığı |
|---|---|
| `/durum` | Bot yönetimi üst durum şeridi; heartbeat, bakım ve duraklatma |
| `/istatistik`, `/kayit_raporu` | Bot yönetimi → İstatistik ve kayıt raporu; proje sayıları ve en çok ekleyenler |
| `/son_kullanicilar`, `/kullanici_ara`, `/engelliler` | Telegram kullanıcıları → ID/ad araması, son 1/2/24 saat, 7/30 gün ve durum filtreleri |
| `/kullanici_durum` | Kullanıcı ID bağlantısı → onay, engel, deneme ve açık oturum detayı |
| `/engelle`, `/engel_kaldir` | Kullanıcı formu / Engeli kaldır; mevcut onay korunur |
| `/engel_kaldir_sifirla` | Tam sıfırla; onay, engel, deneme ve oturum temizlenir |
| `/onayli_sil` | Onayı kaldır; yeniden parola gerekir |
| `/oturumlar`, `/oturum_temizle` | Açık oturum listesi; kullanıcı veya tüm oturumları temizle |
| `/kategori_liste`, `/kategori_bilgi`, `/kategori_akislari` | Kategori akışları tablosu ve sorulan alan açıklaması |
| `/kategori_ekle`, `/kategori_sil`, `/kategori_yayinla` | Kategori ekle/düzenle/kaldır/yayınla; yeni seçimlere anında yansır |
| `/yedekle` | SQLite yedeği al; medya ayrıca yedeklenmeli |
| `/bakim_ac`, `/bakim_kapat` | Bakım aç/kapat |
| `/son_hatalar` | Hatalar ve başarısız güncellemeler; düzelince tekrar dene |
| `/kapat` | Botu güvenli duraklat; süreç/sunucu çalışsa da mesaj işlemez. Site üzerinden Sürdür ile açılır |
| `/admin_cikis` | Web hesabından Çıkış; Telegram admin oturumu ayrı kalır |
| `/excel_mod`, `/excel_son_satir` | Emekli: canlı Excel yok. Veritabanı kayıt sayıları ve ayrı Excel Kontrol ekranı kullanılır |

Telegram’da `/yardim_admin` yeni komut listesini gösterir. Bot duraklatılmışken Telegram’dan devam komutu alınamaz; site üzerinden Sürdür seçilmelidir. İşlemler denetim kaydına yazılır. Ağ hataları ve kalıcı gelen/giden kuyruk, kanıt kayıtlarını çoğaltmadan yeniden denemeyi destekler.

## Kayıt onayı ve reddi (2.6.3)

Panelde onay yetkisi (`kt`) olan kullanıcı kayıt penceresinde **Onayla**, **Onayı kaldır**, **Reddet** (isteğe bağlı neden,
300 karakter) ve reddedilmiş kayıtta **Reddi geri al** düğmelerini görür; Bekleyen onaylar sayfasında satır başına Reddet vardır
(toplu red yok). Onaylı kayıt önce onayı kaldırılmadan, silinmiş kayıt önce geri alınmadan reddedilemez. Uç: `POST
/kayit/<id>/red` (`deger=1` reddet, `deger=0` geri al, `sebep`, `surum`). İşlem Geçmişi kodları: `reddet` ("Red"),
`red_kaldir` ("Red geri alma"). Telegram'daki ekleyene giden mesaj `BOT_RED_BILDIRIMI` ile açılır/kapanır (varsayılan açık).
Salt okunur denetim: `SELECT proje,COUNT(*) FROM kayitlar WHERE red=1 AND silindi=0 GROUP BY proje;`

## Roller ve Telegram admin kimliği (2.5.0)

2.5.0'dan itibaren süperadmin **firma yöneticisidir**: bütün projeleri ve kayıtları, Kullanıcılar, Proje / Kategoriler, Düzeltme talepleri ve Kişiler sayfalarını görür; Bot yönetimi, Arşiv, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı, Sistem durumu ve Veri aktarımı yalnız **sahip** hesabına açıktır. Yukarıdaki tablodaki bot yönetimi sayfaları bu yüzden sahip içindir; Telegram kişilerinin onay / engel / sınır işlemleri ise süperadminin **Yönetim → Kişiler** sayfasındadır. Telegram `/admin` komutları (`ADMIN_IDS` + `ADMIN_PASSWORD`) panel rolünden bağımsızdır: `ADMIN_IDS` yalnız sistem sahibinin Telegram kimliği olmalı; firma yöneticisinin kimliği eklenmez.

## Kategori kapsamlı proje hesabı (2.5.6)

Bir proje kullanıcısı bir projede yalnız seçtiğiniz kategorileri görebilir (ör. PP'de yalnız CVPS ve DDS). Panelde: **Yönetim → Firma → Kullanıcılar → Düzenle** (ya da **Yeni kullanıcı**) → projenin altındaki **Kategoriler: Seçili** → kutular → **Kaydet**. Sahip ve süperadmin verir; süperadmin ve sahip hesapları hiçbir zaman kapsamlı değildir. Kapsam dışı kayıtlar o kişiye hiçbir sayfada, sayıda, çıktıda ve bildirimde görünmez. Sunucudan (sahip):

| Komut | Ne yapar |
|---|---|
| `python -m app.cli kullanici-rol <ad> --kategori PP=CVPS,DDS` | PP'de yalnız CVPS ve DDS (katalog kodu ya da adı; `manuel` = katalog dışı yazımlar, `bos` = kategorisiz). Birden çok `--kategori` verilebilir; verilen projenin kapsamı tümüyle değişir |
| `python -m app.cli kullanici-rol <ad> --kategori-temizle PP` | PP'de kapsamı kaldırır (yeniden bütün kategoriler) |
| `python -m app.cli kullanici-rol <ad> 'PP:oku,kt' --kategori PP=DDS` | Rol ve kapsam birlikte |

Kapsam değişikliği oturumu kapatmaz; İşlem Geçmişi'nde "Kullanıcı güncelleme" satırına eski/yeni kategoriler yazılır. Ayrıntı: `DEGISIKLIKLER_v2.5.6-M.md`.

## Personelin Telegram menüsü (2.5.3)

Saha personelinin telefonundaki bot menüsünde yalnız beş komut vardır: `/start` (Başla), `/son` (Kayıtlarım), `/yanit` (Soruları yanıtla), `/iptal` (İptal), `/yardim` (Yardım). `/yanit` kişiye panelden **Ekleyene sor (Telegram)** ile yöneltilmiş ve henüz yanıtlanmamış soruları düğme olarak listeler; kişi hangisini yanıtlayacağını seçer ve yanıtını yazar. Gelen soru mesajında da **Yanıtla** düğmesi vardır. Yanıttan sonraki 3 dakika içinde yazılan, Lead ID'ye benzemeyen metin için bot "yanıta ekleyeyim mi?" diye sorar; 15 dakikadan eski bir yanıt isteminde yazılan metin de sorulmadan yanıt sayılmaz. `/gyazo` menüden kalktı; kişiye özel Gyazo tercihi yoktur. 2.6.1'den beri (varsayılan `TELEGRAM_KANIT_MODU=gorsel`) personel yalnız görsel gönderir ve bot Gyazo'dan hiç söz etmez; sunucu görseli saklar ve anahtar kuruluysa arka planda Gyazo'ya kendisi yükler (ayrıntı aşağıdaki 2.6.0-Q alt başlığında). Yönetici komutları (`/admin` ve sonrası) menüde görünmez; eskisi gibi elle yazılır.

### 2.6.0-Q / 2.6.1: Telegram'da kanıt ve Gyazo

2.6.1'den beri varsayılan mod `gorsel`dir: saha personeli görseli gönderir; bot karşılamada, /start'ta, /yardim'da, onayda ve "görsel iste" mesajında Gyazo'dan hiç söz etmez (2.5.7 metinleri). Sunucu görseli saklar ve Gyazo anahtarı kuruluysa arka planda Gyazo'ya kendisi yükler; anahtar yoksa kayıt sessizce "Gyazo bekliyor" olur. Kişi yine de bir Gyazo bağlantısı gönderirse kabul edilir. Gyazo sonucu kişiye bildirilmez (yalnız `TELEGRAM_GYAZO_SONUC_BILDIR=1` ise). Lead ID yazmak eskisi gibi çalışır. Bu davranış **Çalışma ayarları → Telegram ve Gyazo → TELEGRAM_KANIT_MODU** ile seçilir: `gorsel` (varsayılan), `gyazo_once` (bot karşılamada önce **Gyazo bağlantısı** ister, `https://gyazo.com/…`; görsel de kabul edilir — 2.6.0'ın varsayılanı), `yalniz_gyazo` (görsel tek başına kabul edilmez; açıklamasında Gyazo bağlantısı olan görsel ve panelden istenen görsel hariç), `serbest` (2.5.7 davranışı aynen). `/gyazo` komutu yoktur; yukarıdaki paragraftaki `BOT_GYAZO_SOR=1` yalnız `serbest` modda anlamlıdır.

## Excel Check

Excel Kontrol’den XLSX yükle, çalışma sayfasını seç, alanları Excel sütunlarına bağla ve karşılaştırılacak kutuları işaretle. Örneğin Proje + Kategori + Personel + Üye ID. En az bir kimlik alanı gerekir. İstersen projeyi ve KT durumunu sabitle. Kriterlerin tümü aynı kayıtta tutmalıdır; benzer metin tahmini yapılmaz.

Sonuçta bulundu, yok, birden çok eşleşme ve eksik alan/erişim kapsamı sayıları gösterilir. Bulunanların kalıcı sistem ID’leri (`#123`) kayıt detayına götürür. Çoklu eşleşmeler tek bir kanıt seçilmiş gibi sunulmaz. Boş/formül sonucu olmayan değerler kesin eksik kanıt sayılmaz. Yetkisiz projede kanıt olup olmadığı açıklanmaz.

Tam rapor veya yalnız **yok** olanlar indirilebilir. Bu yükleme kayıt eklemez; Excel sadece karşılaştırma girdisidir. Başlık 1. satırdır, XLSX en fazla 12 MB HTTP yüklemesi/128 MB açılmış içerik ve 20.000 ilgili satırla sınırlıdır. Baştaki sıfır önemliyse hücreyi Excel’de metin olarak tut; sayı hücresinden kaybolmuş sıfırlar tahminle geri eklenmez.

## Kayıt biçimi, Gyazo ve tema

Bot kayıt biçimini sormaz (TELEGRAM_KANIT_MODU=serbest hariç). Gyazo bağlantısıyla gelen kanıtta bağlantı yazılır ve görsel sunucuya da kalıcı olarak kopyalanır; görselle gelen kanıt sunucuda saklanır ve arka planda Gyazo'ya yüklenir. Gyazo yüklemesi görseli dış servise gönderir; bağlantıyı bilen görebilir. Yerel dosya her durumda korunur. Gyazo eylemleri panelde yalnız süperadmin ve sahipte görünür.

Telegram tema düğmesi veya `/tema` renkli/sade tercihini kullanıcı bazında saklar. Telegram'ın native buton renkleri mavi/yeşil/kırmızıyla sınırlıdır; diğer proje renkleri işaretlerle ayrılır. Site koyu modu varsayılandır, sağ üstteki açık/koyu tema düğmesi tarayıcıda saklanır. Eski global onaylı listesi yeni bot kimliğinde ilk parola girişini atlamaz; her fotoğrafta yeniden değil, bu bota ilk güvenli girişte şifre gerekir.

### 2.6.0-P: Gyazo önbelleği tekrar taraması (`gyazo-onbellekle --tekrar-tara`)

Gyazo bazen henüz hazır olmayan bir görsel için geçici bir "hazırlanıyor" resmi verebilir; bu resim önbelleğe yazıldıysa
farklı kayıtlarda aynı görsel görünür. Tarama ağ kullanmaz, yalnız sunucudaki önbelleğe bakar:

```bash
cd /opt/kanit-paneli
sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-onbellekle --tekrar-tara            # yalnız rapor
sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-onbellekle --tekrar-tara --esik 5   # en az 5 farklı link
sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-onbellekle --tekrar-tara --sil      # raporlananları sil
```

- Aynı görseli (SHA-256) **3** ya da daha fazla farklı Gyazo/Snappark/Teamzone kimliğinde taşıyan önbellek dosyaları
  listelenir; rapor ekrana ve `data/gyazo-tekrar-tara.json` dosyasına yazılır. Son satır
  `GYAZO_TEKRAR_TARA: N grup …` biçimindedir.
- `--sil` yalnız `data/tmp/gyazo` ve `data/tmp/dis` altındaki bu dosyaları ve küçük resimlerini siler; kayıtlar değişmez.
  Silinen görseller bir sonraki gece işinde ya da ilk görüntülemede yeniden indirilir.
- Görsel klasörüne (`gorseller`, kalıcı Gyazo kopyaları `gorseller/gyazo_kopya` dahil) **asla dokunmaz**; oradaki eş
  dosyalar raporda "korunan" olarak görünür.
- Aynı ekran görüntüsü gerçekten 3 kez yüklendiyse de raporlanır; silmeden önce raporu kontrol edin.

### 2.6.0-Q: Gyazo öncelikli kanıt

- **2.6.1:** varsayılan mod `gorsel`dir; bot personele Gyazo'dan söz etmez, görseli sunucu Gyazo'ya yükler (ayrıntı yukarıdaki "2.6.0-Q / 2.6.1" bölümünde). Aşağıdaki maddeler sunucu tarafı ve panel için her modda geçerlidir.
- Bot kayıt biçimini **sormaz**. Gyazo bağlantısıyla gelen kanıtta bağlantı yazılır ve görsel sunucuya da kalıcı olarak kopyalanır (`gorseller/gyazo_kopya/`; gece yedeğine girer, hiçbir zaman silinmez). Görselle gelen kanıt sunucuda saklanır ve arka planda Gyazo'ya yüklenir (`TELEGRAM_GYAZO_OTOMATIK=1`). Gyazo yüklemesi görseli dış servise gönderir; bağlantıyı bilen görebilir (`access_policy=anyone`).
- Sunucuda Gyazo anahtarı yoksa akış değişmez; görselle gelen kayıt "Gyazo bekliyor" olarak işaretlenir ve sahip anahtarı kurup servisleri yeniden başlatınca dakikada en çok 20 kayıt kendiliğinden yüklenir. Gyazo bağlantısıyla gelen kayıt "Gyazo: Tamam" sayılır (yüklenecek bir şey yoktur); sunucu kopyası henüz yoksa bu ayrıca "Sunucu kopyası: Yok" olarak görünür.
- Personel bağlantıyı bir sözcükle birlikte yazsa da ("kanıt https://gyazo.com/…") bağlantı alınır; içinde gyazo.com geçen metin Lead ID sayılmaz.
- **Ekleyenden görsel iste (Telegram)** isteği ilk başarılı yanıtla kapanır; aynı mesaja sonradan gelen yanıt kaydı değiştirmez. Askıya alınmış kişinin yanıtı kabul edilmez.
- Kayıt penceresindeki Gyazo rozeti ("Gyazo: Tamam / Bekliyor / Link açılmıyor / Yok", "Sunucu kopyası: Var/Yok") ve **Gyazo'ya yükle**, **Gyazo linkini yenile**, **Gyazo linki hatalı**, **Yeniden dene**, **Ekleyenden görsel iste (Telegram)** düğmeleri yalnız süperadmin ve sahipte görünür. Proje kullanıcısı yalnız görseli ve bağlantıyı görür.
- Kayıtlar → Gelişmiş filtreler → **Gyazo** (bekliyor / link açılmıyor / sunucu kopyası yok) yalnız süperadmin ve sahipte.

## Veri aktarımı (2.5.0, yalnız sahip)

Bütün kanıt verisini başka bir panelin veritabanına taşımak için sunucuda tek komut (ZIP paketi `/opt/kanit-paneli/data/disa/` altına yazılır; panelde **Yönetim → Veri aktarımı** listesinde de görünür ve oradan indirilebilir):

```bash
sudo runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli disa-aktar --durum hepsi --gorseller --sql mysql
```

Komut paketin yolunu ve bir yükleme satırı yazar. Paketi açın (`unzip kanit-aktarim-….zip`) ve hedef veritabanına yükleyin:

```bash
mysql --default-character-set=utf8mb4 -u USER -p DB < veritabani-mysql.sql
psql -d DB -v ON_ERROR_STOP=1 -f veritabani-postgresql.sql          # --sql postgresql ile alınmış pakette
sqlite3 hedef.db < veritabani-sqlite.sql                               # --sql sqlite ile alınmış pakette
```

- MySQL'de veritabanını bir kez `CREATE DATABASE DB CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;` ile açın. Tablolar `kp_` önekiyle kurulur (`kp_kayitlar`, `kp_yorumlar`, `kp_projeler`, `kp_kategoriler`, `kp_kisiler`, `kp_aktarim`). Dosyayı iki kez yüklemek güvenlidir (kayıtlar güncellenir, çoğalmaz).
- Bütün görsellerin pakete girmesi için önce: `sudo runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli gyazo-onbellekle` (sunucuda kopyası olmayan görseller paketteki `gorsel_eksik.csv` dosyasında listelenir).
- Yalnız değişenler (artımlı): `--son-aktarimdan` ekleyin ya da `--sonra "YYYY-AA-GG SS:DD:ss"` verin (değer bir önceki paketin `README_VERI.md` dosyasında yazar). Silinen kayıtlar `silindi=1` ile gelir; artımlıda durum süzgeci uygulanmaz (onayı kaldırılan kayıt `onayli=0` ile gelir) ve gelen kayıtların bütün yorumları pakete girer.
- **Eşitleme noktası kuralı:** `--son-aktarimdan` yalnız **süzgeçsiz** alınmış son başarılı aktarımın zamanını kullanır: proje ve kanıt tarihi süzgeci olmadan, `--durum hepsi` ile (ya da kendisi artımlı olan) aktarım. Yalnız bir proje, bir tarih aralığı ya da yalnız onaylılar için alınan tek seferlik paket **eşitleme noktası değildir** ve atlanır; böylece arada başka bir projede değişen kayıt hedefte eksik kalmaz. Komut çıktısında süzgeçli paket için "eşitleme noktası değil" yazar; panelde "Son aktarımlar" listesinde de öyle görünür.
- `--son-aktarimdan`, `--proje` / `--baslangic` / `--bitis` ile birlikte verilirse komut `Hata: …` yazıp çıkış kodu 1 ile durur (süzgeçli çalıştırma eşitleme noktası olamaz). Hiç süzgeçsiz aktarım yoksa da durur ve önce bir kez `disa-aktar --durum hepsi` (`--son-aktarimdan` olmadan) almanızı söyler. Düzenli eşitleme (ör. her gece) şöyle kurulur: `disa-aktar --durum hepsi --sql mysql --son-aktarimdan`.
- Diğer seçenekler: `--proje OF,PA`, `--durum onayli|bekleyen|silinenler`, `--baslangic 2026-11-01 --bitis 2026-11-30` (kanıt tarihi), `--sql postgresql|sqlite`, `--cikti /bir/klasor` (paketi ayrıca oraya kopyalar), `--tahmin` (yalnız boyut tahmini), `--json`.
- Pakette şifre, iki adımlı doğrulama bilgisi, API anahtarı, IP adresi, ham Telegram verisi ve ayarlar **yoktur**. Her alanın anlamı paketteki `README_VERI.md` dosyasındadır. En yeni 5 paket saklanır, 7 günden eskiler silinir (en yenisi kalır).
- Sürekli eşitleme (5 dakikada bir yalnız değişenler) için API: `GET /api/v1/degisiklikler` — örnek betik API_KULLANIM.md §3.7.
