#!/usr/bin/env python3
"""Build, download and montage SIAN (Arquivo Nacional) digitized book PDFs.

Usage:
  sian_pdf.py url   FUNDO SUBFUNDO SERIES NUMBER [--doc 1 --docs 1]
  sian_pdf.py get   FUNDO SUBFUNDO SERIES NUMBER OUT_DIR [--doc 1 --docs 1]
  sian_pdf.py montage PDF OUT_PREFIX --first 1 --last 12 \
      --crop 0.0,0.0,1.0,0.35 --cols 2 --dpi 110 --max-width 1800

Examples:
  sian_pdf.py url FUNDO SUBFUNDO LTN NUMBER
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

BASE = "http://imagem.sian.an.gov.br/acervo/derivadas"


def build_url(fundo: str, sub: str, series: str, number: int, doc: int = 1, docs: int = 1) -> str:
    stem = f"BR_RJANRIO_{fundo}_{sub}_{series}_{number:04d}"
    return f"{BASE}/BR_RJANRIO_{fundo}/{sub}/{series}/{number:04d}/{stem}_d{doc:04d}de{docs:04d}.pdf"


def download(url: str, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / url.rsplit("/", 1)[1]
    with urllib.request.urlopen(url, timeout=120) as resp, open(target, "wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)
    return target


def render_pages(pdf: Path, first: int, last: int, dpi: int, workdir: Path) -> list[Path]:
    prefix = workdir / "p"
    subprocess.run(
        ["pdftoppm", "-jpeg", "-jpegopt", "quality=80", "-r", str(dpi),
         "-f", str(first), "-l", str(last), str(pdf), str(prefix)],
        check=True,
    )
    return sorted(workdir.glob("p-*.jpg"))


def montage(pdf: Path, out_prefix: str, first: int, last: int, crop: tuple[float, float, float, float],
            cols: int, dpi: int, max_width: int, per_image: int) -> list[Path]:
    from PIL import Image, ImageDraw

    outputs: list[Path] = []
    with tempfile.TemporaryDirectory() as tmp:
        pages = render_pages(pdf, first, last, dpi, Path(tmp))
        crops = []
        for idx, page_path in enumerate(pages, start=first):
            img = Image.open(page_path)
            w, h = img.size
            box = (int(crop[0] * w), int(crop[1] * h), int(crop[2] * w), int(crop[3] * h))
            piece = img.crop(box).convert("RGB")
            ImageDraw.Draw(piece).text((4, 4), f"p{idx}", fill=(255, 0, 0))
            crops.append(piece)
        for start in range(0, len(crops), per_image):
            group = crops[start:start + per_image]
            cw, ch = group[0].size
            rows = (len(group) + cols - 1) // cols
            sheet = Image.new("RGB", (cw * cols, ch * rows), "white")
            for i, piece in enumerate(group):
                sheet.paste(piece, ((i % cols) * cw, (i // cols) * ch))
            if sheet.width > max_width:
                ratio = max_width / sheet.width
                sheet = sheet.resize((max_width, int(sheet.height * ratio)))
            out = Path(f"{out_prefix}_{start // per_image + 1}.jpg")
            sheet.save(out, quality=75)
            outputs.append(out)
    return outputs


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("url", "get"):
        p = sub.add_parser(name)
        p.add_argument("fundo")
        p.add_argument("subfundo")
        p.add_argument("series")
        p.add_argument("number", type=int)
        if name == "get":
            p.add_argument("out_dir", type=Path)
        p.add_argument("--doc", type=int, default=1)
        p.add_argument("--docs", type=int, default=1)
    m = sub.add_parser("montage")
    m.add_argument("pdf", type=Path)
    m.add_argument("out_prefix")
    m.add_argument("--first", type=int, required=True)
    m.add_argument("--last", type=int, required=True)
    m.add_argument("--crop", default="0,0,1,1", help="x0,y0,x1,y1 as page fractions")
    m.add_argument("--cols", type=int, default=2)
    m.add_argument("--dpi", type=int, default=110)
    m.add_argument("--max-width", type=int, default=1800)
    m.add_argument("--per-image", type=int, default=8)
    a = ap.parse_args()

    if a.cmd == "url":
        print(build_url(a.fundo, a.subfundo, a.series, a.number, a.doc, a.docs))
    elif a.cmd == "get":
        print(download(build_url(a.fundo, a.subfundo, a.series, a.number, a.doc, a.docs), a.out_dir))
    else:
        box = tuple(float(v) for v in a.crop.split(","))
        for out in montage(a.pdf, a.out_prefix, a.first, a.last, box, a.cols, a.dpi, a.max_width, a.per_image):
            print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
