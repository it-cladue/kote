# 2.5.5 — API'de personel bazında çekim (özet)

2.5.5 yalnız API'ye ekleme yapar; panel ekranları, şema, `.env` ve var olan API anahtarları değişmez. Dış panel artık bir
personelin verisini doğrudan çekebilir. Tam anlatım ve örnek JSON: `DEGISIKLIKLER_v2.5.5-L.md`; başvuru: `API_KULLANIM.md`
§3.2, §3.7, §3.8.

| Ne getirir | Kısaca |
|---|---|
| Tam eşleşen süzgeçler | `/api/v1/kayitlar?personel=210` (birden çok: `personel=210&personel=280` ya da `personel=210,280`, en çok 50; boş personel `__bos__`), `uye_id=`, `ana_uye_id=`, `lead_id=`, `tip=sessiz|telesekreter`, `kaynak=telegram|panel|excel`. Hepsi öbür süzgeçlerle birleşir; `q=` serbest arama olarak kalır. Yanıttaki `suzgec` yeni alanları da yansıtır. |
| `GET /api/v1/personeller` | Kapsamdaki personel kodları: her kişi için toplam / onaylı / bekleyen, ilk ve son kayıt tarihi, projeler, kategori başlıklarına göre sayılar ve o kişinin kayıtlarını getiren hazır `sorgu` parçası (`/api/v1/kayitlar?` + `sorgu`). Sayılar `/kayitlar` toplamıyla ve `/personel-ozet` satırlarıyla birebirdir. Sayfalı (`adet` 1–1000). |
| `/degisiklikler?personel=…` | Yalnız seçili kişilerin değişiklikleri; kişi başka personele taşınırsa `kapsam_disi` listesinde `personel_disi` ile bildirilir. Kural: izlenen bütün kişiler **tek** süzgeçli akışta, **tek** imleçle; süzgeçli ve süzgeçsiz akış aynı tabloya yazmaz. |

Notlar: personel eşleşmesi panelle aynı biçimde harfe duyarlıdır (`Ali` ve `ali` ayrı kişidir); `tip` harfe duyarsızdır ama Türkçe `İ`
Unicode kuralına göre `i` sayılmaz. Panel içindeki Kullanım kılavuzu (PowerShell / curl / Python) tek personel çağrısı örneğiyle
güncellendi.

Testler: `tests/test_v255_api_personel.py` (22); `tests/test_api_kilavuz_235.py` uç sayısı 11.
