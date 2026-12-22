# N06 diagnostic cleanup and OCR sensitivity analysis

22 December 2026 · Working comparison against 1.0-rc1 · 49 pages from 42 issues · 763 editorial regions

**Recommendation.** Use the cleaned Stage 1 results in the next manuscript and release. Retain the original scores as a sensitivity check. The effect is large for sequential text and small for local recognition. The cleaned files here have not been merged into the release.

## What changed

Each of the 184 N06 pages across 46 issues ended with a diagnostic block listing disagreements between two OCR passes. These blocks contained 1,228,098 of the 3,906,995 characters in the XML slice text (31.43%). We removed only the marked blocks. The original page separators, slice IDs, item links, reference text and cached comparator predictions were retained. Each removed block was stored separately with its slice ID. Restoring it at the recorded offset reproduced the source XML tree. The Markdown was checked for exact agreement outside those blocks.

The benchmark scorer reads the diplomatic XML directly. We also cleaned the corresponding search records and Markdown. The same marker was absent from all other titles’ diplomatic XML and from N06 normalized Markdown, XML and item JSONL. That marker check cannot rule out unrelated transcription errors. No fresh OCR or visual verification of the scans was performed.

## Results

CER is character error rate. Lower values mean fewer edits per reference character. Values below are pooled by reference characters.

| Scope | Local CER before | Local CER after | Sequential CER before | Sequential CER after |
|---|---:|---:|---:|---:|
| N06, seven pages | 3.16% | 3.70% | 77.04% | 14.98% |
| All 49 pages | 7.62% | 7.68% | 60.50% | 53.80% |

All seven affected benchmark pages improved on sequential CER. The cleanup removed 58,105 sequential edits across 867,174 page-reference characters. The change was −6.70 percentage points (95% paired interval −8.47 to −4.82). Sequential CER also reflects omissions, insertions, repetitions and ordering. It cannot isolate the effect of reading order.

Local matching instead searches a page for the best candidate span for each reference chunk. Of 392 N06 chunks, 49 changed edit counts. Nine of those had originally matched within the removed tail. Four accumulated 678 additional edits after cleaning, while improvements elsewhere offset part of that increase. The net change was 500 more local edits across 866,614 reference characters (+0.058 percentage points, 95% paired interval +0.010 to +0.109). Removing diagnostic text can therefore expose additional local errors.

### Sequential CER by title

| Title | N01 | N02 | N03 | N04 | N05 | N06 | N07 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Original | 96.38% | 82.43% | 31.29% | 27.71% | 33.62% | 77.04% | 19.98% |
| Cleaned | 96.38% | 82.43% | 31.29% | 27.71% | 33.62% | 14.98% | 19.98% |

### Local CER against uniform whole-page Gemini 3.7 Flash

The cleaned workflow scored 7.68% locally against 9.96% for the comparator. Sequentially it scored 53.80% against 13.00%. The overall local interval includes zero. Avoid a claim of general superiority.

| Sample | Cleaned Stage 1 minus whole-page 3.7, percentage points | 95% interval |
|---|---:|---:|
| All pages | −2.28 | −5.65 to +0.99 |
| Broadsheets, N01–N03 | −6.02 | −11.13 to −1.06 |
| Compact sheets, N04–N07 | +3.70 | +1.47 to +6.54 |
| Excluding N02 | −0.04 | −2.32 to +2.63 |

The format and omission analyses are exploratory. Differences in models, scans and preprocessing limit causal interpretation. Following the existing review script, we sampled six issues with replacement within each included title, keeping paired pages and workflow results together. Each of 10,000 replicates used pooled integer edit counts and reference lengths. The 95% percentile intervals use inclusive quantiles and seed 1917. These intervals describe within-title issue variability, with the seven newspapers held fixed.

## Suggested manuscript wording

> We excluded OCR pass-disagreement logs from all 184 N06 pages before scoring. Across 49 benchmark pages, this reduced sequential character error rate from 60.50% to 53.80%. Local error rose from 7.62% to 7.68%, as some reference passages had matched text in the logs.

## Files and reproduction

- [Title results](by_title.tsv), [paired intervals](intervals.tsv), [page edits](sequential_edits.tsv) and [changed local matches](changed_chunks.tsv).
- [Original run](baseline/evaluation_v2/summary_systems.tsv), [clean run](cleaned/evaluation_v2/summary_systems.tsv) and [baseline checks](baseline_checks.tsv). The original scorer retains legacy labels including “title-matched” and the N01 model default. These labels do not establish provenance. Use the revision log for attribution.
- [Removal offsets](removals.tsv) and [diagnostic blocks](diagnostics.jsonl) are private audit material. Offsets count Unicode characters in parsed slice text, starting at zero.
- [Cleaned N06 files](cleaned/prereform/) contain only the affected title. The search file is an N06 subset keyed by slice ID. Never replace the full seven-title search file with this subset. Relative links assume the corpus directory structure.
- [Input hashes](input_hashes.tsv) and [output hashes](output_hashes.tsv) identify the principal scoring files and derived artifacts.

Run the following in order from this directory with Python 3.12, Pillow 13.0.0 and RapidFuzz 3.14.7. The evaluation scripts and caches come from the existing local project. The scorer writes into temporary directories and this review folder only.

```text
python -B rescore.py
python -B trace_matches.py
python -B compare.py
python -B verify.py
```

Before release, apply the same exclusion at the diplomatic build step, regenerate dependent counts and the full search file, refresh reader exports, synchronize the manuscript and methods, and rebuild the archive and checksums. Keep the source transcriptions unchanged.
