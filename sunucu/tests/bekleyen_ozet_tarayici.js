/* 2.3.8: "Bekleyen özeti" için uçtan uca tarayıcı senaryosu (tests/test_bekleyen_ozet_238.py çalıştırır; Node + Playwright yoksa atlanır).
   2.5.0 (D) yeniden yazıldı: hatırlatma penceresi ve "Hatırlatmalar (N)" düğmesi yok. Yeni özet kart + ses olarak gelir; zilde
   yalnız TEK sabit satır ("Onayınızı bekleyen N kayıt var…") durur, özet satırları listede ayrıca görünmez; yeni özet öncekinin
   yerine geçer (eski satır silinir, kartı kalkar); eski tür kayıt hatırlatması da pencere açmaz.
   Ortam: PANEL_URL (waitress), YARDIMCI_URL (testin veritabanı yardımcısı). */
'use strict';
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const YARDIMCI = process.env.YARDIMCI_URL;
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function islem(ad, veri) {
  const r = await fetch(YARDIMCI + '/' + ad, { method: 'POST', body: JSON.stringify(veri || {}) });
  if (!r.ok) throw new Error('yardımcı ' + ad + ' ' + r.status + ' ' + await r.text());
  return r.json();
}
async function bekle(ms) { await new Promise((r) => setTimeout(r, ms)); }

const SES_SAHTE = `
  window.KP_YOKLAMA_MS = 500;
  window.__ses = { tonlar: [] };
  function SahteAC() { this.state = 'suspended'; this.currentTime = 0; this.destination = {}; }
  SahteAC.prototype.resume = function () { this.state = 'running'; return Promise.resolve(); };
  SahteAC.prototype.createOscillator = function () { return { type: '', frequency: { setValueAtTime: function (v) { window.__ses.tonlar.push(v); } }, connect: function () {}, start: function () {}, stop: function () {} }; };
  SahteAC.prototype.createGain = function () { return { gain: { setValueAtTime: function () {}, exponentialRampToValueAtTime: function () {} }, connect: function () {} }; };
  window.AudioContext = SahteAC; window.webkitAudioContext = SahteAC;
`;
async function tonlar(page) { return page.evaluate(() => window.__ses.tonlar.length); }
async function popupAcik(page) { return page.evaluate(() => { const h = document.getElementById('hatirlatma-popup'); return !!h && !h.classList.contains('gizli'); }); }

(async () => {
  const browser = await chromium.launch();
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'tr-TR' });
  await context.addInitScript(SES_SAHTE);
  const page = await context.newPage();
  const hatalar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  try {
    adim('giriş');
    await page.goto(PANEL + '/giris');
    await page.fill('#giris-kullanici', 'testadmin');
    await page.fill('#giris-sifre', SIFRE);
    await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
    await page.waitForSelector('#zil');
    await bekle(1200);
    await page.mouse.click(4, 400);

    adim('yeni bekleyen özeti: kart + ses, pencere açılmaz');
    let once = await tonlar(page);
    const oz1 = await islem('ozet');
    const kart1 = page.locator('.bp-kart.hatirlatma[data-bp-key="mesaj:' + oz1.id + '"]');
    await kart1.waitFor({ timeout: 3000 });
    dogrula((await kart1.innerText()).includes('Onayınızı bekleyen 1 kayıt var'), 'kart metni: ' + await kart1.innerText());
    await bekle(1500);
    dogrula(!(await popupAcik(page)), 'bekleyen özeti hatırlatma penceresini kendiliğinden açmamalı');
    dogrula((await tonlar(page)) - once === 3, 'bekleyen özeti hatırlatma sesi (üç ton) çalmalı');
    dogrula(await kart1.isVisible(), 'hatırlatma kartı kalıcı olmalı');

    adim('zil: tek sabit satır, pencere düğmesi yok');
    dogrula(!(await page.$('#hatirlatma-popup')) && !(await page.$('#bildirim-hp-ac')), 'hatırlatma penceresi ve düğmesi olmamalı');
    await page.click('#zil');
    await page.waitForSelector('#bildirim-bekleyen:not(.gizli)', { timeout: 3000 });
    const sabit = await page.locator('#bildirim-bekleyen').innerText();
    dogrula(/^Onayınızı bekleyen \d+ kayıt var/.test(sabit.trim()), 'sabit satır: ' + sabit);
    dogrula((await page.locator('#bildirim-bekleyen').getAttribute('href')) === '/bekleyen?bant=en_eski', 'sabit satır Bekleyen onaylar sayfasına gitmeli');
    const zil = await page.locator('#bildirim-liste').innerText();
    dogrula(!zil.includes('Onayınızı bekleyen'), 'özet satırı listede ayrıca görünmemeli: ' + zil);
    dogrula((await page.locator('#zil-sayi').innerText()).trim() === '1', 'rozet hatırlatmayı tek satır saymalı');
    await page.keyboard.press('Escape');

    adim('sayfa yüklenince pencere açılmaz');
    await page.reload(); await bekle(1500);
    dogrula(!(await popupAcik(page)), 'ilk yüklemede pencere açılmamalı');
    await page.mouse.click(4, 400);

    adim('yeni özet öncekinin yerini alır');
    const oz2 = await islem('ozet');
    await page.locator('.bp-kart.hatirlatma[data-bp-key="mesaj:' + oz2.id + '"]').waitFor({ timeout: 3000 });
    dogrula((await islem('var', { id: oz1.id })).var === false, 'önceki özet satırı silinmeli');
    await bekle(1200);
    dogrula((await page.locator('.bp-kart[data-bp-key="mesaj:' + oz1.id + '"]:not(.cikiyor)').count()) === 0, 'önceki özetin kartı kalkmalı');

    adim('eski tür kayıt hatırlatması da pencere açmaz');
    const hat = await islem('hatirlatma');
    await page.locator('.bp-kart.hatirlatma[data-bp-key="mesaj:' + hat.id + '"]').waitFor({ timeout: 3000 });
    await bekle(800);
    dogrula(!(await popupAcik(page)), 'kayıt hatırlatması pencere açmamalı');
    await page.click('#zil');
    dogrula((await page.locator('#zil-sayi').innerText()).trim() === '1', 'iki hatırlatma satırı da rozette tek sayılmalı');
    await page.keyboard.press('Escape');

    dogrula(hatalar.length === 0, 'sayfa hataları: ' + hatalar.join(' | '));
    process.stdout.write('TAMAM\n');
  } catch (e) {
    process.stdout.write('HATA ' + (e && e.stack || e) + '\n');
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
