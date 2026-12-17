"""Modul dampak (time-study): sebelum vs sesudah adopsi JAENAL 2.0."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "data" / "aset_branding.db"

# Template awal: baseline masih estimasi, kolom "sesudah" diisi saat pengukuran.
AWAL = [
    ("Rekap POSM bulanan", "POSM", 2 * 8 * 60, None, 1, 1, None, None, "estimasi"),
    ("Rekonsiliasi invoice vs PO", "Budget", 1 * 8 * 60, None, 1, 1, None, None, "estimasi"),
    ("Menyusun target toko launch", "Launch", 1 * 8 * 60, None, 1, 1, None, None, "estimasi"),
    ("Membuat PO (kop, pajak)", "PO", 45, None, 20, 1, None, None, "estimasi"),
    ("Pertanyaan ad-hoc data", "Tanya Data", 20, None, 40, 1, None, None, "estimasi"),
]


def ensure(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS dampak_proses (
        id INTEGER PRIMARY KEY, nama TEXT NOT NULL, kategori TEXT,
        sebelum_menit REAL, sesudah_menit REAL, frekuensi_bulan REAL,
        error_sebelum REAL, error_sesudah REAL, catatan TEXT,
        status TEXT DEFAULT 'estimasi', updated TEXT)""")
    n = conn.execute("SELECT COUNT(*) FROM dampak_proses").fetchone()[0]
    if n == 0:
        conn.executemany(
            "INSERT INTO dampak_proses (nama, kategori, sebelum_menit, sesudah_menit, "
            "frekuensi_bulan, error_sebelum, error_sesudah, catatan, status, updated) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(*row, datetime.now().isoformat(timespec="seconds")) for row in AWAL])
    conn.commit()


def daftar() -> dict:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    ensure(conn)
    rows = [dict(r) for r in conn.execute("SELECT * FROM dampak_proses ORDER BY id")]
    conn.close()

    total_hemat_jam = 0.0
    total_error = 0
    for r in rows:
        sebelum = float(r["sebelum_menit"] or 0)
        sesudah = float(r["sesudah_menit"] or 0)
        freq = float(r["frekuensi_bulan"] or 0)
        r["hemat_menit"] = max(0.0, sebelum - sesudah) if sesudah else None
        r["hemat_jam_bulan"] = round((r["hemat_menit"] or 0) * freq / 60, 1) if r["hemat_menit"] else None
        r["persen"] = round((1 - sesudah / sebelum) * 100, 1) if sebelum and sesudah else None
        r["error_turun"] = (r["error_sebelum"] - r["error_sesudah"]) if r["error_sesudah"] is not None else None
        if r["hemat_jam_bulan"]:
            total_hemat_jam += r["hemat_jam_bulan"]
        if r["error_turun"]:
            total_error += r["error_turun"]

    terukur = sum(1 for r in rows if r["status"] == "terukur" and r["sesudah_menit"])
    otomatis = sum(1 for r in rows if r["status"] == "otomatis" and r["sesudah_menit"])
    return {
        "ok": True,
        "ringkasan": {
            "proses": len(rows),
            "terukur": terukur, "otomatis": otomatis,
            "hemat_jam_bulan": round(total_hemat_jam, 1),
            "hemat_jam_tahun": round(total_hemat_jam * 12, 1),
            "error_turun": total_error,
            "hemat_rupiah_bulan": round(total_hemat_jam * 120_000),
        },
        "baris": rows,
    }


def simpan(data: list[dict]) -> dict:
    conn = sqlite3.connect(DB)
    ensure(conn)
    for d in data:
        pid = d.get("id")
        if not pid:
            continue
        conn.execute(
            "UPDATE dampak_proses SET sesudah_menit = ?, frekuensi_bulan = ?, "
            "error_sesudah = ?, catatan = ?, status = ?, updated = ? WHERE id = ?",
            (d.get("sesudah_menit"), d.get("frekuensi_bulan"), d.get("error_sesudah"),
             d.get("catatan"), d.get("status") or "terukur",
             datetime.now().isoformat(timespec="seconds"), pid))
    conn.commit()
    conn.close()
    return {"ok": True, "disimpan": len([d for d in data if d.get("id")])}


SARAN = {
    "Rekap POSM bulanan": 10,
    "Rekonsiliasi invoice vs PO": 15,
    "Menyusun target toko launch": 3,
    "Membuat PO (kop, pajak)": 5,
    "Pertanyaan ad-hoc data": 0.5,
}


def otomatis() -> dict:
    """Isi kolom sesudah dengan nilai saran sistem (status: otomatis)."""
    conn = sqlite3.connect(DB)
    ensure(conn)
    n = 0
    for nama, menit in SARAN.items():
        cur = conn.execute(
            "UPDATE dampak_proses SET sesudah_menit = ?, error_sesudah = COALESCE(error_sesudah, 0), "
            "status = 'otomatis', catatan = 'nilai saran sistem', updated = ? WHERE nama = ?",
            (menit, datetime.now().isoformat(timespec='seconds'), nama))
        n += cur.rowcount
    conn.commit()
    conn.close()
    return {"ok": True, "terisi": n}
