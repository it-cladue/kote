# Kanıt Paneli 2.5.5 (L) — Başka panel personel bazında veri çekebilir

## Ne değişti

Panel başka bir panele bağlanacak; o panel her personelin kayıtlarını JSON olarak çekecek. Bunun için API'de eksik olan
üç şey eklendi. Var olan adresler, parametreler ve yanıt alanları aynen çalışır; bağlı sistemlerde bir şey değiştirmeniz
gerekmez.

- **Kişi listesi:** yeni adres `GET /api/v1/personeller`. Anahtarın gördüğü projelerdeki bütün personel kodlarını verir;
  her kişi için toplam, onaylı ve bekleyen kayıt sayısı, ilk ve son kanıt tarihi, hangi projelerde kaydı olduğu ve kategori
  başına sayılar (CVPS, DDS, … , "Manuel kayıt", "(boş)") gelir. Personeli boş kayıtlar en sonda "(boş)" satırında toplanır.
  Sayılar panelin **Rapor → Personel bazında kanıtlar** tablosuyla ("Tümü" dönemi) aynıdır. Her satırda hazır bir `sorgu`
  alanı vardır (ör. `personel=210`): karşı panel o kişinin kayıtlarını `/api/v1/kayitlar?` + `sorgu` ile birebir çeker.
  Personel kodu serbest yazıldığı için içinde virgül olan kodlar ("Ali, Veli") da doğru çekilir.
- **Bir kişinin kayıtları:** `GET /api/v1/kayitlar?personel=210`. Yalnız personel kodu **tam olarak** 210 olan kayıtlar gelir
  (21 ya da 2100 gelmez). Birden çok kişi: `personel=210&personel=280` ya da `personel=210,280` (tek istekte en çok 50 kişi).
  Personeli boş kayıtlar için `personel=__bos__`. Eski `q=` araması değişmedi; o hâlâ "içinde geçen" aramasıdır.
  Virgüllü yazım yalnız tek parametrede bölünür; parametre tekrarlanırsa her değer olduğu gibi alınır (virgül içeren kodlar
  için; `sorgu` alanı bunu hazır verir).
- **Başka tam eşleşen süzgeçler:** `uye_id`, `ana_uye_id`, `lead_id` (tam eşleşme), `tip` (`sessiz` ya da `telesekreter`),
  `kaynak` (`telegram`, `panel` ya da `excel`). Yanlış yazılan `tip` / `kaynak` değeri anlaşılır bir hata (400) verir.
  Hepsi proje, onay durumu, tarih ve kategori süzgeçleriyle birlikte kullanılabilir.
- **Yalnız bazı kişileri güncel tutmak:** sürekli çekim adresi `GET /api/v1/degisiklikler` artık `personel=` alır. Seçilen
  kişilerin yeni / değişen / silinen kayıtları gelir. Bir kaydın personeli başka birine değiştirilirse karşı panel bunu da
  görür (o kayıt "personel_disi" olarak bildirilir; karşı panel kendi tablosundan siler). Karşı panel izlediği **bütün**
  kişileri **tek** bir süzgeçli çekime koymalı (`personel=210,280,…`, en çok 50) ve o çekim için tek, ayrı bir imleç
  saklamalıdır. Kişi başına ayrı çekim açıp aynı tabloya yazmak yanlıştır: her çekim ötekinin kayıtlarını "personel_disi"
  bildirir ve karşı panel birbirinin kayıtlarını siler. 50'den fazla kişi ya da herkes için süzgeçsiz çekim kullanılır
  (API_KULLANIM.md §3.7 anlatır).
- **Kullanım kılavuzu kartı** (Yönetim → API anahtarları): uç tablosunda yeni `/api/v1/personeller` satırı ve kişi başı çekim
  notu var; PowerShell, curl ve Python örneklerine "tek personelin kayıtları" örneği eklendi.

Büyük/küçük harf: personel kodu panelde nasıl ayrı görünüyorsa API'de de öyledir ("Ali" ve "ali" Rapor sayfasında iki ayrı
satırdır; API'de de iki ayrı kişidir). Baş/son boşluk fark etmez.

## Karşı paneli kuracak kişiye verilecek örnekler

`https://panel.ornek` yerine panel adresini, `kp_…` yerine anahtarı yazın; anahtar her istekte
`Authorization: Bearer kp_…` başlığıyla gönderilir.

1. Kişi listesi: `https://panel.ornek/api/v1/personeller`
2. 210'un bütün kayıtları (500'er sayfa): `https://panel.ornek/api/v1/kayitlar?personel=210&adet=500&sayfa=1`
3. 210 ve 280'in kasım ayındaki onaylı kayıtları: `https://panel.ornek/api/v1/kayitlar?personel=210,280&durum=onayli&tarih1=2026-11-01&tarih2=2026-11-30`

Örnek kişi listesi yanıtı (kısaltılmış):

```json
{"ok": true, "toplam_kisi": 2, "sayfa": 1, "adet": 500, "sayfa_sayisi": 1,
 "suzgec": {"proje": [], "durum": "hepsi", "tarih1": "", "tarih2": ""},
 "personeller": [
   {"personel": "210", "bos": false, "sorgu": "personel=210", "toplam": 15, "onayli": 12, "bekleyen": 3,
    "ilk_tarih": "2026-10-02 09:14:00", "son_tarih": "2026-11-27 16:40:12", "projeler": ["OF", "PA"],
    "kategoriler": {"CVPS": 12, "DDS": 2, "Manuel kayıt": 1}},
   {"personel": "(boş)", "bos": true, "sorgu": "personel=__bos__", "toplam": 1, "onayli": 0, "bekleyen": 1,
    "ilk_tarih": "2026-11-09 10:00:00", "son_tarih": "2026-11-09 10:00:00", "projeler": ["OF"],
    "kategoriler": {"CVPS": 1}}
 ]}
```

Ayrıntılı başvuru: `sunucu/API_KULLANIM.md` (§3.2 süzgeçler, §3.7 sürekli çekim, §3.8 kişi listesi).

## Teknik not

- Şema, `.env`, ayarlar ve hız sınırı değişmez. Yeni Python bağımlılığı yok. API kapalıysa (`API_ACIK=0`) yeni adres de 404 döner.
- `/kayitlar` yanıtındaki `suzgec` yalnız verilen yeni süzgeçleri geri yazar (verilmezse eskisiyle birebir aynı alanlar).
  `/degisiklikler` yanıtına yalnız `personel` verildiğinde `suzgec` alanı eklenir.
- `/degisiklikler?personel=…`: süzgeç dışı kayıtlar, aynı zaman aralığında değişmişlerse, yalnız numara ve zamanla
  `kapsam_disi` içinde `neden: "personel_disi"` olarak gelir. Panel bir kaydın eski personelini saklamadığı için "personeli
  değişti" ile "hiç bu kişinin değildi" ayrılamaz; ikisi aynı biçimde bildirilir (karşı panel numara yoksa yok sayar).
  `limit` bu satırları da sayar.
- `/personeller`: silinmiş kayıtlar sayılmaz; "yalnız onaylı" anahtarda yalnız onaylılar sayılır (`durum` başka değerse
  `uyari` döner). `adet` 1–1000 (varsayılan 500). `personel` süzgecini de alır; `/kayitlar`'a özgü süzgeçleri (`kategori`,
  `kategori_basligi`, `q`, `ekleyen`, `uye_id`, `ana_uye_id`, `lead_id`, `tip`, `kaynak`) uygulamaz, verilirse `uyari` ile
  hangilerinin yok sayıldığını söyler.
- `personel`: tek parametre virgülden bölünür, tekrarlanan parametre bölünmez (virgül içeren kod: `personel=Ali%2C%20Veli&personel=`).
  `personel`, `uye_id`, `ana_uye_id`, `lead_id` değerleri artık kesilmez (eskiden 200 karakterde kesiliyordu; uzun kod
  eşleşmiyordu). Harf duyarsızlık Unicode kuralına göredir: `İ` ile `i` aynı sayılmaz (API_KULLANIM.md §3.2).
- Değişen dosyalar: `app/api.py`, `app/api_kilavuz.py`, `app/templates/_api_kilavuz.html`, `API_KULLANIM.md`.
- Testler: yeni `tests/test_v255_api_personel.py` (22 test: tam eşleşme 21/210/2100, kırpma, harf, `__bos__`, çoklu değer,
  50 sınırı, her yeni süzgeç tek başına ve proje / durum / tarih / kategori_basligi / q ile, 400 mesajları, proje kapsamı ve
  yalnız onaylı anahtar, `suzgec` yankısı, `/degisiklikler` imleçle sayfalama ve personel değişince `personel_disi`,
  `/personeller` sayıları = `/kayitlar` toplamları = `/personel-ozet donem=hepsi` satırları, sayfalama ve `adet` sınırı,
  başlıklar, günlük satırı, hız sınırı, belge ve kılavuz; virgüllü ve 250 karakterlik kodlar, `sorgu` alanıyla her satırın
  `/kayitlar` toplamına eşitliği, `/personeller?personel=` ve yok sayılan parametre uyarısı, tek akış belgesi). `tests/test_api_kilavuz_235.py` 11 uca ve yeni örneklere göre güncellendi.

## Koordinatör için

- **README giriş paragrafı (satır 3, en sondaki 2.5.4 cümlesinden sonra):** "**2.5.5** API'de personel bazında çekim:
  `GET /api/v1/personeller` kişi listesi ve sayıları, `/api/v1/kayitlar?personel=210` ve diğer tam eşleşen süzgeçler,
  `/api/v1/degisiklikler?personel=…` (`DEGISIKLIKLER_v2.5.5-L.md`)."
- **README §7, "Veri aktarımı (2.5.0, yalnız sahip)" paragrafının (satır 162) sonuna:** "2.5.5'ten itibaren yalnız bazı kişileri
  izleyen panel `GET /api/v1/degisiklikler?personel=210,280` ile tek süzgeçli akış tutabilir (bütün kişiler tek akışta, tek
  imleçle; API_KULLANIM.md §3.7)."
- **README §11, "**API (2.3.2).**" paragrafının (satır 226) sonuna:** "2.5.5: `/api/v1/personeller` (kapsamdaki personel kodları,
  sayıları ve her kişi için hazır `sorgu`) ve `/api/v1/kayitlar` için tam eşleşen `personel`, `uye_id`, `ana_uye_id`,
  `lead_id`, `tip`, `kaynak` süzgeçleri; ayrıntı API_KULLANIM.md §3.2, §3.7, §3.8." (README §8 "Liste karşılaştırma"dır, API
  cümlesi yoktur; oraya ekleme yapılmaz.)
- **KURULUM §13 paragrafı:** "2.5.5 (L) güncellemesi API'ye yalnız ekleme yapar: yeni `/api/v1/personeller` adresi ve
  `/api/v1/kayitlar` için tam eşleşen `personel`, `uye_id`, `ana_uye_id`, `lead_id`, `tip`, `kaynak` süzgeçleri. Şema,
  `.env` ve var olan anahtarlar değişmez; güncellemeden sonra yeni anahtar oluşturmak gerekmez. Denemek için:
  `curl -s -H "Authorization: Bearer kp_…" "https://<panel>/api/v1/personeller"`."
- **TEST_SONUCLARI satırı:** "2.5.5 (L): tests/test_v255_api_personel.py 22 passed; hedef küme (test_v255_api_personel,
  test_api_232, test_api_kilavuz_235, test_v250_e, test_personel_ozet_234, test_v252_guvenlik, test_sonqa_genel)
  180 passed; tam koşu (test_paket_manifesti hariç) 1104 passed, 2 deselected."
- **`_REQUIRED_APP_FILES`:** yeni uygulama modülü yok; ekleme gerekmez.
- **api_kilavuz değişiklikleri:** `UCLAR` 10 → 11 satır (`GET /api/v1/personeller`, personel-ozet satırından sonra);
  `/kayitlar` ve `/degisiklikler` satırlarının parametre metni yeni süzgeçleri anar (`/degisiklikler`: izlenen bütün kişiler
  tek akışta, tek imleçle); `/personeller` satırı `personel` ve `sorgu` alanını anar; `_api_kilavuz.html` notu `sorgu` alanını
  ve tek akışı anar; `HATALAR` 400 metni tip / kaynak /
  50 personel sınırını anar; PowerShell / curl / Python örneklerine tek personel çağrısı (`/api/v1/kayitlar?personel=210&adet=500`)
  ve curl'e `/api/v1/personeller` eklendi; sıra (PowerShell önce) aynı. `ORNEK_*` yanıtları değişmedi.
- `SURUM`, `DOSYA_DOGRULAMA.sha256`, README, KURULUM, TEST_SONUCLARI ve `deploy/update-support.py` dokunulmadı.
