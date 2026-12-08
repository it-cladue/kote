"""Onay bekleyen kayıtlar için hatırlatma bildirimleri (2.3.1).

Kurallar (ayarlar .env'den, settings.AYAR):
- Yaş = bugün − date(COALESCE(ilk_gorulme, tarih)); her iki alan da boşsa kayıt hesaba girmez.
- Yaş ≥ HATIRLATMA_GUN olan onaysız (kt=0, silindi=0, red=0; 2.6.3 reddedilen hariç) kayıt için alıcılar: projede 'kt' yetkisi olan aktif kullanıcılar.
- Kayıt başına: kullanıcıya son HATIRLATMA_TEKRAR_GUN gün içinde (bugün dâhil) hatırlatma yoksa yeni hatırlatma;
  olay anahtarı 'hatirlatma:<kayit_id>:<YYYY-MM-DD>' → günde en çok bir; tekrar çalıştırma idempotent.
- Eski Excel'den aktarılmış kayıtlar (kaynak legacy_excel/excel) kayıt başına değil, proje başına özetle bildirilir:
  'hatirlatma-ozet:<proje>:<YYYY-MM-DD>' (kayit_id = projenin en eski bekleyen kaydı); özet de tekrar aralığına uyar.
- Sel koruması GÜN bazlıdır: kullanıcı başına bugün gönderilmiş kayıt hatırlatması sayılır, kalan kota kadar gönderilir;
  fazlası o günün proje özetine katlanır (özet aynı gün için güncellenir). 30 dakikada bir çalışan iş parçacığı ya da
  art arda CLI çağrıları gün içinde yeni satır üretmez. Sıra adildir: hiç/en uzun süredir hatırlatılmamış kayıt önce.
- İleri tarihli olay anahtarları (yanlış --tarih) gerçek günleri susturmaz: yalnız bugün ve öncesi dikkate alınır.

2.3.3 — iki yeni adım (ayrıntı: _saat_adimi, _gun_sonu_adimi):
- 2 saat kuralı: başlangıcı COALESCE(ilk_gorulme, tarih, guncelleme) olan onaysız (eski Excel dışı) kayıt HATIRLATMA_SAAT saati
  doldurunca projede 'kt' yetkisi olan her kullanıcıya BİR KEZ bildirilir ('hatirlatma-saat:<id>'). Aynı çalıştırmada aynı
  projeden HATIRLATMA_SAAT_TOPLU'dan fazla kayıt eşiği geçerse tek toplu satır ('hatirlatma-saat-ozet:<proje>:<YYYY-AA-GG SS:DD>').
  Hangi kaydın kime bildirildiği hatirlatma_isaret tablosunda tutulur; toplu satıra giren kayıt sonradan tek tek bildirilmez.
  Yaş hesabı sunucunun yerel saatiyle yapılır (db.simdi() ile aynı saat).
- Gün sonu: İstanbul saatiyle GUN_SONU_SAAT (18:00) geçince, İstanbul günü başına bir kez, yöneticilere (ya da GUN_SONU_ALICILAR)
  'gun-sonu:<YYYY-AA-GG>' özeti: kaç kayıt onaylanmadı, proje dağılımı, bugün eklenen/onaylanan, 2 saatten uzun bekleyen.
  2.4.0: varsayılan alıcılar yöneticiler + onay (kt) yetkisi olan herkes; her alıcı kendi onay projelerini görür.

2.3.8 — Bekleyen özeti (ayrıntı: _bekleyen_ozet_adimi):
- İstanbul saatiyle BEKLEYEN_OZET_PENCERE (08:00-20:00) içinde, pencere başından itibaren BEKLEYEN_OZET_SAAT (2) saatte bir
  (08:00, 10:00, …, 20:00) onay yetkisi olan her kullanıcıya TEK satır: 'bekleyen-ozet:<YYYY-AA-GG SS:DD>' ("Onay bekleyen N kayıt var …").
  Yeni özet yazılınca kullanıcının önceki okunmamış özetleri okundu sayılır (zilde yalnız en sonuncusu kalır).
  Yalnız içinde bulunulan dilim gönderilir; panel kapalıyken kaçan dilimler sonradan gönderilmez.
- Bu özet kayıt başına 2 saat bildiriminin yerini alır: HATIRLATMA_SAAT varsayılanı 2.3.8'de 0 (kapalı).

2.5.0 (Takım D) — sakin hatırlatma politikası (ayrıntı: app/bekleyen.py):
- Kayıt başına satırlar (3 gün kuralı ve kayıt başına saat bildirimi) varsayılan KAPALI: HATIRLATMA_KAYIT_BAZLI=0. Açılırsa
  eski kurallar aynen çalışır; yalnız alıcı artık projede AÇIK onay hakkı olan kişidir (süperadmin/sahip kayıt başına satır almaz).
- Her onaycı kendi seçimine göre (profil sayfası, bekleyen_tercih) EN ÇOK bir tür hatırlatma alır:
  'gunluk'  : İstanbul HATIRLATMA_SAATI (09:30) geçince günde bir satır, yalnız 1 günden eski bekleyen varsa ('gunluk:<gün>');
  '2saat'   : 2.3.8 bekleyen özeti (BEKLEYEN_OZET_SAAT aralığı, pencere içinde; 'bekleyen-ozet:<dilim>');
  'gun_sonu': GUN_SONU_SAAT (18:00) gün sonu özeti ('gun-sonu:<gün>'); GUN_SONU_ALICILAR'daki adlar da ayrıca alır;
  'hic'     : hiçbiri. Varsayılan: süperadmin/sahip 'gun_sonu', proje adminleri HATIRLATMA_VARSAYILAN ('gunluk').
- Özet satırları birikmez: kişiye aynı türden yeni satır yazılınca önceki satır(lar) silinir (zilde ve geçmişte tek satır).
- Bütün metinler tek ölçüyü (geçen süre) ve tek cümleyi kullanır: "Onayınızı bekleyen N kayıt var; M tanesi 3 günden eski
  (en eskisi X gün)."
"""
import re
from datetime import date, datetime, time as dtime, timedelta

from . import db, yetki
from .settings import AYAR

ESKI_KAYNAKLAR = ('legacy_excel', 'excel')
KIM = 'sistem'
EN_COK_KONTROL_DK = 7 * 24 * 60
VARSAYILAN_GUN_SONU = '18:00'
EN_COK_SAAT = 30 * 24
# 2.3.8 — Bekleyen özeti: varsayılan aralık (saat), pencere (İstanbul) ve pencere bitişinden sonra en çok kaç dakika
# geç gönderilebileceği (bitiş saatine denk gelen dilim, panel o sırada kısa süre kapalıysa yine gitsin; daha geç gitmesin).
VARSAYILAN_OZET_SAAT = 2
VARSAYILAN_OZET_PENCERE = '08:00-20:00'
EN_COK_OZET_SAAT = 24
OZET_GEC_KALMA_DK = 60
OZET_ONEK = 'bekleyen-ozet:'
GUNLUK_ONEK = 'gunluk:'
GUN_SONU_ONEK = 'gun-sonu:'
VARSAYILAN_GUNLUK = '09:30'
GUNLUK_GEC_KALMA_DK = 180  # 09:30 kaçırılırsa (sunucu kapalıydı) en geç 12:30'a kadar gönderilir
# 2.3.3: kaydın başlangıç zamanı. Telegram kaydında ilk_gorulme boştur; tarih eklenme anıdır (tam zaman damgası).
# guncelleme en sona konur: düzenleme/onay kaldırma her seferinde guncelleme'yi yeniler, 2 saat sayacını sıfırlamasın.
BASLANGIC_SQL = "datetime(COALESCE(NULLIF(ilk_gorulme,''),NULLIF(tarih,''),NULLIF(guncelleme,'')))"
EKLENME_SQL = "datetime(COALESCE(NULLIF(ilk_gorulme,''),NULLIF(tarih,'')))"
_LOGLANAN = set()


def _log_bir_kez(metin):
    """Aynı uyarıyı süreç başına bir kez yazar (10 dakikada bir çalışan iş günlüğü doldurmasın)."""
    if metin in _LOGLANAN:
        return
    _LOGLANAN.add(metin)
    print('Hatırlatma: ' + metin, flush=True)


def istanbul_tz():
    """Europe/Istanbul saat dilimi; sunucuda tzdata yoksa None (çağıran sunucu saatini kullanır, bir kez günlüğe yazılır)."""
    try:
        from zoneinfo import ZoneInfo
        return ZoneInfo('Europe/Istanbul')
    except Exception:
        _log_bir_kez('Europe/Istanbul saat dilimi bulunamadı; gün sonu için sunucu saati kullanılıyor.')
        return None


def _gun_sonu_saati(ham, varsayilan=VARSAYILAN_GUN_SONU, ad='GUN_SONU_SAAT'):
    """'HH:MM' (ya da 'HH.MM') → datetime.time; boş ya da '0' → None (kapalı); geçersiz → varsayılan (bir kez günlüğe yazılır)."""
    if ham is None:
        ham = varsayilan
    metin = str(ham).strip()
    if metin in ('', '0'):
        return None
    m = re.fullmatch(r'(\d{1,2})[:.](\d{2})', metin)  # 17:30 ya da Türkçe yazımla 17.30
    if m and int(m.group(1)) < 24 and int(m.group(2)) < 60:
        return dtime(int(m.group(1)), int(m.group(2)))
    _log_bir_kez('%s geçersiz (%r); %s kullanılıyor.' % (ad, metin[:20], varsayilan))
    sa, dk = varsayilan.split(':')
    return dtime(int(sa), int(dk))


def _alici_listesi(ham):
    """GUN_SONU_ALICILAR: virgülle ayrılmış kullanıcı adları (ek alıcılar); boş = None (ek alıcı yok)."""
    if ham is None:
        return None
    parcalar = ham if isinstance(ham, (list, tuple)) else str(ham).split(',')
    adlar = []
    for ad in parcalar:
        ad = str(ad).strip()
        if ad and ad not in adlar:
            adlar.append(ad)
    return adlar or None


def _saat_dk(saat, dakika):
    saat, dakika = int(saat), int(dakika or 0)
    if dakika > 59 or saat > 24 or (saat == 24 and dakika):
        return None
    return saat * 60 + dakika


def _ozet_penceresi(ham):
    """BEKLEYEN_OZET_PENCERE 'SS:DD-SS:DD' (İstanbul) → (başlangıç dk, bitiş dk). Boş → bütün gün (0, 1440).
    Geçersiz ya da başlangıç ≥ bitiş → 08:00-20:00 (bir kez günlüğe yazılır). '08-20', '8.30-19.30' de kabul edilir."""
    if ham is None:
        ham = VARSAYILAN_OZET_PENCERE
    metin = str(ham).strip()
    if metin == '':
        return (0, 24 * 60)
    m = re.fullmatch(r'(\d{1,2})(?:[:.](\d{2}))?\s*[-–]\s*(\d{1,2})(?:[:.](\d{2}))?', metin)
    if m:
        bas, bit = _saat_dk(m.group(1), m.group(2)), _saat_dk(m.group(3), m.group(4))
        if bas is not None and bit is not None and bas < bit and bas < 24 * 60:
            return (bas, bit)
    _log_bir_kez('BEKLEYEN_OZET_PENCERE geçersiz (%r); %s kullanılıyor.' % (metin[:20], VARSAYILAN_OZET_PENCERE))
    return (8 * 60, 20 * 60)


def _evet(ham, varsayilan=True):
    metin = str('' if ham is None else ham).strip().casefold()
    if metin == '':
        return varsayilan
    return metin not in ('0', 'false', 'hayir', 'hayır', 'no', 'kapali', 'kapalı')


YAS_SQL = "CAST(julianday(?) - julianday(date(COALESCE(NULLIF(ilk_gorulme,''), tarih))) AS INTEGER)"


def ayarlar(ayar=None, conn=None):
    """Eşik/tekrar/sınır: 1'den küçük ya da geçersiz değer varsayılana döner; kontrol sıklığı 0 = kapalı, üst sınır 7 gün.

    2.4.0: panelden (/yonetim/ayarlar) veritabanına yazılmış değerler 'ayar' sözlüğünün (açılıştaki .env değerleri) üstüne
    yazılır; her çağrıda yeniden okunur, yeniden başlatma gerekmez. Öncelik: veritabanı > .env > varsayılan (app/ayarlar.py)."""
    from . import ayarlar as calisma_ayarlari
    ayar = calisma_ayarlari.birlesik(ayar or AYAR, conn)
    def oku(ad, varsayilan, en_az=1, en_cok=None):
        try:
            deger = int(ayar.get(ad, varsayilan))
        except (TypeError, ValueError):
            return varsayilan
        if deger < en_az:
            return varsayilan
        return min(deger, en_cok) if en_cok else deger
    # 2.3.3: kontrol sıklığı varsayılanı 10 dk (18:00 özeti 18:00–18:10 arasında, 2 saat bildirimi en geç 10 dk gecikmeyle).
    # HATIRLATMA_SAAT 0 = 2 saat bildirimi kapalı; GUN_SONU_SAAT boş/0 = gün sonu özeti kapalı.
    # 2.3.8: HATIRLATMA_SAAT varsayılanı 0 (bekleyen özeti yerini aldı; negatif/geçersiz → 0). BEKLEYEN_OZET_SAAT 0 = özet kapalı
    # (negatif/geçersiz → 2, en çok 24); BEKLEYEN_OZET_YONETICI=0 → yöneticiler (süperadmin) özet almaz.
    return dict(gun=oku('HATIRLATMA_GUN', 3), tekrar=oku('HATIRLATMA_TEKRAR_GUN', 3), sinir=oku('HATIRLATMA_GUNLUK_SINIR', 50),
                kontrol_dk=oku('HATIRLATMA_KONTROL_DK', 10, en_az=0, en_cok=EN_COK_KONTROL_DK),
                saat=oku('HATIRLATMA_SAAT', 0, en_az=0, en_cok=EN_COK_SAAT), saat_toplu=oku('HATIRLATMA_SAAT_TOPLU', 5),
                gun_sonu=_gun_sonu_saati(ayar.get('GUN_SONU_SAAT', VARSAYILAN_GUN_SONU)),
                gun_sonu_alicilar=_alici_listesi(ayar.get('GUN_SONU_ALICILAR')),
                gizle=str(ayar.get('ONAYSIZ_GORUNUM', 'uyar') or '').strip().lower() == 'gizle',
                ozet_saat=oku('BEKLEYEN_OZET_SAAT', VARSAYILAN_OZET_SAAT, en_az=0, en_cok=EN_COK_OZET_SAAT),
                ozet_pencere=_ozet_penceresi(ayar.get('BEKLEYEN_OZET_PENCERE', VARSAYILAN_OZET_PENCERE)),
                ozet_yonetici=_evet(ayar.get('BEKLEYEN_OZET_YONETICI', '1')),
                # 2.4.0: Kayıtlar "Bekleme" rozeti turuncu eşiği (saat) ve onay bildirimleri (BILDIRIM_ONAY=1 iken diğer sorumlulara).
                bekleme_uyari_saat=oku('BEKLEME_UYARI_SAAT', 2, en_cok=EN_COK_SAAT),
                bildirim_onay=_evet(ayar.get('BILDIRIM_ONAY', '0'), varsayilan=False),
                # 2.5.0: kayıt başına satırlar (eski) varsayılan kapalı; günlük satır saati; proje adminlerinin varsayılan tercihi.
                kayit_bazli=_evet(ayar.get('HATIRLATMA_KAYIT_BAZLI', '0'), varsayilan=False),
                gunluk_saat=_gun_sonu_saati(ayar.get('HATIRLATMA_SAATI', VARSAYILAN_GUNLUK), VARSAYILAN_GUNLUK, 'HATIRLATMA_SAATI'),
                varsayilan=_varsayilan_tercih(ayar.get('HATIRLATMA_VARSAYILAN', 'gunluk')))


def _varsayilan_tercih(ham):
    from .bekleyen import TERCIH_ADLARI
    metin = str(ham or '').strip().lower()
    return metin if metin in TERCIH_ADLARI else 'gunluk'


def _ekle(conn, alici, kayit_id, proje, olay, metin, en_cok=300, zaman=None):
    return conn.execute('INSERT OR IGNORE INTO mesaj_bildirimleri(kullanici_adi,kayit_id,proje,olay,tur,kim,metin,zaman) VALUES(?,?,?,?,?,?,?,?)',
                        (alici, kayit_id, proje, olay, 'hatirlatma', KIM, db.metin_temizle(metin, en_cok), zaman or db.simdi())).rowcount


def _acik_kt(yk, proje):
    from .bekleyen import acik_kt
    return acik_kt(yk, proje)


# 2.5.6 (M): kategori kapsamı. Hesabın yk'si kapsamla yüklenir (kullanicilar.kullanici_yk); kayıt başına satırlar kapsam dışı kayda
# yazılmaz, özetlerdeki sayılar kişinin kapsamıyla sayılır (kapsamsız hesaplar için eski tek sorgu aynen kullanılır).
def _yk(conn, ad, yetki_metni, harita=None):
    from . import kullanicilar
    return kullanicilar.kullanici_yk(conn, ad, yetki_metni, harita)


def _harita(conn):
    from . import kategori_baslik
    return kategori_baslik.baslik_haritasi(conn)


def _kapsamda(yk, r, harita):
    kapsam = yetki.kategori_kapsami(yk, r['proje'])
    return kapsam is None or harita.baslik(r['kategori'], r['kategori_code']) in kapsam


def _ek_kosul(yk, harita):
    from . import kategori_baslik
    return kategori_baslik.kapsam_sql(yk, harita)


def kayit_metni(yas):
    return 'Bu kayıt %d gündür onay bekliyor.' % yas  # 2.5.0 (D): sade ifade (eski: "… ID'nin kontrolü …")


def ozet_metni(proje, toplam, eski, gun, katlanan=0):
    """Özet sayısı, bağlantının açtığı listeyle aynıdır: projede ≥ gün eşiğidir bekleyen TÜM onaysız kayıtlar."""
    metin = '%s: %d kayıt %d günden uzun süredir onay bekliyor' % (proje, toplam, gun)
    if eski and eski == toplam and not katlanan:
        return metin + " (eski Excel'den)."
    parcalar = []
    if eski:
        parcalar.append("%d eski Excel'den" % eski)
    if katlanan:
        parcalar.append('tek tek bildirilmeyen %d' % katlanan)
    return metin + (' (' + '; '.join(parcalar) + ')' if parcalar else '') + '.'


def uret(conn, ayar=None, bugun=None, simdi=None, yerel_tz=None, tz=None, gun_sonu_zorla=False, bekleyen_ozet_zorla=False,
         gunluk_zorla=False):
    """Hatırlatmaları üretir; JSON'a yazılabilir rapor döndürür. Yeniden çağrılması yeni satır eklemez (idempotent).

    3 gün kuralı 'bugun' gününe göre çalışır (CLI --tarih). 2.3.3 adımları gerçek saate göre çalışır:
    simdi: sunucu yerel saatini (db.simdi() ile aynı saat) naive datetime olarak döndüren çağrılabilir (test için);
    yerel_tz: sunucu saatinin dilimi (None = işletim sisteminin yerel dilimi); tz: İstanbul dilimi (None = Europe/Istanbul);
    gun_sonu_zorla: GUN_SONU_SAAT beklenmeden bugünün gün sonu özetini üret (yine günde bir).
    bekleyen_ozet_zorla (2.3.8): içinde bulunulan dilimin bekleyen özetini pencere dışında da hemen üret (yine dilim başına bir)."""
    a = ayarlar(ayar, conn)
    from . import bekleyen
    bekleyen.ensure_schema(conn)
    an = (simdi or datetime.now)()
    if a['kayit_bazli']:
        rapor = _uc_gun_adimi(conn, a, bugun)
        rapor['saat'] = _saat_adimi(conn, a, an)
    else:
        # 2.5.0: kayıt başına satırlar kapalı (HATIRLATMA_KAYIT_BAZLI=0); rapor anahtarları korunur.
        rapor = dict(tarih=(bugun or date.today()).isoformat(), esik_gun=a['gun'], durum='kapalı', bekleyen=0, eski_excel=0,
                     hatirlatma=0, ozet=0, sinira_katlanan=0, alici=0, kullanicilar={})
        rapor['saat'] = dict(esik_saat=a['saat'], durum='kapalı', aday=0, hatirlatma=0, ozet=0, toplu_kapsanan=0)
    rapor['gunluk'] = _gunluk_adimi(conn, a, an, yerel_tz, tz, gunluk_zorla)
    rapor['gun_sonu'] = _gun_sonu_adimi(conn, a, an, yerel_tz, tz, gun_sonu_zorla)
    rapor['bekleyen_ozet'] = _bekleyen_ozet_adimi(conn, a, an, yerel_tz, tz, bekleyen_ozet_zorla)
    _calisma_isareti(conn, rapor)
    return rapor


IS_ISARETI = 'is:hatirlatma'


def _calisma_isareti(conn, rapor):
    """2.4.0: 'Sistem durumu' kartı için son çalışma zamanı (ayarlar tablosu, 'is:hatirlatma'). Hata işi durdurmaz."""
    import json
    try:
        ozet = {'zaman': db.simdi(), 'hatirlatma': int(rapor.get('hatirlatma', 0) or 0) if isinstance(rapor, dict) else 0}
        db.ayar_yaz(conn, IS_ISARETI, json.dumps(ozet, ensure_ascii=False))
    except Exception:
        pass


def _uc_gun_adimi(conn, a, bugun=None):
    """2.3.1'den beri değişmeyen 3 gün kuralı (rapor anahtarları korunur)."""
    bugun = bugun or date.today()
    bugun_s = bugun.isoformat()
    pencere_s = (bugun - timedelta(days=a['tekrar'])).isoformat()  # bu tarihten SONRAKİ hatırlatma tekrarı engeller
    rapor = dict(tarih=bugun_s, esik_gun=a['gun'], tekrar_gun=a['tekrar'], gunluk_sinir=a['sinir'],
                 bekleyen=0, eski_excel=0, hatirlatma=0, ozet=0, sinira_katlanan=0, alici=0, kullanicilar={})
    rows = conn.execute('SELECT id,proje,kaynak,kategori,kategori_code,' + YAS_SQL + ' yas FROM kayitlar WHERE ' + db.BEKLEYEN_SQL + ' '
                        "AND date(COALESCE(NULLIF(ilk_gorulme,''),tarih)) IS NOT NULL ORDER BY yas DESC, id", (bugun_s,)).fetchall()
    due = [r for r in rows if r['yas'] is not None and r['yas'] >= a['gun']]
    rapor['bekleyen'] = len(due)
    rapor['eski_excel'] = sum(1 for r in due if (r['kaynak'] or '') in ESKI_KAYNAKLAR)
    if not due:
        return rapor
    proje_toplam, proje_eski, proje_en_eski = {}, {}, {}
    for r in due:
        proje_toplam[r['proje']] = proje_toplam.get(r['proje'], 0) + 1
        if (r['kaynak'] or '') in ESKI_KAYNAKLAR:
            proje_eski[r['proje']] = proje_eski.get(r['proje'], 0) + 1
        proje_en_eski.setdefault(r['proje'], r['id'])

    # Son hatırlatma tarihleri (yalnız bugün ve öncesi): tekrar penceresi içindekiler engellenir, diğerleri adil sıra için kullanılır.
    son_kayit = {(r['kullanici_adi'], r['kayit_id']): r['son'] for r in conn.execute(
        "SELECT kullanici_adi,kayit_id,MAX(substr(olay,-10)) son FROM mesaj_bildirimleri WHERE tur='hatirlatma' AND olay LIKE 'hatirlatma:%' "
        "AND substr(olay,-10)<=? GROUP BY kullanici_adi,kayit_id", (bugun_s,))}
    son_ozet = {(r['kullanici_adi'], r['proje']): r['son'] for r in conn.execute(
        "SELECT kullanici_adi,proje,MAX(substr(olay,-10)) son FROM mesaj_bildirimleri WHERE tur='hatirlatma' AND olay LIKE 'hatirlatma-ozet:%' "
        "AND substr(olay,-10)<=? GROUP BY kullanici_adi,proje", (bugun_s,))}
    bugun_sayilari = {r['kullanici_adi']: r['n'] for r in conn.execute(
        "SELECT kullanici_adi,COUNT(*) n FROM mesaj_bildirimleri WHERE tur='hatirlatma' AND olay LIKE 'hatirlatma:%' AND substr(olay,-10)=? GROUP BY kullanici_adi", (bugun_s,))}
    harita = _harita(conn)
    users = [(u['kullanici_adi'], _yk(conn, u['kullanici_adi'], u['yetki'], harita))
             for u in conn.execute('SELECT kullanici_adi,yetki FROM panel_kullanicilari WHERE aktif=1 ORDER BY kullanici_adi')]

    def engelli(son):
        return bool(son) and son > pencere_s

    with db.transaction(conn):
        for ad, yk in users:
            if ad == KIM:
                continue
            tekil, ozet = [], {}
            kapsamli = yetki.kapsamli_mi(yk)
            k_toplam, k_eski = {}, {}
            for r in due:
                if not _acik_kt(yk, r['proje']):  # 2.5.0: açık onay hakkı; süperadmin kayıt başına satır almaz
                    continue
                if kapsamli:
                    if not _kapsamda(yk, r, harita):  # 2.5.6 (M): kapsam dışı kayıt için hatırlatma yok
                        continue
                    k_toplam[r['proje']] = k_toplam.get(r['proje'], 0) + 1
                    if (r['kaynak'] or '') in ESKI_KAYNAKLAR:
                        k_eski[r['proje']] = k_eski.get(r['proje'], 0) + 1
                if (r['kaynak'] or '') in ESKI_KAYNAKLAR:
                    if not engelli(son_ozet.get((ad, r['proje']))):
                        ozet.setdefault(r['proje'], dict(katlanan=0))
                    continue
                if not engelli(son_kayit.get((ad, r['id']))):
                    tekil.append(r)
            if not tekil and not ozet:
                continue
            # Adil sıra: hiç hatırlatılmamış ve en uzun süredir hatırlatılmamış önce; eşitlikte en yaşlı kayıt.
            tekil.sort(key=lambda r: (son_kayit.get((ad, r['id'])) or '', -r['yas'], r['id']))
            kalan = max(0, a['sinir'] - bugun_sayilari.get(ad, 0))
            kullanici_rapor = dict(hatirlatma=0, ozet=0, sinira_katlanan=0)
            for r in tekil[:kalan]:
                kullanici_rapor['hatirlatma'] += _ekle(conn, ad, r['id'], r['proje'], 'hatirlatma:%d:%s' % (r['id'], bugun_s), kayit_metni(r['yas']))
            for r in tekil[kalan:]:
                ozet.setdefault(r['proje'], dict(katlanan=0))['katlanan'] += 1
                kullanici_rapor['sinira_katlanan'] += 1
            for proje, kutu in sorted(ozet.items()):
                toplam_, eski_ = (k_toplam, k_eski) if kapsamli else (proje_toplam, proje_eski)
                metin = ozet_metni(proje, toplam_[proje], eski_.get(proje, 0), a['gun'], kutu['katlanan'])
                olay = 'hatirlatma-ozet:%s:%s' % (proje, bugun_s)
                if son_ozet.get((ad, proje)) == bugun_s:
                    # Günün özeti zaten var: sayı değiştiyse metni güncelle (yeni satır yok, okundu durumu korunur).
                    conn.execute('UPDATE mesaj_bildirimleri SET metin=? WHERE kullanici_adi=? AND olay=? AND metin<>?', (metin, ad, olay, metin))
                else:
                    bagli = proje_en_eski[proje] if not kapsamli else next(r['id'] for r in due if r['proje'] == proje and _kapsamda(yk, r, harita))
                    kullanici_rapor['ozet'] += _ekle(conn, ad, bagli, proje, olay, metin)
            if kullanici_rapor['hatirlatma'] or kullanici_rapor['ozet']:
                rapor['alici'] += 1
            for key in kullanici_rapor:
                rapor[key] += kullanici_rapor[key]
            rapor['kullanicilar'][ad] = kullanici_rapor
        if rapor['hatirlatma'] or rapor['ozet']:
            db.denetim_yaz(conn, KIM, 'hatirlatma_uret', yeni={'hatirlatma': rapor['hatirlatma'], 'ozet': rapor['ozet'], 'alici': rapor['alici']},
                           hedef_turu='bildirim', hedef_id=bugun_s)
    return rapor


# =============================================================== 2.3.3 — 2 saat kuralı
def _yas_metni(saniye):
    saat = int(saniye // 3600)
    if saat < 24:
        return '%d saattir' % saat
    return '%d gündür' % (saat // 24)


def saat_metni(kayit_id, personel, saniye):
    kim = ' (%s)' % str(personel).strip()[:60] if personel and str(personel).strip() else ''
    return 'Kayıt #%d%s %s onay bekliyor.' % (kayit_id, kim, _yas_metni(saniye))


def saat_ozet_metni(proje, kayitlar, saat):
    ids = ', '.join('#%d' % r['id'] for r in kayitlar[:3])
    if len(kayitlar) > 3:
        ids += ', …'
    return '%s: %d kayıt en az %d saattir onay bekliyor (%s).' % (proje, len(kayitlar), saat, ids)


def _kullanicilar(conn):
    harita = _harita(conn)
    return [(u['kullanici_adi'], _yk(conn, u['kullanici_adi'], u['yetki'], harita)) for u in conn.execute(
        'SELECT kullanici_adi,yetki FROM panel_kullanicilari WHERE aktif=1 ORDER BY kullanici_adi') if u['kullanici_adi'] != KIM]


def _saat_adimi(conn, a, an):
    """Eşiği geçen her kayıt, kt yetkili her kullanıcıya bir kez; kalabalık projede tek toplu satır.
    'an' sunucu yerel saatidir (db.simdi() ile aynı saat); kayıt zamanları da bu saatle yazılır."""
    rapor = dict(esik_saat=a['saat'], toplu_esik=a['saat_toplu'], aday=0, hatirlatma=0, ozet=0, toplu_kapsanan=0, durum='')
    if a['saat'] <= 0:
        rapor['durum'] = 'kapalı'
        return rapor
    sinir_s = (an - timedelta(hours=a['saat'])).strftime('%Y-%m-%d %H:%M:%S')
    an_s = an.strftime('%Y-%m-%d %H:%M:%S')
    dakika = an.strftime('%Y-%m-%d %H:%M')
    eski = ','.join('?' for _ in ESKI_KAYNAKLAR)
    with db.transaction(conn):
        adaylar = [dict(r) for r in conn.execute(
            'SELECT id,proje,personel,kategori,kategori_code,' + BASLANGIC_SQL + ' bas FROM kayitlar WHERE ' + db.BEKLEYEN_SQL + ' '
            "AND COALESCE(kaynak,'') NOT IN (" + eski + ') AND ' + BASLANGIC_SQL + ' <= ? ORDER BY bas,id',
            (*ESKI_KAYNAKLAR, sinir_s))]
        rapor['aday'] = len(adaylar)
        if not adaylar:
            return rapor
        isaretli = {(r['kayit_id'], r['kullanici_adi']) for r in conn.execute(
            "SELECT i.kayit_id,i.kullanici_adi FROM hatirlatma_isaret i JOIN kayitlar k ON k.id=i.kayit_id "
            "WHERE i.tur='saat' AND " + db.bekleyen_sql('k'))}
        harita = _harita(conn)
        for ad, yk in _kullanicilar(conn):
            projeler = {}
            for r in adaylar:
                if (r['id'], ad) in isaretli or not _acik_kt(yk, r['proje']) or not _kapsamda(yk, r, harita):
                    continue
                projeler.setdefault(r['proje'], []).append(r)
            for proje, liste in sorted(projeler.items()):
                if len(liste) > a['saat_toplu']:
                    olay = 'hatirlatma-saat-ozet:%s:%s' % (proje, dakika)
                    metin = saat_ozet_metni(proje, liste, a['saat'])
                    eklendi = _ekle(conn, ad, liste[0]['id'], proje, olay, metin, zaman=an_s)
                    if not eklendi:  # aynı dakikada ikinci toplu satır (ör. CLI ile arka plan işi): anahtar ayrışsın
                        eklendi = _ekle(conn, ad, liste[0]['id'], proje, olay + ':' + str(liste[0]['id']), metin, zaman=an_s)
                    rapor['ozet'] += eklendi
                    rapor['toplu_kapsanan'] += len(liste)
                else:
                    for r in liste:
                        saniye = max(0, (an - datetime.strptime(r['bas'], '%Y-%m-%d %H:%M:%S')).total_seconds())
                        rapor['hatirlatma'] += _ekle(conn, ad, r['id'], proje, 'hatirlatma-saat:%d' % r['id'],
                                                     saat_metni(r['id'], r['personel'], saniye), zaman=an_s)
                conn.executemany("INSERT OR IGNORE INTO hatirlatma_isaret(kayit_id,kullanici_adi,tur,zaman) VALUES(?,?,'saat',?)",
                                 [(r['id'], ad, an_s) for r in liste])
        if rapor['hatirlatma'] or rapor['ozet']:
            db.denetim_yaz(conn, KIM, 'hatirlatma_uret', yeni={'saat_hatirlatma': rapor['hatirlatma'], 'saat_ozet': rapor['ozet']},
                           hedef_turu='bildirim', hedef_id=dakika)
    return rapor


# =============================================================== 2.3.3 — Gün sonu özeti (İstanbul saati)
def _yerel(aware, yerel_tz):
    """Aware zamanı sunucu yerel saatine (db.simdi() saatine) çevirip naive döndürür."""
    return (aware.astimezone(yerel_tz) if yerel_tz else aware.astimezone()).replace(tzinfo=None)


def istanbul_gunu(an, yerel_tz=None, tz=None):
    """Sunucu yerel saati 'an' (naive) için: (İstanbul şimdi, İstanbul gününün başı ve sonu sunucu yerel saatiyle).
    Dönüşüm aware datetime + astimezone ile yapılır; saat elle kaydırılmaz. tz None ise sunucu saati kullanılır."""
    if tz is None:
        gun = an.date()
        bas, bit = datetime.combine(gun, dtime(0)), datetime.combine(gun + timedelta(days=1), dtime(0))
        return an, bas.strftime('%Y-%m-%d %H:%M:%S'), bit.strftime('%Y-%m-%d %H:%M:%S')
    yerel_aware = an.replace(tzinfo=yerel_tz) if yerel_tz else an.astimezone()
    ist = yerel_aware.astimezone(tz)
    gun = ist.date()
    bas = datetime.combine(gun, dtime(0), tzinfo=tz)
    bit = datetime.combine(gun + timedelta(days=1), dtime(0), tzinfo=tz)
    return ist, _yerel(bas, yerel_tz).strftime('%Y-%m-%d %H:%M:%S'), _yerel(bit, yerel_tz).strftime('%Y-%m-%d %H:%M:%S')


def gun_sonu_metni(gun, toplam, eski, en_eski_sn, eklenen, onaylanan):
    """2.5.0: tek ölçü, tek cümle. 'Gün sonu 28.11.2026: onay bekleyen 24 kayıt var; 11 tanesi 3 günden eski (en eskisi 10 gün).
    Bugün eklenen 11, onaylanan 12.'"""
    from .bekleyen import ozet_cumlesi
    cumle = ozet_cumlesi(toplam, eski, en_eski_sn, sahip='onay')
    return 'Gün sonu %s: %s Bugün eklenen %d, onaylanan %d.' % (gun.strftime('%d.%m.%Y'), cumle, eklenen, onaylanan)


# =============================================================== 2.5.0 — ortak yardımcılar (tercih, istatistik, tek satır)
def _tercihli_alicilar(conn, a, tercih, ek_adlar=None):
    """Tercihi 'tercih' olan ve bekleyen kapsamı (bekleyen.kapsam) boş olmayan etkin kullanıcılar: [(ad, yk)].
    ek_adlar (GUN_SONU_ALICILAR): tercihten bağımsız eklenir (yok/pasif ad atlanır, bir kez günlüğe yazılır); kişi Şifre
    sayfasında kendisi 'Hiç' seçtiyse eklenmez."""
    from . import bekleyen
    secimler = bekleyen.tercihler(conn)
    sonuc, adlar = [], set()
    for ad, yk in _kullanicilar(conn):
        if not (yk.get('admin') or any(bekleyen.acik_kt(yk, p) for p in yk.get('projeler', {}))):
            continue
        if secimler.get(ad, bekleyen.varsayilan_tercih(yk, a['varsayilan'])) == tercih:
            sonuc.append((ad, yk)); adlar.add(ad)
    if ek_adlar:
        kayitli = {u['kullanici_adi']: u for u in conn.execute('SELECT kullanici_adi,yetki,aktif FROM panel_kullanicilari')}
        for ad in ek_adlar:
            u = kayitli.get(ad)
            if not u or not u['aktif'] or ad == KIM:
                _log_bir_kez('GUN_SONU_ALICILAR içindeki %r kullanıcısı yok ya da pasif; atlandı.' % ad[:60])
                continue
            if secimler.get(ad) == 'hic':
                continue
            if ad not in adlar:
                sonuc.append((ad, _yk(conn, ad, u['yetki']))); adlar.add(ad)
    return sonuc


def _istatistik(conn, an, ek=None):
    """Proje başına bekleyen istatistiği (tek GROUP BY): {proje: {n, eski (≥3 gün), gun1 (≥1 gün), en_eski_sn, en_eski_id}}.
    ek: (sql, parametreler) — 2.5.6 (M) kategori kapsamı koşulu (kapsamlı hesabın kendi sayıları)."""
    from . import bekleyen
    an_s = an.strftime('%Y-%m-%d %H:%M:%S')
    ek_sql, ek_par = (' AND ' + ek[0], list(ek[1])) if ek and ek[0] else ('', [])
    sonuc = {}
    for r in conn.execute('SELECT proje,COUNT(*) n,SUM(yas>=?) eski,SUM(yas>=?) gun1,MAX(yas) en_eski FROM (SELECT proje,'
                          + bekleyen.yas_sql() + ' yas FROM kayitlar WHERE ' + db.BEKLEYEN_SQL + ek_sql + ') GROUP BY proje',
                          (bekleyen.ESKI_SN, bekleyen.GUNLUK_ESIK_SN, an_s, *ek_par)):
        sonuc[r['proje']] = dict(n=r['n'], eski=r['eski'] or 0, gun1=r['gun1'] or 0,
                                 en_eski_sn=max(0, int(r['en_eski'])) if r['en_eski'] is not None else None, en_eski_id=None)
    for p, d in sonuc.items():
        d['en_eski_id'] = conn.execute('SELECT id FROM kayitlar WHERE ' + db.BEKLEYEN_SQL + ' AND proje=?' + ek_sql + ' ORDER BY ' + BASLANGIC_SQL
                                       + ' IS NULL,' + BASLANGIC_SQL + ',id LIMIT 1', (p, *ek_par)).fetchone()['id']
    return sonuc


def _kisi_istatistigi(conn, an, yk, genel, onbellek):
    """2.5.6 (M): kapsamsız hesapta genel istatistik; kapsamlı hesapta kendi kapsamıyla sayılmış istatistik (kapsam başına bir kez)."""
    if not yetki.kapsamli_mi(yk):
        return genel, ('', [])
    anahtar = tuple(sorted((p, tuple(sorted(v))) for p, v in yk['kategori_basliklari'].items()))
    if anahtar not in onbellek:
        ek = _ek_kosul(yk, _harita(conn))
        onbellek[anahtar] = (_istatistik(conn, an, ek), ek)
    return onbellek[anahtar]


def _proje_sayilari(conn, sql, par, ek):
    """'SELECT proje,COUNT(*) n FROM kayitlar WHERE … GROUP BY proje' sayımı; ek (kapsam koşulu) GROUP BY'dan önce eklenir."""
    if ek and ek[0]:
        sql = sql.replace(' GROUP BY proje', ' AND ' + ek[0] + ' GROUP BY proje'); par = (*par, *ek[1])
    return {r['proje']: r['n'] for r in conn.execute(sql, par)}


def _kisi_ozeti(yk, ist, tum_projeler=None, goren=False, gizle=False):
    """Kişinin kapsamındaki projelerin toplamı; satırın bağlanacağı kayıt = kapsamdaki en eski bekleyen.
    tum_projeler: kapsam bu projelerden seçilir (gün sonu: bugün eklenen/onaylanan projeleri de); bekleyen sayıları ist'ten.
    goren=True (GUN_SONU_ALICILAR'daki adlar, 2.4.2'deki gibi): kapsam kişinin GÖREBİLDİĞİ ('oku') projelerdir; ONAYSIZ_GORUNUM=gizle
    iken (gizle=True) onay yetkisi olmayan projelerin onaysız kayıtları ona gösterilmediği için o projeler sayılmaz."""
    from . import bekleyen
    adaylar = sorted(set(ist) | set(tum_projeler or ()))
    if goren:
        kapsam = [p for p in adaylar if yetki.izin(yk, p, 'oku') and (not gizle or yetki.izin(yk, p, 'kt'))]
    else:
        kapsam = bekleyen.kapsam(yk, adaylar)
    kps = [p for p in kapsam if p in ist]
    toplam = sum(ist[p]['n'] for p in kps)
    if not toplam:
        return None
    _, proje = max((ist[p]['en_eski_sn'] if ist[p]['en_eski_sn'] is not None else -1, p) for p in kps if ist[p]['n'])
    en_eski = max((ist[p]['en_eski_sn'] for p in kps if ist[p]['en_eski_sn'] is not None), default=None)
    return dict(projeler=kapsam, toplam=toplam, eski=sum(ist[p]['eski'] for p in kps), gun1=sum(ist[p]['gun1'] for p in kps),
                en_eski_sn=en_eski, proje=proje, kayit_id=ist[proje]['en_eski_id'])


def _tek_satir(conn, ad, onek, olay, kayit_id, proje, metin, zaman):
    """Kişiye aynı türden (önek) yalnız bir satır: bu olay zaten varsa 0; yoksa yenisi yazılır, öncekiler silinir (1).
    Önce eklenir, sonra silinir: yeni satır yeni bir numara alır (silinen en büyük numara yeniden kullanılsaydı tarayıcı
    yeni özeti "görülmüş" sayar, kart ve ses gelmezdi)."""
    if conn.execute('SELECT 1 FROM mesaj_bildirimleri WHERE kullanici_adi=? AND olay=?', (ad, olay)).fetchone():
        return 0
    n = _ekle(conn, ad, kayit_id, proje, olay, metin, en_cok=500, zaman=zaman)
    conn.execute('DELETE FROM mesaj_bildirimleri WHERE kullanici_adi=? AND tur=? AND olay LIKE ? AND olay<>?', (ad, 'hatirlatma', onek + '%', olay))
    return n


# =============================================================== 2.5.0 — Günlük satır (İstanbul HATIRLATMA_SAATI)
def _gunluk_adimi(conn, a, an, yerel_tz=None, tz=None, zorla=False):
    saat = a.get('gunluk_saat')
    rapor = dict(saat=saat.strftime('%H:%M') if saat else None, bildirim=0, bos=0, durum='')
    if saat is None and not zorla:
        rapor['durum'] = 'kapalı'
        return rapor
    if tz is None:
        tz = istanbul_tz()
    ist, _, _ = istanbul_gunu(an, yerel_tz, tz)
    gun = ist.date()
    rapor.update(tarih=gun.isoformat(), istanbul_saati=ist.strftime('%H:%M'))
    if not zorla:
        dk = ist.hour * 60 + ist.minute
        bas = saat.hour * 60 + saat.minute
        if dk < bas:
            rapor['durum'] = 'saati gelmedi'
            return rapor
        if dk > bas + GUNLUK_GEC_KALMA_DK:
            rapor['durum'] = 'bugünün saati geçti'
            return rapor
    olay = GUNLUK_ONEK + gun.isoformat()
    an_s = an.strftime('%Y-%m-%d %H:%M:%S')
    from . import bekleyen
    with db.transaction(conn):
        gonderilmis = {r['kullanici_adi'] for r in conn.execute('SELECT kullanici_adi FROM mesaj_bildirimleri WHERE olay=?', (olay,))}
        alicilar = [(ad, yk) for ad, yk in _tercihli_alicilar(conn, a, 'gunluk') if ad not in gonderilmis]
        if not alicilar:
            rapor['durum'] = 'bugün zaten gönderildi' if gonderilmis else 'alıcı yok'
            return rapor
        ist_ = _istatistik(conn, an); onbellek = {}
        for ad, yk in alicilar:
            o = _kisi_ozeti(yk, _kisi_istatistigi(conn, an, yk, ist_, onbellek)[0])
            if not o or not o['gun1']:
                rapor['bos'] += 1  # 1 günden eski bekleyen yoksa satır yok
                continue
            metin = bekleyen.ozet_cumlesi(o['toplam'], o['eski'], o['en_eski_sn'])
            rapor['bildirim'] += _tek_satir(conn, ad, GUNLUK_ONEK, olay, o['kayit_id'], o['proje'], metin, an_s)
        if rapor['bildirim']:
            rapor['durum'] = 'gönderildi'
            db.denetim_yaz(conn, KIM, 'hatirlatma_uret', yeni={'gunluk': rapor['bildirim']}, hedef_turu='bildirim', hedef_id=olay)
        else:
            rapor['durum'] = 'bugün zaten gönderildi' if gonderilmis else '1 günden eski bekleyen yok'
    return rapor


def _gun_sonu_adimi(conn, a, an, yerel_tz=None, tz=None, zorla=False):
    """2.5.0: alıcılar tercihi 'gun_sonu' olanlar (süperadmin/sahip varsayılan) + GUN_SONU_ALICILAR; her alıcı kendi kapsamını görür."""
    rapor = dict(saat=a['gun_sonu'].strftime('%H:%M') if a['gun_sonu'] else None, bildirim=0, bos=0, durum='')
    if a['gun_sonu'] is None and not zorla:
        rapor['durum'] = 'kapalı'
        return rapor
    if tz is None:
        tz = istanbul_tz()
    ist, bas_s, bit_s = istanbul_gunu(an, yerel_tz, tz)
    gun = ist.date()
    rapor.update(tarih=gun.isoformat(), istanbul_saati=ist.strftime('%H:%M'))
    if not zorla and ist.time().replace(second=0, microsecond=0) < a['gun_sonu']:
        rapor['durum'] = 'saati gelmedi'
        return rapor
    olay = GUN_SONU_ONEK + gun.isoformat()
    an_s = an.strftime('%Y-%m-%d %H:%M:%S')
    with db.transaction(conn):
        gonderilmis = {r['kullanici_adi'] for r in conn.execute('SELECT kullanici_adi FROM mesaj_bildirimleri WHERE olay=?', (olay,))}
        alicilar = [(ad, yk) for ad, yk in _tercihli_alicilar(conn, a, 'gun_sonu', a['gun_sonu_alicilar']) if ad not in gonderilmis]
        if not alicilar:
            rapor['durum'] = 'bugün zaten gönderildi' if gonderilmis else 'alıcı yok'
            return rapor
        ist_ = _istatistik(conn, an); onbellek = {}
        eklenen_sql = 'SELECT proje,COUNT(*) n FROM kayitlar WHERE silindi=0 AND ' + EKLENME_SQL + ' >= ? AND ' + EKLENME_SQL + ' < ? GROUP BY proje'
        onaylanan_sql = ("SELECT proje,COUNT(*) n FROM kayitlar WHERE kt=1 AND silindi=0 AND datetime(NULLIF(kt_zaman,'')) >= ? "
                         "AND datetime(NULLIF(kt_zaman,'')) < ? GROUP BY proje")
        genel_eklenen = _proje_sayilari(conn, eklenen_sql, (bas_s, bit_s), None)
        genel_onaylanan = _proje_sayilari(conn, onaylanan_sql, (bas_s, bit_s), None)
        tum = set(genel_eklenen) | set(genel_onaylanan)
        ek = set(a['gun_sonu_alicilar'] or ())
        for ad, yk in alicilar:
            kist, kek = _kisi_istatistigi(conn, an, yk, ist_, onbellek)
            eklenen = _proje_sayilari(conn, eklenen_sql, (bas_s, bit_s), kek) if kek[0] else genel_eklenen
            onaylanan = _proje_sayilari(conn, onaylanan_sql, (bas_s, bit_s), kek) if kek[0] else genel_onaylanan
            o = _kisi_ozeti(yk, kist, tum, goren=ad in ek, gizle=a.get('gizle'))
            if not o:
                rapor['bos'] += 1  # bekleyen yoksa bildirim yok (bildirim satırı bir kayda bağlı olmak zorunda)
                continue
            kps = o['projeler']
            metin = gun_sonu_metni(gun, o['toplam'], o['eski'], o['en_eski_sn'], sum(eklenen.get(p, 0) for p in kps),
                                   sum(onaylanan.get(p, 0) for p in kps))
            rapor['bildirim'] += _tek_satir(conn, ad, GUN_SONU_ONEK, olay, o['kayit_id'], o['proje'], metin, an_s)
        if rapor['bildirim']:
            rapor['durum'] = 'gönderildi'
            db.denetim_yaz(conn, KIM, 'hatirlatma_uret', yeni={'gun_sonu': rapor['bildirim']}, hedef_turu='bildirim', hedef_id=olay)
        else:
            rapor['durum'] = 'bugün zaten gönderildi' if gonderilmis else 'bekleyen kayıt yok'
    return rapor



# =============================================================== 2.3.8 — Bekleyen özeti (İstanbul saati, dilim başına bir)
def _dk_metni(dk):
    return '%02d:%02d' % (dk // 60, dk % 60)


def pencere_metni(pencere):
    bas, bit = pencere
    return 'bütün gün' if (bas, bit) == (0, 24 * 60) else '%s-%s' % (_dk_metni(bas), _dk_metni(bit))


def ozet_dilimleri(pencere, saat):
    """Pencere içindeki gönderim saatleri (gece yarısından dakika): başlangıç + k × aralık, bitiş dâhil (24:00 hariç)."""
    bas, bit = pencere
    if saat <= 0:
        return []
    adim = saat * 60
    return [d for d in range(bas, bit + 1, adim) if d < 24 * 60]


def ozet_dilimi(ist, pencere, saat, zorla=False):
    """İstanbul saati 'ist' için içinde bulunulan dilim (gece yarısından dakika) ya da None (pencere dışı).
    Dilim, pencere başından itibaren aralık ızgarasında 'ist'ten önceki son noktadır; bir sonraki dilime kadar geçerlidir.
    Pencere bitişinden OZET_GEC_KALMA_DK sonrasına kalan gönderim yapılmaz. zorla=True: pencere dışında da ızgaradaki son nokta."""
    bas, bit = pencere
    adim = saat * 60
    dk = ist.hour * 60 + ist.minute
    k = (dk - bas) // adim
    dilim = max(0, bas + k * adim)
    if zorla:
        return dilim
    if k < 0 or dilim > bit or dilim >= 24 * 60:
        return None
    if dk > bit and dk >= bit + OZET_GEC_KALMA_DK:
        return None
    return dilim


def bekleyen_ozet_metni(toplam, eski, en_eski_sn, yeni, saat):
    """2.5.0: 'Onayınızı bekleyen 24 kayıt var; 11 tanesi 3 günden eski (en eskisi 10 gün). Son 2 saatte 3 yeni kayıt geldi.'"""
    from .bekleyen import ozet_cumlesi
    metin = ozet_cumlesi(toplam, eski, en_eski_sn)
    if yeni:
        metin += ' Son %d saatte %d yeni kayıt geldi.' % (saat, yeni)
    return metin


def _bekleyen_ozet_adimi(conn, a, an, yerel_tz=None, tz=None, zorla=False):
    """2.3.8 bekleyen özeti; 2.5.0'dan beri yalnız tercihi '2 saatte bir' olanlara gider ve kişide tek satır kalır
    (yeni dilimin satırı yazılınca öncekiler silinir). Bekleyeni kalmayan alıcının eski özeti de silinir."""
    saat = a.get('ozet_saat', 0)
    pencere = a.get('ozet_pencere') or (8 * 60, 20 * 60)
    rapor = dict(aralik_saat=saat, pencere=pencere_metni(pencere), dilim=None, bildirim=0, bos=0, eskiyen=0, durum='')
    if saat <= 0:
        rapor['durum'] = 'kapalı'
        return rapor
    if tz is None:
        tz = istanbul_tz()
    ist, _, _ = istanbul_gunu(an, yerel_tz, tz)
    rapor['istanbul_saati'] = ist.strftime('%H:%M')
    dilim = ozet_dilimi(ist, pencere, saat, zorla)
    if dilim is None:
        rapor['durum'] = 'pencere dışı'
        return rapor
    dilim_s = '%s %s' % (ist.date().isoformat(), _dk_metni(dilim))
    rapor['dilim'] = dilim_s
    olay = OZET_ONEK + dilim_s
    an_s = an.strftime('%Y-%m-%d %H:%M:%S')
    yeni_sinir = (an - timedelta(hours=saat)).strftime('%Y-%m-%d %H:%M:%S')
    with db.transaction(conn):
        gonderilmis = {r['kullanici_adi'] for r in conn.execute('SELECT kullanici_adi FROM mesaj_bildirimleri WHERE olay=?', (olay,))}
        alicilar = [(ad, yk) for ad, yk in _tercihli_alicilar(conn, a, '2saat') if ad not in gonderilmis]
        if not alicilar:
            rapor['durum'] = 'bu dilim zaten gönderildi' if gonderilmis else 'alıcı yok'
            return rapor
        ist_ = _istatistik(conn, an); onbellek = {}
        yeni_sql = 'SELECT proje,COUNT(*) n FROM kayitlar WHERE silindi=0 AND ' + EKLENME_SQL + ' > ? AND ' + EKLENME_SQL + ' <= ? GROUP BY proje'
        genel_yeni = _proje_sayilari(conn, yeni_sql, (yeni_sinir, an_s), None)
        for ad, yk in alicilar:
            kist, kek = _kisi_istatistigi(conn, an, yk, ist_, onbellek)
            yeni = _proje_sayilari(conn, yeni_sql, (yeni_sinir, an_s), kek) if kek[0] else genel_yeni
            o = _kisi_ozeti(yk, kist)
            if not o:
                rapor['bos'] += 1
                rapor['eskiyen'] += conn.execute("DELETE FROM mesaj_bildirimleri WHERE kullanici_adi=? AND tur='hatirlatma' AND olay LIKE ?",
                                                 (ad, OZET_ONEK + '%')).rowcount
                continue
            onceki = conn.execute("SELECT COUNT(*) FROM mesaj_bildirimleri WHERE kullanici_adi=? AND tur='hatirlatma' AND olay LIKE ?",
                                  (ad, OZET_ONEK + '%')).fetchone()[0]
            metin = bekleyen_ozet_metni(o['toplam'], o['eski'], o['en_eski_sn'], sum(yeni.get(p, 0) for p in o['projeler']), saat)
            if _tek_satir(conn, ad, OZET_ONEK, olay, o['kayit_id'], o['proje'], metin, an_s):
                rapor['bildirim'] += 1
                rapor['eskiyen'] += onceki
        if rapor['bildirim']:
            rapor['durum'] = 'gönderildi'
            db.denetim_yaz(conn, KIM, 'hatirlatma_uret', yeni={'bekleyen_ozet': rapor['bildirim']}, hedef_turu='bildirim', hedef_id=olay)
        else:
            rapor['durum'] = 'bu dilim zaten gönderildi' if gonderilmis else 'bekleyen kayıt yok'
    return rapor


def rapor_metni(rapor):
    """CLI için kısa Türkçe özet (adım başına sayılar)."""
    s, g = rapor.get('saat') or {}, rapor.get('gun_sonu') or {}
    if rapor.get('durum') == 'kapalı':
        satirlar = ['Kayıt başına hatırlatma: kapalı (HATIRLATMA_KAYIT_BAZLI=0; yerine kişi başına tek satır).']
    else:
        satirlar = ['3 gün kuralı (%s): %d kayıt hatırlatması, %d proje özeti.' % (rapor.get('tarih'), rapor.get('hatirlatma', 0), rapor.get('ozet', 0))]
        if s.get('durum') == 'kapalı':
            satirlar.append('2 saat kuralı: kapalı (HATIRLATMA_SAAT=0).')
        else:
            satirlar.append('2 saat kuralı: eşiği geçen %d kayıt; %d yeni kayıt hatırlatması, %d toplu bildirim (%d kayıt kapsandı).' % (
                s.get('aday', 0), s.get('hatirlatma', 0), s.get('ozet', 0), s.get('toplu_kapsanan', 0)))
    gl = rapor.get('gunluk') or {}
    durum = gl.get('durum') or ''
    if durum == 'kapalı':
        satirlar.append('Günlük hatırlatma: kapalı (HATIRLATMA_SAATI boş).')
    elif durum == 'saati gelmedi':
        satirlar.append('Günlük hatırlatma: henüz saati gelmedi (İstanbul saati %s, gönderim %s).' % (gl.get('istanbul_saati'), gl.get('saat')))
    elif gl:
        satirlar.append('Günlük hatırlatma (%s): %d alıcıya gönderildi; durum: %s.' % (gl.get('tarih'), gl.get('bildirim', 0), durum))
    durum = g.get('durum') or ''
    if durum == 'kapalı':
        satirlar.append('Gün sonu özeti: kapalı (GUN_SONU_SAAT boş).')
    elif durum == 'saati gelmedi':
        satirlar.append('Gün sonu özeti: henüz saati gelmedi (İstanbul saati %s, gönderim %s). Hemen denemek için --gun-sonu-zorla.' % (
            g.get('istanbul_saati'), g.get('saat')))
    else:
        satirlar.append('Gün sonu özeti (%s): %d alıcıya gönderildi; durum: %s.' % (g.get('tarih'), g.get('bildirim', 0), durum))
    b = rapor.get('bekleyen_ozet') or {}
    durum = b.get('durum') or ''
    if durum == 'kapalı':
        satirlar.append('Bekleyen özeti: kapalı (BEKLEYEN_OZET_SAAT=0).')
    elif durum == 'pencere dışı':
        satirlar.append('Bekleyen özeti: pencere dışında (İstanbul saati %s, pencere %s, %d saatte bir). Hemen denemek için --bekleyen-ozet-zorla.' % (
            b.get('istanbul_saati'), b.get('pencere'), b.get('aralik_saat', 0)))
    elif b:
        satirlar.append('Bekleyen özeti (%s): %d alıcıya gönderildi, %d önceki özet kaldırıldı, %d alıcının bekleyeni yok; durum: %s.' % (
            b.get('dilim'), b.get('bildirim', 0), b.get('eskiyen', 0), b.get('bos', 0), durum))
    return '\n'.join(satirlar)
