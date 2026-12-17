"""Ekstrak guideline planogram (PPTX) menjadi teks + gambar rujukan.

Hasil:
  standar/<nama>/guideline.json   -> teks & tabel per slide
  standar/<nama>/img/             -> gambar yang tertanam di slide
  standar/<nama>/slides/          -> render tiap slide (bila LibreOffice tersedia)

Jalankan:
    python baca_guideline.py --pptx "D:\\...\\C01 Series Display Guideline.pptx" --nama c01
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

BASE_DIR = Path(__file__).resolve().parent


def shape_texts(shape) -> list[str]:
    out: list[str] = []
    if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
        for para in shape.text_frame.paragraphs:
            text = "".join(run.text for run in para.runs).strip()
            if text:
                out.append(text)
    return out


def table_rows(shape) -> list[list[str]]:
    rows: list[list[str]] = []
    if getattr(shape, "has_table", False) and shape.has_table:
        for row in shape.table.rows:
            rows.append([cell.text.strip() for cell in row.cells])
    return rows


def walk(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from walk(shape.shapes)
        else:
            yield shape


def find_soffice() -> str | None:
    for candidate in (
        r"C:\Program Files\LibreOffice\program\soffice.exe",
        r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
    ):
        if Path(candidate).exists():
            return candidate
    return shutil.which("soffice")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pptx", required=True)
    ap.add_argument("--nama", default="c01")
    ap.add_argument("--render", action="store_true", help="render slide ke PNG via LibreOffice")
    args = ap.parse_args()

    src = Path(args.pptx)
    if not src.exists():
        raise SystemExit(f"File tidak ditemukan: {src}")
    out_dir = BASE_DIR / "standar" / args.nama
    img_dir = out_dir / "img"
    img_dir.mkdir(parents=True, exist_ok=True)

    prs = Presentation(src)
    slides: list[dict] = []
    total_img = 0

    for index, slide in enumerate(prs.slides, 1):
        texts: list[str] = []
        tables: list[list[list[str]]] = []
        images: list[str] = []

        for shape in walk(slide.shapes):
            texts.extend(shape_texts(shape))
            if getattr(shape, "has_table", False) and shape.has_table:
                rows = table_rows(shape)
                if rows:
                    tables.append(rows)
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    blob = shape.image.blob
                    ext = shape.image.ext or "png"
                except Exception:  # noqa: BLE001
                    continue
                if len(blob) < 8_000:  # lewati ikon kecil
                    continue
                total_img += 1
                name = f"slide{index:02d}_{len(images) + 1}.{ext}"
                (img_dir / name).write_bytes(blob)
                images.append(name)

        title = texts[0] if texts else ""
        slides.append({
            "slide": index,
            "title": title,
            "texts": texts,
            "tables": tables,
            "images": images,
            "notes": slide.notes_slide.notes_text_frame.text.strip()
            if slide.has_notes_slide else "",
        })

    payload = {
        "source": str(src),
        "nama": args.nama,
        "slide_count": len(slides),
        "image_count": total_img,
        "slides": slides,
    }
    (out_dir / "guideline.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    print(f"Slide       : {len(slides)}")
    print(f"Gambar      : {total_img} disimpan di {img_dir}")
    print(f"JSON        : {out_dir / 'guideline.json'}")

    if args.render:
        soffice = find_soffice()
        if not soffice:
            print("! LibreOffice tidak ditemukan, render dilewati")
            return
        slides_dir = out_dir / "slides"
        slides_dir.mkdir(parents=True, exist_ok=True)
        subprocess.run(
            [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(src)],
            check=False, timeout=300,
        )
        pdf = out_dir / (src.stem + ".pdf")
        if pdf.exists():
            subprocess.run(
                [soffice, "--headless", "--convert-to", "png", "--outdir", str(slides_dir), str(pdf)],
                check=False, timeout=300,
            )
            print(f"Render      : {slides_dir} ({len(list(slides_dir.glob('*.png')))} file)")


if __name__ == "__main__":
    main()
