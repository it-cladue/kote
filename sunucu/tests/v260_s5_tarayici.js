/* 2.6.0 (Takım S5): site geneli görünüm ölçümleri (tests/test_v260_s5_site.py çalıştırır; Node + Playwright yoksa atlanır).
     S5-01  koyu temada yeşil düğme (.btn.basari), yeşil/kırmızı tost, menüdeki Onaylar sayacı (.menu-sayi) ve zil sayacı:
            yazı/zemin kontrastı en az 4,5:1 (açık temada da); "Onayla" düğmesi Bekleyen'de ve Kayıtlar'da aynı renkte.
     S5-02  süperadmin ve sahip menüsü 1024, 1200, 1280, 1366, 1440, 1460, 1536 ve 1920 px'te tek satır; başlık 60 px'i aşmaz.
            İnceleme: kesme noktalarının hemen üstünde (1181-1237, 1441-1573 px) yine iki satıra düşüyordu; 901-1920 px 5 px adımla
            taranır (uzun görünen adlı süperadmin, sahip ve çok projeli kullanıcı).
     S5-03  geçici şifreli hesap /sifre: menü, zil ve "Vazgeç" yok; 390 px'te yatay kaydırma yok.
     S5-06  sayfanın ilk Tab durağı "İçeriğe atla"; odakta görünür, Enter ile odak ana içeriğe geçer.
   Bulgular tek tek toplanır (ilk hatada durmaz), ekran görüntüleri her durumda alınır. Ortam: PANEL_URL, EKRAN_KLASORU. */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';

const sorunlar = [];
const hatalar = [];
function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) { sorunlar.push(mesaj); process.stdout.write('SORUN ' + mesaj + '\n'); } }
async function ekran(page, ad, tam = false) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: tam }); }

function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
  page.on('dialog', (d) => d.accept());
}

async function baglam(browser, genislik, tema) {
  const ctx = await browser.newContext({ viewport: { width: genislik, height: genislik < 700 ? 844 : 900 }, locale: 'tr-TR', bypassCSP: true });
  await ctx.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  return ctx;
}

async function giris(page, ad) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', ad);
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
}

// WCAG 2 bağıl parlaklık ve kontrast oranı; renkler getComputedStyle'dan (rgb/rgba) okunur.
const KONTRAST = `
  window.__s5Kontrast = function (el) {
    function rgb(s) { const m = s.match(/[\\d.]+/g).map(Number); return m; }
    function kanal(c) { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
    function L(c) { return 0.2126 * kanal(c[0]) + 0.7152 * kanal(c[1]) + 0.0722 * kanal(c[2]); }
    let zemin = null, e = el;
    while (e) { const b = getComputedStyle(e).backgroundColor; const c = rgb(b); if (c.length < 4 || c[3] > 0.99) { zemin = c; break; } e = e.parentElement; }
    if (!zemin) zemin = [255, 255, 255];
    const yazi = rgb(getComputedStyle(el).color);
    const a = L(yazi), b = L(zemin);
    return { oran: Math.round(((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)) * 100) / 100, yazi: getComputedStyle(el).color, zemin: 'rgb(' + zemin.slice(0, 3).join(',') + ')' };
  };`;

async function kontrastOlc(page, html, secici) {
  return page.evaluate(([kod, h, s]) => {
    // eslint-disable-next-line no-new-func
    new Function(kod)();
    const kap = document.createElement('div'); kap.id = 's5-olcum'; kap.innerHTML = h;
    document.querySelector('main').appendChild(kap);
    const el = document.querySelector(s);
    const sonuc = window.__s5Kontrast(el);
    return sonuc;
  }, [KONTRAST, html, secici]);
}

async function s501(browser) {
  for (const tema of ['dark', 'light']) {
    const ctx = await baglam(browser, 1366, tema);
    const page = await ctx.newPage(); izle(page);
    try {
      adim('S5-01 ' + tema + ': kontrast');
      await giris(page, 'sahip1');
      await page.goto(PANEL + '/kayitlar');
      // Menüdeki gerçek Onaylar sayacı
      const menu = await page.evaluate((kod) => { new Function(kod)(); const el = document.querySelector('[data-bekleyen-menu-sayi]'); return el ? window.__s5Kontrast(el) : null; }, KONTRAST);
      dogrula(menu, tema + ': menüde Onaylar sayacı var');
      if (menu) dogrula(menu.oran >= 4.5, tema + ': menü Onaylar sayacı kontrastı ' + menu.oran + ' (' + menu.yazi + ' / ' + menu.zemin + ')');
      const ornekler = [
        ['<button class="btn basari" id="s5-basari">Onayla ve sonraki</button>', '#s5-basari', 'yeşil düğme (.btn.basari)'],
        ['<span class="zil-sayi" id="s5-zil" style="position:static">57</span>', '#s5-zil', 'zil sayacı'],
      ];
      for (const [h, s, ad] of ornekler) {
        const k = await kontrastOlc(page, h, s);
        dogrula(k.oran >= 4.5, tema + ': ' + ad + ' kontrastı ' + k.oran + ' (' + k.yazi + ' / ' + k.zemin + ')');
      }
      for (const tur of ['basari', 'hata']) {
        const k = await page.evaluate(([kod, t]) => { new Function(kod)(); const el = document.getElementById('toast'); el.textContent = 'Örnek ileti'; el.className = 'toast ' + t; return window.__s5Kontrast(el); }, [KONTRAST, tur]);
        dogrula(k.oran >= 4.5, tema + ': tost .' + tur + ' kontrastı ' + k.oran + ' (' + k.yazi + ' / ' + k.zemin + ')');
      }
      await page.evaluate(() => { document.getElementById('toast').className = 'toast basari'; document.getElementById('toast').textContent = 'Kayıt onaylandı.'; });
      await ekran(page, 's501-' + tema + '-kayitlar-ust');
      // Aynı "Onayla" düğmesi Bekleyen ve Kayıtlar'da aynı renkte (bekleyen.css'e özel kural kalmamalı)
      const kay = await kontrastOlc(page, '<button class="btn basari" id="s5-b2">Onayla</button>', '#s5-b2');
      await page.goto(PANEL + '/bekleyen');
      const bek = await kontrastOlc(page, '<button class="btn basari" id="s5-b3">Onayla</button>', '#s5-b3');
      const bekGercek = await page.evaluate((kod) => { new Function(kod)(); const el = document.querySelector('.bekleyen-sayfa .btn.basari'); return el ? window.__s5Kontrast(el) : null; }, KONTRAST);
      dogrula(kay.yazi === bek.yazi, tema + ': yeşil düğme yazısı Kayıtlar ' + kay.yazi + ' / Bekleyen ' + bek.yazi);
      if (bekGercek) dogrula(bekGercek.yazi === kay.yazi && bekGercek.oran >= 4.5, tema + ': Bekleyen sayfasındaki gerçek Onayla düğmesi ' + bekGercek.yazi + ' ' + bekGercek.oran);
      await ekran(page, 's501-' + tema + '-bekleyen');
    } finally { await ctx.close(); }
  }
}

async function menuOlc(page) {
  return page.evaluate(() => {
    const ust = document.getElementById('ust-menu').getBoundingClientRect();
    const ogeler = Array.from(document.querySelectorAll('#ana-menu > a, #ana-menu > .yonetim-menu > .menu-baglanti'))
      .filter((e) => e.offsetParent !== null).map((e) => { const r = e.getBoundingClientRect(); return { m: e.textContent.trim().replace(/\s+/g, ' '), ust: Math.round(r.top), alt: Math.round(r.bottom), sag: Math.round(r.right) }; });
    const kul = document.querySelector('.ust .kullanici').getBoundingClientRect();
    return { yukseklik: Math.round(ust.height), ogeler, kullaniciSol: Math.round(kul.left), sw: document.documentElement.scrollWidth, iw: window.innerWidth };
  });
}

async function s502(browser) {
  for (const ad of ['yonetici', 'sahip1']) {
    for (const g of [1024, 1200, 1280, 1366, 1440, 1460, 1536, 1920]) {
      const ctx = await baglam(browser, g, 'light');
      const page = await ctx.newPage(); izle(page);
      try {
        adim('S5-02 ' + ad + ' ' + g + ': menü tek satır');
        await giris(page, ad);
        await page.goto(PANEL + '/kayitlar');
        const o = await menuOlc(page);
        const ustler = new Set(o.ogeler.map((x) => x.ust));
        dogrula(o.yukseklik <= 60, ad + ' ' + g + ': başlık yüksekliği ' + o.yukseklik + ' px (en çok 60)');
        dogrula(ustler.size === 1, ad + ' ' + g + ': menü öğeleri tek satırda değil: ' + JSON.stringify(o.ogeler.map((x) => x.m + '@' + x.ust)));
        const sonSag = Math.max(...o.ogeler.map((x) => x.sag));
        dogrula(sonSag <= o.kullaniciSol + 1, ad + ' ' + g + ': menü kullanıcı alanının altına giriyor (' + sonSag + ' > ' + o.kullaniciSol + ')');
        dogrula(o.sw <= o.iw + 1, ad + ' ' + g + ': yatay taşma ' + o.sw + ' > ' + o.iw);
        if (g === 1280 || g === 1024 || g === 1366) await ekran(page, 's502-' + ad + '-' + g);
        if (g === 1280 && ad === 'yonetici') {
          await page.click('[data-acilir="yonetim-acilir"]');
          await ekran(page, 's502-' + ad + '-' + g + '-yonetim-acik');
        }
      } finally { await ctx.close(); }
    }
  }
}

// 2.6.0-S5 (inceleme): tek tek genişlikler aradaki bantları yakalamıyordu; aynı sayfada genişlik 5 px adımla değiştirilir.
async function s502Tarama(browser) {
  for (const ad of ['uzunad', 'sahip1', 'cok']) {
    const ctx = await baglam(browser, 1366, 'light');
    const page = await ctx.newPage(); izle(page);
    try {
      adim('S5-02 ' + ad + ': 901-1920 px tarama');
      await giris(page, ad);
      await page.goto(PANEL + '/kayitlar');
      const kotu = [];
      for (let g = 901; g <= 1920; g += 5) {
        await page.setViewportSize({ width: g, height: 900 });
        const o = await page.evaluate(() => {
          const n = document.getElementById('ana-menu');
          const ustler = new Set(Array.from(n.children).filter((e) => e.offsetParent !== null).map((e) => Math.round(e.getBoundingClientRect().top)));
          return { y: Math.round(document.getElementById('ust-menu').getBoundingClientRect().height), satir: ustler.size, tasma: document.documentElement.scrollWidth > window.innerWidth + 1 };
        });
        if (o.y > 60 || o.satir > 1 || o.tasma) kotu.push(g + ':' + o.y + '/' + o.satir);
      }
      dogrula(kotu.length === 0, ad + ': menü şu genişliklerde iki satır ya da taşıyor: ' + kotu.join(' '));
      await page.setViewportSize({ width: 1536, height: 900 });
      await ekran(page, 's502-tarama-' + ad + '-1536');
    } finally { await ctx.close(); }
  }
}

async function s503(browser) {
  for (const [g, tema] of [[1366, 'light'], [390, 'dark']]) {
    const ctx = await baglam(browser, g, tema);
    const page = await ctx.newPage(); izle(page);
    try {
      adim('S5-03 ' + g + ': ilk giriş şifre ekranı');
      await giris(page, 'gecici');
      dogrula(new URL(page.url()).pathname === '/sifre', g + ': geçici şifreli hesap /sifre sayfasına gider (' + page.url() + ')');
      dogrula(!(await page.$('#ana-menu')), g + ': ilk giriş şifre ekranında ana menü yok');
      dogrula(!(await page.$('#zil')), g + ': ilk giriş şifre ekranında zil yok');
      const vazgec = await page.$$eval('a.btn, button', (l) => l.filter((e) => e.offsetParent !== null && e.textContent.trim() === 'Vazgeç').length);
      dogrula(vazgec === 0, g + ': ilk giriş şifre ekranında Vazgeç yok');
      dogrula(await page.isVisible('#sifre-yeni'), g + ': yeni şifre alanı görünür');
      dogrula(await page.isVisible('form[action="/cikis"] button'), g + ': Çıkış düğmesi görünür');
      const t = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
      dogrula(t[0] <= t[1] + 1, g + ': yatay taşma ' + t[0] + ' > ' + t[1]);
      await ekran(page, 's503-ilk-giris-' + g + '-' + tema, true);
    } finally { await ctx.close(); }
  }
}

async function s506(browser) {
  for (const [g, tema] of [[1366, 'light'], [390, 'dark']]) {
    const ctx = await baglam(browser, g, tema);
    const page = await ctx.newPage(); izle(page);
    try {
      adim('S5-06 ' + g + ': İçeriğe atla');
      await giris(page, 'yonetici');
      for (const yol of ['/kayitlar', '/']) {
        await page.goto(PANEL + yol);
        await page.keyboard.press('Tab');
        const ilk = await page.evaluate(() => { const e = document.activeElement; const r = e.getBoundingClientRect(); return { m: (e.textContent || '').trim(), href: e.getAttribute('href'), g: r.width, y: r.height, ust: r.top, sol: r.left, sag: r.right }; });
        dogrula(ilk.m === 'İçeriğe atla' && ilk.href === '#icerik', g + ' ' + yol + ': ilk Tab durağı "İçeriğe atla" değil (' + ilk.m.slice(0, 40) + ')');
        dogrula(ilk.g > 20 && ilk.y >= 20 && ilk.ust >= 0 && ilk.sol >= 0 && ilk.sag <= g, g + ' ' + yol + ': "İçeriğe atla" odakta görünmüyor ' + JSON.stringify(ilk));
        if (yol === '/kayitlar') await ekran(page, 's506-icerige-atla-' + g + '-' + tema);
        await page.keyboard.press('Enter');
        await page.waitForTimeout(100);
        const odak = await page.evaluate(() => document.activeElement && document.activeElement.id);
        dogrula(odak === 'icerik', g + ' ' + yol + ': Enter sonrası odak ana içerikte değil (' + odak + ')');
        await page.keyboard.press('Tab');
        const sonraki = await page.evaluate(() => { const e = document.activeElement; return !!(e && document.getElementById('icerik').contains(e)); });
        dogrula(sonraki, g + ' ' + yol + ': ana içerikten sonraki Tab içerikteki ilk öğeye gitmiyor');
      }
    } finally { await ctx.close(); }
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    const sec = (process.env.S5_SENARYO || '501,502,503,506').split(',');
    if (sec.includes('501')) await s501(browser);
    if (sec.includes('502')) { await s502(browser); await s502Tarama(browser); }
    if (sec.includes('503')) await s503(browser);
    if (sec.includes('506')) await s506(browser);
    dogrula(hatalar.length === 0, 'sayfa ya da konsol hatası yok: ' + hatalar.join(' | '));
    if (sorunlar.length) { process.stdout.write('HATA ' + sorunlar.length + ' sorun\n'); process.exitCode = 1; }
    else process.stdout.write('TAMAM\n');
  } catch (e) {
    process.stdout.write('HATA ' + (e && e.stack || e) + '\n');
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
