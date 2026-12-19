#!/usr/bin/env python3
"""Search and download from Digitarq (digitarq.arquivos.pt) through its JSON API.

Standard library only. No browser needed for search, details, book listing or images.

Commands:
  search   Run a search and print one line per hit (or JSON/CSV).
  details  Print the description of one record.
  files    List the image files (fileIds) of a digitized book.
  image    Download one image by fileId.

Examples:
  digitarq_api.py search --field title --query "passaporte" --year-from YYYY --year-to YYYY
  digitarq_api.py search --field description --query "<full name>" --csv out.csv
  digitarq_api.py search --field title --query passageiros --sort-desc --max-results 200
  digitarq_api.py details RECORD_ID
  digitarq_api.py files PARENT_ID
  digitarq_api.py image FILE_ID out.jpg

Known behavior (observed, not documented by Digitarq):
  - Search field names that work: "title" and "description". "ALL" is rejected (INVALID_FILTER).
  - Page size is capped at 10. Paging beyond roughly 500 results returns nothing useful, so to reach
    the far end of a large result set run the same query with --sort-desc and with --sort-asc.
  - Sorting works with sortField=dateInitial or referenceCode (asc or desc). sortField=date is rejected.
  - Year filtering here is client-side on the production date, so combine it with sorting.
  - Image files come back as 2250x1500 JPEG even when the content-type says tiff.
  - The file listing of a book (files command) returns only the first 10 files; use the viewer
    URL and selectedFile ids to reach further pages.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Iterator

BASE = "https://digitarq.arquivos.pt"
PAGE_SIZE = 10
PAGING_LIMIT = 500
HEADERS = {"User-Agent": "Mozilla/5.0 (genealogy research script)", "Accept": "application/json"}


def _request(url: str, data: dict[str, Any] | None = None, retries: int = 3) -> bytes:
    body = json.dumps(data).encode() if data is not None else None
    headers = dict(HEADERS)
    if body is not None:
        headers["Content-Type"] = "application/json"
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
        except (urllib.error.URLError, TimeoutError) as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"request failed: {url}: {last}")


def _first(value: Any) -> Any:
    """Digitarq wraps many values as {'id':..., 'value':..., 'class':...}."""
    if isinstance(value, dict):
        return value.get("value")
    return value


def search_page(field: str, query: str, offset: int, sort_field: str, sort_order: str,
                search_type: str = "ALL_WORD") -> dict[str, Any]:
    url = (f"{BASE}/api/docs/advancedSearch?isAdvancedSearch=false&sortField={sort_field}"
           f"&sortOrder={sort_order}&fromIndex={offset}&max={PAGE_SIZE}")
    payload = {"fields": [{"field": field, "searchType": search_type, "query": query}], "entities": []}
    return json.loads(_request(url, payload))


def iter_hits(field: str, query: str, sort_field: str = "dateInitial", sort_order: str = "asc",
              search_type: str = "ALL_WORD", limit: int = PAGING_LIMIT, workers: int = 8,
              label: str = "") -> Iterator[dict[str, Any]]:
    """Yield hits page by page. Pages are fetched in parallel; progress goes to stderr."""
    from concurrent.futures import ThreadPoolExecutor

    first = search_page(field, query, 0, sort_field, sort_order, search_type)
    if "detail" in first:
        raise RuntimeError(f"Digitarq rejected the query: {first['detail']}")
    total = int(first.get("total", 0))
    end = min(total, limit, PAGING_LIMIT)
    print(f"[{label or field}:{sort_order}] total {total}, fetching {end}", file=sys.stderr, flush=True)
    yield from first.get("results", [])
    offsets = list(range(PAGE_SIZE, end, PAGE_SIZE))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(search_page, field, query, o, sort_field, sort_order, search_type) for o in offsets]
        for n, fut in enumerate(futures, 1):
            yield from fut.result().get("results", [])
            if n % 10 == 0:
                print(f"[{label or field}:{sort_order}] {n * PAGE_SIZE}/{end}", file=sys.stderr, flush=True)


def flatten(item: dict[str, Any]) -> dict[str, Any]:
    prod = (item.get("dates") or {}).get("production") or {}
    return {
        "id": item.get("id"),
        "reference": _first(item.get("referenceCode")),
        "archive": item.get("archiveCode"),
        "level": _first(item.get("descriptionLevel")),
        "date_initial": _first(prod.get("dateInitial")),
        "date_final": _first(prod.get("dateFinal")),
        "title": ((item.get("titles") or [{}])[0].get("value")) or "",
        "files": item.get("filesCount"),
        "url": f"{BASE}/details?id={item.get('id')}",
    }


def cmd_search(args: argparse.Namespace) -> int:
    rows: list[dict[str, Any]] = []
    orders = ["desc"] if args.sort_desc else ["asc"]
    if args.both_ends:
        orders = ["asc", "desc"]
    seen: set[str] = set()
    total: int | None = None
    for order in orders:
        for item in iter_hits(args.field, args.query, args.sort_field, order, args.search_type, args.max_results, label=args.query):
            row = flatten(item)
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            year = (row["date_initial"] or "")[:4]
            if args.year_from and (not year.isdigit() or int(year) < args.year_from):
                continue
            if args.year_to and (not year.isdigit() or int(year) > args.year_to):
                continue
            rows.append(row)
        if total is None:
            total = search_page(args.field, args.query, 0, args.sort_field, order, args.search_type).get("total")
        print(f"[{args.query}] {order} done, kept so far: {len(rows)}", file=sys.stderr, flush=True)
    print(f"# total reported by Digitarq: {total}; kept after filters: {len(rows)}", file=sys.stderr)
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=list(rows[0].keys()) if rows else ["id"])
            writer.writeheader()
            writer.writerows(rows)
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for r in rows:
            print(f"{r['date_initial'] or '?':10}  {r['reference'] or '':40}  {r['id']}  [{r['files']} img]  {r['title']}")
    return 0


def cmd_details(args: argparse.Namespace) -> int:
    url = f"{BASE}/api/docs/details/{args.id}?down=1&childrens={args.id}&fromIndex=0&max=1"
    data = json.loads(_request(url))
    print(json.dumps(data, ensure_ascii=False, indent=1))
    return 0


def cmd_files(args: argparse.Namespace) -> int:
    data = json.loads(_request(f"{BASE}/api/rdigital/{args.parent_id}"))
    print(json.dumps(data, ensure_ascii=False, indent=1))
    return 0


def cmd_image(args: argparse.Namespace) -> int:
    blob = _request(f"{BASE}/rdigital/dissemination?fileId={args.file_id}")
    with open(args.out, "wb") as fh:
        fh.write(blob)
    print(f"saved {len(blob)} bytes to {args.out}", file=sys.stderr)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("search")
    s.add_argument("--field", default="title", choices=["title", "description"])
    s.add_argument("--query", required=True)
    s.add_argument("--search-type", default="ALL_WORD")
    s.add_argument("--sort-field", default="dateInitial", choices=["dateInitial", "referenceCode"])
    s.add_argument("--sort-desc", action="store_true")
    s.add_argument("--both-ends", action="store_true", help="run ascending and descending to pass the paging limit")
    s.add_argument("--max-results", type=int, default=PAGING_LIMIT)
    s.add_argument("--year-from", type=int)
    s.add_argument("--year-to", type=int)
    s.add_argument("--json", action="store_true")
    s.add_argument("--csv")
    s.set_defaults(fn=cmd_search)

    d = sub.add_parser("details")
    d.add_argument("id")
    d.set_defaults(fn=cmd_details)

    f = sub.add_parser("files")
    f.add_argument("parent_id")
    f.set_defaults(fn=cmd_files)

    i = sub.add_parser("image")
    i.add_argument("file_id")
    i.add_argument("out")
    i.set_defaults(fn=cmd_image)

    args = ap.parse_args()
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
