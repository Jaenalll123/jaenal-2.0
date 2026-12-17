"""Gabungkan penjualan + aset + biaya menjadi tabel `analisis_toko`.

Satu baris per toko, siap dipakai untuk menilai kelayakan investasi branding:
penjualan, jumlah showcase, estimasi biaya, dan rasio biaya terhadap penjualan.

Jalankan setelah import_penjualan.py dan perbaiki_harga_showcase.py:
    python analisis_toko.py
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "data" / "aset_branding.db"


def main() -> None:
    if not DB_PATH.exists():
        raise SystemExit(f"Database tidak ditemukan: {DB_PATH}")
    conn = sqlite3.connect(DB_PATH)
    tabel = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    for wajib in ("toko", "penjualan_toko", "showcase_demolive", "showcase_biaya"):
        if wajib not in tabel:
            raise SystemExit(f"Tabel {wajib} belum ada. Jalankan importer terkait dulu.")

    conn.execute("DROP TABLE IF EXISTS analisis_toko")
    conn.execute("""
        CREATE TABLE analisis_toko AS
        SELECT
            t.store_code,
            t.store_name,
            t.region_canonical,
            t.sale_org_large,
            t.province_canonical,
            t.store_type,
            COALESCE(p.unit_total, 0)                AS jumlah_so,
            COALESCE(p.nilai_so, 0)                  AS nilai_penjualan,
            COALESCE(p.unit_terjual, 0)              AS unit_terjual,
            COALESCE(p.nilai_so_terjual, 0)          AS nilai_terjual,
            COALESCE(p.jumlah_model, 0)              AS jumlah_model,
            p.top_spu,
            p.penjualan_pertama,
            p.penjualan_terakhir,
            COALESCE(s.showcase, 0)                  AS showcase,
            COALESCE(sb.estimasi_biaya, 0)           AS biaya_showcase,
            ROUND(COALESCE(sb.estimasi_biaya, 0) / NULLIF(p.nilai_so, 0) * 100, 2) AS rasio_biaya_penjualan,
            (SELECT COUNT(*) FROM aset_branding a WHERE a.store_code = t.store_code) AS jml_pengajuan_aset,
            (SELECT COUNT(*) FROM erablue_instalasi e WHERE e.store_code = t.store_code) AS jml_instalasi_erablue,
            COALESCE(pr.jumlah_promotor, 0)          AS jumlah_promotor,
            COALESCE(pr.gaji_bulanan, 0)             AS gaji_promotor_bulanan,
            COALESCE(pr.gaji_tahunan, 0)             AS gaji_promotor_tahunan,
            COALESCE(pr.so_promotor, 0)              AS so_promotor,
            CASE WHEN COALESCE(pr.jumlah_promotor, 0) > 0 THEN 1 ELSE 0 END AS is_promotor,
            ROUND(COALESCE(p.nilai_so, 0) / 4.0, 0)  AS penjualan_bulanan,
            ROUND(COALESCE(pr.gaji_bulanan, 0) / NULLIF(COALESCE(p.nilai_so, 0) / 4.0, 0) * 100, 2)
                                                     AS rasio_gaji_penjualan
        FROM toko t
        LEFT JOIN penjualan_toko p       ON p.store_code = t.store_code
        LEFT JOIN showcase_demolive s    ON s.store_code = t.store_code
        LEFT JOIN showcase_biaya sb      ON sb.store_code = t.store_code
        LEFT JOIN promotor_toko pr       ON pr.store_code = t.store_code
    """)
    conn.execute("CREATE INDEX idx_at_store ON analisis_toko(store_code)")
    conn.execute("CREATE INDEX idx_at_region ON analisis_toko(region_canonical)")
    conn.execute("CREATE INDEX idx_at_rasio ON analisis_toko(rasio_biaya_penjualan)")
    conn.commit()

    total_toko, berjualan, total_so, total_nilai = conn.execute(
        "SELECT COUNT(*), SUM(jumlah_so > 0), SUM(jumlah_so), SUM(nilai_penjualan) "
        "FROM analisis_toko").fetchone()
    print(f"Tabel analisis_toko : {total_toko:,} toko")
    print(f"  toko berjualan    : {berjualan:,}")
    print(f"  total SO (IMEI)   : {total_so:,}")
    print(f"  nilai penjualan   : Rp {total_nilai:,.0f}".replace(",", "."))
    print("  rata-rata rasio biaya/penjualan:",
          round(conn.execute(
              "SELECT AVG(rasio_biaya_penjualan) FROM analisis_toko "
              "WHERE rasio_biaya_penjualan IS NOT NULL").fetchone()[0] or 0, 2), "%")
    conn.close()


if __name__ == "__main__":
    main()
