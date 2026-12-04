# 2.5.7 — Kullanıcılar listesinde eşit satırlar (özet)

Tek bölümden oluşur; tam anlatım kendi dosyasındadır:

| Bölüm | Ne getirir | Ayrıntı |
|---|---|---|
| O — Eşit satırlar | Kullanıcılar sayfasında **Projeler** sütunu artık her proje için ayrı uzun kutucuk ("BETA · Özel: Onay, Düzenleme" ×7) yerine **seviyeye göre gruplu**: her satır bir seviye ("Proje admini", "Onay + Düzenleme") ve yalnız proje kodlu küçük kutucuklar (renk noktası + kod; tam yetki fareyle). En güçlü seviye üstte; hücre en çok iki satır, sığmayan projeler sağdaki **"+N proje"** bağlantısıyla açılır ("daha az" kapatır; fareyle hangi projelerin gizli olduğu yazar). Rol, 2FA ve Durum hücreleri iki satırlık sabit blok: üstte etiket, altta tek not ("Kilitli: SS:DD kadar" ya da "Son giriş: …"; şifre değiştirecek hesapta küçük "şifre değişecek" işareti; tam metin fareyle). Bilgisayarda sütunlar sabit genişlikte, her hesabın satırı **81 px** (önce 67–220 px). Kategori kapsamı kutucukta `OF ·3` / `OF ·1 (+1 pasif)` / sarı uyarı olarak kalır. Yetkiler, formlar, adresler ve veritabanı değişmez. | `DEGISIKLIKLER_v2.5.7-O.md` |

## Güncellemeden sonra

- Şema ve `.env` değişmez; göç yoktur; yeni ayar yok.
- Eski görünüm kalırsa sayfayı Ctrl+F5 ile yenileyin (stil ve betik dosyaları `?v=` ile yenilenir).
- Bilinen sınır: 700–1199 px arası pencerelerde (tablet) satırlar içeriğe göre biraz farklı boyda kalabilir; 1280 px ve üstü bilgisayar ekranlarında hepsi eşittir.

Testler: `tests/test_v257_esit_satirlar.py` (3; tarayıcıda 1280 / 1366 / 1920 px ve koyu temada satır ölçümü, "+N proje" açma-kapama, 390 px kart görünümü).
