/* 2.5.0 (D) düzeltme: sayfa sınırının üstünde sayılar (tests/test_v250_d.py::test_tarayici_sinir_ustunde_sayilar çalıştırır).
   Tohum: GRUP_SINIRI=3; OF 7 adet 10 günlük (5 HGST + 2 Bonus) + 2 adet 4 günlük, GA 3 adet 1–3 saatlik; kullanıcı onayci (OF, GA onay).
   Beklenen: JS çalıştıktan sonra da çipler, proje/bant başlıkları ve menü sunucudaki gerçek toplamı gösterir (ana sayfa kartıyla aynı);
   kategori süzgeci sayfada olmayan kayıtları da sayar; satırda onay ve geri al sayıyı bir azaltır / geri getirir.
   Yenileme adımı: ikinci oturum (testadmin) sayfadaki en eski iki OF kaydını onaylar; ilk sayfada "Yeni kayıt veya değişiklik var →
   Sonuçları yenile" çıkar; yenileyince sayfaya giren (önceden gizli) kayıtlar iki kez sayılmaz: çip, bant ve proje başlığı ve menü
   sunucudaki toplamla (/bildirim.json) aynıdır. */
'use strict';
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '/tmp/kanit-ekran/p250-D';

function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function metin(page, sec) { return ((await page.textContent(sec)) || '').trim(); }

(async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'tr-TR' });
    await context.addInitScript(() => { window.KP_YOKLAMA_MS = 1500; });
    const page = await context.newPage();
    const hatalar = [];
    page.on('pageerror', (e) => hatalar.push(String(e)));
    page.on('dialog', async (d) => { hatalar.push('beklenmeyen tarayıcı penceresi: ' + d.message()); await d.dismiss(); });
    await page.goto(PANEL + '/giris');
    await page.fill('#giris-kullanici', 'onayci');
    await page.fill('#giris-sifre', 'Test-Password-123!');
    await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
    const kart = await metin(page, '[data-bo-toplam]');
    dogrula(kart === '12', 'ana sayfa kartı 12 olmalı: ' + kart);

    await page.goto(PANEL + '/bekleyen');
    await page.waitForSelector('.bo-satir', { state: 'attached' });
    await page.waitForFunction(() => window.BekleyenSayfasi);
    const sayilar = async () => page.evaluate(() => {
      const t = (s) => { const e = document.querySelector(s); return e ? e.textContent.trim() : null; };
      return { toplam: t('[data-bo-sayi="toplam"]'), yedi: t('[data-bo-sayi="7+"]'), bugun: t('[data-bo-sayi="bugun"]'),
        menu: t('[data-bekleyen-menu-sayi]'), of: t('[data-bo-proje="OF"] [data-bo-proje-sayi]'), ga: t('[data-bo-proje="GA"] [data-bo-proje-sayi]'),
        ofYedi: t('[data-bo-proje="OF"] [data-bo-bant="7+"] [data-bo-bant-sayi]'), satir: document.querySelectorAll('.bo-satir').length };
    });
    let s = await sayilar();
    dogrula(s.satir === 8, 'sayfada 8 satır olmalı (OF 7+ bandından 3): ' + JSON.stringify(s));
    dogrula(s.toplam === '12' && s.yedi === '7' && s.bugun === '3' && s.menu === '12' && s.of === '9' && s.ga === '3' && s.ofYedi === '7',
      'sayılar sunucu toplamı olmalı: ' + JSON.stringify(s));
    dogrula(await page.$('[data-bo-proje="GA"]'), 'GA bölümü görünmeli');
    await page.screenshot({ path: EKRAN + '/sinir-390-01-sayilar.png', fullPage: true });

    await page.selectOption('#bo-kategori', '__manuel__');  // 2.5.1 (H): katalogda olmayan 'Bonus' bu başlıkta
    s = await sayilar();
    dogrula(s.toplam === '2' && s.yedi === '2' && s.ofYedi === '2', 'Manuel kayıt (Bonus) süzgecinde 2 (sayfada olmayanlar dahil): ' + JSON.stringify(s));
    await page.selectOption('#bo-kategori', '');

    const ilk = await page.$eval('.bo-satir', (li) => li.getAttribute('data-id'));
    await page.click('[data-bo-onayla="' + ilk + '"]');
    await page.waitForSelector('#toast:not(.gizli) [data-toast-geri]');
    s = await sayilar();
    dogrula(s.toplam === '11' && s.menu === '11' && s.of === '8' && s.ofYedi === '6', 'onaydan sonra bir eksik: ' + JSON.stringify(s));
    await page.click('#toast [data-toast-geri]');
    await page.waitForFunction(() => document.querySelector('[data-bo-sayi="toplam"]').textContent.trim() === '12');
    s = await sayilar();
    dogrula(s.menu === '12' && s.of === '9', 'geri alınca 12: ' + JSON.stringify(s));
    /* ---- ikinci oturumdan onay + "Sonuçları yenile" ---- */
    const ikinci = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'tr-TR' });
    const p2 = await ikinci.newPage();
    await p2.goto(PANEL + '/giris');
    await p2.fill('#giris-kullanici', 'testadmin');
    await p2.fill('#giris-sifre', 'Test-Password-123!');
    await Promise.all([p2.waitForURL(PANEL + '/'), p2.click('button[type=submit]')]);
    await p2.goto(PANEL + '/bekleyen');
    await p2.waitForFunction(() => window.BekleyenSayfasi);
    const ikiEski = await p2.$$eval('[data-bo-proje="OF"] [data-bo-bant="7+"] .bo-satir', (l) => l.slice(0, 2).map((x) => x.getAttribute('data-id')));
    dogrula(ikiEski.length === 2, 'ikinci oturumda OF 7+ satırları: ' + ikiEski.join(','));
    for (const id of ikiEski) {
      await p2.click('[data-bo-onayla="' + id + '"]');
      await p2.waitForFunction((x) => document.querySelector('.bo-satir[data-id="' + x + '"]').classList.contains('cikarildi'), id);
    }
    await ikinci.close();
    await page.waitForSelector('#degisiklik-serit:not(.gizli)', { timeout: 15000 });
    await page.click('#degisiklik-yenile');
    await page.waitForFunction((l) => l.every((id) => !document.querySelector('.bo-satir[data-id="' + id + '"]')), ikiEski);
    await page.waitForTimeout(300);
    const sunucu = await page.evaluate(() => fetch('/bildirim.json', { credentials: 'same-origin' }).then((r) => r.json()));
    const st = sunucu.bekleyen && sunucu.bekleyen.toplam;
    dogrula(st === 10, 'sunucu toplamı 10 olmalı: ' + JSON.stringify(sunucu.bekleyen));
    s = await sayilar();
    dogrula(s.satir === 8, 'yenilemeden sonra 8 satır (OF 7+ bandının en eski 3 kaydı): ' + JSON.stringify(s));
    dogrula(s.toplam === String(st) && s.menu === String(st) && s.yedi === '5' && s.of === '7' && s.ofYedi === '5' && s.ga === '3',
      'yenilemeden sonra sayılar sunucu toplamıyla aynı olmalı (' + st + '): ' + JSON.stringify(s));
    await page.selectOption('#bo-kategori', 'HGST');
    s = await sayilar();
    dogrula(s.toplam === String(st - 1), 'yenilemeden sonra HGST süzgeci (kalan 1 Bonus hariç): ' + JSON.stringify(s));
    await page.selectOption('#bo-kategori', '');
    await page.screenshot({ path: EKRAN + '/sinir-390-02-yenilendi.png', fullPage: true });

    const tasma = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
    dogrula(tasma <= 0, '390 px yatay taşma: ' + tasma);
    dogrula(!hatalar.length, 'sayfa hataları: ' + hatalar.join(' | '));
    await context.close();
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
