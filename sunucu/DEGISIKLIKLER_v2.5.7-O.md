# Kanıt Paneli 2.5.7 — Takım O: Kullanıcılar listesinde her hesabın satırı aynı boyda

Operatörün 2.5.6 sonrası notu: "düzelmemiş, hâlâ bozuk; biri büyük kutucuk diğeri küçük."

2.5.6'da kutucukların (çiplerin) hepsi aynı yüksekliğe getirilmişti; ama Kullanıcılar sayfasındaki **Projeler** sütunu
her proje için ayrı bir kutucuk ve içinde seviyenin tam yazısını gösteriyordu ("BETA · Özel: Onay, Düzenleme", "GA ·
Özel: Onay, Düzenleme", …). Kutucuklar ikişer ikişer dizildiği için 7 projeli bir hesabın satırı 5 satır boyuna
çıkıyor, 2 projeli hesabın satırı tek satır kalıyordu. Liste bu yüzden "bir kutu büyük, bir kutu küçük" görünüyordu.

Bu sürüm yalnız listenin **görünüşünü** değiştirir. Yetkiler, formlar, adresler, veritabanı ve 2.5.6'daki kategori
kapsamı özelliği aynen çalışır. Veritabanı göçü yoktur.

## Önce / sonra

**Önce (2.5.6):** Projeler hücresinde her proje ayrı kutucuk: `OF · Özel: Onay, Düzenleme`, `GA · Özel: Onay,
Düzenleme`, … Aynı yazı her kutucukta tekrar ediyor; 7 projeli hesabın satırı 213–220 px, 1 projeli hesabınki 67 px
(aynı örnek veriyle ölçüm: 1366 px'te 67–220 px, 1920 px'te 67–213 px).

**Sonra (2.5.7):**

- Projeler hücresi **seviyeye göre gruplu**. Her satır bir seviye: önce kısa seviye adı, ardından yalnız proje kodlu
  küçük kutucuklar. Örnek:
  - `Onay + Düzenleme  [BETA] [GA] [HI] [OF] [PA] [PP] [VI]`
  - `Proje admini  [OF]` ve altında `Görüntüleyici  [GA]`
- Seviye adları kendi sütununda durur (bütün satırlarda aynı genişlik). Bir seviyenin kutucukları alt satıra kayarsa
  seviye adının altına değil, ilk kutucuğun hizasına iner; "adsız" bir kutucuk satırı oluşmaz.
- Seviyeler **yetki gücüne göre** sıralı: Proje admini en üstte, sonra Onay içeren seviyeler (Onay + Silme, Onay +
  Düzenleme, Onay), sonra Düzenleme/Silme, en sonda Düzenleyici ve Görüntüleyici. Hücre iki satırla sınırlı olduğu için en
  güçlü yetki her zaman görünür; "+N proje" arkasında kalmaz.
- Hazır seviyeler kendi adıyla yazılır (Görüntüleyici, Düzenleyici, Proje admini). Hazır seviyeye uymayan izinler
  "Özel: Onay, Düzenleme" yerine kısaca **"Onay + Düzenleme"** diye yazılır. "Özel" sözcüğü yalnız Düzenle panelindeki
  seviye seçiminde kalır.
- Kutucukta yalnız projenin renk noktası ve kodu var. Fareyle üstüne gelince tam yetki görünür (ör. "BETA: Onay,
  Düzenleme").
- Hücre **en çok iki satır** gösterir. Sığmayan projeler varsa ikinci satırın sağında küçük bir **"+N proje"**
  bağlantısı çıkar (N = görünmeyen proje sayısı). Fareyle üstüne gelince hangi projelerin görünmediği yazar (ör.
  "Görünmeyen projeler: PP, VI (Onay + Düzenleme); GA (Düzenleyici)"). Basınca o satır açılır ve bütün projeler görünür.
  Bağlantı "daha az" olur, yeniden basınca satır kapanır.
- Rol, 2FA ve Durum hücreleri her satırda iki satırlık bir bloktur: üstte etiket, altta tek satır not (not yoksa alt
  satır boş kalır). Bütün etiketler satırın aynı üst çizgisinde, notlar aynı ikinci çizgide durur; Projeler'in ilk satırı
  ve görünen ad da aynı üst çizgidedir. Not sığmazsa "…" ile kısalır, fareyle üstüne gelince tam metni görünür.
- Bilgisayarda (1200 px ve üstü) Rol, 2FA ve Durum sütunları en uzun etiket ve notlarına göre sabit genişlikte (208,
  252 ve 200 px), Kullanıcı sütunu %13, Projeler kalan bütün genişliği alır. Örnek verideki hiçbir etiket ve not 1280,
  1366 ve 1920 px'te kısalmıyor; en uzun 2FA etiketi ("Henüz kurmadı — ilk girişte kuracak") de tam sığıyor.
- **Durum** hücresi: üst satırda Aktif/Pasif etiketi ve gerekiyorsa küçük **"şifre değişecek"** işareti (fareyle
  üstüne gelince "İlk girişte şifre değiştirecek"). Alt satırda tek not, öncelik sırasıyla: **"Kilitli: SS:DD kadar"**,
  yoksa **"Son giriş: YYYY-AA-GG SS:DD"** (saniye yalnız başlıkta). Böylece şifresi sıfırlanmış ama daha önce giriş
  yapmış bir hesabın son girişi kaybolmaz. Kilidi açma ipucu ("Düzenle → Kaydet kilidi hemen açar") ve bütün notların tam
  metni alt satırın başlığında (title) durur.
- Uzun görünen adlar en çok iki satır olur, gerisi "…" ile kısalır (tam ad fareyle üstüne gelince görünür).
- Sonuç: 1280, 1366 ve 1920 px'te (açık ve koyu tema) 0, 1, 2, 3 ve 7 projeli hesaplar, sahip, süperadmin, kategori
  kapsamlı, kilitli ve şifre değiştirecek hesaplar **aynı yükseklikte: 81 px** (80 px satır + 1 px çizgi; önce 67–220
  px).
- Telefonda (390 px) hesaplar yine kart görünümünde ve aynı gruplu biçimde. Kartlar içeriğe göre biraz uzayabilir,
  yatay kaydırma yoktur. "+N proje" telefonda da açılıp kapanır.
- Bilinen sınır: 700–1199 px arası (ör. 1024 px tablet) bu sürümün hedefi değil; orada uzun adlar ve proje listeleri
  satırları biraz farklı boyda bırakabilir. 1200–1365 px'te (ör. 1280 px dizüstü) satırlar yine eşit, yalnız Projeler
  sütunu daha dar olduğundan "+N proje" daha sık görünür; bir seviyenin bütün kutucukları sığmazsa o seviyenin adı da
  gizlenir ve projeleri "+N proje"ye sayılır.

### Kategori kapsamı (2.5.6-M) yeni görünümde

- Kapsamlı projenin kutucuğunda kodun yanında kategori sayısı var: `OF ·3`. Fareyle üstüne gelince "OF: Onay, Düzenleme,
  Silme · yalnız 3 kategori: DDS, CVPS, Manuel kayıt" yazar. `data-kategori-kapsami` işareti aynı kutucukta durur.
- Bazı kategoriler pasifse: `OF ·1 (+1 pasif)`.
- Hepsi pasifse kutucuk yine sarı kesik çizgili uyarı kutucuğudur: `OF · kategori yok (hepsi pasif)`.

### Kişiler sayfası

Telegram kişilerinin proje kutucukları zaten yalnız proje kodunu gösteriyor (seviye yazısı yok). En kötü durumda (7
projenin hepsi kişiye özel kurallı) 7 kod kutucuğu 1366 px'te 403 px, 1920 px'te 426 px genişliğindeki sütuna tek satırda
sığıyor (tarayıcı testinde ölçülüyor). Bu yüzden Kişiler sayfasında değişiklik gerekmedi.

## Değişen dosyalar

- `app/yetki.py`: `kisa_seviye_adi()` (liste için kısa seviye adı), `seviye_gucu()` ve `seviye_gruplari()` (aynı
  seviyedeki projeleri bir araya toplar; en güçlü seviye önce, grup içinde kodlar alfabetik).
- `app/panel.py`: Kullanıcılar sayfasına her hesap için `proje_gruplari` verisi eklendi (yalnız görünüm verisi).
- `app/templates/kullanicilar.html`: Projeler hücresi gruplu ve iki satırla sınırlı (seviye adı + `.yetki-grup-kodlar`
  kutucukları), "+N proje" düğmesi var. 2FA ve Durum notları tek satırlık bir kapta; Durum'da tek not (kilit > son giriş)
  ve "şifre değişecek" işareti (`data-sifre-degisecek`). Görünen ad ve kullanıcı adının başlığında (title) tam metin.
- `app/static/stil.css`: "2.5.7 (O)" bölümü eklendi (iki satır sınırı, seviye adı sütunu, sabit sütunlar, 80 px satır,
  hücre başına 56 px'lik iki satırlık blok, tek satır notlar, "şifre değişecek" işareti). Hücreler 2.5.6'daki gibi dikeyde
  ortada kalır; içerik bloğu hücreyi tam doldurduğu için etiketler yine aynı çizgidedir.
- `app/static/panel.js`: "+N proje" / "daha az" düğmesi. Sayıyı ve başlıktaki gizli proje listesini ekranın gerçek
  genişliğine göre hesaplar, pencere boyutu değişince yeniden hesaplar. Seviye adı sütununun genişliğini en uzun ada göre
  ayarlar (yazı tipi bilgisayara göre değişse de ad kesilmez).
- Testler: yeni `tests/test_v257_esit_satirlar.py` ve `tests/v257_esit_satirlar_tarayici.js`. Kutucuk yazısı değiştiği
  için `test_v256_kategori_kapsam.py`, `test_v251_i.py`, `test_sonqa_genel.py`, `kullanicilar_tarayici.js` ve
  `kategori_kapsam_tarayici.js` içindeki birkaç doğrulama yeni biçime çevrildi. Amaçları aynı kaldı (seviye, kapsam sayısı
  ve pasif notu listede görünüyor; `test_v251_i` hâlâ seviye adının hemen ardından OF kutucuğunu arıyor;
  `test_sonqa_genel` sırayı yeni kurala göre — en güçlü seviye önce — denetliyor).

## Testler

- `tests/test_v257_esit_satirlar.py` (3 test). Tarayıcı bölümü bütün `tr.kullanici-satiri` satırlarını 1280, 1366 ve
  1920 px'te (1366'da koyu temada da) ölçer: yükseklikler ±6 px içinde eşit (ölçülen fark 0 px, hepsi 81 px). Ayrıca:
  kutucuklarda seviye yazısı tekrarı yok; alt satıra kayan kutucuklar seviye adının altına girmiyor; seviyeler yetki
  gücüne göre sıralı ve en güçlüsü görünür; aynı satırdaki Rol, 2FA ve Durum etiketleri aynı yükseklikte (bütün satırlarda
  aynı çizgide); Durum'da tek not (kilit > son giriş), "Son giriş" kesilmiyor, kilit ipucu başlıkta; "+N proje"deki N
  gerçekten görünmeyen kutucuk sayısına eşit ve başlık gizli kodları sayıyor; "+N proje" 1366, 1920, 1280 ve 390 px'te
  açılıp kapanıyor; kapsamlı kutucukta sayı ve `data-kategori-kapsami`; 390 px'te yatay taşma yok; Kişiler'de 7 kod tek
  satır. Örnek veri (`tohum_v257`) operatörün ekranındaki "Barlas H" desenini (`karma`: 5 proje Onay + Düzenleme, GA
  Düzenleyici, HI Proje admini; şifre değiştirecek, son girişi var) ve kilitli, uzun adlı bir hesabı (`kilitli`) içerir.
- Bu testin ilk taslağı (10 hesaplı örnek veri, `karma` / `kilitli` / `ozel` eklenmeden önce) 2.5.6'da (HEAD de21629)
  çalıştırıldığında 3 test de başarısız oldu; tarayıcı 23 sorun buldu, ilki: "1366 px: satır yükseklikleri eşit değil
  (fark 146 px) {yetkisiz:67, okur:67, onayci:73, genis:101, cok:213, tekseviye:213, sahip1:67, yonetici:67,
  kapsamli:73, testadmin:67}". Güncel 13 hesaplı örnek veriyle 2.5.6'nın satır yükseklikleri: 1366 px'te 67–220 px
  (fark 153), 1920 px'te 67–213 px (fark 146), 390 px'te 305–521 px; 2.5.7'de üç bilgisayar genişliğinde hepsi 81 px.
- İnceleme düzeltmelerinden önceki 2.5.7 taslağında (73e2a79) genişletilmiş tarayıcı testi 124 sorun buldu (ör.
  "kayan kutucuklar seviye adının altına giriyor", "Rol/2FA/Durum etiketleri aynı hizada değil [26,13,26]", "karma:
  'Son giriş' görünmüyor", "gruplar yetki gücüne göre sıralı değil"); düzeltmeden sonra 0 sorun.

## Koordinatör için

- **KURULUM §13** paragrafı: "2.5.7 yalnız Kullanıcılar listesinin görünüşünü düzeltir. Projeler sütunu artık
  seviyeye göre gruplu ('Onay + Düzenleme [BETA] [GA] …'), her hesabın satırı aynı yükseklikte. İkiden fazla satıra
  sığmayan projeler '+N proje' bağlantısıyla açılır. Yetkiler, formlar ve veritabanı değişmez; göç yoktur. Stil ve betik
  dosyaları `?v=` sürüm ekiyle kendiliğinden yenilenir; eski görünüm kalırsa sayfayı bir kez yenilemek (Ctrl+F5) yeter."
- **TEST_SONUCLARI** satırı: "2.5.7-O: tests/test_v257_esit_satirlar.py 3 passed (2.5.6'da 3 failed, tarayıcıda 23 sorun;
  satır yükseklikleri 67–220 px → 1280/1366/1920 px'te hepsi 81 px). Hedefli set (v256_gorunum, v256_kategori_kapsam,
  v251_i, v250_a, v240_yetki_erisim, v241_iki_adim, sonqa_genel, qa_web, v257) 157 passed. Tam koşu 1136 passed,
  2 deselected (test_paket_manifesti)."
- **README** sürüm notu cümlesi: "2.5.7: Kullanıcılar listesinde projeler seviyeye göre gruplu; her hesabın satırı aynı
  boyda, çok projeli hesaplar '+N proje' ile açılır."
- **Ekran görüntüleri** (aynı tohum verisi, güncel `tohum_v257`, `karma` ve `kilitli` hesapları dahil): takımın çalışma
  alanında `v257/once2/` (HEAD de21629) ve `v257/sonra2/`. Her ikisinde `v257-1366-kullanicilar.png`,
  `v257-1920-kullanicilar.png`, `v257-390-kullanicilar.png` ve `olcum.txt` var; `sonra2/` içinde ayrıca koyu tema
  (`v257-1366-koyu-kullanicilar.png`), 1280 px (`v257-1280-kullanicilar.png`), açılmış 7 projeli satır
  (`v257-1366-kullanicilar-acik.png`, `v257-1920-…-acik.png`, `v257-1280-…-acik.png`) ve test ölçüm çıktısı
  (`olcum_sonra.txt`) bulunur. (`v257/once/` ve `v257/sonra/` ilk taslağın eski tohumla alınmış görüntüleridir.) Tam
  yollar teslim raporunda.
- SURUM, DOSYA_DOGRULAMA.sha256, README, KURULUM ve TEST_SONUCLARI dosyalarına dokunulmadı.
