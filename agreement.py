"""Generator surat perjanjian kerjasama branding dari master toko."""

from __future__ import annotations

import io
import re
import sqlite3
import zipfile
from datetime import date, datetime
from pathlib import Path

from docx import Document
from docx.shared import Pt

BASE = Path(__file__).resolve().parent
DB = BASE / "data" / "aset_branding.db"
TEMPLATE = BASE / "data" / "templates" / "agreement_template.docx"
OUT = BASE / "data" / "agreement"

BULAN = ["", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
         "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
BULAN_PENDEK = ["", "Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
                "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS agreement_surat (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_code TEXT, store_name TEXT, nomor TEXT, register_id TEXT,
        tanggal TEXT, bulan INTEGER, tahun INTEGER, file TEXT, dibuat TEXT
    )""")
    kolom = [r[1] for r in c.execute("PRAGMA table_info(agreement_surat)")]
    if "urut" not in kolom:
        c.execute("ALTER TABLE agreement_surat ADD COLUMN urut INTEGER")
    c.execute("""UPDATE agreement_surat SET urut = CAST(substr(nomor, 1, 3) AS INTEGER)
                 WHERE urut IS NULL""")
    c.commit()
    return c


def _filter_sql(q: str, rsm: str, abm: str, dm: str) -> tuple[str, list]:
    sql = ""
    args: list = []
    if q:
        sql += " AND (UPPER(store_code) LIKE ? OR UPPER(store_name) LIKE ?)"
        args += [f"%{q.upper()}%", f"%{q.upper()}%"]
    if rsm:
        sql += " AND UPPER(COALESCE(regional_manager,'')) = ?"
        args.append(rsm.upper())
    if abm:
        sql += " AND UPPER(COALESCE(area_manager,'')) = ?"
        args.append(abm.upper())
    if dm:
        sql += " AND UPPER(COALESCE(salesman,'')) = ?"
        args.append(dm.upper())
    return sql, args


def cari_toko(q: str = "", rsm: str = "", abm: str = "", dm: str = "",
              status: str = "semua", limit: int = 2000) -> list[dict]:
    c = conn()
    where, args = _filter_sql(q, rsm, abm, dm)
    sql = f"""SELECT store_code, store_name, address, city, province_canonical,
                     region_canonical, region, sale_org_terminal, dealer_name, phone,
                     regional_manager, area_manager, salesman,
                     (SELECT COUNT(*) FROM agreement_surat g WHERE g.store_code = toko.store_code) AS sudah,
                     (SELECT nomor FROM agreement_surat g WHERE g.store_code = toko.store_code
                      ORDER BY g.id DESC LIMIT 1) AS nomor_terakhir,
                     (SELECT tanggal FROM agreement_surat g WHERE g.store_code = toko.store_code
                      ORDER BY g.id DESC LIMIT 1) AS tanggal_terakhir
              FROM toko WHERE 1=1 {where}"""
    if status == "belum":
        sql += " AND NOT EXISTS (SELECT 1 FROM agreement_surat g WHERE g.store_code = toko.store_code)"
    elif status == "sudah":
        sql += " AND EXISTS (SELECT 1 FROM agreement_surat g WHERE g.store_code = toko.store_code)"
    sql += " ORDER BY store_name LIMIT ?"
    args.append(max(1, min(5000, limit)))
    rows = [dict(r) for r in c.execute(sql, args)]
    c.close()
    return rows


def statistik_status(q: str = "", rsm: str = "", abm: str = "", dm: str = "") -> dict:
    c = conn()
    where, args = _filter_sql(q, rsm, abm, dm)
    row = c.execute(f"""SELECT
        SUM(CASE WHEN EXISTS (SELECT 1 FROM agreement_surat g WHERE g.store_code = toko.store_code) THEN 1 ELSE 0 END) sudah,
        SUM(CASE WHEN NOT EXISTS (SELECT 1 FROM agreement_surat g WHERE g.store_code = toko.store_code) THEN 1 ELSE 0 END) belum
        FROM toko WHERE 1=1 {where}""", args).fetchone()
    c.close()
    return {"sudah": int(row["sudah"] or 0), "belum": int(row["belum"] or 0)}


def daftar_filter(dim: str) -> list[str]:
    kol = {"rsm": "regional_manager", "abm": "area_manager", "dm": "salesman"}.get(dim)
    if not kol:
        return []
    c = conn()
    rows = [r[0] for r in c.execute(
        f"SELECT DISTINCT {kol} FROM toko WHERE COALESCE({kol},'') <> '' ORDER BY 1")]
    c.close()
    return rows


def daftar_region() -> list[str]:
    c = conn()
    rows = [r[0] for r in c.execute("""SELECT DISTINCT COALESCE(region_canonical, region)
                                       FROM toko WHERE COALESCE(region_canonical, region) <> ''
                                       ORDER BY 1""")]
    c.close()
    return rows


def _bersih(nama: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", nama or "toko").strip("_")[:60]


def _nomor(c: sqlite3.Connection, bulan: int, tahun: int, region: str) -> tuple[str, str, int]:
    urut = (c.execute("SELECT MAX(urut) FROM agreement_surat WHERE bulan=? AND tahun=?",
                      (bulan, tahun)).fetchone()[0] or 0) + 1
    nomor = f"{urut:03d}/Region {region}/AKG-MKT/{BULAN_PENDEK[bulan]}/{tahun}"
    return nomor, f"BRD-{urut:04d}", urut


def _isi_surat(doc: Document, toko: dict, nomor: str, register_id: str,
               tanggal: date, urut: int, bulan: int, tahun: int) -> None:
    region = str(toko.get("region_canonical") or toko.get("region") or "A")
    area = str(toko.get("region") or toko.get("region_canonical") or region)
    terminal = str(toko.get("sale_org_terminal") or "-")
    nama = str(toko.get("store_name") or "")
    alamat = str(toko.get("address") or "")
    telepon = str(toko.get("phone") or "")

    p = doc.paragraphs[1]
    p.runs[0].text = f"{urut:03d}"
    p.runs[4].text = region
    p.runs[6].text = f"AKG-MKT/{BULAN_PENDEK[bulan]}"
    p.runs[8].text = str(tahun)

    doc.paragraphs[2].runs[7].text = area
    doc.paragraphs[3].runs[2].text = ""
    doc.paragraphs[3].runs[8].text = region
    doc.paragraphs[4].runs[6].text = terminal

    p5 = doc.paragraphs[5]
    p5.runs[6].text = register_id
    p5.runs[10].text = f" {HARI[tanggal.weekday()]} {tanggal.day} {BULAN[tanggal.month]} {tanggal.year}"

    p11 = doc.paragraphs[11]
    p11.runs[10].text = nama
    p11.runs[22].text = alamat
    p11.runs[22].bold = False
    p11.runs[29].text = telepon or "________________________________"

    # tambah baris Store Code setelah blok PIHAK KEDUA
    baru = doc.paragraphs[12].insert_paragraph_before()
    r1 = baru.add_run("Store Code")
    r1.font.name = "Times New Roman"; r1.font.size = Pt(12)
    r2 = baru.add_run("\t\t\t: ")
    r2.font.name = "Times New Roman"; r2.font.size = Pt(12)
    r3 = baru.add_run(str(toko.get("store_code") or ""))
    r3.bold = True
    r3.font.name = "Times New Roman"; r3.font.size = Pt(12)

    # tanda tangan PIHAK KEDUA
    tabel = doc.tables[0]
    sel = tabel.rows[4].cells[1]
    par = sel.paragraphs[0]
    if len(par.runs) >= 4:
        par.runs[3].text = nama
    else:
        sel.text = nama




def _rapikan(doc: Document) -> None:
    """Rapikan alignment, spasi, dan pemisahan halaman agar pasal tidak terpotong."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.enum.text import WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph

    for i, par in enumerate(doc.paragraphs):
        pf = par.paragraph_format
        teks = par.text.strip()
        pf.widow_control = True
        pf.line_spacing = 1.15

        if i in (0, 1):
            pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pf.space_before = Pt(0)
            pf.space_after = Pt(6)
            pf.line_spacing = 1.0
            continue

        if teks.startswith("PASAL "):
            pf.space_before = Pt(14)
            pf.space_after = Pt(6)
            pf.keep_with_next = True
            pf.line_spacing = 1.0
            for run in par.runs:
                run.bold = True
            continue

        if re.match(r"^\d+\.\d+", teks):
            pf.space_before = Pt(6)
            pf.space_after = Pt(3)
            pf.keep_with_next = True
            continue

        pf.space_after = Pt(4)
        pf.keep_together = True

    # blok tanda tangan & tabel aset tidak boleh terpotong antar halaman
    if len(doc.tables) >= 2:
        for tabel in (doc.tables[0], doc.tables[1]):
            for row in tabel.rows:
                trPr = row._tr.get_or_add_trPr()
                if trPr.find(qn("w:cantSplit")) is None:
                    trPr.append(OxmlElement("w:cantSplit"))
        for row in doc.tables[0].rows[:-1]:
            for cell in row.cells:
                for par in cell.paragraphs:
                    par.paragraph_format.keep_with_next = True

        # header tabel aset diulang bila tabel panjang
        trPr = doc.tables[1].rows[0]._tr.get_or_add_trPr()
        if trPr.find(qn("w:tblHeader")) is None:
            trPr.append(OxmlElement("w:tblHeader"))

        # tabel aset: tinggi baris ringkas + jaga tetap satu blok
        from docx.enum.table import WD_ROW_HEIGHT_RULE
        from docx.shared import Cm

        for row in doc.tables[1].rows:
            row.height = Cm(1.15)
            row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
        for row in doc.tables[1].rows[:-1]:
            for cell in row.cells:
                for par in cell.paragraphs:
                    par.paragraph_format.keep_with_next = True

    # tanda tangan + materai mulai halaman baru agar tidak terbelah
    for par in doc.paragraphs:
        if par.text.strip().startswith("DEMIKIAN"):
            par.paragraph_format.page_break_before = True
            break


def buat_surat(toko: dict, tanggal: date) -> dict:
    c = conn()
    nomor, register_id, urut = _nomor(c, tanggal.month, tanggal.year,
                                      str(toko.get("region_canonical") or toko.get("region") or "A"))
    doc = Document(TEMPLATE)
    _isi_surat(doc, toko, nomor, register_id, tanggal, urut,
               tanggal.month, tanggal.year)
    _rapikan(doc)
    buf = io.BytesIO()
    doc.save(buf)
    isi = buf.getvalue()

    folder = OUT / str(tanggal.year) / f"{tanggal.month:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    nama_toko = re.sub(r'[\\/:*?"<>|]+', " ", str(toko.get("store_name") or "Toko")).strip()[:70]
    nama_file = f"Agreement Asset Branding _{nama_toko}_{BULAN_PENDEK[tanggal.month]}_{tanggal.year}_{urut:03d}.docx"
    path = folder / nama_file
    path.write_bytes(isi)

    rel = str(path.relative_to(BASE)).replace("\\", "/")
    c.execute("""INSERT INTO agreement_surat (store_code, store_name, nomor, register_id,
                 tanggal, bulan, tahun, file, dibuat, urut) VALUES (?,?,?,?,?,?,?,?,?,?)""",
              (toko["store_code"], toko.get("store_name"), nomor, register_id,
               tanggal.isoformat(), tanggal.month, tanggal.year, rel,
               datetime.now().isoformat(timespec="seconds"), urut))
    c.commit()
    c.close()
    return {"store_code": toko["store_code"], "store_name": toko.get("store_name"),
            "nomor": nomor, "register_id": register_id, "file": rel, "isi": isi}


def generate(kode: list[str], tanggal: str = "") -> dict:
    tgl = date.fromisoformat(tanggal) if tanggal else date.today()
    c = conn()
    rows = []
    for k in kode:
        r = c.execute("SELECT * FROM toko WHERE store_code=?", (k,)).fetchone()
        if r:
            rows.append(dict(r))
    c.close()
    if not rows:
        raise ValueError("Tidak ada toko yang valid.")

    hasil = []
    dilewati = []
    cek = conn()
    for t in rows:
        sudah = cek.execute("SELECT nomor FROM agreement_surat WHERE store_code=? ORDER BY id DESC LIMIT 1",
                            (t["store_code"],)).fetchone()
        if sudah:
            dilewati.append({"store_code": t["store_code"], "store_name": t.get("store_name"),
                             "nomor": sudah["nomor"]})
            continue
        hasil.append(buat_surat(t, tgl))
    cek.close()

    if not hasil:
        raise ValueError("Semua toko yang dipilih sudah memiliki surat agreement.")

    nama_zip = f"agreement_{tgl.isoformat()}_{datetime.now().strftime('%H%M%S')}.zip"
    zip_path = OUT / nama_zip
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for h in hasil:
            z.writestr(Path(h["file"]).name, h["isi"])
    return {"ok": True, "jumlah": len(hasil), "dilewati": dilewati,
            "file": str(zip_path.relative_to(BASE)).replace("\\", "/"),
            "surat": [{k: v for k, v in h.items() if k != "isi"} for h in hasil]}


def riwayat(limit: int = 50) -> list[dict]:
    c = conn()
    rows = [dict(r) for r in c.execute("""SELECT * FROM agreement_surat
                                          ORDER BY id DESC LIMIT ?""", (limit,))]
    c.close()
    return rows


def hapus_riwayat(ids: list[int] | None = None, semua: bool = False) -> dict:
    c = conn()
    if semua:
        rows = c.execute("SELECT id, file FROM agreement_surat").fetchall()
    else:
        ids = [int(x) for x in (ids or [])]
        if not ids:
            c.close()
            return {"ok": False, "error": "Tidak ada surat yang dipilih."}
        tanda = ",".join("?" for _ in ids)
        rows = c.execute(f"SELECT id, file FROM agreement_surat WHERE id IN ({tanda})", ids).fetchall()

    root = OUT.resolve()
    dihapus_file = 0
    for r in rows:
        path = (BASE / str(r["file"] or "")).resolve()
        if root in path.parents and path.is_file():
            try:
                path.unlink()
                dihapus_file += 1
            except OSError:
                pass
    if semua:
        c.execute("DELETE FROM agreement_surat")
    else:
        tanda = ",".join("?" for _ in rows)
        if rows:
            c.execute(f"DELETE FROM agreement_surat WHERE id IN ({tanda})", [r["id"] for r in rows])
    c.commit()
    c.close()
    return {"ok": True, "jumlah": len(rows), "file": dihapus_file}

