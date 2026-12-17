"""Rapikan penamaan wilayah: kanonikalisasi region + tabel pencarian `wilayah`.

Yang dilakukan:
1. Menyeragamkan variasi penulisan (JKT-NW / JKT NW / JAKARTA NW -> JAKARTA NW).
2. Menambah kolom `region_canonical` + `province` di tabel data.
3. Membuat tabel `wilayah` berisi alias region, provinsi, dan kota
   agar pencarian seperti "tasikmalaya" atau "jkt nw" langsung dikenali.

Jalankan setelah semua impor data:
    python rapikan_wilayah.py
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "aset_branding.db"

# variasi penulisan -> bentuk kanonik
CANON = {
    "JKT-NW": "JAKARTA NW",
    "JKT NW": "JAKARTA NW",
    "JAKARTA NW": "JAKARTA NW",
    "JKT-SE": "JAKARTA SE",
    "JKT SE": "JAKARTA SE",
    "JAKARTA SE": "JAKARTA SE",
    "MOCHAN JKT NW": "MOCHAN JAKARTA NW",
    "MOCHAN JKT SE": "MOCHAN JAKARTA SE",
    "AGRES -  ONLINE": "AGRES ONLINE",
    "AGRES - ONLINE": "AGRES ONLINE",
}

# area/provinsi level (bukan region penjualan)
AREA_LEVEL = {
    "WEST JAVA": ("JAWA BARAT", None),
    "JAWA BARAT": ("JAWA BARAT", None),
    "BANTEN": ("BANTEN", None),
    "JKT NW": ("DKI JAKARTA", "JAKARTA NW"),
    "JKT SE": ("DKI JAKARTA", "JAKARTA SE"),
    "JAKARTA NW": ("DKI JAKARTA", "JAKARTA NW"),
    "JAKARTA SE": ("DKI JAKARTA", "JAKARTA SE"),
}

PROVINSI_KOTA = {
    "JAKARTA NW": "DKI JAKARTA",
    "JAKARTA SE": "DKI JAKARTA",
    "MOCHAN JAKARTA NW": "DKI JAKARTA",
    "MOCHAN JAKARTA SE": "DKI JAKARTA",
    "BANDUNG": "JAWA BARAT",
    "TASIKMALAYA": "JAWA BARAT",
    "CIREBON & INDRAMAYU": "JAWA BARAT",
    "KARAWANG AREA": "JAWA BARAT",
    "DEPOK BOGOR": "JAWA BARAT",
    "MOCHAN WEST JAVA": "JAWA BARAT",
    "BIG BEKASI": "JAWA BARAT",
    "TANGERANG BANTEN": "BANTEN",
    "MOCHAN BANTEN": "BANTEN",
    "WST": "JAWA BARAT",
    "AGRES ONLINE": None,
}


def norm_key(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or "")).upper()
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def canon_region(raw: str | None) -> str | None:
    if not raw:
        return None
    key = norm_key(raw)
    if key in CANON:
        return CANON[key]
    if key in AREA_LEVEL:
        return AREA_LEVEL[key][1]
    return key


def province_for(region: str | None, raw: str | None = None) -> str | None:
    prov = None
    if region and region in PROVINSI_KOTA:
        prov = PROVINSI_KOTA[region]
    if not prov:
        key = norm_key(raw or "")
        if key in AREA_LEVEL:
            prov = AREA_LEVEL[key][0]
    return prov.upper() if prov else None


def ensure_columns(conn: sqlite3.Connection) -> None:
    for tabel in ("toko", "aset_branding", "showcase_demolive", "pembelian_aset"):
        cols = {r[1] for r in conn.execute(f"PRAGMA table_info({tabel})")}
        if not cols:
            continue
        if "region_canonical" not in cols:
            conn.execute(f'ALTER TABLE "{tabel}" ADD COLUMN region_canonical TEXT')
        if "province_canonical" not in cols:
            conn.execute(f'ALTER TABLE "{tabel}" ADD COLUMN province_canonical TEXT')
        if tabel != "toko":
            if "sale_org_large" not in cols:
                conn.execute(f'ALTER TABLE "{tabel}" ADD COLUMN sale_org_large TEXT')
            if "sale_org_terminal" not in cols:
                conn.execute(f'ALTER TABLE "{tabel}" ADD COLUMN sale_org_terminal TEXT')
    conn.commit()


def peta_large(conn: sqlite3.Connection) -> dict[str, str]:
    """region (medium) -> sale org large yang paling banyak."""
    hasil: dict[str, Counter] = defaultdict(Counter)
    for region, large in conn.execute(
            "SELECT region_canonical, sale_org_large FROM toko "
            "WHERE region_canonical IS NOT NULL AND sale_org_large IS NOT NULL"):
        hasil[region][large] += 1
    return {k: v.most_common(1)[0][0] for k, v in hasil.items()}


def isi_hierarki(conn: sqlite3.Connection, large_map: dict[str, str]) -> None:
    """Isi sale_org_large & terminal di tabel turunan."""
    for tabel in ("aset_branding", "showcase_demolive"):
        conn.execute(f"""
            UPDATE "{tabel}"
            SET sale_org_large = (SELECT t.sale_org_large FROM toko t
                                  WHERE t.store_code = "{tabel}".store_code),
                sale_org_terminal = (SELECT t.sale_org_terminal FROM toko t
                                     WHERE t.store_code = "{tabel}".store_code)
            WHERE store_code IN (SELECT store_code FROM toko)
        """)
        for region, large in large_map.items():
            conn.execute(
                f'UPDATE "{tabel}" SET sale_org_large=? '
                f"WHERE sale_org_large IS NULL AND region_canonical=?",
                (large, region))

    for region, large in large_map.items():
        conn.execute(
            "UPDATE pembelian_aset SET sale_org_large=? "
            "WHERE sale_org_large IS NULL AND region_canonical=?",
            (large, region))
    conn.commit()


def isi_region(conn: sqlite3.Connection) -> None:
    # toko: provinsi sudah ada di data, pakai itu (lebih akurat)
    for rowid, region, province in conn.execute(
            "SELECT rowid, region, province FROM toko").fetchall():
        canon = canon_region(region)
        prov = norm_key(province) if province else province_for(canon, region)
        conn.execute(
            "UPDATE toko SET region_canonical=?, province_canonical=? WHERE rowid=?",
            (canon, prov, rowid),
        )

    for rowid, region in conn.execute("SELECT rowid, region FROM aset_branding").fetchall():
        canon = canon_region(region)
        conn.execute(
            "UPDATE aset_branding SET region_canonical=?, province_canonical=? WHERE rowid=?",
            (canon, province_for(canon, region), rowid),
        )

    # showcase: sub_region bisa berupa area/provinsi
    for rowid, sub in conn.execute("SELECT rowid, sub_region FROM showcase_demolive").fetchall():
        key = norm_key(sub)
        prov, region = AREA_LEVEL.get(key, (None, None))
        if key in CANON:
            region = CANON[key]
            prov = province_for(region)
        conn.execute(
            "UPDATE showcase_demolive SET region_canonical=?, province_canonical=? WHERE rowid=?",
            (region, prov, rowid),
        )

    # lengkapi dari master toko: region & provinsi per toko (lebih presisi)
    conn.execute("""
        UPDATE showcase_demolive
        SET region_canonical = (SELECT t.region_canonical FROM toko t
                                WHERE t.store_code = showcase_demolive.store_code),
            province_canonical = (SELECT t.province_canonical FROM toko t
                                  WHERE t.store_code = showcase_demolive.store_code)
        WHERE store_code IN (SELECT store_code FROM toko)
    """)
    conn.commit()


def peta_kota(conn: sqlite3.Connection) -> dict[str, tuple[str | None, str | None]]:
    """city -> (region_canonical, province) berdasarkan master toko."""
    hasil: dict[str, Counter] = defaultdict(Counter)
    for city, region, province in conn.execute(
            "SELECT city, region_canonical, province_canonical FROM toko "
            "WHERE city IS NOT NULL AND region_canonical IS NOT NULL"):
        hasil[norm_key(city)][(region, province)] += 1
    return {k: v.most_common(1)[0][0] for k, v in hasil.items()}


def isi_pembelian(conn: sqlite3.Connection, kota: dict[str, tuple[str | None, str | None]]) -> None:
    for rowid, city, area2 in conn.execute(
            "SELECT rowid, city, area_2 FROM pembelian_aset").fetchall():
        region = province = None
        if city:
            region, province = kota.get(norm_key(city), (None, None))
        if not region and area2:
            key = norm_key(area2)
            if key in CANON:
                region = CANON[key]
                province = province_for(region)
            elif key in AREA_LEVEL:
                province, region = AREA_LEVEL[key][0], AREA_LEVEL[key][1]
        conn.execute(
            "UPDATE pembelian_aset SET region_canonical=?, province_canonical=? WHERE rowid=?",
            (region, province, rowid),
        )
    conn.commit()


def buat_wilayah(conn: sqlite3.Connection) -> int:
    conn.execute("DROP TABLE IF EXISTS wilayah")
    conn.execute("""
        CREATE TABLE wilayah (
            nama TEXT,
            tipe TEXT,
            region_canonical TEXT,
            province TEXT,
            city TEXT,
            sale_org_large TEXT,
            sale_org_terminal TEXT
        )""")

    baris: list[tuple] = []
    seen: set[tuple] = set()

    def tambah(nama, tipe, region=None, province=None, city=None,
               large=None, terminal=None):
        key = (nama, tipe, region, city, terminal)
        if not nama or key in seen:
            return
        seen.add(key)
        baris.append((nama, tipe, region, province, city, large, terminal))

    # 1. region + alias
    regions = {r[0] for r in conn.execute(
        "SELECT DISTINCT region FROM toko WHERE region IS NOT NULL "
        "UNION SELECT DISTINCT region FROM aset_branding WHERE region IS NOT NULL")}
    large_map = peta_large(conn)
    for raw in regions:
        canon = canon_region(raw)
        prov = province_for(canon, raw)
        large = large_map.get(canon)
        for alias in {norm_key(raw), canon, (canon or "").replace(" ", "")}:
            tambah(alias, "region", canon, prov, large=large)
        # "KARAWANG AREA" juga bisa dipanggil "KARAWANG"
        if canon and canon.endswith(" AREA"):
            tambah(canon[:-5], "region", canon, prov, large=large)

    # 2. provinsi
    for (prov) in conn.execute("SELECT DISTINCT province FROM toko WHERE province IS NOT NULL"):
        tambah(norm_key(prov), "province", None, norm_key(prov))
    # 3. kota (dari master toko) + varian tanpa KOTA/KABUPATEN
    for city, region, prov in conn.execute(
            "SELECT DISTINCT city, region_canonical, province_canonical FROM toko "
            "WHERE city IS NOT NULL"):
        key = norm_key(city)
        for alias in {key, re.sub(r"^(KOTA|KABUPATEN)\s+", "", key)}:
            tambah(alias, "city", region, prov, key)

    # 4. area pada sensus showcase
    for (sub) in conn.execute("SELECT DISTINCT sub_region FROM showcase_demolive WHERE sub_region IS NOT NULL"):
        key = norm_key(sub)
        prov, region = AREA_LEVEL.get(key, (None, None))
        tambah(key, "area", region, prov)

    # 5. hierarki sales organization (Large & Terminal)
    for (large,) in conn.execute(
            "SELECT DISTINCT sale_org_large FROM toko WHERE sale_org_large IS NOT NULL"):
        tambah(norm_key(large), "large", large=large)
    for large, region, terminal, prov in conn.execute(
            "SELECT DISTINCT sale_org_large, region_canonical, sale_org_terminal, "
            "province_canonical FROM toko WHERE sale_org_terminal IS NOT NULL"):
        key = norm_key(terminal)
        for alias in {key, key.replace("-", " ")}:
            tambah(alias, "terminal", region, prov, terminal=terminal, large=large)

    conn.executemany(
        "INSERT INTO wilayah (nama, tipe, region_canonical, province, city, "
        "sale_org_large, sale_org_terminal) VALUES (?, ?, ?, ?, ?, ?, ?)",
        baris)
    conn.execute("CREATE INDEX idx_wilayah_nama ON wilayah(nama)")

    # tabel region unik (1 baris per region) agar aman untuk JOIN
    conn.execute("DROP TABLE IF EXISTS region")
    conn.execute("CREATE TABLE region (region_canonical TEXT PRIMARY KEY, province TEXT)")
    provinsi: dict[str, str | None] = {}
    for nama, tipe, region, province, _city, _large, _terminal in baris:
        if not region:
            continue
        if region not in provinsi or (province and not provinsi[region]):
            provinsi[region] = province
    conn.executemany(
        "INSERT INTO region (region_canonical, province) VALUES (?, ?)",
        sorted(provinsi.items(), key=lambda x: x[0]))
    conn.commit()
    return len(baris)


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"Database tidak ditemukan: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    ensure_columns(conn)
    isi_region(conn)
    kota = peta_kota(conn)
    isi_pembelian(conn, kota)
    isi_hierarki(conn, peta_large(conn))
    jumlah = buat_wilayah(conn)

    print(f"Tabel wilayah: {jumlah:,} baris")
    print("\nContoh pencarian 'tasikmalaya':")
    for r in conn.execute("SELECT nama, tipe, region_canonical, province FROM wilayah "
                          "WHERE nama LIKE '%TASIKMALAYA%' LIMIT 5"):
        print("  ", r)

    print("\nRegion kanonik per tabel:")
    for tabel in ("toko", "aset_branding", "showcase_demolive", "pembelian_aset"):
        n = conn.execute(f"SELECT COUNT(DISTINCT region_canonical) FROM {tabel}").fetchone()[0]
        print(f"  {tabel:20s} {n} region")

    conn.close()


if __name__ == "__main__":
    main()
