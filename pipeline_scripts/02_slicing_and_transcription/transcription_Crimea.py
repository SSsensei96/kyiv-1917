"""
Transcribe "Крымъ" (Simferopol, 1918) from PDF files.
Pre-reformed Russian, adaptive layout, anti-hallucination, async with SQLite cache.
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

ROOT_FOLDER = r"./data\downloader\downloads\Крым_Общественно_политическая_и_литературная_газета\1918"

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-2.5-flash"

PDF_RENDER_DPI = 300

# Base grid: 6 columns
NUM_COLUMNS = 6

HEADER_MODE = "page1"        # "page1" | "always" | "off"
HEADER_FRAC_FIRST = 0.20
HEADER_FRAC_OTHER = 0.045

DESKEW_MODE = "rules"        # "rules" | "text" | "off"
DESKEW_RANGE_DEG = 2.0
DESKEW_FINE_STEP = 0.05
DESKEW_MIN_GAIN = 0.10

RULE_MIN_INK = 0.35          # Minimum ink fraction for a column separator rule
GUTTER_SEARCH_PX = 140
GRID_TOLERANCE = 0.25
RULE_INSET = 4

API_MAX_LONG_EDGE_PX = 3072
BAND_MAX_LONG_EDGE_PX = 1600

# Slicing: columns taller than this split into top/bottom halves
HEIGHT_SPLIT_THRESHOLD_PX = 2300
SLICE_OVERLAP_PX = 160
MIN_SLICE_HEIGHT_PX = 400
BLANK_ROW_SEARCH_WINDOW_PX = 250
BLANK_ROW_FRACTION = 0.93

# Generation settings: STRICT GREEDY DECODING TO STOP HALLUCINATION
TEMPERATURE = 0.0            # 0.0 eliminates creative continuation and loops
MAX_OUTPUT_TOKENS = 2048     # Slices are ~700 tokens; 2048 prevents runaway generation
MAX_CONCURRENT_API_CALLS = 8
MAX_RETRIES = 3

PROMPT_VERSION = 4

if not API_KEY or API_KEY.startswith("YOUR_"):
    raise SystemExit("Please configure your Gemini API key in API_KEY.")

client = genai.Client(api_key=API_KEY)


def natural_sort_key(s):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", s)]


# ===========================================================================
# PDF ENGINE
# ===========================================================================

def get_pdf_pages_count(pdf_path: str) -> int:
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_path)
        count = len(pdf)
        pdf.close()
        return count
    except ImportError:
        pass

    try:
        import fitz
        doc = fitz.open(pdf_path)
        count = len(doc)
        doc.close()
        return count
    except ImportError:
        pass

    raise ImportError("Please install pypdfium2: pip install pypdfium2")


def render_pdf_page_to_pil(pdf_path: str, page_idx: int, dpi: int = PDF_RENDER_DPI) -> Image.Image:
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_path)
        page = pdf[page_idx]
        img = page.render(scale=dpi / 72.0).to_pil().convert("RGB")
        pdf.close()
        return img
    except ImportError:
        pass

    try:
        import fitz
        doc = fitz.open(pdf_path)
        page = doc[page_idx]
        pix = page.get_pixmap(dpi=dpi)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()
        return img
    except ImportError:
        pass

    raise ImportError("No PDF engine available. Run: pip install pypdfium2")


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
# SANITIZER
# ===========================================================================

def sanitize_repetition(text: str) -> str:
    if not text:
        return ""

    text = re.sub(r'([.\-_—=~*])(?:\s*\1){3,}', r'\1\1\1', text)
    lines = text.splitlines()
    if len(lines) < 4:
        return text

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
# IMAGE GEOMETRY & BOUNDARIES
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


def content_bbox(gray, bright=90, frac=0.02):
    rows = np.where((gray > bright).mean(axis=1) > frac)[0]
    cols = np.where((gray > bright).mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def rule_profile(content, slabs=8):
    h, w = content.shape
    band = content[int(h * 0.12):int(h * 0.95), :]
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


def estimate_skew(pil_gray):
    if DESKEW_MODE == "off":
        return 0.0

    base = rule_sharpness(np.array(pil_gray))

    def score(ang):
        if abs(ang) < 1e-6:
            return base
        r = pil_gray.rotate(float(ang), resample=Image.BILINEAR, fillcolor=0)
        return rule_sharpness(np.array(r))

    coarse = max(np.arange(-DESKEW_RANGE_DEG, DESKEW_RANGE_DEG + 0.01, 0.25), key=score)
    fine = max(np.arange(coarse - 0.25, coarse + 0.251, DESKEW_FINE_STEP), key=score)

    if score(fine) - base < DESKEW_MIN_GAIN:
        return 0.0
    return float(fine)


def detect_column_boundaries(content, n_cols=NUM_COLUMNS, is_first_page=False):
    """
    Detects boundaries. On Page 1, if Boundary 1 has no printed rule,
    Columns 1 & 2 are cleanly merged into one wide advertisement block.
    """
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

    interior = []
    labels = []

    k1, x1, pk1 = found[0]
    merge_col1_2 = (is_first_page and pk1 < 0.40)

    for k, x, pk in found:
        if k == 1 and merge_col1_2:
            continue

        predicted = int(round(intercept + pitch * k))
        if pk >= RULE_MIN_INK and abs(x - predicted) <= GRID_TOLERANCE * pitch:
            interior.append(int(x))
        else:
            interior.append(predicted)

    if merge_col1_2:
        labels = ["Columns 1-2 (Объявленія)"] + [f"Column {i}" for i in range(3, n_cols + 1)]
    else:
        labels = [f"Column {i}" for i in range(1, n_cols + 1)]

    left = max(0, int((intercept + pitch * 1) - pitch))
    right = min(w, int((intercept + pitch * (n_cols - 1)) + pitch))
    edges = [left] + interior + [right]

    return edges, labels


def find_column_bottom(col_gray, ink_threshold, min_ink_frac=0.03):
    h = col_gray.shape[0]
    p = (col_gray < ink_threshold).mean(axis=1)
    inked_rows = np.where(p > min_ink_frac)[0]
    if len(inked_rows) == 0:
        return h
    return min(h, int(inked_rows.max()) + 35)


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


def encode_strip(pil_img, quality=90):
    w, h = pil_img.size
    long_edge = max(w, h)
    if long_edge > API_MAX_LONG_EDGE_PX:
        s = API_MAX_LONG_EDGE_PX / long_edge
        pil_img = pil_img.resize((int(w * s), int(h * s)), Image.LANCZOS)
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

def slice_page(pil_rgb: Image.Image, is_first_page=False):
    rgb = pil_rgb.copy()

    angle = estimate_skew(rgb.convert("L"))
    if abs(angle) > 0.03:
        rgb = rgb.rotate(angle, resample=Image.BICUBIC, fillcolor=(0, 0, 0))

    gray = np.array(rgb.convert("L"))
    r0, r1, c0, c1 = content_bbox(gray)
    content = gray[r0:r1, c0:c1]
    ch, cw = content.shape
    ink = _otsu(content)

    edges, labels = detect_column_boundaries(content, NUM_COLUMNS, is_first_page)

    top_frac = HEADER_FRAC_FIRST if is_first_page else HEADER_FRAC_OTHER
    head_h = max(0, int(ch * top_frac))

    want_header = (HEADER_MODE == "always" or (HEADER_MODE == "page1" and is_first_page))
    if not want_header:
        head_h = 0

    body = content[head_h:ch, :]
    out = []

    if want_header and head_h > 40:
        crop = rgb.crop((c0, r0, c0 + cw, r0 + head_h))
        out.append((encode_band(crop), "Header", 1))
        crop.close()

    n_strips = len(edges) - 1
    for idx in range(n_strips):
        label = labels[idx]
        cx0 = edges[idx] + (RULE_INSET if idx > 0 else 0)
        cx1 = edges[idx + 1] - (RULE_INSET if idx < n_strips - 1 else 0)
        col_gray_full = body[:, cx0:cx1]

        col_actual_h = find_column_bottom(col_gray_full, ink)
        col_gray = col_gray_full[:col_actual_h, :]

        n_parts = 2 if col_actual_h >= HEIGHT_SPLIT_THRESHOLD_PX else 1

        cuts = compute_row_cuts(col_gray, ink, n_parts)
        for i in range(len(cuts) - 1):
            top = max(0, cuts[i] - (SLICE_OVERLAP_PX if i else 0))
            crop = rgb.crop((c0 + cx0, r0 + head_h + top,
                             c0 + cx1, r0 + head_h + cuts[i + 1]))
            out.append((encode_strip(crop), label, i + 1))
            crop.close()

    rgb.close()
    return out


# ===========================================================================
# PROMPTS
# ===========================================================================

ORTHOGRAPHY = """Orthography and Language Rules — CRITICAL:
- The newspaper is "Крымъ", published in Simferopol (1918) in PRE-REFORMED RUSSIAN.
- Transcribe EXACTLY as printed in pre-1918 Russian orthography:
  * Preserve ѣ (ять), і (и десятеричное), ѳ (фита), ѵ (ижица).
  * Preserve word-final hard signs: ъ (e.g. Крымъ, отъ, какъ, банкъ).
  * Preserve historical endings: -аго/-яго, -ыя/-ія, разныя, соціяльный, Петроградъ.
- Do NOT modernise, do NOT translate into modern Russian or Ukrainian.

ARABIC SCRIPT & ORNAMENTATION:
- Some advertisements or titles include text in ARABIC script.
- Do NOT transcribe Arabic letters. Simply output: [Текст арабской вязью] and proceed.
- Do NOT output long runs of dots, dashes, or borders. For leader dots use at most three dots '...'."""

COLUMN_PROMPT = f"""Transcribe this newspaper column slice from "Крымъ" (1918).

{ORTHOGRAPHY}

Strict Instructions:
1. Transcribe ONLY what is visibly printed from top to bottom.
2. CRITICAL ANTI-HALLUCINATION:
   - If text is cut off at the bottom edge mid-sentence or mid-word, transcribe up to the cut-off and STOP immediately.
   - NEVER invent, complete, or extrapolate sentences beyond the image.
   - NEVER hallucinate fake news, continuation, or repeated lines.
3. The strip was cut between columns. Ignore partial letters cut off at the extreme left or right borders.
4. Skip anything cut off horizontally at the very top edge.
5. Rejoin hyphenated words across line breaks.
6. Mark major article titles with ## and subheadings with ###. Keep datelines and signatures on their own lines.
7. For horizontal dividing lines between articles, output '---' on its own line.
8. If a word is damaged or illegible, write [нрзб].
9. Return ONLY the transcribed text."""

HEADER_PROMPT = f"""This is the head band of a page of "Крымъ" (1918) — the strip above the main columns.

Transcribe the masthead title, date, issue number, pricing, subscription terms,
and editorial office address. Keep the printed page number if visible.
For Arabic text lines in the masthead, write [Текст арабской вязью].

Do NOT transcribe ordinary body articles.
If the band contains only a blank line, return: [NO HEADER]

{ORTHOGRAPHY}

Return ONLY the transcribed text."""


# ===========================================================================
# ASYNC TRANSCRIPTION WORKER
# ===========================================================================

async def transcribe_image(image_bytes, prompt, tag, sem):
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
                        print(f"  [!] {tag}: reached token limit")
                except Exception:
                    pass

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

async def process_pdf(pdf_path, sem, n, total):
    base_name = os.path.splitext(os.path.basename(pdf_path))[0]
    parent_dir = os.path.dirname(pdf_path)
    out_path = os.path.join(parent_dir, f"Issue_{base_name}_transcribed.md")
    tmp_path = out_path + ".partial"

    if os.path.exists(out_path):
        print(f"[{n}/{total}] skip {base_name} (already transcribed)")
        return

    num_pages = get_pdf_pages_count(pdf_path)
    if num_pages == 0:
        print(f"[{n}/{total}] skip {base_name} (empty PDF)")
        return

    print(f"[{n}/{total}] {base_name} ({num_pages} pages)")
    loop = asyncio.get_running_loop()

    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(f"# Газета «Крымъ» (1918) — {base_name}\n\n"
                 f"**Source PDF:** `{os.path.basename(pdf_path)}` | **Model:** {MODEL_ID}\n\n---\n\n")

        for idx in range(num_pages):
            page_num = idx + 1
            pil_page = await loop.run_in_executor(None, render_pdf_page_to_pil, pdf_path, idx)
            slices = await loop.run_in_executor(None, slice_page, pil_page, idx == 0)
            pil_page.close()

            results = await asyncio.gather(*[
                transcribe_image(
                    data,
                    HEADER_PROMPT if blk == "Header" else COLUMN_PROMPT,
                    f"{base_name} p{page_num} {blk} {part}",
                    sem)
                for data, blk, part in slices])

            fh.write(f"## Страница {page_num}\n\n")
            n_parts_by_block = {}
            for _, blk, part in slices:
                n_parts_by_block[blk] = max(n_parts_by_block.get(blk, 0), part)
            for (_, blk, part), text in zip(slices, results):
                if blk == "Header" and "[NO HEADER]" in text:
                    continue
                label = blk if n_parts_by_block[blk] == 1 else f"{blk} (часть {part})"
                fh.write(f"### {label}\n\n{text}\n\n")

            fh.write("\n---\n\n")
            fh.flush()
            print(f"  ✓ page {page_num}/{num_pages} — {len(slices)} slices processed")
            gc.collect()

    os.replace(tmp_path, out_path)
    print(f"[{n}/{total}] {base_name}: complete\n")


def discover_pdfs(root):
    if not os.path.exists(root):
        raise SystemExit(f"Root path not found: {root}")
    if os.path.isfile(root) and root.lower().endswith(".pdf"):
        return [root]

    found = []
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f.lower().endswith(".pdf"):
                found.append(os.path.join(dirpath, f))
    found.sort(key=lambda p: natural_sort_key(os.path.basename(p)))
    return found


async def main():
    global CACHE
    cache_file = os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite") if os.path.isdir(ROOT_FOLDER) else ".ocr_cache.sqlite"
    CACHE = ResultCache(cache_file)
    existing = CACHE.count()
    if existing:
        print(f"Cache: {existing} results already stored.\n")

    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)

    try:
        pdfs = discover_pdfs(ROOT_FOLDER)
        print(f"{len(pdfs)} PDF file(s) found in {ROOT_FOLDER}\n")
        for j, pdf_path in enumerate(pdfs, 1):
            await process_pdf(pdf_path, sem, j, len(pdfs))
            gc.collect()
    except KeyboardInterrupt:
        print("\nInterrupted. Progress saved.")
    finally:
        if CACHE:
            print(f"Cache: {CACHE.hits} hits, {CACHE.misses} misses")
            CACHE.close()


if __name__ == "__main__":
    asyncio.run(main())