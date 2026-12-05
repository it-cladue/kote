"""2.5.0 (Takım A) — Teknik yüzey: yalnız sahibin (sistem sahibi, operatör) göreceği işlem kayıtları.

İşlem Geçmişi (/denetim, /denetim.csv) ve ana sayfadaki "Son işlemler" sahip olmayan herkes için bu olay türlerini
göstermez: güvenlik/erişim engelleri, CSRF ve sunucu hataları, çalışma ayarları, API anahtarları, Telegram yönetici
girişleri, hesap kilitleri, yedekler, bot bakım/kontrol işleri, İşlem Geçmişi CSV indirmeleri ve veri aktarımı.
İki adımlı doğrulama (2fa_*) ve hesap (kullanici_*) olayları hesap olaylarıdır; süperadmin (firma yöneticisi) görür.
IP adresleri (sütun, arama, CSV sütunu) yalnız sahibe görünür; bu kural panel.py'de yetki.teknik_mi ile uygulanır.
2.6.0: sahibin saklanan şifreyi görüntülemesi ('sifre_goruntule') de teknik olaydır; süperadmin bu satırı görmez."""

# Tam adıyla teknik olan işlem kodları.
TEKNIK_ISLEMLER = frozenset({
    'erisim_red', 'erisim_ayar', 'csrf_hata', 'sunucu_hata', 'ayar_degistir', 'ayar_varsayilan',
    'giris_kilit', 'giris_sinir', 'bot_kontrol', 'bot_bakim', 'bot_yedek', 'bot_oturum_temizle', 'bot_inbox_tekrar',
    'denetim_aktar',
    'sifre_goruntule',  # 2.6.0: sahibin belirlenen şifreyi görüntülemesi; satır yalnız sahipte görünür
})

# Bu öneklerle başlayan bütün işlem kodları teknik sayılır (yeni alt türler de kendiliğinden gizlenir).
TEKNIK_ONEKLER = ('api_anahtar_', 'telegram_admin_giris', 'yedek', 'bot_bakim_', 'veri_aktarimi')


def teknik_islem_mi(kod):
    kod = str(kod or '')
    return kod in TEKNIK_ISLEMLER or any(kod.startswith(o) for o in TEKNIK_ONEKLER)


def sql_disla(sutun='d.islem'):
    """(sql, parametreler): teknik işlem kodlarını dışlayan WHERE parçası. LIKE kullanılmaz ('_' joker olmasın)."""
    tam = sorted(TEKNIK_ISLEMLER)
    parcalar = ["COALESCE(%s,'') NOT IN (%s)" % (sutun, ','.join('?' for _ in tam))]
    par = list(tam)
    for onek in TEKNIK_ONEKLER:
        parcalar.append("substr(COALESCE(%s,''),1,%d)<>?" % (sutun, len(onek)))
        par.append(onek)
    return '(' + ' AND '.join(parcalar) + ')', par
