"""Cocokkan daftar harga (HARGA REALME.xlsx) dengan nama material pembelian.

Menghasilkan tabel `harga_material` yang dipakai hitung_nilai_aset.py.

Pencocokan memakai normalisasi teks + wajib cocok pada ukuran (mis. 1200X800X900)
agar tidak tertukar antar varian. Item yang tidak yakin dibiarkan kosong.

Jalankan:
    python import_harga.py
"""

from __future__ import annotations

import argparse
import difflib
import re
import sqlite3
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\HARGA REALME .xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"

# koreksi manual untuk item yang secara otomatis tidak akurat
OVERRIDES = {
    "RL MEJA DEMO NL 1200X800X900 MM": None,   # tidak ada varian 800 di data pembelian
    "RL MEJA DEMO NL 1200X700X900 MM TANPA LABEL HARGA": None,
    "RL TENDA PAYUNG KAKI ISI AIR": None,
    "REALME ROLL UP BANNER 600X1600 MM": None,
    "RL- BALON GAPURA SATU - 8M": None,   # data pembelian hanya punya varian DUA
    "RL- TENDA PAYUNG KAKI ISI AIR": None,
    "AIR BLOWER 180W/180W  POMPA UDARA": None,
    "AIR BLOWER 550W / 550W  POMPA UDARA": None,
    "NEON BOX KAIN  MM": None,            # harga per m2, bukan per unit
    "AIR BLOWER 180W 180W POMPA UDARA": None,
    "AIR BLOWER 550W 550W POMPA UDARA": None,
    "NEON BOX KAIN MM": None,
}


def norm(text: str) -> str:
    s = str(text or "").upper().replace("*", "X").replace("×", "X")
    s = re.sub(r"[\u4e00-\u9fff]+", " ", s)
    s = re.sub(r"[^A-Z0-9X]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    # 600 X 860  ->  600X860
    s = re.sub(r"(\d)\s+X\s*(\d)", r"\1X\2", s)
    return s


def dims(text: str) -> set[str]:
    s = str(text or "").upper().replace("*", "X")
    found = set(re.findall(r"\d{2,4}X\d{2,4}(?:X\d{2,4})?", s))
    found |= set(re.findall(r"\b\d{2,3}\s?W\b", s))
    return {f.replace(" ", "") for f in found}


def load_prices(path: Path) -> list[dict]:
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["ABCD"]
    items: list[dict] = []
    for row in ws.iter_rows(min_row=5, max_row=ws.max_row, values_only=True):
        code, cn, sysname, size, unit, ab, cd = row[1], row[2], row[3], row[4], row[5], row[6], row[7]
        if not sysname and not cn:
            continue
        try:
            harga_ab = float(ab) if ab not in (None, "") else None
        except (TypeError, ValueError):
            harga_ab = None
        try:
            harga_cd = float(cd) if cd not in (None, "") else None
        except (TypeError, ValueError):
            harga_cd = None
        if not harga_ab and not harga_cd:
            continue
        items.append({
            "code": str(code).strip() if code else None,
            "nama_cn": str(cn or "").strip(),
            "nama_sys": str(sysname or "").strip(),
            "ukuran": str(size or "").strip(),
            "unit": str(unit or "").strip(),
            "harga_ab": harga_ab,
            "harga_cd": harga_cd,
        })
    wb.close()
    return items


def best_match(item: dict, goods: list[tuple[str, float]]) -> tuple[str | None, float, str]:
    target = norm(item["nama_sys"]) or norm(item["nama_cn"])
    if not target:
        return None, 0.0, "kosong"
    if item["nama_sys"] in OVERRIDES:
        manual = OVERRIDES[item["nama_sys"]]
        return (manual, 1.0, "manual") if manual else (None, 0.0, "dilewati")

    target_dims = dims(item["nama_sys"]) | dims(item["ukuran"])
    best, best_score = None, 0.0
    for name, _qty in goods:
        ng = norm(name)
        if not ng:
            continue
        score = difflib.SequenceMatcher(None, target, ng).ratio()
        if target in ng or ng in target:
            score = max(score, 0.93)
        goods_dims = dims(name)
        if target_dims and goods_dims and target_dims != goods_dims:
            score -= 0.45
        if score > best_score:
            best, best_score = name, score
    if best_score >= 0.86:
        return best, best_score, "otomatis"
    return None, best_score, "tidak yakin"


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor daftar harga dan cocokkan ke material")
    ap.add_argument("--xlsx", default=str(DEFAULT_XLSX))
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    src = Path(args.xlsx)
    if not src.exists():
        raise SystemExit(f"File tidak ditemukan: {src}")
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    prices = load_prices(src)
    conn = sqlite3.connect(db_path)
    goods = conn.execute(
        "SELECT goods, SUM(qty) FROM pembelian_aset WHERE goods IS NOT NULL GROUP BY goods"
    ).fetchall()

    hasil = []
    print(f"{'status':10s} {'keyakinan':9s} nama harga -> material pembelian")
    for item in prices:
        match, score, status = best_match(item, goods)
        harga = item["harga_ab"] or item["harga_cd"]
        hasil.append({
            "goods": match,
            "harga_satuan": harga,
            "harga_ab": item["harga_ab"],
            "harga_cd": item["harga_cd"],
            "code": item["code"],
            "nama_harga": item["nama_sys"] or item["nama_cn"],
            "metode": status,
        })
        tanda = "OK" if match else "--"
        print(f"{tanda:10s} {score:8.2f}  {(item['nama_sys'] or item['nama_cn'])[:44]:44s} -> {str(match)[:40]}")

    cocok = [h for h in hasil if h["goods"]]
    conn.execute("DROP TABLE IF EXISTS harga_material")
    conn.execute("""
        CREATE TABLE harga_material (
            goods TEXT PRIMARY KEY,
            harga_satuan REAL,
            harga_ab REAL,
            harga_cd REAL,
            code TEXT,
            nama_harga TEXT,
            metode TEXT,
            sumber TEXT
        )""")
    conn.executemany(
        "INSERT OR REPLACE INTO harga_material (goods, harga_satuan, harga_ab, harga_cd, "
        "code, nama_harga, metode, sumber) VALUES (:goods, :harga_satuan, :harga_ab, :harga_cd, "
        ":code, :nama_harga, :metode, 'HARGA REALME.xlsx')",
        cocok,
    )
    conn.commit()

    total_qty = sum(q for _g, q in goods) or 1
    qty_cocok = conn.execute(
        "SELECT SUM(p.qty) FROM pembelian_aset p JOIN harga_material h ON h.goods = p.goods"
    ).fetchone()[0] or 0
    nilai = conn.execute(
        "SELECT SUM(p.qty * h.harga_satuan) FROM pembelian_aset p "
        "JOIN harga_material h ON h.goods = p.goods"
    ).fetchone()[0] or 0

    print(f"\nItem harga        : {len(prices)}")
    print(f"Berhasil dicocokkan: {len(cocok)} material")
    print(f"Cakupan qty       : {qty_cocok/total_qty*100:.1f}% dari {total_qty:,.0f} unit")
    print(f"Estimasi nilai    : Rp {nilai:,.0f}".replace(",", "."))
    conn.close()


if __name__ == "__main__":
    main()
