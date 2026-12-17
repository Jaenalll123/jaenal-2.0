"""ETL log pengiriman aset/POSM -> tabel `pembelian_aset`.

Sumber: data pembelian asset.xls (log surat jalan 2023-2026).
Tabel berisi VOLUME pengiriman (qty, unit, material, area, toko).
File ini TIDAK memuat harga satuan; nilai aset dihitung setelah tabel
`harga_material` diisi (lihat buat_template_harga()).

Jalankan:
    python import_pembelian.py
"""

from __future__ import annotations

import argparse
import csv
import re
import sqlite3
from collections import Counter
from datetime import datetime
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = BASE_DIR / "data" / "_tmp" / "pembelian_asset.xlsx"
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"
TEMPLATE = BASE_DIR / "data" / "template_harga_material.csv"

# C100 adalah subset dari sheet 2026, jadi tidak diimpor ulang
SHEETS = ["Small material", "2024", "2025", "2026", "3.5 ALL", "GIFT"]

HEADER_MAP = {
    "tanggal": ["日期"],
    "area": ["区域"],
    "city": ["city"],
    "po": ["订单"],
    "surat_jalan": ["送货单"],
    "produk": ["产品明细"],
    "goods": ["goods"],
    "qty": ["数量"],
    "unit": ["规格"],
    "toko": ["门店信息"],
    "pic": ["收货人"],
    "kontak": ["contact pic", "联系方式"],
    "alamat": ["delivery address", "送货地址"],
    "logistik": ["logistics", "物流方案"],
    "estimasi": ["estimasi", "预计到货"],
    "ongkir": ["logistick price", "运费"],
    "amm": ["amm"],
    "abm": ["abm"],
    "sj_kembali": ["sj kembali"],
}


def clean(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    if s.lower() in ("", "nan", "none", "-", "nat", "#n/a"):
        return None
    return re.sub(r"\s+", " ", s)


def to_qty(value) -> float | None:
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).replace(".", "").replace(",", ".") if "," in str(value) else str(value)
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


def map_headers(ws) -> dict[str, int]:
    header = [str(c or "").replace("\n", " ").lower() for c in next(
        ws.iter_rows(min_row=1, max_row=1, values_only=True))]
    mapping: dict[str, int] = {}

    area_cols = [i for i, h in enumerate(header) if "区域" in h]
    if area_cols:
        mapping["area"] = area_cols[0]
        if len(area_cols) > 1:
            mapping["area_2"] = area_cols[1]

    for key, needles in HEADER_MAP.items():
        if key == "area":
            continue
        for i, h in enumerate(header):
            if any(n.lower() in h for n in needles):
                mapping[key] = i
                break
    return mapping


def read_sheet(ws, sumber: str) -> list[dict]:
    idx = map_headers(ws)
    out: list[dict] = []
    # sel tanggal/area/PO sering digabung -> isi dari baris sebelumnya
    last = {"tanggal": None, "area": None, "area_2": None, "city": None,
            "po": None, "surat_jalan": None}

    for row in ws.iter_rows(min_row=2, values_only=True):
        def get(key: str):
            i = idx.get(key)
            return row[i] if i is not None and i < len(row) else None

        for key in last:
            value = clean(get(key))
            if value:
                last[key] = value
            else:
                last[key] = last[key]

        tanggal = to_date(last["tanggal"])
        goods = clean(get("goods"))
        produk = clean(get("produk"))
        qty_raw = get("qty")
        # lewati baris kosong (tanggal bisa warisan, jadi cek isi barisnya)
        if not goods and not produk and qty_raw in (None, ""):
            continue

        out.append({
            "tanggal": tanggal,
            "tahun": tanggal[:4] if tanggal else None,
            "bulan": tanggal[:7] if tanggal else None,
            "area": last["area"],
            "area_2": last["area_2"],
            "city": last["city"],
            "po": last["po"],
            "surat_jalan": last["surat_jalan"],
            "produk": produk,
            "goods": goods,
            "qty": to_qty(get("qty")),
            "unit": clean(get("unit")),
            "toko": clean(get("toko")),
            "pic": clean(get("pic")),
            "kontak": clean(get("kontak")),
            "alamat": clean(get("alamat")),
            "logistik": clean(get("logistik")),
            "estimasi": clean(get("estimasi")),
            "ongkir": to_qty(get("ongkir")),
            "amm": clean(get("amm")),
            "abm": clean(get("abm")),
            "sj_kembali": clean(get("sj_kembali")),
            "sumber": sumber,
        })
    return out


def write_db(db_path: Path, rows: list[dict]) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS pembelian_aset")
    cur.execute("""
        CREATE TABLE pembelian_aset (
            id INTEGER PRIMARY KEY,
            tanggal TEXT, tahun TEXT, bulan TEXT,
            area TEXT, area_2 TEXT, city TEXT,
            po TEXT, surat_jalan TEXT,
            produk TEXT, goods TEXT, qty REAL, unit TEXT,
            toko TEXT, pic TEXT, kontak TEXT, alamat TEXT,
            logistik TEXT, estimasi TEXT, ongkir REAL,
            amm TEXT, abm TEXT, sj_kembali TEXT, sumber TEXT
        )""")
    cur.executemany(
        "INSERT INTO pembelian_aset (tanggal, tahun, bulan, area, area_2, city, po, "
        "surat_jalan, produk, goods, qty, unit, toko, pic, kontak, alamat, logistik, "
        "estimasi, ongkir, amm, abm, sj_kembali, sumber) VALUES ("
        ":tanggal, :tahun, :bulan, :area, :area_2, :city, :po, :surat_jalan, :produk, "
        ":goods, :qty, :unit, :toko, :pic, :kontak, :alamat, :logistik, :estimasi, "
        ":ongkir, :amm, :abm, :sj_kembali, :sumber)", rows)
    for stmt in [
        "CREATE INDEX idx_beli_tahun ON pembelian_aset(tahun)",
        "CREATE INDEX idx_beli_goods ON pembelian_aset(goods)",
        "CREATE INDEX idx_beli_area ON pembelian_aset(area_2)",
    ]:
        cur.execute(stmt)
    conn.commit()
    conn.close()


def buat_template_harga(db_path: Path) -> int:
    """Template harga satuan per material, agar nilai aset bisa dihitung."""
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT goods, MAX(unit) AS unit, SUM(qty) AS total_qty, COUNT(*) AS baris "
        "FROM pembelian_aset WHERE goods IS NOT NULL "
        "GROUP BY goods ORDER BY total_qty DESC"
    ).fetchall()
    conn.close()

    with TEMPLATE.open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["goods", "unit", "total_qty", "jumlah_baris", "harga_satuan"])
        for row in rows:
            writer.writerow([row[0], row[1], row[2], row[3], ""])
    return len(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor log pengiriman aset/POSM")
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
    rows: list[dict] = []
    for name in SHEETS:
        if name not in wb.sheetnames:
            continue
        part = read_sheet(wb[name], name)
        rows.extend(part)
        print(f"  {name:16s} {len(part):5d} baris")
    wb.close()

    write_db(db_path, rows)
    jumlah = buat_template_harga(db_path)

    per_tahun = Counter(r["tahun"] for r in rows if r["tahun"])
    total_qty = sum(r["qty"] or 0 for r in rows)
    print(f"\nTabel pembelian_aset : {len(rows):,} baris")
    print(f"  total qty       : {total_qty:,.0f}")
    print(f"  per tahun       : {dict(sorted(per_tahun.items()))}")
    print(f"  material unik   : {jumlah:,}")
    print(f"\nTemplate harga  : {TEMPLATE}")
    print("  Isi kolom harga_satuan, lalu jalankan: python hitung_nilai_aset.py")


if __name__ == "__main__":
    main()
