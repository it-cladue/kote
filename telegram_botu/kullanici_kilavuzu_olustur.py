# -*- coding: utf-8 -*-
"""Panel KULLANICILARI icin kisa kullanim kilavuzu uretir (kurulum/sunucu/guvenlik ayarlari yok).

PANEL_KILAVUZU.md icindeki gunluk kullanim bolumlerini alir, basina giris adimlarini ekler ve
kilavuz_pdf_olustur.build() ile Panel_Kullanici_Kilavuzu.pdf yazar.
"""
import os
import re
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, BASE)
from kilavuz_pdf_olustur import build, IMAGES  # noqa: E402

# Yeniden adlandirilan ust basliklar icin gorseller
IMAGES.update({
    "## 1. Panele giriş": ("01_login.jpg", "Panel giriş ekranı"),
    "## 2. Panel sayfaları": ("02_dashboard.jpg", "Özet sayfası"),
    "## 6. Kampanyalar, hatırlatma, sabitleme ve geçmiş": ("p_medya.jpg", "Medya Kütüphanesi"),
    "## 7. Deneme Ekranı (gerçek kullanıcı gözüyle test)": ("18_deneme.jpg", "Deneme Ekranı — kullanıcının telefonu, tıklanabilir menüler"),
    "## 8. Sık karşılaşılan durumlar": ("13_icerik.jpg", "Kampanya / Duyuru / SSS listesi"),
})

GIRIS = """# Telegram Kampanya Botu — Panel Kullanım Kılavuzu

Bu kılavuz web yönetim panelini **günlük kullanan** kişiler içindir: giriş yapma, bildirim gönderme, açılış ekranı, telefon menüsü, kampanyalar ve deneme ekranı. Kurulum ve sunucu ayarları yöneticinin işidir ve burada anlatılmaz.

## 1. Panele giriş

1. Yöneticinin verdiği adresi tarayıcıda açın (örn. `https://SUNUCU:8088/`). Tarayıcı "bağlantı güvenli değil" uyarısı verirse bu sunucunun kendi sertifikasındandır; **Gelişmiş → yine de devam** deyin.
2. Kullanıcı adı ve parolanızı yazın. İlk girişte parola değiştirmeniz istenebilir.
3. **Google Authenticator kurulumu (ilk giriş):** ekranda bir QR kod çıkar. Telefonunuza *Google Authenticator* (ya da Microsoft Authenticator / Authy) uygulamasını kurun, uygulamada **+ → QR kodu tara** ile okutun, uygulamadaki 6 haneli kodu panele yazın. Bundan sonra her girişte **parola + 6 haneli kod** istenir.
4. Kod kabul edilmiyorsa telefonun saati otomatik ayarlı olmalı; kod 30 saniyede bir değişir, aynı kod iki kez kullanılamaz. 5 hatalı kodda giriş baştan başlar. Telefonunuzu değiştirdiyseniz yöneticiden **"2FA sıfırla"** isteyin.
5. Birkaç yanlış parolada hesap 15 dakika kilitlenir; bekleyin.
6. İşiniz bitince sağ üstten **Çıkış** yapın. Oturum belli bir süre hareketsiz kalınca kendiliğinden kapanır.

**Parolanızı değiştirmek:** Güvenlik → "Parolamı değiştir". **Google Authenticator'ı kendiniz kurmak/kaldırmak:** Güvenlik → Google Authenticator kartı (kaldırmak için parolanız sorulur; yönetici herkese zorunlu kıldıysa kaldıramazsınız).

### Yetkiniz ne yapmanıza izin verir?

| Rol | Yapabildikleri |
|---|---|
| **Yönetici** | Her şey: panel kullanıcıları, entegrasyonlar, tüm işlemler |
| **Editör** | Bildirim gönderme, açılış ekranı, telefon menüsü, linkler & metinler, medya, kampanya / duyuru / SSS |
| **Destek** | Kullanıcılar (ban, segment), Site ID kayıtları ve dışa aktarma, şikayetler, ekran görüntüleri |
| **İzleyici** | Yalnızca görüntüleme |

Yetkiniz dışındaki sayfalar menüde görünmez; görünen bir sayfada düğme yoksa yetkiniz yalnızca okumadır.

"""

# Ana kilavuzdan alinacak bolumler (baslik -> yeni baslik). Sira korunur.
ALINACAK = [
    ("## 3. Panel sayfaları", "## 2. Panel sayfaları"),
    ("## 4. Bildirim (toplu mesaj) paylaşım sistemi", "## 3. Bildirim (toplu mesaj) gönderme"),
    ("## 5. Açılış ekranını değiştirme", "## 4. Açılış ekranını değiştirme"),
    ("## 6. Telefon menüsünü A'dan Z'ye düzenleme", "## 5. Telefon menüsünü düzenleme"),
    ("## 7. Diğer günlük işler", "## 6. Kampanyalar, hatırlatma, sabitleme ve geçmiş"),
    ("## 2.9 Deneme Ekranı (gerçek kullanıcı gözüyle test)", "## 7. Deneme Ekranı (gerçek kullanıcı gözüyle test)"),
]

# Sorun giderme: yalniz kullaniciyi ilgilendiren satirlar
SORUN_SATIR = ("Google Authenticator", "kilitli", "0 kişiye", "Komut listesi", "sabitlenmedi",
               "Planlı yayın", "Önizlemede medya", "Güvenlik belirteci")

# Alt baslik eslemesi: gorsel haritasi ana kilavuzdaki basliklara gore calisir, bu yuzden ### satirlari degismez.


def bolum(lines, baslik):
    """'## X' basligindan bir sonraki '## ' basligina kadar olan satirlar."""
    try:
        i = lines.index(baslik)
    except ValueError:
        raise SystemExit("Bolum bulunamadi: " + baslik)
    j = i + 1
    while j < len(lines) and not lines[j].startswith("## "):
        j += 1
    return lines[i + 1:j]


def main():
    src = os.path.join(BASE, "PANEL_KILAVUZU.md")
    lines = open(src, encoding="utf-8").read().splitlines()
    out = [GIRIS.rstrip("\n"), ""]
    for eski, yeni in ALINACAK:
        govde = bolum(lines, eski)
        # kullaniciyi ilgilendirmeyen config/sunucu notlarini at
        govde = [l for l in govde if "config.txt" not in l and "systemctl" not in l]
        out += [yeni, ""] + govde
    # sorun giderme (kisa)
    sg = bolum(lines, "## 9. Sorun giderme")
    tablo = [l for l in sg if l.startswith("|")]
    secili = tablo[:2] + [l for l in tablo[2:] if any(k in l for k in SORUN_SATIR)]
    out += ["## 8. Sık karşılaşılan durumlar", ""] + secili + ["", "Burada olmayan bir sorun için yöneticinize yazın; ekran görüntüsü ve saat bilgisi işi hızlandırır.", ""]
    md = "\n".join(out)
    md = re.sub(r"\n{3,}", "\n\n", md)
    tmp = os.path.join(BASE, "_kullanici_kilavuzu.md")
    open(tmp, "w", encoding="utf-8").write(md)
    try:
        build(tmp, sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "Panel_Kullanici_Kilavuzu.pdf"))
    finally:
        os.remove(tmp)


if __name__ == "__main__":
    main()
