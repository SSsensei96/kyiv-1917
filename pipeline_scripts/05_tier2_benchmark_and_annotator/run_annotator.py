#!/usr/bin/env python3
"""
run_annotator.py
================
Option B: Zero-install local browser annotator for Tier 2 (49-page benchmark).
Serves an interactive HTML5 Canvas bounding-box + side-by-side text editor
backed directly by PAGE XML, `sample_manifest.tsv`, `regions.tsv`, and
`coco_layout.json`.

Usage:
    python run_annotator.py --open
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sys
import threading
import urllib.parse
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import sync_regions_to_xml  # noqa: E402
import tier2_io  # noqa: E402

DEFAULT_BENCH_DIR = SCRIPT_DIR.parent
DEFAULT_PROCESSED_DIR = SCRIPT_DIR.parent.parent

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Kyiv 1917 Press — Tier 2 Layout &amp; GT Annotator</title>
<style>
  :root {
    --bg: #0f172a; --panel: #1e293b; --panel2: #162033; --border: #334155;
    --text: #e2e8f0; --muted: #94a3b8; --accent: #3b82f6; --ok: #22c55e; --warn: #f59e0b; --danger: #ef4444;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background: var(--bg); color: var(--text); height: 100vh; display: flex; flex-direction: column; overflow: hidden; }
  header { display: flex; align-items: center; gap: 10px; padding: 8px 14px; background: var(--panel); border-bottom: 1px solid var(--border); flex-wrap: wrap; }
  header h1 { font-size: 14px; margin: 0 8px 0 0; font-weight: 600; color: #f8fafc; white-space: nowrap; }
  select, input, textarea, button { font-family: inherit; font-size: 13px; border-radius: 5px; border: 1px solid var(--border); background: #0f172a; color: var(--text); padding: 5px 8px; }
  button { cursor: pointer; background: #263449; transition: background 0.12s; }
  button:hover { background: #334155; }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fff; font-weight: 600; }
  button.primary:hover { background: #2563eb; }
  button.active { background: #7c3aed; border-color: #7c3aed; color: #fff; }
  button.danger { background: #7f1d1d; border-color: #991b1b; color: #fecaca; }
  button.danger:hover { background: #991b1b; }
  .pill { font-size: 12px; padding: 3px 8px; border-radius: 999px; background: #0f172a; border: 1px solid var(--border); color: var(--muted); }
  .pill.ok { border-color: var(--ok); color: #86efac; }
  label.chk { display: flex; align-items: center; gap: 6px; font-size: 13px; cursor: pointer; background: #0f172a; padding: 4px 10px; border-radius: 5px; border: 1px solid var(--border); }
  #toast { margin-left: auto; font-size: 12px; color: #86efac; font-weight: 500; }

  main { flex: 1; display: grid; grid-template-columns: minmax(0, 1fr) 480px; min-height: 0; }
  #canvasWrap { position: relative; background: #0b1120; overflow: auto; display: flex; align-items: flex-start; justify-content: flex-start; padding: 16px; user-select: none; }
  #scanCanvas { box-shadow: 0 10px 30px rgba(0,0,0,0.6); cursor: crosshair; }

  #sidebar { display: flex; flex-direction: column; background: var(--panel2); border-left: 1px solid var(--border); min-height: 0; min-width: 0; overflow-x: hidden; overflow-y: auto; }
  .section { padding: 10px 12px; border-bottom: 1px solid var(--border); min-width: 0; flex-shrink: 0; }
  .section h2 { font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); margin: 0 0 8px 0; }
  #cropWrap { background: #0b1120; border: 1px solid var(--border); border-radius: 5px; height: 220px; display: block; overflow: auto; padding: 4px; }
  #cropCanvas { display: block; margin: 0 auto; }

  .grid2 { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1fr); gap: 6px; margin-bottom: 6px; }
  .field { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .field label { font-size: 11px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .field select, .field input { width: 100%; min-width: 0; max-width: 100%; overflow: hidden; text-overflow: ellipsis; }
  textarea#regText { width: 100%; height: 170px; resize: vertical; line-height: 1.45; font-size: 13px; padding: 8px; }
  .row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
  .char-bar { display: flex; flex-wrap: wrap; gap: 3px; margin: 4px 0; }
  .char-btn { font-size: 12px; padding: 2px 6px; background: #0f172a; border: 1px solid var(--border); color: #f8fafc; border-radius: 4px; cursor: pointer; font-family: "Times New Roman", Georgia, serif; }
  .char-btn:hover { background: #334155; border-color: var(--accent); }
  #refViewer { display: none; max-height: 150px; overflow: auto; white-space: pre-wrap; font-size: 12px; background: #0b1120; border: 1px solid var(--border); padding: 8px; border-radius: 5px; margin-top: 4px; line-height: 1.4; color: #cbd5e1; }

  #regionList { flex: 1; overflow-y: auto; padding: 6px 8px; min-height: 100px; }
  .reg-item { display: flex; align-items: center; justify-content: space-between; gap: 6px; padding: 6px 8px; border-radius: 5px; margin-bottom: 4px; cursor: pointer; border: 1px solid transparent; background: #0f172a; font-size: 12px; }
  .reg-item:hover { border-color: #475569; }
  .reg-item.sel { border-color: var(--accent); background: #172554; }
  .reg-item.multi { border-color: #38bdf8; background: #0c4a6e; }
  .dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex-shrink: 0; }
  .reg-title { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
</style>
</head>
<body>
<header>
  <h1>Kyiv 1917 Annotator</h1>
  <button id="prevBtn" title="Previous Page">&larr;</button>
  <select id="pageSelect" style="max-width: 300px;"></select>
  <button id="nextBtn" title="Next Page">&rarr;</button>
  <span id="progressPill" class="pill">0 / 49 verified</span>
  <button id="drawBtn" title="Draw New Box (N)">+ Draw Box (N)</button>
  <button id="mergeBtn" title="Merge Shift+Clicked Boxes (M)">Merge Selected (M)</button>
  <button id="mergeAdsBtn" title="Merge Shift+Clicked Boxes as Advertisement">Merge as Ads</button>
  <button id="ocrPageBtn" title="Crop-OCR all non-illustration boxes on this page and auto-match IDs">OCR All Boxes</button>
  <button id="matchIdsBtn" title="Instantly match box texts to Tier-1 Item IDs">Auto-Match IDs</button>
  <button id="zoomOutBtn">-</button>
  <button id="zoomFitBtn">Fit</button>
  <button id="zoom100Btn" title="Native 1:1 pixel zoom">1:1</button>
  <button id="zoomInBtn">+</button>
  <label class="chk"><input type="checkbox" id="verifiedChk"> Mark Page Verified</label>
  <button id="saveBtn" class="primary">Save Page (Ctrl+S)</button>
  <button id="verifyNextBtn" style="background:#15803d; border-color:#16a34a; color:#fff; font-weight:600;" title="Mark this page verified, save, and jump to next unverified page">&check; Verify &amp; Next</button>
  <span id="toast"></span>
</header>

<main>
  <div id="canvasWrap">
    <canvas id="scanCanvas"></canvas>
  </div>
  <aside id="sidebar">
    <div class="section">
      <h2>Selected Region Crop</h2>
      <div id="cropWrap"><canvas id="cropCanvas"></canvas></div>
    </div>

    <div class="section" id="inspector">
      <div class="row" style="justify-content: space-between; margin-bottom: 6px;">
        <strong id="regIdLabel" style="font-size:13px;">No region selected</strong>
        <div class="row">
          <button id="orderUpBtn" title="Move Up in Reading Order">&uarr; Order</button>
          <button id="orderDownBtn" title="Move Down in Reading Order">&darr; Order</button>
          <button id="delBtn" class="danger" title="Delete Region (Del)">Delete</button>
        </div>
      </div>

      <div class="grid2">
        <div class="field">
          <label>Linked Tier-1 Item ID</label>
          <select id="itemSelect"></select>
        </div>
        <div class="field">
          <label>Custom / Override Item ID</label>
          <input id="itemInput" type="text" placeholder="kyiv1917-... or empty">
        </div>
      </div>

      <div class="grid2">
        <div class="field">
          <label>Item Type</label>
          <select id="typeSelect">
            <option value="article">article</option>
            <option value="masthead">masthead</option>
            <option value="telegram">telegram</option>
            <option value="advertisement">advertisement</option>
            <option value="obituary">obituary</option>
            <option value="chronicle">chronicle</option>
            <option value="service">service</option>
            <option value="illustration">illustration</option>
          </select>
        </div>
        <div class="field">
          <label>Part Index (Multi-column)</label>
          <input id="partInput" type="number" min="1" value="1">
        </div>
      </div>

      <div class="grid2">
        <div class="field">
          <label>Continuation Status</label>
          <select id="contSelect">
            <option value="standalone">standalone (this page only)</option>
            <option value="starts_here">starts_here (starts here &rarr; next page)</option>
            <option value="continues_from_prev">continues_from_prev (prev page &rarr; ends here)</option>
            <option value="continues_to_next">continues_to_next (continues &rarr; next page)</option>
            <option value="middle_part">middle_part (prev page &rarr; next page)</option>
          </select>
        </div>
        <div class="field">
          <label>Cross-Page Group ID</label>
          <input id="groupInput" type="text" placeholder="e.g. kyiv1917-...-grp001">
        </div>
      </div>

      <div class="field">
        <div class="row" style="justify-content: space-between;">
          <label>Ground-Truth Text (<span id="textStats">0 chars</span>)</label>
          <div class="row">
            <button id="ocrBoxBtn" style="font-size:11px; padding:2px 6px;" title="Transcribe pixels inside this box via Gemini (diplomatic)">OCR This Box</button>
            <button id="compareModernBtn" style="font-size:11px; padding:2px 6px;" title="Show linked Modernized Tier-1 XML text (read-only)">Compare Modern XML</button>
            <button id="rawPrereformBtn" style="font-size:11px; padding:2px 6px;" title="Show raw Pre-Reform Stage-1 slice text for this page (read-only)">Raw Pre-Reform Page</button>
          </div>
        </div>
        <div class="char-bar" id="charBar" title="Insert pre-reform character at cursor">
          <button type="button" class="char-btn" data-ch="ѣ">ѣ</button>
          <button type="button" class="char-btn" data-ch="Ѣ">Ѣ</button>
          <button type="button" class="char-btn" data-ch="і">і</button>
          <button type="button" class="char-btn" data-ch="І">І</button>
          <button type="button" class="char-btn" data-ch="ѳ">ѳ</button>
          <button type="button" class="char-btn" data-ch="Ѳ">Ѳ</button>
          <button type="button" class="char-btn" data-ch="ѵ">ѵ</button>
          <button type="button" class="char-btn" data-ch="Ѵ">Ѵ</button>
          <button type="button" class="char-btn" data-ch="ъ">ъ</button>
          <button type="button" class="char-btn" data-ch="Ъ">Ъ</button>
          <button type="button" class="char-btn" data-ch="ї">ї</button>
          <button type="button" class="char-btn" data-ch="є">є</button>
          <button type="button" class="char-btn" data-ch="ґ">ґ</button>
          <button type="button" class="char-btn" data-ch="«»">«»</button>
          <button type="button" class="char-btn" data-ch="„“">„“</button>
          <button type="button" class="char-btn" data-ch="—">—</button>
          <button type="button" class="char-btn" data-ch="[нрзб]">[нрзб]</button>
        </div>
        <textarea id="regText"></textarea>
        <pre id="refViewer"></pre>
      </div>
    </div>

    <div class="section" style="padding-bottom:4px;">
      <h2>Regions on Page (<span id="regCountLabel">0</span>) · <span style="font-weight:normal;">Shift+Click to multi-select</span></h2>
    </div>
    <div id="regionList"></div>
  </aside>
</main>

<script>
const COLORS = {
  article: "#3b82f6", masthead: "#a855f7", telegram: "#14b8a6",
  advertisement: "#f97316", obituary: "#64748b", chronicle: "#22c55e",
  service: "#b45309", illustration: "#ec4899"
};

let manifest = [];
let currentPageId = null;
let pageData = null;
let regions = [];
let tier1Items = [];
let selectedIdx = -1;
let selectedSet = new Set();
let img = new Image();
let scale = 0.45;
let drawMode = false;
let dirty = false;
let refMode = "";
let prereformCache = {};

// Drag state
let dragState = null; // { mode: 'move'|'resize'|'draw', handle, startX, startY, origBox, curBox }

const scanCanvas = document.getElementById("scanCanvas");
const ctx = scanCanvas.getContext("2d");
const cropCanvas = document.getElementById("cropCanvas");
const cropCtx = cropCanvas.getContext("2d");
const canvasWrap = document.getElementById("canvasWrap");

function toast(msg, isErr=false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.style.color = isErr ? "#fca5a5" : "#86efac";
}

async function api(url, opts) {
  const res = await fetch(url, opts);
  if (!res.ok) throw new Error(await res.text());
  return res.json();
}

async function init() {
  manifest = await api("/api/manifest");
  renderPageSelect();
  if (manifest.length) await loadPage(manifest[0].page_id);
}

function renderPageSelect() {
  const sel = document.getElementById("pageSelect");
  sel.innerHTML = "";
  let verCount = 0;
  manifest.forEach(m => {
    if (m.verified === "true") verCount++;
    const opt = document.createElement("option");
    opt.value = m.page_id;
    const mark = m.verified === "true" ? "✓ " : "○ ";
    const pairTag = m.is_consec_pair === "true" ? " [pair]" : "";
    opt.textContent = `${mark}${m.title_id} | ${m.date_julian} i${m.issue_number} p${m.page_number}${pairTag}`;
    if (m.page_id === currentPageId) opt.selected = true;
    sel.appendChild(opt);
  });
  const pill = document.getElementById("progressPill");
  pill.textContent = `${verCount} / ${manifest.length} verified`;
  pill.className = verCount === manifest.length ? "pill ok" : "pill";
}

async function loadPage(pageId) {
  if (dirty && !confirm("You have unsaved changes on this page. Discard?")) {
    document.getElementById("pageSelect").value = currentPageId;
    return;
  }
  dirty = false;
  refMode = "";
  const rv = document.getElementById("refViewer");
  if (rv) { rv.style.display = "none"; rv.textContent = ""; }
  document.getElementById("compareModernBtn").className = "";
  document.getElementById("rawPrereformBtn").className = "";
  currentPageId = pageId;
  document.getElementById("pageSelect").value = pageId;
  pageData = await api(`/api/page/${encodeURIComponent(pageId)}`);
  regions = pageData.regions || [];
  tier1Items = pageData.tier1_items || [];
  document.getElementById("verifiedChk").checked = !!pageData.verified;

  // Populate item dropdown
  const isel = document.getElementById("itemSelect");
  isel.innerHTML = '<option value="">(unlinked)</option>';
  tier1Items.forEach(it => {
    const opt = document.createElement("option");
    opt.value = it.item_id;
    const shortId = it.item_id.split("-").slice(-2).join("-");
    opt.textContent = `${shortId} [${it.item_type}] ${(it.headline || it.text.slice(0,40)).slice(0,45)}`;
    isel.appendChild(opt);
  });

  img = new Image();
  img.onload = () => {
    fitZoom();
    selectedIdx = regions.length ? 0 : -1;
    selectedSet = selectedIdx >= 0 ? new Set([selectedIdx]) : new Set();
    syncInspector();
    renderAll();
    toast(`Loaded ${pageId}`);
  };
  img.src = `/images/${encodeURIComponent(pageData.image_filename)}`;
}

function fitZoom() {
  if (!img.width) return;
  const availW = canvasWrap.clientWidth - 40;
  scale = Math.max(0.15, Math.min(1.5, availW / img.width));
  resizeCanvas();
}

function resizeCanvas() {
  if (!img.width) return;
  const dpr = window.devicePixelRatio || 1;
  const cssW = Math.round(img.width * scale);
  const cssH = Math.round(img.height * scale);
  scanCanvas.style.width = cssW + "px";
  scanCanvas.style.height = cssH + "px";
  scanCanvas.width = Math.round(cssW * dpr);
  scanCanvas.height = Math.round(cssH * dpr);
  renderCanvas();
}

function getHandles(r) {
  const x = r.x * scale, y = r.y * scale, w = r.w * scale, h = r.h * scale;
  return [
    { name: "nw", x: x, y: y },
    { name: "n",  x: x + w/2, y: y },
    { name: "ne", x: x + w, y: y },
    { name: "e",  x: x + w, y: y + h/2 },
    { name: "se", x: x + w, y: y + h },
    { name: "s",  x: x + w/2, y: y + h },
    { name: "sw", x: x, y: y + h },
    { name: "w",  x: x, y: y + h/2 },
  ];
}

function renderCanvas() {
  if (!img.width) return;
  const dpr = window.devicePixelRatio || 1;
  const cssW = Math.round(img.width * scale);
  const cssH = Math.round(img.height * scale);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.clearRect(0, 0, cssW, cssH);
  ctx.drawImage(img, 0, 0, cssW, cssH);

  regions.forEach((r, idx) => {
    const col = COLORS[r.item_type] || "#3b82f6";
    const x = r.x * scale, y = r.y * scale, w = r.w * scale, h = r.h * scale;
    const isSel = idx === selectedIdx;
    const isMulti = !isSel && selectedSet.has(idx);

    ctx.fillStyle = isSel ? col + "44" : (isMulti ? "#38bdf833" : col + "22");
    ctx.fillRect(x, y, w, h);
    ctx.strokeStyle = isSel ? "#facc15" : (isMulti ? "#38bdf8" : col);
    ctx.lineWidth = (isSel || isMulti) ? 3 : 2;
    if (isMulti) ctx.setLineDash([6, 3]);
    ctx.strokeRect(x, y, w, h);
    if (isMulti) ctx.setLineDash([]);

    const shortId = r.item_id ? r.item_id.split("-").pop() : "unlinked";
    const lbl = `#${r.reading_order} ${r.item_type} (${shortId})`;
    ctx.font = "bold 11px system-ui, sans-serif";
    const tw = ctx.measureText(lbl).width + 8;
    ctx.fillStyle = isSel ? "#ca8a04" : (isMulti ? "#0284c7" : col);
    ctx.fillRect(x, Math.max(0, y - 16), tw, 16);
    ctx.fillStyle = "#ffffff";
    ctx.fillText(lbl, x + 4, Math.max(12, y - 4));

    if (isSel) {
      getHandles(r).forEach(hd => {
        ctx.fillStyle = "#facc15";
        ctx.strokeStyle = "#0f172a";
        ctx.lineWidth = 1.5;
        ctx.fillRect(hd.x - 4, hd.y - 4, 8, 8);
        ctx.strokeRect(hd.x - 4, hd.y - 4, 8, 8);
      });
    }
  });

  if (dragState && dragState.mode === "draw" && dragState.curBox) {
    const b = dragState.curBox;
    ctx.strokeStyle = "#facc15";
    ctx.lineWidth = 2;
    ctx.setLineDash([5, 4]);
    ctx.strokeRect(b.x * scale, b.y * scale, b.w * scale, b.h * scale);
    ctx.setLineDash([]);
  }
}

function renderCrop() {
  const wrap = document.getElementById("cropWrap");
  if (selectedIdx < 0 || !regions[selectedIdx] || !img.width) {
    cropCanvas.width = 1;
    cropCanvas.height = 1;
    cropCanvas.style.width = "1px";
    cropCanvas.style.height = "1px";
    return;
  }
  const r = regions[selectedIdx];
  const dpr = window.devicePixelRatio || 1;
  const targetW = Math.max(420, (wrap.clientWidth || 450) - 20);
  const s = Math.min(2.0, targetW / Math.max(1, r.w));
  const dw = Math.max(1, Math.round(r.w * s));
  const dh = Math.max(1, Math.round(r.h * s));
  cropCanvas.style.width = dw + "px";
  cropCanvas.style.height = dh + "px";
  cropCanvas.width = Math.round(dw * dpr);
  cropCanvas.height = Math.round(dh * dpr);
  cropCtx.setTransform(dpr, 0, 0, dpr, 0, 0);
  cropCtx.imageSmoothingEnabled = true;
  cropCtx.imageSmoothingQuality = "high";
  cropCtx.clearRect(0, 0, dw, dh);
  cropCtx.drawImage(img, r.x, r.y, r.w, r.h, 0, 0, dw, dh);
  wrap.scrollTop = 0;
}

function toggleSelection(idx, isShift) {
  if (idx < 0) {
    selectedIdx = -1;
    selectedSet = new Set();
    return;
  }
  if (isShift) {
    if (selectedSet.has(idx) && selectedSet.size > 1) {
      selectedSet.delete(idx);
      if (selectedIdx === idx) selectedIdx = Array.from(selectedSet)[0];
    } else {
      selectedSet.add(idx);
      selectedIdx = idx;
    }
  } else {
    selectedIdx = idx;
    selectedSet = new Set([idx]);
  }
}

function renderRegionList() {
  const list = document.getElementById("regionList");
  list.innerHTML = "";
  const extra = selectedSet.size > 1 ? ` · ${selectedSet.size} selected` : "";
  document.getElementById("regCountLabel").textContent = `${regions.length}${extra}`;
  regions.forEach((r, idx) => {
    const div = document.createElement("div");
    const cls = idx === selectedIdx ? " sel" : (selectedSet.has(idx) ? " multi" : "");
    div.className = "reg-item" + cls;
    const col = COLORS[r.item_type] || "#3b82f6";
    const shortId = r.item_id ? r.item_id.split("-").pop() : "—";
    const preview = (r.text || "").replace(/\s+/g, " ").slice(0, 40);
    div.innerHTML = `<span class="dot" style="background:${col}"></span>
      <span class="reg-title"><strong>#${r.reading_order}</strong> [${r.item_type}] ${shortId} · ${preview}</span>`;
    div.onclick = evt => { toggleSelection(idx, evt.shiftKey); syncInspector(); renderAll(); };
    list.appendChild(div);
  });
}

function syncInspector() {
  const has = selectedIdx >= 0 && regions[selectedIdx];
  const r = has ? regions[selectedIdx] : null;
  document.getElementById("regIdLabel").textContent = r ? `${r.region_id} (Order #${r.reading_order})` : "No region selected";
  document.getElementById("itemSelect").value = r && tier1Items.some(t => t.item_id === r.item_id) ? r.item_id : "";
  document.getElementById("itemInput").value = r ? (r.item_id || "") : "";
  document.getElementById("typeSelect").value = r ? r.item_type : "article";
  document.getElementById("partInput").value = r ? (r.part_index || 1) : 1;
  document.getElementById("contSelect").value = r ? (r.continuation_status || "standalone") : "standalone";
  document.getElementById("groupInput").value = r ? (r.article_group_id || "") : "";
  document.getElementById("regText").value = r ? (r.text || "") : "";
  updateTextStats();
  if (refMode === "modern") renderModernRef();
}

function updateTextStats() {
  const txt = document.getElementById("regText").value || "";
  const words = txt.trim() ? txt.trim().split(/\s+/).length : 0;
  document.getElementById("textStats").textContent = `${txt.length} chars · ${words} words`;
}

function renderAll() {
  renderCanvas();
  renderCrop();
  renderRegionList();
}

function markDirty() {
  dirty = true;
  toast("Unsaved changes *", true);
}

// Inspector bindings
document.getElementById("itemSelect").onchange = e => {
  if (selectedIdx < 0) return;
  const iid = e.target.value;
  regions[selectedIdx].item_id = iid;
  document.getElementById("itemInput").value = iid;
  const found = tier1Items.find(t => t.item_id === iid);
  if (found && regions[selectedIdx].item_type === "article" && found.item_type && found.item_type !== "article") {
    regions[selectedIdx].item_type = found.item_type;
    document.getElementById("typeSelect").value = found.item_type;
  }
  if (refMode === "modern") renderModernRef();
  markDirty(); renderAll();
};
document.getElementById("itemInput").oninput = e => {
  if (selectedIdx < 0) return;
  regions[selectedIdx].item_id = e.target.value.trim();
  markDirty(); renderAll();
};
document.getElementById("typeSelect").onchange = e => {
  if (selectedIdx < 0) return;
  const tp = e.target.value;
  regions[selectedIdx].item_type = tp;
  if (tp === "advertisement" || tp === "illustration") {
    regions[selectedIdx].item_id = "";
    regions[selectedIdx].part_index = 1;
    regions[selectedIdx].text = "";
    syncInspector();
  }
  markDirty(); renderAll();
};
document.getElementById("partInput").oninput = e => {
  if (selectedIdx < 0) return;
  regions[selectedIdx].part_index = Math.max(1, parseInt(e.target.value || "1", 10));
  markDirty();
};
document.getElementById("contSelect").onchange = e => {
  if (selectedIdx < 0) return;
  regions[selectedIdx].continuation_status = e.target.value;
  markDirty();
};
document.getElementById("groupInput").oninput = e => {
  if (selectedIdx < 0) return;
  regions[selectedIdx].article_group_id = e.target.value.trim();
  markDirty();
};
document.getElementById("regText").oninput = e => {
  if (selectedIdx < 0) return;
  regions[selectedIdx].text = e.target.value;
  updateTextStats();
  markDirty();
};

document.querySelectorAll("#charBar .char-btn").forEach(btn => {
  btn.onclick = () => {
    if (selectedIdx < 0 || !regions[selectedIdx]) return;
    const ta = document.getElementById("regText");
    const ch = btn.getAttribute("data-ch") || "";
    const s = ta.selectionStart ?? ta.value.length;
    const e = ta.selectionEnd ?? ta.value.length;
    const val = ta.value;
    let ins = ch;
    let cursorPos = s + ins.length;
    if ((ch === "«»" || ch === "„“") && e > s) {
      ins = ch[0] + val.slice(s, e) + ch[1];
      cursorPos = s + ins.length;
    }
    ta.value = val.slice(0, s) + ins + val.slice(e);
    ta.focus();
    ta.setSelectionRange(cursorPos, cursorPos);
    regions[selectedIdx].text = ta.value;
    updateTextStats();
    markDirty();
  };
});

function renderModernRef() {
  const rv = document.getElementById("refViewer");
  if (selectedIdx < 0 || !regions[selectedIdx]) {
    rv.textContent = "[No region selected]";
    return;
  }
  const rawIds = (regions[selectedIdx].item_id || "").split(",").map(s => s.trim()).filter(Boolean);
  if (!rawIds.length) {
    rv.textContent = "[This box is currently unlinked — select a Linked Tier-1 Item ID or click Auto-Match IDs]";
    return;
  }
  const chunks = rawIds.map(iid => {
    const found = tier1Items.find(t => t.item_id === iid);
    return found ? `=== ${iid} [${found.item_type}] ===\n${found.text}` : `=== ${iid} (not in this page's Tier-1 XML) ===`;
  });
  rv.textContent = `[Modernized Tier-1 XML — read-only]\n\n` + chunks.join("\n\n");
}

document.getElementById("compareModernBtn").onclick = () => {
  const rv = document.getElementById("refViewer");
  const mBtn = document.getElementById("compareModernBtn");
  const pBtn = document.getElementById("rawPrereformBtn");
  if (refMode === "modern") {
    refMode = "";
    rv.style.display = "none";
    mBtn.className = "";
    return;
  }
  refMode = "modern";
  mBtn.className = "active";
  pBtn.className = "";
  rv.style.display = "block";
  renderModernRef();
};

document.getElementById("rawPrereformBtn").onclick = async () => {
  if (!currentPageId) return;
  const rv = document.getElementById("refViewer");
  const mBtn = document.getElementById("compareModernBtn");
  const pBtn = document.getElementById("rawPrereformBtn");
  if (refMode === "prereform") {
    refMode = "";
    rv.style.display = "none";
    pBtn.className = "";
    return;
  }
  refMode = "prereform";
  pBtn.className = "active";
  mBtn.className = "";
  rv.style.display = "block";
  if (prereformCache[currentPageId]) {
    rv.textContent = prereformCache[currentPageId];
    return;
  }
  rv.textContent = "Loading raw pre-reform slice text...";
  try {
    const res = await api(`/api/prereform_page/${encodeURIComponent(currentPageId)}`);
    prereformCache[currentPageId] = res.text || "[No pre-reform text found]";
    if (refMode === "prereform") rv.textContent = prereformCache[currentPageId];
  } catch (err) {
    rv.textContent = "Failed to load pre-reform text: " + err.message;
  }
};

document.getElementById("ocrBoxBtn").onclick = async () => {
  if (selectedIdx < 0 || !regions[selectedIdx] || !currentPageId) return;
  const btn = document.getElementById("ocrBoxBtn");
  const r = regions[selectedIdx];
  btn.disabled = true;
  btn.textContent = "OCR...";
  toast("Running Gemini OCR on box...");
  try {
    const res = await api("/api/ocr_box", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        page_id: currentPageId,
        title_id: pageData.title_id || "",
        x: r.x, y: r.y, w: r.w, h: r.h
      })
    });
    r.text = res.text || "";
    document.getElementById("regText").value = r.text;
    updateTextStats();
    markDirty();
    renderRegionList();
    toast(`OCR complete (${r.text.length} chars via ${res.model})`);
  } catch (err) {
    toast("OCR failed: " + err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "OCR This Box";
  }
};

function mergeSelected(forceType=null) {
  const idxs = Array.from(selectedSet).filter(i => i >= 0 && i < regions.length).sort((a, b) => a - b);
  if (idxs.length < 2) {
    toast("Shift+Click 2 or more boxes first to merge.", true);
    return;
  }
  const picked = idxs.map(i => regions[i]);
  const minX = Math.min(...picked.map(r => r.x));
  const minY = Math.min(...picked.map(r => r.y));
  const maxX = Math.max(...picked.map(r => r.x + r.w));
  const maxY = Math.max(...picked.map(r => r.y + r.h));

  const seenIds = [];
  picked.forEach(r => {
    (r.item_id || "").split(",").map(s => s.trim()).filter(Boolean).forEach(id => {
      if (!seenIds.includes(id)) seenIds.push(id);
    });
  });
  const texts = picked.map(r => (r.text || "").trim()).filter(Boolean);
  const first = picked[0];
  const mType = forceType || first.item_type;
  const isLayoutOnly = (mType === "advertisement" || mType === "illustration");
  const merged = {
    region_id: first.region_id,
    reading_order: first.reading_order,
    item_id: isLayoutOnly ? "" : seenIds.join(","),
    part_index: 1,
    item_type: mType,
    continuation_status: first.continuation_status || "standalone",
    article_group_id: first.article_group_id || "",
    x: minX, y: minY, w: maxX - minX, h: maxY - minY,
    text: isLayoutOnly ? "" : texts.join("\n\n")
  };

  const dropSet = new Set(idxs.slice(1));
  const nextRegions = [];
  regions.forEach((r, i) => {
    if (i === idxs[0]) nextRegions.push(merged);
    else if (!dropSet.has(i)) nextRegions.push(r);
  });
  regions = nextRegions;
  reindexOrders();
  selectedIdx = idxs[0];
  selectedSet = new Set([selectedIdx]);
  syncInspector();
  markDirty();
  renderAll();
  toast(`Merged ${idxs.length} boxes into #${merged.reading_order} (${merged.item_type})`);
}

document.getElementById("mergeBtn").onclick = () => mergeSelected(null);
document.getElementById("mergeAdsBtn").onclick = () => mergeSelected("advertisement");

document.getElementById("matchIdsBtn").onclick = async () => {
  if (!currentPageId || !regions.length) return;
  const btn = document.getElementById("matchIdsBtn");
  btn.disabled = true;
  try {
    const res = await api("/api/match_items", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ page_id: currentPageId, regions })
    });
    regions = res.regions || regions;
    syncInspector();
    markDirty();
    renderAll();
    toast(`Auto-matched ${res.matched}/${regions.length} regions to Tier-1 IDs`);
  } catch (err) {
    toast("Auto-match failed: " + err.message, true);
  } finally {
    btn.disabled = false;
  }
};

document.getElementById("ocrPageBtn").onclick = async () => {
  if (!currentPageId || !regions.length) return;
  const btn = document.getElementById("ocrPageBtn");
  btn.disabled = true;
  btn.textContent = "OCR Page...";
  toast(`Running parallel crop OCR on ${regions.length} boxes...`);
  try {
    const res = await api("/api/ocr_page", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        page_id: currentPageId,
        title_id: pageData.title_id || "",
        regions
      })
    });
    regions = res.regions || regions;
    syncInspector();
    markDirty();
    renderAll();
    toast(`OCR'd ${res.ocr_count} boxes & matched ${res.matched} Tier-1 IDs`);
  } catch (err) {
    toast("Page OCR failed: " + err.message, true);
  } finally {
    btn.disabled = false;
    btn.textContent = "OCR All Boxes";
  }
};

function reindexOrders() {
  regions.forEach((r, i) => r.reading_order = i + 1);
}

document.getElementById("orderUpBtn").onclick = () => {
  if (selectedIdx <= 0) return;
  [regions[selectedIdx - 1], regions[selectedIdx]] = [regions[selectedIdx], regions[selectedIdx - 1]];
  selectedIdx--;
  selectedSet = new Set([selectedIdx]);
  reindexOrders(); syncInspector(); markDirty(); renderAll();
};
document.getElementById("orderDownBtn").onclick = () => {
  if (selectedIdx < 0 || selectedIdx >= regions.length - 1) return;
  [regions[selectedIdx], regions[selectedIdx + 1]] = [regions[selectedIdx + 1], regions[selectedIdx]];
  selectedIdx++;
  selectedSet = new Set([selectedIdx]);
  reindexOrders(); syncInspector(); markDirty(); renderAll();
};
document.getElementById("delBtn").onclick = () => {
  if (selectedIdx < 0) return;
  regions.splice(selectedIdx, 1);
  if (selectedIdx >= regions.length) selectedIdx = regions.length - 1;
  selectedSet = selectedIdx >= 0 ? new Set([selectedIdx]) : new Set();
  reindexOrders(); syncInspector(); markDirty(); renderAll();
};

// Canvas mouse interactions
function canvasCoords(evt) {
  const rect = scanCanvas.getBoundingClientRect();
  return {
    x: (evt.clientX - rect.left) / scale,
    y: (evt.clientY - rect.top) / scale,
    cx: evt.clientX - rect.left,
    cy: evt.clientY - rect.top,
  };
}

scanCanvas.onmousedown = evt => {
  const pt = canvasCoords(evt);
  if (drawMode) {
    dragState = { mode: "draw", startX: pt.x, startY: pt.y, curBox: { x: pt.x, y: pt.y, w: 1, h: 1 } };
    return;
  }
  // Check selected box handles first
  if (selectedIdx >= 0 && regions[selectedIdx]) {
    for (const hd of getHandles(regions[selectedIdx])) {
      if (Math.abs(pt.cx - hd.x) <= 7 && Math.abs(pt.cy - hd.y) <= 7) {
        dragState = { mode: "resize", handle: hd.name, startX: pt.x, startY: pt.y, origBox: { ...regions[selectedIdx] } };
        return;
      }
    }
  }
  // Hit test boxes (prefer smallest or currently selected)
  const hits = [];
  regions.forEach((r, i) => {
    if (pt.x >= r.x && pt.x <= r.x + r.w && pt.y >= r.y && pt.y <= r.y + r.h) {
      hits.push({ i, area: r.w * r.h });
    }
  });
  if (hits.length) {
    hits.sort((a, b) => a.area - b.area);
    toggleSelection(hits[0].i, evt.shiftKey);
    syncInspector(); renderAll();
    if (!evt.shiftKey) {
      dragState = { mode: "move", startX: pt.x, startY: pt.y, origBox: { ...regions[selectedIdx] } };
    }
  } else if (!evt.shiftKey) {
    toggleSelection(-1, false);
    syncInspector(); renderAll();
  }
};

window.onmousemove = evt => {
  if (!dragState) return;
  const pt = canvasCoords(evt);
  if (dragState.mode === "draw") {
    const x1 = Math.max(0, Math.min(dragState.startX, pt.x));
    const y1 = Math.max(0, Math.min(dragState.startY, pt.y));
    const x2 = Math.min(img.width, Math.max(dragState.startX, pt.x));
    const y2 = Math.min(img.height, Math.max(dragState.startY, pt.y));
    dragState.curBox = { x: Math.round(x1), y: Math.round(y1), w: Math.round(x2 - x1), h: Math.round(y2 - y1) };
    renderCanvas();
  } else if (dragState.mode === "move" && selectedIdx >= 0) {
    const dx = pt.x - dragState.startX, dy = pt.y - dragState.startY;
    const o = dragState.origBox, r = regions[selectedIdx];
    r.x = Math.max(0, Math.min(img.width - r.w, Math.round(o.x + dx)));
    r.y = Math.max(0, Math.min(img.height - r.h, Math.round(o.y + dy)));
    markDirty(); renderCanvas(); renderCrop();
  } else if (dragState.mode === "resize" && selectedIdx >= 0) {
    const dx = pt.x - dragState.startX, dy = pt.y - dragState.startY;
    const o = dragState.origBox, r = regions[selectedIdx];
    let x1 = o.x, y1 = o.y, x2 = o.x + o.w, y2 = o.y + o.h;
    const h = dragState.handle;
    if (h.includes("w")) x1 = Math.min(x2 - 15, Math.max(0, o.x + dx));
    if (h.includes("e")) x2 = Math.max(x1 + 15, Math.min(img.width, o.x + o.w + dx));
    if (h.includes("n")) y1 = Math.min(y2 - 15, Math.max(0, o.y + dy));
    if (h.includes("s")) y2 = Math.max(y1 + 15, Math.min(img.height, o.y + o.h + dy));
    r.x = Math.round(x1); r.y = Math.round(y1); r.w = Math.round(x2 - x1); r.h = Math.round(y2 - y1);
    markDirty(); renderCanvas(); renderCrop();
  }
};

window.onmouseup = () => {
  if (!dragState) return;
  if (dragState.mode === "draw" && dragState.curBox && dragState.curBox.w >= 15 && dragState.curBox.h >= 15) {
    const b = dragState.curBox;
    const newReg = {
      region_id: `${currentPageId}-r${String(regions.length + 1).padStart(3, "0")}`,
      reading_order: regions.length + 1,
      item_id: "",
      part_index: 1,
      item_type: "article",
      continuation_status: "standalone",
      article_group_id: "",
      x: b.x, y: b.y, w: b.w, h: b.h,
      text: ""
    };
    regions.push(newReg);
    toggleSelection(regions.length - 1, false);
    toggleDraw(false);
    syncInspector(); markDirty(); renderAll();
  }
  dragState = null;
};

function toggleDraw(force) {
  drawMode = typeof force === "boolean" ? force : !drawMode;
  document.getElementById("drawBtn").className = drawMode ? "active" : "";
}
document.getElementById("drawBtn").onclick = () => toggleDraw();

document.getElementById("zoomInBtn").onclick = () => { scale = Math.min(3.5, scale * 1.2); resizeCanvas(); };
document.getElementById("zoomOutBtn").onclick = () => { scale = Math.max(0.15, scale / 1.2); resizeCanvas(); };
document.getElementById("zoomFitBtn").onclick = () => fitZoom();
document.getElementById("zoom100Btn").onclick = () => { scale = 1.0; resizeCanvas(); };

canvasWrap.addEventListener("wheel", e => {
  if (!e.ctrlKey) return;
  e.preventDefault();
  const factor = e.deltaY < 0 ? 1.15 : (1 / 1.15);
  scale = Math.max(0.15, Math.min(3.5, scale * factor));
  resizeCanvas();
}, { passive: false });

document.getElementById("pageSelect").onchange = e => loadPage(e.target.value);
document.getElementById("prevBtn").onclick = () => {
  const i = manifest.findIndex(m => m.page_id === currentPageId);
  if (i > 0) loadPage(manifest[i - 1].page_id);
};
document.getElementById("nextBtn").onclick = () => {
  const i = manifest.findIndex(m => m.page_id === currentPageId);
  if (i >= 0 && i < manifest.length - 1) loadPage(manifest[i + 1].page_id);
};
document.getElementById("verifiedChk").onchange = () => markDirty();

async function savePage() {
  if (!currentPageId) return;
  const verified = document.getElementById("verifiedChk").checked;
  toast("Saving...");
  try {
    const res = await api(`/api/page/${encodeURIComponent(currentPageId)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ verified, regions })
    });
    dirty = false;
    manifest = res.manifest;
    regions = res.regions;
    renderPageSelect();
    syncInspector();
    renderAll();
    toast(`Saved ${currentPageId} (${regions.length} regions)`);
  } catch (err) {
    toast("Save failed: " + err.message, true);
  }
}

document.getElementById("saveBtn").onclick = savePage;

document.getElementById("verifyNextBtn").onclick = async () => {
  if (!currentPageId) return;
  document.getElementById("verifiedChk").checked = true;
  await savePage();
  if (dirty || !manifest.length) return;
  const curIdx = manifest.findIndex(m => m.page_id === currentPageId);
  let nextRow = manifest.slice(curIdx + 1).find(m => m.verified !== "true");
  if (!nextRow) nextRow = manifest.find(m => m.verified !== "true" && m.page_id !== currentPageId);
  if (nextRow) {
    await loadPage(nextRow.page_id);
  } else {
    toast("All 49 pages are now verified!");
  }
};

window.addEventListener("keydown", e => {
  const tag = (document.activeElement || {}).tagName;
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
    e.preventDefault();
    savePage();
  } else if (tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
    if (e.key.toLowerCase() === "n") toggleDraw();
    if (e.key.toLowerCase() === "m") mergeSelected(null);
    if (e.key === "Delete" && selectedIdx >= 0) document.getElementById("delBtn").click();
  }
});

init().catch(err => toast(err.message, true));
</script>
</body>
</html>
"""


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
            items = []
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


def read_manifest(bench_dir: Path) -> list[dict[str, str]]:
    return list(
        csv.DictReader(
            (bench_dir / "sample_manifest.tsv").open(encoding="utf-8"),
            delimiter="\t",
        )
    )


def ocr_crop(
    bench_dir: Path,
    page_id: str,
    x: int,
    y: int,
    w: int,
    h: int,
    title_id: str = "",
) -> tuple[str, str]:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise ValueError("GEMINI_API_KEY environment variable is not set.")

    from google import genai
    from google.genai import types

    img_path = bench_dir / "images" / f"{page_id}.jpg"
    if not img_path.is_file():
        raise FileNotFoundError(f"Image not found: {img_path}")

    crop_bytes = tier2_io.make_crop_jpeg_bytes(img_path, x, y, w, h)

    if not title_id and "-" in page_id:
        parts = page_id.split("-")
        if len(parts) >= 2:
            title_id = parts[1]

    prompt = tier2_io.crop_ocr_prompt(title_id)

    client = genai.Client(api_key=api_key)
    last_err: Exception | None = None
    for model_id in ("gemini-3.7-flash", "gemini-2.5-flash"):
        use_thinking = True
        for attempt in range(2):
            try:
                cfg_kwargs: dict[str, Any] = {
                    "temperature": 0.0,
                    "max_output_tokens": 8192,
                }
                if use_thinking:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
                resp = client.models.generate_content(
                    model=model_id,
                    contents=[
                        types.Part.from_bytes(data=crop_bytes, mime_type="image/jpeg"),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(**cfg_kwargs),
                )
                txt = (resp.text or "").strip()
                if txt.startswith("```"):
                    txt = re.sub(r"^```[a-zA-Z0-9_-]*\s*\n", "", txt)
                    txt = re.sub(r"\n?```\s*$", "", txt).strip()
                txt = tier2_io.strip_markdown_syntax(txt)
                return txt, model_id
            except Exception as e:
                last_err = e
                msg = str(e)
                if "thinking" in msg.lower() and use_thinking:
                    use_thinking = False
                    continue
                if "404" in msg or "not found" in msg.lower():
                    break
    raise RuntimeError(f"OCR failed: {last_err}")


def make_handler(bench_dir: Path, processed_dir: Path, lock: threading.Lock):
    class AnnotatorHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, obj: Any, status: int = 200) -> None:
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)

            if path == "/":
                data = HTML_PAGE.encode("utf-8")
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            if path == "/api/manifest":
                with lock:
                    rows = read_manifest(bench_dir)
                self._send_json(rows)
                return

            if path.startswith("/api/page/"):
                page_id = path[len("/api/page/") :]
                with lock:
                    rows = read_manifest(bench_dir)
                    mrow = next((r for r in rows if r["page_id"] == page_id), None)
                    if not mrow:
                        self._send_json({"error": "Page not found"}, 404)
                        return
                    pxml = bench_dir / "page_xml" / f"{page_id}.page.xml"
                    meta, regs = tier2_io.read_page_xml(pxml)
                    t1_items = load_tier1_items_for_page(
                        processed_dir,
                        mrow["title_id"],
                        mrow["issue_id"],
                        int(mrow["page_number"]),
                    )
                self._send_json(
                    {
                        "page_id": page_id,
                        "title_id": mrow["title_id"],
                        "image_filename": meta["image_filename"],
                        "width": meta["width"],
                        "height": meta["height"],
                        "verified": meta["verified"],
                        "regions": regs,
                        "tier1_items": t1_items,
                    }
                )
                return

            if path.startswith("/api/prereform_page/"):
                page_id = path[len("/api/prereform_page/") :]
                with lock:
                    rows = read_manifest(bench_dir)
                    mrow = next((r for r in rows if r["page_id"] == page_id), None)
                if not mrow:
                    self._send_json({"error": "Page not found"}, 404)
                    return
                tid = mrow["title_id"]
                iid = mrow["issue_id"]
                pn = int(mrow["page_number"])
                md_path = processed_dir / "prereform" / "markdown" / tid / f"{iid}_prereform.md"
                if not md_path.is_file():
                    self._send_json({"ok": True, "page_id": page_id, "text": f"[File not found: {md_path.name}]"})
                    return
                full_md = md_path.read_text(encoding="utf-8", errors="replace")
                m_pg = re.search(
                    rf"^#\s+Page\s+{pn}\b.*?(?=^#\s+Page\s+\d+\b|\Z)",
                    full_md,
                    flags=re.M | re.S,
                )
                sec_txt = m_pg.group(0).strip() if m_pg else full_md
                self._send_json({"ok": True, "page_id": page_id, "text": sec_txt})
                return

            if path.startswith("/images/"):
                fname = Path(path[len("/images/") :]).name
                img_path = bench_dir / "images" / fname
                if not img_path.is_file():
                    self.send_error(HTTPStatus.NOT_FOUND)
                    return
                data = img_path.read_bytes()
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
                return

            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            length = int(self.headers.get("Content-Length", "0"))
            payload = json.loads(self.rfile.read(length).decode("utf-8"))

            if path == "/api/ocr_box":
                try:
                    txt, model_used = ocr_crop(
                        bench_dir=bench_dir,
                        page_id=str(payload["page_id"]),
                        x=int(payload["x"]),
                        y=int(payload["y"]),
                        w=int(payload["w"]),
                        h=int(payload["h"]),
                        title_id=str(payload.get("title_id", "")),
                    )
                    self._send_json({"ok": True, "text": txt, "model": model_used})
                except Exception as e:
                    self._send_json({"error": str(e)}, 400)
                return

            if path == "/api/match_items":
                try:
                    page_id = str(payload["page_id"])
                    regs = payload.get("regions", [])
                    with lock:
                        rows = read_manifest(bench_dir)
                        mrow = next((r for r in rows if r["page_id"] == page_id), None)
                        if not mrow:
                            self._send_json({"error": "Page not found"}, 404)
                            return
                        t1_items = load_tier1_items_for_page(
                            processed_dir,
                            mrow["title_id"],
                            mrow["issue_id"],
                            int(mrow["page_number"]),
                        )
                    matched_regs, matched_cnt = tier2_io.auto_match_regions_to_tier1(
                        regs, t1_items
                    )
                    self._send_json(
                        {"ok": True, "regions": matched_regs, "matched": matched_cnt}
                    )
                except Exception as e:
                    self._send_json({"error": str(e)}, 400)
                return

            if path == "/api/ocr_page":
                try:
                    page_id = str(payload["page_id"])
                    title_id = str(payload.get("title_id", ""))
                    regs = payload.get("regions", [])
                    with lock:
                        rows = read_manifest(bench_dir)
                        mrow = next((r for r in rows if r["page_id"] == page_id), None)
                        if not mrow:
                            self._send_json({"error": "Page not found"}, 404)
                            return
                        if not title_id:
                            title_id = mrow["title_id"]
                        t1_items = load_tier1_items_for_page(
                            processed_dir,
                            mrow["title_id"],
                            mrow["issue_id"],
                            int(mrow["page_number"]),
                        )

                    targets = [
                        (idx, r)
                        for idx, r in enumerate(regs)
                        if r.get("item_type") not in ("illustration", "advertisement")
                    ]
                    with ThreadPoolExecutor(max_workers=8) as pool:
                        futs = {
                            pool.submit(
                                ocr_crop,
                                bench_dir,
                                page_id,
                                int(r["x"]),
                                int(r["y"]),
                                int(r["w"]),
                                int(r["h"]),
                                title_id,
                            ): idx
                            for idx, r in targets
                        }
                        for fut, idx in futs.items():
                            txt, _ = fut.result()
                            regs[idx]["text"] = txt

                    matched_regs, matched_cnt = tier2_io.auto_match_regions_to_tier1(
                        regs, t1_items
                    )
                    self._send_json(
                        {
                            "ok": True,
                            "regions": matched_regs,
                            "ocr_count": len(targets),
                            "matched": matched_cnt,
                        }
                    )
                except Exception as e:
                    self._send_json({"error": str(e)}, 400)
                return

            if not path.startswith("/api/page/"):
                self.send_error(HTTPStatus.NOT_FOUND)
                return

            page_id = path[len("/api/page/") :]

            with lock:
                pxml = bench_dir / "page_xml" / f"{page_id}.page.xml"
                if not pxml.exists():
                    self._send_json({"error": "Page XML not found"}, 404)
                    return
                meta, _ = tier2_io.read_page_xml(pxml)
                verified = bool(payload.get("verified", False))
                regs = payload.get("regions", [])
                tier2_io.write_page_xml(
                    pxml,
                    page_id=page_id,
                    image_filename=meta["image_filename"],
                    width=meta["width"],
                    height=meta["height"],
                    regions=regs,
                    verified=verified,
                    created_iso=meta.get("created") or None,
                )
                tier2_io.draw_preview(
                    bench_dir / "images" / meta["image_filename"],
                    bench_dir / "previews" / f"{page_id}_preview.jpg",
                    regs,
                )
                tier2_io.rebuild_exports_from_page_xmls(bench_dir)
                manifest = read_manifest(bench_dir)
                mrow = next((r for r in manifest if r["page_id"] == page_id), None)
                if mrow:
                    sync_regions_to_xml.sync_issue_xml(
                        bench_dir,
                        processed_dir,
                        mrow["title_id"],
                        mrow["issue_id"],
                        only_verified=True,  # never write unverified boxes/text into the Tier-1 release
                    )
                _, saved_regs = tier2_io.read_page_xml(pxml)

            self._send_json({"ok": True, "manifest": manifest, "regions": saved_regs})

    return AnnotatorHandler


def build_server(
    bench_dir: Path = DEFAULT_BENCH_DIR,
    processed_dir: Path = DEFAULT_PROCESSED_DIR,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> ThreadingHTTPServer:
    lock = threading.Lock()
    handler = make_handler(bench_dir, processed_dir, lock)
    return ThreadingHTTPServer((host, port), handler)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bench", type=Path, default=DEFAULT_BENCH_DIR)
    parser.add_argument("--processed", type=Path, default=DEFAULT_PROCESSED_DIR)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="Open browser automatically")
    args = parser.parse_args()

    srv = build_server(args.bench, args.processed, args.host, args.port)
    url = f"http://{args.host}:{srv.server_address[1]}/"
    print(f"Tier 2 Annotator serving at {url} (Ctrl+C to stop)")
    if args.open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping server.")
        srv.shutdown()


if __name__ == "__main__":
    main()
