"""Rangkuman aset: sebaran toko, brand store, gudang inti, dan master stok."""

from __future__ import annotations

import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE / "data" / "aset_branding.db"


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def _kondisi(v: str | None) -> str:
    v = str(v or "").upper()
    if v in ("GOOD", "BAIK", "OK"):
        return "Baik"
    if v in ("BAD", "RUSAK", "DAMAGED"):
        return "Rusak"
    if v in ("REPAIR", "PERLU PERBAIKAN", "MINOR"):
        return "Perlu perbaikan"
    return v.title() if v else "Tidak dicatat"


def ringkasan() -> dict:
    c = conn()
    toko = c.execute("""SELECT COUNT(DISTINCT store_code) toko, COUNT(*) item,
                               COALESCE(SUM(qty),0) qty FROM aset_branding""").fetchone()
    kv = c.execute("""SELECT COUNT(DISTINCT store_code) toko, COALESCE(SUM(qty),0) qty
                      FROM kv_visual""").fetchone()
    bs = c.execute("""SELECT COUNT(DISTINCT store_code) toko, COUNT(*) item,
                             COALESCE(SUM(qty),0) qty FROM brand_store_aset""").fetchone()
    gd = c.execute("""SELECT COUNT(*) item, COALESCE(SUM(qty),0) qty
                      FROM warehouse_stok""").fetchone()
    gd_baik = c.execute("""SELECT COALESCE(SUM(qty),0) FROM warehouse_stok
                           WHERE UPPER(kondisi) IN ('GOOD','BAIK','OK')""").fetchone()[0]
    gd_rusak = c.execute("""SELECT COALESCE(SUM(qty),0) FROM warehouse_stok
                            WHERE UPPER(kondisi) IN ('BAD','RUSAK','DAMAGED')""").fetchone()[0]

    kategori_toko = [dict(r) for r in c.execute("""
        SELECT COALESCE(NULLIF(category,''), 'LAINNYA') kategori,
               COUNT(*) item, COALESCE(SUM(qty),0) qty
        FROM aset_branding GROUP BY kategori ORDER BY qty DESC""")]

    kategori_gudang = [dict(r) for r in c.execute("""
        SELECT COALESCE(NULLIF(kategori,''), 'LAINNYA') kategori,
               COUNT(*) item, COALESCE(SUM(qty),0) qty
        FROM warehouse_stok GROUP BY kategori ORDER BY qty DESC""")]

    gudang = [dict(r) for r in c.execute("""
        SELECT w.kode, w.nama, w.kota,
               COUNT(s.id) item, COALESCE(SUM(s.qty),0) qty,
               COALESCE(SUM(CASE WHEN UPPER(s.kondisi) IN ('GOOD','BAIK','OK') THEN s.qty ELSE 0 END),0) baik,
               COALESCE(SUM(CASE WHEN UPPER(s.kondisi) IN ('BAD','RUSAK','DAMAGED') THEN s.qty ELSE 0 END),0) rusak
        FROM warehouse w LEFT JOIN warehouse_stok s ON s.warehouse_kode = w.kode
        GROUP BY w.kode ORDER BY qty DESC""")]

    stok = [dict(r) for r in c.execute("""SELECT nama_barang, stores, stok FROM gs_stock
                                          ORDER BY stok DESC""")]
    c.close()

    return {
        "toko": dict(toko), "kv": dict(kv), "brandstore": dict(bs),
        "gudang": {**dict(gd), "baik": gd_baik, "rusak": gd_rusak, "warehouse": gudang},
        "kategori_toko": kategori_toko,
        "kategori_gudang": kategori_gudang,
        "stok_master": stok,
    }


def daftar_toko(kategori: str = "", q: str = "", limit: int = 500) -> list[dict]:
    c = conn()
    sql = """SELECT COALESCE(NULLIF(retail_material,''), '(tanpa nama)') material,
                    COALESCE(NULLIF(category,''), 'LAINNYA') kategori,
                    COUNT(DISTINCT store_code) toko, COUNT(*) item,
                    COALESCE(SUM(qty),0) qty
             FROM aset_branding WHERE 1=1"""
    args: list = []
    if kategori:
        sql += " AND UPPER(category)=?"
        args.append(kategori.upper())
    if q:
        sql += " AND (UPPER(retail_material) LIKE ? OR UPPER(category) LIKE ?)"
        args += [f"%{q.upper()}%", f"%{q.upper()}%"]
    sql += " GROUP BY material, kategori ORDER BY qty DESC LIMIT ?"
    args.append(limit)
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    return rows


def daftar_gudang(warehouse: str = "", q: str = "") -> list[dict]:
    c = conn()
    sql = """SELECT s.warehouse_kode, w.nama gudang, s.nama_barang, s.kategori,
                    s.qty, s.kondisi, s.updated_at
             FROM warehouse_stok s LEFT JOIN warehouse w ON w.kode = s.warehouse_kode
             WHERE 1=1"""
    args: list = []
    if warehouse:
        sql += " AND s.warehouse_kode=?"
        args.append(warehouse)
    if q:
        sql += " AND (UPPER(s.nama_barang) LIKE ? OR UPPER(s.kategori) LIKE ?)"
        args += [f"%{q.upper()}%", f"%{q.upper()}%"]
    sql += " ORDER BY s.warehouse_kode, s.nama_barang"
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    for r in rows:
        r["kondisi_label"] = _kondisi(r.get("kondisi"))
    return rows
