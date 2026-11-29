# Kanıt Paneli 2.5.0 (E) — Veri aktarımı: başka bir panele / veritabanına taşıma

Bu bölüm, kanıt verisinin firmanın kendi paneline (MySQL, PostgreSQL ya da SQLite veritabanına) **tek seferde** taşınmasını ve
sonrasında **sürekli güncel** tutulmasını sağlar. Var olan Excel çıktısı (**Çıktı** sayfası, `/disa-aktar.xlsx`) olduğu gibi kalır;
yeni özelliğin adı **Veri aktarımı**dır ve yalnız **sahip** (sistem sahibi) kullanır.

Güncelleme mevcut yolla uygulanır (KURULUM §13, `deploy/apply-update.sh`); `.env` değişmez. Veritabanına yalnız ekleme yapılır
(yeni tablo `veri_aktarimlari`, yeni dizin `ix_kayit_guncelleme`, bayrak `core_schema_250_aktarim`); ilk açılışta boş
"son değişiklik zamanı" alanları bir kez doldurulur (aşağıda).

## Operatör ne alır

### 1. Tek komutla paket (sunucuda)

```bash
sudo runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli disa-aktar --durum hepsi --gorseller --sql mysql
```

Komut çıktısı:

```
/opt/kanit-paneli/data/disa/kanit-aktarim-20261128-101500.zip
VERI_AKTARIMI_TAMAM: 12840 kayıt, 3121 yorum, 11902 görsel (938 eksik), 2140,5 MB · sonraki artımlı aktarım: --sonra "2026-11-28 10:15:00"
Yükleme: unzip kanit-aktarim-20261128-101500.zip && mysql --default-character-set=utf8mb4 -u KULLANICI -p VERITABANI < veritabani-mysql.sql
```

Süzgeçli pakette (proje, kanıt tarihi ya da `--durum hepsi` / `silinenler` dışında bir durum) ikinci satırın sonu "süzgeçli paket: eşitleme noktası
değil" olur (aşağıda "Sonra: yalnız değişenler").

Seçenekler: `--proje OF,PA` · `--durum hepsi|onayli|bekleyen|silinenler` (silinenler = silinmişler dahil hepsi) ·
`--baslangic YYYY-AA-GG --bitis YYYY-AA-GG` (kanıt tarihi) · `--sonra "YYYY-AA-GG SS:DD:ss"` ya da `--son-aktarimdan` (yalnız
değişenler) · `--gorseller` · `--sql mysql|postgresql|sqlite` · `--cikti /klasor` (paketi ayrıca oraya kopyalar) · `--tahmin`
(paket yapmadan yalnız "yaklaşık N kayıt, M görsel, ~X MB") · `--json`. Hata olursa `Hata: …` yazar ve çıkış kodu 1 olur.

### 2. Panelden: Yönetim → Veri aktarımı (yalnız sahip)

- Form: projeler, durum, kanıt tarihi aralığı, "yalnız şu andan sonra değişenler" (son aktarımın değeriyle hazır gelir),
  "Görselleri pakete ekle", SQL dili (yok / SQLite / MySQL / PostgreSQL).
- **Boyutu tahmin et**: başlatmadan önce "yaklaşık 12840 kayıt, 11902 görsel, ~2140,5 MB" gibi bir satır gösterir; sunucuda
  kopyası olmayan görsel sayısını da söyler.
- **Aktarımı başlat**: paket arka planda hazırlanır (sayfa beklemez; aynı anda tek aktarım). Sayfa ilerlemeyi gösterir.
- **Son aktarımlar**: tarih, kim (panel ya da sunucu komutu), süzgeç, kayıt / görsel sayısı, boyut, **İndir** ve **Sil**. İndirme
  büyük dosyada kesilirse kaldığı yerden sürer. Sunucuda komutla alınan paketler de bu listede görünür.
- Saklama: en yeni 5 paket tutulur, 7 günden eski paketler silinir (en yenisi her durumda kalır). Ayar: `.env` içinde
  `DISA_SAKLA=5`, `DISA_SAKLA_GUN=7`. Diskte yer yetmeyecekse aktarım başlamadan Türkçe açıklamayla durur.
- İşlem Geçmişi'ne her aktarım (**Veri aktarımı**), her indirme (**Veri aktarımı indirme**) ve silme yazılır.
- Süperadmin ve proje kullanıcıları bu sayfayı göremez (403); menüde de yalnız sahipte "Yalnız sahip" başlığı altında çıkar.

### 3. Paketin içi (`kanit-aktarim-YYYYAAGG-SSDDSS.zip`)

| Dosya | İçerik |
|---|---|
| `README_VERI.md` | Türkçe alan sözlüğü (her sütunun anlamı), kimlik/silme/saat kuralları, yükleme komutları, dosya özetleri |
| `kayitlar.csv` | Kayıtlar — Excel'de çift tıklayınca doğru açılır (UTF-8 BOM, `;` ayraç, CRLF, tarih `YYYY-AA-GG SS:DD:ss`) |
| `kayitlar.jsonl` | Aynı kayıtlar, satır başına bir JSON (programla okumak için) |
| `yorumlar.csv` / `yorumlar.jsonl` | Yorumlar, sorular, yanıtlar |
| `projeler.csv`, `kategoriler.csv` | Katalog (kategorinin açık olduğu projeler ve ek soruları dahil) |
| `kisiler.csv` | Bu kayıtları Telegram'dan ekleyen kişiler: numara, ad, kullanıcı adı, beklenen proje, onaylı/engelli (not yok) |
| `gorseller/` | `gorseller/<kayıt no>.<uzantı>`, ikinci görsel `gorseller/<kayıt no>-2.<uzantı>` (yalnız "görseller" seçilince) |
| `gorsel_eksik.csv` | Sunucuda kopyası olmadığı için pakete konamayan görseller (bağlantıları kayıtta durur) |
| `veritabani-<dil>.sql` | Seçilen veritabanına doğrudan yüklenen SQL dökümü (yalnız SQL dili seçilince) |
| `manifest.json` | Sayılar, süzgeçler, bir sonraki artımlı aktarımın değeri (yalnız eşitleme noktasında; süzgeçli pakette `null` ve `esitleme_noktasi: false`), her dosyanın SHA-256 özeti |

Kurallar (README_VERI.md'de de yazar):
- Kayıt numarası (`id`) kalıcıdır; dış sistemde birincil anahtar olarak onu kullanın.
- Silme yumuşaktır: kayıt pakette `silindi=1`, `durum=silindi` olarak durur.
- Saatler sunucunun yerel saatidir (Europe/Istanbul; `.env` `DISA_SAAT_DILIMI` ile değişir); `*_iso` alanları `+03:00` farkıyla verir.
- CSV'de `=`, `+`, `-`, `@` ile başlayan metnin başına `'` konur (Excel formül çalıştırmasın). Veritabanına yüklerken CSV yerine
  SQL ya da JSONL dosyasını kullanın.
- Görseller yalnız sunucuda zaten bulunan dosyalardan alınır; aktarım internete çıkmaz. Hepsini almak için önce `gyazo-onbellekle`.

## MySQL'e adım adım yükleme

1. Paketi sunucudan alın: panelde **İndir** ya da `scp sunucu:/opt/kanit-paneli/data/disa/kanit-aktarim-….zip .`
2. Açın: `unzip kanit-aktarim-….zip -d kanit-paket && cd kanit-paket`
3. Veritabanını bir kez oluşturun:
   `mysql -u root -p -e "CREATE DATABASE kanit CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"`
4. Yükleyin: `mysql --default-character-set=utf8mb4 -u KULLANICI -p kanit < veritabani-mysql.sql`
5. Denetleyin: `mysql -u KULLANICI -p kanit -e "SELECT COUNT(*) FROM kp_kayitlar; SELECT COUNT(*) FROM kp_yorumlar;"` —
   sayılar komut çıktısındaki / README_VERI.md'deki sayılarla aynı olmalı.
6. Görselleri kendi panelinizin dosya klasörüne kopyalayın (`gorseller/`); `kp_kayitlar.gorsel_dosya` hangi dosyanın hangi kayda ait
   olduğunu söyler.

Dosya `SET NAMES utf8mb4` ile başlar (emoji ve Türkçe karakter sorunsuz), tablolar `InnoDB / utf8mb4` kurulur, tarihler
`DATETIME` olur (okunamayan eski tarih boş kalır, ham hâli `tarih_ham`'da). Satırlar 500'erli gruplar hâlinde
`INSERT … ON DUPLICATE KEY UPDATE` ile eklenir: aynı dosyayı **iki kez çalıştırmak güvenlidir**, artımlı paketler sırayla uygulanabilir.
Tablo ve sütun adları ters tırnak içindedir (`` `mod` `` MySQL'de ayrılmış kelimedir); kendi sorgularınızda `kp_kategoriler` tablosunun
`mod` sütununu da `` `mod` `` diye yazın. Metin alanlarında uzunluk sınırı yoktur (uzun "tip" ya da not yüklemeyi kesmez); yalnız proje /
kategori kodu gibi birincil anahtarlar `VARCHAR(191)`'dir.

## PostgreSQL'e adım adım yükleme

1–2. Aynı (paketi alın, açın).
3. `createdb kanit` (bir kez; gerekirse `sudo -u postgres createdb -O KULLANICI kanit`).
4. `psql -d kanit -v ON_ERROR_STOP=1 -f veritabani-postgresql.sql`
5. `psql -d kanit -c "SELECT COUNT(*) FROM kp_kayitlar;"`

Dosya `client_encoding UTF8` ve `standard_conforming_strings on` ile başlar; `INSERT … ON CONFLICT (id) DO UPDATE` kullanır
(iki kez çalıştırmak güvenli). Tablo ve sütun adları çift tırnaklıdır (küçük harf oldukları için sorgularda tırnaksız da yazılabilir).
Bu sürümün testleri dökümü (300 karakterlik "tip" dahil) gerçek bir PostgreSQL sunucusuna iki kez yükleyip sayıları karşılaştırır.

SQLite için: `sqlite3 kanit.db < veritabani-sqlite.sql`.

## Sonra: yalnız değişenler

- **Paketle:** her gün/hafta `disa-aktar --durum hepsi --sql mysql --son-aktarimdan` → yalnız bu arada düzenlenen, onaylanan, onayı
  kaldırılan, silinen ya da yorum yazılan kayıtlar (bütün yorumlarıyla) gelir. Aynı `mysql … < veritabani-mysql.sql` komutuyla yükleyin.
  - **Eşitleme noktası:** bir aktarımın zamanı yalnız aktarım **süzgeçsizse** bir sonraki "yalnız değişenler" aktarımının başlangıcı
    olur: proje ve kanıt tarihi süzgeci yok, durum "Hepsi" (ya da aktarımın kendisi artımlı). Yalnız bir proje, bir tarih aralığı ya
    da yalnız onaylılar için alınan tek seferlik paket eşitleme noktası **değildir**: `--son-aktarimdan` ve paneldeki düğme onu atlar,
    en son süzgeçsiz aktarımın zamanını kullanır. (Önceden en yeni paketin zamanı alınıyordu; iki eşitleme arasında alınan süzgeçli
    bir paket, süzgecin dışında kalıp bu arada değişen kayıtların hedefe hiç gitmemesine yol açıyordu.) Süzgeçli paketin README_VERI.md
    dosyası "eşitleme noktası değil" der ve bir sonraki değer vermez; `manifest.json`'da `sonraki_sonra` boştur.
  - `--son-aktarimdan`, `--proje` / `--baslangic` / `--bitis` ile birlikte verilirse komut Türkçe hatayla durur (çıkış kodu 1).
    Henüz süzgeçsiz aktarım yoksa da durur: önce bir kez `disa-aktar --durum hepsi` alın.
  - Artımlı pakette **durum süzgeci uygulanmaz**: "yalnız onaylı" seçseniz de onayı kaldırılan kayıt `onayli=0` ile gelir; hedefte
    yalnız onaylıları tutuyorsanız `onayli=0` ya da `silindi=1` gelenleri kendi tablonuzdan çıkarın. Proje / tarih süzgeci ise
    uygulanır; eşitleme için proje / tarih süzgeci koymayın.
  - Bir sonraki aktarımın değeri paket anından 5 saniye geridedir: o anda biten bir yazım kaçmaz; birkaç kayıt iki pakette birden
    görünebilir (upsert sayesinde zararsız).
  - Panelde "Yalnız şu andan sonra değişenler" alanı her zaman **boş** gelir (boş = bütün kayıtlar). Son eşitleme noktasından beri
    değişenler için alanın altındaki **Yalnız son aktarımdan beri değişenler** düğmesine basın (eşitleme noktası yoksa düğme görünmez);
    alan doluyken formda "Artımlı aktarım açık" uyarısı görünür, Durum seçenekleri kapanır (artımlıda uygulanmaz) ve proje / tarih
    seçilirse aktarımın eşitleme noktası olmayacağı yazar. "Son aktarımlar" listesinde her başarılı paketin altında ya eşitleme
    noktasının değeri ya da "eşitleme noktası değil" yazar.
- **API ile (5 dakikada bir):** `GET /api/v1/degisiklikler?sonra=<imleç>` eklenen/güncellenen kayıtları (her biri bütün yorumlarıyla),
  silinenleri ve (yalnız onaylı anahtarda) onayı kaldırılanları verir; `GET /api/v1/yorumlar?sonra_id=` toplu yorum okuma içindir
  (eşitlemede değil); `GET /api/v1/projeler`, `/kategoriler`
  kataloğu. Hazır Python betiği: API_KULLANIM.md §3.7. `/api/v1/kayit/<id>` artık `ETag` taşır (değişmediyse 304), kayıt listelerinde
  `guncelleme` ve `surum` alanları vardır.

## Hiçbir zaman dışarı verilmeyenler

Panel kullanıcı hesapları ve parolaları (özetleri dahil), iki adımlı doğrulama anahtarları ve kurtarma kodları, güvenilen cihazlar,
API anahtarları ve izinli IP listeleri, bütün IP adresleri (İşlem Geçmişi, API günlüğü), oturumlar, botun ham Telegram iletileri ve
oturum durumu, Telegram sohbet / mesaj / dosya numaraları, kaydın ham iç anahtarı (yerine özeti verilir), panel ayarları, bildirimler,
İşlem Geçmişi, `.env` ve bot jetonları. Paket bir **sütun izin listesiyle** yazılır (veritabanı kopyası ya da yedek dosyası asla
pakete girmez); testler sahte parola özeti, 2FA anahtarı, API anahtarı, IP ve Telegram verisi koyup paketin hiçbir dosyasında
görünmediğini doğrular. Paket hazırlanırken alınan geçici veritabanı kopyası (sırlar içerir) 600 izinle açılır ve iş bitince — hata
olsa da — silinir.

## Veri düzeltmeleri (otomatik)

- Telegram botunun eklediği kayıtlarda "son değişiklik zamanı" (`guncelleme`) artık ilk kayıtta da dolu.
- Bir kayda yorum yazılınca kaydın `guncelleme` alanı ilerler (düzenleme sayacı `surum` değişmez; açık düzenleme formları bozulmaz).
- İlk açılışta boş `guncelleme` alanları bir kez doldurulur: önce onay zamanı, sonra kaydın sisteme girdiği an, en son kanıt tarihi
  (ileri tarihli değer bugüne kırpılır). Bu sayede eski Telegram kayıtları da artımlı aktarımda ve API'de görünür.

## Koordinatör için

**README cümlesi** (özellikler listesine):
> **Veri aktarımı (2.5.0, yalnız sahip):** Yönetim → Veri aktarımı ya da sunucuda `python -m app.cli disa-aktar` bütün kanıt verisini
> (isteğe bağlı görseller ve MySQL / PostgreSQL / SQLite dökümüyle) tek ZIP paketine yazar; şifre, 2FA, API anahtarı, IP ve ham
> Telegram verisi asla girmez. Sürekli eşitleme için `GET /api/v1/degisiklikler` (API_KULLANIM.md §3.7).

**KURULUM §13 paragrafı:**
> 2.5.0 ile gelen **Veri aktarımı** ek kurulum istemez: güncelleme ilk açılışta `veri_aktarimlari` tablosunu ve `ix_kayit_guncelleme`
> dizinini ekler, boş `guncelleme` alanlarını bir kez doldurur (büyük veritabanında birkaç saniye sürebilir). Paketler
> `/opt/kanit-paneli/data/disa/` altına yazılır (kanit 700, dosyalar 600; kanit-web birimi zaten yalnız `data/` altına yazabilir).
> İsteğe bağlı `.env` ayarları: `DISA_SAKLA` (varsayılan 5 paket), `DISA_SAKLA_GUN` (7), `DISA_SAAT_DILIMI` (Europe/Istanbul).
> Denemek için: `sudo runuser -u kanit -- /opt/kanit-paneli/.venv/bin/python -m app.cli disa-aktar --tahmin`.

**TEST_SONUCLARI satırı:**
> 2.5.0-E (veri aktarımı): `tests/test_v250_e.py` 40 test — göç/backfill, bot ve yorum `guncelleme`, izin listesi (3 SQL diliyle,
> sahte sırlar hiçbir dosyada yok), CSV BOM/`;`/CRLF/formül güvenliği, JSONL gidiş-dönüş, görsel adları ve eksik listesi, tahmin,
> artımlı paket (düzenleme + silme + yeni yorum = tam olarak bunlar), SQL dökümleri iki kez yükleme (sqlite; postgresql sözdizimi
> sqlite'ta; mysql kaçışları çözülerek sqlite'ta; gerçek PostgreSQL sunucusunda iki kez, sunucu yoksa atlanır), anlık kopya
> başarı/hata temizliği, saklama, sahip sayfası 403 matrisi, arka plan işi + Range'li indirme + denetim, CLI ve sahip kapısı,
> `/api/v1/degisiklikler` imleç/tombstone/eşzamanlı düzenlemede boşluk yok, yalnız onaylı `kapsam_disi`, yorumlar/projeler/kategoriler,
> ETag/304; düzeltmeler: SQL adları her dilde tırnaklı (MySQL `mod`), anahtar dışı metin sınırsız (gerçek PostgreSQL'de 300 karakterlik tip),
> ZIP imleci 5 sn geri paylı (geç biten yazım kaçmaz), artımlıda durum süzgeci yok + bütün yorumlar, `/degisiklikler` yorumları kayıtla
> verir, `/gorsel` `no-store` kalır, sahip sayfasında artımlı alan boş gelir; eşitleme noktası: süzgeçli tek seferlik paket
> (proje / tarih / yalnız onaylı) imleci ilerletmez — `--son-aktarimdan` ve paneldeki düğme son süzgeçsiz aktarımı kullanır, araya giren
> süzgeçli paket başka projede değişen kaydı kaybettirmez; `--son-aktarimdan` + `--proje`/`--baslangic`/`--bitis` reddedilir; süzgeçli
> paketin README_VERI'si sonraki değer vermez; artımlı alan doluyken Durum seçenekleri kapalı.

**`deploy/update-support.py` `_REQUIRED_APP_FILES`** — eklenecek: `"veri_aktarimi.py"` (şablon `templates/veri_aktarimi.html` de pakette olmalı).

**Diğer takımlarla birleştirme notları:**
- Takım A: `base.html` "Yalnız sahip" grubuna `Veri aktarımı` bağlantısı ve `yonetim_aktif` listesine `'veri_aktarimi.sayfa'` eklendi
  (yer tutucu yorumunuzun yerine bu satır gelir). Uçlar `panel.sahip_gerekli` ile kayıtlıdır (kayıt anında sarılır; sizin
  `sahip_gerekli` / `teknik_mi` değişikliğiniz kendiliğinden geçerli olur) ve `yetki.SAHIP_GEREKLI_EYLEMLER` kümesine
  `veri_aktarimi.*` adlarıyla eklenir. `veri_aktarimi`, `veri_aktarimi_indir`, `veri_aktarimi_sil` denetim adlarını TEKNIK_ISLEMLER
  kümesine ekleyin (süperadmin görmesin).
- `db._ready` koşuluna `core_schema_250_aktarim` eklendi; göç `veri_aktarimi.ensure_schema(conn)` ile (diğer takımların
  bayraklarıyla yan yana durur).
- `app/api.py`: `KAYIT_ALANLARI` sonuna `guncelleme`, `surum`; yeni uçlar `/degisiklikler`, `/yorumlar`, `/projeler`, `/kategoriler`;
  `_etagli` ile dönen JSON'da `Cache-Control: private, no-cache` (`g.api_etag_onbellek` işareti; panel.py `headers()` yalnız bu
  işaretli yanıtlarda değeri ezmez, `/api/v1/gorsel/<id>` eskisi gibi `no-store`). `api_kilavuz.UCLAR` 4 satır
  ve `ORNEK_KAYIT` `guncelleme`/`surum` aldı (`tests/test_api_kilavuz_235.py` buna göre güncellendi: uç sayısı 10).
- Takım B (`kayit_tasi`) ve diğer kayıt güncelleyen kodlar `guncelleme=simdi()` yazmaya devam etmeli; taşınan kayıt böylece
  artımlı pakette ve `/degisiklikler`'de görünür.
