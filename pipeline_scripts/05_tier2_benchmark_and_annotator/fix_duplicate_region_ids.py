#!/usr/bin/env python3
"""
fix_duplicate_region_ids.py
===========================
Deterministically resolves any duplicate `region_id` primary keys across the
49-page Tier-2 benchmark (`page_xml/`, `regions.tsv`, `coco_layout.json`,
`previews/`, `.eval_tesseract_cache.json`, and synced Tier-1 XMLs), while
strictly asserting ZERO mutations to bounding boxes, item types, `item_id`
links, reading orders, continuation metadata, or verified GT text.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_BENCH_DIR = SCRIPT_DIR.parent
DEFAULT_PROCESSED_DIR = DEFAULT_BENCH_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sync_regions_to_xml  # noqa: E402
import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument(
        "--backup-pxml",
        type=Path,
        default=DEFAULT_BENCH_DIR / "backups" / "pre_region_id_dedup_2026-12-08" / "page_xml",
    )
    args = parser.parse_args()
    bench = args.bench.resolve()
    processed = args.processed.resolve()
    bk_pxml = args.backup_pxml.resolve()
    audit_dir = bench / "audit_logs"
    audit_dir.mkdir(parents=True, exist_ok=True)

    manifest = list(csv.DictReader((bench / "sample_manifest.tsv").open(encoding="utf-8"), delimiter="\t"))
    tcache_path = bench / ".eval_tesseract_cache.json"
    tcache: dict[str, Any] = json.loads(tcache_path.read_text(encoding="utf-8"))

    rename_rows: list[dict[str, Any]] = []
    cache_keys_added = 0

    for m in manifest:
        pid, tid = m["page_id"], m["title_id"]
        lflag = "ukr+orus" if tid in ("N03", "N04", "N05") else "orus"
        pxml_path = bench / "page_xml" / f"{pid}.page.xml"
        meta, regs = tier2_io.read_page_xml(pxml_path)

        regs.sort(key=lambda r: (int(r["reading_order"]), int(r["y"]), int(r["x"])))
        seen: set[str] = set()
        max_num = max(int(r["region_id"].rsplit("-r", 1)[1]) for r in regs)
        page_changed = False

        for r in regs:
            rid = r["region_id"]
            if rid not in seen:
                seen.add(rid)
                continue
            max_num += 1
            new_rid = f"{pid}-r{max_num:03d}"
            seen.add(new_rid)
            old_ckey = f"tess_box_v1:{rid}:{r['x']},{r['y']},{r['w']},{r['h']}:{lflag}"
            new_ckey = f"tess_box_v1:{new_rid}:{r['x']},{r['y']},{r['w']},{r['h']}:{lflag}"
            if old_ckey in tcache and new_ckey not in tcache:
                tcache[new_ckey] = tcache[old_ckey]
                cache_keys_added += 1
            rename_rows.append(
                {
                    "page_id": pid,
                    "title_id": tid,
                    "old_region_id": rid,
                    "new_region_id": new_rid,
                    "reading_order": r["reading_order"],
                    "item_type": r["item_type"],
                    "item_id": r.get("item_id", ""),
                    "bbox": f"{r['x']},{r['y']},{r['w']},{r['h']}",
                    "text_preview": " ".join((r.get("text") or "").split())[:90],
                }
            )
            r["region_id"] = new_rid
            page_changed = True

        if page_changed:
            tier2_io.write_page_xml(
                pxml_path,
                page_id=pid,
                image_filename=meta["image_filename"],
                width=meta["width"],
                height=meta["height"],
                regions=regs,
                verified=meta["verified"],
                created_iso=meta.get("created") or None,
            )
            tier2_io.draw_preview(
                bench / "images" / meta["image_filename"],
                bench / "previews" / f"{pid}_preview.jpg",
                regs,
            )

    if cache_keys_added:
        tmp = tcache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(tcache, ensure_ascii=False), encoding="utf-8")
        tmp.replace(tcache_path)

    tier2_io.rebuild_exports_from_page_xmls(bench)
    sync_regions_to_xml.sync_regions(bench, processed, only_verified=True)

    if rename_rows:
        out_tsv = audit_dir / "region_id_dedup_changes.tsv"
        with out_tsv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rename_rows[0].keys()), delimiter="\t")
            w.writeheader()
            w.writerows(rename_rows)

    # Hard assertions across all 818 regions and Phase 3 35-box sample
    all_new_rids: list[str] = []
    for m in manifest:
        pid = m["page_id"]
        _, old_regs = tier2_io.read_page_xml(bk_pxml / f"{pid}.page.xml")
        _, new_regs = tier2_io.read_page_xml(bench / "page_xml" / f"{pid}.page.xml")
        old_regs.sort(key=lambda r: (int(r["reading_order"]), int(r["y"]), int(r["x"])))
        new_regs.sort(key=lambda r: (int(r["reading_order"]), int(r["y"]), int(r["x"])))
        assert len(old_regs) == len(new_regs)
        for o, n in zip(old_regs, new_regs):
            for field in (
                "x",
                "y",
                "w",
                "h",
                "item_type",
                "item_id",
                "reading_order",
                "part_index",
                "continuation_status",
                "article_group_id",
                "text",
            ):
                assert o[field] == n[field], f"Unexpected change on {pid} {n['region_id']} field {field}"
            all_new_rids.append(n["region_id"])

    assert len(all_new_rids) == 818 and len(set(all_new_rids)) == 818, "Duplicate region_ids remain!"
    reg_tsv_rows = list(csv.DictReader((bench / "regions.tsv").open(encoding="utf-8"), delimiter="\t"))
    assert len(reg_tsv_rows) == 818 and len({r["region_id"] for r in reg_tsv_rows}) == 818
    coco = json.loads((bench / "coco_layout.json").read_text(encoding="utf-8"))
    assert len(coco["annotations"]) == 818 and len({a["attributes"]["region_id"] for a in coco["annotations"]}) == 818

    p3_meta = bench / "phase3_blind_check" / "phase3_sample_35_metadata.tsv"
    if p3_meta.is_file():
        reg_by_rid = {r["region_id"]: r for r in reg_tsv_rows}
        for pr in csv.DictReader(p3_meta.open(encoding="utf-8"), delimiter="\t"):
            rid = pr["region_id"]
            assert rid in reg_by_rid, f"Phase 3 sample ID missing: {rid}"
            rr = reg_by_rid[rid]
            assert (rr["x"], rr["y"], rr["w"], rr["h"]) == (pr["x"], pr["y"], pr["w"], pr["h"])

    print(
        f"DEDUP COMPLETE: {len(rename_rows)} duplicate region_ids renamed, {cache_keys_added} cache keys added, "
        "818/818 unique region_ids verified across page_xml, regions.tsv, and coco_layout.json (0 data mutations)."
    )


if __name__ == "__main__":
    main()
