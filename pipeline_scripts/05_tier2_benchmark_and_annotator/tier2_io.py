#!/usr/bin/env python3
"""
tier2_io.py
===========
Shared PAGE XML (2019-07-15), visual QA preview, regions.tsv, and COCO JSON
utilities used by both `build_tier2_benchmark.py` and `run_annotator.py`.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape, quoteattr as xml_quoteattr

from PIL import Image, ImageDraw, ImageFont

PAGE_XML_NS = "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"
SCHEMA_LOC = (
    f"{PAGE_XML_NS} "
    "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15/pagecontent.xsd"
)

CATEGORIES = [
    "article",
    "masthead",
    "telegram",
    "advertisement",
    "obituary",
    "chronicle",
    "service",
    "illustration",
]
CAT_TO_ID = {name: idx + 1 for idx, name in enumerate(CATEGORIES)}

CATEGORY_COLORS: dict[str, tuple[int, int, int]] = {
    "article": (37, 99, 235),       # blue
    "masthead": (147, 51, 234),     # purple
    "telegram": (13, 148, 136),     # teal
    "advertisement": (234, 88, 12), # orange
    "obituary": (75, 85, 99),       # slate gray
    "chronicle": (22, 163, 74),     # green
    "service": (146, 64, 14),       # brown
    "illustration": (219, 39, 119), # magenta
}

ILLEGAL_XML_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")

MANIFEST_COLS = [
    "page_id",
    "issue_id",
    "title_id",
    "issue_number",
    "date_julian",
    "date_gregorian",
    "page_number",
    "is_consec_pair",
    "image_filename",
    "image_width",
    "image_height",
    "tier1_item_count",
    "region_count",
    "verified",
    "source_scan_ref",
]

REGION_COLS = [
    "region_id",
    "page_id",
    "issue_id",
    "title_id",
    "page_number",
    "reading_order",
    "item_id",
    "part_index",
    "item_type",
    "continuation_status",
    "article_group_id",
    "x",
    "y",
    "w",
    "h",
    "polygon",
    "image_filename",
    "verified",
    "text_chars",
]


def clean_xml_str(s: Any) -> str:
    return ILLEGAL_XML_RE.sub("", "" if s is None else str(s))


def sanitize_custom_val(s: Any) -> str:
    # Avoid braces/semicolons breaking PAGE XML custom attribute key {val;} syntax
    txt = clean_xml_str(s).replace("{", "(").replace("}", ")").replace(";", ",")
    return txt.strip()


def parse_custom_attr(custom_str: str) -> dict[str, str]:
    out: dict[str, str] = {}
    if not custom_str:
        return out
    for m in re.finditer(r"(\w+)\s*\{([^}]*)\}", custom_str):
        key = m.group(1)
        body = m.group(2).strip()
        # Extract key:value pairs inside braces if single-field, else store whole
        m_kv = re.match(r"^(?:index|type|value):(.*)$", body)
        out[key] = m_kv.group(1).rstrip(";").strip() if m_kv else body.rstrip(";").strip()
    return out


def clamp_box(
    x: int, y: int, w: int, h: int, img_w: int, img_h: int
) -> tuple[int, int, int, int]:
    x1 = max(0, min(int(round(x)), img_w - 1))
    y1 = max(0, min(int(round(y)), img_h - 1))
    x2 = max(x1 + 1, min(int(round(x + w)), img_w))
    y2 = max(y1 + 1, min(int(round(y + h)), img_h))
    return x1, y1, x2 - x1, y2 - y1


def box_to_polygon(x: int, y: int, w: int, h: int) -> str:
    x2 = x + w
    y2 = y + h
    return f"{x},{y} {x2},{y} {x2},{y2} {x},{y2}"


def polygon_to_bbox(points_str: str) -> tuple[int, int, int, int]:
    xs, ys = [], []
    for tok in points_str.strip().split():
        if "," in tok:
            px, py = tok.split(",", 1)
            xs.append(int(float(px)))
            ys.append(int(float(py)))
    if not xs:
        return 0, 0, 10, 10
    x1, x2 = min(xs), max(xs)
    y1, y2 = min(ys), max(ys)
    return x1, y1, max(1, x2 - x1), max(1, y2 - y1)


def write_page_xml(
    xml_path: Path,
    page_id: str,
    image_filename: str,
    width: int,
    height: int,
    regions: list[dict[str, Any]],
    verified: bool = False,
    created_iso: str | None = None,
) -> None:
    now_iso = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    created = created_iso or now_iso
    sorted_regs = sorted(regions, key=lambda r: (int(r.get("reading_order", 9999)), r.get("region_id", "")))

    # Re-index reading_order sequentially 1..N and ensure region_id exists
    for idx, reg in enumerate(sorted_regs, start=1):
        reg["reading_order"] = idx
        if not reg.get("region_id"):
            reg["region_id"] = f"{page_id}-r{idx:03d}"
        x, y, w, h = clamp_box(
            int(reg["x"]), int(reg["y"]), int(reg["w"]), int(reg["h"]), width, height
        )
        reg["x"], reg["y"], reg["w"], reg["h"] = x, y, w, h
        reg["polygon"] = box_to_polygon(x, y, w, h)

    ver_str = "true" if verified else "false"
    lines: list[str] = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        f'<PcGts xmlns={xml_quoteattr(PAGE_XML_NS)} '
        f'xmlns:xsi={xml_quoteattr(XSI_NS)} '
        f'xsi:schemaLocation={xml_quoteattr(SCHEMA_LOC)}>',
        "  <Metadata>",
        "    <Creator>KyivPress1917-Tier2-Pipeline</Creator>",
        f"    <Created>{xml_escape(created)}</Created>",
        f"    <LastChange>{xml_escape(now_iso)}</LastChange>",
        f"    <Comments>page_id={xml_escape(page_id)}; verified={ver_str}</Comments>",
        "  </Metadata>",
        f'  <Page imageFilename={xml_quoteattr(image_filename)} imageWidth={xml_quoteattr(str(width))} imageHeight={xml_quoteattr(str(height))}>',
    ]

    if sorted_regs:
        lines.append("    <ReadingOrder>")
        lines.append('      <OrderedGroup id="ro_main" caption="Regions reading order">')
        for idx, reg in enumerate(sorted_regs):
            lines.append(
                f'        <RegionRefIndexed index="{idx}" regionRef={xml_quoteattr(reg["region_id"])}/>'
            )
        lines.append("      </OrderedGroup>")
        lines.append("    </ReadingOrder>")

    for idx, reg in enumerate(sorted_regs):
        itype = reg.get("item_type", "article")
        if itype not in CAT_TO_ID:
            itype = "article"
        item_id = sanitize_custom_val(reg.get("item_id", ""))
        grp_id = sanitize_custom_val(reg.get("article_group_id", ""))
        part_idx = int(reg.get("part_index", 1) or 1)
        cont = sanitize_custom_val(reg.get("continuation_status", "standalone") or "standalone")

        custom_str = (
            f"readingOrder {{index:{idx};}} "
            f"structure {{type:{itype};}} "
            f"item_id {{value:{item_id};}} "
            f"part_index {{value:{part_idx};}} "
            f"continuation {{value:{cont};}} "
            f"article_group_id {{value:{grp_id};}}"
        )
        unicode_txt = clean_xml_str(reg.get("text", ""))

        lines.append(
            f'    <TextRegion id={xml_quoteattr(reg["region_id"])} '
            f'type={xml_quoteattr(itype)} '
            f'custom={xml_quoteattr(custom_str)}>'
        )
        lines.append(f'      <Coords points={xml_quoteattr(reg["polygon"])}/>')
        lines.append("      <TextEquiv>")
        lines.append(f"        <Unicode>{xml_escape(unicode_txt)}</Unicode>")
        lines.append("      </TextEquiv>")
        lines.append("    </TextRegion>")

    lines.append("  </Page>")
    lines.append("</PcGts>")

    xml_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = xml_path.with_suffix(".tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    tmp.replace(xml_path)


def read_page_xml(xml_path: Path) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    tree = ET.parse(xml_path)
    root = tree.getroot()
    ns = {"p": PAGE_XML_NS}

    meta_el = root.find("p:Metadata", ns)
    created = ""
    comments = ""
    if meta_el is not None:
        c_el = meta_el.find("p:Created", ns)
        cm_el = meta_el.find("p:Comments", ns)
        created = (c_el.text or "").strip() if c_el is not None else ""
        comments = (cm_el.text or "").strip() if cm_el is not None else ""

    verified = "verified=true" in comments.lower()
    m_pid = re.search(r"page_id=([^;\s]+)", comments)
    page_el = root.find("p:Page", ns)
    if page_el is None:
        raise ValueError(f"Missing <Page> element in {xml_path}")

    image_filename = page_el.attrib.get("imageFilename", "")
    page_id = m_pid.group(1) if m_pid else xml_path.stem.replace(".page", "")
    width = int(page_el.attrib.get("imageWidth", "0"))
    height = int(page_el.attrib.get("imageHeight", "0"))

    regions: list[dict[str, Any]] = []
    for seq, tr in enumerate(page_el.findall("p:TextRegion", ns), start=1):
        rid = tr.attrib.get("id", f"{page_id}-r{seq:03d}")
        custom = parse_custom_attr(tr.attrib.get("custom", ""))
        ro = int(custom.get("readingOrder", str(seq - 1))) + 1
        itype = tr.attrib.get("type") or custom.get("structure") or "article"
        item_id = custom.get("item_id", "")
        part_idx = int(custom.get("part_index", "1") or "1")
        cont = custom.get("continuation", "standalone") or "standalone"
        grp_id = custom.get("article_group_id", "")

        coords_el = tr.find("p:Coords", ns)
        pts = coords_el.attrib.get("points", "") if coords_el is not None else ""
        x, y, w, h = polygon_to_bbox(pts)

        uni_el = tr.find("p:TextEquiv/p:Unicode", ns)
        txt = uni_el.text if (uni_el is not None and uni_el.text is not None) else ""

        regions.append(
            {
                "region_id": rid,
                "reading_order": ro,
                "item_id": item_id,
                "part_index": part_idx,
                "item_type": itype if itype in CAT_TO_ID else "article",
                "continuation_status": cont,
                "article_group_id": grp_id,
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "polygon": pts or box_to_polygon(x, y, w, h),
                "text": txt,
            }
        )

    regions.sort(key=lambda r: (r["reading_order"], r["region_id"]))
    return (
        {
            "page_id": page_id,
            "image_filename": image_filename,
            "width": width,
            "height": height,
            "verified": verified,
            "created": created,
        },
        regions,
    )


def draw_preview(
    image_path: Path,
    preview_path: Path,
    regions: list[dict[str, Any]],
    max_long_edge: int = 1400,
) -> None:
    im = Image.open(image_path).convert("RGBA")
    orig_w, orig_h = im.size
    scale = min(1.0, max_long_edge / max(orig_w, orig_h))
    if scale < 1.0:
        new_size = (max(1, int(orig_w * scale)), max(1, int(orig_h * scale)))
        im = im.resize(new_size, Image.Resampling.LANCZOS)

    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    try:
        font = ImageFont.load_default()
    except Exception:
        font = None

    for reg in sorted(regions, key=lambda r: int(r.get("reading_order", 0))):
        itype = reg.get("item_type", "article")
        rgb = CATEGORY_COLORS.get(itype, (37, 99, 235))
        x1 = int(reg["x"] * scale)
        y1 = int(reg["y"] * scale)
        x2 = int((reg["x"] + reg["w"]) * scale)
        y2 = int((reg["y"] + reg["h"]) * scale)

        draw.rectangle([x1, y1, x2, y2], fill=rgb + (36,), outline=rgb + (235,), width=3)

        short_item = ""
        if reg.get("item_id"):
            short_item = reg["item_id"].split("-")[-1]
        label = f"#{reg['reading_order']} {itype[:4]}"
        if short_item:
            label += f" ({short_item})"
        if reg.get("continuation_status") not in ("", "standalone", None):
            label += "*"

        tw = len(label) * 7 + 8
        th = 16
        ly1 = max(0, y1)
        draw.rectangle([x1, ly1, min(im.width, x1 + tw), min(im.height, ly1 + th)], fill=rgb + (220,))
        draw.text((x1 + 4, ly1 + 2), label, fill=(255, 255, 255, 255), font=font)

    combined = Image.alpha_composite(im, overlay).convert("RGB")
    preview_path.parent.mkdir(parents=True, exist_ok=True)
    combined.save(preview_path, format="JPEG", quality=88)


def rebuild_exports_from_page_xmls(bench_dir: Path) -> tuple[int, int]:
    """
    Re-reads `sample_manifest.tsv` and all `page_xml/*.page.xml`, updates
    manifest `verified` + `region_count`, and writes `regions.tsv` + `coco_layout.json`.
    """
    manifest_path = bench_dir / "sample_manifest.tsv"
    manifest_rows = list(
        csv.DictReader(manifest_path.open(encoding="utf-8"), delimiter="\t")
    )

    region_rows: list[dict[str, Any]] = []
    coco_images: list[dict[str, Any]] = []
    coco_annotations: list[dict[str, Any]] = []
    ann_id = 1

    for img_idx, mrow in enumerate(manifest_rows, start=1):
        pid = mrow["page_id"]
        pxml_path = bench_dir / "page_xml" / f"{pid}.page.xml"
        if not pxml_path.exists():
            continue
        meta, regs = read_page_xml(pxml_path)
        mrow["verified"] = "true" if meta["verified"] else "false"
        mrow["region_count"] = str(len(regs))

        coco_images.append(
            {
                "id": img_idx,
                "file_name": meta["image_filename"],
                "page_id": pid,
                "issue_id": mrow["issue_id"],
                "title_id": mrow["title_id"],
                "width": meta["width"],
                "height": meta["height"],
                "verified": meta["verified"],
            }
        )

        for reg in regs:
            region_rows.append(
                {
                    "region_id": reg["region_id"],
                    "page_id": pid,
                    "issue_id": mrow["issue_id"],
                    "title_id": mrow["title_id"],
                    "page_number": mrow["page_number"],
                    "reading_order": reg["reading_order"],
                    "item_id": reg["item_id"],
                    "part_index": reg["part_index"],
                    "item_type": reg["item_type"],
                    "continuation_status": reg["continuation_status"],
                    "article_group_id": reg["article_group_id"],
                    "x": reg["x"],
                    "y": reg["y"],
                    "w": reg["w"],
                    "h": reg["h"],
                    "polygon": reg["polygon"],
                    "image_filename": meta["image_filename"],
                    "verified": "true" if meta["verified"] else "false",
                    "text_chars": len(reg["text"]),
                }
            )
            cat_id = CAT_TO_ID.get(reg["item_type"], 1)
            coco_annotations.append(
                {
                    "id": ann_id,
                    "image_id": img_idx,
                    "category_id": cat_id,
                    "bbox": [reg["x"], reg["y"], reg["w"], reg["h"]],
                    "area": reg["w"] * reg["h"],
                    "iscrowd": 0,
                    "attributes": {
                        "region_id": reg["region_id"],
                        "item_id": reg["item_id"],
                        "reading_order": reg["reading_order"],
                        "part_index": reg["part_index"],
                        "continuation_status": reg["continuation_status"],
                        "article_group_id": reg["article_group_id"],
                    },
                }
            )
            ann_id += 1

    # Write updated sample_manifest.tsv
    tmp_m = manifest_path.with_suffix(".tmp")
    with tmp_m.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_COLS, delimiter="\t")
        w.writeheader()
        for r in manifest_rows:
            w.writerow(r)
    tmp_m.replace(manifest_path)

    # Write regions.tsv
    reg_path = bench_dir / "regions.tsv"
    tmp_r = reg_path.with_suffix(".tmp")
    with tmp_r.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REGION_COLS, delimiter="\t")
        w.writeheader()
        for r in region_rows:
            w.writerow(r)
    tmp_r.replace(reg_path)

    # Write coco_layout.json
    coco_obj = {
        "info": {
            "description": "1917 Kyiv Press Corpus — Tier 2 Layout & Ground-Truth Benchmark (49 pages)",
            "version": "1.0",
            "year": 1917,
        },
        "categories": [
            {"id": idx + 1, "name": name, "supercategory": "newspaper_layout"}
            for idx, name in enumerate(CATEGORIES)
        ],
        "images": coco_images,
        "annotations": coco_annotations,
    }
    coco_path = bench_dir / "coco_layout.json"
    tmp_c = coco_path.with_suffix(".tmp")
    tmp_c.write_text(json.dumps(coco_obj, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp_c.replace(coco_path)

    return len(manifest_rows), len(region_rows)


# =============================================================================
# CROP PREPARATION & TEXT-OVERLAP ITEM MATCHING
# =============================================================================

_MATCH_WORD_RE = re.compile(r"[^\W\d_]{3,}", re.UNICODE)

_ARCHAIC_TRANS = str.maketrans({
    "ё": "е",
    "ѣ": "е",
    "і": "и",
    "ї": "и",
    "є": "е",
    "ѳ": "ф",
    "ѵ": "и",
    "ґ": "г",
})


def normalize_for_matching(text: str) -> str:
    """Normalize diplomatic pre-reform and modernized Russian/Ukrainian tokens symmetrically for ID matching."""
    t = re.sub(r"-\s*\r?\n\s*", "", text or "")
    t = t.lower().translate(_ARCHAIC_TRANS)
    t = re.sub(r"(?<=[а-яеифг])ъ\b", "", t)
    t = re.sub(r"\b(?!благо\b)([а-я]{3,})аго\b", r"\1ого", t)
    t = re.sub(r"\b([а-я]{3,})яго\b", r"\1его", t)
    t = re.sub(r"\b([а-я]{2,})ыя\b", r"\1ые", t)
    t = re.sub(r"\bея\b", "ее", t)
    return t


def _match_tokens(text: str) -> tuple[list[str], set[str], set[tuple[str, str, str]]]:
    t = normalize_for_matching(text)
    seq = _MATCH_WORD_RE.findall(t)
    wset = set(seq)
    shingles = {tuple(seq[i : i + 3]) for i in range(max(0, len(seq) - 2))}
    return seq, wset, shingles


def strip_markdown_syntax(text: str) -> str:
    """Strip Markdown decorators (#, **, *, >, ---) from PAGE XML ground-truth text."""
    t = clean_xml_str(text or "")
    t = re.sub(r"(?m)^\s*#{1,6}\s+", "", t)
    t = re.sub(r"(?m)^>\s?", "", t)
    t = re.sub(r"(?m)^\s*(?:---|\*\*\*|___)\s*$", "", t)
    for _ in range(2):
        t = re.sub(r"\*\*([^\s*\n](?:[^*\n]*?[^\s*\n])?)\*\*", r"\1", t)
        t = re.sub(r"\*\*([^\s*\n][^*\n]*\n[^*\n]*[^\s*\n])\*\*", r"\1", t)
    t = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"\1", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def make_crop_jpeg_bytes(
    img_path: Path, x: int, y: int, w: int, h: int
) -> bytes:
    with Image.open(img_path) as im:
        im = im.convert("RGB")
        iw, ih = im.size
        cx, cy, cw, ch = clamp_box(x - 4, y - 4, w + 8, h + 8, iw, ih)
        crop = im.crop((cx, cy, cx + cw, cy + ch))
        if min(crop.size) < 90:
            scale = min(2.0, 2800.0 / max(1, max(crop.size)))
            crop = crop.resize(
                (max(1, int(crop.width * scale)), max(1, int(crop.height * scale))),
                Image.Resampling.LANCZOS,
            )
        long_edge = max(crop.size)
        if long_edge < 1200:
            scale = min(1.5, 2048.0 / max(1, long_edge))
            crop = crop.resize(
                (max(1, int(crop.width * scale)), max(1, int(crop.height * scale))),
                Image.Resampling.LANCZOS,
            )
        elif long_edge > 2048:
            scale = 2048.0 / long_edge
            crop = crop.resize(
                (max(1, int(crop.width * scale)), max(1, int(crop.height * scale))),
                Image.Resampling.LANCZOS,
            )
        buf = io.BytesIO()
        crop.save(buf, format="JPEG", quality=92)
        return buf.getvalue()


def crop_ocr_prompt(title_id: str) -> str:
    if title_id in ("N03", "N04", "N05"):
        return (
            "Transcribe ONLY the printed text visible inside this 1917 Ukrainian newspaper crop in STRICT DIPLOMATIC 1917 ORTHOGRAPHY exactly as printed on the page. "
            "Preserve authentic 1917 Ukrainian spelling, orthography, vocabulary, and punctuation (including і, ї, є, ґ, apostrophes, soft signs, and any pre-reform letters ѣ, і, ѳ, word-final ъ when printed in Russian quotations or headers). "
            "Do NOT modernize spelling or grammar. Rejoin syllabic end-of-line word-wrap hyphens within continuous prose paragraphs. "
            "Preserve headlines, dates, prices, and numbers faithfully. Use [нрзб] only for genuinely illegible words. "
            "Output PLAIN TEXT ONLY (no Markdown #, **, *, >, horizontal rules, commentary, or code fences)."
        )
    return (
        "Transcribe ONLY the printed text visible inside this 1917 Russian newspaper crop in STRICT DIPLOMATIC PRE-REFORM ORTHOGRAPHY exactly as printed on the page. "
        "Preserve all pre-reform letters and endings faithfully: keep ѣ/Ѣ (yat), і/І (decimal i), ѳ/Ѳ (fita), ѵ/Ѵ (izhitsa), word-final and medial ъ, and historical endings (-аго/-яго, -ыя/-ія, ея, -ыхъ/-ихъ, без-/раз-/чрез-). "
        "Do NOT modernize spelling. Rejoin syllabic end-of-line word-wrap hyphens within continuous prose paragraphs. "
        "Preserve headlines, dates, prices, punctuation, and numbers faithfully. Use [нрзб] only for genuinely illegible words. "
        "Output PLAIN TEXT ONLY (no Markdown #, **, *, >, horizontal rules, commentary, or code fences)."
    )


def auto_match_regions_to_tier1(
    regions: list[dict[str, Any]],
    tier1_items: list[dict[str, str]],
) -> tuple[list[dict[str, Any]], int]:
    """
    Match each region's transcribed text against the page's Tier-1 XML items
    using word + 3-gram shingle overlap, assigning `item_id` and `part_index`.
    """
    if not tier1_items:
        return regions, 0

    item_feats = []
    for it in tier1_items:
        seq, wset, sh3 = _match_tokens(it.get("text", ""))
        item_feats.append((it["item_id"], wset, sh3))

    matched_count = 0
    for reg in sorted(regions, key=lambda r: int(r.get("reading_order", 0))):
        if reg.get("item_type") == "illustration":
            reg["item_id"] = ""
            reg["part_index"] = 1
            continue

        bseq, bw, bsh = _match_tokens(reg.get("text", ""))
        if len(bw) < 3:
            reg["item_id"] = ""
            reg["part_index"] = 1
            continue

        if reg.get("item_type") == "advertisement":
            # Multi-item containment match for grouped advertisement blocks
            pos_map: dict[str, int] = {}
            for idx_tok, tok in enumerate(bseq):
                if tok not in pos_map:
                    pos_map[tok] = idx_tok

            hits: list[tuple[int, float, str]] = []
            best_fallback = (0.0, "")
            for iid, iw, ish in item_feats:
                if not iw:
                    continue
                w_cont = len(iw & bw) / max(1, len(iw))
                s_cont = (len(ish & bsh) / len(ish)) if ish else 0.0
                if w_cont > best_fallback[0]:
                    best_fallback = (w_cont, iid)
                if w_cont >= 0.45 or s_cont >= 0.25:
                    first_pos = min((pos_map[t] for t in (iw & bw) if t in pos_map), default=999999)
                    hits.append((first_pos, -w_cont, iid))

            if hits:
                hits.sort()
                reg["item_id"] = ",".join(h[2] for h in hits)
                matched_count += 1
            elif best_fallback[0] >= 0.35:
                reg["item_id"] = best_fallback[1]
                matched_count += 1
            else:
                reg["item_id"] = ""
            reg["part_index"] = 1
        else:
            best_score = 0.0
            best_iid = ""
            for iid, iw, ish in item_feats:
                if not iw:
                    continue
                w_ov = len(bw & iw) / max(1, min(len(bw), len(iw)))
                if ish and bsh:
                    s_ov = len(bsh & ish) / max(1, min(len(bsh), len(ish)))
                else:
                    s_ov = w_ov
                score = 0.60 * w_ov + 0.40 * s_ov
                if score > best_score:
                    best_score = score
                    best_iid = iid

            if best_score >= 0.35:
                reg["item_id"] = best_iid
                matched_count += 1
            else:
                reg["item_id"] = ""

    # Assign sequential part_index for multi-column editorial items
    part_seen: dict[str, int] = defaultdict(int)
    for reg in sorted(regions, key=lambda r: int(r.get("reading_order", 0))):
        iid = reg.get("item_id", "")
        if iid and reg.get("item_type") != "advertisement" and "," not in iid:
            part_seen[iid] += 1
            reg["part_index"] = part_seen[iid]
        else:
            reg["part_index"] = 1

    return regions, matched_count
