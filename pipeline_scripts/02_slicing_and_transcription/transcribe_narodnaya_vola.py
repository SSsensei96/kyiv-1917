"""
Transcribe "Народня Воля" (Kyiv, 1917) from scanned PDFs.

One .md file per PDF issue. Per page: one full-page pass for the masthead and
any full-width banner material, then one pass per column strip.

Differences from transcribe_golos_social_democrata_1917.py:
  * input is PDF, not a folder of JPGs
  * 4 columns instead of 3
  * content box found by ink, not by brightness (see get_content_box)
  * column strips are upscaled before being sent — the embedded scans are only
    1600x2400, so a raw strip is ~390 px wide
  * a header pass, because page 1 puts a masthead and full-width headlines
    above the columns and a full-height vertical cut shreds them
  * Ukrainian 1917 orthography in the prompt, with pre-reform Russian for the
    advertising pages
"""

import os
import io
import re
import gc
import glob
import time
import sqlite3
import hashlib
import asyncio
import threading
import functools
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pymupdf
from PIL import Image
from google import genai
from google.genai import types

# ===========================================================================
# CONFIGURATION
# ===========================================================================

ROOT_FOLDER = r"./data\narodna_volia_1917"
OUT_FOLDER = os.path.join(ROOT_FOLDER, "transcribed")

API_KEY = os.environ.get("GEMINI_API_KEY")
MODEL_ID = "gemini-2.5-flash"

NUM_COLUMNS = 4
GUTTER_MARGIN = 4       # px of slack on each side of a cut
UPSCALE = 2.0           # LANCZOS upscale of each strip before sending
HEADER_PASS = True      # extra full-page call for masthead / full-width blocks
HEADER_MAX_SIDE = 1800  # long edge of the downscaled page sent in that pass

MAX_CONCURRENT_API_CALLS = 6
THREAD_POOL_SIZE = 6
MAX_RETRIES = 3
PROMPT_VERSION = 1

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
        self._lock = threading.Lock()
        self._closed = False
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

    def get(self, key):
        with self._lock:
            if self._closed or self._conn is None:
                return None
            try:
                row = self._conn.execute(
                    "SELECT value FROM results WHERE key=?", (key,)).fetchone()
            except sqlite3.ProgrammingError:
                return None
        if row is None:
            self.misses += 1
            return None
        self.hits += 1
        return row[0]

    def put(self, key, value):
        with self._lock:
            if self._closed or self._conn is None:
                return
            try:
                self._conn.execute(
                    "INSERT OR REPLACE INTO results (key, value, created) VALUES (?,?,?)",
                    (key, value, time.time()))
                self._conn.commit()
            except sqlite3.ProgrammingError:
                pass

    def close(self):
        with self._lock:
            self._closed = True
            if self._conn:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None


CACHE = None


# ===========================================================================
# PDF PAGE LOADING
# ===========================================================================

def load_page_rgb(doc, index, render_dpi=300):
    """Return one PDF page as a PIL RGB image at its native scan resolution."""
    page = doc[index]
    images = page.get_images(full=True)
    if len(images) == 1:
        info = doc.extract_image(images[0][0])
        return Image.open(io.BytesIO(info["image"])).convert("RGB")
    pix = page.get_pixmap(dpi=render_dpi)
    return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")


# ===========================================================================
# COLUMN-ONLY SLICER (NO HORIZONTAL CUTS)
# ===========================================================================

def get_content_box(gray, dark=140, frac=0.01):
    """
    Bounding box of the printed area, by ink.

    The Golos version looked for *bright* pixels because those scans had dark
    borders. These PDFs have pale paper margins, so that test matched the whole
    page and the gutter search windows ended up off-centre. Inverted here.
    """
    ink = gray < dark
    rows = np.where(ink.mean(axis=1) > frac)[0]
    cols = np.where(ink.mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def find_gutters(gray, n_cols=NUM_COLUMNS):
    """Locate the vertical white-space gutters between columns."""
    h, w = gray.shape
    mid = gray[int(h * 0.40):int(h * 0.92), :]

    ink_profile = (mid < 140).mean(axis=0)
    smooth_ink = np.convolve(ink_profile, np.ones(15) / 15, mode="same")

    gutters = []
    for i in range(1, n_cols):
        expected_x = int(w * (i / n_cols))
        search_window = int(w / (n_cols * 5))
        lo = max(0, expected_x - search_window)
        hi = min(w - 1, expected_x + search_window)
        gutters.append(int(lo + np.argmin(smooth_ink[lo:hi])))

    return gutters


def encode(img, quality=92):
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    data = buf.getvalue()
    buf.close()
    return data


def slice_page(rgb, n_cols=NUM_COLUMNS):
    """Cut a page into full-height vertical column strips."""
    gray = np.array(rgb.convert("L"))
    r0, r1, c0, c1 = get_content_box(gray)
    content = gray[r0:r1, c0:c1]
    cw = content.shape[1]

    xs = [0] + find_gutters(content, n_cols) + [cw]

    slices = []
    for i in range(n_cols):
        x_left = max(0, xs[i] - GUTTER_MARGIN)
        x_right = min(cw, xs[i + 1] + GUTTER_MARGIN)

        crop = rgb.crop((c0 + x_left, r0, c0 + x_right, r1))
        if UPSCALE != 1.0:
            crop = crop.resize(
                (int(crop.width * UPSCALE), int(crop.height * UPSCALE)),
                Image.LANCZOS)
        slices.append((encode(crop), f"Column {i + 1}"))
        crop.close()

    return slices


def whole_page_image(rgb, max_side=HEADER_MAX_SIDE):
    scale = min(1.0, max_side / max(rgb.width, rgb.height))
    img = rgb if scale == 1.0 else rgb.resize(
        (int(rgb.width * scale), int(rgb.height * scale)), Image.LANCZOS)
    return encode(img, quality=88)


# ===========================================================================
# PROMPTS
# ===========================================================================

ORTHOGRAPHY = """Orthography — this is the most important rule:
- The paper is Ukrainian, printed in Kyiv in 1917, in pre-reform spelling.
  Keep every letter exactly as printed: і, ї, ѣ, ы, э, ъ, ґ, and the older
  forms (Народня, руский, соціялістичний, ріжний, зьвязок, катедра, etc.).
- Some material — advertisements, official notices, quoted documents — is in
  pre-1918 RUSSIAN. Keep ѣ, і, ѳ, ѵ and final ъ there too.
- Do NOT modernise, do NOT correct grammar, do NOT normalise anything.
  Transcribe the spelling on the page, not the spelling you expect."""

COLUMN_PROMPT = f"""Transcribe this single full-height column strip from a 1917
Ukrainian newspaper ("Народня Воля", Kyiv).

{ORTHOGRAPHY}

Layout:
1. Transcribe strictly top to bottom, every visible word.
2. The strip was cut out of a wider page. Slivers of the neighbouring columns
   may appear along the left and right edges — ignore any partial words there,
   transcribe only the column that fills the strip.
3. The very top of the strip may hold fragments of large display type sliced
   vertically (masthead, banner headline, a wide advertisement). Skip anything
   cut off mid-letter; start at the first complete line of body text or the
   first complete heading.
4. Rejoin words hyphenated across line breaks.
5. Mark article titles with ## and subheadings with ###. Keep datelines,
   bylines and signatures on their own lines.
6. If text is damaged or unreadable, use [нрзб].
7. Return ONLY the transcribed text."""

HEADER_PROMPT = f"""This is a full page of a 1917 Ukrainian newspaper
("Народня Воля", Kyiv), shown whole so you can see the layout.

Transcribe ONLY the material that runs across the full width of the page,
above or between the columns: the masthead, the issue line (number, year,
date, both New and Old Style), subscription and address boxes, banner
headlines, standing slogans, and any advertisement or notice that spans the
whole width.

Do NOT transcribe the ordinary column body text — that is handled separately.
If the page has no full-width material at all, return exactly: [NO HEADER]

{ORTHOGRAPHY}

Return ONLY the transcribed text."""


# ===========================================================================
# TRANSCRIPTION
# ===========================================================================

def transcribe_image(image_bytes, prompt, tag):
    key = ResultCache.key(image_bytes, tag)
    cached = CACHE.get(key) if CACHE else None
    if cached is not None:
        return cached

    for attempt in range(MAX_RETRIES):
        try:
            resp = client.models.generate_content(
                model=MODEL_ID,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    max_output_tokens=8192,
                )
            )
            text = (resp.text or "").strip()
            if CACHE:
                CACHE.put(key, text)
            return text
        except Exception as e:
            wait = (attempt + 1) * 3
            print(f"  [retry {attempt + 1}/{MAX_RETRIES}] {tag}: {e} (waiting {wait}s)")
            time.sleep(wait)

    return f"[ERROR: Failed to transcribe {tag}]"


# ===========================================================================
# MAIN PROCESSOR
# ===========================================================================

async def process_pdf(pdf_path, sem, pool, n, total):
    name = os.path.splitext(os.path.basename(pdf_path))[0]
    out_path = os.path.join(OUT_FOLDER, f"{name}_transcribed.md")
    tmp_path = out_path + ".partial"

    if os.path.exists(out_path):
        return

    doc = pymupdf.open(pdf_path)
    print(f"[{n}/{total}] Processing {name} ({len(doc)} pages)...")
    loop = asyncio.get_running_loop()

    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {name}\n\n**Source:** `{pdf_path}` | **Model:** {MODEL_ID} "
                 f"| **Columns:** {NUM_COLUMNS}\n\n---\n\n")

        for idx in range(len(doc)):
            rgb = load_page_rgb(doc, idx)
            fh.write(f"## Page {idx + 1}\n\n")

            if HEADER_PASS:
                page_bytes = whole_page_image(rgb)
                async with sem:
                    header = await loop.run_in_executor(
                        pool, functools.partial(
                            transcribe_image, page_bytes, HEADER_PROMPT,
                            f"{name} p{idx + 1} header"))
                if header and "[NO HEADER]" not in header:
                    fh.write(f"### Page head\n\n{header}\n\n")

            for img_bytes, col_label in slice_page(rgb, NUM_COLUMNS):
                async with sem:
                    col_text = await loop.run_in_executor(
                        pool, functools.partial(
                            transcribe_image, img_bytes, COLUMN_PROMPT,
                            f"{name} p{idx + 1} {col_label}"))
                fh.write(f"### {col_label}\n\n{col_text}\n\n")

            rgb.close()
            fh.write("\n---\n\n")
            fh.flush()
            print(f"  ✓ {name} - Page {idx + 1}/{len(doc)} complete")

    doc.close()
    os.replace(tmp_path, out_path)
    print(f"[{n}/{total}] {name}: complete!\n")


def discover(root):
    found = sorted(glob.glob(os.path.join(root, "*.pdf")),
                   key=lambda p: natural_sort_key(os.path.basename(p)))
    return found


async def main():
    global CACHE
    os.makedirs(OUT_FOLDER, exist_ok=True)
    CACHE = ResultCache(os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite"))

    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)
    pool = ThreadPoolExecutor(max_workers=THREAD_POOL_SIZE)

    try:
        pdfs = discover(ROOT_FOLDER)
        print(f"Found {len(pdfs)} PDF(s) in {ROOT_FOLDER}\n")

        for j, pdf_path in enumerate(pdfs, 1):
            await process_pdf(pdf_path, sem, pool, j, len(pdfs))
            gc.collect()

    except KeyboardInterrupt:
        print("\nInterrupted.")
    finally:
        pool.shutdown(wait=False)
        if CACHE:
            print(f"Cache: {CACHE.hits} hits, {CACHE.misses} misses")
            CACHE.close()


if __name__ == "__main__":
    asyncio.run(main())