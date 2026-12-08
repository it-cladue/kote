"""Kanıt Paneli sunucu sürümü. Canlı Excel/OneDrive/Gyazo bağımlılığı yok."""
import io
import json
import os
import re
import secrets
import sys
import time
import unicodedata
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit
from flask import Flask, g, request, session, redirect, url_for, render_template, jsonify, abort, send_file, flash
from werkzeug.routing import IntegerConverter
from flask.sessions import SecureCookieSessionInterface
from werkzeug.datastructures import MultiDict
from werkzeug.exceptions import SecurityError
from functools import wraps
from PIL import Image, UnidentifiedImageError
from . import db, yetki, kullanicilar, gorsel, bot_yonetim, api, api_anahtarlari, personel_ozeti, erisim, hatirlatma
from . import iki_adim, qr_svg, teknik_yuzey
from .settings import AYAR, ROOT

SURUM = '2.6.2'
secret_path = Path(AYAR['BOT_KLASOR']) / 'session.key'
secret = os.getenv('SESSION_SECRET')
if not secret:
    try:
        fd = os.open(secret_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, 'w') as f:
            f.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    secret = secret_path.read_text().strip()
if len(secret) < 32:
    raise RuntimeError('SESSION_SECRET en az 32 karakter olmalı.')
app = Flask(__name__)
SQLITE_EN_BUYUK_TAMSAYI=2**63-1

class _SinirliTamsayi(IntegerConverter):
    """2.5.2: <int:...> yol parçası SQLite INTEGER sınırına (2**63-1) uyar ve en çok 19 hane olur. Daha büyük bir kimlik
    (ör. /kayit/99999999999999999999) veritabanına hiç gitmeden 404 alır; böylece OverflowError → 500 ve İşlem Geçmişi'ne
    'Sunucu hatası' satırı yazılmaz. Eksi sayılar zaten eşleşmez (signed=False)."""
    regex=r'\d{1,19}'
    def __init__(self,map,fixed_digits=0,min=None,max=SQLITE_EN_BUYUK_TAMSAYI,signed=False):
        super().__init__(map,fixed_digits=fixed_digits,min=min,max=max,signed=signed)

def _kimlik(v):
    """2.5.2: formdan / sorgudan gelen kayıt, cihaz, anahtar, arşiv kimliği → int. SQLite sınırı dışında (eksi ya da 2**63-1'den
    büyük) ya da sayı değilse ValueError (veritabanına gitmeden; OverflowError → 500 olmasın)."""
    m=str(v if v is not None else '').strip()
    if not m.isascii() or not m.isdigit() or len(m)>19 or int(m)>SQLITE_EN_BUYUK_TAMSAYI:raise ValueError('geçersiz kimlik')
    return int(m)

app.url_map.converters['int']=_SinirliTamsayi  # rotalar eklenmeden önce: panel, api, talep, kilit, kisiler … hepsi
app.json.ensure_ascii=False
app.json.mimetype='application/json; charset=utf-8'  # 2.5.4: Windows PowerShell 5.1 (Invoke-RestMethod) ve eski istemciler Türkçe karakteri doğru çözsün
app.secret_key = secret
CEREZSIZ_UCLAR=('static','saglik')

class _CerezsizOturum(SecureCookieSessionInterface):
    """Sağlık denetimi ve statik dosyalar oturum çerezi yazmaz (kalıcı oturum tazelemesi dahil)."""
    def save_session(self,app,session,response):
        if request.endpoint in CEREZSIZ_UCLAR and not session.modified:
            return None
        if request.path.startswith('/api/'):
            return None  # 2.3.2: API yanıtları hiçbir koşulda oturum çerezi yazmaz
        return super().save_session(app,session,response)

app.session_interface=_CerezsizOturum()
# SESSION_SECRET döndürme: yeni anahtar SESSION_SECRET'a, eskisi SESSION_SECRET_ESKI'ye (virgülle birden çok) yazılır;
# eski anahtarla imzalı oturumlar doğrulanmaya devam eder, yeni imzalar yeni anahtarla atılır. 1-2 gün sonra eskisi silinir.
_eski_anahtarlar=[x.strip() for x in os.getenv('SESSION_SECRET_ESKI','').split(',') if len(x.strip())>=32]
if _eski_anahtarlar: app.config['SECRET_KEY_FALLBACKS']=_eski_anahtarlar
# Host başlığı sahteciliği (request.url_root ile üretilen bağlantılar): GUVENILEN_HOSTLAR=panel.alan.com,217.156.123.36
# Boşsa denetim yapılmaz (mevcut davranış). Doluysa 127.0.0.1 ve localhost kendiliğinden eklenir ki /saglik kontrolleri kırılmasın.
_hostlar=[h.strip().lower() for h in os.getenv('GUVENILEN_HOSTLAR','').split(',') if h.strip()]
if _hostlar: app.config['TRUSTED_HOSTS']=list(dict.fromkeys(_hostlar+['127.0.0.1','localhost']))
MUTLAK_OTURUM_SN=24*3600  # Kayan 12 saatlik süreye ek mutlak üst sınır: girişten 24 saat sonra yeniden giriş.
secure = str(AYAR['HTTPS']).lower() in ('1','true')
EN_BUYUK_ISTEK=12*1024*1024  # Flask gövde sınırı (12 MB yükleme); waitress sınırı calistir() içinde bunun biraz üstünde tutulur.
# HTTPS'te __Host- ön eki: çerez yalnız bu kaynaktan, Secure ve Path=/ ile yazılabilir; aynı IP'nin 80/443'ündeki başka site yazamaz.
app.config.update(SESSION_COOKIE_NAME='__Host-kanit_session' if secure else 'kanit_session', SESSION_COOKIE_HTTPONLY=True,
                  SESSION_COOKIE_SECURE=secure, SESSION_COOKIE_SAMESITE='Lax',
                  PERMANENT_SESSION_LIFETIME=timedelta(hours=12),
                  MAX_CONTENT_LENGTH=EN_BUYUK_ISTEK)
# 2.4.1: iki adımlı doğrulamanın "bu cihazda sorma" çerezi (oturum çerezinden ayrı; HttpOnly, HTTPS'te Secure + __Host-).
CIHAZ_CEREZI='__Host-kanit_cihaz' if secure else 'kanit_cihaz'
# Kurulumu zorunlu olup bitirmemiş hesabın açabileceği uçlar (kurulum sayfası, çıkış, geçici şifre değişimi, giriş adımları).
IKI_ADIM_SERBEST={'iki_adim','cikis','sifre_degistir','giris','giris_dogrulama','static','saglik'}
# 2.4.0: GYAZO_PROXY / DIS_GORSEL_PROXY panelden değiştirildiyse (veritabanı) açılışta o değer kullanılır (app/ayarlar.py).
from . import ayarlar as _calisma_ayarlari
COZUCU = gorsel.GorselCozucu(_calisma_ayarlari.birlesik(AYAR), AYAR['ONBELLEK'])

def simdi():
    return db.simdi()

def baglanti():
    if 'conn' not in g:
        g.conn = db.baglan(AYAR['DB'])
    return g.conn

@app.teardown_appcontext
def close_connection(error=None):
    c = g.pop('conn',None)
    if c:
        c.close()

def _all_project_info():
    from . import katalog
    if 'project_info' not in g:
        items=katalog.list_projects(baglanti(),active_only=False)
        known={p['code'] for p in items}
        for row in baglanti().execute('SELECT DISTINCT proje FROM kayitlar'):
            # Elle girilmiş küçük harfli/bilinmeyen kodlar ayrı bir çip olmasın: büyük harfe çevrilip tekilleştirilir.
            code=(row['proje'] or '').strip().upper()
            if code and code not in known:
                known.add(code); items.append(dict(code=code,label=code,color='#64748b',aktif=0,revision=0))
        g.project_info=items
    return g.project_info

def renk(proje):
    return next((p['color'] for p in _all_project_info() if p['code']==proje),'#64748b')


def metin_rengi(value):
    try:
        h=value.lstrip('#'); r,gg,b=(int(h[i:i+2],16) for i in (0,2,4))
        return '#111111' if .299*r+.587*gg+.114*b>150 else '#ffffff'
    except (ValueError,AttributeError):
        return '#ffffff'

def projeler():
    return [p['code'] for p in _all_project_info()]

def _allowed():
    return yetki.izinli_projeler(g.yk,projeler())

def _tanimsiz_projeleri_ayikla(selected,allowed):
    """2.6.0-S5: bütün projeleri gören yöneticide (süperadmin/sahip) tanımsız proje kodu yetki sorunu değildir: süzgeçten
    düşer, base.html uyarı şeridi çıkar (Bekleyen ve Çıktı da yok sayar). Proje kullanıcısında tanımsız ve yetkisiz proje
    ayırt edilmez (hangi projelerin var olduğu sızmasın): ikisi de 403 kalır (liste olduğu gibi döner)."""
    if not (g.get('yk') and g.yk.get('admin') and set(allowed)>=set(projeler())):return list(selected)
    tanimsiz=[p for p in dict.fromkeys(selected) if p and p not in allowed]
    if tanimsiz:g.tanimsiz_projeler=list(dict.fromkeys((g.get('tanimsiz_projeler') or [])+tanimsiz))
    return [p for p in selected if p not in tanimsiz]

def _tanimsiz_proje_dosya_hatasi():
    """2.6.0-S5 (inceleme): dosya uçlarında (Excel/CSV) uyarı şeridi gösterilecek sayfa yok; tanımsız proje sessizce düşerse
    dosya bütün projeleri kapsar ve kullanıcı onu istediği projenin dosyası sanar. Bu uçlarda 400 ve açık ileti döner."""
    t=g.get('tanimsiz_projeler')
    return ('Tanımsız proje: %s. Dosya indirilmedi; proje süzgecini düzeltip yeniden deneyin.' % ', '.join(t)) if t else None

def _explicit_projects(args,allowed):
    """Kullanicinin acikca sectigi projeler; bos/'hepsi' degerleri yok sayilir (bos = tum yetkili)."""
    selected=[str(p).strip().upper() for p in args.getlist('proje') if str(p).strip() and str(p).strip().lower()!='hepsi']
    selected=_tanimsiz_projeleri_ayikla(selected,allowed)  # 2.6.0-S5
    if any(p not in allowed for p in selected):abort(403)
    return list(dict.fromkeys(selected))

def _selected_projects(args,allowed):
    selected=_explicit_projects(args,allowed)
    return selected or list(allowed)

def _gizli_kayit_sql(alias='',projeler_listesi=None,sol_birlesim=False):
    """2.3.1 ONAYSIZ_GORUNUM=gizle: kullanıcının kt yetkisi olmayan projelerde onaysız/silinmiş kayıtları dışlayan ortak koşul.
    (sql, params) döndürür; kural uygulanmıyorsa ('', []). Liste, sayaçlar, kategori, denetim/son işlemler ve bildirim akışı aynı yardımcıyı kullanır.
    sol_birlesim=True: LEFT JOIN'de kayıt satırı olmayan (k NULL) satırlar korunur.
    2.5.6 (M): proje kullanıcısının kategori kapsamı (_kapsam_kayit_sql) da bu koşula eklenir; böylece bu yardımcıyı kullanan
    her yer (liste, sayaçlar, kategori seçenekleri, rapor, bildirimler, son işlemler, zil damgası) kapsam dışı kaydı görmez."""
    parcalar,par=[],[]
    if _onaysiz_modu()=='gizle':
        kt_yok=_kt_yok(projeler_listesi if projeler_listesi is not None else _allowed())
        if kt_yok:
            a=(alias+'.') if alias else ''
            sql='NOT (%sproje IN (%s) AND (%skt=0 OR %ssilindi=1))' % (a,','.join('?'*len(kt_yok)),a,a)
            if sol_birlesim:sql='(%sid IS NULL OR %s)' % (a,sql)
            parcalar.append(sql);par.extend(kt_yok)
    k_sql,k_par=_kapsam_kayit_sql(alias,sol_birlesim)
    if k_sql:parcalar.append(k_sql);par.extend(k_par)
    return ' AND '.join(parcalar),par

def _kapsam_kayit_sql(alias='',sol_birlesim=False):
    """2.5.6 (M): TEK kategori kapsamı yardımcısı — (sql, params); kapsamı olmayan hesapta ('', []). Kural
    kategori_baslik.kapsam_sql'dedir (Kayıtlar süzgeciyle aynı başlık eşlemesi). Bekleyen onaylar, ekleyen profili, Excel kontrolü
    ve kişiler sayfası bunu doğrudan; diğer her yer _gizli_kayit_sql üzerinden kullanır."""
    yk=g.get('yk')
    if not yetki.kapsamli_mi(yk):return '',[]
    from . import kategori_baslik as _kb
    return _kb.kapsam_sql(yk,_kb.baslik_haritasi(baglanti()),alias,sol_birlesim)

def _kayit_kapsamda(r):
    """2.5.6 (M): kayıt (proje, kategori, kategori_code) hesabın kategori kapsamında mı? Kapsamsız hesapta her zaman True."""
    yk=g.get('yk')
    if not yetki.kapsamli_mi(yk):return True
    try:kayit=dict(r)
    except (TypeError,ValueError):kayit=r
    kapsam=yetki.kategori_kapsami(yk,kayit.get('proje'))
    if kapsam is None:return True
    from . import kategori_baslik as _kb
    return _kb.baslik_haritasi(baglanti()).baslik(kayit.get('kategori'),kayit.get('kategori_code')) in kapsam

def _kapsam_notu(projeler_listesi):
    """2.5.6 (M): Kayıtlar sayfasındaki tek satırlık bilgi: kapsamı olan her gösterilen proje için 'OF projesinde yalnız şu
    kategorileri görüyorsunuz: DDS, Manuel kayıt.' (kapsamsız hesapta ya da gösterilen projelerde kapsam yoksa None)."""
    from . import kategori_baslik as _kb
    if not yetki.kapsamli_mi(g.get('yk')): return None
    sira={_kb.MANUEL:1,_kb.BOS:2}
    parcalar=[]
    for p in projeler_listesi or ():
        k=yetki.kategori_kapsami(g.yk,p)
        if k is None: continue
        adlar=sorted(k,key=lambda x:(sira.get(x,0),str(x).casefold()))
        parcalar.append('%s projesinde %s' % (p,('yalnız şu kategorileri görüyorsunuz: '+', '.join(adlar)+'.') if adlar else 'hiçbir kategoriyi görmüyorsunuz (kategori yetkinizdeki kategoriler pasif).'))
    return ' '.join(parcalar) or None

def _kapsam_basligi_izinli(projeler_listesi,baslik):
    """2.5.6 (M): başlık (katalog adı / 'Manuel kayıt' / '(boş)') verilen projelerden en az birinde kapsamda mı?"""
    return any(yetki.kategori_izinli(g.yk,p,baslik) for p in projeler_listesi) if projeler_listesi else True

def _scoped_categories(codes):
    from . import katalog
    if not codes:return []
    names=set()
    for code in codes:
        names.update(r['label'] for r in katalog.list_categories(baglanti(),project_code=code,active_only=True))
    places=','.join('?' for _ in codes)
    gizli_sql,gizli_par=_gizli_kayit_sql('',codes)
    names.update(r[0] for r in baglanti().execute("SELECT DISTINCT kategori FROM kayitlar WHERE proje IN ("+places+") AND kategori IS NOT NULL AND kategori<>''"+(' AND '+gizli_sql if gizli_sql else ''),[*codes,*gizli_par]))
    return sorted(names,key=str.casefold)

def _kategori_secenekleri(codes):
    """2.5.1 (H): Kayıtlar / Çıktı süzgecindeki kategori seçenekleri: [{deger, ad, katalog}] — seçili projelerin katalog adları,
    kayıtlarda geçen diğer katalog başlıkları, 'Manuel kayıt' ve '(boş)'. Ham yazımlar ayrı seçenek değildir (app/kategori_baslik.py)."""
    from . import kategori_baslik as _kb
    if not codes: return []
    out=_kb.secenekler(baglanti(),list(codes),_gizli_kayit_sql('',list(codes)),_kb.baslik_haritasi(baglanti()))
    return _kapsam_secenek_suz(out,codes)

def _kapsam_secenek_suz(secenekler,codes):
    """2.5.6 (M): kategori süzgeci seçeneklerinden ({deger, ad, ...}) kapsam dışı başlıkları çıkarır (kapsamsız hesapta aynen)."""
    from . import kategori_baslik as _kb
    if not yetki.kapsamli_mi(g.get('yk')): return secenekler
    return [s for s in secenekler if _kapsam_basligi_izinli(list(codes),_kb.deger_adi(s['deger']))]

def _kategori_secili(secenekler,deger,codes=()):
    """Seçili değer seçeneklerde yoksa (eski bağlantıdaki ham yazım) gösterilecek ad; varsa ya da değer boşsa None."""
    from . import kategori_baslik as _kb
    if not deger or any(s['deger']==deger for s in secenekler): return None
    if yetki.kapsamli_mi(g.get('yk')) and codes:
        # 2.5.6 (M): eski bağlantıdaki kategori hesabın kapsamı dışındaysa "yok" değil "yetkiniz dışında" denir.
        baslik=_kb.deger_adi(deger) if deger in (_kb.BOS_DEGER,_kb.MANUEL_DEGER) else _kb.baslik_haritasi(baglanti()).baslik(deger,None)
        if not _kapsam_basligi_izinli(list(codes),baslik): return (baslik if deger in (_kb.BOS_DEGER,_kb.MANUEL_DEGER) else deger)+' (kategori yetkiniz dışında)'
    if deger in (_kb.BOS_DEGER,_kb.MANUEL_DEGER): return _kb.deger_adi(deger)
    if any(_kb.anahtar(k)==_kb.anahtar(deger) for k in _scoped_categories(list(codes))):
        return deger+' (kayıttaki yazım · '+_kb.MANUEL+')'
    return deger+' (seçili projelerde yok)'

def url_filtre(endpoint,**ek):
    args=request.args.to_dict(flat=False)
    for k,v in ek.items(): args[k]=[str(v)]
    return url_for(endpoint,**args)


def url_degistir(**kw):
    args=request.args.to_dict(flat=False); args.pop('s',None)
    for k,v in kw.items():
        if v is None or v=='': args.pop(k,None)
        else: args[k]=list(v) if isinstance(v,(list,tuple)) else [str(v)]
    if 'ac' not in args: args.pop('yorum',None)  # derin bağlantının yorum vurgusu sekme/sayfa bağlantılarına taşınmaz
    return url_for(request.endpoint or 'kayitlar',**args)

def ip():
    return request.remote_addr

def _gunluk_ip(value):
    return re.sub(r'[^0-9a-fA-F.:]','',str(value or ''))[:45] or '-'

def guvenlik_gunlugu(olay,kullanici=None,ip_adresi=None):
    """fail2ban'ın okuyabileceği sabit biçimde tek satır (stderr → journald):
    kanit-web GIRIS_HATA ip=1.2.3.4 kullanici=ad | GIRIS_SINIR ip=... | GIRIS_KILIT ip=... kullanici=... | CSRF_HATA ip=... kullanici=...
    Kullanıcı adı yalnız süzgeci geçiyorsa yazılır; aksi hâlde '-' (satır sonu/boşluk enjeksiyonu olmaz)."""
    satir='kanit-web '+re.sub(r'[^A-Z_]','',str(olay))+' ip='+_gunluk_ip(ip_adresi if ip_adresi is not None else ip())
    if kullanici is not None:
        satir+=' kullanici='+(kullanici if kullanici_adi_gecerli(kullanici) else '-')
    try:print(satir,file=sys.stderr,flush=True)
    except Exception:pass

def _guvenli_yol(hedef):
    """Yalnız site içi mutlak yol. Tarayıcılar ve urlsplit sekme/satır sonu karakterlerini SİLER ('/\\t/evil' → '//evil'),
    bu yüzden kontrol karakteri ve ters bölü reddedilir; şema veya host içeren hedef kabul edilmez."""
    hedef=str(hedef or '')
    if not hedef or len(hedef)>2000 or re.search(r'[\x00-\x1f\x7f\\]',hedef):return '/'
    p=urlsplit(hedef)
    if p.scheme or p.netloc or not p.path.startswith('/') or p.path.startswith('//'):return '/'
    return hedef

OTURUM_MESAJI='Oturumunuz sona erdi; başka bir cihazdan çıkış yapıldı, yetkileriniz güncellendi veya şifreniz değişti. Lütfen yeniden giriş yapın.'
SURE_MESAJI='Oturum süreniz doldu; güvenlik için girişten 24 saat sonra yeniden giriş istenir. Lütfen yeniden giriş yapın.'

def _sonraki_hedef():
    """Giriş sonrası dönülecek adres: sorgu dizesi korunur, yalnız site içi yol kabul edilir."""
    if request.method not in ('GET','HEAD'):return '/'
    target=(request.full_path if request.query_string else request.path).rstrip('?')
    return _guvenli_yol(target)

def _oturum_dustu_yaniti():
    """Yetki/şifre değişince düşen oturum: XHR'a JSON 401, sayfaya açıklamalı giriş yönlendirmesi."""
    if _json_bekleniyor():
        return jsonify(ok=False,hata='Oturumunuz sona erdi, sayfayı yenileyin.',kod=401,oturum=False,giris=url_for('giris',neden='oturum')),401
    return redirect(url_for('giris',neden='oturum',sonraki=_sonraki_hedef()))

def _host_hatasi(error=None):
    """GUVENILEN_HOSTLAR dışındaki Host başlığı: URL kurucu yok, şablon (url_for) kullanılamaz; sade Türkçe 400."""
    from flask import make_response
    resp=make_response('<!doctype html><html lang="tr"><meta charset="utf-8"><title>Geçersiz istek</title>'
                       '<p>Bu adres (Host başlığı) panel için tanımlı değil. Paneli tanımlı adresinden açın; sorun sürerse yöneticinize bildirin.</p>',400)
    resp.headers['Content-Type']='text/html; charset=utf-8'
    return resp

app.register_error_handler(SecurityError,_host_hatasi)
app.register_blueprint(api.bp)  # 2.3.2: /api/v1/* (Bearer anahtar; oturum/CSRF yok)

@app.before_request
def before():
    g.k=None;g.oturum_dustu=False;g.csp_nonce=secrets.token_urlsafe(16)
    if isinstance(getattr(request,'routing_exception',None),SecurityError):
        # Güvenilmeyen Host: oturum/CSRF akışına girmeden sade 400 (url_for çağrıları 500 üretirdi).
        g.yk=yetki.coz('');return _host_hatasi(request.routing_exception)
    if not request.path.startswith('/api/'):
        # 2.4.0: erişim sınırı (IP izin listesi) — /giris dahil her panel adresi; statik dosyalar ve sunucunun kendisinden
        # gelen doğrudan istekler muaf (ayrıntı: app/erisim.py). API kendi listesini api.py'de uygular.
        red=_erisim_denetimi()
        if red is not None:
            g.yk=yetki.coz('');return red
    if request.endpoint in CEREZSIZ_UCLAR:
        # Sağlık denetimi ve statik dosyalar oturum çerezi üretmez.
        g.yk=yetki.coz('');return None
    if request.path.startswith('/api/'):
        # 2.3.2: API oturum çerezini okumaz/yazmaz, CSRF uygulanmaz; kimlik api.py'de Bearer anahtarla. Eşleşmeyen yol → JSON 404/405.
        g.yk=yetki.coz('');return api.yol_hatasi()
    if session.get('kad'):
        row=baglanti().execute('SELECT * FROM panel_kullanicilari WHERE kullanici_adi=?',(session['kad'],)).fetchone();u=dict(row) if row else None
        gz=session.get('gz')
        suresi_gecerli=isinstance(gz,int) and 0<=time.time()-gz<MUTLAK_OTURUM_SN
        if u and u['aktif'] and session.get('sv')==u['session_version'] and suresi_gecerli:
            g.k=u
        else:
            # Yetki/şifre değişti, hesap kapandı ya da 24 saatlik mutlak süre doldu: işaret, zil yoklaması ya da ikinci sekme
            # tarafından tüketilmesin diye yeni bir giriş yapılana kadar oturumda kalır (giriş sayfası görülmesi işareti silmez).
            # 'sure' yalnız gz alanı okunabildiğinde: gz olmayan (2.3 öncesi) çerez '24 saat doldu' değil genel açıklamayı alır.
            neden='sure' if (u and u['aktif'] and session.get('sv')==u['session_version'] and isinstance(gz,int) and not suresi_gecerli) else 'degisti'
            session.clear();session['dustu']=1;session['dustu_zaman']=simdi();session['dustu_neden']=neden;g.oturum_dustu=True
    elif session.get('dustu'):
        g.oturum_dustu=True
    g.yk=yetki.coz(g.k['yetki'] if g.k else '')
    # 2.5.6 (M): proje kullanıcısının kategori kapsamı her istekte veritabanından yüklenir (değişiklik oturumu düşürmeden geçerli).
    if g.k and not g.yk.get('admin'):kullanicilar.kategori_kapsami_yukle(baglanti(),g.k['kullanici_adi'],g.yk)
    session.setdefault('csrf',secrets.token_hex(24))
    # 2.4.1: politika iki adımlı doğrulamayı zorunlu kılıyor ve hesap henüz kurmadıysa yalnız kurulum sayfası açılır
    # (geçici şifre önce değiştirilir). Sahip kendi kurulum sayfasına her zaman ulaşır; acil durumda sunucuda 2fa-sifirla.
    # 2.4.2: zorunlu_mu önce hesabın kendi ayarına (iki_adim_zorunlu 1/0) bakar; g.k her istekte veritabanından okunur.
    g.iki_adim_kilit=bool(g.k and not g.k['sifre_degistir'] and not iki_adim.acik_mi(g.k) and iki_adim.zorunlu_mu(g.k,conn=baglanti()))
    # /sifre yalnız geçici şifre değişimi için serbest; o durumda bu kilit zaten devrede değil, kurulum bekleyen hesap /sifre'yi açamaz.
    if g.iki_adim_kilit and (request.endpoint not in IKI_ADIM_SERBEST or request.endpoint=='sifre_degistir'):
        if _json_bekleniyor():
            return jsonify(ok=False,hata='Önce iki adımlı doğrulamayı kurun.',kod=403,iki_adim=url_for('iki_adim')),403
        return redirect(url_for('iki_adim'))
    if g.k and request.endpoint in yetki.SAHIP_GEREKLI_EYLEMLER and not g.yk.get('sahip') and not g.k['sifre_degistir']:
        # 2.4.0: yalnız sahibe açık uçlar (sahip_gerekli süsleyicisi ve başka modüllerin eklediği uç adları).
        abort(403)
    if request.method in ('POST','PUT','PATCH','DELETE'):
        if not g.k and request.endpoint not in ('giris','giris_dogrulama'):
            # Oturumu olmayan her gönderim CSRF kontrolünden ÖNCE açıklamalı yanıt alır:
            # XHR'a JSON 401, sayfa gönderimine /giris?neden=oturum (çıkış isteği doğrudan giriş sayfasına).
            if request.endpoint=='cikis':return redirect(url_for('giris'))
            return _oturum_dustu_yaniti()
        token=request.form.get('csrf') or request.headers.get('X-CSRF','')
        if not secrets.compare_digest(token,session.get('csrf','')):
            if g.k:_csrf_hatasi_kaydet()
            abort(400,'Geçersiz CSRF. Sayfayı yenileyin.')

def _erisim_denetimi():
    """İzin listesi dışındaki adrese sade 403 sayfası; dakikada IP başına bir 'erisim_red' satırı. Liste boşsa hiçbir şey yapmaz."""
    try:
        c=baglanti();izinli,adres=erisim.panel_izinli(c,request)
    except Exception as hata:
        # Ayar okunamazsa (ör. veritabanı kilidi) panel kapanmaz; durum stderr'e yazılır.
        print('Erişim sınırı okunamadı: '+type(hata).__name__,file=sys.stderr,flush=True);return None
    if izinli:return None
    erisim.red_kaydet(c,adres,request.method+' '+request.path)
    guvenlik_gunlugu('ERISIM_RED')
    from flask import make_response
    if _json_bekleniyor():
        resp=jsonify(ok=False,hata='Bu adresten erişim izinli değil (IP: '+str(adres or '?')+').',kod=403,neden='ip_izinsiz');resp.status_code=403
    else:
        resp=make_response(erisim.red_sayfasi(adres),403);resp.headers['Content-Type']='text/html; charset=utf-8'
    return resp

def _csrf_hatasi_kaydet():
    """Oturumlu kullanıcıdan geçersiz CSRF: denetime 'csrf_hata' (IP+kullanıcı başına dakikada en çok 1) ve stderr satırı."""
    try:
        c=baglanti();esik=(datetime.now()-timedelta(minutes=1)).strftime('%Y-%m-%d %H:%M:%S')
        son=c.execute("SELECT 1 FROM denetim WHERE islem='csrf_hata' AND ip=? AND kullanici=? AND zaman>? LIMIT 1",(ip(),g.k['kullanici_adi'],esik)).fetchone()
        if not son:
            db.denetim_yaz(c,g.k['kullanici_adi'],'csrf_hata',ip=ip(),sonuc='uyari',hedef_turu='hesap',hedef_id=g.k['kullanici_adi'],aciklama=(request.method+' '+request.path)[:200])
            guvenlik_gunlugu('CSRF_HATA',g.k['kullanici_adi'])
    except Exception:
        pass

@app.after_request
def headers(response):
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['X-Frame-Options']='SAMEORIGIN'
    response.headers['Referrer-Policy']='same-origin'
    if not (request.path.startswith('/api/') and g.get('api_etag_onbellek')):  # 2.5.0 (E): ETag'li API JSON'u 'private, no-cache' kalır
        response.headers['Cache-Control']='private, no-store' if request.endpoint!='static' else 'public, max-age=3600'
    # Satır içi <script> etiketleri şablonlarda nonce taşır; style= öznitelikleri için 'unsafe-inline' zorunlu.
    # Görseller yerel vekilden (/gorsel, /kucuk, /arsiv/gorsel) ve data: ikonlarından gelir; dış görsel doğrudan gösterilmez.
    # Bozuk görsel yer tutucusu kendi CSP'sini taşır (setdefault onu korur).
    response.headers.setdefault('Content-Security-Policy',"default-src 'self'; script-src 'self' 'nonce-"+g.get('csp_nonce','')+"'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; font-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'self'; object-src 'none'")
    response.headers['Permissions-Policy']='camera=(), microphone=(), geolocation=(), payment=(), usb=()'
    response.headers['Cross-Origin-Opener-Policy']='same-origin'
    if secure:
        # includeSubDomains bilinçli olarak YOK: aynı IP/alan altında Plesk'te başka site var.
        response.headers['Strict-Transport-Security']='max-age=31536000'
    return response

@app.context_processor
def context():
    allowed=_allowed() if g.get('k') else []
    info=[p for p in _all_project_info() if p['code'] in allowed] if allowed else []
    safe_user={a:b for a,b in (g.get('k') or {}).items() if a not in kullanicilar.GIZLI_HESAP_ALANLARI}  # 2.6.0 (R): şifreli kopya da şablona gitmez
    return dict(k=safe_user if g.get('k') else None,yk=g.get('yk'),renk=renk,metin_rengi=metin_rengi,
                url_degistir=url_degistir,url_filtre=url_filtre,csrf=session.get('csrf',''),projeler=lambda:allowed,
                proje_renkleri={p['code']:p['color'] for p in info},proje_bilgileri=info,
                izin=lambda p,e:yetki.izin(g.yk,p,e),simdi=simdi,SURUM=SURUM,csp_nonce=g.get('csp_nonce',''),
                rol_adi=yetki.rol_etiketi(g.get('yk')) if g.get('k') else '',
                # 2.5.0: teknik yüzey yalnız sahibe (yetki.teknik_mi); şablonlarda {% if teknik %}.
                teknik=bool(g.get('k') and yetki.teknik_mi(g.get('yk'))),rol_alt_adi=yetki.rol_alt_etiketi(g.get('yk')) if g.get('k') else '',
                kanit_ekle_olur=bool(_ekleme_projeleri()) if g.get('k') else False,
                iki_adim_kilit=bool(g.get('iki_adim_kilit')),iki_adim_acik=iki_adim.acik_mi(g.get('k')),
                tanimsiz_projeler=g.get('tanimsiz_projeler') or [])  # 2.6.0-S5: base.html uyarı şeridi


def giris_gerekli(f):
    @wraps(f)
    def wrapper(*a,**kw):
        if not g.k:
            if g.get('oturum_dustu'):return _oturum_dustu_yaniti()
            if _json_bekleniyor():return jsonify(ok=False,hata='Giriş gerekli; sayfayı yenileyip yeniden giriş yapın.',kod=401,giris=url_for('giris',neden='oturum')),401
            return redirect(url_for('giris',sonraki=_sonraki_hedef()))
        if g.k['sifre_degistir'] and request.endpoint not in ('sifre_degistir','cikis'):
            return redirect(url_for('sifre_degistir'))
        return f(*a,**kw)
    return wrapper

def admin_gerekli(f):
    @giris_gerekli
    @wraps(f)
    def wrapper(*a,**kw):
        if not g.yk['admin']: abort(403,description=YONETIM_403)  # 2.6.0-S5: proje yetkisi istemek bu sayfayı açmaz
        return f(*a,**kw)
    return wrapper

# 2.6.0-S5: yönetim sayfalarının 403 metni (handle_error bu açıklamayı olduğu gibi gösterir)
YONETIM_403='Bu sayfa yalnız süperadmin ve sistem sahibine açıktır. Erişim gerekiyorsa sistem sahibine başvurun.'

def sahip_gerekli(f):
    """2.4.0: yalnız sahip (süperadminin üstü). Ucu yetki.SAHIP_GEREKLI_EYLEMLER kümesine de ekler; before() orada da denetler."""
    @admin_gerekli
    @wraps(f)
    def wrapper(*a,**kw):
        if not g.yk.get('sahip'): abort(403)
        return f(*a,**kw)
    yetki.SAHIP_GEREKLI_EYLEMLER.add(f.__name__)
    return wrapper

def kullanici_adi_gecerli(ad):
    return bool(re.fullmatch(r'[a-z0-9_.]{1,40}',ad or ''))

@app.route('/giris',methods=['GET','POST'])
def giris():
    hata=None
    if request.method=='POST':
        ad=request.form.get('kullanici','').strip().lower()
        c=baglanti()
        # IP bazlı kalıcı sınır; bilinmeyen kullanıcı adlarıyla da aşılmaz.
        count=_ip_hata_sayisi(c)
        if count>=20:
            guvenlik_gunlugu('GIRIS_SINIR')
            return render_template('giris.html',hata='Çok fazla giriş denemesi. 15 dakika bekleyin.'),429
        u,hata=kullanicilar.dogrula(AYAR,ad,request.form.get('sifre',''),ip=ip())
        if u:
            hedef=_guvenli_yol(request.args.get('sonraki','/'))
            if iki_adim.acik_mi(u):
                # 2.4.1: güvenilen cihaz (ayrı çerez) kodu atlar; değilse kısa ömürlü, tek kullanımlık ön işaretle kod adımına.
                if iki_adim.cihaz_gecerli(c,u['kullanici_adi'],request.cookies.get(CIHAZ_CEREZI),ip()):
                    _oturum_ac(c,u,'güvenilen cihaz: doğrulama kodu sorulmadı');return redirect(hedef)
                numara=iki_adim.on_giris_olustur(c,u['kullanici_adi'],u['session_version'],hedef)
                session.clear();session['ia']=numara;session['csrf']=secrets.token_hex(24)
                return redirect(url_for('giris_dogrulama'))
            _oturum_ac(c,u)
            return redirect(hedef)
        # Denetime yazılan ad süzgeci geçmeli: yanlış kutuya yazılan parola ya da rastgele metin İşlem Geçmişi'ne düşmez.
        gunluk_ad=ad if kullanici_adi_gecerli(ad) else '[geçersiz ad]'
        db.denetim_yaz(c,gunluk_ad,'giris_hata',ip=ip())
        if count+1>=20: db.denetim_yaz(c,gunluk_ad,'giris_sinir',ip=ip(),sonuc='uyari',hedef_turu='hesap',hedef_id=ip(),aciklama='IP 15 dakikada 20 hatalı denemeye ulaştı')
        hesap=kullanicilar.bul(AYAR,ad) if kullanici_adi_gecerli(ad) else None
        guvenlik_gunlugu('GIRIS_KILIT' if kullanicilar.kilitli_mi(hesap) else 'GIRIS_HATA',ad)
        time.sleep(.3)
    if not kullanicilar.var_mi(AYAR):
        hata='Henüz panel hesabı oluşturulmadı. Sunucuda python -m app.cli admin-ekle komutunu çalıştırın.'
    # Düşme işareti burada silinmez; başarılı giriş session.clear() ile temizler. Böylece ikinci sekme de açıklamayı görür.
    dustu=bool(session.get('dustu'))
    bilgi=None
    if request.method=='GET' and not g.k:
        if dustu:bilgi=SURE_MESAJI if session.get('dustu_neden')=='sure' else OTURUM_MESAJI
        elif request.args.get('neden')=='oturum':bilgi='Oturumunuz sona erdi. Lütfen yeniden giriş yapın.'
    return render_template('giris.html',hata=hata,bilgi=bilgi)

def _ip_hata_sayisi(c):
    """IP başına 15 dakikalık hatalı deneme sayısı (parola + 2.4.1 doğrulama kodu); bilinmeyen adlarla da aşılmaz."""
    return c.execute("SELECT COUNT(*) FROM denetim WHERE islem IN ('giris_hata','2fa_hata') AND ip=? AND zaman>?",
                     (ip(),(datetime.now()-timedelta(minutes=15)).strftime('%Y-%m-%d %H:%M:%S'))).fetchone()[0]

def _oturum_ac(c,u,aciklama=None):
    """Tam oturum: eski oturum (ve varsa iki adımlı ön işaret) silinir, yeni CSRF ve giriş zamanı yazılır."""
    session.clear(); session.permanent=True
    session.update(kad=u['kullanici_adi'],sv=u['session_version'],csrf=secrets.token_hex(24),gz=int(time.time()))
    db.denetim_yaz(c,u['kullanici_adi'],'giris',ip=ip(),aciklama=aciklama)

IKI_ADIM_SURE_MESAJI='Doğrulama adımının süresi doldu (5 dakika). Güvenlik için kullanıcı adı ve şifreyle yeniden başlayın.'

@app.route('/giris/dogrulama',methods=['GET','POST'])
def giris_dogrulama():
    """2.4.1: parola doğru → 6 haneli kod ya da kurtarma kodu. Ön işaret tam oturum değildir (bkz. app/iki_adim.py)."""
    c=baglanti();numara=session.get('ia');veri=iki_adim.on_giris_al(c,numara)
    if g.k and not veri:return redirect(url_for('ana'))
    if not veri:
        session.pop('ia',None)
        flash(IKI_ADIM_SURE_MESAJI if numara else 'Önce kullanıcı adı ve şifrenizle giriş yapın.')
        return redirect(url_for('giris'))
    ad=veri['ad'];u=kullanicilar.bul(AYAR,ad)
    if not u or not u['aktif'] or u['session_version']!=veri.get('sv') or not iki_adim.acik_mi(u):
        iki_adim.on_giris_sil(c,numara);session.clear();flash(OTURUM_MESAJI);return redirect(url_for('giris'))
    guven=iki_adim.guven_gun(c);hata=None;durum=200
    kalan_sn=max(0,int(iki_adim.ON_GIRIS_SN-(time.time()-float(veri.get('zaman',0)))))
    if request.method=='POST':
        if _ip_hata_sayisi(c)>=20:
            guvenlik_gunlugu('GIRIS_SINIR');iki_adim.on_giris_sil(c,numara);session.clear()
            return render_template('giris.html',hata='Çok fazla giriş denemesi. 15 dakika bekleyin.'),429
        if kullanicilar.kilitli_mi(u):
            iki_adim.on_giris_sil(c,numara);session.clear()
            return render_template('giris.html',hata='Çok fazla hatalı doğrulama kodu; hesap geçici olarak kilitlendi. %d dakika sonra yeniden deneyin ya da yöneticinize başvurun.' % kullanicilar.KILIT_DAKIKA),429
        # Kilit + sayım + kod denetimi tek işlemde (paralel isteklerle sınır aşılamaz); yukarıdaki iki denetim yalnız hızlı yol.
        tur=iki_adim.kod_dene(c,ad,request.form.get('kod',''),ip(),kullanicilar.KILIT_DAKIKA,ip_sinir=20)
        if tur=='ip_sinir':
            guvenlik_gunlugu('GIRIS_SINIR');iki_adim.on_giris_sil(c,numara);session.clear()
            return render_template('giris.html',hata='Çok fazla giriş denemesi. 15 dakika bekleyin.'),429
        if tur=='kilitli':
            iki_adim.on_giris_sil(c,numara);session.clear()
            return render_template('giris.html',hata='Çok fazla hatalı doğrulama kodu; hesap geçici olarak kilitlendi. %d dakika sonra yeniden deneyin ya da yöneticinize başvurun.' % kullanicilar.KILIT_DAKIKA),429
        if tur in ('totp','kurtarma'):
            iki_adim.on_giris_sil(c,numara)
            _oturum_ac(c,u,'iki adımlı doğrulama: '+('kurtarma kodu' if tur=='kurtarma' else 'uygulama kodu'))
            yanit=redirect(_guvenli_yol(veri.get('sonraki') or '/'))
            if request.form.get('guven')=='1' and guven>0:
                belirtec=iki_adim.cihaz_ekle(c,ad,guven,ip(),request.headers.get('User-Agent'))
                yanit.set_cookie(CIHAZ_CEREZI,belirtec,max_age=guven*86400,path='/',secure=secure,httponly=True,samesite='Lax')
            if tur=='kurtarma':
                kalan=iki_adim.kalan_kurtarma(c,ad)
                flash('Kurtarma koduyla girdiniz; %d kod kaldı.%s' % (kalan,' Kodlarınız azaldı: "İki adımlı doğrulama" sayfasından yeni kurtarma kodları üretin.' if kalan<=iki_adim.KURTARMA_UYARI_ESIGI else ''))
            return yanit
        kilit=tur=='kilit'
        guvenlik_gunlugu('GIRIS_KILIT' if kilit else 'IKI_ADIM_HATA',ad)
        time.sleep(.3)
        if kilit:
            iki_adim.on_giris_sil(c,numara);session.clear()
            return render_template('giris.html',hata='Çok fazla hatalı doğrulama kodu; hesap %d dakika kilitlendi.' % kullanicilar.KILIT_DAKIKA),429
        hata='Kod doğrulanamadı. Uygulamadaki güncel 6 haneli kodu ya da bir kurtarma kodunu girin. Kalan deneme: %d.' % max(0,iki_adim.KOD_DENEME-iki_adim.son_hatalar(c,ad))
    return render_template('giris_kod.html',hata=hata,guven_gun=guven,kalan_sn=kalan_sn,kullanici_adi=ad,sahip_hesap=yetki.sahip_mi(u['yetki'])),durum

@app.route('/cikis',methods=['POST'])
def cikis():
    if g.k:
        # İmzalı çerez sunucuda tutulmaz; sürüm artırılmadan eski çerez 12 saat daha geçerli kalır.
        c=baglanti()
        with db.transaction(c):
            c.execute('UPDATE panel_kullanicilari SET session_version=session_version+1 WHERE id=?',(g.k['id'],))
            db.denetim_yaz(c,g.k['kullanici_adi'],'cikis',ip=ip(),hedef_turu='hesap',hedef_id=g.k['kullanici_adi'])
    session.clear()
    return redirect(url_for('giris'))

SIFRE_HATA_SINIRI=5;SIFRE_BEKLEME_DK=10

@app.route('/sifre',methods=['GET','POST'])
@giris_gerekli
def sifre_degistir():
    hata=None
    if request.method=='POST':
        ad=g.k['kullanici_adi'];eski=request.form.get('eski','');s=request.form.get('yeni','');c=baglanti()
        # Mevcut parola denemeleri giriş kilidini ETKİLEMEZ (oturum zaten açık); ayrı küçük sayaç: 10 dakikada 5 hata → bekleme.
        esik=(datetime.now()-timedelta(minutes=SIFRE_BEKLEME_DK)).strftime('%Y-%m-%d %H:%M:%S')
        hatalar=c.execute("SELECT COUNT(*) FROM denetim WHERE islem='sifre_hata' AND kullanici=? AND zaman>?",(ad,esik)).fetchone()[0]
        if hatalar>=SIFRE_HATA_SINIRI:
            hata='Çok fazla hatalı deneme; %d dakika sonra tekrar deneyin. Giriş hesabınız kilitlenmedi.' % SIFRE_BEKLEME_DK
        elif not kullanicilar.parola_dogru(AYAR,ad,eski):
            hata='Mevcut şifreniz yanlış.'  # 2.6.0-S5: arayüzde tek terim: şifre
            db.denetim_yaz(c,ad,'sifre_hata',ip=ip(),hedef_turu='hesap',hedef_id=ad)
            time.sleep(.3)
        elif kullanicilar.parola_politikasi(ad,s,eski): hata=kullanicilar.parola_politikasi(ad,s,eski)
        elif s!=request.form.get('yeni2'): hata='Yeni şifreler aynı değil.'
        else:
            u=kullanicilar.guncelle(AYAR,g.k['kullanici_adi'],sifre=s,sifre_degistir=0)
            session['sv']=u['session_version']
            db.denetim_yaz(baglanti(),g.k['kullanici_adi'],'sifre_degisti',ip=ip())
            flash('Şifre değiştirildi.'); return redirect(url_for('ana'))
    return render_template('sifre.html',hata=hata)

def _iki_adim_parola(ad,sifre):
    """İki adımlı doğrulama sayfasında mevcut parola denetimi (/sifre ile aynı küçük sayaç; giriş kilidine dokunmaz)."""
    c=baglanti();esik=(datetime.now()-timedelta(minutes=SIFRE_BEKLEME_DK)).strftime('%Y-%m-%d %H:%M:%S')
    if c.execute("SELECT COUNT(*) FROM denetim WHERE islem='sifre_hata' AND kullanici=? AND zaman>?",(ad,esik)).fetchone()[0]>=SIFRE_HATA_SINIRI:
        raise ValueError('Çok fazla hatalı şifre denemesi; %d dakika sonra tekrar deneyin.' % SIFRE_BEKLEME_DK)  # 2.6.0-S5: şifre terimi
    if not kullanicilar.parola_dogru(AYAR,ad,sifre):
        db.denetim_yaz(c,ad,'sifre_hata',ip=ip(),hedef_turu='hesap',hedef_id=ad);time.sleep(.3)
        raise ValueError('Mevcut şifreniz yanlış.')  # 2.6.0-S5

IKI_ADIM_KAPAT_KILIT='Çok fazla hatalı doğrulama kodu; hesap geçici olarak kilitlendi. %d dakika sonra yeniden deneyin. İki adımlı doğrulama açık kaldı.' % kullanicilar.KILIT_DAKIKA

@app.route('/profil/iki-adim',methods=['GET','POST'],endpoint='iki_adim')
@giris_gerekli
def iki_adim_sayfasi():
    """2.4.1: iki adımlı doğrulama (Google Authenticator vb.) kurulumu, kurtarma kodları, güvenilen cihazlar, kapatma."""
    c=baglanti();ad=g.k['kullanici_adi'];hata=None;kurtarma=None;durum=200
    u=kullanicilar.bul(AYAR,ad);acik=iki_adim.acik_mi(u);zorunlu=iki_adim.zorunlu_mu(u,conn=c)
    if request.method=='POST':
        op=request.form.get('islem','')
        try:
            if op=='baslat':
                if acik:_iki_adim_parola(ad,request.form.get('sifre',''))  # yeniden kurulum: oturum çalınmışsa anahtar değiştirilemesin
                iki_adim.bekleyen_sil(c,ad);iki_adim.bekleyen_al(c,ad,olustur=True)
                return redirect(url_for('iki_adim')+'#kurulum')
            elif op=='iptal':
                iki_adim.bekleyen_sil(c,ad);flash('Kurulum iptal edildi; hesabınızda değişiklik olmadı.');return redirect(url_for('iki_adim'))
            elif op=='etkinlestir':
                sir=iki_adim.bekleyen_al(c,ad)
                if not sir and acik:
                    # Kurtarma kodları sayfası yenilendi (form yeniden gönderildi): kurulum zaten tamam, yanıltıcı hata verme.
                    flash('İki adımlı doğrulama zaten açık; kurtarma kodları yalnız bir kez gösterilir (gerekirse yenilerini üretin).')
                    return redirect(url_for('iki_adim'))
                if not sir:raise ValueError('Kurulum süresi doldu (15 dakika). "İki adımlı doğrulamayı aç" düğmesine yeniden basın; uygulamaya yeni anahtarı ekleyin.')
                kurtarma=[iki_adim.kurtarma_goster(k) for k in iki_adim.etkinlestir(c,ad,sir,request.form.get('kod',''),ad,ip())]
                if acik:session['sv']=kullanicilar.bul(AYAR,ad)['session_version']  # 2.5.2: yeniden kuran oturumda kalır, öbürleri kapanır
            elif op=='kapat':
                if not acik:raise ValueError('İki adımlı doğrulama zaten kapalı.')
                if zorunlu:raise ValueError('Yönetici kararıyla iki adımlı doğrulama hesabınız için zorunlu; kapatılamaz. Telefon değiştirdiyseniz "Yeniden kur"u kullanın.')
                if kullanicilar.kilitli_mi(u) or iki_adim.son_hatalar(c,ad)>=iki_adim.KOD_DENEME:
                    raise ValueError(IKI_ADIM_KAPAT_KILIT)
                _iki_adim_parola(ad,request.form.get('sifre',''))
                # Giriş adımıyla aynı sınır: 5 dakikada 5 hatalı kod → hesap kilidi; kilitliyken kod hiç denenmez.
                tur=iki_adim.kod_dene(c,ad,request.form.get('kod',''),ip(),kullanicilar.KILIT_DAKIKA)
                if tur=='kilitli':raise ValueError(IKI_ADIM_KAPAT_KILIT)
                if tur not in ('totp','kurtarma'):
                    guvenlik_gunlugu('GIRIS_KILIT' if tur=='kilit' else 'IKI_ADIM_HATA',ad);time.sleep(.3)
                    raise ValueError(IKI_ADIM_KAPAT_KILIT if tur=='kilit' else 'Doğrulama kodu ya da kurtarma kodu hatalı. Kalan deneme: %d.' % max(0,iki_adim.KOD_DENEME-iki_adim.son_hatalar(c,ad)))
                iki_adim.kapat(c,ad,ad,ip());flash('İki adımlı doğrulama kapatıldı; güvenilen cihazlar ve kurtarma kodları silindi.')
                return redirect(url_for('iki_adim'))
            elif op=='kurtarma_yenile':
                _iki_adim_parola(ad,request.form.get('sifre',''))
                kurtarma=[iki_adim.kurtarma_goster(k) for k in iki_adim.kurtarma_yenile(c,ad,ad,ip())]
            elif op=='cihaz_kaldir':
                try:cid=_kimlik(request.form.get('id',''))
                except ValueError:raise ValueError('Cihaz bulunamadı.')
                flash('Cihaz kaldırıldı; o tarayıcıda bir sonraki girişte kod sorulur.' if iki_adim.cihaz_kaldir(c,ad,cid,ad,ip()) else 'Cihaz zaten kaldırılmıştı.')
                return redirect(url_for('iki_adim')+'#cihazlar')
            elif op=='cihazlar_kaldir':
                n=iki_adim.cihazlari_kaldir(c,ad,ad,ip());flash('%d güvenilen cihaz kaldırıldı.' % n);return redirect(url_for('iki_adim')+'#cihazlar')
            else:abort(400)
        except ValueError as e:
            hata=str(e);durum=400
        u=kullanicilar.bul(AYAR,ad);acik=iki_adim.acik_mi(u)
    sir=iki_adim.bekleyen_al(c,ad)
    kurulum=None
    if sir and not kurtarma:
        uri=iki_adim.otpauth_uri(ad,sir)
        kurulum=dict(sir=sir,gruplu=iki_adim.sir_grupla(sir),uri=uri,qr=qr_svg.svg(uri,baslik='İki adımlı doğrulama QR kodu'))
    return render_template('iki_adim.html',acik=acik,zorunlu=zorunlu,kurulum=kurulum,kurtarma=kurtarma,hata=hata,
                           kalan=iki_adim.kalan_kurtarma(c,ad) if acik else 0,esik=iki_adim.KURTARMA_UYARI_ESIGI,
                           cihazlar=iki_adim.cihazlar(c,ad) if acik else [],guven_gun=iki_adim.guven_gun(c),
                           kurulum_tarihi=(u or {}).get('iki_adim_tarih'),sunucu_epoch=int(time.time()),
                           sunucu_saati=datetime.now().strftime('%H:%M:%S'),politika=iki_adim.politika(c)),durum

def durum_bilgisi():
    c=baglanti(); raw=db.ayar_al(c,'son_ice_aktarim')
    return {'son_ice_aktarim':json.loads(raw) if raw else None,'bot':bot_yonetim.bot_calisiyor_mu(AYAR),
            'log_son':db.ayar_al(c,'son_degisiklik'),'kuyruk_bekleyen':0,'bekleyen_islem':0,
            'surum':SURUM,'veritabani':'SQLite WAL','gorsel_klasor':'Özel yerel arşiv','paylasim_modu':False}

def _acik_sorular(allowed):
    """Bana yöneltilmiş ve henüz yanıtlanmamış soru sayısı (yalnız izinli projeler)."""
    if not allowed:return 0
    places=','.join('?' for _ in allowed)
    k_sql,k_par=_kapsam_kayit_sql('k')  # 2.5.6 (M)
    return baglanti().execute('''SELECT COUNT(*) FROM yorumlar y JOIN kayitlar k ON k.id=y.kayit_id
        WHERE y.tur='soru' AND y.alici=? AND k.proje IN ('''+places+''')'''+(' AND '+k_sql if k_sql else '')+'''
        AND NOT EXISTS (SELECT 1 FROM yorumlar r WHERE r.yanit_id=y.id)''',(g.k['kullanici_adi'],*allowed,*k_par)).fetchone()[0]

def _son_islemler(allowed,limit=10):
    """İşlem Geçmişi ile aynı kapsam kuralı: süperadmin her şeyi, admin yalnız izinli kayıt hareketlerini görür."""
    from .guvenli_log import log_row
    if g.yk['admin']:where,params='1=1',[]
    elif allowed:where,params='k.proje IN ('+','.join('?' for _ in allowed)+')',list(allowed)
    else:return []
    if not yetki.teknik_mi(g.yk):
        # 2.5.0: teknik işlem kayıtları (erişim engeli, CSRF, ayar, yedek, API anahtarı...) yalnız sahibe (teknik_yuzey.py).
        teknik_sql,teknik_par=teknik_yuzey.sql_disla('d.islem');where+=' AND '+teknik_sql;params=[*params,*teknik_par]
    gizli_sql,gizli_par=_gizli_kayit_sql('k',allowed,sol_birlesim=True)
    if gizli_sql:where+=' AND '+gizli_sql;params=[*params,*gizli_par]
    rows=[]
    # Kullanıcının kendi "okundu" hareketleri akışı doldurmasın; İşlem Geçmişi'nde görünmeye devam eder.
    for row in baglanti().execute("SELECT d.*,k.id record_id FROM denetim d LEFT JOIN kayitlar k ON k.anahtar=d.anahtar WHERE "+where+" AND d.islem<>'bildirim_okundu' ORDER BY d.id DESC LIMIT ?",[*params,limit]):
        item=log_row(row)
        if item.get('proje') and item['proje'] not in allowed and not g.yk['admin']:continue
        rows.append(item)
    return rows

# Ana sayfa "Son işlemler" cümle biçimi. Kodlar: panel.py, bot.py, bot_yonetim.py, katalog.py, kullanicilar.py, yetki.py,
# discussion.py, donusum_isleri.py, bildirim_gecmisi.py içindeki denetim_yaz çağrıları.
ISLEM_ADLARI={'giris':'Giriş yaptı','giris_hata':'Hatalı giriş denemesi','onayla':'Kaydı onayladı','onay_kaldir':'Onayı kaldırdı','duzenle':'Kaydı düzenledi','sil':'Kaydı sildi','geri_al':'Kaydı geri aldı','yorum_ekle':'Yorum yazdı','soru_yonelt':'Soru yöneltti','yanit_ekle':'Yanıt verdi','gyazo_istek':'Gyazo dönüşümü istedi','disa_aktar':'Excel çıktısı aldı','dosya_kontrol':'Dosya kontrolü yaptı','kullanici_ekle':'Kullanıcı ekledi','kullanici_guncelle':'Kullanıcıyı güncelledi','kilit_ac':'Hesap kilidini açtı','sifre_degisti':'Şifresini değiştirdi','cikis':'Çıkış yaptı','giris_kilit':'Hesap kilitlendi','giris_sinir':'IP giriş sınırına ulaştı','sifre_hata':'Hatalı mevcut şifre','csrf_hata':'Geçersiz CSRF gönderimi','arsiv_esle':'Arşiv görseli eşledi','beklenen_proje':'Beklenen projeyi atadı','yeni_kayit':'Yeni kanıt ekledi','sunucu_hata':'Sunucu hatası',
 'bildirim_okundu':'Bildirimleri okudu','ice_aktar':'İçe aktarım yaptı','yetki_kanonik':'Yetki tanımı düzeltildi',
 'telegram_kayit':'Telegram ile kanıt ekledi','bot_kayit':'Telegram ile kanıt ekledi','panel_kanit_ekle':'Panelden kanıt ekledi','telegram_onay':'Telegram botuna şifreyle giriş yaptı','telegram_admin_giris':'Telegram botuna yönetici olarak giriş yaptı','telegram_admin_giris_hata':'Telegram botunda yönetici parolasını yanlış girdi','telegram_engel':'Telegram botunda engellendi','telegram_eski_buton':'Telegram botunda eski düğmeye bastı','telegram_yanlis_adim_butonu':'Telegram botunda yanlış adımda düğmeye bastı',
 'bot_bakim_ac':'Bakım modunu açtı','bot_bakim_kapat':'Bakım modunu kapattı','bot_bakim':'Bakım modunu değiştirdi','bot_onayla':'Telegram kullanıcısını onayladı','bot_onay_kaldir':'Telegram onayını kaldırdı','bot_engelle':'Telegram kullanıcısını engelledi','bot_engel_kaldir':'Telegram engelini kaldırdı','bot_tam_sifirla':'Telegram kullanıcısını tam sıfırladı','bot_oturum_temizle':'Bot oturumunu temizledi','bot_kontrol':'Botu duraklattı / sürdürdü','bot_yedek':'Veritabanı yedeği aldı','bot_inbox_tekrar':'Bekleyen bot mesajlarını yeniden denedi','bot_kategori_kaydet':'Bot kategorisini kaydetti','bot_kategori_sil':'Bot kategorisini pasife aldı','bot_kategori_yayinla':'Bot kategorilerini yayınladı',
 'katalog_proje_kaydet':'Proje tanımını kaydetti','katalog_kategori_kaydet':'Kategori tanımını kaydetti',
 'gyazo_link_guncelle':'Gyazo bağlantısını güncelledi','gyazo_link_yerel_korundu':'Gyazo bağlantısı eklenmedi, yerel görsel korundu',
 'hatirlatma_uret':'Onay bekleyenler için hatırlatma bildirimi üretti',
 'api_anahtar_olustur':'API anahtarı oluşturdu','api_anahtar_iptal':'API anahtarını iptal etti','rapor_aktar':'Personel raporunu indirdi'}
# İşlem Geçmişi tablosu için kısa ad biçimi.
DENETIM_ADLARI={'giris':'Giriş','giris_hata':'Hatalı giriş','onayla':'Onay','onay_kaldir':'Onay kaldırma','duzenle':'Düzenleme','sil':'Silme','geri_al':'Geri alma','yorum_ekle':'Yorum','soru_yonelt':'Soru','yanit_ekle':'Yanıt','gyazo_istek':'Gyazo isteği','disa_aktar':'Excel çıktısı','dosya_kontrol':'Dosya kontrolü','kullanici_ekle':'Kullanıcı ekleme','kullanici_guncelle':'Kullanıcı güncelleme','kilit_ac':'Kilit açma','sifre_degisti':'Şifre değişimi','cikis':'Çıkış','giris_kilit':'Hesap kilidi','giris_sinir':'IP giriş sınırı','sifre_hata':'Hatalı mevcut şifre','csrf_hata':'Geçersiz CSRF gönderimi','arsiv_esle':'Arşiv eşleme','beklenen_proje':'Beklenen proje','yeni_kayit':'Yeni kanıt','bildirim_okundu':'Bildirim okundu','sunucu_hata':'Sunucu hatası','ice_aktar':'İçe aktarım','yetki_kanonik':'Yetki düzeltme',
 'katalog_proje_kaydet':'Proje kaydı','katalog_kategori_kaydet':'Kategori kaydı',
 'telegram_kayit':'Telegram ile kanıt','bot_kayit':'Telegram ile kanıt','panel_kanit_ekle':'Panelden kanıt','telegram_onay':'Telegram: şifreyle giriş','telegram_admin_giris':'Telegram: yönetici girişi','telegram_admin_giris_hata':'Telegram: yönetici parolası hatası','telegram_engel':'Telegram: engellendi','telegram_eski_buton':'Telegram: eski düğme','telegram_yanlis_adim_butonu':'Telegram: yanlış adım düğmesi',
 'bot_onayla':'Bot: kullanıcı onayı','bot_onay_kaldir':'Bot: onay kaldırma','bot_engelle':'Bot: engelleme','bot_engel_kaldir':'Bot: engel kaldırma','bot_tam_sifirla':'Bot: tam sıfırlama','bot_oturum_temizle':'Bot: oturum temizleme','bot_bakim':'Bot: bakım modu','bot_bakim_ac':'Bot: bakım modu açıldı','bot_bakim_kapat':'Bot: bakım modu kapatıldı','bot_kontrol':'Bot: duraklat/sürdür','bot_yedek':'Bot: veritabanı yedeği','bot_inbox_tekrar':'Bot: tekrar deneme','bot_kategori_kaydet':'Bot: kategori kaydı','bot_kategori_sil':'Bot: kategori pasife','bot_kategori_yayinla':'Bot: kategori yayını',
 'gyazo_link_guncelle':'Gyazo bağlantısı','gyazo_link_yerel_korundu':'Gyazo: yerel görsel korundu','hatirlatma_uret':'Hatırlatma bildirimi',
 'api_anahtar_olustur':'API anahtarı oluşturma','api_anahtar_iptal':'API anahtarı iptali','rapor_aktar':'Personel raporu çıktısı'}

ISLEM_ADLARI['tg_duzeltme']='Telegram kaydını düzeltti';DENETIM_ADLARI['tg_duzeltme']='Telegram: kayıt düzeltme'  # 2.4.0 (Takım C)
ISLEM_ADLARI.update(reddet='Kaydı reddetti',red_kaldir='Reddi geri aldı');DENETIM_ADLARI.update(reddet='Red',red_kaldir='Red geri alma')  # 2.6.3
ISLEM_ADLARI.update(iki_adim.ISLEM_ADLARI);DENETIM_ADLARI.update(iki_adim.DENETIM_ADLARI)  # 2.4.1: iki adımlı doğrulama
# 2.6.0-S5 (S5-04): İşlem Geçmişi etiketlerinde de panel hesabı için 'şifre' (sifre_degisti, sifre_hata; alan adı parola_degisti → 'Şifre').
def islem_adi(code,adlar=None):
    """Sözlükte olmayan kod ham yazılmaz; alt çizgiler boşluğa çevrilir (kod ikinci kez basılmaz)."""
    code=str(code or '')
    return (adlar or ISLEM_ADLARI).get(code) or code.replace('_',' ')

def _onay_metni(value):
    return 'onaylı' if str(value or '').strip().lower() in ('1','true','onayli','onaylı') else 'bekliyor'

# 2.6.0-S2 (S2-06): dosya çıktısı işlemlerinin 'biçim:sayı' değeri → (ad, sayı birimi).
DENETIM_CIKTI_ADLARI={'rapor_aktar':('Rapor dosyası','kişi'),'denetim_aktar':('İşlem Geçmişi dosyası','satır')}

def _denetim_ayrinti(item):
    """İşlem Geçmişi "Ayrıntı" sütunu: kt/silindi gibi 0/1 değerleri okunur metne çevrilir.
    Dönüş: (satırlar, açılır-kapanır mı). Serbest eski/yeni değerleri "Önceki / yeni" olarak katlanır."""
    code=str(item.get('islem') or '');eski=item.get('eski');yeni=item.get('yeni')
    if code in ('onayla','onay_kaldir'):return ['Onay: '+_onay_metni(eski)+' → '+_onay_metni(yeni)],False
    if code in ('sil','geri_al'):return ['Silindi' if code=='sil' else 'Geri alındı'],False
    if code in ('reddet','red_kaldir'):  # 2.6.3: neden İşlem Geçmişi'nin Açıklama sütununda da durur
        if code=='reddet':
            neden=item.get('aciklama')
            return ['Reddedildi'+(' · Neden: '+str(neden) if neden else '')],False
        # red_kaldir: açıklama boş; kaldırılan red nedeni 'eski' JSON'undan okunur (geri almanın nedeni sanılmasın)
        try:neden=(json.loads(eski) if isinstance(eski,str) and eski.startswith('{') else {}).get('red_neden')
        except ValueError:neden=None
        return ['Red geri alındı'+(' · Kaldırılan red nedeni: '+str(neden) if neden else '')],False
    # 2.6.0-S2 (S2-06): dosya çıktıları ham 'csv:5' yerine 'Rapor dosyası: CSV · 5 kişi'.
    if code in DENETIM_CIKTI_ADLARI and isinstance(yeni,str):
        m=re.fullmatch(r'(csv|xlsx):(\d+)',yeni.strip())
        if m:
            ad,birim=DENETIM_CIKTI_ADLARI[code]
            return ['%s: %s · %s %s' % (ad,{'csv':'CSV','xlsx':'Excel (XLSX)'}[m.group(1)],m.group(2),birim)],False
    # 2.6.0-S2: Excel çıktısı (disa_aktar) yalnız kayıt sayısını yazar ('12') → 'Excel dosyası: 12 kayıt'.
    if code=='disa_aktar' and isinstance(yeni,str) and yeni.strip().isdigit():return ['Excel dosyası: %s kayıt' % int(yeni.strip())],False
    if code=='bildirim_okundu':
        try:adet=int(json.loads(yeni or '{}').get('adet') or 0)
        except (ValueError,TypeError,AttributeError):adet=0
        return [str(adet)+' bildirim okundu' if adet else 'Bildirimler okundu'],False
    lines=[]
    if eski:lines.append('Önceki: '+str(eski))
    if yeni:lines.append('Yeni: '+str(yeni))
    return lines,True

@app.route('/')
@giris_gerekli
def ana():
    # 2.5.0 (D): proje kartları tek GROUP BY ile; "Onay bekleyen kayıt" kutusu ve "N gündür bekleyen" rozetleri yerine tek
    # "Bekleyen onaylar" kartı (bekleyen.ozet: aynı ölçü, /bekleyen sayfasıyla aynı sayılar).
    from . import bekleyen as _bekleyen
    from . import kisi_kisit
    cards=[];allowed=_allowed();kpi=dict(bugun=0,bugun_onay=0,toplam=0,onayli=0)
    gizli_sql,gizli_par=_gizli_kayit_sql('',allowed)
    gizli_projeler=set(_kt_yok(allowed)) if _onaysiz_modu()=='gizle' else set()  # gizle: kt'siz projelerde yalnız onaylılar sayılır
    satirlar={}
    # 2.6.0-S2 (S2-04): "Bugün eklenen / onaylanan" İstanbul gün başlangıcından (kisi_kisit.gun_baslangici; Kişiler sayfasıyla aynı
    # kaynak). SQLite'ın date('now','localtime') ifadesi sunucunun saat dilimine bakıyordu. Bant 'Son 24 saat' ayrı bir ölçüdür.
    _an=kisi_kisit._an();gun_bas=kisi_kisit.gun_baslangici(_an);gun_son=kisi_kisit.gun_baslangici(_an+timedelta(days=1))
    if allowed:
        for row in baglanti().execute('''SELECT proje,SUM(%s) bekleyen,
            SUM(kt=1 AND silindi=0) onayli,SUM(silindi=1) silinen,
            SUM(datetime(tarih)>=? AND datetime(tarih)<? AND silindi=0) bugun,
            SUM(kt=1 AND silindi=0 AND datetime(kt_zaman)>=? AND datetime(kt_zaman)<?) bugun_onay,COUNT(*) toplam
            FROM kayitlar WHERE proje IN (%s)''' % (db.BEKLEYEN_SQL,','.join('?'*len(allowed)))+(' AND '+gizli_sql if gizli_sql else '')+' GROUP BY proje',(gun_bas,gun_son,gun_bas,gun_son,*allowed,*gizli_par)):
            satirlar[row['proje']]={k:row[k] or 0 for k in row.keys() if k!='proje'}
    etiketler={x['code']:x['label'] for x in _all_project_info()}
    for p in allowed:
        card={'proje':p,**satirlar.get(p,dict(bekleyen=0,onayli=0,silinen=0,bugun=0,bugun_onay=0,toplam=0))}
        card['etiket']=etiketler.get(p,p)
        card['gizli']=p in gizli_projeler  # onay bekleyen/silinen bağlantıları üretilmez, sayaçlar 0
        card['kt']=yetki.izin(g.yk,p,'kt')
        cards.append(card)
        for key in kpi: kpi[key]+=card[key]
    kpi['acik_soru']=_acik_sorular(allowed)
    # 2.6.0-S2 (S2-11): soru yalnız onay yetkili hesaba yöneltilebilir (discussion.recipients: oku + kt); kart yalnız onlarda
    # (yetkisi sonradan kalkmış ama açık sorusu kalan hesapta da görünür).
    kpi['soru_alabilir']=any(yetki.izin(g.yk,p,'kt') for p in allowed) or bool(kpi['acik_soru'])
    kpi['gun']=_an.strftime('%Y-%m-%d')  # KPI bağlantılarının tarihi (İstanbul takvimi)
    kapsam=_bekleyen.kapsam(g.yk,allowed)
    bo=dict(_bekleyen.ozet(baglanti(),kapsam,_su_an(),_kapsam_kayit_sql()),bantlar_sirali=[(k,ad) for k,ad,_,_ in _bekleyen.BANTLAR]) if kapsam else None
    if bo: bo['en_eski_metni']=_bekleyen.sure_metni(bo['en_eski_sn']) if bo['en_eski_sn'] is not None else None
    po=_personel_ozet_hazirla(allowed,ana_sayfa=True) if allowed else None
    # 2.6.0 (R): "Son işlemler" kartı (İşlem Geçmişi özeti) yalnız süperadmin ve sahipte; proje kullanıcısında sorgulanmaz.
    son_islemler=_son_islemler(allowed) if g.yk['admin'] else []
    return render_template('ana.html',kartlar=cards,durum=durum_bilgisi(),kpi=kpi,son_islemler=son_islemler,islem_adlari=ISLEM_ADLARI,bo=bo,
                           bekleyen_baglanti=any(p not in gizli_projeler for p in allowed),gizli_proje_var=bool(gizli_projeler),po=po)

# ---------- 2.3.4: personel bazında kanıt özeti (ana sayfa kartı + /rapor/personel + Excel/CSV) ----------
ANA_OZET_SATIR=10

def _personel_ozet_filtre(allowed):
    """İstek parametreleri → doğrulanmış filtre. İzinsiz proje 403; diğer geçersiz değerler varsayılana döner (uyarı).
    Kayıtlar sayfasıyla aynı kural: seçili projelerin hepsinde kt yetkisi yoksa ve ONAYSIZ_GORUNUM=gizle ise durum onaylıya sabitlenir."""
    try: f,hatalar,uyarilar=personel_ozeti.filtre_coz(request.args,allowed,bugun=datetime.now().date())
    except PermissionError as e:
        # 2.6.0-S5: yöneticide tanımsız proje süzgeçten düşer (Kayıtlar ile aynı kural); yetkisiz proje 403 kalır.
        kod=str(e.args[0] if e.args else '')
        if _tanimsiz_projeleri_ayikla([kod],allowed):abort(403)
        args=request.args.copy();args.pop('proje',None)
        f,hatalar,uyarilar=personel_ozeti.filtre_coz(args,allowed,bugun=datetime.now().date())
    secili=[f['proje']] if f['proje'] else list(allowed)
    kt_yok=_kt_yok(secili); gizle=_onaysiz_modu()=='gizle'
    f['yalniz_onayli']=bool(secili) and gizle and len(kt_yok)==len(secili)
    if f['yalniz_onayli']: f['durum']='onayli'
    f['gizli_onaysiz']=gizle and bool(kt_yok)
    gizli=_gizli_kayit_sql('',secili)
    # 2.3.5: kategori seçenekleri seçili kapsamdan (proje seçiliyse yalnız o proje) gelir; yazılan değer katalogdaki harf biçimine eşlenir.
    f['kategori_secenekleri']=_kapsam_secenek_suz(personel_ozeti.kategori_secenekleri(baglanti(),secili,gizli),secili)  # 2.5.6 (M): kapsam
    f['kategori']=personel_ozeti.kategori_kanonik(f['kategori_secenekleri'],f.get('kategori') or '')
    return f,hatalar+uyarilar,gizli

PO_SUZGEC_ADLARI=('proje','donem','durum','grup','sutun','kategori','tarih1','tarih2')

def _personel_ozet_url(endpoint,f,**ek):
    a={k:f[k] for k in ('proje','donem','durum','grup','sutun','kategori') if f.get(k)}
    if f.get('donem')=='ozel': a.update(tarih1=f.get('tarih1') or None,tarih2=f.get('tarih2') or None)
    if f.get('esik') and f['esik']!=personel_ozeti.VARSAYILAN_ESIK: a['esik']=f['esik']  # 2.3.7: Durumlar eşiği (varsayılan %50 adrese yazılmaz)
    a.update(ek)
    return url_for(endpoint,**{k:v for k,v in a.items() if v not in (None,'')})

def _personel_ozet_kayit_url(f,satir=None,sutun=None):
    """Kayıtlar listesine bağlantı: aynı proje + dönem + durum (+ kategori süzgeci + personel/ekleyen + kategori/tip). Silinenler hariç tutulur.
    2.3.5: kategorisi boş kayıtlar '__bos__' ile açılır; kişi kartlarındaki kutular da bu yardımcıyı kullanır."""
    a=dict(durum=f['durum'],silinmemis='1')
    if f.get('proje'): a['proje']=f['proje']
    if f.get('kategori'): a['kategori']=f['kategori']
    if f.get('tarih1'): a['tarih1']=f['tarih1']
    if f.get('tarih2'): a['tarih2']=f['tarih2']
    if not (f.get('tarih1') or f.get('tarih2')): a['donem']='hepsi'  # 2.5.4 (K2): kartta "Tümü" seçiliyse liste de tüm tarihleri açar
    if satir is not None:
        a['ekleyen_ad' if f['grup']=='ekleyen' else 'personel']=satir['deger'] or personel_ozeti.BOS_DEGER
    if sutun is not None:
        if f['sutun']=='kategori':
            a['kategori']=personel_ozeti.BOS_DEGER if sutun['bos'] else sutun['deger']
        else: a['tip']=sutun['deger'] or personel_ozeti.BOS_DEGER
    return url_for('kayitlar',**a)

def _po_durum_baglantilari(f,onceki_f,d):
    """2.3.7: Durumlar satırlarının bağlantıları; kart kutularıyla aynı yardımcı (sayı ile açılan liste birebir tutar).
    hucre → o kişinin o sütundaki kayıtları; kisi → kişinin dönemdeki tüm kayıtları; bekleyen → kişinin onay bekleyenleri;
    onceki → kişinin önceki dönemdeki kayıtları (bu dönem hiç kaydı olmayanlar)."""
    for grup in d['tum_gruplar']:
        for o in grup['ogeler']:
            satir=dict(deger=o['kisi_deger'])
            if o['baglanti']=='hucre': o['url']=_personel_ozet_kayit_url(f,satir=satir,sutun=dict(deger=o['sutun_deger'],bos=o['sutun_bos']))
            elif o['baglanti']=='bekleyen': o['url']=_personel_ozet_kayit_url(dict(f,durum='bekleyen'),satir=satir)
            elif o['baglanti']=='onceki' and onceki_f: o['url']=_personel_ozet_kayit_url(onceki_f,satir=satir)
            else: o['url']=_personel_ozet_kayit_url(f,satir=satir)

PO_KART_ILK=6   # 2.3.5: kişi kartları — ilk 6 görünür, "Daha fazla göster" her basışta 12 kart daha açar
PO_KART_ADIM=12

def _personel_ozet_hazirla(allowed,ana_sayfa=False):
    f,uyarilar,gizli=_personel_ozet_filtre(allowed)
    o=personel_ozeti.personel_ozeti(baglanti(),allowed,gizli,f)
    if yetki.kapsamli_mi(g.yk) and f.get('sutun')=='kategori':
        # 2.5.6 (M): kapsam dışı katalog kategorileri boş sütun olarak da gösterilmez (kayıtları zaten sayılmaz).
        secili=[f['proje']] if f.get('proje') else list(allowed)
        o['sutun_bilgi']=[b for b in o['sutun_bilgi'] if b.get('toplam') or _kapsam_basligi_izinli(secili,b['ad'])]
        o['sutunlar']=[b['ad'] for b in o['sutun_bilgi']]
    bilgi=o['sutun_bilgi']
    if ana_sayfa:
        # Ana sayfa kartı: sıfır toplamlı sütunlar gizlenir, ilk 10 satır gösterilir.
        bilgi=[b for b in bilgi if b['toplam']] or bilgi[:6]
    elif not f.get('kategori'):
        # 2.6.0-S2 (S2-10): rapor tablosunda da hiç kaydı olmayan kategori sütunu yok (hepsi 0 sütunlar tabloyu yana taşırıyordu).
        # Kategori süzgeci seçiliyse o tek sütun 0 da olsa kalır. Excel/CSV dosyası bütün sütunları yazmaya devam eder.
        bilgi=[b for b in bilgi if b['toplam']] or bilgi[:6]
    for b in bilgi:b['url']=_personel_ozet_kayit_url(f,sutun=b) if b['toplam'] else None
    satirlar=o['satirlar'][:ANA_OZET_SATIR] if ana_sayfa else o['satirlar']
    renkler={b['ad']:b['renk'] for b in o['sutun_bilgi']}
    # 2.3.5: kişi kartları tüm satırlar için hazırlanır (tablo ana sayfada ilk 10 ile sınırlı kalır).
    # Kart kutuları ("CVPS 68"): yalnız sıfırdan büyük sütunlar, sayıya göre azalan; bağlantılar hücre bağlantısıyla aynıdır.
    for x in o['satirlar']:
        x['url']=_personel_ozet_kayit_url(f,satir=x)
        x['url_sutun']={b['ad']:(_personel_ozet_kayit_url(f,satir=x,sutun=b) if x['sutunlar'].get(b['ad']) else None) for b in o['sutun_bilgi']}
        x['paylar']=[dict(ad=b['ad'],renk=b['renk'],n=x['sutunlar'].get(b['ad'],0),oran=round(x['sutunlar'].get(b['ad'],0)*100/x['toplam'],1)) for b in o['sutun_bilgi'] if x['toplam'] and x['sutunlar'].get(b['ad'])]
        x['cipler']=sorted((dict(ad=ad,n=n,renk=renkler.get(ad,'#94a3b8'),url=x['url_sutun'].get(ad)) for ad,n in x['sutunlar'].items() if n),
                           key=lambda c:(-c['n'],c['ad']==personel_ozeti.BOS,c['ad'].casefold()))
    # 2.3.7: Durumlar — aynı süzgeçlerle önceki dönem de sayılır (hepsi / başlangıçsız özel aralıkta karşılaştırma yok).
    onceki_f=personel_ozeti.onceki_filtre(f,datetime.now().date())
    onceki_o=personel_ozeti.personel_ozeti(baglanti(),allowed,gizli,onceki_f) if onceki_f else None
    durum_ozeti=personel_ozeti.durumlar(o,onceki_o,f.get('esik',personel_ozeti.VARSAYILAN_ESIK),f)
    _po_durum_baglantilari(f,onceki_f,durum_ozeti)
    kart_endpoint='ana' if ana_sayfa else 'rapor_personel'
    # Ana sayfadaki "Tüm tablo ve rapor": süzgeç seçilmediyse yalın adres (rapor sayfası kişinin son süzgeçlerini uygulayabilsin).
    suzgecli=any(request.args.get(k) for k in PO_SUZGEC_ADLARI)
    o.update(f=f,uyarilar=uyarilar,gosterilen_sutunlar=bilgi,gosterilen_satirlar=satirlar,toplam_url=_personel_ozet_kayit_url(f),
             kartlar=o['satirlar'],kart_ilk=PO_KART_ILK,kart_adim=PO_KART_ADIM,kartlar_hepsi=request.args.get('kartlar') in ('hepsi','1'),
             kartlar_baski=request.args.get('yazdir')=='1' and request.args.get('kartlar')=='1',
             kartlar_hepsi_url=_personel_ozet_url(kart_endpoint,f,kartlar='hepsi')+'#po-kartlar',
             kategori_secenekleri=f['kategori_secenekleri'],
             kategori_secenekte=not f.get('kategori') or any(s['deger']==f['kategori'] for s in f['kategori_secenekleri']),
             kalan=max(0,len(o['satirlar'])-len(satirlar)),
             durum_ozeti=durum_ozeti,ana_sayfa=ana_sayfa,esikler=personel_ozeti.ESIKLER,
             durumlar_url=_personel_ozet_url('rapor_personel',f)+'#durumlar',
             proje_secenekleri=[p for p in _all_project_info() if p['code'] in allowed],
             donemler=personel_ozeti.DONEMLER,durumlar=personel_ozeti.DURUMLAR,gruplar=personel_ozeti.GRUPLAR,sutun_secenekleri=personel_ozeti.SUTUNLAR,
             rapor_url=(_personel_ozet_url('rapor_personel',f) if suzgecli or not ana_sayfa else url_for('rapor_personel')),xlsx_url=_personel_ozet_url('rapor_personel_xlsx',f),
             csv_url=_personel_ozet_url('rapor_personel_csv',f),yazdir_url=_personel_ozet_url('rapor_personel',f,yazdir='1'),
             olusturma=datetime.now().strftime('%d.%m.%Y %H:%M'),durum_adi=personel_ozeti.DURUM_ADLARI.get(f['durum'],''),
             proje_etiketi=(next((p['label'] for p in _all_project_info() if p['code']==f['proje']),f['proje']) if f['proje'] else 'Tüm yetkili projeler'))
    return o

def _personel_ozet_dosya_adi(f,uzanti):
    kat=('-'+personel_ozeti.dosya_parcasi(f['kategori'])) if f.get('kategori') else ''
    return 'rapor-personel-%s-%s%s-%s.%s' % ((f['proje'] or 'tum').lower(),f['donem'],kat,datetime.now().strftime('%Y-%m-%d'),uzanti)

@app.route('/rapor/personel')
@giris_gerekli
def rapor_personel():
    allowed=_allowed()
    po=_personel_ozet_hazirla(allowed) if allowed else None
    # 2.3.5: "hatirlanan=1" sayfanın tarayıcıda hatırlanan süzgeçlerle açıldığını, "sifirla=1" hatırlananların silinmesini bildirir (rapor.js).
    return render_template('rapor_personel.html',po=po,yazdir=request.args.get('yazdir')=='1',
                           hatirlanan=request.args.get('hatirlanan')=='1',sifirla=request.args.get('sifirla')=='1')

@app.route('/rapor/personel.xlsx')
@giris_gerekli
def rapor_personel_xlsx():
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    allowed=_allowed()
    if not allowed: abort(403)
    po=_personel_ozet_hazirla(allowed); f=po['f']
    th=_tanimsiz_proje_dosya_hatasi()  # 2.6.0-S5
    if th: abort(400,description=th)
    baslik,satirlar,toplam=personel_ozeti.tablo_satirlari(po)
    wb=openpyxl.Workbook(); ws=wb.active; ws.title='Özet'
    ws.append(baslik)
    for r in satirlar: ws.append(r)
    ws.append(toplam)
    koyu=PatternFill('solid',fgColor='1F2937'); acik=PatternFill('solid',fgColor='E8EFFF'); cizgi=Side(style='thin',color='9CA3AF')
    for cell in ws[1]:
        cell.font=Font(bold=True,color='FFFFFF'); cell.fill=koyu; cell.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
    # 2.3.7: ikinci sayfa "Durumlar" — rapor sayfasındaki Durumlar bölümüyle aynı hesap (tüm satırlar, eşik Bilgi sayfasında).
    d=po['durum_ozeti']
    dbaslik,dsatirlar=personel_ozeti.durum_tablo_satirlari(d,po['sutun_adi'])
    wd=wb.create_sheet('Durumlar')
    wd.append(dbaslik)
    for r in dsatirlar: wd.append(r)
    if not dsatirlar: wd.append(['—','','','','','',d['kiyas_notu'] or 'Bu dönemde dikkat çeken bir durum yok.'])
    for cell in wd[1]:
        cell.font=Font(bold=True,color='FFFFFF'); cell.fill=koyu; cell.alignment=Alignment(horizontal='center',vertical='center',wrap_text=True)
    for satir in wd.iter_rows(min_row=2):
        satir[4].number_format='0.0'; satir[5].number_format='0%'
    for harf,gen in zip('ABCDEFG',(26,24,18,8,10,14,70)): wd.column_dimensions[harf].width=gen
    wd.freeze_panes='A2'
    if dsatirlar: wd.auto_filter.ref='A1:G%d' % wd.max_row
    son=ws.max_row
    for cell in ws[son]:
        cell.font=Font(bold=True); cell.fill=acik; cell.border=Border(top=cizgi)
    for i,b in enumerate(baslik,1):
        uzun=max([len(str(b))]+[len(str(r[i-1])) for r in satirlar]+[len(str(toplam[i-1]))])
        ws.column_dimensions[get_column_letter(i)].width=min(40,max(9,uzun+3))
    ws.freeze_panes='B2'
    ws.auto_filter.ref='A1:%s%d' % (get_column_letter(len(baslik)),max(1,son-1))
    bilgi=wb.create_sheet('Bilgi')
    for satir in (('Rapor','Personel bazında kanıtlar'),('Proje',po['proje_etiketi']),('Dönem',po['donem']['etiket']),
                  ('Durum',personel_ozeti.DURUM_ADLARI[f['durum']]),('Kategori',po['kategori_adi'] or 'Tüm kategoriler'),('Gruplama',po['grup_adi']),('Sütunlar',po['sutun_adi']),
                  ('Kişi',po['kisi_sayisi']),('Kanıt',po['kayit_sayisi']),
                  ('Durumlar eşiği','%%%d (%s)' % (d['esik'],d['esik_aciklama'])),
                  ('Ortalama','Kişi başına kayıt: %s' % d['genel_ortalama_tr']+(' · '+d['kiyas_notu'] if d['kiyas_notu'] else '')),
                  ('Önceki dönem',d['onceki']['etiket'] if d['onceki'] else 'Karşılaştırma yok (Tümü ya da başlangıçsız aralık)'),('Oluşturma',po['olusturma']),('Oluşturan',g.k['kullanici_adi']),
                  ('Not','Yalnız silinmemiş kayıtlar sayılır.'+(' Onay yetkiniz olmayan projelerde onay bekleyenler sayılmaz.' if f['gizli_onaysiz'] else ''))):
        bilgi.append([personel_ozeti.guvenli_hucre(v) for v in satir])
    bilgi.column_dimensions['A'].width=14; bilgi.column_dimensions['B'].width=60
    for cell in bilgi['A']: cell.font=Font(bold=True)
    stream=io.BytesIO(); wb.save(stream); stream.seek(0)
    db.denetim_yaz(baglanti(),g.k['kullanici_adi'],'rapor_aktar',proje=f['proje'] or None,yeni='xlsx:%d' % po['kisi_sayisi'],ip=ip())
    return send_file(stream,as_attachment=True,download_name=_personel_ozet_dosya_adi(f,'xlsx'),mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/rapor/personel.csv')
@giris_gerekli
def rapor_personel_csv():
    import csv
    allowed=_allowed()
    if not allowed: abort(403)
    po=_personel_ozet_hazirla(allowed); f=po['f']
    th=_tanimsiz_proje_dosya_hatasi()  # 2.6.0-S5
    if th: abort(400,description=th)
    baslik,satirlar,toplam=personel_ozeti.tablo_satirlari(po)
    out=io.StringIO()
    # Türkçe Excel'in beklediği biçim: UTF-8 BOM + noktalı virgül ayırıcı + CRLF.
    w=csv.writer(out,delimiter=';',lineterminator='\r\n',quoting=csv.QUOTE_MINIMAL)
    w.writerow(baslik)
    for r in satirlar: w.writerow(r)
    w.writerow(toplam)
    db.denetim_yaz(baglanti(),g.k['kullanici_adi'],'rapor_aktar',proje=f['proje'] or None,yeni='csv:%d' % po['kisi_sayisi'],ip=ip())
    from flask import Response
    resp=Response(('\ufeff'+out.getvalue()).encode('utf-8'),mimetype='text/csv')  # 2.6.0-S2 (S2-12): Werkzeug charset'i kendisi ekler
    resp.headers['Content-Disposition']='attachment; filename="%s"' % _personel_ozet_dosya_adi(f,'csv')
    return resp

SAYFA_BOYLARI=(24,48,96)

def _json_hata(code,message,**ek):
    """Kayit uclarinda hata: fetch/XHR ve POST isteklerine JSON (arayuz Turkce toast gosterir);
    tarayicida dogrudan acilan /kayit, /gorsel, /kucuk adresleri ise mevcut Turkce HTML hata sayfasini alir."""
    from flask import make_response
    if _json_bekleniyor() or request.method not in ('GET','HEAD'):
        abort(make_response(jsonify(ok=False,hata=message,kod=code,**ek),code))
    abort(code,message)

def _degisiklik_damgasi():
    """Kendi işleminden sonra arayüzün 'Yeni değişiklik var' şeridini kendi değişikliği için göstermemesi
    amacıyla zil yoklamasıyla aynı değişiklik damgası döndürülür (hesaplanamazsa None)."""
    try: return _scoped_counts()[1]
    except Exception: return None

def _tr_kucuk(value):
    """Türkçe'ye uygun büyük/küçük harf duyarsız karşılaştırma anahtarı (İ→i, I→ı)."""
    return str(value or '').replace('İ','i').replace('I','ı').casefold()

def _kategori_kanonik(cat,codes):
    """Kullanıcının yazdığı/seçtiği kategoriyi projelerdeki tanımlı adla (doğru harf biçimiyle) eşler."""
    if not cat: return cat
    try:
        kapsam=_scoped_categories(codes)
        # 2.3.5: değer kapsamdaki bir adla zaten harf duyarsız (casefold, SQL'deki UNICODE_NOCASE) eşleşiyorsa olduğu gibi kalır;
        # böylece personel raporundaki 'İPTAL' kutusu 'iptal' kayıtlarına değil kendi kayıtlarına gider. Türkçe eşleme yalnız elle yazılan değere uygulanır.
        if any(personel_ozeti.kirp(k).casefold()==cat.casefold() for k in kapsam): return cat
        return next((k for k in kapsam if _tr_kucuk(k)==_tr_kucuk(cat)),cat)
    except Exception: return cat

# 2.3.1 — Onaysız kayıt görünürlüğü ve bekleme süresi; ? = gün eşiği.
# 2.5.0 (D): takvim günü yerine GEÇEN SÜRE (hatirlatma.BASLANGIC_SQL'den bu yana tam saniye; rozet ve /bekleyen ile aynı ölçü).
_GECIKEN_SQL="(CAST(strftime('%s','now','localtime') AS INTEGER)-CAST(strftime('%s',"+hatirlatma.BASLANGIC_SQL+") AS INTEGER)) >= ?*86400"

def _hatirlatma_gun():
    # 2.4.0: panelden değiştirilen değer (veritabanı) önce; yoksa açılıştaki .env değeri (AYAR). Ayrıntı: app/ayarlar.py
    from . import ayarlar as calisma_ayarlari
    try: return max(1,int(calisma_ayarlari.ust('HATIRLATMA_GUN',AYAR.get('HATIRLATMA_GUN',3))))
    except (TypeError,ValueError): return 3

def _onaysiz_modu():
    """'gizle' ya da 'uyar' (varsayılan). Kural yalnız kullanıcının kt yetkisi OLMAYAN projelerde uygulanır.
    2.4.0: panelden değiştirilen değer (veritabanı) önce; yoksa .env (AYAR)."""
    from . import ayarlar as calisma_ayarlari
    return 'gizle' if str(calisma_ayarlari.ust('ONAYSIZ_GORUNUM',AYAR.get('ONAYSIZ_GORUNUM','uyar')) or '').strip().lower()=='gizle' else 'uyar'

def _kt_yok(projeler_listesi):
    """Verilen projelerden kullanıcının onay (kt) yetkisi olmayanları döndürür."""
    yk=g.get('yk') or yetki.coz('')
    return [p for p in projeler_listesi if not yetki.izin(yk,p,'kt')]

def _bekleme_gun(args):
    """'bekleme' parametresi: en az N gündür bekleyen; geçersizse yok sayılır."""
    try: n=int(str(args.get('bekleme','') or '').strip() or 0)
    except (TypeError,ValueError): return 0
    return n if 1<=n<=3650 else 0

def _tarih_alani(args):
    """2.4.0 'tarih_alani': eklenme (varsayılan; kaydın tarihi) ya da onay (onay zamanı; yalnız onaylı kayıtlar)."""
    return 'onay' if str(args.get('tarih_alani','') or '').strip().lower()=='onay' else 'eklenme'

def _kt_projeleri(projeler_listesi):
    """Verilen projelerden kullanıcının onay (kt) yetkisi olanlar (süperadmin: hepsi)."""
    yk=g.get('yk') or yetki.coz('')
    return [p for p in projeler_listesi if yetki.izin(yk,p,'kt')]

# 2.6.0-P: Ara kutusunda personel kodu tam eşleşmesi. q yalnız rakamsa ve görünürlük tabanında (seçili projeler + gizli/kapsam
# koşulu; sekme, dönem, silindi, kt ve öteki süzgeçler HARİÇ) bu koda birebir eşit (kırpılmış) personel varsa q yalnız personel
# sütununda tam eşleşme arar; yoksa eski 8 sütunlu parça araması sürer. 'arama=genis' kuralı kapatır. API q'su bunu kullanmaz.
_Q_PERSONEL_RX=re.compile(r'^[0-9]{1,30}$')

def _q_personel_var(c,q,selected,taban_sql,taban_par):
    """İki aşamalı varlık kontrolü (ikisi de LIMIT 1): önce personel=? (ix_kayit_personel), boşsa kırpılmış yazım (eski kayıtlar)."""
    yer=','.join('?'*len(selected)); ek=(' AND '+taban_sql) if taban_sql else ''
    if c.execute(f'SELECT 1 FROM kayitlar WHERE personel=? AND proje IN ({yer}){ek} LIMIT 1',[q,*selected,*taban_par]).fetchone(): return True
    return c.execute(f"SELECT 1 FROM kayitlar WHERE {personel_ozeti.kirp_sql('personel')}=? AND proje IN ({yer}){ek} LIMIT 1",[q,*selected,*taban_par]).fetchone() is not None

def _q_personel_modu(args,q,selected):
    """Arama modu: '' (q yok) | 'genis' (yalnız rakamlı q + arama=genis) | 'personel' (tam eşleşme) | 'parca' (eski parça araması).
    Sonuç istek başına g üzerinde önbelleklenir (_filtre_sql bir sayfada 6-8 kez çağrılır)."""
    if not q: return ''
    if not _Q_PERSONEL_RX.match(q): return 'parca'  # harfli q her zaman parça araması (arama=genis olsa da; çip "Yalnız personel kodu" demez)
    if str(args.get('arama','') or '').strip().lower()=='genis': return 'genis'
    taban_sql,taban_par=_gizli_kayit_sql('',selected)  # görünmeyen (gizli / kapsam dışı) kayıt modu değiştirmez
    anahtar=(q,tuple(selected),taban_sql,tuple(taban_par))
    onbellek=g.get('_q_personel')
    if onbellek is None: onbellek={}; g._q_personel=onbellek
    if anahtar not in onbellek: onbellek[anahtar]=_q_personel_var(baglanti(),q,selected,taban_sql,taban_par)
    return 'personel' if onbellek[anahtar] else 'parca'

def _personel_tekle(args):
    """2.6.0-P: rapordaki "(boş)" süzgeci (personel=__bos__) gizli alanla taşınırken kullanıcı görünür "Personel kodu (tam)"
    alanına kod yazarsa tarayıcı ikisini birden gönderir (personel=__bos__&personel=115). Yazılan kod öncelikli: boş olmayan ve
    '__bos__' olmayan SON değer alınır; yoksa '__bos__' sürer. Tek değerli istekte args aynen döner."""
    try: degerler=args.getlist('personel')
    except AttributeError: return args
    if len(degerler)<2: return args
    kirpik=[personel_ozeti.kirp(x) for x in degerler]
    dolu=[v for v in kirpik if v and v!=personel_ozeti.BOS_DEGER]
    secilen=dolu[-1] if dolu else (personel_ozeti.BOS_DEGER if personel_ozeti.BOS_DEGER in kirpik else '')
    from werkzeug.datastructures import MultiDict
    yeni=MultiDict(args); yeni.setlist('personel',[secilen])
    return yeni

def _filtre_sql(args,izinli,bekleyen_kapsam=False):
    """bekleyen_kapsam=True (2.4.0, Kayıtlar listesi/sekme sayacı ve 'bu görünüm' Excel'i): proje seçilmemişken "Onay bekleyen"
    yalnız kullanıcının onay yetkisi olan projeleri kapsar (en az bir onay projesi varsa); diğerleri f['bekleyen_disi']'na yazılır."""
    explicit=_explicit_projects(args,izinli)
    selected=explicit or list(izinli)
    if not selected: return '1=0',[],dict(proje=[],proje_etkin=[],durum=args.get('durum','bekleyen'),kategori='',kategori_yazim='',q='',ekleyen='',tarih1='',tarih2='',tarihsiz=False,bekleme=0,bant='',kt_yok=[],gizli_onaysiz=False,yalniz_onayli=False,personel='',ekleyen_ad='',tip='',silinmemis=False,tarih_alani=_tarih_alani(args),bekleyen_disi=[],arama_modu='',arama_genis=False,giris='')
    where=['proje IN (%s)' % ','.join('?'*len(selected))]; par=list(selected)
    gizle=_onaysiz_modu()=='gizle'; kt_yok=_kt_yok(selected); yalniz_onayli=gizle and len(kt_yok)==len(selected)
    state=args.get('durum','bekleyen')
    if yalniz_onayli: state='onayli'  # onaysızlar bu kullanıcıya hiç gösterilmez; sekme seçimi onaylıya sabitlenir
    if state=='bekleyen': where.append(db.BEKLEYEN_SQL)
    elif state=='onayli': where.append('kt=1 AND silindi=0')
    elif state=='reddedilen': where.append('red=1 AND silindi=0')  # 2.6.3
    elif state=='silinen': where.append('silindi=1')
    elif state!='hepsi': state='bekleyen'; where.append(db.BEKLEYEN_SQL)
    bekleyen_disi=[]
    if bekleyen_kapsam and state=='bekleyen' and not explicit:
        kt_li=_kt_projeleri(selected)
        if kt_li and len(kt_li)<len(selected):
            bekleyen_disi=[p for p in selected if p not in kt_li]
            where.append('proje IN (%s)' % ','.join('?'*len(kt_li))); par.extend(kt_li)
    if gizle and kt_yok and not yalniz_onayli:
        gizli_sql,gizli_par=_gizli_kayit_sql('',selected); where.append(gizli_sql); par.extend(gizli_par)
    else:
        k_sql,k_par=_kapsam_kayit_sql()  # 2.5.6 (M): kategori kapsamı (gizle kolunda _gizli_kayit_sql zaten ekler)
        if k_sql: where.append(k_sql); par.extend(k_par)
    bekleme=0 if yalniz_onayli else _bekleme_gun(args)  # onaylıya sabitlenen listede 'gündür bekleyen' süzgeci anlamsız: yok sayılır
    # 2.5.0 (D): "Bekleme süresi" bantları (bugun | 1-2 | 3-6 | 7+ | 3+); eski 'bekleme=N' bağlantıları da geçen süreyle çalışır.
    from . import bekleyen as _bekleyen
    an_s=_bekleyen.an_metni(_su_an())
    if bekleme: where.append(_bekleyen.yas_sql()+'>=?'); par.extend([an_s,bekleme*86400])
    bant=str(args.get('bant','') or '').strip()
    bant_kosul=None if yalniz_onayli else _bekleyen.bant_sql(bant,an_s)
    if bant_kosul: where.append(bant_kosul[0]); par.extend(bant_kosul[1])
    else: bant=''
    # 2.3.5: personel raporuyla aynı kırpma (boşluk, sekme, satır sonu, bölünmez boşluk; iç boşluklar korunur).
    # 2.5.1 (H): süzgeç başlıkla çalışır (kategori_baslik.filtre_sql; rapor ve Bekleyen onaylarla aynı kural): katalog adı/kodu →
    # o kategorinin bütün yazımları, '__manuel__' → katalogda olmayan yazımlar, '__bos__' → kategorisizler; katalogda olmayan ham
    # değer (eski bağlantı) eskisi gibi o metne harf duyarsız eşit kayıtları verir. Veritabanındaki metin değişmez.
    from . import kategori_baslik as _kb
    harita=_kb.baslik_haritasi(baglanti())
    # 2.6.2: Kategori listesindeki "Giriş tipi" seçeneği (kategori=giris:<kod>) giriş süzgecine çevrilir, kategori boş sayılır;
    # adreste doğrudan giris=<kod> da çalışır (liste seçimi önceliklidir). Bilinmeyen kod sessizce yok sayılır.
    kat_ham=personel_ozeti.kirp(args.get('kategori',''))[:120]
    giris=str(args.get('giris','') or '').strip().lower()
    if kat_ham.lower().startswith(GIRIS_ON_EK): giris=kat_ham[len(GIRIS_ON_EK):].strip().lower(); kat_ham=''
    giris_kosul=giris_sql(giris)
    if giris_kosul: where.append(giris_kosul)
    else: giris=''
    cat=_kb.kanonik(kat_ham,harita)
    if cat and cat not in (_kb.BOS_DEGER,_kb.MANUEL_DEGER) and not harita.katalog_adi(cat): cat=_kategori_kanonik(cat,selected)
    kat_kosul=_kb.filtre_sql(cat,harita)
    if kat_kosul: where.append(kat_kosul[0]); par.extend(kat_kosul[1])
    # 2.5.1 (H): Kategori temizliği sayfasının 'Kayıtlarda gör' bağlantısı için ham yazım süzgeci: o sayfanın gruplama kuralı
    # (yalnız baş/son boşluk kırpılır, harf duyarsız); başlığa çevrilmez, böylece açılan liste satırdaki Toplam'la aynıdır.
    yazim=str(args.get('kategori_yazim','') or '')[:120].strip(' ')
    if yazim: where.append("TRIM(COALESCE(kategori,'')) COLLATE UNICODE_NOCASE=?"); par.append(yazim)
    args=_personel_tekle(args)  # 2.6.0-P: "(boş)" gizli alanı + görünür personel alanı birlikte gelirse yazılan kod geçerli
    q=args.get('q','').strip()[:200]
    arama_modu=_q_personel_modu(args,q,selected)  # 2.6.0-P: personel kodu tam eşleşmesi (bkz. _q_personel_modu)
    if arama_modu=='personel':
        where.append(personel_ozeti.kirp_sql('personel')+'=?'); par.append(q)
    elif q:
        where.append('(personel LIKE ? OR uye_id LIKE ? OR ana_uye_id LIKE ? OR lead_id LIKE ? OR link LIKE ? OR aciklama LIKE ? OR ekleyen_ad LIKE ? OR kategori LIKE ?)'); par += ['%'+q+'%']*8
    by=args.get('ekleyen','').strip()[:100]
    if by: where.append('(ekleyen_ad LIKE ? OR ekleyen_id=?)'); par += ['%'+by+'%',by]
    # 2.3.4: personel raporundaki hücre bağlantıları için tam eşleşen süzgeçler ('__bos__' = boş değer) ve "silinenler hariç".
    tam={}
    for name,kolon in (('personel',personel_ozeti.kirp_sql('personel')),('ekleyen_ad',personel_ozeti.kirp_sql('ekleyen_ad')),('tip',personel_ozeti.kirp_sql('tip')+" COLLATE UNICODE_NOCASE")):
        v=personel_ozeti.kirp(args.get(name,''))[:200]
        if v: where.append(kolon+'=?'); par.append('' if v==personel_ozeti.BOS_DEGER else v)
        tam[name]=v
    # 2.6.0-Q gyazo süzgeci: gyazo=bekliyor|hatali|kopyasiz; yalnız süperadmin ve sahip (başkasında yok sayılır).
    gyazo_suz=str(args.get('gyazo','') or '').strip()
    if gyazo_suz and yetki.gorsel_yonetimi_mi(g.yk):
        from . import gyazo_web as _gw;_gyazo_kosul=_gw.suzgec_sql(gyazo_suz)
        if _gyazo_kosul:where.append(_gyazo_kosul)
    silinmemis=args.get('silinmemis')=='1' and state in ('hepsi','onayli','bekleyen')
    if silinmemis: where.append('silindi=0')
    dates={}
    undated=args.get('tarihsiz')=='1'
    if undated:
        if args.get('tarih1') or args.get('tarih2'): abort(400,'Tarihsiz filtre tarih aralığıyla birleştirilemez.')
        where.append("(tarih IS NULL OR tarih='')")
    # 2.3.4: başlangıç 'YYYY-AA-GG' ile karşılaştırılır; eski Excel kayıtlarının saatsiz tarihi de başlangıç gününe dahil olur.
    # 2.4.0: tarih_alani=onay → aynı kural onay zamanına (kt_zaman) uygulanır; onayı kaldırılmış kayıt sayılmaz (kt=1).
    tarih_alani=_tarih_alani(args); kolon='kt_zaman' if tarih_alani=='onay' else 'tarih'
    for name,op,suffix in [('tarih1','>=',''),('tarih2','<=',' 23:59:59')]:
        v=args.get(name,'').strip()
        if v:
            try: datetime.strptime(v,'%Y-%m-%d')
            except ValueError: abort(400,'Geçersiz tarih.')
            where.append(f'{kolon} {op} ?'); par.append(v+suffix)
        dates[name]=v
    if kolon=='kt_zaman' and (dates.get('tarih1') or dates.get('tarih2')): where.append('kt=1')
    if dates.get('tarih1') and dates.get('tarih2') and dates['tarih1']>dates['tarih2']:abort(400)
    return ' AND '.join(where),par,dict(proje=explicit,proje_etkin=selected,durum=state,kategori=cat,kategori_yazim=yazim,q=q,ekleyen=by,tarihsiz=undated,bekleme=bekleme,bant=bant,
                                      kt_yok=kt_yok,gizli_onaysiz=gizle and bool(kt_yok),yalniz_onayli=yalniz_onayli,silinmemis=silinmemis,
                                      arama_modu=arama_modu,arama_genis=arama_modu=='genis',  # 2.6.0-P
                                      giris=giris,  # 2.6.2
                                      tarih_alani=tarih_alani,bekleyen_disi=bekleyen_disi,**tam,**dates)

def _su_an():
    """Bekleme süresi hesabının 'şimdi'si: sunucu yerel saati (db.simdi() ve hatırlatmalarla aynı saat). Testler değiştirebilir."""
    return datetime.now()

def _bekleme_esikleri():
    """(turuncu eşik saat, kırmızı eşik gün): BEKLEME_UYARI_SAAT (2) ve HATIRLATMA_GUN (3); istek başına bir kez okunur."""
    if 'bekleme_esik' not in g:
        a=hatirlatma.ayarlar(AYAR); g.bekleme_esik=(a['bekleme_uyari_saat'],a['gun'])
    return g.bekleme_esik

def _baslangic_zamani(d):
    """hatirlatma.BASLANGIC_SQL ile aynı: COALESCE(ilk_gorulme, tarih, guncelleme) içinden ilk dolu değer; okunamazsa None."""
    for ad in ('ilk_gorulme','tarih','guncelleme'):
        v=str(d.get(ad) or '').strip()
        if not v: continue
        try: z=datetime.fromisoformat(v.replace('/','-'))
        except ValueError: return None
        return z.astimezone().replace(tzinfo=None) if z.tzinfo else z
    return None

def bekleme_etiketi(saniye):
    """'45 dk' (1 saatten az), '5 sa' (1 günden az), '3 gün'."""
    saniye=max(0,int(saniye))
    if saniye<3600: return '%d dk' % max(1,saniye//60)
    if saniye<86400: return '%d sa' % (saniye//3600)
    return '%d gün' % (saniye//86400)

def bekleme_bilgisi(d,an=None):
    """2.4.0: onay bekleyen (kt=0, silindi=0, red=0) kayıt için {'etiket','seviye','sn','baslangic'}; diğerleri için None.
    seviye: 'kirmizi' (≥ HATIRLATMA_GUN gün), 'turuncu' (≥ BEKLEME_UYARI_SAAT saat) ya da 'normal'."""
    if d.get('kt') or d.get('silindi') or d.get('red'): return None  # 2.6.3: reddedilen kayıt beklemez
    bas=_baslangic_zamani(d)
    if not bas: return None
    sn=max(0,int(((an or _su_an())-bas).total_seconds()))
    uyari_saat,kirmizi_gun=_bekleme_esikleri()
    seviye='kirmizi' if sn>=kirmizi_gun*86400 else 'turuncu' if sn>=uyari_saat*3600 else 'normal'
    return dict(etiket=bekleme_etiketi(sn),seviye=seviye,sn=sn,baslangic=bas.strftime('%d.%m.%Y %H:%M'))

def kayit_izin(r,eylem):
    # 2.5.6 (M): proje izni + kategori kapsamı (kapsam dışı kayıtta hiçbir işlem yok).
    return yetki.izin(g.yk,r['proje'],eylem) and _kayit_kapsamda(r)

def kilit_olur(proje):
    """2.5.1 (G): kayıt penceresini açınca inceleme kilidi alınır mı? Projede onay, düzenleme ya da silme hakkı olan
    (süperadmin / sahip her projede) evet; yalnız görüntüleme ('oku') hakkı olan hayır."""
    return bool(g.yk.get('admin')) or any(yetki.izin(g.yk,proje,e) for e in ('kt','duzenle','sil'))

def _kilit_rozetleri(c,records):
    """2.5.1 (G): liste satırlarına kilit_kim (başkasının taze kilidi; yoksa None). Tek sorgu."""
    from . import kilit
    try: kimler=kilit.tazeler(c,[d.get('id') for d in records],haric=g.k['kullanici_adi'] if g.get('k') else None)
    except Exception: kimler={}
    for d in records: d['kilit_kim']=kimler.get(d.get('id'))
    return records

def _metin(value):
    """Her satir degerini JSON'a guvenle tasir (bytes/None/sayi)."""
    if isinstance(value,bytes):
        try: return value.decode('utf-8')
        except UnicodeDecodeError: return value.decode('latin-1','replace')
    return value

def _gorsel_bekleme_alanlari(d,path,source,gyazo_erisim):
    """2.6.0-P: gorsel_bekliyor = uzak kaynak ve sunucuda henüz kopyası yok (liste küçük resmi yer tutucuyla gelir, panel.js
    yeniden dener); gyazo_yeniden_sn = 'gyazo_acilmadi' iken .yok işaretinin kalan ömrü (yaklaşık, saniye)."""
    bekliyor=False
    if not path:
        if source=='gyazo': bekliyor=gyazo_erisim=='bekliyor'
        elif source in ('snappark','teamzone'):
            try: bekliyor=not COZUCU.dis_onbellek(d)
            except Exception: bekliyor=False
    yeniden=None
    if source=='gyazo_acilmadi':
        try: yeniden=COZUCU.gyazo_olumsuz_kalan(d)
        except Exception: yeniden=None
    return dict(gorsel_bekliyor=bool(bekliyor),gyazo_yeniden_sn=yeniden)

def kayit_sozluk(row):
    d={k:_metin(v) for k,v in dict(row).items()}
    d.setdefault('anahtar',None); d['anahtar']=d['anahtar'] if isinstance(d['anahtar'],str) and d['anahtar'] else 'id:'+str(d.get('id'))
    for name in ('link','gorsel2','gorsel_dosya','gorsel2_dosya','proje','kategori'):
        if d.get(name) is not None and not isinstance(d[name],str): d[name]=str(d[name])
    d['silindi']=1 if d.get('silindi') else 0; d['kt']=1 if d.get('kt') else 0
    d['red']=1 if d.get('red') else 0; d['reddedildi']=bool(d['red'])  # 2.6.3
    try: path,source=COZUCU.yerel_dosya(d)
    except Exception: path,source=None,'yok'
    # 2.3.2: gorsel_kaynak = yerel | gyazo | snappark | teamzone (sunucu üzerinden getirilir) | onedrive (kopyası yok) | kayip | yok
    try: link_kaynak=gorsel.link_turu_ve_kimlik(d.get('link') or '')[0]
    except Exception: link_kaynak='bos'
    # 2.6.0-P: Gyazo erişimi tek yerde (gyazo_erisim: kopya | bekliyor | acilmadi | None); 'acilmadi' = taze .yok işareti.
    try: gyazo_erisim=None if path else COZUCU.gyazo_erisim(d,yerel_bak=False)
    except Exception: gyazo_erisim=None
    if not path and gyazo_erisim in ('kopya','bekliyor'): source='gyazo'
    elif not path:
        try: source=COZUCU.dis_mumkun(d) or source
        except Exception: pass
    dosya=d.get('gorsel_dosya') or ''
    kayip=bool(str(dosya).strip()) and not path
    uzak=source in ('gyazo','snappark','teamzone')
    if kayip and not uzak: source='kayip'
    elif source=='yok' and link_kaynak=='onedrive': source='onedrive'
    elif source=='yok' and gyazo_erisim=='acilmadi': source='gyazo_acilmadi'  # 2.6.0-P: "Link açılmıyor" (gorsel_var False kalır)
    try: ikinci=COZUCU.ikinci_dosya(d)[0] or COZUCU.gyazo_mumkun(dict(d,_gorsel2=True)) or COZUCU.dis_mumkun(dict(d,_gorsel2=True))
    except Exception: ikinci=None
    d.update(gorsel_var=bool(path) or uzak,gorsel_yerel=bool(path),gorsel_kaynak=source,link_kaynak=link_kaynak,gorsel2_var=bool(ikinci),renk=renk(d['proje']),
             gorsel_kayip=kayip,gorsel_dosya_adi=(os.path.basename(str(dosya).replace('\\','/').rstrip('/')) or None) if kayip else None,
             izin_gyazo=yetki.gorsel_yonetimi_mi(g.yk) and not d['silindi'],izin_kt=kayit_izin(d,'kt'),izin_yorum=kayit_izin(d,'kt'),izin_duzenle=kayit_izin(d,'duzenle'),izin_sil=kayit_izin(d,'sil'),geri_al_olur=bool(d['silindi']))
    d.update(_gorsel_bekleme_alanlari(d,path,source,gyazo_erisim))  # 2.6.0-P: gorsel_bekliyor, gyazo_yeniden_sn (ayrı satır)
    # 2.3.1: kt yetkisi olmayan kullanıcı için onaysız kayıt 'uyar' modunda kırmızı rozet/şeritle işaretlenir.
    d['onay_uyari']=bool(_onaysiz_modu()=='uyar' and not d['izin_kt'] and not d['kt'] and not d['silindi'])
    link=d.get('link') or ''; d['dis_link']=link if re.match(r'^https?://',link) else None
    link2=d.get('gorsel2') or ''; d['dis_link2']=link2 if re.match(r'^https?://',link2) else None
    d['bekleme']=bekleme_bilgisi(d)  # 2.4.0: "Bekleme" rozeti (liste ve ayrıntı penceresi)
    # 2.5.1 (H): kategori başlığı (katalog adı / 'Manuel kayıt'), manuel mi, pencere metni; ham 'kategori' aynen kalır.
    from . import kategori_baslik as _kb
    try: _kb.kayit_alanlari(d,_kb.baslik_haritasi())
    except Exception: d.update(kategori_basligi=d.get('kategori') or '',kategori_manuel=False,kategori_gosterim=d.get('kategori') or '')
    d['kaynak_metni']=KAYNAK_ADLARI.get(d.get('kaynak') or '',d.get('kaynak') or '')
    d.setdefault('gorsel_dosya_adi',os.path.basename(str(d['gorsel_dosya'])) if d.get('gorsel_dosya') else None)
    d['gorsel2_dosya_adi']=os.path.basename(str(d['gorsel2_dosya'])) if d.get('gorsel2_dosya') else None
    # 2.5.4 (K1): hiç görseli olmayan kayıt (bağlantı, dosya, Telegram dosya kimliği, 2. görsel yok). Pencere "Bu kayıtta görsel yok"
    # yazar; düzenleme yetkisi olan "Düzenle" ile görsel bağlantısı ekleyebilir (gorsel_eklenebilir). Bu yol yalnız panelden
    # eklenen kayıt içindir; Telegram'dan yazılı gelen eski kayıtlar eskisi gibi kalır (görsel düzeltme talebiyle eklenir).
    d['gorselsiz']=gorselsiz_mi(d)
    d['gorsel_eklenebilir']=bool(d['gorselsiz'] and d.get('kaynak')=='panel' and d['izin_duzenle'] and not d['silindi'])
    d['giris_tipi_metni']=giris_tipi_metni(d)
    for name in ('file_id','file_unique_id','chat_id','gorsel_dosya','gorsel2_dosya'):
        d.pop(name,None)
    from . import gyazo_web as _gw;_gw.sozluk_alanlari(d,row)  # 2.6.0-Q: Gyazo ayrıntısı yalnız süperadmin ve sahipte
    _ham_hata_suz(d)  # 2.6.0 (R): ham otomatik işlem hatası yalnız yöneticiye (liste rozeti, Bekleyen, pencere)
    return d

def giris_tipi_metni(r):
    """Giriş tipinin okunur adı. 2.5.4 (K1): görselsiz panel kaydı 'Panel (görselsiz)' (bağlantılı panel kaydı 'Panel (bağlantı)')."""
    r=dict(r);tip=r.get('giris_tipi') or ''
    if tip=='panel' and gorselsiz_mi(r):return 'Panel (görselsiz)'
    return GIRIS_TIPI_ADLARI.get(tip,tip)

def gorselsiz_mi(r):
    """2.5.4 (K1): kayıtta hiçbir görsel izi yok mu? (link, gorsel_dosya, file_id, gorsel2, gorsel2_dosya hepsi boş)"""
    r=dict(r)
    return not any(personel_ozeti.kirp(r.get(ad)) for ad in GORSEL_IZI_ALANLARI)  # 2.6.2: SQL (kirp_sql) ile aynı karakter kümesi

# 2.6.2: Kayıtlar "Giriş tipi" süzgeci (giris=…; Kategori listesinde 'giris:<kod>'). Lead ID bir kategori değil giriş tipidir:
# Telegram botunda Lead ID ile (fotoğrafsız) gelen kayıt giris_tipi='yazili' ve lead_id doludur. Eski Excel aktarımı bağlantısız
# satırı da 'yazili' yazar (kaynak legacy_excel/excel, lead_id boş); o satırlar Lead ID kaydı sayılmaz (görselsiz süzgecine girer).
# gorselsiz = gorselsiz_mi ile aynı kural (NULL giris_tipi dahil), gorsel = tersi. API (/api/v1/kayitlar?giris=) aynı SQL'i kullanır.
# Kırpma iki tarafta da personel_ozeti.kirp / kirp_sql (boşluk, \t, \n, \r, NBSP); giris_tipi ve kaynak API'nin kaynak= süzgeci
# gibi kırpılıp harf duyarsız (UNICODE_NOCASE) karşılaştırılır.
GORSEL_IZI_ALANLARI=('link','gorsel_dosya','file_id','gorsel2','gorsel2_dosya')
_GORSELSIZ_SQL='('+' AND '.join(personel_ozeti.kirp_sql(ad)+"=''" for ad in GORSEL_IZI_ALANLARI)+')'
_KAYNAK_SQL=personel_ozeti.kirp_sql('kaynak')+' COLLATE UNICODE_NOCASE'
GIRIS_SUZGEC_SQL={
    'lead':"("+personel_ozeti.kirp_sql('giris_tipi')+" COLLATE UNICODE_NOCASE='yazili' AND "+_KAYNAK_SQL+" NOT IN ('legacy_excel','excel'))",
    'gorselsiz':_GORSELSIZ_SQL,
    'panel':_KAYNAK_SQL+"='panel'",
    'gorsel':'NOT '+_GORSELSIZ_SQL,
}
# (kod, liste adı, süzgeç notu adı, dönem notundaki ad)
GIRIS_SUZGECLERI=(('lead','Lead ID ile eklenenler (görselsiz)','Lead ID ile eklenenler','Lead ID ile eklenen'),
                  ('gorselsiz','Görselsiz kayıtlar (Lead ID + panel)','Görselsiz kayıtlar','görselsiz'),
                  ('panel','Panelden eklenenler','Panelden eklenenler','panelden eklenen'),
                  ('gorsel','Görselli kayıtlar (fotoğraf / bağlantı)','Görselli kayıtlar','görselli'))
GIRIS_ON_EK='giris:'
app.jinja_env.globals['giris_suzgecleri']=GIRIS_SUZGECLERI

def giris_sql(kod):
    """2.6.2: giriş tipi süzgecinin WHERE parçası (parametresiz); bilinmeyen ya da boş kod → None."""
    return GIRIS_SUZGEC_SQL.get(str(kod or '').strip().lower())

def giris_adi(kod,sutun=1):
    """2.6.2: giriş tipi süzgecinin adı (1 liste, 2 süzgeç notu, 3 dönem notu)."""
    for x in GIRIS_SUZGECLERI:
        if x[0]==kod: return x[sutun]
    return ''

def _sayfa_boyu(args):
    try: size=int(args.get('boy',AYAR.get('SAYFA_BOYU',48)))
    except (TypeError,ValueError): size=AYAR.get('SAYFA_BOYU',48)
    return size if size in SAYFA_BOYLARI else AYAR.get('SAYFA_BOYU',48)

def _kayit_args():
    """Kayıt listesi sorgusunu okunur hale getirir: ters tarih aralığı 400 yerine düzeltilip uyarıyla gösterilir."""
    args=MultiDict(request.args.to_dict(flat=False)); uyari=None
    t1=(args.get('tarih1') or '').strip(); t2=(args.get('tarih2') or '').strip()
    if t1 and t2 and t1>t2:
        try: datetime.strptime(t1,'%Y-%m-%d'); datetime.strptime(t2,'%Y-%m-%d'); gecerli=True
        except ValueError: gecerli=False
        if gecerli:
            args.setlist('tarih1',[t2]); args.setlist('tarih2',[t1])
            uyari='Başlangıç tarihi bitişten sonraydı; tarihler yer değiştirildi ('+t2+' → '+t1+').'
    if args.get('tarihsiz')=='1' and (t1 or t2):
        args.setlist('tarihsiz',['']); uyari='Tarih aralığı girildiği için "yalnız tarihsiz kayıtlar" seçimi kaldırıldı.'
    return args,uyari

# 2.4.0: liste sırası. eski = en uzun bekleyen önce (başlangıç zamanı hatırlatmalarla aynı ifade), yeni = en yeni tarih önce.
SIRALAMALAR={'eski':"COALESCE("+hatirlatma.BASLANGIC_SQL+",'9999') ASC,id ASC",'yeni':"COALESCE(tarih,'0000') DESC,id DESC"}

# 2.4.0: Kayıtlar gelişmiş süzgeçleri ve Çıktı sayfasındaki hızlı tarih düğmeleri (tarihleri panel.js İstanbul takvimiyle doldurur;
# hafta pazartesi başlar). Kod adları panel.js HIZLI_DONEM ile aynıdır.
HIZLI_DONEMLER=(('bugun','Bugün'),('bu_hafta','Bu hafta'),('gecen_hafta','Geçen hafta'),('bu_ay','Bu ay'),('gecen_ay','Geçen ay'))
app.jinja_env.globals['hizli_donemler']=HIZLI_DONEMLER
app.jinja_env.globals.update(yetki_seviyeleri=yetki.SEVIYELER,yetki_seviye_adlari=yetki.SEVIYE_ADLARI)  # 2.5.1 (I): Kullanıcılar formları

# 2.5.4 (K2): Kayıtlar sayfasının dönemi. Adreste dönem yoksa liste İstanbul takvimiyle içinde bulunulan ayı gösterir
# (ana sayfadaki personel kartı gibi). 'donem' parametresi hızlı düğme kodlarını (HIZLI_DONEMLER) ve 'hepsi'yi (tüm tarihler) alır;
# tarih1/tarih2 verilmişse onlar geçerlidir (özel aralık). Arama (q) yapılıyorsa ve dönem seçilmemişse tüm tarihlerde aranır.
# Bekleyen onaylar sayfası (/bekleyen) ve Çıktı sayfası (/disa-aktar) bu kuraldan etkilenmez.
KAYIT_VARSAYILAN_DONEM='bu_ay'
_KAYIT_DONEM_PO={'bugun':'bugun','bu_hafta':'hafta','gecen_hafta':'gecen_hafta','bu_ay':'ay','gecen_ay':'gecen_ay'}  # personel_ozeti.donem_araligi kodları
KAYIT_DONEM_ADLARI=dict(HIZLI_DONEMLER,hepsi='Tüm tarihler',ozel='Özel aralık',tarihsiz='Yalnız tarihsiz kayıtlar')
AY_ADLARI=('Ocak','Şubat','Mart','Nisan','Mayıs','Haziran','Temmuz','Ağustos','Eylül','Ekim','Kasım','Aralık')

def _donem_simdi():
    """Dönem hesabının 'şimdi'si: sunucu yerel saati. Kayıt tarihleri de bu saatle yazılır (db.simdi(), bot) ve ana sayfadaki
    personel kartı da bu takvimi kullanır; sunucu Europe/Istanbul saatindedir (Dockerfile ve compose.yaml: TZ=Europe/Istanbul).
    Tarayıcının saatine bakılmaz. Testler değiştirebilir."""
    return datetime.now()

def _istanbul_bugun():
    """Dönem takviminin bugünü (sunucu yerel saati = İstanbul)."""
    return _donem_simdi().date()

def kayit_donem_araligi(kod,bugun=None):
    """Hızlı dönem kodu → (başlangıç, bitiş) tarihleri; hafta pazartesi başlar, 'bu ay' ayın 1'inden bugüne."""
    return personel_ozeti.donem_araligi(_KAYIT_DONEM_PO[kod],bugun or _istanbul_bugun())

def tr_tarih_araligi(t1,t2,bugun=None):
    """'1–15 Kasım', '28 Ekim – 3 Kasım', '30 Kasım'; bu yılın dışındaysa yıl eklenir."""
    yil=(bugun or _istanbul_bugun()).year
    def gun(d,yaz): return '%d %s%s' % (d.day,AY_ADLARI[d.month-1],' %d' % d.year if yaz else '')
    if t1 and t2:
        yaz=t1.year!=yil or t2.year!=yil
        if t1==t2: return gun(t1,yaz)
        if (t1.year,t1.month)==(t2.year,t2.month): return '%d–%s' % (t1.day,gun(t2,yaz))
        return gun(t1,yaz and t1.year!=t2.year)+' – '+gun(t2,yaz)
    if t1: return gun(t1,t1.year!=yil)+' ve sonrası'
    if t2: return gun(t2,t2.year!=yil)+' ve öncesi'
    return ''

def _kayit_donemi(args):
    """Kayıtlar listesinin dönemini çözer; args (MultiDict) yerinde değişir: hızlı dönemin tarihleri tarih1/tarih2'ye yazılır.
    Dönüş: kod (bugun|bu_hafta|gecen_hafta|bu_ay|gecen_ay|hepsi|ozel|tarihsiz), ad, etiket, varsayılan mı, adreste yazılı mı,
    arama yüzünden mi tüm tarihler, kullanıcının girdiği tarihler ve Excel bağlantısına yazılacak kod."""
    ham=str(args.get('donem','') or '').strip().lower()
    if ham not in _KAYIT_DONEM_PO and ham!='hepsi': ham=''
    t1=str(args.get('tarih1','') or '').strip(); t2=str(args.get('tarih2','') or '').strip()
    tarihsiz=args.get('tarihsiz')=='1' and not (t1 or t2)
    bugun=_istanbul_bugun()
    acik=bool(ham or t1 or t2 or tarihsiz)
    if tarihsiz: kod='tarihsiz'
    elif t1 or t2:
        kod='ozel'  # hızlı düğmenin doldurduğu tarihler bir döneme denk geliyorsa o dönemin adıyla gösterilir: önce adresteki
        # dönem kodu (tıklanan düğme), yoksa en dar dönem (ayın 1'inde "Bugün" "Bu ay" görünmesin; pazartesi "Bugün" "Bu hafta" değil)
        for k in ([ham] if ham in _KAYIT_DONEM_PO else [])+list(_KAYIT_DONEM_PO):
            b,s=kayit_donem_araligi(k,bugun)
            if (t1,t2)==(b.isoformat(),s.isoformat()): kod=k; break
    elif ham: kod=ham
    elif str(args.get('q','') or '').strip(): kod='hepsi'
    else: kod=KAYIT_VARSAYILAN_DONEM
    bas=son=None
    if kod in _KAYIT_DONEM_PO:
        bas,son=kayit_donem_araligi(kod,bugun)
        if not (t1 or t2): args.setlist('tarih1',[bas.isoformat()]); args.setlist('tarih2',[son.isoformat()])
    elif kod=='ozel':
        try:
            bas=datetime.strptime(t1,'%Y-%m-%d').date() if t1 else None
            son=datetime.strptime(t2,'%Y-%m-%d').date() if t2 else None
        except ValueError: bas=son=None  # bozuk tarih: _filtre_sql 400 verir
    arama=kod=='hepsi' and not acik
    ad=KAYIT_DONEM_ADLARI[kod]; aralik=tr_tarih_araligi(bas,son,bugun)
    etiket=ad+(' · '+aralik if aralik else '')+(' (arama)' if arama else '')
    onay=_tarih_alani(args)=='onay' and kod not in ('hepsi','tarihsiz')
    if onay: etiket+=' (onay zamanına göre)'
    # Düzeltme turu: "Onay zamanı" ölçütü + adreste dönem yok (varsayılan ay) → ay yalnız Onaylı sekmesinde onay zamanına uygulanır;
    # Onay bekleyen / Silinen / Tümü sekmelerinde eklenme tarihine (onay bekleyenlerin onay zamanı yoktur; sekme boşalmasın).
    return dict(kod=kod,ad=ad,aralik=aralik,etiket=etiket,varsayilan=kod==KAYIT_VARSAYILAN_DONEM,acik=acik,arama=arama,
                secim=kod if ham and kod==ham else '',onay_varsayilan=onay and not acik,onay_etkisiz=False,
                girilen=dict(tarih1=t1,tarih2=t2),
                # Excel bağlantısının dönem kodu; varsayılan ay + onay ölçütünde yazılmaz (yazılırsa açık dönem sayılır, sekme kuralı değişir)
                url_kodu=kod if kod not in ('ozel','tarihsiz') and not (t1 or t2) and not (onay and not acik) else '')

def _donem_sekme_args(args,donem,durum):
    """Bir sekmenin (durum) sorgu parametreleri. Varsayılan ay + "Onay zamanı" ölçütünde Onaylı dışındaki sekmeler eklenme
    tarihine göre süzülür (bkz. _kayit_donemi onay_varsayilan); diğer durumlarda yalnız 'durum' değişir."""
    a=args.to_dict(flat=False); a['durum']=[durum]
    if donem and donem.get('onay_varsayilan') and durum!='onayli': a.pop('tarih_alani',None)
    return MultiDict(a)

def _donem_sekmeye_uygula(args,izinli,donem,where,par,f,bekleyen_kapsam):
    """_filtre_sql sonucunu sekmeye göre düzeltir: varsayılan ay + onay ölçütünde Onaylı dışındaki sekme eklenme tarihine göre
    yeniden süzülür, çip "(eklenme tarihine göre)" der; f['tarih_alani'] formda kullanıcının seçimi (onay) olarak kalır."""
    if not (donem and donem.get('onay_varsayilan')) or f['durum']=='onayli': return where,par,f
    where,par,f=_filtre_sql(_donem_sekme_args(args,donem,f['durum']),izinli,bekleyen_kapsam=bekleyen_kapsam)
    f['tarih_alani']='onay'; donem['onay_etkisiz']=True
    donem['etiket']=donem['etiket'].replace(' (onay zamanına göre)',' (eklenme tarihine göre)')
    return where,par,f

def _siralama(args,durum):
    """'sirala' parametresi (eski|yeni); verilmemişse her sekmede yeni (2.5.4 K2: Onay bekleyen de en yeni önce)."""
    v=str(args.get('sirala','') or '').strip().lower()
    if v in SIRALAMALAR: return v
    return 'yeni'

def _etkin_suzgec_sayisi(f):
    """Telefonda kapalı süzgeç düğmesindeki "N etkin" sayısı (proje seçimi, kategori, arama, tarih aralığı vb. birer sayılır).
    2.5.4 (K2): varsayılan dönem (bu ay) ve aramanın getirdiği "tüm tarihler" sayılmaz; başka dönem ya da tarih aralığı sayılır.
    Kullanıcının girdiği tarihler (Hızlı düğmeyle doldurulanlar dahil) varsayılan aya eşit olsa da sayılır; varsayılan ayda
    "Onay zamanı" ölçütü sonucu değiştiriyorsa (Onaylı sekmesi) o da sayılır."""
    adlar=('proje','kategori','kategori_yazim','q','ekleyen','tarihsiz','bekleme','bant','personel','ekleyen_ad','tip','silinmemis','giris')
    n=sum(1 for ad in adlar if f.get(ad))
    d=f.get('donem') if isinstance(f.get('donem'),dict) else None
    if d is not None:
        girilen=d['girilen']['tarih1'] or d['girilen']['tarih2']
        if (d['kod'] not in (KAYIT_VARSAYILAN_DONEM,'tarihsiz') and not d['arama']) or girilen: n+=1
        elif d.get('onay_varsayilan') and not d.get('onay_etkisiz'): n+=1
    elif f.get('tarih1') or f.get('tarih2'): n+=1
    return n

def _gyazo_hazir():
    """Sunucuda Gyazo anahtarı tanımlı mı (yalnız evet/hayır; anahtarın kendisi sayfaya hiç yazılmaz)."""
    return bool(os.environ.get('GYAZO_TOKEN','').strip())

@app.route('/kayitlar')
@giris_gerekli
def kayitlar():
    c=baglanti(); allowed=yetki.izinli_projeler(g.yk,projeler()); args,uyari=_kayit_args(); donem=_kayit_donemi(args)
    where,par,f=_filtre_sql(args,allowed,bekleyen_kapsam=True)
    where,par,f=_donem_sekmeye_uygula(args,allowed,donem,where,par,f,True); f['donem']=donem
    try: page=max(1,int(args.get('s','1')))
    except ValueError: abort(400,'Geçersiz sayfa.')
    size=_sayfa_boyu(args); total=c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {where}',par).fetchone()[0]
    pages=max(1,(total+size-1)//size); page=min(page,pages)
    sirala=_siralama(args,f['durum'])
    rows=c.execute(f"SELECT * FROM kayitlar WHERE {where} ORDER BY {SIRALAMALAR[sirala]} LIMIT ? OFFSET ?",(*par,size,(page-1)*size)).fetchall()
    cats=_kategori_secenekleri(f.get('proje_etkin') or allowed)  # 2.5.1 (H): başlıklar (katalog + Manuel kayıt + (boş))
    counts={}
    for s in ('bekleyen','onayli','reddedilen','silinen','hepsi'):
        w,p,_=_filtre_sql(_donem_sekme_args(args,donem,s),allowed,bekleyen_kapsam=True)
        counts[s]=c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {w}',p).fetchone()[0]
    # 2.4.0: "Onay bekleyen" sayısı yalnız onay yetkisi olan projeleri sayar; yalnız görüntüleyebildiği projelerdeki bekleyenler ayrı notta.
    bekleyen_disi=None
    a=_donem_sekme_args(args,donem,'bekleyen').to_dict(flat=False); _,_,fb=_filtre_sql(MultiDict(a),allowed,bekleyen_kapsam=True)  # 2.5.4: sekme kuralı (varsayılan ay + onay ölçütü → eklenme tarihi)
    if fb.get('bekleyen_disi'):
        a['proje']=list(fb['bekleyen_disi']); w,p,_=_filtre_sql(MultiDict(a),allowed)
        n=c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {w}',p).fetchone()[0]
        if n: bekleyen_disi=dict(adet=n,url=url_degistir(proje=list(fb['bekleyen_disi']),durum='bekleyen',s='',ac='',sirala=''),projeler=fb['bekleyen_disi'])
    # 2.5.4 (K2): dönem yüzünden görünmeyen onay bekleyenler (tek sayım, tarih süzgeci olmadan): "Bu ay dışında N … — Tümünü göster".
    donem_disi=None
    # Onay zamanı ölçütü bekleyen sekmesine de uygulanıyorsa (adreste dönem ya da tarih varken) gizlenme nedeni dönem değildir: not yok.
    if f['durum']=='bekleyen' and donem['kod']!='hepsi' and not (_tarih_alani(args)=='onay' and not donem.get('onay_etkisiz')):
        a=_donem_sekme_args(args,donem,'bekleyen').to_dict(flat=False)
        for ad in ('tarih1','tarih2','tarihsiz'): a.pop(ad,None)
        w,p,_=_filtre_sql(MultiDict(a),allowed,bekleyen_kapsam=True)
        n=c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {w}',p).fetchone()[0]-counts['bekleyen']
        if n>0: donem_disi=dict(adet=n,ad='Bu ay' if donem['kod']=='bu_ay' else 'Seçili dönem',
                                url=url_degistir(donem='hepsi',tarih1='',tarih2='',tarihsiz='',durum='bekleyen',s='',ac=''))
    # 2.6.2: giriş tipi süzgeci açıkken dönem dışında kalan aynı türden kayıtlar (aynı sekme ve süzgeçler, tarih hariç).
    donem_disi_giris=None
    if f.get('giris') and donem['kod']!='hepsi':
        a=_donem_sekme_args(args,donem,f['durum']).to_dict(flat=False)
        for ad in ('tarih1','tarih2','tarihsiz'): a.pop(ad,None)
        w,p,_=_filtre_sql(MultiDict(a),allowed,bekleyen_kapsam=True)
        n=c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {w}',p).fetchone()[0]-total
        if n>0: donem_disi_giris=dict(adet=n,ad='Bu ay' if donem['kod']=='bu_ay' else 'Seçili dönem',tur=giris_adi(f['giris'],3),
                                      url=url_degistir(donem='hepsi',tarih1='',tarih2='',tarihsiz='',durum=f['durum'],s='',ac=''))
    if donem_disi_giris and donem_disi: donem_disi=None  # Onay bekleyen sekmesinde iki not aynı sayıyı verir; yalnız giriş tipi notu kalır
    records=[kayit_sozluk(r) for r in rows]
    _kilit_rozetleri(c,records)  # 2.5.1 (G): "🔒 <ad> inceliyor" rozeti
    toplu_kt=any(yetki.izin(g.yk,p,'kt') for p in (f.get('proje_etkin') or allowed))
    view=args.get('gorunum','tablo')
    if view not in ('tablo','kart','galeri'): view='tablo'
    try: acik=int(args.get('ac','') or 0)
    except ValueError: acik=0
    try: yorum=int(args.get('yorum','') or 0)
    except ValueError: yorum=0
    if acik<=0: acik=0
    if not (0<yorum<2**31): yorum=0
    # 'uyar' modu: arama sonucu yalnız onaysız (kt yetkisi olmayan projelerdeki, silinmemiş) kayıt içeriyor ve aynı arama için
    # HİÇBİR sekmede onaylı kanıt yoksa uyarı; onaylı kanıt başka sekmedeyse yalnız yönlendirici bilgi notu.
    onaysiz_uyari=None;onayli_notu=None
    if f.get('q') and f.get('kt_yok') and _onaysiz_modu()=='uyar':
        places=','.join('?'*len(f['kt_yok']))
        listelenen=c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {where} AND silindi=0 AND kt=0 AND proje IN ({places})'  # onaysız = bekleyen + reddedilen (2.6.3)
                         ,(*par,*f['kt_yok'])).fetchone()[0]
        tum=args.to_dict(flat=False);tum['durum']=['hepsi'];w_tum,p_tum,_=_filtre_sql(MultiDict(tum),allowed)
        onayli_tum=c.execute(f'SELECT COUNT(*) FROM kayitlar WHERE {w_tum} AND kt=1 AND silindi=0',p_tum).fetchone()[0]
        if listelenen and not onayli_tum: onaysiz_uyari=('Aradığınız personel için onaylı kanıt yok; %d onaysız kayıt listelendi.' if f.get('arama_modu')=='personel' else 'Aradığınız ID için onaylı kanıt yok; %d onaysız kayıt listelendi.') % listelenen  # 2.6.0-P
        elif onayli_tum and f['durum'] in ('bekleyen','reddedilen','silinen'): onayli_notu=onayli_tum
    ekle=_ekleme_baglami() if _ekleme_projeleri() else None  # 2.3.6: 'Kanıt ekle' düğmesi ve penceresi (jeton pencere açılınca alınır)
    etkin=_etkin_suzgec_sayisi(f)
    return render_template('kayitlar.html',donem_disi=donem_disi,donem_disi_giris=donem_disi_giris,bekleyen_disi=bekleyen_disi,sirala=sirala,sirala_varsayilan=_siralama(MultiDict(),f['durum']),etkin_suzgec=etkin,
                           kategori_secili=_kategori_secili(cats,f.get('kategori'),f.get('proje_etkin') or allowed),
                           kapsam_notu=_kapsam_notu(f.get('proje_etkin') or allowed),
                           gyazo_hazir=_gyazo_hazir(),bekleme_uyari_saat=_bekleme_esikleri()[0],ekle=ekle,kayitlar=records,toplam=total,sayfa=page,sayfa_sayisi=pages,f=f,izinli=allowed,kategoriler=cats,gorunum=view,sayac=counts,sayfa_boyu=size,sayfa_boylari=SAYFA_BOYLARI,toplu_kt=toplu_kt,uyari=uyari,acik_kayit=acik or None,acik_yorum=(yorum if acik and yorum else None),onaysiz_uyari=onaysiz_uyari,onayli_notu=onayli_notu,hatirlatma_gun=_hatirlatma_gun(),damga=_degisiklik_damgasi() or '',filtre_aktif=bool(etkin),bos_deger=personel_ozeti.BOS_DEGER)

@app.route('/kayit/<int:kid>')
@giris_gerekli
def kayit_json(kid):
    r=_kayit_al(kid,'oku')
    try:
        d=kayit_sozluk(r)
        can_view=kayit_izin(r,'gorsel')
        d['gorsel_url']=url_for('gorsel_goster',kid=kid) if can_view and d['gorsel_var'] else None
        d['kucuk_url']=url_for('kucuk_goster',kid=kid) if can_view and d['gorsel_var'] else None
        d['indir_url']=url_for('gorsel_goster',kid=kid,indir=1) if can_view and d['gorsel_var'] else None
        d['gorsel2_url']=url_for('gorsel_goster',kid=kid,ikinci=1) if can_view and d['gorsel2_var'] else None
        d['kucuk2_url']=url_for('kucuk_goster',kid=kid,ikinci=1) if can_view and d['gorsel2_var'] else None
        from . import discussion
        d['yorumlar']=[{k:_metin(v) for k,v in dict(x).items()} for x in baglanti().execute('SELECT id,kullanici,metin,zaman,yanit_id,alici,tur FROM yorumlar WHERE kayit_id=? ORDER BY id',(kid,))]
        try: d['yorum_alicilari']=discussion.recipients(baglanti(),r['proje'],g.k['kullanici_adi'],r) if d['izin_yorum'] else []
        except Exception: d['yorum_alicilari']=[]
        from . import bot_bildirim; d['tg_ekleyen']=bool(d['izin_yorum'] and bot_bildirim.tg_hedef(r) and bot_bildirim.soru_acik())  # 2.4.0: "Ekleyene sor (Telegram)"
        from .guvenli_log import log_row
        d['soru_cevaplar']=_question_answers(r)
        from . import gyazo_web as _gw;_gw.json_alanlari(d,r)  # 2.6.0-Q: yönetici değilse gyazo_hazir/bekliyor False, gyazo_is None
        d['gorsel_bozuk']=False
        try:
            if d['gorsel_yerel']:
                yol,_=COZUCU.yerel_dosya(dict(r)); d['gorsel_bozuk']=bool(yol) and not COZUCU.gecerli(yol)
        except Exception: d['gorsel_bozuk']=False
        try:  # 2.5.0 (B): düzeltme talepleri (açma izni, kaydın talepleri, form seçenekleri)
            from . import talep_web; d.update(talep_web.modal_bilgisi(baglanti(),r))
        except Exception: d.setdefault('talepler',[]); d['talep_olur']=False
        try:  # 2.5.1 (G): inceleme kilidi (kim inceliyor; bu kişi kilit alır mı; kaldırabilir mi)
            from . import kilit; d['kilit']=kilit.durum(baglanti(),kid,g.k['kullanici_adi'])
            d['kilit_olur']=kilit_olur(r['proje']); d['kilit_kaldirabilir']=bool(g.yk.get('admin'))
        except Exception: d['kilit']=None; d['kilit_olur']=False; d['kilit_kaldirabilir']=False
        # 2.6.0 (R): kayıt penceresinin "İşlem geçmişi" bölümü yalnız süperadmin ve sahipte (proje kullanıcısında sorgulanmaz).
        d['gecmis_olur']=bool(g.yk.get('admin'))
        try: d['gecmis']=[log_row(x) for x in baglanti().execute('SELECT zaman,kullanici,islem,eski,yeni,aciklama FROM denetim WHERE anahtar=? ORDER BY id DESC LIMIT 30',(r['anahtar'],))] if r['anahtar'] and d['gecmis_olur'] else []
        except Exception: d['gecmis']=[]
        # 2.6.0 (R): otomatik işlemin ham hata metni yalnız yöneticiye; proje kullanıcısına genel bir işaret gider (şerit
        # "yöneticinize bildirin" der). Arşiv'den yeniden ilişkilendirme yalnız sahipte (teknik yüzey).
        d['ham_hata_olur']=bool(g.yk.get('admin'))
        if d.get('bekleyen_hata') and not d['ham_hata_olur']:d['bekleyen_hata']=HAM_HATA_GENEL
        d['arsiv_olur']=bool(yetki.teknik_mi(g.yk))
        return jsonify(d)
    except Exception as error:
        app.logger.exception('kayit_json %s: %s',kid,type(error).__name__)
        return jsonify(ok=False,hata='Kayıt ayrıntısı okunamadı; sunucu kaydı hazırlarken hata oluştu. Yöneticinize bildirin.',kod=500),500

def _kayit_al(kid,action):
    if not isinstance(kid,int) or kid<0 or kid>SQLITE_EN_BUYUK_TAMSAYI: _json_hata(404,'Kayıt bulunamadı; silinmiş veya taşınmış olabilir.')
    r=baglanti().execute('SELECT * FROM kayitlar WHERE id=?',(kid,)).fetchone()
    if not r: _json_hata(404,'Kayıt bulunamadı; silinmiş veya taşınmış olabilir.')
    if yetki.izin(g.yk,r['proje'],action) and not _kayit_kapsamda(r):
        # 2.5.6 (M): kategori kapsamı dışındaki kayıt: görüntülemede varlığı bile söylenmez (404); işlemlerde 403.
        if action in ('oku','gorsel'): _json_hata(404,'Kayıt bulunamadı; silinmiş veya taşınmış olabilir.')
        _json_hata(403,'Bu kayıt kategori yetkinizin dışında.',proje=r['proje'])
    if not kayit_izin(r,action): _json_hata(403,'Bu kayıt için yetkiniz yok; kayıt '+str(r['proje'] or '?')+' projesine ait.',proje=r['proje'])
    # 2.3.1 'gizle': kt yetkisi olmayan kullanıcıya onaysız (ya da silinmiş) kayıt ayrıntı/görsel olarak da verilmez (404 değil 403).
    if _onaysiz_modu()=='gizle' and not kayit_izin(r,'kt') and (not r['kt'] or r['silindi']):
        if r['silindi']: _json_hata(403,'Bu kayıt silinmiş; size gösterilmez.',neden='silindi')
        _json_hata(403,'Bu kaydın onayı yok; yalnız onaylı kayıtlar gösterilir.',neden='onay_yok')
    return r

def _hatirlatmalari_kapat(c,kid):
    """2.3.1: onaylanan ya da silinen kaydın açık hatırlatmaları okundu olur (zil sayacı düşer); akış da bunları süzer.
    2.5.0: gövde app/kayit_islem.py'de (düzeltme talepleri de aynı yardımcıyı kullanır)."""
    from . import kayit_islem; kayit_islem.hatirlatmalari_kapat(c,kid)

def _kayit_bildirimlerini_kapat(c,kid):
    """2.4.0: kayıt onaylanınca, onayı kaldırılınca, silinince ya da geri alınınca o kayda ait 'Yeni kanıt' satırları ve kayda özel
    hatırlatmalar HERKES için okundu olur (zil bir daha bu kaydı göstermez). Soru / yanıt / yorum satırlarına dokunulmaz;
    proje özeti, gün sonu ve bekleyen özeti gibi listeye bağlı satırlar da kalır (_hatirlatmalari_kapat ile aynı kural)."""
    from . import kayit_islem; kayit_islem.kayit_bildirimlerini_kapat(c,kid)  # 2.5.0: gövde app/kayit_islem.py'de

def _bildirim_onay_acik():
    """2.4.0 BILDIRIM_ONAY (varsayılan 0): 1 ise onay / onay kaldırma diğer proje sorumlularına bildirim olarak da gider.
    İşlem geçmişi (denetim) bu ayardan etkilenmez."""
    return hatirlatma.ayarlar(AYAR)['bildirim_onay']

def version_check(r):
    v=request.form.get('surum')
    if v is not None and str(r['surum'])!=v:
        _json_hata(409,'Bu kayıt az önce başka bir kullanıcı tarafından değiştirildi. Yenileyip tekrar deneyin.')

def _kt_uygula(c,r,v):
    """Tek kayit icin onay/onay kaldirma; kayit_kt ve toplu-kt ayni kurali kullanir.
    2.5.0: gövde app/kayit_islem.kt_uygula (onay bildirimleri, Telegram notu ve denetim aynı)."""
    from . import kayit_islem
    kayit_islem.kt_uygula(c,r,v,g.k['kullanici_adi'],ip(),bildirim_onay=_bildirim_onay_acik())

def _islem_hatasi(hata):
    """2.5.0: kayit_islem.IslemHatasi → JSON hata yanıtı (abort)."""
    _json_hata(hata.kod,hata.mesaj,**hata.ek)

@app.route('/kayit/<int:kid>/kt',methods=['POST'])
@giris_gerekli
def kayit_kt(kid):
    c=baglanti()
    with db.transaction(c):
        r=_kayit_al(kid,'kt'); version_check(r)
        if r['silindi']: _json_hata(400,'Silinen kayıt onaylanamaz; önce geri alın.')
        v=1 if request.form.get('deger','1')=='1' else 0
        # 2.6.3: durum zaten istenen gibiyse (ör. reddedilmiş ya da bekleyen kayıtta onay kaldırma) hiçbir alan yazılmaz
        # (toplu-kt'deki 'zaten' kuralı); reddedilmiş kaydı onaylamak kt=0 → 1 olduğu için işlenir.
        if (1 if r['kt'] else 0)==v:return jsonify(ok=True,kt=v,degisiklik=False,damga=_degisiklik_damgasi())
        from . import kayit_islem
        try:_kt_uygula(c,r,v)
        except kayit_islem.IslemHatasi as hata:_islem_hatasi(hata)  # 2.5.1 (G): başkası inceliyor (409)
        db.degisti(c)
    return jsonify(ok=True,kt=v,degisiklik=True,damga=_degisiklik_damgasi())

@app.route('/kayitlar/toplu-kt',methods=['POST'])
@giris_gerekli
def kayitlar_toplu_kt():
    payload=request.get_json(silent=True) if request.is_json else None
    raw=(payload or {}).get('ids') if payload else request.form.getlist('ids')
    if isinstance(raw,str): raw=raw.split(',')
    if not isinstance(raw,list): _json_hata(400,'Geçersiz kayıt listesi.')
    try: ids=list(dict.fromkeys(_kimlik(x) for x in raw if str(x).strip()))
    except (TypeError,ValueError): _json_hata(400,'Geçersiz kayıt listesi.')
    if not ids: _json_hata(400,'Önce en az bir kayıt seçin.')
    if len(ids)>300: _json_hata(400,'Tek seferde en çok 300 kayıt işlenebilir.')
    deger=(payload or {}).get('deger') if payload else request.form.get('deger','1')
    v=1 if str(deger if deger is not None else '1')=='1' else 0
    # 2.5.0 (D): isteğe bağlı sürüm denetimi (Bekleyen onaylar toplu onayı): JSON {"surumler":{"12":3}} ya da form surumler=12:3.
    # Sürümü değişmiş kayıt atlanır ('degismis'); sürüm verilmeyen kayıt eskisi gibi işlenir.
    surumler={}
    ham_surum=(payload or {}).get('surumler') if payload else request.form.getlist('surumler')
    try:
        if isinstance(ham_surum,dict): surumler={int(k):int(x) for k,x in ham_surum.items()}
        elif isinstance(ham_surum,list): surumler={int(x.split(':')[0]):int(x.split(':')[1]) for x in ham_surum if str(x).strip()}
    except (TypeError,ValueError,IndexError,AttributeError): _json_hata(400,'Geçersiz sürüm listesi.')
    c=baglanti(); result=dict(ok=True,kt=v,degisen=0,atlanan=0,yetkisiz=0,silinen=0,bulunamadi=0,zaten=0,degismis=0,kilitli=0,kilitli_adlar=[],kilitli_ids=[],ids=[])
    from . import kilit
    with db.transaction(c):
        for kid in ids:
            r=c.execute('SELECT * FROM kayitlar WHERE id=?',(kid,)).fetchone()
            if not r: result['bulunamadi']+=1; continue
            if not kayit_izin(r,'kt'): result['yetkisiz']+=1; continue
            if r['silindi']: result['silinen']+=1; continue
            if kid in surumler and surumler[kid]!=r['surum']: result['degismis']+=1; continue
            if (1 if r['kt'] else 0)==v: result['zaten']+=1; continue
            sahip=kilit.baskasinin(c,kid,g.k['kullanici_adi'])  # 2.5.1 (G): başkasının incelediği kayıt atlanır
            if sahip:
                result['kilitli']+=1; result['kilitli_ids'].append(kid); ad=sahip['ad'] or sahip['kullanici_adi']
                if ad not in result['kilitli_adlar']: result['kilitli_adlar'].append(ad)
                continue
            _kt_uygula(c,r,v); result['degisen']+=1; result['ids'].append(kid)
        if result['degisen']: db.degisti(c)
    result['atlanan']=result['yetkisiz']+result['silinen']+result['bulunamadi']+result['zaten']+result['degismis']+result['kilitli']
    parts=[('%d kayıt onaylandı' if v else '%d kaydın onayı kaldırıldı') % result['degisen']]
    if result['zaten']: parts.append('%d kayıt zaten bu durumdaydı' % result['zaten'])
    if result['silinen']: parts.append('%d silinmiş kayıt atlandı' % result['silinen'])
    if result['yetkisiz']: parts.append('%d kayıt için yetki yok' % result['yetkisiz'])
    if result['bulunamadi']: parts.append('%d kayıt bulunamadı' % result['bulunamadi'])
    if result['degismis']: parts.append('%d kayıt bu arada başka biri tarafından değiştirildi, atlandı' % result['degismis'])
    if result['kilitli']: parts.append('%d kayıt başkası incelediği için atlandı (%s)' % (result['kilitli'],', '.join(result['kilitli_adlar'])))
    result['mesaj']='; '.join(parts)+'.'
    result['damga']=_degisiklik_damgasi()
    return jsonify(result)

@app.route('/kayit/<int:kid>/red',methods=['POST'])
@giris_gerekli
def kayit_red(kid):
    """2.6.3: Reddet (deger=1, isteğe bağlı sebep) / Reddi geri al (deger=0). Onay (kt) yetkisi gerekir. Reddetme yalnız onay
    bekleyen kayıtta; onaylıda ve silinmişte 400. Reddedilmiş kaydı onaylamak mevcut /kt yoluyla yapılır (red temizlenir)."""
    c=baglanti()
    from . import kayit_islem
    with db.transaction(c):
        r=_kayit_al(kid,'kt'); version_check(r)
        v=1 if request.form.get('deger','1')=='1' else 0
        try:degisti=kayit_islem.red_uygula(c,r,v,g.k['kullanici_adi'],ip(),request.form.get('sebep') or '',bildirim_onay=_bildirim_onay_acik())
        except kayit_islem.IslemHatasi as hata:_islem_hatasi(hata)  # 400 (onaylı / silinmiş) ya da 409 (başkası inceliyor)
        if degisti: db.degisti(c)
    return jsonify(ok=True,red=v,degisiklik=bool(degisti),damga=_degisiklik_damgasi())

GYAZO_DURUM_ADLARI={'bekliyor':'Sırada bekliyor','tekrar':'Yeniden denenecek','calisiyor':'Gönderiliyor','verify':'Bağlantı doğrulanıyor','tamam':'Tamamlandı','hata':'Başarısız','belirsiz':'Sonuç belirsiz','iptal':'İptal edildi'}

def _gyazo_result(job,record):
    """Dönüşüm işinin kullanıcıya gösterilecek özeti: durum adı, deneme sayısı, hata metni, tekrar denenebilir mi."""
    from .guvenli_log import text
    if not job:return dict(ok=True,pending=False,converted=False,durum=None,durum_adi='Başlatılmadı',deneme=0,hata=None,tekrar_olur=False,mesaj='Bu kayıt için dönüşüm başlatılmadı.')
    job=dict(job)
    pending=job['durum'] not in ('tamam','hata','belirsiz','iptal')
    converted=bool(job['durum']=='tamam' and job['url'] and record['link']==job['url'] and record['link_turu']=='gyazo' and job['expected_gorsel']==record['gorsel_dosya'])
    hata=text(job.get('hata') or '') or None
    deneme=int(job.get('deneme') or 0)+int(job.get('verify_deneme') or 0)
    if pending:message='Dönüşüm arka planda sürüyor ('+GYAZO_DURUM_ADLARI.get(job['durum'],job['durum'])+(', %d. deneme' % deneme if deneme else '')+'). Yerel kanıt korunuyor.'+(' Son hata: '+hata if hata else '')
    elif converted:message='Gyazo bağlantısı oluşturuldu ve kayda eklendi.'
    elif job['durum']=='tamam':message='Görsel dönüştü ancak kayıt görseli değişti; mevcut kanıt değiştirilmedi.'
    elif job['durum']=='iptal':message='Dönüşüm iptal edildi. Yerel kanıt korunuyor.'
    else:message=(hata or 'Dönüşüm tamamlanamadı.')+(' (%d deneme)' % deneme if deneme else '')+' Yerel kanıt korunuyor.'
    return dict(ok=True,pending=pending,converted=converted,url=job['url'] if converted else None,mesaj=message,durum=job['durum'],durum_adi=GYAZO_DURUM_ADLARI.get(job['durum'],job['durum']),deneme=deneme,hata=hata,
                tekrar_olur=job['durum'] in ('hata','belirsiz','iptal') or (job['durum']=='tamam' and not converted),is_id=job.get('id'),guncelleme=job.get('guncelleme'))

@app.route('/kayit/<int:kid>/gyazo',methods=['POST'])
@giris_gerekli
def kayit_gyazo(kid):
    import hashlib
    from . import donusum_isleri,gyazo_web as _gw,gyazo_oncelik as _go
    if not yetki.gorsel_yonetimi_mi(g.yk):_json_hata(403,_gw.YETKI_YOK)  # 2.6.0-Q: _kayit_al'dan (ve kilit 409'undan) önce
    c=baglanti();record=_kayit_al(kid,'oku');version_check(record)
    if record['silindi']:_json_hata(403,'Bu kayıt için görsel dönüştürme yetkiniz yok.')
    if gorselsiz_mi(record):return jsonify(ok=False,hata='Bu kayıtta görsel yok; dönüştürülecek bir görsel bulunmuyor. Görseli önce "Düzenle" ya da düzeltme talebiyle ekleyin.'),400  # 2.5.4 (K1): anahtar denetiminden önce
    if not os.environ.get('GYAZO_TOKEN','').strip():return jsonify(ok=False,hata='Gyazo anahtarı yapılandırılmadı. Sistem sahibi sunucuda deploy/configure-gyazo.py ile eklemeli.'),400
    path=_go.sunucu_gorseli(COZUCU,record)  # 2.6.0-Q: yerel dosya, kalıcı kopya ya da Gyazo önbelleği
    if not path:return jsonify(ok=False,hata='Bu kaydın sunucuda görseli yok (yerel dosya, sunucu kopyası ya da önbellek).'),400
    fingerprint=hashlib.sha256()
    with open(path,'rb') as image:
        for part in iter(lambda:image.read(1048576),b''):fingerprint.update(part)
    key='web:'+str(kid)+':'+fingerprint.hexdigest()
    with db.transaction(c):
        current=_kayit_al(kid,'oku');version_check(current)
        from . import kilit
        sahip=kilit.baskasinin(c,kid,g.k['kullanici_adi'])  # 2.5.1 (G): görsel değişikliği de inceleme kilidine uyar
        if sahip:_json_hata(409,kilit.mesaj(sahip),kilit=dict(var=True,bende=False,kullanici_adi=sahip['kullanici_adi'],ad=sahip['ad'] or sahip['kullanici_adi']))
        last=c.execute('SELECT * FROM donusum_isleri WHERE record_id=? ORDER BY id DESC LIMIT 1',(kid,)).fetchone()
        if last:
            son=_gyazo_result(last,current)
            if son['pending']:
                return jsonify(dict(son,mesaj='Bu kayıt için dönüşüm zaten sürüyor; tamamlanınca burada görünecek.'))
            if son['converted'] and request.form.get('tekrar')!='1':  # 2.6.0-Q: "Gyazo linkini yenile" tekrar=1 ile gelir
                return jsonify(dict(son,mesaj='Bu kaydın Gyazo bağlantısı zaten oluşturulmuş; yeniden dönüştürme gerekmez.'))
            if son['tekrar_olur'] and request.form.get('tekrar')!='1':
                return jsonify(dict(son,mesaj='Önceki dönüşüm tamamlanamadı. Yeniden başlatmak için "Tekrar dene" düğmesini kullanın.'))
        existing=c.execute('SELECT durum FROM donusum_isleri WHERE job_key=?',(key,)).fetchone()
        if existing and existing['durum'] in ('tamam','hata','belirsiz','iptal'):
            # Biten işler asla canlandırılmaz; yeniden deneme yeni bir iş kaydıdır.
            key=key+':tekrar'+str(last['id'] if last else 0)
        job=donusum_isleri.enqueue(c,kid,g.k['kullanici_adi'],local_path=path,job_key=key,tetikleyen='panel')
        c.execute("UPDATE kayitlar SET gyazo_durum=CASE WHEN gyazo_durum='hatali' OR (link_turu='gyazo' AND COALESCE(link,'')!='') THEN gyazo_durum ELSE 'bekliyor' END,gyazo_kontrol=? WHERE id=?",(db.simdi(),kid))  # 2.6.0-Q: bağlantılı kayıtta "linki yenile" durumu değiştirmez
        db.denetim_yaz(c,g.k['kullanici_adi'],'gyazo_istek',current['proje'],current['anahtar'],yeni={'is':job['id'],'durum':job['durum'],'tekrar':request.form.get('tekrar')=='1'},ip=ip(),hedef_turu='kayit',hedef_id=kid)
    return jsonify(_gyazo_result(job,current))

@app.route('/kayit/<int:kid>/gyazo-durum')
@giris_gerekli
def kayit_gyazo_durum(kid):
    from . import gyazo_web as _gw
    if not yetki.gorsel_yonetimi_mi(g.yk):_json_hata(403,_gw.YETKI_YOK)  # 2.6.0-Q
    record=_kayit_al(kid,'oku')
    job=baglanti().execute('SELECT * FROM donusum_isleri WHERE record_id=? ORDER BY id DESC LIMIT 1',(kid,)).fetchone()
    return jsonify(_gyazo_result(job,record))

DUZENLE_ALANLARI=('personel','uye_id','ana_uye_id','lead_id','tip','kategori','aciklama')

@app.route('/kayit/<int:kid>/duzenle',methods=['POST'])
@giris_gerekli
def kayit_duzenle(kid):
    c=baglanti()
    with db.transaction(c):
        r=_kayit_al(kid,'duzenle'); version_check(r)
        # 2.5.0: gövde app/kayit_islem.duzenle (düzeltme taleplerinin "Uygula"sı da aynı kuralı çalıştırır);
        # kategori değişince kategori_code / kategori_mode da katalogdaki karşılığıyla yazılır.
        # 2.5.1 (H2): seçilebilen kategoriler yalnız projenin etkin katalog adları (kayıtlardaki ham yazımlar değil); kaydın kendi
        # yazımı gönderilirse kategori hiç yazılmaz (kayit_islem.duzenle).
        from . import kayit_islem, kategori_baslik as _kb
        # 2.5.4 (K1): görselsiz kayda "Düzenle" ile görsel bağlantısı eklenir (yalnız hiç görseli olmayan kayıtta; var olan görseli
        # değiştirmek düzeltme talebiyle yapılır). Doğrulama panelden kanıt eklemeyle aynı (_ekleme_linki); önce denetlenir ki hatalı
        # bağlantıda diğer alanlar da yazılmasın.
        yeni_link=str(request.form.get('link') or '').strip()
        if yeni_link:
            if not gorselsiz_mi(r):_json_hata(400,'Bu kaydın görseli var; görseli değiştirmek için kayıt penceresinden düzeltme talebi açın.')
            if r['kaynak']!='panel':_json_hata(400,'Düzenle ile görsel yalnız panelden eklenen görselsiz kayda eklenir; bu kayıt için kayıt penceresinden düzeltme talebi açın.')
            sonuc,hata=_ekleme_linki(yeni_link,True)
            if hata:_json_hata(400,hata)
        # 2.5.6 (M): kategori kapsamı olan kişi kategoriyi boşaltarak ('— Kategori yok —') kaydı '(boş)' başlığına, yani kendi
        # kapsamı dışına taşıyamaz ('(boş)' kapsamında değilse). Dolu değerler aşağıda kapsamla süzülmüş katalog adlarıyla denetlenir.
        if ('kategori' in request.form and not str(request.form.get('kategori') or '').strip() and str(r['kategori'] or '').strip()
                and not yetki.kategori_izinli(g.yk,r['proje'],_kb.BOS)):
            _json_hata(403,'Bu kategori sizin kategori yetkinizin dışında: kaydı kategorisiz bırakamazsınız; listeden bir kategori seçin.')
        try:
            vals=kayit_islem.duzenle(c,r,{k:request.form[k] for k in DUZENLE_ALANLARI if k in request.form},g.k['kullanici_adi'],ip(),
                                     kategori_adlari=[x for x in _kb.proje_katalog_adlari(c,[r['proje']]) if yetki.kategori_izinli(g.yk,r['proje'],x)] if request.form.get('kategori') else None,admin=g.yk['admin'])
            if yeni_link:
                r=c.execute('SELECT * FROM kayitlar WHERE id=?',(kid,)).fetchone()
                vals=dict(vals,**kayit_islem.gorsel_link_degistir(c,r,sonuc[0],sonuc[1],'link',g.k['kullanici_adi'],ip(),aciklama='Görselsiz kayda görsel eklendi.'))
        except kayit_islem.IslemHatasi as hata:_islem_hatasi(hata)
        if vals: db.degisti(c)
    return jsonify(ok=True,degisiklik=bool(vals),damga=_degisiklik_damgasi())

# ---------- 2.3.6: panelden kanıt ekleme (kategori SMS) ----------
# Kim: süperadmin ya da etkin bir projede onay (kt) veya düzenleme yetkisi olan kullanıcı; yalnız o projelere ekler.
# Görsel dosyası yüklenmez; Gyazo / Snappark / Teamzone bağlantısı (gorsel.py izin listesi, host tam eşleşme) yapıştırılır.
# Çift gönderim: her form açılışında oturuma bir jeton yazılır; kayıt anahtarı 'panel:<jeton>' olduğu için aynı form iki kayıt üretemez.
EKLEME_HOSTLARI=tuple(dict.fromkeys(tuple(gorsel.GYAZO_HOSTLAR)+tuple(h for v in gorsel.DIS_GORSEL_HOSTLAR.values() for h in v)))
EKLEME_TIPLERI=(('sessiz','Sessiz'),('telesekreter','Telesekreter'))  # bot ile aynı değerler (t:sessiz / t:telesekreter)
EKLEME_ALANLARI=(('personel','Personel',100,True),('uye_id','Üye ID',500,False),('ana_uye_id','Ana üye ID',500,False),('lead_id','Lead ID',500,False))
EKLEME_ACIKLAMA_SINIRI=500
EKLEME_JETON_SAYISI=20
_EKLEME_JETON_RX=re.compile(r'[0-9a-f]{32}')
_EKLEME_KONTROL_RX=re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

def _ekleme_projeleri():
    """Kullanıcının panelden kanıt ekleyebileceği etkin projeler (proje sırasıyla)."""
    if not g.get('k'):return []
    aktif={p['code'] for p in _all_project_info() if p.get('aktif')}
    uygun=[p for p in _allowed() if p in aktif and (g.yk['admin'] or yetki.izin(g.yk,p,'kt') or yetki.izin(g.yk,p,'duzenle'))]
    if yetki.kapsamli_mi(g.yk):
        # 2.5.6 (M): panelden eklenen kanıtın kategorisi (SMS) kapsam dışıysa o projeye eklenmez (eklediğini göremezdi).
        from . import kategori_baslik as _kb
        baslik=_kb.baslik_haritasi(baglanti()).baslik(_ekleme_kategori_adi())
        uygun=[p for p in uygun if yetki.kategori_izinli(g.yk,p,baslik)]
    return uygun

def _ekleme_jetonu():
    jeton=uuid.uuid4().hex
    liste=[x for x in (session.get('ekle_jeton') or []) if isinstance(x,str)][-(EKLEME_JETON_SAYISI-1):]
    session['ekle_jeton']=liste+[jeton]
    return jeton

def _ekleme_jetonu_dus(jeton):
    session['ekle_jeton']=[x for x in (session.get('ekle_jeton') or []) if isinstance(x,str) and x!=jeton]

def _ekleme_secili_proje(uygun,istenen=None):
    istenen=[str(p).strip().upper() for p in (istenen or []) if str(p).strip()]
    istenen=[p for p in dict.fromkeys(istenen) if p in uygun]
    if len(istenen)==1:return istenen[0]
    return uygun[0] if len(uygun)==1 else ''

def _ekleme_kategori_adi():
    from . import katalog
    try:
        kat=katalog.panel_kategori(baglanti())
        return kat['label'] if kat else katalog.panel_kategori_etiketi()
    except Exception:
        return katalog.panel_kategori_etiketi()

def _ekleme_baglami(degerler=None,hatalar=None,jeton=None,genel_hata=None):
    uygun=_ekleme_projeleri()
    degerler=dict(degerler or {})
    if 'proje' not in degerler:degerler['proje']=_ekleme_secili_proje(uygun,request.args.getlist('proje'))
    if 'onayli' not in degerler:degerler['onayli']='1'
    etiketler={p['code']:p['label'] for p in _all_project_info()}
    return dict(ekleme_projeleri=[dict(code=p,label=etiketler.get(p,p),kt=yetki.izin(g.yk,p,'kt')) for p in uygun],
                ekleme_kategori=_ekleme_kategori_adi(),ekleme_hostlari=EKLEME_HOSTLARI,ekleme_tipleri=EKLEME_TIPLERI,
                ekleme_alanlari=EKLEME_ALANLARI,ekleme_aciklama_siniri=EKLEME_ACIKLAMA_SINIRI,
                degerler=degerler,hatalar=hatalar or {},jeton=jeton or '',genel_hata=genel_hata)

def _ekleme_linki(ham,zorunlu):
    """Görsel bağlantısını doğrular. Dönüş: ((link, link_turu) | None, hata | None)."""
    v=(ham if isinstance(ham,str) else '').strip()
    if not v:
        return None,('Görsel bağlantısı zorunludur; Gyazo, Snappark veya Teamzone bağlantısını yapıştırın.' if zorunlu else None)
    if len(v)>2048:return None,'Bağlantı en çok 2048 karakter olabilir.'
    if not v.lower().startswith('https://'):return None,'Bağlantı https:// ile başlamalıdır (http:// ve diğer biçimler kabul edilmez).'
    if not gorsel._guvenli_url(v,EKLEME_HOSTLARI):
        return None,'Yalnız şu adreslerin bağlantıları kabul edilir: '+', '.join(EKLEME_HOSTLARI)+'. Bağlantıda boşluk, @ işareti, tırnak, < > gibi işaretler veya Türkçe karakter olmamalıdır.'
    tur,kimlik=gorsel.link_turu_ve_kimlik(v)
    if tur=='gyazo' and gorsel.gyazo_link_dogrula(v,EKLEME_HOSTLARI):return (v,'gyazo'),None  # 2.6.0-Q: Telegram ile ortak
    if tur in ('snappark','teamzone') and gorsel.dis_gorsel_cozumle(v):return (v,tur),None
    return None,'Bağlantıda görsel kimliği bulunamadı. Gyazo için https://gyazo.com/… (32 karakterlik kimlik), Snappark için https://img.snappark.net/s/…/raw/ biçimini kullanın.'

def _ekleme_dogrula(form,uygun):
    """Form → (değerler, hatalar, yetkisiz proje mi). İstemci kuralları birebir: zorunlu alanlar, uzunluk, kontrol karakteri, tip listesi."""
    def al(ad):
        v=form.get(ad,'')
        # Görünmez biçim karakterleri (U+200B, U+202E yön değiştirme vb., Unicode Cf) sessizce atılır.
        return ''.join(ch for ch in v if unicodedata.category(ch)!='Cf') if isinstance(v,str) else ''
    degerler={};hatalar={};yasak=False
    proje=al('proje').strip().upper()
    degerler['proje']=proje
    if not proje:hatalar['proje']='Proje seçin.'
    elif proje not in uygun:hatalar['proje']='Bu projeye kanıt ekleme yetkiniz yok.';yasak=True
    # 2.5.4 (K1): görsel bağlantısı isteğe bağlı (SMS kanıtında görsel olmayabilir); değer verilirse biçim/adres denetimi aynen sürer.
    for ad in ('link','gorsel2'):
        degerler[ad]=al(ad).strip()
        sonuc,hata=_ekleme_linki(al(ad),False)
        if hata:hatalar[ad]=hata
        elif sonuc:degerler[ad+'_tur']=sonuc[1]
    if 'link' not in hatalar and 'gorsel2' not in hatalar and degerler.get('gorsel2') and degerler['gorsel2']==degerler['link']:
        hatalar['gorsel2']='İkinci görsel bağlantısı birinciyle aynı; boş bırakın ya da başka bir bağlantı girin.'
    for ad,etiket,sinir,zorunlu in EKLEME_ALANLARI:
        ham=al(ad)
        v=re.sub(r'\s+',' ',db.metin_temizle(ham)).strip()
        degerler[ad]=v
        if _EKLEME_KONTROL_RX.search(ham):hatalar[ad]=etiket+' alanında kontrol karakteri kullanılamaz.'
        elif zorunlu and not v:hatalar[ad]=etiket+' zorunludur.'
        elif len(v)>sinir:hatalar[ad]='%s en çok %d karakter olabilir.' % (etiket,sinir)
    tip=al('tip').strip().lower()
    degerler['tip']=tip
    if tip and tip not in dict(EKLEME_TIPLERI):hatalar['tip']='Sessiz / Telesekreter alanında yalnız listedeki seçenekler kullanılabilir.'
    ham=al('aciklama')
    aciklama=db.metin_temizle(ham).strip()
    degerler['aciklama']=aciklama
    if _EKLEME_KONTROL_RX.search(ham):hatalar['aciklama']='Açıklamada kontrol karakteri kullanılamaz.'
    elif len(aciklama)>EKLEME_ACIKLAMA_SINIRI:hatalar['aciklama']='Açıklama en çok %d karakter olabilir.' % EKLEME_ACIKLAMA_SINIRI
    degerler['onayli']='1' if al('onayli')=='1' else ''
    # Yalnız "2. görsel" doluysa o bağlantı kaydın (birinci) görseli olur; ikinci görsel tek başına kalmaz. Yalnız hatasız
    # gönderimde taşınır: başka alan hatalıyken yeniden çizilen formda kişinin yazdığı bağlantı kendi alanında kalır.
    if not hatalar and not degerler['link'] and degerler['gorsel2']:
        degerler['link'],degerler['link_tur']=degerler['gorsel2'],degerler.pop('gorsel2_tur',None)
        degerler['gorsel2']=''
    return degerler,hatalar,yasak

def _ekleme_hata(kod,mesaj,degerler=None,hatalar=None,yeni_jeton=False):
    if _json_bekleniyor():
        ek={'hatalar':hatalar or {}}
        if yeni_jeton:ek['jeton']=_ekleme_jetonu()
        return jsonify(ok=False,hata=mesaj,kod=kod,**ek),kod
    return render_template('kayit_yeni.html',e=_ekleme_baglami(degerler,hatalar,jeton=_ekleme_jetonu(),genel_hata=mesaj)),kod

def _ekleme_tekrar_yaniti(row):
    """Aynı jetonla ikinci gönderim (çift tıklama, sayfa yenileme): yeni kayıt açılmaz, ilk kayıt döner."""
    if row['ekleyen_id']!='panel:'+g.k['kullanici_adi']:
        return _ekleme_hata(409,'Bu form başka bir gönderimde kullanılmış; formu kapatıp yeniden açın.',yeni_jeton=True)
    mesaj='Bu form zaten gönderildi; Kayıt #%d yeniden oluşturulmadı.' % row['id']
    if _json_bekleniyor():
        return jsonify(ok=True,id=row['id'],tekrar=True,mesaj=mesaj,proje=row['proje'],damga=_degisiklik_damgasi())
    flash(mesaj);return redirect(url_for('kayitlar',durum='hepsi',proje=row['proje'],ac=row['id']))

@app.route('/kayit/yeni.json')
@giris_gerekli
def kayit_yeni_json():
    """Ekleme penceresi her açılışta buradan yeni bir form jetonu ve güncel proje listesini alır."""
    if not _ekleme_projeleri():_json_hata(403,'Kanıt eklemek için bir projede onay ya da düzenleme yetkiniz olmalı.')
    b=_ekleme_baglami()
    return jsonify(ok=True,jeton=_ekleme_jetonu(),projeler=b['ekleme_projeleri'],kategori=b['ekleme_kategori'],hostlar=list(EKLEME_HOSTLARI),secili=b['degerler']['proje'])

@app.route('/kayit/yeni',methods=['GET','POST'])
@giris_gerekli
def kayit_yeni():
    from . import katalog
    uygun=_ekleme_projeleri()
    if not uygun:_json_hata(403,'Kanıt eklemek için bir projede onay (takım lideri) ya da düzenleme yetkiniz olmalı. Gerekirse süperadminden yetki isteyin.')
    if request.method=='GET':
        return render_template('kayit_yeni.html',e=_ekleme_baglami(jeton=_ekleme_jetonu()))
    jeton=str(request.form.get('jeton') or '').strip().lower()
    if not _EKLEME_JETON_RX.fullmatch(jeton):
        return _ekleme_hata(400,'Form kimliği eksik ya da bozuk; formu kapatıp yeniden açın.',yeni_jeton=True)
    c=baglanti();kad=g.k['kullanici_adi'];anahtar='panel:'+jeton
    var=c.execute('SELECT id,proje,ekleyen_id FROM kayitlar WHERE anahtar=?',(anahtar,)).fetchone()
    if var:return _ekleme_tekrar_yaniti(var)
    degerler,hatalar,yasak=_ekleme_dogrula(request.form,uygun)
    if yasak:
        _json_hata(403,'Bu projeye kanıt ekleme yetkiniz yok; kayıt '+degerler['proje']+' projesine eklenemez.',proje=degerler['proje'])
    if jeton not in (session.get('ekle_jeton') or []):
        return _ekleme_hata(400,'Form süresi doldu ya da başka bir oturumda açıldı; bilgileriniz korunarak form yenilendi, yeniden gönderin.',degerler,yeni_jeton=True)
    if hatalar:
        return _ekleme_hata(400,'Formda düzeltilmesi gereken alanlar var.',degerler,hatalar)
    proje=degerler['proje'];onayli=bool(degerler['onayli']) and yetki.izin(g.yk,proje,'kt')
    kat=katalog.panel_kategori(c)
    if not kat:
        return _ekleme_hata(400,'Panel ekleme kategorisi katalogda bulunamadı; süperadmine bildirin.',degerler)
    if not kat.get('aktif'):
        return _ekleme_hata(400,'Panel ekleme kategorisi (%s) katalogda pasif; panelden kanıt ekleme kapalı. Süperadmin katalogdan kategoriyi yeniden etkinleştirebilir.' % kat['label'],degerler)
    tanim=katalog.get_category(c,kat['code']) or {}
    sorular=[dict(q) for q in tanim.get('questions') or []]
    # Anlık görüntü panel formunun kuralını yansıtır: panelde yalnız Personel zorunlu, diğer hazır sorular isteğe bağlıdır.
    for q in sorular:
        if q.get('required') and q.get('preset')!='personel':q['required']=False
    cevaplar={q['key']:degerler[q['preset']] for q in sorular if q.get('preset') in degerler and degerler.get(q['preset'])}
    from . import bot_bildirim; uyari=None if request.form.get('yine_de')=='1' else bot_bildirim.panel_mukerrer(c,proje,kat['code'],degerler)  # 2.4.0 (Takım C)
    if uyari:return _ekleme_hata(409,uyari,dict(degerler,yine_de='1'),{'mukerrer':uyari})
    an=simdi()
    with db.transaction(c):
        var=c.execute('SELECT id,proje,ekleyen_id FROM kayitlar WHERE anahtar=?',(anahtar,)).fetchone()
        if var:return _ekleme_tekrar_yaniti(var)
        alanlar=dict(anahtar=anahtar,proje=proje,kategori=kat['label'],kategori_code=kat['code'],kategori_mode=kat.get('mode'),
                     personel=degerler['personel'],uye_id=degerler['uye_id'] or None,ana_uye_id=degerler['ana_uye_id'] or None,
                     lead_id=degerler['lead_id'] or None,tip=degerler['tip'] or None,link=degerler['link'] or None,link_turu=degerler.get('link_tur'),
                     gorsel2=degerler['gorsel2'] or None,aciklama=degerler['aciklama'] or None,tarih=an,tarih_ham=an,guncelleme=an,
                     kt=1 if onayli else 0,excel_durum='var',ekleyen_id='panel:'+kad,ekleyen_ad=kad,ekleyen_guven='panel',
                     kaynak='panel',giris_tipi='panel',silindi=0,surum=1)
        if onayli:alanlar.update(kt_kaynak='panel',kt_kim=kad,kt_zaman=an)
        mevcut={row['name'] for row in c.execute('PRAGMA table_info(kayitlar)')}
        ekler={'kategori_soru_surumu':tanim.get('revision'),
               'soru_anlik_json':json.dumps({'questions':sorular,'category_code':kat['code'],'project':proje},ensure_ascii=False,separators=(',',':')),
               'cevaplar_json':json.dumps(cevaplar,ensure_ascii=False,separators=(',',':'))}
        alanlar.update({k:v for k,v in ekler.items() if k in mevcut})
        if degerler.get('link_tur')=='gyazo' and 'gyazo_durum' in mevcut:alanlar['gyazo_durum']='tamam'  # 2.6.0-Q: bağlantı var; kopya 'kopyasiz' ile izlenir
        kid=c.execute('INSERT INTO kayitlar('+','.join(alanlar)+') VALUES('+','.join('?'*len(alanlar))+')',list(alanlar.values())).lastrowid
        if not onayli:db.bildirim_uret(c,kid,haric=kad)  # onaylı eklenen kayıt için onay bildirimi gerekmez
        db.denetim_yaz(c,kad,'panel_kanit_ekle',proje,anahtar,
                       yeni=json.dumps({'kayit':kid,'kategori':kat['label'],'personel':degerler['personel'],'onayli':onayli,'link_turu':degerler.get('link_tur')},ensure_ascii=False),
                       ip=ip(),hedef_turu='kayit',hedef_id=kid)
        db.degisti(c)
    _ekleme_jetonu_dus(jeton)
    if degerler.get('link_tur')=='gyazo':
        from . import gyazo_web as _gw;_gw.kopya_tetikle(kid)  # 2.6.0-Q: transaction dışında, istek beklemez
    mesaj='Kayıt #%d eklendi%s.' % (kid,' (onaylı)' if onayli else '; onay bekliyor')
    # ONAYSIZ_GORUNUM=gizle ve onay yetkisi yok: kullanıcı kendi eklediği onaysız kaydı da göremez; ayrıntı açılmaz, ileti bunu söyler.
    acilabilir=onayli or _onaysiz_modu()!='gizle' or yetki.izin(g.yk,proje,'kt')
    if not acilabilir:mesaj+=' Onaylanınca listede görünür.'
    if _json_bekleniyor():
        return jsonify(ok=True,id=kid,mesaj=mesaj,kt=1 if onayli else 0,proje=proje,kategori=kat['label'],acilabilir=acilabilir,damga=_degisiklik_damgasi(),jeton=_ekleme_jetonu())
    flash(mesaj)
    return redirect(url_for('kayitlar',durum='hepsi',proje=proje,ac=kid) if acilabilir else url_for('kayitlar',proje=proje))

@app.route('/kayit/<int:kid>/sil',methods=['POST'])
@giris_gerekli
def kayit_sil(kid):
    return _delete_state(kid,1)

@app.route('/kayit/<int:kid>/geri-al',methods=['POST'])
@giris_gerekli
def kayit_geri_al(kid):
    return _delete_state(kid,0)

def _delete_state(kid,value):
    c=baglanti()
    with db.transaction(c):
        r=_kayit_al(kid,'sil'); version_check(r)
        # 2.5.0: gövde app/kayit_islem.silme_durumu (bildirim kapatma, Telegram silme notu ve denetim aynı).
        from . import kayit_islem
        try:degisti=kayit_islem.silme_durumu(c,r,value,g.k['kullanici_adi'],ip(),request.form.get('sebep') or '')
        except kayit_islem.IslemHatasi as hata:_islem_hatasi(hata)  # 2.5.1 (G): başkası inceliyor (409)
        if not degisti: return jsonify(ok=True,degisiklik=False)
        db.degisti(c)
    return jsonify(ok=True,degisiklik=True,damga=_degisiklik_damgasi())

def _yer_tutucu_yaniti(kucuk,baslik,aciklama,durum):
    """Ham baytlar/500 yerine açıklayıcı yer tutucu görsel (200, X-Gorsel-Durum: bozuk|yok)."""
    from flask import make_response
    body=gorsel.yer_tutucu_svg(baslik,aciklama,400 if kucuk else 1200,300 if kucuk else 900)
    resp=make_response(body); resp.headers['Content-Type']='image/svg+xml; charset=utf-8'; resp.headers['X-Gorsel-Durum']=durum; resp.headers['Content-Security-Policy']="default-src 'none'; style-src 'unsafe-inline'"
    resp.headers['Cache-Control']='no-store'
    return resp

def _bozuk_gorsel_yaniti(kucuk=False):
    """Bozuk/okunamayan dosya için ham baytlar yerine açıklayıcı yer tutucu görsel (200, X-Gorsel-Durum: bozuk)."""
    return _yer_tutucu_yaniti(kucuk,'Görsel açılamadı','Dosya sunucuda var ama bozuk ya da okunamıyor','bozuk')

def _dosya_gonder(yol,yeniden_coz,yoksa,**secenekler):
    """send_file yarış koruması: önbellek budaması yol çözümlendikten sonra dosyayı silmiş olabilir (FileNotFoundError → 500 ve
    'sunucu_hata' kaydı yerine) bir kez yeniden çözümlenir; yine yoksa `yoksa()` yanıtı (yer tutucu / 404) verilir."""
    try:return send_file(yol,**secenekler)
    except FileNotFoundError:pass
    try:
        yeni=yeniden_coz()
        if yeni:return send_file(yeni,**secenekler)
    except FileNotFoundError:pass
    return yoksa()

def _gorsel_yolu(kid,kucuk=False):
    """(yol, bozuk_mu) döndürür; yol yoksa 404. Bozuk dosyada yol yine verilir, çağıran yer tutucu gösterir."""
    r=_kayit_al(kid,'gorsel'); d={k:_metin(v) for k,v in dict(r).items()}
    if request.args.get('ikinci')=='1':
        d.update(gorsel_dosya=r['gorsel2_dosya'],link=r['gorsel2'],anahtar=str(r['anahtar'] or r['id'])+':2')
    # 2.3.2-inc: liste/galeri küçük resmi dış indirmeyi beklemez (arka planda başlatılır, yer tutucu döner);
    # ayrıntı görseli indirme yuvası için en çok GORSEL_ISTEK_BEKLEME_SN bekler.
    try: path,kaynak=COZUCU.gorsel_yolu(d,arka_plan=True) if kucuk else COZUCU.gorsel_yolu(d,bekle=gorsel.GORSEL_ISTEK_BEKLEME_SN)
    except Exception: path,kaynak=None,'yok'
    if not path and kaynak=='hazirlaniyor': return None,'hazirlaniyor'
    if not path: abort(404,'Bu kaydın yerel görseli eşleşmemiş.')
    if not kucuk: return path,not COZUCU.gecerli(path)
    thumb=COZUCU.kucuk(d,path)
    if thumb: return thumb,False
    return path,not COZUCU.gecerli(path)

@app.route('/gorsel/<int:kid>')
@giris_gerekli
def gorsel_goster(kid):
    path,bozuk=_gorsel_yolu(kid)
    if not path: abort(404)
    indir=request.args.get('indir')=='1'
    if bozuk and not indir: return _bozuk_gorsel_yaniti()
    name='kayit-%d%s%s' % (kid,'-2' if request.args.get('ikinci')=='1' else '',Path(path).suffix.lower() or '.jpg')
    return _dosya_gonder(path,lambda:_gorsel_yolu(kid)[0],lambda:_yer_tutucu_yaniti(False,'Görsel şu an okunamadı','Dosya yenileniyor; sayfayı yenileyin','yok'),
                         conditional=True,as_attachment=indir,download_name=name if indir else None)

@app.route('/kucuk/<int:kid>')
@giris_gerekli
def kucuk_goster(kid):
    path,bozuk=_gorsel_yolu(kid,True)
    if bozuk=='hazirlaniyor': return _yer_tutucu_yaniti(True,'Görsel hazırlanıyor','Dış siteden alınıyor; biraz sonra kendiliğinden yenilenir','hazirlaniyor')
    if not path: abort(404)
    if bozuk: return _bozuk_gorsel_yaniti(True)
    def yeniden():
        yol,bozuk=_gorsel_yolu(kid,True)  # küçük resim yeniden üretilir; olmazsa orijinal
        return None if bozuk else yol
    return _dosya_gonder(path,yeniden,lambda:_yer_tutucu_yaniti(True,'Görsel şu an okunamadı','Dosya yenileniyor; sayfayı yenileyin','yok'),conditional=True)

def _role_from_form():
    if 'rol' not in request.form and request.form.get('yetki'):
        return yetki.kanonikle(request.form['yetki'],projeler())
    if request.form.get('rol','admin')=='superadmin':return 'admin'
    if request.form.get('rol','admin')=='sahip':return 'sahip'
    if request.form.get('rol','admin')!='admin':raise ValueError('Geçersiz rol.')
    selected=request.form.getlist('projeler')
    if not selected or any(p not in projeler() for p in selected):raise ValueError('Proje kullanıcısı için en az bir tanımlı proje seçin.')
    rules=[]
    for code in dict.fromkeys(selected):
        # 2.5.1 (I): proje başına hazır seviye (seviye_<KOD>: goruntuleyici / duzenleyici / proje_admini) ayrıntılı kutulardan
        # önce gelir; 'ozel' ya da alan yoksa (eski form, API istemcileri, testler) ayrıntılı kutular (eylemler_<KOD>) okunur.
        seviye=(request.form.get('seviye_'+code) or '').strip()
        if seviye and seviye!='ozel':actions=yetki.seviye_eylemleri(seviye)
        else:actions=set(request.form.getlist('eylemler_'+code))
        if not actions.issubset(set(yetki.EK_EYLEMLER)):raise ValueError('Geçersiz eylem.')
        actions.update(('oku','gorsel'))
        rules.append(code+':'+','.join(a for a in yetki.EYLEMLER if a in actions))
    return yetki.kanonikle(';'.join(rules),projeler())

def _kapsam_from_form(rol):
    """2.5.6 (M): Kullanıcılar formundaki kategori kapsamı. Her seçili projede 'kapsam_<KOD>' = tumu | secili; 'Seçili' ise
    'kategori_<KOD>' kutuları (katalog kodu, '__manuel__', '__bos__'). Dönüş: {KOD: değerler} (Tümü olan projeler yok) ya da
    None (eski form / API istemcisi: kapsam alanı hiç gönderilmedi; mevcut kapsam korunur). Süperadmin/sahip rolünde {} (kapsam
    kalkar). Geçersiz seçim kullanicilar.KapsamHatasi (400); kod doğrulaması kullanicilar.kategori_kapsami_dogrula'dadır."""
    f=request.form
    if not any(k.startswith('kapsam_') for k in f.keys()):return None
    if yetki.coz(rol)['admin']:return {}
    sonuc={}
    for kod in dict.fromkeys(f.getlist('projeler')):
        secim=(f.get('kapsam_'+kod) or 'tumu').strip()
        if secim not in ('tumu','secili'):raise kullanicilar.KapsamHatasi('Geçersiz kategori seçimi (%s): Tümü ya da Seçili olmalı.' % kod)
        if secim=='secili':sonuc[kod]=[x for x in f.getlist('kategori_'+kod) if str(x).strip()] or []
    return sonuc

def _kapsam_ozetleri(c,kapsam):
    """2.5.6 (M): {KOD: saklanan değerler} → {KOD: [{ad, aktif}]} (liste çipindeki 'N kategori' ve başlık metni için)."""
    from . import kategori_baslik as _kb
    out={}
    for p,degerler in (kapsam or {}).items():
        out[p]=[dict(ad=x['ad'],aktif=x['aktif']) for x in _kb.kapsam_secenekleri(c,p,degerler) if x['secili']]
    return out

GECICI_SIFRE_OMRU_DK=10        # üretilen geçici parola sunucuda en çok bu kadar kalır (admin görmese de)
GECICI_SIFRE_TEMIZLIK_SN=600   # dönüşüm işçisi döngüsünde süresi geçen kayıtların periyodik temizliği

def gecici_sifreleri_temizle(c=None):
    """Süresi geçen gecici_sifre:* satırlarını siler (düz metin parola panel.db'de ve günlük yedeklerde kalmasın).
    Çağrılma yerleri: geçici parola üretimi, Kullanıcılar sayfası GET'i (oturumda token olmasa da), süreç başı ve
    dönüşüm işçisinde 10 dakikada bir. Bağlantı verilmezse kendi bağlantısını açar; hata yutar, silinen sayısını döndürür."""
    kapat=c is None;silinen=0
    try:
        if c is None:c=db.baglan(AYAR['DB'])
        esik=(datetime.now()-timedelta(minutes=GECICI_SIFRE_OMRU_DK)).strftime('%Y-%m-%d %H:%M:%S')
        with db.transaction(c):
            for row in c.execute("SELECT anahtar,deger FROM ayarlar WHERE anahtar LIKE 'gecici_sifre:%'").fetchall():
                try:zaman=json.loads(row['deger']).get('zaman','')
                except (ValueError,TypeError,AttributeError):zaman=''
                if not zaman or zaman<esik:c.execute('DELETE FROM ayarlar WHERE anahtar=?',(row['anahtar'],));silinen+=1
    except Exception as hata:
        print('Geçici parola temizliği: '+type(hata).__name__,flush=True)
    finally:
        if kapat and c is not None:c.close()
    return silinen

HAM_HATA_GENEL='Otomatik işlem tamamlanamadı; yöneticinize bildirin.'

def _ham_hata_suz(d):
    """2.6.0 (R): otomatik işlemin ham hata metni (bekleyen_hata) yalnız süperadmin ve sahibe gider. Proje kullanıcısına ya da
    oturum bağlamı olmayan çağrıya genel bir cümle (HAM_HATA_GENEL) gider: liste rozetinin ("İşlem hatası") ipucu bunu yazar,
    pencere şeridi yine "yöneticinize bildirin" der; teknik ayrıntı (yol, Traceback, servis yanıtı) çıkmaz."""
    if not d.get('bekleyen_hata'):return d
    try:
        from flask import has_request_context
        yonetici=bool(has_request_context() and (getattr(g,'yk',None) or {}).get('admin'))
    except Exception:
        yonetici=False
    if not yonetici:d['bekleyen_hata']=HAM_HATA_GENEL
    return d

def _kasa_anahtarlari():
    """2.6.0 (R): sifre_kasasi'nın deneyeceği anahtarlar: geçerli SESSION_SECRET (ya da session.key) ve SESSION_SECRET_ESKI."""
    return [app.secret_key]+list(app.config.get('SECRET_KEY_FALLBACKS') or [])

def _gecici_sifre_sakla(ad,sifre,uretildi,yeni=False,iki_adim_zorunlu=None,ilk_giris=True):
    """Geçici parola imzalı (şifrelenmemiş) oturum çerezine değil, sunucuda tek kullanımlık anahtara yazılır.
    2.5.1 (I): yeni hesapta başarı kartı (yeni=True) ve ilk girişte 2FA kurulup kurulmayacağı da saklanır.
    2.6.0 (R): 'sifre' alanı sifre_kasasi ile şifreli (kullanıcı adına bağlı) yazılır; ilk_giris: kişi ilk girişte
    şifresini değiştirecek mi (kart metni için)."""
    from . import sifre_kasasi
    token=secrets.token_hex(16);c=baglanti()
    with db.transaction(c):
        gecici_sifreleri_temizle(c)
        db.ayar_yaz(c,'gecici_sifre:'+token,json.dumps({'ad':ad,'sifre':sifre_kasasi.sifrele(app.secret_key,ad,sifre),'uretildi':bool(uretildi),'zaman':simdi(),
                                                       'yeni':bool(yeni),'iki_adim':bool(iki_adim_zorunlu),'ilk_giris':bool(ilk_giris)},ensure_ascii=False))
    session['gecici_sifre']=token

def _gecici_sifre_al():
    c=baglanti();gecici_sifreleri_temizle(c)  # token olmasa da: sayfa her açıldığında süresi geçenler gider
    token=session.pop('gecici_sifre',None)
    if not isinstance(token,str) or not re.fullmatch('[a-f0-9]{32}',token):return None
    with db.transaction(c):
        raw=db.ayar_al(c,'gecici_sifre:'+token)
        c.execute('DELETE FROM ayarlar WHERE anahtar=?',('gecici_sifre:'+token,))
    try:data=json.loads(raw) if raw else None
    except ValueError:return None
    if not (isinstance(data,dict) and data.get('zaman','')>=(datetime.now()-timedelta(minutes=GECICI_SIFRE_OMRU_DK)).strftime('%Y-%m-%d %H:%M:%S')):return None
    # 2.6.0 (R): 'v1.' önekli değer şifrelidir (çözülemezse kart gösterilmez); önceki sürümün düz satırı olduğu gibi gösterilir.
    from . import sifre_kasasi
    if isinstance(data.get('sifre'),str) and data['sifre'].startswith(sifre_kasasi.ONEK):
        data['sifre']=sifre_kasasi.coz(_kasa_anahtarlari(),data.get('ad'),data['sifre'])
        if data['sifre'] is None:return None
    data.setdefault('ilk_giris',True)
    return data

def _onay_kontrol(gerekce,beklenen):
    """2.4.0: tehlikeli değişiklikte yazılı onay (sunucuda doğrulanır). Onay alanı boş ya da farklıysa ValueError."""
    if gerekce and not kullanicilar.onay_dogru(beklenen,request.form.get('onay','')):
        raise ValueError(gerekce+' yazılı onay ister: onay kutusuna "'+str(beklenen)+'" yazın.')

IKI_ADIM_SIFIRLA_YASAK='İki adımlı doğrulamayı sıfırlamayı ve güvenilen cihazları iptal etmeyi yalnız süperadmin ve sahip yapabilir.'
SAHIP_2FA_YASAK='Sahibin 2FA’sını yalnız sahip sıfırlar: sahip hesabının iki adımlı doğrulamasını ve güvenilen cihazlarını yalnız sahip değiştirir.'

def _proje_satirlari(mevcut=None,secili=None,kapsam=None):
    """2.5.1 (I): Yeni kullanıcı / Düzenle formundaki proje tablosu. Etkin projeler ve (düzenlemede) hesabın şu anki
    projeleri; her satırda seçili mi, hazır seviye (goruntuleyici / duzenleyici / proje_admini / ozel) ve ek eylemler.
    mevcut: {KOD: eylem kümesi} (hesabın yetkisi); secili: hata sonrası yeniden çizimde formdan gelen değerler.
    2.5.6 (M): kapsam: {KOD: saklanan değerler} (hesabın kategori kapsamı); her satıra kapsam ('tumu' | 'secili') ve
    kategori_secenekleri (kategori_baslik.kapsam_secenekleri) eklenir. secili['kapsam'] hata sonrası formdan gelen kapsamdır."""
    from . import kategori_baslik as _kb
    mevcut=mevcut or {};bilgi={p['code']:p for p in _all_project_info()}
    kapsam=(secili or {}).get('kapsam') if secili and secili.get('kapsam') is not None else (kapsam or {})
    kodlar=[p['code'] for p in _all_project_info() if p.get('aktif',1)]
    kodlar+=[k for k in sorted(mevcut) if k not in kodlar and k in bilgi]
    if secili:kodlar+=[k for k in secili['projeler'] if k not in kodlar and k in bilgi]
    satirlar=[]
    for kod in kodlar:
        if secili:
            sec=kod in secili['projeler'];seviye=(secili['seviye'].get(kod) or '').strip()
            ek=set(secili['eylemler'].get(kod,[]))&set(yetki.EK_EYLEMLER)
            if seviye not in yetki.SEVIYE_ADLARI:seviye=yetki.proje_seviyesi(ek) if sec else 'goruntuleyici'
            if seviye!='ozel':ek=set(yetki.SEVIYE_EYLEMLERI[seviye])
        else:
            sec=kod in mevcut;ek=set(mevcut.get(kod,()))&set(yetki.EK_EYLEMLER);seviye=yetki.proje_seviyesi(ek) if sec else 'goruntuleyici'
        p=bilgi.get(kod,{})
        kk=set(kapsam.get(kod) or ()) if kod in kapsam else set()
        satirlar.append(dict(kod=kod,ad=p.get('label') or kod,secili=sec,seviye=seviye,eylemler=sorted(ek),aktif=bool(p.get('aktif',1)),
                             kapsam='secili' if kod in kapsam else 'tumu',kategori_secenekleri=_kb.kapsam_secenekleri(baglanti(),kod,kk)))
    return satirlar

def _yeni_form_degerleri():
    """Hata sonrası Yeni kullanıcı formunu yazılanlarla yeniden çizmek için (geçici şifre dahil; zaten bir kez gösterilecek)."""
    f=request.form;secilen=list(dict.fromkeys(f.getlist('projeler')))
    return dict(ad=(f.get('ad') or '').strip().lower()[:40],gorunen_ad=db.metin_temizle(f.get('gorunen_ad') or '',120).strip(),
                rol=f.get('rol') if f.get('rol') in ('admin','superadmin','sahip') else 'admin',
                sifre=(f.get('sifre') or '')[:200] or kullanicilar.gecici_parola_uret(),
                sifre_kaynak='elle' if f.get('sifre_kaynak')=='elle' else 'uretildi',
                iki_adim=not (f.get('iki_adim_alan')=='1' and (f.get('iki_adim_zorunlu') or '0').strip() in ('0','hayir')),
                proje_satirlari=_proje_satirlari(secili=dict(projeler=secilen,seviye={p:f.get('seviye_'+p) for p in secilen},
                                                              eylemler={p:f.getlist('eylemler_'+p) for p in secilen},
                                                              kapsam={p:f.getlist('kategori_'+p) for p in secilen if f.get('kapsam_'+p)=='secili'})))

def _kullanici_ekle(ad,gorunen,actor):
    """Yeni hesap (Kullanıcılar → Yeni kullanıcı sayfası ve eski islem=ekle gönderimi). Dönüş: mesaj; hata ValueError / Yasak."""
    rol=_role_from_form()
    # 2.4.0: süperadmin/sahip hesabı yalnız sahip açar ve yazılı onay ister (yeni kullanıcı adını yazma).
    kullanicilar.yonetim_denetimi(g.yk,None,rol)
    _onay_kontrol(kullanicilar.onay_gerekli({'yetki':'','aktif':1},rol),ad)
    girilen=request.form.get('sifre') or ''
    # 2.5.1 (I): form şifreyi sunucuda üretilmiş olarak önceden doldurur (sifre_kaynak=uretildi); "Kendim yazayım" ile admin
    # kendisi yazar (elle). Boş gelirse eskisi gibi burada üretilir. Dolu gelen her şifre parola kuralından geçer.
    uretildi=not girilen or request.form.get('sifre_kaynak')=='uretildi'
    password=girilen or kullanicilar.gecici_parola_uret()
    if girilen and kullanicilar.parola_politikasi(ad,password):raise ValueError(kullanicilar.parola_politikasi(ad,password))
    # Hesap ilk girişte şifre değiştirmek zorunda açılır (kullanicilar.ekle → sifre_degistir=1).
    # 2.4.2: formdan açılan hesap varsayılan olarak 2FA zorunludur (kutu işaretli → 1, genel politika ne olursa olsun).
    # Kutu kaldırılırsa 0 = zorunlu değil; bu sayfa zaten yalnız süperadmin/sahibe açık. Alan işareti (iki_adim_alan)
    # olmayan eski/önbellekteki form da 1 kaydeder.
    zorunlu=0 if request.form.get('iki_adim_alan')=='1' and (request.form.get('iki_adim_zorunlu') or '0').strip() in ('0','hayir') else 1
    from . import sifre_kasasi  # 2.6.0 (R): sahip, kişi ilk girişte değiştirene kadar bu şifreyi görebilir (şifreli kopya)
    kullanicilar.ekle(AYAR,ad,rol,password,gorunen or ad,actor,ip=ip(),iki_adim_zorunlu=zorunlu,kategoriler=_kapsam_from_form(rol),
                      belirlenen_sifre_sakli=sifre_kasasi.sifrele(app.secret_key,ad,password))
    _gecici_sifre_sakla(ad,password,uretildi,yeni=True,iki_adim_zorunlu=zorunlu)
    return 'Hesap açıldı: '+ad+'. İlk girişte değiştirilecek şifre aşağıdaki kutuda.'

# 2.6.0 (R): "Şifre belirle" (Kullanıcılar → Düzenle → İşlemler). Kendi hesabında kullanılamaz: kendi şifresi Şifre sayfasından
# (mevcut şifreyi sorar, oturumu korur). 2.5.7'de sahibin kendi satırındaki "Şifre sıfırla" oturumu düşürüyor ve üretilen şifre
# hiç gösterilmiyordu (session['sv'] tazelenmiyordu).
KENDI_SIFRE_MESAJI='Kendi şifrenizi buradan değiştiremezsiniz; üst menüdeki "Şifre" sayfasını kullanın (mevcut şifrenizi sorar, oturumunuz açık kalır).'

def _sifre_belirle(ad,hedef,expected,actor):
    """Sahip herkese, süperadmin yalnız proje kullanıcılarına (yonetim_denetimi). yeni_sifre boşsa güçlü şifre üretilir,
    doluysa parola kuralından geçer. 'Kişi ilk girişte kendi şifresini belirlesin' kutusu (ilk_giriste_degissin) varsayılan
    işaretsizdir: işaretliyse sifre_degistir=1, değilse 0 (şifre kalıcı). Şifre her durumda sifre_kasasi ile şifreli saklanır
    (sahip, kişi değiştirene kadar Göster ile görür); hedefin açık oturumları düşer. Denetime şifre YAZILMAZ."""
    from . import sifre_kasasi
    if ad==actor:raise ValueError(KENDI_SIFRE_MESAJI)
    kullanicilar.yonetim_denetimi(g.yk,hedef)
    girilen=request.form.get('yeni_sifre') or ''  # strip edilmez: boşluk da şifrenin parçası
    if girilen:
        hata=kullanicilar.parola_politikasi(ad,girilen)
        if hata:raise ValueError(hata)
    password=girilen or kullanicilar.gecici_parola_uret()
    ilk=1 if request.form.get('ilk_giriste_degissin')=='1' else 0
    kullanicilar.guncelle(AYAR,ad,expected_version=expected,islem_yapan=actor,ip=ip(),sifre=password,sifre_degistir=ilk,
                          belirlenen_sifre_sakli=sifre_kasasi.sifrele(app.secret_key,ad,password),belirlenen_sifre_zaman=simdi(),belirlenen_sifre_kim=actor)
    c=baglanti()
    with db.transaction(c):
        db.denetim_yaz(c,actor,'sifre_belirle',ip=ip(),yeni={'kaynak':'elle' if girilen else 'uretildi','ilk_giriste_degissin':ilk},
                       hedef_turu='hesap',hedef_id=ad,aciklama=('Şifreyi yönetici yazdı' if girilen else 'Şifre üretildi')+('; ilk girişte değiştirilecek' if ilk else ''))
    _gecici_sifre_sakla(ad,password,not girilen,ilk_giris=bool(ilk))
    return ad+' için yeni şifre belirlendi; aşağıdaki kutudan kopyalayın.'

@app.route('/yonetim/kullanicilar/yeni',methods=['GET','POST'])
@admin_gerekli
def yonetim_kullanici_yeni():
    """2.5.1 (I): Yeni kullanıcı formu ayrı, sade bir sayfa. Başarıda Kullanıcılar listesine (başarı kartı) döner; hatada
    form yazılanlarla yeniden çizilir (403: yetki, 200: doğrulama hatası; liste sayfasıyla aynı kurallar)."""
    mesaj=None;durum=200
    if request.method=='POST':
        ad=(request.form.get('ad') or '').strip().lower()
        try:
            mesaj=_kullanici_ekle(ad,db.metin_temizle(request.form.get('gorunen_ad') or '',120).strip(),g.k['kullanici_adi'])
            flash(mesaj);return redirect(url_for('yonetim_kullanicilar')+'#gecici-sifre')
        except kullanicilar.Yasak as e:mesaj='Hata: '+str(e);durum=403
        except kullanicilar.KapsamHatasi as e:mesaj='Hata: '+str(e);durum=400  # 2.5.6 (M): kategori kapsamı doğrulaması
        except ValueError as e:mesaj='Hata: '+str(e)
        degerler=_yeni_form_degerleri()
    else:
        degerler=dict(ad='',gorunen_ad='',rol='admin',sifre=kullanicilar.gecici_parola_uret(),sifre_kaynak='uretildi',iki_adim=True,
                      proje_satirlari=_proje_satirlari())
    return render_template('kullanici_yeni.html',mesaj=mesaj,f=degerler,ben_sahip=bool(g.yk.get('sahip'))),durum

@app.route('/yonetim/kullanicilar',methods=['GET','POST'])
@admin_gerekli
def yonetim_kullanicilar():
    mesaj=None;durum=200;acik_satir=None
    if request.method=='POST':
        try:
            op=request.form.get('islem')
            ad=(request.form.get('kullanici_adi') or request.form.get('kullanici') or request.form.get('ad','')).strip().lower()
            expected=request.form.get('expected_version',request.form.get('sv','-1'))
            actor=g.k['kullanici_adi']
            gorunen=db.metin_temizle(request.form.get('gorunen_ad') or '',120).strip()
            hedef=kullanicilar.bul(AYAR,ad) if op in ('guncelle','yetki','sifre','pasif','sahip_ata','iki_adim_sifirla','iki_adim_cihazlar','iki_adim_zorunlu') else None
            if op in ('guncelle','yetki','sifre','pasif','iki_adim_sifirla','iki_adim_cihazlar','iki_adim_zorunlu') and not hedef:raise ValueError('Hesap bulunamadı.')
            if op in ('guncelle','yetki','pasif','sifre') and 'expected_version' not in request.form and 'sv' not in request.form:
                raise ValueError(HESAP_SURUMU_YOK_MESAJI)  # 2.6.0-S3 (S3-08)
            if op=='ekle':
                mesaj=_kullanici_ekle(ad,gorunen,actor)
            elif op=='guncelle':
                fields=dict(yetki=_role_from_form(),aktif=1 if request.form.get('aktif')=='1' else 0,
                            sifre_degistir=1 if request.form.get('sifredegistir')=='1' else 0,
                            gorunen_ad=gorunen or ad)
                kapsam=_kapsam_from_form(fields['yetki'])  # 2.5.6 (M): kategori kapsamı (None: alan yok, dokunma)
                if kapsam is not None:fields['kategoriler']=kapsam
                kullanicilar.yonetim_denetimi(g.yk,hedef,fields['yetki'])
                if ad==actor and not fields['aktif']:raise ValueError('Kendi hesabınızı kapatamazsınız.')
                _onay_kontrol(kullanicilar.onay_gerekli(hedef,fields['yetki'],fields['aktif']),ad)
                if request.form.get('sifre'):
                    if ad==actor:raise ValueError(KENDI_SIFRE_MESAJI)  # 2.6.0 (R): kendi şifresi yalnız /sifre sayfasından
                    if kullanicilar.parola_politikasi(ad,request.form['sifre']):raise ValueError(kullanicilar.parola_politikasi(ad,request.form['sifre']))
                    fields['sifre']=request.form['sifre']
                    fields['sifre_degistir']=1  # Bu (arka uç) alanla verilen parola ilk girişte değiştirilir; saklanan kopya silinir.
                u=kullanicilar.guncelle(AYAR,ad,expected_version=expected,islem_yapan=actor,ip=ip(),**fields)
                if ad==actor:session['sv']=u['session_version']  # 2.6.0 (R): kendi hesabını kaydeden oturumda kalır
                mesaj='Hesap ve açık proje kapsamı kaydedildi.'
            elif op=='yetki':
                rol=_role_from_form();kullanicilar.yonetim_denetimi(g.yk,hedef,rol)
                _onay_kontrol(kullanicilar.onay_gerekli(hedef,rol),ad)
                kullanicilar.guncelle(AYAR,ad,expected_version=expected,islem_yapan=actor,ip=ip(),yetki=rol);mesaj='Yetki güncellendi.'
            elif op=='sifre':
                mesaj=_sifre_belirle(ad,hedef,expected,actor)  # 2.6.0 (R): "Şifre belirle" (eski "Şifre sıfırla")
            elif op=='pasif':
                if ad==actor:raise ValueError('Kendi hesabınızı kapatamazsınız.')
                kullanicilar.yonetim_denetimi(g.yk,hedef)
                _onay_kontrol(kullanicilar.onay_gerekli(hedef,None,0 if hedef['aktif'] else 1),ad)
                kullanicilar.guncelle(AYAR,ad,expected_version=expected,islem_yapan=actor,ip=ip(),aktif=0 if hedef['aktif'] else 1);mesaj='Hesap durumu değişti.'
            elif op=='sahip_ata':
                # İlk sahip ataması: etkin sahip yokken süperadmin tek bir hesabı (kendisi dahil) sahip yapar; sonrası yalnız sahipte.
                # 2.5.0: süperadmin için bu kapı yalnız HİÇ sahip olmamış kurulumda açıktır (teslimden sonra sahip hesabı pasife
                # alınsa ya da kilitlense bile firma yöneticisi kendini sahip yapamaz). Kurtarma: sunucuda CLI kullanici-rol.
                if not g.yk.get('sahip') and kullanicilar.sahip_gecmisi_var(AYAR):raise kullanicilar.Yasak(kullanicilar.SAHIP_ATA_YASAK_MESAJ)
                if kullanicilar.aktif_sahip_var(AYAR):raise kullanicilar.Yasak('Zaten etkin bir sahip var; yeni sahip atamasını yalnız sahip, hesabın Düzenle formundan yapar.')
                if not hedef:raise ValueError('Sahip yapılacak hesabı seçin.')
                _onay_kontrol('Sahip ataması',ad)
                u=kullanicilar.sahip_ata(AYAR,ad,actor,ip())
                if ad==actor:session['sv']=u['session_version']  # kendini atayan oturumda kalır
                mesaj=ad+' artık sahip. API anahtarları ve Erişim sınırı sayfaları yalnız sahibe açıktır.'
            elif op=='iki_adim_zorunlu':
                # 2.4.2: hesap başına 2FA zorunluluğu (Zorunlu / Zorunlu değil / Politikaya göre). Yalnız süperadmin ve sahip
                # değiştirir (2.5.0'dan beri süperadmin yalnız proje kullanıcılarında ve kendisinde; aşağıya bakın).
                # Satırın diğer düzenleme kısıtları burada uygulanmaz. Açık oturum düşmez.
                if not (g.yk.get('admin') or g.yk.get('sahip')):raise kullanicilar.Yasak('İki adımlı doğrulama zorunluluğunu yalnız süperadmin ve sahip değiştirebilir.')
                # 2.5.0: süperadmin (firma yöneticisi) yalnız düzenleyebildiği hesaplarda (proje kullanıcıları) ve kendi hesabında
                # değiştirir; başka süperadmin ve sahip hesaplarına dokunamaz. Sahip her hesapta değiştirir.
                if not g.yk.get('sahip') and ad!=actor:kullanicilar.yonetim_denetimi(g.yk,hedef)
                deger=iki_adim.hesap_ayari_degeri(request.form.get('iki_adim_zorunlu'))
                u=kullanicilar.guncelle(AYAR,ad,expected_version=expected if expected not in (None,'','-1') else None,islem_yapan=actor,ip=ip(),iki_adim_zorunlu=deger)
                mesaj='%s: iki adımlı doğrulama zorunluluğu → %s (şu an %s).' % (ad,iki_adim.HESAP_AYAR_ADLARI[iki_adim.hesap_ayari(u)],
                      'zorunlu' if iki_adim.zorunlu_mu(u,conn=baglanti()) else 'zorunlu değil')
            elif op=='kilit_ac':
                # 2.6.0-S3 (S3-05): Düzenle → İşlemler → "Kilidi aç". Hatalı giriş sayacı ve kilit sıfırlanır (denetime 'kilit_ac');
                # açık oturumlar düşmez. Süperadmin/sahip hesabının kilidini yalnız sahip açar (yonetim_denetimi).
                hedef=kullanicilar.bul(AYAR,ad)
                if not hedef:raise ValueError('Hesap bulunamadı.')
                kullanicilar.yonetim_denetimi(g.yk,hedef)
                if not (hedef.get('kilit_bitis') or (hedef.get('hatali_giris') or 0)):raise ValueError(ad+' hesabı kilitli değil.')
                kullanicilar.guncelle(AYAR,ad,islem_yapan=actor,ip=ip())
                mesaj=ad+': giriş kilidi açıldı; kişi hemen giriş yapabilir.'
            elif op in ('iki_adim_sifirla','iki_adim_cihazlar'):
                # 2.4.1: iki adımlı doğrulamayı sıfırlama / güvenilen cihazları iptal (telefon kaybı vb.).
                # 2.5.1 (I): süperadmin (firma yöneticisi) de yapar: proje kullanıcıları, diğer süperadminler ve kendisi; sahip
                # hesaplarına yalnız sahip dokunur. Yazılı onay, denetim satırı ve hedefin oturumlarının düşmesi aynıdır.
                if not (g.yk.get('admin') or g.yk.get('sahip')):raise kullanicilar.Yasak(IKI_ADIM_SIFIRLA_YASAK)
                if not g.yk.get('sahip') and yetki.sahip_mi(hedef.get('yetki')):raise kullanicilar.Yasak(SAHIP_2FA_YASAK)
                if op=='iki_adim_sifirla':
                    _onay_kontrol('İki adımlı doğrulamayı sıfırlama',ad)
                    onceki,cihaz=iki_adim.sifirla(baglanti(),ad,actor,ip())
                    if ad==actor:session['sv']=kullanicilar.bul(AYAR,ad)['session_version']  # kendini sıfırlayan oturumda kalır
                    mesaj=(ad+' için iki adımlı doğrulama sıfırlandı'+(' (%d güvenilen cihaz kaldırıldı)' % cihaz if cihaz else '')+
                           '; açık oturumları kapandı. Zorunluysa bir sonraki girişte yeniden kurar.') if onceki else ad+' hesabında iki adımlı doğrulama zaten kapalıydı; kalan kayıtlar temizlendi.'
                else:
                    n=iki_adim.cihazlari_kaldir(baglanti(),ad,actor,ip(),'sahip iptal etti' if g.yk.get('sahip') else 'süperadmin iptal etti')
                    mesaj='%s: %d güvenilen cihaz iptal edildi; bir sonraki girişte kod sorulur.' % (ad,n)
            else:raise ValueError('Bilinmeyen işlem.')
            flash(mesaj);return redirect(url_for('yonetim_kullanicilar')+('#gecici-sifre' if op=='sifre' else ''))
        except kullanicilar.Yasak as e:mesaj='Hata: '+str(e);durum=403
        except kullanicilar.KapsamHatasi as e:mesaj='Hata: '+str(e);durum=400  # 2.5.6 (M): kategori kapsamı doğrulaması
        except ValueError as e:mesaj='Hata: '+str(e);durum=200  # eski davranış: hata mesajıyla aynı sayfa (200)
        # 2.5.1 (I): hata, bir hesabın Düzenle panelinden geldiyse o panel açık gelir (yeniden açıp aramak gerekmez).
        if request.form.get('islem')!='ekle':acik_satir=(request.form.get('ad') or '').strip().lower()
    users=[]
    ben_sahip=bool(g.yk.get('sahip'))
    c_ia=baglanti();pol=iki_adim.politika(c_ia)
    cihaz_sayilari={r[0]:r[1] for r in c_ia.execute('SELECT kullanici_adi,COUNT(*) FROM iki_adim_cihazlar WHERE bitis>? GROUP BY kullanici_adi',(simdi(),))}
    # 2.5.6 (M): Düzenle hatasından sonra açık panelde formda seçilen kategori kapsamı korunur (yoksa "Seçili" sessizce "Tümü"ye
    # döner ve ikinci Kaydet kapsamı kaldırırdı). Yalnız işaretli projelerin "Seçili" seçimleri alınır.
    kapsam_formdan=None
    if request.method=='POST' and acik_satir and request.form.get('islem')=='guncelle':
        f_=request.form
        kapsam_formdan={p:[x for x in f_.getlist('kategori_'+p) if str(x).strip()] for p in dict.fromkeys(f_.getlist('projeler')) if f_.get('kapsam_'+p)=='secili'}
    kapsamlar={}
    for r in c_ia.execute('SELECT kullanici_adi,proje,kategori FROM panel_kullanici_kategori'):
        kapsamlar.setdefault(r['kullanici_adi'],{}).setdefault(r['proje'],set()).add(r['kategori'])
    for user in kullanicilar.hepsi(AYAR):
        parsed=yetki.coz(user['yetki']);rol=yetki.rol_kodu(user['yetki'])
        kapsam={p:v for p,v in kapsamlar.get(user['kullanici_adi'],{}).items() if p in parsed['projeler'] and not parsed['admin']}
        kozet=_kapsam_ozetleri(c_ia,kapsam)
        safe={k:v for k,v in user.items() if k not in kullanicilar.GIZLI_HESAP_ALANLARI}
        safe['sifre_gorulebilir']=bool(user.get('belirlenen_sifre_sakli'))  # 2.6.0 (R): yalnız var/yok; değer şablona gitmez
        safe.update(iki_adim=iki_adim.durum_etiketi(user,pol),iki_adim_cihaz=cihaz_sayilari.get(user['kullanici_adi'],0),
                    iki_adim_hesap=iki_adim.hesap_ayari(user))
        safe.update(ozet=yetki.ozet(user['yetki']),rol=rol,rol_adi=yetki.ROL_ADLARI[rol] if rol!='proje' else yetki.liste_rol_etiketi(parsed),
                    duzenlenebilir=ben_sahip or rol=='proje',
                    iki_adim_duzenlenebilir=ben_sahip or rol=='proje' or user['kullanici_adi']==g.k['kullanici_adi'],
                    # 2.5.1 (I): 2FA sıfırlama / cihaz iptali: sahip herkeste, süperadmin sahip hesapları dışında
                    iki_adim_sifirlanabilir=ben_sahip or rol!='sahip',ben=user['kullanici_adi']==g.k['kullanici_adi'],
                    proje_ozetleri=[dict(kod=p,seviye=yetki.proje_seviyesi(a),eylemler=sorted(a),kategoriler=kozet.get(p)) for p,a in sorted(parsed['projeler'].items())],
                    # 2.5.7 (O): liste hücresi seviyeye göre gruplu (her seviye bir satır, projeler yalnız kodla)
                    proje_gruplari=[dict(ad=ad,projeler=[dict(kod=p,eylemler=sorted(parsed['projeler'][p]),kategoriler=kozet.get(p)) for p in kodlar])
                                    for ad,kodlar in yetki.seviye_gruplari(parsed['projeler'])],
                    proje_satirlari=_proje_satirlari(parsed['projeler'],kapsam=kapsam_formdan if user['kullanici_adi']==acik_satir and kapsam_formdan is not None else kapsam),
                    rol_aciklama=yetki.ROL_ACIKLAMALARI[rol],
                    parsed_yetkiler=dict(rol={'sahip':'sahip','superadmin':'superadmin'}.get(rol,'admin'),
                    projeler=list(parsed['projeler']),eylemler={p:list(a) for p,a in parsed['projeler'].items()}))
        users.append(safe)
    # 2.6.0-S3 (S3-06): liste rol sırasıyla (sahip, süperadmin, proje kullanıcıları), rol içinde görünen ada göre.
    users.sort(key=lambda u:({'sahip':0,'superadmin':1}.get(u['rol'],2),str(u.get('ad') or u['kullanici_adi']).casefold(),u['kullanici_adi']))
    # 2.6.0-S3 (S3-08): tek etkin sahip kendi formunda başka rol seçemez (sunucu zaten reddeder; form önceden söyler).
    _aktif_sahipler=[u['kullanici_adi'] for u in users if u['rol']=='sahip' and u['aktif']]
    for u in users:u['son_sahip']=len(_aktif_sahipler)==1 and u['kullanici_adi']==_aktif_sahipler[0]
    gecici=_gecici_sifre_al() if request.method=='GET' else None
    sahip_var=kullanicilar.aktif_sahip_var(AYAR)
    # 2.5.0: "Sahip hesabını belirleyin" kartı süperadmine yalnız hiç sahip olmamış kurulumda görünür.
    sahip_ata_acik=not sahip_var and (ben_sahip or not kullanicilar.sahip_gecmisi_var(AYAR))
    return render_template('kullanicilar.html',kullanicilar=users,mesaj=mesaj,tum_projeler=projeler(),gecici_sifre=gecici,acik_satir=acik_satir,
                           ben_sahip=ben_sahip,sahip_var=sahip_var,sahip_ata_acik=sahip_ata_acik,sahip_adaylari=[u for u in users if u['aktif']],
                           iki_adim_politika=pol,iki_adim_politika_adi=iki_adim.POLITIKA_ADLARI[pol],iki_adim_bekleyen=[u['kullanici_adi'] for u in users if u['aktif'] and u['iki_adim']=='zorunlu_bekliyor']),durum


HESAP_SURUMU_YOK_MESAJI='Hesap sürümü formda yok (eski ya da eksik form); sayfayı yenileyip yeniden deneyin.'  # 2.6.0-S3 (S3-08)
SIFRE_YOK_MESAJI='Saklanan şifre yok (kişi şifresini değiştirmiş olabilir).'
SIFRE_OKUNAMIYOR_MESAJI='Saklanan şifre okunamıyor (sunucu anahtarı değişmiş). Yeni şifre belirleyin.'

@app.route('/yonetim/kullanicilar/sifre-goster',methods=['POST'])
@sahip_gerekli
def yonetim_sifre_goster():
    """2.6.0 (R): yalnız sahip; sahip ya da süperadminin belirlediği ve kişinin henüz değiştirmediği şifreyi döndürür.
    CSRF X-CSRF başlığıyla (before), yanıt önbelleğe alınmaz. Denetime 'sifre_goruntule' (aynı sahip + hedef için dakikada
    en çok 1 satır). Değer yoksa 404, çözülemezse (anahtar değişti) 409. Düz metin hiçbir zaman HTML'e gömülmez."""
    from . import sifre_kasasi
    ad=(request.form.get('ad') or (request.get_json(silent=True) or {}).get('ad') or '').strip().lower()
    u=kullanicilar.bul(AYAR,ad) if ad else None
    def yanit(veri,kod=200):
        r=jsonify(veri);r.status_code=kod;r.headers['Cache-Control']='no-store, private';r.headers['Pragma']='no-cache';return r
    if not u:return yanit(dict(ok=False,hata='Hesap bulunamadı.'),404)
    if not u.get('belirlenen_sifre_sakli'):return yanit(dict(ok=False,hata=SIFRE_YOK_MESAJI),404)
    duz=sifre_kasasi.coz(_kasa_anahtarlari(),ad,u['belirlenen_sifre_sakli'])
    if duz is None:return yanit(dict(ok=False,hata=SIFRE_OKUNAMIYOR_MESAJI),409)
    kim=g.k['kullanici_adi'];c=baglanti()
    esik=(datetime.now()-timedelta(minutes=1)).strftime('%Y-%m-%d %H:%M:%S')
    with db.transaction(c):
        if not c.execute("SELECT 1 FROM denetim WHERE islem='sifre_goruntule' AND kullanici=? AND hedef_id=? AND zaman>? LIMIT 1",(kim,ad,esik)).fetchone():
            db.denetim_yaz(c,kim,'sifre_goruntule',ip=ip(),hedef_turu='hesap',hedef_id=ad,aciklama='Belirlenen şifre görüntülendi')
    return yanit(dict(ok=True,sifre=duz))


YENI_ANAHTAR_OMRU_DK=10  # 2.6.0-S4 (S4-03): oluşturulan anahtarın tek kullanımlık gösterim kaydı en çok bu kadar kalır

def _yeni_anahtar_sakla(kid,anahtar,ad):
    """2.6.0-S4 (S4-03): Post/Redirect/Get için yeni anahtar, imzalı (şifrelenmemiş) oturum çerezine değil, sunucuda tek
    kullanımlık kayda yazılır (geçici şifre kalıbı): değer sifre_kasasi ile oluşturan kullanıcıya bağlı şifreli, oturumda
    yalnız rastgele belirteç. GET bir kez okur ve siler; sayfa yenilenince anahtar yeniden gösterilmez, yenisi oluşmaz."""
    from . import sifre_kasasi
    kim=g.k['kullanici_adi'];token=secrets.token_hex(16);c=baglanti()
    esik=(datetime.now()-timedelta(minutes=YENI_ANAHTAR_OMRU_DK)).strftime('%Y-%m-%d %H:%M:%S')
    with db.transaction(c):
        for row in c.execute("SELECT anahtar,deger FROM ayarlar WHERE anahtar LIKE 'yeni_api_anahtari:%'").fetchall():
            try:zaman=json.loads(row['deger']).get('zaman','')
            except (ValueError,TypeError,AttributeError):zaman=''
            if not zaman or zaman<esik:c.execute('DELETE FROM ayarlar WHERE anahtar=?',(row['anahtar'],))
        db.ayar_yaz(c,'yeni_api_anahtari:'+token,json.dumps({'id':kid,'ad':ad,'kim':kim,'zaman':simdi(),
                                                            'anahtar':sifre_kasasi.sifrele(app.secret_key,kim,anahtar)},ensure_ascii=False))
    session['yeni_api_anahtari']=token

def _yeni_anahtar_al():
    token=session.pop('yeni_api_anahtari',None)
    if not isinstance(token,str) or not re.fullmatch('[a-f0-9]{32}',token):return None
    c=baglanti()
    with db.transaction(c):
        raw=db.ayar_al(c,'yeni_api_anahtari:'+token)
        c.execute('DELETE FROM ayarlar WHERE anahtar=?',('yeni_api_anahtari:'+token,))
    try:data=json.loads(raw) if raw else None
    except ValueError:return None
    if not isinstance(data,dict) or data.get('kim')!=g.k['kullanici_adi']:return None
    if data.get('zaman','')<(datetime.now()-timedelta(minutes=YENI_ANAHTAR_OMRU_DK)).strftime('%Y-%m-%d %H:%M:%S'):return None
    from . import sifre_kasasi
    anahtar=sifre_kasasi.coz(_kasa_anahtarlari(),data['kim'],data.get('anahtar') or '')
    return dict(id=data.get('id'),anahtar=anahtar,ad=data.get('ad','')) if anahtar else None

@app.route('/yonetim/api-anahtarlari',methods=['GET','POST'])
@sahip_gerekli
def yonetim_api_anahtarlari():
    """2.3.2: dış sistemler için salt okunur API anahtarları. Yeni anahtar yalnız oluşturmadan sonraki ilk sayfada bir kez
    gösterilir (2.6.0-S4: Post/Redirect/Get; panel yalnız özetini saklar)."""
    c=baglanti();mesaj=None;yeni=None;durum=200
    if request.method=='POST':
        try:
            op=request.form.get('islem');kim=g.k['kullanici_adi']
            if op=='olustur':
                kapsam='*' if request.form.get('kapsam','secili')=='hepsi' else request.form.getlist('projeler')
                kid,anahtar=api_anahtarlari.olustur(c,request.form.get('ad',''),kapsam,yalniz_onayli=request.form.get('yalniz_onayli')=='1',
                    sql_izni=request.form.get('sql_izni')=='1',gorsel_izni=request.form.get('gorsel_izni')=='1',
                    son_kullanma=request.form.get('son_kullanma') or None,olusturan=kim,ip=ip(),tanimli_projeler=projeler(),
                    izinli_ipler=request.form.get('izinli_ipler',''))
                _yeni_anahtar_sakla(kid,anahtar,db.metin_temizle(request.form.get('ad',''),80).strip())
                flash('Anahtar oluşturuldu. Aşağıdaki değeri şimdi kopyalayın; bir daha gösterilmez.')
                return redirect(url_for('yonetim_api_anahtarlari')+'#yeni-anahtar-deger')
            elif op in ('iptal','ip'):
                try:kid=_kimlik(request.form.get('id',''))
                except ValueError:raise ValueError('Anahtar bulunamadı.')
                row=c.execute('SELECT ad,iptal,izinli_ipler FROM api_anahtarlari WHERE id=?',(kid,)).fetchone()  # 2.6.0-S4: +izinli_ipler
                if not row:raise ValueError('Anahtar bulunamadı.')
                if op=='iptal':
                    # 2.4.0: iptal geri alınamaz; anahtarın adı yazılarak onaylanır (sunucuda doğrulanır).
                    if not row['iptal'] and not kullanicilar.onay_dogru(row['ad'],request.form.get('onay','')):
                        raise ValueError('İptal için onay kutusuna anahtarın adını ("'+row['ad']+'") yazın.')
                    mesaj='Anahtar iptal edildi; bu anahtarla gelen istekler artık reddedilir.' if api_anahtarlari.iptal(c,kid,kim,ip()) else 'Anahtar zaten iptal edilmişti.'
                else:
                    # 2.6.0-S4 (S4-11): dolu listeyi tamamen boşaltmak (anahtarı her adrese açmak) yazılı onay ister;
                    # Erişim sınırı sayfasındaki "listeyi temizle" ile aynı kural (sunucuda doğrulanır).
                    if (row['izinli_ipler'] or '').strip() and not erisim.normalle(request.form.get('izinli_ipler','')) \
                            and not kullanicilar.onay_dogru(row['ad'],request.form.get('onay','')):
                        raise ValueError('Dolu IP listesini boşaltmak anahtarı her adrese açar: onay kutusuna anahtarın adını ("'+row['ad']+'") yazın.')
                    yeni_liste=api_anahtarlari.ip_guncelle(c,kid,request.form.get('izinli_ipler',''),kim,ip())
                    mesaj=('"'+row['ad']+'" anahtarı artık yalnız şu adreslerden kullanılabilir: '+yeni_liste.replace('\n',', ')) if yeni_liste else ('"'+row['ad']+'" anahtarı için ek IP sınırı kaldırıldı.')
                flash(mesaj);return redirect(url_for('yonetim_api_anahtarlari'))
            else:raise ValueError('Bilinmeyen işlem.')
        except ValueError as e:mesaj='Hata: '+str(e);durum=400
    # Oluşturma hatasında girilenler forma geri yazılır (ad, kapsam, projeler, izinler, tarih, IP listesi).
    giris=request.form if (request.method=='POST' and durum==400 and request.form.get('islem')=='olustur') else None
    if request.method=='GET':yeni=_yeni_anahtar_al()
    return render_template('api_anahtarlari.html',anahtarlar=api_anahtarlari.listele(c),gunluk=api_anahtarlari.son_gunluk(c,50),
                           tum_projeler=projeler(),yeni=yeni,mesaj=mesaj,giris=giris,api_acik=api.acik_mi(),dakika_siniri=api.dakika_siniri(),
                           bugun=datetime.now().strftime('%Y-%m-%d'),kilavuz=_api_kilavuz(),erisim_durum=erisim.durum_ozeti(c,request)),durum


# 2.4.0 — Erişim sınırı (IP izin listesi; yalnız sahip). Kayıt/okuma erisim.ayar_oku / erisim.ayar_yaz üzerinden
# (genel Ayarlar sayfası da aynı işlevleri çağırabilir). Ayrıntı: app/erisim.py ve DEGISIKLIKLER_v2.4.0-B1.md.
@app.route('/yonetim/erisim',methods=['GET','POST'])
@sahip_gerekli
def yonetim_erisim():
    c=baglanti();mesaj=None;durum=200;form={}
    if request.method=='POST':
        form={k:request.form.get(k,'') for k in ('panel','api')}
        try:
            op=request.form.get('islem','kaydet');kim=g.k['kullanici_adi']
            if op=='temizle':
                tur=request.form.get('tur','panel')
                if tur not in erisim.TURLER:raise ValueError('Bilinmeyen liste.')
                if not kullanicilar.onay_dogru(kim,request.form.get('onay','')):
                    raise ValueError('Listeyi temizlemek için onay kutusuna kendi kullanıcı adınızı ("'+kim+'") yazın.')
                erisim.ayar_yaz(c,tur,'',kim,ip())
                mesaj=erisim.TURLER[tur][2]+' erişim listesi temizlendi; artık her adresten erişilebilir.'
            elif op=='kaydet':
                panel_yeni=erisim.normalle(form['panel']);api_yeni=erisim.normalle(form['api'])
                bilgi=erisim.istemci(request)
                if panel_yeni:
                    if bilgi['vekil_suphesi']:
                        raise ValueError('Sunucu ziyaretçi adresini göremiyor (TRUST_PROXY=1 gerekli). Bu durumda liste herkesi engeller; '
                                         'önce .env içinde TRUST_PROXY=1 yapıp kanit-web hizmetini yeniden başlatın.')
                    if not erisim.muaf_mi(request) and not erisim.izinli_mi(bilgi['ip'],erisim.liste_coz(panel_yeni)) and request.form.get('kendimi_disarida')!='1':
                        raise ValueError('Şu anki adresiniz ('+str(bilgi['ip'])+') panel listesinde yok; kaydederseniz panele bir daha giremezsiniz. '
                                         'Adresinizi ekleyin ya da "Kendi adresimi dışarıda bırakmayı anlıyorum" kutusunu işaretleyin.')
                eski_panel=erisim.ayar_oku(c,'panel')['metin'];eski_api=erisim.ayar_oku(c,'api')['metin']
                if eski_panel and not panel_yeni or eski_api and not api_yeni:
                    if not kullanicilar.onay_dogru(kim,request.form.get('onay','')):
                        raise ValueError('Dolu bir listeyi boşaltmak sınırı kaldırır; onay kutusuna kendi kullanıcı adınızı ("'+kim+'") yazın.')
                erisim.ayar_yaz(c,'panel',panel_yeni,kim,ip());erisim.ayar_yaz(c,'api',api_yeni,kim,ip())
                mesaj='Erişim sınırı kaydedildi. '+('Panel: '+str(len(panel_yeni.split())) +' adres/blok.' if panel_yeni else 'Panel: sınır yok.')+' '+('API: '+str(len(api_yeni.split()))+' adres/blok.' if api_yeni else 'API: genel sınır yok.')
            else:raise ValueError('Bilinmeyen işlem.')
            flash(mesaj);return redirect(url_for('yonetim_erisim'))
        except ValueError as e:mesaj='Hata: '+str(e);durum=400
    d=erisim.durum_ozeti(c,request)
    anahtar_listeleri=[a for a in api_anahtarlari.listele(c) if a.get('izinli_ipler') and a['durum']=='etkin']
    return render_template('erisim.html',d=d,mesaj=mesaj,form=form,anahtar_listeleri=anahtar_listeleri,
                           trust_proxy=str(AYAR.get('TRUST_PROXY','0')).lower() in ('1','true')),durum

def _api_kilavuz():
    """2.3.5: Kullanım kılavuzu kartı (örnekler panelin dış adresiyle: request.url_root; TRUST_PROXY ile X-Forwarded-* dikkate alınır)."""
    from . import api_kilavuz
    return api_kilavuz.kilavuz(request.url_root,api.dakika_siniri())

# 2.6.0-S4 (S4-07): Bot sayfası iletileri işleme özgü (neyin kime yapıldığı); önceden her işlem "İşlem sunucuya uygulandı." derdi.
BOT_ISLEM_MESAJLARI={'onayla':'{tg} onaylandı; kişi bot parolası girmeden kanıt gönderebilir.','onay_kaldir':'{tg} kişisinin onayı kaldırıldı.',
                     'engelle':'{tg} engellendi; bot mesajları işlenmez.','engel_kaldir':'{tg} kişisinin engeli kaldırıldı.',
                     'tam_sifirla':'{tg} tam sıfırlandı; kişi yeniden bot parolası girecek.','bakim_ac':'Bakım modu açıldı; kullanıcı akışları bakım iletisi alır.',
                     'bakim_kapat':'Bakım modu kapatıldı.','bot_duraklat':'Bot duraklatıldı; Sürdür seçilene kadar mesaj işlenmez.',
                     'bot_surdur':'Bot sürdürüldü; mesaj işleme yeniden başladı.','kategori_ekle':'Kategori kaydedildi: {code}.',
                     'kategori_sil':'Kategori kaldırıldı: {code}.','kategori_yayinla':'Kategori değişiklikleri kaydedildiği anda geçerlidir.'}

def _bot_geri_adres(tg):
    """2.6.0-S4 (S4-03/S4-08): işlemden sonra Post/Redirect/Get. Kişi detayından gelen form (geri=kullanici) detaya döner;
    Bot sayfasında arama/süzgeç (q, tg_durum, sure) korunur. Yalnız bilinen uçlara yönlendirilir.
    2.6.0-S4: '#kullanicilar' çapası kullanılmaz; çapa sayfayı kullanıcı bölümüne kaydırıyor, üstteki hata/başarı iletisi
    görünmüyordu."""
    if request.form.get('geri')=='kullanici':
        try:return url_for('bot_kullanici_detay',tg_id=bot_yonetim._var_olan_id(tg))
        except ValueError:pass
    args={k:request.args.get(k,'')[:100] for k in ('q','tg_durum','sure') if request.args.get(k)}
    return url_for('bot_sayfasi',**args)

@app.route('/bot',methods=['GET','POST'])
@sahip_gerekli  # 2.5.0: teknik (yalnız sahip)
def bot_sayfasi():
    c=baglanti(); mesaj=None
    if request.method=='POST':
        op=request.form.get('islem'); tg=request.form.get('tg_id','').strip(); ad=request.form.get('ad','').strip(); kim=g.k['kullanici_adi']
        adres=ip(); kategori='message'
        try:
            # Ad boşsa kullanıcının Telegram'dan gelen adı korunur; sayısal ID ada yazılmaz.
            # 2.6.0-S4 (S4-02): her işlem İşlem Geçmişi'ne isteğin IP'siyle (kişi işlemlerinde hedef kişiyle) yazılır.
            if op=='onayla': bot_yonetim.onayla(AYAR,c,tg,ad,kim,ip=adres)
            elif op=='onay_kaldir': bot_yonetim.onay_kaldir(AYAR,c,tg,kim,ip=adres)
            elif op=='engelle': bot_yonetim.engelle(AYAR,c,tg,ad,request.form.get('sebep') or 'panel',kim,ip=adres)
            elif op=='engel_kaldir': bot_yonetim.engel_kaldir(AYAR,c,tg,kim,ip=adres)
            elif op in ('bakim_ac','bakim_kapat'): bot_yonetim.bakim_modu_ayarla(AYAR,c,op=='bakim_ac',kim,ip=adres)
            elif op=='oturum_temizle':
                bot_yonetim.oturum_temizle(AYAR,c,tg or None,kim,ip=adres)
                mesaj=(tg+' kişisinin açık oturumu temizlendi.') if tg else 'Tüm açık oturumlar temizlendi.'
            elif op=='kategori_ekle':
                from . import katalog
                katalog.save_category(c,request.form.get('code',''),request.form.get('label',''),mode=request.form.get('mode','tek_uye'),projects=projeler(),questions=None,actor=kim)
            elif op=='kategori_sil': bot_yonetim.kategori_sil(AYAR,c,request.form.get('code',''),kim,ip=adres)
            elif op=='yedek': mesaj=bot_yonetim.geri_yuklenebilir_yedek_al(AYAR,c,kim,adres)  # 2.4.0: --geri-yukle ile açılır (.db.gz)
            elif op=='tam_sifirla': bot_yonetim.tam_sifirla(AYAR,c,tg,kim,ip=adres)
            elif op in ('bot_duraklat','bot_surdur'): bot_yonetim.bot_kontrol(AYAR,c,op=='bot_duraklat',kim,ip=adres)
            elif op=='kategori_yayinla': pass
            elif op=='inbox_tekrar':
                n=bot_yonetim.tekrar_dene(AYAR,c,request.form.get('update_id') or None,kim,ip=adres)
                mesaj='%d başarısız güncelleme tekrar kuyruğuna alındı.' % n
            elif op=='yenile': pass
            else: raise ValueError('Bilinmeyen işlem.')
            if not mesaj and op in BOT_ISLEM_MESAJLARI:
                mesaj=BOT_ISLEM_MESAJLARI[op].format(tg=tg,code=str(request.form.get('code','')).strip().lower()[:48])
        except (ValueError,OSError) as e:
            mesaj='Hata: '+str(e); kategori='hata'
            # 2.6.0-S4: hatalı işlemde girilen ID, yönlendirilen sayfada işlemin kartına bir kez geri doldurulur (düzeltmesi kolay olsun).
            if tg and op in ('onayla','engelle','tam_sifirla') and request.form.get('geri')!='kullanici':
                session['bot_hatali_tg']={'islem':op,'tg':tg[:64]}
        # 2.6.0-S4 (S4-03): Post/Redirect/Get — F5 işlemi (onay, engel, yedek, sıfırlama) yeniden göndermez.
        if mesaj: flash(mesaj,kategori)
        return redirect(_bot_geri_adres(tg))
    sure=bot_yonetim.sure_normalle(request.args.get('sure',''))
    if request.args.get('sure','') and not sure and not mesaj: mesaj='Son görülme filtresi tanınmadı; tüm zamanlar gösteriliyor.'
    tg_durum=request.args.get('tg_durum','hepsi') if request.args.get('tg_durum','hepsi') in ('hepsi','onayli','engelli','onaysiz') else 'hepsi'
    hatali_tg=session.pop('bot_hatali_tg',None)  # 2.6.0-S4
    if not isinstance(hatali_tg,dict): hatali_tg=None
    return render_template('bot.html',hatali_tg=hatali_tg,mesaj=mesaj,durum=durum_bilgisi(),istatistik=bot_yonetim.istatistik(c),kullanici_q=request.args.get('q','')[:100],kullanici_durum=tg_durum,kullanici_sure=sure,tg_kullanicilar=bot_yonetim.kullanicilari_ara(c,request.args.get('q',''),tg_durum,sure,limit=500),olu_mektuplar=[dict(r) for r in c.execute("SELECT bot_id,update_id,deneme,hata,guncelleme FROM tg_gelen WHERE durum='olu' ORDER BY guncelleme DESC LIMIT 50")],kategoriler=bot_yonetim.kategoriler(AYAR),bakim=bot_yonetim.bakim_modu(AYAR),oturumlar=bot_yonetim.oturumlar(AYAR),log=bot_yonetim.son_log(AYAR,150),hatalar=bot_yonetim.son_log(AYAR,40,True),cfg=bot_yonetim.config(AYAR),islemler=bot_yonetim.son_islemler(c))

@app.route('/bot/islemler.json')
@sahip_gerekli
def bot_islemler_json():
    return jsonify(islemler=bot_yonetim.son_islemler(baglanti()),bekleyen=0)

# 2.4.0 — İşlem Geçmişi: serbest arama (kayıt no/anahtar, personel, kullanıcı, açıklama, IP), IP sütunu (yalnız yönetici),
# okunur ayrıntı (rol, onay, ayar, alan değişiklikleri; "Ham" düğmesiyle özgün değer), CSV ve hızlı tarih düğmeleri.
ISLEM_ADLARI.update({'sahip_atama':'Sahip atadı','erisim_ayar':'Erişim sınırını değiştirdi','erisim_red':'İzinsiz adresten erişim engellendi',
                     'api_anahtar_ip':'API anahtarının IP listesini değiştirdi','denetim_aktar':'İşlem Geçmişi CSV indirdi'})
DENETIM_ADLARI.update({'sahip_atama':'Sahip ataması','erisim_ayar':'Erişim sınırı ayarı','erisim_red':'Erişim engeli (IP)',
                       'api_anahtar_ip':'API anahtarı IP listesi','denetim_aktar':'İşlem Geçmişi CSV'})
ISLEM_ADLARI.update({'sifre_belirle':'Şifre belirledi','sifre_goruntule':'Belirlenen şifreyi görüntüledi'})  # 2.6.0 (R)
DENETIM_ADLARI.update({'sifre_belirle':'Şifre belirleme','sifre_goruntule':'Şifre görüntüleme'})  # 2.6.0 (R)
DENETIM_ALAN_ADLARI={'yetki':'Rol','aktif':'Durum','ad':'Görünen ad','sifre_degistir':'İlk girişte şifre değiştirme','parola_degisti':'Şifre',
                     'personel':'Personel','kategori':'Kategori','aciklama':'Açıklama','tarih':'Tarih','uye_id':'Üye no','ana_uye_id':'Ana üye no',
                     'lead_id':'Lead','link':'Link','proje':'Proje','izinli_ipler':'İzinli adresler','adresler':'Adresler','projeler':'Projeler',
                     'yalniz_onayli':'Yalnız onaylı','sql_izni':'SQL izni','gorsel_izni':'Görsel izni','son_kullanma':'Son kullanma','onek':'Önek',
                     'hatali_giris':'Hatalı deneme','kilit_bitis':'Kilit bitişi','liste':'Liste','kaynak':'Kaynak'}
# 2.6.0-S2 (S2-06): ham alan adları ('iki adim zorunlu', 'kategoriler') ayrıntıda görünmesin.
DENETIM_ALAN_ADLARI.update({'iki_adim_zorunlu':'İki adımlı doğrulama zorunlu','kategoriler':'Kategori kapsamı'})

def _denetim_rol(value):
    """2.6.0-S2 (S2-06): rol değeri seviye adıyla ('GA: Düzenleyici', 'OF: Proje admini'); süperadmin/sahip yetki.ozet ile."""
    parsed=yetki.coz(value)
    if parsed['sahip'] or parsed['admin'] or not parsed['gecerli']:return yetki.ozet(value)
    return '; '.join(p+': '+yetki.kisa_seviye_adi(a) for p,a in sorted(parsed['projeler'].items())) or 'Proje yetkisi yok'

def _denetim_kapsam(value):
    """2.6.0-S2 (S2-06): kategori kapsamı {PROJE: [kod, …]} → 'OF: Manuel kayıt, CVPS, DDS' (katalog adları)."""
    if not isinstance(value,dict) or not value:return 'yok (bütün kategoriler)'
    from . import kategori_baslik as kb
    harita=kb.baslik_haritasi(baglanti())
    def ad(d):
        d=str(d)
        if d in (kb.MANUEL_DEGER,kb.BOS_DEGER):return kb.deger_adi(d)
        return harita.kod.get(kb.anahtar(d)) or d
    return '; '.join('%s: %s' % (p,', '.join(ad(d) for d in (v if isinstance(v,list) else [v]))) for p,v in sorted(value.items()))
CSV_EN_COK_SATIR=50000

def _json_sozluk(value):
    try:data=json.loads(value) if isinstance(value,str) else value
    except (ValueError,TypeError):return None
    return data if isinstance(data,dict) else None

def _denetim_deger(alan,value):
    if alan=='yetki':return _denetim_rol(value) if value is not None else '—'  # 2.6.0-S2 (S2-06): seviye adı
    if alan=='kategoriler':return _denetim_kapsam(value)  # 2.6.0-S2 (S2-06)
    if alan=='iki_adim_zorunlu':return 'Evet' if value in (1,True,'1') else 'Hayır'  # 2.6.0-S2 (S2-06)
    if alan=='aktif':return 'Aktif' if value in (1,True,'1') else 'Pasif'
    if alan in ('sifre_degistir','yalniz_onayli','sql_izni','gorsel_izni'):return 'evet' if value in (1,True,'1') else 'hayır'
    if alan=='parola_degisti':return 'değiştirildi'
    if isinstance(value,list):return ', '.join(str(x) for x in value) if value else '(boş — sınır yok)' if alan in ('adresler','izinli_ipler') else '(boş)'
    if value is None or value=='':return '—'
    return str(value)

def _denetim_okunur(item):
    """İşlem Geçmişi okunur satırları (ham JSON yerine). Liste ya da None (özel biçim yok → eski 'Önceki / yeni' gösterimi)."""
    code=str(item.get('islem') or '');eski=_json_sozluk(item.get('eski'));yeni=_json_sozluk(item.get('yeni'))
    if code in ('onayla','onay_kaldir','sil','geri_al','bildirim_okundu'):return None
    if code=='erisim_ayar' and (eski or yeni):
        liste=(yeni or eski or {}).get('liste','')
        return [liste+' listesi: '+_denetim_deger('adresler',(eski or {}).get('adresler',[]))+' → '+_denetim_deger('adresler',(yeni or {}).get('adresler',[]))]
    if eski is None and yeni is None:return None
    eski=eski or {};yeni=yeni or {};lines=[]
    for alan in list(dict.fromkeys([*eski.keys(),*yeni.keys()])):
        ad=DENETIM_ALAN_ADLARI.get(alan,alan.replace('_',' '))
        if alan in eski and alan in yeni:
            if eski[alan]==yeni[alan]:lines.append(ad+': değiştirildi');continue  # gizlenen değerler ([GİZLİ]) aynı görünür
            lines.append(ad+': '+_denetim_deger(alan,eski[alan])+' → '+_denetim_deger(alan,yeni[alan]))
        elif alan in yeni:lines.append(ad+': '+_denetim_deger(alan,yeni[alan]))
        else:lines.append(ad+' (önceki): '+_denetim_deger(alan,eski[alan]))
    return lines or None

def _denetim_sorgu(args):
    """(where listesi, parametreler, filtreler, uyarı). Kapsam kuralları: süperadmin hepsini, diğerleri yalnız yetkili projelerin kayıtlarını görür."""
    allowed=_allowed();where=['1=1'];params=[]
    if not g.yk['admin']:
        if not allowed:abort(403)
        # 2.5.0 (C): Telegram kişi kuralları (kayıtsız satır, hedef_turu='tg_kisi') proje alanıyla kapsamlanır.
        yer=','.join('?' for _ in allowed)
        where.append("(k.proje IN ("+yer+") OR (k.id IS NULL AND d.hedef_turu='tg_kisi' AND d.proje IN ("+yer+")))");params.extend(allowed);params.extend(allowed)
        gizli_sql,gizli_par=_gizli_kayit_sql('k',allowed,sol_birlesim=True)
        if gizli_sql:where.append(gizli_sql);params.extend(gizli_par)
    if not yetki.teknik_mi(g.yk):
        # 2.5.0: süperadmin (firma yöneticisi) ve proje kullanıcıları teknik işlem türlerini görmez (görünüm ve CSV).
        teknik_sql,teknik_par=teknik_yuzey.sql_disla('d.islem');where.append(teknik_sql);params.extend(teknik_par)
    filters={key:args.get(key,'')[:100] for key in ('q','kullanici','islem','proje','tarih1','tarih2')}
    if filters['proje']:
        if filters['proje'] not in allowed:abort(403)
        where.append('d.proje=?');params.append(filters['proje'])
    for key in ('kullanici','islem'):
        if filters[key]:where.append('d.'+key+' LIKE ?');params.append('%'+filters[key]+'%')
    q=filters['q'].strip()
    if q:
        # LIKE joker karakterleri (% _ \) kaçışlanır: 'tg:1_2' araması 'tg:1x2' ile eşleşmesin.
        like='%'+q.replace('\\','\\\\').replace('%','\\%').replace('_','\\_')+'%'
        kosul=["d.kullanici LIKE ? ESCAPE '\\'","d.islem LIKE ? ESCAPE '\\'","d.anahtar LIKE ? ESCAPE '\\'","d.hedef_id LIKE ? ESCAPE '\\'","k.personel LIKE ? ESCAPE '\\'","d.aciklama LIKE ? ESCAPE '\\'"]
        par=[like]*6
        if yetki.teknik_mi(g.yk):kosul.append("d.ip LIKE ? ESCAPE '\\'");par.append(like)  # 2.5.0: IP araması yalnız sahip
        no=q.lstrip('#').strip()
        # 19+ haneli sayı SQLite INTEGER'a sığmaz (OverflowError → 500); o zaman yalnız LIKE aramaları kullanılır.
        if no.isascii() and no.isdigit() and len(no)<=18:kosul.append('k.id=?');par.append(int(no))
        where.append('('+' OR '.join(kosul)+')');params.extend(par)
    uyari=None
    for key,op,tail in (('tarih1','>=',' 00:00:00'),('tarih2','<=',' 23:59:59')):
        if filters[key]:
            try:datetime.strptime(filters[key],'%Y-%m-%d')
            except ValueError:uyari='Geçersiz tarih.';continue
            where.append('d.zaman '+op+' ?');params.append(filters[key]+tail)
    if filters['tarih1'] and filters['tarih2'] and filters['tarih1']>filters['tarih2']:
        # Bildirimler sayfasıyla aynı kural: tam sayfa 400 yerine formda uyarı; form değerleri korunur.
        uyari='Başlangıç tarihi bitişten sonra olamaz.'
    return where,params,filters,uyari

def _denetim_satiri(row):
    from .guvenli_log import log_row
    item=log_row(row)
    if item['record_id']:item.update(hedef_turu='kayit',hedef_id=str(item['record_id']))
    elif item.get('hedef_turu')=='kayit':
        # Kayıt tablosunda karşılığı olmayan hedef: proje kaydı ya da artık bulunmayan kayıt anahtarı.
        item['hedef_turu']='proje' if str(item.get('islem') or '').startswith('katalog_proje') else 'anahtar'
    if 'hata' in item['islem']:item['sonuc']='hata'
    item['sonuc']={'ok':'Başarılı','hata':'Hata','uyari':'Uyarı'}.get(item.get('sonuc'),item.get('sonuc') or 'Tamamlandı')
    item['islem_adi']=islem_adi(item['islem'],DENETIM_ADLARI);item['islem_bilinen']=item['islem'] in DENETIM_ADLARI
    item['ayrinti'],item['ayrinti_katla']=_denetim_ayrinti(item)
    item['okunur']=_denetim_okunur(item)
    # 2.6.0-S2: hesap ekleme / 2FA güncelleme açıklaması ('2FA zorunluluğu: …') aynı bilgiyi okunur 'İki adımlı doğrulama zorunlu'
    # satırıyla tekrar ediyordu: açıklama tek terimle ('İki adımlı doğrulama zorunluluğu') gösterilir, tekrar eden satır atlanır.
    aciklama=item.get('aciklama')
    if isinstance(aciklama,str) and aciklama.startswith('2FA zorunluluğu'):
        item['aciklama']='İki adımlı doğrulama zorunluluğu'+aciklama[len('2FA zorunluluğu'):]
        if item['okunur']:item['okunur']=[x for x in item['okunur'] if not x.startswith(DENETIM_ALAN_ADLARI['iki_adim_zorunlu']+':')] or None
    item['sebep_etiketi']='Sebep' if item['islem'] in ('sil','geri_al') else 'Açıklama'
    if not yetki.teknik_mi(g.yk):item['ip']=None  # 2.5.0: IP adresleri yalnız sahibe görünür (teknik yüzey)
    return item

def _denetim_islem_secenekleri():
    """2.5.0: İşlem süzgeci önerileri; sahip olmayana teknik işlem kodları (satırları zaten gösterilmez) önerilmez."""
    if yetki.teknik_mi(g.yk):return DENETIM_ADLARI
    from . import teknik_yuzey
    return {k:v for k,v in DENETIM_ADLARI.items() if not teknik_yuzey.teknik_islem_mi(k)}

DENETIM_SORGU_KAYNAK=' FROM denetim d LEFT JOIN kayitlar k ON k.anahtar=d.anahtar WHERE '

@app.route('/denetim')
@admin_gerekli  # 2.6.0 (R): İşlem Geçmişi yalnız süperadmin ve sahipte; proje kullanıcısına 403
def denetim():
    where,params,filters,uyari=_denetim_sorgu(request.args)
    try:page=max(1,min(1000000,int(request.args.get('s','1'))))
    except ValueError:abort(400)
    source=DENETIM_SORGU_KAYNAK+' AND '.join(where)
    total=0 if uyari else baglanti().execute('SELECT COUNT(*)'+source,params).fetchone()[0]
    rows=[_denetim_satiri(row) for row in ([] if uyari else baglanti().execute('SELECT d.*,k.id record_id,k.personel kayit_personel'+source+' ORDER BY d.id DESC LIMIT 50 OFFSET ?',[*params,(page-1)*50]))]
    bugun=datetime.now().date()
    hizli=[('Bugün',bugun,bugun),('Son 7 gün',bugun-timedelta(days=6),bugun),('Son 30 gün',bugun-timedelta(days=29),bugun),('Bu ay',bugun.replace(day=1),bugun)]
    hizli_tarih=[dict(ad=ad,tarih1=t1.isoformat(),tarih2=t2.isoformat(),secili=filters['tarih1']==t1.isoformat() and filters['tarih2']==t2.isoformat()) for ad,t1,t2 in hizli]
    csv_args={k:v for k,v in filters.items() if v}
    return render_template('denetim.html',logs=rows,kayitlar=rows,toplam=total,sayfa=page,sayfa_sayisi=max(1,(total+49)//50),filters=filters,q=filters['q'],
                           islem_adlari=_denetim_islem_secenekleri(),uyari=uyari,ip_goster=yetki.teknik_mi(g.yk),hizli_tarih=hizli_tarih,csv_url=url_for('denetim_csv',**csv_args))

@app.route('/denetim.csv')
@admin_gerekli  # 2.6.0 (R)
def denetim_csv():
    """Süzülmüş İşlem Geçmişi: UTF-8 BOM + ';' + CRLF (Türkçe Excel), formül enjeksiyonuna karşı güvenli hücreler, en çok 50.000 satır."""
    import csv
    from flask import Response
    where,params,filters,uyari=_denetim_sorgu(request.args)
    if uyari:abort(400,uyari)
    source=DENETIM_SORGU_KAYNAK+' AND '.join(where)
    ip_goster=yetki.teknik_mi(g.yk)  # 2.5.0: CSV'de IP sütunu yalnız sahip
    out=io.StringIO();w=csv.writer(out,delimiter=';',lineterminator='\r\n',quoting=csv.QUOTE_MINIMAL)
    w.writerow(['Zaman','Kullanıcı','İşlem','İşlem kodu','Hedef','Proje','Personel','Sonuç','Ayrıntı','Açıklama']+(['IP'] if ip_goster else []))
    adet=0
    for row in baglanti().execute('SELECT d.*,k.id record_id,k.personel kayit_personel'+source+' ORDER BY d.id DESC LIMIT ?',[*params,CSV_EN_COK_SATIR]):
        r=_denetim_satiri(row);adet+=1
        hedef=('Kayıt #'+str(r['hedef_id'])) if r.get('hedef_turu')=='kayit' and r.get('hedef_id') else (r.get('hedef_id') or r.get('anahtar') or '')
        ayrinti=' | '.join(r['okunur'] or r['ayrinti'] or [])
        hucreler=[r.get('zaman'),r.get('kullanici'),r.get('islem_adi'),r.get('islem'),hedef,r.get('proje'),r.get('kayit_personel'),r.get('sonuc'),ayrinti,r.get('aciklama')]+([r.get('ip')] if ip_goster else [])
        w.writerow([personel_ozeti.guvenli_hucre('' if v is None else str(v)) for v in hucreler])
    db.denetim_yaz(baglanti(),g.k['kullanici_adi'],'denetim_aktar',yeni='csv:%d' % adet,ip=ip(),hedef_turu='sistem',aciklama='İşlem Geçmişi CSV')
    resp=Response(('\ufeff'+out.getvalue()).encode('utf-8'),mimetype='text/csv')  # 2.6.0-S2 (S2-12): Werkzeug charset'i kendisi ekler
    resp.headers['Content-Disposition']='attachment; filename="islem-gecmisi-%s.csv"' % datetime.now().strftime('%Y%m%d-%H%M')
    return resp


@app.route('/durum.json')
@sahip_gerekli
def durum_json():
    return jsonify(durum_bilgisi())

def _scoped_counts():
    allowed=_allowed()
    if not allowed:return {},'0'
    places=','.join('?' for _ in allowed)
    gizli_sql,gizli_par=_gizli_kayit_sql('',allowed)
    rows=baglanti().execute('SELECT proje,SUM('+db.BEKLEYEN_SQL+') bekleyen,SUM(kt=1 AND silindi=0) onayli,SUM(silindi=1) silinen,COUNT(*) toplam,SUM(surum) version_sum,SUM('+db.BEKLEYEN_SQL+' AND '+_GECIKEN_SQL+') geciken FROM kayitlar WHERE proje IN ('+places+')'+(' AND '+gizli_sql if gizli_sql else '')+' GROUP BY proje',[_hatirlatma_gun(),*allowed,*gizli_par]).fetchall()
    counts={p:dict(bekleyen=0,onayli=0,silinen=0,toplam=0,geciken=0) for p in allowed}
    stamp=[]
    for row in rows:
        counts[row['proje']]={key:row[key] or 0 for key in ('bekleyen','onayli','silinen','toplam','geciken')}
        stamp.append([row['proje'],row['toplam'],row['version_sum'],row['onayli'],row['silinen']])
    # 2.5.6 (M): kategori kapsamı olan hesapta kapsam dışı kayıtlardaki yorumlar damgayı değiştirmez ("Yeni değişiklik var" çıkmaz).
    kapsam_sql,kapsam_par=_kapsam_kayit_sql('k')
    comments=baglanti().execute('SELECT COUNT(*),MAX(y.id) FROM yorumlar y JOIN kayitlar k ON k.id=y.kayit_id WHERE k.proje IN ('+places+')'+(' AND '+kapsam_sql if kapsam_sql else ''),[*allowed,*kapsam_par]).fetchone()
    stamp.append(list(comments))
    return counts,json.dumps(stamp,separators=(',',':'))

BILDIRIM_TUR_ADLARI={'soru':'Soru','yanit':'Yanıt','yorum':'Yorum','onay':'Onay','red':'Red','kanit':'Yeni kanıt','kayit':'Yeni kayıt','onay_kaldir':'Onay kaldırıldı','hatirlatma':'Hatırlatma'}

def _bildirim_hedef(row):
    """2.3.1: bildirime tıklanınca açılacak adres. Kayıt → kayıt modalı (durum=hepsi, liste dışı olsa da açılır);
    yorum/soru/yanıt → aynı modalda ilgili yorum vurgulanır (&yorum=); hatırlatma özeti → projenin bekleyen listesi.
    2.3.3: gün sonu özeti → tüm projelerin bekleyen listesi; 2 saat toplu bildirimi → projenin bekleyen listesi (gün süzgeci yok);
    2 saat kayıt hatırlatması → kayıt modalı (aşağıdaki genel yol).
    2.3.8: bekleyen özeti → kullanıcının onay yetkisi olan projelerinin bekleyen listesi (yönetici ya da tüm projelerinde
    onay yetkisi olan kullanıcı: proje süzgeci yok)."""
    olay=str(row.get('olay') or '')
    if olay.startswith('talep:'):  # 2.5.0 (B): düzeltme talebi → /talepler (yöneticiye Açık, açana Benim sekmesi)
        from . import talep_web; return talep_web.bildirim_hedefi(olay)
    # 2.5.0 (D): özet satırları (günlük, 2 saatlik, gün sonu) → Bekleyen onaylar, en eski bant seçili; eski proje özetleri → o proje.
    if olay.startswith(('bekleyen-ozet:','gun-sonu:','gunluk:')):
        return url_for('bekleyen.sayfa',bant='en_eski')
    if olay.startswith(('hatirlatma-ozet:','hatirlatma-saat-ozet:')):
        return url_for('bekleyen.sayfa',proje=row.get('proje'))
    if olay.startswith('sistem:'):  # 2.4.0: Sistem durumu uyarısı → ana sayfadaki kart
        return url_for('ana',_anchor='sistem-durumu')
    if olay.startswith('hatirlatma-saat-ozet:'):
        return url_for('kayitlar',proje=row.get('proje'),durum='bekleyen',donem='hepsi')
    if row.get('ozet') or olay.startswith('hatirlatma-ozet:'):  # 2.5.4 (K2): bekleyen listesi tüm tarihlerden (varsayılan ay değil)
        return url_for('kayitlar',proje=row.get('proje'),durum='bekleyen',bekleme=_hatirlatma_gun(),donem='hepsi')
    args=dict(proje=row.get('proje'),durum='hepsi',ac=row.get('kayit_id'))
    if row.get('yorum_id'): args['yorum']=row['yorum_id']
    return url_for('kayitlar',**args)

@app.route('/bildirim.json')
@giris_gerekli
def bildirim_json():
    from . import bildirim_gecmisi
    from . import bekleyen as _bekleyen  # 2.5.0 (D): zildeki tek sabit satır (onaylandıkça yenilenir)
    # Önce hesaplanır: bekleyen kalmadıysa eskiyen günlük / 2 saatlik özet satırı okundu sayılır, liste ve rozet ondan sonra okunur.
    bk=_bekleyen.zil_satiri(baglanti(),g.yk,_allowed(),_su_an(),ad=g.k['kullanici_adi'],ek=_kapsam_kayit_sql())
    data=bildirim_gecmisi.liste(baglanti(),g.k['kullanici_adi'],_allowed(),{'durum':'okunmamis'},20,gizli=_gizli_kayit_sql('k'),sistem=yetki.teknik_mi(g.yk))
    counts,stamp=_scoped_counts()
    alerts=[]
    for row in data['bildirimler']:
        item=dict(row);item['bildirim_id']='m:'+str(row['id']) if row['key'].startswith('mesaj:') else str(row['id']);item['id']=row['kayit_id']
        item['kayit_id']=row['kayit_id'];item['personel']=row.get('personel') or '';item['kategori']=row.get('kategori') or ''
        item['url']=_bildirim_hedef(row);item['etiket']=BILDIRIM_TUR_ADLARI.get(row.get('tur'),row.get('tur') or 'Bildirim');item['ozet']=bool(row.get('ozet'))
        alerts.append(item)
    from . import talep_web  # 2.5.0 (B): başlıktaki talep rozeti (süperadmin / sahip)
    return jsonify(bildirimler=alerts,okunmamis=data['counts']['okunmamis'],sayac=counts,degisiklik=stamp,kuyruk_bekleyen=0,
                   bekleyen=bk,talep_acik=talep_web.json_sayaci())

@app.route('/bildirimler')
@giris_gerekli
def bildirim_sayfasi():
    from . import bildirim_gecmisi
    filters=request.args.to_dict()
    if filters.get('okundu') in ('0','1'):filters['durum']='okunmamis' if filters['okundu']=='0' else 'okundu'
    elif filters.get('okundu'):abort(400)
    if filters.get('tur')=='kayit':filters['tur']='kanit'
    if 'sayfa' in filters and 's' not in filters:filters['s']=filters['sayfa']
    try:data=bildirim_gecmisi.liste(baglanti(),g.k['kullanici_adi'],_allowed(),filters,gizli=_gizli_kayit_sql('k'),sistem=yetki.teknik_mi(g.yk))
    except PermissionError:abort(403)
    except ValueError as error:
        # Ters tarih aralığı gibi girdi hataları: tam sayfa 400 yerine formun içinde uyarı; seçimler korunur.
        kept={key:str(filters.get(key,''))[:40] for key in ('tur','proje','tarih1','tarih2')}
        kept['okundu']=filters.get('okundu','') if filters.get('okundu') in ('0','1') else ''
        return render_template('bildirimler.html',bildirimler=[],toplam=0,sayfa=1,sayfa_sayisi=1,counts={},turler=[],filters=kept,uyari=str(error),sistem_turu=yetki.teknik_mi(g.yk))
    data['filters']['okundu']='0' if data['filters']['durum']=='okunmamis' else '1' if data['filters']['durum']=='okundu' else ''
    for row in data['bildirimler']:row['url']=_bildirim_hedef(row)
    return render_template('bildirimler.html',tur_adlari=BILDIRIM_TUR_ADLARI,sistem_turu=yetki.teknik_mi(g.yk),**data)

@app.route('/bildirimler/okundu',methods=['POST'])
@giris_gerekli
def bildirim_okundu():
    from . import bildirim_gecmisi
    payload=request.get_json(silent=True) if request.is_json else None
    payload=payload or {}
    all_visible=payload.get('hepsi') in (True,1,'1') or request.form.get('hepsi')=='1'
    ids=payload.get('ids') if request.is_json else request.form.getlist('ids')
    if not ids and request.form.get('id'):ids=[request.form['id']]
    if ids is None:ids=[]
    if not isinstance(ids,list) or (not all_visible and not ids):abort(400)
    try:changed=bildirim_gecmisi.okundu(baglanti(),g.k['kullanici_adi'],_allowed(),ids,all_visible)
    except ValueError:abort(400)
    return jsonify(ok=True,degisen=changed)


@app.route('/kayit/<int:kid>/yorum',methods=['POST'])
@giris_gerekli
def kayit_yorum(kid):
    from . import discussion
    c=baglanti();_kayit_al(kid,'kt')
    try:
        cid=discussion.add(c,kid,g.k['kullanici_adi'],request.form.get('yorum',''),request.form.get('alici',''),request.form.get('yanit_id') or None)
    except PermissionError:abort(403)
    except ValueError as e:return jsonify(ok=False,hata=str(e)),400
    return jsonify(ok=True,yorum_id=cid,damga=_degisiklik_damgasi())

@app.route('/arsiv',methods=['GET','POST'])
@sahip_gerekli
def arsiv():
    c=baglanti()
    if request.method=='POST':
        if request.form.get('islem')=='tara':
            report=gorsel.arsiv_tara(AYAR,c,COZUCU); flash(_arsiv_rapor_metni(report),'hata' if report.get('hata') else 'message')
        elif request.form.get('islem')=='esle':
            try: aid=_kimlik(request.form.get('arsiv_id',0)); kid=_kimlik(request.form.get('kayit_id',0))
            except ValueError: abort(400)
            with db.transaction(c):
                a=c.execute('SELECT * FROM arsiv_dosyalar WHERE id=?',(aid,)).fetchone(); r=c.execute('SELECT * FROM kayitlar WHERE id=?',(kid,)).fetchone()
                if not r: flash('Kayıt bulunamadı: #%d numaralı kayıt yok. Kayıt numarasını Kayıtlar sayfasından kontrol edin.' % kid,'hata'); return redirect(url_for('arsiv'))
                if not kayit_izin(r,'duzenle'): flash('#%d numaralı kayıt %s projesinde; bu projede düzenleme yetkiniz yok.' % (kid,r['proje']),'hata'); return redirect(url_for('arsiv'))
                # 2.5.1 (G): başkası kaydı şu an inceliyorsa görsel bağı değiştirilmez (kilit kalkınca yeniden deneyin)
                from . import kilit as _kilit
                kl=_kilit.baskasinin(c,kid,g.k['kullanici_adi'])
                if kl: flash('#%d: %s' % (kid,_kilit.mesaj(kl)),'hata'); return redirect(url_for('arsiv'))
                if not a: flash('Arşiv dosyası bulunamadı; arşivi yeniden tarayın.','hata'); return redirect(url_for('arsiv'))
                path=Path(a['yol']).resolve(); root=Path(AYAR['ARSIV_KLASOR']).resolve()
                if not path.is_relative_to(root) or not path.is_file(): flash('Arşiv dosyası diskte yok ya da arşiv klasörünün dışında; arşivi yeniden tarayın.','hata'); return redirect(url_for('arsiv'))
                column='gorsel2_dosya' if request.form.get('ikinci')=='1' else 'gorsel_dosya'
                if r[column] and request.form.get('degistir')!='1':
                    flash('#%d numaralı kayıtta zaten bir görsel bağı var (%s). Değiştirmek istiyorsanız "Varsa mevcut görsel bağını değiştir" kutusunu işaretleyip tekrar "Kayıtla ilişkilendir" deyin.' % (kid,Path(str(r[column])).name),'hata'); return redirect(url_for('arsiv'))
                c.execute(f'UPDATE kayitlar SET {column}=?,surum=surum+1,guncelleme=? WHERE id=?',(str(path),simdi(),kid))
                c.execute('UPDATE arsiv_dosyalar SET kayit_id=?,guncelleme=? WHERE id=?',(kid,simdi(),aid))
                db.denetim_yaz(c,g.k['kullanici_adi'],'arsiv_esle',r['proje'],r['anahtar'],r[column],a['ad'],ip()); db.degisti(c)
            flash('Görsel kayıtla ilişkilendirildi.')
        return redirect(url_for('arsiv'))
    try: page=max(1,min(1000000,int(request.args.get('s',1))))
    except ValueError: page=1
    q=request.args.get('q','')[:100]; state=request.args.get('durum','eslesmeyen')
    where='ad LIKE ?'+(' AND kayit_id IS NULL' if state=='eslesmeyen' else '')
    total=c.execute(f'SELECT COUNT(*) FROM arsiv_dosyalar WHERE {where}',('%'+q+'%',)).fetchone()[0]
    # 2.6.0-S4 (S4-14): sıra belirli ve sayfada yazılı: dosya adına göre (Telegram dosya adları tarih/saat taşır), eşitlikte tarama sırası.
    rows=c.execute(f'SELECT * FROM arsiv_dosyalar WHERE {where} ORDER BY ad COLLATE NOCASE, id LIMIT 48 OFFSET ?',('%'+q+'%',(page-1)*48))
    return render_template('arsiv.html',dosyalar=[dict(r) for r in rows],toplam=total,sayfa=page,sayfa_sayisi=max(1,(total+47)//48),q=q,durum=state)

def _arsiv_rapor_metni(report):
    """Tarama sonucunu ham JSON yerine okunur Türkçe cümleye çevirir."""
    r=report or {}
    if r.get('hata'):return 'Arşiv taranamadı: '+str(r['hata'])+'.'
    parts=['%d dosya tarandı' % (r.get('tarandi') or 0),'%d dosya indekslendi' % (r.get('indekslendi') or 0),'%d görsel kayıtla eşleşti' % (r.get('eslesti') or 0)]
    if r.get('eslesmeyen'):parts.append('%d görsel eşleşmedi' % r['eslesmeyen'])
    if r.get('belirsiz'):parts.append('%d görsel belirsiz kaldı' % r['belirsiz'])
    return 'Arşiv tarandı: '+', '.join(parts)+'.'

@app.route('/arsiv/gorsel/<int:aid>')
@sahip_gerekli
def arsiv_gorsel(aid):
    r=baglanti().execute('SELECT yol FROM arsiv_dosyalar WHERE id=?',(aid,)).fetchone()
    if not r: abort(404)
    path=Path(r['yol']).resolve(); root=Path(AYAR['ARSIV_KLASOR']).resolve()
    if not path.is_relative_to(root) or not path.is_file(): abort(404)
    if request.args.get('kucuk')=='1':
        thumb=COZUCU.kucuk({'anahtar':'archive:'+str(aid)},str(path))
        if not thumb:abort(404)
        # Budama küçük resmi sildiyse bir kez yeniden üret; o da yoksa orijinal arşiv dosyası (az önce is_file ile doğrulandı).
        return _dosya_gonder(thumb,lambda:COZUCU.kucuk({'anahtar':'archive:'+str(aid)},str(path)),lambda:send_file(str(path),conditional=True),conditional=True)
    return send_file(path,conditional=True)

def _cikti_secimi(args):
    """Çıktı formunun gönderilen değerleri; hata/uyarı halinde form aynı değerlerle yeniden gösterilir."""
    if args is None:
        # 2.6.0-S2 (devir): Kayıtlar ve Rapor gibi "Bu ay" ile açılır (2.5.4 isteği: kayıt kontrol alanlarında varsayılan bu ay);
        # eskiden son 30 gün. Takvim Kayıtlar'la aynı (_istanbul_bugun).
        bas,son=kayit_donem_araligi('bu_ay')
        return dict(proje=[],tarih1=bas.isoformat(),tarih2=son.isoformat(),durum='hepsi',kategori='',q='',ekleyen='',tarihsiz=False,tarih_alani='eklenme',donem='bu_ay')
    return dict(proje=[str(x).strip().upper() for x in args.getlist('proje') if str(x).strip()],tarih1=args.get('tarih1','').strip()[:10],tarih2=args.get('tarih2','').strip()[:10],
                durum=args.get('durum','hepsi'),kategori=args.get('kategori','').strip()[:120],q=args.get('q','').strip()[:200],ekleyen=args.get('ekleyen','').strip()[:100],tarihsiz=args.get('tarihsiz')=='1',tarih_alani=_tarih_alani(args))

def _cikti_tarih_hatasi(args):
    if args.get('tarihsiz')=='1':
        return 'Tarihsiz kayıt seçeneği tarih aralığıyla birlikte kullanılamaz.' if (args.get('tarih1') or args.get('tarih2')) else None
    t1,t2=args.get('tarih1','').strip(),args.get('tarih2','').strip()
    for v in (t1,t2):
        if v:
            try:datetime.strptime(v,'%Y-%m-%d')
            except ValueError:return 'Tarih biçimi geçersiz; takvimden seçin.'
    if t1 and t2 and t1>t2:return 'Başlangıç tarihi bitiş tarihinden sonra olamaz.'
    return None

# Tek istekte yazılacak en çok kayıt; aşılırsa tarih aralığı/filtre daraltma istenir (bellek ve iş parçacığı koruması).
# Varsayılan 30.000 (eskiden 100.000: tek istek ~22 s bir iş parçacığını tutup süreci +200 MB büyütüyordu); .env CIKTI_SATIR_SINIRI ile değişir.
try:CIKTI_SATIR_SINIRI=max(1000,int(os.getenv('CIKTI_SATIR_SINIRI','30000')))
except ValueError:CIKTI_SATIR_SINIRI=30000

def _cikti_sinir_mesaji(adet):
    return ('Seçime %s kayıt uyuyor; tek dosyada en çok %s kayıt yazılabilir. Tarih aralığını daraltın ya da proje/durum '
            'filtresiyle birkaç parça hâlinde indirin.') % (format(adet,',').replace(',','.'),format(CIKTI_SATIR_SINIRI,',').replace(',','.'))

def _cikti_sayfasi(secim=None,hata=None,status=200):
    cats=_kategori_secenekleri(_allowed());izinli=yetki.izinli_projeler(g.yk,projeler());kt_yok=_kt_yok(izinli)
    yalniz_onayli=bool(izinli) and _onaysiz_modu()=='gizle' and len(kt_yok)==len(izinli)
    return render_template('disa_aktar.html',izinli=izinli,kategoriler=cats,f=_cikti_secimi(secim),hata=hata,yalniz_onayli=yalniz_onayli,gizli_onaysiz=_onaysiz_modu()=='gizle' and bool(kt_yok)),status

@app.route('/disa-aktar')
@giris_gerekli
def disa_aktar_sayfasi():
    # 2.3.1: başka sayfadan (ör. ekleyen profili "Bu görünümü Excel'e aktar") gelen koşullar formu önceden doldurur.
    on_dolu=any(request.args.get(k) for k in ('ekleyen','tarih1','tarih2','proje','durum','kategori','q','tarihsiz','tarih_alani'))
    return _cikti_sayfasi(request.args if on_dolu else None)

def _yorum_ozetleri(ids):
    """Kayıt başına yorum sayısı ve son yorum (çıktı için)."""
    out={}
    if not ids:return out
    c=baglanti()
    for i in range(0,len(ids),900):
        parca=ids[i:i+900];yer=','.join('?'*len(parca))
        for r in c.execute(f'SELECT kayit_id,COUNT(*) adet,MAX(id) son FROM yorumlar WHERE kayit_id IN ({yer}) GROUP BY kayit_id',parca):
            out[r['kayit_id']]={'adet':r['adet'],'son':r['son']}
    if out:
        sonlar=[v['son'] for v in out.values()]
        for i in range(0,len(sonlar),900):
            parca=sonlar[i:i+900];yer=','.join('?'*len(parca))
            for r in c.execute(f'SELECT id,kayit_id,kullanici,zaman,metin FROM yorumlar WHERE id IN ({yer})',parca):
                out[r['kayit_id']]['metin']=f"{r['kullanici']} ({r['zaman']}): {r['metin']}"
    return out

GIRIS_TIPI_ADLARI={'resim':'Görsel','lead':'Lead ID','metin':'Metin','link':'Bağlantı','panel':'Panel (bağlantı)'}
GIRIS_TIPI_ADLARI['gyazo']='Telegram (Gyazo bağlantısı)'  # 2.6.0-Q
KAYNAK_ADLARI={'telegram':'Telegram','excel':'Eski Excel','legacy_excel':'Eski Excel','panel':'Panel'}

def _cikti_degeri(r,name,yorumlar):
    """Çıktı hücresi: türetilmiş alanlar okunur metin, diğerleri olduğu gibi."""
    if name=='soru_ozet':return '\n'.join(x['label']+': '+str(x['value']) for x in _question_answers(r))
    if name=='durum_metni':return 'Silindi' if r['silindi'] else 'Reddedildi' if r['red'] else ('Onaylı' if r['kt'] else 'Bekliyor')  # 2.6.3
    if name=='tl_onay':return 'Silindi' if r['silindi'] else 'Reddedildi' if r['red'] else ('Onaylı' if r['kt'] else 'YOK')
    if name=='giris_tipi_metni':return giris_tipi_metni(r)
    if name=='kaynak_metni':return KAYNAK_ADLARI.get(r['kaynak'] or '',r['kaynak'] or '')
    if name=='gorsel_dosya_adi':return os.path.basename(str(r['gorsel_dosya'])) if r['gorsel_dosya'] else ''
    if name=='yorum_sayisi':return (yorumlar.get(r['id']) or {}).get('adet',0)
    if name=='son_yorum':return (yorumlar.get(r['id']) or {}).get('metin','')
    if name=='panel_link':return request.url_root.rstrip('/')+'/kayitlar?durum=hepsi&ac='+str(r['id'])
    if name=='kategori_basligi':
        from . import kategori_baslik as _kb
        b=_kb.kategori_basligi(r['kategori'],r['kategori_code'] if 'kategori_code' in r.keys() else None)
        return b  # kategorisiz kayıt '(boş)': paneldeki süzgeç adıyla aynı, Excel'de süzülebilir
    v=r[name]
    return v if v is not None else ''


CIKTI_ZAMAN_SUTUNLARI=('tarih','kt_zaman','red_zaman','silme_zamani')
CIKTI_DURUM_ADLARI={'hepsi':'Hepsi','onayli':'Onaylı','bekleyen':'Onay bekleyen','reddedilen':'Reddedilen','silinen':'Silinen'}

def _excel_zamani(v):
    """'YYYY-AA-GG SS:DD:SS' → datetime, 'YYYY-AA-GG' → date (Excel'de gerçek tarih); boş ya da okunamayan değer olduğu gibi."""
    if not isinstance(v,str) or not v.strip(): return v
    t=v.strip()
    try:
        if len(t)==10: return datetime.strptime(t,'%Y-%m-%d').date()
        z=datetime.fromisoformat(t)
        return (z.astimezone().replace(tzinfo=None) if z.tzinfo else z).replace(microsecond=0)
    except ValueError: return v

def cikti_dosya_adi(f,onaysiz=0):
    """kanit-kayitlari[-PROJE+PROJE]-<durum>[-<başlangıç>_<bitiş> | -onay-<…> | -tarihsiz][-ONAYSIZ-N].xlsx (yalnız ASCII)."""
    parca=['kanit-kayitlari']
    pr=list(f.get('proje') or [])
    if pr: parca.append('+'.join(pr[:4])+('+%d-proje' % (len(pr)-4) if len(pr)>4 else ''))
    parca.append(f.get('durum') or 'hepsi')
    if f.get('tarihsiz'): parca.append('tarihsiz')
    elif f.get('tarih1') or f.get('tarih2'):
        parca.append(('onay-' if f.get('tarih_alani')=='onay' else '')+(f.get('tarih1') or 'baslangic')+'_'+(f.get('tarih2') or 'bugun'))
    if onaysiz: parca.append('ONAYSIZ-%d' % onaysiz)
    return re.sub(r'[^A-Za-z0-9_.+-]','',('-'.join(parca)))+'.xlsx'

def _arama_bilgi_satiri(f,satirlar):
    """2.6.0-P: Bilgi sayfasındaki 'Arama' satırı arama modunu söyler: "115 (personel kodu, tam eşleşme)" ya da
    "115 (tüm alanlarda)" (geniş arama ya da eşleşen personeli olmayan rakam). Harfli aramada değer aynen kalır."""
    q=f.get('q') or ''; modu=f.get('arama_modu') or ''
    ek=' (personel kodu, tam eşleşme)' if modu=='personel' else (' (tüm alanlarda)' if modu=='genis' or (modu=='parca' and _Q_PERSONEL_RX.match(q)) else '')
    if not ek: return
    for i,(etiket,deger) in enumerate(satirlar):
        if etiket=='Arama': satirlar[i]=(etiket,str(deger)+ek)

def _cikti_bilgi_satirlari(f,adet,olusturma):
    """Excel "Bilgi" sayfası: hangi süzgeçlerle, kim tarafından, ne zaman, kaç kayıt."""
    tarih_adi='Onay zamanı' if f.get('tarih_alani')=='onay' else 'Eklenme tarihi'
    if f.get('tarihsiz'): aralik='Yalnız tarihsiz kayıtlar'
    elif f.get('tarih1') or f.get('tarih2'):
        def tr(x): return datetime.strptime(x,'%Y-%m-%d').strftime('%d.%m.%Y') if x else '…'
        aralik='%s – %s' % (tr(f.get('tarih1')),tr(f.get('tarih2')))
        if f.get('donem_adi') and f['donem_adi']!=KAYIT_DONEM_ADLARI['ozel']: aralik=f['donem_adi']+': '+aralik  # 2.5.4 (K2): "Bu ay: 01.11.2026 – 15.11.2026"
    else: aralik='Tüm tarihler'
    satirlar=[('Rapor','Kanıt kayıtları (Excel çıktısı)'),
              ('Proje',', '.join(f.get('proje') or []) or 'Tüm yetkili projeler (%s)' % ', '.join(x for x in (f.get('proje_etkin') or []) if x not in (f.get('bekleyen_disi') or []))),
              ('Durum',CIKTI_DURUM_ADLARI.get(f.get('durum'),f.get('durum') or '')),
              ('Tarih ölçütü',tarih_adi),('Tarih aralığı',aralik),
              ('Kategori',personel_ozeti.kategori_adi(f.get('kategori')) or 'Tüm kategoriler')]
    if f.get('giris'): satirlar.append(('Giriş tipi',giris_adi(f['giris'])))  # 2.6.2
    for ad,etiket in (('kategori_yazim','Kategori (kayıttaki yazım)'),('q','Arama'),('ekleyen','Ekleyen'),('personel','Personel'),('ekleyen_ad','Ekleyen (rapordan)'),('tip','Tip')):
        if f.get(ad): satirlar.append((etiket,'(boş)' if f[ad]==personel_ozeti.BOS_DEGER else f[ad]))
    _arama_bilgi_satiri(f,satirlar)  # 2.6.0-P
    if f.get('bekleme'): satirlar.append(('Bekleme süresi','En az %d gün' % f['bekleme']))
    if f.get('bant'):
        from . import bekleyen as _bekleyen
        satirlar.append(('Bekleme süresi',dict(_bekleyen.SUZGEC_BANTLARI).get(f['bant'],f['bant'])))
    if f.get('silinmemis'): satirlar.append(('Silinenler','Hariç'))
    notlar=[]
    if f.get('bekleyen_disi'): notlar.append('Onay bekleyenler yalnız onay yetkiniz olan projelerden alındı (%s hariç).' % ', '.join(f['bekleyen_disi']))
    if f.get('tarih_alani')=='onay' and (f.get('tarih1') or f.get('tarih2')): notlar.append('Onay zamanına göre süzüldüğü için yalnız onaylı kayıtlar var.')
    if f.get('gizli_onaysiz'): notlar.append('Onay yetkiniz olmayan projelerde onay bekleyen kayıtlar dosyaya girmez.')
    satirlar += [('Kayıt sayısı',adet),('Oluşturan',g.k['kullanici_adi']),('Oluşturma zamanı',olusturma.strftime('%d.%m.%Y %H:%M')),
                 ('Not',' '.join(notlar) or 'Tarih, Onay zamanı, Red zamanı ve Silme zamanı sütunları Excel tarih biçimindedir.')]
    return satirlar

@app.route('/disa-aktar.xlsx')
@giris_gerekli
def disa_aktar_xlsx():
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    sayim=request.args.get('sayim')=='1'
    hata=_cikti_tarih_hatasi(request.args)
    if hata:
        # Ters tarih aralığı: tam sayfa 400 yerine form aynı değerlerle ve satır içi uyarıyla döner (XHR'a JSON).
        if sayim or _json_bekleniyor():return jsonify(ok=False,hata=hata,kod=400),400
        return _cikti_sayfasi(request.args,hata=hata,status=400)
    a=request.args.to_dict(flat=False); a.setdefault('durum',['hepsi'])
    # 2.4.0: "Onay bekleyen"in onay projeleriyle sınırlanması yalnız Kayıtlar'daki "Excel (bu görünüm)" bağlantısında (kapsam=kayitlar)
    # uygulanır; Çıktı sayfası eskisi gibi görüntüleyebildiğiniz tüm projelerin bekleyenlerini verir.
    kapsam_kayitlar=a.pop('kapsam',[''])[0]=='kayitlar'
    # 2.5.4 (K2): "Excel (bu görünüm)" listeyle aynı dönemi uygular (dönem yoksa bu ay); Çıktı sayfası eskisi gibi (dönem kuralı yok).
    a=MultiDict(a); donem=_kayit_donemi(a) if kapsam_kayitlar else None
    izinli_x=yetki.izinli_projeler(g.yk,projeler())
    w,p,f=_filtre_sql(a,izinli_x,bekleyen_kapsam=kapsam_kayitlar)
    if donem:
        w,p,f=_donem_sekmeye_uygula(a,izinli_x,donem,w,p,f,kapsam_kayitlar); f['donem_adi']=donem['ad']
        if donem['onay_etkisiz']: f['tarih_alani']='eklenme'  # dosya adı ve Bilgi sayfası gerçekte uygulanan ölçütü yazsın
    th=_tanimsiz_proje_dosya_hatasi()  # 2.6.0-S5: tanımsız proje bütün projelerin dosyasına dönüşmesin
    if th:
        if sayim or _json_bekleniyor():return jsonify(ok=False,hata=th,kod=400),400
        abort(400,description=th)
    if sayim:
        # Çıktı formu indirmeden önce sayımı sorar; 0 kayıtta boş dosya yerine sayfada uyarı gösterir.
        # Yalnız sayım istendiğinden satırlar çekilmez (eşzamanlı kullanıcılarda hız).
        adet=baglanti().execute(f'SELECT COUNT(*) FROM kayitlar WHERE {w}',p).fetchone()[0]
        if adet>CIKTI_SATIR_SINIRI:return jsonify(ok=False,adet=adet,hata=_cikti_sinir_mesaji(adet),kod=400),400
        return jsonify(ok=True,adet=adet,mesaj=('Seçime uyan kayıt yok; dosya indirilmedi. Tarih aralığını veya diğer koşulları genişletin.' if not adet else '%d kayıt dosyaya yazılıyor.' % adet))
    adet=baglanti().execute(f'SELECT COUNT(*) FROM kayitlar WHERE {w}',p).fetchone()[0]
    if adet>CIKTI_SATIR_SINIRI:
        hata=_cikti_sinir_mesaji(adet)
        if _json_bekleniyor():return jsonify(ok=False,hata=hata,kod=400,adet=adet),400
        return _cikti_sayfasi(request.args,hata=hata,status=400)
    rows=baglanti().execute(f'SELECT * FROM kayitlar WHERE {w} ORDER BY proje,tarih,id',p).fetchall()
    olusturma=datetime.now()
    # write_only: hücreler belleğe değil doğrudan akışa yazılır (100 bin satıra kadar bellek dostu); sütun genişliği önce hesaplanır.
    from openpyxl.cell import WriteOnlyCell
    from openpyxl.utils import get_column_letter
    wb=openpyxl.Workbook(write_only=True)
    # 2.4.0: ilk sayfa "Bilgi" (uygulanan süzgeçler, oluşturan, zaman, kayıt sayısı); dosya "Kayıtlar" sayfasında açılır.
    bilgi=wb.create_sheet('Bilgi'); ws=wb.create_sheet('Kayıtlar'); wb.active=1
    bilgi.column_dimensions['A'].width=22; bilgi.column_dimensions['B'].width=70  # write_only: genişlik ilk satırdan önce verilmeli
    # Girilen her alan çıktıda: eski Excel düzeni + panelde eklenen bilgiler (durum, onay, ekleyen, yorum, bağlantı).
    # 2.3.1: eski sayısal 'KT' (0/1) sütunu 'Takım lideri onayı' (Onaylı / YOK) oldu; sütun sayısı değişmedi.
    # 2.6.3: 'Onay zamanı'ndan sonra 'Reddeden', 'Red zamanı', 'Red nedeni' (30 → 33 sütun).
    columns=[('Kayıt ID','id'),('Proje','proje'),('Kategori','kategori'),('Personel','personel'),('Üye ID','uye_id'),('Ana üye ID','ana_uye_id'),('Sessiz / Telesekreter','tip'),('Lead ID','lead_id'),('Tarih','tarih'),('Durum','durum_metni'),('Takım lideri onayı','tl_onay'),('Onaylayan','kt_kim'),('Onay zamanı','kt_zaman'),('Reddeden','red_kim'),('Red zamanı','red_zaman'),('Red nedeni','red_neden'),('Ekleyen','ekleyen_ad'),('Ekleyen Telegram ID','ekleyen_id'),('Giriş tipi','giris_tipi_metni'),('Kaynak','kaynak_metni'),('Görsel bağlantısı','link'),('2. görsel bağlantısı','gorsel2'),('Görsel dosyası','gorsel_dosya_adi'),('Açıklama','aciklama'),('Ek not','ek_not'),('Ek sorular','soru_ozet'),('Yorum sayısı','yorum_sayisi'),('Son yorum','son_yorum'),('Silen','silen'),('Silme zamanı','silme_zamani'),('Eski Excel satırı','excel_satir'),('Panel bağlantısı','panel_link'),
             ('Kategori başlığı','kategori_basligi')]  # 2.5.1 (H): yeni sütun yalnız SONA eklenir; mevcut sütunların adı/sırası değişmez
    yorumlar=_yorum_ozetleri([r['id'] for r in rows])
    def satir(r):
        vals=[]
        for _,name in columns:
            v=_cikti_degeri(r,name,yorumlar)
            if name in CIKTI_ZAMAN_SUTUNLARI: v=_excel_zamani(v)  # 2.4.0: gerçek Excel tarih/saat hücresi (okunamazsa metin kalır)
            if isinstance(v,str): v=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',v)
            if isinstance(v,str) and v.startswith(('=','+','-','@','\t','\r')): v="'"+v
            vals.append(v)
        return vals
    def hucreler(r):
        out=[]
        for v in satir(r):
            if isinstance(v,(datetime,date)):
                cell=WriteOnlyCell(ws,value=v);cell.number_format='dd.mm.yyyy hh:mm' if isinstance(v,datetime) else 'dd.mm.yyyy';out.append(cell)
            else: out.append(v)
        return out
    # Sütun genişlikleri ilk satır yazılmadan önce verilmeli (write_only); içerik uzunluğu bir ön geçişle ölçülür.
    genislik=[len(a) for a,_ in columns]
    ozet={}
    for r in rows:
        for i,v in enumerate(satir(r)):
            n=16 if isinstance(v,(datetime,date)) else len(str(v if v is not None else ''))
            if n>genislik[i]:genislik[i]=n
        proje_ozet=ozet.setdefault(r['proje'],[0,0,0,0,0]);proje_ozet[0]+=1;proje_ozet[1 if r['kt'] else 2]+=1
        if not r['kt'] and r['silindi']:proje_ozet[3]+=1  # silinmiş onaysız: 'Takım lideri onayı YOK' toplamına ve dosya adına girmez
        elif r['red'] and not r['silindi']:proje_ozet[4]+=1  # 2.6.3: reddedilen de YOK toplamına ve dosya adına girmez (ayrı satır)
    for i,n in enumerate(genislik,1):ws.column_dimensions[get_column_letter(i)].width=min(45,max(12,n+2))
    ws.freeze_panes='A2'
    baslik=[]
    for a,_ in columns:
        cell=WriteOnlyCell(ws,value=a);cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='1F2937');baslik.append(cell)
    ws.append(baslik)
    for r in rows:ws.append(hucreler(r))
    ws.auto_filter.ref='A1:'+get_column_letter(len(columns))+str(len(rows)+1)
    summary=wb.create_sheet('Proje özeti');summary.append(['Proje','Kayıt','KT onaylı','KT bekleyen'])
    for project in sorted(ozet):
        summary.append([project,ozet[project][0],ozet[project][1],ozet[project][2]-ozet[project][4]])  # 2.6.3: reddedilen bekleyen sayılmaz (panelle aynı)
    onaysiz=sum(v[2]-v[3]-v[4] for v in ozet.values())
    summary.append([])
    summary.append(['Reddedilen (raporlamada kullanılmaz)',sum(v[4] for v in ozet.values())])  # 2.6.3: ayrı satır; YOK toplamına girmez
    summary.append(['Takım lideri onayı YOK (raporlamada kullanılmaz)',onaysiz])  # son satır kalır (eski okuyucular)
    for satir_ in _cikti_bilgi_satirlari(f,len(rows),olusturma):
        bilgi.append([personel_ozeti.guvenli_hucre(v) for v in satir_])
    stream=io.BytesIO(); wb.save(stream); stream.seek(0)
    db.denetim_yaz(baglanti(),g.k['kullanici_adi'],'disa_aktar',yeni=str(len(rows)),ip=ip())
    # 2.3.1 'uyar': kt yetkisi olmayan kullanıcının dosyasında onaysız satır varsa dosya adı bunu söyler.
    # 2.4.0: dosya adı süzgeçlerden kurulur (ör. kanit-kayitlari-OF-onayli-2026-11-17_2026-11-23.xlsx).
    onaysiz_ktsiz=sum(ozet[p][2]-ozet[p][3]-ozet[p][4] for p in _kt_yok(sorted(ozet)))
    ad=cikti_dosya_adi(f,onaysiz_ktsiz)
    return send_file(stream,as_attachment=True,download_name=ad,mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')


@app.route('/bot/kullanici/<tg_id>')
@sahip_gerekli
def bot_kullanici_detay(tg_id):
    c=baglanti()
    try: data=bot_yonetim.kullanici_durum(c,tg_id)
    except ValueError: abort(404)
    # 2.6.0-S4 (S4-08): "Yeni kayıt sayacı" yalnız botla gönderilen kanıtları sayar; paneldeki (silinmemiş) kanıt sayısı yanında
    # gösterilir ki iki sayının farkı anlaşılsın.
    data['panel_kanit']=c.execute('SELECT COUNT(*) FROM kayitlar WHERE ekleyen_id=? AND silindi=0',(data['id'],)).fetchone()[0]
    return render_template('bot_kullanici.html',u=data)

def _check_folder():
    identifier=session.get('excel_check_id','')
    if not re.fullmatch('[a-f0-9]{32}',identifier): return None
    folder=Path(AYAR['BOT_KLASOR'])/'checks'/identifier
    metadata=folder/'owner.json'
    if not metadata.exists(): return None
    if json.loads(metadata.read_text()).get('user')!=g.k['kullanici_adi']: abort(403)
    return folder

def _source_path(folder):
    if not folder:return None
    info=folder/'source.json'
    if info.exists():
        name=json.loads(info.read_text()).get('file','')
        if name not in ('source.xlsx','source.csv','source.tsv','source.txt','source.ods'):abort(400)
        return folder/name
    return folder/'source.xlsx' if (folder/'source.xlsx').exists() else None

def _parse_options(form, previous=None):
    options=dict(previous or {})
    for key in ('encoding','delimiter','text_mode','header_row','sheet'):
        if key in form:options[key]=form.get(key)
    return options

@app.route('/excel-kontrol',methods=['GET','POST'])
@giris_gerekli
def excel_kontrol():
    from . import excel_check,file_sources
    allowed=_allowed()
    if not allowed:abort(403)
    folder=_check_folder();workbook=None;report=None;options={};hata=None;hata_alan=None
    if folder and (folder/'source.json').exists():options=json.loads((folder/'source.json').read_text()).get('options',{})
    if request.method=='POST':
        try:
            operation=request.form.get('islem')
            if operation=='yukle':
                uploaded=request.files.get('excel')
                suffix=Path(uploaded.filename or '').suffix.lower() if uploaded else ''
                if not uploaded or suffix not in ('.xlsx','.ods','.csv','.tsv','.txt'):raise ValueError('XLSX, ODS, CSV, TSV veya TXT dosyası seçin.')
                parent=Path(AYAR['BOT_KLASOR'])/'checks';parent.mkdir(mode=0o700,parents=True,exist_ok=True)
                import shutil
                eski_kontrolleri_temizle()
                candidate=parent/uuid.uuid4().hex;candidate.mkdir(mode=0o700)
                path=candidate/('source'+suffix)
                try:
                    total=0
                    with path.open('wb') as target:
                        for chunk in iter(lambda:uploaded.stream.read(65536),b''):
                            total+=len(chunk)
                            if total>file_sources.MAX_UPLOAD_BYTES:raise ValueError('Dosya en çok 12 MB olabilir.')
                            target.write(chunk)
                    options={'text_mode':'ids','header_row':0} if suffix=='.txt' else {'header_row':1}
                    excel_check.validate_source(path,options);workbook=excel_check.inspect_source(path,options)
                    if workbook['sheets']:options['sheet']=workbook['sheets'][0]['name']
                    (candidate/'owner.json').write_text(json.dumps({'user':g.k['kullanici_adi'],'name':Path(uploaded.filename).name},ensure_ascii=False))
                    (candidate/'source.json').write_text(json.dumps({'file':path.name,'options':options},ensure_ascii=False))
                    folder=candidate;session['excel_check_id']=candidate.name
                except BaseException:
                    shutil.rmtree(candidate,ignore_errors=True);raise
            elif operation in ('incele','kontrol'):
                path=_source_path(folder)
                if not path or not path.exists():raise ValueError('Önce bir kontrol dosyası yükleyin.')
                options=_parse_options(request.form,options)
                workbook=excel_check.inspect_source(path,options)
                names=[sheet['name'] for sheet in workbook['sheets']]
                if names and (not options.get('sheet') or (operation=='incele' and options.get('sheet') not in names)):
                    options['sheet']=names[0]
                if operation=='kontrol':
                    options.update(columns={field:request.form.get('kolon_'+field,'') for field in excel_check.FIELDS},
                                   match_fields=request.form.getlist('alan'),project=request.form.get('project',''),kt=request.form.get('kt','hepsi'))
                    if workbook['format']=='id_list':
                        options.update(id_field=request.form.get('id_field') or (options['match_fields'][0] if options['match_fields'] else 'personel'))
                        options.update(match_fields=[options['id_field']],columns={})
                    report=excel_check.check_source(path,baglanti(),allowed,options,onayli_zorunlu=_kt_yok(allowed) if _onaysiz_modu()=='gizle' else None,ek_kosul=_kapsam_kayit_sql())
                    (folder/'result.json').write_text(json.dumps({'report':report,'options':options},ensure_ascii=False))
                    db.denetim_yaz(baglanti(),g.k['kullanici_adi'],'dosya_kontrol',yeni={'format':workbook['format'],'satir':report['total'],'alanlar':options['match_fields']},ip=ip(),hedef_turu='kontrol')
                else:
                    (folder/'result.json').unlink(missing_ok=True)
                (folder/'source.json').write_text(json.dumps({'file':path.name,'options':options},ensure_ascii=False))
            else:raise ValueError('Bilinmeyen işlem.')
        except (ValueError,OSError) as error:
            hata=str(error)
            hata_alan=getattr(error,'alan',None)  # 2.6.0-S2 (S2-07): 'eslestirme' → hata 3. bölümde gösterilir
    path=_source_path(folder)
    if workbook is None and path and path.exists():
        try:workbook=excel_check.inspect_source(path,options)
        except (ValueError,OSError) as error:hata=hata or str(error)
    if request.method=='GET' and folder and (folder/'result.json').exists():
        saved=json.loads((folder/'result.json').read_text());report=saved['report'];options=saved['options']
    report_page=1;report_pages=1;report_status=request.args.get('rapor_durum','')
    if report:
        rows=report['rows']
        if report_status:rows=[row for row in rows if row['status']==report_status]
        try:report_page=max(1,min(1000000,int(request.args.get('r_s','1'))))
        except ValueError:abort(400)
        report_pages=max(1,(len(rows)+99)//100)
        report_page=min(report_page,report_pages)
        report=dict(report,rows=[dict(row,ids=row['ids'][:20],display_remaining=max(0,len(row['ids'])-20)) for row in rows[(report_page-1)*100:report_page*100]])
    if workbook and path:workbook['extension']=path.suffix
    kontrol_zamani=excel_check.yerel_zaman_metni((report or {}).get('metadata',{}).get('checked_at','')) if report else ''
    return render_template('excel_check.html',workbook=workbook,report=report,options=options,hata=hata,izinli=allowed,upload_ready=bool(path),report_page=report_page,report_pages=report_pages,report_status=report_status,kontrol_zamani=kontrol_zamani,hata_alan=hata_alan)

def eski_kontrolleri_temizle(yas_sn=86400):
    """data/checks altındaki 24 saatten eski kontrol klasörlerini siler (yüklemede ve uygulama başlangıcında; hata yutar)."""
    silinen=0
    try:
        import shutil
        parent=Path(AYAR['BOT_KLASOR'])/'checks'
        if not parent.is_dir():return 0
        for old in parent.iterdir():
            try:
                if old.is_dir() and old.stat().st_mtime<time.time()-yas_sn:shutil.rmtree(old,ignore_errors=True);silinen+=1
            except OSError:continue
    except Exception:
        pass
    return silinen

def _safe_excel(value):
    text=re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f]','',str('' if value is None else value))
    return "'"+text if text.startswith(('=','+','-','@','\t','\r')) else text

@app.route('/excel-kontrol/sonuc.xlsx')
@giris_gerekli
def excel_kontrol_indir():
    folder=_check_folder()
    if not folder or not (folder/'result.json').exists():abort(404)
    saved=json.loads((folder/'result.json').read_text());report=saved['report'];options=saved['options']
    allowed=_allowed()
    if not allowed:abort(403)
    snapshot=set(report.get('metadata',{}).get('scope',{}).get('allowed_projects',[]))
    if snapshot and not snapshot.issubset(set(allowed)):abort(403)
    ids=list({int(kid) for row in report['rows'] for kid in row['ids']})
    for offset in range(0,len(ids),500):
        batch=ids[offset:offset+500]
        for record in baglanti().execute('SELECT proje FROM kayitlar WHERE id IN ('+','.join('?' for _ in batch)+')',batch):
            if record['proje'] not in allowed:abort(403)
    from openpyxl import Workbook
    from openpyxl.styles import Font,PatternFill
    wb=Workbook();ws=wb.active;ws.title='Eksik kanıtlar' if request.args.get('eksik')=='1' else 'Kontrol sonucu'
    fields=options.get('match_fields',[]);ws.append(['Kaynak satırı','Durum',*fields,'Kanıt kayıt IDleri','Açıklama'])
    for row in report['rows']:
        if request.args.get('eksik')=='1' and row['status']!='yok':continue
        ws.append([_safe_excel(row.get('source',row['row'])),row['status'],*[_safe_excel(row['values'].get(field,'')) for field in fields],', '.join(str(x) for x in row['ids']),_safe_excel(row.get('reason',''))])
    for cell in ws[1]:cell.font=Font(bold=True,color='FFFFFF');cell.fill=PatternFill('solid',fgColor='1F2937')
    ws.freeze_panes='A2';ws.auto_filter.ref=ws.dimensions
    for column in ws.columns:ws.column_dimensions[column[0].column_letter].width=min(50,max(15,max(len(str(cell.value or '')) for cell in column)+2))
    metadata=wb.create_sheet('Kontrol bilgisi');metadata.append(['Alan','Değer'])
    meta=report.get('metadata',{})
    from . import excel_check
    for key,value in [('Kontrol zamanı',excel_check.yerel_zaman_metni(meta.get('checked_at',''))),('Kapsam',meta.get('scope',{})),('Seçenekler',meta.get('options',options)),('Limitler',meta.get('limits',{})),('Kaynak adı',json.loads((folder/'owner.json').read_text()).get('name',''))]:
        metadata.append([key,_safe_excel(json.dumps(value,ensure_ascii=False) if isinstance(value,(dict,list)) else value)])
    metadata.column_dimensions['A'].width=25;metadata.column_dimensions['B'].width=90
    stream=io.BytesIO();wb.save(stream);stream.seek(0)
    return send_file(stream,as_attachment=True,download_name='eksik-kanitlar.xlsx' if request.args.get('eksik')=='1' else 'kanit-kontrol.xlsx',mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')

@app.route('/telegram/kullanici/<tg_id>/kanitlar',methods=['GET','POST'])
@giris_gerekli
def telegram_kayitlari(tg_id):
    from . import user_evidence
    if not re.fullmatch('[0-9]{1,20}',tg_id):abort(404)
    allowed=yetki.izinli_projeler(g.yk,projeler())
    if not allowed:abort(403)
    c=baglanti()
    if request.method=='POST':
        if not g.yk['admin']:abort(403)
        project=request.form.get('project',request.form.get('ana_proje','')).strip()
        if project and project not in allowed:abort(400)
        with db.transaction(c):
            c.execute('INSERT INTO tg_kullanicilar(id,ana_proje) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET ana_proje=excluded.ana_proje',(tg_id,project or None))
            db.denetim_yaz(c,g.k['kullanici_adi'],'beklenen_proje',yeni=tg_id+':'+project,ip=ip());db.degisti(c)
        return redirect(url_for('telegram_kayitlari',tg_id=tg_id))
    onayli_zorunlu=_kt_yok(allowed) if _onaysiz_modu()=='gizle' else []
    try:data=user_evidence.get_profile(c,tg_id,allowed,request.args.to_dict(),superadmin=g.yk['admin'],onayli_zorunlu=onayli_zorunlu,ek_kosul=_kapsam_kayit_sql())
    except PermissionError:abort(403)
    except ValueError as e:return render_template('hata.html',kod=400,baslik='Geçersiz istek',mesaj=str(e)),400
    return render_template('telegram_kayitlari.html',profile=data,allowed=allowed,kisayollar=_profil_kisayollari(tg_id,data),
                           excel_url=_profil_excel_url(tg_id,data),ozet_etiketi=_profil_aralik_etiketi(data['filters']),
                           uyar_kt_yok=set(_kt_yok(allowed)) if _onaysiz_modu()=='uyar' else set())

def _profil_kisayollari(tg_id,data):
    """2.3.1 ekleyen profili: tarih aralığı kısayolları (Son 7 gün, Son 30 gün, Bu ay, Tümü); diğer süzgeçler korunur."""
    bugun=datetime.now().date();f=data['filters']
    secenekler=[('Son 7 gün',(bugun-timedelta(days=6)).isoformat(),bugun.isoformat()),('Son 30 gün',(bugun-timedelta(days=29)).isoformat(),bugun.isoformat()),
                ('Bu ay',bugun.replace(day=1).isoformat(),bugun.isoformat()),('Tümü','','')]
    sabit={k:v for k,v in data['link_args'].items() if k not in ('tarih1','tarih2')}
    return [dict(etiket=ad,url=url_for('telegram_kayitlari',tg_id=tg_id,**sabit,**({'tarih1':t1,'tarih2':t2} if t1 else {})),
                 aktif=(f['tarih1']==t1 and f['tarih2']==t2)) for ad,t1,t2 in secenekler]

def _profil_excel_url(tg_id,data):
    """'Bu görünümü Excel'e aktar': mevcut Çıktı formu ekleyen + tarih + proje + durum ile önceden doldurulmuş açılır."""
    f=data['filters']
    return url_for('disa_aktar_sayfasi',ekleyen=tg_id,tarih1=f['tarih1'] or None,tarih2=f['tarih2'] or None,proje=f['project'] or None,durum=f['kt'])

def _profil_aralik_etiketi(f):
    def tr(v):return '.'.join(reversed(v.split('-'))) if v else ''
    if f['tarih1'] and f['tarih2']:return tr(f['tarih1'])+' – '+tr(f['tarih2'])
    if f['tarih1']:return tr(f['tarih1'])+' ve sonrası'
    if f['tarih2']:return tr(f['tarih2'])+' ve öncesi'
    return 'Tüm zamanlar'

@app.route('/saglik')
def saglik():
    # Sürüm başlığı yalnız sunucunun kendisinden (127.0.0.1, vekil başlığı olmadan) gelen isteklere; dışarıya sürüm açıklanmaz.
    yerel=request.remote_addr in ('127.0.0.1','::1') and not request.headers.get('X-Forwarded-For')
    return 'OK',200,({'X-Kanit-Paneli':SURUM} if yerel else {})

@app.route('/manus-routes.json')
@sahip_gerekli
def route_manifest():
    return jsonify(routes=[{'path':p,'title':t} for p,t in [('/','Ana sayfa'),('/giris','Giriş'),('/sifre','Şifre'),('/kayitlar','Kayıtlar'),('/arsiv','Arşiv'),('/excel-kontrol','Excel kontrol'),('/bot','Bot'),('/yonetim/kullanicilar','Kullanıcılar'),('/denetim','Denetim'),('/disa-aktar','Çıktı'),('/telegram/kullanici/:tg_id/kanitlar','Ekleyen kanıt profili'),('/bot/kullanici/:tg_id','Telegram kullanıcı durumu')]])

def _json_bekleniyor():
    """fetch() ile çağrılan uç noktalar hata sayfası yerine JSON hata gövdesi alır."""
    if request.is_json or request.headers.get('X-CSRF') or request.headers.get('X-Requested-With')=='XMLHttpRequest':return True
    return request.accept_mimetypes.best_match(['application/json','text/html'])=='application/json'

HATA_BASLIKLARI={400:'Geçersiz istek',403:'Yetkiniz yok',404:'Sayfa bulunamadı',405:'Bu yöntem desteklenmiyor',409:'Kayıt değişti',413:'Dosya çok büyük',429:'Çok fazla deneme',500:'Beklenmeyen hata'}

@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(405)
@app.errorhandler(409)
@app.errorhandler(413)
@app.errorhandler(429)
def handle_error(error):
    messages={400:'Gönderilen bilgi geçersiz veya eksik. Sayfayı yenileyip tekrar deneyin.',403:'Bu sayfa veya işlem için hesabınızın yetkisi yok. Gerekirse süperadminden proje yetkisi isteyin.',404:'Aradığınız sayfa ya da kayıt bulunamadı; bağlantı eski olabilir.',405:'Bu adres bu şekilde çağrılamaz.',409:'Kayıt bu arada başka bir kullanıcı tarafından değiştirildi. Sayfayı yenileyip tekrar deneyin.',413:'Dosya boyutu sınırı (12 MB) aşıldı.',429:'Çok fazla istek gönderildi. Birkaç dakika bekleyip tekrar deneyin.'}
    ozel=error.description if isinstance(getattr(error,'description',None),str) and error.code in (400,409) and error.description and not error.description.startswith('The ') else None
    if error.code==403 and getattr(error,'description',None)==YONETIM_403:ozel=YONETIM_403  # 2.6.0-S5
    elif error.code==403 and g.get('k') and (g.get('yk') or {}).get('admin'):
        # 2.6.0-S5: süperadmin/sahip yetkinin kaynağıdır; "süperadminden proje yetkisi isteyin" önerisi ona yazılmaz.
        ozel='Bu sayfa veya işlem için hesabınızın yetkisi yok.'
    if error.code==403 and g.get('k') and request.endpoint in yetki.SAHIP_GEREKLI_EYLEMLER and not yetki.teknik_mi(g.get('yk')):
        # 2.5.0: teknik sayfa (Bot, Arşiv, Yedekler, ayarlar...) — süperadmine/proje kullanıcısına açıklayıcı metin.
        ozel='Bu sayfa teknik bir sayfadır ve yalnız sistem sahibine açıktır. Bir sorun görüyorsanız sistem sahibine bildirin.'
    if _json_bekleniyor():
        return jsonify(ok=False,hata=ozel or messages[error.code]),error.code
    return render_template('hata.html',kod=error.code,baslik=HATA_BASLIKLARI.get(error.code,'Hata'),mesaj=ozel or messages[error.code]),error.code

@app.errorhandler(500)
def handle_server_error(error):
    ref=datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3).upper()
    original=getattr(error,'original_exception',None) or error
    app.logger.error('Beklenmeyen hata [kayit no %s] %s %s',ref,request.method,request.path,exc_info=(type(original),original,original.__traceback__))
    try:
        c=db.baglan(AYAR['DB'])
        try:
            db.denetim_yaz(c,(g.get('k') or {}).get('kullanici_adi') or 'anonim','sunucu_hata',yeni={'kayit_no':ref,'yol':request.path,'tur':type(original).__name__},ip=ip(),hedef_turu='sistem',hedef_id=ref,sonuc='hata')
        finally:c.close()
    except Exception:
        pass
    mesaj='Beklenmeyen hata, kayıt no '+ref+'. Ayrıntı sunucu günlüğüne yazıldı; sorun sürerse bu numarayı yöneticinize iletin.'
    if _json_bekleniyor():
        return jsonify(ok=False,hata=mesaj,kayit_no=ref),500
    try:
        return render_template('hata.html',kod=500,baslik=HATA_BASLIKLARI[500],mesaj=mesaj,kayit_no=ref),500
    except Exception:
        # Şablon da kurulamıyorsa (ör. URL kurucu yok) ham ama Türkçe yanıt; Flask'ın İngilizce varsayılan sayfası görünmez.
        return mesaj,500,{'Content-Type':'text/plain; charset=utf-8'}


def _start_web_converter():
    if os.environ.get('GYAZO_WORKER','1')=='0':return
    import threading
    from . import donusum_isleri
    def loop():
        son_temizlik=time.time()
        while True:
            conn=None;processed=False
            try:
                conn=db.baglan(AYAR['DB'])
                processed=bool(donusum_isleri.worker_step(conn,'web-'+str(os.getpid())))
                try:  # 2.6.0-Q: dakikalık Gyazo taraması (bekleyenlere yükleme işi, kopyasız kayıtlara kalıcı kopya); ayrı çağrı
                    from . import gyazo_oncelik;gyazo_oncelik.dakikalik_tarama(conn,COZUCU)
                except Exception as error:print('Gyazo taraması: '+type(error).__name__,flush=True)
                if time.time()-son_temizlik>=GECICI_SIFRE_TEMIZLIK_SN:
                    son_temizlik=time.time();gecici_sifreleri_temizle(conn)
            except Exception as error:
                # Ham HTTP hata metni anahtar içeriyor olabilir; yalnız sınıf adı.
                print('Dönüşüm işçisi kontrolü: '+type(error).__name__,flush=True)
            finally:
                if conn:conn.close()
            time.sleep(0.5 if processed else 2)
    threading.Thread(target=loop,name='kanit-web-gyazo',daemon=True).start()

def _start_hatirlatma_isi():
    """2.3.1: onay bekleyen kayıtlar için hatırlatma bildirimlerini HATIRLATMA_KONTROL_DK dakikada bir üretir (0 = kapalı).
    Üretim idempotent olduğu için sık çalışması yeni satır eklemez; ilk çalışma açılıştan ~20 sn sonra.
    2.3.3: varsayılan 10 dk; 2 saat bildirimi eşikten en geç ~10 dk sonra, gün sonu özeti İstanbul 18:00–18:10 arasında gider."""
    import sqlite3,threading
    from . import hatirlatma
    # 2.4.0: aralık her turda yeniden okunur (panelden değiştirilebilir; app/ayarlar.py). Açılışta 0 ise iş hiç başlamaz.
    # Her turdan sonra Sistem durumu kırmızıysa sahip hesaplarına (2.5.0) günde bir 'Sistem' bildirimi yazılır (durum.uyari_uret).
    try:
        _c=db.baglan(AYAR['DB'])
        try:dk=hatirlatma.ayarlar(AYAR,_c)['kontrol_dk']
        finally:_c.close()
    except Exception:
        dk=hatirlatma.ayarlar(AYAR)['kontrol_dk']
    # 2.5.0: 2.4.x'ten kalan, sahip olmayanlara yazılmış 'sistem' bildirimleri açılışta bir kez silinir (iş kapalı olsa bile).
    try:
        from . import durum as _durum
        _c=db.baglan(AYAR['DB'])
        try:
            _durum.eski_uyarilari_temizle(_c)
        finally:_c.close()
    except Exception as error:
        print('Eski sistem bildirimi temizliği: '+type(error).__name__,flush=True)
    if dk<=0:return None
    def loop():
        nonlocal dk
        time.sleep(20)
        while True:
            conn=None
            try:
                conn=db.baglan(AYAR['DB'])
                dk=hatirlatma.ayarlar(AYAR,conn)['kontrol_dk']
                if dk>0:hatirlatma.uret(conn,AYAR)
                try:
                    from . import durum as _durum
                    _durum.uyari_uret(conn,_durum.satirlar(conn,AYAR,SURUM))
                except Exception as error:
                    print('Sistem durumu uyarısı: '+type(error).__name__,flush=True)
            except sqlite3.Error as error:
                # SQLite metni gizli veri içermez ve teşhis için gerekir ('database is locked' / 'disk I/O error').
                print('Hatırlatma işi: %s: %s' % (type(error).__name__,str(error)[:160]),flush=True)
            except Exception as error:
                print('Hatırlatma işi: '+type(error).__name__,flush=True)
            finally:
                if conn:conn.close()
            try:time.sleep(dk*60 if dk>0 else 60)  # 0 = panelden durduruldu: dakikada bir yeniden bakılır
            except (OverflowError,ValueError):time.sleep(600)
    t=threading.Thread(target=loop,name='kanit-web-hatirlatma',daemon=True);t.start();return t

def sunucu_ayarlari():
    """waitress serve() parametreleri (test edilebilir): gövde üst sınırı ve yalnız tek güvenilen vekil."""
    ayar=dict(threads=8,max_request_body_size=EN_BUYUK_ISTEK+1024*1024)  # 12 MB dosya + çok parçalı form payı; Türkçe 413'ü Flask verir
    if str(AYAR.get('TRUST_PROXY','0')).lower() in ('1','true'):
        # Nginx arkasındaki sunucu: X-Forwarded-* başlıklarına yalnız GUVENILEN_PROXY (varsayılan 127.0.0.1) adresinden gelen
        # bağlantıda güvenilir; aynı makinedeki başka bir süreç ('*' iken mümkündü) IP sahteleyemez.
        ayar.update(trusted_proxy=(os.getenv('GUVENILEN_PROXY','').strip() or '127.0.0.1'),trusted_proxy_count=1,
                    trusted_proxy_headers={'x-forwarded-for','x-forwarded-proto','x-forwarded-host'})
    else:
        # 2.4.0: TRUST_PROXY=0 iken waitress X-Forwarded-For'u silmesin (adres yine bağlantıdan alınır, başlık uygulanmaz);
        # böylece erişim sınırı 'döngü + X-Forwarded-For' durumunu görüp muafiyet vermez ve "TRUST_PROXY=1 gerekli" uyarır.
        ayar.update(clear_untrusted_proxy_headers=False)
    return ayar

def calistir():
    from waitress import serve
    _start_web_converter();_start_hatirlatma_isi()
    eski_kontrolleri_temizle();gecici_sifreleri_temizle()
    # 2.3.6: panel ekleme kategorisi (SMS) ilk istek beklenmeden açılışta hazır olsun; hata panelin açılmasını engellemez.
    try:
        from . import katalog as _kat
        _k=db.baglan(AYAR['DB'])
        try: _kat.panel_kategori(_k)
        finally: _k.close()
    except Exception as hata: print('Panel ekleme kategorisi hazırlanamadı: '+type(hata).__name__,flush=True)
    print(f'Kanıt Paneli {SURUM} — {AYAR["DINLE"]}:{AYAR["PORT"]}',flush=True)
    serve(app,host=AYAR['DINLE'],port=AYAR['PORT'],**sunucu_ayarlari())


def _snapshot_questions(raw):
    from . import kayit_islem; return kayit_islem.soru_anligi(raw)  # 2.5.0: gövde app/kayit_islem.py'de

def _question_answers(row):
    try:
        questions=_snapshot_questions(row['soru_anlik_json']);answers=json.loads(row['cevaplar_json'] or '{}')
        if not isinstance(answers,dict):return []
        return [dict(key=q['key'],label=q['label'],preset=q.get('preset'),value=answers.get(q['key'],'')) for q in questions]
    except (ValueError,KeyError,TypeError):return []

@app.route('/kategoriler.json')
@giris_gerekli
def kategori_secenekleri():
    """2.5.1 (H2): Düzenle formunun kategori listesi — yalnız seçili projelerin etkin katalog kategorileri (katalog sırası).
    ?kayit=<id> verilirse (kayıt seçili projelerden birindeyse) kaydın kendi yazımı, katalog adına birebir eşit değilse, tek ek
    seçenek olarak seçili gelir ('CD (kayıttaki yazım — Manuel kayıt)'). 'kategoriler' eski biçimdedir (ad listesi);
    'secenekler' ek alandır. Başka kayıtlardaki ham yazımlar artık sunulmaz (app/kategori_baslik.duzenle_secenekleri)."""
    from . import kategori_baslik as _kb
    selected=_selected_projects(request.args,_allowed())
    kayit=None;kid=str(request.args.get('kayit') or '').strip()
    if kid.isdigit():
        r=_kayit_al(int(kid),'oku')
        if r['proje'] in selected:kayit=r
    adlar,secenekler=_kb.duzenle_secenekleri(baglanti(),list(selected),kayit)
    if yetki.kapsamli_mi(g.yk):  # 2.5.6 (M): kapsam dışı kategoriye düzenlenemez (kaydın kendi yazımı kalır)
        adlar=[x for x in adlar if _kapsam_basligi_izinli(list(selected),x)]
        secenekler=[x for x in secenekler if x['kayittaki'] or _kapsam_basligi_izinli(list(selected),x['baslik'])]
    # 2.5.6 (M): bos_izinli=False ise Düzenle penceresi '— Kategori yok —' seçeneğini göstermez (sunucu da 403 verir).
    bos_projeler=[kayit['proje']] if kayit else list(selected)
    return jsonify(kategoriler=adlar,secenekler=secenekler,bos_izinli=all(yetki.kategori_izinli(g.yk,p,_kb.BOS) for p in bos_projeler))

@app.route('/yonetim/katalog',methods=['GET','POST'])
@admin_gerekli
def katalog_yonetim():
    from . import katalog
    c=baglanti();message=None;status=200
    if request.method=='POST':
        try:
            revision=request.form.get('revision')
            # 2.6.0-S3 (S3-12): bozuk sürüm alanı / soru listesi Python istisna metniyle değil Türkçe iletiyle döner.
            try:revision=int(revision) if revision else None
            except (TypeError,ValueError):raise ValueError('Form sürümü okunamadı; sayfayı yenileyip yeniden deneyin.') from None
            active=request.form.get('active')=='1'
            if request.form.get('islem')=='proje_kaydet':
                if katalog.get_project(c,request.form.get('code','')) and revision is None:raise katalog.RevisionConflict('Bu kod var; mevcut proje formundan düzenleyin.')
                katalog.save_project(c,request.form.get('code',''),request.form.get('label',''),request.form.get('color',''),active=active,actor=g.k['kullanici_adi'],expected_revision=revision)
            elif request.form.get('islem')=='kategori_kaydet':
                if katalog.get_category(c,request.form.get('code','')) and revision is None:raise katalog.RevisionConflict('Bu kod var; mevcut kategori formundan düzenleyin.')
                try:questions=json.loads(request.form.get('questions_json','[]'))
                except ValueError:raise ValueError('Sorular okunamadı; sayfayı yenileyip yeniden deneyin. Sorun sürerse soruları yeniden ekleyin.') from None
                katalog.save_category(c,request.form.get('code',''),request.form.get('label',''),mode=request.form.get('mode','custom'),projects=request.form.getlist('projects'),questions=questions,active=active,actor=g.k['kullanici_adi'],expected_revision=revision)
            else:raise ValueError('Bilinmeyen işlem.')
            flash('Kaydedildi. Yeni seçimlerde anında geçerli.');return redirect(url_for('katalog_yonetim'))
        except katalog.RevisionConflict as error:message=str(error);status=409
        except (ValueError,TypeError) as error:message=str(error);status=400
    from . import kategori_temizlik
    return render_template('katalog.html',proje_bilgileri=katalog.list_projects(c,False),kategoriler=katalog.list_categories(c,active_only=False),mesaj=message,
                           kayit_sayilari=kategori_temizlik.katalog_sayilari(c),panel_kodlari=katalog.panel_kategori_kodlari(c),
                           # 2.6.0-S3 (S3-10): proje satırlarında da silinmemiş kayıt sayısı (kategori satırlarıyla aynı)
                           proje_kayit_sayilari={r[0]:r[1] for r in c.execute('SELECT proje,COUNT(*) FROM kayitlar WHERE silindi=0 GROUP BY proje')}),status

# 2.3.5 — Kategori temizliği (yalnız süperadmin): kayıtlardaki kategori yazımlarını katalog adlarında birleştirir.
# Önizleme yazmaz; Uygula önizleme damgasını transaction içinde yeniden doğrular. Ayrıntı: app/kategori_temizlik.py
ISLEM_ADLARI['kategori_birlestir']='Kayıt kategorilerini birleştirdi'
DENETIM_ADLARI['kategori_birlestir']='Kategori birleştirme'
ISLEM_ADLARI.update(gyazo_hatali_isaret='Gyazo linkini hatalı işaretledi',gyazo_gorsel_iste='Ekleyenden görsel istedi (Telegram)');DENETIM_ADLARI.update(gyazo_hatali_isaret='Gyazo: link hatalı',gyazo_gorsel_iste='Gyazo: görsel istendi')  # 2.6.0-Q

def _temizlik_secimleri():
    anahtarlar=request.form.getlist('g');hedefler_=request.form.getlist('h')
    if len(anahtarlar)!=len(hedefler_) or len(anahtarlar)>2000:raise ValueError('Form eksik gönderildi; sayfayı yenileyip yeniden deneyin.')
    secim={}
    for a,h in zip(anahtarlar,hedefler_):
        h=str(h or '').strip()
        if h:secim[str(a)]=h
    return secim

@app.route('/yonetim/katalog/kategori-temizligi',methods=['GET','POST'])
@admin_gerekli
def kategori_temizligi():
    from . import kategori_temizlik as kt
    c=baglanti();mesaj=None;durum=200;onizleme=None;sonuc=None;secim=None
    if request.method=='POST':
        try:
            secim=_temizlik_secimleri();op=request.form.get('islem')
            if op not in ('onizle','uygula'):raise ValueError('Bilinmeyen işlem.')
            if not secim:raise ValueError('Hiçbir grup için "Şuna dönüştür" seçilmedi; değiştirilecek bir şey yok.')
            if op=='onizle':onizleme=kt.plan(c,secim)
            else:
                damga=request.form.get('damga','')
                if not damga:raise ValueError('Önce Önizle düğmesine basın.')
                sonuc=kt.uygula(c,secim,g.k['kullanici_adi'],ip=ip(),damga=damga)
                secim=None
        except kt.Cakisma as error:
            mesaj='Hata: '+str(error);durum=409
            try:onizleme=kt.plan(c,secim or {})
            except ValueError:onizleme=None
        except ValueError as error:mesaj='Hata: '+str(error);durum=400
    gruplar=kt.gruplar(c)
    if secim is not None:
        for grp in gruplar:grp['secili']=secim.get(grp['anahtar'],'')
    else:
        for grp in gruplar:grp['secili']=grp['varsayilan']
    return render_template('kategori_temizligi.html',gruplar=gruplar,hedefler=kt.hedefler(c),onizleme=onizleme,sonuc=sonuc,mesaj=mesaj,
                           BOS_HEDEF=kt.BOS_HEDEF,BOS_AD=kt.BOS_AD,toplam_kayit=sum(x['hepsi'] for x in gruplar)),durum

# 2.4.0 (B2): Sistem durumu, Yedekler ve Çalışma ayarları (/yonetim/...); ayrıntı app/isletim.py
from . import isletim as _isletim
import sys as _sys
_isletim.kaydet(app,_sys.modules.get(__name__) or _sys.modules.get('app.panel'))  # __main__ olarak çalışırken de panel modülü isletim'e tanıtılır
# 2.5.0 (C): Telegram Kişiler sayfaları (/kisiler, /kisiler/<id>); ayrıntı app/kisiler.py
from . import kisiler as _kisiler
_kisiler.kaydet(app,_sys.modules.get(__name__) or _sys.modules.get('app.panel'))

# 2.5.0 (B): düzeltme talepleri (/talepler) ve kaydı başka projeye taşıma; ayrıntı app/talep_web.py
from . import talep_web as _talep_web
_talep_web.kaydet(app,_sys.modules.get(__name__) or _sys.modules.get('app.panel'))

# 2.5.0 (E): Veri aktarımı (/yonetim/veri-aktarimi, yalnız sahip); ayrıntı app/veri_aktarimi.py
from . import veri_aktarimi as _veri_aktarimi
_veri_aktarimi.kaydet(app,_sys.modules.get(__name__) or _sys.modules.get('app.panel'))

# 2.5.0 (D): Bekleyen onaylar (/bekleyen), zil satırı ve hatırlatma tercihi; ayrıntı app/bekleyen.py
from . import bekleyen as _bekleyen_modulu
_bekleyen_modulu.kaydet(app,_sys.modules.get(__name__) or _sys.modules.get('app.panel'))

# 2.5.1 (G): inceleme kilidi (/kayit/<id>/kilit, -birak, -kaldir); ayrıntı app/kilit.py
from . import kilit as _kilit_modulu
_kilit_modulu.kaydet(app,_sys.modules.get(__name__) or _sys.modules.get('app.panel'))

# 2.6.0-Q: Gyazo yüzeyi (/kayit/<id>/gyazo-hatali, -gyazo-gorsel-iste; ana sayfa uyarısı, Kayıtlar süzgeci); ayrıntı app/gyazo_web.py
from . import gyazo_web as _gyazo_web
_gyazo_web.kaydet(app,_sys.modules.get(__name__) or _sys.modules.get('app.panel'))

if __name__=='__main__':
    calistir()
