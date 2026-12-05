/* 2.5.4 (K1): görselsiz SMS kanıtı için tarayıcı senaryosu. Kayıtlar sayfasındaki "Kanıt ekle" penceresinden yalnız Personel
   doldurularak kayıt eklenir; kayıt penceresi "Bu kayıtta görsel yok (panelden görselsiz eklendi)" yazar, Büyüt kapalıdır,
   'None' görünmez; "Düzenle" formunda görsel bağlantısı alanı çıkar ve bağlantı eklenince pencere bağlantıyı gösterir.
   tests/test_v254_k1_gorselsiz.py çalıştırır (Node + Playwright yoksa atlanır). Ortam: PANEL_URL, EKRAN_KLASOR. */
'use strict';
const { chromium } = require('playwright');
const path = require('path');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASOR || '';
const SIFRE = 'Test-Password-123!';
const GYAZO = 'https://gyazo.com/fedcba9876543210fedcba9876543210';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad, secici) {
  if (!EKRAN) return;
  const dosya = path.join(EKRAN, ad + '.png');
  if (secici) await page.locator(secici).first().screenshot({ path: dosya });
  else await page.screenshot({ path: dosya, fullPage: false });
  process.stdout.write('EKRAN ' + dosya + '\n');
}

(async () => {
  const browser = await chromium.launch();
  try {
    const context = await browser.newContext({ deviceScaleFactor: 1, locale: 'tr-TR', viewport: { width: 1280, height: 900 } });
    await context.addInitScript(() => { window.KP_YOKLAMA_MS = 600000; });
    const page = await context.newPage();
    const hatalar = [];
    page.on('pageerror', (e) => hatalar.push(String(e)));
    page.on('dialog', (d) => { hatalar.push('Beklenmeyen diyalog: ' + d.message()); return d.dismiss(); });
    await page.goto(PANEL + '/giris');
    await page.fill('#giris-kullanici', 'testadmin');
    await page.fill('#giris-sifre', SIFRE);
    await Promise.all([page.waitForURL(PANEL + '/'), page.click('button[type=submit]')]);

    adim('gorselsiz-ekle');
    await page.goto(PANEL + '/kayitlar?durum=hepsi');
    await page.click('#kanit-ekle-dugme');
    await page.waitForSelector('#ekle-modal:not(.gizli)');
    await page.waitForFunction(() => { const j = document.querySelector('#ekle-form [name=jeton]'); return j && /^[0-9a-f]{32}$/.test(j.value); });
    const etiket = await page.locator('label[for="ekle-link"]').textContent();
    dogrula(/isteğe bağlı/.test(etiket) && !/\*/.test(etiket), 'bağlantı etiketi: ' + etiket);
    if (!(await page.inputValue('#ekle-proje'))) await page.selectOption('#ekle-proje', 'OF');
    await page.fill('#ekle-personel', 'GORSELSIZ.TARAYICI');
    await ekran(page, 'k1-ekle-gorselsiz', '#ekle-modal .modal-icerik');
    await page.click('[data-ekle-gonder]');
    await page.waitForFunction(() => { const t = document.getElementById('toast'); return t && /Kayıt #\d+ eklendi/.test(t.textContent); });
    const kid = +((await page.locator('#toast').textContent()).match(/#(\d+)/)[1]);

    adim('pencere');
    await page.waitForSelector('#modal:not(.gizli)');
    await page.waitForFunction((id) => document.getElementById('modal-baslik').textContent.trim() === 'Kayıt #' + id, kid);
    await page.waitForSelector('#m-gorsel-yok:not(.gizli)');
    const yok = await page.locator('#m-gorsel-yok').textContent();
    dogrula(/Bu kayıtta görsel yok \(panelden görselsiz eklendi\)/.test(yok), 'yer tutucu: ' + yok);
    dogrula(/Düzenle/.test(yok), 'yer tutucu Düzenle ipucu vermiyor: ' + yok);
    // Görselsiz kayıtta Büyüt / Yeni sekmede aç / İndir çubuğu hiç görünmez (yüklenemeyen görsel izlenimi vermesin).
    dogrula(!(await page.locator('#m-gorsel-araclar').isVisible()), 'görselsiz kayıtta görsel araç çubuğu görünüyor');
    const bilgi = (await page.locator('#m-alanlar').textContent()) + (await page.locator('#m-link').textContent());
    dogrula(bilgi.indexOf('None') < 0 && bilgi.indexOf('null') < 0 && bilgi.indexOf('undefined') < 0, 'bilgi: ' + bilgi);
    dogrula(await page.locator('#m-alanlar a, #m-link a').count() === 0, 'görselsiz kayıtta bağlantı var');
    await ekran(page, 'k1-pencere-gorselsiz', '#modal .modal-icerik');

    adim('duzenle-gorsel-ekle');
    await page.click('#m-butonlar [data-islem="duzenle"]');
    await page.waitForSelector('#m-duzenle:not(.gizli)');
    dogrula(await page.locator('#m-duzenle-link-alan').isVisible(), 'Düzenle formunda görsel alanı yok');
    await page.fill('#m-duzenle-link', 'http://gyazo.com/x');
    await page.click('#m-duzenle button[type=submit]');
    await page.waitForFunction(() => /https:\/\//.test(document.getElementById('m-duzenle-hata').textContent));
    await page.fill('#m-duzenle-link', GYAZO);
    await page.click('#m-duzenle button[type=submit]');
    await page.waitForFunction((u) => document.getElementById('m-link').textContent.indexOf(u) >= 0, GYAZO);
    dogrula(await page.locator('#m-link a[href="' + GYAZO + '"]').count() === 1, 'eklenen bağlantı pencerede yok');
    await page.click('#m-butonlar [data-islem="duzenle"]');
    await page.waitForSelector('#m-duzenle:not(.gizli)');
    dogrula(!(await page.locator('#m-duzenle-link-alan').isVisible()), 'görselli kayıtta görsel alanı görünüyor');
    await page.click('#m-duzenle-iptal');
    // 2.6.0-S1 (S1-12): görsel yüklenirse araç çubuğu geri gelir; yüklenemezse (testte ağ yok) çubuk yerine "Linki yeni sekmede aç" yer tutucusu.
    await page.waitForFunction(() => { const a = document.getElementById('m-gorsel-araclar'), y = document.getElementById('m-gorsel-yok'); return !a.classList.contains('gizli') || !y.classList.contains('gizli'); });
    dogrula(await page.locator('#m-gorsel-araclar').isVisible() || /Linki yeni sekmede aç/.test(await page.textContent('#m-gorsel-yok')), 'görsel eklenince araç çubuğu ya da bağlantılı yer tutucu gelmedi');
    await ekran(page, 'k1-pencere-gorsel-eklendi', '#modal .modal-icerik');

    adim('lider-talep-ipucu');
    // Düzenle yetkisi olmayan takım lideri (OF:oku,kt): yer tutucu düzeltme talebi yolunu gösterir.
    const lider = await browser.newContext({ deviceScaleFactor: 1, locale: 'tr-TR', viewport: { width: 1280, height: 900 } });
    await lider.addInitScript(() => { window.KP_YOKLAMA_MS = 600000; });
    const lp = await lider.newPage();
    lp.on('pageerror', (e) => hatalar.push(String(e)));
    await lp.goto(PANEL + '/giris');
    await lp.fill('#giris-kullanici', 'lider');
    await lp.fill('#giris-sifre', SIFRE);
    await Promise.all([lp.waitForURL(PANEL + '/'), lp.click('button[type=submit]')]);
    const lkid = +process.env.LIDER_KAYIT;
    await lp.goto(PANEL + '/kayitlar?durum=hepsi');
    await lp.click('button.detay-dugme[data-kayit-id="' + lkid + '"]');
    await lp.waitForSelector('#modal:not(.gizli)');
    await lp.waitForFunction((id) => document.getElementById('modal-baslik').textContent.trim() === 'Kayıt #' + id, lkid);
    await lp.waitForSelector('#m-gorsel-yok:not(.gizli)');
    const lyok = await lp.locator('#m-gorsel-yok').textContent();
    dogrula(/Düzeltme talebi aç/.test(lyok) && /Görseli değiştir \/ ekle/.test(lyok) && !/Düzenle”ye/.test(lyok), 'lider yer tutucusu: ' + lyok);
    await ekran(lp, 'k1-pencere-gorselsiz-lider', '#modal .modal-icerik');
    await lider.close();
    dogrula(hatalar.length === 0, 'sayfa hataları: ' + hatalar.join(' | '));
    process.stdout.write('KAYIT ' + kid + '\n');
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
