"""ETL budget branding: master PO + master invoice.

Sumber:
  - EXCEL PO_master.xlsx            (sheet PO 2024/2025/2026)
  - PLANNING INVOICE in 2025_master (ALL DONE PAYMENT, NOT PAYMENT)

Jalankan:
    python import_budget.py
"""

from __future__ import annotations

import io
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_PO = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\EXCEL PO_master.xlsx")
DEFAULT_INV = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\PLANNING INVOICE in 2025_master.xlsx")
DB = BASE_DIR / "data" / "aset_branding.db"

KATEGORI = [
    ("PRODUCTION", "Production"),
    ("MAINTENANCE", "Maintenance"),
    ("POSM", "POSM"),
    ("BILLBOARD", "Billboard"),
    ("NEON", "Neonbox"),
    ("LIGHTBOX", "Lightbox"),
    ("WALLSTICKER", "Wallsticker"),
    ("SHOPSIGN", "Shopsign"),
    ("TRANSPORT", "Transport"),
    ("INSTALL", "Instalasi"),
    ("FABRIC", "Fabric"),
    ("REKLAME", "Reklame"),
]


def bersih(v) -> str | None:
    if v is None:
        return None
    s = str(v).replace("\xa0", " ").strip()
    return s or None


def angka(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("Rp", "").replace(" ", "").strip()
    if not s:
        return 0.0
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def tanggal(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    s = str(v).strip()
    for pola in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y",
                 "%d-%b-%y", "%d-%b-%Y", "%d %b %Y"):
        try:
            return datetime.strptime(s[:19], pola).date().isoformat()
        except ValueError:
            continue
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return None


def kategori(teks: str | None) -> str:
    t = (teks or "").upper()
    for kunci, label in KATEGORI:
        if kunci in t:
            return label
    return "Lainnya"


def _peta(header: list[str], kunci: dict[str, tuple[str, ...]]) -> dict[str, int]:
    hasil = {}
    for nama, calon in kunci.items():
        for i, h in enumerate(header):
            hu = (h or "").strip().lower()
            if any(c == hu or c in hu for c in calon):
                hasil[nama] = i
                break
    return hasil


def baca_po(wb) -> list[dict]:
    data = []
    for sheet in wb.sheetnames:
        if not re.match(r"^PO\s*20\d{2}$", sheet.strip(), re.I):
            continue
        ws = wb[sheet]
        rows = list(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 2000), values_only=True))
        hi = next((i for i, r in enumerate(rows[:10])
                   if any("po number" in str(c or "").lower() for c in r)), None)
        if hi is None:
            continue
        header = [str(c or "") for c in rows[hi]]
        kol = _peta(header, {
            "vendor": ("vendor name", "vendor"), "nomor": ("po number",),
            "deskripsi": ("descripton", "description", "notes"),
            "toko": ("store name",), "area": ("area",), "rsm": ("rsm",),
            "dpp": ("dpp",), "ppn": ("ppn (11%)", "ppn"), "total": ("subtotal",),
            "tanggal": ("po date", "create a po date"),
        })
        if "nomor" not in kol:
            continue
        for r in rows[hi + 1:]:
            nomor = bersih(r[kol["nomor"]]) if kol["nomor"] < len(r) else None
            if not nomor or not re.search(r"PO[.\s]", nomor, re.I):
                continue
            ambil = lambda k: r[kol[k]] if k in kol and kol[k] < len(r) else None
            tgl = tanggal(ambil("tanggal"))
            tahun = int(tgl[:4]) if tgl else int(re.search(r"(20\d{2})", sheet).group(1))
            data.append({
                "vendor": bersih(ambil("vendor")),
                "nomor": nomor,
                "deskripsi": bersih(ambil("deskripsi")),
                "kategori": kategori(bersih(ambil("deskripsi"))),
                "toko": bersih(ambil("toko")),
                "area": bersih(ambil("area")),
                "rsm": bersih(ambil("rsm")),
                "dpp": angka(ambil("dpp")),
                "ppn": angka(ambil("ppn")),
                "total": angka(ambil("total")) or angka(ambil("dpp")),
                "tanggal": tgl,
                "tahun": tahun,
                "bulan": int(tgl[5:7]) if tgl else None,
            })
    return data


def _status_set(nilai: str | None, default: str) -> str:
    v = (nilai or "").upper()
    if "NOT YET" in v or "BELUM" in v:
        return "BELUM"
    if "ALREADY" in v or "SUDAH" in v or "BAYAR" in v or "PAID" in v:
        return "LUNAS"
    return default


def baca_invoice(wb) -> list[dict]:
    """Baca invoice; status diambil dari kolom 'set', duplikat antar-sheet digabung."""
    data: dict[str, dict] = {}
    for sheet, default in (("ALL DONE PAYMENT", "LUNAS"), ("NOT PAYMENT", "BELUM")):
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        rows = list(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 4000), values_only=True))
        hi = next((i for i, r in enumerate(rows[:10])
                   if any("no.invoice" in str(c or "").lower().replace(" ", "") for c in r)), None)
        if hi is None:
            continue
        header = [str(c or "") for c in rows[hi]]
        kol = _peta(header, {
            "vendor": ("vendor",), "area": ("area",), "deskripsi": ("description",),
            "faktur": ("no.faktur pajak",), "invoice": ("no.invoice",),
            "tanggal": ("invoice date", "date received invoice"),
            "dpp": ("dpp",), "ppn": ("ppn 11%", "ppn"), "total": ("grand total",),
            "set": ("set",),
        })
        if "invoice" not in kol:
            continue
        for r in rows[hi + 1:]:
            no = bersih(r[kol["invoice"]]) if kol["invoice"] < len(r) else None
            if not no:
                continue
            ambil = lambda k: r[kol[k]] if k in kol and kol[k] < len(r) else None
            status = _status_set(bersih(ambil("set")),
                                 "LUNAS" if sheet == "ALL DONE PAYMENT" else "BELUM")
            tgl = tanggal(ambil("tanggal"))
            catatan = {
                "vendor": bersih(ambil("vendor")),
                "area": bersih(ambil("area")),
                "deskripsi": bersih(ambil("deskripsi")),
                "no_faktur": bersih(ambil("faktur")),
                "no_invoice": no,
                "tanggal": tgl,
                "dpp": angka(ambil("dpp")),
                "ppn": angka(ambil("ppn")),
                "total": angka(ambil("total")),
                "status": status,
                "tahun": int(tgl[:4]) if tgl else None,
                "bulan": int(tgl[5:7]) if tgl else None,
            }
            # NOT PAYMENT lebih baru -> menimpa data sheet ALL DONE PAYMENT
            if no in data and sheet == "ALL DONE PAYMENT":
                continue
            data[no] = catatan
    return list(data.values())


def simpan_po(conn, data: list[dict]) -> dict:
    conn.execute("DROP TABLE IF EXISTS budget_po")
    conn.execute("""CREATE TABLE budget_po (
        id INTEGER PRIMARY KEY, vendor TEXT, nomor TEXT, deskripsi TEXT, kategori TEXT,
        toko TEXT, area TEXT, rsm TEXT, dpp REAL, ppn REAL, total REAL,
        tanggal TEXT, tahun INTEGER, bulan INTEGER)""")
    conn.executemany(
        "INSERT INTO budget_po (vendor, nomor, deskripsi, kategori, toko, area, rsm, "
        "dpp, ppn, total, tanggal, tahun, bulan) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(d["vendor"], d["nomor"], d["deskripsi"], d["kategori"], d["toko"], d["area"],
          d["rsm"], d["dpp"], d["ppn"], d["total"], d["tanggal"], d["tahun"], d["bulan"])
         for d in data])
    conn.commit()
    return {"baris": len(data), "total": sum(d["total"] for d in data)}


def simpan_invoice(conn, data: list[dict]) -> dict:
    conn.execute("DROP TABLE IF EXISTS budget_invoice")
    conn.execute("""CREATE TABLE budget_invoice (
        id INTEGER PRIMARY KEY, vendor TEXT, area TEXT, deskripsi TEXT, no_faktur TEXT,
        no_invoice TEXT, tanggal TEXT, dpp REAL, ppn REAL, total REAL, status TEXT,
        tahun INTEGER, bulan INTEGER)""")
    conn.executemany(
        "INSERT INTO budget_invoice (vendor, area, deskripsi, no_faktur, no_invoice, tanggal, "
        "dpp, ppn, total, status, tahun, bulan) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [(d["vendor"], d["area"], d["deskripsi"], d["no_faktur"], d["no_invoice"], d["tanggal"],
          d["dpp"], d["ppn"], d["total"], d["status"], d["tahun"], d["bulan"]) for d in data])
    conn.commit()
    lunas = sum(d["total"] for d in data if d["status"] == "LUNAS")
    belum = sum(d["total"] for d in data if d["status"] == "BELUM")
    return {"baris": len(data), "lunas": lunas, "belum": belum}


def impor_file(po_path: Path | None, inv_path: Path | None, db: Path) -> dict:
    hasil = {}
    conn = sqlite3.connect(db)
    if po_path and po_path.exists():
        wb = openpyxl.load_workbook(po_path, read_only=True, data_only=True)
        try:
            hasil["po"] = simpan_po(conn, baca_po(wb))
        finally:
            wb.close()
    if inv_path and inv_path.exists():
        wb = openpyxl.load_workbook(inv_path, read_only=True, data_only=True)
        try:
            hasil["invoice"] = simpan_invoice(conn, baca_invoice(wb))
        finally:
            wb.close()
    conn.close()
    return hasil


def impor_bytes(jenis: str, data: bytes, db: Path) -> dict:
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        isi = baca_po(wb) if jenis == "po" else baca_invoice(wb)
    finally:
        wb.close()
    if not isi:
        raise ValueError("Tidak ada baris data yang terbaca. Periksa sheet/kolom file.")
    conn = sqlite3.connect(db)
    hasil = simpan_po(conn, isi) if jenis == "po" else simpan_invoice(conn, isi)
    conn.close()
    return hasil


def main() -> None:
    hasil = impor_file(DEFAULT_PO, DEFAULT_INV, DB)
    print("PO      :", hasil.get("po"))
    print("Invoice :", hasil.get("invoice"))


if __name__ == "__main__":
    main()
