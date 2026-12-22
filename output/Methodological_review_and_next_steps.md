# Kyiv 1917 historical press corpus

> **Status update · 21 December 2026.** Phase 3 and the 140 initial Tier-1 decisions are complete. The historical instructions and pending checks below describe an earlier stage. Resume from the [Phase 6 log](phase6_action_log_2026-12-21.md) and [scan recheck](phase6/Review.md).

## Methodological review and publication plan

21 December 2026 · JOHD Discussion Paper · Scoring v2 · Phase 3 complete

**Recommendation.** Proceed toward submission with a focused audit of the normalized reading text and corrections to the interpretation of the benchmark. Keep the present genre labels explicitly experimental until they have been evaluated at item level. If the release promises clean genre-specific collections, validate that functionality before making the claim.

The [JOHD Discussion Paper template](https://www.overleaf.com/latex/templates/johd-discussion-paper-template/xphnthfxgmmk) invites discussion of methods, challenges and limitations in humanities data processing. The strongest contribution here is showing how researchers can determine which representation of a historical newspaper supports a particular use. The additional checks below are recommendations, not journal requirements.

## 1. What the evidence supports

The collection covers seven Russian- and Ukrainian-language Kyiv newspapers from 1 March through 1 November 1917 Old Style, with one undated issue retained. The 832 issues contain 3,519 pages, 57,573 segmented items and 9,731,349 normalized words. Stable identifiers connect two representations. The 24,079 diplomatic slices preserve historical spelling as recognized by the OCR workflow. The reading text incorporates stitching, deduplication, segmentation and language-specific normalization. Russian spelling is modernized. Ukrainian normalization preserves period grammar and vocabulary.

| Research use | Evidence available | Remaining uncertainty |
|---|---|---|
| Locate a short passage | Local best-span character error rate (CER) and word error rate (WER) | Real search queries and missed results |
| Recover vocabulary | Page bag-of-words recall, precision and F1 | Duplication and omissions after cleaning |
| Read continuous text | Strict page CER on diplomatic output | Reading order after stitching |
| Quote print or study historical spelling | Scan-linked diplomatic reference | Check letters and boundaries against images |
| Count names, dates or terms | Normalized text and structural diagnostics | Preservation of content during normalization |
| Filter by genre | Rule-based item labels | Precision, recall, mixed items and missing material |

### Evaluation design

The six OCR configurations used pretrained models. No supervised train/validation/test split is needed for a fixed workflow comparison. Call the 49 pages a **stratified evaluation benchmark**. Reserve ‘held-out’ for decisions demonstrably made independently of those pages. Document any prompt changes, preprocessing choices, retries, passage-length choices and scoring changes informed by inspection of the benchmark. Future prompt development and few-shot example selection should use separate issues from the final test set.

The benchmark contains seven pages per newspaper from six issues each, with 42 issues in total. Of 818 reviewed regions, 763 editorial regions supply 117,742 tokens and 866,614 characters under scoring v2. The 55 grouped advertisement regions are layout annotations. The benchmark covers 1.39% of corpus pages. Scan availability, quality filters and the concentration of 42 pages on page numbers 1–3 limit generalization to back pages, missing scans and more difficult material. Word-share weighting adjusts title composition only.

### Interpretation of OCR results

| Workflow | Local CER | WER | Strict page CER |
|---|---:|---:|---:|
| Stage-1 slices | 7.62% | 13.26% | 60.50% |
| Whole-page Gemini 3.7 | 9.96% | 18.11% | 13.00% |
| Title-matched whole page | 17.56% | 29.66% | 24.99% |
| Whole-page Gemini 2.5 | 19.21% | 33.28% | 26.49% |
| Tesseract on human crops | 13.67% | 47.42% | 13.63% |
| Full-page Tesseract | 40.28% | 66.71% | 48.02% |

Local scores use independently matched pieces targeting 250 characters, except for direct human-crop Tesseract scoring. Matching permits reuse of output spans. Duplication and wrong order can therefore coexist with low local error. Stage-1 recovered 92.56% of bag-of-words tokens but left 23.40% of output uncovered. Whole-page 3.7 recovered 88.11% with 2.07% uncovered. Report the piece-size sweep alongside these scores. At 1,000 characters the ranking changes, with Stage-1 at 10.83% and whole-page 3.7 at 9.87%.

The sliced workflow produced fewer pooled local edits, especially on N01–N03, which contribute about 79.6% of normalized corpus words. Whole-page 3.7 produced fewer local edits on 37 of **all 49 pages**. The compact titles account for only 28 pages. Removing N02 narrows the pooled comparison to 6.46% versus 6.57%. Excluding the two N02 repetition-loop pages yields **15.09% local CER** for the title-matched comparator and 7.86% for Stage-1 on the same 47 pages.

Layout, scan quality, typography, newspaper, model version, preprocessing and masking vary together. Describe the observed association with format and compare implemented workflows. Isolating a causal effect of slicing would require matched models, prompts, decoding, masking and image preparation. Human-crop Tesseract also changes image scale and segmentation mode, so its improvement cannot be assigned solely to layout detection.

### Additional paired uncertainty analysis completed 21 December

The [reproduction script](review_checks.py) aggregates local character edits and reference lengths by issue. Each of 10,000 replicates samples six issues with replacement within each of seven titles, retaining all pages of each selected issue and pairing systems on the same draws. It recalculates the pooled rate from sums for each system. Seed 1917. Intervals are the 2.5th and 97.5th percentiles. Negative differences favor slicing.

| Stage-1 minus comparator | Observed CER difference, percentage points | Approximate 95% bootstrap interval |
|---|---:|---:|
| Whole-page Gemini 3.7 | −2.34 | −5.70 to +0.93 |
| Title-matched whole page | −9.94 | −14.77 to −4.80 |
| Full-page Tesseract | −32.66 | −40.10 to −25.33 |

The first interval includes zero. Report the observed advantage over 3.7 with uncertainty and the variation across titles. The other two comparisons favor slicing throughout their respective intervals. Six issues per title and purposive selection limit inference. These intervals describe sensitivity to the sampled issues, without accounting for selection bias, reference error or model rerun variability.

## 2. Independent reference audit

Of 763 editorial regions, 564 retained the pre-fill and 199 were edited. The audit covered 35 independently transcribed boxes, five per title, sampled from 238 unchanged non-masthead boxes of 15–95 tokens. That frame contains 11.0% of reference characters. The second annotator worked from scans without seeing the reference. The return was locked before comparison. Scan adjudication classified 163 differences as 96 blind transcription slips, 55 pre-fill errors and 12 ambiguous readings.

- Retaining ambiguous print gives **1.742% weighted residual CER** (approximate 95% interval 0.335%–3.618%) and **3.655% WER** (1.963%–5.680%).
- Adopting ambiguous blind readings gives 1.775% CER and 4.160% WER.
- Sample 28, N07-i001-p01-r006, accounts for 357 of 437 character edits. A 248-pixel expansion left its recorded text incomplete. Retain it in the primary estimate. Excluding it yields 0.473% weighted CER and 2.631% WER as an influence diagnostic.

Avoid a headline claiming 98.26% accuracy across the reference. Long regions, edited boxes and mastheads fall outside the audit frame. Shared errors can escape both readers. The edited-region comparison is informative but cannot rule out pre-fill bias. A future audit could sample those excluded groups separately.

### Geometry and layout

The 818 human-reviewed boxes support localization, ad masking, cropping, reading order, blind checking and PAGE XML/COCO reuse. The other 3,470 pages have text segmentation only. IoU against manual boxes would be appropriate for a claim about automatic layout detection. No such evaluation is necessary for the current contribution. Even a correct box can carry incomplete text.

The [geometry queue](geometry_priorities.tsv) has 69 rows. Start with one correspondence check and seven marked ‘Review first’, then triage 61 boundary checks. Verify the region pairing before interpreting the shift. Compare the first and last printed lines with the recorded text. Record decisions and corrections separately, preserve frozen v2 scores and version any revised reference. Future annotation software should flag material boundary edits for renewed transcription review.

## 3. Validate the normalized reading layer first

XML integrity, repair logs and linkage coverage cannot establish that reconstruction preserved the printed content. This is the most important remaining gap for historians using the 9.73-million-word reading text.

The [prepared sample](Tier1_audit_sample.tsv) contains **140 pending checks** drawn from the 49 benchmark pages. Each title contributes ten editorial regions and ten Tier-1 items, independently sampled without replacement within each direction. The same underlying passage may appear in both directions. All scan filenames were checked. No human fidelity judgments have been recorded.

| Direction | Checks | Without an existing link | Main question |
|---|---:|---:|---|
| Editorial region to Tier-1 | 70 | 7 | Was the printed material retained and correctly reconstructed? |
| Tier-1 item to scan | 70 | 16 | Can the entire item be traced to the printed source? |

Missing links are investigation prompts. An item may be present under another ID, span columns, belong to grouped ads or fall outside the reference. Locate it on the full page before recording an omission or addition.

1. Read the scan, diplomatic region where available and normalized passage. Check neighboring columns, continuations and related IDs. Avoid treating a partial box as a complete article.
2. Judge each link as correct, partial, incorrect, uncertain or absent. Record corrected candidate IDs separately. Evaluate coverage and correctness separately. The corpus-wide 57,060/57,573 item-to-slice links also need their own check if a precision claim is made.
3. Record omissions, additions, substitutions, reading-order errors, mixed genres, erroneous joins or splits, duplicated passages and inappropriate normalization. Mark affected names, dates, money and numbers. Distinguish accepted orthographic changes from substantive edits.
4. Save evidence with scan ID, brief transcription, relevant item ID, severity and reviewer. Use ‘unassessable’ for unreadable or unresolved evidence. Report denominators by direction, counting only eligible passages for specific checks such as numeral preservation.
5. Report the two directions separately. These targeted observations do not estimate errors across unscanned issues. For a normalized CER study, prepare an independent reference following the Russian and Ukrainian editorial policies.

## 4. Genre classification and sub-corpus extraction

### Verified linkage correction

Joining the current region inventory to the item inventory, splitting comma-separated IDs, gives the following counts.

| Region class | Regions | Linked regions | Distinct Tier-1 items |
|---|---:|---:|---:|
| Editorial | 763 | 698 | **444** |
| Advertisement | 55 | 10 | **27** |
| Total | 818 | 708 | **471** |

Correct the manuscript and briefing wherever 471 items are attributed to editorial regions alone. The 708 linked regions are dependent observations. Seven regions list multiple IDs. First-ID agreement is 446/708 (63.0%). Allowing any matching linked ID yields 449/708 (63.4%). Twenty Tier-1 IDs link to regions with conflicting genres. Inspect these for bad links, mixed content and segmentation errors before using them as labels.

| Human label | Regions with one linked ID | Regex matches | Within-label agreement |
|---|---:|---:|---:|
| Article | 339 | 294 | 86.7% |
| Telegram | 230 | 126 | 54.8% |
| Masthead | 32 | 14 | 43.8% |
| Chronicle | 56 | 7 | 12.5% |
| Service | 34 | 3 | 8.8% |
| Advertisement | 5 | 1 | 20.0% |
| Obituary | 5 | 0 | 0.0% |
| Total | 701 | 445 | 63.5% |

These are conditional region diagnostics. Repeated items, low ad linkage, grouped ads and sparse minority classes prevent corpus-wide genre estimates. The automatic article category absorbs other genres. The 64.8% labelled article share describes the existing rules, not independently established prevalence.

### Proposed evaluation before full-corpus inference

1. Write bilingual guidelines for the seven genres. Mark mixed content, segmentation failure and uncertain cases separately. Retain the existing regex labels unchanged.
2. Build a benchmark of unique Tier-1 items. Start with 350–450 randomly or proportionally sampled items plus 150–250 enriched cases from rarer genres and difficult pages. Include issues outside Tier-2 and back pages. Treat 40–50 examples per important minority class as a diagnostic target and expand sampling if needed. Keep enriched results separate unless using defensible inclusion weights.
3. Reuse existing labels only after verifying whole-item correspondence. Have reviewers assign labels independently of classifier predictions. Double-check a subset and adjudicate disagreements.
4. Compare the existing rules and a fixed zero-shot LLM prompt. Develop few-shot examples on separate issues. A TF-IDF linear classifier is an optional supervised baseline requiring training data. Keep related issues and duplicates out of the final test when developing prompts or fitting models.
5. Report class support, confusion matrix, precision, recall, F1, macro-F1, accuracy and uncertainty. Examine language and title where counts permit. Measure contamination by words as well as by items. High precision supports clean extracts. Recall matters for studying genre frequency.
6. Run all 57,573 items only after the pilot supports the intended use. Archive model and prompt versions, item IDs, original and proposed labels, review status and flags. Allow conservative extraction that excludes unresolved items. Audit a fresh sample of exported collections.

## 5. Publication sequence

**Before submission** — Reconcile the manuscript counts and wording, complete the priority geometry checks and reading-layer audit, report uncertainty, and document the limits of scan coverage and genre filtering. Prepare a reproducible deposit with rights information for scans and derived data, stable IDs, data dictionary, code, versions, checksums and citation metadata. Test reuse from a clean directory.

**If clean genre extraction is central to this release** — Complete the item-level pilot and inspect sample exports before advertising that use. Otherwise release the rules as provisional metadata and reserve systematic genre classification for a follow-up study.

**Possible follow-up** — Examine how classification and segmentation errors alter estimates of political vocabulary and genre frequency across newspapers. Automatic layout detection and custom OCR training are separate research questions.

## Evidence and reproduction

- [Discussion draft](manuscript/Kyiv_1917_JOHD_Discussion_Draft.md) and [co-author briefing](pdf/Kyiv_1917_coauthor_brief_v2.pdf)
- [Methods guide](pdf/Kyiv_1917_methods_v2.pdf) and [scoring v2 report](../Scans%20and%20Transcription/processed/tier2_benchmark/evaluation_v2/tier2d_evaluation_report.md)
- [Blind audit report](../Scans%20and%20Transcription/processed/tier2_benchmark/phase3_blind_check/phase3_blind_check_report.md)
- [Region inventory](../Scans%20and%20Transcription/processed/tier2_benchmark/regions.tsv) and [item inventory](../Scans%20and%20Transcription/processed/metadata/items.tsv)

Run `python output/review_checks.py` from the workspace root with Python 3.11 or later. It reads the local inventories and box scores, prints the bootstrap and linkage diagnostics, and creates the sample only if absent. Keep review judgments in a separate file. The original manuscript, reference and source data remain unchanged.
