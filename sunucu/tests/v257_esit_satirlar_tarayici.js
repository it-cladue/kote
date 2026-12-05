/* 2.5.7 (Takım O): Kullanıcılar listesinde eşit satır yüksekliği (tests/test_v257_esit_satirlar.py çalıştırır).
   1) 1366 ve 1920 px (sahip gözüyle): 0, 1, 2, 3, 7 projeli hesaplar, sahip, süperadmin ve kategori kapsamlı hesabın
      satırları (tr.kullanici-satiri) ±6 px içinde aynı yükseklikte. Her hesabın yüksekliği "OLCU" satırında yazılır.
   2) 7 projeli satırda "+N proje" düğmesi var; basınca satır uzar ve düğme "daha az" olur; yeniden basınca eski boyuna döner.
   3) Projeler hücresindeki çiplerde seviye metni yok (seviye bir kez, grup başında); grup adları satırda tekrarlanmaz.
   4) Kapsamlı hesabın çipinde kategori sayısı ve data-kategori-kapsami var.
   5) Rol, 2FA ve Durum notları ile kullanıcı adı tek satır; görünen ad en çok iki satır.
   6) 390 px: yatay taşma yok, Projeler hücresi yine gruplu; "+N proje" orada da açılıp kapanır.
   Düzeltme turu (aynı dosya): ölçüm bütün tr.kullanici-satiri satırlarında, 1280 / 1366 / 1920 px'te ve 1366'da koyu temada da
   yapılır. Ayrıca:
   7) grup içinde alt satıra kayan kod çipleri seviye adının altına değil ilk çipin hizasına gelir (asılı girinti);
   8) gruplar yetki gücüne göre sıralı (Proje admini önce), en güçlü seviye "+N proje" arkasında kalmaz;
   9) aynı satırdaki Rol, 2FA ve Durum etiketleri aynı yükseklikte başlar (satır üstünden aynı uzaklık, bütün satırlarda);
   10) Durum'un ikinci satırında tek not: kilit > son giriş; "İlk girişte şifre değiştirecek" etiketin yanında kısa işaret.
       Görünen not kesilmez (1366 ve üstü);
   11) "+N proje" düğmesindeki N, hücrede gerçekten görünmeyen çip sayısına eşit; düğmenin başlığı gizli kodları sayar.
   Ortam: PANEL_URL, EKRAN_KLASORU (ekran görüntüleri v257-<genişlik>-kullanicilar.png). */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';
// En az bu hesaplar listede olmalı; eşitlik denetimi bütün satırlarda yapılır.
const HESAPLAR = ['yetkisiz', 'okur', 'onayci', 'ozel', 'genis', 'cok', 'tekseviye', 'sahip1', 'yonetici', 'kapsamli', 'testadmin', 'karma', 'kilitli'];
const sorunlar = [];
const hatalar = [];
function dogrula(k, m) { if (!k) sorunlar.push(m); }
function yaz(m) { process.stdout.write(m + '\n'); }

async function sayfaAc(browser, genislik, tema) {
  tema = tema || 'light';
  const ctx = await browser.newContext({ viewport: { width: genislik, height: genislik < 700 ? 844 : 900 }, locale: 'tr-TR', colorScheme: tema });
  await ctx.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  const page = await ctx.newPage();
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push('konsol: ' + m.text()); });
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', 'sahip1');
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
  await page.goto(PANEL + '/yonetim/kullanicilar');
  await page.waitForTimeout(200);
  return { ctx, page };
}

const boylar = (page) => page.evaluate(() => Object.fromEntries([...document.querySelectorAll('tr.kullanici-satiri')]
  .map((tr) => [tr.id.replace('kullanici-', ''), tr.offsetHeight])));

// Gizli çip sayısı: liste kutusunun alt kenarının altında kalan (çipin yarısından fazlası görünmüyor) ya da "+N proje"
// düğmesinin altında kaldığı için gizlenmiş (visibility: hidden) çipler. panel.js'teki sayımdan bağımsız ölçülür.
const gizliCipler = (page, ad) => page.evaluate((ad) => {
  const l = document.querySelector('#kullanici-' + ad + ' [data-proje-listesi]');
  if (!l) return null;
  const alt = l.getBoundingClientRect().bottom;
  return [...l.querySelectorAll('.proje-cip')].filter((c) => { const r = c.getBoundingClientRect(); return r.top + r.height / 2 > alt || getComputedStyle(c).visibility === 'hidden'; })
    .map((c) => c.firstChild && c.textContent.trim());
}, ad);

async function genis(browser, genislik, tema) {
  tema = tema || 'light';
  const et = genislik + ' px' + (tema === 'dark' ? ' (koyu)' : '');
  const ek = tema === 'dark' ? '-koyu' : '';
  const { ctx, page } = await sayfaAc(browser, genislik, tema);
  const h = await boylar(page);
  yaz('OLCU ' + genislik + ek + ' ' + JSON.stringify(h));
  const eksik = HESAPLAR.filter((ad) => !(ad in h));
  dogrula(!eksik.length, et + ': eksik hesap satırı ' + JSON.stringify(eksik));
  const hs = Object.values(h);
  const fark = Math.max(...hs) - Math.min(...hs);
  dogrula(fark <= 6, et + ': satır yükseklikleri eşit değil (fark ' + fark + ' px) ' + JSON.stringify(h));
  await page.screenshot({ path: path.join(EKRAN, 'v257-' + genislik + ek + '-kullanicilar.png'), fullPage: true });
  // Bilgi: "…" ile kısalan notlar/etiketler (tam metin başlıkta) ve sütun genişlikleri
  yaz('KESIK ' + genislik + ' ' + JSON.stringify(await page.evaluate(() => [...document.querySelectorAll('.kullanici-tablosu tr.kullanici-satiri .hucre-not, .kullanici-tablosu tr.kullanici-satiri .kapsam-notu, .kullanici-tablosu tr.kullanici-satiri .durum-etiket, .kullanici-satir-ad small')]
    .filter((e) => e.offsetParent !== null && e.scrollWidth > e.clientWidth + 1).map((e) => e.textContent.trim() + ' (' + e.clientWidth + '/' + e.scrollWidth + ')'))));
  yaz('SUTUN ' + genislik + ' ' + JSON.stringify(await page.evaluate(() => [...document.querySelectorAll('.kullanici-tablosu thead th')].map((th) => Math.round(th.getBoundingClientRect().width)))));

  const o = await page.evaluate(() => {
    const seviye = /Görüntüleyici|Düzenleyici|Proje admini|Onay|Düzenleme|Silme|Özel/;
    const satirlar = {};
    const satirSayisi = (e) => Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight));
    document.querySelectorAll('tr.kullanici-satiri').forEach((tr) => {
      const td = tr.querySelector('td[data-etiket="Projeler"]');
      const gruplar = [...td.querySelectorAll('.yetki-grup-ad')].map((g) => g.textContent.trim());
      const cipler = [...td.querySelectorAll('.proje-cip')].filter((c) => !c.classList.contains('tum-cip') && !c.classList.contains('bos-cip'));
      const notlar = [...tr.querySelectorAll('td small')].filter((n) => n.offsetParent !== null && n.textContent.trim() && !n.closest('.kullanici-satir-ad'))
        .map((n) => ({ m: n.textContent.trim(), satir: satirSayisi(n) }));
      const ad = tr.querySelector('.kullanici-satir-ad b');
      const kAd = tr.querySelector('.kullanici-satir-ad small');
      satirlar[tr.id.replace('kullanici-', '')] = {
        gruplar, cipSeviyeli: cipler.filter((c) => seviye.test(c.textContent)).map((c) => c.textContent.trim()),
        cipSayi: cipler.length, notlar, adSatir: ad ? satirSayisi(ad) : 0, kAdSatir: kAd ? satirSayisi(kAd) : 0,
        kapsam: [...td.querySelectorAll('[data-kategori-kapsami]')].map((c) => ({ m: c.textContent.trim(), n: c.dataset.kategoriKapsami, t: c.title })),
        dugme: (td.querySelector('[data-proje-ac]') || {}).textContent || '',
      };
    });
    return satirlar;
  });
  Object.entries(o).forEach(([ad, s]) => {
    dogrula(s.cipSeviyeli.length === 0, et + ' ' + ad + ': çipte seviye metni tekrarı ' + JSON.stringify(s.cipSeviyeli));
    dogrula(new Set(s.gruplar).size === s.gruplar.length, et + ' ' + ad + ': grup adı tekrarlanıyor ' + JSON.stringify(s.gruplar));
    s.notlar.forEach((n) => dogrula(n.satir <= 1, et + ' ' + ad + ': not iki satıra kırılıyor "' + n.m + '"'));
    dogrula(s.adSatir <= 2, et + ' ' + ad + ': görünen ad ' + s.adSatir + ' satır');
    dogrula(s.kAdSatir <= 1, et + ' ' + ad + ': kullanıcı adı ' + s.kAdSatir + ' satır');
  });
  dogrula(o.cok && o.cok.gruplar.length >= 3 && o.cok.cipSayi === 7, et + ': 7 projeli satır gruplu değil ' + JSON.stringify(o.cok && { g: o.cok.gruplar, c: o.cok.cipSayi }));
  dogrula(o.cok && /^\+\d+ proje$/.test(o.cok.dugme.trim()), et + ': 7 projeli satırda "+N proje" düğmesi yok (' + (o.cok && o.cok.dugme) + ')');
  const k = (o.kapsamli || {}).kapsam || [];
  dogrula(k.length === 1 && k[0].n === '3' && /·\s*3/.test(k[0].m) && /yalnız 3 kategori/.test(k[0].t), et + ': kapsamlı çip sayıyı göstermiyor ' + JSON.stringify(k));

  // 7) asılı girinti, 8) güç sırası, 9) etiket hizası, 10) Durum notu, 11) "+N" = gizli çip sayısı
  const d = await page.evaluate(() => {
    const guc = (ad) => ({ 'Proje admini': 7, 'Düzenleyici': 1, 'Görüntüleyici': 0 }[ad] ??
      ad.split(' + ').reduce((t, p) => t + ({ Onay: 4, Silme: 2, 'Düzenleme': 1 }[p] || 0), 0));
    const r = {};
    document.querySelectorAll('tr.kullanici-satiri').forEach((tr) => {
      const ad = tr.id.replace('kullanici-', '');
      const ust = tr.getBoundingClientRect().top;
      const liste = tr.querySelector('[data-proje-listesi]');
      const alt = liste.getBoundingClientRect().bottom;
      const girinti = [];
      tr.querySelectorAll('.yetki-grup').forEach((g) => {
        const etiket = g.querySelector('.yetki-grup-ad').getBoundingClientRect();
        const cipler = [...g.querySelectorAll('.proje-cip')].map((c) => c.getBoundingClientRect());
        cipler.forEach((c) => { if (c.left < etiket.right - 1) girinti.push(g.querySelector('.yetki-grup-ad').textContent); });
        // alt satıra kayan ilk çip, ilk çiple aynı sol kenarda başlamalı
        const satirBas = cipler.filter((c, i) => i > 0 && c.top > cipler[i - 1].top + 2).map((c) => c.left);
        satirBas.forEach((x) => { if (Math.abs(x - cipler[0].left) > 1) girinti.push(g.querySelector('.yetki-grup-ad').textContent + ' (kayık ' + Math.round(x - cipler[0].left) + ')'); });
      });
      const gruplar = [...tr.querySelectorAll('.yetki-grup-ad')].map((e) => ({ ad: e.textContent.trim(), gorunur: e.getBoundingClientRect().top + 4 < alt }));
      const etiketUst = ['Rol', '2FA', 'Durum'].map((k) => { const e = tr.querySelector('td[data-etiket="' + k + '"] .durum-etiket'); return e ? Math.round(e.getBoundingClientRect().top - ust) : null; });
      const dTd = tr.querySelector('td[data-etiket="Durum"]');
      const notlar = [...dTd.querySelectorAll('.hucre-not')].filter((n) => n.offsetParent !== null && n.textContent.trim())
        .map((n) => ({ m: n.textContent.trim(), kesik: n.scrollWidth > n.clientWidth + 1, t: n.title || '' }));
      const isaret = dTd.querySelector('[data-sifre-degisecek]');
      const dugme = tr.querySelector('[data-proje-ac]');
      r[ad] = { girinti, gruplar, sira: gruplar.map((g) => guc(g.ad)), etiketUst, notlar,
        isaret: isaret ? { m: isaret.textContent.trim(), t: isaret.title, gorunur: isaret.offsetParent !== null, ust: Math.round(isaret.getBoundingClientRect().top - ust) } : null,
        dugme: dugme && !dugme.hidden ? { m: dugme.textContent.trim(), t: dugme.title } : null };
    });
    return r;
  });
  const n = (m) => { const x = /^\+(\d+) proje$/.exec(m || ''); return x ? +x[1] : 0; };
  for (const [ad, s] of Object.entries(d)) {
    dogrula(!s.girinti.length, et + ' ' + ad + ': alt satıra kayan çipler seviye adının altına giriyor ' + JSON.stringify(s.girinti));
    dogrula(s.sira.every((v, i) => i === 0 || s.sira[i - 1] >= v), et + ' ' + ad + ': gruplar yetki gücüne göre sıralı değil ' + JSON.stringify(s.gruplar.map((g) => g.ad)));
    if (s.gruplar.length) dogrula(s.gruplar[0].gorunur, et + ' ' + ad + ': en güçlü seviye (' + s.gruplar[0].ad + ') görünmüyor');
    const u = s.etiketUst.filter((v) => v !== null);
    dogrula(u.length === 3 && Math.max(...u) - Math.min(...u) <= 2, et + ' ' + ad + ': Rol/2FA/Durum etiketleri aynı hizada değil ' + JSON.stringify(s.etiketUst));
    dogrula(s.notlar.length <= 1, et + ' ' + ad + ': Durum\'da birden çok not satırı ' + JSON.stringify(s.notlar));
    if (genislik >= 1366) s.notlar.forEach((x) => dogrula(!x.kesik, et + ' ' + ad + ': Durum notu kesik "' + x.m + '"'));
    const gizli = await gizliCipler(page, ad);
    if (gizli && (gizli.length || s.dugme)) {
      dogrula(s.dugme && n(s.dugme.m) === gizli.length, et + ' ' + ad + ': "+N proje" sayısı gizli çip sayısına eşit değil (' + (s.dugme && s.dugme.m) + ' / ' + gizli.length + ')');
      dogrula(s.dugme && gizli.every((k) => s.dugme.t.includes(k.split(' ')[0])), et + ' ' + ad + ': düğme başlığı gizli kodları saymıyor "' + (s.dugme && s.dugme.t) + '" ' + JSON.stringify(gizli));
    }
  }
  // Satırlar arası hiza: bütün satırlarda etiketler satır üstünden aynı uzaklıkta
  const ustler = Object.values(d).map((s) => s.etiketUst[2]).filter((v) => v !== null);
  dogrula(Math.max(...ustler) - Math.min(...ustler) <= 2, et + ': Durum etiketi satırlar arasında farklı yükseklikte ' + JSON.stringify(ustler));
  // Durum notu önceliği: kilit > son giriş; şifre değişikliği etiketin yanında kısa işaret
  // 2.6.0-S3 (S3-05): bugün bitmeyen kilitte (2099) tarih de yazılır
  const km = d.karma || {}, kl = d.kilitli || {};
  dogrula(km.notlar && km.notlar.length === 1 && /^Son giriş: 2026-12-03 11:36/.test(km.notlar[0].m), et + ' karma: "Son giriş" görünmüyor ' + JSON.stringify(km.notlar));
  dogrula(km.isaret && km.isaret.gorunur && /İlk girişte şifre değiştirecek/.test(km.isaret.t), et + ' karma: şifre işareti yok ' + JSON.stringify(km.isaret));
  dogrula(kl.notlar && kl.notlar.length === 1 && /^Kilitli: 01\.01\.2099 12:00 kadar$/.test(kl.notlar[0].m) && /kilidi hemen açar/.test(kl.notlar[0].t) && /Son giriş: 2026-12-02/.test(kl.notlar[0].t),
    et + ' kilitli: kilit notu / başlığı eksik ' + JSON.stringify(kl.notlar));
  dogrula(kl.isaret && kl.isaret.gorunur, et + ' kilitli: şifre işareti yok');
  if (km.isaret) dogrula(Math.abs(km.isaret.ust - km.etiketUst[2]) <= 4, et + ' karma: şifre işareti etiketle aynı satırda değil');
  yaz('GRUP ' + genislik + ek + ' ' + JSON.stringify(Object.fromEntries(Object.entries(d).filter(([, s]) => s.gruplar.length)
    .map(([ad, s]) => [ad, s.gruplar.filter((g) => g.gorunur).map((g) => g.ad).join('|') + (s.dugme ? ' ' + s.dugme.m : '')]))));
  if (tema === 'dark') { await ctx.close(); return; }

  // Kişiler: Telegram kişisinin proje çipleri zaten yalnız proje kodudur (seviye metni yok). En kötü durum (7 projenin hepsi
  // kişiye özel kurallı) tek satıra sığmalı: bir hücreye 7 kod çipi konup yüksekliği ölçülür.
  await page.goto(PANEL + '/kisiler');
  const kisi = await page.evaluate(() => {
    const td = document.querySelector('.kisi-tablo td[data-baslik="Projeler"]');
    if (!td) return null;
    const once = td.getBoundingClientRect().height;
    td.innerHTML = ['BETA', 'GA', 'HI', 'OF', 'PA', 'PP', 'VI'].map((k) => '<span class="kisi-proje izinli">' + k + '</span> ').join('');
    const cipler = [...td.querySelectorAll('.kisi-proje')];
    const ustler = new Set(cipler.map((c) => Math.round(c.getBoundingClientRect().top)));
    return { genislik: Math.round(td.getBoundingClientRect().width), satir: ustler.size, once: Math.round(once), sonra: Math.round(td.getBoundingClientRect().height) };
  });
  yaz('KISILER ' + genislik + ' ' + JSON.stringify(kisi));
  dogrula(kisi && kisi.satir === 1, et + ': Kişiler\'de 7 proje kodu tek satıra sığmıyor ' + JSON.stringify(kisi));
  await page.goto(PANEL + '/yonetim/kullanicilar');
  await page.waitForTimeout(150);

  // "+N proje" aç / kapa
  const dugme = page.locator('#kullanici-cok [data-proje-ac]');
  if (await dugme.count()) {
    const once = (await boylar(page)).cok;
    await dugme.click();
    await page.waitForTimeout(100);
    const acik = (await boylar(page)).cok;
    const metin = (await dugme.textContent()).trim();
    const gorunen = await page.evaluate(() => [...document.querySelectorAll('#kullanici-cok .proje-cip')].filter((c) => c.offsetParent !== null).length);
    dogrula(acik > once && metin === 'daha az' && gorunen === 7, et + ': "+N proje" açılmadı (' + once + ' → ' + acik + ', "' + metin + '", görünen çip ' + gorunen + ')');
    yaz('OLCU ' + genislik + ' cok acik ' + acik);
    await page.screenshot({ path: path.join(EKRAN, 'v257-' + genislik + '-kullanicilar-acik.png'), fullPage: true });
    await dugme.click();
    await page.waitForTimeout(100);
    const kapali = (await boylar(page)).cok;
    dogrula(Math.abs(kapali - once) <= 1 && /^\+\d+ proje$/.test((await dugme.textContent()).trim()), et + ': "daha az" kapatmadı (' + once + ' → ' + kapali + ')');
  }
  await ctx.close();
}

async function acKapa(page, et, ad) {
  const dugme = page.locator('#kullanici-' + ad + ' [data-proje-ac]');
  if (!(await dugme.count()) || await dugme.isHidden()) { dogrula(false, et + ': ' + ad + ' satırında "+N proje" yok'); return; }
  const once = (await boylar(page))[ad];
  const ilk = (await dugme.textContent()).trim();
  await dugme.click();
  await page.waitForTimeout(100);
  const acik = (await boylar(page))[ad];
  const metin = (await dugme.textContent()).trim();
  await dugme.click();
  await page.waitForTimeout(100);
  const kapali = (await boylar(page))[ad];
  const son = (await dugme.textContent()).trim();
  yaz('ACKAPA ' + et + ' ' + ad + ' ' + once + ' "' + ilk + '" -> ' + acik + ' "' + metin + '" -> ' + kapali + ' "' + son + '"');
  dogrula(acik > once && metin === 'daha az' && Math.abs(kapali - once) <= 1 && son === ilk, et + ': ' + ad + ' aç/kapa çalışmadı');
}

async function telefon(browser) {
  const { ctx, page } = await sayfaAc(browser, 390);
  const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  dogrula(g[0] <= g[1] + 1, '390 px: yatay taşma (scrollWidth ' + g[0] + ' > ' + g[1] + ')');
  yaz('OLCU 390 ' + JSON.stringify(await boylar(page)));
  const grup = await page.evaluate(() => document.querySelectorAll('#kullanici-cok .yetki-grup').length);
  dogrula(grup >= 3, '390 px: Projeler hücresi gruplu değil');
  await acKapa(page, '390 px', 'cok');
  await page.screenshot({ path: path.join(EKRAN, 'v257-390-kullanicilar.png'), fullPage: true });
  await ctx.close();
}

(async () => {
  const browser = await chromium.launch();
  try {
    await genis(browser, 1366);
    await genis(browser, 1366, 'dark');
    await genis(browser, 1920);
    await genis(browser, 1280);
    await telefon(browser);
  } finally {
    await browser.close();
  }
  hatalar.forEach((h) => sorunlar.push('hata: ' + h));
  if (sorunlar.length) {
    sorunlar.forEach((s) => yaz('SORUN ' + s));
    yaz('SORUN SAYISI ' + sorunlar.length);
    process.exit(1);
  }
  yaz('TAMAM');
})().catch((e) => { yaz('HATA ' + (e && e.stack || e)); process.exit(2); });
