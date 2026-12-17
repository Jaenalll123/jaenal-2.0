"""Perbaiki estimasi biaya showcase.

Masalah: tabel harga_material tidak memuat item showcase, sehingga
"berapa showcase per toko + estimasi biaya" gagal.

Solusi:
1. Tabel `material_alias` : semua nama material showcase dipetakan ke satu kunci.
2. Tabel `harga_asumsi`   : harga per kunci (default dari item terdekat di daftar harga).
3. Tabel `showcase_biaya` : per toko, jumlah showcase x harga = estimasi biaya.

Harga asumsi bisa diubah tanpa edit skrip: isi `data/harga_showcase.csv`
(kolom material_kunci, harga_satuan) lalu jalankan ulang skrip ini.

Jalankan:
    python perbaiki_harga_showcase.py
"""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "aset_branding.db"
OVERRIDE = BASE_DIR / "data" / "harga_showcase.csv"

# harga acuan dari daftar harga resmi (HARGA REALME.xlsx)
DEFAULT_ASUMSI = {
    "SHOWCASE": (5_038_000, "Etalase Miring -RL 1200x550x1100 (item terdekat di daftar harga)"),
}

# pola nama material (uppercase) -> kunci
ALIAS_POLA = [
    ("%SHOWCASE%", "SHOWCASE"),
    ("%THREE LAYER%", "SHOWCASE"),
    ("%三层%", "SHOWCASE"),
]


def baca_override() -> dict[str, float]:
    if not OVERRIDE.exists():
        return {}
    hasil: dict[str, float] = {}
    with OVERRIDE.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            raw = (row.get("harga_satuan") or "").strip().replace("Rp", "").replace(".", "").replace(",", ".")
            try:
                harga = float(raw)
            except ValueError:
                continue
            if harga > 0:
                hasil[row["material_kunci"].strip().upper()] = harga
    return hasil


def main() -> None:
    conn = sqlite3.connect(DB_PATH)

    conn.execute("DROP TABLE IF EXISTS material_alias")
    conn.execute("""
        CREATE TABLE material_alias (
            alias TEXT PRIMARY KEY,
            material_kunci TEXT,
            sumber TEXT
        )""")

    alias: dict[str, str] = {}
    # dari nama material pada pengajuan aset
    for (nama,) in conn.execute(
            "SELECT DISTINCT retail_material FROM aset_branding "
            "WHERE retail_material IS NOT NULL"):
        upper = str(nama).upper()
        if any(k in upper for k in ("SHOWCASE", "THREE LAYER", "三层")):
            alias[str(nama)] = "SHOWCASE"
    # dari nama barang pada pembelian
    for (nama,) in conn.execute(
            "SELECT DISTINCT goods FROM pembelian_aset WHERE goods IS NOT NULL"):
        upper = str(nama).upper()
        if any(k in upper for k in ("SHOWCASE", "THREE LAYER")):
            alias[str(nama)] = "SHOWCASE"

    for nama, kunci in alias.items():
        conn.execute(
            "INSERT OR REPLACE INTO material_alias (alias, material_kunci, sumber) VALUES (?, ?, ?)",
            (nama, kunci, "nama material"))

    for pola, kunci in ALIAS_POLA:
        conn.execute(
            "INSERT OR REPLACE INTO material_alias (alias, material_kunci, sumber) VALUES (?, ?, ?)",
            (pola, kunci, "pola"))

    # harga
    override = baca_override()
    harga: dict[str, tuple[float, str]] = {}
    for kunci, (nilai, dasar) in DEFAULT_ASUMSI.items():
        harga[kunci] = (override.get(kunci, nilai), dasar)
    for kunci, nilai in override.items():
        harga.setdefault(kunci, (nilai, "input manual data/harga_showcase.csv"))

    conn.execute("DROP TABLE IF EXISTS harga_asumsi")
    conn.execute("""
        CREATE TABLE harga_asumsi (
            material_kunci TEXT PRIMARY KEY,
            harga_satuan REAL,
            dasar TEXT
        )""")
    conn.executemany(
        "INSERT INTO harga_asumsi (material_kunci, harga_satuan, dasar) VALUES (?, ?, ?)",
        [(k, v[0], v[1]) for k, v in harga.items()])

    # rekap biaya per toko
    conn.execute("DROP TABLE IF EXISTS showcase_biaya")
    conn.execute("""
        CREATE TABLE showcase_biaya AS
        SELECT s.store_code,
               s.store_name,
               s.region_canonical,
               s.sale_org_large,
               s.showcase,
               s.demotable,
               h.harga_satuan,
               ROUND(s.showcase * h.harga_satuan, 0) AS estimasi_biaya
        FROM showcase_demolive s
        CROSS JOIN harga_asumsi h
        WHERE h.material_kunci = 'SHOWCASE'
    """)
    conn.execute("CREATE INDEX idx_sb_store ON showcase_biaya(store_code)")
    conn.commit()

    total_toko, total_showcase, total_biaya = conn.execute(
        "SELECT COUNT(*), SUM(showcase), SUM(estimasi_biaya) FROM showcase_biaya").fetchone()
    harga_pakai, dasar = conn.execute(
        "SELECT harga_satuan, dasar FROM harga_asumsi WHERE material_kunci='SHOWCASE'").fetchone()

    print(f"Material alias : {len(alias)} nama showcase dipetakan")
    print(f"Harga per unit : Rp {harga_pakai:,.0f}".replace(",", "."))
    print(f"Dasar          : {dasar}")
    print(f"Toko           : {total_toko:,}")
    print(f"Total showcase : {total_showcase:,} unit")
    print(f"Estimasi biaya : Rp {total_biaya:,.0f}".replace(",", "."))
    conn.close()


if __name__ == "__main__":
    main()
