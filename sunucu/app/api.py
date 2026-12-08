"""2.3.2 — Dış sistemler için salt okunur JSON API (/api/v1/*).

Kimlik: yalnız ``Authorization: Bearer kp_…``; oturum çerezi kimlik sayılmaz, CSRF uygulanmaz (çerez yok → CSRF riski yok).
Kapsam: anahtarın proje listesi; ``yalniz_onayli`` ise yalnız ``kt=1 AND silindi=0``; aksi hâlde silinmişler yine hariç.
SQL ucu: ayrı ``mode=ro`` bağlantı + ``set_authorizer`` (yalnız SELECT/READ/FUNCTION); okunabilen tek şey kapsamla süzülmüş
TEMP görünümlerdir. Görünümlerin iç adı her istekte rastgele üretilir; böylece kullanıcının yazdığı aynı adlı bir CTE
(``WITH kayitlar AS (SELECT * FROM main.kayitlar)``) authorizer'ın 5. argümanını taklit edip ana tabloya ulaşamaz."""
import math
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, current_app, g, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from . import api_anahtarlari as aa
from . import db, erisim

bp = Blueprint('api', __name__, url_prefix='/api/v1')

EN_BUYUK_GOVDE = 64 * 1024
SQL_SURE_SN = 5.0
SQL_EN_COK_SATIR = 1000
SQL_EN_COK_BAYT = 8 * 1024 * 1024    # 2.3.2-inc: yanıttaki toplam değer boyutu üst sınırı (bellek tüketme DoS'una karşı)
SQL_DEGER_EN_UZUN = 64 * 1024        # tek değer (metin/blob) üst sınırı: SQLITE_LIMIT_LENGTH
SQL_ESZAMANLI_VARSAYILAN = 2         # süreç genelinde aynı anda çalışan sorgu (waitress threads=8'in altında)
SQL_ESZAMANLI_EN_COK = 6
SQL_RETRY_AFTER = 2
SQL_EN_UZUN = 20000
SQL_EN_COK_PARAMETRE = 100
YETKISIZ_IP_SINIRI = 30  # dakikada IP başına geçersiz anahtar denemesi; aşan istekler günlüğe yazılmadan 429 alır
HIZ = aa.HizSiniri()
YETKISIZ_HIZ = aa.HizSiniri()

KAYIT_ALANLARI = ('id', 'proje', 'kategori', 'personel', 'uye_id', 'ana_uye_id', 'lead_id', 'tip', 'tarih', 'kt', 'kt_kim', 'kt_zaman',
                  'ekleyen_id', 'ekleyen_ad', 'link', 'link_turu', 'aciklama', 'kaynak',  # 2.3.6: kaynak (telegram / panel / legacy_excel)
                  'guncelleme', 'surum',  # 2.5.0 (E): son değişiklik zamanı ve düzenleme sayacı (eşitleme için)
                  'red', 'red_kim', 'red_zaman', 'red_neden')  # 2.6.3: reddedildi / reddeden / red_zamani / red_nedeni olarak verilir
# 2.5.0 (E): /degisiklikler ucunun tam kayıt alanları (KAYIT_ALANLARI'na ek). Dosya yolu, Telegram sohbet/mesaj kimliği yok.
DEGISIKLIK_EK_ALANLARI = ('kategori_code', 'giris_tipi', 'gorsel2', 'ek_not', 'cevaplar_json', 'ilk_gorulme', 'silindi', 'silen', 'silme_zamani')
# 2.6.3: red alanları (reddedildi, reddeden, red_zamani, red_nedeni) _kayit_json'dan gelir; değişiklik akışı da bunları taşır.
DEGISIKLIK_GECIKME_SN = 5  # son N saniyede değişen kayıtlar bir sonraki çekime kalır (aynı saniyede geç biten yazımlar kaçmasın)
# SQL ucundaki ``kayitlar`` görünümünün sütunları (ham DB adlarıyla). Dosya yolu, Telegram sohbet/mesaj kimliği gibi iç alanlar yok.
SQL_KAYIT_SUTUNLARI = ('id', 'proje', 'kategori', 'kategori_code', 'kategori_mode', 'personel', 'uye_id', 'ana_uye_id', 'lead_id', 'tip',
                       'tarih', 'kt', 'kt_kim', 'kt_zaman', 'ekleyen_id', 'ekleyen_ad', 'link', 'link_turu', 'aciklama', 'kaynak',
                       'giris_tipi', 'ilk_gorulme', 'guncelleme', 'red', 'red_kim', 'red_zaman', 'red_neden')  # 2.6.3
SQL_YORUM_SUTUNLARI = ('id', 'kayit_id', 'kullanici', 'tur', 'metin', 'zaman', 'yanit_id')
SQL_GORUNUMLER = ('kayitlar', 'yorumlar', 'kategoriler', 'tg_kullanicilar')
YASAK_FONKSIYONLAR = frozenset({'load_extension', 'zeroblob', 'randomblob', 'readfile', 'writefile', 'fts3_tokenizer', 'edit'})
# 'sqlite_' önekli işlevler (sqlite_version, sqlite_source_id, sqlite_compileoption_get/used, sqlite_offset ...) derleme bilgisi açar: kapalı.
YASAK_ONEKLER = ('sqlite_',)
_SQL_KILIT = threading.Lock()
_SQL_AKTIF = {}        # anahtar özeti -> çalışan sorgu sayısı
_SQL_TOPLAM = [0]      # süreç genelinde çalışan sorgu sayısı


def _panel():
    from . import panel
    return panel


API_ACIK_DEGERLER = ('1', 'true', 'evet', 'acik', 'açık', 'on', 'yes')


def acik_mi():
    """Beyaz liste: boş/tanımsız ya da açık anlamlı değer → açık; tanınmayan her değer (ör. 'kapat') → kapalı (güvenli taraf)."""
    # 2.4.0: panelden (/yonetim/ayarlar) yazılan değer önce, sonra .env (app/ayarlar.py öncelik kuralı).
    from . import ayarlar as calisma_ayarlari
    return str(calisma_ayarlari.deger('API_ACIK', '1') or '1').strip().lower() in API_ACIK_DEGERLER


def sorgu_eszamanli_siniri():
    """API_SORGU_ESZAMANLI (varsayılan 2, en çok 6): /sorgu ucunda süreç genelinde aynı anda çalışabilecek sorgu."""
    try:
        deger = int(str(os.getenv('API_SORGU_ESZAMANLI', '') or '').strip() or SQL_ESZAMANLI_VARSAYILAN)
    except (TypeError, ValueError):
        return SQL_ESZAMANLI_VARSAYILAN
    if deger < 1:
        return SQL_ESZAMANLI_VARSAYILAN
    return min(deger, SQL_ESZAMANLI_EN_COK)


def dakika_siniri():
    try:
        from . import ayarlar as calisma_ayarlari  # 2.4.0: veritabanı > .env > 120
        deger = int(str(calisma_ayarlari.deger('API_DAKIKA_SINIRI', '') or '').strip() or 120)
    except (TypeError, ValueError):
        return 120
    return deger if deger >= 1 else 120


def _hata(kod, mesaj, **ek):
    resp = jsonify(ok=False, hata=mesaj, kod=kod, **ek)
    resp.status_code = kod
    return resp


class _Red(Exception):
    def __init__(self, kod, mesaj, **ek):
        super().__init__(mesaj)
        self.kod, self.mesaj, self.ek = kod, mesaj, ek


@bp.errorhandler(_Red)
def _red_yaniti(error):
    return _hata(error.kod, error.mesaj, **error.ek)


HTTP_MESAJLARI = {400: 'İstek geçersiz veya eksik.', 401: 'Geçerli bir API anahtarı gerekli.', 403: 'Bu anahtarın kapsamı bu işleme izin vermiyor.',
                  404: 'Kayıt ya da uç bulunamadı.', 405: 'Bu uç bu yöntemle çağrılamaz.', 413: 'İstek gövdesi en çok 64 KB olabilir.',
                  429: 'Dakikalık istek sınırı aşıldı.'}


@bp.errorhandler(HTTPException)
def _http_hatasi(error):
    return _hata(error.code or 500, HTTP_MESAJLARI.get(error.code, 'İstek işlenemedi.'))


@bp.errorhandler(Exception)
def _sunucu_hatasi(error):
    ref = datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3).upper()
    current_app.logger.error('API beklenmeyen hata [kayit no %s] %s %s', ref, request.method, request.path,
                             exc_info=(type(error), error, error.__traceback__))
    return _hata(500, 'Beklenmeyen hata, kayıt no ' + ref + '. Sorun sürerse bu numarayı panel yöneticisine iletin.', kayit_no=ref)


def yol_hatasi():
    """panel.before() /api/ altındaki her istekte çağırır: eşleşmeyen yol/yöntem için JSON 404/405 (HTML hata sayfası yok)."""
    hata = getattr(request, 'routing_exception', None)
    if hata is None:
        return None
    kod = getattr(hata, 'code', 404) or 404
    if kod not in (404, 405) or not acik_mi():
        kod = 404
    return _hata(kod, HTTP_MESAJLARI.get(kod, HTTP_MESAJLARI[404]))


def _bearer():
    deger = request.headers.get('Authorization', '')
    parca = deger.split(None, 1)
    if len(parca) != 2 or parca[0].lower() != 'bearer':
        return ''
    return parca[1].strip()


def _ip_red(ip):
    return _hata(403, 'Bu adresten API erişimi izinli değil (IP: ' + str(ip or '?') + '). Panel sahibi Yönetim → Erişim sınırı '
                 'ya da API anahtarları sayfasından adresi ekleyebilir.', neden='ip_izinsiz', ip=str(ip or ''))


@bp.before_request
def _kimlik():
    g.api_basla = time.perf_counter(); g.api_anahtar = None; g.api_satir = None; g.api_gunluk = False
    if not acik_mi():
        return _hata(404, HTTP_MESAJLARI[404])
    buyuk = request.content_length is not None and request.content_length > EN_BUYUK_GOVDE
    request.max_content_length = EN_BUYUK_GOVDE
    c = _panel().baglanti()
    # 2.4.0: IP izin listesi — genel API listesi anahtar doğrulamasından ÖNCE (izinsiz adres anahtar deneyemez),
    # anahtarın kendi listesi doğrulamadan sonra ve kapsam/hız denetiminden önce. Adres panelle aynı: request.remote_addr.
    istemci_ip = request.remote_addr
    izinli, _ = erisim.api_izinli(c, istemci_ip)
    if not izinli:
        erisim.red_kaydet(c, istemci_ip, request.method + ' ' + request.path, 'api')
        return _ip_red(istemci_ip)
    anahtar, neden = aa.dogrula(c, _bearer())
    if anahtar:
        izinli, _ = erisim.api_izinli(c, istemci_ip, anahtar)
        if not izinli:
            g.api_anahtar = anahtar; g.api_gunluk = True
            erisim.red_kaydet(c, istemci_ip, request.method + ' ' + request.path, 'api')  # anahtara özel liste de İşlem Geçmişi'ne düşsün
            return _ip_red(istemci_ip)
    if not anahtar:
        # Kimliksiz/geçersiz istek (413 dahil): IP başına sınır; aşan istekler günlüğe yazılmadan 429 alır.
        izin, bekle = YETKISIZ_HIZ.dene('ip:' + str(request.remote_addr), YETKISIZ_IP_SINIRI)
        if not izin:
            resp = _hata(429, 'Çok fazla geçersiz anahtar denemesi. ' + str(bekle) + ' saniye sonra tekrar deneyin.')
            resp.headers['Retry-After'] = str(bekle)
            return resp
        g.api_gunluk = True
        if buyuk:
            return _hata(413, HTTP_MESAJLARI[413])
        mesaj = {'yok': 'API anahtarı gerekli: Authorization: Bearer kp_… başlığını gönderin. Oturum çerezi kabul edilmez.',
                 'iptal': 'Bu API anahtarı iptal edilmiş. Panel yöneticisinden yeni anahtar isteyin.',
                 'suresi_doldu': 'Bu API anahtarının süresi dolmuş. Panel yöneticisinden yeni anahtar isteyin.'}.get(
                     neden, 'API anahtarı geçersiz. Anahtarı eksiksiz kopyaladığınızdan emin olun.')
        resp = _hata(401, mesaj)
        resp.headers['WWW-Authenticate'] = 'Bearer realm="kanit-paneli-api"'
        return resp
    g.api_anahtar = anahtar; g.api_gunluk = True
    if buyuk:
        return _hata(413, HTTP_MESAJLARI[413])
    sinir = dakika_siniri()
    izin, bekle = HIZ.dene(anahtar['ozet'], sinir)
    if not izin:
        resp = _hata(429, 'Dakikada en çok ' + str(sinir) + ' istek gönderilebilir. ' + str(bekle) + ' saniye sonra tekrar deneyin.')
        resp.headers['Retry-After'] = str(bekle)
        return resp
    return None


@bp.after_request
def _sonra(response):
    # 2.5.0 (E): _etagli ile dönen JSON (kayit/<id>, projeler, kategoriler) istemcide saklanabilir ama her seferinde doğrulanır.
    # Yalnız işaretli yanıtlar: send_file da ETag ekler ama /gorsel/<id> kanıt görseli eskisi gibi no-store kalır.
    response.headers['Cache-Control'] = 'private, no-cache' if g.get('api_etag_onbellek') else 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers.pop('Set-Cookie', None)
    if g.get('api_gunluk'):
        try:
            sure = int((time.perf_counter() - g.get('api_basla', time.perf_counter())) * 1000)
            anahtar = g.get('api_anahtar') or {}
            aa.gunluk_yaz(_panel().baglanti(), anahtar.get('id'), request.method + ' ' + request.path, request.remote_addr,
                          response.status_code, sure, g.get('api_satir'))
        except Exception as error:  # günlük yazılamasa da yanıt verilir
            current_app.logger.warning('API günlüğü yazılamadı: %s', type(error).__name__)
    return response


# ------------------------------------------------------------------ kapsam ve süzgeç

def _kapsam():
    """(proje listesi, tumu_mu, yalniz_onayli) — o anki tanımlı projelere göre."""
    anahtar = g.api_anahtar
    projeler, tumu = aa.kapsam_projeleri(anahtar, _panel().projeler())
    return projeler, tumu, bool(anahtar['yalniz_onayli'])


def _kapsam_sql(alias=''):
    """Anahtar kapsamının WHERE parçası (silinmişler her zaman hariç)."""
    a = (alias + '.') if alias else ''
    projeler, tumu, yalniz = _kapsam()
    kosul = [a + 'silindi=0']; par = []
    if not tumu:
        if not projeler:
            kosul.append('1=0')
        else:
            kosul.append(a + 'proje IN (%s)' % ','.join('?' * len(projeler))); par.extend(projeler)
    if yalniz:
        kosul.append(a + 'kt=1')
    return kosul, par


def _secili_projeler():
    secili = []
    for deger in request.args.getlist('proje'):
        for p in str(deger).split(','):
            p = p.strip().upper()
            if p and p != 'HEPSI':
                secili.append(p)
    secili = list(dict.fromkeys(secili))
    if secili:
        projeler, _, _ = _kapsam()
        disarida = [p for p in secili if p not in projeler]
        if disarida:
            raise _Red(403, 'Bu anahtarın kapsamı dışındaki proje istendi: ' + ', '.join(disarida[:5]) + '.')
    return secili


def _tarih_suzgeci(kosul, par):
    uyari = None
    t1 = (request.args.get('tarih1') or '').strip(); t2 = (request.args.get('tarih2') or '').strip()
    for v in (t1, t2):
        if v:
            try:
                datetime.strptime(v, '%Y-%m-%d')
            except ValueError:
                raise _Red(400, 'Tarih YYYY-AA-GG biçiminde olmalı (ör. 2026-11-01).')
    if t1 and t2 and t1 > t2:
        t1, t2 = t2, t1
        uyari = 'Başlangıç tarihi bitişten sonraydı; tarihler yer değiştirildi (' + t1 + ' → ' + t2 + ').'
    if request.args.get('tarihsiz') == '1':
        if t1 or t2:
            raise _Red(400, 'Tarihsiz süzgeç tarih aralığıyla birlikte kullanılamaz.')
        kosul.append("(tarih IS NULL OR tarih='')")
    if t1:
        kosul.append('tarih >= ?'); par.append(t1)  # 2.3.4: saatsiz eski Excel tarihi de başlangıç gününe dahil
    if t2:
        kosul.append('tarih <= ?'); par.append(t2 + ' 23:59:59')
    return dict(tarih1=t1, tarih2=t2), uyari


PERSONEL_EN_COK = 50  # 2.5.5 (L): tek istekte en çok bu kadar personel kodu
TIP_DEGERLERI = ('sessiz', 'telesekreter')
# 2.5.5 (L): kaynak süzgecinin değerleri → veritabanındaki yazımlar ('excel' eski Excel aktarımının iki yazımını kapsar)
KAYNAK_DEGERLERI = {'telegram': ('telegram',), 'panel': ('panel',), 'excel': ('legacy_excel', 'excel')}


def _personel_listesi():
    """2.5.5 (L): ``personel`` parametresi. Tek kez verilirse virgülle bölünür (``personel=210,280``); tekrarlanırsa her değer
    OLDUĞU GİBİ alınır, bölünmez (``personel=210&personel=Ali, Veli``) — personel serbest metindir, virgül içeren kod ancak
    böyle istenebilir (tek kod için boş ikinci parametre: ``personel=Ali, Veli&personel=``; /personeller satırındaki ``sorgu``
    bunu hazır verir). Baş/son kırpılır (uzunluk kesilmez), boşlar atılır, tekrarlar tek sayılır (ilk sıra korunur);
    '__bos__' = personeli boş kayıtlar. En çok PERSONEL_EN_COK değer, aşan istek 400."""
    from . import personel_ozeti as po
    ham = request.args.getlist('personel')
    parcalar = str(ham[0]).split(',') if len(ham) == 1 else ham
    liste = []
    for p in parcalar:
        p = po.kirp(p)
        if p:
            liste.append(p)
    liste = list(dict.fromkeys(liste))
    if len(liste) > PERSONEL_EN_COK:
        raise _Red(400, 'personel en çok %d değer olabilir (%d verildi); listeyi bölüp ayrı isteklerle çekin.' % (PERSONEL_EN_COK, len(liste)))
    return liste


def _personel_kosulu(liste):
    """Panelin Kayıtlar süzgeciyle aynı kural: kırpılmış değere tam eşitlik (büyük/küçük harf ayrı; /personel-ozet satırlarıyla
    aynı gruplama). '__bos__' → boş ya da NULL."""
    from . import personel_ozeti as po
    degerler = ['' if p == po.BOS_DEGER else p for p in liste]
    return po.kirp_sql('personel') + ' IN (%s)' % ','.join('?' * len(degerler)), degerler


def _tam_suzgecler(kosul, par, meta):
    """2.5.5 (L): /kayitlar için tam eşleşen süzgeçler (q= parça aramasından ayrı). Yanıttaki ``suzgec``e yalnız verilenler yazılır."""
    from . import personel_ozeti as po
    personel = _personel_listesi()
    if personel:
        ks, kp = _personel_kosulu(personel)
        kosul.append(ks); par.extend(kp)
        meta['personel'] = personel
    for ad in ('uye_id', 'ana_uye_id', 'lead_id'):
        deger = po.kirp(request.args.get(ad))  # kesilmez: kesilen değer başka bir koda denk düşebilirdi
        if deger:
            kosul.append(po.kirp_sql(ad) + ' COLLATE UNICODE_NOCASE=?'); par.append('' if deger == po.BOS_DEGER else deger)
            meta[ad] = deger
    tip = po.kirp(request.args.get('tip')).lower()
    if tip:
        if tip not in TIP_DEGERLERI:
            raise _Red(400, 'tip yalnız sessiz ya da telesekreter olabilir (büyük/küçük harf fark etmez).')
        kosul.append(po.kirp_sql('tip') + ' COLLATE UNICODE_NOCASE=?'); par.append(tip)
        meta['tip'] = tip
    kaynak = po.kirp(request.args.get('kaynak')).lower()
    if kaynak:
        if kaynak not in KAYNAK_DEGERLERI:
            raise _Red(400, 'kaynak yalnız telegram, panel ya da excel olabilir (excel = eski Excel aktarımı: legacy_excel ve excel).')
        yazimlar = KAYNAK_DEGERLERI[kaynak]
        kosul.append(po.kirp_sql('kaynak') + ' COLLATE UNICODE_NOCASE IN (%s)' % ','.join('?' * len(yazimlar))); par.extend(yazimlar)
        meta['kaynak'] = kaynak
    # 2.6.2: giriş tipi süzgeci — panelin Kayıtlar "Giriş tipi" seçenekleriyle aynı SQL (panel.giris_sql)
    giris = po.kirp(request.args.get('giris')).lower()
    if giris:
        giris_kosul = _panel().giris_sql(giris)
        if not giris_kosul:
            raise _Red(400, 'giris yalnız lead, gorselsiz, panel ya da gorsel olabilir (lead = Telegram\'da Lead ID ile görselsiz '
                            'eklenenler; gorselsiz = hiç görseli olmayanlar; panel = panelden eklenenler; gorsel = görselli kayıtlar).')
        kosul.append(giris_kosul)
        meta['giris'] = giris


def _suzgec(durum_kullan=True, liste=True):
    """durum_kullan: durum süzgeci (/ozet'te yok). liste: /kayitlar'a özgü süzgeçler (kategori, kategori_basligi, q, ekleyen ve
    2.5.5 tam eşleşenler); /personeller yalnız proje + durum + tarih kullanır."""
    kosul, par = _kapsam_sql()
    secili = _secili_projeler()
    if secili:
        kosul.append('proje IN (%s)' % ','.join('?' * len(secili))); par.extend(secili)
    yalniz = bool(g.api_anahtar['yalniz_onayli'])
    durum = 'onayli' if yalniz else 'hepsi'
    durum_uyari = None
    if durum_kullan and yalniz and (request.args.get('durum') or '').strip().lower() not in ('', 'onayli'):
        durum_uyari = 'Bu anahtar yalnız onaylı kayıtları görür; durum süzgeci yok sayıldı.'
    if durum_kullan and not yalniz:
        durum = (request.args.get('durum') or 'hepsi').strip().lower()
        if durum not in ('onayli', 'bekleyen', 'reddedilen', 'hepsi'):
            raise _Red(400, 'durum yalnız onayli, bekleyen, reddedilen ya da hepsi olabilir.')
        if durum == 'onayli':
            kosul.append('kt=1')
        elif durum == 'bekleyen':
            kosul.append('kt=0 AND red=0')  # 2.6.3: reddedilen bekleyen sayılmaz (silinmişler _kapsam_sql'de zaten hariç)
        elif durum == 'reddedilen':
            kosul.append('red=1')
    tarihler, uyari = _tarih_suzgeci(kosul, par)
    if durum_uyari:
        uyari = durum_uyari + (' ' + uyari if uyari else '')
    meta = dict(proje=secili, durum=durum, **tarihler)
    if durum_kullan and liste:
        kategori = (request.args.get('kategori') or '').strip()[:120]
        if kategori:
            kosul.append('kategori COLLATE UNICODE_NOCASE=?'); par.append(kategori)
        # 2.5.1 (H): başlık süzgeci (panelin Kayıtlar / Rapor süzgeciyle ve /personel-ozet sütunlarıyla aynı kural): katalog adı ya
        # da kodu → o kategorinin bütün yazımları; '__manuel__' (ya da 'Manuel kayıt') → katalogda olmayan yazımlar; '__bos__' →
        # kategorisizler. Katalogda olmayan başka bir değer sıfır kayıt verir (ham yazım için 'kategori' kullanılır).
        baslik = (request.args.get('kategori_basligi') or '').strip()[:120]
        if baslik:
            from . import kategori_baslik as kb
            harita = kb.baslik_haritasi(_panel().baglanti())
            deger = kb.kanonik(baslik, harita)
            kosul_b = kb.filtre_sql(deger, harita) if deger in (kb.BOS_DEGER, kb.MANUEL_DEGER) or harita.katalog_adi(deger) else ('1=0', [])
            kosul.append(kosul_b[0]); par.extend(kosul_b[1])
            meta['kategori_basligi'] = kb.deger_adi(deger) if deger in (kb.BOS_DEGER, kb.MANUEL_DEGER) else (harita.katalog_adi(deger) or baslik)
        q = (request.args.get('q') or '').strip()[:200]
        if q:
            kosul.append('(personel LIKE ? OR uye_id LIKE ? OR ana_uye_id LIKE ? OR lead_id LIKE ? OR link LIKE ? OR aciklama LIKE ? OR ekleyen_ad LIKE ? OR kategori LIKE ?)')
            par += ['%' + q + '%'] * 8
        ekleyen = (request.args.get('ekleyen') or '').strip()[:100]
        if ekleyen:
            kosul.append('(ekleyen_ad LIKE ? OR ekleyen_id=?)'); par += ['%' + ekleyen + '%', ekleyen]
        meta.update(kategori=kategori, q=q, ekleyen=ekleyen)
        _tam_suzgecler(kosul, par, meta)
    return ' AND '.join(kosul), par, meta, uyari


def _metin(v):
    if isinstance(v, bytes):
        return v.decode('utf-8', 'replace')
    if isinstance(v, float) and not math.isfinite(v):
        return None  # JSON'da Infinity/NaN geçerli değil (RFC 8259); null olarak verilir
    return v


def _gorsel_var(row):
    panel = _panel()
    d = {k: _metin(row[k]) for k in row.keys()}
    try:
        yol, _ = panel.COZUCU.yerel_dosya(d)
        # 2.3.2-inc: Snappark/Teamzone da /api/v1/gorsel ile sunulur (panel kayit_sozluk ile aynı kural; ağa çıkmaz).
        return bool(yol) or bool(panel.COZUCU.gyazo_mumkun(d)) or bool(panel.COZUCU.dis_mumkun(d))
    except Exception:
        return False


def _kayit_json(row):
    d = {k: _metin(row[k]) for k in KAYIT_ALANLARI}
    d['onayli'] = bool(d.pop('kt')); d['onaylayan'] = d.pop('kt_kim'); d['onay_zamani'] = d.pop('kt_zaman')
    # 2.6.3: takım lideri reddi (onaylı ile birlikte true olmaz)
    d['reddedildi'] = bool(d.pop('red')); d['reddeden'] = d.pop('red_kim'); d['red_zamani'] = d.pop('red_zaman'); d['red_nedeni'] = d.pop('red_neden')
    d['yorum_sayisi'] = row['yorum_sayisi'] if 'yorum_sayisi' in row.keys() else None
    # 2.5.1 (H): panelin gösterdiği başlık (katalog adı ya da 'Manuel kayıt'; kategorisizse null). Ham 'kategori' aynen kalır.
    from . import kategori_baslik as kb
    b = kb.kategori_basligi(d['kategori'], row['kategori_code'] if 'kategori_code' in row.keys() else None,
                            kb.baslik_haritasi(_panel().baglanti()))
    d['kategori_basligi'] = None if b == kb.BOS else b
    if g.api_anahtar['gorsel_izni']:
        d['gorsel_url'] = '/api/v1/gorsel/%d' % row['id'] if _gorsel_var(row) else None
    # 2.6.0-Q (yalnız ekleme): Gyazo durumu ve kalıcı sunucu kopyası var mı. Kopyanın sunucudaki yolu verilmez.
    anahtarlar = row.keys()
    d['gyazo_durum'] = row['gyazo_durum'] if 'gyazo_durum' in anahtarlar else None
    from .gyazo_oncelik import sunucu_kopyasi_var  # panel ve veri aktarımıyla tek tanım
    d['sunucu_kopyasi'] = sunucu_kopyasi_var(row)
    return d


def _tam_sayi(ad, varsayilan, en_az, en_cok):
    ham = (request.args.get(ad) or '').strip()
    if not ham:
        return varsayilan
    try:
        deger = int(ham)
    except ValueError:
        raise _Red(400, ad + ' bir tam sayı olmalı.')
    if deger < en_az or deger > en_cok:
        raise _Red(400, '%s %d ile %d arasında olmalı.' % (ad, en_az, en_cok))
    return deger


# ------------------------------------------------------------------ uçlar

@bp.route('/ozet')
def ozet():
    c = _panel().baglanti()
    where, par, meta, uyari = _suzgec(durum_kullan=False)
    # 2.6.3: bekleyen = kt=0 AND red=0 (silinmişler kapsamda zaten yok); reddedilen ayrı sayılır, toplam ikisini de içerir.
    toplam = c.execute(f'SELECT COUNT(*) n,COALESCE(SUM(kt=1),0) onayli,COALESCE(SUM(kt=0 AND red=0),0) bekleyen,COALESCE(SUM(red=1),0) reddedilen FROM kayitlar WHERE {where}', par).fetchone()
    projeler = [dict(r) for r in c.execute(f'SELECT proje,COUNT(*) toplam,COALESCE(SUM(kt=1),0) onayli,COALESCE(SUM(kt=0 AND red=0),0) bekleyen,COALESCE(SUM(red=1),0) reddedilen FROM kayitlar WHERE {where} GROUP BY proje ORDER BY proje', par)]
    capraz = [dict(r) for r in c.execute(f"SELECT COALESCE(kategori,'') kategori,COALESCE(tip,'') tip,COUNT(*) toplam,COALESCE(SUM(kt=1),0) onayli FROM kayitlar WHERE {where} GROUP BY 1,2 ORDER BY toplam DESC,1,2", par)]
    ekleyenler = [dict(r) for r in c.execute(f"SELECT COALESCE(ekleyen_id,'') ekleyen_id,MAX(ekleyen_ad) ekleyen_ad,COUNT(*) toplam,COALESCE(SUM(kt=1),0) onayli FROM kayitlar WHERE {where} GROUP BY 1 ORDER BY toplam DESC,1 LIMIT 50", par)]
    g.api_satir = len(projeler) + len(capraz) + len(ekleyenler)
    sonuc = dict(ok=True, suzgec=meta, toplam=toplam['n'], onayli=toplam['onayli'], bekleyen=toplam['bekleyen'],
                 reddedilen=toplam['reddedilen'], projeler=projeler, kategori_tip=capraz, ekleyenler=ekleyenler)
    if uyari:
        sonuc['uyari'] = uyari
    return jsonify(sonuc)


@bp.route('/personel-ozet')
def personel_ozet():
    """2.3.4: personel (veya ekleyen) × kategori (veya tip) sayım tablosu; panelin /rapor/personel sayfasıyla aynı işlev."""
    from . import personel_ozeti as po
    projeler, _, yalniz = _kapsam()
    secili = _secili_projeler()
    if len(secili) > 1:
        raise _Red(400, 'proje tek bir proje kodu olmalı (boş = kapsamdaki tüm projeler).')
    args = {k: request.args.get(k, '') for k in ('donem', 'durum', 'grup', 'sutun', 'tarih1', 'tarih2', 'kategori', 'esik')}
    durumlar_iste = (request.args.get('durumlar') or '').strip().lower()
    if durumlar_iste not in ('', '0', '1', 'evet', 'hayir', 'hayır', 'true', 'false'):
        raise _Red(400, 'durumlar için geçersiz değer (geçerli: 0, 1).')
    args['proje'] = secili[0] if secili else ''
    try:
        f, hatalar, uyarilar = po.filtre_coz(args, projeler, bugun=datetime.now().date())
    except PermissionError:
        raise _Red(403, 'Bu anahtarın kapsamı dışındaki proje istendi.')
    if hatalar:
        raise _Red(400, ' '.join(hatalar))
    if yalniz:
        if f['durum'] != 'onayli' and (request.args.get('durum') or '').strip():
            uyarilar.insert(0, 'Bu anahtar yalnız onaylı kayıtları görür; durum süzgeci yok sayıldı.')
        f['durum'] = 'onayli'
    if f.get('kategori'):
        # 2.3.5: kategori adı panelle aynı biçimde (katalog adı, harf duyarsız) eşlenir; bilinmeyen ad sıfır satır döndürür.
        secili_kapsam = [f['proje']] if f['proje'] else list(projeler)
        f['kategori'] = po.kategori_kanonik(po.kategori_secenekleri(_panel().baglanti(), secili_kapsam), f['kategori'])
    ozet_ = po.personel_ozeti(_panel().baglanti(), projeler, None, f)
    g.api_satir = ozet_['kisi_sayisi']
    sonuc = dict(ok=True, **po.api_gorunumu(ozet_, f))
    if durumlar_iste in ('1', 'evet', 'true'):
        # 2.3.7: panelin Durumlar bölümüyle aynı hesap; önceki dönem aynı süzgeçlerle sayılır.
        onceki_f = po.onceki_filtre(f, datetime.now().date())
        onceki_o = po.personel_ozeti(_panel().baglanti(), projeler, None, onceki_f) if onceki_f else None
        sonuc['durumlar'] = po.durumlar_api(po.durumlar(ozet_, onceki_o, f['esik'], f))
        sonuc['filtre']['esik'] = f['esik']
    if uyarilar:
        sonuc['uyari'] = ' '.join(uyarilar)
    return jsonify(sonuc)


@bp.route('/kayitlar')
def kayitlar():
    c = _panel().baglanti()
    where, par, meta, uyari = _suzgec()
    sayfa = _tam_sayi('sayfa', 1, 1, 1000000)
    adet = _tam_sayi('adet', 100, 1, 500)
    toplam = c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {where}', par).fetchone()[0]
    rows = c.execute(f"SELECT k.*,(SELECT COUNT(*) FROM yorumlar y WHERE y.kayit_id=k.id) yorum_sayisi FROM kayitlar k WHERE {where} "
                     f"ORDER BY COALESCE(tarih,'0000') DESC,id DESC LIMIT ? OFFSET ?", (*par, adet, (sayfa - 1) * adet)).fetchall()
    g.api_satir = len(rows)
    sonuc = dict(ok=True, toplam=toplam, sayfa=sayfa, adet=adet, sayfa_sayisi=max(1, math.ceil(toplam / adet)), suzgec=meta,
                 kayitlar=[_kayit_json(r) for r in rows])
    if uyari:
        sonuc['uyari'] = uyari
    return jsonify(sonuc)


# 2.5.5 (L): /kayitlar'a özgü süzgeçler; /personeller bunları uygulamaz ve verilirse uyari ile söyler (sessizce yok saymaz).
PERSONELLER_UYGULANMAYAN = ('kategori', 'kategori_basligi', 'q', 'ekleyen', 'uye_id', 'ana_uye_id', 'lead_id', 'tip', 'kaynak', 'giris')


def _personel_sorgusu(x):
    """/personeller satırının kayıtlarını birebir veren hazır sorgu parçası (``/api/v1/kayitlar?`` + sorgu). Virgül içeren kod
    bölünmesin diye tekrarlı biçimle (boş ikinci parametre) yazılır; personeli boş grup '__bos__'."""
    from urllib.parse import quote, urlencode
    from . import personel_ozeti as po
    if x['bos']:
        return 'personel=' + po.BOS_DEGER
    ciftler = [('personel', x['personel'])] + ([('personel', '')] if ',' in x['personel'] else [])
    return urlencode(ciftler, quote_via=quote, safe='')


@bp.route('/personeller')
def personeller():
    """2.5.5 (L): kapsamdaki personel kodları ve sayıları (dış panel kişi listesini buradan bulur). Süzgeç: proje, durum, tarih1/2,
    tarihsiz (/kayitlar ile aynı anlam). Gruplama /personel-ozet ile aynı: kırpılmış personel, büyük/küçük harf ayrı; kategoriler
    panel başlığıyla (katalog adı, 'Manuel kayıt', '(boş)'). Sıra: toplam çoktan aza, sonra ada göre; personeli boş grup en sonda."""
    from . import kategori_baslik as kb
    from . import personel_ozeti as po
    c = _panel().baglanti()
    where, par, meta, uyari = _suzgec(liste=False)
    if meta.get('durum') != 'reddedilen':
        where += ' AND red=0'  # 2.6.3: personel raporuyla aynı: reddedilen kayıt kişi toplamlarına girmez
    personel = _personel_listesi()
    if personel:
        ks, kp = _personel_kosulu(personel)
        where += ' AND ' + ks; par = list(par) + kp
        meta['personel'] = personel
    yok = [ad for ad in PERSONELLER_UYGULANMAYAN if (request.args.get(ad) or '').strip()]
    if yok:
        not_ = ('Bu uç şu parametreleri uygulamaz, yok sayıldı: %s. Kişi listesi yalnız proje, durum, tarih1/tarih2/tarihsiz ve '
                'personel ile süzülür; bu süzgeçlerle sayı için /api/v1/kayitlar kullanın.' % ', '.join(yok))
        uyari = (uyari + ' ' + not_) if uyari else not_
    sayfa = _tam_sayi('sayfa', 1, 1, 1000000)
    adet = _tam_sayi('adet', 500, 1, 1000)
    harita = kb.baslik_haritasi(c)
    kisiler = {}
    sql = ("SELECT %s g,%s kat,%s kod,proje,COUNT(*) n,COALESCE(SUM(kt=1),0) o,MIN(NULLIF(tarih,'')) ilk,MAX(NULLIF(tarih,'')) son "
           'FROM kayitlar WHERE %s GROUP BY 1,2,3,4' % (po.kirp_sql('personel'), po.kirp_sql('kategori'), po.kirp_sql('kategori_code'), where))
    for r in c.execute(sql, par):
        ad = r['g'] or ''
        x = kisiler.setdefault(ad, dict(personel=ad or po.BOS, bos=not ad, toplam=0, onayli=0, bekleyen=0, ilk_tarih=None, son_tarih=None,
                                        projeler=set(), kategoriler={}))
        x['toplam'] += r['n']; x['onayli'] += r['o']; x['bekleyen'] += r['n'] - r['o']
        x['projeler'].add(r['proje'])
        if r['ilk'] and (x['ilk_tarih'] is None or r['ilk'] < x['ilk_tarih']):
            x['ilk_tarih'] = r['ilk']
        if r['son'] and (x['son_tarih'] is None or r['son'] > x['son_tarih']):
            x['son_tarih'] = r['son']
        baslik = harita.baslik(r['kat'], r['kod'])
        x['kategoriler'][baslik] = x['kategoriler'].get(baslik, 0) + r['n']
    liste = sorted(kisiler.values(), key=lambda x: (x['bos'], -x['toplam'], x['personel'].casefold(), x['personel']))
    for x in liste:
        x['projeler'] = sorted(x['projeler'])
        x['sorgu'] = _personel_sorgusu(x)
    toplam_kisi = len(liste)
    bas = (sayfa - 1) * adet
    secilen = liste[bas:bas + adet]
    g.api_satir = len(secilen)
    sonuc = dict(ok=True, toplam_kisi=toplam_kisi, sayfa=sayfa, adet=adet, sayfa_sayisi=max(1, math.ceil(toplam_kisi / adet)),
                 suzgec=meta, personeller=secilen)
    if uyari:
        sonuc['uyari'] = uyari
    return jsonify(sonuc)


def _kapsamdaki_kayit(kid):
    if not isinstance(kid, int) or kid < 0 or kid > 2 ** 63 - 1:  # 2.5.2: SQLite sınırı dışı → 404 (OverflowError → 500 değil)
        raise _Red(404, 'Kayıt bulunamadı ya da bu anahtarın kapsamında değil.')
    kosul, par = _kapsam_sql()
    row = _panel().baglanti().execute('SELECT k.*,(SELECT COUNT(*) FROM yorumlar y WHERE y.kayit_id=k.id) yorum_sayisi FROM kayitlar k WHERE id=? AND '
                                      + ' AND '.join(kosul), (kid, *par)).fetchone()
    if not row:
        # Kapsam dışı ya da hiç yok: aynı yanıt (kaydın varlığı sızdırılmaz).
        raise _Red(404, 'Kayıt bulunamadı ya da bu anahtarın kapsamında değil.')
    return row


def _etagli(veri, etiket):
    """2.5.0 (E): If-None-Match eşleşirse gövdesiz 304, değilse ETag'li JSON."""
    if request.if_none_match and request.if_none_match.contains_weak(etiket):
        resp = current_app.response_class(status=304)
    else:
        resp = jsonify(veri)
    resp.set_etag(etiket, weak=True)
    g.api_etag_onbellek = True  # api._sonra ve panel.headers bu yanıtı 'private, no-cache' bırakır
    return resp


@bp.route('/kayit/<int:kid>')
def kayit(kid):
    row = _kapsamdaki_kayit(kid)
    g.api_satir = 1
    # 2.5.0 (E): ETag = kayıt no + surum + yorum sayısı (yorum surum'u artırmaz, ama yanıtı değiştirir).
    etiket = 'k%d-s%d-y%d' % (kid, int(row['surum'] or 1), int(row['yorum_sayisi'] or 0))
    # 2.5.1 (H): kategori_basligi kataloğa bağlıdır (kategori adı değişebilir); başlık ETag'e katılır, eski önbellek 304 almaz.
    from . import kategori_baslik as kb
    import hashlib
    baslik = kb.kategori_basligi(row['kategori'], row['kategori_code'], kb.baslik_haritasi(_panel().baglanti()))
    etiket += '-b' + hashlib.sha1(baslik.encode('utf-8')).hexdigest()[:8]
    if request.if_none_match and request.if_none_match.contains_weak(etiket):
        return _etagli(None, etiket)
    d = _kayit_json(row)
    d['yorumlar'] = [dict(r) for r in _panel().baglanti().execute(
        "SELECT kullanici,COALESCE(tur,'yorum') tur,metin,zaman FROM yorumlar WHERE kayit_id=? ORDER BY id", (kid,))]
    return _etagli(dict(ok=True, kayit=d), etiket)


# ------------------------------------------------------------------ 2.5.0 (E): dış panel için sürekli çekim

def _imlec_yap(guncelleme, kid):
    import base64
    return base64.urlsafe_b64encode(('%s|%d' % (guncelleme, kid)).encode('utf-8')).decode('ascii').rstrip('=')


def _imlec_coz(ham):
    import base64
    ham = (ham or '').strip()
    if not ham:
        return None
    try:
        metin = base64.urlsafe_b64decode(ham + '=' * (-len(ham) % 4)).decode('utf-8')
        zaman, kid = metin.rsplit('|', 1)
        kid = int(kid)
        if not zaman or len(zaman) > 40 or not 0 <= kid <= 2 ** 63 - 1:  # 2.5.2: SQLite tamsayı sınırı
            raise ValueError(zaman)
    except (ValueError, UnicodeDecodeError):
        raise _Red(400, 'sonra geçersiz: bir önceki yanıttaki sonraki_imlec değerini olduğu gibi gönderin (boş = baştan).')
    return zaman, kid


def _ufuk():
    """Bu andan (eksi gecikme) sonra değişen kayıtlar bu çekimde verilmez; bir sonraki çekimde gelir."""
    from datetime import timedelta
    return (datetime.now() - timedelta(seconds=DEGISIKLIK_GECIKME_SN)).strftime('%Y-%m-%d %H:%M:%S')


@bp.route('/degisiklikler')
def degisiklikler():
    """Kayıt değişiklikleri, (guncelleme, id) anahtar imleciyle: eklenen/güncellenen tam kayıtlar, silinenler (tombstone) ve
    yalnız onaylı anahtarda onayı kaldırılanlar (kapsam_disi). OFFSET yok: sayfalar arasında yazılan kayıt kaymaz, atlanmaz."""
    c = _panel().baglanti()
    limit = _tam_sayi('limit', 0, 1, 500) or _tam_sayi('adet', 200, 1, 500)
    imlec = _imlec_coz(request.args.get('sonra'))
    # 2.5.5 (L): personel süzgeci SQL'de değil burada uygulanır: penceredeki süzgeç dışı kayıtlar kapsam_disi ('personel_disi')
    # olarak yalnız numarayla bildirilir. Böylece personeli süzgeçten çıkan kayıt da istemciye ulaşır (geçmiş tutulmadan).
    personel = _personel_listesi()
    from . import personel_ozeti as po
    personel_kumesi = {'' if p == po.BOS_DEGER else p for p in personel}
    projeler, tumu, yalniz = _kapsam()
    kosul, par = ['guncelleme IS NOT NULL', 'guncelleme <= ?'], [_ufuk()]
    if not tumu:
        if not projeler:
            kosul.append('1=0')
        else:
            kosul.append('proje IN (%s)' % ','.join('?' * len(projeler))); par.extend(projeler)
    secili = _secili_projeler()
    if secili:
        kosul.append('proje IN (%s)' % ','.join('?' * len(secili))); par.extend(secili)
    if yalniz:
        # Hiç onaylanmamış (kt_zaman boş) bekleyen kayıt bu anahtara hiç görünmez; onayı kaldırılan kapsam_disi olarak gelir.
        kosul.append('(kt=1 OR kt_zaman IS NOT NULL)')
    if imlec:
        kosul.append('(guncelleme > ? OR (guncelleme = ? AND id > ?))'); par += [imlec[0], imlec[0], imlec[1]]
    rows = c.execute('SELECT k.*,(SELECT COUNT(*) FROM yorumlar y WHERE y.kayit_id=k.id) yorum_sayisi FROM kayitlar k WHERE '
                     + ' AND '.join(kosul) + ' ORDER BY guncelleme,id LIMIT ?', (*par, limit + 1)).fetchall()
    devam = len(rows) > limit
    rows = rows[:limit]
    eklenen, silinen, kapsam_disi = [], [], []
    for r in rows:
        if personel and po.kirp(_metin(r['personel'])) not in personel_kumesi:
            kapsam_disi.append({'id': r['id'], 'guncelleme': r['guncelleme'], 'neden': 'personel_disi'})
        elif r['silindi']:
            silinen.append({'id': r['id'], 'silme_zamani': r['silme_zamani'], 'guncelleme': r['guncelleme'], 'surum': r['surum']})
        elif yalniz and not r['kt']:
            kapsam_disi.append({'id': r['id'], 'guncelleme': r['guncelleme'], 'neden': 'onay_kaldirildi'})
        else:
            d = _kayit_json(r)
            for alan in DEGISIKLIK_EK_ALANLARI:
                d[alan] = _metin(r[alan]) if alan in r.keys() else None
            d['silindi'] = bool(d['silindi'])
            d['yorumlar'] = []
            eklenen.append(d)
    if eklenen:
        # Kaydın BÜTÜN yorumları kayıtla birlikte: kapsama sonradan giren kaydın (onaylanan, geri alınan, projesi değişen) onaydan
        # önce yazılmış yorumları /yorumlar id imlecinde çoktan geçilmiş olabilir; böylece hiçbiri kaybolmaz. Yeni yorum kaydın
        # guncelleme alanını ilerlettiği için kayıt yeniden gelir.
        sira = {d['id']: d for d in eklenen}
        for r in c.execute("SELECT id,kayit_id,kullanici,COALESCE(tur,'yorum') tur,metin,zaman,yanit_id FROM yorumlar WHERE kayit_id IN (%s) "
                           'ORDER BY id' % ','.join('?' * len(sira)), list(sira)):
            sira[r['kayit_id']]['yorumlar'].append({k: _metin(r[k]) for k in r.keys()})
    sonraki = _imlec_yap(rows[-1]['guncelleme'], rows[-1]['id']) if rows else (request.args.get('sonra') or '').strip()
    g.api_satir = len(rows)
    sonuc = dict(ok=True, eklenen_guncellenen=eklenen, silinenler=silinen, kapsam_disi=kapsam_disi, sonraki_imlec=sonraki,
                 devam=devam, adet=len(rows), gecikme_sn=DEGISIKLIK_GECIKME_SN)
    if personel:
        sonuc['suzgec'] = dict(personel=personel)
    return jsonify(sonuc)


@bp.route('/yorumlar')
def yorumlar_listesi():
    """Yorumlar yalnız eklenir (değişmez, silinmez): id imleci yeterli. Kapsam kayıt üzerinden (silinmiş kaydın yorumu yok)."""
    c = _panel().baglanti()
    sonra_id = _tam_sayi('sonra_id', 0, 0, 2 ** 62)
    limit = _tam_sayi('limit', 0, 1, 1000) or _tam_sayi('adet', 500, 1, 1000)
    kosul, par = _kapsam_sql('k')
    secili = _secili_projeler()
    if secili:
        kosul.append('k.proje IN (%s)' % ','.join('?' * len(secili))); par.extend(secili)
    rows = c.execute("SELECT y.id,y.kayit_id,y.kullanici,COALESCE(y.tur,'yorum') tur,y.metin,y.zaman,y.yanit_id FROM yorumlar y "
                     'JOIN kayitlar k ON k.id=y.kayit_id WHERE y.id > ? AND ' + ' AND '.join(kosul) + ' ORDER BY y.id LIMIT ?',
                     (sonra_id, *par, limit + 1)).fetchall()
    devam = len(rows) > limit
    rows = rows[:limit]
    g.api_satir = len(rows)
    return jsonify(ok=True, yorumlar=[{k: _metin(r[k]) for k in r.keys()} for r in rows],
                   sonraki_sonra_id=rows[-1]['id'] if rows else sonra_id, devam=devam, adet=len(rows))


def _katalog_etiketi(veri):
    import hashlib
    import json as _json
    return hashlib.sha1(_json.dumps(veri, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()[:20]


@bp.route('/projeler')
def projeler_listesi():
    from . import katalog
    projeler, tumu, _ = _kapsam()
    satirlar = [{'kod': p['code'], 'ad': p['label'], 'renk': p['color'], 'sira': p.get('sort_order', 0), 'aktif': bool(p['aktif'])}
                for p in katalog.list_projects(_panel().baglanti(), active_only=False) if tumu or p['code'] in projeler]
    g.api_satir = len(satirlar)
    veri = dict(ok=True, projeler=satirlar)
    return _etagli(veri, 'p' + _katalog_etiketi(veri))


@bp.route('/kategoriler')
def kategoriler_listesi():
    c = _panel().baglanti()
    projeler, tumu, _ = _kapsam()
    bagli = {}
    for r in c.execute('SELECT proje_code,kategori_code FROM proje_kategorileri WHERE aktif=1 ORDER BY sort_order,proje_code'):
        if tumu or r['proje_code'] in projeler:
            bagli.setdefault(r['kategori_code'], []).append(r['proje_code'])
    satirlar = []
    for r in c.execute('SELECT code,label,mode,aktif FROM kategoriler ORDER BY code'):
        if tumu or bagli.get(r['code']):
            satirlar.append({'kod': r['code'], 'ad': r['label'], 'mod': r['mode'], 'aktif': bool(r['aktif']), 'projeler': bagli.get(r['code'], [])})
    g.api_satir = len(satirlar)
    veri = dict(ok=True, kategoriler=satirlar)
    return _etagli(veri, 'c' + _katalog_etiketi(veri))


def _gorsel_bekleme():
    from . import gorsel as gorsel_modulu
    return gorsel_modulu.GORSEL_ISTEK_BEKLEME_SN


@bp.route('/gorsel/<int:kid>')
def gorsel(kid):
    if not g.api_anahtar['gorsel_izni']:
        raise _Red(403, 'Bu anahtarın görsel indirme izni yok. Panel yöneticisi anahtar kapsamında "Görsel indirme"yi açmalı.')
    row = _kapsamdaki_kayit(kid)
    panel = _panel()
    d = {k: _metin(row[k]) for k in row.keys()}
    if request.args.get('ikinci') == '1':
        d.update(gorsel_dosya=row['gorsel2_dosya'], link=row['gorsel2'], anahtar=str(row['anahtar'] or row['id']) + ':2')
    try:
        yol, _ = panel.COZUCU.gorsel_yolu(d, bekle=_gorsel_bekleme())
    except Exception:
        yol = None
    if not yol:
        raise _Red(404, 'Bu kaydın görseli yok ya da şu an alınamıyor.')
    if not panel.COZUCU.gecerli(yol):
        raise _Red(422, 'Kaydın görsel dosyası bozuk ya da görsel değil. Panel yöneticisine bildirin.')
    g.api_satir = 1
    try:
        return send_file(yol, conditional=True, download_name='kayit-%d%s' % (kid, Path(yol).suffix.lower() or '.jpg'))
    except FileNotFoundError:
        raise _Red(404, 'Bu kaydın görseli yok ya da şu an alınamıyor.')


# ------------------------------------------------------------------ SQL ucu

class SorguHatasi(Exception):
    def __init__(self, kod, mesaj, neden):
        super().__init__(mesaj)
        self.kod, self.mesaj, self.neden = kod, mesaj, neden


def tek_ifade(sql):
    """Tek SELECT ifadesi: sondaki tek ';' atılır; ';' sonrasında metin (yorum dahil) varsa reddedilir."""
    if not isinstance(sql, str):
        raise SorguHatasi(400, '"sql" alanı metin olmalı.', 'girdi')
    s = sql.strip()
    if not s:
        raise SorguHatasi(400, '"sql" alanı boş.', 'girdi')
    if len(s) > SQL_EN_UZUN or '\x00' in s:
        raise SorguHatasi(400, 'Sorgu çok uzun ya da geçersiz karakter içeriyor (en çok %d karakter).' % SQL_EN_UZUN, 'girdi')
    for i, ch in enumerate(s):
        if ch == ';' and sqlite3.complete_statement(s[:i + 1]):
            if s[i + 1:].strip():
                raise SorguHatasi(400, 'Tek bir SELECT ifadesi gönderin; noktalı virgülden sonra metin olamaz.', 'tek_ifade')
            s = s[:i].rstrip()
            break
    if not re.match(r'(?is)^(select|with|values)\b', s):
        raise SorguHatasi(400, 'Yalnız SELECT sorguları çalıştırılabilir (SELECT, WITH ya da VALUES ile başlamalı).', 'yalniz_select')
    return s


class Yetkilendirici:
    """sqlite3 authorizer: yalnız SELECT, FUNCTION (yasaklılar hariç) ve izinli READ. Diğer her şey SQLITE_DENY.

    READ kuralları:
      * ``main.<tablo>``: yalnız 5. argüman (en içteki görünüm) bu istekte rastgele adla kurulan iç görünümlerden biri ve
        tablo o görünümün izinli tablosu ise;
      * ``temp.<görünüm>``: yalnız kullanıcıya açılan dört görünüm ve iç görünümler.
    Böylece ``panel_kullanicilari``, ``ayarlar``, ``denetim``, ``tg_gelen``, ``sqlite_master``, PRAGMA tablo işlevleri vb. okunamaz."""

    def __init__(self, ic_kaynaklar, temp_adlari):
        self.ic_kaynaklar = ic_kaynaklar      # iç görünüm adı → izinli main tablo kümesi
        self.temp_adlari = frozenset(temp_adlari)
        self.cagri = 0
        self.red = 0

    def __call__(self, eylem, a1, a2, veritabani, kaynak):
        self.cagri += 1
        if eylem == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if eylem == sqlite3.SQLITE_FUNCTION:
            ad = str(a2 or '').lower()
            if ad in YASAK_FONKSIYONLAR or ad.startswith(YASAK_ONEKLER):
                self.red += 1
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        if eylem == sqlite3.SQLITE_READ:
            if veritabani == 'main' and kaynak in self.ic_kaynaklar and a1 in self.ic_kaynaklar[kaynak]:
                return sqlite3.SQLITE_OK
            if veritabani == 'temp' and a1 in self.temp_adlari:
                return sqlite3.SQLITE_OK
        self.red += 1
        return sqlite3.SQLITE_DENY


def _sql_liste(projeler):
    temiz = [p for p in projeler if aa.PROJE_RX.fullmatch(p)]
    return ','.join("'" + p + "'" for p in temiz)


def gorunumleri_kur(conn, projeler, tumu, yalniz_onayli):
    """Kapsamla süzülmüş TEMP görünümleri kurar (authorizer kurulmadan önce). (iç kaynaklar, temp adları) döndürür."""
    kosul = ['k.silindi=0']
    if not tumu:
        liste = _sql_liste(projeler)
        kosul.append('k.proje IN (%s)' % liste if liste else '1=0')
    if yalniz_onayli:
        kosul.append('k.kt=1')
    where = ' AND '.join(kosul)
    etiket = '_kp_' + secrets.token_hex(8)
    ic = {ad: etiket + '_' + ad for ad in SQL_GORUNUMLER}
    tanimlar = {
        'kayitlar': ('SELECT %s FROM main.kayitlar k WHERE %s' % (','.join('k.' + s for s in SQL_KAYIT_SUTUNLARI), where), {'kayitlar'}),
        'yorumlar': ('SELECT %s FROM main.yorumlar y JOIN main.kayitlar k ON k.id=y.kayit_id WHERE %s'
                     % (','.join('y.' + s for s in SQL_YORUM_SUTUNLARI), where), {'yorumlar', 'kayitlar'}),
        # 2.5.2: tüm projeler kapsamlı olmayan anahtar yalnız kapsamındaki projelere bağlı (etkin) kategorileri görür
        # (REST /api/v1/kategoriler ile aynı kural).
        'kategoriler': (('SELECT code,label,mode FROM main.kategoriler', {'kategoriler'}) if tumu else
                        ('SELECT DISTINCT c.code,c.label,c.mode FROM main.kategoriler c JOIN main.proje_kategorileri pk '
                         'ON pk.kategori_code=c.code AND pk.aktif=1 WHERE pk.proje_code IN (%s)' % (_sql_liste(projeler) or "''"),
                         {'kategoriler', 'proje_kategorileri'})),
        # 2.3.2-inc: tüm projeler kapsamlı anahtar dışında yalnız kapsamdaki kayıtları ekleyen Telegram kullanıcıları görünür.
        'tg_kullanicilar': (('SELECT u.id,u.username,u.first_name,u.onayli,u.engelli FROM main.tg_kullanicilar u' if tumu and not yalniz_onayli else
                             'SELECT u.id,u.username,u.first_name,u.onayli,u.engelli FROM main.tg_kullanicilar u WHERE u.id IN '
                             '(SELECT k.ekleyen_id FROM main.kayitlar k WHERE %s)' % where), {'tg_kullanicilar', 'kayitlar'}),
    }
    kaynaklar = {}
    for ad, (secim, tablolar) in tanimlar.items():
        conn.execute('CREATE TEMP VIEW "%s" AS %s' % (ic[ad], secim))
        conn.execute('CREATE TEMP VIEW "%s" AS SELECT * FROM temp."%s"' % (ad, ic[ad]))
        kaynaklar[ic[ad]] = frozenset(tablolar)
    return kaynaklar, set(SQL_GORUNUMLER) | set(ic.values())


def _hata_ozeti(error):
    metin = str(error).lower()
    if 'not authorized' in metin or 'authorization denied' in metin or 'prohibited' in metin or 'no such table' in metin:
        return SorguHatasi(403, 'Sorgu izin verilmeyen bir tabloya ya da işleme erişiyor. Yalnız kayitlar, yorumlar, kategoriler ve '
                                'tg_kullanicilar görünümleri okunabilir; yazma, PRAGMA, ATTACH ve özyinelemeli (RECURSIVE) sorgular kapalı.', 'yetki')
    if 'interrupted' in metin:
        return SorguHatasi(400, 'Sorgu %g saniyede bitmedi ve durduruldu. Süzgeç ekleyin ya da sorguyu sadeleştirin.' % SQL_SURE_SN, 'sure')
    if 'no such column' in metin:
        return SorguHatasi(400, 'Sorguda bilinmeyen bir sütun var. İzinli sütunlar için API_KULLANIM.md belgesine bakın.', 'sutun')
    if 'no such function' in metin:
        return SorguHatasi(400, 'Sorguda bilinmeyen bir işlev var.', 'islev')
    if 'syntax error' in metin or 'incomplete input' in metin or 'unrecognized token' in metin:
        return SorguHatasi(400, 'SQL söz dizimi hatalı. Sorguyu kontrol edin.', 'sozdizimi')
    if 'too big' in metin or 'too many' in metin:
        return SorguHatasi(400, 'Sorgu ya da sonuç değeri izin verilen boyutu aşıyor.', 'boyut')
    if 'binding' in metin or 'parameter' in metin:
        return SorguHatasi(400, 'Parametre sayısı sorgudaki ? sayısıyla uyuşmuyor.', 'parametre')
    return SorguHatasi(400, 'Sorgu çalıştırılamadı. Sorguyu kontrol edin.', 'diger')


def _golge_hata(sql, parametreler):
    """'no such column' hatasında şema varlığı sızmasın: sorgu yalnız dört izinli görünümün BOŞ kopyasını içeren bellek içi bir
    veritabanında derlenir (EXPLAIN, çalıştırılmaz). Orada tablo bulunamıyorsa kullanıcı izinli olmayan bir tabloya (var ya da yok)
    başvurmuştur → her durumda aynı 403. Yalnız izinli görünümlerde gerçekten olmayan sütun 400 'sutun' alır."""
    golge = sqlite3.connect(':memory:', isolation_level=None)
    try:
        golge.create_collation('UNICODE_NOCASE', lambda a, b: 0)
        for ad, sutunlar in (('kayitlar', SQL_KAYIT_SUTUNLARI), ('yorumlar', SQL_YORUM_SUTUNLARI), ('kategoriler', ('code', 'label', 'mode')),
                             ('tg_kullanicilar', ('id', 'username', 'first_name', 'onayli', 'engelli'))):
            golge.execute('CREATE TEMP TABLE "%s" (%s)' % (ad, ','.join('"%s"' % x for x in sutunlar)))
        bitis = time.monotonic() + 1.0
        golge.set_progress_handler(lambda: 1 if time.monotonic() > bitis else 0, 1000)
        golge.execute('EXPLAIN ' + sql, parametreler).fetchall()
    except sqlite3.Error as error:
        metin = str(error).lower()
        if 'no such table' in metin or 'no such column' not in metin:
            return _hata_ozeti(sqlite3.OperationalError('not authorized'))
        return _hata_ozeti(error)
    except Exception:
        return _hata_ozeti(sqlite3.OperationalError('not authorized'))
    finally:
        golge.close()
    return _hata_ozeti(sqlite3.OperationalError('not authorized'))


def _parametre_dogrula(parametreler):
    if parametreler is None:
        parametreler = []
    if not isinstance(parametreler, list) or len(parametreler) > SQL_EN_COK_PARAMETRE or any(
            p is not None and not isinstance(p, (str, int, float, bool)) for p in parametreler):
        raise SorguHatasi(400, '"parametreler" en çok %d öğelik bir liste olmalı (metin, sayı ya da null).' % SQL_EN_COK_PARAMETRE, 'parametre')
    temiz = []
    for p in parametreler:
        if isinstance(p, bool):
            p = int(p)
        elif isinstance(p, int) and not (-2 ** 63 <= p < 2 ** 63):
            raise SorguHatasi(400, 'Parametredeki tam sayı 64 bit aralığını aşıyor.', 'girdi')
        elif isinstance(p, float) and not math.isfinite(p):
            raise SorguHatasi(400, 'Parametrede NaN ya da sonsuz sayı kullanılamaz.', 'girdi')
        elif isinstance(p, str):
            try:
                p.encode('utf-8')
            except UnicodeError:
                raise SorguHatasi(400, 'Parametrede geçersiz (eşi olmayan vekil) karakter var.', 'girdi')
            if len(p) > SQL_DEGER_EN_UZUN:
                raise SorguHatasi(400, 'Metin parametresi en çok %d karakter olabilir.' % SQL_DEGER_EN_UZUN, 'boyut')
        temiz.append(p)
    return temiz


def _deger_boyutu(v):
    if isinstance(v, (str, bytes)):
        # JSON'da ASCII dışı karakter \uXXXX olarak (6 bayt) yazılır; üst sınır güvenli tarafta hesaplanır.
        return len(v) if isinstance(v, bytes) or v.isascii() else 6 * len(v)
    return 24


def sorgu_calistir(db_yolu, sql, parametreler, projeler, tumu, yalniz_onayli, sure_sn=None, en_cok=None, en_cok_bayt=None):
    """Authorizer'lı salt okunur bağlantıda sorgu. dict döndürür; hata → SorguHatasi.

    Sınırlar: süre (SQL_SURE_SN), satır (SQL_EN_COK_SATIR), toplam değer boyutu (SQL_EN_COK_BAYT), tek değer (SQL_DEGER_EN_UZUN).
    Satırlar tek tek alınır; sınırlardan biri dolunca durulur ve ``kesildi=True, neden='satir'|'boyut'`` döner."""
    sure_sn = SQL_SURE_SN if sure_sn is None else sure_sn
    en_cok = SQL_EN_COK_SATIR if en_cok is None else en_cok
    en_cok_bayt = SQL_EN_COK_BAYT if en_cok_bayt is None else en_cok_bayt
    sql = tek_ifade(sql)
    try:
        sql.encode('utf-8')
    except UnicodeError:
        raise SorguHatasi(400, 'Sorguda geçersiz (eşi olmayan vekil) karakter var.', 'girdi')
    parametreler = _parametre_dogrula(parametreler)
    uri = 'file:' + quote(str(Path(db_yolu).resolve())) + '?mode=ro'
    conn = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
    try:
        conn.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, SQL_DEGER_EN_UZUN)
        conn.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, SQL_EN_UZUN + 1000)
        conn.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
        conn.setlimit(sqlite3.SQLITE_LIMIT_VARIABLE_NUMBER, SQL_EN_COK_PARAMETRE)
        conn.create_collation('UNICODE_NOCASE', lambda a, b: (a.casefold() > b.casefold()) - (a.casefold() < b.casefold()))
        kaynaklar, temp_adlari = gorunumleri_kur(conn, projeler, tumu, yalniz_onayli)
        yetkili = Yetkilendirici(kaynaklar, temp_adlari)
        conn.set_authorizer(yetkili)
        # Öz denetim: authorizer gerçekten devrede mi? Ana tabloya doğrudan okuma reddedilmeli; reddedilmezse sorgu ÇALIŞTIRILMAZ.
        once = yetkili.red
        try:
            conn.execute('SELECT 1 FROM main.ayarlar LIMIT 1').fetchall()
            denetim_gecti = False
        except sqlite3.DatabaseError:
            denetim_gecti = yetkili.red > once
        if not denetim_gecti:
            raise RuntimeError('SQL yetkilendiricisi devrede değil; sorgu çalıştırılmadı.')
        bitis = time.monotonic() + sure_sn
        conn.set_progress_handler(lambda: 1 if time.monotonic() > bitis else 0, 1000)
        basla = time.perf_counter()
        satirlar, toplam, neden = [], 0, None
        try:
            # Kullanıcı ifadesi metin birleştirmeyle sarılmaz (kapanmamış /* ya da ')' ile dış sorgudan çıkış yok);
            # satır ve boyut sınırı aşağıdaki döngüde uygulanır. İlerleme işleyicisi döngü boyunca da etkindir.
            cur = conn.execute(sql, parametreler)
            for r in cur:
                if len(satirlar) >= en_cok:
                    neden = 'satir'
                    break
                toplam += sum(_deger_boyutu(v) for v in r)
                if toplam > en_cok_bayt:
                    neden = 'boyut'
                    break
                satirlar.append(r)
        except sqlite3.Error as error:
            if 'no such column' in str(error).lower():
                raise _golge_hata(sql, parametreler)
            raise _hata_ozeti(error)
        except (OverflowError, UnicodeError, ValueError):
            raise SorguHatasi(400, 'Sorgu ya da parametre değeri işlenemedi (çok büyük sayı ya da geçersiz karakter).', 'girdi')
        sutunlar = [d[0] for d in cur.description or []]
        satirlar = [[_metin(v) for v in r] for r in satirlar]
        sonuc = dict(sutunlar=sutunlar, satirlar=satirlar, satir_sayisi=len(satirlar), kesildi=neden is not None,
                     sure_ms=int((time.perf_counter() - basla) * 1000))
        if neden:
            sonuc['neden'] = neden
        return sonuc
    finally:
        conn.close()


def _sorgu_kapisi_al(ozet):
    """(None, None) ya da (neden, mesaj). Süreç genelinde en çok API_SORGU_ESZAMANLI, anahtar başına aynı anda 1 sorgu."""
    sinir = sorgu_eszamanli_siniri()
    with _SQL_KILIT:
        if _SQL_AKTIF.get(ozet):
            return 'es_zamanli_anahtar', 'Bu anahtarla zaten bir sorgu çalışıyor; o bitince yenisini gönderin.'
        if _SQL_TOPLAM[0] >= sinir:
            return 'es_zamanli', 'SQL sorgu kuyruğu dolu, birkaç saniye sonra deneyin.'
        _SQL_TOPLAM[0] += 1
        _SQL_AKTIF[ozet] = 1
    return None, None


def _sorgu_kapisi_birak(ozet):
    with _SQL_KILIT:
        _SQL_TOPLAM[0] = max(0, _SQL_TOPLAM[0] - 1)
        _SQL_AKTIF.pop(ozet, None)


@bp.route('/sorgu', methods=['POST'])
def sorgu():
    if not g.api_anahtar['sql_izni']:
        raise _Red(403, 'Bu anahtarın SQL sorgu izni yok. Panel yöneticisi anahtar kapsamında "SQL sorgusu"nu açmalı.')
    veri = request.get_json(silent=True)
    if not isinstance(veri, dict):
        raise _Red(400, 'Gövde JSON olmalı: {"sql": "SELECT …", "parametreler": […]}. Content-Type: application/json gönderin.')
    projeler, tumu, yalniz = _kapsam()
    ozet = g.api_anahtar['ozet']
    neden, mesaj = _sorgu_kapisi_al(ozet)
    if neden:
        resp = _hata(429, mesaj, neden=neden)
        resp.headers['Retry-After'] = str(SQL_RETRY_AFTER)
        return resp
    try:
        sonuc = sorgu_calistir(_panel().AYAR['DB'], veri.get('sql'), veri.get('parametreler'), projeler, tumu, yalniz)
    except SorguHatasi as error:
        raise _Red(error.kod, error.mesaj, neden=error.neden)
    finally:
        _sorgu_kapisi_birak(ozet)
    g.api_satir = sonuc['satir_sayisi']
    return jsonify(ok=True, **sonuc)
