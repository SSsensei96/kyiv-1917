# Technical corrections and adjudication handover

> **Status update · 21 December 2026.** Phase 3 and the 140 initial Tier-1 decisions are complete. The historical instructions and pending checks below describe an earlier stage. Resume from the [Phase 6 log](phase6_action_log_2026-12-21.md) and [scan recheck](phase6/Review.md).

18 December 2026 · Kyiv newspapers, 1917

**Continue the existing adjudication.** If the editor was already running, finish saving any current decision, close the old server and open the updated editor using the same project environment. It starts on the first incomplete sample. Do not import or lock the file again. There is no need to redo the 76 saved decisions.

## Where to resume

From the project root, in the environment used for the original review, run

```powershell
python -B pipeline_scripts/05_tier2_benchmark_and_annotator/run_phase3_blind_check.py --open
```

Select **Preview full reading** to review how adjacent decisions fit into a sentence. While a decision is pending or uncertain the preview retains the reference. Check samples 6 and 12 for word divisions, 27 for printed table contents and 28 for the added lower lines. The other pending samples are 18–26 and 29–35. At the time of the update there were 87 differences open in 20 boxes. One of the 15 complete boxes was an exact match. The decision log and initial snapshot are untouched.

**Compute Bootstrap Report** refreshes the report. Until all decisions are recorded, it gives raw disagreement only in the summary. For a read-only check use `python -B output/check_adjudication.py`. The [current audit](../Scans%20and%20Transcription/processed/tier2_benchmark/phase3_blind_check/phase3_blind_check_report.md) is a snapshot, not a live counter.

## What changed and why

| Change | Reason and verification |
|---|---|
| Whole-box score | The old method could count a split word several times. Sample 12 produces 50 edits when word segments are scored separately and six when read as a whole. The updated scorer first joins the selected readings, then computes character and word distances once. |
| Stable alignment | Added a fingerprint of the sample, normalized strings and word alignments. Scoring checks the lock against the log, box coordinates, unique IDs and decision keys. Re-locking and empty custom readings are blocked. No word differences were renumbered. |
| Table cleanup | Version 2 ignores Markdown delimiters and alignment codes when scoring. The original display and decisions are retained. The text comparison preserves printed dashes, prices and historical letters. The two affected editorial references lost a total of 78 formatting tokens. |
| Statistical reporting | Kept the original 238 eligible boxes selected using the original 15–95 token rule. Recomputed lengths after removing formatting, giving 95,010 characters and 12,387 tokens. The primary estimate weights title ratios by eligible characters or tokens. Box-share weighting is secondary. The original code already used character weights. The memo had described box weights. |
| Uncertain print | Report two complete readings, one retaining the reference and one taking the blind reading for ambiguous spans. These are sensitivity checks. An alleged upper bound and midpoint implied more certainty than the scans support. |
| Corpus metadata | Supplied the correct language code and corrected file-relative paths in 832 diplomatic XML and 832 Markdown files. Changed the builders so new exports retain these fixes. Compared the text bodies to their backups. |
| Scan availability | A path can point to an empty folder or a folder holding only a transcription. Of 427 original directory/file matches, 416 have at least one located scan page. The scan index now checks for images and recognizes both Page_001.jpg and page_01.jpg. All 49 benchmark page locators agree with the original manifest. |
| Repeated or missing material | Built a separate [reading copy](../Scans%20and%20Transcription/processed/prereform/reading_v2/README.md). It suppresses 48 failed service responses and trims 6,397 repeated tokens at 156 exact boundaries. Source slices remain intact. This copy is for inspection and search. Its accuracy has not been established by the benchmark. |
| Region review | [Compare 69 pairs on the scan](Region_review.html) or open the [priority list](geometry_priorities.tsv). One match has a different region ID, seven others have IoU below 0.8 or an edge shift of at least 50 pixels. These are triage rules, not verdicts. The remaining 61 pairs have smaller changes. The HTML requires the local image folder. |
| Reproducibility | Updated both script locations, corrected the reported retry temperature to 0.25, separated the earlier outputs, and added five automated tests. The evaluator now fails on missing Tesseract cache keys instead of treating missing results as empty predictions. |

## Measured effect

All six archived system configurations were rescored offline over 49 pages, with no external model calls. Raw text comparisons and template changes do not alter any reader’s decisions.

| Measure | Prior version | Version 2 |
|---|---:|---:|
| Editorial reference characters | 866,842 | 866,614 |
| Editorial reference tokens | 117,820 | 117,742 |
| Sliced pipeline local CER, target 250 | 7.64% | 7.62% |
| Uniform 3.7 whole-page model local CER | 9.98% | 9.96% |
| Title-matched whole-page model local CER | 17.58% | 17.56% |
| Sliced pipeline sequential page CER | 60.53% | 60.50% |
| Uncovered sliced output | 23.41% | 23.40% |
| Weighted raw blind character disagreement | 2.85% | 2.65% |
| Weighted raw blind token disagreement | 9.00% | 8.61% |

The small change in system scores leaves the interpretation intact. Short local matches favor slices. Uniform 3.7 wins on 37 of 49 pages by local edit count and has lower sequential error. Uncovered text can include poor alignment or ads. It cannot be labeled entirely as duplication.

The revised raw blind comparison is 642 edits over 14,075 characters before title weighting. The weighted estimate is 2.65% with an approximate interval of 1.17–4.59%. It includes disagreement on both sides, with 360 of the 642 unweighted edits in sample 28 alone. This is **not the final reference error rate**. A complete transcription can still share errors with the reference.

## Remaining source limitations

- 48 error responses affect ten pages. Nine have no surviving transcription in the derived copy. Only two of the ten have a local image locator, both in N02 issue 218. They need fresh transcription with recorded provenance. No missing words have been inferred from modernized text.
- 119 cut markers occur on 74 pages in 70 issues. Some are annotations of broken text. Fifteen flagged pages have a scan locator. The [page inventory](../Scans%20and%20Transcription/processed/prereform/reading_v2/page_status.tsv) distinguishes these from failed calls. It records 894 located pages across 416 issues, including 108 issues with a locator for every page. A locator is not a visual quality check.
- The existing issue inventory remains the historical record of matched paths. Use the new page inventory for access claims and exclusions. Do not rebuild the frozen reference or rerun the sampler to resolve a missing source.
- Geometry decisions, ambiguous readings, omitted passages and approximate overlaps require review. Do not revise frozen PAGE XML during adjudication. Record approved corrections in a later reference version with its own change log and rerun evaluation against that version.

## Current files and rollback

Use the [v2 methods guide](pdf/Kyiv_1917_methods_v2.pdf) and [versioned evaluation](../Scans%20and%20Transcription/processed/tier2_benchmark/evaluation_v2/tier2d_evaluation_report.md). The earlier PDF, December 7 review, December 8 Word memo and original evaluation folders describe prior stages.

The [backup](../backups/before_technical_fixes_20261218.zip) contains all 4,991 pre-change files under processed, pipeline_scripts and output, plus root files. Original scan and source-transcription directories were outside the edited tree and were not copied. Every member was checked against its original and the [SHA-256 manifest](../backups/before_technical_fixes_20261218.sha256.json). The ZIP digest is `d26e485c10cafc174a0a3f5f5ae0f87e86b64c4b4152a8d7471ed04e4459fe40`. Store privately because it includes the blind return. To recover, extract to a separate folder and restore only the intended files. Preserve newer decisions.

Tests ran with Python 3.12 and RapidFuzz 3.14.7 using a workspace-local installation. The original Python 3.14 environment was inaccessible to this session. Both bundled script paths were checked. There were no paid inference calls, live editorial writes or new human verdicts.

```powershell
python -B pipeline_scripts/05_tier2_benchmark_and_annotator/test_scoring_v2.py -v
python -B pipeline_scripts/05_tier2_benchmark_and_annotator/run_phase3_blind_check.py --score
python -B pipeline_scripts/05_tier2_benchmark_and_annotator/evaluate_tier2_benchmark.py
python -B pipeline_scripts/04_corpus_curation_and_alignment/build_reading_v2.py
```

The last three commands refresh their respective outputs. Close any older editor instance before starting a new one. The historical scores remain in `evaluation/`. Use the same RapidFuzz release for alignment reproducibility.
