# 2.5.1 (G) — İnceleme kilidi: biri incelerken ikinci kişi bekler

## Ne değişti?

Bir kaydın penceresi (Kayıtlar'da **Aç / Detay**, Bekleyen onaylar'da **Aç**, bildirimden ya da bağlantıdan açılan pencere)
açıldığında o kayıt, pencereyi açan kişi adına **kilitlenir**. Kilit sürdüğü sürece başka hiç kimse o kayıtla oynayamaz:
onaylayamaz, onayı kaldıramaz, düzenleyemez, kategorisini ya da görsel bağlantısını değiştiremez, silemez, geri alamaz, başka
projeye taşıyamaz, o kayda ait düzeltme talebini uygulayamaz. İkinci kişi kaydın **kimde olduğunu görür ve bekler**.

Neden: iki proje admini aynı kaydı aynı anda açıp biri onaylarken öteki düzenleyince (ya da biri silerken öteki onaylayınca)
kimin ne yaptığı karışıyordu. Artık "ilk açan inceler, ikinci bekler".

Kilidi kimler alır? Kaydın projesinde **onay, düzenleme ya da silme** hakkı olan herkes (proje adminleri), **süperadmin** ve
**sahip**. Yalnız görüntüleme hakkı olan kişi (Görüntüleyici) kilit almaz; onun pencereyi açması kimseyi bekletmez.

## İki onaycı için nasıl görünür?

1. **Ayşe** kaydı açar. Ayşe'nin ekranında hiçbir şey değişmez; düğmeler her zamanki gibi çalışır.
2. **Mehmet** aynı kaydı listede görür: satırda küçük sarı bir rozet vardır: **🔒 Ayşe Yılmaz inceliyor**
   (Kayıtlar ve Bekleyen onaylar sayfalarında; sayfa açılırken ya da "Sonuçları yenile" ile güncellenir).
3. Bekleyen onaylar'da kilitli satırın **Onayla** düğmesi soluk görünür (üzerine gelince "Bu kaydı şu an Ayşe Yılmaz inceliyor;
   bitince onaylayabilirsiniz" yazar). Mehmet yine de basarsa sunucu tekrar bakar: kilit sürüyorsa kayıt onaylanmaz, ekranın
   altında "Bu kaydı şu an Ayşe Yılmaz inceliyor; bitmesini bekleyin." yazar ve satır yerinde kalır; kilit bu arada kalktıysa
   onay normal çalışır.
4. Mehmet kaydı açarsa pencerenin üstünde sarı bir şerit görür:
   **"Bu kaydı şu an Ayşe Yılmaz inceliyor — kilitli. Bitince düğmeler açılır."**
   Onayla / Onayla ve sonraki / Onayı kaldır / Düzenle / Gyazo'ya dönüştür / Sil / Geri al / Projeye taşı düğmeleri **görünür ama
   basılamaz** (soluk). O, D ve Del kısayolları bir şey yapmaz, yalnız şeridi hatırlatır. Görsel, büyütme, ← → ile gezinme,
   **yorum / soru yazma** ve **Düzeltme talebi aç** serbesttir (bunlar kaydı değiştirmez).
5. Ayşe pencereyi kapatınca (ya da başka kayda geçince, sekmeyi kapatınca) kilit hemen bırakılır. Mehmet'in penceresi
   **en geç 10 saniye** içinde bunu fark eder, kilidi alır, kaydı tazeler ve yeşil şerit gösterir:
   **"Kilit kalktı, devam edebilirsiniz."** Düğmeler açılır; Mehmet onaylayabilir.

"Onayla ve sonraki" sıradaki bekleyen kaydı açarken o kayıt başkasındaysa **atlamaz**; kaydı açar, şerit görünür.
Bekleyen onaylar'daki **toplu onay** kilitli satırları atlar. Onay çubuğu önceden uyarır ("… (1 kayıt şu an başkası incelediği
için atlanacak.)"), sonunda da yazar: "N kayıt başkası incelediği için atlandı (Ayşe Yılmaz)".

Unutulan sekme: kilit, pencere açık ve sekme **görünür** olduğu sürece tarayıcı tarafından 30 saniyede bir tazelenir. Sekme
arka planda kalırsa ya da bilgisayar kapanırsa tazeleme durur ve kilit **90 saniye** sonra kendiliğinden düşer. Pencere açık ama
kişi **10 dakika** boyunca fareye / klavyeye dokunmazsa tazeleme yine durur; kilit 90 saniye sonra düşer. Kişi geri gelip fareyi
oynatınca kilit (kimse almadıysa) yeniden onda olur; bu arada başkası aldıysa onun şeridini görür.

Sekme kapanırken tarayıcı kilidi hemen bırakır. Tam o anda yolda olan bir tazeleme isteği kilidi yeniden kuramaz: 30 saniyelik
tazeleme yalnız kişinin **var olan** kilidini uzatır, yeni kilit açmaz (yeni kilidi yalnız pencereyi açmak, sekmeye geri dönmek ya
da hareketsizlikten sonra fareyi oynatmak açar).

Kilit alma / bırakma / tazeleme **İşlem Geçmişi'ne yazılmaz** (her pencere açılışı yüzlerce satır üretirdi).

## Kilidi kaldırma (yalnız süperadmin ve sahip)

Acil durumda (ör. kişi pencereyi açık bırakıp toplantıya gitti) süperadmin ve sahip şeritteki **Kilidi kaldır** düğmesini görür.
Onay penceresinden sonra kilit **kaldıran kişiye geçer** (pencere yenilenir, düğmeler onda açılır). İşlem Geçmişi'ne
**"İnceleme kilidini kaldırdı"** satırı yazılır (kim kaldırdı, kimin kilidiydi). Kilidi kaldırılan kişinin penceresi bir sonraki
tazelemede (en geç 30 sn) **"Kilidiniz <ad> tarafından kaldırıldı. Bu kaydı şu an <ad> inceliyor — kilitli."** der ve düğmeleri
kapanır; kaldıran kişi pencereyi kapatınca kilit ona geri döner ("Kilit kalktı, devam edebilirsiniz.").
Proje adminlerinde bu düğme yoktur; beklerler.

## İki ayar (yeniden başlatma gerekmez)

Yönetim → Çalışma ayarları → **Görünürlük** grubunda (ya da `python -m app.cli ayar AD DEGER`):

| Ayar | Varsayılan | Anlamı |
|---|---|---|
| `KILIT_NABIZ_SN` | 90 | Bu kadar saniye tazelenmeyen kilit yok sayılır (30–3600). |
| `INCELEME_KILIT_DK` | 10 | Pencerede bu kadar dakika fare / klavye hareketi yoksa kilit tazelenmez (1–240). |

Değişiklik bir sonraki istekte geçerlidir (pencereyi yeniden açan kişi yeni değeri alır).

## Sunucu koruması (asıl güvence)

Düğmeleri kapatmak yalnız kolaylıktır; asıl koruma sunucudadır. Başkasının taze kilidi varken şu uçlar **409** ve
`{"hata": "Bu kaydı şu an <ad> inceliyor; bitmesini bekleyin.", "kilit": {...}}` döner:
`/kayit/<id>/kt` (Onayla, Onayı kaldır, Bekleyen onaylar satır onayı ve "Geri al"), `/kayit/<id>/duzenle` (kategori dahil),
`/kayit/<id>/gyazo`, `/kayit/<id>/sil`, `/kayit/<id>/geri-al`, `/kayit/<id>/tasi`, `/talep/<id>/uygula` (projeye taşı, kategori,
bilgi, mükerrer, görsel, sil talepleri). Denetim `app/kayit_islem.py` yardımcılarının başındadır; düzeltme talebi ve panel aynı
koddan geçer. `/kayitlar/toplu-kt` kilitli kayıtları atlar (`kilitli`, `kilitli_adlar`, `kilitli_ids`).

Kayıt penceresi dışındaki iki yönetim aracı da kilide uyar:

- **Kategori temizliği** (Yönetim → Katalog → Kategori temizliği, süperadmin): Uygula, başkasının o an incelediği kayıtlara
  dokunmaz; sonuç kutusunda "N kayıt başkası incelediği için atlandı (adlar). İnceleme bitince temizliği yeniden uygulayın."
  yazar. İşlem Geçmişi satırı yalnız gerçekten değişen kayıtları sayar. Kilit kalkınca aynı seçimle yeniden Önizle + Uygula
  kalanları düzeltir (zaten düzelmiş kayıtlar yeniden değişmez).
- **Arşiv → İlişkilendir** (sahip): kayıt başkasındaysa görsel bağı değişmez; "#N: Bu kaydı şu an <ad> inceliyor; bitmesini
  bekleyin." iletisi çıkar. Sahip acilse önce kayıt penceresinden "Kilidi kaldır" der (İşlem Geçmişi'ne yazılır).

Bilerek kilide bakmayanlar: Telegram'da ekleyenin kendi düzeltmesi (aşağıda), Gyazo dönüşüm işinin arka planda bitirilmesi
(dönüşümü kilit sahibi ya da kilitten önce biri başlatmıştır; kayıt sürümü artar), API ve Excel çıktısı (yalnız okur),
veri aktarımı ve yorumlar (kaydın kendisini değiştirmez).

Yeni uçlar (oturum ister; POST'lar CSRF ister):
`POST /kayit/<id>/kilit` (al / tazele; gövdede `nabiz=1` ise yalnız var olan kendi kilidini tazeler), `GET /kayit/<id>/kilit` (durum), `POST /kayit/<id>/kilit-birak`
(sekme kapanırken `navigator.sendBeacon` ile; CSRF form gövdesinde `csrf` alanıyla, diğer formlarla aynı kural),
`POST /kayit/<id>/kilit-kaldir` (süperadmin / sahip; proje admini 403). `GET /kayit/<id>` JSON'unda
`kilit: {var, bende, kullanici_adi, ad, kalan_sn, ...}`, `kilit_olur`, `kilit_kaldirabilir` alanları vardır.

**Telegram:** botta kayıt onaylama ya da silme yolu **yoktur** (`/admin` komutları Telegram kullanıcılarını yönetir; satır içi
düğmeler yalnız kanıt ekleme ve ekleyenin kendi düzeltmesi içindir). Bu yüzden Telegram tarafında kilit denetimi gerekmedi.
Ekleyenin kendi onaylanmamış kaydını Telegram'dan düzeltmesi bilerek engellenmedi (onun cevapları kaybolurdu); bu düzeltme kaydın
sürüm numarasını artırdığı için o sırada kaydı inceleyen kişinin bir sonraki işlemi mevcut "Bu kayıt az önce değiştirildi;
yenileyin" uyarısını alır.

**API (/api/v1) ve Excel çıktısı** değişmedi: kilit almaz, kilide bakmaz, kilit bilgisi göstermez.

## İki tarayıcıyla nasıl denenir?

1. Aynı projede onay hakkı olan iki hesap hazırlayın (ör. `ayse`, `mehmet`). Biri normal pencerede, öteki gizli pencerede
   (ya da başka tarayıcıda) giriş yapsın.
2. Ayşe: Bekleyen onaylar → bir kaydın **Aç** düğmesi.
3. Mehmet: Bekleyen onaylar sayfasını açın → o satırda "🔒 Ayşe … inceliyor" rozeti. Satırdaki **Onayla** → alttaki ileti
   "…inceliyor; bitmesini bekleyin." Satırdaki **Aç** → sarı şerit, soluk düğmeler; klavyede `O` → kayıt onaylanmaz.
4. Ayşe pencereyi **Kapat** → Mehmet'in penceresinde 10 sn içinde yeşil "Kilit kalktı, devam edebilirsiniz." → **Onayla** çalışır.
5. Süperadmin hesabıyla 2–3. adımı tekrarlayın: şeritte **Kilidi kaldır** görünür; basınca İşlem Geçmişi'nde
   "İnceleme kilidini kaldırdı" satırı oluşur.

## Testler

- `tests/test_v251_g.py` (23 test): şema + bayrak (bayraksız canlı veritabanında tablo kurulur), al / nabız / bırak, bayat kilidin
  yok sayılması, görüntüleyicinin kilit almaması, ikinci kişiye kilit bilgisi ve onay / onay kaldırma / düzenleme / kategori /
  Gyazo / sil / geri al / taşı / talep uygula (kategori, görsel, bilgi, sil) uçlarında 409, kilit sahibinin kendi işlemleri,
  yorumun serbest olması, toplu onayda atlama iletisi (form ve JSON gövdesi), süperadmin ve sahibin kilidi kaldırması +
  İşlem Geçmişi, proje admininin 403'ü, ayarların yeniden başlatmasız okunması, liste satırlarındaki rozet, API ve Excel
  çıktısının etkilenmemesi, yardımcıların Flask'sız çalışması; kategori temizliğinin ve Arşiv eşlemenin kilitli kayda
  dokunmaması, nabzın bırakılmış / bayat kilidi yeniden kurmaması, Bekleyen onaylar'da kilitli satırın Onayla düğmesinin soluk
  çizilmesi.
- `tests/kilit_tarayici.js` (Chromium, iki ayrı tarayıcı oturumu): A açar → B rozeti görür, satır onayı 409 iletisini gösterir →
  B açar: şerit, kapalı ama görünür düğmeler, `O` ve `D` tuşları bir şey yapmaz, yorum alanı açık → A kapatır → B'nin şeridi
  10 sn civarında "Kilit kalktı" olur, düğmeler açılır → B onaylar. Ek adımlar: 390 px Kayıtlar tablosunda kilit rozeti
  satırı bozmaz (hücre genişlikleri ve satır yüksekliği ölçülür); nabız kilidi canlı tutar; hareketsizlikte nabız kesilir,
  fare oynayınca geri gelir; "Onayla ve sonraki" kilitli sıradaki kayda geçip şeridi gösterir; süperadmin "Kilidi kaldır"a
  basar, onay penceresini kabul eder, kilit sahibinin şeridi "Kilidiniz … tarafından kaldırıldı" olur ve düğmeleri kapanır
  (İşlem Geçmişi satırı Python tarafında denetlenir); toplu onay çubuğu "atlanacak" uyarısını, sonuç iletisi "1 kayıt başkası
  incelediği için atlandı (Ayşe Yılmaz)" yazar. Ekranlar 1366 ve 390 px, açık ve koyu tema: `/tmp/kanit-ekran/p251-G/`.
- Bilerek değiştirilen eski test: `tests/talep_tarayici.js` — proje admini talebi açtıktan sonra pencereyi kapatır; aksi hâlde
  (yeni kurala göre doğru olarak) süperadminin "Uygula"sı "…inceliyor; bitmesini bekleyin." alırdı.

## Koordinatör için

**README cümlesi** (§7, kayıt penceresi / onay akışı anlatımına):

> Bir kaydın penceresini açan onaycı kaydı kilitler: başkası o sırada onaylayamaz, düzenleyemez, silemez; listede
> "🔒 <ad> inceliyor" rozeti ve pencerede sarı şerit görür, pencere kapanınca (en geç 10 sn içinde) sıra ona geçer.
> Süperadmin ve sahip gerekirse "Kilidi kaldır" ile kilidi alır (İşlem Geçmişi'ne yazılır).

**KURULUM §13 paragrafı** (2.5.1):

> 2.5.1 (inceleme kilidi): güncelleme yalnız yeni `kayit_kilitleri` tablosunu ekler (mevcut tablolara dokunulmaz; bayrak
> `core_schema_251_kilit`). `.env`'e dokunmak gerekmez. İki yeni çalışma ayarı Yönetim → Çalışma ayarları → Görünürlük'tedir:
> `KILIT_NABIZ_SN` (90) ve `INCELEME_KILIT_DK` (10). Doğrulama: iki tarayıcıda aynı projenin iki onaycısıyla aynı kaydı açın;
> ikincide sarı "… inceliyor — kilitli" şeridi görünmeli, birinci pencereyi kapatınca 10 sn içinde "Kilit kalktı" yazmalı.
> Şemayı ve açık kilitleri salt okunur görmek için:
> `cd /opt/kanit-paneli && runuser -u kanit -- .venv/bin/python -c "import sqlite3;c=sqlite3.connect('file:data/panel.db?mode=ro',uri=True);print(c.execute('select * from kayit_kilitleri').fetchall(), c.execute(\"select deger from ayarlar where anahtar='core_schema_251_kilit'\").fetchone())"`
> Beklenen: sonda `('1',)`; baştaki liste şu an açık pencereleri gösterir (boş liste = kimse incelemiyor).

**TEST_SONUCLARI satırı:**

> 2.5.1-G (inceleme kilidi): yeni `tests/test_v251_g.py` 23 test (tarayıcı senaryosu `tests/kilit_tarayici.js`, iki oturum,
> 1366/390 px, açık/koyu) geçti; `tests/talep_tarayici.js` yeni kurala göre güncellendi (talebi açan pencereyi kapatır).

**`_REQUIRED_APP_FILES` eklemesi** (`deploy/update-support.py`): `"kilit.py"`.
Değişen statik / şablon dosyaları (paket bildirimine): `app/static/panel.js`, `app/static/bekleyen.js`, `app/static/kayit.css`,
`app/static/bekleyen.css`, `app/templates/_kayit_modal.html`, `app/templates/kayitlar.html`, `app/templates/bekleyen.html`,
`app/templates/kategori_temizligi.html`. Değişen Python dosyaları: `app/kategori_temizlik.py` ve `app/panel.py` (Arşiv eşleme)
dahil.
Yeni test dosyası: `tests/kilit_tarayici.js`.

**Şema bayrağı:** `core_schema_251_kilit` (db._ready içinde; `kilit.ensure_schema` göç sırasında yazar).

**Yeni ayarlar** (`.env` ya da Çalışma ayarları; `.env.example`'a isteğe bağlı eklenebilir):

- `KILIT_NABIZ_SN` — varsayılan `90` (30–3600; üstü sınıra indirilir).
- `INCELEME_KILIT_DK` — varsayılan `10` (1–240; üstü sınıra indirilir).

**İşlem Geçmişi kodu:** `kilit_kaldir` ("İnceleme kilidini kaldırdı"; iş olayı, teknik değil — süperadmin görür).
