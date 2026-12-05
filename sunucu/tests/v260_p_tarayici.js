/* 2.6.0-P: personel kodu araması, ölü Gyazo linki ve bekleyen küçük resim için tarayıcı senaryosu.
   1) Ara kutusuna 115 yazılınca yalnız 115'in kaydı gelir; çip "(personel kodu — tam eşleşme)" der; "Tüm alanlarda ara" 1150'yi de getirir.
   2) Taze .yok işaretli Gyazo kaydı listede "Link açılmıyor" kutusudur; ayrıntı penceresi "yaklaşık N dk sonra yeniden denenecek" der.
   3) Önbellekte olmayan Gyazo görseli önce yer tutucuyla gelir (data-bekliyor, "Gyazo" etiketi gizli); panel.js 4 sn / 10 sn sonra
      yeniden sorar ve sayfa yenilenmeden gerçek görsel gelir.
   4) İnceleme sonrası: bekleyen görsel sunucuda hazır olduktan sonra, ilk yeniden deneme gelmeden "Yenile" (AJAX) basılırsa
      yeni HTML'deki küçük resim eski yer tutucuyu yeniden kullanmaz (bekleyen src '?b=1' ile ayrışır).
   tests/test_v260_p_gorsel.py çalıştırır (Node + Playwright yoksa atlanır). Ortam: PANEL_URL, EKRAN_KLASOR, OLU_KAYIT, BEKLEYEN_KAYIT,
   BEKLEYEN2_KAYIT. */
'use strict';
const { chromium } = require('playwright');
const path = require('path');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '';
const OLU = process.env.OLU_KAYIT;
const BEKLEYEN = process.env.BEKLEYEN_KAYIT;
const BEKLEYEN2 = process.env.BEKLEYEN2_KAYIT;
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad, secici) {
  if (!EKRAN) return;
  const dosya = path.join(EKRAN, ad + '.png');
  if (secici) await page.locator(secici).first().screenshot({ path: dosya });
  else await page.screenshot({ path: dosya, fullPage: false });
  process.stdout.write('EKRAN ' + dosya + '\n');
}
async function satirlar(page) {
  return page.$$eval('#kayit-sonuclari tr.kayit[data-id]', (tr) => tr.map((x) => x.querySelector('.k-personel b').textContent.trim()));
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const tema of ['light', 'dark']) {
      const context = await browser.newContext({ deviceScaleFactor: 1, locale: 'tr-TR', viewport: { width: 1280, height: 900 }, colorScheme: tema });
      await context.addInitScript((t) => { window.KP_YOKLAMA_MS = 600000; try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
      const page = await context.newPage();
      const hatalar = [];
      page.on('pageerror', (e) => hatalar.push(String(e)));
      page.on('dialog', (d) => { hatalar.push('Beklenmeyen diyalog: ' + d.message()); return d.dismiss(); });
      await page.goto(PANEL + '/giris');
      await page.fill('#giris-kullanici', 'testadmin');
      await page.fill('#giris-sifre', SIFRE);
      await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);

      if (tema === 'light') {
        adim('bekleyen-ajax-yenile');
        // İnceleme sonrası (Bulgu 1): görsel sunucuda hazır olunca, 4 sn'lik ilk deneme gelmeden "Yenile" (AJAX) basılır.
        // İlk adım olmalı: başka sayfa bu kaydın küçük resmini daha önce istememiş olsun (personel süzgeci).
        // Yeni HTML'de data-bekliyor yoktur; src yer tutucununkiyle aynı olsaydı tarayıcı eski SVG'yi (400 px) yeniden kullanırdı.
        await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo&personel=BEK2');
        const sec2 = 'tr.kayit[data-id="' + BEKLEYEN2 + '"]';
        dogrula((await page.locator(sec2 + ' img[data-mini]').getAttribute('data-bekliyor')) === '1', 'ikinci bekleyen img data-bekliyor="1"');
        await page.waitForFunction((id) => { const i = document.querySelector('tr.kayit[data-id="' + id + '"] img[data-mini]'); return i && i.complete && i.naturalWidth === 400; }, BEKLEYEN2, { timeout: 3000 });
        const hazir = await page.evaluate(async (id) => {
          for (let n = 0; n < 25; n++) {
            const r = await fetch('/kucuk/' + id + '?hazir=' + Date.now(), { credentials: 'same-origin', cache: 'no-store' });
            if (r.ok && r.headers.get('X-Gorsel-Durum') !== 'hazirlaniyor') return true;
            await new Promise((s) => setTimeout(s, 100));
          }
          return false;
        }, BEKLEYEN2);
        dogrula(hazir, 'ikinci bekleyen görsel sunucuda hazır');
        const eskiKok = await page.$('#kayit-sonuclari');
        await page.click('#sonuclari-yenile');
        await page.waitForFunction((k) => !document.documentElement.contains(k), eskiKok, { timeout: 5000 });
        dogrula(!(await page.locator(sec2 + ' img[data-mini]').getAttribute('data-bekliyor')), 'AJAX sonrası data-bekliyor yok');
        const geldi = await page.waitForFunction((id) => {
          const i = document.querySelector('tr.kayit[data-id="' + id + '"] img[data-mini]');
          return i && i.complete && i.naturalWidth > 0 && i.naturalWidth !== 400;
        }, BEKLEYEN2, { timeout: 8000 }).then(() => true, () => false);
        if (!geldi) await ekran(page, 'p260-bekleyen-ajax-takili', sec2);
        const durum2 = await page.$eval(sec2 + ' img[data-mini]', (i) => [i.getAttribute('src'), i.naturalWidth, i.closest('.mini-kutu').className]);
        dogrula(geldi, 'AJAX sonrası yer tutucu (400 px, "Görsel hazırlanıyor") kalmadı: ' + JSON.stringify(durum2));
        dogrula(await page.locator(sec2 + ' .mini-etiket').isVisible(), 'AJAX sonrası Gyazo etiketi gerçek görselin üstünde');
        await ekran(page, 'p260-bekleyen-ajax-geldi', sec2);
      }

      adim('olu-link-' + tema);
      await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo');
      const olu = page.locator('tr.kayit[data-id="' + OLU + '"] .mini-kutu.acilmadi');
      dogrula((await olu.textContent()).trim() === 'Link açılmıyor', 'ölü link kutusu');
      const renk = await olu.evaluate((el) => getComputedStyle(el).color);
      dogrula(/rgb\((153|252), (27|165), (27|165)\)/.test(renk), 'kırmızı ton: ' + renk);
      await ekran(page, 'p260-olu-link-' + tema, 'tr.kayit[data-id="' + OLU + '"]');
      if (tema === 'light') {
        await page.click('tr.kayit[data-id="' + OLU + '"] .k-uye');
        await page.waitForSelector('#m-gorsel-yok:not(.gizli)');
        const metin = await page.locator('#m-gorsel-yok').textContent();
        dogrula(/Gyazo linki şu an açılmıyor; yaklaşık \d+ dk sonra yeniden denenecek\./.test(metin), 'pencere metni: ' + metin);
        await ekran(page, 'p260-olu-link-pencere', '#m-gorsel-yok');
        await page.keyboard.press('Escape');

        adim('bekleyen-kucuk');
        const img = page.locator('tr.kayit[data-id="' + BEKLEYEN + '"] img[data-mini]');
        // İlk yüklemede data-bekliyor="1"; yeniden deneme 4 sn'den önce başlamaz (sayfa yüklemesi 4 sn'den kısa sürer).
        dogrula((await img.getAttribute('data-bekliyor')) === '1', 'img data-bekliyor="1"');
        // Etiket hazırlanırken gizli (yer tutucu); yeniden deneme sonrası görünür.
        await page.waitForFunction((id) => {
          const i = document.querySelector('tr.kayit[data-id="' + id + '"] img[data-mini]');
          return i && !i.hasAttribute('data-bekliyor') && /[?&]t=\d+/.test(i.getAttribute('src')) && i.complete && i.naturalWidth > 0;
        }, BEKLEYEN, { timeout: 20000 });
        const boyut = await img.evaluate((i) => [i.naturalWidth, i.naturalHeight]);
        dogrula(boyut[0] !== 400, 'yer tutucu (400x300) değil gerçek küçük resim: ' + boyut);
        const etiketGorunur = await page.locator('tr.kayit[data-id="' + BEKLEYEN + '"] .mini-etiket').isVisible();
        dogrula(etiketGorunur, 'Gyazo etiketi geri geldi');
        await ekran(page, 'p260-bekleyen-geldi', 'tr.kayit[data-id="' + BEKLEYEN + '"]');
      }
      if (tema === 'light') {
        adim('arama-personel');
        await page.goto(PANEL + '/kayitlar?durum=hepsi&gorunum=tablo');
        await page.fill('#filtre-ara', '115');
        await Promise.all([page.waitForURL(/q=115/), page.press('#filtre-ara', 'Enter')]);
        const p1 = await satirlar(page);
        dogrula(p1.length === 1 && p1[0] === '115', 'tam eşleşme satırları: ' + JSON.stringify(p1));
        const cip = await page.locator('#arama-rozet').textContent();
        dogrula(/personel kodu — tam eşleşme/.test(cip) && /Tüm alanlarda ara/.test(cip), 'çip: ' + cip);
        await ekran(page, 'p260-arama-personel', '.sonuc-satir');
        adim('arama-cip-390');
        // Düzeltme turu: telefonda (390 px) çip satırlara bölünür ama aranan kod hane hane kırılmaz.
        await page.setViewportSize({ width: 390, height: 844 });
        for (const ek of ['', '&arama=genis']) {
          await page.goto(PANEL + '/kayitlar?durum=hepsi&gorunum=tablo&q=115' + ek);
          const olcu = await page.locator('#arama-rozet b').evaluate((b) => {
            const r = b.getBoundingClientRect(); const lh = parseFloat(getComputedStyle(b).lineHeight) || parseFloat(getComputedStyle(b).fontSize) * 1.5;
            return { w: r.width, h: r.height, lh, sw: b.scrollWidth, sayfa: document.documentElement.scrollWidth };
          });
          dogrula(olcu.h < olcu.lh * 1.5 && olcu.w >= olcu.sw - 1, '390 px çipte kod tek satır' + ek + ': ' + JSON.stringify(olcu));
          dogrula(olcu.sayfa <= 390, '390 px yatay kaydırma yok: ' + olcu.sayfa);
          await ekran(page, 'p260-arama-cip-390' + (ek ? '-genis' : ''), '#arama-rozet');
        }
        await page.setViewportSize({ width: 1280, height: 900 });
        await page.goto(PANEL + '/kayitlar?durum=hepsi&gorunum=tablo&q=115');
        adim('arama-genis');
        await Promise.all([page.waitForURL(/arama=genis/), page.click('#arama-genis')]);
        const p2 = await satirlar(page);
        dogrula(p2.includes('115') && p2.includes('1150'), 'geniş arama satırları: ' + JSON.stringify(p2));
        dogrula(/tüm alanlarda/.test(await page.locator('#arama-rozet').textContent()), 'geniş çip');
        await ekran(page, 'p260-arama-genis', '.sonuc-satir');
        adim('gelismis-personel');
        await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&personel=1150');
        dogrula(await page.locator('details.gelismis-filtre').evaluate((d) => d.open), 'gelişmiş filtreler açık');
        dogrula((await page.inputValue('#filtre-personel')) === '1150', 'personel alanı değeri');
        await ekran(page, 'p260-gelismis-personel', 'details.gelismis-filtre');
        adim('bos-suzgec-ustune-kod');
        // Düzeltme turu: rapordan gelen "(boş)" süzgeci açıkken görünür alana yazılan kod kaybolmaz.
        await page.goto(PANEL + '/kayitlar?durum=hepsi&donem=hepsi&gorunum=tablo&personel=__bos__');
        dogrula(/\(boş\) süzgeci etkin/.test(await page.getAttribute('#filtre-personel', 'placeholder')), '(boş) ipucu');
        await page.fill('#filtre-personel', '115');
        await Promise.all([page.waitForURL(/personel=115/), page.press('#filtre-personel', 'Enter')]);
        const p3 = await satirlar(page);
        dogrula(p3.length === 1 && p3[0] === '115', '(boş) üstüne 115: ' + JSON.stringify(p3));
        dogrula((await page.inputValue('#filtre-personel')) === '115', 'alan değeri korunur');
      }

      dogrula(hatalar.length === 0, 'sayfa hataları: ' + hatalar.join(' | '));
      await context.close();
    }
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
