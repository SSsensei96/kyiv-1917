"""
Kievlyanin 1917 -> modern-Russian Markdown, single Gemini pass, resumable
========================================================================

    python transcribe_kievlyanin.py --dry-run            # offline cost estimate, no API calls
    python transcribe_kievlyanin.py --calibrate 6        # real calls on 6 random pages -> measured cost
    python transcribe_kievlyanin.py --debug Issue_060.pdf --page 2   # see layout + slices
    python transcribe_kievlyanin.py --only Issue_060     # one issue
    python transcribe_kievlyanin.py                      # everything (interactive price)

  Batch mode (half price, results within ~24 h):
    python transcribe_kievlyanin.py --batch-submit       # probes + queue all slices
    python transcribe_kievlyanin.py --batch-collect --wait
    python transcribe_kievlyanin.py                      # assemble .md from the cache

What the source actually looks like (measured on Issues 060, 063, 206):

  * Each PDF page is ONE embedded 1600x2400 JPEG (ACDSee export, no text
    layer). The image is extracted byte-for-byte; nothing is re-rendered.
  * 6-column broadsheet. Column pitch ~245 px, text column ~235 px wide.
  * Body type: ~16 px line pitch, ~6.3 px per character, ~38 chars per line.
    That is small, so slices are upscaled 2x before sending.
  * Skew -1.15 .. +0.2 deg. One degree over a 1000 px column is 17 px of
    drift, i.e. most of a gutter, so deskew is not optional.
  * Pages are often split into TIERS by a full-width rule (news above,
    feuilleton/"podval" below). Reading order is: upper tier columns 1..6,
    then lower tier 1..6. A whole-height column crop would interleave two
    articles, which is why layout comes from a model probe, not a fixed grid.
  * Page 1 mixes a deep masthead, 2-column-wide ad stacks and 4 text columns;
    pages 3-4 are partly ads; issue 206 has a half-empty page.
  * The 6-page PDFs can contain BLANK versos (063 p6: only bleed-through).
    Detected via edge density (text pages 0.19-0.27, blank 0.009) and skipped.
  * Background is light grey, paper is yellow: paper is found by R-B > 12.

Pipeline per page:
  1. extract JPEG -> deskew -> crop to paper -> blank check
  2. layout probe (one call): rough blocks + issue date. The model's ORDER
     and KIND labels are not trusted (see _xy_cut, classify_ads)
  3. reading order by XY-cut on the boxes; stacked pieces of one column
     merged; boxes wider than a column split into real columns by pixel
     XY-cut (refine_block); edges snapped to the gutters
  3b. ads: one call with the numbered blocks drawn on the page; pure-ad
     blocks are skipped (INCLUDE_ADS)
  4. slice each block vertically at blank rows, with overlap; upscale
  5. transcribe each slice straight into MODERN Russian, printed line breaks
     kept, paragraph starts marked with a pilcrow
  6. stitch slices (fuzzy overlap removal) -> reflow lines into paragraphs
  7. join articles across columns, tiers and pages: a block whose first line
     is not a paragraph start continues the previous text paragraph (ads in
     between are skipped over), and a word hyphenated at a seam is rejoined.

Pages: blank versos are skipped, and the last remaining page of every PDF
with 4+ pages (the ads/notices page) is dropped; see DROP_LAST_PAGES.

Runaway output ("..........", a line repeated over and over): each slice's
output cap is ~4x what it can physically hold, junk is detected, resampled
once, then the slice is split in half; as a last resort the text is kept up
to the junk and marked [сбой распознавания]. Requests time out after 180 s;
a failed slice, page or issue is reported and the run carries on.

Every API result is cached in SQLite keyed by the hash of the exact bytes
sent, so an interrupted run resumes for free. Token usage is stored per call,
which is what --calibrate and the running cost counter read.

Install:  pip install google-genai pillow numpy pymupdf
API key:  set GEMINI_API_KEY in the environment (do not hard-code it).
"""

from __future__ import annotations

import os
import io
import re
import gc
import sys
import json
import time
import random
import sqlite3
import hashlib
import difflib
import asyncio
import argparse
import threading
import functools
from dataclasses import dataclass
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

try:
    import pymupdf
except ImportError:  # older PyMuPDF
    import fitz as pymupdf

Image.MAX_IMAGE_PIXELS = None

import logging
import warnings
logging.getLogger("google_genai.models").setLevel(logging.ERROR)
warnings.filterwarnings("ignore", message=".*automatic function calling.*")

# ===========================================================================
# CONFIGURATION
# ===========================================================================

ROOT_FOLDER = r"./data\Kiyvlyanin\01_Kiyvlyanin_1917"
OUTPUT_FOLDER = os.path.join(ROOT_FOLDER, "transcribed")
NEWSPAPER_TITLE = "Киевлянин"

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.8-flash"

# USD per 1M tokens. Intro rate runs through 31 Dec 2026; from 1 Jan 2027
# Google doubles it to 1.50 / 7.50. Thinking tokens are billed as output.
PRICE_IN = 0.75
PRICE_OUT = 3.75
PRICE_IN_2027 = 1.50
PRICE_OUT_2027 = 7.50

# Gemini 3 guidance is to leave temperature at its default (1.0); lowering it
# can cause looping. Repetition is caught by _looks_looped() instead.
TEMPERATURE = None
# gemini-3.8-flash rejects "minimal" (400: "Thinking level MINIMAL is not
# supported for this model"), so "low" is the cheapest level it accepts. If a
# level is rejected anyway, the next one up is used automatically, and the
# level that worked is what --batch-submit writes into the batch requests.
# Thinking tokens are billed as output AND count against the output cap, so
# THINKING_ALLOWANCE is added to every cap.
TRANSCRIBE_THINKING = "low"
THINKING_ALLOWANCE = 1536
PROBE_THINKING = "low"            # layout benefits from a little
MEDIA_RESOLUTION = "MEDIA_RESOLUTION_HIGH"   # ~1120 tokens per image on Gemini 3

MAX_OUTPUT_TOKENS = 8192
PROBE_MAX_OUTPUT_TOKENS = 8192
MAX_CONCURRENT_API_CALLS = 12
THREAD_POOL_SIZE = 12
MAX_RETRIES = 5

# --- geometry (measured, see module docstring) ----------------------------
DESKEW_RANGE_DEG = 2.0
DESKEW_FINE_STEP = 0.05
PAPER_RB_MIN = 12                 # paper is yellow, background grey/white
BLANK_EDGE_FRAC = 0.03            # page: text 0.19-0.27, blank verso 0.009
BLANK_SLICE_EDGE_FRAC = 0.012     # slice with less than this is not sent
COLUMN_PITCH_RANGE = (200, 300)   # measured ~245
SNAP_SEARCH_PX = 30
BLOCK_PAD_X = 4
BLOCK_PAD_Y = 6
LOCAL_PAD_X = 3
LOCAL_SNAP_PX = 14                # per-slice edge re-snap for residual warp
LOCAL_SNAP_MAX_W = 420            # only for single-column text blocks

# --- slicing ---------------------------------------------------------------
# Narrow column: 235 px x 2.0 = 470 px wide, 640 x 2.0 = 1280 px tall
# (~40 printed lines). Wider blocks get a lower scale and shorter slices so
# no slice sent exceeds SLICE_PIXEL_BUDGET.
UPSCALE_MAX = 2.0
SLICE_MAX_SENT_WIDTH = 1400
SLICE_MAX_NATIVE_H = 640
SLICE_PIXEL_BUDGET = 650_000
SLICE_OVERLAP_PX = 80             # ~5 lines at 16 px pitch
MIN_SLICE_H = 120
BLANK_ROW_SEARCH_PX = 90

# Drop the last page of every PDF (the ads/notices page). Blank versos are
# skipped anyway and do not count: in Issue 063 the PDF ends with a blank
# verso, so the page dropped is p5, the real last page. PDFs shorter than
# DROP_LAST_MIN_PAGES keep everything (Issue 206, the 2-page "suspension"
# issue, has news telegrams on its last page).
DROP_LAST_PAGES = 1
DROP_LAST_MIN_PAGES = 4

# --- runaway-output guards ------------------------------------------------
# A slice of ~40 printed lines is ~1500 characters (~450 tokens). The output
# cap is a multiple of what the slice can physically hold, so a model stuck
# writing "............" is cut off after a few thousand tokens instead of
# 8192, and is detected, retried and, failing that, cut at the start of the
# junk run. Nothing in a slice can stop the batch.
OUTPUT_CAP_FACTOR = 4.0
OUTPUT_CAP_MIN = 2048
DEGENERATE_RETRIES = 1            # one fresh sample before splitting the slice
HTTP_TIMEOUT_S = 180              # a hung request is abandoned and retried

# Skip these block kinds entirely (running head = "2  КІЕВЛЯНИНЪ  Среда..").
SKIP_KINDS = {"running_head", "masthead"}   # date comes from the probe
# Advertisements are not transcribed (saves ~10-15%). Set True to keep them;
# they are then fenced in <!-- ad --> comments.
INCLUDE_ADS = False
if not INCLUDE_ADS:
    SKIP_KINDS = SKIP_KINDS | {"ad"}
# These are transcribed but fenced in HTML comments so analysis can drop them.
FENCED_KINDS = {"ad", "masthead", "imprint", "table", "illustration"}

# --- batch mode (50% price, results within ~24 h) ----------------------------
# Requests carry the slice images inline (base64), so the JSONL files are
# large: ~4-5 MB per page. They are split into files of at most this size,
# one batch job each (the API limit is 2 GB; smaller files upload more
# reliably and let finished jobs be collected while others still run).
BATCH_MAX_FILE_MB = 400
BATCH_POLL_S = 120
BATCH_PRICE_FACTOR = 0.5

# --- dry-run estimation constants ------------------------------------------
EST_IMAGE_TOKENS = 1120           # Gemini 3, media_resolution HIGH
EST_PROMPT_TOKENS = 520
EST_LINE_PITCH = 16
EST_PX_PER_CHAR = 6.3
EST_CHARS_PER_TOKEN = 3.6         # modern Russian, Gemini tokenizer (rough)
EST_PROBE_OUT_TOKENS = 1800       # JSON + low thinking
EST_THINKING_TOKENS = 300         # per slice at "low" (a guess: --calibrate measures it)

# Bump when PROMPT/PROBE text changes: invalidates only those cached results.
PROMPT_VERSION = 3

# ===========================================================================

_client = None


def client():
    global _client
    if _client is None:
        if not API_KEY:
            raise SystemExit("GEMINI_API_KEY is not set. (Dry run and --debug --offline "
                             "need no key.)")
        from google import genai
        from google.genai import types
        _client = genai.Client(api_key=API_KEY,
                               http_options=types.HttpOptions(timeout=HTTP_TIMEOUT_S * 1000))
    return _client


def natural_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# CACHE + USAGE LEDGER
# ===========================================================================

class ResultCache:
    def __init__(self, path):
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS results (key TEXT PRIMARY KEY, kind TEXT, "
            "label TEXT, value TEXT, in_tok INTEGER, out_tok INTEGER, think_tok INTEGER, "
            "created REAL)")
        self._conn.commit()
        self.hits = self.misses = 0
        self.spent_in = self.spent_out = 0   # tokens actually billed this run
        self.seen_in = self.seen_out = 0     # billed + replayed from cache (for --calibrate)

    @staticmethod
    def key(kind, payload, *salt):
        h = hashlib.sha256()
        for s in (kind, PROMPT_VERSION, MODEL_ID, MEDIA_RESOLUTION, *salt):
            h.update(str(s).encode())
        h.update(payload)
        return h.hexdigest()

    def get(self, key):
        with self._lock:
            row = self._conn.execute(
                "SELECT value, in_tok, out_tok, think_tok FROM results WHERE key=?",
                (key,)).fetchone()
        if row is None:
            self.misses += 1
            return None
        self.hits += 1
        with self._lock:
            self.seen_in += row[1] or 0
            self.seen_out += (row[2] or 0) + (row[3] or 0)
        return row

    def put(self, key, kind, label, value, usage):
        i, o, t = usage
        with self._lock:
            self._conn.execute("INSERT OR REPLACE INTO results VALUES (?,?,?,?,?,?,?,?)",
                               (key, kind, label, value, i, o, t, time.time()))
            self._conn.commit()
            self.spent_in += i
            self.spent_out += o + t
            self.seen_in += i
            self.seen_out += o + t

    def count(self):
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]

    def close(self):
        with self._lock:
            self._conn.close()


CACHE = None


def cost(tok_in, tok_out, p_in=PRICE_IN, p_out=PRICE_OUT):
    return tok_in / 1e6 * p_in + tok_out / 1e6 * p_out


# ===========================================================================
# PDF -> PAGE IMAGES
# ===========================================================================

def pdf_page_jpegs(path):
    """Embedded JPEG bytes per page, untouched. Falls back to rendering only
    if a page is not a single image."""
    out = []
    with pymupdf.open(path) as doc:
        for page in doc:
            imgs = page.get_images(full=True)
            if len(imgs) == 1:
                info = doc.extract_image(imgs[0][0])
                if info and info.get("ext") in ("jpeg", "jpg", "png"):
                    out.append(info["image"])
                    continue
            pix = page.get_pixmap(dpi=200)
            out.append(pix.tobytes("jpeg"))
    return out


def pdf_page_count(path):
    with pymupdf.open(path) as doc:
        return doc.page_count


def is_blank_jpeg(jpeg_bytes):
    """Cheap blank-verso test on the raw page (no deskew): edge density of the
    paper area. Text pages measured 0.19-0.27, the blank verso 0.009."""
    with Image.open(io.BytesIO(jpeg_bytes)) as raw:
        small = raw.convert("RGB").reduce(2)
    arr = np.array(small)
    r0, r1, c0, c1 = _paper_bbox(arr)
    g = np.array(small.convert("L"))[r0 + 20:r1 - 20, c0 + 20:c1 - 20]
    # half resolution halves stroke widths; the gap is wide enough either way
    return edge_fraction(g) < BLANK_EDGE_FRAC


def select_pages(jpegs):
    """-> (keep, dropped, blank) as 0-based page indices.
    Blank versos are excluded first, then the last DROP_LAST_PAGES non-blank
    pages are dropped (only for PDFs with at least DROP_LAST_MIN_PAGES pages)."""
    blank = [i for i, j in enumerate(jpegs) if is_blank_jpeg(j)]
    nonblank = [i for i in range(len(jpegs)) if i not in blank]
    dropped = []
    if DROP_LAST_PAGES and len(jpegs) >= DROP_LAST_MIN_PAGES:
        dropped = nonblank[-DROP_LAST_PAGES:]
    keep = [i for i in nonblank if i not in dropped]
    return keep, dropped, blank


# ===========================================================================
# GEOMETRY
# ===========================================================================

def _otsu(a):
    hist, _ = np.histogram(a, bins=256, range=(0, 256))
    hist = hist.astype(np.float64)
    total, sum_all = hist.sum(), np.dot(np.arange(256), hist)
    sb = wb = 0.0
    best_v, best_t = 0.0, 127
    for t in range(256):
        wb += hist[t]
        if wb == 0:
            continue
        wf = total - wb
        if wf == 0:
            break
        sb += t * hist[t]
        v = wb * wf * ((sb / wb) - ((sum_all - sb) / wf)) ** 2
        if v > best_v:
            best_v, best_t = v, t
    return best_t


def _median_1d(x, k):
    xp = np.pad(x, k // 2, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(xp, k), axis=-1)


def _paper_bbox(rgb_arr):
    a = rgb_arr.astype(np.int16)
    mask = (a[..., 0] - a[..., 2]) > PAPER_RB_MIN
    rows = np.where(mask.mean(axis=1) > 0.5)[0]
    cols = np.where(mask.mean(axis=0) > 0.5)[0]
    H, W = mask.shape
    if len(rows) < H * 0.5 or len(cols) < W * 0.5:   # not a yellow sheet: use all
        return 0, H, 0, W
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def estimate_skew(gray_pil):
    """Median of local text-line angles over 480x480 tiles.

    A single whole-page estimate is unreliable here: the sheets are
    photographed and slightly warped, so headlines, ads and the half-empty
    pages pull a global row-profile maximum around by up to a degree
    (measured: the same page gave -0.2, +1.0 and -0.35 depending on the
    region). Each text-dense tile votes for its own angle; tiles without a
    clear peak abstain; the median is used. Residual warp is handled later by
    snapping every slice's left/right edge to the gutter locally."""
    W, H = gray_pil.size
    angs = np.arange(-DESKEW_RANGE_DEG, DESKEW_RANGE_DEG + 1e-6, 0.1)
    votes = []
    for y in range(int(H * .08), int(H * .92) - 480, 400):
        for x in range(int(W * .05), int(W * .95) - 480, 360):
            t = gray_pil.crop((x, y, x + 480, y + 480))
            if edge_fraction(np.array(t)) < 0.12:
                continue
            sc = np.array([(np.array(t.rotate(a, resample=Image.BILINEAR, fillcolor=255))
                            [40:-40, 40:-40] < 120).mean(axis=1).var() for a in angs])
            i = int(np.argmax(sc))
            if sc[i] > 1.5 * np.median(sc):
                votes.append(angs[i])
    return float(np.median(votes)) if len(votes) >= 2 else 0.0


def edge_fraction(gray):
    if gray.size == 0 or gray.shape[1] < 2:
        return 0.0
    return float((np.abs(np.diff(gray.astype(np.int16), axis=1)) > 40).mean())


@dataclass
class Page:
    rgb: Image.Image          # deskewed, cropped to paper
    gray: np.ndarray
    ink: int                  # Otsu threshold
    blank: bool
    angle: float
    edge: float


def prepare_page(jpeg_bytes):
    with Image.open(io.BytesIO(jpeg_bytes)) as raw:
        rgb = raw.convert("RGB")
    arr = np.array(rgb)
    r0, r1, c0, c1 = _paper_bbox(arr)
    paper_color = tuple(int(v) for v in np.median(arr[r0:r1:7, c0:c1:7].reshape(-1, 3), axis=0))

    angle = estimate_skew(rgb.convert("L"))
    if abs(angle) > 0.03:
        rgb = rgb.rotate(angle, resample=Image.BICUBIC, fillcolor=paper_color)
        arr = np.array(rgb)
        r0, r1, c0, c1 = _paper_bbox(arr)

    rgb = rgb.crop((c0, r0, c1, r1))
    gray = np.array(rgb.convert("L"))
    inner = gray[40:-40, 40:-40] if min(gray.shape) > 200 else gray
    edge = edge_fraction(inner)
    return Page(rgb, gray, _otsu(inner), edge < BLANK_EDGE_FRAC, angle, edge)


@dataclass
class Block:
    x0: int
    y0: int
    x1: int
    y1: int
    kind: str = "text"

    @property
    def w(self):
        return self.x1 - self.x0

    @property
    def h(self):
        return self.y1 - self.y0


def detect_gutters(gray, ink_thr, y_from, y_to, band=150):
    """Band-voted gutter search, then a regular grid is fitted to the votes:
    column pitch on these pages is constant (~245 px) even where individual
    gutters are filled by rules or tight setting."""
    H, W = gray.shape
    ink = gray < ink_thr
    votes, n_bands = [], 0
    for y in range(y_from, max(y_from + 1, y_to - band), band):
        n_bands += 1
        p = _median_1d(ink[y:y + band].mean(axis=0), 5)
        p = np.convolve(p, np.ones(5) / 5, mode="same")
        low = p < 0.015
        x = 0
        while x < W:
            if low[x]:
                s = x
                while x < W and low[x]:
                    x += 1
                if 4 <= x - s <= 60 and s > 20 and x < W - 20:
                    votes.append((s + x) // 2)
            x += 1
    if len(votes) < 3:
        return None
    votes = np.array(votes)
    best = (0, None, None)
    for pitch in range(COLUMN_PITCH_RANGE[0], COLUMN_PITCH_RANGE[1] + 1, 2):
        for phase in range(0, pitch, 3):
            d = np.abs(((votes - phase + pitch / 2) % pitch) - pitch / 2)
            s = int((d < 10).sum())
            if s > best[0]:
                best = (s, pitch, phase)
    _, pitch, phase = best
    if pitch is None:
        return None
    # refine phase on the inliers
    d = ((votes - phase + pitch / 2) % pitch) - pitch / 2
    phase = phase + float(np.median(d[np.abs(d) < 10]))
    grid = [phase + k * pitch for k in range(-2, W // pitch + 3)]
    grid = [int(g) for g in grid if 60 < g < W - 60]
    return grid, pitch


def fallback_layout(page, page_index):
    """Geometry-only layout: masthead/running head band + one block per
    column, full body height. Used for --dry-run and when the probe fails.
    It does NOT see tiers, so reading order on tiered pages will be wrong;
    the .md gets a warning when this is used for a real transcription."""
    H, W = page.gray.shape
    top = int(H * (0.20 if page_index == 0 else 0.035))
    bottom = int(H * 0.985)
    blocks = []
    if page_index == 0:
        blocks.append(Block(0, 0, W, top, "masthead"))
    g = detect_gutters(page.gray, page.ink, top, bottom)
    if g:
        grid, pitch = g
        xs = [max(0, grid[0] - pitch)] + grid + [min(W, grid[-1] + pitch)]
    else:
        xs = [int(W * i / 6) for i in range(7)]
    for a, b in zip(xs[:-1], xs[1:]):
        if b - a > 80:
            blocks.append(Block(a, top, b, bottom, "text"))
    return blocks


def _gutter_centre(prof, x, search, tol=0.02):
    """Centre of the emptiest run of columns within +-search of x. The centre
    of the gutter, not its edge: text margins are warped by a few px over a
    slice, so cutting at the edge of the white run clips letters further down."""
    W = len(prof)
    lo, hi = max(0, x - search), min(W - 1, x + search)
    if hi <= lo:
        return x
    seg = prof[lo:hi + 1]
    m = seg.min()
    cand = np.where(seg <= m + 0.005)[0] + lo
    c = int(cand[np.argmin(np.abs(cand - x))])
    a = b = c
    while a > lo and prof[a - 1] <= m + tol:
        a -= 1
    while b < hi and prof[b + 1] <= m + tol:
        b += 1
    return (a + b) // 2


def page_pitch(page):
    """Column pitch in px (measured ~245 on a 1560 px wide sheet)."""
    if getattr(page, "_pitch", None):
        return page._pitch
    H, W = page.gray.shape
    g = detect_gutters(page.gray, page.ink, int(H * .1), int(H * .95))
    page._pitch = g[1] if g else W / 6.4
    return page._pitch


def _find_gutters(page, x0, y0, x1, y1, band=100, support=0.9):
    """Column gutters running through the WHOLE height of a region.
    Each 100 px band votes with its low-ink runs (median filter erases the
    thin vertical rule printed in many gutters); a gutter needs a vote in
    >= 90% of the bands that carry ink. Needs >= 3 bands: inside one line of
    type the gaps between words look like gutters."""
    pitch = page_pitch(page)
    if x1 - x0 < 1.45 * pitch or y1 - y0 < 3 * band:
        return []
    ink = page.gray[y0:y1, x0:x1] < page.ink
    W = x1 - x0
    centers, inked = [], 0
    for y in range(0, ink.shape[0] - band // 2, band):
        sub = ink[y:y + band]
        if sub.mean() < 0.02:
            continue
        inked += 1
        prof = np.convolve(_median_1d(sub.mean(axis=0), 5), np.ones(3) / 3, mode="same")
        low = prof < 0.02
        xs, x = [], 0
        while x < W:
            if low[x]:
                a = x
                while x < W and low[x]:
                    x += 1
                if x - a >= 3 and a > 0.4 * pitch and x < W - 0.4 * pitch:
                    xs.append((a + x) // 2)
            x += 1
        centers.append(xs)
    if inked < 3:
        return []
    allc = sorted(c for xs in centers for c in xs)
    out = []
    i = 0
    while i < len(allc):
        j = i
        while j + 1 < len(allc) and allc[j + 1] - allc[i] <= 24:
            j += 1
        c = int(np.median(allc[i:j + 1]))
        votes = sum(1 for xs in centers if any(abs(v - c) <= 14 for v in xs))
        if votes >= support * inked and (not out or c - out[-1] > 0.5 * pitch):
            out.append(c)
        i = j + 1
    return [x0 + c for c in out]


def _hbands(page, x0, y0, x1, y1, min_h=4):
    """Horizontal white bands crossing the whole width of a region -> cut ys."""
    # 1.5% ink allowed: a vertical column rule crosses every row of a band
    # edges excluded: a sliver of the neighbouring column must not block a band
    m = min(14, (x1 - x0) // 10)
    rows = (page.gray[y0:y1, x0 + m:x1 - m] < page.ink).mean(axis=1) < 0.015
    cuts, y = [], 0
    while y < len(rows):
        if rows[y]:
            a = y
            while y < len(rows) and rows[y]:
                y += 1
            if y - a >= min_h and a > 0 and y < len(rows):
                cuts.append(y0 + (a + y) // 2)
        y += 1
    return cuts


def refine_block(page, b):
    """Split a block that is wider than one column into real columns.

    The probe often returns one box over two columns (Issue 060 p1: the
    lower half of columns 3-4 came back as one 2-column box), and a strip of
    two columns gets transcribed across the gutter, interleaving both. Pixel
    XY-cut: cut at white bands crossing the full width, then regroup
    consecutive pieces that share full-height gutters (coincidental white
    bands at the same height in both columns must not chop the columns
    apart), and split each such group into its columns. Pieces with no
    gutter (a multi-column headline or ad box) stay whole."""
    pitch = page_pitch(page)
    if b.w < 1.45 * pitch:
        return [b]
    ys = [b.y0] + _hbands(page, b.x0, b.y0, b.x1, b.y1) + [b.y1]
    pieces = [[a, c] for a, c in zip(ys[:-1], ys[1:]) if c - a > 8]
    # gutters per piece; None = too short to tell (< 3 bands)
    status = [_find_gutters(page, b.x0, a, b.x1, c) if c - a >= 300 else None
              for a, c in pieces]
    for k, st in enumerate(status):
        if st is None:
            for nb in (k + 1, k - 1):
                if 0 <= nb < len(pieces):
                    a, c = min(pieces[k][0], pieces[nb][0]), max(pieces[k][1], pieces[nb][1])
                    g = _find_gutters(page, b.x0, a, b.x1, c)
                    if g:
                        status[k] = g
                        break
            if status[k] is None:
                status[k] = []

    def same(g1, g2):
        return len(g1) == len(g2) and all(abs(u - v) <= 14 for u, v in zip(g1, g2))

    groups = []          # [y0, y1, gutters]
    for (a, c), g in zip(pieces, status):
        if groups and g and same(groups[-1][2], g):
            groups[-1][1] = c                     # same columns continue
        elif groups and not g and not groups[-1][2] and (c - a < 60 or
                                                          groups[-1][1] - groups[-1][0] < 60):
            groups[-1][1] = c                     # glue slivers of a wide block
        else:
            groups.append([a, c, g])              # wide pieces stay apart (ad boxes)
    # re-measure merged groups: the gutters of the whole group are the truth
    groups = [[a, c, _find_gutters(page, b.x0, a, b.x1, c) or g] for a, c, g in groups]
    out = []
    for ga, gb, gg in groups:
        if not gg:
            out.append(Block(b.x0, ga, b.x1, gb, b.kind))
            continue
        xs = [b.x0] + gg + [b.x1]
        for xa, xb in zip(xs[:-1], xs[1:]):
            out.append(Block(xa, ga, xb, gb, b.kind))
    return out


def snap_blocks(page, blocks):
    """Move each vertical edge of a column-width block to the ink minimum
    within +-SNAP_SEARCH_PX: model boxes are good to ~1-2% of page width,
    which is 15-30 px, i.e. enough to clip a letter or catch the next column."""
    H, W = page.gray.shape
    ink = page.gray < page.ink
    out = []
    for b in blocks:
        y0, y1 = max(0, b.y0), min(H, b.y1)
        if y1 - y0 < 20:
            continue
        prof = np.convolve(ink[y0:y1].mean(axis=0), np.ones(5) / 5, mode="same")

        x0, x1 = (_gutter_centre(prof, b.x0, SNAP_SEARCH_PX),
                  _gutter_centre(prof, b.x1, SNAP_SEARCH_PX))
        if x1 - x0 < 0.6 * b.w:          # snapping collapsed it: keep the original
            x0, x1 = b.x0, b.x1
        out.append(Block(max(0, x0 - BLOCK_PAD_X), max(0, y0 - BLOCK_PAD_Y),
                         min(W, x1 + BLOCK_PAD_X), min(H, y1 + BLOCK_PAD_Y), b.kind))
    return out


def ink_coverage(page, blocks):
    """Share of the page's ink that falls inside some block."""
    ink = page.gray < page.ink
    m = np.zeros_like(ink)
    for b in blocks:
        m[b.y0:b.y1, b.x0:b.x1] = True
    H, W = ink.shape
    core = (slice(int(H * .03), int(H * .97)), slice(int(W * .03), int(W * .97)))
    total = ink[core].sum()
    return float((ink & m)[core].sum() / total) if total else 1.0


def _row_cuts(gray_block, ink_thr, max_h):
    H = gray_block.shape[0]
    n = max(1, int(np.ceil(H / max_h)))
    if n == 1:
        return [0, H]
    step = H / n
    blank = (gray_block > ink_thr).mean(axis=1)
    cuts = [0]
    for k in range(1, n):
        target = int(k * step)
        lo = max(cuts[-1] + MIN_SLICE_H, target - BLANK_ROW_SEARCH_PX)
        hi = min(H - MIN_SLICE_H, target + BLANK_ROW_SEARCH_PX)
        if lo >= hi:
            continue
        win = blank[lo:hi + 1]
        cands = np.where(win >= win.max() - 0.01)[0] + lo
        cuts.append(int(cands[np.argmin(np.abs(cands - target))]))
    cuts.append(H)
    return cuts


def block_scale_and_height(width):
    scale = max(1.0, min(UPSCALE_MAX, SLICE_MAX_SENT_WIDTH / max(width, 1)))
    max_h = int(min(SLICE_MAX_NATIVE_H, SLICE_PIXEL_BUDGET / (width * scale * scale)))
    return scale, max(max_h, MIN_SLICE_H * 2)


def _encode(img, scale):
    if scale != 1.0:
        img = img.resize((int(img.width * scale), int(img.height * scale)), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=93, optimize=True)
    return buf.getvalue()


@dataclass
class Slice:
    data: bytes | None        # None = blank, not sent
    block: int
    part: int
    kind: str
    native_w: int
    native_h: int

    @property
    def est_chars(self):
        return (self.native_h / EST_LINE_PITCH) * (self.native_w / EST_PX_PER_CHAR)


def _local_edges(page, b, y0, y1, search=LOCAL_SNAP_PX):
    """Re-snap a column's left/right edge on just this slice's rows. Over a
    640 px slice residual warp/skew is at most ~10 px, so the gutter is a
    clean ink minimum here even where it drifts over the whole column."""
    ink = page.gray[y0:y1] < page.ink
    H, W = page.gray.shape
    prof = np.convolve(ink.mean(axis=0), np.ones(3) / 3, mode="same")

    x0 = _gutter_centre(prof, b.x0 + BLOCK_PAD_X, search) - LOCAL_PAD_X
    x1 = _gutter_centre(prof, b.x1 - BLOCK_PAD_X, search) + LOCAL_PAD_X
    if x1 - x0 < 0.75 * b.w:
        return b.x0, b.x1
    return max(0, x0), min(W, x1)


def slice_blocks(page, blocks):
    out = []
    for bi, b in enumerate(blocks):
        if b.kind in SKIP_KINDS:
            continue
        scale, max_h = block_scale_and_height(b.w)
        g = page.gray[b.y0:b.y1, b.x0:b.x1]
        cuts = _row_cuts(g, page.ink, max_h - SLICE_OVERLAP_PX)
        for i in range(len(cuts) - 1):
            top = max(0, cuts[i] - (SLICE_OVERLAP_PX if i else 0))
            bot = cuts[i + 1]
            sub = g[top:bot]
            if edge_fraction(sub) < BLANK_SLICE_EDGE_FRAC:
                out.append(Slice(None, bi, i + 1, b.kind, b.w, bot - top))
                continue
            x0, x1 = b.x0, b.x1
            if b.kind == "text" and b.w < LOCAL_SNAP_MAX_W:
                x0, x1 = _local_edges(page, b, b.y0 + top, b.y0 + bot)
            crop = page.rgb.crop((x0, b.y0 + top, x1, b.y0 + bot))
            out.append(Slice(_encode(crop, scale), bi, i + 1, b.kind, x1 - x0, bot - top))
    return out


# ===========================================================================
# GEMINI
# ===========================================================================

_THINKING_MODE = "level"   # "budget" only if this SDK build lacks thinking_level
_LEVELS = ["minimal", "low", "medium", "high"]
_level_up = {}             # rejected level -> next level to try
_level_lock = threading.Lock()


def effective_level(level):
    with _level_lock:
        while level in _level_up:
            level = _level_up[level]
    return level


def _config(max_tokens, thinking, json_mode=False):
    from google.genai import types
    # no tools are used; disabling AFC also silences the SDK's
    # "Direct use of automatic function calling ... not recommended" warning
    kw = {"max_output_tokens": max_tokens,
          "automatic_function_calling": types.AutomaticFunctionCallingConfig(disable=True)}
    if TEMPERATURE is not None:
        kw["temperature"] = TEMPERATURE
    try:
        kw["media_resolution"] = getattr(types.MediaResolution, MEDIA_RESOLUTION)
    except AttributeError:
        pass
    if json_mode:
        kw["response_mime_type"] = "application/json"
    if _THINKING_MODE == "level":
        kw["thinking_config"] = types.ThinkingConfig(thinking_level=effective_level(thinking))
    elif _THINKING_MODE == "budget":
        kw["thinking_config"] = types.ThinkingConfig(thinking_budget=0 if thinking == "minimal" else 1024)
    return types.GenerateContentConfig(**kw)


def _call(image_bytes, prompt, max_tokens, thinking, json_mode=False):
    """Returns (text, truncated, (in_tok, out_tok, think_tok))."""
    global _THINKING_MODE
    from google.genai import types
    while True:
        try:
            cfg = _config(max_tokens, thinking, json_mode)
            resp = client().models.generate_content(
                model=MODEL_ID,
                contents=[types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"), prompt],
                config=cfg)
            break
        except Exception as e:
            msg = str(e).lower()
            if "thinking level" in msg and "not supported" in msg and _THINKING_MODE == "level":
                cur = effective_level(thinking)
                i = _LEVELS.index(cur) if cur in _LEVELS else len(_LEVELS) - 1
                if i + 1 >= len(_LEVELS):
                    raise
                with _level_lock:
                    if cur not in _level_up:          # another thread may have done it
                        _level_up[cur] = _LEVELS[i + 1]
                        print(f"  [info] model rejects thinking level '{cur}', "
                              f"using '{_LEVELS[i + 1]}'")
                continue
            if _THINKING_MODE == "level" and ("extra_forbidden" in msg or isinstance(e, TypeError)) \
                    and "thinking" in msg:
                _THINKING_MODE = "budget"             # very old SDK without thinking_level
                print("  [info] SDK has no thinking_level; using thinking_budget")
                continue
            raise
    text = (resp.text or "").strip()
    truncated = False
    try:
        fr = resp.candidates[0].finish_reason
        truncated = str(fr).upper().endswith("MAX_TOKENS")
    except Exception:
        pass
    u = resp.usage_metadata
    usage = (getattr(u, "prompt_token_count", 0) or 0,
             getattr(u, "candidates_token_count", 0) or 0,
             getattr(u, "thoughts_token_count", 0) or 0)
    return text, truncated, usage


PROBE_PROMPT = """This is one full page of the Kiev daily newspaper «Киевлянин» (1917), \
a 6-column broadsheet. Do NOT transcribe it. Describe its layout as JSON:

{"blank": <bool>, "date": "<issue date as printed, e.g. 1 марта 1917, or null>",
 "blocks": [{"box_2d": [ymin, xmin, ymax, xmax], "kind": "<kind>"}, ...]}

box_2d is normalised to 0-1000 on both axes.
kind is one of: masthead, running_head, headline, text, ad, table, imprint, illustration.

How to cut the page into blocks (reading order is worked out by a program from the \
coordinates, so list them in any order):
- Make blocks as LARGE as possible. A "text" block is ONE column of running text, from \
where that column starts down to where it ends or is interrupted by a full-width \
horizontal rule or by something spanning several columns. Do NOT start a new block at \
each article or heading inside a column: a column holding five articles is one block.
- A text block must never span two text columns.
- Pages are often split into tiers by a full-width horizontal rule (e.g. a feuilleton \
under the line). Read every column of the upper tier left to right, then every column \
of the lower tier left to right.
- A headline or notice spanning several columns is its own block, listed before the \
columns it sits above.
- Advertisements: one block per column-width stack of ads; a multi-column ad box is \
one block. Use kind "ad" for commercial advertising, shop and doctor notices, theatre, \
concert, cinema and circus bills, lost-and-found and price lists. Official announcements, \
appeals (воззвания), obituaries and editorial notices are "text", not "ad".
- running_head is the single line at the very top of pages 2+ (page number, paper name, \
date). masthead is the title area of page 1. imprint is the publisher/printer line at \
the foot.
- Together the blocks must cover ALL printed matter on the page. Blocks must not overlap.
- If the page carries no printed text (a blank verso, only show-through from the other \
side), return {"blank": true, "date": null, "blocks": []}.
Output the JSON object only."""


def _parse_probe(raw):
    """Lenient JSON: the model sometimes returns a trailing comma or a reply
    cut short (Issue 069 p4: "Expecting property name ... char 2907"). Try
    strict JSON, then without trailing commas, then pull every box_2d out
    with a regex so a damaged reply still yields its blocks."""
    m = re.search(r"\{.*\}", raw, re.S)
    txt = m.group(0) if m else raw
    for cand in (txt, re.sub(r",\s*([}\]])", r"\1", txt)):
        try:
            return json.loads(cand)
        except Exception:
            pass
    blocks = [{"box_2d": [float(a), float(b), float(c), float(d)], "kind": k or "text"}
              for a, b, c, d, k in re.findall(
                  r'"box_2d"\s*:\s*\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\]'
                  r'(?:\s*,\s*"kind"\s*:\s*"(\w+)")?', raw)]
    date = re.search(r'"date"\s*:\s*"([^"]*)"', raw)
    blank = re.search(r'"blank"\s*:\s*true', raw)
    if not blocks and not blank:
        raise ValueError("unparseable probe reply")
    return {"blank": bool(blank), "date": date.group(1) if date else None, "blocks": blocks}


def layout_probe(page, label):
    img = page.rgb.copy()
    img.thumbnail((1600, 2400), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    data = buf.getvalue()
    key = ResultCache.key("probe", data)
    row = CACHE.get(key)
    if row:
        try:
            res = json.loads(row[0])
            return None if res.get("failed") else res
        except Exception:
            pass
    last = None
    for attempt in range(4):
        try:
            raw, _, usage = _call(data, PROBE_PROMPT, PROBE_MAX_OUTPUT_TOKENS, PROBE_THINKING,
                                  json_mode=True)
            d = _parse_probe(raw)
            blocks = []
            for b in d.get("blocks", []):
                y0, x0, y1, x1 = [float(v) for v in b["box_2d"]]
                if not (0 <= x0 < x1 <= 1000 and 0 <= y0 < y1 <= 1000):
                    continue
                blocks.append({"box_2d": [y0, x0, y1, x1], "kind": str(b.get("kind", "text"))})
            res = {"blank": bool(d.get("blank", False)), "date": d.get("date"), "blocks": blocks}
            if not res["blank"] and not blocks:
                raise ValueError("no blocks returned")
            CACHE.put(key, "probe", label, json.dumps(res, ensure_ascii=False), usage)
            return res
        except Exception as e:
            last = e
            time.sleep(2 ** attempt)
    print(f"  [probe failed on {label}: {last}] using geometric fallback")
    # remembered, so every later run (batch submit, assembly) takes the same
    # fallback layout and cuts the same strips instead of retrying
    CACHE.put(key, "probe", label, json.dumps({"failed": True}), (0, 0, 0))
    return None


def _cut(boxes, lo, hi, gap):
    """Split boxes along one axis (lo/hi = index of start/end coordinate)
    wherever the next box starts at least `gap` after everything before it
    has ended (a negative gap tolerates overlapping model boxes)."""
    srt = sorted(boxes, key=lambda b: b[lo])
    groups, cur, reach = [], [srt[0]], srt[0][hi]
    for b in srt[1:]:
        if b[lo] >= reach + gap:
            groups.append(cur)
            cur = [b]
        else:
            cur.append(b)
        reach = max(reach, b[hi])
    groups.append(cur)
    return groups


def _xy_cut(boxes):
    """Reading order by recursive XY-cut, in the probe's 0-1000 coordinates.

    The model's own block order cannot be trusted: on Issue 060 p2 it
    returned 49 article-sized fragments sorted top-to-bottom ACROSS the
    columns, so column 3's first line was glued to the middle of column 2.
    Geometry gives the order instead: split at any horizontal gap no block
    crosses (tiers, full-width headlines; checked first), otherwise at any
    vertical gap (columns, left to right), and recurse. Model boxes overlap
    their neighbours by up to ~1.5% of the page, so column cuts tolerate
    that; a region that still cannot be split is retried with a tolerant
    horizontal cut before falling back to top-to-bottom order.
    Boxes are [y0, x0, y1, x1, kind]."""
    if len(boxes) <= 1:
        return boxes
    for lo, hi, gap in ((0, 2, 2.0), (1, 3, -15.0), (0, 2, -10.0)):
        groups = _cut(boxes, lo, hi, gap)
        if len(groups) > 1:
            return [x for g in groups for x in _xy_cut(g)]
    return sorted(boxes, key=lambda b: (b[0], b[1]))


def _merge_column_runs(boxes, max_gap=30.0, min_overlap=0.7):
    """Consecutive blocks (in reading order) stacked in the same column are
    merged into one: the probe tends to cut a column at every article, which
    makes tiny slices (one was 18 px tall) and breaks the column's text flow
    into pieces. Ads stay separate so they can be skipped."""
    out = []
    for b in boxes:
        if out:
            a = out[-1]
            ov = min(a[3], b[3]) - max(a[1], b[1])
            narrow = min(a[3] - a[1], b[3] - b[1])
            if (a[4] in MERGEABLE_KINDS and b[4] in MERGEABLE_KINDS
                    and narrow > 0 and ov >= min_overlap * narrow
                    and -15 <= b[0] - a[2] <= max_gap
                    and abs((a[3] - a[1]) - (b[3] - b[1])) < 0.35 * max(a[3] - a[1], b[3] - b[1])):
                out[-1] = [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]),
                           "text" if a[4] != b[4] else a[4]]
                continue
        out.append(list(b))
    return out


MERGEABLE_KINDS = {"text", "headline"}


def probe_to_blocks(page, probe, page_no=None):
    H, W = page.gray.shape
    boxes = []
    for b in probe["blocks"]:
        y0, x0, y1, x1 = b["box_2d"]
        kind = b["kind"] if b["kind"] in KIND_DESC or b["kind"] in SKIP_KINDS | {"running_head"} \
            else "text"
        # the running head on pages 2+ is sometimes labelled "text"
        if page_no and page_no > 1 and y1 <= 45 and (y1 - y0) <= 25:
            kind = "running_head"
        boxes.append([y0, x0, y1, x1, kind])
    boxes = _merge_column_runs(_xy_cut(boxes))
    blocks = []
    for y0, x0, y1, x1, kind in boxes:
        b = Block(int(x0 / 1000 * W), int(y0 / 1000 * H), int(x1 / 1000 * W),
                  int(y1 / 1000 * H), kind)
        # page 1: the full-width band at the top is the masthead whatever
        # the model called it
        if page_no == 1 and y0 < 40 and (x1 - x0) > 800 and y1 < 260:
            b.kind = "masthead"
        if b.kind in SKIP_KINDS:
            blocks.append(b)
            continue
        snapped = snap_blocks(page, [b])
        blocks.extend(refine_block(page, snapped[0]) if snapped else [b])
    return blocks


ADS_PROMPT = """This is a page of the Kiev newspaper «Киевлянин» (1917). Red numbered \
boxes mark blocks of the page.

Which boxes contain ONLY advertising? Advertising means: commercial ads, shop, firm, \
bank and doctor notices, theatre, concert, cinema and circus bills, lost-and-found, \
rentals, price lists.
NOT advertising: news, articles, telegrams, chronicle, official announcements and \
orders, appeals (воззвания), obituaries, letters, editorial notices. A box that holds \
any such text together with ads is NOT advertising.

Answer as JSON only: {"ads": [<box numbers>]}"""


def classify_ads(page, blocks, label):
    """One cheap call per page: the page with the final blocks drawn and
    numbered, and the model names the pure-advertising boxes. The probe's own
    "kind" field proved useless (every block on Issue 060 p1 came back as
    "text", theatre bills included)."""
    cand = [i for i, b in enumerate(blocks) if b.kind in ("text", "headline")]
    if not cand or INCLUDE_ADS:
        return blocks
    img = page.rgb.copy()
    d = ImageDraw.Draw(img)
    try:
        from PIL import ImageFont
        font = ImageFont.load_default(size=44)
    except Exception:
        font = None
    for i in cand:
        b = blocks[i]
        d.rectangle((b.x0 + 3, b.y0 + 3, b.x1 - 3, b.y1 - 3), outline=(230, 0, 0), width=4)
        d.rectangle((b.x0 + 6, b.y0 + 6, b.x0 + 70, b.y0 + 56), fill=(230, 0, 0))
        d.text((b.x0 + 12, b.y0 + 8), str(i), fill=(255, 255, 255), font=font)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    data = buf.getvalue()
    key = ResultCache.key("ads", data)
    row = CACHE.get(key)
    ads = None
    if row:
        try:
            ads = json.loads(row[0])
        except Exception:
            ads = None
    if ads is None:
        for attempt in range(3):
            try:
                raw, _, usage = _call(data, ADS_PROMPT, 2048, PROBE_THINKING, json_mode=True)
                ads = [int(x) for x in json.loads(re.search(r"\{.*\}", raw, re.S).group(0))["ads"]]
                CACHE.put(key, "ads", label, json.dumps(ads), usage)
                break
            except Exception as e:
                last = e
                time.sleep(2 ** attempt)
        else:
            print(f"  [ad classification failed on {label}: {last}] keeping all blocks")
            CACHE.put(key, "ads", label, "[]", (0, 0, 0))   # stay consistent later
            return blocks
    for i in ads:
        if i in cand:
            blocks[i].kind = "ad"
    return blocks


KIND_DESC = {
    "text": "one column of running text",
    "headline": "a headline or notice spanning several columns",
    "ad": "advertisements",
    "masthead": "the masthead (title area) of page 1",
    "imprint": "the publisher/printer imprint",
    "table": "a table",
    "illustration": "an illustration with caption",
}

TRANSCRIBE_PROMPT = """This image is a horizontal strip of the Kiev newspaper «Киевлянин», \
1917: {desc}, part {part}. It is printed in pre-1918 Russian orthography.

Transcribe it into MODERN Russian orthography.

Orthography — change spelling only, never words, grammar, word order or style:
- ѣ→е, і→и, ѳ→ф, ѵ→и; drop word-final ъ (keep ъ inside words: объявление, съезд).
- -аго/-яго → -ого/-его; -ыя/-ія → -ые/-ие (adjective plurals); ея → её; онѣ → они;
  одне → одни; prefixes без-/воз-/из-/раз-/чрез- → бес-/вос-/ис-/рас-/черес- before \
a voiceless consonant.
- Keep names, numbers, dates (old style), abbreviations and quotations as printed; \
only their spelling is modernised. Keep Ukrainian, Polish or Latin-script words as printed.

Layout — this output is stitched to neighbouring strips by a program, so:
- One printed line = one output line. Keep the printed line breaks.
- If a word is hyphenated at the end of a line, write the whole word on the first \
line and continue the next line after it. Exception: if the LAST line of the image \
ends with a broken word, write the fragment with a trailing hyphen.
- Start every paragraph-initial (indented) line with the character ¶ followed by a space. \
Also use ¶ for a signature/byline line and for the first line of each separate ad.
- Article headings: a line starting with "### ". Sub-headings, rubrics and datelines \
set as headings: "#### ".
- The strip may begin or end mid-sentence: transcribe only what is visible.
- Ignore cut-off letters at the left or right edge that belong to a neighbouring column.
- Illegible, torn or stained spans: [нрзб]. Never guess, never summarise, never repeat \
a line, never add anything that is not printed.
- Tables: one row per line, cells separated by " | ". Dot leaders in tables and price lists (……….) are written as a single "…". Never write long runs of dots, dashes or any repeated character; if a stretch is unreadable write [нрзб] once.

Output the transcription only — no commentary, no code fences."""


def _looks_looped(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    run = 1
    for a, b in zip(lines, lines[1:]):
        run = run + 1 if (a == b and len(a) > 3) else 1
        if run >= 4:
            return True
    return False


_RUN_SAME = re.compile(r"(\S)\1{39,}")            # 40+ of one character: "......"
_RUN_PATTERN = re.compile(r"(.{2,12}?)\1{11,}")    # 12+ repeats: ". . . ", "-–-–", "и и и"


_CHATTER = re.compile(
    r"\b(Line \d+\s*:|Let'?s|Let me|Wait|Check|Okay|Hmm|instructions?|transcri\w*|"
    r"moderni[sz]\w*|orthograph\w*|hyphenat\w*|the (?:first|last|next) line)\b|->")


def _chatter_at(text):
    """The model sometimes reasons in its visible answer instead of only
    transcribing (seen on Issue 060: 'Wait, instructions: ... Let's
    transcribe line by line. Line 1: ...'). Two or more English meta-words
    in a Russian transcription is treated as a failed sample."""
    hits = list(_CHATTER.finditer(text))
    return hits[0].start() if len(hits) >= 2 else None


def _degenerate_at(text, est_chars):
    """Index where degenerate output starts, or None if the text is sane.
    Legitimate dot leaders are 5-30 dots, so single-character runs only count
    from 40; multi-character patterns are checked after squeezing runs."""
    c = _chatter_at(text)
    if c is not None:
        return c
    m = _RUN_SAME.search(text)
    if m:
        return m.start()
    squeezed = re.sub(r"(\S)\1{3,}", r"\1\1\1", text)
    m = _RUN_PATTERN.search(squeezed)
    if m and len(m.group(1).strip()) > 0:
        # map back approximately: search the repeated unit in the original
        unit = m.group(1)
        i = text.find(unit * 4)
        return i if i >= 0 else max(0, len(text) - len(squeezed) + m.start())
    if _looks_looped(text):
        lines = text.splitlines()
        for k in range(len(lines) - 3):
            if lines[k].strip() and lines[k] == lines[k + 1] == lines[k + 2] == lines[k + 3]:
                return len("\n".join(lines[:k]))
    if est_chars and len(text) > est_chars * 3 + 600:
        return int(est_chars * 1.6)
    return None


def _cap_for(est_chars):
    return int(max(OUTPUT_CAP_MIN, est_chars / EST_CHARS_PER_TOKEN * OUTPUT_CAP_FACTOR + 512)
               + THINKING_ALLOWANCE)


def _split_bytes(image_bytes):
    with Image.open(io.BytesIO(image_bytes)) as img:
        g = np.array(img.convert("L"))
        H = g.shape[0]
        blank = (g > _otsu(g)).mean(axis=1)
        lo, hi = int(H * .35), int(H * .65)
        cut = lo + int(np.argmax(blank[lo:hi]))
        top = _encode(img.crop((0, 0, img.width, cut)), 1.0)
        bot = _encode(img.crop((0, max(0, cut - 2 * SLICE_OVERLAP_PX), img.width, H)), 1.0)
    return top, bot


def transcribe(image_bytes, kind, part, label, est_chars=0.0, depth=0):
    """One slice -> text. Never raises.

    Failure ladder for runaway output ("..........", a line repeated, text far
    longer than the slice can hold, or hitting the output cap):
      1. up to DEGENERATE_RETRIES fresh samples of the same slice;
      2. split the slice in half at its blankest row and do each half;
      3. at the bottom (depth 2) keep the text up to where the junk starts and
         mark the cut with [сбой распознавания] — searchable in the .md.
    Junk is never cached, so a later re-run tries the slice again from step 1;
    the cut fallback at step 3 is cached, so it is not paid for twice."""
    key = ResultCache.key("slice", image_bytes, kind, part)
    row = CACHE.get(key)
    if row:
        return row[0]
    prompt = TRANSCRIBE_PROMPT.format(desc=KIND_DESC.get(kind, "a block of text"), part=part)
    cap = _cap_for(est_chars)
    last_err, best_bad = None, None
    bad_samples = 0
    for attempt in range(MAX_RETRIES + DEGENERATE_RETRIES):
        try:
            text, truncated, usage = _call(image_bytes, prompt, cap, TRANSCRIBE_THINKING)
        except Exception as e:
            last_err = e
            wait = min(2 ** attempt * 2, 60)
            print(f"  [retry {attempt + 1}] {label} p{part}: {type(e).__name__}: "
                  f"{str(e)[:160]} — {wait}s")
            time.sleep(wait)
            continue
        text = re.sub(r"^```\w*\n?|\n?```$", "", text).strip()
        bad_at = _degenerate_at(text, est_chars)
        if bad_at is None and not truncated:
            CACHE.put(key, "slice", f"{label} p{part}", text, usage)
            return text
        # junk: pay for it, do not cache it
        with CACHE._lock:
            CACHE.spent_in += usage[0]
            CACHE.spent_out += usage[1] + usage[2]
        cut = text[:bad_at] if bad_at is not None else text
        if best_bad is None or len(cut) > len(best_bad):
            best_bad = cut
        bad_samples += 1
        why = "runaway output" if bad_at is not None else "hit output cap"
        print(f"  [{why}] {label} p{part} (sample {bad_samples})")
        if bad_samples > DEGENERATE_RETRIES:
            break

    if best_bad is None:
        return f"[API_ERROR: {last_err}]"
    if depth < 2:
        print(f"  [split] {label} p{part}: transcribing the two halves separately")
        a, b = _split_bytes(image_bytes)
        parts = [transcribe(a, kind, f"{part}a", label, est_chars / 2, depth + 1),
                 transcribe(b, kind, f"{part}b", label, est_chars / 2, depth + 1)]
        if any(t.startswith("[API_ERROR") for t in parts):
            return next(t for t in parts if t.startswith("[API_ERROR"))
        text = "\n".join(stitch_lines([_lines(t) for t in parts]))
    else:
        text = best_bad.rstrip() + "\n[сбой распознавания]"
    CACHE.put(key, "slice", f"{label} p{part}", text, (0, 0, 0))
    return text


# ===========================================================================
# STITCHING, REFLOW, ARTICLE JOINING
# ===========================================================================

PILCROW = "¶"


def _lines(text):
    if text.startswith("[API_ERROR"):
        return [text]
    out = []
    for l in text.splitlines():
        l = l.rstrip()
        if not l.strip():
            continue
        s = re.sub(r"\s*([.…·_])\1{3,}\s*", " … ", l.strip()).strip()
        s = re.sub(r"(…\s*){2,}", "… ", s).strip()
        if s == PILCROW:               # stray marker on its own line
            out.append(PILCROW + " ")
            continue
        out.append(s)
    # merge a lone "¶ " with the line after it
    merged = []
    for l in out:
        if merged and merged[-1] == PILCROW + " ":
            merged[-1] = PILCROW + " " + l.lstrip(PILCROW + " ")
        else:
            merged.append(l)
    return merged


def _norm(l):
    l = l.lower().replace("\u00ad", "").lstrip("¶#").strip()
    l = re.sub(r"[«»\"“”„‘’'*]", "", l)
    l = re.sub(r"[-—–]\s*$", "", l)
    return re.sub(r"\s+", " ", l).strip()


def stitch_lines(parts, window=14, min_chars=20, slack=5, fallback=0.85):
    """Joins the vertical slices of one block, removing the deliberate overlap
    (same approach as the Znamya Truda pipeline: longest identical run near
    the seam, measured in characters; the LATER slice's copy is kept because
    the earlier slice's last line sits on the crop edge)."""
    parts = [p for p in parts if p and not p[0].startswith("[API_ERROR")]
    if not parts:
        return []
    acc = list(parts[0])
    for cur in parts[1:]:
        if not cur:
            continue
        tail, head = acc[-window:], cur[:window]
        na, nb = [_norm(l) for l in tail], [_norm(l) for l in head]
        m = difflib.SequenceMatcher(None, na, nb, autojunk=False) \
            .find_longest_match(0, len(na), 0, len(nb))
        chars = sum(len(na[m.a + i]) for i in range(m.size))
        if m.size and m.b <= slack and m.a + m.size >= len(tail) - slack and chars >= min_chars:
            keep = cur[m.b:]
            # the later slice cannot know whether its first line is indented
            # if the indent was above its crop; inherit the earlier marker
            first_old = acc[len(acc) - len(tail) + m.a]
            if first_old.startswith(PILCROW) and not keep[0].startswith(PILCROW):
                keep = [PILCROW + " " + keep[0]] + keep[1:]
            acc = acc[:len(acc) - len(tail) + m.a] + keep
            continue
        best_k, best_r = 0, 0.0
        for k in range(1, min(window, len(acc), len(cur)) + 1):
            t, h = " ".join(na[-k:]), " ".join(nb[:k])
            if len(t) < 40 or len(h) < 40:
                continue
            r = difflib.SequenceMatcher(None, t, h).ratio()
            if r > best_r:
                best_k, best_r = k, r
        if best_k and best_r > fallback:
            acc = acc[:-best_k] + cur[best_k:]
        else:
            acc.extend(cur)
    return acc


_HYPHEN_END = re.compile(r"[A-Za-zА-Яа-яЁё][-‐\u00ad]$")


def _join(a, b):
    if _HYPHEN_END.search(a) and b[:1].islower():
        return a[:-1] + b
    return a + " " + b


def reflow(lines):
    """Printed lines -> [('h3'|'h4'|'p', text)], plus whether the block opens
    mid-paragraph (its first line is not a paragraph start)."""
    paras, cur, opens_mid = [], None, None
    for l in lines:
        if l.startswith("#"):
            if cur is not None:
                paras.append(["p", cur])
                cur = None
            lvl = "h3" if l.startswith("### ") or not l.startswith("####") else "h4"
            paras.append([lvl, l.lstrip("#").strip()])
            if opens_mid is None:
                opens_mid = False
            continue
        if l.startswith(PILCROW):
            if cur is not None:
                paras.append(["p", cur])
            cur = l.lstrip(PILCROW).strip()
            if opens_mid is None:
                opens_mid = False
            continue
        if cur is None:
            cur = l
            if opens_mid is None:
                opens_mid = True
        else:
            cur = _join(cur, l)
    if cur is not None:
        paras.append(["p", cur])
    return paras, bool(opens_mid)


@dataclass
class BlockText:
    kind: str
    paras: list
    opens_mid: bool
    page: int
    error: bool = False


def _is_open(para):
    """Can the next column's unindented first line continue this paragraph?
    Short closed lines are signatures/datelines ("А. Енох", "Рус. Инв.")
    and end an article, so nothing is appended to them."""
    if _HYPHEN_END.search(para):
        return True
    return len(para) >= 60


def assemble_issue(blocks):
    """Builds the issue's Markdown. Text flows across columns, tiers and pages:
    a text block that opens mid-paragraph is appended to the last open text
    paragraph, even if ads, a page break or a running head lie between them."""
    items = []                 # ['p'|'h3'|'h4'|'raw', text]
    last_text_para = None      # index into items
    current_page = None
    for bt in blocks:
        if bt.page != current_page:
            current_page = bt.page
            items.append(["raw", f"<!-- стр. {bt.page} -->"])
        if bt.error:
            items.append(["raw", "> ⚠ часть блока не распознана (ошибка API) — перезапустите скрипт"])
        if not bt.paras:
            continue
        if bt.kind in FENCED_KINDS:
            items.append(["raw", f"<!-- {bt.kind} -->"])
            items.extend([list(p) for p in bt.paras])
            items.append(["raw", f"<!-- /{bt.kind} -->"])
            continue
        paras = [list(p) for p in bt.paras]
        if (bt.opens_mid and last_text_para is not None and paras[0][0] == "p"
                and _is_open(items[last_text_para][1])):
            items[last_text_para][1] = _join(items[last_text_para][1], paras[0][1])
            paras = paras[1:]
        for p in paras:
            items.append(p)
            last_text_para = len(items) - 1 if p[0] == "p" else None
    out = []
    for kind, text in items:
        if kind == "h3":
            out.append(f"### {text}")
        elif kind == "h4":
            out.append(f"#### {text}")
        else:
            out.append(text)
    return "\n\n".join(out)


# ===========================================================================
# PAGE / ISSUE
# ===========================================================================

async def _in_pool(pool, fn, *a):
    return await asyncio.get_running_loop().run_in_executor(pool, functools.partial(fn, *a))


async def _api(sem, pool, fn, *a):
    async with sem:
        return await _in_pool(pool, fn, *a)


async def process_page(jpeg, page_no, label, sem, pool):
    """Returns (list[BlockText], date or None, notes). Never raises: a page
    that fails for any reason becomes an error marker, the issue is written as
    .partial, and the run moves on."""
    try:
        return await _process_page(jpeg, page_no, label, sem, pool)
    except Exception as e:
        print(f"  [page failed] {label} p{page_no}: {type(e).__name__}: {e}")
        return ([BlockText("text", [], False, page_no, True)], None,
                [f"стр. {page_no}: ошибка обработки ({type(e).__name__}) — перезапустите"])


async def layout_page(jpeg, page_no, label, sem, pool):
    """Deskew, probe, snap, slice. -> (blocks, slices, date, notes); blocks is
    None for a blank page. Deterministic, so the slices (and so the cache
    keys) are identical in --batch-submit and in the later assembly run."""
    page = await _in_pool(pool, prepare_page, jpeg)
    notes = []
    if page.blank:
        return None, [], None, [f"стр. {page_no}: пустая страница (оборот), пропущена"]

    probe = await _api(sem, pool, layout_probe, page, f"{label} p{page_no}")
    if probe and probe["blank"]:
        return None, [], None, [f"стр. {page_no}: пустая по оценке модели, пропущена"]
    if probe:
        blocks = probe_to_blocks(page, probe, page_no)   # snapped inside
        cov = ink_coverage(page, blocks)
        if cov < 0.80:
            notes.append(f"стр. {page_no}: блоки разметки покрывают лишь {cov:.0%} текста — "
                         f"проверьте (--debug)")
        date = probe.get("date")
    else:
        blocks = snap_blocks(page, fallback_layout(page, page_no - 1))
        notes.append(f"стр. {page_no}: разметка по геометрии (без модели) — порядок "
                     f"чтения на ярусных полосах может быть нарушен")
        date = None

    blocks = await _api(sem, pool, classify_ads, page, blocks, f"{label} p{page_no}")
    slices = await _in_pool(pool, slice_blocks, page, blocks)
    del page
    return blocks, slices, date, notes


async def _process_page(jpeg, page_no, label, sem, pool):
    blocks, slices, date, notes = await layout_page(jpeg, page_no, label, sem, pool)
    if blocks is None:
        return [], None, notes
    texts = await asyncio.gather(*[
        _api(sem, pool, transcribe, s.data, s.kind, s.part, f"{label} p{page_no} b{s.block}",
             s.est_chars)
        if s.data else asyncio.sleep(0, result="") for s in slices])

    per_block = {}
    for s, t in zip(slices, texts):
        per_block.setdefault(s.block, []).append(t)
    out = []
    for bi in sorted(per_block):
        raw = per_block[bi]
        err = any(t.startswith("[API_ERROR") for t in raw)
        lines = stitch_lines([_lines(t) for t in raw if t])
        paras, opens_mid = reflow(lines)
        out.append(BlockText(blocks[bi].kind, paras, opens_mid, page_no, err))
    return out, date, notes


async def process_issue(pdf_path, sem, pool, n, total):
    name = os.path.splitext(os.path.basename(pdf_path))[0]
    out_path = os.path.join(OUTPUT_FOLDER, f"{name}.md")
    if os.path.exists(out_path):
        print(f"[{n}/{total}] skip {name} (done)")
        return
    jpegs = pdf_page_jpegs(pdf_path)
    keep, dropped, blank = await _in_pool(pool, select_pages, jpegs)
    print(f"[{n}/{total}] {name}: {len(jpegs)} pages -> transcribing "
          f"{[i + 1 for i in keep]}"
          + (f", dropped last {[i + 1 for i in dropped]}" if dropped else "")
          + (f", blank {[i + 1 for i in blank]}" if blank else ""))
    in0, out0 = CACHE.spent_in, CACHE.spent_out

    results = await asyncio.gather(*[
        process_page(jpegs[i], i + 1, name, sem, pool) for i in keep])

    blocks, notes, date = [], [], None
    for bl, d, nt in results:
        blocks.extend(bl)
        notes.extend(nt)
        date = date or d
    errors = any(b.error for b in blocks)

    num = re.sub(r"\D", "", name).lstrip("0") or name
    body = assemble_issue(blocks)
    head = ["---",
            f"title: {NEWSPAPER_TITLE}",
            f"issue: {num}",
            f"date: {json.dumps(date, ensure_ascii=False) if date else 'null'}",
            f"source: {os.path.basename(pdf_path)}",
            f"pages: {len(jpegs)}",
            f"transcribed_pages: {[i + 1 for i in keep]}",
            f"dropped_pages: {[i + 1 for i in dropped]}",
            f"blank_pages: {[i + 1 for i in blank]}",
            f"model: {MODEL_ID}",
            "orthography: modern",
            "---", "",
            f"# {NEWSPAPER_TITLE} № {num}" + (f", {date}" if date else ""), ""]
    if notes:
        head += ["> " + n_ for n_ in notes] + [""]

    os.makedirs(OUTPUT_FOLDER, exist_ok=True)
    target = out_path + ".partial" if errors else out_path
    with open(target + ".tmp", "w", encoding="utf-8") as fh:
        fh.write("\n".join(head) + "\n" + body + "\n")
    os.replace(target + ".tmp", target)

    spent = cost(CACHE.spent_in - in0, CACHE.spent_out - out0)
    tot = cost(CACHE.spent_in, CACHE.spent_out)
    state = "with errors -> .partial, re-run to retry" if errors else "done"
    print(f"[{n}/{total}] {name}: {state}  (${spent:.3f}; this run ${tot:.2f})")
    gc.collect()


def list_pdfs(only=None):
    if not os.path.isdir(ROOT_FOLDER):
        raise SystemExit(f"Folder not found: {ROOT_FOLDER}")
    pdfs = sorted([os.path.join(ROOT_FOLDER, f) for f in os.listdir(ROOT_FOLDER)
                   if f.lower().endswith(".pdf")], key=lambda p: natural_key(os.path.basename(p)))
    if only:
        want = {os.path.splitext(o)[0].lower() for o in only}
        pdfs = [p for p in pdfs if os.path.splitext(os.path.basename(p))[0].lower() in want]
    return pdfs


def open_cache():
    global CACHE
    CACHE = ResultCache(os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite"))
    return CACHE


async def run(only=None, force=False):
    active = [j for j in _batch_load()["jobs"] if not j.get("done")]
    if active and not force:
        raise SystemExit(f"{len(active)} batch job(s) are still pending. Run --batch-collect "
                         f"first (or add --force to transcribe the missing slices at the "
                         f"full interactive price).")
    open_cache()
    if CACHE.count():
        print(f"Cache: {CACHE.count()} stored results — resuming (replays are free).\n")
    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)
    pool = ThreadPoolExecutor(max_workers=THREAD_POOL_SIZE)
    try:
        pdfs = list_pdfs(only)
        print(f"{len(pdfs)} PDF(s) in {ROOT_FOLDER}\n")
        failed = []
        for j, p in enumerate(pdfs, 1):
            try:
                await process_issue(p, sem, pool, j, len(pdfs))
            except Exception as e:
                failed.append(os.path.basename(p))
                print(f"[{j}/{len(pdfs)}] {os.path.basename(p)} FAILED: "
                      f"{type(e).__name__}: {e} — continuing with the next issue")
        if failed:
            print(f"\n{len(failed)} issue(s) failed, re-run to retry: {', '.join(failed)}")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        print(f"\nCache {CACHE.hits} hits / {CACHE.misses} misses. Billed this run: "
              f"{CACHE.spent_in:,} in + {CACHE.spent_out:,} out tokens = "
              f"${cost(CACHE.spent_in, CACHE.spent_out):.2f}")
        CACHE.close()


# ===========================================================================
# COST ESTIMATION
# ===========================================================================

def _sample_pages(pdfs, n, seed=17):
    """Whole PDFs are drawn at random until n pages to transcribe are
    collected, so the sample has the real mix of front, inner and last pages
    and the drop/blank rules are applied exactly as in a real run.
    -> (total pages in all PDFs, [(pdf, page_index)], share of pages kept)"""
    counts = {p: pdf_page_count(p) for p in pdfs}
    order = list(pdfs)
    random.Random(seed).shuffle(order)
    sample, seen, kept = [], 0, 0
    for p in order:
        keep, _, _ = select_pages(pdf_page_jpegs(p))
        seen += counts[p]
        kept += len(keep)
        sample += [(p, i) for i in keep]
        if len(sample) >= n:
            break
    return sum(counts.values()), sample[:max(n, 1)], (kept / seen if seen else 0)


def _report(label, total_pages, kept_rate, tin_page, tout_page):
    pages = total_pages * kept_rate
    tin, tout = tin_page * pages, tout_page * pages
    print(f"\n{label}")
    print(f"  pages total {total_pages}; after dropping last pages and blanks ≈ {pages:.0f} "
          f"({kept_rate:.0%})")
    print(f"  per text page ≈ {tin_page:,.0f} in + {tout_page:,.0f} out tokens "
          f"= ${cost(tin_page, tout_page):.4f}")
    print(f"  WHOLE RUN ≈ {tin / 1e6:.1f}M in + {tout / 1e6:.1f}M out tokens")
    print(f"      at intro price (${PRICE_IN}/${PRICE_OUT}, to 31 Dec 2026): "
          f"${cost(tin, tout):.2f}")
    print(f"      at 2027 price  (${PRICE_IN_2027}/${PRICE_OUT_2027}):            "
          f"${cost(tin, tout, PRICE_IN_2027, PRICE_OUT_2027):.2f}")
    print(f"      BATCH mode, intro price:                     "
          f"${cost(tin, tout) * BATCH_PRICE_FACTOR:.2f}")


def dry_run(n_sample):
    """Offline: no key, no calls. Counts every page, runs the real geometry on a
    sample, and turns slice count and slice size into tokens."""
    pdfs = list_pdfs()
    print("Sampling issues (applies the drop-last-page and blank rules)...")
    total_pages, sample, kept_rate = _sample_pages(pdfs, n_sample)
    print(f"{len(pdfs)} PDFs, {total_pages} pages. Analysing {len(sample)} sampled pages "
          f"offline...\n")
    blank = 0
    tin_sum = tout_sum = 0
    analysed = 0
    for path, i in sample:
        jpeg = pdf_page_jpegs(path)[i]
        page = prepare_page(jpeg)
        nm = f"{os.path.basename(path)} p{i + 1}"
        if page.blank:
            blank += 1
            print(f"  {nm:22s} blank (edge {page.edge:.3f})")
            continue
        blocks = snap_blocks(page, fallback_layout(page, i))
        slices = [s for s in slice_blocks(page, blocks) if s.data]
        n = len(slices)
        # the probe's tiered layout cuts columns once or twice more than the
        # fallback does; +15% slices covers that
        n_eff = n * 1.15
        chars = sum((s.native_h / EST_LINE_PITCH) * (s.native_w / EST_PX_PER_CHAR) for s in slices)
        tin = n_eff * (EST_IMAGE_TOKENS + EST_PROMPT_TOKENS) + EST_IMAGE_TOKENS + 900
        tout = chars / EST_CHARS_PER_TOKEN * 1.05 + EST_PROBE_OUT_TOKENS + n_eff * EST_THINKING_TOKENS
        tin_sum += tin
        tout_sum += tout
        analysed += 1
        print(f"  {nm:22s} skew {page.angle:+.2f}°  {len(blocks)} blocks  {n} slices  "
              f"≈{chars:,.0f} chars  ≈${cost(tin, tout):.3f}")
    if not analysed:
        print("No text pages in sample.")
        return
    _report("ESTIMATE (offline, from geometry — run --calibrate for measured numbers)",
            total_pages, kept_rate * analysed / len(sample), tin_sum / analysed,
            tout_sum / analysed)


async def calibrate(n):
    """Real transcription of n random pages; extrapolates from measured usage.
    Results land in the cache, so this money is not wasted."""
    open_cache()
    pdfs = list_pdfs()
    total_pages, sample, kept_rate = _sample_pages(pdfs, n, seed=29)
    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)
    pool = ThreadPoolExecutor(max_workers=THREAD_POOL_SIZE)
    blank = 0
    tin = tout = 0
    try:
        for path, i in sample:
            name = os.path.splitext(os.path.basename(path))[0]
            jpeg = pdf_page_jpegs(path)[i]
            in0, out0 = CACHE.seen_in, CACHE.seen_out
            bl, _, notes = await process_page(jpeg, i + 1, name, sem, pool)
            if not bl:
                blank += 1
            di, do = CACHE.seen_in - in0, CACHE.seen_out - out0
            tin += di
            tout += do
            print(f"  {name} p{i + 1}: {di:,} in / {do:,} out  ${cost(di, do):.4f}"
                  + (f"  [{'; '.join(notes)}]" if notes else ""))
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        CACHE.close()
    text_pages = len(sample) - blank
    if not text_pages:
        return
    _report(f"MEASURED on {text_pages} text pages ({blank} blank)", total_pages,
            kept_rate * text_pages / len(sample), tin / text_pages, tout / text_pages)


# ===========================================================================
# BATCH MODE
# ===========================================================================
#
#   1. --batch-submit   layout probes run normally (cheap, ~$0.003/page, and the
#                       slices depend on them); every slice not already cached
#                       is written to JSONL, uploaded, and submitted as jobs.
#   2. --batch-collect  checks the jobs; finished ones are downloaded straight
#                       into the cache. Add --wait to keep polling until done.
#   3. normal run       assembles every issue from the cache at no cost. The
#                       few slices a batch could not deliver (errors, runaway
#                       output) are done interactively there, or put them in a
#                       second batch by running --batch-submit again.
#
# The cache key of each slice is the request key, so nothing can be matched
# to the wrong slice, and re-submitting never duplicates work in flight.

def _batch_state_path():
    return os.path.join(ROOT_FOLDER, ".batch_state.json")


def _batch_load():
    try:
        with open(_batch_state_path(), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"jobs": [], "meta": {}}


def _batch_save(state):
    tmp = _batch_state_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(tmp, _batch_state_path())


def _batch_request(slice_, key):
    import base64
    prompt = TRANSCRIBE_PROMPT.format(desc=KIND_DESC.get(slice_.kind, "a block of text"),
                                      part=slice_.part)
    gen = {"max_output_tokens": _cap_for(slice_.est_chars),
           "media_resolution": MEDIA_RESOLUTION,
           "thinking_config": {"thinking_level": effective_level(TRANSCRIBE_THINKING).upper()}}
    if TEMPERATURE is not None:
        gen["temperature"] = TEMPERATURE
    return {"key": key, "request": {
        "contents": [{"role": "user", "parts": [
            {"inline_data": {"mime_type": "image/jpeg",
                             "data": base64.b64encode(slice_.data).decode("ascii")}},
            {"text": prompt}]}],
        "generation_config": gen}}


async def batch_submit(only=None):
    from google.genai import types
    open_cache()
    state = _batch_load()
    in_flight = {k for j in state["jobs"] if not j.get("done") for k in j["keys"]}
    os.makedirs(os.path.join(ROOT_FOLDER, ".batch"), exist_ok=True)
    for f in os.listdir(os.path.join(ROOT_FOLDER, ".batch")):
        if f.endswith(".jsonl"):          # left by an interrupted submit, never uploaded
            os.remove(os.path.join(ROOT_FOLDER, ".batch", f))
    by_issue = {}
    for k, m in state["meta"].items():
        by_issue.setdefault(m[2].split()[0], set()).add(k)
    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)
    pool = ThreadPoolExecutor(max_workers=THREAD_POOL_SIZE)

    chunk = {"fh": None, "path": None, "keys": [], "bytes": 0}
    totals = {"requests": 0, "est_in": 0, "est_out": 0}

    def flush():
        if not chunk["fh"]:
            return
        chunk["fh"].close()
        path, keys = chunk["path"], chunk["keys"]
        mb = os.path.getsize(path) / 1e6
        print(f"  uploading {os.path.basename(path)} ({len(keys)} requests, {mb:.0f} MB)...")
        up = client().files.upload(file=path, config=types.UploadFileConfig(
            display_name=os.path.basename(path), mime_type="jsonl"))
        job = client().batches.create(model=MODEL_ID, src=up.name,
                                      config={"display_name": os.path.basename(path)})
        state["jobs"].append({"name": job.name, "file": up.name, "keys": keys,
                              "created": time.time(), "done": False})
        _batch_save(state)
        os.remove(path)
        print(f"  submitted {job.name}")
        chunk.update(fh=None, path=None, keys=[], bytes=0)

    try:
        pdfs = list_pdfs(only)
        for n, pdf in enumerate(pdfs, 1):
            name = os.path.splitext(os.path.basename(pdf))[0]
            if os.path.exists(os.path.join(OUTPUT_FOLDER, f"{name}.md")):
                continue
            known = by_issue.get(name)
            if known and all(k in in_flight for k in known):
                print(f"[{n}/{len(pdfs)}] {name}: already submitted, skipped")
                continue
            jpegs = pdf_page_jpegs(pdf)
            keep, _, _ = await _in_pool(pool, select_pages, jpegs)
            laid = await asyncio.gather(*[
                layout_page(jpegs[i], i + 1, name, sem, pool) for i in keep])
            added = 0
            for (blocks, slices, _, _), i in zip(laid, keep):
                for sl in slices:
                    if not sl.data:
                        continue
                    key = ResultCache.key("slice", sl.data, sl.kind, sl.part)
                    if key in in_flight or CACHE.get(key):
                        continue
                    line = json.dumps(_batch_request(sl, key)) + "\n"
                    if chunk["fh"] and chunk["bytes"] + len(line) > BATCH_MAX_FILE_MB * 1e6:
                        flush()
                    if not chunk["fh"]:
                        stamp = time.strftime("%Y%m%d_%H%M%S")
                        chunk["path"] = os.path.join(
                            ROOT_FOLDER, ".batch", f"kievlyanin_{stamp}_{len(state['jobs']):03d}.jsonl")
                        chunk["fh"] = open(chunk["path"], "w", encoding="utf-8")
                    chunk["fh"].write(line)
                    chunk["bytes"] += len(line)
                    chunk["keys"].append(key)
                    state["meta"][key] = [sl.kind, str(sl.part), f"{name} p{i + 1} b{sl.block}",
                                          sl.est_chars]
                    in_flight.add(key)
                    added += 1
                    totals["requests"] += 1
                    totals["est_in"] += EST_IMAGE_TOKENS + EST_PROMPT_TOKENS
                    totals["est_out"] += (sl.est_chars / EST_CHARS_PER_TOKEN * 1.05
                                          + EST_THINKING_TOKENS)
            print(f"[{n}/{len(pdfs)}] {name}: {added} slices queued")
            gc.collect()
        flush()
    finally:
        if chunk["fh"]:
            chunk["fh"].close()
        pool.shutdown(wait=False, cancel_futures=True)
        _batch_save(state)
        CACHE.close()
    c = cost(totals["est_in"], totals["est_out"]) * BATCH_PRICE_FACTOR
    print(f"\nQueued {totals['requests']} slices. Estimated batch cost ≈ ${c:.2f} "
          f"(plus ~$0.003/page already spent on layout probes).")
    print("Check progress with:  python transcribe_kievlyanin.py --batch-collect [--wait]")


def _resp_text_usage(resp):
    """Text, finish reason and usage from a GenerateContentResponse in JSON,
    whichever casing the file uses."""
    def g(d, *names):
        for nme in names:
            if isinstance(d, dict) and nme in d:
                return d[nme]
        return None
    cands = g(resp, "candidates") or []
    text, finish = "", ""
    if cands:
        c0 = cands[0]
        finish = str(g(c0, "finishReason", "finish_reason") or "")
        parts = g(g(c0, "content") or {}, "parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    u = g(resp, "usageMetadata", "usage_metadata") or {}
    usage = (int(g(u, "promptTokenCount", "prompt_token_count") or 0),
             int(g(u, "candidatesTokenCount", "candidates_token_count") or 0),
             int(g(u, "thoughtsTokenCount", "thoughts_token_count") or 0))
    return text.strip(), finish, usage


def batch_collect(wait=False):
    open_cache()
    state = _batch_load()
    if not state["jobs"]:
        print("No batch jobs. Run --batch-submit first.")
        return
    terminal = {"JOB_STATE_SUCCEEDED", "JOB_STATE_FAILED", "JOB_STATE_CANCELLED",
                "JOB_STATE_EXPIRED"}
    try:
        while True:
            pending = 0
            for job in state["jobs"]:
                if job.get("done"):
                    continue
                bj = client().batches.get(name=job["name"])
                st = bj.state.name
                if st not in terminal:
                    pending += 1
                    print(f"  {job['name']}: {st} ({len(job['keys'])} requests)")
                    continue
                if st != "JOB_STATE_SUCCEEDED" or not (bj.dest and bj.dest.file_name):
                    print(f"  {job['name']}: {st} — its slices are free to be re-submitted")
                    job["done"] = True
                    _batch_save(state)
                    continue
                raw = client().files.download(file=bj.dest.file_name).decode("utf-8")
                ok = bad = err = 0
                tin = tout = 0
                for line in raw.splitlines():
                    if not line.strip():
                        continue
                    rec = json.loads(line)
                    key = rec.get("key")
                    meta = state["meta"].get(key)
                    if not meta or "response" not in rec:
                        err += 1
                        continue
                    kind, part, label, est = meta
                    text, finish, usage = _resp_text_usage(rec["response"])
                    tin += usage[0]
                    tout += usage[1] + usage[2]
                    text = re.sub(r"^```\w*\n?|\n?```$", "", text).strip()
                    if (not text or "MAX_TOKENS" in finish.upper()
                            or _degenerate_at(text, est) is not None):
                        bad += 1          # not cached: retried later
                        continue
                    CACHE.put(key, "slice", f"{label} p{part}", text, usage)
                    ok += 1
                job.update(done=True, ok=ok, bad=bad, err=err, in_tok=tin, out_tok=tout)
                _batch_save(state)
                print(f"  {job['name']}: collected {ok} ok, {bad} runaway/truncated, "
                      f"{err} errors  (${cost(tin, tout) * BATCH_PRICE_FACTOR:.2f})")
            if not pending or not wait:
                break
            print(f"  {pending} job(s) still running — next check in {BATCH_POLL_S} s "
                  f"(Ctrl-C is safe)")
            time.sleep(BATCH_POLL_S)
        done = [j for j in state["jobs"] if j.get("done")]
        left = sum(1 for j in done for k in j["keys"] if not CACHE.get(k))
    finally:
        CACHE.close()
    spent = sum(cost(j.get("in_tok", 0), j.get("out_tok", 0)) for j in done) * BATCH_PRICE_FACTOR
    print(f"\nJobs finished: {len(done)}/{len(state['jobs'])}. Batch spend so far ≈ ${spent:.2f}.")
    if len(done) == len(state["jobs"]):
        print("All jobs collected. Now run the script normally to write the .md files"
              + (f"; {left} slice(s) the batch could not deliver will be done interactively "
                 f"(or run --batch-submit again to batch them)." if left else "."))


# ===========================================================================
# DEBUG
# ===========================================================================

def debug(pdf_name, page_no, offline, out_dir="slice_debug"):
    path = pdf_name if os.path.isabs(pdf_name) else os.path.join(ROOT_FOLDER, pdf_name)
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    page = prepare_page(pdf_page_jpegs(path)[page_no - 1])
    print(f"skew {page.angle:+.2f}°, edge density {page.edge:.3f}, blank={page.blank}, "
          f"ink threshold {page.ink}, paper {page.gray.shape[1]}x{page.gray.shape[0]}")
    if offline:
        blocks, src = fallback_layout(page, page_no - 1), "geometric fallback"
    else:
        open_cache()
        probe = layout_probe(page, f"debug p{page_no}")
        print("probe:", json.dumps({k: v for k, v in probe.items() if k != "blocks"},
                                   ensure_ascii=False) if probe else None)
        blocks = probe_to_blocks(page, probe, page_no) if probe else fallback_layout(page, page_no - 1)
        src = "model probe" if probe else "geometric fallback"
    raw_blocks = blocks
    if src != "model probe":
        blocks = snap_blocks(page, blocks)      # probe blocks are snapped already
    print(f"layout: {src}, {len(blocks)} blocks, ink coverage {ink_coverage(page, blocks):.0%}")

    os.makedirs(out_dir, exist_ok=True)
    ov = page.rgb.copy()
    d = ImageDraw.Draw(ov)
    for k, (rb, b) in enumerate(zip(raw_blocks, blocks)):
        d.rectangle((rb.x0, rb.y0, rb.x1, rb.y1), outline=(0, 120, 255), width=1)
        d.rectangle((b.x0, b.y0, b.x1, b.y1), outline=(220, 0, 0), width=3)
        d.text((b.x0 + 6, b.y0 + 4), f"{k} {b.kind}", fill=(220, 0, 0))
    stem = os.path.splitext(os.path.basename(path))[0]
    ov_path = os.path.join(out_dir, f"{stem}_p{page_no}_layout.jpg")
    ov.save(ov_path, quality=88)
    print(f"overlay: {ov_path}  (blue = raw boxes, red = snapped; number = reading order)")
    for s in slice_blocks(page, blocks):
        tag = "BLANK-skipped" if s.data is None else ""
        fn = os.path.join(out_dir, f"{stem}_p{page_no}_b{s.block:02d}_{s.part}_{s.kind}.jpg")
        if s.data:
            with open(fn, "wb") as f:
                f.write(s.data)
        print(f"  block {s.block:2d} part {s.part} {s.kind:8s} native {s.native_w}x{s.native_h} "
              f"{tag}")
    if CACHE:
        CACHE.close()


# ===========================================================================

def main():
    for stream in (sys.stdout, sys.stderr):   # Windows consoles choke on ≈ ° —
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="offline cost estimate")
    ap.add_argument("--sample", type=int, default=40, help="pages analysed by --dry-run")
    ap.add_argument("--calibrate", type=int, metavar="N",
                    help="transcribe N random pages for real and extrapolate the cost")
    ap.add_argument("--only", nargs="+", metavar="ISSUE", help="e.g. Issue_060 Issue_061")
    ap.add_argument("--debug", metavar="PDF", help="dump layout overlay + slices for one page")
    ap.add_argument("--page", type=int, default=1)
    ap.add_argument("--offline", action="store_true", help="--debug without the model probe")
    ap.add_argument("--root", help="override ROOT_FOLDER")
    ap.add_argument("--batch-submit", action="store_true",
                    help="queue all untranscribed slices as batch jobs (50%% price)")
    ap.add_argument("--batch-collect", action="store_true",
                    help="download finished batch jobs into the cache")
    ap.add_argument("--wait", action="store_true", help="with --batch-collect: poll until done")
    ap.add_argument("--force", action="store_true",
                    help="normal run even while batch jobs are pending")
    a = ap.parse_args()

    global ROOT_FOLDER, OUTPUT_FOLDER
    if a.root:
        ROOT_FOLDER = a.root
        OUTPUT_FOLDER = os.path.join(ROOT_FOLDER, "transcribed")

    if a.dry_run:
        dry_run(a.sample)
    elif a.debug:
        debug(a.debug, a.page, a.offline)
    elif a.batch_submit:
        asyncio.run(batch_submit(a.only))
    elif a.batch_collect:
        batch_collect(a.wait)
    elif a.calibrate:
        asyncio.run(calibrate(a.calibrate))
    else:
        try:
            asyncio.run(run(a.only, a.force))
        except KeyboardInterrupt:
            print("\nInterrupted. Everything done so far is cached; re-run to continue.")
            raise SystemExit(130)


if __name__ == "__main__":
    main()