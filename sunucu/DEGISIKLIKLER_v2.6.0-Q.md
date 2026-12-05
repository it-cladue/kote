# 2.6.0-Q — Gyazo öncelikli kanıt: Telegram, otomatik yükleme, kalıcı sunucu kopyası, paneldeki Gyazo durumu

Amaç: her kanıtın hem Gyazo bağlantısı hem kalıcı sunucu kopyası olsun. Telegram önce Gyazo bağlantısı ister. Bağlantısı
açılmayan kayıt için süperadmin ya da sahip panelden yeniden yükler ya da ekleyenden görsel ister. Gyazo eylemleri ve
ayrıntıları yalnız süperadmin ve sahipte görünür; proje kullanıcısı yalnız görseli ve bağlantıyı görür.

## Ne değişti (önce → sonra)

### Telegram
- **Önce:** karşılama "Görsel gönderin veya Lead ID yazın" diyordu; Gyazo bağlantısı yazan kişiye "Bu akışta Gyazo linkinden
  otomatik görsel çekmiyorum…" yanıtı gidiyordu. Görseller yalnız sunucuda kalıyordu (BOT_GYAZO_SOR=0).
- **Sonra (varsayılan `gyazo_once`):** karşılama: "**Gyazo bağlantısını gönderin** (https://gyazo.com/…). Bağlantınız yoksa
  görseli gönderin; biz Gyazo'ya yükleriz. Lead ID için yazmanız yeterli."
  - Gyazo bağlantısıyla kanıt başlar (proje → kategori → sorular → özet). Kayıtta bağlantı yazılır, giriş tipi "Telegram
    (Gyazo bağlantısı)" olur, Gyazo durumu "Tamam" yazılır (yüklenecek bir şey yok), görsel sunucuya da kopyalanır.
    Bağlantı bir sözcükle birlikte yazılsa da ("kanıt https://gyazo.com/…", "https://gyazo.com/… P-1") ayıklanır; içinde
    gyazo.com geçen metin hiçbir zaman Lead ID onayına düşmez (geçerli tek bağlantı yoksa "okunamadı" metni). Aynı bağlantı son 30 günde başka kayıttaysa "Bu Gyazo bağlantısı
    #N kaydında zaten var. Yine de kaydet?" sorulur.
  - Hatalı bağlantıda: "Bu Gyazo bağlantısı okunamadı. Bağlantıyı Gyazo'dan 'Bağlantıyı kopyala' ile alıp olduğu gibi
    gönderin (https://gyazo.com/ ve 32 karakter)." (Doğrulama panelle ortak: `gorsel.gyazo_link_dogrula`.)
  - Görsel gelirse kabul edilir, sunucuda saklanır ve arka planda Gyazo'ya yüklenir (soru sorulmaz). Açıklamasında Gyazo
    bağlantısı olan görsel: bağlantı + yerel kopya, yükleme yapılmaz.
  - Sunucuda Gyazo anahtarı yoksa akış 2.5.7'deki gibidir; kayıt "Gyazo bekliyor" olarak işaretlenir, onay mesajına
    "Görseliniz sunucuda saklandı." eklenir. Kişiye anahtar ya da Gyazo hatası söylenmez.
  - Başarı mesajı gitmez (TELEGRAM_GYAZO_SONUC_BILDIR=0); bu yüzden onay mesajı "sonucu ayrıca bildirilecek" demez, "Görseliniz
    sunucuda saklandı; Gyazo bağlantısı arka planda eklenecek." der. Başarısızlıkta: "Kayıt N: Gyazo bağlantısı henüz eklenemedi;
    görseliniz sunucuda güvende. Sizin bir şey yapmanız gerekmez."
  - /yardim ilk satırı Gyazo bağlantısını ve "dosya olarak" göndermeyi önerir.
- **`yalniz_gyazo`:** görsel tek başına kanıt olarak alınmaz ("Görsel tek başına kanıt olarak alınmıyor. Lütfen Gyazo
  bağlantısını gönderin…"); açıklamasında bağlantı olan görsel ve panelin "görsel iste" mesajına yanıt olarak gelen görsel hariç.
- **`serbest`:** 2.5.7'nin birebir aynısı (karşılama metinleri, BOT_GYAZO_SOR saklama sorusu, eski sonuç mesajları). Anahtar
  yokken Gyazo seçilirse iş 2.5.7'deki gibi hemen kapanır ve kişiye "Gyazo bağlantısı eklenemedi. Yerel görsel korunuyor." gider.
- Panelin "görsel iste" mesajına **yanıt olarak** gönderilen bağlantı ya da görsel kaydı günceller ("Teşekkürler, kayıt N
  güncellendi."); yeni kanıt başlatmaz. Görselle yanıtta otomatik Gyazo yüklemesi başlar (anahtar yoksa kayıt "bekliyor"
  olur ve anahtar kurulunca kendiliğinden yüklenir). İstek ilk başarılı yanıtla kapanır; aynı (açılmayan) bağlantı gönderilirse
  istek açık kalır; askıya alınmış kişinin yanıtı reddedilir.

### Kalıcı sunucu kopyası
- **Önce:** Gyazo görselleri yalnız önbellekte (`data/tmp/gyazo`) duruyordu; 2000 MB dolunca en eskisi siliniyordu, yedekte yoktu.
- **Sonra:** `GORSEL_KLASOR/gyazo_kopya/<kimlik>.jpg` kalıcı kopyası; hiçbir koşulda silinmez, gece yedeğine (`gorseller`)
  girer, ad eşleştirme taramasına ve önbellek budamasına girmez. Kayıtta `gorsel_kopya` sütununa bağlanır (surum ve
  guncelleme değişmez). Görsel sırası: yerel dosya → kalıcı kopya → önbellek → dış önbellek.
- 10 dakika kuralı: kayıt ya da bağlantısı 10 dakikadan yeniyse (max(tarih, guncelleme)) kopya bağlanmaz (yalnız geçici
  görüntü). Bu 10 dakikada inmiş önbellek dosyası kalıcı kopyaya kaynak olmaz; 10 dakika sonra görsel yeniden indirilir.
  Bağlamayı web sürecinin dakikalık taraması yapar (tarama başına en çok 5 kayıt ve 10 sn; GYAZO_INDIRME_DAKIKA daha küçükse o).
  Bağlantı değişince kopya bağı boşalır (dosya diskte kalır). Sunucunun kendi disk hatası (yazılamadı / okunamadı) deneme
  sayılmaz, kayıt "link açılmıyor" olmaz; bozuk içerik ayrı ve doğru metinle yazılır.
- Gece işi (gyazo-onbellekle) indirdiği her Gyazo görselini kalıcı kopya olarak da bağlar; açılmayan bağlantıyı kayda
  yazar (404/410 tek denemede, öteki hatalar GYAZO_HATALI_ESIK denemede "link açılmıyor"). CSV raporu sürer.

### Otomatik yükleme ve bekleyen kuyruğu
- Anahtar yoksa iş açılmaz ve işçi yükleme işi almaz (iş 'hata'ya düşmez; `serbest` mod hariç, yukarıya bakın). Anahtarsızken
  "Gyazo linki hatalı" denen kayıt "link açılmıyor" olarak kalır; görsel isteğine görselle yanıt verilen kayıt "bekliyor"
  olur. İkisi de (Gyazo bağlantısı olsa bile) anahtar kurulup servisler yeniden başlatılınca kendiliğinden yüklenir.
  Sunucuda görseli bulunamayan bekleyen "yok" olur ki sırayı tıkamasın. Anahtar kurulunca dakikalık tarama bekleyenlere iş
  açar (dakikada en çok GYAZO_YUKLEME_DAKIKA; sayaç veritabanında, süreçler arasında ortak).
- 429'da Retry-After başlığına uyulur (en çok 1 saat; yüklemede de doğrulamada da). Sonucu belirsiz iş otomatik tekrarlanmaz (çift yükleme koruması).
  3 başarısız denemeden sonra kayıt "link açılmıyor" olur ve otomatik deneme durur.
- Yerel dosyası olmayan (kopyadan / önbellekten yüklenen) kayıtta bağlantı, iş açıldığındaki bağlantı hâlâ aynıysa yazılır.

### Panel
- **Önce:** onay yetkili proje admini "Gyazo'ya dönüştür" düğmesini ve Gyazo durum kutusunu görüyordu.
- **Sonra:** Gyazo rozeti ("Gyazo: Tamam / Bekliyor (anahtar kurulu değil) / Bekliyor (2. deneme) / Link açılmıyor / Yok",
  yanında "Sunucu kopyası: Var/Yok") ve düğmeler (**Gyazo'ya yükle**, **Gyazo linkini yenile**, **Gyazo linki hatalı**,
  **Yeniden dene** — onayda "Aynı görsel Gyazo'da iki kez görünebilir" —, **Ekleyenden görsel iste (Telegram)**) yalnız
  süperadmin ve sahipte. Anahtar yokken yükleme düğmeleri devre dışı görünür (açıklama: "Gyazo anahtarı kurulu değil; sahip
  anahtarı kurup servisleri yeniden başlatınca bekleyenler kendiliğinden yüklenir."). "Sunucu kopyası: Var" panelde, API'de ve
  veri aktarımında aynı ölçüdür: kayıtta yerel dosya ya da kalıcı Gyazo kopyası yazılı. Proje kullanıcısına bu uçlar 403 "Gyazo işlemleri yalnız süperadmin ve
  sahipte." verir (kayıt okunmadan, kilit 409'undan önce); kayıt JSON'unda Gyazo durumu, ham hata ve kopya bilgisi hiç yoktur.
- Kayıtlar → Gelişmiş filtreler → **Gyazo** (bekliyor / link açılmıyor / sunucu kopyası yok), ana sayfada "Gyazo: N kayıt
  bekliyor, M kayıtta link açılmıyor" satırı: yalnız süperadmin ve sahip.
- Sistem durumu'na **Gyazo** satırı (gri / sarı / kırmızı, komutlu; kırmızı satır sahibe bildirim olur). Bekleme süresi
  beklemenin başladığı andan sayılır (kayıt tarihinden değil); yüklenmekte olan ve sonucu belirsiz kalan kayıtlar "durmuş"
  sayılmaz (belirsiz sarıdır ve "Yeniden dene" yolunu yazar); sunucu kopyası olmayan Gyazo kayıtları ayrı bir sayı olarak
  yazılır, rengi değiştirmez. Komut: configure-gyazo.py → `sudo systemctl restart kanit-web kanit-bot` → gyazo-yukle. Bot sayfasına
  "Gyazo kuyruğu: bekleyen N, yükleniyor N, son 24 saatte tamam N, hata N".
- Panelden "Kanıt ekle", Düzenle ya da düzeltme talebiyle gelen Gyazo bağlantılı kayıt: "Gyazo: Tamam" yazılır (deneme
  sayacı sıfırlanır); kayıttan sonra (transaction dışında) görsel arka planda indirilir, kalıcı kopyayı 10 dakika sonra tarama bağlar.
- Anahtar yokken /gyazo metni: "Gyazo anahtarı yapılandırılmadı. Sistem sahibi sunucuda deploy/configure-gyazo.py ile eklemeli."

### API ve veri aktarımı (yalnız ekleme)
- API kayıt JSON'una `gyazo_durum` ve `sunucu_kopyasi` (true/false). Kopya yolu verilmez; mevcut alanların anlamı aynı.
- Veri aktarımı `kayitlar.csv` / `kayitlar.jsonl` sonuna `gyazo_durum`, `sunucu_kopyasi`. SQL dökümü değişmedi.

### Komut satırı
- `app.cli gyazo-yukle --bekleyenler [--en-cok N] [--kayit ID] [--tarih-den YYYY-AA-GG] [--kuru]`: anahtar yoksa çıkış 2;
  çıktı `GYAZO_YUKLE_TAMAM` / `GYAZO_YUKLE_DEVAM: kalan N` / `GYAZO_YUKLE_YARIM: neden`. Eski yerel-yalnız Telegram kayıtları
  yalnız `--tarih-den` ile yüklenir.
- `app.cli gyazo-durum-doldur [--kuru]`: eski kayıtlarda yalnız boş Gyazo durumunu doldurur.

### Ayarlar (Çalışma ayarları → "Telegram ve Gyazo")
| Ayar | Varsayılan | Anlamı |
|---|---|---|
| TELEGRAM_KANIT_MODU | gyazo_once | gyazo_once / yalniz_gyazo / serbest |
| TELEGRAM_GYAZO_OTOMATIK | 1 | Telegram görselini Gyazo'ya otomatik yükle |
| GYAZO_KOPYA_OTOMATIK | 1 | Gyazo bağlantılı kayıtlara kalıcı sunucu kopyası |
| GYAZO_YUKLEME_DAKIKA | 20 (1-60) | Dakikada en çok yükleme |
| GYAZO_INDIRME_DAKIKA | 60 (1-300) | Dakikada en çok kopya indirme |
| GYAZO_HATALI_ESIK | 3 (1-20) | Kaç denemede "link açılmıyor" (404/410 tek denemede) |
| TELEGRAM_GYAZO_SONUC_BILDIR | 0 | Başarıyı da personele bildir |

BOT_GYAZO_SOR yalnız `serbest` modda anlamlıdır. Gyazo yüklemesi `access_policy=anyone` ile yapılır: bağlantıyı bilen görseli
görür (değişmedi; KURULUM'a uyarı olarak yazılmalı).

## Testler
- Yeni: `tests/test_v260_q_gyazo_oncelik.py` (39 işlev, parametrelerle 48 test), `tests/test_v260_q_gyazo_panel.py` (20 test;
  1'i tarayıcı), `tests/v260_q_gyazo_tarayici.js`. Hepsinde ağ sahte. HEAD (2.5.7) üzerinde iki dosya da toplama aşamasında
  düşer (`app.gyazo_oncelik` yok).
- İnceleme düzeltme turu: iki dosyanın sonundaki "düzeltme turu" bölümü (19 işlev, 24 test) her bulgu için bir gerileme
  testidir; ilk Q commit'i (68982fb) üzerinde bu testlerin hepsi ve davranışı değişen 7 Q testi düşer (31 failed), bu dalda
  hepsi geçer.

## Koordinatör kararları (inceleme düzeltme turu)

Her bulgu önce yeniden üretildi; gerileme testi ilk Q commit'inde (68982fb) düştü, düzeltmeden sonra geçti.

1. **Gyazo bağlantısıyla gelen kayıt 'tamam'.** Telegram bağlantısı (`bot._gyazo_kayit_alanlari`), panel Kanıt ekle
   (`kayit_yeni`), Düzenle / düzeltme talebi / "görsel iste" bağlantı yanıtı (ortak `kayit_islem.gorsel_link_degistir`: Gyazo
   bağlantısında 'tamam', başka bağlantıda 'yok', deneme ve eski hata sıfır) 'tamam' yazar. Kopya eksikliği 'kopyasiz' süzgeci ve
   Sistem durumu satırındaki ayrı sayı ile izlenir, rengi değiştirmez. Testler: test_baglantili_kayit_bekleyen_sayilmaz_…,
   test_duzenle_ile_gyazo_baglantisi_tamam_ve_on_dakika, test_on_dakika_kurali_baglanti_degisiminde_de_uygulanir.
2. **Bekleyiş yaşı.** `ozet().en_eski` = durmuş aday bekleyenlerin (açık işi yok, son işi 'belirsiz' değil)
   max(gyazo_kontrol, tarih) en küçüğü; `is_ac` ve "görsel iste" yanıtı gyazo_kontrol'ü şimdiye çeker; dakikalık tarama anahtarı
   ilk gördüğü anı `is:gyazo_anahtar` ayarına yazar ve yaş bundan erken başlamaz (yeni sütun gerekmedi). 'belirsiz' ayrı sayılır,
   satır sarıdır ve "Kayıtlar → Gyazo → kayıt → Yeniden dene" yazar. Testler: test_durum_satiri_tarih_den_sonrasi_kirmizi_degil,
   test_durum_satiri_anahtarsiz_birikenler_anahtar_kurulunca_kirmizi_degil.
3. **'hatali' korunur, anahtar kurulunca yüklenir.** `is_ac` anahtarsız dalı 'hatali'yı ezmez (son hata ANAHTAR_YOK).
   `_BEKLEYEN_SQL` iki dallı: 'bekliyor' + sunucu görseli + (bağlantı yok ya da son hata ANAHTAR_YOK) ve 'hatali' + son hata
   ANAHTAR_YOK/HATALI_NOTU + işaretten sonra açılmış iş yok. Dakikalık tarama ve `gyazo-yukle --bekleyenler` aynı süzgeci kullanır.
   Sunucu görseli bulunamayan kayıt GORSEL_YOK ile işaretlenir ('bekliyor' ise 'yok' olur) ve sırayı tıkamaz. Testler:
   test_hatali_isaret_anahtarsiz_korunur_anahtar_kurulunca_yuklenir, test_gorsel_iste_gorsel_yaniti_anahtarsiz_sonra_…,
   test_gorseli_olmayan_bekleyen_sirayi_tikamaz. Aynı kural gereği: 'tamam' bağlantılı kayıtta panelin "Gyazo linkini yenile"
   yüklemesi başarısız olursa yalnız son hata yazılır (durum ve deneme değişmez; sağlam bağlantı "açılmıyor" olmaz); yenilenmesi
   istenen 'bekliyor' kayıt ise eşiğe kadar taramayla yeniden denenir
   (test_bagli_kayit_yenileme_hatasi_baglantiyi_bozmaz_yenilenecek_yeniden_denenir).
4. **10 dakika kuralı.** `kalici_kopyala` ve `kopya_taramasi` aday sorgusu tazeliği max(tarih, guncelleme) ile ölçer. Kalıcı
   kopya, mtime'ı bu andan en az `getattr(gorsel,'GYAZO_TAZE_SN',600)` sonra olmayan önbellek dosyasını (ya da gece işinin verdiği
   kaynağı) kullanmaz; görsel `_q_taze_indir` ile (aynı `_gyazo_getir` güvenli yolu, önbelleğe yazmadan) yeniden indirilir.
   Aynı kimliğin kalıcı kopyası zaten varsa ağa çıkılmaz. P birleşince P'nin gecici/ klasörü bu kuralla çakışmaz.
5. **serbest + anahtar yok = 2.5.7.** `worker_step` serbest modda anahtarsız da iş alır; yükleme hemen 'hata' olur ve
   "Gyazo bağlantısı eklenemedi. Yerel görsel korunuyor." gider. test_bot.py'deki sahte anahtar kaldırıldı.
6. **Onay notu.** gyazo_once/yalniz_gyazo + TELEGRAM_GYAZO_SONUC_BILDIR=0: "Görseliniz sunucuda saklandı; Gyazo bağlantısı arka
   planda eklenecek." (test_foto_gyazo_once_anahtar_var'a iddia eklendi).
7. **Metin içindeki bağlantı.** `bot._metin_gyazo`: serbest dışı modlarda gyazo.com geçen metin tam bağlantı değilse `_URL_PARCA`
   ile ayıklanır; tek geçerli bağlantı Gyazo kanıtı başlatır, yoksa GYAZO_GECERSIZ; "yarım işlem → yeni" ve "görsel iste"
   yanıtı da aynı işlevi kullanır.
8. **Yerel disk hataları.** 'yazma' ve 'okuma' deneme sayılmaz (yalnız gyazo_kontrol, sunucu günlüğüne satır); 'bozuk' için
   "indirilen dosya geçerli bir görsel değil (bozuk, çok büyük ya da görsel olmayan içerik)".
9. **Toplu "görsel iste" ertelendi** (yukarıda "Ertelenen").
10. **Komut sütunu** configure-gyazo.py → `sudo systemctl restart kanit-web kanit-bot` → gyazo-yukle; ANAHTAR_YOK_TITLE ve satır
    açıklaması "anahtar kurulup servisler yeniden başlatılınca" der (test_durum_gyazo_satiri'ye iddia).
11. **"Görsel iste" yanıtı** ilk başarılı yanıtta kapanır (`bot_bildirim.gorsel_iste_kapat`: bot_giden.durum='yanitlandi');
    aynı açılmayan bağlantı istek açık kalarak geri çevrilir; askıdaki kişinin yanıtı `_akis_reddi` ile reddedilir.
12. **verify 429 Retry-After** uygulanır. **sunucu_kopyasi tek tanım:** `gyazo_oncelik.sunucu_kopyasi_var` (gorsel_dosya ya da
    gorsel_kopya) panel JSON, API ve veri aktarımında ortak.
13. **Kopya taraması** tur başına en çok 5 kayıt (KOPYA_TARAMA_EN_COK) ve 10 sn (KOPYA_SURE_SN).
14. **is_ac anahtarsız dalı** için test_is_ac_anahtar_yoksa_is_acmaz (ve hatali işaret testi). Tam koşu tek başına koşuldu.

Düşük bulgulardan atlananlar: panel.js recordAction onay metni satırı (Q bölgesi dışı; koordinatör birleştirmede bakacak, kod
değişmedi). Commit trailer için aşağıdaki "Commit trailer" notu.

## Koordinatör için

**Şema bayrağı:** `core_schema_260_gyazo` (db.py `_ready` zincirine ve `baglan` sonuna `gyazo_oncelik.sema_260(conn)` çağrısı;
R'nin `core_schema_260_sifre` satırıyla yan yana — basit çakışma, ikisi de alınır). Eklenen sütunlar: kayitlar.gyazo_durum,
gyazo_deneme (NOT NULL DEFAULT 0), gyazo_son_hata, gyazo_kontrol, gorsel_kopya, gorsel2_kopya; donusum_isleri.expected_link,
tetikleyen; indeks ix_kayit_gyazo. Mevcut satırlara dokunulmaz. Yeni Python bağımlılığı yok. .env değişmeden çalışır.

**P ile bağ:** `gorsel.GYAZO_TAZE_SN` P'nindir; Q `globals().get('GYAZO_TAZE_SN', 600)` / `getattr(gorsel,'GYAZO_TAZE_SN',600)`
ile okur, tanımlamaz. Q, yerel_dosya'ya kalıcı kopyayı ekler; P'nin gyazo_erisim'i yerel_dosya sonucuna bakarsa kopyalı
kayıtta "Link açılmıyor" kutusu oluşmaz. P'nin `gyazo-onbellekle --sil` seçeneği `GORSEL_KLASOR/gyazo_kopya`'ya dokunmamalı.

**Dokunulan bölgeler:**
- panel.py: 1216 `izin_gyazo` parçası; kayit_sozluk sonunda tek satır (`gyazo_web.sozluk_alanlari`); kayit_json 1478-1483 tek
  satıra indi (`gyazo_web.json_alanlari`); 1632-1674 (/gyazo, /gyazo-durum: rol denetimi, 1641 metni, sunucu görseli,
  `tetikleyen='panel'`, `tekrar=1` ile yenileme); `_ekleme_linki` Gyazo satırı (ortak doğrulayıcı); kanıt ekle INSERT öncesi
  bir satır ve `_ekleme_jetonu_dus` sonrası tetik; `_filtre_sql` içinde tam eşleşme döngüsünden sonra '# 2.6.0-Q gyazo süzgeci'
  bloğu; GIRIS_TIPI_ADLARI'ndan sonra ayrı satır; web işçisinde ayrı `dakikalik_tarama` çağrısı; kategori_birlestir ad
  satırlarından sonra ayrı `ISLEM_ADLARI.update` satırı; dosya sonunda `gyazo_web.kaydet` bloğu.
- Yeni dosyalar: app/gyazo_oncelik.py (çekirdek), app/gyazo_web.py (uçlar, jinja yardımcıları).
- panel.js: 507-512 yerine tek satır; 584-591 (renderGyazo) başına `gyazoDugmeleri` ve rozet. **Sapma:** recordAction'daki
  'gyazo' onay metnine (≈576. satır, R'nin 522-532 bölgesi dışında) "Aynı görsel Gyazo'da iki kez görünebilir." eklendi; brief
  "Yeniden dene onay penceresi" uyarısını istiyor ve onay yalnız orada.
- _kayit_modal.html değişmedi (#m-gyazo aynı öğe, içerik JS'ten). stil.css sonunda '/* 2.6.0-Q */' bloğu (açık/koyu tema).
- ana.html: :20 ipucundan sonra ayrı satır (jinja global `gyazo_ana_uyari`); kayitlar.html: gelişmiş filtrelerin son alanı;
  bot.html: durum şeridine bir `<span>` (brief'te bölge sahibi yok; ayrı satır).
- yetki.py sonu `gorsel_yonetimi_mi`; bot.py, gyazo.py (Retry-After), donusum_isleri.py, gorsel.py (yenile süzgeci 520/537,
  yerel_dosya, sınıf sonunda kalici_kopyala, gyazo_toplu_indir iki çağrı + docstring, dosya sonunda yeni blok), ayarlar.py
  (KAYIT sonrası ayrı `KAYIT +=` bloğu, `GRUPLAR +=`), bot_bildirim.py sonu, durum.py (gyazo_satiri + satirlar listesi),
  kayit_islem.gorsel_link_degistir, veri_aktarimi.py (KAYIT_DOSYA_SUTUNLARI sonu, KAYNAK_KAYIT_SUTUNLARI ek satır, görsel
  planı SELECT'i), api.py (_kayit_json sonu), api_kilavuz.py (ORNEK_KAYIT'e ek satır), cli.py (iki alt komut + `_gyazo_q`).

**Güncellenen mevcut testler ve nedenleri:**
- test_bot.py, test_guvenlik_bot.py, test_v240_bot.py, test_v253_bot_menu.py, test_qa_bot.py: dosya sonuna autouse
  `TELEGRAM_KANIT_MODU=serbest` (2.5.7 akışını sınıyorlar; brief gereği). test_qa_bot.py brief listesinde yoktu, aynı nedenle.
- test_bot.py iki Gyazo testi: düzeltme turunda sahte `GYAZO_TOKEN` KALDIRILDI; `serbest` modda anahtarsız iş 2.5.7'deki gibi
  işlenir. 2.5.7'nin test_bot.py, test_v240_bot.py ve test_guvenlik_bot.py dosyaları değiştirilmeden, yalnız
  `TELEGRAM_KANIT_MODU=serbest` ile bu koda karşı koşuldu: 63 passed.
- Q'nun kendi testlerinde düzeltme turunda değişen iddialar (aynı amaçla): Gyazo bağlantılı kayıt 'bekliyor' yerine 'tamam'
  (test_gyazo_link_ile_kanit_baslar, test_panelden_kanit_ekle_kopya_tetigi, test_gorsel_iste_yaniti_baglanti_ve_gorsel);
  test_kalici_kopya_on_dakika_kurali_ve_surum_degismez'de `len(istek) == 1` → `2` (taze dönemde inen dosya kaynak olmaz);
  test_gorsel_iste_yaniti_baglanti_ve_gorsel görsel yanıtı için ikinci istek açar (ilk istek ilk yanıtla kapanır);
  test_superadmin_ve_sahip_gyazo_eylemleri yeni `gyazo_anahtar_yok_title` metni.
- test_v251_g.py:277-285: proje admini (mehmet) artık 403; kilit 409'u süperadmin (testadmin) istemcisiyle sınanıyor.
- test_v240_isletim.py:288 ve tests/isletim_tarayici.js:44: Sistem durumu satır listesi sonuna 'gyazo' (8 → 9 satır).
- test_v251_h.py: kayitlar.csv/jsonl son sütunları `kategori_basligi, gyazo_durum, sunucu_kopyasi` (SQL dökümü yine aynı).
- test_fixpass_kayitlar.py: panel.js düğme metni "Gyazo’yu tekrar dene" → "Yeniden dene" (brief metni).
- test_v254_k1_gorselsiz.py:152: izin_gyazo artık süperadminde True (rol kuralı), görselsiz kayıtta sunucu görseli yok.
- test_api_kilavuz_235.py değişmedi; api_kilavuz.ORNEK_KAYIT'e yeni iki alan eklendi (örnek gerçek çağrıyla aynı kalsın).

**README için hazır cümleler (§2-§3, Gyazo paragrafının sonuna):**
> 2.6.0'dan beri Telegram önce Gyazo bağlantısı ister; bağlantısı olmayan kişinin görseli sunucuda saklanır ve sunucu onu
> Gyazo'ya kendisi yükler. Her Gyazo bağlantılı kaydın görseli `data/gorseller/gyazo_kopya/` altında kalıcı olarak da
> saklanır (gece yedeğine girer). Anahtar kurulmadıysa her şey eskisi gibi çalışır; kayıtlar "Gyazo bekliyor" olarak işaretlenir
> ve anahtar kurulunca kendiliğinden yüklenir. Davranış Çalışma ayarları → Telegram ve Gyazo → TELEGRAM_KANIT_MODU ile seçilir
> (`serbest` = 2.5.7 gibi).

**KURULUM §13 için hazır paragraf (2.6.0 Gyazo):**
> 1. Anahtar: `cd /opt/kanit-paneli && sudo .venv/bin/python deploy/configure-gyazo.py`, sonra
>    `sudo systemctl restart kanit-web kanit-bot`. (Anahtar ekrana ve günlüğe yazılmaz.)
> 2. İlk toplu yükleme: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli gyazo-yukle --bekleyenler --kuru`
>    ile sayıya bakın, sonra `--kuru`'suz çalıştırın; çıktı `GYAZO_YUKLE_DEVAM: kalan N` ise bir dakika sonra yineleyin (web
>    süreci de dakikada 20 kaydı kendiliğinden yükler). Eski, yalnız sunucuda duran Telegram kayıtları için `--tarih-den YYYY-AA-GG`.
> 3. İsteğe bağlı: `… -m app.cli gyazo-durum-doldur --kuru`, sonra `--kuru`'suz.
> 4. Kontrol: Telegram'dan bir Gyazo bağlantısı gönderin; 10 dakika sonra kayıt penceresinde (süperadmin/sahip)
>    "Gyazo: Tamam · Sunucu kopyası: Var" görünmeli. Sistem durumu → Gyazo satırı yeşil olmalı.
> 5. Ayarlar (Çalışma ayarları → Telegram ve Gyazo):
>
>    | Ayar | Varsayılan | Anlamı |
>    |---|---|---|
>    | TELEGRAM_KANIT_MODU | gyazo_once | gyazo_once / yalniz_gyazo / serbest (serbest = 2.5.7 gibi) |
>    | TELEGRAM_GYAZO_OTOMATIK | 1 | Telegram görselini Gyazo'ya otomatik yükle |
>    | GYAZO_KOPYA_OTOMATIK | 1 | Gyazo bağlantılı kayıtlara kalıcı sunucu kopyası |
>    | GYAZO_YUKLEME_DAKIKA | 20 (1-60) | Dakikada en çok yükleme |
>    | GYAZO_INDIRME_DAKIKA | 60 (1-300) | Kopya indirme üst sınırı (web taraması tur başına en çok 5 kayıt / 10 sn) |
>    | GYAZO_HATALI_ESIK | 3 (1-20) | Kaç denemede "link açılmıyor" (404/410 tek denemede) |
>    | TELEGRAM_GYAZO_SONUC_BILDIR | 0 | Başarıyı da personele bildir |
> 6. Uyarı: Gyazo'ya yüklenen görseller `access_policy=anyone` ile yüklenir; bağlantıyı bilen herkes görür (üye ID'li ekran
>    görüntülerinde KVKK açısından değerlendirin). Gyazo hesabının ücretli olup olmadığı ve hız sınırları doğrulanamadı.

**ADMIN_KOMUTLARI (koordinatörün yapacağı düzenleme; Q ortak kural gereği başka paragrafa dokunmadı):**
1. "## Personelin Telegram menüsü (2.5.3)" paragrafındaki şu cümleyi SİLİN: "`/gyazo` menüden kalktı: görseller sunucuda
   saklanır, kişiye özel Gyazo tercihi yoktur (Gyazo yalnız kurulum ayarıdır: `GYAZO_TOKEN`, `BOT_GYAZO_SOR=1` ve paneldeki
   dönüştürme düğmesi)." Yerine şunu yazın: "`/gyazo` menüden kalktı; kişiye özel Gyazo tercihi yoktur. 2.6.0'dan beri bot önce
   Gyazo bağlantısı ister, bağlantısı olmayanın görselini sunucu Gyazo'ya kendisi yükler (ayrıntı aşağıdaki 2.6.0-Q alt
   başlığında)."
2. "## Kayıt biçimi, Gyazo ve tema" bölümünün ilk paragrafını ("Görsel sonrası bot kayıt biçimini sorar. … 'görsel kaydedildi'
   sonucu çıkarılmaz.") TÜMÜYLE SİLİN; yerine şunu yazın: "Bot kayıt biçimini sormaz (TELEGRAM_KANIT_MODU=serbest hariç).
   Gyazo bağlantısıyla gelen kanıtta bağlantı yazılır ve görsel sunucuya da kalıcı olarak kopyalanır; görselle gelen kanıt
   sunucuda saklanır ve arka planda Gyazo'ya yüklenir. Gyazo yüklemesi görseli dış servise gönderir; bağlantıyı bilen görebilir.
   Yerel dosya her durumda korunur. Gyazo eylemleri panelde yalnız süperadmin ve sahipte görünür."
3. Bunlardan sonra iki '### 2.6.0-Q' alt başlığındaki "(… paragrafının yerine geçer)" ekini başlıktan çıkarın.

**TEST_SONUCLARI satırı (öneri):** `2.6.0-Q (inceleme düzeltmeli) | tam koşu: 1203 passed, 1 failed → test_setup_fail2ban_sahte_dizin
tek başına yeniden koşuldu: passed (yük altında düşen bilinen test; koşu sırasında başka takımların tam koşuları da açıktı) |
yeni: 68 test (oncelik 48, panel 20; tarayıcı 1) | tarayıcı: v260_q_gyazo_tarayici.js, isletim_tarayici.js geçti`

**Manifest:** yeni dosyalar (app/gyazo_oncelik.py, app/gyazo_web.py, iki test, bir .js, bu belge) ve değişen dosyalar
nedeniyle DOSYA_DOGRULAMA.sha256 yenilenmeli; deploy/update-support.py'de yeni modül listesi varsa gyazo_oncelik ve gyazo_web
eklenmeli.

**Bilinen sınırlar / varsayılanlar:** tek kayıt "görsel iste" eylemi bot_giden kuyruğuyla saniyede en çok 1 mesaj kuralına
uyar (brief "tg_giden" diyor; panel→Telegram kuyruğu kodda bot_giden'dir; sınır yalnız 'gorsel_iste' satırlarını sayar).
Dakikalık kopya taraması web işçisi iş parçacığında tur başına en çok 5 kayıt ve 10 sn çalışır. Hız sayacı "son 60 sn'de açılan
iş" sayısıdır. Kalıcı kopyanın tazelik ölçüsü max(tarih, guncelleme)'dir: bağlantı dışı bir düzenleme (onay vb.) de 10 dakikalık
beklemeyi yeniden başlatır ve önbellekteki dosya bir kez yeniden indirilir (zararsız). 2.5.x'te bir kaydın ilk 10 dakikasında
önbelleğe inmiş görsel kalıcı kopyaya kaynak olmaz; o bağlantı bugün açılmıyorsa kalıcı kopya oluşmaz (Ç4 gereği bilinçli).

**Ertelenen (koordinatör kararı 9):** toplu (çoklu kayıt) "Ekleyenden görsel iste" eylemi 2.6.x'e ertelendi; uygulanmadı.

**Commit trailer:** Q commit'lerindeki Co-Authored-By satırı görev metnindeki satırdan farklıdır (bu oturumun atıf kuralı
uygulandı); birleştirmede üç dalda tek biçim koordinatörün kararıdır.
