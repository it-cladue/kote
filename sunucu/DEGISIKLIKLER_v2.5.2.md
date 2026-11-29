# 2.5.2 — Tarayıcı araçlarıyla (F12 / İncele) kurcalamaya karşı sunucu denetimleri

## İnceleme kilidi: hareketsizlik sınırı ve kilit sayısı artık sunucuda

**Önce ne yapılabiliyordu?**
Kayıt penceresinde 10 dakika (INCELEME_KILIT_DK) fare / klavye hareketi olmazsa kilidin düşmesi yalnız tarayıcıda
denetleniyordu. Kayıt üzerinde onay, düzenleme ya da silme hakkı olan bir proje admini F12 ile tarayıcı konsolunu açıp küçük bir
döngü yazarsa şunları yapabiliyordu:
- Hiçbir kayıt penceresini açmadan projedeki **bütün** kayıtları kilitlemek,
- 30-60 saniyede bir "nabız" göndererek bu kilitleri istediği kadar (saatlerce) tutmak.

Bu durumda aynı projedeki öbür adminlerin onay, düzenleme, silme ve geri alma işlemleri 409 ile reddediliyor, Bekleyen onaylarda
toplu onay bu kayıtları "başkası inceliyor" diye atlıyordu. Kilidi yalnız süperadmin ya da sahip, kayıt kayıt kaldırabiliyordu.
Yetki yükseltme ya da veri sızıntısı yoktu; ama bir kişi öbürlerinin işini durdurabiliyordu.

**Sunucu şimdi ne yapıyor?**
- **Hareketsizlik sınırı sunucuda:** Tarayıcı, son nabızdan beri fare / klavye hareketi olduysa nabızla birlikte bunu bildirir.
  Son bildirilen hareketten bu yana INCELEME_KILIT_DK dakika geçtiyse sunucu nabzı kabul etmez ve kilidi hemen bırakır. Yalnız nabız
  gönderen bir döngü kilidi bu süreden uzun tutamaz.
- **Kişi başına en çok 3 kilit:** Bir kişi aynı anda en çok 3 kaydı kilitleyebilir. Yeni bir kayıt kilitlenince o kişinin en eski
  kilitleri kendiliğinden bırakılır. Arayüz zaten tek pencere açar; 3, birkaç sekmeyle çalışanlar için paydır. Konsoldan döngüyle
  100 kayıt kilitlemeye çalışan kişinin elinde yalnız son 3 kayıt kalır; öbür adminler geri kalan kayıtlarda çalışmaya devam eder.

Normal kullanımda hiçbir şey değişmez: pencereyi açık tutup çalışan kişinin kilidi düşmez; 10 dakika hareketsiz kalan kişinin
kilidi eskisi gibi düşer, fareyi oynatınca yeniden alınır.

**Sunucunun ayırt edemediği şey (açıkça):** Sunucu, gerçek bir fare / klavye hareketini, konsoldan yazılmış ve sürekli
"hareket=1" gönderen bir betikten ayırt edemez. Aynı şekilde, kilidi sürekli yeniden alan (kayıt penceresini açıyormuş gibi
yapan) bir betiği de ayırt edemez. Yani kötü niyetli ve bilgili bir kişi birkaç kaydı istediği kadar kilitli tutabilir. Buna karşı
koruma şudur:
- Bir kişi aynı anda **en çok 3** kaydı kilitleyebilir; geri kalan bütün kayıtlarda öbür adminler çalışmaya devam eder.
- Kilidi tutan kişinin adı, kilitli kaydın satırında ve kayıt penceresinde görünür ("🔒 Ad Soyad inceliyor"); kim olduğu gizlenemez.
- Betik durursa (tarayıcı kapanırsa, bilgisayar uyursa) kilit **90 saniye** (KILIT_NABIZ_SN) içinde bayatlar ve kendiliğinden düşer.
- Süperadmin ya da sahip, kayıt penceresindeki **"Kilidi kaldır"** ile kilidi hemen kaldırabilir (İşlem Geçmişi'ne yazılır); gerekirse
  kişinin haklarını değiştirir.

Şema değişikliği yok. Yeni ayar yok. Var olan `baslangic` alanı artık "kilidin alındığı ya da son hareketin bildirildiği an"
anlamına gelir.

## Kurcalamaya karşı küçük sağlamlaştırmalar (inceleme bulguları)

Aşağıdakilerin hiçbiri yetki yükseltme değildi; her biri tarayıcı araçlarıyla (F12) denenen küçük açıklardı. Hepsi sunucuda
kapatıldı, şema ve ayar değişikliği yoktur.

**1. Taşıma formundaki kategori listesi (`/talep/kategoriler.json`)**
Önce: giriş yapmış herkes (yalnız görüntüleme hakkı olan dahil) adres çubuğuna proje kodu yazarak herhangi bir projenin kategori
listesini görebiliyordu. Şimdi:
- Süperadmin / sahip her projenin listesini alır (talebi uygularken ve doğrudan taşımada hedef kategoriyi seçer).
- Hiçbir projede talep açamayan kişi (onay, düzenleme ya da silme hakkı yok; ör. yalnız görüntüleyen) "yetkiniz yok" iletisi alır.
- Talep açabilen proje kullanıcısı, **okuma hakkı olduğu** projelerin listesini alır.
- Göremediği bir projenin listesini yalnız **bir kayıt için** alabilir: o kaydın projesinde talep açma hakkı olmalı, kayıt
  silinmemiş olmalı ve istenen proje kaydın kendi projesi olmamalı. Kayıt verilmeden ya da bu koşullar tutmadan istenirse
  "yetkiniz yok" döner.
- Bilinmeyen ya da pasif projede liste boştur.
- Liste yalnız kategori kodu ve adını verir (kategori türü, sıra vb. verilmez).

Neden böyle: "Projeyi değiştir" talebinde kişi, kaydın gitmesi gereken projeyi ve gerekirse o projedeki doğru kategoriyi seçer
(2.5.0 tasarımı; tarayıcı testi `tests/talep_tarayici.js` de bunu sınar). Hedef proje çoğu zaman kişinin göremediği bir projedir.
Bu yüzden formun gerçekten ihtiyaç duyduğu tek liste, yani açık kayıttan seçilen hedef projenin listesi verilmeye devam eder;
form bunun için isteğe kayıt numarasını ekler. Görüntüleyiciler ve kayıtla bağlantısı olmayan istekler artık liste alamaz.
Tamamen kapatmak (kategoriyi yalnız süperadminin seçmesi) formdaki "Doğru kategori" kutusunu kaldırmak demekti; tasarım bu
yüzden korundu.

**2. "Yeniden kur" sonrası güvenilen cihazlar**
Önce: İki adımlı doğrulama yeni anahtarla yeniden kurulunca (telefon kaybolduğunda ya da değiştiğinde kullanılan yol), daha önce
"bu cihazda sorma" denmiş tarayıcılar (ör. kaybolan bir dizüstü) kodu sormadan, yalnız parolayla girebiliyordu. Şimdi yeniden
kurulumda o hesabın bütün güvenilen cihazları aynı işlemde silinir, İşlem Geçmişi'ne "Güvenilen cihazı kaldırdı" satırı yazılır ve
hesabın öbür açık oturumları kapanır. Yeniden kurulumu yapan oturum açık kalır. İlk kurulumda (2FA kapalıyken açma) değişiklik yok.

**3. API SQL sorgusundaki `kategoriler` görünümü**
Önce: Yalnız bazı projeleri kapsayan bir API anahtarı, `/api/v1/sorgu` ile kapsamı dışındaki projelerin kategori adlarını da
okuyabiliyordu (REST `/api/v1/kategoriler` zaten kapsamlıydı). Şimdi böyle bir anahtarın `kategoriler` görünümünde yalnız kendi
projelerine bağlı (etkin) kategoriler bulunur. Tüm projeleri kapsayan anahtar için değişiklik yok. `proje_kategorileri` tablosu
sorguya açılmadı; yalnız görünümün içinde kullanılır.

**4. Çok büyük kayıt numaraları**
Önce: adres çubuğuna `/kayit/99999999999999999999` gibi çok büyük bir numara yazılınca sunucu "Beklenmeyen hata" (500) veriyor ve her
istek İşlem Geçmişi'ne bir "Sunucu hatası" satırı yazıyordu; giriş yapmış herkes bununla geçmişi gereksiz satırlarla doldurabilirdi.
Şimdi adresteki kayıt / talep / görsel / anahtar numaraları veritabanının sınırını (9223372036854775807, en çok 19 hane) aşarsa
veritabanına hiç gidilmeden "bulunamadı" (404) döner; İşlem Geçmişi'ne satır yazılmaz. Aynı denetim formlardan gelen numaralara da
(toplu onay listesi, cihaz kaldırma, API anahtarı iptali, arşiv eşleme, bildirim numaraları, API `sonra` imleci) uygulanır;
bunlarda "geçersiz" iletisi döner.

**5. Görsel bağlantısındaki tehlikeli işaretler**
Önce: "Kanıt ekle" ve görsel değiştirme talebi, `https://gyazo.com/<kimlik>"><svg…>` gibi tırnak ve `< >` içeren bir bağlantıyı kabul
edip olduğu gibi saklıyordu. Panel bunu güvenle gösteriyordu, ama API'den (`/api/v1/kayitlar`, `/api/v1/degisiklikler`) ve Excel'den
ham olarak çıkıyor, bu verileri kaçışsız gösteren başka bir sistemde sorun çıkarabiliyordu. Şimdi bağlantıda yalnız harf, rakam ve
`- . _ ~ : / ? # [ ] ! $ & ( ) * + , = %` işaretleri kabul edilir. Tırnaklar (`"`, `'`, ters tırnak), `< > { } | ^ ;` (ve eskisi gibi boşluk, `@`, ters bölü,
Türkçe karakter) içeren bağlantı, var olan "Yalnız şu adreslerin bağlantıları kabul edilir…" iletisiyle reddedilir. Gerçek Gyazo,
Snappark ve Teamzone bağlantıları (sorgu dizgesi `?…&…` ve `%20` gibi kodlamalarla birlikte) eskisi gibi geçer. Tarayıcıdaki ön
denetim de aynı kümeyi kullanır.

## Olduğu gibi bırakılanlar (bilerek)

- **Kayıt yazımında `surum` alanının isteğe bağlı olması:** Amaç yalnız iki kişinin aynı anda yaptığı değişikliklerin
  **yanlışlıkla** üst üste yazılmasını önlemek. Kurcalayan bir kişi güncel sürümü zaten okuyup gönderebilir; zorunlu yapmak bir
  koruma eklemez, yalnız eski istemcileri bozar. Haklar ve inceleme kilidi her durumda denetlenir.
- **Paralel isteklerde IP başına giriş sınırının (15 dakikada 20 hata) birkaç istek aşılabilmesi:** Hesap başına kilit (5 hatalı
  parola) aynı yükte de tutuyor; sunucudaki fail2ban da IP'yi engelliyor. Aynı anda gönderilen çok sayıda istekte bu sınır birkaç deneme geç devreye girer; hesap başına kilit ve fail2ban etkilenmez.

**Ek (son kontrol):** Telegram ekleyen profili sayfasındaki sayfa numarası da aynı üst sınıra bağlandı; devasa bir numara artık 500 vermez.

## Koordinatör için

- **README** (inceleme kilidi bölümüne): "Pencerede 10 dakika (INCELEME_KILIT_DK) hareket olmazsa kilit, sunucu tarafında da
  düşer; yalnız nabız göndermek kilidi uzatmaz. Bir kişi aynı anda en çok 3 kaydı kilitleyebilir; yeni kilit alınca en eskisi
  bırakılır. Sunucu gerçek hareketi bir betikten ayırt edemez; kilit sahibinin adı görünür ve süperadmin / sahip 'Kilidi kaldır'
  ile kaldırabilir."
- **README** (iki adımlı doğrulama bölümüne): "'Yeniden kur' (yeni anahtar) güvenilen cihazların hepsini kaldırır ve öbür açık
  oturumları kapatır; yeniden kuran oturum açık kalır."
- **README** (API / SQL sorgusu bölümüne): "Tüm projeleri kapsamayan anahtarda `kategoriler` görünümü yalnız kapsamdaki projelerin
  kategorilerini içerir."
- **README** (Kanıt ekle bölümüne): "Görsel bağlantısında tırnak, `< >`, `{ } | ^ ;` gibi işaretler kabul edilmez."
- **KURULUM** (sürüm notlarına): "2.5.2: İnceleme kilidinin hareketsizlik sınırı ve kişi başına 3 kilit sınırı sunucuda
  uygulanır; taşıma formu kategori listesi, API SQL `kategoriler` görünümü kapsamlı; 2FA yeniden kurulumu güvenilen cihazları
  kaldırır; çok büyük kayıt numaraları 404 verir; görsel bağlantısında tehlikeli işaretler reddedilir. Şema ve ayar değişikliği
  yoktur."
- **TEST_SONUCLARI** satırı: `tests/test_v252_guvenlik.py` — inceleme kilidi: yalnız nabızla kilit uzatılamaz; hareket bildiren
  kullanıcı kilidi korur ve 10 dk hareketsizlikte bırakır; kişi başına en çok 3 kilit; taşıma formu kategori listesi kapsamı;
  2FA yeniden kurulumu güvenilen cihazları kaldırır; API SQL `kategoriler` görünümü anahtar kapsamında; çok büyük kimlik 404 ve
  denetim satırı yok; kurcalanmış görsel bağlantısı reddedilir, gerçek Gyazo / Snappark / Teamzone bağlantıları geçer
  (25 test, geçti).
- **_REQUIRED_APP_FILES:** ekleme yok (yalnız var olan dosyalar değişti: `app/kilit.py`, `app/static/panel.js`,
  `app/talep_web.py`, `app/static/talep.js`, `app/iki_adim.py`, `app/panel.py`, `app/api.py`, `app/gorsel.py`,
  `app/bildirim_gecmisi.py`; belge: `API_KULLANIM.md`).
- `tests/test_v251_g.py::test_superadmin_tasi_ve_talep_uygulama_409` içinde Ayşe 5 kaydı birden kilitliyordu. Bu test, her talep
  uygulanmadan önce kilidi yeniden alacak şekilde güncellendi (3 kilit sınırı yüzünden).
