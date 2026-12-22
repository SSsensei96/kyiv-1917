import os
import numpy as np
from PIL import Image, ImageDraw

# ===========================================================================
# CONFIGURATION
# ===========================================================================
# Change to the image you want to test:
TEST_IMAGE = r"./data\downloader\golos_social_democrata_1917\001_1917\page_02.jpg"

NUM_COLUMNS = 3  # Set to 3 for Golos, 4 for Znamya Truda
OUTPUT_DIR = "./slice_preview"


# ===========================================================================


def get_content_box(gray, bright=100):
    rows = np.where((gray > bright).mean(axis=1) > 0.02)[0]
    cols = np.where((gray > bright).mean(axis=0) > 0.02)[0]
    if len(rows) == 0 or len(cols) == 0:
        return 0, gray.shape[0], 0, gray.shape[1]
    return int(rows.min()), int(rows.max()) + 1, int(cols.min()), int(cols.max()) + 1


def find_gutters(gray, n_cols=3):
    h, w = gray.shape
    mid = gray[int(h * 0.25):int(h * 0.85), :]

    ink_profile = (mid < 140).mean(axis=0)
    kernel = np.ones(15) / 15
    smooth_ink = np.convolve(ink_profile, kernel, mode='same')

    gutters = []
    for i in range(1, n_cols):
        expected_x = int(w * (i / n_cols))
        search_window = int(w / (n_cols * 3))
        lo = max(0, expected_x - search_window)
        hi = min(w - 1, expected_x + search_window)
        gutter_x = lo + np.argmin(smooth_ink[lo:hi])
        gutters.append(int(gutter_x))

    return gutters


def preview_and_slice(image_path, n_cols=3, out_dir="./slice_preview"):
    os.makedirs(out_dir, exist_ok=True)

    with Image.open(image_path) as raw:
        rgb = raw.convert("RGB")

    gray = np.array(rgb.convert("L"))
    r0, r1, c0, c1 = get_content_box(gray)
    content = gray[r0:r1, c0:c1]
    ch, cw = content.shape

    gutters = find_gutters(content, n_cols)
    xs = [0] + gutters + [cw]

    # 1. Create a preview image with cut lines drawn on it
    preview = rgb.copy()
    draw = ImageDraw.Draw(preview)

    # Draw content bounding box (Blue)
    draw.rectangle([c0, r0, c1, r1], outline="blue", width=4)

    # Draw vertical cut lines (Red)
    for g in gutters:
        x_pos = c0 + g
        draw.line([(x_pos, r0), (x_pos, r1)], fill="red", width=5)

    preview_path = os.path.join(out_dir, "00_OVERVIEW_CUT_LINES.jpg")
    preview.save(preview_path, quality=90)
    print(f"[✓] Saved overview with cut lines: {preview_path}")

    # 2. Save each individual column slice
    print(f"[i] Slicing into {n_cols} columns:")
    for i in range(n_cols):
        x_left = max(0, xs[i] - 5)
        x_right = min(cw, xs[i + 1] + 5)

        col_crop = rgb.crop((c0 + x_left, r0, c0 + x_right, r1))
        col_path = os.path.join(out_dir, f"Column_{i + 1}.jpg")
        col_crop.save(col_path, quality=92)
        print(f"    -> Saved Column {i + 1} ({col_crop.width}x{col_crop.height} px): {col_path}")
        col_crop.close()

    preview.close()
    rgb.close()
    print("\nCheck the './slice_preview' folder to see how the columns look!")


if __name__ == "__main__":
    preview_and_slice(TEST_IMAGE, NUM_COLUMNS, OUTPUT_DIR)