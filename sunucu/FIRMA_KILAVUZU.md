# Kanıt Paneli — Firma kılavuzu

Bu kılavuz, paneli kullanan firma ekibi içindir: **süperadmin (firma yöneticisi)** ve **proje adminleri**. Sunucu,
yedekler ve teknik ayarlar sistem sahibindedir; bu kılavuzda yoktur.

## Roller

| Ekrandaki ad | Kim | Ne yapar |
|---|---|---|
| **Süperadmin — firma yöneticisi** | firmanın tepe yöneticisi | Bütün projeleri ve kayıtları görür; kayıtları onaylar, düzenler, siler. Proje adminlerini ekler ve düzenler, şifre üretir. Proje ve kategori kataloğunu yönetir. |
| **Proje admini** | proje sorumlusu | Yalnız kendi projelerinde: kayıt onaylama, yorum ve soru, rapor ve Excel çıktısı. Hesabına verilen haklara göre düzenleme ve silme de yapar. |
| **Düzenleyici** | — | Kendi projelerinde kayıtları düzenler, onaylayamaz. |
| **Görüntüleyici** | — | Kendi projelerini yalnız okur. |
| Sahip — sistem sahibi (teknik) | sistemi kuran ve işleten kişi | Sunucu, bot, yedekler, ayarlar. Firmaya verilmez. |

Kendi rolünüz sağ üstte adınızın altında yazar.

## Günlük akış

### Proje admini

1. **Ana sayfa**: projelerinizde onay bekleyen kayıt sayısını görün; "Onay bekleyenleri aç" ile başlayın.
2. **Kayıtlar**: kayda tıklayın, görseli ve bilgileri kontrol edin, **Onayla** deyin. Eksik ya da hatalı bilgi varsa
   yorumla sorun ya da (hakkınız varsa) **Düzenle** ile düzeltin.
3. **Rapor** ve **Çıktı**: personel bazında rapor ve Excel çıktısı.
4. **Kanıt Kontrolü**: elinizdeki listeyi kayıtlarla karşılaştırın.
5. **Bildirimler** (zil): size sorulan sorular, yeni kayıtlar ve hatırlatmalar.
6. **İşlem Geçmişi**: projelerinizde kim, neyi, ne zaman yaptı.

### Süperadmin (firma yöneticisi)

Proje adminlerinin her şeyine ek olarak:

- **Yönetim → Firma → Kullanıcılar**: listede her hesabın rolü, projeleri, 2FA durumu ("2FA kurulu" / "Henüz kurmadı —
  ilk girişte kuracak" / "Zorunlu değil") ve Aktif / Pasif durumu görünür. Yeni hesap için **Yeni kullanıcı**: kullanıcı
  adı, görünen ad, rol (Proje kullanıcısı), projeler ve her proje için seviye seçin: **Görüntüleyici** (görür),
  **Düzenleyici** (ayrıca düzenler), **Proje admini** (ayrıca onaylar, yorum yazar, siler). Geçici şifre hazır gelir;
  **Kaydet**'ten sonra çıkan kartta kullanıcı adı ve şifre **bir kez** görünür, kopyalayıp kişiye iletin. Kişi ilk
  girişte şifresini değiştirir ve Google Authenticator kurar. Bir hesabı değiştirmek için satırındaki **Düzenle**:
  seviye, şifre sıfırlama, 2FA sıfırlama, güvenilen cihazları iptal, pasife alma. Ayrılan çalışanın hesabını
  **pasife alın**; silmeye gerek yoktur, geçmişi korunur.
- **Kategori kapsamı** (2.5.6): bir proje kullanıcısının bir projede yalnız bazı kategorileri görmesini istiyorsanız
  (ör. PP'de yalnız CVPS), Yeni kullanıcı ya da Düzenle formunda projenin altındaki **Kategoriler: Seçili**'yi işaretleyip
  kategorileri seçin; **Manuel kayıt** katalogda olmayan serbest yazımları, **(boş)** kategorisiz kayıtları kapsar. Kişi
  kapsam dışındaki kayıtları hiçbir yerde görmez (liste, sayılar, rapor, Excel, bildirimler) ve onlarda işlem yapamaz.
  Listede çip "PP · Proje admini · 1 kategori" gibi görünür. "Tümü" ile kapsam kalkar. Pasife aldığınız bir kategori
  kapsamda gri görünür ve etkisizdir. Süperadmin ve sahip her zaman her şeyi görür.
- **2FA sıfırlama** (telefon kaybolduysa): Düzenle → İşlemler → **2FA sıfırla** (onay için kullanıcı adını yazarsınız).
  Proje kullanıcılarının, diğer süperadminlerin ve kendinizin 2FA'sını sıfırlayabilirsiniz; **sahibin 2FA'sını yalnız
  sahip sıfırlar**. Kişinin açık oturumları kapanır, bir sonraki girişte yeniden kurar.
- **2.5.1 güncellemesinden sonra** herkes (2FA'sı henüz kurulu olmayan her hesap) bir sonraki girişinde önce Google
  Authenticator kurar; kurmadan panel açılmaz (yaklaşık 2 dakika). Gerçekten gerekmeyen bir hesapta zorunluluğu
  Düzenle → "İki adımlı doğrulama zorunluluğu" → "Zorunlu değil" ile kaldırabilirsiniz.
- **Yönetim → Firma → Proje / Kategoriler**: proje ve kategori ekleyin, kullanılmayanları pasife alın. Telegram botu yeni
  seçimleri hemen görür.
- **İşlem Geçmişi**: bütün projelerin kayıt hareketleri ve hesap olayları (giriş, kullanıcı ekleme, 2FA).

## Neyi görmezsiniz ve neden

Aşağıdakiler **teknik** bölümlerdir ve yalnız sistem sahibine açıktır. Yanlış bir tıklamanın sistemi durdurmasını önler
ve sunucu bilgilerini korur:

- Bot yönetimi, Arşiv, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı, Sistem durumu kartı.
- İşlem Geçmişi'nde **IP adresleri** ve teknik olaylar (sunucu hataları, güvenlik engelleri, ayar değişiklikleri, yedekler).
- "Sistem" bildirimleri.

Bu sayfalardan birinin adresini açarsanız "Bu sayfa teknik bir sayfadır ve yalnız sistem sahibine açıktır" yazar. Bu bir
hata değildir.

Süperadmin ayrıca şunları yapamaz: başka süperadmin ya da sahip hesabını düzenlemek, kimseyi sahip yapmak, başka
süperadminin 2FA zorunluluğunu değiştirmek. Kendi 2FA zorunluluğunuzu ve proje adminlerininkini değiştirebilirsiniz.

## Sistem sahibinden ne istersiniz

Şu durumlarda sistem sahibine yazın. Ne gördüğünüzü, saati ve mümkünse ekran görüntüsünü ekleyin:

- Telegram botu yanıt vermiyor ya da görseller gelmiyor.
- Bir kaydın görseli açılmıyor.
- Hatırlatma ya da özet bildirimlerinin saatini değiştirmek istiyorsunuz.
- Kategori temizliği yapacaksınız: önce sahibin **yedek almasını** isteyin. Temizlik yalnız yedekten geri alınır.
- Dış bir sisteme veri aktarımı ya da API erişimi gerekiyor.
- Yeni bir süperadmin hesabı gerekiyor.
- Sahibin telefonu kayboldu ya da başka süperadmin olmadığı için kendi 2FA'nızı sıfırlatacak kimse yok (proje
  kullanıcılarının ve diğer süperadminlerin 2FA'sını siz sıfırlarsınız).
- Panel "Bu adresten erişim izinli değil" diyor (ofis IP adresi değişmiş olabilir).
