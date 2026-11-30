/* 2.5.4 (K2): Kayıtlar varsayılan dönemi "Bu ay" — tests/test_v254_k2_bu_ay.py çalıştırır (Node + Playwright yoksa test atlanır).
   Sunucunun saati testte 15 Kasım 2026 12:00 İstanbul'a sabitlenir; tarayıcı saatine bakılmaz.
   Kapsam: varsayılan dönem çipi ve listesi, ?ac= ile dönem dışındaki kaydın penceresi, "Tümü" bağlantısı, Hızlı "Tüm tarihler"
   düğmesi, tarihleri silince tüm tarihler, telefonda çipin görünmesi.
   Ortam: PANEL_URL, KAYITLAR (JSON: eki31, kas01, kas10, kas14, kas15, tarihsiz, eyl01 kayıt numaraları). */
'use strict';
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const IDS = JSON.parse(process.env.KAYITLAR || '{}');
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }

async function oturum(browser, ctx) {
  const context = await browser.newContext(Object.assign({ locale: 'tr-TR', viewport: { width: 1280, height: 900 } }, ctx || {}));
  await context.addInitScript(() => { window.KP_YOKLAMA_MS = 600000; });
  const page = await context.newPage();
  const hatalar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  await page.goto(PANEL + '/giris');
  await page.fill('#giris-kullanici', 'testadmin');
  await page.fill('#giris-sifre', SIFRE);
  await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
  return { context, page, hatalar };
}
async function listedekiler(page) {
  return page.$$eval('#kayit-sonuclari .kayit[data-id]', (els) => els.map((e) => +e.getAttribute('data-id')));
}

async function basililar(page) {
  return page.$$eval('[data-hizli-donem] [data-donem][aria-pressed="true"]', (els) => els.map((e) => e.getAttribute('data-donem')));
}
async function cipMetni(page) { return (await page.textContent('#donem-cip')).replace(/\s+/g, ' '); }

/* Düzeltme turu (SENARYO=pazartesi): sunucu ve tarayıcı saati pazartesi 2 Kasım 2026 10:00 İstanbul. "Bu hafta" ile "Bugün" aynı
   tarihleri verir; tıklanan düğmenin adı çipte görünür, yalnız o düğme işaretlenir, girilen tarihler etkin süzgeç sayılır. */
async function pazartesi(browser) {
  const { context, page, hatalar } = await oturum(browser);
  await context.addInitScript(() => { window.KP_SIMDI = Date.UTC(2026, 10, 2, 7, 0, 0); });
  await page.goto(PANEL + '/kayitlar?durum=hepsi');
  dogrula((await cipMetni(page)).indexOf('Bu ay · 1–2 Kasım') >= 0, 'varsayılan çip: ' + await cipMetni(page));
  await page.click('.gelismis-filtre summary');
  for (const [kod, ad] of [['bu_hafta', 'Bu hafta · 2 Kasım'], ['bugun', 'Bugün · 2 Kasım'], ['bu_ay', 'Bu ay · 1–2 Kasım']]) {
    adim('pazartesi-' + kod);
    await Promise.all([page.waitForURL(new RegExp('donem=' + kod + '(&|$)')), page.click('[data-hizli-donem] [data-donem="' + kod + '"]')]);
    dogrula(/tarih1=2026-11-0[12]/.test(page.url()), kod + ' tarihleri adreste olmalı: ' + page.url());
    dogrula((await cipMetni(page)).indexOf(ad) >= 0, kod + ' çip: ' + await cipMetni(page));
    dogrula(JSON.stringify(await basililar(page)) === JSON.stringify([kod]), kod + ' işaretli: ' + await basililar(page));
    dogrula(await page.getAttribute('#suzgec-ac', 'data-etkin') === '1', kod + ' etkin süzgeç sayılmalı');
    dogrula(await page.locator('#filtre-form a.btn', { hasText: 'Temizle' }).count() === 1, kod + ' Temizle görünmeli');
  }
  adim('pazartesi-temizle');
  await Promise.all([page.waitForURL((u) => String(u).indexOf('tarih1=') < 0), page.click('#filtre-form a.btn:has-text("Temizle")')]);
  dogrula((await cipMetni(page)).indexOf('Bu ay · 1–2 Kasım') >= 0 && await page.getAttribute('#suzgec-ac', 'data-etkin') === '0', 'Temizle varsayılana döner');
  dogrula(JSON.stringify(await basililar(page)) === JSON.stringify(['bu_ay']), 'varsayılanda Bu ay işaretli: ' + await basililar(page));
  dogrula(hatalar.length === 0, 'sayfa hatası: ' + hatalar.join(' | '));
  await context.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    if (process.env.SENARYO === 'pazartesi') { await pazartesi(browser); process.stdout.write('TAMAM\n'); return; }
    const { context, page, hatalar } = await oturum(browser);

    adim('varsayilan-bu-ay');
    await page.goto(PANEL + '/kayitlar?durum=hepsi');
    let ids = await listedekiler(page);
    dogrula(JSON.stringify(ids) === JSON.stringify([IDS.kas15, IDS.kas14, IDS.kas10, IDS.kas01]), 'bu ay, yeni → eski: ' + ids);
    const cip = (await page.textContent('#donem-cip')).replace(/\s+/g, ' ');
    dogrula(cip.indexOf('Bu ay') >= 0 && cip.indexOf('1–15 Kasım') >= 0, 'çip: ' + cip);
    dogrula(await page.locator('[data-hizli-donem] [data-donem="bu_ay"]').getAttribute('aria-pressed') === 'true', 'Bu ay düğmesi işaretli olmalı');

    adim('ac-donem-disi');
    await page.goto(PANEL + '/kayitlar?durum=hepsi&ac=' + IDS.eyl01);
    await page.waitForFunction((k) => document.getElementById('modal-baslik') && document.getElementById('modal-baslik').textContent === 'Kayıt #' + k, IDS.eyl01, { timeout: 8000 });
    await page.waitForFunction(() => /EYL01/.test(document.getElementById('m-alanlar').textContent), null, { timeout: 8000 });
    dogrula(!(await page.locator('#modal').evaluate((m) => m.classList.contains('gizli'))), 'pencere açık olmalı');
    await page.keyboard.press('Escape');

    adim('tumu-baglantisi');
    await page.goto(PANEL + '/kayitlar?durum=hepsi');
    await Promise.all([page.waitForURL(/donem=hepsi/), page.click('#donem-tumu')]);
    ids = await listedekiler(page);
    dogrula(ids.length === 7 && ids.indexOf(IDS.eyl01) >= 0 && ids.indexOf(IDS.tarihsiz) >= 0, 'Tümü: ' + ids);
    dogrula((await page.textContent('#donem-cip')).indexOf('Tüm tarihler') >= 0, 'Tümü çipi');

    adim('hizli-gecen-ay-ve-tum-tarihler');
    await page.goto(PANEL + '/kayitlar?durum=hepsi');
    await page.click('.gelismis-filtre summary');
    // Gelişmiş filtreyi açmak varsayılan dönemi değiştirmez; tarih kutuları boştur.
    dogrula(await page.inputValue('#filtre-tarih1') === '' && await page.inputValue('#filtre-tarih2') === '', 'varsayılanda tarih kutuları boş');
    await Promise.all([page.waitForURL(/donem=hepsi/), page.click('[data-hizli-donem] [data-donem="hepsi"]')]);
    ids = await listedekiler(page);
    dogrula(ids.length === 7, 'Tüm tarihler düğmesi: ' + ids);
    dogrula(await page.locator('[data-hizli-donem] [data-donem="hepsi"]').getAttribute('aria-pressed') === 'true', 'Tüm tarihler işaretli olmalı');
    // Tarih yazıp sonra ikisini de silmek tüm tarihlere döner (eski dönem kodu takılı kalmaz).
    await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=gecen_ay');
    ids = await listedekiler(page);
    dogrula(JSON.stringify(ids) === JSON.stringify([IDS.eki31]), 'geçen ay: ' + ids);
    await page.click('.gelismis-filtre summary');
    await page.fill('#filtre-tarih1', '2026-11-10');
    await Promise.all([page.waitForURL(/tarih1=2026-11-10/), page.click('#filtre-form button[type=submit]')]);
    dogrula(page.url().indexOf('donem=') < 0, 'tarih yazılınca dönem kodu gönderilmemeli: ' + page.url());
    ids = await listedekiler(page);
    dogrula(JSON.stringify(ids) === JSON.stringify([IDS.kas15, IDS.kas14, IDS.kas10]), 'özel aralık: ' + ids);
    await page.fill('#filtre-tarih1', '');
    await Promise.all([page.waitForURL(/donem=hepsi/), page.click('#filtre-form button[type=submit]')]);
    ids = await listedekiler(page);
    dogrula(ids.length === 7, 'tarihler silinince tüm tarihler: ' + ids);

    adim('arama-tum-tarihler');
    await page.goto(PANEL + '/kayitlar?durum=hepsi');
    await page.fill('#filtre-ara', 'EYL01');
    await Promise.all([page.waitForURL(/q=EYL01/), page.click('#filtre-form button[type=submit]')]);
    ids = await listedekiler(page);
    dogrula(JSON.stringify(ids) === JSON.stringify([IDS.eyl01]), 'arama tüm tarihlerde: ' + ids);
    dogrula(page.url().indexOf('donem=') < 0, 'arama formu dönem eklememeli: ' + page.url());
    dogrula(hatalar.length === 0, 'sayfa hatası: ' + hatalar.join(' | '));
    await context.close();

    adim('telefon-cip-gorunur');
    const tel = await oturum(browser, { viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
    await tel.page.goto(PANEL + '/kayitlar');
    dogrula(!(await tel.page.locator('#filtre-form').isVisible()), 'telefonda süzgeç paneli kapalı');
    dogrula(await tel.page.locator('#donem-cip').isVisible(), 'telefonda dönem çipi görünmeli');
    dogrula((await tel.page.textContent('#suzgec-ac')).trim() === 'Süzgeçler', 'varsayılan dönem etkin süzgeç sayılmaz: ' + (await tel.page.textContent('#suzgec-ac')));
    const t = await tel.page.evaluate(() => ({ s: document.documentElement.scrollWidth, c: document.documentElement.clientWidth }));
    dogrula(t.s <= t.c + 1, 'yatay taşma ' + t.s + ' > ' + t.c);
    dogrula(tel.hatalar.length === 0, 'sayfa hatası: ' + tel.hatalar.join(' | '));
    await tel.context.close();
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
