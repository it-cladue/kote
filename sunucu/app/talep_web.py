"""2.5.0 (B): düzeltme talepleri ve kaydı başka projeye taşıma — panel uçları.

Adresler (panel.py dosyanın sonunda kaydet(app, panel) ile bağlar):
  GET  /talepler                    Açık / Sonuçlanan / Benim sekmeleri (proje kullanıcıları yalnız "Benim")
  POST /kayit/<id>/talep            talep aç (kayıt projesinde oku + kt|duzenle|sil)
  POST /talep/<id>/geri-cek         açan kişi geri çeker
  POST /talep/<id>/uygula           süperadmin / sahip: istenen değişikliği uygular (tek transaction)
  POST /talep/<id>/reddet           süperadmin / sahip: not zorunlu
  POST /talep/<id>/yapildi          süperadmin / sahip: "Diğer" türü elle yapıldı
  POST /kayit/<id>/tasi             süperadmin / sahip: talep olmadan doğrudan taşıma
  GET  /talep/kategoriler.json      hedef projenin etkin kategorileri (taşıma formu)
Uçlar fetch ile çağrılınca JSON, form gönderimiyle çağrılınca bildirim (flash) + yönlendirme döner.
"""
import json

from flask import abort, current_app, flash, g, jsonify, redirect, render_template, request, url_for

from . import db, kayit_islem, katalog, talep, yetki

class _PanelVekili:
    """Panel modülüne erişim: isteğin uygulamasına kaydet() ile bağlanan modül (app.extensions). Servis 'python -m
    app.panel' ile __main__ olarak çalışınca ya da aynı süreçte panel ikinci kez yüklenince de doğru modül kullanılır."""

    def __getattr__(self, ad):
        return getattr(current_app.extensions['kanit_panel'], ad)


P = _PanelVekili()
SAYFA_SINIRI = 200


def _c():
    return P.baglanti()


def _kim():
    return g.k['kullanici_adi']


def _hata_yaniti(kod, mesaj, hedef=None, **ek):
    if P._json_bekleniyor():
        return jsonify(ok=False, hata=mesaj, kod=kod, **ek), kod
    flash(mesaj, 'hata')
    return redirect(hedef or _donus()), 303


def _tamam(mesaj, hedef=None, **ek):
    if P._json_bekleniyor():
        return jsonify(ok=True, mesaj=mesaj, damga=P._degisiklik_damgasi(), **ek)
    flash(mesaj)
    return redirect(hedef or _donus()), 303


def _donus(tid=None):
    sonraki = request.form.get('sonraki') or ''
    yol = P._guvenli_yol(sonraki) if sonraki else ''
    if yol and yol != '/':
        return yol
    return url_for('talepler', _anchor='talep-%d' % tid if tid else None)


def _gorunur(r):
    """Kayıt bu kullanıcıya gösterilebilir mi (okuma yetkisi + ONAYSIZ_GORUNUM=gizle kuralı)?"""
    if not r or not yetki.izin(g.yk, r['proje'], 'oku'):
        return False
    if P._onaysiz_modu() == 'gizle' and not yetki.izin(g.yk, r['proje'], 'kt') and (not r['kt'] or r['silindi']):
        return False
    return P._kayit_kapsamda(r)  # 2.5.6 (M): kategori kapsamı


def _proje_listesi(c, haric=None):
    return [dict(code=p['code'], label=p['label']) for p in katalog.list_projects(c, active_only=True) if p['code'] != haric]


def _kategori_listesi(c, proje):
    # 2.5.6 (M): kategori kapsamı olan proje kullanıcısına yalnız kapsamdaki kategoriler sunulur (süperadmin/sahip: hepsi).
    return [dict(code=k['code'], label=k['label']) for k in katalog.list_categories(c, project_code=proje, active_only=True)
            if yetki.kategori_izinli(g.yk, proje, k['label'])]


# ---------------------------------------------------------------- kayıt penceresi
def modal_bilgisi(c, r):
    """/kayit/<id> JSON'una eklenen alanlar: talep açma izni, kaydın talepleri, form seçenekleri."""
    yonetici = talep.yonetici_mi(g.yk)
    acabilir = talep.acabilir_mi(g.yk, r['proje']) and not r['silindi']
    out = dict(talep_olur=bool(acabilir), talep_yonetici=bool(yonetici), tasima_olur=bool(yonetici and not r['silindi']))
    out['talepler'] = [dict(id=t['id'], tur=t['tur'], tur_adi=t['tur_adi'], durum=t['durum'], durum_adi=t['durum_adi'],
                            acan=t['acan'], acilis=t['acilis'], ozet=t['ozet'], uygulanan_ozet=t['uygulanan_ozet'], sebep=t['sebep'], cozen=t['cozen'],
                            cozum_zamani=t['cozum_zamani'], cozum_notu=t['cozum_notu'], benim=t['acan'] == _kim())
                       for t in talep.kayit_talepleri(c, r['id'])]
    if acabilir or yonetici:
        out['talep_turleri'] = [dict(kod=k, ad=v, aciklama=talep.TUR_ACIKLAMALARI[k]) for k, v in talep.TURLER.items()]
        out['talep_projeler'] = _proje_listesi(c, haric=r['proje'])
        out['talep_kategoriler'] = _kategori_listesi(c, r['proje'])
        out['talep_hostlari'] = list(P.EKLEME_HOSTLARI)
    return out


# ---------------------------------------------------------------- açma / geri çekme
def kayit_talep_ac(kid):
    c = _c()
    r = P._kayit_al(kid, 'oku')
    if not talep.acabilir_mi(g.yk, r['proje']):
        return _hata_yaniti(403, 'Düzeltme talebi açmak için bu kaydın projesinde (%s) onay, düzenleme ya da silme yetkiniz olmalı.' % r['proje'])
    tur = str(request.form.get('tur') or '').strip()
    if tur == 'kategori' and yetki.kapsamli_mi(g.yk):
        # 2.5.6 (M): kategori kapsamı olan kişi kaydı kapsamı dışındaki bir kategoriye çevirme talebi açamaz.
        kod = str(request.form.get('kategori_code') or '').strip().lower()
        if kod and not any(str(k['code']).lower() == kod for k in _kategori_listesi(c, r['proje'])):
            return _hata_yaniti(403, 'Bu kategori sizin kategori yetkinizin dışında; listeden seçin.')
    try:
        t = talep.ac(c, r, tur, request.form, _kim(), P.ip(), link_dogrula=P._ekleme_linki, asil_gorunur=_gorunur)
    except talep.TalepHatasi as hata:
        return _hata_yaniti(hata.kod, hata.mesaj)
    return _tamam('Talep #%d açıldı (%s). Süperadmin sonuçlandırınca bildirim alacaksınız.' % (t['id'], t['tur_adi']), talep=t['id'])


def talep_geri_cek(tid):
    try:
        t = talep.geri_cek(_c(), tid, _kim(), P.ip())
    except talep.TalepHatasi as hata:
        return _hata_yaniti(hata.kod, hata.mesaj)
    return _tamam('Talep #%d geri çekildi.' % t['id'], talep=t['id'])


# ---------------------------------------------------------------- çözüm (süperadmin / sahip)
def _form(ad, varsayilan=''):
    v = request.form.get(ad)
    return varsayilan if v is None else v


def _uygula_tur(c, t, r):
    """Talep türüne göre kayıt yardımcısını çalıştırır; dönüş: uygulanan değişiklik özeti."""
    kim, ip_ = _kim(), P.ip()
    ist = t['istenen']
    aciklama = 'Talep #%d' % t['id']
    tur = t['tur']
    if tur == 'proje_tasi':
        hedef = _form('hedef_proje', ist.get('proje') or '')
        kod = _form('hedef_kategori', ist.get('kategori_code') or '')
        sonuc = kayit_islem.kayit_tasi(c, r, hedef, kod, kim, t['sebep'], ip_, cozucu=P.COZUCU,
                                       telegram=request.form.get('telegram') == '1', aciklama=aciklama)
        return dict(proje=sonuc['yeni']['proje'], eski_proje=sonuc['eski']['proje'], kategori=sonuc['yeni']['kategori'],
                    kategori_code=sonuc['yeni']['kategori_code'], telegram=sonuc['telegram'])
    if tur == 'kategori':
        yeni = kayit_islem.kategori_duzelt(c, r, _form('kategori_code', ist.get('kategori_code') or ''), kim, ip_, aciklama=aciklama)
        return dict(kategori=yeni.get('kategori') or r['kategori'], kategori_code=yeni.get('kategori_code') or r['kategori_code'],
                    degisti=bool(yeni))
    if tur == 'bilgi':
        degerler = {k: _form(k, v) for k, v in (ist.get('alanlar') or {}).items() if k in kayit_islem.BILGI_ALANLARI}
        vals = kayit_islem.duzenle(c, r, degerler, kim, ip_, aciklama=aciklama)
        return dict(alanlar={k: v for k, v in vals.items() if k in kayit_islem.BILGI_ALANLARI}, degerler=degerler, degisti=bool(vals))
    if tur == 'mukerrer':
        asil = ist.get('asil_kayit_id')
        degisti = kayit_islem.silme_durumu(c, r, 1, kim, ip_, 'Talep #%d: mükerrer kayıt (asıl kayıt #%s)' % (t['id'], asil))
        return dict(silindi=True, asil_kayit_id=asil, degisti=degisti)
    if tur == 'gorsel':
        alan = 'gorsel2' if _form('gorsel_alan', ist.get('alan') or 'link') == 'gorsel2' else 'link'
        sonuc, hata = P._ekleme_linki(_form('yeni_link', ist.get('link') or ''), True)
        if hata:
            raise kayit_islem.IslemHatasi(400, hata)
        yeni = kayit_islem.gorsel_link_degistir(c, r, sonuc[0], sonuc[1], alan, kim, ip_, aciklama=aciklama)
        if 'link' in yeni:
            alan = 'link'  # 2.5.4 (K1): görselsiz kayda istenen "2. görsel" ana görsel olarak yazıldı
        return dict(alan=alan, link=sonuc[0], degisti=bool(yeni))
    if tur == 'sil':
        degisti = kayit_islem.silme_durumu(c, r, 1, kim, ip_, 'Talep #%d: %s' % (t['id'], t['sebep']))
        return dict(silindi=True, degisti=degisti)
    raise kayit_islem.IslemHatasi(400, '"Diğer" türündeki talep elle yapılır; düzeltmeyi yapıp "Yapıldı" düğmesine basın.')


def _cozum(tid, islem):
    c = _c()
    if not talep.getir(c, tid):
        return _hata_yaniti(404, 'Talep bulunamadı.')
    notu = db.metin_temizle(request.form.get('not') or '', talep.NOT_SINIRI).strip()
    try:
        with db.transaction(c):
            t = talep.getir(c, tid)
            if t['durum'] != 'acik':
                raise talep.TalepHatasi(409, 'Bu talep az önce sonuçlandırıldı (%s); sayfayı yenileyin.' % t['durum_adi'])
            if islem == 'reddet':
                if not notu:
                    raise talep.TalepHatasi(400, 'Reddederken kısa bir not yazın; talebi açan kişi bu notu görür.')
                talep.sonuclandir(c, t, 'reddedildi', _kim(), notu, None, P.ip())
                mesaj = 'Talep #%d reddedildi.' % t['id']
            elif islem == 'yapildi':
                if t['tur'] != 'diger':
                    raise talep.TalepHatasi(400, 'Bu tür için "Uygula" düğmesini kullanın; "Yapıldı" yalnız "Diğer" talepleri içindir.')
                talep.sonuclandir(c, t, 'yapildi', _kim(), notu, {'elle': True}, P.ip())
                mesaj = 'Talep #%d yapıldı olarak kapatıldı.' % t['id']
            else:
                r = c.execute('SELECT * FROM kayitlar WHERE id=?', (t['kayit_id'],)).fetchone()
                if not r:
                    raise talep.TalepHatasi(404, 'Talebin kaydı bulunamadı.')
                v = request.form.get('surum')
                if v is not None and v != '' and str(r['surum']) != str(v):
                    raise talep.TalepHatasi(409, 'Kayıt #%d bu sayfa açıldıktan sonra değişti; sayfayı yenileyip yeniden bakın.' % r['id'])
                uygulanan = _uygula_tur(c, t, r)
                talep.sonuclandir(c, t, 'yapildi', _kim(), notu, uygulanan, P.ip())
                mesaj = 'Talep #%d uygulandı.' % t['id']
            db.degisti(c)
    except talep.TalepHatasi as hata:
        return _hata_yaniti(hata.kod, hata.mesaj, _donus(tid))
    except kayit_islem.IslemHatasi as hata:  # 2.5.1 (G): inceleme kilidi 409 'kilit' bilgisini de taşır
        return _hata_yaniti(hata.kod, hata.mesaj, _donus(tid), **hata.ek)
    return _tamam(mesaj, _donus(tid), talep=tid)


def talep_uygula(tid):
    return _cozum(tid, 'uygula')


def talep_reddet(tid):
    return _cozum(tid, 'reddet')


def talep_yapildi(tid):
    return _cozum(tid, 'yapildi')


def kayit_tasi(kid):
    """Süperadmin / sahip: kaydı talep olmadan başka projeye taşır (kayıt penceresindeki 'Projeye taşı')."""
    c = _c()
    try:
        with db.transaction(c):
            r = P._kayit_al(kid, 'oku')
            P.version_check(r)
            sonuc = kayit_islem.kayit_tasi(c, r, request.form.get('hedef_proje'), request.form.get('hedef_kategori'), _kim(),
                                           request.form.get('sebep') or '', P.ip(), cozucu=P.COZUCU,
                                           telegram=request.form.get('telegram', '1') == '1')
            db.degisti(c)
    except kayit_islem.IslemHatasi as hata:
        return _hata_yaniti(hata.kod, hata.mesaj, **hata.ek)
    return _tamam('Kayıt #%d %s projesinden %s projesine taşındı.' % (kid, sonuc['eski']['proje'], sonuc['yeni']['proje']),
                  proje=sonuc['yeni']['proje'], telegram=sonuc['telegram'])


def talep_kategorileri():
    """Taşıma talebi / taşıma formunun "Doğru kategori" listesi (2.5.2: kapsamlı).
    - Süperadmin / sahip (talepleri çözen): her etkin projenin listesi.
    - Talep açabilen proje kullanıcısı: okuma yetkisi olduğu projelerin listesi. Göremediği bir projenin listesi yalnız
      ?kayit=<id> ile, o kayıt için "Projeyi değiştir" talebi açabiliyorsa (kaydın projesinde talep yetkisi, kayıt silinmemiş,
      hedef kaydın kendi projesi değil) verilir: formun gerçekten ihtiyaç duyduğu tek liste budur.
    - Öbür durumlar (hiçbir projede talep açamayan görüntüleyici, kayıtsız / uygunsuz kapsam dışı istek): 403.
    Bilinmeyen ya da pasif proje: boş liste (talep açabilen için)."""
    yonetici = talep.yonetici_mi(g.yk)
    if not yonetici and not any(talep.acabilir_mi(g.yk, p) for p in P._allowed()):
        abort(403)
    proje = str(request.args.get('proje') or '').strip().upper()
    c = _c()
    bilgi = katalog.get_project(c, proje) if proje else None
    if not bilgi or not bilgi.get('aktif'):
        return jsonify(proje=proje, kategoriler=[])
    if not yonetici and not yetki.izin(g.yk, proje, 'oku'):
        kid = str(request.args.get('kayit') or '').strip()
        if not (kid.isascii() and kid.isdigit() and len(kid) <= 18):
            abort(403)
        r = P._kayit_al(int(kid), 'oku')
        if r['silindi'] or not talep.acabilir_mi(g.yk, r['proje']) or str(r['proje'] or '').upper() == proje:
            abort(403)
    return jsonify(proje=proje, kategoriler=_kategori_listesi(c, proje))


# ---------------------------------------------------------------- liste sayfası
SEKMELER = (('acik', 'Açık'), ('sonuclanan', 'Sonuçlanan'), ('benim', 'Benim taleplerim'))


def talepler():
    c = _c()
    yonetici = talep.yonetici_mi(g.yk)
    sekme = request.args.get('sekme') or ('acik' if yonetici else 'benim')
    if sekme not in dict(SEKMELER) or (not yonetici and sekme != 'benim'):
        sekme = 'benim'
    tur = request.args.get('tur') or ''
    if tur and tur not in talep.TURLER:
        tur = ''
    kosul = {'acik': "t.durum='acik'", 'sonuclanan': "t.durum<>'acik'", 'benim': 't.acan=?'}[sekme]
    params = [_kim()] if sekme == 'benim' else []
    if tur:
        kosul += ' AND t.tur=?'
        params.append(tur)
    sira = {'acik': 't.id ASC', 'sonuclanan': 'COALESCE(t.cozum_zamani,t.acilis) DESC,t.id DESC', 'benim': 't.id DESC'}[sekme]
    rows = c.execute('SELECT t.*,k.proje k_proje,k.personel k_personel,k.kategori k_kategori,k.kategori_code k_kategori_code,'
                     'k.kt k_kt,k.silindi k_silindi,k.surum k_surum,k.gorsel_dosya k_gorsel_dosya,k.link k_link,k.uye_id k_uye_id,'
                     'k.ana_uye_id k_ana_uye_id,k.lead_id k_lead_id,k.tip k_tip,k.gorsel2 k_gorsel2 '
                     'FROM talepler t LEFT JOIN kayitlar k ON k.id=t.kayit_id WHERE ' + kosul + ' ORDER BY ' + sira + ' LIMIT ?',
                     [*params, SAYFA_SINIRI]).fetchall()
    sayilar = {'acik': 0, 'sonuclanan': 0, 'benim': 0}
    if yonetici:
        for row in c.execute("SELECT durum='acik' acik,COUNT(*) n FROM talepler GROUP BY durum='acik'"):
            sayilar['acik' if row['acik'] else 'sonuclanan'] += row['n']
    sayilar['benim'] = c.execute('SELECT COUNT(*) FROM talepler WHERE acan=?', (_kim(),)).fetchone()[0]
    liste = []
    kategori_onbellek = {}

    def kategoriler(p):
        if p not in kategori_onbellek:
            kategori_onbellek[p] = _kategori_listesi(c, p)
        return kategori_onbellek[p]
    projeler = _proje_listesi(c)
    for row in rows:
        t = talep.satir(row)
        kayit = None
        if row['k_proje'] is not None:
            kayit = dict(id=row['kayit_id'], proje=row['k_proje'], kt=row['k_kt'], silindi=row['k_silindi'], surum=row['k_surum'],
                         kategori=row['k_kategori'], kategori_code=row['k_kategori_code'])
        gorunur = bool(kayit) and (yonetici or _gorunur(kayit))
        t['kayit'] = kayit
        t['gorunur'] = gorunur
        if gorunur:
            kayit.update(personel=row['k_personel'], kategori=row['k_kategori'], uye_id=row['k_uye_id'],
                         ana_uye_id=row['k_ana_uye_id'], lead_id=row['k_lead_id'], tip=row['k_tip'])
            t['kucuk'] = url_for('kucuk_goster', kid=row['kayit_id']) if (row['k_gorsel_dosya'] or row['k_link'] or row['k_gorsel2']) and yetki.izin(g.yk, row['k_proje'], 'gorsel') else None
            t['kayit_url'] = url_for('kayitlar', durum='hepsi', ac=row['kayit_id'])
            t['degisti'] = row['k_surum'] is not None and t['kayit_surum'] is not None and int(row['k_surum']) != int(t['kayit_surum'])
        t['yas'] = P.bekleme_etiketi(talep.yas_saniye(t))
        if yonetici and t['durum'] == 'acik' and kayit:
            hedef = t['istenen'].get('proje') or ''
            t['form'] = dict(projeler=[p for p in projeler if p['code'] != kayit['proje']],
                             hedef_kategoriler=kategoriler(hedef) if hedef else [],
                             kategoriler=kategoriler(kayit['proje']))
        liste.append(t)
    return render_template('talepler.html', talepler=liste, sekme=sekme, sekmeler=SEKMELER, sayilar=sayilar, yonetici=yonetici,
                           tur=tur, turler=talep.TURLER, bilgi_adlari=talep.BILGI_ADLARI,
                           talep_acabilir=yonetici or _talep_acabilir())


def _talep_acabilir():
    """2.6.0-S3 (S3-01): hesap erişebildiği projelerin en az birinde düzeltme talebi açabilir mi (onay, düzenleme ya da silme)?"""
    return any(talep.acabilir_mi(g.yk, p) for p in P._allowed())


def taleplerim_menu():
    """2.6.0-S3 (S3-01): proje kullanıcısının üst menüsündeki 'Taleplerim' bağlantısı: talep açabilen ya da daha önce açtığı
    talebi olan (yetkisi sonradan daraltılmış) proje kullanıcısında görünür. Süperadmin / sahip Yönetim menüsünü kullanır."""
    if not g.get('k') or g.get('iki_adim_kilit') or talep.yonetici_mi(g.get('yk')):
        return False
    # 2.6.0-S3 (inceleme): base.html her çizimde çağırır; yetki taraması ve sorgu istek başına bir kez (g üzerinde tutulur).
    onbellek = g.get('_taleplerim_menu')
    if onbellek is not None:
        return onbellek
    try:
        sonuc = bool(_talep_acabilir()) or _c().execute(
            'SELECT 1 FROM talepler WHERE acan=? LIMIT 1', (_kim(),)).fetchone() is not None
    except Exception:
        sonuc = False
    g._taleplerim_menu = sonuc
    return sonuc


# ---------------------------------------------------------------- kayıt
def kaydet(app, panel):
    """Uçları uygulamaya bağlar, işlem adlarını ve başlık sayacını ekler."""
    app.extensions['kanit_panel'] = panel
    giris, admin = panel.giris_gerekli, panel.admin_gerekli
    for yol, ad, islev, sarmal, yontem in (
            ('/talepler', 'talepler', talepler, giris, ['GET']),
            ('/kayit/<int:kid>/talep', 'kayit_talep_ac', kayit_talep_ac, giris, ['POST']),
            ('/talep/<int:tid>/geri-cek', 'talep_geri_cek', talep_geri_cek, giris, ['POST']),
            ('/talep/<int:tid>/uygula', 'talep_uygula', talep_uygula, admin, ['POST']),
            ('/talep/<int:tid>/reddet', 'talep_reddet', talep_reddet, admin, ['POST']),
            ('/talep/<int:tid>/yapildi', 'talep_yapildi', talep_yapildi, admin, ['POST']),
            ('/kayit/<int:kid>/tasi', 'kayit_tasi', kayit_tasi, admin, ['POST']),
            ('/talep/kategoriler.json', 'talep_kategorileri', talep_kategorileri, giris, ['GET'])):
        app.add_url_rule(yol, ad, sarmal(islev), methods=yontem)
    panel.ISLEM_ADLARI.update(talep.ISLEM_ADLARI)
    panel.DENETIM_ADLARI.update(talep.DENETIM_ADLARI)
    panel.BILDIRIM_TUR_ADLARI['talep'] = 'Düzeltme talebi'

    @app.context_processor
    def _talep_baglami():
        sayi = 0
        if g.get('k') and talep.yonetici_mi(g.get('yk')) and not g.get('iki_adim_kilit'):
            try:
                sayi = talep.acik_sayisi(panel.baglanti())
            except Exception:
                sayi = 0
        return dict(talep_acik=sayi, taleplerim_menu=taleplerim_menu)


def bildirim_hedefi(olay):
    """'talep:<id>:acik' → /talepler?sekme=acik#talep-<id>; 'talep:<id>:sonuc' → Benim sekmesi."""
    parca = str(olay or '').split(':')
    if len(parca) < 2 or not parca[1].isdigit():
        return url_for('talepler')
    sekme = 'acik' if parca[-1] == 'acik' else 'benim'
    return url_for('talepler', sekme=sekme, _anchor='talep-' + parca[1])


def json_sayaci():
    """/bildirim.json için: süperadmin / sahip için açık talep sayısı (diğerleri için 0)."""
    if not talep.yonetici_mi(g.get('yk')):
        return 0
    try:
        return talep.acik_sayisi(_c())
    except Exception:
        return 0
