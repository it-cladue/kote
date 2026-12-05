# 2.6.0-S1 — Kayıtlar sayfası ve kayıt penceresi (rol denetimi düzeltmeleri)

Rol denetiminde doğrulanan 14 kusur (S1-01 … S1-14) ve Kayıtlar'a devredilen iki madde düzeltildi. Veritabanı şeması
değişmedi, yeni bağımlılık yok, mevcut veri olduğu gibi çalışır.

## Ne görünüyordu → ne oldu

**S1-01 (yüksek) — Düzenle'de personel kodu silinebiliyordu.** Kodu silip Kaydet'e basınca "Kaydedildi." çıkıyor, kayıt
personelsiz kalıyordu (Rapor'da "(boş)" satırı, Bekleyen'de "— · Üye …"). → Dolu personel kodu artık boşaltılamaz:
sunucu "Personel kodu boş bırakılamaz." (400) der, kayıt değişmez; pencere formu da isteği göndermeden aynı uyarıyı
gösterir, alan zorunlu işaretlidir. Düzeltme talebinin "Uygula"sı da aynı kuralı çalıştırır. Kodu zaten boş olan eski
kayıtlar düzenlenmeye devam eder; kodu değiştirmek serbesttir.

**S1-02 — Pencerede Tab ile dışarı çıkılabiliyordu.** Yaklaşık 11. Tab'da odak sayfaya, oradan arkadaki menüye geçiyordu.
Kök neden: odak tuzağının "son öğe" hesabı `<summary>` başlıklarını (Konuşma, Düzeltme talepleri) saymıyor, kapalı
`<details>` içindeki görünmez düğmeleri ise sayıyordu. → İkisi de düzeltildi; ayrıca odak bir şekilde pencere dışına
çıkmışsa Tab onu pencerenin ilk öğesine döndürür. Kanıt ekle penceresi de aynı düzeltmeden yararlanır.

**S1-03 — 390 px'te "Hepsi" sekmesi ekran dışındaydı; ekleyen adı kelime ortasından bölünüyordu.** → Telefonda
"Onay bekleyen" sekmesi kısa adla "Bekleyen" yazar, sekme dolguları daralır; dört sekme tek satırda ekrana sığar
(kaydırma gerekmez). "+N" ve "gösterilmez" notları alt satıra geçer. "Zeynep Uzunsoyadlıoğlu" gibi adlar kelime
sınırından bölünür.

**S1-04 — "+6 görüntüleyebildiğiniz projelerde" notu her sekmede çıkıyordu** ve "Hepsi 15 +6" toplam 21 gibi okunuyordu.
→ Not yalnız Onay bekleyen sekmesinde çıkar ve ne olduğunu söyler: "+6 onay bekleyen daha: GA (yalnız görüntüleme)".

**S1-05 — Onay yetkisi olmayana "onaylayın, soru sorun" yazıyordu.** Ana sayfa ve Kayıtlar başlığı, pencerenin kısayol
ipucu ("O onayla · U geri al · S soru · Del sil") ve "Taslak … korunur" notu bu düğmeler yokken de görünüyordu.
→ Metinler yetkiye bağlandı: Görüntüleyici/Düzenleyici "Burada kayıtları kontrol edin ve takip edin." görür; kısayol
ipucu ve "?" yardımı yalnız kaydın izin verdiği eylemleri sayar; yorum formu yoksa taslak notu yoktur.

**S1-06 — Koyu temada seçili "Tümü" çipi kartla aynı renkteydi** (#111827 / #131b2b, 1,03:1). → Koyu temada açık zemin,
koyu yazı; kartla ve yazıyla kontrast yeterli.

**S1-07 — Kategori sütununda üç biçim vardı** (düz metin, mavi çip yalnız panelden eklenenlerde, sarı "Manuel kayıt").
→ Katalog kategorisi kaynağı ne olursa olsun aynı mavi çip; Manuel kayıt sarı çip olarak ayrılır ve aynı yükseklikte
(24 px). Pencere başlığındaki kategori de aynı kuralla. İnceleme sonrası: galeri kartının meta satırında da katalog
kategorisi aynı çip (önceden düz "SMS" yazıyordu); "Kategori yok" satırı çipli satırlarla aynı yükseklikte.

**S1-08 — Kategorisi boş kayıt "—", "Kategori yok", "(boş)" diye üç adla görünüyordu.** → Kayıtlar (tablo, kart,
galeri), kayıt penceresi ve (inceleme sonrası) Kayıtlar'ın Kategori süzgecindeki seçenek Bekleyen onaylar gibi
"Kategori yok" yazar ("Kategori yok (kategorisi olmayanlar)"). Süzgeç değeri (`__bos__`) ve Rapor/Excel/API'deki "(boş)"
grup adı değişmedi; Rapor ekranındaki görünen ad S2'ye devredildi (bkz. Koordinatör için).

**S1-09 — Kart görünümünde "Bekliyor / ⏱ / Detay" satırı kartlarda farklı yükseklikteydi.** → Eylem satırı kartın
dibine yaslanır; aynı sıradaki kartlarda aynı hizada (1366 px'te sapma 0 px).

**S1-10 — Açık temada galerideki "Görsel yok" kutusu koyu lacivertti.** → Kart görünümüyle aynı açık gri zemin ve okunur
yazı; "Görsel açılamadı" ve "Gyazo linki açılmıyor" kutuları da. Koyu temada görünüm aynı kaldı.

**S1-11 — Toplu onay, pencerede Sil ve Geri al tarayıcının confirm()/prompt() kutusunu açıyordu.** → Bekleyen onaylar'daki
gibi sayfa içi onay çubuğu: "Evet, onayla / Vazgeç", "Evet, sil" (isteğe bağlı silme nedeni alanıyla), "Evet, geri al".
Esc ve Vazgeç işlemi iptal eder, pencere açık kalır. İnceleme sonrası: çubuk artık ekranın altında sabit durmaz, akışa
girer — pencerede eylem düğmelerinin hemen altında (telefonda yapışkan eylem çubuğunun içinde), sayfada toplu işlem çubuğunun
altında. 390 px'te "Onayı kaldır / Seçimi bırak" düğmelerini, bilgisayarda Büyüt çubuğunu ve Konuşma bölümünü örtmez.

**S1-12 — Görsel alanı.** Görsel bağlantısı iki kez yazıyordu; görsel yokken Büyüt/İndir çubuğu duruyordu; görselin
altında büyük boş alan kalıyordu. → Bağlantı yalnız "Link: … Kopyala" satırında; gösterilecek görsel yoksa (ya da tek
görsel yüklenemezse) araç çubuğu gizlenir; bilgisayarda görsel sütunu pencere boyunca uzanır, kaydırma yalnız bilgi
sütunundadır (görsel ve çubuk hep görünür). İnceleme sonrası: çubuk gizlenince kapsayıcısı da gizlenir; görsel alanının dibinde boş koyu
kutu (1366'da 24×17, 390'da 20×13 px) kalmaz. Görsel gerçekten yüklenince çubuğun geri geldiği de ayrıca ölçülür.

**S1-13 — 390 px'te satır seçim kutuları 16 px, "Sayfadakileri seç" 24 px'ti.** → Hepsi 24 px.

**S1-14 — "Yönetim → Katalog" yazıyordu, menüde ise "Proje / Kategoriler" var.** → Kategori ipucu ve 403/400 metni
"Yönetim → Proje / Kategoriler" der.

**Devir — dönem satırı (390 px).** "· inceleme bekliyor" tek başına alt satıra düşüp bağlamsız kalıyordu. → Sayının
yanına taşındı ve bölünmez: "16 kayıt inceleme bekliyor · Dönem: …".

**Devir — yeni kayıtta "eski Gyazo".** Panelden yeni eklenen kayıtta görsel alanı "Görsel yok (eski Gyazo linki
açılamadı)" diyordu. → "Görsel yok (Gyazo linki açılmıyor)" (Takım P'nin "Link açılmıyor" diliyle aynı); küçük resim
etiketindeki "Eski Gyazo bağlantısı" ipucu da düzeltildi.

## Koordinatör için

- README / KURULUM için hazır cümle: "2.6.0-S1: Kayıtlar sayfası ve kayıt penceresi — personel kodu Düzenle'de
  boşaltılamaz; pencerede klavye odağı dışarı kaçmaz; telefonda durum sekmeleri ekrana sığar; Sil, Geri al ve toplu onay
  sayfa içi onay çubuğuyla sorulur; kategori sütunu tek çip biçiminde, kategorisiz kayıt 'Kategori yok'; metinler
  kullanıcının yetkisine göre."
- TEST_SONUCLARI satırı: "2.6.0-S1 — tam koşu (test_paket_manifesti hariç): taban a473231 1267 passed / 0 failed;
  S1 dalı 1277 passed / 0 failed (test_setup_fail2ban_sahte_dizin yük altında bir kez düştü, tek başına geçti).
  Yeni: test_v260_s1_islev.py 9, test_v260_s1_gorunum.py 1 (tarayıcı, 59 ölçüm; tabanda 38'i düşüyordu).
  İnceleme düzeltmeleri sonrası: 1279 passed / 0 failed (test_v260_s1_islev.py 11 test, tarayıcı 77 ölçüm)."
- Dokunulan dosyalar: `app/kayit_islem.py`, `app/static/panel.js` (2.6.0-S1 işaretli blok + işaretli satırlar),
  `app/static/kayit.css` (sonda "2.6.0-S1" bloğu), `app/templates/kayitlar.html`, `app/templates/_kayit_modal.html`,
  `app/templates/ana.html` (yalnız giriş cümlesi). stil.css, base.html, panel.py, Yönetim sayfaları değişmedi.
- Yeni testler: `tests/test_v260_s1_islev.py` (9 test), `tests/test_v260_s1_gorunum.py` + `tests/v260_s1_tarayici.js`
  (tarayıcı; 59 ölçüm, 1366 ve 390 px, açık ve koyu tema).
- Güncellenen mevcut testler (aynı amaçla):
  - `test_v240_panel.py`, `test_v254_k2_bu_ay.py`, `v240_panel_tarayici.js`: S1-04 not metni "+N görüntüleyebildiğiniz
    projelerde" → "+N onay bekleyen daha: PA (yalnız görüntüleme)"; `test_v240_panel.py` kısayol ipucu artık
    `data-kisayol` parçalı (metin aynı); `v240_panel_tarayici.js` Delete ile silme onayını prompt() yerine sayfa içi
    çubukta (#kp-onay) arar ve Esc ile vazgeçer (S1-11).
  - `test_v251_h.py`: pencere alanı `k.kategori_gosterim||k.kategori||KATEGORI_YOK` (S1-08).
  - `test_fixpass_kayitlar.py`: 400 metninde "Katalog" yerine "Proje / Kategoriler" (S1-14).
  - `test_personel_ozet_234.py`, `test_kategori_temizlik_235.py`: sonuç sayısı artık `<span class="sonuc-sayi">` içinde
    (dönem satırı devri); düzenli ifade buna izin verir.
  - `v254_k1_gorselsiz_tarayici.js`: görsel eklenince araç çubuğu ya da (görsel yüklenemezse) "Linki yeni sekmede aç"
    yer tutucusu beklenir (S1-12: açılmayan görselde Büyüt/İndir gösterilmez; testte ağ yok).
- İnceleme sonrası düzeltmeler (aynı dal, ikinci commit): S1-07 galeri çipi, S1-08 Kayıtlar süzgeç seçeneği, S1-11 onay
  çubuğu akışta, S1-12 boş araç kutusu. Yeni ölçümler `v260_s1_tarayici.js`'te (18 ölçüm eklendi, toplam 77; düzeltmeden önce eklenenlerin 12'si
  düşüyordu), yeni pytest `test_v260_s1_islev.py`'de 2 test. `test_personel_kartlari_235.py` boş kategori seçeneği metni
  "(boş) — kategorisi olmayanlar" → "Kategori yok (kategorisi olmayanlar)" olarak güncellendi (aynı amaç: seçenek seçili görünür).
  `v254_k1_gorselsiz_tarayici.js`'in gevşetilen iddiası yerine `v260_s1_tarayici.js` yerel, yüklenebilen görselde
  Büyüt/Yeni sekmede aç/İndir çubuğunun görünür olduğunu doğrular.
- S2'ye devir (Rapor): boş kategori Rapor tablosunda ve Rapor'un kategori süzgeç seçeneğinde hâlâ "(boş)" görünüyor; Kayıtlar,
  Bekleyen ve pencere "Kategori yok" diyor. Önerilen: yalnız görünen etiketi "Kategori yok" yapın (ör. `kategori_baslik`'a
  `BOS_GORUNEN = 'Kategori yok'` sabiti); `BOS`/`BOS_DEGER`, Excel/API değerleri ve süzgeç anahtarı veri sözleşmesi olarak kalsın.
  Bu dal `kategori_baslik.py`'ye dokunmadı (S2 ile çakışmasın).
- Commit trailer'ı: oturumun atıf hatırlatmasındaki Co-Authored-By satırı kullanıldı; görev metnindeki satırdan farklı.
  Birleştirirken karara göre düzeltin.
- Kapsam dışı bırakılanlar: S1-08'de "(boş)" adı Rapor, Excel, API, kategori kapsamı ve süzgeç değeri olarak kalır
  (veri sözleşmesi; Rapor S2'nin alanı). S1-11'de Gyazo dönüştürme onayı (Takım Q'nun confirm()'i) ve "mükerrer kayıt"
  sorusu (Kanıt ekle) değiştirilmedi; bulgu yalnız toplu onay / Sil / Geri al'ı kapsıyordu. Pencerede yerel kutu açan
  diğer yollar da kaldı: kaydedilmemiş düzenleme uyarısı ve "Kilidi kaldır" onayı. Bunlar eşzamanlı akışın ortasında
  (kapatma/gezinme, kilit isteği) sorulduğu için sayfaIciOnay()'e (Promise) taşımak akışı yeniden yazmayı gerektirir; sonraki
  sürüm için not edildi.
