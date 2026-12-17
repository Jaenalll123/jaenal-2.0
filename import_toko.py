"""ETL MASTER_TOKO.xlsx -> tabel `toko` (dimension 3.521 toko).

Menimpa hanya tabel `toko`; tabel `aset_branding` tidak disentuh.

Jalankan:
    python import_toko.py
    python import_toko.py --xlsx "D:\\...\\MASTER_TOKO.xlsx"
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\MASTER_TOKO.xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"

COLUMN_MAP = {
    "Store Code": "store_code",
    "Store Name": "store_name",
    "Store Type": "store_type",
    "Store status": "store_status",
    "Dealer Code": "dealer_code",
    "Dealer Name": "dealer_name",
    "Contacts": "contact",
    "Phone Number": "phone",
    "postal Code": "postal_code",
    "Province": "province",
    "City": "city",
    "County": "county",
    "Store Address": "address",
    "External Store Code": "external_code",
    "longitude": "longitude",
    "latitude": "latitude",
    "Default store": "default_store",
    "Entity Store": "entity_store",
    "Image type": "image_type",
    "Image Sub type": "image_subtype",
    "Image version": "image_version",
    "Category": "category",
    "Sale Organization(Large)": "sale_org_large",
    "Regional sale manager": "regional_manager",
    "Sale Organization(Medium)": "region",
    "Area sale manager": "area_manager",
    "Sale Organization(Terminal)": "sale_org_terminal",
    "Salesman": "salesman",
    "Create Time": "created_at",
    "Update Time": "updated_at",
}

COLUMNS = [
    "store_code", "store_name", "store_type", "store_status", "dealer_code",
    "dealer_name", "contact", "phone", "postal_code", "province", "city",
    "county", "address", "external_code", "longitude", "latitude",
    "default_store", "entity_store", "image_type", "image_subtype",
    "image_version", "category", "sale_org_large", "regional_manager",
    "region", "area_manager", "sale_org_terminal", "salesman",
    "created_at", "updated_at",
]

REAL_COLUMNS = {"longitude", "latitude"}


def clean(value) -> str | None:
    if value is None:
        return None
    text = str(value)
    if text.strip().lower() in ("", "nan", "none", "nat"):
        return None
    return re.sub(r"\s+", " ", text).strip()


def title_case(value) -> str | None:
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.title()
    if text.upper().startswith("DKI"):
        return "DKI" + text[3:]
    return text


def to_float(value) -> float | None:
    if value is None:
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def fix_coordinates(lon, lat) -> tuple[float | None, float | None]:
    """Validasi rentang Indonesia; tukar bila kolomnya terbalik."""
    x, y = to_float(lon), to_float(lat)
    if x is None or y is None:
        return None, None

    def ok(lon_v: float, lat_v: float) -> bool:
        return 95 <= lon_v <= 141 and -11 <= lat_v <= 6

    if ok(x, y):
        return x, y
    if ok(y, x):
        return y, x
    return None, None


def load_source(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, dtype=str, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in COLUMN_MAP if c not in df.columns]
    if missing:
        raise SystemExit(f"Kolom tidak ditemukan di Excel: {missing}")
    df = df.rename(columns=COLUMN_MAP)

    for col in COLUMNS:
        if col in REAL_COLUMNS:
            continue
        df[col] = df[col].map(clean)

    df["province"] = df["province"].map(title_case)
    df["city"] = df["city"].map(title_case)
    df["county"] = df["county"].map(title_case)
    df["store_status"] = df["store_status"].str.lower()
    df["default_store"] = df["default_store"].str.lower()
    df["entity_store"] = df["entity_store"].str.lower()

    df["external_code"] = df["external_code"].map(
        lambda v: None if not isinstance(v, str) or v in ("#N/A", "-", "0") else v
    )

    coords = [fix_coordinates(r.longitude, r.latitude) for r in df.itertuples(index=False)]
    df["longitude"] = [c[0] for c in coords]
    df["latitude"] = [c[1] for c in coords]

    df = df[df["store_code"].notna()].drop_duplicates(subset=["store_code"], keep="last")
    return df[COLUMNS].reset_index(drop=True)


def write_db(db_path: Path, df: pd.DataFrame) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS toko")
    other = ", ".join(
        f'"{c}" {"REAL" if c in REAL_COLUMNS else "TEXT"}' for c in COLUMNS if c != "store_code"
    )
    cur.execute(f'CREATE TABLE toko ("store_code" TEXT PRIMARY KEY, {other})')

    placeholders = ", ".join("?" for _ in COLUMNS)
    col_sql = ", ".join(f'"{c}"' for c in COLUMNS)
    cur.executemany(
        f"INSERT INTO toko ({col_sql}) VALUES ({placeholders})",
        [tuple(None if pd.isna(v) else v for v in row)
         for row in df[COLUMNS].itertuples(index=False)],
    )
    for stmt in [
        "CREATE INDEX idx_toko_region ON toko(region)",
        "CREATE INDEX idx_toko_province ON toko(province)",
        "CREATE INDEX idx_toko_city ON toko(city)",
        "CREATE INDEX idx_toko_type ON toko(store_type)",
        "CREATE INDEX idx_toko_dealer ON toko(dealer_code)",
    ]:
        cur.execute(stmt)
    conn.commit()
    conn.close()


def report(df: pd.DataFrame, db_path: Path) -> None:
    print(f"  baris toko    : {len(df):,}")
    print(f"  dealer unik   : {df['dealer_code'].nunique():,}")
    print(f"  provinsi      : {df['province'].nunique()}")
    print(f"  region        : {df['region'].nunique()}")
    print(f"  koordinat valid: {df['longitude'].notna().sum():,}")
    print(f"  punya ext code: {df['external_code'].notna().sum():,}")
    print("  tipe toko     :", dict(df["store_type"].value_counts()))
    print("  top region    :", dict(df["region"].value_counts().head(5)))

    try:
        conn = sqlite3.connect(db_path)
        aset = conn.execute("SELECT COUNT(DISTINCT store_code) FROM aset_branding").fetchone()[0]
        both = conn.execute(
            "SELECT COUNT(*) FROM toko WHERE store_code IN "
            "(SELECT DISTINCT store_code FROM aset_branding)"
        ).fetchone()[0]
        conn.close()
        print(f"\n  toko beraset  : {both:,} dari {aset:,} kode di data aset")
        print(f"  toko tanpa aset: {len(df) - both:,}")
    except sqlite3.Error:
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor master toko ke SQLite")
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
    df = load_source(src)
    write_db(db_path, df)
    print(f"\nTabel toko diperbarui di {db_path}")
    report(df, db_path)


if __name__ == "__main__":
    main()
