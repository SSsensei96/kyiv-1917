#!/usr/bin/env python3
"""Track A: Local browser validation UI for the 140-passage Tier-1 normalized audit.

Serves on http://127.0.0.1:8772 (use --open to launch default browser).
Strictly non-destructive: reads frozen Tier-2 PAGE XML, Tier-1 XML, scan images,
Tier1_audit_sample.tsv, and tier1_preliminary_audit.tsv; writes human verdicts
only to output/tier1_human_audit_decisions.json and output/tier1_human_audit_report.md.
"""

import argparse
import csv
import difflib
import html
import io
import json
import re
import threading
import webbrowser
import xml.etree.ElementTree as ET
from collections import Counter
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs
from PIL import Image, ImageDraw

ROOT = Path(r"./Desktop\Articles on AI data processing")
OUT = ROOT / "output"
PROC = ROOT / "Scans and Transcription" / "processed"
BENCH = PROC / "tier2_benchmark"
PAGE_NS = {"p": "http://schema.primaresearch.org/PAGE/gts/pagecontent/2019-07-15"}

DECISIONS_PATH = OUT / "tier1_human_audit_decisions.json"
REPORT_PATH = OUT / "tier1_human_audit_report.md"
LOCK = threading.Lock()

ERROR_TYPES = [
    ("omission", "Omission (missing text)"),
    ("addition", "Addition (unsupported text)"),
    ("incorrect_normalization", "Incorrect normalization / uk modernization"),
    ("entity_corruption", "Named-entity corruption"),
    ("numerical_error", "Numerical / date / price error"),
    ("reading_order_error", "Reading-order error"),
    ("segmentation_error", "Segmentation / merged-items error"),
]

LINK_STATUSES = [
    ("correct", "Correct link"),
    ("partially_correct", "Partially correct (split/merged)"),
    ("incorrect", "Incorrect link"),
    ("uncertain", "Uncertain"),
    ("unlinked_missing_in_t1", "Unlinked — omitted in Tier-1"),
    ("unlinked_other", "Unlinked — valid (ad/header/extra)"),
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
            coords = tr.find("./p:Coords", PAGE_NS)
            pts = coords.attrib.get("points", "") if coords is not None else ""
            res[rid] = {
                "text": (uc.text or "").strip() if uc is not None else "",
                "points": pts,
            }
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


def parse_bbox(points_str: str):
    xs, ys = [], []
    for pair in points_str.split():
        if "," in pair:
            x, y = pair.split(",", 1)
            xs.append(int(float(x)))
            ys.append(int(float(y)))
    if not xs:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def build_word_diff_html(dip_text: str, t1_text: str):
    if not dip_text or not t1_text:
        return html.escape(dip_text or "(no diplomatic region text)"), html.escape(t1_text or "(no Tier-1 item text)")
    a = dip_text.split()
    b = t1_text.split()
    sm = difflib.SequenceMatcher(None, [w.lower() for w in a], [w.lower() for w in b], autojunk=False)
    left_parts, right_parts = [], []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        l_seg = html.escape(" ".join(a[i1:i2]))
        r_seg = html.escape(" ".join(b[j1:j2]))
        if tag == "equal":
            left_parts.append(l_seg)
            right_parts.append(r_seg)
        elif tag == "replace":
            left_parts.append(f'<mark class="diff-rep">{l_seg}</mark>')
            right_parts.append(f'<mark class="diff-rep">{r_seg}</mark>')
        elif tag == "delete":
            left_parts.append(f'<mark class="diff-del">{l_seg}</mark>')
        elif tag == "insert":
            right_parts.append(f'<mark class="diff-ins">{r_seg}</mark>')
    return " ".join(left_parts), " ".join(right_parts)


def load_dataset():
    triage = {}
    triage_path = OUT / "tier1_preliminary_audit.tsv"
    if triage_path.exists():
        with triage_path.open("r", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                triage[r["audit_id"]] = r

    # Build (page_id, item_id) -> ordered list of sibling region_ids from regions.tsv
    siblings_by_item = {}
    with (BENCH / "regions.tsv").open("r", encoding="utf-8-sig") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            pid = r["page_id"]
            rid = r["region_id"]
            order_num = int(r.get("reading_order") or 9999)
            for iid in (r.get("item_id") or "").split(","):
                iid = iid.strip()
                if iid:
                    siblings_by_item.setdefault((pid, iid), []).append((order_num, rid))
    for k in siblings_by_item:
        siblings_by_item[k] = [rid for _, rid in sorted(siblings_by_item[k])]

    page_cache, issue_cache = {}, {}
    records = []
    with (OUT / "Tier1_audit_sample.tsv").open("r", encoding="utf-8-sig") as f:
        for idx, row in enumerate(csv.DictReader(f, delimiter="\t"), 1):
            aid = f"T1-{idx:03d}"
            title = row["title"]
            page_id = row["page_id"]
            issue_id = page_id.rsplit("-p", 1)[0]
            rids = [x.strip() for x in (row["region_ids"] or "").split(",") if x.strip()]
            iids = [x.strip() for x in (row["item_ids"] or "").split(",") if x.strip()]

            # Collect all sibling regions on the same page sharing any linked item_id
            sib_rids = []
            for iid in iids:
                for sr in siblings_by_item.get((page_id, iid), []):
                    if sr not in sib_rids:
                        sib_rids.append(sr)
            for r in rids:
                if r not in sib_rids:
                    sib_rids.append(r)

            p_regs = load_page_regions(page_id, page_cache)
            i_items = load_issue_items(title, issue_id, issue_cache)

            dip_text = "\n\n".join(p_regs[r]["text"] for r in rids if r in p_regs and p_regs[r]["text"])
            full_dip_text = "\n\n".join(p_regs[r]["text"] for r in sib_rids if r in p_regs and p_regs[r]["text"])
            t1_text = "\n\n".join(i_items[i]["text"] for i in iids if i in i_items and i_items[i]["text"])
            bboxes = [parse_bbox(p_regs[r]["points"]) for r in rids if r in p_regs]
            bboxes = [b for b in bboxes if b is not None]
            sib_bboxes = [parse_bbox(p_regs[r]["points"]) for r in sib_rids if r not in rids and r in p_regs]
            sib_bboxes = [b for b in sib_bboxes if b is not None]

            dip_html, t1_html = build_word_diff_html(dip_text, t1_text)
            if len(sib_rids) > len(rids):
                full_dip_html, full_t1_html = build_word_diff_html(full_dip_text, t1_text)
            else:
                full_dip_html, full_t1_html = dip_html, t1_html
            tr = triage.get(aid, {})

            records.append({
                "audit_id": aid,
                "index": idx,
                "direction": row["direction"],
                "title": title,
                "page_id": page_id,
                "region_ids": rids,
                "sibling_region_ids": sib_rids,
                "item_ids": iids,
                "scan_filename": row["scan_filename"],
                "bboxes": bboxes,
                "sib_bboxes": sib_bboxes,
                "dip_text": dip_text,
                "t1_text": t1_text,
                "dip_html": dip_html,
                "t1_html": t1_html,
                "full_dip_html": full_dip_html,
                "full_t1_html": full_t1_html,
                "auto_priority": tr.get("auto_priority", "LOW"),
                "auto_flags": tr.get("auto_flags", ""),
                "bow_dip_in_t1": tr.get("bow_dip_in_t1", ""),
                "missing_nums": tr.get("missing_nums", ""),
                "added_nums": tr.get("added_nums", ""),
                "human_genres": tr.get("human_genres", ""),
                "t1_genres": tr.get("t1_genres", ""),
            })
    return records


def load_decisions() -> dict:
    if DECISIONS_PATH.exists():
        return json.loads(DECISIONS_PATH.read_text(encoding="utf-8"))
    return {"created_utc": datetime.now(timezone.utc).isoformat(), "decisions": {}}


def save_decisions(data: dict):
    data["updated_utc"] = datetime.now(timezone.utc).isoformat()
    tmp = DECISIONS_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(DECISIONS_PATH)


def write_summary_report(records: list, decisions_obj: dict):
    decs = decisions_obj.get("decisions", {})
    n_done = len(decs)
    link_counts = Counter()
    err_counts = Counter()
    clean_count = 0
    for r in records:
        d = decs.get(r["audit_id"])
        if not d:
            continue
        link_counts[d.get("link_status", "")] += 1
        errs = d.get("errors", [])
        if not errs:
            clean_count += 1
        for e in errs:
            err_counts[e] += 1

    lines = [
        "# Tier-1 Normalized Layer Human Validation Report",
        "",
        f"- **Updated (UTC):** `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%SZ')}`",
        f"- **Progress:** **`{n_done} / {len(records)}`** passages reviewed (`{100*n_done/max(1,len(records)):.1f}%`)",
        f"- **Passages with zero content errors:** `{clean_count} / {max(1, n_done)}` (`{100*clean_count/max(1,n_done):.1f}%`)",
        "",
        "## Error Category Counts (Human Verdicts)",
        "| Error Category | Passages Flagged | Rate (of Reviewed) |",
        "|---|---:|---:|",
    ]
    for code, label in ERROR_TYPES:
        c = err_counts[code]
        lines.append(f"| {label} (`{code}`) | {c} | {100*c/max(1,n_done):.1f}% |")
    lines += [
        "",
        "## Region ↔ Item Link Audit Counts",
        "| Link Status | Count | Rate |",
        "|---|---:|---:|",
    ]
    for code, label in LINK_STATUSES:
        c = link_counts[code]
        lines.append(f"| {label} (`{code}`) | {c} | {100*c/max(1,n_done):.1f}% |")
    REPORT_PATH.write_text("\n".join(lines), encoding="utf-8")


HTML_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Tier-1 Normalized Corpus Audit (140 Passages)</title>
<style>
  * { box-sizing: border-box; }
  body { margin: 0; font-family: 'Segoe UI', Arial, sans-serif; background: #0f172a; color: #e2e8f0; height: 100vh; display: flex; flex-direction: column; }
  header { background: #1e293b; border-bottom: 1px solid #334155; padding: 8px 14px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
  header h1 { font-size: 14px; margin: 0; color: #f8fafc; }
  .pill { background: #334155; padding: 3px 8px; border-radius: 99px; font-size: 12px; }
  .pill.high { background: #7f1d1d; color: #fecaca; }
  .pill.med { background: #78350f; color: #fde68a; }
  .pill.low { background: #14532d; color: #bbf7d0; }
  select, button { background: #334155; color: #f8fafc; border: 1px solid #475569; border-radius: 5px; padding: 5px 9px; font-size: 12px; cursor: pointer; }
  button.primary { background: #0f766e; border-color: #14b8a6; font-weight: 600; }
  button.primary:hover { background: #115e59; }
  main { flex: 1; display: grid; grid-template-columns: 36% 38% 26%; min-height: 0; }
  .pane { border-right: 1px solid #334155; overflow: auto; padding: 10px; display: flex; flex-direction: column; gap: 8px; }
  .pane:last-child { border-right: none; }
  .card { background: #1e293b; border: 1px solid #334155; border-radius: 6px; padding: 10px; }
  .card h3 { margin: 0 0 6px 0; font-size: 12px; text-transform: uppercase; letter-spacing: 0.5px; color: #94a3b8; }
  .text-box { font-family: Georgia, serif; font-size: 13.5px; line-height: 1.55; white-space: pre-wrap; color: #f1f5f9; max-height: 36vh; overflow: auto; background: #0f172a; padding: 9px; border-radius: 4px; border: 1px solid #334155; }
  mark.diff-rep { background: #713f12; color: #fef08a; padding: 0 2px; border-radius: 2px; }
  mark.diff-del { background: #7f1d1d; color: #fecaca; padding: 0 2px; border-radius: 2px; }
  mark.diff-ins { background: #14532d; color: #bbf7d0; padding: 0 2px; border-radius: 2px; }
  .scan-wrap { flex: 1; overflow: auto; background: #020617; border-radius: 5px; text-align: center; padding: 6px; }
  .scan-wrap img { max-width: 100%; height: auto; border: 1px solid #334155; }
  label.chk { display: flex; align-items: center; gap: 7px; font-size: 12.5px; margin: 4px 0; cursor: pointer; }
  textarea { width: 100%; min-height: 68px; background: #0f172a; color: #f1f5f9; border: 1px solid #475569; border-radius: 4px; padding: 6px; font-family: inherit; font-size: 12.5px; }
  .meta-line { font-size: 11.5px; color: #94a3b8; }
  .meta-line code { color: #38bdf8; }
</style>
</head>
<body>
<header>
  <h1>Tier-1 Normalized Audit (140 Passages)</h1>
  <span id="progress" class="pill">0 / 140</span>
  <select id="filterSel">
    <option value="all">All (140)</option>
    <option value="pending">Pending only</option>
    <option value="HIGH">HIGH triage priority</option>
    <option value="MEDIUM">MEDIUM triage priority</option>
    <option value="missing_link">Missing link (23)</option>
    <option value="region_to_item">Direction: region → item (70)</option>
    <option value="item_to_scan">Direction: item → scan (70)</option>
  </select>
  <button id="prevBtn">← Prev</button>
  <select id="itemSel"></select>
  <button id="nextBtn">Next →</button>
  <button id="reportBtn">Refresh MD Report</button>
  <span id="statusMsg" class="meta-line"></span>
</header>
<main>
  <div class="pane">
    <div style="display:flex;gap:6px;align-items:center;">
      <button id="cropModeBtn" class="primary">Region Crop</button>
      <button id="fullModeBtn">Full Page Overlay</button>
      <span id="scanInfo" class="meta-line"></span>
    </div>
    <div class="scan-wrap"><img id="scanImg" alt="Archival scan"/></div>
  </div>
  <div class="pane">
    <div class="card">
      <h3>Passage Metadata &amp; Automated Triage (Not a Verdict)</h3>
      <div id="metaBox" class="meta-line"></div>
    </div>
    <div class="card">
      <div style="display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:6px;">
        <h3 style="margin:0;">Human-Verified Diplomatic Reference (PAGE XML)</h3>
        <button id="sibToggleBtn" style="display:none;padding:3px 8px;font-size:11px;"></button>
      </div>
      <div id="dipBox" class="text-box"></div>
    </div>
    <div class="card">
      <h3>Final Normalized Tier-1 Text (processed/xml/)</h3>
      <div id="t1Box" class="text-box"></div>
    </div>
  </div>
  <div class="pane">
    <div class="card">
      <h3>1. Region ↔ Item Link Status</h3>
      <select id="linkStatus" style="width:100%;margin-top:4px;"></select>
    </div>
    <div class="card">
      <h3>2. Content &amp; Editorial Error Flags</h3>
      <div id="errList"></div>
      <button id="cleanBtn" style="margin-top:6px;width:100%;">✓ Mark Clean (No Errors)</button>
    </div>
    <div class="card">
      <h3>3. Notes</h3>
      <textarea id="notesBox" placeholder="Optional observations (e.g., dropped line, wrong name, merged articles)..."></textarea>
    </div>
    <button id="saveNextBtn" class="primary" style="padding:10px;font-size:13px;">Save &amp; Next (Ctrl+Enter)</button>
  </div>
</main>
<script>
const ERROR_TYPES = __ERROR_TYPES__;
const LINK_STATUSES = __LINK_STATUSES__;
let RECORDS = [];
let DECISIONS = {};
let FILTERED = [];
let CUR = 0;
let IMG_MODE = "crop";
let USE_SIBLINGS = true;

const lsSel = document.getElementById("linkStatus");
LINK_STATUSES.forEach(([k, v]) => { const o = document.createElement("option"); o.value = k; o.textContent = v; lsSel.appendChild(o); });

const errList = document.getElementById("errList");
ERROR_TYPES.forEach(([k, v]) => {
  const lbl = document.createElement("label"); lbl.className = "chk";
  lbl.innerHTML = `<input type="checkbox" value="${k}"/> <span>${v}</span>`;
  errList.appendChild(lbl);
});

async function init() {
  const r = await fetch("/api/state");
  const d = await r.json();
  RECORDS = d.records;
  DECISIONS = d.decisions || {};
  applyFilter();
}

function applyFilter() {
  const f = document.getElementById("filterSel").value;
  FILTERED = RECORDS.filter(r => {
    if (f === "all") return true;
    if (f === "pending") return !DECISIONS[r.audit_id];
    if (f === "HIGH" || f === "MEDIUM") return r.auto_priority === f;
    if (f === "missing_link") return (r.auto_flags || "").includes("missing_link");
    if (f === "region_to_item" || f === "item_to_scan") return r.direction === f;
    return true;
  });
  const sel = document.getElementById("itemSel");
  sel.innerHTML = "";
  FILTERED.forEach((r, i) => {
    const done = DECISIONS[r.audit_id] ? "✓ " : "";
    const o = document.createElement("option");
    o.value = i;
    o.textContent = `${done}${r.audit_id} [${r.title} · ${r.auto_priority}]`;
    sel.appendChild(o);
  });
  CUR = 0;
  updateProgress();
  renderCurrent();
}

function updateProgress() {
  const n = Object.keys(DECISIONS).length;
  document.getElementById("progress").textContent = `${n} / ${RECORDS.length} reviewed`;
}

function renderCurrent() {
  if (!FILTERED.length) {
    document.getElementById("metaBox").textContent = "No items in this filter.";
    return;
  }
  const r = FILTERED[CUR];
  document.getElementById("itemSel").value = CUR;
  const prCls = r.auto_priority === "HIGH" ? "high" : (r.auto_priority === "MEDIUM" ? "med" : "low");
  const hasSibs = (r.sibling_region_ids || []).length > (r.region_ids || []).length;
  const sibBtn = document.getElementById("sibToggleBtn");
  if (hasSibs) {
    sibBtn.style.display = "inline-block";
    sibBtn.className = USE_SIBLINGS ? "primary" : "";
    sibBtn.textContent = USE_SIBLINGS
      ? `Showing All ${r.sibling_region_ids.length} Sibling Boxes (click for single box)`
      : `Single Box Only (click to combine all ${r.sibling_region_ids.length} sibling boxes)`;
  } else {
    sibBtn.style.display = "none";
  }
  document.getElementById("metaBox").innerHTML = `
    <div><b>${r.audit_id}</b> · Direction: <code>${r.direction}</code> · <span class="pill ${prCls}">${r.auto_priority}</span></div>
    <div>Page: <code>${r.page_id}</code> · Sampled: <code>${r.region_ids.join(", ") || "(none)"}</code> ${hasSibs ? "· All siblings: <code>" + r.sibling_region_ids.join(", ") + "</code>" : ""} · Items: <code>${r.item_ids.join(", ") || "(none)"}</code></div>
    <div>Genres (human vs T1): <code>${r.human_genres || "-"}</code> vs <code>${r.t1_genres || "-"}</code> · BoW recall: <b>${r.bow_dip_in_t1 || "-"}%</b></div>
    <div>Triage flags: <code>${r.auto_flags || "none"}</code> ${r.missing_nums ? "· Missing nums: <code>" + r.missing_nums + "</code>" : ""}</div>
  `;
  document.getElementById("dipBox").innerHTML = (hasSibs && USE_SIBLINGS) ? r.full_dip_html : r.dip_html;
  document.getElementById("t1Box").innerHTML = (hasSibs && USE_SIBLINGS) ? r.full_t1_html : r.t1_html;
  document.getElementById("scanInfo").textContent = r.scan_filename + (hasSibs ? " (Red=sampled, Blue=sibling cols)" : "");
  document.getElementById("scanImg").src = `/api/image?audit_id=${encodeURIComponent(r.audit_id)}&mode=${IMG_MODE}`;

  const dec = DECISIONS[r.audit_id] || null;
  lsSel.value = dec ? dec.link_status : (r.region_ids.length && r.item_ids.length ? "correct" : "unlinked_missing_in_t1");
  const errs = new Set(dec ? dec.errors : []);
  errList.querySelectorAll("input[type=checkbox]").forEach(cb => cb.checked = errs.has(cb.value));
  document.getElementById("notesBox").value = dec ? (dec.notes || "") : "";
}

async function saveCurrent(advance) {
  if (!FILTERED.length) return;
  const r = FILTERED[CUR];
  const errs = Array.from(errList.querySelectorAll("input[type=checkbox]:checked")).map(cb => cb.value);
  const payload = {
    audit_id: r.audit_id,
    link_status: lsSel.value,
    errors: errs,
    notes: document.getElementById("notesBox").value.trim(),
  };
  const resp = await fetch("/api/save", { method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload) });
  const data = await resp.json();
  DECISIONS[r.audit_id] = data.saved;
  updateProgress();
  document.getElementById("statusMsg").textContent = `Saved ${r.audit_id}`;
  if (advance && CUR < FILTERED.length - 1) { CUR++; renderCurrent(); }
}

document.getElementById("filterSel").onchange = applyFilter;
document.getElementById("itemSel").onchange = e => { CUR = parseInt(e.target.value, 10); renderCurrent(); };
document.getElementById("prevBtn").onclick = () => { if (CUR > 0) { CUR--; renderCurrent(); } };
document.getElementById("nextBtn").onclick = () => { if (CUR < FILTERED.length - 1) { CUR++; renderCurrent(); } };
document.getElementById("cropModeBtn").onclick = () => { IMG_MODE = "crop"; renderCurrent(); };
document.getElementById("fullModeBtn").onclick = () => { IMG_MODE = "full"; renderCurrent(); };
document.getElementById("sibToggleBtn").onclick = () => { USE_SIBLINGS = !USE_SIBLINGS; renderCurrent(); };
document.getElementById("cleanBtn").onclick = () => { errList.querySelectorAll("input").forEach(cb => cb.checked = false); };
document.getElementById("saveNextBtn").onclick = () => saveCurrent(true);
document.getElementById("reportBtn").onclick = async () => {
  await fetch("/api/report", { method: "POST" });
  document.getElementById("statusMsg").textContent = "Updated output/tier1_human_audit_report.md";
};
document.addEventListener("keydown", e => {
  if (e.ctrlKey && e.key === "Enter") { e.preventDefault(); saveCurrent(true); }
});
init();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8772)
    ap.add_argument("--open", action="store_true")
    args = ap.parse_args()

    records = load_dataset()
    rec_by_id = {r["audit_id"]: r for r in records}
    decisions_obj = load_decisions()
    html_bytes = (
        HTML_PAGE
        .replace("__ERROR_TYPES__", json.dumps(ERROR_TYPES))
        .replace("__LINK_STATUSES__", json.dumps(LINK_STATUSES))
        .encode("utf-8")
    )

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *a):
            pass

        def send_json(self, obj, code=200):
            b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            u = urlparse(self.path)
            if u.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(html_bytes)))
                self.end_headers()
                self.wfile.write(html_bytes)
            elif u.path == "/api/state":
                with LOCK:
                    self.send_json({"records": records, "decisions": decisions_obj.get("decisions", {})})
            elif u.path == "/api/image":
                qs = parse_qs(u.query)
                aid = (qs.get("audit_id") or [""])[0]
                mode = (qs.get("mode") or ["crop"])[0]
                r = rec_by_id.get(aid)
                if not r:
                    self.send_error(404)
                    return
                img_p = BENCH / "images" / r["scan_filename"]
                if not img_p.exists():
                    self.send_error(404)
                    return
                with Image.open(img_p) as im:
                    im = im.convert("RGB")
                    W, H = im.size
                    draw = ImageDraw.Draw(im)
                    for (x0, y0, x1, y1) in r.get("sib_bboxes", []):
                        draw.rectangle([x0, y0, x1, y1], outline=(37, 99, 235), width=5)
                    for (x0, y0, x1, y1) in r["bboxes"]:
                        draw.rectangle([x0, y0, x1, y1], outline=(220, 38, 38), width=5)
                    if mode == "crop" and r["bboxes"]:
                        cx0 = max(0, min(b[0] for b in r["bboxes"]) - 50)
                        cy0 = max(0, min(b[1] for b in r["bboxes"]) - 50)
                        cx1 = min(W, max(b[2] for b in r["bboxes"]) + 50)
                        cy1 = min(H, max(b[3] for b in r["bboxes"]) + 50)
                        im = im.crop((cx0, cy0, cx1, cy1))
                    elif mode == "full" and W > 1400:
                        im.thumbnail((1400, 2400))
                    buf = io.BytesIO()
                    im.save(buf, format="JPEG", quality=86)
                    data = buf.getvalue()
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_error(404)

        def do_POST(self):
            u = urlparse(self.path)
            n = int(self.headers.get("Content-Length", "0"))
            body = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
            if u.path == "/api/save":
                aid = body["audit_id"]
                rec = {
                    "link_status": body.get("link_status", ""),
                    "errors": body.get("errors", []),
                    "notes": body.get("notes", ""),
                    "saved_utc": datetime.now(timezone.utc).isoformat(),
                }
                with LOCK:
                    decisions_obj.setdefault("decisions", {})[aid] = rec
                    save_decisions(decisions_obj)
                    write_summary_report(records, decisions_obj)
                self.send_json({"ok": True, "saved": rec})
            elif u.path == "/api/report":
                with LOCK:
                    write_summary_report(records, decisions_obj)
                self.send_json({"ok": True})
            else:
                self.send_error(404)

    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"Tier-1 Audit UI running at {url} ({len(records)} passages loaded)")
    if args.open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
