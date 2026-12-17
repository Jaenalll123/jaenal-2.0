"""Pembaca teks PDF sederhana (stdlib) untuk quotation vendor.

Mendukung PDF berbasis teks (hasil export Excel/Word). PDF hasil scan
(gambar) tidak bisa dibaca — untuk itu gunakan input manual.

Fungsi utama:
    teks = ekstrak_teks(bytes)
    data = baca_quotation(bytes, nama_file)
"""

from __future__ import annotations

import re
import zlib


def _unescape_pdf(s: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(s):
        c = s[i]
        if c == 0x5C and i + 1 < len(s):  # backslash
            n = s[i + 1]
            peta = {0x6E: b"\n", 0x72: b"\r", 0x74: b"\t", 0x62: b"\b",
                    0x66: b"\f", 0x28: b"(", 0x29: b")", 0x5C: b"\\"}
            if n in peta:
                out += peta[n]
                i += 2
                continue
            if 0x30 <= n <= 0x37:  # octal
                j = i + 1
                okt = b""
                while j < len(s) and len(okt) < 3 and 0x30 <= s[j] <= 0x37:
                    okt += bytes([s[j]])
                    j += 1
                out += bytes([int(okt, 8) & 0xFF])
                i = j
                continue
            if n in (0x0A, 0x0D):
                i += 2
                continue
            out += bytes([n])
            i += 2
            continue
        out.append(c)
        i += 1
    try:
        return out.decode("utf-8")
    except UnicodeDecodeError:
        return out.decode("latin-1", "ignore")


def _hex_bytes(hexa: bytes) -> bytes:
    bersih = re.sub(rb"\s+", b"", hexa)
    if len(bersih) % 2:
        bersih += b"0"
    try:
        return bytes.fromhex(bersih.decode("ascii"))
    except ValueError:
        return b""


def _peta_tounicode(data: bytes) -> dict[int, str]:
    """Kumpulkan pemetaan glyph -> unicode dari semua CMap ToUnicode."""
    peta: dict[int, str] = {}
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        isi = m.group(1)
        if b"FlateDecode" in data[max(0, m.start() - 400):m.start()]:
            try:
                isi = zlib.decompress(isi.rstrip(b"\r\n"))
            except zlib.error:
                continue
        if b"beginbfchar" not in isi and b"beginbfrange" not in isi:
            continue
        teks = isi.decode("latin-1", "ignore")

        for blok in re.findall(r"beginbfchar(.*?)endbfchar", teks, re.S):
            for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blok):
                try:
                    kode = int(src, 16)
                    peta[kode] = _hex_bytes(dst.encode()).decode("utf-16-be", "ignore")
                except ValueError:
                    continue

        for blok in re.findall(r"beginbfrange(.*?)endbfrange", teks, re.S):
            for lo, hi, dst in re.findall(
                    r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blok):
                try:
                    a, b = int(lo, 16), int(hi, 16)
                    dasar = _hex_bytes(dst.encode())
                    if len(dasar) >= 2:
                        awal = int.from_bytes(dasar[:2], "big")
                        for i in range(min(b - a + 1, 512)):
                            peta[a + i] = chr(awal + i)
                except ValueError:
                    continue
            for lo, hi, arr in re.findall(
                    r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", blok, re.S):
                try:
                    a = int(lo, 16)
                    for i, dst in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", arr)):
                        peta[a + i] = _hex_bytes(dst.encode()).decode("utf-16-be", "ignore")
                except ValueError:
                    continue
    return peta


def _decode_bytes(b: bytes, peta: dict[int, str]) -> str:
    if not b:
        return ""
    dua_byte = any(k > 255 for k in peta) if peta else False
    keluar = []
    if dua_byte:
        for i in range(0, len(b) - 1, 2):
            kode = (b[i] << 8) | b[i + 1]
            keluar.append(peta.get(kode, ""))
    else:
        for x in b:
            if peta and x in peta:
                keluar.append(peta[x])
            else:
                keluar.append(chr(x) if 32 <= x < 127 else "")
    return "".join(keluar)


def _teks_dari_stream(isi: bytes, peta: dict[int, str] | None = None) -> str:
    peta = peta or {}
    hasil = []
    pola = re.compile(
        rb"\((?:\\.|[^\\()])*\)\s*Tj|\[(?:[^\]]*)\]\s*TJ|<([0-9A-Fa-f\s]+)>\s*Tj|"
        rb"(?:Td|TD|T\*|ET)\b")
    for m in pola.finditer(isi):
        potong = m.group(0)
        if potong in (b"Td", b"TD", b"T*", b"ET"):
            hasil.append("\n")
            continue
        if potong.endswith(b"TJ"):
            for b in re.findall(rb"\((?:\\.|[^\\()])*\)|<([0-9A-Fa-f\s]+)>", potong):
                if isinstance(b, bytes) and b:
                    hasil.append(_decode_bytes(_hex_bytes(b), peta))
                else:
                    hasil.append(_decode_bytes(_unescape_pdf(b).encode("latin-1", "ignore"), peta))
        elif potong.lstrip().startswith(b"<"):
            hasil.append(_decode_bytes(_hex_bytes(m.group(1) or b""), peta))
        else:
            isi_str = potong[:potong.rfind(b")") + 1]
            mentah = _unescape_pdf(isi_str[1:-1])
            hasil.append(_decode_bytes(mentah.encode("latin-1", "ignore"), peta))
        hasil.append(" ")
    return "".join(hasil)


def _hex_teks(hexa: bytes) -> str:
    try:
        bersih = re.sub(rb"\s+", b"", hexa)
        data = bytes.fromhex(bersih.decode("ascii"))
        if len(data) % 2 == 0 and data[:2] == b"\xfe\xff":
            return data[2:].decode("utf-16-be", "ignore")
        return data.decode("utf-16-be", "ignore") if len(data) % 2 == 0 else data.decode("latin-1", "ignore")
    except (ValueError, UnicodeDecodeError):
        return ""


def _decode_baik(b: bytes, peta: dict[int, str]) -> str:
    """Pilih hasil decoding terbaik (1-byte vs 2-byte) berdasarkan jumlah huruf/angka."""
    if not b:
        return ""

    def satu_byte() -> str:
        keluar = []
        for x in b:
            if peta and x in peta:
                keluar.append(peta[x])
            else:
                keluar.append(chr(x) if 32 <= x < 127 else "")
        return "".join(keluar)

    def dua_byte() -> str:
        keluar = []
        for i in range(0, len(b) - 1, 2):
            kode = (b[i] << 8) | b[i + 1]
            keluar.append(peta.get(kode, ""))
        return "".join(keluar)

    def skor(s: str) -> int:
        return sum(1 for c in s if c.isalnum())

    if not peta:
        return b.decode("latin-1", "ignore")
    a, c = satu_byte(), dua_byte()
    return a if skor(a) >= skor(c) else c


def _parse_cmap(isi: bytes) -> dict[int, str]:
    peta: dict[int, str] = {}
    teks = isi.decode("latin-1", "ignore")
    for blok in re.findall(r"beginbfchar(.*?)endbfchar", teks, re.S):
        for src, dst in re.findall(r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blok):
            try:
                peta[int(src, 16)] = _hex_bytes(dst.encode()).decode("utf-16-be", "ignore")
            except ValueError:
                continue
    for blok in re.findall(r"beginbfrange(.*?)endbfrange", teks, re.S):
        for lo, hi, dst in re.findall(
                r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>", blok):
            try:
                a, b = int(lo, 16), int(hi, 16)
                dasar = _hex_bytes(dst.encode())
                if len(dasar) >= 2:
                    awal = int.from_bytes(dasar[:2], "big")
                    for i in range(min(b - a + 1, 512)):
                        peta[a + i] = chr(awal + i)
            except ValueError:
                continue
        for lo, hi, arr in re.findall(
                r"<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*\[(.*?)\]", blok, re.S):
            try:
                a = int(lo, 16)
                for i, dst in enumerate(re.findall(r"<([0-9A-Fa-f]+)>", arr)):
                    peta[a + i] = _hex_bytes(dst.encode()).decode("utf-16-be", "ignore")
            except ValueError:
                continue
    return peta


def _objek_pdf(data: bytes) -> dict[int, bytes]:
    objek: dict[int, bytes] = {}
    for m in re.finditer(rb"(\d+)\s+0\s+obj(.*?)endobj", data, re.S):
        objek[int(m.group(1))] = m.group(2)
    return objek


def _stream_objek(body: bytes) -> bytes | None:
    m = re.search(rb"stream\r?\n(.*?)endstream", body, re.S)
    if not m:
        return None
    isi = m.group(1)
    if b"FlateDecode" in body[:m.start()]:
        try:
            return zlib.decompress(isi.rstrip(b"\r\n"))
        except zlib.error:
            try:
                return zlib.decompress(isi.rstrip(b"\r\n"), -15)
            except zlib.error:
                return None
    return isi


def _peta_per_font(data: bytes) -> tuple[dict[str, dict[int, str]], dict[int, str]]:
    """Peta unicode per nama font (mis. /FT9) + peta gabungan sebagai cadangan."""
    objek = _objek_pdf(data)

    # referensi ToUnicode per objek font
    ref: dict[int, int] = {}
    for nomor, body in objek.items():
        m = re.search(rb"/ToUnicode\s+(\d+)\s+0\s+R", body)
        if m:
            ref[nomor] = int(m.group(1))

    cmap_cache: dict[int, dict[int, str]] = {}
    for nomor, ref_cmap in ref.items():
        isi = _stream_objek(objek.get(ref_cmap, b""))
        if isi:
            cmap_cache[nomor] = _parse_cmap(isi)

    # resources: /Font << /FT9 12 0 R ... >>
    per_font: dict[str, dict[int, str]] = {}
    for body in objek.values():
        m = re.search(rb"/Font\s*<<(.*?)>>", body, re.S)
        if not m:
            continue
        for nama, nomor in re.findall(rb"/([A-Za-z0-9]+)\s+(\d+)\s+0\s+R", m.group(1)):
            nomor = int(nomor)
            if nomor in cmap_cache:
                per_font[nama.decode("latin-1")] = cmap_cache[nomor]

    gabungan: dict[int, str] = {}
    for peta in cmap_cache.values():
        gabungan.update(peta)
    return per_font, gabungan


def _layout_stream(isi: bytes, peta: dict[int, str], per_font: dict[str, dict[int, str]] | None = None) -> list[str]:
    """Rekonstruksi baris berdasarkan posisi x/y (untuk PDF satu-huruf-per-Tj)."""
    frags: list[tuple[float, float, str]] = []
    x = y = 0.0
    sx = sy = 1.0
    peta_aktif = peta
    angka: list[float] = []
    strs: list[bytes] = []
    token = re.compile(
        rb"<[0-9A-Fa-f\s]+>|\((?:\\.|[^\\()])*\)|\[|\]|[-+]?\d*\.?\d+|[A-Za-z'\"*]+|/[^\s/\[\]()<>]+")

    def teks_dari_str(b: bytes) -> str:
        if b.startswith(b"HEX:"):
            return _decode_baik(_hex_bytes(b[4:]), peta_aktif)
        return _decode_baik(b, peta_aktif)

    for m in token.finditer(isi):
        t = m.group(0)
        if t in (b"[", b"]"):
            continue
        if t.startswith(b"("):
            strs.append(t[1:-1])
            continue
        if t.startswith(b"<") and not t.startswith(b"<<"):
            strs.append(b"HEX:" + t[1:-1])
            continue
        if t.startswith(b"/"):
            strs.append(t)
            continue
        if re.fullmatch(rb"[-+]?\d*\.?\d+", t):
            angka.append(float(t))
            continue
        op = t.decode("latin-1")
        if op == "Tm" and len(angka) >= 6:
            sx, sy = angka[-6], angka[-3]
            sx = sx or 1.0
            sy = sy or 1.0
            x, y = angka[-2], angka[-1]
        elif op in ("Td", "TD") and len(angka) >= 2:
            x += angka[-2] * sx
            y += angka[-1] * sy
        elif op == "T*":
            y -= 12 * sy
        elif op == "Tf" and per_font:
            nama = next((s for s in strs if s.startswith(b"/")), None)
            if nama is None:
                nama = b"/" + (m.group(0).encode() if False else b"")
            if nama:
                kunci = nama[1:].decode("latin-1")
                peta_aktif = per_font.get(kunci, peta)
        elif op in ("Tj", "'", '"') and strs:
            frags.append((x, y, teks_dari_str(strs[-1])))
            if op in ("'", '"'):
                y -= 12 * sy
        elif op == "TJ" and strs:
            frags.append((x, y, "".join(teks_dari_str(s) for s in strs)))
        if op in ("Tj", "TJ", "'", '"', "Tm", "Td", "TD", "T*", "Tf"):
            angka, strs = [], []

    if not frags:
        return []

    # kelompokkan per baris (y), lalu urutkan x
    frags.sort(key=lambda f: (-round(f[1], 1), f[0]))
    baris: list[list[tuple[float, float, str]]] = []
    for f in frags:
        if baris and abs(baris[-1][0][1] - f[1]) <= 1.5:
            baris[-1].append(f)
        else:
            baris.append([f])

    hasil: list[str] = []
    for grup in baris:
        grup.sort(key=lambda g: g[0])
        potong: list[str] = []
        prev_x = grup[0][0]
        jarak = [g[0] - grup[i][0] for i, g in enumerate(grup[1:], 1)]
        jarak = [j for j in jarak if 0 < j < 200]
        median = sorted(jarak)[len(jarak) // 2] if jarak else 6.0
        for i, (fx, _, tx) in enumerate(grup):
            if i and (fx - prev_x) > max(median * 1.9, 3.5):
                potong.append(" ")
            potong.append(tx)
            prev_x = fx
        teks = "".join(potong).strip()
        if teks:
            hasil.append(teks)
    return hasil


def ekstrak_teks(data: bytes) -> str:
    """Ambil teks dari PDF (FlateDecode maupun tidak), direkonstruksi per baris."""
    per_font, peta = _peta_per_font(data)
    hasil: list[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        isi = m.group(1)
        if isi.endswith(b"\r\n"):
            isi = isi[:-2]
        elif isi.endswith(b"\n"):
            isi = isi[:-1]
        if b"FlateDecode" in data[max(0, m.start() - 400):m.start()]:
            try:
                isi = zlib.decompress(isi)
            except zlib.error:
                try:
                    isi = zlib.decompress(isi, -15)
                except zlib.error:
                    continue
        if b"Tj" in isi or b"TJ" in isi:
            hasil.extend(_layout_stream(isi, peta, per_font))
    return "\n".join(hasil)


ANGKA = r"(?:Rp\.?\s*)?([\d][\d.,]{3,})"


def _angka(teks: str) -> float | None:
    if not teks:
        return None
    s = teks.strip().replace(" ", "").rstrip(".,-–")
    if not s:
        return None
    if re.fullmatch(r"\d{1,3}(\.\d{3})+(,\d+)?", s):
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):
        s = s.replace(",", "")
    else:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


def _rapikan_kerning(teks: str) -> str:
    """Hanya gabungkan digit yang terpisah spasi bila memang terpecah satu-satu."""
    keluar = []
    for baris in teks.splitlines():
        digit = re.findall(r"\d", baris)
        if len(digit) >= 6 and re.fullmatch(r"[\s\d.,:Rp%-]+", baris.strip() or "x") \
                and len(re.findall(r"\d\s+\d", baris)) >= 3:
            baris = re.sub(r"(?<=\d)\s+(?=\d)", "", baris)
        keluar.append(baris)
    return "\n".join(keluar)


def _cari_total(teks: str) -> float | None:
    def plausibel(v: float | None) -> bool:
        return v is not None and 10_000 <= v <= 5_000_000_000

    baris = [b.strip() for b in teks.splitlines() if b.strip()]
    kandidat: list[tuple[int, float]] = []
    for b in baris:
        ub = b.upper()
        bobot = 0
        if "GRAND TOTAL" in ub or "TOTAL KESELURUHAN" in ub:
            bobot = 3
        elif re.search(r"\bTOTAL\b", ub) and "PPN" not in ub and "DP" not in ub:
            bobot = 2
        elif "JUMLAH" in ub and "PPN" not in ub:
            bobot = 1
        if not bobot:
            continue
        angka = [a for a in (_angka(m.group(1)) for m in re.finditer(ANGKA, b)) if plausibel(a)]
        if angka:
            kandidat.append((bobot, angka[-1]))

    if kandidat:
        kandidat.sort(key=lambda x: (x[0], x[1]), reverse=True)
        return kandidat[0][1]

    semua = [a for a in (_angka(m.group(1)) for m in re.finditer(ANGKA, teks)) if plausibel(a)]
    return max(semua) if semua else None


def _cari_vendor(teks: str, nama_file: str) -> str:
    """Tebak nama vendor dari kop surat (bukan dari nama file)."""
    baris = [b.strip() for b in teks.splitlines() if b.strip()]
    if not baris:
        return re.sub(r"\.pdf$", "", nama_file, flags=re.I)[:60] or "Vendor"

    # batasi ke bagian atas / sebelum blok "Kepada Yth"
    batas = len(baris)
    for i, b in enumerate(baris):
        if b.upper().startswith("KEPADA"):
            batas = i
            break
    kandidat_baris = baris[:min(batas, 22)]

    salah = ("SURAT", "PENAWARAN", "QUOTATION", "HARGA", "NOMOR", "KEPADA", "INVOICE",
             "APPROVAL", "TELP", "ADDRESS", "EMAIL", "JL.", "JAKARTA", "TANGGAL",
             "NO.", "PIC", "RAGION", "REGION", "STORE", "SIZE", "DIMENSION")
    penerima = ("ARIS KEEP GOING", "PT AKG", "PT. AKG", "REALME")

    # 1) label "Vendor <nama>" di kop/tabel SPH
    for m in re.finditer(r"\bVendor\b\s*[:\-]?\s*([A-Z][A-Z0-9 .&]{2,45})", teks):
        calon = re.split(r"\s{2,}|\s+(?:Address|Alamat|Telp|PIC|Store|No)\b", m.group(1))[0]
        calon = re.sub(r"\s+", " ", calon).strip(" .:-")
        if len(calon) >= 3 and not any(k in calon.upper() for k in salah):
            return calon

    # 2) baris kop dengan kata khas perusahaan
    kuat = ("ADVERTISING", "ADVERTIS", "VISUAL", "PRINTING", "SIGNAGE",
            "DIGITAL", "MEDIA", "KREASI")
    for b in kandidat_baris:
        ub = b.upper()
        if any(k in ub for k in kuat) and not any(k in ub for k in salah):
            if 6 <= len(b) <= 50:
                return b

    # 3) PT / CV di kop (bukan penerima)
    for b in kandidat_baris:
        ub = b.upper()
        if re.match(r"^(PT|CV)\.?\s+[A-Z]", ub) and not any(k in ub for k in penerima):
            return re.sub(r"\s+", " ", b).strip(" .:-")

    # petunjuk dari email di kop surat: hikari.group.indonesia@gmail.com
    m = re.search(r"([A-Za-z][A-Za-z0-9._-]{2,30})@", teks)
    if m:
        bagian = [x for x in re.split(r"[._-]+", m.group(1)) if len(x) > 2]
        if bagian:
            calon = " ".join(x.capitalize() for x in bagian[:3])
            if not any(k in calon.upper() for k in salah):
                return calon

    if diperingkat and diperingkat[0][0] >= 2:
        return diperingkat[0][1]

    bersih = re.sub(r"\.pdf$", "", nama_file, flags=re.I)
    bersih = re.sub(r"[\d_]+", " ", bersih)
    return re.sub(r"\s+", " ", bersih).strip()[:60] or "Vendor"


def _cari_items(teks: str) -> list[dict]:
    """Cari baris item: deskripsi + qty + harga satuan + total."""
    items = []
    pola_rab = re.compile(
        r"^(\d{1,2})([A-Z][A-Z0-9 ./&\-()]{3,70}?)\s+(\d+,\d+)\s+(\d+,\d+)\s+(\d+,\d+)\s+"
        r"([\d.]+)\s+(\d+)\s*m2\s+([\d.]+)\s*$", re.I)
    for baris in teks.splitlines():
        b = baris.strip()
        m = pola_rab.match(b)
        if m:
            deskripsi = re.sub(r"\s+", " ", m.group(2)).strip()
            luas = _angka(m.group(5))
            harga = _angka(m.group(6))
            if luas and harga and harga >= 1000:
                items.append({"nama": deskripsi[:120], "qty": luas, "harga": harga})
            continue
        mt = re.match(r"^(\d{1,2})TRANSPORT\s+([\d.]+)\s+(\d+)\s+toko\s+([\d.]+)", b, re.I)
        if mt:
            harga = _angka(mt.group(2))
            qty = float(mt.group(3))
            if harga:
                items.append({"nama": "TRANSPORT PENGIRIMAN", "qty": qty, "harga": harga})
    if len(items) >= 2:
        return items[:30]

    datar = re.sub(r"\s+", " ", teks)
    pola = re.compile(
        r"([A-Za-z][A-Za-z0-9 .,&()/\-]{3,70}?)\s+(\d{1,3})\s*(?:m2|m²|unit|pcs|set)?\s+"
        r"Rp\.?\s*([\d][\d.,]*)\s+Rp\.?\s*([\d][\d.,]*)", re.I)
    for m in pola.finditer(datar):
        nama = m.group(1).strip(" -:|")
        harga = _angka(m.group(4)) or _angka(m.group(3))
        if not harga or harga < 10000:
            continue
        if any(k in nama.upper() for k in ("TOTAL", "SUBTOTAL", "PPN", "JUMLAH")):
            continue
        items.append({"nama": nama[:120], "qty": int(m.group(2)), "harga": harga})
    unik = {}
    for it in items:
        unik[(it["nama"].lower(), it["harga"])] = it
    return list(unik.values())[:30]


def _cari_pajak(teks: str) -> dict:
    """Deteksi PPN (PKP) dan PPh 23 dari teks SPH."""
    t = teks.replace("\n", " ")
    hasil = {"pkp": False, "ppn_persen": 0.0, "ppn": None,
             "pph23_persen": 0.0, "pph23": None}

    m = re.search(r"\bPPN\b[^\d%]{0,20}(\d{1,2})\s*%", t, re.I)
    if m:
        hasil["ppn_persen"] = float(m.group(1))
    elif re.search(r"\bPPN\b", t, re.I):
        hasil["ppn_persen"] = 11.0

    def nominal_setelah(kunci: str, lebar: int = 70) -> float | None:
        for mm in re.finditer(kunci, t, re.I):
            potong = t[mm.end():mm.end() + lebar]
            for a in re.finditer(ANGKA, potong):
                nilai = _angka(a.group(1))
                if nilai and nilai >= 1000:
                    return nilai
        return None

    if hasil["ppn_persen"]:
        hasil["ppn"] = nominal_setelah(r"\bPPN\b")

    m = re.search(r"\bPPh\s*(?:Pasal\s*)?23\b[^\d%]{0,20}(\d{1,2})\s*%", t, re.I)
    if m:
        hasil["pph23_persen"] = float(m.group(1))
    elif re.search(r"\bPPh\s*(?:Pasal\s*)?23\b", t, re.I):
        hasil["pph23_persen"] = 2.0
    if hasil["pph23_persen"]:
        hasil["pph23"] = nominal_setelah(r"\bPPh\s*(?:Pasal\s*)?23\b")

    hasil["pkp"] = bool(hasil["ppn_persen"] or hasil["ppn"]
                        or re.search(r"\bPKP\b", t, re.I))
    return hasil


def baca_quotation(data: bytes, nama_file: str = "") -> dict:
    teks = ekstrak_teks(data)
    teks = _rapikan_kerning(teks)
    teks = re.sub(r"Rp\.?\s*", "Rp ", teks)
    total = _cari_total(teks)
    items = _cari_items(teks)
    pajak = _cari_pajak(teks)

    # bila PDF memuat DPP + PPN, grand total = DPP + PPN
    if pajak["pkp"] and total and pajak["ppn"]:
        dpp = total - pajak["ppn"]
        if dpp <= 0:
            dpp = total
    return {
        "vendor": _cari_vendor(teks, nama_file),
        "total": total,
        "items": items,
        "pajak": pajak,
        "panjang_teks": len(teks),
        "terbaca": bool(teks.strip()),
        "cuplikan": teks[:600],
    }
