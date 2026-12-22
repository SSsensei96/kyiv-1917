# Phase 6 · Scan review and genre diagnostics

21 December 2026 · Research notes for the Kyiv 1917 corpus

## What changed

The [initial decisions](../tier1_human_audit_decisions_final_20261221.json) record 115/140 checks without flags, including 63/70 region-to-item and 52/70 item-to-scan checks. All 16 items with no linked region had both structural flags. Five additional items had layout-only ad references. The two directions overlap and include seven shared item IDs. These are 140 checks on 45 pages.

The following is an **AI-assisted secondary inspection**, separate from the original human audit. I inspected scan excerpts, Tier-1 JSONL and available PAGE text. Missing links do not establish structural errors. Where a proposed reading materially differs, compare the scan again before adjudication. Do not replace the original rates with estimates from this targeted subset.

## Case notes for all 16 unlinked items

Region numbers below refer to the same page as the [sample ID](../tier1_preliminary_audit.tsv). A region may contain many separate Tier-1 items. See the [side-by-side viewer](Review.html) for scans and text. The [automatic candidates](unlinked_candidates.tsv) rank contiguous character matches after aggressive spelling folding solely to locate passages. Manual locators below take precedence, especially for ads without reference text.

| Audit | Scan location | Evidence and proposed disposition |
|---|---|---|
| T1-019 | N01 r002 end | The whole paragraph occurs in order within a larger block. Recheck the original pipe-bleed note against adjacent items. The item itself contains no pipe. |
| T1-034 | N02 r019 and r024 ends | A tax notice on the left joins the end of an unrelated dispatch on the right across a literal pipe. Retain the merge flag and check both continuations. |
| T1-054 | N03 r002, Vovchansk | **Meaning changed.** Print and PAGE have “одсунути українські курси”. Stage-1 and Tier-1 have “одсунути розгляд бюджету”. A proposal to defer Ukrainian courses becomes a proposal to defer budget consideration. Record an inherited substitution. |
| T1-055 | N03 r002, Franko concert | **Work title changed.** The scan splits “До України” across lines. PAGE agrees. Stage-1 and Tier-1 read “Дні України”. Flag for title adjudication. |
| T1-056 | N03 r008, above the ads heading | The editor and publisher form a separate imprint. Recheck its service label and identity. The scanned leaf shows 4 while the locator ends in p08. Preserve both numbering conventions. |
| T1-057 | N03 r028 | The education request is a discrete notice within a longer block. Its sequence appears intact. Inspect the verb in “щоб … з свого боку” and spelling separately. |
| T1-058 | N03 r043 | The editorial meeting announcement lies between two distinct notices. Its own printed sequence appears intact. |
| T1-059 | N03 r002 | The Konotop meeting notice is a contiguous match inside a larger chronicle. A difference in granularity explains the apparent split. |
| T1-060 | N03 r043 | The Prosvita meetings run consecutively before T1-058. Check punctuation and the boundary of the rubric separately. |
| T1-075 | N04 r019 | The election appeal occupies one boxed notice. Its list number 8 is present. Check classification as a political notice. |
| T1-076 | N04 r001 | The running head prints issue number before title. Tier-1 reverses them. Distinguish header order from merged articles. |
| T1-095 | N05 r016 | One book notice follows a shared advertising header. Review the author initial and the title against worn print. The grouped ad contains another notice. |
| T1-098 | N05 r025 | The theatre listing is one part of a grouped block. Check the damaged matinee title, omitted genre abbreviation and date layout separately. The exact title is uncertain. |
| T1-111 | N06 r001 and r002 | Running head joins a continuation. The first column follows the printed sequence up to the next heading. Review the boundary independently of order. |
| T1-118 | N06 r003 and r004 | An appeal at the bottom of column one joins “Наша печать” at the top of column two. Separate the next heading from the ad. |
| T1-120 | N06 r001 and r002 | **Paragraph missing.** After “возможно больше” the scan continues “Но этого не легко будетъ достигнуть” through “мобилизовать свои силы”. Tier-1 jumps to “Но тем энергичней”. The Stage-1 disagreement log records an empty first pass and the paragraph in pass two. Also check the opening fragment and header. |

### Source tracing

- [N03 issue 87, Stage-1](../../Scans%20and%20Transcription/processed/prereform/markdown/N03/kyiv1917-N03-19170713-i087_prereform.md) already contains the disputed readings in T1-054 and T1-055. The normalized layer carried them forward.
- [N06 issue 41, Stage-1](../../Scans%20and%20Transcription/processed/prereform/markdown/N06/kyiv1917-N06-19170511-i041_prereform.md) preserves the second reading in its pass comparison. The precise processing step responsible for the omission requires further tracing.

## Genre diagnostics

The first-ID rule reproduces 446/708 correct (63.0%, macro-F1 0.328). Removing seven multi-ID regions gives 445/701 (63.5%). Each linked region counts once, so one Tier-1 prediction can recur. These conditional measurements cannot establish item-level performance across the corpus.

| Region label | Support | Predicted | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|
| Advertisement | 10 | 6 | 16.7% | 10.0% | 12.5% |
| Article | 340 | 484 | 61.0% | 86.8% | 71.6% |
| Chronicle | 56 | 10 | 70.0% | 12.5% | 21.2% |
| Masthead | 32 | 28 | 50.0% | 43.8% | 46.7% |
| Obituary | 5 | 0 | undefined | 0% | 0% |
| Service | 34 | 4 | 75.0% | 8.8% | 15.8% |
| Telegram | 231 | 176 | 71.6% | 54.5% | 61.9% |

The 484 article predictions include 103 telegrams, 42 chronicles, 18 service notices, 12 mastheads, nine advertisements and five obituaries. First-ID agreement by title ranges from 47.3% for N02 to 82.0% for N05. Differences in label mix and linkage restrict comparison.

The [20 conflicting IDs](conflicts.tsv) include composite mastheads and service notices, datelines linked to articles, telegram bundles and chronicle headings. Separate competing definitions of the annotation unit from actual text corruption. Do not train a classifier using unadjudicated region labels for those items.

- [Confusion matrices](confusion.tsv) have human labels in rows and rule predictions in columns.
- [Precision, recall and F1](metrics.tsv) include per-title results, first-ID and single-ID sensitivity. NA indicates a zero denominator.
- Run [phase6.py](../phase6.py) with Python 3.11+ to regenerate the diagnostic tables. The script verifies the original SHA-256 and writes only derived files.

## Order of work

1. Review T1-054, T1-055 and T1-120 first. Record separate decisions for content, page order, item boundaries and link completeness. Keep the original JSON and scores frozen.
2. Revisit the remaining 13 records and the 20 conflicting item IDs. Record alternative explanations for group-to-item links. Recompute any revised results as a new version with an explicit change log.
3. Validate genre extraction on unique items with independent labels before running a corpus-wide classifier. Separate representative and enriched samples.
4. Confirm authorship, declarations, licences and archive conditions before preparing the public deposit. Keep local review material and scan images out of public bundles until rights have been checked.

## Genre pilot prepared · no human labels yet

Open [the local annotation page](Genre_review.html) on disk. It uses a fixed shuffled sample and omits the predictions from the page. Save decisions individually and export a JSON copy regularly. The browser can retain answers locally. Use a separate browser profile for each independent annotator. An import replaces local decisions after confirmation.

The [sampler](genre_sample.py) excludes the 42 Tier-2 issues and samples from 55,308 items in the remaining 790 issues. A seeded uniform draw of 400 items is supplemented by 40 predicted items from each of five groups (obituary, service, masthead, chronicle and advertisement). The sample has 600 unique IDs, 600 distinct text strings, 387 issues and all seven titles. The [key](genre_key.tsv) contains the sampling strata and predictions. Keep it separate during annotation. No historical audit decisions were used as genre labels.

Score the random sample separately. Enrichment based on existing rules can miss false negatives. Five N07 records in the combined sample cannot support title-specific conclusions. Use separate issues for prompt design and training, and check near duplicates before final evaluation. Freeze the guidelines and independently review an overlapping pilot before treating labels as a benchmark.
