/* 2.5.0 (Takım A): rol katmanları için tarayıcı senaryosu (tests/test_v250_a.py çalıştırır; Node + Playwright yoksa atlanır).
   Süperadmin (firma yöneticisi, 'testadmin') ve sahip ('sahip1') ile 1366 px ve 390 px genişlikte: Yönetim menüsü, ana sayfa,
   İşlem Geçmişi. Süperadminde teknik hiçbir şey görünmez (Bot, Arşiv, Yedekler, ayarlar, API, Erişim, Sistem durumu, bot
   durumu, IP sütunu, teknik olaylar); sahipte görünür. Ortam: PANEL_URL, EKRAN_KLASORU (ekran görüntüleri). */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';
const TEKNIK = ['/bot', '/arsiv', '/yonetim/yedekler', '/yonetim/ayarlar', '/yonetim/api-anahtarlari', '/yonetim/erisim'];

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: true }); }

async function giris(page, ad) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', ad);
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('form button')]);
}

async function cikis(page) {
  const form = await page.$('.kullanici form[action="/cikis"], form[action="/cikis"]');
  if (form) { await Promise.all([page.waitForNavigation(), form.evaluate((f) => f.submit())]); }
}

async function tasmaYok(page, mesaj) {
  const genislik = await page.evaluate(() => [document.documentElement.scrollWidth, document.documentElement.clientWidth]);
  dogrula(genislik[0] <= genislik[1] + 1, mesaj + ' (scrollWidth ' + genislik[0] + ' > ' + genislik[1] + ')');
}

async function menuyuAc(page, telefon) {
  if (telefon) {
    const dugme = await page.$('[data-menu-dugme]');
    if (dugme && await dugme.isVisible()) { await dugme.click(); await page.waitForTimeout(150); }
  }
  await page.click('button[data-acilir="yonetim-acilir"]');
  await page.waitForSelector('#yonetim-acilir:not([hidden])');
}

async function senaryo(browser, ad, sahip, genislik) {
  const telefon = genislik < 700;
  const etiket = (sahip ? 'sahip' : 'superadmin') + '-' + genislik;
  const context = await browser.newContext({ viewport: { width: genislik, height: telefon ? 844 : 900 }, locale: 'tr-TR' });
  const page = await context.newPage();
  const hatalar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  try {
    adim(etiket + ': giriş ve ana sayfa');
    await giris(page, ad);
    dogrula((await page.getAttribute('.kullanici .kullanici-rol', 'data-rol')) === (sahip ? 'Sahip' : 'Süperadmin'), 'başlık rolü');
    dogrula(!!(await page.$('#sistem-durumu')) === sahip, 'Sistem durumu kartı ' + (sahip ? 'görünür' : 'yok'));
    dogrula(!!(await page.$('[data-bot-durumu]')) === sahip, 'alt bilgideki bot durumu ' + (sahip ? 'görünür' : 'yok'));
    await tasmaYok(page, 'ana sayfa yatay taşmamalı');
    await ekran(page, etiket + '-01-ana-sayfa');

    adim(etiket + ': Yönetim menüsü iki başlık');
    await menuyuAc(page, telefon);
    const firma = await page.$('#yonetim-acilir [data-yonetim-grup="firma"]');
    dogrula(firma && await firma.isVisible(), '"Firma" grubu görünür');
    dogrula((await firma.textContent()).includes('Kullanıcılar'), 'Firma grubunda Kullanıcılar');
    const sahipGrup = await page.$('#yonetim-acilir [data-yonetim-grup="sahip"]');
    dogrula(!!sahipGrup === sahip, '"Yalnız sahip" grubu ' + (sahip ? 'var' : 'yok'));
    for (const href of TEKNIK) {
      const bag = await page.$('#yonetim-acilir a[href="' + href + '"]');
      dogrula(!!bag === sahip, href + ' bağlantısı ' + (sahip ? 'var' : 'yok'));
      if (sahip) dogrula(await bag.isVisible(), href + ' görünür');
    }
    const rolMetni = (await page.textContent('#yonetim-acilir [data-yonetim-rol]')).trim();
    dogrula(rolMetni === (sahip ? 'Sahip — sistem sahibi (teknik)' : 'Süperadmin — firma yöneticisi'), 'menü rol açıklaması: ' + rolMetni);
    await tasmaYok(page, 'açık menüyle yatay taşma olmamalı');
    await ekran(page, etiket + '-02-yonetim-menusu');

    adim(etiket + ': İşlem Geçmişi');
    await page.goto(PANEL + '/denetim');
    const basliklar = await page.$$eval('.denetim-tablo thead th', (th) => th.map((x) => x.textContent.trim()));
    dogrula(basliklar.includes('IP') === sahip, 'IP sütunu ' + (sahip ? 'var' : 'yok'));
    const govde = await page.textContent('.denetim-tablo tbody');
    dogrula(govde.includes('teknik-erisim') === sahip, 'teknik olay (erişim engeli) ' + (sahip ? 'görünür' : 'gizli'));
    dogrula(govde.includes('hesap-2fa'), 'hesap olayı (2FA) herkese görünür');
    dogrula(govde.includes('203.0.113.9') === sahip, 'IP adresi ' + (sahip ? 'görünür' : 'gizli'));
    await tasmaYok(page, 'İşlem Geçmişi sayfası yatay taşmamalı');
    await ekran(page, etiket + '-03-islem-gecmisi');

    adim(etiket + ': teknik sayfa doğrudan açılınca');
    const yanit = await page.goto(PANEL + '/bot');
    dogrula(yanit.status() === (sahip ? 200 : 403), '/bot durum kodu ' + yanit.status());
    if (!sahip) {
      dogrula((await page.textContent('main, body')).includes('yalnız sistem sahibine açıktır'), '403 açıklaması');
      await ekran(page, etiket + '-04-teknik-sayfa-403');
    }
    dogrula(!hatalar.length, 'sayfa hatası yok: ' + hatalar.join(' | '));
  } finally {
    await context.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const genislik of [1366, 390]) {
      await senaryo(browser, 'testadmin', false, genislik);
      await senaryo(browser, 'sahip1', true, genislik);
    }
    process.stdout.write('TAMAM\n');
  } catch (e) {
    process.stdout.write('HATA ' + (e && e.stack || e) + '\n');
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
