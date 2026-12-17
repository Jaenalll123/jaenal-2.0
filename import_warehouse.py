"""ETL stok gudang inti -> `warehouse`, `warehouse_stok`, `gs_stock`.

Sumber: ASSET_POP_WAREHOUSE_ALL_AREA_AKG-REPORT_UPDATE.xlsx
Sheet gudang: WH.SERANG, WH.BOGOR, WH.ROXY-JNW, WH.BEKASI, WH.BANDUNG.
Tiap sheet berisi daftar barang + qty + kondisi, plus koordinat gudang
(latitude/longitude) di bagian atas.

Jalankan:
    python import_warehouse.py
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(
    r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT"
    r"\ASSET_POP_WAREHOUSE_ALL_AREA_AKG-REPORT_UPDATE.xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"

SHEETS = {
    "WH.SERANG": ("WH-SRG", "Gudang Serang", "Serang"),
    "WH.BOGOR": ("WH-BGR", "Gudang Bogor", "Bogor"),
    "WH.ROXY-JNW": ("WH-RXY", "Gudang Roxy JNW", "Jakarta Utara"),
    "WH.BEKASI": ("WH-BKS", "Gudang Bekasi", "Bekasi"),
    "WH.BANDUNG": ("WH-BDG", "Gudang Bandung", "Bandung"),
}

KATEGORI = [
    ("MEJA", "Meja & Demotable"),
    ("TABLE", "Meja & Demotable"),
    ("SHOWCASE", "Showcase"),
    ("LIGHTBOX", "Lightbox"),
    ("NEON", "Neonbox"),
    ("BILLBOARD", "Billboard"),
    ("TENTCARD", "Tentcard"),
    ("STAND", "Stand & Display"),
    ("DUMMY", "Dummy & Packaging"),
    ("BALON", "Balon & Outdoor"),
    ("TENDA", "Balon & Outdoor"),
    ("ALARM", "Alarm & Security"),
    ("LOGO", "Logo & Signage"),
    ("AKRILIK", "Akrilik"),
    ("ACRYLIC", "Akrilik"),
]


def clean(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    if s.lower() in ("", "nan", "none", "-"):
        return None
    return re.sub(r"\s+", " ", s)


def angka(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def kategori_barang(nama: str) -> str:
    n = nama.upper()
    for kunci, label in KATEGORI:
        if kunci in n:
            return label
    return "Lainnya"


def cari_koordinat(rows) -> tuple[float | None, float | None]:
    """Ambil pasangan (lat, lon) dari 6 baris teratas."""
    nilai: list[float] = []
    for row in rows[:6]:
        for cell in row:
            v = angka(cell)
            if v is None:
                continue
            if -11 < v < 6:          # latitude Indonesia
                nilai.append(v)
            elif 95 < v < 141:       # longitude Indonesia
                nilai.append(v)
    lat = next((v for v in nilai if v < 0), None)
    lon = next((v for v in nilai if v > 90), None)
    return lat, lon


def baca_gudang(ws, kode: str, nama: str, kota: str) -> tuple[dict, list[dict]]:
    rows = list(ws.iter_rows(min_row=1, max_row=min(ws.max_row, 400), values_only=True))
    lat, lon = cari_koordinat(rows)

    header_idx = None
    for i, row in enumerate(rows):
        teks = [str(c or "").strip().upper() for c in row]
        if "NAMA BARANG" in teks:
            header_idx = i
            break
    if header_idx is None:
        return {"kode": kode, "nama": nama, "kota": kota, "lat": lat, "lon": lon,
                "alamat": None}, []

    header = [str(c or "").strip().upper() for c in rows[header_idx]]
    i_nama = header.index("NAMA BARANG")
    i_qty = next((j for j, h in enumerate(header) if "QTY" in h), i_nama + 1)
    i_kon = next((j for j, h in enumerate(header) if "CONDITION" in h or "KONDISI" in h), i_nama + 2)

    items: list[dict] = []
    for row in rows[header_idx + 1:]:
        nama_barang = clean(row[i_nama]) if i_nama < len(row) else None
        if not nama_barang or nama_barang.upper() in ("NAMA BARANG",):
            continue
        qty = angka(row[i_qty]) if i_qty < len(row) else None
        if qty is None and not nama_barang:
            continue
        kondisi = clean(row[i_kon]) if i_kon < len(row) else None
        items.append({
            "warehouse_kode": kode,
            "nama_barang": nama_barang,
            "qty": int(qty or 0),
            "kondisi": (kondisi or "BAIK").upper(),
            "kategori": kategori_barang(nama_barang),
        })

    return {"kode": kode, "nama": nama, "kota": kota, "lat": lat, "lon": lon,
            "alamat": None}, items


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor stok gudang inti")
    ap.add_argument("--xlsx", default=str(DEFAULT_XLSX))
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    src = Path(args.xlsx)
    if not src.exists():
        raise SystemExit(f"File tidak ditemukan: {src}")
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    print(f"Membaca {src.name} …")
    wb = openpyxl.load_workbook(src, data_only=True)

    warehouses: list[dict] = []
    stok: list[dict] = []
    for sheet, (kode, nama, kota) in SHEETS.items():
        if sheet not in wb.sheetnames:
            continue
        info, items = baca_gudang(wb[sheet], kode, nama, kota)
        warehouses.append(info)
        stok.extend(items)
        print(f"  {sheet:14s} {len(items):3d} item | lat={info['lat']} lon={info['lon']}")

    # GS STOCK (stok pusat) sebagai pembanding
    gs: list[dict] = []
    if "GS STOCK" in wb.sheetnames:
        ws = wb["GS STOCK"]
        for row in ws.iter_rows(min_row=3, values_only=True):
            nama_barang = clean(row[1]) if len(row) > 1 else None
            if not nama_barang:
                continue
            gs.append({
                "nama_barang": nama_barang,
                "stores": angka(row[2]),
                "stok": angka(row[3]),
            })
    wb.close()

    conn = sqlite3.connect(db_path)
    sekarang = datetime.now().isoformat(timespec="seconds")

    conn.execute("DROP TABLE IF EXISTS warehouse")
    conn.execute("""
        CREATE TABLE warehouse (
            kode TEXT PRIMARY KEY, nama TEXT, kota TEXT, alamat TEXT,
            latitude REAL, longitude REAL, updated_at TEXT
        )""")
    conn.executemany(
        "INSERT INTO warehouse (kode, nama, kota, alamat, latitude, longitude, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        [(w["kode"], w["nama"], w["kota"], w["alamat"], w["lat"], w["lon"], sekarang)
         for w in warehouses])

    conn.execute("DROP TABLE IF EXISTS warehouse_stok")
    conn.execute("""
        CREATE TABLE warehouse_stok (
            id INTEGER PRIMARY KEY, warehouse_kode TEXT, nama_barang TEXT,
            qty INTEGER, kondisi TEXT, kategori TEXT, updated_at TEXT
        )""")
    conn.executemany(
        "INSERT INTO warehouse_stok (warehouse_kode, nama_barang, qty, kondisi, kategori, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        [(s["warehouse_kode"], s["nama_barang"], s["qty"], s["kondisi"], s["kategori"], sekarang)
         for s in stok])

    conn.execute("DROP TABLE IF EXISTS warehouse_mutasi")
    conn.execute("""
        CREATE TABLE warehouse_mutasi (
            id INTEGER PRIMARY KEY, tanggal TEXT, warehouse_kode TEXT, store_code TEXT,
            nama_barang TEXT, qty INTEGER, jenis TEXT, keterangan TEXT
        )""")

    conn.execute("DROP TABLE IF EXISTS gs_stock")
    conn.execute("""
        CREATE TABLE gs_stock (
            id INTEGER PRIMARY KEY, nama_barang TEXT, stores REAL, stok REAL
        )""")
    conn.executemany(
        "INSERT INTO gs_stock (nama_barang, stores, stok) VALUES (?, ?, ?)",
        [(g["nama_barang"], g["stores"], g["stok"]) for g in gs])

    for stmt in [
        "CREATE INDEX idx_wh_stok_wh ON warehouse_stok(warehouse_kode)",
        "CREATE INDEX idx_wh_stok_nama ON warehouse_stok(nama_barang)",
        "CREATE INDEX idx_mutasi_wh ON warehouse_mutasi(warehouse_kode)",
    ]:
        conn.execute(stmt)

    # jarak gudang -> centroid region toko (untuk rekomendasi via chat/SQL)
    from math import asin, cos, radians, sin, sqrt

    def jarak(lat1, lon1, lat2, lon2):
        if None in (lat1, lon1, lat2, lon2):
            return None
        dlat, dlon = radians(lat2 - lat1), radians(lon2 - lon1)
        a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
        return round(2 * 6371 * asin(sqrt(a)), 1)

    conn.execute("DROP TABLE IF EXISTS gudang_jarak")
    conn.execute("""
        CREATE TABLE gudang_jarak (
            region_canonical TEXT, warehouse_kode TEXT, jarak_km REAL
        )""")
    if conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='toko'").fetchone()[0]:
        centroid = conn.execute(
            "SELECT region_canonical, AVG(latitude), AVG(longitude) FROM toko "
            "WHERE region_canonical IS NOT NULL AND latitude IS NOT NULL "
            "GROUP BY region_canonical").fetchall()
        pasangan = []
        for region, lat, lon in centroid:
            for w in warehouses:
                d = jarak(lat, lon, w["lat"], w["lon"])
                if d is not None:
                    pasangan.append((region, w["kode"], d))
        conn.executemany(
            "INSERT INTO gudang_jarak (region_canonical, warehouse_kode, jarak_km) VALUES (?, ?, ?)",
            pasangan)
        print(f"  jarak gudang-region: {len(pasangan)} baris")

    conn.commit()

    total = conn.execute("SELECT COUNT(*), SUM(qty) FROM warehouse_stok").fetchone()
    print(f"\nTabel warehouse       : {len(warehouses)} gudang")
    print(f"Tabel warehouse_stok  : {total[0]:,} baris · {total[1]:,} unit")
    print(f"Tabel gs_stock        : {len(gs):,} baris")
    for r in conn.execute(
            "SELECT w.nama, COUNT(s.id), SUM(s.qty) FROM warehouse w "
            "LEFT JOIN warehouse_stok s ON s.warehouse_kode = w.kode GROUP BY w.kode ORDER BY w.nama"):
        print(f"  {r[0]:22s} {r[1]:3d} item · {int(r[2] or 0):5d} unit")
    conn.close()


if __name__ == "__main__":
    main()
