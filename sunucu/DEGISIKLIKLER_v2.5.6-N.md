# Kanıt Paneli 2.5.6 — Takım N: site geneli görünüm düzeltmeleri

Operatörün isteği: "Sitede çok fazla kayıklık var; mesela bazılarında yetkiler görünürken kutucuk, fazla yetkisi olanın
daha küçük; her şey orantılı ve düzgün olacak."

Bu sürüm yalnız görünümü düzeltir. **Veri, yetkiler, düğmelerin yaptığı işler ve sayfa adresleri değişmez.** Veritabanına
dokunulmaz. Tarayıcı yeni stil dosyasını `?v=` sürüm ekiyle kendiliğinden yeniden yükler.

## Neden "fazla yetkisi olanın kutusu daha küçük" görünüyordu?

Kullanıcılar listesinin **Projeler** sütununda proje kullanıcılarının yetkisi renkli kutucuklarla (çip) gösteriliyordu
("OF · Görüntüleyici" gibi). En çok yetkisi olan süperadmin ve sahip hesaplarında ise kutucuk yoktu; yalnız küçük, soluk
bir "Tüm projeler" yazısı vardı. Böylece en yetkili hesap listede en küçük ve en silik görünüyordu. Ayrıca kutucuklar,
etiketler, rozetler ve düğmeler sayfadan sayfaya farklı yükseklik, dolgu ve yazı boyundaydı.

## Yapılan düzeltmeler

| Sayfa | Ne kaymıştı | Şimdi nasıl |
|---|---|---|
| Kullanıcılar (liste) | Süperadmin/sahip satırında "Tüm projeler" küçük soluk yazı; proje kullanıcılarında kutucuk | Herkeste aynı boy kutucuk; süperadmin ve sahipte mavi **"Tüm projeler"** kutucuğu (yazı eskisiyle aynı; süperadmin her yetkiye sahip olmadığı için "tüm yetkiler" denmez) |
| Kullanıcılar (liste) | Hiç proje yetkisi olmayan hesapta küçük gri "Proje yetkisi yok" yazısı | Aynı boy, kesik çizgili soluk **"Proje yetkisi yok"** kutucuğu |
| Kullanıcılar (geniş ekran) | "hesap ayarı: zorunlu değil" ve sahibin rol notu iki satıra kırılıyor, satırlar farklı yükseklikte duruyordu | 1200 px ve üstünde bu kısa notlar tek satırda; satırlar eşit |
| Kullanıcılar (liste) | Proje kutucuğu 12 px yazı, rol/durum etiketi 12,5 px; yükseklikler farklı | Tüm kutucuk ve etiketler 24 px yükseklik, 12 px yazı, aynı dolgu ve köşe |
| Kullanıcılar (liste) | Uzun yetkili kutucuk dar hücrede kesilebiliyordu ("…" ile) | Kutucuk hiç kesilmez; sığmazsa alt satıra geçer, kısa metinli kutucuktan asla dar olmaz |
| Kullanıcılar (liste) | Hücreler üstten hizalıydı; Düzenle düğmesi ve rozetler farklı yükseklikte duruyordu | Tüm hücreler satırın ortasında; ad, kutucuklar, etiketler ve Düzenle aynı eksende |
| Kullanıcılar (telefon) | 2FA ile Durum yan yana sıkışıyordu; uzun 2FA etiketi ("Henüz kurmadı — ilk girişte kuracak") dar sütunda kırılıyordu | Kart sırası: Kullanıcı · Rol + Durum yan yana · Projeler · 2FA (tam genişlik) · Düzenle |
| Kullanıcılar (Düzenle paneli) | Görünen ad üç sütunluk ızgarada üçte bir genişlikteydi; Durum kutusu yanında boşluk; kutular arası boşluk 16 px ile 32 px arasında değişiyordu | Görünen ad ve Durum iki eşit sütun; Rol ve Projeler kutuları arasında hep 16 px |
| Kullanıcılar (Düzenle paneli) | Proje satırında çip, seviye seçimi ve "Ayrıntılı yetkiler" farklı yüksekliklerdeydi | Üçü de 40 px satırda hizalı; ayrıntı açılınca yalnız aşağı uzar |
| Tüm sayfalar | Düğmeler 35 px, arama/seçim kutuları 39 px; "Ara", "Uygula", "Süz" yanındaki kutudan kısa | Normal düğme ve tek satırlık giriş/seçim kutusu 40 px; küçük düğme 30 px |
| Tüm sayfalar (telefon) | Küçük düğmeler sayfadan sayfaya 30, 40, 44 px (Talepler'de "Uygula…/Reddet…" 30 px; Kullanıcılar'da "Düzenle" ve "Kopyala" 44 px, yanındaki "Kaydet" 40 px) | Telefonda her düğme en az 40 px (yeni `--dokunma-yukseklik`). Bilerek büyük kalan tek yer: Bekleyen onaylar'daki **Onayla** (44 px, eski testle korunur). Kayıtlar'daki satır içi "Tümü / Yalnız bu ay" bağlantısı dönem çipinin içinde durduğu için çip boyunda kalır |
| Üst çubuk (her sayfa) | Menü bağlantıları 32 px, Yönetim 34 px, zil 36 px, Koyu tema/Şifre/Çıkış 30 px | Hepsi 36 px (yeni `--ust-kontrol-yukseklik`) |
| Kayıtlar (araç satırı) | Durum sekmeleri 37 px, Görünüm (Tablo/Kart/Galeri) 34 px, Sıra ve Sayfada seçimleri 40 px | Hepsi 40 px |
| Kayıtlar + Bekleyen (süzgeç çipleri) | Kayıtlar'daki proje seçicileri 26 px, Bekleyen'deki yaş süzgeci çipleri 36 px | İkisi de bilgisayarda 32 px, telefonda 40 px (yeni `--filtre-cip-yukseklik`) |
| Rapor ve Ana sayfa ("Personel bazında" süzgeci) | Seçim kutuları 36 px, özel aralıkta tarih kutuları 40 px, Uygula 40 px, Dönem/Grupla/Sütun seçim grupları 36 px (telefonda 42 px) | Seçim, tarih, Uygula ve seçim gruplarının dış boyu hep 40 px |
| Kayıtlar (filtre) | "Ara" alanının altındaki ipucu, "Kategori" seçimini aşağı itiyordu; Uygula/Yenile/Temizle girdiden yüksek | Kategori ve Ara üstten hizalı; düğmeler girdilerle aynı satır ve boyda |
| Kayıtlar (tablo, kart) | Proje rozeti telefonda 11 px; kategori rozeti 12,5 px; bekleme rozeti 11,5 px | Hepsi aynı çip ölçüsünde (24 px / 12 px) |
| Düzeltme talepleri | Talep türü ve durum etiketi köşeli (6 px), proje rozeti yuvarlak; sekmedeki sayı rozeti daha dar dolgulu; "Süz" düğmesi seçim kutusundan kısa; sekmeler 37 px | Hepsi aynı yuvarlak çip, aynı dolgu; Süz ve sekmeler 40 px |
| Telegram kişileri | "Tüm projeler" düz yazı, kısıtlı kişilerde kutucuk; hücreler üstten hizalı | "Tüm projeler" de kutucuk; hücreler ortada |
| Genel | Aralıklar 3, 5, 6, 7 px gibi tek seferlik değerler | Aralık ölçeği 4 / 8 / 12 / 16 / 24 px (yeni `--b05` ve `--b15` belirteçleri) |

Yeni ortak ölçüler `stil.css` başındaki `:root` içinde: `--cip-yukseklik` (24 px), `--cip-dolgu`, `--cip-yazi`
(12 px), `--cip-satir`, `--dugme-yukseklik` (40 px), `--dugme-kucuk-yukseklik` (30 px), `--girdi-yukseklik` (40 px),
`--dokunma-yukseklik` (telefonda düğme, 40 px), `--ust-kontrol-yukseklik` (üst çubuk, 36 px), `--filtre-cip-yukseklik`
(süzgeç çipi, 32 px).
Çip sistemi `stil.css` içindeki "çip ve rozet sistemi" bölümündedir: `.proje-cip`, `.durum-etiket`, `.rozet`,
`.sayi-rozet`, `.kategori-rozet`, `.etiket-kucuk`, `.kisi-proje`, `.talep-tur`, `.talep-durum`, `.bekleme-rozet`.
Renkler her sınıfın kendi kuralında kaldı. Bilerek büyük tutulan iki yer (proje kartı başlığındaki rozet, Liste
karşılaştırma sayaçları) aynen kaldı.

Değişen dosyalar: `app/static/stil.css`, `app/static/kayit.css`, `app/static/talep.css`, `app/static/kisiler.css`,
`app/static/bekleyen.css`, `app/templates/kullanicilar.html` (yalnız Projeler hücresi: "Tüm projeler" ve "Proje yetkisi yok" kutucukları), `app/templates/kisiler.html` (yalnız "Tüm projeler"
satırı). Hiçbir id, `data-*` özniteliği, form alanı adı, düğme metni ya da test edilen yazı değişmedi.

## Ekran görüntüleri (önce / sonra)

Aynı örnek veriyle (üç proje, 18 kayıt, bir talep, üç Telegram kişisi, farklı yetkili 7 panel hesabı) üç kullanıcı
gözüyle (sahip, süperadmin, proje kullanıcısı), 1920 / 1366 / 390 px ve açık / koyu temada çekildi. Dosya adları iki
klasörde aynıdır: `<kim>-<sayfa>-<genişlik>-<tema>.png` (ör. `superadmin-kullanicilar-1366-light.png`).

Her düzeltme için bir örnek çift (iki klasörde aynı ad; `once/<ad>` ile `sonra/<ad>` yan yana açılır):

| Düzeltme | Dosya (bilgisayar) | Dosya (telefon) |
|---|---|---|
| Kullanıcılar: "Tüm projeler" kutucuğu, eşit çip/etiket, hücreler ortada, notlar tek satır | `superadmin-kullanicilar-1366-light.png` | `superadmin-kullanicilar-390-light.png` |
| Kullanıcılar (sahip gözüyle, sahip satırı) | `sahip-kullanicilar-1366-light.png` | `sahip-kullanicilar-390-light.png` |
| Düzenle paneli: iki eşit sütun, tek aralık, 40 px proje satırı | `superadmin-kullanicilar-duzenle-1366-light.png` | `superadmin-kullanicilar-duzenle-390-light.png` |
| Yeni kullanıcı: Kopyala / Kendim yazayım ile Kaydet aynı boy | `superadmin-kullanici-yeni-1366-light.png` | `superadmin-kullanici-yeni-390-light.png` |
| Kayıtlar: süzgeç satırı, 32 px proje seçicileri, 40 px araç satırı, rozetler | `sahip-kayitlar-tablo-1366-light.png` | `sahip-kayitlar-tablo-390-light.png` |
| Kayıtlar kart görünümü: rozetler aynı ölçü | `sahip-kayitlar-kart-1366-light.png` | `sahip-kayitlar-kart-390-light.png` |
| Kayıt penceresi | `sahip-kayit-pencere-1366-light.png` | `sahip-kayit-pencere-390-light.png` |
| Bekleyen: yaş süzgeci çipleri 32 px | `sahip-bekleyen-1366-light.png` | `sahip-bekleyen-390-light.png` |
| Talepler: yuvarlak tür/durum çipleri, 40 px sekme ve Süz, telefonda 40 px düğmeler | `sahip-talepler-1366-light.png` | `sahip-talepler-390-light.png` |
| Kişiler: "Tüm projeler" kutucuğu, hücreler ortada | `sahip-kisiler-1366-light.png` | `sahip-kisiler-390-light.png` |
| Rapor süzgeci: seçim, seçim grubu ve Uygula 40 px | `sahip-rapor-personel-1366-light.png` | `sahip-rapor-personel-390-light.png` |
| Ana sayfa (aynı rapor süzgeci, üst çubuk 36 px) | `sahip-ana-1366-light.png` | `sahip-ana-390-light.png` |
| Proje kullanıcısı gözüyle | `proje-kayitlar-tablo-1366-light.png`, `proje-talepler-1366-light.png` | aynı adların `-390-light` hâli |

Diğer sayfalar (API anahtarları, katalog, işlem geçmişi, bildirimler, 2FA, ayarlar) ve koyu tema ile 1920 px çekimleri de
aynı adlandırmayla iki klasördedir (`<kim>-<sayfa>-<genişlik>-<tema>.png`, her klasörde 162 dosya).

Hiçbir sayfada 390 px'te yatay kaydırma ve konsol hatası yoktu; düzeltmelerden sonra da yok.

## Testler

`tests/test_v256_gorunum.py` (+ `tests/v256_gorunum_tarayici.js`):
- CSS'te ortak çip belirteçleri ve "çip ve rozet sistemi" bölümü var; proje çipi "…" ile kesilmez; kullanıcı tablosu
  hücreleri ortada; Kullanıcılar şablonunda "tüm yetkiler" yazmaz, "Tüm projeler" ve "Proje yetkisi yok" kutucuk.
- Tarayıcıda (1366 açık/koyu, 390 açık; süperadmin ve sahip gözüyle): her satırın Projeler hücresinde kutucuk var;
  bir satırdaki tüm kutucuklar aynı yükseklikte; uzun metinli kutucuk kısa metinliden dar değil ve kesilmiyor; durum
  etiketleri ve kutucuklar aynı yükseklikte; 390 px'te 16 sayfada yatay taşma yok; sayfalar konsol hatasız.
- Ölçü sistemi (1366 ve 390 px, sahip gözüyle), tarayıcının hesapladığı değerlerle:
  - Kullanıcılar, Talepler, Kayıtlar (tablo ve kart) ve Kişiler'deki **bütün** çip/rozet/etiketlerin yazı boyu, satır
    yüksekliği, dolgusu ve köşesi aynı; tek satırlıkların yüksekliği 0,5 px içinde eşit;
  - Kullanıcılar ve Kişiler tablolarında her hücre dikeyde ortada;
  - Kayıtlar süzgeci, Kayıtlar araç satırı, Talepler, Kişiler ve Rapor/Ana sayfa süzgecinde (özel tarih aralığı açıkken
    de) aynı satırdaki düğme, sekme, seçim grubu, girdi ve seçim kutuları aynı boyda;
  - bilgisayarda `.btn.kucuk` 7 sayfada tek boyda, `.btn` tek boyda; telefonda her düğme en az 40 px;
  - üst çubuktaki menü, zil ve küçük düğmeler aynı boyda; Kayıtlar ve Bekleyen süzgeç çipleri aynı boyda;
  - dar bir hücreye sıkıştırılan uzun proje çipi taşmaz, kısa çipten dar olmaz; Kişiler'de "Tüm projeler" de kutucuk;
    süperadmin satırında "tüm yetkiler" yazmaz; geniş ekranda kısa notlar tek satır.
- Değişiklikten önce (2.5.5) 6 testin 6'sı da başarısız (tarayıcı senaryosunda 53 sorun; yalnız çipin varlığı değil,
  çip ölçüleri, hücre hizası, süzgeç satırı boyları, üst çubuk ve süzgeç çipleri de). İlk N teslimine göre (inceleme
  öncesi) 2 test başarısız, tarayıcıda 21 sorun (Kayıtlar araç satırı, Rapor süzgeci, "tüm yetkiler" yazısı, sayı
  rozeti dolgusu, üst çubuk, süzgeç çipleri, telefonda 30 px düğmeler, iki satıra kırılan notlar).

## Koordinatör için

- **README** (sürüm notları satırı): "2.5.6: görünüm düzeltmeleri — tüm kutucuk/etiket/rozetler, düğmeler ve süzgeç
  kutuları tek ölçüde; Kullanıcılar listesinde süperadmin ve sahip de 'Tüm projeler' kutucuğuyla görünür."
- **KURULUM §13** paragrafı: "2.5.6 görünüm düzeltmeleri içerir (kutucuk, etiket ve düğme boyları eşitlendi, tablo
  hücreleri hizalandı). Veri ve yetkiler değişmez; veritabanı göçü yoktur. Tarayıcı önbelleği stil dosyalarının `?v=`
  sürüm ekiyle kendiliğinden yenilenir; eski görünüm kalırsa sayfayı bir kez yenilemek (Ctrl+F5) yeter."
- **TEST_SONUCLARI** satırı: "2.5.6-N: tests/test_v256_gorunum.py 6 passed (2.5.5'te 6 failed, tarayıcıda 53 sorun);
  hedefli set 170 passed; tam koşu 1110 passed, 2 deselected (test_paket_manifesti)."
- **Ekran görüntüsü klasörleri**: takımın çalışma alanında `v256/n/once/` ve `v256/n/sonra/` (her birinde 162 dosya,
  aynı adlar; tam yol teslim raporundadır).
- Takım M ile birleştirme: `kullanicilar.html` içinde yalnız Projeler hücresindeki `<small>Tüm projeler</small>`
  parçası (`<span class="proje-cip tum-cip">Tüm projeler</span>`) ve `<small>Proje yetkisi yok</small>` parçası
  (`<span class="proje-cip bos-cip">Proje yetkisi yok</span>`) değişti. M'nin yeni kategori
  denetimi kendi sınıflarını kullanıyorsa ortak çip ölçüsünü almak için sınıf listesine `.proje-cip` eklemesi yeter.
- Takım M için ek not: tarayıcı testindeki ölçü denetimi Kullanıcılar sayfasındaki tüm `.proje-cip`, `.durum-etiket`,
  `.rozet`, `.kategori-rozet` vb. öğelerin yazı boyu, dolgusu ve köşesinin aynı olmasını ister. M'nin kategori kapsamı
  için eklediği kutucuk bu sınıflardan birini kullanıp boyutu kendi kuralıyla değiştirirse bu denetim düşer; renk
  vermek yeterlidir, ölçü ortak sistemden gelir.
