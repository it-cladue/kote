"""Sunucu işletim komutları. python -m app.cli --help"""
import argparse
import getpass
import json
import os
import shutil
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from . import db, kullanicilar
from .settings import AYAR, ROOT

class _TurkceParser(argparse.ArgumentParser):
    """argparse'ın İngilizce metinlerini Türkçeleştirir."""
    def __init__(self,*a,**k):
        k.setdefault('add_help',False)
        super().__init__(*a,**k)
        self.add_argument('-h','--help',action='help',help='Bu yardımı göster ve çık')
        self._positionals.title='Zorunlu değerler'; self._optionals.title='Seçenekler'
    def error(self,message):
        if 'invalid choice' in message:
            secim=message.split("'")[1] if "'" in message else ''
            message="bilinmeyen komut '"+secim+"'. Komutlar: "+', '.join(self._subparsers._group_actions[0].choices.keys()) if self._subparsers else message
        elif 'required' in message: message='eksik değer: '+message.split(':')[-1].strip()
        self.print_usage(sys.stderr); raise SystemExit('Hata: '+message+" ('--help' ile kullanım bilgisi)")

def _kategori_kapsami_cli(ad,ekle,temizle,yetki_metni=None,yaz=True):
    """2.5.6 (M): kullanici-rol --kategori OF=CVPS,DDS / --kategori-temizle OF. Mevcut kapsam okunur, verilen projeler değişir,
    tamamı doğrulanıp tek işlemde yazılır (bilinmeyen kategori → hata, hiçbir şey yazılmaz). Dönüş: yeni kapsam.
    yetki_metni + yaz=False: rol değişikliğinden ÖNCE yeni role göre yalnız doğrulama (rol yazılıp kapsam reddedilmesin)."""
    c=db.baglan(AYAR['DB'])
    try:
        with db.transaction(c):
            kapsam={p:set(v) for p,v in kullanicilar.kategori_kapsami_oku(c,ad).items()}
            for p in temizle: kapsam.pop(str(p).strip().upper(),None)
            for madde in ekle:
                if '=' not in madde: raise ValueError('--kategori biçimi PROJE=KAT1,KAT2 olmalı (ör. OF=CVPS,DDS).')
                p,degerler=madde.split('=',1)
                kapsam[p.strip().upper()]=[x.strip() for x in degerler.split(',') if x.strip()]
            if yetki_metni is not None: kullanicilar.kategori_kapsami_dogrula(c,yetki_metni,kapsam)
            if not yaz: return kapsam
            kullanicilar.kategori_kapsami_yaz(c,ad,kapsam,'sunucu-cli')
            return kullanicilar.kategori_kapsami_oku(c,ad)
    finally:
        c.close()

def _gyazo_tekrar_tara(c,args):
    """2.6.0-P: gyazo-onbellekle --tekrar-tara [--esik N] [--sil]. Ağ kullanmaz; rapor ekrana ve veri klasöründe
    gyazo-tekrar-tara.json dosyasına yazılır. --sil yalnız onbellek/gyazo ve onbellek/dis dosyalarını ve küçük resimlerini siler."""
    if not args.tekrar_tara: raise SystemExit('Hata: --sil yalnız --tekrar-tara ile birlikte kullanılır.')
    from . import gorsel
    r=gorsel.tekrar_tara(gorsel.GorselCozucu(AYAR,AYAR['ONBELLEK']),c,esik=args.esik,sil=args.sil)
    yol=os.path.join(AYAR['BOT_KLASOR'],'gyazo-tekrar-tara.json')
    try:
        with open(yol,'w',encoding='utf-8') as f: json.dump(r,f,ensure_ascii=False,indent=2)
    except OSError as e: print('Rapor dosyası yazılamadı: '+str(e),file=sys.stderr); yol=None
    print(json.dumps(r,ensure_ascii=False,indent=2))
    for g in r['gruplar']:
        print(f"Aynı görsel {g['adet']} kimlikte ({g['dosya']} dosya): {', '.join(g['kimlikler'])}"+(' …' if g['adet']>len(g['kimlikler']) else '')+(f" · korunan {len(g['korunan'])}" if g['korunan'] else ''))
    for k in r.get('guvensiz_klasor') or []:
        print(f"Uyarı: {k} önbellek kökü dışında ya da görsel klasörünün içinde; buradaki dosyalar yalnız raporlandı, silinmedi.")
    ozet=f"GYAZO_TEKRAR_TARA: {len(r['gruplar'])} grup (taranan {r['taranan']} dosya, eşik {r['esik']} kimlik)"
    if args.sil: ozet+=f"; silinen {r['silinen_dosya']} dosya, {r['silinen_kucuk']} küçük resim"
    elif r['gruplar']: ozet+='; silmek için --sil ile yeniden çalıştırın'
    print(ozet+('; rapor: '+yol if yol else ''))

def _alt(sub,ad,aciklama):
    return sub.add_parser(ad,help=aciklama,description=aciklama)

def _sifre_belirle_denetimi(ad,kaynak,ilk):
    """2.6.0 (R): sifre-sifirla için İşlem Geçmişi satırı 'sifre_belirle' (kim: sunucu-cli). Şifre yazılmaz."""
    conn=db.baglan(AYAR['DB'])
    try:
        with db.transaction(conn):
            db.denetim_yaz(conn,'sunucu-cli','sifre_belirle',yeni={'kaynak':kaynak,'ilk_giriste_degissin':ilk},hedef_turu='hesap',
                           hedef_id=(ad or '').strip().lower(),aciklama='Sunucuda sifre-sifirla')
    finally:
        conn.close()


def _sifre_sifirla_uret(args):
    """2.6.0 (R): sifre-sifirla --uret. Şifreyi kullanicilar.gecici_parola_uret üretir, hesap aktif olur, ilk girişte değiştirilir.
    Şifre yalnız terminale bir kez yazılır; panelde saklanmaz (saklanan eski kopya da silinir)."""
    if getattr(args,'password_env',None): raise SystemExit('Hata: --uret ile --password-env birlikte verilemez.')
    if args.kalici: raise SystemExit('Hata: --uret ile --kalici birlikte verilemez (üretilen şifre ilk girişte değiştirilir).')
    sifre=kullanicilar.gecici_parola_uret()
    try:
        kullanicilar.guncelle(AYAR,args.ad,sifre=sifre,sifre_degistir=1,aktif=1,islem_yapan='sunucu-cli')
    except ValueError as e: raise SystemExit('Hata: '+str(e))
    _sifre_belirle_denetimi(args.ad,'uretildi',1)
    print('Panel hesabı hazır:',args.ad)
    print('Geçici şifre: '+sifre+'  (ilk girişte değiştirilecek)')


def main():
    parser=_TurkceParser(prog='python -m app.cli',description='Kanıt Paneli sunucu araçları',epilog='Örnek: KANIT_PW=GucluParola1 python -m app.cli sifre-sifirla admin --password-env KANIT_PW --kalici')
    sub=parser.add_subparsers(dest='command',required=True,title='Komutlar',metavar='KOMUT')
    admin=_alt(sub,'admin-ekle','İlk veya ek panel hesabını oluştur')
    admin.add_argument('ad',nargs='?',default='admin',help='Kullanıcı adı (varsayılan: admin)'); admin.add_argument('--yetki',default='admin',help="Yetki: admin (süperadmin), sahip veya 'OF:oku,kt' gibi proje kapsamı")
    admin.add_argument('--sahip',action='store_true',help='Hesabı sahip rolüyle aç (süperadminin üstü; API anahtarları ve erişim sınırı). --yetki sahip ile aynı')
    admin.add_argument('--iki-adim',dest='iki_adim',choices=('evet','hayir','politika'),default='evet',metavar='evet|hayir|politika',help='İki adımlı doğrulama zorunluluğu (2.5.1 varsayılanı evet: hesap ilk girişte Google Authenticator kurar; politika = genel IKI_ADIM_ZORUNLU ayarına göre)')
    reset=_alt(sub,'sifre-sifirla','Mevcut hesabın parolasını sıfırla ve hesabı aktif et');reset.add_argument('ad',help='Kullanıcı adı')
    for command in (admin,reset):
        command.add_argument('--password-env',metavar='DEGISKEN',help='Parolanın okunacağı ortam değişkeninin adı; parolayı komut satırına yazmayın')
        command.add_argument('--kalici',action='store_true',help='Parola kalıcıdır; ilk girişte değiştirme zorunluluğu konmaz')
    # 2.6.0 (R): güçlü geçici şifreyi sunucu üretir ve terminale bir kez yazar (ilk girişte değiştirilir; saklanmaz).
    reset.add_argument('--uret',action='store_true',help='Güçlü bir geçici şifre üret ve bir kez göster (ilk girişte değiştirilir); --password-env ile birlikte verilemez')
    old=_alt(sub,'ice-aktar','Eski klasörü/Exceli bir kez aktar; canlı Excel bağlantısı kurmaz')
    old.add_argument('kaynak',help='Eski Excel dosyası veya bot klasörü yolu')
    _alt(sub,'arsiv-tara','Sunucuya taşınmış telegram_gorseller klasörünü indeksle')
    topla=_alt(sub,'gyazo-onbellekle','Kayıtlardaki Gyazo/Snappark/Teamzone görsellerini sunucuya bir kez indir; açılamayanları raporla (yeniden çalıştırılabilir)')
    topla.add_argument('--en-cok',type=int,default=0,metavar='N',help='Yalnız ilk N bağlantıyı dene (deneme için)')
    topla.add_argument('--bekleme',type=float,default=0.15,metavar='SN',help='İki indirme arasındaki bekleme, saniye (varsayılan 0.15)')
    topla.add_argument('--rapor',metavar='DOSYA',help='Açılamayan bağlantı listesi; varsayılan veri klasöründe gyazo-acilamayan.csv')
    topla.add_argument('--yeni-en-cok',type=int,default=0,metavar='N',help='Bu çalıştırmada en çok N yeni indirme (gece planı); kalanı sonraki çalıştırmaya')
    topla.add_argument('--pencere',metavar='BAS-BIT',help='Yalnız bu saat aralığında çalış ve bitişte dur, örn. 22:30-07:30 (gece yarısını aşabilir)')
    topla.add_argument('--saat-dilimi',default='Europe/Istanbul',metavar='BOLGE',help='--pencere için saat dilimi (varsayılan Europe/Istanbul)')
    topla.add_argument('--ayrintili',action='store_true',help='Her bağlantı için satır yaz (--en-cok 100 ve altında kendiliğinden açık)')
    topla.add_argument('--on-kontrol-atla',action='store_true',help='Başlangıçtaki Gyazo erişim denemesini atla')
    # 2.6.0-P: tekrar tarama (ağ kullanmaz): aynı görseli 3+ farklı kimlikte taşıyan önbellek dosyaları
    topla.add_argument('--tekrar-tara',action='store_true',help='İndirme yapma; önbellekte aynı görseli (SHA-256) en az --esik farklı kimlikte taşıyan dosyaları raporla (ör. Gyazo\'nun "hazırlanıyor" görseli). Ağ kullanmaz')
    topla.add_argument('--esik',type=int,default=3,metavar='N',help='--tekrar-tara için en az kaç farklı kimlik (varsayılan 3)')
    topla.add_argument('--sil',action='store_true',help='--tekrar-tara ile: raporlanan önbellek dosyalarını ve küçük resimlerini sil (yalnız onbellek/gyazo ve onbellek/dis; görsel klasörüne ve gyazo_kopya\'ya dokunmaz). Silinenler sonraki indirmede yeniden alınır')
    backup=_alt(sub,'yedekle','Tutarlı SQLite yedeği ve isteğe bağlı görsel kopyası')
    backup.add_argument('hedef',help='Yedeklerin yazılacağı klasör (altına tarihli klasör açılır)');backup.add_argument('--gorseller',action='store_true',help='Görsel ve arşiv klasörlerini de kopyala')
    hat=_alt(sub,'hatirlatma-uret','Onay bekleyen kayıtlar için hatırlatma bildirimlerini hemen üret (JSON rapor). Günlük kullanıcı sınırı ve günde bir kuralı nedeniyle aynı gün tekrar çalıştırmak yeni satır eklemez')
    hat.add_argument('--tarih',metavar='YYYY-AA-GG',help='3 gün kuralını bugün yerine bu (geçmiş) güne göre üret; ileri tarih kabul edilmez (gerçek günleri susturur). 2 saat ve gün sonu adımları her zaman şimdiki saate göre çalışır')
    hat.add_argument('--gun-sonu-zorla',action='store_true',help='Bugünün gün sonu özetini 18:00 beklenmeden hemen üret (sunucuda deneme için; yine günde bir kez)')
    hat.add_argument('--bekleyen-ozet-zorla',action='store_true',help='Şu anki dilimin bekleyen özetini ("Onay bekleyen N kayıt var") pencere dışında da hemen üret (sunucuda deneme için; yine dilim başına bir kez)')
    kat=_alt(sub,'kategori-temizle','Kayıtlardaki kategori yazımlarını listele ve katalog adlarında birleştir (2.3.5). Çıkış kodu: 0 başarı (değişiklik olmasa da), 1 hata (hiçbir şey yazılmaz)')
    kat.add_argument('--listele',action='store_true',help='Kayıtlardaki bütün kategori değerlerini grupla ve say (yazmaz)')
    kat.add_argument('--donustur',action='append',default=[],metavar='"ESKI=YENI"',help='ESKI değerini (harf duyarsız, baş/son boşluksuz) YENI katalog kategorisine (kod ya da görünen ad) çevir; (boş) yapmak için YENI yerine (boş). Birden çok kez verilebilir')
    kat.add_argument('--onizle',action='store_true',help='Yalnız kaç kaydın değişeceğini göster, hiçbir şey yazma')
    kat.add_argument('--kim',default='sunucu-cli',metavar='AD',help='İşlem Geçmişi\'ne yazılacak kullanıcı adı (varsayılan sunucu-cli)')
    rol=_alt(sub,'kullanici-rol','Hesabın rolünü değiştir (2.4.0): sahip, admin (süperadmin) ya da proje yetki metni. Hesabın açık oturumları kapanır. 2.5.6: --kategori / --kategori-temizle ile proje başına kategori kapsamı (rol verilmeden de kullanılabilir; kapsam değişikliği oturumu kapatmaz)')
    rol.add_argument('ad',help='Kullanıcı adı');rol.add_argument('rol',nargs='?',help="sahip | admin | 'OF:oku,kt;PA:oku' gibi yetki metni (yalnız kategori kapsamı değişecekse boş bırakın)")
    rol.add_argument('--kategori',action='append',default=[],metavar='PROJE=KAT1,KAT2',help='Proje kullanıcısı o projede yalnız bu kategorileri görür (katalog kodu ya da adı; manuel = katalog dışı yazımlar, bos = kategorisiz). Ör. --kategori OF=CVPS,DDS. Birden çok kez verilebilir; verilen projenin kapsamı tümüyle değişir')
    rol.add_argument('--kategori-temizle',action='append',default=[],metavar='PROJE',help='O projedeki kategori kapsamını kaldır (yeniden bütün kategoriler görünür); birden çok kez verilebilir')
    eri=_alt(sub,'erisim-izin','Erişim sınırı (IP izin listesi) acil durum aracı (2.4.0): göster, adres ekle ya da temizle')
    eri.add_argument('--goster',action='store_true',help='Panel ve API listelerini ve kaynağını göster (varsayılan)')
    eri.add_argument('--temizle',action='store_true',help='Listeyi boşalt: sınır kalkar (.env değeri de geçersiz olur)')
    eri.add_argument('--ekle',action='append',default=[],metavar='IP',help='Listeye adres ya da blok ekle (ör. 85.105.12.34 veya 85.105.12.0/24); birden çok kez verilebilir')
    eri.add_argument('--tur',choices=('panel','api','hepsi'),default=None,metavar='TUR',help='Hangi liste: panel, api ya da hepsi (varsayılan: --temizle için hepsi, --ekle için panel)')
    dur=_alt(sub,'durum','Sistem durumu (bot, son yedek, gece görsel işi, hatırlatma işi, disk, kuyruk) ve kayıt/dosya özeti. Çıkış kodu: kırmızı satır varsa 1')
    dur.add_argument('--json',action='store_true',help='Yalnız sistem durumu satırlarını JSON olarak yaz')
    dur.add_argument('--uyar',action='store_true',help='Kırmızı satırlar için sahip hesaplarına (2.5.0) günde bir "Sistem" bildirimi yaz (panelin 10 dakikalık işi de yapar)')
    _alt(sub,'veritabani-kur','Veritabanı dosyasını ve şemayı oluştur')
    ia=_alt(sub,'2fa-sifirla','Acil durum (2.4.1): hesabın iki adımlı doğrulamasını sıfırla (anahtar, kurtarma kodları, güvenilen cihazlar silinir; açık oturumlar kapanır). Telefonunu kaybeden sahip için de kullanılır (2.5.1: panelde süperadmin de sahip hesapları dışındakileri sıfırlar)')
    ia.add_argument('ad',help='Kullanıcı adı');ia.add_argument('--kim',default='sunucu-cli',metavar='AD',help="İşlem Geçmişi'ne yazılacak kullanıcı adı (varsayılan sunucu-cli)")
    iad=_alt(sub,'2fa-durum','İki adımlı doğrulama durumu (2.4.1): politika, güven süresi ve her hesabın durumu (açık / yok / zorunlu-bekliyor)')
    iad.add_argument('--json',action='store_true',help='JSON olarak yaz')
    iaz=_alt(sub,'2fa-zorunlu','Hesap başına iki adımlı doğrulama zorunluluğu (2.4.2): evet = zorunlu, hayir = zorunlu değil, politika = genel politikaya göre (IKI_ADIM_ZORUNLU)')
    iaz.add_argument('ad',help='Kullanıcı adı');iaz.add_argument('secim',choices=('evet','hayir','politika'),metavar='SECIM',help='evet | hayir | politika')
    ay=_alt(sub,'ayar','Çalışma ayarları (panelde Yönetim → Çalışma ayarları ile aynı): listele, değiştir, varsayılana döndür. Öncelik: veritabanı > .env > varsayılan')
    ay.add_argument('ad',nargs='?',metavar='AD',help='Ayar adı, ör. BEKLEYEN_OZET_SAAT')
    ay.add_argument('deger',nargs='?',metavar='DEGER',help='Yeni değer (boş değer için "")')
    ay.add_argument('--listele',action='store_true',help='Bütün değiştirilebilir ayarları, geçerli değeri ve nereden geldiğini (DB / .env / varsayılan) yaz')
    ay.add_argument('--sil',action='store_true',help='Veritabanındaki değeri sil (.env ya da varsayılan geçerli olur)')
    ay.add_argument('--kim',default='sunucu-cli',metavar='AD',help="İşlem Geçmişi'ne yazılacak kullanıcı adı (varsayılan sunucu-cli)")
    va=_alt(sub,'disa-aktar','Veri aktarımı (2.5.0): kayıt, yorum, proje, kategori ve kişileri (isteğe bağlı görsel ve SQL dökümüyle) tek ZIP paketine yaz; başka bir panele / veritabanına yüklemek için. Şifre, 2FA, API anahtarı, IP, ham Telegram verisi hiçbir zaman yazılmaz. Paket veri klasöründe disa/ altında; panelde Yönetim → Veri aktarımı listesinde de görünür')
    va.add_argument('--proje',action='append',default=[],metavar='KOD',help='Yalnız bu proje(ler); virgülle ya da birden çok kez (boş = hepsi)')
    va.add_argument('--durum',default='hepsi',choices=('hepsi','onayli','bekleyen','silinenler'),metavar='DURUM',help='hepsi (silinenler hariç; varsayılan) | onayli | bekleyen | silinenler (silinenler dahil hepsi)')
    va.add_argument('--baslangic',metavar='YYYY-AA-GG',help='Kanıt tarihi bu günden itibaren');va.add_argument('--bitis',metavar='YYYY-AA-GG',help='Kanıt tarihi bu güne kadar (gün dahil)')
    va.add_argument('--sonra','--since',dest='sonra',metavar='"YYYY-AA-GG SS:DD:ss"',help='Artımlı: yalnız bu andan sonra değişen kayıtlar (bütün yorumlarıyla; durum süzgeci uygulanmaz); silinenler silindi=1 ile gelir. Değer bir önceki paketin README_VERI.md dosyasında yazar')
    va.add_argument('--son-aktarimdan',action='store_true',help='--sonra değerini son eşitleme noktasından al (proje / tarih süzgeci olmadan, --durum hepsi ile alınmış son başarılı aktarım; süzgeçli paketler sayılmaz). --proje / --baslangic / --bitis ile birlikte kullanılamaz')
    va.add_argument('--gorseller',action='store_true',help='Sunucuda kopyası olan görselleri gorseller/<kayıt no>.<uzantı> olarak ekle (önce gyazo-onbellekle çalıştırmak bütün görselleri getirir)')
    va.add_argument('--sql',choices=('sqlite','mysql','postgresql'),metavar='DIL',help='SQL dökümü ekle: sqlite | mysql | postgresql (iki kez yüklemek güvenli)')
    va.add_argument('--cikti',metavar='DIZIN',help='Biten paketi ayrıca bu klasöre kopyala (asıl paket veri klasöründe kalır)')
    va.add_argument('--tahmin',action='store_true',help='Paket oluşturma; yalnız kaç kayıt/görsel ve yaklaşık boyutu yaz')
    va.add_argument('--json',action='store_true',help='Sonucu JSON olarak yaz')
    va.add_argument('--kim',default='sunucu-cli',metavar='AD',help="İşlem Geçmişi'ne yazılacak ad (varsayılan sunucu-cli). Panel hesabı verilirse o hesap sahip olmalı")
    # 2.6.0-Q: Gyazo öncelikli kanıt
    gy=_alt(sub,'gyazo-yukle','Gyazo bekleyen kayıtlar için yükleme işi aç (2.6.0). Yüklemeyi web/bot işçisi yapar; dakika sınırına (GYAZO_YUKLEME_DAKIKA) uyar. Anahtar yoksa çıkış kodu 2. Çıktı: GYAZO_YUKLE_TAMAM | GYAZO_YUKLE_DEVAM: kalan N | GYAZO_YUKLE_YARIM: neden')
    gy.add_argument('--bekleyenler',action='store_true',required=True,help='Gyazo bekleyen kayıtlar (zorunlu)')
    gy.add_argument('--en-cok',dest='en_cok',type=int,default=0,metavar='N',help='Bu çalıştırmada en çok N kayıt')
    gy.add_argument('--kayit',type=int,metavar='ID',help='Yalnız bu kayıt')
    gy.add_argument('--tarih-den',dest='tarih_den',metavar='YYYY-AA-GG',help='Bu tarihten beri eklenmiş, yalnız sunucuda duran eski Telegram kayıtlarını da yükle (eskiler kendiliğinden yüklenmez)')
    gy.add_argument('--kuru',action='store_true',help='Hiçbir şey yazma; yalnız kaç kayıt yükleneceğini yaz')
    gd=_alt(sub,'gyazo-durum-doldur','Eski kayıtlarda yalnız boş (NULL) Gyazo durumunu doldur (2.6.0): Gyazo bağlantısı + sunucuda görsel → tamam; bağlantısız yerel görsel → yok')
    gd.add_argument('--kuru',action='store_true',help='Hiçbir şey yazma; yalnız sayıları yaz')
    args=parser.parse_args()
    if args.command=='sifre-sifirla' and args.uret:
        _sifre_sifirla_uret(args);return
    if args.command in ('admin-ekle','sifre-sifirla'):
        env=getattr(args,'password_env',None)
        if env and not os.getenv(env,''): raise SystemExit('Ortam değişkeni boş: '+env)
        if env: password=os.getenv(env,'')
        else:
            if not sys.stdin.isatty(): raise SystemExit('Parola sorulamıyor (terminal yok). Parolayı ortam değişkeniyle verin: KANIT_PW=... python -m app.cli '+args.command+' '+args.ad+' --password-env KANIT_PW')
            try:
                password=getpass.getpass('En az 8 karakter parola: ')
                if password!=getpass.getpass('Parola tekrar: '): raise SystemExit('Parolalar aynı değil.')
            except (EOFError,KeyboardInterrupt): raise SystemExit('\nParola girişi iptal edildi.')
        try:
            if args.command=='admin-ekle':
                # admin-ekle ile verilen parola sunucu operatörüne aittir; kalıcıdır.
                kullanicilar.ekle(AYAR,args.ad,'sahip' if args.sahip else args.yetki,password,olusturan='sunucu-cli',
                                  iki_adim_zorunlu={'evet':1,'hayir':0,'politika':None}[args.iki_adim])  # 2.5.1: varsayılan zorunlu
                kullanicilar.guncelle(AYAR,args.ad,sifre_degistir=0)
            else:
                # 2.6.0 (R): elle verilen parolaya da panelin parola kuralı uygulanır (kullanıcı adı, yaygın parola, uzunluk).
                hata=kullanicilar.parola_politikasi(args.ad,password)
                if hata: raise ValueError(hata)
                kullanicilar.guncelle(AYAR,args.ad,sifre=password,sifre_degistir=0 if args.kalici else 1,aktif=1,islem_yapan='sunucu-cli')
                _sifre_belirle_denetimi(args.ad,'elle',0 if args.kalici else 1)
        except ValueError as e: raise SystemExit('Hata: '+str(e))
        print('Panel hesabı hazır:',args.ad,'(parola kalıcı)' if args.kalici or args.command=='admin-ekle' else '(ilk girişte parola değiştirilecek)');return
    if args.command=='kullanici-rol':
        if not args.rol and not args.kategori and not args.kategori_temizle:
            raise SystemExit('Hata: rol ya da --kategori / --kategori-temizle verin.')
        try:
            u=kullanicilar.bul(AYAR,args.ad)
            if not u: raise ValueError('Kullanıcı bulunamadı: '+args.ad)
            if args.rol and (args.kategori or args.kategori_temizle):
                # Önce yeni role göre kapsamı doğrula: kapsam reddedilirse rol de yazılmasın (tek sonuç: ya ikisi ya hiçbiri).
                _kategori_kapsami_cli(u['kullanici_adi'],args.kategori,args.kategori_temizle,yetki_metni=args.rol,yaz=False)
            if args.rol:
                u=kullanicilar.guncelle(AYAR,args.ad,islem_yapan='sunucu-cli',yetki=args.rol)
            if args.kategori or args.kategori_temizle:
                kapsam=_kategori_kapsami_cli(u['kullanici_adi'],args.kategori,args.kategori_temizle)
        except ValueError as e: raise SystemExit('Hata: '+str(e))
        from . import yetki
        if args.rol:
            print('Rol güncellendi:',u['kullanici_adi'],'→',yetki.ozet(u['yetki']),'(hesabın açık oturumları kapandı)')
        if args.kategori or args.kategori_temizle:
            print(u['kullanici_adi']+':',kullanicilar.kapsam_aciklamasi(kapsam))
        return
    c=db.baglan(AYAR['DB'])
    try:
        if args.command=='erisim-izin': _erisim_izin(c,args)
        elif args.command=='ice-aktar':
            from . import ice_aktar,gorsel
            report=ice_aktar.calistir(AYAR,c,AYAR['ONBELLEK'],gorsel.GorselCozucu(AYAR,AYAR['ONBELLEK']),kaynak=args.kaynak)
            print(json.dumps(report,ensure_ascii=False,indent=2))
            if report.get('hata'): raise SystemExit(1)
        elif args.command=='gyazo-onbellekle' and (args.tekrar_tara or args.sil):
            _gyazo_tekrar_tara(c,args)  # 2.6.0-P
        elif args.command=='gyazo-onbellekle':
            from . import gorsel
            def ilerleme(i,n,s): print(f"{i}/{n} · indirilen {s['indirilen']} · zaten var {s['zaten_var']} · açılamayan {s['acilamayan']}",flush=True)
            def log(metin): print(metin,flush=True)
            bitis=None
            if args.pencere:
                try: icinde,bitis,aciklama=gorsel.gyazo_pencere(args.pencere,args.saat_dilimi)
                except ValueError as e: raise SystemExit('Hata: '+str(e))
                if not icinde:
                    print('GYAZO_ONBELLEK_PENCERE_DISI: '+aciklama+' ('+args.saat_dilimi+'); hiçbir şey yapılmadı.');return
                print('Pencere: '+aciklama+'; bitiş '+bitis.strftime('%H:%M')+' ('+args.saat_dilimi+')',flush=True)
            ayrintili=args.ayrintili or (0<args.en_cok<=100)
            from . import ayarlar as calisma_ayarlari
            etkin=calisma_ayarlari.birlesik(AYAR,c)  # 2.4.0: panelden değiştirilen GYAZO_PROXY / DIS_GORSEL_PROXY bu çalıştırmada geçerli
            try:
                r=gorsel.gyazo_toplu_indir(c,gorsel.GorselCozucu(etkin,AYAR['ONBELLEK']),etkin,en_cok=args.en_cok,yeni_en_cok=args.yeni_en_cok,bitis=bitis,
                                           bekleme_sn=args.bekleme,rapor_yolu=args.rapor,ilerleme=ilerleme,log=log if ayrintili else (lambda m: print(m,flush=True) if ('bekleniyor' in m or 'ulaşılamıyor' in m or 'sınırı' in m or 'Bitiş' in m or 'Gyazo erişimi:' in m or 'taranıyor' in m or 'muhtemelen' in m or 'bir kez daha denenmeden' in m or 'ulaşılamadı; kalan' in m) else None),
                                           on_kontrol=not args.on_kontrol_atla)
            except ValueError as e: raise SystemExit('Hata: '+str(e))
            print(json.dumps(r,ensure_ascii=False,indent=2))
            turler=r.get('turler') or {}
            if turler:
                print('Türler: '+' · '.join(f"{ad} {t.get('baglanti',0)} bağlantı (indirilen {t.get('indirilen',0)}, zaten var {t.get('zaten_var',0)}, açılamayan {t.get('acilamayan',0)}"+(f", tanınmayan {t['taninmayan']}" if t.get('taninmayan') else '')+')' for ad,t in (('Gyazo',turler.get('gyazo',{})),('Snappark',turler.get('snappark',{})),('Teamzone',turler.get('teamzone',{})))),flush=True)
            if r.get('ariza'):
                denenmedi=r.get('ariza_denenmedi') or {}
                parcalar=[]
                for servis in r['ariza']:
                    d=int(denenmedi.get(servis,0) or 0);acil=max(0,int((turler.get(str(servis).lower()) or {}).get('acilamayan',0) or 0)-d)
                    parcalar.append(f"{servis} yanıt vermiyor (muhtemelen {servis} arızası); {acil} bağlantı açılamadı"+(f", {d} bağlantı denenmedi" if d else ''))
                print('ARIZA: '+' · '.join(parcalar)+'. Sonraki çalıştırmada (gece planı kuruluysa kendiliğinden) yeniden denenir.',flush=True)
            neden=r.get('bitis_nedeni','tamam')
            if neden=='tamam': print('GYAZO_ONBELLEK_TAMAM')
            elif neden in ('sinir','sure'): print(f"GYAZO_ONBELLEK_DEVAM: kalan {r.get('kalan',0)} bağlantı sonraki çalıştırmada sürer.")
            elif neden=='erisim': print('GYAZO_ONBELLEK_YARIM: '+str(r.get('durduruldu') or ''));raise SystemExit(1)
            else: print('GYAZO_ONBELLEK_YARIM: '+str(r.get('durduruldu') or ''))
        elif args.command=='arsiv-tara':
            from . import gorsel
            print(json.dumps(gorsel.arsiv_tara(AYAR,c,gorsel.GorselCozucu(AYAR,AYAR['ONBELLEK'])),ensure_ascii=False,indent=2))
        elif args.command=='yedekle':
            target=Path(args.hedef).resolve()/datetime.now().strftime('%Y%m%d-%H%M%S-%f');target.mkdir(parents=True,exist_ok=False)
            dest=sqlite3.connect(target/'panel.db');c.backup(dest);dest.close()
            if args.gorseller:
                for name,key in [('gorseller','GORSEL_KLASOR'),('telegram_gorseller','ARSIV_KLASOR')]:
                    source=Path(AYAR[key]).resolve()
                    if target.is_relative_to(source): raise SystemExit('Yedek hedefi görsel klasörü içinde olamaz.')
                    if source.exists(): shutil.copytree(source,target/name)
            (target/'YEDEK_NOTU.txt').write_text('Veritabanı SQLite backup API ile alınmıştır. Dosya yollarını koruyarak geri yükleyin. Tam medya tutarlılığı için bot+web kapalıyken --gorseller ile alın. .env/anahtarlar ayrıca özel olarak yedeklenmelidir.\n')
            print('Yedek oluşturuldu:',target)
        elif args.command=='durum':
            _durum(c,args)
            print('Kayıt:',c.execute('SELECT COUNT(*) FROM kayitlar').fetchone()[0]);print('DB:',AYAR['DB'])
            print('Görseller:',AYAR['GORSEL_KLASOR']);print('Arşiv:',AYAR['ARSIV_KLASOR'])
            print('Gelen kutusu:',[dict(r) for r in c.execute('SELECT bot_id,durum,COUNT(*) adet FROM tg_gelen GROUP BY bot_id,durum')])
            try:
                from . import gorsel
                d=gorsel.onbellek_durumu(AYAR)
                print('Görsel önbelleği:',f"{d.get('toplam_mb',0)} MB toplam;"," ".join(f"{ad}: {v.get('dosya',0)} dosya / {v.get('mb',0)} MB (sınır {v.get('sinir_mb',0) or 'yok'} MB)" for ad,v in d.items() if isinstance(v,dict) and 'dosya' in v))
            except Exception as hata:
                print('Görsel önbelleği: okunamadı:',hata)
            if any(r['renk']=='kirmizi' for r in args._satirlar): raise SystemExit(1)
        elif args.command=='hatirlatma-uret':
            from . import hatirlatma
            bugun=None
            if args.tarih:
                try: bugun=datetime.strptime(args.tarih,'%Y-%m-%d').date()
                except ValueError: raise SystemExit('Hata: tarih YYYY-AA-GG biçiminde olmalı.')
                if bugun>datetime.now().date(): raise SystemExit('Hata: --tarih bugünden ileri olamaz; ileri tarihli hatırlatma gerçek günleri susturur.')
            rapor=hatirlatma.uret(c,AYAR,bugun=bugun,gun_sonu_zorla=args.gun_sonu_zorla,bekleyen_ozet_zorla=args.bekleyen_ozet_zorla)
            print(json.dumps(rapor,ensure_ascii=False,indent=2))
            # Kısa Türkçe özet stderr'e: stdout saf JSON kalır (betikler okuyabilsin).
            print(hatirlatma.rapor_metni(rapor),file=sys.stderr)
        elif args.command=='kategori-temizle': _kategori_temizle(c,args)
        elif args.command=='ayar': _ayar(c,args)
        elif args.command in ('gyazo-yukle','gyazo-durum-doldur'): _gyazo_q(c,args)  # 2.6.0-Q
        elif args.command=='veritabani-kur': print('Veritabanı hazır:',AYAR['DB'])
        elif args.command=='2fa-sifirla': _iki_adim_sifirla(c,args)
        elif args.command=='2fa-durum': _iki_adim_durum(c,args)
        elif args.command=='2fa-zorunlu': _iki_adim_zorunlu(c,args)
        elif args.command=='disa-aktar': _disa_aktar(c,args)
    finally:c.close()

def disa_aktar_kapisi(c,kim):
    """2.5.0 (E): veri aktarımı yalnız sahibin işidir. Sunucu komutu (kabuk erişimi = sahip) varsayılan 'sunucu-cli' adıyla çalışır;
    --kim bir panel hesabı adıysa o hesap etkin sahip olmalı (süperadmin adına aktarım yapılamaz). Hata: ValueError."""
    from . import yetki
    kim=str(kim or '').strip() or 'sunucu-cli'
    u=c.execute('SELECT yetki,aktif FROM panel_kullanicilari WHERE kullanici_adi=?',(kim.lower(),)).fetchone()
    if u is not None and (not u['aktif'] or not yetki.sahip_mi(u['yetki'])):
        raise ValueError("veri aktarımı yalnız sahibe açık; '%s' hesabı sahip değil. --kim vermeyin ya da bir sahip hesabının adını verin." % kim)
    return kim

def _disa_aktar(c,args):
    """stdout: paket yolu + tek satır yükleme ipucu (ya da --json). Hata: 'Hata: …' ve çıkış kodu 1."""
    from . import veri_aktarimi as va, gorsel
    from . import ayarlar as calisma_ayarlari
    try:
        kim=disa_aktar_kapisi(c,args.kim)
        sonra=args.sonra
        if args.son_aktarimdan:
            if sonra: raise ValueError('--sonra ile --son-aktarimdan birlikte kullanılamaz.')
            # Eşitleme çalıştırması süzgeçsiz olmalı: süzgeçli çalıştırma eşitleme noktası olamaz (süzgeç dışında değişen kayıtlar kaybolurdu).
            on=va.suzgec_coz(dict(projeler=args.proje,baslangic=args.baslangic,bitis=args.bitis))
            if on['projeler'] or on['baslangic'] or on['bitis']:
                raise ValueError('--son-aktarimdan, --proje / --baslangic / --bitis ile birlikte kullanılamaz: süzgeçli bir çalıştırma '
                                 'eşitleme noktası olamaz (süzgecin dışında kalıp bu arada değişen kayıtlar hedefe hiç gitmezdi). '
                                 'Eşitleme için süzgeçsiz çalıştırın; tek seferlik süzgeçli paket gerekiyorsa --son-aktarimdan olmadan alın.')
            r=va.son_esitleme_noktasi(c)
            if not r: raise ValueError('Henüz eşitleme noktası yok: --son-aktarimdan yalnız süzgeçsiz (proje / tarih süzgeci olmadan, '
                                       '--durum hepsi ile) alınmış son başarılı aktarımın değerini kullanır; süzgeçli paketler sayılmaz. '
                                       'Önce bir kez tam aktarım alın: disa-aktar --durum hepsi (--son-aktarimdan olmadan).')
            sonra=r['imlec']
        f=va.suzgec_coz(dict(projeler=args.proje,durum=args.durum,baslangic=args.baslangic,bitis=args.bitis,sonra=sonra,gorseller=args.gorseller,sql=args.sql))
        if args.cikti:
            cikti=Path(args.cikti).expanduser().resolve()
            if not cikti.is_dir(): raise ValueError('--cikti klasörü yok: '+str(cikti))
    except ValueError as e: raise SystemExit('Hata: '+str(e))
    cozucu=gorsel.GorselCozucu(calisma_ayarlari.birlesik(AYAR,c),AYAR['ONBELLEK']) if f['gorseller'] else None
    if args.tahmin:
        t=va.tahmin(c,f,cozucu)
        if args.json: print(json.dumps(dict(t,suzgec=f),ensure_ascii=False,indent=2))
        else: print('Tahmin: '+t['metin']+' · '+va.suzgec_metni(f))
        return
    import re
    m=re.search(r"^SURUM = '([^']+)'",(ROOT/'app'/'panel.py').read_text(encoding='utf-8'),re.M)
    try:
        is_id=va.is_baslat(c,f,kim,'cli')
        print('Aktarım başladı (no %d): %s' % (is_id,va.suzgec_metni(f)),file=sys.stderr,flush=True)
        def ilerleme(metin): print('  '+metin,file=sys.stderr,flush=True)
        sonuc=va.is_calistir(AYAR,is_id,f,kim,cozucu=cozucu,surum=m.group(1) if m else None,ilerleme_cb=ilerleme)
    except va.AktarimHatasi as e: raise SystemExit('Hata: '+str(e))
    kopya=None
    if args.cikti:
        kopya=cikti/sonuc['dosya'];shutil.copy2(sonuc['yol'],kopya);os.chmod(kopya,0o600)
    if args.json:
        print(json.dumps(dict(sonuc,kopya=str(kopya) if kopya else None,is_id=is_id,suzgec=f),ensure_ascii=False,indent=2));return
    print(str(kopya or sonuc['yol']))
    sonraki=sonuc['imlec']['sonraki_sonra']
    print('VERI_AKTARIMI_TAMAM: %d kayıt, %d yorum%s, %s MB · %s' % (
        sonuc['kayit'],sonuc['yorum'],(', %d görsel (%d eksik)' % (sonuc['gorsel'],sonuc['eksik_gorsel'])) if f['gorseller'] else '',
        va._mb(sonuc['boyut']),('sonraki artımlı aktarım: --sonra "%s"' % sonraki) if sonraki else
        'süzgeçli paket: eşitleme noktası değil (sonraki artımlı aktarım bu paketin zamanını kullanmaz)'))
    ipucu={'mysql':'unzip PAKET.zip && mysql --default-character-set=utf8mb4 -u KULLANICI -p VERITABANI < veritabani-mysql.sql',
           'postgresql':'unzip PAKET.zip && psql -d VERITABANI -v ON_ERROR_STOP=1 -f veritabani-postgresql.sql',
           'sqlite':'unzip PAKET.zip && sqlite3 hedef.db < veritabani-sqlite.sql'}.get(f['sql'],'unzip PAKET.zip; kayitlar.csv Excel ile açılır (alanlar README_VERI.md içinde)')
    print('Yükleme: '+ipucu.replace('PAKET.zip',sonuc['dosya']))

def _iki_adim_sifirla(c,args):
    from . import iki_adim
    ad=str(args.ad or '').strip().lower()
    try:
        onceki,cihaz=iki_adim.sifirla(c,ad,args.kim)
    except ValueError as e: raise SystemExit('Hata: '+str(e))
    if onceki: print('İki adımlı doğrulama sıfırlandı:',ad,'(%d güvenilen cihaz kaldırıldı; açık oturumlar kapandı). Hesap ayarı ya da politika zorunlu kılıyorsa bir sonraki girişte yeniden kurar.' % cihaz)
    else: print('Bu hesapta iki adımlı doğrulama zaten kapalıydı:',ad,'(kalan kayıtlar temizlendi; açık oturumlar kapandı).')

def _iki_adim_durum(c,args):
    from . import iki_adim
    pol=iki_adim.politika(c);gun=iki_adim.guven_gun(c)
    satirlar=[]
    for r in c.execute('SELECT * FROM panel_kullanicilari ORDER BY kullanici_adi'):
        u=dict(r)
        satirlar.append(dict(kullanici=u['kullanici_adi'],aktif=bool(u['aktif']),durum=iki_adim.durum_etiketi(u,pol),
                             kurulum=u.get('iki_adim_tarih'),kalan_kurtarma=iki_adim.kalan_kurtarma(c,u['kullanici_adi']) if iki_adim.acik_mi(u) else 0,
                             guvenilen_cihaz=len(iki_adim.cihazlar(c,u['kullanici_adi'])),
                             hesap_ayari=iki_adim.HESAP_AYAR_ADLARI[iki_adim.hesap_ayari(u)],hesap_ayari_kod=iki_adim.hesap_ayari(u)))
    if args.json:
        print(json.dumps(dict(politika=pol,guven_gun=gun,hesaplar=satirlar),ensure_ascii=False,indent=2));return
    print('Politika (IKI_ADIM_ZORUNLU):',{'kapali':'kapalı (isteğe bağlı)','yonetici':'yöneticilere zorunlu','hepsi':'herkese zorunlu'}[pol])
    print('Güvenilen cihaz süresi (IKI_ADIM_GUVEN_GUN):',('%d gün' % gun) if gun else 'kapalı')
    adlar={'acik':'açık','yok':'yok','zorunlu_bekliyor':'zorunlu-bekliyor'}
    print('  %-24s %-17s %-16s' % ('KULLANICI','DURUM','HESAP AYARI'))
    for s in satirlar:
        ek=(' · kurtarma %d · cihaz %d · kurulum %s' % (s['kalan_kurtarma'],s['guvenilen_cihaz'],s['kurulum'] or '-')) if s['durum']=='acik' else ''
        print('  %-24s %-17s %-16s%s%s' % (s['kullanici'],adlar[s['durum']],s['hesap_ayari'],'' if s['aktif'] else ' (pasif)',ek))
    print('Hesap ayarı politikadan önce gelir; değiştirmek için: python -m app.cli 2fa-zorunlu <kullanıcı> evet|hayir|politika')

def _iki_adim_zorunlu(c,args):
    """2.4.2: hesap başına zorunluluk; İşlem Geçmişi'ne 'sunucu-cli' olarak yazılır. Açık oturum düşmez."""
    from . import iki_adim, kullanicilar
    ad=str(args.ad or '').strip().lower()
    deger={'evet':1,'hayir':0,'politika':None}[args.secim]
    try:
        u=kullanicilar.guncelle(AYAR,ad,islem_yapan='sunucu-cli',iki_adim_zorunlu=deger)
    except ValueError as e: raise SystemExit('Hata: '+str(e))
    etkin='zorunlu' if iki_adim.zorunlu_mu(u,conn=c) else 'zorunlu değil'
    print('2FA zorunluluğu kaydedildi:',ad,'→',iki_adim.HESAP_AYAR_ADLARI[iki_adim.hesap_ayari(u)],
          '(şu an etkin: %s%s)' % (etkin,'; kurulu' if iki_adim.acik_mi(u) else ''))

def _erisim_izin(c,args):
    """stdout: okunur durum. Kendini panelden dışarıda bırakan sahip için: sunucuda (SSH) liste gösterilir, adres eklenir ya da temizlenir."""
    from . import erisim
    if args.temizle and args.ekle: raise SystemExit('Hata: --temizle ile --ekle birlikte kullanılamaz.')
    try:
        if args.temizle:
            for tur in (('panel','api') if (args.tur or 'hepsi')=='hepsi' else (args.tur,)):
                erisim.ayar_yaz(c,tur,'','sunucu-cli',aciklama=erisim.TURLER[tur][2]+' erişim listesi sunucudan temizlendi (erisim-izin --temizle)')
                print('TEMIZLENDI:',erisim.TURLER[tur][2],'listesi boş; sınır yok.')
        elif args.ekle:
            tur=args.tur or 'panel'
            if tur=='hepsi': raise SystemExit('Hata: --ekle için --tur panel ya da --tur api seçin.')
            mevcut=erisim.ayar_oku(c,tur)
            yeni=erisim.ayar_yaz(c,tur,mevcut['metin']+'\n'+'\n'.join(args.ekle),'sunucu-cli',aciklama=erisim.TURLER[tur][2]+' erişim listesine sunucudan adres eklendi (erisim-izin --ekle)')
            print('EKLENDI:',erisim.TURLER[tur][2],'listesi:',yeni.replace('\n',', '))
    except ValueError as e: raise SystemExit('Hata: '+str(e))
    kaynak={'veritabani':'panelden/komuttan kaydedildi','ortam':'.env (IZINLI_IPLER / API_IZINLI_IPLER)','yok':'sınır yok'}
    for tur in ('panel','api'):
        d=erisim.ayar_oku(c,tur)
        print('%s listesi (%s): %s' % (erisim.TURLER[tur][2],kaynak.get(d['kaynak'],d['kaynak']),', '.join(erisim.ag_metni(a) for a in d['aglar']) if d['aglar'] else '— (her adres)'))
        if d['hata']: print('  UYARI:',d['hata'])
    print('Sunucunun kendisinden doğrudan gelen istekler', 'muaf (ERISIM_LOOPBACK_SERBEST=1).' if erisim.dongu_serbest() else 'muaf DEĞİL (ERISIM_LOOPBACK_SERBEST=0); /saglik yine açık.')
    if str(AYAR.get('TRUST_PROXY','0')).lower() not in ('1','true'):
        print('UYARI: TRUST_PROXY=1 değil. Nginx arkasında panel herkesi 127.0.0.1 görür ve liste doluysa herkesi engeller.')

def _durum(c,args):
    """2.4.0: sistem durumu satırları (panelin ana sayfa kartıyla aynı). --json: yalnız JSON yazar ve çıkar."""
    import re
    from . import durum
    m=re.search(r"^SURUM = '([^']+)'",(ROOT/'app'/'panel.py').read_text(encoding='utf-8'),re.M)  # panel içe aktarılmaz (Flask açılmasın)
    satirlar=durum.satirlar(c,AYAR,m.group(1) if m else '?',komut_satiri=True);args._satirlar=satirlar
    if getattr(args,'uyar',False):
        n=durum.uyari_uret(c,satirlar);print('Sistem bildirimi: %d yeni satır.' % n,file=sys.stderr)
    if getattr(args,'json',False):
        print(json.dumps(dict(satirlar=satirlar,ozet=durum.ozet(satirlar)),ensure_ascii=False,indent=2))
        raise SystemExit(1 if any(r['renk']=='kirmizi' for r in satirlar) else 0)
    isaret={'yesil':'[ YEŞİL ]','sari':'[ SARI  ]','kirmizi':'[KIRMIZI]','gri':'[  GRİ  ]'}
    print('Sistem durumu: '+durum.ozet(satirlar)['metin'])
    for r in satirlar:
        print('  %s %-18s %s' % (isaret[r['renk']],r['ad'],r['deger']))
        if r['renk']!='yesil': print('             %s' % r['aciklama'])
        if r['komut'] and r['renk'] in ('kirmizi','sari'): print('             Komut: %s' % r['komut'])

def _ayar(c,args):
    """2.4.0: python -m app.cli ayar --listele | ayar AD DEGER | ayar AD --sil. Hata: 'Hata: …' ve çıkış kodu 1."""
    from . import ayarlar as ca
    if args.listele or not args.ad:
        satirlar=ca.tablo(c)
        for grup in ca.GRUPLAR:
            print('== '+grup)
            for s in satirlar:
                if s['grup']!=grup: continue
                print('  %-24s %-22s [%s]  %s' % (s['ad'],str(ca.gosterim(s))[:22],s['kaynak'],s['etiket']))
                if s['ortam_uyari']: print('  %-24s UYARI: %s' % ('',s['ortam_uyari']))
        print("Değiştir: python -m app.cli ayar AD DEGER · varsayılana dön: python -m app.cli ayar AD --sil",file=sys.stderr)
        return
    ad=args.ad.strip().upper()
    try:
        if args.sil:
            if args.deger is not None: raise ValueError('--sil ile değer verilmez.')
            print(('%s veritabanından silindi; geçerli: .env ya da varsayılan.' if ca.sil(c,ad,args.kim) else '%s zaten veritabanında yoktu.') % ad)
            return
        if args.deger is None: raise ValueError('Değer verin: python -m app.cli ayar %s DEGER (varsayılana dönmek için --sil)' % ad)
        yeni=ca.yaz(c,ad,args.deger,args.kim)
        print('%s = %s (veritabanı; yeniden başlatma gerekmez)' % (ad,yeni if yeni!='' else '(boş)'))
    except ValueError as e: raise SystemExit('Hata: '+str(e))

def _kategori_temizle(c,args):
    """stdout: JSON (betikler okuyabilsin); stderr: kısa Türkçe özet/tablo. Hata: 'Hata: …' ve çıkış kodu 1."""
    from . import kategori_temizlik as kt
    if not args.listele and not args.donustur: raise SystemExit("Hata: --listele ya da en az bir --donustur \"ESKI=YENI\" verin ('--help' ile kullanım bilgisi)")
    if args.listele and args.donustur: raise SystemExit('Hata: --listele ile --donustur birlikte kullanılamaz.')
    if args.listele:
        gruplar=kt.gruplar(c)
        print(json.dumps(dict(gruplar=gruplar,hedefler=kt.hedefler(c)),ensure_ascii=False,indent=2))
        print(kt.tablo_metni(gruplar),file=sys.stderr)
        print('%d farklı değer, %d kayıt. Etkin katalog kategorileri: %s' % (len(gruplar),sum(g['hepsi'] for g in gruplar),', '.join(h['label'] for h in kt.hedefler(c)) or '—'),file=sys.stderr)
        return
    ciftler=[]
    for d in args.donustur:
        if '=' not in d: raise SystemExit('Hata: --donustur "ESKI=YENI" biçiminde olmalı: '+d)
        eski,yeni=d.rsplit('=',1)
        if not eski.strip(): raise SystemExit('Hata: eski değer boş ('+d+'). Boş kategorideki kayıtları dönüştürmek için ESKI yerine (boş) yazın.')
        if not yeni.strip(): raise SystemExit('Hata: hedef boş ('+d+'). Kategoriyi boşaltmak için YENI yerine (boş) yazın.')
        ciftler.append((eski,yeni.strip()))
    try:
        donusum=kt.donusum_coz(ciftler)
        sonuc=kt.plan(c,donusum) if args.onizle else kt.uygula(c,donusum,args.kim)
    except ValueError as e: raise SystemExit('Hata: '+str(e))
    print(json.dumps(dict(kt.disa(sonuc),onizleme=bool(args.onizle)),ensure_ascii=False,indent=2))
    for k in sonuc['kalemler']:
        print('  %s → %s: %d kayıt %s (%d silinmiş)' % (k['gorunen'] or kt.BOS_AD,k['hedef_gorunen'],k['degisecek'],'değişecek' if args.onizle else 'değişti',k['degisecek_silinen']),file=sys.stderr)
    if args.onizle: print('ÖNİZLEME: toplam %d kayıt değişecek; hiçbir şey yazılmadı. Uygulamak için aynı komutu --onizle olmadan çalıştırın.' % sonuc['toplam_degisecek'],file=sys.stderr)
    else: print('UYGULANDI: %d kayıt güncellendi; İşlem Geçmişi\'ne %d satır yazıldı.' % (sonuc['uygulanan'],sum(1 for k in sonuc['kalemler'] if k['degisecek'])),file=sys.stderr)

def _gyazo_q(c,args):
    """2.6.0-Q: gyazo-yukle --bekleyenler ve gyazo-durum-doldur. Anahtar değeri hiçbir zaman yazılmaz."""
    from . import gorsel,gyazo_oncelik as go
    cozucu=gorsel.GorselCozucu(AYAR,AYAR['ONBELLEK'])
    if args.command=='gyazo-durum-doldur':
        s=go.durum_doldur(c,cozucu,kuru=args.kuru)
        print(('ÖNİZLEME: ' if args.kuru else '')+'tamam %d · yok %d · boş kalan %d' % (s['tamam'],s['yok'],s['bos']))
        return
    if not go.anahtar_var():
        print('Hata: GYAZO_TOKEN kurulu değil. Önce: cd /opt/kanit-paneli && sudo .venv/bin/python deploy/configure-gyazo.py',file=sys.stderr)
        raise SystemExit(2)
    if args.tarih_den:
        try: datetime.strptime(args.tarih_den,'%Y-%m-%d')
        except ValueError: raise SystemExit('Hata: --tarih-den YYYY-AA-GG biçiminde olmalı.')
    try:
        s=go.bekleyenleri_yukle(c,cozucu,en_cok=args.en_cok,kayit=args.kayit,tarih_den=args.tarih_den,kuru=args.kuru)
    except Exception as hata:
        print('GYAZO_YUKLE_YARIM: '+type(hata).__name__);raise SystemExit(1)
    if args.kuru:
        print('ÖNİZLEME: %d kayıt Gyazo\'ya yüklenecek; hiçbir şey yazılmadı.' % s['aday']);return
    print('%d yükleme işi açıldı (dakikada en çok %d).' % (s['acilan'],go.ayar_tam('GYAZO_YUKLEME_DAKIKA',20,1,60,c)))
    print('GYAZO_YUKLE_TAMAM' if not s['kalan'] else 'GYAZO_YUKLE_DEVAM: kalan %d (bir dakika sonra aynı komutu yeniden çalıştırın; web işçisi de dakikada bir kendiliğinden açar)' % s['kalan'])

if __name__=='__main__':main()
