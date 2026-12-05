/* 2.6.0 (Takım S, paket S3): Yönetim sayfalarının görünüm ölçümleri (tests/test_v260_s3_tarayici.py çalıştırır; Node +
   Playwright yoksa atlanır). 1366 px açık tema ve 390 px koyu tema. Ölçümler yumuşaktır: her sayfanın ekran görüntüsü alınır,
   bozukluklar listelenir ve sonda topluca raporlanır (çıkış kodu 1). Ölçülenler:
     S3-07 Kullanıcılar → Düzenle → İşlemler: seçim kutusu yanındaki küçük düğmeyle aynı yükseklikte; işaretsiz projenin
           seviye seçimi soluk. S3-05: kilitli hesapta "Kilitli" etiketi (kontrast ≥ 4,5), tarihli not ve "Kilidi aç".
     S3-10 Proje / Kategoriler: başlıkta ikinci "Yeni proje" yok; "yalnız panelden eklenir" notu ayrı satırda, adla aynı hizada;
           proje satırlarında kayıt sayısı. S3-11: soru kutusu başlığı "Hazır soru: Üye ID" (büyük harfe çevrilmeden).
     S3-13 Düzeltme talepleri: Uygula / Reddet düğmeleri tam genişlik değil.
     S3-14 / S3-02 / S3-03 Telegram ekleyen profili: tek ayar girişi; etiket, çip ve açıklama arasında boşluk; kategori süzgeci
           girdi yüksekliğinde seçim kutusu; özet tabloda DDS tek satır; kayıtsız ekleyende "Kişi ayarları" yok.
     S3-01 proje admininin menüsünde "Taleplerim"; S3-15 Kişi düzenle'de "Gönderim durumu"; S3-04 ?m= iletisi basılmaz.
   Her sayfada yatay taşma, konsol ve sayfa hatası olmamalı. Ortam: PANEL_URL, EKRAN_KLASORU. */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';

const bozuk = [];
const hatalar = [];
function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) { bozuk.push(mesaj); process.stdout.write('BOZUK ' + mesaj + '\n'); } }
async function ekran(page, ad, tam = true) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: tam }); }

function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
  page.on('dialog', (d) => d.accept());
}

async function tasmaYok(page, mesaj) {
  const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  dogrula(g[0] <= g[1] + 1, mesaj + ': yatay taşma (scrollWidth ' + g[0] + ' > ' + g[1] + ')');
}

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

// Öğenin metin rengi ile ilk opak arka planı arasındaki kontrast (WCAG göreli parlaklık); öğe yoksa null.
async function kontrast(page, secici) {
  return page.evaluate((s) => {
    const e = document.querySelector(s);
    if (!e) return null;
    const rgb = (t) => (t.match(/[\d.]+/g) || []).map(Number);
    const L = (c) => { const v = c.slice(0, 3).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
    let b = e, arka = null;
    while (b) { const c = rgb(getComputedStyle(b).backgroundColor); if (c.length >= 3 && (c.length < 4 || c[3] > 0.5)) { arka = c; break; } b = b.parentElement; }
    arka = arka || [255, 255, 255];
    const on = rgb(getComputedStyle(e).color);
    const a = L(on), z = L(arka);
    return Math.round(((Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05)) * 100) / 100;
  }, secici);
}

async function kullanicilar(page, et, telefon) {
  adim(et + ': Kullanıcılar (S3-05, S3-07)');
  await page.goto(PANEL + '/yonetim/kullanicilar');
  const satir = '#kullanici-kilitli';
  dogrula(await page.$(satir + ' [data-kilitli]'), et + ' S3-05: kilitli hesapta "Kilitli" etiketi yok');
  const k = await kontrast(page, satir + ' [data-kilitli]');
  dogrula(k === null || k >= 4.5, et + ' S3-05: "Kilitli" etiketi kontrastı ' + k);
  const not = await page.$eval(satir + ' td[data-etiket="Durum"]', (e) => e.textContent);
  dogrula(/01\.01\.2099 12:00/.test(not), et + ' S3-05: kilit notunda tarih yok ("' + not.trim().replace(/\s+/g, ' ') + '")');
  await tasmaYok(page, et + ' Kullanıcılar listesi');
  await ekran(page, et + '-01-kullanicilar');
  await page.click(satir + ' td.islem-hucre button[data-ac]');
  await page.waitForSelector('#duzenle-kilitli:not([hidden])');
  const panel = '#duzenle-kilitli';
  dogrula(await page.$(panel + ' [data-kilit-ac] button'), et + ' S3-05: İşlemler\'de "Kilidi aç" yok');
  const olcu = await page.evaluate((p) => {
    const sel = document.querySelector(p + ' .islem-girdi select');
    const btn = sel && sel.parentElement.querySelector('.btn');
    const kutu = [...document.querySelectorAll(p + ' [data-proje-satiri]')].find((r) => { const c = r.querySelector('input[data-proje-kutu]'); return c && !c.checked; });
    const s2 = kutu && kutu.querySelector('.seviye-hucre select');
    const acik = [...document.querySelectorAll(p + ' [data-proje-satiri]')].map((r) => r.querySelector('input[data-proje-kutu]:checked') && r.querySelector('.seviye-hucre select')).find(Boolean);
    // 2.6.0-S3 (inceleme): soluk seçimin GÖRÜNEN kontrastı (opacity ataları dahil, arka plana karıştırılmış renk) ≥ 4,5 olmalı.
    const rgb = (t) => (t.match(/[\d.]+/g) || []).map(Number);
    const L = (c) => { const v = c.slice(0, 3).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4); }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
    const gorunen = (e) => {
      if (!e) return null;
      let b = e, arka = null, op = 1;
      for (let x = e; x; x = x.parentElement) op *= Number(getComputedStyle(x).opacity);
      while (b) { const c = rgb(getComputedStyle(b).backgroundColor); if (c.length >= 3 && (c.length < 4 || c[3] > 0.5)) { arka = c; break; } b = b.parentElement; }
      arka = arka || [255, 255, 255];
      const on = rgb(getComputedStyle(e).color).slice(0, 3).map((x, i) => x * op + arka[i] * (1 - op));
      const a = L(on), z = L(arka);
      return Math.round(((Math.max(a, z) + 0.05) / (Math.min(a, z) + 0.05)) * 100) / 100;
    };
    return { sec: sel ? Math.round(sel.getBoundingClientRect().height) : null, dug: btn ? Math.round(btn.getBoundingClientRect().height) : null,
      soluk: gorunen(s2), etkin: gorunen(acik) };
  }, panel);
  dogrula(olcu.sec !== null && olcu.dug !== null && Math.abs(olcu.sec - olcu.dug) <= 1,
    et + ' S3-07: İşlemler satırında seçim kutusu ' + olcu.sec + ' px, düğme ' + olcu.dug + ' px');
  dogrula(olcu.soluk !== null && olcu.etkin !== null && olcu.soluk < olcu.etkin - 0.5,
    et + ' S3-07: işaretsiz projenin seviye seçimi soluk değil (kontrast ' + olcu.soluk + ', işaretli ' + olcu.etkin + ')');
  dogrula(olcu.soluk !== null && olcu.soluk >= 4.5, et + ' S3-07: soluk seviye seçiminin görünen kontrastı ' + olcu.soluk + ' (< 4,5)');
  await page.$eval(panel + ' [data-islemler]', (e) => e.scrollIntoView());
  await tasmaYok(page, et + ' Kullanıcılar Düzenle');
  await ekran(page, et + '-02-kullanici-duzenle-islemler', false);
}

async function katalog(page, et) {
  adim(et + ': Proje / Kategoriler (S3-10, S3-11)');
  await page.goto(PANEL + '/yonetim/katalog');
  dogrula(!(await page.$('.sayfa-baslik a[href="#yeni-proje"]')), et + ' S3-10: başlıkta ikinci "Yeni proje" düğmesi');
  dogrula((await page.$$('[data-proje-kayit-sayisi]')).length > 0, et + ' S3-10: proje satırlarında kayıt sayısı yok');
  const sms = await page.evaluate(() => {
    const n = document.querySelector('.katalog-kayit > summary small.katalog-panel-notu');
    if (!n) return null;
    const ad = n.parentElement.querySelector('b').getBoundingClientRect(), r = n.getBoundingClientRect();
    return { ayriSatir: r.top >= ad.bottom - 1, solFark: Math.round(Math.abs(r.left - ad.left)) };
  });
  dogrula(sms && sms.ayriSatir && sms.solFark <= 2, et + ' S3-10: "yalnız panelden eklenir" notu hizasız ' + JSON.stringify(sms));
  if (sms) { const k = await kontrast(page, '.katalog-panel-notu'); dogrula(k >= 4.5, et + ' S3-10: panel notu kontrastı ' + k); }
  const baslik = await page.evaluate(() => {
    const kat = [...document.querySelectorAll('details.katalog-kayit')].find((d) => d.querySelector('[data-question-list] legend'));
    if (!kat) return null;
    kat.open = true;
    const l = [...kat.querySelectorAll('[data-question-list] legend')].map((x) => x.innerText);
    return l;
  });
  dogrula(baslik && baslik.some((t) => /^Hazır soru: Üye ID$/.test(t)) && !baslik.some((t) => /UYE_|uye_id/i.test(t) && !/Üye ID/.test(t)),
    et + ' S3-11: soru kutusu başlıkları ' + JSON.stringify(baslik));
  await tasmaYok(page, et + ' Proje / Kategoriler');
  await ekran(page, et + '-03-katalog');
}

async function talepler(page, et) {
  adim(et + ': Düzeltme talepleri (S3-13)');
  await page.goto(PANEL + '/talepler?sekme=acik');
  await page.evaluate(() => document.querySelectorAll('.talep-form-kutu').forEach((d) => { d.open = true; }));
  const g = await page.evaluate(() => ['[data-talep-uygula]', '[data-talep-reddet]'].map((s) => { const b = document.querySelector(s); return b ? Math.round(b.getBoundingClientRect().width) : null; }));
  dogrula(g[0] !== null && g[0] < 200 && g[1] !== null && g[1] < 200, et + ' S3-13: Uygula / Reddet düğme genişlikleri ' + JSON.stringify(g));
  await tasmaYok(page, et + ' Düzeltme talepleri');
  await ekran(page, et + '-04-talepler');
}

async function profil(page, et) {
  adim(et + ': Telegram ekleyen profili (S3-02, S3-03, S3-14)');
  await page.goto(PANEL + '/telegram/kullanici/5001/kanitlar');
  const o = await page.evaluate(() => {
    const ayar = [...document.querySelectorAll('a, summary, button')].filter((e) => /ayarları$/.test(e.textContent.trim()) && e.offsetParent !== null).length;
    const kutu = document.querySelector('.profil-ozet > div');
    const parca = kutu ? [...kutu.children].filter((e) => e.offsetParent !== null).map((e) => e.getBoundingClientRect()) : [];
    let enAz = 99;
    for (let i = 1; i < parca.length; i++) if (Math.abs(parca[i].top - parca[i - 1].top) < 8) enAz = Math.min(enAz, Math.round(parca[i].left - parca[i - 1].right));
    const sec = document.getElementById('profil-kategori');
    const satirlar = [...document.querySelectorAll('#profil-capraz tbody tr:not(.alt-toplam) td:first-child b')].map((b) => b.textContent.trim());
    return { ayar, enAz, secim: sec ? sec.tagName : null, yukseklik: sec ? Math.round(sec.getBoundingClientRect().height) : null, satirlar };
  });
  dogrula(o.ayar === 1, et + ' S3-14: ayar girişi sayısı ' + o.ayar + ' (tek olmalı)');
  dogrula(o.enAz >= 6, et + ' S3-14: "Beklenen ana proje" etiketi / çip / açıklama arası ' + o.enAz + ' px');
  dogrula(o.secim === 'SELECT' && o.yukseklik === 40, et + ' S3-02: kategori süzgeci ' + o.secim + ' ' + o.yukseklik + ' px');
  dogrula(o.satirlar.filter((s) => s.toUpperCase() === 'DDS').length === 1, et + ' S3-02: özet tabloda DDS satırları ' + JSON.stringify(o.satirlar));
  await tasmaYok(page, et + ' Telegram profili 5001');
  await ekran(page, et + '-05-profil-5001');
  await page.goto(PANEL + '/telegram/kullanici/777000/kanitlar');
  dogrula(!(await page.$('a[href="/kisiler/777000"]')), et + ' S3-03: kayıtsız ekleyende "Kişi ayarları" bağlantısı (404 verir)');
  const kk = await kontrast(page, '[data-kisi-kayitsiz]');
  dogrula(kk !== null && kk >= 4.5, et + ' S3-03: "Henüz bot ile konuşmadı" notu yok ya da kontrastı ' + kk);
  await tasmaYok(page, et + ' Telegram profili 777000');
  await ekran(page, et + '-06-profil-777000');
}

async function kisiM(page, et) {
  adim(et + ': Kişi düzenle ?m= (S3-04)');
  await page.goto(PANEL + '/kisiler/5001?m=' + encodeURIComponent('Hesabınız askıya alındı'));
  dogrula(!(await page.$('#kisi-mesaj')), et + ' S3-04: URL\'deki ?m= metni panel iletisi olarak basıldı');
  await ekran(page, et + '-07-kisi-m-param', false);
}

async function projeAdmini(page, et, telefon) {
  adim(et + ': proje admini menüsü ve Kişi düzenle (S3-01, S3-15)');
  await page.goto(PANEL + '/');
  dogrula(await page.$('#ana-menu a[data-taleplerim-menu]'), et + ' S3-01: proje admininin menüsünde "Taleplerim" yok');
  await tasmaYok(page, et + ' proje admini ana sayfa');
  if (!telefon) {
    const sigiyor = await page.evaluate(() => { const m = document.getElementById('ana-menu'); return !m || m.scrollWidth <= m.clientWidth + 1; });
    dogrula(sigiyor, et + ' S3-01: üst menü taşıyor');
  }
  await page.goto(PANEL + '/talepler');
  await ekran(page, et + '-08-taleplerim');
  await page.goto(PANEL + '/kisiler/5001');
  const h = await page.$eval('#durdur h2', (e) => e.textContent.trim()).catch(() => null);
  dogrula(h === 'Gönderim durumu', et + ' S3-15: salt-okunur kart başlığı "' + h + '"');
  dogrula(!(await page.$('#sinir')), et + ' S3-15: ayrı salt-okunur "Günlük sınır" kartı');
  await tasmaYok(page, et + ' proje admini Kişi düzenle');
  await ekran(page, et + '-09-kisi-proje-admini');
}

async function goruntuleyici(page, et) {
  adim(et + ': görüntüleyici Düzeltme talepleri boş durumu (S3-01)');
  await page.goto(PANEL + '/talepler');
  const metin = await page.textContent('#talep-liste');
  dogrula(!/Düzeltme talebi aç/.test(metin), et + ' S3-01: görüntüleyiciye açamayacağı düğme anlatılıyor');
  const k = await kontrast(page, '[data-talep-yetkisiz]');
  dogrula(k !== null && k >= 4.5, et + ' S3-01: yetkisiz boş durum notu yok ya da kontrastı ' + k);
  await ekran(page, et + '-10-talepler-goruntuleyici', false);
}

async function oturum(browser, genislik, tema, ad, isler) {
  const ctx = await baglam(browser, genislik, tema);
  const page = await ctx.newPage();
  izle(page);
  try {
    await giris(page, ad);
    for (const is of isler) {
      try { await is(page); } catch (e) { bozuk.push(genislik + '-' + tema + ' ' + ad + ': ' + e.message.split('\n')[0]); }
    }
  } finally {
    await ctx.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    for (const [genislik, tema] of [[1366, 'light'], [390, 'dark']]) {
      const et = genislik + '-' + tema, telefon = genislik < 700;
      await oturum(browser, genislik, tema, 'testadmin', [(p) => kullanicilar(p, et, telefon), (p) => katalog(p, et), (p) => talepler(p, et),
        (p) => profil(p, et), (p) => kisiM(p, et)]);
      await oturum(browser, genislik, tema, 'lider', [(p) => projeAdmini(p, et, telefon)]);
      await oturum(browser, genislik, tema, 'gor', [(p) => goruntuleyici(p, et)]);
    }
  } finally {
    await browser.close();
  }
  if (hatalar.length) bozuk.push('Konsol / sayfa hataları: ' + JSON.stringify(hatalar.slice(0, 10)));
  if (bozuk.length) {
    process.stdout.write('SONUC ' + bozuk.length + ' bozukluk\n' + bozuk.map((b) => ' - ' + b).join('\n') + '\n');
    process.exit(1);
  }
  process.stdout.write('TAMAM\n');
})().catch((e) => { process.stdout.write('HATA ' + (e && e.stack || e) + '\n'); process.exit(1); });
