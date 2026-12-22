#!/usr/bin/env python3
"""
finalize_tier2_phase1.py
========================
Post-annotation deterministic finalization for the 49-page Tier-2 Ground-Truth
benchmark:
  1. Verifies all 49 PAGE XML files are marked `verified=true`.
  2. Normalizes `reading_order` to contiguous `1..N`.
  3. Recomputes sequential `part_index = 1, 2, 3...` in reading order for multi-box
     editorial items sharing an `item_id` (single-box / ad / unlinked -> 1).
  4. Links cross-page continuation pairs across the 7 consecutive `(pA, pB)` pairs
     via shared `article_group_id` (`{issue_id}-grp001`) whenever `pB`'s first
     editorial box continues from previous (`continues_from_prev` / `middle_part`).
  5. Writes updated PAGE XMLs, regenerates all 49 visual QA previews, and rebuilds
     `sample_manifest.tsv`, `regions.tsv`, and `coco_layout.json`.

Usage:
    python finalize_tier2_phase1.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_BENCH_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def finalize_benchmark(bench_dir: Path) -> None:
    manifest_path = bench_dir / "sample_manifest.tsv"
    manifest = list(csv.DictReader(manifest_path.open(encoding="utf-8"), delimiter="\t"))
    if len(manifest) != 49:
        raise SystemExit(f"Expected 49 pages in manifest, found {len(manifest)}")

    pages: dict[str, tuple[dict[str, Any], list[dict[str, Any]]]] = {}
    unverified: list[str] = []

    for mrow in manifest:
        pid = mrow["page_id"]
        pxml = bench_dir / "page_xml" / f"{pid}.page.xml"
        meta, regs = tier2_io.read_page_xml(pxml)
        if not meta["verified"]:
            unverified.append(pid)

        # Normalize reading_order 1..N
        regs.sort(key=lambda r: (int(r["reading_order"]), r["region_id"]))
        for idx, r in enumerate(regs, start=1):
            r["reading_order"] = idx

        # Recompute sequential part_index per item_id in reading order
        part_seen: dict[str, int] = defaultdict(int)
        for r in regs:
            iid = (r.get("item_id") or "").strip()
            tp = r.get("item_type", "article")
            if iid and "," not in iid and tp not in ("advertisement", "illustration"):
                part_seen[iid] += 1
                r["part_index"] = part_seen[iid]
            else:
                r["part_index"] = 1

        pages[pid] = (meta, regs)

    if unverified:
        raise SystemExit(f"Found unverified pages: {unverified}")

    # Link cross-page continuations on consecutive page pairs within each issue
    by_issue: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for mrow in manifest:
        by_issue[mrow["issue_id"]].append((int(mrow["page_number"]), mrow["page_id"]))

    groups_linked = 0
    for issue_id, plist in sorted(by_issue.items()):
        plist.sort()
        grp_seq = 1
        for (pn_a, pid_a), (pn_b, pid_b) in zip(plist, plist[1:]):
            if pn_b != pn_a + 1:
                continue
            _, regs_a = pages[pid_a]
            _, regs_b = pages[pid_b]
            ed_a = [
                r for r in regs_a
                if r["item_type"] not in ("advertisement", "illustration", "masthead")
            ]
            ed_b = [
                r for r in regs_b
                if r["item_type"] not in ("advertisement", "illustration", "masthead")
            ]
            if not ed_a or not ed_b:
                print(f"  [pair] {pid_a} -> {pid_b}: skipped (empty editorial)")
                continue

            if ed_b[0]["continuation_status"] in ("continues_from_prev", "middle_part"):
                out_cands = [
                    r for r in ed_a
                    if r["continuation_status"] in ("starts_here", "continues_to_next", "middle_part")
                ]
                out_cand = out_cands[-1] if out_cands else ed_a[-1]
                if out_cand["continuation_status"] == "standalone":
                    out_cand["continuation_status"] = "continues_to_next"

                gid = f"{issue_id}-grp{grp_seq:03d}"
                grp_seq += 1

                # Apply group ID to out_cand (and any same-page multi-column parts of same item_id)
                out_iid = (out_cand.get("item_id") or "").strip()
                if out_iid and "," not in out_iid:
                    for r in regs_a:
                        if (r.get("item_id") or "").strip() == out_iid:
                            r["article_group_id"] = gid
                else:
                    out_cand["article_group_id"] = gid

                # Apply group ID to ed_b[0] (and any same-page multi-column parts of same item_id)
                in_iid = (ed_b[0].get("item_id") or "").strip()
                if in_iid and "," not in in_iid:
                    for r in regs_b:
                        if (r.get("item_id") or "").strip() == in_iid:
                            r["article_group_id"] = gid
                else:
                    ed_b[0]["article_group_id"] = gid

                groups_linked += 1
                print(
                    f"  [pair linked] {gid}: {out_cand['region_id']} ({out_cand['continuation_status']}) "
                    f"-> {ed_b[0]['region_id']} ({ed_b[0]['continuation_status']})"
                )
            else:
                print(
                    f"  [pair standalone] {pid_a} -> {pid_b}: "
                    f"first editorial region on p{pn_b} is '{ed_b[0]['continuation_status']}'"
                )

    # Write all 49 updated PAGE XMLs and regenerate previews
    for pid, (meta, regs) in sorted(pages.items()):
        pxml = bench_dir / "page_xml" / f"{pid}.page.xml"
        tier2_io.write_page_xml(
            pxml,
            page_id=pid,
            image_filename=meta["image_filename"],
            width=meta["width"],
            height=meta["height"],
            regions=regs,
            verified=True,
            created_iso=meta.get("created") or None,
        )
        tier2_io.draw_preview(
            bench_dir / "images" / meta["image_filename"],
            bench_dir / "previews" / f"{pid}_preview.jpg",
            regs,
        )

    tier2_io.rebuild_exports_from_page_xmls(bench_dir)
    coco = json.loads((bench_dir / "coco_layout.json").read_text(encoding="utf-8"))
    print(
        f"PHASE 1 FINALIZATION COMPLETE: 49/49 verified, {groups_linked} cross-page group(s) linked, "
        f"coco_layout.json={len(coco['images'])} images / {len(coco['annotations'])} annotations."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    args = parser.parse_args()
    finalize_benchmark(args.bench)


if __name__ == "__main__":
    main()
