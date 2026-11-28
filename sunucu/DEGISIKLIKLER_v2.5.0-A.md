# Kanıt Paneli 2.5.0 (A) — Rol katmanları ve teknik yüzey

2.4.2 üzerine aynı güncelleme yoluyla uygulanır (KURULUM §13). **Veritabanı şeması değişmez**, `.env` değişmez.
Saklanan rol değerleri de aynıdır (`sahip`, `admin`, proje metinleri); yalnız ekranda görünen adlar ve kimin neyi
gördüğü değişti. Paneli firmaya teslim etmeden önce okuyun: **SAHIP_KILAVUZU.md** (operatör) ve **FIRMA_KILAVUZU.md**
(firmaya verilecek kılavuz).

## Ne değişti

### Üç katman

| Saklanan değer | Ekrandaki adı | Kim | Ne görür |
|---|---|---|---|
| proje hakları (`OF:oku,kt` …) | **Proje admini** (onay hakkı varsa), **Düzenleyici** (yalnız düzenleme), **Görüntüleyici** (yalnız okuma) | firma çalışanları | kendi projeleri |
| `admin` | **Süperadmin — firma yöneticisi** | firmanın tepe kullanıcısı | bütün projeler ve kayıtlar, Kullanıcılar (proje adminleri), Proje / Kategoriler; **teknik hiçbir şey** |
| `sahip` | **Sahip — sistem sahibi (teknik)** | operatör (siz) | her şey |

Eski "Takım lideri" etiketi artık **Proje admini**. Kullanıcılar sayfasındaki rol seçicide her rolün yanında ne
yaptığı yazar. Her hesap gerçek yetkisine göre adlandırılır: yalnız okuyan hesap her yerde (başlık, sahip adayı listesi,
yazılı onay metni "Rol değişikliği: Görüntüleyici → Süperadmin") **Görüntüleyici**, yalnız düzenleyen **Düzenleyici**
olarak görünür. Kayıt ekranlarındaki "takım lideri onayı" yazıları da "proje admini onayı" oldu. Excel çıktısındaki
**"Takım lideri onayı" sütun adı değişmedi**: firmanın bu sütuna bağlı tabloları ve formülleri bozulmasın diye.

### Teknik sayfalar yalnız sahibe

Bu sayfa ve adresler artık yalnız sahip hesabıyla açılır; süperadmin ve proje kullanıcıları **403** ve şu açıklamayı görür:
"Bu sayfa teknik bir sayfadır ve yalnız sistem sahibine açıktır."

- Bot (`/bot`, `/bot/islemler.json`, `/bot/kullanici/<id>`)
- Arşiv (`/arsiv`, `/arsiv/gorsel/<id>`)
- Yedekler (`/yonetim/yedekler`), Çalışma ayarları (`/yonetim/ayarlar`; 2.4.x'te süperadmin salt okunur görürdü)
- Sistem durumu (`/yonetim/sistem-durumu.json`, `/durum.json`) ve ana sayfadaki **Sistem durumu** kartı
- `/manus-routes.json` (geliştirici adres listesi)
- API anahtarları ve Erişim sınırı (zaten yalnız sahipteydi)
- Ana sayfanın altındaki **bot durumu** yazısı (süperadmin yalnız "Sürüm 2.5.0" görür)
- **"Sistem" bildirimleri** (sunucu komutu içerir) yalnız sahip hesaplarına gider. 2.4.x'te süperadminlere yazılmış
  eski "Sistem" bildirimleri panel açılırken bir kez silinir (hatırlatma işi kapalı olsa bile), sonra her turda yeniden
  temizlenir. Ayrıca zil, `/bildirim.json` ve Bildirimler sayfası sahip olmayan hesaba "Sistem" türünü hiç göstermez;
  Bildirimler sayfasındaki "Sistem" tür seçeneği de yalnız sahipte vardır.
- Telegram ekleyen profilindeki "Bot durumu" düğmesi yalnız sahipte.
- Kategori temizliği sayfası süperadmine açık kalır; ancak sunucu komutları ve "Önce yedek al" düğmesi yalnız sahipte.
  Süperadmin bunların yerine "Yedeği sistem sahibi alır: uygulamadan önce sahibe haber verin" notunu görür.

### Yönetim menüsü iki başlık

- **Firma**: Proje / Kategoriler, Kullanıcılar (2.5.0'ın diğer parçalarıyla Kişiler ve Düzeltme talepleri de buraya gelir).
- **Yalnız sahip**: Bot, Arşiv, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı (ve Veri aktarımı).
  Bu başlık süperadmine hiç görünmez.

Menünün üstünde rolün kısa açıklaması yazar: "Süperadmin — firma yöneticisi" ya da "Sahip — sistem sahibi (teknik)".

### İşlem Geçmişi

- **IP adresleri** (sütun, IP ile arama, CSV'deki IP sütunu) yalnız sahibe görünür.
- Teknik olay türleri sahip olmayan herkesten gizlenir (İşlem Geçmişi, CSV ve ana sayfadaki "Son işlemler"):
  erişim engeli ve erişim sınırı ayarı, CSRF ve sunucu hataları, çalışma ayarı değişiklikleri, API anahtarı işlemleri,
  Telegram yönetici girişleri, hesap kilitleri ve IP giriş sınırı, yedekler, bot bakım / duraklatma / oturum temizleme /
  kuyruk yeniden deneme, İşlem Geçmişi CSV indirmeleri ve veri aktarımı. Liste: `app/teknik_yuzey.py`.
- İşlem süzgecindeki öneri listesi de sahip olmayana teknik işlem kodlarını önermez.
- İki adımlı doğrulama (`2fa_*`) ve hesap olayları (kullanıcı ekleme, güncelleme, giriş) hesap olaylarıdır; süperadmin
  görmeye devam eder.

### Kullanıcılar sayfası

- **Sahip ataması**: panelden "Sahip yap" yalnız sahipte. Süperadmin için yalnız **hiç sahip hesabı olmamış** kurulumda
  (ilk kurulum) açıktır. Bir kez sahip tanımlandıysa — sonradan pasife alınmış, kilitlenmiş ya da rolü düşürülmüş olsa
  bile — süperadmin 403 alır ve kart görünmez. Kurtarma sunucudadır:
  `python -m app.cli kullanici-rol <kullanici> sahip`.
- **2FA zorunluluğu**: sahip her hesapta değiştirir. Süperadmin yalnız düzenleyebildiği hesaplarda (proje kullanıcıları)
  ve kendi hesabında değiştirir. Başka süperadminlerin ve sahibin satırında form yoktur; doğrudan gönderim 403 alır.
  **2.4.2'den fark:** 2.4.2'de süperadmin herkesin zorunluluğunu (sahip dahil) kaldırabiliyordu. Bu, "firma yöneticisi
  sahibe dokunamaz" kuralıyla çelişiyordu. Bu yüzden `tests/test_v242_iki_adim_hesap.py` içindeki
  `test_superadmin_ve_sahip_herkesinkini_kaldirir` testi yeni kurala göre yeniden yazıldı.

## Güncellemeden sonra kontrol

1. Sahip hesabıyla girin: menüde iki başlık görünür; ana sayfada Sistem durumu kartı vardır.
2. Süperadmin hesabıyla girin: menüde yalnız "Firma" başlığı görünür. `/bot` açılınca 403 ve açıklama çıkar.
   İşlem Geçmişi'nde IP sütunu yoktur.
3. Henüz sahip hesabınız yoksa **önce** sahibi belirleyin (Kullanıcılar → "Sahip hesabını belirleyin" ya da CLI).
   Yoksa Bot, Yedekler ve Çalışma ayarlarına kimse giremez.

## Değişen ve eklenen dosyalar

- Yeni: `app/teknik_yuzey.py`, `tests/test_v250_a.py`, `tests/roller_tarayici.js`, `FIRMA_KILAVUZU.md`, `SAHIP_KILAVUZU.md`.
- Değişen: `app/yetki.py` (teknik_mi, etiketler), `app/panel.py` (kapılar, İşlem Geçmişi süzgeci, sahip ataması, 2FA hedef
  kuralı, 403 metni), `app/isletim.py` (üç sayfa sahip_gerekli), `app/durum.py` (alıcılar sahip, eski satır temizliği),
  `app/kullanicilar.py` (sahip_gecmisi_var, onay metninde hesap bazlı rol adı),
  `app/bildirim_gecmisi.py` (sahip olmayana 'sistem' türü okunurken de süzülür), `app/ayarlar.py` ve `app/cli.py` (yardım metinleri), şablonlar (base, ana,
  _sistem_durumu, kullanicilar, ayarlar, bot, arsiv, yedekler, katalog, kategori_temizligi, _yedek_dugmesi,
  telegram_kayitlari, bildirimler, kayitlar), `static/stil.css` (menü grupları).
- Testler: teknik sayfaları süperadmin hesabıyla açan eski testler, hesabı önce sahip yapacak şekilde güncellendi
  (`tests/test_web.py: sahip_web`). Etiket metinleri ("Takım lideri" → "Proje admini", özetler) yeni adlara çekildi.
  `test_v240_yetki_erisim.py::test_sahip_gerekli_kancasi_genisletilebilir` artık `bot_sayfasi`'nı kümeden yalnız kendisi
  eklediyse çıkarır. Eskiden test sırasına göre `/bot` kapısını kümeden siliyordu.
  `test_bildirim_231.py` içindeki onay şeridi metni "proje admini onayı" olarak güncellendi (Excel sütun adı aynı).

## Koordinatör için

**README cümlesi:**
2.5.0'dan itibaren panelde üç katman vardır: **Proje admini** (kendi projeleri), **Süperadmin — firma yöneticisi**
(bütün projeler ve kayıtlar, teknik hiçbir şey) ve **Sahip — sistem sahibi** (teknik sayfalar: Bot, Arşiv, Yedekler,
Çalışma ayarları, API anahtarları, Erişim sınırı, Sistem durumu, IP verileri). Firmaya süperadmin hesabı verilir; sahip
hesabı ve Telegram `ADMIN_IDS` yalnız operatörde kalır (SAHIP_KILAVUZU.md, FIRMA_KILAVUZU.md).

**KURULUM §13 paragrafı:**
2.5.0'a geçerken: güncellemeden **önce** bir sahip hesabınız olduğundan emin olun
(`python -m app.cli kullanici-rol <sizin_kullanici_adiniz> sahip`). 2.5.0'da Bot, Arşiv, Yedekler, Çalışma ayarları ve
Sistem durumu yalnız sahibe açılır; süperadmin hesapları bunlara 403 alır. Güncellemeden sonra sahip hesabıyla girip
Yönetim menüsünde "Yalnız sahip" başlığını görün. Firmaya hesap vermeden önce SAHIP_KILAVUZU.md'deki teslim kontrol
listesini uygulayın.

**TEST_SONUCLARI satırı:**
2.5.0-A (rol katmanları ve teknik yüzey): `tests/test_v250_a.py` 26 test (teknik uç matrisi sahip / süperadmin / proje
admini / görüntüleyici; İşlem Geçmişi IP ve teknik olay süzgeci, CSV; sistem bildirimleri; sahip ataması; 2FA hedef
kuralı; menü grupları; etiketler; temizlik beklenmeden süzülen eski sistem bildirimleri; tarayıcı 1366/390 px, ekranlar /tmp/kanit-ekran/p250-A/) geçti. HEAD 2.4.2 üzerinde
24'ü kalıyor (sahip satırı ve ilk kurulum ataması değişmediği için geçer). Tam takım: 768 geçti, 2 seçim dışı
(test_paket_manifesti).

**_REQUIRED_APP_FILES eki** (`deploy/update-support.py`): `"teknik_yuzey.py"`.

**Başka takımlar için birleştirme notları:**
- `base.html` Yönetim menüsünde Takım B ("Düzeltme talepleri" /talepler), Takım C ("Kişiler" /kisiler) ve Takım E
  ("Veri aktarımı", "Yalnız sahip" grubuna) bağlantılarının yeri Jinja yorumuyla işaretlidir. Uç adları da
  `yonetim_aktif` listesine eklenmeli.
- Şablonlarda teknik koşul `{% if teknik %}` (bağlam değişkeni, `yetki.teknik_mi(g.yk)`). Python'da `yetki.teknik_mi(g.yk)`.
- Yeni teknik denetim olay türleri `app/teknik_yuzey.py` içindeki `TEKNIK_ISLEMLER` / `TEKNIK_ONEKLER`'e eklenmeli.
  `veri_aktarimi*` önek olarak zaten var.
- Blueprint uçları için `isletim.sahip_gerekli` örneği: uç adı `'<blueprint>.<işlev>'` olarak `yetki.SAHIP_GEREKLI_EYLEMLER`'e
  girer. `panel.sahip_gerekli` blueprint içinde kullanılmamalı, çünkü yalnız işlev adını kaydeder.
- Telegram `/admin` komutları (`ADMIN_IDS` + `ADMIN_PASSWORD`) panel rolünden bağımsızdır. ADMIN_KOMUTLARI.md'ye
  "ADMIN_IDS yalnız sistem sahibinin Telegram kimliği olmalı; firma yöneticisinin kimliği eklenmez" cümlesi eklenebilir
  (SAHIP_KILAVUZU.md bunu zaten söyler).
