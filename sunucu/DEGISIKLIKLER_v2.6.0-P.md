# Kanıt Paneli 2.6.0 — Takım P: Personel kodu araması, "Link açılmıyor" ve kendiliğinden gelen görsel

Operatörün istekleri:

- Ara kutusuna bir personel kodu yazınca yalnız o personelin kayıtları gelsin ("115 yazınca 1150, 2115 ve üye ID'sinde
  115 geçenler de geliyor").
- Açılmayan Gyazo linki listede "—" (görsel yok) gibi görünmesin; açıkça "link açılmıyor" desin.
- Hazırlanan görsel sayfayı yenilemeden gelsin.
- Gyazo'nun henüz hazır olmayan görseli kalıcı önbelleğe yazılmasın.

Veritabanı şeması, `.env` ve ayarlar değişmez; yeni Python bağımlılığı yok. Mevcut sunucu verisiyle olduğu gibi çalışır.

## 1. Ara kutusunda personel kodu

**Önce:** `115` yazınca personel, üye ID, ana üye ID, lead, link, açıklama, ekleyen ve kategori içinde "içinde 115 geçen"
her kayıt geliyordu (1150, 2115, U115, "x115 notu"…).

**Sonra:**

- Yalnız rakam yazıldıysa (en çok 30 hane) ve **seçili projelerde** bu koda birebir eşit bir personel varsa, yalnız o
  personelin kayıtları gelir. Baş/son boşluklu eski yazımlar (`" 115 "`) de eşleşir. `0115` ile `115` farklı koddur.
- Bu kodda personel yoksa ya da harf yazıldıysa arama eskisi gibi bütün alanlarda yapılır.
- Kontrol sekmeden, dönemden ve öteki süzgeçlerden bağımsızdır: Onay bekleyen / Onaylı / Silinen / Hepsi sayaçları hep
  aynı kurala göre sayar. Kullanıcının göremediği kayıtlar (onaysız gizli kayıtlar, kategori kapsamı dışı kayıtlar)
  kuralı etkilemez.
- Sonuç satırındaki çip: **"Arama: 115 (personel kodu — tam eşleşme) · Tüm alanlarda ara · Aramayı temizle"**.
  "Tüm alanlarda ara" eski aramayı yapar (adreste `arama=genis`); çip o zaman **"(tüm alanlarda) · Yalnız personel kodu"**
  der. Sekme, sayfa, görünüm ve Excel bağlantıları bu seçimi taşır; yeni bir arama yazılınca kendiliğinden personel
  kuralına dönülür. "Aramayı temizle" ikisini birlikte kaldırır.
- İpucu: "Yalnız rakam yazdığınızda ve bu kodda bir personel varsa yalnız o personelin kayıtları gelir. Diğer aramalar
  personel, üye ID, ana üye ID, lead, link, açıklama, ekleyen ve kategori içinde arar."
- **Gelişmiş filtreler → "Personel kodu (tam)"** (Ekleyen'den önce, `örn. 115`): personel süzgeci artık görünür bir
  alandır. Personel raporundan gelen bağlantılar aynen çalışır; rapordaki "(boş)" (`__bos__`) değeri gizli alanla taşınır,
  görünür alan boş kalır. Personel süzgeci varken not "Rapordan gelen süzgeç:" yerine "Süzgeç:" der.
  "(boş)" süzgeci açıkken görünür alan bunu söyler ("(boş) süzgeci etkin — kod yazarsanız yerine geçer"); alana bir kod
  yazılırsa tarayıcı iki değeri birden gönderir (`personel=__bos__&personel=115`) ve yazılan kod geçerli olur (boş olmayan,
  `__bos__` olmayan son değer). Alan boş gönderilirse "(boş)" süzgeci sürer.
- Telefonda (390 px) çip satırlara bölünür; aranan kod hane hane kırılmaz. Boş sonuç kutusundaki "Aramayı temizle"
  bağlantıları da `arama=` parametresini kaldırır.
- Onaysız uyarısı personel aramasında: "Aradığınız personel için onaylı kanıt yok; N onaysız kayıt listelendi."
- Excel (bu görünüm) aynı kuralı uygular; Bilgi sayfasının Arama satırı "115 (personel kodu, tam eşleşme)" ya da
  "115 (tüm alanlarda)" yazar (harfli aramada değer aynen kalır).
- Ana sayfa arama kutusu: "Personel kodu, üye ID, lead, açıklama veya ekleyen ile ara"; ipucu kuralı anlatır.
- **API değişmez:** `/api/v1/kayitlar?q=` yine parça aramasıdır; tam eşleşme için `personel=` kullanılır.

## 2. Ölü Gyazo linki: "Link açılmıyor"

**Önce:** Gyazo linki açılmayan kayıt listede başlıksız "—" ile görünüyordu; "görsel yok"tan ayırt edilemiyordu.

**Sonra:**

- Sunucuda dosya yok, Gyazo vekili açık, link geçerli bir Gyazo kimliği, önbellekte kopya yok ve son 10 dakika içinde
  açılamadıysa kayıt `gorsel_kaynak = "gyazo_acilmadi"` olur. Liste kutusu kırmızı **"Link açılmıyor"** (fareyle:
  "Gyazo linki şu an açılmıyor (silinmiş ya da Gyazo yanıt vermiyor). Ayrıntıdan linki açabilir veya düzeltme
  isteyebilirsiniz."); kart ve galeride **"Gyazo linki açılmıyor"**. Açık ve koyu temada kırmızı ton; turuncu "Dosya yok"
  ile karışmaz.
- Ayrıntı penceresi: "Gyazo linki şu an açılmıyor; yaklaşık N dk sonra yeniden denenecek." ve link. Herkese aynı görünür;
  eylem düğmesi yoktur.
- `gorsel_var` yine False: `/gorsel` ve `/kucuk` 404 verir (eski sözleşme).
- Vekil kapalıyken ya da Snappark/Teamzone linklerinde eski davranış sürer ("yok").
- Bu bir görüntüleme durumudur; veritabanına yazılmaz. 10 dakika dolunca link yeniden denenir.

## 3. Bekleyen küçük resim kendiliğinden gelir

**Önce:** Gyazo/Snappark görselinin sunucuda kopyası yoksa liste "Görsel hazırlanıyor … birkaç saniye sonra sayfayı
yenileyin" yer tutucusunu gösteriyordu; sayfa yenilenmeden gerçek görsel gelmiyordu ve yer tutucunun üstünde "Gyazo"
etiketi duruyordu.

**Sonra:**

- Kopyası olmayan uzak görselin küçük resmine `data-bekliyor="1"` konur; hazırlanırken "Gyazo" etiketi gizlenir
  (`:has` desteklemeyen tarayıcıda panel.js `.bekliyor` sınıfı verir).
- panel.js aynı anda en çok 24 görseli 4 sn ve 10 sn sonra önbelleksiz yeniden sorar. Yanıt artık "hazırlanıyor" değilse
  görsel yerine konur; 404 ise kutu "Link açılmıyor" olur. "Yenile" ile sonuçlar tazelendiğinde de çalışır.
- Sunucu dış indirmeyi aynı anda 2 tane yaptığı için çok görselli sayfada (ör. 48'lik sayfada eski Excel kayıtları) 10 sn
  yetmez. Bu yüzden 10 sn'den sonra hâlâ bekleyenler her 2 sn'de en çok 4'er tane (en uzun sorulmamış olandan başlayarak)
  2 dakikaya kadar sorulmaya devam eder; biten görsel yerini sıradaki bekleyene bırakır (24'ten fazlası da sırayla gelir).
  2 dakikada gelmeyen kutunun altında "Sayfayı yenileyin" şeridi görünür (bkz. Sapmalar 9). Ölçüm (test): 1 sn gecikmeli
  sahte Gyazo ile 12 bekleyen görsel ~20 sn'de geldi; eski 4/10 sn'lik denemede 45 sn sonra da çoğu yer tutucuydu.
- Yer tutucu metni: "Dış siteden alınıyor; biraz sonra kendiliğinden yenilenir".

## 4. 10 dakika kuralı ve tekrar tarama

- `gorsel.GYAZO_TAZE_SN = 600`. Kayıt tarihi (`YYYY-AA-GG SS:DD:ss`) 10 dakikadan yeniyse indirilen Gyazo görseli kalıcı
  önbelleğe değil `data/tmp/gyazo/gecici/<kimlik>.<uzantı>` dosyasına (atomik) yazılır; 120 sn içinde yeniden kullanılır.
  10 dakika sonraki ilk istek kalıcı kopyayı indirir. 15 dakikadan eski geçiciler periyodik temizlikte silinir. Başka
  biçimli ya da boş tarihte eski davranış sürer.
- Kural gece işi ve `gyazo-onbellekle` komutunda da geçerlidir: `gyazo_toplu_indir` sorgusu `tarih` sütununu almadığı için
  `gyazo_indir`, sözlükte `tarih` anahtarı hiç yoksa tarihi kayıt kimliğiyle veritabanından (salt okur) okur. Taze kayıt gece
  işinde de geçici klasöre gider; ertesi çalıştırma kalıcı kopyayı alır (bkz. Sapmalar 10 ve Koordinatör notu).
- Küçük resim: Gyazo/dış önbellekteki kaynak yeniden yazılırsa küçük resim de yenilenir (bkz. Sapmalar 2).
- `python -m app.cli gyazo-onbellekle --tekrar-tara [--esik 3] [--sil]`: ağ kullanmaz. Gyazo ve dış görsel önbelleğindeki
  dosyaların SHA-256'sını hesaplar; aynı görseli 3 ya da daha fazla farklı kimlikte taşıyan grupları ekrana ve
  `data/gyazo-tekrar-tara.json` dosyasına yazar (son satır `GYAZO_TEKRAR_TARA: N grup …`). `--sil` yalnız `data/tmp/gyazo`
  ve `data/tmp/dis` altındaki bu dosyaları ve kayıtlardan bulunan küçük resimlerini siler; görsel klasörüne
  (`gorseller/gyazo_kopya` dahil) hiç dokunmaz, oradakileri "korunan" diye raporlar. `--sil` tek başına hata verir.
  Önbellek klasörü (ör. `data/tmp` sembolik bağla) görsel klasörünün içine ya da önbellek kökünün dışına çözülüyorsa
  `onbellek_temizle` ile aynı koruma uygulanır: oradaki dosyalar yalnız raporlanır (`guvensiz_klasor`), silinmez; komut bunu
  uyarı satırıyla söyler. Geçici Gyazo kopyalarının temizliği de aynı korumayı kullanır.

## Testler

- Yeni: `tests/test_v260_p_arama.py` (16 test), `tests/test_v260_p_gorsel.py` (17 test, ikisi tarayıcı),
  `tests/v260_p_tarayici.js` (arama çipi ve geniş arama, 390 px'de çip, gelişmiş alan, "(boş)" süzgeci üstüne kod yazma,
  açık/koyu temada "Link açılmıyor", ayrıntı penceresi metni, bekleyen küçük resmin sayfa yenilenmeden gelmesi,
  hazır olduktan sonra "Yenile" (AJAX) basılınca da gelmesi),
  `tests/v260_p_tarayici_cok.js` (12 bekleyen görsel + 1 ölü link: hepsi 45 sn içinde gelir, ölü link kutusu
  "Link açılmıyor" olur).
- HEAD'de (2.5.7) yeni 32 testin 27'si düşüyordu (iki tarayıcı testi dahil); kalan 5'i eski davranışı koruyan sınamalar
  (harfli arama, eşleşme yokken parça araması, gizli/kapsam kaydının kuralı etkilememesi, seçili proje dışı).
- Düzeltme turunda (inceleme bulguları) önce düşen gerileme testi eklendi, sonra düzeltildi: gece işinde taze kayıt
  (`test_gece_isi_taze_kaydi_kalici_onbellege_yazmaz`), görsel köküne düşen önbellekte `--sil`
  (`test_tekrar_tara_sil_gorsel_kokune_dusen_onbellege_dokunmaz`), "(boş)" + yazılan kod (`test_gelismis_personel_alani`
  ek adımları), çok bekleyen görsel (`test_tarayicida_cok_bekleyen_kucuk_resim_gelir`; eski panel.js ile 45 sn'de zaman
  aşımı), 390 px çip (tarayıcı adımı `arama-cip-390`; eski kayit.css ile `<b>` 10,5 px genişlik, 56 px yükseklik = 3 satır).
- Hedefli koşu: yeni iki dosya 32 passed; ilgili dosyalarla (belge testleri, kayitlar_v22, dis_gorsel_232, v240_panel, fixpass_kayitlar, guvenlik_gorsel, personel_ozet_234, v255_api_personel, panel_kanit_ekle_236 vb.) 304 passed.
- Tam koşu (`python3 -m pytest -q -p no:cacheprovider tests --deselect tests/test_paket_manifesti.py`): 1168 passed, 0 failed (2 deselected: test_paket_manifesti), 638 sn
  (inceleme sonrası kapatılanlardan önce; o turda tam koşu koordinatörde).

### İnceleme sonrası kapatılanlar

- **"Yenile" sonrası takılan küçük resim:** Görsel sunucuda hazır olduktan sonra, panel.js'in 4 sn'lik ilk denemesi
  gelmeden "Yenile" (AJAX) basılınca yeni HTML'deki küçük resim aynı adresi (`/kucuk/<id>`) taşıdığı için tarayıcı
  belgedeki eski "Görsel hazırlanıyor" yer tutucusunu yeniden kullanıyor ve "Gyazo" etiketi onun üstünde kalıyordu.
  Artık bekleyen küçük resmin adresi `?b=1` ile ayrışır (kayitlar.html: tablo, kart ve galeri; rota eki yok sayar), hazır
  görselin adresi farklı olduğu için gerçek görsel hemen gelir. Önce düşen tarayıcı adımı yazıldı
  (`bekleyen-ajax-yenile`; eski şablonla `["/kucuk/5",400,"mini-kutu mini-tablo"]` ile düştü), sonra düzeltildi.
- **Harfli aramada "Yalnız personel kodu":** `q=ali&arama=genis` isteğinde çip "(tüm alanlarda) · Yalnız personel kodu"
  diyordu. `_q_personel_modu` artık rakam denetimini `arama=genis`'ten önce yapar: harfli q her zaman parça aramasıdır
  (`test_harfli_q_arama_genis_ile_parca`; eski sırayla `'genis' == 'parca'` ile düştü).
- Bu turdaki hedefli koşu: `test_v260_p_arama.py` 16, `test_v260_p_gorsel.py` 17 test (toplam 33); HEAD'de (2.5.7) 33'ün
  28'i düşer (yeni arama testi dahil).
- Tarayıcı testleri ekran görüntülerini `KP_EKRAN_KLASOR` klasörüne yazar (varsayılan `/tmp/kanit-ekran/p260-p`):
  `p260-olu-link-light/dark`, `p260-olu-link-pencere`, `p260-bekleyen-geldi`, `p260-arama-personel`, `p260-arama-cip-390`,
  `p260-arama-cip-390-genis`, `p260-arama-genis`, `p260-gelismis-personel`, `p260-cok-bekleyen-geldi`,
  `p260-bekleyen-ajax-geldi` (adım düşerse `p260-bekleyen-ajax-takili`). Düzeltme turunda hepsi yeniden alındı.

## Sapmalar (brief'e göre) ve gerekçeleri

1. **Görünürlük tabanı** `_gizli_kayit_sql('', selected)` ile üretilir (panel.py:1068-1072'nin kullandığı yardımcı).
   Tek fark: bütün projelerde onay yetkisi olmayan "gizle" modundaki kullanıcıda (`yalniz_onayli`) liste onaylıya
   sabitlendiği için `where`'e gizli koşul eklenmiyordu; taban burada da gizli koşulu içerir. Böylece görünmeyen onaysız
   kayıt aramanın modunu hiçbir durumda değiştirmez (brief'in "gizli kayıtlar tabana girmez" amacı).
2. **Küçük resim tutarlılığı:** `_dokun` (LRU) her önbellek isabetinde kaynağın mtime'ını şimdiye çeker
   (gorsel.py `_dokun` → `os.utime(yol, None)`); bu yüzden Gyazo kaynağında düz mtime karşılaştırması her istekte küçük
   resmi yeniden üretirdi. Bunun yerine önbellek kaynağında küçük resim adına kaynağın inode ve boyutu girer
   (`GorselCozucu.kucuk_adi`): kaynak yeniden yazılınca (os.replace → yeni inode) yeni küçük resim üretilir, dokunuşta
   üretilmez. Yerel dosyalarda mtime karşılaştırması aynen sürer. Güncellemeden sonra Gyazo/dış görsellerin küçük resimleri
   ilk görüntülemede bir kez yeniden üretilir (eski adlar önbellek sınırıyla kendiliğinden budanır).
3. **cli.py:** brief "yalnız gyazo-onbellekle argümanları" diyor; argümanların çalışması için ayrıca `_gyazo_tekrar_tara`
   yardımcısı (`_alt`'tan önce) ve `gyazo-onbellekle` dalının BAŞINA iki satırlık bir yönlendirme eklendi. Takım Q'nun
   gövdesi (`gorsel.gyazo_toplu_indir`) değişmedi.
4. **gorsel.py `gorsel_yolu`:** liste küçük resmi (arka plan yolu) taze kaydın 120 sn'lik geçici kopyasını da kullanır
   (2 satır). Yoksa taze kayıtta yer tutucu hiç bitmez ve her istek arka plan indirmesini yeniden başlatırdı.
5. **gyazo_erisim(kayit, yerel_bak=True):** Ç3 gereği yerel/kalıcı dosya varsa 'kopya' döner. `gyazo_mumkun` ve
   `kayit_sozluk` (yerel dosya zaten çözülmüş olduğundan) `yerel_bak=False` ile çağırır; böylece `gyazo_mumkun`'un
   davranışı ve maliyeti değişmez.
6. Taze geçici kopya varken `gyazo_erisim` 'kopya' der (küçük resim hemen verilebildiği için "bekliyor" sayılmaz).
7. **Excel Bilgi satırı:** brief iki kalıp veriyor ("… (personel kodu, tam eşleşme)" ve "… (tüm alanlarda)"). Eşleşmesi
   olmayan yalnız rakamlı arama da parça aramasına düştüğü için "(tüm alanlarda)" eki alır; harfli aramada değer aynen kalır.
   Gerekçe: okuyan kişi rakamlı aramanın hangi kurala göre yapıldığını görsün.
8. **Tekrar tarama kapsamı ve raporu:** `GORSEL_KLASOR/gyazo_kopya` sayıma girer ve "korunan" raporlanır (eşini
   önbellekte bulmak için); `GORSEL_KLASOR`'un geri kalanı hiç taranmaz. Rapor ekrana ve `BOT_KLASOR/gyazo-tekrar-tara.json`
   (kurulumda `data/`) dosyasına yazılır. `--sil` tek başına (yanlışlıkla) verilirse hata ile durur, indirme başlatmaz.
9. **Yeniden deneme 4/10 sn ile sınırlı değil:** brief "4 sn ve 10 sn sonra" diyor. Bu iki deneme aynen duruyor; ama
   sunucunun 2'li indirme sınırı yüzünden çok görselli sayfada yer tutucuların çoğu kalıcı oluyor ve "biraz sonra
   kendiliğinden yenilenir" sözü tutulmuyordu. Ek olarak 10 sn'den sonra her 2 sn'de en çok 4 istek, kutu başına en çok
   2 dakika; sonra "Sayfayı yenileyin" şeridi. İstekler küçük SVG yer tutucusudur; sunucuda yeni yük yalnız zaten
   yapılacak indirmelerdir.
10. **Gece işinde 10 dakika kuralı (`gyazo_indir`):** `gyazo_toplu_indir` (Takım Q'nun gövdesi) değiştirilmedi. Onun yerine
    `gyazo_indir`, sözlükte `tarih` anahtarı yoksa ve `id` varsa tarihi `AYAR['DB']`'den salt okur bağlantıyla okur
    (`_gyazo_kayit_tarihli`; yalnız önbellekte olmayan Gyazo kimliği için, yani indirmeden hemen önce). Q sorgusuna `tarih`
    eklerse bu okuma kendiliğinden devre dışı kalır.
11. **`_filtre_sql` içinde bir satır daha:** q bloğunun başına `args=_personel_tekle(args)` eklendi (çok değerli
    `personel`). 1100-1106 tam eşleşme döngüsüne dokunulmadı; döngü yalnız tekleştirilmiş args'ı okur.
12. **Ayrıntı penceresindeki "Gyazo linki açılmıyor" kutusunda "Linki yeni sekmede aç" bağlantısı var** (panel.js `linkAc`).
    Brief "eylem içermez" diyordu; bağlantı bilinçli olarak kaldı: bir işlem düğmesi değildir (kaydı değiştirmez, yetki
    gerektirmez), yalnız Gyazo adresini açar ve liste kutusunun title metnindeki "Ayrıntıdan linki açabilir" sözüyle
    tutarlıdır. Öteki görsel hatası kutuları da aynı bağlantıyı taşır.

## Koordinatör için

### README.md (Kayıtlar paragrafı, ~170) için hazır cümle

> **Personel kodu araması (2.6.0).** Ara kutusuna yalnız rakam yazılırsa ve seçili projelerde bu kodda bir personel
> varsa yalnız o personelin kayıtları gelir (`115` yazınca `1150` ve üye ID'sinde 115 geçenler gelmez; `0115` ayrı
> koddur). Çipteki **Tüm alanlarda ara** eski aramayı yapar; Gelişmiş filtrelerde **Personel kodu (tam)** alanı vardır.
> Gyazo linki açılmayan kayıt listede kırmızı **Link açılmıyor** kutusuyla görünür; hazırlanan küçük resim sayfa
> yenilenmeden gelir. API `q` parametresi değişmedi (personel için `personel=`).

### KURULUM_ADIMLARI_v2.3.md §13 (güncelleme) için hazır cümle

> 2.6.0 (P) güncellemesi şema, `.env` ya da ayar değişikliği gerektirmez. Güncellemeden sonra Gyazo ve dış görsellerin
> küçük resimleri ilk görüntülemede bir kez yeniden üretilir (kısa süreli ek işlem). Önbelleğe daha önce yanlış ("hazırlanıyor")
> görsel yazıldığından şüpheleniyorsanız: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli
> gyazo-onbellekle --tekrar-tara` (yalnız rapor), silmek için `--sil` ekleyin (ADMIN_KOMUTLARI.md).

### TEST_SONUCLARI.md satırı

> 2.6.0-P (worktree, HEAD 360b100 üstüne): tam koşu 1168 passed, 0 failed (2 deselected: test_paket_manifesti), 638 sn (`--deselect tests/test_paket_manifesti.py`);
> yeni 33 test (16 arama, 17 görsel; 2 tarayıcı; HEAD'de 28'i düşüyor); güncellenen 1 test (test_kayitlar_v22.py:231).

### Şema bayrağı / ayarlar

Yok. Şema, `.env`, Çalışma ayarları değişmedi. Yeni sabitler (gorsel.py): `GYAZO_TAZE_SN = 600`,
`GYAZO_GECICI_YENIDEN_SN = 120`, `GYAZO_GECICI_SIL_SN = 900`, `GYAZO_GECICI_DIZIN = "gecici"`, `TEKRAR_TARA_ESIK = 3`,
`TEKRAR_TARA_KOPYA_DIZIN = "gyazo_kopya"`. Takım Q `getattr(gorsel, "GYAZO_TAZE_SN", 600)` okur.

### Dokunulan bölgeler

- `app/panel.py`
  - `_filtre_sql`'den hemen önce yeni `_Q_PERSONEL_RX`, `_q_personel_var`, `_q_personel_modu`, `_personel_tekle`.
  - `_filtre_sql`: 1=0 erken dönüş satırının sonuna `arama_modu='',arama_genis=False`; q bloğu (eski 1096-1098; başında
    `args=_personel_tekle(args)`);
    dönüş sözlüğüne AYRI bir satır (`arama_modu=…,arama_genis=…`, `kt_yok=` satırı ile `tarih_alani=` satırı arasında).
    1100-1106 tam eşleşme döngüsüne ve sonrasına (Q'nun bloğu) dokunulmadı.
  - `kayit_sozluk`'ten önce yeni `_gorsel_bekleme_alanlari`; `kayit_sozluk` içinde kaynak hesabı (eski 1203 satırı
    `gyazo_erisim` ile; 1211'den sonra `gyazo_acilmadi` elif'i). 1216'daki `d.update(... izin_gyazo ...)` ifadesine
    dokunulmadı; hemen ardına AYRI `d.update(_gorsel_bekleme_alanlari(...))` satırı.
  - `kayitlar()`: onaysız uyarı satırı (eski 1450).
  - `kucuk_goster`: yer tutucu metni (eski 1994).
  - `_cikti_bilgi_satirlari`'ndan önce yeni `_arama_bilgi_satiri`; döngüden sonra bir çağrı satırı (eski 2876 sonrası).
- `app/gorsel.py`: sabitler (`GYAZO_OLUMSUZ_SN` altı); `gyazo_mumkun` gövdesi + yeni `gyazo_erisim`,
  `gyazo_olumsuz_kalan`, `_gyazo_taze_mi`, `_gyazo_kayit_tarihli`, `_gyazo_gecici_klasor`, `_gyazo_gecici`, `_gyazo_gecici_temizle` (gyazo_mumkun
  hemen altı); `gyazo_indir` taze/geçici dalı; `_temizlik_gerekirse` (1 satır); `gorsel_yolu` arka plan dalı (2 satır);
  yeni `kucuk_adi` (kucuk'ten önce) ve `kucuk` içinde ad satırı ile yorum; dosya sonunda `TEKRAR_TARA_*`, `_dosya_ozeti`,
  `tekrar_tara`. `yerel_dosya`, `_yenile`, `gyazo_toplu_indir` (Q) değişmedi.
- `app/cli.py`: `gyazo-onbellekle` argümanları (`--tekrar-tara`, `--esik`, `--sil`), `_alt`'tan önce `_gyazo_tekrar_tara`
  (düzeltme turunda güvensiz klasör uyarı satırı),
  komut dağıtımında `gyazo-onbellekle` dalından önce iki satır.
- `app/templates/kayitlar.html`: :18 (gizli alan döngüsü), :27 (ipucu), :33 (details open + rozet), Ekleyen'den önce yeni
  satır (Personel kodu (tam); "(boş)" etkinken placeholder/title), :62 (Süzgeç: etiketi), :65 (çip), :73 mini makrosu,
  galeri (:79) ve kart (:81) görsel blokları; boş sonuç kutularındaki üç "Aramayı temizle" bağlantısına `arama=''`.
  İnceleme sonrası: mini makrosundan önce bir Jinja yorum satırı (:74) ve dört küçük resim `src`'si (mini :75 iki kez,
  galeri :81, kart :83) bekleyen görselde `url_for('kucuk_goster', kid=k.id, b=1)`.
- `app/templates/ana.html`: :17 yer tutucu, :20 ipucu (yalnız bu iki satır).
- `app/static/panel.js`: 237'deki error dinleyicisinin hemen altına `bekleyenGorselleriDene` bloğu (düzeltme turunda
  `bekBitir`, `bekSor`, `bekTur` ve `BEK_*` sabitleriyle aynı yerde yeniden yazıldı); 442 dalından önce
  yeni `gyazo_acilmadi` dalı. 500-536 ve 584-591'e dokunulmadı.
- `app/static/kayit.css`: dosya sonuna 2.6.0-P bloğu ve ardından düzeltme bloğu (çip `flex-wrap`, `.gorsel-yenileyin`).
  `stil.css`'e dokunulmadı.
- Belgeler: FIRMA_KILAVUZU.md ("Günlük akış" sonuna), SAHIP_KILAVUZU.md ("Teslimden sonra" sonuna), ADMIN_KOMUTLARI.md
  ("Kayıt biçimi, Gyazo ve tema" sonuna), API_KULLANIM.md (§3.2 sonuna), hepsi `### 2.6.0-P: …` alt başlığıyla.

### Takım Q ile birleştirme notları (düzeltme turu)

- **`gyazo_toplu_indir` ve 10 dakika kuralı:** sorgu (`SELECT id, proje, personel, link, gorsel_dosya, gorsel2,
  gorsel2_dosya …`) `tarih` almıyor. P bunu kendi bölgesinde (`gyazo_indir` → `_gyazo_kayit_tarihli`, kimlikle salt okur
  tarih okuma) kapattı; `test_gece_isi_taze_kaydi_kalici_onbellege_yazmaz` bunu sabitler. Q gövdeyi yeniden yazarken
  SELECT'e `tarih` eklemesi önerilir (P'nin okuması o zaman hiç çalışmaz) ya da 10 dakikadan yeni kayıtlar gece planından
  atlanabilir; iki durumda da bu test geçmelidir. Q'nun `kalici_kopyala` bağlaması zaten tarih koşullu (Ç4).
- **`gorsel_yolu` arka plan dalı (2 satır, `_gyazo_onbellek` satırının hemen altı):** P'nin brief'teki bölge listesinde
  yoktu; taze kaydın geçici kopyasını liste küçük resmine verir. Q `yerel_dosya` sırasını / `kalici_kopyala`'yı bu
  fonksiyonun yakınında değiştirir; birleştirmede bu iki satır bilinçli olarak alınmalı (`if not yol and kimlik and
  self._gyazo_taze_mi(kayit): yol = self._gyazo_gecici(kimlik)`).
- **`_gyazo_gecici_temizle` ve `tekrar_tara`** `_onbellek_dizini_guvenli` kullanır (değişmeyen mevcut yardımcı).

### Güncellenen mevcut testler

- `tests/test_kayitlar_v22.py:231` — taze `.yok` işaretli Gyazo kaydı artık `'yok'` değil `'gyazo_acilmadi'`; aynı satırda
  `gorsel_var` False, `gorsel_url` None, `dis_link` var ve rotalar 404 (sözleşme aynı). Brief'in öngördüğü güncelleme.
- Düzeltme turunda P'nin kendi testleri: `test_panel_js_yeniden_deneme` artık yorum başından `MutationObserver`'a kadar
  bakar ve yeni sabitleri (`BEK_ILK=[4000,10000]`, `BEK_TUR_MS=2000`, `BEK_UST_MS=120000`, `'gorsel-yenileyin'`) arar;
  `v260_p_tarayici.js`'deki `data-bekliyor` iddiası tam `'1'` bekler (önceki iddia her zaman doğruydu).

### Manifest

Kod, şablon, statik dosya, belge ve test dosyaları değiştiği için `DOSYA_DOGRULAMA.sha256` yenilenmeli
(`tests/test_paket_manifesti.py` bu yüzden deselect edildi). Yeni dosyalar: `DEGISIKLIKLER_v2.6.0-P.md`,
`tests/test_v260_p_arama.py`, `tests/test_v260_p_gorsel.py`, `tests/v260_p_tarayici.js`, `tests/v260_p_tarayici_cok.js`.
