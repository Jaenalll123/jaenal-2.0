"""ETL pencapaian instalasi POSM (new product launch).

Sumber: TARGET STORE UPDATE UNTUK GMI 26.10.2026.xlsx
Sheet: MASTER_TARGET, REPORT BY GS, REPORT BY MANUAL.

Bisa dipakai:
    python import_posm.py                 # baca file default
    python import_posm.py --xlsx file.xlsx
    import import_posm; import_posm.impor_bytes(data, db_path)
"""

from __future__ import annotations

import argparse
import io
import sqlite3
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(
    r"D:\#DIMAS\#PROGRAM PUSAT\#PRODUCT LAUNCHING\C01"
    r"\TARGET STORE UPDATE UNTUK GMI 26.10.2026.xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"


def bersih(v) -> str | None:
    if v is None:
        return None
    s = str(v).replace("\xa0", " ").strip()
    return s or None


def kode(v) -> str | None:
    s = bersih(v)
    if not s:
        return None
    s = s.upper().replace(" ", "")
    return s if len(s) >= 6 else None


def _peta_kolom(header: list[str], kunci: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """Cari indeks kolom berdasarkan nama header (toleran variasi)."""
    hasil: dict[str, int] = {}
    for nama, calon in kunci.items():
        for i, h in enumerate(header):
            hu = (h or "").strip().lower()
            if any(c.lower() == hu or c.lower() in hu for c in calon):
                hasil[nama] = i
                break
    return hasil


def _cari_sheet(wb, nama: str):
    for s in wb.sheetnames:
        if s.strip().lower() == nama.lower():
            return wb[s]
    for s in wb.sheetnames:
        if nama.lower() in s.strip().lower():
            return wb[s]
    return None


def baca_workbook(wb) -> dict:
    """Baca ketiga sheet menjadi list data (tanpa menyentuh database)."""
    ws = _cari_sheet(wb, "MASTER_TARGET")
    if ws is None:
        raise ValueError("Sheet MASTER_TARGET tidak ditemukan.")
    baris = list(ws.iter_rows(values_only=True))
    hdr_i = next((i for i, r in enumerate(baris[:15])
                  if any((c or "").strip().lower() == "store code" for c in r)), 0)
    header = [str(c or "") for c in baris[hdr_i]]
    kol = _peta_kolom(header, {
        "code": ("store code",), "name": ("store name",), "segment": ("segment",),
        "status": ("aktifasi toko", "store status"), "promotor": ("toko ber promotor",),
        "target": ("on list target",), "rsm": ("rsm baru", "rsm"),
        "abm": ("abm baru", "abm"), "dm": ("dm baru", "dm"),
    })
    if "code" not in kol:
        raise ValueError("Kolom Store Code tidak ditemukan di MASTER_TARGET.")

    target = []
    for r in baris[hdr_i + 1:]:
        sc = kode(r[kol["code"]]) if kol["code"] < len(r) else None
        if not sc:
            continue
        ambil = lambda k: bersih(r[kol[k]]) if k in kol and kol[k] < len(r) else None
        target.append({"store_code": sc, "store_name": ambil("name"), "segment": ambil("segment"),
                       "status_toko": ambil("status"), "promotor": ambil("promotor"),
                       "on_target": ambil("target"), "rsm": ambil("rsm"),
                       "abm": ambil("abm"), "dm": ambil("dm")})

    def baca_laporan(nama_sheet: str, kunci_kode: str) -> list[dict]:
        ws2 = _cari_sheet(wb, nama_sheet)
        if ws2 is None:
            return []
        rows = list(ws2.iter_rows(values_only=True))
        hi = next((i for i, r in enumerate(rows[:10])
                   if any((c or "").strip().lower() == kunci_kode for c in r)), 0)
        hd = [str(c or "") for c in rows[hi]]
        kk = _peta_kolom(hd, {"code": (kunci_kode,), "name": ("store name",),
                              "rsm": ("rsm", "regional sale manager"),
                              "abm": ("abm", "area sale manager"),
                              "dm": ("dm", "salesman"),
                              "province": ("province",), "city": ("city",)})
        if "code" not in kk:
            return []
        hasil = []
        for r in rows[hi + 1:]:
            sc = kode(r[kk["code"]]) if kk["code"] < len(r) else None
            if not sc:
                continue
            ambil = lambda k: bersih(r[kk[k]]) if k in kk and kk[k] < len(r) else None
            hasil.append({"store_code": sc, "store_name": ambil("name"), "rsm": ambil("rsm"),
                          "abm": ambil("abm"), "dm": ambil("dm"),
                          "province": ambil("province"), "city": ambil("city")})
        return hasil

    gs = baca_laporan("REPORT BY GS", "store code")
    manual = baca_laporan("REPORT BY MANUAL", "store code")

    if not target:
        raise ValueError("MASTER_TARGET tidak berisi data toko.")
    return {"target": target, "gs": gs, "manual": manual}


def simpan(conn: sqlite3.Connection, data: dict) -> dict:
    target, gs, manual = data["target"], data["gs"], data["manual"]
    kode_gs = {g["store_code"] for g in gs}
    kode_manual = {m["store_code"] for m in manual}
    kode_target = {t["store_code"] for t in target}
    terpasang = kode_gs | kode_manual
    belum = kode_target - terpasang
    luar = terpasang - kode_target

    conn.execute("DROP TABLE IF EXISTS posm_target")
    conn.execute("""CREATE TABLE posm_target (
        store_code TEXT PRIMARY KEY, store_name TEXT, segment TEXT, status_toko TEXT,
        promotor TEXT, on_target TEXT, rsm TEXT, abm TEXT, dm TEXT,
        terpasang INTEGER DEFAULT 0, via_gs INTEGER DEFAULT 0, via_manual INTEGER DEFAULT 0,
        luar_target INTEGER DEFAULT 0)""")
    conn.executemany(
        "INSERT INTO posm_target (store_code, store_name, segment, status_toko, promotor, "
        "on_target, rsm, abm, dm, terpasang, via_gs, via_manual, luar_target) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)",
        [(t["store_code"], t["store_name"], t["segment"], t["status_toko"], t["promotor"],
          t["on_target"], t["rsm"], t["abm"], t["dm"],
          1 if t["store_code"] in terpasang else 0,
          1 if t["store_code"] in kode_gs else 0,
          1 if t["store_code"] in kode_manual else 0) for t in target])

    conn.execute("DROP TABLE IF EXISTS posm_laporan")
    conn.execute("""CREATE TABLE posm_laporan (
        id INTEGER PRIMARY KEY, store_code TEXT, store_name TEXT, sumber TEXT,
        rsm TEXT, abm TEXT, dm TEXT, province TEXT, city TEXT, di_target INTEGER)""")
    baris = []
    peta_abm = {t["store_code"]: t["abm"] for t in target}
    for g in gs:
        kode_store = g["store_code"]
        baris.append((kode_store, g["store_name"], "GS", None,
                      peta_abm.get(kode_store), None,
                      g.get("province"), g.get("city"),
                      1 if kode_store in kode_target else 0))
    for m in manual:
        baris.append((m["store_code"], m["store_name"], "MANUAL", m.get("rsm"), m.get("abm"),
                      m.get("dm"), None, None, 1 if m["store_code"] in kode_target else 0))
    conn.executemany(
        "INSERT INTO posm_laporan (store_code, store_name, sumber, rsm, abm, dm, province, "
        "city, di_target) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", baris)

    conn.execute("DROP TABLE IF EXISTS posm_abm")
    conn.execute("""CREATE TABLE posm_abm AS
        WITH lap AS (
            SELECT COALESCE(abm, 'TANPA ABM') AS abm, COUNT(*) AS laporan
            FROM posm_laporan GROUP BY COALESCE(abm, 'TANPA ABM')
        ), gs AS (
            SELECT COALESCE(abm, 'TANPA ABM') AS abm, COUNT(*) AS n
            FROM posm_laporan WHERE sumber = 'GS' GROUP BY 1
        ), mn AS (
            SELECT COALESCE(abm, 'TANPA ABM') AS abm, COUNT(*) AS n
            FROM posm_laporan WHERE sumber = 'MANUAL' GROUP BY 1
        ), tg AS (
            SELECT COALESCE(abm, 'TANPA ABM') AS abm,
                   COUNT(*) AS target,
                   SUM(terpasang) AS terpasang,
                   SUM(via_gs) AS via_gs,
                   SUM(via_manual) AS via_manual,
                   COUNT(*) - SUM(terpasang) AS belum,
                   ROUND(100.0 * SUM(terpasang) / COUNT(*), 1) AS ach
            FROM posm_target GROUP BY COALESCE(abm, 'TANPA ABM')
        )
        SELECT tg.abm, tg.target, tg.terpasang, tg.via_gs, tg.via_manual, tg.belum, tg.ach,
               tg.belum * 100000 AS denda_abm,
               COALESCE(l.laporan, 0) AS laporan,
               COALESCE(g.n, 0) AS laporan_gs,
               COALESCE(m.n, 0) AS laporan_manual
        FROM tg
        LEFT JOIN lap l ON l.abm = tg.abm
        LEFT JOIN gs g ON g.abm = tg.abm
        LEFT JOIN mn m ON m.abm = tg.abm
        ORDER BY tg.ach DESC""")

    conn.execute("DROP TABLE IF EXISTS posm_dm")
    conn.execute("""CREATE TABLE posm_dm AS
        SELECT COALESCE(abm, 'TANPA ABM') AS abm, COALESCE(dm, 'TANPA DM') AS dm,
               COUNT(*) AS target,
               SUM(terpasang) AS terpasang,
               COUNT(*) - SUM(terpasang) AS belum,
               (COUNT(*) - SUM(terpasang)) * 50000 AS denda_dm
        FROM posm_target
        GROUP BY COALESCE(abm, 'TANPA ABM'), COALESCE(dm, 'TANPA DM')
        ORDER BY denda_dm DESC""")
    conn.commit()

    total = conn.execute("SELECT COUNT(*), SUM(terpasang) FROM posm_target").fetchone()
    return {
        "target": total[0], "terpasang": total[1],
        "belum": len(belum), "luar_target": len(luar),
        "via_gs": len(kode_gs & kode_target), "via_manual": len(kode_manual & kode_target),
        "ach": round(total[1] / total[0] * 100, 1) if total[0] else 0,
        "laporan_gs": len(gs), "laporan_manual": len(manual),
        "laporan_total": len(gs) + len(manual),
        "duplikat_gs": len(gs) - len(kode_gs),
    }


def impor_bytes(data: bytes, db_path: Path) -> dict:
    """Impor dari isi file (upload). Validasi dulu, baru ganti tabel."""
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    try:
        isi = baca_workbook(wb)
    finally:
        wb.close()
    conn = sqlite3.connect(db_path)
    try:
        hasil = simpan(conn, isi)
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    return hasil


def impor_file(path: Path, db_path: Path) -> dict:
    return impor_bytes(path.read_bytes(), db_path)


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor pencapaian POSM")
    ap.add_argument("--xlsx", default=str(DEFAULT_XLSX))
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    src = Path(args.xlsx)
    if not src.exists():
        raise SystemExit(f"File tidak ditemukan: {src}")
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    hasil = impor_file(src, db_path)
    print(f"Target      : {hasil['target']:,} toko")
    print(f"Terpasang   : {hasil['terpasang']:,} ({hasil['ach']}%)")
    print(f"  via GS    : {hasil['via_gs']:,}")
    print(f"  via manual: {hasil['via_manual']:,}")
    print(f"Belum       : {hasil['belum']:,}")
    print(f"Luar target : {hasil['luar_target']:,}")


if __name__ == "__main__":
    main()
