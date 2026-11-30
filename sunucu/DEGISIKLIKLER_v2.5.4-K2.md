# Kanıt Paneli 2.5.4 (K2) — Kayıtlar varsayılan olarak "Bu ay", sıra yeniden eskiye

## Ne değişti

- **Kayıtlar sayfası açılınca bu ayı gösterir.** Menüden **Kayıtlar**'a girildiğinde liste, ana sayfadaki personel kartı
  gibi, içinde bulunulan ayın kayıtlarıyla (ayın 1'inden bugüne) açılır. "Bu ay" bugünle biter: Excel'den yüklenmiş,
  tarihi ayın ilerleyen bir gününe yazılmış kayıt varsa o gün gelene kadar yalnız **Tümü** ile görünür (bot ve panel
  kayıtları her zaman o anın tarihini aldığı için bu durum yalnız içe aktarılan kayıtlarda olur). Takvim sunucunun saatinden alınır; sunucu
  İstanbul saatindedir (Docker'da `TZ=Europe/Istanbul`), bilgisayarın ya da telefonun saati önemli değildir. Ay gece
  yarısı İstanbul saatiyle döner: 1 Aralık 00:30'da "Bu ay" artık aralık ayıdır.
- **Hangi dönemin gösterildiği hep görünür.** Kayıt sayısının yanında bir dönem çipi vardır:
  **Dönem: Bu ay · 1–30 Kasım [Tümü]**. Telefonda süzgeç paneli kapalıyken de görünür. **Tümü**'ne basınca aynı sekme ve
  süzgeçlerle bütün tarihler açılır; o durumda çipte **Tüm tarihler [Yalnız bu ay]** yazar.
- **Gelişmiş filtrelerde "Hızlı" düğmeleri:** Bugün, Bu hafta, Geçen hafta, Bu ay, Geçen ay ve yeni **Tüm tarihler**.
  Etkin dönemin düğmesi işaretli görünür; iki dönem aynı günleri kapsasa da (pazartesi "Bugün" ile "Bu hafta", ayın 1'inde
  "Bugün" ile "Bu ay") yalnız basılan düğme işaretlenir ve çipte onun adı yazar. Dönem seçimi tarihlerin yanında adrese de
  yazılır (`donem=bu_hafta`). Başlangıç / Bitiş tarihi yazılırsa o aralık geçerlidir (çipte "Özel aralık ·
  2 Ekim – 3 Kasım"); iki tarih kutusu da silinip **Uygula**'ya basılırsa tüm tarihler açılır. Tarihler varsayılan ayda
  kutulara yazılmaz; kutular yalnız sizin seçtiğiniz aralığı gösterir.
- **Arama tüm tarihlerde yapılır.** Ana sayfadaki büyük arama kutusundan ya da Kayıtlar'daki **Ara** kutusundan bir üye ID,
  personel kodu vb. arandığında eski kayıtlar da bulunur (çipte "Tüm tarihler (arama)"). Aramayla birlikte açıkça bir
  dönem seçilirse (ör. **Yalnız bu ay**) arama o dönemle sınırlanır.
- **Sıra artık her sekmede "En yeni önce".** "Onay bekleyen" sekmesi de dahil; sıralama kutusunda **En yeni önce
  (varsayılan)** yazar. **En eski önce** seçmek eskisi gibi çalışır. **Bekleyen onaylar** sayfası (en uzun bekleyen önce,
  süre bantları) değişmedi.
- **Sekme sayıları dönemi sayar.** "Onay bekleyen 12 · Onaylı 40 · Silinen 1 · Hepsi 53" bu ayın sayılarıdır; **Tümü**
  seçilince tüm zamanın sayıları görünür.
- **Ay dışında bekleyen kayıt unutulmaz.** "Onay bekleyen" sekmesinde, dönem yüzünden görünmeyen onay bekleyen kayıt
  varsa sekmelerin altında bir not çıkar: *"Bu ay dışında 7 onay bekleyen kayıt var — Tümünü göster"*. Bağlantı tüm
  tarihlerin onay bekleyenlerini açar. Başka bir dönem seçiliyse not "Seçili dönem dışında …" der. Böyle kayıt yoksa not
  çıkmaz.
- **"Süzgeçler (N etkin)" ve Temizle.** Varsayılan dönem (bu ay) etkin süzgeç sayılmaz; başka bir dönem, tüm tarihler ya
  da tarih aralığı bir süzgeç sayılır. Tarih kutularına yazılan (ya da Hızlı düğmeyle doldurulan) tarihler bu aya eşit
  olsa da süzgeç sayılır. **Temizle** varsayılana (bu ay) döner.
- **Boş liste dönemi söyler.** Ayın ilk günlerinde liste boşsa "Bu filtrede kayıt bulunamadı." yazısının yanında
  *"Bu dönemde (Bu ay · 1 Aralık) kayıt yok — Tüm tarihleri göster"* çıkar (tablo, kart ve galeri görünümlerinde).
- **Tarih ölçütü "Onay zamanı".** Adreste dönem ya da tarih yokken (varsayılan ay) bu ölçüt yalnız **Onaylı** sekmesinde
  uygulanır: bu ay onaylananlar görünür ve süzgeç sayılır. **Onay bekleyen**, **Silinen** ve **Hepsi** sekmeleri bu ayı
  eklenme tarihine göre gösterir (onay bekleyen kaydın onay zamanı yoktur; sekme boşalmaz) ve çipte "(eklenme tarihine
  göre)" yazar. Tarih ya da dönem seçildiğinde eskisi gibi tüm sekmelerde onay zamanına göre süzülür (yalnız onaylılar);
  o durumda "Bu ay dışında N onay bekleyen" notu çıkmaz, çünkü kayıtları gizleyen dönem değil ölçüttür.
- **Excel (bu görünüm)** listede ne görünüyorsa onu indirir: dönem de dahil. Dosya adında tarihler yazar
  (ör. `kanit-kayitlari-hepsi-2026-11-01_2026-11-30.xlsx`), "Bilgi" sayfasında "Tarih aralığı: Bu ay: 01.11.2026 –
  30.11.2026" görünür. **Çıktı** sayfası (`/disa-aktar`, varsayılan son 30 gün) değişmedi.

## Bağlantılar nereye gider

Bir sayı gösteren bağlantı, tıklanınca aynı sayıda kaydı açar:

- **Ana sayfa proje kartları** (Bekleyen / Onaylı / Silinen sayıları ve "Proje kayıtlarını incele") ve **Tüm kayıtlar**
  düğmesi tüm zamanı sayar; tüm tarihleri açar. **Onay bekleyenleri aç** düğmesi de tüm tarihlerin onay bekleyenlerini açar.
- **Bugün eklenen** bugünü, **Bugün onaylanan** bugün onaylananları (tarih ölçütü: onay zamanı) açar.
- **Personel bazında kanıtlar** kartı ve **Rapor** sayfası kendi dönemini (ör. Bu ay, Geçen ay, Özel) tarihleriyle taşır;
  kartta "Tümü" seçiliyse Kayıtlar da tüm tarihlerle açılır.
- **Bildirimler**: bir kayda ait bildirim (yeni kanıt, soru, yanıt, yorum, onay) kaydın penceresini açar; kayıt bu ayın
  dışında olsa da pencere açılır (liste bu ayı gösterir, pencere kaydı ayrıca getirir). "N gündür onay bekleyen" özetleri
  tüm tarihlerin onay bekleyenlerini açar. Gün sonu / günlük özetler eskisi gibi **Bekleyen onaylar** sayfasına gider.
- **Bekleyen onaylar** sayfasındaki "Hepsini Kayıtlar'da aç", **Bot** sayfasındaki proje istatistikleri ve **Kategori
  temizliği**'ndeki "Kayıtlarda gör" tüm tarihleri açar.
- İşlem geçmişi, Arşiv, Düzeltme talepleri, Excel kontrol ve ekleyen profilindeki "Kayıt #…" bağlantıları kaydın
  penceresini açar (değişmedi). Menüdeki **Kayıtlar** bağlantısı varsayılanı (bu ay) kullanır.
- Eski yer imleri ve bağlantılar çalışır: tarih içeren bağlantılar o tarihleri, tarihsiz eski bağlantılar bu ayı açar;
  tüm tarihler için adrese `donem=hepsi` eklenebilir (ör. `/kayitlar?durum=hepsi&donem=hepsi`).

## Teknik not

- Dönemin "bugün"ü sunucunun yerel saatidir (`datetime.now()`); kayıt tarihleri (bot, panel) ve ana sayfadaki personel
  kartı da aynı saati kullanır. Sunucu `TZ=Europe/Istanbul` ile çalışmalıdır (Dockerfile / compose.yaml / README böyle
  kurar). Tarayıcıdaki Hızlı düğmeler tarihleri açıkça İstanbul takvimiyle doldurur; sunucu saat dilimi İstanbul değilse
  ikisi gece 00:00–03:00 (İstanbul) arasında farklı gün görebilir.
- Yeni adres parametresi `donem`: `bugun`, `bu_hafta`, `gecen_hafta`, `bu_ay`, `gecen_ay`, `hepsi`. `tarih1`/`tarih2`
  verilirse onlar geçerlidir; `tarihsiz=1` yalnız tarihsiz kayıtları gösterir (dönem eklenmez). Dönem yoksa ve arama
  (`q`) yoksa `bu_ay` uygulanır; arama varsa tüm tarihler.
- Şema, `.env` ve ayarlar değişmez. Telegram kayıtları, eski bağlantılar ve görseller etkilenmez. API (`/api/v1/kayitlar`)
  değişmedi.
- Değişen dosyalar: `app/panel.py`, `app/templates/kayitlar.html`, `app/templates/ana.html`, `app/templates/bekleyen.html`,
  `app/templates/bot.html`, `app/templates/kategori_temizligi.html`, `app/static/panel.js`, `app/static/kayit.css`.
- Testler: yeni `tests/test_v254_k2_bu_ay.py` (+ tarayıcı senaryosu `tests/v254_k2_tarayici.js`). Tarihsiz ya da
  günlerce eski kayıtlarla tüm zamanı varsayan testler amaçları korunarak `donem=hepsi` (sıra testinde ayrıca
  `sirala=eski`) ile güncellendi: `test_fixpass_kayitlar.py` (3), `test_v240_panel.py` (2 + `v240_panel_tarayici.js`:
  bekleyen sırası ve telefonda ilk kaydın yüksekliği 620 → 640 px, dönem çipi için), `test_personel_kartlari_235.py` (1),
  `test_bildirim_231.py` (4), `test_inceleme_231.py` (2), `test_sonqa_kayitlar.py` (2), `test_v250_d.py` (1),
  `test_kategori_temizlik_235.py` (1, bağlantı artık `donem=hepsi` taşır), `tests/kilit_tarayici.js` (`test_v251_g.py`
  tarayıcı testi: Kayıtlar adresleri `donem=hepsi`; kayıtları 2 gün önceye yazıldığı için ayın 1–2'sinde kırılıyordu).
  Ayın ilk gününde kırılmadıkları, tam paket "bu ay = yalnız bugün" benzetimiyle (geçici pytest eklentisi, commit
  edilmedi) koşularak doğrulandı: diğer bütün test dosyaları geçti (1044 passed); yalnız saati kendisi sabitleyip ay
  takvimini doğrulayan `test_v254_k2_bu_ay.py` bu benzetimde beklendiği gibi kırılır (10 test).

## Koordinatör için

- **README §7 Kayıtlar paragrafı** ("Kayıtlar ekranında yalnız yetkili proje çipleri vardır…" paragrafının sonuna):
  "2.5.4: Kayıtlar varsayılan olarak bu ayı (İstanbul takvimi, ayın 1'inden bugüne) en yeni önce gösterir; etkin dönem
  kayıt sayısının yanında çip olarak yazar ve **Tümü** ile tek tıkla bütün tarihler açılır. Arama tüm tarihlerde yapılır.
  "Onay bekleyen" sekmesinde ay dışında kalan bekleyenler için "Bu ay dışında N onay bekleyen kayıt var — Tümünü göster"
  notu çıkar. Sayı gösteren bağlantılar (ana sayfa proje kartları, bildirim özetleri, Bekleyen onaylar) tüm tarihleri
  açar; Bekleyen onaylar sayfası ve Çıktı sayfası değişmedi. Ayrıntı: `DEGISIKLIKLER_v2.5.4-K2.md`."
- **KURULUM §13, 2.5.4 paragrafı** (K2 kısmı): "Kayıtlar sayfası artık bu ayla ve en yeni kayıt üstte açılır; tüm
  tarihler için çipteki **Tümü**'ne basın. Şema ve `.env` değişmez. Kontrol: güncellemeden sonra **Kayıtlar**'ı açın,
  kayıt sayısının yanında "Dönem: Bu ay · 1–… <ay>" yazmalı ve ilk satır en yeni kayıt olmalı; **Tümü**'ne basınca
  sayılar ana sayfadaki proje kartlarıyla aynı olmalı; ana sayfadan bir proje kartının **Bekleyen** sayısına tıklayın,
  açılan listenin sayısı karttaki sayıyla aynı olmalı."
- **TEST_SONUCLARI satırı**: "2.5.4-K2: `tests/test_v254_k2_bu_ay.py` 19 test geçti (varsayılan bu ay, ay sınırı ve
  İstanbul gece yarısı, dönem kodları, `hepsi`, açık tarihler ve tarihsiz, arama tüm tarihlerde, `?ac=` dönem dışındaki
  kaydı açar, her sekmede yeni → eski ve `sirala=eski`, sayaçlar, 'Bu ay dışında N' notu, çip / Tümü / 'N etkin',
  ana sayfa–Bekleyen onaylar–bildirim bağlantıları `donem=hepsi`, Excel (bu görünüm) dönemi izler, 'Onay zamanı' ölçütünde Onay bekleyen sekmesi boşalmaz, ayın 1'i / pazartesi Hızlı
  düğme adı ve işareti, boş listede dönem ipucu, iki tarayıcı senaryosu);
  tüm zamanı varsayan 10 test dosyası (`test_fixpass_kayitlar`, `test_v240_panel` + `v240_panel_tarayici.js`,
  `test_personel_kartlari_235`, `test_bildirim_231`, `test_inceleme_231`, `test_sonqa_kayitlar`, `test_v250_d`,
  `test_kategori_temizlik_235`, `test_v251_g` / `kilit_tarayici.js`) `donem=hepsi` ile güncellendi; tam paket
  (`--deselect tests/test_paket_manifesti.py`) 1054 passed, 2 deselected, 0 failed; ayın 1'i benzetimiyle ("bu ay = yalnız
  bugün") `test_v254_k2_bu_ay.py` dışındaki tüm testler geçti."
- **DOSYA_DOGRULAMA.sha256 yenilenmeli**: yukarıdaki uygulama dosyaları, güncellenen testler (`tests/kilit_tarayici.js` dahil), yeni
  `tests/test_v254_k2_bu_ay.py`, `tests/v254_k2_tarayici.js` ve bu dosya.
- **`_REQUIRED_APP_FILES`**: ekleme yok (yeni uygulama dosyası yok).
- **K1 ile birleştirme**: iki ekip de `app/panel.py` ve `app/static/panel.js`'e dokunuyor. K2'nin `panel.py` değişiklikleri
  `_siralama` çevresi (yeni dönem yardımcıları), `kayitlar()` görünümü, `disa_aktar_xlsx` / `_cikti_bilgi_satirlari`,
  `_personel_ozet_kayit_url` ve `_bildirim_hedef` içindedir; `panel.js`'te yalnız `initRecordFilters.cleanEmpty` ve
  `hizliDonemKur`. Kanıt ekleme sonrası yönlendirmeler (`?ac=`) dönemden bağımsız çalışır.
