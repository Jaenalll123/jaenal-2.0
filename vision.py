"""Analisis foto display terhadap standar planogram (vision), dipakai CLI & web."""

from __future__ import annotations

import base64
import io
import json
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

import agent

BASE_DIR = Path(__file__).resolve().parent
STANDAR_PATH = BASE_DIR / "standar" / "c01" / "standar_planogram.json"
MAX_SIDE = 1568
MAX_BYTES = 12 * 1024 * 1024

SYSTEM = """Anda adalah auditor display retail realme yang teliti dan konservatif.

Tugas: nilai foto display toko terhadap standar planogram C01 yang diberikan.

ATURAN PENILAIAN:
- Nilai HANYA berdasarkan yang terlihat di foto. Jangan berasumsi.
- Bila ada beberapa foto, anggap semuanya satu display yang sama dari sudut berbeda.
  Gunakan informasi dari foto mana pun; sebut "foto 2" bila bukti berasal dari foto tertentu.
- Jika objek tidak terlihat di SEMUA foto / terpotong / terlalu gelap, jawab "ragu" atau "na".
- "sesuai" hanya jika bukti visual jelas. "tidak" jika jelas melanggar.
- Sebutkan bukti singkat berbasis posisi di foto (kiri/kanan/depan/atas).
- Jangan mengarang jumlah unit yang tidak bisa dihitung.

Balas HANYA dengan JSON valid, tanpa teks lain:
{
  "temuan": [
    {"id": "<kode kriteria>", "status": "sesuai|tidak|ragu|na", "bukti": "<singkat, maks 20 kata>"}
  ],
  "ringkasan": "<2-3 kalimat bahasa Indonesia>",
  "keyakinan": 0.0
}"""


def load_standar(path: Path | None = None) -> dict[str, Any]:
    return json.loads((path or STANDAR_PATH).read_text(encoding="utf-8"))


def tipe_list(standar: dict[str, Any]) -> list[dict[str, str]]:
    return [{"id": k, "label": v.get("nama", k)} for k, v in standar["per_tipe_toko"].items()]


def build_prompt(standar: dict[str, Any], tipe: str) -> str:
    tipe_info = standar["per_tipe_toko"].get(tipe, {})
    lines = [
        f"Standar: {standar['judul']} (versi {standar['versi']}).",
        "",
        "PRINSIP:",
        *[f"- {p}" for p in standar["prinsip"]],
        "",
        "LARANGAN:",
        *[f"- {p}" for p in standar["larangan"]],
    ]
    if tipe_info:
        lines += [
            "",
            f"TIPE TOKO YANG DIFOTO: {tipe_info.get('nama', tipe)}",
            "Material yang seharusnya ada:",
            *[f"- {m}" for m in tipe_info.get("material", [])],
        ]
        if tipe_info.get("catatan"):
            lines += ["Catatan:", *[f"- {c}" for c in tipe_info["catatan"]]]

    lines += ["", "KRITERIA PENILAIAN (gunakan id persis):"]
    for item in standar["checklist_audit"]:
        lines.append(f"- {item['id']} (bobot {item['bobot']}): {item['kriteria']}")

    lines += [
        "",
        'Kembalikan satu temuan untuk SETIAP id di atas.',
        'Gunakan "na" bila kriteria tidak relevan untuk tipe toko ini.',
    ]
    return "\n".join(lines)


def encode_image_bytes(data: bytes) -> str:
    """Kecilkan gambar lalu kembalikan base64 JPEG (tanpa prefix data URL)."""
    from PIL import Image

    if len(data) > MAX_BYTES:
        raise ValueError("Ukuran gambar terlalu besar (maks 12 MB).")
    with Image.open(io.BytesIO(data)) as img:
        img = img.convert("RGB")
        img.thumbnail((MAX_SIDE, MAX_SIDE))
        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85)
    return base64.b64encode(buffer.getvalue()).decode("ascii")


def decode_data_url(value: str) -> bytes:
    """Terima data URL (data:image/...;base64,xxx) atau base64 murni."""
    if not value:
        raise ValueError("Gambar kosong.")
    if value.startswith("data:"):
        _, _, payload = value.partition(",")
    else:
        payload = value
    try:
        return base64.b64decode(payload, validate=False)
    except Exception as exc:  # noqa: BLE001
        raise ValueError(f"Base64 tidak valid: {exc}") from exc


def vision_call(a: agent.Asisten, messages: list[dict], timeout: int = 180) -> str:
    base = str(a.cfg.get("base_url") or "").rstrip("/")
    if not base:
        raise agent.LLMError("base_url belum diisi di Pengaturan.")
    url = base + "/chat/completions"
    last: Exception | None = None

    for model in a._model_chain():
        payload = {"model": model, "messages": messages, "temperature": 0, "stream": False}
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json",
                     "Authorization": f"Bearer {a.api_key}"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            return str(data["choices"][0]["message"]["content"])
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:  # noqa: BLE001
                detail = ""
            error = agent.LLMError(f"HTTP {exc.code} dari penyedia AI. {detail}")
            last = error
            if not a._retryable(error):
                raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise agent.LLMError(f"Gagal menghubungi penyedia AI: {exc}") from exc
    raise agent.LLMError(str(last) if last else "Tidak ada model yang dapat dipakai.")


def score_findings(standar: dict[str, Any], temuan: list[dict]) -> tuple[float, str, dict[str, str]]:
    bobot = {c["id"]: c["bobot"] for c in standar["checklist_audit"]}
    nilai = {"sesuai": 1.0, "ragu": 0.5, "tidak": 0.0}
    total_bobot = 0.0
    total_nilai = 0.0
    ringkas: dict[str, str] = {}

    for item in temuan:
        kode = str(item.get("id", "")).upper()
        status = str(item.get("status", "")).lower()
        if kode not in bobot or status not in nilai:
            continue
        ringkas[kode] = status
        total_bobot += bobot[kode]
        total_nilai += bobot[kode] * nilai[status]

    if total_bobot == 0:
        return 0.0, "Tidak terverifikasi", ringkas
    skor = round(total_nilai / total_bobot * 100, 1)
    if skor >= 85:
        status = "Sesuai"
    elif skor >= 60:
        status = "Perlu perbaikan"
    else:
        status = "Tidak sesuai"
    return skor, status, ringkas


def audit_images(a: agent.Asisten, blobs: list[bytes], tipe: str,
                 standar: dict[str, Any] | None = None) -> dict[str, Any]:
    """Analisis satu atau beberapa foto (sudut berbeda) dalam satu penilaian."""
    standar = standar or load_standar()
    if tipe not in standar["per_tipe_toko"]:
        raise ValueError(f"Tipe toko tidak dikenal: {tipe}")
    if not blobs:
        raise ValueError("Tidak ada foto untuk dianalisis.")
    if len(blobs) > 8:
        raise ValueError("Maksimal 8 foto per audit.")

    content: list[dict[str, Any]] = [{
        "type": "text",
        "text": build_prompt(standar, tipe) + (
            f"\n\nJUMLAH FOTO: {len(blobs)}. Urutannya sesuai urutan gambar."
            if len(blobs) > 1 else ""
        ),
    }]
    for blob in blobs:
        b64 = encode_image_bytes(blob)
        content.append({
            "type": "image_url",
            "image_url": {"url": "data:image/jpeg;base64," + b64},
        })

    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": content}]
    raw = vision_call(a, messages)
    parsed = agent._extract_json(raw)
    if not parsed or "temuan" not in parsed:
        raise ValueError("Model tidak mengembalikan temuan yang bisa dibaca.")

    temuan = parsed.get("temuan") or []
    skor, status, _ = score_findings(standar, temuan)
    return {
        "tipe": tipe,
        "skor": skor,
        "status": status,
        "temuan": temuan,
        "ringkasan": str(parsed.get("ringkasan", "")).strip(),
        "keyakinan": parsed.get("keyakinan"),
        "jumlah_foto": len(blobs),
    }


def audit_bytes(a: agent.Asisten, data: bytes, tipe: str,
                standar: dict[str, Any] | None = None) -> dict[str, Any]:
    """Pembungkus satu gambar (kompatibilitas CLI)."""
    return audit_images(a, [data], tipe, standar)
