#!/usr/bin/env python3
"""Box-level diplomatic (pre-reform) re-scoring of the Tier-2 benchmark.

All four systems are scored identically against each verified editorial GT box:

  tess_box   Tesseract on the oracle (human) box          -> direct box CER/WER
  tess_page  Tesseract full page (--psm 1)                -> best-matching local span in page text
  vlm_page   Naive whole-page gemini-3.7-flash            -> best-matching local span in page text
  stage1     Stage-1 pre-reform slices (processed/prereform) -> best-matching local span in page text

Each GT box is split into ~CHUNK_CHARS-character chunks at word boundaries and every chunk is
matched to its own best local span (order-independent at chunk granularity, similar in spirit to
Flexible Character Accuracy). This removes reading-order and slice-interleaving effects, so CER/WER
measure recognition and omission only. Two complementary page-level measures are added so that the
span matching cannot hide errors:

  box_found_rate     share of GT boxes whose best span has CER <= 0.5 (layout recall)
  extra_text_rate    share of system page characters NOT covered by any matched GT span
                     (duplicated seam text, ads/mastheads not in GT, hallucination)

GT boxes are also split by provenance: `prefill_unchanged` (GT text identical to the
gemini-3.7-flash crop-OCR pre-fill) vs `human_edited` (everything else), so possible
pre-fill bias toward Gemini systems can be reported.

Reads only cached system outputs; makes no Tesseract or API calls.
Output: <bench>/evaluation_diplomatic/
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

from rapidfuzz import fuzz as rffuzz
from rapidfuzz.distance import Levenshtein as Lev

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

EXCLUDED_TYPES = ("advertisement", "illustration")
SYSTEMS = [
    ("tess_box", "Tesseract 5, oracle boxes (--psm 6, 2x)"),
    ("tess_page", "Tesseract 5, full page (--psm 1, ad-masked)"),
    ("vlm_page", "Naive whole-page VLM (gemini-3.7-flash)"),
    ("stage1", "Pipeline Stage-1 pre-reform slices"),
]
FOUND_CER = 0.5
CHUNK_CHARS = 250


def chunks(ref: str) -> list[str]:
    out, cur = [], []
    n = 0
    for w in ref.split(" "):
        cur.append(w)
        n += len(w) + 1
        if n >= CHUNK_CHARS:
            out.append(" ".join(cur))
            cur, n = [], 0
    if cur:
        tail = " ".join(cur)
        if out and len(tail) < CHUNK_CHARS // 3:
            out[-1] = out[-1] + " " + tail
        else:
            out.append(tail)
    return out


# --- import the exact preprocessing used by evaluate_tier2_benchmark.py, without its API deps ---
def _load_prep():
    import re
    src = (SCRIPT_DIR / "evaluate_tier2_benchmark.py").read_text(encoding="utf-8")
    ns: dict = {"re": re, "tier2_io": tier2_io}
    for name in ("prep_diplomatic", "load_prereform_page_text"):
        start = src.index(f"def {name}(")
        end = src.index("\ndef ", start + 1)
        code = src[start:end]
        exec(compile("from __future__ import annotations\nfrom pathlib import Path\nimport xml.etree.ElementTree as ET\n" + code, name, "exec"), ns)
    return ns["prep_diplomatic"], ns["load_prereform_page_text"]


prep_dip, load_prereform_page_text = _load_prep()


def best_span(ref: str, page: str) -> tuple[int, int, int]:
    """Return (edit_distance, span_start, span_end) of the best local match of ref in page.

    Same probe-and-cluster strategy as evaluate_tier2_benchmark.best_local_span_cer, but it
    returns the span so it can also be scored at word level and counted for extra_text_rate.
    """
    if not ref:
        return 0, 0, 0
    if not page:
        return len(ref), 0, 0
    if len(ref) >= len(page):
        return Lev.distance(ref, page), 0, len(page)
    if len(ref) <= 220:
        aln = rffuzz.partial_ratio_alignment(ref, page)
        if aln is None:
            return len(ref), 0, 0
        s, e = aln.dest_start, max(aln.dest_start, aln.dest_end)
        return Lev.distance(ref, page[s:e]), s, e
    plen = 80
    n = min(14, max(3, len(ref) // 600 + 3))
    hits = []
    for k in range(n):
        off = 0 if k == 0 else (len(ref) - plen if k == n - 1 else int(k * (len(ref) - plen) / (n - 1)))
        aln = rffuzz.partial_ratio_alignment(ref[off : off + plen], page)
        if aln is not None and aln.score >= 60.0:
            hits.append((off, aln.dest_start, aln.dest_end, float(aln.score)))
    if not hits:
        return len(ref), 0, 0
    max_span = int(len(ref) * 1.4) + 160
    best_cl, best_sc = [], -1.0
    for h in hits:
        w0 = max(0, h[1] - h[0] - 80)
        w1 = min(len(page), w0 + max_span)
        cl = [x for x in hits if w0 <= x[1] and x[2] <= w1]
        sc = sum(x[3] for x in cl)
        if sc > best_sc:
            best_sc, best_cl = sc, cl
    cands = []
    if best_cl:
        s = max(0, min(x[1] - x[0] for x in best_cl))
        e = min(len(page), max(x[2] + (len(ref) - (x[0] + plen)) for x in best_cl))
        if s < e and e - s <= max_span:
            cands.append((s, e))
        s = max(0, min(x[1] for x in best_cl))
        e = min(len(page), max(x[2] for x in best_cl))
        if s < e and e - s <= max_span:
            cands.append((s, e))
    top = max(hits, key=lambda x: x[3])
    s = max(0, top[1] - top[0])
    e = min(len(page), s + len(ref))
    if s < e:
        cands.append((s, e))
    best = (len(ref), 0, 0)
    for s, e in set(cands):
        d = Lev.distance(ref, page[s:e])
        if d < best[0]:
            best = (d, s, e)
    return best


def main() -> None:
    ap = argparse.ArgumentParser()
    default_bench = SCRIPT_DIR.parent if (SCRIPT_DIR.parent / "sample_manifest.tsv").is_file() else SCRIPT_DIR.parents[1] / "Scans and Transcription/processed/tier2_benchmark"
    ap.add_argument("--bench", type=Path, default=default_bench)
    ap.add_argument("--processed", type=Path, default=None)
    args = ap.parse_args()
    bench = args.bench.resolve()
    processed = (args.processed or bench.parent).resolve()
    out = bench / "evaluation_diplomatic"
    out.mkdir(exist_ok=True)

    manifest = list(csv.DictReader((bench / "sample_manifest.tsv").open(encoding="utf-8"), delimiter="\t"))
    tess = json.loads((bench / ".eval_tesseract_cache.json").read_text(encoding="utf-8"))
    vlm = json.loads((bench / ".eval_wholepage_vlm_cache.json").read_text(encoding="utf-8"))
    prefill = json.loads((bench / ".tier2_diplomatic_crop_cache.json").read_text(encoding="utf-8"))
    prefill_texts = {prep_dip(tier2_io.strip_markdown_syntax(v.get("text", ""))) for v in prefill.values() if isinstance(v, dict)}

    box_rows = []
    page_rows = []
    for m in manifest:
        pid, tid, iid, pn = m["page_id"], m["title_id"], m["issue_id"], int(m["page_number"])
        lang_flag = "ukr+orus" if tid in ("N03", "N04", "N05") else "orus"
        _, regs = tier2_io.read_page_xml(bench / "page_xml" / f"{pid}.page.xml")
        ed = [r for r in regs if r["item_type"] not in EXCLUDED_TYPES and (r.get("text") or "").strip()]
        ad_iids = {t.strip() for r in regs if r["item_type"] == "advertisement" and r.get("item_id")
                   for t in r["item_id"].split(",") if t.strip()}

        pages = {
            "tess_page": prep_dip(tess.get(f"tess_page_v1:{pid}:{lang_flag}", "")),
            "vlm_page": prep_dip(tier2_io.strip_markdown_syntax(vlm.get(f"wp_v1:{pid}", {}).get("text", ""))),
            "stage1": prep_dip(load_prereform_page_text(processed, tid, iid, pn, ad_iids)),
        }
        covered = {k: bytearray(len(v)) for k, v in pages.items()}

        for r in ed:
            ref = prep_dip(r["text"])
            prov = "prefill_unchanged" if ref in prefill_texts else "human_edited"
            row = {"page_id": pid, "title_id": tid, "region_id": r["region_id"], "item_type": r["item_type"],
                   "provenance": prov, "ref_chars": len(ref), "ref_words": len(ref.split())}
            hyp_box = prep_dip(tier2_io.strip_markdown_syntax(
                tess.get(f"tess_box_v1:{r['region_id']}:{r['x']},{r['y']},{r['w']},{r['h']}:{lang_flag}", "")))
            row["tess_box_ce"] = Lev.distance(ref, hyp_box)
            row["tess_box_we"] = Lev.distance(ref.split(), hyp_box.split())
            for k, page in pages.items():
                ce = we = 0
                for ch in chunks(ref):
                    d, s, e = best_span(ch, page)
                    ce += d
                    we += Lev.distance(ch.split(), page[s:e].split()) if e > s else len(ch.split())
                    covered[k][s:e] = bytes([1]) * (e - s)
                row[f"{k}_ce"] = ce
                row[f"{k}_we"] = we
            box_rows.append(row)

        prow = {"page_id": pid, "title_id": tid}
        for k, page in pages.items():
            prow[f"{k}_chars"] = len(page)
            prow[f"{k}_uncovered_chars"] = len(page) - covered[k].count(1)
        page_rows.append(prow)

    keys = [k for k, _ in SYSTEMS]

    def agg(rows):
        res = {}
        rc = sum(r["ref_chars"] for r in rows)
        rw = sum(r["ref_words"] for r in rows)
        for k in keys:
            res[f"{k}_cer"] = sum(r[f"{k}_ce"] for r in rows) / max(1, rc)
            res[f"{k}_wer"] = sum(r[f"{k}_we"] for r in rows) / max(1, rw)
            res[f"{k}_found"] = sum(1 for r in rows if r[f"{k}_ce"] <= FOUND_CER * r["ref_chars"]) / max(1, len(rows))
        res["boxes"], res["chars"], res["words"] = len(rows), rc, rw
        return res

    titles = sorted({r["title_id"] for r in box_rows})
    overall = agg(box_rows)
    by_title = {t: agg([r for r in box_rows if r["title_id"] == t]) for t in titles}
    macro = {f"{k}_{m}": sum(by_title[t][f"{k}_{m}"] for t in titles) / len(titles) for k in keys for m in ("cer", "wer", "found")}
    by_prov = {p: agg([r for r in box_rows if r["provenance"] == p]) for p in ("prefill_unchanged", "human_edited")}
    genres = sorted({r["item_type"] for r in box_rows})
    by_genre = {g: agg([r for r in box_rows if r["item_type"] == g]) for g in genres}
    extra = {}
    for k in ("tess_page", "vlm_page", "stage1"):
        tot = sum(p[f"{k}_chars"] for p in page_rows)
        extra[k] = sum(p[f"{k}_uncovered_chars"] for p in page_rows) / max(1, tot)

    # --- TSV outputs ---
    def write_tsv(name, rows):
        if not rows:
            return
        with (out / name).open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter="\t")
            w.writeheader()
            w.writerows(rows)

    write_tsv("box_level_scores.tsv", box_rows)
    write_tsv("page_extra_text.tsv", page_rows)
    fmt = lambda x: f"{x:.4f}"
    write_tsv("by_title.tsv", [{"title_id": t, "boxes": by_title[t]["boxes"], **{f"{k}_{m}": fmt(by_title[t][f"{k}_{m}"]) for k in keys for m in ("cer", "wer", "found")}} for t in titles])
    write_tsv("by_genre.tsv", [{"item_type": g, "boxes": by_genre[g]["boxes"], **{f"{k}_{m}": fmt(by_genre[g][f"{k}_{m}"]) for k in keys for m in ("cer", "wer")}} for g in genres])
    write_tsv("by_provenance.tsv", [{"provenance": p, "boxes": by_prov[p]["boxes"], "chars": by_prov[p]["chars"], **{f"{k}_{m}": fmt(by_prov[p][f"{k}_{m}"]) for k in keys for m in ("cer", "wer")}} for p in by_prov])

    # --- Markdown report ---
    pc = lambda x: f"{x:.2%}"
    L = []
    L.append("# Tier-2 Diplomatic (Pre-Reform) Evaluation — Box-Level, Order-Independent\n")
    L.append(f"Ground truth: `{len(manifest)}` verified pages, `{overall['boxes']}` editorial boxes, "
             f"`{overall['words']:,}` words, `{overall['chars']:,}` chars (after `prep_diplomatic`; ads/illustrations excluded).\n")
    L.append(f"Every system is scored per GT box. Oracle-box Tesseract is compared to its own box output; page-level systems "
             f"are compared chunk by chunk (~{CHUNK_CHARS} chars) to best-matching local spans of their page text, so reading order and "
             "slice interleaving do not affect CER/WER. "
             f"`Found` = share of GT boxes with box CER ≤ {FOUND_CER:.0%}. `Extra text` = share of system page characters not "
             "covered by any matched GT span (duplicates, ads/mastheads, hallucination).\n")
    L.append("## 1. Systems\n")
    L.append("| System | CER micro | CER macro (7 titles) | WER micro | WER macro | Boxes found | Extra text |")
    L.append("|---|---:|---:|---:|---:|---:|---:|")
    for k, desc in SYSTEMS:
        L.append(f"| {desc} | {pc(overall[f'{k}_cer'])} | {pc(macro[f'{k}_cer'])} | {pc(overall[f'{k}_wer'])} | "
                 f"{pc(macro[f'{k}_wer'])} | {pc(overall[f'{k}_found'])} | {pc(extra[k]) if k in extra else '—'} |")
    L.append("\n## 2. By title (CER micro)\n")
    L.append("| Title | Boxes | " + " | ".join(d for _, d in SYSTEMS) + " |")
    L.append("|---|---:|" + "---:|" * len(SYSTEMS))
    for t in titles:
        L.append(f"| {t} | {by_title[t]['boxes']} | " + " | ".join(pc(by_title[t][f'{k}_cer']) for k in keys) + " |")
    L.append("\n## 3. By genre (CER micro)\n")
    L.append("| Genre | Boxes | " + " | ".join(d for _, d in SYSTEMS) + " |")
    L.append("|---|---:|" + "---:|" * len(SYSTEMS))
    for g in genres:
        L.append(f"| `{g}` | {by_genre[g]['boxes']} | " + " | ".join(pc(by_genre[g][f'{k}_cer']) for k in keys) + " |")
    L.append("\n## 4. Ground-truth provenance (pre-fill bias check, CER micro)\n")
    L.append("`prefill_unchanged` = GT text identical to the gemini-3.7-flash crop-OCR pre-fill; `human_edited` = all other boxes.\n")
    L.append("| GT provenance | Boxes | Chars | " + " | ".join(d for _, d in SYSTEMS) + " |")
    L.append("|---|---:|---:|" + "---:|" * len(SYSTEMS))
    for p, a in by_prov.items():
        L.append(f"| `{p}` | {a['boxes']} | {a['chars']:,} | " + " | ".join(pc(a[f'{k}_cer']) for k in keys) + " |")
    (out / "diplomatic_boxlevel_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    print("\n".join(L))
    print(f"\nWrote outputs to {out}")


if __name__ == "__main__":
    main()
