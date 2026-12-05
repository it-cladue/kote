/* 2.6.0 (Takım R): şifre belirleme / sahipte görme ve İşlem Geçmişi görünürlüğü için tarayıcı senaryosu
   (tests/test_v260_r_gorunurluk.py çalıştırır; Node + Playwright yoksa atlanır).
   1366 px açık tema ve 390 px koyu tema:
     - sahip ('sahip1') Kullanıcılar → okur → Düzenle → "Şifre belirle" alanına şifre yazar, "Kaydet ve göster" der, kartta
       "Belirlediğiniz şifre" ve şifreyi görür; sayfa yenilenince kart gider, İşlemler'in başında maskeli "Geçerli şifre" kalır;
       "Göster" şifreyi sunucudan alır, 30 sn sonra yeniden maskelenir (saat taklidi); "Kopyala" panoya yazar.
     - kendi satırında "Şifre belirle" yok, "Şifre değiştir" bağlantısı var.
     - proje admini ('lider'): menüde İşlem Geçmişi yok, ana sayfada Son işlemler yok ve yatay taşma yok; kayıt penceresinde
       "İşlem geçmişi" bölümü gizli. Sahipte görünür.
   Konsol ve sayfa hatası olmamalı. Ortam: PANEL_URL, EKRAN_KLASORU, KAYIT_ID. */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const KAYIT = process.env.KAYIT_ID;
const SIFRE = 'Test-Password-123!';
const MASKE = '•'.repeat(8);

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad, tam = true) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: tam }); }

const hatalar = [];
function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
  page.on('dialog', (d) => d.accept());
}

async function tasmaYok(page, mesaj) {
  const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  dogrula(g[0] <= g[1] + 1, mesaj + ' (scrollWidth ' + g[0] + ' > ' + g[1] + ')');
}

async function baglam(browser, genislik, tema) {
  const ctx = await browser.newContext({ viewport: { width: genislik, height: genislik < 700 ? 844 : 900 }, locale: 'tr-TR' });
  await ctx.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  try { await ctx.grantPermissions(['clipboard-read', 'clipboard-write'], { origin: PANEL }); } catch (_) {}
  return ctx;
}

async function giris(page, ad) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', ad);
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
}

async function kayitAc(page) {
  const yanit = page.waitForResponse((r) => r.url().endsWith('/kayit/' + KAYIT) && r.request().method() === 'GET');
  await page.goto(PANEL + '/kayitlar?durum=hepsi&ac=' + KAYIT);
  await yanit;
  await page.waitForFunction(() => { const m = document.getElementById('m-butonlar'); return m && document.getElementById('m-gecmis-sayi'); });
  await page.waitForTimeout(300);
}

async function sahipSenaryosu(browser, genislik, tema, sifre) {
  const etiket = genislik + '-' + tema;
  const ctx = await baglam(browser, genislik, tema);
  const page = await ctx.newPage();
  izle(page);
  await page.clock.install();
  try {
    adim(etiket + ': sahip girişi, okur için şifre belirle');
    await giris(page, 'sahip1');
    await page.goto(PANEL + '/yonetim/kullanicilar');
    await page.click('#kullanici-okur td.islem-hucre button[data-ac]');
    await page.waitForSelector('#duzenle-okur:not([hidden])');
    const form = '#duzenle-okur form[data-sifre-belirle]';
    dogrula(await page.isVisible(form), 'Şifre belirle formu görünür');
    dogrula(!(await page.isChecked(form + ' input[name="ilk_giriste_degissin"]')), 'ilk girişte değişsin kutusu varsayılan işaretsiz');
    await page.fill(form + ' input[name="yeni_sifre"]', sifre);
    await page.$eval(form, (e) => e.scrollIntoView({ block: 'center' }));
    await tasmaYok(page, etiket + ' Şifre belirle formu');
    await ekran(page, etiket + '-01-sifre-belirle-formu', false);
    await Promise.all([page.waitForNavigation(), page.click(form + ' button')]);
    dogrula(await page.isVisible('#gecici-sifre'), 'sonuç kartı');
    const kart = await page.textContent('#gecici-sifre');
    dogrula(kart.includes('Belirlediğiniz şifre') && kart.includes('Bu şifre bu sayfada bir kez görünür.'), 'kart metni: ' + kart);
    dogrula((await page.textContent('#gecici-sifre-deger')).trim() === sifre, 'kartta yazılan şifre');
    await tasmaYok(page, etiket + ' sonuç kartı');
    await ekran(page, etiket + '-02-sonuc-karti', false);

    adim(etiket + ': yenile → kart yok, Geçerli şifre maskeli; Göster / 30 sn / Kopyala');
    await page.goto(PANEL + '/yonetim/kullanicilar');
    dogrula(!(await page.$('#gecici-sifre')), 'kart bir kez gösterildi');
    dogrula(!(await page.content()).includes(sifre), 'düz metin sayfada yok');
    await page.click('#kullanici-okur td.islem-hucre button[data-ac]');
    const kutu = '#duzenle-okur [data-sifre-sakli="okur"]';
    await page.waitForSelector(kutu);
    dogrula((await page.textContent(kutu + ' [data-sifre-deger]')).trim() === MASKE, 'maskeli');
    await page.click(kutu + ' [data-sifre-goster]');
    await page.waitForFunction((s) => document.querySelector('[data-sifre-sakli="okur"] [data-sifre-deger]').textContent === s, sifre);
    dogrula((await page.textContent(kutu + ' [data-sifre-goster]')).trim() === 'Gizle', 'düğme Gizle oldu');
    await page.$eval(kutu, (e) => e.scrollIntoView({ block: 'center' }));
    await tasmaYok(page, etiket + ' Geçerli şifre açık');
    await ekran(page, etiket + '-03-gecerli-sifre-acik', false);
    await page.clock.runFor(31000);
    dogrula((await page.textContent(kutu + ' [data-sifre-deger]')).trim() === MASKE, '30 sn sonra yeniden maskelendi');
    dogrula((await page.textContent(kutu + ' [data-sifre-goster]')).trim() === 'Göster', 'düğme Göster\'e döndü');
    await page.click(kutu + ' [data-sifre-kopyala]');
    await page.waitForTimeout(300);
    let pano = null;
    try { pano = await page.evaluate(() => navigator.clipboard.readText()); } catch (_) { pano = null; }
    if (pano !== null) dogrula(pano === sifre, 'panoya şifre kopyalandı: ' + pano);
    else dogrula((await page.textContent('body')).includes('Kopyalandı'), 'Kopyalandı bildirimi');
    dogrula((await page.textContent(kutu + ' [data-sifre-deger]')).trim() === MASKE, 'Kopyala değeri ekranda açmaz');
    await ekran(page, etiket + '-04-gecerli-sifre-maskeli', false);

    adim(etiket + ': kendi satırı');
    await page.click('#kullanici-sahip1 td.islem-hucre button[data-ac]');
    await page.waitForSelector('#duzenle-sahip1:not([hidden])');
    dogrula(await page.isVisible('#duzenle-sahip1 [data-kendi-sifre] a[href="/sifre"]'), 'kendi satırında Şifre değiştir bağlantısı');
    dogrula(!(await page.$('#duzenle-sahip1 form[data-sifre-belirle]')), 'kendi satırında Şifre belirle yok');
    await page.$eval('#duzenle-sahip1 [data-kendi-sifre]', (e) => e.scrollIntoView({ block: 'center' }));
    await tasmaYok(page, etiket + ' kendi satırı');
    await ekran(page, etiket + '-05-kendi-satiri', false);

    adim(etiket + ': sahipte kayıt penceresi İşlem geçmişi görünür');
    await kayitAc(page);
    dogrula(await page.isVisible('#m-gecmis-kutu'), 'sahipte İşlem geçmişi bölümü');
  } catch (e) {
    try { await ekran(page, etiket + '-sahip-hata'); } catch (_) {}
    throw new Error(etiket + ' sahip: ' + (e && e.message) + ' @ ' + page.url());
  } finally {
    await ctx.close();
  }
}

async function projeAdminiSenaryosu(browser, genislik, tema) {
  const etiket = genislik + '-' + tema;
  const ctx = await baglam(browser, genislik, tema);
  const page = await ctx.newPage();
  izle(page);
  try {
    adim(etiket + ': proje admini ana sayfa');
    await giris(page, 'lider');
    await page.goto(PANEL + '/');
    dogrula(!(await page.$('#ana-menu a[href="/denetim"]')), 'menüde İşlem Geçmişi yok');
    dogrula(!(await page.$('#son-islemler-baslik')), 'Son işlemler kartı yok');
    dogrula(await page.isVisible('#hizli-baslik'), 'Sık kullanılan sayfalar görünür');
    await tasmaYok(page, etiket + ' proje admini ana sayfa');
    await ekran(page, etiket + '-06-proje-admini-ana');
    adim(etiket + ': proje admini kayıt penceresi');
    await kayitAc(page);
    dogrula(await page.isHidden('#m-gecmis-kutu'), 'proje admininde İşlem geçmişi bölümü gizli');
    await tasmaYok(page, etiket + ' proje admini kayıt penceresi');
    await ekran(page, etiket + '-07-proje-admini-kayit', false);
    const r = await page.goto(PANEL + '/denetim');
    dogrula(r.status() === 403, '/denetim 403: ' + r.status());
  } catch (e) {
    try { await ekran(page, etiket + '-proje-hata'); } catch (_) {}
    throw new Error(etiket + ' proje admini: ' + (e && e.message) + ' @ ' + page.url());
  } finally {
    await ctx.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    await sahipSenaryosu(browser, 1366, 'light', 'Tarayici-Belirlenen-91');
    await sahipSenaryosu(browser, 390, 'dark', 'Telefon-Belirlenen-92');
    await projeAdminiSenaryosu(browser, 1366, 'light');
    await projeAdminiSenaryosu(browser, 390, 'dark');
    const kalan = hatalar.filter((h) => !/403 \(FORBIDDEN\)/.test(h));
    dogrula(kalan.length === 0, 'sayfa ya da konsol hatası yok: ' + kalan.join(' | '));
    process.stdout.write('TAMAM\n');
  } catch (e) {
    process.stdout.write('HATA ' + (e && e.stack || e) + '\n');
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
