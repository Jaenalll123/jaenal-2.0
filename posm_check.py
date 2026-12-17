"""POSM Submit Checking: standar planogram per tipe toko + review AI + anotasi."""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import agent
import vision

BASE = Path(__file__).resolve().parent
DB = BASE / "data" / "brandstore.db"
ASISTEN_DB = BASE / "data" / "aset_branding.db"
STANDAR_C01 = BASE / "standar" / "c01" / "standar_planogram.json"

TIPE_LABEL = {
    "realme_store": "Realme Store / Experience Store",
    "sis_35": "SIS 3.5",
    "sis_30": "SIS 3.0",
    "erafone": "Erafone",
    "no_counter": "No Counter / Tanpa Konter",
}


def conn() -> sqlite3.Connection:
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    return c


def init(c: sqlite3.Connection) -> None:
    c.executescript("""
    CREATE TABLE IF NOT EXISTS posm_standar (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        produk TEXT, tipe TEXT, judul TEXT, versi TEXT,
        material_json TEXT, gambar TEXT, aktif INTEGER DEFAULT 1,
        dibuat TEXT, diperbarui TEXT,
        UNIQUE (produk, tipe)
    );
    CREATE TABLE IF NOT EXISTS posm_cek (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        store_code TEXT, tipe TEXT, skor REAL, items_json TEXT, foto_json TEXT,
        pemeriksa TEXT, tanggal TEXT, catatan TEXT, dibuat TEXT
    );
    CREATE TABLE IF NOT EXISTS posm_contoh (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        material TEXT, path TEXT, produk TEXT, dibuat TEXT
    );
    CREATE TABLE IF NOT EXISTS posm_ref (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        produk TEXT, tipe TEXT, path TEXT, urutan INTEGER,
        dibuat TEXT
    );
    CREATE TABLE IF NOT EXISTS posm_hlm (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        produk TEXT, tipe TEXT, hal INTEGER, nama TEXT, path TEXT, teks TEXT,
        dibuat TEXT
    );
    CREATE TABLE IF NOT EXISTS posm_gambar (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        produk TEXT, tipe TEXT, nama TEXT, path TEXT, urutan INTEGER, teks TEXT,
        dibuat TEXT
    );
    CREATE TABLE IF NOT EXISTS posm_aktif (
        produk TEXT PRIMARY KEY, diperbarui TEXT
    );
    """)


def seed() -> None:
    c = conn()
    init(c)
    ada = c.execute("SELECT COUNT(*) FROM posm_standar").fetchone()[0]
    if ada:
        c.close()
        return
    data = json.loads(STANDAR_C01.read_text(encoding="utf-8"))
    for tipe, info in (data.get("per_tipe_toko") or {}).items():
        c.execute("""INSERT INTO posm_standar (produk, tipe, judul, versi, material_json, gambar, aktif, dibuat, diperbarui)
                     VALUES (?,?,?,?,?,?,1,?,?)""",
                  ("C01", tipe, data.get("judul", "Planogram"), data.get("versi", ""),
                   json.dumps(info.get("material") or [], ensure_ascii=False), "",
                   datetime.now().isoformat(timespec="seconds"),
                   datetime.now().isoformat(timespec="seconds")))
    c.execute("INSERT OR REPLACE INTO posm_aktif VALUES (?,?)",
              ("C01", datetime.now().isoformat(timespec="seconds")))
    c.commit()
    c.close()


def daftar() -> dict:
    c = conn()
    init(c)
    aktif = c.execute("SELECT produk FROM posm_aktif ORDER BY diperbarui DESC LIMIT 1").fetchone()
    produk_aktif = aktif["produk"] if aktif else "C01"
    rows = [dict(r) for r in c.execute(
        "SELECT id, produk, tipe, judul, versi, gambar, aktif FROM posm_standar ORDER BY produk, tipe")]
    c.close()
    return {"produk_aktif": produk_aktif, "tipe": TIPE_LABEL, "standar": rows}


def standar_aktif(tipe: str, produk: str | None = None) -> dict:
    c = conn()
    init(c)
    aktif = c.execute("SELECT produk FROM posm_aktif ORDER BY diperbarui DESC LIMIT 1").fetchone()
    produk = (produk or (aktif["produk"] if aktif else "C01")).upper()
    row = c.execute("SELECT * FROM posm_standar WHERE produk=? AND tipe=?", (produk, tipe)).fetchone()
    if not row:
        row = c.execute("SELECT * FROM posm_standar WHERE tipe=? ORDER BY id DESC LIMIT 1", (tipe,)).fetchone()
    c.close()
    if not row:
        return {"ok": False, "error": "Standar untuk tipe ini belum ada."}
    d = dict(row)
    d["material"] = json.loads(d.pop("material_json") or "[]")
    d["label_tipe"] = TIPE_LABEL.get(tipe, tipe)
    d["ref"] = ref_untuk(d["produk"], tipe)
    d["ok"] = True
    return d


def simpan_standar(payload: dict) -> dict:
    c = conn()
    init(c)
    produk = str(payload.get("produk") or "").strip().upper()
    tipe = str(payload.get("tipe") or "").strip()
    material = [m.strip() for m in (payload.get("material") or []) if str(m).strip()]
    if not produk or not tipe:
        c.close()
        return {"ok": False, "error": "Produk dan tipe wajib diisi."}
    c.execute("""INSERT INTO posm_standar (produk, tipe, judul, versi, material_json, gambar, aktif, dibuat, diperbarui)
                 VALUES (?,?,?,?,?,?,1,?,?)
                 ON CONFLICT(produk, tipe) DO UPDATE SET
                   judul=excluded.judul, versi=excluded.versi, material_json=excluded.material_json,
                   gambar=excluded.gambar, diperbarui=excluded.diperbarui""",
              (produk, tipe, payload.get("judul") or f"Planogram {produk}",
               payload.get("versi") or "", json.dumps(material, ensure_ascii=False),
               payload.get("gambar") or "",
               datetime.now().isoformat(timespec="seconds"),
               datetime.now().isoformat(timespec="seconds")))
    if payload.get("aktifkan"):
        c.execute("INSERT OR REPLACE INTO posm_aktif VALUES (?,?)",
                  (produk, datetime.now().isoformat(timespec="seconds")))
        c.execute("UPDATE posm_standar SET aktif = CASE WHEN produk=? THEN 1 ELSE 0 END", (produk,))
    c.commit()
    c.close()
    return {"ok": True, "produk": produk}


SYSTEM = """Anda auditor display retail realme yang teliti.

Tugas: periksa foto display terhadap standar planogram yang diberikan.

DEFINISI MATERIAL (pakai ini untuk membedakan):
- KT Board: papan besar berdiri (ukuran A2/A1), gambar poster penuh, tinggi biasanya > 40 cm, diletakkan di lantai atau menempel di kaca/meja.
- Tentcard: kartu lipat KECIL (A4/A5) di atas meja/kaca, biasanya dua sisi, tinggi < 25 cm, berisi harga/spesifikasi.
- Poster: lembaran cetak yang ditempel/digantung, bukan papan berdiri.
- Baloon: balon kuning realme (dekorasi).
- Dummy Box: kotak produk realme (kosong/display) yang dipajang di rak atau meja.
- LED Poster: panel/layar menyala.
- Product Highlighter / New Product Stand: display berdiri kecil untuk produk baru.
- Props: properti dekoratif (bunga, angka, papan nama, dsb).

CARA MEMERIKSA:
- Scan SELURUH foto: meja depan, rak kaca, dinding, lantai, sisi kiri/kanan. Jangan hanya area tengah.
- Beberapa foto = satu display dari sudut berbeda; gunakan bukti dari foto mana pun.
- Jika material terlihat tetapi TIDAK ada di daftar wajib, masukkan ke "temuan_tambahan".
- Jika tidak terlihat/terpotong/gelap, gunakan status "tidak_terlihat" (jangan "tidak_ada" jika ragu).
- "tidak_standar" bila material ada tetapi posisi/visual/ukuran tidak sesuai.
- Beri rekomendasi perbaikan singkat untuk yang tidak sesuai.
- Perkirakan kotak posisi pada FOTO PERTAMA (bbox 0..1: x, y, w, h).

Balas HANYA JSON:
{
 "items": [
  {"nama": "<persis daftar>", "status": "ada|tidak_standar|tidak_ada|tidak_terlihat",
   "bukti": "<maks 20 kata>", "rekomendasi": "<maks 20 kata>", "bbox": [x, y, w, h]}
 ],
 "temuan_tambahan": [
  {"nama": "<nama material>", "kategori": "POSM|POP|Outdoor|Lainnya",
   "bukti": "<posisi di foto>", "rekomendasi": "<opsional>"}
 ],
 "ringkasan": "<2-3 kalimat>"
}"""


SYSTEM_DETEKSI = """Anda pengamat display retail realme. Jangan menilai benar/salah dulu.

Tugas: daftarkan SEMUA material display realme yang terlihat di foto, apa adanya.

Untuk setiap objek sebutkan:
- nama_bebas: sebutan Anda (mis. "papan poster C01", "kartu harga kecil", "balon kuning")
- bentuk: salah satu dari "papan berdiri besar", "kartu lipat kecil", "balon", "panel menyala",
  "kotak produk", "display stand", "poster tempel", "props dekorasi", "lainnya"
- tinggi_cm: perkiraan tinggi dalam cm
- posisi: kiri/kanan/tengah + di atas meja/rak/lantai/dinding
- teks: tulisan utama yang terbaca (maks 10 kata)
- bbox: [x, y, w, h] 0..1 pada foto pertama

Scan seluruh foto: meja, rak kaca, dinding, lantai, sisi kiri dan kanan.
Jangan memasukkan material yang hanya terlihat di gambar referensi.

Balas HANYA JSON: {"objek": [ ... ]}"""

SYSTEM_KLASIFIKASI = """Anda auditor planogram realme. Anda TIDAK melihat foto; Anda hanya membaca
daftar objek yang sudah diamati petugas lapangan.

DEFINISI:
- KT Board: papan BERDIRI BESAR (A2/A1), tinggi > 40 cm, gambar poster penuh.
- Tentcard: kartu LIPAT KECIL (A4/A5), tinggi < 25 cm, di atas meja/kaca.
- Poster: lembaran tipis ditempel/digantung, bukan papan berdiri.
- Baloon: balon kuning realme.
- Dummy Box: kotak produk realme kosong/display di rak.
- LED Poster: panel menyala.
- Product Highlighter / New Product Stand: display berdiri kecil produk baru.
- Props: dekorasi (bunga, angka, papan nama).

Tugas:
1. Untuk SETIAP material wajib, tentukan status: ada / tidak_standar / tidak_ada / tidak_terlihat.
   Cocokkan berdasarkan BENTUK dominan (papan berdiri vs kartu lipat vs balon vs kotak),
   bukan hanya teks. Perkiraan tinggi_cm hanya alat bantu dan sering tidak akurat:
   JANGAN menandai "tidak_standar" hanya karena angka cm, kecuali bentuknya jelas berbeda.
2. Material yang terlihat tetapi tidak ada di daftar wajib → masukkan ke "temuan_tambahan".
3. Beri rekomendasi singkat untuk yang tidak sesuai.
4. bbox boleh diambil dari objek yang cocok.

Balas HANYA JSON:
{
 "items": [{"nama": "<persis daftar>", "status": "...", "bukti": "<maks 20 kata>",
            "rekomendasi": "<maks 20 kata>", "bbox": [x,y,w,h]}],
 "temuan_tambahan": [{"nama": "...", "kategori": "POSM|POP|Outdoor|Lainnya", "bukti": "..."}],
 "ringkasan": "<2-3 kalimat>"
}"""




def referensi_material(produk: str, tipe: str, material: list[str]) -> list[dict]:
    """Ambil contoh gambar material dari slide guideline (few-shot)."""
    c = conn()
    init(c)
    rows = c.execute("""SELECT tipe, hal, path, teks FROM posm_hlm
                        WHERE produk=? AND (tipe=? OR tipe='umum') ORDER BY hal""",
                     (produk, tipe)).fetchall()
    c.close()
    hasil = []
    for m in material:
        for c in contoh_untuk(m, 2):
            hasil.append({"material": m, "path": c["path"], "hal": "koreksi"})
        kunci = m.lower().split("(")[0].strip()
        kata = [k for k in kunci.split() if len(k) >= 4][:2]
        for r in rows:
            teks = str(r["teks"] or "").lower()
            if all(k in teks for k in kata) and len(hasil) < 6:
                path = BASE / "data" / "posm" / "standar" / produk / Path(r["path"]).name
                if path.is_file():
                    hasil.append({"material": m, "path": path, "hal": r["hal"]})
                break
    return hasil

def _deteksi_objek(a, blobs: list[bytes], refs: list[dict] | None = None) -> list[dict]:
    refs = refs or []
    teks = SYSTEM_DETEKSI
    if refs:
        teks += ("\n\nBEBERAPA GAMBAR PERTAMA ADALAH CONTOH REFERENSI MATERIAL "
                 "(bukan foto toko). Gunakan sebagai acuan bentuk. "
                 "Foto toko dimulai setelah gambar referensi terakhir.")
    teks += f"\n\nJUMLAH FOTO TOKO: {len(blobs)}."
    content = [{"type": "text", "text": teks}]
    for r in refs:
        content.append({"type": "text", "text": f"Contoh {r['material']} (slide {r['hal']}):"})
        content.append({"type": "image_url",
                        "image_url": {"url": "data:image/jpeg;base64," + vision.encode_image_bytes(r["path"].read_bytes())}})
    content.append({"type": "text", "text": "FOTO TOKO:"})
    for blob in blobs:
        content.append({"type": "image_url",
                        "image_url": {"url": "data:image/jpeg;base64," + vision.encode_image_bytes(blob)}})
    messages = [{"role": "system", "content": "Balas JSON valid."},
                {"role": "user", "content": content}]
    raw = vision.vision_call(a, messages)
    parsed = agent._extract_json(raw) or {}
    return parsed.get("objek") or parsed.get("items") or []


def _klasifikasi(a, objek: list[dict], material: list[str], std: dict) -> dict:
    teks = (f"Daftar material wajib ({std['judul']}):\n" +
            "\n".join(f"- {m}" for m in material) +
            "\n\nObjek yang terlihat di foto:\n" +
            json.dumps(objek, ensure_ascii=False)[:6000])
    messages = [{"role": "system", "content": SYSTEM_KLASIFIKASI},
                {"role": "user", "content": teks}]
    raw = vision.vision_call(a, messages)
    return agent._extract_json(raw) or {}


SYSTEM_CEK = """Anda auditor display retail realme. Periksa foto terhadap daftar material wajib.

DEFINISI:
- KT Board: papan BERDIRI BESAR (A2/A1), poster penuh, tinggi > 40 cm.
- Tentcard: kartu LIPAT KECIL (A4/A5) di atas meja, tinggi < 25 cm.
- Poster: lembaran tipis ditempel/digantung.
- Baloon: balon kuning realme.
- Dummy Box: kotak produk realme kosong/display di rak.
- LED Poster: panel menyala.
- Product Highlighter / New Product Stand: display berdiri kecil produk baru.
- Props: dekorasi.

ATURAN:
- Scan seluruh foto (meja, rak kaca, dinding, lantai, kiri/kanan).
- Untuk SETIAP material wajib isi status: ada / tidak_standar / tidak_ada / tidak_terlihat.
- Ragu → tidak_terlihat, jangan tidak_ada.
- Material terlihat di luar daftar → temuan_tambahan (mis. dummy box, poster, sticker).
- bbox 0..1 hanya jika objek jelas; jangan membuat kotak besar/asal.

Balas HANYA JSON:
{"items":[{"nama":"<persis daftar>","status":"...","bukti":"<maks 18 kata>",
 "rekomendasi":"<maks 18 kata>","bbox":[x,y,w,h]}],
 "temuan_tambahan":[{"nama":"...","kategori":"POSM|POP|Outdoor|Lainnya","bukti":"..."}],
 "ringkasan":"<2 kalimat>"}"""


def _kecilkan(blob: bytes, sisi: int = 1568) -> bytes:
    try:
        from PIL import Image
        import io
        img = Image.open(io.BytesIO(blob)).convert("RGB")
        if max(img.size) > sisi:
            img.thumbnail((sisi, sisi))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=82, optimize=True)
        return buf.getvalue()
    except Exception:
        return blob


def analisis(a: agent.Asisten, blobs: list[bytes], tipe: str, lang: str = "id") -> dict:
    if not blobs:
        raise ValueError("Tidak ada foto.")
    if len(blobs) > 8:
        raise ValueError("Maksimal 8 foto.")
    std = standar_aktif(tipe)
    if not std.get("ok"):
        raise ValueError(std.get("error") or "Standar tidak ditemukan.")
    material = std["material"]

    bahasa = {"en": "English", "zh": "Mandarin Chinese"}.get(lang)
    arahan = (f"\nTulis semua bukti, rekomendasi, dan ringkasan dalam bahasa {bahasa}." if bahasa else "")
    teks = (f"Standar: {std['judul']} ({std['versi']}).\n"
            f"Tipe toko: {TIPE_LABEL.get(tipe, tipe)}.\n"
            f"Produk aktif: {std['produk']}.\n"
            "MATERIAL WAJIB:\n" + "\n".join(f"- {m}" for m in material) +
            f"\n\nJUMLAH FOTO: {len(blobs)}." + arahan)
    content: list[dict[str, Any]] = [{"type": "text", "text": teks}]
    for blob in blobs:
        content.append({"type": "image_url",
                        "image_url": {"url": "data:image/jpeg;base64," + vision.encode_image_bytes(_kecilkan(blob))}})
    messages = [{"role": "system", "content": SYSTEM_CEK},
                {"role": "user", "content": content}]
    raw = vision.vision_call(a, messages)
    parsed = agent._extract_json(raw) or {}
    if not parsed.get("items"):
        raise ValueError("Model tidak mengembalikan hasil yang bisa dibaca.")

    peta = {str(x.get("nama", "")).strip().lower(): x for x in parsed.get("items") or []}
    bobot = {"ada": 1.0, "tidak_standar": 0.5, "tidak_ada": 0.0, "tidak_terlihat": 0.0}
    hasil, total = [], 0.0
    for m in material:
        x = peta.get(m.lower(), {})
        status = str(x.get("status") or "tidak_terlihat").lower()
        if status not in bobot:
            status = "tidak_terlihat"
        total += bobot[status]
        bbox = x.get("bbox")
        if not (isinstance(bbox, list) and len(bbox) == 4):
            bbox = None
        rekom = str(x.get("rekomendasi") or "").strip()
        if not rekom and status != "ada":
            rekom = f"Pasang {m} sesuai standar dan pastikan terlihat jelas dari depan toko."
        hasil.append({"nama": m, "status": status,
                      "bukti": str(x.get("bukti") or "")[:140],
                      "rekomendasi": rekom[:180], "bbox": bbox})

    sudah = {x["nama"].lower() for x in hasil}
    tambahan = []
    for t in parsed.get("temuan_tambahan") or []:
        nama = str(t.get("nama") or "").strip()
        if not nama or nama.lower() in sudah:
            continue
        sudah.add(nama.lower())
        tambahan.append({"nama": nama, "kategori": str(t.get("kategori") or "Lainnya"),
                         "status": "ada", "tambahan": True, "wajib": False,
                         "bukti": str(t.get("bukti") or "")[:140],
                         "rekomendasi": "", "bbox": None})
    hasil.extend(tambahan)

    skor = round(total / len(material) * 100, 1) if material else 0
    return {"ok": True, "produk": std["produk"], "tipe": tipe,
            "tipe_label": TIPE_LABEL.get(tipe, tipe), "judul": std["judul"],
            "skor": skor, "items": hasil, "temuan_tambahan": tambahan,
            "ringkasan": str(parsed.get("ringkasan") or "").strip(),
            "jumlah_foto": len(blobs)}


if __name__ == "__main__":
    seed()
    print(daftar())


KEY_TIPE = (
    ("ERAFONE", "erafone"),
    ("SIS 3.5", "sis_35"), ("SIS 3.0", "sis_30"),
    ("REALME STORE", "realme_store"), ("EXPERIENCE STORE", "realme_store"),
    ("BRAND STORE", "realme_store"),
    ("NO COUNTER", "no_counter"), ("TANPA KONTER", "no_counter"),
)


def _tipe_semua(teks: str) -> list[str]:
    t = (teks or "").upper()
    hasil = []
    for kunci, tipe in KEY_TIPE:
        if kunci in t and tipe not in hasil:
            hasil.append(tipe)
    return hasil or ["umum"]


def _tipe_dari_teks(teks: str) -> str:
    t = (teks or "").upper()
    for kunci, tipe in KEY_TIPE:
        if kunci in t:
            return tipe
    return "umum"


def ekstrak_pptx(path: Path, produk: str) -> dict:
    """Ambil gambar per slide dari PPTX planogram."""
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    produk = (produk or "C01").strip().upper()
    c = conn()
    init(c)
    c.execute("DELETE FROM posm_gambar WHERE produk=?", (produk,))
    folder = BASE / "data" / "posm" / "standar" / produk
    folder.mkdir(parents=True, exist_ok=True)

    prs = Presentation(str(path))
    jumlah = 0
    for no, slide in enumerate(prs.slides, 1):
        teks = " | ".join(sh.text_frame.text.replace("\n", " ")
                          for sh in slide.shapes if sh.has_text_frame and sh.text_frame.text.strip())
        tipe = _tipe_dari_teks(teks)
        urut = 0
        for sh in slide.shapes:
            if sh.shape_type != MSO_SHAPE_TYPE.PICTURE:
                continue
            try:
                img = sh.image
                ext = img.ext or "png"
                urut += 1
                nama = f"s{no:02d}_{urut}.{ext}"
                (folder / nama).write_bytes(img.blob)
                c.execute("""INSERT INTO posm_gambar (produk, tipe, nama, path, urutan, teks, dibuat)
                             VALUES (?,?,?,?,?,?,?)""",
                          (produk, tipe, f"Slide {no}", f"/posm-gambar/{produk}/{nama}", jumlah,
                           teks[:300], datetime.now().isoformat(timespec="seconds")))
                jumlah += 1
            except Exception:
                continue
    c.commit()
    c.close()
    return {"ok": True, "produk": produk, "gambar": jumlah}


def gambar_untuk(produk: str, tipe: str) -> list[dict]:
    c = conn()
    init(c)
    rows = c.execute("""SELECT tipe, nama, path, urutan, teks FROM posm_gambar
                        WHERE produk=? AND (tipe=? OR tipe='umum')
                        ORDER BY CASE WHEN tipe='umum' THEN 1 ELSE 0 END, urutan""",
                     (produk, tipe)).fetchall()
    c.close()
    return [dict(r) for r in rows]


import os
import shutil
import subprocess
import tempfile


def _kit_paths() -> tuple[str, str] | None:
    node = os.environ.get("LIBREOFFICE_KIT_NODE") or shutil.which("node")
    cli = os.environ.get("LIBREOFFICE_KIT_CLI")
    if not cli:
        kandidat = [
            Path(r"D:\INSTALLER ENGINE ON D\deppseek\resources\app.asar.unpacked\dsh\node_modules\@deepseek-ai\libreoffice-kit\lib\cli.js"),
        ]
        for c in kandidat:
            if c.is_file():
                cli = str(c)
                break
    if not node:
        for c in [Path(r"C:\Users\dimas\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\node\bin\node.exe")]:
            if c.is_file():
                node = str(c)
                break
    if node and cli and Path(cli).is_file():
        return node, cli
    return None


def _teks_slide_pptx(path: Path) -> list[str]:
    try:
        from pptx import Presentation
        prs = Presentation(str(path))
        return [" | ".join(sh.text_frame.text.replace("\n", " ")
                           for sh in sl.shapes if sh.has_text_frame and sh.text_frame.text.strip())[:500]
                for sl in prs.slides]
    except Exception:
        return []


def render_hlm(path: Path, produk: str, tipe_paksa: str = "") -> dict:
    """Render setiap halaman slide (PPT/PPTX/PDF) menjadi PNG, lalu simpan per tipe."""
    produk = (produk or "C01").strip().upper()
    kit = _kit_paths()
    if not kit:
        raise ValueError("Renderer slide tidak tersedia (LibreOffice Kit tidak ditemukan).")
    node, cli = kit
    folder = BASE / "data" / "posm" / "standar" / produk
    folder.mkdir(parents=True, exist_ok=True)
    for f in folder.glob("slide-*.png"):
        f.unlink(missing_ok=True)

    dasar_tmp = BASE / "data" / "_tmp"
    dasar_tmp.mkdir(parents=True, exist_ok=True)
    import uuid
    out = dasar_tmp / ("render-" + uuid.uuid4().hex[:10])
    env = dict(os.environ, TMP=str(dasar_tmp), TEMP=str(dasar_tmp))
    try:
        paket = str(Path(cli).resolve().parents[1])
        skrip = BASE / "deploy" / "render_slides.js"
        env["LO_KIT_PATH"] = paket
        if skrip.is_file():
            proc = subprocess.run([node, str(skrip), str(path), str(out), "110"],
                                  capture_output=True, text=True, encoding="utf-8", env=env, timeout=900)
        else:
            proc = subprocess.run([node, cli, "render", "--input", str(path),
                                   "--output-dir", str(out), "--pages", "all", "--dpi", "110"],
                                  capture_output=True, text=True, encoding="utf-8", env=env, timeout=900)
        if proc.returncode != 0:
            raise ValueError((proc.stderr or proc.stdout or "gagal render")[:300])
        pngs = sorted(out.glob("page-*.png"))
        if not pngs:
            raise ValueError("Tidak ada halaman yang dihasilkan.")

        teks = _teks_slide_pptx(path) if path.suffix.lower() in (".pptx", ".ppt") else []
        c = conn()
        init(c)
        c.execute("DELETE FROM posm_hlm WHERE produk=?", (produk,))

        # segment awal dari nama file (mis. "REALME STORE-C01 ..." → realme_store)
        segmen = tipe_paksa or _tipe_dari_teks(path.stem) or "umum"
        for i, png in enumerate(pngs, 1):
            nama = f"slide-{i:02d}-{int(datetime.now().timestamp())}.png"
            shutil.copyfile(png, folder / nama)
            isi = teks[i - 1] if i - 1 < len(teks) else ""
            judul = isi[:110]
            eksplisit = _tipe_dari_teks(judul)
            if eksplisit and eksplisit != "umum":
                segmen = eksplisit
            tipe = segmen if segmen != "umum" else (eksplisit or "umum")
            c.execute("""INSERT INTO posm_hlm (produk, tipe, hal, nama, path, teks, dibuat)
                         VALUES (?,?,?,?,?,?,?)""",
                      (produk, tipe, i, f"Slide {i}", f"/posm-gambar/{produk}/{nama}",
                       isi, datetime.now().isoformat(timespec="seconds")))
        c.commit()
        c.close()
        return {"ok": True, "produk": produk, "halaman": len(pngs)}
    finally:
        shutil.rmtree(out, ignore_errors=True)


def hlm_untuk(produk: str, tipe: str) -> list[dict]:
    c = conn()
    init(c)
    rows = c.execute("""SELECT tipe, hal, nama, path, teks FROM posm_hlm
                        WHERE produk=? AND (tipe=? OR tipe='umum') ORDER BY hal""",
                     (produk, tipe)).fetchall()
    c.close()
    return [dict(r) for r in rows]


def unggah_planogram(path: Path, produk: str, tipe: str = "") -> dict:
    ext = path.suffix.lower()
    if ext not in (".pptx", ".ppt", ".pdf"):
        raise ValueError("Format harus PPT, PPTX, atau PDF.")
    hasil = render_hlm(path, produk, tipe)
    teks = _teks_slide_pptx(path) if ext in (".pptx", ".ppt") else []
    material = ekstrak_material(path, teks or None)
    hasil["material_auto"] = material
    # otomatis buat/perbarui standar untuk tipe yang dipilih
    if tipe and material:
        c = conn()
        init(c)
        judul = path.stem.replace("_", " ").strip()
        c.execute("""INSERT INTO posm_standar (produk, tipe, judul, versi, material_json, gambar, aktif, dibuat, diperbarui)
                     VALUES (?,?,?,?,?,?,1,?,?)
                     ON CONFLICT(produk, tipe) DO UPDATE SET
                       material_json=excluded.material_json, judul=excluded.judul,
                       diperbarui=excluded.diperbarui""",
                  (hasil["produk"], tipe, judul, "", json.dumps(material, ensure_ascii=False), "",
                   datetime.now().isoformat(timespec="seconds"),
                   datetime.now().isoformat(timespec="seconds")))
        c.commit()
        c.close()
        hasil["standar_diperbarui"] = True
    return hasil


def hlm_produk(produk: str) -> list[dict]:
    c = conn()
    init(c)
    rows = c.execute("""SELECT hal, tipe, nama, path, teks FROM posm_hlm
                        WHERE produk=? ORDER BY hal""", ((produk or "C01").upper(),)).fetchall()
    c.close()
    return [dict(r) for r in rows]


def simpan_tipe_hlm(produk: str, items: list[dict]) -> dict:
    c = conn()
    init(c)
    produk = (produk or "C01").upper()
    n = 0
    for it in items or []:
        try:
            hal = int(it.get("hal"))
        except (TypeError, ValueError):
            continue
        tipe = str(it.get("tipe") or "umum").strip()
        c.execute("UPDATE posm_hlm SET tipe=? WHERE produk=? AND hal=?", (tipe, produk, hal))
        n += 1
    c.commit()
    c.close()
    return {"ok": True, "diperbarui": n}


def ref_untuk(produk: str, tipe: str) -> list[dict]:
    c = conn()
    init(c)
    rows = c.execute("""SELECT path, urutan FROM posm_ref
                        WHERE produk=? AND tipe=? ORDER BY urutan""",
                     ((produk or "C01").upper(), tipe)).fetchall()
    c.close()
    return [dict(r) for r in rows]


def simpan_ref(produk: str, tipe: str, gambar: list[str] | None) -> list[dict]:
    produk = (produk or "C01").upper()
    if not gambar:
        return ref_untuk(produk, tipe)
    c = conn()
    init(c)
    c.execute("DELETE FROM posm_ref WHERE produk=? AND tipe=?", (produk, tipe))
    folder = BASE / "data" / "posm" / "ref"
    folder.mkdir(parents=True, exist_ok=True)
    hasil = []
    for i, data in enumerate(gambar[:8], 1):
        try:
            blob = vision.decode_data_url(str(data))
        except Exception:
            continue
        ext = "png" if "image/png" in str(data)[:40] else "jpg"
        nama = f"{re.sub(r'[^A-Za-z0-9_-]+', '_', produk)}_{re.sub(r'[^A-Za-z0-9_-]+', '_', tipe)}_{i}.{ext}"
        (folder / nama).write_bytes(blob)
        path = f"/posm-gambar/ref/{nama}"
        c.execute("INSERT INTO posm_ref (produk, tipe, path, urutan, dibuat) VALUES (?,?,?,?,?)",
                  (produk, tipe, path, i, datetime.now().isoformat(timespec="seconds")))
        hasil.append({"path": path, "urutan": i})
    c.commit()
    c.close()
    return hasil


def hapus_standar(produk: str, tipe: str) -> dict:
    c = conn()
    init(c)
    c.execute("DELETE FROM posm_standar WHERE produk=? AND tipe=?", (produk.upper(), tipe))
    c.execute("DELETE FROM posm_ref WHERE produk=? AND tipe=?", (produk.upper(), tipe))
    c.execute("DELETE FROM posm_hlm WHERE produk=? AND tipe=?", (produk.upper(), tipe))
    c.commit()
    c.close()
    return {"ok": True}


def set_aktif_standar(produk: str, tipe: str, aktif: bool) -> dict:
    c = conn()
    init(c)
    c.execute("UPDATE posm_standar SET aktif=? WHERE produk=? AND tipe=?",
              (1 if aktif else 0, produk.upper(), tipe))
    c.commit()
    c.close()
    return {"ok": True, "aktif": bool(aktif)}


KATA_MATERIAL = (
    "poster", "tentcard", "tent card", "baloon", "balloon", "lightbox", "light box",
    "led", "kt board", "brosur", "brochure", "dummy", "stand", "props", "prop",
    "highlighter", "price card", "pricecard", "showcase", "demotable", "demo table",
    "sticker", "banner", "flag", "hanging", "neonbox", "neon box", "billboard",
    "infoboard", "acrylic", "dock", "spanduk", "easel", "backstand", "human stand",
    "poster", "wobbler", "standee", "gantungan",
)


KANONIK = (
    ("kt board", "KT Board"), ("hanging flag", "Hanging Flag"), ("banner", "Banner"),
    ("spanduk", "Banner"), ("infoboard", "Infoboard"), ("highlighter", "Product Highlighter"),
    ("price card", "Price Card"), ("pricecard", "Price Card"), ("dummy", "Dummy Box"),
    ("brochure", "Brosur"), ("brosur", "Brosur"), ("tentcard", "Tentcard"),
    ("tent card", "Tentcard"), ("poster", "Poster"), ("baloon", "Baloon"),
    ("balloon", "Baloon"), ("lightbox", "Lightbox"), ("light box", "Lightbox"),
    ("led", "LED Poster"), ("demotable", "Demotable"), ("demo table", "Demotable"),
    ("showcase", "Showcase"), ("sticker", "Sticker"), ("neonbox", "Neonbox/Billboard"),
    ("neon box", "Neonbox/Billboard"), ("billboard", "Neonbox/Billboard"),
    ("acrylic", "Acrylic"), ("dock", "Phone Docking"), ("props", "Props"),
    ("prop", "Props"), ("stand", "New Product Stand"), ("flag", "Hanging Flag"),
    ("wobbler", "Wobbler"), ("standee", "Standee"),
    ("kotak produk", "Dummy Box"), ("dummy", "Dummy Box"),
    ("papan", "KT Board"), ("panel depan", "Poster"),
)

SKIP_LINE = ("note:", "catatan", "guideline", "tidak perlu", "desktop display", "design from",
             "http", "www", "ukuran", "台", "的指南")


def _kandidat_material(teks: str) -> list[str]:
    pecah = re.split(r"[|\n•●▪]+|\s{2,}", teks or "")
    hasil, dilihat = [], set()
    for x in pecah:
        x = re.sub(r"\s+", " ", x).strip(" -–—:;,.()[]")
        if not (2 <= len(x) <= 100):
            continue
        rendah = x.lower()
        if any(b in rendah for b in SKIP_LINE):
            continue
        for kunci, label in KANONIK:
            if kunci in rendah and label.lower() not in dilihat:
                dilihat.add(label.lower())
                hasil.append(label)
    return hasil


def ekstrak_material(path: Path, teks_slide: list[str] | None = None) -> list[str]:
    """Ambil daftar material dari teks slide PPT/PPTX/PDF."""
    if teks_slide is None:
        if path.suffix.lower() in (".pptx", ".ppt"):
            teks_slide = _teks_slide_pptx(path)
        elif path.suffix.lower() == ".pdf":
            try:
                import pdf_teks
                isi = pdf_teks.ekstrak_teks(path.read_bytes())
                teks_slide = [isi]
            except Exception:
                teks_slide = []
        else:
            teks_slide = []
    hasil, dilihat = [], set()
    for t in teks_slide:
        for m in _kandidat_material(t):
            k = m.lower()
            if k not in dilihat:
                dilihat.add(k)
                hasil.append(m)
    return hasil[:25]


def contoh_untuk(material: str, limit: int = 3) -> list[dict]:
    c = conn()
    init(c)
    rows = c.execute("""SELECT material, path FROM posm_contoh
                        WHERE LOWER(material)=LOWER(?) ORDER BY id DESC LIMIT ?""",
                     (material, limit)).fetchall()
    c.close()
    hasil = []
    for r in rows:
        path = BASE / r["path"].lstrip("/")
        if path.is_file():
            hasil.append({"material": r["material"], "path": path})
    return hasil


def simpan_koreksi(payload: dict, foto_data: str = "") -> dict:
    """Simpan koreksi user + potong contoh material untuk pembelajaran."""
    kode = str(payload.get("store_code") or "").upper()
    tipe = str(payload.get("tipe") or "realme_store")
    items = payload.get("items") or []
    std = standar_aktif(tipe)
    produk = std.get("produk") or "C01"

    simpan_hasil({"store_code": kode, "tipe": tipe, "skor": payload.get("skor") or 0,
                  "items": items, "pemeriksa": payload.get("pemeriksa") or "Koreksi",
                  "tanggal": payload.get("tanggal"), "catatan": "koreksi manual"}, [])
    c = conn()
    init(c)
    baru = 0
    if foto_data and items:
        try:
            from PIL import Image
            import io
            blob = vision.decode_data_url(foto_data)
            img = Image.open(io.BytesIO(blob)).convert("RGB")
            w, h = img.size
            folder = BASE / "data" / "posm" / "contoh"
            folder.mkdir(parents=True, exist_ok=True)
            for it in items:
                bbox = it.get("bbox")
                if it.get("status") != "ada" or not (isinstance(bbox, list) and len(bbox) == 4):
                    continue
                x, y, bw, bh = [float(v) for v in bbox]
                if max(x, y, bw, bh) <= 1.2:
                    box = (int(x * w), int(y * h), int((x + bw) * w), int((y + bh) * h))
                    crop = img.crop(box)
                    nama = re.sub(r"[^A-Za-z0-9]+", "_", str(it.get("nama") or "material")) + f"_{int(datetime.now().timestamp())}.jpg"
                    path = folder / nama
                    crop.save(path, quality=85)
                    rel = f"data/posm/contoh/{nama}"
                    c.execute("INSERT INTO posm_contoh (material, path, produk, dibuat) VALUES (?,?,?,?)",
                              (str(it.get("nama")), rel, produk, datetime.now().isoformat(timespec="seconds")))
                    baru += 1
        except Exception:
            pass
    c.commit()
    c.close()
    return {"ok": True, "contoh_baru": baru}


def simpan_hasil(payload: dict, foto: list[str] | None = None) -> dict:
    """Simpan hasil POSM ke riwayat + audit_foto (dashboard)."""
    kode = str(payload.get("store_code") or "").strip().upper()
    tipe = str(payload.get("tipe") or "realme_store")
    items = payload.get("items") or []
    skor = float(payload.get("skor") or 0)
    foto = foto or []
    c = conn()
    init(c)
    c.execute("""INSERT INTO posm_cek (store_code, tipe, skor, items_json, foto_json,
                                        pemeriksa, tanggal, catatan, dibuat)
                 VALUES (?,?,?,?,?,?,?,?,?)""",
              (kode or "AREA", tipe, skor, json.dumps(items, ensure_ascii=False),
               json.dumps(foto, ensure_ascii=False), str(payload.get("pemeriksa") or ""),
               str(payload.get("tanggal") or datetime.now().date().isoformat()),
               str(payload.get("catatan") or ""), datetime.now().isoformat(timespec="seconds")))
    rid = c.execute("SELECT last_insert_rowid()").fetchone()[0]
    c.commit()
    c.close()

    # integrasi dashboard audit
    status = "sesuai" if skor >= 85 else ("perlu_perbaikan" if skor >= 60 else "tidak_sesuai")
    kurang = [x.get("nama") for x in items if str(x.get("status")) in ("tidak_ada", "tidak_standar", "tidak_terlihat")]
    try:
        a = sqlite3.connect(ASISTEN_DB)
        a.execute("""INSERT INTO audit_foto (foto, tipe_toko, skor, status, temuan, ringkasan, model, dibuat, store_code)
                     VALUES (?,?,?,?,?,?,?,?,?)""",
                  (foto[0] if foto else "", tipe, skor, status,
                   ", ".join(kurang)[:300], str(payload.get("catatan") or "")[:300],
                   "posm-ai", datetime.now().isoformat(timespec="seconds"), kode or "AREA"))
        a.commit()
        a.close()
    except sqlite3.Error:
        pass
    return {"ok": True, "id": rid}


def riwayat(store: str = "", limit: int = 20) -> list[dict]:
    c = conn()
    init(c)
    sql = "SELECT * FROM posm_cek"
    args: list = []
    if store:
        sql += " WHERE store_code LIKE ?"
        args.append(f"%{store.upper()}%")
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(max(1, min(100, limit)))
    rows = []
    for r in c.execute(sql, args):
        d = dict(r)
        d["items"] = json.loads(d.pop("items_json") or "[]")
        d["foto"] = json.loads(d.pop("foto_json") or "[]")
        rows.append(d)
    c.close()
    return rows

def hapus_riwayat(rid: int) -> dict:
    c = conn()
    init(c)
    row = c.execute("SELECT store_code, skor, dibuat FROM posm_cek WHERE id=?", (rid,)).fetchone()
    c.execute("DELETE FROM posm_cek WHERE id=?", (rid,))
    c.commit()
    c.close()
    if row:
        try:
            a = sqlite3.connect(ASISTEN_DB)
            a.execute("DELETE FROM audit_foto WHERE model='posm-ai' AND store_code=? AND skor=? AND dibuat=?",
                      (row["store_code"], row["skor"], row["dibuat"]))
            a.commit()
            a.close()
        except sqlite3.Error:
            pass
    return {"ok": True}
