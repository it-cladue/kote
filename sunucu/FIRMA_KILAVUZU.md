# Kanıt Paneli — Firma kılavuzu

Bu kılavuz, paneli kullanan firma ekibi içindir: **süperadmin (firma yöneticisi)** ve **proje adminleri**. Sunucu,
yedekler ve teknik ayarlar sistem sahibindedir; bu kılavuzda yoktur.

## Roller

| Ekrandaki ad | Kim | Ne yapar |
|---|---|---|
| **Süperadmin — firma yöneticisi** | firmanın tepe yöneticisi | Bütün projeleri ve kayıtları görür; kayıtları onaylar, düzenler, siler. Proje adminlerini ekler ve düzenler, şifre üretir. Proje ve kategori kataloğunu yönetir. |
| **Proje admini** | proje sorumlusu | Yalnız kendi projelerinde: kayıt onaylama, yorum ve soru, rapor ve Excel çıktısı. Hesabına verilen haklara göre düzenleme ve silme de yapar. |
| **Düzenleyici** | — | Kendi projelerinde kayıtları düzenler, onaylayamaz. |
| **Görüntüleyici** | — | Kendi projelerini yalnız okur. |
| Sahip — sistem sahibi (teknik) | sistemi kuran ve işleten kişi | Sunucu, bot, yedekler, ayarlar. Firmaya verilmez. |

Kendi rolünüz sağ üstte adınızın altında yazar.

## Günlük akış

### Proje admini

1. **Ana sayfa**: projelerinizde onay bekleyen kayıt sayısını görün; "Onay bekleyenleri aç" ile başlayın.
2. **Kayıtlar**: kayda tıklayın, görseli ve bilgileri kontrol edin, **Onayla** deyin. Eksik ya da hatalı bilgi varsa
   yorumla sorun ya da (hakkınız varsa) **Düzenle** ile düzeltin. Kanıt geçersizse **Reddet** (2.6.3; aşağıda).
3. **Rapor** ve **Çıktı**: personel bazında rapor ve Excel çıktısı.
4. **Kanıt Kontrolü**: elinizdeki listeyi kayıtlarla karşılaştırın.
5. **Bildirimler** (zil): size sorulan sorular, yeni kayıtlar ve hatırlatmalar.

### Süperadmin (firma yöneticisi)

Proje adminlerinin her şeyine ek olarak:

- **Yönetim → Firma → Kullanıcılar**: listede her hesabın rolü, projeleri, 2FA durumu ("2FA kurulu" / "Henüz kurmadı —
  ilk girişte kuracak" / "Zorunlu değil") ve Aktif / Pasif durumu görünür. Yeni hesap için **Yeni kullanıcı**: kullanıcı
  adı, görünen ad, rol (Proje kullanıcısı), projeler ve her proje için seviye seçin: **Görüntüleyici** (görür),
  **Düzenleyici** (ayrıca düzenler), **Proje admini** (ayrıca onaylar, yorum yazar, siler). Geçici şifre hazır gelir;
  **Kaydet**'ten sonra çıkan kartta kullanıcı adı ve şifre **bir kez** görünür, kopyalayıp kişiye iletin. Kişi ilk
  girişte şifresini değiştirir ve Google Authenticator kurar. Bir hesabı değiştirmek için satırındaki **Düzenle**:
  seviye, şifre sıfırlama, 2FA sıfırlama, güvenilen cihazları iptal, pasife alma. Ayrılan çalışanın hesabını
  **pasife alın**; silmeye gerek yoktur, geçmişi korunur.
- **Kategori kapsamı** (2.5.6): bir proje kullanıcısının bir projede yalnız bazı kategorileri görmesini istiyorsanız
  (ör. PP'de yalnız CVPS), Yeni kullanıcı ya da Düzenle formunda projenin altındaki **Kategoriler: Seçili**'yi işaretleyip
  kategorileri seçin; **Manuel kayıt** katalogda olmayan serbest yazımları, **(boş)** kategorisiz kayıtları kapsar. Kişi
  kapsam dışındaki kayıtları hiçbir yerde görmez (liste, sayılar, rapor, Excel, bildirimler) ve onlarda işlem yapamaz.
  Listede çip "PP · Proje admini · 1 kategori" gibi görünür. "Tümü" ile kapsam kalkar. Pasife aldığınız bir kategori
  kapsamda gri görünür ve etkisizdir. Süperadmin ve sahip her zaman her şeyi görür.
- **2FA sıfırlama** (telefon kaybolduysa): Düzenle → İşlemler → **2FA sıfırla** (onay için kullanıcı adını yazarsınız).
  Proje kullanıcılarının, diğer süperadminlerin ve kendinizin 2FA'sını sıfırlayabilirsiniz; **sahibin 2FA'sını yalnız
  sahip sıfırlar**. Kişinin açık oturumları kapanır, bir sonraki girişte yeniden kurar.
- **2.5.1 güncellemesinden sonra** herkes (2FA'sı henüz kurulu olmayan her hesap) bir sonraki girişinde önce Google
  Authenticator kurar; kurmadan panel açılmaz (yaklaşık 2 dakika). Gerçekten gerekmeyen bir hesapta zorunluluğu
  Düzenle → "İki adımlı doğrulama zorunluluğu" → "Zorunlu değil" ile kaldırabilirsiniz.
- **Yönetim → Firma → Proje / Kategoriler**: proje ve kategori ekleyin, kullanılmayanları pasife alın. Telegram botu yeni
  seçimleri hemen görür.
- **İşlem Geçmişi**: bütün projelerin kayıt hareketleri ve hesap olayları (giriş, kullanıcı ekleme, 2FA).

### 2.6.0-R: Şifre belirleme ve İşlem Geçmişi

- **Şifre belirle** (eski adı "Şifre sıfırla"): Kullanıcılar → kişinin satırında **Düzenle** → İşlemler → **Şifre belirle**.
  "Yeni şifre (isteğe bağlı)" alanına kendiniz yazabilirsiniz; boş bırakırsanız güçlü bir şifre üretilir. Yazdığınız
  şifre en az 8 karakter olmalı, kullanıcı adını içermemeli ve yaygın bir şifre olmamalı. **Kaydet ve göster** deyince
  şifre ekranda **bir kez** görünür; kopyalayıp kişiye güvenli bir yoldan iletin. Kişinin açık oturumları kapanır.
- "Kişi ilk girişte kendi şifresini belirlesin" kutusu varsayılan olarak **işaretsizdir**: belirlediğiniz şifre kalıcı olur.
  İşaretlerseniz kişi ilk girişte şifresini değiştirir.
- Süperadmin yalnız **proje kullanıcılarına** (Görüntüleyici, Düzenleyici, Proje admini) şifre belirler. Belirlenen şifreyi
  sonradan yalnız sistem sahibi görebilir; siz sonucu yalnız o anda, bir kez görürsünüz.
- Kendi şifrenizi Kullanıcılar sayfasından değil, üst menüdeki **Şifre** sayfasından değiştirirsiniz (mevcut şifrenizi
  sorar, oturumunuz açık kalır). Kendi satırınızda bunun için **Şifre değiştir** bağlantısı vardır.
- **2FA sıfırla** değişmedi: Düzenle → İşlemler → **2FA sıfırla**, onay kutusuna kişinin kullanıcı adını yazın. Proje
  kullanıcılarının, diğer süperadminlerin ve kendinizin 2FA'sını sıfırlarsınız; sahibin 2FA'sını yalnız sahip sıfırlar.
- **İşlem Geçmişi** artık yalnız süperadmin ve sahipte. Proje kullanıcıları menüde "İşlem Geçmişi"ni, ana sayfada
  "Son işlemler" kartını ve kayıt penceresinde "İşlem geçmişi" bölümünü görmez; adresi doğrudan açarlarsa "erişim
  yetkiniz yok" sayfası çıkar. Kimin onayladığı kayıt penceresinin üstünde yazmaya devam eder. Proje admini **Kişiler**
  sayfasını ve kişi geçmişini görmeye devam eder.

### 2.6.0-P: Kayıtlarda personel kodu araması ve "Link açılmıyor"

- **Ara kutusu**: yalnız rakam yazarsanız (ör. `115`) ve seçili projelerde bu kodda bir personel varsa, yalnız o
  personelin kayıtları gelir; `1150`, `2115` ya da üye ID'sinde 115 geçen kayıtlar gelmez. Sonuç satırında
  "Arama: **115** (personel kodu — tam eşleşme)" yazar. Aynı sayıyı üye ID, lead, link ve açıklamada da aramak için
  hemen yanındaki **Tüm alanlarda ara** bağlantısına basın; geri dönmek için **Yalnız personel kodu**. Bu kodda personel
  yoksa ya da harf yazdıysanız arama eskisi gibi bütün alanlarda yapılır. `0115` ile `115` farklı kod sayılır.
- **Gelişmiş filtreler → Personel kodu (tam)**: bir personelin kayıtlarını başka süzgeçlerle (Ara kutusu dahil)
  birlikte görmek için kodu buraya yazın.
- **"Link açılmıyor"** kutusu (kırmızı): kaydın Gyazo linki şu an açılmıyor (görsel Gyazo'dan silinmiş ya da Gyazo yanıt
  vermiyor). Kayda tıklayıp linki kendiniz açmayı deneyebilir ya da ekleyenden yeni link isteyebilirsiniz. Sistem yaklaşık
  10 dakika sonra linki kendiliğinden yeniden dener. Turuncu **"Dosya yok"** ise sunucudaki dosyanın kaybolduğunu söyler.
- Yeni eklenen bir Gyazo kanıtında küçük resim birkaç saniye "Görsel hazırlanıyor" görünebilir; sayfayı yenilemeniz
  gerekmez, görsel kendiliğinden gelir. Sayfada çok sayıda yeni görsel varsa bu bir iki dakika sürebilir; 2 dakika
  içinde gelmeyen kutunun altında **"Sayfayı yenileyin"** yazar.
- Rapordan gelen "(boş)" personel süzgeci açıkken Personel kodu (tam) alanına bir kod yazarsanız süzgeç o koda geçer.

### 2.6.2: Kayıtlarda "Giriş tipi" (Lead ID ile eklenenler)

Lead ID bir kategori değil, kaydın **nasıl eklendiğidir** (Telegram'da fotoğraf yerine Lead ID yazılarak). Bu yüzden
Lead ID kayıtları kendi kategorileriyle listelenir; hepsini birden görmek için Kayıtlar → **Kategori** listesinin en
altındaki **Giriş tipi** grubunu kullanın:

- **Lead ID ile eklenenler (görselsiz)**: Telegram'da Lead ID ile eklenen kayıtlar.
- **Görselsiz kayıtlar (Lead ID + panel)**: hiç görseli olmayan bütün kayıtlar (Lead ID kayıtları, görselsiz panel
  kayıtları ve eski Excel'in bağlantısız satırları).
- **Panelden eklenenler**: panelden **Kanıt ekle** ile eklenen kayıtlar.
- **Görselli kayıtlar (fotoğraf / bağlantı)**: fotoğrafı ya da Gyazo / başka bağlantısı olan kayıtlar.

Seçim hemen uygulanır; sonuç satırının üstünde "Süzgeç: Giriş tipi: Lead ID ile eklenenler" yazar, yanındaki **kaldır**
yalnız bu süzgeci kaldırır. Sekme sayıları, sayfalar, Kart / Galeri görünümleri ve **Excel (bu görünüm)** aynı süzgeci
izler. Liste varsayılan olarak **bu ayı** gösterir; Lead ID kayıtları bu ay dışındaysa yeşil bir not "Bu ay dışında N Lead
ID ile eklenen kayıt var — **Tümünü göster**" der. Tablo görünümünde Lead ID'li kaydın Üye ID hücresinin altında
"Lead 3983764" gibi küçük bir satır görünür. Listeden bir kategori seçmek giriş tipi seçimini bırakır (liste tek seçimlidir);
ikisini birlikte uygulamak için adres kullanılır, ör. `/kayitlar?kategori=DDS&giris=lead` (liste kategoriyi gösterir, notta
"Giriş tipi" yazar). Proje kullanıcıları yalnız kendi projelerinin ve kategorilerinin kayıtlarını görür.

### 2.6.3: Onayla / Reddet

Onay yetkisi olan herkes (proje admini, süperadmin) onay bekleyen bir kaydı **Onayla** ya da **Reddet** ile sonuçlandırır.

- **Ne zaman Onayla:** kanıt doğru ve raporlamada kullanılabilir.
- **Ne zaman Reddet:** kanıt geçersiz (yanlış üye, başka kişinin görseli, kurala uymayan kanıt) ama kaydın izi kalmalı.
  Kayıt penceresinde Onayla'nın yanındaki **Reddet** düğmesine basın (kısayol **R**); sayfa içinde "Red nedeni (isteğe bağlı)"
  alanı açılır (en çok 300 karakter), **Evet, reddet** ile biter. **Bekleyen onaylar** sayfasında her satırda da küçük bir
  **Reddet** düğmesi vardır; satır kalkar, sayılar düşer, çıkan bildirimdeki **Geri al** reddi hemen geri alır. Toplu red yoktur.
- **Onaylı kayıt reddedilmez:** önce **Onayı kaldır**, sonra Reddet. Silinen kayıt reddedilmez; önce **Geri al**. Silinmiş
  ve reddedilmiş bir kaydın reddi de silme geri alınmadan kaldırılamaz.
- **Geri alma:** reddedilmiş kayıtta pencerede **Reddi geri al** (kayıt yeniden onay bekler) ya da doğrudan **Onayla**
  (red kalkar, kayıt onaylanır) vardır. Pencerenin onay satırı "Reddeden: ad · zaman" ve varsa "Neden: …" yazar; İşlem
  Geçmişi'nde "Red" satırı nedeniyle, "Red geri alma" satırı "Kaldırılan red nedeni: …" ile görünür.
  Kayıtlar sayfasındaki toplu onay da seçimdeki reddedilmiş kayıtları onaylar ve reddi kaldırır (eski red bilgisi İşlem
  Geçmişi'nde kalır); toplu onay kaldırma reddedilmiş kayda dokunmaz.
- **Nerede görünür:** reddedilen kayıt artık "Onay bekleyen" sayılmaz: ana sayfa kartı, menüdeki sayı, zil, hatırlatmalar ve
  Bekleyen onaylar ondan düşer. Kayıtlar'da **Reddedilen** sekmesinde (telefonda "Red") ve Hepsi'nde "Reddedildi" rozetiyle
  durur. Excel çıktısında Durum ve Takım lideri onayı sütunları **Reddedildi** yazar; "Reddeden", "Red zamanı", "Red nedeni"
  sütunları Onay zamanı'ndan sonra gelir. Proje özeti sayfasında reddedilenler proje satırındaki "KT bekleyen" sütununa ve
  "Takım lideri onayı YOK" toplamına girmez, ayrı "Reddedilen" satırında sayılır. **Kanıt Kontrolü** reddedilen kaydı (silinen
  gibi) hiçbir modda eşleşme adayı saymaz: listedeki satır yalnız reddedilmiş bir kayıtla eşleşiyorsa sonuç "yok" olur.
  Kategori temizliği ekranında reddedilenler "Bekleyen" sütununda değil, yanında "+N reddedilen" olarak görünür. Personel raporunda reddedilen kayıt (silinen gibi) toplamlara ve onay oranına girmez; Durum →
  **Reddedilen** seçilirse yalnız onlar sayılır.
  Onay yetkisi olmayan kullanıcılar için reddedilen kayıt da onaysız sayılır: `ONAYSIZ_GORUNUM=gizle` ise görünmez, `uyar` ise
  kırmızı uyarıyla görünür.
- **Personel ne görür:** kaydı Telegram'dan eklediyse (son 30 gün) bota "⛔ #N kaydın reddedildi. Neden: …" mesajı gider
  (birkaç saniyelik gecikmeyle; bu sürede reddi geri alırsanız mesaj gitmez). Bottaki /son listesinde kayıt "⛔ reddedildi"
  görünür ve kişi onu düzeltemez.
- **Sil ile farkı:** Sil kaydı silinenlere taşır (yanlışlıkla girilmiş, mükerrer kayıt); Reddet kaydı yerinde bırakır ve
  "takım lideri geçersiz saydı" bilgisini nedeniyle saklar. Reddedilmiş kayıt gerekirse silinebilir; silme geri alınırsa
  yine "Reddedildi" olarak döner.

### 2.6.0-Q: Gyazo (proje admini)

Gyazo eylemleri ve Gyazo durumu sizde görünmez. Kayıtta görseli ve bağlantıyı eskisi gibi görürsünüz; bağlantı açılmıyorsa
firma yöneticinize (süperadmin) bildirin. Telegram'daki personel için kural (2.6.1, varsayılan): personel yalnız **görseli** gönderir;
bot Gyazo'dan söz etmez, sistem görseli sunucuda saklar ve Gyazo'ya kendisi yükler. (Sistem sahibi isterse
`TELEGRAM_KANIT_MODU=gyazo_once` ile bot önce Gyazo bağlantısı ister.)

### 2.6.0-Q: Gyazo rozetleri ve eylemleri (süperadmin)

- Kayıt penceresinde **Gyazo rozeti**: "Gyazo: Tamam" (yeşil), "Gyazo: Bekliyor" ya da "Bekliyor (anahtar kurulu değil)" /
  "Bekliyor (2. deneme)" (sarı), "Gyazo: Link açılmıyor" (kırmızı), "Gyazo: Yok" (gri). Yanında "Sunucu kopyası: Var/Yok".
- Düğmeler: **Gyazo'ya yükle** (bağlantısı olmayan, sunucuda görseli olan kayıt), **Gyazo linkini yenile**, **Gyazo linki
  hatalı** (sunucuda görsel varsa yeni bağlantı kendiliğinden oluşturulur; yoksa **Ekleyenden görsel iste (Telegram)**
  çıkar: ekleyene "Kayıt N için görsel yeniden gerekiyor" mesajı gider — `gyazo_once` modunda "Kayıt N için Gyazo
  bağlantısı açılmıyor" —, yanıtı kaydı kendiliğinden günceller),
  **Yeniden dene** (aynı görsel Gyazo'da iki kez görünebilir; onay ister). Sunucuda Gyazo anahtarı yoksa yükleme düğmeleri
  soluk görünür; sistem sahibi anahtarı kurup servisleri yeniden başlatınca bekleyenler (ve anahtarsızken "Gyazo linki
  hatalı" denen kayıtlar) kendiliğinden yüklenir. Görsel isteği ilk yanıtla kapanır.
- Ana sayfada "Gyazo: N kayıt bekliyor, M kayıtta link açılmıyor" satırı ve Kayıtlar → Gelişmiş filtreler → **Gyazo**
  süzgeci yalnız sizde (ve sahipte) görünür.

## Neyi görmezsiniz ve neden

Aşağıdakiler **teknik** bölümlerdir ve yalnız sistem sahibine açıktır. Yanlış bir tıklamanın sistemi durdurmasını önler
ve sunucu bilgilerini korur:

- Bot yönetimi, Arşiv, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı, Sistem durumu kartı.
- İşlem Geçmişi'nde **IP adresleri** ve teknik olaylar (sunucu hataları, güvenlik engelleri, ayar değişiklikleri, yedekler).
- "Sistem" bildirimleri.

Bu sayfalardan birinin adresini açarsanız "Bu sayfa teknik bir sayfadır ve yalnız sistem sahibine açıktır" yazar. Bu bir
hata değildir.

Süperadmin ayrıca şunları yapamaz: başka süperadmin ya da sahip hesabını düzenlemek, kimseyi sahip yapmak, başka
süperadminin 2FA zorunluluğunu değiştirmek. Kendi 2FA zorunluluğunuzu ve proje adminlerininkini değiştirebilirsiniz.

## Sistem sahibinden ne istersiniz

Şu durumlarda sistem sahibine yazın. Ne gördüğünüzü, saati ve mümkünse ekran görüntüsünü ekleyin:

- Telegram botu yanıt vermiyor ya da görseller gelmiyor.
- Bir kaydın görseli açılmıyor.
- Hatırlatma ya da özet bildirimlerinin saatini değiştirmek istiyorsunuz.
- Kategori temizliği yapacaksınız: önce sahibin **yedek almasını** isteyin. Temizlik yalnız yedekten geri alınır.
- Dış bir sisteme veri aktarımı ya da API erişimi gerekiyor.
- Yeni bir süperadmin hesabı gerekiyor.
- Sahibin telefonu kayboldu ya da başka süperadmin olmadığı için kendi 2FA'nızı sıfırlatacak kimse yok (proje
  kullanıcılarının ve diğer süperadminlerin 2FA'sını siz sıfırlarsınız).
- Panel "Bu adresten erişim izinli değil" diyor (ofis IP adresi değişmiş olabilir).
