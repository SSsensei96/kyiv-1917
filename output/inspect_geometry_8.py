#!/usr/bin/env python3
"""Non-destructive inspection of the 8 high-priority geometry shifts in output/geometry_priorities.tsv."""

import csv
import xml.etree.ElementTree as ET
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(r"./Desktop\Articles on AI data processing")
OUT = ROOT / "output"
BENCH = ROOT / "Scans and Transcription" / "processed" / "tier2_benchmark"
CUR_XML = BENCH / "page_xml"
PRE_XML = BENCH / "page_xml_prefill_snapshot_2026-12-05"
IMG_DIR = BENCH / "images"
CROP_DIR = OUT / "geometry_8_crops"
CROP_DIR.mkdir(parents=True, exist_ok=True)


def load_page_regions(xml_path: Path) -> dict:
    if not xml_path.exists():
        return {}
    tree = ET.parse(xml_path)
    root = tree.getroot()
    ns = {"p": "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"}
    out = {}
    for tr in root.findall(".//p:TextRegion", ns):
        rid = tr.attrib.get("id", "")
        uc = tr.find(".//p:TextEquiv/p:Unicode", ns)
        txt = (uc.text or "").strip() if uc is not None else ""
        out[rid] = txt
    return out


rows = []
with (OUT / "geometry_priorities.tsv").open("r", encoding="utf-8-sig") as f:
    for r in csv.DictReader(f, delimiter="\t"):
        if r["review"] in ("Review first", "Check correspondence"):
            rows.append(r)

print(f"Found {len(rows)} priority geometry rows.")

md = [
    "# Inspection Report: 8 High-Priority Geometry Discrepancies",
    "",
    "Non-destructive diagnostic comparing `page_xml_prefill_snapshot_2026-12-05/` (blue solid box) against frozen `page_xml/` (red dashed/solid box) for all 8 regions flagged `Review first` or `Check correspondence` in `output/geometry_priorities.tsv`. No frozen benchmark files were modified.",
    "",
    "| # | Current Region | Prefill Region | Review Flag | Old W×H | New W×H | Max Shift | IoU | Area Ratio | Ref Words | Crop Visual |",
    "|---:|---|---|---|---|---|---:|---:|---:|---:|---|",
]

details = []

for idx, r in enumerate(rows, 1):
    cur_rid = r["current_region"]
    pre_rid = r["prefill_region"]
    page_id = cur_rid.rsplit("-r", 1)[0]
    ox, oy, ow, oh = int(r["old_x"]), int(r["old_y"]), int(r["old_w"]), int(r["old_h"])
    nx, ny, nw, nh = int(r["new_x"]), int(r["new_y"]), int(r["new_w"]), int(r["new_h"])

    cur_regs = load_page_regions(CUR_XML / f"{page_id}.page.xml")
    pre_regs = load_page_regions(PRE_XML / f"{page_id}.page.xml")
    cur_txt = cur_regs.get(cur_rid, "")
    pre_txt = pre_regs.get(pre_rid, "")
    words = len(cur_txt.split())

    # Render annotated crop around union of old & new boxes
    img_path = IMG_DIR / f"{page_id}.jpg"
    crop_name = f"G{idx:02d}_{cur_rid}.jpg"
    if img_path.exists():
        with Image.open(img_path) as im:
            im = im.convert("RGB")
            W, H = im.size
            # If old and new are far apart (case 1: 1516px apart), draw on full-width strip
            x0 = max(0, min(ox, nx) - 40)
            y0 = max(0, min(oy, ny) - 40)
            x1 = min(W, max(ox + ow, nx + nw) + 40)
            y1 = min(H, max(oy + oh, ny + nh) + 40)
            crop = im.crop((x0, y0, x1, y1))
            draw = ImageDraw.Draw(crop)
            # Old box in blue
            draw.rectangle([ox - x0, oy - y0, ox + ow - x0, oy + oh - y0], outline=(29, 78, 216), width=4)
            # New box in crimson
            draw.rectangle([nx - x0, ny - y0, nx + nw - x0, ny + nh - y0], outline=(185, 28, 28), width=4)
            crop.save(CROP_DIR / crop_name, quality=88)

    # Heuristic triage note
    if cur_rid != pre_rid:
        note = "Different region IDs with identical short text (likely symmetric masthead/price/date element on opposite side of page). Verify visually whether text actually belongs to new box."
    elif nh > oh + 30 or nw > ow + 30:
        note = f"Box **expanded** (`{ow}×{oh}` → `{nw}×{nh}`, area `{float(r['area_ratio']):.2f}×`) while keeping identical pre-fill text — **HIGH RISK of omitted lines/words** (like Sample #28)."
    elif nh < oh - 30 or nw < ow - 30:
        note = f"Box **shrunk** (`{ow}×{oh}` → `{nw}×{nh}`, area `{float(r['area_ratio']):.2f}×`) while keeping identical pre-fill text — **RISK of extra/neighbor-column text** retained from larger pre-fill box."
    else:
        note = "Moderate shift; verify edges visually."

    md.append(
        f"| {idx} | `{cur_rid}` | `{pre_rid}` | {r['review']} | {ow}×{oh} | {nw}×{nh} | {r['max_edge_shift_px']} px | {r['iou']} | {r['area_ratio']} | {words} | `geometry_8_crops/{crop_name}` |"
    )

    head_s = " ".join(cur_txt.split())[:180]
    tail_s = " ".join(cur_txt.split())[-180:] if len(cur_txt) > 200 else ""
    details.append(f"### {idx}. `{cur_rid}` (Page `{page_id}`, {r['review']})")
    details.append(f"- **Geometry:** Old `{ox},{oy} {ow}×{oh}` (blue) → New `{nx},{ny} {nw}×{nh}` (red) | `IoU={r['iou']}`, `area_ratio={r['area_ratio']}`, `max_edge_shift={r['max_edge_shift_px']} px`")
    details.append(f"- **Diagnosis:** {note}")
    details.append(f"- **Current frozen text ({words} words, start):** `{head_s}`")
    if tail_s:
        details.append(f"- **Current frozen text (end):** `...{tail_s}`")
    details.append(f"- **Visual crop:** `output/geometry_8_crops/{crop_name}`")
    details.append("")

md.append("")
md.append("## Detailed Case-by-Case Breakdown")
md.append("")
md.extend(details)

report_path = OUT / "geometry_8_priority_report.md"
report_path.write_text("\n".join(md), encoding="utf-8")
print("Wrote:", report_path)
