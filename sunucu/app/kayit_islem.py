"""2.5.0 (B): kayıt üzerindeki değişikliklerin ortak, saf yardımcıları.

Panelin Düzenle / Onayla / Reddet (2.6.3) / Sil / Geri al uçları ile düzeltme taleplerinin "Uygula" düğmesi aynı kodu çalıştırır:
bu yüzden işlemler burada, Flask'tan (request, g) bağımsız olarak durur. Her yardımcı çağıranın açtığı
transaction içinde çalışır (c), kaydın o anki satırını (r) alır ve işlemi yapanı (kim) ile IP'yi açıkça ister.

Hatalı girdi ``IslemHatasi`` (HTTP kodu + Türkçe ileti) ile bildirilir; panel bunu JSON hata yanıtına çevirir.
Hiçbir yardımcı db.degisti() çağırmaz; transaction'ı açan uç bir kez çağırır.

2.5.1 (G): kaydı değiştiren her yardımcı önce inceleme kilidine bakar (_kilit → app/kilit.denetle): kaydı şu an BAŞKASI
inceliyorsa (taze kilit) IslemHatasi(409, "Bu kaydı şu an <ad> inceliyor; bitmesini bekleyin.") döner. Panel, düzeltme talebi
"Uygula"sı, projeye taşıma ve Bekleyen onaylar aynı denetimden geçer.
"""
import json
import re

from . import db
from .kategori_baslik import KATALOGDAN_SECILMELI

KONTROL_RX = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
DUZENLE_ALANLARI = ('personel', 'uye_id', 'ana_uye_id', 'lead_id', 'tip', 'kategori', 'aciklama')
BILGI_ALANLARI = ('personel', 'uye_id', 'ana_uye_id', 'lead_id', 'tip')


class IslemHatasi(Exception):
    """Kayıt işlemi yapılamadı: kod (HTTP durum kodu) ve kullanıcıya gösterilecek Türkçe ileti."""

    def __init__(self, kod, mesaj, **ek):
        super().__init__(mesaj)
        self.kod = int(kod)
        self.mesaj = str(mesaj)
        self.ek = ek


def tr_kucuk(value):
    """Türkçe'ye uygun büyük/küçük harf duyarsız karşılaştırma anahtarı (İ→i, I→ı)."""
    return str(value or '').replace('İ', 'i').replace('I', 'ı').casefold()


def soru_anligi(raw):
    """Kayıttaki soru anlık görüntüsünden (soru_anlik_json) geçerli soru listesi."""
    try:
        questions = json.loads(raw) if isinstance(raw, str) else (raw or [])
    except (ValueError, TypeError):
        return []
    if isinstance(questions, dict):
        questions = questions.get('questions', [])
    if not isinstance(questions, list):
        return []
    return [q for q in questions if isinstance(q, dict) and isinstance(q.get('key'), str) and isinstance(q.get('label'), str)]


def _kilit(c, r, kim):
    """2.5.1 (G): başkasının taze inceleme kilidi varsa IslemHatasi(409)."""
    from . import kilit
    kilit.denetle(c, r, kim)


# ---------------------------------------------------------------- bildirim kapatma
def hatirlatmalari_kapat(c, kid):
    """Onaylanan ya da silinen kaydın açık hatırlatmaları okundu olur (kayda özel satırlar; liste özetleri kalır)."""
    c.execute("UPDATE mesaj_bildirimleri SET okundu=1 WHERE kayit_id=? AND tur='hatirlatma' AND (olay LIKE 'hatirlatma:%' OR olay LIKE 'hatirlatma-saat:%') AND okundu=0", (kid,))


def kayit_bildirimlerini_kapat(c, kid):
    """Kaydın 'Yeni kanıt' satırları ve kayda özel hatırlatmalar HERKES için okundu olur. Soru / yanıt / yorum
    satırlarına ve listeye bağlı özetlere dokunulmaz."""
    c.execute('UPDATE bildirimler SET okundu=1 WHERE kayit_id=? AND okundu=0', (kid,))
    c.execute("UPDATE mesaj_bildirimleri SET okundu=1 WHERE kayit_id=? AND tur='kanit' AND okundu=0", (kid,))
    hatirlatmalari_kapat(c, kid)


# ---------------------------------------------------------------- katalog yardımcıları
def katalog_kategorisi(c, proje, etiket=None, code=None):
    """Projenin etkin kataloğundaki kategori (kod ya da ad ile); yoksa None."""
    from . import katalog
    for kat in katalog.list_categories(c, project_code=proje, active_only=True):
        if code is not None and str(kat['code']).lower() == str(code or '').strip().lower():
            return kat
        if etiket is not None and tr_kucuk(kat['label']) == tr_kucuk(etiket):
            return kat
    return None


def _genel_kategori(c, etiket):
    """Ad yalnız tek bir katalog kategorisine uyuyorsa o kategori (pasifler dahil)."""
    from . import katalog
    eslesen = [k for k in katalog.list_categories(c, active_only=False) if tr_kucuk(k['label']) == tr_kucuk(etiket)]
    return eslesen[0] if len(eslesen) == 1 else None


# ---------------------------------------------------------------- düzenleme
def duzenle(c, r, degerler, kim, ip=None, kategori_adlari=None, admin=False, aciklama=None):
    """Panel 'Düzenle' formunun kuralı. degerler: DUZENLE_ALANLARI'ndan gelen ham metinler (eksik alan değişmez).
    kategori_adlari: projenin seçilebilen (etkin katalog) kategori adları (kategori_baslik.proje_katalog_adlari). Dönüş: değişen
    alanlar sözlüğü. 2.5.0: kategori değişince kategori_code / kategori_mode da katalogdaki karşılığıyla birlikte yazılır.
    2.5.1 (H2): gönderilen kategori kaydın kendi yazımıysa (baş/son boşluk hariç) kategori hiç yazılmaz — ham metin baytı baytına
    kalır; başka bir değer yalnız katalog adıysa kabul edilir, yoksa "Kategori katalogdan seçilmeli." (yeni manuel yazım üretilmez).
    Kategoriyi boşaltmak eskisi gibi serbesttir."""
    _kilit(c, r, kim)
    if r['silindi']:
        raise IslemHatasi(400, 'Silinen kayıt düzenlenemez; önce geri alın.')
    vals = {k: str(degerler[k]).strip()[:500] for k in DUZENLE_ALANLARI if k in degerler and degerler[k] is not None}
    for v in vals.values():
        if KONTROL_RX.search(v):
            raise IslemHatasi(400, 'Alanlarda kontrol karakteri kullanılamaz.')
    # 2.6.0-S1 (S1-01): dolu personel kodu boşaltılamaz (Kanıt ekle formunda da zorunludur); kodu zaten boş eski kayıt düzenlenebilir.
    if 'personel' in vals and not vals['personel'] and str(r['personel'] or '').strip():
        raise IslemHatasi(400, 'Personel kodu boş bırakılamaz.')
    if 'kategori' in vals and vals['kategori'] == str(r['kategori'] or '').strip()[:500]:
        del vals['kategori']   # kaydın kendi yazımı: dokunulmaz (ör. ' HGST ', 'CD', 'BTAGSZ' aynen kalır)
    if 'kategori' in vals:
        if vals['kategori']:
            tanimli = list(kategori_adlari or [])
            eslesen = next((k for k in tanimli if tr_kucuk(k) == tr_kucuk(vals['kategori'])), None)
            if eslesen is None:
                raise IslemHatasi(403 if not admin else 400, KATALOGDAN_SECILMELI + ' "' + vals['kategori'] + '" kategorisi ' + str(r['proje']) + ' projesinde tanımlı değil; yalnız listeden seçin. Yeni kategori gerekiyorsa Yönetim → Proje / Kategoriler bölümünden eklenir.')
            vals['kategori'] = eslesen
            kat = katalog_kategorisi(c, r['proje'], etiket=eslesen) or _genel_kategori(c, eslesen)
            if kat:
                vals['kategori_code'] = kat['code']
                vals['kategori_mode'] = kat['mode']
        elif r['kategori_code'] is not None or r['kategori_mode'] is not None:
            vals['kategori_code'] = None
            vals['kategori_mode'] = None
    if r['cevaplar_json']:
        try:
            answers = json.loads(r['cevaplar_json'])
        except (ValueError, TypeError):
            answers = {}
        if not isinstance(answers, dict):
            answers = {}
        previous_answers = dict(answers)
        for question in soru_anligi(r['soru_anlik_json']):
            if question.get('preset') in vals:
                answers[question['key']] = vals[question['preset']]
        if answers != previous_answers:
            vals['cevaplar_json'] = json.dumps(answers, ensure_ascii=False)
    vals = {k: v for k, v in vals.items() if (r[k] or '') != (v or '') or (v is None and r[k] is not None)}
    if vals:
        an = db.simdi()
        c.execute('UPDATE kayitlar SET ' + ','.join(f'{k}=?' for k in vals) + ',surum=surum+1,guncelleme=? WHERE id=?', (*vals.values(), an, r['id']))
        db.denetim_yaz(c, kim, 'duzenle', r['proje'], r['anahtar'], json.dumps({k: r[k] for k in vals}, ensure_ascii=False),
                       json.dumps(vals, ensure_ascii=False), ip, aciklama=aciklama)
    return vals


def kategori_duzelt(c, r, kategori_code, kim, ip=None, aciklama=None):
    """Kaydın kategorisini projenin etkin kataloğundaki bir kategoriyle değiştirir: ad + kod + mod birlikte."""
    _kilit(c, r, kim)
    if r['silindi']:
        raise IslemHatasi(400, 'Silinen kaydın kategorisi değiştirilemez; önce geri alın.')
    kat = katalog_kategorisi(c, r['proje'], code=kategori_code)
    if not kat:
        raise IslemHatasi(400, KATALOGDAN_SECILMELI + ' Seçilen kategori ' + str(r['proje']) + ' projesinin kataloğunda yok ya da pasif.')
    eski = {'kategori': r['kategori'], 'kategori_code': r['kategori_code'], 'kategori_mode': r['kategori_mode']}
    yeni = {'kategori': kat['label'], 'kategori_code': kat['code'], 'kategori_mode': kat['mode']}
    if eski == yeni:
        return {}
    extra, params = '', []
    if r['soru_anlik_json']:
        try:
            snap = json.loads(r['soru_anlik_json'])
        except (ValueError, TypeError):
            snap = None
        if isinstance(snap, dict) and 'category_code' in snap:
            snap['category_code'] = kat['code']
            extra, params = ',soru_anlik_json=?', [json.dumps(snap, ensure_ascii=False, separators=(',', ':'))]
    c.execute('UPDATE kayitlar SET kategori=?,kategori_code=?,kategori_mode=?' + extra + ',surum=surum+1,guncelleme=? WHERE id=?',
              (kat['label'], kat['code'], kat['mode'], *params, db.simdi(), r['id']))
    db.denetim_yaz(c, kim, 'kategori_duzelt', r['proje'], r['anahtar'], json.dumps(eski, ensure_ascii=False),
                   json.dumps(yeni, ensure_ascii=False), ip, hedef_turu='kayit', hedef_id=r['id'], aciklama=aciklama)
    return yeni


def gorsel_link_degistir(c, r, link, link_turu, alan, kim, ip=None, aciklama=None):
    """Görsel bağlantısını değiştirir ya da görselsiz kayda ekler (doğrulama çağıranda: panel._ekleme_linki). alan: 'link' (ana) ya da 'gorsel2'.
    Ana bağlantı değişince kayıtlı yerel dosya adı (gorsel_dosya) boşaltılır ki yeni bağlantı gösterilsin;
    eski değer işlem geçmişine yazılır, dosyanın kendisi diskte kalır."""
    _kilit(c, r, kim)
    if r['silindi']:
        raise IslemHatasi(400, 'Silinen kaydın görseli değiştirilemez; önce geri alın.')
    # 2.5.4 (K1): ana görseli olmayan kayda (ör. panelden görselsiz eklenen SMS) "2. görsel" istenirse ana görsel olarak yazılır;
    # ikinci görsel tek başına kalmaz.
    if alan == 'gorsel2' and not any(str(r[k] or '').strip() for k in ('link', 'gorsel_dosya', 'file_id')):
        alan = 'link'
    if alan == 'gorsel2':
        eski = {'gorsel2': r['gorsel2'], 'gorsel2_dosya': r['gorsel2_dosya']}
        yeni = {'gorsel2': link, 'gorsel2_dosya': None}
    else:
        eski = {'link': r['link'], 'link_turu': r['link_turu'], 'gorsel_dosya': r['gorsel_dosya']}
        yeni = {'link': link, 'link_turu': link_turu, 'gorsel_dosya': None}
    if all(eski.get(k) == v for k, v in yeni.items()):
        return {}
    # 2.6.0-Q: bağlantı değişince kalıcı sunucu kopyası bağı da boşalır (eski değer denetime yazılır; dosya diskte kalır).
    kopya = 'gorsel2_kopya' if alan == 'gorsel2' else 'gorsel_kopya'
    if kopya in r.keys() and r[kopya]:
        eski[kopya] = r[kopya]
        yeni[kopya] = None
    c.execute('UPDATE kayitlar SET ' + ','.join(k + '=?' for k in yeni) + ',surum=surum+1,guncelleme=? WHERE id=?',
              (*yeni.values(), db.simdi(), r['id']))
    if alan != 'gorsel2' and 'gyazo_durum' in r.keys():
        # 2.6.0-Q: Gyazo bağlantısıyla gelen kayıtta yüklenecek bir şey yok: 'tamam' (kopya eksikliği 'kopyasiz' ile ayrı izlenir);
        # başka tür bağlantıda 'yok'. Deneme sayacı ve eski hata sıfırlanır. Kanıt alanı değil; denetime yazılmaz.
        c.execute('UPDATE kayitlar SET gyazo_durum=?,gyazo_deneme=0,gyazo_son_hata=NULL WHERE id=?',
                  ('tamam' if link_turu == 'gyazo' and link else 'yok', r['id']))
    db.denetim_yaz(c, kim, 'duzenle', r['proje'], r['anahtar'], json.dumps(eski, ensure_ascii=False),
                   json.dumps(yeni, ensure_ascii=False), ip, aciklama=aciklama)
    return yeni


# ---------------------------------------------------------------- onay
def _red_bilgisi(r):
    """Kaydın red alanları (denetimin 'eski' değeri için); reddedilmemişse None."""
    keys = r.keys() if hasattr(r, 'keys') else ()
    if 'red' not in keys or not r['red']:
        return None
    return {'red': 1, 'red_kim': r['red_kim'], 'red_zaman': r['red_zaman'], 'red_neden': r['red_neden']}


def kt_uygula(c, r, v, kim, ip=None, bildirim_onay=False):
    """Tek kayıt için onay / onay kaldırma (panel tek kayıt ve toplu onay aynı kuralı kullanır).
    2.6.3: reddedilmiş kayıt onaylanınca red alanları temizlenir (onay ile red birbirini dışlar); denetimde işlem 'onayla',
    eski red bilgisi 'eski' alanında JSON olarak durur."""
    from . import bot_bildirim, discussion
    _kilit(c, r, kim)
    an = db.simdi()
    red = _red_bilgisi(r) if v else None
    if red:
        c.execute("UPDATE kayitlar SET kt=?,kt_kaynak='panel',kt_kim=?,kt_zaman=?,red=0,red_kim=NULL,red_zaman=NULL,red_neden=NULL,"
                  "surum=surum+1,guncelleme=? WHERE id=?", (v, kim, an, an, r['id']))
        _red_bildirimini_iptal(c, r)
    else:
        c.execute("UPDATE kayitlar SET kt=?,kt_kaynak='panel',kt_kim=?,kt_zaman=?,surum=surum+1,guncelleme=? WHERE id=?", (v, kim, an, an, r['id']))
    kayit_bildirimlerini_kapat(c, r['id'])
    if bildirim_onay:
        discussion.approval_notice(c, r, kim, v, r['surum'] + 1)
    bot_bildirim.onay_kuyruga(c, r, v)
    eski = json.dumps(dict(red, kt=r['kt']), ensure_ascii=False) if red else r['kt']
    db.denetim_yaz(c, kim, 'onayla' if v else 'onay_kaldir', r['proje'], r['anahtar'], eski, v, ip)


def _red_bildirimini_iptal(c, r):
    from . import bot_bildirim
    bot_bildirim.red_iptal(c, r)


# ---------------------------------------------------------------- red (2.6.3)
RED_NEDEN_SINIRI = 300


def red_uygula(c, r, v, kim, ip=None, sebep='', bildirim_onay=False):
    """2.6.3: kaydı reddetme (v=1) ya da reddi geri alma (v=0). Reddetme yalnız onay bekleyen kayıtta (kt=0, silindi=0, red=0)
    yapılır: onaylı kayıt için önce onay kaldırılır, silinmiş kayıt önce geri alınır. Reddi geri almak kaydı bekleyene döndürür ve
    red alanlarını temizler; silinmiş kayıtta önce silme geri alınır (400). Durum zaten buysa False döner (değişiklik yok). Neden (isteğe bağlı) 300 karaktere kırpılır."""
    from . import bot_bildirim
    _kilit(c, r, kim)
    v = 1 if v else 0
    if v:
        if r['silindi']:
            raise IslemHatasi(400, 'Silinen kayıt reddedilemez; önce geri alın.')
        if r['kt']:
            raise IslemHatasi(400, 'Onaylı kayıt reddedilemez; önce onayı kaldırın.')
    elif r['silindi'] and r['red']:
        # silme geri alınınca red korunur; silinmişken red'i kaldırmak bu kuralı dolaylı yoldan aşardı
        raise IslemHatasi(400, 'Silinen kaydın reddi geri alınamaz; önce geri alın.')
    if bool(r['red']) == bool(v):
        return False
    reason = db.metin_temizle(sebep or '', RED_NEDEN_SINIRI).strip() if v else ''
    an = db.simdi()
    eski = _red_bilgisi(r)
    if v:
        c.execute('UPDATE kayitlar SET red=1,red_kim=?,red_zaman=?,red_neden=?,surum=surum+1,guncelleme=? WHERE id=?',
                  (kim, an, reason or None, an, r['id']))
    else:
        c.execute('UPDATE kayitlar SET red=0,red_kim=NULL,red_zaman=NULL,red_neden=NULL,surum=surum+1,guncelleme=? WHERE id=?',
                  (an, r['id']))
    kayit_bildirimlerini_kapat(c, r['id'])
    if v:
        bot_bildirim.red_kuyruga(c, r, reason)
    else:
        bot_bildirim.red_iptal(c, r)
    if bildirim_onay:
        from . import discussion
        discussion.red_notice(c, r, kim, v, r['surum'] + 1, reason)
    db.denetim_yaz(c, kim, 'reddet' if v else 'red_kaldir', r['proje'], r['anahtar'],
                   json.dumps(eski, ensure_ascii=False) if eski else 0,
                   json.dumps({'red': 1, 'red_kim': kim, 'red_zaman': an, 'red_neden': reason or None}, ensure_ascii=False) if v else 0,
                   ip, hedef_turu='kayit', hedef_id=r['id'], aciklama=(reason or None) if v else None)  # red_kaldir: eski neden 'eski' JSON'unda
    return True


# ---------------------------------------------------------------- silme / geri alma
def silme_durumu(c, r, value, kim, ip=None, sebep=''):
    """Silinenlere taşıma (value=1) ya da geri alma (0). Durum zaten buysa False döner (değişiklik yok)."""
    from . import bot_bildirim
    _kilit(c, r, kim)
    if bool(r['silindi']) == bool(value):
        return False
    reason = db.metin_temizle(sebep or '', 300).strip()
    an = db.simdi()
    c.execute('UPDATE kayitlar SET silindi=?,silen=?,silme_zamani=?,surum=surum+1,guncelleme=? WHERE id=?',
              (value, kim if value else None, an if value else None, an, r['id']))
    kayit_bildirimlerini_kapat(c, r['id'])
    if value:
        bot_bildirim.silme_kuyruga(c, r, reason)
    db.denetim_yaz(c, kim, 'sil' if value else 'geri_al', r['proje'], r['anahtar'], r['silindi'], value, ip, aciklama=reason or None)
    return True


# ---------------------------------------------------------------- başka projeye taşıma
def _tasima_kuyruga(c, r, eski, yeni):
    """Telegram ile ekleyene '#N kaydın X projesinden Y projesine taşındı' notu (bot_giden kuyruğu; ağ yok)."""
    from . import bot_bildirim
    with bot_bildirim._Koruma(c):
        hedef = bot_bildirim.tg_hedef(r)
        if not hedef or not bot_bildirim.yeni_mi(r):
            return False
        chat_id, bot_id = hedef
        metin = '🔁 #%d kaydın %s projesinden %s projesine taşındı. Kayıt numarası ve görsel değişmedi.' % (
            int(r['id']), bot_bildirim._h(eski), bot_bildirim._h(yeni))
        bot_bildirim.kuyruga(c, chat_id, metin, 'tasima', int(r['id']), bot_id=bot_id)
        return True
    return False


def _sabit_gorsel_yollari(r, cozucu):
    """Eski OneDrive/Excel kayıtlarının görseli <kök>/<PROJE>/<ad> düzeninden bulunur; proje değişince bulunamazdı.
    Taşımadan önce çözülen yol gorsel_dosya'ya yazılır (yalnız kayıtlı yol çözülmüyorsa)."""
    if cozucu is None:
        return {}
    d = dict(r)
    out = {}
    for alan, ikinci in (('gorsel_dosya', False), ('gorsel2_dosya', True)):
        try:
            if d.get(alan) and cozucu._goreli_dosya(d.get(alan)):
                continue
            yol, kaynak = (cozucu.ikinci_dosya(d) if ikinci else cozucu.yerel_dosya(d))
        except Exception:
            continue
        if yol and kaynak == 'yerel':
            out[alan] = str(yol)
    return out


def kayit_tasi(c, r, hedef_proje, hedef_kategori_code, kim, sebep='', ip=None, cozucu=None, telegram=True, aciklama=None):
    """Kaydı başka projeye taşır. Kayıt numarası, anahtar, tarih, ilk görülme, onay ve görsel alanları korunur.
    Kategori hedef projenin etkin kataloğuna göre doğrulanır (ad + kod + mod birlikte). Eski projenin 'Yeni kanıt'
    bildirimleri kapanır; kayıt onay bekliyorsa hedef projenin onaycılarına yeniden bildirim gider.
    Dönüş: {'eski':..., 'yeni':..., 'telegram': bool}."""
    from . import katalog
    _kilit(c, r, kim)
    if r['silindi']:
        raise IslemHatasi(400, 'Silinen kayıt taşınamaz; önce geri alın.')
    hedef = str(hedef_proje or '').strip().upper()
    proje = katalog.get_project(c, hedef) if hedef else None
    if not proje or not proje.get('aktif'):
        raise IslemHatasi(400, 'Hedef proje bulunamadı ya da pasif; listeden etkin bir proje seçin.')
    if hedef == str(r['proje'] or '').upper():
        raise IslemHatasi(400, 'Kayıt zaten ' + hedef + ' projesinde.')
    kod = str(hedef_kategori_code or '').strip()
    if kod:
        kat = katalog_kategorisi(c, hedef, code=kod)
        if not kat:
            raise IslemHatasi(400, KATALOGDAN_SECILMELI + ' Seçilen kategori ' + hedef + ' projesinin kataloğunda yok ya da pasif; hedef projenin kategorilerinden birini seçin.')
    else:
        kat = katalog_kategorisi(c, hedef, code=r['kategori_code']) if r['kategori_code'] else None
        if not kat and r['kategori']:
            kat = katalog_kategorisi(c, hedef, etiket=r['kategori'])
        if not kat:
            raise IslemHatasi(400, 'Kaydın kategorisi (' + str(r['kategori'] or 'yok') + ') ' + hedef + ' projesinde tanımlı değil; hedef projenin kategorilerinden birini seçin.')
    sebep = db.metin_temizle(sebep or '', 500).strip()
    eski = {'proje': r['proje'], 'kategori': r['kategori'], 'kategori_code': r['kategori_code'], 'kategori_mode': r['kategori_mode']}
    yeni = {'proje': hedef, 'kategori': kat['label'], 'kategori_code': kat['code'], 'kategori_mode': kat['mode']}
    alanlar = dict(yeni)
    sabit = _sabit_gorsel_yollari(r, cozucu)
    alanlar.update(sabit)
    if r['soru_anlik_json']:
        try:
            snap = json.loads(r['soru_anlik_json'])
        except (ValueError, TypeError):
            snap = None
        if isinstance(snap, dict):
            if 'project' in snap:
                snap['project'] = hedef
            if 'category_code' in snap:
                snap['category_code'] = kat['code']
            alanlar['soru_anlik_json'] = json.dumps(snap, ensure_ascii=False, separators=(',', ':'))
    c.execute('UPDATE kayitlar SET ' + ','.join(k + '=?' for k in alanlar) + ',surum=surum+1,guncelleme=? WHERE id=?',
              (*alanlar.values(), db.simdi(), r['id']))
    # Eski projenin bildirimleri herkes için kapanır; bekleyen kayıt için hedef projenin onaycıları yeniden bildirim alır.
    kayit_bildirimlerini_kapat(c, r['id'])
    if not r['kt'] and not ('red' in r.keys() and r['red']):  # 2.6.3: reddedilmiş kayıt onay beklemez
        from . import yetki
        for user in c.execute('SELECT kullanici_adi,yetki FROM panel_kullanicilari WHERE aktif=1').fetchall():
            if yetki.izin(yetki.coz(user['yetki']), hedef, 'kt'):
                c.execute('DELETE FROM bildirimler WHERE kayit_id=? AND kullanici_adi=?', (r['id'], user['kullanici_adi']))
        db.bildirim_uret(c, r['id'])
    tg = _tasima_kuyruga(c, dict(r), r['proje'], hedef) if telegram else False
    kayit_yeni = dict(yeni, kt=r['kt'])
    if sabit:
        kayit_yeni['gorsel_sabitlendi'] = sorted(sabit)
    db.denetim_yaz(c, kim, 'proje_tasi', hedef, r['anahtar'], json.dumps(eski, ensure_ascii=False),
                   json.dumps(kayit_yeni, ensure_ascii=False), ip, hedef_turu='kayit', hedef_id=r['id'],
                   aciklama=(aciklama + (': ' + sebep if sebep else '')) if aciklama else (sebep or None))
    return {'eski': eski, 'yeni': yeni, 'telegram': tg}
