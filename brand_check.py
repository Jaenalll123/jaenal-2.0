"""Pemeriksaan otomatis foto brand store terhadap planogram C01."""

from __future__ import annotations

from typing import Any

import agent
import vision

POP_WAJIB = ["Lightbox", "Meja Demo", "Showcase", "LED Poster", "Props"]

POSM_C01 = [
    "Poster / KT Board",
    "Tentcard",
    "New Product Stand",
    "Brosur",
    "Dummy Box",
    "Baloon",
    "Product Highlighter",
    "Price Card",
]

SYSTEM = """Anda auditor display retail realme yang teliti dan konservatif.

Tugas: periksa foto display toko brand store dan tentukan keberadaan setiap material.

ATURAN:
- Nilai HANYA berdasarkan yang terlihat. Jangan berasumsi.
- Beberapa foto = satu display dari sudut berbeda; gunakan bukti dari foto mana pun.
- Jika tidak terlihat / terpotong / gelap, pakai status "tidak_terlihat".
- "ada" hanya bila bukti visual jelas; "tidak_standar" bila ada tetapi posisi/ukuran/visual salah.
- Jangan mengarang jumlah unit yang tidak bisa dihitung.

Balas HANYA JSON valid:
{
 "items": [
   {"nama": "<persis dari daftar>", "kategori": "POP|POSM", "status": "ada|tidak_standar|tidak_ada|tidak_terlihat",
    "bukti": "<maks 15 kata>", "keyakinan": 0.0}
 ],
 "temuan_baru": [
   {"nama": "<material lain yang terlihat>", "kategori": "Outdoor|POP|POSM|Lainnya", "catatan": "<singkat>"}
 ],
 "ringkasan": "<2-3 kalimat>"
}"""


def daftar_material(toko: dict | None = None) -> list[dict]:
    items = [{"nama": n, "kategori": "POP", "wajib": True} for n in POP_WAJIB]
    items += [{"nama": n, "kategori": "POSM", "wajib": True} for n in POSM_C01]
    return items


def bangun_prompt(material: list[dict]) -> str:
    pop = "\n".join(f"- {m['nama']}" for m in material if m["kategori"] == "POP")
    posm = "\n".join(f"- {m['nama']}" for m in material if m["kategori"] == "POSM")
    return (
        "Periksa display toko brand store realme pada foto berikut.\n\n"
        "POP WAJIB (material utama):\n" + pop + "\n\n"
        "POSM WAJIB untuk produk baru C01:\n" + posm + "\n\n"
        "Untuk setiap material di atas, isi status dan bukti. "
        "Tambahkan material lain yang terlihat di temuan_baru."
    )


def analisis(a: agent.Asisten, blobs: list[bytes], toko: dict | None = None) -> dict[str, Any]:
    if not blobs:
        raise ValueError("Tidak ada foto untuk dianalisis.")
    if len(blobs) > 8:
        raise ValueError("Maksimal 8 foto.")

    material = daftar_material(toko)
    content: list[dict[str, Any]] = [{
        "type": "text",
        "text": bangun_prompt(material) + f"\n\nJUMLAH FOTO: {len(blobs)}.",
    }]
    for blob in blobs:
        b64 = vision.encode_image_bytes(blob)
        content.append({"type": "image_url",
                        "image_url": {"url": "data:image/jpeg;base64," + b64}})

    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]
    raw = vision.vision_call(a, messages)
    parsed = agent._extract_json(raw)
    if not parsed or "items" not in parsed:
        raise ValueError("Model tidak mengembalikan hasil yang bisa dibaca.")

    hasil = []
    peta = {str(x.get("nama", "")).strip().lower(): x for x in parsed.get("items") or []}
    bobot = {"ada": 1.0, "tidak_standar": 0.5, "tidak_ada": 0.0, "tidak_terlihat": 0.0}
    total_bobot = 0.0
    skor_pop = []
    skor_posm = []
    for m in material:
        x = peta.get(m["nama"].lower(), {})
        status = str(x.get("status") or "tidak_terlihat").lower()
        if status not in bobot:
            status = "tidak_terlihat"
        nilai = bobot[status]
        total_bobot += nilai
        (skor_pop if m["kategori"] == "POP" else skor_posm).append(nilai)
        hasil.append({
            "nama": m["nama"], "kategori": m["kategori"], "wajib": True,
            "status": status, "bukti": str(x.get("bukti") or "")[:140],
            "keyakinan": x.get("keyakinan"),
        })

    for t in parsed.get("temuan_baru") or []:
        nama = str(t.get("nama") or "").strip()
        if not nama:
            continue
        hasil.append({"nama": nama, "kategori": str(t.get("kategori") or "Lainnya"),
                      "wajib": False, "status": "ada",
                      "bukti": str(t.get("catatan") or "")[:140], "keyakinan": None})

    skor = round(total_bobot / len(material) * 100, 1) if material else 0
    return {
        "items": hasil,
        "skor": skor,
        "pop_persen": round(sum(skor_pop) / len(skor_pop) * 100, 1) if skor_pop else None,
        "posm_persen": round(sum(skor_posm) / len(skor_posm) * 100, 1) if skor_posm else None,
        "ringkasan": str(parsed.get("ringkasan") or "").strip(),
        "jumlah_foto": len(blobs),
        "jumlah_temuan": sum(1 for x in hasil if not x["wajib"]),
    }
