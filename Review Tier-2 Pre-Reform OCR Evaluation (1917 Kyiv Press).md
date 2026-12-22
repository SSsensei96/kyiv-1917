# Review: Tier-2 Pre-Reform OCR Evaluation (1917 Kyiv Press)

Dec 7, 2026 · @anon

## Summary

Scored fairly, the pipeline's Stage-1 pre-reform transcription has the lowest character error rate of the four systems: 7.6%, against 10.0% for a single-pass whole-page Gemini run. The original evaluation reported it as the worst (60.5%). That figure measured reading order and duplicated text, not misread characters.

The result holds up, but it is narrower than it looks:

- Stage-1 and the whole-page baseline are close, and the ranking flips when the scoring unit grows from 250 to 1,000 characters.
- About two-thirds of the ground truth is unedited output from the same Gemini model used for the baseline.
- The pipeline and the baseline mostly used different Gemini versions.
- 23% of the Stage-1 pre-reform text matches no ground-truth box. It is mostly duplicated slice overlap.

The scope is the diplomatic (pre-reform) layer only. The modernized Tier-1 layer is out of scope for this review.

## What was reviewed

The Tier-2 benchmark is 49 human-verified pages: 7 pages from each of 7 Kyiv newspapers, March–November 1917. It has 763 editorial boxes and about 117,800 words of diplomatic ground truth. Ads and illustrations are excluded from text scoring.

| System | What it is | Gemini model |
| --- | --- | --- |
| Tesseract, oracle boxes | Tesseract 5 run on each human-drawn box (`--psm 6`, 2× upscale, `orus` / `ukr+orus`) | — |
| Tesseract, full page | Tesseract 5 on the whole page, ads masked (`--psm 1`) | — |
| Whole-page VLM | One Gemini call per page, diplomatic transcription, no slicing | gemini-3.7-flash |
| Pipeline Stage-1 | Layout-aware slices, pre-reform text in `processed/prereform/` | 2.5-flash for 5 titles; 3.7 for N06; 3.8 for N01 |

Inputs reviewed: `evaluate_tier2_benchmark.py`, its outputs in `tier2_benchmark/evaluation/`, `human_post_correction_report.md`, and the Gemini pre-fill caches.

## Errors in the original evaluation

1. **Page-level CER measures order, not recognition.** Each system's page text is joined into one string and compared with the ground-truth boxes joined in box order. Text in a different order, or repeated at slice seams, counts as edits. Signs that the numbers are artifacts:
   - Stage-1 page CER is 396% on N01 p04 and 145% on N02 i089 p01.
   - On N06, Stage-1 page CER is 55–100%, yet the Tier-1 text built from the same slices scores 1–5%.
   - Stage-1 has the best word recall of all systems (92.9%) and the worst CER (60.5%).
2. **Systems are scored on different terms.** Only Stage-1 also gets a local-match score (finding each box's best span in the page text). The whole-page VLM and full-page Tesseract get only the strict page score. A single contiguous span is still order-sensitive: a long article split across slices cannot match as one span.
3. **Seam duplicates are removed only on exact line matches.** The overlap removal in `load_prereform_page_text` skips a line only if it matches one of the last 6 lines of the previous slice exactly. Overlap with any OCR variation stays in and counts as insertions.
4. **Figures disagree between reports.** GT word count is 117,994 in `human_post_correction_report.md` and 117,743 in the evaluation report. The README still quotes pre-correction figures (1,036 regions, 981 editorial boxes, 87.8% auto-linkage); the verified counts are 818 regions and 763 editorial boxes.
5. **The evaluation does not run in a standard setup.** The script imports `google-genai` and `rapidfuzz` even when scoring from cache. Both are in `requirements.txt` but not in the system Python on the analysis machine, so re-scoring needs the project environment.

## Corrected results

With all four systems scored the same way, Stage-1 has the lowest error: 7.6% CER and 13.3% WER, against 10.0% and 18.2% for the whole-page VLM. Each ground-truth box is cut into pieces of about 250 characters at word boundaries, and each piece is matched to its best span in the system's page text. Oracle-box Tesseract is compared directly to its own box output. Rates are pooled over all 763 boxes; the 7-title average is close (Stage-1 7.0%, VLM 7.2%).

| System | CER | WER | Boxes found | Extra text |
| --- | --: | --: | --: | --: |
| Tesseract, oracle boxes | 13.7% | 47.4% | 93.1% | — |
| Tesseract, full page | 40.3% | 66.7% | 65.8% | 16.1% |
| Whole-page VLM (gemini-3.7-flash) | 10.0% | 18.2% | **98.8%** | **2.1%** |
| Pipeline Stage-1 | **7.6%** | **13.3%** | 93.2% | 23.4% |

*Boxes found* = share of boxes matched at under 50% CER. *Extra text* = share of the system's page text that matches no ground-truth box: seam duplicates, ads, mastheads, hallucination.

By title, Stage-1 is clearly better on N02 (11.3% vs 20.6%) and N01 (7.0% vs 11.7%), and clearly worse on N07 (14.1% vs 1.8%). By genre, the largest Tesseract failures are mastheads (81% CER) and bordered obituaries (55%).

&#91;embedded content: evaluate\_diplomatic\_boxlevel.py, run with CHUNK\_CHARS = 125, 250, 500, 1000 · micro CER over 763 boxes\]

Stage-1's error rises with piece size because its text is split across slices; the whole-page VLM keeps reading order, so its score stays near 10%.

## Gaps and threats to validity

1. **The ground truth leans towards gemini-3.7-flash.** Per `human_post_correction_report.md`, 494 of 763 editorial boxes (64.7%) kept their box and their gemini-3.7-flash pre-fill text unchanged; only 5 boxes had text edited inside an unchanged box. The whole-page baseline is the same model. Split by provenance, the effect is visible:

   | GT boxes | Boxes | Tesseract, oracle | Whole-page VLM | Stage-1 |
   | --- | --: | --: | --: | --: |
   | Text identical to Gemini pre-fill | 564 | 15.0% | 8.1% | 7.1% |
   | Human-edited | 199 | 11.2% | 13.4% | 8.6% |

   The VLM looks better where the ground truth is its own output, and Tesseract looks better where a human edited it. On edited boxes, oracle-box Tesseract beats the whole-page VLM. (The 564 count matches text only, so it is larger than the report's 494, which also requires an unchanged box.)
2. **The comparison mixes model and method.** Stage-1 used gemini-2.5-flash for 5 of 7 titles; the baseline used 3.7-flash. A gap between them can come from the model, the slicing, or both.
3. **The result depends on how finely text is matched.** Stage-1 text is split across slices, so it scores best with small pieces; the whole-page VLM keeps reading order and barely changes. The ranking flips at 1,000 characters (chart below).
4. **The pre-reform layer contains duplicate text.** 23% of Stage-1 page text matches no box, mostly overlap repeated at slice seams. Deduplication (`dedup_log.tsv`, the 50-sample audit) was applied to the modernized layer, not to `processed/prereform/`. If the pre-reform layer is released, the duplication ships with it.
5. **Stage-1 misses more boxes.** 93.2% of boxes are found, against 98.8% for the whole-page VLM. Some boxes have no match at all on their page, such as “Профессору Грушевскому” (N01 i096 p02). Whether the text is missing or assigned to another page has not been checked.
6. **Tier-1 linkage is not checked for correctness.** “709 of 763 boxes linked” counts automatic fuzzy matches. Spot checks found wrong links, such as an N01 obituary linked to an item holding a whole column of ads. This matters only if the paper cites the linkage rate.

## Claims that hold up

- **Stage-1 captures the most words.** Page-level word recall is 92.9% for Stage-1, against 88.5% for the whole-page VLM and 66.2% for oracle-box Tesseract. Box-level WER agrees: 13.3% against 18.2%.
- **Tesseract is not competitive on this material**, even with human boxes: 47.4% WER. It fails worst on masthead display type (81% CER) and bordered obituaries (55%).
- **Full-page Tesseract fails at layout as well as reading.** It finds only 65.8% of boxes.
- **The deduplication audit is sound for what it tests.** All 50 sampled removals were genuine duplicates, with one copy kept. It shows the removals were correct, not that all duplicates were removed.
- **The annotation was substantive on layout.** 44 of 49 pages had boxes changed, and the region count went from 1,113 to 818.

## Suggestions

1. **Replace the page-level CER table with the box-level one** for the pre-reform comparison. Keep page-level CER only as a separate reading-order measure, labelled as such.
2. **Report results at several piece sizes** (125, 250, 500, 1,000 characters), or use an established order-independent metric such as Flexible Character Accuracy, and state the claim as “comparable recognition” rather than “better”.
3. **Run a matched-model baseline.** Re-run the whole-page VLM with each title's own Stage-1 model (49 calls, about $0.10), so the comparison isolates the slicing method.
4. **Disclose the pre-fill and report the provenance split.** Add the edited vs unedited table to the paper. Ideally, have a second annotator correct a random sample of unedited boxes blind, to estimate how much error the approved pre-fill still holds.
5. **Deduplicate the pre-reform layer, or document the duplication.** Break the 23% extra text down into seam duplicates, ads and mastheads first.
6. **Check the boxes Stage-1 misses.** For each box not found on its page, search the rest of the issue to separate true omissions from page-assignment errors.
7. **Reconcile the numbers.** Use one GT word count throughout, and update the README with the verified counts (818 regions, 763 editorial boxes).

## Files and reproduction

- Corrected scorer: `pipeline_scripts/05_tier2_benchmark_and_annotator/evaluate_diplomatic_boxlevel.py`. It reads only cached outputs (`.eval_tesseract_cache.json`, `.eval_wholepage_vlm_cache.json`, `processed/prereform/`) and makes no Tesseract or API calls. Piece size is the `CHUNK_CHARS` constant (default 250).
- Outputs: `tier2_benchmark/evaluation_diplomatic/` — `diplomatic_boxlevel_report.md`, per-box scores, and tables by title, genre and GT provenance.
- Original evaluation: `evaluate_tier2_benchmark.py`, outputs in `tier2_benchmark/evaluation/`.
- Annotation audit: `tier2_benchmark/human_post_correction_report.md`.
