# Kyiv 1917 · Data description and methodology

Outline for a JOHD Discussion Paper · 22 December 2026

**Organizing question.** How can historians search across newspapers printed in different orthographies and still trace a finding back to the wording and layout of a particular page?

**Proposed structure.** Retain the draft’s numbering so that the existing Results section can stay at §5. Section 2 describes what a researcher receives. Section 3 explains the editorial decisions that produced it. Section 4 explains how each use was tested. Aim for about 1,850 words across the three sections, including their captions and notes. The detailed [audit](Pre_draft_audit_2026-12-22.md) and [coverage tables](../ISSUE_COVERAGE.md) supply the supporting evidence.

## 2. Data description · about 500 words

### 2.1 Collection scope and uneven survival · 150 words

**Lead with the historical choice.** Seven Kyiv newspapers bring Russian and Ukrainian reporting, contrasting political affiliations and three- to six-column layouts into one study period. Give the inclusive dates as 1 March–1 November 1917, Old Style. November contributes one calendar day.

- State the acquisition rule in the curator’s voice. “We collected all publicly accessible issues we could locate for the seven selected titles within the study period.” Identify NBUV, GPIB and supplementary local scans for *Kievskaya Mysl*.
- Explain the availability constraint with one example. August–October accounts for 113 of 158 *Kievskaya Mysl* issues. The seven titles occur together in May, July and August, at different frequencies. Numbering gaps cannot establish whether publication, survival or access explains an absence.
- Give the scale once. The 832 issues comprise 3,519 pages, 57,573 segmented items and 9,731,349 normalized word tokens.

**Table 1. Seven newspapers and their observed coverage.** Use one row per title with ID and name, language, political affiliation, typical columns, dated span, issue count, numbering gaps and words. Split N02 main and evening numbering in a note. Flag the undated N05 issue and N04’s unknown number. Replace the aggregate political claim with a blank cell. Move monthly counts and scan availability to the supplement.

### 2.2 Two text layers and a page reference · 180 words

**Introduce the units through their uses.**

1. **Historical-spelling transcription.** The automated OCR retains period spellings and page divisions. Its 24,079 slices can overlap. An inspection copy flags failures and trims exact overlaps. A historian checking a quotation should consult the scan where available.
2. **Normalized reading text.** Segmented items support searches and comparisons. Russian spelling was modernized. Ukrainian processing targeted historical glyphs while retaining period vocabulary and morphology. These describe editorial aims. An item can combine notices or represent part of a longer piece.
3. **Reviewed page reference.** The 49-page subset records region geometry, order, text and links. Distinguish the 763 editorial regions scored for text from 55 grouped advertisements retained for layout.

**One example to carry into Figure 1.** A notice can continue outside its printed region and be reunited in the reading text. A longer modernized item can therefore be faithful to the page. The next section explains how links were built, and §4.4 explains how the curator checked this case.

### 2.3 Identifiers, formats and access · 110 words

- Trace one path from a normalized item through its issue and page IDs to candidate historical slices and, on benchmark pages, annotated regions. Explain that links can be many-to-many. Candidate links exist for 57,060 items. The remaining 513 have no slice match.
- Group formats by task. Use JSONL and TSV for analysis, XML and Markdown for reading and structure, PAGE XML and COCO for layout. Give one concrete ID in the reuse section instead of listing every naming pattern here.
- State that the candidate excludes scan images. Distinguish local scan locators from public access. Insert verified creator names, creation dates, repository, version, persistent identifier and component licences when settled.

*Reserve about 60 words for Table 1 notes and the transition.*

## 3. Methodology I · Constructing and linking the corpus · about 600 words

### 3.1 Acquisition and selection of issues · 90 words

- Start with 1,163 source transcription files. Date filtering excluded 331 and retained 831 dated issues plus one undated record, N05 no. 5. Explain the exception without assigning an inferred date.
- Preserve original issue numbers and separate N02’s 41 evening editions from its main series. The metadata field is `edition`.
- Define the word count as sequences of letters allowing internal hyphens or apostrophes. Numerical strings alone do not count. Separate this definition from benchmark whitespace tokens.

### 3.2 From page image to historical spelling · 160 words

**Explain why layouts required different approaches.** Dense columns, changing margins and continuations complicate the choice of image area sent for recognition.

- N01 and N02 used six horizontal parts per page. Attribute Gemini 2.5 Flash to the curator’s account. The early files preserve part markers without a model identifier. The original N02 OCR script was lost.
- N03–N05 and N07 used column-oriented processing with title-specific segmentation and scaling. Use N03’s deskew and overlap as one example. Place the remaining settings and their evidence in a supplementary table.
- N06 combined two offset passes. In the corrected derivative, separate diagnostic disagreements from historical text before scoring. Preserve the source logs for audit. Report the score change in §5.

**Figure 1. From a newspaper page to linked text and reference regions.** Draw one branch from a scan to title-specific OCR, historical slices, normalization and items. A second branch leads from selected scans to reviewed PAGE regions. Label candidate links separately from processing steps. Keep the November N01 rerun outside the released workflow.

### 3.3 Normalization and segmentation · 150 words

- Describe joining split lines and continuations, resolving overlaps and applying the two language policies. In N01, issue 61, p. 2, slice s002 reads “Онъ вернулся въ нашъ городъ.” Item a004 reads “Он вернулся в наш город.” In N03, issue 13, p. 4, both slice s004 and item a012 retain “кляса”. These paired text examples illustrate the policy. State how embedded Russian passages were treated.
- Distinguish transcription from cleaning. The surviving N02 cleaner requests stitching, deduplication and modernization using `deepseek-flash`, followed by rule-based spelling cleanup. Keep the full per-title model list in the supplement.
- Explain how headings, separators and quotation blocks delimit items. Describe the 51 targeted page repairs separately from deterministic deduplication. Of 1,646 removed blocks or runs, 1,583 came from N02. The 50-snippet check confirms prior presence only.

### 3.4 Alignment, quality flags and genre assignment · 140 words

- Explain same-page matching using normalized words and three-word sequences. A candidate link means that the texts overlap sufficiently for inspection. Record missing and multiple links.
- Distinguish automated issue warnings from manual verification. Mention failed historical slices and truncation markers so readers can filter the inspection copy.
- Introduce the seven genre categories, original rule labels and additional Gemini Helium predictions (`gemini-helium`). Explain the mixed-content, boundary and uncertainty flags. Both labels remain available. Document the run record, grouping and smaller retries in the methods supplement.

*Reserve about 60 words for Figure 1 and its caption.*

## 4. Methodology II · Evaluating the reference and the reading text · about 750 words

### 4.1 Page selection and reference annotation · 175 words

**Make the sampling sequence explicit.** Of 832 issues, 416 were dated, passed the issue checks and had a recorded scan path. Locating scans and requiring at least two segmented items per page yielded **866 eligible pages from 405 issues**.

- Select seven pages per title from six issues. One consecutive pair near the temporal midpoint tests continuity. Five other issues span date quantiles subject to page-position quotas. In total, 42 of 49 pages come from positions 1–3. Explain the underrepresentation of back pages.
- Describe Gemini 3.7 Flash layout, text and genre prefill, the saved pre-edit snapshot, curator review and subsequent ID and link corrections. Explain grouped advertisements and scoring exclusions.
- Define the reference as curator-reviewed historical spelling. Marked illegibility and bracketed readings remain in the scored strings. The prepared editorial reference contains 866,614 characters and 117,742 tokens.

### 4.2 Independent transcription and adjudication · 130 words

- Define the cache comparison. Prepared text matched a cached prefill for 564 regions and did not match for 199. This is a proxy for editing history.
- Restrict the blind exercise to the 238 matching non-masthead regions with 15–95 original tokens. A second reader independently transcribed 35 regions, five per title, without seeing the reference.
- State that the original curator adjudicated all 163 differing spans against scans. Explain the competing readings for ambiguous print, whole-region distance and weighting by eligible characters or tokens. Resample regions within titles. Describe self-adjudication and the narrow frame as limitations. Reserve sample 28 and residual reference error estimates for §5.1.

### 4.3 OCR comparison and uncertainty · 200 words

- Identify six workflows. Compare Stage 1 primarily with uniform whole-page Gemini 3.7 Flash for both local and sequential measures. Secondary comparisons are uniform 2.5 Flash, a title-specific whole-page configuration, full-page Tesseract and Tesseract given the verified boxes. The last has access to reference geometry.
- Specify common text preparation, ad handling and caches. Report the 2,048-pixel long-edge cap for the 2.5 and 3.8 whole-page runs. Mark unrecovered 3.7 settings separately. Distinguish reproducible rescoring from generating the original predictions.
- Define local character error rate as summed edits from independently matched chunks of about 250 characters divided by reference characters. Reuse of a span can conceal duplication. Sequential CER compares ordered page strings and is sensitive to omissions, insertions and order. Include the extra-text measure and word recall as complementary diagnostics.
- Estimate paired differences using 10,000 within-title issue resamples, keeping both pages of a pair together. Identify the format split and exclusion of N02 as exploratory. Put corrected estimates and sensitivity results in §§5.2–5.3.

### 4.4 Curator screening of the normalized layer · 145 words

- Sample ten regions and ten items per title separately. The 140 checks covered 45 pages and could overlap. Distinguish region-to-item omissions from item-to-scan support.
- Explain the curator’s decision rule. Inspect the surrounding page for continuations. Reserve addition and omission flags for substantive discrepancies. Treat missing frames and suspected merges as structural concerns. An unlinked item alone does not establish a transcription error.
- Disclose visible diagnostic flags, the default correct-link choice for linked records and initially empty error fields. The first and last saves were 25.7 minutes apart with a median gap of 4.05 seconds. Timing measures saves. Present the tally as initial screening judgments.
- Describe the subsequent AI-assisted inspection of 16 unlinked items separately. Keep case findings and any later adjudication distinct from the frozen decisions.

### 4.5 Genre agreement · 100 words

- Compare each linked region’s curator-reviewed label with the two predictions for its first linked normalized item. The 708 regions select 451 distinct items. Only ten of 55 ad groups are linked.
- Report agreement, per-class support and macro-F1 in §5.5. Note repeated items, machine-prefilled reference labels and sparse classes. Include sensitivity to the five obituary regions in the supplement. Avoid extending the linked-region results to all 57,573 items.

## What stays outside the main methods

| Destination | Material |
|---|---|
| Results | Corrected CER and intervals, Phase 3 estimates, initial screening counts and follow-up cases, genre performance. Cite Table 4 directly. |
| Supplement | Monthly counts, numbering conventions, scan availability, title-specific settings and evidence, normalization examples, matching thresholds, prefill comparison rule, retry accounting and sensitivity analyses. |
| Internal history | Superseded N01 rerun, private paths, diagnostic blocks and operational troubleshooting. |
| Deposit and declarations | Confirmed rights, licence scope, creator roles, persistent identifier, citation, funding, competing interests and AI disclosure. |

**Before drafting final prose.** Use the corrected derivative only with its matching versioned documentation. The current ZIP still contains the original N06 text and results. The [audit](Pre_draft_audit_2026-12-22.md) lists the remaining release dependencies.
