/* 2.5.1 (Takım I): Kullanıcılar sayfası için tarayıcı senaryosu (tests/test_v251_i.py çalıştırır; Node + Playwright yoksa atlanır).
   1366 px açık tema ve 390 px koyu tema (ayrıca her genişlikte diğer temanın ekran görüntüsü): süperadmin ('testadmin')
   "Yeni kullanıcı" sayfasını açar, Proje admini seviyesiyle bir proje kullanıcısı açar, başarı kartını (kullanıcı adı, geçici
   şifre, "İlk girişte şifresini değiştirir ve Google Authenticator kurar.") görür; ikinci bir tarayıcı bağlamında yeni
   kullanıcı geçici şifreyle girer, şifresini değiştirir ve yalnız 2FA kurulum sayfasına düşer. 390 px'te süperadmin, 2FA'sı
   kurulu 'okur' hesabının 2FA'sını yazılı onayla sıfırlar (yanlış onay tarayıcıda durdurulur). Klavyeyle Düzenle paneli açılır.
   Yatay taşma, konsol ve sayfa hatası olmamalı. Ortam: PANEL_URL, EKRAN_KLASORU (ekran görüntüleri). */
'use strict';
const path = require('path');
const { chromium } = require('playwright');

const PANEL = process.env.PANEL_URL;
const EKRAN = process.env.EKRAN_KLASORU || '.';
const SIFRE = 'Test-Password-123!';

function adim(m) { process.stdout.write('ADIM ' + m + '\n'); }
function dogrula(kosul, mesaj) { if (!kosul) throw new Error('DOĞRULAMA: ' + mesaj); }
async function ekran(page, ad, tam = true) { await page.screenshot({ path: path.join(EKRAN, ad + '.png'), fullPage: tam }); }

const hatalar = [];
function izle(page) {
  page.on('pageerror', (e) => hatalar.push(String(e)));
  page.on('console', (m) => { if (m.type() === 'error') hatalar.push('konsol: ' + m.text() + ' @ ' + page.url()); });
  page.on('dialog', (d) => d.accept());
}

function window_yuksekligi(genislik) { return genislik < 700 ? 844 : 900; }

async function tasmaYok(page, mesaj) {
  const g = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
  dogrula(g[0] <= g[1] + 1, mesaj + ' (scrollWidth ' + g[0] + ' > ' + g[1] + ')');
}

async function baglam(browser, genislik, tema) {
  const telefon = genislik < 700;
  const ctx = await browser.newContext({ viewport: { width: genislik, height: telefon ? 844 : 900 }, locale: 'tr-TR' });
  await ctx.addInitScript((t) => { try { localStorage.setItem('kanit-panel-tema', t); } catch (_) {} }, tema);
  return ctx;
}

async function giris(page, ad, sifre) {
  await page.goto(PANEL + '/giris');
  await page.fill('input[name="kullanici"]', ad);
  await page.fill('input[name="sifre"]', sifre);
  await Promise.all([page.waitForNavigation(), page.click('button[type="submit"]')]);
}

async function senaryo(browser, genislik, tema) {
  const telefon = genislik < 700;
  const etiket = genislik + '-' + tema;
  const ad = 'yeni.admin' + genislik;
  const ctx = await baglam(browser, genislik, tema);
  const page = await ctx.newPage();
  izle(page);
  try {
    adim(etiket + ': süperadmin girişi, Kullanıcılar listesi');
    await giris(page, 'testadmin', SIFRE);
    await page.goto(PANEL + '/yonetim/kullanicilar');
    dogrula((await page.getAttribute('html', 'data-theme')) === tema, 'tema ' + tema);
    dogrula((await page.textContent('h1')).trim() === 'Kullanıcılar', 'başlık');
    dogrula(await page.isVisible('a.btn.birincil[href="/yonetim/kullanicilar/yeni"]'), 'Yeni kullanıcı düğmesi');
    dogrula(await page.isHidden('#duzenle-okur'), 'Düzenle paneli varsayılan gizli');
    dogrula(!(await page.$('form[data-yeni-form]')), 'listede form yok');
    if (telefon) {
      dogrula(!(await page.isVisible('.kullanici-listesi thead')), 'telefonda tablo başlığı gizli (kart görünümü)');
      dogrula(await page.isVisible('#kullanici-okur td.iki-adim-hucre'), 'telefonda 2FA hücresi görünür');
      dogrula(await page.isVisible('#kullanici-okur td.islem-hucre button[data-ac]'), 'telefonda Düzenle düğmesi görünür');
    }
    await tasmaYok(page, etiket + ' liste');
    await ekran(page, etiket + '-01-liste');

    adim(etiket + ': klavyeyle Düzenle paneli');
    await page.focus('#kullanici-okur td.islem-hucre button[data-ac]');
    await page.keyboard.press('Enter');
    await page.waitForSelector('#duzenle-okur:not([hidden])');
    dogrula((await page.getAttribute('#kullanici-okur td.islem-hucre button[data-ac]', 'aria-expanded')) === 'true', 'aria-expanded=true');
    dogrula(await page.evaluate(() => document.activeElement && document.activeElement.closest('#duzenle-okur') !== null), 'odak panelin içinde');
    dogrula((await page.evaluate(() => document.activeElement && document.activeElement.name)) === 'gorunen_ad', 'açılınca odak ilk alanda (Görünen ad), Kapat düğmesinde değil');
    dogrula(await page.isVisible('#duzenle-okur [data-iki-adim-sifirla]'), 'süperadmin için 2FA sıfırlama formu (2.5.1)');
    dogrula((await page.$eval('#duzenle-okur select[name="seviye_OF"]', (e) => e.value)) === 'goruntuleyici', 'okur: OF Görüntüleyici');
    await tasmaYok(page, etiket + ' Düzenle paneli');
    await page.$eval('#duzenle-okur', (e) => e.scrollIntoView());
    await ekran(page, etiket + '-02-duzenle-paneli', false);
    const odakDuzenleDugmesinde = () => page.evaluate(() => { const a = document.activeElement; return !!a && a.matches('#kullanici-okur td.islem-hucre button[data-ac]'); });
    await page.focus('#duzenle-okur .panel-baslik button[data-ac]');
    await page.keyboard.press('Enter');
    dogrula(await page.isHidden('#duzenle-okur'), 'Kapat paneli gizler');
    dogrula(await odakDuzenleDugmesinde(), 'Kapat sonrası odak satırın Düzenle düğmesine döndü (body\'ye düşmedi)');
    await page.keyboard.press('Enter');
    await page.waitForSelector('#duzenle-okur:not([hidden])');
    await page.click('#duzenle-okur form[data-kullanici-form] button[data-ac]');
    dogrula(await page.isHidden('#duzenle-okur') && await odakDuzenleDugmesinde(), 'Vazgeç sonrası odak Düzenle düğmesinde');
    await page.keyboard.press('Enter');
    await page.waitForSelector('#duzenle-okur:not([hidden])');
    await page.keyboard.press('Escape');
    dogrula(await page.isHidden('#duzenle-okur') && await odakDuzenleDugmesinde(), 'Escape paneli kapatır, odak Düzenle düğmesinde');
    dogrula((await page.getAttribute('#kullanici-okur td.islem-hucre button[data-ac]', 'aria-expanded')) === 'false', 'Escape sonrası aria-expanded=false');

    adim(etiket + ': Yeni kullanıcı sayfası, Proje admini seviyesi');
    await Promise.all([page.waitForNavigation(), page.click('a.btn.birincil[href="/yonetim/kullanicilar/yeni"]')]);
    const form = 'form[data-yeni-form]';
    const uretilen = await page.inputValue(form + ' input[name="sifre"]');
    dogrula(uretilen.length >= 14 && await page.$eval(form + ' input[name="sifre"]', (e) => e.readOnly), 'güçlü geçici şifre hazır ve salt okunur');
    dogrula(await page.isChecked(form + ' input[name="iki_adim_zorunlu"]'), '2FA kutusu işaretli');
    dogrula(await page.isChecked(form + ' input[name="rol"][value="admin"]'), 'rol: Proje kullanıcısı seçili');
    dogrula(await page.isDisabled(form + ' input[name="rol"][value="superadmin"]'), 'süperadmin seçeneği kapalı (yalnız sahip)');
    dogrula(!(await page.$(form + ' input[name="rol"][value="sahip"]')), 'sahip seçeneği yok');
    // Kendim yazayım → geri al
    await page.click(form + ' [data-kendim]');
    dogrula((await page.inputValue(form + ' input[name="sifre"]')) === '' && (await page.inputValue(form + ' [data-sifre-kaynak]')) === 'elle', 'Kendim yazayım: alan boş ve yazılabilir');
    await page.click(form + ' [data-kendim]');
    dogrula((await page.inputValue(form + ' input[name="sifre"]')) === uretilen, 'Üretilen şifreye dönüldü');
    await page.fill(form + ' input[name="ad"]', ad);
    await page.fill(form + ' input[name="gorunen_ad"]', 'Yeni Admin ' + genislik);
    // Seviye seçmek projeyi de işaretler ve ayrıntılı kutuları eşler
    await page.selectOption(form + ' select[name="seviye_OF"]', 'proje_admini');
    dogrula(await page.isChecked(form + ' input[name="projeler"][value="OF"]'), 'seviye seçince proje işaretlendi');
    const kutular = await page.$$eval(form + ' input[name="eylemler_OF"]', (l) => l.filter((x) => x.checked).map((x) => x.value).sort().join(','));
    dogrula(kutular === 'duzenle,kt,sil', 'Proje admini → ayrıntılı kutular eşlendi: ' + kutular);
    // Ayrıntılı kutuyu değiştirince seviye Özel olur, geri alınca yine Proje admini
    await page.click(form + ' [data-proje-satiri="OF"] summary');
    await page.uncheck(form + ' input[name="eylemler_OF"][value="sil"]');
    dogrula((await page.$eval(form + ' select[name="seviye_OF"]', (e) => e.value)) === 'ozel', 'kutu değişince Özel');
    await page.check(form + ' input[name="eylemler_OF"][value="sil"]');
    dogrula((await page.$eval(form + ' select[name="seviye_OF"]', (e) => e.value)) === 'proje_admini', 'kutular yine Proje admini');
    await page.check(form + ' input[name="rol"][value="admin"]');
    dogrula(await page.isVisible(form + ' [data-proje-alani]'), 'proje tablosu görünür');
    await tasmaYok(page, etiket + ' Yeni kullanıcı');
    await ekran(page, etiket + '-03-yeni-kullanici');
    // Kopyala düğmesi (pano izni yoksa da hata vermez)
    await page.click(form + ' [data-kopyala-alan]');
    await Promise.all([page.waitForNavigation(), page.click(form + ' button.birincil')]);

    adim(etiket + ': başarı kartı');
    dogrula(page.url().includes('/yonetim/kullanicilar'), 'listeye dönüldü');
    dogrula(await page.isVisible('#gecici-sifre[data-yeni-hesap]'), 'başarı kartı');
    const kart = await page.textContent('#gecici-sifre');
    dogrula(kart.includes(ad) && kart.includes('İlk girişte şifresini değiştirir ve Google Authenticator kurar.'), 'kartta ad ve cümle');
    const sifre = (await page.textContent('#gecici-sifre-deger')).trim();
    dogrula(sifre === uretilen, 'kartta formdaki geçici şifre');
    // Kartın başlığı ve "Şifreyi kopyala" yapışkan üst çubuğun altında kalmamalı (elementFromPoint üst çubuğu döndürmemeli).
    const gorunur = await page.evaluate(() => {
      const ust = document.querySelector('header'); const ustAlt = ust ? ust.getBoundingClientRect().bottom : 0;
      return ['#gecici-sifre-baslik', '#gecici-sifre [data-kopyala]'].map((sec) => {
        const el = document.querySelector(sec); const r = el.getBoundingClientRect();
        const x = Math.min(window.innerWidth - 1, Math.max(0, r.left + Math.min(r.width / 2, 20))); const y = r.top + r.height / 2;
        const bulunan = document.elementFromPoint(x, y);
        return { sec, ustAlt, ust: r.top, alt: r.bottom, ici: !!bulunan && el.contains(bulunan), basliktaMi: !!bulunan && !!bulunan.closest('header') };
      });
    });
    gorunur.forEach((g) => dogrula(g.ici && !g.basliktaMi && g.ust >= g.ustAlt - 1 && g.alt <= window_yuksekligi(genislik), 'üst çubuğun altında kalmıyor: ' + JSON.stringify(g)));
    dogrula(await page.evaluate(() => document.activeElement && document.activeElement.id === 'gecici-sifre'), 'odak başarı kartında');
    await ekran(page, etiket + '-04b-basari-karti-ilk-ekran', false);
    const satir = '#kullanici-' + ad.replace('.', '\\.');
    dogrula((await page.textContent(satir + ' td[data-etiket="Rol"]')).includes('Proje admini'), 'Rol: Proje admini');
    // 2.5.7 (O): Projeler hücresi seviyeye göre gruplu: "Proje admini" grubu ve içinde OF kod çipi
    dogrula(await page.evaluate((s) => [...document.querySelectorAll(s + ' td[data-etiket="Projeler"] .yetki-grup')]
      .some((g) => g.querySelector('.yetki-grup-ad').textContent.trim() === 'Proje admini' && [...g.querySelectorAll('.proje-cip')].some((c) => c.textContent.trim() === 'OF')), satir),
      'Projeler: "Proje admini" grubunda OF çipi');
    dogrula((await page.textContent(satir + ' td.iki-adim-hucre')).includes('Henüz kurmadı — ilk girişte kuracak'), '2FA: henüz kurmadı');
    await tasmaYok(page, etiket + ' başarı kartı');
    await ekran(page, etiket + '-04-basari-karti');

    adim(etiket + ': yeni kullanıcı ikinci bağlamda girer → şifre değiştirir → 2FA kurulum sayfası');
    const ctx2 = await baglam(browser, genislik, tema);
    const yp = await ctx2.newPage();
    izle(yp);
    await giris(yp, ad, sifre);
    if (!yp.url().endsWith('/sifre')) await yp.goto(PANEL + '/');
    dogrula(yp.url().endsWith('/sifre'), 'ilk girişte şifre değiştirme: ' + yp.url());
    await yp.fill('#sifre-eski', sifre);
    await yp.fill('#sifre-yeni', 'Kendi-Sifrem-' + genislik + '-Zx!');
    await yp.fill('#sifre-yeni2', 'Kendi-Sifrem-' + genislik + '-Zx!');
    await Promise.all([yp.waitForNavigation(), yp.click('form:has(#sifre-yeni) button[type="submit"]')]);
    await yp.goto(PANEL + '/kayitlar');
    dogrula(yp.url().endsWith('/profil/iki-adim'), 'yalnız kurulum sayfası: ' + yp.url());
    dogrula(await yp.isVisible('#iki-adim-zorunlu') && !(await yp.$('#ana-menu')), 'zorunlu açıklaması, menü yok');
    await tasmaYok(yp, etiket + ' kurulum sayfası');
    await ekran(yp, etiket + '-05-yeni-kullanici-2fa-kurulum');
    await ctx2.close();

    if (telefon) {
      adim(etiket + ': süperadmin okur hesabının 2FA\'sını yazılı onayla sıfırlar');
      await page.goto(PANEL + '/yonetim/kullanicilar');
      await page.click('#kullanici-okur td.islem-hucre button[data-ac]');
      const f = '#duzenle-okur form[data-iki-adim-sifirla]';
      await page.fill(f + ' input[name="onay"]', 'yanlis');
      await page.click(f + ' button');
      await page.waitForTimeout(300);
      dogrula(page.url().endsWith('/yonetim/kullanicilar') && await page.isVisible(f), 'yanlış onayla gönderilmedi');
      await page.fill(f + ' input[name="onay"]', 'okur');
      await page.$eval(f, (e) => e.scrollIntoView({ block: 'center' }));
      await tasmaYok(page, etiket + ' sıfırlama formu');
      await ekran(page, etiket + '-06-2fa-sifirla-onay', false);
      await Promise.all([page.waitForNavigation(), page.click(f + ' button')]);
      dogrula((await page.textContent('.bilgi-serit')).includes('sıfırlandı'), 'sıfırlandı mesajı');
      dogrula((await page.getAttribute('#kullanici-okur td.iki-adim-hucre', 'data-iki-adim')) !== 'acik', 'okur artık 2FA kurulu değil');
      await ekran(page, etiket + '-07-2fa-sifirlandi');
    }

    adim(etiket + ': diğer tema ekran görüntüleri');
    const diger = tema === 'dark' ? 'light' : 'dark';
    const ctx3 = await baglam(browser, genislik, diger);
    const dp = await ctx3.newPage();
    izle(dp);
    await giris(dp, 'testadmin', SIFRE);
    await dp.goto(PANEL + '/yonetim/kullanicilar/yeni');
    dogrula((await dp.getAttribute('html', 'data-theme')) === diger, 'tema ' + diger);
    await dp.selectOption('form[data-yeni-form] select[name="seviye_OF"]', 'ozel');
    await tasmaYok(dp, genislik + '-' + diger + ' Yeni kullanıcı');
    await ekran(dp, genislik + '-' + diger + '-03-yeni-kullanici-ozel');
    await dp.goto(PANEL + '/yonetim/kullanicilar');
    await dp.click('#kullanici-okur td.islem-hucre button[data-ac]');
    await tasmaYok(dp, genislik + '-' + diger + ' liste');
    await ekran(dp, genislik + '-' + diger + '-01-liste-duzenle');
    await ctx3.close();
  } catch (e) {
    try { await ekran(page, etiket + '-hata'); } catch (_) {}
    throw new Error(etiket + ': ' + (e && e.message) + ' @ ' + page.url());
  } finally {
    await ctx.close();
  }
}

(async () => {
  const browser = await chromium.launch();
  try {
    await senaryo(browser, 1366, 'light');
    await senaryo(browser, 390, 'dark');
    dogrula(hatalar.length === 0, 'sayfa ya da konsol hatası yok: ' + hatalar.join(' | '));
    process.stdout.write('TAMAM\n');
  } catch (e) {
    process.stdout.write('HATA ' + (e && e.stack || e) + '\n');
    process.exitCode = 1;
  } finally {
    await browser.close();
  }
})();
