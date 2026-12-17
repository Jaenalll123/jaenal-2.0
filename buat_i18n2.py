"""Kamus tahap 2: string dari HTML, script inline, file JS, dan template berangka."""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

from buat_i18n import env, panggil

BASE = Path(__file__).resolve().parent
WEB = BASE / "web"
RAW = BASE / "data" / "i18n_raw.json"
RAW2 = BASE / "data" / "i18n_tpl.json"
OUT = WEB / "i18n-dict.js"

ANGKA = re.compile(r"\d+(?:[.,]\d+)*%?")
LITERAL = re.compile(r"""['"]([^'"\n]{4,1500})['"]""")
TEMPLATE = re.compile(r"`([^`]{4,4000})`", re.S)
SKIP = re.compile(r"[<>{}=;]|\$\{|http|px|rgba|function|=>|#[0-9a-f]{3}")


def _potong_html(s: str) -> list[str]:
    if "<" not in s:
        return [s]
    bersih = re.sub(r"<[^>]+>", "|", s)
    return [x for x in bersih.split("|") if x.strip()]


def _rapi(s: str) -> str:
    return " ".join(s.split())


def tambah_literal(teks: str, hasil: set[str]) -> None:
    for m in LITERAL.findall(teks) + TEMPLATE.findall(teks):
        for bagian in _potong_html(m):
            s0 = _rapi(bagian)
            if not re.search(r"[A-Za-z]{3}", s0) or " " not in s0:
                continue
            s = re.sub(r"\$\{[^}]*\}", "{n}", s0)
            if SKIP.search(s.replace("{n}", "")):
                continue
            if s.startswith("."):
                continue
            hasil.add(s[:600])


def dari_html() -> set[str]:
    hasil: set[str] = set()
    for f in WEB.glob("*.html"):
        t = f.read_text(encoding="utf-8")
        for m in re.findall(r">([^<>{}]{3,600})<", t):
            s = " ".join(m.split())
            if re.search(r"[A-Za-z]{3}", s):
                hasil.add(s)
        for m in re.findall(r'placeholder="([^"]{3,90})"', t):
            hasil.add(" ".join(m.split()))
        for m in re.findall(r'value="([^"]{3,90})"', t):
            s = " ".join(m.split())
            if re.search(r"[A-Za-z]{3}", s):
                hasil.add(s)
        for blok in re.findall(r"<script>(.*?)</script>", t, re.S):
            tambah_literal(blok, hasil)
    return hasil


def dari_js() -> set[str]:
    hasil: set[str] = set()
    for f in WEB.glob("*.js"):
        if f.name in ("i18n.js", "i18n-dict.js", "auth-ui.js"):
            continue
        t = f.read_text(encoding="utf-8")
        tambah_literal(t, hasil)
        for m in re.findall(r">([^<>{}]{3,600})<", t):
            s = " ".join(m.split())
            if re.search(r"[A-Za-z]{3}", s) and not SKIP.search(s):
                hasil.add(s)
    return hasil


def normalisasi(s: str) -> str:
    return ANGKA.sub("{n}", s)


def main() -> None:
    kunci_api = env().get("GEMINI_API_KEY", "")
    if not kunci_api:
        raise SystemExit("GEMINI_API_KEY tidak ada")

    lama = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else {}
    tpl = json.loads(RAW2.read_text(encoding="utf-8")) if RAW2.exists() else {}

    semua = dari_html() | dari_js()
    print("string unik:", len(semua))

    baru = [s for s in sorted(semua) if s not in lama]
    print("exact baru:", len(baru))
    for i in range(0, len(baru), 30):
        bagian = baru[i:i + 30]
        try:
            d = panggil(bagian, kunci_api)
            for k, v in d.items():
                if k in bagian and isinstance(v, dict):
                    lama[k] = {"en": str(v.get("en") or ""), "zh": str(v.get("zh") or "")}
            print("  exact", min(i + 30, len(baru)))
        except Exception as exc:  # noqa: BLE001
            print("  exact gagal, coba satu-satu:", str(exc)[:50])
            for satu in bagian:
                try:
                    d = panggil([satu], kunci_api)
                    v = d.get(satu)
                    if isinstance(v, dict):
                        lama[satu] = {"en": str(v.get("en") or ""), "zh": str(v.get("zh") or "")}
                except Exception:  # noqa: BLE001
                    pass
                time.sleep(0.5)
        time.sleep(1)
    RAW.write_text(json.dumps(lama, ensure_ascii=False, indent=1), encoding="utf-8")

    templat: dict[str, str] = {}
    for s in semua:
        if ANGKA.search(s):
            templat.setdefault(normalisasi(s), s)
    baru_tpl = [t for t in templat if t not in tpl]
    print("template baru:", len(baru_tpl))
    for i in range(0, len(baru_tpl), 25):
        bagian = baru_tpl[i:i + 25]
        try:
            d = panggil(bagian, kunci_api)
            for k, v in d.items():
                if k in bagian and isinstance(v, dict):
                    tpl[k] = {"en": str(v.get("en") or ""), "zh": str(v.get("zh") or "")}
            print("  tpl", min(i + 25, len(baru_tpl)))
        except Exception as exc:  # noqa: BLE001
            print("  tpl gagal:", str(exc)[:70])
        time.sleep(1)
    RAW2.write_text(json.dumps(tpl, ensure_ascii=False, indent=1), encoding="utf-8")

    extra_p = BASE / "data" / "i18n_extra.json"
    if extra_p.exists():
        extra = json.loads(extra_p.read_text(encoding="utf-8"))
        for k, v in extra.items():
            if isinstance(v, dict) and ("en" in v or "zh" in v):
                lama[k] = {"en": str(v.get("en") or ""), "zh": str(v.get("zh") or "")}

    scope_p = BASE / "data" / "i18n_scope.json"
    scope = json.loads(scope_p.read_text(encoding="utf-8")) if scope_p.exists() else {}

    isi = "window.I18N_DICT=" + json.dumps(lama, ensure_ascii=False, separators=(",", ":")) + ";\n"
    isi += "window.I18N_SCOPE=" + json.dumps(scope, ensure_ascii=False, separators=(",", ":")) + ";\n"
    isi += "window.I18N_TPL=" + json.dumps(tpl, ensure_ascii=False, separators=(",", ":")) + ";\n"
    OUT.write_text(isi, encoding="utf-8")
    print("exact:", len(lama), "| template:", len(tpl), "| KB:", round(OUT.stat().st_size / 1024, 1))


if __name__ == "__main__":
    main()
