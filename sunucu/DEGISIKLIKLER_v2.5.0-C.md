# Kanıt Paneli 2.5.0 (C) — Telegram kişi kısıtları ve "Kişiler" sayfası

Bu bölüm, Telegram'dan kanıt gönderen **kişiler** için yeni ayarları anlatır: bir kişiyi tek projeye (ya da birkaç
projeye) sınırlamak, günlük gönderim sınırı koymak ve gönderimi geçici olarak durdurmak. Ayarlar panelden yapılır; botta
yeni bir yönetici komutu yoktur.

Güncelleme her zamanki yolla uygulanır (KURULUM §13). `.env` değişmez. Veritabanına yalnız iki yeni tablo eklenir
(`tg_kisi_ayar`, `tg_kisi_proje`); **hiçbir kişi için ayar yazılmadıkça her şey bugünkü gibi çalışır**: herkes bütün etkin
projelere gönderir, sınır yoktur, kimse durdurulmuş değildir.

## Nerede?

- **Süperadmin ve sahip:** üst menüde **Yönetim → Kişiler**.
- **Proje admini** (bir projede onay yetkisi olan kullanıcı): üst menüde **Kişiler**. Yalnız kendi projelerinde kanıtı
  olan kişileri görür (aşağıya bakın).
- Kişinin kanıt profilinden (**Kişinin kanıtları** sayfası) **Kişi ayarları** düğmesiyle de açılır.

Yalnız okuma yetkisi olan kullanıcılar bu sayfayı görmez.

## Kişiler listesi

Her satırda:

| Sütun | Anlamı |
|---|---|
| Kişi | @kullanıcı adı ya da Telegram'daki ad, altında Telegram ID |
| Durum | **Onaylı** / **Onaysız** / **Engelli**, durdurulduysa ayrıca **Askıda** (ve sebebi) |
| Projeler | **Tüm projeler** ya da proje çipleri; üstü çizili çip = "bu projeye gönderemez" |
| Bugün | bugün gönderdiği kanıt sayısı; sınır varsa **3/5** (dolduysa kırmızı) |
| Bu ay | bu ay gönderdiği kanıt sayısı |
| Son gönderim | "2 saat önce" gibi |
| Düzenle / Kanıtlar | kişi sayfası / kişinin kanıtları |

Üstte arama (ad, @kullanıcı adı, Telegram ID) ve durum süzgeci (Onaylı, Askıda, Engelli, Onaysız, Kısıtı olanlar) vardır.
"Gün" İstanbul saatiyle gece yarısı başlar.

## Kişi sayfası (Düzenle)

### Bir kişiyi tek projeye sınırlamak

1. **Yönetim → Kişiler** → kişinin satırında **Düzenle**.
2. **Projeler** kartında yalnız o projenin **İzinli** kutusunu işaretleyin.
3. **Projeleri kaydet**.

Kişi artık yalnız o projeye gönderebilir. Tek proje kaldığı için Telegram'da **proje sorulmaz**: görseli gönderince
"Proje: GA (size tanımlı tek proje, otomatik seçildi)" yazar ve doğrudan kategori sorulur; "← Geri" ve "Proje seç"
düğmeleri gösterilmez.

- Birden çok projede **İzinli** işaretlerseniz kişi yalnız bu projeleri görür.
- **Hiçbir projede İzinli işaretli değilse kişi bütün projelere gönderebilir** (bugünkü davranış).
- **Gönderemez** o projeyi her durumda kapatır.
- Kişinin "beklenen projesi" (kanıt profilindeki ana proje) varsa kartın üstünde tek tık öneri çıkar:
  **"Beklenen proje GA. — Yalnız beklenen projeye sınırla"**. Beklenen proje kendiliğinden kısıta dönüştürülmez; yalnız öneridir.

### Günlük sınır

**Günlük sınır** kartına sayı yazıp **Sınırı kaydet** (boş = sınırsız, en çok 1000). Sayım İstanbul saatiyle gece
yarısında sıfırlanır. Silinen kanıtlar da sayılır (sil-yeniden gönder ile sınır aşılamaz). Albüm olarak gönderilen
ikinci görsel aynı kanıtın parçasıdır, ayrıca sayılmaz.

### Gönderimi durdurmak

**Gönderimi durdur** kartına sebep yazıp düğmeye basın. Sebep zorunludur ve **kişiye Telegram'da gösterilir**.
Engelden farkı:

- Kişinin onayı ve bot girişi silinmez; **/son** ile kayıtlarını görmeye ve onay bekleyen kaydını düzeltmeye devam eder.
- **Gönderimi yeniden aç** dediğinizde kişi **parola girmeden** kaldığı yerden devam eder.

### Not

**Kimlik** kartındaki not yalnız panelde görünür; kişiye gösterilmez.

### Bot erişimi (onayla / engelle / engel kaldır / tam sıfırla)

Daha önce yalnız **Bot** sayfasındaki bu iş işlemleri artık kişinin sayfasında da var (süperadmin ve sahip). Bot sayfasındaki
teknik bilgiler (günlük, oturumlar, yapılandırma, IP) bu sayfada yoktur.

### "Kişiye Telegram'dan bilgi ver"

Proje, sınır ve durdurma formlarında bu kutu işaretli gelir. İşaretliyse kişiye botta kısa bir mesaj gider:

> **Gönderim izinleriniz güncellendi.**
> İzinli projeler: GA
> Günlük sınır: bugün 2/5

### Değişiklik geçmişi ve iyimser kilit

Sayfanın altında kişiyle ilgili her değişiklik (kim, ne zaman, eski → yeni) ve botun reddettiği denemeler listelenir.
Aynı kayıtlar **İşlem Geçmişi**'nde "Telegram kişisi" hedefiyle görünür; projeye bağlı değişiklikleri o projenin
kullanıcıları da görür.

İki kişi aynı sayfayı aynı anda değiştirirse ikinci kaydeden "Bu kişinin ayarları siz sayfayı açtıktan sonra başka biri
tarafından değiştirildi" uyarısı alır; sayfayı yenileyip yeniden yapmalıdır.

## Proje admini ne yapabilir?

- Listede yalnız **kendi onay projelerinde** kanıtı ya da kuralı olan kişileri görür; başka kişilerin sayfası açılmaz.
- Kişi sayfasında yalnız **kendi projelerini** görür ve yalnız **Gönderemez** işaretini açıp kapatabilir
  ("bu kişi benim projeme göndermesin").
- Günlük sınırı, durdurmayı, izinli projeleri ve bot erişimini **değiştiremez** (salt okunur görür).
- Süperadminin koyduğu "İzinli" kuralı korunur: proje admini Gönderemez işaretini kaldırınca önceki kural geri gelir.
  Süperadmin bu arada kişinin projelerini yeniden kaydettiyse (ör. kişiyi tüm projelere açtıysa) eski kural geri gelmez;
  süperadminin son kaydı geçerlidir.
- "Bugün" sayısı proje admini için yalnız **kendi projelerindeki** kanıtları sayar ("bugün (projelerinizde)"); kişinin
  günlük sınırı ise tüm projeler içindir.

## Kişi Telegram'da ne görür?

| Durum | Botun mesajı |
|---|---|
| Tek izinli proje | "Proje: **GA** (size tanımlı tek proje, otomatik seçildi). Şimdi kategoriyi seçin." |
| Birkaç izinli proje | Proje düğmelerinde yalnız izinli projeler; ⚡ Son kullanılan kısayolu izinsiz projeyi önermez |
| Eski / izinsiz proje düğmesi | "Bu projeye kanıt gönderme izniniz yok. İzinli projeleriniz: A, B." |
| Hiç izinli proje kalmadı | "Size tanımlı etkin bir proje yok; şu an kanıt gönderemezsiniz. Bilgi için yöneticinize başvurun." |
| Günlük sınır doldu | "Bugünkü gönderim sınırınız doldu (5). Yarın devam edebilirsiniz." |
| Gönderim durduruldu | "Kanıt gönderiminiz yöneticiniz tarafından durduruldu. Sebep: … Bilgi için yöneticinize başvurun." |
| /kimim | Telegram ID ve ad; kısıt varsa ayrıca: gönderim durumu, izinli projeler, "Günlük sınır: bugün 2/5" |

Kısıt **onaya basıldığı anda** yeniden denetlenir: kişi ekranı açıkken sınır dolarsa ya da proje kapatılırsa kayıt
yazılmaz ve kişi nedenini görür (proje kapandıysa proje seçimine döner; sınır/durdurma varsa işlem kapanır).

## Sık sorulanlar

- **Engelle ile durdur arasındaki fark?** Engel botu tamamen kapatır ve bot girişini siler (engel kaldırılınca kişi bot
  parolasını yeniden yazar). Durdurma yalnız yeni kanıtı engeller, sebebi gösterir, kaldırılınca parola gerekmez.
- **Kısıtları bottan değiştirebilir miyim?** Hayır; bilinçli olarak yalnız panelden. `ADMIN_IDS` komutları değişmedi.
- **API'de görünüyor mu?** Hayır; bu sürümde API'ye kişi kısıtı eklenmedi.

## Koordinatör için

**README cümlesi:**
2.5.0 ile Telegram kişileri için **Kişiler** sayfası gelir (süperadmin/sahip: Yönetim → Kişiler; proje admini: üst menüde
Kişiler): bir kişiyi tek ya da birkaç projeye sınırlama (tek projede bot proje sormaz), günlük gönderim sınırı (İstanbul gece
yarısı sıfırlanır), sebepli gönderim durdurma (parolasız yeniden açılır), not, onayla/engelle/tam sıfırla ve değişiklik
geçmişi; proje admini yalnız kendi projesi için "Gönderemez" işaretler; satır yoksa davranış değişmez (`DEGISIKLIKLER_v2.5.0-C.md`).

**KURULUM §13 paragrafı:**
2.5.0 (C) ile gelenler: (aynı indirme + güncelleme yolu; `.env` değişmez, veritabanına yalnız iki eklemeli tablo —
`tg_kisi_ayar`, `tg_kisi_proje`; kimse için ayar yazılmadıkça bot bugünkü gibi çalışır) **Yönetim → Kişiler** sayfası:
Telegram'dan kanıt gönderen her kişi için durum, izinli projeler, "bugün x/y", bu ay ve son gönderim; **Düzenle** ile
kişiyi tek projeye sınırlama (botta proje sorulmaz, otomatik seçilir), günlük sınır, sebepli **Gönderimi durdur** (sebep
kişiye gösterilir; kaldırınca parola gerekmez), not ve onayla / engelle / engel kaldır / tam sıfırla. Proje adminleri üst
menüdeki **Kişiler**'den yalnız kendi projelerindeki kişileri görür ve yalnız kendi projeleri için "Gönderemez" işaretler.
Değişiklikler İşlem Geçmişi'ne "Telegram kişisi" hedefiyle yazılır. Güncellemeden sonra kontrol: Yönetim → Kişiler'de
bir deneme kişisini tek projeye sınırlayın, o kişi Telegram'dan görsel gönderince "size tanımlı tek proje, otomatik seçildi"
yazmalı; ardından kısıtı kaldırın. Ayrıntı: `DEGISIKLIKLER_v2.5.0-C.md`.

**TEST_SONUCLARI satırı:**
2.5.0-C Telegram kişi kısıtları ve Kişiler sayfası (`python3 -m pytest -q tests --deselect tests/test_paket_manifesti.py` →
**759 passed** (2.4.2 tabanındaki 742 + 17 yeni)): yeni `tests/test_v250_c.py` 17 test — satır yoksa eski davranış (bütün projeler, /kimim ek satırsız, geçiş
bayrağı); izinsiz proje klavyede yok ve elle gönderilen `p:` düğmesi reddedilir (İşlem Geçmişi satırı); tek izinli projede
otomatik seçim, geri/iptal → proje düğmeleri gizli, Lead akışı aynı yardımcıdan; hiç izinli proje kalmayınca akış kapanır;
günlük sınır akış başında (görsel ve Lead) ve kayıt anında (açık oturum; kalıcı kopya silinir, update yeniden denenmez);
kayıt anında yasaklanan proje proje adımına döner; albümün 2. görseli sayılmaz; İstanbul gece yarısı sıfırlama (TZ=UTC
sunucuda); askı sebebi gösterilir, onay/giriş silinmez, kaldırınca parolasız devam; /kimim kısıtları; ⚡ Son kullanılan
kısıtı aşamaz; panel: yönetici dizin/arama/süzgeç, proje kuralı + bot_giden bildirimi + proje alanlı denetim, sınır,
sebepsiz durdurma 400; iyimser kilit 409; proje admini yalnız kendi projesindeki kişiyi görür, başka kişi 403, başka proje
ve sınır/durdurma/engel/izinli 403, yalnız "Gönderemez" işaretler, yöneticinin izinli kuralı korunur ve geri gelir,
İşlem Geçmişi kapsamı; okuma yetkilisi 403; beklenen projeye tek tık sınırlama (ana_proje göç etmez) ve
onayla/engelle/engel kaldır/tam sıfırla (denetim hedefi tg_kisi). Bot testlerinin 8'i 2.4.2 kodunda (517ad8d) başarısız
olur (aynı akış, kısıtlar ham SQL ile yazılarak). Chromium senaryosu `tests/kisiler_tarayici.js` 1366 ve 390 px
(süperadmin ve proje admini; yatay taşma yok; ekran görüntüleri).

**`_REQUIRED_APP_FILES` (deploy/update-support.py) eklemeleri:** `kisi_kisit.py`, `kisiler.py`
(ayrıca yeni şablonlar `templates/kisiler.html`, `templates/kisi_duzenle.html` ve `static/kisiler.css` pakette olmalı).

**Diğer notlar (birleştirme):**
- `db._ready` / `baglan`: bayrak `core_schema_250_kisi`, `kisi_kisit.ensure_schema(conn)` (diğer takımların bayraklarıyla yan yana).
- `panel.py`: dosya sonunda `kisiler.kaydet(app, …)`; `_denetim_sorgu` proje kullanıcısı kapsamına `hedef_turu='tg_kisi'`
  ve `d.proje` ile kayıtsız satırlar eklendi (tek satır).
- `base.html`: Yönetim menüsünde **Kişiler** (yonetim_aktif'e `kisiler.liste`, `kisiler.duzenle`); admin olmayan proje
  admini için üst menüde **Kişiler** (`kisiler_menu` şablon değişkeni). Takım A menüyü "Firma" başlığına taşırken bu iki
  bağlantıyı korumalı.
- `bot.py`: `_proje_adimina_gec` her "proje adımına git" dalının ortak yardımcısıdır; `_show` proje otomatik seçildiyse
  `back:project` / `cancel:project` düğmelerini süzer; `_commit_record` içinde kişi kısıtı yeniden denetlenir
  (`KisiReddi`, onay dalında yakalanır). Takım E'nin `guncelleme` satırı ekleme sütunlarındadır, çakışmaz.
- `/bot` sayfasının dekoratörüne dokunulmadı (Takım A).
