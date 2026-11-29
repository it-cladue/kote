"""2.5.1 (H) — "Manuel kayıt" başlığı: kayıtlardaki serbest kategori yazımlarının panelde hangi başlık altında gösterileceği.

Operatörün kararı: kayıtlardaki kategori metni hiç değişmez (veritabanına yazılmaz). Panel kategorileri listelerken, süzerken,
sayarken ve Excel'e yazarken her kaydı bir BAŞLIK altında gösterir:
  - kategori metni (baş/son boşluk kırpılmış, harf duyarsız) bir katalog kategorisinin görünen adına ya da koduna eşitse
    → o kategorinin görünen adı (ör. 'BTAGSZ' ve 'btagsz' → 'btagsz'; '30GÜN' → '30gün');
  - metin eşleşmiyor ama kaydın ``kategori_code``'u bir katalog koduysa (ör. katalogda adı sonradan değişen kategori)
    → o kategorinin görünen adı;
  - metin boşsa → '(boş)' (eskisi gibi);
  - geri kalan her şey (CD, DD, DDST, 'SMS KANIT', '30 GÜN', ...) → tek başlık: 'Manuel kayıt'. Ham yazım ikinci bilgi olarak
    görünür kalır (ör. 'Manuel kayıt · CD').
Pasif katalog kategorileri de kendi adlarıyla başlık sayılır (eski kayıtları "Manuel kayıt"a düşmesin).
DDS (sessiz) ve DDT (telesekreter) ayrı kategorilerdir; bu modül hiçbir kategoriyi birleştirmez, yalnız katalogla eşler.

Eşleme kuralı kategori temizliği (2.3.5) ve Kayıtlar süzgeciyle aynıdır: baş/son kırpma (boşluk, sekme, satır sonu, bölünmez
boşluk) + ``casefold``; SQL tarafında aynı kırpma ve ``COLLATE UNICODE_NOCASE`` (db.py, Python casefold'u) kullanılır. Böylece
'30GÜN' gibi ASCII dışı harfler de SQL'de ve Python'da aynı başlığa düşer.

Harita istek başına bir kez kurulur (flask ``g``); katalog birkaç düzine satırdır, NOT IN listesi kısadır, indeks gerekmez."""
from . import katalog

MANUEL = 'Manuel kayıt'
MANUEL_DEGER = '__manuel__'   # süzgeç değeri (BOS_DEGER gibi kararlı bir işaret)
BOS = '(boş)'
BOS_DEGER = '__bos__'
KIRP = ' \t\n\r\xa0'          # personel_ozeti.KIRP ile aynı küme


def anahtar(deger):
    """Eşleme anahtarı: baş/son kırpılmış, harf duyarsız metin (NULL → '')."""
    if isinstance(deger, bytes):
        deger = deger.decode('utf-8', 'replace')
    return str(deger if deger is not None else '').strip(KIRP).casefold()


def kirp_sql(kolon):
    """``anahtar`` ile aynı kırpmayı yapan SQL ifadesi (NULL → '')."""
    return "TRIM(COALESCE(%s,''),' '||char(9)||char(10)||char(13)||char(160))" % kolon


class Harita:
    """Katalog başlık haritası. ``etiket``: anahtar(ad ya da kod) → görünen ad (ad önceliklidir); ``kod``: anahtar(kod) →
    görünen ad; ``sira``: görünen adlar katalog sırasıyla (etkinler önce); ``aktif``: etkin kategorilerin görünen adları."""

    def __init__(self, kategoriler):
        kategoriler = sorted(kategoriler, key=lambda k: (not k.get('aktif', 1), str(k.get('code') or '')))
        self.etiket, self.kod, self.sira, self.aktif = {}, {}, [], set()
        for k in kategoriler:
            ad = str(k.get('label') or '').strip(KIRP)
            a = anahtar(ad)
            if not a:
                continue
            ad = self.etiket.setdefault(a, ad)
            if ad not in self.sira:
                self.sira.append(ad)
            if k.get('aktif', 1):
                self.aktif.add(ad)
        for k in kategoriler:
            ad = self.etiket.get(anahtar(k.get('label')))
            kod = anahtar(k.get('code'))
            if ad and kod:
                self.etiket.setdefault(kod, ad)
                self.kod.setdefault(kod, ad)

    def anahtarlar(self, baslik=None):
        """SQL IN listesi: tüm metin anahtarları ya da yalnız ``baslik``a düşenler."""
        return sorted(a for a, ad in self.etiket.items() if baslik is None or ad == baslik)

    def kodlar(self, baslik=None):
        return sorted(a for a, ad in self.kod.items() if baslik is None or ad == baslik)

    def baslik(self, kategori, kategori_code=None):
        a = anahtar(kategori)
        if not a:
            return BOS
        if a in self.etiket:
            return self.etiket[a]
        k = anahtar(kategori_code)
        if k and k in self.kod:
            return self.kod[k]
        return MANUEL

    def katalog_adi(self, deger):
        """Süzgeç değeri bir katalog başlığına (ad ya da kod) karşılık geliyorsa görünen adı, yoksa None."""
        return self.etiket.get(anahtar(deger))


def harita_kur(kategoriler):
    """Hazır kategori satırlarından (code, label, aktif) harita (ör. veri aktarımının anlık kopyası)."""
    return Harita([dict(k) for k in kategoriler])


def baslik_haritasi(conn=None):
    """Katalog başlık haritası; istek içinde ``g`` üzerinde önbelleklenir. conn verilmezse panelin bağlantısı kullanılır."""
    try:
        from flask import g, has_app_context
        baglam = has_app_context()
    except Exception:  # pragma: no cover - flask her zaman kurulu
        baglam = False
    if baglam:
        h = g.get('_kategori_baslik_haritasi')
        if h is not None:
            return h
    if conn is None:
        from . import panel
        conn = panel.baglanti()
    h = Harita(katalog.list_categories(conn, active_only=False))
    if baglam:
        g._kategori_baslik_haritasi = h
    return h


def kategori_basligi(kategori, kategori_code=None, harita=None):
    """Kaydın başlığı: katalog kategorisinin görünen adı, '(boş)' ya da 'Manuel kayıt'."""
    return (harita or baslik_haritasi()).baslik(kategori, kategori_code)


def deger_adi(deger):
    """Süzgeç değerinin okunur adı ('__bos__' → '(boş)', '__manuel__' → 'Manuel kayıt')."""
    if deger == BOS_DEGER:
        return BOS
    if deger == MANUEL_DEGER:
        return MANUEL
    return deger or ''


def kanonik(deger, harita):
    """Kullanıcının yazdığı/seçtiği süzgeç değeri → kararlı değer: '__bos__', '__manuel__', katalog görünen adı ya da (eski
    bağlantılar için) olduğu gibi ham yazım. '(boş)' ve 'Manuel kayıt' yazılırsa işarete çevrilir (aynı adlı katalog kategorisi
    yoksa)."""
    if not deger or deger in (BOS_DEGER, MANUEL_DEGER):
        return deger
    ad = harita.katalog_adi(deger)
    if ad:
        return ad
    a = _tr_anahtar(deger)
    if a == _tr_anahtar(BOS):
        return BOS_DEGER
    if a == _tr_anahtar(MANUEL):
        return MANUEL_DEGER
    return deger


def _tr_anahtar(deger):
    """Türkçe büyük/küçük harf duyarsız anahtar (I → ı, İ → i); yalnız '(boş)' / 'Manuel kayıt' adlarını tanımak için."""
    return str(deger or '').strip(KIRP).replace('I', 'ı').replace('İ', 'i').casefold()


def _yer(n):
    return ','.join('?' * n)


def manuel_sql(harita, kolon='kategori', kod_kolon='kategori_code'):
    """'Manuel kayıt' koşulu: metin dolu, hiçbir katalog adına/koduna eşit değil ve kodu da katalogda değil. (sql, parametreler)"""
    t = kirp_sql(kolon)
    kosul, par = [t + "<>''"], []
    anah = harita.anahtarlar()
    if anah:
        kosul.append('%s COLLATE UNICODE_NOCASE NOT IN (%s)' % (t, _yer(len(anah)))); par.extend(anah)
    kodlar = harita.kodlar()
    if kodlar and kod_kolon:
        kosul.append('%s COLLATE UNICODE_NOCASE NOT IN (%s)' % (kirp_sql(kod_kolon), _yer(len(kodlar)))); par.extend(kodlar)
    return '(' + ' AND '.join(kosul) + ')', par


def baslik_sql(baslik, harita, kolon='kategori', kod_kolon='kategori_code'):
    """Bir katalog başlığının koşulu: metin o kategorinin adı/kodu, ya da metin hiçbir katalog adına uymuyor ama kodu o
    kategorinin kodu. (sql, parametreler)"""
    t = kirp_sql(kolon)
    kendi = harita.anahtarlar(baslik)
    parcalar, par = ['%s COLLATE UNICODE_NOCASE IN (%s)' % (t, _yer(len(kendi)))], list(kendi)
    kodlar = harita.kodlar(baslik)
    if kodlar and kod_kolon:
        hepsi = harita.anahtarlar()
        parcalar.append("(%s<>'' AND %s COLLATE UNICODE_NOCASE NOT IN (%s) AND %s COLLATE UNICODE_NOCASE IN (%s))"
                        % (t, t, _yer(len(hepsi)), kirp_sql(kod_kolon), _yer(len(kodlar))))
        par.extend(hepsi); par.extend(kodlar)
    return '(' + ' OR '.join(parcalar) + ')', par


def filtre_sql(deger, harita, kolon='kategori', kod_kolon='kategori_code'):
    """Kayıtlar, Rapor ve Bekleyen onaylar için tek kural. deger ``kanonik``ten geçmiş olmalı. Dönüş (sql, parametreler) ya da
    deger boşsa None. Katalogda olmayan ham değer (eski bağlantılar, Kategori temizliği sayfasındaki yazım bağlantıları)
    eskisi gibi metne harf duyarsız eşit kayıtları verir."""
    if not deger:
        return None
    if deger == BOS_DEGER:
        return kirp_sql(kolon) + "=''", []
    if deger == MANUEL_DEGER:
        return manuel_sql(harita, kolon, kod_kolon)
    ad = harita.katalog_adi(deger)
    if ad:
        return baslik_sql(ad, harita, kolon, kod_kolon)
    return kirp_sql(kolon) + ' COLLATE UNICODE_NOCASE=?', [deger.strip(KIRP)]


def secenekler(conn, projeler, gizli_sql=None, harita=None, katalog_adlari=None):
    """Süzgeç seçenekleri: önce seçili projelerin katalog adları (katalog sırası; kayıt olmasa da), sonra kayıtlarda geçen diğer
    katalog başlıkları (ör. başka projenin ya da pasif kategorinin adı), sonra kayıt varsa 'Manuel kayıt' ve '(boş)'.
    Dönüş: [{deger, ad, katalog}]. Yalnız silinmemiş kayıtlara bakılır."""
    if not projeler:
        return []
    harita = harita or baslik_haritasi(conn)
    if katalog_adlari is None:
        katalog_adlari = proje_katalog_adlari(conn, projeler)
    gorulen = {anahtar(a) for a in katalog_adlari}
    kosul = ['silindi=0', 'proje IN (%s)' % _yer(len(projeler))]; par = list(projeler)
    if gizli_sql and gizli_sql[0]:
        kosul.append(gizli_sql[0]); par.extend(gizli_sql[1])
    digerleri, manuel, bos = [], False, False
    for r in conn.execute('SELECT DISTINCT %s k,%s c FROM kayitlar WHERE %s'
                          % (kirp_sql('kategori'), kirp_sql('kategori_code'), ' AND '.join(kosul)), par):
        b = harita.baslik(r[0], r[1])
        if b == BOS:
            bos = True
        elif b == MANUEL:
            manuel = True
        elif anahtar(b) not in gorulen:
            gorulen.add(anahtar(b)); digerleri.append(b)
    digerleri.sort(key=str.casefold)
    out = [dict(deger=a, ad=a, katalog=True) for a in katalog_adlari] + [dict(deger=a, ad=a, katalog=True) for a in digerleri]
    if manuel:
        out.append(dict(deger=MANUEL_DEGER, ad=MANUEL, katalog=False))
    if bos:
        out.append(dict(deger=BOS_DEGER, ad=BOS, katalog=False))
    return out


def proje_katalog_adlari(conn, projeler):
    """Seçili projelerin etkin kategori adları, proje sırası ve proje içi katalog sırasıyla (tekrarsız, harf duyarsız)."""
    sira, gorulen = [], set()
    for p in projeler:
        try:
            kategoriler = katalog.list_categories(conn, project_code=p, active_only=True)
        except Exception:
            kategoriler = []
        for k in kategoriler:
            ad = str(k.get('label') or '').strip(KIRP)
            if ad and anahtar(ad) not in gorulen:
                gorulen.add(anahtar(ad)); sira.append(ad)
    return sira


def gosterim(kategori, baslik):
    """Kayıt penceresindeki metin: 'Manuel kayıt (kayıttaki yazım: CD)'; katalog adından farklı yazılmışsa
    'btagsz (kayıttaki yazım: BTAGSZ)'; boşsa ''."""
    ham = str(kategori if kategori is not None else '').strip(KIRP)
    if not ham:
        return ''
    if baslik == MANUEL or ham != baslik:
        return '%s (kayıttaki yazım: %s)' % (baslik, ham)
    return baslik


def kayit_alanlari(d, harita):
    """Kayıt sözlüğüne (panel.kayit_sozluk, bekleyen) başlık alanlarını ekler: kategori_basligi, kategori_manuel,
    kategori_gosterim. Ham ``kategori`` değişmez."""
    b = harita.baslik(d.get('kategori'), d.get('kategori_code'))
    d['kategori_basligi'] = '' if b == BOS else b
    d['kategori_manuel'] = b == MANUEL
    d['kategori_gosterim'] = gosterim(d.get('kategori'), b)
    return d


KATALOGDAN_SECILMELI = 'Kategori katalogdan seçilmeli.'


def duzenle_secenekleri(conn, projeler, kayit=None, harita=None):
    """2.5.1 (H2) — kayıt penceresindeki Düzenle kategori listesi: yalnız seçili projelerin etkin katalog kategorileri (katalog
    sırası). ``kayit`` verilirse ve kaydın kendi yazımı (baş/son kırpılmış) bir katalog adına birebir eşit değilse, o yazım tek ek
    seçenek olarak en sonda ve seçili gelir: 'CD (kayıttaki yazım — Manuel kayıt)', 'BTAGSZ (kayıttaki yazım — btagsz)'. Böylece
    kategoriye dokunmadan kaydetmek kayıttaki metni aynen bırakır; başka kayıtlardaki ham yazımlar (DDST, '30 GÜN' …) sunulmaz.
    Dönüş: (adlar, secenekler) — adlar: katalog adları (eski ``kategoriler`` alanı), secenekler: [{deger, ad, katalog, kayittaki,
    secili, baslik}]."""
    adlar = proje_katalog_adlari(conn, projeler) if projeler else []
    ham = str(kayit['kategori'] if kayit is not None and kayit['kategori'] is not None else '').strip(KIRP)
    out = [dict(deger=a, ad=a, katalog=True, kayittaki=False, secili=bool(ham) and a == ham, baslik=a) for a in adlar]
    if ham and ham not in adlar:
        b = (harita or baslik_haritasi(conn)).baslik(kayit['kategori'], kayit['kategori_code'])
        ek = MANUEL if b == MANUEL else (b if b != ham else 'bu projede tanımlı değil')
        out.append(dict(deger=ham, ad='%s (kayıttaki yazım — %s)' % (ham, ek), katalog=False, kayittaki=True, secili=True, baslik=b))
    return adlar, out
