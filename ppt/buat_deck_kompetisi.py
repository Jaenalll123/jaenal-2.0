"""Deck kompetisi: JAENAL 2.0 — 26 slide bilingual (中文 + Indonesia)."""

from __future__ import annotations

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

BG1 = RGBColor(0x0A, 0x10, 0x1E)
BG2 = RGBColor(0x11, 0x1B, 0x30)
CARD = RGBColor(0x14, 0x1D, 0x31)
LINE = RGBColor(0x26, 0x33, 0x4D)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0x94, 0xA3, 0xB8)
SOFT = RGBColor(0xC7, 0xD2, 0xE4)
YELLOW = RGBColor(0xF4, 0xB4, 0x00)
CYAN = RGBColor(0x38, 0xBD, 0xF8)
GREEN = RGBColor(0x22, 0xC5, 0x5E)
RED = RGBColor(0xEF, 0x44, 0x44)
VIOLET = RGBColor(0x8B, 0x5C, 0xF6)
AMBER = RGBColor(0xF5, 0x9E, 0x0B)

FONT = "Microsoft YaHei"
W, H = Inches(13.333), Inches(7.5)

prs = Presentation()
prs.slide_width = W
prs.slide_height = H
BLANK = prs.slide_layouts[6]
NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


def slide_baru(efek="fade"):
    s = prs.slides.add_slide(BLANK)
    sh = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    sh.line.fill.background()
    sh.fill.gradient()
    sh.fill.gradient_stops[0].color.rgb = BG1
    sh.fill.gradient_stops[1].color.rgb = BG2
    sh.fill.gradient_angle = 135
    for t in s.element.findall(NS + "transition"):
        s.element.remove(t)
    tr = etree.SubElement(s.element, NS + "transition")
    etree.SubElement(tr, NS + efek)
    return s


def teks(s, x, y, w, h, isi, size=14, bold=False, color=WHITE, align=PP_ALIGN.LEFT,
         spasi=1.05, italic=False, font=FONT, anchor=MSO_ANCHOR.TOP):
    tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = 0
    tf.margin_top = tf.margin_bottom = 0
    for i, baris in enumerate(str(isi).split("\n")):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spasi
        r = p.add_run()
        r.text = baris
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.italic = italic
        r.font.color.rgb = color
        r.font.name = font
    return tb


def kotak(s, x, y, w, h, fill=CARD, line=LINE, radius=0.10):
    sh = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.adjustments[0] = radius
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if line is None:
        sh.line.fill.background()
    else:
        sh.line.color.rgb = line
        sh.line.width = Pt(1)
    return sh


def kpi(s, x, y, w, h, label, nilai, sub="", warna=CYAN):
    kotak(s, x, y, w, h)
    bar = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(0.06), Inches(h))
    bar.adjustments[0] = 0.5
    bar.fill.solid(); bar.fill.fore_color.rgb = warna; bar.line.fill.background()
    teks(s, x + 0.22, y + 0.14, w - 0.4, 0.25, label.upper(), 9, True, MUTED)
    teks(s, x + 0.22, y + 0.40, w - 0.4, 0.5, nilai, 24, True, WHITE)
    if sub:
        teks(s, x + 0.22, y + h - 0.30, w - 0.4, 0.24, sub, 9, False, MUTED)


def judul(s, kicker, cn, id_="", sub=""):
    teks(s, 0.7, 0.38, 11.9, 0.28, kicker.upper(), 9.5, True, YELLOW)
    teks(s, 0.7, 0.64, 11.9, 0.55, cn, 26, True, WHITE)
    y = 1.18
    if id_:
        teks(s, 0.7, y, 11.9, 0.35, id_, 13, True, SOFT)
        y += 0.38
    if sub:
        teks(s, 0.7, y, 11.9, 0.34, sub, 11, False, MUTED)
        y += 0.34
    return max(y + 0.18, 1.75)


def nomor(s, n):
    teks(s, 12.35, 7.04, 0.6, 0.24, f"{n:02d}", 8.5, False, MUTED, PP_ALIGN.RIGHT)


def footer(s, kiri="JAENAL 2.0  ·  PT. ARIS KEEP GOING  ·  2026"):
    teks(s, 0.7, 7.04, 8, 0.24, kiri, 8, False, RGBColor(0x5A, 0x6B, 0x86))


def chevron(s, x, y, w, h, teks_, warna, size=9.5):
    sh = s.shapes.add_shape(MSO_SHAPE.CHEVRON, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid(); sh.fill.fore_color.rgb = RGBColor(0x1B, 0x27, 0x3F)
    sh.line.color.rgb = warna; sh.line.width = Pt(0.75)
    tf = sh.text_frame
    tf.margin_left = tf.margin_right = 0
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = teks_; r.font.size = Pt(size); r.font.bold = True
    r.font.color.rgb = WHITE; r.font.name = FONT


def chart_batang(s, x, y, w, h, kategori, seri, warna, fmt="#,##0", legend=False,
                 gap=65, warna_titik=None, jenis=XL_CHART_TYPE.COLUMN_CLUSTERED):
    data = CategoryChartData()
    data.categories = kategori
    for nama, nilai in seri.items():
        data.add_series(nama, nilai)
    ch = s.shapes.add_chart(jenis, Inches(x), Inches(y), Inches(w), Inches(h), data).chart
    ch.has_title = False
    ch.font.size = Pt(9.5); ch.font.color.rgb = MUTED; ch.font.name = FONT
    ch.has_legend = legend
    if legend:
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(9)
        ch.legend.font.color.rgb = MUTED
    plot = ch.plots[0]
    plot.gap_width = gap
    for i, _ in enumerate(seri):
        sr = plot.series[i]
        sr.format.fill.solid()
        sr.format.fill.fore_color.rgb = warna[i % len(warna)]
        sr.format.line.fill.background()
        sr.data_labels.show_value = True
        sr.data_labels.font.size = Pt(9.5)
        sr.data_labels.font.bold = True
        sr.data_labels.font.color.rgb = WHITE
        sr.data_labels.number_format = fmt
        sr.data_labels.number_format_is_linked = False
        sr.data_labels.position = XL_LABEL_POSITION.OUTSIDE_END
    if warna_titik:
        for i in range(len(kategori)):
            pt = plot.series[0].points[i]
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = warna_titik[i % len(warna_titik)]
            pt.format.line.fill.background()
    va = ch.value_axis
    va.has_major_gridlines = False
    va.visible = False
    ca = ch.category_axis
    ca.has_major_gridlines = False
    ca.format.line.color.rgb = LINE
    ca.tick_labels.font.size = Pt(9)
    ca.tick_labels.font.color.rgb = MUTED
    return ch


def tabel(s, x, y, w, h, header, baris, lebar=None, size=9.5):
    shp = s.shapes.add_table(len(baris) + 1, len(header), Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shp.table
    if lebar:
        for i, l in enumerate(lebar):
            tbl.columns[i].width = Inches(l)
    for j, hd in enumerate(header):
        c = tbl.cell(0, j)
        c.fill.solid(); c.fill.fore_color.rgb = RGBColor(0x1D, 0x2A, 0x45)
        c.margin_left = c.margin_right = Inches(0.08)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = c.text_frame.paragraphs[0]
        r = p.add_run(); r.text = hd
        r.font.size = Pt(8.5); r.font.bold = True; r.font.color.rgb = MUTED; r.font.name = FONT
    for i, row in enumerate(baris, 1):
        for j, val in enumerate(row):
            c = tbl.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = CARD if i % 2 else RGBColor(0x11, 0x19, 0x2B)
            c.margin_left = c.margin_right = Inches(0.08)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = c.text_frame.paragraphs[0]
            r = p.add_run(); r.text = str(val)
            r.font.size = Pt(size); r.font.color.rgb = WHITE; r.font.name = FONT
    return tbl


def catatan(s, isi):
    s.notes_slide.notes_text_frame.text = isi


# 01 — COVER
s = slide_baru()
a = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.16), H)
a.fill.solid(); a.fill.fore_color.rgb = YELLOW; a.line.fill.background()
teks(s, 0.85, 1.0, 11, 0.3, "亮创集团 2026 AI 创新大赛  ·  LIANGCHUANG GROUP 2026 AI INNOVATION COMPETITION",
     10.5, True, YELLOW)
teks(s, 0.85, 1.45, 11.5, 1.0, "JAENAL 2.0", 58, True, WHITE)
teks(s, 0.85, 2.45, 11.5, 0.5, "品牌运营 AI 助手  /  Asisten AI Operasional Branding", 20, True, SOFT)
teks(s, 0.85, 3.0, 10.8, 0.8,
     "从分散数据到可执行决策  /  Dari data tersebar menjadi keputusan terukur\n"
     "中文 + Indonesia  ·  Marketing & Branding PT. ARIS KEEP GOING",
     13, False, MUTED, spasi=1.25)
for i, (angka, label) in enumerate([("3.521", "门店 toko"), ("114.859", "销售行 baris"),
                                   ("1.829", "发票 invoice"), ("12", "看板 modul")]):
    x = 0.85 + i * 2.9
    kotak(s, x, 4.55, 2.6, 1.0)
    teks(s, x + 0.18, 4.68, 2.2, 0.42, angka, 20, True, YELLOW)
    teks(s, x + 0.18, 5.12, 2.2, 0.24, label, 9.5, False, MUTED)
teks(s, 0.85, 6.35, 8, 0.3, "项目负责人  DIMAS ADHIPRADANA  ·  2026", 10, False, MUTED)
nomor(s, 1)
catatan(s, "开场：JAENAL 2.0 是品牌运营的 AI 助手，源自真实业务痛点。")

# 02 — EXECUTIVE SUMMARY
s = slide_baru()
judul(s, "01 · 摘要  EXECUTIVE SUMMARY", "一页看懂 JAENAL 2.0", "Ringkasan dalam satu halaman")
kotak(s, 0.7, 1.75, 6.0, 3.05)
teks(s, 0.95, 1.9, 5.5, 0.3, "中文摘要", 9.5, True, YELLOW)
teks(s, 0.95, 2.25, 5.5, 2.4,
     "JAENAL 2.0 将品牌运营中分散的 20+ 个 Excel 文件整合为一个 AI 系统：\n"
     "自然语言查询、12 个运营看板、自动核算与可复制的决策建议。\n\n"
     "单次 POSM 汇总由 2–3 天缩短至 10 分钟；发票重复计算风险被消除，"
     "未付款项由 Rp 8,93 M 修正为 Rp 1,44 M。",
     11, False, SOFT, spasi=1.3)
kotak(s, 7.0, 1.75, 5.6, 3.05)
teks(s, 7.25, 1.9, 5.1, 0.3, "RINGKASAN INDONESIA", 9.5, True, CYAN)
teks(s, 7.25, 2.25, 5.1, 2.4,
     "JAENAL 2.0 menyatukan 20+ file Excel menjadi satu sistem AI: "
     "tanya-jawab bahasa natural, 12 dashboard, dan rekap otomatis.\n\n"
     "Rekap POSM dari 2–3 hari menjadi 10 menit; risiko invoice ganda dihilangkan; "
     "outstanding terkoreksi dari Rp 8,93 M ke Rp 1,44 M.",
     10.5, False, SOFT, spasi=1.3)
kotak(s, 0.7, 5.0, 11.9, 1.55, RGBColor(0x2A, 0x22, 0x0C), RGBColor(0x6B, 0x53, 0x12))
teks(s, 0.95, 5.15, 11.4, 0.3, "评分重点  ·  60% BOBOT", 9, True, YELLOW)
teks(s, 0.95, 5.45, 11.4, 0.95,
     "业务价值 20%  +  提效效果 20%  +  影响力与可推广性 20%\n"
     "Nilai bisnis 20% + efisiensi terukur 20% + dampak & replikasi 20%",
     11.5, True, RGBColor(0xFF, 0xE7, 0xA3), spasi=1.4)
footer(s); nomor(s, 2)
catatan(s, "Ringkasan: satu sistem, tiga dampak — waktu, akurasi, keputusan.")

# 03 — PROJECT & TEAM
s = slide_baru()
judul(s, "02 · 项目与团队  PROJECT & TEAM", "项目团队", "Tim dan alat yang digunakan")
kotak(s, 0.7, 1.75, 7.1, 4.6)
teks(s, 0.95, 1.9, 6.6, 0.3, "PROJECT", 9, True, MUTED)
teks(s, 0.95, 2.18, 6.6, 0.5, "JAENAL 2.0", 26, True, WHITE)
teks(s, 0.95, 2.75, 6.6, 0.3, "品牌运营 AI 助手 / Asisten AI operasional branding", 11, False, MUTED)

baris = [
    ("项目负责人  Lead", "DIMAS ADHIPRADANA"),
    ("团队成员  Members", "LILIANA  ·  FUAD  ·  FIDEL  ·  RAHMA"),
    ("部门  Division", "Marketing & Branding — PT. ARIS KEEP GOING"),
    ("AI 工具  Tools", "DeepSeek（主力 / primary）· 多模型备份 fallback"),
    ("当前状态  Status", "内部试点 pilot · 3 位使用者 · 12 个模块上线"),
]
for i, (a_, b_) in enumerate(baris):
    y = 3.2 + i * 0.6
    teks(s, 0.95, y, 2.2, 0.3, a_, 9, True, YELLOW)
    teks(s, 3.15, y, 4.4, 0.4, b_, 10.5, False, SOFT)

kotak(s, 8.05, 1.75, 4.55, 2.2)
teks(s, 8.3, 1.9, 4.0, 0.3, "AI 工具  TOOLS", 9, True, CYAN)
teks(s, 8.3, 2.2, 4.0, 0.6, "DeepSeek", 30, True, WHITE)
teks(s, 8.3, 2.85, 4.0, 0.9,
     "推理与 SQL 生成\nPenalaran & generasi SQL\n+ multi-provider fallback",
     9.5, False, MUTED)
kotak(s, 8.05, 4.15, 4.55, 2.2)
teks(s, 8.3, 4.3, 4.0, 0.3, "为什么选 DeepSeek  ALASAN", 9, True, GREEN)
for i, t in enumerate(["成本低 / biaya rendah", "SQL 与中文理解强 / kuat SQL", "可私有化 / dapat self-host"]):
    teks(s, 8.3, 4.65 + i * 0.45, 4.0, 0.35, "✓  " + t, 9.5, False, SOFT)
footer(s); nomor(s, 3)
catatan(s, "Perkenalkan tim dan alasan memilih DeepSeek.")

# 04 — AGENDA
s = slide_baru()
judul(s, "03 · 议程  AGENDA", "今天讲什么", "Enam bagian, 10 menit")
agenda = [
    ("01", "背景与痛点", "Mengapa dibutuhkan", "为什么需要"),
    ("02", "方案与模块", "Apa yang dibangun", "我们做了什么"),
    ("03", "AI 架构与流程", "Bagaimana bekerja", "如何运作"),
    ("04", "效率与价值", "Dampak terukur", "效果与价值"),
    ("05", "复制与治理", "Skala & keamanan", "推广与治理"),
    ("06", "路线图与问答", "Langkah berikutnya", "下一步"),
]
for i, (no, cn, id_, cn2) in enumerate(agenda):
    x = 0.7 + (i % 2) * 6.15
    y = 1.8 + (i // 2) * 1.62
    kotak(s, x, y, 5.85, 1.32)
    teks(s, x + 0.25, y + 0.26, 0.8, 0.5, no, 24, True, YELLOW)
    teks(s, x + 1.05, y + 0.22, 4.5, 0.35, cn + "  " + cn2, 15, True, WHITE)
    teks(s, x + 1.05, y + 0.7, 4.5, 0.3, id_, 10, False, MUTED)
footer(s); nomor(s, 4)
catatan(s, "Agenda enam bagian.")

# 05 — WHY
s = slide_baru()
top = judul(s, "04 · 背景  WHY", "数据规模已超出 Excel 能力",
            "Skala data melampaui Excel", "Data tersebar di puluhan file dengan format berbeda.")
for i, (label, nilai, sub, warna) in enumerate([
        ("门店 Toko", "3.521", "375 线上 online", CYAN),
        ("销售 Penjualan", "114.859", "IMEI · 4 bulan", GREEN),
        ("发票 Invoice", "1.829", "unik · Rp 30,6 M", AMBER),
        ("采购 PO", "1.285", "Rp 11,4 M", VIOLET)]):
    kpi(s, 0.7 + i * 3.05, 1.98, 2.85, 1.12, label, nilai, sub, warna)
teks(s, 0.7, 3.32, 7.2, 0.28, "数据量（千行） VOLUME (RIBU BARIS)", 8.5, True, MUTED)
chart_batang(s, 0.7, 3.55, 7.4, 3.05,
             ["Toko", "KV", "Invoice", "PO", "POSM"],
             {"ribu baris": [3.5, 1.9, 1.8, 1.3, 1.3]}, [CYAN], fmt="0.0")
kotak(s, 8.45, 3.55, 4.15, 3.05)
teks(s, 8.7, 3.7, 3.7, 0.3, "影响  IMPLIKASI", 8.5, True, YELLOW)
for i, t in enumerate([
        "人工汇总数天 · rekap manual berhari-hari",
        "1.589 张发票重复 · invoice ganda",
        "101 家 KV 门店无主数据",
        "188 家销售门店不在主数据 / tak ada di master",
        "文件格式每期变化 · format berubah"]):
    teks(s, 8.7, 4.02 + i * 0.55, 3.7, 0.5, "•  " + t, 8.5, False, SOFT)
footer(s); nomor(s, 5)
catatan(s, "Skala data: 114.859 baris penjualan tidak mungkin difilter manual per SPU.")

# 06 — RISK
s = slide_baru()
judul(s, "05 · 风险  RISK", "计算错误就是损失",
      "Kesalahan rekap berubah menjadi kerugian", "Dua contoh nyata sebelum sistem ini.")
kotak(s, 0.7, 1.75, 6.0, 2.95)
teks(s, 1.0, 1.92, 5.4, 0.3, "未付款项  OUTSTANDING INVOICE", 9, True, RED)
teks(s, 1.0, 2.22, 2.6, 0.35, "系统读取  Terbaca", 9, False, MUTED)
teks(s, 1.0, 2.52, 3.2, 0.7, "Rp 8,93 M", 30, True, RGBColor(0xF8, 0x71, 0x71))
teks(s, 1.0, 3.35, 2.6, 0.35, "去重后  Setelah dedupe", 9, False, MUTED)
teks(s, 1.0, 3.65, 3.2, 0.7, "Rp 1,44 M", 30, True, GREEN)
teks(s, 4.35, 2.85, 2.1, 0.5, "差距 selisih\n± Rp 7,49 M", 11, True, YELLOW, PP_ALIGN.CENTER)
teks(s, 4.35, 3.65, 2.1, 0.4, "6× lebih besar", 10, False, MUTED, PP_ALIGN.CENTER)

kotak(s, 6.95, 1.75, 5.65, 2.95)
teks(s, 7.25, 1.92, 5.0, 0.3, "POSM 安装  CAPAIAN INSTALASI", 9, True, AMBER)
teks(s, 7.25, 2.22, 2.4, 0.35, "Excel 汇总", 9, False, MUTED)
teks(s, 7.25, 2.52, 2.6, 0.7, "903", 30, True, RGBColor(0xF8, 0x71, 0x71))
teks(s, 7.25, 3.35, 2.4, 0.35, "去重后  Toko unik", 9, False, MUTED)
teks(s, 7.25, 3.65, 2.6, 0.7, "878", 30, True, GREEN)
teks(s, 9.9, 2.85, 2.4, 0.5, "25 家重复 / ganda\n或目标外 / luar target", 11, True, YELLOW, PP_ALIGN.CENTER)
teks(s, 9.9, 3.65, 2.4, 0.4, "+10 baris GS ganda", 10, False, MUTED, PP_ALIGN.CENTER)

kotak(s, 0.7, 4.95, 11.9, 1.25, RGBColor(0x2A, 0x22, 0x0C), RGBColor(0x6B, 0x53, 0x12))
teks(s, 1.0, 5.15, 11.3, 0.85,
     "错误的数据导致错误的决策：过量生产、重复付款、罚款无法追收。\n"
     "Data salah → keputusan salah: kelebihan produksi, pembayaran ganda, denda tak tertagih.",
     11.5, True, RGBColor(0xFF, 0xE7, 0xA3))
footer(s); nomor(s, 6)
catatan(s, "Dua bukti: invoice 8,93 → 1,44 M; POSM 903 → 878.")

# 07 — SOLUTION
s = slide_baru()
judul(s, "06 · 方案  SOLUTION", "一个数据库，两种用法",
      "Satu database, dua cara pakai", "AI 助手负责提问，看板负责日常工作。")
kotak(s, 0.7, 1.75, 5.9, 3.85)
teks(s, 1.0, 1.9, 5.2, 0.3, "AI 助手  ASISTEN AI", 9, True, CYAN)
teks(s, 1.0, 2.2, 5.2, 0.5, "自然语言问答  Tanya Data", 20, True, WHITE)
for i, t in enumerate(["中文/印尼语提问 → SQL · tanya natural", "答案 + 图表 + 地图 · jawaban visual", "只读查询 · read-only", "离线备用 · fallback offline"]):
    teks(s, 1.0, 2.95 + i * 0.55, 5.2, 0.45, "✓  " + t, 10.5, False, SOFT)

kotak(s, 6.75, 1.75, 5.85, 3.85)
teks(s, 7.05, 1.9, 5.2, 0.3, "运营看板  DASHBOARD", 9, True, YELLOW)
teks(s, 7.05, 2.2, 5.2, 0.5, "12 个模块  12 Modul", 20, True, WHITE)
for i, t in enumerate(["POSM、KV、仓库、资产 · aset & gudang", "预算、PO、发票、报价 · budget & PO", "区域申请与审批 · pengajuan area", "AI 照片审核 + 证据库 · audit foto"]):
    teks(s, 7.05, 2.95 + i * 0.55, 5.2, 0.45, "✓  " + t, 10.5, False, SOFT)

teks(s, 0.7, 5.95, 11.9, 0.5,
     "两者读取同一数据库 —— 不存在版本不一致的数字。 / Keduanya membaca database yang sama.",
     12, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 7)
catatan(s, "Bukan sekadar chatbot; chatbot salah satu pintu masuk.")

# 08 — MODULES
s = slide_baru()
judul(s, "07 · 模块  MODULES", "十二个已上线模块", "Dua belas modul yang sudah berjalan")
modul = [
    ("◆", "智能问答", "Tanya Data", CYAN), ("▤", "照片审核", "Audit Foto", GREEN),
    ("▧", "照片库", "Galeri Foto", GREEN), ("⌂", "区域门户", "Portal Area", YELLOW),
    ("◎", "资产地图", "Peta Aset", VIOLET), ("▥", "KV 数据", "Data KV", CYAN),
    ("▣", "核心仓库", "Gudang", AMBER), ("Σ", "费用汇总", "Rekap Biaya", AMBER),
    ("Rp", "预算", "Budget", RED), ("▦", "POSM 监控", "POSM Monitor", VIOLET),
    ("◆", "上市规划", "Launch Planner", YELLOW), ("⚙", "管理后台", "Panel Admin", MUTED),
]
for i, (ikon, cn, id_, warna) in enumerate(modul):
    x = 0.7 + (i % 4) * 3.05
    y = 1.75 + (i // 4) * 1.55
    kotak(s, x, y, 2.85, 1.3)
    teks(s, x + 0.18, y + 0.12, 0.5, 0.4, ikon, 14, True, warna)
    teks(s, x + 0.18, y + 0.47, 2.5, 0.3, cn, 12, True, WHITE)
    teks(s, x + 0.18, y + 0.8, 2.5, 0.3, id_, 9, False, MUTED)
footer(s); nomor(s, 8)
catatan(s, "12 modul; sebutkan POSM, budget, launch planner sebagai yang paling sering dipakai.")

# 09 — SCORING MAP
s = slide_baru()
judul(s, "08 · 评分对应  SCORING MAP", "六大评分维度如何被覆盖",
      "Pemetaan kriteria penilaian", "Setiap kriteria punya bukti dan slide pendukung.")
tabel(s, 0.7, 2.0, 11.9, 4.15,
      ["评分维度 Kriteria", "权重 Bobot", "证据 Bukti", "Slide"],
      [["AI 应用创新性 Inovasi AI", "20%", "自然语言→SQL · 视觉审核 · 推荐计算 / NL→SQL, vision, rekomendasi", "10–13"],
       ["业务价值收益 Nilai bisnis", "20%", "避免 Rp 7,49 M 误算 / hindari salah Rp 7,49 M", "6, 17"],
       ["提效效果收益 Efisiensi", "20%", "POSM 2–3 天→10 分钟 / 2–3 hari → 10 menit", "14–16"],
       ["影响力与可推广性 Replikasi", "20%", "70% 通用组件 / komponen generik · 12 modul", "18–19"],
       ["AI 应用深度 Kedalaman AI", "10%", "只读护栏 · 回退 · 评估 / guardrail, fallback", "11"],
       ["完整性与表达 Kelengkapan", "10%", "文档 · 演示 · 答辩 / dokumen, demo, Q&A", "13, 26"]],
      lebar=[3.6, 1.2, 5.6, 1.0], size=9.5)
teks(s, 0.7, 6.3, 11.9, 0.4,
     "60% 的分数来自：业务价值 + 提效 + 可推广性。 / 60% bobot ada pada nilai, efisiensi, replikasi.",
     10.5, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 9)
catatan(s, "Tunjukkan pemetaan agar juri mudah menilai.")

# 10 — ARCHITECTURE
s = slide_baru()
judul(s, "09 · 架构  ARCHITECTURE", "从文件到决策的五层架构",
      "Lima lapis dari file sampai keputusan")
lapis = [
    ("数据源  SOURCE", "Excel · PDF · 照片 · 门户输入", CYAN),
    ("采集  ETL", "校验表头 · 去重 · 分类映射 / validasi & dedupe", VIOLET),
    ("数据库  DATABASE", "门店、POSM、KV、仓库、销售、PO/发票", GREEN),
    ("后端 + AI  BACKEND", "路由 · 会话 · 计算 · 只读 SQL · 叙述", YELLOW),
    ("前端  FRONTEND", "看板 · 图表 · 地图 · 导出 Excel", AMBER),
]
y = 1.7
for i, (nama, ket, warna) in enumerate(lapis):
    kotak(s, 0.9, y, 8.3, 0.8)
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.9), Inches(y), Inches(0.07), Inches(0.8))
    b.adjustments[0] = 0.5; b.fill.solid(); b.fill.fore_color.rgb = warna; b.line.fill.background()
    teks(s, 1.15, y + 0.12, 2.7, 0.3, nama, 9.5, True, warna)
    teks(s, 3.9, y + 0.12, 5.0, 0.5, ket, 9, False, SOFT)
    if i < 4:
        sh = s.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(4.9), Inches(y + 0.82), Inches(0.2), Inches(0.14))
        sh.fill.solid(); sh.fill.fore_color.rgb = LINE; sh.line.fill.background()
    y += 1.0
kotak(s, 9.55, 1.7, 3.05, 3.2)
teks(s, 9.8, 1.85, 2.6, 0.3, "原则  PRINSIP", 9, True, YELLOW)
for i, t in enumerate(["单一数据库 / satu DB", "AI 只读 SELECT / read-only", "仅管理员上传 / admin only", "数据不出系统 / data tetap lokal"]):
    teks(s, 9.8, 2.25 + i * 0.58, 2.55, 0.45, "•  " + t, 9.5, False, SOFT)
teks(s, 9.55, 5.1, 3.05, 0.8, "Python stdlib + SQLite\n轻量、可私有化", 9.5, True, MUTED)
footer(s); nomor(s, 10)
catatan(s, "Lima lapis; tekankan data tetap di dalam sistem.")

# 11 — AI DEEP DIVE
s = slide_baru()
judul(s, "10 · AI 深度  AI DEPTH", "AI 如何工作：从提问到答案",
      "Cara kerja AI: dari pertanyaan ke jawaban", "DeepSeek + 护栏 + 回退 + 评估")
for i, (l, w) in enumerate([("提问\nPertanyaan", CYAN), ("意图\nIntent", CYAN),
                            ("Schema\nPrompt", VIOLET), ("SQL", VIOLET),
                            ("护栏\nGuardrail", YELLOW), ("执行\nEksekusi", GREEN),
                            ("答案\nJawaban", GREEN)]):
    chevron(s, 0.55 + i * 1.72, 1.98, 1.65, 0.62, l, w, 8.5)

kotak(s, 0.7, 2.85, 3.85, 1.95)
teks(s, 0.95, 2.98, 3.4, 0.3, "安全护栏  GUARDRAIL", 8.5, True, YELLOW)
for i, t in enumerate(["仅 SELECT/WITH · read-only", "行数限制 / limit baris", "超时保护 / timeout", "不返回敏感字段 / no PII"]):
    teks(s, 0.95, 3.3 + i * 0.36, 3.4, 0.32, "✓  " + t, 8.5, False, SOFT)

kotak(s, 4.75, 2.85, 3.85, 1.95)
teks(s, 5.0, 2.98, 3.4, 0.3, "视觉审核  VISION", 8.5, True, GREEN)
for i, t in enumerate(["照片 → 合规打分 / skor", "发现旧 POSM / 混料", "输出整改建议 / rekomendasi"]):
    teks(s, 5.0, 3.3 + i * 0.36, 3.4, 0.32, "✓  " + t, 8.5, False, SOFT)

kotak(s, 8.8, 2.85, 3.8, 1.95)
teks(s, 9.05, 2.98, 3.3, 0.3, "效果指标  METRICS", 8.5, True, CYAN)
for i, t in enumerate(["响应 0,63–0,72 秒 / detik", "上传 26 MB ≈ 50–77 秒", "114.859 行 / baris sekali proses"]):
    teks(s, 9.05, 3.3 + i * 0.36, 3.3, 0.32, "•  " + t, 8.5, False, SOFT)

kotak(s, 0.7, 5.05, 11.9, 1.2, RGBColor(0x0F, 0x24, 0x1A), RGBColor(0x1E, 0x5B, 0x3A))
teks(s, 0.95, 5.2, 11.4, 0.9,
     "深度要点：AI 负责“理解与翻译”，数据库负责“事实与数字”。\n"
     "Kedalaman: AI memahami & menerjemahkan; database yang menentukan angka akhir.",
     10.5, True, RGBColor(0xBF, 0xF0, 0xD2))
footer(s); nomor(s, 11)
catatan(s, "AI pipeline + guardrail + vision + metrik terukur.")

# 12 — FLOWS
s = slide_baru()
judul(s, "11 · 流程  FLOWS", "三条主流程", "Tiga proses utama yang menyatukan sistem")
alur = [
    ("智能问答  CHAT", ["提问\nTanya", "意图\nIntent", "SQL\nSQL", "校验\nValidasi", "答案+图\nJawaban"], CYAN),
    ("数据上传  UPLOAD", ["选文件\nPilih", "校验\nValidasi", "存档\nSimpan", "解析\nParse", "更新\nUpdate"], YELLOW),
    ("申请审批  APPROVAL", ["申请\nAjukan", "评分\nSkor", "查库存\nCek stok", "审批\nApprove", "PO/供货\nSuplai"], GREEN),
]
y = 1.95
for nama, langkah, warna in alur:
    teks(s, 0.7, y + 0.18, 2.2, 0.3, nama, 8.5, True, warna)
    for i, l in enumerate(langkah):
        chevron(s, 2.75 + i * 2.0, y, 1.9, 0.58, l, warna, 9)
    y += 1.5
teks(s, 0.7, 6.35, 11.9, 0.4,
     "每一步可追溯：原始文件、时间、计算结果。 / Setiap langkah dapat ditelusuri.",
     10.5, False, MUTED, PP_ALIGN.CENTER)
footer(s); nomor(s, 12)
catatan(s, "Chat, upload, approval — semuanya bermuara ke database yang sama.")

# 13 — DEMO
s = slide_baru()
judul(s, "12 · 演示  DEMO", "三分钟演示三个场景",
      "Demo tiga skenario", "Hidup, dengan fallback jika jaringan bermasalah.")
demo = [
    ("01", "自然语言问答", "Tanya Data", ["“Bandung 资产价值？”\n(nilai aset Bandung?)", "AI 生成 SQL / buat SQL", "表格 + 图表 / tabel + grafik"], CYAN),
    ("02", "发票核对", "Rekonsiliasi Invoice", ["8,93 M → 1,44 M", "去重 1.589 条 / dedupe", "按供应商核对 / per vendor"], GREEN),
    ("03", "上市门店规划", "Launch Planner", ["C 系列筛选 / filter seri", "1.481 门店 / target toko", "导出 Excel / export"], YELLOW),
]
for i, (no, cn, id_, isi, warna) in enumerate(demo):
    x = 0.7 + i * 4.05
    kotak(s, x, 1.8, 3.8, 3.7)
    teks(s, x + 0.25, 1.95, 0.8, 0.4, no, 18, True, warna)
    teks(s, x + 0.25, 2.45, 3.3, 0.35, cn, 12.5, True, WHITE)
    teks(s, x + 0.25, 2.8, 3.3, 0.3, id_, 9, False, MUTED)
    for j, t in enumerate(isi):
        teks(s, x + 0.25, 3.3 + j * 0.5, 3.2, 0.4, "•  " + t, 9.5, False, SOFT)
    teks(s, x + 0.25, 4.95, 3.2, 0.3, "± 60–90 秒 / detik", 9, True, warna)
teks(s, 0.7, 5.8, 11.9, 0.5,
     "备用方案：截图 + 离线数据，确保演示不中断。 / Fallback: screenshot & data offline.",
     10.5, False, MUTED, PP_ALIGN.CENTER)
footer(s); nomor(s, 13)
catatan(s, "Demo 3 skenario; siapkan screenshot jika internet bermasalah.")

# 14 — BASELINE
s = slide_baru()
judul(s, "13 · 衡量  BASELINE", "如何证明提效",
      "Metodologi pengukuran", "Empat langkah agar angka dapat dipertanggungjawabkan.")
langkah = [
    ("01", "记录基线", "Catat waktu proses lama", "3 个流程，3 次取样"),
    ("02", "记录现状", "Stopwatch setelah sistem", "upload → hasil"),
    ("03", "Hitung selisih", "Waktu & jumlah koreksi", "% dan jam"),
    ("04", "Validasi", "Pilot 4 minggu", "3 pengguna"),
]
for i, (no, cn, id_, ket) in enumerate(langkah):
    x = 0.6 + i * 3.15
    kotak(s, x, 1.8, 2.95, 1.85)
    teks(s, x + 0.2, 1.92, 0.6, 0.4, no, 16, True, YELLOW)
    teks(s, x + 0.2, 2.35, 2.6, 0.35, cn, 11.5, True, WHITE)
    teks(s, x + 0.2, 2.7, 2.6, 0.55, id_, 8.5, False, MUTED)
    teks(s, x + 0.2, 3.25, 2.6, 0.3, ket, 8, False, SOFT)
tabel(s, 0.7, 4.0, 11.9, 2.0,
      ["流程 Proses", "基线（估算）\nBaseline", "目标 Target", "证据 Bukti"],
      [["POSM 汇总 / Rekap", "2–3 天 / hari", "10 分钟 / mnt", "time-study"],
       ["发票核对 / Invoice", "1–2 天 / hari", "15 分钟 / mnt", "jumlah koreksi"],
       ["上市门店 / Launch", "1–2 天 / hari", "3 分钟 / mnt", "waktu ekspor"]],
      lebar=[3.4, 3.0, 2.6, 2.9], size=9.5)
footer(s); nomor(s, 14)
catatan(s, "Jelaskan metode; akui baseline masih estimasi dan akan divalidasi.")

# 15 — PILOT RESULTS
s = slide_baru()
judul(s, "14 · 结果  RESULTS", "试点已测得的数字",
      "Angka yang sudah terukur", "Dipisahkan antara terukur dan estimasi.")
kpi(s, 0.7, 1.98, 2.85, 1.1, "销售行 Penjualan", "114.859", "4 bulan · terukur", GREEN)
kpi(s, 3.65, 1.98, 2.85, 1.1, "发票 Invoice", "1.829", "unik · terukur", CYAN)
kpi(s, 6.6, 1.98, 2.85, 1.1, "上传 26 MB", "50–77 s", "terukur", AMBER)
kpi(s, 9.55, 1.98, 3.05, 1.1, "AI 响应", "0,63–0,72 s", "per panggilan", VIOLET)

tabel(s, 0.7, 3.35, 11.9, 2.45,
      ["指标 Metrik", "结果 Hasil", "状态 Status"],
      [["发票重复 / Invoice ganda", "1.589", "terukur"],
       ["POSM 报告重复 / duplikat", "10 baris GS", "terukur"],
       ["目标外门店 / luar target", "22", "terukur"],
       ["照片审核覆盖 / audit foto", "26 audit (1%)", "terukur · peluang"],
       ["节省时间 / penghematan", "60–100 jam/bulan", "estimasi"]],
      lebar=[5.4, 3.2, 3.3], size=9.5)
teks(s, 0.7, 5.95, 11.9, 0.4,
     "Angka “estimasi” akan divalidasi pada final (Desember). / Estimasi divalidasi Desember.",
     9.5, False, MUTED, PP_ALIGN.CENTER)
footer(s); nomor(s, 15)
catatan(s, "Terukur vs estimasi harus jujur; juri menghargai metodologi.")

# 16 — EFFICIENCY
s = slide_baru()
judul(s, "15 · 效率  EFFICIENCY", "每个流程节省多少时间",
      "Penghematan waktu per proses", "Estimasi; akan divalidasi time-study.")
chart_batang(s, 0.7, 1.8, 7.6, 4.2,
             ["POSM 汇总", "发票核对", "门店规划", "创建 PO", "临时提问", "查库存"],
             {"节省 %": [95, 97, 98, 90, 98, 96]}, [GREEN], fmt='0"%"')
kotak(s, 8.6, 1.8, 4.0, 4.2)
teks(s, 8.85, 1.95, 3.5, 0.3, "之前 → 之后 / Sebelum → Sesudah", 9, True, YELLOW)
baris = [("POSM 汇总 / Rekap", "2–3 天/hari", "10 分钟/mnt"), ("发票 / Invoice", "1–2 天/hari", "15 分钟/mnt"),
         ("门店 / Launch", "1–2 天/hari", "3 分钟/mnt"), ("PO / PO", "45 分钟/mnt", "4 分钟/mnt"),
         ("问答 / Tanya", "20 分钟/mnt", "20 秒/dtk")]
for i, (a_, b_, c_) in enumerate(baris):
    y = 2.35 + i * 0.65
    teks(s, 8.85, y, 1.3, 0.3, a_, 8.5, False, MUTED)
    teks(s, 10.15, y, 0.95, 0.3, b_, 8.5, True, RGBColor(0xF8, 0x71, 0x71))
    teks(s, 11.1, y, 0.25, 0.3, "→", 8.5, False, MUTED)
    teks(s, 11.4, y, 1.0, 0.3, c_, 8.5, True, GREEN)
teks(s, 0.7, 6.2, 11.9, 0.4, "合计 60–100 小时/月  ·  60–100 jam/bulan", 11.5, True, WHITE, PP_ALIGN.CENTER)
footer(s); nomor(s, 16)
catatan(s, "Chart penghematan; angka absolut di kanan.")

# 17 — ROI
s = slide_baru()
judul(s, "16 · 财务  ROI", "成本与收益",
      "Biaya sistem versus manfaat", "Ilustrasi bulanan dalam Rp juta.")
chart_batang(s, 0.7, 1.85, 7.5, 4.1,
             ["系统成本 Biaya", "时间价值 Waktu", "风险避免 Risiko"],
             {"Rp juta": [0.65, 10.5, 50]}, [CYAN], fmt="#,##0.0",
             warna_titik=[CYAN, GREEN, YELLOW])
kotak(s, 8.5, 1.85, 4.1, 4.1)
teks(s, 8.75, 1.98, 3.6, 0.3, "效益/成本  ROI", 9, True, YELLOW)
teks(s, 8.75, 2.35, 3.6, 0.8, "10–30×", 40, True, GREEN)
teks(s, 8.75, 3.25, 3.6, 1.5,
     "仅时间节省已远超成本；风险避免为额外收益。\n"
     "Hanya penghematan waktu sudah melebihi biaya; risiko adalah bonus.", 8.5, False, SOFT)
teks(s, 8.75, 4.85, 3.6, 0.4, "回收期 < 1 个月 / bulan", 11, True, WHITE)
footer(s); nomor(s, 17)
catatan(s, "Bedakan biaya nyata dan potensi risiko.")

# 18 — IMPACT & REPLICATION
s = slide_baru()
judul(s, "17 · 影响与复制  REPLICATION", "从品牌部走向全集团",
      "Dampak dan replikasi", "Tiga jalur: orang, proses, platform.")
kolom = [
    ("人  PEOPLE", ["管理员 1–2 人 / admin", "区域用户按角色 / role area", "培训 2 小时 / pelatihan"], CYAN),
    ("流程  PROCESS", ["POSM 上线闭环 / siklus POSM", "预算月度对账 / rekonsiliasi", "审批 3 天内 / approval"], GREEN),
    ("平台  PLATFORM", ["70% 通用组件 / generik", "30% 领域配置 / domain", "换主数据即可 / ganti master"], YELLOW),
]
for i, (nama, isi, warna) in enumerate(kolom):
    x = 0.7 + i * 4.05
    kotak(s, x, 1.8, 3.8, 2.4)
    teks(s, x + 0.25, 1.95, 3.3, 0.3, nama, 9, True, warna)
    for j, t in enumerate(isi):
        teks(s, x + 0.25, 2.35 + j * 0.5, 3.3, 0.4, "•  " + t, 9.5, False, SOFT)

kotak(s, 0.7, 4.45, 11.9, 1.6, RGBColor(0x0F, 0x24, 0x1A), RGBColor(0x1E, 0x5B, 0x3A))
teks(s, 0.95, 4.6, 11.4, 0.3, "复制条件  SYARAT REPLIKASI", 9, True, GREEN)
teks(s, 0.95, 4.92, 11.4, 1.0,
     "主数据（门店/商品/供应商）+ 标准 Excel 模板 + 1 名受训管理员。\n"
     "Master data + template Excel + satu admin terlatih → modul siap dipakai divisi lain.",
     10.5, True, RGBColor(0xBF, 0xF0, 0xD2))
footer(s); nomor(s, 18)
catatan(s, "Replikasi: 70% generik, 30% domain.")

# 19 — MOAT
s = slide_baru()
judul(s, "18 · 壁垒  MOAT", "容易被复制，还是难以复制？",
      "Mudah ditiru secara teknis, sulit secara data")
tabel(s, 0.7, 1.75, 7.4, 3.5,
      ["方面 Aspek", "难度 Kesulitan", "原因 Alasan"],
      [["技术 Teknologi", "Mudah / 容易", "Python, SQLite, API LLM umum / umum"],
       ["业务规则 Logika", "Mudah / 容易", "罚款、评分、筛选可重写 / bisa ditulis ulang"],
       ["历史数据 Data", "Sulit / 难", "3.521 门店 · 1.285 PO · 114.859 销售"],
       ["领域知识 Domain", "Sulit / 难", "POSM、渠道、供应商价格 / channel & harga"],
       ["运营习惯 Operasional", "Sulit / 难", "谁上传、何时、如何审批 / siapa & kapan"]],
      lebar=[2.2, 1.4, 3.8], size=9)
kotak(s, 8.45, 1.75, 4.2, 1.5, RGBColor(0x0F, 0x2A, 0x1C), RGBColor(0x1E, 0x5B, 0x3A))
teks(s, 8.7, 1.88, 3.7, 0.3, "克隆周期  WAKTU", 8.5, True, GREEN)
teks(s, 8.7, 2.18, 3.7, 0.5, "1–3 个月 / bulan", 20, True, WHITE)
teks(s, 8.7, 2.7, 3.7, 0.3, "1–2 developer", 8.5, False, MUTED)
kotak(s, 8.45, 3.4, 4.2, 1.85)
teks(s, 8.7, 3.55, 3.7, 0.3, "法律提示  LEGAL", 8.5, True, AMBER)
teks(s, 8.7, 3.85, 3.7, 1.2, "代码属于公司；门店、促销员、供应商价格数据不得外带。\nKode milik perusahaan; data toko, promotor, harga tidak boleh dibawa.", 9, False, SOFT)
teks(s, 0.7, 5.55, 11.9, 0.5,
     "真正的壁垒：历史数据、领域知识、运营纪律 —— 不是代码。\nMoat: data historis, domain, disiplin — bukan kode.",
     11.5, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 19)
catatan(s, "Moat: data & domain, bukan kode.")

# 20 — READINESS
s = slide_baru()
judul(s, "19 · 就绪度  READINESS", "复制前需补齐的六个方面",
      "Enam area yang perlu dibenahi")
area = [
    ("架构 Arsitektur", "PostgreSQL · 任务队列 / job queue · 对象存储", CYAN),
    ("安全 Keamanan", "SSO/2FA · RBAC · 审计日志 / audit log", RED),
    ("配置 Konfigurasi", "表头映射 / schema mapper · 规则可配置", YELLOW),
    ("数据质量 Data", "预览 · 回滚 / rollback · 去重 · 血缘", GREEN),
    ("AI", "多模型 / multi-provider · 提示词分层 · 评估", VIOLET),
    ("运维 Operasional", "监控 / monitoring · 备份 · SLA · 测试", AMBER),
]
for i, (nama, ket, warna) in enumerate(area):
    x = 0.7 + (i % 3) * 4.05
    y = 1.8 + (i // 3) * 2.05
    kotak(s, x, y, 3.8, 1.75)
    teks(s, x + 0.25, y + 0.18, 3.3, 0.35, nama, 11.5, True, warna)
    teks(s, x + 0.25, y + 0.68, 3.3, 0.9, ket, 9, False, MUTED)
footer(s); nomor(s, 20)
catatan(s, "Enam area kesiapan produk.")

# 21 — ROADMAP
s = slide_baru()
judul(s, "20 · 路线图  ROADMAP", "五个阶段", "Lima fase pengembangan")
fase = [
    ("F0", "0–1 月", "稳定 Stabil", ["上传队列 / queue", "备份+审计 / backup", "2FA & HTTPS"], RED),
    ("F1", "1–3 月", "提速 Percepat", ["审批通知 / notifikasi", "移动端 / mobile", "发票核对 / rekonsiliasi"], AMBER),
    ("F2", "3–6 月", "连接 Sambung", ["ERP & GS", "SSO 单点登录", "WhatsApp bot"], YELLOW),
    ("F3", "6–12 月", "智能化 Cerdas", ["销量预测 / forecast", "门店 ROI / per toko", "异常检测 / anomali"], GREEN),
    ("F4", "12–24 月", "平台化 Platform", ["多租户 / multi-tenant", "数据仓库 / warehouse", "BI 分析"], CYAN),
]
gl = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.9), Inches(2.5), Inches(11.5), Inches(0.03))
gl.fill.solid(); gl.fill.fore_color.rgb = LINE; gl.line.fill.background()
for i, (kode, waktu, nama, isi, warna) in enumerate(fase):
    x = 0.75 + i * 2.45
    o = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 1.02), Inches(2.39), Inches(0.26), Inches(0.26))
    o.fill.solid(); o.fill.fore_color.rgb = warna; o.line.color.rgb = BG1; o.line.width = Pt(2)
    teks(s, x + 0.1, 1.88, 2.2, 0.3, f"{kode} · {waktu}", 9, True, warna, PP_ALIGN.CENTER)
    teks(s, x + 0.1, 2.85, 2.2, 0.4, nama, 14, True, WHITE, PP_ALIGN.CENTER)
    for j, t in enumerate(isi):
        teks(s, x + 0.15, 3.35 + j * 0.42, 2.15, 0.38, "• " + t, 8.5, False, MUTED, PP_ALIGN.CENTER)
kotak(s, 0.75, 5.45, 11.75, 0.9, RGBColor(0x2A, 0x22, 0x0C), RGBColor(0x6B, 0x53, 0x12))
teks(s, 1.0, 5.62, 11.3, 0.6,
     "先做三步：上传队列 + 备份审计 + 审批通知 —— 便宜、快速、立竿见影。\n"
     "Tiga langkah: upload queue, backup+audit, notifikasi approval.",
     9.5, True, RGBColor(0xFF, 0xE7, 0xA3))
footer(s); nomor(s, 21)
catatan(s, "Roadmap lima fase; fokus F0–F1.")

# 22 — PRIORITY
s = slide_baru()
judul(s, "21 · 优先级  PRIORITY", "影响力 vs 投入",
      "Dampak versus usaha")
kotak(s, 1.45, 1.85, 5.1, 2.2, RGBColor(0x0F, 0x24, 0x1A), RGBColor(0x1E, 0x5B, 0x3A))
kotak(s, 6.75, 1.85, 5.1, 2.2, RGBColor(0x2A, 0x22, 0x0C), RGBColor(0x6B, 0x53, 0x12))
kotak(s, 1.45, 4.3, 5.1, 1.9)
kotak(s, 6.75, 4.3, 5.1, 1.9)
teks(s, 1.65, 1.97, 4.7, 0.3, "高影响 · 低投入  DAMPAK TINGGI · USAHA RENDAH", 8, True, GREEN)
for i, t in enumerate(["上传队列 / queue", "备份+审计 / backup", "Excel 模板 / template"]):
    teks(s, 1.65, 2.35 + i * 0.5, 4.7, 0.4, "●  " + t, 9.5, True, WHITE)
teks(s, 6.95, 1.97, 4.7, 0.3, "高影响 · 高投入  DAMPAK TINGGI · USAHA TINGGI", 8, True, AMBER)
for i, t in enumerate(["ERP 集成 / integrasi", "销量预测 & ROI / forecast", "SSO 登录"]):
    teks(s, 6.95, 2.35 + i * 0.5, 4.7, 0.4, "●  " + t, 9.5, True, WHITE)
teks(s, 1.65, 4.42, 4.7, 0.3, "低影响 · 低投入  DAMPAK RENDAH · USAHA RENDAH", 8, True, MUTED)
for i, t in enumerate(["主题美化 / tema", "PDF 导出 / export"]):
    teks(s, 1.65, 4.8 + i * 0.45, 4.7, 0.4, "•  " + t, 9, False, RGBColor(0x8C, 0x9B, 0xB3))
teks(s, 6.95, 4.42, 4.7, 0.3, "低影响 · 高投入  DAMPAK RENDAH · USAHA TINGGI", 8, True, MUTED)
for i, t in enumerate(["原生 App / mobile", "模块市场 / marketplace"]):
    teks(s, 6.95, 4.8 + i * 0.45, 4.7, 0.4, "•  " + t, 9, False, RGBColor(0x8C, 0x9B, 0xB3))
teks(s, 0.7, 6.35, 11.9, 0.35, "从左上角开始：便宜、快速、立竿见影。 / Mulai dari kiri atas: murah, cepat, terasa.",
     10.5, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 22)
catatan(s, "Quick win di kiri atas.")

# 23 — MATURITY
s = slide_baru()
judul(s, "22 · 成熟度  MATURITY", "当前阶段与 12 个月目标",
      "Posisi sekarang dan target 12 bulan")
level = [("1", "报表 Reporting", "Rekap & 看板 / dashboard", True), ("2", "诊断 Diagnostic", "差异分析 / selisih", True),
         ("3", "预测 Predictive", "需求预测 / forecast", False), ("4", "处方 Prescriptive", "资源建议 / alokasi", False),
         ("5", "自治 Autonomous", "流程自动 / otomatis", False)]
for i, (no, nama, ket, sudah) in enumerate(level):
    x = 0.55 + i * 2.5
    tinggi = 2.0 + i * 0.6
    y = 6.0 - tinggi
    warna = GREEN if sudah else (YELLOW if no in ("3", "4") else MUTED)
    kotak(s, x, y, 2.2, tinggi, CARD if sudah else RGBColor(0x10, 0x18, 0x29))
    teks(s, x + 0.2, y + 0.12, 1.8, 0.4, no, 18, True, warna)
    teks(s, x + 0.2, y + 0.55, 1.8, 0.3, nama, 9.5, True, WHITE)
    teks(s, x + 0.2, y + 0.85, 1.8, 0.35, ket, 8, False, MUTED)
    if sudah:
        teks(s, x + 0.2, y + tinggi - 0.3, 1.8, 0.22, "已实现 / selesai", 7.5, True, GREEN)
    elif no in ("3", "4"):
        teks(s, x + 0.2, y + tinggi - 0.3, 1.8, 0.22, "目标 / target", 7.5, True, YELLOW)
teks(s, 0.55, 6.2, 11.9, 0.35,
     "12 个月内达到 Level 4；Level 5 仅限低风险流程。", 10.5, False, MUTED, PP_ALIGN.CENTER)
footer(s); nomor(s, 23)
catatan(s, "Level 1–2 sudah; 3–4 target 12 bulan.")

# 24 — SECURITY
s = slide_baru()
judul(s, "23 · 安全  GOVERNANCE", "数据安全与治理",
      "Keamanan dan tata kelola data", "Karena data toko, promotor, dan harga bersifat sensitif.")
aman = [
    ("访问控制 Akses", "角色分离 admin/area · 审计日志 / RBAC", CYAN),
    ("AI 边界 Batas AI", "只读 SQL · 不返回敏感字段 · 不训练外部模型", YELLOW),
    ("数据留存 Retensi", "每日备份 / backup harian · 保留与删除权", GREEN),
    ("合规 Kepatuhan", "UU PDP · 数据处理协议 / DPA", VIOLET),
    ("可用性 Availability", "备份 + 恢复演练 / restore · VPS 24/7", AMBER),
    ("风险 Risiko", "幻觉 / halusinasi → 以数据库为准 · 人工审批", RED),
]
for i, (nama, ket, warna) in enumerate(aman):
    x = 0.7 + (i % 3) * 4.05
    y = 1.8 + (i // 3) * 2.05
    kotak(s, x, y, 3.8, 1.75)
    teks(s, x + 0.25, y + 0.18, 3.3, 0.35, nama, 10.5, True, warna)
    teks(s, x + 0.25, y + 0.65, 3.3, 0.95, ket, 8.5, False, MUTED)
footer(s); nomor(s, 24)
catatan(s, "Keamanan: RBAC, read-only, backup, UU PDP.")

# 25 — KPI & SUSTAINABILITY
s = slide_baru()
judul(s, "24 · 指标与可持续  KPI", "如何衡量成功",
      "KPI dan keberlanjutan", "Tanpa KPI, efisiensi hanya klaim.")
kotak(s, 0.7, 1.8, 5.8, 4.4)
teks(s, 1.0, 1.95, 5.2, 0.3, "KPI", 9, True, YELLOW)
kpi_list = [("时间 Waktu", "rekap jam/bulan · lead time"), ("准确 Akurasi", "selisih · invoice ganda"),
            ("运营 Operasional", "coverage audit · POSM tepat waktu"), ("财务 Finansial", "variance · aging"),
            ("采用 Adopsi", "pengguna aktif · upload/bulan"), ("AI", "akurasi jawaban · biaya")]
for i, (a_, b_) in enumerate(kpi_list):
    y = 2.35 + i * 0.6
    teks(s, 1.0, y, 1.6, 0.3, a_, 9, True, WHITE)
    teks(s, 2.65, y, 3.7, 0.45, b_, 8.5, False, MUTED)
kotak(s, 6.8, 1.8, 5.8, 4.4)
teks(s, 7.1, 1.95, 5.2, 0.3, "可持续性与成本  BIAYA", 9, True, GREEN)
teks(s, 7.1, 2.35, 5.2, 1.2, "Rp 300–650 千/月", 26, True, WHITE)
teks(s, 7.1, 3.05, 5.2, 2.5,
     "VPS + AI + 域名。\n"
     "成本远低于节省的人力时间。\n\n"
     "扩展路径：单机 → 多用户 → 多品牌，按需升级。",
     9.5, False, SOFT, spasi=1.3)
footer(s); nomor(s, 25)
catatan(s, "KPI + biaya; tunjukkan sustainabilitas.")

# 26 — CLOSING & Q&A
s = slide_baru()
teks(s, 0.85, 0.9, 11.5, 0.3, "25 · 结语  CLOSING", 9.5, True, YELLOW)
teks(s, 0.85, 1.25, 11.5, 0.8, "三步走，从今天开始", 30, True, WHITE)
teks(s, 0.85, 1.95, 11.5, 0.35, "Tiga langkah pertama — hari ini", 12, False, MUTED)
langkah = [("01", "上传队列 + 校验 / Queue", "稳定数据入口 / input stabil", CYAN),
           ("02", "备份 + 审计日志 / Backup", "安全与可追溯 / aman & audit", GREEN),
           ("03", "审批通知 / Notifikasi", "加速区域决策 / keputusan cepat", YELLOW)]
for i, (no, cn, id_, warna) in enumerate(langkah):
    x = 0.85 + i * 4.0
    kotak(s, x, 2.55, 3.7, 1.55)
    teks(s, x + 0.22, 2.68, 0.7, 0.4, no, 18, True, warna)
    teks(s, x + 0.22, 3.12, 3.2, 0.35, cn, 11, True, WHITE)
    teks(s, x + 0.22, 3.5, 3.2, 0.35, id_, 8.5, False, MUTED)
teks(s, 0.85, 4.35, 5.5, 0.35, "常见问答  Q&A", 10, True, YELLOW)
qa = [("AI 会答错吗？ / AI bisa salah?", "只读 SQL、以数据库为准、人工审批 / read-only, verifikasi manual"),
      ("数据安全？ / keamanan?", "本地部署、角色分离、仅 SELECT / on-prem, RBAC, read-only"),
      ("可以复制吗？ / replikasi?", "70% 通用组件，换主数据即可 / 70% generik, ganti master")]
for i, (t, j) in enumerate(qa):
    y = 4.7 + i * 0.55
    teks(s, 0.85, y, 2.5, 0.3, t, 9, True, WHITE)
    teks(s, 3.4, y, 5.5, 0.3, j, 8.5, False, MUTED)
teks(s, 9.5, 4.35, 3.1, 0.3, "谢谢  TERIMA KASIH", 12, True, YELLOW)
teks(s, 9.5, 4.7, 3.1, 1.4,
     "JAENAL 2.0\nDimas Adhipradana\nMarketing & Branding\nPT. ARIS KEEP GOING",
     8.5, False, SOFT, spasi=1.3)
footer(s); nomor(s, 26)
catatan(s,
        "BANK Q&A (untuk dihafal):\n"
        "1. AI bisa salah? Ya — karena itu AI hanya menyusun SELECT, divalidasi, angka dari DB, ada human approval.\n"
        "2. Kenapa AI, bukan laporan biasa? Pertanyaan berubah; AI menjembatani bahasa natural ke SQL tanpa antre analis.\n"
        "3. Model apa? DeepSeek utama (SQL & biaya), multi-provider fallback.\n"
        "4. Data sensitif? Data di server sendiri; AI hanya menerima skema & pertanyaan.\n"
        "5. Penghematan riil? 60–100 jam/bulan (estimasi; divalidasi Desember).\n"
        "6. Dampak finansial? Menghindari salah klaim Rp 7,49 M; denda ABM Rp 41,6 jt & DM Rp 20,8 jt.\n"
        "7. Siapa pengguna? Admin branding + tim area; 3 pengguna pilot.\n"
        "8. Cara ukur efisiensi? Time-study before/after + jumlah koreksi manual.\n"
        "9. 903 vs 878 signifikan? Ya, 25 toko berlebih = kelebihan produksi.\n"
        "10. Bisa brand lain? Ya, 70% generik; ganti master & aturan.\n"
        "11. Hambatan replikasi? Kualitas data & disiplin upload; solusi template + validasi.\n"
        "12. Biaya? Rp 300–650 rb/bulan.\n"
        "13. Jika AI naik harga? Multi-provider + fallback murah.\n"
        "14. Siapa merawat? Satu admin + dokumentasi; roadmap monitoring.\n"
        "15. Inovasi utama? nl→SQL + vision audit + rekomendasi dalam satu sistem dengan guardrail.")

prs.save("JAENAL_2.0_AI_Competition_FINAL.pptx")
print("slide:", len(prs.slides._sldIdLst))
print("saved v2")
