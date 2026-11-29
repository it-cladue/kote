/* 2.5.1 (H): "Manuel kayıt" başlığı için tarayıcı senaryosu — Kayıtlar kategori süzgeci, manuel satırın görünümü (başlık + küçük
   ham yazım) ve personel raporundaki tek "Manuel kayıt" sütunu; 1366 px ve 390 px.
   tests/test_v251_h.py tarafından çalıştırılır (Node + Playwright yoksa test atlanır).
   Ortam: PANEL_URL (waitress), EKRAN_KLASOR (ekran görüntüleri). */
'use strict';
const { chromium } = require('playwright');
const path = require('path');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '';
const SIFRE = 'Test-Password-123!';
const HAM = ['BTAGSIZ', '30 GÜN', 'SMS KANIT', 'DDST', 'CD', 'cd', 'TLSKRT'];

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad) {
  if (!EKRAN) return;
  const dosya = path.join(EKRAN, ad + '.png');
  await page.addStyleTag({ content: '.ust{position:static !important}' });
  await page.screenshot({ path: dosya, fullPage: true });
  process.stdout.write('EKRAN ' + dosya + '\n');
}
async function tasmaYok(page, ad) {
  const t = await page.evaluate(() => ({ s: document.documentElement.scrollWidth, c: document.documentElement.clientWidth }));
  dogrula(t.s <= t.c + 1, ad + ': yatay taşma ' + t.s + ' > ' + t.c);
}
async function oturum(browser, genislik) {
  const context = await browser.newContext({ viewport: { width: genislik, height: 900 }, deviceScaleFactor: 1, locale: 'tr-TR' });
  await context.addInitScript(() => { try { localStorage.setItem('kanit-panel-tema', 'light'); } catch (_) {} window.KP_YOKLAMA_MS = 600000; });
  const page = await context.newPage();
  const hatalar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  await page.goto(PANEL + '/giris');
  await page.fill('#giris-kullanici', 'testadmin');
  await page.fill('#giris-sifre', SIFRE);
  await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
  return { context, page, hatalar };
}

async function senaryo(browser, genislik) {
  adim('genislik ' + genislik);
  const { context, page, hatalar } = await oturum(browser, genislik);
  // 1. Kayıtlar: süzgeç seçenekleri yalnız başlıklar
  await page.goto(PANEL + '/kayitlar?durum=hepsi&gorunum=tablo&boy=96');
  const secenekler = await page.$$eval('#filtre-kategori option', (o) => o.map((x) => [x.value, x.textContent.trim()]));
  const degerler = secenekler.map((x) => x[0]);
  dogrula(degerler.includes('__manuel__') && secenekler.some((x) => x[1] === 'Manuel kayıt'), 'Manuel kayıt seçeneği yok: ' + JSON.stringify(secenekler));
  dogrula(degerler.includes('__bos__'), '(boş) seçeneği yok');
  HAM.forEach((h) => dogrula(!degerler.includes(h), 'ham yazım seçenekte: ' + h));
  ['btagsz', '30gün', 'DDS', 'DDT', 'CVPS'].forEach((h) => dogrula(degerler.includes(h), 'katalog başlığı yok: ' + h));
  // 2. Manuel kayıt süzgeci: satırlarda başlık + küçük ham yazım
  await page.goto(PANEL + '/kayitlar?durum=hepsi&gorunum=tablo&boy=96&kategori=__manuel__');
  dogrula(await page.$eval('#filtre-kategori', (s) => s.value) === '__manuel__', 'süzgeç seçili değil');
  const satirlar = await page.$$eval('tr.kayit', (t) => t.map((r) => {
    const m = r.querySelector('td.k-kategori .kategori-manuel'), h = r.querySelector('td.k-kategori .kategori-ham');
    return [m ? m.textContent.trim() : '', h ? h.textContent.trim() : '', h ? getComputedStyle(h).fontSize : ''];
  }));
  dogrula(satirlar.length === 9, 'manuel satır sayısı ' + satirlar.length);
  satirlar.forEach((s) => {
    dogrula(s[0] === 'Manuel kayıt', 'başlık çipi: ' + s[0]);
    dogrula(HAM.includes(s[1].replace(/^·\s*/, '')), 'ham yazım: ' + s[1]);
    dogrula(parseFloat(s[2]) < 13, 'ham yazım küçük değil: ' + s[2]);
  });
  const hucre = page.locator('tr.kayit td.k-kategori').first();
  await hucre.scrollIntoViewIfNeeded();
  dogrula(await hucre.locator('.kategori-manuel').isVisible(), 'çip görünmüyor');
  await ekran(page, 'kayitlar-manuel-' + genislik);
  // satır açılınca pencere ham yazımı gösterir
  await page.locator('tr.kayit').first().click();
  await page.waitForSelector('#kayit-modal:not(.gizli), dialog[open], .modal:not(.gizli)', { timeout: 10000 }).catch(() => {});
  await page.waitForFunction(() => /kayıttaki yazım/.test(document.body.innerText), null, { timeout: 10000 });
  await ekran(page, 'kayit-penceresi-' + genislik);
  if (genislik === 1366) {
    // düzenleyip kaydedince satır ham metne dönmez: çip ve küçük ham yazım kalır (panel.js kategoriHucre)
    const ilkId = await page.$eval('tr.kayit', (r) => r.getAttribute('data-id'));
    const hamOnce = await page.$eval('tr.kayit[data-id="' + ilkId + '"] td.k-kategori .kategori-ham', (e) => e.textContent.trim().replace(/^·\s*/, ''));
    await page.locator('#modal [data-eylem="duzenle"], #modal button:has-text("Düzenle")').first().click();
    // 2.5.1 (H2): Düzenle kategori listesi = katalog adları + kaydın kendi yazımı (seçili), başka ham yazım yok
    await page.waitForFunction(() => { const s = document.getElementById('m-kategori-secim'); return s && !s.disabled && s.options.length > 2; }, null, { timeout: 10000 });
    const duz = await page.$eval('#m-kategori-secim', (s) => ({ secili: s.value, ops: Array.from(s.options).map((o) => [o.value, o.textContent.trim(), o.selected]) }));
    const KATALOG = ['ARK', 'DDS', 'DDT', 'HGST', 'PRCST', 'LPST', 'CVPS', 'btagsz', '30gün', 'S.ARK', 'SMS'];
    const kendi = duz.ops.filter((o) => /\(kayıttaki yazım — Manuel kayıt\)$/.test(o[1]));
    dogrula(kendi.length === 1 && kendi[0][0] === hamOnce && kendi[0][2] && duz.secili === hamOnce, 'Düzenle kendi yazımı: ' + JSON.stringify(duz));
    dogrula(JSON.stringify(duz.ops.map((o) => o[0])) === JSON.stringify([''].concat(KATALOG, [hamOnce])), 'Düzenle listesi: ' + JSON.stringify(duz.ops));
    HAM.filter((h) => h !== hamOnce).forEach((h) => dogrula(!duz.ops.some((o) => o[0] === h), 'Düzenle listesinde başka ham yazım: ' + h));
    await ekran(page, 'duzenle-kategori-listesi-' + genislik);
    await page.fill('#modal form [name=aciklama]', 'tarayici duzenleme');
    await page.locator('#modal form button[type=submit]').first().click();
    await page.waitForFunction(() => /tarayici duzenleme/.test(document.getElementById('m-alanlar').innerText), null, { timeout: 10000 });
    const hucre2 = await page.$eval('tr.kayit[data-id="' + ilkId + '"] td.k-kategori', (e) => [
      e.querySelector('.kategori-manuel') ? e.querySelector('.kategori-manuel').textContent.trim() : '',
      e.querySelector('.kategori-ham') ? e.querySelector('.kategori-ham').textContent.trim() : '']);
    dogrula(hucre2[0] === 'Manuel kayıt' && hucre2[1].replace(/^·\s*/, '') === hamOnce, 'kayıt sonrası satır (yazım aynen kalmalı): ' + JSON.stringify(hucre2) + ' ' + hamOnce);
  }
  await page.keyboard.press('Escape');
  // 3. Rapor: tek "Manuel kayıt" sütunu
  await page.goto(PANEL + '/rapor/personel?donem=hepsi');
  const basliklar = await page.$$eval('.po-tablo thead th', (t) => t.map((x) => x.textContent.trim()));
  dogrula(basliklar.some((b) => b.includes('Manuel kayıt')), 'rapor Manuel kayıt sütunu yok: ' + JSON.stringify(basliklar));
  HAM.forEach((h) => dogrula(!basliklar.some((b) => b === h), 'rapor ham sütun: ' + h));
  const manuelTh = page.locator('th[data-po-manuel]').first();
  dogrula(/katalogda olmayan yazımlar/.test(await manuelTh.getAttribute('title')), 'Manuel sütun başlığında yazımlar yok');
  await page.locator('.po-tablo').first().scrollIntoViewIfNeeded();
  await ekran(page, 'rapor-manuel-sutun-' + genislik);
  await tasmaYok(page, 'rapor ' + genislik);
  // 4. Bekleyen onaylar: süzgeçte kararlı işaret, manuel satırda ham yazım görünür (telefonda da)
  await page.goto(PANEL + '/bekleyen?kategori=__manuel__');
  dogrula(await page.$eval('#bo-kategori', (s) => s.value) === '__manuel__', 'bekleyen süzgeci __manuel__ seçmedi');
  const boHam = await page.$$eval('.bo-satir:not(.gizli) .kategori-ham', (e) => e.filter((x) => x.offsetParent).map((x) => x.textContent.trim()));
  dogrula(boHam.length > 0 && boHam.every((h) => HAM.includes(h.replace(/^·\s*/, ''))), 'bekleyen ham yazım: ' + JSON.stringify(boHam));
  await ekran(page, 'bekleyen-manuel-' + genislik);
  await tasmaYok(page, 'bekleyen ' + genislik);
  dogrula(!hatalar.length, 'sayfa hatası: ' + hatalar.join(' | '));
  await context.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await senaryo(browser, 1366);
    await senaryo(browser, 390);
  } finally {
    await browser.close();
  }
  process.stdout.write('TAMAM\n');
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
