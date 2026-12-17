"""Dashboard Brand Store: ETL 3 file Excel + analisis per toko.

Sumber:
  - 1-4 November 2026 - SA & DSA PRODUCTIVITY.xlsx
  - Sales Out realme Store july-Nov.xlsx
  - BRAND STORE ASSET DAN ISTILAH.xlsx
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path
from statistics import median
from typing import Any

import openpyxl

BASE = Path(__file__).resolve().parent
DB = BASE / "data" / "brandstore.db"
SUMBER = BASE / "data" / "brandstore_sumber.json"

DEFAULT_SUMBER = {
    "produktivitas": r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\1-4 November 2026 - SA & DSA PRODUCTIVITY.xlsx",
    "penjualan": r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\Sales Out realme Store july-Nov.xlsx",
    "aset": r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\BRAND STORE ASSET DAN ISTILAH.xlsx",
}

BULAN = {"Januari": 1, "Februari": 2, "Maret": 3, "April": 4, "Mei": 5, "Juni": 6,
         "Juli": 7, "Agustus": 8, "September": 9, "Oktober": 10, "November": 11,
         "Desember": 12, "July": 7, "August": 8, "October": 10}


def conn() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


def init(c: sqlite3.Connection) -> None:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS bs_store (
        code TEXT PRIMARY KEY, nama TEXT, kota TEXT, provinsi TEXT,
        region TEXT, rsm TEXT, arm TEXT, aktif INTEGER DEFAULT 1,
        alias TEXT DEFAULT '', lat REAL, lon REAL
    );
    CREATE TABLE IF NOT EXISTS bs_alias (
        store_code TEXT, alias TEXT, sumber TEXT,
        PRIMARY KEY (store_code, alias)
    );
    CREATE TABLE IF NOT EXISTS bs_penjualan (
        store_code TEXT, bulan TEXT, qty INTEGER, omzet REAL,
        PRIMARY KEY (store_code, bulan)
    );
    CREATE TABLE IF NOT EXISTS bs_spu (
        store_code TEXT, bulan TEXT, spu TEXT, qty INTEGER,
        PRIMARY KEY (store_code, bulan, spu)
    );
    CREATE TABLE IF NOT EXISTS bs_sa (
        store_code TEXT, tipe TEXT, kode TEXT, nama TEXT,
        so_unit REAL, kategori TEXT, region TEXT, rsm TEXT, arm TEXT,
        PRIMARY KEY (store_code, kode)
    );
    CREATE TABLE IF NOT EXISTS bs_aset (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_code TEXT, jenis TEXT, item TEXT, media TEXT,
        panjang REAL, tinggi REAL, qty REAL, visual TEXT, catatan TEXT
    );
    CREATE TABLE IF NOT EXISTS bs_cek (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_code TEXT, tanggal TEXT, pemeriksa TEXT,
        skor REAL, terpenuhi INTEGER, total INTEGER,
        item_json TEXT, foto_json TEXT, catatan TEXT,
        dibuat TEXT
    );
    CREATE TABLE IF NOT EXISTS bs_harian (
        store_code TEXT, tanggal TEXT, qty INTEGER, omzet REAL,
        PRIMARY KEY (store_code, tanggal)
    );
    CREATE TABLE IF NOT EXISTS bs_personel_bulan (
        store_code TEXT, nama TEXT, bulan TEXT, qty INTEGER,
        PRIMARY KEY (store_code, nama, bulan)
    );
    CREATE TABLE IF NOT EXISTS bs_personel_jual (
        store_code TEXT, nama TEXT, qty INTEGER,
        PRIMARY KEY (store_code, nama)
    );
    CREATE TABLE IF NOT EXISTS bs_update (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_code TEXT, bulan TEXT, qty INTEGER, omzet REAL,
        catatan TEXT, oleh TEXT, dibuat TEXT,
        UNIQUE (store_code, bulan)
    );
    CREATE INDEX IF NOT EXISTS idx_bs_spu ON bs_spu(store_code, bulan);
    """)
    kolom = [r[1] for r in c.execute("PRAGMA table_info(bs_store)")]
    if "lat" not in kolom:
        c.execute("ALTER TABLE bs_store ADD COLUMN lat REAL")
    if "lon" not in kolom:
        c.execute("ALTER TABLE bs_store ADD COLUMN lon REAL")


def _norm(s: Any) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip()).upper()


def _num(v: Any) -> float:
    if v in (None, ""):
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).replace(".", "").replace(",", "."))
    except ValueError:
        return 0.0


def _kode_bersih(v: Any) -> str:
    return re.sub(r"[^A-Z0-9]", "", str(v or "").upper())


def _baca_header(ws, baris: int = 1) -> dict[str, int]:
    head = next(ws.iter_rows(min_row=baris, max_row=baris, values_only=True))
    return {_norm(h): i for i, h in enumerate(head) if h not in (None, "")}


# ---------------- ETL ----------------
def muat(sumber: dict[str, str] | None = None, verbose: bool = True) -> dict[str, Any]:
    sumber = sumber or json.loads(SUMBER.read_text(encoding="utf-8")) if SUMBER.exists() else DEFAULT_SUMBER
    c = conn()
    init(c)
    for t in ("bs_store", "bs_alias", "bs_penjualan", "bs_spu", "bs_sa", "bs_aset", "bs_harian", "bs_personel_jual", "bs_personel_bulan"):
        c.execute(f"DELETE FROM {t}")
    c.commit()

    # 1. master toko + alias
    wb = openpyxl.load_workbook(sumber["aset"], read_only=True, data_only=True)
    ws = wb["KAMUS ISTILAH"]
    head = _baca_header(ws, 1)
    kol = lambda row, nama: row[head[nama]] if nama in head and head[nama] < len(row) else None
    toko: dict[str, dict] = {}
    alias_rows = []
    for row in ws.iter_rows(min_row=2, values_only=True):
        kode = _kode_bersih(kol(row, "STORE CODE"))
        if not kode:
            continue
        nama = str(kol(row, "STORE NAME") or "").strip()
        toko[kode] = {"nama": nama}
        awal = [kol(row, f"PANGGILAN AWAL {i}") for i in (1, 2, 3)]
        istilah = [kol(row, f"ISTILAH {i}") for i in (1, 2)]
        contoh = kol(row, "CONTOH PEMAKAIAN / PEMANGGILAN NAMA")
        for a in awal + istilah + [contoh]:
            a = _norm(a)
            if a and a not in ("RS", "REALME STORE", "BRAND STORE"):
                alias_rows.append((kode, a, "kamus"))
    wb.close()

    # 2. penjualan per bulan
    wb = openpyxl.load_workbook(sumber["penjualan"], read_only=True, data_only=True)
    for sh in wb.sheetnames:
        if sh not in BULAN and sh.lower() not in ("july", "august", "september", "october", "november"):
            continue
        bulan = f"{2026}-{BULAN.get(sh, 1):02d}"
        ws = wb[sh]
        head = _baca_header(ws, 1)
        i_kode = head.get("STORE CODE")
        i_harga = head.get("RETAIL PRICE")
        i_spu = head.get("SPU")
        i_prov = head.get("STORE PROVINCE")
        i_kota = head.get("STORE CITY")
        i_waktu = head.get("SALE TIME")
        if i_kode is None:
            continue
        agg: dict[str, list] = {}
        spu: dict[tuple[str, str], int] = {}
        harian: dict[tuple[str, str], list] = {}
        personel_bulan: dict[tuple[str, str], int] = {}
        i_personel = head.get("PERSONNEL NAME")
        for row in ws.iter_rows(min_row=2, values_only=True):
            if i_kode >= len(row):
                continue
            kode = _kode_bersih(row[i_kode])
            if kode not in toko:
                continue
            if i_prov is not None and i_prov < len(row) and row[i_prov]:
                toko[kode].setdefault("provinsi", str(row[i_prov]).strip())
            if i_kota is not None and i_kota < len(row) and row[i_kota]:
                toko[kode].setdefault("kota", str(row[i_kota]).strip())
            harga = _num(row[i_harga]) if i_harga is not None and i_harga < len(row) else 0.0
            a = agg.setdefault(kode, [0, 0.0])
            a[0] += 1
            a[1] += harga
            if i_waktu is not None and i_waktu < len(row) and row[i_waktu]:
                tgl = str(row[i_waktu])[:10]
                h = harian.setdefault((kode, tgl), [0, 0.0])
                h[0] += 1
                h[1] += harga
            if i_personel is not None and i_personel < len(row) and row[i_personel]:
                kunci_p = (kode, str(row[i_personel]).strip())
                personel_bulan[kunci_p] = personel_bulan.get(kunci_p, 0) + 1
            nama_spu = str(row[i_spu]).strip() if i_spu is not None and i_spu < len(row) and row[i_spu] else "Lainnya"
            spu[(kode, nama_spu)] = spu.get((kode, nama_spu), 0) + 1
        for (kode, nama_p), qty_p in personel_bulan.items():
            c.execute("INSERT OR REPLACE INTO bs_personel_bulan VALUES (?,?,?,?)",
                      (kode, nama_p, bulan, qty_p))
        for (kode, tgl), (qty, omzet) in harian.items():
            c.execute("INSERT OR REPLACE INTO bs_harian VALUES (?,?,?,?)", (kode, tgl, qty, omzet))
        for kode, (qty, omzet) in agg.items():
            c.execute("INSERT OR REPLACE INTO bs_penjualan VALUES (?,?,?,?)", (kode, bulan, qty, omzet))
        for (kode, nama_spu), qty in spu.items():
            c.execute("INSERT OR REPLACE INTO bs_spu VALUES (?,?,?,?)", (kode, bulan, nama_spu, qty))
        if verbose:
            print(f"  penjualan {sh}: {len(agg)} toko, {sum(v[0] for v in agg.values())} unit")
    wb.close()

    # 3. SA / DSA
    wb = openpyxl.load_workbook(sumber["produktivitas"], read_only=True, data_only=True)
    for sh, tipe in (("SA REGULAR", "SA"), ("DSA_ACCOUNT", "DSA")):
        ws = wb[sh]
        head = _baca_header(ws, 2)
        def g(row, nama):
            i = head.get(nama)
            return row[i] if i is not None and i < len(row) else None
        for row in ws.iter_rows(min_row=3, values_only=True):
            kode = _kode_bersih(g(row, "STORE CODE"))
            if kode not in toko:
                continue
            so = _num(g(row, "TOTAL SO UNIT") if tipe == "SA" else g(row, "SO"))
            c.execute("INSERT OR REPLACE INTO bs_sa VALUES (?,?,?,?,?,?,?,?,?)",
                      (kode, tipe, str(g(row, "PERSONEL CODE") or ""),
                       str(g(row, "SALES ADVISOR NAME") or ""), so,
                       str(g(row, "CATEGORY") or ""), str(g(row, "REGIONAL") or g(row, "AREA") or ""),
                       str(g(row, "RRM") or ""), str(g(row, "ARM") or "")))
            if kode in toko:
                toko[kode].setdefault("region", str(g(row, "REGIONAL") or g(row, "AREA") or ""))
                toko[kode].setdefault("arm", str(g(row, "ARM") or ""))
                toko[kode].setdefault("rsm", str(g(row, "RRM") or ""))
    # 3b. penjualan per personel (RAW SO SA MTD) untuk produktivitas SA
    wb2 = openpyxl.load_workbook(sumber["produktivitas"], read_only=True, data_only=True)
    ws = wb2["RAW SO SA MTD"]
    head = _baca_header(ws, 1)
    ip = head.get("PERSONNEL NAME")
    ik = head.get("STORE CODE")
    iw = head.get("SALE TIME")
    per: dict[tuple[str, str], int] = {}
    if ip is not None and ik is not None:
        for row in ws.iter_rows(min_row=2, values_only=True):
            if max(ip, ik) >= len(row):
                continue
            kode = _kode_bersih(row[ik])
            if kode not in toko:
                continue
            tgl = str(row[iw])[:10] if iw is not None and iw < len(row) and row[iw] else ""
            if tgl and not tgl.startswith("2026-11"):
                continue
            nama = str(row[ip] or "").strip()
            if not nama:
                continue
            per[(kode, nama)] = per.get((kode, nama), 0) + 1
    for (kode, nama), qty in per.items():
        c.execute("INSERT OR REPLACE INTO bs_personel_jual VALUES (?,?,?)", (kode, nama, qty))
    wb2.close()
    wb = openpyxl.load_workbook(sumber["aset"], read_only=True, data_only=True)
    nama_ke_kode = {_norm(v["nama"]): k for k, v in toko.items()}

    def header_aset(ws):
        for i, row in enumerate(ws.iter_rows(min_row=1, max_row=8, values_only=True), 1):
            kolom = [_norm(x) for x in row]
            if any(k in kolom for k in ("STORE CODE", "STORE NAME", "STORE  NAME")):
                return i, {v: j for j, v in enumerate(kolom) if v}
        return 1, {}

    for sh, jenis in (("DEMO TABLE", "Meja Demo"), ("ILB-LIGHTBOX", "Lightbox"),
                      ("ILB LIGHTBOX IOT", "Lightbox IOT"), ("LED POSTER", "LED Poster")):
        ws = wb[sh]
        baris_head, head = header_aset(ws)

        def g(row, *nama):
            for n in nama:
                i = head.get(_norm(n))
                if i is not None and i < len(row):
                    return row[i]
            return None

        for row in ws.iter_rows(min_row=baris_head + 1, values_only=True):
            kode = _kode_bersih(g(row, "STORE CODE"))
            if not kode:
                kode = nama_ke_kode.get(_norm(g(row, "STORE NAME")), "")
            if kode not in toko:
                continue
            c.execute("""INSERT INTO bs_aset (store_code, jenis, item, media, panjang, tinggi, qty, visual, catatan)
                         VALUES (?,?,?,?,?,?,?,?,?)""",
                      (kode, jenis, str(g(row, "ITEM") or jenis),
                       str(g(row, "JENIS/MEDIA") or ""),
                       _num(g(row, "LEBAR/PANJANG", "LEBAR/PANJANG (M)", "LEBAR/ PANJANG (CM)")),
                       _num(g(row, "TINGGI", "TINGGI (CM)")), _num(g(row, "QTY") or 1),
                       str(g(row, "VISUAL SERI", "VISUAL") or ""),
                       str(g(row, "KETERANGAN") or "")))
    wb.close()

    for kode, info in toko.items():
        c.execute("INSERT OR REPLACE INTO bs_store VALUES (?,?,?,?,?,?,?,1,?,?,?)",
                  (kode, info.get("nama", ""), info.get("kota", ""), info.get("provinsi", ""),
                   info.get("region") or info.get("provinsi", ""), info.get("rsm", ""),
                   info.get("arm", ""), "", None, None))
    # koordinat dari master toko aset_branding
    try:
        src = sqlite3.connect(ASISTEN_DB)
        for kode, lat, lon in src.execute("SELECT store_code, latitude, longitude FROM toko"):
            if kode in toko and lat and lon:
                c.execute("UPDATE bs_store SET lat=?, lon=? WHERE code=?", (lat, lon, kode))
        src.close()
        c.commit()
    except sqlite3.Error:
        pass
    c.executemany("INSERT OR IGNORE INTO bs_alias VALUES (?,?,?)", alias_rows)
    c.commit()
    c.close()
    if verbose:
        print(f"  selesai: {len(toko)} toko, {len(alias_rows)} alias")
    SUMBER.write_text(json.dumps(sumber, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        sinkron_ke_asisten()
    except Exception:
        pass
    return {"toko": len(toko), "alias": len(alias_rows)}


# ---------------- baca & analisis ----------------
def daftar_toko() -> list[dict]:
    c = conn()
    rows = c.execute("""
        SELECT s.*, COALESCE(p.qty,0) AS qty_nov,
               (SELECT GROUP_CONCAT(alias, '|') FROM bs_alias a WHERE a.store_code = s.code) AS aliases
        FROM bs_store s LEFT JOIN bs_penjualan p ON p.store_code = s.code AND p.bulan = '2026-11'
        ORDER BY s.nama
    """).fetchall()
    c.close()
    return [dict(r) for r in rows]


def cari(q: str) -> list[dict]:
    q = _norm(q)
    hasil = []
    for t in daftar_toko():
        teks = _norm(t["nama"] + " " + t["code"] + " " + (t["aliases"] or "").replace("|", " "))
        if q in teks:
            hasil.append(t)
    return hasil[:12]


def _bulan_tersedia(c, kode: str) -> list[str]:
    rows = c.execute("""SELECT bulan FROM bs_penjualan WHERE store_code=?
                        UNION SELECT bulan FROM bs_update WHERE store_code=?
                        ORDER BY bulan""", (kode, kode)).fetchall()
    return [r[0] for r in rows]


def _peta_bulan(c, kode: str) -> dict[str, dict]:
    data: dict[str, dict] = {}
    for r in c.execute("SELECT bulan, qty, omzet FROM bs_penjualan WHERE store_code=?", (kode,)):
        data[r["bulan"]] = {"bulan": r["bulan"], "qty": r["qty"], "omzet": r["omzet"]}
    for r in c.execute("SELECT bulan, qty, omzet FROM bs_update WHERE store_code=?", (kode,)):
        data[r["bulan"]] = {"bulan": r["bulan"], "qty": r["qty"], "omzet": r["omzet"], "manual": True}
    return data


def _seri(c, kode: str, bulan_akhir: str, rentang: int) -> tuple[list[dict], list[dict], list[dict]]:
    """Kembalikan (seri terpilih, seri sebelumnya, semua bulan)."""
    semua_kode = _bulan_tersedia(c, kode)
    if bulan_akhir:
        semua_kode = [b for b in semua_kode if b <= bulan_akhir]
    peta = _peta_bulan(c, kode)
    semua = [peta[b] for b in semua_kode]
    n = max(1, int(rentang))
    pilih = semua[-n:]
    idx = semua.index(pilih[0]) if pilih else 0
    sebelum = semua[max(0, idx - n):idx]
    return pilih, sebelum, semua


def _total(seri: list[dict]) -> dict:
    qty = sum(x["qty"] or 0 for x in seri)
    omzet = sum(x["omzet"] or 0 for x in seri)
    return {"qty": qty, "omzet": omzet}


def _spu_periode(c, kode: str, bulan: list[str]) -> list[dict]:
    if not bulan:
        return []
    tanda = ",".join("?" for _ in bulan)
    return [dict(r) for r in c.execute(
        f"""SELECT spu, SUM(qty) qty FROM bs_spu
            WHERE store_code=? AND bulan IN ({tanda})
            GROUP BY spu ORDER BY qty DESC""", (kode, *bulan))]


def _sa(c, kode: str) -> dict:
    rows = [dict(r) for r in c.execute("SELECT * FROM bs_sa WHERE store_code=?", (kode,))]
    sa = [r for r in rows if r["tipe"] == "SA"]
    dsa = [r for r in rows if r["tipe"] == "DSA"]
    def rangkum(lst):
        return {"jumlah": len(lst), "orang": [{"nama": r["nama"], "kode": r["kode"],
                                               "kategori": r["kategori"]} for r in lst]}
    return {"sa": rangkum(sa), "dsa": rangkum(dsa)}


def _aset(c, kode: str) -> list[dict]:
    return [dict(r) for r in c.execute(
        "SELECT jenis, item, media, panjang, tinggi, qty, visual, catatan FROM bs_aset WHERE store_code=? ORDER BY jenis, item",
        (kode,))]


def _cek(c, kode: str, limit: int = 6) -> list[dict]:
    rows = c.execute("""SELECT id, tanggal, pemeriksa, skor, terpenuhi, total, item_json, foto_json, catatan
                        FROM bs_cek WHERE store_code=? ORDER BY id DESC LIMIT ?""", (kode, limit)).fetchall()
    hasil = []
    for r in rows:
        d = dict(r)
        d["item"] = json.loads(d.pop("item_json") or "[]")
        d["foto"] = json.loads(d.pop("foto_json") or "[]")
        hasil.append(d)
    return hasil


def _skor_kesehatan(growth: float, prod: float, median_prod: float, compliance: float, segar: bool) -> dict:
    s_growth = max(0, min(100, (growth + 0.30) / 0.60 * 100)) if growth is not None else 50
    s_prod = max(0, min(100, (prod / median_prod) * 70)) if median_prod else 50
    s_comp = compliance if compliance is not None else 0
    s_segar = 100 if segar else 60
    total = s_growth * 0.30 + s_prod * 0.30 + s_comp * 0.25 + s_segar * 0.15
    return {"total": round(total, 1), "growth": round(s_growth, 1), "produktivitas": round(s_prod, 1),
            "kepatuhan": round(s_comp, 1), "kesegaran": s_segar}


def ringkasan(kode: str, bulan_akhir: str = "2026-11", rentang: int = 1) -> dict:
    c = conn()
    st = c.execute("SELECT * FROM bs_store WHERE code=?", (kode,)).fetchone()
    if not st:
        c.close()
        return {"ok": False, "error": "Toko tidak ditemukan"}
    aliases = [r["alias"] for r in c.execute("SELECT alias FROM bs_alias WHERE store_code=?", (kode,))]
    pilih, sebelum, semua = _seri(c, kode, bulan_akhir, rentang)
    bulan = [x["bulan"] for x in pilih]
    kini = _total(pilih)
    lalu = _total(sebelum)
    growth = ((kini["qty"] - lalu["qty"]) / lalu["qty"]) if lalu["qty"] else None
    pace_info = None
    if int(rentang) == 1 and bulan:
        hari = c.execute("""SELECT MAX(CAST(substr(tanggal, 9, 2) AS INTEGER))
                            FROM bs_harian WHERE store_code=? AND tanggal LIKE ?""",
                         (kode, bulan[-1] + "-%")).fetchone()[0] or 4
        pace = (lalu["qty"] / 31 * hari) if lalu["qty"] else None
        if pace:
            growth = (kini["qty"] - pace) / pace
        pace_info = {"hari": hari, "pace": round(pace, 1) if pace else None,
                     "pace_omzet": round((lalu["omzet"] / 31 * hari), 0) if lalu["omzet"] else None}

    sa = _sa(c, kode)
    aset = _aset(c, kode)
    cek = _cek(c, kode)
    spu = _spu_periode(c, kode, bulan)

    # penjualan per personel pada periode
    if bulan:
        tanda = ",".join("?" for _ in bulan)
        peta_p = {r["nama"]: r["qty"] for r in c.execute(
            f"""SELECT nama, SUM(qty) qty FROM bs_personel_bulan
                WHERE store_code=? AND bulan IN ({tanda}) GROUP BY nama""", (kode, *bulan))}
    else:
        peta_p = {}
    for orang in sa["sa"]["orang"]:
        orang["jual"] = peta_p.get(orang["nama"], 0)

    # median produktivitas periode
    if bulan:
        tanda = ",".join("?" for _ in bulan)
        semua_prod = []
        for row in c.execute(f"""SELECT s.code,
                                COALESCE((SELECT SUM(qty) FROM bs_penjualan p WHERE p.store_code=s.code
                                          AND p.bulan IN ({tanda})),0) q,
                                COALESCE((SELECT COUNT(*) FROM bs_sa WHERE store_code=s.code AND tipe='SA'),0) n
                                FROM bs_store s""", tuple(bulan)):
            if row["n"]:
                semua_prod.append(row["q"] / row["n"])
        med = median(semua_prod) if semua_prod else 0
    else:
        med = 0
    prod = round(kini["qty"] / sa["sa"]["jumlah"], 2) if sa["sa"]["jumlah"] else 0

    # peringkat pada periode
    ranking = {"qty": None, "omzet": None, "produktivitas": None, "total": 0}
    if bulan:
        tanda = ",".join("?" for _ in bulan)
        rows = c.execute(f"""WITH jual AS (
                SELECT store_code, qty, omzet FROM bs_penjualan WHERE bulan IN ({tanda})
                UNION ALL
                SELECT store_code, qty, omzet FROM bs_update WHERE bulan IN ({tanda})
            )
            SELECT s.code, COALESCE(SUM(jual.qty),0) q, COALESCE(SUM(jual.omzet),0) o,
                   COALESCE((SELECT COUNT(*) FROM bs_sa WHERE store_code=s.code AND tipe='SA'),0) n
            FROM bs_store s LEFT JOIN jual ON jual.store_code = s.code
            GROUP BY s.code""", tuple(bulan) * 2).fetchall()
        rows = [dict(r, pr=(r["q"] / r["n"]) if r["n"] else 0) for r in rows]
        urut_q = [r["code"] for r in sorted(rows, key=lambda r: -r["q"])]
        urut_o = [r["code"] for r in sorted(rows, key=lambda r: -r["o"])]
        urut_p = [r["code"] for r in sorted(rows, key=lambda r: -r["pr"])]
        if kode in urut_q: ranking["qty"] = urut_q.index(kode) + 1
        if kode in urut_o: ranking["omzet"] = urut_o.index(kode) + 1
        if kode in urut_p: ranking["produktivitas"] = urut_p.index(kode) + 1
        ranking["total"] = len(urut_q)

    compliance = cek[0]["skor"] if cek else None
    segar = bool(cek and cek[0]["tanggal"] >= (date.today().isoformat()[:7] + "-01"))
    skor = _skor_kesehatan(growth, prod, med, compliance, segar)

    harapan = {}
    for a in aset:
        kunci = f"{a['jenis']} · {a['item']} · {a['visual'] or '-'}"
        harapan[kunci] = harapan.get(kunci, 0) + (a["qty"] or 1)
    planogram = [{"nama": k, "qty": v} for k, v in sorted(harapan.items())]
    status_cek = {}
    if cek:
        for it in cek[0]["item"]:
            status_cek[it.get("nama")] = it.get("status")
    for p in planogram:
        p["status"] = status_cek.get(p["nama"], "belum")

    # MoM
    mom = []
    sebelumnya = None
    for x in semua:
        if x["bulan"] not in bulan:
            sebelumnya = x
            continue
        g = ((x["qty"] - sebelumnya["qty"]) / sebelumnya["qty"]) if sebelumnya and sebelumnya["qty"] else None
        mom.append({"bulan": x["bulan"], "qty": x["qty"], "omzet": x["omzet"], "mom": round(g * 100, 1) if g is not None else None})
        sebelumnya = x

    c.close()
    return {
        "ok": True,
        "toko": dict(st),
        "alias": aliases,
        "rentang": {"diminta": rentang, "bulan": bulan, "awal": bulan[0] if bulan else None,
                    "akhir": bulan[-1] if bulan else None, "tersedia": semua[-1]["bulan"] if semua else None},
        "penjualan": pilih,
        "sebelum": sebelum,
        "mom": mom,
        "spu": spu,
        "sa": sa,
        "aset": aset,
        "planogram": planogram,
        "cek": cek,
        "skor": skor,
        "median_produktivitas": round(med, 2),
        "growth": round(growth * 100, 1) if growth is not None else None,
        "ranking": ranking,
        "ringkas": {
            "jumlah_bulan": len(bulan),
            "qty": kini["qty"], "omzet": kini["omzet"],
            "qty_prev": lalu["qty"], "omzet_prev": lalu["omzet"],
            "growth": round(growth * 100, 1) if growth is not None else None,
            "pace": pace_info,
            "sa": sa["sa"]["jumlah"], "dsa": sa["dsa"]["jumlah"],
            "produktivitas": prod,
            "compliance": compliance,
            "aset": len(aset),
            "ada_data": bool(bulan),
        },
    }


def tambah_aset(kode: str, nama: str, kategori: str = "Lainnya", catatan: str = "") -> None:
    kode = _kode_bersih(kode)
    nama = str(nama or "").strip()
    if not kode or not nama:
        return
    c = conn()
    init(c)
    ada = c.execute("SELECT 1 FROM bs_aset WHERE store_code=? AND UPPER(item)=?",
                    (kode, nama.upper())).fetchone()
    if not ada:
        c.execute("""INSERT INTO bs_aset (store_code, jenis, item, media, panjang, tinggi, qty, visual, catatan)
                     VALUES (?,?,?,?,?,?,?,?,?)""",
                  (kode, "Temuan " + (kategori or "Lainnya"), nama, "", 0, 0, 1, "", catatan))
        c.commit()
    c.close()


def simpan_cek(payload: dict, foto: list[str] | None = None) -> dict:
    kode = _kode_bersih(payload.get("store_code"))
    items = payload.get("items") or []
    skor_map = {"ada": 1.0, "tidak_standar": 0.5, "tidak": 0.0}
    total = len(items)
    terpenuhi = sum(skor_map.get(str(i.get("status")), 0) for i in items)
    skor = round((terpenuhi / total) * 100, 1) if total else 0
    c = conn()
    init(c)
    c.execute("""INSERT INTO bs_cek (store_code, tanggal, pemeriksa, skor, terpenuhi, total,
                                     item_json, foto_json, catatan, dibuat)
                 VALUES (?,?,?,?,?,?,?,?,?,?)""",
              (kode, str(payload.get("tanggal") or date.today().isoformat()),
               str(payload.get("pemeriksa") or ""), skor, int(round(terpenuhi)), total,
               json.dumps(items, ensure_ascii=False), json.dumps(foto or [], ensure_ascii=False),
               str(payload.get("catatan") or ""), datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()
    for a in payload.get("aset_baru") or []:
        tambah_aset(kode, a.get("nama"), a.get("kategori", "Lainnya"), a.get("catatan", ""))
    if payload.get("aset_baru"):
        try:
            sinkron_ke_asisten()
        except Exception:
            pass
    return {"ok": True, "skor": skor}


def simpan_update(payload: dict, oleh: str = "") -> dict:
    kode = _kode_bersih(payload.get("store_code"))
    bulan = str(payload.get("bulan") or "")
    qty = int(_num(payload.get("qty")))
    omzet = _num(payload.get("omzet"))
    c = conn()
    init(c)
    c.execute("""INSERT INTO bs_update (store_code, bulan, qty, omzet, catatan, oleh, dibuat)
                 VALUES (?,?,?,?,?,?,?)
                 ON CONFLICT(store_code, bulan) DO UPDATE SET
                   qty=excluded.qty, omzet=excluded.omzet, catatan=excluded.catatan,
                   oleh=excluded.oleh, dibuat=excluded.dibuat""",
              (kode, bulan, qty, omzet, str(payload.get("catatan") or ""), oleh,
               datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()
    return {"ok": True}




ASISTEN_DB = BASE / "data" / "aset_branding.db"


def sinkron_ke_asisten() -> dict:
    """Salin ringkasan brand store ke DB yang dipakai chat (aset_branding.db)."""
    if not ASISTEN_DB.exists():
        return {"ok": False, "error": "aset_branding.db tidak ada"}
    src = conn()
    dst = sqlite3.connect(ASISTEN_DB)
    try:
        dst.executescript("""
        DROP TABLE IF EXISTS brand_store;
        DROP TABLE IF EXISTS brand_store_alias;
        DROP TABLE IF EXISTS brand_store_aset;
        DROP TABLE IF EXISTS brand_store_jual;
        DROP TABLE IF EXISTS brand_store_spu;
        CREATE TABLE brand_store (
            code TEXT PRIMARY KEY, nama TEXT, kota TEXT, provinsi TEXT,
            region TEXT, rsm TEXT, arm TEXT, aliases TEXT,
            latitude REAL, longitude REAL
        );
        CREATE TABLE brand_store_alias (store_code TEXT, alias TEXT);
        CREATE TABLE brand_store_aset (
            store_code TEXT, nama_toko TEXT, jenis TEXT, item TEXT, media TEXT,
            panjang REAL, tinggi REAL, qty REAL, visual TEXT, catatan TEXT
        );
        CREATE TABLE brand_store_jual (
            store_code TEXT, nama_toko TEXT, bulan TEXT, qty INTEGER, omzet REAL
        );
        CREATE TABLE brand_store_spu (
            store_code TEXT, nama_toko TEXT, bulan TEXT, spu TEXT, qty INTEGER
        );
        """)
        for r in src.execute("SELECT * FROM bs_store"):
            aliases = ", ".join(a["alias"] for a in src.execute(
                "SELECT alias FROM bs_alias WHERE store_code=?", (r["code"],)))
            dst.execute("INSERT INTO brand_store VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (r["code"], r["nama"], r["kota"], r["provinsi"], r["region"],
                         r["rsm"], r["arm"], aliases, r["lat"], r["lon"]))
            for a in src.execute("SELECT alias FROM bs_alias WHERE store_code=?", (r["code"],)):
                dst.execute("INSERT INTO brand_store_alias VALUES (?,?)", (r["code"], a["alias"]))
            for a in src.execute("SELECT * FROM bs_aset WHERE store_code=?", (r["code"],)):
                dst.execute("INSERT INTO brand_store_aset VALUES (?,?,?,?,?,?,?,?,?,?)",
                            (r["code"], r["nama"], a["jenis"], a["item"], a["media"],
                             a["panjang"], a["tinggi"], a["qty"], a["visual"], a["catatan"]))
            for j in src.execute("SELECT bulan, qty, omzet FROM bs_penjualan WHERE store_code=?", (r["code"],)):
                dst.execute("INSERT INTO brand_store_jual VALUES (?,?,?,?,?)",
                            (r["code"], r["nama"], j["bulan"], j["qty"], j["omzet"]))
            for u in src.execute("SELECT bulan, spu, qty FROM bs_spu WHERE store_code=?", (r["code"],)):
                dst.execute("INSERT INTO brand_store_spu VALUES (?,?,?,?,?)",
                            (r["code"], r["nama"], u["bulan"], u["spu"], u["qty"]))
        dst.commit()
        return {"ok": True, "toko": dst.execute("SELECT COUNT(*) FROM brand_store").fetchone()[0],
                "aset": dst.execute("SELECT COUNT(*) FROM brand_store_aset").fetchone()[0],
                "spu": dst.execute("SELECT COUNT(*) FROM brand_store_spu").fetchone()[0]}
    finally:
        src.close(); dst.close()


def petunjuk_istilah(pertanyaan: str) -> str:
    """Ubah istilah toko dalam pertanyaan menjadi kode toko untuk prompt SQL."""
    q = _norm(pertanyaan)
    if not q:
        return ""
    try:
        c = conn()
        rows = c.execute("""SELECT a.alias, a.store_code, s.nama
                              FROM bs_alias a JOIN bs_store s ON s.code = a.store_code""").fetchall()
        c.close()
    except sqlite3.Error:
        return ""
    kandidat = []
    for r in rows:
        alias = _norm(r["alias"])
        if len(alias) < 3:
            continue
        if re.search(r"(?<![A-Z0-9])" + re.escape(alias) + r"(?![A-Z0-9])", q):
            kandidat.append((len(alias), r["store_code"], r["nama"], r["alias"]))
    for r in rows:
        nama = _norm(r["nama"])
        if len(nama) >= 8 and nama in q:
            kandidat.append((len(nama), r["store_code"], r["nama"], r["nama"]))
    kandidat.sort(reverse=True)
    dilihat, baris = set(), []
    for _, kode, nama, alias in kandidat:
        if kode in dilihat:
            continue
        dilihat.add(kode)
        baris.append(f'- "{alias}" = {kode} ({nama})')
    if not baris:
        return ""
    return ("Istilah toko berikut dipakai pengguna (pakai kode ini untuk filter):\n" +
            "\n".join(baris[:4]) +
            "\nTabel: brand_store, brand_store_alias, brand_store_aset, brand_store_jual.")

if __name__ == "__main__":
    import sys
    if "--muat" in sys.argv:
        print("Memuat data brand store...")
        print(muat())
    else:
        print("Pakai: python brandstore.py --muat")
