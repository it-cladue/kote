# 2.6.0-S3 — Yönetim sayfaları: Kullanıcılar, Proje / Kategoriler, Düzeltme talepleri, Kişiler, Telegram ekleyen profili

Rol denetiminde doğrulanan 15 kusur (S3-01 … S3-15) düzeltildi. Şema değişikliği yok, yeni bağımlılık yok; mevcut veri olduğu
gibi çalışır. Kayıtlardaki kategori metni değişmez (yalnız gösterim ve süzgeç başlığa göre).

## Ne görünüyordu → ne oldu

### Orta önem
- **S3-04 Kişi düzenle: `?m=` iletisi.** Kaydetmeden sonra ileti adres çubuğunda (`/kisiler/<id>?m=…`) taşınıyor ve sayfa onu
  panelin yeşil iletisi gibi basıyordu; herkes istediği metni panelin kendi iletisi gibi gösteren bir bağlantı hazırlayabiliyordu,
  sayfa yenilenince "Kaydedildi" yeniden çıkıyordu. → İleti oturumda, yalnız o kişiye bağlı ve tek seferlik saklanıyor; adreste
  `?m=` yok, adresteki `m` yok sayılıyor. Yenileyince ya da başka kişinin sayfasında ileti çıkmıyor.
- **S3-03 Telegram ekleyen profili → "Kişi ayarları".** Botla hiç konuşmamış (kişi kaydı olmayan) ekleyende düğme görünüyor,
  tıklanınca 404 veriyordu. → Kayıtlı olmayan ekleyende düğme yerine "Henüz bot ile konuşmadı; kişi ayarı yok." yazıyor.
- **S3-01 Düzeltme talepleri: menü ve boş durum.** Talep açan proje kullanıcısının menüden taleplerine ulaşma yolu yoktu;
  görüntüleyiciye açamayacağı "Düzeltme talebi aç" düğmesi anlatılıyordu. → Talep açabilen (onay, düzenleme ya da silme
  yetkili) ya da daha önce talep açmış proje kullanıcısının üst menüsünde **Taleplerim** var. Görüntüleyiciye "Talep açma
  yetkiniz yok … proje admininize bildirin" deniyor. Süperadmin / sahip için Yönetim menüsündeki bağlantı aynı.
- **S3-02 Telegram ekleyen profili: kategori özeti ve süzgeç.** Özet tablo ham yazıma göre gruplanıyordu ("DDS", "dds",
  "Eski Sessiz" ayrı satırlar); kategori süzgeci serbest metin kutusuydu. → Tablo, satırlar ve süzgeç Kayıtlar ve Rapor'la aynı
  başlıkları kullanıyor (katalog adı, katalog dışı yazımlar "Manuel kayıt", boş "(boş)"); ham yazım satırda ikinci bilgi olarak
  küçük yazılıyor. Süzgeç bir seçim kutusu; eski bağlantıdaki ham yazım (ör. `?kategori=cd`) yine çalışıyor ve seçimde görünüyor.
- **S3-05 Kullanıcılar: kilitli hesap.** 2099'a kadar süren kilit "Kilitli: 12:00 kadar" görünüyor, etiket yeşil "Aktif"
  kalıyordu; kilidi açmanın yolu yalnız ipucunda yazıyordu. → Etiket uyarı renkli **Kilitli**; kilit bugün bitmiyorsa tarih de
  yazılıyor ("Kilitli: 01.01.2099 12:00 kadar"). Düzenle → İşlemler'de **Kilidi aç** var (denetime "kilit_ac"; açık oturumlar
  düşmez). Süperadmin / sahip hesabının kilidini yalnız sahip açar.

### Düşük önem
- **S3-06 Kullanıcılar: Rol sütunu, 2FA notu, sıralama.** Yalnız onay yetkili hesap Rol sütununda "Proje admini", projesiz hesap
  "Görüntüleyici" görünüyordu; "Zorunlu değil" etiketinin altında "hesap ayarı: zorunlu değil" aynı bilgiyi tekrar ediyordu;
  liste kullanıcı adına göre sıralıydı. → Rol sütunu Projeler sütunundaki grup adıyla aynı kaynaktan (en güçlü seviye: "Onay",
  "Proje admini", "Düzenleyici" …), projesiz hesapta "Proje yetkisi yok". 2FA hücresinde tek etiket: "Zorunlu değil · hesap
  ayarı" (2FA kurulu hesapta not eskisi gibi). Liste rol (sahip, süperadmin, proje kullanıcıları) ve görünen ada göre sıralı.
  Üst menüdeki rol etiketi değişmedi.
- **S3-07 Kullanıcılar → Düzenle → İşlemler.** 40 px seçim kutusu 30 px düğmeyle yan yanaydı; işaretsiz projenin seviye seçimi
  etkin görünüyordu. → Seçim kutusu düğmeyle aynı yükseklikte (telefonda ikisi de 40 px); işaretsiz projenin seviye seçimi ve
  "Ayrıntılı yetkiler" soluk.
- **S3-08 Kullanıcılar: son sahibin kendi formu.** Tek sahip kendi formunda başka rol seçebiliyor, sunucu ancak kaydederken
  reddediyordu; sürüm alanı olmayan istekte "başka bir admin değiştirdi" deniyordu. → Tek etkin sahipte öteki rol seçenekleri
  kapalı ve "Son sahip hesabı: rolü değiştirilemez…" notu var. Sürüm alanı olmayan istekte "Hesap sürümü formda yok; sayfayı
  yenileyip yeniden deneyin."
- **S3-09 Kullanıcılar: süperadminler arası 2FA.** Sayfa "Süperadmin ve sahip hesaplarını yalnız sahip düzenler" diyordu ama
  süperadmin başka bir süperadminin 2FA'sını sıfırlayıp cihazlarını iptal edebiliyor (2.5.1 I kararı). → Davranış değişmedi;
  metin istisnayı söylüyor. (Karar değişecekse sahip versin.)
- **S3-10 Proje / Kategoriler.** Ekleme iki kez vardı (başlıkta "Yeni proje / Yeni kategori" düğmeleri ve aşağıdaki açılır
  kutular); SMS satırındaki "yalnız panelden eklenir" notu hizasızdı; "normal adminlere" eski terimdi; kayıt sayısı yalnız
  kategori satırlarındaydı. → Başlıktaki iki düğme kaldırıldı (açılır kutular kaldı); not ayrı satırda, adla aynı hizada;
  "proje kullanıcılarına"; proje satırlarında da silinmemiş kayıt sayısı.
- **S3-11 Proje / Kategoriler: soru kutusu başlığı.** "HAZIR SORU: UYE_İD" → "Hazır soru: Üye ID" (hazır sorunun adı, büyük harfe
  çevrilmeden).
- **S3-12 Proje / Kategoriler: sunucu hata metinleri.** Bozuk soru listesinde Python istisna metni ("Expecting property name…"),
  bozuk sürümde "invalid literal…", İngilizce/teknik sözcükler ("Revision", "projects", "Custom", "Select", "Text") ve "Proje
  etiketi" basılıyordu. → Türkçe, alan adıyla aynı iletiler ("Görünen ad zorunludur.", "Sorular okunamadı; sayfayı yenileyip
  yeniden deneyin.", "2. soru: seçenekli soruya en az bir seçenek yazın." …).
- **S3-13 Düzeltme talepleri: Uygula / Reddet.** Gönder düğmeleri 740 px tam genişlikteydi. → Düğmeler içeriği kadar geniş.
- **S3-14 Telegram ekleyen profili: üst bölüm.** Aynı kişi için iki ayar girişi vardı ("Kişi ayarları" ve "Profil ayarları");
  "Beklenen ana proje" etiketi, proje çipi ve açıklama birbirine yapışıktı. → Tek ayar girişi ("Kişi ayarları"); beklenen ana
  projenin elle ataması özet kartında küçük bir form ("Elle ata"); etiket, çip ve açıklama arasında boşluk.
- **S3-15 Kişi düzenle: proje admini.** Salt-okunur kartın başlığı "Gönderimi durdur"du ama düğme yoktu, ayrı "Günlük sınır"
  kartı ızgarada boşluk bırakıyordu. → Proje admininde tek kart: **Gönderim durumu** (durum etiketi + günlük sınır + "süperadmin
  değiştirir"). Süperadmin / sahipte değişiklik yok.

## İnceleme sonrası düzeltmeler
- **S3-07 kontrastı:** işaretsiz projenin seviye seçimi ve "Ayrıntılı yetkiler" özeti artık `opacity: .5` ile değil `--soluk`
  rengiyle soluk. Görünen kontrast açık temada ~3,2:1 idi; şimdi iki temada da ≥ 4,5:1. Tarayıcı ölçümü (opacity dahil
  karıştırılmış renk) eklendi: soluk seçim işaretli satırdakinden belirgin soluk ve ≥ 4,5:1.
- **Metin cilası:** Kullanıcılar başlık metni "… yalnız sahip düzenler. Tek istisna: telefon kaybında süperadmin …";
  Proje / Kategoriler notu "Yeni proje, proje kullanıcılarına otomatik açılmaz; …".
- **Taleplerim menüsü:** `taleplerim_menu()` sonucu istek başına bir kez hesaplanıyor (`g._taleplerim_menu`); yetki taraması ve
  `SELECT 1 FROM talepler` her çağrıda yinelenmiyor.
- **Gece yarısı kararsızlığı:** `tests/test_qa_web.py` kilit notu iddiası, kilit ertesi güne düşünce yazılan tarihli biçime de
  (`Kilitli: GG.AA.YYYY SS:DD kadar`) izin veriyor; 23:45-00:00 arası koşuda düşmüyor (aynı amaç).
- "Sonra" ekran görüntüleri yeniden alındı (aynı tohum, aynı adlar).

## Testler
- Yeni: `tests/test_v260_s3_yonetim.py` (27 davranış testi), `tests/test_v260_s3_tarayici.py` + `tests/v260_s3_tarayici.js`
  (1366 açık / 390 koyu; ölçümler: yükseklik, genişlik, hizalama, boşluk, kontrast ≥ 4,5, yatay taşma, konsol hatası).
  Her ikisi de tabanda düşüyor (taban çıktısı koordinatör notunda).

## Koordinatör için
- **README / KURULUM için hazır cümle:** "2.6.0-S3: Yönetim sayfaları düzeltmeleri — Kişi düzenle iletisi artık adreste
  taşınmıyor, talep açan proje kullanıcılarına 'Taleplerim' menüsü, Telegram profili kategori başlıklarıyla, Kullanıcılar'da
  'Kilitli' etiketi ve 'Kilidi aç', Proje / Kategoriler'de Türkçe hata iletileri. Şema ve kurulum adımı değişmedi."
- **TEST_SONUCLARI satırı:** "2.6.0-S3: tam koşu 1226 passed, 0 failed, 2 skipped (inceleme sonrası; yük altında düşen test_setup_fail2ban_sahte_dizin tek başına geçti; taban 1bd7dd3: 1198 passed, 0 failed);
  yeni testler tabanda 24 failed / 2 passed (geçen ikisi bilerek korunan davranış: bugün biten kilitte yalnız saat, zaten Türkçe
  olan soru sayısı iletisi), tarayıcı ölçümü tabanda 1366 açıkta 22, 390 koyuda 20 bozukluk, dalda 0."
- **Dokunulan dosyalar:** `app/kisiler.py`, `app/user_evidence.py`, `app/talep_web.py`, `app/panel.py` (yonetim_kullanicilar:
  kilit_ac, sürüm alanı denetimi, sıralama, son_sahip; katalog_yonetim: sürüm/JSON hataları, proje kayıt sayıları;
  HESAP_SURUMU_YOK_MESAJI), `app/yetki.py` (yeni `liste_rol_etiketi`; `rol_etiketi` aynı), `app/katalog.py` (iletiler),
  `app/static/katalog.js`, `app/static/stil.css` (sonda `2.6.0-S3` bloğu), şablonlar: `base.html` (Taleplerim satırı, işaretli),
  `talepler.html`, `telegram_kayitlari.html`, `kisi_duzenle.html`, `kullanicilar.html`, `_kullanici_form.html` (`rol_secimi`
  isteğe bağlı `son_sahip` parametresi), `katalog.html`.
- **Güncellenen mevcut testler (aynı amaçla):**
  - `tests/test_v251_i.py`: yalnız onay yetkili hesabın Rol etiketi "Proje admini" yerine "Onay" (S3-06); "hesap ayarı: zorunlu
    değil" notu yerine "Zorunlu değil · hesap ayarı" etiketi (S3-06).
  - `tests/test_v250_a.py`: sahip adayı listesinde `lider · Onay` (S3-06; başlıktaki `rol_etiketi` iddiaları değişmedi).
  - `tests/test_v242_iki_adim_hesap.py` (iki iddia) ve `tests/iki_adim_tarayici.js`: aynı 2FA etiketi değişikliği (S3-06).
  - `tests/v257_esit_satirlar_tarayici.js`: 2099 kilidinin notu "Kilitli: 01.01.2099 12:00 kadar" (S3-05). Satır yüksekliği
    ölçümleri değişmedi ve geçiyor.
  - `tests/test_qa_web.py` (inceleme sonrası): kilit notu iddiası tarihli biçime de izin veriyor (gece yarısı kararsızlığı).
- **Atlanan bulgu:** yok. Not: S3-09'da davranış (süperadminin başka süperadminin 2FA'sını sıfırlaması) bilerek değiştirilmedi;
  yalnız metin düzeltildi. Karar değişirse `panel.py` iki_adim_sifirla/iki_adim_cihazlar dalına `yonetim_denetimi` eklenir.
- S3-06'da üst menüdeki rol etiketi (`rol_etiketi`: onay yetkili = "Proje admini") bilerek değişmedi; yalnız Kullanıcılar listesi
  seviye adını kullanıyor.
