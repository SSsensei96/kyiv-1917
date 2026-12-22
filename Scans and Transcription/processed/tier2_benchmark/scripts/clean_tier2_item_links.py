#!/usr/bin/env python3
"""
clean_tier2_item_links.py
=========================
Audits and cleans mismatched or advertisement-colliding `item_id` links in the
49-page Tier-2 benchmark (`page_xml/`, `regions.tsv`, `coco_layout.json`), while
strictly asserting that ZERO bounding-box coordinates, item types, reading orders,
continuation attributes, or verified diplomatic Ground-Truth texts are altered.

Also records Stage-1 diplomatic metrics before and after link cleanup to
`tier2_benchmark/audit_logs/stage1_before_vs_after_link_cleanup.json`.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_BENCH_DIR = SCRIPT_DIR.parent
DEFAULT_PROCESSED_DIR = DEFAULT_BENCH_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evaluate_diplomatic_boxlevel as edb  # noqa: E402
import sync_regions_to_xml  # noqa: E402
import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

WORD_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)

# Minimal normalization rules matching Stage-3 modernization for lexical link matching
RU_GLYPH = str.maketrans({"ѣ": "е", "Ѣ": "Е", "і": "и", "І": "И", "ѳ": "ф", "Ѳ": "Ф", "ѵ": "и", "Ѵ": "И", "ё": "е", "Ё": "Е"})
UK_GLYPH = str.maketrans({"ѣ": "е", "Ѣ": "Е", "ѳ": "ф", "Ѳ": "Ф", "ѵ": "и", "Ѵ": "И", "ё": "е", "Ё": "Е"})


def norm_tokens(text: str, lang: str) -> list[str]:
    t = edb.prep_dip(text).lower()
    if lang == "ru":
        t = t.translate(RU_GLYPH)
        t = re.sub(r"(?<=[а-я])[ъ](?![а-я])", "", t)
    else:
        t = re.sub(r"[’ʼ‘`]", "'", t)
        t = t.translate(UK_GLYPH)
        t = re.sub(r"(?<=[а-яіїєґ])[ъ](?![а-яіїєґ])", "", t)
    return WORD_RE.findall(t)


def overlap_stats(a_words: list[str], b_words: list[str]) -> tuple[float, float, float]:
    if not a_words or not b_words:
        return 0.0, 0.0, 0.0
    inter = sum((Counter(a_words) & Counter(b_words)).values())
    return inter / len(a_words), inter / len(b_words), (2.0 * inter) / (len(a_words) + len(b_words))


def compute_stage1_snapshot(bench_dir: Path, processed_dir: Path, pxml_dir: Path) -> dict[str, Any]:
    manifest = list(csv.DictReader((bench_dir / "sample_manifest.tsv").open(encoding="utf-8"), delimiter="\t"))
    tot_ce = tot_we = tot_rc = tot_rw = found = n_boxes = 0
    tot_page_chars = tot_uncovered = 0
    for m in manifest:
        pid, tid, iid, pn = m["page_id"], m["title_id"], m["issue_id"], int(m["page_number"])
        _, regs = tier2_io.read_page_xml(pxml_dir / f"{pid}.page.xml")
        ed = [r for r in regs if r["item_type"] not in ("advertisement", "illustration") and (r.get("text") or "").strip()]
        ad_iids = {
            t.strip()
            for r in regs
            if r["item_type"] == "advertisement" and r.get("item_id")
            for t in r["item_id"].split(",")
            if t.strip()
        }
        page = edb.prep_dip(edb.load_prereform_page_text(processed_dir, tid, iid, pn, ad_iids))
        cov_mask = bytearray(len(page))
        for r in ed:
            ref = edb.prep_dip(r["text"])
            ce = we = 0
            for ch in edb.chunks(ref):
                d, s, e = edb.best_span(ch, page)
                ce += d
                we += edb.Lev.distance(ch.split(), page[s:e].split()) if e > s else len(ch.split())
                cov_mask[s:e] = bytes([1]) * (e - s)
            tot_ce += ce
            tot_we += we
            tot_rc += len(ref)
            tot_rw += len(ref.split())
            n_boxes += 1
            if ce <= 0.5 * len(ref):
                found += 1
        tot_page_chars += len(page)
        tot_uncovered += len(page) - cov_mask.count(1)
    return {
        "boxes": n_boxes,
        "ref_chars": tot_rc,
        "ref_words": tot_rw,
        "stage1_cer_micro": round(tot_ce / max(1, tot_rc), 6),
        "stage1_wer_micro": round(tot_we / max(1, tot_rw), 6),
        "stage1_boxes_found_rate": round(found / max(1, n_boxes), 6),
        "stage1_page_chars": tot_page_chars,
        "stage1_extra_text_rate": round(tot_uncovered / max(1, tot_page_chars), 6),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument(
        "--backup-pxml",
        type=Path,
        default=DEFAULT_BENCH_DIR / "backups" / "pre_diplomatic_rerun_2026-12-08" / "page_xml",
    )
    args = parser.parse_args()
    bench = args.bench.resolve()
    processed = args.processed.resolve()
    audit_dir = bench / "audit_logs"
    audit_dir.mkdir(parents=True, exist_ok=True)

    print("1. Capturing BEFORE-cleanup Stage-1 diplomatic metrics...")
    before_stats = compute_stage1_snapshot(bench, processed, args.backup_pxml.resolve())
    print("   BEFORE:", before_stats)

    manifest = list(csv.DictReader((bench / "sample_manifest.tsv").open(encoding="utf-8"), delimiter="\t"))
    change_rows: list[dict[str, Any]] = []

    print("2. Auditing and cleaning editorial item_id links across 49 PAGE XMLs...")
    for m in manifest:
        pid, tid, iid, pn = m["page_id"], m["title_id"], m["issue_id"], int(m["page_number"])
        lang = "uk" if tid in ("N03", "N04", "N05") else "ru"
        pxml_path = bench / "page_xml" / f"{pid}.page.xml"
        meta, regs = tier2_io.read_page_xml(pxml_path)

        t1_rt = ET.parse(processed / "xml" / tid / f"{iid}.xml").getroot()
        all_items: dict[str, tuple[str, list[str]]] = {}
        page_items: dict[str, tuple[str, list[str]]] = {}
        for pg in t1_rt.findall("page"):
            for it in pg.findall("item"):
                ht = (it.findtext("head") or "").strip()
                pts = [(p.text or "").strip() for p in it.findall("p") if (p.text or "").strip()]
                w = norm_tokens("\n\n".join(([ht] if ht else []) + pts), lang)
                all_items[it.attrib["id"]] = (it.attrib.get("type", ""), w)
                if int(pg.attrib.get("n", "0")) == pn:
                    page_items[it.attrib["id"]] = (it.attrib.get("type", ""), w)

        ad_owned_iids = {
            t.strip()
            for r in regs
            if r["item_type"] in ("advertisement", "illustration") and r.get("item_id")
            for t in r["item_id"].split(",")
            if t.strip()
        }

        page_changed = False
        for r in regs:
            if r["item_type"] in ("advertisement", "illustration"):
                continue
            raw_iid = (r.get("item_id") or "").strip()
            if not raw_iid:
                continue
            rw = norm_tokens(r.get("text") or "", lang)
            cur_toks = [t.strip() for t in raw_iid.split(",") if t.strip()]
            missing = any(t not in all_items for t in cur_toks)
            shared_with_ad = any(t in ad_owned_iids for t in cur_toks)
            has_ad_type = any(all_items.get(t, ("", []))[0] == "advertisement" for t in cur_toks)
            cur_words = [w for t in cur_toks for w in all_items.get(t, ("", []))[1]]
            bc, ic, _ = overlap_stats(rw, cur_words)

            is_bad = missing or shared_with_ad or (max(bc, ic) < 0.45) or (has_ad_type and bc < 0.50)
            if not is_bad:
                continue

            best_cand = None
            for cid, (ctp, cw) in page_items.items():
                if cid in ad_owned_iids or ctp == "advertisement":
                    continue
                cbc, cic, cf1 = overlap_stats(rw, cw)
                if cbc >= 0.12 and cic >= 0.12 and (max(cbc, cic) >= 0.60 or cf1 >= 0.45):
                    score = (cf1 + max(cbc, cic), max(cbc, cic))
                    if best_cand is None or score > best_cand[0]:
                        best_cand = (score, cid, cbc, cic)

            new_iid = best_cand[1] if best_cand else ""
            action = "relinked" if new_iid else "unlinked"
            r["item_id"] = new_iid
            page_changed = True
            change_rows.append(
                {
                    "page_id": pid,
                    "region_id": r["region_id"],
                    "title_id": tid,
                    "item_type": r["item_type"],
                    "action": action,
                    "old_item_id": raw_iid,
                    "new_item_id": new_iid,
                    "old_box_cov": f"{bc:.4f}",
                    "old_item_cov": f"{ic:.4f}",
                    "new_box_cov": f"{best_cand[2]:.4f}" if best_cand else "",
                    "new_item_cov": f"{best_cand[3]:.4f}" if best_cand else "",
                    "reason": (
                        "shared_with_ad_box"
                        if shared_with_ad
                        else ("ad_typed_subitem" if has_ad_type else ("missing_item_id" if missing else "low_lexical_overlap"))
                    ),
                    "gt_preview": edb.prep_dip(r.get("text") or "")[:90],
                }
            )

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

    print(f"3. Link changes applied: {len(change_rows)} ({sum(1 for x in change_rows if x['action'] == 'relinked')} relinked, {sum(1 for x in change_rows if x['action'] == 'unlinked')} unlinked)")

    # Integrity assertion against pre-run backup
    print("4. Verifying strict integrity (0 coordinate / attribute / GT-text changes)...")
    checked_regions = 0
    for m in manifest:
        pid = m["page_id"]
        _, old_regs = tier2_io.read_page_xml(args.backup_pxml / f"{pid}.page.xml")
        _, new_regs = tier2_io.read_page_xml(bench / "page_xml" / f"{pid}.page.xml")
        assert len(old_regs) == len(new_regs), f"Region count mismatch on {pid}"
        for o, n in zip(old_regs, new_regs):
            for field in (
                "region_id",
                "x",
                "y",
                "w",
                "h",
                "item_type",
                "reading_order",
                "part_index",
                "continuation_status",
                "article_group_id",
                "text",
            ):
                assert o[field] == n[field], f"Unexpected mutation on {pid} {o['region_id']} field {field}"
            checked_regions += 1
    assert checked_regions == 818, f"Expected 818 regions, checked {checked_regions}"
    print(f"   Assertion PASSED: {checked_regions}/818 regions have identical bboxes, attributes, and GT text.")

    print("5. Rebuilding exports (regions.tsv, coco_layout.json) & running sync_regions_to_xml --only-verified...")
    tier2_io.rebuild_exports_from_page_xmls(bench)
    sync_regions_to_xml.sync_regions(bench, processed, only_verified=True)

    changes_tsv = audit_dir / "link_cleanup_changes.tsv"
    if change_rows:
        with changes_tsv.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(change_rows[0].keys()), delimiter="\t")
            w.writeheader()
            w.writerows(change_rows)

    print("6. Capturing AFTER-cleanup Stage-1 diplomatic metrics...")
    after_stats = compute_stage1_snapshot(bench, processed, bench / "page_xml")
    print("   AFTER:", after_stats)

    delta = {
        k: round(after_stats[k] - before_stats[k], 6)
        for k in ("stage1_cer_micro", "stage1_wer_micro", "stage1_boxes_found_rate", "stage1_extra_text_rate")
    }
    comp = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"),
        "changes_total": len(change_rows),
        "relinked": sum(1 for x in change_rows if x["action"] == "relinked"),
        "unlinked": sum(1 for x in change_rows if x["action"] == "unlinked"),
        "before": before_stats,
        "after": after_stats,
        "delta": delta,
    }
    (audit_dir / "stage1_before_vs_after_link_cleanup.json").write_text(
        json.dumps(comp, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("CLEANUP COMPLETE ->", audit_dir / "stage1_before_vs_after_link_cleanup.json")


if __name__ == "__main__":
    main()
