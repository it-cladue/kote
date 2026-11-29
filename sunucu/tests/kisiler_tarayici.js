/* 2.5.0 (C): Telegram Kişiler sayfaları için tarayıcı senaryosu (tests/test_v250_c.py çalıştırır; Node + Playwright yoksa atlanır).
   1366 px ve 390 px: dizin (durum/proje çipleri, bugün x/y), kişi sayfası kartları, tek projeye sınırlama, günlük sınır, gönderimi
   durdurma; proje admininin salt okunur görünümü. Yatay taşma olmamalı, sayfa hatası olmamalı.
   Ortam: PANEL_URL, EKRAN_KLASORU (ekran görüntüleri). */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad) {
  const dosya = path.join(EKRAN, ad + '.png');
  await page.screenshot({ path: dosya, fullPage: true });
  process.stdout.write('EKRAN ' + dosya + '\n');
}
async function tasmaYok(page, ad) {
  const t = await page.evaluate(() => ({ s: document.documentElement.scrollWidth, c: document.documentElement.clientWidth }));
  dogrula(t.s <= t.c + 1, ad + ': yatay taşma ' + t.s + ' > ' + t.c);
}
async function oturum(browser, kullanici, genislik) {
  const context = await browser.newContext({ viewport: { width: genislik, height: genislik > 600 ? 900 : 844 }, locale: 'tr-TR', deviceScaleFactor: 1 });
  await context.addInitScript(() => { try { localStorage.setItem('kanit-panel-tema', 'light'); } catch (_) {} window.KP_YOKLAMA_MS = 600000; });
  const page = await context.newPage();
  const hatalar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('dialog', (d) => d.accept());
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', kullanici);
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"], form button')]);
  return { context, page, hatalar };
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const genislik of [1366, 390]) {
      adim('süperadmin dizin ' + genislik);
      const { context, page, hatalar } = await oturum(browser, 'testadmin', genislik);
      await page.goto(PANEL + '/kisiler');
      dogrula(await page.locator('tr[data-kisi]').count() === 3, 'üç kişi listelenmeli');
      dogrula((await page.textContent('tr[data-kisi="1002"]')).includes('Tüm projeler'), 'kısıtsız kişi: Tüm projeler');
      await tasmaYok(page, 'dizin ' + genislik);
      await ekran(page, 'kisiler-dizin-' + genislik);

      if (genislik === 1366) {
        adim('kişi sayfası: yalnız beklenen projeye sınırla, günlük sınır, gönderimi durdur');
        await page.click('tr[data-kisi="1001"] a:has-text("Düzenle")');
        await page.waitForSelector('#projeler');
        await ekran(page, 'kisi-sayfasi-once-' + genislik);
        await Promise.all([page.waitForNavigation(), page.click('.kisi-oneri button')]);
        dogrula((await page.textContent('#kisi-mesaj')).includes('Kaydedildi'), 'öneri kaydedildi mesajı');
        dogrula(await page.isChecked('.kisi-proje-satir[data-proje="OF"] input[name="izinli"]'), 'OF izinli işaretli');
        await page.fill('#kisi-sinir', '2');
        await Promise.all([page.waitForNavigation(), page.click('#sinir button')]);
        dogrula((await page.inputValue('#kisi-sinir')) === '2', 'sınır 2 kaydedildi');
        await page.fill('#kisi-sebep', 'Eğitim tamamlanana kadar');
        await Promise.all([page.waitForNavigation(), page.click('#durdur button.tehlike')]);
        dogrula((await page.textContent('#durdur')).includes('Gönderim durduruldu'), 'askı gösterilmeli');
        dogrula((await page.textContent('#gecmis')).includes('Kişi: gönderim durduruldu'), 'geçmişte askı satırı');
        await tasmaYok(page, 'kişi sayfası');
        await ekran(page, 'kisi-sayfasi-sonra-' + genislik);
        await page.goto(PANEL + '/kisiler');
        const satir = await page.textContent('tr[data-kisi="1001"]');
        dogrula(satir.includes('Askıda') && satir.includes('1/2') && satir.includes('OF'), 'dizin satırı güncellendi: ' + satir);
        await ekran(page, 'kisiler-dizin-kisitli-' + genislik);
      } else {
        adim('telefonda kişi sayfası');
        await page.goto(PANEL + '/kisiler/1001');
        await tasmaYok(page, 'kişi sayfası 390');
        await ekran(page, 'kisi-sayfasi-' + genislik);
      }
      dogrula(hatalar.length === 0, 'sayfa hatası: ' + hatalar.join(' | '));
      await context.close();
    }

    for (const genislik of [1366, 390]) {
      adim('proje admini ' + genislik);
      const { context, page, hatalar } = await oturum(browser, 'lider', genislik);
      await page.goto(PANEL + '/kisiler');
      dogrula(await page.locator('tr[data-kisi]').count() === 1, 'proje admini yalnız kendi projesindeki kişiyi görür');
      await tasmaYok(page, 'proje admini dizin ' + genislik);
      await ekran(page, 'kisiler-proje-admini-' + genislik);
      await page.goto(PANEL + '/kisiler/1001');
      dogrula(!(await page.$('#kisi-sinir')) && !(await page.$('input[name="izinli"]')) && !(await page.$('#bot-islemleri')), 'salt okunur alanlar');
      dogrula(!(await page.$('.kisi-proje-satir[data-proje="GA"]')), 'başka proje görünmez');
      await page.check('.kisi-proje-satir[data-proje="OF"] input[name="yasak"]');
      await Promise.all([page.waitForNavigation(), page.click('#projeler button.birincil')]);
      dogrula((await page.textContent('.kisi-proje-satir[data-proje="OF"]')).includes('gönderemez'), 'OF gönderemez');
      await tasmaYok(page, 'proje admini kişi ' + genislik);
      await ekran(page, 'kisi-proje-admini-' + genislik);
      // Sonraki tur için geri al.
      await page.uncheck('.kisi-proje-satir[data-proje="OF"] input[name="yasak"]');
      await Promise.all([page.waitForNavigation(), page.click('#projeler button.birincil')]);
      dogrula(hatalar.length === 0, 'sayfa hatası: ' + hatalar.join(' | '));
      await context.close();
    }
    process.stdout.write('TAMAM\n');
  } catch (e) {
    process.stdout.write('HATA ' + (e && e.stack || e) + '\n');
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
