"""Generator file Purchase Order (xlsx) mengikuti format PO internal.

Dipakai oleh server: GET /api/po/<id>/xlsx
Bisa juga manual:
    python buat_po.py --id 1
"""

from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "data" / "aset_branding.db"
OUT = BASE_DIR / "laporan"

TEBAL = Font(bold=True)
JUDUL = Font(bold=True, size=16)
KECIL = Font(size=9)
GARIS = Side(style="thin", color="999999")
KOTAK = Border(left=GARIS, right=GARIS, top=GARIS, bottom=GARIS)
ABU = PatternFill("solid", fgColor="F2F2F2")
RP = '#,##0'


def _ambil(po_id: int) -> dict | None:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM po WHERE id = ?", (po_id,)).fetchone()
    conn.close()
    if not row:
        return None
    data = dict(row)
    try:
        data["items"] = json.loads(data.get("items") or "[]")
    except json.JSONDecodeError:
        data["items"] = []
    return data


def buat(po: dict, out: Path) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = "PO"

    lebar = {"A": 3, "B": 6, "C": 3, "D": 24, "E": 26, "F": 28,
             "G": 9, "H": 9, "I": 9, "J": 7, "K": 11, "L": 4, "M": 14}
    for kol, w in lebar.items():
        ws.column_dimensions[kol].width = w

    ws.merge_cells("A3:M3")
    ws["A3"] = "Purchase Order"
    ws["A3"].font = JUDUL
    ws["A3"].alignment = Alignment(horizontal="center")

    ws["B6"] = "PO No"
    ws["C6"] = ":"
    ws["D6"] = po.get("nomor") or "-"
    ws["J6"] = "Date of order"
    ws["K6"] = ":"
    ws["L6"] = (po.get("tanggal") or "")[:10]
    for sel in ("B6", "J6"):
        ws[sel].font = TEBAL

    ws["B8"] = "Vendor"
    ws["C8"] = ":"
    ws["D8"] = po.get("vendor") or "-"
    ws["J8"] = "Ship To"
    ws["K8"] = ":"
    ws["L8"] = "PT ARIS KEEP GOING\nASG TOWER, 10TH FLOOR"
    ws["L8"].alignment = Alignment(wrap_text=True, vertical="top")

    ws["B11"] = "Store"
    ws["C11"] = ":"
    ws["D11"] = f"{po.get('store_name') or '-'} ({po.get('store_code') or '-'})"
    ws["J11"] = "Phone"
    ws["K11"] = ":"
    ws["L11"] = "DIMAS - 082218965253"
    for sel in ("B8", "B11", "J8", "J11"):
        ws[sel].font = TEBAL

    # header tabel
    ws.merge_cells("B15:B16")
    ws["B15"] = "No."
    ws.merge_cells("D15:D16")
    ws["D15"] = "STORE NAME"
    ws.merge_cells("E15:E16")
    ws["E15"] = "DESCRIPTION"
    ws.merge_cells("F15:F16")
    ws["F15"] = "MATERIAL"
    ws.merge_cells("G15:I15")
    ws["G15"] = "SIZE"
    ws["G16"] = "LEBAR (M)"
    ws["H16"] = "TINGGI (M)"
    ws["I16"] = "M2"
    ws.merge_cells("J15:J16")
    ws["J15"] = "QTY.\nUNIT"
    ws.merge_cells("K15:L16")
    ws["K15"] = "UNIT PRICE - Per-M2\n(IDR)"
    ws.merge_cells("M15:M16")
    ws["M15"] = "AMOUNT\n(IDR)"
    for baris in (15, 16):
        for kol in range(2, 14):
            c = ws.cell(row=baris, column=kol)
            c.font = TEBAL
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.fill = ABU
            c.border = KOTAK

    items = po.get("items") or []
    total = float(po.get("total") or 0)
    baris = 17
    if items:
        for i, it in enumerate(items, start=1):
            nama = str(it.get("nama") or "-")[:80]
            harga = float(it.get("harga") or 0)
            qty = float(it.get("qty") or 1)
            ws.cell(row=baris, column=2, value=i)
            ws.cell(row=baris, column=4, value=po.get("store_name") or "-")
            ws.cell(row=baris, column=5, value=nama)
            ws.cell(row=baris, column=6, value="-")
            ws.cell(row=baris, column=10, value=qty)
            ws.cell(row=baris, column=11, value=harga).number_format = RP
            ws.cell(row=baris, column=13, value=harga * qty).number_format = RP
            for kol in range(2, 14):
                ws.cell(row=baris, column=kol).border = KOTAK
                ws.cell(row=baris, column=kol).alignment = Alignment(
                    wrap_text=kol in (4, 5, 6), vertical="top")
            baris += 1
    else:
        ws.cell(row=baris, column=2, value=1)
        ws.cell(row=baris, column=4, value=po.get("store_name") or "-")
        ws.cell(row=baris, column=5, value=(po.get("deskripsi") or "Pekerjaan")[:120])
        ws.cell(row=baris, column=6, value="-")
        ws.cell(row=baris, column=10, value=1)
        ws.cell(row=baris, column=11, value=total).number_format = RP
        ws.cell(row=baris, column=13, value=total).number_format = RP
        for kol in range(2, 14):
            ws.cell(row=baris, column=kol).border = KOTAK
        baris += 1

    # TOTAL baris = DPP / nilai pekerjaan
    total = float(po.get("total") or 0)
    pkp = int(po.get("pkp") or 0)
    ppn = float(po.get("ppn") or 0)
    pph23 = float(po.get("pph23") or 0)
    dpp = float(po.get("dpp") or 0)
    if dpp <= 0:
        dpp = round(total - ppn, 0) if pkp else total
    bayar = float(po.get("total_bayar") or 0) or round(total - pph23, 0)

    ws.merge_cells(start_row=baris, start_column=2, end_row=baris, end_column=12)
    ws.cell(row=baris, column=2, value="TOTAL").font = TEBAL
    sel_total = ws.cell(row=baris, column=13, value=dpp)
    sel_total.number_format = RP
    sel_total.font = TEBAL
    for kol in range(2, 14):
        ws.cell(row=baris, column=kol).border = KOTAK

    baris += 2
    ringkasan = [("SUB TOTAL :", dpp, False)]
    if pkp:
        ringkasan.append((f"PPN {float(po.get('ppn_persen') or 11):.0f}% :", ppn, False))
    if pph23 > 0:
        ringkasan.append(("PPh 23 :", -pph23, False))
        ringkasan.append(("TOTAL BAYAR :", bayar, True))
    ringkasan.append(("TOTAL :", total, True))

    for label, nilai, tebal in ringkasan:
        ws.cell(row=baris, column=12, value=label).font = TEBAL if tebal else KECIL
        ws.cell(row=baris, column=12).alignment = Alignment(horizontal="right")
        c = ws.cell(row=baris, column=13, value=nilai)
        c.number_format = RP
        c.font = TEBAL if tebal else KECIL
        baris += 1

    baris += 1
    ws.cell(row=baris, column=2, value="Note : ").font = TEBAL
    ws.cell(row=baris, column=3, value=(po.get("deskripsi") or "")[:120])

    baris += 3
    ws.cell(row=baris, column=4, value="Prepared By,").font = TEBAL
    ws.cell(row=baris, column=12, value="Approved By,").font = TEBAL
    ws.cell(row=baris + 4, column=4, value="Dimas Adhipradana").font = TEBAL
    ws.cell(row=baris + 4, column=12, value="Mr.Steven").font = TEBAL

    out.parent.mkdir(parents=True, exist_ok=True)

    # ---- kop surat di bagian atas ----
    GESER = 5
    rentang = [(r.min_col, r.min_row, r.max_col, r.max_row) for r in ws.merged_cells.ranges]
    ws.insert_rows(1, GESER)
    for r in list(ws.merged_cells.ranges):
        ws.merged_cells.ranges.remove(r)
    for c1, r1, c2, r2 in rentang:
        ws.merge_cells(start_row=r1 + GESER, start_column=c1,
                       end_row=r2 + GESER, end_column=c2)

    logo = BASE_DIR / "web" / "assets" / "akg_kop.png"
    if not logo.exists():
        logo = BASE_DIR / "web" / "assets" / "akg.png"
    if logo.exists():
        try:
            gambar = XLImage(str(logo))
            ws.add_image(gambar, "A1")
        except Exception:  # noqa: BLE001
            pass

    ws.column_dimensions["L"].width = 16
    ws.row_dimensions[1].height = 30
    ws.merge_cells("D1:M1")
    ws["D1"] = "PT. ARIS KEEP GOING"
    ws["D1"].font = Font(bold=True, size=13, color="000000")
    ws["D1"].alignment = Alignment(vertical="center", horizontal="left")
    ws.merge_cells("D2:M2")
    ws["D2"] = ("ASG Tower, 10th Floor, Unit E&F, Jalan Boulevard Pantai Indah Kapuk, "
                "Kamal Muara, Kecamatan Penjaringan, Kota Adm Jakarta Utara, Provinsi DKI Jakarta")
    ws["D2"].font = Font(size=8, color="555555")
    ws["D2"].alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[2].height = 22

    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    wb.save(out)
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Buat PO xlsx dari database")
    ap.add_argument("--id", type=int, required=True)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    po = _ambil(args.id)
    if not po:
        raise SystemExit("PO tidak ditemukan.")
    out = Path(args.out) if args.out else OUT / f"PO_{po['nomor'].replace('/', '-')}.xlsx"
    hasil = buat(po, out)
    print(f"PO dibuat: {hasil}")


if __name__ == "__main__":
    main()
