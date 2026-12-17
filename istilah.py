"""Kamus istilah internal (sinonim) untuk pencarian stok & aset.

Istilah baku -> daftar alias yang dipakai di lapangan.
Dipakai oleh agent (chat), analisis portal, dan pencarian gudang.
"""

from __future__ import annotations

ISTILAH: dict[str, list[str]] = {
    "showcase": ["showcase", "etalase", "etalase miring", "showcase miring"],
    "meja demo": ["meja demo", "meja", "experience table", "demo table",
                  "demo marble", "marble 2 side", "marble double"],
    "corner": ["corner", "showcase corner", "showcase segitiga", "segitiga"],
    "lightbox": ["lightbox", "integrated lightbox", "neonbox kain", "neon box kain"],
    "visual": ["visual", "kv", "kain visual", "visual cetak", "kain cetak"],
}

# alias -> istilah baku
ALIAS: dict[str, str] = {a: baku for baku, daftar in ISTILAH.items() for a in daftar}


def cari_baku(teks: str) -> str | None:
    """Temukan istilah baku pertama yang muncul dalam teks."""
    t = (teks or "").lower()
    terbaik = None
    for alias, baku in ALIAS.items():
        if alias in t:
            if terbaik is None or len(alias) > len(terbaik[0]):
                terbaik = (alias, baku)
    return terbaik[1] if terbaik else None


def pola_like(baku: str) -> list[str]:
    """Pola LIKE untuk semua alias istilah baku."""
    daftar = ISTILAH.get(baku, [baku])
    return [f"%{a.upper()}%" for a in daftar]


def ringkasan() -> str:
    return "; ".join(f"{baku} = {', '.join(alias)}" for baku, alias in ISTILAH.items())
