"""ETL biaya produksi: harga vendor + riwayat PO.

Tabel:
  - vendor_harga     : perbandingan harga antar vendor per item (Shopsign, Neonbox, dst)
  - po_biaya         : riwayat PO 2024-2026 (production, maintenance, revisual, ...)
  - benchmark_biaya  : ringkasan statistik untuk estimasi (median/rata-rata per jenis & per material)

Jalankan:
    python import_biaya.py
"""

from __future__ import annotations

import argparse
import re
import sqlite3
import statistics
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_VENDOR = Path(
    r"D:\Ardan File\2023\November\HAND OVER DATA\ANISSYA\PAYMENT\ETC\VENDOR"
    r"\PERBANDINGAN HARGA VENDOR.xlsx"
)
DEFAULT_PO = Path(r"D:\#DIMAS\PAYMENT BRANDING\EXCEL PO (2).xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"


def clean(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    if s.lower() in ("", "nan", "none", "-", "#n/a"):
        return None
    return re.sub(r"\s+", " ", s)


def to_float(value) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).replace("Rp", "").replace(" ", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def to_date(value) -> str | None:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    s = clean(value)
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


# ---------------- vendor ----------------
def read_vendor(path: Path) -> list[dict]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Sheet1"]
    rows = list(ws.iter_rows(min_row=6, values_only=True))
    wb.close()

    out: list[dict] = []
    kategori = None
    for row in rows:
        vendor = clean(row[0])
        item = clean(row[1])
        if item:
            kategori = item
        harga = to_float(row[5])
        if not vendor or harga is None:
            continue
        out.append({
            "kategori": kategori,
            "vendor": vendor,
            "material": clean(row[2]),
            "qty": to_float(row[3]) or 1.0,
            "unit": clean(row[4]),
            "harga": harga,
            "keterangan": clean(row[6]),
        })
    return out


# ---------------- PO ----------------
def read_po(path: Path) -> list[dict]:
    wb = openpyxl.load_workbook(path, data_only=True)
    out: list[dict] = []

    for sheet, tahun in (("PO 2024", "2024"), ("PO 2025", "2025"), ("PO 2026", "2026")):
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row[2]:
                continue
            if tahun == "2024":
                tanggal = to_date(row[9])
                vendor, po_number, jenis = clean(row[0]), clean(row[1]), clean(row[2])
                deskripsi, toko, area, rsm = None, clean(row[3]), clean(row[4]), clean(row[5])
                dpp, ppn, subtotal = to_float(row[6]), to_float(row[7]), to_float(row[8])
            else:
                tanggal = to_date(row[0])
                vendor, po_number, jenis = clean(row[1]), clean(row[2]), clean(row[3])
                deskripsi, toko, area, rsm = clean(row[4]), clean(row[5]), clean(row[6]), clean(row[7])
                dpp, ppn, subtotal = to_float(row[8]), to_float(row[9]), to_float(row[10])
            if subtotal is None and dpp is not None:
                subtotal = (dpp or 0) + (ppn or 0)
            out.append({
                "tahun": tahun,
                "tanggal": tanggal,
                "vendor": vendor,
                "po_number": po_number,
                "jenis": (jenis or "").upper() or "UNKNOWN",
                "deskripsi": deskripsi,
                "toko": toko,
                "area": area,
                "rsm": rsm,
                "dpp": dpp,
                "ppn": ppn,
                "subtotal": subtotal,
                "sumber": sheet,
            })
    wb.close()
    return out


KATA_KUNCI = ["WALLBAY", "SHOWCASE", "NEON", "BILLBOARD", "SHOPSIGN", "POSM", "LAMPU",
              "STICKER", "PROPS", "TENTCARD", "BACKDROP", "STAND", "AKRILIK", "KACA"]


def kategori_material(deskripsi: str | None) -> str:
    text = (deskripsi or "").upper()
    for kata in KATA_KUNCI:
        if kata in text:
            return kata
    return "LAINNYA"


def write_db(db_path: Path, vendor: list[dict], po: list[dict]) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS vendor_harga")
    cur.execute("""
        CREATE TABLE vendor_harga (
            id INTEGER PRIMARY KEY, kategori TEXT, vendor TEXT, material TEXT,
            qty REAL, unit TEXT, harga REAL, keterangan TEXT
        )""")
    cur.executemany(
        "INSERT INTO vendor_harga (kategori, vendor, material, qty, unit, harga, keterangan) "
        "VALUES (:kategori, :vendor, :material, :qty, :unit, :harga, :keterangan)", vendor)

    cur.execute("DROP TABLE IF EXISTS po_biaya")
    cur.execute("""
        CREATE TABLE po_biaya (
            id INTEGER PRIMARY KEY, tahun TEXT, tanggal TEXT, vendor TEXT, po_number TEXT,
            jenis TEXT, deskripsi TEXT, toko TEXT, area TEXT, rsm TEXT,
            dpp REAL, ppn REAL, subtotal REAL, sumber TEXT
        )""")
    cur.executemany(
        "INSERT INTO po_biaya (tahun, tanggal, vendor, po_number, jenis, deskripsi, toko, "
        "area, rsm, dpp, ppn, subtotal, sumber) VALUES (:tahun, :tanggal, :vendor, :po_number, "
        ":jenis, :deskripsi, :toko, :area, :rsm, :dpp, :ppn, :subtotal, :sumber)", po)

    # benchmark: statistik untuk estimasi
    cur.execute("DROP TABLE IF EXISTS benchmark_biaya")
    cur.execute("""
        CREATE TABLE benchmark_biaya (
            dimensi TEXT, kunci TEXT, jumlah INTEGER,
            rata_rata REAL, median REAL, minimum REAL, maksimum REAL, total REAL
        )""")

    def simpan(dimensi: str, kunci: str, nilai: list[float]) -> None:
        if not nilai:
            return
        cur.execute(
            "INSERT INTO benchmark_biaya (dimensi, kunci, jumlah, rata_rata, median, "
            "minimum, maksimum, total) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (dimensi, kunci, len(nilai), statistics.mean(nilai), statistics.median(nilai),
             min(nilai), max(nilai), sum(nilai)))

    per_jenis: dict[str, list[float]] = defaultdict(list)
    per_material: dict[str, list[float]] = defaultdict(list)
    per_vendor: dict[str, list[float]] = defaultdict(list)
    for p in po:
        if not p["subtotal"]:
            continue
        per_jenis[p["jenis"]].append(p["subtotal"])
        per_vendor[p["vendor"] or "-"].append(p["subtotal"])
        if p["deskripsi"]:
            per_material[kategori_material(p["deskripsi"])].append(p["subtotal"])

    for jenis, nilai in per_jenis.items():
        simpan("jenis", jenis, nilai)
    for material, nilai in per_material.items():
        simpan("material", material, nilai)
    for vendor, nilai in per_vendor.items():
        simpan("vendor", vendor, nilai)

    for stmt in [
        "CREATE INDEX idx_po_tahun ON po_biaya(tahun)",
        "CREATE INDEX idx_po_jenis ON po_biaya(jenis)",
        "CREATE INDEX idx_vendor_kat ON vendor_harga(kategori)",
    ]:
        cur.execute(stmt)
    conn.commit()
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor harga vendor dan riwayat PO")
    ap.add_argument("--vendor", default=str(DEFAULT_VENDOR))
    ap.add_argument("--po", default=str(DEFAULT_PO))
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    vendor_path, po_path = Path(args.vendor), Path(args.po)
    for path in (vendor_path, po_path):
        if not path.exists():
            raise SystemExit(f"File tidak ditemukan: {path}")
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    print("Membaca harga vendor …")
    vendor = read_vendor(vendor_path)
    print(f"  {len(vendor)} baris harga ({len({v['vendor'] for v in vendor})} vendor, "
          f"{len({v['kategori'] for v in vendor})} kategori)")

    print("Membaca riwayat PO …")
    po = read_po(po_path)
    write_db(db_path, vendor, po)

    total = sum(p["subtotal"] or 0 for p in po)
    print(f"  {len(po):,} PO | total Rp {total:,.0f}".replace(",", "."))
    print("  per tahun:", dict(sorted(Counter(p["tahun"] for p in po).items())))
    print("  per jenis:", dict(Counter(p["jenis"] for p in po).most_common(5)))

    conn = sqlite3.connect(db_path)
    print("\nBenchmark (median):")
    for dimensi, kunci, median, jumlah in conn.execute(
            "SELECT dimensi, kunci, median, jumlah FROM benchmark_biaya "
            "WHERE dimensi IN ('jenis','material') ORDER BY dimensi, jumlah DESC LIMIT 12"):
        print(f"  {dimensi:9s} {kunci:12s} median Rp {median:,.0f} ({jumlah} PO)".replace(",", "."))
    conn.close()


if __name__ == "__main__":
    main()
