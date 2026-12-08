/* Kanıt Paneli 2.5.0 (D) — Bekleyen onaylar sayfası.
   - Satırda Onayla: POST /kayit/<id>/kt (sürüm denetimli); satır kalkar, "Geri al" bildirimi onayı geri alır.
   - Aç: Kayıtlar sayfasıyla aynı kayıt penceresi (Panel.kayitSayfasi); pencereden onaylanan satır da kalkar.
   - Toplu onay (proje ya da bant; yalnız sayfadaki satırlar): sayfa içi onay çubuğu → POST /kayitlar/toplu-kt (300'lük parçalar, sürüm denetimi), "Geri al".
   - 2.5.1 (G): kaydı başkası inceliyorsa (inceleme kilidi) satır onayı 409 alır ve sunucunun iletisi gösterilir; toplu onay o satırları
     atlar ve "N kayıt başkası incelediği için atlandı (adlar)" yazar.
   - 2.6.3: satırda Reddet: aynı onay çubuğu neden alanıyla açılır → POST /kayit/<id>/red; satır kalkar, "Geri al" reddi geri alır.
     Toplu red yoktur.
   - Süzgeçler (bant, proje, kategori) bu tarayıcıda kullanıcı başına hatırlanır: localStorage 'kp.bekleyen.<kullanıcı>'.
     Adresteki ?bant= / ?proje= / ?kategori= kayıtlı seçimin önüne geçer; bant=en_eski en eski dolu bandı seçer. */
(function () {
  'use strict';
  var sayfa = document.getElementById('bekleyen-sayfa');
  /* "Sonuçları yenile" sonuç alanını yenisiyle değiştirir: kök her seferinde yeniden alınır. */
  function kokAl() { return document.getElementById('kayit-sonuclari'); }
  if (!sayfa || !kokAl() || !window.Panel) return;
  var P = window.Panel, PARCA = 300, BANTLAR = ['7+', '3-6', '1-2', 'bugun'];
  var BANT_ADI = {'7+': '7+ gün', '3-6': '3–6 gün', '1-2': '1–2 gün', 'bugun': 'Son 24 saat'};  // 2.6.0-S2 (S2-04)
  var anahtar = sayfa.getAttribute('data-suzgec-anahtar') || ('kp.bekleyen.' + (window.PANEL_KULLANICI || ''));
  var secProje = document.getElementById('bo-proje'), secKategori = document.getElementById('bo-kategori');
  var temizleDugme = document.getElementById('bo-temizle');
  var cubuk = document.getElementById('bo-onay-cubugu'), cubukMetin = document.getElementById('bo-onay-metin');
  var evet = document.getElementById('bo-onay-evet'), vazgec = document.getElementById('bo-onay-vazgec');
  var sebepAlan = cubuk ? cubuk.querySelector('.bo-onay-sebep') : null, sebepGirdi = document.getElementById('bo-onay-sebep');  /* 2.6.3 */
  var suzgec = {bant: '', proje: '', kategori: ''}, bekleyenIslem = null, mesgul = false;

  /* Sayfaya sığmayan bekleyenler (proje × bant başına en eski GRUP_SINIRI kayıt gösterilir): [{p, b, k, n}].
     Sayılar DOM satırlarına bunlar eklenerek hesaplanır; böylece çipler, başlıklar ve menü ana sayfa kartıyla aynı toplamı gösterir.
     Değer #kayit-sonuclari üzerindedir ve guncelle() her çalıştığında o anki kökten yeniden okunur: "Sonuçları yenile" yeni satırlarla
     birlikte yeni sayıları da getirir (eski sayılar yeni satırlara eklenmez). */
  var gosterilmeyen = [];
  function gosterilmeyenOku() {
    var g = [];
    try { g = JSON.parse(kokAl().getAttribute('data-gosterilmeyen') || '[]') || []; } catch (_) { g = []; }
    gosterilmeyen = Array.isArray(g) ? g : [];
  }
  function gmUyar(x, haric) {
    if (haric !== 'proje' && suzgec.proje && x.p !== suzgec.proje) return false;
    if (haric !== 'kategori' && suzgec.kategori && x.k !== suzgec.kategori) return false;
    if (haric !== 'bant' && suzgec.bant && x.b !== suzgec.bant) return false;
    return true;
  }
  function gmSay(f) { var n = 0; gosterilmeyen.forEach(function (x) { if (f(x)) n += x.n; }); return n; }

  function satirlar() { return Array.prototype.slice.call(kokAl().querySelectorAll('.bo-satir[data-id]')); }
  function onaylandi(li) { return li.classList.contains('cikarildi'); }
  function uyar(li, haric) {
    if (onaylandi(li)) return false;
    if (haric !== 'proje' && suzgec.proje && li.getAttribute('data-proje') !== suzgec.proje) return false;
    if (haric !== 'kategori' && suzgec.kategori && li.getAttribute('data-kategori') !== suzgec.kategori) return false;
    if (haric !== 'bant' && suzgec.bant && li.getAttribute('data-bant') !== suzgec.bant) return false;
    return true;
  }

  /* ---- süzgeçler: oku / yaz (localStorage erişimi her zaman try/catch içinde) ---- */
  function kayitliOku() { try { return JSON.parse(localStorage.getItem(anahtar) || 'null') || {}; } catch (_) { return {}; } }
  function kaydet() { try { localStorage.setItem(anahtar, JSON.stringify(suzgec)); } catch (_) {} }
  function secenekVar(sel, v) { return !v || !sel || Array.prototype.some.call(sel.options, function (o) { return o.value === v; }); }
  /* 2.5.1 (H): eski kayıtlı/adresteki kategori ('BTAGSZ', 'Manuel kayıt') değer ya da ada harf duyarsız eşlenir; yoksa ''. */
  function secenekBul(sel, v) {
    if (secenekVar(sel, v)) return v;
    var a = String(v).toLocaleLowerCase('tr'), o = Array.prototype.filter.call(sel.options, function (x) { return x.value && (x.value.toLocaleLowerCase('tr') === a || x.textContent.trim().toLocaleLowerCase('tr') === a); })[0];
    return o ? o.value : '';
  }
  function baslangic() {
    var k = kayitliOku(), q = new URLSearchParams(window.location.search), adres = false;
    ['bant', 'proje', 'kategori'].forEach(function (ad) {
      if (q.has(ad)) { suzgec[ad] = q.get(ad) || ''; adres = true; } else if (typeof k[ad] === 'string') suzgec[ad] = k[ad];
    });
    if (suzgec.bant === 'en_eski') {
      var ilk = BANTLAR.filter(function (b) { return satirlar().some(function (li) { suzgec.bant = b; var u = uyar(li); suzgec.bant = 'en_eski'; return u; }); })[0];
      suzgec.bant = ilk || '';
    }
    if (BANTLAR.indexOf(suzgec.bant) < 0) suzgec.bant = '';
    if (!secenekVar(secProje, suzgec.proje)) suzgec.proje = '';
    suzgec.kategori = secenekBul(secKategori, suzgec.kategori);
    if (adres) kaydet();
  }

  /* ---- sayıları ve görünürlüğü yeniden hesapla ---- */
  function yaz(el, v) { if (el && el.textContent !== String(v)) el.textContent = v; }
  function guncelle() {
    gosterilmeyenOku();
    var hepsi = satirlar(), kalan = hepsi.filter(function (li) { return !onaylandi(li); });
    /* bant çipleri: proje/kategori süzgecine göre */
    var bs = {toplam: 0}; BANTLAR.forEach(function (b) { bs[b] = 0; });
    hepsi.forEach(function (li) { if (uyar(li, 'bant')) { bs.toplam++; bs[li.getAttribute('data-bant')]++; } });
    gosterilmeyen.forEach(function (x) { if (gmUyar(x, 'bant') && bs[x.b] !== undefined) { bs.toplam += x.n; bs[x.b] += x.n; } });
    var gmToplam = gmSay(function () { return true; });
    Object.keys(bs).forEach(function (k) { yaz(sayfa.querySelector('[data-bo-sayi="' + k + '"]'), bs[k]); });
    Array.prototype.forEach.call(sayfa.querySelectorAll('[data-bo-bant-sec]'), function (b) {
      var kod = b.getAttribute('data-bo-bant-sec'); b.setAttribute('aria-pressed', String(kod === suzgec.bant));
      b.classList.toggle('bos', !!kod && !bs[kod]);
    });
    if (secProje) secProje.value = suzgec.proje; if (secKategori) secKategori.value = suzgec.kategori;
    if (temizleDugme) temizleDugme.classList.toggle('gizli', !(suzgec.bant || suzgec.proje || suzgec.kategori));
    var gorunen = 0;
    hepsi.forEach(function (li) { var u = uyar(li); li.classList.toggle('bo-gizli', !u && !onaylandi(li)); if (u) gorunen++; });
    gorunen += gmSay(function (x) { return gmUyar(x); });
    Array.prototype.forEach.call(kokAl().querySelectorAll('.bo-proje'), function (sec) {
      var p = sec.getAttribute('data-bo-proje'), n = 0, toplam = 0, hepsiN = 0;
      Array.prototype.forEach.call(sec.querySelectorAll('.bo-bant'), function (bd) {
        var b = bd.getAttribute('data-bo-bant'), m = 0;
        Array.prototype.forEach.call(bd.querySelectorAll('.bo-satir'), function (li) { if (uyar(li)) m++; });
        var e = gmSay(function (x) { return x.p === p && x.b === b && gmUyar(x); });
        yaz(bd.querySelector('[data-bo-bant-sayi]'), m + e); bd.classList.toggle('gizli', !(m + e)); n += m; hepsiN += m + e;
      });
      kalan.forEach(function (li) { if (li.getAttribute('data-proje') === p) toplam++; });
      toplam += gmSay(function (x) { return x.p === p; });
      yaz(sec.querySelector('[data-bo-proje-sayi]'), toplam);
      yaz(sec.querySelector('[data-bo-toplu-sayi]'), n);  /* toplu onay yalnız sayfadaki satırları onaylar */
      sec.classList.toggle('gizli', !hepsiN);
    });
    var bos = document.getElementById('bo-bos'), sbos = document.getElementById('bo-suzgec-bos');
    var kalanN = kalan.length + gmToplam;
    if (bos) bos.classList.toggle('gizli', kalanN > 0);
    if (sbos) sbos.classList.toggle('gizli', !(kalanN > 0 && gorunen === 0));
    var menu = document.querySelector('[data-bekleyen-menu-sayi]'); if (menu) yaz(menu, kalanN);
  }
  function suzgecDegisti() { kaydet(); kapatCubuk(); guncelle(); }

  sayfa.addEventListener('click', function (e) {
    var t = e.target; if (!t || !t.closest) return;
    var b = t.closest('[data-bo-bant-sec]');
    if (b) { var kod = b.getAttribute('data-bo-bant-sec'); suzgec.bant = (suzgec.bant === kod) ? '' : kod; suzgecDegisti(); return; }
    if (t.closest('#bo-temizle,[data-bo-temizle]')) { suzgec = {bant: '', proje: '', kategori: ''}; suzgecDegisti(); return; }
    var o = t.closest('[data-bo-onayla]'); if (o) { e.preventDefault(); e.stopPropagation(); tekOnay(o.closest('.bo-satir'), o); return; }
    var rd = t.closest('[data-bo-reddet]'); if (rd) { e.preventDefault(); e.stopPropagation(); redSor(rd.closest('.bo-satir'), rd); return; }
    var tp = t.closest('[data-bo-toplu]'); if (tp) { e.preventDefault(); e.stopPropagation(); topluSor(tp); return; }
  }, true);
  if (secProje) secProje.addEventListener('change', function () { suzgec.proje = secProje.value; suzgecDegisti(); });
  if (secKategori) secKategori.addEventListener('change', function () { suzgec.kategori = secKategori.value; suzgecDegisti(); });

  /* ---- tek kayıt ---- */
  function surum(li) { return +li.getAttribute('data-surum') || 0; }
  function kaldir(li) { li.classList.add('cikarildi'); li.setAttribute('data-kt', '1'); }
  function geriKoy(li) { li.classList.remove('cikarildi'); li.setAttribute('data-kt', '0'); }
  /* Kendi işlemimiz "Yeni kayıt veya değişiklik var" şeridini açmasın (Panel.kayitSayfasi damgayı bilsin). */
  function kendi(r) { try { document.dispatchEvent(new CustomEvent('kp:kendi-islem', {detail: r || {}})); } catch (_) {} }
  function hata(e) { if (P.oturumKontrol && P.oturumKontrol(e)) return; P.toast(e.message || 'İşlem yapılamadı.', true); }
  function tekOnay(li, dugme) {
    if (!li || mesgul || onaylandi(li)) return;
    var id = li.getAttribute('data-id'), s = surum(li); dugme.disabled = true;
    P.kayitPost('/kayit/' + id + '/kt', {deger: '1', surum: s}).then(function (r) {
      if (!r.ok) throw new Error(r.hata || 'Onaylanamadı.');
      kendi(r); li.setAttribute('data-surum', s + 1); kaldir(li); guncelle(); P.zilYenile();
      P.toastGeriAl('Kayıt #' + id + ' onaylandı.', 'Geri al', function () { tekGeriAl(li); }, 8000);
    }).catch(function (e) {
      if (e.status === 409 && e.veri && e.veri.kilit) { kilitRozeti(li, e.veri.kilit); P.toast(e.message, true); return; }  /* 2.5.1 (G): başkası inceliyor */
      if (e.status === 409) { P.toast('Kayıt #' + id + ' bu arada değişmiş; sayfayı yenileyin.', true); return; } hata(e); })
      .then(function () { dugme.disabled = false; });
  }
  /* 2.5.1 (G): satırda "🔒 <ad> inceliyor" rozeti (sunucu sayfayı çizerken koyar; 409 yanıtında burada eklenir). */
  function kilitRozeti(li, k) {
    if (!li || !k) return; var ad = k.ad || k.kullanici_adi || 'başka biri';
    var r = li.querySelector('.kilit-rozet'), yer = li.querySelector('.bo-bilgi');
    if (!r && yer) { var kap = document.createElement('span'); kap.className = 'bo-kilit'; r = document.createElement('span'); r.className = 'kilit-rozet'; kap.appendChild(r); yer.appendChild(kap); }
    if (r) { r.textContent = '🔒 ' + ad + ' inceliyor'; r.setAttribute('data-kilit-kim', ad); r.title = 'Bu kaydı şu an ' + ad + ' inceliyor; bitince onaylayabilirsiniz'; }
    li.setAttribute('data-kilit-kim', ad);
    var o = li.querySelector('[data-bo-onayla]'); if (o) { o.classList.add('kilitli'); o.title = 'Bu kaydı şu an ' + ad + ' inceliyor; bitince onaylayabilirsiniz'; }
  }
  function tekGeriAl(li) {
    var id = li.getAttribute('data-id'), s = surum(li);
    P.kayitPost('/kayit/' + id + '/kt', {deger: '0', surum: s}).then(function (r) {
      if (!r.ok) throw new Error(r.hata || 'Onay geri alınamadı.');
      kendi(r); li.setAttribute('data-surum', s + 1); geriKoy(li); guncelle(); P.zilYenile();
      P.toast('Onay geri alındı; kayıt #' + id + ' yeniden bekliyor.');
    }).catch(hata);
  }

  /* ---- 2.6.3: tek kayıt Reddet (neden alanlı onay çubuğu; toplu red yok) ---- */
  function cubukBicim(red) {
    cubuk.classList.toggle('red', !!red);
    if (sebepAlan) sebepAlan.classList.toggle('gizli', !red);
    if (sebepGirdi) sebepGirdi.value = '';
    evet.textContent = red ? 'Evet, reddet' : 'Evet, onayla'; evet.className = 'btn ' + (red ? 'uyari' : 'basari');
  }
  function redSor(li, dugme) {
    if (!li || mesgul || onaylandi(li)) return;
    bekleyenIslem = {red: true, li: li, dugme: dugme};
    cubukBicim(true);
    cubukMetin.textContent = 'Kayıt #' + li.getAttribute('data-id') + ' reddedilecek: onay bekleyenlerden çıkar, "Reddedildi" olarak kalır (geri alınabilir).';
    cubuk.classList.remove('gizli'); evet.disabled = false; (sebepGirdi || evet).focus();
  }
  function tekRed() {
    var is = bekleyenIslem; if (!is || mesgul) return;
    var li = is.li, id = li.getAttribute('data-id'), s = surum(li), neden = sebepGirdi ? sebepGirdi.value.trim().slice(0, 300) : '';
    mesgul = true; evet.disabled = true;
    P.kayitPost('/kayit/' + id + '/red', {deger: '1', sebep: neden, surum: s}).then(function (r) {
      if (!r.ok) throw new Error(r.hata || 'Reddedilemedi.');
      kendi(r); li.setAttribute('data-surum', s + 1); li.setAttribute('data-red', '1'); li.classList.add('cikarildi');
      kapatCubuk(); guncelle(); P.zilYenile();
      P.toastGeriAl('Kayıt #' + id + ' reddedildi.', 'Geri al', function () { redGeriAl(li); }, 8000);
    }).catch(function (e) {
      kapatCubuk();
      if (e.status === 409 && e.veri && e.veri.kilit) { kilitRozeti(li, e.veri.kilit); P.toast(e.message, true); return; }
      if (e.status === 409) { P.toast('Kayıt #' + id + ' bu arada değişmiş; sayfayı yenileyin.', true); return; } hata(e);
    }).then(function () { mesgul = false; evet.disabled = false; });
  }
  function redGeriAl(li) {
    var id = li.getAttribute('data-id'), s = surum(li);
    P.kayitPost('/kayit/' + id + '/red', {deger: '0', surum: s}).then(function (r) {
      if (!r.ok) throw new Error(r.hata || 'Red geri alınamadı.');
      kendi(r); li.setAttribute('data-surum', s + 1); li.setAttribute('data-red', '0'); li.classList.remove('cikarildi'); guncelle(); P.zilYenile();
      P.toast('Red geri alındı; kayıt #' + id + ' yeniden bekliyor.');
    }).catch(hata);
  }

  /* ---- toplu onay: sayfa içi onay çubuğu ---- */
  function hedefSatirlar(dugme) {
    var tur = dugme.getAttribute('data-bo-toplu'), h = (dugme.getAttribute('data-bo-hedef') || '').split('|');
    return satirlar().filter(function (li) {
      if (!uyar(li) || li.getAttribute('data-izin-kt') === '0') return false;
      if (li.getAttribute('data-proje') !== h[0]) return false;
      return tur !== 'bant' || li.getAttribute('data-bant') === h[1];
    });
  }
  function kapatCubuk() { bekleyenIslem = null; if (cubuk) cubuk.classList.add('gizli'); }
  function topluSor(dugme) {
    var liste = hedefSatirlar(dugme); if (!liste.length) { P.toast('Bu grupta onaylanacak kayıt yok.'); return; }
    var h = (dugme.getAttribute('data-bo-hedef') || '').split('|');
    var neresi = h[0] + (dugme.getAttribute('data-bo-toplu') === 'bant' ? ' · ' + (BANT_ADI[h[1]] || h[1]) : '') + (suzgec.kategori && secKategori && secKategori.selectedIndex > 0 ? ' · ' + secKategori.options[secKategori.selectedIndex].textContent.trim() : '');
    bekleyenIslem = {liste: liste, neresi: neresi, dugme: dugme}; cubukBicim(false);
    var kilitli = liste.filter(function (li) { return li.hasAttribute('data-kilit-kim'); }).length;  /* 2.5.1 (G) */
    cubukMetin.textContent = liste.length + ' kayıt onaylanacak (' + neresi + ').' + (kilitli ? ' (' + kilitli + ' kayıt şu an başkası incelediği için atlanacak.)' : '') + ' Görselleri kontrol ettiyseniz onaylayın.';
    cubuk.classList.remove('gizli'); evet.disabled = false; evet.focus();
  }
  function parcalar(liste) { var r = []; for (var i = 0; i < liste.length; i += PARCA) r.push(liste.slice(i, i + PARCA)); return r; }
  function topluGonder(liste, deger) {
    /* Parçalar sırayla gönderilir; her parçada değişen kayıtların numaraları döner. */
    var degisen = [], mesajlar = [], kilitli = 0, kilitAdlari = [];
    return parcalar(liste).reduce(function (zincir, parca) {
      return zincir.then(function () {
        return P.kayitPost('/kayitlar/toplu-kt', {ids: parca.map(function (li) { return li.getAttribute('data-id'); }), deger: deger,
          surumler: parca.map(function (li) { return li.getAttribute('data-id') + ':' + surum(li); })}).then(function (r) {
          kendi(r); (r.ids || []).forEach(function (x) { degisen.push(String(x)); }); if (r.mesaj) mesajlar.push(r.mesaj);
          kilitli += +r.kilitli || 0; (r.kilitli_adlar || []).forEach(function (a) { if (kilitAdlari.indexOf(a) < 0) kilitAdlari.push(a); });
        });
      });
    }, Promise.resolve()).then(function () { return {degisen: degisen, mesajlar: mesajlar, kilitli: kilitli, kilitAdlari: kilitAdlari}; });
  }
  function topluOnay() {
    if (!bekleyenIslem || mesgul) return;
    var is = bekleyenIslem; mesgul = true; evet.disabled = true;
    topluGonder(is.liste, '1').then(function (sonuc) {
      var bulundu = {}; sonuc.degisen.forEach(function (x) { bulundu[x] = 1; });
      var onaylanan = is.liste.filter(function (li) { return bulundu[li.getAttribute('data-id')]; });
      onaylanan.forEach(function (li) { li.setAttribute('data-surum', surum(li) + 1); kaldir(li); });
      kapatCubuk(); guncelle(); P.zilYenile();
      var atlanan = is.liste.length - onaylanan.length - sonuc.kilitli;
      var metin = onaylanan.length + ' kayıt onaylandı (' + is.neresi + ').' + (atlanan > 0 ? ' ' + atlanan + ' kayıt atlandı (bu arada değişmiş ya da yetki yok).' : '') +
        (sonuc.kilitli ? ' ' + sonuc.kilitli + ' kayıt başkası incelediği için atlandı (' + sonuc.kilitAdlari.join(', ') + ').' : '');
      if (onaylanan.length) P.toastGeriAl(metin, 'Geri al', function () { topluGeriAl(onaylanan); }, 10000); else P.toast(metin, true);
    }).catch(hata).then(function () { mesgul = false; evet.disabled = false; });
  }
  function topluGeriAl(liste) {
    topluGonder(liste, '0').then(function (sonuc) {
      var bulundu = {}; sonuc.degisen.forEach(function (x) { bulundu[x] = 1; });
      var n = 0; liste.forEach(function (li) { if (bulundu[li.getAttribute('data-id')]) { li.setAttribute('data-surum', surum(li) + 1); geriKoy(li); n++; } });
      guncelle(); P.zilYenile(); P.toast(n + ' kaydın onayı geri alındı.');
    }).catch(hata);
  }
  if (evet) evet.addEventListener('click', function () { if (bekleyenIslem && bekleyenIslem.red) tekRed(); else topluOnay(); });
  if (sebepGirdi) sebepGirdi.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); if (bekleyenIslem && bekleyenIslem.red) tekRed(); } });
  if (vazgec) vazgec.addEventListener('click', function () { var d = bekleyenIslem && bekleyenIslem.dugme; kapatCubuk(); if (d) d.focus(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && bekleyenIslem) { e.preventDefault(); kapatCubuk(); } });

  /* Kayıt penceresinden onay/geri al (Panel.kayitSayfasi satıra 'cikarildi' ekler/kaldırır) ve "Sonuçları yenile" sonrası sayılar. */
  if (window.MutationObserver) {
    var bekle = null, sonImza = null;
    /* İmzada gizli sayılar da var: yenilemede yalnız sayfada olmayan kayıtlar değiştiyse de sayılar yeniden hesaplanır. */
    var imza = function () { var k = kokAl(); return (k ? k.getAttribute('data-gosterilmeyen') || '' : '') + '|' + satirlar().map(function (li) { return li.getAttribute('data-id') + (onaylandi(li) ? '+' : '-'); }).join(','); };
    var izle = function () { clearTimeout(bekle); bekle = setTimeout(function () { var i = imza(); if (i !== sonImza) { sonImza = i; guncelle(); } }, 30); };
    new MutationObserver(izle).observe(sayfa, {subtree: true, attributes: true, attributeFilter: ['class'], childList: true});
  }
  /* Yapışık şeritler üst menünün altında dursun: menü yüksekliği (telefonda / geniş ekranda farklı) ölçülür. */
  function ustYukseklik() { var u = document.querySelector('header.ust'); if (u) sayfa.style.setProperty('--ust-h', u.offsetHeight + 'px'); }
  ustYukseklik(); window.addEventListener('resize', ustYukseklik);
  baslangic(); guncelle(); sonImza = null;
  window.BekleyenSayfasi = {guncelle: guncelle, suzgec: function () { return JSON.parse(JSON.stringify(suzgec)); }};
})();
