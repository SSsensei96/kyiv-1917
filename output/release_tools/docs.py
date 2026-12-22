from stage import *
write(C/'README.md',"""# The 1917 Kyiv press

**Version 1.0-rc1 · 21 December 2026**  
Seven Russian- and Ukrainian-language newspapers published in Kyiv. The collection spans 1 March to 1 November 1917 Old Style, corresponding to 14 March to 14 November New Style. One issue lacks a secure date. The inventory describes the assembled collection. Coverage varies by title.

## Read the newspapers

Extract the ZIP into a short local path and open [Explore.html](Explore.html) in a current desktop browser with JavaScript and DecompressionStream support. The reader loads about 120 MB from disk and needs extra memory to unpack the text. Allow the first load to finish. The HTML works independently offline. No account, server or model access is required.

1. Select one or more newspapers and genres. Helium provides the initial classification. Switch to Rules to compare the original labels.
2. Set the calendar before setting date limits. For an undated issue, clear both bounds and select Undated only. Search the normalized text or locate an item by ID.
3. Open a result to read the item, browse its issue or compare the page with the historical transcript. The historical view presents page slices, which can overlap or interleave columns.
4. Use the flags to narrow a selection. For example, select Telegram and Unflagged only across all titles. This yields 16,201 items and 2,200,814 normalized words. Export CSV for metadata, JSONL for records with text or TXT for reading. Record the classifier, date convention and filters with the export.

## Choose a source

[Methods](Methods.pdf) follows acquisition, transcription, curation, validation and classification. [Data dictionary](DATA_DICTIONARY.md) explains fields, paths and joins. [Change history](CHANGELOG.md) distinguishes the frozen audits from later findings. Read [rights and citation](RIGHTS.md) before redistribution.

Under [processed](Scans%20and%20Transcription/processed/) use the following resources.

| Research task | Starting point | Coverage |
|---|---|---|
| Browse dates, editions and counts | metadata/titles.tsv and issues.tsv | 7 titles, 832 issues, 3,519 pages |
| Retrieve text and genre | metadata/items.tsv plus jsonl/ | 57,573 items, 9,731,349 words |
| Read or parse whole issues | markdown/ or xml/ | Same normalized items |
| Examine historical spelling | prereform/xml/ or prereform/reading_v2/ | 24,079 source slices |
| Study OCR or layout | tier2_benchmark/ | 49 pages, 818 annotated regions |
| Inspect structural checks | diagnostics/ | 807 issues passed, 25 warnings |

## What the checks support

The six-system evaluation compares historical transcriptions with 763 editorial regions. The 55 grouped advertisement regions provide layout information. Local passage retrieval and sequential page order measure different things. The 35-box blind study checks reference quality within a selected subset. No automated layout detector was evaluated. Page coordinates are available only for the benchmark.

The [reading-layer audit](output/tier1_human_audit_report.md) initially recorded 115 of 140 checks without flags. [Follow-up case notes](output/phase6/Review.md) identify possible changes of meaning and omissions. Verify critical quotations against print. Source images are excluded.

[Genre verification](output/phase6/Helium_review.md) reports 553/708 linked regions agreeing with Helium and 446/708 agreeing with rules. Regions may share an item and linkage is selective. Telegram precision was 92.2% and chronicle precision 35.4% on these records. Treat genre exports as candidate collections. Check the target genre before estimating prevalence or relying on rare classes.

## Verify the edition

Run **python verify.py** from the extracted folder using Python 3.11 or newer. It checks SHA-256 digests, inventory totals, five copies of the labels, and benchmark counts offline. The internal manifest covers every file except itself. The separate deposit manifest covers the ZIP and standalone PDF.

For deeper checks, run **python output/review_checks.py** and **python output/phase6/check_helium.py** on a scratch copy. The second writes a review table. The first checks scan existence only when the benchmark image directory is present. The collection includes frozen results and selected research scripts. Historical acquisition and inference scripts may expect the original directory structure, additional dependencies, external archives, model credentials or paid services. They are unnecessary for reading or verification. Never run them as part of opening this edition.
""")
write(C/'DATA_DICTIONARY.md',"""# Data dictionary and linkage guide

Paths below are relative to Scans and Transcription/processed unless prefixed by the package root. Read text as UTF-8 with optional BOM. TSV files have headers. JSONL has one JSON object per line. Keep IDs as strings and preserve leading zeros.

## Identifiers and calendars

| Table or field | Meaning |
|---|---|
| metadata/titles.tsv | One row per title_id, N01 through N07. Original title, transliteration, language, historical affiliation, source archive, columns and coverage. Affiliation describes a title, not the views of each contributor. |
| metadata/issues.tsv | One row per issue_id. Join to titles by title_id. issue_number is the printed number. Use the full ID to disambiguate editions. |
| date_julian, date_gregorian | Parallel ISO dates in Old and New Style. Use date_status to handle uncertain or absent dating. Dates differ by 13 days in this period. |
| language_iso, orthography_layer | ru or uk and the editorial spelling convention. Individual items can quote other languages. |
| edition, quality_tier, quality_flags | Regular, morning or evening edition and structural diagnostics. Warnings can reflect dates, numbering or low word counts. Passing does not certify transcription accuracy. |
| scan_available, scan_path_rel, scan_page_ref | Source inventory fields. Use prereform/reading_v2/page_status.tsv for the newer page locator inventory. Image paths and historical script paths document provenance and can point outside this deposit. |
| metadata/items.tsv | One row per item_id. Join to issues by issue_id and to normalized JSONL by item_id. page_id groups records within an issue. page_number and item_seq order records. |
| headline, word_count, char_count | Heading and normalized text counts. Empty headings are allowed. Sum word_count once per item. |
| illegible_count, pre_reform_chars, has_clean_error, has_truncated | Recorded text diagnostics. A zero only indicates absence of that marker. |

Example **kyiv1917-N01-19170301-i060-p01-a001** identifies the first item on page 1 of issue 60 of N01. Use stored fields for joins. A printed article can span records and a record can include several pieces.

## Genre fields

The original item_type (XML type) remains the rule label. item_type_regex repeats it explicitly. item_type_helium is the predicted primary class. model_version records the returned model string. The three independent flags use 1 for present and 0 for absent. They appear as integers in JSONL and strings in text formats. Markdown stores them in item comments. Join the original predictions at package root output/phase6/Helium/results/genres.tsv by item_id.

| Helium class | Interpretation | Items |
|---|---|---:|
| telegram | Wire or telegraphic dispatch | 18,455 |
| article | Article, argument or sustained report | 13,205 |
| chronicle | Brief event or local news entry | 10,590 |
| advertisement | Promotional or classified notice | 9,391 |
| masthead | Newspaper identity or issue heading | 2,733 |
| service | Administrative or service information | 2,682 |
| obituary | Death or memorial notice | 517 |

**mixed** records multiple genres (899). **boundary** indicates likely segmentation damage or column bleed (6,413). **uncertain** records insufficient evidence or classifier doubt (397). Some flags overlap. Excluding all three removes 7,443 items and leaves 50,130 with 8,202,654 words. The classification prompt is in output/phase6/Helium/helium.py. The compressed input snapshot and SQLite checkpoint support verification.

## Historical text and benchmark

The prereform directory retains diplomatic spelling. The XML preserves original slices. The reading_v2 copy trims selected exact overlaps. Consult its README and slice_review.tsv for the rules, failures and cuts. Join slices by slice_id and group by page_id. Fuzzy item-to-slice links cover 57,060 items. Keep the two layers separate when counting words.

Within tier2_benchmark, sample_manifest.tsv identifies the selected pages. regions.tsv supplies region_id, reading_order, item_type, linkage, continuation metadata and coordinates. x and y locate the top left in page pixels. w and h are pixel dimensions. polygon records the outline. PAGE XML and COCO describe the same benchmark. The prefill snapshot predates human correction. Blank links are possible. Some regions link to multiple items and vice versa.

698 editorial regions link to 444 distinct items. Ten ad regions add 27 items. The first linked ID per region gives the 708-row genre comparison. Expanding every link and excluding 20 items with conflicting labels gives 451 unique consistent items. See output/phase6/Helium/results/linked_regions.tsv and linked_metrics.tsv at package root. Do not sum item words over the region table.

The evaluation_v2 tables record diplomatic OCR scores. phase3_blind_check holds the independent review and adjudication. Package-root output contains the separate human reading-layer decisions, sample, geometry review and later inspection notes. Script names in the original metadata refer to their production locations. Archived Python sources are grouped by stage in pipeline_scripts.
""")
write(C/rel/'README.md',"""# Processed Kyiv newspapers

Start with the [edition guide](../../README.md), [field dictionary](../../DATA_DICTIONARY.md) or [offline reader](../../Explore.html). The normalized formats carry both classification systems. The historical layers and benchmark retain their original labels.
""")
write(C/'RIGHTS.md',"""# Provenance, rights and citation

This is a local release candidate. No distribution licence has been assigned in this copy. Confirm applicable terms separately for historical material, transcriptions and model outputs, annotations, documentation and software before public distribution. No permission to redistribute third-party assets is implied.

The source collections are identified in metadata/titles.tsv under Scans and Transcription/processed. The methods guide documents the NBUV and GPIB acquisition workflows. Scans, page crops and annotated image files are omitted. Locators and geometry remain for source identification. Original scripts may reference these files.

Cite the repository creators, dataset title **The 1917 Kyiv press**, version, repository and version DOI once assigned. For quotations include the original title, printed issue number, date and calendar, page, item or region ID, and text layer. For subsets record the classifier and flag exclusions. The candidate has no assigned DOI.
""")
write(C/'CHANGELOG.md',"""# Version 1.0-rc1 · 21 December 2026

- Consolidated seven title inventories, two transcription layers, structural diagnostics, page locators and original processing scripts. The diplomatic reading copy is a derivative for inspection.
- Included the 49-page six-system comparison, paired issue-level resampling code, blind 35-region review, adjudication and eight geometry checks. Original observations remain frozen.
- Preserved the 140 initial human checks. Documented a targeted secondary review of 16 unlinked items separately. T1-054, T1-055 and T1-120 warrant comparison with print before quotation. No silent text changes or score revisions were made.
- Joined Helium results to normalized TSV, XML, JSONL and Markdown by item ID. Retained the original rules, prediction checkpoint and linked-region metrics.
- Added the offline reader, scan-free methods guide, data dictionary and offline integrity checker. The deposit edition omits private correspondence, source images, credentials and manuscript drafts. The sample check can operate without image files.
""")

