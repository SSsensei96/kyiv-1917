#!/usr/bin/env python3
"""Count words across .md files.

Usage:
    python mdwc.py <dir_or_file> [...] [--raw] [--sort] [--csv out.csv]

By default, markdown syntax (code blocks, links, headings, emphasis,
HTML tags, front matter) is stripped before counting. Use --raw to
count the file exactly as written.
"""

import argparse
import csv
import re
import sys
from pathlib import Path

FENCE = re.compile(r"^```.*?^```", re.S | re.M)
FRONT_MATTER = re.compile(r"\A---\n.*?\n---\n", re.S)
INLINE_CODE = re.compile(r"`[^`]*`")
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
LINK = re.compile(r"\[([^\]]*)\]\([^)]*\)")
HTML_TAG = re.compile(r"<[^>]+>")
ATX = re.compile(r"^\s{0,3}#{1,6}\s+", re.M)
EMPHASIS = re.compile(r"[*_~]{1,3}")
# A "word" is any run of letters/digits, apostrophes and hyphens allowed
# inside. \w covers Cyrillic and other non-Latin scripts.
WORD = re.compile(r"[^\W\d_]+(?:['’\-][^\W\d_]+)*|\d+", re.U)


def strip_markdown(text: str) -> str:
    text = FRONT_MATTER.sub("", text)
    text = FENCE.sub("", text)
    text = INLINE_CODE.sub(" ", text)
    text = IMAGE.sub(" ", text)
    text = LINK.sub(r"\1", text)
    text = HTML_TAG.sub(" ", text)
    text = ATX.sub("", text)
    text = EMPHASIS.sub("", text)
    return text


def count_file(path: Path, raw: bool) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    if not raw:
        text = strip_markdown(text)
    return len(WORD.findall(text))


def gather(targets) -> list:
    files = []
    for t in targets:
        p = Path(t)
        if p.is_dir():
            files.extend(sorted(p.rglob("*.md")))
        elif p.is_file():
            files.append(p)
        else:
            print(f"skipping (not found): {t}", file=sys.stderr)
    return files


def main():
    ap = argparse.ArgumentParser(description="Count words across .md files.")
    ap.add_argument("targets", nargs="+", help="files and/or directories")
    ap.add_argument("--raw", action="store_true",
                    help="don't strip markdown syntax before counting")
    ap.add_argument("--sort", action="store_true",
                    help="sort output by word count, largest first")
    ap.add_argument("--csv", metavar="PATH", help="also write results to CSV")
    args = ap.parse_args()

    files = gather(args.targets)
    if not files:
        sys.exit("no .md files found")

    rows = [(str(p), count_file(p, args.raw)) for p in files]
    if args.sort:
        rows.sort(key=lambda r: r[1], reverse=True)

    width = max(len(name) for name, _ in rows)
    for name, n in rows:
        print(f"{name:<{width}}  {n:>8,}")

    total = sum(n for _, n in rows)
    print("-" * (width + 10))
    print(f"{'TOTAL (' + str(len(rows)) + ' files)':<{width}}  {total:>8,}")

    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["file", "words"])
            w.writerows(rows)
            w.writerow(["TOTAL", total])


if __name__ == "__main__":
    main()