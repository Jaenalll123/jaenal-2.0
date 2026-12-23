#!/bin/sh
set -e

# Siapkan snapshot data penuh + foto untuk demo online.
python - <<'PY'
import gzip
import shutil
import zipfile
from pathlib import Path

base = Path("data")
full = base / "demo" / "full"
for name in ("aset_branding.db", "brandstore.db", "belanja_supplier.db"):
    dst = base / name
    src = full / (name + ".gz")
    if not dst.exists() and src.exists():
        with gzip.open(src, "rb") as f_in, open(dst, "wb") as f_out:
            shutil.copyfileobj(f_in, f_out)

assets = base / "demo" / "assets.zip"
if assets.exists() and (not (base / "foto").exists() or not (base / "posm").exists()):
    with zipfile.ZipFile(assets) as z:
        z.extractall(base)
PY

cp config.demo.json config.json
exec python app.py --host 0.0.0.0 --port "${PORT:-8000}" --no-browser
