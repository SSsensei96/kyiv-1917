# Kyiv 1917 · Pre-draft audit

22 December 2026 · Independent rerun of local checks for the Data Description and Methodology outline

**Decision.** The evidence supports drafting. The existing deposit candidate still contains the earlier scores and model attributions. Keep it frozen for comparison. Use the cleaned N06 results for the next version and label them as working results until the release is rebuilt.

## 1. What changed on rechecking

| Question | Evidence and editorial decision |
|---|---|
| What was sampled? | The sampling code filtered 416 dated, quality-pass issues with a historical scan flag. It then required a readable local locator and at least two segmented items on the **page**. The effective pool was **866 pages in 405 issues**. Replaying the selection reproduced all 49 page IDs. The earlier description stopped at the initial filter. |
| Does removing N06 diagnostics break alignment? | Reapplying the existing matcher on all 184 N06 pages reproduced the original links and yielded exactly the same links after cleaning. Across titles, 57,060 of 57,573 items have at least one candidate slice. That 99.1% measures coverage, not accuracy. |
| Were 564 regions definitely left untouched? | The scorer tests whether a prepared string occurs anywhere in the crop cache. A separate check by region ID found 562 unique same-ID text matches, 179 unique same-ID differences, 21 missing earlier IDs and one nonunique earlier ID among 763 regions. Describe the 564/199 split as cache matches and nonmatches. Retain the frozen audit frame. |
| What is the genre comparison unit? | 708 linked regions point to 471 distinct items across all links. Taking the first item per region uses just **451 distinct items**. Some selections repeat. Use “region-level agreement” and disclose this dependence. |
| Why 1,963 accepted Helium calls for 1,908 groups? | The group builder reproduced 1,908 groups. Of these, 1,887 used standard jobs. The remaining 21 groups contained 680 items. The checkpoint records 64 jobs of ten, seven of five and five singletons. The 76 accepted retry jobs reconcile the total. The supplied grouping function alone does not reproduce that retry schedule. |
| What do the inventory fields mean? | The 1,163 inputs counted here are Markdown issue files, not a count of downloaded scans. The inventory field is `edition`. Dates use `date_julian` and `date_gregorian`. The date on N05 no. 5 is unknown. The unknown N04 number is stored as zero. |

## 2. Release integrity and scope

- Verified both [outer SHA-256 entries](../../Kyiv_1917/Zenodo/SHA256SUMS.txt), read every ZIP member and matched all 3,570 files byte for byte to the unpacked Corpus. [The release verifier](../../Kyiv_1917/Corpus/verify.py) passed all 3,569 internal checksums and confirmed all item IDs, labels and flags across five formats. The 203 input and 133 output fingerprints for the [N06 analysis](../n06_review/README.md) matched.
- Recounted words from all 57,573 JSONL texts with the builder’s letter-based tokenizer. Every per-item count matched, totaling 9,731,349. The 832 issues contain 3,519 pages. The 24,079 historical slices are processing units, not articles. There are 807 passes and 25 warnings. These are automated quality checks.
- The 1,163 filenames resolve to 831 dated records inside the interval, one retained undated record and 331 outside. For N02 the 64 regular, 53 morning and 41 evening issues total 158. The evening numbers span 73–133. Use the [monthly and numbering tables](../ISSUE_COVERAGE.md). Coverage is conditional on holdings located by the curator. Completeness of publication or digitization is unknown.
- Historical scan paths exist for 427 issues. The independent locator inventory has 894 pages in 416 issues, of which 108 have every expected page. The public ZIP excludes scan images. A locator is neither an image nor evidence of legibility.
- The working and release inventories use the legacy N01 and N02 labels. The deposited 20-page Methods PDF matches the standalone Zenodo PDF. That document and methods v3 retain affected model entries on p. 6 and original benchmark figures on p. 10. Both the seven-page brief v2 and the eight-page release brief still use original CER figures. Only the latter discusses Helium. Correct the table, pipeline figure, comparison figure, README files and build defaults together.
- The deposit still includes annotator initials in the Phase 3 report. Check consent or anonymize consistently. Pattern checks of plain-text ZIP members and the decoded reader found no confirmed credential or personal path. The apparent key match was in compressed text and a path match was in a scanner expression. This was a targeted screen, not a security certification.
- [RIGHTS.md](../../Kyiv_1917/Corpus/RIGHTS.md) leaves component permissions, licences and the DOI unresolved. Include the N02 local scans in that review. Confirm authors, contributions, funding, competing interests, AI use and repository details before submission. The [journal guidance](https://openhumanitiesdata.metajnl.com/about/submissions) gives 3,000–5,000 words for Discussion Papers and includes referencing and citation in the limits. Budget conservatively.

## 3. Selection reconstruction

The replay used the existing selection functions and substituted PDFium for PyMuPDF for PDF page counts. The selected IDs matched the [manifest](../../Scans%20and%20Transcription/processed/tier2_benchmark/sample_manifest.tsv) exactly. Independently, 868 pages were located within the first filter. Two failed the page-level item threshold.

| Title | Initial issues | Eligible issues | Eligible pages | Selected pages |
|---|---:|---:|---:|---:|
| N01 | 46 | 46 | 188 | 7 |
| N02 | 128 | 117 | 220 | 7 |
| N03 | 132 | 132 | 166 | 7 |
| N04 | 16 | 16 | 62 | 7 |
| N05 | 39 | 39 | 155 | 7 |
| N06 | 37 | 37 | 49 | 7 |
| N07 | 18 | 18 | 26 | 7 |
| **Total** | **416** | **405** | **866** | **49** |

Each title contributes one consecutive pair near the middle of its eligible run, plus five pages from other issues spread over date quantiles. The selected pages include 14 each from pages 1, 2 and 3, six from page 4 and one from page 8. This design supports comparison across titles. It does not reproduce corpus frequencies.

## 4. Source and processing evidence

- The curator identifies the original N01 and N02 engine as Gemini 2.5 Flash. Preserve the distinction between that testimony and script evidence. The earlier N01 reconstruction reproduced the release reading text without November’s direct-to-modern 3.8 pass. This audit rechecked the six-part markers and metadata, without rerunning that separate reconstruction. Exclude the November workflow from the main pipeline. The original N02 script is unavailable. Both surviving copies of KM_clean.py configure `deepseek-flash`. The release still says `deepseek-chat`.
- Script inspection supports N03 rule-based deskew, 160-pixel overlap and 1.5× enlargement. N04 and N05 specify 2× enlargement. Do not extend those settings to N07. N06 uses staggered passes with a 400-pixel offset. Configuration files are evidence of settings, not execution logs for every page. Separate model prompts and intended spelling policies from measured compliance.
- Repair logs contain 51 page-level cleaning repairs, two in N01 and 49 in N03. Deduplication logs contain 1,646 removals totaling 1,942,163 characters, including 1,583 removals in N02. Preview matches establish prior presence only. The historical inspection copy reports 48 failed slices on ten pages, nine without surviving text, 119 truncation markers on 74 pages in 70 issues, and 156 trimmed joins totaling 6,397 tokens.
- The corrected XML, Markdown and N06 search subset remain separate. Recompute glyph and character totals before quoting them in the next version. The released audit counts include diagnostic text. Keep raw material and comparison logs recoverable outside the scored text.

## 5. Independent checks of the evidence

**OCR.** Reran all six systems offline twice from saved inputs in temporary directories. All 12 baseline and 12 cleaned TSV tables reproduced. Per-title results, sequential edits, changed local matches, removal records and intervals also reproduced. Stage 1 moved from 7.62% to 7.68% local CER and 60.50% to 53.80% sequential CER. Uniform whole-page 3.7 scored 9.96% and 13.00%. The cleaned local difference was −2.28 percentage points (95% interval −5.65 to +0.99). Format splits are exploratory. The 2.5 and 3.8 script caps the long edge at 2,048 pixels. Its 56 logged runs used 1,210–1,258 input tokens each. Two N02 2.5 outputs were resampled. Do not impute these settings to the 3.7 cache. Fresh generation of every baseline is not reproducible from the supplied scripts.

**Reference.** PAGE XML and COCO contain 818 regions, including 55 layout-only ad groups. The 763 scored regions have 866,614 characters and 117,742 tokens after preparation. There are 125 illegibility marks and 86 other bracketed strings in 18 regions. Some are ellipses. Do not classify all 86 as conjectures without adjudication. Explain literal scoring. Sample 28 changed geometry and accounts for 357 residual edits in 667 characters. The eight-case geometry report remains a review queue.

**Blind reading.** Recomputed the Phase 3 summary from frozen inputs in a temporary copy. All JSON values agreed. The eligible frame was 238 cache-matched non-masthead regions of 15–95 original tokens. Five per title were independently transcribed. The original curator judged 163 differences, assigning 55 to reference errors, 96 to the blind reading and 12 to ambiguity. Weighted residual reference CER was 1.742% (0.335–3.618%) under the reference-retaining scenario. The estimate applies to this frame only. The curator’s dual role limits independence.

**Reading-layer screening.** Recounted 140 saved checks across 45 pages, 70 in each direction. There were 115 without flags, 20 with structural flags, four omissions and one addition. Nineteen structural checks received both flags. First-to-last saves spanned 25.71 minutes with a 4.05-second median gap. Report interface defaults, visible machine flags and the curator’s checks of continuations. The [secondary inspection](../phase6/Review.md) targeted 16 unlinked cases. T1-054, T1-055 and T1-120 remain separate adjudication questions. Do not turn unflagged checks into an accuracy estimate.

**Genre.** Compared the local checkpoint with release predictions for all 57,573 items. No label or flag discrepancies appeared. Recomputed 446/708 rule matches and 553/708 Helium matches. Macro-F1 was 0.740, or 0.697 excluding five perfectly classified obituary regions. Only 10 of 55 ad groups were linked. With a unique same-page region ID and identical linked item string, 643 earlier labels could be compared, of which 576 agreed. This differs from the reviewer’s 574/641. Snapshot geometry and IDs changed. Omit the proposed kept-versus-changed percentages until the matching rule is reconciled. The output files are dated 21 December 2026. The calls table has no timestamp field.

## 6. Boundary of this audit

This was a file, code and numerical audit. It did not establish archive completeness, authenticate old API requests, repeat model inference, re-read every scan, adjudicate disputed historical readings, verify every bibliographic claim or settle permissions. PDF checks concerned extracted text and version consistency. No manuscript, benchmark, source data or deposit file was changed.
