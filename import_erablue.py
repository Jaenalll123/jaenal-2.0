"""ETL rekap Erablue (wallbay & demo table) + SIS 3.5 -> SQLite.

Sumber: REKAP ALL SIS 3.5 DAN ERABLUE WALLBAY DAN TABLE ERABLUE JANUARI-NOVEMBER.xlsx
Tabel yang dibuat:
  - erablue_instalasi : pemasangan wallbay / demo table per toko Erablue
  - sis_35            : pengadaan material SIS 3.5 per toko (per material)

Tidak menghapus tabel lain di database.

Jalankan:
    python import_erablue.py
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
    r"D:\#DIMAS\DATA REQUEST POP DAN POSM\PRODUKSI MEJA ERABLUE"
    r"\REKAP ALL SIS 3.5 DAN ERABLUE WALLBAY DAN TABLE ERABLUE JANUARI-NOVEMBER.xlsx"
)
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"

MONTHS = {
    "JANUARY": "01", "FEBRUARY": "02", "MARCH": "03", "APRIL": "04",
    "MAY": "05", "JUNE": "06", "JULY": "07", "AUGUST": "08",
    "SEPTEMBER": "09", "OCTOBER": "10", "NOVEMBER": "11", "DECEMBER": "12",
    "JANUARI": "01", "FEBRUARI": "02", "MARET": "03", "MEI": "05",
    "AGUSTUS": "08", "OKTOBER": "10", "DESEMBER": "12",
}


def text(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    if s.lower() in ("", "nan", "none", "#n/a", "-", "nat"):
        return None
    return re.sub(r"\s+", " ", s)


def to_int(value) -> int | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return int(round(value))
    digits = re.sub(r"[^\d]", "", str(value))
    return int(digits) if digits else None


def to_float(value) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).replace("\xa0", "").replace(" ", "")
    s = s.replace("Rp", "").replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def to_date(value) -> str | None:
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d")
    s = text(value)
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s[:19], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return None


def month_from(value, date_str: str | None) -> str | None:
    if date_str:
        return date_str[:7]
    s = (text(value) or "").upper()
    match = re.match(r"([A-Z]+)\s*'?(\d{2,4})", s)
    if not match:
        return None
    name, year = match.group(1), match.group(2)
    mm = MONTHS.get(name)
    if not mm:
        return None
    yy = year if len(year) == 4 else ("20" + year)
    return f"{yy}-{mm}"


def find_header(ws, must_contain: str, scan: int = 12) -> int | None:
    for i, row in enumerate(ws.iter_rows(min_row=1, max_row=scan, values_only=True), 1):
        joined = " ".join(str(c or "") for c in row).lower()
        if must_contain in joined:
            return i
    return None


def read_erablue_rekap(wb) -> list[dict]:
    ws = wb["REKAP ERABLUE"]
    out = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        store_code = text(row[0])
        if not store_code:
            continue
        done = to_date(row[3])
        out.append({
            "store_code": store_code,
            "store_name": text(row[2]),
            "so": text(row[1]),
            "region": None,
            "done_date": done,
            "month": month_from(row[4], done),
            "wallbay": to_int(row[5]) or 0,
            "table_qty": to_int(row[6]) or 0,
            "cost": to_int(row[7]),
            "status": text(row[8]),
            "material": None,
            "sumber": "REKAP ERABLUE",
        })
    return out


def read_erablue_monthly(wb, sheet: str) -> list[dict]:
    """Sheet juli / september: format berbeda, dipakai untuk melengkapi."""
    if sheet not in wb.sheetnames:
        return []
    ws = wb[sheet]
    header_row = find_header(ws, "store code")
    if not header_row:
        return []

    headers = [text(c) or "" for c in next(ws.iter_rows(min_row=header_row, max_row=header_row, values_only=True))]
    idx = {h.lower(): i for i, h in enumerate(headers)}

    def pick(*names: str) -> int | None:
        for n in names:
            for key, i in idx.items():
                if n in key:
                    return i
        return None

    i_code = pick("store code")
    i_name = pick("store name")
    i_done = pick("done date")
    i_wall = pick("wallbay")
    i_table = pick("table")
    i_cost = pick("subtotal cost")
    i_region = pick("region")
    i_material = pick("material")

    out = []
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        if idx.get("store name") is not None and (len(row) <= i_name or not text(row[i_name])):
            continue
        done = to_date(row[i_done]) if i_done is not None else None
        out.append({
            "store_code": text(row[i_code]) if i_code is not None else None,
            "store_name": text(row[i_name]) if i_name is not None else None,
            "so": None,
            "region": text(row[i_region]) if i_region is not None else None,
            "done_date": done,
            "month": month_from(None, done),
            "wallbay": to_int(row[i_wall]) if i_wall is not None else 0,
            "table_qty": to_int(row[i_table]) if i_table is not None else 0,
            "cost": to_int(row[i_cost]) if i_cost is not None else None,
            "status": "DONE",
            "material": text(row[i_material]) if i_material is not None else None,
            "sumber": sheet,
        })
    return out


def read_sis(wb) -> list[dict]:
    ws = wb["SIS RECAP"]
    header_row = find_header(ws, "store code") or 1
    out = []
    for row in ws.iter_rows(min_row=header_row + 1, values_only=True):
        store_name = text(row[6]) if len(row) > 6 else None
        if not store_name:
            continue
        out.append({
            "store_code": text(row[7]) if len(row) > 7 else None,
            "store_name": store_name,
            "region": text(row[1]) if len(row) > 1 else None,
            "segmentasi": text(row[8]) if len(row) > 8 else None,
            "material": text(row[9]) if len(row) > 9 else None,
            "qty": to_float(row[10]) if len(row) > 10 else None,
            "unit_cost": to_float(row[11]) if len(row) > 11 else None,
            "subtotal": to_float(row[12]) if len(row) > 12 else None,
            "budget_year": text(row[2]) if len(row) > 2 else None,
            "approved_date": to_date(row[4]) if len(row) > 4 else None,
            "no_mo": text(row[5]) if len(row) > 5 else None,
            "subsidy": text(row[13]) if len(row) > 13 else None,
            "sumber": "SIS RECAP",
        })
    return out


def write_db(db_path: Path, erablue: list[dict], sis: list[dict]) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS erablue_instalasi")
    cur.execute("""
        CREATE TABLE erablue_instalasi (
            id INTEGER PRIMARY KEY,
            store_code TEXT, store_name TEXT, so TEXT, region TEXT,
            done_date TEXT, month TEXT,
            wallbay INTEGER, table_qty INTEGER, cost INTEGER,
            status TEXT, material TEXT, sumber TEXT
        )""")
    cur.executemany(
        "INSERT INTO erablue_instalasi (store_code, store_name, so, region, done_date, month, "
        "wallbay, table_qty, cost, status, material, sumber) "
        "VALUES (:store_code, :store_name, :so, :region, :done_date, :month, "
        ":wallbay, :table_qty, :cost, :status, :material, :sumber)",
        erablue,
    )

    cur.execute("DROP TABLE IF EXISTS sis_35")
    cur.execute("""
        CREATE TABLE sis_35 (
            id INTEGER PRIMARY KEY,
            store_code TEXT, store_name TEXT, region TEXT, segmentasi TEXT,
            material TEXT, qty REAL, unit_cost REAL, subtotal REAL,
            budget_year TEXT, approved_date TEXT, no_mo TEXT, subsidy TEXT, sumber TEXT
        )""")
    cur.executemany(
        "INSERT INTO sis_35 (store_code, store_name, region, segmentasi, material, qty, "
        "unit_cost, subtotal, budget_year, approved_date, no_mo, subsidy, sumber) "
        "VALUES (:store_code, :store_name, :region, :segmentasi, :material, :qty, "
        ":unit_cost, :subtotal, :budget_year, :approved_date, :no_mo, :subsidy, :sumber)",
        sis,
    )

    for stmt in [
        "CREATE INDEX idx_eb_store ON erablue_instalasi(store_code)",
        "CREATE INDEX idx_eb_month ON erablue_instalasi(month)",
        "CREATE INDEX idx_sis_store ON sis_35(store_code)",
        "CREATE INDEX idx_sis_material ON sis_35(material)",
    ]:
        cur.execute(stmt)
    conn.commit()
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor rekap Erablue + SIS 3.5")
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
    erablue = read_erablue_rekap(wb)
    sis = read_sis(wb)
    wb.close()

    write_db(db_path, erablue, sis)

    wall = sum(1 for r in erablue if (r["wallbay"] or 0) > 0)
    table = sum(1 for r in erablue if (r["table_qty"] or 0) > 0)
    biaya = sum(r["cost"] or 0 for r in erablue)
    print(f"\nTabel erablue_instalasi : {len(erablue)} baris")
    print(f"  toko unik       : {len({r['store_code'] for r in erablue if r['store_code']})}")
    print(f"  dengan wallbay  : {wall}")
    print(f"  dengan table    : {table}")
    print(f"  total cost      : Rp {biaya:,}")
    print(f"  bulan           : {sorted({r['month'] for r in erablue if r['month']})}")
    print(f"\nTabel sis_35           : {len(sis)} baris")
    print(f"  toko unik       : {len({r['store_code'] for r in sis if r['store_code']})}")
    print(f"  material unik   : {len({r['material'] for r in sis if r['material']})}")
    print(f"  total subtotal  : Rp {int(sum(r['subtotal'] or 0 for r in sis)):,}")


if __name__ == "__main__":
    main()
