"""ETL sensus showcase & demotable (Agustus 2025) -> SQLite.

Tabel:
  - showcase_demolive : 1 baris per toko (jumlah showcase, demotable, wallbay)
  - showcase_selisih  : toko dengan selisih hitungan sistem vs fisik (DATA MISS)

Jalankan:
    python import_showcase.py
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(
    r"D:\#DIMAS\DATA ASSET POP DAN POSM ALL AREA"
    r"\DATA SHOWCASE & DEMOLIVE - 12-8 update agustus 2025.xlsx"
)
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"
SNAPSHOT = "2025-08"


def clean(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    if s.lower() in ("", "nan", "none", "#n/a", "-"):
        return None
    return re.sub(r"\s+", " ", s)


def num(value) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def read_final(wb) -> list[dict]:
    ws = wb["DATA FINAL"]
    by_code: dict[str, dict] = {}
    for row in ws.iter_rows(min_row=4, values_only=True):
        code = clean(row[3])
        if not code:
            continue
        by_code[code] = {
            "store_code": code,
            "store_name": clean(row[2]),
            "area": clean(row[1]),
            "sub_region": clean(row[4]),
            "abm": clean(row[5]),
            "dm": clean(row[6]),
            "showcase": int(num(row[7])),
            "demotable": int(num(row[8])),
            "size_demotable": clean(row[9]),
            "wallbay": int(num(row[10])),
            "wallbay_size": clean(row[11]),
            "snapshot": SNAPSHOT,
        }
    return list(by_code.values())


def read_miss(wb) -> list[dict]:
    ws = wb["DATA MISS"]
    out: list[dict] = []
    seen: set[str] = set()
    for row in ws.iter_rows(min_row=3, values_only=True):
        code = clean(row[2])
        if not code or code in seen:
            continue
        seen.add(code)
        out.append({
            "store_code": code,
            "store_name": clean(row[3]),
            "area": clean(row[1]),
            "sub_region": clean(row[4]),
            "abm": clean(row[5]),
            "dm": clean(row[6]),
            "showcase_sistem": int(num(row[7])),
            "showcase_fisik": int(num(row[8])),
            "demotable_sistem": int(num(row[9])),
            "demotable_fisik": int(num(row[10])),
            "remarks": clean(row[11]),
            "snapshot": SNAPSHOT,
        })
    return out


def write_db(db_path: Path, final: list[dict], miss: list[dict]) -> None:
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.execute("DROP TABLE IF EXISTS showcase_demolive")
    cur.execute("""
        CREATE TABLE showcase_demolive (
            store_code TEXT PRIMARY KEY, store_name TEXT, area TEXT, sub_region TEXT,
            abm TEXT, dm TEXT, showcase INTEGER, demotable INTEGER, size_demotable TEXT,
            wallbay INTEGER, wallbay_size TEXT, snapshot TEXT
        )""")
    cur.executemany(
        "INSERT INTO showcase_demolive (store_code, store_name, area, sub_region, abm, dm, "
        "showcase, demotable, size_demotable, wallbay, wallbay_size, snapshot) VALUES ("
        ":store_code, :store_name, :area, :sub_region, :abm, :dm, :showcase, :demotable, "
        ":size_demotable, :wallbay, :wallbay_size, :snapshot)", final)

    cur.execute("DROP TABLE IF EXISTS showcase_selisih")
    cur.execute("""
        CREATE TABLE showcase_selisih (
            store_code TEXT PRIMARY KEY, store_name TEXT, area TEXT, sub_region TEXT,
            abm TEXT, dm TEXT, showcase_sistem INTEGER, showcase_fisik INTEGER,
            demotable_sistem INTEGER, demotable_fisik INTEGER, remarks TEXT, snapshot TEXT
        )""")
    cur.executemany(
        "INSERT INTO showcase_selisih (store_code, store_name, area, sub_region, abm, dm, "
        "showcase_sistem, showcase_fisik, demotable_sistem, demotable_fisik, remarks, snapshot) "
        "VALUES (:store_code, :store_name, :area, :sub_region, :abm, :dm, :showcase_sistem, "
        ":showcase_fisik, :demotable_sistem, :demotable_fisik, :remarks, :snapshot)", miss)

    for stmt in [
        "CREATE INDEX idx_shw_area ON showcase_demolive(sub_region)",
        "CREATE INDEX idx_shw_name ON showcase_demolive(store_name)",
    ]:
        cur.execute(stmt)
    conn.commit()
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor sensus showcase & demotable")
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
    final = read_final(wb)
    miss = read_miss(wb)
    wb.close()

    write_db(db_path, final, miss)

    print(f"\nTabel showcase_demolive : {len(final):,} toko")
    print(f"  total showcase   : {sum(r['showcase'] for r in final):,}")
    print(f"  total demotable  : {sum(r['demotable'] for r in final):,}")
    print(f"  total wallbay    : {sum(r['wallbay'] for r in final):,}")
    print(f"  toko showcase>0  : {sum(1 for r in final if r['showcase'] > 0):,}")
    print(f"\nTabel showcase_selisih  : {len(miss):,} toko (sistem != fisik)")

    conn = sqlite3.connect(db_path)
    master = {r[0] for r in conn.execute("SELECT store_code FROM toko")}
    erablue = {r[0] for r in conn.execute("SELECT store_code FROM erablue_instalasi")}
    aset = {r[0] for r in conn.execute("SELECT DISTINCT store_code FROM aset_branding")}
    conn.close()

    codes = {r["store_code"] for r in final}
    print(f"\nCocok dengan master toko : {len(codes & master):,}/{len(codes):,}")
    print(f"Cocok dengan data aset   : {len(codes & aset):,}")
    print(f"Cocok dengan Erablue     : {len(codes & erablue):,}")


if __name__ == "__main__":
    main()
