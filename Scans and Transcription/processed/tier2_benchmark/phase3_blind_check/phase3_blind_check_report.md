# Phase 3 | Whole-box audit v2

Complete boxes including exact matches: 35/35. Exact matches: 1. Open differences: 0/163.

All differences have decisions. Review reconstructed readings against the images before publication.

- **Annotator Independence:** Blind transcription (Stage A) was done by an independent second annotator who had scan crops and page context, with no ground-truth or pre-fill text (offline hand-off package; returned file SHA-256 `5f96fc294c374be9…`, imported `2026-12-08T17:08:58Z`). Diff adjudication against the scan (Stage B) is handled by the original curator, who has access to the pre-fill ground truth.

The original word alignment and eligibility frame are frozen. Table delimiters and Markdown alignment cells are excluded at scoring time. Each reading is assembled before measuring whole-box distance. All denominators use the cleaned original reference.

Eligible non-masthead boxes of 15-95 original tokens: 238. Scoring lengths: 95,010 characters and 12,387 tokens.
Within-title ratios use eligible character shares for CER and token shares for WER. Box-share CER is a sensitivity check. Pooled rates use sample totals. These estimates apply only to this frame.
Intervals are approximate 95% percentiles from 10,000 within-title box resamples, seed 1917. Five boxes per title and multiple boxes per page limit precision. Raw disagreement includes both readers' errors and layout differences.

| Measure | Weighted estimate | Interval | Pooled |
|---|---:|---:|---:|
| Raw disagreement CER | 2.653% | 1.174% to 4.587% | 4.561% |
| Reference changes, retain uncertain reference CER | 1.742% | 0.335% to 3.618% | 3.105% |
| Box-share sensitivity CER | 1.779% | 0.335% to 3.709% | - |
| Reference changes, take uncertain blind reading CER | 1.775% | 0.410% to 3.631% | 3.147% |
| Blind changes, take uncertain blind reading CER | 0.878% | 0.611% to 1.236% | 1.414% |
| Raw disagreement WER | 8.607% | 6.666% to 10.813% | 11.814% |
| Reference changes, retain uncertain reference WER | 3.655% | 1.963% to 5.680% | 4.966% |
| Reference changes, take uncertain blind reading WER | 4.160% | 2.528% to 6.136% | 5.593% |
| Blind changes, take uncertain blind reading WER | 4.448% | 3.387% to 5.578% | 6.221% |

The two ambiguous-reading scenarios are sensitivity checks, not mathematical bounds. Custom readings can change both transcripts. Shared mistakes can go undetected.

Open sample numbers: none

Decision file SHA-256: 35c0ebec426c13e2b36bd56b3eb179a324ec6d1410c28a04b2ba39a422b494c4
