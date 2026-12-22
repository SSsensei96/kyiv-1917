"""
Visual QA for "Крымъ" (Simferopol, 1918) PDF slicer — run BEFORE transcription batch.

Fully offline: no API calls, no key needed. Writes:
  00_page_CUTLINES.jpg   the page with boundaries & seams drawn:
                           blue    content bounding box
                           red     column boundary found on a printed rule
                           orange  boundary placed by grid fitting
                           magenta merged columns (dropped boundary)
                           lime    outer text edges
                           cyan    header seam
  NNN_Block_part.jpg     every slice exactly as sent to the model
"""

import os
import io
import numpy as np
from PIL import Image, ImageDraw

# ===========================================================================
# PDF RENDERING HELPER (pypdfium2 or PyMuPDF)
# ===========================================================================

def load_pdf_page(pdf_path: str, page_num: int, dpi: int = 300) -> Image.Image:
    """Loads a 1-based page from a PDF and returns a PIL RGB Image."""
    # Method 1: pypdfium2
    try:
        import pypdfium2 as pdfium
        pdf = pdfium.PdfDocument(pdf_path)
        if page_num < 1 or page_num > len(pdf):
            raise ValueError(f"Page {page_num} out of range (total pages: {len(pdf)})")
        page = pdf[page_num - 1]
        pil_img = page.render(scale=dpi / 72.0).to_pil().convert("RGB")
        pdf.close()
        return pil_img
    except ImportError:
        pass

    # Method 2: PyMuPDF (fitz)
    try:
        import fitz
        doc = fitz.open(pdf_path)
        if page_num < 1 or page_num > len(doc):
            raise ValueError(f"Page {page_num} out of range (total pages: {len(doc)})")
        page = doc[page_num - 1]
        pix = page.get_pixmap(dpi=dpi)
        pil_img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        doc.close()
        return pil_img
    except ImportError:
        pass

    raise ImportError(
        "No PDF library found. Please install pypdfium2:\n"
        "    pip install pypdfium2\n"
        "or PyMuPDF:\n"
        "    pip install pymupdf"
    )


# ===========================================================================
# CONFIGURATION
# ===========================================================================

TEST_PDF = r"./data\downloader\downloads\Крым_Общественно_политическая_и_литературная_газета\1918\Крым_Общественно_политическая_и_литературная_газета_1918_N026.pdf"
PAGE_NUM = 1                 # 1-based index (e.g. 1 for front page, 2 for back page)
OUTPUT_DIR = "./slice_preview"
PDF_RENDER_DPI = 300

NUM_COLUMNS = 6

DESKEW_MODE = "rules"        # "rules" | "text" | "off"
DESKEW_RANGE_DEG = 2.0
DESKEW_FINE_STEP = 0.05
DESKEW_MIN_GAIN = 0.10

RULE_MIN_INK = 0.82
GUTTER_SEARCH_PX = 130       # Pitch is ~300-360px on a 6-col page
GRID_TOLERANCE = 0.25
RULE_INSET = 4               # px trimmed off each side of a boundary

HEADER_MODE = "page1"        # "page1" | "always" | "off"
FALLBACK_HEADER_FRAC_FIRST = 0.21
FALLBACK_HEADER_FRAC_OTHER = 0.048

API_MAX_LONG_EDGE_PX = 3072
UPSCALE_FACTOR = 1.5
BAND_MAX_LONG_EDGE_PX = 1600

SPLIT_THRESHOLD_CHARS = 3600
SLICE_OVERLAP_PX = 160
MIN_SLICE_HEIGHT_PX = 300
BLANK_ROW_SEARCH_WINDOW_PX = 200
BLANK_ROW_FRACTION = 0.93

SAVE_SLICES = True


# ===========================================================================
# GEOMETRY FUNCTIONS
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

    if base < 0.5 * (NUM_COLUMNS - 1) and score(fine) < 0.5 * (NUM_COLUMNS - 1):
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
    return int(lines * max(1, strip_gray.shape[1] / 12))


def find_column_bottom(col_gray, ink_threshold, min_ink_frac=0.03):
    h = col_gray.shape[0]
    p = (col_gray < ink_threshold).mean(axis=1)
    inked_rows = np.where(p > min_ink_frac)[0]
    if len(inked_rows) == 0:
        return h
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
        pil_img = pil_img.resize((int(pil_img.width * s), int(pil_img.height * s)), Image.LANCZOS)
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

    edges, marks, pitch, interior = detect_column_boundaries(content, NUM_COLUMNS)

    top_frac = FALLBACK_HEADER_FRAC_FIRST if is_first_page else FALLBACK_HEADER_FRAC_OTHER
    head_h = max(0, int(ch * top_frac))

    want_header = (HEADER_MODE == "always" or (HEADER_MODE == "page1" and is_first_page))
    if not want_header:
        head_h = 0

    body = content[head_h:ch, :]
    out = []

    if want_header and head_h > 40:
        crop = rgb.crop((c0, r0, c0 + cw, r0 + head_h))
        out.append((encode_band(crop), "Header", 1, 0))
        crop.close()

    n_strips = len(edges) - 1
    estimates = []
    for idx in range(n_strips):
        cx0 = edges[idx] + (RULE_INSET if idx > 0 else 0)
        cx1 = edges[idx + 1] - (RULE_INSET if idx < n_strips - 1 else 0)
        col_gray_full = body[:, cx0:cx1]

        col_actual_h = find_column_bottom(col_gray_full, ink)
        col_gray = col_gray_full[:col_actual_h, :]

        est = estimate_chars(col_gray, ink)
        n_parts = 2 if est >= SPLIT_THRESHOLD_CHARS else 1
        estimates.append((idx + 1, est, n_parts))

        cuts = compute_row_cuts(col_gray, ink, n_parts)
        for i in range(len(cuts) - 1):
            top = max(0, cuts[i] - (SLICE_OVERLAP_PX if i else 0))
            part_est = estimate_chars(col_gray[top:cuts[i + 1], :], ink)
            crop = rgb.crop((c0 + cx0, r0 + head_h + top,
                             c0 + cx1, r0 + head_h + cuts[i + 1]))
            out.append((encode_strip(crop), f"Column {idx + 1}", i + 1, part_est))
            crop.close()

    info = dict(angle=angle, bbox=(r0, r1, c0, c1), edges=edges, marks=marks,
                interior=interior, pitch=pitch, head_h=head_h,
                estimates=estimates, content_shape=(ch, cw),
                n_strips=n_strips, rgb=rgb)
    return out, info


def preview(pdf_path=TEST_PDF, page_num=PAGE_NUM, out_dir=OUTPUT_DIR):
    os.makedirs(out_dir, exist_ok=True)

    print(f"Loading page {page_num} from PDF: {os.path.basename(pdf_path)} ...")
    pil_img = load_pdf_page(pdf_path, page_num, dpi=PDF_RENDER_DPI)
    is_first_page = (page_num == 1)

    slices, info = slice_page(pil_img, is_first_page)
    rgb = info["rgb"]
    r0, r1, c0, c1 = info["bbox"]
    ch, cw = info["content_shape"]

    print(f"  Deskew angle:  {info['angle']:+.2f}°")
    print(f"  Content box:   rows {r0}:{r1}, cols {c0}:{c1} ({cw}x{ch} px)")
    print(f"  Column pitch:  {info['pitch']:.1f} px (across {NUM_COLUMNS} columns)")
    print(f"  Boundaries:    " + ", ".join(f"x={x} ({m})" for x, m in zip(info["interior"], info["marks"])))
    print(f"  Result strips: {info['n_strips']} (Header height: {info['head_h']} px)")

    for n, est, parts in info["estimates"]:
        flag = f" -> split into {parts} parts" if parts > 1 else ""
        print(f"    Strip {n}: ~{est} chars{flag}")

    preview_img = rgb.copy()
    draw = ImageDraw.Draw(preview_img)
    draw.rectangle([c0, r0, c1, r1], outline="blue", width=4)

    colours = {"rule": "red", "fit": "orange", "merged": "magenta"}
    for x, m in zip(info["interior"], info["marks"]):
        draw.line([(c0 + x, r0), (c0 + x, r1)], fill=colours[m], width=4)

    for e in (info["edges"][0], info["edges"][-1]):
        draw.line([(c0 + e, r0), (c0 + e, r1)], fill="lime", width=4)

    if info["head_h"] > 0:
        draw.line([(c0, r0 + info["head_h"]), (c1, r0 + info["head_h"])], fill="cyan", width=4)

    p = os.path.join(out_dir, f"00_page_{page_num}_CUTLINES.jpg")
    preview_img.save(p, quality=88)
    preview_img.close()
    print(f"\n[✓] Preview cutlines saved: {p}")

    if SAVE_SLICES:
        for i, (data, blk, part, est) in enumerate(slices, 1):
            safe = f"p{page_num}_{blk}_{part}".replace(" ", "_")
            fp = os.path.join(out_dir, f"{i:02d}_{safe}.jpg")
            with open(fp, "wb") as f:
                f.write(data)
            with Image.open(io.BytesIO(data)) as im:
                print(f"    Slice {i:02d} | {blk} part {part}: {im.size[0]}x{im.size[1]} px (~{est} chars)")

    rgb.close()
    pil_img.close()


if __name__ == "__main__":
    preview()