/* 2.6.0-Q: kayıt penceresinde Gyazo rozeti ve eylemleri (yalnız süperadmin ve sahip). Süperadmin "link açılmıyor" kayıtta rozeti,
   "Sunucu kopyası: Yok" satırını ve "Ekleyenden görsel iste (Telegram)" düğmesini görür ve kullanır; bekleyen kayıtta
   "Gyazo'ya yükle" ile iş açar (onay penceresi). Proje admini aynı kayıtta rozet ve Gyazo düğmesi görmez.
   tests/test_v260_q_gyazo_panel.py çalıştırır (Node + Playwright yoksa atlanır). Ortam: PANEL_URL, EKRAN_KLASOR, HATALI_KAYIT, YUKLE_KAYIT. */
'use strict';
const { chromium } = require('playwright');
const path = require('path');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '';
const SIFRE = 'Test-Password-123!';
const HATALI = process.env.HATALI_KAYIT;
const YUKLE = process.env.YUKLE_KAYIT;

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad, secici) {
  if (!EKRAN) return;
  const dosya = path.join(EKRAN, ad + '.png');
  if (secici) await page.locator(secici).first().screenshot({ path: dosya });
  else await page.screenshot({ path: dosya, fullPage: false });
  process.stdout.write('EKRAN ' + dosya + '\n');
}
async function giris(browser, kullanici) {
  const context = await browser.newContext({ deviceScaleFactor: 1, locale: 'tr-TR', viewport: { width: 1280, height: 900 } });
  await context.addInitScript(() => { window.KP_YOKLAMA_MS = 600000; });
  const page = await context.newPage();
  await page.goto(PANEL + '/giris');
  await page.fill('#giris-kullanici', kullanici);
  await page.fill('#giris-sifre', SIFRE);
  await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
  return page;
}
async function kayitAc(page, id) {
  await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&ac=' + id);
  await page.waitForSelector('#modal:not(.gizli)');
  await page.waitForFunction((x) => document.getElementById('modal-baslik').textContent.trim() === 'Kayıt #' + x, id);
}

(async () => {
  const browser = await chromium.launch();
  try {
    const page = await giris(browser, 'testadmin');
    const hatalar = [];
    page.on('pageerror', (e) => hatalar.push(String(e)));
    const diyaloglar = [];
    page.on('dialog', (d) => { diyaloglar.push(d.message()); return d.accept(); });

    adim('ana-sayfa-uyarisi');
    await page.goto(PANEL + '/');
    const uyari = await page.locator('#ana-gyazo-uyari').textContent();
    dogrula(/Gyazo: 1 kayıt bekliyor, 1 kayıtta link açılmıyor/.test(uyari), 'ana sayfa uyarısı: ' + uyari);
    await ekran(page, 'q-ana-uyari', '.arama-blok');

    adim('hatali-rozet');
    await kayitAc(page, HATALI);
    await page.waitForSelector('#m-gyazo [data-gyazo-rozet]');
    const rozet = await page.locator('#m-gyazo [data-gyazo-rozet]').textContent();
    dogrula(rozet.trim() === 'Gyazo: Link açılmıyor', 'rozet: ' + rozet);
    dogrula(/Sunucu kopyası: Yok/.test(await page.locator('#m-gyazo').textContent()), 'sunucu kopyası satırı');
    const iste = page.locator('#m-butonlar button[data-islem="gyazo-gorsel-iste"]');
    dogrula((await iste.textContent()).trim() === 'Ekleyenden görsel iste (Telegram)', 'görsel iste düğmesi');
    dogrula(await page.locator('#m-butonlar button[data-islem="gyazo-hatali"]').count() === 0, 'zaten hatalı kayıtta "linki hatalı" düğmesi');
    await ekran(page, 'q-rozet-hatali', '#modal .modal-bilgi');
    await iste.click();
    await page.waitForFunction(() => { const t = document.getElementById('toast'); return t && /görsel isteği gönderildi/.test(t.textContent); });

    adim('yukle');
    await kayitAc(page, YUKLE);
    await page.waitForSelector('#m-gyazo [data-gyazo-rozet]');
    dogrula((await page.locator('#m-gyazo [data-gyazo-rozet]').textContent()).trim() === 'Gyazo: Bekliyor', 'bekleyen rozet');
    dogrula(/Sunucu kopyası: Var/.test(await page.locator('#m-gyazo').textContent()), 'sunucu kopyası var');
    const yukle = page.locator('#m-butonlar button[data-islem="gyazo"]');
    dogrula((await yukle.textContent()).trim() === "Gyazo'ya yükle", 'yükle düğmesi: ' + (await yukle.textContent()));
    await ekran(page, 'q-rozet-bekliyor', '#modal .modal-bilgi');
    await yukle.click();
    await page.waitForSelector('#m-butonlar button[data-islem="gyazo"][disabled]');
    dogrula(diyaloglar.some((m) => /Gyazo dış servisine gönderilecek/.test(m)), 'onay penceresi: ' + diyaloglar.join(' | '));
    await ekran(page, 'q-yukleme-suruyor', '#modal .modal-bilgi');
    dogrula(!hatalar.length, 'sayfa hataları: ' + hatalar.join(' | '));

    adim('proje-admini');
    const p2 = await giris(browser, 'padmin');
    await kayitAc(p2, HATALI);
    await p2.waitForTimeout(300);
    dogrula(await p2.locator('#m-gyazo [data-gyazo-rozet]').count() === 0, 'proje admininde rozet görünüyor');
    dogrula(await p2.locator('#m-butonlar button[data-islem^="gyazo"]').count() === 0, 'proje admininde Gyazo düğmesi');
    dogrula(!/Gyazo:/.test(await p2.locator('#modal').textContent()), 'proje admininde Gyazo metni');
    await ekran(p2, 'q-proje-admini', '#modal .modal-bilgi');
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { console.error(e); process.exit(1); });
