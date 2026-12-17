"""CLI audit foto display terhadap standar planogram C01.

Logika vision ada di vision.py (dipakai juga oleh aplikasi web).

Contoh:
    python audit_foto.py --foto "foto-uji/toko1.jpg" --tipe realme_store
    python audit_foto.py --folder "foto-uji" --tipe sis_35 --simpan
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

import agent
import vision

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "aset_branding.db"
SUPPORTED = {".jpg", ".jpeg", ".png", ".webp"}
TANDA = {"sesuai": "✓", "tidak": "✗", "ragu": "?", "na": "–"}


def simpan_hasil(db_path: Path, hasil: dict, foto: str, model: str) -> None:
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS audit_foto ("
        "id INTEGER PRIMARY KEY, foto TEXT, tipe_toko TEXT, skor REAL, "
        "status TEXT, temuan TEXT, ringkasan TEXT, model TEXT, dibuat TEXT)"
    )
    conn.execute(
        "INSERT INTO audit_foto (foto, tipe_toko, skor, status, temuan, ringkasan, model, dibuat) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (foto, hasil["tipe"], hasil["skor"], hasil["status"],
         json.dumps(hasil["temuan"], ensure_ascii=False), hasil["ringkasan"],
         model, datetime.now().isoformat(timespec="seconds")),
    )
    conn.commit()
    conn.close()


def audit_satu(a: agent.Asisten, standar: dict, path: Path, tipe: str,
               simpan: bool, db_path: Path) -> dict | None:
    try:
        hasil = vision.audit_bytes(a, path.read_bytes(), tipe, standar)
    except (agent.LLMError, ValueError) as exc:
        print(f"  ✗ {path.name}: {exc}")
        return None

    print(f"\n  {path.name}  ->  skor {hasil['skor']} ({hasil['status']})")
    if hasil["ringkasan"]:
        print(f"  Ringkasan: {' '.join(hasil['ringkasan'].split())[:220]}")
    for item in hasil["temuan"]:
        kode = str(item.get("id", "")).upper()
        tanda = TANDA.get(str(item.get("status")).lower(), "-")
        print(f"    {tanda} {kode:10s} {str(item.get('bukti', ''))[:110]}")

    if simpan:
        simpan_hasil(db_path, hasil, str(path), a.cfg.get("model") or "")
    hasil["foto"] = str(path)
    return hasil


def main() -> None:
    ap = argparse.ArgumentParser(description="Audit foto display terhadap standar planogram C01")
    ap.add_argument("--foto", help="Satu file foto")
    ap.add_argument("--folder", help="Folder berisi banyak foto")
    ap.add_argument("--tipe", default="realme_store",
                    help="realme_store | sis_35 | sis_30 | erafone | no_counter")
    ap.add_argument("--simpan", action="store_true", help="Simpan hasil ke tabel audit_foto")
    ap.add_argument("--db", default=str(DB_PATH))
    args = ap.parse_args()

    standar = vision.load_standar()
    if args.tipe not in standar["per_tipe_toko"]:
        sys.exit(f"Tipe tidak dikenal. Pilihan: {', '.join(standar['per_tipe_toko'])}")

    a = agent.Asisten(BASE_DIR)
    if not a.api_key:
        sys.exit("API key belum diisi. Buka aplikasi > Pengaturan > simpan API key (Gemini).")

    files: list[Path] = []
    if args.foto:
        files = [Path(args.foto)]
    elif args.folder:
        files = sorted(p for p in Path(args.folder).iterdir() if p.suffix.lower() in SUPPORTED)
    if not files:
        sys.exit("Tidak ada foto. Gunakan --foto atau --folder.")

    print(f"Model: {a.cfg.get('model')} | tipe toko: {args.tipe} | {len(files)} foto")
    hasil = []
    for path in files:
        if not path.exists():
            print(f"  ✗ tidak ditemukan: {path}")
            continue
        item = audit_satu(a, standar, path, args.tipe, args.simpan, Path(args.db))
        if item:
            hasil.append(item)

    if len(hasil) > 1:
        print("\n" + "=" * 50)
        rata = sum(h["skor"] for h in hasil) / len(hasil)
        print(f"Rata-rata skor: {rata:.1f} dari {len(hasil)} foto")
        for h in sorted(hasil, key=lambda x: x["skor"]):
            print(f"  {h['skor']:5.1f}  {h['status']:16s} {Path(h['foto']).name}")


if __name__ == "__main__":
    main()
