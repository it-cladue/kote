# Kanıt Paneli 2.5.4 (K1) — Panelden SMS kanıtında görsel isteğe bağlı

## Ne değişti

Panelden **Kanıt ekle** (kategori SMS) formunda **Görsel bağlantısı** artık zorunlu değildir. SMS ile dönüş alınan
durumlarda çoğu zaman ekran görüntüsü olmadığı için alan isteğe bağlı yapıldı.

Kanıtı ekleyen kişi için:

- **Görsel bağlantısı** alanının yanındaki kırmızı yıldız kalktı; yerine "(isteğe bağlı)" yazıyor. Altındaki kısa not:
  "SMS kanıtında görsel isteğe bağlıdır; varsa Gyazo, Snappark veya Teamzone bağlantısını olduğu gibi yapıştırın."
  (Nottaki "SMS", ayarlardaki panel kanıt kategorisinin adıdır; kategori adı değiştirilirse not da onu yazar.)
- Zorunlu alanlar artık yalnız **Proje** ve **Personel**'dir (önceden görsel bağlantısı da zorunluydu). Başka hiçbir
  alan zorunlu yapılmadı: yalnız Personel doldurup **Kanıtı ekle**'ye basmak yeterlidir.
- Bağlantı yazılırsa denetim eskisi gibidir: `https://` ile başlamalı, yalnız izinli adresler (gyazo.com, i.gyazo.com,
  t.gyazo.com, img.snappark.net, snappark.net, teamzone.gyazo.com) ve görsel kimliği bulunmalı. Yanlış bağlantı yine
  alanın altında Türkçe hata olarak gösterilir; boş bırakmak hata değildir.
- Yalnız **2. görsel bağlantısı** doldurulup birinci alan boş bırakılırsa, o bağlantı kaydın (birinci) görseli olarak
  kaydedilir; ikinci görsel tek başına kalmaz. (Formda başka bir hata varsa bağlantı yazdığınız alanda kalır; taşıma
  yalnız kayıt eklenirken yapılır.)
- Mükerrer uyarısı sürer: bağlantı verilmişse aynı bağlantı aranır; bağlantı yoksa yalnız aynı üye ID / ana üye ID
  araması yapılır. Görselsiz iki kayıt "aynı bağlantı" sayılmaz.

## Görselsiz kayıt nasıl görünür

Veritabanında bu kayıtların `link` ve `link_turu` sütunları boştur (NULL). Telegram'dan yazılı (görselsiz) gelen eski
kayıtlar da zaten böyleydi; hepsi aynı şekilde gösterilir.

- **Kayıtlar listesi / galeri / kart:** görsel sütununda eskisi gibi **Görsel yok** yazar. "None" ya da boş bağlantı
  görünmez.
- **Kayıt penceresi:** görsel alanında "**Bu kayıtta görsel yok (panelden görselsiz eklendi)**" yazar. Altındaki not
  görsel eklemenin yolunu söyler: düzenleme yetkiniz varsa "Görsel eklemek için “Düzenle”ye basıp görsel bağlantısını
  yapıştırın."; düzenleme yetkiniz yoksa (ör. yalnız onay yetkili takım lideri) "Görsel eklemek için “Düzeltme talebi
  aç” → “Görseli değiştir / ekle” seçip bağlantıyı yazın.". **Büyüt / Yeni sekmede aç / İndir** düğme çubuğu bu kayıtta
  hiç gösterilmez (görsel eklenince geri gelir). Bilgi bölümünde "Görsel bağlantısı" satırı yoktur; **Giriş tipi**
  "Panel (görselsiz)" yazar (bağlantılı panel kaydında eskisi gibi "Panel (bağlantı)").
- **Gyazo'ya dönüştür:** görselsiz kayıtta düğme çıkmaz; yine de istek gelirse "Bu kayıtta görsel yok; dönüştürülecek bir
  görsel bulunmuyor." yanıtı verilir, iş kuyruğa yazılmaz.
- **Excel çıktısı (Dışa aktar):** "Görsel bağlantısı" ve "2. görsel bağlantısı" hücreleri boş kalır; "Giriş tipi"
  sütununda "Panel (görselsiz)" yazar.
- **Rapor (personel), Bekleyen onaylar, bildirimler, hatırlatmalar, konuşma (yorum / soru):** görselli kayıt gibi
  sayılır ve çalışır.
- **API (`/api/v1/kayitlar`, `/api/v1/kayit/<id>`):** `link` ve `link_turu` alanları yanıtta yine vardır, değerleri
  `null`'dır. `/api/v1/gorsel/<id>` bu kayıt için 404 ("Bu kaydın görseli yok ya da şu an alınamıyor.") döner.
  `API_KULLANIM.md` alan tablosuna bu not eklendi.
- **Veri aktarımı (sahip):** görsel bağlantısı / türü alanları boş gelir, görsel dosyası kopyalanmaz (hata sayılmaz).
- **İşlem geçmişi / denetim:** "Panelden kanıt ekledi" satırında görsel türü boş (null) yazılır; Denetim sayfası ve
  CSV'si sorunsuz açılır.

## Sonradan görsel eklemek

İki yol vardır:

1. **Düzenle (önerilen):** Kayıt penceresinde **Düzenle**'ye basın. Kayıtta hiç görsel yoksa formun altında
   **Görsel bağlantısı (isteğe bağlı)** alanı çıkar; bağlantıyı yapıştırıp **Kaydet**'e basın. Kural, kanıt ekleme
   formuyla aynıdır (yanlış bağlantıda kayıt değişmez, hata formda yazılır). Değişiklik işlem geçmişine "Kaydı
   düzenledi" olarak, eski (boş) ve yeni bağlantıyla yazılır. Bu alan **yalnız görselsiz kayıtta** görünür: görseli
   olan kaydın görseli Düzenle ile değiştirilemez (sunucu da reddeder). Düzenle için projede düzenleme yetkisi gerekir.
   Bu yol yalnız **panelden eklenmiş** görselsiz kayıt içindir; Telegram'dan yazılı (görselsiz) gelen eski kayıtlarda
   Düzenle formu eskisi gibidir, onlara görsel düzeltme talebiyle eklenir.
2. **Düzeltme talebi → Görseli değiştir / ekle:** Düzenleme yetkisi olmayan (ör. yalnız onay yetkili takım lideri) kişi,
   kayıt penceresinden **Düzeltme talebi aç** → **Görseli değiştir / ekle** ile bağlantıyı yazar; süperadmin
   **Uygula** deyince bağlantı kayda eklenir. Pencere bu kişiye bu yolu yer tutucunun altında yazar. Görselsiz kayda
   "2. görsel" olarak istenen bağlantı da ana görsel olarak yazılır. Talep türünün adı "Görseli değiştir" iken
   "Görseli değiştir / ekle" oldu, açıklaması "Görsel yanlış ya da hiç yok; …" olarak güncellendi.

## Değişen dosyalar

- `app/panel.py`: `_ekleme_dogrula` (bağlantı isteğe bağlı, yalnız 2. alan doluysa ve form hatasızsa birinci görsel),
  kayıt ekleme (`link`/`link_turu` NULL), denetim kaydı, `kayit_sozluk` (`gorselsiz`, `gorsel_eklenebilir` — yalnız
  panel kaydı), yeni `gorselsiz_mi` ve `giris_tipi_metni` ("Panel (görselsiz)"; pencere ve Excel), `/kayit/<id>/duzenle`
  (görselsiz panel kaydına `link`), `/kayit/<id>/gyazo` (görselsiz kayıt iletisi).
- `app/kayit_islem.py`: `gorsel_link_degistir` — ana görseli olmayan kayda "2. görsel" ana görsel olarak yazılır.
- `app/talep.py`, `app/talep_web.py`: görsel talebinin adı ("Görseli değiştir / ekle"), açıklaması ve uygulanan alan
  bilgisi.
- `app/templates/_kanit_ekle.html`, `app/templates/kayit_yeni.html`, `app/templates/_kayit_modal.html`,
  `app/static/panel.js`: form işaretleri ve kategori adını kullanan ipucu, istemci denetimi, pencere yer tutucusu
  (Düzenle ya da düzeltme talebi ipucu), görselsiz kayıtta görsel düğme çubuğunun gizlenmesi, Düzenle formunda görsel
  alanı.
- `API_KULLANIM.md`: `link` / `link_turu` null notu.
- Veritabanı şeması değişmedi; `.env` ve yeni ayar yok. Var olan kayıtlar (görselli, Telegram, eski bağlantılar)
  aynen çalışır.

## Testler

`tests/test_v254_k1_gorselsiz.py` (26 test, biri tarayıcı): bağlantısız JSON ve düz form gönderimi, yalnız Personel dolu
form, verilen bağlantının yine denetlenmesi (http, izinsiz adres, kimliksiz Gyazo), yalnız 2. alan dolu, form
işaretleri, mükerrer uyarısı (bağlantıyla / bağlantısız / aynı üye ID), kayıt penceresi JSON'u ve liste / galeri / kart
(üç yetki düzeyi; 'None' ve boş dış bağlantı yok; `/gorsel` ve `/kucuk` 404), konuşma, Bekleyen onaylar ve ana sayfa,
Excel / personel CSV-Excel / denetim CSV / API (liste, tek kayıt, görsel 404), veri aktarımı görsel planı, Gyazo
dönüştürmenin kibarca reddi, Telegram profil sayfası, düzeltme talebiyle görsel ekleme (ana ve "2. görsel"), Düzenle ile
görsel ekleme (hatalı / boş / geçerli bağlantı, görselli kayıtta ret, yetkisiz kullanıcı), yerel dosyalı eski kayıtta
Düzenle bağlantısının reddi, takım liderine düzeltme talebi yolunun gösterilmesi ve talep türü adı, "Panel (görselsiz)"
giriş tipi (pencere + Excel), Telegram yazılı kaydında Düzenle görsel alanının olmaması, hatalı formda 2. alandaki
bağlantının yerinde kalması, kategori adını kullanan form ipucu, denetim sayfası, bu belge; Playwright senaryosu
`tests/v254_k1_gorselsiz_tarayici.js` (yalnız Personel ile ekleme, pencere yer tutucusu, gizli görsel düğme çubuğu,
Düzenle ile önce hatalı sonra geçerli bağlantı, görsel eklenince düğme çubuğunun geri gelmesi, takım liderinin
penceresinde "Düzeltme talebi aç → Görseli değiştir / ekle" ipucu).
`tests/test_panel_kanit_ekle_236.py` içindeki "boş bağlantı zorunludur" beklentisi kaldırıldı;
`tests/panel_kanit_ekle_tarayici.js` boş gönderimde yalnız Personel hatası ve odağın Personel alanına gitmesini bekler.
Diğer bütün beklentiler aynen duruyor.

## Koordinatör için

- **README §6/§7 "Panelden kanıt ekleme (2.3.6)" paragrafı** — "proje, Gyazo / Snappark / Teamzone görsel bağlantısı
  (yalnız `https`, izinli adresler), personel, …" ifadesinden sonra eklenecek cümle: "2.5.4: Görsel bağlantısı isteğe
  bağlıdır; SMS kanıtı görselsiz de eklenebilir (zorunlu alanlar yalnız Proje ve Personel). Görselsiz kayıt listede
  'Görsel yok', pencerede 'Bu kayıtta görsel yok (panelden görselsiz eklendi)' olarak görünür; görsel sonradan
  **Düzenle** ile (ya da düzeltme talebi → Görseli değiştir / ekle ile) eklenir. Ayrıntı: `DEGISIKLIKLER_v2.5.4-K1.md`."
  Ayrıca README başındaki 2.3.6 özetindeki "Gyazo / Snappark / Teamzone bağlantısını yapıştırıp kanıt ekler" ifadesi
  "… bağlantısını (isteğe bağlı, 2.5.4) yapıştırıp kanıt ekler" diye güncellenebilir.
- **KURULUM §13 paragrafı** (eklenecek): "2.5.4 ile panelden **Kanıt ekle** (SMS) formunda görsel bağlantısı zorunlu
  değildir (aynı indirme + güncelleme yolu; veritabanı ve `.env` değişmez, yeni ayar yok). Kontrol: Kayıtlar → **Kanıt
  ekle**, yalnız Proje ve Personel doldurup **Kanıtı ekle**; açılan kayıt penceresinde 'Bu kayıtta görsel yok (panelden
  görselsiz eklendi)' yazmalı. **Düzenle**'ye basınca formda 'Görsel bağlantısı' alanı çıkmalı; bir Gyazo bağlantısı
  yapıştırıp Kaydet deyince bağlantı pencerede görünmeli. Excel çıktısında bu kaydın görsel hücreleri boş olmalı."
- **TEST_SONUCLARI satırı** (mevcut satırların biçiminde, en üste): "2.5.4-K1 panelden görselsiz SMS kanıtı (30 Kasım,
  K1 dalında `python3 -m pytest -q -p no:cacheprovider tests --deselect tests/test_paket_manifesti.py` → **1059 passed**,
  2 deselected, 0 failed; 2.5.3 tabanındaki 1035 teste ek: yeni `tests/test_v254_k1_gorselsiz.py` 26 test — bağlantısız
  JSON / düz form ekleme, yalnız Personel, verilen bağlantının denetimi, yalnız 2. alan → birinci görsel (hatalı formda
  alanında kalır), mükerrer uyarısı bağlantılı / bağlantısız, pencere JSON'u + liste / galeri / kart 'None'suz, konuşma,
  Bekleyen, Excel / CSV / API null, 'Panel (görselsiz)' giriş tipi, veri aktarımı, Gyazo kibar ret, profil, talep ve
  Düzenle ile görsel ekleme, takım liderine talep ipucu, Telegram yazılı kayıtta Düzenle görsel alanı yok, kategori
  adını kullanan ipucu, denetim, Playwright senaryosu; `tests/test_panel_kanit_ekle_236.py` (bir parametre kaldırıldı)
  ve `tests/panel_kanit_ekle_tarayici.js` güncellendi; hedef takım `tests/test_v254_k1_gorselsiz.py
  tests/test_panel_kanit_ekle_236.py tests/test_v240_panel.py tests/test_api_232.py tests/test_v250_b.py
  tests/test_sonqa_genel.py` → 187 passed)."
- **`_REQUIRED_APP_FILES`**: ekleme yok (yeni uygulama dosyası yok).
- **API_KULLANIM.md**: alan tablosunda `link`, `link_turu` satırına null notu eklendi (uygulandı).
- **DOSYA_DOGRULAMA.sha256 yenilenmeli**: değişen `app/panel.py`, `app/kayit_islem.py`, `app/talep.py`,
  `app/talep_web.py`, `app/static/panel.js`, `app/templates/_kanit_ekle.html`, `app/templates/kayit_yeni.html`,
  `app/templates/_kayit_modal.html`, `API_KULLANIM.md`, `tests/test_panel_kanit_ekle_236.py`,
  `tests/panel_kanit_ekle_tarayici.js`; yeni `tests/test_v254_k1_gorselsiz.py`, `tests/v254_k1_gorselsiz_tarayici.js`,
  `DEGISIKLIKLER_v2.5.4-K1.md`.
- **K2 ile birleştirme**: bu ekip `app/static/panel.js` içinde yalnız kanıt ekleme denetimi (`ekleLinkHatasi(link,false,…)`),
  `gorselPlaceholder` ve Düzenle formu (`editDirty`, `recordAction('duzenle')`, `saveEdit`) satırlarına dokundu; Kayıtlar
  dönem süzgecine dokunmadı.
