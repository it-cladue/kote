/* 2.5.6 (Takım N): görünüm tutarlılığı tarayıcı senaryosu (tests/test_v256_gorunum.py çalıştırır; Node + Playwright yoksa atlanır).
   1) Kullanıcılar (1366 ve 390 px, açık ve koyu tema): her satırın Projeler hücresinde çip var (süperadmin/sahip dahil);
      bir satırdaki tüm .proje-cip aynı yükseklikte; daha uzun metinli
      çip daha kısa metinliden dar değil ve metni kesilmiyor; tablodaki tüm .durum-etiket aynı yükseklikte; tek satırlık
      çip ile rozet yükseklikleri eşit (tek çip sistemi).
   2) 390 px'te 10 sayfada belgenin yatay kaydırması yok (scrollWidth ≤ pencere).
   3) Anahtar sayfalar konsol/sayfa hatası olmadan açılır.
   4) Ölçü sistemi (bilgisayarda 1366 ve telefonda 390 px, sahip gözüyle): Kullanıcılar, Talepler, Kayıtlar (tablo/kart) ve
      Kişiler sayfalarındaki tüm çip/rozet/etiketlerin hesaplanmış yazı boyu, satır yüksekliği, dolgusu ve köşesi aynı; tek
      satırlıkların yüksekliği 0,5 px içinde eşit. Kullanıcılar ve Kişiler tablolarında her hücre dikeyde ortada. Kayıtlar,
      Talepler, Kişiler ve Rapor süzgeç/araç satırlarında düğme, sekme, görünüm seçimi ve girdi/seçim kutuları aynı boyda
      (Rapor'da özel tarih aralığı açıkken de). Bilgisayarda .btn.kucuk her sayfada tek yükseklikte, .btn tek yükseklikte;
      telefonda her düğme en az 40 px. Üst çubuktaki menü, zil ve küçük düğmeler aynı yükseklikte. Dar hücreye sıkıştırılan
      uzun proje çipi kesilmez ve kısa çipten dar olmaz. Kişiler'de "Tüm projeler" de çip. Süperadmin satırında
      "tüm yetkiler" yazmaz.
   Ortam: PANEL_URL, EKRAN_KLASORU. */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';
const hatalar = [];
const sorunlar = [];

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) sorunlar.push(mesaj); }

const SAYFALAR = ['/', '/kayitlar?gorunum=tablo', '/kayitlar?gorunum=kart', '/kayitlar?gorunum=galeri', '/bekleyen', '/talepler',
  '/kisiler', '/rapor/personel', '/yonetim/kullanicilar', '/yonetim/kullanicilar/yeni', '/bildirimler', '/denetim',
  '/yonetim/katalog', '/yonetim/api-anahtarlari', '/profil/iki-adim', '/yonetim/ayarlar'];

async function baglam(browser, genislik, tema) {
  const ctx = await browser.newContext({ viewport: { width: genislik, height: genislik < 700 ? 844 : 900 }, locale: 'tr-TR' });
  await ctx.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  return ctx;
}

async function giris(page, ad) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', ad);
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
}

function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e) + ' @ ' + page.url()));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
  page.on('dialog', (d) => d.dismiss());
}

async function kullanicilarOlc(page, etiket) {
  await page.goto(PANEL + '/yonetim/kullanicilar');
  const o = await page.evaluate(() => {
    const yuv = (x) => Math.round(x * 10) / 10;
    const satirlar = [...document.querySelectorAll('tr.kullanici-satiri')].map((tr) => {
      const cipler = [...tr.querySelectorAll('.proje-cip')].map((c) => {
        const r = c.getBoundingClientRect();
        return { metin: c.textContent.trim(), h: yuv(r.height), w: yuv(r.width), tasan: c.scrollWidth > c.clientWidth + 1 };
      });
      const projeHucresi = tr.querySelector('td[data-etiket="Projeler"]');
      return { id: tr.id, cipler, projeCipi: !!(projeHucresi && projeHucresi.querySelector('.proje-cip')) };
    });
    const etiketler = [...document.querySelectorAll('.kullanici-tablosu tr.kullanici-satiri .durum-etiket')]
      .filter((e) => e.offsetParent !== null).map((e) => ({ metin: e.textContent.trim(), h: yuv(e.getBoundingClientRect().height) }));
    return { satirlar, etiketler };
  });
  const tumCipler = [];
  o.satirlar.forEach((s) => {
    const h = [...new Set(s.cipler.map((c) => c.h))];
    dogrula(h.length <= 1, etiket + ' ' + s.id + ': satırdaki çip yükseklikleri farklı ' + JSON.stringify(s.cipler));
    // Süperadmin/sahip (tüm projeler, en çok yetki) da kutucukla gösterilir; düz küçük yazıyla değil.
    dogrula(s.projeCipi, etiket + ' ' + s.id + ': Projeler hücresinde çip yok (yetkisi çok olan küçük yazıyla görünüyor)');
    s.cipler.forEach((c) => { dogrula(!c.tasan, etiket + ' ' + s.id + ': çip metni kesiliyor "' + c.metin + '"'); tumCipler.push(c); });
  });
  // Metni uzun olan çip, kısa olandan dar olmamalı (tüm tablo genelinde).
  tumCipler.forEach((a) => tumCipler.forEach((b) => {
    if (a.metin.length > b.metin.length + 2 && a.w + 0.5 < b.w) dogrula(false, etiket + ': uzun çip daha dar "' + a.metin + '" ' + a.w + ' < "' + b.metin + '" ' + b.w);
  }));
  const ce = tumCipler.filter((c) => c.h <= 28); // tek satırlık çipler
  const eh = [...new Set(o.etiketler.filter((e) => e.h <= 28).map((e) => e.h))];
  dogrula(eh.length <= 1, etiket + ': durum etiketi yükseklikleri farklı ' + JSON.stringify(o.etiketler));
  if (ce.length && eh.length === 1) {
    const ch = [...new Set(ce.map((c) => c.h))];
    dogrula(ch.length === 1 && Math.abs(ch[0] - eh[0]) <= 1, etiket + ': çip (' + ch + ') ve durum etiketi (' + eh + ') yüksekliği farklı');
  }
  dogrula(tumCipler.length >= 6, etiket + ': yeterli çip yok (' + tumCipler.length + ')');
  await page.screenshot({ path: path.join(EKRAN, 'v256-' + etiket + '-kullanicilar.png'), fullPage: true });
}


// ---------------------------------------------------------------- 4) ölçü sistemi
const CIP = '.proje-cip, .durum-etiket, .rozet, .sayi-rozet, .kategori-rozet, .etiket-kucuk, .kisi-proje, .talep-tur, .talep-durum, .bekleme-rozet';
const CIP_SAYFALARI = ['/yonetim/kullanicilar', '/talepler?sekme=hepsi', '/kayitlar?gorunum=tablo&donem=hepsi&durum=hepsi',
  '/kayitlar?gorunum=kart&donem=hepsi&durum=hepsi', '/kisiler'];

async function git(page, url) { await page.goto(PANEL + url); await page.waitForTimeout(150); }

async function cipSistemi(page, etiket) {
  const imzalar = new Map();
  const yukseklikler = [];
  for (const url of CIP_SAYFALARI) {
    await git(page, url);
    const o = await page.evaluate((CIP) => [...document.querySelectorAll('#icerik ' + CIP.split(', ').join(', #icerik '))]
      // Kayıtlar süzgecindeki proje seçicileri birer düğmedir (çip değil); ayrı ölçüleri vardır.
      .filter((e) => e.offsetParent !== null && !e.closest('.kayit-filtre'))
      .map((e) => {
        const s = getComputedStyle(e); const r = e.getBoundingClientRect();
        return { sinif: e.className, metin: e.textContent.trim().slice(0, 24), h: Math.round(r.height * 100) / 100,
          imza: [s.fontSize, s.lineHeight, s.paddingTop, s.paddingBottom, s.paddingLeft, s.paddingRight, s.borderTopLeftRadius].join(' ') };
      }), CIP);
    dogrula(o.length >= 2, etiket + ' ' + url + ': ölçülecek çip yok');
    o.forEach((c) => {
      if (!imzalar.has(c.imza)) imzalar.set(c.imza, []);
      imzalar.get(c.imza).push(url.split('?')[0] + ' .' + String(c.sinif).split(' ')[0] + ' "' + c.metin + '"');
      if (c.h < 34) yukseklikler.push(c);
    });
  }
  if (imzalar.size > 1) {
    const ozet = [...imzalar.entries()].map(([k, v]) => k + ' ← ' + v.slice(0, 3).join(', ') + (v.length > 3 ? ' (+' + (v.length - 3) + ')' : ''));
    dogrula(false, etiket + ': çip/rozet ölçüleri (yazı boyu, satır, dolgu, köşe) farklı: ' + ozet.join(' || '));
  }
  const hs = yukseklikler.map((c) => c.h);
  if (hs.length) {
    const fark = Math.max(...hs) - Math.min(...hs);
    dogrula(fark <= 0.5, etiket + ': tek satırlık çip yükseklikleri farklı (' + Math.min(...hs) + '–' + Math.max(...hs) + ' px): ' +
      JSON.stringify(yukseklikler.filter((c) => c.h === Math.min(...hs) || c.h === Math.max(...hs)).slice(0, 4).map((c) => c.sinif.split(' ')[0] + ':' + c.h)));
  }
}

async function hucrelerOrtada(page, etiket) {
  for (const [url, tablo] of [['/yonetim/kullanicilar', '.kullanici-tablosu'], ['/kisiler', '.kisi-tablo']]) {
    await git(page, url);
    const yanlis = await page.evaluate((t) => [...document.querySelectorAll(t + ' tbody td')].filter((td) => td.offsetParent !== null)
      .map((td) => getComputedStyle(td).verticalAlign).filter((v) => v !== 'middle'), tablo);
    dogrula(yanlis.length === 0, etiket + ' ' + url + ': ' + yanlis.length + ' hücre dikeyde ortada değil (' + [...new Set(yanlis)].join(',') + ')');
  }
}

// Aynı süzgeç/araç satırındaki denetimlerin (düğme, sekme, görünüm seçimi, girdi, seçim) yükseklikleri
async function satirYukseklikleri(page, url, seciciler, etiket, hazirla) {
  await git(page, url);
  if (hazirla) await page.evaluate(hazirla);
  const o = await page.evaluate((ss) => ss.map((s) => [...document.querySelectorAll(s)].filter((e) => e.offsetParent !== null)
    .map((e) => ({ s, metin: (e.textContent || e.value || e.name || '').trim().slice(0, 14), h: Math.round(e.getBoundingClientRect().height * 10) / 10 }))).flat()
    // Telefonda birden çok satıra sarılan seçim grubu (Dönem: Bugün / Bu hafta / …) tek satırlık denetimle kıyaslanmaz.
    .filter((x) => x.h < 60), seciciler);
  const hs = [...new Set(o.map((x) => x.h))];
  dogrula(o.length >= 2, etiket + ' ' + url + ': ölçülecek denetim yok');
  dogrula(hs.length === 1, etiket + ' ' + url + ': aynı satırdaki denetimlerin yükseklikleri farklı ' + JSON.stringify(o.map((x) => x.metin + '=' + x.h)));
}

async function suzgecSatirlari(page, etiket) {
  await satirYukseklikleri(page, '/kayitlar?gorunum=tablo&donem=hepsi', ['.kayit-filtre .filtre-alan input', '.kayit-filtre .filtre-alan select', '.kayit-filtre .filtre-dugmeler .btn'], etiket + ' Kayıtlar süzgeci',
    () => { const k = document.getElementById('kayit-sayfa'); if (k) k.dataset.suzgec = 'acik'; }); // telefonda süzgeç kapalı başlar
  await satirYukseklikleri(page, '/kayitlar?gorunum=tablo&donem=hepsi', ['.sekme-satir .sekme', '.gorunumler a', '#siralama', '.sayfa-boyu-alan select'], etiket + ' Kayıtlar araç satırı');
  await satirYukseklikleri(page, '/talepler', ['.talep-sekmeler > a', '.talep-suzgec select', '.talep-suzgec .btn'], etiket + ' Talepler');
  await satirYukseklikleri(page, '/kisiler', ['.kisi-filtre input', '.kisi-filtre select', '.kisi-filtre .btn'], etiket + ' Kişiler');
  for (const url of ['/rapor/personel', '/']) {
    await satirYukseklikleri(page, url, ['.po-alan select', '.po-tarihler input', '.po-uygula .btn', '.po-segmentler .po-segment-grup'], etiket + ' Rapor süzgeci (özel aralık açık)',
      () => document.querySelectorAll('[data-po-tarihler]').forEach((e) => { e.hidden = false; }));
  }
}

async function dugmeBoylari(page, etiket, telefon) {
  const kucuk = {}; const normal = {}; const kisa = [];
  for (const url of ['/kayitlar?gorunum=tablo&donem=hepsi', '/kayitlar?gorunum=kart&donem=hepsi', '/talepler?sekme=hepsi', '/talepler', '/kisiler',
    '/yonetim/kullanicilar', '/yonetim/kullanicilar/yeni', '/bekleyen']) {
    await git(page, url);
    const o = await page.evaluate(() => [...document.querySelectorAll('#icerik .btn')]
      // Dönem çipinin içindeki "Tümü / Yalnız bu ay" bağlantısı satır içi bir çip düğmesidir (çip yüksekliği).
      .filter((e) => e.offsetParent !== null && !e.closest('.donem-cip, .modal, dialog, [hidden]'))
      .map((e) => ({ k: e.classList.contains('kucuk'), metin: e.textContent.trim().slice(0, 18), h: Math.round(e.getBoundingClientRect().height * 10) / 10,
        tek: e.getBoundingClientRect().height < parseFloat(getComputedStyle(e).fontSize) * 3.2 })));
    o.forEach((b) => {
      if (telefon) { if (b.h < 40) kisa.push(url + ' "' + b.metin + '" ' + b.h); return; }
      if (!b.tek) return;
      const hedef = b.k ? kucuk : normal;
      (hedef[b.h] = hedef[b.h] || []).push(url.split('?')[0] + ' "' + b.metin + '"');
    });
  }
  if (telefon) dogrula(kisa.length === 0, etiket + ': telefonda 40 px altı düğmeler: ' + kisa.slice(0, 8).join(', '));
  else {
    dogrula(Object.keys(kucuk).length <= 1, etiket + ': .btn.kucuk yükseklikleri farklı ' + JSON.stringify(kucuk));
    dogrula(Object.keys(normal).length <= 1, etiket + ': .btn yükseklikleri farklı ' + JSON.stringify(normal));
  }
}

// Süzgeç çipleri (Kayıtlar proje seçicileri ve Bekleyen yaş süzgeci) iki sayfada aynı boyda
async function suzgecCipleri(page, etiket) {
  const hs = {};
  for (const [url, s] of [['/kayitlar?gorunum=tablo&donem=hepsi', '.kayit-filtre .proje-cip'], ['/bekleyen', '.bo-cip']]) {
    await git(page, url);
    await page.evaluate(() => { const k = document.getElementById('kayit-sayfa'); if (k) k.dataset.suzgec = 'acik'; });
    (await page.$$eval(s, (es) => es.filter((e) => e.offsetParent !== null).map((e) => Math.round(e.getBoundingClientRect().height))))
      .forEach((h) => { (hs[h] = hs[h] || []).push(s); });
  }
  dogrula(Object.keys(hs).length === 1, etiket + ': süzgeç çiplerinin yükseklikleri farklı ' + JSON.stringify(Object.fromEntries(Object.entries(hs).map(([h, v]) => [h, [...new Set(v)]]))));
}

async function ustCubuk(page, etiket) {
  await git(page, '/yonetim/kullanicilar');
  const o = await page.evaluate(() => [...document.querySelectorAll('.ust .menu > a, .ust .menu .menu-baglanti, .ust .zil, .ust .kullanici .btn')]
    .filter((e) => e.offsetParent !== null).map((e) => (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 14) + '=' + Math.round(e.getBoundingClientRect().height)));
  const hs = [...new Set(o.map((x) => x.split('=').pop()))];
  dogrula(o.length >= 4 && hs.length === 1, etiket + ': üst çubuk denetimleri farklı yükseklikte ' + JSON.stringify(o));
}

async function kullanicilarAyrinti(page, etiket) {
  await git(page, '/yonetim/kullanicilar');
  const o = await page.evaluate(() => {
    const satir = (ad) => document.getElementById('kullanici-' + ad);
    const sonuc = {};
    // Süperadmin satırı: yetkisi geniş ama "tüm yetkiler" değil (API anahtarı, süperadmin ve IP yönetimi yalnız sahipte).
    sonuc.superadmin = satir('yonetici').querySelector('td[data-etiket="Projeler"]').textContent.trim();
    // En uzun çipli satırın proje hücresini dar bir kutuya sıkıştır: çip kesilmemeli, kısa çipten dar olmamalı.
    const liste = satir('cok').querySelector('.kapsam-listesi');
    liste.style.maxWidth = '150px'; liste.style.width = '150px';
    const cipler = [...liste.querySelectorAll('.proje-cip')].map((c) => ({ m: c.textContent.trim(), w: c.getBoundingClientRect().width, tasan: c.scrollWidth > c.clientWidth + 1 || c.getBoundingClientRect().right > liste.getBoundingClientRect().right + 1 }));
    sonuc.dar = cipler;
    // Bilgisayarda kısa notlar (2FA "hesap ayarı: zorunlu değil", rol notu) tek satırda kalır; satırlar eşit görünür.
    sonuc.notlar = [...document.querySelectorAll('.kullanici-tablosu .iki-adim-hesap, .kullanici-tablosu .kapsam-notu')].filter((e) => e.offsetParent !== null)
      .map((e) => ({ m: e.textContent.trim(), satir: Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight)) }));
    return sonuc;
  });
  dogrula(!/tüm yetkiler/i.test(o.superadmin), etiket + ': süperadmin satırında "tüm yetkiler" yazıyor: ' + o.superadmin);
  dogrula(/Tüm projeler/.test(o.superadmin), etiket + ': süperadmin satırında "Tüm projeler" yok: ' + o.superadmin);
  o.dar.forEach((a) => {
    dogrula(!a.tasan, etiket + ': dar hücrede çip kesiliyor/taşıyor "' + a.m + '"');
    o.dar.forEach((b) => { if (a.m.length > b.m.length + 2 && a.w + 0.5 < b.w) dogrula(false, etiket + ': dar hücrede uzun çip daha dar "' + a.m + '"'); });
  });
  dogrula(o.dar.length >= 3, etiket + ': dar hücre denemesi için çip yok');
  if (etiket.startsWith('1366') || etiket.startsWith('1920')) {
    o.notlar.forEach((n) => dogrula(n.satir <= 1, etiket + ': not iki satıra kırılıyor "' + n.m + '"'));
  }
}

async function kisilerTumProjeler(page, etiket) {
  await git(page, '/kisiler');
  const o = await page.evaluate(() => [...document.querySelectorAll('.kisi-tablo td[data-baslik="Projeler"]')].filter((td) => /Tüm projeler/.test(td.textContent))
    .map((td) => !!td.querySelector('.kisi-proje')));
  dogrula(o.length >= 1, etiket + ': Kişiler\'de "Tüm projeler" hücresi yok');
  dogrula(o.every(Boolean), etiket + ': Kişiler\'de "Tüm projeler" çip değil, düz yazı');
}

async function olcuSistemi(browser) {
  for (const [genislik, tema] of [[1366, 'light'], [390, 'light']]) {
    const etiket = genislik + '-' + tema;
    adim(etiket + ': ölçü sistemi (sahip)');
    const ctx = await baglam(browser, genislik, tema);
    const page = await ctx.newPage();
    izle(page);
    await giris(page, 'sahip1');
    await cipSistemi(page, etiket);
    await suzgecSatirlari(page, etiket);
    await dugmeBoylari(page, etiket, genislik < 700);
    await kisilerTumProjeler(page, etiket);
    await suzgecCipleri(page, etiket);
    await kullanicilarAyrinti(page, etiket);
    if (genislik >= 1000) { await hucrelerOrtada(page, etiket); await ustCubuk(page, etiket); }
    await ctx.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const [genislik, tema] of [[1366, 'light'], [1366, 'dark'], [390, 'light']]) {
      const etiket = genislik + '-' + tema;
      adim(etiket + ': Kullanıcılar ölçümü (testadmin ve sahip)');
      for (const ad of ['testadmin', 'sahip1']) {
        const ctx = await baglam(browser, genislik, tema);
        const page = await ctx.newPage();
        izle(page);
        await giris(page, ad);
        await kullanicilarOlc(page, etiket + '-' + ad);
        await ctx.close();
      }
    }
    await olcuSistemi(browser);
    adim('390 px: 10+ sayfada yatay taşma ve konsol');
    const ctx = await baglam(browser, 390, 'light');
    const page = await ctx.newPage();
    izle(page);
    await giris(page, 'sahip1');
    for (const s of SAYFALAR) {
      const r = await page.goto(PANEL + s);
      dogrula(r && r.status() === 200, s + ' durum ' + (r && r.status()));
      await page.waitForTimeout(150);
      const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
      dogrula(g[0] <= g[1] + 1, '390 px yatay taşma ' + s + ' (scrollWidth ' + g[0] + ' > ' + g[1] + ')');
    }
    await ctx.close();
    adim('1366 px: konsol hatası yok (sahip)');
    const ctx2 = await baglam(browser, 1366, 'dark');
    const p2 = await ctx2.newPage();
    izle(p2);
    await giris(p2, 'sahip1');
    for (const s of SAYFALAR) await p2.goto(PANEL + s);
    await ctx2.close();
  } finally {
    await browser.close();
  }
  hatalar.forEach((h) => sorunlar.push('hata: ' + h));
  if (sorunlar.length) {
    sorunlar.forEach((s) => process.stdout.write('SORUN ' + s + '\n'));
    process.stdout.write('SORUN SAYISI ' + sorunlar.length + '\n');
    process.exit(1);
  }
  process.stdout.write('TAMAM\n');
})().catch((e) => { process.stdout.write('HATA ' + (e && e.stack || e) + '\n'); process.exit(2); });
