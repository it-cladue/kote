# Kanıt Paneli 2.6.2 — Kayıtlar'da "Giriş tipi" süzgeci (Lead ID ile eklenenler)

## Neden

Operatörün sorusu (birebir): "kategoriler kısmında lead id eklenenler yok, neden yok, nasıl getireceğiz görselsiz iletilen".
Ekran görüntüsü: Kayıtlar sayfasındaki **Kategori** açılır listesi (Tüm kategoriler, ARK, Proje talebi, DDS, …, SMS, cd,
Manuel kayıt, Kategori yok). Operatör Telegram'da Lead ID ile (fotoğrafsız) gönderilen kayıtları bu listeden seçip getirmek
istiyordu; böyle bir seçenek yoktu.

Neden yoktu: Lead ID bir **kategori değil, giriş tipidir**. Bot, fotoğraf yerine Lead ID yazılan kaydı
`kayitlar.giris_tipi='yazili'`, `lead_id` dolu, `link` / `gorsel_dosya` boş yazar; kaydın kategorisi kişinin seçtiği
kategoridir (DDS, ARK …). Kategori listesi kategori başlıklarını gösterir, giriş tipine göre süzme yolu yoktu. Canlıda
`giris_tipi` dağılımı panel 91, resim 7237, yazili 11; en yeni Lead ID kaydı 30 Kasım. Kayıtlar 2.5.4'ten beri varsayılan
olarak **bu ayı** gösterdiği için Aralık'ta bu 11 kayıt hiçbir listede görünmüyordu.

## Ne değişti

- **Kategori listesinin sonunda "Giriş tipi" grubu** (`<optgroup label="Giriş tipi">`, `app/templates/kayitlar.html`):
  "Lead ID ile eklenenler (görselsiz)", "Görselsiz kayıtlar (Lead ID + panel)", "Panelden eklenenler", "Görselli kayıtlar
  (fotoğraf / bağlantı)". Değerleri `giris:lead`, `giris:gorselsiz`, `giris:panel`, `giris:gorsel`. Liste
  `data-otomatik-gonder` ile seçim anında uygulanır. Proje kullanıcısında da aynı grup görünür.
- **Sunucu (`app/panel.py` `_filtre_sql`)**: `kategori` `giris:` ile başlıyorsa giriş süzgecine çevrilir ve kategori boş
  sayılır; adreste doğrudan `giris=<kod>` de çalışır (`kategori=giris:…` önceliklidir). Bilinmeyen kod sessizce yok sayılır.
  `f['giris']` döner. `kategori` ve `giris` adresten birlikte gelirse ikisi de uygulanır (VE); liste kategoriyi gösterir,
  `giris` formda gizli alanla taşınır. Liste giriş tipini gösteriyorken listeden kategori seçmek giriş tipini bırakır.
- **Süzgeç notu**: giriş tipi açıkken sonuç satırının üstünde (rapor-suzgec-notu kalıbı) "Süzgeç: Giriş tipi: Lead ID ile
  eklenenler" ve yalnız bu süzgeci kaldıran **kaldır** bağlantısı (`giris` ve `kategori=giris:…` kalkar, gerçek kategori kalır).
- **Dönem notu**: giriş tipi açıkken ve dönem "Tüm tarihler" değilken, aynı sekme ve süzgeçlerle (tarih hariç) sayılır; görünen
  toplamdan fazlaysa yeşil not: "Bu ay dışında **N** Lead ID ile eklenen kayıt var — Tümünü göster" (`id="donem-disi-giris"`;
  bağlantı `donem=hepsi`, giriş tipi ve sekme korunur). Başka dönemde "Seçili dönem dışında …". Onay bekleyen notu
  (`donem-disi-bekleyen`) giriş tipi süzgeci yokken aynen kalır; ikisi birden çıkacaksa aynı sayıyı verdikleri için yalnız giriş tipi notu gösterilir.
- **Sekme sayaçları, toplam, sayfalama, sıralama, Tablo / Kart / Galeri ve "Excel (bu görünüm)"** aynı `_filtre_sql`'i
  kullandığı için süzgeci izler. Excel "Bilgi" sayfasına "Giriş tipi" satırı eklendi. Telefon süzgeç düğmesindeki "N etkin"
  giriş tipini de sayar.
- **Tablo görünümü**: `lead_id` dolu kayıtta Üye ID hücresinde ikinci küçük satır "Lead 3983764" (`small.k-lead`; karttaki
  satir2 kalıbı). Uzun değer üç noktayla kesilir, tam değer hücrenin `title`'ında (`app/static/kayit.css`). Galeri ve Kart
  görselsiz kayıtta zaten "Görsel yok" yer tutucusunu gösteriyordu; değişmedi. Kayıt penceresi değişmedi.
- **API (`app/api.py`)**: `GET /api/v1/kayitlar?giris=lead|gorselsiz|panel|gorsel` aynı SQL'le (`panel.giris_sql`); harf duyarsız,
  baş/son boşluk kırpılır; başka değer → 400 "giris yalnız lead, gorselsiz, panel ya da gorsel olabilir (…)". `suzgec.giris`
  yazılır; diğer süzgeçlerle VE. `PERSONELLER_UYGULANMAYAN`'a `giris` eklendi (`/api/v1/personeller` uygulamaz, `uyari` söyler).
- **Belgeler**: `API_KULLANIM.md` §3.2 (parametre satırı, eşleme tablosu, curl ve PowerShell örneği), §3.8, §5; panel içi kılavuz
  `app/api_kilavuz.py` (uç satırı, 400 satırı, curl ve PowerShell örneğine "Lead ID ile (görselsiz) eklenen kayıtlar");
  `FIRMA_KILAVUZU.md` yeni "2.6.2: Kayıtlarda Giriş tipi" bölümü.

Şema, `.env`, bağımlılık ve kurulum adımı değişmez.

## Eşleme tablosu

Değerler veritabanındaki gerçek yazımlara göre doğrulandı: bot `resim` / `gyazo` / `yazili` (Lead ID), panel `panel`
(`kaynak='panel'`), eski Excel aktarımı `resim` (bağlantılı satır) / `yazili` (bağlantısız satır, `kaynak` `legacy_excel`
ya da `excel`, `lead_id` boş); `giris_tipi` NULL olabilir.

| Seçenek | `giris=` | SQL (`panel.GIRIS_SUZGEC_SQL`) |
|---|---|---|
| Lead ID ile eklenenler (görselsiz) | `lead` | `kirp(giris_tipi)='yazili' AND kirp(kaynak) NOT IN ('legacy_excel','excel')` |
| Görselsiz kayıtlar (Lead ID + panel) | `gorselsiz` | `link`, `gorsel_dosya`, `file_id`, `gorsel2`, `gorsel2_dosya` hepsi `kirp(x)=''` (Python `gorselsiz_mi` ile aynı) |
| Panelden eklenenler | `panel` | `kirp(kaynak)='panel'` |
| Görselli kayıtlar (fotoğraf / bağlantı) | `gorsel` | `NOT (` görselsiz koşulu `)` |

`kirp(x)` = `personel_ozeti.kirp_sql`: NULL → '', baştaki ve sondaki boşluk, sekme, satır sonu (`\n`, `\r`) ve NBSP kırpılır;
`gorselsiz_mi` de aynı kümeyi kırpar (`personel_ozeti.kirp`), yani pencere / Excel'deki "Görsel yok" ile `giris=gorselsiz`
birebir aynı kayıtları gösterir. `giris_tipi` ve `kaynak` karşılaştırmaları API'nin `kaynak=` süzgeci gibi harf duyarsızdır
(`COLLATE UNICODE_NOCASE`): `kaynak='Panel'` kaydı hem `kaynak=panel` hem `giris=panel` ile gelir; sonunda boşluk olan
`legacy_excel ` satırı `lead` kümesine girmez.

`gorselsiz` ∪ `gorsel` = bütün kayıtlar (NULL `giris_tipi` dahil); kapsam (proje, kategori kapsamı, onaysız gizleme) her
zamanki gibi ayrıca uygulanır.

## Sapmalar

- **`lead` eski Excel'in `yazili` satırlarını dışarıda bırakır.** İstekte `lead` = `giris_tipi='yazili'` yazıyordu; eski
  Excel aktarımı bağlantısız her satırı da `yazili` yazdığı (`app/ice_aktar.py`) ve o satırlarda Lead ID olmadığı için
  `kaynak` `legacy_excel` / `excel` olanlar hariç tutuldu. Bu satırlar `gorselsiz` seçeneğinde görünür. Canlıdaki 11 `yazili`
  kaydın kaçının eski Excel'den geldiği bu ortamdan görülemedi (yerel veritabanı boş); canlıda
  `SELECT kaynak,COUNT(*) FROM kayitlar WHERE giris_tipi='yazili' GROUP BY kaynak` ile doğrulanabilir.
- **Onay bekleyen sekmesinde iki dönem notu.** Giriş tipi açıkken "Onay bekleyen" sekmesinde onay bekleyen notu da aynı
  süzgeçle sayıldığı için iki yeşil satır çoğu zaman aynı N'yi ve aynı bağlantıyı verir ("Bu ay dışında 1 onay bekleyen kayıt
  var" + "Bu ay dışında 1 Lead ID ile eklenen kayıt var"). İstek "onay bekleyen notu aynen kalır; ikisi birden gerekiyorsa iki
  ayrı satır" dediği için böyle bırakıldı; birleştirmek ya da birini gizlemek ürün kararıdır.
- **Galeri yer tutucusu**: galeri görselsiz kayıtta zaten karttaki gibi "Görsel yok" kutusunu gösteriyordu; değişiklik
  gerekmedi (test kilitler).
- **Panel içi kılavuz örneği**: curl örneğine altıncı istek eklendiği için `tests/test_api_kilavuz_235.py`'deki yanıt sayısı
  5 → 6 yapıldı (ve `suzgec.giris == 'lead'` denetimi eklendi).
- `GIRIS_TIPI_ADLARI` (Excel'in "Giriş tipi" sütunu, pencere) değiştirilmedi: `yazili` kaydın metni eskisi gibi.

## Testler

- Yeni `tests/test_v262_giris_suzgeci.py` — 12 test: (a) dört değerin SQL eşlemesi ve `gorselsiz_mi` ile tutarlılık (NULL
  `giris_tipi`, eski Excel `yazili` / `resim`, görselsiz panel kaydı, boşluklu bağlantı, Gyazo bağlantılı kayıt, `file_id`,
  2. görsel), panelde dört küme; kırpma ve harf duyarsızlığı (`\n` ya da NBSP + sekme bağlantı görselsizdir ve
  `gorselsiz_mi` ile aynı; `kaynak='Panel'` → `panel`; `kaynak='legacy_excel '` → `lead` dışında; `giris_tipi=' Yazili'` → `lead`); (b) `kategori=giris:lead` → süzgeç, optgroup listenin sonunda, seçenek seçili, süzgeç notu ve
  kaldır; adreste `giris=lead` tek başına; kategori + giris VE (gizli alan, kaldır kategoriyi korur); `giris:` seçeneği gizli
  alandan öncelikli; geçersiz değer yok sayılır; (c) sekme sayaçları, toplam, sekme bağlantıları, "N etkin"; (d) dönem notu
  (bu ay boş, geçen ay 2 Lead ID → not ve bağlantı; bekleyen sekmesinde yalnız giriş tipi notu; "görselsiz" küçük harf; seçili dönem;
  `donem=hepsi` iken ve süzgeçsizken not yok); (e) Excel (bu görünüm) yalnız süzülenler + Bilgi satırı; (f) API dört değer,
  400, mevcut süzgeçlerle birleşim, `/personeller` uyarısı; belgeler; (g) tablo "Lead …" satırı, galeri / kart yer tutucusu;
  (h) yalnız OF yetkili proje kullanıcısı ve kategori kapsamlı hesap.
- 2.6.1 kaynağında (`git archive 44b4f14`) 12 testin 12'si düşer; dalda 12'si geçer.
- Tam koşu (dalda, `timeout 1500 python3 -m pytest -q -p no:cacheprovider tests --deselect tests/test_paket_manifesti.py`): **1403 passed**, 0 failed, 2 deselected, 13 dk 09 sn (2.6.1: 1392 + 11 yeni).
- Ekran görüntüleri (1366 ve 390 px, açık ve koyu tema: açılır liste, giris=lead ile süzülmüş tablo ve dönem notu, kart)
  depoya girmez. Tarayıcı ölçümü: dört durumda `.k-lead` Üye ID hücresinin içinde, sayfada yatay kayma yok, sayfa hatası yok.

## Koordinatör için

- **README 3. satır** (2.6.0 / 2.6.1 cümlesinden sonra): **2.6.2** Kayıtlar → Kategori listesinin sonunda **Giriş tipi**
  grubu: Lead ID ile (görselsiz) eklenenler, görselsiz kayıtlar, panelden eklenenler ve görselli kayıtlar tek tıkla süzülür;
  dönem dışında kalanlar için "Bu ay dışında N Lead ID ile eklenen kayıt var — Tümünü göster" notu, tabloda "Lead …" satırı
  ve API'de `giris=` (`DEGISIKLIKLER_v2.6.2.md`).
- **README Kayıtlar paragrafı** ("**Personel kodu araması (2.6.0).**" cümlesinden sonra): **Giriş tipi (2.6.2).** Lead ID bir
  kategori değil giriş tipidir: Kategori listesinin en altındaki **Giriş tipi** grubundan "Lead ID ile eklenenler
  (görselsiz)", "Görselsiz kayıtlar (Lead ID + panel)", "Panelden eklenenler" ya da "Görselli kayıtlar (fotoğraf /
  bağlantı)" seçilir (adreste `giris=lead|gorselsiz|panel|gorsel`); sekme sayıları, görünümler ve Excel (bu görünüm) aynı
  süzgeci izler, seçili dönem dışında kalanlar yeşil notla bildirilir. API: `/api/v1/kayitlar?giris=lead`.
- **KURULUM §13** maddesi: **2.6.2 — kurulum adımı yok, güncelleme yeterli.** Şema, `.env` ve bağımlılık değişmez; Kayıtlar'a
  "Giriş tipi" süzgeci ve API'ye `giris=` parametresi eklenir.
- **TEST_SONUCLARI satırı**: 2.6.2 Kayıtlar'da "Giriş tipi" süzgeci (7 Aralık, sürüm 2.6.2 dalında `python3 -m pytest -q tests
  --deselect tests/test_paket_manifesti.py` → **1403 passed**, 0 failed, 13 dk 09 sn; yeni `tests/test_v262_giris_suzgeci.py` 12 test, 2.6.1
  kaynağında 12'i düşer; `tests/test_api_kilavuz_235.py` curl örneği yanıt sayısı 5 → 6).
- `app/panel.py` `SURUM` 2.6.2'ye, `DOSYA_DOGRULAMA.sha256` yeni dosya (`tests/test_v262_giris_suzgeci.py`,
  `DEGISIKLIKLER_v2.6.2.md`) ve değişen dosyalarla yenilenmeli.
