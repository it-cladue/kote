/* 2.6.0 (Takım S, paket S2): ana sayfa, Bekleyen onaylar, Rapor, Çıktı, Bildirimler, Liste karşılaştırma ve İşlem Geçmişi görünüm
   ölçümleri (tests/test_v260_s2_tarayici.py çalıştırır; Node + Playwright yoksa atlanır). 1366 px açık, 1366 px koyu ve 390 px
   açık tema. Ölçümler yumuşaktır: her sayfanın ekran görüntüsü alınır, bozukluklar sonda topluca raporlanır (çıkış kodu 1).
     S2-01 Bildirimler: 'Okundu işaretle' / 'Tümünü okundu işaretle' sonrası 'Yeni' rozeti kalkar, 'N okunmamış' azalır, zil güncellenir.
           Ters yön: sayfa açıkken zildeki 'Okundu' / 'Tümünü okundu işaretle' sayfadaki sayıyı ve 'Yeni' rozetlerini de günceller.
     S2-02 Bekleyen onaylar 390 px: bant çipleri ekranın içinde (sarılır); 'Projeye göre geciken' kart görünümünde, taşma yok.
     S2-03 Geciken özetinde 'Onay yetkilileri' sütunu.
     S2-05 İşlem Geçmişi 390 px: kart görünümü, işlem kodu tek satır, Hedef ve Ayrıntı ekranın içinde.
     S2-07 Liste karşılaştırma: eşleştirme hatası 3. bölümde ve sayfa oraya kayar.
     S2-09 Çıktı: 'Arama' etiketi tek satır, girdiler aynı hizada, Ekleyen kişi yer tutucusu kesilmez, proje çipi noktalı;
           açılıştaki hızlı dönem ('Bu ay') komşu düğmelerden ayrı (seçili) görünür.
     İşlem Geçmişi 390 px: projesi olmayan satırda boş 'Proje' başlığı görünmez. Rapor 390 px: son sütun başlığı kesilmez.
     S2-10 Rapor: tabloda yatay kaydırma yok (sıfır sütunlar gizli); onay oranı rozetinin rengi eşiğe göre ve kontrast ≥ 4,5.
     S2-11 Ana sayfa 390 px: tek kalan son KPI kartı tam genişlikte; görüntüleyicide açık soru kartı yok.
     S2-13 Liste karşılaştırma: dosya seçicisi 'Dosyayı yükle' düğmesiyle aynı yükseklikte ve biçimli.
   Her sayfada yatay taşma, konsol ve sayfa hatası olmamalı. Ortam: PANEL_URL, EKRAN_KLASORU. */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';

const bozuk = [];
const hatalar = [];
function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) { bozuk.push(mesaj); process.stdout.write('BOZUK ' + mesaj + '\n'); } }
async function ekran(page, ad, tam = true) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: tam }); }

function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/favicon/.test(m.text())) hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
  page.on('dialog', (d) => d.accept());
}

async function tasmaYok(page, mesaj) {
  const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  dogrula(g[0] <= g[1] + 1, mesaj + ': yatay taşma (scrollWidth ' + g[0] + ' > ' + g[1] + ')');
}

async function baglam(browser, genislik, tema) {
  const ctx = await browser.newContext({ viewport: { width: genislik, height: genislik < 700 ? 844 : 900 }, locale: 'tr-TR' });
  await ctx.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  return ctx;
}

async function giris(page, ad) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', ad);
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
}

// Öğenin metin rengi ile ilk opak arka planı arasındaki kontrast (WCAG); öğe yoksa null.
async function kontrast(page, secici) {
  return page.evaluate((s) => {
    const e = document.querySelector(s);
    if (!e) return null;
    const rgb = (t) => (t.match(/[\d.]+/g) || []).map(Number);
    const L = (c) => { const v = c.slice(0, 3).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
    let b = e, arka = null;
    while (b) { const c = rgb(getComputedStyle(b).backgroundColor); if (c.length >= 3 && (c.length < 4 || c[3] > 0.5)) { arka = c; break; } b = b.parentElement; }
    arka = arka || [255, 255, 255];
    const on = rgb(getComputedStyle(e).color);
    const a = L(on), z = L(arka);
    return Math.round(((Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05)) * 100) / 100;
  }, secici);
}

// ------------------------------------------------------------------ S2-01 / S2-08
async function bildirimler(page, et) {
  adim(et + ': Bildirimler okundu işaretleme (S2-01)');
  await page.goto(PANEL + '/bildirimler');
  const sayi = async () => page.evaluate(() => { const b = document.querySelector('[data-okunmamis-sayi]') || [...document.querySelectorAll('.sonuc-ozeti b')][1]; return b ? parseInt(b.textContent, 10) : null; });
  const zil = async () => page.evaluate(() => { const z = document.getElementById('zil-sayi'); return z && !z.classList.contains('gizli') ? parseInt(z.textContent, 10) : 0; });
  await page.waitForFunction(() => { const z = document.getElementById('zil-sayi'); return z && !z.classList.contains('gizli'); }, null, { timeout: 5000 }).catch(() => {});
  const n0 = await sayi(), z0 = await zil();
  dogrula(n0 >= 3, et + ' S2-01: tohumda en az 3 okunmamış bildirim bekleniyordu (' + n0 + ')');
  await ekran(page, et + '-01-bildirimler-once', false);
  const ilk = page.locator('.bildirim-satir.okunmamis').first();
  await ilk.locator('[data-bildirim-okundu]').click();
  await page.waitForTimeout(1500);
  const n1 = await sayi(), z1 = await zil();
  dogrula(n1 === n0 - 1, et + ' S2-01: tek satır okundu sonrası "N okunmamış" ' + n0 + ' → ' + n1 + ' (bir azalmalıydı)');
  const yeniKalan = await page.evaluate(() => { const r = document.querySelector('.bildirim-satir:not(.okunmamis)'); return r ? r.querySelectorAll('.durum-etiket.bekliyor').length : -1; });
  dogrula(yeniKalan === 0, et + ' S2-01: okundu işaretlenen satırda "Yeni" rozeti kaldı');
  dogrula(z1 === z0 - 1, et + ' S2-01: zil sayacı ' + z0 + ' → ' + z1 + ' (bir azalmalıydı)');
  await page.click('#bildirimler-tum-okundu');
  await page.waitForTimeout(1500);
  const n2 = await sayi(), z2 = await zil();
  const rozet = await page.$$eval('.bildirim-satir .durum-etiket.bekliyor', (x) => x.length);
  dogrula(n2 === 0 && rozet === 0, et + ' S2-01: "Tümünü okundu işaretle" sonrası ' + n2 + ' okunmamış ve ' + rozet + ' "Yeni" rozeti kaldı');
  dogrula(z2 === 0, et + ' S2-01: "Tümünü okundu işaretle" sonrası zil sayacı ' + z2);
  // S2-08: aynı eylemin tek adı, iki düğme aynı stil
  await page.click('#zil');
  await page.waitForSelector('#bildirim-kutu:not(.gizli)');
  const zilMetin = await page.textContent('#bildirim-temizle');
  dogrula(/Tümünü okundu işaretle/.test(zilMetin), et + ' S2-08: zildeki düğme "' + zilMetin + '"');
  const sesBaslik = await page.$eval('#bildirim-ses-turleri > span', (e) => e.textContent).catch(() => '');
  dogrula(/Hangi bildirimlerde/.test(sesBaslik), et + ' S2-08: zil ses türü satırı başlığı "' + sesBaslik + '"');
  await ekran(page, et + '-02-bildirimler-sonra', false);
}

// 2.6.0-S2 (inceleme): zilden okundu işaretleme Bildirimler sayfasındaki sayıyı ve 'Yeni' rozetlerini de günceller.
async function bildirimlerZilden(page, et) {
  adim(et + ': Bildirimler sayfası açıkken zilden okundu işaretleme (S2-01 ters yön)');
  await page.goto(PANEL + '/bildirimler');
  const durum = async () => page.evaluate(() => {
    const b = document.querySelector('[data-okunmamis-sayi]'), z = document.getElementById('zil-sayi');
    return { sayi: b ? parseInt(b.textContent, 10) : null, zil: z && !z.classList.contains('gizli') ? parseInt(z.textContent, 10) : 0,
      rozet: document.querySelectorAll('.bildirim-satir .durum-etiket.bekliyor').length,
      dugme: document.querySelectorAll('.bildirim-satir [data-bildirim-okundu]').length };
  });
  await page.waitForFunction(() => { const z = document.getElementById('zil-sayi'); return z && !z.classList.contains('gizli'); }, null, { timeout: 5000 }).catch(() => {});
  const d0 = await durum();
  dogrula(d0.sayi >= 3 && d0.rozet === d0.sayi, et + ' S2-01: tohumda okunmamış bildirim bekleniyordu (' + JSON.stringify(d0) + ')');
  await page.click('#zil');
  await page.waitForSelector('#bildirim-kutu:not(.gizli)');
  const ilk = page.locator('#bildirim-liste li.okunmamis[data-notify-id]').first();
  const key = await ilk.getAttribute('data-notify-id');
  await ilk.locator('[data-notify-okundu]').click();
  await page.waitForTimeout(1500);
  const d1 = await durum();
  const satirYeni = await page.evaluate((k) => { const r = [...document.querySelectorAll('.bildirim-satir[data-bildirim-key]')].find((x) => x.getAttribute('data-bildirim-key') === k); return r ? r.querySelectorAll('.durum-etiket.bekliyor').length + (r.classList.contains('okunmamis') ? 1 : 0) : -1; }, key);
  dogrula(d1.sayi === d0.sayi - 1 && d1.rozet === d0.rozet - 1 && satirYeni === 0,
    et + ' S2-01: zilden tek "Okundu" sonrası sayfa ' + JSON.stringify(d0) + ' → ' + JSON.stringify(d1) + ' (satır ' + satirYeni + ')');
  if (await page.$('#bildirim-kutu.gizli')) await page.click('#zil');
  await page.waitForSelector('#bildirim-kutu:not(.gizli)');
  await page.click('#bildirim-temizle');
  await page.waitForTimeout(1500);
  const d2 = await durum();
  dogrula(d2.zil === 0 && d2.sayi === 0 && d2.rozet === 0 && d2.dugme === 0,
    et + ' S2-01: zilden "Tümünü okundu işaretle" sonrası sayfa ' + JSON.stringify(d2) + ' (0 okunmamış, 0 "Yeni" rozeti bekleniyordu)');
  await ekran(page, et + '-02b-bildirimler-zilden', false);
}

// ------------------------------------------------------------------ S2-02 / S2-03
async function bekleyen(page, et, telefon) {
  adim(et + ': Bekleyen onaylar (S2-02, S2-03)');
  await page.goto(PANEL + '/bekleyen');
  const basliklar = await page.$$eval('.bo-geciken-tablo thead th', (x) => x.map((e) => e.textContent.trim()));
  dogrula(basliklar.includes('Onay yetkilileri'), et + ' S2-03: geciken tablosunda "Onay yetkilileri" sütunu yok (' + basliklar.join(', ') + ')');
  const cipler = await page.$$eval('.bo-cip', (x) => x.map((e) => { const r = e.getBoundingClientRect(); return [e.textContent.trim().replace(/\s+/g, ' '), Math.round(r.right)]; }));
  const disarida = cipler.filter((c) => c[1] > (telefon ? 390 : 1366));
  dogrula(!disarida.length, et + ' S2-02: ekran dışında kalan bant çipleri: ' + JSON.stringify(disarida));
  const kaydir = await page.$eval('.bo-bant-cipleri', (e) => e.scrollWidth - e.clientWidth);
  dogrula(kaydir <= 1, et + ' S2-02: bant çipleri yana kaydırılıyor (' + kaydir + ' px gizli)');
  const hucre = await page.$$eval('.bo-geciken-tablo th, .bo-geciken-tablo td', (x) => x.filter((e) => e.offsetParent).map((e) => Math.round(e.getBoundingClientRect().right)));
  const genis = Math.max(0, ...hucre);
  dogrula(genis <= (telefon ? 390 : 1366), et + ' S2-02: geciken tablosunda ekran dışına taşan hücre (sağ kenar ' + genis + ')');
  if (telefon) {
    const satir = await page.$$eval('.bo-geciken-tablo tbody tr', (x) => x.map((e) => Math.round(e.getBoundingClientRect().height)));
    dogrula(satir.length && Math.max(...satir) < 200, et + ' S2-02: geciken kartı çok yüksek (' + satir.join(', ') + ')');
    const sarmal = await page.$eval('.bo-geciken .tablo-sarmal', (e) => e.scrollWidth - e.clientWidth).catch(() => 0);
    dogrula(sarmal <= 1, et + ' S2-02: geciken tablosu yana kaydırılıyor (' + sarmal + ' px)');
  }
  await tasmaYok(page, et + ' Bekleyen onaylar');
  await ekran(page, et + '-03-bekleyen');
}

// ------------------------------------------------------------------ S2-05
async function denetim(page, et, telefon) {
  adim(et + ': İşlem Geçmişi (S2-05, S2-06)');
  await page.goto(PANEL + '/denetim');
  const metin = await page.textContent('.denetim-tablo tbody');
  dogrula(!/iki adim zorunlu|\{'OF'|Yeni: csv:/.test(metin), et + ' S2-06: ayrıntıda ham teknik değer var');
  if (telefon) {
    const thead = await page.$eval('.denetim-tablo thead', (e) => getComputedStyle(e).display);
    dogrula(thead === 'none', et + ' S2-05: telefonda tablo başlığı görünüyor (kart görünümü yok)');
    const kod = await page.$$eval('.denetim-tablo td.denetim-islem code', (x) => x.filter((e) => e.offsetParent).map((e) => [e.textContent, e.getClientRects().length]));
    const bolunen = kod.filter((k) => k[1] > 1);
    dogrula(kod.length && !bolunen.length, et + ' S2-05: işlem kodu bölünüyor: ' + JSON.stringify(bolunen.slice(0, 5)));
    const tasan = await page.$$eval('.denetim-tablo td', (x) => x.filter((e) => e.offsetParent && e.getBoundingClientRect().right > window.innerWidth + 1).length);
    dogrula(tasan === 0, et + ' S2-05: ekran dışına taşan ' + tasan + ' hücre');
    const etiket = await page.$eval('.denetim-tablo td.denetim-ayrinti', (e) => getComputedStyle(e, '::before').content).catch(() => '');
    dogrula(/Ayrıntı/.test(etiket), et + ' S2-05: Ayrıntı hücresinde başlık yok (' + etiket + ')');
    const bos = await page.$$eval('.denetim-tablo td[data-etiket]', (x) => x.filter((e) => e.offsetParent && !e.textContent.trim()).map((e) => e.getAttribute('data-etiket')));
    dogrula(bos.length === 0, et + ' S2-05: kartta içi boş başlık(lar) görünüyor: ' + JSON.stringify(bos.slice(0, 5)) + ' (' + bos.length + ')');
  }
  await tasmaYok(page, et + ' İşlem Geçmişi');
  await ekran(page, et + '-04-denetim');
}

// ------------------------------------------------------------------ S2-09
async function cikti(page, et, telefon) {
  adim(et + ': Çıktı (S2-09)');
  await page.goto(PANEL + '/disa-aktar');
  const o = await page.evaluate(() => {
    const lab = document.querySelector('label[for="cikti-q"]'), q = document.getElementById('cikti-q'), kat = document.getElementById('cikti-kategori');
    const ek = document.getElementById('cikti-ekleyen');
    const cs = getComputedStyle(ek), c = document.createElement('canvas').getContext('2d');
    c.font = cs.fontStyle + ' ' + cs.fontWeight + ' ' + cs.fontSize + ' ' + cs.fontFamily;
    const ic = ek.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
    const satir = parseFloat(getComputedStyle(lab).lineHeight) || 20;
    const etiketYuk = q.getBoundingClientRect().top - lab.getBoundingClientRect().top;
    const nokta = document.querySelector('.proje-cipleri .cip .cip-nokta');
    const cip = document.querySelector('.proje-cipleri .cip span');
    return { qTop: Math.round(q.getBoundingClientRect().top), katTop: Math.round(kat.getBoundingClientRect().top), etiketYuk, satir,
      yerTutucu: Math.ceil(c.measureText(ek.placeholder).width), ic: Math.floor(ic), nokta: nokta ? nokta.getBoundingClientRect().width : 0,
      cipYuk: cip ? Math.round(cip.getBoundingClientRect().height) : 0, t1: document.getElementById('cikti-tarih1').value };
  });
  if (!telefon) dogrula(Math.abs(o.qTop - o.katTop) <= 1, et + ' S2-09: "Arama" girdisi komşu girdilerden ' + (o.qTop - o.katTop) + ' px aşağıda');
  dogrula(o.etiketYuk <= o.satir * 1.5 + 8, et + ' S2-09: "Arama" etiketi tek satır değil (' + Math.round(o.etiketYuk) + ' px)');
  dogrula(o.yerTutucu <= o.ic, et + ' S2-09: Ekleyen kişi yer tutucusu kesik (' + o.yerTutucu + ' > ' + o.ic + ')');
  dogrula(o.nokta >= 8, et + ' S2-09: proje çipinde renk noktası yok');
  dogrula(o.cipYuk >= 30 && o.cipYuk <= 42, et + ' S2-09: proje çipi yüksekliği ' + o.cipYuk + ' (süzgeç çipi ölçüsü)');
  dogrula(/-01$/.test(o.t1), et + ' devir: Çıktı başlangıç tarihi ayın 1\'i değil (' + o.t1 + ')');
  const sec = await page.evaluate(() => {
    const s = document.querySelector('.hizli-donem .btn.secili'), k = s && [...s.parentNode.querySelectorAll('.btn')].find((b) => b !== s);
    if (!s || !k) return null;
    const a = getComputedStyle(s), b = getComputedStyle(k);
    return { ad: s.textContent.trim(), kenar: [a.borderTopColor, b.borderTopColor], renk: [a.color, b.color], kalinlik: [a.fontWeight, b.fontWeight] };
  });
  dogrula(sec && sec.ad === 'Bu ay', et + ' devir: Çıktı açılışta seçili hızlı dönem "Bu ay" değil (' + JSON.stringify(sec) + ')');
  dogrula(sec && sec.kenar[0] !== sec.kenar[1] && sec.renk[0] !== sec.renk[1], et + ' devir: Çıktı\'da seçili "Bu ay" komşu düğmeden ayırt edilmiyor (' + JSON.stringify(sec) + ')');
  await tasmaYok(page, et + ' Çıktı');
  await ekran(page, et + '-05-cikti');
}

// ------------------------------------------------------------------ S2-07 / S2-13
async function liste(page, et) {
  adim(et + ': Liste karşılaştırma (S2-13, S2-07)');
  await page.goto(PANEL + '/excel-kontrol');
  const o = await page.evaluate(() => {
    const f = document.getElementById('excel-kaynak'), b = document.querySelector('.yukleme-kutusu > .btn');
    const fs = getComputedStyle(f, '::file-selector-button'), bs = getComputedStyle(document.querySelector('.baslik-eylemler .btn'));
    return { f: Math.round(f.getBoundingClientRect().height), b: Math.round(b.getBoundingClientRect().height), fsArka: fs.backgroundColor, btnArka: bs.backgroundColor,
      fsKenar: fs.borderTopColor, btnKenar: bs.borderTopColor };
  });
  dogrula(Math.abs(o.f - o.b) <= 1, et + ' S2-13: dosya seçici ' + o.f + ' px, "Dosyayı yükle" ' + o.b + ' px');
  dogrula(o.fsArka === o.btnArka && o.fsKenar === o.btnKenar, et + ' S2-13: dosya seçici düğmesi panel düğmesi gibi değil (' + o.fsArka + ' / ' + o.btnArka + ')');
  await ekran(page, et + '-06-liste', false);
  await page.setInputFiles('#excel-kaynak', { name: 'liste.csv', mimeType: 'text/csv', buffer: Buffer.from('personel;uye\nP1;1\nP2;2\n') });
  await Promise.all([page.waitForNavigation(), page.click('.yukleme-kutusu > .btn')]);
  await page.selectOption('#kolon-personel', '');
  await Promise.all([page.waitForNavigation(), page.click('#excel-kontrol-form button[type="submit"]')]);
  await page.waitForTimeout(300);
  const h = await page.evaluate(() => {
    const e = document.getElementById('eslestirme-hata');
    const ilk = document.querySelector('#yukleme-baslik') && document.querySelector('#yukleme-baslik').closest('section').querySelector('.hata');
    if (!e) return { var: false, ilk: !!ilk };
    const r = e.getBoundingClientRect();
    return { var: true, gorunur: r.top >= 0 && r.bottom <= window.innerHeight, ilk: !!ilk, ucuncu: !!e.closest('section') && !!e.closest('section').querySelector('#eslestirme-baslik') };
  });
  dogrula(h.var && h.ucuncu && !h.ilk, et + ' S2-07: eşleştirme hatası 3. bölümde değil (' + JSON.stringify(h) + ')');
  dogrula(h.gorunur, et + ' S2-07: sayfa eşleştirme hatasına kaymadı');
  const k = await kontrast(page, '#eslestirme-hata');
  dogrula(k === null || k >= 4.5, et + ' S2-07: hata kontrastı ' + k);
  await ekran(page, et + '-07-liste-hata', false);
}

// ------------------------------------------------------------------ S2-10
async function rapor(page, et, telefon) {
  adim(et + ': Rapor (S2-10)');
  await page.goto(PANEL + '/rapor/personel?donem=hepsi');
  // Telefonda geniş veri tablosu kendi kutusunda yana kayabilir; masaüstünde sıfır sütunlar yüzünden kaymamalı.
  const kaydir = telefon ? 0 : await page.$eval('.po-tablo-sarici', (e) => e.scrollWidth - e.clientWidth).catch(() => 0);
  dogrula(kaydir <= 1, et + ' S2-10: rapor tablosu yana kaydırılıyor (' + kaydir + ' px; sıfır sütunlar)');
  // Her genişlikte: son sütun başlığı kendi metnini kesmez ('(b' gibi yarım başlık olmaz).
  const sonTh = await page.$eval('.po-tablo thead tr:first-child th:last-child', (e) => ({ m: e.textContent.trim(), s: e.scrollWidth, c: e.clientWidth })).catch(() => null);
  dogrula(sonTh && sonTh.s <= sonTh.c + 1, et + ' S2-10: rapor son sütun başlığı kesik (' + JSON.stringify(sonTh) + ')');
  const dusuk = await page.$('.po-oran.oran-dusuk');
  dogrula(!!dusuk, et + ' S2-10: düşük onay oranı rozetinin rengi eşiğe göre değil');
  for (const s of ['.po-oran.oran-dusuk', '.po-oran.oran-iyi', '.po-oran.oran-orta']) {
    const k = await kontrast(page, s);
    dogrula(k === null || k >= 4.5, et + ' S2-10: ' + s + ' kontrastı ' + k);
  }
  const renk = await page.evaluate(() => { const a = document.querySelector('.po-oran.oran-dusuk'), b = document.querySelector('.po-oran.oran-iyi'); return a && b ? [getComputedStyle(a).color, getComputedStyle(b).color] : null; });
  dogrula(!renk || renk[0] !== renk[1], et + ' S2-10: %0 ve %100 rozetleri aynı renkte');
  await tasmaYok(page, et + ' Rapor');
  await ekran(page, et + '-08-rapor');
}

// ------------------------------------------------------------------ S2-11
async function ana(page, et, telefon, soruVar) {
  adim(et + ': Ana sayfa KPI (S2-11)');
  await page.goto(PANEL + '/');
  const o = await page.evaluate(() => {
    const iz = document.querySelector('.kpi-izgara'), son = iz && iz.querySelector('.kpi:last-child');
    return { soru: !!document.querySelector('.kpi.soru'), izW: iz ? Math.round(iz.getBoundingClientRect().width) : 0, sonW: son ? Math.round(son.getBoundingClientRect().width) : 0,
      adet: iz ? iz.querySelectorAll('.kpi').length : 0 };
  });
  dogrula(o.soru === soruVar, et + ' S2-11: açık soru kartı ' + (o.soru ? 'görünüyor' : 'yok') + ' (beklenen ' + soruVar + ')');
  if (telefon && o.adet % 2 === 1) dogrula(Math.abs(o.izW - o.sonW) <= 1, et + ' S2-11: tek kalan son KPI kartı yarım genişlikte (' + o.sonW + ' / ' + o.izW + ')');
  await tasmaYok(page, et + ' Ana sayfa');
  await ekran(page, et + '-00-ana', false);
}

async function oturum(browser, genislik, tema, ad, isler) {
  const ctx = await baglam(browser, genislik, tema);
  const page = await ctx.newPage();
  izle(page);
  try {
    await giris(page, ad);
    for (const is of isler) {
      try { await is(page); } catch (e) { bozuk.push(genislik + '-' + tema + ' ' + ad + ': ' + e.message.split('\n')[0]); }
    }
  } finally {
    await ctx.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const [genislik, tema] of [[1366, 'light'], [1366, 'dark'], [390, 'light']]) {
      const et = genislik + '-' + tema, telefon = genislik < 700;
      await oturum(browser, genislik, tema, 'testadmin', [(p) => ana(p, et, telefon, true), (p) => bekleyen(p, et, telefon), (p) => denetim(p, et, telefon),
        (p) => cikti(p, et, telefon), (p) => liste(p, et), (p) => rapor(p, et, telefon)]);
      await oturum(browser, genislik, tema, 'gor', [(p) => ana(p, et + '-gor', telefon, false)]);
    }
    await oturum(browser, 1366, 'light', 'onayci', [(p) => bildirimler(p, '1366-light-onayci')]);
    await oturum(browser, 390, 'dark', 'onayci2', [(p) => bildirimlerZilden(p, '390-dark-onayci2')]);
  } finally {
    await browser.close();
  }
  if (hatalar.length) bozuk.push('Konsol / sayfa hataları: ' + JSON.stringify(hatalar.slice(0, 10)));
  if (bozuk.length) {
    process.stdout.write('SONUC ' + bozuk.length + ' bozukluk\n' + bozuk.map((b) => ' - ' + b).join('\n') + '\n');
    process.exit(1);
  }
  process.stdout.write('TAMAM\n');
})().catch((e) => { process.stdout.write('HATA ' + (e && e.stack || e) + '\n'); process.exit(1); });
