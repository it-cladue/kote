/* 2.6.0 (Takım S4): sahip teknik sayfaları görünüm ölçümleri (tests/test_v260_s4_sahip.py çalıştırır; Node + Playwright yoksa atlanır).
     S4-04  Veri aktarımı 390 px: yatay kaydırma yok; "Son aktarımlar" kart düzeninde İndir/Sil görünür (iç kaydırma yok).
     S4-06  Yedekler 390 px: yatay kaydırma yok; komutlar kelime ortasından bölünmez (word-break: break-all yok).
     S4-10  Veri aktarımı 1366 px: cümle içindeki <code> satır içi; geçersiz artımlı değer kırmızı (aria-invalid), ipucu değeri
            kabul etmiş gibi yazmaz, hata iletisi flash-hata ve kontrastı ≥ 4,5:1 (açık ve koyu tema).
     S4-13  Erişim sınırı: bütün form düğmeleri aynı yükseklikte; 390 px'te onay etiketi metni tek blok (sıkışmaz).
     S4-14  Arşiv: boş durum kartı ızgaranın tüm genişliğinde.
     S4-15  Ana sayfa Sistem durumu: çip tek satır (390 px), alt bağlantılar aynı yükseklikte; Bot üst eylemleri 390 px'te 2 sütun.
     S4-03  Bot işleminden sonra (PRG) hata iletisi görünür alanda (çapa sayfayı kaydırmaz); hatalı ID kartta geri dolu
            (390 ve 1366 px, açık ve koyu tema).
     Genel  Sayfalar 390 px'te yatay kaydırma yapmaz (açık ve koyu tema), 1366 px'te başlık ve eylemler hizalı.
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
async function ekran(page, ad, tam = true) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: tam }); }

function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error' && !/Failed to load resource/.test(m.text())) hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
  page.on('dialog', (d) => d.accept());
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

async function tasma(page) {
  return page.evaluate(() => Math.max(document.documentElement.scrollWidth, document.body.scrollWidth) - window.innerWidth);
}

async function kontrast(page, secici) {
  return page.evaluate((s) => {
    const el = document.querySelector(s);
    if (!el) return null;
    function rgb(v) { return v.match(/[\d.]+/g).map(Number); }
    function kanal(c) { c /= 255; return c <= 0.03928 ? c / 12.92 : Math.pow((c + 0.055) / 1.055, 2.4); }
    function L(c) { return 0.2126 * kanal(c[0]) + 0.7152 * kanal(c[1]) + 0.0722 * kanal(c[2]); }
    let zemin = null; let e = el;
    while (e) { const c = rgb(getComputedStyle(e).backgroundColor); if (c.length < 4 || c[3] > 0.99) { zemin = c; break; } e = e.parentElement; }
    if (!zemin) zemin = [255, 255, 255];
    const a = L(rgb(getComputedStyle(el).color)); const b = L(zemin);
    return Math.round(((Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)) * 100) / 100;
  }, secici);
}

// 2.6.0-S4: var olmayan kişiye "Tam sıfırla" → yönlendirilen sayfada hata iletisi görünür alanda olmalı.
async function botHataIletisi(page, genislik, tema) {
  await page.goto(PANEL + '/bot');
  await page.fill('#sifirla-tg', '987654321');
  await page.check('#sifirla-onay');
  await Promise.all([page.waitForNavigation(), page.click('#sifirla-tg >> xpath=ancestor::form//button')]);
  await page.waitForTimeout(150);
  const s = await page.evaluate(() => {
    const f = Array.from(document.querySelectorAll('.flash-hata')).find((e) => /kayıtlı Telegram kullanıcısı yok/.test(e.innerText));
    if (!f) return null;
    const r = f.getBoundingClientRect();
    return { ust: r.top, alt: r.bottom, yuk: window.innerHeight, url: location.href, deger: document.querySelector('#sifirla-tg').value };
  });
  dogrula(s !== null, `Bot hata iletisi yok (${genislik} px, ${tema})`);
  if (s) {
    dogrula(s.ust >= 0 && s.alt <= s.yuk, `Bot hata iletisi görünür alanın dışında (${genislik} px, ${tema}): ${s.ust}-${s.alt} / ${s.yuk} ${s.url}`);
    dogrula(!/#/.test(s.url), 'Bot işleminden sonra adres çapa taşıyor: ' + s.url);
    dogrula(s.deger === '987654321', 'hatalı Telegram ID kartta geri doldurulmadı: ' + s.deger);
  }
  await ekran(page, `${genislik}_${tema}_bot_hata`, false);
}

const SAYFALAR = [['ana', '/'], ['bot', '/bot'], ['bot_kisi', '/bot/kullanici/5001'], ['yedekler', '/yonetim/yedekler'],
  ['ayarlar', '/yonetim/ayarlar'], ['api', '/yonetim/api-anahtarlari'], ['erisim', '/yonetim/erisim'],
  ['veri_aktarimi', '/yonetim/veri-aktarimi'], ['arsiv', '/arsiv']];

(async () => {
  const browser = await chromium.launch();
  try {
    for (const tema of ['light', 'dark']) {
      const ctx = await baglam(browser, 390, tema);
      const page = await ctx.newPage(); izle(page);
      await giris(page, 'sahip1');
      adim('390 px (' + tema + '): yatay kaydırma yok');
      for (const [ad, yol] of SAYFALAR) {
        await page.goto(PANEL + yol);
        const t = await tasma(page);
        dogrula(t <= 0, `${yol} 390 px (${tema}) yatay taşma ${t} px`);
        await ekran(page, `390_${tema}_${ad}`);
      }

      adim('S4-04 veri aktarımı 390: İndir/Sil iç kaydırmasız görünür');
      await page.goto(PANEL + '/yonetim/veri-aktarimi');
      const va = await page.evaluate(() => {
        const k = document.querySelector('#va-liste').closest('.kaydir');
        const indir = document.querySelector('#va-liste a.btn');
        const r = indir.getBoundingClientRect();
        return { icKaydirma: k.scrollHeight - k.clientHeight, yatay: k.scrollWidth - k.clientWidth, sag: r.right, sol: r.left, en: window.innerWidth };
      });
      dogrula(va.icKaydirma <= 1, `Son aktarımlar iç dikey kaydırma ${va.icKaydirma} px (İndir/Sil gizleniyor)`);
      dogrula(va.yatay <= 1, `Son aktarımlar iç yatay kaydırma ${va.yatay} px`);
      dogrula(va.sol >= 0 && va.sag <= va.en, `İndir düğmesi görünür alanın dışında (${va.sol}-${va.sag} / ${va.en})`);
      await page.locator('#va-liste').scrollIntoViewIfNeeded();
      await ekran(page, `390_${tema}_veri_aktarimi_liste`, false);

      adim('S4-06 yedekler 390: komut bölünmesi');
      await page.goto(PANEL + '/yonetim/yedekler');
      const kirilma = await page.evaluate(() => Array.from(document.querySelectorAll('.komut-kutu code')).map((c) => getComputedStyle(c).wordBreak));
      dogrula(kirilma.length > 0 && kirilma.every((w) => w !== 'break-all'), 'yedek komutları break-all ile kelime ortasından bölünüyor: ' + kirilma.join(','));

      adim('S4-13 erişim 390: onay etiketi tek blok');
      await page.goto(PANEL + '/yonetim/erisim');
      const etiket = await page.evaluate(() => {
        const l = document.querySelector('input[name="kendimi_disarida"]').closest('label');
        const s = l.querySelector(':scope > span');
        return s ? { oran: s.getBoundingClientRect().width / l.getBoundingClientRect().width } : null;
      });
      dogrula(etiket && etiket.oran >= 0.8, 'onay etiketi metni sıkışık (span yok ya da dar): ' + JSON.stringify(etiket));

      adim('S4-15 ana sayfa 390: çip tek satır; Bot üst eylemleri 2 sütun');
      await page.goto(PANEL + '/');
      const cip = await page.evaluate(() => {
        const e = document.querySelector('.sd-genel'); const r = e.getBoundingClientRect();
        const cy = parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--cip-yukseklik')) || 24;
        const alt = Array.from(document.querySelectorAll('.sd-alt a')).map((a) => Math.round(a.getBoundingClientRect().height));
        return { h: r.height, cy, alt };
      });
      dogrula(cip.h <= cip.cy + 2, `Sistem durumu çipi iki satır (${cip.h} px > ${cip.cy})`);
      dogrula(cip.alt.length === 3 && new Set(cip.alt).size === 1, 'Sistem durumu alt bağlantıları farklı yükseklikte: ' + cip.alt.join(','));
      await page.locator('#sistem-durumu').scrollIntoViewIfNeeded();
      await ekran(page, `390_${tema}_sistem_durumu`, false);
      await page.goto(PANEL + '/bot');
      const ust = await page.evaluate(() => {
        const k = document.querySelector('.sayfa-baslik .baslik-eylemler'); const kw = k.getBoundingClientRect().width;
        return Array.from(k.querySelectorAll('.btn')).map((b) => Math.round(b.getBoundingClientRect().width / kw * 100));
      });
      dogrula(ust.every((o) => o <= 60), 'Bot üst eylemlerinde tek başına tam genişlik düğme var (% genişlik): ' + ust.join(','));
      await ekran(page, `390_${tema}_bot_ust`, false);
      adim('S4-03 bot 390: işlem sonrası hata iletisi görünür');
      await botHataIletisi(page, 390, tema);
      await ctx.close();
    }

    for (const tema of ['light', 'dark']) {
      const ctx = await baglam(browser, 1366, tema);
      const page = await ctx.newPage(); izle(page);
      await giris(page, 'sahip1');
      adim('1366 px (' + tema + ') ekranlar ve hizalama');
      for (const [ad, yol] of SAYFALAR) {
        await page.goto(PANEL + yol);
        const t = await tasma(page);
        dogrula(t <= 0, `${yol} 1366 px (${tema}) yatay taşma ${t} px`);
        const hiza = await page.evaluate(() => {
          const b = document.querySelector('.sayfa-baslik'); const m = document.querySelector('main');
          if (!b || !m) return 0;
          const kart = Array.from(m.querySelectorAll('.kart')).find((k) => k.getBoundingClientRect().width > 0) || b;
          return Math.abs(b.getBoundingClientRect().left - kart.getBoundingClientRect().left);
        });
        dogrula(hiza <= 1, `${yol} başlık ile ilk kart sol kenarı hizasız (${hiza} px)`);
        await ekran(page, `1366_${tema}_${ad}`);
      }

      adim('S4-03 bot 1366: işlem sonrası hata iletisi görünür');
      await botHataIletisi(page, 1366, tema);

      adim('S4-10 veri aktarımı: satır içi code, geçersiz artımlı değer');
      await page.goto(PANEL + '/yonetim/veri-aktarimi');
      const goruntu = await page.evaluate(() => Array.from(document.querySelectorAll('.va-komut p code')).map((c) => getComputedStyle(c).display));
      dogrula(goruntu.length >= 2 && goruntu.every((d) => d === 'inline'), 'komut kartında cümle içi code blok oluyor: ' + goruntu.join(','));
      await page.fill('#va-sonra', 'abc');
      const uyari = await page.evaluate(() => ({ inv: document.querySelector('#va-sonra').getAttribute('aria-invalid'),
        ipucu: document.querySelector('#va-artimli-uyari').hidden ? '' : document.querySelector('#va-artimli-uyari').innerText,
        hata: !!document.querySelector('#va-sonra-hata') && !document.querySelector('#va-sonra-hata').hidden }));
      dogrula(uyari.inv === 'true', 'geçersiz artımlı değerde aria-invalid yok');
      dogrula(!/abc sonras/.test(uyari.ipucu), 'ipucu geçersiz değeri kabul etmiş gibi yazıyor: ' + uyari.ipucu);
      dogrula(uyari.hata, 'geçersiz değer için alan altı hata görünmüyor');
      await page.click('#va-baslat');
      await page.waitForTimeout(300);
      const m = await page.evaluate(() => ({ sinif: document.querySelector('#va-mesaj').className, metin: document.querySelector('#va-mesaj').innerText }));
      dogrula(/flash-hata/.test(m.sinif) && /^Hata/.test(m.metin), 'hata iletisi gri/küçük (flash-hata yok): ' + JSON.stringify(m));
      const k1 = await kontrast(page, '#va-mesaj'); const k2 = await kontrast(page, '#va-sonra-hata');
      dogrula(k1 >= 4.5 && k2 >= 4.5, `hata iletisi kontrastı düşük (${tema}): ${k1} / ${k2}`);
      await page.locator('#va-form').scrollIntoViewIfNeeded();
      await ekran(page, `1366_${tema}_veri_aktarimi_gecersiz`, false);

      adim('S4-13 erişim: düğme ölçüsü tek');
      await page.goto(PANEL + '/yonetim/erisim');
      const yuk = await page.evaluate(() => Array.from(document.querySelectorAll('main form .btn, main .adres-kutu .btn')).map((b) => Math.round(b.getBoundingClientRect().height)));
      dogrula(yuk.length >= 3 && new Set(yuk).size === 1, 'Erişim sınırı düğmeleri farklı yükseklikte: ' + yuk.join(','));

      adim('S4-14 arşiv: boş durum tüm genişlik');
      await page.goto(PANEL + '/arsiv');
      const bos = await page.evaluate(() => {
        const iz = document.querySelector('.arsiv-izgara'); const b = iz && iz.querySelector('.bos-durum');
        return b ? b.getBoundingClientRect().width / iz.getBoundingClientRect().width : null;
      });
      dogrula(bos !== null && bos >= 0.98, 'Arşiv boş durum kartı tek hücre genişliğinde: ' + bos);
      await ctx.close();
    }
  } catch (e) {
    sorunlar.push('istisna: ' + (e && e.stack || e));
  } finally {
    await browser.close();
  }
  if (hatalar.length) { process.stdout.write('JS HATALARI\n' + hatalar.join('\n') + '\n'); }
  dogrula(hatalar.length === 0, 'sayfa/konsol hatası: ' + hatalar.length);
  if (sorunlar.length) { process.stdout.write('SORUNLAR (' + sorunlar.length + ')\n' + sorunlar.join('\n') + '\n'); process.exit(1); }
  process.stdout.write('TAMAM\n');
})();
