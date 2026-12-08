/* 2.6.0 (Takım S, paket S1): Kayıtlar sayfası ve kayıt penceresi ölçümleri (tests/test_v260_s1_gorunum.py çalıştırır;
   Node + Playwright yoksa atlanır). Her denetim adıyla raporlanır ve ilk hatada durmaz; sonda hata varsa çıkış kodu 1.
   Ortam: PANEL_URL, EKRAN_KLASORU, TOHUM (tohum_s1 çıktısı: kayıt kimlikleri). Ağ yok: Gyazo kayıtlarının görsel istekleri 404. */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const T = JSON.parse(process.env.TOHUM || '{}');
const SIFRE = 'Test-Password-123!';

const hatalar = [];
let gecen = 0;
function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function kontrol(kosul, ad, ayrinti) {
  if (kosul) { gecen++; process.stdout.write('  ✓ ' + ad + '\n'); return true; }
  hatalar.push(ad + (ayrinti !== undefined ? ' — ' + (typeof ayrinti === 'string' ? ayrinti : JSON.stringify(ayrinti)) : ''));
  process.stdout.write('  ✗ ' + ad + (ayrinti !== undefined ? ' — ' + (typeof ayrinti === 'string' ? ayrinti : JSON.stringify(ayrinti)) : '') + '\n');
  return false;
}
async function ekran(page, ad, tam = false) { try { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: tam }); } catch (_) {} }

const konsol = [];
const yerelKutu = [];
function izle(page) {
  page.on('pageerror', (e) => konsol.push(String(e)));
  page.on('console', (m) => {
    if (m.type() !== 'error') return;
    const t = m.text();
    if (/Failed to load resource.*404/.test(t)) return;  // Gyazo kayıtlarının görselleri bilerek 404
    konsol.push('konsol: ' + t + ' @ ' + page.url());
  });
  page.on('dialog', (d) => { yerelKutu.push(d.type() + ': ' + d.message()); d.dismiss().catch(() => {}); });
}

async function baglam(browser, genislik, tema) {
  const ctx = await browser.newContext({ viewport: { width: genislik, height: genislik < 700 ? 844 : 900 }, locale: 'tr-TR' });
  await ctx.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  await ctx.route(new RegExp('/(gorsel|kucuk)/(' + T.olu + '|' + T.yeni + ')(\\?|$)'), (r) => r.fulfill({ status: 404, body: '' }));
  return ctx;
}

async function giris(page, ad) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', ad);
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
}

async function kayitAc(page, kid, ek = '') {
  const yanit = page.waitForResponse((r) => r.url().endsWith('/kayit/' + kid) && r.request().method() === 'GET');
  await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&ac=' + kid + ek);
  await yanit;
  await page.waitForFunction((kid) => !document.getElementById('modal').classList.contains('gizli') && document.getElementById('modal-baslik').textContent === 'Kayıt #' + kid, kid);
  await page.waitForTimeout(300);
}

async function tasmaYok(page, ad) {
  const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  kontrol(g[0] <= g[1] + 1, ad + ': yatay kaydırma yok', 'scrollWidth ' + g[0] + ' > ' + g[1]);
}

/* İnceleme düzeltmeleri: iki dikdörtgen üst üste biniyor mu (1 px tolerans) ve görsel alanının araç kapsayıcısı görünür mü */
function ortusur(a, b) { return !!(a && b) && a.x < b.x + b.w - 1 && b.x < a.x + a.w - 1 && a.y < b.y + b.h - 1 && b.y < a.y + a.h - 1; }
async function dikdortgen(page, sec) {
  return page.evaluate((s) => { const e = document.querySelector(s); if (!e) return null; const r = e.getBoundingClientRect(); return r.width && r.height ? { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) } : null; }, sec);
}
async function aracKutusu(page) { return dikdortgen(page, '#modal .modal-gorsel .gorsel-arac'); }

function parlaklik(rgb) {
  const k = rgb.map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); });
  return 0.2126 * k[0] + 0.7152 * k[1] + 0.0722 * k[2];
}
function kontrast(a, b) { const x = parlaklik(a), y = parlaklik(b); return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05); }
function renk(s) { const m = String(s).match(/rgba?\(([\d.]+),\s*([\d.]+),\s*([\d.]+)/); return m ? [+m[1], +m[2], +m[3]] : null; }

/* ---------------------------------------------------------------- 1366 açık: geniş yetkili (genis) */
async function genisMasaustu(browser) {
  const ctx = await baglam(browser, 1366, 'light');
  const page = await ctx.newPage();
  izle(page);
  await giris(page, 'genis');

  adim('S1-01: Düzenle → personel kodunu sil → Kaydet');
  await kayitAc(page, T.panelden);
  await page.click('#m-butonlar [data-islem="duzenle"]');
  await page.waitForSelector('#m-duzenle:not(.gizli)');
  await page.fill('#m-duzenle input[name="personel"]', '');
  let gonderildi = false;
  const dinle = (r) => { if (/\/kayit\/\d+\/duzenle$/.test(r.url()) && r.method() === 'POST') gonderildi = true; };
  page.on('request', dinle);
  await page.click('#m-duzenle button[type="submit"]');
  await page.waitForTimeout(500);
  page.off('request', dinle);
  const hataMetni = await page.evaluate(() => { const e = document.getElementById('m-duzenle-hata'); return e && !e.classList.contains('gizli') ? e.textContent : ''; });
  kontrol(!gonderildi, 'S1-01 boş personelle istek gönderilmez');
  kontrol(hataMetni.indexOf('Personel kodu boş bırakılamaz.') >= 0, 'S1-01 formda uyarı', hataMetni);
  kontrol(await page.evaluate(() => document.querySelector('#m-duzenle input[name="personel"]').required), 'S1-01 personel girdisi required');
  await ekran(page, 's1-01-personel-bos-1366');

  adim('S1-02: Tab ile odak pencerede kalır');
  await kayitAc(page, T.panelden);
  let disari = null;
  for (const kapali of [false, true]) {  // önce varsayılan (Konuşma açık), sonra bütün <details> kapalı
    await page.evaluate((k) => { if (k) document.querySelectorAll('#modal details').forEach((d) => { d.open = false; }); document.querySelector('#modal .modal-kapat').focus(); }, kapali);
    disari = null;
    for (let i = 0; i < 60; i++) {
      await page.keyboard.press('Tab');
      const ic = await page.evaluate(() => { const a = document.activeElement; return { ic: !!(a && a.closest && a.closest('#modal .modal-icerik')), ad: a ? (a.tagName + (a.id ? '#' + a.id : '') + ' ' + (a.textContent || '').trim().slice(0, 20)) : '' }; });
      if (!ic.ic) { disari = i + 1 + '. Tab: ' + ic.ad.replace(/\s+/g, ' '); break; }
    }
    kontrol(disari === null, 'S1-02 Tab odağı pencerede tutar' + (kapali ? ' (bölümler kapalı)' : ' (Konuşma açık)'), disari);
  }
  disari = null;
  for (let i = 0; i < 60; i++) {
    await page.keyboard.press('Shift+Tab');
    const ic = await page.evaluate(() => { const a = document.activeElement; return { ic: !!(a && a.closest && a.closest('#modal .modal-icerik')), ad: a ? a.tagName : '' }; });
    if (!ic.ic) { disari = i + 1 + '. Shift+Tab: ' + ic.ad; break; }
  }
  kontrol(disari === null, 'S1-02 Shift+Tab odağı pencerede tutar', disari);

  adim('S1-12 / Devir: görsel alanı');
  await kayitAc(page, T.olu);
  kontrol(!(await page.locator('#m-gorsel-araclar').isVisible()), 'S1-12 görseli açılmayan kayıtta Büyüt/İndir çubuğu yok');
  const alanlar = await page.evaluate(() => Array.from(document.querySelectorAll('#m-alanlar dt')).map((e) => e.textContent.trim()));
  const linkSayisi = await page.evaluate(() => (document.querySelector('#modal .modal-bilgi').textContent.match(/gyazo\.com\/e{32}/g) || []).length);
  kontrol(alanlar.indexOf('Görsel bağlantısı') < 0 && linkSayisi === 1, 'S1-12 görsel bağlantısı pencerede bir kez', { alanlar, linkSayisi });
  await ekran(page, 's1-12-gorsel-yok-1366');
  await kayitAc(page, T.yeni);
  await page.waitForFunction(() => !document.getElementById('m-gorsel-yok').classList.contains('gizli'), null, { timeout: 5000 }).catch(() => {});
  const yokMetni = await page.textContent('#m-gorsel-yok');
  kontrol(!/eski/i.test(yokMetni) && /Gyazo linki açılmıyor/.test(yokMetni), 'Devir: yeni Gyazo kaydında "eski" yok, "Gyazo linki açılmıyor" var', yokMetni);
  kontrol(!(await page.locator('#m-gorsel-araclar').isVisible()), 'S1-12 görsel yüklenemeyince Büyüt/İndir çubuğu gizlenir');
  kontrol((await aracKutusu(page)) === null, 'S1-12 araç çubuğu gizliyken görsel alanının dibinde boş kutu kalmaz (yeni Gyazo, 1366)', await aracKutusu(page));
  await ekran(page, 'devir-yeni-gyazo-1366');
  await kayitAc(page, T.olu);
  kontrol((await aracKutusu(page)) === null, 'S1-12 araç çubuğu gizliyken görsel alanının dibinde boş kutu kalmaz (açılmayan Gyazo, 1366)', await aracKutusu(page));
  await kayitAc(page, T.panelden);
  await page.waitForFunction(() => { const i = document.getElementById('m-gorsel'); return i && i.complete && i.naturalWidth > 0 && !i.classList.contains('gizli'); }, null, { timeout: 5000 }).catch(() => {});
  const yuklu = await page.evaluate(() => { const i = document.getElementById('m-gorsel'); return { genislik: i.naturalWidth, gizli: i.classList.contains('gizli') }; });
  kontrol(yuklu.genislik > 0 && !yuklu.gizli && (await page.locator('#m-gorsel-araclar').isVisible()) && (await aracKutusu(page)) !== null,
    'S1-12 görsel yüklenince Büyüt / Yeni sekmede aç / İndir çubuğu görünür', yuklu);
  await kayitAc(page, T.panelden);
  await page.evaluate(() => { document.querySelectorAll('#modal .modal-govde, #modal .modal-bilgi').forEach((b) => { b.scrollTop = b.scrollHeight; }); });
  await page.waitForTimeout(200);
  const sahne = await page.evaluate(() => {
    const r = (s) => document.querySelector(s).getBoundingClientRect();
    return { sahneUst: Math.round(r('#m-sahne').top), aracAlt: Math.round(r('#m-gorsel-araclar').bottom), sutunAlt: Math.round(r('#modal .modal-gorsel').bottom), govdeAlt: Math.round(r('#modal .modal-govde').bottom), h: innerHeight };
  });
  kontrol(sahne.sahneUst >= 0 && sahne.aracAlt <= sahne.h, 'S1-12 bilgi sütunu kaydırılınca görsel ve araç çubuğu görünür kalır', sahne);
  kontrol(Math.abs(sahne.sutunAlt - sahne.govdeAlt) <= 2, 'S1-12 görsel sütununun altında boş alan kalmaz', sahne);
  await ekran(page, 's1-12-kaydirilmis-1366');

  adim('S1-11: pencerede Sil ve Geri al sayfa içi onay');
  yerelKutu.length = 0;
  await kayitAc(page, T.panelden);
  await page.click('#m-butonlar [data-islem="sil"]');
  await page.waitForTimeout(300);
  const silCubuk = await page.locator('#kp-onay:not(.gizli)').isVisible().catch(() => false);
  kontrol(yerelKutu.length === 0, 'S1-11 Sil tarayıcı kutusu açmaz', yerelKutu.slice());
  kontrol(silCubuk && (await page.locator('#kp-onay-sebep').isVisible()), 'S1-11 Sil sayfa içi onay ve neden alanı');
  const silKonum = { cubuk: await dikdortgen(page, '#kp-onay'), arac: await dikdortgen(page, '#m-gorsel-araclar'), gorsel: await dikdortgen(page, '#modal .modal-gorsel'), bilgi: await dikdortgen(page, '#modal .modal-bilgi'), h: page.viewportSize().height };
  kontrol(silCubuk && !ortusur(silKonum.cubuk, silKonum.gorsel) && !ortusur(silKonum.cubuk, silKonum.arac), 'S1-11 pencerede onay çubuğu görsel sütununun ve Büyüt araç çubuğunun üstüne binmez', silKonum);
  kontrol(silCubuk && silKonum.cubuk && silKonum.cubuk.y >= 0 && silKonum.cubuk.y + silKonum.cubuk.h <= silKonum.h, 'S1-11 pencerede onay çubuğu ekranda görünür', silKonum);
  kontrol(await page.evaluate(() => { const c = document.getElementById('kp-onay'), k = document.getElementById('m-konusma-kutu'); return !!c && !!k && !!(c.compareDocumentPosition(k) & Node.DOCUMENT_POSITION_FOLLOWING) && getComputedStyle(c).position !== 'fixed'; }),
    'S1-11 pencerede onay çubuğu eylem düğmelerinin altında akışta (Konuşma bölümünü örtmez)');
  await ekran(page, 's1-11-sil-onay-1366');
  if (silCubuk) await page.click('#kp-onay-vazgec');
  yerelKutu.length = 0;
  await kayitAc(page, T.silinen, '&durum=silinen');
  await page.click('#m-butonlar [data-islem="geri_al"]');
  await page.waitForTimeout(300);
  kontrol(yerelKutu.length === 0, 'S1-11 Geri al tarayıcı kutusu açmaz', yerelKutu.slice());
  const geriCubuk = await page.locator('#kp-onay:not(.gizli)').isVisible().catch(() => false);
  kontrol(geriCubuk, 'S1-11 Geri al sayfa içi onay');
  if (geriCubuk) { await page.click('#kp-onay-vazgec'); kontrol(await page.locator('#modal .modal-icerik').isVisible(), 'S1-11 Vazgeç pencereyi açık bırakır'); }

  adim('S1-11: toplu onay sayfa içi onay');
  yerelKutu.length = 0;
  await page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&gorunum=tablo');
  await page.locator('#kayit-sonuclari .kayit-sec:not([disabled])').first().check();
  await page.click('#toplu-arac [data-toplu="1"]');
  await page.waitForTimeout(300);
  kontrol(yerelKutu.length === 0, 'S1-11 toplu onay tarayıcı kutusu açmaz', yerelKutu.slice());
  const topluCubuk = await page.locator('#kp-onay:not(.gizli)').isVisible().catch(() => false);
  kontrol(topluCubuk && /1 kayıt onaylanacak/.test(await page.textContent('#kp-onay')), 'S1-11 toplu onay sayfa içi onay metni');
  await ekran(page, 's1-11-toplu-onay-1366');
  if (topluCubuk) await page.click('#kp-onay-vazgec');

  adim('S1-07: kategori çipleri aynı ölçüde');
  await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo&boy=96');
  const cip = await page.evaluate(() => {
    const ol = (s) => Array.from(document.querySelectorAll('#kayit-sonuclari td.k-kategori ' + s)).map((e) => Math.round(e.getBoundingClientRect().height));
    const duz = Array.from(document.querySelectorAll('#kayit-sonuclari td.k-kategori')).filter((td) => !td.querySelector('span')).map((td) => td.textContent.trim());
    return { rozet: ol('.kategori-rozet'), manuel: ol('.kategori-manuel'), duz };
  });
  const yuk = new Set(cip.rozet.concat(cip.manuel));
  kontrol(cip.duz.length === 0, 'S1-07 kategori hücresinde düz metin yok', cip.duz.slice(0, 5));
  kontrol(cip.rozet.length > 2 && cip.manuel.length > 0 && yuk.size === 1, 'S1-07 katalog ve Manuel kayıt çipi aynı yükseklikte', [...yuk]);
  await ekran(page, 's1-07-kategori-sutunu-1366');

  adim('S1-09: kart görünümü eylem satırı hizası (1366)');
  await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=kart&boy=96');
  const satirlar = await page.evaluate(() => {
    const gr = {};
    document.querySelectorAll('#kayit-sonuclari .kayit-kart').forEach((k) => {
      const r = k.getBoundingClientRect(), d = k.querySelector('.kart-eylem .detay-dugme').getBoundingClientRect();
      (gr[Math.round(r.top)] = gr[Math.round(r.top)] || []).push(Math.round(d.top));
    });
    return Object.values(gr).filter((x) => x.length > 1);
  });
  const sapma = satirlar.map((x) => Math.max(...x) - Math.min(...x));
  kontrol(satirlar.length > 0 && Math.max(...sapma) <= 1, 'S1-09 aynı sıradaki kartlarda Detay aynı hizada', sapma);
  await ekran(page, 's1-09-kart-1366', true);

  adim('S1-10: açık temada galeri "Görsel yok" kutusu');
  await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=galeri&boy=96');
  const kutu = await page.evaluate(() => {
    const e = document.querySelector('#kayit-sonuclari .galeri-gorsel .gorsel-yok-kutu:not(.kayip):not(.acilmadi)');
    if (!e) return null;
    const s = getComputedStyle(e);
    return { zemin: s.backgroundColor, yazi: s.color, kart: getComputedStyle(document.querySelector('.kart-izgara, .galeri-kart')).backgroundColor };
  });
  if (kontrol(!!kutu, 'S1-10 galeride görsel yok kutusu var')) {
    const z = renk(kutu.zemin), y = renk(kutu.yazi);
    kontrol(parlaklik(z) > 0.5, 'S1-10 açık temada kutu zemini açık', kutu);
    kontrol(kontrast(z, y) >= 4.5, 'S1-10 kutu yazısı okunur (≥ 4,5:1)', kontrast(z, y).toFixed(2));
  }
  await page.waitForTimeout(500);
  const hatali = await page.evaluate(() => Array.from(document.querySelectorAll('#kayit-sonuclari .galeri-gorsel.hatali, #kayit-sonuclari .galeri-gorsel.acilmadi')).map((e) => getComputedStyle(e).backgroundColor));
  kontrol(hatali.length > 0 && hatali.every((z) => parlaklik(renk(z)) > 0.5), 'S1-10 açık temada "Görsel açılamadı" / "Gyazo linki açılmıyor" kutuları da açık zeminli', hatali);
  const galeriKat = await page.evaluate(() => Array.from(document.querySelectorAll('#kayit-sonuclari .galeri-bilgi > small')).map((sm) => {
    const c = sm.querySelector('.kategori-rozet, .kategori-manuel, .kategori-yok');
    return c ? [c.className, Math.round(c.getBoundingClientRect().height)] : ['düz: ' + sm.textContent.trim().slice(0, 24), 0];
  }));
  const galeriDuz = galeriKat.filter((x) => x[0].indexOf('düz') === 0);
  const galeriCip = new Set(galeriKat.filter((x) => x[0] === 'kategori-rozet' || x[0] === 'kategori-manuel').map((x) => x[1]));
  kontrol(galeriDuz.length === 0 && galeriKat.some((x) => x[0] === 'kategori-rozet') && galeriCip.size === 1, 'S1-07 galeride katalog kategorisi de çip, Manuel kayıt ile aynı yükseklikte', { duz: galeriDuz.slice(0, 3), yukseklik: [...galeriCip] });
  const galeriSira = await page.evaluate(() => {
    const gr = {};
    document.querySelectorAll('#kayit-sonuclari .galeri-kart').forEach((k) => { const t = Math.round(k.getBoundingClientRect().top); (gr[t] = gr[t] || []).push(Math.round(k.querySelector('.galeri-bilgi > small').getBoundingClientRect().height)); });
    return Object.values(gr).filter((x) => x.length > 1);
  });
  kontrol(galeriSira.length > 0 && galeriSira.every((x) => Math.max(...x) - Math.min(...x) <= 1), 'S1-07 galeride çipli ve "Kategori yok" kartlarının meta satırı aynı yükseklikte', galeriSira);
  await ekran(page, 's1-10-galeri-1366', true);
  await ctx.close();
}

/* ---------------------------------------------------------------- 1366 koyu: S1-06 */
async function koyuMasaustu(browser) {
  const ctx = await baglam(browser, 1366, 'dark');
  const page = await ctx.newPage();
  izle(page);
  await giris(page, 'genis');
  adim('S1-06: koyu temada seçili Tümü çipi');
  await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=galeri');
  const c = await page.evaluate(() => {
    const t = document.getElementById('filtre-tumu');
    const s = getComputedStyle(t);
    const zemin = getComputedStyle(document.getElementById('filtre-form')).backgroundColor;
    return { aktif: t.classList.contains('aktif'), cip: s.backgroundColor, yazi: s.color, zemin };
  });
  kontrol(c.aktif, 'S1-06 Tümü seçili');
  const cz = renk(c.cip), fz = renk(c.zemin), y = renk(c.yazi);
  kontrol(kontrast(cz, fz) >= 3, 'S1-06 seçili Tümü çipi süzgeç kartından ayırt edilir (≥ 3:1)', { ...c, oran: kontrast(cz, fz).toFixed(2) });
  kontrol(kontrast(cz, y) >= 4.5, 'S1-06 Tümü çipinin yazısı okunur (≥ 4,5:1)', kontrast(cz, y).toFixed(2));
  await ekran(page, 's1-06-tumu-koyu-1366');
  await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=galeri&boy=96');
  await ekran(page, 's1-10-galeri-koyu-1366', true);
  await ctx.close();
}

/* ---------------------------------------------------------------- 390 açık ve koyu */
async function telefon(browser, tema) {
  const ctx = await baglam(browser, 390, tema);
  const page = await ctx.newPage();
  izle(page);
  await giris(page, 'genis');
  const e = '390-' + tema;

  adim(e + ' S1-03: durum sekmeleri ve ekleyen adı');
  for (const g of ['tablo', 'kart', 'galeri']) {
    await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=' + g + '&boy=96');
    const s = await page.evaluate(() => Array.from(document.querySelectorAll('#kayit-sonuclari .sekmeler .sekme')).map((x) => { const r = x.getBoundingClientRect(); return [x.textContent.trim().replace(/\s+/g, ' '), Math.round(r.left), Math.round(r.right)]; }));
    const disarida = s.filter((x) => x[2] > 390 || x[1] < 0);
    kontrol(s.length === 5 && disarida.length === 0, e + ' S1-03 ' + g + ': beş sekmenin hepsi ekranda (2.6.3: Reddedilen)', disarida);
    await tasmaYok(page, e + ' ' + g);
    if (g === 'tablo') {
      const bol = await page.evaluate(() => {
        const sonuc = [];
        document.querySelectorAll('#kayit-sonuclari td.k-ekleyen').forEach((td) => {
          const w = document.createTreeWalker(td, NodeFilter.SHOW_TEXT);
          let n;
          while ((n = w.nextNode())) {
            const i = n.textContent.indexOf('Uzunsoyadlıoğlu');
            if (i < 0) continue;
            const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + 'Uzunsoyadlıoğlu'.length);
            const satir = new Set(Array.from(r.getClientRects()).map((x) => Math.round(x.top)));
            sonuc.push(satir.size);
          }
        });
        return sonuc;
      });
      kontrol(bol.length > 0 && bol.every((x) => x === 1), e + ' S1-03 "Uzunsoyadlıoğlu" kelime ortasından bölünmez', bol);
      adim(e + ' S1-13: seçim kutuları');
      const kutu = await page.evaluate(() => {
        const h = document.getElementById('sec-hepsi').getBoundingClientRect();
        const s = Array.from(document.querySelectorAll('#kayit-sonuclari .kayit-sec')).map((x) => { const r = x.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; });
        return { hepsi: [Math.round(h.width), Math.round(h.height)], satir: s.slice(0, 3) };
      });
      kontrol(kutu.satir.length && kutu.satir.every((x) => Math.abs(x[0] - kutu.hepsi[0]) <= 1 && Math.abs(x[1] - kutu.hepsi[1]) <= 1), e + ' S1-13 satır kutuları "Sayfadakileri seç" ile aynı boyda', kutu);
    }
    if (g === 'kart' || g === 'galeri') {
      const yer = await page.evaluate((g) => Array.from(document.querySelectorAll('#kayit-sonuclari ' + (g === 'kart' ? '.kayit-kart' : '.galeri-kart'))).map((k) => {
        const r = k.getBoundingClientRect(), d = k.querySelector('.detay-dugme').getBoundingClientRect();
        return [Math.round(d.left - r.left), Math.round(r.bottom - d.bottom)];
      }), g);
      const sol = new Set(yer.map((x) => x[0]));
      kontrol(sol.size <= 1 || (Math.max(...sol) - Math.min(...sol)) <= 2, e + ' S1-09 ' + g + ': Detay her kartta aynı yerde', [...sol]);
    }
    await ekran(page, 's1-03-' + g + '-' + e, false);
  }

  adim(e + ' S1-12: boş araç kutusu (390)');
  for (const kid of [T.olu, T.yeni]) {
    await kayitAc(page, kid);
    const ak = await aracKutusu(page);
    kontrol(ak === null, e + ' S1-12 araç çubuğu gizliyken görsel alanının dibinde boş kutu kalmaz (#' + kid + ')', ak);
    if (kid === T.olu) await ekran(page, 's1-12-gorsel-yok-' + e);
  }

  adim(e + ' S1-11: toplu onay çubuğu seçim araç çubuğunu örtmez');
  await page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&gorunum=tablo');
  await page.locator('#kayit-sonuclari .kayit-sec:not([disabled])').first().check();
  await page.click('#toplu-arac [data-toplu="1"]');
  await page.waitForTimeout(300);
  const tk = { cubuk: await dikdortgen(page, '#kp-onay'), arac: await dikdortgen(page, '#toplu-arac') };
  kontrol(tk.cubuk && tk.arac && !ortusur(tk.cubuk, tk.arac), e + ' S1-11 toplu onay çubuğu "Onayı kaldır / Seçimi bırak" düğmelerini örtmez', tk);
  const gorunur = await page.evaluate(() => { const r = document.getElementById('kp-onay').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; });
  kontrol(gorunur, e + ' S1-11 toplu onay çubuğu ekranda görünür');
  await tasmaYok(page, e + ' toplu onay');
  await ekran(page, 's1-11-toplu-onay-' + e);
  if (tk.cubuk) await page.click('#kp-onay-vazgec');

  adim(e + ' Devir: dönem satırı');
  await page.goto(PANEL + '/kayitlar?durum=bekleyen');
  const d = await page.evaluate(() => {
    const s = document.getElementById('sonuc-sayi');
    if (!s) return null;
    const r = new Set(Array.from(s.getClientRects()).map((x) => Math.round(x.top)));
    return { metin: s.textContent.trim(), satir: r.size, ozet: document.querySelector('.sonuc-ozeti').textContent.replace(/\s+/g, ' ').trim() };
  });
  kontrol(d && /^\d+ kayıt inceleme bekliyor$/.test(d.metin) && d.satir === 1, e + ' Devir: "N kayıt inceleme bekliyor" tek satır', d);
  kontrol(d && d.ozet.indexOf('· inceleme bekliyor') < 0, e + ' Devir: bağlamsız "· inceleme bekliyor" yok', d && d.ozet);
  await tasmaYok(page, e + ' bekleyen');
  await page.evaluate(() => document.querySelector('.sonuc-ozeti').scrollIntoView({ block: 'center' }));
  await ekran(page, 'devir-donem-satiri-' + e);
  await ctx.close();
}

/* ---------------------------------------------------------------- görüntüleyici: S1-05 */
async function goruntuleyici(browser) {
  const ctx = await baglam(browser, 1366, 'light');
  const page = await ctx.newPage();
  izle(page);
  await giris(page, 'okur');
  adim('S1-05: görüntüleyicide kısayol ipucu ve taslak notu');
  await kayitAc(page, T.ids[0]);
  const ipucu = await page.evaluate(() => { const e = document.getElementById('m-kisayol-ipucu'); return e ? e.innerText.replace(/\s+/g, ' ').trim() : ''; });
  kontrol(!/O onayla|U geri al|S soru|D düzenle|Del sil/.test(ipucu) && /Esc kapat/.test(ipucu), 'S1-05 kısayol ipucu yetkiye göre', ipucu);
  const taslak = await page.evaluate(() => { const e = document.getElementById('m-taslak-notu'); return e ? e.offsetParent !== null : 'yok'; });
  kontrol(taslak === false, 'S1-05 yorum formu yokken taslak notu gizli', taslak);
  await ekran(page, 's1-05-goruntuleyici-pencere-1366');
  await ctx.close();
  const ctx2 = await baglam(browser, 1366, 'light');
  const p2 = await ctx2.newPage();
  izle(p2);
  await giris(p2, 'genis');
  await kayitAc(p2, T.ids[1]);
  const ipucu2 = await p2.evaluate(() => document.getElementById('m-kisayol-ipucu').innerText.replace(/\s+/g, ' ').trim());
  kontrol(/O onayla ve sonraki/.test(ipucu2) && /S soru/.test(ipucu2) && /D düzenle/.test(ipucu2), 'S1-05 onay yetkilisinde kısayollar duruyor', ipucu2);
  await ctx2.close();
}

(async () => {
  const browser = await chromium.launch();
  const bolumler = [['genisMasaustu', () => genisMasaustu(browser)], ['koyuMasaustu', () => koyuMasaustu(browser)],
    ['telefon-light', () => telefon(browser, 'light')], ['telefon-dark', () => telefon(browser, 'dark')], ['goruntuleyici', () => goruntuleyici(browser)]];
  for (const [ad, f] of bolumler) {
    try { await f(); } catch (e) { hatalar.push(ad + ' bölümü yarıda kaldı: ' + (e && e.message)); process.stdout.write('  ✗ ' + ad + ' yarıda: ' + (e && e.message) + '\n'); }
  }
  await browser.close();
  kontrol(konsol.length === 0, 'konsol ve sayfa hatası yok', konsol.slice(0, 5));
  process.stdout.write('\nGEÇEN ' + gecen + ' / HATALI ' + hatalar.length + '\n');
  if (hatalar.length) { process.stdout.write('HATALAR:\n - ' + hatalar.join('\n - ') + '\n'); process.exit(1); }
  process.stdout.write('TAMAM\n');
})();
