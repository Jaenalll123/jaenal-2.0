"""Membangun presentasi Asisten Data (20 slide, tema gelap + aksen kuning)."""

from __future__ import annotations

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

# ---------- palet ----------
BG1 = RGBColor(0x0A, 0x10, 0x1E)
BG2 = RGBColor(0x11, 0x1B, 0x30)
CARD = RGBColor(0x14, 0x1D, 0x31)
CARD2 = RGBColor(0x18, 0x24, 0x3B)
LINE = RGBColor(0x26, 0x33, 0x4D)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
MUTED = RGBColor(0x94, 0xA3, 0xB8)
YELLOW = RGBColor(0xF4, 0xB4, 0x00)
CYAN = RGBColor(0x38, 0xBD, 0xF8)
GREEN = RGBColor(0x22, 0xC5, 0x5E)
RED = RGBColor(0xEF, 0x44, 0x44)
VIOLET = RGBColor(0x8B, 0x5C, 0xF6)
AMBER = RGBColor(0xF5, 0x9E, 0x0B)

FONT = "Segoe UI"
W, H = Inches(13.333), Inches(7.5)

prs = Presentation()
prs.slide_width = W
prs.slide_height = H
BLANK = prs.slide_layouts[6]
NS = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


# ---------- util ----------
def slide_baru(efek: str = "fade"):
    s = prs.slides.add_slide(BLANK)
    latar(s)
    transisi(s, efek)
    return s


def latar(s, c1=BG1, c2=BG2):
    sh = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
    sh.line.fill.background()
    sh.fill.gradient()
    sh.fill.gradient_stops[0].color.rgb = c1
    sh.fill.gradient_stops[1].color.rgb = c2
    sh.fill.gradient_angle = 135
    return sh


def transisi(s, efek="fade"):
    sld = s.element
    for t in sld.findall(NS + "transition"):
        sld.remove(t)
    tr = etree.SubElement(sld, NS + "transition")
    etree.SubElement(tr, NS + efek)


def teks(s, x, y, w, h, isi, size=14, bold=False, color=WHITE, align=PP_ALIGN.LEFT,
         spasi=1.0, italic=False, font=FONT, anchor=MSO_ANCHOR.TOP):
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


def kotak(s, x, y, w, h, fill=CARD, line=LINE, radius=0.10, shadow=False):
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
    bar.fill.solid(); bar.fill.fore_color.rgb = warna
    bar.line.fill.background()
    teks(s, x + 0.22, y + 0.16, w - 0.4, 0.25, label.upper(), 9.5, True, MUTED)
    teks(s, x + 0.22, y + 0.42, w - 0.4, 0.55, nilai, 27, True, WHITE)
    if sub:
        teks(s, x + 0.22, y + h - 0.34, w - 0.4, 0.25, sub, 9.5, False, MUTED)


def judul(s, kecil, besar, sub=""):
    teks(s, 0.7, 0.45, 11.9, 0.3, kecil.upper(), 10.5, True, YELLOW)
    teks(s, 0.7, 0.72, 11.9, 0.6, besar, 29, True, WHITE)
    if sub:
        teks(s, 0.7, 1.32, 11.6, 0.35, sub, 12.5, False, MUTED)


def nomor(s, n):
    teks(s, 12.35, 7.02, 0.6, 0.25, f"{n:02d}", 9, False, MUTED, PP_ALIGN.RIGHT)


def footer(s, teks_kiri="ASISTEN DATA  ·  REALME INDONESIA"):
    teks(s, 0.7, 7.02, 7, 0.25, teks_kiri, 8.5, False, RGBColor(0x5A, 0x6B, 0x86))


def panah(s, x, y, w, h, warna=LINE):
    sh = s.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid(); sh.fill.fore_color.rgb = warna
    sh.line.fill.background()
    return sh


def chart_batang(s, x, y, w, h, kategori, seri, warna, fmt="#,##0", label=True, legend=False,
                 gap=70, overlap=-10, jenis=XL_CHART_TYPE.COLUMN_CLUSTERED, judul_y=None,
                 warna_titik=None):
    data = CategoryChartData()
    data.categories = kategori
    for nama, nilai in seri.items():
        data.add_series(nama, nilai)
    gf = s.shapes.add_chart(jenis, Inches(x), Inches(y), Inches(w), Inches(h), data)
    ch = gf.chart
    ch.has_title = False
    ch.font.size = Pt(10)
    ch.font.color.rgb = MUTED
    ch.font.name = FONT
    ch.has_legend = legend
    if legend:
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(9.5)
        ch.legend.font.color.rgb = MUTED
    plot = ch.plots[0]
    plot.gap_width = gap
    try:
        plot.overlap = overlap
    except Exception:
        pass
    for i, (nama, _) in enumerate(seri.items()):
        sr = plot.series[i]
        sr.format.fill.solid()
        sr.format.fill.fore_color.rgb = warna[i % len(warna)]
        sr.format.line.fill.background()
        if label:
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
    va.has_title = bool(judul_y)
    if judul_y:
        va.axis_title.text_frame.text = judul_y
    ca = ch.category_axis
    ca.has_major_gridlines = False
    ca.format.line.color.rgb = LINE
    ca.tick_labels.font.size = Pt(9.5)
    ca.tick_labels.font.color.rgb = MUTED
    return ch


def chart_donat(s, x, y, w, h, kategori, nilai, warna):
    data = CategoryChartData()
    data.categories = kategori
    data.add_series("porsi", nilai)
    gf = s.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(x), Inches(y), Inches(w), Inches(h), data)
    ch = gf.chart
    ch.has_title = False
    ch.has_legend = True
    ch.legend.position = XL_LEGEND_POSITION.BOTTOM
    ch.legend.include_in_layout = False
    ch.legend.font.size = Pt(10)
    ch.legend.font.color.rgb = MUTED
    plot = ch.plots[0]
    for i in range(len(nilai)):
        pt = plot.series[0].points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = warna[i % len(warna)]
        pt.format.line.color.rgb = CARD
        pt.format.line.width = Pt(2)
    return ch


def tabel(s, x, y, w, h, header, baris, lebar=None, size=10.5):
    rows, cols = len(baris) + 1, len(header)
    shp = s.shapes.add_table(rows, cols, Inches(x), Inches(y), Inches(w), Inches(h))
    tbl = shp.table
    if lebar:
        for i, lebar_ in enumerate(lebar):
            tbl.columns[i].width = Inches(lebar_)
    for j, h_ in enumerate(header):
        c = tbl.cell(0, j)
        c.fill.solid(); c.fill.fore_color.rgb = RGBColor(0x1D, 0x2A, 0x45)
        tf = c.text_frame
        tf.paragraphs[0].alignment = PP_ALIGN.LEFT
        r = tf.paragraphs[0].add_run(); r.text = h_
        r.font.size = Pt(9.5); r.font.bold = True; r.font.color.rgb = MUTED; r.font.name = FONT
        c.margin_left = c.margin_right = Inches(0.1)
        c.vertical_anchor = MSO_ANCHOR.MIDDLE
    for i, baris_ in enumerate(baris, 1):
        for j, val in enumerate(baris_):
            c = tbl.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = CARD if i % 2 else RGBColor(0x11, 0x19, 0x2B)
            c.margin_left = c.margin_right = Inches(0.1)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = c.text_frame
            tf.paragraphs[0].alignment = PP_ALIGN.LEFT
            r = tf.paragraphs[0].add_run(); r.text = str(val)
            r.font.size = Pt(size); r.font.color.rgb = WHITE; r.font.name = FONT
    return tbl


def catatan(s, isi):
    s.notes_slide.notes_text_frame.text = isi


# =====================================================================
# 01 — COVER
# =====================================================================
s = slide_baru("fade")
aksen = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.18), H)
aksen.fill.solid(); aksen.fill.fore_color.rgb = YELLOW; aksen.line.fill.background()

teks(s, 0.9, 1.15, 6, 0.3, "STRATEGI SISTEM  ·  2026", 11, True, YELLOW)
teks(s, 0.9, 1.65, 11.5, 1.1, "Asisten Data", 62, True, WHITE)
teks(s, 0.9, 3.05, 10.6, 1.0,
     "Sistem operasi branding berbasis AI —\ndari data tersebar menjadi keputusan terukur.",
     21, False, RGBColor(0xC7, 0xD2, 0xE4), spasi=1.15)

for i, (angka, label) in enumerate([("3.521", "toko"), ("114.859", "baris penjualan"),
                                   ("1.829", "invoice"), ("1.285", "PO")]):
    x = 0.9 + i * 2.85
    kotak(s, x, 4.55, 2.55, 1.05)
    teks(s, x + 0.2, 4.7, 2.2, 0.45, angka, 22, True, YELLOW)
    teks(s, x + 0.2, 5.18, 2.2, 0.25, label, 10, False, MUTED)

teks(s, 0.9, 6.55, 8, 0.3, "Presentasi internal  ·  Divisi Branding", 10, False, MUTED)
nomor(s, 1)

# =====================================================================
# 02 — AGENDA
# =====================================================================
s = slide_baru("fade")
judul(s, "Agenda", "Enam hal yang akan dibahas")
agenda = [
    ("01", "Mengapa dibutuhkan", "Skala data & biaya kesalahan"),
    ("02", "Apa & modulnya", "Asisten AI + 12 dashboard"),
    ("03", "Arsitektur & alur", "Dari upload sampai keputusan"),
    ("04", "Efisiensi & nilai", "Waktu, biaya, dan risiko"),
    ("05", "Duplikasi", "Peluang, moat, dan kesiapan"),
    ("06", "Roadmap", "Lima fase pengembangan"),
]
for i, (no, nama, sub) in enumerate(agenda):
    x = 0.7 + (i % 2) * 6.15
    y = 1.75 + (i // 2) * 1.65
    kotak(s, x, y, 5.85, 1.35)
    teks(s, x + 0.25, y + 0.28, 0.8, 0.6, no, 26, True, YELLOW)
    teks(s, x + 1.05, y + 0.25, 4.5, 0.4, nama, 16, True, WHITE)
    teks(s, x + 1.05, y + 0.72, 4.5, 0.3, sub, 11, False, MUTED)
footer(s); nomor(s, 2)
catatan(s, "Agenda: alasan kebutuhan, isi aplikasi, arsitektur, efisiensi, duplikasi, roadmap.")

# =====================================================================
# 03 — MENGAPA: SKALA DATA
# =====================================================================
s = slide_baru("fade")
judul(s, "Mengapa", "Skala data sudah di luar kemampuan Excel",
      "Data operasional branding tersebar di puluhan file dengan format berbeda.")

for i, (label, nilai, sub, warna) in enumerate([
        ("Master toko", "3.521", "375 toko online", CYAN),
        ("Penjualan", "114.859", "baris IMEI / 4 bulan", GREEN),
        ("Invoice", "1.829", "unik · Rp 30,6 M", AMBER),
        ("PO", "1.285", "Rp 11,4 M", VIOLET)]):
    kpi(s, 0.7 + i * 3.05, 1.75, 2.85, 1.2, label, nilai, sub, warna)

teks(s, 0.7, 3.28, 7.4, 0.3, "VOLUME DATA (RIBU BARIS)", 9.5, True, MUTED)
chart_batang(s, 0.7, 3.55, 7.4, 3.2,
             ["Toko", "KV", "Invoice", "PO", "POSM"],
             {"ribu baris": [3.5, 1.9, 1.8, 1.3, 1.3]},
             [CYAN], fmt='0.0', gap=55)

kotak(s, 8.45, 3.35, 4.15, 3.4, CARD)
teks(s, 8.7, 3.55, 3.7, 0.3, "IMPLIKASI", 10, True, YELLOW)
poin = [
    "Rekap manual butuh berhari-hari",
    "Format antar-periode berbeda",
    "1.589 invoice muncul ganda",
    "101 toko KV tanpa master",
    "188 toko penjualan tak ada di master",
]
for i, p in enumerate(poin):
    teks(s, 8.7, 3.95 + i * 0.5, 3.7, 0.42, "•  " + p, 10.5, False, RGBColor(0xC7, 0xD2, 0xE4))
footer(s); nomor(s, 3)
catatan(s, "Tekankan: 114.859 baris penjualan tidak mungkin difilter seri-SPU secara manual.")

# =====================================================================
# 04 — BIAYA KESALAHAN
# =====================================================================
s = slide_baru("push")
judul(s, "Risiko", "Kesalahan rekap berubah menjadi kerugian",
      "Dua contoh nyata dari proses yang berjalan sebelum sistem ini.")

# kartu invoice
kotak(s, 0.7, 1.8, 6.0, 3.0)
teks(s, 1.0, 1.98, 5.4, 0.3, "OUTSTANDING INVOICE", 10, True, RED)
teks(s, 1.0, 2.3, 2.6, 0.45, "Terbaca", 10, False, MUTED)
teks(s, 1.0, 2.6, 3.2, 0.8, "Rp 8,93 M", 33, True, RGBColor(0xF8, 0x71, 0x71))
teks(s, 1.0, 3.55, 2.6, 0.45, "Setelah dedupe + kolom 'set'", 10, False, MUTED)
teks(s, 1.0, 3.85, 3.2, 0.8, "Rp 1,44 M", 33, True, GREEN)
teks(s, 4.4, 2.95, 2.0, 0.6, "selisih\n± Rp 7,49 M", 13, True, YELLOW, PP_ALIGN.CENTER)
teks(s, 4.4, 3.9, 2.0, 0.5, "6× lebih besar", 11, False, MUTED, PP_ALIGN.CENTER)

# kartu POSM
kotak(s, 6.95, 1.8, 5.65, 3.0)
teks(s, 7.25, 1.98, 5.0, 0.3, "CAPAIAN INSTALASI POSM", 10, True, AMBER)
teks(s, 7.25, 2.3, 2.4, 0.45, "Rekap Excel", 10, False, MUTED)
teks(s, 7.25, 2.6, 2.6, 0.8, "903", 33, True, RGBColor(0xF8, 0x71, 0x71))
teks(s, 7.25, 3.55, 2.4, 0.45, "Toko unik di target", 10, False, MUTED)
teks(s, 7.25, 3.85, 2.6, 0.8, "878", 33, True, GREEN)
teks(s, 9.9, 2.95, 2.4, 0.6, "25 toko\nganda / luar target", 13, True, YELLOW, PP_ALIGN.CENTER)
teks(s, 9.9, 3.9, 2.4, 0.5, "+ 10 baris GS duplikat", 11, False, MUTED, PP_ALIGN.CENTER)

kotak(s, 0.7, 5.15, 11.9, 1.3, RGBColor(0x2A, 0x22, 0x0C), RGBColor(0x6B, 0x53, 0x12))
teks(s, 1.0, 5.35, 11.3, 0.9,
     "Setiap angka yang salah menjadi keputusan yang salah: kelebihan produksi, "
     "pembayaran berlebih, atau denda yang tidak tertagih.",
     14, True, RGBColor(0xFF, 0xE7, 0xA3))
footer(s); nomor(s, 4)
catatan(s, "Ceritakan: invoice 8,93 M vs 1,44 M karena sheet NOT PAYMENT dianggap belum bayar.")

# =====================================================================
# 05 — APA ITU APLIKASI
# =====================================================================
s = slide_baru("fade")
judul(s, "Definisi", "Satu database, dua cara pakai",
      "Asisten AI untuk bertanya, dashboard untuk bekerja sehari-hari.")

kotak(s, 0.7, 1.85, 5.9, 3.9, CARD)
teks(s, 1.0, 2.05, 5.2, 0.35, "ASISTEN AI", 11, True, CYAN)
teks(s, 1.0, 2.45, 5.2, 0.7, "Tanya Data", 24, True, WHITE)
for i, t in enumerate([
        "Pertanyaan bahasa natural → SQL",
        "Jawaban + grafik + peta otomatis",
        "Tetap read-only, aman untuk data",
        "Fallback offline saat AI gangguan",
]):
    teks(s, 1.0, 3.25 + i * 0.55, 5.2, 0.45, "✓  " + t, 11.5, False, RGBColor(0xC7, 0xD2, 0xE4))

kotak(s, 6.75, 1.85, 5.85, 3.9, CARD)
teks(s, 7.05, 2.05, 5.2, 0.35, "DASHBOARD OPERASIONAL", 11, True, YELLOW)
teks(s, 7.05, 2.45, 5.2, 0.7, "12 modul siap pakai", 24, True, WHITE)
for i, t in enumerate([
        "POSM, KV, gudang, aset, promotor",
        "Budget, PO, invoice, quotation",
        "Pengajuan & approval area",
        "Audit foto AI + galeri bukti",
]):
    teks(s, 7.05, 3.25 + i * 0.55, 5.2, 0.45, "✓  " + t, 11.5, False, RGBColor(0xC7, 0xD2, 0xE4))

teks(s, 0.7, 6.05, 11.9, 0.5,
     "Keduanya membaca database yang sama — tidak ada versi angka yang berbeda.",
     13, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 5)
catatan(s, "Aplikasi bukan sekadar chatbot; chatbot adalah salah satu pintu masuk.")

# =====================================================================
# 06 — MODUL
# =====================================================================
s = slide_baru("fade")
judul(s, "Isi Aplikasi", "Dua belas modul yang sudah berjalan")
modul = [
    ("◆", "Tanya Data", "Chat AI + grafik + peta", CYAN),
    ("▤", "Audit Foto", "Skor kepatuhan display", GREEN),
    ("▧", "Galeri Foto", "Bukti audit per toko", GREEN),
    ("⌂", "Portal Area", "Pengajuan & prioritas", YELLOW),
    ("◎", "Peta Aset", "Sebaran toko & gudang", VIOLET),
    ("▥", "Data KV", "Seri R15/R16/C100", CYAN),
    ("▣", "Gudang Inti", "Stok realtime & mutasi", AMBER),
    ("Σ", "Rekap Biaya", "PO per jenis/vendor", AMBER),
    ("Rp", "Budget", "PO vs invoice & YoY", RED),
    ("▦", "POSM Monitor", "Capaian & denda ABM", VIOLET),
    ("◆", "Launch Planner", "Target toko produk baru", YELLOW),
    ("⚙", "Panel Admin", "Approval & user", MUTED),
]
for i, (ikon, nama, sub, warna) in enumerate(modul):
    kol = i % 4
    bar = i // 4
    x = 0.7 + kol * 3.05
    y = 1.75 + bar * 1.55
    kotak(s, x, y, 2.85, 1.3)
    teks(s, x + 0.18, y + 0.14, 0.5, 0.4, ikon, 15, True, warna)
    teks(s, x + 0.18, y + 0.5, 2.5, 0.3, nama, 12.5, True, WHITE)
    teks(s, x + 0.18, y + 0.82, 2.5, 0.3, sub, 9.5, False, MUTED)
footer(s); nomor(s, 6)
catatan(s, "Sebutkan modul yang paling sering dipakai: POSM, budget, launch planner, tanya data.")

# =====================================================================
# 07 — ARSITEKTUR
# =====================================================================
s = slide_baru("fade")
judul(s, "Arsitektur", "Lima lapis dari file sampai keputusan")
lapis = [
    ("SUMBER DATA", "Excel · PDF · foto · input portal", CYAN),
    ("ETL / IMPORTER", "validasi header · dedupe · mapping kategori", VIOLET),
    ("DATABASE", "SQLite: master toko, POSM, KV, gudang, penjualan, PO/invoice", GREEN),
    ("BACKEND + AI", "routing · sesi · hitung · SQL read-only · narasi", YELLOW),
    ("FRONTEND", "dashboard · grafik · peta · export Excel", AMBER),
]
y = 1.7
for i, (nama, ket, warna) in enumerate(lapis):
    kotak(s, 0.9, y, 8.3, 0.82, CARD)
    b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.9), Inches(y), Inches(0.07), Inches(0.82))
    b.adjustments[0] = 0.5; b.fill.solid(); b.fill.fore_color.rgb = warna; b.line.fill.background()
    teks(s, 1.15, y + 0.13, 2.6, 0.3, nama, 10.5, True, warna)
    teks(s, 3.75, y + 0.13, 5.2, 0.5, ket, 10, False, RGBColor(0xC7, 0xD2, 0xE4))
    if i < len(lapis) - 1:
        panah(s, 4.95, y + 0.84, 0.22, 0.16, LINE)
    y += 1.0

kotak(s, 9.55, 1.7, 3.05, 3.3, CARD)
teks(s, 9.8, 1.9, 2.6, 0.3, "PRINSIP", 10, True, YELLOW)
for i, t in enumerate([
        "Satu file database",
        "AI hanya boleh SELECT",
        "Upload admin-only",
        "Data tidak keluar sistem",
]):
    teks(s, 9.8, 2.3 + i * 0.6, 2.55, 0.5, "•  " + t, 10, False, RGBColor(0xC7, 0xD2, 0xE4))

teks(s, 9.55, 5.25, 3.05, 0.9,
     "Tanpa dependensi berat:\nPython stdlib + SQLite.", 11, True, MUTED)
footer(s); nomor(s, 7)
catatan(s, "Lima lapis: sumber, ETL, database, backend+AI, frontend.")

# =====================================================================
# 08 — ALUR KUNCI
# =====================================================================
s = slide_baru("fade")
judul(s, "Alur", "Tiga proses utama yang menyatukan sistem")
alur = [
    ("CHAT AI", ["Pertanyaan", "Deteksi intent", "Susun SQL", "Validasi & eksekusi", "Jawab + grafik"], CYAN),
    ("UPLOAD DATA", ["Pilih file", "Validasi header", "Simpan asli", "Parse & dedupe", "Dashboard update"], YELLOW),
    ("PENGAJUAN", ["Area ajukan", "Skor prioritas", "Cek stok gudang", "Approval admin", "PO / suplai"], GREEN),
]
y = 2.0
for nama, langkah, warna in alur:
    teks(s, 0.7, y + 0.2, 1.9, 0.3, nama, 10, True, warna)
    for i, l in enumerate(langkah):
        x = 2.55 + i * 2.12
        sh = s.shapes.add_shape(MSO_SHAPE.CHEVRON, Inches(x), Inches(y), Inches(2.0), Inches(0.7))
        sh.fill.solid(); sh.fill.fore_color.rgb = RGBColor(0x1B, 0x27, 0x3F)
        sh.line.color.rgb = warna; sh.line.width = Pt(0.75)
        tf = sh.text_frame
        tf.margin_left = tf.margin_right = 0
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
        r = p.add_run(); r.text = l; r.font.size = Pt(9.5); r.font.bold = True
        r.font.color.rgb = WHITE; r.font.name = FONT
    y += 1.55
teks(s, 0.7, 6.35, 11.9, 0.4,
     "Setiap langkah tercatat: file asli, waktu, dan hasil hitung dapat ditelusuri.",
     11.5, False, MUTED, PP_ALIGN.CENTER)
footer(s); nomor(s, 8)
catatan(s, "Alur chat, upload, dan pengajuan — tunjukkan bahwa semuanya berujung ke database yang sama.")

# =====================================================================
# 09 — KELEBIHAN
# =====================================================================
s = slide_baru("fade")
judul(s, "Kelebihan", "Yang membuat sistem ini layak dipertahankan")
lebih = [
    ("Satu sumber kebenaran", "Data terhubung: toko ↔ penjualan ↔ POSM ↔ gudang ↔ biaya", GREEN),
    ("Bahasa natural", "Tidak perlu paham SQL untuk mendapat jawaban", CYAN),
    ("Otomatisasi rekap", "Dedupe, denda, status invoice, capaian POSM", YELLOW),
    ("Upload mandiri", "Admin memperbarui data tanpa deploy ulang", VIOLET),
    ("Visual konsisten", "Tema seragam, grafik gradasi, peta interaktif", AMBER),
    ("Murah & ringan", "VPS Rp 200–600 rb/bulan, data milik sendiri", GREEN),
]
for i, (nama, ket, warna) in enumerate(lebih):
    x = 0.7 + (i % 3) * 4.05
    y = 1.8 + (i // 3) * 2.25
    kotak(s, x, y, 3.8, 1.95)
    lingk = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 0.25), Inches(y + 0.25), Inches(0.42), Inches(0.42))
    lingk.fill.solid(); lingk.fill.fore_color.rgb = warna; lingk.line.fill.background()
    teks(s, x + 0.25, y + 0.31, 0.42, 0.3, "✓", 12, True, RGBColor(0x0A, 0x10, 0x1E), PP_ALIGN.CENTER)
    teks(s, x + 0.8, y + 0.27, 2.8, 0.4, nama, 13, True, WHITE)
    teks(s, x + 0.25, y + 0.95, 3.3, 0.8, ket, 10, False, MUTED)
footer(s); nomor(s, 9)
catatan(s, "Enam kelebihan utama; yang paling menonjol adalah satu sumber kebenaran.")

# =====================================================================
# 10 — KEKURANGAN
# =====================================================================
s = slide_baru("fade")
judul(s, "Keterbatasan", "Yang masih perlu diperbaiki (jujur)")
kurang = [
    ("SQLite satu file", "Belum ideal untuk banyak pengguna menulis bersamaan", RED),
    ("Upload memblokir", "File 26 MB diproses 1–2 menit di request", AMBER),
    ("Ketergantungan AI", "Gemini free tier bisa 503; SQL rumit bisa salah", AMBER),
    ("Kualitas data sumber", "Format berubah; channel toko tidak ada di master", RED),
    ("Keamanan dasar", "Belum 2FA, audit log, dan RBAC per region", AMBER),
    ("Skalabilitas", "Ratusan ribu baris oke; jutaan baris melambat", AMBER),
]
for i, (nama, ket, warna) in enumerate(kurang):
    x = 0.7 + (i % 3) * 4.05
    y = 1.8 + (i // 3) * 2.25
    kotak(s, x, y, 3.8, 1.95)
    teks(s, x + 0.25, y + 0.22, 0.5, 0.4, "!", 20, True, warna)
    teks(s, x + 0.8, y + 0.25, 2.8, 0.4, nama, 12.5, True, WHITE)
    teks(s, x + 0.25, y + 0.95, 3.3, 0.85, ket, 10, False, MUTED)
footer(s); nomor(s, 10)
catatan(s, "Sebutkan keterbatasan agar kredibel; masing-masing punya solusi di roadmap.")

# =====================================================================
# 11 — LANDASAN
# =====================================================================
s = slide_baru("fade")
judul(s, "Landasan", "Lima alasan kebutuhan ini sah")
pilar = [
    ("▦", "Operasional", "3.521 toko, 114.859 baris, 12 modul data", CYAN),
    ("Rp", "Ekonomi", "Potensi salah invoice Rp 7,49 M", RED),
    ("⚡", "Kecepatan", "Target launch: hari → menit", YELLOW),
    ("◉", "SDM", "Analis berhenti jadi helpdesk data", GREEN),
    ("◆", "Teknologi", "LLM & vision kini murah dan layak", VIOLET),
]
for i, (ikon, nama, ket, warna) in enumerate(pilar):
    x = 0.7 + i * 2.45
    kotak(s, x, 1.9, 2.25, 3.4)
    teks(s, x + 0.2, 2.1, 1.85, 0.5, ikon, 22, True, warna)
    teks(s, x + 0.2, 2.75, 1.85, 0.4, nama, 13, True, WHITE)
    teks(s, x + 0.2, 3.25, 1.85, 1.8, ket, 9.5, False, MUTED)
teks(s, 0.7, 5.6, 11.9, 0.8,
     "Kebutuhan bukan karena tren AI, tetapi karena volume, risiko, dan kecepatan keputusan.",
     13, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 11)
catatan(s, "Lima pilar: operasional, ekonomi, kecepatan, SDM, teknologi.")

# =====================================================================
# 12 — EFISIENSI WAKTU
# =====================================================================
s = slide_baru("fade")
judul(s, "Efisiensi", "Penghematan waktu per proses",
      "Estimasi berdasarkan alur kerja aktual; perlu time-study formal untuk validasi.")
chart_batang(s, 0.7, 1.85, 7.7, 4.3,
             ["Rekap POSM", "Invoice vs PO", "Target launch", "Buat PO", "Tanya ad-hoc", "Cek stok"],
             {"penghematan (%)": [95, 97, 98, 90, 98, 96]},
             [GREEN], fmt='0"%"', gap=55)
kotak(s, 8.65, 1.85, 4.0, 4.3, CARD)
teks(s, 8.9, 2.05, 3.5, 0.3, "SEBELUM → SESUDAH", 10, True, YELLOW)
baris = [
    ("Rekap POSM", "2–3 hari", "10 menit"),
    ("Invoice vs PO", "1–2 hari", "15 menit"),
    ("Target launch", "1–2 hari", "3 menit"),
    ("Buat PO", "45 menit", "4 menit"),
    ("Tanya ad-hoc", "20 menit", "20 detik"),
]
for i, (a, b, c) in enumerate(baris):
    y = 2.45 + i * 0.68
    teks(s, 8.9, y, 1.5, 0.3, a, 9.5, False, MUTED)
    teks(s, 10.4, y, 1.0, 0.3, b, 9.5, True, RGBColor(0xF8, 0x71, 0x71))
    teks(s, 11.45, y, 0.3, 0.3, "→", 9.5, False, MUTED)
    teks(s, 11.8, y, 0.9, 0.3, c, 9.5, True, GREEN)
teks(s, 0.7, 6.35, 11.9, 0.4,
     "Total estimasi penghematan: 60–100 jam analis per bulan.",
     12.5, True, WHITE, PP_ALIGN.CENTER)
footer(s); nomor(s, 12)
catatan(s, "Angka penghematan adalah estimasi; jangan klaim sebagai hasil pengukuran resmi.")

# =====================================================================
# 13 — EFISIENSI FINANSIAL
# =====================================================================
s = slide_baru("fade")
judul(s, "Nilai", "Biaya sistem versus manfaat",
      "Ilustrasi bulanan dalam Rp juta (angka risiko bersifat potensi, bukan realisasi).")
chart_batang(s, 0.7, 1.9, 7.6, 4.2,
             ["Biaya sistem", "Nilai waktu", "Risiko dicegah"],
             {"Rp juta": [0.65, 10.5, 50]},
             [CYAN], fmt='#,##0.0', gap=80, warna_titik=[CYAN, GREEN, YELLOW])
kotak(s, 8.55, 1.9, 4.1, 4.2, CARD)
teks(s, 8.8, 2.1, 3.6, 0.3, "RASIO MANFAAT / BIAYA", 10, True, YELLOW)
teks(s, 8.8, 2.5, 3.6, 0.9, "10–30×", 44, True, GREEN)
teks(s, 8.8, 3.5, 3.6, 1.9,
     "Bahkan tanpa menghitung risiko, penghematan waktu analis sudah "
     "jauh melebihi biaya VPS dan AI.", 11, False, RGBColor(0xC7, 0xD2, 0xE4))
teks(s, 8.8, 5.3, 3.6, 0.5, "Break-even < 1 bulan", 12, True, WHITE)
footer(s); nomor(s, 13)
catatan(s, "Bedakan biaya nyata (VPS/AI) dengan manfaat (waktu) dan potensi risiko.")

# =====================================================================
# 14 — DUPLIKASI
# =====================================================================
s = slide_baru("fade")
judul(s, "Duplikasi", "Mudah ditiru secara teknis, sulit ditiru secara data")
tabel(s, 0.7, 1.85, 7.4, 3.6,
      ["Aspek", "Tingkat kemudahan", "Alasan"],
      [["Teknologi", "Mudah", "Python, SQLite, HTML/JS, API LLM umum"],
       ["Logika bisnis", "Mudah", "Aturan denda, skor, filter bisa ditulis ulang"],
       ["Data historis", "Sulit", "3.521 toko, 1.285 PO, 114.859 penjualan"],
       ["Pengetahuan domain", "Sulit", "Skema POSM, channel, harga vendor"],
       ["Kebiasaan operasional", "Sulit", "Siapa upload, kapan, bagaimana approval"]],
      lebar=[2.0, 1.9, 3.5])

kotak(s, 8.45, 1.85, 4.2, 1.55, RGBColor(0x0F, 0x2A, 0x1C), RGBColor(0x1E, 0x5B, 0x3A))
teks(s, 8.7, 2.05, 3.7, 0.3, "WAKTU KLONING MVP", 9.5, True, GREEN)
teks(s, 8.7, 2.35, 3.7, 0.6, "1–3 bulan", 24, True, WHITE)
teks(s, 8.7, 2.95, 3.7, 0.3, "dengan 1–2 developer", 9.5, False, MUTED)

kotak(s, 8.45, 3.55, 4.2, 1.9, CARD)
teks(s, 8.7, 3.72, 3.7, 0.3, "CATATAN HUKUM", 9.5, True, AMBER)
teks(s, 8.7, 4.02, 3.7, 1.3,
     "Kode milik perusahaan. Data toko, promotor, dan harga vendor tidak boleh dibawa.",
     10, False, RGBColor(0xC7, 0xD2, 0xE4))

teks(s, 0.7, 5.8, 11.9, 0.6,
     "Moat sebenarnya: data historis, pengetahuan domain, dan disiplin operasional — bukan kodenya.",
     12.5, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 14)
catatan(s, "Tekankan aspek legal: jangan memindahkan data antar perusahaan.")

# =====================================================================
# 15 — YANG PERLU DIBENAHI
# =====================================================================
s = slide_baru("fade")
judul(s, "Kesiapan", "Enam area yang perlu dibenahi jika diduplikasi")
area = [
    ("Arsitektur", "PostgreSQL, job queue, object storage, Docker + CI/CD", CYAN),
    ("Keamanan", "SSO/2FA, RBAC per region, audit log, enkripsi", RED),
    ("Konfigurasi", "Schema mapper, master adaptif, aturan configurable", YELLOW),
    ("Kualitas data", "Preview, rollback, deteksi duplikat, data lineage", GREEN),
    ("AI", "Abstraksi provider, prompt per tenant, evaluasi akurasi", VIOLET),
    ("Operasional", "Monitoring, backup teruji, SLA, test otomatis", AMBER),
]
for i, (nama, ket, warna) in enumerate(area):
    x = 0.7 + (i % 3) * 4.05
    y = 1.85 + (i // 3) * 2.1
    kotak(s, x, y, 3.8, 1.8)
    teks(s, x + 0.25, y + 0.2, 3.3, 0.35, nama, 13, True, warna)
    teks(s, x + 0.25, y + 0.72, 3.3, 0.9, ket, 10, False, MUTED)
footer(s); nomor(s, 15)
catatan(s, "Enam area ini yang membedakan alat internal dengan produk siap jual.")

# =====================================================================
# 16 — ROADMAP
# =====================================================================
s = slide_baru("push")
judul(s, "Roadmap", "Lima fase pengembangan")
fase = [
    ("F0", "0–1 bln", "Stabilkan", ["Upload queue", "Backup + audit log", "2FA & HTTPS"], RED),
    ("F1", "1–3 bln", "Percepat", ["Notifikasi approval", "Mobile layout", "Rekonsiliasi invoice"], AMBER),
    ("F2", "3–6 bln", "Sambungkan", ["ERP & GS", "SSO", "WhatsApp bot"], YELLOW),
    ("F3", "6–12 bln", "Cerdaskan", ["Forecast penjualan", "ROI per toko", "Deteksi anomali"], GREEN),
    ("F4", "12–24 bln", "Platformkan", ["Multi-tenant", "Data warehouse", "BI & optimasi"], CYAN),
]
garis = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.9), Inches(2.55), Inches(11.5), Inches(0.03))
garis.fill.solid(); garis.fill.fore_color.rgb = LINE; garis.line.fill.background()

for i, (kode, waktu, nama, isi, warna) in enumerate(fase):
    x = 0.75 + i * 2.45
    ling = s.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x + 1.02), Inches(2.44), Inches(0.26), Inches(0.26))
    ling.fill.solid(); ling.fill.fore_color.rgb = warna; ling.line.color.rgb = BG1; ling.line.width = Pt(2)
    teks(s, x + 0.1, 1.9, 2.2, 0.35, f"{kode} · {waktu}", 10, True, warna, PP_ALIGN.CENTER)
    teks(s, x + 0.1, 2.95, 2.2, 0.4, nama, 15, True, WHITE, PP_ALIGN.CENTER)
    for j, t in enumerate(isi):
        teks(s, x + 0.15, 3.5 + j * 0.45, 2.15, 0.4, "• " + t, 9.5, False, MUTED, PP_ALIGN.CENTER)

kotak(s, 0.75, 5.55, 11.75, 0.95, RGBColor(0x2A, 0x22, 0x0C), RGBColor(0x6B, 0x53, 0x12))
teks(s, 1.0, 5.75, 11.3, 0.6,
     "Tiga langkah pertama: (1) upload queue + validasi, (2) backup & audit log, "
     "(3) notifikasi approval — murah, cepat, dampak langsung.", 12, True, RGBColor(0xFF, 0xE7, 0xA3))
footer(s); nomor(s, 16)
catatan(s, "Fokus fase 0–1 dulu; integrasi dan prediksi menyusul.")

# =====================================================================
# 17 — PRIORITAS
# =====================================================================
s = slide_baru("fade")
judul(s, "Prioritas", "Dampak versus usaha")
# kuadran
kotak(s, 1.45, 1.9, 5.1, 2.2, RGBColor(0x0F, 0x24, 0x1A), RGBColor(0x1E, 0x5B, 0x3A))
kotak(s, 6.75, 1.9, 5.1, 2.2, RGBColor(0x2A, 0x22, 0x0C), RGBColor(0x6B, 0x53, 0x12))
kotak(s, 1.45, 4.35, 5.1, 1.9, RGBColor(0x0D, 0x16, 0x26))
kotak(s, 6.75, 4.35, 5.1, 1.9, RGBColor(0x0D, 0x16, 0x26))

teks(s, 1.65, 2.02, 4.7, 0.3, "DAMPAK TINGGI · USAHA RENDAH", 9, True, GREEN)
for i, nama in enumerate(["Upload queue + validasi", "Backup & audit log", "Template Excel baku"]):
    teks(s, 1.65, 2.45 + i * 0.5, 4.7, 0.4, "●  " + nama, 10.5, True, WHITE)

teks(s, 6.95, 2.02, 4.7, 0.3, "DAMPAK TINGGI · USAHA TINGGI", 9, True, AMBER)
for i, nama in enumerate(["Integrasi ERP & GS", "Forecast penjualan & ROI", "SSO perusahaan"]):
    teks(s, 6.95, 2.45 + i * 0.5, 4.7, 0.4, "●  " + nama, 10.5, True, WHITE)

teks(s, 1.65, 4.47, 4.7, 0.3, "DAMPAK RENDAH · USAHA RENDAH", 9, True, MUTED)
for i, nama in enumerate(["Ganti tema visual", "Ekspor PDF laporan"]):
    teks(s, 1.65, 4.85 + i * 0.45, 4.7, 0.4, "•  " + nama, 10, False, RGBColor(0x8C, 0x9B, 0xB3))

teks(s, 6.95, 4.47, 4.7, 0.3, "DAMPAK RENDAH · USAHA TINGGI", 9, True, MUTED)
for i, nama in enumerate(["Aplikasi mobile native", "Marketplace modul"]):
    teks(s, 6.95, 4.85 + i * 0.45, 4.7, 0.4, "•  " + nama, 10, False, RGBColor(0x8C, 0x9B, 0xB3))

teks(s, 0.7, 6.35, 11.9, 0.35,
     "Mulai dari kiri atas: murah, cepat, dan langsung terasa.",
     11, True, YELLOW, PP_ALIGN.CENTER)
footer(s); nomor(s, 17)
catatan(s, "Quick win ada di kiri atas: murah, cepat, langsung terasa.")

# =====================================================================
# 18 — MATURITY
# =====================================================================
s = slide_baru("fade")
judul(s, "Kematangan", "Posisi sekarang dan target 12 bulan")
level = [
    ("1", "Reporting", "Rekap & dashboard", True),
    ("2", "Diagnostic", "Analisis selisih", True),
    ("3", "Predictive", "Forecast permintaan", False),
    ("4", "Prescriptive", "Rekomendasi alokasi", False),
    ("5", "Autonomous", "Proses otomatis", False),
]
for i, (no, nama, ket, sudah) in enumerate(level):
    x = 0.55 + i * 2.5
    tinggi = 2.0 + i * 0.62
    y = 6.05 - tinggi
    warna = GREEN if sudah else (YELLOW if no in ("3", "4") else MUTED)
    kotak(s, x, y, 2.2, tinggi, CARD if sudah else RGBColor(0x10, 0x18, 0x29))
    teks(s, x + 0.2, y + 0.15, 1.8, 0.4, no, 20, True, warna)
    teks(s, x + 0.2, y + 0.6, 1.8, 0.3, nama, 11, True, WHITE)
    teks(s, x + 0.2, y + 0.9, 1.8, 0.4, ket, 8.5, False, MUTED)
    if sudah:
        teks(s, x + 0.2, y + tinggi - 0.35, 1.8, 0.25, "SUDAH", 8, True, GREEN)
    elif no in ("3", "4"):
        teks(s, x + 0.2, y + tinggi - 0.35, 1.8, 0.25, "TARGET", 8, True, YELLOW)
teks(s, 0.55, 6.15, 11.9, 0.4,
     "Level 4 realistis dalam 12 bulan; level 5 hanya untuk proses berisiko rendah.",
     11.5, False, MUTED, PP_ALIGN.CENTER)
footer(s); nomor(s, 18)
catatan(s, "Level 1–2 sudah; 3–4 target 12 bulan; 5 opsional dan terbatas.")

# =====================================================================
# 19 — KPI & RISIKO
# =====================================================================
s = slide_baru("fade")
judul(s, "Pengukuran", "KPI keberhasilan dan risiko yang dijaga")
kotak(s, 0.7, 1.8, 5.8, 4.6, CARD)
teks(s, 1.0, 2.0, 5.2, 0.3, "KPI", 10.5, True, YELLOW)
kpi_list = [
    ("Waktu", "jam rekap/bulan, lead time pengajuan"),
    ("Akurasi", "selisih rekap, invoice ganda, stok negatif"),
    ("Operasional", "coverage audit, POSM tepat waktu"),
    ("Finansial", "budget variance, outstanding aging"),
    ("Adopsi", "pengguna aktif, upload/bulan"),
    ("AI", "akurasi jawaban, biaya per pertanyaan"),
]
for i, (a, b) in enumerate(kpi_list):
    y = 2.45 + i * 0.62
    teks(s, 1.0, y, 1.5, 0.3, a, 10, True, WHITE)
    teks(s, 2.55, y, 3.7, 0.45, b, 9.5, False, MUTED)

kotak(s, 6.8, 1.8, 5.8, 4.6, CARD)
teks(s, 7.1, 2.0, 5.2, 0.3, "RISIKO", 10.5, True, RED)
risiko = [
    ("Kualitas data", "fitur terbaik gagal tanpa upload disiplin"),
    ("Ketergantungan individu", "dokumentasi & pelatihan wajib"),
    ("Keamanan", "data toko, promotor, harga vendor sensitif"),
    ("Skala", "SQLite jadi hambatan saat pengguna bertambah"),
    ("Biaya AI", "pantau pemakaian, siapkan fallback"),
]
for i, (a, b) in enumerate(risiko):
    y = 2.45 + i * 0.72
    teks(s, 7.1, y, 1.9, 0.3, a, 10, True, WHITE)
    teks(s, 9.05, y, 3.4, 0.5, b, 9.5, False, MUTED)
footer(s); nomor(s, 19)
catatan(s, "Tanpa KPI, efisiensi hanya klaim. Tanpa mitigasi risiko, sistem rapuh.")

# =====================================================================
# 20 — PENUTUP
# =====================================================================
s = slide_baru("fade")
teks(s, 0.9, 1.3, 11.5, 0.3, "LANGKAH BERIKUTNYA", 11, True, YELLOW)
teks(s, 0.9, 1.7, 11.5, 1.0, "Tiga langkah pertama", 40, True, WHITE)

langkah = [
    ("01", "Upload queue + validasi", "Hilangkan rasa sakit harian", CYAN),
    ("02", "Backup & audit log", "Amankan data dan akuntabilitas", GREEN),
    ("03", "Notifikasi approval", "Percepat keputusan area", YELLOW),
]
for i, (no, nama, ket, warna) in enumerate(langkah):
    x = 0.9 + i * 4.0
    kotak(s, x, 3.0, 3.7, 1.8)
    teks(s, x + 0.25, 3.15, 0.8, 0.5, no, 22, True, warna)
    teks(s, x + 0.25, 3.7, 3.2, 0.4, nama, 13, True, WHITE)
    teks(s, x + 0.25, 4.15, 3.2, 0.5, ket, 10, False, MUTED)

teks(s, 0.9, 5.35, 11.5, 0.6, "Terima kasih", 34, True, WHITE)
teks(s, 0.9, 6.0, 11.5, 0.4,
     "Asisten Data · Sistem operasi branding berbasis AI", 12, False, MUTED)
footer(s); nomor(s, 20)
catatan(s, "Tutup dengan tiga langkah dan ajakan diskusi anggaran/tim.")

prs.save("presentasi_asisten_data.pptx")
print("slide:", len(prs.slides.__iter__.__self__._sldIdLst))
print("selesai: presentasi_asisten_data.pptx")
