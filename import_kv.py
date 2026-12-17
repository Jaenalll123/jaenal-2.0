"""ETL master KV Billboard & Lightbox -> `kv_visual` + `kv_biaya`.

Sumber: MASTER KV BILLBOARD DAN LIGHTBOX.xlsx (5 sheet seri: R15, R16, R16-2, C100, Billboard).
Fungsi: inventaris visual (ukuran, qty, seri) untuk budgeting revisual.

Aturan:
- Duplikat (toko + tipe + ukuran + qty) digabung, sumber prioritas dipertahankan.
- Seri lama (R15) disimpan sebagai aset PASIF, bukan dihapus.
- Harga visual per m2: median harga vendor (Backlite untuk lightbox, Flexy Korea untuk billboard).

Jalankan:
    python import_kv.py
"""

from __future__ import annotations

import argparse
import re
import statistics
import sqlite3
from pathlib import Path

import openpyxl

BASE_DIR = Path(__file__).resolve().parent
DEFAULT_XLSX = Path(r"D:\#DIMAS\#DATABASE_BRANDING\ZAENAL PROJECT\MASTER KV BILLBOARD DAN LIGHTBOX.xlsx")
DEFAULT_DB = BASE_DIR / "data" / "aset_branding.db"


def clean(value) -> str | None:
    if value is None:
        return None
    s = str(value).replace("\xa0", " ").strip()
    if s.lower() in ("", "nan", "none", "-", "#n/a"):
        return None
    return re.sub(r"\s+", " ", s)


def angka(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(str(value).replace(",", "."))
    except ValueError:
        return None


def ukuran_m(panjang, tinggi):
    """Kembalikan (p_m, t_m, luas_m2, p_cm, t_cm). Sumber campur cm & m."""
    p, t = angka(panjang), angka(tinggi)
    if not p or not t:
        return None, None, 0.0, None, None
    p_cm, t_cm = (p, t) if p > 20 else (round(p * 100, 1), round(t * 100, 1))
    if p <= 20:
        p, t = p, t          # sudah meter (billboard)
    else:
        p, t = p / 100, t / 100
    return round(p, 2), round(t, 2), round(p * t, 3), p_cm, t_cm


def kategori_visual(jenis: str | None) -> str:
    j = (jenis or "").upper()
    if "LIGHTBOX" in j:
        return "LIGHTBOX STANDARD" if "STANDARD" in j else "LIGHTBOX CUSTOM"
    if "NEONBOX" in j:
        return "NEONBOX"
    if "BILLBOARD" in j:
        return "BILLBOARD"
    if "DEMO TABLE" in j:
        return "DEMO TABLE"
    return j or "LAINNYA"


def baca(wb) -> list[dict]:
    baris: list[dict] = []

    def tambah(**kw):
        baris.append(kw)

    # ---- SERI R16 / R15 / R16-2 (struktur berlabel) ----
    for sheet, seri, status in (("SERI R16", "R16", "aktif"),
                                ("SERI R15", "R15", "pasif"),
                                ("SERI R16-2", "R16", "aktif")):
        if sheet not in wb.sheetnames:
            continue
        ws = wb[sheet]
        header = [clean(c) or "" for c in next(ws.iter_rows(min_row=1, max_row=1, values_only=True))]
        idx = {h.upper(): i for i, h in enumerate(header)}

        def kol(*nama):
            for n in nama:
                for h, i in idx.items():
                    if n in h:
                        return i
            return None

        i_code = kol("STORE CODE")
        i_name = kol("STORE NAME")
        i_tipe = kol("TIPE")
        i_p = kol("PANJANG")
        i_t = kol("TINGGI")
        i_q = kol("QTY ILB", "SUM OF QTY")
        i_rsm = kol("RSM")
        i_abm = kol("ABM")
        i_dm = kol("DM")
        i_chan = kol("CHANEL")
        i_seg = kol("SEGMENT")
        i_rev = kol("REVISUAL")
        i_lama = kol("VISUAL LAMA")

        for row in ws.iter_rows(min_row=2, values_only=True):
            code = clean(row[i_code]) if i_code is not None and i_code < len(row) else None
            if not code:
                continue
            qty = angka(row[i_q]) if i_q is not None and i_q < len(row) else 1
            p_m, t_m, luas, p_cm, t_cm = ukuran_m(
                row[i_p] if i_p is not None else None,
                row[i_t] if i_t is not None else None)
            tambah(
                sumber=sheet, seri=seri, status=status,
                jenis=clean(row[i_tipe]) if i_tipe is not None else None,
                store_code=code.upper(),
                store_name=clean(row[i_name]) if i_name is not None else None,
                channel=clean(row[i_chan]) if i_chan is not None else None,
                segment=clean(row[i_seg]) if i_seg is not None else None,
                rsm=clean(row[i_rsm]) if i_rsm is not None else None,
                abm=clean(row[i_abm]) if i_abm is not None else None,
                dm=clean(row[i_dm]) if i_dm is not None else None,
                seri_visual=clean(row[i_lama]) if i_lama is not None else None,
                revisual_ke=clean(row[i_rev]) if i_rev is not None else None,
                panjang_m=p_m, tinggi_m=t_m, panjang_cm=p_cm, tinggi_cm=t_cm,
                qty=int(qty or 1), luas_m2=luas,
                harga_m2=None, biaya=None,
            )

    # ---- SERI C100 ----
    if "SERI C100" in wb.sheetnames:
        ws = wb["SERI C100"]
        for row in ws.iter_rows(min_row=2, values_only=True):
            code = clean(row[5])
            if not code:
                continue
            qty = int(angka(row[11]) or 1)
            p_m, t_m, luas, p_cm, t_cm = ukuran_m(row[12], row[13])
            tipe = clean(row[14]) or "LIGHTBOX"
            tambah(
                sumber="SERI C100", seri="C100", status="aktif",
                jenis=tipe,
                store_code=code.upper(), store_name=clean(row[6]),
                channel=None, segment=clean(row[1]),
                rsm=clean(row[2]), abm=clean(row[3]), dm=clean(row[4]),
                seri_visual="C100", revisual_ke=clean(row[10]),
                panjang_m=p_m, tinggi_m=t_m, panjang_cm=p_cm, tinggi_cm=t_cm,
                qty=qty, luas_m2=round(luas * qty, 3),
                harga_m2=None, biaya=None,
            )

    # ---- BILLBOARD ----
    if "BILLBOARD R16" in wb.sheetnames:
        ws = wb["BILLBOARD R16"]
        for row in ws.iter_rows(min_row=2, values_only=True):
            code = clean(row[3])
            if not code:
                continue
            p_m, t_m, luas, p_cm, t_cm = ukuran_m(row[7], row[8])
            qty = int(angka(row[9]) or 1)
            harga = angka(row[10])
            total = angka(row[11])
            tambah(
                sumber="BILLBOARD R16", seri="BILLBOARD", status="aktif",
                jenis=clean(row[6]), store_code=code.upper(),
                store_name=clean(row[5]) or clean(row[4]),
                channel=None, segment=None,
                rsm=clean(row[0]), abm=clean(row[1]), dm=clean(row[2]),
                seri_visual="BILLBOARD", revisual_ke=None,
                panjang_m=p_m, tinggi_m=t_m, panjang_cm=p_cm, tinggi_cm=t_cm,
                qty=qty, luas_m2=round(luas * qty, 3),
                harga_m2=harga, biaya=total,
            )

    return baris


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor master KV billboard & lightbox")
    ap.add_argument("--xlsx", default=str(DEFAULT_XLSX))
    ap.add_argument("--db", default=str(DEFAULT_DB))
    args = ap.parse_args()

    src = Path(args.xlsx)
    if not src.exists():
        raise SystemExit(f"File tidak ditemukan: {src}")
    db_path = Path(args.db)
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path

    print(f"Membaca {src.name} …")
    wb = openpyxl.load_workbook(src, data_only=True)
    data = baca(wb)
    wb.close()

    # harga visual per m2 dari vendor
    conn = sqlite3.connect(db_path)
    backlite = [r[0] for r in conn.execute(
        "SELECT harga FROM vendor_harga WHERE UPPER(kategori) LIKE '%BACKLITE%'")]
    korea = [r[0] for r in conn.execute(
        "SELECT harga FROM vendor_harga WHERE UPPER(kategori) LIKE '%FLEXY KOREA%'")]
    harga_lightbox = statistics.median(backlite) if backlite else 200_000
    harga_billboard = statistics.median(korea) if korea else 200_000

    # dedupe: prioritas billboard > R16 > C100 > R15
    prioritas = {"BILLBOARD R16": 0, "SERI R16": 1, "SERI C100": 2, "SERI R16-2": 3, "SERI R15": 4}
    data.sort(key=lambda r: prioritas.get(r["sumber"], 9))
    unik: dict[tuple, dict] = {}
    dup = 0
    for row in data:
        key = (row["store_code"], (row["jenis"] or "").upper(), row["panjang_m"],
               row["tinggi_m"], row["qty"], row["seri"])
        if key in unik:
            dup += 1
            continue
        unik[key] = row

    for row in unik.values():
        row["kategori"] = kategori_visual(row["jenis"])
        if row["jenis"] and "BILLBOARD" in row["jenis"].upper():
            row["harga_m2"] = row["harga_m2"] or harga_billboard
            if row["biaya"] is None:
                row["biaya"] = round(row["luas_m2"] * row["harga_m2"], 0)
        elif row["luas_m2"]:
            row["harga_m2"] = harga_lightbox
            row["biaya"] = round(row["luas_m2"] * harga_lightbox, 0)
        else:
            row["biaya"] = None

    conn.execute("DROP TABLE IF EXISTS kv_visual")
    conn.execute("""
        CREATE TABLE kv_visual (
            id INTEGER PRIMARY KEY, sumber TEXT, seri TEXT, status TEXT,
            jenis TEXT, kategori TEXT, store_code TEXT, store_name TEXT, channel TEXT, segment TEXT,
            rsm TEXT, abm TEXT, dm TEXT, seri_visual TEXT, revisual_ke TEXT,
            panjang_cm REAL, tinggi_cm REAL, panjang_m REAL, tinggi_m REAL,
            qty INTEGER, luas_m2 REAL, harga_m2 REAL, biaya REAL
        )""")
    conn.executemany(
        "INSERT INTO kv_visual (sumber, seri, status, jenis, kategori, store_code, store_name, "
        "channel, segment, rsm, abm, dm, seri_visual, revisual_ke, panjang_cm, tinggi_cm, "
        "panjang_m, tinggi_m, qty, luas_m2, harga_m2, biaya) VALUES (:sumber, :seri, :status, "
        ":jenis, :kategori, :store_code, :store_name, :channel, :segment, :rsm, :abm, :dm, "
        ":seri_visual, :revisual_ke, :panjang_cm, :tinggi_cm, :panjang_m, :tinggi_m, :qty, "
        ":luas_m2, :harga_m2, :biaya)", list(unik.values()))

    conn.execute("DROP TABLE IF EXISTS kv_biaya")
    conn.execute("""
        CREATE TABLE kv_biaya AS
        SELECT kategori, seri, status, COUNT(*) AS titik, SUM(qty) AS unit,
               ROUND(SUM(luas_m2), 1) AS total_m2,
               ROUND(SUM(COALESCE(biaya, 0)), 0) AS estimasi_biaya
        FROM kv_visual GROUP BY kategori, seri, status ORDER BY kategori, seri
    """)
    conn.execute("CREATE INDEX idx_kv_kategori ON kv_visual(kategori)")
    conn.execute("CREATE INDEX idx_kv_store ON kv_visual(store_code)")
    conn.execute("CREATE INDEX idx_kv_seri ON kv_visual(seri)")

    conn.execute("DELETE FROM harga_asumsi WHERE material_kunci IN ('VISUAL_LIGHTBOX','VISUAL_BILLBOARD')")
    conn.executemany(
        "INSERT INTO harga_asumsi (material_kunci, harga_satuan, dasar) VALUES (?, ?, ?)",
        [("VISUAL_LIGHTBOX", harga_lightbox, "median harga vendor Backlite per m2"),
         ("VISUAL_BILLBOARD", harga_billboard, "median harga vendor Flexy Korea per m2")])
    conn.commit()

    total = conn.execute("SELECT COUNT(*), SUM(qty), SUM(luas_m2), SUM(biaya) FROM kv_visual").fetchone()
    cocok = conn.execute(
        "SELECT COUNT(DISTINCT store_code) FROM kv_visual WHERE store_code IN (SELECT store_code FROM toko)"
    ).fetchone()[0]
    semua = conn.execute("SELECT COUNT(DISTINCT store_code) FROM kv_visual").fetchone()[0]

    print(f"\nSumber baris     : {len(data):,} | duplikat digabung: {dup:,}")
    print(f"Tabel kv_visual  : {total[0]:,} baris")
    print(f"  unit visual    : {total[1]:,}")
    print(f"  luas total     : {total[2]:,.1f} m2".replace(",", "."))
    print(f"  estimasi biaya : Rp {total[3]:,.0f}".replace(",", "."))
    print(f"  toko           : {semua:,} ({cocok:,} cocok master)")
    print(f"  harga acuan    : lightbox Rp {harga_lightbox:,.0f}/m2 · billboard Rp {harga_billboard:,.0f}/m2".replace(",", "."))
    print("\nRekap per kategori:")
    for r in conn.execute(
            "SELECT kategori, status, titik, unit, total_m2, estimasi_biaya FROM kv_biaya "
            "ORDER BY kategori, status"):
        print(f"  {r[0]:18s} {r[1]:6s} {r[2]:4d} titik · {r[3]:5d} unit · {r[4]:9.1f} m2 · Rp {r[5]:,.0f}".replace(",", "."))
    conn.close()


if __name__ == "__main__":
    main()
