"""Membuat database demo (data ritel fiktif) agar asisten langsung bisa dicoba.

Jalankan: python make_demo.py
Hasil:    data/demo.db
"""

from __future__ import annotations

import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "demo.db"

TOKO = [
    ("Toko Erablue Jatiwaringin", "Jakarta", "Jabodetabek", "Erablue"),
    ("Toko Erablue Bekasi", "Bekasi", "Jabodetabek", "Erablue"),
    ("Toko Erafone Bintara", "Bekasi", "Jabodetabek", "Erafone"),
    ("Realme Store Emporium", "Jakarta", "Jabodetabek", "Realme"),
    ("Realme Store Bandung", "Bandung", "Jawa Barat", "Realme"),
    ("Toko Mi Store Surabaya", "Surabaya", "Jawa Timur", "Xiaomi"),
    ("Toko Mi Store Semarang", "Semarang", "Jawa Tengah", "Xiaomi"),
    ("Erablue Medan", "Medan", "Sumatera", "Erablue"),
    ("Erafone Makassar", "Makassar", "Sulawesi", "Erafone"),
    ("Realme Store Denpasar", "Denpasar", "Bali", "Realme"),
]

PRODUK = [
    ("SKU-1001", "Realme C75 8/256", "Smartphone", 2_899_000),
    ("SKU-1002", "Realme 14 Pro 12/512", "Smartphone", 5_499_000),
    ("SKU-1003", "Erablue Kipas Angin Tornado", "Elektronik Rumah", 749_000),
    ("SKU-1004", "Erablue Magic Com 1.8L", "Elektronik Rumah", 429_000),
    ("SKU-1005", "Xiaomi Redmi Note 14", "Smartphone", 2_499_000),
    ("SKU-1006", "Xiaomi Smart Band 9", "Wearable", 549_000),
    ("SKU-1007", "Erafone Powerbank 20.000mAh", "Aksesoris", 299_000),
    ("SKU-1008", "Realme Buds T310", "Audio", 649_000),
    ("SKU-1009", "Erablue Setrika Uap", "Elektronik Rumah", 259_000),
    ("SKU-1010", "Xiaomi TV A Pro 43\"", "Elektronik Rumah", 3_299_000),
    ("SKU-1011", "Erafone Kabel USB-C 2m", "Aksesoris", 89_000),
    ("SKU-1012", "Realme Watch 5", "Wearable", 899_000),
]


def main() -> None:
    rng = random.Random(7)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE toko (
            id INTEGER PRIMARY KEY,
            nama TEXT NOT NULL,
            kota TEXT,
            regional TEXT,
            tipe TEXT
        );
        CREATE TABLE produk (
            id INTEGER PRIMARY KEY,
            sku TEXT UNIQUE,
            nama TEXT,
            kategori TEXT,
            harga INTEGER
        );
        CREATE TABLE penjualan (
            id INTEGER PRIMARY KEY,
            tanggal TEXT,
            toko_id INTEGER,
            produk_id INTEGER,
            qty INTEGER,
            total INTEGER
        );
        CREATE TABLE stok (
            id INTEGER PRIMARY KEY,
            toko_id INTEGER,
            produk_id INTEGER,
            qty INTEGER,
            diperbarui TEXT
        );
        """
    )

    cur.executemany(
        "INSERT INTO toko (id, nama, kota, regional, tipe) VALUES (?, ?, ?, ?, ?)",
        [(i + 1, *t) for i, t in enumerate(TOKO)],
    )
    cur.executemany(
        "INSERT INTO produk (id, sku, nama, kategori, harga) VALUES (?, ?, ?, ?, ?)",
        [(i + 1, *p) for i, p in enumerate(PRODUK)],
    )

    start = date(2026, 1, 1)
    rows = []
    sale_id = 1
    for day in range(0, 300, 1):
        d = start + timedelta(days=day)
        for _ in range(rng.randint(1, 4)):
            toko_id = rng.randint(1, len(TOKO))
            produk_id = rng.randint(1, len(PRODUK))
            harga = PRODUK[produk_id - 1][3]
            qty = rng.choices([1, 1, 1, 2, 3], k=1)[0]
            total = harga * qty
            rows.append((sale_id, d.isoformat(), toko_id, produk_id, qty, total))
            sale_id += 1
    cur.executemany(
        "INSERT INTO penjualan (id, tanggal, toko_id, produk_id, qty, total) VALUES (?, ?, ?, ?, ?, ?)",
        rows,
    )

    stok_rows = []
    sid = 1
    for toko_id in range(1, len(TOKO) + 1):
        for produk_id in range(1, len(PRODUK) + 1):
            stok_rows.append((sid, toko_id, produk_id, rng.randint(0, 40), "2026-10-25"))
            sid += 1
    cur.executemany(
        "INSERT INTO stok (id, toko_id, produk_id, qty, diperbarui) VALUES (?, ?, ?, ?, ?)",
        stok_rows,
    )

    cur.executescript(
        """
        CREATE INDEX idx_penjualan_tanggal ON penjualan(tanggal);
        CREATE INDEX idx_penjualan_toko ON penjualan(toko_id);
        CREATE INDEX idx_penjualan_produk ON penjualan(produk_id);
        """
    )
    conn.commit()

    counts = {
        t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ("toko", "produk", "penjualan", "stok")
    }
    conn.close()

    print(f"Database demo dibuat: {DB_PATH}")
    for t, n in counts.items():
        print(f"  - {t}: {n} baris")


if __name__ == "__main__":
    main()
