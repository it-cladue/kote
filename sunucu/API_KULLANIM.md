# Kanıt Paneli API (2.3.2 – 2.5.5) — kullanım belgesi

Başka bir panel ya da sistem, Kanıt Paneli verisini **salt okunur** olarak bu API ile çeker. API kayıt ekleyemez,
değiştiremez, silemez; onay veremez. Tüm adresler `/api/v1/` ile başlar ve JSON döner.

Aşağıdaki örneklerde `https://panel.ornek` yerine kendi panel adresinizi, `kp_…` yerine size verilen anahtarı yazın.

**2.5.5:** başka bir panel personel bazında veri çekebilir: `GET /api/v1/personeller` kapsamdaki personel kodlarını ve
sayılarını verir (§3.8); `GET /api/v1/kayitlar?personel=210` bir kişinin kayıtlarını tam eşleşmeyle verir (§3.2);
`GET /api/v1/degisiklikler?personel=210` yalnız seçilen kişilerin değişikliklerini izler (§3.7). Eski parametreler ve yanıt
alanları aynen çalışır.

## 1. Anahtar oluşturma (süperadmin)

1. Panele süperadmin hesabıyla girin.
2. Üst menü **Yönetim → API anahtarları** (`/yonetim/api-anahtarlari`).
3. **API anahtarı oluştur** formu:
   - **Ad**: anahtarı kullanacak sistem (ör. "Rapor sunucusu"). Listede ve günlükte bu ad görünür.
   - **Proje kapsamı**: *Seçili projeler* (yalnız işaretlediğiniz projeler) ya da *Tüm projeler* (sonradan eklenen projeler de dahil).
   - **Yalnız onaylı kayıtlar** (varsayılan açık): açıkken API yalnız onaylanmış kayıtları görür. Kapalıysa bekleyenler de görünür.
     Silinmiş kayıtlar hiçbir koşulda görünmez.
   - **SQL sorgusu** (varsayılan kapalı): `/api/v1/sorgu` ucunu açar.
   - **Görsel indirme** (varsayılan kapalı): `/api/v1/gorsel/<id>` ucunu ve listelerdeki `gorsel_url` alanını açar.
   - **Son kullanma tarihi** (isteğe bağlı): anahtar o günün sonuna kadar geçerlidir.
4. **Anahtar oluştur**'a basın. Anahtar (`kp_` + 40 karakter) **yalnız bir kez** gösterilir: hemen kopyalayıp karşı sistemin gizli
   ayarına yazın. Panel anahtarın kendisini saklamaz (yalnız özeti ve tanıma için ilk 8 karakteri); kaybolursa iptal edip yenisini oluşturun.
5. Listede her anahtarın kapsamı, durumu (Etkin / İptal edildi / Süresi doldu), son kullanım zamanı ve IP'si, toplam istek sayısı görünür.
   **İptal et** düğmesi anahtarı hemen geçersiz kılar. Sayfanın altında son 50 istek listelenir.
6. Oluşturma ve iptal İşlem Geçmişi'ne yazılır ("API anahtarı oluşturma", "API anahtarı iptali").

## 2. Kimlik doğrulama

Her istekte başlık:

```
Authorization: Bearer kp_…
```

- Oturum çerezi kabul edilmez; tarayıcıda panele giriş yapmış olmak API'ye erişim sağlamaz. API yanıtları çerez yazmaz.
- Yanıt başlıkları: `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`.
- İstek gövdesi en çok 64 KB.
- Anahtarı adres çubuğuna/sorgu dizesine koymayın; yalnız başlıkta gönderin. Panel HTTPS ile yayındaysa yalnız `https://` kullanın.
- **Windows PowerShell:** `curl` yazınca PowerShell'in kendi komutu (Invoke-WebRequest) çalışır ve `-s` / `-H` için "Missing an argument for parameter 'SessionVariable'" hatası alırsınız. Ya `curl.exe` yazın ya da PowerShell'in kendi komutunu kullanın:

```powershell
$basliklar = @{ Authorization = "Bearer kp_…" }
Invoke-RestMethod -Uri "https://panel.ornek/api/v1/ozet" -Headers $basliklar
```

  2.5.4'ten itibaren JSON yanıtları `Content-Type: application/json; charset=utf-8` taşır; böylece Windows PowerShell 5.1 Türkçe karakterleri doğru çözer (eski sürümde `Invoke-RestMethod` çıktısında Türkçe harfler bozuk görünebilir; `curl.exe … -o dosya.json` ile dosyaya yazmak her sürümde doğrudur).

## 3. Uçlar

Tüm uçlarda kapsam uygulanır: anahtarın projeleri; "yalnız onaylı" açıksa yalnız onaylı kayıtlar; silinmiş kayıtlar her zaman hariç.
(2.5.0: `/degisiklikler` silinen kayıtları yalnız numara ve zamanla `silinenler` listesinde bildirir; bkz. §3.7.)
Ortak süzgeçler:

| Parametre | Anlamı |
|---|---|
| `proje` | Proje kodu; birden çok için tekrarlayın (`proje=OF&proje=PA`) ya da virgülle ayırın. Kapsam dışı proje → 403. Boş = anahtarın tüm projeleri. |
| `tarih1`, `tarih2` | `YYYY-AA-GG`; kanıt tarihi (`tarih`) bu aralıkta (iki uç dahil). Ters verilirse yer değiştirilir ve yanıtta `uyari` döner. |
| `tarihsiz=1` | Yalnız tarihi boş kayıtlar (tarih aralığıyla birlikte kullanılamaz). |

### 3.1 `GET /api/v1/ozet`

Parametreler: `proje`, `tarih1`, `tarih2`.

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/ozet?proje=OF&tarih1=2026-11-01&tarih2=2026-11-30"
```

Yanıt: `toplam`, `onayli`, `bekleyen`, `reddedilen` (2.6.3); `projeler` (proje bazlı toplam/onaylı/bekleyen/reddedilen); `kategori_tip` (kategori × tip çaprazı:
toplam, onaylı); `ekleyenler` (ekleyen bazlı ilk 50: `ekleyen_id`, `ekleyen_ad`, toplam, onaylı); `suzgec`.

### 3.2 `GET /api/v1/kayitlar`

Parametreler: `proje`, `durum` (`onayli` | `bekleyen` | `reddedilen` | `hepsi`; varsayılan `hepsi`; "yalnız onaylı" anahtarda her zaman `onayli`),
`kategori` (büyük/küçük harf duyarsız tam eşleşme), `ekleyen` (ad parçası ya da Telegram kimliği), `tarih1`, `tarih2`, `tarihsiz`,
`q` (personel, üye ID, ana üye ID, lead ID, link, açıklama, ekleyen adı, kategoride arar — Kayıtlar sayfasıyla aynı),
`sayfa` (1'den başlar), `adet` (1–500, varsayılan 100). Sıralama: kanıt tarihi yeni → eski.
(2.5.1) Her kayıtta ek alan `kategori_basligi`: panelin gösterdiği başlık — katalog kategorisinin adı (yazım farkı olsa da, ör.
`BTAGSZ` → `btagsz`) ya da katalogda olmayan yazımlarda `"Manuel kayıt"`; kategorisiz kayıtta `null`. `kategori` alanı kayıttaki
yazımı olduğu gibi verir; `kategori` süzgeci de eskisi gibi bu yazıma uygulanır.
(2.5.1) Ek süzgeç `kategori_basligi`: panelin başlık kuralı — katalog adı ya da kodu o kategorinin bütün yazımlarını (harf/boşluk
farkı, kod eşleşmesi) verir; `__manuel__` (ya da `Manuel kayıt`) katalogda olmayan bütün yazımları, `__bos__` kategorisizleri.
Katalogda olmayan başka bir değer sıfır kayıt döndürür. **Dikkat:** `/api/v1/personel-ozet` sütunları başlıkla sayar; oradaki bir
sayının kayıtlarını çekmek için `kategori=` değil `kategori_basligi=` kullanın. `kategori=` yalnız kayıttaki yazıma eşit olanları
verdiği için sayılar farklı çıkabilir (ör. `kategori=DDS` kodu `dds` olan "Eski Sessiz" kaydını almaz, `kategori_basligi=DDS` alır).
Bir kaydın `ETag`'i (`/api/v1/kayit/<id>`) başlığı da içerir: katalogda kategori adı değişince eski önbellek yeniden yüklenir.

(2.5.5) **Tam eşleşen süzgeçler** — `q` parça aramasıdır (`q=21` personeli 210 ya da 2100 olanı, üye ID'si 4421 olanı da
bulur); aşağıdakiler ise yalnız değeri **birebir aynı** olan kayıtları verir. Hepsi birbiriyle ve diğer süzgeçlerle (`proje`,
`durum`, `tarih1`/`tarih2`/`tarihsiz`, `kategori`, `kategori_basligi`, `q`, `ekleyen`) **VE** ile birleşir. Değerin baş/son
boşluğu (istekte de kayıtta da) yok sayılır. Verilen süzgeçler yanıttaki `suzgec` içinde geri yazılır.

| Parametre | Anlamı |
|---|---|
| `personel` | Personel kodu. Birden çok kişi için tekrarlayın (`personel=210&personel=280`) ya da **tek** parametrede virgülle ayırın (`personel=210,280`); en çok **50** değer (fazlası 400). Parametre tekrarlanırsa değerler **olduğu gibi** alınır, virgülden bölünmez: virgül içeren bir kod (ör. `Ali, Veli`) yalnız böyle istenir, tek kod için boş ikinci parametreyle: `personel=Ali%2C%20Veli&personel=`. En kolayı `/personeller` satırındaki hazır `sorgu` alanını kullanmaktır (§3.8). Değer kesilmez (uzun kodlar da birebir aranır). Büyük/küçük harf **ayrıdır** (panelin Kayıtlar süzgeci ve `/personel-ozet` satırlarıyla aynı: `Ali` ve `ali` iki ayrı satırdır). `__bos__` = personeli boş kayıtlar. `suzgec.personel` liste olarak döner. |
| `uye_id`, `ana_uye_id`, `lead_id` | Tek değer, tam eşleşme, büyük/küçük harf duyarsız; `__bos__` = alanı boş kayıtlar. |
| `tip` | `sessiz` ya da `telesekreter` (harf duyarsız; kayıttaki `Sessiz` / `SESSIZ` yazımları da). Başka değer → 400. |
| `kaynak` | `telegram`, `panel` ya da `excel` (`excel` eski Excel aktarımının iki yazımını, `legacy_excel` ve `excel`, kapsar). Başka değer → 400. |
| `giris` | (2.6.2) Giriş tipi: `lead`, `gorselsiz`, `panel` ya da `gorsel` (harf duyarsız; anlamları aşağıdaki tabloda). Başka değer → 400. |

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/kayitlar?personel=210&adet=500"
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/kayitlar?personel=210&personel=280&proje=OF&durum=onayli&tip=sessiz&tarih1=2026-11-01"
```

Harf duyarsızlık (`uye_id`, `ana_uye_id`, `lead_id`, `tip`) Unicode kuralına göredir, Türkçe kurala göre değil: `İ` (noktalı büyük
İ) ile `i` aynı sayılmaz (`uye_id=id1` kayıttaki `İD1`'i bulmaz; `tip=SESSİZ` 400 döner). Değeri kayıttaki yazımıyla ya da Türkçe
harfsiz (`SESSIZ`, `sessiz`) gönderin.

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/kayitlar?proje=OF&kategori_basligi=__manuel__&adet=200"
```

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/kayitlar?proje=OF&durum=onayli&kategori=CVPS&tarih1=2026-11-01&adet=200&sayfa=1"
```

Yanıt: `{toplam, sayfa, adet, sayfa_sayisi, suzgec, kayitlar:[…]}`; her kayıt alanları için bkz. §4.

(2.6.2) **Giriş tipi süzgeci `giris`** — panelde Kayıtlar → Kategori listesinin sonundaki "Giriş tipi" grubunun karşılığıdır
(aynı SQL). Lead ID bir kategori değil giriş tipidir: Telegram botunda fotoğraf yerine Lead ID yazılarak eklenen kayıtlar
`kategori` ile değil `giris=lead` ile çekilir. Diğer bütün süzgeçlerle **VE** ile birleşir; verilen değer `suzgec.giris` içinde
geri yazılır. `/api/v1/personeller` bu parametreyi uygulamaz (§3.8).

| `giris=` | Kayıtlar | Veritabanı karşılığı |
|---|---|---|
| `lead` | Telegram'da Lead ID ile (görselsiz) eklenenler | `giris_tipi='yazili'` ve `kaynak` eski Excel değil (`legacy_excel` / `excel` hariç; eski Excel'in bağlantısız satırları da `yazili` yazılmıştır, onlar Lead ID kaydı değildir) |
| `gorselsiz` | Hiç görseli olmayanlar (Lead ID kayıtları, görselsiz panel kayıtları, bağlantısız eski Excel satırları) | `link`, `gorsel_dosya`, `file_id`, `gorsel2`, `gorsel2_dosya` hepsi boş ya da NULL |
| `panel` | Panelden **Kanıt ekle** ile eklenenler | `kaynak='panel'` |
| `gorsel` | Görselli kayıtlar (fotoğraf, Gyazo ya da başka bağlantı) | `gorselsiz`'in tersi: beş alandan en az biri dolu |

Karşılaştırmalarda baştaki ve sondaki boşluk, sekme, satır sonu ve NBSP kırpılır; `giris_tipi` ve `kaynak` harf duyarsız
karşılaştırılır (`kaynak=` süzgeciyle aynı). Yalnız boşluk ya da satır sonu içeren bir alan "boş" sayılır.

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/kayitlar?giris=lead&adet=500"
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/kayitlar?giris=gorselsiz&kaynak=panel&proje=OF&durum=bekleyen"
```

```powershell
$basliklar = @{ Authorization = "Bearer kp_…" }
$lead = Invoke-RestMethod -Uri "https://panel.ornek/api/v1/kayitlar?giris=lead&adet=500" -Headers $basliklar
$lead.kayitlar | Select-Object id, proje, personel, lead_id, tarih | Format-Table
```

### 2.6.0-P: Panelin personel kodu araması ve API `q`

Panelin Ara kutusundaki personel kodu kuralı API q'suna uygulanmaz; personel için personel= kullanın.

### 3.3 `GET /api/v1/kayit/<id>`

Tek kayıt ve yorumları (`yorumlar: [{kullanici, tur, metin, zaman}]`). Kapsam dışı ya da hiç olmayan kayıt için aynı 404 döner
(kaydın var olup olmadığı belli edilmez).

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/kayit/1234"
```

2.5.0: yanıt `ETag: W/"k<id>-s<surum>-y<yorum sayısı>"` taşır. Aynı değeri `If-None-Match` başlığıyla gönderirseniz kayıt
değişmediyse gövdesiz **304** döner (kayıt düzenlenince `surum`, yorum yazılınca yorum sayısı değişir). Bu yanıtlarda
`Cache-Control: private, no-cache` vardır; diğer uçlar `no-store` kalır.

### 3.4 `GET /api/v1/gorsel/<id>`

Yalnız "Görsel indirme" izinli anahtarlar (aksi hâlde 403). Kaydın görselini bayt olarak döner (sunucudaki dosya ya da Gyazo önbelleği).
Görsel yoksa 404. İkinci görsel için `?ikinci=1`.

```bash
curl -s -H "Authorization: Bearer kp_…" -o kayit-1234.jpg "https://panel.ornek/api/v1/gorsel/1234"
```

### 3.5 `POST /api/v1/sorgu`

Yalnız "SQL sorgusu" izinli anahtarlar (aksi hâlde 403). Gövde JSON:

```json
{ "sql": "SELECT … WHERE personel = ?", "parametreler": ["ayse"] }
```

```bash
curl -s -H "Authorization: Bearer kp_…" -H "Content-Type: application/json" \
  -d '{"sql":"SELECT proje, count(*) AS adet FROM kayitlar GROUP BY proje"}' \
  "https://panel.ornek/api/v1/sorgu"
```

Yanıt: `{sutunlar:[…], satirlar:[[…],…], satir_sayisi, kesildi, sure_ms}`; kesildiyse ayrıca `neden: "satir"` ya da `neden: "boyut"`.

**Kurallar**

- Yalnız tek bir `SELECT` (ya da `WITH … SELECT`, `VALUES`) ifadesi. Sondaki tek `;` kabul edilir; `;` sonrasında metin (başka ifade,
  yorum) varsa 400.
- Okunabilen tablolar (anahtarın kapsamına göre süzülmüş görünümler):
  - `kayitlar`: `id, proje, kategori, kategori_code, kategori_mode, personel, uye_id, ana_uye_id, lead_id, tip, tarih, kt, kt_kim,
    kt_zaman, ekleyen_id, ekleyen_ad, link, link_turu, aciklama, kaynak, giris_tipi, ilk_gorulme, guncelleme, red, red_kim,
    red_zaman, red_neden` (red sütunları 2.6.3; anlamları §4) — silinmişler yok;
    "yalnız onaylı" anahtarda yalnız `kt=1`.
  - `yorumlar`: `id, kayit_id, kullanici, tur, metin, zaman, yanit_id` — yalnız kapsamdaki kayıtların yorumları.
  - `kategoriler`: `code, label, mode`. (2.5.2) Anahtar tüm projeleri kapsamıyorsa yalnız kapsamdaki projelere bağlı (etkin) kategoriler görünür; `GET /api/v1/kategoriler` ile aynı kural.
  - `tg_kullanicilar`: `id, username, first_name, onayli, engelli` — tüm projeleri gören ("Tümü", yalnız onaylı olmayan) anahtarda
    tam liste; diğer anahtarlarda yalnız kapsamdaki kayıtları ekleyen Telegram kullanıcıları.
- Başka her şey reddedilir (403): panel kullanıcıları, ayarlar, işlem geçmişi, Telegram kuyrukları, `sqlite_master`, `main.` ile
  doğrudan tablo okuma, PRAGMA, ATTACH, her türlü yazma, `WITH RECURSIVE`, tablo döndüren işlevler (`json_each`, `pragma_*`),
  `sqlite_` önekli bilgi işlevleri (`sqlite_version()` vb.). İzin verilmeyen tablo var olsa da olmasa da (sütun adı yanlış olsa bile) aynı 403 döner.
- En çok **1000 satır** ve toplam **8 MB** değer döner; hangisi önce dolarsa orada kesilir, `kesildi: true` ve `neden: "satir"` ya da
  `neden: "boyut"` olur. Daha fazlası için `LIMIT`/`OFFSET` ya da `WHERE id > ?` ile sayfalayın.
- Tek bir değer (metin/blob) en çok **64 KB** olabilir; aşan değer üreten sorgu 400 `neden: "boyut"` alır.
- Sorgu en çok 5 saniye çalışır; aşarsa durdurulur (400, `neden: "sure"`).
- Sunucu genelinde aynı anda en çok `API_SORGU_ESZAMANLI` (varsayılan 2) sorgu çalışır, bir anahtarla aynı anda yalnız 1 sorgu.
  Fazlası beklemeden 429 alır (`neden: "es_zamanli"` ya da `"es_zamanli_anahtar"`, `Retry-After: 2`); birkaç saniye sonra yeniden deneyin.
- Sonuçtaki sonsuz/NaN sayılar (ör. `1e999`) JSON'da geçerli olmadığı için `null` döner.
- Parametreler `?` ile verilir (en çok 100; metin, sayı ya da null). Değerleri SQL metnine eklemek yerine parametre kullanın.
  64 bit aralığı dışındaki tam sayı, NaN/sonsuz ve geçersiz Unicode (eşi olmayan vekil karakter) 400 `neden: "girdi"` alır.
- Hata yanıtlarında `neden` alanı: `yetki`, `sure`, `sutun`, `sozdizimi`, `parametre`, `tek_ifade`, `yalniz_select`, `girdi`, `boyut`, `diger`.

**Örnek sorgular**

1. Bu personel bu ay kaç CVPS (onaylı):

```sql
SELECT count(*) AS cvps
FROM kayitlar
WHERE personel = ? AND kategori = 'CVPS' AND kt = 1
  AND tarih >= strftime('%Y-%m-01', 'now', 'localtime')
```

```bash
curl -s -H "Authorization: Bearer kp_…" -H "Content-Type: application/json" \
  -d "{\"sql\":\"SELECT count(*) AS cvps FROM kayitlar WHERE personel = ? AND kategori = 'CVPS' AND kt = 1 AND tarih >= strftime('%Y-%m-01','now','localtime')\",\"parametreler\":[\"ayse\"]}" \
  "https://panel.ornek/api/v1/sorgu"
```

2. Bu ay personel × kategori dağılımı:

```sql
SELECT personel, kategori, count(*) AS adet, sum(kt) AS onayli
FROM kayitlar
WHERE tarih >= strftime('%Y-%m-01', 'now', 'localtime')
GROUP BY personel, kategori
ORDER BY adet DESC
```

3. Sessiz / telesekreter oranı ve yorumlu kayıt sayısı (proje bazlı):

```sql
SELECT k.proje,
       sum(k.tip = 'sessiz') AS sessiz,
       sum(k.tip = 'telesekreter') AS telesekreter,
       count(DISTINCT y.kayit_id) AS yorumlu_kayit
FROM kayitlar k LEFT JOIN yorumlar y ON y.kayit_id = k.id
GROUP BY k.proje
```

### 3.6 `GET /api/v1/personel-ozet` (2.3.4)

Panelin **Rapor** sayfasındaki "Personel bazında kanıtlar" tablosu: personel (ya da ekleyen) × kategori (ya da tip) sayıları.
Silinmiş kayıtlar sayılmaz; anahtarın proje kapsamı uygulanır.

| Parametre | Değerler (varsayılan kalın) |
|---|---|
| `proje` | Tek proje kodu; boş = anahtarın tüm projeleri. Kapsam dışı → 403, birden çok proje → 400. |
| `donem` | `bugun` \| `hafta` (pazartesiden bugüne) \| **`ay`** (ayın 1'inden bugüne) \| `son30` \| `hepsi` \| `ozel` |
| `tarih1`, `tarih2` | `donem=ozel` ile `YYYY-AA-GG` (biri boş olabilir; ters verilirse yer değiştirilir, `uyari` döner). `donem` yokken tarih verilirse `ozel` sayılır. |
| `durum` | **`hepsi`** \| `onayli` \| `bekleyen` \| `reddedilen` (2.6.3). "Yalnız onaylı" anahtarda her zaman `onayli` (başka değer istenirse `uyari` döner). Reddedilen kayıtlar yalnız `reddedilen` durumunda sayılır; öteki durumlarda kişi toplamlarına girmez. `durum=reddedilen` iken kişi satırındaki `bekleyen` (ve Excel'deki Bekleyen) o kişinin reddedilen kayıt sayısıdır, `onayli` 0'dır. |
| `grup` | **`personel`** \| `ekleyen` (Telegram'dan ekleyen kişinin adı) |
| `sutun` | **`kategori`** \| `tip` |
| `kategori` | (2.3.5) Tek kategori adı; boş = tüm kategoriler. Büyük/küçük harf ve baş/son boşluk fark etmez (katalogdaki adla eşlenir), `(boş)` ya da `__bos__` = kategorisi boş kayıtlar. `sutun=kategori` ile yanıtta yalnız o sütun döner; `sutun=tip` ile o kategorinin tip sayıları. Bilinmeyen ad hata değildir: sıfır satır döner. Yanıttaki `filtre.kategori` uygulanan adı ya da `null` verir. |

Tanınmayan değer ya da hatalı tarih → 400 (`hata` alanında hangi parametre olduğu yazar).

Örnek (2.3.5): PA projesinde bu ay kim kaç CVPS eklemiş, Sessiz/Telesekreter ayrımıyla:

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/personel-ozet?proje=PA&donem=ay&kategori=CVPS&sutun=tip"
```

Panelde aynı süzgeçler `/rapor/personel`, `/rapor/personel.xlsx` ve `/rapor/personel.csv` adreslerinde de geçerlidir (`kategori` dahil).
Rapor sayfasındaki sayı ve kutu bağlantıları Kayıtlar listesini şu tam eşleşen parametrelerle açar: `personel`, `ekleyen_ad`,
`tip` (harf duyarsız), `kategori` (harf duyarsız; `__bos__` = boş) ve `silinmemis=1`; boş değer için `__bos__` yazılır.

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/personel-ozet?proje=OF&donem=ay&durum=hepsi&grup=personel&sutun=kategori"
```

Örnek yanıt (kısaltılmış):

```json
{
  "ok": true,
  "filtre": {"proje": "OF", "projeler": ["OF"], "donem": "ay", "durum": "hepsi", "grup": "personel", "sutun": "kategori",
             "tarih1": "2026-11-01", "tarih2": "2026-11-26"},
  "donem": {"kod": "ay", "ad": "Bu ay", "tarih1": "2026-11-01", "tarih2": "2026-11-26", "etiket": "Bu ay (01.11.2026 – 26.11.2026)"},
  "sutunlar": ["ARK", "DDS", "DDT", "HGST", "PRCST", "LPST", "CVPS", "btagsz", "30gün", "S.ARK"],
  "satirlar": [
    {"personel": "ALI.K", "bos": false, "toplam": 14, "onayli": 10, "bekleyen": 4, "onay_orani": 71,
     "sutunlar": {"ARK": 2, "DDS": 5, "DDT": 0, "HGST": 7, "PRCST": 0, "LPST": 0, "CVPS": 0, "btagsz": 0, "30gün": 0, "S.ARK": 0}},
    {"personel": "(boş)", "bos": true, "toplam": 1, "onayli": 0, "bekleyen": 1, "onay_orani": 0, "sutunlar": {"ARK": 1, "DDS": 0, "…": 0}}
  ],
  "toplam": {"toplam": 15, "onayli": 10, "bekleyen": 5, "onay_orani": 67, "sutunlar": {"ARK": 3, "DDS": 5, "HGST": 7, "…": 0}},
  "kisi_sayisi": 2,
  "kayit_sayisi": 15
}
```

- `sutunlar`: sütun adları; kategoride proje kataloğu sırası, sonra kayıtlarda geçen diğer katalog adları, (2.5.1) katalogda
  olmayan bütün yazımlar tek `"Manuel kayıt"` sütununda, boş kategori `"(boş)"` en sonda (büyük/küçük harf farkı olan adlar ve
  katalog kodu yazılmış kayıtlar kategorinin sütununda birleşir). `kategori=__manuel__` (ya da `Manuel kayıt`) yalnız bu sütunu
  verir. Bir sütunun kayıtları `/api/v1/kayitlar?kategori_basligi=<sütun adı ya da __manuel__ / __bos__>` ile çekilir
  (`kategori=` ham yazıma eşit olanları verir; sayılar farklı olabilir). Tipte en çok kullanılandan aza.
- `satirlar`: toplam çoktan aza, eşitse ada göre. Personeli (ya da ekleyeni) boş kayıtlar `"personel": "(boş)"`, `"bos": true`.
- "Bugün" ve dönem sınırları sunucunun takvim günüdür (panelle aynı). Tarih süzgeci kanıt tarihine (`tarih`) uygulanır; tarihsiz kayıtlar yalnız `donem=hepsi` ile sayılır.

#### 3.6.1 Durumlar: `durumlar=1` (2.3.7)

`durumlar=1` eklenirse yanıtta, panelin Rapor sayfasındaki **Durumlar** bölümüyle aynı hesapla bir `durumlar` nesnesi döner
(aynı süzgeçler: `proje`, `donem`, `tarih1`/`tarih2`, `durum`, `grup`, `sutun`, `kategori`). Ek parametre:

| Parametre | Değerler (varsayılan kalın) |
|---|---|
| `durumlar` | `1` (ya da `evet`, `true`) = ekle; boş, `0` (ya da `hayir`, `hayır`, `false`) = ekleme (yanıt 2.3.5 ile aynı). Başka değer → 400. |
| `esik` | **`50`** \| `75` \| `100` — "ortalamanın altında" sınırı (ortalamanın yüzdesi). Başka değer → 400. `durumlar=1` ile `filtre.esik` de döner. |

Kurallar (kişi = sonuçtaki satır; `grup=ekleyen` ise ekleyen):

- **Ortalama**: sütun toplamı ÷ dönemde en az bir kaydı olan kişi sayısı; genel ortalama = kayıt sayısı ÷ kişi sayısı.
- `ortalama_alti`: sütun ortalaması en az 2 iken `sayi < ortalama × esik/100`; en az 3 kişi ve birden çok dolu sütun varken toplamda da (`sutun: null`).
- `hic_eklemedi`: sütun ortalaması en az 3 iken o sütunda 0 kayıt.
- `dusus`: önceki dönemde en az 3 kayıt ve bu dönem en az %30 az; önceki dönemde kaydı olup bu dönem hiç olmayanlar (`sayi: 0`, `degisim_yuzde: -100`).
  Önceki dönem: `bugun` → dün; `hafta` → geçen haftanın aynı günleri; `ay`, `son30`, `ozel` → başlangıçtan hemen önceki eşit uzunlukta pencere;
  `hepsi` ve başlangıçsız özel aralıkta karşılaştırma yoktur (`onceki_donem: null`).
- `bekleyen`: yalnız `durum=hepsi` iken; toplam en az 5 ve bekleyen oranı en az %30 (`yuzde` = bekleyen oranı).
- `one_cikan`: toplam en az 5 ve genel ortalamanın 1,5 katı; ayrıca her sütunun en yükseği (en az 5 ve ortalamanın 2 katı).
- Kişi sayısı 2'nin altındaysa kıyaslı gruplar (`ortalama_alti`, `hic_eklemedi`, `one_cikan`) boştur ve `kiyas_notu` dolar.
- Personeli ya da kategorisi boş kayıtlar ortalamaya katılır ama ayrıca listelenmez. Sıralama en kötüden başlar.
- `yuzde`: sayının ortalamaya oranı (yüzde, tam sayı); `degisim_yuzde`: önceki döneme göre değişim (yüzde, eksi = düşüş).
- Bu liste bakılacak yerleri gösterir, bir performans değerlendirmesi değildir.

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/personel-ozet?proje=OF&donem=ay&durumlar=1&esik=50"
```

Örnek yanıt (yalnız `durumlar`; `donem=ozel` ile 10 günlük bir aralık, her grupta yalnız ilk öğe gösterildi, `sayi` ve `kisi_sayisi` gerçek değerdir):

```json
"durumlar": {
  "esik": 50, "kisi_sayisi": 5, "kayit_sayisi": 75, "genel_ortalama": 15.0,
  "ortalamalar": {"30gün": 0.0, "ARK": 2.0, "CVPS": 8.4, "DDS": 0.4, "DDT": 0.0, "HGST": 4.2, "LPST": 0.0, "PRCST": 0.0, "S.ARK": 0.0, "btagsz": 0.0},
  "kiyas": true, "kiyas_notu": null,
  "onceki_donem": {"tarih1": "2025-03-01", "tarih2": "2025-03-10", "kayit_sayisi": 102},
  "gruplar": [
    {"kod": "ortalama_alti", "baslik": "Ortalamanın altında", "sayi": 3, "kisi_sayisi": 2, "ogeler": [
      {"kisi": "210", "sutun": "ARK", "sayi": 0, "ortalama": 2.0, "yuzde": 0, "onceki": null, "degisim_yuzde": null,
       "aciklama": "210, ARK kategorisinde ortalamanın yarısından az kayıt ekledi (0 / ort. 2,0 · %0)"}, …]},
    {"kod": "hic_eklemedi", "baslik": "Hiç eklemedi", "sayi": 1, "kisi_sayisi": 1, "ogeler": [
      {"kisi": "273", "sutun": "HGST", "sayi": 0, "ortalama": 4.2, "yuzde": 0, "onceki": null, "degisim_yuzde": null,
       "aciklama": "273 bu dönemde hiç HGST eklemedi (ort. 4,2)"}]},
    {"kod": "dusus", "baslik": "Önceki döneme göre düşüş", "sayi": 4, "kisi_sayisi": 4, "ogeler": [
      {"kisi": "190", "sutun": null, "sayi": 0, "ortalama": null, "yuzde": null, "onceki": 12, "degisim_yuzde": -100,
       "aciklama": "190: bu dönem hiç kayıt yok (önceki dönem 12)"}, …]},
    {"kod": "bekleyen", "baslik": "Onay bekleyeni yüksek", "sayi": 2, "kisi_sayisi": 2, "ogeler": [
      {"kisi": "210", "sutun": null, "sayi": 3, "ortalama": null, "yuzde": 38, "onceki": null, "degisim_yuzde": null,
       "aciklama": "210: onay bekleyen oranı yüksek (3 / 8 · %38)"}, …]},
    {"kod": "one_cikan", "baslik": "Öne çıkanlar", "sayi": 2, "kisi_sayisi": 1, "ogeler": [
      {"kisi": "280", "sutun": "CVPS", "sayi": 20, "ortalama": 8.4, "yuzde": 238, "onceki": null, "degisim_yuzde": null,
       "aciklama": "280, CVPS kategorisinde en çok kaydı ekledi (20 / ort. 8,4 · %238)"}, …]}
  ]
}
```

Beş grup her zaman bu sırayla döner (boş grupta `ogeler: []`); bir grupta en çok 500 satır verilir, `sayi` tüm sayıdır. `ortalamalar` katalogdaki her kategoriyi içerir; dönemde kaydı olmayan kategoriler `0.0` ile döner.

### 3.7 Dış panel için sürekli çekim (2.5.0)

Başka bir panel / veritabanı bu paneldeki kayıtları kendi tablosunda **güncel** tutmak istiyorsa bütün listeyi her seferinde
çekmez; yalnız değişenleri çeker. Dört uç vardır (hepsi aynı Bearer anahtarı, aynı kapsam ve IP izin listesiyle):

| Uç | Ne verir | Parametre |
|---|---|---|
| `GET /api/v1/degisiklikler` | Son çekimden bu yana eklenen / değişen kayıtlar (tam kayıt, **bütün yorumlarıyla**), silinenler ve kapsam dışına çıkanlar | `sonra` (bir önceki yanıttaki `sonraki_imlec`; boş = baştan), `limit` (1–500, varsayılan 200), `proje`, `personel` (2.5.5; aşağıya bakın) |
| `GET /api/v1/yorumlar` | Yorumlar, numara sırasıyla (yorumlar yalnız eklenir; değişmez, silinmez). Yalnız şu an kapsamdaki kayıtların yorumları: eşitleme için değil, toplu okuma için | `sonra_id` (son alınan yorum no; 0 = baştan), `limit` (1–1000, varsayılan 500), `proje` |
| `GET /api/v1/projeler` | Kapsamdaki projeler: `kod`, `ad`, `renk`, `sira`, `aktif` | — (ETag'li; değişmediyse 304) |
| `GET /api/v1/kategoriler` | Kategoriler: `kod`, `ad`, `mod`, `aktif`, `projeler` (açık olduğu proje kodları) | — (ETag'li) |

`/degisiklikler` yanıtı:

```json
{"ok": true,
 "eklenen_guncellenen": [{"id": 1234, "proje": "OF", "kategori": "CVPS", "personel": "P123", "onayli": true, "tarih": "2026-11-20 14:05:00",
                          "guncelleme": "2026-11-27 10:15:02", "surum": 3, "silindi": false, "gorsel2": null, "ek_not": null,
                          "cevaplar_json": null, "kategori_code": "cvpsz", "giris_tipi": "resim", "ilk_gorulme": null, "...": "...",
                          "yorumlar": [{"id": 88, "kayit_id": 1234, "kullanici": "lider1", "tur": "soru", "metin": "Üye no doğru mu?",
                                        "zaman": "2026-11-27 09:58:10", "yanit_id": null}]}],
 "silinenler": [{"id": 1180, "silme_zamani": "2026-11-27 10:14:40", "guncelleme": "2026-11-27 10:14:40", "surum": 5}],
 "kapsam_disi": [{"id": 1201, "guncelleme": "2026-11-27 10:13:00", "neden": "onay_kaldirildi"}],
 "sonraki_imlec": "MjAyNi0xMS0yNyAxMDoxNTowMnwxMjM0", "devam": false, "adet": 3, "gecikme_sn": 5}
```

Kurallar:

- **İmleç** (`sonraki_imlec`) kaydın son değişiklik zamanı (`guncelleme`) ile numarasından (`id`) kurulur; içine bakmayın, olduğu gibi
  saklayıp bir sonraki istekte `sonra=` ile geri gönderin. Sayfalama OFFSET değil imleçle olduğundan çekim sırasında eklenen ya da
  düzenlenen kayıt atlanmaz, iki kez sayılmaz; düzenlenen kayıt yeniden (yeni `surum` ile) gelir.
- `devam: true` ise hemen bir sonraki sayfayı isteyin; `false` olunca o turu bitirin. Boş sayfada `sonraki_imlec` aynı kalır.
- **Son 5 saniye** (`gecikme_sn`) içinde değişen kayıtlar o çekimde verilmez, bir sonrakinde gelir: aynı saniyede geç biten bir yazım
  böylece kaçmaz.
- `guncelleme` şunlarda değişir: düzenleme, onay / onay kaldırma, silme / geri alma, görsel bağlama, **yeni yorum**. `surum` yalnız kaydın
  kendisi değişince artar.
- **Yorumlar** her kayıtla birlikte `yorumlar` listesinde (o kaydın bütün yorumları) gelir; yeni yorum kaydı yeniden getirir. Yorumları
  `id` ile ekle-ya-da-güncelle yapın. Böylece kapsama sonradan giren kaydın (ör. "yalnız onaylı" anahtarda onaydan önce yazılmış sorular,
  geri alınan silme, projesi değişen kayıt) eski yorumları da kaybolmaz. `/yorumlar?sonra_id=` ucu yalnız **şu an** kapsamdaki kayıtların
  yorumlarını verir ve imleci geçtiği yorumlara geri dönmez; eşitlemede onu kullanmayın.
- **Silinenler** (`silinenler`): panelde silinen kayıt (yumuşak silme). Kendi tablonuzda silin ya da "silindi" diye işaretleyin. Geri
  alınan kayıt yeniden `eklenen_guncellenen` içinde (`silindi: false`) gelir.
- **Kapsam dışı** (`kapsam_disi`): yalnız "yalnız onaylı" anahtarda, onayı kaldırılan kayıt (`neden: "onay_kaldirildi"`). Kendi
  tablonuzdan çıkarın. Hiç onaylanmamış bekleyen kayıtlar bu anahtara hiç görünmez. (2.5.5) `personel` süzgeciyle ayrıca
  `neden: "personel_disi"` gelir (aşağıya bakın); aşağıdaki (§3.7.1) Python örneği ikisini de siler.
- Kayıt başka bir projeye taşınır ve anahtarın kapsamından çıkarsa artık gelmez; böyle bir durum için ara sıra (ör. haftada bir) tam
  karşılaştırma yapın ya da sunucuda `disa-aktar` paketini alın.
- **(2.5.5) Personel süzgeci** (`personel`, `/kayitlar`'daki gibi: tekrarlanabilir ya da virgüllü, en çok 50, tam eşleşme,
  `__bos__` = personelsiz): yalnız bazı kişileri tutan bir panel içindir. Seçilen kişilerin kayıtları her zamanki gibi
  `eklenen_guncellenen` / `silinenler` / `kapsam_disi` içinde gelir. Aynı dönemde değişen **başka kişilerin** kayıtları yalnız
  numarayla `kapsam_disi` içinde `neden: "personel_disi"` olarak gelir (içerikleri verilmez). Bu sayede bir kaydın personeli
  sizin süzgecinizden başka birine değiştirilirse de haberiniz olur: tablonuzda o numara **varsa silin, yoksa yok sayın**.
  Personeli sizin kişinize değiştirilen kayıt da tam kayıt olarak gelir. (Panel kayıtların eski personelini saklamadığı için
  "personeli değişti" ile "hiç sizin kişiniz değildi" ayrılamaz; ikisi de `personel_disi` gelir.) Süzgeçli istekte
  yanıtta ayrıca `suzgec: {"personel": [...]}` döner; `limit` bu satırları da sayar.
- **Süzgeçli akış kendi imlecini tutar.** `personel` (ya da `proje`) süzgeciyle çeken istemci `sonraki_imlec`'i o süzgeç için ayrı
  saklamalıdır: süzgeçli ve süzgeçsiz çekimler aynı imleci paylaşırsa, süzgeçli turda geçilen başka kişilerin kayıtları süzgeçsiz
  kopyada hiç gelmez.
- **Kişi başına ayrı akış açmayın: tek süzgeçli akış kullanın.** İzlediğiniz **bütün** kişileri tek bir akışa koyun
  (`personel=210,280,…`, en çok 50) ve o akış için **tek** imleç tutun. 50'den fazla kişi ya da herkes izleniyorsa süzgeçsiz
  akışı kullanın. İki ayrı süzgeçli akış (ör. biri `personel=210`, biri `personel=280`) **asla aynı tabloya** yazmamalıdır: her
  akış ötekinin kayıtlarını `personel_disi` olarak bildirir ve yukarıdaki "varsa silin" kuralıyla birbirinin kayıtlarını siler;
  ayrıca her akış sistemdeki bütün değişiklikleri baştan tarar. Kişi listesini değiştirdiğinizde (yeni kişi eklediğinizde ya da
  çıkardığınızda) o tek akışı boş imleçle (`sonra=`) baştan başlatın ya da süzgeçsiz akışa geçin. `proje` süzgecinde başka projelerin kayıtları hiç gelmez (yukarıdaki proje taşıma notu geçerlidir).
- Saatler sunucunun yerel saatidir (İstanbul), `YYYY-AA-GG SS:DD:ss`.

#### 3.7.1 Örnek: 5 dakikada bir çekim (Python)

Bu betik imleci `imlec.json` dosyasında saklar; zamanlayıcıyla (cron / Görev Zamanlayıcı) 5 dakikada bir çalıştırın. `kaydet`,
`sil` ve `yorum_kaydet` işlevlerini kendi veritabanınıza yazacak biçimde doldurun (birincil anahtar: `id`; "ekle ya da güncelle").
Yorumlar kayıtla birlikte geldiği için ayrı bir yorum imleci gerekmez. Yalnız bazı kişileri izliyorsanız (2.5.5) aynı betikte
`iste(...)` çağrısına `personel="210,280"` ekleyin ve imleci o süzgece ait bir anahtarda saklayın (ör. `imlec["kayit:210,280"]`;
başlangıç sözlüğüne de bu anahtarı ekleyin ya da `imlec.get("kayit:210,280", "")` kullanın); tek süzgeçli akış kuralı için yukarıya bakın.

```python
import json, os, time
import requests

TABAN = "https://panel.ornek"
BASLIK = {"Authorization": "Bearer kp_ANAHTARINIZ"}
IMLEC_DOSYASI = "imlec.json"


def kaydet(kayit):          # kendi tablonuza: INSERT ... ON CONFLICT(id) DO UPDATE (ya da ON DUPLICATE KEY UPDATE)
    print("ekle/güncelle", kayit["id"], kayit["surum"])


def sil(kayit_id):          # kendi tablonuzda silin ya da silindi=1 yapın
    print("sil", kayit_id)


def yorum_kaydet(yorum):    # id'ye göre ekle ya da güncelle (aynı yorum kayıtla birlikte yeniden gelebilir)
    print("yorum", yorum["id"], yorum["kayit_id"])


def iste(yol, **parametre):
    for deneme in range(5):
        r = requests.get(TABAN + yol, headers=BASLIK, params=parametre, timeout=60)
        if r.status_code == 429:                       # dakikalık sınır: söylenen kadar bekle
            time.sleep(int(r.headers.get("Retry-After", "5")))
            continue
        r.raise_for_status()
        return r.json()
    raise RuntimeError("API sürekli 429 döndü")


imlec = json.load(open(IMLEC_DOSYASI)) if os.path.exists(IMLEC_DOSYASI) else {"kayit": ""}
while True:
    d = iste("/api/v1/degisiklikler", sonra=imlec["kayit"], limit=500)
    for k in d["eklenen_guncellenen"]:
        kaydet(k)
        for y in k["yorumlar"]:                        # kaydın bütün yorumları
            yorum_kaydet(y)
    for k in d["silinenler"] + d["kapsam_disi"]:
        sil(k["id"])
    imlec["kayit"] = d["sonraki_imlec"]
    json.dump(imlec, open(IMLEC_DOSYASI, "w"))         # her sayfadan sonra sakla: kesilirse kaldığı yerden sürer
    if not d["devam"]:
        break
```

Aynı istek curl ile:

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/degisiklikler?limit=500"
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/degisiklikler?limit=500&sonra=MjAyNi0xMS0yNyAxMDoxNTowMnwxMjM0"
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/yorumlar?sonra_id=0"
```

Çok büyük geçmişi ilk kez almak için sunucuda bir kez `disa-aktar` paketi alıp (ADMIN_KOMUTLARI.md → Veri aktarımı) veritabanınıza
yükleyebilirsiniz; ardından API çekimini **boş imleçle** başlatın. İlk tur kayıtları bir kez daha getirir ama "ekle ya da güncelle"
sayesinde yalnız güncellenir, çoğalmaz; sonraki turlar yalnız değişenleri getirir. Hız: dakikada 120 istek sınırında sayfa başına 500
kayıtla dakikada ~60.000 kayıt çekilir.

### 3.8 `GET /api/v1/personeller` (2.5.5)

Kapsamdaki **personel kodlarının listesi** ve sayıları. Başka bir panel kişileri buradan bulur, sonra her kişinin kayıtlarını
`/api/v1/kayitlar?personel=<kod>` ile çeker. Silinmiş kayıtlar sayılmaz; anahtarın proje kapsamı uygulanır.

| Parametre | Değerler (varsayılan kalın) |
|---|---|
| `proje` | Proje kodu; birden çok için tekrarlayın ya da virgülle ayırın. Kapsam dışı → 403. Boş = anahtarın tüm projeleri. |
| `durum` | **`hepsi`** \| `onayli` \| `bekleyen` \| `reddedilen` (2.6.3). "Yalnız onaylı" anahtarda her zaman `onayli` (başka değer istenirse `uyari` döner). Reddedilen kayıtlar yalnız `reddedilen` durumunda sayılır; öteki durumlarda kişi toplamlarına girmez. `durum=reddedilen` iken kişi satırındaki `bekleyen` (ve Excel'deki Bekleyen) o kişinin reddedilen kayıt sayısıdır, `onayli` 0'dır. |
| `tarih1`, `tarih2`, `tarihsiz=1` | `/kayitlar` ile aynı (kanıt tarihi; iki uç dahil). |
| `personel` | İsteğe bağlı: yalnız bu kişilerin satırları (`/kayitlar` ile aynı kural: tekrarlanabilir ya da virgüllü, en çok 50, `__bos__`). |
| `sayfa`, `adet` | Sayfa (1'den) ve sayfa başına kişi (1–1000, varsayılan **500**). |

Bu uç yalnız yukarıdaki parametreleri uygular. `/kayitlar`'a özgü süzgeçler (`kategori`, `kategori_basligi`, `q`, `ekleyen`,
`uye_id`, `ana_uye_id`, `lead_id`, `tip`, `kaynak`, 2.6.2'den beri `giris`) burada **uygulanmaz**; verilirse liste süzülmeden döner ve `uyari` hangi
parametrelerin yok sayıldığını söyler. O süzgeçlerle sayı için `/api/v1/kayitlar` kullanın.

```bash
curl -s -H "Authorization: Bearer kp_…" "https://panel.ornek/api/v1/personeller?proje=OF&durum=onayli"
```

Örnek yanıt:

```json
{"ok": true, "toplam_kisi": 3, "sayfa": 1, "adet": 500, "sayfa_sayisi": 1,
 "suzgec": {"proje": ["OF"], "durum": "onayli", "tarih1": "", "tarih2": ""},
 "personeller": [
   {"personel": "210", "bos": false, "sorgu": "personel=210", "toplam": 15, "onayli": 15, "bekleyen": 0,
    "ilk_tarih": "2026-10-02 09:14:00", "son_tarih": "2026-11-27 16:40:12", "projeler": ["OF"],
    "kategoriler": {"CVPS": 12, "DDS": 2, "Manuel kayıt": 1}},
   {"personel": "280", "bos": false, "sorgu": "personel=280", "toplam": 4, "onayli": 4, "bekleyen": 0,
    "ilk_tarih": "2026-11-03 10:00:00", "son_tarih": "2026-11-20 11:30:00", "projeler": ["OF"],
    "kategoriler": {"DDT": 4}},
   {"personel": "(boş)", "bos": true, "sorgu": "personel=__bos__", "toplam": 1, "onayli": 1, "bekleyen": 0,
    "ilk_tarih": null, "son_tarih": null, "projeler": ["OF"], "kategoriler": {"(boş)": 1}}
 ]}
```

- Sıra: `toplam` çoktan aza, eşitse koda göre; personeli boş kayıtlar (`"personel": "(boş)"`, `"bos": true`) her zaman **en
  sonda**. O grubun kayıtlarını `/kayitlar?personel=__bos__` verir.
- **`sorgu`**: satırın kayıtlarını birebir veren hazır sorgu parçası; `/api/v1/kayitlar?` + `sorgu` (gerekirse `&adet=500&sayfa=…`
  ekleyin). Kodu kendiniz URL'e yazmak yerine bunu kullanın: virgül içeren kodu (`"Ali, Veli"` →
  `personel=Ali%2C%20Veli&personel=`), boş grubu (`personel=__bos__`) ve özel karakterleri doğru verir. Satırları kendi
  tablonuzda `personel` ile değil (`personel`, `bos`) ikilisiyle (ya da `sorgu` ile) ayırın: personeli gerçekten `(boş)` yazılmış bir
  kişi de `"personel": "(boş)"`, `"bos": false` olarak görünebilir.
- Kodlar `/personel-ozet` satırlarıyla aynı gruplanır: baş/son boşluk yok sayılır, büyük/küçük harf ayrıdır. `donem=hepsi`
  ile `/personel-ozet` satırlarının `toplam` / `onayli` / `bekleyen` değerleri ve sıfır olmayan sütunları buradakiyle aynıdır.
- Bir satırdaki `toplam`, aynı süzgeçlerle `/api/v1/kayitlar?personel=<kod>` yanıtının `toplam`'ına eşittir; `kategoriler`
  içindeki her sayı `kategori_basligi=<başlık>` ile çekilen kayıtların sayısıdır (`Manuel kayıt` → `__manuel__`, `(boş)` →
  `__bos__`). Kategori anahtarları panelin başlığıdır (katalog adı, `Manuel kayıt` ya da `(boş)`); yalnız kaydı olanlar yazılır.
- `ilk_tarih` / `son_tarih`: kişinin en eski ve en yeni kanıt tarihi (tarihsiz kayıtlar katılmaz; hiç tarihli kaydı yoksa `null`).
  `projeler`: kişinin kaydı olan proje kodları.
- `toplam_kisi` bütün kişilerin sayısıdır (boş grup dahil); `sayfa_sayisi` kadar sayfa vardır.

**Başka panel için önerilen akış:** (1) `/api/v1/personeller` ile kodları alın; (2) her kişi için
`/api/v1/kayitlar?<sorgu>&adet=500&sayfa=1…` ile kayıtları çekin (birkaç kişiyi tek istekte de alabilirsiniz:
`personel=210,280`); (3) güncel tutmak için izlediğiniz **bütün** kişileri **tek** bir akışa koyun:
`/api/v1/degisiklikler?personel=210,280,…` (en çok 50 kişi, tek imleç, §3.7); herkesi ya da 50'den fazla kişiyi izliyorsanız
süzgeçsiz `/api/v1/degisiklikler` kullanın. Kişi başına ayrı akış açıp aynı tabloya yazmayın (§3.7: akışlar birbirinin kayıtlarını
siler).

## 4. Alan sözlüğü

(2.5.5) Alanlar değişmedi. `personel`, `uye_id`, `ana_uye_id`, `lead_id`, `tip` ve `kaynak` alanları artık `/kayitlar`'da aynı
adlı tam eşleşen süzgeçlerle de sorgulanabilir (§3.2).

| Alan (`/kayitlar` JSON) | SQL sütunu | Anlamı |
|---|---|---|
| `id` | `id` | Kayıt numarası (panelde `#id`). |
| `proje` | `proje` | Proje kodu (OF, PA, …). |
| `kategori` | `kategori` | Kanıt kategorisinin görünen adı: **CVPS**, DDS, DDT, HGST, PRCST, LPST, ARK, S.ARK, btagsz, 30gün … ("bu personel kaç CVPS" sorusu bu alandır). |
| — | `giris_tipi` | `resim` / `yazili` (bot), `panel` (panelden bağlantıyla eklenen kayıt). |
| `kategori_basligi` | — | (2.5.1) Panelde gösterilen başlık: katalog kategorisinin adı ya da `Manuel kayıt` (katalogda olmayan yazım: CD, DDST …); kategorisizse `null`. Veritabanında saklanmaz, her istekte katalogdan hesaplanır. |
| — | `kategori_code`, `kategori_mode` | Kategori kodu (ör. `cvpsz`) ve soru akışı türü (`tek_uye`, `ark_ana`, `ana_only`, `sessiz_tip`). |
| `tip` | `tip` | Yalnız sessiz_tip kategorilerinde (DDS, DDT): **`sessiz`** ya da **`telesekreter`**. |
| `personel` | `personel` | Kanıtın ait olduğu personel. |
| `uye_id`, `ana_uye_id`, `lead_id` | aynı | Üye / ana üye (arkadaş kategorilerinde) / lead kimlikleri. |
| `tarih` | `tarih` | Kanıt tarihi `YYYY-AA-GG SS:DD:ss`. |
| `onayli` (true/false) | `kt` (1/0) | Onay durumu. |
| `onaylayan`, `onay_zamani` | `kt_kim`, `kt_zaman` | Onaylayan panel kullanıcısı ve zamanı. |
| `ekleyen_id`, `ekleyen_ad` | aynı | Kanıtı ekleyen Telegram kullanıcısı (kimlik ve ad). Panelden eklenen kayıtta `ekleyen_id` = `panel:<kullanıcı>`, `ekleyen_ad` = panel kullanıcı adı. |
| `kaynak` | `kaynak` | Kaydın geldiği yer: `telegram` (bot), `panel` (2.3.6: panelden **Kanıt ekle**, kategori SMS), `legacy_excel` / `excel` (eski Excel aktarımı). |
| `link`, `link_turu` | aynı | Kanıt bağlantısı ve türü (ör. gyazo). Alan her kayıtta vardır ama boş olabilir: Telegram yazılı kaydında ve 2.5.4 sonrası panelden görselsiz eklenen SMS kaydında ikisi de `null` gelir; `/gorsel/<id>` bu kayıtlar için 404 döner. |
| `aciklama` | `aciklama` | Açıklama metni. |
| `yorum_sayisi` | — | Kayıttaki yorum sayısı. |
| `guncelleme` | `guncelleme` | 2.5.0: kaydın son değiştiği zaman (düzenleme, onay, silme, yeni yorum); `/degisiklikler` imleci bu alana göredir. |
| `surum` | — | 2.5.0: düzenleme sayacı; kayıt her değiştiğinde 1 artar (yorum artırmaz). |
| `gorsel_url` | — | Yalnız görsel izinli anahtarda: `/api/v1/gorsel/<id>` (görsel yoksa null). Yerel dosya, Gyazo, Snappark ve Teamzone kayıtlarında doludur; dış sitedeki görsel ilk istekte sunucuya kopyalanır. |

### 2.6.0-Q: Gyazo alanları (yalnız ekleme)

| Alan (`/kayitlar`, `/kayit/<id>` JSON) | Anlamı |
|---|---|
| `gyazo_durum` | `tamam`, `bekliyor`, `yukleniyor`, `hatali` (bağlantı açılmıyor), `yok` ya da `null` (eski kayıt, bilinmiyor). |
| `sunucu_kopyasi` | `true`: görselin kalıcı bir kopyası sunucuda var (yerel dosya ya da Gyazo sunucu kopyası). Kopyanın sunucudaki yolu verilmez. |

Mevcut alanların anlamı değişmedi. Veri aktarımı paketinde (`kayitlar.csv` / `kayitlar.jsonl`) aynı iki sütun en sona eklendi;
SQL dökümü değişmedi. `giris_tipi` artık `gyazo` da olabilir (Telegram'dan Gyazo bağlantısıyla gelen kanıt).
2.6.1: Telegram'ın varsayılan kanıt modu `gorsel` oldu (personel görsel gönderir, Gyazo'ya sunucu yükler); API alanları ve
anlamları değişmedi. Görselle gelen kayıt `gyazo_durum` `bekliyor` → `tamam` akışını izler.

### 2.6.3: Takım lideri reddi (yalnız ekleme)

Panelde kayıt **Reddet** ile reddedilebilir (geçersiz kanıt; silmeden ayrı, geri alınabilir). Reddedilen kayıt onay beklemez,
onaylı da değildir.

| Alan (`/kayitlar`, `/kayit/<id>`, `/degisiklikler` JSON) | SQL sütunu (`/sorgu` görünümü) | Anlamı |
|---|---|---|
| `reddedildi` (true/false) | `red` (1/0) | Takım lideri kaydı reddetti. `onayli` ile birlikte `true` olmaz. |
| `reddeden` | `red_kim` | Reddeden panel kullanıcısı (reddedilmemişse `null`). |
| `red_zamani` | `red_zaman` | Reddetme zamanı `YYYY-AA-GG SS:DD:ss`. |
| `red_nedeni` | `red_neden` | İsteğe bağlı neden (en çok 300 karakter). |

- `/kayitlar?durum=reddedilen` yalnız reddedilenleri verir; `durum=bekleyen` reddedilenleri **içermez**; `durum=hepsi`
  (varsayılan) reddedilenleri de içerir (silinmişler her zaman hariç). Tanınmayan durum → 400
  ("durum yalnız onayli, bekleyen, reddedilen ya da hepsi olabilir.").
- `/ozet`: `bekleyen` reddedilenleri saymaz; yeni `reddedilen` sayısı (genel ve proje başına) eklendi; `toplam` ikisini de içerir.
- `/personel-ozet` ve `/personeller`: reddedilen kayıt (silinen gibi) toplamlara ve onay oranına girmez; `durum=reddedilen`
  yalnız onları sayar.
- "Yalnız onaylı" anahtarlar etkilenmez: onaylı olmayan (bekleyen ya da reddedilen) kayıt bu anahtarlara hiç görünmez.
- Reddi geri alınan kayıt yeniden bekleyen olur; reddedilmiş kayıt onaylanınca red alanları boşalır. Her iki değişiklik
  `guncelleme`yi ilerletir, `/degisiklikler` kaydı yeniden verir.
- Veri aktarımı paketinde (`kayitlar.csv` / `kayitlar.jsonl`) `durum` alanı `reddedildi` değerini alabilir; `reddedildi`,
  `reddeden`, `red_zamani`, `red_nedeni` sütunları en sona eklendi (SQL dökümü değişmedi).

## 5. Hata kodları

Tüm hatalar `{"ok": false, "hata": "<Türkçe açıklama>", "kod": <HTTP kodu>}` biçimindedir.

| Kod | Ne zaman |
|---|---|
| 400 | Geçersiz parametre (tarih, `durum`, `adet`, `tip`, `kaynak`, `giris`, 50'den fazla `personel`), hatalı JSON gövde, SQL söz dizimi/süre/parametre hatası. |
| 401 | Anahtar yok, biçimi yanlış, geçersiz, iptal edilmiş ya da süresi dolmuş. |
| 403 | Kapsam dışı proje istendi; SQL ya da görsel izni yok; SQL sorgusu izin verilmeyen bir tabloya/işleme erişiyor. |
| 404 | Kayıt yok ya da kapsam dışı; görsel yok; bilinmeyen uç; API kapalı (`API_ACIK=0`). |
| 422 | Kaydın görsel dosyası bozuk ya da görsel değil (`/api/v1/gorsel`). |
| 405 | Uç bu yöntemle çağrılamaz (ör. `GET /api/v1/sorgu`). |
| 413 | Gövde 64 KB'den büyük. |
| 429 | Hız sınırı aşıldı ya da SQL sorgu kuyruğu dolu; `Retry-After` başlığı kaç saniye beklenmesi gerektiğini söyler. |
| 500 | Beklenmeyen hata; yanıttaki `kayit_no`'yu panel yöneticisine iletin. |

## 6. Hız sınırı ve günlük

- Anahtar başına dakikada en çok `API_DAKIKA_SINIRI` istek (varsayılan 120; kayan 60 saniyelik pencere). Aşılınca 429 ve `Retry-After`.
- Aynı IP'den dakikada 30'dan fazla geçersiz anahtar denemesi (64 KB'den büyük gövdeli kimliksiz istekler dahil) de 429 alır.
- `/sorgu` ucunda ayrıca eşzamanlılık sınırı vardır (bkz. §3 SQL kuralları: en çok 2 sorgu, anahtar başına 1).
- Her istek panelde günlüğe yazılır (anahtar, zaman, uç, IP, durum kodu, süre, satır sayısı); günlük 90 gün saklanır (eski satırlar
  saatte bir budanır).
- "Yalnız onaylı" anahtarda `durum=bekleyen`/`hepsi` istenirse yok sayılır ve yanıtta `uyari` alanı bunu söyler.

## 7. Sunucu ayarları (.env)

| Anahtar | Varsayılan | Anlamı |
|---|---|---|
| `API_ACIK` | `1` | `1`/`evet`/`acik`/`on`/`true`/boş: açık. Başka her değer (`0`, `kapali`, yazım hatası…) kapalı: tüm `/api/v1` adresleri 404 döner (anahtarlar silinmez). |
| `API_SORGU_ESZAMANLI` | `2` | `/api/v1/sorgu` için sunucu genelinde aynı anda çalışabilecek sorgu (1–6; geçersiz değer 2 sayılır). |
| `API_DAKIKA_SINIRI` | `120` | Anahtar başına dakikalık istek sınırı (1'den küçük ya da geçersiz değer 120 sayılır). |
