#!/usr/bin/env python3
"""Boilerplate ratio of hotel pages (direction v5 11/23 row / plan K5, backlog #31).

Definition (same as the 2026-11-30 measurement): split the visible text of every
content/hotels/*/index.md into sentences; a sentence is "boilerplate" when the
identical sentence appears on MIN_PAGES or more hotel pages. The ratio of a page
is boilerplate characters / all visible characters.

Usage:
  python3 tools/boilerplate_ratio.py                  # summary (median / p10 / p90)
  python3 tools/boilerplate_ratio.py --top 15         # also list the most repeated sentences
  python3 tools/boilerplate_ratio.py --exclude tools/experiments/k1_groups_20261203.json \
      --exclude tools/experiments/k3_groups_20261203.json --max-median 20
        # CI mode: exit 1 when the median over the remaining pages exceeds 20 (%)
Read-only. No network.
"""
import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MIN_PAGES = 25
SCRIPT = re.compile(r"<(script|style)\b.*?</\1>", re.S | re.I)
TAG = re.compile(r"<[^>]+>")
SPLIT = re.compile(r"(?<=[。！？!?])|\n")
DIGITS = re.compile(r"\s+")


def sentences(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    parts = text.split("---", 2)
    body = parts[2] if len(parts) == 3 else text
    body = TAG.sub("\n", SCRIPT.sub("\n", body))
    out = []
    for s in SPLIT.split(body):
        s = DIGITS.sub(" ", s or "").strip()
        if len(s) >= 2:
            out.append(s)
    return out


def excluded(files: list[str]) -> set[str]:
    nos: set[str] = set()
    for f in files:
        data = json.loads(Path(f).read_text(encoding="utf-8"))
        for key in ("treatment", "control"):
            nos |= {str(h["hotelNo"]) for h in data.get(key, [])}
    return nos


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exclude", action="append", default=[], help="experiment group JSON whose hotels are left out of the summary")
    ap.add_argument("--max-median", type=float, help="fail (exit 1) when the median ratio in %% exceeds this")
    ap.add_argument("--top", type=int, default=0, help="list the N most repeated sentences by total characters")
    args = ap.parse_args()

    pages = {p.parent.name: sentences(p) for p in sorted((ROOT / "content/hotels").glob("*/index.md"))}
    df = Counter()
    for sents in pages.values():
        df.update(set(sents))
    skip = excluded(args.exclude)
    ratios = {}
    for no, sents in pages.items():
        total = sum(len(s) for s in sents)
        if no in skip or not total:
            continue
        ratios[no] = 100 * sum(len(s) for s in sents if df[s] >= MIN_PAGES) / total
    vals = sorted(ratios.values())
    q = statistics.quantiles(vals, n=10)
    med = statistics.median(vals)
    print(f"hotel pages: {len(pages)} (measured {len(vals)}, excluded {len(pages) - len(vals)})")
    print(f"boilerplate ratio (sentence on >= {MIN_PAGES} pages): median {med:.1f}% / p10 {q[0]:.1f}% / p90 {q[-1]:.1f}%")
    if args.top:
        weight = Counter({s: n * len(s) for s, n in df.items() if n >= MIN_PAGES})
        for s, w in weight.most_common(args.top):
            print(f"  {df[s]:>4} pages x {len(s):>3} chars  {s[:70]}")
    if args.max_median is not None and med > args.max_median:
        print(f"FAIL: median {med:.1f}% > {args.max_median}%")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
