"""
Surgically re-transcribes and patches ONLY truncated sections in existing .md files
without re-running entire newspapers.
"""

import os
import io
import re
import glob
import sqlite3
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
CACHE_PATH = os.path.join(ROOT_FOLDER, ".ocr_cache.sqlite")

API_KEY = os.environ.get("GEMINI_API_KEY", "")
MODEL_ID = "gemini-3.7-flash"

NUM_COLUMNS = 4
RULE_INSET = 6
RULE_MIN_INK = 0.75
UPSCALE = 2.0

client = genai.Client(api_key=API_KEY)


# ===========================================================================
# SLICING HELPERS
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
            out.append(int(x))
        else:
            out.append(int(lo + np.argmin(smooth_ink[lo:hi])))
    return out


def get_column_bytes(rgb, col_idx, n_cols=NUM_COLUMNS):
    gray = np.array(rgb.convert("L"))
    r0, r1, c0, c1 = get_content_box(gray)
    content = gray[r0:r1, c0:c1]
    cw = content.shape[1]
    gutters = find_gutters(content, n_cols)
    xs = [0] + gutters + [cw]

    x_left = max(0, xs[col_idx] + (RULE_INSET if col_idx > 0 else -2))
    x_right = min(cw, xs[col_idx + 1] - (RULE_INSET if col_idx < n_cols - 1 else -2))

    crop = rgb.crop((c0 + x_left, r0, c0 + x_right, r1))
    if UPSCALE != 1.0:
        crop = crop.resize((int(crop.width * UPSCALE), int(crop.height * UPSCALE)), Image.LANCZOS)

    buf = io.BytesIO()
    crop.save(buf, format="JPEG", quality=88, optimize=True)
    return buf.getvalue()


def sanitize_repetition(text: str) -> str:
    text = re.sub(r'([.\-_—=~*])(?:\s*\1){3,}', r'\1\1\1', text)
    lines = text.splitlines()
    cleaned_lines = []
    prev_line = None
    repeat_count = 0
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
# PATCH WORKER
# ===========================================================================

PATCH_PROMPT = """Transcribe this single full-height column strip from the 1917 Kyiv newspaper "Робітнича Газета".

Orthography:
- Keep authentic 1917 Ukrainian spelling exactly as printed (кляса, соціялістичний, ріжний, инший, сьвято, ґ, etc.).
- If Russian text appears in ads/notices, keep ѣ, і, ѳ, ѵ and final ъ.

CRITICAL RULES:
1. Transcribe strictly top to bottom.
2. In accounting lists, format as a clean Markdown list or table. NEVER output strings of leader dots ('....').
3. For dividers between articles, output a single '---'. NEVER output endless repeated symbols.
4. Stop immediately when reaching the end of the text.
5. If text is damaged, use [нрзб].
6. Return ONLY the transcribed text."""


def retranscribe_strip(img_bytes, tag):
    for attempt in range(3):
        try:
            resp = client.models.generate_content(
                model=MODEL_ID,
                contents=[
                    types.Part.from_bytes(data=img_bytes, mime_type="image/jpeg"),
                    PATCH_PROMPT,
                ],
                config=types.GenerateContentConfig(
                    temperature=0.2,  # NON-ZERO TEMPERATURE KILLS THE LOOP
                    max_output_tokens=8192,
                    thinking_config=types.ThinkingConfig(thinking_budget=0),
                )
            )
            raw = (resp.text or "").strip()
            return sanitize_repetition(raw)
        except Exception as e:
            print(f"  Retry {attempt + 1}: {e}")
    return None


def patch_content(content, doc):
    """Safely replaces ONLY the truncated columns without touching anything else."""
    pages = re.split(r"(^## Page \d+)", content, flags=re.MULTILINE)
    new_parts = [pages[0]]

    for i in range(1, len(pages), 2):
        page_header = pages[i]
        page_body = pages[i + 1] if i + 1 < len(pages) else ""

        page_match = re.search(r"## Page (\d+)", page_header)
        if not page_match or "[TRUNCATED" not in page_body:
            new_parts.append(page_header + page_body)
            continue

        page_num = int(page_match.group(1))

        # Split into sections: ### Column X or ### Page head
        sections = re.split(r"(^### (?:Column \d+|Page head))", page_body, flags=re.MULTILINE)
        new_sections = [sections[0]]

        for j in range(1, len(sections), 2):
            sec_header = sections[j]
            sec_body = sections[j + 1] if j + 1 < len(sections) else ""

            if "[TRUNCATED" in sec_body and "Column" in sec_header:
                col_match = re.search(r"Column (\d+)", sec_header)
                if col_match:
                    col_idx = int(col_match.group(1)) - 1
                    col_name = f"Column {col_idx + 1}"
                    print(f"  -> Fixing Page {page_num} {col_name}...")

                    rgb = load_page_rgb(doc, page_num - 1)
                    strip_bytes = get_column_bytes(rgb, col_idx, NUM_COLUMNS)
                    rgb.close()

                    fixed_text = retranscribe_strip(strip_bytes, f"Page {page_num} {col_name}")
                    if fixed_text:
                        print(f"     ✓ Page {page_num} {col_name} repaired!")
                        sec_body = f"\n\n{fixed_text}\n\n"
                    else:
                        print(f"     ✗ Failed to retranscribe {col_name}.")

            new_sections.append(sec_header + sec_body)

        new_parts.append(page_header + "".join(new_sections))

    return "".join(new_parts)


def patch_file(md_path):
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    if "[TRUNCATED" not in content:
        return

    print(f"\nRepairing: {os.path.basename(md_path)}")

    src_match = re.search(r"\*\*Source:\*\* `(.*?)`", content)
    if not src_match:
        print("  Could not find Source PDF in header.")
        return
    pdf_path = src_match.group(1)

    if not os.path.exists(pdf_path):
        print(f"  PDF not found at {pdf_path}")
        return

    doc = pymupdf.open(pdf_path)
    patched_content = patch_content(content, doc)
    doc.close()

    with open(md_path, "w", encoding="utf-8") as f:
        f.write(patched_content)
    print(f"✓ Patched and saved {os.path.basename(md_path)}")


def main():
    md_files = glob.glob(os.path.join(OUT_FOLDER, "*_transcribed.md"))
    truncated_files = []

    for f in md_files:
        with open(f, "r", encoding="utf-8", errors="ignore") as fh:
            if "[TRUNCATED" in fh.read():
                truncated_files.append(f)

    print(f"Found {len(truncated_files)} file(s) with truncated columns out of {len(md_files)} files.\n")
    for f in truncated_files:
        patch_file(f)


if __name__ == "__main__":
    main()