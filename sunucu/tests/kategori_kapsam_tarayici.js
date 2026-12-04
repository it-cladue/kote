/* 2.5.6 (M): Kullanıcılar → Düzenle paneli "Kategoriler: Tümü / Seçili" denetimi için tarayıcı senaryosu
   (tests/test_v256_kategori_kapsam.py çalıştırır; Node + Playwright yoksa atlanır).
   1366 px açık tema: süperadmin ('testadmin') 'pp1' hesabının Düzenle panelini açar; OF satırında "Seçili" seçilince kategori
   kutuları açılır, "Tümü" seçilince kapanır. Hiç kutu seçmeden kaydetmek tarayıcıda durdurulur (en az bir kategori). DDS ve
   Manuel kayıt seçilip kaydedilir; listede OF çipinde "2 kategori" görünür. İşaretsiz projede "Kategoriler" satırı gizlidir;
   proje işaretlenince görünür, işaret kalkınca yeniden gizlenir. 390 px koyu temada (data-theme=dark) panel yatay taşmadan açılır.
   Konsol ve sayfa hatası olmamalı. Ortam: PANEL_URL, EKRAN_KLASORU (ekran görüntüleri). */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: true }); }

const hatalar = [];
function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
}

async function giris(page) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', 'testadmin');
  await page.fill('input[name="sifre"]', SIFRE);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
}

async function tasmaYok(page, mesaj) {
  const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  dogrula(g[0] <= g[1] + 1, mesaj + ' (scrollWidth ' + g[0] + ' > ' + g[1] + ')');
}

(async () => {
  const browser = await chromium.launch();
  try {
    const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, locale: 'tr-TR' });
    await ctx.addInitScript(() => { try { localStorage.setItem('kanit-panel-tema', 'light'); } catch (_) {} });
    const page = await ctx.newPage(); izle(page);
    adim('giriş');
    await giris(page);
    await page.goto(PANEL + '/yonetim/kullanicilar');
    adim('Düzenle panelini aç');
    await page.click('[data-ac="duzenle-pp1"]');
    const panel = page.locator('#duzenle-pp1');
    await panel.waitFor({ state: 'visible' });
    const satir = panel.locator('[data-proje-satiri="OF"]');
    const liste = satir.locator('[data-kategori-listesi]');
    dogrula(await liste.isHidden(), 'Tümü seçiliyken kategori kutuları gizli olmalı');
    adim('işaretsiz projede Kategoriler satırı gizli');
    const bosKod = await panel.locator('[data-proje-satiri]:not(.secili)').first().getAttribute('data-proje-satiri');
    const bos = panel.locator('[data-proje-satiri="' + bosKod + '"]');  // sabit satır (işaretlenince :not(.secili) başka satıra kayar)
    dogrula(bosKod && bosKod !== 'OF', 'İşaretsiz bir proje satırı olmalı');
    dogrula(await bos.locator('[data-kategori-hucre]').isHidden(), bosKod + ': işaretsiz projede Kategoriler satırı gizli olmalı');
    await bos.locator('[data-proje-kutu]').check();
    dogrula(await bos.locator('[data-kategori-hucre]').isVisible(), bosKod + ': proje işaretlenince Kategoriler satırı görünmeli');
    await bos.locator('input[name="kapsam_' + bosKod + '"][value="secili"]').check();
    await bos.locator('[data-proje-kutu]').uncheck();
    dogrula(await bos.locator('[data-kategori-hucre]').isHidden(), bosKod + ': işaret kalkınca Kategoriler satırı (açık liste dahil) gizlenmeli');
    await bos.locator('input[name="kapsam_' + bosKod + '"][value="tumu"]').evaluate((e) => { e.checked = true; e.dispatchEvent(new Event('change', { bubbles: true })); });
    dogrula(!(await bos.locator('[data-proje-kutu]').isChecked()), bosKod + ': gizli satır projeyi işaretlememeli');
    await satir.locator('input[name="kapsam_OF"][value="secili"]').check();
    dogrula(await liste.isVisible(), 'Seçili ile kategori kutuları açılmalı');
    await ekran(page, 'kategori-kapsam-1366-acik');
    adim('kutu seçmeden kaydetme durdurulur');
    const once = page.url();
    await panel.locator('form[data-kullanici-form] .form-eylemler button.birincil').first().click();
    await page.waitForTimeout(400);
    dogrula(page.url() === once && await liste.isVisible(), 'Hiç kategori seçilmeden form gönderilmemeli');
    const gecersiz = await satir.locator('input[name="kategori_OF"]').first().evaluate((e) => !e.validity.valid);
    dogrula(gecersiz, 'İlk kategori kutusu geçersiz işaretlenmeli');
    adim('Tümü → kutular kapanır, Seçili → yeniden açılır');
    await satir.locator('input[name="kapsam_OF"][value="tumu"]').check();
    dogrula(await liste.isHidden(), 'Tümü ile kutular gizlenmeli');
    await satir.locator('input[name="kapsam_OF"][value="secili"]').check();
    adim('DDS ve Manuel kayıt seçip kaydet');
    await satir.locator('input[name="kategori_OF"][value="dds"]').check();
    await satir.locator('input[name="kategori_OF"][value="__manuel__"]').check();
    await Promise.all([page.waitForNavigation(), panel.locator('form[data-kullanici-form] .form-eylemler button.birincil').first().click()]);
    const satirMetni = await page.locator('#kullanici-pp1').innerText();
    // 2.5.7 (O): liste gruplu — "Görüntüleyici" grubunda "OF ·2" kod çipi (başlıkta kategori adları)
    dogrula(/Görüntüleyici\s+OF\s*·2\b/.test(satirMetni), 'Liste çipinde kapsam görünmeli: ' + satirMetni);
    const kapsamCipi = await page.locator('#kullanici-pp1 [data-kategori-kapsami="2"]').getAttribute('title');
    dogrula(/yalnız 2 kategori: .*DDS/.test(kapsamCipi || ''), 'Kapsam çipinin başlığında kategoriler: ' + kapsamCipi);
    await ekran(page, 'kategori-kapsam-1366-kaydedildi');
    await ctx.close();

    adim('390 px koyu tema');
    const ctx2 = await browser.newContext({ viewport: { width: 390, height: 844 }, locale: 'tr-TR', colorScheme: 'dark' });
    await ctx2.addInitScript(() => { try { localStorage.setItem('kanit-panel-tema', 'dark'); } catch (_) {} });
    const p2 = await ctx2.newPage(); izle(p2);
    await giris(p2);
    await p2.goto(PANEL + '/yonetim/kullanicilar');
    dogrula(await p2.evaluate(() => document.documentElement.dataset.theme) === 'dark', '390 px adımı koyu temada olmalı');
    await p2.click('[data-ac="duzenle-pp1"]');
    const s2 = p2.locator('#duzenle-pp1 [data-proje-satiri="OF"]');
    dogrula(await s2.locator('[data-kategori-listesi]').isVisible(), 'Kayıtlı Seçili kapsam açık gelmeli');
    dogrula(await s2.locator('input[name="kategori_OF"][value="dds"]').isChecked(), 'DDS işaretli gelmeli');
    await tasmaYok(p2, '390 px Düzenle paneli');
    await ekran(p2, 'kategori-kapsam-390-koyu');
    await ctx2.close();
    dogrula(!hatalar.length, 'Konsol/sayfa hatası: ' + hatalar.join(' | '));
    process.stdout.write('TAMAM\n');
  } finally {
    await browser.close();
  }
})().catch((e) => { process.stderr.write(String(e && e.stack || e) + '\n'); process.exit(1); });
