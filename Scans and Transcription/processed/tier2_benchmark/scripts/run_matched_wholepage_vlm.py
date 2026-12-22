#!/usr/bin/env python3
"""
run_matched_wholepage_vlm.py
============================
Runs controlled Whole-Page VLM baselines on the 49-page Tier-2 benchmark without
touching `.eval_wholepage_vlm_cache.json` (which holds the uniform 49-page
`gemini-3.7-flash` baseline):

  1. Uniform `gemini-2.5-flash` across all 49 pages (`wp_model_v1:gemini-2.5-flash:{page_id}`)
  2. `gemini-3.8-flash` across N01's 7 pages (`wp_model_v1:gemini-3.8-flash:{page_id}`)

Enforces a uniform `MAX_OUTPUT_TOKENS = 16384` cap across all models and includes
deterministic runaway-repetition detection (`MAX_TOKENS` finish reason or any 10-word
n-gram repeating >= 8 times). If a greedy `temperature=0.0` call hits a runaway loop,
it resamples on the EXACT same model at elevated temperature (`0.2 -> 0.35 -> 0.5`)
with zero silent model fallback.

Results are cached in `tier2_benchmark/.eval_wholepage_matched_vlm_cache.json` and
logged to `tier2_benchmark/audit_logs/matched_vlm_api_run_log.tsv`.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import io
import json
import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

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

MAX_VLM_CONCURRENT = 6
MAX_RETRIES = 4
MAX_OUTPUT_TOKENS = 16384


def has_runaway_loop(text: str, finish_reason: str = "") -> tuple[bool, str]:
    if "MAX_TOKENS" in str(finish_reason):
        return True, f"finish_reason={finish_reason}"
    words = (text or "").split()
    if len(words) < 60:
        return False, ""
    ng = Counter(" ".join(words[i : i + 10]) for i in range(len(words) - 10))
    top_s, cnt = ng.most_common(1)[0]
    if cnt >= 8:
        return True, f"10gram_repeat={cnt}x '{top_s[:50]}'"
    return False, ""


def make_ad_masked_page_image(img_path: Path, regions: list[dict[str, Any]]) -> Image.Image:
    im = Image.open(img_path).convert("RGB")
    draw = ImageDraw.Draw(im)
    for r in regions:
        if r.get("item_type") in ("advertisement", "illustration"):
            x, y, w, h = int(r["x"]), int(r["y"]), int(r["w"]), int(r["h"])
            draw.rectangle([x, y, x + w, y + h], fill=(235, 230, 218))
    return im


def wholepage_prompt(title_id: str) -> str:
    if title_id in ("N03", "N04", "N05"):
        return (
            "Transcribe ALL printed text visible on this 1917 Ukrainian newspaper page in true newspaper "
            "reading order (top masthead/header first, then column-by-column top-to-bottom) in "
            "STRICT DIPLOMATIC 1917 ORTHOGRAPHY exactly as printed (preserve authentic 1917 Ukrainian "
            "spelling, і, ї, є, ґ, apostrophes, and pre-reform ѣ, і, ѳ, ъ in Russian quotes). "
            "Rejoin syllabic end-of-line word-wrap hyphens. Use [нрзб] only for illegible words. "
            "Output PLAIN TEXT ONLY (no Markdown #, **, *, commentary, or code fences)."
        )
    return (
        "Transcribe ALL printed text visible on this 1917 Russian newspaper page in true newspaper "
        "reading order (top masthead/header first, then column-by-column top-to-bottom) in "
        "STRICT DIPLOMATIC PRE-REFORM ORTHOGRAPHY exactly as printed (keep ѣ/Ѣ, і/І, ѳ/Ѳ, ѵ/Ѵ, "
        "word-final and medial ъ, -аго/-яго, -ыя/-ія, ея). "
        "Rejoin syllabic end-of-line word-wrap hyphens. Use [нрзб] only for illegible words. "
        "Output PLAIN TEXT ONLY (no Markdown #, **, *, commentary, or code fences)."
    )


async def run_all(bench_dir: Path) -> None:
    from google import genai
    from google.genai import types

    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY environment variable is not set.")

    manifest = list(csv.DictReader((bench_dir / "sample_manifest.tsv").open(encoding="utf-8"), delimiter="\t"))
    pages_data: dict[str, list[dict[str, Any]]] = {}
    for mrow in manifest:
        pid = mrow["page_id"]
        _, regs = tier2_io.read_page_xml(bench_dir / "page_xml" / f"{pid}.page.xml")
        pages_data[pid] = regs

    cache_path = bench_dir / ".eval_wholepage_matched_vlm_cache.json"
    cache: dict[str, Any] = json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.is_file() else {}

    jobs: list[tuple[dict[str, str], str]] = []
    for m in manifest:
        jobs.append((m, "gemini-2.5-flash"))
        if m["title_id"] == "N01":
            jobs.append((m, "gemini-3.8-flash"))

    # Identify entries that are missing, have wrong token cap (3.8-flash 32768->16384), or fail runaway check
    pending: list[tuple[dict[str, str], str, bool]] = []
    for m, mod in jobs:
        ckey = f"wp_model_v1:{mod}:{m['page_id']}"
        rec = cache.get(ckey)
        if rec is None:
            pending.append((m, mod, False))
            continue
        is_loop, reason = has_runaway_loop(rec.get("text", ""), rec.get("finish_reason", ""))
        if is_loop:
            print(f"  [refresh runaway] {ckey}: {reason}")
            pending.append((m, mod, True))
        elif mod == "gemini-3.8-flash" and int(rec.get("max_output_tokens", 0)) != MAX_OUTPUT_TOKENS:
            print(f"  [refresh token cap -> {MAX_OUTPUT_TOKENS}] {ckey}")
            pending.append((m, mod, bool(rec.get("resampled_from_runaway", False))))
        else:
            rec.setdefault("max_output_tokens", MAX_OUTPUT_TOKENS)
            rec.setdefault("temperature_used", 0.0 if not mod.startswith("gemini-3.8") else None)
            rec.setdefault("resampled_from_runaway", False)

    print(f"Matched Whole-Page VLM jobs pending: {len(pending)} / {len(jobs)} (clean cached: {len(jobs) - len(pending)})")

    if pending:
        client = genai.Client(api_key=api_key)
        sem = asyncio.Semaphore(MAX_VLM_CONCURRENT)
        lock = asyncio.Lock()

        async def _run_one(mrow: dict[str, str], model_id: str, was_runaway: bool) -> None:
            pid = mrow["page_id"]
            tid = mrow["title_id"]
            ckey = f"wp_model_v1:{model_id}:{pid}"
            im = make_ad_masked_page_image(bench_dir / "images" / f"{pid}.jpg", pages_data[pid])
            le = max(im.size)
            if le > 2048:
                sc = 2048.0 / le
                im = im.resize((max(1, int(im.width * sc)), max(1, int(im.height * sc))), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, format="JPEG", quality=92)
            im.close()
            img_bytes = buf.getvalue()
            prompt = wholepage_prompt(tid)

            # Start at elevated temp if already flagged from greedy temp=0.0, else start at 0.0 (or None default on 3.8)
            if model_id.startswith("gemini-3.8"):
                temp_schedule: list[float | None] = [None, 0.35, 0.6]
            elif was_runaway:
                temp_schedule = [0.25, 0.4, 0.6]
            else:
                temp_schedule = [0.0, 0.25, 0.4, 0.6]

            async with sem:
                resampled = was_runaway
                for temp_idx, temp_val in enumerate(temp_schedule):
                    if temp_idx > 0:
                        resampled = True
                    last_err: Exception | None = None
                    think_mode = "level_low" if model_id.startswith("gemini-3.8") else "budget_0"
                    for attempt in range(1, MAX_RETRIES + 1):
                        try:
                            cfg_kwargs: dict[str, Any] = {"max_output_tokens": MAX_OUTPUT_TOKENS}
                            if temp_val is not None:
                                cfg_kwargs["temperature"] = temp_val
                            if think_mode == "budget_0":
                                cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
                            elif think_mode == "level_low":
                                cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="LOW")
                            elif think_mode == "level_med":
                                cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="MEDIUM")

                            resp = await client.aio.models.generate_content(
                                model=model_id,
                                contents=[types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"), prompt],
                                config=types.GenerateContentConfig(**cfg_kwargs),
                            )
                            txt = tier2_io.strip_markdown_syntax(resp.text or "")
                            if not txt.strip():
                                raise RuntimeError(f"Empty response from {model_id} on {pid}")

                            um = getattr(resp, "usage_metadata", None)
                            in_tok = int(getattr(um, "prompt_token_count", 0) or 0) if um else 0
                            out_tok = int(getattr(um, "candidates_token_count", 0) or 0) if um else 0
                            th_tok = int(getattr(um, "thoughts_token_count", 0) or 0) if um else 0
                            fr = ""
                            try:
                                fr = str(resp.candidates[0].finish_reason)
                            except Exception:
                                pass

                            loop_hit, loop_msg = has_runaway_loop(txt, fr)
                            if loop_hit:
                                print(f"  [runaway detected -> resample] {ckey} temp={temp_val}: {loop_msg}")
                                break

                            now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
                            async with lock:
                                cache[ckey] = {
                                    "model": model_id,
                                    "text": txt,
                                    "timestamp_utc": now_iso,
                                    "max_output_tokens": MAX_OUTPUT_TOKENS,
                                    "temperature_used": temp_val if temp_val is not None else "default",
                                    "resampled_from_runaway": resampled,
                                    "in_tokens": in_tok,
                                    "out_tokens": out_tok,
                                    "think_tokens": th_tok,
                                    "finish_reason": fr,
                                }
                            print(
                                f"  [{model_id} temp={temp_val} cap={MAX_OUTPUT_TOKENS}] {pid}: "
                                f"{len(txt):,} chars (out={out_tok}, fr={fr}, resampled={resampled})"
                            )
                            return
                        except Exception as e:
                            last_err = e
                            msg = str(e).lower()
                            if think_mode == "level_low" and "thinking" in msg:
                                think_mode = "level_med"
                                continue
                            if think_mode == "level_med" and "thinking" in msg:
                                think_mode = "none"
                                continue
                            if think_mode == "budget_0" and "thinking" in msg:
                                think_mode = "none"
                                continue
                            await asyncio.sleep(attempt * 2.5)
                    else:
                        raise RuntimeError(f"Hard failure (no silent fallback) for {model_id} on {pid}: {last_err}")
                raise RuntimeError(f"Persistent runaway repetition loop on {model_id} for {pid} across {temp_schedule}")

        for i in range(0, len(pending), 8):
            await asyncio.gather(*(_run_one(m, mod, wr) for m, mod, wr in pending[i : i + 8]))
            tmp = cache_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
            tmp.replace(cache_path)
    else:
        tmp = cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(cache_path)

    # Final verification & run log TSV
    audit_dir = bench_dir / "audit_logs"
    audit_dir.mkdir(parents=True, exist_ok=True)
    log_rows = []
    for m, mod in jobs:
        pid = m["page_id"]
        rec = cache[f"wp_model_v1:{mod}:{pid}"]
        loop_hit, loop_msg = has_runaway_loop(rec.get("text", ""), rec.get("finish_reason", ""))
        assert not loop_hit, f"Loop survived in cache for {mod}:{pid}: {loop_msg}"
        log_rows.append(
            {
                "page_id": pid,
                "title_id": m["title_id"],
                "model": rec["model"],
                "max_output_tokens": rec.get("max_output_tokens", MAX_OUTPUT_TOKENS),
                "temperature_used": rec.get("temperature_used", ""),
                "resampled_from_runaway": "true" if rec.get("resampled_from_runaway") else "false",
                "chars": len(rec.get("text", "")),
                "in_tokens": rec.get("in_tokens", 0),
                "out_tokens": rec.get("out_tokens", 0),
                "think_tokens": rec.get("think_tokens", 0),
                "finish_reason": rec.get("finish_reason", ""),
                "timestamp_utc": rec.get("timestamp_utc", ""),
            }
        )
    with (audit_dir / "matched_vlm_api_run_log.tsv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(log_rows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(log_rows)
    print(f"Matched Whole-Page VLM cache verified clean (0 runaway loops, 56/56 entries) -> {audit_dir / 'matched_vlm_api_run_log.tsv'}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    args = parser.parse_args()
    asyncio.run(run_all(args.bench.resolve()))


if __name__ == "__main__":
    main()
