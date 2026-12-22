# From Scan to Searchable Text: Preparing a Bilingual, Dual-Orthography Corpus of the 1917 Kyiv Press for Historical Reuse

> **Manuscript Status:** Release candidate draft for Co-Author Review (*Journal of Open Humanities Data* — Discussion Paper format; target body length 3,000–5,000 words; abstract ≤250 words).  
> **Data & Scoring Freeze:** Scoring Version 2 (`evaluation_v2/tier2d_evaluation_report.md`), Completed Phase 3 Independent Blind Audit (`phase3_adjudications_final_20261221.json`, `SHA-256: 35c0ebec...`), and Completed 140-Passage Tier-1 Normalized Human Audit (`tier1_human_audit_decisions_final_20261221.json`, `SHA-256: B907DDEF...`).  
> **Before Submission:** Insert final Zenodo DOI, author names/affiliations, institutional ethics/funding/AI-use declarations, and archive scan redistribution statement.

---

## Abstract

Historians studying the 1917 Kyiv press face a methodological tension: cross-newspaper discovery requires uniform modern spelling across Russian and Ukrainian dailies, whereas philological quotation and OCR evaluation require exact pre-reform characters. We present a 9.73-million-word, dual-orthography corpus comprising 832 issues (3,519 pages; 57,573 items) from seven Kyiv newspapers published between 1 March and 1 November 1917 (Julian / Old Style), spanning Russian monarchists to Ukrainian liberals, Socialist-Revolutionaries, Social-Democrats, Mensheviks, and Bolsheviks. The resource pairs an overlapping-slice diplomatic layer with a modernized reading layer linked by deterministic identifiers, alongside a human-verified 49-page PAGE XML and COCO benchmark (763 editorial regions, 117,742 tokens, 866,614 characters). Evaluating six diplomatic OCR workflows shows that on dense 5–6-column broadsheets carrying 79.6% of corpus words, slicing yielded lower local character error rates than title-matched whole-page vision-language models (7.62% vs. 17.56% overall; 95% issue-cluster bootstrap CI: −14.77 to −4.80 pp; 40.28% for full-page Tesseract), while whole-page models preserve reading order (13.00% vs. 60.50% sequential CER). An independent blind audit of 35 regions estimates 1.742% weighted residual pre-fill CER (0.335%–3.618%; 0.473% across 34/35 boxes excluding one boundary-expanded outlier). In 140 bidirectional checks of normalized text, reviewers initially flagged 25 records, mostly for segmentation or reading order. Subsequent scan checks identified additional content discrepancies, including a changed account of an education proposal. Across 708 linked regions, Helium improved genre agreement from 63.0% to 78.1%. Chronicle labels require particular care.

**Keywords** · historical newspapers, Kyiv, optical character recognition, Ukrainian, Russian, corpus validation

---

## 1. Context and Motivation

In the eight months between the February Revolution and the Bolshevik seizure of power—1 March to 1 November 1917 in the Julian (Old Style) calendar printed on Kyiv mastheads, corresponding to 14 March to 14 November in the Gregorian calendar—Kyiv functioned as an unusually dense laboratory of revolutionary politics. Within a single city, Russian monarchist-conservatives, Russian liberals, Ukrainian national-liberals, agrarian Socialist-Revolutionaries, Ukrainian Social-Democrats, Mensheviks, and Bolsheviks published competing daily and semi-weekly newspapers. Yet a historian attempting even a basic comparative query across these titles—tracking debates over the Central Rada, the Constituent Assembly, or land reform—immediately confronts three structural obstacles: language, orthography, and print geometry.

First, Kyiv's 1917 press was bilingual and orthographically non-uniform. Four major titles were printed in pre-1918 Russian orthography containing archaic graphemes (`ѣ`, `і`, `ѳ`, `ѵ`, word-final `ъ`) and pre-reform inflectional endings (`-аго/-яго`, `-ыя/-ія`, `ея`, `онѣ`). Three Ukrainian titles were printed in period 1917 Kyiv-Galician Ukrainian conventions (*кляса*, *соціялістичний*, *инший*, *ріжний*, *катедра*, *людности*, *сьвято*, *ґ*) while routinely embedding verbatim pre-1918 Russian telegraphic dispatches, Provisional Government decrees, and commercial notices. Searching for a single personal name or institution across raw diplomatic transcripts requires anticipating dozens of orthographic variants; conversely, normalizing everything destructively erases the exact glyph stream needed for philological verification, quotation, and unbiased OCR benchmarking.

Second, physical broadsheet geometry complicates automated digitization. The three largest Kyiv dailies (*Kievskaya Mysl*, *Kievlyanin*, and *Nova Rada*) were printed in tightly ruled 5- and 6-column broadsheets with small body type, tiered *podval* (feuilleton) horizontal rules, multi-column headlines, and dense classified advertising stacks. Archival scans from bound library volumes exhibit camera skew (`-1.15°` to `+0.30°`), curvature, and variable margins (`109–182 px`). Classical OCR engines such as Tesseract degrade sharply on thin newsprint columns and archaic Cyrillic serifs, while feeding an entire high-resolution broadsheet into a Vision-Language Model (VLM) in a single pass invites line omissions, column-bleed, output-token truncation, and greedy repetition loops.

Third, evaluating how well a digitized press corpus supports historical research requires more than a single headline error rate. Prior work on historical newspaper corpora—including *Impresso* (Ehrmann et al., 2020), *Living with Machines* (*LwMDB*; Westerling et al., 2025), *Reichsanzeiger-GT* (Schmidt, Kamlah, & Weil, 2024), and Ukrainian historical language resources such as *PluG* and *GRAC / PressMint* (Shvedova & Lukashevskyi, 2026a, 2026b)—demonstrates that document structure, provenance, and task-specific validation determine what downstream analyses a corpus can sustain (Hill & Hengchen, 2019; Wilson Black, 2023). Recent evaluations of VLM-based historical transcription likewise emphasize documenting layout strategies, model provenance, and failure modes explicitly (Bourne, 2026).

This discussion paper asks a practical question: **what evidence does a researcher need to decide whether a bilingual, VLM-transcribed historical newspaper corpus is fit for finding passages, counting terms, studying historical spelling, or quoting a primary source?** Using our newly prepared 9.73-million-word 1917 Kyiv press corpus (`832` issues, `7` newspapers) and its 49-page scan-linked ground-truth benchmark, we examine three interlocking mechanisms:
1. How deterministic identifiers allow researchers to trace linked passages across archival scans, overlapping diplomatic slices, modernized items, and verified layout regions;
2. How human-verified ground truth can still inherit subtle layout or transcription errors from model pre-fills, and how an independent blind audit quantifies those risks; and
3. How page density, search-span length, reading order, and uncovered output change what an OCR score actually tells a reader.

---

## 2. Dataset Description

The 1917 Kyiv Historical Press Corpus covers seven Kyiv newspapers published between `1917-03-01` and `1917-11-01` (Julian / Old Style; `1917-03-14` to `1917-11-14` Gregorian). From 1,163 raw downloaded issue files, 331 out-of-window issues were excluded to form a standardized comparative release of **832 issues**, **3,519 pages**, **57,573 segmented content items**, and **9,731,349 normalized words** (Table 1). One in-window issue of *Robitnycha Hazeta* (`kyiv1917-N05-1917XXXX-i005`) lacks a recoverable date on its source scan and is preserved explicitly as undated (`1917XXXX`), while *Kievskaya Mysl* (`N02`) includes 41 evening editions (*вечерний выпуск*) whose independent issue numbering is tracked via a dedicated `edition_series` field.

### Table 1. Corpus Composition, Political Spectrum, Scan Coverage, and Benchmark Allocation

| ID | Newspaper Title (Original / Translit.) | Lang | Political Affiliation | Cols | Issues | Pages | Items | Normalized Words | Date Span (Julian O.S.) | Historical paths / warnings | Bench Pages |
|---|---|---|---|---:|---:|---:|---:|---:|---|---:|---:|
| **N01** | *Кіевлянинъ* (*Kievlyanin*) | `ru` | Russian Nationalist / Monarchist-Conservative | 6 | 195 | 826 | 15,543 | 2,758,078 | 1917-03-01 – 10-31 | 46 / 0 | 7 |
| **N02** | *Кіевская Мысль* (*Kievskaya Mysl*) | `ru` | Liberal / Democratic-Progressive | 6 | 158 | 794 | 19,121 | 3,144,188 | 1917-03-01 – 10-30 | 129 / 3 | 7 |
| **N03** | *Нова Рада* (*Nova Rada*) | `uk` | Ukrainian Liberal-Democratic (TUP / UPSF) | 5 | 172 | 690 | 12,219 | 1,839,147 | 1917-03-28 – 10-29 | 135 / 4 | 7 |
| **N04** | *Народня Воля* (*Narodnya Volya*) | `uk` | Ukrainian Socialist-Revolutionary / Peasant Union | 4 | 65 | 249 | 2,233 | 447,127 | 1917-05-18 – 11-01 | 18 / 5 | 7 |
| **N05** | *Робітнича газета* (*Robitnycha Hazeta*) | `uk` | Ukrainian Social-Democratic Labour Party (USDRP) | 4 | 169 | 670 | 5,749 | 1,102,144 | 1917-03-30 – 11-01 | 42 / 11 | 7 |
| **N06** | *Знамя труда* (*Znamya Truda*) | `ru` | RSDRP (United / Menshevik-dominated Kyiv Comm.) | 4 | 46 | 184 | 2,002 | 317,610 | 1917-03-16 – 08-12 | 37 / 0 | 7 |
| **N07** | *Голос социал-демократа* (*Golos Sots.-Dem.*) | `ru` | RSDRP(b) (Bolshevik Kyiv Committee) | 3 | 27 | 106 | 706 | 123,055 | 1917-03-14 – 08-03 | 20 / 2 | 7 |
| **Total** | **7 Kyiv Newspapers** | **ru / uk** | **Full 1917 Revolutionary Spectrum** | **3–6** | **832** | **3,519** | **57,573** | **9,731,349** | **1917-03-01 – 11-01** | **427* / 25** | **49** |

*Notes to Table 1:* Source metadata: `processed/metadata/titles.tsv`, `issues.tsv`, and `prereform/reading_v2/page_status.tsv`. Archive sources: National Library of Ukraine (NBUV, `irbis-nbuv.gov.ua`) for N01, N02, N04, N05; State Public Historical Library of Russia (GPIB, `historyrussia.org`) for N03, N06, N07. \*Historical issue metadata records 427 matched scan paths; a page-level image verification audit (`page_status.tsv`) confirms 416 issues with at least one located scan image (894 located pages; 108 complete-scan issues). Quality tiers across all 832 Tier-1 issues: 807 `pass`, 25 `warn` (date, issue-number or low-word-count notices), 0 `needs_reclean`. Three broadsheets (N01–N03) generate 79.55% of total corpus words.

### Dual-Layer Structure, Formats, and Persistent Identifiers

The release separates immutable archival sources from three curated, machine-readable outputs under `processed/`:
1. **Tier-1 Modernized / Normalized Reading Layer (`xml/`, `markdown/`, `jsonl/`, `metadata/`):** 832 validated TEI-inspired XML issues (`<doc><page><item><head/><p/></item></page></doc>`), corresponding YAML-frontmatter Markdown files, UTF-8 JSONL item records (`57,573` lines matching `items.tsv`), and title/issue/item TSV inventories. The original rule-based labels are distributed as follows. `article` (`37,331`; `64.8%`), `telegram` (`12,775`; `22.2%`), `advertisement` (`4,481`; `7.8%`), `masthead` (`1,009`; `1.8%`), `chronicle` (`792`; `1.4%`), `obituary` (`647`; `1.1%`), and `service` (`538`; `0.9%`).
2. **Parallel Diplomatic Pre-Reform Layer (`prereform/`):** All 832 issues curated directly from raw Stage-1 VLM outputs (`3,519` pages, `24,079` slices) in XML and Markdown with verified file-relative back-links and language attributes, preserving `824,518` `ѣ`, `2,115,986` `і`, and `2,153,729` word-final `ъ` occurrences. Symmetric orthography-normalized containment links `57,060 / 57,573` (`99.1%`) Tier-1 items back to their diplomatic source slices. A separate, non-destructive inspection derivative (`prereform/reading_v2/`) suppresses 48 failed API responses across 10 pages and trims 6,397 exact-boundary duplicate tokens at 156 seams while leaving source slices untouched.
3. **Tier-2 Scan-Linked Ground-Truth Benchmark (`tier2_benchmark/`):** 49 stratified pages (7 per title, from 42 issues) annotated in standard **PAGE XML (2019-07-15)** and **COCO** JSON (`818` unique region IDs: `763` editorial regions + `55` grouped advertisement regions), paired with `regions.tsv`, `sample_manifest.tsv`, offline evaluation outputs (`evaluation_v2/`), and the complete Phase 3 blind audit record (`phase3_blind_check/`).

All layers share a single deterministic identifier grammar:
- **Issue ID:** `kyiv1917-{title_id}-{YYYYMMDD}-i{issue_number:03d}` (Julian date)
- **Page ID:** `{issue_id}-p{page_number:02d}`
- **Item / Slice / Region IDs:** `{page_id}-a{seq:03d}` (Tier-1 item), `{page_id}-s{seq:03d}` (diplomatic slice), `{page_id}-r{seq:03d}` (Tier-2 layout region).

### Rights, Governance, and Release Versioning

The planned repository deposit separates derived text, metadata, layout annotations, evaluation outputs and code from archival scans. Redistribution conditions for NBUV and GPIB material and licences for individual components remain to be confirmed before release. For images that cannot be distributed, the deposit should provide archive locators and reconstruction instructions.

---

## 3. Method I: From Archival Scan to Dual-Orthography Text

Figure 1 summarizes the end-to-end architecture connecting automated corpus construction (top band) with human-verified ground-truth validation (bottom band).

![Figure 1. End-to-end dual-orthography corpus pipeline and scan-linked Tier-2 validation architecture.](figures/fig1_pipeline_architecture.png)

*Figure 1. Dual-orthography pipeline architecture. Automated stages (top) transform archival scans from NBUV and GPIB into 832 synchronized diplomatic and modernized issues (9,731,349 words). The parallel validation branch (bottom) constructs a 49-page human-verified PAGE XML/COCO benchmark (763 editorial + 55 advertisement regions), evaluates six diplomatic OCR configurations offline, and audits residual pre-fill error via an independent 35-box blind transcription. Both branches connect through deterministic permanent identifiers.*

### Acquisition and Geometric Pre-Processing

Archival scans were acquired using resumable Python crawlers (`pipeline_scripts/01_acquisition/`). For NBUV PDF collections (`N01`, `N04`, `N05`, and supplementary `N02`), downstream scripts extract embedded JPEG streams byte-for-byte via PyMuPDF rather than re-rasterizing pages, avoiding resampling blur. For GPIB collections (`N03`, `N06`, `N07`), crawlers retrieve full-sheet high-resolution JPEGs (`~1966×2848` to `1966×2967` px) directly from zoom endpoints.

Empirical pixel calibration established why naive equal-width column splitting fails on bound 1917 volumes: paper brightness averages `183–202` (requiring Otsu adaptive thresholding rather than fixed white cutoffs), left margins drift by up to `73 px` (`109–182 px`) page-to-page, and slight camera curvature smears vertical ink projections across full page heights. Furthermore, VLM vision encoders silently downsample tall whole-column images, degrading fine pre-reform serifs (`ѣ` vs. `е`, `і` vs. `г`). Across titles, Stage-1 scripts therefore evolved through four layout strategies (`pipeline_scripts/02_slicing_and_transcription/`):
1. **Overlapping 6-band horizontal slicing** (`15–20%` vertical overlap; initial `N01` and `N02` raw batches);
2. **Rule-sharpness deskew (`±2.0°`) + masthead header band + vertical column sub-slicing** at blankest whitespace rows (`160 px` overlap whenever estimated column length exceeded `3,500` chars; `2.0×` LANCZOS upscaling on `1600×2400` PDF scans for `N03`, `N04`, `N05`, `N07`);
3. **Downscaled VLM layout probe + dual-pass staggered offset slicing** (`400 px` offset, `gemini-3.7-flash`, `temperature=0.0`, fuzzy seam stitching and pass-agreement logging for `N06`); and
4. **Tier-aware recursive XY-cut + red-box ad classifier + pilcrow (`¶`) line-reflow assembly** (`gemini-3.8-flash` for `N01`).

All VLM calls were backed by SHA-256 SQLite caches (`.ocr_cache.sqlite`) keyed on exact image bytes, prompt version, and model identifier, paired with regex repetition watchdogs, vertical halving on token-cap truncation, and a surgical patcher (`patch_truncated_rabochaya.py`) that re-transcribed truncated `N05` columns at `temperature=0.2` to break dot-leader loops.

### Stitching, Orthography Policy, and Quality Repair

Stage-1 raw outputs preserve diplomatic spelling verbatim but contain technical slice markers, `2–5`-line overlap seams, and split cross-column sentences. Stage 3 (`pipeline_scripts/03_cleaning_and_modernization/`) reconciles pages into continuous reading order using DeepSeek streaming continuation loops (`KM_clean.py` for `N02`) and Gemini page cleaners (`gemini-3.7-flash` for `N01, N03, N05, N06, N07`; `gemini-2.5-flash` for `N04`). Crucially, Russian and Ukrainian titles follow **divergent orthographic policies**:
- **Russian titles (`N01, N02, N06, N07` → `modernized_ru`):** Apply the 1918 orthographic reform (`ѣ→е`, `і/ѵ→и`, `ѳ→ф`, drop word-final `ъ` while retaining medial `ъ`, modernize `-аго/-яго` and `-ыя/-ія`, assimilate prefixes before voiceless consonants) without altering wording, grammar, or proper nouns.
- **Ukrainian titles (`N03, N04, N05` → `period_1917_uk_normalized_glyphs`):** Remove archaic glyphs only (`ѣ→і`, drop final `ъ`, medial `ъ→'`, `ѳ→ф` in Ukrainian prose; Russian mapping inside embedded Russian quotes/decrees) while **strictly preserving 1917 Ukrainian vocabulary and morphology** (*соціялістичний*, *кляса*, *катедра*, *инший*, *ріжний*, *сьвято*, *людности*, *ґ*).

Stage 4 (`pipeline_scripts/04_corpus_curation_and_alignment/`) audits the assembled corpus non-destructively: 51 failed Stage-3 pages were repaired via `gemini-3.7-flash` into `repaired_sources/`, 1,666 residual pre-reform glyphs were deterministically cleaned, and 1,646 verbatim repeated paragraphs or multi-block runs (`1,942,163` chars) were removed (`dedup_log.tsv`). A 50-item snippet audit confirmed `50/50` sampled removals appeared in the source files, though preview matching alone does not establish block multiplicity or which copy survived. Finally, `build_prereform_layer.py` curated all 832 raw diplomatic issues in parallel, flagging 48 failed Stage-1 API responses (affecting 10 pages, 9 with no surviving diplomatic text) and 119 truncation markers across 70 issues in `prereform/reading_v2/page_status.tsv`.

---

## 4. Method II: Building and Auditing a Diplomatic Ground-Truth Reference

Evaluating OCR accuracy against modernized Tier-1 text would penalize faithful historical spelling (`ѣ`, final `ъ`) as recognition error. We therefore built a dedicated **strictly diplomatic** Tier-2 benchmark (`pipeline_scripts/05_tier2_benchmark_and_annotator/`).

### Stratified Page Selection and Browser Annotation

From the 416 issues with verified local scans passing quality filters and containing at least two segmented items, `build_tier2_benchmark.py` selected **49 pages** (7 per title, across 42 issues, including one consecutive page pair per title) at deterministic temporal quantiles with page-number quotas (`42` pages from pp. 1–3; `7` from pp. 4+). Pages were pre-annotated at native resolution with layout detection and diplomatic crop OCR (`gemini-3.7-flash`). Before human verification began, all 49 pre-filled PAGE XML files were snapshotted (`page_xml_prefill_snapshot_2026-12-05/`) to preserve exact edit provenance.

Using a custom local HTML5 HiDPI canvas editor (`run_annotator.py`), the curator manually inspected every scan, adjusting bounding boxes, reading order, genre labels, continuation metadata, and diplomatic text (aided by an archaic-character toolbar and non-destructive comparison drawers). Commercial advertisements were boxed as grouped `advertisement` regions (layout-only, excluded from text scoring and masked on whole-page inputs). Following verification, seven duplicate primary-key region IDs were deduplicated (`818/818` unique IDs across PAGE XML, `regions.tsv`, and COCO) and 30 editorial `item_id` links were cleaned (`698/763` = `91.5%` editorial boxes linked to `444` distinct Tier-1 items; `10/55` advertisement boxes linked to `27` additional items, giving `708/818` linked regions across `471` total Tier-1 items). Under scoring version 2 (`scoring_v2.py`), which rejoins line-end syllabic hyphens and strips Markdown table pipes/alignment markup symmetrically at scoring time without altering frozen PAGE XML, the canonical diplomatic reference comprises **763 editorial regions**, **117,742 tokens**, and **866,614 characters** (raw PAGE XML whitespace count: `117,994` tokens; page-concatenated count: `117,665` tokens).

### Provenance Split and Independent Blind Audit (Phase 3)

Because pre-filling boxes with `gemini-3.7-flash` introduces potential automation bias—human proofreaders may approve plausible-looking model errors—we implemented two safeguards. First, comparing the verified PAGE XML against the pre-edit crop cache partitions all 763 editorial boxes into **`564` `text_unchanged` boxes** (`560,797` chars) and **`199` `text_edited` boxes** (`305,817` chars, where the curator overrode the pre-fill). Second, to measure residual error directly inside the `text_unchanged` subset, we conducted a cryptographically locked **Phase 3 independent blind audit**.

From the eligible sampling frame of **238 non-masthead `text_unchanged` editorial boxes** containing 15–95 tokens at selection (`95,010` characters, `12,387` tokens after v2 table cleanup; `11.0%` of editorial reference characters), `export_phase3_package.py` drew **35 whole boxes** (5 per newspaper, `SEED=1917`, spanning 24 pages in 23 issues). An **independent second annotator** transcribed all 35 boxes directly from raw scan crops without ever seeing the frozen reference. Upon return, the blind TSV was cryptographically locked (`SHA-256: 5f96fc294c374be95494f90917c6814f64d440e9b7d60471a55e193e6746232b`) and aligned against the frozen reference, yielding **163 differing word spans** across 34 boxes (1 box matched 100% verbatim).

The curator adjudicated all 163 hunks directly against the archival scans (`phase3_adjudications_final_20261221.json`, `SHA-256: 35c0ebec426c13e2b36bd56b3eb179a324ec6d1410c28a04b2ba39a422b494c4`), assigning each difference to `prefill_error` (frozen reference wrong), `blind_typo` (blind annotator slip), `ambiguous_print` (smudged/worn print where both readings are plausible), or `custom` (third reading). To avoid double-counting split words across adjacent hunks, `scoring_v2.py` reconstructs each complete box string before computing whole-box Levenshtein distance once per region. Within-newspaper error ratios are weighted by each title's share of eligible characters (for CER) or tokens (for WER), with approximate 95% confidence intervals computed via 10,000 within-title cluster bootstrap resamples of whole boxes (`SEED=1917`). Ambiguous spans are reported under two sensitivity scenarios—retaining the reference vs. adopting the blind reading—rather than arbitrary midpoints.

---

## 5. Results and Discussion

### 5.1 Reference Reliability and the Sample `#28` Boundary-Shift Lesson

Table 2 reports the complete provenance and adjudication flow of the independent blind audit (`35/35` boxes, `163/163` hunks resolved, `0` open).

### Table 2. Ground-Truth Provenance and Independent Blind Audit Results (Phase 3, Scoring v2)

| Stratum / Adjudication Scenario | Boxes | Ref Chars | Char Edits | Weighted CER (95% CI) | Ref Tokens | Token Edits | Weighted WER (95% CI) |
|---|---:|---:|---:|---|---:|---:|---|
| *Full Tier-2 Benchmark (Editorial)* | 763 | 866,614 | — | — | 117,742 | — | — |
| &nbsp;&nbsp;↳ `text_unchanged` vs. `text_edited` | 564 / 199 | 560,797 / 305,817 | — | — | — | — | — |
| *Phase 3 Eligible Frame (15–95 tok, non-masthead)* | 238 | 95,010 | — | — | 12,387 | — | — |
| **Raw blind reading vs. frozen reference** | 35 | 14,075 | 642 | 2.653% (1.174%–4.587%) | 1,913 | 226 | 8.607% (6.666%–10.813%) |
| **Residual pre-fill error (retain ambiguous)** | **35** | **14,075** | **437** | **1.742% (0.335%–3.618%)** | **1,913** | **95** | **3.655% (1.963%–5.680%)** |
| Residual pre-fill error (adopt ambiguous blind) | 35 | 14,075 | 443 | 1.775% (0.410%–3.631%) | 1,913 | 107 | 4.160% (2.528%–6.136%) |
| Box-share weighting sensitivity (retain ambiguous) | 35 | 14,075 | 437 | 1.779% (0.335%–3.709%) | — | — | — |
| Independent blind annotator typing slips (`96/163`) | 35 | 14,075 | 199 | 0.878% (0.611%–1.236%) | 1,913 | 119 | 4.448% (3.387%–5.578%) |
| **Influence diagnostic: excl. Sample `#28` outlier** | **34** | **13,408** | **80** | **0.473%** *(diagnostic)* | **1,822** | **55** | **2.631%** *(diagnostic)* |

*Notes to Table 2:* Source: `phase3_blind_check/phase3_summary_v2.json` and `scoring_v2.py`. Of 163 differing word spans, 96 (58.9%) were adjudicated as `blind_typo`, 55 (33.7%) as `prefill_error`, 12 (7.4%) as `ambiguous_print`, and 0 as `custom`. Unweighted pooled primary rates: 3.105% CER (`437/14,075`), 4.966% WER (`95/1,913`). Approximate 95% CIs reflect 10,000 within-title cluster resamples of whole boxes.

Two substantive insights emerge from Table 2. First, **raw inter-annotator disagreement (`2.653%` CER / `8.607%` WER) substantially overstates ground-truth error** because 58.9% of all differing spans (`96/163`) were typing or historical-orthography slips by the blind reader (`0.878%` weighted CER, `4.448%` WER). Adjudicating against the scan isolates a weighted residual pre-fill error of **`1.742%` CER** and **`3.655%` WER**, and shifting all 12 ambiguous-print cases alters CER by only `+0.033` percentage points (`1.775%`).

Second, **a single layout-sync bug accounts for 81.7% of all character errors in the audit**. In Sample `#28` (`kyiv1917-N07-19170314-i001-p01-r006`, illustrated in Figure 2B), the bounding box's lower edge was expanded downward by `+248 px` (`316 × 457 px` → `316 × 705 px`) during layout review without re-running crop OCR. Consequently, the frozen reference terminated mid-word at *«Вѣрный знамени международ»* (`91` tokens), whereas the scan continued *«международнаго пролетаріата»* and several additional lines (`128` tokens in the blind reading). Sample `#28` alone contributed `357/437` (`81.7%`) character edits and `40/95` (`42.1%`) token edits. We retain Sample `#28` in the primary `1.742%` estimate so that layout-induced omissions remain visible; omitting it as an influence diagnostic yields **`0.473%` weighted CER** (`80/13,408` chars) and **`2.631%` WER** across the remaining 34 boxes. A complementary subscription-table region (Sample `#27`) similarly demonstrated how uncleaned Markdown table pipes (`|` / `:---:`) inflate token disagreement unless normalized symmetrically. Together, these cases yield a concrete engineering rule for humanities annotation tools: **any bounding-box resize exceeding a modest pixel threshold should automatically invalidate cached pre-fill text and force re-transcription or explicit sign-off.**

### 5.2 Six-System Diplomatic OCR Comparison and the Broadsheet Divide

We benchmarked six diplomatic OCR configurations offline against all 763 verified editorial regions (`866,614` chars): Tesseract 5 on oracle human-drawn boxes (`2×`, `--psm 6`, `orus`/`ukr+orus`), Tesseract 5 full-page (ad-masked, `--psm 1`), whole-page `gemini-3.7-flash`, whole-page `gemini-2.5-flash`, whole-page title-matched VLMs (`N01:3.8`, `N06:3.7`, else `2.5`), and our production **Pipeline Stage-1 Slices**. Primary scoring uses **250-character chunked best-span CER/WER**—matching each word-boundary piece to its lowest-edit span in the system's page text—complemented by a piece-size sweep (`125` to `full_box`), strict page-concatenated sequential CER, Bag-of-Words (BoW) recall, and uncovered output rate.

Overall, **Pipeline Stage-1 Slices achieve the lowest local diplomatic error (`7.62%` micro CER / `7.89%` corpus word-weighted CER; `13.26%` WER; `1.57%` median box CER; `69.7%` of boxes ≤5% CER) and highest BoW recall (`92.56%`)**, followed by uniform whole-page `gemini-3.7-flash` (`9.96%` micro / `12.44%` word-weighted CER; `18.11%` WER; `88.11%` BoW recall), oracle-box Tesseract (`13.67%` CER / `47.42%` WER), title-matched whole-page VLM (`17.56%` CER / `29.66%` WER), uniform `gemini-2.5-flash` (`19.21%` CER / `33.28%` WER), and full-page Tesseract (`40.28%` CER / `66.71%` WER). Resampling two greedy `temperature=0.0` repetition-loop pages (`N02-i260-p04`, `N02-i103-p01`) at `temperature=0.25` (`max_output_tokens=16384`) reduced `gemini-2.5-flash` CER from `20.15%` to `19.21%`; even excluding both pages completely (`47`-page matched subset), title-matched whole-page VLM remains at `15.09%` local 250-char CER vs. Stage-1's `7.86%`.

Because characters within the same issue are correlated, we computed paired, newspaper-stratified issue-cluster bootstrap confidence intervals (`10,000` replicates across `42` issues, keeping consecutive benchmark pages paired; `output/review_checks.py`): Stage-1's local 250-char CER advantage is statistically robust against Title-Matched whole-page VLM (**`−9.94 pp`**, `95% CI: −14.77 to −4.80 pp`) and Full-Page Tesseract (**`−32.66 pp`**, `95% CI: −40.10 to −25.33 pp`), whereas the pooled difference against uniform whole-page `gemini-3.7-flash` (**`−2.34 pp`**, `95% CI: −5.70 to +0.93 pp`) crosses zero—reflecting the sharp split between broadsheets and compact sheets below.

Crucially, Figure 2A reveals a striking **observational split across print formats**:

![Figure 2. Per-title diplomatic CER by format regime (Panel A) and Sample #28 boundary-shift coordinate diagram (Panel B).](figures/fig2_broadsheet_and_sample28.png)

*Figure 2. (A) Per-title local 250-char diplomatic CER across all seven Kyiv newspapers (`evaluation_v2/by_title_metrics.tsv`). On dense 5–6-column broadsheets (`N01–N03`, shaded; `79.6%` of all corpus words), Stage-1 overlapping slices outperform both title-matched whole-page VLMs and uniform `gemini-3.7-flash`. On compact 3–4-column sheets (`N04–N07`; `20.4%`), uniform `gemini-3.7-flash` excels (`0.87%–2.44%`). (B) Coordinate schematic of Sample `#28` (`N07-i001-p01-r006`), where a `+248 px` post-prefill box expansion without re-OCR accounted for `357/437` (`81.7%`) of Phase 3 reference character edits.*

On the three dense 5–6-column broadsheets (`N01–N03`, representing **79.6% of the 9.73M-word corpus**), Stage-1 slicing consistently outperforms both title-matched whole-page VLMs (*Kievskaya Mysl* `N02`: `11.28%` vs. `36.84%`; *Nova Rada* `N03`: `8.67%` vs. `25.85%`; *Kievlyanin* `N01`: `7.01%` vs. `13.08%`) and uniform `gemini-3.7-flash` (`20.63%`, `11.61%`, `11.70%`). Conversely, on the four compact 3–4-column party sheets (`N04–N07`, `28` benchmark pages, `20.4%` of corpus words), uniform `gemini-3.7-flash` achieves `0.87%–2.44%` CER, and across all `49` benchmark pages `3.7-flash` has fewer local character edits on `37` pages. This pattern is consistent with a relationship between page density and effective visual resolution, although concurrent differences in source scans, slicing strategies, and model versions prevent isolating page density as the sole causal factor. Yet because broadsheets carry four times as much text per page, Stage-1 produces `20,302` fewer total character edits (`66,047` vs. `86,349`) and a `4.55`-percentage-point corpus-weighted advantage (`7.89%` vs. `12.44%`). The pattern persists in the edited subset, although this comparison cannot exclude pre-fill bias. On the `199` `text_edited` boxes (`305,817` chars), Stage-1's lead *widens* to `8.61%` vs. `13.38%` (`3.7-flash`) and `26.11%` (title-matched).

### 5.3 Local Passage Retrieval vs. Continuous Reading Order

Because chunked best-span matching matches pieces non-exclusively, smaller chunk sizes grant higher alignment freedom and do not penalize duplicated seam text. Figure 3 therefore pairs the piece-size sensitivity sweep (`125` chars → `Full Box`) with strict sequential page-order CER and uncovered output rate.

![Figure 3. Piece-size sensitivity sweep (Panel A) and local vs. sequential CER and uncovered output comparison (Panel B).](figures/fig3_chunk_sensitivity_and_order.png)

*Figure 3. (A) Piece-size sensitivity sweep across 763 editorial boxes (`evaluation_v2/chunk_size_sensitivity.tsv`). Stage-1 slices lead at 125–500 characters (`6.88%–8.49%`), uniform `gemini-3.7-flash` overtakes at 1,000 characters (`9.87%` vs. `10.83%`), and title-matched VLM overtakes at full-box span (`18.33%` vs. `22.21%`) as slice boundaries interrupt long articles. (B) Comparison of local 250-char CER, strict sequential page CER, and uncovered output (`summary_systems.tsv`, `strict_page_order_metrics.tsv`).*

Figure 3 illustrates why no single metric suffices for corpus reuse:
- **Short-span retrieval (`125–500` chars) & lexical counting:** Stage-1 slices dominate (`6.88%–8.49%` CER, `92.56%` BoW recall), making raw slices well suited for locating historical names, phrases, and quotations on dense broadsheets.
- **Continuous reading order & full-region coherence:** Raw horizontal slices interleave columns across strips, raising Stage-1's strict sequential page CER to `60.50%` (with `23.40%` uncovered output: `18.12%` on ad-free pages, `31.56%` on ad-bearing pages, reflecting seam overlaps, unmasked ads, and matcher limits). Whole-page `gemini-3.7-flash` maintains `13.00%` sequential CER and `2.07%` uncovered output—explaining why Stage-1 raw slices require Stage-2/3 structural stitching before continuous reading or article-level analysis.
- **Omission audit:** Of `51/763` boxes with Stage-1 CER `>50%`, full-issue search located `4` on another page of the same issue, `12` were `masthead`/`service` headers, and `35` were genuinely `not_located_in_stage1`.

### 5.4 Direct Human Validation of the Modernized Tier-1 Reading Layer (`140` Bidirectional Passages)

We sampled ten editorial regions and ten normalized items per newspaper from the 49 benchmark pages (seed 1917). The resulting 140 checks cover 45 pages. The two directions were sampled separately and can overlap. Reviewers used the scan and, where available, the diplomatic reference, with an option to display linked regions together. Of the 70 item-to-scan checks, 16 had no linked region and five linked to layout-only advertisements. Table 3 reports the original decisions frozen in `tier1_human_audit_decisions_final_20261221.json` (SHA-256 prefix `B907DDEF`). Flags can co-occur.

### Table 3. Bidirectional Human Validation of the Modernized Tier-1 Layer (`n = 140` Passages)

| Quality Dimension / Link Status | Flagged / Count (`n=140`) | Rate | `region → item` (`n=70`) | `item → scan` (`n=70`) |
|---|---:|---:|---:|---:|
| **No recorded content or structural flags** | **115** | **82.1%** | 63 | 52 |
| Incorrect normalization / uk modernization | **0** | **0.0%** | 0 | 0 |
| Named-entity corruption | **0** | **0.0%** | 0 | 0 |
| Numerical / date / price error | **0** | **0.0%** | 0 | 0 |
| Addition / unsupported text | **1** | **0.7%** | 0 | 1 |
| Omission / missing text | **4** | **2.9%** | 3 | 1 |
| Reading-order error | **19** | **13.6%** | 3 | 16 |
| Segmentation / merged-items error | **20** | **14.3%** | 4 | 16 |
| *Link audit — exact `correct` link* | *93* | *66.4%* | *46* | *47* |
| *Link audit — `partially_correct` (split/merged)* | *24* | *17.1%* | *17* | *7* |
| *Link audit — `incorrect` link* | *0* | *0.0%* | *0* | *0* |
| *Link audit — `unlinked_other` (ad/header/extra)* | *20* | *14.3%* | *4* | *16* |
| *Link audit — `unlinked_missing_in_t1` (omitted)* | *3* | *2.1%* | *3* | *0* |

*Notes to Table 3:* Source: `output/tier1_human_audit_report.md`. Among the `117` linked passages, `93/117` (`79.5%`) are exact matches, `24/117` (`20.5%`) are valid partial correspondences (e.g., a multi-column report or multi-bullet chronicle split across items), and `0/117` (`0.0%`) are incorrect links. Initial proportions without flags by newspaper (`20` each): `N02`, `N04`, `N05` (`90.0%`); `N01`, `N06` (`85.0%`); `N07` (`75.0%`); `N03` (`60.0%`, `7/20` reading-order/segmentation flags).

All 16 items without a linked region received both structural flags. A missing link alone cannot establish a reading-order or segmentation error. In a subsequent targeted scan check of these 16 items, several short notices followed their printed sequence within a larger region. Other cases revealed content discrepancies. In *Nova Rada* (13 July, issue 87, p. 3), the scan and reviewed region refer to postponing Ukrainian courses, while both the Stage-1 and normalized texts refer to postponing budget consideration. In *Znamya Truda* (11 May, issue 41, p. 2), the normalized item skips a paragraph about the election campaign recorded in the second transcription pass. These examples warrant separate adjudication. We retain the original counts for reproducibility. Zero recorded flags in a category do not establish zero underlying errors, and the sample does not estimate corpus-wide accuracy.

### 5.5 Genre classification and the construction of sub-corpora

We applied Gemini Helium to the full normalized text of all 57,573 items without providing the original rule labels or training examples. The fixed instruction asked for one dominant genre and separate flags for mixed content, broken boundaries and uncertainty. Groups contained up to 40 items. The runner checked response length, numbering and codes before accepting predictions. The release retains both labels under each item ID.

### Table 4. Genre agreement on linked regions

| Genre | Reference regions | Helium predictions | Precision | Recall | Rule F1 | Helium F1 |
|---|---:|---:|---:|---:|---:|---:|
| Article | 340 | 286 | 89.2% | 75.0% | 71.6% | 81.5% |
| Telegram | 231 | 218 | 92.2% | 87.0% | 61.9% | 89.5% |
| Chronicle | 56 | 127 | 35.4% | 80.4% | 21.2% | 49.2% |
| Advertisement | 10 | 11 | 72.7% | 80.0% | 12.5% | 76.2% |
| Obituary | 5 | 5 | 100% | 100% | 0% | 100% |
| Service | 34 | 24 | 66.7% | 47.1% | 15.8% | 55.2% |
| Masthead | 32 | 37 | 62.2% | 71.9% | 46.7% | 66.7% |

Each linked region contributes one comparison using its first linked item ID. Across 708 regions, agreement rose from 446 (63.0%) to 553 (78.1%) and macro-F1 from 0.328 to 0.740. The paired issue bootstrap described above gives an approximate 95% interval of +5.9 to +24.3 percentage points for the 15.1-point gain. Expanding all links, excluding 20 items associated with conflicting region genres and counting each remaining item once yielded 350/451 matches for Helium and 262/451 for rules.

Helium changed 29,735 assignments. Its three flags overlap across 7,443 items. Removing these leaves 50,130 items and 8,202,654 words, with only a small change in linked agreement (78.6%). Agreement declined for N04, N05 and N07. Of 127 predicted chronicle regions, 62 were labelled article by the human reviewer. Selective linking, repeated items and sparse support for ads and obituaries limit generalization. Use these labels to locate candidate texts and inspect genre boundaries before comparing frequencies across newspapers.

### 5.6 Limitations

Four limitations bound these findings and must accompany any downstream reuse:
1. **Character-level vs. passage-level scope:** The 49-page benchmark measures character- and word-level CER/WER on the *diplomatic pre-reform* layer only; the final modernized Tier-1 layer is validated at the passage level via the `140`-passage human audit above (`82.1%` initially unflagged) rather than character-level normalized CER, and the genre evaluation measures agreement on linked regions rather than corpus-wide classification accuracy.
2. **Benchmark sampling distribution:** Of 832 issues, 416 had at least one local scan locator. Quality and editorial-density filters placed `42/49` benchmark pages on pages 1–3; ad-heavy back pages are underrepresented.
3. **Phase 3 audit frame:** The `1.742%` residual error estimate applies strictly to `15–95`-token non-masthead `text_unchanged` boxes (`238` boxes, `11.0%` of editorial GT characters). Longer boxes (`>95` tokens) exhibit higher VLM error rates, and blind adjudication cannot detect rare errors missed independently by both readers.
4. **Source and API gaps:** Ten diplomatic pages carry `48` failed API responses (`9` with no surviving transcription; only `2` have local scans in `N02-i218`), `70` issues carry `119` truncation markers, and nominal title-matching across VLM models does not isolate prompt, scaling, or retry differences as a controlled causal experiment on slicing.

---

## 6. Implications and Applications for Reuse

### A Reproducible Traceability Walkthrough

To verify a quotation from search to archival image, a researcher can trace any item deterministically across files:
1. Locate page `kyiv1917-N01-19170303-i062-p01` in `tier2_benchmark/sample_manifest.tsv` to confirm its Julian (`1917-03-03`) and Gregorian (`1917-03-16`) dates and source scan locator.
2. In `tier2_benchmark/regions.tsv`, inspect region `kyiv1917-N01-19170303-i062-p01-r001` (masthead text containing *Цѣна*) and follow its `item_id` link to `kyiv1917-N01-19170303-i062-p01-a001` in `processed/xml/N01/kyiv1917-N01-19170303-i062.xml`.
3. Compare the modernized `<head>` (*КИЕВЛЯНИН*) and `<p>` text against the embedded `<diplomatic_text>` child element—extracting the two layers separately so word counts never double-count synchronized items.

### Practical Reuse Guidance and Modularity

- **Cross-newspaper keyword search, topic modeling, and distant reading:** Use the **Tier-1 modernized layer** (`processed/xml/` or `jsonl/`), filtering by `quality_tier == "pass"` and checking `page_status.tsv` when comparing issue coverage across titles. Note that Ukrainian titles preserve authentic 1917 lexicon (*кляса*, *соціялістичний*) rather than modern standard Ukrainian.
- **Direct quotation, historical orthography, and philology:** Follow each item's `prereform_ref` into `processed/prereform/` (or `prereform/reading_v2/` for seam-trimmed inspection), and verify any exact historical quotation against the linked archival scan whenever local or library images are accessible.
- **Modular layer replacement:** Because issue, page, item, slice, and region identifiers are deterministic and decoupled, future researchers can re-transcribe broadsheets with newer VLMs, apply updated Ukrainian/Russian normalizers, or publish a geometry-revised ground-truth release (`GT v1.1` addressing the 8 priority coordinate shifts logged in `output/geometry_priorities.tsv`) without breaking any existing citations or links.

The offline explorer (Explore.html) filters normalized items by newspaper, language, dates, edition, genre and quality flags. Readers can inspect a whole page in either spelling layer and export their selection. Scan locators identify local source files in the research inventory. The public package excludes images.

### Pre-Reuse Checklist

Before citing or analyzing a subset of the 1917 Kyiv press corpus, researchers should: (1) record the exact corpus and scoring version; (2) declare whether Julian or Gregorian dates are used; (3) choose diplomatic vs. modernized layers explicitly and avoid counting embedded `<diplomatic_text>` alongside modernized `<p>` elements; (4) consult `page_status.tsv` for scan availability and the 10 API-error diplomatic pages; and (5) verify archival image redistribution rights independently before publishing cropped scans.

---

## References

- Bourne, J. (2026). Reading the unreadable: Creating a dataset of 19th century English newspapers using image-to-text language models. *Digital Scholarship in the Humanities*, 41(1), 22–40. https://doi.org/10.1093/llc/fqaf151
- Ehrmann, M., Romanello, M., Clematide, S., Ströbel, P. B., & Barman, R. (2020). Language resources for historical newspapers: The Impresso collection. In *Proceedings of the Twelfth Language Resources and Evaluation Conference (LREC 2020)* (pp. 958–968). European Language Resources Association.
- Hill, M. J., & Hengchen, S. (2019). Quantifying the impact of dirty OCR on historical text analysis: Eighteenth Century Collections Online as a case study. *Digital Scholarship in the Humanities*, 34(4), 825–843. https://doi.org/10.1093/llc/fqz024
- Schmidt, T., Kamlah, J., & Weil, S. (2024). Reichsanzeiger-GT: An OCR ground truth dataset based on the historical newspaper “Deutscher Reichsanzeiger und Preußischer Staatsanzeiger” (German Imperial Gazette and Prussian Official Gazette) (1819–1945). *Data in Brief*, 54, 110274. https://doi.org/10.1016/j.dib.2024.110274
- Shvedova, M., & Lukashevskyi, A. (2026a). PluG: A corpus of 19th- and early 20th-century Ukrainian texts. *Journal of Open Humanities Data*, 12, 77. https://doi.org/10.5334/johd.552
- Shvedova, M., & Lukashevskyi, A. (2026b). Historical newspapers in the General Regionally Annotated Corpus of Ukrainian (GRAC): Current state and PressMint integration prospects. In *Proceedings of the First Workshop on Creating Interoperable Corpora of Historical Newspapers (PressMint 2026)* (pp. 21–26). https://aclanthology.org/2026.pressmint-1.5/
- Westerling, K., Beelen, K., Hobson, T., McDonough, K., Pedrazzini, N., Wilson, D. C. S., & Ahnert, R. (2025). LwMDB: Open metadata for digitised historical newspapers from British Library collections. *Journal of Open Humanities Data*, 11, 32. https://doi.org/10.5334/johd.304
- Wilson Black, J. (2023). Creating specialized corpora from digitized historical newspaper archives: An iterative bootstrapping approach. *Digital Scholarship in the Humanities*, 38(2), 779–797. https://doi.org/10.1093/llc/fqac079
