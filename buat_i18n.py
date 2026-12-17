"""Membangun kamus UI multibahasa (ID → EN/ZH) memakai LLM, sekali jalan."""

from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

BASE = Path(__file__).resolve().parent
WEB = BASE / "web"
RAW = BASE / "data" / "i18n_raw.json"
OUT = WEB / "i18n-dict.js"

KEEP = "realme, POSM, KV, ABM, RSM, DM, Erafone, Store Code, SIS, SKU, SPU, NKA"


def env() -> dict:
    hasil = {}
    p = BASE / ".env"
    if p.exists():
        for baris in p.read_text(encoding="utf-8").splitlines():
            if "=" in baris and not baris.strip().startswith("#"):
                k, v = baris.split("=", 1)
                hasil[k.strip()] = v.strip().strip('"')
    return hasil


def kumpulkan() -> list[str]:
    unik = set()
    for f in WEB.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        t = re.sub(r"<script.*?</script>", " ", t, flags=re.S)
        t = re.sub(r"<style.*?</style>", " ", t, flags=re.S)
        for m in re.findall(r">([^<>{}]{3,70})<", t):
            s = " ".join(m.split())
            if re.search(r"[A-Za-z]{3}", s) and not s.startswith("http"):
                unik.add(s)
        for m in re.findall(r'placeholder="([^"]{3,70})"', t):
            unik.add(" ".join(m.split()))
        for m in re.findall(r'<option[^>]*>([^<]{2,60})</option>', t):
            s = " ".join(m.split())
            if re.search(r"[A-Za-z]{3}", s):
                unik.add(s)
    for f in WEB.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        for blok in re.findall(r"<script>(.*?)</script>", t, re.S):
            for m in re.findall(r'["\']([^"\'\n]{4,70})["\']', blok):
                s = " ".join(m.split())
                if (re.search(r"[A-Za-z]{3}", s) and " " in s
                        and not re.search(r"[<>{}=;]|\$\{|http|px|rgba|function|=>", s)
                        and not s.startswith(".")):
                    unik.add(s)
    return sorted(unik)


def panggil(daftar: list[str], kunci: str) -> dict:
    prompt = (
        "Terjemahkan label antarmuka aplikasi dari bahasa Indonesia ke Inggris (en) "
        "dan Mandarin Sederhana (zh). Pertahankan istilah merek/teknsi: " + KEEP + ". "
        "Jangan menerjemahkan angka, kode, atau singkatan. Balas HANYA JSON dengan format "
        '{"<teks asli>": {"en": "...", "zh": "..."}} tanpa penjelasan.\n\n'
        "Daftar:\n" + json.dumps(daftar, ensure_ascii=False)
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
        raise SystemExit("GEMINI_API_KEY tidak ditemukan di .env")

    strings = kumpulkan()
    print("unik:", len(strings))

    hasil: dict[str, dict] = {}
    if RAW.exists():
        hasil = json.loads(RAW.read_text(encoding="utf-8"))
    belum = [s for s in strings if s not in hasil]
    print("belum:", len(belum))

    for i in range(0, len(belum), 35):
        bagian = belum[i:i + 35]
        try:
            d = panggil(bagian, kunci)
            for k, v in d.items():
                if k in strings and isinstance(v, dict):
                    hasil[k] = {"en": str(v.get("en") or ""), "zh": str(v.get("zh") or "")}
            print(f"  {i + len(bagian)}/{len(belum)}")
        except Exception as exc:  # noqa: BLE001
            print("  gagal:", str(exc)[:80])
        time.sleep(1)

    RAW.parent.mkdir(parents=True, exist_ok=True)
    RAW.write_text(json.dumps(hasil, ensure_ascii=False, indent=1), encoding="utf-8")

    isi = json.dumps(hasil, ensure_ascii=False, separators=(",", ":"))
    OUT.write_text("window.I18N_DICT=" + isi + ";\n", encoding="utf-8")
    print("kamus:", len(hasil), "->", OUT)


if __name__ == "__main__":
    main()
