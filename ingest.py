"""Impor Excel/CSV/JSON ke SQLite untuk dipakai Asisten Data.

Contoh:
    python ingest.py "C:\\path\\data.xlsx" --db data/mydata.db
    python ingest.py penjualan.csv --db data/mydata.db --table penjualan
    python ingest.py data.json --db data/mydata.db

Fitur:
- Mendeteksi baris header secara otomatis (berguna untuk file Excel yang punya
  baris judul/logo di atas tabel).
- Satu sheet Excel = satu tabel; nama tabel/kolom dibersihkan otomatis.
- Tipe data ditebak (INTEGER/REAL/TEXT); kode berawalan nol tetap TEXT.
- Kolom & baris kosong dibuang.

Setelah impor, ubah "db_path" di config.json ke file .db hasil impor.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

import pandas as pd

BASE_DIR = Path(__file__).resolve().parent

_INT_RE = re.compile(r"-?\d{1,15}")
_FLOAT_RE = re.compile(r"-?\d{1,15}[.,]\d{1,6}")
_NUM_LIKE = re.compile(r"-?\d+([.,]\d+)?")


def sanitize(name: str, fallback: str = "tabel") -> str:
    name = str(name).strip()
    name = re.sub(r"\s+", "_", name)
    name = re.sub(r"[^\w\-]", "_", name, flags=re.UNICODE)
    name = re.sub(r"_+", "_", name).strip("_")
    return name or fallback


def normalize_header(value, index: int, seen: dict[str, int]) -> str:
    text = "" if value is None else str(value)
    text = re.sub(r"\s+", " ", text).strip()
    if not text or text.lower().startswith("unnamed"):
        text = f"kolom_{index + 1}"
    text = text.strip(" :")
    if not text:
        text = f"kolom_{index + 1}"
    if text in seen:
        seen[text] += 1
        return f"{text}_{seen[text]}"
    seen[text] = 1
    return text


def detect_header_row(df: pd.DataFrame, scan: int = 12) -> int:
    """Tebak baris header: baris berisi label pendek yang diikuti baris data."""
    best_idx, best_score = 0, float("-inf")
    n = min(scan, len(df))
    for i in range(n):
        vals = ["" if v is None else str(v).strip() for v in df.iloc[i].tolist()]
        nonempty = [v for v in vals if v]
        if len(nonempty) < 2:
            continue
        score = len(nonempty) * 2.0
        for v in nonempty:
            if len(v) > 40:
                score -= 3
            elif _NUM_LIKE.fullmatch(v):
                score -= 2
            else:
                score += 1
        if i + 1 < len(df):
            nxt = ["" if v is None else str(v).strip() for v in df.iloc[i + 1].tolist()]
            score += min(len([v for v in nxt if v]), len(vals))
        score -= (len(vals) - len(nonempty)) * 1.5
        if score > best_score:
            best_score, best_idx = score, i
    return best_idx


def infer_type(values: list[str]) -> str:
    vals = [v.strip() for v in values if v and v.strip()]
    if not vals:
        return "TEXT"
    sample = vals[:500]
    if all(_INT_RE.fullmatch(v) for v in sample):
        if any(len(v.lstrip("-")) > 1 and v.lstrip("-").startswith("0") for v in sample):
            return "TEXT"  # kode pos / nomor telepon / SKU
        return "INTEGER"
    if all(_INT_RE.fullmatch(v) or _FLOAT_RE.fullmatch(v) for v in sample):
        return "REAL"
    return "TEXT"


def coerce(value: str, col_type: str):
    v = (value or "").strip()
    if v == "":
        return None
    if col_type == "INTEGER":
        return int(v)
    if col_type == "REAL":
        return float(v.replace(",", "."))
    return v


def _empty_if_na(df: pd.DataFrame) -> pd.DataFrame:
    return df.where(df.notna(), "")


def _sniff_delimiter(text: str) -> str:
    """Pilih delimiter dari beberapa baris awal (koma, titik-koma, tab, pipa)."""
    candidates = [",", ";", "\t", "|"]
    lines = [ln for ln in text.splitlines() if ln.strip()][:20]
    if not lines:
        return ","
    best, best_hits = ",", 0
    for d in candidates:
        hits = sum(len(ln.split(d)) - 1 for ln in lines)
        if hits > best_hits:
            best, best_hits = d, hits
    return best


def read_frames(path: Path) -> list[tuple[str, pd.DataFrame, bool]]:
    """Kembalikan (nama, dataframe, apakah_baris_pertama_header)."""
    suffix = path.suffix.lower()
    if suffix in (".xlsx", ".xlsm", ".xls"):
        sheets = pd.read_excel(path, sheet_name=None, header=None, dtype=str)
        return [(name, _empty_if_na(df), False) for name, df in sheets.items()]
    if suffix in (".csv", ".txt", ".tsv"):
        last_err: Exception | None = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                raw = path.read_text(encoding=enc)
            except UnicodeDecodeError as exc:
                last_err = exc
                continue
            sep = "\t" if suffix == ".tsv" else _sniff_delimiter(raw)
            sample = [ln for ln in raw.splitlines() if ln.strip()][:50]
            width = max((len(ln.split(sep)) for ln in sample), default=1)
            try:
                df = pd.read_csv(path, header=None, dtype=str, keep_default_na=False,
                                 encoding=enc, sep=sep, engine="python",
                                 names=list(range(max(width, 1))), on_bad_lines="skip")
                df = df.replace("", pd.NA).dropna(how="all").dropna(axis=1, how="all").fillna("")
                return [(path.stem, _empty_if_na(df), False)]
            except Exception as exc:  # noqa: BLE001
                last_err = exc
        raise RuntimeError(f"Gagal membaca CSV: {last_err}")
    if suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data = data.get("data") or data.get("rows") or [data]
        df = pd.DataFrame(data).astype(str)
        return [(path.stem, _empty_if_na(df), True)]
    raise RuntimeError(f"Format tidak didukung: {suffix}. Gunakan .xlsx, .csv, atau .json")


def prepare_frame(df: pd.DataFrame, already_has_header: bool) -> pd.DataFrame:
    """Tentukan header & buang baris/kolom kosong; kembalikan frame bertipe str."""
    df = df.dropna(how="all").dropna(axis=1, how="all")
    df = _empty_if_na(df).astype(str)
    if df.empty:
        return df

    if already_has_header:
        names = []
        seen: dict[str, int] = {}
        for i, col in enumerate(df.columns):
            names.append(normalize_header(col, i, seen))
        data = df.copy()
        data.columns = names
    else:
        h = detect_header_row(df)
        names = []
        seen = {}
        for i in range(df.shape[1]):
            names.append(normalize_header(df.iat[h, i], i, seen))
        data = df.iloc[h + 1 :].copy()
        data.columns = names

    data = data.loc[:, [c for c in data.columns if str(c).strip()]]
    data = data.apply(lambda s: s.str.strip() if s.dtype == object else s)
    data = data[(data != "").any(axis=1)]
    return data.reset_index(drop=True)


def import_frame(conn: sqlite3.Connection, table: str, df: pd.DataFrame,
                 mode: str, already_has_header: bool = False) -> tuple[int, list[tuple[str, str]]]:
    data = prepare_frame(df, already_has_header)
    if data.empty:
        return 0, []

    columns = list(data.columns)
    types = {c: infer_type(data[c].tolist()) for c in columns}

    if mode == "replace":
        conn.execute(f'DROP TABLE IF EXISTS "{table}"')
    defs = ", ".join(f'"{c}" {types[c]}' for c in columns)
    conn.execute(f'CREATE TABLE IF NOT EXISTS "{table}" ({defs})')

    placeholders = ", ".join("?" for _ in columns)
    col_sql = ", ".join(f'"{c}"' for c in columns)
    rows = [tuple(coerce(row[c], types[c]) for c in columns) for _, row in data.iterrows()]
    conn.executemany(f'INSERT INTO "{table}" ({col_sql}) VALUES ({placeholders})', rows)
    conn.commit()
    return len(rows), [(c, types[c]) for c in columns]


def main() -> None:
    ap = argparse.ArgumentParser(description="Impor data ke SQLite")
    ap.add_argument("file", help="File .xlsx / .csv / .json")
    ap.add_argument("--db", default=str(BASE_DIR / "data" / "demo.db"), help="File SQLite tujuan")
    ap.add_argument("--table", default=None, help="Nama tabel (default: nama sheet/file)")
    ap.add_argument("--sheet", default=None, help="Hanya sheet tertentu")
    ap.add_argument("--mode", choices=["append", "replace"], default="replace")
    args = ap.parse_args()

    src = Path(args.file).expanduser()
    if not src.exists():
        sys.exit(f"File tidak ditemukan: {src}")
    db_path = Path(args.db).expanduser()
    if not db_path.is_absolute():
        db_path = BASE_DIR / db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)

    frames = read_frames(src)
    if args.sheet:
        frames = [(n, f, h) for n, f, h in frames if str(n) == args.sheet]
        if not frames:
            sys.exit(f"Sheet '{args.sheet}' tidak ada di file tersebut.")

    conn = sqlite3.connect(db_path)
    try:
        total = 0
        for i, (name, df, has_header) in enumerate(frames):
            table = args.table if (i == 0 and args.table) else sanitize(name, f"tabel_{i + 1}")
            n, types = import_frame(conn, table, df, args.mode, has_header)
            total += n
            if n:
                pretty = ", ".join(f"{c}:{t}" for c, t in types[:8])
                more = "" if len(types) <= 8 else f" … (+{len(types) - 8} kolom)"
                print(f"  ✔ tabel '{table}' — {n} baris, {len(types)} kolom")
                print(f"      {pretty}{more}")
            else:
                print(f"  - sheet '{name}' kosong, dilewati")
    finally:
        conn.close()

    print(f"\nSelesai. {total} baris masuk ke {db_path}")
    print("Langkah berikutnya:")
    print(f'  1. Set "db_path" ke path file .db di atas pada config.json.')
    print("  2. Jalankan: python app.py")


if __name__ == "__main__":
    main()
