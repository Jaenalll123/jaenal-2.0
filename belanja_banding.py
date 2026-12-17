"""Query dan perbandingan pembelian supplier vs data master."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from belanja_supplier import DB as SUP_DB

BASE = Path(__file__).resolve().parent
MASTER_DB = BASE / "data" / "aset_branding.db"


def _conn(path: Path) -> sqlite3.Connection:
    c = sqlite3.connect(path)
    c.row_factory = sqlite3.Row
    return c


def _norm(s: str) -> str:
    s = str(s or "").upper()
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def ringkas() -> dict:
    c = _conn(SUP_DB)
    total = c.execute("""SELECT COUNT(*) baris, COALESCE(SUM(qty),0) qty,
                                COUNT(DISTINCT goods) material,
                                MIN(tanggal) awal, MAX(tanggal) akhir FROM belanja""").fetchone()
    tahun = [dict(r) for r in c.execute("""SELECT tahun, COUNT(*) baris, SUM(qty) qty
                                           FROM belanja GROUP BY tahun ORDER BY tahun""")]
    area = [dict(r) for r in c.execute("""SELECT COALESCE(NULLIF(area,''),'-') area,
                                                 COUNT(*) baris, SUM(qty) qty
                                          FROM belanja GROUP BY area ORDER BY qty DESC""")]
    c.close()
    return {**dict(total), "tahun": tahun, "area": area}


def per_material(q: str = "", limit: int = 300) -> list[dict]:
    c = _conn(SUP_DB)
    sql = """SELECT goods material, COUNT(*) baris, COALESCE(SUM(qty),0) qty,
                    MIN(tanggal) awal, MAX(tanggal) akhir, COUNT(DISTINCT bulan) bulan
             FROM belanja"""
    args: list = []
    if q:
        sql += " WHERE UPPER(goods) LIKE ?"
        args.append(f"%{q.upper()}%")
    sql += " GROUP BY goods ORDER BY qty DESC LIMIT ?"
    args.append(limit)
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    return rows


def per_bulan(tahun: str = "") -> list[dict]:
    c = _conn(SUP_DB)
    sql = """SELECT bulan, COUNT(*) baris, COALESCE(SUM(qty),0) qty
             FROM belanja"""
    args: list = []
    if tahun:
        sql += " WHERE tahun=?"
        args.append(int(tahun))
    sql += " GROUP BY bulan ORDER BY bulan"
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    return rows


def detail(q: str = "", tahun: str = "", limit: int = 300) -> list[dict]:
    c = _conn(SUP_DB)
    sql = """SELECT tanggal, area, city, goods material, qty, unit, surat_jalan, toko, sumber
             FROM belanja WHERE 1=1"""
    args: list = []
    if q:
        sql += " AND (UPPER(goods) LIKE ? OR UPPER(surat_jalan) LIKE ? OR UPPER(toko) LIKE ?)"
        args += [f"%{q.upper()}%"] * 3
    if tahun:
        sql += " AND tahun=?"
        args.append(int(tahun))
    sql += " ORDER BY tanggal DESC, id DESC LIMIT ?"
    args.append(limit)
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    return rows


def bandingkan(limit: int = 300) -> dict:
    """Bandingkan qty supplier dengan pembelian_aset (master)."""
    s = _conn(SUP_DB)
    sup = {}
    for r in s.execute("""SELECT goods, SUM(qty) qty, COUNT(*) baris,
                                 MIN(tanggal) awal, MAX(tanggal) akhir
                          FROM belanja GROUP BY goods"""):
        key = _norm(r["goods"])
        if key in sup:
            sup[key]["supplier"] += float(r["qty"] or 0)
            sup[key]["baris"] += r["baris"]
            sup[key]["awal"] = min(sup[key]["awal"], r["awal"])
            sup[key]["akhir"] = max(sup[key]["akhir"], r["akhir"])
        else:
            sup[key] = {"nama": r["goods"], "supplier": float(r["qty"] or 0),
                        "baris": r["baris"], "awal": r["awal"], "akhir": r["akhir"]}
    s.close()

    m = _conn(MASTER_DB)
    master = {}
    try:
        for r in m.execute("""SELECT goods, SUM(qty) qty, COUNT(*) baris
                              FROM pembelian_aset GROUP BY goods"""):
            key = _norm(r["goods"])
            if key in master:
                master[key]["master"] += float(r["qty"] or 0)
                master[key]["baris"] += r["baris"]
            else:
                master[key] = {"nama": r["goods"], "master": float(r["qty"] or 0), "baris": r["baris"]}
    except sqlite3.Error:
        pass
    m.close()

    hasil = []
    for key, a in sup.items():
        b = master.pop(key, None)
        qty_m = b["master"] if b else 0.0
        selisih = a["supplier"] - qty_m
        hasil.append({
            "material": a["nama"], "supplier": a["supplier"], "master": qty_m,
            "selisih": selisih,
            "persen": (selisih / qty_m * 100) if qty_m else None,
            "status": ("sesuai" if abs(selisih) < 1 and qty_m else
                       "lebih" if selisih > 0 else
                       "kurang" if qty_m else "tidak_ada_di_master"),
            "baris_supplier": a["baris"], "awal": a["awal"], "akhir": a["akhir"],
        })
    for key, b in master.items():
        hasil.append({"material": b["nama"], "supplier": 0.0, "master": b["master"],
                      "selisih": -b["master"], "persen": None,
                      "status": "hanya_master", "baris_supplier": 0, "awal": "", "akhir": ""})
    hasil.sort(key=lambda x: -abs(x["selisih"]))
    total_sup = sum(x["supplier"] for x in hasil)
    total_m = sum(x["master"] for x in hasil)
    return {"total_supplier": total_sup, "total_master": total_m,
            "selisih": total_sup - total_m, "baris": hasil[:limit],
            "jumlah_material": len(hasil),
            "sesuai": sum(1 for x in hasil if x["status"] == "sesuai"),
            "lebih": sum(1 for x in hasil if x["status"] == "lebih"),
            "kurang": sum(1 for x in hasil if x["status"] == "kurang"),
            "tidak_ada": sum(1 for x in hasil if x["status"] == "tidak_ada_di_master")}
