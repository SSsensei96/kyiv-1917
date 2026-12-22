#!/usr/bin/env python3
"""
evaluate_tier2_benchmark.py
===========================
Diplomatic (Pre-Reform) Quantitative Evaluation Suite for the 1917 Kyiv Historical
Press Corpus (Tier 2D).

Evaluates 6 diplomatic configurations strictly on the pre-reform layer against the
49-page human-verified Ground-Truth benchmark (763 editorial boxes; canonical GT:
v2 removes Markdown table formatting before measuring lengths. 55 ad blocks
excluded from text scoring and masked on whole-page inputs):

  1. tess_box     Tesseract 5 Oracle-Box (orus/ukr+orus, 2x upscale, --psm 6)
  2. tess_page    Tesseract 5 Full-Page (orus/ukr+orus, ad-masked, --psm 1)
  3. vlm_37       Whole-Page VLM — Uniform gemini-3.7-flash (49 pages)
  4. vlm_25       Whole-Page VLM — Uniform gemini-2.5-flash (49 pages)
  5. vlm_matched  Whole-Page VLM — Title-Matched (N01: 3.8-flash, N06: 3.7-flash,
                  N02-N05/N07: 2.5-flash matching pipeline Stage-1 models)
  6. stage1       Pipeline Stage-1 Pre-Reform Slices (processed/prereform/)

Primary recognition metric:
  Chunked Best-Span CER / WER (word-boundary pieces of CHUNK_CHARS = 250 by default),
  plus sensitivity sweep across CHUNK_CHARS = {125, 250, 500, 1000, full_box},
  per-box CER distribution quantiles (median, IQR, <=5%, <=10%),
  GT provenance split (`text_unchanged` 564 boxes vs `text_edited` 199 boxes),
  page extra-text breakdown (all vs ad-free vs ad-bearing pages),
  full-issue cross-page audit of Stage-1 missed boxes,
  separate Strict Page-Concatenated Reading-Order / BoW table, and
  50-sample Stage-4 Deduplication Snippet Audit (dedup_log.tsv).

Reproducible offline from cached outputs without requiring `google-genai` or live
Tesseract binaries when caches are present.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Sequence

from rapidfuzz import fuzz as rffuzz
from rapidfuzz.distance import Levenshtein as RFLevenshtein

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_BENCH_DIR = next(
    (d for d in (SCRIPT_DIR.parent, SCRIPT_DIR.parents[1] / "Scans and Transcription/processed/tier2_benchmark")
     if (d / "sample_manifest.tsv").is_file()), SCRIPT_DIR.parent)
DEFAULT_PROCESSED_DIR = DEFAULT_BENCH_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

WORD_TOK_RE = re.compile(r"[^\W_]+(?:'[^\W_]+)*", re.UNICODE)
FOUND_CER = 0.50
CHUNK_SIZES = [125, 250, 500, 1000, 999999]

SYSTEM_SPECS = [
    ("tess_box", "Tesseract 5, oracle boxes (orus/ukr+orus, 2x, --psm 6)"),
    ("tess_page", "Tesseract 5, full page (orus/ukr+orus, ad-masked, --psm 1)"),
    ("vlm_37", "Whole-Page VLM — Uniform gemini-3.7-flash (49 pages)"),
    ("vlm_25", "Whole-Page VLM — Uniform gemini-2.5-flash (49 pages)"),
    ("vlm_matched", "Whole-Page VLM — Title-Matched (N01:3.8, N06:3.7, else 2.5)"),
    ("stage1", "Pipeline Stage-1 Pre-Reform Slices (processed/prereform/)"),
]

STAGE1_MODEL_MAP = {
    "N01": "gemini-3.8-flash",
    "N02": "gemini-2.5-flash",
    "N03": "gemini-2.5-flash",
    "N04": "gemini-2.5-flash",
    "N05": "gemini-2.5-flash",
    "N06": "gemini-3.7-flash",
    "N07": "gemini-2.5-flash",
}


from scoring_v2 import flatten_tables


def prep_diplomatic(text: str) -> str:
    return frozen_preparation(flatten_tables(text or ""))


def frozen_preparation(text: str) -> str:
    t = re.sub(r"<!--.*?-->", "", text or "", flags=re.S)
    t = tier2_io.strip_markdown_syntax(t)
    t = re.sub(
        r"([а-яА-ЯёЁѣѢіІїЇєЄґҐѳѲѵѴA-Za-z])[-‐‑]\s*\r?\n\s*([а-яёѣіїєґѳѵa-z])",
        r"\1\2",
        t,
    )
    t = re.sub(r"[«»„“”‟]", '"', t)
    t = re.sub(r"[—–−]", "-", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def seq_edit_distance(a: Sequence[Any], b: Sequence[Any]) -> int:
    if a == b:
        return 0
    return int(RFLevenshtein.distance(a, b))


def bow_counts(ref_text: str, hyp_text: str) -> tuple[int, int, int]:
    rtoks = WORD_TOK_RE.findall(ref_text.lower())
    htoks = WORD_TOK_RE.findall(hyp_text.lower())
    inter = sum((Counter(rtoks) & Counter(htoks)).values())
    return inter, len(rtoks), len(htoks)


def chunks_for_text(ref: str, chunk_chars: int) -> list[str]:
    if not ref:
        return []
    if chunk_chars >= len(ref):
        return [ref]
    out: list[str] = []
    cur: list[str] = []
    n = 0
    for w in ref.split(" "):
        cur.append(w)
        n += len(w) + 1
        if n >= chunk_chars:
            out.append(" ".join(cur))
            cur, n = [], 0
    if cur:
        tail = " ".join(cur)
        if out and len(tail) < max(1, chunk_chars // 3):
            out[-1] = out[-1] + " " + tail
        else:
            out.append(tail)
    return out


def best_span(ref: str, page: str) -> tuple[int, int, int]:
    """Return (edit_distance, span_start, span_end) of the best local match of ref in page."""
    if not ref:
        return 0, 0, 0
    if not page:
        return len(ref), 0, 0
    if len(ref) >= len(page):
        return int(RFLevenshtein.distance(ref, page)), 0, len(page)
    if len(ref) <= 220:
        aln = rffuzz.partial_ratio_alignment(ref, page)
        if aln is None:
            return len(ref), 0, 0
        s = max(0, min(len(page), aln.dest_start))
        e = max(s, min(len(page), aln.dest_end))
        return int(RFLevenshtein.distance(ref, page[s:e])), s, e

    plen = 80
    n_probes = min(14, max(3, len(ref) // 600 + 3))
    hits: list[tuple[int, int, int, float]] = []
    for k in range(n_probes):
        off = (
            0
            if k == 0
            else (len(ref) - plen if k == n_probes - 1 else int(k * (len(ref) - plen) / (n_probes - 1)))
        )
        aln = rffuzz.partial_ratio_alignment(ref[off : off + plen], page)
        if aln is not None and aln.score >= 60.0:
            hits.append((off, aln.dest_start, aln.dest_end, float(aln.score)))
    if not hits:
        return len(ref), 0, 0

    max_span = int(len(ref) * 1.4) + 160
    best_cl: list[tuple[int, int, int, float]] = []
    best_sc = -1.0
    for h in hits:
        w0 = max(0, h[1] - h[0] - 80)
        w1 = min(len(page), w0 + max_span)
        cl = [x for x in hits if w0 <= x[1] and x[2] <= w1]
        sc = sum(x[3] for x in cl)
        if sc > best_sc:
            best_sc, best_cl = sc, cl

    cands: list[tuple[int, int]] = []
    if best_cl:
        s = max(0, min(x[1] - x[0] for x in best_cl))
        e = min(len(page), max(x[2] + (len(ref) - (x[0] + plen)) for x in best_cl))
        if s < e and (e - s) <= max_span:
            cands.append((s, e))
        s = max(0, min(x[1] for x in best_cl))
        e = min(len(page), max(x[2] for x in best_cl))
        if s < e and (e - s) <= max_span:
            cands.append((s, e))
    top = max(hits, key=lambda x: x[3])
    s = max(0, top[1] - top[0])
    e = min(len(page), s + len(ref))
    if s < e:
        cands.append((s, e))

    best = (len(ref), 0, 0)
    for s0, e0 in set(cands):
        d = int(RFLevenshtein.distance(ref, page[s0:e0]))
        if d < best[0]:
            best = (d, s0, e0)
    return best


def load_prereform_page_text(
    processed_dir: Path, title_id: str, issue_id: str, page_num: int, ad_item_ids: set[str]
) -> str:
    pre_path = processed_dir / "prereform" / "xml" / title_id / f"{issue_id}_prereform.xml"
    if not pre_path.is_file():
        return ""
    rt = ET.parse(pre_path).getroot()
    pg = rt.find(f"page[@n='{page_num}']")
    if pg is None:
        return ""
    chunks: list[str] = []
    seen_tail_lines: list[str] = []
    for sl in pg.findall("slice"):
        mids = [x.strip() for x in (sl.attrib.get("matched_item_ids") or "").split(",") if x.strip()]
        if mids and all(mid in ad_item_ids for mid in mids):
            continue
        raw = sl.text or ""
        lines = []
        for ln in raw.splitlines():
            s = ln.strip()
            if s.startswith("<!--") and s.endswith("-->"):
                continue
            if re.match(r"^#{2,4}\s+(?:---\s*Part\b|\[?(?:Column|Колонка)\b|Slice\b|Header\b|Page head\b)", s, re.I):
                continue
            lines.append(ln)
        deduped_lines = []
        tail_set = {x.strip() for x in seen_tail_lines if len(x.strip()) > 20}
        started_overlap = True
        for ln in lines:
            if started_overlap and ln.strip() in tail_set:
                continue
            if ln.strip():
                started_overlap = False
            deduped_lines.append(ln)
        txt_block = "\n".join(deduped_lines).strip()
        if txt_block:
            chunks.append(txt_block)
            seen_tail_lines = [x for x in txt_block.splitlines() if x.strip()][-6:]
    return "\n\n".join(chunks)


def audit_deduplication(processed_dir: Path, out_dir: Path) -> dict[str, Any]:
    dedup_path = processed_dir / "diagnostics" / "dedup_log.tsv"
    rows = list(csv.DictReader(dedup_path.open(encoding="utf-8"), delimiter="\t"))
    same_page = sum(1 for r in rows if r["page_num"] == r["first_seen_page"])
    cross_page = len(rows) - same_page
    total_chars = sum(int(r["removed_chars"]) for r in rows)

    rng = random.Random(1917)
    by_title: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_title[r["title_id"]].append(r)

    sampled: list[dict[str, str]] = []
    per_t = 50 // max(1, len(by_title))
    leftovers: list[dict[str, str]] = []
    for tid in sorted(by_title):
        pool = list(by_title[tid])
        rng.shuffle(pool)
        sampled.extend(pool[:per_t])
        leftovers.extend(pool[per_t:])
    rng.shuffle(leftovers)
    sampled.extend(leftovers[: max(0, 50 - len(sampled))])
    sampled = sampled[:50]

    orig_root = processed_dir.parent / "original_language"
    audit_rows = []
    verified_in_source = 0
    for idx, r in enumerate(sampled, start=1):
        orig_file = orig_root / r["title_id"] / r["source_filename"]
        rep_file = processed_dir / "repaired_sources" / r["title_id"] / r["source_filename"]
        prev_snip = " ".join(r["preview"][:70].split())
        in_orig = False
        still_in_repaired = False
        if orig_file.is_file():
            otxt = " ".join(orig_file.read_text(encoding="utf-8", errors="replace").split())
            in_orig = prev_snip in otxt
        if rep_file.is_file():
            rtxt = " ".join(rep_file.read_text(encoding="utf-8", errors="replace").split())
            still_in_repaired = prev_snip in rtxt
        if in_orig:
            verified_in_source += 1
        classification = (
            "same_page_slice_overlap"
            if r["page_num"] == r["first_seen_page"]
            else "cross_page_duplicate_block"
        )
        audit_rows.append(
            {
                "sample_idx": idx,
                "title_id": r["title_id"],
                "source_filename": r["source_filename"],
                "page_num": r["page_num"],
                "first_seen_page": r["first_seen_page"],
                "kind": r["kind"],
                "classification": classification,
                "removed_chars": r["removed_chars"],
                "found_in_original": "true" if in_orig else "false",
                "first_copy_preserved": "true" if still_in_repaired else "false",
                "preview": r["preview"][:100],
            }
        )

    out_tsv = out_dir / "dedup_sample_50_audit.tsv"
    with out_tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(audit_rows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(audit_rows)

    return {
        "total_rows": len(rows),
        "total_chars": total_chars,
        "same_page": same_page,
        "cross_page": cross_page,
        "sample_size": len(audit_rows),
        "verified_in_orig": verified_in_source,
        "sample_same_page": sum(1 for a in audit_rows if a["classification"] == "same_page_slice_overlap"),
        "sample_cross_page": sum(1 for a in audit_rows if a["classification"] == "cross_page_duplicate_block"),
    }


def compute_aggregates(
    per_title_num_den: dict[str, tuple[int, int]], corpus_weights: dict[str, float]
) -> tuple[float, float, float]:
    tot_n = sum(n for n, _ in per_title_num_den.values())
    tot_d = sum(d for _, d in per_title_num_den.values())
    micro = tot_n / max(1, tot_d)
    rates = {tid: (n / max(1, d)) for tid, (n, d) in per_title_num_den.items()}
    macro = sum(rates.values()) / max(1, len(rates))
    wsum = sum(corpus_weights.get(tid, 0.0) for tid in rates)
    weighted = sum(rates[tid] * corpus_weights.get(tid, 0.0) for tid in rates) / max(1e-9, wsum)
    return micro, macro, weighted


def percentile_sorted(vals: list[float], q: float) -> float:
    if not vals:
        return 0.0
    if len(vals) == 1:
        return vals[0]
    pos = q * (len(vals) - 1)
    lo = int(pos)
    hi = min(len(vals) - 1, lo + 1)
    frac = pos - lo
    return vals[lo] * (1.0 - frac) + vals[hi] * frac


def _write_tsv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(rows)


def run_evaluation(bench_dir: Path, processed_dir: Path) -> None:
    eval_dir = bench_dir / "evaluation_v2"
    eval_dir.mkdir(parents=True, exist_ok=True)

    titles_rows = list(
        csv.DictReader((processed_dir / "metadata" / "titles.tsv").open(encoding="utf-8"), delimiter="\t")
    )
    corpus_word_weights = {r["title_id"]: float(r["word_count"]) for r in titles_rows}

    manifest = list(csv.DictReader((bench_dir / "sample_manifest.tsv").open(encoding="utf-8"), delimiter="\t"))

    # Load all required caches offline
    tess_cache_path = bench_dir / ".eval_tesseract_cache.json"
    vlm37_cache_path = bench_dir / ".eval_wholepage_vlm_cache.json"
    vlm_matched_cache_path = bench_dir / ".eval_wholepage_matched_vlm_cache.json"
    prefill_cache_path = bench_dir / ".tier2_diplomatic_crop_cache.json"
    for req_p in (tess_cache_path, vlm37_cache_path, vlm_matched_cache_path, prefill_cache_path):
        if not req_p.is_file():
            raise SystemExit(f"Required cache missing: {req_p}")

    tcache = json.loads(tess_cache_path.read_text(encoding="utf-8"))
    v37_cache = json.loads(vlm37_cache_path.read_text(encoding="utf-8"))
    vm_cache = json.loads(vlm_matched_cache_path.read_text(encoding="utf-8"))
    pf_cache = json.loads(prefill_cache_path.read_text(encoding="utf-8"))
    prefill_texts = {
        frozen_preparation(v.get("text", ""))
        for v in pf_cache.values()
        if isinstance(v, dict) and v.get("text")
    }

    # Verify cache completeness
    for m in manifest:
        pid, tid = m["page_id"], m["title_id"]
        if f"wp_v1:{pid}" not in v37_cache:
            raise SystemExit(f"Missing gemini-3.7-flash cache entry for {pid}")
        if f"wp_model_v1:gemini-2.5-flash:{pid}" not in vm_cache:
            raise SystemExit(f"Missing gemini-2.5-flash cache entry for {pid}")
        if tid == "N01" and f"wp_model_v1:gemini-3.8-flash:{pid}" not in vm_cache:
            raise SystemExit(f"Missing gemini-3.8-flash cache entry for {pid}")

    repair_pages: set[tuple[str, str, int]] = set()
    rep_log = processed_dir / "diagnostics" / "repair_log.tsv"
    if rep_log.is_file():
        for r in csv.DictReader(rep_log.open(encoding="utf-8"), delimiter="\t"):
            try:
                repair_pages.add((r["title_id"], r["issue_id"], int(r["page_num"])))
            except Exception:
                pass

    print("Step 1/4: Loading 49 verified pages & assembling 6 diplomatic system outputs...")
    page_texts: dict[str, dict[str, str]] = {}
    pages_ed_regs: dict[str, list[dict[str, Any]]] = {}
    page_has_ad: dict[str, bool] = {}
    raw_regions_word_count = 0

    all_seen_rids: set[str] = set()
    for m in manifest:
        pid, tid, iid, pn = m["page_id"], m["title_id"], m["issue_id"], int(m["page_number"])
        lflag = "ukr+orus" if tid in ("N03", "N04", "N05") else "orus"
        _, regs = tier2_io.read_page_xml(bench_dir / "page_xml" / f"{pid}.page.xml")
        for r in regs:
            assert r["region_id"] not in all_seen_rids, f"Duplicate region_id in benchmark: {r['region_id']}"
            all_seen_rids.add(r["region_id"])
        ed_regs = [r for r in regs if r["item_type"] not in ("advertisement", "illustration") and (r.get("text") or "").strip()]
        pages_ed_regs[pid] = ed_regs
        page_has_ad[pid] = any(r["item_type"] in ("advertisement", "illustration") for r in regs)
        for r in ed_regs:
            raw_regions_word_count += len((r.get("text") or "").split())

        ad_iids = {
            t.strip()
            for r in regs
            if r["item_type"] == "advertisement" and r.get("item_id")
            for t in r["item_id"].split(",")
            if t.strip()
        }
        v37_txt = prep_diplomatic(v37_cache[f"wp_v1:{pid}"]["text"])
        v25_txt = prep_diplomatic(vm_cache[f"wp_model_v1:gemini-2.5-flash:{pid}"]["text"])
        if tid == "N06":
            vmatched_txt = v37_txt
        elif tid == "N01":
            vmatched_txt = prep_diplomatic(vm_cache[f"wp_model_v1:gemini-3.8-flash:{pid}"]["text"])
        else:
            vmatched_txt = v25_txt

        page_texts[pid] = {
            "tess_page": prep_diplomatic(tcache[f"tess_page_v1:{pid}:{lflag}"]),
            "vlm_37": v37_txt,
            "vlm_25": v25_txt,
            "vlm_matched": vmatched_txt,
            "stage1": prep_diplomatic(load_prereform_page_text(processed_dir, tid, iid, pn, ad_iids)),
        }

    print("Step 2/4: Computing Chunked Best-Span CER/WER (CHUNK_CHARS=250 + chunk-size sweep)...")
    page_sys_keys = ["tess_page", "vlm_37", "vlm_25", "vlm_matched", "stage1"]
    all_sys_keys = [k for k, _ in SYSTEM_SPECS]

    # Per chunk-size accumulators: chunk_sz -> sys_key -> tid -> [ce, rc, we, rw, found_boxes, tot_boxes]
    chunk_acc: dict[int, dict[str, dict[str, list[int]]]] = {
        csz: {sk: defaultdict(lambda: [0, 0, 0, 0, 0, 0]) for sk in all_sys_keys} for csz in CHUNK_SIZES
    }
    box_rows_250: list[dict[str, Any]] = []
    extra_rows: list[dict[str, Any]] = []
    order_acc: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(lambda: [0, 0]))
    strict_page_rows: list[dict[str, Any]] = []
    missed_stage1_rows: list[dict[str, Any]] = []

    for idx_p, m in enumerate(manifest, start=1):
        pid, tid, iid, pn = m["page_id"], m["title_id"], m["issue_id"], int(m["page_number"])
        lflag = "ukr+orus" if tid in ("N03", "N04", "N05") else "orus"
        ed_regs = pages_ed_regs[pid]
        ptxts = page_texts[pid]

        # Precompute Tesseract oracle-box texts keyed by unique (region_id, bbox)
        tbox_by_box: dict[tuple[str, int, int, int, int], str] = {}
        for r in ed_regs:
            rid = r["region_id"]
            bkey = (rid, r["x"], r["y"], r["w"], r["h"])
            ckey_b = f"tess_box_v1:{rid}:{r['x']},{r['y']},{r['w']},{r['h']}:{lflag}"
            tbox_by_box[bkey] = prep_diplomatic(tcache[ckey_b])

        # Strict page-order evaluation & BoW
        gt_page_dip = prep_diplomatic("\n\n".join((r.get("text") or "").strip() for r in ed_regs))
        gt_page_w = gt_page_dip.split()
        tbox_page_dip = prep_diplomatic(
            "\n\n".join(tbox_by_box[(r["region_id"], r["x"], r["y"], r["w"], r["h"])] for r in ed_regs)
        )
        strict_hyps = {"tess_box": tbox_page_dip, **ptxts}
        sprow: dict[str, Any] = {
            "page_id": pid,
            "title_id": tid,
            "gt_page_words": len(gt_page_w),
            "gt_page_chars": len(gt_page_dip),
        }
        for sk in all_sys_keys:
            hyp = strict_hyps[sk]
            dc = seq_edit_distance(gt_page_dip, hyp)
            dw = seq_edit_distance(gt_page_w, hyp.split())
            inter, n_r, n_h = bow_counts(gt_page_dip, hyp)
            order_acc[f"{sk}_strict_cer"][tid][0] += dc
            order_acc[f"{sk}_strict_cer"][tid][1] += len(gt_page_dip)
            order_acc[f"{sk}_strict_wer"][tid][0] += dw
            order_acc[f"{sk}_strict_wer"][tid][1] += len(gt_page_w)
            order_acc[f"{sk}_bow_rec"][tid][0] += inter
            order_acc[f"{sk}_bow_rec"][tid][1] += n_r
            order_acc[f"{sk}_bow_f1"][tid][0] += 2 * inter
            order_acc[f"{sk}_bow_f1"][tid][1] += n_r + n_h
            sprow[f"{sk}_strict_cer"] = f"{dc / max(1, len(gt_page_dip)):.4f}"
            sprow[f"{sk}_bow_rec"] = f"{inter / max(1, n_r):.4f}"
            sprow[f"{sk}_bow_f1"] = f"{(2.0 * inter) / max(1, n_r + n_h):.4f}"
        strict_page_rows.append(sprow)

        # Track uncovered page chars at CHUNK_CHARS=250
        cov_250 = {sk: bytearray(len(ptxts[sk])) for sk in page_sys_keys}

        for r in ed_regs:
            rid = r["region_id"]
            ref = prep_diplomatic(r["text"])
            rw_list = ref.split()
            rc, rw = len(ref), len(rw_list)
            frozen = frozen_preparation(r["text"])
            frame_words = len(frozen.split())
            prov = "text_unchanged" if frozen in prefill_texts else "text_edited"
            if prov == "text_unchanged":
                if r["item_type"] == "masthead":
                    stratum = "unchanged_masthead"
                elif 15 <= frame_words <= 95:
                    stratum = "unchanged_non_masthead_15_95w"
                elif frame_words > 95:
                    stratum = "unchanged_non_masthead_gt95w"
                else:
                    stratum = "unchanged_non_masthead_lt15w"
            else:
                stratum = "text_edited"

            hyp_tbox = tbox_by_box[(rid, r["x"], r["y"], r["w"], r["h"])]
            tbox_ce = seq_edit_distance(ref, hyp_tbox)
            tbox_we = seq_edit_distance(rw_list, hyp_tbox.split())

            brow: dict[str, Any] = {
                "page_id": pid,
                "title_id": tid,
                "region_id": rid,
                "item_type": r["item_type"],
                "provenance": prov,
                "provenance_stratum": stratum,
                "ref_chars": rc,
                "ref_words": rw,
                "tess_box_ce": tbox_ce,
                "tess_box_we": tbox_we,
            }

            for csz in CHUNK_SIZES:
                # Tess box is invariant across chunk sizes
                tb_a = chunk_acc[csz]["tess_box"][tid]
                tb_a[0] += tbox_ce
                tb_a[1] += rc
                tb_a[2] += tbox_we
                tb_a[3] += rw
                tb_a[4] += 1 if tbox_ce <= FOUND_CER * rc else 0
                tb_a[5] += 1

                ch_list = chunks_for_text(ref, csz)
                for sk in page_sys_keys:
                    page_s = ptxts[sk]
                    ce = we = 0
                    for ch in ch_list:
                        d, s0, e0 = best_span(ch, page_s)
                        ce += d
                        we += seq_edit_distance(ch.split(), page_s[s0:e0].split()) if e0 > s0 else len(ch.split())
                        if csz == 250 and e0 > s0:
                            cov_250[sk][s0:e0] = bytes([1]) * (e0 - s0)
                    sa = chunk_acc[csz][sk][tid]
                    sa[0] += ce
                    sa[1] += rc
                    sa[2] += we
                    sa[3] += rw
                    sa[4] += 1 if ce <= FOUND_CER * rc else 0
                    sa[5] += 1
                    if csz == 250:
                        brow[f"{sk}_ce"] = ce
                        brow[f"{sk}_we"] = we

            box_rows_250.append(brow)

            # Full-issue search for Stage-1 missed boxes (CER > 50% at 250-char chunking)
            if brow["stage1_ce"] > FOUND_CER * rc:
                pre_p = processed_dir / "prereform" / "xml" / tid / f"{iid}_prereform.xml"
                other_best_cer = 1.0
                other_best_pn: int | None = None
                if pre_p.is_file():
                    pre_rt = ET.parse(pre_p).getroot()
                    for opg in pre_rt.findall("page"):
                        opn = int(opg.attrib["n"])
                        if opn == pn:
                            continue
                        otxt = prep_diplomatic("\n\n".join((sl.text or "") for sl in opg.findall("slice")))
                        oce = sum(best_span(ch, otxt)[0] for ch in chunks_for_text(ref, 250))
                        ocer = oce / max(1, rc)
                        if ocer < other_best_cer:
                            other_best_cer = ocer
                            other_best_pn = opn
                if other_best_cer <= 0.35 and other_best_pn is not None:
                    miss_cat = "found_on_other_page_of_issue"
                elif r["item_type"] in ("masthead", "service"):
                    miss_cat = "masthead_or_service_header"
                else:
                    miss_cat = "not_located_in_stage1"

                missed_stage1_rows.append(
                    {
                        "page_id": pid,
                        "region_id": rid,
                        "title_id": tid,
                        "item_type": r["item_type"],
                        "ref_words": rw,
                        "ref_chars": rc,
                        "stage1_box_cer": f"{brow['stage1_ce'] / max(1, rc):.4f}",
                        "vlm_matched_box_cer": f"{brow['vlm_matched_ce'] / max(1, rc):.4f}",
                        "best_other_page_n": str(other_best_pn or ""),
                        "best_other_page_cer": f"{other_best_cer:.4f}",
                        "cause_category": miss_cat,
                        "gt_preview": ref[:90],
                    }
                )

        erow: dict[str, Any] = {
            "page_id": pid,
            "title_id": tid,
            "has_ad_box": "true" if page_has_ad[pid] else "false",
        }
        for sk in page_sys_keys:
            plen = len(ptxts[sk])
            uncov = plen - cov_250[sk].count(1)
            erow[f"{sk}_chars"] = plen
            erow[f"{sk}_uncovered_chars"] = uncov
            erow[f"{sk}_extra_rate"] = f"{uncov / max(1, plen):.4f}"
        extra_rows.append(erow)

        if idx_p % 10 == 0 or idx_p == len(manifest):
            print(f"  Scored {idx_p}/{len(manifest)} pages (chunk sweep across {len(CHUNK_SIZES)} piece sizes)")

    print("Step 3/4: Aggregating tables, quantiles, provenance splits, and Stage-4 50-sample audit...")
    tot_gt_chars = sum(r["ref_chars"] for r in box_rows_250)
    tot_gt_words = sum(r["ref_words"] for r in box_rows_250)
    tot_page_joined_words = sum(int(r["gt_page_words"]) for r in strict_page_rows)

    # Extra-text aggregates (All 49, 30 ad-free, 19 ad-bearing)
    extra_stats: dict[str, dict[str, float]] = {}
    for sk in page_sys_keys:
        all_u = sum(r[f"{sk}_uncovered_chars"] for r in extra_rows)
        all_t = sum(r[f"{sk}_chars"] for r in extra_rows)
        nof_u = sum(r[f"{sk}_uncovered_chars"] for r in extra_rows if r["has_ad_box"] == "false")
        nof_t = sum(r[f"{sk}_chars"] for r in extra_rows if r["has_ad_box"] == "false")
        adf_u = sum(r[f"{sk}_uncovered_chars"] for r in extra_rows if r["has_ad_box"] == "true")
        adf_t = sum(r[f"{sk}_chars"] for r in extra_rows if r["has_ad_box"] == "true")
        extra_stats[sk] = {
            "all": all_u / max(1, all_t),
            "ad_free": nof_u / max(1, nof_t),
            "ad_bearing": adf_u / max(1, adf_t),
        }

    # 1. summary_systems.tsv (primary CHUNK_CHARS = 250)
    summary_rows: list[dict[str, Any]] = []
    for sk, desc in SYSTEM_SPECS:
        tmap = chunk_acc[250][sk]
        c_mi, c_ma, c_ww = compute_aggregates({t: (tmap[t][0], tmap[t][1]) for t in tmap}, corpus_word_weights)
        w_mi, w_ma, w_ww = compute_aggregates({t: (tmap[t][2], tmap[t][3]) for t in tmap}, corpus_word_weights)
        f_mi, f_ma, f_ww = compute_aggregates({t: (tmap[t][4], tmap[t][5]) for t in tmap}, corpus_word_weights)
        ex = extra_stats.get(sk)
        summary_rows.append(
            {
                "system": sk,
                "description": desc,
                "dip_cer_micro": f"{c_mi:.4f}",
                "dip_cer_macro": f"{c_ma:.4f}",
                "dip_cer_word_weighted": f"{c_ww:.4f}",
                "dip_wer_micro": f"{w_mi:.4f}",
                "dip_wer_macro": f"{w_ma:.4f}",
                "dip_wer_word_weighted": f"{w_ww:.4f}",
                "boxes_found_rate": f"{f_mi:.4f}",
                "extra_text_all49": f"{ex['all']:.4f}" if ex else "",
                "extra_text_ad_free30": f"{ex['ad_free']:.4f}" if ex else "",
                "extra_text_ad_bearing19": f"{ex['ad_bearing']:.4f}" if ex else "",
            }
        )
    _write_tsv(eval_dir / "summary_systems.tsv", summary_rows)

    # 2. chunk_size_sensitivity.tsv
    sens_rows: list[dict[str, Any]] = []
    for sk, desc in SYSTEM_SPECS:
        row: dict[str, Any] = {"system": sk, "description": desc}
        for csz in CHUNK_SIZES:
            lbl = "full_box" if csz > 100000 else f"c{csz}"
            tmap = chunk_acc[csz][sk]
            c_mi, c_ma, _ = compute_aggregates({t: (tmap[t][0], tmap[t][1]) for t in tmap}, corpus_word_weights)
            w_mi, _, _ = compute_aggregates({t: (tmap[t][2], tmap[t][3]) for t in tmap}, corpus_word_weights)
            row[f"{lbl}_cer_micro"] = f"{c_mi:.4f}"
            row[f"{lbl}_cer_macro"] = f"{c_ma:.4f}"
            row[f"{lbl}_wer_micro"] = f"{w_mi:.4f}"
        sens_rows.append(row)
    _write_tsv(eval_dir / "chunk_size_sensitivity.tsv", sens_rows)

    # 3. box_cer_quantiles.tsv
    quant_rows: list[dict[str, Any]] = []
    for sk, desc in SYSTEM_SPECS:
        cers = sorted(r[f"{sk}_ce"] / max(1, r["ref_chars"]) for r in box_rows_250)
        quant_rows.append(
            {
                "system": sk,
                "description": desc,
                "boxes": len(cers),
                "p25": f"{percentile_sorted(cers, 0.25):.4f}",
                "median": f"{percentile_sorted(cers, 0.50):.4f}",
                "p75": f"{percentile_sorted(cers, 0.75):.4f}",
                "p90": f"{percentile_sorted(cers, 0.90):.4f}",
                "pct_le_5pct_cer": f"{sum(1 for x in cers if x <= 0.05) / max(1, len(cers)):.4f}",
                "pct_le_10pct_cer": f"{sum(1 for x in cers if x <= 0.10) / max(1, len(cers)):.4f}",
            }
        )
    _write_tsv(eval_dir / "box_cer_quantiles.tsv", quant_rows)

    # 4. by_provenance_metrics.tsv (canonical text_unchanged=564 vs text_edited=199 + sub-strata)
    def _subset_agg(sub: list[dict[str, Any]], label: str, group_kind: str) -> dict[str, Any]:
        rc = sum(r["ref_chars"] for r in sub)
        rw = sum(r["ref_words"] for r in sub)
        out: dict[str, Any] = {
            "group_kind": group_kind,
            "provenance_group": label,
            "boxes": len(sub),
            "chars": rc,
            "words": rw,
        }
        for sk in all_sys_keys:
            out[f"{sk}_cer"] = f"{sum(r[f'{sk}_ce'] for r in sub) / max(1, rc):.4f}"
            out[f"{sk}_wer"] = f"{sum(r[f'{sk}_we'] for r in sub) / max(1, rw):.4f}"
        return out

    prov_rows = [
        _subset_agg([r for r in box_rows_250 if r["provenance"] == "text_unchanged"], "text_unchanged", "primary"),
        _subset_agg([r for r in box_rows_250 if r["provenance"] == "text_edited"], "text_edited", "primary"),
        _subset_agg(
            [r for r in box_rows_250 if r["provenance_stratum"] == "unchanged_non_masthead_15_95w"],
            "unchanged_non_masthead_15_95w (Phase3_frame)",
            "stratum",
        ),
        _subset_agg(
            [r for r in box_rows_250 if r["provenance_stratum"] == "unchanged_non_masthead_gt95w"],
            "unchanged_non_masthead_gt95w",
            "stratum",
        ),
        _subset_agg(
            [r for r in box_rows_250 if r["provenance_stratum"] == "unchanged_non_masthead_lt15w"],
            "unchanged_non_masthead_lt15w",
            "stratum",
        ),
        _subset_agg(
            [r for r in box_rows_250 if r["provenance_stratum"] == "unchanged_masthead"],
            "unchanged_masthead",
            "stratum",
        ),
    ]
    _write_tsv(eval_dir / "by_provenance_metrics.tsv", prov_rows)

    # 5. by_title_metrics.tsv
    by_title_rows: list[dict[str, Any]] = []
    tot_w_corp = sum(corpus_word_weights.values())
    for tid in sorted(corpus_word_weights):
        sub = [r for r in box_rows_250 if r["title_id"] == tid]
        rc = sum(r["ref_chars"] for r in sub)
        row_t: dict[str, Any] = {
            "title_id": tid,
            "lang": "uk" if tid in ("N03", "N04", "N05") else "ru",
            "stage1_model": STAGE1_MODEL_MAP[tid],
            "corpus_word_share": f"{corpus_word_weights[tid] / tot_w_corp:.4f}",
            "boxes": len(sub),
            "gt_chars": rc,
        }
        for sk in all_sys_keys:
            row_t[f"{sk}_cer"] = f"{sum(r[f'{sk}_ce'] for r in sub) / max(1, rc):.4f}"
        # Stage-1 extra text rate per title
        t_ex_u = sum(r["stage1_uncovered_chars"] for r in extra_rows if r["title_id"] == tid)
        t_ex_c = sum(r["stage1_chars"] for r in extra_rows if r["title_id"] == tid)
        row_t["stage1_extra_text"] = f"{t_ex_u / max(1, t_ex_c):.4f}"
        row_t["stage1_boxes_found"] = f"{sum(1 for r in sub if r['stage1_ce'] <= FOUND_CER * r['ref_chars']) / max(1, len(sub)):.4f}"
        by_title_rows.append(row_t)
    _write_tsv(eval_dir / "by_title_metrics.tsv", by_title_rows)

    # 6. by_genre_box_metrics.tsv
    by_genre_rows: list[dict[str, Any]] = []
    for tp in sorted({r["item_type"] for r in box_rows_250}):
        sub = [r for r in box_rows_250 if r["item_type"] == tp]
        rc = sum(r["ref_chars"] for r in sub)
        row_g: dict[str, Any] = {"item_type": tp, "boxes": len(sub), "gt_chars": rc}
        for sk in all_sys_keys:
            row_g[f"{sk}_cer"] = f"{sum(r[f'{sk}_ce'] for r in sub) / max(1, rc):.4f}"
        by_genre_rows.append(row_g)
    _write_tsv(eval_dir / "by_genre_box_metrics.tsv", by_genre_rows)

    # 7. strict_page_order_metrics.tsv
    strict_summary_rows: list[dict[str, Any]] = []
    for sk, desc in SYSTEM_SPECS:
        c_mi, c_ma, c_ww = compute_aggregates({t: tuple(v) for t, v in order_acc[f"{sk}_strict_cer"].items()}, corpus_word_weights)
        w_mi, w_ma, _ = compute_aggregates({t: tuple(v) for t, v in order_acc[f"{sk}_strict_wer"].items()}, corpus_word_weights)
        r_mi, r_ma, _ = compute_aggregates({t: tuple(v) for t, v in order_acc[f"{sk}_bow_rec"].items()}, corpus_word_weights)
        f_mi, f_ma, _ = compute_aggregates({t: tuple(v) for t, v in order_acc[f"{sk}_bow_f1"].items()}, corpus_word_weights)
        strict_summary_rows.append(
            {
                "system": sk,
                "description": desc,
                "strict_page_cer_micro": f"{c_mi:.4f}",
                "strict_page_cer_macro": f"{c_ma:.4f}",
                "strict_page_cer_word_wt": f"{c_ww:.4f}",
                "strict_page_wer_micro": f"{w_mi:.4f}",
                "strict_page_wer_macro": f"{w_ma:.4f}",
                "page_bow_recall_micro": f"{r_mi:.4f}",
                "page_bow_recall_macro": f"{r_ma:.4f}",
                "page_bow_f1_micro": f"{f_mi:.4f}",
                "page_bow_f1_macro": f"{f_ma:.4f}",
            }
        )
    _write_tsv(eval_dir / "strict_page_order_metrics.tsv", strict_summary_rows)

    _write_tsv(eval_dir / "box_level_scores.tsv", box_rows_250)
    _write_tsv(eval_dir / "page_extra_text.tsv", extra_rows)
    _write_tsv(eval_dir / "per_page_metrics.tsv", strict_page_rows)
    _write_tsv(eval_dir / "stage1_missed_boxes_audit.tsv", missed_stage1_rows)

    dedup_stats = audit_deduplication(processed_dir, eval_dir)

    # Read before/after link-cleanup delta if present
    link_comp_path = bench_dir / "audit_logs" / "stage1_before_vs_after_link_cleanup.json"
    link_comp = json.loads(link_comp_path.read_text(encoding="utf-8")) if link_comp_path.is_file() else None

    # Render Markdown report
    pc = lambda s: f"{100.0 * float(s):.2f}%" if s != "" else "—"
    miss_counts = Counter(r["cause_category"] for r in missed_stage1_rows)

    md = [
        "# Tier 2D diplomatic benchmark, scoring version 2",
        "",
        "Markdown tables are read row by row without pipes or alignment markup. The original PAGE files, prefill classification, Phase 3 sampling frame and cached system outputs remain frozen. Reference lengths here use the cleaned text. Earlier scores remain under evaluation/. The reference is under review.",
        "",
        f"Generated: `{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}`",
        "",
        "## Scope & Canonical Ground-Truth Counts",
        "",
        "- **Evaluation Scope:** **Strictly Diplomatic (Pre-Reform) layer only.** Modernized Tier-1 text (`processed/xml/`) is out of scope for OCR recognition scoring; Stage-4 deduplication snippet retention (`dedup_log.tsv`) is audited separately in Section 7.",
        f"- **Canonical GT Definition:** **`763` editorial boxes**, **`{tot_gt_words:,}` words**, **`{tot_gt_chars:,}` chars** summed across all verified editorial boxes after `prep_diplomatic` (end-of-line syllabic hyphens rejoined, `55` verified advertisement boxes excluded from text scoring and masked on whole-page inputs).",
        f"  - *Reconciliation note:* Raw whitespace tokens in PAGE XML before preparation, keyed by `regions.tsv` = `{raw_regions_word_count:,}`; page-concatenated whitespace tokens across the 49 joined page strings = `{tot_page_joined_words:,}`.",
        "- **Metric Definition & Limitation:** Primary scores use **Chunked Best-Span CER / WER** (word-boundary pieces of `250` characters matched independently to each piece's heuristically selected span in system page text; oracle-box Tesseract scored directly on its verified box output). Because chunks match non-exclusively, duplicated text is not penalized in CER and smaller piece sizes grant slightly higher matching freedom; Section 2 reports the full piece-size sensitivity sweep (`125` to `full_box`), Section 1 reports `Extra Text Rate` (split by ad-free vs ad-bearing pages), and Section 6 separates strict page-concatenated reading-order sensitivity.",
        "",
        "## 1. Primary System Comparison (250-Char Chunked Best-Span Diplomatic CER / WER)",
        "",
        "| System | Dip CER (Micro / Macro / Word-Wt) | Dip WER (Micro / Macro / Word-Wt) | Boxes Found (`<=50%` CER) | Extra Text (All 49 / 30 Ad-Free / 19 Ad-Bearing) |",
        "|---|---|---|---|---|",
    ]
    for r in summary_rows:
        ex_str = (
            f"{pc(r['extra_text_all49'])} / {pc(r['extra_text_ad_free30'])} / {pc(r['extra_text_ad_bearing19'])}"
            if r["extra_text_all49"]
            else "—"
        )
        md.append(
            f"| {r['description']} | {pc(r['dip_cer_micro'])} / {pc(r['dip_cer_macro'])} / {pc(r['dip_cer_word_weighted'])} | "
            f"{pc(r['dip_wer_micro'])} / {pc(r['dip_wer_macro'])} / {pc(r['dip_wer_word_weighted'])} | "
            f"{pc(r['boxes_found_rate'])} | {ex_str} |"
        )

    # Runaway-repetition & subset sensitivity check (Item 1)
    raw_vm_path = bench_dir / "backups" / "matched_vlm_raw_temp0_2026-12-08.json"
    sens_item1: dict[str, Any] = {}
    loop_pages_excluded = {
        "N02_i260_p04": {"kyiv1917-N02-19171028-i260-p04"},
        "both_N02_loop_pages": {"kyiv1917-N02-19171028-i260-p04", "kyiv1917-N02-19170423-i103-p01"},
    }
    for sub_name, excl in [
        ("clean_all_49", set()),
        ("clean_48_excl_N02_i260_p04", loop_pages_excluded["N02_i260_p04"]),
        ("clean_47_excl_both_N02_loops", loop_pages_excluded["both_N02_loop_pages"]),
    ]:
        sub_rows = [r for r in box_rows_250 if r["page_id"] not in excl]
        sub_rc = sum(r["ref_chars"] for r in sub_rows)
        sub_n02 = [r for r in sub_rows if r["title_id"] == "N02"]
        sub_n02_rc = sum(r["ref_chars"] for r in sub_n02)
        sens_item1[sub_name] = {
            "pages": 49 - len(excl),
            "boxes": len(sub_rows),
            "vlm_37_cer": round(sum(r["vlm_37_ce"] for r in sub_rows) / max(1, sub_rc), 4),
            "vlm_25_cer": round(sum(r["vlm_25_ce"] for r in sub_rows) / max(1, sub_rc), 4),
            "vlm_matched_cer": round(sum(r["vlm_matched_ce"] for r in sub_rows) / max(1, sub_rc), 4),
            "stage1_cer": round(sum(r["stage1_ce"] for r in sub_rows) / max(1, sub_rc), 4),
            "n02_vlm_25_cer": round(sum(r["vlm_25_ce"] for r in sub_n02) / max(1, sub_n02_rc), 4),
            "n02_stage1_cer": round(sum(r["stage1_ce"] for r in sub_n02) / max(1, sub_n02_rc), 4),
        }
    if raw_vm_path.is_file():
        raw_vm = json.loads(raw_vm_path.read_text(encoding="utf-8"))
        raw_v25_ce = raw_vm_ce = raw_v25_n02_ce = 0
        for m in manifest:
            pid, tid = m["page_id"], m["title_id"]
            r_v25 = prep_diplomatic(raw_vm[f"wp_model_v1:gemini-2.5-flash:{pid}"]["text"])
            r_vm = (
                prep_diplomatic(v37_cache[f"wp_v1:{pid}"]["text"])
                if tid == "N06"
                else (
                    prep_diplomatic(raw_vm[f"wp_model_v1:gemini-3.8-flash:{pid}"]["text"])
                    if tid == "N01"
                    else r_v25
                )
            )
            for reg in pages_ed_regs[pid]:
                ref = prep_diplomatic(reg["text"])
                d25 = sum(best_span(ch, r_v25)[0] for ch in chunks_for_text(ref, 250))
                dm = sum(best_span(ch, r_vm)[0] for ch in chunks_for_text(ref, 250))
                raw_v25_ce += d25
                raw_vm_ce += dm
                if tid == "N02":
                    raw_v25_n02_ce += d25
        tot_n02_rc = sum(r["ref_chars"] for r in box_rows_250 if r["title_id"] == "N02")
        sens_item1["raw_greedy_temp0_all_49"] = {
            "pages": 49,
            "boxes": len(box_rows_250),
            "vlm_25_cer": round(raw_v25_ce / max(1, tot_gt_chars), 4),
            "vlm_matched_cer": round(raw_vm_ce / max(1, tot_gt_chars), 4),
            "n02_vlm_25_cer": round(raw_v25_n02_ce / max(1, tot_n02_rc), 4),
        }
    (eval_dir / "matched_vlm_runaway_sensitivity.json").write_text(
        json.dumps(sens_item1, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    md.extend([
        "",
        "### 1b. Matched VLM Token-Limit & Runaway-Repetition Sensitivity (250-Char Micro CER)",
        "",
        "Two pages (`N02-i260-p04` `MAX_TOKENS` loop and `N02-i103-p01` 34x repetition loop) hit greedy decoding loops under `temperature=0.0` in the initial `gemini-2.5-flash` baseline and were resampled on `gemini-2.5-flash` at `temperature=0.25`. The 56 retained 2.5/3.8 outputs log `max_output_tokens=16384`. The log lists 47 outputs at 0.0, two at 0.25 and seven at provider default. The 3.7 cache records only model and text. Below is the sensitivity check comparing the raw greedy run, clean resampled run, and identical page subsets excluding those pages:",
        "",
        "| Evaluation Subset / Variant | Pages | Whole-Page `3.7` | Whole-Page `2.5` (Overall / `N02`) | Whole-Page Matched | Stage-1 Slices (Overall / `N02`) |",
        "|---|---:|---:|---|---:|---|",
    ])
    if "raw_greedy_temp0_all_49" in sens_item1:
        rg = sens_item1["raw_greedy_temp0_all_49"]
        s49 = sens_item1["clean_all_49"]
        md.append(
            f"| Raw greedy `temp=0.0` (before runaway resample) | 49 | {pc(s49['vlm_37_cer'])} | "
            f"{pc(rg['vlm_25_cer'])} / {pc(rg['n02_vlm_25_cer'])} | {pc(rg['vlm_matched_cer'])} | "
            f"{pc(s49['stage1_cer'])} / {pc(s49['n02_stage1_cer'])} |"
        )
    for k, lbl in [
        ("clean_all_49", "Clean resampled main set (`max_output_tokens=16384`)"),
        ("clean_48_excl_N02_i260_p04", "Excluding `N02-i260-p04` (matched subset)"),
        ("clean_47_excl_both_N02_loops", "Excluding both `N02-i260-p04` & `N02-i103-p01` (matched subset)"),
    ]:
        s = sens_item1[k]
        md.append(
            f"| {lbl} | {s['pages']} | {pc(s['vlm_37_cer'])} | "
            f"{pc(s['vlm_25_cer'])} / {pc(s['n02_vlm_25_cer'])} | {pc(s['vlm_matched_cer'])} | "
            f"{pc(s['stage1_cer'])} / {pc(s['n02_stage1_cer'])} |"
        )

    md.extend([
        "",
        "## 2. Piece-Size Sensitivity Sweep & Per-Box CER Quantiles (`763` Boxes)",
        "",
        "| System | 125ch Micro CER | 250ch Micro CER | 500ch Micro CER | 1,000ch Micro CER | Full-Box Span CER | Median Box CER (250ch) | IQR (`P25`–`P75`) | `<=5%` / `<=10%` Boxes |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    qmap = {q["system"]: q for q in quant_rows}
    for r in sens_rows:
        q = qmap[r["system"]]
        md.append(
            f"| {r['description']} | {pc(r['c125_cer_micro'])} | {pc(r['c250_cer_micro'])} | {pc(r['c500_cer_micro'])} | "
            f"{pc(r['c1000_cer_micro'])} | {pc(r['full_box_cer_micro'])} | {pc(q['median'])} | "
            f"{pc(q['p25'])}–{pc(q['p75'])} | {pc(q['pct_le_5pct_cer'])} / {pc(q['pct_le_10pct_cer'])} |"
        )

    md.extend([
        "",
        "## 3. Ground-Truth Provenance Split (`text_unchanged` vs `text_edited`, 250-Char Micro CER)",
        "",
        "Canonical definition: `text_unchanged` (`564` boxes whose `frozen_preparation(text)` matches `.tier2_diplomatic_crop_cache.json`) vs `text_edited` (`199` boxes).",
        "",
        "| Provenance / Stratum | Boxes | Chars | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for r in prov_rows:
        md.append(
            f"| `{r['provenance_group']}` | {r['boxes']} | {int(r['chars']):,} | "
            f"{pc(r['tess_box_cer'])} | {pc(r['tess_page_cer'])} | {pc(r['vlm_37_cer'])} | "
            f"{pc(r['vlm_25_cer'])} | {pc(r['vlm_matched_cer'])} | {pc(r['stage1_cer'])} |"
        )

    md.extend([
        "",
        "## 4. Per-Title Breakdown (250-Char Chunked Best-Span Micro CER)",
        "",
        "| Title | Lang | Stage-1 Model | Corpus Word Share | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices | Stage-1 Found | Stage-1 Extra Text |",
        "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for r in by_title_rows:
        md.append(
            f"| {r['title_id']} | {r['lang']} | `{r['stage1_model']}` | {pc(r['corpus_word_share'])} | "
            f"{pc(r['tess_box_cer'])} | {pc(r['tess_page_cer'])} | {pc(r['vlm_37_cer'])} | "
            f"{pc(r['vlm_25_cer'])} | {pc(r['vlm_matched_cer'])} | {pc(r['stage1_cer'])} | "
            f"{pc(r['stage1_boxes_found'])} | {pc(r['stage1_extra_text'])} |"
        )

    md.extend([
        "",
        "## 5. Per-Genre Breakdown (250-Char Chunked Best-Span Micro CER)",
        "",
        "| Genre | Boxes | Chars | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for r in by_genre_rows:
        md.append(
            f"| `{r['item_type']}` | {r['boxes']} | {int(r['gt_chars']):,} | "
            f"{pc(r['tess_box_cer'])} | {pc(r['tess_page_cer'])} | {pc(r['vlm_37_cer'])} | "
            f"{pc(r['vlm_25_cer'])} | {pc(r['vlm_matched_cer'])} | {pc(r['stage1_cer'])} |"
        )

    md.extend([
        "",
        "## 6. Strict Page-Concatenated Reading-Order & BoW Sensitivity (Not a Pure Character-Recognition Metric)",
        "",
        "Sequential edit distance on concatenated full-page text penalizes reading-order differences and slice-seam overlaps as full deletions/insertions.",
        "",
        "| System | Strict Page CER (Micro / Macro) | Strict Page WER (Micro) | Page BoW Recall (Micro / Macro) | Page BoW F1 (Micro / Macro) |",
        "|---|---|---|---|---|",
    ])
    for r in strict_summary_rows:
        md.append(
            f"| {r['description']} | {pc(r['strict_page_cer_micro'])} / {pc(r['strict_page_cer_macro'])} | "
            f"{pc(r['strict_page_wer_micro'])} | {pc(r['page_bow_recall_micro'])} / {pc(r['page_bow_recall_macro'])} | "
            f"{pc(r['page_bow_f1_micro'])} / {pc(r['page_bow_f1_macro'])} |"
        )

    md.extend([
        "",
        "BoW uses diplomatic tokens. Local scores are retrieval diagnostics. Uncovered characters include unmatched material and cannot be equated with duplicates. Nominal title matching does not control other pipeline differences.",
        "",
        "## 7. Stage-1 Missed-Box Full-Issue Audit, Link-Cleanup Check & Stage-4 Deduplication Audit",
        "",
        f"- **Stage-1 Missed Boxes (`{len(missed_stage1_rows)}` / `763` with CER `> 50%`, `stage1_missed_boxes_audit.tsv`):** "
        f"`{miss_counts.get('found_on_other_page_of_issue', 0)}` found elsewhere in the same `<issue>_prereform.xml` (`CER <= 35%`), "
        f"`{miss_counts.get('masthead_or_service_header', 0)}` `masthead`/`service` headers, and "
        f"`{miss_counts.get('not_located_in_stage1', 0)}` `not_located_in_stage1` (unexplained omissions or severe garbling in Stage-1 slices).",
    ])
    if link_comp:
        md.append(
            f"- **Historical v1 Tier-1 link cleanup (`clean_tier2_item_links.py`, `link_cleanup_changes.tsv`):** "
            f"`{link_comp['changes_total']}` editorial links updated (`{link_comp['relinked']}` relinked, `{link_comp['unlinked']}` unlinked; `0` GT text or coordinate mutations). "
            f"Because `load_prereform_page_text` drops slices solely via `advertisement`-box `item_id` links and all cleaned links were editorial, Stage-1 metrics were invariant by construction (delta = `0.000000`)."
        )
    md.append(
        f"- **Stage-4 Deduplication Snippet Audit (`dedup_log.tsv`: `{dedup_stats['total_rows']:,}` removed blocks, `{dedup_stats['total_chars']:,}` chars; separate from Stage-1 diplomatic OCR):** "
        f"`{dedup_stats['verified_in_orig']}/50` sampled removals (`{dedup_stats['sample_same_page']}` same-page candidates + `{dedup_stats['sample_cross_page']}` cross-page candidates) verified present in `original_language/` by preview search. This checks snippet presence only. It cannot establish which copy survived or whether removal was justified."
    )

    report_path = eval_dir / "tier2d_evaluation_report.md"
    report_path.write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"EVALUATION COMPLETE -> {report_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    args = parser.parse_args()
    run_evaluation(args.bench.resolve(), args.processed.resolve())


if __name__ == "__main__":
    main()
