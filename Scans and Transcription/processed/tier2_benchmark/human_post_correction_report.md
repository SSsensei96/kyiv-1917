# Tier-2 49-Page Benchmark: Human Verification & Post-Correction Audit

Generated: 2026-12-07 10:32:34Z

## 1. Verified Benchmark Headline Totals

- **Pages verified:** `49 / 49` (`7` titles × `7` pages, including `7` consecutive pairs with `6` cross-page continuation groups `grp001`)
- **Verified regions:** `818` total (`763` editorial + `55` grouped `advertisement` blocks)
- **Diplomatic Ground-Truth size:** **`117,994` words** (`869,768` characters)
- **Tier-1 XML linkage rate (editorial):** **`709 / 763` (`92.9%`)**; `54` omitted/cross-page tail regions kept `(unlinked)`
- **Orthographic preservation verified:** `ѣ/Ѣ = 7,194`, `і/І = 23,975`, word-final `ъ = 19,289`

## 2. Quantifying Human Layout & Text Intervention (Anti-Anchoring Audit)

Comparing all `49` verified pages against initial untouched Gemini layout pre-annotations (`.tier2_cache.json`) and initial per-crop diplomatic OCR (`.tier2_diplomatic_crop_cache.json`):

- **Pages with layout modifications (count change or `IoU < 0.95`):** **`44 / 49` (`89.8%`)**
- **Region count consolidated:** `1113` initial regions → **`818` verified regions** (`-295`, `-26.5%` via ad grouping, chronicle/column merges, and deletion of false fragments)
- **Mean best-match box IoU (final vs. initial pre-fill):** `0.8658`
- **Editorial boxes (`763` total) breakdown vs. initial pre-fill coords/text:**
  - Redrawn, merged, split, or resized bounding boxes (`IoU != 1.0` / no exact cache key match): **`264 / 763` (`34.6%`)**
  - Exact unchanged bbox with **manually edited** text: **`5 / 763` (`0.7%`)** (`49` char edits across `103` chars on edited unchanged-bbox items)
  - Exact unchanged bbox with unmodified cached crop-OCR text: **`494 / 763` (`64.7%`)**
- **Clean snapshot subset (`41` pages untouched as of `2026-12-05`):** `622` surviving editorial boxes with same `region_id`, `178` (`28.6%`) manually text-edited (`173,929` char edits / `520,648` ref chars = `33.41%` character edit rate on surviving IDs).

## 3. Per-Title Breakdown

| Title | Pages | Init Boxes | Final Boxes | Editorial | Ads | Tier-1 Linked | Unlinked (Omissions/Tails) | GT Words | GT Chars | `ѣ/Ѣ` | `і/І` | Final `ъ` |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| N01 | 7 | 184 | 116 | 102 | 14 | 98 | 4 | 23,550 | 173,909 | 2,357 | 2,461 | 6,395 |
| N02 | 7 | 266 | 207 | 202 | 5 | 189 | 13 | 26,547 | 209,646 | 2,735 | 3,205 | 7,322 |
| N03 | 7 | 211 | 114 | 110 | 4 | 106 | 4 | 22,132 | 151,597 | 18 | 7,083 | 36 |
| N04 | 7 | 139 | 107 | 89 | 18 | 78 | 11 | 12,595 | 88,547 | 4 | 4,351 | 1 |
| N05 | 7 | 106 | 106 | 97 | 9 | 89 | 8 | 11,522 | 80,531 | 4 | 3,957 | 8 |
| N06 | 7 | 109 | 97 | 95 | 2 | 89 | 6 | 12,145 | 93,831 | 1,272 | 1,720 | 3,321 |
| N07 | 7 | 98 | 71 | 68 | 3 | 60 | 8 | 9,503 | 71,707 | 804 | 1,198 | 2,206 |

## 4. Category Shift (Initial Pre-Fill vs. Verified Ground Truth)

| Category | Initial VLM | Verified GT | Delta |
|---|---:|---:|---:|
| `article` | 520 | 352 | -168 |
| `masthead` | 61 | 58 | -3 |
| `telegram` | 227 | 246 | +19 |
| `advertisement` | 66 | 55 | -11 |
| `obituary` | 6 | 6 | +0 |
| `chronicle` | 188 | 60 | -128 |
| `service` | 45 | 41 | -4 |
| `illustration` | 0 | 0 | +0 |
