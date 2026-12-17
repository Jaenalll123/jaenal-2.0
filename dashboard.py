"""Agregasi data audit foto untuk halaman dashboard."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

KATEGORI = {
    "C01": "POSM", "LAMA": "POSM", "CAMPUR": "POSM", "BALON": "POSM",
    "TENT": "POSM", "INFOBOARD": "POSM",
    "BELAKANG": "Display", "STAND16": "Display", "SHOWCASE": "Display",
    "FLAG": "Display", "ERAFONE": "Display",
    "KONDISI": "Kebersihan", "WATER": "Kebersihan",
}

LABEL = {
    "C01": "Material C01 tidak terlihat",
    "LAMA": "POSM lama masih terpasang",
    "CAMPUR": "Material tercampur seri lain",
    "LOGO": "Logo realme terhalang",
    "FLAG": "Hanging flag tidak sesuai",
    "TENT": "Tentcard berlebih / salah arah",
    "BELAKANG": "Sisi belakang tidak sesuai",
    "SHOWCASE": "Showcase tidak standar",
    "BALON": "Balon tidak terpasang",
    "KONDISI": "Material rusak / kotor",
    "WATER": "Water props belum dilepas",
    "STAND16": "New Product Stand 16 tidak ada",
    "ERAFONE": "Atribut Erafone kurang",
    "INFOBOARD": "Infoboard tidak ada",
}


def ensure_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS audit_foto ("
        "id INTEGER PRIMARY KEY, foto TEXT, tipe_toko TEXT, skor REAL, "
        "status TEXT, temuan TEXT, ringkasan TEXT, model TEXT, dibuat TEXT, "
        "store_code TEXT)"
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(audit_foto)")}
    if "store_code" not in cols:
        conn.execute("ALTER TABLE audit_foto ADD COLUMN store_code TEXT")
        conn.commit()


def build(db_path: Path, periode: str | None = None) -> dict[str, Any]:
    conn = sqlite3.connect(db_path)
    ensure_table(conn)
    total_toko = conn.execute("SELECT COUNT(*) FROM toko").fetchone()[0] if conn.execute(
        "SELECT COUNT(*) FROM sqlite_master WHERE name='toko'").fetchone()[0] else 0
    target = total_toko
    if conn.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='showcase_demolive'").fetchone()[0]:
        target = conn.execute(
            "SELECT COUNT(*) FROM showcase_demolive WHERE showcase > 0").fetchone()[0] or total_toko

    rows = conn.execute(
        "SELECT id, foto, tipe_toko, skor, status, temuan, ringkasan, dibuat, store_code "
        "FROM audit_foto ORDER BY id"
    ).fetchall()

    names = {code: name for code, name in conn.execute("SELECT store_code, store_name FROM toko")}
    conn.close()

    audits: list[dict[str, Any]] = []
    for row in rows:
        audit_id, foto, tipe, skor, status, temuan_raw, ringkasan, dibuat, store_code = row
        if periode and not str(dibuat or "").startswith(periode):
            continue
        try:
            temuan = json.loads(temuan_raw or "[]")
        except json.JSONDecodeError:
            temuan = []
        masalah = [t for t in temuan if str(t.get("status")).lower() == "tidak"]
        ragu = [t for t in temuan if str(t.get("status")).lower() == "ragu"]
        label = names.get(store_code or "", "") or (store_code or "")
        if not label:
            label = f"Audit #{audit_id}"
        audits.append({
            "id": audit_id,
            "label": label,
            "store_code": store_code,
            "tipe": tipe,
            "skor": float(skor or 0),
            "status": status,
            "dibuat": (dibuat or "")[:10],
            "temuan": temuan,
            "masalah": masalah,
            "ragu": ragu,
            "ringkasan": ringkasan or "",
        })

    jumlah = len(audits)
    rata = round(sum(a["skor"] for a in audits) / jumlah, 1) if jumlah else 0
    total_isu = sum(len(a["masalah"]) for a in audits)
    sesuai = sum(1 for a in audits if a["skor"] >= 85)

    per_tanggal: dict[str, list[float]] = {}
    for a in audits:
        per_tanggal.setdefault(a["dibuat"] or "-", []).append(a["skor"])
    tren = [
        {"tanggal": t, "skor": round(sum(v) / len(v), 1), "jumlah": len(v)}
        for t, v in sorted(per_tanggal.items())
    ]

    status_count: dict[str, int] = {}
    for a in audits:
        status_count[a["status"]] = status_count.get(a["status"], 0) + 1

    per_kategori: dict[str, int] = {}
    for a in audits:
        for t in a["masalah"]:
            kode = str(t.get("id", "")).upper()
            kat = KATEGORI.get(kode, "Lainnya")
            per_kategori[kat] = per_kategori.get(kat, 0) + 1

    per_kriteria: dict[str, int] = {}
    for a in audits:
        for t in a["masalah"]:
            kode = str(t.get("id", "")).upper()
            per_kriteria[kode] = per_kriteria.get(kode, 0) + 1

    per_toko: dict[str, list[float]] = {}
    for a in audits:
        per_toko.setdefault(a["label"], []).append(a["skor"])
    toko_skor = [
        {"nama": k, "skor": round(sum(v) / len(v), 1), "jumlah": len(v)}
        for k, v in per_toko.items()
    ]
    toko_skor.sort(key=lambda x: x["skor"], reverse=True)

    diaudit = len({a["store_code"] for a in audits if a["store_code"]})

    return {
        "kpi": {
            "jumlah_audit": jumlah,
            "rata_skor": rata,
            "total_isu": total_isu,
            "sesuai": sesuai,
            "toko_diaudit": diaudit,
            "total_toko": total_toko,
            "target_toko": target,
            "coverage": round(diaudit / target * 100, 1) if target else 0,
        },
        "tren": tren,
        "status": status_count,
        "kategori": per_kategori,
        "kriteria": [
            {"id": k, "label": LABEL.get(k, k), "jumlah": v}
            for k, v in sorted(per_kriteria.items(), key=lambda x: x[1], reverse=True)
        ][:8],
        "periode_tersedia": sorted({(r[7] or "")[:7] for r in rows if r[7]}),
        "periode_aktif": periode or "",
        "top": toko_skor[:5],
        "bottom": sorted(toko_skor, key=lambda x: x["skor"])[:5],
        "terbaru": [
            {
                "id": a["id"],
                "label": a["label"],
                "tipe": a["tipe"],
                "skor": a["skor"],
                "status": a["status"],
                "tanggal": a["dibuat"],
                "isu": [LABEL.get(str(t.get("id", "")).upper(), str(t.get("id")))
                        for t in a["masalah"]][:3],
            }
            for a in sorted(audits, key=lambda x: (x["dibuat"], x["id"]), reverse=True)[:8]
        ],
        "diperbarui": datetime.now().isoformat(timespec="seconds"),
    }
