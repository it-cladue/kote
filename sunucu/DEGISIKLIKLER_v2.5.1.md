# 2.5.1 — Teslim öncesi düzeltme turu (özet)

2.5.1, 2.5.0'ın ardından operatörün geri bildirimleriyle yapılan düzeltme ve sadeleştirme turudur. Dört bölümden oluşur;
her bölümün tam anlatımı kendi dosyasındadır:

| Bölüm | Ne getirir | Ayrıntı |
|---|---|---|
| F — Bot ve SMS | SMS kategorisi yalnız panelden eklenir (Kayıtlar → Kanıt ekle); Telegram botu SMS'i hiç göstermez ve elle gönderilen seçimi reddeder. Güncellemeden önce SMS seçip yarım bırakılmış oturumlar kategori adımına döner. Katalog verisi değişmez. | `DEGISIKLIKLER_v2.5.1-F.md` |
| G — İnceleme kilidi | Kayıt penceresini açan onaycı kaydı kilitler; başkası onaylayamaz, düzenleyemez, silemez, taşıyamaz (satır / toplu onay, talep uygulaması, kategori temizliği ve arşiv eşleme de uyar). Listede "🔒 <ad> inceliyor" rozeti, pencerede sarı şerit; pencere kapanınca 10 sn içinde sıra geçer. Süperadmin ve sahip "Kilidi kaldır" (İşlem Geçmişi'ne yazılır). Ayarlar `KILIT_NABIZ_SN`, `INCELEME_KILIT_DK`. | `DEGISIKLIKLER_v2.5.1-G.md` |
| H — Kategori başlıkları | Katalogda olmayan kategori yazımları (CD, DDST, BTAGSIZ, "30 GÜN", serbest notlar…) veritabanında aynen kalır; panelde her yerde tek **Manuel kayıt** başlığında görünür, kayıttaki yazım yanında soluk. Excel'in sonuna "Kategori başlığı" sütunu; API ve veri aktarımında `kategori_basligi`. Düzenle listesi yalnız katalog kategorilerini (+ kaydın kendi yazımını) sunar. | `DEGISIKLIKLER_v2.5.1-H.md` |
| I — Kullanıcılar ve 2FA | Sade Kullanıcılar sayfası ve **Yeni kullanıcı** formu (her proje için tek seviye: Görüntüleyici / Düzenleyici / Proje admini; hazır geçici şifre; işaretli 2FA kutusu; şifre bir kez gösterilir). Güncellemeden önce açılmış ve 2FA kurmamış bütün hesaplar bir sonraki girişte Google Authenticator kurar. Süperadmin sahip dışındaki herkesin 2FA'sını sıfırlar. | `DEGISIKLIKLER_v2.5.1-I.md` |

## Güncellemeden önce

- Ekibe haber verin: güncellemeden sonraki ilk girişte herkes (sahip dahil, 2FA kurmamışsa) telefonuna Google Authenticator
  kurup QR okutacak; kurmadan panel açılmaz. Telefonunu kaybeden için süperadmin Kullanıcılar → Düzenle → 2FA sıfırla
  (sahibin hesabı için başka bir sahip ya da sunucuda `app.cli 2fa-sifirla`).
- Botta SMS düğmesini artık kimse görmeyecek; SMS kanıtlarını adminler ve proje adminleri panelden ekler.

## Güncellemeden sonra

- Veritabanı: yalnız `kayit_kilitleri` tablosu eklenir (bayrak `core_schema_251_kilit`); 2FA geçişi bir kez çalışır
  (bayrak `core_schema_251_iki_adim_herkes`); kategori başlıkları için veritabanı değişikliği yoktur; `.env` değişmez.
- Kontroller: telefondan bot klavyesinde SMS yok; iki tarayıcıda aynı kaydı açınca ikincide kilit şeridi; Kayıtlar süzgecinde
  "Manuel kayıt"; Kullanıcılar sayfasında yeni liste ve "Yeni kullanıcı" düğmesi; ilk girişte 2FA kurulum sayfası.
- İsteğe bağlı: eski kategori yazımlarını birleştirmek için `python -m app.cli kategori-temizle --onizle --donustur "ESKI=YENI"`.

## İnceleme süreci

Dört bölüm ayrı ekiplerce yazıldı; F iki, G/H/I üçer bağımsız incelemeden, düzeltme turundan ve son kontrollerden geçti
(F ve H birer ek tur daha aldı: F'de güncellemeden önce SMS seçilmiş açık oturumların takılmaması ve adı benzeyen görünür
kategorilerin engellenmemesi, H'de Düzenle listesinin yalnız katalog kategorilerini sunması). Test toplamları
`TEST_SONUCLARI.md`'de.
