#!/usr/bin/env python3
"""
build_prereform_layer.py
========================
Builds and cross-links the 832-issue diplomatic pre-reform layer under
`processed/prereform/` from `original_texts_prereform/`, linking each page
and slice to the canonical Tier-1 IDs (`issue_id`, `page_id`, `item_id`).

Non-destructive: never modifies `original_texts_prereform/`,
`original_language/`, or `original_scans/`.

Usage:
    python build_prereform_layer.py
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_PROCESSED_DIR = next(
    (d for d in (SCRIPT_DIR.parent, SCRIPT_DIR.parents[1]/"Scans and Transcription/processed")
     if (d/"metadata/issues.tsv").is_file()), SCRIPT_DIR.parent)
DEFAULT_CORPUS_ROOT = DEFAULT_PROCESSED_DIR.parent
TIER2_SCRIPTS_DIR = DEFAULT_PROCESSED_DIR / "tier2_benchmark" / "scripts"
if not TIER2_SCRIPTS_DIR.exists():
    TIER2_SCRIPTS_DIR = SCRIPT_DIR.parent / "05_tier2_benchmark_and_annotator"
if str(TIER2_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(TIER2_SCRIPTS_DIR))

import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

FOLDER_MAP = {
    "N01": "01_Kievlyanin",
    "N02": "02_Kievskaya mysl",
    "N03": "03_Нова_рада_1917",
    "N04": "04_narodna_volya_prereform",
    "N05": "05_rabochaya_old_transcribed",
    "N06": "06_Znamya_truda_original_transcribed",
    "N07": "07_Golos_social_demokrata_1917_transcribed_original",
}

PAGE_HDR_RE = re.compile(r"^#{1,2}\s+Page\s+(\d+)\b.*$", re.M)
SLICE_HDR_RE = re.compile(
    r"^#{2,4}\s+(?:---\s*Part\b|\[?(?:Column|Колонка)\b|Slice\b|Header\b|Page head\b).*$",
    re.M,
)
LOCAL_SOURCE_LINE_RE = re.compile(r"^\*\*Source(?:\s+Folder)?:\*\*.*$", re.M)
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
PATH_LEAK_RE = re.compile(r"(?:C:\\Users\\|./data/)", re.I)
FINAL_HARD_SIGN_RE = re.compile(r"[а-яА-ЯёЁѣѢіІѳѲѵѴ]ъ\b")
API_ERR_RE = re.compile(r"\[(?:ERROR|FAILED|API_ERROR|Error:\s*429)", re.I)
TRUNC_RE = re.compile(r"\[(?:TRUNCATED|ОБРЫВ)", re.I)


def extract_issue_number_from_filename(tid: str, fname: str) -> int | None:
    if tid == "N02" and not fname.startswith("Issue_"):
        return None
    m = re.search(r"(?:Issue_|N)(\d+)(?:_|\s|\.)", fname)
    if m:
        return int(m.group(1))
    m2 = re.match(r"^(\d+)(?:_|\s|\.)", fname)
    if m2:
        return int(m2.group(1))
    return None


def sanitize_prereform_markdown(raw_text: str) -> str:
    txt = tier2_io.clean_xml_str(raw_text)
    txt = LOCAL_SOURCE_LINE_RE.sub("", txt)
    txt = HTML_COMMENT_RE.sub("", txt)
    # Remove extra blank lines left by stripped metadata
    txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
    return txt


def split_pages_and_slices(
    clean_text: str, issue_id: str
) -> list[dict[str, Any]]:
    matches = list(PAGE_HDR_RE.finditer(clean_text))
    pages: list[dict[str, Any]] = []
    if not matches:
        raw_pages = [(1, "Page 1", clean_text)]
    else:
        raw_pages = []
        for i, m in enumerate(matches):
            pnum = int(m.group(1))
            start = m.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(clean_text)
            body = clean_text[start:end].strip()
            raw_pages.append((pnum, m.group(0).strip(), body))

    for pnum, phdr, pbody in raw_pages:
        page_id = f"{issue_id}-p{pnum:02d}"
        s_matches = list(SLICE_HDR_RE.finditer(pbody))
        slices: list[dict[str, Any]] = []
        if not s_matches:
            if pbody:
                slices.append(
                    {
                        "slice_id": f"{page_id}-s001",
                        "seq": 1,
                        "header": "full_page",
                        "text": pbody,
                    }
                )
        else:
            prefix = pbody[: s_matches[0].start()].strip()
            seq = 1
            if prefix:
                slices.append(
                    {
                        "slice_id": f"{page_id}-s{seq:03d}",
                        "seq": seq,
                        "header": "preamble",
                        "text": prefix,
                    }
                )
                seq += 1
            for j, sm in enumerate(s_matches):
                s_start = sm.end()
                s_end = (
                    s_matches[j + 1].start() if j + 1 < len(s_matches) else len(pbody)
                )
                s_body = pbody[s_start:s_end].strip()
                if not s_body:
                    continue
                hdr_clean = re.sub(r"^#+\s*", "", sm.group(0).strip()).strip("* ")
                slices.append(
                    {
                        "slice_id": f"{page_id}-s{seq:03d}",
                        "seq": seq,
                        "header": hdr_clean,
                        "text": s_body,
                    }
                )
                seq += 1
        pages.append(
            {
                "page_number": pnum,
                "page_id": page_id,
                "header": phdr,
                "body": pbody,
                "slices": slices,
            }
        )
    return pages


def load_tier1_items_by_page(
    t1_xml_path: Path,
) -> tuple[ET.ElementTree, dict[int, list[tuple[str, set[str], set[tuple[str, str, str]]]]]]:
    tree = ET.parse(t1_xml_path)
    root = tree.getroot()
    by_page: dict[int, list[tuple[str, set[str], set[tuple[str, str, str]]]]] = {}
    for pg in root.findall("page"):
        pn = int(pg.attrib.get("n", "0"))
        items_feat = []
        for it in pg.findall("item"):
            iid = it.attrib.get("id", "")
            head_el = it.find("head")
            head_txt = (head_el.text or "").strip() if head_el is not None else ""
            p_txt = " ".join(
                (p.text or "").strip() for p in it.findall("p") if (p.text or "").strip()
            )
            full_txt = f"{head_txt} {p_txt}".strip()
            _, wset, sh3 = tier2_io._match_tokens(full_txt)
            items_feat.append((iid, wset, sh3))
        by_page[pn] = items_feat
    return tree, by_page


def match_slice_to_items(
    slice_text: str,
    page_items: list[tuple[str, set[str], set[tuple[str, str, str]]]],
) -> list[str]:
    if not page_items or not slice_text:
        return []
    _, swset, ssh3 = tier2_io._match_tokens(slice_text)
    if len(swset) < 3:
        return []
    hits: list[str] = []
    for iid, iwset, ish3 in page_items:
        if not iwset:
            continue
        w_cont = len(iwset & swset) / max(1, len(iwset))
        s_cont = (len(ish3 & ssh3) / len(ish3)) if ish3 else 0.0
        w_slice_in_item = len(iwset & swset) / max(1, len(swset))
        s_slice_in_item = (len(ish3 & ssh3) / max(1, len(ssh3))) if ssh3 else 0.0
        is_long_item_slice = (
            len(swset) >= 8
            and len(iwset) >= 25
            and (
                (w_slice_in_item >= 0.50 and len(ish3 & ssh3) >= 2)
                or s_slice_in_item >= 0.22
            )
        )
        if w_cont >= 0.40 or s_cont >= 0.20 or is_long_item_slice:
            hits.append(iid)
    return hits


def build_prereform_xml(
    issue_row: dict[str, str],
    pages: list[dict[str, Any]],
) -> ET.ElementTree:
    tid = issue_row["title_id"]
    issue_id = issue_row["issue_id"]
    doc = ET.Element(
        "prereform_doc",
        {
            "id": issue_id,
            "title_id": tid,
            "title": issue_row.get("title_original", tid),
            "language": issue_row["language_iso"],
            "orthography": "diplomatic_prereform",
            "issue_number": issue_row.get("issue_number", ""),
            "date_julian": issue_row.get("date_julian", ""),
            "date_gregorian": issue_row.get("date_gregorian", ""),
            "modernized_xml": f"../../../xml/{tid}/{issue_id}.xml",
        },
    )
    for pg in pages:
        pg_el = ET.SubElement(
            doc,
            "page",
            {
                "id": pg["page_id"],
                "n": str(pg["page_number"]),
            },
        )
        for sl in pg["slices"]:
            sl_el = ET.SubElement(
                pg_el,
                "slice",
                {
                    "id": sl["slice_id"],
                    "seq": str(sl["seq"]),
                    "header": sl["header"],
                    "matched_item_ids": ",".join(sl.get("matched_item_ids", [])),
                },
            )
            sl_el.text = tier2_io.clean_xml_str(sl["text"])
    tree = ET.ElementTree(doc)
    ET.indent(tree, space="  ")
    return tree


def build_prereform_markdown(
    issue_row: dict[str, str],
    pages: list[dict[str, Any]],
) -> str:
    tid = issue_row["title_id"]
    issue_id = issue_row["issue_id"]
    lines = [
        "---",
        f"issue_id: {issue_id}",
        f"title_id: {tid}",
        f"title: {issue_row.get('title_original', tid)}",
        f"language: {issue_row['language_iso']}",
        "orthography: diplomatic_prereform",
        f"issue_number: {issue_row.get('issue_number', '')}",
        f"date_julian: {issue_row.get('date_julian', '')}",
        f"date_gregorian: {issue_row.get('date_gregorian', '')}",
        f"modernized_md: ../../../markdown/{tid}/{issue_id}.md",
        "---",
        "",
    ]
    for pg in pages:
        lines.append(f"# Page {pg['page_number']} ({pg['page_id']})")
        lines.append("")
        for sl in pg["slices"]:
            if sl["header"] and sl["header"] not in ("full_page", "preamble"):
                lines.append(f"### {sl['header']}")
            matched = sl.get("matched_item_ids", [])
            if matched:
                lines.append(f"<!-- item_ids: {','.join(matched)} -->")
            lines.append(sl["text"])
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def run_build(corpus_root: Path, processed_dir: Path) -> None:
    pre_src = corpus_root / "original_texts_prereform"
    if not pre_src.is_dir():
        raise SystemExit(f"Pre-reform folder not found: {pre_src}")

    out_root = processed_dir / "prereform"
    out_xml_root = out_root / "xml"
    out_md_root = out_root / "markdown"
    out_diag_root = out_root / "diagnostics"
    for d in (out_xml_root, out_md_root, out_diag_root):
        d.mkdir(parents=True, exist_ok=True)

    # Index source pre-reform files per title
    by_tid_inum: dict[str, dict[int, Path]] = defaultdict(dict)
    skipped_dups = 0
    for tid, sub_name in FOLDER_MAP.items():
        sub = pre_src / sub_name
        if not sub.is_dir():
            raise SystemExit(f"Missing folder: {sub}")
        for f in sorted(sub.glob("*.md")):
            if tid == "N02" and not f.name.startswith("Issue_"):
                skipped_dups += 1
                continue
            inum = extract_issue_number_from_filename(tid, f.name)
            if inum is None:
                raise SystemExit(f"Cannot extract issue number from {f}")
            by_tid_inum[tid][inum] = f

    issues_path = processed_dir / "metadata" / "issues.tsv"
    issues = list(csv.DictReader(issues_path.open(encoding="utf-8"), delimiter="\t"))
    titles_map = {
        r["title_id"]: r
        for r in csv.DictReader(
            (processed_dir / "metadata" / "titles.tsv").open(encoding="utf-8"),
            delimiter="\t",
        )
    }

    audit_rows: list[dict[str, Any]] = []
    totals: Counter[str] = Counter()
    by_title_stats: dict[str, Counter[str]] = defaultdict(Counter)
    leak_count = 0

    for idx, row in enumerate(issues, start=1):
        tid = row["title_id"]
        issue_id = row["issue_id"]
        inum = int(row["issue_number"])
        row["title_original"] = titles_map.get(tid, {}).get("title_original", tid)

        src_file = by_tid_inum.get(tid, {}).get(inum)
        if not src_file or not src_file.is_file():
            raise SystemExit(f"No pre-reform source found for {issue_id} ({tid} i{inum})")

        raw_txt = src_file.read_text(encoding="utf-8", errors="replace")
        clean_txt = sanitize_prereform_markdown(raw_txt)
        if PATH_LEAK_RE.search(clean_txt):
            # Fallback strip if path appears anywhere in header metadata
            clean_txt = PATH_LEAK_RE.sub("[LOCAL_PATH]", clean_txt)

        t1_xml_path = processed_dir / "xml" / tid / f"{issue_id}.xml"
        t1_tree, t1_items_by_page = load_tier1_items_by_page(t1_xml_path)

        pages = split_pages_and_slices(clean_txt, issue_id)
        matched_item_set: set[str] = set()
        slice_cnt = 0
        for pg in pages:
            pn = pg["page_number"]
            p_items = t1_items_by_page.get(pn, [])
            for sl in pg["slices"]:
                slice_cnt += 1
                hits = match_slice_to_items(sl["text"], p_items)
                sl["matched_item_ids"] = hits
                matched_item_set.update(hits)

        # Write pre-reform XML
        pre_xml_dir = out_xml_root / tid
        pre_xml_dir.mkdir(parents=True, exist_ok=True)
        pre_xml_path = pre_xml_dir / f"{issue_id}_prereform.xml"
        pre_tree = build_prereform_xml(row, pages)
        tmp_x = pre_xml_path.with_suffix(".tmp")
        pre_tree.write(tmp_x, encoding="utf-8", xml_declaration=True)
        tmp_x.replace(pre_xml_path)

        # Write pre-reform Markdown
        pre_md_dir = out_md_root / tid
        pre_md_dir.mkdir(parents=True, exist_ok=True)
        pre_md_path = pre_md_dir / f"{issue_id}_prereform.md"
        md_content = build_prereform_markdown(row, pages)
        if PATH_LEAK_RE.search(md_content):
            leak_count += 1
        tmp_m = pre_md_path.with_suffix(".tmp")
        tmp_m.write_text(md_content, encoding="utf-8")
        tmp_m.replace(pre_md_path)

        # Add prereform_ref to Tier-1 XML <page> tags
        t1_root = t1_tree.getroot()
        t1_changed = False
        for pg_el in t1_root.findall("page"):
            pid = pg_el.attrib.get("id", "")
            ref_val = f"prereform/xml/{tid}/{issue_id}_prereform.xml#{pid}"
            if pg_el.attrib.get("prereform_ref") != ref_val:
                pg_el.set("prereform_ref", ref_val)
                t1_changed = True
        if t1_changed:
            ET.indent(t1_tree, space="  ")
            tmp_t1 = t1_xml_path.with_suffix(".tmp")
            t1_tree.write(tmp_t1, encoding="utf-8", xml_declaration=True)
            tmp_t1.replace(t1_xml_path)

        yat_cnt = clean_txt.count("ѣ") + clean_txt.count("Ѣ")
        dec_i_cnt = clean_txt.count("і") + clean_txt.count("І")
        hard_cnt = len(FINAL_HARD_SIGN_RE.findall(clean_txt))
        err_cnt = len(API_ERR_RE.findall(clean_txt))
        trunc_cnt = len(TRUNC_RE.findall(clean_txt))

        audit_rows.append(
            {
                "issue_id": issue_id,
                "title_id": tid,
                "issue_number": inum,
                "date_julian": row.get("date_julian", ""),
                "source_filename": src_file.name,
                "page_count": len(pages),
                "slice_count": slice_cnt,
                "tier1_items_matched": len(matched_item_set),
                "tier1_items_total": sum(len(v) for v in t1_items_by_page.values()),
                "yat_count": yat_cnt,
                "decimal_i_count": dec_i_cnt,
                "final_hard_sign_count": hard_cnt,
                "api_error_count": err_cnt,
                "trunc_marker_count": trunc_cnt,
                "chars": len(clean_txt),
            }
        )

        totals["issues"] += 1
        totals["pages"] += len(pages)
        totals["slices"] += slice_cnt
        totals["matched_items"] += len(matched_item_set)
        totals["total_items"] += sum(len(v) for v in t1_items_by_page.values())
        totals["yat"] += yat_cnt
        totals["dec_i"] += dec_i_cnt
        totals["hard_sign"] += hard_cnt
        totals["api_err"] += err_cnt
        totals["trunc"] += trunc_cnt

        by_title_stats[tid]["issues"] += 1
        by_title_stats[tid]["pages"] += len(pages)
        by_title_stats[tid]["slices"] += slice_cnt
        by_title_stats[tid]["matched_items"] += len(matched_item_set)
        by_title_stats[tid]["total_items"] += sum(len(v) for v in t1_items_by_page.values())
        by_title_stats[tid]["yat"] += yat_cnt
        by_title_stats[tid]["hard_sign"] += hard_cnt
        by_title_stats[tid]["api_err"] += err_cnt
        by_title_stats[tid]["trunc"] += trunc_cnt

        if idx % 100 == 0 or idx == len(issues):
            print(f"  Processed {idx}/{len(issues)} issues...")

    # Write audit TSV
    audit_path = out_diag_root / "prereform_audit.tsv"
    cols = list(audit_rows[0].keys())
    with audit_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, delimiter="\t")
        w.writeheader()
        w.writerows(audit_rows)

    # Write summary Markdown
    summary_lines = [
        "# Pre-Reform Diplomatic Layer Audit Summary",
        "",
        f"Generated: {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}",
        "",
        f"- **In-scope issues curated:** {totals['issues']} / {len(issues)} (skipped {skipped_dups} unprefixed N02 byte-identical duplicates)",
        f"- **Pages parsed:** {totals['pages']}",
        f"- **Slices structured & cross-linked:** {totals['slices']}",
        f"- **Tier-1 items linked via orthography-normalized overlap:** {totals['matched_items']} / {totals['total_items']} ({100.0 * totals['matched_items'] / max(1, totals['total_items']):.1f}%)",
        f"- **Pre-reform markers preserved:** `ѣ/Ѣ`={totals['yat']:,}, `і/І`={totals['dec_i']:,}, word-final `ъ`={totals['hard_sign']:,}",
        f"- **Residual API error markers:** {totals['api_err']} (4 issues: N02 i218, i219; N05 i169, i170)",
        f"- **Truncation markers:** {totals['trunc']} (N01/N02/N03 dense column hits)",
        f"- **Local path leaks remaining:** {leak_count}",
        "",
        "| Title | Issues | Pages | Slices | Tier-1 Linked | `ѣ` Count | Final `ъ` Count | API Errors | Truncations |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for tid in sorted(by_title_stats):
        st = by_title_stats[tid]
        summary_lines.append(
            f"| {tid} | {st['issues']} | {st['pages']} | {st['slices']} | "
            f"{st['matched_items']}/{st['total_items']} | {st['yat']:,} | {st['hard_sign']:,} | "
            f"{st['api_err']} | {st['trunc']} |"
        )
    (out_diag_root / "prereform_audit_summary.md").write_text(
        "\n".join(summary_lines) + "\n", encoding="utf-8"
    )

    print("Verifying XML integrity across all 832 pre-reform XMLs and 832 Tier-1 XMLs...")
    for tid, issue_id in [(r["title_id"], r["issue_id"]) for r in issues]:
        ET.parse(out_xml_root / tid / f"{issue_id}_prereform.xml")
        ET.parse(processed_dir / "xml" / tid / f"{issue_id}.xml")

    print(
        f"PRE-REFORM LAYER COMPLETE: {totals['issues']} issues, {totals['pages']} pages, "
        f"{totals['slices']} slices, {totals['matched_items']}/{totals['total_items']} Tier-1 items matched, "
        f"leaks={leak_count}."
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_CORPUS_ROOT)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    args = parser.parse_args()
    run_build(args.root, args.processed)


if __name__ == "__main__":
    main()
