# 2.5.0 — Firma teslim sürümü (özet)

2.5.0, panelin bir firmaya teslim edilmesi için hazırlanan sürümdür. Beş bölümden oluşur; her bölümün tam anlatımı,
ekran görüntüleri ve test listesi kendi dosyasındadır:

| Bölüm | Ne getirir | Ayrıntı |
|---|---|---|
| A — Rol katmanları | Proje admini → **Süperadmin (firma yöneticisi)** → **Sahip (sistem sahibi)**. Teknik sayfalar (Bot, Arşiv, Yedekler, Çalışma ayarları, API anahtarları, Erişim sınırı, Sistem durumu, Veri aktarımı), İşlem Geçmişi'nde IP ve teknik olaylar, "Sistem" bildirimleri yalnız sahibe. Yönetim menüsü **Firma** / **Yalnız sahip** başlıklarıyla. Hesap bazlı rol etiketleri. Teslim kılavuzları. | `DEGISIKLIKLER_v2.5.0-A.md`, `SAHIP_KILAVUZU.md`, `FIRMA_KILAVUZU.md` |
| B — Düzeltme talepleri | Proje admini yanlış girilen kayıt için kayıt penceresinden talep açar (proje, kategori, kişi/üye bilgisi, mükerrer, görsel, silme, diğer); süperadmin **Yönetim → Düzeltme talepleri**'nden tek tıkla uygular ya da not yazarak reddeder; kaydı doğrudan başka projeye taşıyabilir (numara, onay ve görsel korunur). Açık talep rozeti Yönetim düğmesinde. | `DEGISIKLIKLER_v2.5.0-B.md` |
| C — Telegram kişileri | **Kişiler** sayfası: kişiyi tek ya da birkaç projeye sınırlama (tek projede bot proje sormaz), günlük gönderim sınırı, sebepli gönderim durdurma, not, onayla / engelle / tam sıfırla, değişiklik geçmişi. Proje admini kendi projesi için "Gönderemez" işaretler. Satır yoksa bot bugünkü gibi çalışır. | `DEGISIKLIKLER_v2.5.0-C.md` |
| D — Bekleyen onaylar | Tek sayfa: projeye göre gruplu, Bugün / 1–2 gün / 3–6 gün / 7+ gün bantları, satırda Onayla ve Aç, toplu onay, Geri al. Ana sayfada tek kart, zilde tek satır, kendiliğinden açılan pencere yok. Hatırlatma politikası sadeleşti; herkes Şifre sayfasından sıklığını seçer. "Kanıt Kontrolü" → **Liste karşılaştırma**. | `DEGISIKLIKLER_v2.5.0-D.md` |
| E — Veri aktarımı | Sahip için **Yönetim → Veri aktarımı** ve `python -m app.cli disa-aktar`: kayıtlar, yorumlar, projeler, kategoriler, kişiler JSONL + CSV, isteğe bağlı görseller, MySQL / PostgreSQL / SQLite yüklenebilir SQL dökümü, okunur `README_VERI.md`; artımlı aktarım ve eşitleme noktası kuralı; `GET /api/v1/degisiklikler` ile sürekli çekim. | `DEGISIKLIKLER_v2.5.0-E.md`, `API_KULLANIM.md` §3.7 |

## Güncellemeden önce

- Bir **sahip** hesabınız olsun (Kullanıcılar sayfası ya da `python -m app.cli kullanici-rol KULLANICI_ADINIZ sahip`). 2.5.0'dan sonra
  teknik sayfalara süperadmin giremez; sahip yoksa bu sayfalara kimse ulaşamaz (acil durumda CLI komutu yine çalışır).
- `ADMIN_IDS` (Telegram `/admin` komutları) yalnız sistem sahibinin kimliğini içersin.

## Güncellemeden sonra

- Sahip hesabıyla girip Yönetim menüsünde **Yalnız sahip** başlığını görün; süperadmin hesabıyla girip görmediğinizi doğrulayın.
- Firmaya teslim: `SAHIP_KILAVUZU.md`'deki kontrol listesi; firmaya `FIRMA_KILAVUZU.md`.
- Veritabanı yalnız eklemeli tablolar alır: `talepler`, `tg_kisi_ayar`, `tg_kisi_proje`, `bekleyen_tercih`, `veri_aktarimlari`
  (bayraklar `core_schema_250_talep`, `core_schema_250_kisi`, `core_schema_250_bekleyen`, `core_schema_250_aktarim`); `.env` değişmez.
- Yeni / anlamı değişen isteğe bağlı `.env` anahtarları `.env.example` sonundadır (`HATIRLATMA_KAYIT_BAZLI`, `HATIRLATMA_SAATI`,
  `HATIRLATMA_VARSAYILAN`, `GUN_SONU_ALICILAR` artık ek alıcı, `DISA_SAKLA`, `DISA_SAKLA_GUN`, `DISA_SAAT_DILIMI`).

## Birleştirme ve son inceleme notları

Beş bölüm ayrı ekiplerce yazılıp üçer bağımsız incelemeden, düzeltme turundan ve ikişer son kontrolden geçti; D ve E ikinci bir
düzeltme turu daha aldı (D: sayfa içi yenilemede gizli satır sayılarının güncellenmesi, gün sonu ek alıcılarının "Hiç" seçebilmesi;
E: süzgeçli tek seferlik aktarımın eşitleme imlecini ilerletmemesi). Birleştirme sırasında yapılan küçük düzeltmeler: Kullanıcılar
sayfasındaki canlı rol ipucu proje kullanıcıları için nötr ad kullanır; Yönetim düğmesi alt sayfalarında vurgulanır; proje
adminine Kişiler sayfasında "projelerinizde" kapsamı bu ay / toplam için de yazılır; parametreleri bozuk aktarım satırı eşitleme
noktası sayılmaz. Test toplamları `TEST_SONUCLARI.md`'de.
