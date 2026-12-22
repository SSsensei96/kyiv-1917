#!/usr/bin/env python3
"""
strip_unverified_sync.py
========================
Remove Tier-2 annotation data that was synced into the Tier-1 release XML
(`processed/xml/`) from regions that are NOT verified.

Background: before the `only_verified=True` fix in `run_annotator.py`, every
page save pushed unverified (Gemini pre-filled) boxes and diplomatic text into
the Tier-1 XML. This script undoes that, keeping only data whose regions are
all marked verified in `tier2_benchmark/regions.tsv`.

For every <item> that carries Tier-2 sync data:
  * if ALL region ids in its `regions` attribute are verified -> left as is;
  * otherwise (unverified, or stale links to regions that no longer exist)
    -> the `regions`, `bbox`, `continuation`, `article_group_id` attributes and
       all <diplomatic_text> children are removed.
Nothing else (doc/page attributes, <head>, <p>, prereform_ref) is touched.

Affected files are backed up first (same N0x/ sub-folders) to
`processed/xml_backup_before_unverified_strip_<timestamp>/`.

Usage:
    python strip_unverified_sync.py --dry-run
    python strip_unverified_sync.py
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import shutil
import xml.etree.ElementTree as ET
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PROCESSED_DIR = (
    SCRIPT_DIR.parent.parent / "Scans and Transcription" / "processed"
)
SYNC_ATTRS = ("regions", "bbox", "continuation", "article_group_id")


def load_verified_region_ids(regions_tsv: Path) -> set[str]:
    with regions_tsv.open(encoding="utf-8") as fh:
        return {
            r["region_id"]
            for r in csv.DictReader(fh, delimiter="\t")
            if (r.get("verified") or "").strip().lower() == "true"
        }


def strip_tree(root: ET.Element, verified: set[str]) -> tuple[int, int, int]:
    """Return (items_stripped, items_kept_verified, diplomatic_removed)."""
    stripped = kept = dip_removed = 0
    for item in root.iter("item"):
        dips = item.findall("diplomatic_text")
        has_sync = any(a in item.attrib for a in SYNC_ATTRS) or bool(dips)
        if not has_sync:
            continue
        reg_ids = [t.strip() for t in item.attrib.get("regions", "").split(",") if t.strip()]
        if reg_ids and all(rid in verified for rid in reg_ids):
            kept += 1
            continue
        for a in SYNC_ATTRS:
            item.attrib.pop(a, None)
        for d in dips:
            item.remove(d)
            dip_removed += 1
        stripped += 1
    return stripped, kept, dip_removed


def content_signature(root: ET.Element) -> list:
    """Everything that must be unchanged: doc/page attrs, item core attrs, head/p text."""
    sig = [("doc", sorted(root.attrib.items()))]
    for page in root.iter("page"):
        sig.append(("page", sorted(page.attrib.items())))
        for item in page.iter("item"):
            core = sorted((k, v) for k, v in item.attrib.items() if k not in SYNC_ATTRS)
            texts = [(c.tag, c.text or "") for c in item if c.tag != "diplomatic_text"]
            sig.append(("item", core, texts))
    return sig


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    ap.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    args = ap.parse_args()

    processed: Path = args.processed
    xml_dir = processed / "xml"
    verified = load_verified_region_ids(processed / "tier2_benchmark" / "regions.tsv")
    print(f"Verified regions in regions.tsv: {len(verified)}")

    backup_dir = processed / f"xml_backup_before_unverified_strip_{dt.datetime.now():%Y%m%d_%H%M%S}"
    tot_files = tot_stripped = tot_kept = tot_dip = 0

    for xml_path in sorted(xml_dir.glob("*/*.xml")):
        tree = ET.parse(xml_path)
        root = tree.getroot()
        before = content_signature(root)
        stripped, kept, dip = strip_tree(root, verified)
        tot_kept += kept
        if not stripped:
            continue
        if content_signature(root) != before:
            raise RuntimeError(f"Content check failed for {xml_path}; nothing written for it")

        tot_files += 1
        tot_stripped += stripped
        tot_dip += dip
        rel = xml_path.relative_to(xml_dir)
        print(f"  {rel}: {stripped} items stripped, {dip} <diplomatic_text> removed")
        if args.dry_run:
            continue

        dest = backup_dir / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(xml_path, dest)

        # Same writer as build_tier1_corpus.py / sync_regions_to_xml.py
        ET.indent(tree, space="  ")
        tmp = xml_path.with_suffix(".tmp")
        tree.write(tmp, encoding="utf-8", xml_declaration=True)
        ET.parse(tmp)  # must still parse
        tmp.replace(xml_path)

    mode = "DRY RUN - nothing written" if args.dry_run else f"backup: {backup_dir}"
    print(
        f"\nFiles changed: {tot_files} | items stripped: {tot_stripped} | "
        f"<diplomatic_text> removed: {tot_dip} | verified items kept: {tot_kept}\n{mode}"
    )


if __name__ == "__main__":
    main()
