#!/usr/bin/env python3
"""Read the cover page (PDF page 1) of SIAN civil registry books with plain OCR.

Every SIAN livro-talao PDF starts with a printed cover that gives the reference code,
the date range of the book, the range of registration numbers and the sheet count.
Reading that cover with tesseract is far cheaper than viewing page images.

Usage:
  sian_cover.py cover  FUNDO SUB SERIES NUMBER [--work DIR]
  sian_cover.py covers FUNDO SUB SERIES FIRST LAST [--work DIR] [--jobs 4]
  sian_cover.py find   FUNDO SUB SERIES --date DD/MM/YYYY --lo N --hi N [--work DIR]
  sian_cover.py find   FUNDO SUB SERIES --reg REGISTRATION_NUMBER --lo N --hi N [--work DIR]

Examples:
  sian_cover.py covers FUNDO SUB LTN FIRST LAST
  sian_cover.py find FUNDO SUB LTN --date DD/MM/YYYY --lo N --hi N
  sian_cover.py find FUNDO SUB LTN --reg REGISTRATION_NUMBER --lo N --hi N

Output is one JSON object per line: number, date_start, date_end (ISO), reg_first,
reg_last, sheets, raw (the OCR lines used), pdf (local path), error (if any).
Dates and numbers come from OCR: confirm a hit by viewing page 4 or the margin of a page.
Books are ordered by registration date, so `find` does a binary search on the cover dates.
Requires pdftoppm and tesseract (with the por language when installed).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

BASE = "http://imagem.sian.an.gov.br/acervo/derivadas"
DATE_RE = re.compile(r"(\d{1,2})\s*/\s*(\d{1,2})\s*/\s*(\d{4})")
REG_RE = re.compile(r"Registro\s*n\S{0,2}\s*(\d+)\s*a\s*(\d+)", re.I)
SHEETS_RE = re.compile(r"FOLHAS\s*:\s*(\d+)", re.I)


def build_url(fundo: str, sub: str, series: str, number: int) -> str:
    stem = f"BR_RJANRIO_{fundo}_{sub}_{series}_{number:04d}"
    return f"{BASE}/BR_RJANRIO_{fundo}/{sub}/{series}/{number:04d}/{stem}_d0001de0001.pdf"


def download(url: str, target: Path, retries: int = 2) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    last: Exception | None = None
    for _ in range(retries + 1):
        try:
            with urllib.request.urlopen(url, timeout=180) as resp, open(target, "wb") as fh:
                while chunk := resp.read(1 << 20):
                    fh.write(chunk)
            if subprocess.run(["pdfinfo", str(target)], capture_output=True).returncode == 0:
                return
            last = RuntimeError("downloaded file is not a readable PDF (truncated by the server or proxy)")
        except Exception as exc:  # noqa: BLE001
            last = exc
    raise RuntimeError(str(last))


def ocr_first_page(pdf: Path) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        prefix = Path(tmp) / "c"
        subprocess.run(["pdftoppm", "-f", "1", "-l", "1", "-r", "200", "-png", str(pdf), str(prefix)],
                       check=True, capture_output=True)
        png = next(Path(tmp).glob("c-*.png"))
        for langs in (["-l", "por"], []):
            res = subprocess.run(["tesseract", str(png), "-", *langs, "--psm", "6"],
                                 capture_output=True, text=True)
            if res.returncode == 0:
                return res.stdout
    raise RuntimeError("tesseract failed")


def parse_cover(text: str) -> dict:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    keep = [ln for ln in lines if re.search(r"REFER|DATA|CONTE|FOLHAS|CIRCUNSCRI|FREGUESIA", ln, re.I)]
    out: dict = {"raw": keep}
    data_line = next((ln for ln in lines if re.match(r"DATA\b", ln, re.I)), "")
    dates = DATE_RE.findall(data_line or text)
    iso = []
    for d, m, y in dates[:2]:
        try:
            iso.append(date(int(y), int(m), int(d)).isoformat())
        except ValueError:
            iso.append(None)
    out["date_start"] = iso[0] if iso else None
    out["date_end"] = iso[1] if len(iso) > 1 else None
    reg = REG_RE.search(text)
    out["reg_first"], out["reg_last"] = (int(reg.group(1)), int(reg.group(2))) if reg else (None, None)
    sheets = SHEETS_RE.search(text)
    out["sheets"] = int(sheets.group(1)) if sheets else None
    return out


def cover(fundo: str, sub: str, series: str, number: int, work: Path) -> dict:
    pdf = work / f"{fundo}_{sub}_{series}_{number:04d}.pdf"
    res: dict = {"number": number, "pdf": str(pdf)}
    try:
        if not pdf.exists() or subprocess.run(["pdfinfo", str(pdf)], capture_output=True).returncode != 0:
            download(build_url(fundo, sub, series, number), pdf)
        res.update(parse_cover(ocr_first_page(pdf)))
    except Exception as exc:  # noqa: BLE001
        res["error"] = str(exc)
    return res


def find(fundo: str, sub: str, series: str, work: Path, lo: int, hi: int,
         target_date: str | None, target_reg: int | None) -> list[dict]:
    seen: list[dict] = []
    want = None
    if target_date:
        d, m, y = (int(v) for v in target_date.split("/"))
        want = date(y, m, d).isoformat()
    cache: dict[int, dict] = {}

    def get(n: int) -> dict:
        if n not in cache:
            cache[n] = cover(fundo, sub, series, n, work)
            seen.append(cache[n])
        return cache[n]

    while lo <= hi:
        mid = (lo + hi) // 2
        c = get(mid)
        if "error" in c or (want and not c.get("date_start")) or (target_reg and not c.get("reg_first")):
            # unreadable cover: probe the neighbour instead of giving up
            alt = mid + 1 if mid + 1 <= hi else mid - 1
            if alt < lo or alt == mid:
                break
            c = get(alt)
            mid = alt
            if "error" in c:
                break
        if want:
            start, end = c.get("date_start"), c.get("date_end") or c.get("date_start")
            if start and start <= want <= (end or start):
                break
            if start and want < start:
                hi = mid - 1
            else:
                lo = mid + 1
        else:
            first, last = c.get("reg_first"), c.get("reg_last")
            if first and first <= target_reg <= last:
                break
            if first and target_reg < first:
                hi = mid - 1
            else:
                lo = mid + 1
    return seen


def main() -> int:
    for tool in ("pdftoppm", "pdfinfo", "tesseract"):
        if not shutil.which(tool):
            print(f"missing tool: {tool}", file=sys.stderr)
            return 2
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("cover", "covers", "find"):
        p = sub.add_parser(name)
        p.add_argument("fundo")
        p.add_argument("subfundo")
        p.add_argument("series")
        p.add_argument("--work", type=Path, default=Path(tempfile.gettempdir()) / "sian_cover")
        if name == "cover":
            p.add_argument("number", type=int)
        elif name == "covers":
            p.add_argument("first", type=int)
            p.add_argument("last", type=int)
            p.add_argument("--jobs", type=int, default=4)
        else:
            p.add_argument("--date", dest="target_date")
            p.add_argument("--reg", type=int, dest="target_reg")
            p.add_argument("--lo", type=int, required=True)
            p.add_argument("--hi", type=int, required=True)
    a = ap.parse_args()
    a.work.mkdir(parents=True, exist_ok=True)

    if a.cmd == "cover":
        print(json.dumps(cover(a.fundo, a.subfundo, a.series, a.number, a.work), ensure_ascii=False))
    elif a.cmd == "covers":
        with ThreadPoolExecutor(max_workers=a.jobs) as ex:
            for res in ex.map(lambda n: cover(a.fundo, a.subfundo, a.series, n, a.work),
                              range(a.first, a.last + 1)):
                print(json.dumps(res, ensure_ascii=False))
    else:
        if bool(a.target_date) == bool(a.target_reg):
            print("give exactly one of --date or --reg", file=sys.stderr)
            return 2
        for res in find(a.fundo, a.subfundo, a.series, a.work, a.lo, a.hi, a.target_date, a.target_reg):
            print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
