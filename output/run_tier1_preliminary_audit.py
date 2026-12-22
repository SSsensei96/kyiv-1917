#!/usr/bin/env python3
"""Track B: Automated preliminary triage audit over the 140 bidirectional passages in Tier1_audit_sample.tsv.

Strictly read-only on corpus/benchmark files. Automated signals are triage aids only
and remain strictly separate from human validation judgments.
"""

import csv
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from rapidfuzz import fuzz

ROOT = Path(r"./Desktop\Articles on AI data processing")
OUT = ROOT / "output"
PROC = ROOT / "Scans and Transcription" / "processed"
BENCH = PROC / "tier2_benchmark"
PAGE_NS = {"p": "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"}

UK_PERIOD_PAIRS = [
    (r"кляс", r"клас"),
    (r"соціял", r"соціал"),
    (r"катедр", r"кафедр"),
    (r"\bинш", r"\bінш"),
    (r"\bріжн", r"\bрізн"),
    (r"людност", r"людност[іи]"),
    (r"сьвят", r"свят"),
    (r"орґан", r"орган"),
]


def load_page_regions(page_id: str, cache: dict) -> dict:
    if page_id in cache:
        return cache[page_id]
    p = BENCH / "page_xml" / f"{page_id}.page.xml"
    res = {}
    if p.exists():
        root = ET.parse(p).getroot()
        for tr in root.findall(".//p:TextRegion", PAGE_NS):
            rid = tr.attrib.get("id", "")
            uc = tr.find(".//p:TextEquiv/p:Unicode", PAGE_NS)
            res[rid] = (uc.text or "").strip() if uc is not None else ""
    cache[page_id] = res
    return res


def load_issue_items(title: str, issue_id: str, cache: dict) -> dict:
    if issue_id in cache:
        return cache[issue_id]
    p = PROC / "xml" / title / f"{issue_id}.xml"
    res = {}
    if p.exists():
        root = ET.parse(p).getroot()
        for it in root.findall(".//item"):
            iid = it.attrib.get("id", "")
            parts = []
            for ch in it:
                tag = ch.tag.split("}")[-1]
                # Explicitly exclude <diplomatic_text> to avoid double-counting
                if tag in ("head", "p"):
                    txt = "".join(ch.itertext()).strip()
                    if txt:
                        parts.append(txt)
            res[iid] = {
                "type": it.attrib.get("type", ""),
                "text": "\n".join(parts),
            }
    cache[issue_id] = res
    return res


def orth_normalize_for_triage(text: str, lang: str) -> str:
    s = text.lower()
    s = re.sub(r"-\s*\n\s*", "", s)
    s = s.replace("ё", "е").replace("ѳ", "ф").replace("ѵ", "и")
    if lang == "uk":
        s = s.replace("ѣ", "і")
    else:
        s = s.replace("ѣ", "е").replace("і", "и")
    # Drop word-final hard sign
    s = re.sub(r"ъ\b", "", s)
    s = re.sub(r"[\"'«»„“”`—–\-|]+", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def token_set(s: str) -> Counter:
    return Counter(re.findall(r"[а-яіїєґa-z0-9]+", s))


def main():
    regions_meta = {}
    with (BENCH / "regions.tsv").open("r", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            regions_meta[r["region_id"]] = r

    sample_rows = []
    with (OUT / "Tier1_audit_sample.tsv").open("r", encoding="utf-8-sig") as f:
        sample_rows = list(csv.DictReader(f, delimiter="\t"))

    page_cache, issue_cache = {}, {}
    out_rows = []
    flag_counts = Counter()
    prio_counts = Counter()

    for idx, row in enumerate(sample_rows, 1):
        direction = row["direction"]
        title = row["title"]
        lang = "uk" if title in ("N03", "N04", "N05") else "ru"
        page_id = row["page_id"]
        issue_id = page_id.rsplit("-p", 1)[0]
        rids = [x.strip() for x in (row["region_ids"] or "").split(",") if x.strip()]
        iids = [x.strip() for x in (row["item_ids"] or "").split(",") if x.strip()]

        p_regs = load_page_regions(page_id, page_cache)
        i_items = load_issue_items(title, issue_id, issue_cache)

        dip_parts = [p_regs.get(r, "") for r in rids if p_regs.get(r, "")]
        dip_text = "\n\n".join(dip_parts).strip()
        t1_parts = [i_items[i]["text"] for i in iids if i in i_items and i_items[i]["text"]]
        t1_text = "\n\n".join(t1_parts).strip()

        r_genres = sorted({regions_meta[r]["item_type"] for r in rids if r in regions_meta})
        i_genres = sorted({i_items[i]["type"] for i in iids if i in i_items})

        dip_w = len(dip_text.split())
        t1_w = len(t1_text.split())
        flags = []

        if not rids or not iids:
            flags.append("missing_link")
        if len(r_genres) > 1:
            flags.append("multi_genre_regions")
        if r_genres and i_genres and set(r_genres) != set(i_genres):
            flags.append("genre_mismatch")

        ratio = 0.0
        partial = 0.0
        bow_dip_in_t1 = 0.0
        bow_t1_in_dip = 0.0
        missing_nums = []
        added_nums = []

        if dip_text and t1_text:
            dn = orth_normalize_for_triage(dip_text, lang)
            tn = orth_normalize_for_triage(t1_text, lang)
            ratio = round(fuzz.ratio(dn, tn), 1)
            partial = round(fuzz.partial_ratio(dn, tn), 1)

            dt = token_set(dn)
            tt = token_set(tn)
            inter = sum((dt & tt).values())
            bow_dip_in_t1 = round(100.0 * inter / max(1, sum(dt.values())), 1)
            bow_t1_in_dip = round(100.0 * inter / max(1, sum(tt.values())), 1)

            # Numerical checks
            d_nums = Counter(re.findall(r"\b\d+\b", dip_text))
            t_nums = Counter(re.findall(r"\b\d+\b", t1_text))
            missing_nums = sorted((d_nums - t_nums).elements())
            added_nums = sorted((t_nums - d_nums).elements())

            if bow_dip_in_t1 < 80.0 and partial < 85.0:
                flags.append("possible_omission_or_bad_link")
            elif dip_w > 0 and t1_w / dip_w < 0.72:
                flags.append("possible_omission")
            if dip_w > 0 and t1_w / dip_w > 1.35 and len(rids) == 1:
                flags.append("t1_longer_than_region")
            if missing_nums:
                flags.append("missing_numbers")
            if added_nums and len(rids) == 1 and t1_w <= dip_w * 1.25:
                flags.append("added_numbers")

            if lang == "uk":
                dl = dip_text.lower()
                tl = t1_text.lower()
                for old_p, mod_p in UK_PERIOD_PAIRS:
                    if re.search(old_p, dl) and not re.search(old_p, tl) and re.search(mod_p, tl):
                        flags.append("uk_period_modernized")
                        break
        elif dip_text and not t1_text:
            flags.append("no_tier1_text")
        elif t1_text and not dip_text:
            flags.append("no_dip_region_text")

        if any(f in flags for f in ("missing_link", "possible_omission_or_bad_link", "no_tier1_text", "no_dip_region_text", "uk_period_modernized")):
            prio = "HIGH"
        elif any(f in flags for f in ("possible_omission", "missing_numbers", "added_numbers", "multi_genre_regions")):
            prio = "MEDIUM"
        else:
            prio = "LOW"

        prio_counts[prio] += 1
        for fl in flags:
            flag_counts[fl] += 1

        out_rows.append({
            "audit_id": f"T1-{idx:03d}",
            "direction": direction,
            "title": title,
            "lang": lang,
            "page_id": page_id,
            "region_ids": ",".join(rids),
            "item_ids": ",".join(iids),
            "scan_filename": row["scan_filename"],
            "dip_words": dip_w,
            "t1_words": t1_w,
            "human_genres": ",".join(r_genres),
            "t1_genres": ",".join(i_genres),
            "norm_ratio": ratio,
            "norm_partial": partial,
            "bow_dip_in_t1": bow_dip_in_t1,
            "bow_t1_in_dip": bow_t1_in_dip,
            "missing_nums": ",".join(missing_nums[:12]),
            "added_nums": ",".join(added_nums[:12]),
            "auto_flags": ";".join(flags),
            "auto_priority": prio,
        })

    tsv_out = OUT / "tier1_preliminary_audit.tsv"
    with tsv_out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0].keys()), delimiter="\t")
        w.writeheader()
        w.writerows(out_rows)

    linked_both = [r for r in out_rows if r["dip_words"] > 0 and r["t1_words"] > 0]
    med_bow = sorted(r["bow_dip_in_t1"] for r in linked_both)[len(linked_both)//2] if linked_both else 0
    mean_bow = sum(r["bow_dip_in_t1"] for r in linked_both) / max(1, len(linked_both))
    high_sim = sum(1 for r in linked_both if r["bow_dip_in_t1"] >= 90.0 or r["norm_partial"] >= 90.0)

    md = [
        "# Automated Preliminary Tier-1 Audit Summary (Track B)",
        "",
        "> **Triage Only — Not Human Validation.** These automated signals prioritize passages for human inspection in `run_tier1_audit_ui.py` and remain strictly separate from human validation judgments.",
        "",
        f"- **Sample Evaluated:** `140` bidirectional passages (`70` `region_to_item` + `70` `item_to_scan`; `20` per newspaper) from `output/Tier1_audit_sample.tsv`.",
        f"- **Pairs With Both Diplomatic & Tier-1 Text:** `{len(linked_both)} / 140` (`{140 - len(linked_both)}` unlinked or ad-only regions without diplomatic text).",
        f"- **Automated Containment (on linked pairs):** Mean BoW recall of diplomatic tokens inside Tier-1 = **`{mean_bow:.1f}%`** (median **`{med_bow:.1f}%`**); **`{high_sim}/{len(linked_both)}`** (`{100*high_sim/max(1,len(linked_both)):.1f}%`) reach `≥90%` BoW recall or partial similarity.",
        "",
        "## Triage Priority Distribution",
        f"- **HIGH:** `{prio_counts['HIGH']}`",
        f"- **MEDIUM:** `{prio_counts['MEDIUM']}`",
        f"- **LOW:** `{prio_counts['LOW']}`",
        "",
        "## Automated Flag Counts (Non-Exclusive)",
        "",
        "| Flag | Count | Meaning |",
        "|---|---:|---|",
    ]
    meanings = {
        "missing_link": "No existing region↔item link (high priority for omission/addition check)",
        "possible_omission_or_bad_link": "Both BoW recall <80% and partial similarity <85%",
        "possible_omission": "Tier-1 word count <72% of diplomatic reference",
        "t1_longer_than_region": "Tier-1 item >1.35× single region (often multi-region article continuation)",
        "missing_numbers": "One or more numeric tokens in diplomatic text absent from Tier-1",
        "added_numbers": "One or more numeric tokens in Tier-1 absent from single diplomatic region",
        "uk_period_modernized": "1917 Ukrainian period stem replaced by modern standard stem in Tier-1",
        "genre_mismatch": "Tier-1 regex genre differs from human-verified Tier-2 genre",
        "multi_genre_regions": "Single Tier-1 item linked to regions with conflicting human genres",
        "no_tier1_text": "Diplomatic region has no linked Tier-1 text",
        "no_dip_region_text": "Tier-1 item has no linked diplomatic text (unlinked or ad region)",
    }
    for fl, cnt in flag_counts.most_common():
        md.append(f"| `{fl}` | {cnt} | {meanings.get(fl, '')} |")

    md.append("")
    md.append("## Output Files")
    md.append("- Full per-passage triage table: `output/tier1_preliminary_audit.tsv`")
    md.append("- Interactive human audit tool: `output/run_tier1_audit_ui.py`")

    summary_out = OUT / "tier1_preliminary_audit_summary.md"
    summary_out.write_text("\n".join(md), encoding="utf-8")
    print(f"Wrote {tsv_out.name} and {summary_out.name}")
    print("Priorities:", dict(prio_counts))
    print("Flags:", dict(flag_counts))
    print(f"Linked pairs: {len(linked_both)}, mean BoW: {mean_bow:.1f}%, median: {med_bow:.1f}%, >=90%: {high_sim}/{len(linked_both)}")


if __name__ == "__main__":
    main()
