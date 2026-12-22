"""
Newspaper OCR pipeline — "Знамя Труда" / pre-1918 Russian broadsheets
=====================================================================
Gemini edition, resumable.

Geometry here was calibrated by measuring real sample scans, not guessed.
See CALIBRATION_NOTES at the bottom of this file.

Per page:
    1. deskew            (row-projection profile; samples ran -1.1° .. +0.3°)
    2. content bbox      (strip the black scan background)
    3. layout probe      (one cheap call: where does the column block start/end)
    4. column detection  (band-voted gutter search — NOT an even split)
    5. vertical slicing  (blank-row cuts inside each column, WITH overlap)
    6. transcription     (one call per slice, at native resolution)
    7. stitching         (fuzzy de-duplication of the overlap)
    8. second pass       (different cut offsets; disagreements flagged in .md)

RESUMING
--------
Every API result is cached in a SQLite file next to the output, keyed by the
SHA-256 of the exact JPEG bytes sent. Slicing is deterministic, so re-running
after a crash, a Ctrl-C, or a rate-limit wall replays everything already done
straight from the cache at no cost and picks up where it stopped. You can
safely interrupt at any moment. Delete the .cache.sqlite file to force a
genuine re-transcription.

Install: pip install google-genai pillow numpy
"""

import os
import io
import re
import gc
import json
import time
import sqlite3
import hashlib
import difflib
import asyncio
import threading
import functools
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

# ===========================================================================
# CONFIGURATION
# ===========================================================================

ROOT_FOLDER = r"./data\downloader\znamya_truda_1917"

# --- model / API ---------------------------------------------------------
API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.7-flash"

# Measured on the samples: a full-height slice holds ~60 lines × ~40 chars
# ≈ 2400 characters, i.e. roughly 1000-1600 tokens of pre-reform Cyrillic.
# This is set far above that because dense telegram columns and full-width
# banner text run longer, and because some Gemini configurations bill
# reasoning tokens against the same budget. If a response is truncated
# anyway the slice is split and retried automatically — see transcribe().
MAX_OUTPUT_TOKENS = 16384
TEMPERATURE = 0.0

# Reasoning adds nothing to a transcription task and consumes output budget.
# If the SDK build rejects the field the call is retried without it.
DISABLE_THINKING = True

# --- concurrency ---------------------------------------------------------
MAX_CONCURRENT_API_CALLS = 12
THREAD_POOL_SIZE = 12
MAX_RETRIES_PER_SLICE = 5

# --- layout --------------------------------------------------------------
NUM_COLUMNS = 4
DESKEW_RANGE_DEG = 3.0
DESKEW_FINE_STEP = 0.05

# Where the column block starts and ends vertically varies a lot: page 1 has
# a deep masthead, page 4 of the sample issue has a full-width banner notice
# above the imprint. Geometric detection of that seam is not trustworthy on
# warped photographed sheets (see CALIBRATION_NOTES), so one cheap downscaled
# call per page asks the model instead. It is cached like everything else.
LAYOUT_PROBE = True
LAYOUT_PROBE_LONG_EDGE = 1100
FALLBACK_HEADER_FRAC_FIRST = 0.33
FALLBACK_HEADER_FRAC_OTHER = 0.09
FALLBACK_FOOTER_FRAC = 0.05

# --- slicing -------------------------------------------------------------
# Body type has a 22 px line pitch. Any downscale before the API measurably
# degrades it, so keep every slice's long edge under this.
MAX_SLICE_LONG_EDGE_PX = 1450
# 160 px at the measured 22 px line pitch is ~7 duplicated lines at each
# seam, which is what the sample slices show. That costs ~11% extra tokens on
# a 1450 px slice. The stitcher only needs one long identical line to anchor,
# so 110 px would also work if cost matters more than margin.
SLICE_OVERLAP_PX = 160
MIN_SLICE_HEIGHT_PX = 300
BLANK_ROW_SEARCH_WINDOW_PX = 200
BLANK_ROW_FRACTION = 0.93
UPSCALE_FACTOR = 1.0            # try 1.5 if accuracy is still short; costs more

# --- verification --------------------------------------------------------
SECOND_PASS = True
SECOND_PASS_OFFSET_PX = 400

# Bump this when you edit PROMPT — it invalidates cached results that were
# produced under the old wording, without touching anything else.
PROMPT_VERSION = 1

# ===========================================================================

from google import genai
from google.genai import types

client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# RESUMABLE CACHE
# ===========================================================================

class ResultCache:
    """SQLite-backed store of every API result, keyed by the SHA-256 of the
    bytes actually sent. Slicing is deterministic, so a re-run replays
    completed work for free and resumes at the first uncached slice.

    Kept deliberately dumb: one table, commit on every write, so a hard kill
    loses at most the calls in flight.
    """

    def __init__(self, path):
        self.path = path
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS results ("
            "  key TEXT PRIMARY KEY,"
            "  kind TEXT,"
            "  label TEXT,"
            "  value TEXT,"
            "  created REAL)"
        )
        self._conn.commit()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(kind, payload_bytes, *salt):
        h = hashlib.sha256()
        h.update(kind.encode())
        h.update(str(PROMPT_VERSION).encode())
        h.update(MODEL_ID.encode())
        for s in salt:
            h.update(str(s).encode())
        h.update(payload_bytes)
        return h.hexdigest()

    def get(self, key):
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM results WHERE key=?", (key,)).fetchone()
        if row is None:
            self.misses += 1
            return None
        self.hits += 1
        return row[0]

    def put(self, key, kind, label, value):
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO results VALUES (?,?,?,?,?)",
                (key, kind, label, value, time.time()))
            self._conn.commit()

    def count(self):
        with self._lock:
            return self._conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]

    def close(self):
        with self._lock:
            self._conn.close()


CACHE = None  # set in main()


# ===========================================================================
# IMAGE GEOMETRY
# ===========================================================================

def _otsu(a):
    """Binarisation threshold adapted to this scan's own tone. Measured paper
    brightness on the samples: 183-202, nowhere near a fixed 245 cutoff."""
    hist, _ = np.histogram(a, bins=256, range=(0, 256))
    hist = hist.astype(np.float64)
    total = hist.sum()
    sum_all = np.dot(np.arange(256), hist)
    sum_b = weight_b = 0.0
    best_var, best_t = 0.0, 127
    for t in range(256):
        weight_b += hist[t]
        if weight_b == 0:
            continue
        weight_f = total - weight_b
        if weight_f == 0:
            break
        sum_b += t * hist[t]
        var = weight_b * weight_f * ((sum_b / weight_b) - ((sum_all - sum_b) / weight_f)) ** 2
        if var > best_var:
            best_var, best_t = var, t
    return best_t


def _median_1d(x, k):
    xp = np.pad(x, k // 2, mode="edge")
    return np.median(np.lib.stride_tricks.sliding_window_view(xp, k), axis=-1)


def estimate_skew(pil_gray):
    """Text lines produce a strongly periodic row-projection profile only when
    the page is level, so the angle maximising profile variance is the skew."""
    W, H = pil_gray.size
    sub = pil_gray.crop((int(W * 0.15), int(H * 0.45), int(W * 0.85), int(H * 0.90)))

    def score(ang):
        a = np.array(sub.rotate(ang, resample=Image.BILINEAR, fillcolor=255))
        m = int(a.shape[0] * 0.08)
        return (a[m:-m, :] < 140).mean(axis=1).var()

    coarse = max(np.arange(-DESKEW_RANGE_DEG, DESKEW_RANGE_DEG + 0.01, 0.25), key=score)
    fine = max(np.arange(coarse - 0.25, coarse + 0.251, DESKEW_FINE_STEP), key=score)
    return float(fine)


def content_bbox(gray, bright=100, frac=0.02):
    """Bounding box of the paper inside the black scan background. Uses a
    2%-of-row test rather than max() so one stray bright JPEG pixel in the
    border cannot blow the box open."""
    rows = np.where((gray > bright).mean(axis=1) > frac)[0]
    cols = np.where((gray > bright).mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def detect_column_boundaries(body_gray, ink_threshold, n_bands=10, search_px=190):
    """Finds the real gutter x-positions.

    Why band voting: these scans are photographs of a physical sheet, so the
    paper is warped, not merely rotated. A gutter drifts sideways over the
    height of the page, which smears it out of a whole-page ink profile
    completely (measured: the averaged profile is flat, 0.146-0.199 ink at
    every x, no dip anywhere). Inside a ~270 px band the drift is small
    enough that the gutter appears as a clean near-zero minimum, so each band
    votes and we take the median.

    A thin printer's rule sits in each gutter, so the raw minimum is not zero;
    a median filter erases that 2-3 px spike before the search.
    """
    H, W = body_gray.shape
    band_h = max(H // n_bands, 50)
    boundaries, confidence = [], []

    for i in range(1, NUM_COLUMNS):
        expected = int(W * i / NUM_COLUMNS)
        votes = []
        for b in range(n_bands):
            band = body_gray[b * band_h:(b + 1) * band_h, :]
            if band.shape[0] < 20:
                continue
            ink = _median_1d((band < ink_threshold).mean(axis=0), 11)
            ink = np.convolve(ink, np.ones(9) / 9, mode="same")
            lo = max(0, expected - search_px)
            hi = min(W - 1, expected + search_px)
            seg = ink[lo:hi + 1]
            votes.append((int(np.argmin(seg)) + lo, float(seg.min())))

        confident = [x for x, v in votes if v < 0.05]
        chosen = confident if len(confident) >= 4 else [x for x, _ in votes]
        boundaries.append(int(np.median(chosen)))
        confidence.append(len(confident) / max(len(votes), 1))

    # Detected boundaries are evenly pitched (measured 400-414 px on every
    # sample). Use that pitch to place the outer text edges, which the content
    # bbox cannot give us because it includes the paper margin.
    pitch = int(np.median(np.diff(boundaries))) if len(boundaries) > 1 else W // NUM_COLUMNS
    return [max(0, boundaries[0] - pitch)] + boundaries + [min(W, boundaries[-1] + pitch)], confidence


def estimate_body_band(content, ink_threshold, xs, band_px=50, min_votes=3):
    """Geometric estimate of where the multi-column body starts and ends.

    Body type has a 22 px line pitch, so the row-ink profile inside a real
    column autocorrelates strongly at that lag; masthead display type and
    full-width banners do not. Accurate at the foot of the page (it correctly
    stopped above page 4's banner) but ~190 px late at the top of a front
    page, where large headlines break the periodicity. Treat the top figure
    as a lower bound only.
    """
    H, W = content.shape
    votes = []
    for b in range(H // band_px):
        v = 0
        for k in range(len(xs) - 1):
            band = content[b * band_px:(b + 1) * band_px, xs[k] + 15:xs[k + 1] - 15]
            if band.shape[1] < 50:
                continue
            p = (band < ink_threshold).mean(axis=1)
            p = p - p.mean()
            if p.std() < 1e-6:
                continue
            ac = np.correlate(p, p, "full")[len(p) - 1:]
            if ac[0] <= 0:
                continue
            if (ac[16:31] / ac[0]).max() > 0.20:
                v += 1
        votes.append(v)
    hits = [i for i, v in enumerate(votes) if v >= min_votes]
    if not hits:
        return None, None
    return hits[0] * band_px / H, (hits[-1] + 1) * band_px / H


def compute_row_cuts(col_gray, ink_threshold, target_h):
    """Cut points inside one column, always landing on a mostly-blank row so a
    cut never bisects a line of type."""
    H = col_gray.shape[0]
    blank_frac = (col_gray > ink_threshold).mean(axis=1)

    # Split into equal parts so no slice can exceed target_h. Sizing by a
    # running target instead lets the last slice overshoot by up to 30%,
    # which silently reintroduces downscaling.
    n_parts = max(1, int(np.ceil(H / target_h)))
    if n_parts == 1:
        return [0, H]
    target_h = H / n_parts

    cuts, y = [0], 0
    while H - y > target_h * 1.35:
        target = int(y + target_h)
        lo = max(cuts[-1] + MIN_SLICE_HEIGHT_PX // 2, target - BLANK_ROW_SEARCH_WINDOW_PX)
        hi = min(H - 1, target + BLANK_ROW_SEARCH_WINDOW_PX)
        if lo >= hi:
            break
        window = blank_frac[lo:hi + 1]
        cands = np.where(window >= BLANK_ROW_FRACTION)[0]
        if len(cands):
            cut = lo + int(cands[np.argmin(np.abs((cands + lo) - target))])
        else:
            cut = lo + int(np.argmax(window))
        cuts.append(cut)
        y = cut
    cuts.append(H)
    return sorted(set(cuts))


def _encode(pil_img):
    if UPSCALE_FACTOR != 1.0:
        w, h = pil_img.size
        pil_img = pil_img.resize((int(w * UPSCALE_FACTOR), int(h * UPSCALE_FACTOR)),
                                 Image.LANCZOS)
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=94, optimize=True)
    data = buf.getvalue()
    buf.close()
    return data


# ===========================================================================
# GEMINI CALLS
# ===========================================================================

PROMPT = """Transcribe this slice of a 1917 Russian newspaper page.

This slice is {block}, part {part}. It is a single narrow column of body \
type, or a full-width header/footer band, cut at a blank line so no line of \
text should be bisected.

Rules:
1. Transcribe every visible character. Never summarise, never continue past \
what is printed, never repeat a line.
2. Preserve pre-1918 orthography exactly as set: ѣ, і, ѳ, ѵ, and word-final ъ. \
Do not modernise spelling.
3. Rejoin words that the printer broke across a line with a hyphen.
4. Mark a heading with ## and keep the printed capitalisation.
5. Where the paper is torn, stained or the type is broken, write [нрзб] for \
the illegible span. Do not guess at it.
6. If the slice begins or ends mid-sentence, that is expected — transcribe \
only what is visible and stop.
7. Output the transcription only. No commentary, no code fences."""

_THINKING_OK = DISABLE_THINKING  # flipped off permanently if the SDK rejects it


def _build_config(max_tokens):
    global _THINKING_OK
    kwargs = {"max_output_tokens": max_tokens, "temperature": TEMPERATURE}
    if _THINKING_OK:
        try:
            kwargs["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
        except Exception:
            _THINKING_OK = False
    return types.GenerateContentConfig(**kwargs)


def _call(image_bytes, prompt_text, max_tokens):
    """One raw Gemini call. Returns (text, was_truncated)."""
    global _THINKING_OK
    try:
        cfg = _build_config(max_tokens)
    except TypeError:
        _THINKING_OK = False
        cfg = _build_config(max_tokens)

    resp = client.models.generate_content(
        model=MODEL_ID,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
            prompt_text,
        ],
        config=cfg,
    )

    text = (resp.text or "").strip()
    truncated = False
    try:
        fr = resp.candidates[0].finish_reason
        truncated = (fr == types.FinishReason.MAX_TOKENS
                     or str(fr).upper().endswith("MAX_TOKENS"))
    except Exception:
        pass
    return text, truncated


def _split_vertically(image_bytes):
    """Halve a slice at its blankest row, for retrying a truncated response."""
    img = Image.open(io.BytesIO(image_bytes))
    g = np.array(img.convert("L"))
    th = _otsu(g)
    H = g.shape[0]
    blank = (g > th).mean(axis=1)
    lo, hi = int(H * 0.35), int(H * 0.65)
    cut = lo + int(np.argmax(blank[lo:hi]))
    top = _encode(img.crop((0, 0, img.width, cut)))
    bottom = _encode(img.crop((0, max(0, cut - SLICE_OVERLAP_PX // 2), img.width, H)))
    img.close()
    return top, bottom


def transcribe(image_bytes, block, part, depth=0):
    """Transcribe one slice, with cache, retry, and truncation recovery.

    A truncated response is the one failure mode that loses text silently, so
    it is never accepted: the slice is cut in half and both halves are
    transcribed instead. Only if that still truncates at depth 2 do we give
    up and mark it.
    """
    key = ResultCache.key("slice", image_bytes, block, part)
    cached = CACHE.get(key) if CACHE else None
    if cached is not None:
        return cached

    prompt = PROMPT.format(block=block, part=part)
    last = None
    for attempt in range(MAX_RETRIES_PER_SLICE):
        try:
            text, truncated = _call(image_bytes, prompt, MAX_OUTPUT_TOKENS)

            if truncated and depth < 2:
                print(f"  [truncated] {block} p{part} — splitting and retrying")
                top, bottom = _split_vertically(image_bytes)
                joined = stitch([
                    transcribe(top, block, f"{part}a", depth + 1),
                    transcribe(bottom, block, f"{part}b", depth + 1),
                ])
                if CACHE:
                    CACHE.put(key, "slice", f"{block} p{part}", joined)
                return joined

            if truncated:
                text += "\n\n[TRUNCATED: raise MAX_OUTPUT_TOKENS or lower "
                text += "MAX_SLICE_LONG_EDGE_PX for this page]"

            if CACHE:
                CACHE.put(key, "slice", f"{block} p{part}", text)
            return text

        except Exception as e:
            last = e
            wait = min(2 ** attempt * 2, 45)
            print(f"  [retry {attempt+1}/{MAX_RETRIES_PER_SLICE}] {block} p{part}: "
                  f"{type(e).__name__}: {e} — waiting {wait}s")
            time.sleep(wait)

    # Not cached: an error must never become a permanent cached result.
    return f"[API_ERROR: {last}]"


def layout_probe(rgb_page, page_key):
    """One cheap call on the whole page, downscaled: where does the
    multi-column body begin and end, as fractions of image height."""
    img = rgb_page.copy()
    img.thumbnail((LAYOUT_PROBE_LONG_EDGE, LAYOUT_PROBE_LONG_EDGE), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    data = buf.getvalue()
    buf.close()
    img.close()

    key = ResultCache.key("layout", data, page_key)
    cached = CACHE.get(key) if CACHE else None
    if cached is not None:
        try:
            d = json.loads(cached)
            return d["body_top"], d["body_bottom"], d["columns"]
        except Exception:
            pass

    ask = (
        "This is a full page of a 1917 Russian newspaper. Do not transcribe it.\n\n"
        "Report only the vertical layout, as JSON and nothing else:\n"
        '{"body_top": <float>, "body_bottom": <float>, "columns": <int>}\n\n'
        "body_top is the fraction of the total image height at which the "
        "multi-column body text begins, i.e. immediately below the masthead or "
        "running header and any rule beneath it.\n"
        "body_bottom is the fraction at which the multi-column body ends, i.e. "
        "immediately above any full-width banner, notice or printer's imprint. "
        "Use 1.0 if the columns run to the bottom of the page.\n"
        "columns is how many text columns the body is set in.\n"
        "Output the JSON object only."
    )

    for attempt in range(3):
        try:
            raw, _ = _call(data, ask, 400)
            m = re.search(r"\{.*\}", raw, re.S)
            if not m:
                continue
            d = json.loads(m.group(0))
            top, bottom = float(d["body_top"]), float(d["body_bottom"])
            cols = int(d.get("columns", NUM_COLUMNS))
            if 0.0 <= top < bottom <= 1.0 and bottom - top > 0.3:
                if CACHE:
                    CACHE.put(key, "layout", page_key, json.dumps(
                        {"body_top": top, "body_bottom": bottom, "columns": cols}))
                return top, bottom, cols
        except Exception as e:
            if attempt == 2:
                print(f"  [layout probe failed, using fallback fractions] {e}")
            time.sleep(2 ** attempt)
    return None


# ===========================================================================
# SLICING
# ===========================================================================

def slice_page(image_path, is_first_page=False, cut_offset=0):
    """Returns [(jpeg_bytes, block_key, part_index), ...] in reading order.
    block_key is "Header", "Column 1".."Column N", or "Footer"."""
    with Image.open(image_path) as raw:
        rgb = raw.convert("RGB")

    angle = estimate_skew(rgb.convert("L"))
    if abs(angle) > 0.03:
        rgb = rgb.rotate(angle, resample=Image.BICUBIC, fillcolor=(0, 0, 0))

    gray = np.array(rgb.convert("L"))
    r0, r1, c0, c1 = content_bbox(gray)
    content = gray[r0:r1, c0:c1]
    ch, cw = content.shape
    ink = _otsu(content)

    # Columns are found on the middle of the page, which is body text on every
    # layout, so a masthead can never distort the x boundaries.
    xs, conf = detect_column_boundaries(content[int(ch * 0.45):int(ch * 0.85), :], ink)
    if min(conf) < 0.3:
        print(f"  [warn] weak column detection on {os.path.basename(image_path)} "
              f"(band agreement {['%.0f%%' % (c*100) for c in conf]}) — "
              f"run debug_dump_slices() on this page")

    _, geo_bottom = estimate_body_band(content, ink, xs)

    probe = layout_probe(rgb, os.path.basename(image_path)) if LAYOUT_PROBE else None
    if probe:
        top_frac, bottom_frac, n_cols = probe
        if n_cols != NUM_COLUMNS:
            print(f"  [warn] {os.path.basename(image_path)} looks like {n_cols} "
                  f"columns, not {NUM_COLUMNS} — check this page by hand")
        if geo_bottom is not None:
            bottom_frac = max(bottom_frac, geo_bottom)
    else:
        top_frac = FALLBACK_HEADER_FRAC_FIRST if is_first_page else FALLBACK_HEADER_FRAC_OTHER
        bottom_frac = 1.0 - FALLBACK_FOOTER_FRAC
        if geo_bottom is not None:
            bottom_frac = min(1.0, geo_bottom + 0.02)

    head_h = max(0, int(ch * top_frac))
    foot_top = min(ch, int(ch * bottom_frac))
    body = content[head_h:foot_top, :]
    body_h = body.shape[0]
    foot_h = ch - foot_top

    out = []

    if head_h > 40:
        crop = rgb.crop((c0, r0, c0 + cw, r0 + head_h))
        out.append((_encode(crop), "Header", 1))
        crop.close()

    for idx in range(NUM_COLUMNS):
        cx0, cx1 = xs[idx], xs[idx + 1]
        col_gray = body[:, cx0:cx1]

        if cut_offset:
            shifted = np.roll(col_gray, -cut_offset, axis=0)
            cuts = compute_row_cuts(shifted, ink, MAX_SLICE_LONG_EDGE_PX)
            cuts = sorted(set(min(max(c + cut_offset, 0), body_h) for c in cuts) | {0, body_h})
        else:
            cuts = compute_row_cuts(col_gray, ink, MAX_SLICE_LONG_EDGE_PX)

        for i in range(len(cuts) - 1):
            top = max(0, cuts[i] - (SLICE_OVERLAP_PX if i else 0))
            crop = rgb.crop((c0 + cx0, r0 + head_h + top,
                             c0 + cx1, r0 + head_h + cuts[i + 1]))
            out.append((_encode(crop), f"Column {idx + 1}", i + 1))
            crop.close()

    if foot_h > 40:
        crop = rgb.crop((c0, r1 - foot_h, c0 + cw, r1))
        out.append((_encode(crop), "Footer", 1))
        crop.close()

    rgb.close()
    return out


# ===========================================================================
# STITCHING AND DIFFING
# ===========================================================================

def _lines(text):
    return [l.rstrip() for l in text.strip().splitlines() if l.strip()]


def _norm_line(l):
    """Key for matching lines across slices: case, spacing, quote style and
    a trailing hyphen all vary between passes without changing the line."""
    l = l.lower().replace("\u00ad", "")
    l = re.sub(r"[«»\"“”„‘’']", "", l)
    l = re.sub(r"[-—–]\s*$", "", l)
    return re.sub(r"\s+", " ", l).strip()


def stitch(slice_texts, window=28, min_block_chars=25, anchor_slack=8,
           fallback_threshold=0.85):
    """Joins the vertical sub-slices of one column, removing the deliberate
    overlap.

    Finds where the overlap actually is instead of guessing how long it is.
    The earlier approach — try the longest candidate overlap first, accept the
    first one scoring above a threshold — over-trims by exactly one line
    whenever the tail and head windows are off by one, which is common: a real
    7-line overlap scored 0.993, but the 8-line candidate scored 0.884 and was
    tested first, so it won and ate the following line.

    The anchor is the longest run of identical lines near the seam. It is
    measured in characters, not lines: when the two slices render the overlap
    slightly differently (ѣ/е on one line, a word hyphenated as "со-" in one
    and "собра-" in the other) only a single line may survive intact, and one
    long identical line is ample evidence of where the seam is.

    Splicing keeps the LATER slice's copy of the overlapping text. The earlier
    slice's final line sits on the crop's bottom edge and is often clipped
    ("въ сво-" where the later slice has the whole "въ свобо-").
    """
    usable = [t for t in slice_texts if t and not t.startswith("[API_ERROR:")]
    if not usable:
        return "\n\n".join(slice_texts).strip()

    acc = _lines(usable[0])
    for text in usable[1:]:
        cur = _lines(text)
        if not cur:
            continue

        tail, head = acc[-window:], cur[:window]
        na = [_norm_line(l) for l in tail]
        nb = [_norm_line(l) for l in head]
        m = difflib.SequenceMatcher(None, na, nb, autojunk=False) \
                   .find_longest_match(0, len(na), 0, len(nb))

        matched_chars = sum(len(na[m.a + i]) for i in range(m.size))
        # The overlap sits at the seam by construction, so a match far from
        # the start of cur or far from the end of acc is a coincidence.
        anchored = (m.size > 0
                    and m.b <= anchor_slack
                    and (m.a + m.size) >= len(tail) - anchor_slack)

        if anchored and matched_chars >= min_block_chars:
            acc = acc[:len(acc) - len(tail) + m.a] + cur[m.b:]
            continue

        # No usable anchor: the passes disagreed throughout the overlap, or
        # there is genuinely none. Fall back to character similarity, taking
        # the BEST-scoring length rather than the longest above a threshold,
        # and demanding a high score before cutting anything.
        best_k, best_r = 0, 0.0
        for k in range(1, min(window, len(acc), len(cur)) + 1):
            t = " ".join(na[-k:]) if k <= len(na) else None
            h = " ".join(nb[:k]) if k <= len(nb) else None
            if not t or not h or len(t) < 25 or len(h) < 25:
                continue
            r = difflib.SequenceMatcher(None, t, h).ratio()
            if r > best_r:
                best_k, best_r = k, r
        if best_k and best_r > fallback_threshold:
            acc = acc[:-best_k] + cur[best_k:]
        else:
            acc.extend(cur)

    return "\n".join(acc)


def diff_report(text_a, text_b):
    """Word-level disagreement between the two passes. Everything listed here
    is a spot where the model was not self-consistent — the only places a
    human actually needs to look."""
    a, b = text_a.split(), text_b.split()
    sm = difflib.SequenceMatcher(None, a, b)
    issues = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        before = " ".join(a[max(0, i1 - 6):i1])
        issues.append(f"- `…{before}` → pass 1: **{' '.join(a[i1:i2]) or '∅'}** / "
                      f"pass 2: **{' '.join(b[j1:j2]) or '∅'}**")
    return issues, sm.ratio()


# ===========================================================================
# PAGE / ISSUE / RUN
# ===========================================================================

async def _run_slice(sem, image_bytes, block, part, loop, pool):
    async with sem:
        return await loop.run_in_executor(
            pool, functools.partial(transcribe, image_bytes, block, part))


async def transcribe_page(path, is_first, sem, pool, offset=0):
    loop = asyncio.get_running_loop()
    slices = await loop.run_in_executor(
        pool, functools.partial(slice_page, path, is_first, offset))
    if not slices:
        return None, [], 0

    results = await asyncio.gather(*[
        _run_slice(sem, b, blk, part, loop, pool) for b, blk, part in slices])

    grouped, order = {}, []
    for (_, blk, _), text in zip(slices, results):
        if blk not in grouped:
            grouped[blk] = []
            order.append(blk)
        grouped[blk].append(text)

    page = "\n\n".join(s for s in (stitch(grouped[k]) for k in order) if s.strip())
    errors = [r for r in results if r.startswith("[API_ERROR:")]
    return page, errors, len(slices)


async def process_issue(folder, sem, pool, n, total):
    """The .md is always rebuilt from scratch. That is cheap because every
    API result is cached, so a rebuild after an interruption costs nothing for
    the pages already done."""
    name = os.path.basename(folder)
    parent = os.path.dirname(folder)
    out_path = os.path.join(parent, f"Issue_{name}_transcribed.md")
    tmp_path = out_path + ".partial"

    exts = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
    images = sorted([f for f in os.listdir(folder)
                     if os.path.splitext(f)[1].lower() in exts], key=natural_sort_key)
    if not images:
        print(f"[{n}/{total}] skip {name} (no images)")
        return

    if os.path.exists(out_path):
        print(f"[{n}/{total}] skip {name} (complete)")
        return

    print(f"[{n}/{total}] {name} ({len(images)} pages)")
    incomplete = False

    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {name}\n\n**Source:** `{folder}`  \n"
                 f"**Pages:** {len(images)}  \n"
                 f"**Model:** {MODEL_ID}\n\n---\n")

        for i, fname in enumerate(images):
            path = os.path.join(folder, fname)
            before = CACHE.hits if CACHE else 0

            page, errors, n_slices = await transcribe_page(
                path, i == 0, sem, pool)

            if page is None:
                fh.write(f"\n## Page {i+1} — `{fname}`\n\n**[slicing failed]**\n\n---\n")
                incomplete = True
                continue

            fh.write(f"\n## Page {i+1} — `{fname}`\n\n")
            if errors:
                fh.write(f"> ⚠ {len(errors)} slice(s) failed — re-run to retry "
                         f"just those.\n\n")
                incomplete = True

            if SECOND_PASS:
                page2, errors2, _ = await transcribe_page(
                    path, i == 0, sem, pool, offset=SECOND_PASS_OFFSET_PX)
                incomplete = incomplete or bool(errors2)
                issues, ratio = diff_report(page, page2 or "")
                fh.write(f"<!-- pass agreement: {ratio:.4f} -->\n\n")
                fh.write(page + "\n")
                if issues:
                    fh.write(f"\n<details><summary>⚠ {len(issues)} point(s) where "
                             f"the two passes disagreed — review these</summary>\n\n")
                    fh.write("\n".join(issues[:300]) + "\n\n</details>\n")
                note = f"agreement {ratio:.3f}, {len(issues)} flags"
            else:
                fh.write(page + "\n")
                note = "ok"

            cached_now = (CACHE.hits - before) if CACHE else 0
            print(f"  page {i+1}/{len(images)} — {n_slices} slices, "
                  f"{cached_now} from cache, {note}")

            fh.write("\n---\n")
            fh.flush()
            os.fsync(fh.fileno())
            gc.collect()

    if incomplete:
        print(f"[{n}/{total}] {name}: finished with errors — left as "
              f"{os.path.basename(tmp_path)}; re-run to retry the failed slices only")
    else:
        os.replace(tmp_path, out_path)
        print(f"[{n}/{total}] {name}: done")


def discover(root):
    """Issue subfolders of ROOT_FOLDER, plus ROOT_FOLDER itself if the images
    sit directly in it."""
    if not os.path.isdir(root):
        raise SystemExit(f"Root folder not found: {root}")
    exts = (".jpg", ".jpeg", ".png", ".tif", ".tiff")
    found = []
    for e in os.scandir(root):
        if e.is_dir():
            try:
                if any(f.lower().endswith(exts) for f in os.listdir(e.path)):
                    found.append(e.path)
            except PermissionError:
                pass
    if not found and any(f.lower().endswith(exts) for f in os.listdir(root)):
        found = [root]
    found.sort(key=lambda p: natural_sort_key(os.path.basename(p)))
    return found


async def main():
    global CACHE

    cache_path = os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite")
    CACHE = ResultCache(cache_path)
    existing = CACHE.count()
    if existing:
        print(f"Cache: {existing} results already stored at {cache_path} — "
              f"resuming, these cost nothing to replay.\n")

    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)
    pool = ThreadPoolExecutor(max_workers=THREAD_POOL_SIZE)

    try:
        issues = discover(ROOT_FOLDER)
        if not issues:
            print("No images found.")
            return
        print(f"{len(issues)} issue folder(s) under {ROOT_FOLDER}\n")

        # Issues run one at a time: MAX_CONCURRENT_API_CALLS already saturates
        # the rate limit, and serial issues mean an interrupt leaves at most
        # one .partial behind instead of several.
        for j, folder in enumerate(issues, 1):
            await process_issue(folder, sem, pool, j, len(issues))
            gc.collect()

    except KeyboardInterrupt:
        print("\nInterrupted. Everything transcribed so far is cached — "
              "re-run the same command to continue from here.")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        if CACHE:
            print(f"\nCache: {CACHE.count()} results, "
                  f"{CACHE.hits} hits / {CACHE.misses} misses this run.")
            CACHE.close()


# ===========================================================================
# CALIBRATION HELPER — run this before any large batch
# ===========================================================================

def debug_dump_slices(image_path, out_dir="./slice_debug", is_first_page=False):
    """Writes every slice this page would produce, as numbered JPEGs, and
    prints the detected geometry. Set LAYOUT_PROBE = False first to make it
    fully offline. Open the JPEGs and check that no slice contains text from
    two different columns.

        python3 -c "from transcribe_newspapers_gemini import debug_dump_slices as d; \
                    d('page_01.jpg', is_first_page=True)"
    """
    os.makedirs(out_dir, exist_ok=True)
    with Image.open(image_path) as raw:
        angle = estimate_skew(raw.convert("L"))
    print(f"{os.path.basename(image_path)}: skew {angle:+.2f}°")

    for i, (data, blk, part) in enumerate(slice_page(image_path, is_first_page), 1):
        safe = f"{blk}_{part}".replace(" ", "_")
        with open(os.path.join(out_dir, f"{i:03d}_{safe}.jpg"), "wb") as f:
            f.write(data)
        with Image.open(io.BytesIO(data)) as im:
            print(f"  {i:03d} {blk} part {part}: {im.size[0]}×{im.size[1]}")


CALIBRATION_NOTES = """
Measured on four sample pages (1966×2860 px):

  skew                 -1.10°, -0.80°, +0.30°, -0.05°
  paper brightness      median 183-202  (a fixed 245 cutoff sees the whole
                                          page as ink — use Otsu)
  content width         1907-1928 px after deskew
  left paper margin     109 px to 182 px — varies 73 px between pages
  column pitch          400, 402, 403, 404, 407, 414 px  (very stable)
  detected boundaries   p1 536/943/1342   p2 562/962/1376
                        p3 512/914/1317   p4 585/989/1392
  body line pitch       22-23 px  (x-height ~8 px)
  text per full slice   ~60 lines × ~40 chars ≈ 2400 characters

Consequences:

  * An even NUM_COLUMNS split puts boundary 1 at x≈477 on every page. The
    real boundary is at 512-585. That is 35-108 px, up to a quarter of a
    column, of the wrong column inside every slice.

  * With a 22 px line pitch, any downscaling before the API hurts. Keep the
    slice long edge under ~1450 px so no resize happens. A whole column is
    2740 px tall and would be downscaled ~0.57x.

Approaches tried for finding the gutters and rejected, with measurements, so
nobody spends the afternoon again:

  * Whole-page ink profile, look for dips at the gutters. The averaged
    profile across pages 2-4 is flat: 0.146 to 0.199 ink at every x, no dip
    anywhere. The sheets are photographed paper, so they are warped, not
    merely rotated, and a gutter drifts sideways enough over 2700 px to
    smear itself out entirely.

  * Detect the thin printer's rule in each gutter as a high-ink spike. Found
    0 of 3 internal rules on two pages, 2 of 3 on another, for the same
    reason. Band voting works because inside a 270 px band the drift is
    small; that is what detect_column_boundaries does.

For finding where the column block starts and ends vertically:

  * Per-band gutter blankness. Does not separate masthead from body: the
    masthead has whitespace near the gutter x-positions by chance, so page 1
    scored 3/3 "blank gutters" straight through the masthead.

  * Full-width horizontal rules as anchors. Warp again — a rule drifts
    vertically across the page width, so it never registers as one dark row.
    Found 1 of ~6 expected rules across three pages.

  * Line-pitch autocorrelation per column (estimate_body_band). Works at the
    foot of the page — it correctly stopped above page 4's full-width banner
    at 0.807 — but runs ~190 px late at the top of a front page, because
    large headlines break the 22 px periodicity. Kept as the bottom-edge
    check and as the fallback, not as the primary.

Hence layout_probe: one cheap downscaled call per page, cached like
everything else. Roughly 10% on top of transcription cost, and it survives
layouts these four samples do not contain but a full 1917-1918 run certainly
will (obituary pages, full-page appeals, 3-column special editions).
"""

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        # asyncio re-raises during task cleanup; the message and the cache
        # flush already happened inside main().
        raise SystemExit(130)