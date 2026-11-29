# Kanıt Paneli 2.5.1 (F) — SMS botta görünmez (yalnız panelden eklenir)

## Ne değişti

- **Telegram botu panel kategorisini hiç sunmaz.** Panelden eklenen kanıtların kategorisi (`PANEL_EKLEME_KATEGORI`,
  varsayılan **SMS**) artık botun kategori klavyesinde yoktur: görsel akışında, Lead ID akışında, **⚡ Son kullanılan**
  kısayolunda (son kayıt SMS ise kısayol gösterilmez) ve yönetici komutu `/kategori_liste` çıktısında.
- Eski bir mesajdaki ya da elle üretilmiş bir SMS düğmesine basılırsa bot **"Bu kategori yalnız panelden eklenir."**
  yazar ve kategori adımında kalır; kişi başka kategori seçerek devam eder. Kayıt anında da aynı denetim yapılır.
- **Güncellemeden önce SMS seçilmiş, hâlâ açık oturumlar** (soru, personel, tip, SON KONTROL ekranı ya da yarım kalmış
  işlem): kişi bir düğmeye bastığında, metin yazdığında, `/start` ile ya da yarım ekranında **Devam** ile döndüğünde ve
  **Onayla**'ya bastığında bot **"Bu kategori yalnız panelden eklenir; başka bir kategori seçin."** yazar ve kategori
  adımını (SMS'siz klavye) gösterir. Seçilen proje ve görsel korunur; kategoriye bağlı yanıtlar (sorular, personel, üye,
  tip) temizlenir. Kayıt yazılmaz, onay için hazırlanan görsel kopyası silinir, Telegram güncellemesi tamamlanmış sayılır
  (yeniden denenmez, "ölü" olmaz) ve denetim kaydına `telegram_panel_kategori_red` düşer. Önceden kişi özette takılı
  kalıyor ve yanıt alamıyordu.
- **Yönetim → Proje / Kategoriler** sayfasında panel kategorisinin satırında küçük not: *yalnız panelden eklenir; botta görünmez*.
- Panelden ekleme (**Kayıtlar → Kanıt ekle**) eskisi gibi SMS'e yazar. Katalog verisi değişmez: SMS etkin ve projelere
  bağlı kalır; var olan SMS kayıtlarına dokunulmaz. Veritabanı şeması ve `.env` değişmez; yeni ayar yoktur.
- `PANEL_EKLEME_KATEGORI` başka bir ad gösteriyorsa botta **o** kategori gizlenir (eşleşme katalogla aynı: kayıtlı kod,
  `sms` kodu ya da harf duyarsız aynı ad).

## Neden

Kural: SMS kanıtını yalnız yöneticiler panelden ekler, saha personeli eklemez. 2.3.6'dan beri SMS kategorisi etkin ve
tüm projelere bağlı açıldığı için botun kategori listesinde (ör. Proje: HI → … S.ARK, **SMS**) görünüyordu. Bu artık kodla
engellenir; operatörün proje bağlarını kaldırmasına gerek yoktur.

## Telefonda nasıl doğrulanır

1. Botta bir görsel gönderin, proje seçin (ör. **HI**): kategori düğmelerinde **SMS olmamalı** (ARK, DDS, HGST, … görünür).
2. Bir Lead ID yazıp **Onayla** → proje seçin: yine SMS yok.
3. Yönetici olarak `/admin` → `/kategori_liste`: listede SMS yok.
4. Panelde **Kayıtlar → Kanıt ekle** ile bir deneme kaydı ekleyin: kategori SMS olmalı.
5. **Yönetim → Proje / Kategoriler**: SMS satırında "yalnız panelden eklenir; botta görünmez" notu.

Testler: `tests/test_v251_f.py` (15 test; 5'i açık kalmış SMS oturumları: özette Onayla, personel adımında metin ve düğme, yarım kayıt `/start` ve **Devam**, normal HGST akışı; 3'ü son kontrol düzeltmeleri: panel kategorisi yeniden adlandırılmış ve botun sunduğu başka bir kategori aynı adı taşısa bile o kategori kodla seçilip sonuna kadar yürür — ad eşleşmesi yalnız katalogda artık çözülemeyen eski kodlar için yedektir; **Başa dön** ve **İptal et ve yeni başla** gibi eski akışı terk eden düğmeler panel denetiminden önce çalışır, kişi kategori adımına hapsolmaz).

## Koordinatör için

- **README** (§7 "Panelden kanıt ekleme (2.3.6)" paragrafı): cümle **uygulandı** — "SMS yalnız panelden eklenir;
  2.5.1'den itibaren bot bu kategoriyi hiç göstermez (proje bağlarını kaldırmanız gerekmez)." Ayrıca
  `KURULUM_ADIMLARI_v2.3.md` "2.3.6 ile gelenler" paragrafındaki "istemiyorsanız … bağlarını kaldırın" cümlesi aynı biçimde
  düzeltildi (uygulandı).
- **KURULUM §13, 2.5.1 paragrafı** (eklenecek): "2.5.1: Telegram botu panel kategorisini (**SMS**, ayar
  `PANEL_EKLEME_KATEGORI`) artık hiç göstermez; SMS kanıtı yalnız panelden (**Kayıtlar → Kanıt ekle**) eklenir. Katalog,
  `.env` ve var olan kayıtlar değişmez. Kontrol: botta görsel gönderip proje seçin, kategori düğmelerinde SMS olmamalı."
- **TEST_SONUCLARI satırı**: "2.5.1-F: `tests/test_v251_f.py` 15 test geçti (bot klavyesi, elle `k:sms`, ⚡ Son kullanılan,
  Lead akışı, `/kategori_liste`, başka `PANEL_EKLEME_KATEGORI` adı, panelden ekleme + katalog notu, güncellemeden önce SMS
  seçilmiş açık / yarım oturumlar kategori adımına döner, normal akış etkilenmez); tam paket 0 hata."
- **2.3.6 tavsiyesi geçersiz**: 2.3.6 notlarındaki "SMS'i botta istemiyorsanız proje bağlarını kaldırın" önerisi artık
  geçerli değildir (bağları kaldırmayın); SMS kanıtını yalnız yöneticiler ve proje yöneticileri panelden ekler.
- **`_REQUIRED_APP_FILES`**: ekleme yok (yeni uygulama dosyası yok).
