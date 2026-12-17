"""Kesiapan kompetisi: replikasi divisi, dokumentasi, dan deployment VPS."""

from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "data" / "aset_branding.db"

AWAL = {
    "replikasi": [
        ("Marketing & Branding (pilot internal)", "POSM · Budget · Launch Planner", 8, "selesai",
         "3 pengguna pilot"),
        ("Divisi lain (calon: HR / Finance)", "Knowledge assistant · invoice", None, "rencana",
         "pilih satu divisi untuk pilot"),
        ("Brand / region lain", "POSM Monitor · KV", None, "rencana",
         "butuh master data brand tersebut"),
    ],
    "dokumentasi": [
        ("User guide", None, "belum"),
        ("Admin guide", None, "belum"),
        ("Arsitektur & alur data", None, "belum"),
        ("Data dictionary", None, "belum"),
        ("Video demo 3 menit", None, "belum"),
    ],
    "vps": [
        ("Domain / subdomain", "belum", ""),
        ("HTTPS aktif", "belum", ""),
        ("Backup harian", "belum", ""),
        ("Demo live untuk juri", "belum", ""),
    ],
}


def ensure(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS kesiapan_replikasi (
        id INTEGER PRIMARY KEY, divisi TEXT, modul TEXT, waktu_setup_jam REAL,
        status TEXT, catatan TEXT, updated TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS kesiapan_dokumentasi (
        id INTEGER PRIMARY KEY, item TEXT, link TEXT, status TEXT, updated TEXT)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS kesiapan_vps (
        id INTEGER PRIMARY KEY, item TEXT, status TEXT, nilai TEXT, updated TEXT)""")
    if conn.execute("SELECT COUNT(*) FROM kesiapan_replikasi").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO kesiapan_replikasi (divisi, modul, waktu_setup_jam, status, catatan, updated) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            [(*r, datetime.now().isoformat(timespec="seconds")) for r in AWAL["replikasi"]])
    if conn.execute("SELECT COUNT(*) FROM kesiapan_dokumentasi").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO kesiapan_dokumentasi (item, link, status, updated) VALUES (?, ?, ?, ?)",
            [(*r, datetime.now().isoformat(timespec="seconds")) for r in AWAL["dokumentasi"]])
    if conn.execute("SELECT COUNT(*) FROM kesiapan_vps").fetchone()[0] == 0:
        conn.executemany(
            "INSERT INTO kesiapan_vps (item, status, nilai, updated) VALUES (?, ?, ?, ?)",
            [(*r, datetime.now().isoformat(timespec="seconds")) for r in AWAL["vps"]])
    conn.commit()


def _skor(rows: list[dict], kunci: str = "status", selesai: tuple = ("selesai", "ada", "aktif")) -> int:
    if not rows:
        return 0
    n = sum(1 for r in rows if (r.get(kunci) or "").lower() in selesai)
    return round(n / len(rows) * 100)


def daftar() -> dict:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    ensure(conn)
    rep = [dict(r) for r in conn.execute("SELECT * FROM kesiapan_replikasi ORDER BY id")]
    dok = [dict(r) for r in conn.execute("SELECT * FROM kesiapan_dokumentasi ORDER BY id")]
    vps = [dict(r) for r in conn.execute("SELECT * FROM kesiapan_vps ORDER BY id")]
    conn.close()
    s_rep = _skor(rep)
    s_dok = _skor(dok, selesai=("selesai", "ada"))
    s_vps = _skor(vps, selesai=("selesai", "aktif", "ada"))
    return {
        "ok": True,
        "ringkasan": {"replikasi": s_rep, "dokumentasi": s_dok, "vps": s_vps,
                      "total": round((s_rep + s_dok + s_vps) / 3)},
        "replikasi": rep, "dokumentasi": dok, "vps": vps,
    }


def simpan(payload: dict) -> dict:
    conn = sqlite3.connect(DB)
    ensure(conn)
    now = datetime.now().isoformat(timespec="seconds")
    for r in payload.get("replikasi") or []:
        conn.execute(
            "UPDATE kesiapan_replikasi SET divisi = ?, modul = ?, waktu_setup_jam = ?, "
            "status = ?, catatan = ?, updated = ? WHERE id = ?",
            (r.get("divisi"), r.get("modul"), r.get("waktu_setup_jam"), r.get("status"),
             r.get("catatan"), now, r.get("id")))
    for r in payload.get("dokumentasi") or []:
        conn.execute(
            "UPDATE kesiapan_dokumentasi SET link = ?, status = ?, updated = ? WHERE id = ?",
            (r.get("link"), r.get("status"), now, r.get("id")))
    for r in payload.get("vps") or []:
        conn.execute(
            "UPDATE kesiapan_vps SET status = ?, nilai = ?, updated = ? WHERE id = ?",
            (r.get("status"), r.get("nilai"), now, r.get("id")))
    conn.commit()
    conn.close()
    return {"ok": True}
