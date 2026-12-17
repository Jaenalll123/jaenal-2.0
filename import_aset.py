"""ETL MASTER_ASSET_JAENAL.xlsx -> tabel `aset_branding`.

Hanya membangun tabel fakta aset. Tabel dimensi `toko` dibangun terpisah oleh
import_toko.py (dari MASTER_TOKO.xlsx), sehingga menjalankan skrip ini tidak
menghapus data master toko.

Jalankan:
    python import_aset.py
    python import_aset.py --xlsx "D:\\...\\MASTER_ASSET_JAENAL.xlsx"
"""

from __future__ import annotations

import argparse
import re
import sqlite3
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\MASTER_ASSET_JAENAL.xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"

COLUMN_MAP = {
    "Store Name": "store_name",
    "Store Code": "store_code",
    "Store Type": "store_type",
    "Image type": "image_type",
    "Operation type": "operation_type",
    "Status": "status",
    "Source": "source",
    "Survey code": "survey_code",
    "Account name": "account_name",
    "Account ID": "account_id",
    "Role": "role",
    "Dealer Code": "dealer_code",
    "Dealer Name": "dealer_name",
    "Customer Code": "customer_code",
    "Customer Name": "customer_name",
    "Region": "region",
    "Manager": "manager",
    "Retail material": "retail_material",
    "Color": "color",
    "Specification": "specification",
    "Material Code": "material_code",
    "QTY.": "qty",
    "Size": "size",
    "Photo": "foto_url",
    "Modifier": "modifier",
    "Modify Time": "modify_time",
    "Reviewer": "reviewer",
    "Review time": "review_time",
    "Creator": "creator",
    "Create Time": "create_time",
    "GENERAL NAME KATEGORY": "category",
}

TEXT_COLUMNS = [c for c in COLUMN_MAP.values() if c != "qty"]

FACT_COLUMNS = [
    "store_name", "store_code", "store_type", "image_type", "operation_type",
    "status", "source", "survey_code", "account_name", "account_id", "role",
    "dealer_code", "dealer_name", "customer_code", "customer_name", "region",
    "manager", "retail_material", "color", "specification", "material_code",
    "qty", "size", "foto_url", "modifier", "modify_time", "reviewer",
    "review_time", "creator", "create_time", "category", "create_date",
    "create_month", "create_year", "review_date",
]

_DATE_RE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def clean(value) -> str | None:
    if value is None:
        return None
    text = str(value)
    if text.strip().lower() in ("", "nan", "none", "nat"):
        return None
    return re.sub(r"\s+", " ", text).strip()


def _to_date(value) -> str | None:
    if not isinstance(value, str):
        return None
    match = _DATE_RE.match(value.strip())
    return match.group(1) if match else None


def strip_query(url) -> str | None:
    if not isinstance(url, str) or not url.strip():
        return None
    return url.split("?", 1)[0]


def load_source(path: Path) -> pd.DataFrame:
    df = pd.read_excel(path, dtype=str, keep_default_na=False)
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in COLUMN_MAP if c not in df.columns]
    if missing:
        raise SystemExit(f"Kolom tidak ditemukan di Excel: {missing}")
    df = df.rename(columns=COLUMN_MAP)

    for col in TEXT_COLUMNS:
        df[col] = df[col].map(clean)

    df["qty"] = pd.to_numeric(df["qty"], errors="coerce").fillna(0).astype(int)
    df["status"] = df["status"].str.lower()
    df["operation_type"] = df["operation_type"].str.lower().str.replace(" asset", "", regex=False)
    df["source"] = df["source"].str.lower()
    df["foto_url"] = df["foto_url"].map(strip_query)

    df["create_date"] = df["create_time"].map(_to_date)
    df["create_month"] = df["create_date"].str.slice(0, 7)
    df["create_year"] = df["create_date"].str.slice(0, 4)
    df["review_date"] = df["review_time"].map(_to_date)
    return df


def write_db(db_path: Path, fact: pd.DataFrame) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute("DROP TABLE IF EXISTS aset_branding")
    defs = ", ".join(f'"{c}" {"INTEGER" if c == "qty" else "TEXT"}' for c in FACT_COLUMNS)
    cur.execute(f"CREATE TABLE aset_branding (id INTEGER PRIMARY KEY, {defs})")

    placeholders = ", ".join("?" for _ in FACT_COLUMNS)
    col_sql = ", ".join(f'"{c}"' for c in FACT_COLUMNS)
    cur.executemany(
        f"INSERT INTO aset_branding ({col_sql}) VALUES ({placeholders})",
        [tuple(None if pd.isna(v) else v for v in row)
         for row in fact[FACT_COLUMNS].itertuples(index=False)],
    )
    for stmt in [
        "CREATE INDEX idx_aset_store ON aset_branding(store_code)",
        "CREATE INDEX idx_aset_material ON aset_branding(material_code)",
        "CREATE INDEX idx_aset_region ON aset_branding(region)",
        "CREATE INDEX idx_aset_status ON aset_branding(status)",
        "CREATE INDEX idx_aset_month ON aset_branding(create_month)",
        "CREATE INDEX idx_aset_date ON aset_branding(create_date)",
    ]:
        cur.execute(stmt)
    conn.commit()
    conn.close()


def report(fact: pd.DataFrame) -> None:
    print(f"  baris aset    : {len(fact):,}")
    print(f"  toko unik     : {fact['store_code'].nunique():,}")
    print(f"  material unik : {fact['material_code'].nunique():,}")
    print(f"  periode       : {fact['create_date'].min()} s/d {fact['create_date'].max()}")
    print(f"  total qty     : {int(fact['qty'].sum()):,}")
    print("  status        :", dict(fact["status"].value_counts()))


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor data aset branding ke SQLite")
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
    fact = load_source(src)
    write_db(db_path, fact)
    print(f"\nTabel aset_branding diperbarui di {db_path}")
    report(fact)


if __name__ == "__main__":
    main()
