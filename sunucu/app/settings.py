"""Sunucu ayarları; gerçek sırlar yalnızca ortam veya .env üzerinden alınır."""
import os
from pathlib import Path
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env', override=False)
DATA = Path(os.getenv('PANEL_VERI', str(ROOT / 'data'))).resolve()
DATA.mkdir(parents=True, exist_ok=True)

def _tam_sayi(ad, varsayilan, en_az=0):
    """Ortamdan tam sayı okur; boş ya da geçersiz değerde varsayılanı kullanır (sunucu çökmez)."""
    ham = str(os.getenv(ad, '') or '').strip()
    if not ham:
        return varsayilan
    try:
        deger = int(float(ham))
    except (TypeError, ValueError, OverflowError):
        return varsayilan
    return max(en_az, deger)

def _pozitif(ad, varsayilan):
    """1'den küçük (0, negatif) ya da geçersiz değer varsayılana döner (0 burada 'kapalı/sınırsız' anlamına gelmez)."""
    deger = _tam_sayi(ad, varsayilan, en_az=0)
    return deger if deger >= 1 else varsayilan

def settings():
    media = Path(os.getenv('GORSEL_KLASOR', str(DATA / 'gorseller'))).resolve()
    archive = Path(os.getenv('ARSIV_KLASOR', str(DATA / 'telegram_gorseller'))).resolve()
    media.mkdir(parents=True, exist_ok=True)
    return {
        'BOT_KLASOR': str(DATA), 'DB': str(DATA / 'panel.db'),
        'GORSEL_KLASOR': str(media), 'ARSIV_KLASOR': str(archive),
        'EK_GORSEL_KLASORLERI': [str(archive)], 'ONBELLEK': str(DATA / 'tmp'),
        'LOG_DOSYA': str(DATA / 'bot_log.txt'), 'HTTPS': os.getenv('HTTPS', '0'),
        'PORT': int(os.getenv('PORT', '8080')), 'DINLE': os.getenv('DINLE', '127.0.0.1'),
        'TRUST_PROXY': os.getenv('TRUST_PROXY', '0'),
        'PROJELER': ['PP', 'PA', 'OF', 'HI', 'VI', 'GA', 'BETA'], 'SAYFA_BOYU': 48,
        'PROJE_RENK': {'PP': '#A6A6A6', 'PA': '#4472C4', 'OF': '#FFFF00', 'HI': '#FF0000', 'VI': '#7030A0', 'GA': '#00B050', 'BETA': '#FFA500'},
        'GYAZO_PROXY': os.getenv('GYAZO_PROXY', '1'), 'MAX_GORSEL_BYTES': 10 * 1024 * 1024,
        # 2.3.2 — Snappark/Teamzone görsellerini sunucu üzerinden getir ve kopyala (varsayılan GYAZO_PROXY ile aynı; 0 = kapalı).
        'DIS_GORSEL_PROXY': os.getenv('DIS_GORSEL_PROXY', os.getenv('GYAZO_PROXY', '1')),
        # Yalnız yerel uçtan uca test: dış görsel adaylarını bu loopback adrese yönlendirir (127.0.0.1:PORT ya da localhost:PORT;
        # başka değer yok sayılır). Canlı sunucuda TANIMLAMAYIN.
        'DIS_GORSEL_TEST_HOST': os.getenv('DIS_GORSEL_TEST_HOST', ''),
        # Görsel önbelleği sınırları: tmp/gyazo için MB ve gün, tmp/thumbs için MB. 0 = sınır yok.
        # Gyazo kopyaları tek kaynağı Gyazo olan kayıtların sunucudaki tek kopyasıdır: varsayılan yaş sınırı yok (0), boyut 2000 MB;
        # boyut dolunca yine en eski (en uzun süre görüntülenmeyen) silinir.
        'GYAZO_ONBELLEK_MB': _tam_sayi('GYAZO_ONBELLEK_MB', 2000),
        'GYAZO_ONBELLEK_GUN': _tam_sayi('GYAZO_ONBELLEK_GUN', 0),
        'KUCUK_ONBELLEK_MB': _tam_sayi('KUCUK_ONBELLEK_MB', 300),
        # 2.3.1 — Onaysız kayıt görünürlüğü (kt yetkisi olmayan kullanıcı için): 'uyar' (varsayılan; kırmızı rozet ve şerit)
        # ya da 'gizle' (onaysız kayıtlar liste/arama/ayrıntı/çıktıda hiç görünmez). Başka değer 'uyar' sayılır.
        'ONAYSIZ_GORUNUM': 'gizle' if str(os.getenv('ONAYSIZ_GORUNUM', '') or '').strip().lower() == 'gizle' else 'uyar',
        # 2.3.1 — Hatırlatma bildirimleri: yaş eşiği (gün), tekrar aralığı (gün), arka plan kontrol sıklığı (dk; 0 = kapalı, en çok 7 gün),
        # kullanıcı başına GÜNLÜK en çok kayıt hatırlatması (aşan kısım o günün proje özetine katlanır).
        # 0, negatif ya da geçersiz değer (eşik/tekrar/sınır için) varsayılana döner; hatirlatma.ayarlar() aynı kuralı uygular.
        'HATIRLATMA_GUN': _pozitif('HATIRLATMA_GUN', 3),
        'HATIRLATMA_TEKRAR_GUN': _pozitif('HATIRLATMA_TEKRAR_GUN', 3),
        'HATIRLATMA_KONTROL_DK': min(_tam_sayi('HATIRLATMA_KONTROL_DK', 10), 7 * 24 * 60),
        'HATIRLATMA_GUNLUK_SINIR': _pozitif('HATIRLATMA_GUNLUK_SINIR', 50),
        # 2.3.3 — 2 saat bildirimi (saat; 0 = kapalı), aynı projeden kaç kayıttan fazlası tek toplu bildirime döner,
        # gün sonu özeti saati (İstanbul, SS:DD; boş ya da 0 = kapalı) ve alıcıları (boş = tüm aktif yöneticiler).
        # Doğrulama hatirlatma.ayarlar() içinde: geçersiz değer varsayılana döner.
        # 2.3.8: HATIRLATMA_SAAT varsayılanı 0 (kapalı); yerini bekleyen özeti aldı. Eski davranış için HATIRLATMA_SAAT=2.
        'HATIRLATMA_SAAT': _tam_sayi('HATIRLATMA_SAAT', 0, en_az=-1),  # negatif → -1 → hatirlatma.ayarlar() varsayılan 0'a çevirir
        'HATIRLATMA_SAAT_TOPLU': _pozitif('HATIRLATMA_SAAT_TOPLU', 5),
        'GUN_SONU_SAAT': os.getenv('GUN_SONU_SAAT', '18:00'),
        'GUN_SONU_ALICILAR': os.getenv('GUN_SONU_ALICILAR', ''),
        # 2.3.8 — Bekleyen özeti: kaç saatte bir (0 = kapalı), hangi saatler arasında (İstanbul, SS:DD-SS:DD; boş = bütün gün)
        # ve yöneticiler (süperadmin) de alsın mı (1/0). Doğrulama hatirlatma.ayarlar() içinde.
        'BEKLEYEN_OZET_SAAT': _tam_sayi('BEKLEYEN_OZET_SAAT', 2, en_az=-1),
        'BEKLEYEN_OZET_PENCERE': os.getenv('BEKLEYEN_OZET_PENCERE', '08:00-20:00'),
        'BEKLEYEN_OZET_YONETICI': os.getenv('BEKLEYEN_OZET_YONETICI', '1'),
        # 2.5.0 (D) — Bekleyen onaylar: kayıt başına eski hatırlatmalar (0 = kapalı, varsayılan), günlük tek satırın saati
        # (İstanbul, SS:DD; boş/0 = kapalı) ve proje adminlerinin varsayılan tercihi (gunluk | 2saat | gun_sonu | hic).
        'HATIRLATMA_KAYIT_BAZLI': os.getenv('HATIRLATMA_KAYIT_BAZLI', '0'),
        'HATIRLATMA_SAATI': os.getenv('HATIRLATMA_SAATI', '09:30'),
        'HATIRLATMA_VARSAYILAN': os.getenv('HATIRLATMA_VARSAYILAN', 'gunluk'),
        # 2.3.6 — Panelden eklenen kanıtların kategorisi (varsayılan SMS). Katalogda yoksa açılışta oluşturulur
        # (etkin, tüm etkin projelere bağlı). Asıl okuma katalog.panel_kategori_etiketi() içindedir; burası bilgi amaçlıdır.
        'PANEL_EKLEME_KATEGORI': (os.getenv('PANEL_EKLEME_KATEGORI', '') or '').strip() or 'SMS',
        # 2.4.0 — Onay / onay kaldırma diğer proje sorumlularına zil bildirimi olarak da gitsin mi (1/0; varsayılan 0 = gitmez;
        # işlem geçmişine her durumda yazılır) ve Kayıtlar'daki "Bekleme" rozetinin turuncuya döndüğü süre (saat; varsayılan 2).
        # Rozet HATIRLATMA_GUN gün dolunca kırmızı olur. Doğrulama hatirlatma.ayarlar() içinde.
        'BILDIRIM_ONAY': os.getenv('BILDIRIM_ONAY', '0'),
        'BEKLEME_UYARI_SAAT': _pozitif('BEKLEME_UYARI_SAAT', 2),
    }

AYAR = settings()
