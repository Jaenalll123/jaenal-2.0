"""Evaluasi akurasi AI: 12 pertanyaan uji dengan jawaban acuan dari SQL langsung."""

from __future__ import annotations

import re
import sqlite3
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB = BASE_DIR / "data" / "aset_branding.db"

KASUS = [
    {"id": "toko_total", "tanya": "Berapa jumlah seluruh toko?",
     "sql": "SELECT COUNT(*) FROM toko"},
    {"id": "toko_online", "tanya": "Berapa jumlah toko online?",
     "sql": "SELECT COUNT(*) FROM toko WHERE store_name LIKE 'V\\_%' ESCAPE '\\'"},
    {"id": "promotor_toko", "tanya": "Berapa jumlah toko yang memiliki promotor?",
     "sql": "SELECT COUNT(DISTINCT store_code) FROM promotor"},
    {"id": "posm_target", "tanya": "Berapa jumlah toko target POSM?",
     "sql": "SELECT COUNT(*) FROM posm_target"},
    {"id": "posm_terpasang", "tanya": "Berapa toko target POSM yang sudah terpasang?",
     "sql": "SELECT SUM(terpasang) FROM posm_target"},
    {"id": "kv_unit", "tanya": "Berapa total unit visual KV?",
     "sql": "SELECT SUM(qty) FROM kv_visual"},
    {"id": "kv_r15", "tanya": "Berapa unit visual seri R15?",
     "sql": "SELECT SUM(qty) FROM kv_visual WHERE seri = 'R15'"},
    {"id": "stok_gudang", "tanya": "Berapa total unit stok di seluruh gudang?",
     "sql": "SELECT SUM(qty) FROM warehouse_stok"},
    {"id": "invoice_belum", "tanya": "Berapa total nilai invoice yang belum dibayar?",
     "sql": "SELECT SUM(total) FROM budget_invoice WHERE status = 'BELUM'"},
    {"id": "po_2025", "tanya": "Berapa total nilai PO tahun 2025?",
     "sql": "SELECT SUM(total) FROM budget_po WHERE tahun = 2025"},
    {"id": "penjualan_baris", "tanya": "Berapa jumlah baris data penjualan?",
     "sql": "SELECT COUNT(*) FROM penjualan"},
    {"id": "audit_total", "tanya": "Berapa jumlah audit foto yang tersimpan?",
     "sql": "SELECT COUNT(*) FROM audit_foto"},
    {"id": "toko_jabar", "tanya": "Berapa jumlah toko di Jawa Barat?",
     "sql": "SELECT COUNT(*) FROM toko WHERE province_canonical = 'JAWA BARAT'"},
    {"id": "toko_dealer", "tanya": "Berapa jumlah toko tipe Dealer?",
     "sql": "SELECT COUNT(*) FROM toko WHERE store_type = 'Dealer'"},
    {"id": "toko_nka", "tanya": "Berapa jumlah toko tipe NKA?",
     "sql": "SELECT COUNT(*) FROM toko WHERE store_type = 'NKA'"},
    {"id": "posm_belum", "tanya": "Berapa baris target POSM yang kolom terpasang bernilai 0?",
     "sql": "SELECT COUNT(*) FROM posm_target WHERE terpasang = 0"},
    {"id": "kv_c100", "tanya": "Berapa unit visual seri C100?",
     "sql": "SELECT SUM(qty) FROM kv_visual WHERE seri = 'C100'"},
    {"id": "kv_lightbox", "tanya": "Berapa unit visual lightbox?",
     "sql": "SELECT SUM(qty) FROM kv_visual WHERE jenis LIKE 'LIGHTBOX%'"},
    {"id": "kv_m2", "tanya": "Berapa total luas visual KV dalam meter persegi?",
     "sql": "SELECT SUM(luas_m2) FROM kv_visual"},
    {"id": "kv_baris", "tanya": "Berapa jumlah baris data visual KV?",
     "sql": "SELECT COUNT(*) FROM kv_visual"},
    {"id": "stok_roxy", "tanya": "Berapa unit stok di gudang WH-RXY?",
     "sql": "SELECT SUM(qty) FROM warehouse_stok WHERE warehouse_kode = 'WH-RXY'"},
    {"id": "invoice_lunas", "tanya": "Berapa total nilai invoice yang sudah lunas?",
     "sql": "SELECT SUM(total) FROM budget_invoice WHERE status = 'LUNAS'"},
    {"id": "invoice_jumlah", "tanya": "Berapa jumlah invoice unik?",
     "sql": "SELECT COUNT(*) FROM budget_invoice"},
    {"id": "po_jumlah", "tanya": "Berapa jumlah PO pada master budget_po?",
     "sql": "SELECT COUNT(*) FROM budget_po"},
    {"id": "po_2024", "tanya": "Berapa total nilai PO tahun 2024?",
     "sql": "SELECT SUM(total) FROM budget_po WHERE tahun = 2024"},
    {"id": "promotor_personel", "tanya": "Berapa jumlah personel promotor?",
     "sql": "SELECT COUNT(*) FROM promotor"},
    {"id": "showcase_unit", "tanya": "Berapa total unit showcase menurut sensus?",
     "sql": "SELECT SUM(showcase) FROM showcase_demolive"},
    {"id": "demotable_unit", "tanya": "Berapa total unit demotable menurut sensus?",
     "sql": "SELECT SUM(demotable) FROM showcase_demolive"},
    {"id": "gudang_jumlah", "tanya": "Berapa jumlah gudang inti?",
     "sql": "SELECT COUNT(*) FROM warehouse"},
    {"id": "penjualan_unit", "tanya": "Berapa jumlah unit terjual (kolom terjual = 1) di tabel penjualan?",
     "sql": "SELECT SUM(terjual) FROM penjualan WHERE terjual = 1"},
]


def ensure(conn: sqlite3.Connection) -> None:
    conn.execute("""CREATE TABLE IF NOT EXISTS evaluasi_ai (
        id INTEGER PRIMARY KEY, kasus TEXT, pertanyaan TEXT, jawaban TEXT, sql_ai TEXT,
        ekspektasi REAL, hasil_ai REAL, benar INTEGER, latensi_ms REAL, waktu TEXT,
        catatan TEXT)""")
    conn.commit()


def _angka(teks) -> list[float]:
    if teks is None:
        return []
    s = str(teks)
    pola = r"-?\d[\d.,]*"
    hasil = []
    for m in re.findall(pola, s):
        bersih = m.replace(".", "").replace(",", ".") if re.search(r"\d[.,]\d{3}", m) else m.replace(",", ".")
        try:
            hasil.append(float(bersih))
        except ValueError:
            pass
    return hasil


def _nilai_acuan(sql: str) -> float | None:
    conn = sqlite3.connect(DB)
    try:
        row = conn.execute(sql).fetchone()
        return float(row[0]) if row and row[0] is not None else None
    except sqlite3.Error:
        return None
    finally:
        conn.close()


def _cocok(hasil: float | None, acuan: float | None, toleransi: float) -> bool:
    if hasil is None or acuan is None:
        return False
    if acuan == 0:
        return abs(hasil) < 0.5
    return abs(hasil - acuan) <= max(abs(acuan) * toleransi, 0.5)


def _satu(asisten, kasus: dict, toleransi: float = 0.01, job: dict | None = None) -> dict:
    acuan = _nilai_acuan(kasus["sql"])
    if job is not None:
        job["fase"] = "ai"
    t0 = time.time()
    jawaban, sql_ai, angka = "", "", []
    for _ in range(2):
        try:
            jawab = asisten.ask(kasus["tanya"])
            jawaban = str(jawab.get("answer") or "")[:600]
            sql_ai = str(jawab.get("sql") or "")[:600]
            angka = []
            for row in (jawab.get("rows") or [])[:3]:
                angka.extend(_angka(v) for v in row)
            angka = [x for sub in angka for x in sub] + _angka(jawaban)
        except Exception as exc:  # noqa: BLE001
            jawaban, sql_ai, angka = f"error: {exc}", "", []
        if "mode offline" not in jawaban.lower():
            break
        if job is not None:
            job["fase"] = "ulang"
        time.sleep(2)

    if job is not None:
        job["fase"] = "bandingkan"
    pilih = next((a for a in angka if _cocok(a, acuan, toleransi)), None)
    benar = pilih is not None
    latensi = (time.time() - t0) * 1000

    if job is not None:
        job["fase"] = "simpan"
    conn = sqlite3.connect(DB)
    ensure(conn)
    conn.execute(
        "INSERT INTO evaluasi_ai (kasus, pertanyaan, jawaban, sql_ai, ekspektasi, hasil_ai, "
        "benar, latensi_ms, waktu) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (kasus["id"], kasus["tanya"], jawaban, sql_ai, acuan, pilih, int(benar),
         round(latensi, 1), datetime.now().isoformat(timespec="seconds")))
    conn.commit()
    conn.close()
    return {"kasus": kasus["id"], "pertanyaan": kasus["tanya"], "benar": benar,
            "ekspektasi": acuan, "hasil": pilih, "latensi_ms": round(latensi),
            "sql": sql_ai[:120], "catatan": "offline" if "mode offline" in jawaban.lower() else ""}


def jalankan(asisten, batas: int = 6, toleransi: float = 0.01, hanya=None) -> dict:
    daftar = [k for k in KASUS if not hanya or k["id"] in hanya]
    hasil = [_satu(asisten, k, toleransi) for k in daftar[:max(1, min(batas, len(daftar)))]]
    return {"ok": True, "dijalankan": len(hasil), "hasil": hasil}


# --- job async agar UI bisa menampilkan progress ---
_JOBS: dict[str, dict] = {}
_LOCK = threading.Lock()


def mulai(asisten, batas: int = 6, hanya=None, toleransi: float = 0.01) -> dict:
    daftar = [k for k in KASUS if not hanya or k["id"] in hanya]
    daftar = daftar[:max(1, min(batas, len(daftar)))]
    jid = uuid.uuid4().hex[:12]
    job = {"id": jid, "total": len(daftar), "selesai": 0, "status": "jalan",
           "sedang": "", "fase": "siap", "hasil": [], "mulai": time.time(),
           "kasus_mulai": time.time(), "durasi": None}
    with _LOCK:
        _JOBS[jid] = job

    def kerja() -> None:
        for kasus in daftar:
            job["sedang"] = kasus["tanya"]
            job["kasus_mulai"] = time.time()
            h = _satu(asisten, kasus, toleransi, job)
            job["hasil"].append(h)
            job["selesai"] += 1
        job["status"] = "selesai"
        job["sedang"] = ""
        job["durasi"] = round(time.time() - job["mulai"], 1)

    threading.Thread(target=kerja, daemon=True).start()
    return {"ok": True, "job": jid, "total": job["total"]}


def progres(jid: str) -> dict:
    with _LOCK:
        job = _JOBS.get(jid)
    if not job:
        return {"ok": False, "error": "Job tidak ditemukan."}
    persen = round(job["selesai"] / job["total"] * 100) if job["total"] else 0
    benar = sum(1 for h in job["hasil"] if h["benar"])
    return {"ok": True, "id": jid, "total": job["total"], "selesai": job["selesai"],
            "persen": persen, "status": job["status"], "sedang": job["sedang"],
            "fase": job.get("fase", ""), "berjalan_detik": round(time.time() - job["mulai"], 1),
            "kasus_detik": round(time.time() - job.get("kasus_mulai", job["mulai"]), 1),
            "benar": benar, "durasi": job["durasi"],
            "latensi_terakhir": job["hasil"][-1]["latensi_ms"] if job["hasil"] else 0,
            "hasil": job["hasil"]}


def ringkasan() -> dict:
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    ensure(conn)
    rows = [dict(r) for r in conn.execute(
        "SELECT * FROM evaluasi_ai ORDER BY id DESC LIMIT 200")]
    conn.close()

    terbaru = {}
    for r in rows:
        terbaru.setdefault(r["kasus"], r)
    benar = sum(1 for r in terbaru.values() if r["benar"])
    total = len(terbaru)
    latensi = [r["latensi_ms"] for r in terbaru.values() if r["latensi_ms"]]
    return {
        "ok": True,
        "ringkasan": {
            "total_kasus": len(KASUS),
            "dievaluasi": total,
            "benar": benar,
            "akurasi": round(benar / total * 100, 1) if total else 0,
            "latensi_rata_ms": round(sum(latensi) / len(latensi)) if latensi else 0,
        },
        "baris": rows[:60],
    }


def reset() -> dict:
    conn = sqlite3.connect(DB)
    ensure(conn)
    conn.execute("DELETE FROM evaluasi_ai")
    conn.commit()
    conn.close()
    return {"ok": True}
