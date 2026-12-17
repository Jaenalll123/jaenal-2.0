"""Impor pembelian POP/POSM dari file supplier ke database terpisah."""

from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path

import openpyxl

BASE = Path(__file__).resolve().parent
DB = BASE / "data" / "belanja_supplier.db"


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS belanja (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sumber TEXT, tanggal TEXT, tahun INTEGER, bulan TEXT,
        area TEXT, city TEXT, material TEXT, goods TEXT,
        qty REAL, unit TEXT, surat_jalan TEXT, toko TEXT, po TEXT,
        abm TEXT, amm TEXT, barang_cn TEXT)""")
    c.execute("CREATE INDEX IF NOT EXISTS idx_belanja_mat ON belanja(goods)")
    c.execute("CREATE INDEX IF NOT EXISTS idx_belanja_bulan ON belanja(bulan)")
    c.commit()
    return c


def _teks(v) -> str:
    if v is None:
        return ""
    return re.sub(r"\s+", " ", str(v)).strip()


def _angka(v) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace(",", "").replace(" ", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _tanggal(v) -> str:
    if isinstance(v, datetime):
        return v.date().isoformat()
    s = _teks(v)
    m = re.search(r"(20\d{2})[-/](\d{1,2})[-/](\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return ""


def _kolom(header: list[str]) -> dict[str, int]:
    idx = {}
    for i, h in enumerate(header):
        t = h.lower()
        if "date" in t or "日期" in t:
            idx.setdefault("tanggal", i)
        elif "area" in t or "区域" in t:
            idx.setdefault("area", i)
        elif "city" in t or "城市" in t:
            idx.setdefault("city", i)
        elif "qty" in t or "数量" in t:
            idx.setdefault("qty", i)
        elif "goods" in t:
            idx.setdefault("goods", i)
        elif "surat jalan" in t or "送货单" in t:
            idx.setdefault("sj", i)
        elif "门店" in t or "toko" in t:
            idx.setdefault("toko", i)
        elif "订单" in t or t.strip() == "po":
            idx.setdefault("po", i)
        elif "abm" in t:
            idx.setdefault("abm", i)
        elif "amm" in t:
            idx.setdefault("amm", i)
        elif "产品明细" in t:
            idx.setdefault("cn", i)
        elif "规格" in t or t.strip() == "unit":
            idx.setdefault("unit", i)
    return idx


def impor(path: Path) -> dict:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    c = conn()
    c.execute("DELETE FROM belanja")
    total = 0
    per_sheet = {}

    for ws in wb.worksheets:
        rows = list(ws.iter_rows(values_only=True))
        if not rows:
            continue
        # cari baris header transaksi
        hi, kol = None, {}
        for i, r in enumerate(rows[:15]):
            t = [_teks(x) for x in r]
            k = _kolom(t)
            if ("tanggal" in k) and ("qty" in k or "goods" in k or "cn" in k):
                hi, kol = i, k
                break

        n = 0
        if hi is not None and "tanggal" in kol:
            for r in rows[hi + 1:]:
                if not r or len(r) <= max(kol.values()):
                    continue
                tanggal = _tanggal(r[kol["tanggal"]])
                qty = _angka(r[kol["qty"]]) if "qty" in kol else 0
                if not tanggal or qty <= 0:
                    continue
                goods = _teks(r[kol["goods"]]) if "goods" in kol else ""
                cn = _teks(r[kol["cn"]]) if "cn" in kol else ""
                material = goods or cn
                if not material:
                    continue
                area = _teks(r[kol["area"]]) if "area" in kol else ""
                city = _teks(r[kol["city"]]) if "city" in kol else ""
                c.execute("""INSERT INTO belanja (sumber, tanggal, tahun, bulan, area, city,
                             material, goods, qty, unit, surat_jalan, toko, po, abm, amm, barang_cn)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (ws.title, tanggal, int(tanggal[:4]), tanggal[:7], area, city,
                           material, goods or cn, qty,
                           _teks(r[kol["unit"]]) if "unit" in kol else "",
                           _teks(r[kol["sj"]]) if "sj" in kol else "",
                           _teks(r[kol["toko"]]) if "toko" in kol else "",
                           _teks(r[kol["po"]]) if "po" in kol else "",
                           _teks(r[kol["abm"]]) if "abm" in kol else "",
                           _teks(r[kol["amm"]]) if "amm" in kol else "",
                           cn))
                n += 1
        elif ws.title.lower().startswith("sheet"):
            # format matriks 2023: material di kolom, metadata di kanan
            header = [_teks(x) for x in rows[1]] if len(rows) > 1 else []
            sj_col = next((i for i, h in enumerate(header) if "surat jalan" in h.lower()), len(header))
            for r in rows[4:]:
                if not r or len(r) < 4:
                    continue
                tanggal = _tanggal(r[2]) if len(r) > 2 else ""
                if not tanggal:
                    continue
                for j in range(3, min(sj_col, len(r))):
                    qty = _angka(r[j])
                    nama = header[j] if j < len(header) else ""
                    if qty > 0 and nama:
                        c.execute("""INSERT INTO belanja (sumber, tanggal, tahun, bulan, area, city,
                                     material, goods, qty, unit, surat_jalan, toko, po, abm, amm, barang_cn)
                                     VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                                  (ws.title, tanggal, int(tanggal[:4]), tanggal[:7],
                                   _teks(r[0]), _teks(r[1]), nama, nama, qty, "",
                                   _teks(r[sj_col]) if sj_col < len(r) else "", "", "", "", "", ""))
                        n += 1
        per_sheet[ws.title] = n
        total += n

    c.commit()
    c.close()
    wb.close()
    return {"total": total, "per_sheet": per_sheet}


def statistik() -> dict:
    c = conn()
    row = c.execute("""SELECT COUNT(*) baris, COALESCE(SUM(qty),0) qty,
                              COUNT(DISTINCT goods) material,
                              MIN(tanggal) awal, MAX(tanggal) akhir FROM belanja""").fetchone()
    tahun = [dict(r) for r in c.execute("""SELECT tahun, COUNT(*) baris, SUM(qty) qty
                                           FROM belanja GROUP BY tahun ORDER BY tahun""")]
    c.close()
    return {**dict(row), "tahun": tahun}


if __name__ == "__main__":
    import sys
    p = Path(sys.argv[1]) if len(sys.argv) > 1 else BASE / "data" / "_tmp" / "belanja" / "plan_area_a.xlsx"
    print(impor(p))
    print(statistik())
