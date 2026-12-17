"""Helper database: koneksi read-only, introspeksi skema, dan eksekusi query aman.

Semua akses ke database pengguna lewat modul ini. Koneksi dibuka dengan
mode=ro sehingga agen tidak mungkin mengubah data, walaupun prompt-nya
dibobol.
"""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote

MAX_SAMPLE_VALUES = 2
SAMPLE_CHARS = 28
# hanya kolom berkardinalitas rendah yang diberi contoh nilai: menghemat token
# dan mencegah data pribadi (telepon, alamat) ikut terkirim ke penyedia AI
MAX_CATEGORICAL = 25
SENSITIVE_COLUMNS = {
    "phone", "contact", "address", "email", "foto_url", "photo", "created_by",
    "updated_by", "account_id", "modifier", "creator", "reviewer",
}
# tabel internal aplikasi, tidak perlu muncul di skema untuk AI
HIDDEN_TABLES = {"audit_foto", "material_alias", "harga_asumsi"}

_WRITE_KEYWORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|create|replace|attach|detach|"
    r"pragma|vacuum|reindex|trigger|grant|revoke)\b",
    re.IGNORECASE,
)
_SAFE_START = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


def quote_ident(name: str) -> str:
    """Quote an SQLite identifier (aman untuk nama ber-spasi/karakter khusus)."""
    return '"' + str(name).replace('"', '""') + '"'


def connect(path: str) -> sqlite3.Connection:
    """Buka koneksi READ-ONLY ke file SQLite."""
    uri = "file:" + quote(str(path).replace("\\", "/"), safe="/:") + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def _strip_comments(sql: str) -> str:
    sql = re.sub(r"/\*.*?\*/", " ", sql, flags=re.DOTALL)
    sql = re.sub(r"--[^\n]*", " ", sql)
    return sql


def check_sql(sql: str) -> tuple[bool, str]:
    """Validasi bahwa SQL hanya boleh membaca data (single statement SELECT)."""
    if not isinstance(sql, str) or not sql.strip():
        return False, "Query kosong."
    clean = _strip_comments(sql).strip()
    body = clean.rstrip(";").strip()
    if not _SAFE_START.match(body):
        return False, "Hanya query SELECT/WITH yang diizinkan."
    if ";" in body:
        return False, "Hanya satu statement yang diizinkan."
    blocked = _WRITE_KEYWORDS.search(body)
    if blocked:
        return False, f"Kata kunci tidak diizinkan: {blocked.group(0).upper()}."
    return True, ""


@dataclass
class TableInfo:
    name: str
    columns: list[tuple[str, str]] = field(default_factory=list)
    row_count: int = 0


def list_tables(conn: sqlite3.Connection) -> list[TableInfo]:
    rows = conn.execute(
        "SELECT name FROM sqlite_master "
        "WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    ).fetchall()
    tables: list[TableInfo] = []
    for row in rows:
        name = row[0]
        if str(name) in HIDDEN_TABLES:
            continue
        cols = [
            (str(r[1]), str(r[2] or ""))
            for r in conn.execute(f"PRAGMA table_info({quote_ident(name)})")
        ]
        try:
            count = int(conn.execute(f"SELECT COUNT(*) FROM {quote_ident(name)}").fetchone()[0])
        except sqlite3.Error:
            count = 0
        tables.append(TableInfo(name=str(name), columns=cols, row_count=count))
    return tables


def _sample_values(conn: sqlite3.Connection, table: str, column: str) -> list[str]:
    if column.lower() in SENSITIVE_COLUMNS:
        return []
    try:
        rows = conn.execute(
            f"SELECT DISTINCT {quote_ident(column)} AS v FROM {quote_ident(table)} "
            f"WHERE {quote_ident(column)} IS NOT NULL LIMIT {MAX_CATEGORICAL + 1}"
        ).fetchall()
    except sqlite3.Error:
        return []
    if not rows or len(rows) > MAX_CATEGORICAL:
        return []
    out: list[str] = []
    for r in rows[:MAX_SAMPLE_VALUES]:
        text = str(r["v"])
        if len(text) > SAMPLE_CHARS:
            text = text[: SAMPLE_CHARS - 1] + "…"
        out.append(text)
    return out


def schema_summary(conn: sqlite3.Connection, max_tables: int = 40) -> str:
    """Ringkasan skema yang ringkas namun informatif untuk prompt LLM."""
    tables = list_tables(conn)[:max_tables]
    if not tables:
        return "(database kosong, belum ada tabel)"
    lines: list[str] = []
    for t in tables:
        lines.append(f'Tabel "{t.name}" ({t.row_count} baris)')
        for col, ctype in t.columns:
            ctype = (ctype or "").upper() or "TEXT"
            contoh = _sample_values(conn, t.name, col)
            suffix = f"  contoh: {', '.join(contoh)}" if contoh else ""
            lines.append(f'  - "{col}" {ctype}{suffix}')
        lines.append("")
    return "\n".join(lines).strip()


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False


def run_query(conn: sqlite3.Connection, sql: str, max_rows: int = 200,
              params: tuple | list = ()) -> QueryResult:
    """Jalankan SELECT dan kembalikan paling banyak max_rows baris."""
    ok, reason = check_sql(sql)
    if not ok:
        raise ValueError(reason)
    cur = conn.execute(sql, params)
    columns = [d[0] for d in (cur.description or [])]
    raw = cur.fetchmany(max_rows + 1)
    truncated = len(raw) > max_rows
    rows = [[r[c] for c in columns] for r in raw[:max_rows]]
    return QueryResult(columns=columns, rows=rows, truncated=truncated)


def rows_to_text(columns: list[str], rows: list[list[Any]], limit: int = 60) -> str:
    """Format hasil query sebagai TSV ringkas untuk dikirim ke LLM."""
    if not rows:
        return "(tidak ada baris)"
    head = "\t".join(columns)
    body = []
    for r in rows[:limit]:
        body.append("\t".join("" if v is None else str(v) for v in r))
    if len(rows) > limit:
        body.append(f"... ({len(rows) - limit} baris lain tidak ditampilkan)")
    return "\n".join([head, *body])
