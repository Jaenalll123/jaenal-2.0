"""Mode offline: menjawab tanpa LLM.

Strategi:
1. Pilih tabel yang paling relevan (nama tabel/kolom + probe nilai).
2. Deteksi filter dari nilai kategorikal yang benar-benar disebut pengguna
   (mis. "pre review", "Bandung") — bukan sekadar cocok kata.
3. Deteksi agregasi: "per <kolom>" atau "paling banyak <subjek>" -> GROUP BY COUNT.
4. Deteksi pengurutan: "terbaru", "termahal", "termurah".
5. Sisanya: tampilkan contoh baris.

Hasilnya bukan analisis AI penuh, tetapi cukup akurat untuk pertanyaan umum
dan tetap memberi arah saat API key belum diisi.
"""

from __future__ import annotations

import re
from typing import Any

import db

STOPWORDS = {
    "yang", "di", "ke", "dari", "untuk", "pada", "dengan", "dan", "atau", "apa",
    "berapa", "siapa", "kapan", "dimana", "mana", "bagaimana", "apakah", "ada",
    "adalah", "itu", "ini", "saya", "mau", "minta", "tolong", "tampilkan",
    "tunjukkan", "berikan", "data", "jumlah", "total", "per", "semua", "seluruh",
    "daftar", "list", "show", "banyak", "the", "of", "in", "is", "are", "what",
    "tabel", "table", "baris", "contoh", "isi", "lihat", "cari", "carikan", "nama",
    "paling", "sering", "top", "terbanyak", "terpopuler", "unik", "unique",
    "lagi", "sedang", "sudah", "belum", "masih",
}

ALIASES = {
    "bulan": "create_month", "tahun": "create_year", "wilayah": "region",
    "region": "region", "material": "retail_material", "barang": "retail_material",
    "merek": "store_type", "tipe": "store_type", "type": "store_type",
    "kategori": "category", "toko": "store_name", "sales": "account_name",
    "status": "status", "manager": "manager", "dealer": "dealer_name",
    "customer": "customer_name", "kota": "region",
}

# frasa multi-kata diperiksa lebih dulu agar "store type" tidak jatuh ke store_name
PHRASES = {
    "store type": "store_type",
    "tipe toko": "store_type",
    "jenis toko": "store_type",
    "store code": "store_code",
    "kode toko": "store_code",
    "material code": "material_code",
    "kode material": "material_code",
    "retail material": "retail_material",
    "nama material": "retail_material",
}

SKIP_FILTER_COLUMNS = {"foto_url"}


def _md_table(columns: list[str], rows: list[list[Any]]) -> str:
    head = "| " + " | ".join(str(c) for c in columns) + " |"
    sep = "| " + " | ".join("---" for _ in columns) + " |"
    body = [
        "| " + " | ".join("" if v is None else str(v) for v in row) + " |"
        for row in rows
    ]
    return "\n".join([head, sep, *body])


def _preview(columns: list[str], rows: list[list[Any]], max_cols: int = 8) -> tuple[str, str]:
    """Tabel markdown, dibatasi jumlah kolom agar tetap terbaca di chat."""
    if len(columns) <= max_cols:
        return _md_table(columns, rows), ""
    idx = list(range(max_cols))
    md = _md_table([columns[i] for i in idx], [[r[i] for i in idx] for r in rows])
    note = (f"\n\n*Menampilkan {max_cols} dari {len(columns)} kolom. "
            "Buka \"Lihat data\" untuk kolom lengkap.*")
    return md, note


def _keywords(question: str) -> list[str]:
    words = re.findall(r"[0-9A-Za-z\u00C0-\u024F_]+", question.lower())
    out: list[str] = []
    for w in words:
        if len(w) < 3 or w in STOPWORDS or w.isdigit():
            continue
        if w not in out:
            out.append(w)
    return out


def _distinct(conn, table: str, column: str, limit: int = 40) -> list[str]:
    q = db.quote_ident
    try:
        rows = conn.execute(
            f"SELECT DISTINCT {q(column)} FROM {q(table)} "
            f"WHERE {q(column)} IS NOT NULL AND {q(column)} <> '' LIMIT {limit}"
        ).fetchall()
        return [str(r[0]) for r in rows]
    except Exception:  # noqa: BLE001
        return []


def _pick_table(conn, tables, kws: list[str]):
    def relation(t) -> float:
        name_l = t.name.lower().replace("_", " ")
        score = 5.0 if any(k in name_l for k in kws) else 0.0
        for col, _ty in t.columns:
            if any(k in col.lower().replace("_", " ") for k in kws):
                score += 2.0
        return score

    def contains_value(t, kw: str) -> bool:
        cols = [c for c, ty in t.columns if (ty or "").upper() in ("", "TEXT") and c not in SKIP_FILTER_COLUMNS]
        if not cols:
            return False
        clause = " OR ".join(f"{db.quote_ident(c)} LIKE ?" for c in cols)
        sql = f"SELECT 1 FROM {db.quote_ident(t.name)} WHERE ({clause}) LIMIT 1"
        try:
            return conn.execute(sql, tuple([f"%{kw}%"] * len(cols))).fetchone() is not None
        except Exception:  # noqa: BLE001
            return False

    scores: dict[str, float] = {}
    for t in tables:
        s = relation(t)
        if t.row_count <= 200_000:
            for kw in kws[:3]:
                if contains_value(t, kw):
                    s += 4.0
        scores[t.name] = s

    ranked = sorted(tables, key=lambda t: scores[t.name], reverse=True)
    if scores[ranked[0].name] > 0:
        return ranked[0]
    return max(tables, key=lambda t: t.row_count)


def _detect_filters(conn, table: str, columns, q_low: str) -> list[tuple[str, str]]:
    candidates = []
    for col, ty in columns:
        if (ty or "").upper() not in ("", "TEXT"):
            continue
        low = col.lower()
        if low in SKIP_FILTER_COLUMNS or low.endswith("_time") or low.endswith("_date"):
            continue
        if low in ("create_month", "create_year"):
            continue
        values = _distinct(conn, table, col, limit=35)
        if 1 <= len(values) <= 30:
            candidates.append((len(values), col, values))
    candidates.sort(key=lambda x: x[0])

    found: list[tuple[str, str]] = []
    for _n, col, values in candidates:
        if len(found) >= 2:
            break
        for value in values:
            text = value.lower().strip()
            if len(text) < 3:
                continue
            if re.search(r"(?<!\w)" + re.escape(text) + r"(?!\w)", q_low):
                found.append((col, value))
                break
    return found


def _detect_group(columns, q_low: str, kws: list[str]) -> str:
    names = [c for c, _ in columns]
    for phrase, target in PHRASES.items():
        if phrase in q_low and target in names:
            return target

    match = re.search(r"\bper\s+([a-z_]+)", q_low)
    subject = match.group(1) if match else ""
    if not subject and re.search(r"(paling banyak|terbanyak|paling sering|terpopuler|\btop\b)", q_low):
        for kw in kws:
            if kw in ALIASES or any(kw in c.lower() for c, _ in columns):
                subject = kw
                break
    if not subject:
        return ""

    target = ALIASES.get(subject)
    if target and target in names:
        return target
    for name in names:
        if subject in name.lower():
            return name
    return ""


def _detect_order(columns, q_low: str) -> tuple[str, str]:
    names = [c for c, _ in columns]
    if any(w in q_low for w in ("terbaru", "terakhir", "paling baru")):
        for candidate in ("create_time", "modify_time", "review_time"):
            if candidate in names:
                return candidate, "DESC"
    if any(w in q_low for w in ("terlama", "paling lama")):
        if "create_time" in names:
            return "create_time", "ASC"

    numeric = [c for c, ty in columns if (ty or "").upper() in ("INTEGER", "REAL")]
    if numeric:
        desc = any(w in q_low for w in ("termahal", "tertinggi", "terbesar"))
        asc = any(w in q_low for w in ("termurah", "terendah", "terkecil"))
        if desc or asc:
            preferred = [c for c in numeric if any(
                x in c.lower() for x in ("harga", "total", "nilai", "qty", "jumlah", "biaya"))]
            return (preferred or numeric)[-1], ("DESC" if desc else "ASC")
    return "", ""


def answer(conn, question: str, ada_key: bool = False) -> dict[str, Any]:
    """Bangun jawaban tanpa LLM. Selalu mengembalikan dict siap kirim."""
    tables = db.list_tables(conn)
    if not tables:
        return {"answer": "Database belum memiliki tabel. Impor data terlebih dahulu.",
                "sql": None, "columns": [], "rows": [], "truncated": False, "mode": "offline"}

    q_low = question.lower()
    kws = _keywords(question)
    best = _pick_table(conn, tables, kws)

    filters = _detect_filters(conn, best.name, best.columns, q_low)
    year = re.search(r"\b(20\d{2})\b", q_low)
    if year and any(c == "create_year" for c, _ in best.columns):
        filters = [f for f in filters if f[0] != "create_year"]
        filters.append(("create_year", year.group(1)))

    where = ""
    params: list[str] = []
    if filters:
        where = " WHERE " + " AND ".join(f"{db.quote_ident(c)} LIKE ?" for c, _ in filters)
        params = [f"%{v}%" for _, v in filters]
    filter_note = ""
    if filters:
        filter_note = " (filter: " + ", ".join(f"{c} = '{v}'" for c, v in filters) + ")"

    group_col = _detect_group(best.columns, q_low, kws)
    count_intent = bool(re.search(r"\b(berapa|jumlah|banyak|count|hitungan)\b", q_low))

    if group_col:
        chronological = group_col in ("create_month", "create_year", "create_date")
        order = (f"ORDER BY {db.quote_ident(group_col)} ASC" if chronological
                 else "ORDER BY jumlah DESC")
        sql = (f"SELECT {db.quote_ident(group_col)}, COUNT(*) AS jumlah "
               f"FROM {db.quote_ident(best.name)}{where} "
               f"GROUP BY {db.quote_ident(group_col)} {order} LIMIT 20")
        result = db.run_query(conn, sql, max_rows=20, params=tuple(params))
        if not result.rows:
            answer_text = (f"Tidak ada data untuk rekap per **{group_col}** "
                           f"pada tabel **{best.name}**{filter_note}.")
        else:
            if len(result.rows) < 20:
                total = sum(int(r[1]) for r in result.rows)
                head = (f"Rekap **{best.name}** per **{group_col}**{filter_note}. "
                        f"Total **{total:,} baris**.".replace(",", "."))
            else:
                head = (f"Rekap **{best.name}** per **{group_col}**{filter_note}. "
                        "Menampilkan 20 kelompok teratas.")
            answer_text = head + "\n\n" + _md_table(result.columns, result.rows)
    elif count_intent and not _detect_order(best.columns, q_low)[0]:
        sql = f"SELECT COUNT(*) AS jumlah FROM {db.quote_ident(best.name)}{where}"
        total = int(conn.execute(sql, tuple(params)).fetchone()[0])
        result = db.QueryResult(columns=["jumlah"], rows=[[total]], truncated=False)
        angka = f"{total:,}".replace(",", ".")
        answer_text = f"Tabel **{best.name}** berisi **{angka} baris**{filter_note}."
    else:
        order_col, direction = _detect_order(best.columns, q_low)
        order = f" ORDER BY {db.quote_ident(order_col)} {direction}" if order_col else ""
        limit = 10 if order_col else 15
        sql = f"SELECT * FROM {db.quote_ident(best.name)}{where}{order} LIMIT {limit}"
        result = db.run_query(conn, sql, max_rows=limit, params=tuple(params))
        if not result.rows:
            answer_text = (f"Tidak menemukan data di tabel **{best.name}**{filter_note}. "
                           "Coba sebutkan nilai atau kolom lain.")
        else:
            preview, note = _preview(result.columns, result.rows[:10])
            if order_col:
                arah = "terbaru" if direction == "DESC" and "time" in order_col else (
                    "tertinggi" if direction == "DESC" else "terendah")
                intro = (f"**{len(result.rows)} baris** tabel **{best.name}**{filter_note}, "
                         f"diurutkan {arah} ({order_col}).")
            else:
                intro = f"Menampilkan **{len(result.rows)} baris** tabel **{best.name}**{filter_note}."
            answer_text = f"{intro}\n\n{preview}{note}"

    if ada_key:
        answer_text += (
            "\n\n> Mode offline sementara: layanan AI sedang tidak tersedia "
            "(sibuk/kuota habis), jadi jawaban ini diambil langsung dari data."
        )
    else:
        answer_text += (
            "\n\n> Mode offline: pencarian kategorikal, bukan analisis AI penuh. "
            "Tambahkan API key di ⚙️ Pengaturan agar saya bisa menjawab pertanyaan yang lebih rumit."
        )
    return {"answer": answer_text, "sql": sql, "columns": result.columns,
            "rows": result.rows, "truncated": result.truncated, "mode": "offline"}
