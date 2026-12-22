# Preparing the 1917 Kyiv press for reuse

## Reference audit completed on 21 December 2026

An independent reader transcribed 35 regions from 24 pages without seeing the existing reference. Five regions came from each of seven newspapers. The original curator compared disagreements with the scans. Of 163 differing spans, 96 (58.9%) were attributed to the blind transcription, 55 (33.7%) to the reference and 12 (7.4%) to ambiguous print. One region matched exactly. All decisions are recorded. The ambiguous readings remain uncertain.

The sampling frame comprised 238 non-masthead editorial regions whose reference text matched the automated draft and contained 15–95 tokens at selection. After formatting cleanup these contained 95,010 characters, or 11.0% of the 866,614 editorial reference characters. Other lengths, edited regions and normalized text require separate evidence.

### Results for the manuscript

Across 14,075 sampled characters and 1,913 tokens, the two transcriptions differed by 642 character edits and 226 token edits. After adjudication, retaining the reference where print was ambiguous, 24 of 35 regions required a change. The estimated reference change rate was 1.74% at character level and 3.65% at token level. These estimates describe changes needed in the original reference. Both readers could have missed the same error.

| Comparison | Character edits | Weighted CER (95% interval) | Token edits | Weighted WER (95% interval) |
|---|---:|---:|---:|---:|
| Independent reading against original reference | 642 | 2.653% (1.174–4.587%) | 226 | 8.607% (6.666–10.813%) |
| Reference changes retaining ambiguous text | 437 | 1.742% (0.335–3.618%) | 95 | 3.655% (1.963–5.680%) |
| Reference changes adopting ambiguous blind readings | 443 | 1.775% (0.410–3.631%) | 107 | 4.160% (2.528–6.136%) |

We measured edit distance on reconstructed whole regions. Within each newspaper we divided summed edits by summed original reference length, then weighted newspaper rates by eligible character or token totals. Direct pooling gives 437/14,075 = 3.105% and 95/1,913 = 4.966%. Equal sample counts give smaller newspapers more influence in the pooled estimate than their text volume may warrant. Approximate percentile intervals use 10,000 resamples of regions within newspapers (seed 1917). Five regions per title and shared pages limit precision. The two readings of uncertain print are sensitivity scenarios.

### A boundary change that left the text behind

In [sample 28](../Scans%20and%20Transcription/processed/tier2_benchmark/phase3_blind_check/handoff/phase3_handoff_20261208/crops/S28.jpg), the lower boundary moved down 248 pixels. The reference ended mid-word at “международ” while the scan continues “международнаго пролетаріата” and several further lines. The reconstructed reading marks the obscured ending as illegible. This region contributed 357/437 character edits (81.7%) and 40/95 token edits (42.1%). These counts measure the entire region.

Keep this region in the primary analysis. As an influence check, omitting it and retaining the original newspaper weights gives 0.473% CER and 2.631% WER. The remaining 34 regions contain 80 character edits in 13,408 characters and 55 token edits in 1,822 tokens. This diagnostic cannot establish the error rate of text free of layout problems.

### Implications for the 49-page diplomatic benchmark

| Frozen reference v2 scoring | Local CER | Local WER | Sequential page CER | Sequential page WER |
|---|---:|---:|---:|---:|
| Sliced pipeline | 7.62% | 13.26% | 60.50% | 74.89% |
| Whole-page Gemini 3.7 Flash | 9.96% | 18.11% | 13.00% | 21.01% |

The sliced pipeline had fewer local character edits overall (66,047 versus 86,349), although the whole-page model had fewer on 37 of 49 pages. Local matching seeks a span for each approximately 250-character passage and can reuse output. Sequential scoring also penalizes order changes and extra material. Report both for readers deciding whether to locate passages or read continuous text. Neither comparison validates normalized text. The audit rate cannot be subtracted from the model scores.

### Before submission

1. Compare reconstructed readings with scans, including word joins in 6 and 12, table content in 27 and the damaged ending in 28. Review the eight priority pairs in the [geometry list](geometry_priorities.tsv) and document the scope of review of the remaining 61.
2. Preserve the frozen reference, locked return and decisions. Apply approved changes in a separately versioned reference with an edit log. Check adjacent regions for overlap and rerun the cached system comparisons against that version. Report changes alongside the baseline.
3. Document gaps in the derived reading copy, including ten pages affected by failed calls, nine with no surviving transcription. Identify exclusions and available scans using the [technical notes](Technical_changes.md). Keep source availability and transcription quality separate.

The read-only rerun matched the saved [audit summary](../Scans%20and%20Transcription/processed/tier2_benchmark/phase3_blind_check/phase3_summary_v2.json). The [benchmark report](../Scans%20and%20Transcription/processed/tier2_benchmark/evaluation_v2/tier2d_evaluation_report.md) predates adjudication. No corrections were applied to the frozen data.
