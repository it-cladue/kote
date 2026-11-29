/* 2.5.0 (B): düzeltme talebi tarayıcı senaryosu. tests/test_v250_b.py çalıştırır (Node + Playwright yoksa atlanır).
   Akış: proje admini (lider) kayıt penceresinden "Düzeltme talebi aç" → süperadminin "Yönetim" düğmesindeki talep rozeti
   kendiliğinden 1 olur (başlık 1366 px'te tek satırda kalır) → süperadmin /talepler sayfasında "Uygula" der → rozet 0 (gizli) olur, kayıt PA projesine geçer.
   Telefon (390 px): talep formu ve /talepler sayfası yatay taşmadan açılır.
   Ortam: PANEL_URL, KAYIT1, KAYIT2, EKRAN_KLASOR. */
'use strict';
const { chromium } = require('playwright');
const path = require('path');

const PANEL = process.env.PANEL_URL;
const K1 = process.env.KAYIT1;
const K2 = process.env.KAYIT2;
const EKRAN = process.env.EKRAN_KLASOR || '';
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad) {
  if (!EKRAN) return;
  const dosya = path.join(EKRAN, ad + '.png');
  await page.screenshot({ path: dosya, fullPage: false });
  process.stdout.write('EKRAN ' + dosya + '\n');
}
async function tasmaYok(page, ad) {
  const t = await page.evaluate(() => ({ s: document.documentElement.scrollWidth, c: document.documentElement.clientWidth }));
  dogrula(t.s <= t.c + 1, ad + ': yatay taşma ' + t.s + ' > ' + t.c);
}
async function menuTekSatir(page, ad) {
  const m = await page.evaluate(() => {
    const y = document.querySelector('[data-acilir="yonetim-acilir"]'), ilk = document.querySelector('#ana-menu > a');
    return { yon: Math.round(y.getBoundingClientRect().top), ilk: Math.round(ilk.getBoundingClientRect().top) };
  });
  dogrula(Math.abs(m.yon - m.ilk) <= 4, ad + ': başlık menüsü iki satıra taştı ' + JSON.stringify(m));
}
async function oturum(browser, kullanici, viewport, yoklama) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1, locale: 'tr-TR' });
  await context.addInitScript((ms) => { try { localStorage.setItem('kanit-panel-tema', 'light'); } catch (_) {} window.KP_YOKLAMA_MS = ms; }, yoklama || 600000);
  const page = await context.newPage();
  const hatalar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('dialog', (d) => { hatalar.push('Beklenmeyen diyalog: ' + d.message()); return d.dismiss(); });
  await page.goto(PANEL + '/giris');
  await page.fill('#giris-kullanici', kullanici);
  await page.fill('#giris-sifre', SIFRE);
  await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
  return { context, page, hatalar };
}
async function toastBekle(page, rx) {
  await page.waitForFunction((k) => { const t = document.getElementById('toast'); return t && !t.classList.contains('gizli') && new RegExp(k).test(t.textContent); }, rx.source, { timeout: 15000 });
}
async function kayitAc(page, kid) {
  await page.goto(PANEL + '/kayitlar?durum=hepsi&ac=' + kid);
  await page.waitForFunction((id) => { const b = document.getElementById('modal-baslik'); return b && b.textContent === 'Kayıt #' + id; }, String(kid));
  await page.waitForSelector('#m-talep-dugme:not([disabled])');
}
async function rozet(page) {
  return page.evaluate(() => { const a = document.querySelector('[data-talep-rozet]'); return a ? { gorunur: !a.classList.contains('gizli'), sayi: a.querySelector('[data-talep-sayi]').textContent } : null; });
}

(async () => {
  const browser = await chromium.launch();
  try {
    // Süperadmin ana sayfada bekler; zil yoklaması 800 ms (rozet canlı güncellenmeli).
    adim('superadmin-bekliyor');
    const yon = await oturum(browser, 'testadmin', { width: 1366, height: 900 }, 800);
    let rz = await rozet(yon.page);
    dogrula(rz && !rz.gorunur && rz.sayi === '0', 'başlangıçta talep rozeti gizli olmalı: ' + JSON.stringify(rz));

    adim('proje-admini-talep-acar');
    const lid = await oturum(browser, 'lider', { width: 1366, height: 900 });
    await kayitAc(lid.page, K1);
    await lid.page.click('#m-talep-dugme');
    await lid.page.waitForSelector('#m-talep-formu');
    await lid.page.selectOption('#m-talep-formu [name=tur]', 'proje_tasi');
    await lid.page.selectOption('#m-talep-formu [name=hedef_proje]', 'PA');
    await lid.page.waitForFunction(() => { const s = document.querySelector('#m-talep-formu [name=hedef_kategori]'); return s && !s.disabled && s.options.length > 1; });
    await lid.page.selectOption('#m-talep-formu [name=hedef_kategori]', 'dds');
    await lid.page.fill('#m-talep-formu [name=sebep]', 'Kanıt yanlışlıkla OF projesine gönderilmiş; PA olmalı.');
    await ekran(lid.page, 'talep-formu-1366');
    await lid.page.click('#m-talep-formu button[type=submit]');
    await toastBekle(lid.page, /Talep #\d+ açıldı/);
    await lid.page.waitForFunction(() => { const d = document.getElementById('m-talepler-kutu'); return d && d.open && /açık/.test(d.textContent) && /Projeyi değiştir/.test(d.textContent); });
    await ekran(lid.page, 'kayit-penceresi-talep-1366');
    dogrula(!(await lid.page.isVisible('#m-tasi-dugme')), 'proje admini "Projeye taşı" düğmesini görmemeli');
    // 2.5.1 (G): pencere açıkken kayıt proje admininde kilitlidir (inceleme kilidi); süperadmin uygulamadan önce pencere kapanır.
    await lid.page.click('#modal .modal-kapat');
    await lid.page.waitForFunction(async (k) => { const r = await fetch('/kayit/' + k + '/kilit', { headers: { 'X-Requested-With': 'XMLHttpRequest' } });
      const d = await r.json(); return d.kilit && !d.kilit.var; }, K1, { timeout: 10000, polling: 200 });

    adim('rozet-canli-guncellenir');
    await yon.page.waitForFunction(() => { const a = document.querySelector('[data-talep-rozet]'); return a && !a.classList.contains('gizli') && a.querySelector('[data-talep-sayi]').textContent === '1'; }, null, { timeout: 15000 });

    await menuTekSatir(yon.page, 'açık talep varken 1366');
    await ekran(yon.page, 'baslik-rozet-1366');

    adim('superadmin-uygular');
    await yon.page.click('[data-acilir="yonetim-acilir"]');
    await yon.page.click('[data-talep-baglanti]');
    await yon.page.waitForURL(/\/talepler/);
    dogrula(await yon.page.locator('.talep-satir.durum-acik').count() === 1, 'Açık sekmesinde tek talep olmalı');
    await ekran(yon.page, 'talepler-1366');
    await tasmaYok(yon.page, 'talepler 1366');
    await Promise.all([yon.page.waitForURL(/\/talepler/), yon.page.click('[data-talep-uygula]')]);
    await yon.page.waitForSelector('.bilgi-serit');
    const serit = await yon.page.locator('.bilgi-serit').textContent();
    dogrula(/uygulandı/.test(serit), 'uygulandı bildirimi yok: ' + serit);
    rz = await rozet(yon.page);
    dogrula(rz && !rz.gorunur && rz.sayi === '0', 'uygulamadan sonra rozet 0 olmalı: ' + JSON.stringify(rz));
    dogrula(await yon.page.locator('.talep-satir.durum-acik').count() === 0, 'Açık sekmesi boşalmalı');

    adim('superadmin-dogrudan-tasima-dugmesi');
    await kayitAc(yon.page, K2);
    dogrula(await yon.page.isVisible('#m-tasi-dugme'), 'süperadmin "Projeye taşı" düğmesini görmeli');

    adim('telefon-390');
    const tel = await oturum(browser, 'lider', { width: 390, height: 844 });
    await kayitAc(tel.page, K2);
    await tel.page.click('#m-talep-dugme');
    await tel.page.selectOption('#m-talep-formu [name=tur]', 'bilgi');
    await tel.page.check('#m-talep-formu [name=alan_uye_id]');
    await tel.page.fill('#m-talep-formu [name=uye_id]', '998877');
    await tel.page.fill('#m-talep-formu [name=sebep]', 'Üye ID yanlış yazılmış.');
    await tel.page.locator('#m-talep-formu').scrollIntoViewIfNeeded();
    await ekran(tel.page, 'talep-formu-390');
    await tel.page.click('#m-talep-formu button[type=submit]');
    await toastBekle(tel.page, /Talep #\d+ açıldı/);
    await tel.page.goto(PANEL + '/talepler');
    dogrula(await tel.page.locator('.talep-satir').count() === 2, 'Benim sekmesinde iki talep olmalı');
    dogrula(/uygulandı|Yapıldı/.test(await tel.page.locator('.talep-liste').textContent()), 'sonuçlanan talep Benim sekmesinde görünmeli');
    await tasmaYok(tel.page, 'talepler 390');
    await ekran(tel.page, 'talepler-benim-390');
    const ytel = await oturum(browser, 'testadmin', { width: 390, height: 844 });
    await ytel.page.goto(PANEL + '/talepler');
    await tasmaYok(ytel.page, 'talepler süperadmin 390');
    await ekran(ytel.page, 'talepler-acik-390');

    for (const o of [yon, lid, tel, ytel]) dogrula(!o.hatalar.length, 'sayfa hataları: ' + o.hatalar.join(' | '));
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stdout.write('HATA ' + (e && e.stack || e) + '\n'); process.exit(1); });
