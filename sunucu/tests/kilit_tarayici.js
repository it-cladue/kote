/* 2.5.1 (G): inceleme kilidi — iki ayrı tarayıcı oturumu (aynı projenin iki onaycısı). tests/test_v251_g.py çalıştırır;
   Node + Playwright yoksa atlanır.
   Senaryo: A (ayse) kaydı açar → B (mehmet) Bekleyen onaylar'da satırda "🔒 Ayşe Yılmaz inceliyor" rozetini görür, satırdaki
   Onayla 409 iletisini gösterir → B aynı kaydı açar: şerit görünür, düğmeler kapalı (gizli değil), O tuşu bir şey yapmaz, yorum
   alanı açık → A pencereyi kapatır → B'nin yoklaması (≤10 sn) kilidi alır, şerit "Kilit kalktı" der, düğmeler açılır → B onaylar.
   Ek adımlar: 390 px Kayıtlar tablosunda kilit rozeti satır düzenini bozmaz; nabız kilidi canlı tutar, hareketsizlikte nabız kesilir
   ve hareketle geri gelir; "Onayla ve sonraki" kilitli sıradaki kayda geçer ve şeridi gösterir; süperadmin "Kilidi kaldır" der
   (onay penceresi), kilit sahibinin şeridi "Kilidiniz ... kaldırıldı" yazar; Bekleyen onaylar toplu onayı kilitli satırı atlar ve
   adını yazar, kilitli satırın Onayla düğmesi soluktur.
   Ekran görüntüleri 1366 ve 390 px, açık ve koyu tema. Ortam: PANEL_URL, EKRAN_KLASOR, KAYIT_IDLER (virgüllü; sonuncusu ana
   senaryoda onaylanır, ilk üçü ek adımlarda kullanılır). */
'use strict';
/* 2.5.4 (K2): Kayıtlar varsayılan olarak bu ayı gösterir; testin kayıtları 2 gün öncesine yazıldığı için (ayın 1–2'sinde geçen ay)
   Kayıtlar adresleri donem=hepsi taşır. */
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '/tmp/kanit-ekran/p251-G';
const IDLER = String(process.env.KAYIT_IDLER || '').split(',').filter(Boolean);
const KID = IDLER[IDLER.length - 1];
const SIFRE = 'Test-Password-123!';
const KILITLI = 'Bu kaydı şu an Ayşe Yılmaz inceliyor';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function bekle(ms) { await new Promise((r) => setTimeout(r, ms)); }

async function oturum(browser, kullanici, genislik, yukseklik, tema, secenek) {
  const sec = secenek || {};
  const context = await browser.newContext({ viewport: { width: genislik, height: yukseklik }, locale: 'tr-TR', colorScheme: tema });
  await context.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  if (sec.pencere) await context.addInitScript((v) => { Object.keys(v).forEach((k) => { window[k] = v[k]; }); }, sec.pencere);
  const page = await context.newPage();
  const hatalar = [], diyaloglar = [];
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('dialog', async (d) => {
    if (sec.diyalogKabul) { diyaloglar.push(d.message()); await d.accept(); return; }
    hatalar.push('beklenmeyen tarayıcı penceresi: ' + d.message()); await d.dismiss();
  });
  await page.goto(PANEL + '/giris');
  await page.fill('#giris-kullanici', kullanici);
  await page.fill('#giris-sifre', SIFRE);
  await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);
  return { context, page, hatalar, diyaloglar };
}
async function pencereAcik(page, id) {
  await page.waitForSelector('#modal:not(.gizli)');
  await page.waitForFunction((k) => (document.getElementById('modal-baslik') || {}).textContent === 'Kayıt #' + k &&
    document.querySelectorAll('#m-butonlar button').length > 0, id, { timeout: 15000 });
}
/* Sunucu tarafı koşulu Node'dan yoklar (sayfa içi async yüklem waitForFunction'da hemen "doğru" sayılabiliyor). */
async function kosulBekle(kosul, sure, mesaj) {
  const son = Date.now() + (sure || 15000);
  for (;;) {
    if (await kosul()) return;
    if (Date.now() > son) throw new Error('DOĞRULAMA: zaman aşımı: ' + mesaj);
    await bekle(300);
  }
}
async function kilitBende(page, id) {
  await kosulBekle(async () => { const k = await kalanSn(page, id); return k && k.bende; }, 15000, 'kilit #' + id + ' bu oturuma geçmedi');
}
async function kayitJson(page, id) {
  return page.evaluate(async (k) => (await fetch('/kayit/' + k, { headers: { 'X-Requested-With': 'XMLHttpRequest' } })).json(), id);
}
async function seritMetni(page) { return page.evaluate(() => { const s = document.getElementById('m-kilit'); return s && !s.classList.contains('gizli') ? s.textContent : ''; }); }
async function kalanSn(page, id) {
  return page.evaluate(async (k) => { const d = await (await fetch('/kayit/' + k + '/kilit', { headers: { 'X-Requested-With': 'XMLHttpRequest' } })).json(); return d.kilit; }, id);
}
async function seritBekle(page, metin, sure) {
  await page.waitForFunction((m) => { const s = document.getElementById('m-kilit'); return s && !s.classList.contains('gizli') && s.textContent.indexOf(m) >= 0; }, metin, { timeout: sure || 10000 });
}
async function yatayTasma(page) { return page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth); }

(async () => {
  dogrula(KID, 'KAYIT_IDLER boş');
  const browser = await chromium.launch();
  try {
    adim('A kaydı açar (kilit A\'da)');
    const A = await oturum(browser, 'ayse', 1366, 900, 'light');
    await A.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&ac=' + KID);
    await pencereAcik(A.page, KID);
    await kilitBende(A.page, KID);
    dogrula(!(await seritMetni(A.page)), 'A\'da kilit şeridi görünmemeli');
    dogrula(await A.page.$eval('#m-butonlar [data-islem="kt-sonraki"]', (b) => !b.disabled), 'A\'nın Onayla ve sonraki düğmesi açık olmalı');

    adim('B Bekleyen onaylar: rozet ve satır onayı 409');
    const B = await oturum(browser, 'mehmet', 1366, 900, 'light');
    await B.page.goto(PANEL + '/bekleyen');
    const satir = '.bo-satir[data-id="' + KID + '"]';
    await B.page.waitForSelector(satir);
    const rozet = await B.page.textContent(satir + ' .kilit-rozet');
    dogrula(rozet && rozet.indexOf('Ayşe Yılmaz inceliyor') >= 0, 'satırda kilit rozeti olmalı: ' + rozet);
    await B.page.click(satir + ' [data-bo-onayla]');
    await B.page.waitForFunction(() => /inceliyor; bitmesini bekleyin/.test((document.getElementById('toast') || {}).textContent || ''), null, { timeout: 10000 });
    dogrula(!(await B.page.$eval(satir, (li) => li.classList.contains('cikarildi'))), 'kilitli satır kalkmamalı');
    dogrula((await kayitJson(B.page, KID)).kt === 0, 'kayıt onaylanmamış olmalı (satır onayı)');
    await B.page.screenshot({ path: EKRAN + '/01-bekleyen-rozet-1366-acik.png', fullPage: false });

    adim('B aynı kaydı açar: şerit, kapalı düğmeler, O tuşu');
    await B.page.click(satir + ' .detay-dugme');
    await pencereAcik(B.page, KID);
    await B.page.waitForFunction((m) => { const s = document.getElementById('m-kilit'); return s && !s.classList.contains('gizli') && s.textContent.indexOf(m) >= 0; }, KILITLI, { timeout: 10000 });
    const serit = await seritMetni(B.page);
    dogrula(serit.indexOf('kilitli. Bitince düğmeler açılır.') >= 0, 'şerit metni: ' + serit);
    const dugmeler = await B.page.$$eval('#m-butonlar button', (l) => l.map((b) => ({ islem: b.getAttribute('data-islem') || b.id, kapali: b.disabled, gorunur: b.offsetParent !== null })));
    for (const d of dugmeler) {
      if (d.islem === 'm-talep-dugme') { dogrula(!d.kapali, '"Düzeltme talebi aç" açık kalmalı'); continue; }
      dogrula(d.kapali && d.gorunur, 'düğme kapalı ama görünür olmalı: ' + JSON.stringify(d));
    }
    dogrula(dugmeler.some((d) => d.islem === 'kt-sonraki') && dugmeler.some((d) => d.islem === 'duzenle') && dugmeler.some((d) => d.islem === 'sil'), 'Onayla / Düzenle / Sil düğmeleri görünmeli');
    dogrula(await B.page.$eval('#m-kilit-kaldir', (b) => b.classList.contains('gizli')), 'proje admininde "Kilidi kaldır" olmamalı');
    dogrula(await B.page.$eval('#m-yorum-form', (f) => !f.classList.contains('gizli')), 'yorum / soru alanı açık kalmalı');
    await B.page.focus('#modal-baslik');
    await B.page.keyboard.press('o');
    await bekle(700);
    dogrula((await kayitJson(B.page, KID)).kt === 0, 'O tuşu kaydı onaylamamalı');
    dogrula(/inceliyor/.test(await B.page.textContent('#toast')), 'O tuşu kilit ipucunu göstermeli');
    await B.page.keyboard.press('d');
    dogrula(await B.page.$eval('#m-duzenle', (f) => f.classList.contains('gizli')), 'D tuşu düzenleme formunu açmamalı');
    await B.page.screenshot({ path: EKRAN + '/02-pencere-kilitli-1366-acik.png', fullPage: false });
    dogrula((await yatayTasma(B.page)) <= 1, '1366 px yatay taşma olmamalı');

    adim('A kapatır → B\'nin yoklaması kilidi alır');
    const once = Date.now();
    await A.page.click('#modal .modal-kapat');
    await A.page.waitForSelector('#modal.gizli', { state: 'attached' });
    await B.page.waitForFunction(() => { const s = document.getElementById('m-kilit'); return s && s.classList.contains('serbest') && !s.classList.contains('gizli'); }, null, { timeout: 20000, polling: 250 });
    const sure = (Date.now() - once) / 1000;
    adim('kilit ' + sure.toFixed(1) + ' sn içinde B\'ye geçti');
    dogrula(sure <= 16, 'yoklama 10 sn civarında olmalı, süre ' + sure);
    dogrula((await seritMetni(B.page)).indexOf('Kilit kalktı, devam edebilirsiniz.') >= 0, '"Kilit kalktı" iletisi');
    await B.page.waitForFunction(() => { const b = document.querySelector('#m-butonlar [data-islem="kt"]'); return b && !b.disabled; }, null, { timeout: 10000 });
    await kilitBende(B.page, KID);
    await B.page.screenshot({ path: EKRAN + '/03-kilit-kalkti-1366-acik.png', fullPage: false });

    adim('B onaylar');
    await B.page.click('#m-butonlar [data-islem="kt"]');
    await kosulBekle(async () => (await kayitJson(B.page, KID)).kt === 1, 10000, 'B onayı kayda yazılmadı');
    dogrula(A.hatalar.length === 0 && B.hatalar.length === 0, 'sayfa hatası olmamalı: ' + JSON.stringify(A.hatalar.concat(B.hatalar)));
    await B.page.click('#modal .modal-kapat');
    await bekle(400);
    await A.context.close(); await B.context.close();

    /* ------------------------------------------------ diğer genişlik / tema ekran görüntüleri (kilitli pencere) */
    const diger = IDLER[0];
    for (const [g, h, tema, ad] of [[390, 844, 'light', '390-acik'], [1366, 900, 'dark', '1366-koyu'], [390, 844, 'dark', '390-koyu']]) {
      adim('ekran ' + ad);
      const a2 = await oturum(browser, 'ayse', 1366, 900, 'light');
      await a2.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&ac=' + diger);
      await pencereAcik(a2.page, diger); await kilitBende(a2.page, diger);
      const b2 = await oturum(browser, 'mehmet', g, h, tema);
      await b2.page.goto(PANEL + '/bekleyen');
      await b2.page.waitForSelector('.bo-satir[data-id="' + diger + '"] .kilit-rozet');
      dogrula((await yatayTasma(b2.page)) <= 1, ad + ': Bekleyen onaylar yatay taşma olmamalı');
      await b2.page.screenshot({ path: EKRAN + '/04-bekleyen-rozet-' + ad + '.png', fullPage: false });
      dogrula(await b2.page.$eval('.bo-satir[data-id="' + diger + '"] [data-bo-onayla]', (o) => o.classList.contains('kilitli') && /inceliyor/.test(o.title)), ad + ': kilitli satırın Onayla düğmesi soluk olmalı');
      /* Kayıtlar tablosu (telefonda kart düzeni): rozet hücreleri sıfıra ezmemeli, kilitli satır diğerlerinden çok uzun olmamalı */
      await b2.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi');
      await b2.page.waitForSelector('tr.kayit[data-id="' + diger + '"] .kilit-rozet');
      const olcu = await b2.page.evaluate((k) => Array.from(document.querySelectorAll('tr.kayit[data-id]')).map((tr) => ({
        id: tr.getAttribute('data-id'), h: Math.round(tr.getBoundingClientRect().height),
        hucre: Array.from(tr.children).filter((td) => getComputedStyle(td).display !== 'none' && td.textContent.trim()).map((td) => [td.className, Math.round(td.getBoundingClientRect().width)]),
      })), diger);
      const kilitliSatir = olcu.find((o) => o.id === String(diger)), digerleri = olcu.filter((o) => o.id !== String(diger));
      adim(ad + ' Kayıtlar satır ölçüleri: ' + JSON.stringify(olcu));
      dogrula(kilitliSatir && kilitliSatir.hucre.every((h) => h[1] >= 20), ad + ': kilitli satırda ezilmiş hücre var: ' + JSON.stringify(kilitliSatir));
      if (digerleri.length) dogrula(kilitliSatir.h <= Math.max.apply(null, digerleri.map((o) => o.h)) + 40, ad + ': kilitli satır çok uzun: ' + JSON.stringify(olcu));
      dogrula((await yatayTasma(b2.page)) <= 1, ad + ': Kayıtlar yatay taşma olmamalı');
      await b2.page.screenshot({ path: EKRAN + '/06-kayitlar-rozet-' + ad + '.png', fullPage: true });
      await b2.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&ac=' + diger);
      await pencereAcik(b2.page, diger);
      await b2.page.waitForFunction((m) => { const s = document.getElementById('m-kilit'); return s && !s.classList.contains('gizli') && s.textContent.indexOf(m) >= 0; }, KILITLI, { timeout: 10000 });
      dogrula((await yatayTasma(b2.page)) <= 1, ad + ': pencere yatay taşma olmamalı');
      await b2.page.screenshot({ path: EKRAN + '/05-pencere-kilitli-' + ad + '.png', fullPage: false });
      dogrula(a2.hatalar.length === 0 && b2.hatalar.length === 0, ad + ': sayfa hatası: ' + JSON.stringify(a2.hatalar.concat(b2.hatalar)));
      await a2.page.click('#modal .modal-kapat'); await bekle(300);
      await a2.context.close(); await b2.context.close();
    }
    /* ------------------------------------------------ ek adımlar: nabız, hareketsizlik, Onayla ve sonraki, Kilidi kaldır, toplu onay */
    const HIZLI = { KP_KILIT_NABIZ_MS: 1000, KP_KILIT_YOKLAMA_MS: 1500 };
    const B3 = await oturum(browser, 'mehmet', 1366, 900, 'light');
    await B3.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi');
    const sira = await B3.page.evaluate(() => Array.from(document.querySelectorAll('.kayit[data-id]')).map((e) => e.getAttribute('data-id')));
    dogrula(sira.length >= 3, 'en az üç bekleyen kayıt olmalı: ' + JSON.stringify(sira));
    const [X, Y, Z] = sira;

    adim('nabız kilidi canlı tutar');
    const A3 = await oturum(browser, 'ayse', 1366, 900, 'light', { pencere: HIZLI });
    await A3.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&ac=' + Y);
    await pencereAcik(A3.page, Y); await kilitBende(A3.page, Y);
    await A3.page.mouse.move(200, 200);
    await bekle(3500);
    const k1 = await kalanSn(B3.page, Y);
    dogrula(k1.var && !k1.bende && k1.kalan_sn >= k1.nabiz_sn - 2, 'nabız kilidi tazelemeli: ' + JSON.stringify(k1));

    adim('Onayla ve sonraki → kilitli sıradaki kayıt şeritle açılır');
    await B3.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&ac=' + X);
    await pencereAcik(B3.page, X); await kilitBende(B3.page, X);
    await B3.page.click('#m-butonlar [data-islem="kt-sonraki"]');
    await pencereAcik(B3.page, Y);
    await seritBekle(B3.page, KILITLI);
    dogrula(await B3.page.$eval('#m-butonlar [data-islem="kt-sonraki"]', (b) => b.disabled), 'kilitli sıradaki kayıtta Onayla ve sonraki kapalı olmalı');
    dogrula((await kayitJson(B3.page, X)).kt === 1 && (await kayitJson(B3.page, Y)).kt === 0, 'X onaylı, Y bekliyor olmalı');
    await B3.page.screenshot({ path: EKRAN + '/07-sonraki-kilitli-1366-acik.png', fullPage: false });
    await B3.page.click('#modal .modal-kapat'); await bekle(300);

    adim('süperadmin "Kilidi kaldır"');
    const S = await oturum(browser, 'testadmin', 1366, 900, 'light', { diyalogKabul: true });
    await S.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&ac=' + Y);
    await pencereAcik(S.page, Y); await seritBekle(S.page, KILITLI);
    dogrula(await S.page.$eval('#m-kilit-kaldir', (b) => !b.classList.contains('gizli')), 'süperadminde "Kilidi kaldır" görünmeli');
    await S.page.screenshot({ path: EKRAN + '/08-kilidi-kaldir-1366-acik.png', fullPage: false });
    await S.page.click('#m-kilit-kaldir');
    await kilitBende(S.page, Y);
    dogrula(S.diyaloglar.length === 1 && /Ayşe Yılmaz bu kaydı şu an inceliyor/.test(S.diyaloglar[0]), 'onay penceresi: ' + JSON.stringify(S.diyaloglar));
    await S.page.waitForFunction(() => { const s = document.getElementById('m-kilit'); return s && s.classList.contains('gizli') || (s && s.classList.contains('serbest')); }, null, { timeout: 10000 });
    await seritBekle(A3.page, 'Kilidiniz', 8000);
    dogrula(/tarafından kaldırıldı/.test(await seritMetni(A3.page)), 'A\'nın şeridi: ' + await seritMetni(A3.page));
    dogrula(await A3.page.$eval('#m-butonlar [data-islem="kt"]', (b) => b.disabled), 'kilidi kaldırılan kişinin düğmeleri kapanmalı');
    await A3.page.screenshot({ path: EKRAN + '/09-kilidiniz-kaldirildi-1366-acik.png', fullPage: false });
    await S.page.click('#modal .modal-kapat'); await bekle(300);
    dogrula(S.hatalar.length === 0, 'süperadmin sayfa hatası: ' + JSON.stringify(S.hatalar));
    await S.context.close();
    await kilitBende(A3.page, Y);  /* süperadmin kapatınca A'nın yoklaması kilidi geri alır */

    adim('Bekleyen onaylar toplu onay kilitli satırı atlar');
    await B3.page.goto(PANEL + '/bekleyen');
    await B3.page.waitForSelector('.bo-satir[data-id="' + Y + '"] .kilit-rozet');
    dogrula(await B3.page.$eval('.bo-satir[data-id="' + Y + '"] [data-bo-onayla]', (o) => o.classList.contains('kilitli')), 'kilitli satırın Onayla düğmesi soluk olmalı');
    await B3.page.click('[data-bo-toplu="proje"]');
    const cubuk = await B3.page.textContent('#bo-onay-metin');
    dogrula(/1 kayıt şu an başkası incelediği için atlanacak/.test(cubuk), 'onay çubuğu önceden uyarmalı: ' + cubuk);
    await B3.page.click('#bo-onay-evet');
    await B3.page.waitForFunction(() => /1 kayıt başkası incelediği için atlandı \(Ayşe Yılmaz\)/.test((document.getElementById('toast') || {}).textContent || ''), null, { timeout: 10000 });
    dogrula((await kayitJson(B3.page, Y)).kt === 0 && (await kayitJson(B3.page, Z)).kt === 1, 'toplu onay Z\'yi onaylamalı, Y\'yi atlamalı');
    await B3.page.screenshot({ path: EKRAN + '/10-toplu-atlandi-1366-acik.png', fullPage: false });

    adim('hareketsizlikte nabız kesilir, hareketle geri gelir');
    await A3.page.click('#modal .modal-kapat'); await bekle(300); await A3.context.close();
    const A4 = await oturum(browser, 'ayse', 1366, 900, 'light', { pencere: Object.assign({ KP_KILIT_DURGUN_MS: 2500 }, HIZLI) });
    await A4.page.goto(PANEL + '/kayitlar?durum=bekleyen&donem=hepsi&ac=' + Y);
    await pencereAcik(A4.page, Y); await kilitBende(A4.page, Y);
    await bekle(7000);
    const k2 = await kalanSn(B3.page, Y);
    dogrula(k2.var && k2.kalan_sn <= k2.nabiz_sn - 3, 'hareketsizken nabız kesilmeli: ' + JSON.stringify(k2));
    await A4.page.mouse.move(300, 300); await A4.page.mouse.move(320, 310);
    await bekle(2500);
    const k3 = await kalanSn(B3.page, Y);
    dogrula(k3.var && k3.kalan_sn >= k3.nabiz_sn - 2, 'hareketle nabız geri gelmeli: ' + JSON.stringify(k3));
    dogrula(A3.hatalar.length === 0 && A4.hatalar.length === 0 && B3.hatalar.length === 0, 'sayfa hatası: ' + JSON.stringify(A3.hatalar.concat(A4.hatalar, B3.hatalar)));
    await A4.page.click('#modal .modal-kapat'); await bekle(300);
    await A4.context.close(); await B3.context.close();
    process.stdout.write('EK ' + JSON.stringify({ X, Y, Z }) + '\n');
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stdout.write('HATA ' + (e && e.stack || e) + '\n'); process.exit(1); });
