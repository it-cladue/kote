# 2.6.0 — Gyazo öncelikli kanıt, personel kodu araması, şifre belirleme ve rol denetimi düzeltmeleri (özet)

Operatör isteği (tek mesaj): personel kodu arandığında yalnız o personel gelsin; Telegram'dan çoğunluk yalnız görsel ekliyor,
öncelik Gyazo linki olsun ve sunucu görseli Gyazo'ya kendisi yüklesin; her görsel hem link hem dosya olarak sunucuda olsun;
"İşlemler" yalnız sahip ve süperadminde görünsün; sahip kullanıcıların şifresini belirleyip görebilsin (kendi şifresini
sıfırlayınca dışarı atılma hatası giderilsin); panel sahip, süperadmin ve proje kullanıcısı gözüyle baştan sona denetlenip
geliştirilsin. Her parçanın tam anlatımı kendi dosyasındadır:

| Bölüm | Ne getirir | Ayrıntı |
|---|---|---|
| P — Arama ve görsel | Ara kutusunda yalnız rakam varsa ve seçili projelerde o kodda personel varsa **yalnız o personelin kayıtları** (tam eşleşme; çipte "Tüm alanlarda ara" ile eski arama); Gelişmiş filtrelerde **Personel kodu (tam)**; Gyazo linki açılmayan kayıtta kırmızı **Link açılmıyor** kutusu ("—" yalnız gerçekten görselsizde); bekleyen küçük resim sayfa yenilenmeden gelir; 10 dakikadan yeni kaydın Gyazo görseli kalıcı önbelleğe yazılmaz; `gyazo-onbellekle --tekrar-tara [--sil]`. API `q` sözleşmesi değişmedi. | `DEGISIKLIKLER_v2.6.0-P.md` |
| Q — Gyazo öncelikli kanıt | Telegram önce Gyazo bağlantısı ister (`TELEGRAM_KANIT_MODU` gyazo_once / yalniz_gyazo / serbest); bağlantısız görsel sunucuda saklanır ve **sunucu Gyazo'ya kendisi yükler** (anahtar yoksa "bekliyor", anahtar kurulup servisler yeniden başlatılınca kendiliğinden); her Gyazo görselinin **kalıcı sunucu kopyası** `data/gorseller/gyazo_kopya/`; panelde (yalnız süperadmin ve sahip) Gyazo rozeti ve eylemleri — Gyazo'ya yükle, Linki yenile, **Gyazo linki hatalı**, Ekleyenden görsel iste (Telegram); gelişmiş filtre `gyazo=bekliyor|hatali|kopyasiz`; ana sayfa uyarısı; Sistem durumu satırı; CLI `gyazo-yukle --bekleyenler`, `gyazo-durum-doldur`. Şema bayrağı `core_schema_260_gyazo`. | `DEGISIKLIKLER_v2.6.0-Q.md` |
| R — Şifre ve görünürlük | Düzenle → İşlemler → **Şifre belirle** (yönetici yazar ya da üretir; "ilk girişte değiştirsin" varsayılan işaretsiz); sahip, yöneticinin belirlediği şifreyi kişi değiştirene kadar **Geçerli şifre → Göster / Kopyala** ile görür (sunucu anahtarıyla şifreli saklanır; kişinin kendi seçtiği şifre saklanmaz; görüntüleme yalnız sahibin İşlem Geçmişi'nde); kendi satırında işlem yapınca oturum düşmez; **İşlem Geçmişi** (menü, `/denetim`, Son işlemler, kayıt geçmişi) yalnız süperadmin ve sahipte; proje kullanıcısına ham işlem hatası metni gitmez; CLI `sifre-sifirla --uret`. Şema bayrağı `core_schema_260_sifre`. | `DEGISIKLIKLER_v2.6.0-R.md` |

## Güncellemeden sonra

- Şemaya yalnız ekleme yapılır; ilk açılışta kendiliğinden (`core_schema_260_gyazo`, `core_schema_260_sifre`). Eski sürüm veritabanını açmaya devam edebilir (geri dönüş çalışır).
- `.env` değişmez. Gyazo anahtarı için `deploy/configure-gyazo.py`, sonra `systemctl restart kanit-web kanit-bot`; adımlar `KURULUM_ADIMLARI_v2.3.md` §13'te.
- `SESSION_SECRET`'ı değiştirirseniz eskisini `SESSION_SECRET_ESKI`'de tutun (saklanan şifreler okunabilsin).
- Gyazo ve dış görsellerin küçük resimleri ilk görüntülemede bir kez yeniden üretilir.
- Eski görünüm kalırsa sayfayı Ctrl+F5 ile yenileyin (stil ve betikler `?v=` ile yenilenir).
- Ertelenen: toplu (çoklu kayıt) "Ekleyenden görsel iste" eylemi (2.6.x).

Testler: `tests/test_v260_p_arama.py`, `tests/test_v260_p_gorsel.py`, `tests/test_v260_q_gyazo_oncelik.py`, `tests/test_v260_q_gyazo_panel.py`,
`tests/test_v260_r_sifre.py`, `tests/test_v260_r_gorunurluk.py` ve tarayıcı betikleri (`tests/v260_*_tarayici*.js`).
