#!/usr/bin/env python3
"""
repair_corpus_issues.py
=======================
Non-destructive Stage A + Stage B repair pipeline for the 1917 Kyiv Press Corpus
(1917-03-01 to 1917-11-01 Julian, plus N05_1917-XX-XX_Issue005.md).

Never modifies `original_language/` or `original_scans/`.
Writes repaired Markdown files to `processed/repaired_sources/<N0x>/<filename>`
plus full audit logs in `processed/diagnostics/repair_log.tsv` and `dedup_log.tsv`.

Stage A (LLM reconciliation via Gemini):
  - Targets ONLY pages containing `[ERROR: Failed to clean ...]` (51 pages across
    15 issues: N01 Issue116/118, N03 Issue084-095/143).
  - Resumable via SHA-256 JSON cache at `processed/repaired_sources/.repair_cache.json`.
  - Reads GEMINI_API_KEY strictly from the environment.

Stage B (deterministic, zero-LLM cleanup across all 832 in-range issues):
  - Strips stray slice/column artifact headers (e.g. `## Left Column (Ads)`).
  - Normalizes residual pre-reform Cyrillic glyphs (`ѣ->е`, `ѳ->ф`, `ѵ->и`,
    silent word-final `ъ` dropped; medial `ъ` and Ukrainian `і` preserved).
  - Deduplicates verbatim repeated paragraphs (>=200 chars) and repeated
    multi-block runs (>=2 blocks totaling >=250 chars) within each issue,
    logging every removal to `dedup_log.tsv`.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

DEFAULT_INPUT_DIR = Path(
    r"./data\original_language"
)
DEFAULT_OUTPUT_DIR = Path(
    r"./data\processed"
)

PRIMARY_MODEL = "gemini-3.7-flash"
FALLBACK_MODEL = "gemini-2.5-flash"
MAX_CONCURRENT_API_CALLS = 6
MAX_OUTPUT_TOKENS = 32768
MAX_RETRIES = 4

FILENAME_RE = re.compile(
    r"^(N\d{2})_(\d{4}-\d{2}-\d{2}|1917-XX-XX)_Issue(\d+)(.*)\.md$"
)
PAGE_SPLIT_RE = re.compile(
    r"(^#{1,4}\s*Page\s+\d+[^\n]*\n)", re.MULTILINE | re.IGNORECASE
)
PAGE_NUM_RE = re.compile(r"^#{1,4}\s*Page\s+(\d+)", re.IGNORECASE)
ERROR_LINE_RE = re.compile(r"^\[ERROR:[^\n]*\]\s*\n?", re.MULTILINE | re.IGNORECASE)
HEAD_RE = re.compile(r"^#{1,6}\s+")

SLICE_ARTIFACT_LINE_RE = re.compile(
    r"^[ \t]*#{0,6}[ \t]*\**[ \t]*\[?[ \t]*(?:"
    r"-{2,3}[ \t]*Part[ \t]*\d+[ \t]*/[ \t]*\d+[ \t]*-{2,3}"
    r"|(?:Столбец|Столбецъ|Колонка|Column)[ \t]*№?[ \t]*\d+"
    r"|Header(?:[ \t]*\([^)]*\))?"
    r"|(?:(?:Top|Bottom|Middle)[ \t]+)?(?:Left|Right|Middle-Left|Middle-Right|Upper|Lower)[ \t]+(?:column|corner)(?:[ \t]*\([^)]*\))?"
    r")[ \t]*\]?[ \t]*\**[ \t]*:?[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)

# Pre-reform glyph normalization (preserves medial ъ and Ukrainian і/І)
GLYPH_MAP = str.maketrans({
    "ѣ": "е",
    "Ѣ": "Е",
    "ѳ": "ф",
    "Ѳ": "Ф",
    "ѵ": "и",
    "Ѵ": "И",
})
WORD_FINAL_YER_RE = re.compile(r"([а-яА-ЯёЁіІїЇєЄґҐ])[ъЪ](?![а-яА-ЯёЁіІїЇєЄґҐ])")

# Prompts adapted directly from Transcription_AI/kievlyanin_clean.py & nova_rada_clean.py
PROMPT_N01 = """You are an expert archivist and editor of 1917 Russian historical press.

Below is the raw OCR transcription of a single newspaper page from the daily newspaper "Кіевлянинъ" (Kyiv, 1917), edited by V. V. Shulgin.
Because the page was scanned and sliced into overlapping sections, there are redundant/stuttering lines at the seams between slices ('### --- Part X/Y ---') and column tags (e.g. '[Колонка 1]', '[Верхній лѣвый блокъ]').

Your task is to STITCH the reading flow into a coherent whole, REMOVE DUPLICATE SLICES, and MODERNIZE the text into clean, standard contemporary Russian.

-----------------------------------------------------------------------------
1. RECONSTRUCTION & DEDUPLICATION:
-----------------------------------------------------------------------------
- PAGE HEADER:
  * On Page 1, place the full Masthead / Newspaper Header (title "КИЕВЛЯНИН", issue number, date, subscription rates) neatly at the top.
  * On other pages, preserve the page number, date line, and issue number.
- DEDUPLICATE OVERLAPS:
  * The raw text comes from overlapping slices ('Part 1/6', 'Part 2/6', etc.). Deduplicate all repeated paragraphs, phrases, and advertisements.
  * Connect sentences that begin at the end of one slice or column and continue in the next.
- STRIP METADATA & ARTIFACTS:
  * Delete all slice markers: '### --- Part 1/6 ---', '### --- Part 2/6 ---', etc.
  * Delete all column labels: '[Колонка 1]', '**[Колонка 2]****', '[Верхній лѣвый уголъ]', etc.
  * Delete any prompt echoing or OCR meta-text like '[текст обрывается]', '[TRUNCATED...]'.
  * Separate distinct articles, notices, and telegram blocks with '---'.

-----------------------------------------------------------------------------
2. ORTHOGRAPHY (FULL 1918 RUSSIAN REFORM):
-----------------------------------------------------------------------------
- Standardize all pre-revolutionary Russian spelling into MODERN RUSSIAN:
  * Replace 'ѣ' with 'е', 'і' with 'и', 'ѳ' with 'ф', 'ѵ' with 'и'.
  * Drop all silent word-final 'ъ'; keep medial 'ъ' before vowels (съезд, объявление).
  * Modernize prefixes (без-/бес-, из-/ис-, раз-/рас-, воз-/вос-) and endings (-аго/-яго -> -ого/-его, -ыя/-ія -> -ые/-ие, ея -> её, онѣ -> они, однѣ -> одни).
  * Preserve names, surnames, places, numbers, and dates faithfully.
  * Do NOT summarize or skip any content (lists, tables, obituaries, ads must all remain intact).

-----------------------------------------------------------------------------
3. FORMATTING:
-----------------------------------------------------------------------------
- Format main article titles with '## '.
- Format subheadings, section titles, and telegram datelines with '### '.
- Format advertisements and obituaries with Markdown blockquotes ('> ') where appropriate.
- Return ONLY the modernized Markdown text. Do NOT wrap the entire output in ```markdown code fences.

Raw text of the page to process:
{page_text}"""

PROMPT_N03 = """You are an expert historian, archivist, and editor of 1917 Ukrainian revolutionary newspapers.

Below is the raw OCR transcription of a single newspaper page from "Нова Рада" (Kyiv, 1917), consisting of 5 columns (some split into part 1 and part 2).

Your task is to STITCH the text into a clean, coherent reading flow and REMOVE ARCHAIC LETTERS while STRICTLY preserving authentic 1917 Ukrainian vocabulary and period grammar.

-----------------------------------------------------------------------------
1. RECONSTRUCTION & READING FLOW:
-----------------------------------------------------------------------------
- PAGE HEADER:
  * On Page 1, place the full Masthead / Page Header at the very top.
  * On subsequent pages, include the issue number and date line at the top, if present.
- MULTI-PART SLICE DEDUPLICATION:
  * Columns with multiple parts (e.g. 'Column 1 (part 1)' and 'Column 1 (part 2)') were sliced with a vertical overlap.
  * At the junction between part 1 and part 2, there are 2 to 5 DUPLICATED lines. DEDUPLICATE them seamlessly so the article reads continuously without repeating words.
- CROSS-COLUMN READING FLOW:
  * Join sentences and paragraphs that start at the bottom of one column and continue at the top of the next column.
  * Remove stray running heads sliced from the top margins of inner columns.
- MULTI-COLUMN HEADERS & BANNERS:
  * Reconstruct banner headlines, wide announcements, and subscription notices that were sliced across multiple columns.
- CLEANUP:
  * Remove all structural tags ('### Header', '### Column 1 (part 1)', '### Column 2', etc.).
  * Remove any '[TRUNCATED]' markers, repeat loops, and scanner noise.
  * Separate distinct articles with a single '---' horizontal rule.
  * Do NOT summarize or omit any articles, lists, or advertisements.

-----------------------------------------------------------------------------
2. ORTHOGRAPHY (REMOVE PRE-REFORM LETTERS ONLY — DO NOT MODERNIZE VOCABULARY):
-----------------------------------------------------------------------------
- IN UKRAINIAN TEXT:
  * Replace 'ѣ' with 'і' (хлѣбъ -> хліб, дѣло -> діло), drop silent word-final 'ъ', replace medial 'ъ' with apostrophe, replace 'ѳ' with 'ф'.
- IN PRE-1918 RUSSIAN QUOTES / ADS:
  * Replace ѣ -> е, і -> и, ѳ -> ф, and drop word-final ъ.
- STRICT PRESERVATION OF 1917 UKRAINIAN PERIOD VOCABULARY & SPELLING:
  * DO NOT modernize vocabulary, grammar, or word endings to 21st-century norms!
  * Keep authentic 1917 period forms ('соціялістичний', 'орґанізація', 'кляса', 'инший', 'людности', 'в Київі', 'ґ', etc.).

-----------------------------------------------------------------------------
3. FORMATTING:
-----------------------------------------------------------------------------
- Use '## ' for main article titles.
- Use '### ' for section headers, subheadings, and official telegram datelines.
- Keep '[нрзб]' for genuinely illegible text.
- Output ONLY the clean Markdown text. Do NOT wrap the entire response in ```markdown code fences.

Raw page transcription to process:
{page_text}"""


# =============================================================================
# STAGE A: GEMINI RE-CLEANING FOR [ERROR:] PAGES
# =============================================================================

class JsonCache:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = asyncio.Lock()
        if path.exists():
            self.data: dict[str, dict[str, Any]] = json.loads(
                path.read_text(encoding="utf-8")
            )
        else:
            self.data = {}

    @staticmethod
    def make_key(model: str, filename: str, page_num: int, raw_body: str) -> str:
        h = hashlib.sha256()
        h.update(model.encode())
        h.update(filename.encode())
        h.update(str(page_num).encode())
        h.update(raw_body.encode("utf-8"))
        return h.hexdigest()

    async def get(self, key: str) -> dict[str, Any] | None:
        async with self._lock:
            return self.data.get(key)

    async def put(self, key: str, value: dict[str, Any]) -> None:
        async with self._lock:
            self.data[key] = value
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8"
            )
            tmp.replace(self.path)


def strip_code_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", t)
        t = re.sub(r"\n?```\s*$", "", t)
    return t.strip()


def validate_recleaned_page(text: str, raw_len: int) -> list[str]:
    issues = []
    if "[ERROR:" in text:
        issues.append("contains_ERROR")
    if "[TRUNCATED" in text:
        issues.append("contains_TRUNCATED")
    if re.search(r"###\s*---\s*Part\s+\d+/\d+", text, re.I):
        issues.append("contains_Part_marker")
    if re.search(r"###\s*Column\s+\d+", text, re.I):
        issues.append("contains_Column_marker")
    if len(text) < 0.30 * raw_len:
        issues.append(f"short_output({len(text)}/{raw_len})")
    return issues


async def reclean_single_page(
    client: genai.Client,
    cache: JsonCache,
    sem: asyncio.Semaphore,
    tid: str,
    filename: str,
    page_num: int,
    raw_body: str,
) -> tuple[str, dict[str, Any]]:
    had_upstream_trunc = "[TRUNCATED" in raw_body
    clean_input = ERROR_LINE_RE.sub("", raw_body).strip()
    prompt_tmpl = PROMPT_N01 if tid == "N01" else PROMPT_N03
    prompt = prompt_tmpl.format(page_text=clean_input)

    # Check cache across primary or fallback model
    for cand_model in (PRIMARY_MODEL, FALLBACK_MODEL):
        ckey = cache.make_key(cand_model, filename, page_num, clean_input)
        cached = await cache.get(ckey)
        if cached is not None:
            return cached["text"], {
                "title_id": tid,
                "source_filename": filename,
                "page_num": page_num,
                "model_used": cached["model_used"],
                "from_cache": True,
                "raw_chars": len(clean_input),
                "out_chars": len(cached["text"]),
                "ratio": round(len(cached["text"]) / max(len(clean_input), 1), 3),
                "had_upstream_trunc": had_upstream_trunc,
                "warnings": cached.get("warnings", ""),
            }

    async with sem:
        last_err: Exception | None = None
        for model_id in (PRIMARY_MODEL, FALLBACK_MODEL):
            use_thinking = True
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    kwargs: dict[str, Any] = {
                        "model": model_id,
                        "contents": prompt,
                        "config": types.GenerateContentConfig(
                            temperature=0.1,
                            max_output_tokens=MAX_OUTPUT_TOKENS,
                            thinking_config=types.ThinkingConfig(thinking_budget=0)
                            if use_thinking
                            else None,
                        ),
                    }
                    resp = await client.aio.models.generate_content(**kwargs)
                    out_text = strip_code_fences(resp.text or "")
                    warnings = validate_recleaned_page(out_text, len(clean_input))
                    if any(w.startswith("short_output") for w in warnings) and attempt < MAX_RETRIES:
                        print(f"  [retry {attempt}] {filename} p{page_num}: {warnings}")
                        await asyncio.sleep(2 * attempt)
                        continue
                    ckey = cache.make_key(model_id, filename, page_num, clean_input)
                    warn_str = ";".join(warnings) if warnings else "none"
                    await cache.put(ckey, {
                        "model_used": model_id,
                        "text": out_text,
                        "warnings": warn_str,
                    })
                    print(
                        f"  [OK] {filename} p{page_num} ({model_id}): "
                        f"{len(clean_input)} -> {len(out_text)} chars "
                        f"(ratio={len(out_text)/max(len(clean_input),1):.2f})"
                    )
                    return out_text, {
                        "title_id": tid,
                        "source_filename": filename,
                        "page_num": page_num,
                        "model_used": model_id,
                        "from_cache": False,
                        "raw_chars": len(clean_input),
                        "out_chars": len(out_text),
                        "ratio": round(len(out_text) / max(len(clean_input), 1), 3),
                        "had_upstream_trunc": had_upstream_trunc,
                        "warnings": warn_str,
                    }
                except Exception as e:
                    last_err = e
                    msg = str(e)
                    if "thinking" in msg.lower() and use_thinking:
                        use_thinking = False
                        continue
                    if "not found" in msg.lower() or "404" in msg or "does not exist" in msg.lower():
                        print(f"  [fallback model] {model_id} unavailable ({e}); trying {FALLBACK_MODEL}")
                        break
                    wait = attempt * 3
                    print(f"  [retry {attempt}/{MAX_RETRIES}] {filename} p{page_num} ({model_id}): {e}")
                    await asyncio.sleep(wait)

        raise RuntimeError(f"Failed to re-clean {filename} page {page_num}: {last_err}")


async def run_stage_a(
    in_range_files: list[tuple[str, Path]],
    cache_path: Path,
) -> tuple[dict[Path, str], list[dict[str, Any]]]:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY environment variable is not set.")

    client = genai.Client(api_key=api_key)
    cache = JsonCache(cache_path)
    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)

    targets: list[tuple[str, Path, list[str]]] = []
    for tid, fp in in_range_files:
        txt = unicodedata.normalize(
            "NFC", fp.read_text(encoding="utf-8-sig", errors="replace").replace("\r\n", "\n")
        )
        if "[ERROR:" in txt:
            parts = PAGE_SPLIT_RE.split(txt)
            targets.append((tid, fp, parts))

    print(f"Stage A: Found {len(targets)} files with [ERROR:] pages.")
    tasks = []
    task_meta = []
    for tid, fp, parts in targets:
        for i in range(1, len(parts), 2):
            hdr = parts[i]
            body = parts[i + 1] if (i + 1) < len(parts) else ""
            if "[ERROR:" in body:
                mp = PAGE_NUM_RE.match(hdr.strip())
                pnum = int(mp.group(1)) if mp else (i // 2 + 1)
                tasks.append(
                    reclean_single_page(client, cache, sem, tid, fp.name, pnum, body)
                )
                task_meta.append((fp, i))

    print(f"Stage A: Processing {len(tasks)} failed-clean pages...")
    results = await asyncio.gather(*tasks)

    # Reassemble files
    file_parts_map = {fp: parts for _, fp, parts in targets}
    repair_logs: list[dict[str, Any]] = []
    for (fp, idx_hdr), (cleaned_body, log_row) in zip(task_meta, results):
        parts = file_parts_map[fp]
        parts[idx_hdr + 1] = "\n" + cleaned_body.strip() + "\n\n"
        repair_logs.append(log_row)

    stage_a_texts: dict[Path, str] = {
        fp: "".join(parts) for fp, parts in file_parts_map.items()
    }
    return stage_a_texts, repair_logs


# =============================================================================
# STAGE B: DETERMINISTIC CLEANUP & AUDIT-LOGGED DEDUPLICATION
# =============================================================================

def norm_block(s: str) -> str:
    return re.sub(r"\s+", " ", s.strip())


def is_heading_block(s: str) -> bool:
    lines = [l.strip() for l in s.strip().splitlines() if l.strip()]
    return bool(lines) and all(HEAD_RE.match(l) for l in lines)


def deduplicate_issue_body(
    body_text: str,
    tid: str,
    filename: str,
) -> tuple[str, list[dict[str, Any]]]:
    """
    Removes verbatim repeated substantial blocks (>=200 chars) and repeated
    multi-block sequences (>=2 blocks totaling >=250 chars) across pages of
    one issue, plus orphan duplicate headings directly preceding them.
    """
    parts = PAGE_SPLIT_RE.split(body_text)
    preamble = parts[0]

    # Parse into (page_hdr, page_num, [raw_blocks])
    pages: list[tuple[str, int, list[str]]] = []
    for i in range(1, len(parts), 2):
        hdr = parts[i]
        pbody = parts[i + 1] if (i + 1) < len(parts) else ""
        mp = PAGE_NUM_RE.match(hdr.strip())
        pnum = int(mp.group(1)) if mp else (i // 2 + 1)
        blocks = [b.strip() for b in re.split(r"\n{2,}", pbody) if b.strip()]
        pages.append((hdr, pnum, blocks))

    seen_long: dict[str, tuple[int, str | None]] = {}  # norm_text -> (first_page, prev_heading_norm)
    seen_runs: dict[str, int] = {}  # joined_run -> first_page
    dedup_logs: list[dict[str, Any]] = []

    rebuilt_pages: list[str] = [preamble]

    for hdr, pnum, blocks in pages:
        kept: list[tuple[str, str]] = []  # (raw_block, norm_block)
        idx = 0
        n = len(blocks)
        while idx < n:
            b_raw = blocks[idx]
            b_norm = norm_block(b_raw)

            # 1. Check multi-block run match (windows of 4, 3, 2) BEFORE single-block check
            matched_run = 0
            for win in (4, 3, 2):
                if idx + win <= n:
                    run_norms = [norm_block(blocks[idx + k]) for k in range(win)]
                    # Avoid matching purely short separators like "---"
                    if all(r in ("---", "***", "___") for r in run_norms):
                        continue
                    run_sig = "\n".join(run_norms)
                    if len(run_sig) >= 250 and run_sig in seen_runs:
                        matched_run = win
                        first_pg = seen_runs[run_sig]
                        removed_chars = sum(len(blocks[idx + k]) for k in range(win))
                        dedup_logs.append({
                            "title_id": tid,
                            "source_filename": filename,
                            "page_num": pnum,
                            "kind": f"multi_block({win})",
                            "removed_chars": removed_chars,
                            "first_seen_page": first_pg,
                            "preview": run_norms[0][:120],
                        })
                        break
            if matched_run:
                idx += matched_run
                continue

            # 2. Check single substantial block match (>= 200 chars)
            if len(b_norm) >= 200 and b_norm in seen_long:
                first_pg, prev_hd = seen_long[b_norm]
                # Pop orphan duplicate heading right before this block if it also preceded the original
                orphan_chars = 0
                if (
                    kept
                    and prev_hd is not None
                    and is_heading_block(kept[-1][0])
                    and kept[-1][1] == prev_hd
                ):
                    popped_raw, _ = kept.pop()
                    orphan_chars = len(popped_raw)

                dedup_logs.append({
                    "title_id": tid,
                    "source_filename": filename,
                    "page_num": pnum,
                    "kind": "single_block",
                    "removed_chars": len(b_raw) + orphan_chars,
                    "first_seen_page": first_pg,
                    "preview": b_norm[:120],
                })
                idx += 1
                continue

            # Keep this block and record it
            prev_hd_cur = (
                kept[-1][1]
                if kept and is_heading_block(kept[-1][0])
                else None
            )
            if len(b_norm) >= 200 and b_norm not in seen_long:
                seen_long[b_norm] = (pnum, prev_hd_cur)

            # Register runs ending at this kept block (for future pages/blocks)
            kept.append((b_raw, b_norm))
            for win in (2, 3, 4):
                if len(kept) >= win:
                    run_norms = [x[1] for x in kept[-win:]]
                    if not all(r in ("---", "***", "___") for r in run_norms):
                        run_sig = "\n".join(run_norms)
                        if len(run_sig) >= 250 and run_sig not in seen_runs:
                            seen_runs[run_sig] = pnum

            idx += 1

        if not kept and blocks:
            raise RuntimeError(
                f"Deduplication would empty entire page {pnum} of {filename}!"
            )

        page_out = hdr + "\n" + "\n\n".join(x[0] for x in kept).strip() + "\n\n"
        rebuilt_pages.append(page_out)

    return "".join(rebuilt_pages), dedup_logs


def apply_stage_b_to_text(
    raw_text: str,
    tid: str,
    filename: str,
) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
    txt = unicodedata.normalize("NFC", raw_text.replace("\r\n", "\n").replace("\r", "\n"))
    orig_txt = txt

    # Split preamble vs pages so we never alter YAML/source preamble unexpectedly,
    # though Stage B only modifies page bodies.
    parts = PAGE_SPLIT_RE.split(txt)
    if len(parts) < 2:
        return txt, {"slice_stripped": 0, "prereform_fixed": 0, "dups_removed": 0}, []

    preamble = parts[0]
    body = "".join(parts[1:])

    # 1. Strip stray slice/column header lines
    body_new, slice_stripped = SLICE_ARTIFACT_LINE_RE.subn("", body)

    # 2. Normalize residual pre-reform glyphs (preserve medial ъ and Ukrainian і/І)
    pre_before = len(re.findall(r"[ѣѢѳѲѵѴ]", body_new)) + len(WORD_FINAL_YER_RE.findall(body_new))
    body_new = body_new.translate(GLYPH_MAP)
    body_new = WORD_FINAL_YER_RE.sub(r"\1", body_new)
    pre_after = len(re.findall(r"[ѣѢѳѲѵѴ]", body_new)) + len(WORD_FINAL_YER_RE.findall(body_new))
    prereform_fixed = pre_before - pre_after

    # Collapse excess blank lines created by stripping
    body_new = re.sub(r"\n{3,}", "\n\n", body_new)

    # 3. Audit-logged within-issue block deduplication
    full_rebuilt, dedup_logs = deduplicate_issue_body(preamble + body_new, tid, filename)

    stats = {
        "slice_stripped": slice_stripped,
        "prereform_fixed": prereform_fixed,
        "dups_removed": len(dedup_logs),
        "changed": full_rebuilt != orig_txt,
    }
    return full_rebuilt, stats, dedup_logs


# =============================================================================
# MAIN
# =============================================================================

def collect_in_range_files(
    input_dir: Path, start_date: str, end_date: str
) -> list[tuple[str, Path]]:
    selected: list[tuple[str, Path]] = []
    for tid in sorted(p.name for p in input_dir.iterdir() if p.is_dir()):
        for fp in sorted((input_dir / tid).glob("*.md")):
            m = FILENAME_RE.match(fp.name)
            if not m:
                continue
            _, dstr, _iss, _suf = m.groups()
            if dstr == "1917-XX-XX" or (start_date <= dstr <= end_date):
                selected.append((tid, fp))
    return selected


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--start-date", default="1917-03-01")
    parser.add_argument("--end-date", default="1917-11-01")
    args = parser.parse_args()

    repaired_dir = args.output / "repaired_sources"
    diag_dir = args.output / "diagnostics"
    repaired_dir.mkdir(parents=True, exist_ok=True)
    diag_dir.mkdir(parents=True, exist_ok=True)

    in_range = collect_in_range_files(args.input, args.start_date, args.end_date)
    print(f"Collected {len(in_range)} in-range files from {args.input}")

    # Stage A: Gemini re-clean for [ERROR:] pages
    cache_path = repaired_dir / ".repair_cache.json"
    stage_a_texts, stage_a_logs = asyncio.run(run_stage_a(in_range, cache_path))

    # Write Stage A log
    sa_cols = [
        "title_id", "source_filename", "page_num", "model_used", "from_cache",
        "raw_chars", "out_chars", "ratio", "had_upstream_trunc", "warnings",
    ]
    with (diag_dir / "repair_log.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=sa_cols, delimiter="\t")
        w.writeheader()
        for row in stage_a_logs:
            w.writerow(row)

    # Stage B: Deterministic cleanup & deduplication across all 832 files
    all_dedup_logs: list[dict[str, Any]] = []
    written_files = 0
    total_slice = 0
    total_prereform = 0

    for tid, fp in in_range:
        from_stage_a = fp in stage_a_texts
        src_text = (
            stage_a_texts[fp]
            if from_stage_a
            else fp.read_text(encoding="utf-8-sig", errors="replace")
        )
        repaired_text, stats, dedup_logs = apply_stage_b_to_text(src_text, tid, fp.name)
        all_dedup_logs.extend(dedup_logs)
        total_slice += stats["slice_stripped"]
        total_prereform += stats["prereform_fixed"]

        if from_stage_a or stats["changed"]:
            dest = repaired_dir / tid / fp.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(repaired_text, encoding="utf-8")
            written_files += 1

    dedup_cols = [
        "title_id", "source_filename", "page_num", "kind",
        "removed_chars", "first_seen_page", "preview",
    ]
    with (diag_dir / "dedup_log.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=dedup_cols, delimiter="\t")
        w.writeheader()
        for row in all_dedup_logs:
            w.writerow(row)

    print(
        f"REPAIR COMPLETE: Stage A={len(stage_a_logs)} pages | "
        f"Stage B slice_stripped={total_slice}, prereform_fixed={total_prereform}, "
        f"dedup_events={len(all_dedup_logs)} | Overlay files written={written_files} -> {repaired_dir}"
    )


if __name__ == "__main__":
    main()
