# Kanıt Paneli 2.5.0 (D) — Bekleyen onaylar: tek sayfa, tek ölçü, sakin hatırlatma

İstek: "Şu 3 gündür bekleyen kısmı saçma, daha özenli ve görünümü kolay olsun."

Önceki sürümde aynı onay işi yedi ayrı yerde, dört farklı sayıyla görünüyordu: ana sayfadaki "Onay bekleyen kayıt" kutusu,
proje kartlarındaki "3 gündür bekleyen" rozetleri, rapor çipindeki bekleyen sayısı, zilde kayıt başına satırlar, kendiliğinden
açılan "Bekleyen kontroller hatırlatması" penceresi, zildeki "Hatırlatmalar (N)" düğmesi ve Kayıtlar'daki "En az … gündür bekleyen"
süzgeci. Ayrıca "3 gündür" takvim gününe, rozet ise geçen saate bakıyordu. 2.5.0'da bunların yerine tek bir sayfa, tek bir ölçü ve
kişi başına en çok bir hatırlatma satırı var.

Güncelleme her zamanki yoldan uygulanır (KURULUM §13). Veritabanına yalnız küçük bir tablo eklenir (`bekleyen_tercih`); ilk açılışta
okunmamış eski hatırlatma satırları **okundu** sayılır (silinmez, Bildirimler sayfasında durur).

## Tek ölçü: geçen süre ve dört bant

Bir kaydın bekleme süresi, panele geldiği andan bu yana geçen süredir (ilk görülme, yoksa kayıt tarihi). Her yerde aynı dört bant
kullanılır:

| Bant | Kural | Renk |
|---|---|---|
| **Bugün** | 24 saatten az | gri |
| **1–2 gün** | 24 saat ile 72 saat arası | sarı |
| **3–6 gün** | 72 saat ile 7 gün arası | turuncu |
| **7+ gün** | 7 gün (168 saat) ve üzeri | kırmızı |

Tam 24 saat "1–2 gün", tam 72 saat "3–6 gün", tam 7 gün "7+ gün" bandına girer. Ana sayfa kartı, Bekleyen onaylar sayfası, zildeki
satır, hatırlatmalar ve Kayıtlar'daki "Bekleme süresi" süzgeci aynı sayıları verir.

> Not: "3 gündür bekleyen" sayısı eskiden takvim gününe göre sayılıyordu (dün gece 23:30'da gelen kayıt bugün 00:10'da "1 gündür"
> sayılabiliyordu). Artık geçen süreye bakılır; Excel raporlarıyla karşılaştırırken sınırdaki birkaç kayıt farklı banda düşebilir.

## Bekleyen onaylar sayfası (üst menü → **Bekleyen onaylar**)

Onay işinin tek yeri. Menüde yanında bekleyen sayısı yazar (çok geniş olmayan ekranlarda, 1440 px'e kadar — çoğu dizüstünde de —
yer kazanmak için kısaca "Onaylar").

- **Kim ne görür?** Proje admini yalnız onay yetkisi olduğu projeleri görür ve onaylar. Süperadmin ve sahip bütün projeleri görür,
  onaylayabilir ve sayfanın üstünde **Projeye göre geciken** tablosunu görür (her proje için bekleyen, 3+ gün, 7+ gün, en eski ve o
  projenin proje adminleri). Yalnız görüntüleme yetkisi olan kişi bu sayfada iş göremez; menüde de görmez.
- **Düzen:** Kayıtlar projeye göre gruplanır; en geciken proje en üsttedir. Her projede bantlar en eskiden (7+ gün) en yeniye
  (Bugün) sıralanır, her bantta da en eski kayıt üsttedir.
- **Her satırda:** küçük görsel, kayıt numarası, kategori, personel ve üye ID, ekleyen, bekleme rozeti ve iki düğme:
  - **Onayla** — kaydı hemen onaylar, satır listeden kalkar. Altta çıkan **Geri al** ile onay 8 saniye içinde geri alınır.
  - **Aç** — Kayıtlar sayfasındaki kayıt penceresinin aynısı açılır (görseli büyütme, soru sorma, düzenleme, "Onayla ve sonraki").
- **Toplu onay:** Proje başlığında **Bu projedekileri onayla (N)**, her bant başlığında **Bu gruptakileri onayla**. Basınca tarayıcı
  penceresi değil, sayfanın altında bir onay çubuğu çıkar ("12 kayıt onaylanacak (OF · 7+ gün)"); **Evet, onayla** ile onaylanır ve
  **Geri al** ile tümü geri alınabilir. Bu arada başka biri tarafından değiştirilen kayıt atlanır ve sayısı bildirimde yazar.
- **Süzgeçler:** üstte bant çipleri (Tümü / 7+ gün / 3–6 gün / 1–2 gün / Bugün; telefonda kaydırınca üstte kalır), Proje ve
  Kategori seçimi. Seçimler bu tarayıcıda kişi başına hatırlanır; sayfaya yeniden gelince aynı süzgeçle açılır.
- **Boş durum:** "Onay bekleyen kayıt yok. Harika!"
- **Çok büyük birikim** (ör. eski Excel aktarımından yüzlerce bekleyen): sayfa her projenin her bandından en eski 100 kaydı gösterir;
  böylece hiçbir proje ve hiçbir bant sayfadan düşmez. Çipler, proje ve bant başlıkları ve menüdeki sayı her zaman **bütün**
  bekleyenleri sayar (ana sayfa kartı ve zille aynı sayı; Kategori süzgecinde de). Kalabalık bandın altında "Bu bantta en eski 100
  kayıt gösteriliyor; N kayıt daha var. Hepsini Kayıtlar'da aç" notu çıkar. Toplu onay yalnız sayfada görünen kayıtları onaylar
  (düğmedeki sayı budur); kalanlar için onayladıkça sayfayı yenileyin.
  Sayfada olmayan kayıtların sayıları sonuç alanıyla birlikte gelir: başkası onay verdiğinde çıkan **"Yeni kayıt veya değişiklik var →
  Sonuçları yenile"** şeridiyle yenileyince satırlar da sayılar da güncellenir; önceden sayfada olmayan, yenilemeyle görünen kayıt iki kez
  sayılmaz, yenilemede sayfa dışına düşen yeni kayıt da sayılır (çipler, başlıklar ve menü yine ana sayfa kartı ve zille aynı).

## Ana sayfa: tek "Bekleyen onaylar" kartı

"Onay bekleyen kayıt" kutusu, proje kartlarındaki "3 gündür bekleyen" rozetleri ve rapor çipindeki bekleyen sayısı kaldırıldı.
Yerine tek kart var: toplam ("24 kayıt onayınızı bekliyor"), dört bandın sayıları (tıklanınca o bant seçili açılır), "en eskisi
10 gün" ve **Onaylamaya başla →** (en eski bant seçili açılır). Proje kartlarında Bekleyen / Onaylı / Silinen sayıları kalır.
Kart yalnız onay işi olan kişiye görünür. Kısayollardaki bağlantı da "Bekleyen onaylar" oldu.

## Zil: en fazla tek satır, pencere yok

- Girişte kendiliğinden açılan **"Bekleyen kontroller hatırlatması" penceresi** ve zildeki **"Hatırlatmalar (N)"** düğmesi kaldırıldı.
- Zil açılınca en üstte tek sabit satır durur: **"Onayınızı bekleyen 24 kayıt var; 11 tanesi 3 günden eski (en eskisi 10 gün)."**
  Basınca okunmamış hatırlatmalar okundu olur ve Bekleyen onaylar en eski bant seçili açılır. Satır her yoklamada yenilenir;
  onay verdikçe sayı hemen düşer.
- Hatırlatma satırları zil listesinde ayrıca görünmez; zil rozetinde hepsi birlikte tek sayılır. Yeni gelen hatırlatma eskisi gibi
  sağ üstte kart ve kısa sesle haber verir.
- Bekleyen bitince (hepsi onaylandı) sabit satır kalkar ve okunmamış günlük / 2 saatlik hatırlatma kendiliğinden okundu sayılır:
  zilde açıklamasız "1" kalmaz. Gün sonu özeti o günün tarihli özeti olduğu için kalır; sabit satır yokken zil listesinde normal
  satır olarak görünür (basınca okundu olur). Ana sayfadaki "Bekleyen onaylar" kartı da zil gibi arka planda güncellenir.

## Hatırlatma politikası

Her kişi **en çok bir tür** hatırlatma alır ve kendisi seçer: **Şifre** sayfasında (sağ üst → Şifre) yeni **Bekleyen hatırlatması**
kartı:

| Seçim | Ne zaman | Varsayılan |
|---|---|---|
| **Günde bir (sabah)** | İstanbul saatiyle 09:30'da, yalnız 1 günden eski bekleyen varsa | proje adminleri |
| **2 saatte bir** | 08:00–20:00 arasında 2 saatte bir (2.3.8'deki "Bekleyen özeti") | — |
| **Gün sonunda** | İstanbul saatiyle 18:00'de; bugün eklenen ve onaylanan sayılarıyla | süperadmin ve sahip |
| **Hiç** | Hatırlatma yok; zildeki sabit satır yine görünür | — |

Hepsi aynı cümleyi kullanır ("Onayınızı bekleyen N kayıt var; M tanesi 3 günden eski (en eskisi X gün)."). Yeni satır her
seferinde **öncekinin yerine geçer**; zilde ve Bildirimler sayfasında birikmez.

- **Kayıt başına satırlar kapalı.** Her eski kayıt için ayrı "… gündür bekliyor" satırı ve kayıt başına "N saattir bekliyor"
  satırı artık üretilmez. Gerekirse Çalışma ayarları → "Eski kayıt başına hatırlatma" bölümünden açılabilir (önerilmez); açılırsa
  yalnız projede onay yetkisi açıkça verilmiş kişilere gider — süperadmin kayıt başına satır almaz.
- **Gün sonu özeti** süperadmin ve sahibe varsayılan olarak gider; proje adminleri isterse kendi seçer. "Gün sonu özetini ayrıca
  alacaklar" ayarına (`GUN_SONU_ALICILAR`) yazılan adlar, Şifre sayfasındaki seçimleri ne olursa olsun gün sonunu da alır — yalnız
  kişi kendisi **Hiç** seçtiyse almaz. Bu adlara 2.4.2'deki gibi **görebildikleri** projelerin özeti gider; onay yetkisi gerekmez
  (yalnız görüntüleme yetkisi olan müdür de alır). `ONAYSIZ_GORUNUM=gizle` ise onay yetkisi olmayan projeler sayılmaz.
- Bu listedeki kişi, onay yetkisi olmasa da Şifre sayfasında **Bekleyen hatırlatması** kartını görür: kartta "Adınız gün sonu özeti
  alıcıları listesinde: görebildiğiniz projelerin gün sonu özeti saat 18:00 zile gelir. Almak istemiyorsanız Hiç seçin." yazar ve
  yalnız **Gün sonunda** ve **Hiç** seçenekleri çıkar (diğer seçenekler ona bir şey göndermez). Onay yetkisi olan listedeki kişi dört
  seçeneği de görür, kartta aynı not durur. Listede olmayan ve onay yetkisi olmayan kişi kartı eskisi gibi görmez.

### Çalışma ayarları (Yönetim → Çalışma ayarları → Hatırlatmalar)

Yardım metinleri kısaldı; eski ayar adları kabul edilmeye devam eder.

| Ayar | Varsayılan | Anlamı |
|---|---|---|
| Proje adminleri için varsayılan hatırlatma (`HATIRLATMA_VARSAYILAN`) | Günde bir | Kişi seçim yapmadıysa geçerli olan |
| Günlük hatırlatma saati (`HATIRLATMA_SAATI`) | 09:30 | 0 = kapalı |
| Gün sonu özeti saati (`GUN_SONU_SAAT`) | 18:00 | 0 = kapalı |
| "2 saatte bir" seçenlerin aralığı (`BEKLEYEN_OZET_SAAT`) | 2 | 0 = kapalı |
| "2 saatte bir" saat penceresi (`BEKLEYEN_OZET_PENCERE`) | 08:00-20:00 | boş = bütün gün |
| Kaç günden eski bekleyen kırmızı görünsün (`HATIRLATMA_GUN`) | 3 | Kayıtlar'daki rozet rengi |
| Kayıt başına hatırlatma satırları (`HATIRLATMA_KAYIT_BAZLI`) | Kapalı | eski davranış; önerilmez |

`BEKLEYEN_OZET_YONETICI` artık etkisizdir (her kişi kendi seçer); değeri kabul edilir.

## Kayıtlar ve menü

- Kayıtlar → Gelişmiş filtreler'deki "En az … gündür bekleyen" kutusu yerine **Bekleme süresi** seçimi: Bugün / 1–2 gün / 3–6 gün /
  7 gün ve üzeri / 3 günden eski. Eski `bekleme=N` bağlantıları çalışmaya devam eder (geçen süreyle).
- **"Kanıt Kontrolü"** adı her yerde **"Liste karşılaştırma"** oldu: üst menü, sayfanın başlığı, Çıktı sayfasındaki düğme ve Bot
  sayfasındaki not (Excel listesini kayıtlarla karşılaştıran sayfa; adresi aynı).
  Onay işi bu sayfada değil, Bekleyen onaylar'dadır.

## Yeniden yazılan testler (bilerek)

Eski pencere, rozet ve kayıt başına satır davranışını kodlayan testler yeni davranışa göre yeniden yazıldı:

- `tests/test_bildirim_231.py` — kayıt başına kural artık `HATIRLATMA_KAYIT_BAZLI=1` ile sınanır; süperadmin alıcı değil; proje özeti → `/bekleyen?proje=…`; ana sayfa kartı.
- `tests/test_hatirlatma_233.py` — 2 saat kuralı açık kt alıcılarıyla; gün sonu alıcıları (tercih + ek alıcı), yeni metin, satırın yerine geçmesi, hedefler.
- `tests/test_bekleyen_ozet_238.py` ve `tests/bekleyen_ozet_tarayici.js` — özet yalnız "2 saatte bir" seçenlere, tek satır, yeni metin; pencere ve "Hatırlatmalar (N)" yok.
- `tests/test_bildirim_popup_233.py` ve `tests/bildirim_popup_tarayici.js` — hatırlatma penceresi, "Daha sonra", odak tuzağı adımları kaldırıldı; kart + ses + tek sabit satır.
- `tests/test_inceleme_231.py` — kayıt başına alıcı açık kt; ana sayfa rozet/KPI denetimleri karta çevrildi.
- `tests/test_v240_panel.py` — gün sonu varsayılan alıcıları, KPI → kart, özet hedefi; `test_a2_gun_sonu_alicilar_ek_alicidir`: listedeki yalnız okuyan kişi de görebildiği projelerin özetini alır.
- `tests/test_genel_v22.py` — menü adı ve `/excel-kontrol` sayfa başlığı "Liste karşılaştırma — Kanıt Paneli", KPI → kart.
- `tests/test_personel_ozet_234.py` — ana sayfa rapor çipinde bekleyen sayısı yok (rapor sayfasında var).
- `tests/test_panel_kanit_ekle_236.py` — kayıt başına 2 saat satırı açık kt alıcısına.
- `tests/test_fixpass_kayitlar.py`, `tests/test_sonqa_kayitlar.py` — kayıt penceresi `_kayit_modal.html` / `_kayit_lightbox.html` parçalarına taşındığı için şablon okuyucu parçaları da okur.

Yeni: `tests/test_v250_d.py` (bant sınırları 24/72/168 saat, gruplama ve sıra, satırda onay + geri al, bant toplu onayı ve sürüm
denetimi, süzgeç anahtarı, yetkiler, ana sayfa = sayfa sayıları, zil satırı ve yenilenmesi, pencere kalıntısı yok, hatırlatma politikası,
göç, Kayıtlar süzgeci, ifade taraması; sayfa sınırının üstünde sayılar, bekleyen bitince zil rozeti, gün sonu ek alıcıları,
"Liste karşılaştırma" adı), `tests/bekleyen_tarayici.js` (1366 ve 390 px, açık ve koyu tema) ve `tests/bekleyen_sinir_tarayici.js`
(sınırın üstünde JS sonrası çip/menü/başlık sayıları = ana sayfa kartı); ekran görüntüleri `/tmp/kanit-ekran/p250-D/`.

Son inceleme düzeltmeleri (2. tur), testleri önce yazıldı:

- Sayfada olmayan kayıtların sayıları (`data-gosterilmeyen`) artık `#bekleyen-sayfa` üzerinde değil, `#kayit-sonuclari` üzerindedir ve
  `bekleyen.js` bunları her hesaplamada o anki sonuç alanından yeniden okur. Önceden yalnız sayfa açılışında okunuyordu; "Sonuçları
  yenile" sonrası eski sayılar yeni satırlara ekleniyor, çipler/başlıklar/menü ana sayfa kartından fazla görünüyordu (ör. sunucu 10,
  sayfa 12). Sınamalar: `test_gosterilmeyen_sayilar_sonuc_alaninda_ve_yenilenir` ve `bekleyen_sinir_tarayici.js`'teki yenileme adımı
  (ikinci oturum iki kaydı onaylar, şeritteki **Sonuçları yenile** basılır, sayılar `/bildirim.json` toplamıyla aynı;
  `sinir-390-02-yenilendi.png`).
- `GUN_SONU_ALICILAR`'daki yalnız okuyan kişi Şifre sayfasında kartı görür ve **Hiç** ile gün sonunu kapatabilir:
  `test_gun_sonu_listesindeki_okuyan_tercih_kartini_gorur`.
- Ekran görüntülerinde her satırda "Dosya yok" görünmesinin nedeni test sırasıydı: `tests/test_v240_isletim.py`'deki
  `python -m app.panel` provası `bekleyen` modülünün sakladığı panel modülünü geri yüklemiyordu; tam takımda ondan sonra gelen
  `/bekleyen` istekleri provadaki ayarları (başka görsel klasörü) kullanıyordu. Prova artık bunu da geri yükler (ürün kodunda
  değişiklik yok; sunucuda tek panel modülü vardır). Tarayıcı senaryosu satırlardaki küçük görsellerin gerçekten yüklendiğini
  (`img.mini`, `naturalWidth > 0`, "Dosya yok" yok) denetler; tohum görsel adını bot gibi `GORSEL_KLASOR`'e göre göreli yazar.
  Ekran görüntüleri aynı adlarla tam takım içinde yeniden üretildi.

## Koordinatör için

**README cümlesi** (bildirimler / hatırlatma bölümüne, eski "hatırlatma penceresi" paragrafının yerine):

> Onay işi tek sayfadadır: üst menü → **Bekleyen onaylar** (projeye göre gruplu, Bugün / 1–2 gün / 3–6 gün / 7+ gün bantları, satırda
> Onayla ve Aç, proje ya da bant toplu onayı, Geri al). Ana sayfada tek "Bekleyen onaylar" kartı, zilde tek satır vardır; kendiliğinden
> açılan pencere yoktur. Her kişi Şifre sayfasından hatırlatma sıklığını seçer (günde bir / 2 saatte bir / gün sonunda / hiç).

**KURULUM §13 paragrafı** (2.5.0 güncelleme notlarına):

> 2.5.0 (Bekleyen onaylar): güncelleme `bekleyen_tercih` tablosunu ekler ve ilk açılışta okunmamış eski kayıt başına hatırlatma
> satırlarını okundu sayar (silinmez). `.env`'e dokunmak gerekmez. Kayıt başına hatırlatmalar artık varsayılan kapalıdır
> (`HATIRLATMA_KAYIT_BAZLI=0`); proje adminleri günde bir satır (09:30, `HATIRLATMA_SAATI`), süperadmin/sahip gün sonu özeti alır.
> 2.3.8'deki 2 saatlik özet isteyene açıktır (Şifre sayfası ya da `HATIRLATMA_VARSAYILAN=2saat`). `GUN_SONU_ALICILAR` artık
> **ek** alıcıdır (önceden varsayılan alıcıların yerine geçiyordu); listedeki adlar eskisi gibi görebildikleri projelerin özetini
> alır, Şifre sayfasında "Hiç" seçen almaz (listedeki kişi onay yetkisi olmasa da Şifre sayfasında bu kartı görür). Doğrulama: menüde "Bekleyen onaylar", ana sayfada tek kart,
> girişte pencere açılmaz; `python -m app.cli hatirlatma-uret` çıktısında "Kayıt başına hatırlatma: kapalı" ve "Günlük hatırlatma" satırları.

**TEST_SONUCLARI satırı:**

> 2.5.0-D (Bekleyen onaylar): `cd sunucu && python3 -m pytest -q -p no:cacheprovider tests --deselect tests/test_paket_manifesti.py` → 771 geçti (yeni `tests/test_v250_d.py` 29 test, tarayıcı senaryoları `tests/bekleyen_tarayici.js` 1366/390 px, açık/koyu ve `tests/bekleyen_sinir_tarayici.js` sınır üstü sayılar ve "Sonuçları yenile" sonrası sayılar); son incelemedeki üç bulgu (yenilemeden sonra eski gizli sayılar, listedeki yalnız okuyan kişiye tercih kartı, küçük görsellerin denetimi; `tests/test_v240_isletim.py` provası `bekleyen` modülünü de geri yükler) düzeltildi ve testlendi; 11 eski test dosyası ve 2 tarayıcı senaryosu bilerek yeniden yazıldı (DEGISIKLIKLER_v2.5.0-D.md).

**`_REQUIRED_APP_FILES` eklemesi** (`deploy/update-support.py`): `"bekleyen.py"`.
Yeni statik/şablon dosyaları (paket bildirimine): `app/static/bekleyen.js`, `app/static/bekleyen.css`, `app/templates/bekleyen.html`,
`app/templates/_kayit_modal.html`, `app/templates/_kayit_lightbox.html`.

**Şema bayrağı:** `core_schema_250_bekleyen` (db._ready içinde; `bekleyen.ensure_schema` göç sırasında yazar).

**Varsayılanı değişen / yeni `.env` anahtarları** (`.env.example`'a eklenmeli):

- `HATIRLATMA_KAYIT_BAZLI` — yeni, varsayılan `0` (kayıt başına 3 gün ve "N saattir" satırları kapalı; önceden her zaman açıktı).
- `HATIRLATMA_SAATI` — yeni, varsayılan `09:30` (günlük tek satır; `0` = kapalı).
- `HATIRLATMA_VARSAYILAN` — yeni, varsayılan `gunluk` (`gunluk | 2saat | gun_sonu | hic`; proje adminlerinin varsayılan tercihi).
- `GUN_SONU_ALICILAR` — anlamı değişti: liste artık **ek** alıcıdır; varsayılan alıcılar tercihi gün sonu olanlardır (süperadmin/sahip).
  Listedeki adlar görebildikleri projelerin özetini alır (onay yetkisi gerekmez); Şifre sayfasında "Hiç" seçen almaz (kart bu kişilere
  onay yetkisi olmasa da görünür).
- `BEKLEYEN_OZET_SAAT` — değer aynı (`2`), ama yalnız "2 saatte bir" seçenlere gider (önceden bütün onaycılara).
- `BEKLEYEN_OZET_YONETICI` — etkisiz (kabul edilir).
