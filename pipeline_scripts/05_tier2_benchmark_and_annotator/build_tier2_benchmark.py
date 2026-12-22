#!/usr/bin/env python3
"""
build_tier2_benchmark.py
========================
Tier 2A + 2B builder for the 1917 Kyiv Press Corpus:
  1. Stratified 49-page sampler (7 pages per newspaper N01-N07, including at
     least 1 consecutive page pair per title for cross-page continuations).
  2. Lossless/high-res per-page JPG staging in `tier2_benchmark/images/`.
  3. Resumable Gemini vision layout pre-annotation linking visual bounding
     boxes to Tier-1 `item_id`s, multi-column parts, and cross-page continuations.
  4. Exports standard PAGE XML 2019-07-15, visual QA previews, `sample_manifest.tsv`,
     `regions.tsv`, and `coco_layout.json`.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import io
import json
import os
import random
import re
import shutil
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any

import pymupdf
from google import genai
from google.genai import types
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

DEFAULT_PROCESSED_DIR = SCRIPT_DIR.parent.parent
DEFAULT_BENCH_DIR = SCRIPT_DIR.parent

PRIMARY_MODEL = "gemini-3.7-flash"
FALLBACK_MODEL = "gemini-2.5-flash"
MAX_CONCURRENT_API_CALLS = 5
MAX_CROP_CONCURRENT_API_CALLS = 12
MAX_OUTPUT_TOKENS = 16384
MAX_RETRIES = 4
VISION_LONG_EDGE_PX = 1800
SAMPLE_SEED = 1917

LAYOUT_PROMPT_V2 = """You are an expert historical newspaper layout analyst.

You are given a scanned page image of a 1917 Kyiv newspaper ({title_id}, {title_name}, Page {page_number}, Issue {issue_number}, Date {date_julian}).

YOUR TASK:
Detect every distinct layout region visible on this scanned page in true newspaper reading order.

CRITICAL GROUPING RULES:
1. **ADVERTISEMENTS (GROUPED):** Group contiguous commercial advertisements, theatre/cinema playbills, classifieds, and public notices into ONE SINGLE `"advertisement"` bounding box per contiguous ad block or ad column. Do NOT create dozens of tiny boxes for individual ads!
2. **EDITORIAL ITEMS (INDIVIDUAL):** Draw tight, separate bounding boxes for each distinct `"masthead"`, `"article"`, `"telegram"`, `"obituary"`, `"chronicle"`, `"service"`, and `"illustration"`.
3. **MULTI-COLUMN & MULTI-TIER ARTICLES:** If a single article wraps across 2+ columns or across a horizontal tier rule, draw SEPARATE tight column-wide boxes for each segment in reading order (do NOT merge two columns into one giant box unless it is a genuine multi-column banner/table/ad block).

COORDINATE CONVENTION:
- Return `box_2d` as `[ymin, xmin, ymax, xmax]` in normalized `0..1000` integer coordinates (`0,0` = top-left, `1000,1000` = bottom-right).
- Boxes must tightly enclose the printed ink of each region.

READING ORDER & CONTINUATIONS:
- Assign `reading_order` (`1, 2, 3, ...`) in true newspaper reading order (masthead first, then column-by-column top-to-bottom; for tiered pages, upper tier left-to-right then lower tier left-to-right).
- Set `continuation_status` to one of:
  * `"standalone"` — complete item on this page
  * `"starts_here"` — begins on this page and continues onto the next page
  * `"continues_from_prev"` — top of column 1 continues an item from the previous page
  * `"continues_to_next"` — bottom of last column breaks mid-sentence to next page
  * `"middle_part"` — continues both from previous and to next page

Allowed `item_type` values: "article", "masthead", "telegram", "advertisement", "obituary", "chronicle", "service", "illustration".

Return ONLY a valid JSON object with this exact schema:
{{
  "regions": [
    {{
      "reading_order": 1,
      "item_type": "article",
      "continuation_status": "standalone",
      "box_2d": [ymin, xmin, ymax, xmax]
    }}
  ]
}}
"""


# =============================================================================
# 1. XML ITEM READER & SCAN DISCOVERY
# =============================================================================

def load_xml_page_items(xml_path: Path, page_number: int) -> list[dict[str, str]]:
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
                full_text = "\n\n".join(
                    ([head_txt] if head_txt else []) + p_texts
                ).strip()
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


def list_scan_pages_for_issue(
    issue_row: dict[str, str], scans_parent: Path
) -> dict[int, tuple[str, Any]]:
    """
    Returns {page_number: (kind, locator)} for every scan page available on disk
    for this issue.
    """
    spath = scans_parent / issue_row["scan_path_rel"]
    total_pages = int(issue_row["page_count"])
    out: dict[int, tuple[str, Any]] = {}

    if spath.is_file() and spath.suffix.lower() == ".pdf":
        doc = pymupdf.open(spath)
        np = len(doc)
        doc.close()
        if np == total_pages:
            for pn in range(1, np + 1):
                out[pn] = ("pdf_page", (spath, pn))
    elif spath.is_dir():
        for p in sorted(spath.iterdir()):
            m = re.match(r"^page[_ ]*(\d+)\.(?:jpg|jpeg|png)$", p.name, re.I)
            if m:
                pn = int(m.group(1))
                if 1 <= pn <= total_pages:
                    out[pn] = ("img_file", p)
    return out


# =============================================================================
# 2. STRATIFIED 49-PAGE SAMPLER (7 PER NEWSPAPER, WITH CONSECUTIVE PAIR)
# =============================================================================

def select_stratified_sample(
    processed_dir: Path, seed: int = SAMPLE_SEED
) -> list[dict[str, Any]]:
    rng = random.Random(seed)
    scans_parent = processed_dir.parent
    issues = list(
        csv.DictReader(
            (processed_dir / "metadata" / "issues.tsv").open(encoding="utf-8"),
            delimiter="\t",
        )
    )

    by_title: dict[str, list[dict[str, str]]] = defaultdict(list)
    for r in issues:
        if (
            r["quality_tier"] == "pass"
            and r["scan_available"] == "true"
            and r["date_julian"]
        ):
            by_title[r["title_id"]].append(r)

    selected: list[dict[str, Any]] = []

    for tid in sorted(by_title.keys()):
        recs = sorted(by_title[tid], key=lambda x: (x["date_julian"], int(x["issue_number"])))
        xml_dir = processed_dir / "xml" / tid

        # Build valid page candidates per issue
        issue_pages: list[tuple[dict[str, str], dict[int, tuple[str, Any, list[dict[str, str]]]]]] = []
        for r in recs:
            xml_path = xml_dir / f"{r['issue_id']}.xml"
            if not xml_path.exists():
                continue
            scan_map = list_scan_pages_for_issue(r, scans_parent)
            if not scan_map:
                continue
            valid_map: dict[int, tuple[str, Any, list[dict[str, str]]]] = {}
            for pn, (kind, loc) in scan_map.items():
                items = load_xml_page_items(xml_path, pn)
                if len(items) >= 2:
                    valid_map[pn] = (kind, loc, items)
            if valid_map:
                issue_pages.append((r, valid_map))

        # 2a. Pick 1 consecutive page pair from near the middle of the date span
        pair_candidates = []
        for idx_i, (r, vmap) in enumerate(issue_pages):
            for pn in sorted(vmap.keys()):
                if (pn + 1) in vmap:
                    # Prefer p1+p2 or p2+p3
                    prio = 0 if pn in (1, 2) else 1
                    dist_mid = abs(idx_i - len(issue_pages) // 2)
                    pair_candidates.append((prio, dist_mid, r, pn, vmap))

        if not pair_candidates:
            raise RuntimeError(f"No consecutive scan page pair found for {tid}")

        pair_candidates.sort(key=lambda t: (t[0], t[1]))
        _, _, pair_issue, p_a, pair_vmap = pair_candidates[0]
        p_b = p_a + 1

        chosen_entries: list[dict[str, Any]] = []
        used_issues = {pair_issue["issue_id"]}

        for pn in (p_a, p_b):
            kind, loc, items = pair_vmap[pn]
            chosen_entries.append(
                {
                    "issue_row": pair_issue,
                    "page_number": pn,
                    "is_consec_pair": True,
                    "scan_kind": kind,
                    "scan_loc": loc,
                    "tier1_items": items,
                }
            )

        # 2b. Pick 5 additional pages from 5 distinct other issues across date quantiles
        remaining_issues = [
            (r, vmap) for (r, vmap) in issue_pages if r["issue_id"] not in used_issues
        ]
        # Target total counts across the 7 pages: ~2 p1, 2 p2, 2 p3, 1 p4+
        target_pnums = [1, 1, 2, 2, 3, 3, 4]
        for e in chosen_entries:
            bucket = min(e["page_number"], 4)
            if bucket in target_pnums:
                target_pnums.remove(bucket)
            else:
                target_pnums.pop(0)

        # Spread 5 quantile indices over remaining_issues
        n_rem = len(remaining_issues)
        if n_rem < 5:
            raise RuntimeError(f"Fewer than 5 remaining issues for {tid}: {n_rem}")

        quantile_idxs = [int(round(k * (n_rem - 1) / 4)) for k in range(5)]
        # Deduplicate indices if small n_rem
        seen_q: set[int] = set()
        final_q: list[int] = []
        for qi in quantile_idxs:
            while qi in seen_q and qi + 1 < n_rem:
                qi += 1
            seen_q.add(qi)
            final_q.append(qi)

        for slot_idx, target_p in enumerate(target_pnums):
            base_qi = final_q[slot_idx]
            # Search outward from base_qi for an unused issue having target_p (or >=4)
            picked = None
            for offset in range(n_rem):
                for cand_qi in (base_qi + offset, base_qi - offset):
                    if 0 <= cand_qi < n_rem:
                        r, vmap = remaining_issues[cand_qi]
                        if r["issue_id"] in used_issues:
                            continue
                        if target_p == 4:
                            p4s = [p for p in vmap if p >= 4]
                            if p4s:
                                picked = (r, vmap, p4s[0])
                                break
                        elif target_p in vmap:
                            picked = (r, vmap, target_p)
                            break
                if picked:
                    break

            # Fallback: any unused issue, any available page
            if not picked:
                for r, vmap in remaining_issues:
                    if r["issue_id"] not in used_issues:
                        pn_any = sorted(vmap.keys())[rng.randrange(len(vmap))]
                        picked = (r, vmap, pn_any)
                        break

            if not picked:
                raise RuntimeError(f"Could not pick 7th page for {tid}")

            r, vmap, pn = picked
            used_issues.add(r["issue_id"])
            kind, loc, items = vmap[pn]
            chosen_entries.append(
                {
                    "issue_row": r,
                    "page_number": pn,
                    "is_consec_pair": False,
                    "scan_kind": kind,
                    "scan_loc": loc,
                    "tier1_items": items,
                }
            )

        assert len(chosen_entries) == 7, f"{tid} got {len(chosen_entries)} pages"
        chosen_entries.sort(
            key=lambda e: (e["issue_row"]["date_julian"], int(e["issue_row"]["issue_number"]), e["page_number"])
        )
        selected.extend(chosen_entries)

    return selected


# =============================================================================
# 3. IMAGE STAGING
# =============================================================================

def stage_page_image(entry: dict[str, Any], dest_path: Path) -> tuple[int, int]:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    kind = entry["scan_kind"]
    loc = entry["scan_loc"]

    if kind == "img_file":
        src_img: Path = loc
        if src_img.suffix.lower() in (".jpg", ".jpeg"):
            shutil.copy2(src_img, dest_path)
        else:
            Image.open(src_img).convert("RGB").save(dest_path, format="JPEG", quality=92)
    elif kind == "pdf_page":
        pdf_path, pnum = loc
        doc = pymupdf.open(pdf_path)
        page = doc[pnum - 1]
        imgs = page.get_images(full=True)
        if len(imgs) == 1:
            xref = imgs[0][0]
            extracted = doc.extract_image(xref)
            im = Image.open(io.BytesIO(extracted["image"])).convert("RGB")
            im.save(dest_path, format="JPEG", quality=92)
        else:
            pix = page.get_pixmap(dpi=200)
            im = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            im.save(dest_path, format="JPEG", quality=92)
        doc.close()
    else:
        raise ValueError(f"Unknown scan_kind: {kind}")

    with Image.open(dest_path) as im:
        return im.size  # (width, height)


# =============================================================================
# 4. GEMINI VISION PRE-ANNOTATION
# =============================================================================

def make_vision_bytes(img_path: Path, max_long_edge: int = VISION_LONG_EDGE_PX) -> bytes:
    with Image.open(img_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        scale = min(1.0, max_long_edge / max(w, h))
        if scale < 1.0:
            im = im.resize(
                (max(1, int(w * scale)), max(1, int(h * scale))),
                Image.Resampling.LANCZOS,
            )
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=88)
        return buf.getvalue()


def build_items_catalog(items: list[dict[str, str]]) -> str:
    snip_len = 70 if len(items) > 55 else 110
    lines = []
    for it in items:
        txt = re.sub(r"\s+", " ", it["text"]).strip()
        head = it["headline"] or txt[:50]
        if len(txt) > snip_len * 2:
            snip = f"{txt[:snip_len]} ... {txt[-snip_len:]}"
        else:
            snip = txt
        lines.append(
            f"- {it['item_id']} [{it['item_type']}] head=\"{head[:80]}\" | text=\"{snip}\""
        )
    return "\n".join(lines)


def parse_json_payload(raw_text: str) -> dict[str, Any]:
    t = raw_text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", t)
        t = re.sub(r"\n?```\s*$", "", t)
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"\{[\s\S]*\}", t)
        if m:
            return json.loads(m.group(0))
        raise


async def crop_transcribe_region(
    client: genai.Client,
    crop_cache: dict[str, str],
    crop_cache_lock: asyncio.Lock,
    crop_sem: asyncio.Semaphore,
    img_path: Path,
    title_id: str,
    reg: dict[str, Any],
    dirty_counter: list[int],
    crop_cache_path: Path,
) -> str:
    if reg.get("item_type") == "illustration":
        return ""
    crop_bytes = tier2_io.make_crop_jpeg_bytes(
        img_path, reg["x"], reg["y"], reg["w"], reg["h"]
    )
    prompt = tier2_io.crop_ocr_prompt(title_id)

    async with crop_cache_lock:
        for cand_model in (PRIMARY_MODEL, FALLBACK_MODEL):
            ckey = hashlib.sha256(
                f"crop-v1:{cand_model}:{title_id}:".encode() + crop_bytes
            ).hexdigest()
            if ckey in crop_cache:
                return crop_cache[ckey]

    async with crop_sem:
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
                    txt = (resp.text or "").strip()
                    if txt.startswith("```"):
                        txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", txt)
                        txt = re.sub(r"\n?```\s*$", "", txt).strip()
                    ckey = hashlib.sha256(
                        f"crop-v1:{model_id}:{title_id}:".encode() + crop_bytes
                    ).hexdigest()
                    async with crop_cache_lock:
                        crop_cache[ckey] = txt
                        dirty_counter[0] += 1
                        if dirty_counter[0] % 20 == 0:
                            tmp = crop_cache_path.with_suffix(".tmp")
                            tmp.write_text(
                                json.dumps(crop_cache, ensure_ascii=False),
                                encoding="utf-8",
                            )
                            tmp.replace(crop_cache_path)
                    return txt
                except Exception as e:
                    last_err = e
                    msg = str(e)
                    if "thinking" in msg.lower() and use_thinking:
                        use_thinking = False
                        continue
                    if "404" in msg or "not found" in msg.lower():
                        break
                    await asyncio.sleep(attempt * 2)
        raise RuntimeError(f"Crop OCR failed on {img_path.name} ({reg['region_id']}): {last_err}")


async def preannotate_page(
    client: genai.Client,
    cache: dict[str, Any],
    cache_path: Path,
    cache_lock: asyncio.Lock,
    sem: asyncio.Semaphore,
    crop_cache: dict[str, str],
    crop_cache_path: Path,
    crop_cache_lock: asyncio.Lock,
    crop_sem: asyncio.Semaphore,
    crop_dirty: list[int],
    entry: dict[str, Any],
    img_path: Path,
    width: int,
    height: int,
    titles_map: dict[str, dict[str, str]],
) -> list[dict[str, Any]]:
    r = entry["issue_row"]
    pn = entry["page_number"]
    page_id = f"{r['issue_id']}-p{pn:02d}"
    tinfo = titles_map.get(r["title_id"], {})
    items = entry["tier1_items"]

    prompt = LAYOUT_PROMPT_V2.format(
        title_id=r["title_id"],
        title_name=tinfo.get("title_original", r["title_id"]),
        page_number=pn,
        issue_number=r["issue_number"],
        date_julian=r["date_julian"],
    )

    raw_regions: list[dict[str, Any]] | None = None

    async with cache_lock:
        for cand_model in (PRIMARY_MODEL, FALLBACK_MODEL):
            ckey = hashlib.sha256(f"v2:{cand_model}:{page_id}".encode()).hexdigest()
            if ckey in cache:
                raw_regions = cache[ckey]["regions"]
                break

    if raw_regions is None:
        img_bytes = make_vision_bytes(img_path)
        async with sem:
            last_err: Exception | None = None
            for model_id in (PRIMARY_MODEL, FALLBACK_MODEL):
                use_thinking = True
                for attempt in range(1, MAX_RETRIES + 1):
                    try:
                        cfg_kwargs: dict[str, Any] = {
                            "temperature": 0.1,
                            "max_output_tokens": MAX_OUTPUT_TOKENS,
                            "response_mime_type": "application/json",
                        }
                        if use_thinking:
                            cfg_kwargs["thinking_config"] = types.ThinkingConfig(
                                thinking_budget=0
                            )
                        resp = await client.aio.models.generate_content(
                            model=model_id,
                            contents=[
                                types.Part.from_bytes(
                                    data=img_bytes, mime_type="image/jpeg"
                                ),
                                prompt,
                            ],
                            config=types.GenerateContentConfig(**cfg_kwargs),
                        )
                        parsed = parse_json_payload(resp.text or "{}")
                        regs = parsed.get("regions", [])
                        if not isinstance(regs, list) or not regs:
                            raise ValueError("Empty or invalid 'regions' list")
                        raw_regions = regs
                        ckey = hashlib.sha256(
                            f"v2:{model_id}:{page_id}".encode()
                        ).hexdigest()
                        async with cache_lock:
                            cache[ckey] = {"model": model_id, "regions": regs}
                            tmp = cache_path.with_suffix(".tmp")
                            tmp.write_text(
                                json.dumps(cache, ensure_ascii=False, indent=1),
                                encoding="utf-8",
                            )
                            tmp.replace(cache_path)
                        print(f"  [LAYOUT] {page_id} ({model_id}): {len(regs)} regions")
                        break
                    except Exception as e:
                        last_err = e
                        msg = str(e)
                        if "thinking" in msg.lower() and use_thinking:
                            use_thinking = False
                            continue
                        if "404" in msg or "not found" in msg.lower():
                            break
                        print(f"  [retry {attempt}/{MAX_RETRIES}] {page_id} ({model_id}): {e}")
                        await asyncio.sleep(attempt * 3)
                if raw_regions is not None:
                    break
            if raw_regions is None:
                raise RuntimeError(f"Vision pre-annotation failed for {page_id}: {last_err}")

    # Post-process boxes
    valid_regs: list[dict[str, Any]] = []
    for reg in raw_regions:
        box = reg.get("box_2d")
        if not (isinstance(box, list) and len(box) == 4):
            continue
        ymin, xmin, ymax, xmax = [max(0.0, min(1000.0, float(v))) for v in box]
        if ymax <= ymin or xmax <= xmin:
            continue
        x1 = int(round(xmin / 1000.0 * width))
        y1 = int(round(ymin / 1000.0 * height))
        x2 = int(round(xmax / 1000.0 * width))
        y2 = int(round(ymax / 1000.0 * height))
        bw, bh = x2 - x1, y2 - y1
        if bw < 15 or bh < 15:
            continue
        x1, y1, bw, bh = tier2_io.clamp_box(x1, y1, bw, bh, width, height)

        itype = str(reg.get("item_type") or "article").strip().lower()
        if itype not in tier2_io.CAT_TO_ID:
            itype = "article"
        cont = str(reg.get("continuation_status") or "standalone").strip()
        if cont not in ("standalone", "starts_here", "continues_from_prev", "continues_to_next", "middle_part"):
            cont = "standalone"

        valid_regs.append(
            {
                "reading_order": int(reg.get("reading_order") or (len(valid_regs) + 1)),
                "item_id": "",
                "part_index": 1,
                "item_type": itype,
                "continuation_status": cont,
                "article_group_id": "",
                "x": x1,
                "y": y1,
                "w": bw,
                "h": bh,
                "text": "",
            }
        )

    valid_regs.sort(key=lambda d: (d["reading_order"], d["y"], d["x"]))
    for seq, reg in enumerate(valid_regs, start=1):
        reg["reading_order"] = seq
        reg["region_id"] = f"{page_id}-r{seq:03d}"

    # Stage 2: Parallel exact crop OCR per region
    crop_texts = await asyncio.gather(
        *[
            crop_transcribe_region(
                client,
                crop_cache,
                crop_cache_lock,
                crop_sem,
                img_path,
                r["title_id"],
                reg,
                crop_dirty,
                crop_cache_path,
            )
            for reg in valid_regs
        ]
    )
    for reg, txt in zip(valid_regs, crop_texts):
        reg["text"] = txt

    # Stage 3: Deterministic text-overlap matching to Tier-1 XML items
    valid_regs, matched_cnt = tier2_io.auto_match_regions_to_tier1(valid_regs, items)
    print(f"  [CROP+MATCH] {page_id}: {len(valid_regs)} regions, {matched_cnt} matched to Tier-1 IDs")
    return valid_regs


def link_cross_page_continuations(
    page_entries: list[dict[str, Any]],
    regions_by_page: dict[str, list[dict[str, Any]]],
) -> int:
    """Auto-link `article_group_id` on consecutive page pairs of the same issue."""
    links = 0
    by_issue: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for e in page_entries:
        r = e["issue_row"]
        pn = e["page_number"]
        pid = f"{r['issue_id']}-p{pn:02d}"
        by_issue[r["issue_id"]].append((pn, pid))

    for iss_id, plist in by_issue.items():
        plist.sort()
        grp_seq = 1
        for (pn_a, pid_a), (pn_b, pid_b) in zip(plist, plist[1:]):
            if pn_b != pn_a + 1:
                continue
            regs_a = regions_by_page.get(pid_a, [])
            regs_b = regions_by_page.get(pid_b, [])
            out_a = [
                x for x in regs_a
                if x["continuation_status"] in ("starts_here", "continues_to_next", "middle_part")
            ]
            in_b = [
                x for x in regs_b
                if x["continuation_status"] in ("continues_from_prev", "middle_part")
            ]
            if out_a and in_b:
                gid = f"{iss_id}-grp{grp_seq:03d}"
                grp_seq += 1
                out_a[-1]["article_group_id"] = gid
                in_b[0]["article_group_id"] = gid
                links += 1
    return links


# =============================================================================
# 5. MAIN RUNNER
# =============================================================================

async def run_build(processed_dir: Path, bench_dir: Path) -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise SystemExit("GEMINI_API_KEY environment variable is not set.")

    for sub in ["images", "page_xml", "previews", "scripts"]:
        (bench_dir / sub).mkdir(parents=True, exist_ok=True)

    titles_rows = list(
        csv.DictReader(
            (processed_dir / "metadata" / "titles.tsv").open(encoding="utf-8"),
            delimiter="\t",
        )
    )
    titles_map = {r["title_id"]: r for r in titles_rows}

    print("Step 1: Selecting stratified 49-page sample (7 per newspaper)...")
    entries = select_stratified_sample(processed_dir)
    print(f"Selected {len(entries)} pages across {len(titles_map)} titles.")

    # Stage images (preserve if already staged)
    print("Step 2: Staging 49 scan images...")
    manifest_rows: list[dict[str, Any]] = []
    staged_info: list[tuple[dict[str, Any], str, Path, int, int]] = []
    for e in entries:
        r = e["issue_row"]
        pn = e["page_number"]
        pid = f"{r['issue_id']}-p{pn:02d}"
        img_name = f"{pid}.jpg"
        img_path = bench_dir / "images" / img_name
        if img_path.is_file():
            with Image.open(img_path) as im:
                w, h = im.size
        else:
            w, h = stage_page_image(e, img_path)
        staged_info.append((e, pid, img_path, w, h))

        if e["scan_kind"] == "pdf_page":
            sref = f"{r['scan_path_rel']}#page={pn}"
        else:
            sref = f"{r['scan_path_rel']}/{e['scan_loc'].name}"

        manifest_rows.append(
            {
                "page_id": pid,
                "issue_id": r["issue_id"],
                "title_id": r["title_id"],
                "issue_number": r["issue_number"],
                "date_julian": r["date_julian"],
                "date_gregorian": r["date_gregorian"],
                "page_number": str(pn),
                "is_consec_pair": "true" if e["is_consec_pair"] else "false",
                "image_filename": img_name,
                "image_width": str(w),
                "image_height": str(h),
                "tier1_item_count": str(len(e["tier1_items"])),
                "region_count": "0",
                "verified": "false",
                "source_scan_ref": sref,
            }
        )

    # Identify verified pages to preserve untouched
    verified_pages: dict[str, list[dict[str, Any]]] = {}
    for _, pid, _, _, _ in staged_info:
        pxml = bench_dir / "page_xml" / f"{pid}.page.xml"
        if pxml.is_file():
            meta, existing_regs = tier2_io.read_page_xml(pxml)
            if meta.get("verified"):
                verified_pages[pid] = existing_regs

    # Pre-annotate unverified pages via v2 Layout + Crop OCR + Text-Overlap Matching
    unverified_info = [
        item for item in staged_info if item[1] not in verified_pages
    ]
    print(
        f"Step 3: Running v2 Layout + Crop OCR on {len(unverified_info)} unverified page(s) "
        f"(preserving {len(verified_pages)} verified page(s))..."
    )
    cache_path = bench_dir / ".tier2_cache.json"
    cache: dict[str, Any] = (
        json.loads(cache_path.read_text(encoding="utf-8")) if cache_path.exists() else {}
    )
    crop_cache_path = bench_dir / ".tier2_crop_cache.json"
    crop_cache: dict[str, str] = (
        json.loads(crop_cache_path.read_text(encoding="utf-8"))
        if crop_cache_path.exists()
        else {}
    )
    cache_lock = asyncio.Lock()
    crop_cache_lock = asyncio.Lock()
    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)
    crop_sem = asyncio.Semaphore(MAX_CROP_CONCURRENT_API_CALLS)
    crop_dirty = [0]
    client = genai.Client(api_key=api_key)

    tasks = [
        preannotate_page(
            client,
            cache,
            cache_path,
            cache_lock,
            sem,
            crop_cache,
            crop_cache_path,
            crop_cache_lock,
            crop_sem,
            crop_dirty,
            e,
            img_path,
            w,
            h,
            titles_map,
        )
        for (e, pid, img_path, w, h) in unverified_info
    ]
    results = await asyncio.gather(*tasks)

    if crop_dirty[0] > 0:
        tmp = crop_cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(crop_cache, ensure_ascii=False), encoding="utf-8")
        tmp.replace(crop_cache_path)

    regions_by_page: dict[str, list[dict[str, Any]]] = dict(verified_pages)
    for (_, pid, _, _, _), regs in zip(unverified_info, results):
        regions_by_page[pid] = regs

    links = link_cross_page_continuations(entries, regions_by_page)
    print(f"Auto-linked {links} cross-page continuation pair(s).")

    # Write sample_manifest.tsv, PAGE XMLs (unverified only), previews, regions.tsv, coco_layout.json
    manifest_path = bench_dir / "sample_manifest.tsv"
    with manifest_path.open("w", encoding="utf-8", newline="") as f:
        w_csv = csv.DictWriter(f, fieldnames=tier2_io.MANIFEST_COLS, delimiter="\t")
        w_csv.writeheader()
        for mr in manifest_rows:
            w_csv.writerow(mr)

    for (e, pid, img_path, w, h) in staged_info:
        if pid in verified_pages:
            continue
        regs = regions_by_page[pid]
        tier2_io.write_page_xml(
            bench_dir / "page_xml" / f"{pid}.page.xml",
            page_id=pid,
            image_filename=f"{pid}.jpg",
            width=w,
            height=h,
            regions=regs,
            verified=False,
        )
        tier2_io.draw_preview(
            img_path,
            bench_dir / "previews" / f"{pid}_preview.jpg",
            regs,
        )

    n_pages, n_regs = tier2_io.rebuild_exports_from_page_xmls(bench_dir)
    print(f"TIER 2 READY: {n_pages} pages | {n_regs} regions -> {bench_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    args = parser.parse_args()
    asyncio.run(run_build(args.processed, args.bench))


if __name__ == "__main__":
    main()
