#!/usr/bin/env python3
"""
refresh_tier2_diplomatic.py
===========================
Refreshes the `<Unicode>` transcription text inside existing Tier-2 benchmark
bounding boxes across all 49 pages using strict diplomatic pre-reform
crop-OCR (`gemini-3.7-flash` -> fallback `gemini-2.5-flash`).

CRITICAL PRESERVATION GUARANTEES:
- Preserves 100% of bounding boxes (x, y, w, h), region_id, reading_order,
  item_type, continuation_status, and article_group_id on ALL 49 pages.
- On user-edited/protected pages (`verified=true` OR modified/LastChange on
  2026-12-04 or later), ALSO preserves 100% of `item_id` and `part_index`!
- On unedited pages, re-runs orthography-normalized `auto_match_regions_to_tier1`
  using the newly transcribed diplomatic text.
- Skips `advertisement` and `illustration` regions (layout-only; clears text).

Usage:
    python refresh_tier2_diplomatic.py
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import datetime as dt
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from google import genai
from google.genai import types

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

PRIMARY_MODEL = "gemini-3.7-flash"
FALLBACK_MODEL = "gemini-2.5-flash"
MAX_CROP_CONCURRENT = 12
MAX_RETRIES = 4


def get_last_change_iso(pxml: Path) -> str:
    tree = ET.parse(pxml)
    root = tree.getroot()
    ns = {"p": tier2_io.PAGE_XML_NS}
    lc = root.find("p:Metadata/p:LastChange", ns)
    return (lc.text or "").strip() if lc is not None else ""


def is_protected_user_page(pxml: Path, meta: dict[str, Any]) -> bool:
    if meta.get("verified"):
        return True
    lc = get_last_change_iso(pxml)
    if lc and lc[:10] >= "2026-12-04":
        return True
    mtime_dt = dt.datetime.fromtimestamp(pxml.stat().st_mtime)
    if mtime_dt.strftime("%Y-%m-%d") >= "2026-12-04":
        return True
    return False


def load_tier1_items_for_page(
    processed_dir: Path, title_id: str, issue_id: str, page_number: int
) -> list[dict[str, str]]:
    xml_path = processed_dir / "xml" / title_id / f"{issue_id}.xml"
    if not xml_path.exists():
        return []
    tree = ET.parse(xml_path)
    root = tree.getroot()
    for pg in root.findall("page"):
        if int(pg.attrib.get("n", "0")) == page_number:
            items: list[dict[str, str]] = []
            for it in pg.findall("item"):
                head_el = it.find("head")
                head_txt = (head_el.text or "").strip() if head_el is not None else ""
                p_texts = [
                    (p.text or "").strip()
                    for p in it.findall("p")
                    if (p.text or "").strip()
                ]
                full_text = "\n\n".join(([head_txt] if head_txt else []) + p_texts).strip()
                items.append(
                    {
                        "item_id": it.attrib["id"],
                        "item_type": it.attrib.get("type", "article"),
                        "headline": it.attrib.get("headline", head_txt),
                        "text": full_text,
                    }
                )
            return items
    return []


async def ocr_single_region(
    client: genai.Client,
    sem: asyncio.Semaphore,
    cache_lock: asyncio.Lock,
    cache_path: Path,
    cache: dict[str, Any],
    img_path: Path,
    page_id: str,
    title_id: str,
    reg: dict[str, Any],
) -> tuple[str, bool]:
    """Return (transcribed_text, from_cache)."""
    x, y, w, h = int(reg["x"]), int(reg["y"]), int(reg["w"]), int(reg["h"])
    ckey = hashlib.sha256(f"dip_v1:{page_id}:{x},{y},{w},{h}".encode()).hexdigest()

    async with cache_lock:
        if ckey in cache and cache[ckey].get("text") is not None:
            return cache[ckey]["text"], True

    crop_bytes = tier2_io.make_crop_jpeg_bytes(img_path, x, y, w, h)
    prompt = tier2_io.crop_ocr_prompt(title_id)

    async with sem:
        last_err: Exception | None = None
        for model_id in (PRIMARY_MODEL, FALLBACK_MODEL):
            use_thinking = True
            for attempt in range(1, MAX_RETRIES + 1):
                try:
                    cfg_kwargs: dict[str, Any] = {
                        "temperature": 0.0,
                        "max_output_tokens": 8192,
                    }
                    if use_thinking:
                        cfg_kwargs["thinking_config"] = types.ThinkingConfig(
                            thinking_budget=0
                        )
                    resp = await client.aio.models.generate_content(
                        model=model_id,
                        contents=[
                            types.Part.from_bytes(
                                data=crop_bytes, mime_type="image/jpeg"
                            ),
                            prompt,
                        ],
                        config=types.GenerateContentConfig(**cfg_kwargs),
                    )
                    txt = tier2_io.clean_xml_str((resp.text or "").strip())
                    if txt.startswith("```"):
                        txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", txt)
                        txt = re.sub(r"\n?```\s*$", "", txt).strip()
                    async with cache_lock:
                        cache[ckey] = {"model": model_id, "text": txt}
                        if len(cache) % 25 == 0:
                            tmp = cache_path.with_suffix(".tmp")
                            tmp.write_text(
                                json.dumps(cache, ensure_ascii=False),
                                encoding="utf-8",
                            )
                            tmp.replace(cache_path)
                    return txt, False
                except Exception as e:
                    last_err = e
                    msg = str(e)
                    if "thinking" in msg.lower() and use_thinking:
                        use_thinking = False
                        continue
                    if "404" in msg or "not found" in msg.lower():
                        break
                    await asyncio.sleep(attempt * 2.5)
        raise RuntimeError(f"Diplomatic crop-OCR failed for {page_id} {reg['region_id']}: {last_err}")


async def run_refresh(bench_dir: Path, processed_dir: Path) -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY environment variable is not set.")

    manifest = list(
        csv.DictReader(
            (bench_dir / "sample_manifest.tsv").open(encoding="utf-8"),
            delimiter="\t",
        )
    )
    if len(manifest) != 49:
        print(f"Note: sample_manifest.tsv has {len(manifest)} rows.")

    pages_meta: list[tuple[dict[str, str], Path, dict[str, Any], list[dict[str, Any]], bool]] = []
    protected_pids: list[str] = []
    total_targets = 0

    for mrow in manifest:
        pid = mrow["page_id"]
        pxml = bench_dir / "page_xml" / f"{pid}.page.xml"
        meta, regs = tier2_io.read_page_xml(pxml)
        prot = is_protected_user_page(pxml, meta)
        if prot:
            protected_pids.append(pid)
        for r in regs:
            if r.get("item_type") not in ("advertisement", "illustration"):
                total_targets += 1
        pages_meta.append((mrow, pxml, meta, regs, prot))

    print(f"Protected user-edited pages ({len(protected_pids)}):")
    for pid in sorted(protected_pids):
        print(f"  - {pid}")
    assert len(protected_pids) >= 8, f"Expected >= 8 protected pages, found {len(protected_pids)}"
    print(f"Total editorial regions to transcribe diplomatically across {len(pages_meta)} pages: {total_targets}")

    cache_path = bench_dir / ".tier2_diplomatic_crop_cache.json"
    if cache_path.is_file():
        cache: dict[str, Any] = json.loads(cache_path.read_text(encoding="utf-8"))
    else:
        cache = {}

    client = genai.Client(api_key=api_key)
    sem = asyncio.Semaphore(MAX_CROP_CONCURRENT)
    cache_lock = asyncio.Lock()

    async def process_page(
        mrow: dict[str, str],
        pxml: Path,
        meta: dict[str, Any],
        regs: list[dict[str, Any]],
        prot: bool,
    ) -> tuple[str, int, int]:
        pid = mrow["page_id"]
        tid = mrow["title_id"]
        img_path = bench_dir / "images" / meta["image_filename"]

        tasks = []
        task_indices = []
        for i, r in enumerate(regs):
            if r.get("item_type") in ("advertisement", "illustration"):
                r["text"] = ""
            else:
                tasks.append(
                    ocr_single_region(
                        client, sem, cache_lock, cache_path, cache,
                        img_path, pid, tid, r
                    )
                )
                task_indices.append(i)

        results = await asyncio.gather(*tasks)
        cached_hits = 0
        for idx, (txt, from_cache) in zip(task_indices, results):
            regs[idx]["text"] = txt
            if from_cache:
                cached_hits += 1

        if not prot:
            t1_items = load_tier1_items_for_page(
                processed_dir, tid, mrow["issue_id"], int(mrow["page_number"])
            )
            regs, _ = tier2_io.auto_match_regions_to_tier1(regs, t1_items)
        # Note: on protected pages, existing item_id and part_index stay untouched!

        tier2_io.write_page_xml(
            pxml,
            page_id=pid,
            image_filename=meta["image_filename"],
            width=meta["width"],
            height=meta["height"],
            regions=regs,
            verified=meta["verified"],
            created_iso=meta.get("created") or None,
        )
        return pid, len(task_indices), cached_hits

    done_cnt = 0
    # Run pages in batches of 5 to keep progress clear and avoid overwhelming event loop
    for start in range(0, len(pages_meta), 5):
        batch = pages_meta[start : start + 5]
        res_batch = await asyncio.gather(
            *(process_page(m, p, mt, rg, pr) for (m, p, mt, rg, pr) in batch)
        )
        done_cnt += len(res_batch)
        for pid, nreg, chits in res_batch:
            print(f"  [{done_cnt}/{len(pages_meta)}] {pid}: {nreg} editorial crops (cached={chits})")

    # Final flush of cache
    tmp_c = cache_path.with_suffix(".tmp")
    tmp_c.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp_c.replace(cache_path)

    print("Rebuilding sample_manifest.tsv, regions.tsv, and coco_layout.json...")
    tier2_io.rebuild_exports_from_page_xmls(bench_dir)
    print("DIPLOMATIC REFRESH COMPLETE.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    args = parser.parse_args()
    asyncio.run(run_refresh(args.bench, args.processed))


if __name__ == "__main__":
    main()
