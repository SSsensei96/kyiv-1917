"""
Visual QA for the column slicer — run this BEFORE the transcription script.

Opens one PDF, and for every page writes:
  00_page{N}_CUTLINES.jpg   the page with the content box (blue) and the
                            vertical cut lines (red) drawn on it
  page{N}_Column_{i}.jpg    each individual column strip, as it will be sent
                            to the model

Look at the cut lines. If a red line runs through printed text instead of
through the white gutter, change NUM_COLUMNS or nudge GUTTER_MARGIN.
"""

import os
import io
import numpy as np
import pymupdf
from PIL import Image, ImageDraw

# ===========================================================================
# CONFIGURATION
# ===========================================================================

TEST_PDF = r"./data\downloader\downloads\Народна_воля\1917\Народна_воля_1917_N012.pdf"

NUM_COLUMNS = 4        # "Народня Воля" is a 4-column broadsheet
GUTTER_MARGIN = 4      # px of slack added on each side of a cut
UPSCALE = 2.0          # the embedded scans are only 1600x2400
OUTPUT_DIR = "./slice_preview"


# ===========================================================================
# PAGE LOADING (PDF instead of JPG)
# ===========================================================================

def load_page_rgb(doc, index, render_dpi=300):
    """
    Return one PDF page as a PIL RGB image.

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
# SLICER
# ===========================================================================

def get_content_box(gray, dark=140, frac=0.01):
    """
    Bounding box of the *printed* area.

    NOTE: this is inverted compared to the Golos version. That one looked for
    bright pixels because those scans sat on a dark background. These scans
    have pale paper margins all the way to the page edge, so a brightness test
    matches everything and the box degenerates to the whole page — which then
    pushes the gutter search windows off-centre. Looking for ink works here.
    """
    ink = gray < dark
    rows = np.where(ink.mean(axis=1) > frac)[0]
    cols = np.where(ink.mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def find_gutters(gray, n_cols=4):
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


def column_boxes(gray_content, n_cols, margin):
    cw = gray_content.shape[1]
    xs = [0] + find_gutters(gray_content, n_cols) + [cw]
    boxes = []
    for i in range(n_cols):
        boxes.append((max(0, xs[i] - margin), min(cw, xs[i + 1] + margin)))
    return boxes


# ===========================================================================
# MAIN
# ===========================================================================

def preview_pdf(pdf_path, n_cols=4, out_dir=OUTPUT_DIR):
    os.makedirs(out_dir, exist_ok=True)
    doc = pymupdf.open(pdf_path)
    print(f"[i] {os.path.basename(pdf_path)} — {len(doc)} page(s)")

    for idx in range(len(doc)):
        rgb = load_page_rgb(doc, idx)
        gray = np.array(rgb.convert("L"))
        r0, r1, c0, c1 = get_content_box(gray)
        content = gray[r0:r1, c0:c1]

        boxes = column_boxes(content, n_cols, GUTTER_MARGIN)

        preview = rgb.copy()
        draw = ImageDraw.Draw(preview)
        draw.rectangle([c0, r0, c1, r1], outline="blue", width=5)
        for _, x_right in boxes[:-1]:
            x = c0 + x_right - GUTTER_MARGIN
            draw.line([(x, r0), (x, r1)], fill="red", width=5)

        p = os.path.join(out_dir, f"00_page{idx + 1}_CUTLINES.jpg")
        preview.save(p, quality=88)
        preview.close()
        print(f"[✓] page {idx + 1}: {rgb.width}x{rgb.height}, box={(r0, r1, c0, c1)} -> {p}")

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
    print(f"\nCheck '{out_dir}' — every red line should sit in a white gutter.")


if __name__ == "__main__":
    preview_pdf(TEST_PDF, NUM_COLUMNS, OUTPUT_DIR)