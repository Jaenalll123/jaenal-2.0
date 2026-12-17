"""Perencanaan POSM new product launch.

Upload 4 sumber:
  1. master toko aktif
  2. data toko berpromotor
  3. list POSM + harga satuan
  4. data penjualan 3-4 bulan terakhir

Parser dibuat toleran: header multi-baris, spasi/enter, banyak sheet.
"""

from __future__ import annotations

import io
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "data" / "aset_branding.db"


def bersih(v) -> str | None:
    if v is None:
        return None
    s = str(v).replace("\xa0", " ").strip()
    return s or None


def angka(v) -> float:
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).replace("Rp", "").replace(" ", "")
    if not s:
        return 0.0
    s = s.replace(".", "").replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _norm(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip().lower()


def _baca_terbaik(data: bytes, kunci: tuple[str, ...]):
    """Pilih sheet dengan header paling cocok, lalu baca seluruh barisnya."""
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    kandidat = []
    for nama in wb.sheetnames[:20]:
        ws = wb[nama]
        try:
            ws.reset_dimensions()
        except Exception:  # noqa: BLE001
            pass
        sampel = []
        for i, baris in enumerate(ws.iter_rows(values_only=True)):
            sampel.append(baris)
            if i >= 30:
                break
        h = _cari_header(sampel, kunci)
        if h:
            kandidat.append((h[2], nama))
    wb.close()
    if not kandidat:
        raise ValueError("Header tidak dikenali. Kolom yang dicari: " + ", ".join(kunci))
    kandidat.sort(reverse=True)
    nama = kandidat[0][1]

    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    ws = wb[nama]
    try:
        ws.reset_dimensions()
    except Exception:  # noqa: BLE001
        pass
    rows = list(ws.iter_rows(values_only=True))
    wb.close()
    h = _cari_header(rows, kunci)
    if not h:
        raise ValueError(f"Sheet '{nama}': header hilang saat pembacaan penuh.")
    return nama, rows, h[0], h[1]


def _cari_header(rows: list[tuple], kunci: tuple[str, ...], maks: int = 20):
    for i, r in enumerate(rows[:maks]):
        idx = {}
        for j, c in enumerate(r):
            t = _norm(c)
            if t:
                idx.setdefault(t, j)
        teks = list(idx.keys())
        cocok = 0
        for k in kunci:
            if any(k in t for t in teks):
                cocok += 1
        if cocok:
            return i, idx, cocok
    return None


def _kol(idx: dict[str, int], *calon: str) -> int | None:
    for c in calon:
        for h, i in idx.items():
            if c in h:
                return i
    return None


def _pilih_sheet(sheets: dict[str, list[tuple]], kunci: tuple[str, ...]):
    terbaik = None
    for nama, rows in sheets.items():
        h = _cari_header(rows, kunci)
        if not h:
            continue
        hi, idx, cocok = h
        if terbaik is None or cocok > terbaik[0]:
            terbaik = (cocok, nama, rows, hi, idx)
    if not terbaik:
        raise ValueError(
            "Header tidak dikenali. Kolom yang dicari: " + ", ".join(kunci) +
            ". Pastikan file berisi kolom tersebut.")
    _, nama, rows, hi, idx = terbaik
    return nama, rows, hi, idx


def _bulan(v) -> str | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return f"{v.year}-{v.month:02d}"
    s = str(v).strip()
    m = re.search(r"(20\d{2})[-/](\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}"
    m = re.search(r"(\d{1,2})[-/](\d{1,2})[-/](20\d{2})", s)
    if m:
        return f"{m.group(3)}-{int(m.group(2)):02d}"
    for fmt in ("%b-%y", "%B %Y", "%b %Y", "%d-%b-%y"):
        try:
            return datetime.strptime(s.title(), fmt).strftime("%Y-%m")
        except ValueError:
            pass
    return None


# ---------------- simpan ----------------

def simpan_toko(data: bytes, db: Path) -> dict:
    nama, rows, hi, idx = _baca_terbaik(
        data, ("store code", "store name", "store type", "store status"))
    i_code = _kol(idx, "store code", "kode toko")
    if i_code is None:
        raise ValueError(f"Sheet '{nama}': kolom Store Code tidak ditemukan.")
    i_name = _kol(idx, "store name", "nama toko")
    i_type = _kol(idx, "store type", "tipe")
    i_seg = _kol(idx, "category", "segment", "segmen")
    i_status = _kol(idx, "store status", "status")
    i_prov = _kol(idx, "province", "provinsi")
    i_city = _kol(idx, "city", "kota")
    i_region = _kol(idx, "sale organization(medium)", "region", "regional")

    conn = sqlite3.connect(db)
    conn.execute("DROP TABLE IF EXISTS launch_toko")
    conn.execute("""CREATE TABLE launch_toko (
        store_code TEXT PRIMARY KEY, store_name TEXT, store_type TEXT, segmen TEXT,
        status TEXT, province TEXT, city TEXT, region TEXT, online INTEGER, promotor INTEGER)""")
    jumlah = 0
    for r in rows[hi + 1:]:
        code = bersih(r[i_code]) if i_code < len(r) else None
        if not code:
            continue
        code = code.upper().replace(" ", "")
        ambil = lambda k: bersih(r[k]) if k is not None and k < len(r) else None
        nama_toko = ambil(i_name)
        tipe = ambil(i_type)
        segmen = ambil(i_seg)
        conn.execute(
            "INSERT OR REPLACE INTO launch_toko (store_code, store_name, store_type, segmen, "
            "status, province, city, region, online, promotor) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
            (code, nama_toko, tipe, segmen, ambil(i_status), ambil(i_prov), ambil(i_city),
             ambil(i_region),
             1 if (nama_toko or "").strip().upper().startswith("V_") else 0))
        jumlah += 1
    conn.commit()
    conn.close()
    if not jumlah:
        raise ValueError(f"Sheet '{nama}': header ditemukan tetapi tidak ada baris bertoko.")
    return {"toko": jumlah, "sheet": nama, "kolom": sorted(idx)[:8]}


def simpan_promotor(data: bytes, db: Path) -> dict:
    nama, rows, hi, idx = _baca_terbaik(data, ("store code", "personel code"))
    i_code = _kol(idx, "store code", "kode toko")
    if i_code is None:
        raise ValueError(f"Sheet '{nama}': kolom STORE CODE tidak ditemukan.")
    kode = set()
    for r in rows[hi + 1:]:
        c = bersih(r[i_code]) if i_code < len(r) else None
        if c:
            kode.add(c.upper().replace(" ", ""))
    conn = sqlite3.connect(db)
    conn.execute("UPDATE launch_toko SET promotor = 0")
    conn.executemany("UPDATE launch_toko SET promotor = 1 WHERE store_code = ?",
                     [(k,) for k in kode])
    terpasang = conn.execute("SELECT COUNT(*) FROM launch_toko WHERE promotor = 1").fetchone()[0]
    conn.commit()
    conn.close()
    return {"promotor": len(kode), "cocok": terpasang, "sheet": nama}


def simpan_posm(data: bytes, db: Path) -> dict:
    nama, rows, hi, idx = _baca_terbaik(
        data, ("material", "nama barang", "item", "harga", "price"))
    i_mat = _kol(idx, "material", "nama barang", "item", "description", "deskripsi")
    i_harga = _kol(idx, "harga", "price", "unit price", "nilai")
    if i_mat is None or i_harga is None:
        raise ValueError(f"Sheet '{nama}': butuh kolom material/barang dan harga.")
    i_kat = _kol(idx, "kategori", "segment", "store type", "tipe")
    i_qty = _kol(idx, "qty", "jumlah", "quantity", "pcs")

    conn = sqlite3.connect(db)
    conn.execute("DROP TABLE IF EXISTS launch_posm")
    conn.execute("""CREATE TABLE launch_posm (
        id INTEGER PRIMARY KEY, kategori TEXT, material TEXT, harga REAL, qty_per_toko REAL)""")
    jumlah = 0
    for r in rows[hi + 1:]:
        mat = bersih(r[i_mat]) if i_mat < len(r) else None
        if not mat:
            continue
        harga = angka(r[i_harga]) if i_harga < len(r) else 0
        kat = bersih(r[i_kat]) if i_kat is not None and i_kat < len(r) else None
        qty = angka(r[i_qty]) if i_qty is not None and i_qty < len(r) else 1
        conn.execute(
            "INSERT INTO launch_posm (kategori, material, harga, qty_per_toko) VALUES (?, ?, ?, ?)",
            (kat.upper() if kat else None, mat, harga, qty or 1))
        jumlah += 1
    conn.commit()
    conn.close()
    if not jumlah:
        raise ValueError(f"Sheet '{nama}': tidak ada baris material.")
    return {"posm": jumlah, "sheet": nama, "kolom": sorted(idx)[:8]}


def simpan_penjualan(data: bytes, db: Path) -> dict:
    nama, rows, hi, idx = _baca_terbaik(
        data, ("store code", "seri", "model", "bulan", "tanggal"))
    i_code = _kol(idx, "store code", "kode toko")
    if i_code is None:
        raise ValueError(f"Sheet '{nama}': kolom Store Code tidak ditemukan.")
    i_seri = _kol(idx, "series", "seri", "produk")
    i_spu = _kol(idx, "spu name", "spu", "model")
    i_bulan = _kol(idx, "activate time", "sale time", "bulan", "tanggal", "date",
                   "time", "periode")
    i_qty = _kol(idx, "qty", "quantity", "terjual", "unit", "pcs")
    i_nilai = _kol(idx, "nilai", "amount", "total", "so price", "st price", "si price",
                   "harga", "price", "revenue")

    conn = sqlite3.connect(db)
    conn.execute("DROP TABLE IF EXISTS launch_penjualan")
    conn.execute("""CREATE TABLE launch_penjualan (
        id INTEGER PRIMARY KEY, store_code TEXT, seri TEXT, spu TEXT, bulan TEXT,
        qty REAL, nilai REAL)""")
    jumlah = 0
    for r in rows[hi + 1:]:
        code = bersih(r[i_code]) if i_code < len(r) else None
        if not code:
            continue
        seri = bersih(r[i_seri]) if i_seri is not None and i_seri < len(r) else None
        spu = bersih(r[i_spu]) if i_spu is not None and i_spu < len(r) else None
        bulan = _bulan(r[i_bulan]) if i_bulan is not None and i_bulan < len(r) else None
        qty = angka(r[i_qty]) if i_qty is not None and i_qty < len(r) else 0
        nilai = angka(r[i_nilai]) if i_nilai is not None and i_nilai < len(r) else 0
        if not qty:
            qty = 1  # file penjualan IMEI: 1 baris = 1 unit terjual
        if not nilai:
            nilai = qty
        conn.execute(
            "INSERT INTO launch_penjualan (store_code, seri, spu, bulan, qty, nilai) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (code.upper().replace(" ", ""), seri, spu, bulan, qty, nilai or qty))
        jumlah += 1
    conn.commit()
    conn.close()
    if not jumlah:
        raise ValueError(f"Sheet '{nama}': tidak ada baris penjualan.")
    return {"penjualan": jumlah, "sheet": nama, "kolom": sorted(idx)[:8]}


def impor_bytes(jenis: str, data: bytes, db: Path = DB) -> dict:
    if jenis == "toko":
        return simpan_toko(data, db)
    if jenis == "promotor":
        return simpan_promotor(data, db)
    if jenis == "posm":
        return simpan_posm(data, db)
    if jenis == "penjualan":
        return simpan_penjualan(data, db)
    raise ValueError("Jenis file tidak dikenal.")
