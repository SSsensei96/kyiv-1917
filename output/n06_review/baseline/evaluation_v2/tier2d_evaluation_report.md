# Tier 2D diplomatic benchmark, scoring version 2

Markdown tables are read row by row without pipes or alignment markup. The original PAGE files, prefill classification, Phase 3 sampling frame and cached system outputs remain frozen. Reference lengths here use the cleaned text. Earlier scores remain under evaluation/. The reference is under review.

Generated: `2026-12-22 07:12:02Z`

## Scope & Canonical Ground-Truth Counts

- **Evaluation Scope:** **Strictly Diplomatic (Pre-Reform) layer only.** Modernized Tier-1 text (`processed/xml/`) is out of scope for OCR recognition scoring; Stage-4 deduplication snippet retention (`dedup_log.tsv`) is audited separately in Section 7.
- **Canonical GT Definition:** **`763` editorial boxes**, **`117,742` words**, **`866,614` chars** summed across all verified editorial boxes after `prep_diplomatic` (end-of-line syllabic hyphens rejoined, `55` verified advertisement boxes excluded from text scoring and masked on whole-page inputs).
  - *Reconciliation note:* Raw whitespace tokens in PAGE XML before preparation, keyed by `regions.tsv` = `117,994`; page-concatenated whitespace tokens across the 49 joined page strings = `117,665`.
- **Metric Definition & Limitation:** Primary scores use **Chunked Best-Span CER / WER** (word-boundary pieces of `250` characters matched independently to each piece's heuristically selected span in system page text; oracle-box Tesseract scored directly on its verified box output). Because chunks match non-exclusively, duplicated text is not penalized in CER and smaller piece sizes grant slightly higher matching freedom; Section 2 reports the full piece-size sensitivity sweep (`125` to `full_box`), Section 1 reports `Extra Text Rate` (split by ad-free vs ad-bearing pages), and Section 6 separates strict page-concatenated reading-order sensitivity.

## 1. Primary System Comparison (250-Char Chunked Best-Span Diplomatic CER / WER)

| System | Dip CER (Micro / Macro / Word-Wt) | Dip WER (Micro / Macro / Word-Wt) | Boxes Found (`<=50%` CER) | Extra Text (All 49 / 30 Ad-Free / 19 Ad-Bearing) |
|---|---|---|---|---|
| Tesseract 5, oracle boxes (orus/ukr+orus, 2x, --psm 6) | 13.67% / 11.92% / 15.33% | 47.42% / 42.62% / 52.65% | 92.92% | — |
| Tesseract 5, full page (orus/ukr+orus, ad-masked, --psm 1) | 40.28% / 33.75% / 45.93% | 66.71% / 59.23% / 74.57% | 65.79% | 16.13% / 18.18% / 12.08% |
| Whole-Page VLM — Uniform gemini-3.7-flash (49 pages) | 9.96% / 7.19% / 12.44% | 18.11% / 14.51% / 21.67% | 98.95% | 2.07% / 2.31% / 1.61% |
| Whole-Page VLM — Uniform gemini-2.5-flash (49 pages) | 19.21% / 14.68% / 23.34% | 33.28% / 27.85% / 38.42% | 91.22% | 2.50% / 2.95% / 1.59% |
| Whole-Page VLM — Title-Matched (N01:3.8, N06:3.7, else 2.5) | 17.56% / 13.17% / 21.60% | 29.66% / 24.34% / 34.81% | 92.27% | 2.71% / 3.07% / 2.00% |
| Pipeline Stage-1 Pre-Reform Slices (processed/prereform/) | 7.62% / 7.02% / 7.89% | 13.26% / 12.92% / 13.34% | 93.32% | 23.40% / 18.12% / 31.56% |

### 1b. Matched VLM Token-Limit & Runaway-Repetition Sensitivity (250-Char Micro CER)

Two pages (`N02-i260-p04` `MAX_TOKENS` loop and `N02-i103-p01` 34x repetition loop) hit greedy decoding loops under `temperature=0.0` in the initial `gemini-2.5-flash` baseline and were resampled on `gemini-2.5-flash` at `temperature=0.25`. The 56 retained 2.5/3.8 outputs log `max_output_tokens=16384`. The log lists 47 outputs at 0.0, two at 0.25 and seven at provider default. The 3.7 cache records only model and text. Below is the sensitivity check comparing the raw greedy run, clean resampled run, and identical page subsets excluding those pages:

| Evaluation Subset / Variant | Pages | Whole-Page `3.7` | Whole-Page `2.5` (Overall / `N02`) | Whole-Page Matched | Stage-1 Slices (Overall / `N02`) |
|---|---:|---:|---|---:|---|
| Raw greedy `temp=0.0` (before runaway resample) | 49 | 9.96% | 20.15% / 40.72% | 18.16% | 7.62% / 11.28% |
| Clean resampled main set (`max_output_tokens=16384`) | 49 | 9.96% | 19.21% / 36.84% | 17.56% | 7.62% / 11.28% |
| Excluding `N02-i260-p04` (matched subset) | 48 | 9.67% | 17.75% / 33.68% | 16.02% | 7.91% / 13.50% |
| Excluding both `N02-i260-p04` & `N02-i103-p01` (matched subset) | 47 | 9.13% | 16.88% / 32.01% | 15.09% | 7.86% / 14.32% |

## 2. Piece-Size Sensitivity Sweep & Per-Box CER Quantiles (`763` Boxes)

| System | 125ch Micro CER | 250ch Micro CER | 500ch Micro CER | 1,000ch Micro CER | Full-Box Span CER | Median Box CER (250ch) | IQR (`P25`–`P75`) | `<=5%` / `<=10%` Boxes |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Tesseract 5, oracle boxes (orus/ukr+orus, 2x, --psm 6) | 13.67% | 13.67% | 13.67% | 13.67% | 13.67% | 10.26% | 4.97%–16.48% | 25.56% / 49.28% |
| Tesseract 5, full page (orus/ukr+orus, ad-masked, --psm 1) | 35.73% | 40.28% | 41.37% | 41.87% | 43.43% | 30.07% | 7.08%–67.84% | 19.27% / 30.80% |
| Whole-Page VLM — Uniform gemini-3.7-flash (49 pages) | 10.02% | 9.96% | 9.90% | 9.87% | 9.81% | 3.02% | 0.58%–11.65% | 58.98% / 70.64% |
| Whole-Page VLM — Uniform gemini-2.5-flash (49 pages) | 18.21% | 19.21% | 19.44% | 19.67% | 20.24% | 7.81% | 2.17%–19.40% | 42.60% / 55.96% |
| Whole-Page VLM — Title-Matched (N01:3.8, N06:3.7, else 2.5) | 16.72% | 17.56% | 17.77% | 18.01% | 18.33% | 5.64% | 1.76%–18.73% | 47.84% / 60.42% |
| Pipeline Stage-1 Pre-Reform Slices (processed/prereform/) | 6.88% | 7.62% | 8.49% | 10.83% | 22.21% | 1.57% | 0.40%–7.00% | 69.72% / 79.55% |

## 3. Ground-Truth Provenance Split (`text_unchanged` vs `text_edited`, 250-Char Micro CER)

Canonical definition: `text_unchanged` (`564` boxes whose `frozen_preparation(text)` matches `.tier2_diplomatic_crop_cache.json`) vs `text_edited` (`199` boxes).

| Provenance / Stratum | Boxes | Chars | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `text_unchanged` | 564 | 560,797 | 14.99% | 40.10% | 8.10% | 15.37% | 12.90% | 7.08% |
| `text_edited` | 199 | 305,817 | 11.23% | 40.61% | 13.38% | 26.25% | 26.11% | 8.61% |
| `unchanged_non_masthead_15_95w (Phase3_frame)` | 238 | 95,010 | 11.03% | 33.99% | 4.65% | 10.99% | 9.41% | 8.08% |
| `unchanged_non_masthead_gt95w` | 244 | 455,585 | 14.58% | 40.85% | 8.83% | 16.28% | 13.66% | 6.67% |
| `unchanged_non_masthead_lt15w` | 36 | 1,959 | 24.55% | 31.14% | 5.10% | 9.60% | 8.58% | 12.30% |
| `unchanged_masthead` | 46 | 8,243 | 81.16% | 71.45% | 8.23% | 16.81% | 11.95% | 17.36% |

## 4. Per-Title Breakdown (250-Char Chunked Best-Span Micro CER)

| Title | Lang | Stage-1 Model | Corpus Word Share | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices | Stage-1 Found | Stage-1 Extra Text |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| N01 | ru | `gemini-3.8-flash` | 28.34% | 22.77% | 56.16% | 11.70% | 18.64% | 13.08% | 7.01% | 98.04% | 34.74% |
| N02 | ru | `gemini-2.5-flash` | 32.31% | 17.35% | 60.15% | 20.63% | 36.84% | 36.84% | 11.28% | 90.10% | 24.41% |
| N03 | uk | `gemini-2.5-flash` | 18.90% | 10.03% | 41.69% | 11.61% | 25.85% | 25.85% | 8.67% | 93.64% | 11.05% |
| N04 | uk | `gemini-2.5-flash` | 4.59% | 7.45% | 5.40% | 1.32% | 3.30% | 3.30% | 3.17% | 88.76% | 11.49% |
| N05 | uk | `gemini-2.5-flash` | 11.33% | 5.15% | 10.43% | 0.87% | 7.32% | 7.32% | 1.72% | 96.91% | 6.19% |
| N06 | ru | `gemini-3.7-flash` | 3.26% | 9.34% | 24.32% | 2.44% | 7.45% | 2.44% | 3.16% | 96.84% | 41.31% |
| N07 | ru | `gemini-2.5-flash` | 1.26% | 11.38% | 38.10% | 1.77% | 3.40% | 3.40% | 14.12% | 91.18% | 3.33% |

## 5. Per-Genre Breakdown (250-Char Chunked Best-Span Micro CER)

| Genre | Boxes | Chars | Tess Box | Tess Page | Whole-Page `3.7` | Whole-Page `2.5` | Whole-Page Matched | Stage-1 Slices |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `article` | 352 | 536,841 | 13.58% | 40.49% | 9.09% | 18.21% | 16.13% | 6.91% |
| `chronicle` | 60 | 77,189 | 14.26% | 35.84% | 13.02% | 18.54% | 17.88% | 5.86% |
| `masthead` | 58 | 8,588 | 80.97% | 71.37% | 8.74% | 17.47% | 12.68% | 18.15% |
| `obituary` | 6 | 1,410 | 55.32% | 91.77% | 32.62% | 41.06% | 40.71% | 6.17% |
| `service` | 41 | 13,860 | 12.10% | 26.13% | 5.89% | 8.31% | 7.16% | 13.98% |
| `telegram` | 246 | 228,726 | 10.98% | 40.68% | 11.12% | 22.37% | 21.48% | 9.12% |

## 6. Strict Page-Concatenated Reading-Order & BoW Sensitivity (Not a Pure Character-Recognition Metric)

Sequential edit distance on concatenated full-page text penalizes reading-order differences and slice-seam overlaps as full deletions/insertions.

| System | Strict Page CER (Micro / Macro) | Strict Page WER (Micro) | Page BoW Recall (Micro / Macro) | Page BoW F1 (Micro / Macro) |
|---|---|---|---|---|
| Tesseract 5, oracle boxes (orus/ukr+orus, 2x, --psm 6) | 13.63% / 11.89% | 47.39% | 65.67% / 69.85% | 63.81% / 68.19% |
| Tesseract 5, full page (orus/ukr+orus, ad-masked, --psm 1) | 48.02% / 42.70% | 73.71% | 50.12% / 57.73% | 51.75% / 58.05% |
| Whole-Page VLM — Uniform gemini-3.7-flash (49 pages) | 13.00% / 10.45% | 21.01% | 88.11% / 90.60% | 88.31% / 90.62% |
| Whole-Page VLM — Uniform gemini-2.5-flash (49 pages) | 26.49% / 22.39% | 40.59% | 75.32% / 79.57% | 77.64% / 81.00% |
| Whole-Page VLM — Title-Matched (N01:3.8, N06:3.7, else 2.5) | 24.99% / 20.92% | 37.20% | 78.41% / 82.44% | 80.48% / 83.66% |
| Pipeline Stage-1 Pre-Reform Slices (processed/prereform/) | 60.50% / 52.63% | 74.89% | 92.56% / 92.63% | 82.55% / 83.85% |

BoW uses diplomatic tokens. Local scores are retrieval diagnostics. Uncovered characters include unmatched material and cannot be equated with duplicates. Nominal title matching does not control other pipeline differences.

## 7. Stage-1 Missed-Box Full-Issue Audit, Link-Cleanup Check & Stage-4 Deduplication Audit

- **Stage-1 Missed Boxes (`51` / `763` with CER `> 50%`, `stage1_missed_boxes_audit.tsv`):** `4` found elsewhere in the same `<issue>_prereform.xml` (`CER <= 35%`), `12` `masthead`/`service` headers, and `35` `not_located_in_stage1` (unexplained omissions or severe garbling in Stage-1 slices).
- **Historical v1 Tier-1 link cleanup (`clean_tier2_item_links.py`, `link_cleanup_changes.tsv`):** `30` editorial links updated (`19` relinked, `11` unlinked; `0` GT text or coordinate mutations). Because `load_prereform_page_text` drops slices solely via `advertisement`-box `item_id` links and all cleaned links were editorial, Stage-1 metrics were invariant by construction (delta = `0.000000`).
- **Stage-4 Deduplication Snippet Audit (`dedup_log.tsv`: `1,646` removed blocks, `1,942,163` chars; separate from Stage-1 diplomatic OCR):** `50/50` sampled removals (`34` same-page candidates + `16` cross-page candidates) verified present in `original_language/` by preview search. This checks snippet presence only. It cannot establish which copy survived or whether removal was justified.
