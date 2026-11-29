# 2.5.1 (I) — Kullanıcılar sayfası, herkese iki adımlı doğrulama, süperadmin 2FA sıfırlar

İstek (operatör): "2FA zorunlu olmalı; daha önceden ekli olanlar girdiğinde 2FA tanımlama zorunluluğu getir; yeni
hesapları oluştururken çok garipti, düzgün yap, görünümü güzel ve basit olsun; 2FA'yı admin hesap sıfırlayabilsin."

Üç değişiklik var. Veri modeli ve yetki kuralları değişmedi; yalnız bir kerelik bir geçiş ve bir izin genişlemesi var.

## 1. Güncellemeden sonraki sabah ekip ne yaşar?

- Güncelleme kurulduktan sonra **iki adımlı doğrulamayı (2FA) henüz kurmamış herkes**, panele bir sonraki girişinde
  (geçici şifresi varsa önce şifresini değiştirdikten sonra) yalnız **Google Authenticator kurulum sayfasını** görür.
  Kurulumu bitirmeden panelin diğer sayfaları açılmaz. Kurulum yaklaşık 2 dakika sürer: telefona Google Authenticator
  (ya da Microsoft Authenticator / Authy) kurulur, ekrandaki QR okutulur, 6 haneli kod yazılır, 8 kurtarma kodu saklanır.
- Panel o sırada açık olan kişide de aynı şey olur: bir sonraki sayfa açılışında kurulum sayfasına yönlenir (oturumu
  kapanmaz, yeniden giriş istemez).
- 2FA'yı **zaten kurmuş** olanlar için hiçbir şey değişmez; her zamanki gibi şifre + kod ile girerler.
- Telegram botu ve API anahtarları etkilenmez.
- Teknik olarak: hesap ayarı "Politikaya göre" olan her panel hesabı bir kez "Zorunlu" yapılır. "Zorunlu değil" olarak
  ayarlanmış hesaplara dokunulmaz. Her değişen hesap İşlem Geçmişi'nde `sunucu-gecis` adıyla "2FA zorunluluğu:
  politikaya göre → zorunlu (2.5.1 güncellemesi …)" satırıyla görünür.
- Birinin 2FA kurması gerçekten gerekmiyorsa (ör. ortak bir ekran hesabı) süperadmin ya da sahip Kullanıcılar →
  Düzenle → İşlemler → "İki adımlı doğrulama zorunluluğu" → **Zorunlu değil** seçer (2.4.2 kuralı aynen: süperadmin
  proje kullanıcılarında ve kendisinde, sahip herkeste).
- Güncellemeden sonra sunucuda komutla açılan hesaplar (ör. `python -m app.cli admin-olustur`, `kullanici-ekle`) eskisi
  gibi "Politikaya göre" kalır: genel politikaya (Çalışma ayarları → Güvenlik) uyarlar. Böyle bir hesapta 2FA'nın kesin
  zorunlu olması isteniyorsa Kullanıcılar → Düzenle → "İki adımlı doğrulama zorunluluğu" → **Zorunlu** seçilir. Panelden
  açılan hesaplarda 2FA kutusu zaten işaretli gelir. (Geçiş bir kez çalışır; sonradan açılan hesaplara dokunmaz.)

## 2. 2FA'yı kim sıfırlar?

Telefonunu kaybeden / değiştiren kişinin iki adımlı doğrulaması sıfırlanınca anahtarı, kurtarma kodları ve güvenilen
cihazları silinir, açık oturumları kapanır; zorunluysa bir sonraki girişte yeniden kurar.

| Kim | Kimin 2FA'sını sıfırlar / güvenilen cihazlarını iptal eder |
|---|---|
| Sahip | Herkesin (kendisi dahil) |
| **Süperadmin (firma yöneticisi) — 2.5.1 yeni** | Sahip hesapları dışındaki herkesin: proje kullanıcıları, diğer süperadminler ve kendisi |
| Proje kullanıcısı | Kimsenin (403) |
| Sunucu (SSH) | Herkesin: `python -m app.cli 2fa-sifirla <ad>` (değişmedi) |

Kurallar 2.4.1'deki gibi: kullanıcı adını yazarak onay (yazılı onay), İşlem Geçmişi'nde "2FA sıfırlama" satırı (işlemi
yapanın adıyla), hedefin açık oturumlarının kapanması. Kendi 2FA'sını sıfırlayan oturumda kalır. Süperadmin bir sahip
hesabının satırında sıfırlama düğmesi yerine "Sahibin 2FA’sını yalnız sahip sıfırlar." notunu görür; elle istek
gönderirse 403 alır. Güvenilen cihaz iptalinin denetim satırında "sahip iptal etti" ya da "süperadmin iptal etti" yazar.

Giriş kodu sayfasındaki "telefonunuzu kaybettiyseniz" metni artık "firma yöneticinize (süperadmin) ya da sahibe
başvurun" der; kurulum sayfasındaki "takılırsanız" metni "firma yöneticinize (süperadmin) başvurun" der. **Sahip
hesaplarında** iki metin de "başka bir sahibe ya da sunucuda `2fa-sifirla` komutuna" yönlendirir, çünkü süperadmin
sahibin 2FA'sını sıfırlayamaz.

## 3. Kullanıcılar sayfası (Yönetim → Kullanıcılar)

**Liste.** Başlık, tek ana düğme **Yeni kullanıcı** ve sade bir tablo: Kullanıcı (görünen ad + kullanıcı adı),
Rol (Görüntüleyici / Düzenleyici / Proje admini / Süperadmin / Sahip), Projeler (her proje için "OF · Proje admini"
gibi bir çip; hazır seviyeye uymayan yetki "OF · Özel: Onay" görünür), 2FA ve Durum (Aktif / Pasif; ilk girişte şifre
değiştirecek, kilitli, son giriş). 2FA sütunu üç durumdan birini söyler:

- **2FA kurulu** (varsa güvenilen cihaz sayısı),
- **Henüz kurmadı — ilk girişte kuracak**,
- **Zorunlu değil**.

Altında küçük harfle "hesap ayarı: zorunlu değil" notu yalnız istisnada durur (politika zorunlu kılsa bile bu hesapta
kaldırılmışsa). Güncellemeden sonra hemen herkes "zorunlu" olduğu için "hesap ayarı: zorunlu" ayrıca yazılmaz; durum
etiketi bunu zaten söyler. Başlıkta "Henüz kurmayan: 12 kişi" gibi yalnız sayı yazar; adlar altındaki **Henüz
kurmayanları göster** açılır listesindedir ve her ad o kişinin satırına götürür. Pasif bir satırda bilgiler soluk görünür,
**Düzenle** düğmesi (Aktifleştir'e giden yol) tam renklidir. Telefonda (390 px) tablo kartlara dönüşür; her bilginin başlığı üstünde yazar,
Düzenle düğmesi kartın altında tam genişliktedir; yatay kayma yoktur.

**Düzenle.** Her satırda tek **Düzenle** düğmesi; düğme satırın altında bir panel açar (sayfa değişmez, klavyeyle de
açılır; Kapat / Vazgeç / Esc kapatır). Panel açılınca odak ilk alana (Görünen ad) gider; kapanınca odak satırın
Düzenle düğmesine döner. Bir işlem hata verirse sayfa o hesabın paneli açık olarak gelir. Panelde:

- Görünen ad, Durum (Aktif hesap, Sonraki girişte şifresini değiştirsin), Rol, Projeler ve yetki seviyesi, gerekirse
  yazılı onay alanı (2.4.0 kuralları aynen: rol sınıfı değişikliği ve süperadmin/sahip pasife alma kullanıcı adını
  yazmayı ister), **Kaydet**.
- Hesabın bugünkü yetkisi bir hazır seviyeye uymuyorsa seviye listesi **Özel** gösterir ve ayrıntılı yetkiler açık gelir.
- **İşlemler:** Şifre sıfırla (yeni geçici şifre üretilir ve bir kez gösterilir), İki adımlı doğrulama zorunluluğu,
  2FA sıfırla (kullanıcı adını yazarak), Güvenilen cihazları iptal et, Pasife al / Aktifleştir (süperadmin/sahip
  hesabını pasife almak kullanıcı adını yazmayı ister; kendi hesabınızda yoktur), Sahip yap (yalnız sahip görür,
  kullanıcı adını yazmayı ister).
- Süperadmin, sahip ve diğer süperadmin hesaplarını düzenleyemez (2.5.0 kuralı): bu satırlarda eski açıklama ("…
  hesabını yalnız sahip düzenleyebilir …") ve yalnız izinli işlemler (2FA sıfırlama — sahip hesabı hariç; kendi
  satırında 2FA zorunluluğu) görünür.

**Yeni kullanıcı (ayrı sayfa: /yonetim/kullanicilar/yeni).** Yalnız şu alanlar, bu sırayla:

1. **Kullanıcı adı** ve **Görünen ad**.
2. **Rol:** Proje kullanıcısı (varsayılan) · Süperadmin — firma yöneticisi (yalnız sahip seçebilir; süperadminde
   kapalı görünür) · Sahip (yalnız sahibe görünür).
3. **Projeler ve yetki seviyesi:** her etkin proje bir satır; kutuyu işaretleyip tek bir seviye seçilir:
   - Görüntüleyici: kayıtları ve görselleri görür,
   - Düzenleyici: ayrıca kayıtları düzenler,
   - Proje admini: ayrıca onaylar, yorum yazar ve siler.
   Nadir durumlar için satırdaki **Ayrıntılı yetkiler** açılır (Onay / yorum, Düzenleme, Silme kutuları; görüntüleme
   her zaman vardır). Kutular değişince seviye kendiliğinden "Özel" olur. Okuma (`oku`) ve görsel (`gorsel`) erişimi
   seçili her projede her zaman verilir (2.5.0 formundaki gibi), bu yüzden matriste ayrı kutuları yoktur ve tablo üç
   kutudur; isteğin "oku/gorsel/kt/duzenle/sil" beşlisinden bilerek ayrılan nokta budur. Elle `eylemler_OF=oku`
   gönderen istemci eskisi gibi "Geçersiz eylem." alır.
4. **Geçici şifre:** güçlü ve okunur bir şifre (ör. `dexL-xZAk-ZPkR-9KA6`) hazır gelir; **Kopyala** ve **Kendim
   yazayım** düğmeleri vardır. Kendi yazdığınız şifre de parola kurallarından geçer.
5. **İki adımlı doğrulama zorunlu** kutusu işaretli gelir (2.4.2 ile aynı anlam).
6. **Kaydet.**

Süperadmin ya da sahip rolü seçilirse (yalnız sahip) yazılı onay alanı "Süperadmin hesabı açma — onay için
"<ad>" yazın." der (eskiden yanlışlıkla "Rol değişikliği: Proje kullanıcısı → …" yazıyordu).

Kaydedince Kullanıcılar listesine dönülür ve yeşil bir **başarı kartı** çıkar: kullanıcı adı, geçici şifre
(Şifreyi kopyala) ve "İlk girişte şifresini değiştirir ve Google Authenticator kurar." cümlesi. Kart sayfanın üst
çubuğunun hemen altında, başlığı ve "Şifreyi kopyala" düğmesi görünür biçimde açılır. Kart bir kez görünür,
sayfa yenilenince kaybolur. Hata olursa (ör. kullanıcı adı zaten var) form yazdıklarınızla geri gelir.

### Hesap açmak: beş adım

1. Yönetim → **Kullanıcılar** → **Yeni kullanıcı**.
2. Kullanıcı adını (ör. `ayse.kaya`) ve görünen adı (Ayşe Kaya) yazın.
3. Kişinin çalışacağı projeleri işaretleyin, her biri için seviyeyi seçin (çoğu kişi için Görüntüleyici ya da Proje admini).
4. Geçici şifreyi olduğu gibi bırakın, **Kaydet**'e basın.
5. Başarı kartındaki kullanıcı adını ve geçici şifreyi kişiye iletin. Kişi ilk girişte kendi şifresini belirler ve
   Google Authenticator kurar.

## Teknik notlar

- Geçiş: `app/iki_adim.py` → `herkese_zorunlu_gecisi(conn)`; `db.baglan` geçiş bloğunda bayrak
  `core_schema_251_iki_adim_herkes` yoksa çalışır ve bayrağı yazar (`db._ready` bu bayrağı da arar). Eklemeli; şema
  değişmez, yalnız `iki_adim_zorunlu IS NULL` satırları 1 olur (`hesap_surumu` artar, oturum sürümü artmaz).
- Hazır seviyeler `app/yetki.py`: `SEVIYELER`, `SEVIYE_EYLEMLERI`, `proje_seviyesi()`, `seviye_eylemleri()`. Saklanan
  yetki metni aynı biçimdedir: Görüntüleyici `OF:oku,gorsel`, Düzenleyici `OF:oku,gorsel,duzenle`, Proje admini
  `OF:oku,gorsel,kt,duzenle,sil`; `rol_etiketi` aynı adı verir.
- Form alanları: sunucunun okuduğu adlar değişmedi (`rol`, `projeler`, `eylemler_<KOD>`, `aktif`, `sifredegistir`,
  `onay`, `expected_version`, `iki_adim_alan`, `iki_adim_zorunlu`). Yeni: `seviye_<KOD>` (hazır seviye; varsa ve "ozel"
  değilse ayrıntılı kutulardan önce gelir; yoksa eski davranış) ve `sifre_kaynak` (yalnız başarı kartı etiketi).
  Eski `islem=ekle` gönderimi `/yonetim/kullanicilar`'a da çalışmaya devam eder (aynı `_kullanici_ekle`).
- Geçici şifre üreticisi `kullanicilar.gecici_parola_uret()` (16 rastgele karakter, karışan 0/O/1/l/I yok); "Şifre
  sıfırla" da bunu kullanır.
- Yeni şablonlar: `app/templates/kullanici_yeni.html`, `app/templates/_kullanici_form.html` (ortak makrolar ve betik).
  Yeni Python modülü yok.
- Gözden geçirme düzeltmeleri: `#gecici-sifre { scroll-margin-top: 76px }` (telefonda 72 px; `.po-durumlar` ile aynı
  kural) ve kart odağı `focus({preventScroll:true})` + `scrollIntoView({block:'start'})`; pasif satırda yalnız bilgi
  hücreleri soluk (`.kullanici-satiri.soluk > td:not(.islem-hucre)`); Düzenle paneli odak yönetimi ve Esc sayfanın kendi
  betiğinde (`_kullanici_form.html`; ortak `panel.js`'e dokunulmadı); kurulum ve giriş kodu sayfalarında sahip hesabına
  özel yardım metni (`giris_kod.html` için `panel.giris_dogrulama` şablona `sahip_hesap` verir).

## Testler

- Yeni: `tests/test_v251_i.py` (26 test + tarayıcı; gözden geçirme düzeltmeleri için 6 test: başarı kartı üst çubuk
  altında kalmaz, kılavuzlardaki 2FA kuralı, sahibe doğru yardım metni, "hesap ayarı" notu ve "Henüz kurmayan" sayısı,
  pasif satırda Düzenle, yeni hesap onay metni) ve `tests/kullanicilar_tarayici.js` (1366 px açık / 390 px koyu,
  ayrıca her genişlikte diğer temanın ekranı; ekran görüntüleri `/tmp/kanit-ekran/p251-I/`). Tarayıcı senaryosu ayrıca
  başarı kartının başlığının ve "Şifreyi kopyala" düğmesinin üst çubuğun altında kalmadığını (`elementFromPoint`), Düzenle
  panelinde odağın ilk alana gittiğini ve Kapat / Vazgeç / Esc sonrası Düzenle düğmesine döndüğünü denetler; liste bir
  ekrandan uzun olsun diye 14 hesap daha açar.
- Bilerek güncellenen eski testler (işaretleme değişti, koruduklarını kaybetmeden):
  - `test_v241_iki_adim.py`: telefon 2FA rozeti yerine kart görünümündeki 2FA hücresi ve CSS; `test_kullanicilar_sutunu_ve_sahip_sifirlama`
    içinde süperadmin artık sıfırlama formunu görür (eski "süperadmin 403" beklentisi 2.5.1 kuralıyla değişti; onaysız
    gönderimin hiçbir şeyi değiştirmediği denetlenir, 403 durumları `test_v251_i.py`'de).
  - `test_v242_iki_adim_hesap.py`: Yeni kullanıcı formu ayrı sayfada (kutu, alan işareti ve anlamı aynı, metin sade);
    telefon rozeti kalktı. `bekleyenler()` adları artık açılır listeden (`data-bekleyen-ad`) okur ve başlıktaki sayının
    listeyle tutarlı olduğunu da denetler; "hesap ayarı:" notu yalnız "zorunlu değil" hesapta beklenir (işaret
    `data-iki-adim-hesap` her hesapta aynen denetlenir).
  - `test_v241_iki_adim.py` (ayrıca): "Henüz kurmayan: testadmin" yerine "Henüz kurmayan: 1 kişi" + `data-bekleyen-ad="testadmin"`.
  - `test_v250_a.py`: rol seçicideki adlar ("Proje kullanıcısı", "Süperadmin — firma yöneticisi"; sahip seçeneği yalnız sahipte).
  - `test_sonqa_genel.py`: kapsam özeti satırı yerine proje çipleri ("GA · Görüntüleyici", "OF · Özel: Onay, Düzenleme").
  - `test_qa_web.py`: aynı `expected_version`'ı taşıyan form sayısı 3 → 4 (İşlemler'e "Pasife al" eklendi).
  - `test_fixpass_genel.py`, `test_genel_v22.py`: kullanıcı adı / şifre alanı ipuçları ve BETA projesi artık Yeni kullanıcı sayfasında.
  - `tests/iki_adim_tarayici.js`: Yeni kullanıcı sayfası adresi ve telefonda 2FA hücresi; "Henüz kurmayan" denetimi açılır
    listedeki ada, "hesap ayarı: zorunlu" notu denetimi notun artık tekrar edilmediğine çevrildi.

## Koordinatör için

- **Şema bayrağı:** `core_schema_251_iki_adim_herkes` (`db._ready` içinde; geçişi `iki_adim.herkese_zorunlu_gecisi` yazar).
- **_REQUIRED_APP_FILES:** ekleme yok (yeni Python modülü yok; yeni şablonlar `kullanici_yeni.html`, `_kullanici_form.html`).
- **README §5 (Admin ve proje sınırı), "Üç katman (2.5.0)" paragrafından sonra eklenecek paragraf:**
  "**Kullanıcılar (2.5.1).** Yönetim → Kullanıcılar sade bir listedir (Kullanıcı, Rol, Projeler, 2FA, Durum); her
  satırda tek Düzenle düğmesi vardır. Yeni hesap **Yeni kullanıcı** sayfasından açılır: kullanıcı adı, görünen ad, rol,
  her proje için tek seviye (Görüntüleyici / Düzenleyici / Proje admini; nadir durumlar için Ayrıntılı yetkiler), hazır
  gelen geçici şifre ve işaretli 2FA kutusu. Kaydedince geçici şifre bir kez gösterilir; kişi ilk girişte şifresini
  değiştirir ve Google Authenticator kurar. Ayrıntı: `DEGISIKLIKLER_v2.5.1-I.md`."
- **README §7, 2.4.1 cümlesi** — "Kullanıcılar sayfasında 2FA sütunu ve sıfırlama" ifadesinin yerine:
  "Kullanıcılar sayfasında 2FA sütunu ve sıfırlama (2.5.1'den beri süperadmin de sahip hesapları dışındaki herkesin
  2FA'sını sıfırlar; sahibinkini yalnız sahip)". Aynı paragrafın sonuna: "2.5.1 ile güncellemeden önce açılmış ve 2FA'yı
  kurmamış bütün panel hesapları bir sonraki girişte Google Authenticator kurar (hesap ayarı bir kez "Zorunlu" yapılır;
  gerekirse Kullanıcılar → Düzenle'den kaldırılır)."
- **KURULUM §13 için paragraf (2.5.1):**
  "**2.5.1 güncellemesinden sonra herkes ilk girişte Google Authenticator kurar.** Güncelleme, 2FA'yı henüz kurmamış
  bütün panel hesaplarını bir kez "Zorunlu" yapar; kişi bir sonraki girişinde (geçici şifresi varsa önce şifresini
  değiştirip) yalnız kurulum sayfasını görür ve QR'ı telefonuna okutup 6 haneli kodu yazana kadar panel açılmaz. Kurmuş
  olanlar etkilenmez; Telegram botu ve API etkilenmez. Ekibe güncellemeden önce "telefonunuza Google Authenticator
  kurun" diye haber verin. Telefonunu kaybeden kişinin 2FA'sını artık süperadmin de Kullanıcılar → Düzenle → İşlemler →
  2FA sıfırla ile sıfırlar (sahibin hesabını yalnız sahip). Yeni hesaplar Kullanıcılar → Yeni kullanıcı sayfasından açılır."
- **TEST_SONUCLARI satırı (önerilen):** "2.5.1-I (Kullanıcılar sayfası, herkese 2FA, süperadmin 2FA sıfırlar): yeni
  `tests/test_v251_i.py` (27 test, Chromium senaryosu `tests/kullanicilar_tarayici.js` dahil; 1366/390 px, açık/koyu;
  ekranlar /tmp/kanit-ekran/p251-I); geçiş (NULL→1, 0/1 aynen, tekrarlanabilir, 2.4.1 veritabanı), sonraki girişte kurulum
  zorunluluğu ve kaldırma, süperadmin sıfırlama/cihaz iptali (sahip hedefinde 403, proje admini 403, yazılı onay, denetim,
  oturum düşmesi), Yeni kullanıcı sayfası alan sırası, hazır seviye → yetki → etiket döngüsü (üç seviye + Özel), geçici
  şifre politikası ve tek gösterim, başarı kartı (üst çubuğun altında kalmaz), Düzenle paneli her rol için ve klavye
  odağı, telefon kart görünümü, sahibe doğru 2FA yardım metni. Tam koşu (manifest testleri hariç): 914 passed, 0 failed."
- **Kılavuzlar (bu committe güncellendi, yasak listesinde değiller):** `FIRMA_KILAVUZU.md` (Kullanıcılar maddesi: Yeni
  kullanıcı sayfası, hazır seviyeler, bir kez görünen şifre kartı; süperadminin 2FA sıfırlaması — sahip hariç; güncelleme
  sonrası herkesin ilk girişte Google Authenticator kurması; "Sistem sahibinden ne istersiniz" listesinde 2FA maddesi
  yalnız sahibin / tek süperadminin kendi 2FA'sına daraltıldı) ve `SAHIP_KILAVUZU.md` ("Teslimden sonra": 2FA sıfırlamayı
  süperadmin de yapar; güncelleme sonrası sahip dahil kurulum).
- **DOSYA_DOGRULAMA.sha256 yenilenmeli.** Bu ekip dokunmadı; `tests/test_paket_manifesti.py` iki testi (hash'ler ve dosya
  kümesi) yenilenene kadar kırmızıdır, tam koşu bu yüzden `--deselect tests/test_paket_manifesti.py` ile yapıldı. Manifeste
  girecek yeni dosyalar: `DEGISIKLIKLER_v2.5.1-I.md`, `app/templates/_kullanici_form.html`, `app/templates/kullanici_yeni.html`,
  `tests/kullanicilar_tarayici.js`, `tests/test_v251_i.py`.
- **Değişen test dosyaları:** `tests/test_v251_i.py` (yeni), `tests/kullanicilar_tarayici.js` (yeni),
  `tests/test_v241_iki_adim.py`, `tests/test_v242_iki_adim_hesap.py`, `tests/test_v250_a.py`, `tests/test_sonqa_genel.py`,
  `tests/test_qa_web.py`, `tests/test_fixpass_genel.py`, `tests/test_genel_v22.py`, `tests/iki_adim_tarayici.js`.
- **Diğer ekiplerle temas:** `app/db.py` `_ready` / `baglan` sonuna bir bayrak satırı eklendi (G/H/F de bayrak eklerse
  birleştirmede iki satır yan yana kalır). `app/static/stil.css` sonuna yeni bir blok eklendi; 620 px bloğundaki eski
  Kullanıcılar telefon kuralları (2FA sütununu gizleyen, Düzenle sütununu gizleyen) kaldırıldı.
