# 2.5.3 — Sade bot menüsü ve "hangi soruya yanıt" seçimi (özet)

2.5.3, personelin telefonundaki Telegram botunu sadeleştiren küçük bir sürümdür. Şema ve `.env` değişmez; panel tarafında
değişiklik yoktur. Tam anlatım ve telefon ekranı örneği: `DEGISIKLIKLER_v2.5.3-J.md`.

| Ne getirir | Kısaca |
|---|---|
| Beş komutluk menü | Telegram'ın `/` menüsünde personel yalnız **Başla**, **Kayıtlarım**, **Soruları yanıtla**, **İptal**, **Yardım** görür. Açıklamalarda komut yazımı yoktur. Yönetici komutları (`/admin` …) menüde görünmez, eskisi gibi elle yazılır. |
| `/gyazo` kalktı | Kişiye özel Gyazo tercihi yok; görseller sunucuda saklanır. Gyazo yalnız kurulum ayarıdır (`GYAZO_TOKEN`, `BOT_GYAZO_SOR`). Eski tercih satırları silinmez, yalnız okunmaz. |
| `/yanit` soruları listeler | Kişiye panelden **Ekleyene sor (Telegram)** ile yöneltilmiş ve henüz yanıtlanmamış sorular düğme olarak gelir (`#1203 OF/HGST · Üye ID doğru mu? (Ayşe)`); kişi birini seçer, soru tam gösterilir, yazdığı metin o sorunun yanıtı olur. Açık soru yoksa "Size yöneltilmiş açık soru yok." |
| Soru mesajında **Yanıtla** | Panelden gelen soru mesajının altında tek düğme: **Yanıtla**. "/yanit 1203 metin" yazımı görünür hiçbir yerde kalmadı; eski alışkanlıkla yazan olursa ve Reply yine çalışır. |
| Yarım kanıt bozulmaz | Görsel akışının ortasında yanıt verilebilir; yanıttan ya da **Vazgeç**'ten sonra bot kaldığı adımı yeniden gösterir. Unutulmuş istem (15 dk) yeni kaydı yutmaz; yanıttan sonraki 3 dakika içinde yazılan düz metin için "yanıta ekleyeyim mi?" diye sorar. |

## Güncellemeden sonra

- Telefonda bot sohbetini kapatıp açın; `/` menüsünde yalnız beş komut görünmeli (Telegram eski menüyü birkaç dakika
  gösterebilir).
- Panelden bir kayda **Ekleyene sor (Telegram)** ile soru gönderin; telefonda **Yanıtla**'ya basıp yanıt yazın; yanıt
  kaydın penceresinde **Telegram: <ad>** yazarıyla görünmeli, soran kişiye bildirim gitmeli.
- Güncellemeden önce gönderilmiş soru mesajlarında düğme yoktur; onlar için `/yanit` listesi ya da Reply kullanılır.

Testler: `tests/test_v253_bot_menu.py` (26 test); `tests/test_v240_bot.py` 3 test yeni davranışa göre güncellendi.
