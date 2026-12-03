# Kanıt Paneli 2.5.6 (M) — Kategori kapsamlı proje hesapları

## Ne değişti

Bir proje için (ör. **PP**) hesap açarken artık "bu kişi yalnız şu kategorileri görsün" diyebilirsiniz. Hesabı hem
**sahip** hem **süperadmin** açar ve düzenler.

- **Kullanıcılar → Yeni kullanıcı** ve satırdaki **Düzenle** panelinde her projenin altında yeni bir satır var:
  **Kategoriler: ( ) Tümü ( ) Seçili**. "Tümü" bugünkü davranıştır (varsayılan). "Seçili"yi işaretleyince o projenin
  etkin katalog kategorileri, ayrıca **Manuel kayıt** (katalogda olmayan serbest yazımlar, ör. "CD") ve **(boş)**
  (kategorisi yazılmamış kayıtlar) kutu olarak açılır. En az bir kutu işaretlenmelidir; işaretlenmezse form kaydedilmez.
  "Kategoriler" satırı yalnız **işaretli** projede görünür; projenin işaretini kaldırınca satır da gizlenir (form kısa kalır).
  Kaydederken bir hata çıkarsa Düzenle paneli açık gelir ve "Seçili" ile işaretlediğiniz kutular korunur.
- Listede projenin çipinde kapsam görünür: **"PP · Proje admini · 3 kategori"**. Çipin üzerine gelince hangi
  kategoriler olduğu yazar. Yalnız **etkin** kategoriler sayılır: biri pasife alındıysa "1 kategori (+1 pasif)", hepsi
  pasifse çip sarı çerçeveyle **"kategori yok (hepsi pasif)"** der (kişi o projede hiçbir kayıt görmez).
- Kapsam proje başınadır: kişi bir projede yalnız DDS'yi, başka bir projede her şeyi görebilir.
- Süperadmin ve sahip hiçbir zaman kapsamlı olmaz; her şeyi görmeye devam eder. Kapsam yalnız proje kullanıcılarına
  (Görüntüleyici / Düzenleyici / Proje admini / Özel) verilir. Kimin kimi düzenleyebileceği değişmedi: süperadmin proje
  kullanıcılarını, sahip herkesi düzenler.
- **Mevcut hesaplar değişmez.** Güncellemeden sonra herkes eskisi gibi bütün kategorileri görür; kapsamı siz verene kadar
  hiçbir şey değişmez. Yetki metni (`OF:oku,kt` gibi) de aynıdır; kapsam ayrı bir tabloda tutulur.

## Kapsamlı hesap neyi görür, neyi görmez

Kapsamlı kişi, kapsamı dışındaki kayıtları **hiçbir yerde** görmez; sayılarda da yoktur. Kural Kayıtlar sayfasının
kategori süzgeciyle aynıdır: bir kayıt, kategorisi nasıl yazılmış olursa olsun (ör. "DDS", " dds ", katalog kodu `dds`
olan eski bir yazım) o katalog kategorisine sayılıyorsa kapsamdadır.

| Yer | Kapsamlı kişide |
|---|---|
| Kayıtlar (tablo, kart, galeri), sekme sayıları, arama | Yalnız kapsamdaki kayıtlar; sayılar da öyle. Sayfanın üstünde tek satırlık not: "OF projesinde yalnız şu kategorileri görüyorsunuz: DDS, Manuel kayıt." Eski bir bağlantıdaki kapsam dışı kategori süzgeçte "HGST (kategori yetkiniz dışında)" diye görünür |
| Kategori süzgeci (Kayıtlar, Rapor, Çıktı) | Yalnız kapsamdaki kategoriler |
| Kayıt penceresi | Kapsam dışı kayıt "Kayıt bulunamadı" (başka projenin kaydı gibi) |
| Onayla, düzenle, sil, geri al, yorum / soru, Gyazo, inceleme kilidi, düzeltme talebi | Kapsam dışı kayıtta yapılamaz (403 / 404) |
| Düzenle → Kategori | Kayıt yalnız kapsamdaki bir kategoriye çevrilebilir. "(boş)" kapsamda değilse kategori boşaltılamaz ("— Kategori yok —" seçeneği gösterilmez; sunucu da 403 verir) |
| Toplu onay | Kapsam dışı kayıtlar atlanır, "N kayıt için yetki yok" diye sayılır |
| Bekleyen onaylar (sayfa, ana sayfa kartı, menüdeki sayı, zil satırı) | Yalnız kapsamdakiler |
| Ana sayfa (proje kartları, sayılar, son işlemler, açık sorular) | Yalnız kapsamdakiler |
| Rapor → Personel bazında kanıtlar (sayfa, Excel, CSV), ana sayfa personel kartı | Yalnız kapsamdaki kayıtlar sayılır; kapsam dışı kategori sütunu çıkmaz |
| Çıktı (Excel) | Dosyaya yalnız kapsamdaki kayıtlar yazılır |
| Ekleyen profili, Liste karşılaştırma (Excel kontrolü), Kişiler sayıları | Yalnız kapsamdaki kayıtlar |
| "Yeni değişiklik var" şeridi | Kapsam dışı kayıtlara yazılan yorumlar şeridi tetiklemez |
| Bildirimler | Kapsam dışı kayıt için yeni kanıt / yorum / soru / hatırlatma bildirimi **üretilmez**; daha önce oluşmuş olanlar da **gösterilmez**. Günlük, gün sonu ve 2 saatlik özetlerdeki sayılar kişinin kendi kapsamıyla sayılır |
| Soru yöneltme listesi | Kapsam dışı kayıtta kapsamlı kişi alıcı olarak çıkmaz |
| Düzeltme talepleri | Kişinin kendi talebi listede kalır; kayıt sonradan kapsam dışına çıktıysa kaydın ayrıntısı gösterilmez |
| Panelden kanıt ekleme | Panel kategorisi (SMS) kapsamda değilse o projeye ekleme yapılamaz |

Telegram botu ve API anahtarları ayrı sistemlerdir; bu özellikten etkilenmez.

## Pasif ya da silinen kategori

Kapsama aldığınız bir kategori sonradan **Proje / Kategoriler**'de pasife alınır ya da projeden çıkarılırsa kapsamdaki o
satır **etkisiz** olur: o kategori için hiçbir kayıt gösterilmez (panel çökmez). Düzenle panelinde bu kutu gri ve üstü
çizili "(pasif)" olarak görünür; kaldırıp kaydedebilirsiniz. Kategori yeniden etkinleşirse kapsam kendiliğinden çalışır.
Bir kişinin bir projedeki bütün kapsamı pasif kalırsa o projede hiçbir kayıt görmez.

## Nasıl verilir

**Panelden (sahip ya da süperadmin):** Yönetim → Firma → Kullanıcılar → hesabın **Düzenle**'si → projenin altındaki
**Kategoriler: Seçili** → kutuları işaretleyin → **Kaydet**. Yeni hesapta aynı satır **Yeni kullanıcı** sayfasındadır.
Kapsam değişikliği kişinin oturumunu kapatmaz; bir sonraki sayfa açılışında geçerli olur. İşlem Geçmişi'nde
"Kullanıcı güncelleme" satırında eski ve yeni kategoriler yazar.

**Sunucudan (sahip):**

```
python -m app.cli kullanici-rol pp.ayse --kategori PP=CVPS,DDS          # PP'de yalnız CVPS ve DDS
python -m app.cli kullanici-rol pp.ayse --kategori PP=CVPS,manuel,bos   # + Manuel kayıt ve (boş)
python -m app.cli kullanici-rol pp.ayse --kategori-temizle PP           # PP'de yeniden bütün kategoriler
python -m app.cli kullanici-rol pp.ayse 'PP:oku,kt' --kategori PP=DDS   # rol ve kapsam birlikte
```

Kategori adı ya da katalog kodu yazılabilir (harf büyüklüğü önemsiz). Bilinmeyen bir kategori yazılırsa hiçbir şey
değişmez ve hata verilir.

## Örnekler

1. **PP projesinde yalnız CVPS kayıtlarını onaylayacak kişi:** Yeni kullanıcı → Proje kullanıcısı → PP işaretli,
   seviye **Proje admini** → Kategoriler: **Seçili** → **CVPS** → Kaydet. Listede "PP · Proje admini · 1 kategori".
2. **Katalog dışı yazımları temizleyecek kişi:** PP → **Düzenleyici** → Kategoriler: Seçili → **Manuel kayıt** ve
   **(boş)**. Kişi yalnız "CD", "30 GÜN" gibi serbest yazımlı ve kategorisiz kayıtları görür, düzenler.
3. **İki projede farklı kapsam:** OF'de Seçili → DDS; PA'da Tümü. Kişi OF'de yalnız DDS'yi, PA'da her şeyi görür.

## Koordinatör için

- **README §5, "Üç katman (2.5.0)" paragrafının (satır 140) sonuna:** "2.5.6: proje kullanıcısına proje başına
  **kategori kapsamı** verilebilir (Kullanıcılar → Düzenle → Kategoriler: Tümü / Seçili; sahip ve süperadmin verir);
  kapsamlı kişi kapsamı dışındaki kayıtları hiçbir sayfada, sayıda, çıktıda ve bildirimde görmez
  (`DEGISIKLIKLER_v2.5.6-M.md`)."
- **FIRMA_KILAVUZU.md:** süperadmin bölümüne "Kategori kapsamı" maddesi eklendi (bu ekipte yapıldı; ayrıca işlem gerekmez).
- **SAHIP_KILAVUZU.md:** gerekmez. İsterseniz "Teslimden sonra" bölümüne tek cümle: "Bir proje kullanıcısını yalnız bazı
  kategorilerle sınırlamak için `python -m app.cli kullanici-rol <ad> --kategori PROJE=KAT1,KAT2` (panelde Kullanıcılar →
  Düzenle → Kategoriler)."
- **KURULUM §13 paragrafı:** "2.5.6 (M) güncellemesi şemaya yalnız ekleme yapar: yeni `panel_kullanici_kategori` tablosu
  (bayrak `core_schema_256_kategori`; ilk açılışta kendiliğinden oluşur). Mevcut hesaplar ve yetki metinleri değişmez;
  güncellemeden sonra herkes eskisi gibi bütün kategorileri görür. Denemek için:
  `python -m app.cli kullanici-rol <proje kullanıcısı> --kategori OF=DDS` sonra aynı komut `--kategori-temizle OF` ile geri."
- **TEST_SONUCLARI satırı:** "2.5.6 (M): tests/test_v256_kategori_kapsam.py 22 passed (Playwright senaryosu
  tests/kategori_kapsam_tarayici.js dahil); hedef küme (test_v256_kategori_kapsam, test_v240_yetki_erisim, test_v251_i,
  test_v250_a, test_v250_d, test_bekleyen_ozet_238, test_fixpass_kayitlar, test_v254_k2_bu_ay, test_sonqa_genel)
  183 passed; tam koşu (test_paket_manifesti hariç) 1126 passed, 2 deselected."
- **`_REQUIRED_APP_FILES`:** yeni uygulama modülü yok; ekleme gerekmez. Yeni test dosyaları: `tests/test_v256_kategori_kapsam.py`,
  `tests/kategori_kapsam_tarayici.js`.
- **ADMIN_KOMUTLARI.md:** "Kategori kapsamlı proje hesabı (2.5.6)" bölümü eklendi (bu ekipte yapıldı).
- **Ekip N ile birleşme:** bu ekibin CSS'i yalnız yeni denetimin sınıflarıdır (`stil.css`, `.ayrinti-yetki small` satırından
  hemen sonra 11 satır: `.kategori-hucre` (+ `[hidden]`), `.kategori-kapsami`, `.kategori-listesi`, `.kategori-pasif`,
  `.proje-cip.kapsam-uyari`). Kullanıcılar sayfasında yeni alan adları `kapsam_<KOD>`, `kategori_<KOD>`; kancalar
  `data-kategori-hucre` (işaretsiz projede `hidden`), `data-kategori-kapsami`, `data-kapsam-secim`, `data-kategori-listesi`,
  `data-kategori-kutu`; liste çipinde `data-kategori-kapsami="N"` (N: saklanan kategori sayısı, pasifler dahil).
  Kayıtlar sayfasında yeni tek satır `<p class="bilgi notr" id="kapsam-notu">` (yalnız kapsamlı hesapta; mevcut `.bilgi.notr`
  stili, yeni CSS yok). Düzeltme sonrası ekran görüntüleri (Kayıtlar notu, Kullanıcılar listesi ve Düzenle paneli; 1366 px
  açık ve 390 px koyu tema; yatay taşma yok) ekip raporuyla koordinatöre iletildi.

## Uygulama notları (geliştirici)

- Saklama: `panel_kullanici_kategori(kullanici_adi, proje, kategori)`; `kategori` katalog kodu ya da `__manuel__` /
  `__bos__`. (hesap, proje) için satır yoksa kapsam yoktur.
- İstek başında `panel.before` → `kullanicilar.kategori_kapsami_yukle` → `g.yk['kategoriler']` (saklanan değerler) ve
  `g.yk['kategori_basliklari']` (etkin başlıklar). `yetki.kategori_kapsami(yk, proje)` / `yetki.kategori_izinli(yk, proje,
  başlık)` / `yetki.kapsamli_mi(yk)`.
- Tek SQL yardımcısı: `kategori_baslik.kapsam_sql` (Harita.baslik ile aynı kural); panelde `_kapsam_kayit_sql()`.
  `_gizli_kayit_sql` bunu kendisi ekler; bu yüzden ona dayanan bütün yerler (liste, sayaçlar, kategori seçenekleri, rapor,
  ana sayfa, bildirim akışı, son işlemler, İşlem Geçmişi, zil damgası) kapsamı kendiliğinden uygular. Kayıt başına denetim
  `kayit_izin` (proje izni + `_kayit_kapsamda`).
- Çağrı yeri listesi (her biri kapsanır):
  - `_allowed()` → proje listesi; kayıt okuyan her çağıran `_gizli_kayit_sql` / `_kapsam_kayit_sql` ya da `kayit_izin`'den geçer:
    `ana` (kartlar, KPI, `bekleyen.ozet`), `_personel_ozet_hazirla` / `rapor_personel` (+ .xlsx/.csv), `_cikti_sayfasi`,
    `disa_aktar_xlsx` (`_filtre_sql`), `kayitlar` (`_filtre_sql`), `excel_kontrol` (`ek_kosul`), `excel_kontrol_indir`
    (yalnız kontrol sonucundaki kimlikler), `telegram_kayitlari` (`ek_kosul`), `bildirim_json` / `bildirimler` (`gizli`),
    `bildirimler_okundu` (yalnız okundu işareti), `denetim` (`_gizli_kayit_sql('k', sol_birlesim)`), `_scoped_counts`,
    `kategori_secenekleri` (/kategoriler.json, kapsamla süzülür), `_ekleme_projeleri`, `bekleyen.sayfa/ozet_json/_menu_sayisi/
    _kendi_tercihi`, `talep_web.talep_kategorileri`, `kilit` uçları (`_kayit_al('oku')`).
  - `_gizli_kayit_sql()` → `_scoped_categories`, `_kategori_secenekleri`, `_son_islemler`, `ana`, `_personel_ozet_filtre`,
    `_filtre_sql`, `denetim`, `_scoped_counts`, `bildirim_json`, `bildirimler` — hepsi kapsamı içerir.
  - `kayit_izin()` → `kayit_sozluk` (izin_* alanları), `kayit_json` (görsel bağlantıları), `_kayit_al` (bütün kayıt uçları:
    kt, duzenle, sil, geri-al, gyazo, gyazo-durum, yorum, gorsel, kucuk, talep, kilit, kategoriler.json), `kayitlar_toplu_kt`,
    `gyazo` görsel denetimi, `arsiv` eşleme.
  - Panel dışı: `db.bildirim_uret`, `db.mesaj_bildir`, `discussion.recipients` (+ `add`, `approval_notice`),
    `kayit_islem.kayit_tasi` (→ `bildirim_uret`), `hatirlatma` (kayıt başına satırlar ve özet sayıları),
    `talep_web._gorunur` (talepler listesi, mükerrer asıl kayıt), `talep_web._kategori_listesi`, `kisiler` sayıları,
    `user_evidence.get_profile(ek_kosul)`, `excel_check.check_source(ek_kosul)`.
  - Kapsam dışında bırakılanlar (bilerek): Telegram botu (`bot.py`), API (`api.py`, anahtarlar), `kategori_temizlik`
    (yalnız süperadmin/sahip).
