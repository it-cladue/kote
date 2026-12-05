/* 2.6.0-P (düzeltme turu): çok sayıda bekleyen küçük resim. Sunucu dış indirmeyi aynı anda 2 tane yaptığı için 4 sn / 10 sn'lik
   iki deneme yetmiyordu; panel.js 10 sn'den sonra da 2 dakikaya kadar sormaya devam eder. Bu senaryo: personel 880'in 12 önbelleksiz
   Gyazo görseli (sahte Gyazo her yanıtı 1 sn geciktirir) ve 1 ölü link (404). Hepsi 45 sn içinde sayfa yenilenmeden gelmeli;
   ölü linkin kutusu "Link açılmıyor" (.acilmadi) olmalı. tests/test_v260_p_gorsel.py çalıştırır. Ortam: PANEL_URL, OLU_KAYIT, BEKLEYEN_ADET. */
'use strict';
const { chromium } = require('playwright');
const path = require('path');

const PANEL = process.env.PANEL_URL;
const OLU = process.env.OLU_KAYIT;
const ADET = +process.env.BEKLEYEN_ADET;
const EKRAN = process.env.EKRAN_KLASOR || '';
const SIFRE = 'Test-Password-123!';
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }

(async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ locale: 'tr-TR', viewport: { width: 1280, height: 900 } });
    await context.addInitScript(() => { window.KP_YOKLAMA_MS = 600000; });
    const page = await context.newPage();
    const hatalar = [];
    page.on('pageerror', (e) => hatalar.push(String(e)));
    await page.goto(PANEL + '/giris');
    await page.fill('#giris-kullanici', 'testadmin');
    await page.fill('#giris-sifre', SIFRE);
    await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
    const t0 = Date.now();
    await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo&q=880');
    const ilk = await page.$$eval('#kayit-sonuclari img[data-mini]', (l) => l.map((i) => i.getAttribute('data-bekliyor')));
    dogrula(ilk.length === ADET + 1 && ilk.every((v) => v === '1'), 'ilk yüklemede hepsi data-bekliyor="1": ' + JSON.stringify(ilk));
    await page.waitForFunction((olu) => {
      const imgs = Array.from(document.querySelectorAll('#kayit-sonuclari tr.kayit:not([data-id="' + olu + '"]) img[data-mini]'));
      return imgs.length && imgs.every((i) => !i.hasAttribute('data-bekliyor') && /[?&]t=\d+/.test(i.getAttribute('src')) && i.complete && i.naturalWidth > 0 && i.naturalWidth !== 400);
    }, OLU, { timeout: 45000, polling: 500 }).catch(async (e) => {
      const durum = await page.$$eval('#kayit-sonuclari img[data-mini]', (l) => l.map((i) => [i.getAttribute('data-bekliyor'), i.getAttribute('src'), i.naturalWidth, i.closest('.mini-kutu') && i.closest('.mini-kutu').className]));
      throw new Error(String(e) + '\nDURUM ' + JSON.stringify(durum));
    });
    process.stdout.write('HEPSI GELDİ ' + ((Date.now() - t0) / 1000).toFixed(1) + ' sn\n');
    await page.waitForSelector('tr.kayit[data-id="' + OLU + '"] .mini-kutu.acilmadi', { timeout: 30000 });
    const kalan = await page.$$eval('#kayit-sonuclari img[data-bekliyor]', (l) => l.length);
    dogrula(kalan === 0, 'bekleyen kalmadı: ' + kalan);
    if (EKRAN) await page.screenshot({ path: path.join(EKRAN, 'p260-cok-bekleyen-geldi.png') });
    dogrula(hatalar.length === 0, 'sayfa hataları: ' + hatalar.join(' | '));
    await context.close();
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
