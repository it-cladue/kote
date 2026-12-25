#!/usr/bin/env python3
"""PANEL_KILAVUZU.md dosyasindan Kullanim_Kilavuzu.pdf uretir (reportlab gerekir).

Kullanim: python3 kilavuz_pdf_olustur.py [girdi.md] [cikti.pdf]
Kurulum:  pip install reportlab
Turkce karakterler icin DejaVu/Liberation/Arial TTF fontlarindan bulunan ilki kullanilir.
"""
import os
import re
import sys
import html

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, PageBreak, Paragraph, Preformatted,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

BASE = os.path.dirname(os.path.abspath(__file__))
FONT_CANDIDATES = [
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"),
    ("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf"),
    ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf", "C:/Windows/Fonts/consola.ttf"),
    ("C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/consola.ttf"),
    ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Menlo.ttc"),
]
# Ekran goruntuleri: basliga gore eklenir (docs/ekran/*.jpg)
IMAGES = {
    "## 1. Hızlı başlangıç": ("01_login.jpg", "Panel giriş ekranı"),
    "## 3. Panel sayfaları": ("02_dashboard.jpg", "Özet sayfası"),
    "### 4.1 Mesaj içeriği": ("03_bildirim_phone.jpg", "Bildirim Gönder — telefon önizlemesi"),
    "### 4.2 Hedef kitle": ("05_bildirim_pc_dark.jpg", "Aynı mesajın PC (Telegram Desktop) koyu tema önizlemesi"),
    "### 5.1 START'a basmadan önce görünen": ("06_acilis_before.jpg", "Açılış Ekranı — START öncesi önizleme"),
    "### 5.2 /start sonrası karşılama": ("07_acilis_after.jpg", "Açılış Ekranı — START sonrası önizleme"),
    "### B) Alt klavye (kalıcı buton menüsü)": ("08_menu_keyboard.jpg", "Telefon Menüsü editörü ve alt klavye önizlemesi"),
    "### D) Ana menü ızgarası": ("10_menu_main.jpg", "Ana menü önizlemesi"),
    "### 2.3 Güvenlik sayfası": ("p_guvenlik.jpg", "Güvenlik sayfası"),
    "## 7. Diğer günlük işler": ("p_medya.jpg", "Medya Kütüphanesi"),
    "### İçerik oluştururken canlı önizleme ve biçimlendirme": ("15_icerik_onizleme.jpg", "Kampanya formu — araç çubuğu ve kullanıcı görünümü önizlemesi"),
    "## 2.5 Panel kullanıcıları ve roller (yetkilendirme)": ("17_guvenlik_kullanicilar.jpg", "Güvenlik — panel kullanıcıları, roller ve bot token'ı değiştirme"),
    "## 8. Entegrasyonlar (dış sistemlere açık yapı)": ("16_entegrasyon.jpg", "Entegrasyonlar — yapay zeka, webhook, API anahtarları"),
    "## 9. Sorun giderme": ("13_icerik.jpg", "Kampanya / Duyuru / SSS listesi"),
    "## 2.9 Deneme Ekranı (gerçek kullanıcı gözüyle test)": ("18_deneme.jpg", "Deneme Ekranı — kullanıcının telefonu, tıklanabilir menüler"),
    "## 2.8 Google Authenticator ile ikinci adım (isteğe bağlı, panelden)": ("23_google_auth.jpg", "Güvenlik — Google Authenticator kurulumu (QR + anahtar)"),
    "### Kampanyayı duyurma, hatırlatma ve sabitleme (yayın planı)": ("19_kampanya_plan.jpg", "Kampanya formu — yayın planı, hatırlatma saatleri, sabitleme ve sabit çubuğu önizlemesi"),
    "### Sabitle sayfası": ("20_sabitle.jpg", "Sabitle sayfası"),
    "### Geçmişte \"nasıl göründü?\"": ("21_gecmis_onizleme.jpg", "Gönderim Geçmişi — 👁 telefon penceresi"),
    "### 2.4 config.txt panel ayarları": ("22_ayarlar.jpg", "Linkler & Metinler — 📍 nerede görünür rozetleri"),
}


def register_fonts():
    for reg, bold, mono in FONT_CANDIDATES:
        if os.path.exists(reg) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("Ana", reg))
            pdfmetrics.registerFont(TTFont("AnaB", bold))
            if os.path.exists(mono) and mono.endswith(".ttf"):
                pdfmetrics.registerFont(TTFont("Mono", mono))
            else:
                pdfmetrics.registerFont(TTFont("Mono", reg))
            return True
    return False


_EMOJI_RE = re.compile("[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U0001F900-\U0001F9FF\u2B50\u2B06\u2B07\u25B6\u25C0\u2705\u274C\u2795\u2714\u2716\u203C\u2049\u2122\u2139\u231A\u231B\u23E9-\u23FA\u24C2\u25AA\u25AB\u25FB-\u25FE\u2934\u2935\u2B05\u2B1B\u2B1C\u3030\u303D\u3297\u3299\uFE0F\u200D]")


def inline(md):
    """Markdown satir ici bicimleri -> reportlab mini-HTML. Emoji PDF fontunda yok; kutucuk yerine kaldirilir."""
    md = _EMOJI_RE.sub("", md).replace("  ", " ").strip()
    t = html.escape(md, quote=False)
    t = re.sub(r"`([^`]+)`", r'<font face="Mono" size="8.5" color="#1f3a5f">\1</font>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<!\w)_(.+?)_(?!\w)", r"<i>\1</i>", t)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<link href="\2" color="#2b7fff">\1</link>', t)
    return t


def build(md_path, pdf_path):
    if not register_fonts():
        print("UYARI: TTF font bulunamadi; Turkce karakterler eksik cikabilir.")
        for n in ("Ana", "AnaB", "Mono"):
            pass
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["Normal"], fontName="Ana", fontSize=10, leading=14, spaceAfter=5)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11)
    h1 = ParagraphStyle("h1", parent=body, fontName="AnaB", fontSize=20, leading=24, spaceBefore=4, spaceAfter=10, textColor=colors.HexColor("#111827"))
    h2 = ParagraphStyle("h2", parent=body, fontName="AnaB", fontSize=14.5, leading=18, spaceBefore=14, spaceAfter=6, textColor=colors.HexColor("#1f3a5f"))
    h3 = ParagraphStyle("h3", parent=body, fontName="AnaB", fontSize=11.5, leading=15, spaceBefore=10, spaceAfter=4)
    quote = ParagraphStyle("q", parent=body, leftIndent=10, textColor=colors.HexColor("#6b4e00"), backColor=colors.HexColor("#fff9ea"), borderPadding=4)
    bullet = ParagraphStyle("bl", parent=body, leftIndent=14, bulletIndent=4, spaceAfter=2)
    code = ParagraphStyle("c", parent=body, fontName="Mono", fontSize=8.5, leading=11, backColor=colors.HexColor("#f1f5f9"), borderPadding=5, leftIndent=4)
    cap = ParagraphStyle("cap", parent=small, textColor=colors.HexColor("#6b7483"), alignment=1, spaceAfter=10)

    story = []
    lines = open(md_path, encoding="utf-8").read().splitlines()
    i = 0
    para_buf = []

    def flush_para():
        if para_buf:
            story.append(Paragraph(inline(" ".join(para_buf)), body))
            para_buf.clear()

    def add_image(key):
        if key in IMAGES:
            fn, caption = IMAGES[key]
            path = os.path.join(BASE, "docs", "ekran", fn)
            if os.path.exists(path):
                from reportlab.lib.utils import ImageReader
                iw, ih = ImageReader(path).getSize()
                w = 160 * mm
                h = w * ih / iw
                if h > 200 * mm:
                    h = 200 * mm
                    w = h * iw / ih
                story.append(KeepTogether([Image(path, width=w, height=h), Paragraph(caption, cap)]))

    while i < len(lines):
        ln = lines[i]
        if ln.startswith("```"):
            flush_para()
            block = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                block.append(lines[i]); i += 1
            story.append(Preformatted("\n".join(block), code))
            story.append(Spacer(1, 4))
            i += 1
            continue
        if ln.startswith("|") and i + 1 < len(lines) and re.match(r"^\|\s*-", lines[i + 1]):
            flush_para()
            header = [c.strip() for c in ln.strip("|").split("|")]
            i += 2
            rows = [header]
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")]); i += 1
            ncol = len(header)
            avail = 170 * mm
            widths = [avail * (0.32 if ncol == 2 and c == 0 else 1.0 / ncol) for c in range(ncol)]
            if ncol == 2:
                widths = [avail * 0.32, avail * 0.68]
            if ncol == 3:
                widths = [avail * 0.28, avail * 0.17, avail * 0.55]
            data = [[Paragraph(("<b>%s</b>" % inline(c)) if r == 0 else inline(c), small) for c in row] for r, row in enumerate(rows)]
            t = Table(data, colWidths=widths, repeatRows=1)
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8eef8")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#c9d2df")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]))
            story.append(t); story.append(Spacer(1, 8))
            continue
        if ln.startswith("# "):
            flush_para(); story.append(Paragraph(inline(ln[2:]), h1)); i += 1; continue
        if ln.startswith("## "):
            flush_para()
            if story:
                story.append(Spacer(1, 4))
            story.append(Paragraph(inline(ln[3:]), h2)); add_image(ln.strip()); i += 1; continue
        if ln.startswith("### "):
            flush_para(); story.append(Paragraph(inline(ln[4:]), h3)); add_image(ln.strip()); i += 1; continue
        if ln.startswith("> "):
            flush_para(); story.append(Paragraph(inline(ln[2:]), quote)); i += 1; continue
        m = re.match(r"^(\s*)[-*] (.*)$", ln)
        if m:
            flush_para()
            story.append(Paragraph(inline(m.group(2)), bullet, bulletText="•")); i += 1; continue
        m = re.match(r"^(\d+)\. (.*)$", ln)
        if m:
            flush_para()
            story.append(Paragraph(inline(m.group(2)), bullet, bulletText=m.group(1) + ".")); i += 1; continue
        if not ln.strip():
            flush_para(); i += 1; continue
        para_buf.append(ln.strip()); i += 1
    flush_para()

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Ana", 8)
        canvas.setFillColor(colors.HexColor("#6b7483"))
        canvas.drawString(20 * mm, 12 * mm, "Telegram Kampanya Botu — Web Paneli Kullanım Kılavuzu")
        canvas.drawRightString(190 * mm, 12 * mm, "Sayfa %d" % doc.page)
        canvas.restoreState()

    doc = SimpleDocTemplate(pdf_path, pagesize=A4, leftMargin=20 * mm, rightMargin=20 * mm, topMargin=18 * mm, bottomMargin=20 * mm,
                            title="Telegram Kampanya Botu — Kullanım Kılavuzu", author="Panel")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    print("PDF yazildi:", pdf_path)


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(BASE, "PANEL_KILAVUZU.md")
    dst = sys.argv[2] if len(sys.argv) > 2 else os.path.join(BASE, "Kullanim_Kilavuzu.pdf")
    build(src, dst)
