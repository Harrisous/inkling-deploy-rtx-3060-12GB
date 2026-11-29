#!/usr/bin/env python3
"""Print a Markdown table from the JSON files bench.py wrote.

    ./scripts/summarize.py bench/results/*.json
    ./scripts/summarize.py --order baseline,stock,patched,patched-short bench/results/*.json

One row per file: the median decode speed of each short prompt kind, their mean, the decode speed after each long
document, and how fast the longest document was read. Standard library only.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path


def fmt(x, nd=1):
    return "-" if x is None else f"{x:.{nd}f}"


def load(path: Path) -> dict | None:
    try:
        d = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    if "summary" not in d:
        return None                                  # a sanity-check file, not a speed run
    row = {"label": d.get("label") or path.stem, "kinds": {}, "longs": {}, "read": {}, "found": {}}
    for kind, s in (d.get("summary") or {}).items():
        row["kinds"][kind] = s.get("decode_tps_median")
    row["mean"] = d.get("overall_decode_tps")
    for r in d.get("long_runs") or []:
        if r.get("round") != 0:
            continue
        n = round(int(r.get("prompt_tokens") or 0), -2)   # 4603 and 4607 are the same document
        row["longs"][n] = r.get("decode_tps")
        row["read"][n] = r.get("prompt_tps")
        row["found"][n] = bool(r.get("found_secret"))
    return row


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", type=Path)
    ap.add_argument("--order", default="", help="comma-separated labels, in the order the rows should appear")
    a = ap.parse_args()

    rows = [r for r in (load(p) for p in a.files) if r]
    if not rows:
        print("no speed results in these files", file=sys.stderr)
        return 1
    if a.order:
        want = [x.strip() for x in a.order.split(",") if x.strip()]
        rank = {name: i for i, name in enumerate(want)}
        rows.sort(key=lambda r: (rank.get(r["label"], len(rank)), r["label"]))

    kinds = []
    for r in rows:
        for k in r["kinds"]:
            if k not in kinds:
                kinds.append(k)
    longs = sorted({n for r in rows for n in r["longs"]})

    def k_label(n: int) -> str:
        return f"after {n / 1000:.1f}K"

    head = ["configuration"] + kinds + (["mean"] if kinds else []) + [k_label(n) for n in longs] + (["read tok/s"] if longs else [])
    print("| " + " | ".join(head) + " |")
    print("| --- |" + " ---: |" * (len(head) - 1))
    for r in rows:
        cells = [r["label"]] + [fmt(r["kinds"].get(k)) for k in kinds]
        if kinds:
            cells.append(fmt(r.get("mean")))
        for n in longs:
            v = fmt(r["longs"].get(n))
            if n in r["found"] and not r["found"][n]:
                v += " (wrong answer)"
            cells.append(v)
        if longs:
            reads = [r["read"][n] for n in longs if r["read"].get(n) is not None]
            cells.append(fmt(statistics.median(reads), 0) if reads else "-")
        print("| " + " | ".join(cells) + " |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
