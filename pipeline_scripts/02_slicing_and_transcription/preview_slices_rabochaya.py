"""
Visual QA for the "Робітнича Газета" column slicer — run this BEFORE the
transcription script.

Opens one PDF, and for every page writes:
  00_page{N}_CUTLINES.jpg   the page with the content box (blue), the detected
                            column rules (red = printed rule found,
                            orange = fell back to a whitespace gap) and the
                            actual crop edges (green)
  page{N}_Column_{i}.jpg    each column strip exactly as it will be sent

The detection here is a copy of the one in
transcribe_robitnycha_gazeta_1917.py — same constants, same functions — so the
preview shows what the transcription run will really do. If you change a
constant, change it in both.

What to look for:
  * every boundary should be RED. An orange line means no printed rule was
    found there and the cut is a guess — check that page by eye.
  * the green edges should sit just inside the rule, with no text clipped.
"""

import os
import io
import numpy as np
import pymupdf
from PIL import Image, ImageDraw

# ===========================================================================
# CONFIGURATION  (keep in sync with transcribe_robitnycha_gazeta_1917.py)
# ===========================================================================

TEST_PDF = r"./data\downloader\downloads\Робітнича_газета_центральнии_орган_Украінськоі_соціал_демокр\1917\Робітнича_газета_центральнии_орган_Украінськоі_соціал_демокр_1917_N013.pdf"

NUM_COLUMNS = 4
RULE_INSET = 6          # px trimmed off each side of a detected rule
RULE_MIN_INK = 0.75     # ink fraction that counts as a printed vertical rule
UPSCALE = 2.0           # scans are 1676x2400; a raw strip is only ~400 px wide
OUTPUT_DIR = "./slice_preview"

SAVE_COLUMNS = True     # set False for a quick cut-line-only pass


# ===========================================================================
# PAGE LOADING
# ===========================================================================

def load_page_rgb(doc, index, render_dpi=300):
    """
    One PDF page as a PIL RGB image.

    These scans are a single full-page JPEG per page, so the embedded image is
    pulled out at its native resolution — rendering the page instead would just
    resample the same pixels. Falls back to a raster render for any page that
    is not one big image.
    """
    page = doc[index]
    images = page.get_images(full=True)
    if len(images) == 1:
        info = doc.extract_image(images[0][0])
        return Image.open(io.BytesIO(info["image"])).convert("RGB")

    pix = page.get_pixmap(dpi=render_dpi)
    return Image.open(io.BytesIO(pix.tobytes("png"))).convert("RGB")


# ===========================================================================
# SLICER — RULE-AWARE
# ===========================================================================

def get_content_box(gray, dark=140, frac=0.01):
    """
    Bounding box of the printed area, found by ink.

    Inverted compared to the Golos version: that one looked for bright pixels
    because those scans sat on a dark background. These have pale paper margins
    to the page edge, so a brightness test matches everything and the box
    degenerates to the whole page.
    """
    ink = gray < dark
    rows = np.where(ink.mean(axis=1) > frac)[0]
    cols = np.where(ink.mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def rule_profile(content, slabs=8):
    """
    Per-column ink fraction, taken as the MAXIMUM over horizontal slabs.

    "Робітнича Газета" prints a thin vertical rule between columns, so a
    boundary is a spike of ink rather than a gap. A single profile over the
    whole page height misses rules broken by a wide headline or an ad block —
    the interruption dilutes the average below the threshold. Taking the max
    over slabs means a rule only has to be solid somewhere down the page.
    """
    h, w = content.shape
    band = content[int(h * 0.10):int(h * 0.97), :]
    sh = max(1, band.shape[0] // slabs)
    profs = [(band[j * sh:(j + 1) * sh, :] < 150).mean(axis=0) for j in range(slabs)]
    return np.max(np.stack(profs), axis=0)


def find_gutters(content, n_cols=NUM_COLUMNS):
    """
    Return (x, kind, confidence) per interior boundary. kind is 'rule' when a
    printed vertical rule was found, 'gap' when it fell back to a whitespace
    minimum.
    """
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
            out.append((int(x), "rule", float(peaks[x])))
        else:
            x2 = lo + int(np.argmin(smooth_ink[lo:hi]))
            out.append((int(x2), "gap", float(smooth_ink[x2])))
    return out


def column_boxes(content, gutters, n_cols=NUM_COLUMNS):
    """Crop edges in content-box coordinates — identical to the transcriber."""
    cw = content.shape[1]
    xs = [0] + [x for x, _, _ in gutters] + [cw]

    boxes = []
    for i in range(n_cols):
        x_left = max(0, xs[i] + (RULE_INSET if i > 0 else -2))
        x_right = min(cw, xs[i + 1] - (RULE_INSET if i < n_cols - 1 else -2))
        boxes.append((x_left, x_right))
    return boxes


# ===========================================================================
# MAIN
# ===========================================================================

def preview_pdf(pdf_path, n_cols=NUM_COLUMNS, out_dir=OUTPUT_DIR):
    os.makedirs(out_dir, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    print(f"[i] {os.path.basename(pdf_path)} — {len(doc)} page(s)")

    problems = []

    for idx in range(len(doc)):
        rgb = load_page_rgb(doc, idx)
        gray = np.array(rgb.convert("L"))
        r0, r1, c0, c1 = get_content_box(gray)
        content = gray[r0:r1, c0:c1]

        gutters = find_gutters(content, n_cols)
        boxes = column_boxes(content, gutters, n_cols)

        preview = rgb.copy()
        draw = ImageDraw.Draw(preview)
        draw.rectangle([c0, r0, c1, r1], outline="blue", width=5)

        for x, kind, conf in gutters:
            colour = "red" if kind == "rule" else "orange"
            draw.line([(c0 + x, r0), (c0 + x, r1)], fill=colour, width=5)

        for x_left, x_right in boxes:
            for x in (x_left, x_right):
                draw.line([(c0 + x, r0), (c0 + x, r1)], fill="green", width=2)

        p = os.path.join(out_dir, f"00_page{idx + 1}_CUTLINES.jpg")
        preview.save(p, quality=88)
        preview.close()

        summary = ", ".join(f"x={x} {kind} {conf:.2f}" for x, kind, conf in gutters)
        print(f"[✓] page {idx + 1}: {rgb.width}x{rgb.height}, "
              f"box={(r0, r1, c0, c1)}")
        print(f"    boundaries: {summary}")

        if any(kind == "gap" for _, kind, _ in gutters):
            problems.append(idx + 1)
            print(f"    [!] no printed rule at one or more boundaries — "
                  f"check this page by eye")

        if SAVE_COLUMNS:
            for i, (x_left, x_right) in enumerate(boxes, 1):
                crop = rgb.crop((c0 + x_left, r0, c0 + x_right, r1))
                if UPSCALE != 1.0:
                    crop = crop.resize(
                        (int(crop.width * UPSCALE), int(crop.height * UPSCALE)),
                        Image.LANCZOS)
                cp = os.path.join(out_dir, f"page{idx + 1}_Column_{i}.jpg")
                crop.save(cp, quality=92)
                print(f"    -> Column {i} ({crop.width}x{crop.height} px)")
                crop.close()

        rgb.close()

    doc.close()

    print(f"\nCheck '{out_dir}'.")
    print("Red = printed rule found. Orange = guessed from whitespace. "
          "Green = actual crop edges.")
    if problems:
        print(f"Pages needing a look: {problems}")
    else:
        print("All boundaries landed on printed rules.")


if __name__ == "__main__":
    preview_pdf(TEST_PDF, NUM_COLUMNS, OUTPUT_DIR)