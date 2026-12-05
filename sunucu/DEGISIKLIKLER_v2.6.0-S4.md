# 2.6.0-S4: sahip teknik sayfaları

Rol denetiminde sahip teknik sayfalarında (Bot, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı, Veri aktarımı,
Arşiv, ana sayfa Sistem durumu kartı) doğrulanan 15 kusur (S4-01..S4-15) ele alındı. Veritabanı şeması değişmedi, yeni
bağımlılık yok. Mevcut veri olduğu gibi çalışır.

## Ne değişti

### S4-01: Telegram ID denetimi (Bot sayfası)
- **Önce:** 'abc', '-5' ya da 30 haneli bir değer onaylı kişi olarak kaydediliyordu. Var olmayan bir ID'ye "Tam sıfırla"
  başarılı görünüyordu.
- **Şimdi:** Yeni kayıt oluşturan işlemler (Onayla, Engelle) ID'yi yalnız rakam kabul eder (0 ile başlamaz, en çok 16 hane:
  Telegram ID'leri 2^52'ye kadar çıkar); aksi hâlde "Telegram ID yalnız rakamlardan oluşur…" hatası. "Onayı kaldır",
  "Engeli kaldır" ve "Tam sıfırla" hiçbir kişiyi değiştirmezse işlem geri alınır ve "Bu ID ile kayıtlı Telegram kullanıcısı
  yok." denir.
- **Mevcut veri:** Var olan kişiye uygulanan işlemler (Onayı kaldır, Engeli kaldır, Tam sıfırla, Oturumu temizle, kişi detay
  sayfası) eski gevşek denetimi korur (boş değil, en çok 64 karakter, kişi kayıtlı). Eski sürümde yanlışlıkla kaydedilmiş
  'abc' gibi rakam dışı ID'ler böylece panelden açılır ve geri alınır.

### S4-02: Bot işlemleri İşlem Geçmişi'nde IP'siz ve hedefsizdi
- **Önce:** Hedef "Sistem", IP boş.
- **Şimdi:** Her Bot sayfası işlemi isteğin IP'siyle yazılır; kişi işlemlerinde hedef "Telegram kişisi: <ID>" (Kişiler
  sayfasındaki işlemlerle aynı `tg_kisi` türü). Bakım, duraklatma gibi genel işlemlerde hedef "Sistem" kalır.

### S4-03: F5 ikinci API anahtarı oluşturuyor / Bot işlemini tekrarlıyordu
- **Önce:** "Anahtar oluştur" ve Bot sayfası işlemleri yanıtı doğrudan çiziyordu; sayfa yenilenince form yeniden gönderiliyordu.
- **Şimdi:** İkisi de Post/Redirect/Get. Yeni anahtar, geçici şifre kalıbıyla sunucuda tek kullanımlık kayda (ayarlar tablosu,
  `yeni_api_anahtari:<belirteç>`, oluşturan kullanıcıya bağlı şifreli, en çok 10 dakika) yazılır; oturum çerezinde yalnız
  rastgele belirteç durur. Yönlendirilen sayfa anahtarı bir kez gösterir ve kaydı siler; yenileme anahtarı tekrar göstermez,
  yenisini oluşturmaz. Bot işlemlerinden sonra arama/süzgeç korunarak Bot sayfasına (kişi detayından gelindiyse detaya) dönülür.
  Yönlendirme `#kullanicilar` çapası taşımaz: sayfa en üstte açılır, hata/başarı iletisi görünür (çapa sayfayı kullanıcı
  bölümüne kaydırıp iletiyi gizliyordu). Hatalı işlemde (Onayla, Engelle, Tam sıfırla kartları) girilen ID kartın alanına
  bir kez geri doldurulur.

### S4-04: Veri aktarımı 390 px'te "Son aktarımlar"
- **Önce:** Kart düzenindeki tablo 620 px'e zorlanıyor, 480 px'lik iç kaydırma İndir/Sil düğmelerini saklıyordu; sayfa yatay taşıyordu.
- **Şimdi:** Telefonda tablo genişliği serbest, iç kaydırma yok; uzun yol ve değerler (`code`) satır sonunda bölünür. İndir/Sil
  doğrudan görünür, yatay kaydırma yok (açık ve koyu tema ölçüldü).

### S4-05: Yedekler panelden indirilemiyor (karar)
- **Karar:** İndirme ucu eklenmedi. Yedekler sayfasına "Yedek dosyaları güvenlik gereği panelden indirilmez; sunucudan alınır."
  notu yazıldı (SSH ile `scp` önerisiyle). SAHIP_KILAVUZU.md'de de aynı not var.

### S4-06: Yedekler 390 px
- **Önce:** Mutlak yolu gösteren `code` sayfayı 32 px yatay kaydırıyordu; komutlar kelime ortasından bölünüyordu (`break-all`).
- **Şimdi:** Komutlar ve yollar `overflow-wrap:anywhere` ile yalnız sığmayan yerde bölünür; yatay kaydırma yok.

### S4-07: İletiler
- **Önce:** "Yedek alındı" iletisi mutlak yol ve geri yükleme komutuyla üç satırdı (komut aşağıdaki listede zaten var). Bot
  sayfasında her işlem "İşlem sunucuya uygulandı." diyordu.
- **Şimdi:** "Yedek alındı: panel-…db.gz (20,0 KB, 18 kayıt, bütünlük: ok). Geri yükleme komutu Yedekler listesinde." Bot
  iletileri işleme özgü: "5551234 engellendi; bot mesajları işlenmez.", "Bakım modu açıldı; …", "3 başarısız güncelleme tekrar
  kuyruğuna alındı." gibi. Hatalar kırmızı (flash-hata) görünür.

### S4-08: Bot kişi detayı
- **Önce:** Detay sayfasında eylem yoktu; "Yeni kayıt sayacı 0" listede 6 kayıt varken anlaşılmıyordu.
- **Şimdi:** Bot tablosundaki satır işlemleri (Onayla/Onayı kaldır/Engeli kaldır, Tam sıfırla, Oturumu temizle) ortak makroya
  (`_bot_kisi_islem.html`) taşındı ve detayda da var; işlemden sonra detaya dönülür. Sayaç "Bottan gönderdiği kanıt" adıyla ve
  açıklamasıyla gösterilir (panelden ya da içe aktarmayla eklenenler sayılmaz); yanında "Paneldeki kanıtları: N kanıt"
  (silinmemiş, kişinin kanıt listesine bağlantı). Bot tablosunda sütun adı "Bottan kanıt".

### S4-09: Çalışma ayarlarında etkisiz ayar
- **Önce:** "(Eski) Süperadminler bekleyen özeti alsın" listede ve Kaydet düğmesiyle duruyordu.
- **Şimdi:** Panel listesinde gösterilmez (`ayarlar.PANELDE_GIZLI`). CLI ve .env değeri geriye uyum için kabul edilmeye devam eder.

### S4-10: Veri aktarımı komut kartı ve geçersiz artımlı değer
- **Önce:** Cümle içindeki `code` blok olup cümleyi üçe bölüyordu. 'abc' girilince hata gri ve küçüktü; ipucu "yalnız abc
  sonrasında değişen kayıtlar gelir" diyordu.
- **Şimdi:** Blok kuralı yalnız kartın kendi komut satırlarında (`.va-komut > code`). Geçersiz değerde alan kırmızı
  (`aria-invalid`), altında okunur hata, ipucu gizli; aktarım başlamaz. Sunucu hatası da `flash-hata` sınıfıyla ve `role=alert`
  ile gösterilir (kontrast açık ve koyu temada ≥ 4,5:1).

### S4-11: API anahtarı IP listesi onaysız boşalıyordu
- **Şimdi:** Dolu listeyi tamamen boşaltmak (anahtarı her adrese açmak) için "Yönet" altındaki onay kutusuna anahtarın adı
  yazılır; sunucuda doğrulanır. Dolu → başka dolu değişiklik onaysız yapılır.

### S4-12: Üst etiket ve başlık
- **Şimdi:** Bu paketin sayfalarında üst etiket "Yalnız sahip" (önce "Sahip yönetimi", "Bot yönetimi" de vardı). `<title>`
  ile h1 aynı ad: "Erişim sınırı" (alt satırda "IP izin listesi"), "Görsel arşivi", "Telegram kullanıcısı <ID>" (ad ve
  kullanıcı adı alt satırda).
- **Kapsam dışı:** Kullanıcılar, Proje/Kategoriler ve Kişiler sayfaları (aynı bulguda listeli) Yönetim sayfalarıdır ve S3
  paketi tarafından aynı anda değiştiriliyor; bu pakette dokunulmadı.

### S4-13: Erişim sınırı
- **Önce:** Liste boşken de temizle kartı ve onay alanı görünüyordu; düğme ölçüleri karışıktı; 390 px'te onay etiketi dört
  satıra sıkışıyordu.
- **Şimdi:** Temizle kartı yalnız dolu liste için (ve yalnız dolu listenin formu), onay alanı yalnız bir liste doluyken
  görünür. Sayfadaki bütün düğmeler tek ölçüde (`--dugme-yukseklik`). Onay etiketinin metni tek blok.

### S4-14: Arşiv
- **Önce:** Sıra belirsizdi (tarama sırası), boş durum kartı tek hücre genişliğindeydi, iletide "İlişkilendir" deniyordu.
- **Şimdi:** Dosya adına göre sıralı (sayfada yazılı), boş durum tüm genişlikte, ileti düğmeyle aynı: "Kayıtla ilişkilendir".

### S4-15: Sistem durumu kartı ve Bot üst eylemleri
- **Önce:** Alt bağlantılar karışık biçimde; durum çipi 390 px'te iki satıra kırılıyordu; Bot sayfasında "Hatalar" tek başına
  tam genişlikteydi.
- **Şimdi:** Üç bağlantı da `btn kucuk`; çip kısa ("Normal" / "Dikkat" / "Sorun var", uzun cümle title ve ekran okuyucuda;
  ekran okuyucu kısa adı iki kez okumaz: "Sorun var: kırmızı satırlara bakın");
  Bot üst eylemleri telefonda iki sütunlu ızgara.

## Testler
- Yeni: `tests/test_v260_s4_sahip.py` (pytest + tarayıcı sarmalayıcı), `tests/v260_s4_tarayici.js` (390 ve 1366 px, açık ve koyu tema).
- Tabanda (1c7a27b) yeni testlerden 28'i düşer (tarayıcı ölçümü 26 sorun bildirir: iç kaydırma 57 px, break-all, sıkışık
  onay etiketi, tam genişlik "Hatalar", blok code, gri hata iletisi, 30/40 px karışık düğmeler, arşiv boş kartı %19 genişlik);
  düzeltmeden sonra 33/33 geçer.
- İnceleme düzeltmeleri: `tests/test_v260_s4_duzeltme.py` (8 test: çapasız PRG ve geri dolan ID, eski rakam dışı ID'lerin
  yönetimi, 16 haneli ID, ekran okuyucu metni, Yedekler'de işlevsiz `.yd-sayfa` sarmalayıcısı kaldırıldı); düzeltmeden önce
  8'i de düşer. Tarayıcı ölçümüne "Bot işleminden sonra hata iletisi görünür alanda, adres çapasız, ID kartta dolu" adımı
  eklendi (390 ve 1366 px, açık ve koyu): düzeltmeden önce 12 sorun (ileti görünür alanın 752–1666 px üstünde), sonra 0.
  `test_v260_s4_sahip.py::test_s403_bot_islemleri_prg` aynı amaçla güncellendi (adres `#kullanicilar` ile bitmez, çapa yok).
  Yeni "sonra" ekranları: `{390,1366}_{light,dark}_bot_hata.png`.
- Not: denetimde görülen sayfa düzeyi 32 px yatay taşma bu tohumla sayfa düzeyinde değil, "Son aktarımlar" kutusunun iç
  yatay kaydırması (294 px) olarak ölçüldü; ikisinin kökü aynı (620 px'e zorlanan tablo, kırılmayan uzun `code`).

## Koordinatör için

**README / KURULUM için hazır cümle:** "2.6.0-S4: Sahip teknik sayfaları düzeltildi: Telegram ID yalnız rakam kabul eder,
API anahtarı oluşturma ve Bot işlemleri sayfa yenilenince tekrarlanmaz, Bot işlemleri İşlem Geçmişi'ne IP ve hedef kişiyle
yazılır; yedek dosyaları güvenlik gereği panelden indirilmez, sunucudan alınır. Şema değişikliği ve yeni bağımlılık yok."

**TEST_SONUCLARI satırı:** 2.6.0-S4 | tam koşu (test_paket_manifesti hariç): taban 1c7a27b 1276 passed + 1 failed
(test_setup_fail2ban_sahte_dizin, yük altında; tek başına 1 passed) → S4 dalı 1309 passed + aynı 1 failed (tek başına 1 passed),
yani 0 gerçek hata. Yeni: test_v260_s4_sahip.py 33 test (tarayıcı dahil); tabanda 28'i düşer, dalda 33 passed.
İnceleme düzeltmelerinden sonra tam koşu: 1318 passed, 0 failed; test_v260_s4_duzeltme.py 8 test (düzeltmeden önce 8'i düşer).

**Dokunulan dosyalar:**
- app/bot_yonetim.py, app/panel.py (`# 2.6.0-S4` işaretli: bot_sayfasi, _bot_geri_adres, BOT_ISLEM_MESAJLARI,
  bot_kullanici_detay, _yeni_anahtar_sakla/_yeni_anahtar_al, yonetim_api_anahtarlari, arsiv), app/ayarlar.py, app/isletim.py
- app/templates: bot.html, bot_kullanici.html, _bot_kisi_islem.html (yeni), api_anahtarlari.html, erisim.html, yedekler.html,
  veri_aktarimi.html, arsiv.html, _sistem_durumu.html
- app/static: stil.css (dosya sonunda "2.6.0 (S4)" bloğu), isletim.css
- SAHIP_KILAVUZU.md ("### 2.6.0-S4" alt başlığı)
- tests: test_v260_s4_sahip.py, v260_s4_tarayici.js (yeni); güncellenenler aşağıda

**Güncellenen mevcut testler (aynı amaç, yeni PRG davranışı):**
- test_control_integration.py: Bot POST'ları 200 yerine 302 (PRG).
- test_fixpass_genel.py: Bot "onayla" POST'u 200 yerine 302.
- test_v240_isletim.py: Bot yedek POST'u `follow_redirects=True` ile; aynı metinler (Yedek alındı, `kanit-yedek.sh --geri-yukle`
  Bot sayfasında, "1 kayıt") doğrulanır.
- test_api_232.py: "olustur" 302 döner; anahtar yönlendirilen sayfada okunur, sonra yeniden gösterilmez.
- test_v240_yetki_erisim.py: IP listeli anahtar oluşturma 200 yerine 302.

**Atlanan / kısmen yapılan:**
- S4-12: kullanicilar.html, katalog.html, kisiler.html (Yönetim sayfaları) S3 paketinin dosyaları; çakışmamak için dokunulmadı.
  **Koordinatör:** bu üç şablonu S3 paketine ekleyin ya da birleştirmeden sonra düzeltin (üst etiket "Yalnız sahip" ya da
  rolüne uygun; `<title>` h1 ile aynı adla başlar). Bu paketin 8 sayfası ölçümde uyumlu.
- Telegram bot komutları (`app/bot.py`, `app/admin_commands.py`) hedef ID'yi kendi kalıbıyla 5–15 hane denetler; Bot sayfası
  artık 16 haneyi kabul eder. Bot dosyaları bu paketin kapsamı dışında olduğu için değiştirilmedi; 16 haneli bir ID bugün
  yalnız panelden yönetilebilir (bugünkü ID'ler ~10 hane).
- S4-05: karar gereği indirme ucu eklenmedi, yalnız not yazıldı.
