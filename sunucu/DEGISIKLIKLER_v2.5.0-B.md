# Kanıt Paneli 2.5.0 (B) — Düzeltme talepleri ve kaydı başka projeye taşıma

2.4.2 üzerine `deploy/apply-update.sh` ile uygulanır (KURULUM §13; aynı indirme + güncelleme yolu, `.env` değişmez, yeni
ayar yok). Veritabanına yalnız yeni bir tablo eklenir (`talepler`); mevcut kayıtlara, kullanıcılara ve ayarlara dokunulmaz.

## Neden

Yanlış projeye, yanlış kategoriye ya da yanlış üye numarasıyla gönderilmiş bir kanıtı düzeltmenin tek yolu şimdiye kadar
kaydı silip yeniden göndermekti. Bu yolda onay, yorumlar ve bekleme süresi kayboluyordu. Artık:

- **Proje adminleri** yanlış kayıt için kayıt penceresinden **düzeltme talebi** açar.
- **Süperadmin** (ya da sahip) talebi tek tıkla **uygular** ya da not yazarak **reddeder**.
- Süperadmin bir kaydı talep beklemeden de **başka projeye taşıyabilir**.

## Proje admini için: talep nasıl açılır?

1. **Kayıtlar** sayfasında kaydı açın.
2. Pencerenin düğme satırında **Düzeltme talebi aç** düğmesine basın. Düğme, kaydın projesinde onay, düzenleme ya da silme
   yetkiniz varsa görünür. Yalnız görüntüleme yetkisi olan kullanıcı talep açamaz.
3. **Ne yanlış?** listesinden türü seçin:

| Tür | Ne zaman | Formda ne istenir |
|---|---|---|
| **Projeyi değiştir** | Kanıt yanlış projeye gönderilmiş | Doğru proje; isterseniz doğru kategori |
| **Kategoriyi düzelt** | Proje doğru ama kategori yanlış | Projenin kategori listesinden doğru kategori |
| **Bilgileri düzelt** | Personel kodu, üye ID, ana üye ID, lead ID ya da sessiz/telesekreter bilgisi yanlış | Düzeltilecek alanları işaretleyip doğru değeri yazın |
| **Mükerrer kayıt** | Aynı kanıt daha önce kaydedilmiş | Asıl kaydın numarası (ör. 1234). Bu kayıt silinir, asıl kayıt kalır |
| **Görseli değiştir** | Görsel yanlış | Yeni Gyazo / Snappark / Teamzone bağlantısı |
| **Kaydı sil** | Kayıt tamamen yanlış | Yalnız açıklama |
| **Diğer** | Listede olmayan bir düzeltme | Ne yapılması gerektiğini açıklamaya yazın |

4. **Açıklama** zorunludur: neyin neden yanlış olduğunu kısaca yazın (ör. "Kanıt PP projesine gönderilmiş, PA olmalı").
5. **Talebi gönder**. Pencerede **Düzeltme talepleri** bölümü açılır; talebiniz orada "Açık" görünür.

Bundan sonra ne olur?

- Süperadmin ve sahip hesaplarına zilde "Düzeltme talebi" bildirimi düşer.
- Süperadmin talebi uygulayınca ya da reddedince size **sonuç bildirimi** gelir ("Talebiniz uygulandı" / "Talebiniz
  reddedildi — Not: …"). Kayıt artık sizin projelerinizde olmasa da (ör. başka projeye taşındıysa) bu bildirim size
  ulaşır. Bildirime basınca **Düzeltme talepleri** sayfasının **Benim taleplerim** sekmesi açılır. Bildirimde hem talep
  numarası hem kayıt numarası yazar ("Talebiniz uygulandı (Talep #12): Kayıt #1234 · …"); düğmenin adı **Talebi aç**'tır.
- Süperadmin talebi istediğinizden farklı değerlerle uyguladıysa (ör. başka bir hedef proje seçtiyse) bildirim gerçekte
  yapılanı yazar: "OF → HI (…); değiştirilerek uygulandı, istenen: OF → PA". Talep listelerinde de "Uygulanan
  (değiştirilerek)" satırı görünür.
- Aynı kayıtta aynı türden yalnız **bir açık talep** olabilir. İkincisini açmak isterseniz önce öncekinin sonuçlanmasını
  bekleyin ya da **Geri çek** ile geri çekin. Talebi yalnız açan kişi geri çekebilir.
- `ONAYSIZ_GORUNUM=gizle` kullanılan kurulumlarda, göremediğiniz (onaysız) bir kayıt için talep açılamaz. Talebinizin kaydı
  sonradan gizli duruma geçerse, Benim taleplerim sekmesinde talebiniz görünür ama kaydın personel, kategori ve görsel
  bilgisi gösterilmez.

## Süperadmin için: talepler nasıl sonuçlandırılır?

- Açık talep varsa üst menüdeki **Yönetim** düğmesinin yanında ve içindeki **Düzeltme talepleri** satırında küçük bir
  sayı rozeti görünür. Sayı, sayfa yenilenmeden zil ile birlikte güncellenir; açık talep yokken rozet gizlenir. Sayfa
  **Yönetim → Düzeltme talepleri** yoluyla açılır.
- Sayfanın üç sekmesi vardır: **Açık**, **Sonuçlanan** ve **Benim taleplerim**. Açık talepler en eskiden yeniye sıralanır.
  Her satırda şunlar görünür: kaydın küçük resmi, numarası, projesi, talebi açan kişi, ne kadar zamandır beklediği,
  istenen değişiklik ("OF → PA (DDS)") ve açıklama. Talep açıldıktan sonra kayıt değiştiyse satırda "Kayıt talep
  açıldıktan sonra değişti" uyarısı çıkar.
- **Uygula…** düğmesi, talebin istediği değerlerle dolu küçük bir form açar. Değerleri değiştirebilirsiniz; örneğin başka
  bir hedef proje ya da kategori seçebilir, üye ID'yi düzeltebilirsiniz. **Uygula**, panelin Düzenle / Sil düğmelerinin
  kullandığı kuralın aynısını çalıştırır. Kayıt ve talep birlikte güncellenir; yarım iş kalmaz. İsterseniz talebi açana
  bir not bırakabilirsiniz. Değeri değiştirerek uygularsanız talebi açana giden bildirim gerçekte yapılanı söyler.
- Projeyi değiştir talebinde **Telegram ile ekleyene "kaydın taşındı" notu gönder** kutusu işaretliyse not gider;
  işareti kaldırırsanız gitmez.
- **Reddet…** için not zorunludur. Not, talebi açan kişiye bildirimle gider.
- **Diğer** türündeki talepler için Uygula yoktur. Düzeltmeyi elle yapın, sonra **Yapıldı** düğmesine basın.
- Aynı talebi iki kişi aynı anda sonuçlandırmaya çalışırsa ikincisi "Bu talep az önce sonuçlandırıldı" uyarısı alır ve
  hiçbir şey iki kez yapılmaz. Sayfa açıldıktan sonra kayıt başka biri tarafından değiştirildiyse Uygula yine durur;
  sayfayı yenileyip tekrar bakın.
- Proje adminleri bu sayfada yalnız kendi taleplerini görür. Uygula, Reddet ve Yapıldı düğmeleri yalnız süperadmin ve
  sahibe açıktır.

### "Uygula" ne yapar?

| Tür | Uygula |
|---|---|
| Projeyi değiştir | Kaydı hedef projeye taşır (aşağıdaki "Kaydı başka projeye taşıma" bölümüne bakın). |
| Kategoriyi düzelt | Kategori adını, kategori kodunu ve kategori türünü birlikte değiştirir. Böylece mükerrer kanıt denetimi de doğru kategoriye bakar. |
| Bilgileri düzelt | İstenen alanları yazar; kategori sorularındaki cevaplar da güncellenir. |
| Mükerrer kayıt | Kaydı silinenlere taşır. Silme sebebi "Talep #n: mükerrer kayıt (asıl kayıt #m)" olur. Gerekirse kayıt penceresinden geri alınabilir. |
| Görseli değiştir | Yeni bağlantıyı yazar. Eski görselin dosya adı işlem geçmişinde kalır, dosyanın kendisi sunucudan silinmez. |
| Kaydı sil | Kaydı silinenlere taşır; sebep olarak talebin açıklaması yazılır. |

Her uygulama İşlem Geçmişi'ne iki satır yazar: kayıttaki değişiklik ("Proje taşıma", "Kategori düzeltme", "Düzenleme",
"Silme"; açıklamasında "Talep #n") ve "Talep uygulandı". Talep açma, geri çekme ve red de kayda bağlı olarak yazılır
(**Talep açma**, **Talep geri çekme**, **Talep reddi**). Kayıt penceresinin **İşlem geçmişi** bölümünde de görünürler.

## Kaydı başka projeye taşıma

Süperadmin ve sahip, kayıt penceresindeki **Projeye taşı** düğmesiyle bir kaydı talep beklemeden de taşıyabilir. İsterse
hedef kategoriyi seçer ve bir sebep yazar. Talepteki "Projeyi değiştir" ile aynı işlem yapılır:

- **Kayıt numarası değişmez** (#1234 yine #1234). Kaydın iç anahtarı, eklenme tarihi, bekleme süresi, onay durumu,
  onaylayan kişi, yorumlar ve geçmiş olduğu gibi kalır.
- **Görsel değişmez.** Telegram görselleri tek klasörde durur; dosya taşınmaz ya da yeniden adlandırılmaz. Eski
  OneDrive / Excel aktarımından gelen ve proje klasöründen bulunan görsellerin yolu, taşımadan önce kayda sabitlenir.
  Böylece görsel hedef projedeki aynı adlı başka bir dosyaya kaymaz.
- **Kategori** hedef projenin kataloğuna göre denetlenir. Kaydın kategorisi hedef projede tanımlı değilse taşıma durur ve
  hedef projenin kategorilerinden birini seçmeniz istenir.
- Kayıt **onay bekliyorsa** eski projenin "Yeni kanıt" bildirimleri kapanır, hedef projenin proje adminlerine yeni
  bildirim gider. Onaylı kayıt için bildirim üretilmez; onay korunur.
- Kayıt Telegram botuyla gönderildiyse ve son 30 gün içindeyse, ekleyene isteğe bağlı bir not gider: "#1234 kaydın OF
  projesinden PA projesine taşındı. Kayıt numarası ve görsel değişmedi." Formdaki kutuyu kaldırırsanız not gitmez.
- Eski projenin kullanıcıları kaydı artık görmez, hedef projenin kullanıcıları görür. Sayaçlar, raporlar, Excel çıktısı ve
  API kaydın yeni projesini kendiliğinden kullanır; yeniden hesaplanacak bir şey yoktur.

## Hata düzeltmesi: Düzenle ile kategori değişimi

Kayıt penceresindeki **Düzenle** ile kategori değiştirilince yalnız kategori adı değişiyordu; kategori kodu eski kalıyordu.
Bu yüzden mükerrer kanıt denetimi eski kategoriye bakıyordu. Artık kategori adı, kodu ve türü birlikte yazılır.

## Teknik notlar (operatör için)

- Yeni tablo: `talepler`. Sütunlar: `id`, `kayit_id`, `proje`, `tur`, `istenen_json`, `sebep`, `acan`, `acilis`, `durum`
  (`acik|yapildi|reddedildi|geri_cekildi`), `cozen`, `cozum_zamani`, `cozum_notu`, `uygulanan_json`, `kayit_surum`, `surum`.
  Dizinler: `ix_talep_durum`, `ix_talep_kayit`, `ix_talep_acan` ve aynı kayıtta aynı türden tek açık talep için kısmi
  tekil dizin `ux_talep_acik`. Kurulum bayrağı: `core_schema_250_talep` (`ayarlar` tablosunda).
- Bildirimler mevcut `mesaj_bildirimleri` tablosuna `tur='talep'` ile yazılır. Talep açılınca olay `talep:<id>:acik` ile
  bütün süperadmin ve sahiplere gider; sonuçta olay `talep:<id>:sonuc` ile açana gider.
- Yeni modüller: `app/talep.py` (tablo ve talep kuralları), `app/talep_web.py` (adresler ve sayfa), `app/kayit_islem.py`.
  `kayit_islem.py`, Düzenle / Onayla / Sil / Geri al uçlarının ve taleplerin ortak yardımcılarını tutar. Düzenle, Onayla ve
  Sil uçlarının davranışı değişmedi; yalnız gövdeleri bu ortak yardımcılara taşındı.
- Adresler: `/talepler`, `POST /kayit/<id>/talep`, `POST /talep/<id>/geri-cek|uygula|reddet|yapildi`,
  `POST /kayit/<id>/tasi`, `GET /talep/kategoriler.json`. API (`/api/v1`) değişmedi. Talepler tablosu API'nin SQL
  görünümlerine açık değildir.

## Koordinatör için

**README cümlesi:**
Yanlış girilmiş kayıtlar için proje adminleri kayıt penceresinden düzeltme talebi açar (proje, kategori, kişi/üye bilgisi,
mükerrer, görsel, silme ya da diğer). Süperadmin bu talepleri **Düzeltme talepleri** sayfasından tek tıkla uygular ya da
not yazarak reddeder; kaydı doğrudan başka projeye de taşıyabilir. Taşımada kayıt numarası, onay ve görsel korunur.

**KURULUM §13 paragrafı:**
2.5.0 düzeltme talepleri (aynı indirme + güncelleme yolu; `.env` değişmez, yeni ayar yok): güncelleme veritabanına
yalnız `talepler` tablosunu ekler (bayrak `core_schema_250_talep`; mevcut kayıtlara dokunulmaz). Güncellemeden sonra
kontrol: `cd /opt/kanit-paneli && runuser -u kanit -- .venv/bin/python -c "import sqlite3;print(sqlite3.connect('file:data/panel.db?mode=ro',uri=True).execute(\"select deger from ayarlar where anahtar='core_schema_250_talep'\").fetchone())"`
→ `('1',)`. Kullanım: proje admini kaydı açıp **Düzeltme talebi aç** der; süperadmin **Yönetim → Düzeltme talepleri** sayfasından
(açık talep sayısı Yönetim düğmesinde rozet olarak görünür) **Uygula** / **Reddet** der. Süperadmin kayıt penceresindeki **Projeye
taşı** ile talep beklemeden de taşıyabilir. Taşımada kayıt numarası, tarih, onay ve görsel değişmez; kayıt onay bekliyorsa
hedef projenin proje adminlerine bildirim gider. Tarayıcı önbelleği için gerekirse Ctrl+F5.

**TEST_SONUCLARI satırı:**
2.5.0-B düzeltme talepleri ve projeye taşıma (`python3 -m pytest -q tests --deselect tests/test_paket_manifesti.py` →
**772 passed**, B dalında; `test_setup_fail2ban_sahte_dizin` dört ekibin paylaştığı makinede yük altında bir kez düştü, tek başına geçer): yeni `tests/test_v250_b.py` 31 test. Kapsananlar:
- şema ve bayrak, bayraksız canlı veritabanında tablonun kurulması;
- taşımada numara, anahtar, tarih, ilk görülme, onay ve görsel alanlarının korunması; mutlak yollu eski görselin taşımadan
  sonra açılması; aynı adlı dosyalar varken eski OneDrive görselinin sabitlenmesi;
- hedef proje onaycılarına yeniden bildirim, eski bildirimlerin kapanması, Telegram taşıma notu (isteğe bağlı);
- geçersiz kategori ve proje reddi; doğrudan taşımanın yalnız süperadmin ve sahipte olması; Düzenle ile kategori kodu ve
  türünün yazılması;
- talep açma yetki matrisi (yalnız okuma 403; onay, düzenleme ve silme yetkisi olan açabilir; başka proje 403); her türden
  tek açık talep (409); geri çekmeyi yalnız açanın yapması;
- yedi talep türünün uygulanması; /talepler formunda Telegram kutusu işaretsizken taşıma notunun gitmemesi; değer
  değiştirilerek uygulanan talepte açana gerçek sonucun bildirilmesi; geçersiz bağlantı ve görülemeyen asıl kayıt reddi; çift çözümde 409; red notunun zorunlu
  olması; kayıt sürümü değişince 409 ve hiçbir şeyin yazılmaması; uygulama hatasında talebin açık kalması;
- proje kullanıcısının talep çözememesi (403); sahibin de çözebilmesi;
- açılış bildirimlerinin süperadmin ve sahiplere, sonuç bildiriminin açana gitmesi (kayıt artık onun projesinde olmasa da;
  kayıt ayrıntısı verilmeden; okundu işaretlenebilir); başlık rozeti ve `/bildirim.json` alanı `talep_acik`;
- kayıt penceresinde talepler ve geçmiş; `ONAYSIZ_GORUNUM=gizle` ile sızıntı olmaması;
- işlem adları (panel ve panel.js), denetim satırları; `/api/v1` ve SQL görünümlerinin etkilenmemesi; yardımcıların
  Flask'sız çalışması.

Chromium senaryosu `tests/talep_tarayici.js` şu akışı dener: proje admini kayıt penceresinden "Projeyi değiştir" talebi
açar; süperadminin Yönetim düğmesindeki talep rozeti sayfa yenilenmeden 1 olur (başlık 1366 px'te tek satırda kalır); süperadmin /talepler'de Uygula der; rozet 0 olur ve kayıt
PA'ya geçer. Ekran görüntüleri 1366 px ve 390 px boyutlarındadır; yatay taşma yoktur. 2.4.2 kodunda (517ad8d) Düzenle ile
kategori kodu testi (`'hgst' != 'dds'`) ve taşıma / talep uçları (404) başarısız olur.

**_REQUIRED_APP_FILES eklemeleri** (`deploy/update-support.py`): `"talep.py"`, `"talep_web.py"`, `"kayit_islem.py"`.
Yeni statik ve şablon dosyaları: `app/static/talep.js`, `app/static/talep.css`, `app/templates/talepler.html`.

**Ortak dosyalardaki küçük ekler:**
- `db.py`: `talep.ensure_schema` ve bayrak.
- `panel.py`:
  - kayit_duzenle / _kt_uygula / _delete_state gövdeleri `kayit_islem`'e taşındı;
  - kayıt JSON'una talep alanları eklendi;
  - `_bildirim_hedef` içine `talep:` yönlendirmesi eklendi;
  - `/bildirim.json` yanıtına `talep_acik` eklendi;
  - dosya sonunda `talep_web.kaydet`.
- `bildirim_gecmisi.py`: `tur='talep'` satırları proje süzgecinden muaf; okundu işaretleme de bu satırları kapsar. Bu
  satırlarda kaydın personel, kategori, tarih, ekleyen ve onay bilgisi boş döner.
- `base.html`:
  - açık talep sayısı rozeti "Yönetim" düğmesinde ve "Düzeltme talepleri" satırında (yalnız süperadmin ve sahip;
    ayrı üst menü bağlantısı yok, başlık tek satırda kalır);
  - Yönetim menüsünde "Düzeltme talepleri" girişi (Takım A'nın "Firma" başlığı altına);
  - `yonetim_aktif` listesine `talepler`.
- `kayitlar.html`: `talep.js` ve `talep.css`.
- `panel.js`:
  - işlem adları;
  - `kp:kayit-acildi` ve `kp:kayit-yenile` olayları;
  - zil türü `talep`;
  - rozet güncellemesi.
- `stil.css`: talep sayı rozetinin (`.talep-sayi-rozet`) tek kuralı.
