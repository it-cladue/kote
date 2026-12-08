/* 2.6.3: "Reddet" uçtan uca tarayıcı senaryosu (tests/test_v263_reddet.py çalıştırır; Node + Playwright yoksa atlanır).
   Tohum: onayci (OF onay) ve 6 onay bekleyen kayıt.
   Beklenen: kayıt penceresinde Reddet → neden → rozet "Reddedildi", onay özeti "Reddeden: … / Neden: …", sekme sayaçları değişir →
   Reddi geri al; R kısayolu neden çubuğunu açar; Bekleyen onaylar satırında Reddet → satır kalkar, toplam düşer → "Geri al" geri
   getirir; 1366 ve 390 px'te durum sekmeleri taşmaz (390'da beş sekme tek satır). Tarayıcı confirm()/prompt() kutusu açılmaz.
   Ortam: PANEL_URL, EKRAN_KLASOR (ekran görüntüleri). */
'use strict';
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '/tmp/kanit-ekran/p263';
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function bekle(ms) { await new Promise((r) => setTimeout(r, ms)); }

async function oturum(browser, genislik, yukseklik) {
  const context = await browser.newContext({ viewport: { width: genislik, height: yukseklik }, locale: 'tr-TR' });
  await context.addInitScript(() => { window.KP_YOKLAMA_MS = 1500; });
  const page = await context.newPage();
  const hatalar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('dialog', async (d) => { hatalar.push('beklenmeyen tarayıcı penceresi: ' + d.message()); await d.dismiss(); });
  await page.goto(PANEL + '/giris');
  await page.fill('#giris-kullanici', 'onayci');
  await page.fill('#giris-sifre', SIFRE);
  await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
  return { context, page, hatalar };
}
async function sayac(page, ad) { return parseInt((await page.textContent('#sayac-' + ad)).trim(), 10); }
async function sekmeTasmasi(page) {
  return page.evaluate(() => {
    const s = document.querySelector('.kayit-sayfa .sekmeler') || document.querySelector('.sekmeler');
    const l = Array.prototype.slice.call(document.querySelectorAll('.sekmeler a.sekme'));
    const ust = l.map((x) => Math.round(x.getBoundingClientRect().top));
    const sag = Math.max.apply(null, l.map((x) => x.getBoundingClientRect().right));
    return { adet: l.length, tekSatir: ust.every((t) => Math.abs(t - ust[0]) <= 2), sagTasma: sag - window.innerWidth,
             sayfaTasma: document.documentElement.scrollWidth - window.innerWidth, icTasma: s ? s.scrollWidth - s.clientWidth : 0 };
  });
}
async function pencereAc(page, id) {
  await page.click('tr.kayit[data-id="' + id + '"] td.k-personel');
  await page.waitForFunction((i) => { const m = document.getElementById('modal'); const b = document.querySelector('#m-butonlar button');
    return m && !m.classList.contains('gizli') && b && !b.disabled && (document.getElementById('modal-baslik').textContent || '').indexOf(String(i)) >= 0; }, id, { timeout: 15000 });
}

(async () => {
  const browser = await chromium.launch();
  try {
    /* ------------------------------------------------ 1366: kayıt penceresi */
    adim('1366: Kayıtlar, Reddet → neden');
    let { context, page, hatalar } = await oturum(browser, 1366, 900);
    await page.goto(PANEL + '/kayitlar?donem=hepsi&durum=bekleyen');
    let t = await sekmeTasmasi(page);
    dogrula(t.adet === 5 && t.sagTasma <= 0 && t.sayfaTasma <= 0, '1366 sekmeler taşmamalı: ' + JSON.stringify(t));
    const idler = await page.$$eval('tr.kayit[data-id]', (l) => l.map((x) => x.getAttribute('data-id')));
    dogrula(idler.length === 6, '6 bekleyen satır olmalı: ' + idler.length);
    const bek0 = await sayac(page, 'bekleyen');
    await pencereAc(page, idler[0]);
    dogrula(await page.isVisible('#m-butonlar button[data-islem="reddet"]'), 'Reddet düğmesi görünmeli');
    const sinif = await page.getAttribute('#m-butonlar button[data-islem="reddet"]', 'class');
    dogrula(sinif.indexOf('tehlike') < 0 && sinif.indexOf('uyari') >= 0, 'Reddet uyarı tonunda (tehlike değil): ' + sinif);
    await page.click('#m-butonlar button[data-islem="reddet"]');
    await page.waitForSelector('#kp-onay:not(.gizli) #kp-onay-sebep', { state: 'visible' });
    dogrula((await page.getAttribute('#kp-onay-sebep', 'maxlength')) === '300', 'neden alanı 300 karakter');
    await page.fill('#kp-onay-sebep', 'Görsel başka üyeye ait');
    await page.screenshot({ path: EKRAN + '/1366-reddet-neden.png' });
    await page.click('#kp-onay-evet');
    await page.waitForSelector('#m-red:not(.gizli)', { timeout: 10000 });
    const ozet = await page.textContent('#m-onay-ozet');
    dogrula(ozet.indexOf('Reddeden: onayci') >= 0 && ozet.indexOf('Neden: Görsel başka üyeye ait') >= 0, 'onay özeti: ' + ozet);
    dogrula(await page.isVisible('#m-butonlar button[data-islem="red-geri"]') && await page.isVisible('#m-butonlar button[data-islem="kt"][data-deger="1"]'),
      'reddedilmiş kayıtta Reddi geri al ve Onayla');
    dogrula(!(await page.$('#m-butonlar button[data-islem="reddet"]')), 'reddedilmiş kayıtta Reddet yok');
    dogrula(await sayac(page, 'bekleyen') === bek0 - 1 && await sayac(page, 'reddedilen') === 1, 'sekme sayaçları: bekleyen -1, reddedilen +1');
    const rozet = await page.textContent('tr.kayit[data-id="' + idler[0] + '"] .durum-rozet');
    dogrula(rozet.trim() === 'Reddedildi', 'satır rozeti Reddedildi: ' + rozet);
    await page.screenshot({ path: EKRAN + '/1366-reddedildi.png' });
    adim('Reddi geri al');
    await page.click('#m-butonlar button[data-islem="red-geri"]');
    await page.waitForSelector('#m-butonlar button[data-islem="reddet"]', { timeout: 10000 });
    dogrula(await page.isHidden('#m-red'), 'geri almada rozet kalkar');
    dogrula(await sayac(page, 'bekleyen') === bek0 && await sayac(page, 'reddedilen') === 0, 'geri almada sayaçlar döner');

    adim('R kısayolu');
    await page.focus('#modal-baslik');
    await page.keyboard.press('r');
    await page.waitForSelector('#kp-onay:not(.gizli) #kp-onay-sebep', { state: 'visible' });
    await page.keyboard.type('Kısayolla');
    await page.keyboard.press('Enter');
    await page.waitForSelector('#m-red:not(.gizli)', { timeout: 10000 });
    dogrula((await page.textContent('#m-onay-ozet')).indexOf('Neden: Kısayolla') >= 0, 'R kısayolu nedenle reddeder');
    dogrula((await page.textContent('#m-kisayol-ipucu')).indexOf('R reddet') < 0 || await page.isHidden('#m-kisayol-ipucu [data-kisayol="red"]'),
      'reddedilmiş kayıtta R ipucu gizli');
    await page.keyboard.press('Escape');
    await bekle(300);
    adim('Reddedilen sekmesi');
    await page.goto(PANEL + '/kayitlar?donem=hepsi&durum=reddedilen');
    const redIdler = await page.$$eval('tr.kayit[data-id]', (l) => l.map((x) => x.getAttribute('data-id')));
    dogrula(redIdler.length === 1 && redIdler[0] === idler[0], 'Reddedilen sekmesinde yalnız reddedilen: ' + redIdler);
    dogrula(hatalar.length === 0, 'sayfa hatası olmamalı: ' + hatalar.join(' | '));
    await context.close();

    /* ------------------------------------------------ 1366: Bekleyen onaylar */
    adim('Bekleyen onaylar: satırda Reddet → Geri al');
    ({ context, page, hatalar } = await oturum(browser, 1366, 900));
    await page.goto(PANEL + '/bekleyen');
    await page.waitForSelector('.bo-satir [data-bo-reddet]');
    const toplam0 = parseInt((await page.textContent('[data-bo-sayi="toplam"]')).trim(), 10);
    dogrula(toplam0 === 5, 'Bekleyen toplam 5 olmalı (biri reddedildi): ' + toplam0);
    const ilk = await page.getAttribute('.bo-satir:not(.cikarildi)', 'data-id');
    await page.click('.bo-satir[data-id="' + ilk + '"] [data-bo-reddet]');
    await page.waitForSelector('#bo-onay-cubugu:not(.gizli) #bo-onay-sebep', { state: 'visible' });
    dogrula((await page.textContent('#bo-onay-evet')).trim() === 'Evet, reddet', 'çubuk düğmesi "Evet, reddet"');
    await page.fill('#bo-onay-sebep', 'Bekleyen sayfasından');
    await page.click('#bo-onay-evet');
    await page.waitForSelector('.bo-satir[data-id="' + ilk + '"].cikarildi', { state: 'attached', timeout: 10000 });
    await page.waitForFunction((n) => parseInt(document.querySelector('[data-bo-sayi="toplam"]').textContent, 10) === n - 1, toplam0);
    await page.screenshot({ path: EKRAN + '/1366-bekleyen-reddet.png' });
    await page.click('#toast button[data-toast-geri]');
    await page.waitForFunction((i) => { const li = document.querySelector('.bo-satir[data-id="' + i + '"]'); return li && !li.classList.contains('cikarildi'); }, ilk, { timeout: 10000 });
    await page.waitForFunction((n) => parseInt(document.querySelector('[data-bo-sayi="toplam"]').textContent, 10) === n, toplam0);
    // toplu onay çubuğu sonradan açılınca yine "Evet, onayla" (neden alanı gizli)
    await page.click('[data-bo-toplu="proje"], [data-bo-toplu="bant"]');
    await page.waitForSelector('#bo-onay-cubugu:not(.gizli)');
    dogrula((await page.textContent('#bo-onay-evet')).trim() === 'Evet, onayla' && await page.isHidden('#bo-onay-sebep'), 'toplu onay çubuğu eski hâlinde');
    await page.click('#bo-onay-vazgec');
    dogrula(hatalar.length === 0, 'sayfa hatası olmamalı: ' + hatalar.join(' | '));
    await context.close();

    /* ------------------------------------------------ 390: sekmeler */
    adim('390: beş sekme taşmaz');
    ({ context, page, hatalar } = await oturum(browser, 390, 844));
    await page.goto(PANEL + '/kayitlar?donem=hepsi&durum=reddedilen');
    t = await sekmeTasmasi(page);
    await page.screenshot({ path: EKRAN + '/390-sekmeler.png' });
    dogrula(t.adet === 5 && t.sagTasma <= 0 && t.sayfaTasma <= 0 && t.tekSatir, '390 sekmeler tek satır ve taşmasız: ' + JSON.stringify(t));
    dogrula((await page.innerText('a.sekme.reddedilen')).replace(/\s+/g, ' ').trim().indexOf('Red ') === 0, 'telefonda kısa ad "Red"');
    dogrula(hatalar.length === 0, 'sayfa hatası olmamalı: ' + hatalar.join(' | '));
    await context.close();
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stdout.write(String(e && e.stack || e) + '\n'); process.exit(1); });
