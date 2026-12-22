# Helium genre classification · verification and reuse

**Decision.** The full run is complete and internally consistent. Use Helium as the preferred provisional label for discovery. Preserve both labels. A genre selection remains a candidate collection, especially for chronicles. No further full run or 600-item labelling exercise is needed to report these results.

## Integrity checks

[Independent verification script](check_helium.py) · [Predictions](Helium/results/genres.tsv) · [Reported metrics](Helium/results/linked_metrics.tsv) · [Summary](Helium/results/summary.json)

All 57,573 IDs match the corpus inventory exactly once. The packaged texts match current JSONL inputs. All original labels agree with the metadata. All flags are binary. The database passes its integrity check and agrees with every exported prediction. The checkpoint records 1,963 accepted calls and 101 invalid responses. No items are pending. The recorded model string is gemini-helium. The database does not establish the exact backend revision or independently prove every text-to-response pairing.

The predictions file has SHA-256 967e312610c556d8d916f3fd87b257e9622a3185f1be8c6b8bdaa70ff5379bf8.

## Comparison with existing annotations

On 708 linked regions, using the first linked ID for each, Helium agrees with 553 (78.1%) and rules with 446 (63.0%). Macro-F1 rises from 0.328 to 0.740. There are 179 gains and 72 losses, with both methods agreeing with the reference on 374 regions and both disagreeing on 83. A paired bootstrap resampling issues within each title (42 issues, 10,000 replicates, seed 1917) gives an approximate 95% interval of +5.9 to +24.3 percentage points around the observed +15.1 point gain. The interval describes variation within this selected benchmark.

Excluding the seven multi-ID regions gives 547/701 versus 445/701. A separate sensitivity analysis expands every linked ID, excludes 20 IDs attached to conflicting manual genres and counts each remaining ID once. Helium agrees on 350/451 (77.6%) versus 262/451 (58.1%). Region labels remain proxies for item labels. Only 10 of 55 ad regions were linked, and some long articles span multiple regions.

| Title | Linked regions | Rules correct | Helium correct | Unique consistent items, rules → Helium |
|---|---:|---:|---:|---:|
| N01 | 106 | 53 | 101 | 43 → 91 of 98 |
| N02 | 182 | 86 | 139 | 66 → 110 of 142 |
| N03 | 106 | 74 | 86 | 33 → 38 of 49 |
| N04 | 78 | 55 | 52 | 24 → 21 of 31 |
| N05 | 89 | 73 | 69 | 27 → 22 of 35 |
| N06 | 89 | 62 | 73 | 41 → 46 of 56 |
| N07 | 58 | 43 | 33 | 28 → 22 of 40 |

N04, N05 and N07 still decline after collapsing repeat links. For N07, 17 of 25 region disagreements are manual articles labelled chronicle. One item headed “Рабочая жизнь” contributes five of these. In N04 a single election appeal contributes seven article-to-chronicle disagreements. The title-specific samples are small.

## What can be extracted

| Helium label | Items | Words | Unflagged items | Linked precision | Linked recall | Reference regions |
|---|---:|---:|---:|---:|---:|---:|
| Article | 13,205 | 4,372,173 | 10,154 | 89.2% | 75.0% | 340 |
| Telegram | 18,455 | 2,569,828 | 16,201 | 92.2% | 87.0% | 231 |
| Chronicle | 10,590 | 1,509,735 | 9,658 | 35.4% | 80.4% | 56 |
| Advertisement | 9,391 | 984,630 | 8,533 | 72.7% | 80.0% | 10 |
| Obituary | 517 | 47,189 | 430 | 100% | 100% | 5 |
| Service | 2,682 | 194,013 | 2,550 | 66.7% | 47.1% | 34 |
| Masthead | 2,733 | 53,781 | 2,604 | 62.2% | 71.9% | 32 |

Helium changes 29,735 labels. The 899 mixed, 6,413 boundary and 397 uncertain flags overlap, affecting 7,443 distinct items. Removing them leaves 50,130 items and 8,202,654 words. Linked agreement moves only from 553/708 (78.1%) to 496/631 (78.6%). Unflagged is a useful structural filter, not a guarantee of correct genre.

Of 127 predicted chronicle regions, 45 have that reference label and 62 are labelled article. Even without flags only 41/119 match (34.5%). Inspect the 45 distinct items behind those 62 article disagreements if a clean chronicle collection becomes a priority. Define whether local reports, political appeals and headings take the genre of their rubric or their individual content. A second pass should target those ambiguities. Avoid estimating cross-title genre prevalence directly from the current labels.

## Suggested manuscript wording

We applied Gemini Helium to all 57,573 normalized items and retained the rule-based labels for comparison. Across 708 manually annotated regions with item links, agreement using the first linked item rose from 63.0% to 78.1% and macro-F1 from 0.328 to 0.740. Telegram precision and recall reached 92.2% and 87.0%, respectively. Chronicle precision was 35.4%, with frequent disagreement over the distinction between short articles and chronicles. Selective linkage, repeated items and sparse coverage of advertisements and obituaries limit generalization. We release the predictions as aids to discovery.
