import os
import io
import re
import gc
import time
import sqlite3
import hashlib
import asyncio
import threading
import functools
from concurrent.futures import ThreadPoolExecutor
import numpy as np
from PIL import Image
from google import genai
from google.genai import types

# ===========================================================================
# CONFIGURATION
# ===========================================================================

ROOT_FOLDER = r"./data\downloader\golos_social_democrata_1917"
API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-2.5-flash"

# Set to 3 for Golos, 4 for Znamya Truda
NUM_COLUMNS = 3

MAX_CONCURRENT_API_CALLS = 6
THREAD_POOL_SIZE = 6
MAX_RETRIES = 3
PROMPT_VERSION = 4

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
    def key(payload_bytes, col_idx):
        h = hashlib.sha256()
        h.update(str(PROMPT_VERSION).encode())
        h.update(MODEL_ID.encode())
        h.update(str(col_idx).encode())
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
# COLUMN-ONLY SLICER (NO HORIZONTAL CUTS)
# ===========================================================================

def get_content_box(gray, bright=100):
    rows = np.where((gray > bright).mean(axis=1) > 0.02)[0]
    cols = np.where((gray > bright).mean(axis=0) > 0.02)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def find_gutters(gray, n_cols=3):
    """Locate the vertical white-space gutters between columns."""
    h, w = gray.shape
    # Look at middle 60% of page height to avoid headers/footers
    mid = gray[int(h * 0.25):int(h * 0.85), :]

    # Calculate vertical ink density (darker = more ink)
    ink_profile = (mid < 140).mean(axis=0)

    # Smooth the profile
    kernel = np.ones(15) / 15
    smooth_ink = np.convolve(ink_profile, kernel, mode='same')

    gutters = []
    for i in range(1, n_cols):
        expected_x = int(w * (i / n_cols))
        search_window = int(w / (n_cols * 3))
        lo = max(0, expected_x - search_window)
        hi = min(w - 1, expected_x + search_window)

        # Gutter is the minimum ink position in this region
        gutter_x = lo + np.argmin(smooth_ink[lo:hi])
        gutters.append(int(gutter_x))

    return gutters


def slice_columns_only(image_path, n_cols=3):
    """Cuts page into full-height vertical columns."""
    with Image.open(image_path) as raw:
        rgb = raw.convert("RGB")

    gray = np.array(rgb.convert("L"))
    r0, r1, c0, c1 = get_content_box(gray)
    content = gray[r0:r1, c0:c1]
    ch, cw = content.shape

    gutters = find_gutters(content, n_cols)
    xs = [0] + gutters + [cw]

    slices = []
    for i in range(n_cols):
        # Give a small 10px margin on borders
        x_left = max(0, xs[i] - 5)
        x_right = min(cw, xs[i + 1] + 5)

        col_crop = rgb.crop((c0 + x_left, r0, c0 + x_right, r1))

        buf = io.BytesIO()
        col_crop.save(buf, format="JPEG", quality=92, optimize=True)
        slices.append((buf.getvalue(), f"Column {i + 1}"))
        buf.close()
        col_crop.close()

    rgb.close()
    return slices


# ===========================================================================
# TRANSCRIPTION
# ===========================================================================

PROMPT = """Transcribe this full newspaper column from a 1917 Russian newspaper.

Rules:
1. Transcribe top-to-bottom, every visible word exactly as printed.
2. Preserve pre-1918 Russian orthography (ѣ, і, ѳ, ѵ, ъ). Do NOT modernize.
3. Rejoin words hyphenated across line breaks.
4. Mark article titles with ## or ###.
5. If text is damaged/unreadable, use [нрзб].
6. Return ONLY the transcribed text."""


def transcribe_column(image_bytes, col_name):
    key = ResultCache.key(image_bytes, col_name)
    cached = CACHE.get(key) if CACHE else None
    if cached is not None:
        return cached

    for attempt in range(MAX_RETRIES):
        try:
            resp = client.models.generate_content(
                model=MODEL_ID,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                    PROMPT,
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
            print(f"  [retry {attempt + 1}/{MAX_RETRIES}] {col_name}: {e} (waiting {wait}s)")
            time.sleep(wait)

    return f"[ERROR: Failed to transcribe {col_name}]"


# ===========================================================================
# MAIN PROCESSOR
# ===========================================================================

async def process_issue(folder, sem, pool, n, total):
    name = os.path.basename(folder)
    parent = os.path.dirname(folder)
    out_path = os.path.join(parent, f"Issue_{name}_transcribed.md")
    tmp_path = out_path + ".partial"

    exts = {".jpg", ".jpeg", ".png", ".tif", ".tiff"}
    images = sorted([f for f in os.listdir(folder)
                     if os.path.splitext(f)[1].lower() in exts], key=natural_sort_key)

    if not images or os.path.exists(out_path):
        return

    print(f"[{n}/{total}] Processing {name} ({len(images)} pages)...")
    loop = asyncio.get_running_loop()

    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {name}\n\n**Source:** `{folder}` | **Model:** {MODEL_ID}\n\n---\n\n")

        for idx, fname in enumerate(images, 1):
            fpath = os.path.join(folder, fname)
            slices = slice_columns_only(fpath, NUM_COLUMNS)

            fh.write(f"## Page {idx} — `{fname}`\n\n")

            for img_bytes, col_label in slices:
                async with sem:
                    col_text = await loop.run_in_executor(
                        pool, functools.partial(transcribe_column, img_bytes, f"{fname} - {col_label}"))
                fh.write(f"### {col_label}\n\n{col_text}\n\n")

            fh.write("\n---\n\n")
            fh.flush()
            print(f"  ✓ {name} - Page {idx}/{len(images)} complete")

    os.replace(tmp_path, out_path)
    print(f"[{n}/{total}] {name}: complete!\n")


def discover(root):
    exts = (".jpg", ".jpeg", ".png", ".tif", ".tiff")
    found = []
    for e in os.scandir(root):
        if e.is_dir():
            if any(f.lower().endswith(exts) for f in os.listdir(e.path)):
                found.append(e.path)
    if not found and any(f.lower().endswith(exts) for f in os.listdir(root)):
        found = [root]
    found.sort(key=lambda p: natural_sort_key(os.path.basename(p)))
    return found


async def main():
    global CACHE
    cache_path = os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite")
    CACHE = ResultCache(cache_path)

    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)
    pool = ThreadPoolExecutor(max_workers=THREAD_POOL_SIZE)

    try:
        issues = discover(ROOT_FOLDER)
        print(f"Found {len(issues)} issue(s) to process in {ROOT_FOLDER}\n")

        for j, folder in enumerate(issues, 1):
            await process_issue(folder, sem, pool, j, len(issues))
            gc.collect()

    except KeyboardInterrupt:
        print("\nInterrupted.")
    finally:
        pool.shutdown(wait=False)
        if CACHE:
            CACHE.close()


if __name__ == "__main__":
    asyncio.run(main())