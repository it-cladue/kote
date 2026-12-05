# 2.6.0 — Takım R: şifre belirleme ve görme, kendi hesabında dışarı atılma hatası, İşlem Geçmişi yalnız yöneticide

Bu belge sistem sahibi (operatör) için yazıldı. Kısaca: artık bir kişinin yeni şifresini **siz yazabilir ya da
ürettirebilirsiniz**; sizin ya da firma yöneticisinin belirlediği şifreyi, kişi değiştirene kadar **her zaman
görebilirsiniz**. Kendi satırınızda işlem yapınca panelden atılmazsınız. Proje kullanıcıları **İşlem Geçmişi**ni ve
teknik ayrıntıları görmez.

## 1. Kendi satırınızda işlem yapınca dışarı atılma (kök neden düzeltildi)

**Önce (2.5.7):** Kullanıcılar → kendi satırınız → Düzenle → İşlemler → "Şifre sıfırla" dediğinizde yeni şifre üretiliyor,
eski şifreniz geçersiz oluyor, ama oturumunuz hemen kapanıyor ve yeni şifre **hiç gösterilmiyordu**. Panele yalnız
sunucudan `sifre-sifirla` ile dönebiliyordunuz. Kendi görünen adınızı Düzenle → Kaydet ile değiştirdiğinizde de oturum
kapanıyordu. Neden: şifre ya da hesap değişince açık oturumlar bilinçli olarak kapanır; kendi hesabını değiştiren
oturumun bu kapanmadan muaf tutulması gerekiyordu ve bu iki işlemde unutulmuştu.

**Sonra (2.6.0):**
- Kendi satırınızda "Şifre belirle" yoktur. Yerine **"Şifreniz — Kendi şifrenizi Şifre sayfasından değiştirirsiniz; mevcut
  şifrenizi sorar, oturumunuz açık kalır."** satırı ve **Şifre değiştir** bağlantısı vardır.
- Aynı işlem elle gönderilse bile reddedilir: "Kendi şifrenizi buradan değiştiremezsiniz; üst menüdeki "Şifre" sayfasını
  kullanın …". Hiçbir şey değişmez, oturum açık kalır.
- Kendi hesabınızda Düzenle → Kaydet artık oturumunuzu kapatmaz.

## 2. Şifre belirle (eski "Şifre sıfırla")

**Önce:** Yalnız rastgele geçici şifre üretilebiliyordu; kişi ilk girişte değiştirmek zorundaydı; şifre bir kez
gösterilip kayboluyordu; yönetici şifreyi kendisi yazamıyordu.

**Sonra:** Kullanıcılar → Düzenle → İşlemler → **Şifre belirle**:
- "Yeni şifre (isteğe bağlı)" alanı. Boş bırakırsanız güçlü bir şifre üretilir (`Abcd-Efgh-2jkm-Npqr` biçimi). Yazarsanız
  kural uygulanır: en az 8 karakter, kullanıcı adını içeremez, yaygın şifreler kabul edilmez. Kural tutmazsa "Hata: …"
  yazar ve panel açık kalır.
- "Kişi ilk girişte kendi şifresini belirlesin" kutusu. **Varsayılan işaretsiz**: belirlediğiniz şifre kalıcıdır.
- **Kaydet ve göster** (onay sorusu: "<ad> için yeni şifre belirlensin mi? Eski şifre geçersiz olur."). Kişinin açık
  oturumları kapanır. Sonuç kartında şifre bir kez görünür ("Bu şifre bu sayfada bir kez görünür."); elle yazdıysanız
  kartın üst etiketi "Belirlediğiniz şifre", başlığı "<ad> için şifre"dir (aynı ifade iki kez yazmaz). Sahipte ek cümle: "Kişi değiştirene kadar Kullanıcılar → Düzenle → İşlemler'den
  yeniden görebilirsiniz."
- Yetki değişmedi: sahip herkese, süperadmin yalnız proje kullanıcılarına şifre belirler.
- İşlem Geçmişi'ne "Şifre belirleme" satırı düşer (kaynak: üretildi / elle, ilk girişte değişsin: evet / hayır).
  **Şifre hiçbir satıra yazılmaz.**

## 3. Sahipte "Geçerli şifre"

- Sahip ya da süperadminin belirlediği (ya da Yeni kullanıcı formunda verilen) şifre, sunucu anahtarıyla şifrelenmiş
  olarak saklanır. Sahip, kişi değiştirene kadar Düzenle → İşlemler'in başında **Geçerli şifre ••••••••** satırını
  görür: **Göster** (30 saniye sonra yeniden gizlenir) ve **Kopyala**. Altında "Belirleyen: … · zaman".
- Kişi şifresini kendisi değiştirirse (Şifre sayfası), sunucuda `sifre-sifirla` çalışırsa ya da şifre başka bir yoldan
  değişirse saklanan kopya silinir; ekranda "Kişi kendi şifresini belirledi; görülemez. Gerekirse yeni şifre belirleyin."
  yazar. Kişi hiç giriş yapmadıysa ya da ilk girişte değiştirmesi bekleniyorsa (yani şifreyi kendisi seçmiş olamaz:
  2.6.0 öncesi açılmış hesap, sunucu komutu) not nötrdür: "Saklanan şifre yok; görülemez (şifre 2.6.0'dan önce, sunucu
  komutuyla ya da başka yoldan konmuş olabilir). Gerekirse yeni şifre belirleyin." "İlk girişte değiştirsin" işaretinin kaldırılması ve hesabı pasife almak kopyayı silmez.
- Süperadmin bu satırı görmez; görme ucu ona 403 verir. Her görüntüleme İşlem Geçmişi'ne "Şifre görüntüleme" olarak
  yazılır (aynı sahip ve kişi için dakikada en çok bir satır). Bu satırda şifre yoktur; süperadmin İşlem Geçmişi'nde
  kimin hangi hesabın şifresine ne zaman baktığını görür (bkz. "Koordinatör için → Operatöre sorulacak").
- Listede düğme yoktur; Durum hücresinin üzerine gelince "Belirlenen şifre sahipte görülebilir" notu çıkar.
- Sınır: anahtar aynı sunucudadır. Veritabanı ya da yedek tek başına ele geçerse şifreler okunmaz; sunucuya kök (root)
  erişimi olan biri ise çözebilir. `SESSION_SECRET` değişirse eskisini `SESSION_SECRET_ESKI`'de tutun; oradan da silinirse
  saklanan şifreler okunamaz ("Saklanan şifre okunamıyor (sunucu anahtarı değişmiş). Yeni şifre belirleyin."), giriş
  etkilenmez.
- Sonuç kartı için sunucuda 10 dakika tutulan tek kullanımlık kayıt da artık şifreli yazılır. Güncellemeden önce kalmış
  eski (düz) kayıtlar bir kez daha gösterilir ve 10 dakikada kendiliğinden silinir.

## 4. Sunucu komutu

`sifre-sifirla` yeni seçenek `--uret`:

```bash
cd /opt/kanit-paneli && sudo runuser -u kanit -- .venv/bin/python -m app.cli sifre-sifirla KULLANICI_ADI --uret
```

Güçlü bir şifre üretir, terminale bir kez "Geçici şifre: …  (ilk girişte değiştirilecek)" yazar, hesabı aktif eder.
Panelde saklanmaz. `--uret` ile `--password-env` (ya da `--kalici`) birlikte verilemez. **Değişiklik:** `--password-env`
ile verilen şifreye artık panelin şifre kuralı uygulanır (8+ karakter, kullanıcı adı yok, yaygın şifre yok); örneğin
`telecc123` reddedilir. Her çalıştırma İşlem Geçmişi'ne "Şifre belirleme" (kim: sunucu-cli) olarak yazılır.

## 5. İşlem Geçmişi ve teknik ayrıntılar yalnız süperadmin ve sahipte

**Önce:** Görüntüleyici, Düzenleyici ve Proje admini menüde "İşlem Geçmişi"ni, ana sayfada "Son işlemler" kartını,
kayıt penceresinin altında "İşlem geçmişi" bölümünü görüyordu; `/denetim` adresi açılıyordu. Kayıt penceresindeki otomatik
işlem hatası ham metniyle gösteriliyor, kayıp görselde herkese "Arşiv'den yeniden ilişkilendirebilirsiniz" deniyordu
(Arşiv yalnız sahipte).

**Sonra:**
- Proje kullanıcılarında menü bağlantısı yok; `/denetim` ve `/denetim.csv` 403 ("erişim yetkiniz yok" sayfası).
- Ana sayfada "Son işlemler" kartı yok (sorgu da yapılmaz); "Sık kullanılan sayfalar" tam genişlikte.
- Kayıt penceresinde "İşlem geçmişi" bölümü yok (sunucu boş gönderir). Kimin onayladığı pencerenin üstünde yazar.
- Otomatik işlem hatası: proje kullanıcısına "Bu kayıtta otomatik bir işlem tamamlanamadı; yöneticinize bildirin." Ham
  metin yalnız süperadmin ve sahibe gider (sunucuda süzülür).
- Ham hata metni Kayıtlar listesindeki "İşlem hatası" rozetinin ipucundan ve Bekleyen sayfasından da gitmez: süzme
  `kayit_sozluk`'ün sonunda (`_ham_hata_suz`) yapılır; proje kullanıcısı rozetin üzerine gelince "Otomatik işlem
  tamamlanamadı; yöneticinize bildirin." görür, pencere JSON'unda da aynı genel cümle gelir.
- Kayıp görsel: sahipte eski metin; ötekilerde "Görsel dosyası sunucuda bulunamadı. Sistem sahibine bildirin ya da
  düzeltme talebi açın."
- Değişmeyenler: Kişiler sayfası ve kişi geçmişi (proje admini), Çıktı, Rapor, Liste karşılaştırma, Bildirimler,
  Talepler. Süperadmin IP ve teknik olayları yine görmez. Gyazo düğmesi ve durum kutusu Takım Q'nun işidir.

## 6. 2FA sıfırlama (değişmedi, belgelendi)

Sahip herkesin, süperadmin sahip hesapları dışındaki herkesin 2FA'sını Düzenle → İşlemler → **2FA sıfırla** ile sıfırlar
(onay için kullanıcı adı yazılır). Proje kullanıcıları Kullanıcılar sayfasını açamaz. Bu matris testle sabitlendi.

## 7. Veritabanı

Yalnız ekleme: `panel_kullanicilari` tablosuna `belirlenen_sifre_sakli`, `belirlenen_sifre_zaman`, `belirlenen_sifre_kim`
(bayrak `core_schema_260_sifre`; ilk açılışta kendiliğinden eklenir, mevcut satırlar boş kalır). `.env` değişmez; yeni
ayar yok. Girişler ve mevcut şifreler etkilenmez. Geri dönüş: eski sürüme dönülürse yeni sütunlar okunmaz, zarar vermez.

## 8. Testler

- Yeni: `tests/test_v260_r_sifre.py` (kök neden, şifre belirleme, sahipte görme, kasa birim testi, şema geçişi, CLI,
  2FA matrisi), `tests/test_v260_r_gorunurluk.py` (menü, /denetim 403, Son işlemler, kayıt penceresi, ham hata, Arşiv
  metni, kişi geçmişi), tarayıcı `tests/v260_r_tarayici.js` (1366 açık / 390 koyu: şifre belirle, Göster, 30 sn maskeleme,
  Kopyala, kendi satırı, proje admini ana sayfa ve kayıt penceresi, yatay taşma).
- Sonuçlar: bkz. "Koordinatör için".

## Koordinatör için

**Dokunulan dosyalar ve bölgeler (2.5.7 HEAD satırlarına göre):**
- `app/sifre_kasasi.py` (yeni). İnceleme düzeltmesi: kullanıcı adı etiket ve akış girdisine 4 baytlık uzunluk önekiyle
  çerçevelenir (önek ilişkili adlar arasında bayt kaydırarak geçerli etiket kurulamaz). Sahada henüz 'v1.' değeri
  olmadığından biçim adı değişmedi.
- `app/panel.py`: context `safe_user` (~419, brief §3 gereği tek satır: `kullanicilar.GIZLI_HESAP_ALANLARI`); `ana()` 783
  (`son_islemler` yalnız admin); `kayit_json` 1496-1497 çevresi (`gecmis_olur`, `gecmis`, `ham_hata_olur`, `bekleyen_hata`
  süzgeci, `arsiv_olur`; 1478-1483'e dokunulmadı); **`kayit_sozluk`'ün son satırı** (`return d`'den hemen önce, tek
  satır `_ham_hata_suz(d)` — P'nin 1216 sonrası `d.update` satırından ayrı; birleştirmede bu satırı alın) ve
  `HAM_HATA_GENEL` sabiti ile `_ham_hata_suz` işlevi `_kasa_anahtarlari`'nın hemen önünde (R bölgesi); 2045-2086 (`_kasa_anahtarlari`, `_gecici_sifre_sakla` şifreli,
  `_gecici_sifre_al` çözme ve geriye uyum); 2136-2174 (`_kullanici_ekle` saklı değer; yeni `KENDI_SIFRE_MESAJI` ve
  `_sifre_belirle` `/yonetim/kullanicilar/yeni` rotasından hemen önce); 2176-2263 (op `guncelle` kendi şifresi reddi ve
  `session['sv']` tazeleme; op `sifre` → `_sifre_belirle`; başarı yönlendirmesine `#gecici-sifre`); 2281-2300 (`safe`
  sözlüğü, `sifre_gorulebilir`); yeni uç `POST /yonetim/kullanicilar/sifre-goster` (`yonetim_kullanicilar`'dan hemen
  sonra, `@sahip_gerekli`); 2433-2436 bloğunun hemen ardından R'nin kendi `ISLEM_ADLARI.update` / `DENETIM_ADLARI.update`
  satırları; `/denetim` ve `/denetim.csv` süsleyicileri `@admin_gerekli`. Panel içinde `sifre_kasasi` yerel içe
  aktarılır (22. satırdaki ortak import satırına dokunulmadı).
- `app/kullanicilar.py`: `ekle(..., belirlenen_sifre_sakli=None)`; `BELIRLENEN_ALANLAR`, `GIZLI_HESAP_ALANLARI`;
  `guncelle` (allowed, parola değişince NULL kuralı, denetim `public_keys` dışlaması).
- `app/db.py`: `_ready` sonuna `core_schema_260_sifre` satırı; yeni `_sema_260_sifre(conn)` işlevi (`baglan`'dan önce) ve
  göç bloğunun sonunda tek çağrı. Q'nun `core_schema_260_gyazo` satırı/çağrısı yanına gelir (basit çakışma: ikisini de alın).
- `app/cli.py`: yalnız `sifre-sifirla` (`--uret`, `_sifre_belirle_denetimi`, `_sifre_sifirla_uret`, elle parolaya
  `parola_politikasi`). `gyazo-onbellekle` argümanlarına dokunulmadı.
- Şablonlar: `kullanicilar.html` (Durum hücresi title notu, İşlemler bloğunun şifre kısmı), `_kullanici_form.html`
  (`gecici_kart`, `betik()` içinde Göster/Kopyala), `base.html:38`, `ana.html:78-91`, `_kayit_modal.html:29`.
- `app/static/panel.js`: yalnız 522-532 (ham hata şeridi, Arşiv metni, `#m-gecmis-kutu` gizleme).
- `app/static/stil.css`: 342 civarı (`.ana-alt-izgara.tek`, geçerli şifre ve şifre alanı kuralları).
- Belgeler: `SAHIP_KILAVUZU.md` ("Teslimden sonra" sonuna `### 2.6.0-R` alt başlığı), `FIRMA_KILAVUZU.md` (Süperadmin
  bölümünün sonuna `### 2.6.0-R` alt başlığı; ayrıca brief gereği "Proje admini" listesindeki 6. madde "İşlem Geçmişi"
  silindi). ADMIN_KOMUTLARI.md ve API_KULLANIM.md'ye ekleme gerekmedi (API değişmedi).

**Şema bayrağı / ayarlar:** `core_schema_260_sifre` (yalnız ekleme). Yeni `.env` ayarı yok. Anahtar: mevcut
`SESSION_SECRET` (ya da `session.key`) ve `SESSION_SECRET_ESKI`.

**Paket / manifest:** yeni dosya `app/sifre_kasasi.py` → `deploy/update-support.py` `_REQUIRED_APP_FILES` listesine
`"sifre_kasasi.py"` eklenmeli; `DOSYA_DOGRULAMA.sha256` birleştirmeden sonra yenilenmeli (yeni dosyalar:
`app/sifre_kasasi.py`, `tests/test_v260_r_sifre.py`, `tests/test_v260_r_gorunurluk.py`, `tests/v260_r_tarayici.js`,
`DEGISIKLIKLER_v2.6.0-R.md`).

**Güncellenen mevcut testler ve nedenleri:**
- `tests/test_v251_i.py::test_duzenle_paneli_her_rol_icin` — düğme metni "Şifre sıfırla" → "Kaydet ve göster" /
  `data-sifre-belirle`; kendi satırında (`testadmin`, `sahip1`) `data-kendi-sifre` ve `href="/sifre"` iddiası eklendi.
- `tests/test_fixpass_genel.py::test_temporary_password_box_and_turkish_validation_hints` — başarı mesajı "için geçici
  şifre üretildi" → "için yeni şifre belirlendi".
- `tests/test_genel_v22.py::test_menu_links_per_role_and_version` — proje kullanıcısı menüsünde `>İşlem Geçmişi<` ve
  `href="/denetim"` yokluğu eklendi. `::test_home_kpis_and_recent_activity_are_permission_scoped` — proje kullanıcısında
  "Son işlemler" yok ("Kaydı düzenledi" artık görünmez). `::test_cli_password_env_and_kalici_flag` — `telecc123` yaygın
  parola olduğu için `sifre-sifirla` artık reddeder; reddedildiği doğrulanır, kalıcı parola `Kalici-Parola-77` ile sınanır.
- `tests/test_revision_integration.py::test_normal_admin_scope_is_hidden_in_all_filters_and_metadata` — `/denetim`
  proje kullanıcısında 403; `VISIBLE_OF_LOG` görünürlüğü süperadminde doğrulanır.
- `tests/test_inceleme_231.py::test_gizle_denetim_son_islemler_akis_ve_kategori` — `raporcu` için `/denetim` 403;
  gizleme iddiası ana sayfada kalır; "Kayıt #acik görünür" olumlu iddiası süperadmin oturumuna taşındı.
- `tests/test_v250_c.py::test_proje_admini_yalniz_kendi_projesi` — proje admininde `/denetim` 403; kişi sayfasındaki
  kişi geçmişi iddiaları aynen kaldı; İşlem Geçmişi etiketleri ('Kişi: proje kuralı', 'kural yok → izinli',
  'izinli → gönderemez') süperadmin oturumunda yeniden sınanır.
- `tests/test_qa_web.py::test_suresi_gecen_gecici_parola_kayitlari_her_yoldan_silinir` — ayar satırındaki şifre artık
  'v1.' ile şifreli: satır `sifre_kasasi.coz` ile çözülür, düz şifrenin süresi geçen kartta görünmediği ve geçerli kartta
  bir kez (şifreli metin değil, çözülmüş hâli) göründüğü iddia edilir (önceki iddia şifreli metni aradığı için boşa
  geçiyordu).
- `tests/test_v250_a.py::test_teknik_uclar_yalniz_sahibe_acik` — `/denetim` ve `/denetim.csv` artık "herkese açık iş
  sayfası" değil: sahip ve süperadmine 200, proje kullanıcısına 403.
- `tests/test_v250_b.py::test_kayit_penceresi_gecmis_ve_talepler` — proje adminine `gecmis` boş ve `gecmis_olur=False`;
  `talep_ac` satırı süperadminin penceresinde doğrulanır.
- `tests/test_panel_kanit_ekle_236.py::test_liste_ayrinti_excel_api_rapor_ve_hatirlatma` — `panel_kanit_ekle` geçmiş
  satırı yalnız süperadminde aranır; proje kullanıcılarında boş geçmiş doğrulanır.
- `tests/test_sonqa_kayitlar.py::test_k3_missing_file_is_distinguished_from_no_image` — kayıp görsel metni artık
  `arsiv_olur` koşullu; aynı Arşiv cümlesi koşullu biçimiyle aranır.

**README için hazır cümleler (koordinatör ekler):**
- Kullanıcılar paragrafının sonuna: "**2.6.0:** Düzenle → İşlemler → **Şifre belirle**: şifreyi siz yazın ya da boş
  bırakın (güçlü şifre üretilir); 'Kişi ilk girişte kendi şifresini belirlesin' kutusu varsayılan işaretsizdir. Sahip,
  kendisinin ya da süperadminin belirlediği şifreyi kişi değiştirene kadar Düzenle → İşlemler → **Göster** ile görür
  (sunucu anahtarıyla şifreli saklanır; kişinin kendi seçtiği şifre saklanmaz). Kendi şifrenizi yalnız üst menüdeki
  **Şifre** sayfasından değiştirirsiniz; kendi satırınızda işlem yapınca artık oturumunuz kapanmaz. Sunucudan:
  `app.cli sifre-sifirla <ad> --uret`. Ayrıntı: `DEGISIKLIKLER_v2.6.0-R.md`."
- :140 "Üç katman" paragrafında Proje admini parantezinin sonuna: "; İşlem Geçmişi yok (2.6.0)"; Süperadmin parantezine:
  "İşlem Geçmişi (IP ve teknik olaylar hariç)".
- :172 "Detayda onaylayan/zaman ve görünür işlem geçmişi" → "Detayda onaylayan/zaman ve (süperadmin ile sahipte) işlem
  geçmişi".
- :117 örneği `--password-env KANIT_PW --kalici` geçerli; not: "2.6.0'dan beri verilen parola panelin şifre kuralından
  geçer (yaygın parolalar reddedilir)."

**KURULUM §13 için hazır cümle:** "2.6.0 (R) ile gelenler (aynı indirme + güncelleme yolu): **Şifre belirle** ve sahipte
**Geçerli şifre / Göster**; kendi satırında işlem yapınca dışarı atılma düzeltildi; İşlem Geçmişi yalnız süperadmin ve
sahipte. Şemaya yalnız ekleme: `panel_kullanicilari` tablosuna üç sütun (bayrak `core_schema_260_sifre`, ilk açılışta
kendiliğinden eklenir). `.env` değişmez; `SESSION_SECRET`'ı değiştirirseniz eskisini `SESSION_SECRET_ESKI`'de tutun
(saklanan şifreler okunabilsin). Deneme: proje admini hesabıyla `/denetim` 403 vermeli ve menüde İşlem Geçmişi
olmamalı; sahip hesabıyla bir deneme hesabına şifre belirleyip Düzenle → Göster ile aynı şifre görülmeli. Ayrıntı:
`DEGISIKLIKLER_v2.6.0-R.md`."

**TEST_SONUCLARI satırı:** "2.6.0-R (dal, birleştirme öncesi): tam koşu `python3 -m pytest -q -p no:cacheprovider tests
--deselect tests/test_paket_manifesti.py` → 1165 passed, 0 failed, 2 deselected (2.5.7: 1136; +29 yeni R testi:
test_v260_r_sifre.py 20, test_v260_r_gorunurluk.py 9, tarayıcı v260_r_tarayici.js dahil). Tarayıcı: v260_r_tarayici.js ve
kullanicilar_tarayici.js TAMAM (1366 açık / 390 koyu)."

**İnceleme sonrası kapatılanlar:** (1) Kayıtlar listesindeki "İşlem hatası" rozetinin `title`'ı ve Bekleyen sayfası
ham `bekleyen_hata` metnini proje kullanıcısına veriyordu: süzme `kayit_sozluk` sonunda yapılır (şablona dokunulmadı;
`kayitlar.html` P/Q bölgesi olarak kaldı). Gerileme testi: `test_v260_r_gorunurluk.py::
test_ham_hata_liste_ve_bekleyen_sayfasinda_da_suzulur`. (2) `sifre_kasasi` ad çerçevesi (`test_sifre_kasasi_kullanici_adi_
cerceveli`). (3) "Görülemez" notu hesabın durumuna göre (`test_gorulemez_notu_hesabin_durumuna_gore`). (4) Elle belirlenen
şifre kartında başlık tekrarı ve "Geçici şifre" alan adı (kalıcı şifrede "Şifre").

İnceleme düzeltmelerinden sonra tarayıcı testi yeniden koşuldu ve 14 ekran görüntüsü (1366 açık / 390 koyu) yeniden
alındı; elle belirlenen şifre kartı artık "BELİRLEDİĞİNİZ ŞİFRE / okur için şifre / Şifre" diye yazar.

**Operatöre sorulacak (ürün kararı, değiştirilmedi):** 'sifre_goruntule' satırı teknik olay sayılmadı; süperadmin İşlem
Geçmişi'nde "Şifre görüntüleme" satırını görür (şifre yok; kim, hangi hesap, ne zaman). Sahip kılavuzu bunu böyle yazar.
Yalnız sahipte görünmesi istenirse 'sifre_goruntule' teknik olay kümesine eklenmeli (R bölgesi dışında).
