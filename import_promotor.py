"""ETL data toko berpromotor -> `promotor` + `promotor_toko`.

Sumber: data_toko_berpromotor.xlsx (sheet SA REGULAR, 632 baris per personel).
Asumsi gaji promotor: Rp 4.000.000/bulan.

Tabel:
  - promotor      : 1 baris per personel (promoter / store manager / salesman)
  - promotor_toko : agregat per toko (jumlah promotor, total SO, biaya gaji)

Jalankan:
    python import_promotor.py
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\data_toko_berpromotor.xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"
GAJI_BULANAN = 4_000_000


def clean(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    if s.lower() in ("", "nan", "none", "-"):
        return None
    return re.sub(r"\s+", " ", s)


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor data toko berpromotor")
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
    df = pd.read_excel(src, header=1, dtype=str, keep_default_na=False)
    df.columns = [str(c).replace("\n", " ").strip() for c in df.columns]
    df = df.rename(columns={
        "ID  ACCOUNT": "id_account",
        "PERSONEL  CODE": "personel_code",
        "PERSONEL  TYPE": "personel_type",
        "SALES ADVISOR  NAME": "nama",
        "STATUS SA IN SYSTEM": "status",
        "STORE  CODE": "store_code",
        "STORE NAME": "store_name",
        "Store status": "store_status",
        "DEALER CODE": "dealer_code",
        "STORE TYPE": "store_type",
        "ORGANIZATION": "organization",
        "WORK  PERIODE": "work_periode",
        "DAYS WORK  PERIODE": "days_work",
        "TOTAL  SO UNIT": "total_so",
        "JOIN DATE": "join_date",
        "REGIONAL": "regional",
    })

    df["store_code"] = df["store_code"].str.strip().str.upper()
    df = df[df["store_code"] != ""]
    df["tipe"] = df["personel_type"].str.strip()
    df["status"] = df["status"].str.strip().str.lower()
    df["total_so"] = pd.to_numeric(df["total_so"].replace("", None), errors="coerce").fillna(0).astype(int)

    kolom = ["store_code", "store_name", "personel_code", "tipe", "nama", "status",
             "join_date", "work_periode", "days_work", "total_so", "regional",
             "dealer_code", "store_type", "organization"]
    data = df[kolom].copy()

    conn = sqlite3.connect(db_path)
    conn.execute("DROP TABLE IF EXISTS promotor")
    data.to_sql("promotor", conn, index=False, if_exists="replace")

    aktif = data[(data["tipe"].str.lower() == "promoter") & (data["status"] == "enabled")]
    agg = aktif.groupby("store_code").agg(
        jumlah_promotor=("personel_code", "count"),
        so_promotor=("total_so", "sum"),
        nama_promotor=("nama", lambda s: ", ".join(sorted(s)[:3])),
    ).reset_index()

    conn.execute("DROP TABLE IF EXISTS promotor_toko")
    agg.to_sql("promotor_toko", conn, index=False, if_exists="replace")
    conn.execute("ALTER TABLE promotor_toko ADD COLUMN gaji_bulanan REAL")
    conn.execute("ALTER TABLE promotor_toko ADD COLUMN gaji_tahunan REAL")
    conn.execute(
        f"UPDATE promotor_toko SET gaji_bulanan = jumlah_promotor * {GAJI_BULANAN}, "
        f"gaji_tahunan = jumlah_promotor * {GAJI_BULANAN} * 12")

    conn.execute("ALTER TABLE promotor_toko ADD COLUMN region_canonical TEXT")
    conn.execute("ALTER TABLE promotor_toko ADD COLUMN sale_org_large TEXT")
    conn.execute("""
        UPDATE promotor_toko
        SET region_canonical = (SELECT t.region_canonical FROM toko t
                                WHERE t.store_code = promotor_toko.store_code),
            sale_org_large = (SELECT t.sale_org_large FROM toko t
                              WHERE t.store_code = promotor_toko.store_code)
    """)
    conn.execute("CREATE INDEX idx_prom_store ON promotor(store_code)")
    conn.execute("CREATE INDEX idx_promtoko ON promotor_toko(store_code)")
    conn.commit()

    print(f"\nTabel promotor      : {len(data):,} personel")
    print("  per tipe          :", data["tipe"].str.title().value_counts().to_dict())
    print(f"  promotor aktif    : {len(aktif):,} di {agg.shape[0]:,} toko")
    print(f"  asumsi gaji       : Rp {GAJI_BULANAN:,.0f}/bulan".replace(",", "."))
    print(f"  biaya gaji/bln    : Rp {aktif.shape[0] * GAJI_BULANAN:,.0f}".replace(",", "."))

    cocok = conn.execute(
        "SELECT COUNT(*) FROM promotor_toko WHERE store_code IN (SELECT store_code FROM toko)"
    ).fetchone()[0]
    print(f"  cocok master toko : {cocok:,} dari {agg.shape[0]:,}")
    conn.close()


if __name__ == "__main__":
    main()
