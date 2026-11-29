# Kanıt Paneli 2.5.3 (J) — Sade bot menüsü ve "hangi soruya yanıt" seçimi

## Ne değişti

- **Personelin menüsü beş komut.** Telefonda bot menüsünde (Telegram'ın `/` düğmesi) artık yalnız şunlar görünür:
  `/start` **Başla**, `/son` **Kayıtlarım**, `/yanit` **Soruları yanıtla**, `/iptal` **İptal**, `/yardim` **Yardım**.
  Açıklamalarda komut yazımı (ör. "/yanit 1203 metin") yoktur. Menü botun her açılışında yeniden yazılır; güncellemeden
  sonra telefonda görünmesi için sohbeti kapatıp açmak yeterlidir.
- **/gyazo kalktı.** Menüde yok; biri yine de yazarsa bot tek cümleyle yanıt verir: *"Görselleriniz sunucuda saklanır; bu
  ayar artık kişiye özel değil."* Eski sürümde `/gyazo` ile açılmış kişisel tercihler artık uygulanmaz: her yeni görsel
  sunucuda saklanır. Veritabanındaki eski tercih satırları silinmez, yalnız okunmaz.
- **/yanit artık soruları listeler.** Kişi `/yanit`'e dokununca, panelde **Ekleyene sor (Telegram)** ile kendisine
  yöneltilmiş ve henüz yanıtlamadığı sorular düğme olarak gelir (en yeni üstte, en çok 10; daha fazlaysa toplam sayı
  yazılır). Düğmede kayıt no, proje/kategori, sorunun kısa özeti (yaklaşık 28 harf) ve soranın ilk adı görünür:
  `#1203 OF/HGST · Üye ID doğru mu? (Ayşe)`. Telefonda düğme 40 harf kadarını gösterdiği için yer, aynı kayıttaki
  soruları ayırt eden soru özetine bırakıldı; soranın tam adı bir sonraki ekranda yazar. Düğmeye basınca sorunun tamamı (kayıt no, proje, kategori, üye, soran,
  ne zaman) gösterilir ve **"Yanıtınızı yazın."** denir; altında **Vazgeç** düğmesi vardır. Yazılan ilk metin o sorunun
  yanıtı olarak kaydedilir; panelde kayıt penceresinde eskisi gibi **Telegram: <ad>** yazarıyla görünür ve soran lidere
  bildirim gider. Kişiye onay gelir; başka açık soru varsa liste yeniden gösterilir. Açık soru yoksa:
  *"Size yöneltilmiş açık soru yok."*
- **Gelen soru mesajında "Yanıtla" düğmesi.** Panelden gelen soru mesajının altında tek düğme vardır: **Yanıtla**. Basınca
  aynı yanıt adımı açılır. İstemde kayıt bilgisi etiketiyle yazılır (`Üye: 00099`, `Ana üye: …` ya da `Lead: …`). Mesajın sonu artık *"Yanıtlamak için Yanıtla düğmesine basın ya da bu mesaja Reply verin."*
  diye biter (eski "/yanit 1203 metniniz yazın" cümlesi kalktı). Güncellemeden önce gönderilmiş soru mesajlarında düğme
  yoktur; onlar için `/yanit` listesi ya da Reply kullanılır.
- **Yarım kanıt bozulmaz.** Kişi bir görselin proje/kategori/bilgi adımındayken soruya yanıt verebilir: yanıt adımı
  oturuma ayrı yazılır, yanıt kaydedilince ya da **Vazgeç**'e basılınca bot **kaldığı adımı** yeniden gösterir. Yanıt
  adımındayken `/iptal` yalnız yanıtı iptal eder (soru açık kalır), kanıt akışı kaldığı yerden sürer; kanıtı da iptal
  etmek için bir kez daha `/iptal` yazılır. Yarım kanıt varken (ve istem tazeyken) gönderilen fotoğraf yeni kanıt
  başlatmaz, yarım kanıt korunur; bu fotoğraf **alınmaz** ve bot "önce yanıtınızı yazın ya da Vazgeç'e basın; görseli
  yanıttan sonra yeniden gönderin" der. Yanıt adımında `/` ile başlayan tanınmayan bir metin yazılırsa bot yanıt
  beklediğini hatırlatıp istemi yeniden gösterir.
- **Unutulmuş yanıt istemi kayıt yutmaz.** Kişi **Yanıtla**'ya basıp yanıtlamadan bırakırsa:
  - Yarım kanıt yoksa gönderdiği **fotoğraf** yanıt adımını kapatır ve normal kayıt akışını başlatır (soru açık kalır).
  - İstem **15 dakikadan** eskiyse fotoğraf her durumda normal kayıt akışını başlatır (yarım kanıt varsa, eskiden olduğu
    gibi yeni fotoğraf onun yerine geçer).
  - İstem 15 dakikadan eskiyse yazılan metin sorulmadan yanıt sayılmaz: bot *"Yanıt isteminin üzerinden uzun süre geçti.
    Bu metni #1203 sorusuna yanıt olarak göndereyim mi?"* diye sorar; **Gönder** yanıtı kaydeder, **Hayır, yanıt değil**
    metni normal işler (ör. yeni Lead ID kaydı başlar ya da yarım kanıtın alanına yazılır).
- **İki mesaja bölünmüş yanıt.** Yanıt kaydedildikten sonraki **3 dakika** içinde yazılan ve Lead ID'ye benzemeyen
  (boşluk içeren ya da rakamsız) metin yeni kayıt başlatmaz ve yarım kanıtı "yarım kalan işlem" ekranına düşürmez; bot
  *"Bu metni #1203 sorusuna verdiğiniz yanıta ekleyeyim mi?"* diye sorar. **Ekle** metni aynı soruya ikinci yanıt olarak
  kaydeder (panelde ayrı bir Telegram yanıtı olarak görünür, lidere yine bildirim gider); **Hayır, yanıt değil** metni
  normal işler. Düğme beklenirken yazılan başka parçalar da bekleyen metne eklenir. Lead ID'ye benzeyen metin (boşluksuz
  ve rakamlı, ör. `L12345678`) hiç sorulmadan yeni kayıt başlatır; akışın beklediği alan değeri (ör. üye no adımında
  yazılan değer) de eskisi gibi alana yazılır. Onay mesajı da ekleme yolunu söyler: *"Eklemek istediğiniz olursa soru
  mesajına Reply verin."*
- **Kapanmış ya da başkasının sorusu.** Seçilen soru bu arada yanıtlanmışsa (ör. Reply ile) ya da kaydı silinmişse bot
  *"Bu soru zaten yanıtlanmış ya da artık açık değil."* der, metni kaydetmez ve listeyi yeniler. Kişinin eklemediği bir
  kaydın sorusu listede hiç çıkmaz; elle üretilmiş düğmeyle denenirse *"Bu soru size yöneltilmemiş"* yanıtı verilir.
- **Eski yollar çalışmaya devam eder** (menüde ve yardımda anlatılmaz): soru mesajına **Reply** vermek ve
  `/yanit 1203 metin` yazmak yanıtı eskisi gibi kaydeder. Kişi o anda aynı soru için yanıt adımındaysa adım da kapanır
  (önceki işe dönülür), sonraki mesajı boşa gitmez.
- **/yardim kısaldı**: botun ne yaptığı üç satır + beş komut. `/kimim` komutu çalışır ama yardımda anlatılmaz.

"Açık soru" tanımı: panelden bu kişinin Telegram sohbetine yöneltilmiş, bot tarafından teslim edilmiş, kaydı bu kişinin
Telegram ile eklediği ve silinmemiş kayda ait soru; Telegram'dan yanıtlanmamış ve lider aynı soruya Telegram'a yeni bir
ek soru yazmamışsa açıktır (ek soru yazıldıysa açık olan yenisidir).

Veritabanı şeması, `.env` ve panel ekranları değişmez; yeni ayar yoktur.

## Telefonda nasıl görünür

```
Lider (panel, kayıt #1203 → Ekleyene sor (Telegram)): "Üye ID doğru mu?"

Bot:  ❓ #1203 için takım liderinin sorusu (OF / HGST · 00099):
      Üye ID doğru mu?
      — Yanıtlamak için Yanıtla düğmesine basın ya da bu mesaja Reply verin.
      [ Yanıtla ]

Kişi: (menüden) /yanit
Bot:  AÇIK SORULARINIZ
      Yanıtlamak istediğiniz soruyu seçin.
      [ #1205 PA/DDS · Personel kodu hangisi? (Mehmet) ]
      [ #1203 OF/HGST · Üye ID doğru mu? (Ayşe) ]

Kişi: (#1203 düğmesine basar)
Bot:  ❓ #1203 — SORU
      Proje: OF · Kategori: HGST · Üye: 00099
      Soran: Ayşe Yılmaz · 29.11 14:05
      Üye ID doğru mu?
      Yanıtınızı yazın.
      [ Vazgeç ]

Kişi: Evet, 00099 doğru.
Bot:  ✅ Yanıtınız #1203 kaydına eklendi ve takım liderine iletildi.
      Eklemek istediğiniz olursa soru mesajına Reply verin.
Bot:  AÇIK SORULARINIZ
      Yanıtlamak istediğiniz soruyu seçin.
      [ #1205 PA/DDS · Personel kodu hangisi? (Mehmet) ]

Kişi: sistemde de kontrol ettim
Bot:  Bu metni #1203 sorusuna verdiğiniz yanıta ekleyeyim mi?
      sistemde de kontrol ettim
      [ Ekle ] [ Hayır, yanıt değil ]

Kişi: (Ekle'ye basar)
Bot:  ✅ Yanıtınız #1203 kaydına eklendi ve takım liderine iletildi.
```

Yarım kanıt varken: kişi fotoğraf gönderip projeyi seçmiş, kategori ekranındadır → `/yanit` → soruyu seçer → yanıtı
yazar → bot onayı verir ve **kategori ekranını** yeniden gösterir; kişi kanıtı kaldığı yerden bitirir.

## Gyazo'dan geriye ne kaldı

- `GYAZO_TOKEN` (Gyazo erişim anahtarı) ve panelde kayıt penceresindeki **Gyazo'ya dönüştür** düğmesi aynen durur.
- `BOT_GYAZO_SOR=1` kurulum ayarı aynen durur: açıksa bot her görselde "sunucuda sakla / Gyazo bağlantısına dönüştür"
  diye sorar (operatörün bütün kurulum için verdiği karar). Varsayılan (`0`): soru yok, görsel sunucuda saklanır.
- Kalkan yalnız **kişiye özel** `/gyazo` aç/kapat tercihidir.

## Testler

`tests/test_v253_bot_menu.py` (25 test): menü tam beş komut; `/gyazo` yanıtı ve eski kişisel tercihin uygulanmaması;
`/yardim` içeriği; `/yanit` 0, 1, 3 ve 12 açık soruyla (sıra, en çok 10, düğme metni, toplam sayı); seç → istem → yanıt
panelde → onay → kalan liste; **Vazgeç** ve `/iptal`; görsel akışının ortasında yanıt ve akışa dönüş (yanıt adımında gelen
görsel yeni akış başlatmaz, kayıt sonuna kadar tamamlanır); yanıtlanmış, silinmiş kayda ait ve başkasının sorusu
reddedilir; gelen sorudaki **Yanıtla** düğmesi; `/yanit <no> metin` ve Reply uyumluluğu. İnceleme sonrası eklenenler
(13 test): aynı soru Reply ya da komutla yanıtlanınca yanıt adımının kapanması (boşta ve akış ortasında); iki mesaja
bölünmüş yanıtın ikinci parçasının **Ekle** ile eklenmesi, **Hayır** ile normal işlenmesi, akış ortasında "yarım kalan
işlem" ekranına düşmemesi, 3 dakika geçince normal işlenmesi; **Yanıtla** sonrası fotoğrafın kayıt başlatması; 15
dakikadan eski istemde metnin sorulmadan kaydedilmemesi (**Gönder** / **Hayır**) ve fotoğrafın yeni akış başlatması;
yanıt adımında tanınmayan `/…` metni; kısa düğme metni ve istemdeki üye etiketi; liderin Telegram'a yazdığı ek sorunun
eskisini listeden kaldırması; henüz teslim edilmemiş sorunun listelenmemesi. 2.4.0 testlerinden üçü yeni
davranışa göre güncellendi (soru mesajının son cümlesi; Gyazo kayıt numarası testi artık kurulum ayarı `BOT_GYAZO_SOR=1`
ile Gyazo seçer).

## Koordinatör için

- **README §2 Telegram akışı** (paragraf sonuna eklenecek cümle): "2.5.3: Personelin menüsünde beş komut vardır
  (`/start`, `/son`, `/yanit`, `/iptal`, `/yardim`); `/yanit` kişiye panelden yöneltilmiş açık soruları düğme olarak
  listeler, kişi hangisini yanıtlayacağını seçip yanıtını yazar; gelen soru mesajındaki **Yanıtla** düğmesi de aynı adımı
  açar. Kişiye özel `/gyazo` tercihi kalktı; Gyazo yalnız kurulum ayarıdır (`BOT_GYAZO_SOR`, `GYAZO_TOKEN`)." Aynı
  bölümdeki "**sunucuda görsel** veya **Gyazo bağlantısı** seç" ifadesi zaten eskiydi (2.4.0'dan beri soru yalnız
  `BOT_GYAZO_SOR=1` ile sorulur); "görsel sunucuda saklanır (`BOT_GYAZO_SOR=1` ise Gyazo da seçilebilir)" diye
  düzeltilebilir.
- **KURULUM §13, 2.5.3 paragrafı** (eklenecek): "2.5.3: Bot menüsü personel için beş komuta indi; `/gyazo` kalktı
  (görseller sunucuda saklanır). `/yanit` açık soruları düğme olarak listeler; soru mesajlarında **Yanıtla** düğmesi
  vardır. `.env` ve veritabanı değişmez. Kontrol: güncellemeden sonra telefonda bot sohbetini kapatıp açın, `/`
  menüsünde Başla, Kayıtlarım, Soruları yanıtla, İptal, Yardım görünmeli; panelden bir kayda **Ekleyene sor (Telegram)**
  ile soru gönderin, telefonda **Yanıtla**'ya basıp yanıt yazın, yanıt kayıt penceresinde görünmeli."
- **TEST_SONUCLARI satırı**: "2.5.3-J: `tests/test_v253_bot_menu.py` 25 test geçti (beş komutluk menü, `/gyazo` kişisel
  tercihi uygulanmaz, sade `/yardim`, `/yanit` açık soru listesi 0/1/3/12 soru, seç-yaz-kaydet, Vazgeç ve `/iptal`, görsel
  akışı ortasında yanıt ve akışa dönüş, kapanmış / başkasının / teslim edilmemiş soru, liderin ek sorusu, soru mesajında
  Yanıtla düğmesi, `/yanit <no> metin` ve Reply uyumluluğu, iki mesajlı yanıt, 15 dakikalık bayat istem); 
  `tests/test_v240_bot.py` 3 test yeni davranışa göre güncellendi; tam paket (`--deselect tests/test_paket_manifesti.py`)
  1034 passed, 2 deselected, 0 failed."
- **DOSYA_DOGRULAMA.sha256 yenilenmeli**: `app/bot.py`, `app/bot_bildirim.py`, `ADMIN_KOMUTLARI.md`,
  `tests/test_v240_bot.py`, yeni `tests/test_v253_bot_menu.py` ve yeni `DEGISIKLIKLER_v2.5.3-J.md` değişti/eklendi;
  manifest yenilendikten sonra `tests/test_paket_manifesti.py` de koşulmalı.
- **`_REQUIRED_APP_FILES`**: ekleme yok (yeni uygulama dosyası yok).
- **ADMIN_KOMUTLARI.md**: "Personelin Telegram menüsü (2.5.3)" bölümü eklendi (uygulandı).
- **Admin menüsü**: bugün `ADMIN_IDS` için ayrı bir `setMyCommands` kapsamı yoktu; eklenmedi. Yönetici komutları
  (`/admin` …) eskisi gibi elle yazılır ve personel menüsünde görünmez.
