# Kanıt Paneli 2.6.3 — Kaydı reddetme (Reddet / Reddi geri al)

## Neden

Operatörün isteği (birebir): "onayla var da reddet yok onu da ekleyelim sisteme."

Panelde bir kayıt için Onayla / Onayı kaldır / Sil / Geri al vardı; takım lideri bir kanıtı "geçersiz" saymak istediğinde
silmek zorunda kalıyordu. Silme kaydı silinenlere taşır ve "neden geçersiz" bilgisini kayıtta tutmaz. 2.6.3 kalıcı, nedenli
ve geri alınabilir bir **RED** durumu ekler: reddedilen kayıt onay beklemez, onaylı da değildir; kaydın yerinde "Reddedildi"
olarak, reddedenin adı, zamanı ve isteğe bağlı nedeniyle durur.

## Ne değişti

**Veri modeli (yalnız ekleme).** `kayitlar` tablosuna `red INTEGER NOT NULL DEFAULT 0`, `red_kim TEXT`, `red_zaman TEXT`,
`red_neden TEXT`. Yeni kurulumda `SEMA`'daki `CREATE TABLE kayitlar` bu sütunlarla gelir; mevcut veritabanında ilk açılışta
`db._sema_263_red` (`_add_columns`) ekler ve `core_schema_263_red=1` bayrağını yazar (`_ready` bu bayrağı da arar). Mevcut
satırlar 0/NULL kalır; davranış değişmez. Kurallar: `kt=1` ile `red=1` birbirini dışlar; `silindi` bağımsızdır.

**"Bekleyen" tek tanım.** `app/db.py`: `BEKLEYEN_SQL = 'kt=0 AND silindi=0 AND red=0'` ve takma adlı biçim `bekleyen_sql('k')`.
`app/*.py`'deki bütün `kt=0 AND silindi=0` kullanımları bu tanıma bağlandı: koşul metni yalnız `db.py`'de yazılıdır; Kayıtlar
süzgeci, `hatirlatma.py`, `bekleyen.py`, `user_evidence.py`, `bot_yonetim.py` ve `panel.py` sayımları `db.BEKLEYEN_SQL`,
hatırlatma işaretleri `db.bekleyen_sql('k')` kullanır; bekleyen anlamındaki tekil `kt=0` kullanımları da (API `durum=bekleyen` ve `/ozet`, personel raporu, kanıt profili,
Telegram düzeltme koşulu, veri aktarımı `bekleyen` süzgeci, Excel kontrolü `bekleyen`) reddedileni dışlar. Böylece ana sayfa
kartı, menü sayısı, zil satırı, hatırlatmalar, Bekleyen onaylar ve özeti, Kayıtlar "Onay bekleyen" sekmesi ve API `/ozet`
kendiliğinden düşer.

**Sunucu.** `kayit_islem.red_uygula(c, r, v, kim, ip, sebep, bildirim_onay)` (kt_uygula / silme_durumu deseni): `_kilit` (başkası
inceliyorsa 409), reddetme yalnız `kt=0 AND silindi=0 AND red=0` kayıtta (onaylıda 400 "Onaylı kayıt reddedilemez; önce onayı
kaldırın.", silinmişte 400 "Silinen kayıt reddedilemez; önce geri alın."), `surum+1`, `guncelleme`, `kayit_bildirimlerini_kapat`,
`db.denetim_yaz` `reddet` (açıklama = neden) / `red_kaldir` (açıklama boş; kaldırılan red `eski` JSON'unda, İşlem Geçmişi ve
pencere geçmişi "Kaldırılan red nedeni: …" diye gösterir), `bot_bildirim.red_kuyruga` / `red_iptal`; neden 300 karaktere
kırpılır (`db.metin_temizle`). Durum zaten buysa `False` (değişiklik yok). `kt_uygula` `v=1` iken red alanlarını temizler; denetimde
işlem `onayla`, eski red bilgisi `eski` alanında JSON. Yeni rota `POST /kayit/<id>/red` (`@giris_gerekli`, `_kayit_al(kid,'kt')`,
`version_check`, `IslemHatasi` → 400/409), yanıt `{ok, red, degisiklik, damga}`. `toplu-kt` `deger=1` reddedilmiş kaydı onaylar
(red temizlenir); `deger=0` reddedilmişte "zaten" sayılır. Tek kayıt `/kt` de aynı kuralla durum zaten istenen gibiyse hiçbir
alan yazmaz (yanıtta `degisiklik: false`; reddedilmiş kayda `deger=0` artık `kt_kim` / `kt_zaman` doldurmaz, `onay_kaldir` satırı
üretmez). Reddedilmiş kayıt silinebilir; silme geri alınırsa red korunur; silinmişken reddi geri alma 400 "Silinen kaydın reddi
geri alınamaz; önce geri alın." (kural dolaylı yoldan aşılmasın).
`kayit_tasi` reddedilmiş kayıt için hedef projede yeni "Yeni kanıt" bildirimi üretmez. `bildirim_gecmisi` reddedilen kaydın
kayıt başına hatırlatma satırını gizler (onaylı / silinmiş gibi).

**Panel.** Kayıt penceresi (`_kayit_modal.html`, `panel.js`): onay yetkisi varken bekleyen kayıtta Onayla'nın yanında
**Reddet** (`.btn.uyari`, tehlike değil) → sayfa içi onay çubuğu, "Red nedeni (isteğe bağlı)" (300 karakter) → `POST
/kayit/<id>/red {deger:'1', sebep, surum}`. Reddedilmiş kayıtta **Reddi geri al** (`deger '0'`) ve **Onayla** (mevcut kt yolu);
onaylı kayıtta Reddet görünmez. Başlıkta "Reddedildi" rozeti (`#m-red`), onay özeti satırı "Reddeden: X · zaman" + varsa
"Neden: …". Liste / kart / galeri rozeti "Reddedildi" (`updateCard` `red` eylemini bilir; satırlarda `data-red`). Klavye **R** =
Reddet (yazı alanında değilken; ipucu satırında ve "?" yardımında; reddedilemeyen kayıtta gizli ve açıklayıcı bilgi verir).
Kayıt geçmişinde red satırı nedeniyle ("Neden: …"). Kayıtlar sekmeleri: **Reddedilen** (telefonda kısa ad "Red") Silinen'den
önce, sayacıyla; `durum=reddedilen` → `red=1 AND silindi=0`; "Excel (bu görünüm)" aynı süzgeç; 390 px'te beş sekme tek satır.
Bekleyen onaylar (`bekleyen.html` / `bekleyen.js`): her satırda küçük **Reddet**; mevcut `bo-onay` çubuğu neden alanıyla
genişletildi ("Evet, reddet"); başarıda satır kalkar, sayılar düşer, "Geri al" tostu reddi geri alır. **Toplu red yok.**
İşlem adları: `reddet` "Kaydı reddetti" / "Red", `red_kaldir` "Reddi geri aldı" / "Red geri alma"; İşlem Geçmişi örneği
"Örn. onayla, reddet, sil". Telegram kanıt profili (`user_evidence`) "Reddedilen" sayacı, sekmesi ve "Reddedildi" rozeti.
`ONAYSIZ_GORUNUM` `gizle` / `uyar`: reddedilen kayıt onaysızdır, kural aynen (yetkisizden gizlenir / uyarı şeridi).

**Telegram.** `bot_bildirim.red_kuyruga`: ekleyene "⛔ #N kaydın reddedildi." + varsa " Neden: …" (300, `_h` ile), `tur='red'`,
gecikme `toplama_saniye()` (onay gibi). `red_iptal`: red geri alınınca (ya da reddedilmiş kayıt onaylanınca) henüz gönderilmemiş
(`durum='bekliyor'`) `red` satırı silinir; gönderilmişse ek mesaj yok. `tg_hedef` / `yeni_mi` kuralları aynı. Anahtar
`BOT_RED_BILDIRIMI` (varsayılan 1; `BOT_ONAY_BILDIRIMI` / `BOT_SILME_BILDIRIMI` adlandırması) `ayarlar.py` Bildirimler grubunda,
Çalışma ayarları sayfasında ve `app.cli ayar --listele`'de. Bot: /son listesinde "⛔ reddedildi", reddedilen kayıtta Düzelt
düğmesi yok; `_duzeltilebilir` `red`'i reddeder, kaydetme UPDATE'i `AND COALESCE(red,0)=0`; metinler "onaylanmış, reddedilmiş
ya da silinmiş". `BILDIRIM_ONAY=1` iken red ve red geri alma öteki proje sorumlularına panel bildirimi (`discussion.red_notice`,
tür `red`, zilde "Red").

**Çıktılar ve raporlar.** `durum_metni`: Silindi > Reddedildi > Onaylı > Bekliyor; `tl_onay`: Silindi > Reddedildi > Onaylı > YOK.
Excel Kayıtlar sayfası: "Onay zamanı"ndan sonra **Reddeden, Red zamanı, Red nedeni** (30 → 33 sütun; Red zamanı Excel tarihi).
Proje özeti: "Takım lideri onayı YOK" toplamı reddedilenleri içermez, ayrı **"Reddedilen (raporlamada kullanılmaz)"** satırı
(YOK satırı son satır kalır). Dosya adındaki `ONAYSIZ-N` reddedilenleri saymaz. Çıktı sayfası Durum listesine "Reddedilenler" ve
sütun açıklaması. Personel raporu: temel koşula `red=0` (reddedilen, silinen gibi toplamlara ve onay oranına girmez);
`DURUMLAR`'a ('reddedilen', 'Reddedilen') → yalnız `red=1 AND silindi=0`; rapor sayfası, Excel raporu, API `/personel-ozet` ve
`/personeller` aynı. API: `_kayit_json` → `reddedildi`, `reddeden`, `red_zamani`, `red_nedeni`; `durum=reddedilen`; `bekleyen`
reddedileni dışlar; `hepsi` değişmez (reddedilenler dahil); `/ozet` `reddedilen` sayısı (genel ve proje başına); `/sorgu`
görünümüne `red, red_kim, red_zaman, red_neden`; "yalnız onaylı" anahtarlar etkilenmez. `api_kilavuz.py` örnekleri güncellendi.
Veri aktarımı: `durum` `reddedildi` değeri; `reddedildi` (bool), `reddeden`, `red_zamani`, `red_nedeni` CSV/JSONL'in sonunda
(README_VERI alan listesi otomatik; SQL dökümü değişmedi — `kategori_basligi` ile aynı gerekçe); `bekleyen` süzgeci reddedileni
almaz; `/degisiklikler` akışı alanları `_kayit_json` üzerinden taşır.

## Eşleme tablosu

| Karar | Yer |
|---|---|
| 1 Veri modeli | `app/db.py` `SEMA`, `RED_ALANLARI`, `_sema_263_red`, `_ready` (`core_schema_263_red`), `baglan` |
| 1 Kurallar (dışlama, 400'ler, onaylayınca temizleme, silme sonrası korunma) | `app/kayit_islem.py` `red_uygula`, `kt_uygula`, `_red_bilgisi`; `silme_durumu` değişmedi |
| 2 BEKLEYEN_SQL | `app/db.py` (koşul metni yalnız burada); `db.BEKLEYEN_SQL` kullanımları `hatirlatma.py` (4), `bekleyen.py` (4), `panel.py` (`_filtre_sql` 2 + sayımlar 3), `user_evidence.py` (2), `bot_yonetim.py` (1); `db.bekleyen_sql('k')`: `hatirlatma.py` (1); tekil: `api.py` `_suzgec` / `ozet`, `personel_ozeti.py`, `veri_aktarimi.py` `_kosul`, `excel_check.py` (`red=0` bütün modlarda), `bot.py` 2466; ayrıca `kategori_temizlik.py` sayımları |
| 3 Panel penceresi | `templates/_kayit_modal.html` (`#m-red`, R ipucu), `static/panel.js` (düğmeler, `recordAction` reddet / red-geri, `sayacGuncelle`, `applyCard`, `kisayolIzinleri`, R kısayolu, `sayfaIciOnay` `sebepUzunluk`/`uyari`, onay özeti, geçmiş), `static/kayit.css` |
| 3 Kayıtlar sekmeleri | `templates/kayitlar.html` (sekme, `durum` makrosu, `data-red`), `panel.py` `kayitlar` sayaçları, `_filtre_sql` |
| 3 Bekleyen onaylar | `templates/bekleyen.html`, `static/bekleyen.js`, `static/bekleyen.css` |
| 4 Rota ve adlar | `panel.py` `kayit_red`, `ISLEM_ADLARI` / `DENETIM_ADLARI`, `_denetim_ayrinti`, `BILDIRIM_TUR_ADLARI`; `templates/denetim.html`, `bildirimler.html` |
| 5 Telegram | `bot_bildirim.py` `red_acik`, `red_metni`, `red_kuyruga`, `red_iptal`; `ayarlar.py` `BOT_RED_BILDIRIMI`; `bot.py` `_son_kayitlar`, `_duzeltilebilir`, metinler, UPDATE koşulu; `discussion.py` `red_notice` |
| 6 Excel | `panel.py` `_cikti_degeri`, `CIKTI_ZAMAN_SUTUNLARI`, `CIKTI_DURUM_ADLARI`, sütun listesi, Proje özeti ("KT bekleyen" reddedileni saymaz); `templates/disa_aktar.html` |
| 6 Personel raporu | `personel_ozeti.py` `DURUMLAR`, `personel_ozeti` koşulu; `api.py` `personeller` |
| 6 API | `api.py` `KAYIT_ALANLARI`, `SQL_KAYIT_SUTUNLARI`, `_kayit_json`, `_suzgec`, `ozet`; `api_kilavuz.py` |
| 6 Veri aktarımı | `veri_aktarimi.py` `KAYIT_DOSYA_SUTUNLARI`, `KAYNAK_KAYIT_SUTUNLARI`, `_kayit_satiri`, `_kosul` |
| 7 Testler | `tests/test_v263_reddet.py`, `tests/v263_reddet_tarayici.js` |
| 8 Belgeler | `FIRMA_KILAVUZU.md`, `SAHIP_KILAVUZU.md`, `ADMIN_KOMUTLARI.md`, `API_KULLANIM.md`, bu dosya |

**`excel_check.py` 240 kararı:** Kanıt Kontrolü'nün `kt=bekleyen` seçeneği "onay bekleyen kayıtlarla karşılaştır" demektir.
Reddedilen kayıt takım liderinin geçersiz saydığı kanıttır; silinen kayıt gibi **hiçbir modda** (`hepsi`, `bekleyen`, `onayli`)
aday olmaz (`_candidate_rows` temel koşulu `silindi=0 AND red=0`). Yalnız reddedilmiş bir kayıtla eşleşen satırın sonucu "yok"
olur; Excel çıktısının "raporlamada kullanılmaz" ayrımıyla aynı ölçü. (İlk sürümde `hepsi` modunda aday oluyor ve "bulundu"
sayılıyordu; inceleme sonrası düzeltildi.)

**Kategori temizliği:** grup ve "değişecek" sayımları `red`'i okur; reddedilen kayıt "Bekleyen" sayılmaz, ekranda "+N
reddedilen" olarak ayrı görünür (önizleme damgası da bu sayıyı içerir). CLI tablosunun sütunları değişmedi (Bekleyen reddedileni
içermez).

## Sapmalar

- **Bildirim anahtarının yeri:** `BOT_ONAY_BILDIRIMI` / `BOT_SILME_BILDIRIMI` `ayarlar.py` KAYIT listesinde değil, yalnız
  `.env`'den okunuyor; "aynı grup" olmadığı için `BOT_RED_BILDIRIMI` Çalışma ayarları'nın **Bildirimler** grubuna eklendi
  (panelde, CLI'da ve `.env`'de değiştirilebilir). Onay / silme anahtarları taşınmadı.
- **Kaynak tarama istisnası:** Kayıtlar'ın `uyar` modundaki "aradığınız ID için onaylı kanıt yok; N onaysız kayıt" sayımı
  *onaysız* kayıtları sayar (bekleyen + reddedilen, kural aynen); bu satır `silindi=0 AND kt=0` biçiminde yazıldı ve yorumla
  işaretlendi (bekleyen anlamında değil).
- **Proje özeti satır sırası:** "Reddedilen" satırı "Takım lideri onayı YOK" satırından önce; mevcut okuyucular (ve testler)
  YOK satırını son satır olarak arar. Proje başına "KT bekleyen" sütunu reddedilenleri **saymaz** (panelin bekleyen ölçüsüyle aynı);
  sütun adı ve sayısı (4) değişmedi. Silinmiş onaysız kayıtlar bu sütunda eskisi gibi sayılır (durum=hepsi / silinen
  çıktılarında; 2.6.2 davranışı korundu).
- **Kayıt başına "U geri al":** pencerede Reddet sonrası 5 sn'lik "Geri al" tostu yok (pencerede "Reddi geri al" düğmesi
  hemen görünür); Bekleyen onaylar satırında "Geri al" tostu var (istenen buydu).
- **Ek (istenmedi, ucuz):** Telegram kanıt profili sayfasına "Reddedilen" sayaç / sekme / rozet; `/sorgu` SQL görünümüne
  red sütunları; `bildirim_gecmisi` reddedilen kaydın kayıt başına hatırlatmasını gizler; `kayit_tasi` reddedilen kayıt için
  hedef projede "Yeni kanıt" üretmez.

## Testler

Yeni `tests/test_v263_reddet.py` (28 test) ve `tests/v263_reddet_tarayici.js`:
(a) göç — 509d874 kodu `git archive` ile açılıp DB oluşturulur, yeni kod sütunları / bayrağı ekler, mevcut kayıtlar red=0 ve
bekleyen sayısı aynı; `BEKLEYEN_SQL` tek tanım; (b) rota — reddet, ikinci kez değişiklik yok, pencere JSON'u, denetim (`reddet`,
`red_kaldir`, açıklama = neden), geri al, reddedilmişi onayla (red temizlenir, eski red `eski`'de), onaylıda / silinmişte 400,
silme–geri alma red'i korur, toplu-kt (`zaten` / onayla), görüntüleyicide 403, sürümde 409, başkasının kilidinde 409, neden
300'e kırpılır ve kontrol karakteri silinir; (c) Kayıtlar sekmeleri, menü, ana sayfa kartı, zil, Bekleyen onaylar sayfası
ve özeti, `hatirlatma._istatistik` / `uret`, `bekleyen.ozet` / `liste`, API `/ozet` red sonrası düşer, geri almada geri gelir;
'Yeni kanıt' bildirimleri kapanır, `BILDIRIM_ONAY` panel bildirimi; (d) 'reddedilen' sekmesi ve sırası, kısa ad, rozet, Excel
(bu görünüm) ve Hepsi sütunları / durum metinleri / Proje özeti satırları / Bilgi sayfası, dosya adı `ONAYSIZ-N`; şablon ve JS
işaretleri; (e) bot kuyruğu metni (HTML kaçışlı), gecikme, geri almada iptal, gönderilmişse ek mesaj yok, anahtar kapalıyken
yok, eski ve panel kaydında yok; ayar kaydı ve `ayar --listele`; bot düzeltme ve /son listesi; (f) API alanları, durum
süzgeçleri, geçersiz durum 400, yalnız onaylı anahtar ve uyarı, `/ozet`, `/degisiklikler`; (g) veri aktarımı alanları,
README_VERI ve `bekleyen` süzgeci; (h) personel raporu (fonksiyon, HTML, Excel, API `/personel-ozet`, `/personeller`); (i) kaynak
tarama; (j) Playwright: pencerede Reddet → neden → "Reddedildi" rozeti, özet ve sekme sayaçları → Reddi geri al; R kısayolu;
Reddedilen sekmesi; Bekleyen onaylar satırında Reddet → satır kalkar → Geri al; toplu onay çubuğu eski hâlinde; 1366 ve 390 px'te
sekmeler taşmaz (390'da beş sekme tek satır); (k) inceleme sonrası gerilemeler (8 test): Proje özeti "KT bekleyen"
reddedileni saymaz, Kanıt Kontrolü reddedileni hiçbir modda aday saymaz, `red_kaldir` açıklaması boş ve geçmiş etiketi
"Kaldırılan red nedeni", tek kayıt `/kt` aynı değerde işlem yapmaz, silinmişte reddi geri alma 400, kategori temizliği
reddedileni ayrı sayar, bekleyen koşulu yalnız `db.py`'de metin olarak yazılı, Bekleyen onaylar red çubuğu ve giriş metni.
Kaynak tarama (i) artık iki sırayı (`kt=0 AND silindi=0` / `silindi=0 AND kt=0`) ve takma adlı biçimi düzenli ifadeyle tarar;
`panel.py`'deki `uyar` modu onaysız sayımı açık izin listesinde.

2.6.2 (509d874 `git archive`) kaynağında: **28 / 28 düşer** (ilk 20'si uygulamada, (k) grubundaki 8'i inceleme düzeltmelerinden
önce 1a6a8d6 üzerinde de düştü). Dalda: **28 passed**.

Güncellenen mevcut testler (amaç korunarak):
- `tests/test_bildirim_231.py`: Excel sütun sayısı 30 → 33.
- `tests/test_v251_h.py`: Excel başlık listesine Onay zamanı'ndan sonra üç red sütunu; veri aktarımı JSONL/CSV son
  sütunlarına `reddedildi, reddeden, red_zamani, red_nedeni`.
- `tests/test_guvenlik_web.py`: Excel Kayıtlar sayfası sütun sayısı 33 ve otomatik süzgeç aralığı `A1:AD4` → `A1:AG4`.
- `tests/test_profil_ozet_231.py`: kanıt profili sayaçlarına `rejected` (reddedilen) eklendi; profil sekme sayısı 4 → 5.
- `tests/test_user_evidence.py`: profil sayaç sözlüklerine `rejected: 0`.
- `tests/test_v240_panel.py`: kayıt penceresi kısayol ipucuna `R reddet` parçası (`data-kisayol="red"`).
- `tests/test_v260_q_gyazo_panel.py`: API alan listesinde `gyazo_durum, sunucu_kopyasi` artık son iki değil; arkalarından dört
  red alanı geliyor (`adlar[-6:-4]`).
- `tests/v260_s1_tarayici.js`: S1-03 Kayıtlar sekmeleri dört değil beş (Reddedilen) ve hepsi ekranda.

Tam koşu (dalda, `timeout 1500 python3 -m pytest -q -p no:cacheprovider tests --deselect tests/test_paket_manifesti.py`): **1432 passed**, 0 failed, 2 deselected, 13 dk 3 sn (inceleme düzeltmelerinden sonra; ilk koşu 1424 passed, 13 dk 10 sn). İlk tam koşuda düşen 9 test yukarıdaki mevcut test güncellemeleriyle düzeltildi (sütun sayıları, sayaç / sekme listeleri, kısayol ipucu); `panel.js`teki iki satır mevcut test kilitlerini koruyacak biçimde yazıldı.

## Koordinatör için

- **README 3. satır** (2.6.2 cümlesinden sonra): **2.6.3** kayıtlarda **Reddet**: takım lideri geçersiz kanıtı silmeden,
  isteğe bağlı nedenle reddeder (geri alınabilir); reddedilen kayıt onay bekleyenlerden düşer, Kayıtlar'da **Reddedilen**
  sekmesinde, Excel'de "Reddedildi" ve Reddeden / Red zamanı / Red nedeni sütunlarıyla görünür, Telegram'daki ekleyene
  "⛔ #N kaydın reddedildi" gider (`DEGISIKLIKLER_v2.6.3.md`).
- **README Kayıtlar paragrafı** ("**Giriş tipi (2.6.2).**" cümlesinden sonra): **Reddet (2.6.3).** Onay yetkisi olan kişi
  bekleyen kaydı penceredeki **Reddet** düğmesiyle (kısayol R) ya da Bekleyen onaylar satırındaki **Reddet** ile reddeder;
  neden isteğe bağlıdır (300 karakter). Reddedilen kayıt "Onay bekleyen" sayılmaz, **Reddedilen** sekmesinde durur;
  **Reddi geri al** bekleyene döndürür, **Onayla** reddi kaldırıp onaylar. Onaylı kayıt önce onayı kaldırılmadan, silinmiş
  kayıt geri alınmadan reddedilemez. API: `durum=reddedilen`, alanlar `reddedildi`, `reddeden`, `red_zamani`, `red_nedeni`.
- **KURULUM §13** maddesi (2.6.2 maddesinin kalıbıyla, ondan sonra): 2.6.3 ile gelenler (aynı indirme + güncelleme yolu):
  **kurulum adımı yok, güncelleme yeterli.** Şema yalnız ekleme: `kayitlar.red`, `red_kim`, `red_zaman`, `red_neden` ilk
  açılışta eklenir (bayrak `core_schema_263_red`; mevcut kayıtlar `red=0`, davranış değişmez); `.env` ve bağımlılık değişmez
  (isteğe bağlı yeni ayar `BOT_RED_BILDIRIMI`, varsayılan 1); `/saglik` 2.6.3 döner. Kayıt penceresinde ve Bekleyen onaylar
  satırında **Reddet** (isteğe bağlı neden), Kayıtlar'da **Reddedilen** sekmesi, Excel'de Reddeden / Red zamanı / Red nedeni
  sütunları, API'de `durum=reddedilen`.
- **TEST_SONUCLARI satırı**: 2.6.3 kaydı reddetme (8 Aralık, dalda `timeout 1500 python3 -m pytest -q -p no:cacheprovider tests
  --deselect tests/test_paket_manifesti.py` → **1432 passed**, 0 failed, 13 dk 3 sn; yeni `tests/test_v263_reddet.py` 28 test, 2.6.2 kaynağında 28'i
  düşer; güncellenen mevcut testler: `test_bildirim_231`, `test_guvenlik_web` (Excel 33 sütun, `A1:AG4`), `test_v251_h` (Excel ve
  veri aktarımı red sütunları), `test_profil_ozet_231` ve `test_user_evidence` (profil `rejected` sayacı, beş sekme),
  `test_v240_panel` ("R reddet" ipucu), `test_v260_q_gyazo_panel` (API alan sırası), `v260_s1_tarayici.js` (S1-03 beş sekme)).
- **Canlıda salt okunur denetim sorgusu** (güncellemeden sonra; sütun sayısı, bayrak, reddedilen sayısı):
  `cd /opt/kanit-paneli && runuser -u kanit -- .venv/bin/python -c "import sqlite3;c=sqlite3.connect('file:data/panel.db?mode=ro',uri=True);print(len([r for r in c.execute('pragma table_info(kayitlar)') if r[1] in ('red','red_kim','red_zaman','red_neden')]), c.execute(\"select deger from ayarlar where anahtar='core_schema_263_red'\").fetchone(), c.execute('select count(*) from kayitlar where red=1 and silindi=0').fetchone())"`
  → `4 ('1',) (0,)` (ilk gün; sonra son sayı reddedilen kayıt sayısıdır).
- `app/panel.py` `SURUM` 2.6.3'e, `DOSYA_DOGRULAMA.sha256` yeni dosyalar (`tests/test_v263_reddet.py`,
  `tests/v263_reddet_tarayici.js`, `DEGISIKLIKLER_v2.6.3.md`) ve değişen dosyalarla yenilenmeli.
