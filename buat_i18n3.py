"""Terjemahan tambahan dengan format array (aman untuk teks panjang/berkutip)."""

from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

from buat_i18n import env

BASE = Path(__file__).resolve().parent
RAW = BASE / "data" / "i18n_raw.json"
MISS = BASE / "data" / "i18n_missing.json"


def panggil(daftar: list[str], kunci: str) -> dict:
    prompt = (
        "Translate these Indonesian UI strings to English (en) and Simplified Chinese (zh). "
        "Keep brand/technical terms: realme, POSM, KV, ABM, RSM, DM, Erafone, Store Code, SIS, SKU, SPU, NKA. "
        "Keep numbers and placeholders like {n} unchanged. "
        'Return ONLY a JSON array: [{"i":0,"en":"...","zh":"..."}] with no explanation.\n\n'
        + json.dumps(daftar, ensure_ascii=False)
    )
    body = json.dumps({
        "model": "gemini-3.1-flash-lite",
        "messages": [{"role": "user", "content": prompt}],
        "temperature": 0,
        "max_tokens": 4000,
    }).encode()
    req = urllib.request.Request(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + kunci},
        method="POST")
    with urllib.request.urlopen(req, timeout=180) as r:
        d = json.loads(r.read())
    teks = d["choices"][0]["message"]["content"].strip()
    teks = re.sub(r"^```json\s*|```$", "", teks).strip()
    return json.loads(teks)


def main() -> None:
    kunci = env().get("GEMINI_API_KEY", "")
    if not kunci:
        raise SystemExit("GEMINI_API_KEY tidak ada")
    lama = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    daftar = json.loads(MISS.read_text(encoding="utf-8")) if MISS.exists() else []
    daftar = [s for s in daftar if s not in lama and len(s) <= 600]
    print("perlu diterjemahkan:", len(daftar))

    for i in range(0, len(daftar), 8):
        bagian = daftar[i:i + 8]
        try:
            hasil = panggil(bagian, kunci)
            for item in hasil:
                idx = int(item.get("i", -1))
                if 0 <= idx < len(bagian):
                    lama[bagian[idx]] = {"en": str(item.get("en") or ""),
                                         "zh": str(item.get("zh") or "")}
            print("  ", min(i + 8, len(daftar)))
        except Exception as exc:  # noqa: BLE001
            print("  gagal:", str(exc)[:60])
        time.sleep(0.6)

    RAW.write_text(json.dumps(lama, ensure_ascii=False, indent=1), encoding="utf-8")
    print("total kamus:", len(lama))


if __name__ == "__main__":
    main()
