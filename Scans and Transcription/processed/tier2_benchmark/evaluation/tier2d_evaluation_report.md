# Tier 2D Diplomatic (Pre-Reform) Benchmark Evaluation Report

Generated: `2026-12-08 06:52:21Z`

## Scope & Canonical Ground-Truth Counts

- **Evaluation Scope:** **Strictly Diplomatic (Pre-Reform) layer only.** Modernized Tier-1 text (`processed/xml/`) is out of scope for OCR recognition scoring; Stage-4 deduplication precision (`dedup_log.tsv`) is audited separately in Section 7.
- **Canonical GT Definition:** **`763` editorial boxes**, **`117,820` words**, **`866,842` chars** summed across all verified editorial boxes after `prep_diplomatic` (end-of-line syllabic hyphens rejoined, `55` verified advertisement boxes excluded from text scoring and masked on whole-page inputs).
  - *Reconciliation note:* Raw un-dehyphenated whitespace tokens in `regions.tsv` = `117,994`; page-concatenated whitespace tokens across the 49 joined page strings = `117,743`.
- **Metric Definition & Limitation:** Primary scores use **Chunked Best-Span CER / WER** (word-boundary pieces of `250` characters matched independently to each piece's minimum-distance span in system page text; oracle-box Tesseract scored directly on its verified box output). Because chunks match non-exclusively, duplicated text is not penalized in CER and smaller piece sizes grant slightly higher matching freedom; Section 2 reports the full piece-size sensitivity sweep (`125` to `full_box`), Section 1 reports `Extra Text Rate` (split by ad-free vs ad-bearing pages), and Section 6 separates strict page-concatenated reading-order sensitivity.

## 1. Primary System Comparison (250-Char Chunked Best-Span Diplomatic CER / WER)

| System | Dip CER (Micro / Macro / Word-Wt) | Dip WER (Micro / Macro / Word-Wt) | Boxes Found (`<=50%` CER) | Extra Text (All 49 / 30 Ad-Free / 19 Ad-Bearing) |
|---|---|---|---|---|
| Tesseract 5, oracle boxes (orus/ukr+orus, 2x, --psm 6) | 13.68% / 11.93% / 15.34% | 47.42% / 42.62% / 52.66% | 93.05% | — |
| Tesseract 5, full page (orus/ukr+orus, ad-masked, --psm 1) | 40.30% / 33.76% / 45.95% | 66.74% / 59.26% / 74.60% | 65.79% | 16.11% / 18.18% / 12.05% |
| Whole-Page VLM — Uniform gemini-3.7-flash (49 pages) | 9.98% / 7.21% / 12.46% | 18.15% / 14.54% / 21.70% | 98.82% | 2.07% / 2.31% / 1.61% |
| Whole-Page VLM — Uniform gemini-2.5-flash (49 pages) | 19.24% / 14.70% / 23.36% | 33.33% / 27.89% / 38.47% | 91.22% | 2.50% / 2.95% / 1.59% |
| Whole-Page VLM — Title-Matched (N01:3.8, N06:3.7, else 2.5) | 17.58% / 13.19% / 21.62% | 29.72% / 24.37% / 34.86% | 92.27% | 2.71% / 3.07% / 2.00% |
| Pipeline Stage-1 Pre-Reform Slices (processed/prereform/) | 7.64% / 7.03% / 7.91% | 13.28% / 12.93% / 13.36% | 93.18% | 23.41% / 18.12% / 31.59% |

### 1b. Matched VLM Token-Limit & Runaway-Repetition Sensitivity (250-Char Micro CER)

Two pages (`N02-i260-p04` `MAX_TOKENS` loop and `N02-i103-p01` 34x repetition loop) hit greedy decoding loops under `temperature=0.0` in the initial `gemini-2.5-flash` baseline and were resampled on `gemini-2.5-flash` at `temperature=0.25–0.4`; all VLM calls in the main table use uniform `max_output_tokens=16384`. Below is the sensitivity check comparing the raw greedy run, clean resampled run, and identical page subsets excluding those pages:

| Evaluation Subset / Variant | Pages | Whole-Page `3.7` | Whole-Page `2.5` (Overall / `N02`) | Whole-Page Matched | Stage-1 Slices (Overall / `N02`) |
|---|---:|---:|---|---:|---|
| Raw greedy `temp=0.0` (before runaway resample) | 49 | 9.98% | 20.17% / 40.72% | 18.18% | 7.64% / 11.30% |
| Clean resampled main set (`max_output_tokens=16384`) | 49 | 9.98% | 19.24% / 36.84% | 17.58% | 7.64% / 11.30% |
| Excluding `N02-i260-p04` (matched subset) | 48 | 9.69% | 17.78% / 33.68% | 16.05% | 7.93% / 13.52% |
| Excluding both `N02-i260-p04` & `N02-i103-p01` (matched subset) | 47 | 9.15% | 16.91% / 32.01% | 15.12% | 7.87% / 14.35% |

## 2. Piece-Size Sensitivity Sweep & Per-Box CER Quantiles (`763` Boxes)

| System | 125ch Micro CER | 250ch Micro CER | 500ch Micro CER | 1,000ch Micro CER | Full-Box Span CER | Median Box CER (250ch) | IQR (`P25`–`P75`) | `<=5%` / `<=10%` Boxes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Tesseract 5, oracle boxes (orus/ukr+orus, 2x, --psm 6) | 13.68% | 13.68% | 13.68% | 13.68% | 13.68% | 10.26% | 4.97%–16.48% | 25.56% / 49.28% |
| Tesseract 5, full page (orus/ukr+orus, ad-masked, --psm 1) | 35.75% | 40.30% | 41.38% | 41.89% | 43.44% | 30.07% | 7.08%–68.25% | 19.27% / 30.80% |
| Whole-Page VLM — Uniform gemini-3.7-flash (49 pages) | 10.03% | 9.98% | 9.92% | 9.89% | 9.83% | 3.02% | 0.58%–11.69% | 58.98% / 70.51% |
| Whole-Page VLM — Uniform gemini-2.5-flash (49 pages) | 18.23% | 19.24% | 19.46% | 19.69% | 20.26% | 7.87% | 2.17%–19.57% | 42.46% / 55.70% |
| Whole-Page VLM — Title-Matched (N01:3.8, N06:3.7, else 2.5) | 16.74% | 17.58% | 17.79% | 18.03% | 18.35% | 5.71% | 1.76%–18.95% | 47.71% / 60.16% |
| Pipeline Stage-1 Pre-Reform Slices (processed/prereform/) | 6.89% | 7.64% | 8.48% | 10.81% | 22.18% | 1.58% | 0.41%–7.09% | 69.59% / 79.42% |

## 3. Ground-Truth Provenance Split (`text_unchanged` vs `text_edited`, 250-Char Micro CER)

Canonical definition: `text_unchanged` (`564` boxes whose `prep_diplomatic(text)` matches `.tier2_diplomatic_crop_cache.json`) vs `text_edited` (`199` boxes).

| Provenance / Stratum | Boxes | Chars | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `text_unchanged` | 564 | 561,025 | 15.01% | 40.13% | 8.13% | 15.41% | 12.94% | 7.11% |
| `text_edited` | 199 | 305,817 | 11.23% | 40.61% | 13.38% | 26.25% | 26.11% | 8.61% |
| `unchanged_non_masthead_15_95w (Phase3_frame)` | 238 | 95,124 | 11.04% | 34.06% | 4.78% | 11.11% | 9.52% | 8.17% |
| `unchanged_non_masthead_gt95w` | 244 | 455,699 | 14.60% | 40.87% | 8.84% | 16.31% | 13.69% | 6.67% |
| `unchanged_non_masthead_lt15w` | 36 | 1,959 | 24.55% | 31.14% | 5.10% | 9.60% | 8.58% | 12.30% |
| `unchanged_masthead` | 46 | 8,243 | 81.16% | 71.45% | 8.23% | 16.81% | 11.95% | 17.57% |

## 4. Per-Title Breakdown (250-Char Chunked Best-Span Micro CER)

| Title | Lang | Stage-1 Model | Corpus Word Share | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices | Stage-1 Found | Stage-1 Extra Text |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| N01 | ru | `gemini-3.8-flash` | 28.34% | 22.77% | 56.16% | 11.70% | 18.64% | 13.08% | 7.01% | 98.04% | 34.79% |
| N02 | ru | `gemini-2.5-flash` | 32.31% | 17.35% | 60.15% | 20.63% | 36.84% | 36.84% | 11.30% | 89.60% | 24.41% |
| N03 | uk | `gemini-2.5-flash` | 18.90% | 10.09% | 41.80% | 11.72% | 25.97% | 25.97% | 8.72% | 93.64% | 11.03% |
| N04 | uk | `gemini-2.5-flash` | 4.59% | 7.45% | 5.40% | 1.32% | 3.30% | 3.30% | 3.17% | 88.76% | 11.49% |
| N05 | uk | `gemini-2.5-flash` | 11.33% | 5.15% | 10.43% | 0.87% | 7.32% | 7.32% | 1.72% | 96.91% | 6.19% |
| N06 | ru | `gemini-3.7-flash` | 3.26% | 9.34% | 24.32% | 2.44% | 7.45% | 2.44% | 3.16% | 96.84% | 41.31% |
| N07 | ru | `gemini-2.5-flash` | 1.26% | 11.38% | 38.10% | 1.77% | 3.40% | 3.40% | 14.12% | 91.18% | 3.33% |

## 5. Per-Genre Breakdown (250-Char Chunked Best-Span Micro CER)

| Genre | Boxes | Chars | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `article` | 352 | 536,841 | 13.58% | 40.49% | 9.09% | 18.21% | 16.13% | 6.91% |
| `chronicle` | 60 | 77,189 | 14.26% | 35.84% | 13.02% | 18.54% | 17.88% | 5.86% |
| `masthead` | 58 | 8,588 | 80.97% | 71.37% | 8.74% | 17.47% | 12.68% | 18.35% |
| `obituary` | 6 | 1,410 | 55.32% | 91.77% | 32.62% | 41.06% | 40.71% | 6.17% |
| `service` | 41 | 14,088 | 12.67% | 27.50% | 7.09% | 9.96% | 8.83% | 14.45% |
| `telegram` | 246 | 228,726 | 10.98% | 40.68% | 11.12% | 22.37% | 21.48% | 9.12% |

## 6. Strict Page-Concatenated Reading-Order & BoW Sensitivity (Not a Pure Character-Recognition Metric)

Sequential edit distance on concatenated full-page text penalizes reading-order differences and slice-seam overlaps as full deletions/insertions.

| System | Strict Page CER (Micro / Macro) | Strict Page WER (Micro) | Page BoW Recall (Micro / Macro) | Page BoW F1 (Micro / Macro) |
|---|---|---|---|---|
| Tesseract 5, oracle boxes (orus/ukr+orus, 2x, --psm 6) | 13.64% / 11.90% | 47.39% | 65.67% / 69.85% | 63.81% / 68.19% |
| Tesseract 5, full page (orus/ukr+orus, ad-masked, --psm 1) | 48.04% / 42.71% | 73.72% | 50.12% / 57.73% | 51.75% / 58.05% |
| Whole-Page VLM — Uniform gemini-3.7-flash (49 pages) | 13.01% / 10.46% | 21.03% | 88.11% / 90.60% | 88.31% / 90.62% |
| Whole-Page VLM — Uniform gemini-2.5-flash (49 pages) | 26.51% / 22.40% | 40.63% | 75.32% / 79.57% | 77.64% / 81.00% |
| Whole-Page VLM — Title-Matched (N01:3.8, N06:3.7, else 2.5) | 25.00% / 20.93% | 37.24% | 78.41% / 82.44% | 80.48% / 83.66% |
| Pipeline Stage-1 Pre-Reform Slices (processed/prereform/) | 60.53% / 52.66% | 74.94% | 92.56% / 92.63% | 82.55% / 83.85% |

*Note on BoW Recall/F1 vs earlier normalized runs:* Page BoW metrics in Section 6 are computed strictly over diplomatic pre-reform tokens (`prep_diplomatic`) rather than orthography-normalized tokens (`prep_normalized`), shifting Stage-1 BoW recall by `-0.35 pp` (`92.91% -> 92.56%`) and Whole-Page `3.7` by `-0.39 pp` (`88.50% -> 88.11%`) because pre-reform `ѣ/і/ъ` variants are preserved un-normalized.

## 7. Stage-1 Missed-Box Full-Issue Audit, Link-Cleanup Check & Stage-4 Deduplication Audit

- **Stage-1 Missed Boxes (`52` / `763` with CER `> 50%`, `stage1_missed_boxes_audit.tsv`):** `4` found elsewhere in the same `<issue>_prereform.xml` (`CER <= 35%`), `13` `masthead`/`service` headers, and `35` `not_located_in_stage1` (unexplained omissions or severe garbling in Stage-1 slices).
- **Tier-1 `item_id` Link Cleanup (`clean_tier2_item_links.py`, `link_cleanup_changes.tsv`):** `30` editorial links updated (`19` relinked, `11` unlinked; `0` GT text or coordinate mutations). Because `load_prereform_page_text` drops slices solely via `advertisement`-box `item_id` links and all cleaned links were editorial, Stage-1 metrics were invariant by construction (delta = `0.000000`).
- **Stage-4 Deduplication Precision Audit (`dedup_log.tsv`: `1,646` removed blocks, `1,942,163` chars; separate from Stage-1 diplomatic OCR):** `50/50` sampled removals (`34` same-page overlap seams + `16` cross-page duplicates) verified present in `original_language/` with canonical first copy preserved.
