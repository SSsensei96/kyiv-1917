#!/usr/bin/env python3
"""
export_phase3_package.py
========================
Hand the Phase 3 blind pass (Stage A) to a second annotator, then bring the
result back into the pipeline.

  --export   Build a self-contained zip for the second annotator: 35 scan crops,
             35 full-page context images and one offline HTML page (no Python,
             no server). The package carries NO ground-truth or pre-fill text:
             only the sample metadata (ids, title, language, genre) and pixels.
             Word counts (`ref_words`, `ref_chars`) are deliberately left out.

  --import FILE --annotator LABEL [--adjudicator LABEL]
             Validate the returned `blind_raw_transcriptions.tsv` (all 35 sample
             ids, non-empty text) and install it as
             `phase3_blind_check/blind_raw_transcriptions.tsv`, logging its
             SHA-256 and the annotator labels in `phase3_action_log.jsonl`.
             Afterwards run `run_phase3_blind_check.py --open`, lock, adjudicate,
             score; the report's disclosure reads the logged annotator labels.

Reads only `phase3_sample_35_metadata.tsv`, `sample_manifest.tsv` and page images.

Usage:
    python export_phase3_package.py --export
    python export_phase3_package.py --import path/to/blind_raw_transcriptions.tsv --annotator "A2"
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import io
import json
import shutil
import sys
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))
import tier2_io  # noqa: E402

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

TSV_FIELDS = ["sample_idx", "region_id", "title_id", "blind_text"]
CROP_PAD = 24          # identical to run_phase3_blind_check.py /api/image
CONTEXT_MAX_SIDE = 1200
CONTEXT_JPEG_Q = 80


def default_bench() -> Path:
    for cand in (SCRIPT_DIR.parent, SCRIPT_DIR.parents[1] / "Scans and Transcription/processed/tier2_benchmark"):
        if (cand / "sample_manifest.tsv").is_file():
            return cand
    return SCRIPT_DIR.parent


def load_sample(phase3_dir: Path) -> list[dict[str, str]]:
    meta = phase3_dir / "phase3_sample_35_metadata.tsv"
    if not meta.is_file():
        raise SystemExit(f"Sample not initialised: {meta} (run run_phase3_blind_check.py --init-only)")
    return list(csv.DictReader(meta.open(encoding="utf-8"), delimiter="\t"))


def log_event(phase3_dir: Path, event: str, payload: dict) -> None:
    rec = {"timestamp_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "event": event, **payload}
    with (phase3_dir / "phase3_action_log.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def sha256(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def render_images(img_path: Path, x: int, y: int, w: int, h: int) -> tuple[bytes, bytes]:
    with Image.open(img_path) as src:
        im = src.convert("RGB")
    cx, cy, cw, ch = tier2_io.clamp_box(x - CROP_PAD, y - CROP_PAD, w + 2 * CROP_PAD, h + 2 * CROP_PAD, im.width, im.height)
    crop = im.crop((cx, cy, cx + cw, cy + ch))
    ImageDraw.Draw(crop).rectangle([x - cx, y - cy, x - cx + w, y - cy + h], outline=(250, 204, 21), width=3)
    ctx = im.copy()
    ImageDraw.Draw(ctx).rectangle([x, y, x + w, y + h], outline=(250, 204, 21), width=6)
    if max(ctx.size) > CONTEXT_MAX_SIDE:
        sc = CONTEXT_MAX_SIDE / max(ctx.size)
        ctx = ctx.resize((int(ctx.width * sc), int(ctx.height * sc)), Image.Resampling.LANCZOS)
    out = []
    for o, q in ((crop, 92), (ctx, CONTEXT_JPEG_Q)):
        buf = io.BytesIO()
        o.save(buf, format="JPEG", quality=q)
        out.append(buf.getvalue())
    return out[0], out[1]


INSTRUCTIONS_TXT = """PHASE 3 BLIND TRANSCRIPTION - INSTRUCTIONS
==========================================

1. Unzip this folder anywhere. Keep the folders crops/ and context/ next to
   transcribe.html. Open transcribe.html in Chrome, Edge or Firefox.
   No installation or internet connection is needed.

2. For each of the 35 samples, type the text inside the YELLOW box exactly as
   printed:
   - keep the 1917 spelling: ѣ, і, ъ (also word-final), ѳ, ѵ, ї, є, ґ, -аго, -ыя ...
     Use the character buttons above the text field if your keyboard lacks them.
   - do NOT modernise, correct, or "fix" anything; misprints stay as printed.
   - a word broken by a hyphen at the end of a line may be typed either joined
     or with the hyphen and a line break; both are handled.
   - write [нрзб] for a word you genuinely cannot read. Do not guess.
   - "Full page" shows where the box sits on the page; transcribe only the box.

3. Work is saved automatically in this browser. If you change computer or
   browser, use "Export TSV" first and "Import TSV" on the new one.

4. When all 35 are done, press "Export TSV" and send back the downloaded file
   blind_raw_transcriptions.tsv. Please do not edit it in Excel.

Please do not look up these articles elsewhere and do not discuss the text
with anyone who has worked on this benchmark until you have sent the file.

---------------------------------------------------------------------------
ИНСТРУКЦИЯ (кратко): откройте transcribe.html в браузере. Наберите текст из
жёлтой рамки точно как напечатано, в дореформенной орфографии (ѣ, і, ъ ...),
ничего не исправляя. Неразборчивое слово - [нрзб]. Работа сохраняется в
браузере автоматически. В конце нажмите "Export TSV" и пришлите файл
blind_raw_transcriptions.tsv.
"""


HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>Phase 3 Blind Transcription</title>
<style>
 :root{--bg:#0f172a;--panel:#111827;--panel2:#1f2937;--border:#374151;--text:#e5e7eb;--muted:#9ca3af;}
 *{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--text);font-family:system-ui,Segoe UI,sans-serif;height:100vh;display:flex;flex-direction:column}
 header{display:flex;gap:8px;align-items:center;padding:8px 12px;background:var(--panel);border-bottom:1px solid var(--border);flex-wrap:wrap}
 h1{font-size:15px;margin:0 8px 0 0}
 button,select,input{background:var(--panel2);color:var(--text);border:1px solid var(--border);border-radius:6px;padding:5px 10px;font-size:13px;cursor:pointer}
 button.primary{background:#1d4ed8;border-color:#1d4ed8} button.ok{background:#15803d;border-color:#15803d}
 .pill{background:var(--panel2);border:1px solid var(--border);border-radius:999px;padding:3px 10px;font-size:12px}
 main{flex:1;display:grid;grid-template-columns:1fr 440px;min-height:0}
 #imgPane{overflow:auto;padding:12px;background:#020617} #imgPane img{transform-origin:top left;display:block}
 #sidePane{background:var(--panel2);border-left:1px solid var(--border);display:flex;flex-direction:column;overflow-y:auto;padding:12px;gap:10px}
 .char-bar{display:flex;flex-wrap:wrap;gap:4px} .char-btn{font-size:14px;padding:3px 8px;font-family:"Times New Roman",Georgia,serif}
 textarea{width:100%;height:320px;line-height:1.5;font-size:15px;padding:10px;resize:vertical;background:#0b1120;color:var(--text);border:1px solid var(--border);border-radius:6px;font-family:"Times New Roman",Georgia,serif}
 .muted{font-size:12px;color:var(--muted)} #toast{font-size:12px;color:#86efac}
</style></head><body>
<header>
 <h1>Phase 3 Blind Transcription</h1>
 <button id="prevBtn">&larr;</button><select id="sel" style="max-width:300px"></select><button id="nextBtn">&rarr;</button>
 <span id="prog" class="pill"></span>
 <button id="ctxBtn">Full page</button>
 <button id="zOut">-</button><button id="zReset">Reset</button><button id="zIn">+</button>
 <button id="exportBtn" class="ok">Export TSV</button>
 <label class="pill" style="cursor:pointer">Import TSV<input type="file" id="importFile" accept=".tsv,.txt" style="display:none"></label>
 <span id="toast"></span>
</header>
<main>
 <div id="imgPane"><img id="img" alt="scan"></div>
 <div id="sidePane">
  <div id="meta" class="pill" style="align-self:flex-start"></div>
  <div class="muted">Type the text inside the <b style="color:#facc15">yellow box</b> exactly as printed (1917 spelling, no corrections; unreadable word = [нрзб]).</div>
  <div class="char-bar" id="charBar"></div>
  <textarea id="txt" placeholder="Type exactly as printed..."></textarea>
  <div style="display:flex;gap:8px"><button id="saveNext" class="primary">Save &amp; Next (Ctrl+S)</button></div>
  <div class="muted">Saved automatically in this browser. When all are done: <b>Export TSV</b> and send the file back.</div>
 </div>
</main>
<script>
const SAMPLES = __SAMPLES__;
const PKG = "__PKG_ID__";
const KEY = "phase3_blind_" + PKG;
const CHARS = ['ѣ','Ѣ','і','І','ъ','Ъ','ѳ','Ѳ','ѵ','Ѵ','ї','Ї','є','Є','ґ','Ґ','’','«','»','—','[нрзб]'];
let blind = {}; try { blind = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch(e) { blind = {}; }
let idx = 0, zoom = 1.5, full = false;
const $ = id => document.getElementById(id);
function toast(m){ $('toast').textContent = m; setTimeout(()=>{ if($('toast').textContent===m) $('toast').textContent=''; }, 3000); }
function persist(){ try { localStorage.setItem(KEY, JSON.stringify(blind)); } catch(e) { toast('Browser storage unavailable - export often!'); } }
function saveCur(){ blind[SAMPLES[idx].region_id] = $('txt').value; persist(); refresh(); }
CHARS.forEach(c => { const b = document.createElement('button'); b.className='char-btn'; b.textContent=c;
  b.onclick = () => { const t=$('txt'), s=t.selectionStart, e=t.selectionEnd; t.value=t.value.slice(0,s)+c+t.value.slice(e); t.selectionStart=t.selectionEnd=s+c.length; t.focus(); saveCur(); };
  $('charBar').appendChild(b); });
function refresh(){
  const done = SAMPLES.filter(s => (blind[s.region_id]||'').trim()).length;
  $('prog').textContent = done + ' / ' + SAMPLES.length + ' typed';
  $('sel').innerHTML = SAMPLES.map((s,i) => `<option value="${i}" ${i===idx?'selected':''}>${(blind[s.region_id]||'').trim()?'✓':'·'} #${s.sample_idx} ${s.title_id} ${s.item_type}</option>`).join('');
}
function show(i){
  idx = Math.max(0, Math.min(SAMPLES.length-1, i)); const s = SAMPLES[idx];
  $('img').src = (full ? 'context/' : 'crops/') + s.file;
  $('img').style.transform = `scale(${zoom})`;
  $('meta').textContent = `#${s.sample_idx} · ${s.title_id} · ${s.lang === 'uk' ? 'Ukrainian' : 'Russian'} · ${s.item_type}`;
  $('txt').value = blind[s.region_id] || ''; refresh(); $('txt').focus();
}
$('txt').addEventListener('input', () => { blind[SAMPLES[idx].region_id] = $('txt').value; persist(); });
$('txt').addEventListener('blur', refresh);
$('saveNext').onclick = () => { saveCur(); show(idx+1); };
document.addEventListener('keydown', e => { if ((e.ctrlKey||e.metaKey) && e.key.toLowerCase()==='s') { e.preventDefault(); saveCur(); show(idx+1); } });
$('prevBtn').onclick = () => { saveCur(); show(idx-1); }; $('nextBtn').onclick = () => { saveCur(); show(idx+1); };
$('sel').onchange = e => { saveCur(); show(parseInt(e.target.value)); };
$('ctxBtn').onclick = () => { full = !full; $('ctxBtn').textContent = full ? 'Box crop' : 'Full page'; show(idx); };
$('zIn').onclick = () => { zoom = Math.min(4, zoom*1.25); show(idx); }; $('zOut').onclick = () => { zoom = Math.max(0.25, zoom/1.25); show(idx); };
$('zReset').onclick = () => { zoom = 1.5; show(idx); };
function q(v){ v = String(v); return /[\t\n\r"]/.test(v) ? '"' + v.replace(/"/g,'""') + '"' : v; }
$('exportBtn').onclick = () => {
  saveCur();
  const missing = SAMPLES.filter(s => !(blind[s.region_id]||'').trim()).map(s => '#'+s.sample_idx);
  if (missing.length && !confirm(missing.length + ' sample(s) still empty (' + missing.join(', ') + '). Export anyway as a backup?')) return;
  const lines = ['sample_idx\tregion_id\ttitle_id\tblind_text'];
  SAMPLES.forEach(s => lines.push([s.sample_idx, s.region_id, s.title_id, blind[s.region_id]||''].map(q).join('\t')));
  const blob = new Blob([lines.join('\r\n') + '\r\n'], {type:'text/tab-separated-values;charset=utf-8'});
  const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = 'blind_raw_transcriptions.tsv'; a.click();
  toast('Exported.');
};
function parseTSV(t){
  const rows=[]; let row=[], f='', i=0, inq=false;
  while (i < t.length) { const c = t[i];
    if (inq) { if (c === '"') { if (t[i+1] === '"') { f+='"'; i++; } else inq=false; } else f+=c; }
    else if (c === '"' && f === '') inq = true;
    else if (c === '\t') { row.push(f); f=''; }
    else if (c === '\n' || c === '\r') { if (c==='\r' && t[i+1]==='\n') i++; row.push(f); rows.push(row); row=[]; f=''; }
    else f += c;
    i++; }
  if (f !== '' || row.length) { row.push(f); rows.push(row); }
  return rows;
}
$('importFile').onchange = async e => {
  const file = e.target.files[0]; if (!file) return;
  const rows = parseTSV((await file.text()).replace(/^﻿/, ''));
  const h = rows.shift() || []; const ri = h.indexOf('region_id'), bi = h.indexOf('blind_text');
  if (ri < 0 || bi < 0) { toast('Not a blind_raw_transcriptions.tsv file.'); return; }
  const ids = new Set(SAMPLES.map(s => s.region_id)); let n = 0;
  rows.forEach(r => { if (ids.has(r[ri]) && (r[bi]||'').trim()) { blind[r[ri]] = r[bi]; n++; } });
  persist(); show(idx); toast('Imported ' + n + ' transcriptions.');
};
show(0);
</script></body></html>
"""


def do_export(bench: Path, out_dir: Path | None) -> None:
    phase3 = bench / "phase3_blind_check"
    samples = load_sample(phase3)
    if (phase3 / "blind_raw_locked.tsv").is_file():
        raise SystemExit("Blind pass already locked; exporting a new hand-off would mix annotators.")
    raw = phase3 / "blind_raw_transcriptions.tsv"
    if raw.is_file() and any((r.get("blind_text") or "").strip() for r in csv.DictReader(raw.open(encoding="utf-8"), delimiter="\t")):
        print(f"WARNING: {raw.name} already holds typed text. Importing the second annotator's file will be refused "
              "until you move it away; do not mix annotators.")

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d")
    pkg_id = f"phase3_handoff_{stamp}"
    out_dir = (out_dir or phase3 / "handoff").resolve()
    stage = out_dir / pkg_id
    if stage.exists():
        shutil.rmtree(stage)
    (stage / "crops").mkdir(parents=True)
    (stage / "context").mkdir()

    page_data = []
    for s in samples:
        fname = f"S{int(s['sample_idx']):02d}.jpg"
        crop, ctx = render_images(bench / "images" / f"{s['page_id']}.jpg", int(s["x"]), int(s["y"]), int(s["w"]), int(s["h"]))
        (stage / "crops" / fname).write_bytes(crop)
        (stage / "context" / fname).write_bytes(ctx)
        page_data.append({k: s[k] for k in ("sample_idx", "region_id", "title_id", "lang", "item_type")} | {"file": fname})

    page = HTML_TEMPLATE.replace("__SAMPLES__", json.dumps(page_data, ensure_ascii=False)).replace("__PKG_ID__", html.escape(pkg_id))
    (stage / "transcribe.html").write_text(page, encoding="utf-8")
    (stage / "INSTRUCTIONS.txt").write_text(INSTRUCTIONS_TXT, encoding="utf-8")

    # Leak guard: no GT/pre-fill text may appear in the package.
    forbidden = {"ref_words", "ref_chars", "_gt_text", "prefill"}
    if any(f in page for f in forbidden):
        raise SystemExit("Leak guard tripped: package HTML contains a forbidden field.")

    zpath = out_dir / f"{pkg_id}.zip"
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(stage.rglob("*")):
            if p.is_file():
                z.write(p, Path(pkg_id) / p.relative_to(stage))
    log_event(phase3, "handoff_exported", {"package": zpath.name, "sha256": sha256(zpath), "samples": len(samples)})
    print(f"Package: {zpath}  ({zpath.stat().st_size / 1e6:.1f} MB, {len(samples)} samples)")


def do_import(bench: Path, src: Path, annotator: str, adjudicator: str, force: bool) -> None:
    phase3 = bench / "phase3_blind_check"
    samples = load_sample(phase3)
    if (phase3 / "blind_raw_locked.tsv").is_file():
        raise SystemExit("Blind pass already locked; refusing to replace it.")
    text = src.read_text(encoding="utf-8-sig")
    rows = list(csv.DictReader(io.StringIO(text), delimiter="\t"))
    if not rows or set(TSV_FIELDS) - set(rows[0].keys()):
        raise SystemExit(f"{src} lacks columns {TSV_FIELDS}")
    got = {r["region_id"]: r["blind_text"] for r in rows}
    want = {s["region_id"] for s in samples}
    unknown, missing = set(got) - want, sorted(want - set(got))
    empty = sorted(rid for rid in want & set(got) if not (got[rid] or "").strip())
    if unknown or missing or empty:
        raise SystemExit(f"Rejected: {len(unknown)} unknown ids, {len(missing)} missing, {len(empty)} empty.\n"
                         + "\n".join(sorted(unknown) + missing + empty))
    dest = phase3 / "blind_raw_transcriptions.tsv"
    if dest.is_file() and any((r.get("blind_text") or "").strip() for r in csv.DictReader(dest.open(encoding="utf-8"), delimiter="\t")):
        if not force:
            raise SystemExit(f"{dest} already holds typed text. Move it away first (or pass --force to back it up and replace).")
        bak = dest.with_name(f"blind_raw_transcriptions.replaced_{dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.tsv")
        shutil.copy2(dest, bak)
        print(f"Backed up existing file to {bak.name}")
    tmp = dest.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=TSV_FIELDS, delimiter="\t")
        w.writeheader()
        for s in samples:
            w.writerow({"sample_idx": s["sample_idx"], "region_id": s["region_id"], "title_id": s["title_id"],
                        "blind_text": got[s["region_id"]]})
    tmp.replace(dest)
    log_event(phase3, "blind_imported", {"source_file": src.name, "source_sha256": sha256(src),
                                         "installed_sha256": sha256(dest), "blind_annotator": annotator,
                                         "adjudicator": adjudicator, "samples": len(samples)})
    print(f"Installed {len(samples)} blind transcriptions by '{annotator}' -> {dest}")
    print("Next: python run_phase3_blind_check.py --open  -> Lock -> adjudicate -> score")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bench", type=Path, default=default_bench())
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--export", action="store_true")
    g.add_argument("--import", dest="import_file", type=Path)
    ap.add_argument("--out", type=Path, default=None, help="output folder for --export")
    ap.add_argument("--annotator", default=None, help="label of the blind (second) annotator, e.g. initials or 'A2'")
    ap.add_argument("--adjudicator", default="curator", help="who adjudicates the diffs (default: curator)")
    ap.add_argument("--force", action="store_true", help="--import: back up and replace a non-empty existing blind file")
    a = ap.parse_args()
    bench = a.bench.resolve()
    if a.export:
        do_export(bench, a.out)
    else:
        if not a.annotator:
            ap.error("--import needs --annotator")
        do_import(bench, a.import_file.resolve(), a.annotator, a.adjudicator, a.force)


if __name__ == "__main__":
    main()
