"""
Transcribe "Робітнича Газета" (Kyiv, 1917 — organ of the USDRP) from scanned PDFs.
Optimized rule-aware slicer + parallel async Gemini 2.5 Flash transcription.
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

import numpy as np
import pymupdf
from PIL import Image
from google import genai
from google.genai import types

# ===========================================================================
# CONFIGURATION
# ===========================================================================

ROOT_FOLDER = r"./data\downloader\downloads\Робітнича_газета_центральнии_орган_Украінськоі_соціал_демокр\1917"
OUT_FOLDER = os.path.join(ROOT_FOLDER, "transcribed")

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-2.5-flash"

NUM_COLUMNS = 4
RULE_INSET = 6          # px trimmed off each side of a detected rule
RULE_MIN_INK = 0.75     # ink fraction that counts as a printed vertical rule
UPSCALE = 2.0           # scans are ~1676x2400; upscales strip width to ~800px

MAX_CONCURRENT_API_CALLS = 10
MAX_RETRIES = 3
MAX_OUTPUT_TOKENS = 8192
PROMPT_VERSION = 4      # Incremented to bypass truncated cache entries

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
            "  key TEXT PRIMARY KEY, value TEXT, created REAL)"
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
            row = self._conn.execute("SELECT value FROM results WHERE key=?", (key,)).fetchone()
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
                    (key, value, time.time()),
                )
                self._conn.commit()
            except sqlite3.ProgrammingError:
                pass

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
    """Collapses runaway loops of repeating punctuation (dots/dashes) or duplicate lines."""
    if not text:
        return ""

    # Collapse runs of 4+ symbols/spaces down to max 3 symbols
    text = re.sub(r'([.\-_—=~*])(?:\s*\1){3,}', r'\1\1\1', text)

    lines = text.splitlines()
    cleaned_lines = []
    repeat_count = 0
    prev_line = None

    for line in lines:
        stripped = line.strip()
        if stripped and stripped == prev_line:
            repeat_count += 1
            if repeat_count < 2:
                cleaned_lines.append(line)
        else:
            repeat_count = 0
            prev_line = stripped
            cleaned_lines.append(line)

    return "\n".join(cleaned_lines)


# ===========================================================================
# PDF PAGE LOADING & RULE-AWARE SLICING
# ===========================================================================

def load_page_rgb(doc, index, render_dpi=300):
    page = doc[index]
    images = page.get_images(full=True)
    if len(images) == 1:
        info = doc.extract_image(images[0][0])
        return Image.open(io.BytesIO(info["image"])).convert("RGB")
    pix = page.get_pixmap(dpi=render_dpi)
    return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")


def get_content_box(gray, dark=140, frac=0.01):
    ink = gray < dark
    rows = np.where(ink.mean(axis=1) > frac)[0]
    cols = np.where(ink.mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def rule_profile(content, slabs=8):
    h, w = content.shape
    band = content[int(h * 0.10):int(h * 0.97), :]
    sh = max(1, band.shape[0] // slabs)
    profs = [(band[j * sh:(j + 1) * sh, :] < 150).mean(axis=0) for j in range(slabs)]
    return np.max(np.stack(profs), axis=0)


def find_gutters(content, n_cols=NUM_COLUMNS):
    w = content.shape[1]
    peaks = rule_profile(content)
    h = content.shape[0]
    mid = content[int(h * 0.40):int(h * 0.92), :]
    smooth_ink = np.convolve((mid < 140).mean(axis=0), np.ones(15) / 15, mode="same")

    out = []
    for k in range(1, n_cols):
        expected_x = int(w * k / n_cols)
        window = int(w / (n_cols * 4))
        lo = max(0, expected_x - window)
        hi = min(w - 1, expected_x + window)

        x = lo + int(np.argmax(peaks[lo:hi]))
        if peaks[x] >= RULE_MIN_INK:
            out.append((int(x), "rule"))
        else:
            x = lo + int(np.argmin(smooth_ink[lo:hi]))
            out.append((int(x), "gap"))
    return out


def encode(img, quality=88):
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def slice_page(rgb, n_cols=NUM_COLUMNS):
    gray = np.array(rgb.convert("L"))
    r0, r1, c0, c1 = get_content_box(gray)
    content = gray[r0:r1, c0:c1]
    cw = content.shape[1]

    gutters = find_gutters(content, n_cols)
    kinds = [k for _, k in gutters]
    xs = [0] + [x for x, _ in gutters] + [cw]

    slices = []
    for i in range(n_cols):
        x_left = max(0, xs[i] + (RULE_INSET if i > 0 else -2))
        x_right = min(cw, xs[i + 1] - (RULE_INSET if i < n_cols - 1 else -2))

        crop = rgb.crop((c0 + x_left, r0, c0 + x_right, r1))
        if UPSCALE != 1.0:
            crop = crop.resize(
                (int(crop.width * UPSCALE), int(crop.height * UPSCALE)), Image.LANCZOS)
        slices.append((encode(crop), f"Column {i + 1}"))
    return slices, kinds


def page_one_header_image(rgb, header_ratio=0.28):
    """Crop strictly the top masthead and issue line (top ~28% of Page 1)."""
    w, h = rgb.size
    crop = rgb.crop((0, 0, w, int(h * header_ratio)))
    return encode(crop, quality=88)


# ===========================================================================
# PROMPTS
# ===========================================================================

ORTHOGRAPHY = """Orthography — the most important rule:
- The paper is Ukrainian, printed in Kyiv in 1917. Keep the spelling exactly as
  printed: кляса, соціялістичний, соціяльний, ріжний, инший, катедра, Народнього,
  сьвято, партийний, оріентація, краін, ґ.
- Keep doubled dating as printed ("7 квітня (апреля) 1917 р.") and Old/New Style dates.
- Advertising, official notices, or quotes in pre-1918 RUSSIAN: keep ѣ, і, ѳ, ѵ and final ъ.
- Do NOT modernise, correct, or normalise anything."""

COLUMN_PROMPT = f"""Transcribe this single full-height column strip from the 1917 Kyiv newspaper "Робітнича Газета" (USDRP).

{ORTHOGRAPHY}

Layout & Rules:
1. Transcribe strictly top to bottom, every visible word.
2. Ignore slivers of text or rule fragments along the outer borders.
3. Skip text sliced vertically mid-letter (mastheads, multi-column banner headlines, or multi-column ad boxes). These are transcribed in the page pass.
4. Rejoin words hyphenated across line breaks.
5. Mark article titles with ## and subheadings with ###. Keep datelines and signatures on their own lines.
6. Numbered party resolutions and programme points are common — keep their numbering exactly ("1)", "2)", "§", "а)", "б)").
7. DIVIDERS, TABLES & REPETITIONS:
   - For horizontal dividing lines between articles, output a single '---' on its own line.
   - In accounting and donation lists (e.g. 'Рахунки', lists with prices/rubles/kopecks), format them cleanly as a list or table. NEVER output leader dots ('....').
   - NEVER output long chains of repeating dots, dashes, or underscores.
8. If text is damaged or unreadable, use [нрзб]. Skip handwritten library stamps/marginalia.
9. Return ONLY the transcribed text."""

HEADER_PROMPT = f"""This is the top header section of Page 1 of the 1917 Kyiv newspaper "Робітнича Газета".

Transcribe ONLY:
- Top masthead, party slogans, price/subscription box, issue line (number, weekday, date).
- The printed page number if visible.

Do NOT output endless repeating dots, dashes, or decorative borders.

{ORTHOGRAPHY}

Return ONLY the transcribed text."""


# ===========================================================================
# ASYNC TRANSCRIPTION WORKER
# ===========================================================================

# ===========================================================================
# ASYNC TRANSCRIPTION WORKER
# ===========================================================================

async def transcribe_image(image_bytes, prompt, tag, sem, max_tokens=MAX_OUTPUT_TOKENS):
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
                        temperature=0.0,
                        max_output_tokens=max_tokens,
                        thinking_config=types.ThinkingConfig(thinking_budget=0),
                        # (Removed presence_penalty & frequency_penalty - unsupported in 2.5)
                    )
                )
                raw_text = (resp.text or "").strip()
                text = sanitize_repetition(raw_text)

                try:
                    if str(resp.candidates[0].finish_reason).endswith("MAX_TOKENS"):
                        print(f"  [!] {tag}: hit max_output_tokens")
                        text += "\n\n[TRUNCATED]"
                except Exception:
                    pass

                await CACHE.put(key, text)
                return text
            except Exception as e:
                # Robust error display that won't print blank
                err_detail = getattr(e, "message", None) or str(e) or repr(e)
                wait = (attempt + 1) * 3
                print(f"  [retry {attempt + 1}/{MAX_RETRIES}] {tag}: {type(e).__name__} ({err_detail}) - waiting {wait}s")
                await asyncio.sleep(wait)

    return f"[ERROR: Failed to transcribe {tag}]"


# ===========================================================================
# MAIN PROCESSOR
# ===========================================================================

async def process_pdf(pdf_path, sem, n, total):
    name = os.path.splitext(os.path.basename(pdf_path))[0]
    out_path = os.path.join(OUT_FOLDER, f"{name}_transcribed.md")
    tmp_path = out_path + ".partial"

    if os.path.exists(out_path):
        return

    doc = pymupdf.open(pdf_path)
    print(f"[{n}/{total}] Processing {name} ({len(doc)} pages)...")

    with open(tmp_path, "w", encoding="utf-8") as fh:
        fh.write(f"# {name}\n\n**Source:** `{pdf_path}` | **Model:** {MODEL_ID} | **Columns:** {NUM_COLUMNS}\n\n---\n\n")

        for idx in range(len(doc)):
            page_num = idx + 1
            rgb = load_page_rgb(doc, idx)
            fh.write(f"## Page {page_num}\n\n")

            tasks = []

            # Header pass strictly on Page 1 to avoid runaway full-page transcriptions
            has_header = (page_num == 1)
            if has_header:
                header_bytes = page_one_header_image(rgb)
                tasks.append(
                    asyncio.create_task(
                        transcribe_image(
                            header_bytes,
                            HEADER_PROMPT,
                            f"{name} p{page_num} header",
                            sem,
                            max_tokens=1500,
                        )
                    )
                )

            slices, kinds = slice_page(rgb, NUM_COLUMNS)
            if "gap" in kinds:
                gaps = [i + 1 for i, k in enumerate(kinds) if k == 'gap']
                print(f"  [!] p{page_num}: no printed rule found at boundary {gaps} (using whitespace)")

            for img_bytes, col_label in slices:
                tasks.append(
                    asyncio.create_task(
                        transcribe_image(
                            img_bytes,
                            COLUMN_PROMPT,
                            f"{name} p{page_num} {col_label}",
                            sem,
                            max_tokens=8192,
                        )
                    )
                )

            # Parallel execution of all slices for this page
            results = await asyncio.gather(*tasks)

            res_idx = 0
            if has_header:
                header_text = results[0]
                res_idx = 1
                if header_text and "[NO HEADER]" not in header_text:
                    fh.write(f"### Page head\n\n{header_text}\n\n")

            for i, (_, col_label) in enumerate(slices):
                col_text = results[res_idx + i]
                fh.write(f"### {col_label}\n\n{col_text}\n\n")

            rgb.close()
            fh.write("\n---\n\n")
            fh.flush()
            print(f"  ✓ {name} - Page {page_num}/{len(doc)} complete")

    doc.close()
    os.replace(tmp_path, out_path)
    print(f"[{n}/{total}] {name}: complete!\n")


async def main():
    global CACHE
    os.makedirs(OUT_FOLDER, exist_ok=True)
    CACHE = ResultCache(os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite"))
    sem = asyncio.Semaphore(MAX_CONCURRENT_API_CALLS)

    try:
        pdfs = sorted(
            glob.glob(os.path.join(ROOT_FOLDER, "*.pdf")),
            key=lambda p: natural_sort_key(os.path.basename(p)),
        )
        print(f"Found {len(pdfs)} PDF(s) in {ROOT_FOLDER}\n")

        for j, pdf_path in enumerate(pdfs, 1):
            await process_pdf(pdf_path, sem, j, len(pdfs))
            gc.collect()

    except KeyboardInterrupt:
        print("\nInterrupted.")
    finally:
        if CACHE:
            print(f"Cache: {CACHE.hits} hits, {CACHE.misses} misses")
            CACHE.close()


if __name__ == "__main__":
    asyncio.run(main())