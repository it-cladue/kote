# Kanıt Paneli 2.5.1 (H) — "Manuel kayıt" başlığı

İstek: "BTAGSZ (293), btagsz (6), BTAGSIZ (5) · 30GÜN (78), 30 GÜN (6) · SMS KANIT (2), SMS (2) · DDST, DDT ayrı işle; sessiz ve
telesekreter diye ayrımdı onlar. Farklı olanlar dursun, veritabanından değişme, sadece ana başlıklar kalsın; o farklı olanları
kategoriler içinde 'Manuel kayıt' başlığında tut."

## Ne değişti (operatörün gördüğü)

Panel artık kategorileri **başlık** olarak gösterir. Başlıklar katalogdaki kategorilerdir (bugün ARK, DDS, DDT, HGST, PRCST, LPST,
CVPS, btagsz, 30gün, S.ARK, SMS) ve bunlara ek olarak tek bir başlık: **Manuel kayıt**.

| Kayıttaki yazım | Panelde görünen başlık | Neden |
|---|---|---|
| `BTAGSZ`, `btagsz`, ` btagsz ` | **btagsz** | Katalog adıyla aynı (büyük/küçük harf ve baş/son boşluk fark etmez) |
| `30GÜN`, `30gün` | **30gün** | Katalog adıyla aynı |
| `SMS` | **SMS** | Katalog adıyla aynı |
| `DDS` | **DDS** (sessiz) | Katalog adı |
| `DDT` | **DDT** (telesekreter) | Katalog adı — DDS ile **birleştirilmez** |
| `CVPSZ`, `SARK`, `30GN` | **CVPS**, **S.ARK**, **30gün** | Kategorinin katalog **kodu** (cvpsz, sark, 30gn) yazılmış |
| `BTAGSIZ`, `30 GÜN`, `SMS KANIT`, `DDST`, `CD`, `DD`, `HGS`, `PRC`, `TLSKRT`, `MEVCUT ÜYE` … | **Manuel kayıt** | Katalogda böyle bir ad ya da kod yok |
| boş | **(boş)** | Eskisi gibi |

Kaydın kendi `kategori_code` alanı bir katalog koduysa (ör. katalogda adı sonradan değişen kategori), yazım farklı olsa da o
kategorinin başlığı kullanılır. Pasif yapılmış katalog kategorileri de kendi adlarıyla başlık sayılır.

Nerede:

- **Kayıtlar:** Kategori süzgecinde yalnız başlıklar var: katalog kategorileri, **Manuel kayıt** ve **(boş)**. Ham yazımlar (CD,
  DDST …) artık ayrı seçenek değil. Satırda manuel kayıtlar `Manuel kayıt · CD` biçiminde görünür (ham yazım küçük ve soluk);
  katalog kayıtlarında katalog adı görünür, kayıttaki yazım fareyle üstüne gelince çıkar. Arama kutusu ham yazımda aramaya devam
  eder (ör. "DDST" yazınca DDST kayıtları gelir). Kayıt penceresinde Düzenle → Kaydet'ten sonra da satır başlıkla kalır.
- **Kayıt penceresi:** "Kategori: Manuel kayıt (kayıttaki yazım: CD)". Katalog adından farklı yazılmış kayıtta da
  "btagsz (kayıttaki yazım: BTAGSZ)" görünür.
- **Excel (bu görünüm) ve Çıktı sayfası:** "Kategori" sütunu kayıttaki yazımla **aynen** kalır; en sona yeni bir sütun eklendi:
  **Kategori başlığı** (kategorisiz kayıtlarda panelin süzgeç adı gibi "(boş)" yazar). Mevcut sütunların adı ve sırası değişmedi; firma tabloları etkilenmez. Çıktı sayfasındaki kategori seçimi
  de başlıkları sunar.
- **Rapor (personel bazında kanıtlar), ana sayfa kartı ve Durumlar:** katalogda olmayan bütün yazımlar tek **Manuel kayıt**
  sütununda / kutusunda toplanır; sütun başlığının üstüne gelince hangi yazımların bu sütunda olduğu görünür. Rapor Excel'i ve
  CSV'si aynı sütunları verir. Durumlar'da "Manuel kayıt" sütunu, "(boş)" gibi kişiler arası sütun karşılaştırmasına katılmaz
  (eski serbest yazımlar için "ortalamanın altında" demek yanıltıcı olurdu); kişinin toplamında sayılır.
- **Bekleyen onaylar:** kategori süzgeci başlıkları Kayıtlar'la aynı sırada sunar (katalog sırası, en sonda Manuel kayıt);
  manuel satırda başlığın yanında ham yazım küçük yazıyla görünür (`Manuel kayıt · DDST`, telefonda da). Adres ve kayıtlı
  süzgeç Kayıtlar / Rapor ile aynı işareti kullanır: `/bekleyen?kategori=__manuel__`. Bu tarayıcıda önceden kayıtlı eski bir
  seçim (ör. `BTAGSZ`) harf duyarsız olarak `btagsz`'ye eşlenir. Sayfaya
  sığmayan kayıtların sayıları da başlığa göre tutulur, çipler gerçek toplamı göstermeye devam eder.
- **Kategori temizliği** (2.3.5) aynen çalışır; sayfanın başına bir cümle eklendi: katalogda olmayan yazımlar panelde zaten
  Manuel kayıt başlığında gösterilir, birleştirmek isteğe bağlıdır. Satırdaki **Kayıtlarda gör** bağlantısı artık
  `kategori_yazim=` süzgeciyle açılır: başlığa çevrilmez, yalnız o yazım grubunu (baş/son boşluk ve harf farkı hariç) gösterir; açılan
  liste satırdaki **Toplam** ile aynıdır (ör. DDS grubu kodu `dds` olan "Eski Sessiz" kaydını almaz). Kayıtlar sayfasında
  "Kategori temizliğinden gelen süzgeç: Kayıttaki yazım: DDS" notu ve "kaldır" bağlantısı görünür.
- **API:** `/api/v1/kayitlar`, `/api/v1/kayit/<id>` ve `/api/v1/degisiklikler` yanıtlarında yeni alan `kategori_basligi`
  (kategorisizse `null`). `/api/v1/personel-ozet` sütunları da başlıklarla döner (`Manuel kayıt` sütunu dahil).
  `/api/v1/kayitlar`'a yeni süzgeç `kategori_basligi=` (katalog adı/kodu, `__manuel__`, `__bos__`): personel-ozet'teki bir
  sütunun kayıtları bununla çekilir, sayılar birebir tutar. Eski `kategori=` süzgeci değişmedi (ham yazıma eşit olanlar); bu
  yüzden `kategori=DDS` ile personel-ozet'in DDS sütunu farklı sayı verebilir — fark API_KULLANIM.md'de yazılı.
  `/api/v1/kayit/<id>` ETag'i artık başlığı da içerir: katalogda kategori adı değişince önbellekteki eski `kategori_basligi`
  304 ile korunmaz, yeni yanıt gelir.
- **Veri aktarımı:** `kayitlar.csv` ve `kayitlar.jsonl` dosyalarının **son** sütunu `kategori_basligi`. SQL dökümüne (`kp_kayitlar`)
  bilerek eklenmedi: döküm mevcut tabloyu yeniden kurmaz, eski bir paketle kurulmuş hedef veritabanına yeni sütunlu artımlı paket
  yüklenirken hata verirdi.
- **Telegram botu:** değişmedi (bot zaten yalnız katalog kategorilerini sunar).

## Veritabanında neden hiçbir şey değişmedi

İstenen buydu: "farklı olanlar dursun, veritabanından değişme". Başlık her sayfa açılışında katalogdan hesaplanır; kayıtlardaki
`kategori` ve `kategori_code` yazılmaz, `surum` ve `guncelleme` değişmez, yeni tablo ya da sütun yoktur. Katalogda bir kategori
eklenir, adı değişir ya da kod eklenirse başlıklar bir sonraki sayfa açılışında kendiliğinden uyar. Kalıcı birleştirme isteyen
yine Kategori temizliği sayfasını kullanabilir (yedek alarak; geri alma yalnız yedekten).

Eski bağlantılar çalışır: adreste katalogda olmayan bir yazım varsa (ör. eski bir yer imindeki
`/kayitlar?kategori=DDST`) liste eskisi gibi tam o yazımı gösterir; süzgeç kutusunda "DDST (kayıttaki yazım · Manuel
kayıt)" yazar.

## Kendi verinizle doğrulama

1. **Kayıtlar → Durum: Hepsi → Kategori: Manuel kayıt.** CD, DD, DDST, BTAGSIZ, "30 GÜN", "SMS KANIT" … kayıtları gelir; her
   satırda `Manuel kayıt · <yazım>` görünür. Sayıyı not edin.
2. Aynı sayfada **Kategori: btagsz** seçin: BTAGSZ ve btagsz kayıtları birlikte gelir (ör. 293 + 6), BTAGSIZ gelmez (Manuel kayıt).
   **30gün** seçin: 30GÜN kayıtları gelir, "30 GÜN" (boşluklu) gelmez.
3. **DDS** ve **DDT** ayrı ayrı seçin: sessiz ve telesekreter kayıtları ayrı listelenir. DDST kaydı ikisinde de yoktur.
4. Arama kutusuna `DDST` yazın: yalnız DDST yazılmış kayıtlar gelir (arama ham yazımda).
5. Bir CD kaydını açın: "Kategori: Manuel kayıt (kayıttaki yazım: CD)".
6. **Excel (bu görünüm)** indirin: "Kategori" sütunu eskisi gibi CD, DDST … yazar; en sağdaki **Kategori başlığı** sütununda
   "Manuel kayıt" yazar. Diğer sütunlar ve sırası eskisiyle aynıdır.
7. **Rapor → Tümü:** tabloda CD/DD/DDST gibi ayrı sütunlar yok, tek **Manuel kayıt** sütunu var; o sütundaki sayı 1. adımdaki
   (silinmemiş) sayıyla aynıdır; sayıya tıklayınca aynı liste açılır.
8. **Yönetim → Kategori temizliği:** gruplar eskisi gibi ham yazımlarla listelenir; hiçbir şey uygulanmadıkça veritabanı değişmez.
   Bir grubun **Kayıtlarda gör** bağlantısını açın: Kayıtlar'daki sayı o satırın Toplam'ıyla aynıdır.
9. **Bekleyen onaylar → Kategori: Manuel kayıt:** her satırda `Manuel kayıt · <yazım>` görünür.

## Düzenle listesi

"Sadece ana başlıklar kalsın" kayıt penceresindeki **Düzenle** formunu da kapsar. Önceden kategori listesi katalog adlarının yanında
kayıtlarda geçen bütün yazımları (CD, "30 GÜN", BTAGSIZ, DDST …) sunuyordu; oradan bir kayda yeni bir manuel yazım verilebiliyordu.

- Liste artık yalnız kaydın projesinin **etkin katalog kategorilerini** katalog sırasıyla sunar (Yönetim → Katalog'da o projeye
  bağlı olanlar). Başka kayıtlardaki ham yazımlar listede yoktur.
- Tek istisna düzenlenen kaydın **kendi yazımıdır**: katalog adıyla birebir aynı değilse listenin sonunda ve seçili gelir, ör.
  "CD (kayıttaki yazım — Manuel kayıt)" ya da "BTAGSZ (kayıttaki yazım — btagsz)". Neden: kategoriye dokunmadan yalnız açıklamayı
  ya da personel kodunu düzeltip **Kaydet**'e basmak kayıttaki metni değiştirmemeli. Bu seçenek seçili kalırsa kategori
  veritabanına hiç yazılmaz; metin (baş/son boşluklar dahil) aynen kalır, kayıt yalnız değişen alanlar için güncellenir.
- Katalogdan bir kategori seçilirse eskisi gibi ad + kod + mod birlikte yazılır. Kategoriyi boşaltmak ("— Kategori yok —")
  serbesttir.
- Sunucu da aynı kuralı uygular: katalogda olmayan ve kaydın kendi yazımı olmayan bir kategori gönderilirse (ör. eski bir sekmeden
  ya da elle) kayıt değişmez ve **"Kategori katalogdan seçilmeli."** iletisi döner (yönetici için 400; düzenleme yetkili proje
  kullanıcısı için eskisi gibi 403). Aynı ileti düzeltme talebinin **Uygula**'sında (kategori türü) ve **Projeye taşı**'da
  hedef kategori katalogda değilse de görünür. Talep formları ve Projeye taşı zaten yalnız hedef projenin etkin katalog
  kategorilerini sunuyordu; değişmedi.
- `/kategoriler.json` geriye uyumludur: `kategoriler` alanı hâlâ ad listesidir (artık yalnız katalog adları); yeni alan
  `secenekler` her seçenek için `deger`, `ad`, `katalog`, `kayittaki`, `secili`, `baslik` verir. Kaydın kendi yazımı yalnız
  `?kayit=<id>` ile ve kaydı görme yetkisi varsa döner.
- Değişmeyenler: Kayıtlar / Rapor süzgeçleri (eski bağlantılardaki ham yazımlar çalışır), Kategori temizliği, panelden kanıt
  ekleme (SMS), API (yalnız okuma), Telegram botu (yalnız katalog kategorileri). Veritabanında değişiklik yok.

Doğrulama: bir CD kaydını açın → **Düzenle** → Kategori listesinde katalog adları ve en sonda seçili "CD (kayıttaki yazım — Manuel
kayıt)" görünür; DDST, BTAGSIZ gibi başka yazımlar yoktur. Yalnız açıklamayı değiştirip kaydedin: satır yine `Manuel kayıt · CD`
gösterir.

## Koordinatör için

- **README** (§6 "Proje, kategori ve sorular" sonuna bir cümle): "2.5.1'den itibaren katalogda olmayan kategori yazımları (CD,
  DDST, BTAGSIZ, '30 GÜN' …) panelde tek **Manuel kayıt** başlığında gösterilir; kayıttaki yazım değişmez, Excel'de ek
  'Kategori başlığı' sütunu vardır (ayrıntı: DEGISIKLIKLER_v2.5.1-H.md)."
- **KURULUM §13** (2.5.1 paragrafı): "2.5.1 (H): Kategori başlıkları — veritabanında değişiklik yok, geçiş adımı yok. Güncellemeden
  sonra Kayıtlar → Kategori süzgecinde 'Manuel kayıt' seçeneğini ve Excel'in son sütunu 'Kategori başlığı'nı kontrol edin."
- **TEST_SONUCLARI** satırı: "2.5.1-H: tests/test_v251_h.py (22 test; Playwright 1366/390 px: Kayıtlar süzgeci, manuel satır,
  düzenleme sonrası satır, Rapor sütunu, Bekleyen onaylar; ekran görüntüleri p251-H). Başlık davranışına göre güncellenen eski
  testler: test_personel_ozet_234, test_personel_kartlari_235, test_kategori_temizlik_235, test_v250_d (+ bekleyen_sinir_tarayici.js),
  test_v250_e (JSONL sütunları; kayıt ETag'ine başlık özeti eklendi), test_fixpass_kayitlar, test_bildirim_231 ve test_guvenlik_web (Excel 29 → 30 sütun). Tam koşu
  (`tests --deselect tests/test_paket_manifesti.py`): 909 passed, 0 failed, 2 deselected."
- **DOSYA_DOGRULAMA.sha256 yenilenmeli:** test_paket_manifesti yeni dosyalar (DEGISIKLIKLER_v2.5.1-H.md, app/kategori_baslik.py,
  tests/kategori_baslik_tarayici.js, tests/test_v251_h.py) manifestte olmadığı için düşer; bu yüzden koşuda hariç tutuldu.
- **Bilinen sınır (API önbelleği):** `/api/v1/kayit/<id>` ETag'i başlığı içerir (katalog adı değişince yenilenir). Liste
  uçlarında (`/kayitlar`, `/degisiklikler`) ETag yoktur, her istek güncel başlığı verir.
- **Düzenle listesi (2.5.1-H2, yapıldı):** önceki açık soru ("sadece ana başlıklar kalsın" Düzenle listesini de kapsıyor mu?)
  kapsıyor olarak uygulandı: liste yalnız projenin katalog kategorileri + kaydın kendi yazımı; katalog dışı başka yazım 400
  "Kategori katalogdan seçilmeli." (ayrıntı yukarıda "Düzenle listesi"). Takım G birleştirildikten sonra yapıldı; inceleme kilidi
  davranışı değişmedi. tests/test_v251_h.py'ye 8 test eklendi (toplam 30); kategori_baslik_tarayici.js'e Düzenle listesi adımı
  (ekran görüntüsü duzenle-kategori-listesi-1366). Güncellenen eski testler: test_inceleme_231 (`/kategoriler.json` artık gizli
  kaydın ham yazımını değil yalnız katalog adlarını verir; kaydın kendi yazımı `?kayit=` ile, yetki denetimiyle) ve
  test_fixpass_kayitlar (panel.js isteğine `&kayit=` eklendi). TEST_SONUCLARI satırına eklenecek: "2.5.1-H2: Düzenle kategori
  listesi yalnız katalog — tests/test_v251_h.py 30 test; tam koşu (`tests --deselect tests/test_paket_manifesti.py`): 955 passed, 0 failed, 2 deselected."
- **deploy/update-support.py `_REQUIRED_APP_FILES`:** `"kategori_baslik.py"` eklenmeli.
- Yeni ayar anahtarı yok; şema değişikliği yok; yeni Python bağımlılığı yok.
