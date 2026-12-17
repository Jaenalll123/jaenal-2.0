"""ETL data penjualan (SO) -> tabel `penjualan` + `penjualan_toko`.

Sumber: data so.xlsx (112 ribu baris, Juli-Oktober 2026).
Tabel penjualan berisi level IMEI; penjualan_toko adalah ringkasan per toko
yang siap di-JOIN dengan master toko, aset, dan biaya.

Jalankan:
    python import_penjualan.py
"""

from __future__ import annotations

import argparse
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\data so.xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"

KOLOM = {
    "IMEI2": "imei",
    "Activate Time": "activate_time",
    "Sale time": "sale_time",
    "Order Type": "order_type",
    "SPU Name": "spu_name",
    "Series Name": "series_name",
    "Model": "model",
    "Color": "color",
    "SKU Spec": "sku_spec",
    "Product Type": "product_type",
    "Area Name": "area",
    "Location region": "location_region",
    "Customer Name": "customer_name",
    "Dealer Code": "dealer_code",
    "Dealer Name": "dealer_name",
    "Store Code": "store_code",
    "Store Name": "store_name",
    "Store Province": "province",
    "Store City": "city",
    "Store County": "county",
    "Sale Organization(Large)": "sale_org_large",
    "Regional sale manager": "rsm",
    "Sale Organization(Medium)": "sale_org_medium",
    "Area sale manager": "asm",
    "Sale Organization(Terminal)": "sale_org_terminal",
    "Salesman": "salesman",
    "Sale status": "sale_status",
    "Personnel Type": "personnel_type",
    "Personnel name": "personnel_name",
    "SI price": "harga_si",
    "ST price": "harga_st",
    "So price": "harga_so",
}


def angka(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.replace("", None), errors="coerce")


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor data penjualan SO")
    ap.add_argument("--xlsx", default=str(DEFAULT_XLSX))
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    src = Path(args.xlsx)
    if not src.exists():
        raise SystemExit(f"File tidak ditemukan: {src}")
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    print(f"Membaca {src.name} ({src.stat().st_size / 1024 / 1024:.0f} MB) …")
    df = pd.read_excel(src, dtype=str, keep_default_na=False)
    df = df[list(KOLOM)].rename(columns=KOLOM)
    df["store_code"] = df["store_code"].str.strip().str.upper()
    df = df[df["store_code"] != ""]

    for kol in ("harga_si", "harga_st", "harga_so"):
        df[kol] = angka(df[kol])

    df["tanggal"] = df["sale_time"].str[:10].where(df["sale_time"].str.len() >= 10, df["activate_time"].str[:10])
    df["bulan"] = df["tanggal"].str[:7]
    df["terjual"] = df["sale_status"].str.upper().str.startswith("UPLOADED").astype(int)

    conn = sqlite3.connect(db_path)
    conn.execute("DROP TABLE IF EXISTS penjualan")
    df.to_sql("penjualan", conn, index=False, if_exists="replace")

    # ringkasan per toko
    conn.execute("DROP TABLE IF EXISTS penjualan_toko")
    conn.execute("""
        CREATE TABLE penjualan_toko AS
        SELECT p.store_code,
               MAX(p.store_name) AS store_name,
               COUNT(*) AS unit_total,
               SUM(p.terjual) AS unit_terjual,
               ROUND(SUM(COALESCE(p.harga_so, 0)), 0) AS nilai_so,
               ROUND(SUM(CASE WHEN p.terjual = 1 THEN COALESCE(p.harga_so, 0) ELSE 0 END), 0) AS nilai_so_terjual,
               ROUND(AVG(p.harga_so), 0) AS harga_rata2,
               COUNT(DISTINCT p.spu_name) AS jumlah_model,
               MIN(p.tanggal) AS penjualan_pertama,
               MAX(p.tanggal) AS penjualan_terakhir
        FROM penjualan p
        GROUP BY p.store_code
    """)

    conn.execute("ALTER TABLE penjualan_toko ADD COLUMN region_canonical TEXT")
    conn.execute("ALTER TABLE penjualan_toko ADD COLUMN sale_org_large TEXT")
    conn.execute("ALTER TABLE penjualan_toko ADD COLUMN province_canonical TEXT")
    conn.execute("""
        UPDATE penjualan_toko
        SET region_canonical = (SELECT t.region_canonical FROM toko t
                                WHERE t.store_code = penjualan_toko.store_code),
            sale_org_large = (SELECT t.sale_org_large FROM toko t
                              WHERE t.store_code = penjualan_toko.store_code),
            province_canonical = (SELECT t.province_canonical FROM toko t
                                  WHERE t.store_code = penjualan_toko.store_code)
    """)
    conn.execute("ALTER TABLE penjualan_toko ADD COLUMN top_spu TEXT")

    top = (
        df.groupby(["store_code", "spu_name"]).size().reset_index(name="n")
        .sort_values(["store_code", "n"], ascending=[True, False])
        .drop_duplicates("store_code")
    )
    conn.executemany(
        "UPDATE penjualan_toko SET top_spu=? WHERE store_code=?",
        [(row.spu_name, row.store_code) for row in top.itertuples()])

    for stmt in [
        "CREATE INDEX idx_jual_store ON penjualan(store_code)",
        "CREATE INDEX idx_jual_bulan ON penjualan(bulan)",
        "CREATE INDEX idx_jual_spu ON penjualan(spu_name)",
        "CREATE INDEX idx_jt_store ON penjualan_toko(store_code)",
        "CREATE INDEX idx_jt_region ON penjualan_toko(region_canonical)",
    ]:
        conn.execute(stmt)
    conn.commit()

    unit = int(df["terjual"].sum())
    nilai = df.loc[df["terjual"] == 1, "harga_so"].sum()
    print(f"\nTabel penjualan      : {len(df):,} baris")
    print(f"  toko unik          : {df['store_code'].nunique():,}")
    print(f"  unit terjual       : {unit:,}")
    print(f"  nilai penjualan    : Rp {nilai:,.0f}".replace(",", "."))
    print(f"  periode            : {df['tanggal'].min()} s/d {df['tanggal'].max()}")
    print(f"  top model          : {df['spu_name'].value_counts().head(3).to_dict()}")

    cocok = conn.execute(
        "SELECT COUNT(*) FROM penjualan_toko WHERE store_code IN (SELECT store_code FROM toko)"
    ).fetchone()[0]
    print(f"\nTabel penjualan_toko : {len(top):,} toko")
    print(f"  cocok master toko  : {cocok:,}")
    conn.close()


if __name__ == "__main__":
    main()
