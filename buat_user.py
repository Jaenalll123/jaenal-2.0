"""Kelola akun pengguna (admin / area).

Contoh:
    python buat_user.py list
    python buat_user.py tambah area_bandung "Area Bandung" --role area --password rahasia123
    python buat_user.py reset admin --password sandibaru
    python buat_user.py nonaktif area_lama
"""

from __future__ import annotations

import argparse
import hashlib
import sqlite3
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "data" / "aset_branding.db"


def hash_pw(password: str, salt: str) -> str:
    return hashlib.sha256((salt + "::" + password).encode("utf-8")).hexdigest()


def koneksi() -> sqlite3.Connection:
    conn = sqlite3.connect(DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE, nama TEXT,
            salt TEXT, password_hash TEXT, role TEXT DEFAULT 'area',
            aktif INTEGER DEFAULT 1, created_at TEXT)""")
    conn.commit()
    return conn


def main() -> None:
    ap = argparse.ArgumentParser(description="Kelola akun pengguna")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="Daftar pengguna")

    t = sub.add_parser("tambah", help="Tambah pengguna")
    t.add_argument("username")
    t.add_argument("nama")
    t.add_argument("--role", choices=["admin", "area"], default="area")
    t.add_argument("--password", required=True)

    r = sub.add_parser("reset", help="Ganti kata sandi")
    r.add_argument("username")
    r.add_argument("--password", required=True)

    n = sub.add_parser("nonaktif", help="Nonaktifkan pengguna")
    n.add_argument("username")

    a = sub.add_parser("aktifkan", help="Aktifkan pengguna")
    a.add_argument("username")

    args = ap.parse_args()
    conn = koneksi()
    import secrets

    if args.cmd == "list":
        for row in conn.execute(
                "SELECT username, nama, role, aktif, created_at FROM users ORDER BY role, username"):
            print(f"  {row[0]:16s} {row[2]:6s} aktif={row[3]} {row[1]}")
    elif args.cmd == "tambah":
        salt = secrets.token_hex(8)
        try:
            conn.execute(
                "INSERT INTO users (username, nama, salt, password_hash, role, aktif, created_at) "
                "VALUES (?, ?, ?, ?, ?, 1, ?)",
                (args.username.lower(), args.nama, salt,
                 hash_pw(args.password, salt), args.role,
                 datetime.now().isoformat(timespec="seconds")))
            conn.commit()
            print(f"Pengguna {args.username} ({args.role}) dibuat.")
        except sqlite3.IntegrityError:
            print("Username sudah dipakai.")
    elif args.cmd == "reset":
        salt = secrets.token_hex(8)
        cur = conn.execute(
            "UPDATE users SET salt = ?, password_hash = ? WHERE username = ?",
            (salt, hash_pw(args.password, salt), args.username.lower()))
        conn.commit()
        print("Kata sandi diperbarui." if cur.rowcount else "Username tidak ditemukan.")
    elif args.cmd in ("nonaktif", "aktifkan"):
        nilai = 0 if args.cmd == "nonaktif" else 1
        cur = conn.execute("UPDATE users SET aktif = ? WHERE username = ?",
                           (nilai, args.username.lower()))
        conn.commit()
        print("Diperbarui." if cur.rowcount else "Username tidak ditemukan.")
    conn.close()


if __name__ == "__main__":
    main()
