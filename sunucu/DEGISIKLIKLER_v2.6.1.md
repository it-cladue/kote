# Kanıt Paneli 2.6.1 — Telegram'da Gyazo'dan söz edilmez (TELEGRAM_KANIT_MODU=gorsel)

## Neden

Operatör isteği (birebir): "kullanıcıya gyazo bağlantısı ilet bundan sonra deme, onlar onu iletemiyor zaten."

Saha personeli Telegram'dan yalnız fotoğraf gönderebiliyor; Gyazo bağlantısı gönderemiyor. 2.6.0'ın varsayılanı
`TELEGRAM_KANIT_MODU=gyazo_once` ise botun karşılamasında "Gyazo bağlantısını gönderin", fotoğraftan sonra "bir dahaki sefere
Gyazo bağlantısını göndermeniz daha hızlı olur", yardımda "1) Gyazo bağlantısını gönderin" diyordu. `serbest` modu çözüm
değildi: o modda fotoğraf Gyazo'ya hiç yüklenmez.

## Ne değişti

- **Yeni mod `gorsel` ve yeni varsayılan.** `TELEGRAM_KANIT_MODU` artık `gorsel` (varsayılan) | `gyazo_once` | `yalniz_gyazo` |
  `serbest`. Geçersiz değer `gorsel`'e düşer (`app/bot_bildirim.py` `KANIT_MODLARI` / `kanit_modu()`, `app/gyazo_oncelik.py`
  `kanit_modu()`). `gyazo_once`, `yalniz_gyazo` ve `serbest` aynen kaldı.
- **Bot metinleri (gorsel modu).** Karşılama, /start, /yardim, fotoğraf sonrası "Görsel alındı." ve onay
  ("✅ Kanıtınız panele işlendi, teşekkürler." + kayıt numarası) 2.5.7 (`serbest`) metinlerinin birebir aynısıdır; özet
  ekranında "sunucuda saklanacak" yazar. Saklama sorusu (`BOT_GYAZO_SOR`) gorsel modunda da sorulmaz.
- **Yükleme yolu aynı.** Görsel sunucuda saklanır; `GYAZO_TOKEN` kurulu ve `TELEGRAM_GYAZO_OTOMATIK=1` ise arka planda Gyazo'ya
  yüklenir (gyazo_once'daki `_gyazo_kuyruga` yolu); anahtar yoksa kayıt `gyazo_durum='bekliyor'` + "anahtar kurulu değil"
  olur (kişiye söz edilmez).
- **Kişi yine de bağlantı gönderirse** (metinle, metin içinde ya da görsel açıklamasında) gyazo_once'daki gibi kabul edilir
  (`_metin_gyazo`, `_aciklama_gyazo`, `yarim:yeni`). Bu durumda yanıtlarda "Gyazo" sözcüğü yerine "bağlantı" denir
  ("Bağlantı alındı.", "Görsel ve bağlantı alındı.", "Bu bağlantı #N kaydında zaten var.", geçersiz bağlantıda "Bu bağlantı
  okunamadı. Görseli gönderin ya da Lead ID yazın.").
- **Gyazo sonucu kişiye bildirilmez.** Başarı, başarısızlık (`GYAZO_HENUZ_EKLENEMEDI` dahil) ve belirsiz sonuç gorsel modunda
  yalnız `TELEGRAM_GYAZO_SONUC_BILDIR=1` ise gider; varsayılan (0) sessiz. Süperadmin/sahip durumu panelde görür.
- **"Ekleyenden görsel iste" mesajı (gorsel modu):** "<b>Kayıt N</b> için görsel yeniden gerekiyor. Görseli bu mesaja yanıt
  olarak gönderin." Gelen görselle akış gyazo_once'daki gibidir (`gorsel_dosya` yazılır, anahtar varsa yükleme işi açılır).
  Bağlantı olmayan metin yanıtında "Görseli bu mesaja yanıt olarak gönderin." denir. Mesaj metni kuyruğa yazıldığı andaki
  moda göre seçilir. gyazo_once / yalniz_gyazo metinleri değişmedi.
- **Çalışma ayarları:** `TELEGRAM_KANIT_MODU` seçenek listesine `gorsel` eklendi (ilk sırada, varsayılan); açıklama dört
  seçeneği anlatır. `TELEGRAM_GYAZO_SONUC_BILDIR` açıklamasına gorsel modundaki davranış eklendi.
- **Panel değişmedi:** rozetler, "Gyazo'ya yükle", "Gyazo linki hatalı" vb. süperadmin/sahipte aynı.

Personele giden metinler tarandı (`app/bot.py`, `app/bot_bildirim.py`, `app/bot_yonetim.py`, `app/hatirlatma.py`,
`app/donusum_isleri.py`): gorsel modunda kişiye "Gyazo" sözcüğü gitmez. Kapsam dışı kalanlar: yönetici komut yanıtları,
panel metinleri, `donusum_isleri` hata metinleri (yalnız panelde/veritabanında görünür) ve yalnız `serbest` modda çalışan eski
dallar (saklama sorusu ekranı, "Bu akışta Gyazo linkinden otomatik görsel çekmiyorum"). Kişinin kendi yazdığı bağlantının
yankısı (ör. yarım işlem ekranındaki "Yazdığınız metin: https://gyazo.com/…") olduğu gibi gösterilir.

## Geriye uyum (canlı sunucu)

- Ayar veritabanında (ve `.env`'de) açıkça yazılı **değilse**, güncellemeyle davranış kendiliğinden `gorsel` olur: bot artık
  Gyazo'dan söz etmez, yükleme eskisi gibi sürer.
- Ayar açıkça `gyazo_once` (ya da `yalniz_gyazo` / `serbest`) yazılıysa öyle kalır. Operatörün isteği yerine gelsin diye
  böyle bir değer varsa silinmeli: `… -m app.cli ayar TELEGRAM_KANIT_MODU --sil` (ya da panelde Varsayılana dön).
- Salt okunur denetim (sunucuda):

  ```bash
  cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli ayar --listele 2>/dev/null | grep TELEGRAM_KANIT_MODU
  ```

  Bu liste ham değeri değil, seçeneğin 22 karakterde kesilmiş **etiketini** yazar: `Görsel (bot Gyazo deme…` = `gorsel`,
  `Gyazo öncelikli (görse…` = `gyazo_once`; köşeli parantezdeki kaynak `[DB]` / `[.env]` / `[varsayılan]`'dır. Örnek:
  `TELEGRAM_KANIT_MODU      Gyazo öncelikli (görse [DB]  …` → veritabanında `gyazo_once` yazılı, silinmeli;
  `TELEGRAM_KANIT_MODU      Görsel (bot Gyazo deme [varsayılan]  …` → yeni varsayılan geçerli, bir şey yapılmaz.
  Ham değeri kesin görmek için (salt okunur, asıl denetim):

  ```bash
  cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -c "import sqlite3; c=sqlite3.connect('file:/opt/kanit-paneli/data/panel.db?mode=ro',uri=True); print(c.execute(\"SELECT deger FROM ayarlar WHERE anahtar='ayar:TELEGRAM_KANIT_MODU'\").fetchall())"
  ```

  `[]` = veritabanında yazılı değil; `[('gyazo_once',)]` = gyazo_once yazılı (silinmeli). `.env` için: `sudo grep -n TELEGRAM_KANIT_MODU /opt/kanit-paneli/.env`.
- Şema değişikliği ve yeni bağımlılık yok. Botun yeniden başlatılması gerekmez (ayar her mesajda okunur); kod güncellemesi
  servisleri zaten yeniden başlatır.

## Sapmalar

- İstekteki açıklama örneği "bota Gyazo'dan söz edilmez" yerine Türkçe dilbilgisine uygun "bot Gyazo'dan hiç söz etmez" yazıldı.
- Kişinin kendisi Gyazo bağlantısı gönderdiğinde verilen yanıtlarda da (gorsel modu) "Gyazo" yerine "bağlantı" denir; istek
  "gorsel modda hiçbir personel metninde Gyazo geçmemeli" dediği için bu dallar da kapsandı. gyazo_once metinleri değişmedi.
- `TELEGRAM_GYAZO_SONUC_BILDIR=1` iken gorsel modunda yalnız sonuç mesajları ("Gyazo bağlantısı kayda eklendi." /
  "henüz eklenemedi") gider: operatör sonuç bildirimini açıkça istemiş sayılır. Onay mesajı bu ayardan bağımsız olarak her
  zaman 2.5.7 metnidir ("Kanıtınız panele işlendi"), "arka planda ekleniyor" notu eklenmez. (İnceleme düzeltmesi: ilk sürümde
  `SONUC_BILDIR=1` iken onaya gyazo_once'daki not da ekleniyordu.)
- API_KULLANIM.md'de "önce Gyazo bağlantısı ister" cümlesi yoktu; yalnız 2.6.1 notu eklendi.

## Testler

- Yeni: `tests/test_v261_gorsel_modu.py` (16 test): varsayılan ve geçersiz değer; gorsel modunun karşılama, /start, /yardim,
  fotoğraf ve onay metinlerinin `serbest` ile birebir aynı olması ve "Gyazo" içermemesi (anahtar kuruluyken yükleme yine
  yapılır, kayıt `bekliyor` → `tamam`); anahtar yokken `bekliyor` + anahtar yok; saklama sorusu sorulmaz; metinle / açıklamayla /
  yarım ekranından gelen bağlantı kabul edilir; "görsel iste" metni ve görsel yanıtı; sonuç bildirimi varsayılan sessiz,
  `TELEGRAM_GYAZO_SONUC_BILDIR=1` ile gider; Çalışma ayarları seçenekleri, doğrulama ve sayfa.
  `SONUC_BILDIR=1` testi onay mesajında "Gyazo" olmadığını da sınar; sayfa testi formdan `gorsel` kaydını da (DB'de `gorsel`).
  2.6.0 (a7b25c1, `git archive`) üzerinde 14'ü düşer; 2'si gerileme bekçisidir (gyazo_once "görsel iste" metni değişmez,
  başarı varsayılan sessiz) ve 2.6.0'da da geçer.
- Güncellenen: `tests/test_v260_q_gyazo_oncelik.py` (ortam fikstürü `TELEGRAM_KANIT_MODU=gyazo_once`'ı açıkça kurar; dosya
  gyazo_once akışını sınar), `tests/test_v260_q_gyazo_panel.py` (ortam fikstürü gyazo_once'ı açıkça kurar — "görsel iste" metni
  gyazo_once metnidir; varsayılan beklentisi `gorsel`). `serbest`'e sabitlenmiş eski bot testleri değişmedi.

## Koordinatör için

Bu dosyalara dokunulmadı; hazır cümleler:

- **README.md §3 paragrafı** ("**2.6.0 — Gyazo öncelikli kanıt.**") — `Telegram önce Gyazo bağlantısı ister; bağlantısı olmayan
  kişinin görseli sunucuda saklanır ve sunucu onu Gyazo'ya kendisi yükler.` cümlesinin yerine:
  `Telegram'dan gelen görsel sunucuda saklanır ve sunucu onu Gyazo'ya kendisi yükler; 2.6.1'den beri (varsayılan TELEGRAM_KANIT_MODU=gorsel) bot personele Gyazo'dan hiç söz etmez, personel yalnız görsel gönderir.`
  ve `(`gyazo_once` varsayılan, `yalniz_gyazo`, `serbest` = 2.5.7 gibi)` yerine:
  `(`gorsel` varsayılan — 2.6.1, bot Gyazo demez; `gyazo_once` önce Gyazo bağlantısı ister; `yalniz_gyazo`; `serbest` = 2.5.7 gibi, otomatik yükleme yok)`.
  Paragrafın sonuna: `2.6.1 notları: `DEGISIKLIKLER_v2.6.1.md`.`
- **README.md 3. satır** — `**2.6.0** Telegram'da önce Gyazo bağlantısı, bağlantısız görseli sunucunun kendisinin Gyazo'ya yüklemesi,`
  yerine: `**2.6.0** Telegram görselini sunucunun kendisinin Gyazo'ya yüklemesi (2.6.1'den beri bot personele Gyazo'dan söz etmez; `DEGISIKLIKLER_v2.6.1.md`),`
- **KURULUM_ADIMLARI_v2.3.md §13, Q maddesi** — ilk cümle `Telegram önce Gyazo bağlantısı ister; bağlantısız görseli sunucu Gyazo'ya kendisi yükler;`
  yerine: `Telegram'dan gelen görseli sunucu Gyazo'ya kendisi yükler (2.6.1: bot personele Gyazo'dan söz etmez);`
  ve (5)'teki mod satırı `TELEGRAM_KANIT_MODU` gyazo_once (varsayılan) / yalniz_gyazo / serbest (= 2.5.7 gibi);` yerine:
  ``TELEGRAM_KANIT_MODU` gorsel (varsayılan, 2.6.1: personel görsel gönderir, bot Gyazo demez, sunucu yükler) / gyazo_once (önce Gyazo bağlantısı ister) / yalniz_gyazo / serbest (= 2.5.7 gibi, otomatik yükleme yok); canlıda hangisinin geçerli olduğu: `cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli ayar --listele 2>/dev/null | grep TELEGRAM_KANIT_MODU` (çıktı etiketi yazar: `Gyazo öncelikli (görse… [DB]` = DB'de gyazo_once yazılı, `… app.cli ayar TELEGRAM_KANIT_MODU --sil` ile varsayılana dönün; `Görsel (bot Gyazo deme… [varsayılan]` = gorsel geçerli);`
  (4)'teki kontrol cümlesine ek: `Telegram'dan bir fotoğraf gönderin: botun hiçbir mesajında "Gyazo" geçmemeli; kayıt penceresinde önce "Gyazo: Bekliyor", sonra "Gyazo: Tamam".`
- **TEST_SONUCLARI.md** (en üste yeni satır):
  `2.6.1 Telegram'da Gyazo'dan söz edilmez — TELEGRAM_KANIT_MODU=gorsel varsayılan (5 Aralık, `python3 -m pytest -q tests --deselect tests/test_paket_manifesti.py` → **1392 passed**, 0 failed, 12 dk 52 sn; yeni `tests/test_v261_gorsel_modu.py` 16 test, 2.6.0'da 14'ü düşer, 2'si gerileme bekçisi; `tests/test_v260_q_gyazo_oncelik.py` ve `test_v260_q_gyazo_panel.py` gyazo_once'ı açıkça kurar.)`
- **Canlıda ayar denetimi** (salt okunur): yukarıdaki "Geriye uyum" bölümündeki `app.cli ayar --listele | grep TELEGRAM_KANIT_MODU`
  komutu. Çıktı ham değeri değil kesilmiş etiketi yazar: `Gyazo öncelikli (görse… [DB]` görünürse veritabanında `gyazo_once`
  yazılıdır; operatöre sorulup `… app.cli ayar TELEGRAM_KANIT_MODU --sil` çalıştırılır. `Görsel (bot Gyazo deme… [varsayılan]`
  ise yeni varsayılan geçerlidir. Kesin ham değer için "Geriye uyum"daki sqlite `mode=ro` satırı (`[]` = yazılı değil,
  `[('gyazo_once',)]` = yazılı).
- **DOSYA_DOGRULAMA.sha256** ve `app/panel.py` SURUM satırı (2.6.1) koordinatörde; bu dalda değiştirilen belge ve kod
  dosyaları (ADMIN_KOMUTLARI.md, FIRMA_KILAVUZU.md, SAHIP_KILAVUZU.md, API_KULLANIM.md, app/*.py) yüzünden manifest yenilenmeli.
- **deploy/update-support.py**: yeni dosya `DEGISIKLIKLER_v2.6.1.md` ve `tests/test_v261_gorsel_modu.py` paket listesine
  gerekiyorsa eklenmeli.
