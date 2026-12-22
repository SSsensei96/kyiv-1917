"""
Visual QA for the "Нова Рада" slicer — run this BEFORE any transcription batch.

Fully offline: no API calls, no key needed. For one page it writes

  00_page_CUTLINES.jpg   the page with everything drawn on it:
                           blue    content bounding box
                           red     column boundary found on a printed rule
                           orange  boundary placed by fitting the column grid
                                   (no rule there — check it)
                           magenta a boundary that was DROPPED, merging two
                                   columns into one wide strip
                           lime    outer text edges
                           cyan    header / footer seams
  NNN_Block_part.jpg     every slice exactly as the transcriber would send it

and prints the measured geometry: skew, bbox, pitch, per-boundary evidence.

What to check:
  * every boundary should be red. Orange and magenta are pages to eyeball.
  * open a few slices — no slice should contain text from two columns, and
    no slice should start or end mid-line.

Geometry constants are duplicated from transcribe_nova_rada_1917.py. If you
change one, change both.
"""

import os
import io
import numpy as np
from PIL import Image, ImageDraw

# ===========================================================================
# CONFIGURATION  (keep in sync with transcribe_nova_rada_1917.py)
# ===========================================================================

TEST_IMAGE = r"./data\downloader\downloads\Нова_рада_1917\Issue_002_1917\page_04.jpg"
IS_FIRST_PAGE = True
OUTPUT_DIR = "./slice_preview"

NUM_COLUMNS = 5

# "rules" drives deskew off the printed column rules, "text" is the original
# row-projection method, "off" disables it. See estimate_skew for why the
# default changed.
DESKEW_MODE = "rules"
DESKEW_RANGE_DEG = 2.0
DESKEW_FINE_STEP = 0.05
DESKEW_MIN_GAIN = 0.10     # total rule sharpness a rotation must buy to be used

RULE_MIN_INK = 0.85        # slab-max ink fraction that counts as a printed rule
GUTTER_SEARCH_PX = 190
GRID_TOLERANCE = 0.25      # a "rule" further than this × pitch from the fitted
                           # grid is treated as a false positive

# Where the column block starts and ends. The transcriber normally asks the
# model (layout_probe); offline we use these fractions.
FALLBACK_HEADER_FRAC_FIRST = 0.20
FALLBACK_HEADER_FRAC_OTHER = 0.055
FALLBACK_FOOTER_FRAC = 0.02
SEND_FOOTER = True
MIN_FOOTER_BAND_PX = 12

MAX_STRIP_CHARS = 7000

RULE_INSET = 4             # px trimmed off each side of a boundary

# 1 = one call per column, full height. Must match the transcriber.
SLICES_PER_COLUMN = 1

# "page1" | "always" | "off" — must match the transcriber.
HEADER_MODE = "page1"

# Gemini scales an oversized image down before it ever sees it, so upscaling
# past this only costs bandwidth. At SLICES_PER_COLUMN = 1 a full-height strip
# is already over the limit, so the upscale is nearly inoperative — the printed
# "sent" size below tells you exactly what the model will get.
API_MAX_LONG_EDGE_PX = 3072
UPSCALE_FACTOR = 1.5
BAND_MAX_LONG_EDGE_PX = 1450

SLICE_OVERLAP_PX = 160
MIN_SLICE_HEIGHT_PX = 300
BLANK_ROW_SEARCH_WINDOW_PX = 200
BLANK_ROW_FRACTION = 0.93

SAVE_SLICES = True


# ===========================================================================
# IMAGE GEOMETRY
# ===========================================================================

def _otsu(a):
    """Threshold adapted to this scan's own tone — paper here reads 191-195,
    nowhere near a fixed cutoff."""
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


def estimate_skew_text(pil_gray):
    """
    Original Знамя Труда method: the row-projection profile is most periodic
    when the page is level. Kept as a fallback for pages with no rules.
    """
    W, H = pil_gray.size
    sub = pil_gray.crop((int(W * 0.15), int(H * 0.45), int(W * 0.85), int(H * 0.90)))

    def score(ang):
        a = np.array(sub.rotate(ang, resample=Image.BILINEAR, fillcolor=255))
        m = int(a.shape[0] * 0.08)
        return (a[m:-m, :] < 140).mean(axis=1).var()

    coarse = max(np.arange(-DESKEW_RANGE_DEG, DESKEW_RANGE_DEG + 0.01, 0.25), key=score)
    fine = max(np.arange(coarse - 0.25, coarse + 0.251, DESKEW_FINE_STEP), key=score)
    return float(fine)


def rule_sharpness(gray, n_cols=NUM_COLUMNS):
    """How crisply the vertical rules stand out. Perfect = n_cols - 1."""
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
    """
    Pick the rotation that makes the printed column rules most vertical.

    The text-projection method is wrong on this paper often enough to matter:
    it reported -1.15° on the sample back page and +1.50° on page 3, and
    applying those rotations DESTROYED rule detection — the back page went from
    three rules at 1.00 to none above 0.66, which then pushes every column cut
    onto a guessed grid. Display advertising and ornamental borders break the
    line periodicity that method depends on.

    Scoring the rules directly optimises the thing the column cutter actually
    needs. The measured pages are square to within a quarter of a degree, so
    the rotation is usually skipped entirely — which is the right answer, since
    every rotation resamples the type and costs a little sharpness.
    """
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

    # No rules at all (a full-page advertisement, say): fall back to the text
    # method rather than trusting a flat score surface.
    if base < 0.5 * (NUM_COLUMNS - 1) and score(fine) < 0.5 * (NUM_COLUMNS - 1):
        return estimate_skew_text(pil_gray)

    # Only rotate if it is a real improvement — resampling is not free.
    if score(fine) - base < DESKEW_MIN_GAIN:
        return 0.0
    return float(fine)


def content_bbox(gray, bright=100, frac=0.02):
    """
    Bounding box of the paper inside the BLACK scan background.

    These scans really do sit on black (measured: the box trims 50-70 px of
    border off the top of every page), so the brightness test is correct here —
    unlike the PDF-sourced papers, where the margins are pale to the page edge
    and this test has to be inverted.
    """
    rows = np.where((gray > bright).mean(axis=1) > frac)[0]
    cols = np.where((gray > bright).mean(axis=0) > frac)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def rule_profile(content, slabs=8):
    """
    Per-column ink fraction, taken as the MAXIMUM over horizontal slabs.

    "Нова Рада" prints a thin vertical rule between columns, so a boundary is a
    spike of ink rather than a gap. Averaging over the whole page height loses
    it — the sheets are photographed paper, so a rule drifts sideways over 2800
    px and smears itself out. Inside a slab the drift is small, and taking the
    max means a rule broken by a wide advertisement still registers.
    """
    h, w = content.shape
    band = content[int(h * 0.10):int(h * 0.97), :]
    sh = max(1, band.shape[0] // slabs)
    profs = [(band[j * sh:(j + 1) * sh, :] < 150).mean(axis=0) for j in range(slabs)]
    return np.max(np.stack(profs), axis=0)


def detect_column_boundaries(content, n_cols=NUM_COLUMNS):
    """
    Returns (edges, marks, pitch).

    edges is n+1 x-positions in content coordinates; marks is one label per
    INTERIOR boundary: 'rule', 'fit' or 'merged'.

    Three stages, because no single one survives every page:
      1. look for the printed rule near each expected position;
      2. least-squares fit a regular grid through the rules that were found —
         the column pitch is extremely stable (measured 342.0-342.6 px across
         four pages), so one confident rule plus the pitch places the rest;
      3. a boundary with no rule is only kept if the fit is all we have. Where
         the page genuinely abandons the grid — the back page merges columns 4
         and 5 into full-width advertisement blocks — the boundary is DROPPED
         and the two columns are sent as one wide strip. Cutting a display ad
         down the middle produces worse text than one wide slice does.
    """
    h, w = content.shape
    peaks = rule_profile(content)

    found = []
    for k in range(1, n_cols):
        expected = int(w * k / n_cols)
        lo = max(0, expected - GUTTER_SEARCH_PX)
        hi = min(w - 1, expected + GUTTER_SEARCH_PX)
        x = lo + int(np.argmax(peaks[lo:hi]))
        found.append([k, int(x), float(peaks[x])])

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

    # Guard: if most boundaries are missing the page is not this layout at all.
    # Keep the fitted grid rather than collapsing everything into one strip.
    if marks.count("merged") > (n_cols - 1) // 2:
        marks = ["fit" if m == "merged" else m for m in marks]

    kept_x = [x for x, m in zip(interior, marks) if m != "merged"] or interior

    # The outer text edges are always one pitch beyond the OUTERMOST boundary,
    # merged or not. Deriving them from the kept list drops the far column
    # whenever a trailing boundary is merged — on the sample back page that
    # silently threw away everything right of x=1483, half the advertising.
    left = max(0, interior[0] - int(pitch))
    right = min(w, interior[-1] + int(pitch))
    edges = [left] + kept_x + [right]
    return edges, marks, float(pitch), interior


def footer_seam(content, ink_threshold, min_gap_px=12, search_frac=0.80,
                blank_max=0.01):
    """
    Row at which the full-width foot band begins — the printer's imprint and
    anything else set across the whole page below the columns.

    Found as the lowest run of genuinely blank full-width rows, scanning up
    from the bottom. Measured on the sample issue this returns a band of 18-29
    px: one line of type, which is exactly what is down there.

    This replaces body_bottom_frac, which was doing real damage. That function
    estimated ONE bottom for the whole page from line-pitch autocorrelation and
    put it around 0.95 of the content height — some 80 px above where the
    columns actually end. Everything between the two went into the foot band,
    and FOOTER_PROMPT tells the model in so many words not to transcribe
    ordinary column body text. So the last few lines of every column were
    dutifully thrown away by the model, which is why they came back missing
    rather than garbled.
    """
    h = content.shape[0]
    row_ink = (content < ink_threshold).mean(axis=1)
    blank = row_ink < blank_max
    run = 0
    for y in range(h - 1, int(h * search_frac), -1):
        run = run + 1 if blank[y] else 0
        if run >= min_gap_px:
            return y
    return h


def count_text_lines(strip_gray, ink_threshold, min_frac=0.06):
    """Number of printed lines in a strip, by rising edges of the row-ink profile."""
    p = (strip_gray < ink_threshold).mean(axis=1)
    on = p > min_frac
    if on.size < 2:
        return 0
    return int(np.sum(on[1:] & ~on[:-1]))


def estimate_chars(strip_gray, ink_threshold):
    """Rough character count: text lines x width/10. Relative use only."""
    lines = count_text_lines(strip_gray, ink_threshold)
    return int(lines * max(1, strip_gray.shape[1] / 10))


def compute_row_cuts(col_gray, ink_threshold, n_parts):
    """Cut points inside one column, always landing on a mostly-blank row."""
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
    """UPSCALE_FACTOR, clamped so the result still fits what the API keeps."""
    cap = API_MAX_LONG_EDGE_PX / max(w, h)
    return max(1.0, min(UPSCALE_FACTOR, cap))


def _encode(pil_img, quality=90):
    s = effective_upscale(pil_img.width, pil_img.height)
    if s > 1.001:
        pil_img = pil_img.resize((int(pil_img.width * s), int(pil_img.height * s)),
                                 Image.LANCZOS)
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=quality, optimize=True)
    data = buf.getvalue()
    buf.close()
    return data


def _encode_band(pil_img):
    """
    Encode a FULL-WIDTH header or footer band.

    Different rules from a column strip. A band is ~1920 px wide and cannot be
    cut vertically without destroying its reading order — the page-1 masthead
    interleaves the title, the subscription table and the address block across
    the full width. So it is never upscaled, and it is downscaled to the cap if
    it is wider, which for a band is an acceptable trade: this is the one part
    of the page set in display type. The Знамя Труда code upscaled bands like
    any other slice and sent 2880 px images that the API then resized anyway.
    """
    w, h = pil_img.size
    long_edge = max(w, h)
    if long_edge > BAND_MAX_LONG_EDGE_PX:
        s = BAND_MAX_LONG_EDGE_PX / long_edge
        pil_img = pil_img.resize((max(1, int(w * s)), max(1, int(h * s))),
                                 Image.LANCZOS)
    buf = io.BytesIO()
    pil_img.save(buf, format="JPEG", quality=94, optimize=True)
    data = buf.getvalue()
    buf.close()
    return data


# ===========================================================================
# SLICING
# ===========================================================================

def slice_page(image_path, is_first_page=False):
    """Returns ([(jpeg_bytes, block_key, part), ...], info_dict)."""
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

    edges, marks, pitch, interior = detect_column_boundaries(content, NUM_COLUMNS)

    top_frac = FALLBACK_HEADER_FRAC_FIRST if is_first_page else FALLBACK_HEADER_FRAC_OTHER
    head_h = max(0, int(ch * top_frac))
    foot_top = footer_seam(content, ink)
    body = content[head_h:foot_top, :]
    foot_h = ch - foot_top

    out = []

    want_header = (HEADER_MODE == "always"
                   or (HEADER_MODE == "page1" and is_first_page))
    # If the head band is not being sent, do NOT crop it off either — the
    # columns simply start at the top of the page. Cropping a band you have
    # decided not to transcribe is how text goes missing without a trace.
    if not want_header:
        head_h = 0

    if want_header and head_h > 40:
        crop = rgb.crop((c0, r0, c0 + cw, r0 + head_h))
        out.append((_encode_band(crop), "Header", 1))
        crop.close()

    n_strips = len(edges) - 1
    estimates = []
    for idx in range(n_strips):
        cx0 = edges[idx] + (RULE_INSET if idx > 0 else 0)
        cx1 = edges[idx + 1] - (RULE_INSET if idx < n_strips - 1 else 0)
        col_gray = body[:, cx0:cx1]

        est = estimate_chars(col_gray, ink)
        n_parts = max(SLICES_PER_COLUMN, int(np.ceil(est / MAX_STRIP_CHARS)))
        estimates.append((idx + 1, est, n_parts))

        cuts = compute_row_cuts(col_gray, ink, n_parts)
        for i in range(len(cuts) - 1):
            top = max(0, cuts[i] - (SLICE_OVERLAP_PX if i else 0))
            crop = rgb.crop((c0 + cx0, r0 + head_h + top,
                             c0 + cx1, r0 + head_h + cuts[i + 1]))
            out.append((_encode(crop), f"Column {idx + 1}", i + 1))
            crop.close()

    if SEND_FOOTER and foot_h >= MIN_FOOTER_BAND_PX:
        crop = rgb.crop((c0, r1 - foot_h, c0 + cw, r1))
        out.append((_encode_band(crop), "Footer", 1))
        crop.close()

    info = dict(angle=angle, bbox=(r0, r1, c0, c1), edges=edges, marks=marks,
                interior=interior, pitch=pitch, head_h=head_h, foot_top=foot_top,
                estimates=estimates, row_ink=(content < ink).mean(axis=1),
                header_sent=want_header,
                footer_sent=(SEND_FOOTER and foot_h >= MIN_FOOTER_BAND_PX),
                content_shape=(ch, cw), n_strips=n_strips, rgb=rgb)
    return out, info


# ===========================================================================
# MAIN
# ===========================================================================

def preview(image_path=TEST_IMAGE, is_first_page=IS_FIRST_PAGE, out_dir=OUTPUT_DIR):
    os.makedirs(out_dir, exist_ok=True)

    slices, info = slice_page(image_path, is_first_page)
    rgb = info["rgb"]
    r0, r1, c0, c1 = info["bbox"]
    ch, cw = info["content_shape"]

    print(f"{os.path.basename(image_path)}")
    print(f"  skew          {info['angle']:+.2f}°")
    print(f"  content box   rows {r0}-{r1}, cols {c0}-{c1}  ({cw}x{ch})")
    print(f"  column pitch  {info['pitch']:.1f} px")
    print(f"  boundaries    " + ", ".join(
        f"x={x} {m}" for x, m in zip(info["interior"], info["marks"])))
    print(f"  strips        {info['n_strips']} "
          f"(header {info['head_h']} px, footer {ch - info['foot_top']} px)")
    print(f"  slices/column {SLICES_PER_COLUMN}")
    for n, est, parts in info["estimates"]:
        flag = f"  -> pre-split into {parts}" if parts > SLICES_PER_COLUMN else ""
        print(f"    strip {n}: ~{est} chars{flag}")

    preview_img = rgb.copy()
    draw = ImageDraw.Draw(preview_img)
    draw.rectangle([c0, r0, c1, r1], outline="blue", width=5)

    colours = {"rule": "red", "fit": "orange", "merged": "magenta"}
    for x, m in zip(info["interior"], info["marks"]):
        draw.line([(c0 + x, r0), (c0 + x, r1)], fill=colours[m], width=5)

    for e in (info["edges"][0], info["edges"][-1]):
        draw.line([(c0 + e, r0), (c0 + e, r1)], fill="lime", width=5)

    for y in (r0 + info["head_h"], r0 + info["foot_top"]):
        draw.line([(c0, y), (c1, y)], fill="cyan", width=5)

    p = os.path.join(out_dir, "00_page_CUTLINES.jpg")
    preview_img.save(p, quality=88)
    preview_img.close()
    print(f"\n[✓] {p}")

    if SAVE_SLICES:
        for i, (data, blk, part) in enumerate(slices, 1):
            safe = f"{blk}_{part}".replace(" ", "_")
            fp = os.path.join(out_dir, f"{i:03d}_{safe}.jpg")
            with open(fp, "wb") as f:
                f.write(data)
            with Image.open(io.BytesIO(data)) as im:
                print(f"    {i:03d} {blk} part {part}: {im.size[0]}x{im.size[1]} px, "
                      f"{len(data)//1024} KB")

    rgb.close()

    # Coverage proof: every row of the page that holds ink must be inside one
    # of the crops that actually gets sent. This is the check that would have
    # caught the missing column bottoms immediately.
    row_ink = info["row_ink"]
    covered = np.zeros(ch, dtype=bool)
    if info["header_sent"]:
        covered[0:info["head_h"]] = True
    covered[info["head_h"]:info["foot_top"]] = True
    if info["footer_sent"]:
        covered[info["foot_top"]:ch] = True
    missed = np.where((row_ink > 0.01) & ~covered)[0]
    print()
    if len(missed):
        print(f"[!] {len(missed)} inked row(s) are NOT in any slice — "
              f"rows {missed.min()}-{missed.max()}. That text will be missing "
              f"from the transcript.")
    else:
        print("Coverage: every inked row of the page is inside a slice that gets sent.")

    bad = [m for m in info["marks"] if m != "rule"]
    if bad:
        print(f"[!] {len(bad)} boundary(ies) not on a printed rule "
              f"({', '.join(bad)}) — look at the orange/magenta lines.")
    else:
        print("All column boundaries landed on printed rules.")
    print(f"This page costs {len(slices)} API call(s) per pass.")


if __name__ == "__main__":
    preview()