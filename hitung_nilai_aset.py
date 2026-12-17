"""Hitung nilai aset dari pembelian_aset x harga_material.

Prasyarat: jalankan import_pembelian.py lalu import_harga.py.
Jalankan:  python hitung_nilai_aset.py
"""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "aset_branding.db"
EXTRA = BASE_DIR / "data" / "template_harga_tambahan.csv"


def gabung_harga_tambahan(conn: sqlite3.Connection) -> int:
    """Gabungkan harga manual dari template_harga_tambahan.csv (jika diisi)."""
    if not EXTRA.exists():
        return 0
    masuk = 0
    with EXTRA.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            raw = (row.get("harga_satuan") or "").strip()
            if not raw:
                continue
            cleaned = raw.replace("Rp", "").replace(" ", "")
            if cleaned.count(",") == 1 and cleaned.count(".") > 0:
                cleaned = cleaned.replace(".", "").replace(",", ".")
            else:
                cleaned = cleaned.replace(",", ".")
            try:
                harga = float(cleaned)
            except ValueError:
                continue
            if harga <= 0:
                continue
            conn.execute(
                "INSERT INTO harga_material (goods, harga_satuan, nama_harga, metode, sumber) "
                "VALUES (?, ?, ?, 'manual', 'template_harga_tambahan.csv') "
                "ON CONFLICT(goods) DO UPDATE SET harga_satuan = excluded.harga_satuan, "
                "sumber = excluded.sumber",
                (row["goods"], harga, row["goods"]),
            )
            masuk += 1
    conn.commit()
    return masuk


def rupiah(value: float) -> str:
    return "Rp " + f"{value:,.0f}".replace(",", ".")


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"Database tidak ditemukan: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)

    tabel = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "harga_material" not in tabel:
        raise SystemExit("Tabel harga_material belum ada. Jalankan: python import_harga.py")
    if "pembelian_aset" not in tabel:
        raise SystemExit("Tabel pembelian_aset belum ada. Jalankan: python import_pembelian.py")

    tambahan = gabung_harga_tambahan(conn)
    if tambahan:
        print(f"Ditambahkan {tambahan} harga manual dari template_harga_tambahan.csv\n")

    total_nilai = conn.execute(
        "SELECT SUM(p.qty * h.harga_satuan) FROM pembelian_aset p "
        "JOIN harga_material h ON h.goods = p.goods"
    ).fetchone()[0] or 0
    qty_total = conn.execute("SELECT SUM(qty) FROM pembelian_aset").fetchone()[0] or 1
    qty_harga = conn.execute(
        "SELECT SUM(p.qty) FROM pembelian_aset p JOIN harga_material h ON h.goods = p.goods"
    ).fetchone()[0] or 0
    item_harga = conn.execute("SELECT COUNT(*) FROM harga_material").fetchone()[0]
    item_tanpa = conn.execute(
        "SELECT COUNT(DISTINCT p.goods) FROM pembelian_aset p "
        "LEFT JOIN harga_material h ON h.goods = p.goods WHERE h.goods IS NULL"
    ).fetchone()[0]

    print(f"Material berharga : {item_harga:,} jenis")
    print(f"Material tanpa harga: {item_tanpa:,} jenis "
          f"({(qty_total-qty_harga)/qty_total*100:.1f}% dari qty)")
    print(f"\nESTIMASI NILAI ASET: {rupiah(total_nilai)}")
    print("(hanya dari material yang ada harga satuan)")

    print("\nPer tahun:")
    for tahun, nilai, qty in conn.execute(
        "SELECT p.tahun, SUM(p.qty * h.harga_satuan), SUM(p.qty) FROM pembelian_aset p "
        "JOIN harga_material h ON h.goods = p.goods WHERE p.tahun IS NOT NULL "
        "GROUP BY p.tahun ORDER BY p.tahun"
    ):
        print(f"  {tahun} : {rupiah(nilai):>18s}  ({qty:,.0f} unit berharga)")

    print("\n10 material dengan nilai terbesar:")
    for goods, nilai, qty in conn.execute(
        "SELECT p.goods, SUM(p.qty * h.harga_satuan) n, SUM(p.qty) FROM pembelian_aset p "
        "JOIN harga_material h ON h.goods = p.goods "
        "GROUP BY p.goods ORDER BY n DESC LIMIT 10"
    ):
        print(f"  {rupiah(nilai):>16s}  {qty:>7,.0f} unit  {goods[:48]}")

    print("\nMaterial belum berharga dengan volume terbesar:")
    for goods, qty in conn.execute(
        "SELECT p.goods, SUM(p.qty) q FROM pembelian_aset p "
        "LEFT JOIN harga_material h ON h.goods = p.goods "
        "WHERE h.goods IS NULL AND p.goods IS NOT NULL "
        "GROUP BY p.goods ORDER BY q DESC LIMIT 10"
    ):
        print(f"  {qty:>9,.0f} unit  {goods[:56]}")

    conn.close()


if __name__ == "__main__":
    main()
