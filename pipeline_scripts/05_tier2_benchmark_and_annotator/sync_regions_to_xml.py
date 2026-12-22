#!/usr/bin/env python3
"""
sync_regions_to_xml.py
======================
Writes bounding-box, cross-page continuation attributes, and `<diplomatic_text>`
child elements from `tier2_benchmark/regions.tsv` + `tier2_benchmark/page_xml/`
back into matching `<item>` tags in `processed/xml/<title_id>/<issue_id>.xml`,
while cleanly scrubbing stale attributes/`<diplomatic_text>` from any unlinked
or unverified items.

Also writes `processed/tier2_benchmark/aligned_items_modern_vs_prereform.tsv`
summarizing all item-level alignments between diplomatic benchmark regions and
modernized Tier-1 XML items.

Usage:
    python sync_regions_to_xml.py
    python sync_regions_to_xml.py --only-verified
"""

from __future__ import annotations

import argparse
import csv
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_BENCH_DIR = SCRIPT_DIR.parent
DEFAULT_PROCESSED_DIR = SCRIPT_DIR.parent.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SYNCED_ATTRS = ("regions", "bbox", "continuation", "article_group_id")


def _load_region_texts_for_pages(
    bench_dir: Path, page_ids: set[str]
) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for pid in page_ids:
        pxml = bench_dir / "page_xml" / f"{pid}.page.xml"
        if not pxml.is_file():
            continue
        _, regs = tier2_io.read_page_xml(pxml)
        out[pid] = {r["region_id"]: (r.get("text") or "").strip() for r in regs}
    return out


def _clear_synced_fields_on_item(item_el: ET.Element) -> bool:
    changed = False
    for attr in SYNCED_ATTRS:
        if attr in item_el.attrib:
            del item_el.attrib[attr]
            changed = True
    for old_dip in list(item_el.findall("diplomatic_text")):
        item_el.remove(old_dip)
        changed = True
    return changed


def _apply_item_sync(
    xml_path: Path,
    item_map: dict[str, list[dict[str, str]]],
    texts_by_page: dict[str, dict[str, str]],
    target_page_ids: set[str] | None = None,
) -> tuple[int, bool, list[dict[str, Any]]]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    changed = False
    items_linked = 0
    aligned_rows: list[dict[str, Any]] = []

    for pg_el in root.findall("page"):
        pid_attr = pg_el.attrib.get("id", "")
        in_scope = target_page_ids is None or pid_attr in target_page_ids
        for item_el in pg_el.findall("item"):
            iid = item_el.attrib.get("id", "")
            if iid not in item_map:
                if in_scope and _clear_synced_fields_on_item(item_el):
                    changed = True
                continue

            regs = sorted(
                item_map[iid],
                key=lambda x: (
                    int(x.get("page_number", "1") or "1"),
                    int(x.get("part_index", "1") or "1"),
                    int(x.get("reading_order", "1") or "1"),
                ),
            )
            r_ids_str = ",".join(r["region_id"] for r in regs)
            item_el.set("regions", r_ids_str)
            item_el.set(
                "bbox",
                ";".join(f"{r['x']},{r['y']},{r['w']},{r['h']}" for r in regs),
            )
            conts = [r["continuation_status"] for r in regs if r.get("continuation_status")]
            if conts:
                item_el.set("continuation", conts[0])
            elif "continuation" in item_el.attrib:
                del item_el.attrib["continuation"]
            grps = [r["article_group_id"] for r in regs if r.get("article_group_id")]
            if grps:
                item_el.set("article_group_id", grps[0])
            elif "article_group_id" in item_el.attrib:
                del item_el.attrib["article_group_id"]

            # Remove any existing <diplomatic_text> child for idempotency
            for old_dip in list(item_el.findall("diplomatic_text")):
                item_el.remove(old_dip)

            dip_parts: list[str] = []
            for r in regs:
                if r.get("item_type") in ("advertisement", "illustration"):
                    continue
                rtxt = texts_by_page.get(r["page_id"], {}).get(r["region_id"], "").strip()
                if rtxt:
                    dip_parts.append(rtxt)
            joined_dip = "\n\n".join(dip_parts).strip()
            all_verified = all(r.get("verified", "").lower() == "true" for r in regs)

            if joined_dip:
                dip_el = ET.SubElement(
                    item_el,
                    "diplomatic_text",
                    {
                        "source": "tier2_benchmark",
                        "verified": "true" if all_verified else "false",
                        "regions": r_ids_str,
                    },
                )
                dip_el.text = tier2_io.clean_xml_str(joined_dip)

            head_el = item_el.find("head")
            head_txt = (head_el.text or "").strip() if head_el is not None else ""
            p_texts = [
                (p.text or "").strip()
                for p in item_el.findall("p")
                if (p.text or "").strip()
            ]
            modern_txt = "\n\n".join(([head_txt] if head_txt else []) + p_texts).strip()

            aligned_rows.append(
                {
                    "item_id": iid,
                    "issue_id": regs[0]["issue_id"],
                    "page_id": pid_attr or regs[0]["page_id"],
                    "title_id": regs[0]["title_id"],
                    "item_type": item_el.attrib.get("type", regs[0].get("item_type", "")),
                    "regions": r_ids_str,
                    "verified": "true" if all_verified else "false",
                    "diplomatic_chars": len(joined_dip),
                    "modern_chars": len(modern_txt),
                    "diplomatic_preview": joined_dip[:120].replace("\n", " ").replace("\t", " "),
                    "modern_preview": modern_txt[:120].replace("\n", " ").replace("\t", " "),
                }
            )
            items_linked += 1
            changed = True

    if changed:
        ET.indent(tree, space="  ")
        tmp = xml_path.with_suffix(".tmp")
        tree.write(tmp, encoding="utf-8", xml_declaration=True)
        tmp.replace(xml_path)
    return items_linked, changed, aligned_rows


def sync_issue_xml(
    bench_dir: Path,
    processed_dir: Path,
    title_id: str,
    issue_id: str,
    only_verified: bool = False,
) -> int:
    """Sync (and scrub unlinked/unverified) benchmark regions & `<diplomatic_text>` for a single issue XML."""
    reg_path = bench_dir / "regions.tsv"
    manifest_path = bench_dir / "sample_manifest.tsv"
    xml_path = processed_dir / "xml" / title_id / f"{issue_id}.xml"
    if not reg_path.exists() or not xml_path.exists():
        return 0

    issue_bench_pages: set[str] = set()
    if manifest_path.is_file():
        for mrow in csv.DictReader(manifest_path.open(encoding="utf-8"), delimiter="\t"):
            if mrow.get("issue_id") == issue_id:
                issue_bench_pages.add(mrow["page_id"])

    rows = list(csv.DictReader(reg_path.open(encoding="utf-8"), delimiter="\t"))
    item_map: dict[str, list[dict[str, str]]] = defaultdict(list)
    page_ids: set[str] = set()
    for r in rows:
        if r.get("title_id") != title_id or r.get("issue_id") != issue_id:
            continue
        issue_bench_pages.add(r["page_id"])
        if only_verified and r.get("verified", "").lower() != "true":
            continue
        raw_iid = (r.get("item_id") or "").strip()
        if not raw_iid:
            continue
        page_ids.add(r["page_id"])
        for iid in [tok.strip() for tok in raw_iid.split(",") if tok.strip()]:
            item_map[iid].append(r)

    texts_by_page = _load_region_texts_for_pages(bench_dir, page_ids)
    items_linked, _, _ = _apply_item_sync(
        xml_path,
        item_map,
        texts_by_page,
        target_page_ids=issue_bench_pages if issue_bench_pages else None,
    )
    return items_linked


def sync_regions(
    bench_dir: Path,
    processed_dir: Path,
    only_verified: bool = False,
) -> tuple[int, int]:
    reg_path = bench_dir / "regions.tsv"
    if not reg_path.exists():
        raise SystemExit(f"regions.tsv not found: {reg_path}")

    rows = list(csv.DictReader(reg_path.open(encoding="utf-8"), delimiter="\t"))
    by_issue_item: dict[tuple[str, str], dict[str, list[dict[str, str]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    all_page_ids: set[str] = set()

    for r in rows:
        if only_verified and r.get("verified", "").lower() != "true":
            continue
        raw_iid = (r.get("item_id") or "").strip()
        if not raw_iid:
            continue
        all_page_ids.add(r["page_id"])
        for iid in [tok.strip() for tok in raw_iid.split(",") if tok.strip()]:
            by_issue_item[(r["title_id"], r["issue_id"])][iid].append(r)

    texts_by_page = _load_region_texts_for_pages(bench_dir, all_page_ids)

    files_updated = 0
    files_scrubbed = 0
    items_linked = 0
    all_aligned: list[dict[str, Any]] = []

    xml_root_dir = processed_dir / "xml"
    for tid_dir in sorted(xml_root_dir.iterdir()):
        if not tid_dir.is_dir():
            continue
        tid = tid_dir.name
        for xml_path in sorted(tid_dir.glob("*.xml")):
            issue_id = xml_path.stem
            item_map = by_issue_item.get((tid, issue_id), {})
            linked, changed, aligned_rows = _apply_item_sync(
                xml_path, item_map, texts_by_page, target_page_ids=None
            )
            if linked:
                files_updated += 1
                items_linked += linked
                all_aligned.extend(aligned_rows)
            elif changed:
                files_scrubbed += 1

    aligned_path = bench_dir / "aligned_items_modern_vs_prereform.tsv"
    cols = [
        "item_id",
        "issue_id",
        "page_id",
        "title_id",
        "item_type",
        "regions",
        "verified",
        "diplomatic_chars",
        "modern_chars",
        "diplomatic_preview",
        "modern_preview",
    ]
    tmp_tsv = aligned_path.with_suffix(".tmp")
    with tmp_tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter="\t")
        w.writeheader()
        w.writerows(all_aligned)
    tmp_tsv.replace(aligned_path)

    print(
        f"SYNC COMPLETE (only_verified={only_verified}): "
        f"updated {files_updated} XML file(s), scrubbed {files_scrubbed} file(s), "
        f"linked {items_linked} <item> element(s), "
        f"wrote {len(all_aligned)} row(s) to {aligned_path.name}."
    )
    return files_updated, items_linked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--only-verified", action="store_true")
    args = parser.parse_args()
    sync_regions(args.bench, args.processed, only_verified=args.only_verified)


if __name__ == "__main__":
    main()
