/* 2.5.0 (D): "Bekleyen onaylar" uçtan uca tarayıcı senaryosu (tests/test_v250_d.py çalıştırır; Node + Playwright yoksa atlanır).
   Tohum: onayci (OF, GA onay; PA yalnız okuma) ve 14 bekleyen kayıt (40 dk – 10 gün). 1366 ve 390 px, açık ve koyu tema.
   Beklenen: ana sayfada tek "Bekleyen onaylar" kartı, kendiliğinden açılan pencere yok; /bekleyen'de projeye göre gruplar ve bantlar,
   bant çipi süzer ve yeniden yüklemede hatırlanır; satırda Onayla → satır kalkar, "Geri al" geri getirir; Aç → kayıt penceresi;
   bant toplu onayı sayfa içi çubukla (tarayıcı confirm() yok) ve geri alınır; zilde tek sabit satır; 390 px'te yatay kaydırma yok;
   satırlardaki küçük görseller gerçekten yüklenir ("Dosya yok" değil).
   Ortam: PANEL_URL, EKRAN_KLASOR (ekran görüntüleri). */
'use strict';
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '/tmp/kanit-ekran/p250-D';
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function bekle(ms) { await new Promise((r) => setTimeout(r, ms)); }

async function oturum(browser, genislik, yukseklik, tema) {
  const context = await browser.newContext({ viewport: { width: genislik, height: yukseklik }, locale: 'tr-TR', colorScheme: tema });
  await context.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} window.KP_YOKLAMA_MS = 1500; }, tema);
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
async function gorunenler(page) {
  return page.$$eval('.bo-satir', (l) => l.filter((x) => x.offsetParent !== null).map((x) => x.getAttribute('data-id')));
}
async function yatayTasma(page) { return page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); }
/* Küçük görseller gerçekten yüklenmeli ("Dosya yok" yer tutucusu değil): her satırda img.mini, naturalWidth > 0. */
async function kucukGorseller(page, beklenen) {
  const kayip = await page.$$eval('.bo-satir .mini-kutu.kayip', (l) => l.length);
  dogrula(kayip === 0, '"Dosya yok" görünmemeli: ' + kayip + ' satır');
  try {
    await page.waitForFunction((n) => { const l = Array.prototype.slice.call(document.querySelectorAll('.bo-satir img.mini'));
      return l.length >= n && l.every((i) => i.complete && i.naturalWidth > 0); }, beklenen, { timeout: 15000 });
  } catch (_) {
    const d = await page.$$eval('.bo-satir img.mini', (l) => l.map((i) => i.naturalWidth));
    throw new Error('DOĞRULAMA: küçük görseller yüklenmeli (' + beklenen + '): ' + JSON.stringify(d));
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    /* ------------------------------------------------ masaüstü, açık tema */
    adim('1366 açık: ana sayfa');
    let { context, page, hatalar } = await oturum(browser, 1366, 900, 'light');
    await page.waitForSelector('[data-bekleyen-kart]');
    await bekle(800);
    dogrula(!(await page.$('#hatirlatma-popup')), 'hatırlatma penceresi işaretlemesi olmamalı');
    dogrula(!(await page.$('#bildirim-hp-ac')), '"Hatırlatmalar (N)" düğmesi olmamalı');
    const kartToplam = await page.textContent('[data-bo-toplam]');
    dogrula(kartToplam.trim() === '10', 'kart toplamı 10 olmalı (OF+GA), görülen ' + kartToplam);
    await page.screenshot({ path: EKRAN + '/masa-acik-01-ana.png', fullPage: false });

    adim('zil: tek sabit satır');
    await page.click('#zil');
    await page.waitForSelector('#bildirim-bekleyen:not(.gizli)');
    const sabit = await page.textContent('#bildirim-bekleyen');
    dogrula(/^Onayınızı bekleyen 10 kayıt var; 5 tanesi 3 günden eski \(en eskisi 10 gün\)\.$/.test(sabit.trim()), 'zil satırı: ' + sabit);
    await page.screenshot({ path: EKRAN + '/masa-acik-02-zil.png' });
    await page.click('#zil');

    adim('/bekleyen: gruplar, sıra');
    await page.click('#bekleyen-kart .bo-ana-eylem a');
    await page.waitForURL(/\/bekleyen\?bant=en_eski/);
    await page.waitForSelector('.bo-satir', { state: 'attached' });
    let pressed = await page.getAttribute('[data-bo-bant-sec="7+"]', 'aria-pressed');
    dogrula(pressed === 'true', 'en eski bant (7+) seçili gelmeli');
    let ids = await gorunenler(page);
    dogrula(ids.length === 3, '7+ bandında 3 kayıt görünmeli: ' + ids.join(','));
    await page.screenshot({ path: EKRAN + '/masa-acik-03-bekleyen-7arti.png', fullPage: true });

    adim('süzgeç hatırlanır');
    await page.click('[data-bo-bant-sec="3-6"]');
    await page.goto(PANEL + '/bekleyen');
    await page.waitForSelector('.bo-satir', { state: 'attached' });
    pressed = await page.getAttribute('[data-bo-bant-sec="3-6"]', 'aria-pressed');
    dogrula(pressed === 'true', 'yeniden yüklemede 3–6 gün bandı hatırlanmalı');
    const kayitli = await page.evaluate(() => localStorage.getItem('kp.bekleyen.onayci'));
    dogrula(kayitli && JSON.parse(kayitli).bant === '3-6', 'localStorage kp.bekleyen.onayci: ' + kayitli);
    await page.click('[data-bo-bant-sec=""]');
    ids = await gorunenler(page);
    dogrula(ids.length === 10, 'Tümü: 10 kayıt görünmeli, görülen ' + ids.length);
    await kucukGorseller(page, 10);
    await page.screenshot({ path: EKRAN + '/masa-acik-04-bekleyen-tumu.png', fullPage: true });

    adim('satırda Onayla + Geri al');
    const ilk = ids[0];
    await page.click('[data-bo-onayla="' + ilk + '"]');
    await page.waitForSelector('#toast:not(.gizli) [data-toast-geri]');
    dogrula(!(await gorunenler(page)).includes(ilk), 'onaylanan satır kalkmalı');
    dogrula((await page.textContent('[data-bo-sayi="toplam"]')).trim() === '9', 'Tümü sayacı 9 olmalı');
    await page.screenshot({ path: EKRAN + '/masa-acik-05-onay-geri-al.png' });
    await page.click('#toast [data-toast-geri]');
    await page.waitForFunction((id) => { const li = document.querySelector('.bo-satir[data-id="' + id + '"]'); return li && li.offsetParent !== null; }, ilk);
    dogrula((await page.textContent('[data-bo-sayi="toplam"]')).trim() === '10', 'geri alınca sayaç 10 olmalı');
    await bekle(3500);  /* zil yoklaması (1,5 sn) iki kez döner: kendi işlemimiz "Yeni kayıt veya değişiklik var" şeridini açmamalı */
    dogrula(await page.$eval('#degisiklik-serit', (e) => e.classList.contains('gizli')), 'kendi onayımız değişiklik şeridini açmamalı');

    adim('Aç → kayıt penceresi');
    await page.click('.bo-satir[data-id="' + ilk + '"] .detay-dugme');
    await page.waitForSelector('#modal:not(.gizli)');
    await page.waitForFunction(() => /Kayıt #\d+/.test(document.getElementById('modal-baslik').textContent));
    await bekle(400);
    await page.screenshot({ path: EKRAN + '/masa-acik-06-ac-pencere.png' });
    await page.keyboard.press('Escape');
    await page.waitForSelector('#modal.gizli', { state: 'attached' });

    adim('bant toplu onayı: sayfa içi çubuk, geri al');
    const toplu = page.locator('.bo-proje[data-bo-proje="OF"] .bo-bant[data-bo-bant="7+"] [data-bo-toplu="bant"]');
    const ofYedi = await page.$$eval('.bo-proje[data-bo-proje="OF"] .bo-bant[data-bo-bant="7+"] .bo-satir', (l) => l.map((x) => x.getAttribute('data-id')));
    dogrula(ofYedi.length >= 1, 'OF 7+ bandında kayıt olmalı');
    await toplu.click();
    await page.waitForSelector('#bo-onay-cubugu:not(.gizli)');
    const cubuk = await page.textContent('#bo-onay-metin');
    dogrula(cubuk.includes(ofYedi.length + ' kayıt onaylanacak (OF · 7+ gün)'), 'çubuk metni: ' + cubuk);
    await page.screenshot({ path: EKRAN + '/masa-acik-07-toplu-cubuk.png' });
    await page.click('#bo-onay-evet');
    await page.waitForSelector('#toast:not(.gizli) [data-toast-geri]');
    for (const id of ofYedi) dogrula(!(await gorunenler(page)).includes(id), 'toplu onaylanan satır kalkmalı ' + id);
    await page.click('#toast [data-toast-geri]');
    await page.waitForFunction((l) => l.every((id) => { const li = document.querySelector('.bo-satir[data-id="' + id + '"]'); return li && li.offsetParent !== null; }), ofYedi);
    dogrula(hatalar.length === 0, 'sayfa hataları: ' + hatalar.join(' | '));
    await context.close();

    /* ------------------------------------------------ masaüstü, koyu tema */
    adim('1366 koyu');
    ({ context, page, hatalar } = await oturum(browser, 1366, 900, 'dark'));
    await page.waitForSelector('[data-bekleyen-kart]');
    await page.screenshot({ path: EKRAN + '/masa-koyu-01-ana.png' });
    await page.goto(PANEL + '/bekleyen');
    await page.waitForSelector('.bo-satir', { state: 'attached' });
    await kucukGorseller(page, 10);
    await page.screenshot({ path: EKRAN + '/masa-koyu-02-bekleyen.png', fullPage: true });
    dogrula(hatalar.length === 0, 'sayfa hataları (koyu): ' + hatalar.join(' | '));
    await context.close();

    /* ------------------------------------------------ telefon 390 px */
    for (const tema of ['light', 'dark']) {
      adim('390 px ' + tema);
      ({ context, page, hatalar } = await oturum(browser, 390, 844, tema));
      await page.waitForSelector('[data-bekleyen-kart]');
      dogrula((await yatayTasma(page)) <= 1, 'ana sayfa 390 px yatay taşma: ' + await yatayTasma(page));
      await page.screenshot({ path: EKRAN + '/mobil-' + tema + '-01-ana.png' });
      await page.goto(PANEL + '/bekleyen');
      await page.waitForSelector('.bo-satir', { state: 'attached' });
      await kucukGorseller(page, 3);
      dogrula((await yatayTasma(page)) <= 1, '/bekleyen 390 px yatay taşma: ' + await yatayTasma(page));
      const yuk = await page.$eval('.bo-satir .bo-onayla', (b) => b.getBoundingClientRect().height);
      dogrula(yuk >= 44, 'Onayla düğmesi telefonda en az 44 px olmalı: ' + yuk);
      await page.screenshot({ path: EKRAN + '/mobil-' + tema + '-02-bekleyen.png' });
      await page.evaluate(() => window.scrollTo(0, 900));
      await bekle(200);
      const yapiskan = await page.$eval('.bo-suzgec', (e) => e.getBoundingClientRect().top);
      dogrula(yapiskan >= 0 && yapiskan < 120, 'süzgeç şeridi kaydırınca üstte kalmalı: ' + yapiskan);
      await page.screenshot({ path: EKRAN + '/mobil-' + tema + '-03-kaydirilmis.png' });
      await page.click('#zil');
      await page.waitForSelector('#bildirim-bekleyen:not(.gizli)');
      await page.screenshot({ path: EKRAN + '/mobil-' + tema + '-04-zil.png' });
      dogrula(hatalar.length === 0, 'sayfa hataları (390 ' + tema + '): ' + hatalar.join(' | '));
      await context.close();
    }
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stdout.write('HATA ' + (e && e.stack || e) + '\n'); process.exit(1); });
