"""Server lokal untuk Asisten Data (tanpa dependensi eksternal).

Jalankan:  python app.py
Buka:      http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import mimetypes
import os
import openpyxl
import re
import socketserver
import sqlite3
import sys
import threading
import urllib.request
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import brand_check
import brandstore
import aset_sebaran
import aset_ringkas
import agreement
import belanja_banding
import buat_laporan
import buat_po
import dampak
import dashboard
import evaluasi_ai
import kesiapan
import import_budget
import import_launch
import import_posm
import pdf_teks
import posm_check
import vision
from agent import Asisten, LLMError

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"

# SQLite membutuhkan folder temporary yang valid untuk GROUP BY / sort besar.
# Folder TEMP bawaan proses bisa saja sudah terhapus (mis. sesi sandbox).
_TMP_APP = BASE_DIR / "data" / "tmp"
try:
    _TMP_APP.mkdir(parents=True, exist_ok=True)
    os.environ["TMP"] = os.environ["TEMP"] = str(_TMP_APP)
except OSError:
    pass

ASISTEN = Asisten(BASE_DIR)

AUTH_COOKIE = "asisten_auth"
PUBLIC_PATHS = {"/login", "/api/login", "/api/logout", "/favicon.ico"}


def _profile_toko(store_code: str) -> dict | None:
    """Profil lengkap satu toko untuk portal area."""
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    toko = conn.execute("SELECT * FROM toko WHERE store_code = ?", (store_code,)).fetchone()
    if not toko:
        conn.close()
        return None

    def satu(sql: str):
        try:
            return conn.execute(sql, (store_code,)).fetchone()
        except sqlite3.Error:
            return None

    penjualan = satu(
        "SELECT jumlah_so, nilai_penjualan, unit_terjual, top_spu, penjualan_bulanan, "
        "rasio_gaji_penjualan FROM analisis_toko WHERE store_code = ?")
    promotor = satu(
        "SELECT jumlah_promotor, gaji_bulanan, nama_promotor FROM promotor_toko WHERE store_code = ?")
    showcase = satu(
        "SELECT showcase, demotable, wallbay, dm, abm FROM showcase_demolive WHERE store_code = ?")
    aset = satu(
        "SELECT COUNT(*) AS jumlah, MAX(create_date) AS terakhir FROM aset_branding "
        "WHERE store_code = ?")
    materials = []
    try:
        materials = [
            {"nama": r["retail_material"], "jumlah": r["n"]}
            for r in conn.execute(
                "SELECT retail_material, COUNT(*) AS n FROM aset_branding "
                "WHERE store_code = ? GROUP BY retail_material ORDER BY n DESC LIMIT 5",
                (store_code,))
        ]
    except sqlite3.Error:
        pass
    pengajuan = []
    try:
        pengajuan = [
            dict(r) for r in conn.execute(
                "SELECT id, tanggal, jenis, kategori, deskripsi, qty, estimasi_biaya, status "
                "FROM pengajuan WHERE store_code = ? ORDER BY id DESC LIMIT 10", (store_code,))
        ]
    except sqlite3.Error:
        pass
    conn.close()

    def nilai(row, key, default=None):
        return row[key] if row and row[key] is not None else default

    return {
        "store_code": toko["store_code"],
        "store_name": toko["store_name"],
        "store_type": toko["store_type"],
        "region": toko["region_canonical"] or toko["region"],
        "sale_org_large": toko["sale_org_large"],
        "province": toko["province_canonical"] or toko["province"],
        "city": toko["city"],
        "address": toko["address"],
        "rsm": toko["regional_manager"],
        "abm": nilai(showcase, "abm") or toko["area_manager"],
        "dm": nilai(showcase, "dm"),
        "salesman": toko["salesman"],
        "jumlah_so": nilai(penjualan, "jumlah_so", 0),
        "nilai_penjualan": nilai(penjualan, "nilai_penjualan", 0),
        "penjualan_bulanan": nilai(penjualan, "penjualan_bulanan", 0),
        "top_spu": nilai(penjualan, "top_spu"),
        "showcase": nilai(showcase, "showcase", 0),
        "demotable": nilai(showcase, "demotable", 0),
        "wallbay": nilai(showcase, "wallbay", 0),
        "jumlah_promotor": nilai(promotor, "jumlah_promotor", 0),
        "gaji_promotor": nilai(promotor, "gaji_bulanan", 0),
        "aset_jumlah": nilai(aset, "jumlah", 0),
        "aset_terakhir": nilai(aset, "terakhir"),
        "aset_material": materials,
        "pengajuan": pengajuan,
    }


def _haversine(lat1, lon1, lat2, lon2) -> float:
    from math import asin, cos, radians, sin, sqrt
    if None in (lat1, lon1, lat2, lon2):
        return 9999.0
    r = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    return round(2 * r * asin(sqrt(a)), 1)


def _gudang_summary() -> dict:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    gudang = conn.execute("""
        SELECT w.kode, w.nama, w.kota, w.latitude, w.longitude,
               COUNT(s.id) AS item, COALESCE(SUM(s.qty), 0) AS qty
        FROM warehouse w LEFT JOIN warehouse_stok s ON s.warehouse_kode = w.kode
        GROUP BY w.kode ORDER BY w.nama
    """).fetchall()
    kategori = conn.execute("""
        SELECT kategori, COUNT(*) AS item, SUM(qty) AS qty
        FROM warehouse_stok GROUP BY kategori ORDER BY qty DESC
    """).fetchall()
    rendah = conn.execute("""
        SELECT s.warehouse_kode, w.nama AS gudang, s.nama_barang, s.qty
        FROM warehouse_stok s JOIN warehouse w ON w.kode = s.warehouse_kode
        WHERE s.qty <= 5 ORDER BY s.qty, s.nama_barang LIMIT 12
    """).fetchall()
    mutasi = conn.execute("""
        SELECT tanggal, warehouse_kode, store_code, nama_barang, qty, jenis
        FROM warehouse_mutasi ORDER BY id DESC LIMIT 10
    """).fetchall()
    total = conn.execute("SELECT COUNT(*), COALESCE(SUM(qty),0) FROM warehouse_stok").fetchone()
    conn.close()
    return {
        "gudang": [dict(r) for r in gudang],
        "kategori": [dict(r) for r in kategori],
        "stok_rendah": [dict(r) for r in rendah],
        "mutasi": [dict(r) for r in mutasi],
        "total_item": total[0],
        "total_qty": total[1],
    }


def _gudang_stok(wh: str = "", kata: str = "", limit: int = 300) -> list[dict]:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    where, params = [], []
    if wh:
        where.append("s.warehouse_kode = ?")
        params.append(wh)
    if kata:
        where.append("UPPER(s.nama_barang) LIKE ?")
        params.append(f"%{kata.upper()}%")
    klausa = (" WHERE " + " AND ".join(where)) if where else ""
    rows = conn.execute(
        f"SELECT s.id, s.warehouse_kode, w.nama AS gudang, s.nama_barang, s.qty, "
        f"s.kondisi, s.kategori, s.updated_at FROM warehouse_stok s "
        f"JOIN warehouse w ON w.kode = s.warehouse_kode{klausa} "
        f"ORDER BY w.nama, s.nama_barang LIMIT {int(limit)}", tuple(params)).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def _gudang_terdekat(toko_kode: str, barang: str, butuh: int = 1) -> dict:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    toko = conn.execute(
        "SELECT store_code, store_name, latitude, longitude, region_canonical FROM toko "
        "WHERE store_code = ?", (toko_kode.upper(),)).fetchone()
    if not toko:
        conn.close()
        return {"ok": False, "error": "Store code tidak ditemukan."}

    rows = conn.execute("""
        SELECT w.kode, w.nama, w.kota, w.latitude, w.longitude,
               SUM(s.qty) AS qty, MIN(s.nama_barang) AS contoh
        FROM warehouse w JOIN warehouse_stok s ON s.warehouse_kode = w.kode
        WHERE UPPER(s.nama_barang) LIKE ? AND s.qty > 0
        GROUP BY w.kode
    """, (f"%{barang.upper()}%",)).fetchall()
    conn.close()

    kandidat = []
    for r in rows:
        jarak = _haversine(toko["latitude"], toko["longitude"], r["latitude"], r["longitude"])
        kandidat.append({
            "kode": r["kode"], "nama": r["nama"], "kota": r["kota"],
            "stok": r["qty"], "contoh": r["contoh"], "jarak_km": jarak,
            "cukup": r["qty"] >= butuh,
        })
    kandidat.sort(key=lambda x: (x["jarak_km"], -x["stok"]))
    return {
        "ok": True,
        "toko": dict(toko),
        "barang": barang,
        "butuh": butuh,
        "kandidat": kandidat,
        "rekomendasi": next((k for k in kandidat if k["cukup"]), kandidat[0] if kandidat else None),
    }


def _gudang_suplai(payload: dict) -> dict:
    toko_kode = str(payload.get("toko") or "").strip().upper()
    barang = str(payload.get("barang") or "").strip()
    try:
        qty = int(payload.get("qty") or 0)
    except (TypeError, ValueError):
        qty = 0
    wh_pilih = str(payload.get("warehouse") or "").strip()
    keterangan = str(payload.get("keterangan") or "").strip()

    if not toko_kode or not barang or qty <= 0:
        return {"ok": False, "error": "Toko, barang, dan qty wajib diisi."}

    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row

    if wh_pilih:
        baris = conn.execute(
            "SELECT id, qty FROM warehouse_stok WHERE warehouse_kode=? AND nama_barang=? "
            "AND qty > 0 ORDER BY id", (wh_pilih, barang)).fetchall()
        kandidat = {"kode": wh_pilih, "nama": wh_pilih, "jarak_km": None}
    else:
        hasil = _gudang_terdekat(toko_kode, barang, qty)
        if not hasil.get("ok") or not hasil.get("kandidat"):
            conn.close()
            return {"ok": False, "error": "Tidak ada gudang yang memiliki stok barang tersebut."}
        kandidat = hasil["rekomendasi"]
        baris = conn.execute(
            "SELECT id, qty FROM warehouse_stok WHERE warehouse_kode=? AND nama_barang=? "
            "AND qty > 0 ORDER BY id", (kandidat["kode"], barang)).fetchall()

    tersedia = sum(r["qty"] for r in baris)
    if tersedia < qty:
        conn.close()
        return {"ok": False, "error": f"Stok tidak cukup (tersedia {tersedia}, diminta {qty})."}

    sisa = qty
    for r in baris:
        if sisa <= 0:
            break
        ambil = min(int(r["qty"]), sisa)
        conn.execute("UPDATE warehouse_stok SET qty = qty - ?, updated_at = ? WHERE id = ?",
                     (ambil, datetime.now().isoformat(timespec="seconds"), r["id"]))
        sisa -= ambil

    conn.execute(
        "INSERT INTO warehouse_mutasi (tanggal, warehouse_kode, store_code, nama_barang, qty, jenis, keterangan) "
        "VALUES (?, ?, ?, ?, ?, 'keluar', ?)",
        (datetime.now().isoformat(timespec="seconds"), kandidat["kode"], toko_kode, barang, qty,
         keterangan or "Supply ke toko"))
    conn.commit()
    sisa_stok = conn.execute(
        "SELECT COALESCE(SUM(qty),0) FROM warehouse_stok WHERE warehouse_kode=? AND nama_barang=?",
        (kandidat["kode"], barang)).fetchone()[0]
    conn.close()

    return {
        "ok": True,
        "warehouse": kandidat["kode"],
        "gudang": kandidat.get("nama"),
        "jarak_km": kandidat.get("jarak_km"),
        "toko": toko_kode,
        "barang": barang,
        "qty": qty,
        "sisa_stok": sisa_stok,
    }


def _kv_data(seri: str = "", status: str = "", jenis: str = "", kategori: str = "",
             region: str = "", kata: str = "", limit: int = 300) -> dict:
    """Ringkasan KV per kategori & region; detail hanya bila mencari toko."""
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    where, params = [], []
    if seri:
        where.append("kv.seri = ?")
        params.append(seri)
    if status:
        where.append("kv.status = ?")
        params.append(status)
    if kategori:
        where.append("kv.kategori = ?")
        params.append(kategori)
    if jenis:
        where.append("kv.jenis LIKE ?")
        params.append(f"%{jenis}%")
    if region:
        where.append("COALESCE(t.region_canonical, 'TANPA MASTER') = ?")
        params.append(region)
    if kata:
        where.append("(UPPER(kv.store_code) LIKE ? OR UPPER(kv.store_name) LIKE ?)")
        params += [f"%{kata.upper()}%", f"%{kata.upper()}%"]
    klausa = (" WHERE " + " AND ".join(where)) if where else ""
    dasar = ("FROM kv_visual kv LEFT JOIN toko t ON t.store_code = kv.store_code" + klausa)

    total = conn.execute(
        f"SELECT COUNT(*) baris, SUM(kv.qty) unit, ROUND(SUM(kv.luas_m2),1) m2, "
        f"SUM(COALESCE(kv.biaya,0)) biaya FROM kv_visual kv "
        f"LEFT JOIN toko t ON t.store_code = kv.store_code{klausa}", tuple(params)).fetchone()

    per_kategori = conn.execute(
        f"SELECT kv.kategori, COUNT(*) titik, SUM(kv.qty) unit, ROUND(SUM(kv.luas_m2),1) m2, "
        f"SUM(COALESCE(kv.biaya,0)) biaya {dasar} GROUP BY kv.kategori ORDER BY titik DESC",
        tuple(params)).fetchall()

    per_region = conn.execute(
        f"SELECT COALESCE(t.region_canonical,'TANPA MASTER') region, "
        f"COUNT(DISTINCT kv.store_code) toko, COUNT(*) titik, SUM(kv.qty) unit, "
        f"ROUND(SUM(kv.luas_m2),1) m2, SUM(COALESCE(kv.biaya,0)) biaya {dasar} "
        f"GROUP BY 1 ORDER BY titik DESC", tuple(params)).fetchall()

    per_seri = conn.execute(
        f"SELECT kv.seri, COUNT(*) titik, SUM(kv.qty) unit, ROUND(SUM(kv.luas_m2),1) m2, "
        f"SUM(COALESCE(kv.biaya,0)) biaya {dasar} GROUP BY kv.seri ORDER BY titik DESC",
        tuple(params)).fetchall()

    detail = []
    if kata:
        detail = conn.execute(
            f"SELECT kv.seri, kv.status, kv.kategori, kv.jenis, kv.store_code, kv.store_name, "
            f"kv.panjang_cm, kv.tinggi_cm, kv.qty, kv.luas_m2, kv.harga_m2, kv.biaya, "
            f"kv.rsm, kv.abm, kv.dm {dasar} ORDER BY kv.store_code, kv.kategori "
            f"LIMIT {int(limit)}", tuple(params)).fetchall()

    opsi = {
        "kategori": [r[0] for r in conn.execute(
            "SELECT DISTINCT kategori FROM kv_visual ORDER BY kategori")],
        "seri": [r[0] for r in conn.execute(
            "SELECT DISTINCT seri FROM kv_visual ORDER BY seri")],
        "region": [r[0] for r in conn.execute(
            "SELECT DISTINCT COALESCE(t.region_canonical,'TANPA MASTER') FROM kv_visual kv "
            "LEFT JOIN toko t ON t.store_code = kv.store_code ORDER BY 1")],
        "status": [r[0] for r in conn.execute(
            "SELECT DISTINCT status FROM kv_visual ORDER BY status")],
    }
    conn.close()
    return {
        "ringkasan": dict(total) if total else {},
        "per_kategori": [dict(r) for r in per_kategori],
        "per_region": [dict(r) for r in per_region],
        "per_seri": [dict(r) for r in per_seri],
        "detail": [dict(r) for r in detail],
        "opsi": opsi,
    }


KOTA_TIER1 = {"JAKARTA", "SURABAYA", "BANDUNG", "MEDAN", "SEMARANG", "MAKASSAR",
              "DENPASAR", "PALEMBANG", "TANGERANG SELATAN", "JAKARTA SELATAN",
              "JAKARTA PUSAT", "JAKARTA BARAT", "JAKARTA TIMUR", "JAKARTA UTARA"}
KOTA_TIER2 = {"BEKASI", "TANGERANG", "DEPOK", "BOGOR", "MALANG", "YOGYAKARTA",
              "SURAKARTA", "SOLO", "BATAM", "PEKANBARU", "BALIKPAPAN", "SAMARINDA",
              "PONTIANAK", "MANADO", "SERANG", "CIREBON", "SUKABUMI", "TASIKMALAYA"}

OUTDOOR_WORDS = ("BILLBOARD", "NEON", "WALLSTICKER", "SHOPSIGN", "OUTDOOR", "BALIHO")
INTERIOR_WORDS = ("SIS", "STORE", "WALLBAY", "SHOWCASE", "TABLE", "INTERIOR", "POSM")


def _parse_maps(link: str) -> tuple[float | None, float | None]:
    import re as _re
    if not link:
        return None, None
    pola = [
        r"@(-?\d+\.\d+),(-?\d+\.\d+)",
        r"[?&]q=(-?\d+\.\d+),(-?\d+\.\d+)",
        r"!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)",
    ]
    for p in pola:
        m = _re.search(p, link)
        if m:
            return float(m.group(1)), float(m.group(2))
    return None, None


def _tier_kota(city: str | None, province: str | None) -> tuple[int, str]:
    c = (city or "").upper()
    p = (province or "").upper()
    for nama in KOTA_TIER1:
        if nama in c or nama in p:
            return 3, "Metropolitan"
    for nama in KOTA_TIER2:
        if nama in c or nama in p:
            return 2, "Kota besar"
    return 1, "Kota kecil / kabupaten"


def _branding_tipe(kategori: str | None) -> str:
    k = (kategori or "").upper()
    if any(w in k for w in OUTDOOR_WORDS):
        return "outdoor"
    if any(w in k for w in INTERIOR_WORDS):
        return "interior"
    return "lainnya"


def _penjualan_3bulan(conn, store_code: str) -> dict:
    bulan = [r[0] for r in conn.execute(
        "SELECT DISTINCT bulan FROM penjualan ORDER BY bulan DESC LIMIT 3")]
    if not bulan:
        return {"nilai": 0, "unit": 0, "bulan": []}
    tanda = ",".join("?" for _ in bulan)
    row = conn.execute(
        f"SELECT COALESCE(SUM(harga_so),0), COUNT(*) FROM penjualan "
        f"WHERE store_code = ? AND bulan IN ({tanda})", (store_code, *bulan)).fetchone()
    return {"nilai": row[0] or 0, "unit": row[1] or 0, "bulan": bulan}


def _tren_penjualan(conn, store_code: str, n: int = 6) -> dict:
    rows = conn.execute(
        "SELECT bulan, COALESCE(SUM(harga_so),0) FROM penjualan WHERE store_code = ? "
        "GROUP BY bulan ORDER BY bulan DESC LIMIT ?", (store_code, n)).fetchall()
    rows.reverse()
    return {"labels": [r[0] for r in rows], "data": [float(r[1]) for r in rows]}


def _potensi_sekitar(conn, lat, lon, radius_km: float = 5.0) -> dict:
    if lat is None or lon is None:
        return {"toko": 0, "rata_penjualan": 0, "radius_km": radius_km}
    from math import asin, cos, radians, sin, sqrt
    rows = conn.execute("""
        SELECT t.latitude, t.longitude, COALESCE(a.nilai_penjualan,0)
        FROM toko t LEFT JOIN analisis_toko a ON a.store_code = t.store_code
        WHERE t.latitude IS NOT NULL AND t.longitude IS NOT NULL
    """).fetchall()
    total, jumlah = 0.0, 0
    for tlat, tlon, nilai in rows:
        dlat, dlon = radians(tlat - lat), radians(tlon - lon)
        a = sin(dlat / 2) ** 2 + cos(radians(lat)) * cos(radians(tlat)) * sin(dlon / 2) ** 2
        if 2 * 6371 * asin(sqrt(a)) <= radius_km:
            total += float(nilai or 0)
            jumlah += 1
    return {"toko": jumlah,
            "rata_penjualan": round(total / jumlah) if jumlah else 0,
            "radius_km": radius_km}


def _stok_untuk(kategori: str, qty: float) -> dict:
    import istilah

    baku = istilah.cari_baku(kategori or "")
    if baku:
        pola = istilah.pola_like(baku)
    else:
        k = (kategori or "").upper()
        if "WALLBAY" in k:
            pola = ["%WALLBAY%", "%MEJA%"]
        elif "SHOWCASE" in k:
            pola = ["%SHOWCASE%", "%ETALASE%"]
        elif "BILLBOARD" in k or "NEON" in k or "LIGHTBOX" in k:
            pola = ["%LIGHTBOX%", "%NEON%"]
        elif "POSM" in k or "TENTCARD" in k:
            pola = ["%TENTCARD%"]
        else:
            pola = [f"%{k}%"] if k else ["%SHOWCASE%", "%ETALASE%"]

    syarat = " OR ".join("UPPER(s.nama_barang) LIKE ?" for _ in pola)
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(f"""
        SELECT w.kode, w.nama, w.latitude, w.longitude, SUM(s.qty) AS qty,
               MIN(s.nama_barang) AS contoh
        FROM warehouse w JOIN warehouse_stok s ON s.warehouse_kode = w.kode
        WHERE ({syarat}) AND s.qty > 0
        GROUP BY w.kode ORDER BY qty DESC
    """, tuple(pola)).fetchall()
    conn.close()
    total = sum(r["qty"] for r in rows)
    if not rows:
        status = "kosong"
    elif total < qty:
        status = "kurang"
    else:
        status = "cukup"
    return {"status": status, "total": total, "kunci": baku or (kategori or ""),
            "pola": pola, "gudang": [dict(r) for r in rows]}


def _analisis_pengajuan(payload: dict) -> dict:
    kode = str(payload.get("store_code") or "").strip().upper()
    link = str(payload.get("link_maps") or "").strip()
    nama_baru = str(payload.get("store_name") or "").strip()
    jenis = str(payload.get("jenis") or "investment").strip().lower()
    kategori = str(payload.get("kategori") or "").strip().upper()
    deskripsi = str(payload.get("deskripsi") or "").strip()
    try:
        qty = float(payload.get("qty") or 1)
    except (TypeError, ValueError):
        qty = 1.0

    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    toko = conn.execute("SELECT * FROM toko WHERE store_code = ?", (kode,)).fetchone() if kode else None
    lat, lon = _parse_maps(link)
    if toko and toko["latitude"] and toko["longitude"]:
        lat = lat or toko["latitude"]
        lon = lon or toko["longitude"]

    penjualan = _penjualan_3bulan(conn, kode) if kode else {"nilai": 0, "unit": 0, "bulan": []}
    promo = conn.execute(
        "SELECT COUNT(*) FROM promotor WHERE store_code = ?", (kode,)).fetchone()[0] if kode else 0
    tren = _tren_penjualan(conn, kode) if kode else {"labels": [], "data": []}

    kota = toko["city"] if toko else None
    prov = toko["province_canonical"] or toko["province"] if toko else None
    tier, tier_label = _tier_kota(kota, prov)
    tipe_branding = _branding_tipe(kategori)

    skor_penjualan = min(penjualan["nilai"] / 1_000_000_000, 1.0) * 40
    skor_promotor = 20 if promo > 0 else 0
    skor_lokasi = {3: 20, 2: 14, 1: 8}[tier]
    skor_branding = {"outdoor": 20, "interior": 12}.get(tipe_branding, 8)
    skor = round(skor_penjualan + skor_promotor + skor_lokasi + skor_branding)

    stok = _stok_untuk(kategori, qty)
    stok["kebutuhan"] = qty
    gudang_terdekat = None
    if stok["gudang"] and lat is not None:
        for g in stok["gudang"]:
            g["jarak_km"] = _haversine(lat, lon, g["latitude"], g["longitude"])
        stok["gudang"].sort(key=lambda g: g["jarak_km"])
        gudang_terdekat = stok["gudang"][0]

    potensi = {}
    if not penjualan["nilai"]:
        potensi = _potensi_sekitar(conn, lat, lon)

    estimasi, dasar = _estimasi(jenis, kategori, qty)
    conn.close()

    if stok["status"] == "cukup":
        aksi = "supply"
        rekomendasi = (f"Stok gudang mencukupi ({stok['total']} unit). "
                       f"Suplai dari {gudang_terdekat['nama']} — {gudang_terdekat['jarak_km']} km.")
    elif stok["status"] == "kurang":
        aksi = "beli_sebagian"
        rekomendasi = (f"Stok gudang hanya {stok['total']} dari {qty:g} unit. "
                       f"Suplai sebagian dari {gudang_terdekat['nama'] if gudang_terdekat else '-'} "
                       f"dan ajukan pembelian kekurangan ke admin.")
    else:
        aksi = "beli"
        rekomendasi = ("Stok gudang kosong. Pengajuan diteruskan ke admin untuk pembelian material baru "
                       f"(estimasi {dasar}).")

    if promo:
        rekomendasi += f" Toko berpromotor ({promo} orang) — prioritas tinggi."
    if tier >= 2:
        rekomendasi += f" Lokasi {tier_label.lower()} — nilai promosi tinggi."

    chart = None
    if tren["labels"]:
        chart = {"type": "line", "labels": tren["labels"],
                 "series": [{"name": "Penjualan (Rp)", "data": tren["data"]}],
                 "title": "Tren penjualan 6 bulan"}

    return {
        "ok": True,
        "toko": {
            "store_code": kode or None,
            "store_name": toko["store_name"] if toko else (nama_baru or "Toko baru"),
            "baru": bool(not toko),
            "kota": kota, "province": prov, "region": toko["region_canonical"] if toko else None,
            "latitude": lat, "longitude": lon,
            "promotor": promo,
            "penjualan_3bulan": penjualan["nilai"],
            "penjualan_bulanan": round(penjualan["nilai"] / 3) if penjualan["nilai"] else 0,
        },
        "skor_prioritas": skor,
        "komponen": {
            "penjualan": round(skor_penjualan), "promotor": skor_promotor,
            "lokasi": skor_lokasi, "branding": skor_branding,
        },
        "lokasi": {"tier": tier, "label": tier_label, "sumber": "google_maps" if link else "master"},
        "branding": {"kategori": kategori, "tipe": tipe_branding},
        "stok": stok,
        "gudang_terdekat": gudang_terdekat,
        "potensi_sekitar": potensi,
        "estimasi_biaya": estimasi,
        "dasar_estimasi": dasar,
        "aksi": aksi,
        "rekomendasi": rekomendasi,
        "chart": chart,
    }


def _ensure_quotation(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS quotation (
            id INTEGER PRIMARY KEY, tanggal TEXT, store_code TEXT, jenis TEXT,
            material TEXT, vendor TEXT, qty REAL, harga_satuan REAL, total REAL,
            catatan TEXT, sumber TEXT
        )""")


def _quotation_data(material: str = "", jenis: str = "") -> dict:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    _ensure_quotation(conn)

    where, params = [], []
    if material:
        where.append("UPPER(material) LIKE ?")
        params.append(f"%{material.upper()}%")
    if jenis:
        where.append("jenis = ?")
        params.append(jenis)
    klausa = (" WHERE " + " AND ".join(where)) if where else ""
    tersimpan = [dict(r) for r in conn.execute(
        f"SELECT * FROM quotation{klausa} ORDER BY id DESC LIMIT 100", tuple(params))]

    # pembanding dari master harga vendor
    vendor = [dict(r) for r in conn.execute(
        "SELECT vendor, kategori, material, harga, unit FROM vendor_harga "
        "WHERE (? = '' OR UPPER(kategori) LIKE ?) ORDER BY kategori, harga",
        (material, f"%{material.upper()}%"))] if material else [
        dict(r) for r in conn.execute(
            "SELECT vendor, kategori, material, harga, unit FROM vendor_harga "
            "ORDER BY kategori, harga")]

    kategori = [r[0] for r in conn.execute(
        "SELECT DISTINCT kategori FROM vendor_harga ORDER BY kategori")]
    conn.close()

    # rekomendasi: vendor termurah per kategori
    per_kategori: dict[str, dict] = {}
    for v in vendor:
        k = v["kategori"]
        if k not in per_kategori or v["harga"] < per_kategori[k]["harga"]:
            per_kategori[k] = v
    return {
        "tersimpan": tersimpan,
        "vendor": vendor,
        "kategori": kategori,
        "rekomendasi": list(per_kategori.values()),
    }


def _simpan_quotation(payload: dict) -> dict:
    material = str(payload.get("material") or "").strip()
    vendor = str(payload.get("vendor") or "").strip()
    if not material or not vendor:
        return {"ok": False, "error": "Material dan vendor wajib diisi."}
    try:
        qty = float(payload.get("qty") or 1)
        harga = float(payload.get("harga_satuan") or 0)
    except (TypeError, ValueError):
        return {"ok": False, "error": "Qty/harga tidak valid."}
    conn = sqlite3.connect(ASISTEN.db_path)
    _ensure_quotation(conn)
    cur = conn.execute(
        "INSERT INTO quotation (tanggal, store_code, jenis, material, vendor, qty, harga_satuan, "
        "total, catatan, sumber) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual')",
        (datetime.now().isoformat(timespec="seconds"), str(payload.get("store_code") or "").upper() or None,
         str(payload.get("jenis") or "produksi"), material, vendor, qty, harga, qty * harga,
         str(payload.get("catatan") or "") or None))
    conn.commit()
    nomor = cur.lastrowid
    conn.close()
    return {"ok": True, "id": nomor, "total": qty * harga}


GRUP_STATUS = {
    "disetujui": ["disetujui", "disuplai", "po_dibuat", "dibeli"],
    "belum": ["baru", "perlu_pembelian"],
    "dibatalkan": ["dibatalkan"],
}


def _pengajuan_list(status: str = "", kata: str = "", limit: int = 200) -> dict:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    where, params = [], []
    if status:
        daftar = GRUP_STATUS.get(status, [status])
        tanda = ",".join("?" for _ in daftar)
        where.append(f"status IN ({tanda})")
        params += daftar
    if kata:
        where.append("(UPPER(store_code) LIKE ? OR UPPER(store_name) LIKE ?)")
        params += [f"%{kata.upper()}%", f"%{kata.upper()}%"]
    klausa = (" WHERE " + " AND ".join(where)) if where else ""
    try:
        baris = [dict(r) for r in conn.execute(
            f"SELECT *, (SELECT id FROM po WHERE po.pengajuan_id = pengajuan.id "
            f"AND po.status <> 'diganti' ORDER BY id DESC LIMIT 1) AS po_id, "
            f"(SELECT nomor FROM po WHERE po.pengajuan_id = pengajuan.id "
            f"AND po.status <> 'diganti' ORDER BY id DESC LIMIT 1) AS po_nomor, "
            f"(SELECT total FROM po WHERE po.pengajuan_id = pengajuan.id "
            f"AND po.status <> 'diganti' ORDER BY id DESC LIMIT 1) AS po_total, "
            f"(SELECT status FROM po WHERE po.pengajuan_id = pengajuan.id "
            f"AND po.status <> 'diganti' ORDER BY id DESC LIMIT 1) AS po_status "
            f"FROM pengajuan{klausa} ORDER BY "
            f"CASE status WHEN 'perlu_pembelian' THEN 0 WHEN 'baru' THEN 1 ELSE 2 END, "
            f"skor_prioritas DESC, id DESC LIMIT {int(limit)}", tuple(params))]
    except sqlite3.Error:
        baris = [dict(r) for r in conn.execute(
            f"SELECT * FROM pengajuan{klausa} ORDER BY id DESC LIMIT {int(limit)}", tuple(params))]

    mentah = {r[0]: r[1] for r in conn.execute(
        "SELECT status, COUNT(*) FROM pengajuan GROUP BY status")}
    hitung = {
        "total": sum(mentah.values()),
        "perlu_pembelian": mentah.get("perlu_pembelian", 0),
        "baru": mentah.get("baru", 0),
        "disetujui": sum(mentah.get(s, 0) for s in GRUP_STATUS["disetujui"]),
        "ditolak": mentah.get("ditolak", 0) + mentah.get("dibatalkan", 0),
        "dibatalkan": mentah.get("dibatalkan", 0),
    }
    conn.close()
    return {"baris": baris, "hitung": hitung}


def _pengajuan_aksi(payload: dict) -> dict:
    try:
        pid = int(payload.get("id") or 0)
    except (TypeError, ValueError):
        pid = 0
    aksi = str(payload.get("aksi") or "").strip().lower()
    alasan = str(payload.get("alasan") or "").strip()

    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute("SELECT * FROM pengajuan WHERE id = ?", (pid,)).fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": "Pengajuan tidak ditemukan."}

    if aksi == "setuju":
        conn.execute("UPDATE pengajuan SET status = 'disetujui' WHERE id = ?", (pid,))
        hasil = {"ok": True, "status": "disetujui"}
    elif aksi == "tolak":
        conn.execute(
            "UPDATE pengajuan SET status = 'ditolak', "
            "rekomendasi = COALESCE(rekomendasi,'') || ? WHERE id = ?",
            (f" | Ditolak admin: {alasan or 'tanpa alasan'}", pid))
        hasil = {"ok": True, "status": "ditolak"}
    elif aksi == "beli":
        conn.execute("UPDATE pengajuan SET status = 'dibeli' WHERE id = ?", (pid,))
        hasil = {"ok": True, "status": "dibeli"}
    elif aksi == "batal_po":
        conn.execute("UPDATE po SET status = 'dibatalkan' WHERE pengajuan_id = ?", (pid,))
        conn.execute(
            "UPDATE pengajuan SET status = 'dibatalkan', "
            "rekomendasi = COALESCE(rekomendasi,'') || ? WHERE id = ?",
            (f" | PO dibatalkan: {alasan or 'tanpa alasan'}", pid))
        hasil = {"ok": True, "status": "dibatalkan"}
    elif aksi == "suplai":
        kategori = row["kategori"] or ""
        qty = int(row["qty"] or 1)
        kandidat = _stok_untuk(kategori, qty)
        gudang = row["gudang_saran"] or (kandidat["gudang"][0]["nama"] if kandidat["gudang"] else None)
        kode_wh = None
        for g in kandidat["gudang"]:
            if g["nama"] == gudang:
                kode_wh = g["kode"]
                break
        if not kode_wh and kandidat["gudang"]:
            kode_wh = kandidat["gudang"][0]["kode"]
        pola = kandidat.get("pola") or [f"%{kandidat['kunci']}%"]
        syarat = " OR ".join("UPPER(nama_barang) LIKE ?" for _ in pola)
        stok = conn.execute(
            "SELECT nama_barang, SUM(qty) AS q FROM warehouse_stok "
            f"WHERE warehouse_kode = ? AND ({syarat}) AND qty > 0 "
            "GROUP BY nama_barang ORDER BY q DESC LIMIT 1",
            (kode_wh, *pola)).fetchone()
        conn.close()
        if not stok:
            return {"ok": False, "error": "Barang tidak ditemukan di gudang tujuan."}
        hasil_supply = _gudang_suplai({
            "toko": row["store_code"], "barang": stok["nama_barang"], "qty": qty,
            "warehouse": kode_wh, "keterangan": f"Pengajuan #{pid}",
        })
        if not hasil_supply.get("ok"):
            return hasil_supply
        conn = sqlite3.connect(ASISTEN.db_path)
        conn.execute("UPDATE pengajuan SET status = 'disuplai', gudang_saran = ?, jarak_km = ? WHERE id = ?",
                     (kode_wh, row["jarak_km"], pid))
        conn.commit()
        conn.close()
        return {"ok": True, "status": "disuplai", "suplai": hasil_supply}
    else:
        conn.close()
        return {"ok": False, "error": "Aksi tidak dikenal."}

    conn.commit()
    conn.close()
    return hasil


def _kolom_quotation(conn) -> None:
    _ensure_quotation(conn)
    ada = {r[1] for r in conn.execute("PRAGMA table_info(quotation)")}
    for kol, tipe in [("pengajuan_id", "INTEGER"), ("file_name", "TEXT"),
                      ("items", "TEXT"), ("status", "TEXT DEFAULT 'tersimpan'"),
                      ("pkp", "INTEGER"), ("ppn_persen", "REAL"), ("ppn_nominal", "REAL"),
                      ("pph23_nominal", "REAL")]:
        if kol not in ada:
            conn.execute(f"ALTER TABLE quotation ADD COLUMN {kol} {tipe}")


def _ensure_po(conn) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS po (
            id INTEGER PRIMARY KEY, nomor TEXT, tanggal TEXT, pengajuan_id INTEGER,
            quotation_id INTEGER, vendor TEXT, store_code TEXT, store_name TEXT,
            deskripsi TEXT, items TEXT, subtotal REAL, ppn REAL, total REAL,
            status TEXT, pemohon TEXT
        )""")
    ada = {r[1] for r in conn.execute("PRAGMA table_info(po)")}
    for kol, tipe in [("dpp", "REAL"), ("ppn", "REAL"), ("pph23", "REAL"),
                      ("total_bayar", "REAL"), ("pkp", "INTEGER"), ("ppn_persen", "REAL")]:
        if kol not in ada:
            conn.execute(f"ALTER TABLE po ADD COLUMN {kol} {tipe}")


def _upload_quotation(payload: dict) -> dict:
    try:
        pid = int(payload.get("pengajuan_id") or 0)
    except (TypeError, ValueError):
        pid = 0
    files = payload.get("files") or []
    if not pid or not files:
        return {"ok": False, "error": "Pengajuan dan file PDF wajib diisi."}

    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    peng = conn.execute("SELECT * FROM pengajuan WHERE id = ?", (pid,)).fetchone()
    if not peng:
        conn.close()
        return {"ok": False, "error": "Pengajuan tidak ditemukan."}
    _kolom_quotation(conn)

    hasil = []
    for f in files[:5]:
        nama = str(f.get("name") or "quotation.pdf")[:120]
        mentah = str(f.get("data") or "")
        if "," in mentah[:80]:
            mentah = mentah.split(",", 1)[1]
        try:
            isi = base64.b64decode(mentah)
        except Exception:  # noqa: BLE001
            hasil.append({"ok": False, "file": nama, "error": "File tidak terbaca."})
            continue

        folder = BASE_DIR / "data" / "upload"
        folder.mkdir(parents=True, exist_ok=True)
        aman = re.sub(r"[^A-Za-z0-9._-]+", "_", nama)[:80] or "quotation.pdf"
        simpan = folder / f"{datetime.now():%Y%m%d_%H%M%S}_{aman}"
        try:
            simpan.write_bytes(isi)
        except OSError:
            pass

        parsed = pdf_teks.baca_quotation(isi, nama)
        vendor = str(f.get("vendor") or parsed["vendor"] or nama)
        total = float(f.get("total") or parsed["total"] or 0)
        items = parsed["items"]
        pajak = parsed.get("pajak") or {}
        conn.execute("DELETE FROM quotation WHERE pengajuan_id = ? AND file_name = ?",
                     (pid, nama))
        cur = conn.execute(
            "INSERT INTO quotation (tanggal, store_code, jenis, material, vendor, qty, "
            "harga_satuan, total, catatan, sumber, pengajuan_id, file_name, items, status, "
            "pkp, ppn_persen, ppn_nominal, pph23_nominal) "
            "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?, 'pdf', ?, ?, ?, 'tersimpan', ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), peng["store_code"], peng["jenis"],
             peng["kategori"] or "LAINNYA", vendor, total, total,
             f"Upload {nama} ({len(items)} item)", pid, nama, json.dumps(items, ensure_ascii=False),
             1 if pajak.get("pkp") else 0, float(pajak.get("ppn_persen") or 0),
             float(pajak.get("ppn") or 0), float(pajak.get("pph23") or 0)))
        hasil.append({"ok": True, "id": cur.lastrowid, "file": nama, "vendor": vendor,
                      "total": total, "jumlah_item": len(items),
                      "pkp": bool(pajak.get("pkp")),
                      "ppn": pajak.get("ppn"), "pph23": pajak.get("pph23"),
                      "terbaca": parsed["terbaca"]})
    conn.commit()
    conn.close()
    return {"ok": True, "hasil": hasil}


def _quotation_pengajuan(pid: int) -> dict:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    _kolom_quotation(conn)
    _ensure_po(conn)
    peng = conn.execute("SELECT * FROM pengajuan WHERE id = ?", (pid,)).fetchone()
    if not peng:
        conn.close()
        return {"ok": False, "error": "Pengajuan tidak ditemukan."}
    quotes = [dict(r) for r in conn.execute(
        "SELECT id, tanggal, vendor, total, file_name, items, status FROM quotation "
        "WHERE pengajuan_id = ? ORDER BY total ASC", (pid,))]
    po = conn.execute("SELECT id, nomor, total, vendor FROM po WHERE pengajuan_id = ? "
                      "ORDER BY id DESC LIMIT 1", (pid,)).fetchone()
    conn.close()
    termurah = next((q for q in quotes if float(q["total"] or 0) > 0), None)
    estimasi = float(peng["estimasi_biaya"] or 0)
    selisih = None
    if termurah and estimasi:
        selisih = round((termurah["total"] - estimasi) / estimasi * 100, 1)
    return {
        "ok": True,
        "pengajuan": dict(peng),
        "quotes": quotes,
        "termurah_id": termurah["id"] if termurah else None,
        "estimasi": estimasi,
        "selisih_persen": selisih,
        "po": dict(po) if po else None,
    }


def _ubah_quotation(payload: dict) -> dict:
    try:
        qid = int(payload.get("id") or 0)
    except (TypeError, ValueError):
        qid = 0
    if not qid:
        return {"ok": False, "error": "Quotation tidak valid."}
    conn = sqlite3.connect(ASISTEN.db_path)
    _kolom_quotation(conn)
    row = conn.execute("SELECT id FROM quotation WHERE id = ?", (qid,)).fetchone()
    if not row:
        conn.close()
        return {"ok": False, "error": "Quotation tidak ditemukan."}
    vendor = str(payload.get("vendor") or "").strip()
    try:
        total = float(payload.get("total") or 0)
    except (TypeError, ValueError):
        total = 0
    if total <= 0 and not vendor:
        conn.close()
        return {"ok": False, "error": "Isi nominal atau nama vendor."}
    if total > 0:
        conn.execute(
            "UPDATE quotation SET total = ?, harga_satuan = ?, "
            "vendor = CASE WHEN ? <> '' THEN ? ELSE vendor END WHERE id = ?",
            (total, total, vendor, vendor, qid))
    else:
        conn.execute("UPDATE quotation SET vendor = ? WHERE id = ?", (vendor, qid))
    conn.commit()
    conn.close()
    return {"ok": True}


def _hapus_quotation(payload: dict) -> dict:
    try:
        qid = int(payload.get("id") or 0)
    except (TypeError, ValueError):
        qid = 0
    conn = sqlite3.connect(ASISTEN.db_path)
    _kolom_quotation(conn)
    conn.execute("DELETE FROM quotation WHERE id = ?", (qid,))
    conn.commit()
    conn.close()
    return {"ok": True}


def _pilih_quotation(payload: dict) -> dict:
    try:
        qid = int(payload.get("id") or 0)
    except (TypeError, ValueError):
        qid = 0
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    _kolom_quotation(conn)
    _ensure_po(conn)
    q = conn.execute("SELECT * FROM quotation WHERE id = ?", (qid,)).fetchone()
    if not q:
        conn.close()
        return {"ok": False, "error": "Quotation tidak ditemukan."}
    if float(q["total"] or 0) <= 0:
        conn.close()
        return {"ok": False, "error": "Nominal quotation masih 0 — isi nominal manual dulu."}
    peng = conn.execute("SELECT * FROM pengajuan WHERE id = ?", (q["pengajuan_id"],)).fetchone()
    if not peng:
        conn.close()
        return {"ok": False, "error": "Pengajuan tidak ditemukan."}

    conn.execute("UPDATE quotation SET status = 'ditolak' WHERE pengajuan_id = ? AND id <> ?",
                 (q["pengajuan_id"], qid))
    conn.execute("UPDATE quotation SET status = 'dipilih' WHERE id = ?", (qid,))

    total = float(q["total"] or 0)
    pkp = int(q["pkp"] or 0) if "pkp" in q.keys() else 1
    ppn = float(q["ppn_nominal"] or 0) if "ppn_nominal" in q.keys() else 0
    ppn_persen = float(q["ppn_persen"] or 0) if "ppn_persen" in q.keys() else 0
    pph23 = float(q["pph23_nominal"] or 0) if "pph23_nominal" in q.keys() else 0
    if pkp and ppn <= 0 and total > 0:
        ppn = round(total / 1.11 * 0.11, 0)
        ppn_persen = ppn_persen or 11.0
    if not pkp:
        ppn, ppn_persen = 0.0, 0.0
    dpp = round(total - ppn, 0) if pkp else total
    total_bayar = round(total - pph23, 0)

    lama = conn.execute(
        "SELECT id FROM po WHERE pengajuan_id = ? ORDER BY id", (peng["id"],)).fetchall()
    if lama:
        po_baru = lama[0]["id"]
        conn.execute(
            "UPDATE po SET tanggal = ?, quotation_id = ?, vendor = ?, store_code = ?, store_name = ?, "
            "deskripsi = ?, items = ?, subtotal = ?, dpp = ?, ppn = ?, pph23 = ?, total = ?, "
            "total_bayar = ?, pkp = ?, ppn_persen = ?, status = 'dibuat', pemohon = ? WHERE id = ?",
            (datetime.now().isoformat(timespec="seconds"), qid, q["vendor"], peng["store_code"],
             peng["store_name"], peng["deskripsi"], q["items"] or "[]", dpp, dpp, ppn, pph23,
             total, total_bayar, pkp, ppn_persen, peng["pemohon"], po_baru))
        for sisa in lama[1:]:
            conn.execute("UPDATE po SET status = 'diganti' WHERE id = ?", (sisa["id"],))
    else:
        cur = conn.execute(
            "INSERT INTO po (nomor, tanggal, pengajuan_id, quotation_id, vendor, store_code, "
            "store_name, deskripsi, items, subtotal, dpp, ppn, pph23, total, total_bayar, "
            "pkp, ppn_persen, status, pemohon) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'dibuat', ?)",
            ("-", datetime.now().isoformat(timespec="seconds"), peng["id"], qid, q["vendor"],
             peng["store_code"], peng["store_name"], peng["deskripsi"], q["items"] or "[]",
             dpp, dpp, ppn, pph23, total, total_bayar, pkp, ppn_persen, peng["pemohon"]))
        po_baru = cur.lastrowid
    nomor = f"PO.{po_baru:03d}/AKG/XI/{datetime.now():%Y}"
    conn.execute("UPDATE po SET nomor = ? WHERE id = ?", (nomor, po_baru))
    conn.execute("UPDATE pengajuan SET status = 'po_dibuat', gudang_saran = COALESCE(gudang_saran, ?) "
                 "WHERE id = ?", (q["vendor"], peng["id"]))
    conn.commit()
    conn.close()
    return {"ok": True, "po_id": po_baru, "nomor": nomor, "total": total,
            "ppn": ppn, "pph23": pph23, "total_bayar": total_bayar}


def _po_detail(po_id: int) -> dict:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    _ensure_po(conn)
    row = conn.execute("SELECT * FROM po WHERE id = ?", (po_id,)).fetchone()
    conn.close()
    if not row:
        return {"ok": False}
    data = dict(row)
    try:
        data["items"] = json.loads(data.get("items") or "[]")
    except json.JSONDecodeError:
        data["items"] = []
    return {"ok": True, "po": data}


def _reparse_quotation(payload: dict) -> dict:
    """Baca ulang PDF yang sudah tersimpan untuk memperbarui nominal."""
    try:
        pid = int(payload.get("pengajuan_id") or 0)
    except (TypeError, ValueError):
        pid = 0
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    _kolom_quotation(conn)
    rows = conn.execute("SELECT id, file_name, vendor FROM quotation WHERE pengajuan_id = ?",
                        (pid,)).fetchall()
    folder = BASE_DIR / "data" / "upload"
    diperbarui = []
    for r in rows:
        if not r["file_name"]:
            continue
        aman = re.sub(r"[^A-Za-z0-9._-]+", "_", r["file_name"])
        kandidat = sorted(folder.glob(f"*{aman}")) if folder.exists() else []
        if not kandidat and folder.exists():
            inti = aman.split(".")[0][:24]
            kandidat = sorted(folder.glob(f"*{inti}*"))
        if not kandidat:
            continue
        isi = kandidat[-1].read_bytes()
        hasil = pdf_teks.baca_quotation(isi, r["file_name"])
        if not hasil["total"]:
            continue
        pajak = hasil.get("pajak") or {}
        conn.execute(
            "UPDATE quotation SET total = ?, harga_satuan = ?, items = ?, "
            "vendor = CASE WHEN ? <> '' THEN ? ELSE vendor END, "
            "pkp = ?, ppn_persen = ?, ppn_nominal = ?, pph23_nominal = ? WHERE id = ?",
            (hasil["total"], hasil["total"], json.dumps(hasil["items"], ensure_ascii=False),
             hasil["vendor"], hasil["vendor"],
             1 if pajak.get("pkp") else 0, float(pajak.get("ppn_persen") or 0),
             float(pajak.get("ppn") or 0), float(pajak.get("pph23") or 0), r["id"]))
        try:
            conn.execute("UPDATE po SET items = ?, vendor = ? WHERE quotation_id = ?",
                         (json.dumps(hasil["items"], ensure_ascii=False), hasil["vendor"], r["id"]))
        except sqlite3.Error:
            pass
        diperbarui.append({"id": r["id"], "vendor": hasil["vendor"], "total": hasil["total"]})
    conn.commit()
    conn.close()
    return {"ok": True, "diperbarui": diperbarui}


def _rekap_data(periode: str = "bulan") -> dict:
    """Rekap PO (biaya nyata) per hari/minggu/bulan, per kategori & vendor."""
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    _ensure_po(conn)
    rows = conn.execute("""
        SELECT p.tanggal, p.vendor, p.total, p.status AS status_po,
               COALESCE(g.jenis, '-') AS jenis,
               COALESCE(g.kategori, '-') AS kategori,
               COALESCE(g.store_name, '-') AS store_name
        FROM po p LEFT JOIN pengajuan g ON g.id = p.pengajuan_id
        ORDER BY p.tanggal
    """).fetchall()
    conn.close()

    aktif = [r for r in rows if (r["status_po"] or "") not in ("dibatalkan", "diganti")]
    batal = [r for r in rows if (r["status_po"] or "") in ("dibatalkan", "diganti")]

    def kunci(tanggal: str) -> str:
        t = (tanggal or "")[:10]
        if not t:
            return "-"
        if periode == "hari":
            return t
        if periode == "minggu":
            try:
                from datetime import date
                d = date.fromisoformat(t)
                y, w, _ = d.isocalendar()
                return f"{y}-W{w:02d}"
            except ValueError:
                return t
        return t[:7]

    seri: dict[str, dict] = {}
    vendor: dict[str, dict] = {}
    kategori: dict[str, dict] = {}
    for r in aktif:
        k = kunci(r["tanggal"])
        s = seri.setdefault(k, {"periode": k, "total": 0.0, "jumlah": 0})
        s["total"] += float(r["total"] or 0)
        s["jumlah"] += 1

        v = vendor.setdefault(r["vendor"] or "-", {"vendor": r["vendor"] or "-", "total": 0.0, "jumlah": 0})
        v["total"] += float(r["total"] or 0)
        v["jumlah"] += 1

        kt = kategori.setdefault(r["kategori"] or "-", {"kategori": r["kategori"] or "-", "total": 0.0, "jumlah": 0})
        kt["total"] += float(r["total"] or 0)
        kt["jumlah"] += 1

    total = sum(float(r["total"] or 0) for r in aktif)
    return {
        "periode": periode,
        "ringkasan": {
            "total": total,
            "jumlah_po": len(aktif),
            "jumlah_dibatalkan": len(batal),
            "rata_rata": round(total / len(aktif)) if aktif else 0,
        },
        "seri": sorted(seri.values(), key=lambda x: x["periode"]),
        "vendor": sorted(vendor.values(), key=lambda x: -x["total"]),
        "kategori": sorted(kategori.values(), key=lambda x: -x["total"]),
    }


_RUTE_CACHE: dict[tuple, dict] = {}


def _rute_jalan(dari: str, ke: str) -> dict:
    """Rute kendaraan via OSRM (gratis, tanpa API key)."""
    try:
        lat1, lon1 = [float(x) for x in dari.split(",")]
        lat2, lon2 = [float(x) for x in ke.split(",")]
    except ValueError:
        return {"ok": False, "error": "Format koordinat salah."}
    kunci = (round(lat1, 5), round(lon1, 5), round(lat2, 5), round(lon2, 5))
    if kunci in _RUTE_CACHE:
        return _RUTE_CACHE[kunci]

    url = (f"https://router.project-osrm.org/route/v1/driving/"
           f"{lon1},{lat1};{lon2},{lat2}?overview=full&geometries=geojson")
    try:
        with urllib.request.urlopen(url, timeout=12) as r:
            data = json.loads(r.read().decode("utf-8"))
        rute = data["routes"][0]
        geom = [[c[1], c[0]] for c in rute["geometry"]["coordinates"]]
        hasil = {"ok": True, "jarak_km": round(rute["distance"] / 1000, 1),
                 "menit": round(rute["duration"] / 60), "geometri": geom}
    except Exception as exc:  # noqa: BLE001
        hasil = {"ok": False, "error": str(exc)[:120]}
    _RUTE_CACHE[kunci] = hasil
    return hasil


def _posm_data() -> dict:
    """Ringkasan pencapaian instalasi POSM per ABM/region."""
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    try:
        total = conn.execute(
            "SELECT COUNT(*) target, COALESCE(SUM(terpasang),0) terpasang, "
            "COALESCE(SUM(via_gs),0) via_gs, COALESCE(SUM(via_manual),0) via_manual "
            "FROM posm_target").fetchone()
        abm = [dict(r) for r in conn.execute(
            "SELECT * FROM posm_abm ORDER BY ach DESC, terpasang DESC")]
        try:
            per_dm = [dict(r) for r in conn.execute(
                "SELECT * FROM posm_dm ORDER BY denda_dm DESC LIMIT 60")]
        except sqlite3.Error:
            per_dm = []
        luar = [dict(r) for r in conn.execute(
            "SELECT store_code, store_name, sumber, abm, province, city FROM posm_laporan "
            "WHERE di_target = 0 ORDER BY sumber, store_name LIMIT 100")]
        belum = [dict(r) for r in conn.execute(
            "SELECT store_code, store_name, abm, dm FROM posm_target WHERE terpasang = 0 "
            "ORDER BY abm, store_name LIMIT 300")]
        titik = []
        for r in conn.execute("""
            SELECT p.store_code, p.store_name, p.abm, p.terpasang, p.via_gs, p.via_manual,
                   t.latitude, t.longitude, t.region_canonical
            FROM posm_target p LEFT JOIN toko t ON t.store_code = p.store_code
            WHERE t.latitude IS NOT NULL AND t.longitude IS NOT NULL
        """):
            titik.append({"kode": r["store_code"], "nama": r["store_name"], "abm": r["abm"],
                          "status": "terpasang" if r["terpasang"] else "belum",
                          "sumber": "GS" if r["via_gs"] else ("MANUAL" if r["via_manual"] else None),
                          "lat": r["latitude"], "lon": r["longitude"], "region": r["region_canonical"]})
        per_region = [dict(r) for r in conn.execute("""
            SELECT COALESCE(t.region_canonical,'TANPA REGION') region,
                   COUNT(*) target, SUM(p.terpasang) terpasang
            FROM posm_target p LEFT JOIN toko t ON t.store_code = p.store_code
            GROUP BY 1 ORDER BY terpasang DESC""")]
    except sqlite3.Error:
        conn.close()
        return {"ok": False, "error": "Data POSM belum diimpor. Jalankan import_posm.py."}
    conn.close()

    t = dict(total)
    t["belum"] = t["target"] - t["terpasang"]
    t["ach"] = round(t["terpasang"] / t["target"] * 100, 1) if t["target"] else 0
    t["luar_target"] = len(luar)
    t["denda_abm"] = sum(float(a.get("denda_abm") or 0) for a in abm)
    t["denda_dm"] = sum(float(d.get("denda_dm") or 0) for d in per_dm)
    try:
        lap = sqlite3.connect(ASISTEN.db_path)
        t["laporan_total"] = lap.execute("SELECT COUNT(*) FROM posm_laporan").fetchone()[0]
        t["laporan_gs"] = lap.execute(
            "SELECT COUNT(*) FROM posm_laporan WHERE sumber='GS'").fetchone()[0]
        t["laporan_manual"] = lap.execute(
            "SELECT COUNT(*) FROM posm_laporan WHERE sumber='MANUAL'").fetchone()[0]
        lap.close()
    except sqlite3.Error:
        t["laporan_total"] = t["laporan_gs"] = t["laporan_manual"] = 0
    return {"ok": True, "ringkasan": t, "abm": abm, "luar_target": luar,
            "belum": belum, "titik": titik, "region": per_region, "per_dm": per_dm}


def _budget_data() -> dict:
    """Rekap budget branding: PO vs invoice (lunas/belum)."""
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    try:
        po = conn.execute(
            "SELECT COALESCE(SUM(total),0) total, COUNT(*) n, MIN(tahun) awal, MAX(tahun) akhir "
            "FROM budget_po").fetchone()
        inv = conn.execute(
            "SELECT status, COALESCE(SUM(total),0) total, COUNT(*) n "
            "FROM budget_invoice GROUP BY status").fetchall()
        per_tahun_po = [dict(r) for r in conn.execute(
            "SELECT tahun, SUM(total) total, COUNT(*) n FROM budget_po "
            "WHERE tahun IS NOT NULL GROUP BY tahun ORDER BY tahun")]
        per_tahun_inv = [dict(r) for r in conn.execute(
            "SELECT tahun, status, SUM(total) total, COUNT(*) n FROM budget_invoice "
            "WHERE tahun IS NOT NULL GROUP BY tahun, status ORDER BY tahun")]
        bulan_po = [dict(r) for r in conn.execute(
            "SELECT substr(tanggal,1,7) bulan, SUM(total) total FROM budget_po "
            "WHERE tanggal IS NOT NULL AND tanggal <> '' GROUP BY 1 ORDER BY 1")]
        bulan_inv = [dict(r) for r in conn.execute(
            "SELECT substr(tanggal,1,7) bulan, SUM(total) total FROM budget_invoice "
            "WHERE status='LUNAS' AND tanggal IS NOT NULL GROUP BY 1 ORDER BY 1")]
        kategori = [dict(r) for r in conn.execute(
            "SELECT kategori, SUM(total) total, COUNT(*) n FROM budget_po "
            "GROUP BY kategori ORDER BY total DESC")]
        vendor_po = [dict(r) for r in conn.execute(
            "SELECT vendor, SUM(total) total, COUNT(*) n FROM budget_po "
            "GROUP BY vendor ORDER BY total DESC LIMIT 10")]
        vendor_inv = [dict(r) for r in conn.execute(
            "SELECT vendor, SUM(total) total FROM budget_invoice WHERE status='LUNAS' "
            "GROUP BY vendor ORDER BY total DESC LIMIT 10")]
    except sqlite3.Error:
        conn.close()
        return {"ok": False, "error": "Data budget belum diimpor. Jalankan import_budget.py."}
    conn.close()

    lunas = next((dict(r) for r in inv if r["status"] == "LUNAS"), {"total": 0, "n": 0})
    belum = next((dict(r) for r in inv if r["status"] == "BELUM"), {"total": 0, "n": 0})
    total_inv = float(lunas["total"]) + float(belum["total"])

    tahun = sorted({int(r["tahun"]) for r in per_tahun_po if r["tahun"]}
                   | {int(r["tahun"]) for r in per_tahun_inv if r["tahun"]})
    tahun_aktif = max(tahun) if tahun else None

    yoy = []
    total_lunas = 0.0
    total_belum = 0.0
    for t in tahun:
        p = sum(float(r["total"]) for r in per_tahun_po if r["tahun"] == t)
        l = sum(float(r["total"]) for r in per_tahun_inv if r["tahun"] == t and r["status"] == "LUNAS")
        b = sum(float(r["total"]) for r in per_tahun_inv if r["tahun"] == t and r["status"] == "BELUM")
        total_lunas += l
        total_belum += b
        yoy.append({"tahun": t, "po": p, "lunas": l, "belum": b,
                    "rasio": round(l / p * 100, 1) if p else None})

    return {
        "ok": True,
        "ringkasan": {
            "total_po": float(po["total"]), "jumlah_po": po["n"],
            "total_invoice": total_inv, "lunas": total_lunas,
            "belum": total_belum, "jumlah_invoice": int(lunas["n"]) + int(belum["n"]),
            "rasio_lunas": round(total_lunas / total_inv * 100, 1) if total_inv else 0,
            "tahun_awal": po["awal"], "tahun_akhir": po["akhir"],
            "tahun_aktif": tahun_aktif,
            "catatan": ("Status pembayaran diambil dari kolom 'set' pada master invoice "
                        "(ALREADY PAID / NOT YET PAID). Invoice ganda antar-sheet digabung."),
        },
        "yoy": yoy,
        "bulan_po": bulan_po,
        "bulan_invoice": bulan_inv,
        "kategori": kategori,
        "vendor_po": vendor_po,
        "vendor_invoice": vendor_inv,
    }


def _audit_list(store: str = "", limit: int = 100) -> dict:
    """Daftar audit + URL foto untuk galeri."""
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    dashboard.ensure_table(conn)
    where, params = [], []
    if store:
        where.append("UPPER(store_code) LIKE ?")
        params.append(f"%{store.upper()}%")
    klausa = (" WHERE " + " AND ".join(where)) if where else ""
    rows = conn.execute(
        f"SELECT id, store_code, tipe_toko, skor, status, dibuat, foto, ringkasan "
        f"FROM audit_foto{klausa} ORDER BY id DESC LIMIT ?", (*params, limit)).fetchall()
    conn.close()

    hasil = []
    for r in rows:
        try:
            daftar = json.loads(r["foto"]) if r["foto"] else []
        except json.JSONDecodeError:
            daftar = [r["foto"]] if r["foto"] else []
        urls = []
        for p in daftar:
            p = str(p)
            if p.startswith("/") or ":" in p[:3]:
                urls.append("/foto-lama/" + Path(p).name)
            else:
                urls.append("/foto/" + p)
        hasil.append({"id": r["id"], "store_code": r["store_code"], "tipe": r["tipe_toko"],
                      "skor": r["skor"], "status": r["status"], "dibuat": r["dibuat"],
                      "foto": urls, "ringkasan": r["ringkasan"]})
    return {"ok": True, "baris": hasil}


def _kanal_toko(nama: str | None, tipe: str | None) -> str:
    n = (nama or "").upper()
    t = (tipe or "").upper()
    if "ERAFONE" in n:
        return "ERAFONE"
    if "BRAND STORE" in t or "REALME STORE" in n or "REALME EXPERIENCE" in n:
        return "REALME STORE"
    if "NKA" in t:
        return "NKA"
    return "TRADI"


def _launch_meta() -> dict:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row

    def aman(sql, param=()):
        try:
            return conn.execute(sql, param).fetchall()
        except sqlite3.Error:
            return []

    toko = aman("SELECT COUNT(*) n, SUM(promotor) p, SUM(online) o FROM launch_toko")
    posm = aman("SELECT COUNT(*) n FROM launch_posm")
    jual = aman("SELECT COUNT(*) n FROM launch_penjualan")
    seri = [r[0] for r in aman(
        "SELECT DISTINCT seri FROM launch_penjualan WHERE seri IS NOT NULL ORDER BY seri")]
    spu = [r[0] for r in aman(
        "SELECT DISTINCT spu FROM launch_penjualan WHERE spu IS NOT NULL ORDER BY spu")]
    spu_map: dict[str, list[str]] = {}
    for r in aman("SELECT DISTINCT seri, spu FROM launch_penjualan WHERE spu IS NOT NULL"):
        spu_map.setdefault(r[0] or "Lainnya", []).append(r[1])
    for daftar in spu_map.values():
        daftar.sort()
    bulan = [r[0] for r in aman(
        "SELECT DISTINCT bulan FROM launch_penjualan WHERE bulan IS NOT NULL ORDER BY bulan DESC")]
    tipe = [r[0] for r in aman(
        "SELECT DISTINCT store_type FROM launch_toko WHERE store_type IS NOT NULL ORDER BY store_type")]
    kategori = [r[0] for r in aman(
        "SELECT DISTINCT kategori FROM launch_posm WHERE kategori IS NOT NULL ORDER BY kategori")]
    conn.close()
    return {
        "ok": True,
        "toko": toko[0]["n"] if toko else 0,
        "promotor": toko[0]["p"] if toko else 0,
        "online": toko[0]["o"] if toko else 0,
        "posm": posm[0]["n"] if posm else 0,
        "penjualan": jual[0]["n"] if jual else 0,
        "seri": seri, "spu": spu, "spu_map": spu_map,
        "bulan": bulan, "tipe_toko": tipe, "kategori_posm": kategori,
    }


def _launch_hitung(seri: str = "", spu: list[str] | None = None, bulan_n: int = 3,
                   min_nilai: float = 0, promotor_saja: bool = False, batas: int = 0,
                   jenis: str = "semua") -> dict:
    spu = [s for s in (spu or []) if s]
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA temp_store = MEMORY")
    try:
        total_jual = conn.execute("SELECT COUNT(*) FROM launch_penjualan").fetchone()[0]
        if not total_jual:
            conn.close()
            return {"ok": False, "error": "Data penjualan belum diunggah."}
        semua_bulan = [r[0] for r in conn.execute(
            "SELECT DISTINCT bulan FROM launch_penjualan WHERE bulan IS NOT NULL "
            "ORDER BY bulan DESC LIMIT ?", (bulan_n,))]
        if semua_bulan:
            tanda = ",".join("?" for _ in semua_bulan)
            syarat_bulan = f"bulan IN ({tanda})"
            params: list = list(semua_bulan)
        else:
            syarat_bulan = "1 = 1"
            params = []
        syarat_seri = ""
        if seri:
            syarat_seri += " AND seri = ?"
            params.append(seri)
        if spu:
            syarat_seri += " AND spu IN (" + ",".join("?" for _ in spu) + ")"
            params.extend(spu)

        jual = {r["store_code"]: dict(r) for r in conn.execute(
            f"SELECT store_code, SUM(nilai) nilai, SUM(qty) qty FROM launch_penjualan "
            f"WHERE {syarat_bulan}{syarat_seri} GROUP BY store_code", tuple(params))}

        toko = [dict(r) for r in conn.execute("SELECT * FROM launch_toko")]
    except sqlite3.Error as exc:
        conn.close()
        return {"ok": False, "error": f"Tabel launch bermasalah: {exc}"}
    conn.close()

    kandidat = []
    for t in toko:
        if t.get("online"):
            continue
        status = (t.get("status") or "").upper()
        if status and not any(k in status for k in ("ENABLE", "AKTIF", "ACTIVE")):
            continue
        j = jual.get(t["store_code"], {})
        nilai = float(j.get("nilai") or 0)
        qty = float(j.get("qty") or 0)
        # bila memilih seri/SPU tertentu, hanya toko yang benar-benar menjual produk itu
        if (seri or spu) and nilai <= 0:
            continue
        if nilai < min_nilai:
            continue
        if promotor_saja and not t.get("promotor"):
            continue
        kandidat.append({
            "store_code": t["store_code"], "store_name": t.get("store_name"),
            "store_type": t.get("store_type"), "segmen": t.get("segmen"),
            "kanal": _kanal_toko(t.get("store_name"), t.get("store_type")),
            "region": t.get("region"),
            "province": t.get("province"), "city": t.get("city"),
            "promotor": int(t.get("promotor") or 0),
            "nilai": nilai, "qty": qty,
        })

    kandidat.sort(key=lambda x: (-x["promotor"], -x["nilai"]))
    total_kandidat = len(kandidat)
    if batas and batas > 0:
        kandidat = kandidat[:batas]

    promotor_n = sum(1 for t in kandidat if t["promotor"])
    total_nilai = sum(t["nilai"] for t in kandidat)
    total_qty = sum(t["qty"] for t in kandidat)
    per_kanal: dict[str, int] = {}
    for t in kandidat:
        per_kanal[t["kanal"]] = per_kanal.get(t["kanal"], 0) + 1

    daftar = kandidat
    if jenis == "promotor":
        daftar = [t for t in kandidat if t["promotor"]]
    elif jenis == "non":
        daftar = [t for t in kandidat if not t["promotor"]]

    return {
        "ok": True,
        "ringkasan": {
            "bulan": semua_bulan,
            "total_kandidat": total_kandidat,
            "target": len(kandidat),
            "promotor": promotor_n,
            "non_promotor": len(kandidat) - promotor_n,
            "total_nilai": total_nilai,
            "total_qty": total_qty,
            "seri": seri or "semua",
            "spu": ", ".join(spu) if spu else "semua",
            "batas": batas,
            "per_kanal": per_kanal,
            "jenis": jenis,
            "tampil": len(daftar),
        },
        "target": daftar[:5000],
    }


def _launch_export(**params) -> bytes:
    """Buat file Excel hasil rekomendasi target toko."""
    data = _launch_hitung(**params)
    if not data.get("ok"):
        raise ValueError(data.get("error") or "Gagal menghitung target.")
    r = data["ringkasan"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Target Toko"
    ws.append(["REKOMENDASI TARGET TOKO POSM"])
    ws.append(["Periode", ", ".join(r["bulan"])])
    ws.append(["Seri", r["seri"]])
    ws.append(["SPU", r["spu"]])
    ws.append(["Filter", "Promotor" if r["jenis"] == "promotor" else
               ("Non-promotor" if r["jenis"] == "non" else "Semua")])
    ws.append(["Jumlah target", r["target"]])
    ws.append(["Promotor", r["promotor"]])
    ws.append(["Non-promotor", r["non_promotor"]])
    ws.append(["Total penjualan", r["total_nilai"]])
    ws.append(["Total unit", r["total_qty"]])
    ws.append([])
    judul = ["No", "Store Code", "Nama Toko", "Kanal", "Tipe Toko", "Region",
             "Provinsi", "Kota", "Penjualan", "Unit", "Promotor"]
    ws.append(judul)
    for i, t in enumerate(data["target"], 1):
        ws.append([i, t["store_code"], t["store_name"], t["kanal"], t["store_type"],
                   t["region"], t["province"], t["city"], t["nilai"], t["qty"],
                   "Promotor" if t["promotor"] else "Non-promotor"])
    ws.column_dimensions["A"].width = 6
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 42
    for kol in ("D", "E", "F", "G", "H"):
        ws.column_dimensions[kol].width = 16
    ws.column_dimensions["I"].width = 16
    ws.column_dimensions["J"].width = 10
    ws.column_dimensions["K"].width = 14
    from io import BytesIO
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _peta_data() -> list[dict]:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    try:
        rows = conn.execute("""
            SELECT t.store_code AS kode, t.store_name AS nama,
                   t.latitude AS lat, t.longitude AS lon,
                   t.region_canonical AS region,
                   (SELECT COUNT(*) FROM aset_branding a WHERE a.store_code = t.store_code) AS aset,
                   COALESCE(an.nilai_penjualan, 0) AS nilai,
                   COALESCE(s.showcase, 0) AS showcase,
                   COALESCE(pr.jumlah_promotor, 0) AS promotor
            FROM toko t
            LEFT JOIN analisis_toko an ON an.store_code = t.store_code
            LEFT JOIN showcase_demolive s ON s.store_code = t.store_code
            LEFT JOIN promotor_toko pr ON pr.store_code = t.store_code
            WHERE t.latitude IS NOT NULL AND t.longitude IS NOT NULL
        """).fetchall()
    except sqlite3.Error:
        rows = []
    conn.close()
    return [
        {"kode": r["kode"], "nama": r["nama"], "lat": r["lat"], "lon": r["lon"],
         "region": r["region"], "aset": r["aset"], "nilai": r["nilai"],
         "showcase": r["showcase"], "promotor": r["promotor"]}
        for r in rows
    ]


def _estimasi(jenis: str, kategori: str | None, qty: float) -> tuple[float, str]:
    conn = sqlite3.connect(ASISTEN.db_path)
    try:
        if (jenis or "").lower().startswith("maint"):
            row = conn.execute(
                "SELECT median, jumlah FROM benchmark_biaya "
                "WHERE dimensi='jenis' AND kunci='MAINTENANCE'").fetchone()
            if row:
                return round(row[0], 0), f"median MAINTENANCE ({row[1]} PO)"
        key = (kategori or "").upper()
        if key:
            row = conn.execute(
                "SELECT harga_satuan, dasar FROM harga_asumsi WHERE material_kunci=?",
                (key,)).fetchone()
            if row:
                return (round(row[0] * max(qty, 1), 0),
                        f"harga acuan {key} Rp {row[0]:,.0f} x {max(qty,1):g} ({row[1]})".replace(",", "."))
        row = conn.execute(
            "SELECT median, jumlah FROM benchmark_biaya WHERE dimensi='material' AND kunci=?",
            (key,)).fetchone()
        if row:
            return round(row[0] * max(qty, 1), 0), f"median material {key} ({row[1]} PO) x {max(qty,1):g}"
        row = conn.execute(
            "SELECT median, jumlah FROM benchmark_biaya "
            "WHERE dimensi='jenis' AND kunci='PRODUCTION'").fetchone()
        if row:
            return round(row[0] * max(qty, 1), 0), f"median PRODUCTION ({row[1]} PO) x {max(qty,1):g}"
    except sqlite3.Error:
        pass
    finally:
        conn.close()
    return 0.0, "belum ada data pembanding"


def auth_token(password: str) -> str:
    return hashlib.sha256(("asisten-data::" + password).encode("utf-8")).hexdigest()


def _hash_password(password: str, salt: str) -> str:
    return hashlib.sha256((salt + "::" + password).encode("utf-8")).hexdigest()


def _ensure_auth_tables() -> None:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY, username TEXT UNIQUE, nama TEXT,
            salt TEXT, password_hash TEXT, role TEXT DEFAULT 'area',
            aktif INTEGER DEFAULT 1, created_at TEXT
        )""")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY, username TEXT, role TEXT,
            created_at TEXT, expires_at TEXT
        )""")
    jumlah = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if jumlah == 0:
        import secrets as _secrets
        sandi = ASISTEN.access_password or "admin123"
        salt = _secrets.token_hex(8)
        conn.execute(
            "INSERT INTO users (username, nama, salt, password_hash, role, aktif, created_at) "
            "VALUES ('admin', 'Administrator', ?, ?, 'admin', 1, ?)",
            (salt, _hash_password(sandi, salt), datetime.now().isoformat(timespec="seconds")))
        for nama_user, nama in (("area_jabar", "Area Jawa Barat"), ("area_jateng", "Area Jawa Tengah")):
            salt2 = _secrets.token_hex(8)
            conn.execute(
                "INSERT INTO users (username, nama, salt, password_hash, role, aktif, created_at) "
                "VALUES (?, ?, ?, ?, 'area', 1, ?)",
                (nama_user, nama, salt2, _hash_password("area-2026", salt2),
                 datetime.now().isoformat(timespec="seconds")))
    conn.commit()
    conn.close()


ADMIN_ONLY = ("/admin", "/quotation", "/api/quotation", "/api/pengajuan/list",
              "/agreement-reset", "/api/agreement/hapus",
              "/api/pengajuan/aksi", "/api/gudang/suplai", "/api/reload", "/api/config",
              "/api/users", "/po", "/api/po", "/api/posm/upload", "/api/budget/upload",
              "/api/launch/upload", "/api/dampak/simpan", "/api/dampak/otomatis",
              "/api/evaluasi/jalankan", "/api/evaluasi/reset", "/api/kesiapan/simpan", "/api/brandstore/update", "/api/brandstore/muat", "/posm-standar", "/api/posm/standar-simpan", "/api/posm/daftar", "/api/posm/unggah-planogram", "/api/posm/hlm-simpan", "/api/posm/standar-hapus", "/api/posm/standar-aktif", "/api/posm/riwayat-hapus")


def _cek_login(username: str, password: str) -> dict | None:
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT * FROM users WHERE username = ? AND aktif = 1", (username.strip().lower(),)).fetchone()
    conn.close()
    if not row:
        return None
    if hmac.compare_digest(_hash_password(password, row["salt"]), row["password_hash"]):
        return {"username": row["username"], "nama": row["nama"], "role": row["role"]}
    return None


def _buat_sesi(user: dict) -> str:
    import secrets as _secrets
    from datetime import timedelta
    token = _secrets.token_hex(24)
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.execute(
        "INSERT INTO sessions (token, username, role, created_at, expires_at) VALUES (?, ?, ?, ?, ?)",
        (token, user["username"], user["role"],
         datetime.now().isoformat(timespec="seconds"),
         (datetime.now() + timedelta(days=7)).isoformat(timespec="seconds")))
    conn.commit()
    conn.close()
    return token


def _sesi_dari_token(token: str) -> dict | None:
    if not token:
        return None
    conn = sqlite3.connect(ASISTEN.db_path)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "SELECT s.username, s.role, u.nama FROM sessions s LEFT JOIN users u ON u.username = s.username "
        "WHERE s.token = ? AND s.expires_at > ?",
        (token, datetime.now().isoformat(timespec="seconds"))).fetchone()
    conn.close()
    return dict(row) if row else None


def _catat_audit(kode: str, tipe: str, skor: float, items: list[dict],
                 catatan: str = "", foto: list[str] | None = None) -> None:
    """Salin pemeriksaan brand store ke audit_foto agar muncul di dashboard."""
    status = "sesuai" if skor >= 85 else ("perlu_perbaikan" if skor >= 60 else "tidak_sesuai")
    kurang = [str(x.get("nama")) for x in items if str(x.get("status")) in
              ("tidak", "tidak_ada", "tidak_standar", "tidak_terlihat")]
    try:
        conn = sqlite3.connect(ASISTEN.db_path)
        conn.execute("""INSERT INTO audit_foto (foto, tipe_toko, skor, status, temuan, ringkasan, model, dibuat, store_code)
                        VALUES (?,?,?,?,?,?,?,?,?)""",
                     ((foto or [""])[0], tipe, skor, status, ", ".join(kurang)[:300],
                      str(catatan or "")[:300], "brandstore-ai",
                      datetime.now().isoformat(timespec="seconds"), kode or "AREA"))
        conn.commit()
        conn.close()
    except sqlite3.Error:
        pass


class Handler(BaseHTTPRequestHandler):
    server_version = "AsistenData/1.0"
    protocol_version = "HTTP/1.1"

    # ---------- util ----------
    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    # ---------- autentikasi ----------
    def _token(self) -> str:
        cookie = self.headers.get("Cookie") or ""
        for part in cookie.split(";"):
            name, _, value = part.strip().partition("=")
            if name == AUTH_COOKIE:
                return value
        return ""

    def _user(self) -> dict | None:
        return _sesi_dari_token(self._token())

    def _auth_ok(self) -> bool:
        if not ASISTEN.access_password and not self._token():
            return True
        return self._user() is not None

    def _guard(self, path: str) -> bool:
        """True bila permintaan sudah ditangani (ditolak / dialihkan)."""
        if path in PUBLIC_PATHS:
            return False
        if path.startswith(("/i18n", "/auth-ui", "/theme.css", "/styles.css",
                            "/dashboard.css", "/portal.css", "/style.css",
                            "/img/", "/foto/", "/posm-gambar/")):
            return False
        user = self._user()
        if not user:
            if path.startswith("/api/"):
                self._send_json({"ok": False, "error": "Perlu login."}, 401)
            else:
                self.send_response(302)
                self.send_header("Location", "/login")
                self.send_header("Content-Length", "0")
                self.end_headers()
            return True
        if any(path == p or path.startswith(p + "/") for p in ADMIN_ONLY) and user["role"] != "admin":
            if path.startswith("/api/"):
                self._send_json({"ok": False, "error": "Khusus admin."}, 403)
            else:
                self.send_response(302)
                self.send_header("Location", "/portal")
                self.send_header("Content-Length", "0")
                self.end_headers()
            return True
        return False

    def _send_download(self, filename: str, data: bytes, ctype: str) -> None:
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _send_file(self, path: Path, download: bool = False) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(404, "Tidak ditemukan")
            return
        data = path.read_bytes()
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "application/javascript; charset=utf-8"
        if path.suffix == ".css":
            ctype = "text/css; charset=utf-8"
        if path.suffix in (".html", ".js", ".css") and "charset" not in ctype:
            ctype += "; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        if download:
            from urllib.parse import quote
            fname = path.name
            fallback = fname.encode("ascii", "ignore").decode() or "download"
            self.send_header(
                "Content-Disposition",
                f'attachment; filename="{fallback}"; filename*=UTF-8\'\'{quote(fname)}')
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 60_000_000:
            return {}
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return {}

    def _read_raw(self, maks: int = 80_000_000) -> bytes:
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > maks:
            return b""
        return self.rfile.read(n)

    def _simpan_launch(self, jenis: str, nama_asli: str, isi: bytes) -> None:
        if jenis not in ("toko", "promotor", "posm", "penjualan"):
            self._send_json({"ok": False, "error": "Jenis tidak dikenal."}, 400)
            return
        if not isi:
            self._send_json({"ok": False, "error": "File kosong atau terlalu besar."}, 400)
            return
        try:
            folder = BASE_DIR / "data" / "upload"
            folder.mkdir(parents=True, exist_ok=True)
            nama = re.sub(r"[^A-Za-z0-9._-]+", "_", nama_asli or f"launch_{jenis}.xlsx")
            ext = Path(nama).suffix or ".xlsx"
            dasar = Path(nama).stem[:60]
            (folder / f"{datetime.now():%Y%m%d_%H%M%S}_launch_{jenis}_{dasar}{ext}").write_bytes(isi)
            hasil = import_launch.impor_bytes(jenis, isi, ASISTEN.db_path)
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": f"Gagal memproses: {exc}"}, 400)
            return
        self._send_json({"ok": True, "jenis": jenis, "hasil": hasil})

    
    def _handle_audit(self, payload: dict) -> None:
        if not ASISTEN.api_key:
            self._send_json({"ok": False, "error": "API key belum diisi. Buka Pengaturan dulu."}, 400)
            return

        images = payload.get("images")
        if not images and payload.get("image"):
            images = [payload["image"]]
        tipe = str(payload.get("tipe") or "sis_35")
        store_code = str(payload.get("store_code") or "").strip() or None
        if not isinstance(images, list) or not images:
            self._send_json({"ok": False, "error": "Tidak ada foto yang dikirim."}, 400)
            return
        try:
            blobs = [vision.decode_data_url(str(x)) for x in images[:8]]
            hasil = vision.audit_images(ASISTEN, blobs, tipe, vision.load_standar())
        except OSError:
            sys.stderr.write(f"  [audit] gagal baca gambar ({len(images)} foto)\n")
            self._send_json({
                "ok": False,
                "error": "Gambar tidak bisa dibaca (mungkin format HEIC atau file rusak). "
                         "Konversi ke JPG/PNG lalu unggah lagi."}, 400)
            return
        except (ValueError, LLMError) as exc:
            sys.stderr.write(f"  [audit] error: {exc}\n")
            self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        sys.stderr.write(
            f"  [audit] tipe={tipe} foto={len(blobs)} skor={hasil['skor']} "
            f"status={hasil['status']} model={ASISTEN.cfg.get('model')}\n"
        )

        uploads = BASE_DIR / "data" / "foto"
        folder = uploads / f"{datetime.now():%Y}" / f"{datetime.now():%m}"
        if store_code:
            folder = folder / re.sub(r"[^A-Za-z0-9_-]+", "_", store_code.upper())
        folder.mkdir(parents=True, exist_ok=True)
        stamp = f"{datetime.now():%Y%m%d_%H%M%S}_{tipe}"
        paths: list[str] = []
        for index, blob in enumerate(blobs, 1):
            target = folder / f"{stamp}_{index}.jpg"
            try:
                target.write_bytes(blob)
                paths.append(str(target.relative_to(uploads)).replace("\\", "/"))
            except OSError:
                pass

        try:
            conn = sqlite3.connect(ASISTEN.db_path)
            dashboard.ensure_table(conn)
            conn.execute(
                "INSERT INTO audit_foto (foto, tipe_toko, skor, status, temuan, ringkasan, "
                "model, dibuat, store_code) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (json.dumps(paths, ensure_ascii=False), hasil["tipe"], hasil["skor"], hasil["status"],
                 json.dumps(hasil["temuan"], ensure_ascii=False), hasil["ringkasan"],
                 ASISTEN.cfg.get("model") or "", datetime.now().isoformat(timespec="seconds"),
                 store_code),
            )
            conn.commit()
            conn.close()
        except sqlite3.Error:
            pass

        self._send_json({
            "ok": True,
            "tipe": hasil["tipe"],
            "skor": hasil["skor"],
            "status": hasil["status"],
            "ringkasan": hasil["ringkasan"],
            "temuan": hasil["temuan"],
            "keyakinan": hasil.get("keyakinan"),
            "model": ASISTEN.cfg.get("model"),
            "foto": paths,
            "jumlah_foto": hasil.get("jumlah_foto", len(blobs)),
            "store_code": store_code,
            "answer": (f"Audit {len(blobs)} foto ({hasil['tipe']}): skor **{hasil['skor']}** "
                       f"({hasil['status']}). {hasil['ringkasan']}"),
        })

    def _cari_toko(self, kata: str) -> list[dict]:
        if not kata:
            return []
        conn = sqlite3.connect(ASISTEN.db_path)
        conn.row_factory = sqlite3.Row
        pola = f"%{kata.upper()}%"
        try:
            rows = conn.execute(
                "SELECT store_code, store_name, store_type, region_canonical, city, "
                "province_canonical FROM toko "
                "WHERE UPPER(store_code) LIKE ? OR UPPER(store_name) LIKE ? "
                "ORDER BY CASE WHEN UPPER(store_code) = ? THEN 0 ELSE 1 END, store_name "
                "LIMIT 10", (pola, pola, kata.upper())).fetchall()
        except sqlite3.Error:
            rows = []
        conn.close()
        return [dict(r) for r in rows]

    def _handle_pengajuan(self, payload: dict) -> None:
        kode = str(payload.get("store_code") or "").strip().upper()
        jenis = str(payload.get("jenis") or "investment").strip().lower()
        kategori = str(payload.get("kategori") or "").strip().upper()
        deskripsi = str(payload.get("deskripsi") or "").strip()
        pemohon = str(payload.get("pemohon") or "").strip()
        link = str(payload.get("link_maps") or "").strip()
        try:
            qty = float(payload.get("qty") or 1)
        except (TypeError, ValueError):
            qty = 1.0

        if not kode and not link:
            self._send_json({"ok": False, "error": "Store code atau link Google Maps wajib diisi."}, 400)
            return
        if not deskripsi:
            self._send_json({"ok": False, "error": "Deskripsi kebutuhan wajib diisi."}, 400)
            return

        analisis = _analisis_pengajuan(payload)
        toko = analisis["toko"]
        stok_info = analisis["stok"]
        gudang = analisis.get("gudang_terdekat") or {}
        estimasi = analisis["estimasi_biaya"]
        bulanan = toko["penjualan_bulanan"] or 0
        rasio = round(estimasi / bulanan * 100, 2) if bulanan else None

        conn = sqlite3.connect(ASISTEN.db_path)
        conn.execute(
            "CREATE TABLE IF NOT EXISTS pengajuan ("
            "id INTEGER PRIMARY KEY, tanggal TEXT, store_code TEXT, store_name TEXT, "
            "jenis TEXT, kategori TEXT, deskripsi TEXT, qty REAL, estimasi_biaya REAL, "
            "dasar_estimasi TEXT, penjualan_bulanan REAL, rasio_estimasi REAL, "
            "pemohon TEXT, status TEXT)")
        ada = {r[1] for r in conn.execute("PRAGMA table_info(pengajuan)")}
        for kolom, tipe in [
            ("link_maps", "TEXT"), ("lat", "REAL"), ("lon", "REAL"),
            ("skor_prioritas", "INTEGER"), ("status_stok", "TEXT"), ("gudang_saran", "TEXT"),
            ("jarak_km", "REAL"), ("stok_tersedia", "INTEGER"), ("potensi_sekitar", "INTEGER"),
            ("rekomendasi", "TEXT"),
        ]:
            if kolom not in ada:
                conn.execute(f"ALTER TABLE pengajuan ADD COLUMN {kolom} {tipe}")

        status_awal = "baru" if analisis["aksi"] == "supply" else "perlu_pembelian"
        cur = conn.execute(
            "INSERT INTO pengajuan (tanggal, store_code, store_name, jenis, kategori, deskripsi, "
            "qty, estimasi_biaya, dasar_estimasi, penjualan_bulanan, rasio_estimasi, pemohon, "
            "status, link_maps, lat, lon, skor_prioritas, status_stok, gudang_saran, jarak_km, "
            "stok_tersedia, potensi_sekitar, rekomendasi) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), kode or None, toko["store_name"], jenis,
             kategori or None, deskripsi, qty, estimasi, analisis["dasar_estimasi"], bulanan, rasio,
             pemohon or None, status_awal, link or None, toko["latitude"], toko["longitude"],
             analisis["skor_prioritas"], stok_info["status"], gudang.get("nama"),
             gudang.get("jarak_km"), stok_info["total"],
             analisis.get("potensi_sekitar", {}).get("rata_penjualan"),
             analisis["rekomendasi"]))
        nomor = cur.lastrowid
        conn.commit()
        conn.close()

        analisis.update({
            "ok": True,
            "id": nomor,
            "estimasi_biaya": estimasi,
            "dasar_estimasi": analisis["dasar_estimasi"],
            "penjualan_bulanan": bulanan,
            "rasio_estimasi": rasio,
            "pemohon": pemohon,
        })
        self._send_json(analisis)

    def log_message(self, fmt: str, *args) -> None:  # ringkas
        sys.stderr.write("  %s\n" % (fmt % args))

    # ---------- routes ----------
    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]
        if self._guard(path):
            return
        if path == "/login":
            self._send_file(WEB_DIR / "login.html")
            return
        if path in ("/", "/index.html"):
            self._send_file(WEB_DIR / "index.html")
            return
        if path == "/dashboard":
            self._send_file(WEB_DIR / "dashboard.html")
            return
        if path == "/portal":
            self._send_file(WEB_DIR / "portal.html")
            return
        if path == "/peta":
            self._send_file(WEB_DIR / "peta.html")
            return
        if path == "/aset":
            self._send_file(WEB_DIR / "aset.html")
            return

        if path == "/agreement-reset":
            self._send_file(WEB_DIR / "agreement-reset.html")
            return

        if path == "/agreement":
            self._send_file(WEB_DIR / "agreement.html")
            return

        if path == "/api/agreement/region":
            self._send_json({"ok": True, "region": agreement.daftar_region()})
            return

        if path == "/api/agreement/toko":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            q = (query.get("q") or [""])[0].strip()
            rsm = (query.get("rsm") or [""])[0].strip()
            abm = (query.get("abm") or [""])[0].strip()
            dm = (query.get("dm") or [""])[0].strip()
            status = (query.get("status") or ["semua"])[0].strip()
            self._send_json({"ok": True,
                             "hasil": agreement.cari_toko(q, rsm, abm, dm, status),
                             "statistik": agreement.statistik_status(q, rsm, abm, dm)})
            return

        if path == "/api/agreement/filter":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            dim = (query.get("dim") or ["rsm"])[0].strip()
            self._send_json({"ok": True, "dim": dim, "nilai": agreement.daftar_filter(dim)})
            return

        if path == "/api/agreement/riwayat":
            self._send_json({"ok": True, "riwayat": agreement.riwayat(100)})
            return

        if path == "/api/agreement/file":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            rel = (query.get("f") or [""])[0]
            target = (BASE_DIR / rel).resolve()
            root = (BASE_DIR / "data" / "agreement").resolve()
            if root in target.parents and target.is_file():
                self._send_file(target, download=True)
            else:
                self.send_error(404, "Tidak ditemukan")
            return

        if path == "/pembelian-supplier":
            self._send_file(WEB_DIR / "pembelian-supplier.html")
            return

        if path == "/api/supplier/ringkas":
            self._send_json({"ok": True, "data": belanja_banding.ringkas()})
            return

        if path == "/api/supplier/material":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            q = (query.get("q") or [""])[0].strip()
            self._send_json({"ok": True, "hasil": belanja_banding.per_material(q)})
            return

        if path == "/api/supplier/bulan":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            tahun = (query.get("tahun") or [""])[0].strip()
            self._send_json({"ok": True, "hasil": belanja_banding.per_bulan(tahun)})
            return

        if path == "/api/supplier/detail":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            q = (query.get("q") or [""])[0].strip()
            tahun = (query.get("tahun") or [""])[0].strip()
            self._send_json({"ok": True, "hasil": belanja_banding.detail(q, tahun)})
            return

        if path == "/api/supplier/banding":
            self._send_json({"ok": True, "data": belanja_banding.bandingkan(300)})
            return

        if path == "/rangkuman-aset":
            self._send_file(WEB_DIR / "rangkuman-aset.html")
            return

        if path == "/api/aset/ringkasan":
            self._send_json({"ok": True, "data": aset_ringkas.ringkasan()})
            return

        if path == "/api/aset/toko-daftar":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            kategori = (query.get("kategori") or [""])[0].strip()
            q = (query.get("q") or [""])[0].strip()
            self._send_json({"ok": True, "hasil": aset_ringkas.daftar_toko(kategori, q)})
            return

        if path == "/api/aset/gudang":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            wh = (query.get("warehouse") or [""])[0].strip()
            q = (query.get("q") or [""])[0].strip()
            self._send_json({"ok": True, "hasil": aset_ringkas.daftar_gudang(wh, q)})
            return

        if path == "/api/aset/ringkas":
            self._send_json({"ok": True, "ringkas": aset_sebaran.ringkas()})
            return

        if path == "/api/aset/cari":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            q = (query.get("q") or [""])[0].strip()
            self._send_json({"ok": True, "hasil": aset_sebaran.cari(q)})
            return

        if path == "/api/aset/toko":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            kode = (query.get("code") or [""])[0].strip()
            self._send_json(aset_sebaran.detail(kode))
            return

        if path == "/api/aset/rekap":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            dim = (query.get("dim") or ["region"])[0].strip()
            self._send_json({"ok": True, "dim": dim, "rekap": aset_sebaran.rekap(dim)})
            return

        if path == "/kv":
            self._send_file(WEB_DIR / "kv.html")
            return
        if path == "/gudang":
            self._send_file(WEB_DIR / "gudang.html")
            return
        if path == "/quotation":
            self._send_file(WEB_DIR / "quotation.html")
            return
        if path == "/admin":
            self._send_file(WEB_DIR / "admin.html")
            return
        if path == "/api/pengajuan/list":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            self._send_json(_pengajuan_list(ambil("status"), ambil("q")))
            return
        if path == "/api/quotation":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            self._send_json(_quotation_data(ambil("material"), ambil("jenis")))
            return
        if path == "/rekap":
            self._send_file(WEB_DIR / "rekap.html")
            return
        if path == "/api/rekap":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            periode = (query.get("periode") or ["bulan"])[0]
            if periode not in ("hari", "minggu", "bulan"):
                periode = "bulan"
            self._send_json(_rekap_data(periode))
            return
        if path == "/api/quotation/pengajuan":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            try:
                pid = int((query.get("id") or ["0"])[0])
            except ValueError:
                pid = 0
            self._send_json(_quotation_pengajuan(pid))
            return
        if re.fullmatch(r"/api/po/\d+/xlsx", path):
            pid = int(path.split("/")[3])
            detail = _po_detail(pid)
            if not detail.get("ok"):
                self._send_json({"ok": False, "error": "PO tidak ditemukan."}, 404)
                return
            po = detail["po"]
            nama = "PO_" + re.sub(r"[^A-Za-z0-9]+", "-", po.get("nomor") or str(pid)) + ".xlsx"
            out = buat_po.buat(po, BASE_DIR / "laporan" / nama)
            self._send_download(
                nama, out.read_bytes(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            return
        if path.startswith("/api/po/"):
            try:
                pid = int(path.rsplit("/", 1)[1])
            except ValueError:
                pid = 0
            self._send_json(_po_detail(pid))
            return
        if path.startswith("/po/"):
            self._send_file(WEB_DIR / "po.html")
            return
        if path == "/api/gudang":
            self._send_json(_gudang_summary())
            return
        if path == "/api/gudang/stok":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            self._send_json({"baris": _gudang_stok(
                wh=ambil("wh"), kata=ambil("q"), limit=int(ambil("limit") or 300))})
            return
        if path == "/api/gudang/terdekat":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            try:
                butuh = int(ambil("qty") or 1)
            except ValueError:
                butuh = 1
            self._send_json(_gudang_terdekat(ambil("toko"), ambil("barang"), butuh))
            return
        if path == "/api/kv":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            self._send_json(_kv_data(
                seri=ambil("seri"), status=ambil("status"), jenis=ambil("jenis"),
                kategori=ambil("kategori"), region=ambil("region"), kata=ambil("q"),
                limit=int(ambil("limit") or 300)))
            return
        if path == "/budget":
            self._send_file(WEB_DIR / "budget.html")
            return
        if path == "/api/budget":
            self._send_json(_budget_data())
            return
        if path == "/posm":
            self._send_file(WEB_DIR / "posm.html")
            return
        if path == "/posm-check":
            self._send_file(WEB_DIR / "posm-check.html")
            return
        if path == "/posm-standar":
            self._send_file(WEB_DIR / "posm-standar.html")
            return
        if path == "/api/posm/standar":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            tipe = (query.get("tipe") or ["realme_store"])[0].strip()
            produk = (query.get("produk") or [""])[0].strip() or None
            self._send_json(posm_check.standar_aktif(tipe, produk))
            return
        if path == "/api/posm/riwayat-hapus":
            try:
                rid = int(payload.get("id"))
            except (TypeError, ValueError):
                self._send_json({"ok": False, "error": "id tidak valid"}, 400)
                return
            self._send_json(posm_check.hapus_riwayat(rid))
            return

        if path == "/api/posm/riwayat":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            store = (query.get("store") or [""])[0].strip()
            try:
                limit = int((query.get("limit") or ["20"])[0])
            except ValueError:
                limit = 20
            self._send_json({"ok": True, "riwayat": posm_check.riwayat(store, limit)})
            return

        if path == "/api/toko/cari":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            q = (query.get("q") or [""])[0].strip()
            hasil = []
            if q:
                conn = sqlite3.connect(ASISTEN.db_path)
                conn.row_factory = sqlite3.Row
                try:
                    for r in conn.execute("""SELECT store_code, store_name, city, province
                                             FROM toko
                                             WHERE store_code LIKE ? OR store_name LIKE ?
                                             ORDER BY store_name LIMIT 10""",
                                          (f"%{q.upper()}%", f"%{q}%")).fetchall():
                        hasil.append(dict(r))
                except sqlite3.Error:
                    pass
                finally:
                    conn.close()
            self._send_json({"ok": True, "hasil": hasil})
            return

        if path == "/api/posm/gambar":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            produk = (query.get("produk") or ["C01"])[0].strip().upper()
            tipe = (query.get("tipe") or ["realme_store"])[0].strip()
            self._send_json({"ok": True, "gambar": posm_check.gambar_untuk(produk, tipe), "hlm": posm_check.hlm_untuk(produk, tipe)})
            return
        if path == "/api/posm/hlm":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            produk = (query.get("produk") or ["C01"])[0].strip().upper()
            self._send_json({"ok": True, "hlm": posm_check.hlm_produk(produk)})
            return
        if path == "/api/posm/daftar":
            self._send_json(posm_check.daftar())
            return
        if path == "/api/posm":
            self._send_json(_posm_data())
            return
        if path == "/brandstore":
            self._send_file(WEB_DIR / "brandstore.html")
            return
        if path == "/api/brandstore/daftar":
            self._send_json({"toko": brandstore.daftar_toko()})
            return
        if path == "/api/brandstore/cari":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            q = (query.get("q") or [""])[0].strip()
            self._send_json({"hasil": brandstore.cari(q) if q else []})
            return
        if path == "/api/brandstore/toko":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            kode = (query.get("code") or [""])[0].strip().upper()
            bulan = (query.get("bulan") or ["2026-11"])[0].strip() or "2026-11"
            try:
                rentang = int((query.get("rentang") or ["1"])[0])
            except ValueError:
                rentang = 1
            rentang = max(1, min(12, rentang))
            self._send_json(brandstore.ringkasan(kode, bulan, rentang))
            return
        if path == "/api/audit/list":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            try:
                limit = int(ambil("limit") or 60)
            except ValueError:
                limit = 60
            self._send_json(_audit_list(ambil("store"), min(limit, 200)))
            return
        if path == "/galeri":
            self._send_file(WEB_DIR / "galeri.html")
            return
        if path.startswith("/foto/"):
            rel = path[len("/foto/"):]
            dasar = (BASE_DIR / "data" / "foto").resolve()
            target = (dasar / rel).resolve()
            if not str(target).startswith(str(dasar)) or not target.is_file():
                self.send_error(404, "Foto tidak ditemukan")
                return
            self._send_file(target)
            return
        if path.startswith("/posm-gambar/"):
            rel = path[len("/posm-gambar/"):]
            for dasar in ((BASE_DIR / "data" / "posm").resolve(),
                          (BASE_DIR / "data" / "posm" / "standar").resolve()):
                target = (dasar / rel).resolve()
                if str(target).startswith(str(dasar)) and target.is_file():
                    self._send_file(target)
                    return
            self.send_error(404, "Gambar tidak ditemukan")
            return
        if path.startswith("/foto-lama/"):
            nama = Path(path[len("/foto-lama/"):]).name
            target = (BASE_DIR / "foto-uji" / "uploads" / nama).resolve()
            if not target.is_file():
                self.send_error(404, "Foto tidak ditemukan")
                return
            self._send_file(target)
            return
        if path == "/dampak":
            self._send_file(WEB_DIR / "dampak.html")
            return
        if path == "/api/dampak":
            self._send_json(dampak.daftar())
            return
        if path == "/evaluasi":
            self._send_file(WEB_DIR / "evaluasi.html")
            return
        if path == "/kesiapan":
            self._send_file(WEB_DIR / "kesiapan.html")
            return
        if path == "/api/kesiapan":
            self._send_json(kesiapan.daftar())
            return
        if path == "/api/evaluasi":
            self._send_json(evaluasi_ai.ringkasan())
            return
        if path == "/api/evaluasi/progress":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            jid = (query.get("id") or [""])[0].strip()
            self._send_json(evaluasi_ai.progres(jid))
            return
        if path == "/launch":
            self._send_file(WEB_DIR / "launch.html")
            return
        if path == "/api/launch/meta":
            self._send_json(_launch_meta())
            return
        if path == "/api/launch/hitung":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            try:
                bulan_n = int(ambil("bulan") or 3)
                min_nilai = float(ambil("min") or 0)
                batas = int(ambil("batas") or 0)
            except ValueError:
                bulan_n, min_nilai, batas = 3, 0.0, 0
            self._send_json(_launch_hitung(
                seri=ambil("seri"), spu=query.get("spu") or [],
                bulan_n=max(1, min(bulan_n, 12)), min_nilai=min_nilai,
                promotor_saja=ambil("promotor") == "1", batas=batas,
                jenis=ambil("jenis") or "semua"))
            return
        if path == "/api/launch/export":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            try:
                bulan_n = int(ambil("bulan") or 3)
                min_nilai = float(ambil("min") or 0)
                batas = int(ambil("batas") or 0)
            except ValueError:
                bulan_n, min_nilai, batas = 3, 0.0, 0
            try:
                isi = _launch_export(
                    seri=ambil("seri"), spu=query.get("spu") or [],
                    bulan_n=max(1, min(bulan_n, 12)), min_nilai=min_nilai,
                    promotor_saja=ambil("promotor") == "1", batas=batas,
                    jenis=ambil("jenis") or "semua")
            except ValueError as exc:
                self._send_json({"ok": False, "error": str(exc)}, 400)
                return
            nama = f"target_toko_{datetime.now():%Y%m%d_%H%M}.xlsx"
            self.send_response(200)
            self.send_header("Content-Type",
                             "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            self.send_header("Content-Disposition", f'attachment; filename="{nama}"')
            self.send_header("Content-Length", str(len(isi)))
            self.end_headers()
            self.wfile.write(isi)
            return
        if path == "/api/rute":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0].strip()
            self._send_json(_rute_jalan(ambil("dari"), ambil("ke")))
            return
        if path == "/api/peta":
            self._send_json({"titik": _peta_data()})
            return
        if path == "/api/laporan/ppt":
            try:
                data_laporan = buat_laporan.ambil_data()
                nama = f"laporan_aset_{datetime.now():%Y%m%d_%H%M}.pptx"
                out = buat_laporan.buat(data_laporan, BASE_DIR / "laporan" / nama)
                self._send_download(
                    nama, out.read_bytes(),
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation")
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": f"Gagal membuat laporan: {exc}"}, 500)
            return
        if path == "/api/cari_toko":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            kata = (query.get("q") or [""])[0].strip()
            self._send_json({"hasil": self._cari_toko(kata)})
            return
        if path == "/api/toko":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            kode = (query.get("code") or [""])[0].strip().upper()
            profil = _profile_toko(kode)
            if not profil:
                self._send_json({"ok": False, "error": "Toko tidak ditemukan."}, 404)
                return
            self._send_json({"ok": True, "toko": profil})
            return
        if path == "/api/dashboard":
            query = self.path.split("?", 1)[1] if "?" in self.path else ""
            params = parse_qs(query)
            periode = (params.get("periode") or [""])[0] or None
            try:
                self._send_json(dashboard.build(ASISTEN.db_path, periode))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"error": str(exc)}, 500)
            return
        if path == "/api/meta":
            self._send_json(ASISTEN.meta())
            return
        if path == "/api/health":
            self._send_json({"ok": True, "mode": ASISTEN.mode})
            return
        if path == "/api/me":
            user = self._user() or {}
            self._send_json({"ok": bool(user), "username": user.get("username"),
                             "nama": user.get("nama"), "role": user.get("role")})
            return
        if path == "/api/tipe":
            self._send_json({"tipe": vision.tipe_list(vision.load_standar())})
            return
        if path == "/api/estimasi":
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            jenis = (query.get("jenis") or ["investment"])[0]
            kategori = (query.get("kategori") or [""])[0]
            try:
                qty = float((query.get("qty") or ["1"])[0])
            except ValueError:
                qty = 1.0
            nilai, dasar = _estimasi(jenis, kategori, qty)
            self._send_json({"estimasi": nilai, "dasar": dasar})
            return
        target = (WEB_DIR / path.lstrip("/")).resolve()
        if WEB_DIR in target.parents and target.is_file():
            self._send_file(target)
            return
        self._send_file(WEB_DIR / "index.html")

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?", 1)[0]

        # upload biner langsung (tanpa base64) untuk file besar
        if path == "/api/launch/upload" and "application/octet-stream" in (
                self.headers.get("Content-Type") or ""):
            if self._guard(path):
                return
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0]
            self._simpan_launch(ambil("jenis").lower(),
                                ambil("name") or "launch.xlsx",
                                self._read_raw())
            return

        if path == "/api/posm/unggah-planogram" and "application/octet-stream" in (
                self.headers.get("Content-Type") or ""):
            if self._guard(path):
                return
            query = parse_qs(self.path.split("?", 1)[1]) if "?" in self.path else {}
            ambil = lambda k: (query.get(k) or [""])[0]
            produk = (ambil("produk") or "C01").strip().upper()
            tipe = (ambil("tipe") or "").strip()
            nama = ambil("name") or "planogram.pptx"
            data = self._read_raw()
            folder = BASE_DIR / "data" / "posm" / "sumber"
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / re.sub(r"[^A-Za-z0-9_.-]+", "_", nama)
            target.write_bytes(data)
            try:
                hasil = posm_check.unggah_planogram(target, produk, tipe)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": f"Gagal mengekstrak: {exc}"}, 400)
                return
            self._send_json(hasil)
            return


        payload = self._read_json()

        if path == "/api/login":
            username = str(payload.get("username") or "").strip().lower()
            given = str(payload.get("password") or "")
            user = _cek_login(username, given) if username else None
            if not user and not username and ASISTEN.access_password:
                if hmac.compare_digest(given, ASISTEN.access_password):
                    user = {"username": "admin", "nama": "Administrator", "role": "admin"}
            if not user:
                self._send_json({"ok": False, "error": "Username atau kata sandi salah."}, 401)
                return
            token = _buat_sesi(user)
            body = json.dumps({"ok": True, "role": user["role"], "nama": user["nama"]}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header(
                "Set-Cookie",
                f"{AUTH_COOKIE}={token}; Path=/; Max-Age=604800; HttpOnly; SameSite=Lax")
            self.end_headers()
            self.wfile.write(body)
            return

        if path == "/api/logout":
            token = self._token()
            if token:
                conn = sqlite3.connect(ASISTEN.db_path)
                conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
                conn.commit()
                conn.close()
            body = json.dumps({"ok": True}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Set-Cookie", f"{AUTH_COOKIE}=; Path=/; Max-Age=0; HttpOnly")
            self.end_headers()
            self.wfile.write(body)
            return

        if self._guard(path):
            return

        if path == "/api/dampak/simpan":
            self._send_json(dampak.simpan(payload.get("baris") or []))
            return
        if path == "/api/dampak/otomatis":
            self._send_json(dampak.otomatis())
            return
        if path == "/api/evaluasi/jalankan":
            try:
                batas = int(payload.get("batas") or 6)
            except (TypeError, ValueError):
                batas = 6
            self._send_json(evaluasi_ai.mulai(ASISTEN, batas, hanya=payload.get("kasus")))
            return
        if path == "/api/evaluasi/reset":
            self._send_json(evaluasi_ai.reset())
            return
        if path == "/api/kesiapan/simpan":
            self._send_json(kesiapan.simpan(payload))
            return
        if path == "/api/launch/upload":
            mentah = str(payload.get("data") or "")
            if "," in mentah[:80]:
                mentah = mentah.split(",", 1)[1]
            try:
                isi = base64.b64decode(mentah)
            except Exception:
                isi = b""
            self._simpan_launch(str(payload.get("jenis") or "").lower(),
                                str(payload.get("name") or "launch.xlsx"), isi)
            return
        if path == "/api/budget/upload":
            jenis = str(payload.get("jenis") or "").lower()
            if jenis not in ("po", "invoice"):
                self._send_json({"ok": False, "error": "Jenis harus po atau invoice."}, 400)
                return
            mentah = str(payload.get("data") or "")
            if "," in mentah[:80]:
                mentah = mentah.split(",", 1)[1]
            try:
                isi = base64.b64decode(mentah)
                folder = BASE_DIR / "data" / "upload"
                folder.mkdir(parents=True, exist_ok=True)
                nama = re.sub(r"[^A-Za-z0-9._-]+", "_",
                              str(payload.get("name") or f"{jenis}.xlsx"))[:70]
                (folder / f"{datetime.now():%Y%m%d_%H%M%S}_{nama}").write_bytes(isi)
                hasil = import_budget.impor_bytes(jenis, isi, ASISTEN.db_path)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": f"Gagal memproses: {exc}"}, 400)
                return
            self._send_json({"ok": True, "jenis": jenis, "hasil": hasil})
            return

        if path == "/api/posm/upload":
            nama = str(payload.get("name") or "posm.xlsx")[:80]
            mentah = str(payload.get("data") or "")
            if "," in mentah[:80]:
                mentah = mentah.split(",", 1)[1]
            try:
                isi = base64.b64decode(mentah)
                folder = BASE_DIR / "data" / "upload"
                folder.mkdir(parents=True, exist_ok=True)
                aman = re.sub(r"[^A-Za-z0-9._-]+", "_", nama)[:70] or "posm.xlsx"
                (folder / f"{datetime.now():%Y%m%d_%H%M%S}_{aman}").write_bytes(isi)
                hasil = import_posm.impor_bytes(isi, ASISTEN.db_path)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": f"Gagal memproses file: {exc}"}, 400)
                return
            self._send_json({"ok": True, "ringkasan": hasil})
            return

        if path == "/api/pengajuan":
            self._handle_pengajuan(payload)
            return

        if path == "/api/analisis_pengajuan":
            self._send_json(_analisis_pengajuan(payload))
            return

        if path == "/api/pengajuan/aksi":
            self._send_json(_pengajuan_aksi(payload))
            return

        if path == "/api/quotation/upload":
            self._send_json(_upload_quotation(payload))
            return

        if path == "/api/quotation/ulang":
            self._send_json(_reparse_quotation(payload))
            return

        if path == "/api/quotation/ubah":
            self._send_json(_ubah_quotation(payload))
            return

        if path == "/api/quotation/hapus":
            self._send_json(_hapus_quotation(payload))
            return

        if path == "/api/quotation/pilih":
            self._send_json(_pilih_quotation(payload))
            return

        if path == "/api/quotation":
            self._send_json(_simpan_quotation(payload))
            return

        if path == "/api/gudang/suplai":
            self._send_json(_gudang_suplai(payload))
            return

        if path == "/api/chat":
            question = str(payload.get("message") or "").strip()
            history = payload.get("history") or []
            if not isinstance(history, list):
                history = []
            try:
                lang = str(payload.get("lang") or "id").lower()
                if lang not in ("id", "en", "zh"):
                    lang = "id"
                result = ASISTEN.ask(question, history, lang=lang)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"answer": f"Terjadi kesalahan internal: {exc}",
                                 "sql": None, "columns": [], "rows": [],
                                 "truncated": False, "mode": ASISTEN.mode}, 500)
                return
            self._send_json(result)
            return

        if path == "/api/config":
            try:
                ASISTEN.save_config(
                    api_key=payload.get("api_key"),
                    provider=payload.get("provider"),
                    model=payload.get("model"),
                    base_url=payload.get("base_url"),
                )
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(exc)}, 400)
                return
            self._send_json({"ok": True, "meta": ASISTEN.meta()})
            return

        if path == "/api/reload":
            ASISTEN.reload()
            self._send_json({"ok": True, "meta": ASISTEN.meta()})
            return

        if path == "/api/test":
            self._send_json(ASISTEN.test_connection())
            return

        if path == "/api/agreement/hapus":
            try:
                hasil = agreement.hapus_riwayat(payload.get("ids") or [],
                                                 bool(payload.get("semua")))
                self._send_json(hasil)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        if path == "/api/agreement/generate":
            stores = payload.get("stores") or []
            if not isinstance(stores, list) or not stores:
                self._send_json({"ok": False, "error": "Pilih minimal satu toko."}, 400)
                return
            try:
                hasil = agreement.generate([str(x) for x in stores],
                                           str(payload.get("tanggal") or ""))
                self._send_json(hasil)
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": str(exc)}, 400)
            return

        if path == "/api/posm/analisis":
            kode = str(payload.get("store_code") or "").strip().upper()
            tipe = str(payload.get("tipe") or "realme_store").strip()
            images = payload.get("images") or []
            blobs = []
            for data in images[:8]:
                try:
                    blobs.append(vision.decode_data_url(str(data)))
                except Exception:  # noqa: BLE001
                    continue
            if not blobs:
                self._send_json({"ok": False, "error": "Tidak ada foto yang bisa dibaca."}, 400)
                return
            try:
                hasil = posm_check.analisis(ASISTEN, blobs, tipe, str(payload.get("lang") or "id"))
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": f"Analisis gagal: {exc}"}, 400)
                return

            safe = re.sub(r"[^A-Za-z0-9_-]+", "_", kode or "AREA")
            foto = []
            for i, blob in enumerate(blobs):
                folder = BASE_DIR / "data" / "foto" / "posm" / safe
                folder.mkdir(parents=True, exist_ok=True)
                nama = f"{datetime.now():%Y%m%d_%H%M%S}_{i}.jpg"
                (folder / nama).write_bytes(blob)
                foto.append(f"posm/{safe}/{nama}")

            items = [{"nama": x["nama"], "status": x["status"], "rekomendasi": x["rekomendasi"],
                      "bukti": x["bukti"]} for x in hasil["items"]]
            try:
                posm_check.simpan_hasil({
                    "store_code": kode or "AREA", "tipe": tipe,
                    "pemeriksa": payload.get("pemeriksa") or "Area",
                    "tanggal": payload.get("tanggal"), "catatan": hasil.get("ringkasan", ""),
                    "skor": hasil.get("skor"), "items": items,
                }, foto)
            except Exception:
                pass
            hasil["foto"] = foto
            self._send_json(hasil)
            return

        if path == "/api/posm/hlm-simpan":
            self._send_json(posm_check.simpan_tipe_hlm(
                str(payload.get("produk") or "C01"), payload.get("items") or []))
            return

        if path == "/api/posm/koreksi":
            foto = payload.pop("foto_data", "")
            self._send_json(posm_check.simpan_koreksi(payload, str(foto)))
            return

        if path == "/api/posm/standar-simpan":
            data = dict(payload)
            gambar = data.pop("gambar_data", [])
            if isinstance(gambar, str):
                gambar = [gambar] if gambar else []
            hasil = posm_check.simpan_standar(data)
            if hasil.get("ok"):
                posm_check.simpan_ref(hasil["produk"], str(data.get("tipe") or ""), gambar)
            self._send_json(hasil)
            return

        if path == "/api/posm/standar-hapus":
            self._send_json(posm_check.hapus_standar(
                str(payload.get("produk") or ""), str(payload.get("tipe") or "")))
            return

        if path == "/api/posm/standar-aktif":
            self._send_json(posm_check.set_aktif_standar(
                str(payload.get("produk") or ""), str(payload.get("tipe") or ""),
                bool(payload.get("aktif", True))))
            return

        if path == "/api/brandstore/cek-ai":
            kode = str(payload.get("store_code") or "").strip().upper()
            images = payload.get("images") or []
            blobs = []
            for data in images[:8]:
                try:
                    blobs.append(vision.decode_data_url(str(data)))
                except Exception:  # noqa: BLE001
                    continue
            if not blobs:
                self._send_json({"ok": False, "error": "Tidak ada foto yang bisa dibaca."}, 400)
                return
            if not ASISTEN.api_key:
                self._send_json({"ok": False, "error": "API key AI belum diisi."}, 400)
                return
            try:
                hasil = brand_check.analisis(ASISTEN, blobs, {"code": kode})
            except Exception as exc:  # noqa: BLE001
                self._send_json({"ok": False, "error": f"Analisis gagal: {exc}"}, 400)
                return

            safe = re.sub(r"[^A-Za-z0-9_-]+", "_", kode)
            foto = []
            for i, blob in enumerate(blobs):
                folder = BASE_DIR / "data" / "foto" / "brandstore" / safe
                folder.mkdir(parents=True, exist_ok=True)
                nama = f"{datetime.now():%Y%m%d_%H%M%S}_{i}.jpg"
                (folder / nama).write_bytes(blob)
                foto.append(f"brandstore/{safe}/{nama}")

            items = [{"nama": x["nama"], "kategori": x["kategori"], "status": x["status"],
                      "bukti": x.get("bukti", "")} for x in hasil["items"]]
            if payload.get("simpan") is False:
                hasil["ok"] = True
                hasil["foto"] = []
                self._send_json(hasil)
                return
            brandstore.simpan_cek({
                "store_code": kode, "pemeriksa": payload.get("pemeriksa") or "AI",
                "tanggal": payload.get("tanggal"), "catatan": payload.get("catatan") or hasil.get("ringkasan", ""),
                "items": items,
            }, foto)
            for x in hasil["items"]:
                if not x.get("wajib"):
                    brandstore.tambah_aset(kode, x["nama"], x.get("kategori", "Lainnya"), x.get("bukti", ""))
            try:
                brandstore.sinkron_ke_asisten()
            except Exception:
                pass
            try:
                _catat_audit(kode, "realme_store", float(hasil.get("skor") or 0),
                             hasil.get("items") or [], hasil.get("ringkasan") or "", foto)
            except Exception:
                pass
            hasil["ok"] = True
            hasil["foto"] = foto
            self._send_json(hasil)
            return

        if path == "/api/brandstore/check":
            kode = re.sub(r"[^A-Za-z0-9_-]+", "_", str(payload.get("store_code") or "").upper())
            foto = []
            for i, data in enumerate((payload.get("images") or [])[:8]):
                try:
                    blob = vision.decode_data_url(str(data))
                except Exception:  # noqa: BLE001
                    continue
                folder = BASE_DIR / "data" / "foto" / "brandstore" / kode
                folder.mkdir(parents=True, exist_ok=True)
                ext = "png" if "image/png" in str(data)[:40] else "jpg"
                nama = f"{datetime.now():%Y%m%d_%H%M%S}_{i}.{ext}"
                (folder / nama).write_bytes(blob)
                foto.append(f"brandstore/{kode}/{nama}")
            hasil = brandstore.simpan_cek(payload, foto)
            try:
                _catat_audit(kode, str(payload.get("tipe") or "realme_store"),
                             float(hasil.get("skor") or 0), payload.get("items") or [],
                             payload.get("catatan") or "", foto)
            except Exception:
                pass
            self._send_json(hasil)
            return

        if path == "/api/brandstore/update":
            self._send_json(brandstore.simpan_update(payload, str(payload.get("oleh") or "web")))
            return

        if path == "/api/brandstore/muat":
            self._send_json(brandstore.muat(verbose=False))
            return

        if path == "/api/audit":
            self._handle_audit(payload)
            return

        self._send_json({"error": "Endpoint tidak dikenal"}, 404)


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main() -> None:
    parser = argparse.ArgumentParser(description="Asisten Data - server lokal")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    _ensure_auth_tables()
    try:
        brandstore.sinkron_ke_asisten()
    except Exception:
        pass

    httpd = Server((args.host, args.port), Handler)
    url = f"http://{args.host}:{args.port}"
    mode = "DeepSeek/AI" if ASISTEN.api_key else "offline (tanpa API key)"
    print("=" * 58)
    print("  ASISTEN DATA")
    print(f"  URL   : {url}")
    print(f"  DB    : {ASISTEN.db_path}")
    print(f"  Mode  : {mode}")
    print("  Stop  : Ctrl+C")
    print("=" * 58)

    if not args.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nServer dihentikan.")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
