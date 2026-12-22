# Kyiv 1917 · JOHD revision log

Working record for the authors. Keep this file outside the deposit. Append dated entries with the evidence, decision, files changed and next check. Mark superseded conclusions explicitly. The starting release is 1.0-rc1, documented in [the release log](../Kyiv_1917/RELEASE_LOG.md).

## 22 December 2026 · Review and author clarification

**Decision.** Revise the discussion paper around the limitations and uses of the two text layers. Include decisions that affect interpretation or coverage in the manuscript. Keep detailed run histories in the supplementary methods. No publication, source replacement or release rebuild has been authorized by this entry.

### N01 · Kievlyanin

- **Author account.** The January OCR used Gemini 2.5 Flash in historical spelling, followed by modernization. The raw six-band files do not identify the model. Credit the author record as the source of that identification. The earlier recommendation to describe the model simply as unknown is superseded.
- **Author account.** The November Gemini 3.8 Flash rerun was a corrective preparation step that modernized directly and intentionally skipped final advertising pages. It was not designed as a benchmark. The account explains why the pages were skipped. Their contents have not been independently examined.
- **File evidence.** January raw files are in `Scans and Transcription/original_texts_prereform/01_Kievlyanin`. The November outputs are under `~/Downloads/Kiyvlyanin/01_Kiyvlyanin_1917/transcribed`. All 195 headers specify Gemini 3.8 Flash and modern spelling. File modification dates are 22 November for issue 60 and 23 November for 194 others. The headers record a dropped page in 194 issues. Issue 60 retains four pages in the release and three in the rerun.
- **Provenance question.** The existence of a rerun alone does not establish its use in the released corpus. The first comparison of 77,384 long lines found 66,365 unique to the earlier source relative to the rerun, 199 unique to the rerun, 6,321 in both and 4,499 in neither. Individual line matches cannot establish a merge. Check the actual build before changing model fields.
- **Reporting rule.** Separate diplomatic OCR, reading-layer modernization, targeted repairs and independent whole-page evaluation. Retain the actual benchmark model settings. Use “title-specific whole-page configuration” if matching cannot be substantiated. Document the corrective rerun in the build history. Discuss its exclusions as corpus exclusions only if they actually affected the release.

### Evidence from the review

| Topic | Checked locally | Decision or remaining check |
|---|---|---|
| N06 | 184 entries in `processed/prereform/reading_v2/slices.jsonl` contain pass-disagreement text. | Separate diagnostics from derived text in a working copy. Preserve raw files. Verify affected pages, downstream uses and corrected scores before quoting them. The reviewer's 53.80% sequential and 7.68% local CER are provisional. |
| Benchmark selection | Two sets of 416 issues share 405. One uses scan flags and eligibility criteria, the other at least one located image. | Check the actual 42 issues and 49 pages, then describe selection and availability separately. |
| OCR comparison | From the saved box scores, Stage 1 minus uniform 3.7 local CER was −6.02 pp on broadsheets and +3.55 pp on compact sheets. Whole-page 3.7 won 10/21 and 27/28 pages respectively. | Use one primary comparator. Label the format analysis exploratory. The original overall interval crosses zero. Recompute after N06 correction, including by-title sequential CER and paired intervals. |
| Screening | 140 saves spanned 25.71 minutes with a 4.05-second median gap. Linked records defaulted to correct and diagnostic flags were visible. | Describe assisted screening. Save intervals cannot measure all reading time. Distinguish initial flags from 16 follow-ups. Confirm reviewer count. |
| Coverage | 113/158 N02 issues fall in August–October. | Report temporal imbalance and numbering gaps without assuming every gap represents a lost publication. |

### Remaining revision queue

1. Resolve N01 build provenance and N02 model and archive evidence. Check the scope of any model change across metadata, scripts, figures and documentation.
2. Isolate N06 diagnostics and rerun affected offline evaluation. Verify sampling, page transformations, resolution limits and missing baseline settings.
3. Revise the abstract and results. Address Phase 3 self-adjudication, reference uncertainty, screening limitations, genre pre-fill and retries, and N02 deduplication. Check reviewer-supplied figures before adopting them.
4. Synchronize methods, paper, figure, brief and READMEs. Check references, dates, links, privacy and word count against [JOHD guidance](https://openhumanitiesdata.metajnl.com/about/submissions).
5. Before deposit, resolve component rights, licences, author declarations, data citation and persistent identifier. Validate the final archive and checksums. No upload planned here.

**Deferred proposals.** Full-resolution baseline, a new timed reading audit and a larger genre benchmark. Revisit if the paper's claims require them.

## 22 December 2026 · Offline build verification

**N01 resolved for the reading-layer build.** The earlier source files plus two cached page repairs and deterministic cleanup reproduce the full N01 reading text. The November 3.8 outputs were unnecessary for the build. The 199 matching lines above do not establish a merge. The 3.8 value is a hard-coded default in `pipeline_scripts/04_corpus_curation_and_alignment/build_tier1_corpus.py`. It cannot serve as evidence of the OCR run.

1. Read the 195 corresponding files under `Scans and Transcription/original_language/N01`. Reassembled the two failed pages using the repair script's cache keys and `processed/repaired_sources/.repair_cache.json`. Both cached records identify Gemini 3.7 Flash, issue 116 page 3 and issue 118 page 2. These are repairs, not evidence identifying the initial OCR model.
2. Applied `repair_corpus_issues.py` Stage B in memory. All 195 results matched the saved repaired sources as decoded text. Rebuilt only N01 with `process_corpus` in a temporary directory using that reconstructed overlay. Totals were 195 issues, 826 pages, 15,543 items and 2,758,078 words.
3. All 195 working Markdown files matched in full after decoding and newline normalization. All 195 unpacked release Markdown bodies matched from the first page onward after removing HTML comments, which carry additional release metadata such as Helium labels. This checked the reading text, not ZIP bytes, upstream OCR calls or a fresh scan transcription.

**Reporting decision superseding the earlier draft wording.** Keep the November rerun in the internal history. Omit it from the main paper unless discussing alternative workflows. Do not attribute its advertising-page omissions to this release. Describe the January OCR as Gemini 2.5 Flash according to the author, followed by modernization. Correct the build default and downstream provenance in a future version. Check N02 separately. Keep evaluated whole-page configurations unchanged when relabelling.

**Sampling resolved for the selected pages.** Cross-checked `evaluation_v2/per_page_metrics.tsv` against `sample_manifest.tsv`, `metadata/issues.tsv` and `prereform/reading_v2/page_status.tsv`. All 42 evaluated issues are in both sets of 416. All 49 evaluated page IDs appear in the manifest and have status `located`. Clarify the sampling frame without resampling on these grounds. No visual scan audit was performed.

**Next priority.** Trace N06 diagnostics through the scoring input, create a clean comparison in a separate work area and verify changes to local and sequential CER. Keep the release candidate intact pending review.

**Files changed in this session.** Created this working log only. The temporary N01 build was discarded. No external inference or changes to source data, manuscript, release or archive.

## 22 December 2026 · N06 cleanup and six-system rescoring complete in working copies

**Decision.** Use the cleaned results for the next revision and preserve the original as a sensitivity analysis. The [comparison report](n06_review/README.md) includes proposed wording, [title metrics](n06_review/by_title.tsv), [confidence intervals](n06_review/intervals.tsv) and reproduction instructions. These findings supersede the provisional N06 figures above.

- Isolated exactly one OCR disagreement block per page across 46 issues and 184 pages. Removed 1,228,098 of 3,906,995 XML slice characters in the working copy. Verified restoration of XML content and preservation of all other Markdown text. Kept the extracted diagnostics for audit. No matching marker appeared in N06 normalized Markdown, XML or item JSONL.
- Ran the original scorer twice offline using the existing caches and references. All 12 baseline TSV tables matched the archived tables. All five comparator systems and all non-N06 page and region scores were unchanged. No new inference, annotation or visual scan checks.
- Overall sequential CER fell from 60.50% to 53.80% and N06 from 77.04% to 14.98%. Overall local CER rose from 7.62% to 7.68% and N06 from 3.16% to 3.70%. Four chunks previously matching the removed text account for 678 extra local edits before offsets elsewhere. Net local change was +500 edits. Also update local WER to 13.32%, word-weighted local CER to 7.91%, boxes found to 93.18%, extra text to 19.06% and word recall to 92.37%.
- The cleaned local difference against uniform 3.7 was −2.28 pp (95% CI −5.65 to +0.99). Exploratory differences were −6.02 pp on broadsheets and +3.70 pp on compact sheets. The overall interval still includes zero.

**Files changed.** Added scripts, a local RapidFuzz dependency, cleaned N06 derivatives, comparison tables, verification records and report under `output/n06_review/`. Updated this log. Original source data, working manuscript, current corpus, packaged readers and ZIP remain intact.

**Next.** Resolve N02 provenance and then incorporate both provenance corrections and N06 exclusion into the next versioned build. Regenerate the full search copy and readers, revise the manuscript and supporting documents, and verify consistency before packaging. Keep private diagnostic files outside the deposit.

## 22 December 2026 · N02 transcription and cleaning provenance

**Author account.** The original Kievskaya Mysl OCR script was lost. It closely followed the original N01 workflow and used the same Gemini 2.5 Flash model for historical spelling. The author identifies `Transcription_AI/KM_clean.py` as the cleaner. This attribution concerns the initial N01 run, distinct from the November N01 rerun.

**Checked against files.** All 158 source files linked by `processed/prereform/diagnostics/prereform_audit.tsv` contain six ordered part markers on every page (794 pages, 4,764 slots). Raw quota errors corroborate use of the Gemini API but give no model version. Markers describe the original page divisions and do not guarantee successful OCR. The existing page-status table flags all six slots on pages 3 and 4 of issues 218 and 219 as failed. None of these pages is in the 49-page benchmark.

Both the author's script and the archived `pipeline_scripts/03_cleaning_and_modernization/KM_clean.py` set `MODEL_NAME` to `deepseek-flash` and pass it to the API. The script requests stitching, deduplication and modernization, followed by rule-based spelling cleanup. The Tier 1 builder instead hard-codes `deepseek-chat`. Use the configured identifier in the next metadata build. The script alone does not establish the backend version for each call.

**Methods wording.** “According to the curator, N01 and N02 were initially transcribed in historical spelling with Gemini 2.5 Flash in six parts per page. The original N02 OCR script was lost. Its surviving cleaning script used the model identifier `deepseek-flash` to merge the parts, remove duplication and modernize spelling.”

**Scope.** No reconstruction or new OCR is needed to document this history. Do not attribute exact overlap, resolution or prompts to N02 by analogy. Retain the separate NBUV and local scan source description. This entry changes only the working log. The metadata correction remains queued for the versioned build.

## 22 December 2026 · Curator's account of the 140 reading-layer checks

**Decision rule, supplied retrospectively by the curator.** The curator reserved addition and omission flags for substantive discrepancies. When a modernized item extended beyond the displayed region, the curator zoomed out and read the continuation on the newspaper page. In the cases recalled as continuations, the additional text was supported by print. Where the frame was missing and the historical pane empty, the curator treated surviving modernized fragments as a merging or segmentation concern. A blank pane does not establish that the text was invented. The saved decisions do not count zoom actions or identify every continuation.

**Reconciliation with the frozen decisions.** Of 140 checks, 115 had no initial flag. Twenty had structural flags (19 with both segmentation and reading order, one with segmentation alone). The other five comprised four omissions (T1-003, T1-007, T1-025, T1-137) and one addition (T1-051). The addition has no explanatory note. Preserve it as an initial flag without asserting its cause. All 16 unlinked item-to-scan checks received both structural flags. These reflect review judgments under incomplete alignment. They do not establish 16 actual reading-order failures. The [AI-assisted follow-up](phase6/Review.md) examined those 16 items separately and did not adjudicate T1-051.

**Proposed §5.4 wording.** “The curator screened 140 correspondences in both directions on 45 pages. When a modernized item extended beyond a displayed region, the curator inspected the surrounding scan and accepted continuations supported by print. Missing frames or empty reference text prompted structural flags where a merge was suspected. The interface displayed automated flags and preselected correct links for linked records, with no errors selected. The first and last saves were 25.7 minutes apart (median interval 4.05 seconds). These timestamps measure saves, not reading time. The curator flagged 20 checks for structural concerns, four for omissions and one for an unsupported addition. These counts describe initial screening judgments.”

**Reporting decision.** Use singular “curator” and call the activity scan-assisted screening. Report the 16-item secondary inspection separately. Keep “no initial flag” distinct from “error-free.” Reserve any claim about generation by a model for a separate examination of the scan and intermediate layers. Only this log was changed. No frozen judgments, manuscript text or release files were edited.

## 22 December 2026 · Collection scope and issue coverage

**Author account.** The curator sought every publicly available issue of the seven selected titles for 1 March–1 November 1917 (Old Style). The period brings together newspapers with different page layouts, formats and languages. The cause of individual gaps remains unknown.

**Checked and documented.** [Issue coverage](ISSUE_COVERAGE.md) contains the monthly counts, numbering spans, assumptions and proposed manuscript paragraph. The 832 unique IDs agree across the working and unpacked release inventories. There are 831 dated issues and one undated N05 record. All seven titles occur in May, July and August, with uneven holdings. Treat N02 evening numbering separately. Exclude N04's unknown issue number from the span.

**Editorial decision.** Describe availability within the selected titles and period. Replace “Full 1917 Revolutionary Spectrum” in Table 1 with “Seven selected titles” or leave the aggregate affiliation cell blank. Report gaps as absent numbers without inferring lost publications. Keep the full monthly table in the supplement. No claim of independent verification of archive completeness. Only the coverage note and this log changed.

## 22 December 2026 · Pre-draft audit and section outline

Completed the [pre-draft audit](manuscript/Pre_draft_audit_2026-12-22.md) before writing the [Data Description and Methodology outline](manuscript/Data_description_and_methodology_outline.md). Verified the ZIP against the unpacked candidate, all item word counts, both offline scoring runs, intervals, Phase 3 summary, screening decisions and genre checkpoint. The original release is intact. No external inference or new annotation.

- The effective sampling pool was 866 qualifying pages across 405 issues after the initial 416-issue filter. The two-item threshold applies to pages. All 49 selected page IDs reproduced. The separate set of 416 issues with located images is an availability measure.
- Recomputed N06 links before and after diagnostic removal. The candidate item links did not change. The current ZIP still contains the old text and scores.
- Describe the 564/199 reference split as text matches against the crop cache and nonmatches. Do not interpret it as a complete editing history. Do not quote the reviewer's 574/641 label-retention comparison without reconciling snapshot matching.
- The 708 linked regions use 451 distinct first-choice items. The 76 successful smaller jobs comprised 64 ten-item jobs, seven five-item jobs and five singletons. This corrects the blanket description of all retries as ten-item jobs.
- Confirmed a paired Russian modernization example and a retained Ukrainian spelling in the released text. The outline preserves §§2–4 and leaves numerical outcomes in §5.

Files changed in this step were the two new Markdown documents and this log. The existing manuscript and release remain unchanged. Integrate corrected provenance and N06 results into a new build before synchronizing final prose and deposit materials.

## 22 December 2026 · Review of proposed model comparison

**Recommendation pending author decision.** Keep uniform whole-page Gemini 3.7 as the established comparison. Add the post hoc comparison by reported model as a secondary analysis. Define the two questions separately. The former compares available workflows. The latter aligns model names where possible, while image resolution, prompts and processing can still differ.

Recomputed from the cleaned region score table with 2.5 whole-page edits except 3.7 for N06. Pool integer edits and reference characters. Resample issues with replacement within title, retaining paired pages, 10,000 replicates, seed 1917, inclusive percentile limits. Stage 1 minus whole-page local CER was −10.99 pp overall (95% CI −15.86 to −5.79), −18.66 on broadsheets (−25.95 to −10.65) and +1.27 on compact titles (−1.41 to +4.15). Excluding N01 and N02, whose original model identities rest on curator testimony, gives −4.47 pp (−9.21 to +0.43). This also changes the title and format mix.

The median signed page difference was −0.24 pp. Eight pages with a Stage 1 advantage above 20 pp accounted for 84,552 of 95,263 net fewer edits. Removing these eight gives −1.72 pp. This is a descriptive sensitivity analysis selected on the observed outcome. It cannot identify a causal effect of slicing. Excluding only the two resampled N02 baseline pages gives −8.38 pp (−13.06 to −3.42).

Verified that the 24,079 stored units include text sections split on generated headings. N01 and N02 contribute 13,249 sections. Normalized JSONL contains layout labels and 21 N01 items with disagreement comments. The reviewer's exact count of 57 layout-affected items needs an explicit detection rule. Issue 1 masthead transcriptions say Kyiv organization for N06 and Kyiv committee for N07. Check scans and cite historical evidence before attributing factions. This entry changes only the log.

## 22 December 2026 · Data and Methods draft and collaboration edition

The [Word draft](manuscript/Kyiv_1917_Data_and_Methods.docx) contains §§2–4 and three supporting appendices. It assumes Gemini 2.5 Flash for the first N01 and N02 runs, attributed to the curator. The 24,079 stored sections are units of text. N06 and N07 use the organizational wording in the masthead transcriptions.

**Correction to the eight-page exclusion.** The [new analysis](same_model_review/sensitivity.tsv) reproduced locally. Removing all nine pages with absolute differences above 20 percentage points, including the page where Stage 1 lost, leaves −2.51 points on 40 pages. This supersedes −1.72 for reporting. Outcome-based exclusions are descriptive only. The full exploratory comparison is −10.99 pp (−15.86 to −5.79), with a signed median of −0.24 pp. Uniform 3.7 remains a separate comparison.

**N05 provenance.** Treat the initial model as 2.5 Flash with 3.7 Flash column repairs. The [page-end audit](same_model_review/check_n05.py) tested the last nonblank line of each raw page in the 169 included issues. It found missing separators on 59/670 pages in 58 issues, versus 1/249 N04 pages. The external review reports 65 pages in 59 issues. The discrepancy remains unresolved. Neither count is a verified total of repairs. The only flagged N05 benchmark page is issue 165, p. 4. Excluding it gives −11.10 pp. The script leaves the historical model header unchanged.

**Sharing.** The curator authorized data sharing. The collaboration repository is [SSsensei96/kyiv-1917](https://github.com/SSsensei96/kyiv-1917), private by default. Preserve rc1 separately from the corrected working results. This is a coworker workspace, with no new public licence, DOI or journal submission implied. Original corpus and manuscript files remain unchanged.
