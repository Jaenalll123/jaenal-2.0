"""Generator laporan PowerPoint dari database aset.

Menghasilkan deck ringkas: ringkasan eksekutif, sebaran aset per region,
penjualan, showcase & biaya, audit foto, pengajuan terbaru, rekomendasi.

Jalankan:
    python buat_laporan.py
    python buat_laporan.py --out laporan/laporan_oktober.pptx
"""

from __future__ import annotations

import argparse
import sqlite3
from datetime import date
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "aset_branding.db"
OUT_DIR = BASE_DIR / "laporan"

KUNING = RGBColor(0xF4, 0xB4, 0x00)
HITAM = RGBColor(0x14, 0x16, 0x1F)
ABU = RGBColor(0x6B, 0x72, 0x80)
PUTIH = RGBColor(0xFF, 0xFF, 0xFF)


def rupiah(n: float) -> str:
    n = float(n or 0)
    if n >= 1_000_000_000:
        return f"Rp {n/1_000_000_000:.2f} M"
    if n >= 1_000_000:
        return f"Rp {n/1_000_000:.1f} jt"
    return f"Rp {n:,.0f}".replace(",", ".")


def ambil_data() -> dict:
    conn = sqlite3.connect(DB_PATH)
    q = lambda sql, p=(): conn.execute(sql, p).fetchall()

    data = {
        "toko": q("SELECT COUNT(*) FROM toko")[0][0],
        "toko_beraset": q("SELECT COUNT(DISTINCT store_code) FROM aset_branding")[0][0],
        "pengajuan": q("SELECT COUNT(*) FROM aset_branding")[0][0],
        "unit_beli": q("SELECT SUM(qty) FROM pembelian_aset")[0][0] or 0,
        "nilai_penjualan": q("SELECT SUM(nilai_penjualan) FROM analisis_toko")[0][0] or 0,
        "so": q("SELECT SUM(jumlah_so) FROM analisis_toko")[0][0] or 0,
        "toko_promotor": q("SELECT COUNT(*) FROM analisis_toko WHERE is_promotor = 1")[0][0],
        "gaji_promotor": q("SELECT SUM(gaji_promotor_bulanan) FROM analisis_toko")[0][0] or 0,
        "showcase": q("SELECT SUM(showcase) FROM showcase_demolive")[0][0] or 0,
        "biaya_showcase": q("SELECT SUM(estimasi_biaya) FROM showcase_biaya")[0][0] or 0,
        "audit": q("SELECT COUNT(*) FROM audit_foto")[0][0] if q(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='audit_foto'")[0][0] else 0,
        "audit_skor": q("SELECT AVG(skor) FROM audit_foto")[0][0] if q(
            "SELECT COUNT(*) FROM sqlite_master WHERE name='audit_foto'")[0][0] else 0,
    }

    data["region"] = q("""
        SELECT t.region_canonical,
               COUNT(*) AS toko,
               SUM(CASE WHEN a.store_code IS NOT NULL THEN 1 ELSE 0 END) AS toko_beraset,
               COALESCE(SUM(a.jml), 0) AS aset
        FROM toko t
        LEFT JOIN (SELECT store_code, COUNT(*) AS jml FROM aset_branding GROUP BY 1) a
               ON a.store_code = t.store_code
        WHERE t.region_canonical IS NOT NULL
        GROUP BY t.region_canonical
        ORDER BY aset DESC
        LIMIT 8
    """)

    data["top_toko"] = q("""
        SELECT store_name, nilai_penjualan, jumlah_so, region_canonical
        FROM analisis_toko WHERE nilai_penjualan > 0
        ORDER BY nilai_penjualan DESC LIMIT 8
    """)

    data["material"] = q("""
        SELECT retail_material, COUNT(*) n
        FROM aset_branding GROUP BY 1 ORDER BY n DESC LIMIT 8
    """)

    try:
        data["pengajuan_terbaru"] = q("""
            SELECT tanggal, store_code, store_name, jenis, estimasi_biaya, status
            FROM pengajuan ORDER BY id DESC LIMIT 6
        """)
    except sqlite3.Error:
        data["pengajuan_terbaru"] = []

    conn.close()
    return data


# ---------------- helper slide ----------------
def slide_baru(prs):
    return prs.slides.add_slide(prs.slide_layouts[6])


def judul(slide, teks: str, sub: str = "") -> None:
    box = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(12.1), Inches(0.7))
    frame = box.text_frame
    frame.word_wrap = True
    p = frame.paragraphs[0]
    p.text = teks
    p.font.size = Pt(26)
    p.font.bold = True
    p.font.color.rgb = HITAM
    if sub:
        p2 = frame.add_paragraph()
        p2.text = sub
        p2.font.size = Pt(12)
        p2.font.color.rgb = ABU
    garis = slide.shapes.add_shape(1, Inches(0.6), Inches(1.16), Inches(1.1), Inches(0.06))
    garis.fill.solid()
    garis.fill.fore_color.rgb = KUNING
    garis.line.fill.background()


def kpi_card(slide, x, y, w, h, label, nilai, catatan=""):
    card = slide.shapes.add_shape(1, Inches(x), Inches(y), Inches(w), Inches(h))
    card.fill.solid()
    card.fill.fore_color.rgb = RGBColor(0xF7, 0xF8, 0xFC)
    card.line.color.rgb = RGBColor(0xE6, 0xE8, 0xF0)
    frame = card.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = MSO_ANCHOR.TOP
    frame.margin_left = Inches(0.18)
    frame.margin_top = Inches(0.14)
    p = frame.paragraphs[0]
    p.text = label.upper()
    p.font.size = Pt(9)
    p.font.color.rgb = ABU
    p.alignment = PP_ALIGN.LEFT
    p2 = frame.add_paragraph()
    p2.text = nilai
    p2.font.size = Pt(22)
    p2.font.bold = True
    p2.font.color.rgb = HITAM
    p2.alignment = PP_ALIGN.LEFT
    p2.space_before = Pt(2)
    if catatan:
        p3 = frame.add_paragraph()
        p3.text = catatan
        p3.font.size = Pt(9)
        p3.font.color.rgb = ABU
        p3.alignment = PP_ALIGN.LEFT


def tabel(slide, header, rows, x, y, w, h, font=10):
    shape = slide.shapes.add_table(len(rows) + 1, len(header), Inches(x), Inches(y), Inches(w), Inches(h))
    table = shape.table
    for j, teks in enumerate(header):
        cell = table.cell(0, j)
        cell.text = teks
        cell.text_frame.paragraphs[0].font.size = Pt(font)
        cell.text_frame.paragraphs[0].font.bold = True
        cell.fill.solid()
        cell.fill.fore_color.rgb = RGBColor(0xF4, 0xB4, 0x00)
    for i, row in enumerate(rows, 1):
        for j, teks in enumerate(row):
            cell = table.cell(i, j)
            cell.text = str(teks)
            cell.text_frame.paragraphs[0].font.size = Pt(font)
    return table


def grafik_batang(slide, kategori, seri, judul_seri, x, y, w, h):
    data = CategoryChartData()
    data.categories = kategori
    for nama, nilai in seri.items():
        data.add_series(nama, nilai)
    chart = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), data).chart
    chart.has_legend = len(seri) > 1
    if chart.has_legend:
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
    chart.font.size = Pt(9)
    chart.has_title = False
    return chart


def buat(data: dict, out: Path) -> Path:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    # 1. cover
    s = slide_baru(prs)
    bg = s.shapes.add_shape(1, 0, 0, prs.slide_width, prs.slide_height)
    bg.fill.solid()
    bg.fill.fore_color.rgb = HITAM
    bg.line.fill.background()
    tb = s.shapes.add_textbox(Inches(0.9), Inches(2.3), Inches(11), Inches(2))
    f = tb.text_frame
    f.word_wrap = True
    p = f.paragraphs[0]
    p.text = "LAPORAN ASET & INVESTASI BRANDING"
    p.font.size = Pt(34)
    p.font.bold = True
    p.font.color.rgb = PUTIH
    p2 = f.add_paragraph()
    p2.text = f"realme Indonesia · {date.today():%d %B %Y}"
    p2.font.size = Pt(15)
    p2.font.color.rgb = RGBColor(0xF4, 0xB4, 0x00)

    # 2. ringkasan eksekutif
    s = slide_baru(prs)
    judul(s, "Ringkasan Eksekutif", "Kinerja aset, penjualan, dan investasi")
    kartu = [
        ("Total Toko", f"{data['toko']:,}".replace(",", "."), f"{data['toko_beraset']:,} punya aset".replace(",", ".")),
        ("Pengajuan Aset", f"{data['pengajuan']:,}".replace(",", "."), f"{data['unit_beli']:,.0f} unit dikirim".replace(",", ".")),
        ("Nilai Penjualan", rupiah(data["nilai_penjualan"]), f"{data['so']:,.0f} unit SO".replace(",", ".")),
        ("Toko Berpromotor", f"{data['toko_promotor']:,}".replace(",", "."), f"gaji {rupiah(data['gaji_promotor'])}/bln"),
        ("Showcase", f"{data['showcase']:,}".replace(",", "."), f"nilai {rupiah(data['biaya_showcase'])}"),
        ("Audit Foto", f"{data['audit']:,}".replace(",", "."), f"rata-rata skor {data['audit_skor'] or 0:.1f}"),
    ]
    for i, (label, nilai, catatan) in enumerate(kartu):
        kpi_card(s, 0.6 + (i % 3) * 4.1, 1.5 + (i // 3) * 1.55, 3.85, 1.35, label, nilai, catatan)

    # 3. sebaran aset per region
    s = slide_baru(prs)
    judul(s, "Sebaran Aset per Region", "Jumlah pengajuan aset dan toko yang tercakup")
    if data["region"]:
        kategori = [r[0] if len(str(r[0])) <= 16 else str(r[0])[:15] + "…" for r in data["region"]]
        grafik_batang(s, kategori, {"Aset": [r[3] for r in data["region"]]}, "Aset",
                      0.6, 1.5, 7.4, 5.3)
        tabel(s, ["Region", "Toko", "Beraset"], [(r[0], r[1], r[2]) for r in data["region"][:8]],
              8.3, 1.6, 4.4, 4.6, font=9)

    # 4. penjualan
    s = slide_baru(prs)
    judul(s, "Penjualan per Toko", "8 toko dengan nilai penjualan tertinggi")
    if data["top_toko"]:
        kategori = [r[0][:18] for r in data["top_toko"]]
        grafik_batang(s, kategori, {"Penjualan (Rp jt)": [round((r[1] or 0) / 1_000_000, 1) for r in data["top_toko"]]},
                      "Penjualan", 0.6, 1.5, 7.6, 5.3)
        tabel(s, ["Toko", "SO"], [(r[0][:22], f"{r[2]:,.0f}".replace(",", ".")) for r in data["top_toko"][:8]],
              8.5, 1.6, 4.2, 4.6, font=9)

    # 5. material terpasang
    s = slide_baru(prs)
    judul(s, "Material Paling Banyak Diajukan", "Berdasarkan jumlah pengajuan aset")
    if data["material"]:
        tabel(s, ["Material", "Pengajuan"],
              [(r[0][:60], r[1]) for r in data["material"]], 0.6, 1.6, 12.1, 4.8, font=10)

    # 6. pengajuan terbaru
    s = slide_baru(prs)
    judul(s, "Pengajuan Investment & Perbaikan Terbaru", "Dari portal tim area")
    rows = data["pengajuan_terbaru"]
    if rows:
        tabel(s, ["Tanggal", "Toko", "Jenis", "Estimasi", "Status"],
              [(str(r[0])[:10], f"{r[2][:20]} ({r[1]})", r[3], rupiah(r[4]), r[5]) for r in rows],
              0.6, 1.6, 12.1, 3.6, font=9)
    else:
        kotak = s.shapes.add_textbox(Inches(0.6), Inches(1.8), Inches(12), Inches(1))
        kotak.text_frame.text = "Belum ada pengajuan yang masuk."
        kotak.text_frame.paragraphs[0].font.size = Pt(13)
        kotak.text_frame.paragraphs[0].font.color.rgb = ABU

    # 7. rekomendasi
    s = slide_baru(prs)
    judul(s, "Rekomendasi", "Berdasarkan data yang tersedia")
    poin = [
        f"Prioritaskan audit pada toko dengan penjualan tinggi namun showcase rendah.",
        f"Evaluasi toko dengan rasio biaya showcase terhadap penjualan > 25%.",
        f"Pastikan seluruh toko berpromotor memiliki display sesuai standar C01.",
        f"Gunakan estimasi median PO (production Rp 7,4 jt · maintenance Rp 3,2 jt) untuk pengajuan baru.",
        f"Lengkapi harga material (1.202 jenis belum berharga) agar nilai aset lebih akurat.",
    ]
    tb = s.shapes.add_textbox(Inches(0.7), Inches(1.6), Inches(12), Inches(5))
    frame = tb.text_frame
    frame.word_wrap = True
    for i, teks in enumerate(poin):
        p = frame.paragraphs[0] if i == 0 else frame.add_paragraph()
        p.text = f"•  {teks}"
        p.font.size = Pt(13)
        p.space_after = Pt(10)

    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(out)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Buat laporan PPT dari database")
    ap.add_argument("--out", default=str(OUT_DIR / f"laporan_aset_{date.today():%Y%m%d}.pptx"))
    args = ap.parse_args()

    data = ambil_data()
    hasil = buat(data, Path(args.out))
    print(f"Laporan dibuat: {hasil}")
    print(f"  toko={data['toko']:,} | pengajuan={data['pengajuan']:,} | "
          f"penjualan={rupiah(data['nilai_penjualan'])} | audit={data['audit']}")


if __name__ == "__main__":
    main()
