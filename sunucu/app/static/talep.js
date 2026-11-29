/* Kanıt Paneli 2.5.0 (B): düzeltme talepleri ve kaydı başka projeye taşıma.
   Kayıt penceresi: panel.js her kayıt açılışında 'kp:kayit-acildi' olayını (detail = kayıt JSON'u) yayar; bu betik
   "Düzeltme talebi aç" (ve süperadmin / sahip için "Projeye taşı") düğmelerini, formu ve kaydın taleplerini ekler.
   İşlem bitince 'kp:kayit-yenile' olayıyla pencere yeniden yüklenir. /talepler sayfasında küçük yardımcılar çalışır. */
window.KanitTalep = (function () {
  'use strict';
  var csrf = (document.querySelector('meta[name=csrf]') || {}).content || '';
  function esc(v) { return String(v == null ? '' : v).replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  function toast(m, hata) { if (window.Panel && Panel.toast) Panel.toast(m, hata); }
  function istek(url, veri) {
    var init = {method: veri ? 'POST' : 'GET', credentials: 'same-origin', headers: {'X-Requested-With': 'XMLHttpRequest', 'Accept': 'application/json'}};
    if (veri) {
      var fd = new URLSearchParams();
      Object.keys(veri).forEach(function (k) { if (veri[k] !== undefined && veri[k] !== null) fd.append(k, veri[k]); });
      init.body = fd; init.headers['X-CSRF'] = csrf;
    }
    return fetch(url, init).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (!r.ok || d.ok === false) { var e = new Error(d.hata || ('İşlem yapılamadı (' + r.status + ').')); e.status = r.status; throw e; }
        return d;
      });
    }, function () { throw new Error('Sunucuya bağlanılamadı; bağlantınızı kontrol edin.'); });
  }
  function yenile(k, r) { document.dispatchEvent(new CustomEvent('kp:kayit-yenile', {detail: {id: k.id, damga: r && r.damga}})); }
  function secenekler(liste, secili, bos) {
    return (bos ? '<option value="">' + esc(bos) + '</option>' : '') + (liste || []).map(function (x) {
      return '<option value="' + esc(x.code) + '"' + (x.code === secili ? ' selected' : '') + '>' + esc(x.code === x.label ? x.label : (x.label + ' (' + x.code + ')')) + '</option>';
    }).join('');
  }
  function kategoriYukle(proje, sel, bos, kayit) {
    sel.disabled = true; sel.innerHTML = '<option value="">Yükleniyor…</option>';
    if (!proje) { sel.innerHTML = '<option value="">' + esc(bos) + '</option>'; sel.disabled = false; return; }
    // 2.5.2: kayıt numarası da gönderilir; sunucu, göremediğiniz bir projenin listesini yalnız bu kayıt için taşıma talebi
    // açabiliyorsanız verir.
    istek('/talep/kategoriler.json?proje=' + encodeURIComponent(proje) + (kayit ? '&kayit=' + encodeURIComponent(kayit) : '')).then(function (d) {
      sel.innerHTML = secenekler(d.kategoriler, '', bos); sel.disabled = false;
    }).catch(function (e) { sel.innerHTML = '<option value="">' + esc(bos) + '</option>'; sel.disabled = false; toast(e.message, true); });
  }

  /* ---------------- kayıt penceresi ---------------- */
  var BILGI = [['personel', 'Personel kodu'], ['uye_id', 'Üye ID'], ['ana_uye_id', 'Ana üye ID'], ['lead_id', 'Lead ID'], ['tip', 'Sessiz / Telesekreter']];
  var acik = null;
  function temizle() {
    ['m-talep-dugme', 'm-tasi-dugme', 'm-talep-form', 'm-talepler-kutu'].forEach(function (id) { var x = document.getElementById(id); if (x) x.remove(); });
  }
  function formKutusu() {
    var kutu = document.getElementById('m-talep-form');
    if (!kutu) {
      kutu = document.createElement('section'); kutu.id = 'm-talep-form'; kutu.className = 'talep-modal-form gizli';
      var cubuk = document.getElementById('m-eylem-cubugu');
      if (cubuk && cubuk.parentNode) cubuk.parentNode.insertBefore(kutu, cubuk.nextSibling);
    }
    return kutu;
  }
  function turAlanlari(k, tur) {
    if (tur === 'proje_tasi') return '<label>Doğru proje<select name="hedef_proje" required data-bos="Doğru projeyi seçin."><option value="">Seçin…</option>' + secenekler(k.talep_projeler, '') + '</select></label>' +
      '<label>Doğru kategori (isteğe bağlı)<select name="hedef_kategori"><option value="">Kategori aynı kalsın</option></select></label>';
    if (tur === 'kategori') return '<label>Doğru kategori<select name="kategori_code" required data-bos="Doğru kategoriyi seçin."><option value="">Seçin…</option>' + secenekler((k.talep_kategoriler || []).filter(function (x) { return x.label !== k.kategori; }), '') + '</select></label>';
    if (tur === 'bilgi') return '<fieldset class="talep-bilgi"><legend>Düzeltilecek alanları işaretleyip doğru değeri yazın</legend>' + BILGI.map(function (b) {
      return '<div class="talep-bilgi-satir"><label class="talep-onay-kutu"><input type="checkbox" name="alan_' + b[0] + '" value="1"> ' + esc(b[1]) + '</label><input name="' + b[0] + '" value="' + esc(k[b[0]] || '') + '" maxlength="500" aria-label="' + esc(b[1]) + ' doğru değeri"></div>';
    }).join('') + '</fieldset>';
    if (tur === 'mukerrer') return '<label>Asıl kaydın numarası<input name="asil_kayit_id" inputmode="numeric" required pattern="#?[0-9]{1,10}" data-gecersiz="Kayıt numarasını yazın (ör. 1234)." placeholder="ör. 1234"></label>';
    if (tur === 'gorsel') return '<label>Hangi görsel<select name="gorsel_alan"><option value="link">Görsel 1</option><option value="gorsel2">Görsel 2</option></select></label>' +
      '<label>Yeni görsel bağlantısı<input name="yeni_link" required maxlength="2048" inputmode="url" placeholder="https://gyazo.com/…" data-bos="Yeni görsel bağlantısını yapıştırın."></label>' +
      '<p class="kucukyazi">İzinli adresler: ' + esc((k.talep_hostlari || []).join(', ')) + '</p>';
    if (tur === 'sil') return '<p class="kucukyazi">Süperadmin onaylarsa kayıt silinenlere taşınır.</p>';
    if (tur === 'diger') return '<p class="kucukyazi">Ne yapılması gerektiğini aşağıya açıkça yazın; süperadmin elle yapar.</p>';
    return '';
  }
  function talepFormu(k) {
    var kutu = formKutusu(); var turler = k.talep_turleri || [];
    kutu.innerHTML = '<h3>Düzeltme talebi aç — Kayıt #' + esc(k.id) + '</h3><form id="m-talep-formu" class="talep-form" novalidate>' +
      '<label>Ne yanlış?<select name="tur" id="m-talep-tur">' + turler.map(function (t) { return '<option value="' + esc(t.kod) + '">' + esc(t.ad) + '</option>'; }).join('') + '</select></label>' +
      '<p class="kucukyazi" id="m-talep-tur-aciklama"></p><div id="m-talep-alanlar"></div>' +
      '<label>Açıklama (zorunlu)<textarea name="sebep" required maxlength="500" rows="3" data-bos="Neyin neden yanlış olduğunu kısaca yazın." placeholder="ör. Kanıt PP projesine gönderilmiş, PA olmalı."></textarea></label>' +
      '<div class="talep-form-dugmeler"><button type="submit" class="btn birincil">Talebi gönder</button><button type="button" class="btn" data-talep-vazgec>Vazgeç</button></div></form>';
    var form = kutu.querySelector('form'), sel = form.elements.tur;
    function turDegisti() {
      var t = turler.filter(function (x) { return x.kod === sel.value; })[0] || {};
      document.getElementById('m-talep-tur-aciklama').textContent = t.aciklama || '';
      document.getElementById('m-talep-alanlar').innerHTML = turAlanlari(k, sel.value);
      var hp = form.elements.hedef_proje; if (hp) hp.addEventListener('change', function () { kategoriYukle(hp.value, form.elements.hedef_kategori, 'Kategori aynı kalsın', k.id); });
    }
    sel.addEventListener('change', turDegisti); turDegisti();
    form.querySelector('[data-talep-vazgec]').addEventListener('click', function () { kutu.classList.add('gizli'); });
    form.addEventListener('submit', function (e) {
      e.preventDefault(); if (!form.reportValidity()) return;
      var veri = {}; Array.prototype.forEach.call(form.elements, function (el) { if (!el.name || el.disabled) return; if (el.type === 'checkbox') { if (el.checked) veri[el.name] = el.value; } else veri[el.name] = el.value; });
      var btn = form.querySelector('button[type=submit]'); btn.disabled = true;
      istek('/kayit/' + k.id + '/talep', veri).then(function (r) { toast(r.mesaj || 'Talep açıldı.'); kutu.classList.add('gizli'); yenile(k, r); })
        .catch(function (err) { btn.disabled = false; toast(err.message, true); });
    });
    kutu.classList.remove('gizli'); sel.focus();
  }
  function tasiFormu(k) {
    var kutu = formKutusu();
    kutu.innerHTML = '<h3>Kaydı başka projeye taşı — Kayıt #' + esc(k.id) + ' (' + esc(k.proje) + ')</h3><form id="m-tasi-formu" class="talep-form" novalidate>' +
      '<label>Hedef proje<select name="hedef_proje" required data-bos="Hedef projeyi seçin."><option value="">Seçin…</option>' + secenekler(k.talep_projeler, '') + '</select></label>' +
      '<label>Hedef kategori<select name="hedef_kategori"><option value="">Kategori aynı kalsın (' + esc(k.kategori || 'yok') + ')</option></select></label>' +
      '<label>Sebep (isteğe bağlı)<input name="sebep" maxlength="500"></label>' +
      '<label class="talep-onay-kutu"><input type="checkbox" name="telegram" value="1" checked> Telegram ile ekleyene not gönder</label>' +
      '<p class="kucukyazi">Kayıt numarası, tarih, onay durumu ve görsel değişmez.</p>' +
      '<div class="talep-form-dugmeler"><button type="submit" class="btn birincil">Taşı</button><button type="button" class="btn" data-talep-vazgec>Vazgeç</button></div></form>';
    var form = kutu.querySelector('form');
    form.elements.hedef_proje.addEventListener('change', function () { kategoriYukle(form.elements.hedef_proje.value, form.elements.hedef_kategori, 'Kategori aynı kalsın (' + (k.kategori || 'yok') + ')', k.id); });
    form.querySelector('[data-talep-vazgec]').addEventListener('click', function () { kutu.classList.add('gizli'); });
    form.addEventListener('submit', function (e) {
      e.preventDefault(); if (!form.reportValidity()) return;
      var veri = {hedef_proje: form.elements.hedef_proje.value, hedef_kategori: form.elements.hedef_kategori.value, sebep: form.elements.sebep.value, telegram: form.elements.telegram.checked ? '1' : '0', surum: k.surum};
      var btn = form.querySelector('button[type=submit]'); btn.disabled = true;
      istek('/kayit/' + k.id + '/tasi', veri).then(function (r) { toast(r.mesaj || 'Kayıt taşındı.'); kutu.classList.add('gizli'); yenile(k, r); })
        .catch(function (err) { btn.disabled = false; toast(err.message, true); });
    });
    kutu.classList.remove('gizli'); form.elements.hedef_proje.focus();
  }
  function talepListesi(k) {
    var liste = k.talepler || []; if (!liste.length && !k.talep_olur) return;
    var gecmis = document.getElementById('m-gecmis-kutu'); if (!gecmis || !gecmis.parentNode) return;
    var acikSayi = liste.filter(function (t) { return t.durum === 'acik'; }).length;
    var kutu = document.createElement('details'); kutu.className = 'bolum-acilir'; kutu.id = 'm-talepler-kutu'; if (acikSayi) kutu.open = true;
    kutu.innerHTML = '<summary>Düzeltme talepleri <span class="sayi-rozet">' + liste.length + '</span>' + (acikSayi ? ' <span class="talep-durum durum-acik">' + acikSayi + ' açık</span>' : '') + '</summary>' +
      '<ul class="gecmis talep-gecmis">' + (liste.map(function (t) {
        return '<li data-modal-talep="' + esc(t.id) + '"><time>' + esc(t.acilis) + '</time><div><span class="islem">Talep #' + esc(t.id) + ' · ' + esc(t.tur_adi) + '</span> · <span class="talep-durum durum-' + esc(t.durum) + '">' + esc(t.durum_adi) + '</span> · ' + esc(t.acan) +
          '<small>' + esc(t.ozet) + (t.uygulanan_ozet ? ' · Uygulanan: ' + esc(t.uygulanan_ozet) : '') + ' — ' + esc(t.sebep) + (t.cozum_notu ? ' · Not: ' + esc(t.cozum_notu) : '') + '</small>' +
          (t.durum === 'acik' && t.benim ? ' <button type="button" class="btn kucuk" data-talep-geri-cek="' + esc(t.id) + '">Geri çek</button>' : '') + '</div></li>';
      }).join('') || '<li><time>—</time><div>Bu kayıt için talep yok.</div></li>') + '</ul>' +
      '<p class="kucukyazi"><a href="/talepler' + (k.talep_yonetici ? '' : '?sekme=benim') + '">Tüm talepler →</a></p>';
    gecmis.parentNode.insertBefore(kutu, gecmis.nextSibling);
    kutu.addEventListener('click', function (e) {
      var b = e.target.closest && e.target.closest('[data-talep-geri-cek]'); if (!b) return;
      if (!confirm('Talep #' + b.getAttribute('data-talep-geri-cek') + ' geri çekilsin mi?')) return;
      b.disabled = true;
      istek('/talep/' + b.getAttribute('data-talep-geri-cek') + '/geri-cek', {}).then(function (r) { toast(r.mesaj || 'Talep geri çekildi.'); yenile(k, r); })
        .catch(function (err) { b.disabled = false; toast(err.message, true); });
    });
  }
  function kayitAcildi(k) {
    temizle(); acik = k; if (!k) return;
    var box = document.getElementById('m-butonlar');
    if (box && !k.silindi) {
      if (k.talep_olur) { var b = document.createElement('button'); b.type = 'button'; b.className = 'btn'; b.id = 'm-talep-dugme'; b.textContent = 'Düzeltme talebi aç'; b.addEventListener('click', function () { talepFormu(acik); }); box.appendChild(b); }
      if (k.tasima_olur) { var t = document.createElement('button'); t.type = 'button'; t.className = 'btn'; t.id = 'm-tasi-dugme'; t.textContent = 'Projeye taşı'; t.addEventListener('click', function () { tasiFormu(acik); }); box.appendChild(t); }
      var notu = document.getElementById('m-eylem-notu');
      if (notu && (k.talep_olur || k.tasima_olur) && /yalnız görüntüleme/.test(notu.textContent)) { notu.textContent = ''; notu.classList.add('gizli'); }
    }
    talepListesi(k);
  }
  function modal() {
    if (!document.getElementById('kayit-modal') && !document.getElementById('m-butonlar')) return;
    document.addEventListener('kp:kayit-acildi', function (e) { kayitAcildi(e.detail || null); });
  }

  /* ---------------- /talepler sayfası ---------------- */
  function sayfa() {
    Array.prototype.forEach.call(document.querySelectorAll('[data-otomatik-gonder]'), function (s) { s.addEventListener('change', function () { if (s.form) s.form.submit(); }); });
    Array.prototype.forEach.call(document.querySelectorAll('[data-hedef-proje]'), function (s) {
      var kat = s.form && s.form.querySelector('[data-hedef-kategori]'); if (!kat) return;
      var bos = (kat.options[0] && kat.options[0].textContent) || 'Kaydın kategorisi korunsun';
      s.addEventListener('change', function () { kategoriYukle(s.value, kat, bos); });
    });
    var h = window.location.hash && document.getElementById(window.location.hash.slice(1));
    if (h) { h.classList.add('vurgulu'); try { h.scrollIntoView({block: 'center'}); } catch (_) {} }
  }
  modal();
  return {sayfa: sayfa, modal: kayitAcildi};
})();
