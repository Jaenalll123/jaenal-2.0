"""Sebaran aset branding per toko + rekap region/RSM/ABM."""

from __future__ import annotations

import sqlite3
from pathlib import Path

BASE = Path(__file__).resolve().parent
DB = BASE / "data" / "aset_branding.db"


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def cari(kata: str, limit: int = 10) -> list[dict]:
    kata = (kata or "").strip()
    if not kata:
        return []
    c = conn()
    pola = f"%{kata.upper()}%"
    rows = c.execute("""
        SELECT t.store_code, t.store_name, t.city, t.province_canonical, t.region_canonical,
               (SELECT COUNT(*) FROM aset_branding a WHERE a.store_code = t.store_code) AS aset,
               (SELECT COALESCE(SUM(qty),0) FROM kv_visual v WHERE v.store_code = t.store_code) AS kv
        FROM toko t
        WHERE UPPER(t.store_code) LIKE ? OR UPPER(t.store_name) LIKE ?
        ORDER BY CASE WHEN UPPER(t.store_code)=? THEN 0 ELSE 1 END, t.store_name
        LIMIT ?
    """, (pola, pola, kata.upper(), limit)).fetchall()
    c.close()
    return [dict(r) for r in rows]


def detail(kode: str) -> dict:
    kode = (kode or "").strip().upper()
    c = conn()
    t = c.execute("SELECT * FROM toko WHERE store_code=?", (kode,)).fetchone()
    if not t:
        c.close()
        return {"ok": False, "error": "Toko tidak ditemukan"}
    pt = c.execute("SELECT * FROM posm_target WHERE store_code=?", (kode,)).fetchone()
    aset = [dict(r) for r in c.execute("""
        SELECT retail_material, category, qty, status, specification, color, size,
               create_date, region_canonical
        FROM aset_branding WHERE store_code=? ORDER BY category, retail_material
    """, (kode,))]
    kv = [dict(r) for r in c.execute("""
        SELECT jenis, kategori, seri_visual, qty, panjang_m, tinggi_m, biaya, status
        FROM kv_visual WHERE store_code=? ORDER BY kategori, jenis
    """, (kode,))]
    c.close()

    total_qty = sum(int(a.get("qty") or 0) for a in aset)
    kv_qty = sum(int(k.get("qty") or 0) for k in kv)
    kv_biaya = sum(float(k.get("biaya") or 0) for k in kv)
    return {
        "ok": True,
        "toko": dict(t),
        "posm": dict(pt) if pt else None,
        "aset": aset,
        "kv": kv,
        "ringkas": {
            "item_aset": len(aset), "qty_aset": total_qty,
            "item_kv": len(kv), "qty_kv": kv_qty, "biaya_kv": kv_biaya,
            "kategori": len({a.get("category") for a in aset if a.get("category")}),
        },
    }


DIM = {
    "region": "COALESCE(NULLIF(a.region_canonical,''), NULLIF(t.region_canonical,''), '-')",
    "rsm": "COALESCE(NULLIF(pt.rsm,''), NULLIF(t.regional_manager,''), '-')",
    "abm": "COALESCE(NULLIF(pt.abm,''), NULLIF(t.area_manager,''), '-')",
}
KVDIM = {
    "region": "COALESCE(NULLIF(t.region_canonical,''), '-')",
    "rsm": "COALESCE(NULLIF(v.rsm,''), NULLIF(pt.rsm,''), '-')",
    "abm": "COALESCE(NULLIF(v.abm,''), NULLIF(pt.abm,''), NULLIF(t.area_manager,''), '-')",
}


def rekap(dim: str = "region") -> list[dict]:
    dim = dim if dim in DIM else "region"
    c = conn()
    aset = c.execute(f"""
        SELECT {DIM[dim]} AS nama,
               COUNT(DISTINCT a.store_code) AS toko,
               COUNT(*) AS item,
               COALESCE(SUM(a.qty),0) AS qty
        FROM aset_branding a
        LEFT JOIN toko t ON t.store_code = a.store_code
        LEFT JOIN posm_target pt ON pt.store_code = a.store_code
        GROUP BY nama ORDER BY qty DESC
    """).fetchall()
    kv = c.execute(f"""
        SELECT {KVDIM[dim]} AS nama,
               COUNT(DISTINCT v.store_code) AS toko_kv,
               COALESCE(SUM(v.qty),0) AS qty_kv,
               COALESCE(SUM(v.biaya),0) AS biaya_kv
        FROM kv_visual v
        LEFT JOIN toko t ON t.store_code = v.store_code
        LEFT JOIN posm_target pt ON pt.store_code = v.store_code
        GROUP BY nama
    """).fetchall()
    c.close()
    peta = {r["nama"]: dict(r) for r in kv}
    hasil = []
    for r in aset:
        d = dict(r)
        k = peta.pop(d["nama"], {})
        d["toko_kv"] = k.get("toko_kv", 0)
        d["qty_kv"] = k.get("qty_kv", 0)
        d["biaya_kv"] = k.get("biaya_kv", 0)
        hasil.append(d)
    for nama, k in peta.items():
        hasil.append({"nama": nama, "toko": 0, "item": 0, "qty": 0,
                      "toko_kv": k.get("toko_kv", 0), "qty_kv": k.get("qty_kv", 0),
                      "biaya_kv": k.get("biaya_kv", 0)})
    hasil.sort(key=lambda x: -(x["qty"] or 0))
    return hasil


def ringkas() -> dict:
    c = conn()
    r = c.execute("""SELECT COUNT(DISTINCT store_code) toko, COUNT(*) item,
                            COALESCE(SUM(qty),0) qty FROM aset_branding""").fetchone()
    kv = c.execute("""SELECT COUNT(DISTINCT store_code) toko, COALESCE(SUM(qty),0) qty,
                             COALESCE(SUM(biaya),0) biaya FROM kv_visual""").fetchone()
    kat = c.execute("""SELECT category, COUNT(*) item, COALESCE(SUM(qty),0) qty
                       FROM aset_branding GROUP BY category ORDER BY qty DESC LIMIT 8""").fetchall()
    c.close()
    return {"toko": r["toko"], "item": r["item"], "qty": r["qty"],
            "kv_toko": kv["toko"], "kv_qty": kv["qty"], "kv_biaya": kv["biaya"],
            "kategori": [dict(x) for x in kat]}
