"""Memperbarui deck kompetisi: angka terbaru + 2 slide bukti baru."""

from __future__ import annotations

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

SRC = "JAENAL_2.0_AI_Competition_FINAL.pptx"
OUT = "JAENAL_2.0_AI_Competition_v3.pptx"

BG1, BG2 = RGBColor(0x0A, 0x10, 0x1E), RGBColor(0x11, 0x1B, 0x30)
CARD, LINE = RGBColor(0x14, 0x1D, 0x31), RGBColor(0x26, 0x33, 0x4D)
WHITE, MUTED, SOFT = RGBColor(0xFF, 0xFF, 0xFF), RGBColor(0x94, 0xA3, 0xB8), RGBColor(0xC7, 0xD2, 0xE4)
YELLOW, GREEN, CYAN = RGBColor(0xF4, 0xB4, 0x00), RGBColor(0x22, 0xC5, 0x5E), RGBColor(0x38, 0xBD, 0xF8)
FONT = "Microsoft YaHei"

prs = Presentation(SRC)
W, H = prs.slide_width, prs.slide_height
BLANK = prs.slide_layouts[6]


def kotak(s, x, y, w, h, fill=CARD, line=LINE, radius=0.08):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = radius
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
    return sh


def teks(s, x, y, w, h, isi, size=12, bold=False, color=WHITE, align=PP_ALIGN.LEFT, spasi=1.1):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, baris in enumerate(str(isi).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spasi
        r = p.add_run()
        r.text = baris
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        r.font.name = FONT
    return tb


def slide_baru(kicker, cn, id_):
    s = prs.slides.add_slide(BLANK)
    bg = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    bg.line.fill.background()
    bg.fill.gradient()
    bg.fill.gradient_stops[0].color.rgb = BG1
    bg.fill.gradient_stops[1].color.rgb = BG2
    bg.fill.gradient_angle = 135
    teks(s, 0.7, 0.38, 11.9, 0.28, kicker.upper(), 9.5, True, YELLOW)
    teks(s, 0.7, 0.64, 11.9, 0.55, cn, 26, True, WHITE)
    teks(s, 0.7, 1.2, 11.9, 0.35, id_, 13, True, SOFT)
    return s


# ---------- patch teks lama ----------
ganti = {
    "响应 0,63–0,72 秒 / detik": "端到端 12–24 秒 / end-to-end",
    "DeepSeek（主力 / primary）· 多模型备份 fallback": "DeepSeek · Gemini（多模型 / multi-provider）",
    "节省时间 / penghematan": "节省时间 / penghematan",
    "60–100 jam/bulan": "57,9 jam/bulan · time-study",
    "合计 60–100 小时/月 · 60–100 jam/bulan": "合计 57,9 小时/月 · 57,9 jam/bulan (time-study awal)",
    "只读护栏 · 回退 · 评估 / guardrail, fallback": "只读护栏 · 回退 · 评估 · 30/30 准确 / guardrail",
}
for s in prs.slides:
    for sh in s.shapes:
        if sh.has_text_frame:
            for p in sh.text_frame.paragraphs:
                for r in p.runs:
                    for lama, baru in ganti.items():
                        if lama in r.text:
                            r.text = r.text.replace(lama, baru)

# ---------- slide A: akurasi ----------
s = slide_baru("25 · 验证  VERIFICATION", "AI 准确率与速度", "Bukti pengujian: 30 pertanyaan vs SQL acuan")
for i, (label, nilai, sub, warna) in enumerate([
        ("准确率 Akurasi", "100%", "30 dari 30 kasus", GREEN),
        ("Kasus uji Kasus", "30", "pertanyaan uji", CYAN),
        ("Latensi end-to-end", "19,4 s", "rata-rata per pertanyaan", YELLOW)]):
    x = 0.7 + i * 4.05
    kotak(s, x, 1.85, 3.8, 1.25)
    bar = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(1.85), Inches(0.06), Inches(1.25))
    bar.adjustments[0] = 0.5
    bar.fill.solid(); bar.fill.fore_color.rgb = warna; bar.line.fill.background()
    teks(s, x + 0.22, 1.98, 3.4, 0.25, label.upper(), 8.5, True, MUTED)
    teks(s, x + 0.22, 2.22, 3.4, 0.45, nilai, 24, True, WHITE)
    teks(s, x + 0.22, 2.72, 3.4, 0.25, sub, 9, False, MUTED)

data = CategoryChartData()
data.categories = ["正确 Correct", "需要复查 Review"]
data.add_series("kasus", [30, 0])
ch = s.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(0.7), Inches(3.35), Inches(4.2), Inches(3.3), data).chart
ch.has_title = False
ch.has_legend = True
ch.legend.position = 2
ch.legend.include_in_layout = False
ch.legend.font.size = Pt(9)
ch.legend.font.color.rgb = MUTED
pt = ch.plots[0].series[0].points
for i, w in enumerate([GREEN, RGBColor(0xEF, 0x44, 0x44)]):
    pt[i].format.fill.solid()
    pt[i].format.fill.fore_color.rgb = w
    pt[i].format.line.color.rgb = CARD

kotak(s, 5.2, 3.35, 7.4, 3.3)
teks(s, 5.45, 3.5, 6.9, 0.3, "方法与方法论 / METODE", 9, True, YELLOW)
for i, t in enumerate([
        "30 pertanyaan mencakup toko, POSM, KV, gudang, invoice, PO, penjualan.",
        "Jawaban AI dibandingkan dengan SQL acuan (toleransi 1%).",
        "Uji awal menemukan 4 kegagalan: 3 karena layanan AI timeout (fallback offline),",
        "1 karena pertanyaan ambigu (PO vs budget_po) — sudah diperbaiki.",
        "Retry otomatis 2× + jeda; hasil akhir 30/30."]):
    teks(s, 5.45, 3.85 + i * 0.5, 6.9, 0.45, "•  " + t, 9, False, SOFT)
teks(s, 0.7, 6.85, 11.9, 0.25, "JAENAL 2.0  ·  PT. ARIS KEEP GOING  ·  2026", 8, False, RGBColor(0x5A, 0x6B, 0x86))

# ---------- slide B: multibahasa & kesiapan ----------
s = slide_baru("26 · 多语言与就绪  READINESS", "三语界面与复制准备", "Antarmuka ID / EN / 中文 + bukti kesiapan")
kotak(s, 0.7, 1.85, 5.75, 4.6)
teks(s, 0.95, 2.0, 5.2, 0.3, "多语言界面 / MULTIBAHASA", 9, True, CYAN)
teks(s, 0.95, 2.35, 5.2, 0.5, "ID  ·  EN  ·  中文", 26, True, WHITE)
for i, t in enumerate([
        "Satu klik mengganti seluruh label antarmuka.",
        "Pilihan tersimpan per pengguna (localStorage).",
        "Jawaban AI mengikuti bahasa yang dipilih.",
        "925 entri kamus + 128 template angka.",
        "Berguna untuk juri dan penguji asing."]):
    teks(s, 0.95, 3.05 + i * 0.55, 5.2, 0.45, "•  " + t, 9, False, SOFT)

kotak(s, 6.65, 1.85, 5.95, 4.6)
teks(s, 6.9, 2.0, 5.4, 0.3, "复制就绪 KESIAPAN", 9, True, YELLOW)
for i, (label, nilai, warna) in enumerate([
        ("Replikasi divisi lain", "33%", CYAN),
        ("Dokumentasi", "0%", RGBColor(0xEF, 0x44, 0x44)),
        ("VPS / demo live", "0%", YELLOW)]):
    y = 2.4 + i * 1.05
    teks(s, 6.9, y, 3.0, 0.3, label, 9.5, False, SOFT)
    teks(s, 9.8, y - 0.08, 1.2, 0.4, nilai, 18, True, warna)
    track = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.9), Inches(y + 0.38), Inches(5.3), Inches(0.12))
    track.adjustments[0] = 0.5
    track.fill.solid(); track.fill.fore_color.rgb = RGBColor(0x1B, 0x27, 0x3F); track.line.fill.background()
    isi = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(6.9), Inches(y + 0.38),
                             Inches(5.3 * int(nilai.replace("%", "")) / 100), Inches(0.12))
    isi.adjustments[0] = 0.5
    isi.fill.solid(); isi.fill.fore_color.rgb = warna; isi.line.fill.background()

teks(s, 6.9, 5.6, 5.4, 0.7,
     "Checklist di halaman /kesiapan: replikasi divisi, dokumentasi, dan demo VPS.",
     9, False, MUTED)
teks(s, 0.7, 6.85, 11.9, 0.25, "JAENAL 2.0  ·  PT. ARIS KEEP GOING  ·  2026", 8, False, RGBColor(0x5A, 0x6B, 0x86))


# ---------- patch per paragraf (teks terpecah antar run) ----------
def ganti_paragraf(lama, baru):
    for sl in prs.slides:
        for sh in sl.shapes:
            if not sh.has_text_frame:
                continue
            for p_ in sh.text_frame.paragraphs:
                penuh = "".join(r.text for r in p_.runs)
                if lama in penuh and p_.runs:
                    p_.runs[0].text = penuh.replace(lama, baru)
                    for r_ in p_.runs[1:]:
                        r_.text = ""

ganti_paragraf("DeepSeek + 护栏 + 回退 + 评估", "DeepSeek / Gemini + 护栏 + 回退 + 评估")
ganti_paragraf("Estimasi; akan divalidasi time-study.", "Awal time-study: 57,9 jam/bulan dari 5 proses.")
ganti_paragraf("合计 60–100 小时/月", "合计 57,9 小时/月")
ganti_paragraf("57,9 jam/bulan · time-study", "57,9 jam/bulan (time-study awal)")

# ---------- pindahkan 2 slide baru sebelum closing ----------
lst = prs.slides._sldIdLst
daftar = list(lst)
closing = daftar[-3]
a, b = daftar[-2], daftar[-1]
lst.remove(a); lst.remove(b)
closing.addprevious(a)
closing.addprevious(b)

# ---------- nomor halaman semua slide ----------
for idx, s in enumerate(prs.slides, 1):
    nomor = None
    for sh in s.shapes:
        if sh.has_text_frame:
            t = sh.text_frame.text.strip()
            if t.isdigit() and len(t) == 2 and sh.top > Inches(6.8):
                nomor = sh
            if "25 · 结语" in t:
                for p_ in sh.text_frame.paragraphs:
                    for r in p_.runs:
                        r.text = r.text.replace("25 · 结语", "27 · 结语")
    if nomor is None:
        teks(s, 12.35, 7.04, 0.6, 0.24, f"{idx:02d}", 8.5, False, RGBColor(0x94, 0xA3, 0xB8), PP_ALIGN.RIGHT)
    else:
        for p_ in nomor.text_frame.paragraphs:
            for r in p_.runs:
                r.text = f"{idx:02d}"

prs.save(OUT)
print("slide:", len(prs.slides), "->", OUT)
