# Slices against whole pages, same model

22 December 2026 · Offline comparison from saved scores · 49 pages, 42 issues, 763 editorial regions

**Collaboration note, 22 December 2026.** This is the original review memo. Use “reported initial model” in the paper, and [the current draft](../manuscript/Kyiv_1917_Data_and_Methods.docx) for interpretation. The N05 count below now agrees with the [page-ending test](check_n05.py).

**Finding.** With the model held constant, slicing gave a local character error rate (CER) 10.99 percentage points lower than reading the whole page at once (95% interval 5.79 to 15.86). The gain comes mainly from a few dense broadsheet pages. The median page differed by 0.24 points. Slicing did not help the compact sheets as a group.

**Status.** This analysis was planned after the scores were known. Call it exploratory in the paper.

## Which runs are compared

| Titles | Model on slices and on whole pages | Evidence for the slice model |
|---|---|---|
| N01, N02 | Gemini 2.5 Flash | Curator's account. The raw files name no model. |
| N03, N04, N07 | Gemini 2.5 Flash | Named in the scripts and in every raw file sampled |
| N05 | Gemini 2.5 Flash, with some columns re-read by Gemini 3.7 Flash | Named in the raw files sampled. The repair script names 3.7. See below. |
| N06 | Gemini 3.7 Flash | Named in the script and in every raw file sampled |

Slice scores are the cleaned ones from `../n06_review/`, with the N06 logs removed. This replaces the "title-specific" comparison for this question, because that run read N01 with Gemini 3.8 Flash.

**N05 repairs.** `patch_truncated_rabochaya.py` re-read truncated columns with Gemini 3.7 Flash and left the file headers unchanged. When it replaced the last column on a page, it also dropped the `---` line that closes the page. In the raw files that line is missing on 59 of 670 N05 pages, in 58 issues, against 1 of 249 N04 pages, which had no such step (`check_n05.py`, `page_endings.tsv`). An earlier version of this note said 65 pages in 59 issues. It counted the reading copy, where six pages of nos. 169 and 170 are blank because the OCR call failed. Repairs to other columns leave no trace, and a missing line alone does not prove a repair. One benchmark page is among them, no. 165, p. 4. Removing it barely changes the result.

## Results

Differences are slices minus whole page, in percentage points. Negative values favour slicing.

| Pages | Slices | Whole page | Difference | 95% interval | Pages where slices win |
|---|---:|---:|---:|---:|---:|
| All seven titles | 7.68% | 18.67% | −10.99 | −15.86 to −5.79 | 28 of 49 |
| Broadsheets, N01–N03 | 9.16% | 27.81% | −18.66 | −25.95 to −10.65 | 16 of 21 |
| Compact sheets, N04–N07 | 5.32% | 4.05% | +1.27 | −1.41 to +4.15 | 12 of 28 |
| N01 | 7.01% | 18.64% | −11.63 | −15.86 to −4.47 | 6 of 7 |
| N02 | 11.28% | 36.84% | −25.56 | −41.38 to −7.22 | 4 of 7 |
| N03 | 8.67% | 25.85% | −17.18 | −27.94 to −4.07 | 6 of 7 |
| N04 | 3.17% | 3.30% | −0.13 | −1.01 to +1.17 | 4 of 7 |
| N05 | 1.72% | 7.32% | −5.60 | −13.13 to −0.91 | 7 of 7 |
| N06 | 3.70% | 2.44% | +1.26 | +0.70 to +2.06 | 1 of 7 |
| N07 | 14.12% | 3.40% | +10.72 | +1.43 to +21.36 | 0 of 7 |

`intervals.tsv` also holds the same rows against uniform whole-page Gemini 3.7 Flash.

## How far the result depends on particular pages

| Check | Difference | 95% interval |
|---|---:|---:|
| Original N06 text, before log removal | −11.05 | −15.90 to −5.86 |
| N03–N07 only, where raw files name the model | −4.47 | −9.21 to +0.43 |
| Without the two resampled N02 outputs | −8.38 | −13.06 to −3.42 |
| Without N05 no. 165, p. 4 | −11.10 | −16.00 to −5.74 |
| Without N02 | −6.36 | −10.08 to −2.24 |
| Without the nine pages differing by over 20 points | −2.51 | not given |

- **The overall interval depends on N01 and N02.** Without them it includes zero. Their model rests on the curator's account.
- **Nine pages differ by more than 20 points.** Slicing wins eight of them, seven being broadsheets. It loses one, N07 no. 1, p. 1, where slices missed long articles. Choosing pages by their result biases any interval, so none is given.
- Leaving out any other single title keeps the interval below zero. See `sensitivity.tsv`.

## Limits to state in the paper

1. The whole-page 2.5 images were reduced to 2,048 pixels on the long edge. The comparison tests slicing and higher effective resolution together.
2. The slices and the whole pages were read on different dates with different prompts.
3. The whole-page 3.7 settings for N06 were not recorded.
4. Two N02 whole-page outputs looped at temperature 0 and were resampled at 0.25.
5. Some N05 columns were re-read with Gemini 3.7 Flash, so that title is not purely 2.5.
6. Each title contributes six issues, so the title intervals are rough. They describe variation between issues, with the seven titles held fixed.
7. Local CER does not measure reading order. Sequential CER still favours whole-page 3.7 (13.00% against 53.80%).

## Suggested wording for §5

> In an exploratory comparison that held the model constant, slicing reduced local character error from 18.67% to 7.68% (difference −10.99 percentage points, 95% interval −15.86 to −5.79). The gain was concentrated in the broadsheets (−18.66 points) and absent from the compact sheets as a group (+1.27 points, −1.41 to +4.15). It was also uneven across pages, with a median difference of 0.24 points. Slicing appears mainly to prevent large failures on dense pages. Whole-page images were reduced to 2,048 pixels, so the comparison cannot separate slicing from resolution. For *Kievlyanin* and *Kievskaya Mysl*, the model used on slices is known from the curator's account.

## Files and reproduction

Run `python -B same_model.py` from this folder with Python 3.9 or later. It needs no packages and takes a few seconds. It reads `../n06_review/` and rewrites the four TSV files here.

- `intervals.tsv` has the results table. `sensitivity.tsv` has the checks. `by_page.tsv` has all 49 pages.
- `hashes.tsv` fingerprints the inputs, the script and the results.

Before reporting, the script confirms the region, page and character counts. It then reproduces the intervals against Gemini 3.7 Flash saved in `../n06_review/intervals.tsv`, and stops if they differ. The method follows `../n06_review/compare.py`: 10,000 paired resamples of issues within titles, seed 1917.
