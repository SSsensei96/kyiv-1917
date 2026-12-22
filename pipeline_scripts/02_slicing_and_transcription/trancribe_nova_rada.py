"""
Transcribe "Нова Рада" (Kyiv, 1917) from scanned JPGs.
Column-based slicing, async, resumable with SQLite cache.
"""

import os
import io
import re
import gc
import time
import sqlite3
import hashlib
import asyncio

import numpy as np
from PIL import Image
from google import genai
from google.genai import types

# ===========================================================================
# CONFIGURATION
# ===========================================================================

ROOT_FOLDER = r"./data\downloader\downloads\Нова_рада_1917"

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-2.5-flash"

# --- layout --------------------------------------------------------------
NUM_COLUMNS = 5

# "page1"  masthead band on the front page only
# "always" also sends the thin running head on later pages
# "off"    no band pass at all
HEADER_MODE = "page1"

HEADER_FRAC_FIRST = 0.20
HEADER_FRAC_OTHER = 0.055

DESKEW_MODE = "rules"        # "rules" | "text" | "off"
DESKEW_RANGE_DEG = 2.0
DESKEW_FINE_STEP = 0.05
DESKEW_MIN_GAIN = 0.10

RULE_MIN_INK = 0.85
GUTTER_SEARCH_PX = 190
GRID_TOLERANCE = 0.25
RULE_INSET = 4               # px trimmed off each side of a boundary

# --- image sizing --------------------------------------------------------
API_MAX_LONG_EDGE_PX = 3072
UPSCALE_FACTOR = 1.5
BAND_MAX_LONG_EDGE_PX = 1450

# Slices with estimated text exceeding this will split into 2 parts.
# Full columns (~5,500 chars) will split; half-pages (~2,000 chars) stay 1 slice.
SPLIT_THRESHOLD_CHARS = 3500

# Smoke alarm threshold (only triggers on genuinely large columns)
COMPLETENESS_MIN_RATIO = 0.50
MIN_CHARS_TO_TRIGGER_WATCHDOG = 2800

# --- slicing helpers -----------------------------------------------------
SLICE_OVERLAP_PX = 160
MIN_SLICE_HEIGHT_PX = 300
BLANK_ROW_SEARCH_WINDOW_PX = 200
BLANK_ROW_FRACTION = 0.93

# --- API -----------------------------------------------------------------
MAX_OUTPUT_TOKENS = 6144
TEMPERATURE = 0.2
MAX_CONCURRENT_API_CALLS = 10
MAX_RETRIES = 3

# Version bump to invalidate earlier cached cuts
PROMPT_VERSION = 4

if not API_KEY:
    raise SystemExit("Set GEMINI_API_KEY in the environment.")

client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# CACHE
# ===========================================================================

class ResultCache:
    def __init__(self, path):
        self.path = path
        self._lock = asyncio.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS results ("
            "  key TEXT PRIMARY KEY,"
            "  value TEXT,"
            "  created REAL)"
        )
        self._conn.commit()
        self.hits = 0
        self.misses = 0

    @staticmethod
    def key(payload_bytes, tag):
        h = hashlib.sha256()
        h.update(str(PROMPT_VERSION).encode())
        h.update(MODEL_ID.encode())
        h.update(str(tag).encode())
        h.update(payload_bytes)
        return h.hexdigest()

    async def get(self, key):
        async with self._lock:
            row = self._conn.execute(
                "SELECT value FROM results WHERE key=?", (key,)).fetchone()
        if row is None:
            self.misses += 1
            return None
        self.hits += 1
        return row[0]

    async def put(self, key, value):
        async with self._lock:
            try:
                self._conn.execute(
                    "INSERT OR REPLACE INTO results (key, value, created) VALUES (?,?,?)",
                    (key, value, time.time()))
                self._conn.commit()
            except sqlite3.ProgrammingError:
                pass

    def count(self):
        return self._conn.execute("SELECT COUNT(*) FROM results").fetchone()[0]

    def close(self):
        if self._conn:
            try:
                self._conn.close()
            except Exception:
                pass
            self._conn = None


CACHE = None


# ===========================================================================
# SANITIZER (ANTI-DEGENERATION)
# ===========================================================================

def sanitize_repetition(text: str) -> str:
    """Collapses loops of repeating punctuation, multi-line blocks, and numbered lists."""
    if not text:
        return ""

    text = re.sub(r'([.\-_—=~*])(?:\s*\1){3,}', r'\1\1\1', text)
    lines = text.splitlines()
    if len(lines) < 4:
        return text

    # Collapse numbered list loops
    cleaned = []
    seen_phrases = {}
    for line in lines:
        normalized = re.sub(r'^\s*(\d+[\.\)]|[-*•])\s*', '', line).strip().lower()
        if len(normalized) > 15:
            count = seen_phrases.get(normalized, 0)
            if count >= 2:
                continue
            seen_phrases[normalized] = count + 1
        cleaned.append(line)
    lines = cleaned

    # Collapse multi-line repeating blocks
    for block_size in (1, 2, 3):
        res = []
        i = 0
        while i < len(lines):
            curr_block = lines[i:i + block_size]
            repeats = 0
            while (i + (repeats + 1) * block_size <= len(lines) and
                   lines[i + repeats * block_size : i + (repeats + 1) * block_size] == curr_block and
                   any(l.strip() for l in curr_block)):
                repeats += 1
            if repeats >= 2:
                res.extend(curr_block * 2)
                i += (repeats + 1) * block_size
            else:
                res.append(lines[i])
                i += 1
        lines = res

    return "\n".join(lines).strip()


# ===========================================================================
# IMAGE GEOMETRY
# ===========================================================================

def _otsu(a):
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


def content_bbox(gray, bright=100, frac=0.02):
    rows = np.where((gray > bright).mean(axis=1) > frac)[0]
    cols = np.where((gray > bright).mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def rule_profile(content, slabs=8):
    h, w = content.shape
    band = content[int(h * 0.10):int(h * 0.97), :]
    sh = max(1, band.shape[0] // slabs)
    profs = [(band[j * sh:(j + 1) * sh, :] < 150).mean(axis=0) for j in range(slabs)]
    return np.max(np.stack(profs), axis=0)


def rule_sharpness(gray, n_cols=NUM_COLUMNS):
    r0, r1, c0, c1 = content_bbox(gray)
    content = gray[r0:r1, c0:c1]
    w = content.shape[1]
    peaks = rule_profile(content)
    total = 0.0
    for k in range(1, n_cols):
        expected = int(w * k / n_cols)
        lo = max(0, expected - GUTTER_SEARCH_PX)
        hi = min(w - 1, expected + GUTTER_SEARCH_PX)
        total += float(peaks[lo:hi].max())
    return total


def estimate_skew_text(pil_gray):
    W, H = pil_gray.size
    sub = pil_gray.crop((int(W * 0.15), int(H * 0.45), int(W * 0.85), int(H * 0.90)))

    def score(ang):
        a = np.array(sub.rotate(ang, resample=Image.BILINEAR, fillcolor=255))
        m = int(a.shape[0] * 0.08)
        return (a[m:-m, :] < 140).mean(axis=1).var()

    coarse = max(np.arange(-DESKEW_RANGE_DEG, DESKEW_RANGE_DEG + 0.01, 0.25), key=score)
    fine = max(np.arange(coarse - 0.25, coarse + 0.251, DESKEW_FINE_STEP), key=score)
    return float(fine)


def estimate_skew(pil_gray):
    if DESKEW_MODE == "off":
        return 0.0
    if DESKEW_MODE == "text":
        return estimate_skew_text(pil_gray)

    base = rule_sharpness(np.array(pil_gray))

    def score(ang):
        if abs(ang) < 1e-6:
            return base
        r = pil_gray.rotate(float(ang), resample=Image.BILINEAR, fillcolor=0)
        return rule_sharpness(np.array(r))

    coarse = max(np.arange(-DESKEW_RANGE_DEG, DESKEW_RANGE_DEG + 0.01, 0.25), key=score)
    fine = max(np.arange(coarse - 0.25, coarse + 0.251, DESKEW_FINE_STEP), key=score)

    weak = 0.5 * (NUM_COLUMNS - 1)
    if base < weak and score(fine) < weak:
        return estimate_skew_text(pil_gray)
    if score(fine) - base < DESKEW_MIN_GAIN:
        return 0.0
    return float(fine)


def detect_column_boundaries(content, n_cols=NUM_COLUMNS):
    h, w = content.shape
    peaks = rule_profile(content)

    found = []
    for k in range(1, n_cols):
        expected = int(w * k / n_cols)
        lo = max(0, expected - GUTTER_SEARCH_PX)
        hi = min(w - 1, expected + GUTTER_SEARCH_PX)
        x = lo + int(np.argmax(peaks[lo:hi]))
        found.append((k, int(x), float(peaks[x])))

    solid = [(k, x) for k, x, pk in found if pk >= RULE_MIN_INK]
    if len(solid) >= 2:
        ks = np.array([k for k, _ in solid], dtype=float)
        xs = np.array([x for _, x in solid], dtype=float)
        pitch, intercept = np.polyfit(ks, xs, 1)
    else:
        pitch, intercept = w / n_cols, 0.0

    interior, marks = [], []
    for k, x, pk in found:
        predicted = intercept + pitch * k
        if pk >= RULE_MIN_INK and abs(x - predicted) <= GRID_TOLERANCE * pitch:
            interior.append(int(x))
            marks.append("rule")
        elif pk >= RULE_MIN_INK:
            interior.append(int(round(predicted)))
            marks.append("fit")
        else:
            interior.append(int(round(predicted)))
            marks.append("merged")

    if marks.count("merged") > (n_cols - 1) // 2:
        marks = ["fit" if m == "merged" else m for m in marks]

    kept = [x for x, m in zip(interior, marks) if m != "merged"] or interior
    left = max(0, interior[0] - int(pitch))
    right = min(w, interior[-1] + int(pitch))
    return [left] + kept + [right], marks, float(pitch), interior


def count_text_lines(strip_gray, ink_threshold, min_frac=0.06):
    p = (strip_gray < ink_threshold).mean(axis=1)
    on = p > min_frac
    if on.size < 2:
        return 0
    return int(np.sum(on[1:] & ~on[:-1]))


def estimate_chars(strip_gray, ink_threshold):
    lines = count_text_lines(strip_gray, ink_threshold)
    return int(lines * max(1, strip_gray.shape[1] / 13))


def find_column_bottom(col_gray, ink_threshold, min_ink_frac=0.03):
    """Finds the row where text actually ends in this column (trims trailing blank paper)."""
    h = col_gray.shape[0]
    p = (col_gray < ink_threshold).mean(axis=1)
    inked_rows = np.where(p > min_ink_frac)[0]
    if len(inked_rows) == 0:
        return h
    # Add a generous 30 px padding past the last text row
    return min(h, int(inked_rows.max()) + 30)


def compute_row_cuts(col_gray, ink_threshold, n_parts):
    H = col_gray.shape[0]
    if n_parts <= 1:
        return [0, H]

    blank_frac = (col_gray > ink_threshold).mean(axis=1)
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


def effective_upscale(w, h):
    cap = API_MAX_LONG_EDGE_PX / max(w, h)
    return max(1.0, min(UPSCALE_FACTOR, cap))


def encode_strip(pil_img, quality=90):
    s = effective_upscale(pil_img.width, pil_img.height)
    if s > 1.001:
        pil_img = pil_img.resize((int(pil_img.width * s), int(pil_img.height * s)),
                                 Image.LANCZOS)
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=quality, optimize=True)
    data = buf.getvalue()
    buf.close()
    return data


def encode_band(pil_img, quality=92):
    w, h = pil_img.size
    long_edge = max(w, h)
    if long_edge > BAND_MAX_LONG_EDGE_PX:
        s = BAND_MAX_LONG_EDGE_PX / long_edge
        pil_img = pil_img.resize((max(1, int(w * s)), max(1, int(h * s))), Image.LANCZOS)
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=quality, optimize=True)
    data = buf.getvalue()
    buf.close()
    return data


# ===========================================================================
# SLICING
# ===========================================================================

def slice_page(image_path, is_first_page=False):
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

    edges, marks, pitch, _ = detect_column_boundaries(content, NUM_COLUMNS)

    top_frac = HEADER_FRAC_FIRST if is_first_page else HEADER_FRAC_OTHER
    head_h = max(0, int(ch * top_frac))

    want_header = (HEADER_MODE == "always"
                   or (HEADER_MODE == "page1" and is_first_page))
    if not want_header:
        head_h = 0

    body = content[head_h:ch, :]
    out = []

    if want_header and head_h > 40:
        crop = rgb.crop((c0, r0, c0 + cw, r0 + head_h))
        out.append((encode_band(crop), "Header", 1, 0))
        crop.close()

    n_strips = len(edges) - 1
    for idx in range(n_strips):
        cx0 = edges[idx] + (RULE_INSET if idx > 0 else 0)
        cx1 = edges[idx + 1] - (RULE_INSET if idx < n_strips - 1 else 0)
        col_gray_full = body[:, cx0:cx1]

        # Trim trailing blank space so half-empty columns don't send empty paper
        col_actual_h = find_column_bottom(col_gray_full, ink)
        col_gray = col_gray_full[:col_actual_h, :]

        est = estimate_chars(col_gray, ink)

        # Dynamic splitting: full columns (>3500 chars) split into 2 parts;
        # half-pages or short columns stay as 1 clean slice.
        n_parts = 2 if est >= SPLIT_THRESHOLD_CHARS else 1

        cuts = compute_row_cuts(col_gray, ink, n_parts)
        for i in range(len(cuts) - 1):
            top = max(0, cuts[i] - (SLICE_OVERLAP_PX if i else 0))
            part_est = estimate_chars(col_gray[top:cuts[i + 1], :], ink)
            crop = rgb.crop((c0 + cx0, r0 + head_h + top,
                             c0 + cx1, r0 + head_h + cuts[i + 1]))
            out.append((encode_strip(crop), f"Column {idx + 1}", i + 1, part_est))
            crop.close()

    rgb.close()
    return out


# ===========================================================================
# PROMPTS
# ===========================================================================

ORTHOGRAPHY = """Orthography — this is the most important rule:
- The paper is Ukrainian, printed in Kyiv in 1917. Keep the spelling exactly
  as printed, including period forms: кляса, соціялістичний, ріжний, инший,
  инакше, катедра, Народнього, сьвято, руський, оріентація, ґ.
- Keep doubled dating as printed ("2 квітня (апріля) 1917 р.").
- Some material — quoted documents, Russian paper titles, advertisements — is
  in pre-1918 RUSSIAN. Keep ѣ, і, ѳ, ѵ and word-final ъ there.
- Do NOT modernise, do NOT correct grammar, do NOT normalise anything."""

COLUMN_PROMPT = f"""Transcribe this newspaper column slice from the
1917 Kyiv newspaper "Нова Рада".

{ORTHOGRAPHY}

Layout & rules:
1. Transcribe strictly top to bottom, every visible word. Never summarise.
   IMPORTANT: Ensure you transcribe all the way to the very bottom of the image. Do NOT omit or stop before the final lines at the bottom edge.
2. The strip was cut between the printed column rules. Ignore slivers of the
   neighbouring column along the left and right edges.
3. Skip anything cut off mid-letter at the very top.
4. Rejoin words hyphenated across line breaks.
5. Mark article titles with ## and subheadings with ###. Keep datelines,
   by-lines and signatures on their own lines.
6. ANTI-REPETITION (CRITICAL):
   - In numbered lists, transcribe ONLY the items that actually exist in the image.
   - NEVER invent or repeat identical items (e.g. repeating "4. Всі школи...", "5. Всі школи...").
   - If a list finishes on the page, move immediately to the next article or stop.
7. DIVIDERS & REPETITIONS:
   - For a horizontal rule between articles, output a single '---' on its own line.
   - NEVER output long runs of repeating dashes, dots, underscores or symbols.
   - For tabular leader dots use at most three dots '...'.
8. If text is damaged or unreadable, use [нрзб]. Library stamps and
   handwritten marginalia are not part of the text — skip them.
9. Return ONLY the transcribed text."""

HEADER_PROMPT = f"""This is the head band of a page of the 1917 Kyiv newspaper
"Нова Рада" — the strip above the columns.

Transcribe the masthead, the price line, the subscription table, the editorial
address, and the issue line (number, weekday, date). Keep the PRINTED page
number if it is visible.

Do NOT transcribe ordinary column body text.
If the band holds nothing but a blank rule, return exactly: [NO HEADER]

DIVIDERS & REPETITIONS:
- Do NOT output repeating dots, dashes or filler lines.

{ORTHOGRAPHY}

Return ONLY the transcribed text."""


# ===========================================================================
# ASYNC TRANSCRIPTION WORKER
# ===========================================================================

def split_jpeg_vertically(image_bytes):
    img = Image.open(io.BytesIO(image_bytes))
    g = np.array(img.convert("L"))
    th = _otsu(g)
    H = g.shape[0]
    blank = (g > th).mean(axis=1)
    lo, hi = int(H * 0.35), int(H * 0.65)
    cut = lo + int(np.argmax(blank[lo:hi]))

    def enc(im):
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=90, optimize=True)
        d = buf.getvalue()
        buf.close()
        return d

    top = enc(img.crop((0, 0, img.width, cut)))
    bottom = enc(img.crop((0, cut, img.width, H)))
    img.close()
    return top, bottom


async def transcribe_image(image_bytes, prompt, tag, sem, expected_chars=0, depth=0):
    key = ResultCache.key(image_bytes, tag)
    cached = await CACHE.get(key)
    if cached is not None:
        return cached

    async with sem:
        for attempt in range(MAX_RETRIES):
            try:
                resp = await client.aio.models.generate_content(
                    model=MODEL_ID,
                    contents=[
                        types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                        prompt,
                    ],
                    config=types.GenerateContentConfig(
                        temperature=TEMPERATURE,
                        max_output_tokens=MAX_OUTPUT_TOKENS,
                        thinking_config=types.ThinkingConfig(thinking_budget=0),
                    )
                )
                text = sanitize_repetition((resp.text or "").strip())

                try:
                    fr = resp.candidates[0].finish_reason
                    if str(fr).upper().endswith("MAX_TOKENS"):
                        print(f"  [!] {tag}: TRUNCATED at output limit")
                        text += "\n\n[TRUNCATED: hit max_output_tokens]"
                except Exception:
                    pass

                # Watchdog only triggers on genuinely dense columns (expected_chars >= 2800)
                # Never triggers on half-pages, short notes, or sparse adverts.
                if (expected_chars >= MIN_CHARS_TO_TRIGGER_WATCHDOG
                        and depth < 1
                        and len(text) < COMPLETENESS_MIN_RATIO * expected_chars):
                    print(f"  [short] {tag}: {len(text)} chars back, ~{expected_chars} "
                          f"expected — splitting and retrying")
                    top, bottom = split_jpeg_vertically(image_bytes)
                    halves = await asyncio.gather(
                        transcribe_image(top, prompt, f"{tag}a", sem,
                                         expected_chars // 2, depth + 1),
                        transcribe_image(bottom, prompt, f"{tag}b", sem,
                                         expected_chars // 2, depth + 1))
                    joined = "\n".join(h for h in halves if h.strip())
                    await CACHE.put(key, joined)
                    return joined

                await CACHE.put(key, text)
                return text
            except Exception as e:
                wait = (attempt + 1) * 3
                print(f"  [retry {attempt + 1}/{MAX_RETRIES}] {tag}: {e} (waiting {wait}s)")
                await asyncio.sleep(wait)

    return f"[ERROR: Failed to transcribe {tag}]"


# ===========================================================================
# MAIN PROCESSOR
# ===========================================================================

async def process_issue(folder, sem, n, total):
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
    loop = asyncio.get_running_loop()

    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {name}\n\n**Source:** `{folder}` | **Model:** {MODEL_ID} "
                 f"| **Columns:** {NUM_COLUMNS}\n\n---\n\n")

        for idx, fname in enumerate(images):
            path = os.path.join(folder, fname)
            slices = await loop.run_in_executor(None, slice_page, path, idx == 0)

            results = await asyncio.gather(*[
                transcribe_image(
                    data,
                    HEADER_PROMPT if blk == "Header" else COLUMN_PROMPT,
                    f"{name} p{idx + 1} {blk} {part}",
                    sem, est)
                for data, blk, part, est in slices])

            fh.write(f"## Page {idx + 1} — `{fname}`\n\n")
            n_parts_by_block = {}
            for _, blk, part, _ in slices:
                n_parts_by_block[blk] = max(n_parts_by_block.get(blk, 0), part)
            for (_, blk, part, _), text in zip(slices, results):
                if blk == "Header" and "[NO HEADER]" in text:
                    continue
                label = blk if n_parts_by_block[blk] == 1 else f"{blk} (part {part})"
                fh.write(f"### {label}\n\n{text}\n\n")

            fh.write("\n---\n\n")
            fh.flush()
            print(f"  ✓ page {idx + 1}/{len(images)} — {len(slices)} calls")
            gc.collect()

    os.replace(tmp_path, out_path)
    print(f"[{n}/{total}] {name}: complete\n")


def discover(root):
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
    CACHE = ResultCache(os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite"))
    existing = CACHE.count()
    if existing:
        print(f"Cache: {existing} results already stored.\n")

    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)

    try:
        issues = discover(ROOT_FOLDER)
        print(f"{len(issues)} issue folder(s) under {ROOT_FOLDER}\n")
        for j, folder in enumerate(issues, 1):
            await process_issue(folder, sem, j, len(issues))
            gc.collect()
    except KeyboardInterrupt:
        print("\nInterrupted. Progress saved.")
    finally:
        if CACHE:
            print(f"Cache: {CACHE.hits} hits, {CACHE.misses} misses")
            CACHE.close()


if __name__ == "__main__":
    asyncio.run(main())