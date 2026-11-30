# 2.5.4 — Görselsiz SMS kanıtı, "Bu ay" varsayılanı ve PowerShell düzeltmeleri (özet)

2.5.4, operatörün geri bildirimleriyle yapılan küçük bir düzeltme turudur. Şema ve `.env` değişmez; yeni ayar yoktur.
İki bölümün tam anlatımı kendi dosyasındadır:

| Bölüm | Ne getirir | Ayrıntı |
|---|---|---|
| K1 — Görselsiz SMS kanıtı | Panelden **Kanıt ekle** formunda görsel bağlantısı zorunlu değil (verilirse yine denetlenir; yalnız ikinci alan doluysa ilk görsel olur). Görselsiz kayıt listede "Görsel yok", pencerede "Bu kayıtta görsel yok (panelden görselsiz eklendi)", giriş tipi "Panel (görselsiz)"; Excel'de hücre boş, API'de `link` null; Gyazo dönüştürme kibarca reddedilir; mükerrer uyarısı bağlantısız da çalışır. Görsel sonradan **Düzenle** (panel kaydı) ya da düzeltme talebi **Görseli değiştir / ekle** ile eklenir. | `DEGISIKLIKLER_v2.5.4-K1.md` |
| K2 — Kayıtlar "Bu ay" | Kayıtlar süzgeçsiz açıldığında İstanbul takvimine göre bu ayı, en yeni kayıt üstte gösterir. Çipte dönem ve **Tümü**; `donem=` kodları; arama ve bildirim bağlantıları tüm tarihlerde; "Onay bekleyen" sekmesinde ay dışındaki bekleyenler için not; sayı taşıyan bütün bağlantılar `donem=hepsi` ile iner; **Excel (bu görünüm)** açık sekmeyi ve dönemi izler. Bekleyen onaylar ve Çıktı sayfaları değişmedi. | `DEGISIKLIKLER_v2.5.4-K2.md` |

Ayrıca (koordinatör): bütün JSON yanıtları `Content-Type: application/json; charset=utf-8` taşır (Windows PowerShell 5.1'in
`Invoke-RestMethod` komutu Türkçe harfleri doğru çözer); API anahtarları sayfasındaki Kullanım kılavuzunda **Windows PowerShell**
örneği ilk sıraya alındı, curl bloğunun ilk satırı PowerShell'de çalışmayacağını söyler (`curl` orada Invoke-WebRequest'tir ve
"SessionVariable" hatası verir); `API_KULLANIM.md` §2'ye aynı not eklendi.

## Güncellemeden sonra

- Kayıtlar sayfası ilk açılışta yalnız bu ayı gösterir; eski kayıtlar için çipteki **Tümü**'ne basın ya da arama yapın.
- SMS kanıtı eklerken görsel bağlantısı boş bırakılabilir; sonradan eklemek için kayıt penceresinde **Düzenle**.
- API'yi Windows'tan deneyenler kılavuzdaki PowerShell bloğunu kullansın.

Testler: `tests/test_v254_k1_gorselsiz.py` (26), `tests/test_v254_k2_bu_ay.py` (21), `tests/test_api_kilavuz_235.py` (charset ve kılavuz sırası);
tüm zamanı varsayan eski testler `donem=hepsi` ile güncellendi.
