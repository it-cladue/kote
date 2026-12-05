# 2.6.0-S5: site geneli düzeltmeler

Rol denetiminde bütün sayfaları ilgilendiren yedi kusur (S5-01..S5-07) düzeltildi. Veritabanı şeması değişmedi, yeni bağımlılık yok.

## Ne değişti

### S5-01: Koyu temada okunmayan yeşil düğme ve sayaçlar
- **Önce:** Koyu temada yeşil "Onayla ve sonraki" düğmesi açık yeşil zemin üstünde beyaz yazıyla görünüyordu (kontrast 1,74:1). Menüdeki Onaylar sayacı (1,85:1) ve zil sayacı (2,27:1) da okunmuyordu. Bekleyen sayfasında bu düğme için ayrı bir yama vardı, bu yüzden aynı düğme sayfadan sayfaya farklı renkteydi.
- **Şimdi:** Koyu temada bu zeminlerde koyu yazı kullanılıyor (en az 7:1). Kural `stil.css`'te herkes için geçerli. `bekleyen.css`'teki sayfaya özel yama kaldırıldı. Açık tema değişmedi.
- **Tost:** Koyu temada `.toast` zaten koyu lacivert zemin alıyor, beyaz yazının kontrastı yeterli. Ölçümde sorun çıkmadı, bu yüzden tostta değişiklik yapılmadı.

### S5-02: 1280 ve 1024 px'te iki satıra düşen üst menü
- **Önce:** Süperadmin ve sahip menüsünde "Yönetim ▾" 1280 px'te ikinci satıra düşüyordu, başlık 60 px'ten 74 px'e çıkıyordu. 1024 px'te üç öğe aşağı iniyordu.
- **Şimdi:** 1440 px'in altında "Liste karşılaştırma" yerine "Karşılaştırma", "İşlem Geçmişi" yerine "Geçmiş" yazıyor. Bekleyen onaylar da aynı kalıbı kullanıyor. Fareyle üstüne gelince tam ad görünüyor. 901–1280 px arasında:
  - "Kanıt Paneli" yazısı gizleniyor, yalnız "K" işareti kalıyor.
  - Menüdeki "Bildirimler" gizleniyor. Zil düğmesi ve onun "Tüm bildirimler" bağlantısı aynı sayfaya götürüyor.
  - Tema düğmesi yalnız simge olarak görünüyor. Ekran okuyucu yine "Koyu temaya geç" diye okuyor.

- **İnceleme sonrası:** Kesme noktalarının hemen üstünde menü yine ikinci satıra düşüyordu: 1181–1237 px ve 1441–1573 px (yaygın 1536 px dahil). En kötü durum, adı kimlik alanını 180 px'e kadar dolduran süperadmindi. Bantlar şöyle genişletildi:
  - Kısa etiketler ve yalnız simgeli zil 1600 değil 1620 px'e kadar sürüyor.
  - Marka "K" işareti, menüdeki "Bildirimler"in gizlenmesi ve simge tema düğmesi 1180 değil 1280 px'e kadar sürüyor.
  - 1281–1680 px'te kullanıcı adı alanı 132 px'te kesiliyor. Tam ad, fareyle üstüne gelince görünüyor.
  - 1301–1366 px'te menü aralığı, 901–1040 px'te menü yazısı biraz daralıyor.

  Menü 901–1920 px arasında 1 px adımla tarandı. Uzun adlı süperadmin, sahip ve çok projeli kullanıcıda her genişlikte tek satır, başlık 60 px. Tarayıcı testi 1024, 1200, 1280, 1366, 1440, 1460, 1536 ve 1920 px'i ayrı ayrı ölçüyor, ayrıca 901–1920 px'i 5 px adımla tarıyor.

### S5-03: İlk girişte şifre değiştirme ekranı
- **Önce:** Geçici şifreyle giren kullanıcı tam menüyü ve zili görüyordu, ama her bağlantı onu yeniden /sifre'ye döndürüyordu. "Vazgeç" düğmesi de aynı sayfaya dönüyordu.
- **Şimdi:** Bu ekran, iki adımlı doğrulama kilit ekranıyla aynı görünüyor. Yalnız marka, tema düğmesi ve Çıkış var. "Vazgeç" düğmesi, iki adımlı doğrulama kartı ve bekleyen hatırlatması kartı gizli; ikisinin bağlantıları da /sifre'ye dönüyordu. Bildirim sorgusu başlatılmıyor. Şifre değişince normal görünüm geri geliyor.

### S5-04: "Şifre" ve "parola" karışıklığı
- **Önce:** Giriş, Şifre değiştir ve iki adımlı doğrulamayı kapatma ekranlarında "Kullanıcı adı veya parola hatalı", "Mevcut parolanız yanlış", "Parola değiştirildi" gibi iletiler vardı. Sayfa başlıkları ise "şifre" diyordu.
- **Şimdi:** Bu iletilerin hepsi ve şifre kuralı iletileri (en az 8 karakter, yaygın şifre, kullanıcı adını içeremez) "şifre" diyor. İnceleme sonrası iki adımlı doğrulamayı kapatma ve yeniden kurma akışındaki "Çok fazla hatalı şifre denemesi" iletisi de düzeltildi. İşlem Geçmişi etiketleri artık "Şifresini değiştirdi", "Hatalı mevcut şifre" ve alan adı olarak "Şifre" diyor. Ayarlar sayfasındaki "Bu cihazda sorma" açıklaması da "şifre" kullanıyor. Telegram botunun "bot parolası" ayrı bir kavram olduğu için değişmedi. Şunlar da değişmedi:
  - Komut satırı (`app.cli`) iletileri.
  - İşlem Geçmişi'ne kayıtlı açıklama metni "parola değişti" (`2fa_cihaz_kaldir` satırları). Bu metin veritabanına yazılan bir kayıt. Değişirse eski ve yeni satırlar farklı görünür, `test_v241_iki_adim.py` de bu metni doğruluyor.

### S5-05: 403 metni ve tanımsız proje
- **Önce:** Yönetim sayfasını açmaya çalışan proje kullanıcısı "süperadminden proje yetkisi isteyin" görüyordu, ama proje yetkisi o sayfayı açmaz. Süperadmin de 403 aldığında aynı öneriyi görüyordu. `?proje=ZZZ` gibi tanımsız bir proje Kayıtlar, Ana sayfa ve Rapor'da 403 veriyordu; Bekleyen ve Çıktı ise onu yok sayıyordu.
- **Şimdi:**
  - Yönetim sayfalarında metin şöyle: "Bu sayfa yalnız süperadmin ve sistem sahibine açıktır. Erişim gerekiyorsa sistem sahibine başvurun."
  - Süperadmin ve sahip 403 aldığında öneri yazılmıyor.
  - Tüm projeleri gören süperadmin ve sahipte tanımsız proje süzgeçten çıkarılıyor. Sayfanın üstünde "Tanımsız proje yok sayıldı: ZZZ" şeridi çıkıyor. Bu Kayıtlar, Ana sayfa ve Rapor için geçerli.
  - **Dosya uçları (inceleme sonrası):** `/disa-aktar.xlsx`, `/rapor/personel.xlsx` ve `/rapor/personel.csv` uyarı şeridi gösteremiyor. Tanımsız proje sessizce düşseydi dosya bütün projeleri kapsardı ve kullanıcı onu istediği projenin dosyası sanabilirdi. Bu yüzden bu uçlar 400 ve şu iletiyle dönüyor: "Tanımsız proje: ZZZ. Dosya indirilmedi; proje süzgecini düzeltip yeniden deneyin." Çıktı formunun sayım isteği (`sayim=1`) aynı iletiyi JSON olarak alıyor.
  - **Proje kullanıcısı (bilinçli tercih):** Tanımsız proje ile yetkisi olmayan proje ayırt edilmiyor, ikisi de Kayıtlar, Ana sayfa ve Rapor'da 403 veriyor. Böylece hangi projelerin var olduğu dışarı sızmıyor. "Tanımsız ya da yetkisiz proje yok sayıldı" diyen ortak bir uyarı da sızıntısız olurdu. Ancak bu, yetkisi olmayan bir projeyi açıkça isteyen kullanıcıya bugün verilen 403'ü ve "süperadminden proje yetkisi isteyin" yönlendirmesini kaldırırdı. Mevcut güvenlik testleri bu 403'ü doğruluyor. Bekleyen ve Çıktı'nın parametreyi yok sayması bu sürümde değişmedi, çünkü o sayfalar proje süzgecini kendi formlarından alıyor.

### S5-06: "İçeriğe atla" bağlantısı
- **Önce:** Klavyeyle sayfa içeriğine ulaşmak için 14'ten fazla kez Tab'a basmak gerekiyordu.
- **Şimdi:** Her sayfada ilk Tab durağı "İçeriğe atla". Odaklanınca sol üstte görünüyor. Enter'a basınca odak ana içeriğe geçiyor, sonraki Tab içerikteki ilk öğeye gidiyor.

### S5-07: Menüde etkin öğe
- **Önce:** Yeni kullanıcı, Kanıt ekle ve Telegram kişisinin kanıtları sayfalarında menüde hiçbir öğe vurgulanmıyordu.
- **Şimdi:** Yeni kullanıcı sayfasında "Yönetim" ve açılır menüde "Kullanıcılar" vurgulanıyor. Kanıt ekle ve Telegram kişi kanıtları sayfalarında "Kayıtlar" vurgulanıyor.

## Koordinatör için

**README/KURULUM için hazır cümle:** 2.6.0-S5 ile koyu temada yeşil düğme ve sayaçlar okunur hâle geldi. Üst menü 1024–1920 px arasında tek satıra sığıyor. Geçici şifreyle ilk girişte yalnız şifre formu ve Çıkış görünüyor. İletiler hep "şifre" diyor. Yönetim sayfalarının 403 metni düzeltildi; süperadmin ve sahipte tanımsız proje uyarıyla yok sayılıyor. Her sayfada "İçeriğe atla" bağlantısı var.

**TEST_SONUCLARI satırı:** 2.6.0-S5 tam koşu (dal): 1209 passed, 0 failed, 2 deselected (`test_paket_manifesti.py`). Yeni testler: `tests/test_v260_s5_site.py` (10 test, tarayıcı senaryosu dahil). Tabanda 9 test düşüyor (9 failed); inceleme sonrası eklenen S5-04 testi de düzeltmeden önce düşüyordu. Dalda 10 passed. Taban (996d6af): 1198 passed, 1 failed. Düşen test `test_bildirim_popup_233::test_tarayicida_kart_ses_ve_hatirlatma_penceresi`; yük altında zaman aşımına uğruyor. Tabanda tek başına koşunca geçiyor (1 passed), yani düşüş yükten kaynaklanan bir dalgalanma, S5'le ilgisi yok.

**Dokunulan dosyalar:**
- `app/static/stil.css`: dosya sonunda "2.6.0 (S5)" bloğu; mevcut kurallar değişmedi.
- `app/static/bekleyen.css`: koyu tema yaması kaldırıldı.
- `app/templates/base.html`: "İçeriğe atla", kilit ekranı koşulu, kısa etiketler, etkin öğe, tanımsız proje şeridi. Değişiklikler `2.6.0-S5` yorumlarıyla işaretli.
- `app/templates/sifre.html`, `app/templates/iki_adim.html`
- `app/panel.py`: `_tanimsiz_projeleri_ayikla`, `_tanimsiz_proje_dosya_hatasi` (dosya uçlarında 400), `YONETIM_403`, `handle_error` 403 metni, şifre iletileri, İşlem Geçmişi etiketleri, bağlam değişkeni `tanimsiz_projeler`.
- `app/ayarlar.py`: `IKI_ADIM_GUVEN_GUN` açıklamasında "parola" yerine "şifre" (yalnız metin).
- `app/kullanicilar.py`: `GENEL_HATA` ve şifre kuralı iletileri.
- Yeni: `tests/test_v260_s5_site.py`, `tests/v260_s5_tarayici.js`.

**Güncellenen mevcut testler:**
- `tests/test_guvenlik_web.py`: 93, 120 ve 208. satırlardaki ileti metinleri "parola" yerine "şifre" oldu; amaç aynı.
- `tests/test_v241_iki_adim.py:509`: "şifreniz yanlış" olarak güncellendi.
- `tests/test_v250_d.py:481`: menü öğesi artık `<span class="menu-genis">Liste karşılaştırma</span><span class="menu-dar">Karşılaştırma</span>` biçiminde.
- `tests/test_personel_ozet_234.py:404`: süperadminde tanımsız proje artık 403 vermiyor. Sayfalarda 200 ve uyarı, Excel/CSV'de 400 dönüyor. Asıl amaç korundu: aynı istek proje kullanıcısında hâlâ 403 veriyor ve bunu doğrulayan satırlar eklendi.

**Atlanan bulgular:** Yok. S5-01'deki tost kısmı ölçümde sorun çıkarmadı, gerekçesi yukarıda. Proje kullanıcısındaki 403, S5-05'te gerekçesiyle anlatılan bilinçli bir tercih.

**Bilinen sınır:** 901–1280 px'te menüdeki "Bildirimler" ve marka yazısı gizli. Aynı yere zil ve "K" işareti götürüyor. Ekran okuyucu bağlantıyı "Kanıt Paneli ana sayfa" diye okuyor.
