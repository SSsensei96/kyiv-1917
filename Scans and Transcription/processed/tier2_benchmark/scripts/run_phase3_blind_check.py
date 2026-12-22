#!/usr/bin/env python3
"""
run_phase3_blind_check.py
=========================
Phase 3 Blind Re-Transcription & Diff Adjudication Tool (curator or hand-off second annotator)
for the 49-Page Tier-2 Benchmark.

Protocol:
  1. Deterministically samples 35 whole editorial boxes (5 per title across
     N01-N07, SEED=1917) from the canonical `text_unchanged` pool (564 boxes
     identical to `.tier2_diplomatic_crop_cache.json`), excluding `masthead` and
     keeping 15-95 words (238 eligible whole boxes; no synthetic partial-box crops).
  2. Stage A (Locked Blind Pass): Displays only the scan crop (plus toggleable
     full-page context) with an empty textarea and NO pre-fill text exposed.
     Saves continuously to `blind_raw_transcriptions.tsv`. Locking Stage A writes
     an immutable SHA-256-logged `blind_raw_locked.tsv` before Stage B opens.
  3. Stage B (3-Way Diff Adjudication): Shows word/span differences between
     Blind Pass and Pre-Fill GT right under the crop. User classifies each
     diff hunk (`prefill_error`, `blind_typo`, `ambiguous_print`, or `custom`)
     to produce exact adjudicated residual pre-fill error vs blind typing error.
  4. Cluster-Bootstrap Scorer (`--score` or UI button): Computes 10,000-resample
     per-box cluster bootstrap 95% CIs for raw blind-vs-prefill CER/WER and
     adjudicated residual pre-fill error rates (retain or replace uncertain readings),
     disclosing annotator (non-)independence from phase3_action_log.jsonl.
     Second-annotator hand-off: export_phase3_package.py --export / --import.

Usage:
    python run_phase3_blind_check.py --init-only
    python run_phase3_blind_check.py --port 8770 --open
    python run_phase3_blind_check.py --score
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import io
import json
import os
import random
import re
import sys
import threading
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw
from rapidfuzz.distance import Levenshtein as RFLevenshtein

SCRIPT_DIR = Path(__file__).resolve().parent
DEFAULT_BENCH_DIR = next(
    (c for c in (SCRIPT_DIR.parent, SCRIPT_DIR.parents[1] / "Scans and Transcription/processed/tier2_benchmark")
     if (c / "sample_manifest.tsv").is_file()),
    SCRIPT_DIR.parent,
)
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

SEED = 1917
PER_TITLE_SAMPLE = 5
MIN_WORDS = 15
MAX_WORDS = 95
BOOTSTRAP_N = 10_000


def annotator_disclosure(phase3_dir: Path) -> str:
    """Disclosure line driven by the latest `blind_imported` event (export_phase3_package.py --import)."""
    log_path = phase3_dir / "phase3_action_log.jsonl"
    ev = None
    if log_path.is_file():
        for ln in log_path.read_text(encoding="utf-8").splitlines():
            try:
                rec = json.loads(ln)
            except ValueError:
                continue
            if rec.get("event") == "blind_imported":
                ev = rec
    if ev is None:
        return ("- **Non-Independence Disclosure:** Blind re-transcription and diff adjudication were performed by the original "
                "curator after a multi-day interval rather than an independent second annotator; this therefore measures delayed "
                "intra-annotator / pre-fill residual error rather than independent inter-annotator agreement.")
    adj = ev.get("adjudicator", "curator")
    adj_txt = "the original curator" if adj == "curator" else f"`{adj}`"
    return (f"- **Annotator Independence:** Blind transcription (Stage A) was done by an independent second annotator "
            f"(`{ev.get('blind_annotator')}`) who had scan crops and page context, with no ground-truth or pre-fill text "
            f"(offline hand-off package; returned file SHA-256 `{ev.get('source_sha256', '')[:16]}…`, imported "
            f"`{ev.get('timestamp_utc')}`). Diff adjudication against the scan (Stage B) is handled by {adj_txt}, who has "
            "access to the pre-fill ground truth.")


def prep_diplomatic(text: str) -> str:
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


def append_action_log(phase3_dir: Path, event: str, payload: dict[str, Any]) -> None:
    log_path = phase3_dir / "phase3_action_log.jsonl"
    rec = {
        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "event": event,
        **payload,
    }
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_tsv(path):
    with path.open(encoding="utf-8",newline="") as stream:
        return list(csv.DictReader(stream,delimiter="\t"))


def init_sample(bench_dir: Path) -> list[dict[str, Any]]:
    phase3_dir = bench_dir / "phase3_blind_check"
    phase3_dir.mkdir(parents=True, exist_ok=True)
    if (phase3_dir/"blind_raw_locked.tsv").exists() and not (phase3_dir/"phase3_sample_35_metadata.tsv").exists():
        raise ValueError("Restore the sample manifest before opening the locked session.")
    meta_tsv = phase3_dir / "phase3_sample_35_metadata.tsv"

    prefill_cache = json.loads((bench_dir / ".tier2_diplomatic_crop_cache.json").read_text(encoding="utf-8"))
    prefill_texts = {
        prep_diplomatic(v.get("text", ""))
        for v in prefill_cache.values()
        if isinstance(v, dict) and v.get("text")
    }

    manifest = read_tsv(bench_dir / "sample_manifest.tsv")
    pools_by_title: dict[str, list[dict[str, Any]]] = {}
    ref_map: dict[str, str] = {}
    geometry = {}

    for m in manifest:
        pid, tid = m["page_id"], m["title_id"]
        lang = "uk" if tid in ("N03", "N04", "N05") else "ru"
        _, regs = tier2_io.read_page_xml(bench_dir / "page_xml" / f"{pid}.page.xml")
        for r in regs:
            if r["item_type"] in ("advertisement", "illustration", "masthead"):
                continue
            ref = prep_diplomatic(r.get("text") or "")
            if not ref or ref not in prefill_texts:
                continue
            rw = len(ref.split())
            geometry[r["region_id"]] = tuple(int(r[k]) for k in "xywh")
            ref_map[r["region_id"]] = (r.get("text") or "").strip()
            if MIN_WORDS <= rw <= MAX_WORDS:
                pools_by_title.setdefault(tid, []).append(
                    {
                        "page_id": pid,
                        "region_id": r["region_id"],
                        "title_id": tid,
                        "lang": lang,
                        "item_type": r["item_type"],
                        "x": int(r["x"]),
                        "y": int(r["y"]),
                        "w": int(r["w"]),
                        "h": int(r["h"]),
                        "ref_words": rw,
                        "ref_chars": len(ref),
                    }
                )

    if meta_tsv.is_file():
        rows = read_tsv(meta_tsv)
        for r in rows:
            for k in ("sample_idx", "x", "y", "w", "h", "ref_words", "ref_chars"):
                r[k] = int(r[k])
            if geometry.get(r["region_id"]) != tuple(r[k] for k in "xywh"):
                raise ValueError("Region geometry changed. Check the frozen PAGE XML.")
            r["_gt_text"] = ref_map[r["region_id"]]
        return rows

    rng = random.Random(SEED)
    selected: list[dict[str, Any]] = []
    for tid in sorted(pools_by_title):
        pool = list(pools_by_title[tid])
        if len(pool) < PER_TITLE_SAMPLE:
            raise SystemExit(f"Insufficient eligible boxes in {tid}: {len(pool)} < {PER_TITLE_SAMPLE}")
        rng.shuffle(pool)
        selected.extend(pool[:PER_TITLE_SAMPLE])
    rng.shuffle(selected)

    rows_out: list[dict[str, Any]] = []
    for idx, r in enumerate(selected, start=1):
        row = {"sample_idx": idx, **r}
        rows_out.append(row)

    fields = [
        "sample_idx",
        "page_id",
        "region_id",
        "title_id",
        "lang",
        "item_type",
        "x",
        "y",
        "w",
        "h",
        "ref_words",
        "ref_chars",
    ]
    with meta_tsv.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, delimiter="\t")
        w.writeheader()
        for r in rows_out:
            w.writerow({k: r[k] for k in fields})

    append_action_log(
        phase3_dir,
        "sample_initialized",
        {
            "seed": SEED,
            "sample_size": len(rows_out),
            "eligible_pool_counts": {t: len(pools_by_title[t]) for t in sorted(pools_by_title)},
        },
    )
    for r in rows_out:
        r["_gt_text"] = ref_map[r["region_id"]]
    return rows_out


def compute_word_hunks(blind_text: str, gt_text: str) -> list[dict[str, Any]]:
    bw = prep_diplomatic(blind_text).split()
    gw = prep_diplomatic(gt_text).split()
    ops = RFLevenshtein.opcodes(bw, gw)
    hunks: list[dict[str, Any]] = []
    hidx = 0
    for tag, i1, i2, j1, j2 in ops:
        if tag == "equal":
            hunks.append(
                {
                    "id": f"eq_{hidx}",
                    "kind": "equal",
                    "blind_words": bw[i1:i2],
                    "gt_words": gw[j1:j2],
                }
            )
        else:
            hidx += 1
            hunks.append(
                {
                    "id": f"diff_{hidx}",
                    "kind": "diff",
                    "op": tag,
                    "blind_words": bw[i1:i2],
                    "gt_words": gw[j1:j2],
                }
            )
    return hunks


def compute_eligible_pool_stats(bench_dir: Path, scoring: bool = False) -> dict[str, dict[str, int]]:
    """Return per-title counts, chars, and words across all 15-95w non-masthead text_unchanged boxes."""
    prefill_cache = json.loads((bench_dir / ".tier2_diplomatic_crop_cache.json").read_text(encoding="utf-8"))
    prefill_texts = {
        prep_diplomatic(v.get("text", ""))
        for v in prefill_cache.values()
        if isinstance(v, dict) and v.get("text")
    }
    manifest = read_tsv(bench_dir / "sample_manifest.tsv")
    stats: dict[str, dict[str, int]] = {}
    for m in manifest:
        pid, tid = m["page_id"], m["title_id"]
        _, regs = tier2_io.read_page_xml(bench_dir / "page_xml" / f"{pid}.page.xml")
        for r in regs:
            if r["item_type"] in ("advertisement", "illustration", "masthead"):
                continue
            ref = prep_diplomatic(r.get("text") or "")
            if not ref or ref not in prefill_texts:
                continue
            rw = len(ref.split())
            if MIN_WORDS <= rw <= MAX_WORDS:
                st = stats.setdefault(tid, {"boxes": 0, "chars": 0, "words": 0})
                if scoring:
                    ref = prep_diplomatic(flatten_tables(r["text"]))
                    rw = len(ref.split())
                st["boxes"] += 1
                st["chars"] += len(ref)
                st["words"] += rw
    return stats


def stratified_weighted_bootstrap_ci(
    by_title_pairs: dict[str, list[tuple[float, float]]],
    title_weights: dict[str, float],
    n_boot: int = BOOTSTRAP_N,
    seed: int = SEED,
) -> tuple[float, float, float]:
    """Return (weighted_point_rate, ci_low_95, ci_high_95) via within-title box cluster bootstrap."""
    tids = sorted(by_title_pairs)
    wsum = sum(title_weights.get(t, 0.0) for t in tids)
    if wsum <= 0:
        return 0.0, 0.0, 0.0
    pt = sum(
        title_weights[t]
        * (sum(n for n, _ in by_title_pairs[t]) / max(1e-9, sum(d for _, d in by_title_pairs[t])))
        for t in tids
    ) / wsum
    rng = random.Random(seed)
    reps: list[float] = []
    for _ in range(n_boot):
        acc = 0.0
        for t in tids:
            pts = by_title_pairs[t]
            k = len(pts)
            sn = sd = 0.0
            for _ in range(k):
                n, d = pts[rng.randrange(k)]
                sn += n
                sd += d
            acc += title_weights[t] * (sn / max(1e-9, sd))
        reps.append(acc / wsum)
    reps.sort()
    return pt, reps[int(0.025 * (n_boot - 1))], reps[int(0.975 * (n_boot - 1))]


def cluster_bootstrap_ci(
    per_box_num_den: list[tuple[float, float]], n_boot: int = BOOTSTRAP_N, seed: int = SEED
) -> tuple[float, float, float]:
    """Return (point_rate, ci_low_95, ci_high_95) resampling boxes with replacement."""
    tot_n = sum(n for n, _ in per_box_num_den)
    tot_d = sum(d for _, d in per_box_num_den)
    pt = tot_n / max(1e-9, tot_d)
    if len(per_box_num_den) <= 1 or tot_d <= 0:
        return pt, pt, pt
    rng = random.Random(seed)
    k = len(per_box_num_den)
    reps: list[float] = []
    for _ in range(n_boot):
        sn = 0.0
        sd = 0.0
        for _ in range(k):
            n, d = per_box_num_den[rng.randrange(k)]
            sn += n
            sd += d
        reps.append(sn / max(1e-9, sd))
    reps.sort()
    lo = reps[int(0.025 * (n_boot - 1))]
    hi = reps[int(0.975 * (n_boot - 1))]
    return pt, lo, hi


from scoring_v2 import flatten_tables, score_text

VALID_VERDICTS = {"blind_typo", "prefill_error", "custom", "ambiguous_print"}


def validate_choices(hunks, choices):
    keys = {h["id"] for h in hunks if h["kind"] == "diff"}
    if not isinstance(choices, dict) or not set(choices) <= keys:
        raise ValueError("Unrecognized difference ID. Check alignment version.")
    for v in choices.values():
        if not isinstance(v, dict) or v.get("verdict") not in VALID_VERDICTS:
            raise ValueError("Unknown decision")
        if v["verdict"] == "custom" and not prep_diplomatic(v.get("custom_text", "")):
            raise ValueError("Custom decisions require a reading")
    return [h["id"] for h in hunks if h["kind"] == "diff" and h["id"] not in choices]


def rebuild(hunks, choices, ambiguous_blind=False):
    """Resolve entire text before measuring. Undecided fragments use GT for UI preview only."""
    words = []
    for h in hunks:
        value = choices.get(h["id"], {})
        v = value.get("verdict")
        if v == "custom":
            words.extend(prep_diplomatic(value["custom_text"]).split())
        elif v == "prefill_error" or (ambiguous_blind and v == "ambiguous_print"):
            words.extend(h["blind_words"])
        else:
            words.extend(h["gt_words"])
    return " ".join(words)


def frozen_inputs(bench_dir, rows):
    """Never silently attach numbered decisions to different words."""
    directory = bench_dir / "phase3_blind_check"
    lock = directory / "blind_raw_locked.tsv"
    if not lock.is_file():
        raise ValueError("Lock the blind return before scoring.")
    digest = hashlib.sha256(lock.read_bytes()).hexdigest()
    events = [json.loads(s) for s in (directory / "phase3_action_log.jsonl").read_text(encoding="utf8").splitlines() if s.strip()]
    locks = [x["sha256"] for x in events if x.get("event") == "blind_pass_locked"]
    if not locks or locks[-1] != digest:
        raise ValueError("Lock checksum mismatch. Check the original return.")
    with lock.open(encoding="utf8", newline="") as fp:
        entries = list(csv.DictReader(fp, delimiter="\t"))
    bm = {r["region_id"]:r["blind_text"] for r in entries}
    if len(entries) != len(bm) or len(bm) != len(rows) or set(bm) != {r["region_id"] for r in rows}:
        raise ValueError("Blind sample IDs differ or repeat")
    mark = hashlib.sha256()
    for r in rows:
        rid = r["region_id"]
        gt, bl = prep_diplomatic(r["_gt_text"]), prep_diplomatic(bm[rid])
        if not gt or not bl:
            raise ValueError("Empty input " + rid)
        hunks = compute_word_hunks(bl, gt)
        mark.update(json.dumps([rid,gt,bl,hunks],ensure_ascii=False,sort_keys=True,separators=(",",":")).encode())
    guard = directory / "alignment_v2.json"
    if digest == "5f96fc294c374be95494f90917c6814f64d440e9b7d60471a55e193e6746232b" and not guard.is_file():
        raise ValueError("Missing alignment_v2.json for this locked sample.")
    if guard.exists():
        check = json.loads(guard.read_text(encoding="utf8"))
        mhash = hashlib.sha256((directory / "phase3_sample_35_metadata.tsv").read_bytes()).hexdigest()
        if (check["locked_sha256"],check["alignment_sha256"],check["sample_sha256"]) != (digest,mark.hexdigest(),mhash):
            raise ValueError("Frozen text, sample or word alignment changed. Restore the scoring environment before using decisions.")
    return bm


def score_phase3(bench_dir: Path, write: bool = True) -> dict[str, Any]:
    phase3_dir = bench_dir / "phase3_blind_check"
    if not (phase3_dir / "phase3_sample_35_metadata.tsv").is_file():
        raise ValueError("Missing sample manifest")
    rows = init_sample(bench_dir)
    blind = frozen_inputs(bench_dir, rows)
    path = phase3_dir / "phase3_adjudications.json"
    saved = path.read_bytes() if path.exists() else b"{}"
    decisions = json.loads(saved)
    if not set(decisions) <= set(blind):
        raise ValueError("Unknown box in adjudication file")
    pools = compute_eligible_pool_stats(bench_dir, scoring=True)
    weights = {k:{tid:st[k] for tid,st in pools.items()} for k in ("chars","words","boxes")}
    distances = {}
    results = []
    remaining = done = diffs = exact = 0
    counts = {tag:0 for tag in sorted(VALID_VERDICTS)}
    for row in rows:
        rid, tid = row["region_id"], row["title_id"]
        B,G = prep_diplomatic(blind[rid]),prep_diplomatic(row["_gt_text"])
        hunks = compute_word_hunks(B,G)
        choices = decisions.get(rid,{})
        todo = validate_choices(hunks,choices)
        for v in choices.values():
            counts[v["verdict"]] += 1
        n = len(todo)+len(choices)
        remaining += len(todo)
        diffs += n
        exact += int(n==0)
        done += int(not todo)
        table = flatten_tables(row["_gt_text"]) != row["_gt_text"] or flatten_tables(blind[rid]) != blind[rid]
        g,bl = score_text(G,table),score_text(B,table)
        if not g:
            raise ValueError("No scoreable reference "+rid)
        result = {k:row[k] for k in ("sample_idx","page_id","region_id","title_id","item_type")}
        result.update(ref_chars=len(g),ref_words=len(g.split()),table_markup_removed=table,
                      raw_diff_hunks=n,adjudicated=not todo,open_ids=",".join(todo))
        comparisons = {"raw_blind_vs_gt":(g,bl)}
        if not todo:
            retain = score_text(rebuild(hunks,choices),table)
            alternate = score_text(rebuild(hunks,choices,True),table)
            comparisons.update(strict_prefill_residual=(g,retain),blind_scenario_prefill_residual=(g,alternate),
                               blind_slip=(bl,alternate))
        for unit, suffix in (("chars","ce"),("words","we")):
            for name in ("raw_blind_vs_gt","strict_prefill_residual","blind_scenario_prefill_residual","blind_slip"):
                result[name+"_"+suffix] = ""
                if name not in comparisons:
                    continue
                left,right = comparisons[name]
                if unit=="words":
                    left,right = left.split(),right.split()
                edits = RFLevenshtein.distance(left,right)
                result[name+"_"+suffix] = edits
                distances.setdefault((name,unit),{}).setdefault(tid,[]).append((edits,result["ref_"+unit]))
        results.append(result)
    summary = dict(version=2,locked=True,sample_size=len(rows),adjudicated_boxes=done,
                   exact_match_boxes=exact,total_hunks=diffs,remaining_hunks=remaining,verdicts=counts,
                   eligible_pool_boxes=sum(weights["boxes"].values()),eligible_pool_chars=sum(weights["chars"].values()),
                   eligible_pool_words=sum(weights["words"].values()),decision_sha256=hashlib.sha256(saved).hexdigest())
    lines = ["# Phase 3 | Whole-box audit v2", "",
             f"Complete boxes including exact matches: {done}/{len(rows)}. Exact matches: {exact}. Open differences: {remaining}/{diffs}.",
             "", "Residual estimates withheld until all decisions are complete." if remaining else
             "All differences have decisions. Review reconstructed readings against the images before publication.", "",
             annotator_disclosure(phase3_dir),"",
             "The original word alignment and eligibility frame are frozen. Table delimiters and Markdown alignment cells are excluded at scoring time. Each reading is assembled before measuring whole-box distance. All denominators use the cleaned original reference.", "",
             f"Eligible non-masthead boxes of 15-95 original tokens: {summary['eligible_pool_boxes']}. Scoring lengths: {summary['eligible_pool_chars']:,} characters and {summary['eligible_pool_words']:,} tokens.",
             "Within-title ratios use eligible character shares for CER and token shares for WER. Box-share CER is a sensitivity check. Pooled rates use sample totals. These estimates apply only to this frame.",
             "Intervals are approximate 95% percentiles from 10,000 within-title box resamples, seed 1917. Five boxes per title and multiple boxes per page limit precision. Raw disagreement includes both readers' errors and layout differences.",
             "", "| Measure | Weighted estimate | Interval | Pooled |", "|---|---:|---:|---:|"]
    names = {"raw_blind_vs_gt":"Raw disagreement","strict_prefill_residual":"Reference changes, retain uncertain reference",
             "blind_scenario_prefill_residual":"Reference changes, take uncertain blind reading",
             "blind_slip":"Blind changes, take uncertain blind reading"}
    for (key,unit),groups in distances.items():
        if remaining and key!="raw_blind_vs_gt":
            continue
        if set(groups)!=set(pools) or any(len(v)!=PER_TITLE_SAMPLE for v in groups.values()):
            raise ValueError("Incomplete title strata")
        rate = "cer" if unit=="chars" else "wer"
        estimates = stratified_weighted_bootstrap_ci(groups,weights[unit])
        summary["weighted_"+key+"_"+rate]=estimates
        pairs = [pair for group in groups.values() for pair in group]
        pooled = sum(n for n,d in pairs)/sum(d for n,d in pairs)
        summary["pooled_"+key+"_"+rate]=pooled
        point,lo,hi=estimates
        lines.append(f"| {names[key]} {rate.upper()} | {point:.3%} | {lo:.3%} to {hi:.3%} | {pooled:.3%} |")
        if key=="strict_prefill_residual" and rate=="cer":
            box = stratified_weighted_bootstrap_ci(groups,weights["boxes"])
            summary["weighted_box_strict_prefill_residual_cer"]=box
            lines.append(f"| Box-share sensitivity CER | {box[0]:.3%} | {box[1]:.3%} to {box[2]:.3%} | - |")
    lines += ["","The two ambiguous-reading scenarios are sensitivity checks, not mathematical bounds. Custom readings can change both transcripts. Shared mistakes can go undetected.",
              "", "Open sample numbers: " + (", ".join(str(r["sample_idx"]) for r in results if r["open_ids"]) or "none"),
              "", "Decision file SHA-256: "+summary["decision_sha256"]]
    buf=io.StringIO(newline="")
    writer=csv.DictWriter(buf,fieldnames=list(results[0]),delimiter="\t")
    writer.writeheader()
    writer.writerows(results)
    if (path.read_bytes() if path.exists() else b"{}") != saved:
        raise ValueError("Decisions changed during scoring. Run again.")
    if not write:
        print("\n".join(lines))
        for r in results:
            if r["open_ids"]:
                print("Sample",r["sample_idx"],"open",r["open_ids"])
        return summary
    for name,body in (("phase3_box_results.tsv",buf.getvalue()),("phase3_summary_v2.json",json.dumps(summary,indent=2)),
                      ("phase3_blind_check_report.md","\n".join(lines)+"\n")):
        target=phase3_dir/name
        tmp=target.with_suffix(target.suffix+".tmp")
        tmp.write_bytes(body.encode("utf8"))
        tmp.replace(target)
    return summary


HTML_UI = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Kyiv 1917 — Phase 3 Blind Pre-Fill Spot-Check</title>
<style>
  :root { --bg:#0f172a; --panel:#1e293b; --panel2:#162033; --border:#334155; --text:#e2e8f0; --muted:#94a3b8; --accent:#3b82f6; --ok:#22c55e; --warn:#f59e0b; --danger:#ef4444; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; background:var(--bg); color:var(--text); height:100vh; display:flex; flex-direction:column; overflow:hidden; }
  header { display:flex; align-items:center; gap:8px; padding:8px 12px; background:var(--panel); border-bottom:1px solid var(--border); flex-wrap:wrap; }
  header h1 { font-size:14px; margin:0 6px 0 0; font-weight:600; color:#f8fafc; }
  select, input, textarea, button { font-family:inherit; font-size:13px; border-radius:5px; border:1px solid var(--border); background:#0f172a; color:var(--text); padding:5px 9px; }
  button { cursor:pointer; background:#263449; }
  button:hover { background:#334155; }
  button.primary { background:var(--accent); border-color:var(--accent); color:#fff; font-weight:600; }
  button.ok { background:#15803d; border-color:#16a34a; color:#fff; font-weight:600; }
  button.warn { background:#92400e; border-color:#d97706; color:#fef3c7; font-weight:600; }
  button.danger { background:#7f1d1d; border-color:#b91c1c; color:#fee2e2; }
  button:disabled { opacity:0.4; cursor:not-allowed; }
  .pill { font-size:12px; padding:3px 9px; border-radius:999px; background:#0f172a; border:1px solid var(--border); color:var(--muted); }
  .pill.ok { border-color:var(--ok); color:#86efac; }
  .pill.stage { border-color:#a855f7; color:#e9d5ff; }
  #toast { margin-left:auto; font-size:12px; color:#86efac; font-weight:500; }
  main { flex:1; display:grid; grid-template-columns:minmax(0,1.15fr) minmax(460px,0.85fr); min-height:0; }
  #imgPane { background:#0b1120; overflow:auto; padding:16px; display:flex; flex-direction:column; align-items:flex-start; }
  #imgPane img { box-shadow:0 8px 28px rgba(0,0,0,0.65); border:1px solid var(--border); transform-origin:top left; }
  #sidePane { background:var(--panel2); border-left:1px solid var(--border); display:flex; flex-direction:column; overflow-y:auto; padding:12px; gap:10px; }
  .char-bar { display:flex; flex-wrap:wrap; gap:4px; }
  .char-btn { font-size:13px; padding:3px 7px; font-family:"Times New Roman",Georgia,serif; }
  textarea#blindTxt { width:100%; height:260px; line-height:1.5; font-size:14px; padding:10px; resize:vertical; }
  .hunk { background:#0f172a; border:1px solid var(--border); border-radius:6px; padding:10px; margin-bottom:8px; }
  .hunk.resolved { border-color:#16a34a; }
  .diff-line { font-size:13px; line-height:1.45; margin:4px 0; }
  .tag-bl { background:#1e3a8a; color:#bfdbfe; padding:2px 6px; border-radius:4px; }
  .tag-gt { background:#713f12; color:#fde68a; padding:2px 6px; border-radius:4px; }
  .report-box { background:#0b1120; border:1px solid var(--border); border-radius:6px; padding:10px; white-space:pre-wrap; font-size:12px; line-height:1.45; }
</style>
</head>
<body>
<header>
  <h1>Phase 3 Blind Spot-Check (35 Whole Boxes)</h1>
  <button id="prevBtn">&larr;</button>
  <select id="sampleSelect" style="max-width:320px;"></select>
  <button id="nextBtn">&rarr;</button>
  <span id="progPill" class="pill">0 / 35</span>
  <span id="stagePill" class="pill stage">STAGE A: BLIND PASS</span>
  <button id="ctxBtn">Toggle Full Page</button>
  <button id="zoomOutBtn">-</button>
  <button id="zoomResetBtn">100%</button>
  <button id="zoomInBtn">+</button>
  <button id="lockBtn" class="warn" style="display:none;">Lock Blind Pass &rarr; Adjudicate</button>
  <button id="scoreBtn" class="ok" style="display:none;">Compute Bootstrap Report</button>
  <span id="toast"></span>
</header>
<main>
  <div id="imgPane"><img id="cropImg" alt="Scan Crop"></div>
  <div id="sidePane">
    <div id="metaLine" class="pill" style="align-self:flex-start;">Loading...</div>
    <div id="stageABox">
      <div style="font-size:12px;color:var(--muted);margin-bottom:4px;">Type diplomatic text strictly as printed in the highlighted yellow box (no pre-fill visible):</div>
      <div class="char-bar" id="charBar"></div>
      <textarea id="blindTxt" placeholder="Type exact diplomatic text from image..."></textarea>
      <div style="display:flex;gap:8px;margin-top:8px;">
        <button id="saveNextBtn" class="primary">Save &amp; Next (Ctrl+S)</button>
      </div>
    </div>
    <div id="stageBBox" style="display:none;">
      <div id="reviewNote" style="color:#fbd38d;margin:6px 0"></div>
      <details><summary>Preview full reading (pending and uncertain spans use the reference)</summary>
      <p id="joinedReading" style="white-space:pre-wrap;line-height:1.5"></p></details>
      <div id="diffSummary" class="pill" style="margin-bottom:8px;"></div>
      <div id="hunkList"></div>
    </div>
    <div id="reportWrap" style="display:none;">
      <div style="font-size:12px;color:#86efac;margin-bottom:4px;">Bootstrap Audit Report:</div>
      <div id="reportOut" class="report-box"></div>
    </div>
  </div>
</main>
<script>
const SPECIAL_CHARS = ['ѣ','Ѣ','і','І','ъ','Ъ','ѳ','Ѳ','ѵ','Ѵ','ї','Ї','є','Є','ґ','Ґ','’','«','»','—','[нрзб]'];
let state = { samples: [], blind: {}, locked: false, adj: {}, idx: 0, zoom: 1.0, fullPage: false };

function toast(msg) {
  const el = document.getElementById('toast');
  el.textContent = msg;
  setTimeout(() => { if (el.textContent === msg) el.textContent = ''; }, 3000);
}

const cb = document.getElementById('charBar');
SPECIAL_CHARS.forEach(ch => {
  const b = document.createElement('button');
  b.className = 'char-btn';
  b.textContent = ch;
  b.onclick = () => {
    const ta = document.getElementById('blindTxt');
    const s = ta.selectionStart, e = ta.selectionEnd;
    ta.value = ta.value.slice(0, s) + ch + ta.value.slice(e);
    ta.selectionStart = ta.selectionEnd = s + ch.length;
    ta.focus();
  };
  cb.appendChild(b);
});

async function loadState() {
  const res = await fetch('/api/status');
  state = Object.assign(state, await res.json());
  if (state.locked) state.idx = Math.max(0, state.samples.findIndex(x => !x.adjudicated));
  renderSelect();
  renderCurrent();
}

function renderSelect() {
  const sel = document.getElementById('sampleSelect');
  sel.innerHTML = '';
  let typed = 0, adjDone = 0;
  state.samples.forEach((s, i) => {
    const hasBl = (state.blind[s.region_id] || '').trim().length > 0;
    if (hasBl) typed++;
    const mark = state.locked ? (s.adjudicated ? '✓' : '!') : (hasBl ? '✓' : '·');
    if (s.adjudicated) adjDone++;
    const opt = document.createElement('option');
    opt.value = i;
    opt.textContent = `${mark} #${s.sample_idx} [${s.title_id} ${s.item_type}, ${s.ref_words}w] ${s.region_id}`;
    sel.appendChild(opt);
  });
  sel.value = state.idx;
  document.getElementById('progPill').textContent = state.locked ? `${adjDone} / ${state.samples.length} adjudicated` : `${typed} / ${state.samples.length} blind typed`;
  document.getElementById('stagePill').textContent = state.locked ? 'STAGE B: DIFF ADJUDICATION (BLIND LOCKED)' : 'STAGE A: BLIND PASS';
  document.getElementById('lockBtn').style.display = (!state.locked && typed === state.samples.length) ? 'inline-block' : 'none';
  document.getElementById('scoreBtn').style.display = state.locked ? 'inline-block' : 'none';
}

function renderCurrent() {
  const s = state.samples[state.idx];
  if (!s) return;
  document.getElementById('sampleSelect').value = state.idx;
  document.getElementById('metaLine').textContent = `#${s.sample_idx} | ${s.title_id} (${s.lang}) | ${s.item_type} | box=${s.ref_words} words | ${s.page_id}`;
  const img = document.getElementById('cropImg');
  img.src = `/api/image?region_id=${encodeURIComponent(s.region_id)}&full=${state.fullPage ? 1 : 0}`;
  img.style.transform = `scale(${state.zoom})`;

  if (!state.locked) {
    document.getElementById('stageABox').style.display = 'block';
    document.getElementById('stageBBox').style.display = 'none';
    document.getElementById('blindTxt').value = state.blind[s.region_id] || '';
  } else {
    document.getElementById('stageABox').style.display = 'none';
    document.getElementById('stageBBox').style.display = 'block';
    document.getElementById('hunkList').replaceChildren();
    document.getElementById('joinedReading').textContent = '';
    document.getElementById('reviewNote').textContent = ({
      6:'Check adjacent split words and dash spacing in the full reading.',
      12:'Review adjacent word splits together. Check the joined sentence.',
      27:'The score ignores standalone Markdown pipes and alignment tokens. Check the printed cells in row order.',
      28:'The rectangle was extended below the earlier crop. Check all lines down to the bottom border.'
    })[s.sample_idx] || '';
    loadHunks(s.region_id);
  }
}

async function saveBlind(advance) {
  if (state.locked) return;
  const s = state.samples[state.idx];
  const txt = document.getElementById('blindTxt').value;
  await fetch('/api/save_blind', {
    method: 'POST', headers: {'Content-Type':'application/json'},
    body: JSON.stringify({ region_id: s.region_id, blind_text: txt })
  });
  state.blind[s.region_id] = txt;
  toast('Saved blind pass');
  if (advance && state.idx + 1 < state.samples.length) state.idx++;
  renderSelect();
  renderCurrent();
}

async function loadHunks(rid) {
  const res = await fetch(`/api/hunks?region_id=${encodeURIComponent(rid)}`);
  const data = await res.json();
  if (state.samples[state.idx].region_id !== rid) return;
  document.getElementById('joinedReading').textContent = data.preview;
  const sumEl = document.getElementById('diffSummary');
  const hl = document.getElementById('hunkList');
  hl.innerHTML = '';
  const diffs = data.hunks.filter(h => h.kind === 'diff');
  if (diffs.length === 0) {
    sumEl.textContent = 'Exact match (0 word/char differences between Blind Pass and Pre-Fill GT)';
    sumEl.className = 'pill ok';
    return;
  }
  sumEl.textContent = `${diffs.length} difference hunk(s) — Raw CER before table cleanup: ${(100*data.raw_cer).toFixed(2)}%`;
  sumEl.className = 'pill';
  diffs.forEach(h => {
    const cur = (state.adj[rid] && state.adj[rid][h.id]) || {};
    const div = document.createElement('div');
    div.className = 'hunk' + (cur.verdict ? ' resolved' : '');
    const bl = h.blind_words.join(' ') || '[omitted]';
    const gt = h.gt_words.join(' ') || '[omitted]';
    div.innerHTML = `
      <div class="diff-line"><b>Blind:</b> <span class="tag-bl">${escapeHtml(bl)}</span></div>
      <div class="diff-line"><b>Pre-Fill GT:</b> <span class="tag-gt">${escapeHtml(gt)}</span></div>
      <div style="display:flex;gap:6px;flex-wrap:wrap;margin-top:6px;">
        <button data-v="prefill_error">Blind Right (Pre-Fill Error)</button>
        <button data-v="blind_typo">Pre-Fill Right (Blind Error)</button>
        <button data-v="ambiguous_print">Uncertain Print</button>
        <button data-v="custom">Edit True Text</button>
      </div>
      <div style="font-size:11px;color:#86efac;margin-top:4px;">${cur.verdict ? 'Verdict: ' + cur.verdict + (cur.custom_text ? ' -> ' + escapeHtml(cur.custom_text) : '') : 'Pending adjudication'}</div>
    `;
    div.querySelectorAll('button').forEach(btn => {
      btn.onclick = async () => {
        const v = btn.dataset.v;
        let custom = '';
        if (v === 'custom') {
          custom = prompt('Enter exact diplomatic true words for this span:', bl) || '';
          if (!custom) return;
        }
        const response = await fetch('/api/adjudicate', {
          method: 'POST', headers: {'Content-Type':'application/json'},
          body: JSON.stringify({ region_id: rid, hunk_id: h.id, verdict: v, custom_text: custom })
        });
        if (!response.ok) { toast('Decision not saved. Check the selected text.'); return; }
        document.getElementById('reportWrap').style.display = 'none';
        state.adj[rid] = state.adj[rid] || {};
        state.adj[rid][h.id] = { verdict: v, custom_text: custom };
        const allRes = diffs.every(d => state.adj[rid] && state.adj[rid][d.id] && state.adj[rid][d.id].verdict);
        state.samples.find(sample => sample.region_id === rid).adjudicated = allRes;
        renderSelect();
        if (state.samples[state.idx].region_id === rid) loadHunks(rid);
      };
    });
    hl.appendChild(div);
  });
}

function escapeHtml(s) {
  return s.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;');
}

document.getElementById('prevBtn').onclick = () => { if (state.idx > 0) { state.idx--; renderCurrent(); } };
document.getElementById('nextBtn').onclick = () => { if (state.idx + 1 < state.samples.length) { state.idx++; renderCurrent(); } };
document.getElementById('sampleSelect').onchange = e => { state.idx = parseInt(e.target.value, 10); renderCurrent(); };
document.getElementById('saveNextBtn').onclick = () => saveBlind(true);
document.getElementById('ctxBtn').onclick = () => { state.fullPage = !state.fullPage; renderCurrent(); };
document.getElementById('zoomInBtn').onclick = () => { state.zoom = Math.min(3.0, state.zoom * 1.2); renderCurrent(); };
document.getElementById('zoomOutBtn').onclick = () => { state.zoom = Math.max(0.3, state.zoom / 1.2); renderCurrent(); };
document.getElementById('zoomResetBtn').onclick = () => { state.zoom = 1.0; renderCurrent(); };
document.getElementById('lockBtn').onclick = async () => {
  if (!confirm('Lock all 35 blind transcriptions permanently and open Stage B Diff Adjudication?')) return;
  const r = await fetch('/api/lock_blind', { method: 'POST' });
  if (r.ok) { toast('Blind pass locked!'); await loadState(); }
};
document.getElementById('scoreBtn').onclick = async () => {
  const r = await fetch('/api/score', { method: 'POST' });
  const data = await r.json();
  document.getElementById('reportWrap').style.display = 'block';
  document.getElementById('reportOut').textContent = data.report_md;
};
document.addEventListener('keydown', e => {
  if (e.ctrlKey && e.key.toLowerCase() === 's') { e.preventDefault(); saveBlind(true); }
});
loadState();
</script>
</body>
</html>
"""


def make_handler(bench_dir: Path) -> Any:
    phase3_dir = bench_dir / "phase3_blind_check"
    lock = threading.Lock()
    samples = init_sample(bench_dir)
    if (phase3_dir/"blind_raw_locked.tsv").exists():
        frozen_inputs(bench_dir, samples)
    sample_by_rid = {s["region_id"]: s for s in samples}
    raw_tsv = phase3_dir / "blind_raw_transcriptions.tsv"
    locked_tsv = phase3_dir / "blind_raw_locked.tsv"
    adj_json = phase3_dir / "phase3_adjudications.json"

    def _load_blind() -> dict[str, str]:
        p = locked_tsv if locked_tsv.is_file() else raw_tsv
        if not p.is_file():
            return {}
        return {r["region_id"]: r["blind_text"] for r in read_tsv(p)}

    def _save_blind(bmap: dict[str, str]) -> None:
        tmp = raw_tsv.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["sample_idx", "region_id", "title_id", "blind_text"], delimiter="\t")
            w.writeheader()
            for s in samples:
                w.writerow(
                    {
                        "sample_idx": s["sample_idx"],
                        "region_id": s["region_id"],
                        "title_id": s["title_id"],
                        "blind_text": bmap.get(s["region_id"], ""),
                    }
                )
        tmp.replace(raw_tsv)

    def _load_adj() -> dict[str, Any]:
        return json.loads(adj_json.read_text(encoding="utf-8")) if adj_json.is_file() else {}

    def _is_adjudicated(rid: str, bmap: dict[str, str], amap: dict[str, Any]) -> bool:
        if not locked_tsv.is_file():
            return False
        bt = bmap.get(rid, "")
        gt = sample_by_rid[rid]["_gt_text"]
        diffs = [h for h in compute_word_hunks(bt, gt) if h["kind"] == "diff"]
        if not diffs:
            return True
        radj = amap.get(rid, {})
        return all(d["id"] in radj and radj[d["id"]].get("verdict") for d in diffs)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            pass

        def _send_json(self, obj: Any, status: int = 200) -> None:
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            qs = urllib.parse.parse_qs(parsed.query)
            if parsed.path == "/":
                data = HTML_UI.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if parsed.path == "/api/status":
                with lock:
                    bmap = _load_blind()
                    locked = locked_tsv.is_file()
                    amap = _load_adj() if locked else {}
                    safe_samples = [
                        {
                            "sample_idx": s["sample_idx"],
                            "page_id": s["page_id"],
                            "region_id": s["region_id"],
                            "title_id": s["title_id"],
                            "lang": s["lang"],
                            "item_type": s["item_type"],
                            "ref_words": s["ref_words"],
                            "adjudicated": _is_adjudicated(s["region_id"], bmap, amap),
                        }
                        for s in samples
                    ]
                self._send_json({"samples": safe_samples, "blind": bmap, "locked": locked, "adj": amap})
                return

            if parsed.path == "/api/image":
                rid = (qs.get("region_id") or [""])[0]
                full = (qs.get("full") or ["0"])[0] == "1"
                s = sample_by_rid.get(rid)
                if not s:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                img_path = bench_dir / "images" / f"{s['page_id']}.jpg"
                with Image.open(img_path) as im:
                    im = im.convert("RGB")
                    x, y, w, h = s["x"], s["y"], s["w"], s["h"]
                    if full:
                        draw = ImageDraw.Draw(im)
                        draw.rectangle([x, y, x + w, y + h], outline=(250, 204, 21), width=6)
                        if max(im.size) > 1600:
                            sc = 1600.0 / max(im.size)
                            im = im.resize((int(im.width * sc), int(im.height * sc)), Image.Resampling.LANCZOS)
                        out_im = im
                    else:
                        cx, cy, cw, ch = tier2_io.clamp_box(x - 24, y - 24, w + 48, h + 48, im.width, im.height)
                        out_im = im.crop((cx, cy, cx + cw, cy + ch))
                        draw = ImageDraw.Draw(out_im)
                        draw.rectangle([x - cx, y - cy, x - cx + w, y - cy + h], outline=(250, 204, 21), width=3)
                    buf = io.BytesIO()
                    out_im.save(buf, format="JPEG", quality=92)
                    data = buf.getvalue()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if parsed.path == "/api/hunks":
                if not locked_tsv.is_file():
                    self.send_error(HTTPStatus.FORBIDDEN, "Lock blind pass first")
                    return
                rid = (qs.get("region_id") or [""])[0]
                if rid not in sample_by_rid:
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                bmap = _load_blind()
                bt = prep_diplomatic(bmap.get(rid, ""))
                gt = prep_diplomatic(sample_by_rid[rid]["_gt_text"])
                raw_cer = RFLevenshtein.distance(gt, bt) / max(1, len(gt))
                hunks = compute_word_hunks(bt, gt)
                preview = rebuild(hunks, _load_adj().get(rid, {}))
                self._send_json({"hunks": hunks, "raw_cer": raw_cer, "preview": preview})
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}") if length else {}
            if self.path == "/api/save_blind":
                with lock:
                    if locked_tsv.is_file():
                        self.send_error(HTTPStatus.FORBIDDEN, "Blind pass is locked")
                        return
                    rid = body["region_id"]
                    bmap = _load_blind()
                    bmap[rid] = body.get("blind_text", "")
                    _save_blind(bmap)
                self._send_json({"ok": True})
                return

            if self.path == "/api/lock_blind":
                with lock:
                    if locked_tsv.exists():
                        self.send_error(HTTPStatus.CONFLICT, "Already locked")
                        return
                    bmap = _load_blind()
                    missing = [s["region_id"] for s in samples if not (bmap.get(s["region_id"]) or "").strip()]
                    if missing:
                        self._send_json({"ok": False, "missing": missing}, status=400)
                        return
                    _save_blind(bmap)
                    raw_bytes = raw_tsv.read_bytes()
                    locked_tsv.write_bytes(raw_bytes)
                    sha = hashlib.sha256(raw_bytes).hexdigest()
                    append_action_log(phase3_dir, "blind_pass_locked", {"sha256": sha, "boxes": len(samples)})
                self._send_json({"ok": True, "sha256": sha})
                return

            if self.path == "/api/adjudicate":
                with lock:
                    if not locked_tsv.is_file():
                        self.send_error(HTTPStatus.FORBIDDEN)
                        return
                    amap = _load_adj()
                    rid = body.get("region_id")
                    if rid not in sample_by_rid or not body.get("hunk_id"):
                        self.send_error(HTTPStatus.BAD_REQUEST)
                        return
                    try:
                        validate_choices(compute_word_hunks(_load_blind()[rid], sample_by_rid[rid]["_gt_text"]),
                                         {body["hunk_id"]:body})
                    except (ValueError,TypeError):
                        self.send_error(HTTPStatus.BAD_REQUEST, "Invalid decision")
                        return
                    amap.setdefault(rid, {})[body["hunk_id"]] = {
                        "verdict": body["verdict"],
                        "custom_text": body.get("custom_text", ""),
                        "timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    }
                    tmp = adj_json.with_suffix(".tmp")
                    tmp.write_text(json.dumps(amap, ensure_ascii=False, indent=1), encoding="utf-8")
                    tmp.replace(adj_json)
                self._send_json({"ok": True})
                return

            if self.path == "/api/score":
                with lock:
                    try:
                        score_phase3(bench_dir)
                    except ValueError as exc:
                        self._send_json({"ok":False,"report_md":str(exc)},status=400)
                        return
                    rpt = (phase3_dir / "phase3_blind_check_report.md").read_text(encoding="utf-8")
                self._send_json({"ok": True, "report_md": rpt})
                return

            self.send_error(HTTPStatus.NOT_FOUND)

    return Handler


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--init-only", action="store_true")
    parser.add_argument("--score", action="store_true")
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    bench = args.bench.resolve()

    if args.init_only:
        rows = init_sample(bench)
        print(f"Initialized {len(rows)} blind spot-check whole boxes -> {bench / 'phase3_blind_check'}")
        return
    if args.score:
        s = score_phase3(bench)
        print(json.dumps(s, indent=2, ensure_ascii=False))
        return

    handler = make_handler(bench)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    url = f"http://127.0.0.1:{args.port}"
    print(f"Phase 3 Blind Spot-Check UI running at {url}")
    if args.open:
        webbrowser.open(url)
    srv.serve_forever()


if __name__ == "__main__":
    main()
