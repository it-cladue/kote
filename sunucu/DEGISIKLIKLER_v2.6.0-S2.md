# 2.6.0-S2 — Ana sayfa, Bekleyen onaylar, Rapor, Çıktı, Bildirimler, Liste karşılaştırma, İşlem Geçmişi

Rol denetiminde doğrulanan 13 kusur (S2-01 … S2-13) ve S2-09'dan ayrılan "Çıktı'nın varsayılan dönemi" maddesi düzeltildi.
Şema değişikliği yok, yeni bağımlılık yok; mevcut veri olduğu gibi çalışır. Adreslerdeki kodlar (ör. `bant=bugun`) aynı kaldı.

## Ne görünüyordu → ne oldu

### Orta önem
- **S2-01 Bildirimler: "Okundu işaretle" / "Tümünü okundu işaretle".** Sunucu güncelleniyor, tost çıkıyordu ama "N okunmamış"
  sayısı, satırlardaki "Yeni" rozeti ve zil sayacı sayfa yenilenene kadar eski kalıyordu. → Okundu işaretlenen satırın "Yeni"
  rozeti ve düğmesi kalkıyor, "N okunmamış" bir azalıyor (tümünde 0 oluyor) ve zil hemen yeniden yoklanıyor. Ters yön de:
  Bildirimler sayfası açıkken zildeki "Okundu" ya da "Tümünü okundu işaretle" kullanılırsa sayfadaki sayı, "Yeni" rozetleri ve
  "Okundu işaretle" düğmeleri de güncelleniyor (eskiden zil 0'a iniyor, sayfa "4 okunmamış" demeye devam ediyordu).
- **S2-02 Bekleyen onaylar, 390 px.** "1–2 gün" ve en yeni bant çipleri ekranın dışında kalıyor, yana kaydırılabildiği belli
  değildi; "Projeye göre geciken" tablosunun son sütunu kesiliyordu. → Çipler alt satıra sarılıyor. Telefonda geciken tablosu
  karta dönüşüyor: proje üstte, dört sayı yan yana, onay yetkilileri altta tam genişlikte; yatay taşma yok.
- **S2-04 "Bugün" üç ayrı anlamda.** Bekleyen bandında "Bugün" son 24 saat demekti (dünkü kayıt "Bugün"de görünüyordu); ana
  sayfadaki "Bugün eklenen / onaylanan" sunucunun saat dilimine göre sayıyordu. → Bandın adı **Son 24 saat** (sayfa, ana sayfa
  kartı, Kayıtlar'daki "Bekleme süresi" süzgeci, Çıktı bilgisi). Ana sayfa sayıları Kişiler sayfasıyla aynı kaynaktan, İstanbul
  gece yarısından (`kisi_kisit.gun_baslangici`) sayılıyor; kutuların bağlantıları da İstanbul tarihini taşıyor. Kişiler sayfası
  zaten bu kaynağı kullanıyordu, değişmedi.
- **S2-03 Geciken özetinde "Proje adminleri".** Onay hakkı olan herkes (Onay seviyesindekiler ve 2099'a kadar kilitli hesap
  dahil) kullanıcı adıyla listeleniyor, bekleyeni 0 olan projeler de satır olarak çıkıyordu. → Sütunun adı **Onay yetkilileri**;
  kilidi süren hesap yok, görünen ad yazılıyor. Bekleyeni olmayan projeler satır değil, tablonun altında tek satırlık notta
  ("Bekleyen kaydı olmayan projeler: …").
- **S2-05 İşlem Geçmişi, 390 px.** Tablo karta dönüşmüyordu; işlem kodları harf harf bölünüyor, Hedef kesiliyor, Ayrıntı
  görünmüyordu. → 640 px altında her satır bir kart; her hücre kendi başlığını gösteriyor, Hedef ve Ayrıntı tam genişlikte,
  işlem kodu tek satır. Projesi olmayan satırlarda (Giriş, Excel çıktısı, hesap işlemleri) boş "PROJE" başlığı gösterilmiyor.
- **S2-06 İşlem Geçmişi ayrıntısı ve CSV.** Ham değerler görünüyordu: `kategoriler: {} → {'OF': ['__manuel__','cvpsz','dds']}`,
  `iki adim zorunlu: 0`, `Rol: GA: oku, gorsel, duzenle`, `Yeni: csv:5`. → "Kategori kapsamı: yok (bütün kategoriler) → OF:
  Manuel kayıt, CVPS, DDS", "İki adımlı doğrulama zorunlu: Evet → Hayır", "Rol: GA: Düzenleyici" (seviye adıyla; süperadmin /
  sahip eskisi gibi), "Rapor dosyası: CSV · 5 kişi", "İşlem Geçmişi dosyası: CSV · 12 satır", Excel çıktısı için "Excel
  dosyası: 12 kayıt" (eskiden "Önceki / yeni" altında ham "12"). Hesap ekleme / 2FA güncelleme satırında aynı bilgi iki terimle
  ("2FA zorunluluğu: zorunlu değil" + "İki adımlı doğrulama zorunlu: Hayır") yazılıyordu: açıklama tek terimle ("İki adımlı
  doğrulama zorunluluğu: zorunlu değil") gösteriliyor, tekrar eden satır yok (veritabanındaki kayıt değişmedi). Ham değer "Ham"
  altında duruyor; CSV'nin Ayrıntı sütunu da aynı metni yazıyor.
- **S2-07 Liste karşılaştırma: eşleştirmesiz "Karşılaştır".** "Sütun eşleştirmesi eksik" hatası sayfanın üstündeki 1. bölümde
  çıkıyordu. → Eşleştirme hataları (eksik sütun, alan seçilmedi, anahtar alan yok, başlık bulunamadı) 3. bölümde "Kapsam ve
  eşleştirme" başlığının altında gösteriliyor ve sayfa açılınca oraya kayıyor. Dosya hataları 1. bölümde kaldı.

### Düşük önem
- **S2-08 Bildirimler ve zil metinleri.** Aynı eylem "Tümünü okundu say" ve "Tümünü okundu işaretle" diye iki adla geçiyordu;
  başlık "Yeni kanıt", gövde "Yeni kanıt eklendi" idi; "Kaydı aç" ile "Okundu işaretle" farklı stildeydi; zilde iki "Ses"
  vardı. → Her yerde **Tümünü okundu işaretle** (tost: "Bildirimler okundu işaretlendi."); başlığı tekrar eden gövde
  gösterilmiyor (sayfa, zil, açılır kart); iki düğme aynı (ikincil) stilde; alttaki tür satırının başlığı **Hangi
  bildirimlerde:** (üstteki "Ses" anahtarı hepsini açıp kapatır).
- **S2-09 Çıktı formu.** "Ekleyen kişi" yer tutucusu kesikti, iki satırlık "Arama (…)" etiketi girdiyi aşağı itiyordu, proje
  çipi Kayıtlar'dakinden farklıydı. → Etiket yalnız "Arama", açıklaması alanın altında (girdiler aynı hizada); "Ekleyen kişi"
  iki sütun genişliğinde, yer tutucu "Telegram adı veya ID"; proje çipleri Kayıtlar'daki gibi renk noktalı ve süzgeç çipi
  yüksekliğinde.
- **S2-10 Rapor tablosu ve oran rozeti.** Hiç kaydı olmayan kategoriler de sütun oluyordu (hepsi 0, son sütun "(b" diye kesik);
  "%0 onaylı" rozeti yeşildi. → Tabloda toplamı 0 olan sütun yok (kategori süzgeci seçiliyse o sütun kalır; Excel ve CSV
  dosyaları bütün sütunları yazmaya devam ediyor). Rozet eşiğe göre: %80 ve üzeri yeşil, %50–79 sarı, altı kırmızı (iki temada
  kontrast ≥ 4,5).
- **S2-11 Ana sayfa "Bana yöneltilmiş açık soru".** Soru alamayan Görüntüleyici / Düzenleyici'ye de gösteriliyordu (hep 0);
  390 px'te tek başına yarım genişlikte kalıyordu. → Kart yalnız soru alabilen (en az bir projede onay yetkili) hesapta ya da
  açık sorusu kalmış hesapta; telefonda tek kalan son KPI kartı tam genişlikte.
- **S2-12 CSV başlığı.** `/denetim.csv` ve `/rapor/personel.csv` "text/csv; charset=utf-8; charset=utf-8" dönüyordu. → Tek
  charset.
- **S2-13 Liste karşılaştırma dosya seçicisi.** Tarayıcının biçimsiz "Choose File" düğmesiydi. → Panel düğmesiyle aynı stil;
  kutu "Dosyayı yükle" düğmesiyle aynı yükseklikte (yalnız bu sayfa).

### Devredilen madde
- **Çıktı (/disa-aktar) varsayılan dönemi.** Form son 30 günle açılıyordu; Kayıtlar ve Rapor "Bu ay" ile açılıyor. → Çıktı da
  **Bu ay** (ayın 1'i → bugün) ile açılıyor ve hızlı seçimde "Bu ay" Kayıtlar'daki gibi vurgulu (mavi kenarlık ve yazı,
  kalın; eskiden seçili sınıfı alıyor ama biçimi yalnız Kayıtlar'da tanımlı olduğu için komşularından ayırt edilmiyordu). Başka sayfadan koşullarla gelen form ve tarih
  verilmeyen doğrudan `.xlsx` isteği (tüm tarihler) değişmedi.

## Testler
- Yeni: `tests/test_v260_s2_davranis.py` (12 davranış testi), `tests/test_v260_s2_tarayici.py` + `tests/v260_s2_tarayici.js`
  (1366 açık, 1366 koyu, 390 açık; ölçümler: taşma, hizalama, yükseklik, kontrast ≥ 4,5, kaydırma, konsol hatası). İkisi de
  tabanda düşüyor.
- İnceleme sonrası: `tests/test_v260_s2_duzeltme.py` (2 davranış testi: Excel çıktısı ayrıntısı, 2FA tek terim / tek satır)
  ve tarayıcı betiğine eklenen ölçümler (390 koyu, `onayci2`: zilden tek "Okundu" ve "Tümünü okundu işaretle" sonrası
  Bildirimler sayfası; Çıktı'da seçili "Bu ay"ın komşusundan ayrı biçimi; İşlem Geçmişi kartında içi boş başlık yok; rapor
  son sütun başlığı kesilmez). İnceleme öncesi kodda 2/2 davranış testi ve 6 tarayıcı ölçümü düşüyor, sonra geçiyor.
- "Sonra" ekran görüntüleri inceleme düzeltmelerinden sonra aynı tohumla yeniden alındı (zilden okundu yolu için yeni
  `390-dark-onayci2-02b-bildirimler-zilden.png`).

## Koordinatör için
- **README / KURULUM için hazır cümle:** "2.6.0-S2: ana sayfa, Bekleyen onaylar, Rapor, Çıktı, Bildirimler, Liste karşılaştırma ve
  İşlem Geçmişi düzeltmeleri — bildirim sayaçları anında güncellenir, en yeni bekleme bandının adı 'Son 24 saat', geciken
  özetinde 'Onay yetkilileri', İşlem Geçmişi okunur ve telefonda kart, Çıktı formu 'Bu ay' ile açılır. Şema ve kurulum adımı
  değişmedi."
- **TEST_SONUCLARI satırı:** "2.6.0-S2: tam koşu 1317 passed, 1 failed (yetki_erisim_tarayici.js'deki eski rol metni; aynı amaçla
  güncellendi, tek başına geçti → 1318 passed, 0 failed), 2 deselected; taban 2e0854e: 1304 passed, 1 failed
  (test_setup_fail2ban_sahte_dizin yük altında; tek başına geçti → 0 gerçek hata). Yeni davranış testleri tabanda 12/12 düşüyor;
  tarayıcı ölçümü tabanda 1366 açık / 1366 koyu / 390 açıkta toplam 55 bozukluk, dalda 0. İnceleme düzeltmelerinden sonra tam
  koşu: 1320 passed, 0 failed, 2 skipped (ortama bağlı atlamalar)."
- **Dokunulan dosyalar:** `app/panel.py` (ana: KPI gün başlangıcı ve `soru_alabilir`; `_denetim_ayrinti` / `_denetim_deger` /
  `DENETIM_ALAN_ADLARI` eki, `_denetim_rol`, `_denetim_kapsam`, `DENETIM_CIKTI_ADLARI`; iki CSV mimetype; rapor sıfır sütunları;
  `_cikti_secimi` varsayılanı; `excel_kontrol` `hata_alan`; hepsi `# 2.6.0-S2` yorumlu), `app/bekleyen.py` (bant adı,
  `proje_adminleri`), `app/excel_check.py` (`ExcelCheckError.alan`), `app/static/panel.js` (`2.6.0-S2` bloğu + zil/kart satırlarında
  küçük değişiklikler), `app/static/bekleyen.js` (bant adı), `app/static/bekleyen.css` ve `app/static/stil.css` (sonda
  `2.6.0 (S2)` blokları), şablonlar: `ana.html` (KPI satırları), `base.html` (zil düğmesi metni), `bekleyen.html`,
  `bildirimler.html`, `denetim.html`, `disa_aktar.html`, `excel_check.html`, `_personel_ozet.html` (oran rozeti).
- **Güncellenen mevcut testler (aynı amaçla):**
  - `tests/test_genel_v22.py`: zil düğmesi metni "Tümünü okundu işaretle" (S2-08).
  - `tests/test_v240_yetki_erisim.py`: rol ayrıntısı "Rol: OF: Görüntüleyici → OF: Onay" (S2-06; okunur biçim amacı aynı).
  - `tests/yetki_erisim_tarayici.js`: aynı nedenle "Rol: OF: Görüntüleyici → Süperadmin" (S2-06).
  - `tests/test_v254_k2_bu_ay.py` ve `tests/test_cikti_v222.py`: Çıktı formunun "Bu ay" ile açıldığı iddiası eklendi (devir).
- **Atlanan bulgu:** yok. İnceleme notlarından değişiklik gerektirmeyenler: açık tema yeşil oran rozeti kuralı
  (`:root:not([data-theme="dark"])`) olduğu gibi kaldı, çünkü stil.css'te koyu değişkenler yalnız `data-theme="dark"` ile
  geliyor; öznitelik yoksa sayfa zaten açık temadadır ve kural doğru renktir. `tests/test_v240_yetki_erisim.py` ve
  `tests/yetki_erisim_tarayici.js`'deki tek satırlık rol metni değişikliği S4'ün listesindeki dosyalarda: S2 ile S4
  birleştirilirken bu iki satır yeni biçimde ('OF: Görüntüleyici → OF: Onay' / '→ Süperadmin') korunmalı.
