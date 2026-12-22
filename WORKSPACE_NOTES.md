# 1917 Kyiv Historical Press Digitization & Benchmark Pipeline

> **Release candidate 1.0 · 21 December 2026** · [Final folder guide](Kyiv_1917_Final/START_HERE.md) · [Offline reader with local scans](Kyiv_1917_Final/Private/Explore_with_scans.html) · [Methods v3](output/pdf/Kyiv_1917_methods_v3.pdf) · [Genre verification](output/phase6/Helium_review.md)

> **Earlier milestone | Phase 3 Blind Audit &amp; 140-Passage Tier-1 Audit Complete.** [Co-Author Briefing v2 (PDF)](output/pdf/Kyiv_1917_coauthor_brief_v2.pdf) · [JOHD Manuscript Draft](output/manuscript/Kyiv_1917_JOHD_Discussion_Draft.md) · [Scoring v2 Report](Scans%20and%20Transcription/processed/tier2_benchmark/evaluation_v2/tier2d_evaluation_report.md) · [Phase 3 Audit Report](Scans%20and%20Transcription/processed/tier2_benchmark/phase3_blind_check/phase3_blind_check_report.md) · [Tier-1 Human Audit (140/140)](output/tier1_human_audit_report.md). All 35 blind boxes and 140 Tier-1 decisions are recorded. [Phase 6 scan checks and genre results](output/phase6/Review.md) document discrepancies awaiting adjudication. [Current action log](output/phase6_action_log_2026-12-21.md) · [Open genre pilot](output/phase6/Genre_review.html). Do not overwrite the frozen Tier-2 reference.


**Complete Methodological, Archival, and Computational Documentation**  
**Temporal Scope:** `1917-03-01` – `1917-11-01` (Julian / Old Style) · `1917-03-14` – `1917-11-14` (Gregorian / New Style)  
**Curated In-Range Corpus:** **832 issues** · **3,519 pages** · **57,573 content items** · **9,731,349 words** across **7 Kyiv newspapers (`N01`–`N07`)**  
**Languages & Orthographies:** Pre-1918 & Modernized Russian (`ru`); Period 1917 Ukrainian (`uk`) with diplomatic and normalized layers

---

## Table of Contents
1. [Project Overview & Methodological Rationale](#1-project-overview--methodological-rationale)
2. [End-to-End Architecture & Directory Map](#2-end-to-end-architecture--directory-map)
3. [Newspaper Profiles & Corpus Composition (`N01`–`N07`)](#3-newspaper-profiles--corpus-composition-n01n07)
4. [Stage 1 — Archival Scan Acquisition (`01_acquisition/`)](#4-stage-1--archival-scan-acquisition-01_acquisition)
5. [Stage 2 — Geometric Pre-Processing, Slicing, VLM OCR & Repair (`02_slicing_and_transcription/`)](#5-stage-2--geometric-pre-processing-slicing-vlm-ocr--repair-02_slicing_and_transcription)
6. [Stage 3 — Slice Stitching, Seam Deduplication & Orthography Normalization (`03_cleaning_and_modernization/`)](#6-stage-3--slice-stitching-seam-deduplication--orthography-normalization-03_cleaning_and_modernization)
7. [Stage 4 — Persistent Standardization, Quality Repairs & Diplomatic Alignment (`04_corpus_curation_and_alignment/`)](#7-stage-4--persistent-standardization-quality-repairs--diplomatic-alignment-04_corpus_curation_and_alignment)
8. [Stage 5 — Tier-2 49-Page Ground-Truth Benchmark & Browser Annotator (`05_tier2_benchmark_and_annotator/`)](#8-stage-5--tier-2-49-page-ground-truth-benchmark--browser-annotator-05_tier2_benchmark_and_annotator)
9. [Stage 6 — Downstream Corpus Compilation & Political Extraction (`06_downstream_extraction/`)](#9-stage-6--downstream-corpus-compilation--political-extraction-06_downstream_extraction)
10. [Reproducibility & Execution Quick-Start](#10-reproducibility--execution-quick-start)

---

## 1. Project Overview & Methodological Rationale

Revolutionary-era broadsheets printed in Kyiv between the February and October Revolutions (`March 1 – November 1, 1917`, Julian calendar) present nearly every known failure mode in historical document analysis:
1. **Dense Multi-Column & Tiered Print Geometry:** Pages span 3 to 6 tightly ruled columns (`~235–400 px` column widths), often split horizontally into an upper news tier and a lower feuilleton tier (*podval*), interspersed with multi-column banners, dense classified advertising stacks, financial tables, and occasional blank PDF versos.
2. **Scan Skew, Warping & Variable Margins:** Archival scans from bound volumes exhibit `-1.15°` to `+0.30°` skew plus camera-curvature warp. Measured margins vary by `73 px` between pages (`109–182 px`), meaning naive `width / N` column splitting misaligns gutters by `35–108 px` (up to 25% of a neighboring column).
3. **Bilingual & Dual-Orthography Complexity:**
   - Four Russian dailies/party sheets (`N01`, `N02`, `N06`, `N07`) use pre-1918 Russian orthography (`ѣ`, `і`, `ѳ`, `ѵ`, word-final `ъ`, archaic `-аго/-яго`, `-ыя/-ія`, `ея`, `онѣ`, unassimilated `без-/из-/раз-/воз-` prefixes).
   - Three Ukrainian papers (`N03`, `N04`, `N05`) use period 1917 Kyiv Ukrainian vocabulary and morphology (*соціялістичний, кляса, катедра, инший, ріжний, сьвято, людности, в Київі, ґ*) mixed with embedded pre-1918 Russian telegraphic quotes, laws, and advertisements.
4. **Failure Modes of Standard OCR and Naive Whole-Page VLMs:** Classical OCR engines (`Tesseract`) suffer high character error rates on thin newsprint columns and archaic glyphs, while feeding an entire `1600×2400` or `1966×2967` broadsheet into a Vision-Language Model (VLM) in one pass causes silent line omissions, column-bleed across rules, token-cap truncation, and repetitive hallucination loops.

To resolve these problems without destructive edits, this project implements a **two-pass layout-aware VLM slicing pipeline**, **reconciled non-destructive curation across parallel diplomatic and modernized layers**, and a **49-page scan-linked PAGE XML / COCO Ground-Truth benchmark**.

---

## 2. End-to-End Architecture & Directory Map

```mermaid
flowchart LR
    S1["Stage 1: Acquisition\n(NBUV PDF & GPIB JPGs)"] --> S2["Stage 2: Pre-Processing & Slicing\n(Deskew, Gutter Voting, Sub-Slices, SQLite Cache)"]
    S2 --> S2V["VLM Diplomatic OCR\n(Gemini Flash Families)"]
    S2V --> S3["Stage 3: Cleaning & Modernization\n(Seam Stitching, Dedup, ru/uk Orthography Rules)"]
    S2V --> PR["Raw Pre-Reform Layer\n(original_texts_prereform/)"]
    S3 --> S4["Stage 4: Corpus Curation\n(IDs, Audit, 51-Page LLM Repair, Dedup)"]
    PR --> S4P["Pre-Reform Diplomatic XML/MD Layer\n(processed/prereform/, 99.1% Item-Linked)"]
    S4 --> XML["Unified Tier-1 XML / JSONL / MD / TSV\n(832 Issues, 57,573 Items)"]
    S4P --> XML
    XML --> S5["Stage 5: Tier-2 Benchmark\n(49 Stratified Pages, Diplomatic Crop-OCR,\nBrowser Visual Annotator, PAGE XML & COCO)"]
    S5 --> XML
    XML --> S6["Stage 6: Downstream Research\n(Sketch Engine Compiler, Index-Only Political Extractor)"]
```

### Workspace Layout

- `README.md` *(this file)* — Complete methodological & technical documentation.
- `pipeline_scripts/` — Clean, secret-scrubbed archive of all **53** scripts organized sequentially (`01_` through `06_`) plus `requirements.txt`:
  - `01_acquisition/` — Archival crawlers & image/PDF downloaders (`3` scripts).
  - `02_slicing_and_transcription/` — Visual cutline QA (`5` scripts), layout-aware column/tier slicers + VLM OCR pipelines (`7` scripts), surgical truncation patcher (`1` script), and Tesseract baseline (`1` script).
  - `03_cleaning_and_modernization/` — DeepSeek streaming cleaner & anomaly detector (`2` scripts), per-title Gemini/DeepSeek stitch-and-normalize cleaners (`8` scripts).
  - `04_corpus_curation_and_alignment/` — Tier-1 corpus builder, Stage A/B repair pipeline, and 832-issue pre-reform layer linker and reading-copy generator (`4` scripts).
  - `05_tier2_benchmark_and_annotator/` — Shared PAGE XML/COCO I/O & matching utilities, 49-page benchmark builder, diplomatic crop-OCR refresher, XML syncer, and interactive editor and evaluation tools (`17` scripts).
  - `06_downstream_extraction/` — Sketch Engine corpus compiler, LLM index-only political article extractor, Markdown word counter & file utilities (`5` scripts).
- `Scans and Transcription/` — Immutable raw inputs (`original_scans/`, `original_language/`, `original_texts_prereform/`) and all curated deliverables (`processed/`).

---

## 3. Newspaper Profiles & Corpus Composition (`N01`–`N07`)

All dates below follow the **Julian (Old Style)** calendar printed on Kyiv mastheads inside the core comparative window `1917-03-01` – `1917-11-01` (Gregorian `1917-03-14` – `1917-11-14`; `331` out-of-range issues outside this window exist in raw folders and are excluded from the standardized `832`-issue release).

| ID | Original Title | English / Translit | Lang | Political Affiliation | Cols | Scan Archive & Typ. Resolution | Stage-1 OCR Model | Stage-2 Cleaning Model | In-Scope Issues | Pages | Items | Words | Matched Scans |
|---|---|---|---|---|---:|---|---|---|---:|---:|---:|---:|---:|
| `N01` | **Кіевлянинъ** | *Kievlyanin* (The Kievan) | `ru` | Russian Nationalist / Monarchist-Conservative | 6 | NBUV PDF (`1600×2400`) | `gemini-3.8-flash` | `gemini-3.7-flash` | 195 | 826 | 15,543 | 2,758,078 | 46 |
| `N02` | **Кіевская Мысль** | *Kievskaya Mysl* (Kievan Thought) | `ru` | Liberal / Democratic-Progressive | 6 | NBUV / Local JPGs (`~1966×2466`) | `gemini-2.5-flash` | `deepseek-chat` (`KM_clean.py`) | 158 | 794 | 19,121 | 3,144,188 | 129 |
| `N03` | **Нова Рада** | *Nova Rada* (New Council) | `uk` | Ukrainian Liberal-Democratic (TUP / UPSF) | 5 | `historyrussia.org` JPGs (`1966×2848`) | `gemini-2.5-flash` | `gemini-3.7-flash` | 172 | 690 | 12,219 | 1,839,147 | 135 |
| `N04` | **Народня Воля** | *Narodnya Volya* (People's Will) | `uk` | Ukrainian Socialist-Revolutionary / Peasant Union | 4 | NBUV PDF (`1600×2400`) | `gemini-2.5-flash` | `gemini-2.5-flash` | 65 | 249 | 2,233 | 447,127 | 18 |
| `N05` | **Робітнича газета** | *Robitnycha Hazeta* (Workers' Gazette) | `uk` | Ukrainian Social-Democratic Labour Party (USDRP) | 4 | NBUV PDF (`1676×2400`) | `gemini-2.5-flash` | `gemini-3.7-flash` | 169 | 670 | 5,749 | 1,102,144 | 42 |
| `N06` | **Знамя труда** | *Znamya Truda* (Banner of Labour) | `ru` | RSDRP (United / Menshevik-dominated Kyiv Committee) | 4 | `historyrussia.org` JPGs (`1966×2874`) | `gemini-3.7-flash` | `gemini-3.7-flash` | 46 | 184 | 2,002 | 317,610 | 37 |
| `N07` | **Голос социал-демократа** | *Golos Sotsial-Demokrata* | `ru` | RSDRP(b) (Bolshevik Kyiv Committee) | 3 | `historyrussia.org` JPGs (`1966×2967`) | `gemini-2.5-flash` | `gemini-3.7-flash` | 27 | 106 | 706 | 123,055 | 20 |
| **Total** | | | | | | | | | **832** | **3,519** | **57,573** | **9,731,349** | **427** |

### Title-Specific Historical & Typographic Notes

- **`N01` Кіевлянинъ** (`1917-03-01` – `1917-10-31`): Edited by V. V. Shulgin. 6-column broadsheet printed in small `~16 px` line pitch / `~6.3 px` character width (`~38` chars/line). Pages routinely use horizontal rules to separate news above from a lower *podval* (feuilleton) tier; Page 1 combines a deep masthead with 2-column obituary/theatre ad blocks; occasional 6-page PDFs contain blank versos (ink edge density `0.009` vs. `0.19–0.27` on printed pages) and a final classifieds page.
- **`N02` Кіевская Мысль** (`1917-03-01` – `1917-10-30`): High-circulation liberal daily notable for publishing separate **Morning** and **Evening (`вечерний выпуск`)** editions in **41** issues (`Issue067`–`Issue242` window) with an independent evening issue-numbering sequence (which Tier-1 monotonicity validation tracks separately per `(title_id, edition_series)`). Also contains **69** duplicate raw pre-reform filenames without the `Issue_` prefix in `original_texts_prereform/02_Kievskaya mysl/` that are 100% byte-identical to their `Issue_` counterparts.
- **`N03` Нова Рада** (`1917-03-28` – `1917-10-29`): Leading Ukrainian daily of the Society of Ukrainian Progressives / UPSF. 5 columns separated by crisp vertical printer rules (`~1966×2848` px), dual Julian/Gregorian datelines, authentic 1917 Galician-Kyiv orthographic conventions (*инший, кляса, орґанізація*), and dense 5-column pages prone to hitting `6,144`-token output caps on long columns before Stage-2/4 recovery.
- **`N04` Народня Воля** (`1917-05-18` – `1917-11-01`): Agrarian socialist daily (`Peasant Union` / UPSR). 4-column `1600×2400` PDF scans (`~390 px` raw strip width, requiring `2.0×` LANCZOS upscaling before VLM OCR) with Page 1 full-width banners and Ukrainian body prose paired with Russian-orthography commercial notices. Includes `Issue000` (`1917-10-29`, unnumbered in original header, preserved as `issue_number=0`).
- **`N05` Робітнича газета** (`1917-03-30` – `1917-11-01`): Central organ of the USDRP (`V. Vynnychenko`, `S. Petliura`). 4-column `1676×2400` PDFs featuring numbered party resolutions (`1)`, `§`, `а)`) and financial donation ledgers (`Рахунки`) filled with dot leaders (`.........`) that triggered repetition loops under `temperature=0.0` before targeted patching. Includes undated `Issue005` (`kyiv1917-N05-1917XXXX-i005`).
- **`N06` Знамя труда** (`1917-03-16` – `1917-08-12`): Daily organ of the Kyiv RSDRP organization (verified directly from Issue 1 masthead as Menshevik-dominated `"объединенныхъ меньшевиковъ"`). Photographed archival paper sheets (`1966×2874` px) set against black scanner surrounds, exhibiting camera perspective warp across `2,860 px` vertical height.
- **`N07` Голос социал-демократа** (`1917-03-14` – `1917-08-03`): Kyiv Bolshevik committee paper (initially 3-column tabloid/small broadsheet, shifting between dense polemics and fund-raising appeals). Cleanest vertical whitespace gutters of all titles, enabling `3`-column full-height slicing without sub-splitting.
- **Auxiliary Simferopol Reference (`Crimea` 1918):** Three scripts originally developed alongside the Kyiv corpus (`transcription_Crimea.py`, `slice_preview_krym.py`, `Crimea_clean.py`) for Simferopol *Крымъ* (`1918`) are archived inside Stages `02` and `03` for codebase completeness; they include special `[Текст арабской вязью]` handling for Crimean Tatar Arabic-script masthead/ad lines.

---

## 4. Stage 1 — Archival Scan Acquisition (`01_acquisition/`)

All source scans originate from two public digital libraries and were harvested using polite, multithreaded, resumable Python downloaders:

### 4.1 National Library of Ukraine (IRBIS-NBV) PDF Downloader
- **Script:** [`pipeline_scripts/01_acquisition/download_irbis.py`](pipeline_scripts/01_acquisition/download_irbis.py)
- **Targets:** `N01` (*Кіевлянинъ*), `N04` (*Народня Воля*), `N05` (*Робітнича газета*), and early/supplementary `N02` PDFs.
- **Mechanism:**
  1. Queries `https://irbis-nbuv.gov.ua/cgi-bin/irbis_ir/cgiirbis_64.exe?...` collection catalog pages (decoding `windows-1251` HTML responses).
  2. Parses `doc_id` (8-digit zero-padded string from `S21STR`) and regex-extracts available issue numbers (`(?:doc_id|short_id)(?:%2F|/)(\d+)`).
  3. Downloads PDFs in parallel (`ThreadPoolExecutor`, default `6` workers, connection pooling + `max_retries=3`) via `https://irbis-nbuv.gov.ua/E_LIB/PDF/{doc_id}/{issue}.pdf`.
  4. Validates `%PDF` magic header bytes, streams in `128 KB` chunks to atomic `.part` temporary files before renaming, and skips existing valid PDFs (`>1 KB`).
- **Critical Down-Stream Design Choice:** Rather than re-rendering PDF pages to raster PNGs (which adds resampling blur), NBUV scripts later extract the **embedded raw JPEG stream byte-for-byte** via PyMuPDF (`page.get_images(full=True)` → `doc.extract_image(xref)`), falling back to `300 DPI` rendering only if a page contains multiple objects.

### 4.2 GPIB Historical Newspapers (`historyrussia.org`) High-Res Zoom Crawlers
- **Scripts:** [`download_nova_rada.py`](pipeline_scripts/01_acquisition/download_nova_rada.py) (`N03`), [`download_znamya_truda.py`](pipeline_scripts/01_acquisition/download_znamya_truda.py) (`N06`, `N07`)
- **Mechanism:**
  1. Traverses collection nodes (`/ru/nodes/67576-1917` for `N03`; `/ru/nodes/66589-1917` for `N06`/`N07`) across HTML pagination (`rel="next"` / `.pagination .next a` / Russian `"Далее"`).
  2. Parses issue URLs (`/ru/nodes/{node}-{issue_num}-{year}`) and inspects each issue viewer page with 4 fallback extractors (`"pages": [{"id": ...}]` JSON, `/pages/{id}/zooms/`, `data-page-id`, and partitioned `/system/pages/000/148/65` paths) to recover exact integer `page_id`s in page order.
  3. Pulls full-sheet high-resolution JPEGs directly from `/pages/{page_id}/zooms/{zoom}` starting at **`zoom=8`** (automatically cascading down `[9, 7, 6, 5, 4, 3]` on HTTP 404/non-image responses), checking `Referer` headers and validating file size (`>30–50 KB` temp download, skipping files `>200–300 KB` on resume).

---

## 5. Stage 2 — Geometric Pre-Processing, Slicing, VLM OCR & Repair (`02_slicing_and_transcription/`)

### 5.1 Why Equal Splitting Fails (Empirical Scan Calibration)
Empirical pixel telemetry recorded inside `transcribe_newspapers_znamya_truda.py` (`CALIBRATION_NOTES`) and `transcribe_kievlyanin.py` explains the evolution of the project's computer-vision pre-processing:
- On `1966×2860 px` `historyrussia.org` sheets, paper brightness sits at `183–202` (so a fixed `245` white cutoff classifies the entire yellowed sheet as ink — **Otsu adaptive thresholding** `_otsu()` is mandatory).
- Left paper margins shift by **`73 px`** (`109 px` to `182 px`) page-to-page due to bound-volume camera alignment, while column pitch stays steady at **`400–414 px`**. Splitting evenly by `W / 4` cuts `35–108 px` into adjacent columns.
- Photographed pages curve slightly as well as skew (`-1.15°` to `+0.30°`), causing a vertical printer's rule or gutter to smear out across whole-height ink projections (`0.146–0.199` flat average). Therefore, gutters must be voted locally over **horizontal slabs** (e.g. `8–10` slabs of `~270 px` height), snapping each interior cut to a **regular arithmetic column grid** (`GRID_TOLERANCE = 0.25`)!
- On `22–23 px` line pitch (`x-height ~8 px`) or `16 px` pitch (`N01`), VLM encoders silently downsample tall whole-column images (`2740 px` → `0.57×`), destroying fine pre-reform serifs (`ѣ` vs `е`, `і` vs `г`). Keeping slice long-edges under `1450 px` (or upscaling `1.5×–2.0×` for `1600×2400` PDFs) keeps native stroke legibility intact.

### 5.2 Visual Pre-Flight QA (`preview_slices*.py`)
Before spending API tokens on full runs, five offline QA scripts (`preview_slices.py`, `preview_slices_nova_rada.py`, `preview_slices_pdf_vola.py`, `preview_slices_rabochaya.py`, `slice_preview_krym.py`) render color-coded diagnostic overlays (`00_page_CUTLINES.jpg`):
- **Blue:** Paper content bounding box
- **Red:** Column boundary anchored directly on a printed black vertical rule
- **Orange:** Boundary placed by arithmetic column-grid interpolation (no rule detected — flag for eye check)
- **Magenta (`nova_rada`):** Boundary intentionally dropped (spanning two columns for wide ads/tables)
- **Lime / Cyan:** Inner `RULE_INSET` crop margins and horizontal header/footer seams

### 5.3 Four Progressive Slicing & VLM Transcription Designs

Across the corpus, scripts evolved through four successively more sophisticated layout architectures:

1. **Overlapping 6-Band Horizontal Slicing (`Part 1/6 .. 6/6`):**  
   Used to produce the initial `15–20%`-overlapped `N01` and `N02` raw transcripts archived in `original_texts_prereform/`. Fast to implement, but mixes all 6 columns within each strip (requiring heavy Stage-3 deduplication and reordering).
2. **Rule-Sharpness Deskew + Header Band + Vertical Column Sub-Slicing:**  
   Implemented in `transcribe_narodnaya_vola.py` (`N04`), `transcription_rabochaya.py` (`N05`), `trancribe_nova_rada.py` (`N03`), and `transcribe_golos_social_democrata_1917.py` (`N07`).
   - Deskews over `DESKEW_RANGE_DEG = ±2.0°` (`0.05°` step) by maximizing **column-rule sharpness** (`rule_sharpness()` — contrast of narrow vertical ink spikes) with a fallback to **row-projection periodicity** (`estimate_skew_text()`) when rules are faint.
   - Crops Page 1's top masthead/banner band (`HEADER_FRAC_FIRST = 0.20–0.28`) separately so vertical column cuts do not shred full-width titles.
   - Splits tall dense columns (especially `N03` *Нова Рада*) horizontally at blankest whitespace rows (`BLANK_ROW_FRACTION = 0.93`, window `200 px`) with **`SLICE_OVERLAP_PX = 160 px`** overlap whenever estimated char count exceeds `SPLIT_THRESHOLD_CHARS = 3500`.
3. **VLM Layout Probe + Dual-Pass Offset Slicing + Fuzzy Line Seam Stitching (`transcribe_newspapers_znamya_truda.py`):**  
   Runs a cheap downscaled (`1100 px`) layout probe per page to find exact vertical `body_band` boundaries, cuts each column with `SLICE_OVERLAP_PX = 160`, runs **two passes staggered by `SECOND_PASS_OFFSET_PX = 400`** (`gemini-3.7-flash`, `temperature=0.0`, thinking disabled), stitches slices via `stitch()` overlap matching, and logs `diff_report()` word-agreement scores directly as HTML comments (`<!-- pass agreement: 0.8611 -->`).
4. **Tier-Aware Recursive XY-Cut + Red-Box Ad Classifier + Cross-Column `¶` Reflow + Gemini Batch API (`transcribe_kievlyanin.py`):**  
   Built for 6-column tiered `N01`:
   - Uses one downscaled layout probe (`PROBE_PROMPT`) per page to capture horizontal *podval* breaks, sorts blocks via recursive **XY-cut (`_xy_cut`)**, splits multi-column blocks back to pixel gutters (`refine_block()`), and snaps edges (`snap_blocks()`, `GAP=30 px`).
   - Optionally runs a cheap red-numbered overlay ad-classification pass (`ADS_PROMPT`) to skip pure-ad blocks (`INCLUDE_ADS = False`) or drop final ad-only pages (`DROP_LAST_PAGES = 1`).
   - Instructs the OCR model to prefix indented paragraphs and bylines with a pilcrow (`¶`) and keep printed line breaks + trailing hyphens on final lines, enabling deterministic cross-slice stitching (`stitch_lines`), line reflow (`reflow`), and **cross-column / cross-tier / cross-page article continuation stitching** (`assemble_issue()`). Supports both async concurrency (`12` workers) and 50%-cheaper **Gemini Batch API** (`--batch-submit` / `--batch-collect`).

### 5.4 Reliability Engineering: SQLite Caching, Repetition Watchdogs & Surgical Patching

- **SHA-256 Deterministic Caching:** Every `Transcription_AI` script stores `(sha256(exact_jpeg_bytes, prompt_version, model_id)) -> raw_text, usage` in `.ocr_cache.sqlite`, allowing zero-cost resume after network drops or HTTP `429` rate limits.
- **Anti-Repetition & Truncation Recovery:** VLMs at `temperature=0.0` occasionally enter degenerate loops on long table dot-leaders (`.........`) or numbered lists (`4. Всі... 5. Всі...`). Scripts defend against this via:
  - Dynamic token caps scaled to physical column capacity (`OUTPUT_CAP_FACTOR = 4.0`, min `2048` in `transcribe_kievlyanin.py`)
  - Regex degeneracy detectors (`_RUN_SAME`, `_RUN_PATTERN`, `_CHATTER`, `sanitize_repetition`)
  - Automatic recursive **vertical halving** (`_split_vertically` / `_split_bytes` / `split_jpeg_vertically`) at blankest rows when output hits `max_output_tokens` or completeness watchdog falls below `COMPLETENESS_MIN_RATIO = 0.50` (`MIN_CHARS_TO_TRIGGER_WATCHDOG = 2800`).
- **Surgical Truncation Patcher ([`patch_truncated_rabochaya.py`](pipeline_scripts/02_slicing_and_transcription/patch_truncated_rabochaya.py)):** Scans finished `N05` `.md` files for `[TRUNCATED` sections, re-extracts *only* the failed `(page_num, col_idx)` from source PDFs using `RULE_MIN_INK=0.75` and `UPSCALE=2.0`, and re-transcribes with **`gemini-3.7-flash` at `temperature=0.2`** (non-zero temperature breaks deterministic dot-leader loops) without paying to re-run clean columns.

### 5.5 Stage-2 Configuration Parameters by Script

| Script | Model | Cols | Skew Correction | Gutter Detection | Vertical Cut Overlap | Upscale / Max Edge | Temp / Thinking | Max Out Tokens |
|---|---|---:|---|---|---|---|---|---|
| `transcribe_kievlyanin.py` | `gemini-3.8-flash` | 6 | Tile line-angle `±2.0°` | Band-voted + XY-cut + snap | `80 px` (`640 px` max slice H) | `2.0×` / `1400 px` | `None` / `low` | `8192` |
| `trancribe_nova_rada.py` | `gemini-2.5-flash` | 5 | Rule-sharpness `±2.0°` | Slab rules + grid (`0.85`, tol `0.25`) | `160 px` (`>3500` est. chars) | `1.5×` / `3072 px` | `0.2` / default | `6144` |
| `transcribe_narodnaya_vola.py` | `gemini-2.5-flash` | 4 | None (vertical cuts) | Min-ink gutters (`margin=4 px`) | Full-height col + header pass | `2.0×` / `1800 px` hdr | default | default |
| `transcription_rabochaya.py` | `gemini-2.5-flash` | 4 | None (rule-inset) | Rule-profile (`0.75`, inset `6 px`) | Full-height col + p1 top `28%` | `2.0×` | `0.0` (patch `0.2`) | `8192` |
| `transcribe_newspapers_znamya_truda.py` | `gemini-3.7-flash` | 4 | Row periodicity `±3.0°` | Band-voted gutters + layout probe | `160 px` + 2nd pass `400 px` | `1.0×` / `1450 px` | `0.0` / off | `16384` |
| `transcribe_golos_social_democrata_1917.py` | `gemini-2.5-flash` | 3 | None | White-space gutter minima | Full-height column strips | native | default | default |
| `transcription_Crimea.py` | `gemini-2.5-flash` | 6 | Rule-sharpness `±2.0°` | Slab rules (`0.35`, tol `0.25`) | `160 px` (`>2300 px` tall) | `3072 px` / `1600 px` | `0.0` / off | `2048` |

### 5.6 Verbatim Stage-1 OCR Prompts

<details>
<summary><strong>Prompt A — Ukrainian Period Column Prompt (`trancribe_nova_rada.py` & `transcribe_narodnaya_vola.py` / `transcription_rabochaya.py` pattern)</strong></summary>

```text
Transcribe this newspaper column slice from the 1917 Kyiv newspaper "Нова Рада".

Orthography — this is the most important rule:
- The paper is Ukrainian, printed in Kyiv in 1917. Keep the spelling exactly
  as printed, including period forms: кляса, соціялістичний, ріжний, инший,
  инакше, катедра, Народнього, сьвято, руський, оріентація, ґ.
- Keep doubled dating as printed ("2 квітня (апріля) 1917 р.").
- Some material — quoted documents, Russian paper titles, advertisements — is
  in pre-1918 RUSSIAN. Keep ѣ, і, ѳ, ѵ and word-final ъ there.
- Do NOT modernise, do NOT correct grammar, do NOT normalise anything.

Layout & rules:
1. Transcribe strictly top to bottom, every visible word. Never summarise.
   IMPORTANT: Ensure you transcribe all the way to the very bottom of the image. Do NOT omit or stop before the final lines at the bottom edge.
2. The strip was cut between the printed column rules. Ignore slivers of the
   neighbouring column along the left and right edges.
3. Skip anything cut off mid-letter at the very top.
4. Rejoin words hyphenated across line breaks.
5. Mark article titles with ## and subheadings with ###. Keep datelines,
   by-lines and signatures on their own lines.
6. ANTI-REPETITION (CRITICAL):
   - In numbered lists, transcribe ONLY the items that actually exist in the image.
   - NEVER invent or repeat identical items (e.g. repeating "4. Всі школи...", "5. Всі школи...").
   - If a list finishes on the page, move immediately to the next article or stop.
7. DIVIDERS & REPETITIONS:
   - For a horizontal rule between articles, output a single '---' on its own line.
   - NEVER output long runs of repeating dashes, dots, underscores or symbols.
   - For tabular leader dots use at most three dots '...'.
8. If text is damaged or unreadable, use [нрзб]. Library stamps and
   handwritten marginalia are not part of the text — skip them.
9. Return ONLY the transcribed text.
```
</details>

<details>
<summary><strong>Prompt B — Diplomatic Pre-1918 Russian Column Prompt (`transcribe_newspapers_znamya_truda.py` / `transcribe_golos_social_democrata_1917.py`)</strong></summary>

```text
Transcribe this slice of a 1917 Russian newspaper page.

This slice is {block}, part {part}. It is a single narrow column of body type, or a full-width header/footer band, cut at a blank line so no line of text should be bisected.

Rules:
1. Transcribe every visible character. Never summarise, never continue past what is printed, never repeat a line.
2. Preserve pre-1918 orthography exactly as set: ѣ, і, ѳ, ѵ, and word-final ъ. Do not modernise spelling.
3. Rejoin words that the printer broke across a line with a hyphen.
4. Mark a heading with ## and keep the printed capitalisation.
5. Where the paper is torn, stained or the type is broken, write [нрзб] for the illegible span. Do not guess at it.
6. If the slice begins or ends mid-sentence, that is expected — transcribe only what is visible and stop.
7. Output the transcription only. No commentary, no code fences.
```
</details>

<details>
<summary><strong>Prompt C — Layout Probe, Red-Box Ad Classifier & Pilcrow Reflow Transcription (`transcribe_kievlyanin.py`)</strong></summary>

```text
[PROBE_PROMPT]
This is one full page of the Kiev daily newspaper «Киевлянин» (1917), a 6-column broadsheet. Do NOT transcribe it. Describe its layout as JSON:
{"blank": <bool>, "date": "<issue date as printed, e.g. 1 марта 1917, or null>", "blocks": [{"box_2d": [ymin, xmin, ymax, xmax], "kind": "<kind>"}, ...]}
kind is one of: masthead, running_head, headline, text, ad, table, imprint, illustration.
- Make blocks as LARGE as possible. A "text" block is ONE column of running text... Do NOT start a new block at each article or heading inside a column.
- Pages are often split into tiers by a full-width horizontal rule (e.g. a feuilleton under the line). Read every column of the upper tier left to right, then every column of the lower tier left to right.

[ADS_PROMPT]
This is a page of the Kiev newspaper «Киевлянин» (1917). Red numbered boxes mark blocks of the page. Which boxes contain ONLY advertising? ... Official announcements, appeals (воззвания), obituaries, letters, editorial notices are NOT advertising. Answer as JSON only: {"ads": [<box numbers>]}

[TRANSCRIBE_PROMPT excerpt]
Orthography — change spelling only, never words, grammar, word order or style:
- ѣ→е, і→и, ѳ→ф, ѵ→и; drop word-final ъ (keep ъ inside words: объявление, съезд).
- -аго/-яго → -ого/-его; -ыя/-ія → -ые/-ие; ея → её; онѣ → они; одне → одни; без-/воз-/из-/раз-/чрез- before voiceless.
Layout:
- One printed line = one output line. Keep printed line breaks.
- Start every paragraph-initial (indented) line with the character ¶ followed by a space.
- Article headings: "### ". Sub-headings/datelines: "#### ".
```
</details>

---

## 6. Stage 3 — Slice Stitching, Seam Deduplication & Orthography Normalization (`03_cleaning_and_modernization/`)

Raw Stage-1 Markdown files retain technical slice dividers (`### --- Part 1/6 ---`, `### Column 1 (part 1)`, `[Колонка 2]`), `2–5` duplicated overlap lines across horizontal or vertical cut seams, torn cross-column sentences, and raw pre-reform glyphs. Stage 3 runs page-by-page reconciliation to turn raw slices into coherent reading-order documents (`original_language/N01..N07/`).

### 6.1 Dual-Engine Cleaning Architecture (DeepSeek + Gemini)
- **DeepSeek Production Cleaners ([`clean_newspaper.py`](pipeline_scripts/03_cleaning_and_modernization/clean_newspaper.py), [`KM_clean.py`](pipeline_scripts/03_cleaning_and_modernization/KM_clean.py), [`find_damaged.py`](pipeline_scripts/03_cleaning_and_modernization/find_damaged.py)):**
  1. **Deterministic Pre-Strip:** Regex-strips slice markers, English/Russian column tags, and model chatter (`COMPILED_ARTIFACTS`) before sending tokens to the LLM.
  2. **Streaming Continuation Loop (`MAX_CONTINUATIONS = 3..6`, `MAX_OUT_TOKENS = 8192`):** Detects `finish_reason == "length"` on dense 6-column pages and re-prompts with `CONTINUE_INSTRUCTION`, automatically preventing silent page truncation, checking `is_restart()`, and stitching seam overlaps (`join_continuation()`).
  3. **Conservative OCR Conflict Tagging:** When overlapping slices disagree on a number or surname (`№ 770` vs `№ 710`), instructs the model to preserve the earlier variant and annotate `<!-- разночтение: 710 -->` instead of guessing.
  4. **Deterministic Post-Clean + Automated Audit (`audit()`):** Runs safety-net regex modernization (`YO_ROOTS` closed list of roots genuinely taking `ё` under pre-reform `ѣ`, `VOICELESS` prefix assimilation, `AGO_KEEP` exceptions like *благо/Чикаго*) plus an automated hallucination/omission auditor using 5-character word stems, n-grams, dropped-number checks, and summarization-phrase regexes (`SUMMARISATION_PHRASES`).
  - *Checkpoint Collision Recovery (`find_damaged.py`):* Discovered and repaired cases where repeated page headers caused a JSON checkpoint dictionary collision, pruning only affected pages so re-cleaning only re-pays for damaged pages.
- **Gemini Asynchronous Page Cleaners (`kievlyanin_clean.py`, `nova_rada_clean.py`, `narodnaya_volya_clean.py`, `rabochaya_clean.py`, `znamya_truda_clean.py`, `golos_social_democrata_clean.py`):**
  - Run `gemini-3.7-flash` (`N01, N03, N05, N06, N07`) or `gemini-2.5-flash` (`N04`) up to `16,384` output tokens (`temperature=0.1`, `thinking_budget=0`), stripping Stage-1 `<details>` diff blocks cleanly and separating articles with `---`.

### 6.2 Contrasting Orthography Policies (Russian vs. 1917 Ukrainian)
A central methodological distinction separates Russian and Ukrainian newspapers:
- **Russian Papers (`N01, N02, N06, N07` → `modernized_ru`):** Full 1918 Orthographic Reform normalization (`ѣ→е`, `і→и`, `ѳ→ф`, `ѵ→и`, drop word-final `ъ` while keeping medial `ъ` in *съезд/объявление*, prefix assimilation `з→с` before `к,п,т,ф,х,ц,ч,ш,щ`, endings `-аго/-яго→-ого/-его`, `-ыя/-ія→-ые/-ие`, pronouns `ея→её`, `онѣ→они`, `однѣ→одни`), preserving all proper nouns, prices, dates, and non-Russian quotes verbatim.
- **Ukrainian Papers (`N03, N04, N05` → `period_1917_uk_normalized_glyphs`):** **Orthographic glyph cleaning ONLY — strict preservation of 1917 lexicon and grammar.**
  - Inside Ukrainian prose: `ѣ→і` (*хлѣбъ→хліб*, *дѣло→діло*, *вѣра→віра*), drop word-final `ъ` (*вінъ→він*), medial `ъ→'` (*зъїзд→з'їзд*), `ѳ→ф` (*Ѳедір→Федір*).
  - Inside embedded Russian telegrams, decrees, or ads: apply Russian mapping (`ѣ→е`, `і→и`, `ѳ→ф`, drop final `ъ`).
  - **Forbidden:** Translating or modernizing 1917 Ukrainian forms into Soviet/21st-century standard Ukrainian (*кляса, соціялістичний, катедра, инший, ріжний, людности, сьвято, в Київі, ґ* remain untouched).

### 6.3 Verbatim Stage-2 Cleaning Prompts

<details>
<summary><strong>Prompt D — DeepSeek Russian Reconciliation Prompt (`KM_clean.py` / `clean_newspaper.py`)</strong></summary>

```text
Вы — текстолог, восстанавливающий цельный текст газетной страницы 1917 года из перекрывающихся OCR-срезов.

ЗАДАЧА (ровно три операции, ничего сверх них):
1. СШИВКА. Соединить разорванные предложения, абзацы, статьи, списки и таблицы в связный текст. Порядок материалов — как в источнике.
2. ДЕДУПЛИКАЦИЯ. Срезы (Part 1-6) перекрываются, поэтому фрагменты повторяются. Каждая статья, заметка, объявление, строка таблицы должны встречаться ровно один раз.
   ВАЖНО: перекрытие составляет лишь около 15-20% текста... Удаляйте только дословные повторы.
   КОНФЛИКТЫ OCR: один и тот же фрагмент в разных срезах может быть распознан по-разному (напр. «№ 770» и «№ 710»). Возьмите вариант из более раннего среза и добавьте сразу после него пометку `<!-- разночтение: 710 -->`.
3. ОРФОГРАФИЯ. Дореформенная → современная:
   ѣ → е (ё только в закрытом списке: звёзды, гнёзда, сёдла, издёвка, надёванный, зёвывать, обрёл, приобрёл, цвёл, расцвёл);
   і, ѵ → и; ѳ → ф; убрать «ъ» на конце слов; ер внутри слова (объ-, съ-) сохранить;
   без-/бес-, воз-/вос-, из-/ис-, раз-/рас- — по современным нормам;
   -аго/-яго → -ого/-его; -ыя/-ія → -ые/-ие; ея → её; онѣ → они; однѣ → одни; -ыя/-ія → -ия (Россія → Россия).
ЗАПРЕЩЕНО: Сокращать, обобщать, «сворачивать» списки... Добавлять факты... Исправлять фактические ошибки...
```
</details>

<details>
<summary><strong>Prompt E — Gemini 1917 Ukrainian Reconciliation Prompt (`nova_rada_clean.py` / `rabochaya_clean.py`)</strong></summary>

```text
You are an expert historian, archivist, and editor of 1917 Ukrainian revolutionary newspapers.
Your task is to STITCH the text into a clean, coherent reading flow and REMOVE ARCHAIC LETTERS while STRICTLY preserving authentic 1917 Ukrainian vocabulary and period grammar.

1. RECONSTRUCTION & READING FLOW:
   - Multi-part slice deduplication (Columns with part 1/2 had 2-5 duplicated lines -> deduplicate seamlessly).
   - Join sentences/paragraphs split across column borders; remove stray running heads & shredded masthead snippets.
   - Remove all structural tags ('### Header', '### Column 1 (part 1)', '[TRUNCATED]', etc.); separate articles with '---'.
2. ORTHOGRAPHY (REMOVE PRE-REFORM LETTERS ONLY — DO NOT MODERNIZE VOCABULARY):
   - IN UKRAINIAN TEXT: 'ѣ' -> 'і', drop silent word-final 'ъ', medial 'ъ' -> apostrophe ('зъїзд' -> 'з'їзд'), 'ѳ' -> 'ф'.
   - IN PRE-1918 RUSSIAN TEXT (quotes, telegrams, ads): ѣ -> е, і -> и, ѳ -> ф, drop word-final ъ.
   - STRICT PRESERVATION: DO NOT modernize vocabulary or grammar! KEEP 'соціялістичний', 'орґанізація', 'кляса', 'катедра', 'анексія', 'инший', 'ріжний', 'перемирря', 'сьвято', 'людности', 'на Вкраїні', 'в Київі', 'декабря', 'салдацький', 'ґ'.
```
</details>

---

## 7. Stage 4 — Persistent Standardization, Quality Repairs & Diplomatic Alignment (`04_corpus_curation_and_alignment/`)

Once all 7 titles were cleaned, Stage 4 enforces archival FAIR standards (**Findable, Accessible, Interoperable, Reusable**), eliminates all Stage-3 residual defects, and connects the raw diplomatic transcriptions into a dual-orthography release — **without modifying any file in `original_language/`, `original_scans/`, or `original_texts_prereform/`**.

### 7.1 Persistent Identifier Grammar & Metadata Schema ([`build_tier1_corpus.py`](pipeline_scripts/04_corpus_curation_and_alignment/build_tier1_corpus.py))
- Filters the `1,163` total source files down to the **`832`** issues inside `1917-03-01` – `1917-11-01` (Julian) plus undated `N05_1917-XX-XX_Issue005.md`.
- Assigns deterministic hierarchical IDs across Markdown (YAML frontmatter + HTML anchors), XML (`<doc><page><item>`), JSONL, and TSV:
  - **Issue ID:** `kyiv1917-{title_id}-{YYYYMMDD}-i{issue_number:03d}` (e.g., `kyiv1917-N01-19170418-i096`)
  - **Page ID:** `{issue_id}-p{page_number:02d}`
  - **Item ID:** `{page_id}-a{item_seq:03d}`
  - **Slice / Region IDs:** `{page_id}-s{slice_seq:03d}` (diplomatic slices), `{page_id}-r{reg_seq:03d}` (layout regions)
- Segments pages using bilingual (`ru`/`uk`) item-type heuristics into `7` content genres across **57,573** items: `article` (`37,331`, `64.8%`), `telegram` (`12,775`, `22.2%`), `advertisement` (`4,481`, `7.8%`), `masthead` (`1,009`, `1.8%`), `chronicle` (`792`, `1.4%`), `obituary` (`647`, `1.1%`), `service` (`538`, `0.9%`).
- Performs edition-aware date-monotonicity checks grouped by `(title_id, edition_series)` (eliminating false positives on `N02`'s separate evening numbering series).

### 7.2 Two-Stage Quality Audit & Non-Destructive Repair ([`repair_corpus_issues.py`](pipeline_scripts/04_corpus_curation_and_alignment/repair_corpus_issues.py))
Initial Tier-1 diagnostics flagged `31` `needs_reclean` issues (`51` `[ERROR: Failed to clean ...]` pages), `1,666` residual pre-reform glyphs, `4` stray slice headers, and `109` issues containing duplicated blocks. All repairs were written non-destructively to `processed/repaired_sources/` and logged:
- **Stage A (LLM Repair):** Re-cleaned all `51` failed pages (`N01` i116 p3, i118 p2; `N03` i084–i095 all 48 pages, i143 p2) via `gemini-3.7-flash` (`32,768` max output tokens) using the exact title-appropriate prompts, achieving length ratios `0.72–1.00` with `0` warnings (`diagnostics/repair_log.tsv`).
- **Stage B (Deterministic Cleanup & Dedup):** Stripped the `4` remaining slice headers (`N02` i208), deterministically normalized all `1,666` residual pre-reform characters (empirical inspection confirmed residual `ѣ` in `N03`–`N05` belonged to embedded Russian quotes/headers, allowing deterministic `ѣ→е`, `ѳ→ф`, `ѵ→и`, and word-final `ъ` removal while keeping medial `ъ` and Ukrainian `і`), and removed **`1,646`** verbatim repeated paragraphs (`≥200` chars) / multi-block runs (`≥2` blocks totaling `≥250` chars) (`diagnostics/dedup_log.tsv`).
- **Final Tier-1 Verified State:** **`pass` = `807`**, **`warn` = `25`** (date, issue-number or low-word-count notices), **`needs_reclean` = `0`**, `error_marker_count = 0`, `trunc_marker_count = 0`, `slice_artifact_count = 0`, `pre_reform_char_count = 0`, `dup_blocks = 0`. All `832` XML files parse via `ET.parse`, `57,573` JSONL lines match `items.tsv`, and `0` local path or API key leaks remain.

### 7.3 Parallel Diplomatic Pre-Reform Layer (`832` Issues, [`build_prereform_layer.py`](pipeline_scripts/04_corpus_curation_and_alignment/build_prereform_layer.py))
Curates the raw Stage-1 transcripts (`original_texts_prereform/`, `1,232` files) into a clean, cross-linked diplomatic corpus under `processed/prereform/`:
- Matches **832 / 832 (100%)** in-scope issues (`3,519` pages, `24,079` slices), automatically skipping the `69` unprefixed `N02` byte-identical duplicate files and stripping all local machine paths (`leaks = 0`).
- The raw diplomatic records include 48 service failures across four issues and 119 cut markers. See [reading copy and page inventory](Scans%20and%20Transcription/processed/prereform/reading_v2/README.md) for status flags and conservative overlap handling.
- Cross-links slices to modernized Tier-1 `<item>` IDs via **symmetric orthography-normalized containment** (both item-in-slice and slice-in-long-item word + 3-gram shingle overlap), achieving **`57,060 / 57,573` (99.1%)** item-level slice linkage (remaining `513` consist of `230` ≤5-word page-number/running-header fragments, mixed multi-classified wide strips in `N01`, and the `4` API-error issues). Links every `<page>` in `processed/xml/` via `prereform_ref="..."`.

---

## 8. Stage 5 — Tier-2 49-Page Ground-Truth Benchmark & Browser Annotator (`05_tier2_benchmark_and_annotator/`)

Stage 5 evaluates the diplomatic layer against human-reviewed references. The modernized layer has separate diagnostics. Use [version 2 scores](Scans%20and%20Transcription/processed/tier2_benchmark/evaluation_v2/tier2d_evaluation_report.md). The preliminary overview, Word memo, original evaluation and earlier audit describe previous snapshots.

### 8.1 Stratified Benchmark Design ([`build_tier2_benchmark.py`](pipeline_scripts/05_tier2_benchmark_and_annotator/build_tier2_benchmark.py))
- **Selection.** 49 pages from 42 issues, seven pages per title, with one consecutive pair per title. Of 427 original path matches, 416 issues have at least one page locator. The dated pass filter and page constraints narrow the selection further. The final 818 regions comprise 763 editorial boxes and 55 ad boxes. Scoring v2 counts 117,742 tokens and 866,614 characters in editorial boxes.
- **Pre-Annotation Pipeline (v2 → Diplomatic Refresh, [`refresh_tier2_diplomatic.py`](pipeline_scripts/05_tier2_benchmark_and_annotator/refresh_tier2_diplomatic.py)):**
  1. Stages native-resolution JPEGs (`1600×2400`–`1966×2967` px) without downscaling.
  2. Runs ad-grouped layout detection (`LAYOUT_PROMPT_V2`) classifying boxes into `8` categories: `article`, `masthead`, `telegram`, `advertisement`, `obituary`, `chronicle`, `service`, `illustration`.
  3. Uses diplomatic crop transcription as a draft. The crop cache identifies gemini-3.7-flash. Reviewers check layout and text. Version 2 removes Markdown table delimiters at scoring time. Original PAGE XML stays frozen.
  4. Links reviewed regions to normalized items by text similarity. After cleanup 698 of 763 editorial boxes have links. This measures coverage. Correctness requires further verification.
  5. Writes bidirectional `<diplomatic_text>` children and `regions`/`bbox`/`continuation`/`article_group_id` attributes back into `processed/xml/` and `aligned_items_modern_vs_prereform.tsv` via [`sync_regions_to_xml.py`](pipeline_scripts/05_tier2_benchmark_and_annotator/sync_regions_to_xml.py).

### 8.2 Browser Visual Layout & Text Editor ([`run_annotator.py`](pipeline_scripts/05_tier2_benchmark_and_annotator/run_annotator.py))
Zero-install Python `ThreadingHTTPServer` + HTML5 HiDPI Canvas editor serving on `http://127.0.0.1:8765`:
- **Precision Visual Workspace:** HiDPI (`window.devicePixelRatio`) sharp rendering, `Fit`, native `1:1`, and `Ctrl+Mousewheel` zoom up to `3.5×`; interactive `220 px`-tall scrollable native-resolution crop viewer (`#cropWrap`).
- **Box Operations:** Draw (`N`), drag/resize 8 handles, `Shift+Click` multi-select + **`Merge Selected (M)`** + **`Merge as Ads`**, `↑ Order` / `↓ Order`, `Delete (Del)`.
- **VLM & Matching Tools:** **`OCR This Box`** (`POST /api/ocr_box`), **`OCR All Boxes`** (skips `advertisement`/`illustration`, runs 8 threads in parallel), and offline **`Auto-Match IDs`** (`POST /api/match_items`).
- **Diplomatic Proofreading Aids:** 1-click **Archaic Character Toolbar** (`ѣ Ѣ і І ѳ Ѳ ѵ Ѵ ъ Ъ ї є ґ «» „“ — [нрзб]`) inserting at cursor without focus loss, plus non-destructive toggle drawers (**`Compare Modern XML`** and **`Raw Pre-Reform Page`** via `/api/prereform_page/<page_id>`).
- **Atomic Standardized Exports:** Every `Save Page (Ctrl+S)` or **`✓ Verify & Next`** atomically regenerates **PAGE XML (2019-07-15)**, visual previews, `sample_manifest.tsv`, `regions.tsv`, `coco_layout.json`, and updates `<item>`/`<diplomatic_text>` in `processed/xml/`.

### 8.3 Standardized Annotation Protocol
1. **Strict Orthographic Fidelity:** Tier-2 `<Unicode>` text records exact **diplomatic** orthography as printed on the scan (never modernized), because scoring literal OCR against modernized GT creates false character errors while diplomatic → normalized mapping is deterministic one-way.
2. **Commercial Advertisements:** Contiguous ad blocks/columns are boxed as **grouped `advertisement` regions (layout-only; `item_id` optional, text omitted)** so composition IoU/area is measured cleanly without wasting human effort proofreading repetitive classifieds.
3. **Telegrams vs. Chronicles:** Titled/datelined telegrams keeping distinct Tier-1 `item_id`s remain individual boxes; untitled bulleted chronicle rubrics (`Мѣстныя извѣстія`) sharing one umbrella `item_id` are merged **per column (`1` box per column)** with `Part Index = 1, 2, 3...` — never merged across columns.
4. **Cross-Page Continuations vs. Column Wraps:** `Part Index` tracks same-page multi-column splits; `Continuation Status` (`standalone`, `starts_here`, `continues_from_prev`, `continues_to_next`, `middle_part`) + `Cross-Page Group ID` are reserved strictly for **cross-page breaks**.
5. **Skewed Bound-Volume Scans:** Axis-aligned bounding boxes (AABBs) must enclose 100% of their own column's printed letters even if slight camera tilt causes edge grazing along column rules; if severe skew pulls neighbor words inside the box, split the column into two half-height boxes (`Part Index = 1, 2`) or trim the stray fragment in `Ground-Truth Text`.
6. **Genuine Tier-1 Omissions:** Articles omitted by Tier-1 remain **`(unlinked)`** with verified scan text so Tier-2D accurately quantifies pipeline omission rates.

### 8.4 Completed Diplomatic Evaluation (v2) & Independent Blind Audit (2026-12-21)
- **Six-System Diplomatic Benchmark (`evaluation_v2/tier2d_evaluation_report.md`):** Evaluated offline across all `763` verified editorial boxes (`117,742` tokens, `866,614` chars; `55` ad boxes excluded/masked):
  - **Pipeline Stage-1 Slices:** **`7.62%`** local 250-char CER (`7.89%` corpus word-weighted; `1.57%` median box CER; `69.7%` boxes ≤5%), `13.26%` WER, `92.56%` page BoW recall, `60.50%` strict sequential page CER, `23.40%` uncovered output. On the three 5–6-column broadsheets (`N01–N03`, `79.6%` of corpus words), Stage-1 outperforms both Title-Matched whole-page VLMs (`N02`: `11.28%` vs. `36.84%`; `N03`: `8.67%` vs. `25.85%`; `N01`: `7.01%` vs. `13.08%`) and uniform `gemini-3.7-flash` (`20.63%`, `11.61%`, `11.70%`).
  - **Whole-Page `gemini-3.7-flash`:** `9.96%` local CER (`12.44%` word-weighted), `18.11%` WER, `13.00%` strict sequential page CER, `88.11%` BoW recall, `2.07%` uncovered (wins on `37/49` pages by local edit count, led by compact 3–4-column titles `N04–N07`).
  - **Whole-Page Title-Matched (`N01:3.8`, `N06:3.7`, else `2.5`):** `17.56%` local CER (`15.09%` local 250-char CER on the 47-page subset excluding two `N02` greedy-loop pages resampled at `temperature=0.25`, `max_output_tokens=16384`), `29.66%` WER, `24.99%` sequential CER.
  - **Paired Issue-Cluster Bootstrap CIs (`10,000` replicates, `42` issues, `output/review_checks.py`):** Stage-1 local CER vs. Title-Matched = `−9.94 pp` (`95% CI: −14.77 to −4.80`); vs. Full-Page Tesseract = `−32.66 pp` (`−40.10 to −25.33`); vs. Uniform `3.7-flash` = `−2.34 pp` (`−5.70 to +0.93`, crossing zero overall).
  - **Whole-Page Uniform `gemini-2.5-flash`:** `19.21%` local CER, `33.28%` WER, `26.49%` sequential CER.
  - **Tesseract 5 (`orus`/`ukr+orus`):** `13.67%` CER / `47.42%` WER on oracle human boxes (`2×`, `--psm 6`); `40.28%` CER / `66.71%` WER full-page (`--psm 1`).
- **Phase 3 Independent Blind Audit (`phase3_blind_check/phase3_adjudications_final_20261221.json`, `SHA-256: 35c0ebec...`):** An independent second annotator transcribed `35` whole boxes (`5` per title, `SEED=1917`, cryptographically locked before viewing the reference) from the `238`-box eligible frame (`15–95`-token non-masthead `text_unchanged` boxes; `95,010` chars, `12,387` tokens). Adjudication of all `163/163` differing word spans (`96` blind slips, `55` pre-fill errors, `12` ambiguous print, `0` custom; `1` exact match) yields:
  - **Weighted Residual Pre-Fill Error (retain ambiguous print):** **`1.742%` CER** (`95% CI: 0.335%–3.618%`; pooled `3.105%`) and **`3.655%` WER** (`95% CI: 1.963%–5.680%`). Adopting ambiguous blind readings yields `1.775%` CER / `4.160%` WER.
  - **Sample `#28` Boundary-Shift Diagnostic (`N07-i001-p01-r006`):** One box expanded vertically by `+248 px` (`457 → 705 px`) after pre-fill without re-OCR contributed `357/437` (`81.7%`) character edits; across the other `34/35` boxes, weighted residual CER is **`0.473%`** (`80/13,408` chars) and WER is **`2.631%`**. Blind annotator typing slips averaged `0.878%` weighted CER (`4.448%` WER).
- **Tier-1 reading layer.** The frozen [decisions](output/tier1_human_audit_decisions_final_20261221.json) (SHA-256 prefix `B907DDEF`) contain 115/140 checks without recorded flags (63/70 region to item, 52/70 item to scan). The [original report](output/tier1_human_audit_report.md) records 20 segmentation and 19 reading-order flags, four omissions and one addition. Of 117 linked records, 93 were judged exact and 24 partial. A [targeted recheck](output/phase6/Review.md) identified content discrepancies in unlinked items. Interpret the figures as initial review decisions pending adjudication.

---

## 9. Stage 6 — Downstream Corpus Compilation & Political Extraction (`06_downstream_extraction/`)

- **Sketch Engine Corpus Compiler ([`process_sketch.py`](pipeline_scripts/06_downstream_extraction/process_sketch.py)):** Converts cleaned Markdown into Sketch Engine vertical/XML files (`<doc><page><article type="text|ad|obituary|service">`), builds a corpus-wide **frequency hyphenation lexicon** (`build_hyphen_lexicon`) to distinguish true hyphenated compounds from line-break word wraps, checks Julian weekday consistency, applies heuristic Russian genre classifiers (`AD_WORDS`, `OBIT_RE`, `CLASSIFIED_HEAD_RE`, `NEWS_RE`, `SERVICE_RE`), and supports manual `--issue-overrides` and `--type-overrides`.
- **Index-Only Political Article Extractor ([`extract_political.py`](pipeline_scripts/06_downstream_extraction/extract_political.py)):** Implements an index-only verbatim extraction architecture for `N01`–`N03` political history research:
  1. Parses each issue into numbered lines `[n] text` (`=== PAGE k ===` markers) and feeds `gemini-4-hydrogen` (supporting `gemini-3.8-flash` / `gemini-4-neon`) paper-specific **KEEP / DROP rules** (`PAPER_RULES` for `N01`, `N02`, `N03` + `GENERAL_RULES`).
  2. The model **never generates text** — it returns only JSON block-range plans (`"57-80, 95-101"`), keep/drop decisions (`political` vs `duplicate`/`ad`/etc.), and `borderline` flags.
  3. Python deterministically reassembles kept articles verbatim from source blocks, rejoining hyphenated wraps (`TAIL_HYPHEN_RE` + corpus frequency check) and column-edge ellipsis breaks (`з певні...` + `стю` → `з певністю`), removes duplicate blocks (`DupIndex` shingle index), and exports `.md`, `.jsonl`, and an auditable decision `.csv`.
- **Utilities ([`mdwc.py`](pipeline_scripts/06_downstream_extraction/mdwc.py), [`combine_md_files.py`](pipeline_scripts/06_downstream_extraction/combine_md_files.py), [`extract_md_files.py`](pipeline_scripts/06_downstream_extraction/extract_md_files.py)):** Syntax-aware Markdown word counter (stripping YAML frontmatter, fences, links, ATX hashes) and batch file collectors.

---

## 10. Reproducibility & Execution Quick-Start

### Setup & Secrets
Never hardcode credentials in source files. Install dependencies from `pipeline_scripts/requirements.txt` and configure environment variables:

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r .\pipeline_scripts\requirements.txt

$env:GEMINI_API_KEY   = "YOUR_GEMINI_API_KEY"
$env:DEEPSEEK_API_KEY = "YOUR_DEEPSEEK_API_KEY"
```

### Canonical Stage-by-Stage Commands (Example Paths)

```powershell
# Stage 1 — Download NBUV PDFs & historyrussia.org high-res JPGs
python .\pipeline_scripts\01_acquisition\download_irbis.py "<NBUV_COLLECTION_URL>" -o ".\data\scans"
python .\pipeline_scripts\01_acquisition\download_nova_rada.py --output ".\data\scans\Nova_rada_1917"

# Stage 2 — Verify cutlines offline, then run cached VLM transcription
python .\pipeline_scripts\02_slicing_and_transcription\preview_slices_nova_rada.py
python .\pipeline_scripts\02_slicing_and_transcription\trancribe_nova_rada.py

# Stage 3 — Stitch seams & normalize orthography
python .\pipeline_scripts\03_cleaning_and_modernization\clean_newspaper.py -i ".\data\raw_md" -o ".\data\cleaned" --dry-run
python .\pipeline_scripts\03_cleaning_and_modernization\nova_rada_clean.py

# Stage 4 — Repair anomalies, curate Tier-1 corpus, and link 832-issue pre-reform layer
python .\pipeline_scripts\04_corpus_curation_and_alignment\repair_corpus_issues.py
python .\pipeline_scripts\04_corpus_curation_and_alignment\build_tier1_corpus.py --overlay ".\Scans and Transcription\processed\repaired_sources"
python .\pipeline_scripts\04_corpus_curation_and_alignment\build_prereform_layer.py

# Stage 5 — Launch interactive Tier-2 Ground-Truth Annotator & sync verified boxes to Tier-1 XML
python .\pipeline_scripts\05_tier2_benchmark_and_annotator\run_annotator.py --bench ".\Scans and Transcription\processed\tier2_benchmark" --processed ".\Scans and Transcription\processed" --open
python .\pipeline_scripts\05_tier2_benchmark_and_annotator\sync_regions_to_xml.py --only-verified

# Stage 6 — Downstream Sketch Engine export & index-only political extraction
python .\pipeline_scripts\06_downstream_extraction\process_sketch.py ".\Scans and Transcription\processed\markdown" -o ".\data\sketch_out"
python .\pipeline_scripts\06_downstream_extraction\extract_political.py --limit 3
```

## Release candidate and genre fields

Helium classified 57,573 normalized items. The candidate copy retains the original type, adds both explicit genre fields and records mixed, boundary and uncertain separately. Original working texts and frozen decisions remain unchanged. Linked-region agreement was 553/708 (78.1%) against 446/708 (63.0%) for rules. Chronicle precision was 35.4%. The 115/140 initially unflagged reading-layer checks remain the historical audit result. The separate 16-case inspection identified additional discrepancies. No deposit has been published.
