# 2.5.6 — Kategori kapsamlı hesaplar ve görünüm düzeltmeleri (özet)

İki bölümden oluşur; tam anlatım kendi dosyasındadır:

| Bölüm | Ne getirir | Ayrıntı |
|---|---|---|
| M — Kategori kapsamı | Proje kullanıcısına proje başına kategori kapsamı: Kullanıcılar → Yeni kullanıcı / Düzenle → **Kategoriler: Tümü / Seçili** (katalog kategorileri + "Manuel kayıt" + "(boş)"); sahip ve süperadmin verir. Kapsamlı kişi kapsamı dışındaki kayıtları listede, sayaçlarda, süzgeç seçeneklerinde, kayıt penceresinde, Bekleyen onaylarda, ana sayfada, Raporda, Çıktıda, profilde, bildirimlerde ve aramada görmez; onaylayamaz, düzenleyemez, silemez, taşıyamaz, kategorisini kapsam dışına çıkaramaz. Kayıtlar sayfasında "OF projesinde yalnız şu kategorileri görüyorsunuz: …" notu. Mevcut hesaplar değişmez (kapsam yok = tüm kategoriler). CLI: `kullanici-rol <ad> --kategori OF=CVPS,DDS` / `--kategori-temizle OF`. Telegram botu ve API anahtarları bu kapsamdan bağımsızdır. | `DEGISIKLIKLER_v2.5.6-M.md` |
| N — Görünüm | Site genelinde tek çip/rozet ölçüsü (proje çipi, durum etiketi, rozetler, talep ve bekleme etiketleri aynı yükseklik, dolgu ve yazı boyu; çok yetkili hesabın çipi küçülmez, kesilmez), tablo hücreleri dikey ortalı, düğme / girdi / seçim kutuları satır içinde tek yükseklik (Kayıtlar araç satırı, Rapor ve ana sayfa süzgeci, Talepler, Kişiler), telefonda yatay taşma yok; süperadmin ve sahip Kullanıcılar listesinde "Tüm projeler" çipiyle görünür. Davranış değişmez. | `DEGISIKLIKLER_v2.5.6-N.md` |

## Güncellemeden sonra

- Şema yalnız ekleme (`panel_kullanici_kategori`); `.env` değişmez; yeni ayar yok.
- Eski görünüm kalırsa sayfayı Ctrl+F5 ile yenileyin (stil dosyaları `?v=` ile yenilenir).
- Kategori kapsamı vermek için Kullanıcılar → Düzenle → projede **Kategoriler: Seçili**.

Testler: `tests/test_v256_kategori_kapsam.py` (22, Playwright senaryosu dahil), `tests/test_v256_gorunum.py` (6, tarayıcıda ölçüm).
