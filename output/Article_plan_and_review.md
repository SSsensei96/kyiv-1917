# Preparing the 1917 Kyiv press for historical research
> **Pre-repair review.** For the current scores, corrected metadata, outstanding checks and instructions see [the technical update](Technical_changes.md) and [methods v2](pdf/Kyiv_1917_methods_v2.pdf). Use these newer figures for the manuscript.

## Article plan and technical review | 18 December 2026

**Recommendation.** Write a *Journal of Open Humanities Data* (JOHD) **discussion paper** about how editorial choices affect the reuse of a bilingual newspaper corpus. The strongest example is a box whose lower edge moved down by 248 pixels after automatic transcription. A researcher can retrieve a perfect match to the old text and still miss the last paragraph on the scan. That example connects layout, reference construction and the meaning of an accuracy score.

**Decision now.** Draft the corpus description and methods. Keep the adjudicated rate, final tables and public release open. The current 49-page benchmark evaluates diplomatic text. It does not establish the accuracy of the normalized corpus.

### Journal and format

The December methods memo names JOHD. Its [scope and 2025 metrics](https://openhumanitiesdata.metajnl.com/about) indicate a Scopus CiteScore of 1.2 and rank 42/175. That is the top quarter in [General Arts and Humanities](https://www.peeref.com/journals/30801/journal-of-open-humanities-data). [SCImago 2025](https://www.scimagojr.com/journalsearch.php?clean=0&q=21101102022&tip=sid) places the journal in Q2 in Arts and Humanities (miscellaneous), Q3 in Library and Information Sciences and Q4 in Information Systems. Record the metric, year and category required by the institution. Neither ranking establishes a Journal Citation Reports quartile.

- **Primary route.** JOHD publishes discussions of practical challenges, limitations and methods. Use the [discussion template](https://www.overleaf.com/latex/templates/johd-discussion-paper-template/xphnthfxgmmk), 3,000–5,000 words, abstract up to 250. Count captions and notes. Use measurements to document fitness for reuse. JOHD excludes papers centered on empirical research claims.
- **Short alternative.** For a release announcement, the [data paper template](https://www.overleaf.com/latex/templates/johd-data-paper-template/tpvhzvpdgssp) allows 1,000–1,500 words. Allocate 180 to context, 450 to methods and checks, 300 to the dataset, 300 to reuse and 100 to captions. Place the scoring comparison in repository documentation.
- **If SJR Q1 is mandatory.** [Digital Scholarship in the Humanities](https://www.scimagojr.com/journalsearch.php?clean=0&q=21100465194&tip=sid) is Q1 in Linguistics and Language in 2025. [OUP permits](https://academic.oup.com/dsh/pages/general_instructions) full papers normally up to 9,000 words excluding notes and references, with standard or open access licensing. For this route, test how layout and orthographic choices change retrieval of historical names. Expand to roughly 7,500 words with an independently checked retrieval set, issue-level paired analysis, a comparison to a published evaluation method and analysis of false positives and omissions. The current aggregate scoreboard alone cannot support that argument.

## 1. Proposed manuscript

**Working title**  
*From scan to searchable text: Preparing Ukrainian and Russian newspapers from Kyiv, 1917, for reuse*

**Central question.** What evidence does a reader need to decide whether a newspaper transcription is suitable for finding a passage, counting terms, studying historical spelling or quoting a source?

**Supporting questions**

1. How can a researcher trace an item through source scans, overlapping transcriptions, editorial normalization and linked regions?
2. When can a reference approved by a person still inherit layout or transcription errors from an automated draft?
3. How do reading order, repeated passages and the length of a search string change what an OCR score tells the reader?

**Provisional abstract**

Researchers searching the Kyiv press of 1917 need to find passages across spelling variants while retaining access to the forms printed on the page. We describe the preparation of 832 issues from seven Ukrainian- and Russian-language newspapers. The collection pairs machine transcriptions in historical spelling with a normalized reading layer and a separate set of 49 pages reviewed against scans. We explain how page slicing, overlap removal, item segmentation and language-specific editing affect these resources. A worked example follows a region whose boundaries changed after its text was generated. We describe how blind transcription of 35 sampled regions can expose disagreements about printed text, table formatting and region boundaries. We distinguish the recovery of local passages from the reproduction of a page in sequence and show how to interpret each measure when selecting a text layer. The paper provides practical guidance for search, quotation, corpus comparison and the documentation of uncertainty in historical newspaper collections.

*Before submission, add the verified release identifier, narrow the abstract to the deposited files and finish the quality statement. Suggested keywords include historical newspapers, Kyiv, Ukrainian, Russian, optical character recognition and corpus preparation.*

### Section-by-section writing plan

| Section | Words | Paragraph sequence and evidence |
|---|---:|---|
| Context and motivation | 500 | Open with finding and quoting a name in historical spelling. Introduce the language and calendar problem, then explain how page layout affects discovery. Contrast the intended uses with existing Ukrainian and European collections. |
| Dataset description | 600 | Give title, language, date, edition and local scan coverage. Describe one undated issue. Explain IDs, file formats, links, permissions and version. Include the repository, DOI, object names, languages, creation dates, licence by component and publication date when known. |
| Method I. From image to text | 800 | Trace one issue from NBUV or GPIB through page selection, skew and column handling, overlapping crops, transcription, stitching, repairs and segmentation. Give the actual prompt, model and retry history where available. Diagram where raw and normalized texts diverge. |
| Method II. Building a reference | 750 | Reconstruct page selection, advertisement handling and region editing. Give the prefill provenance table, explain the independent transcription instructions, locking and adjudication, and report sampling weights. Disclose the curator’s prior exposure and how ambiguous cases were handled. |
| Results and discussion | 850 | Use a changed box and a subscription table to illustrate two avoidable errors. Explain local versus sequential scoring, the chunk sensitivity figure, text coverage, missing regions and selection limits. Add final adjudicated estimates only after reconciliation. Put all six system configurations in the supplement. |
| Implications and applications | 550 | Demonstrate a reproducible lookup, discuss unsupported uses and identify how others can replace one layer without breaking IDs. End with a short checklist for reuse and versioning. |
| Captions, notes and reserve | 350 | Record denominators, dates, versions and scope in captions. Leave room for edits. |
| **Total** | **4,400** | Abstract, title, affiliations, table/figure bodies and references outside this budget. |

**Suggested opening example.** In issue 1 of *Golos Sotsial-Demokrata*, 14 March 1917 Old Style, find page 1, region 6. The initial text ends mid-phrase at “Вѣрный знамени международ”. The later crop includes further lines. Explain how changing the rectangle without retranscribing it alters which words count as omissions. Have the curator confirm the reading and archive attribution before using the illustration.

**A second, reproducible lookup.** In the processed folder, find `kyiv1917-N01-19170303-i062-p01` in `tier2_benchmark/sample_manifest.tsv`. Use its image filename and source page number. In `regions.tsv` find suffix `-r001` and follow its item link to `-a001` in `xml/N01/kyiv1917-N01-19170303-i062.xml`. Compare the masthead in the scan with the normalized headline КИЕВЛЯНИН and the region text containing Цѣна. Explain the different textual extents. The page has both Julian 3 March and Gregorian 16 March. Extract the item’s own head and paragraphs separately from its embedded diplomatic text to avoid counting it twice.

### Tables, figures and supplement

- **Table 1.** Issues, normalized words, local scan matches, warning flags and benchmark pages by newspaper. Keep the two calendars explicit.
- **Figure 1.** Show the sequence from scan through raw slices to normalized items, with a separate branch from the scan to reviewed PAGE XML and a blind crop. Connect branches by IDs. Mark automated and human steps.
- **Figure 2.** Show sample 28 before and after the boundary change if redistribution permits. Caption the original and final heights and the fixed text. If images cannot be published, use a coordinate diagram.
- **Table 2.** Report reference provenance and adjudication flow. Give the eligible frame, selected boxes, raw disagreement, resolved changes, ambiguity scenarios and approximate intervals with units. Document any revised normalization as a separate run.
- **Figure 3.** Plot CER at 125, 250, 500 and 1,000 characters and full regions. Show the sequential and uncovered-text measures separately. The curves cross at different points for different comparators.
- **Supplement.** Versioned scoring code, pre-processing rules, run manifests, per-title and per-genre metrics, missed-box log, link checks, examples of difficult decisions and a guide to recomputing all published counts.

### Relationship to the eight papers in the folder

| Work | Use it in the manuscript |
|---|---|
| Shvedova & Lukashevskyi, [PluG](https://doi.org/10.5334/johd.552) and [GRAC / PressMint](https://aclanthology.org/2026.pressmint-1.5/) | Situate the corpus among Ukrainian historical resources. Explain the distinct focus on parallel representations and scan-level evidence. Check title and issue overlap before any novelty claim. |
| Westerling et al., [LwMDB](https://doi.org/10.5334/johd.304) | Follow this JOHD discussion example for coverage gaps, metadata choices and reuse. |
| Ehrmann et al., *Language Resources for Historical Newspapers: the Impresso Collection* (LREC 2020, pp. 958–968) | Discuss how document structure, provenance and enrichment affect access to historical press collections. |
| Schmidt, Kamlah & Weil, [Reichsanzeiger-GT](https://doi.org/10.1016/j.dib.2024.110274) | Compare ground-truth units, image linkage and verification. Avoid comparing raw error rates across different materials. |
| Bourne, [Reading the unreadable](https://doi.org/10.1093/llc/fqaf151) | Position image-to-text transcription as a preparation choice. Specify layout, model history, cost evidence and failure handling. |
| Wilson Black, [Creating specialized corpora](https://doi.org/10.1093/llc/fqac079) | Distinguish source selection from downstream retrieval and show how each shapes a research sample. |
| Hill & Hengchen, [Quantifying the impact of dirty OCR](https://doi.org/10.1093/llc/fqz024) | Motivate task-specific validation. Do not transfer thresholds from a different language, genre or period. |

## 2. Review findings in order of urgency

### Before finishing adjudication

**Keep the original lock.** The imported and locked files have identical SHA-256 digests matching the action log. The session-one snapshot matches the saved JSON at review time. The 35 IDs are distinct, present and nonempty, and the sampling algorithm reproduces their order with seed 1917. The December 8 status note and Word memo predate the import. Do not reimport, relock, redraw the sample or change normalization mid-session.

**Resume samples 6 and 12, then 18–35.** There are 163 non-equal word-alignment segments. The 76 decisions comprise 38 blind-typo labels, 37 prefill-error labels and one ambiguous label. Fourteen boxes have all their differences decided and sample 7 matches exactly. Sample 6 still has differences 1–4, sample 12 has difference 1 and the remaining 18 boxes have 82 unresolved differences. A decision can cover several words.

**Correct the scoring unit.** In `run_phase3_blind_check.py`, `compute_word_hunks` separates insertion and replacement operations. The scoring loop around lines 418–452 sums distances on separate strings. This loses spaces and double-counts some splits. Across all raw pairs the sum is 935 edits versus 736 on whole strings. Sample 12 gives 50 versus 6. These are checks on disagreement before verdicts, not estimates of the final error or its bias.

1. Agree on one reading across adjacent changes, particularly hyphens and dash spacing in 6 and 12. Confirm the joined sentence against the scan after applying custom decisions. Keep genuine uncertainty separate from formatting conventions.
2. Sample 27 contains a subscription table. Its reference includes Markdown pipes and alignment codes that survive the current preparation function. Document the cell order and remove only markup symmetrically in a separately versioned analysis. Preserve printed dashes and prices. A second affected reference is `N03-19170328-i002-p01-r004`. Keep the original sampling frame even if corrected token lengths change.
3. Sample 28 has the same prefill text at 316 × 457 and 316 × 705 pixels. Review the lower lines and record a layout/text mismatch separately. The 91-word reference and 128-word blind reading explain why excluding long boxes based on the reference can miss a shortened reference. Do not drop either difficult case to lower the rate.
4. Reconstruct each box with agreed text and compute one edit distance per box against the frozen reference. Keep or replace ambiguous spans in separate scenarios. Review the exact match and a selection of agreements against images because two readers can share an error.
5. Use [the read-only checker](check_adjudication.py) from the project root with `python -B output/check_adjudication.py` in an environment with Pillow and RapidFuzz (review used 3.14.7 for RapidFuzz). It prints remaining IDs, validates alignment fingerprints, and withholds residuals until completion. It preserves the original tokenization, including tables. It cannot determine whether a decision is correct. A fingerprint mismatch requires review of the inputs or alignment version. Do not bypass it by renumbering verdicts.

**Check geometry outside the sample.** [The review list](geometry_review.tsv) contains 69 final regions with matching prepared text on the same prefill page but different coordinates. It compares the December 5 snapshot to current PAGE XML. Each candidate has one same-page text match. Twenty-one meet the audit frame rules. Prioritize large edge shifts and area changes. Identical short strings can belong to different regions, so each row is a lead. The separate crop-cache test gives 494 matches at identical coordinates and 70 further matches by text. The tests use different sources. Neither establishes that all changed boxes have defective references.

### Before freezing the article tables

| Finding | Implication and correction |
|---|---|
| The methods memo calls the pipeline best. | Pooled local CER is 7.64% versus 9.98% for uniform 3.7. Yet 3.7 has fewer local edits on 37/49 pages, and excluding N02 gives 6.47% versus 6.60%. Show distributions and weighting. At 1,000 characters the uniform comparator already wins. The title-matched comparator first wins at the whole-box setting among the settings tested. |
| Matching is described as exact and order independent. | `evaluate_tier2_benchmark.py` lines 145–209 search candidate spans heuristically. Order matters inside a chunk. Spans may overlap or be reused. Oracle Tesseract receives human crops and direct scoring. Treat it as a diagnostic. Report conventional sequential CER alongside local CER. |
| The memo says matched models isolate slicing. | Model labels match by title. The page and slice systems can also differ in scale, prompt, masking, retries, patches and context. N02 is a legacy batch. N05 has a separate patch script. Establish actual run provenance before claiming identical engines. No causal slicing claim. |
| The 23.41% residual is called duplication. | It is 249,289 of 1,064,710 output characters outside selected spans. Inspect seams, ads, headers, incorrect page assignment and matcher failures separately. The current loader suppresses only all-ad-linked slices and some exact boundary lines. Whole-page masking differs. |
| The 50-removal audit is called precision. | The audit searches for up to 70 characters of preview in source and repaired files. All 50 have hits in both. That does not prove two full copies existed or that the intended one survived. Check full block multiplicities and page positions against scans. This audit concerns normalized material. |
| The temperature and repeatability claims exceed the logs. | Matched cache shows 47 calls at 0.0, two at 0.25 and seven at provider default. The two 0.25 entries are replacements. Distinguish 56 retained outputs from total attempts. The 3.7 cache has only model and text. Avoid a universal token-limit claim and any ±1–2 point run variance without repeat trials. |
| The memo describes box weighting as primary. | Code weights within-title CER by eligible character counts and WER by eligible token counts. Box shares are a sensitivity analysis. The 35 boxes occupy 24 pages in 23 issues. Label bootstrap intervals approximate. Never generalize to all 564 unchanged boxes or all issues. |

### Before depositing the data

- **Repair metadata in a versioned build.** In `pipeline_scripts/04_corpus_curation_and_alignment/build_prereform_layer.py` near lines 228 and 273 read `language_iso` from the issue table. All 832 diplomatic XML language attributes and 832 Markdown language fields are blank. Near lines 233 and 278 derive paths relative to each output file. All 832 XML and 832 Markdown back-links fail file-relative resolution. From `prereform/xml/N01/` the correct prefix is `../../../xml/N01/`, with the analogous Markdown path. All intended targets exist. Test every link and document which other paths use the processed root. Avoid rebuilding live Tier 1 over verified synchronization fields.
- **Disclose incompleteness.** The diplomatic audit records 48 API error markers across N02 issues 218/219 and N05 issues 169/170, plus 119 truncation markers in 70 issues. Repair with logged provenance or release exclusions and machine-readable flags. Keep normalized quality labels separate. Identify the undated N05 issue 005 as unresolved in the time window. Only 427 issues have local scans linked, and only 416 pass the initial dated, scan-available quality filter.
- **Reconcile links and counts.** Current editorial links cover 698/763 boxes (91.5%), leaving 65 without item links. The earlier audit’s 709 predates 11 removals. Split comma-separated IDs before checking targets. All components resolve. Of 471 items carrying region links, 444 contain diplomatic text. The separate corpus-wide 57,060/57,573 figure measures fuzzy item-to-slice coverage. Check a stratified set by title and link complexity against scans for correctness.
- **Version the documentation.** Update the root README, processed README, status memo and generated report together. Use `evaluation/` for the six-system comparison. Keep `evaluation_diplomatic/` and the December 7 review as history. The current evaluator defaults to its parent folder, which differs between the two script copies. Give explicit `--bench` and `--processed` arguments and rerun on a staging copy. Freeze dependency versions and record cache hashes.
- **Package for reuse.** Verify redistribution separately for archive images, derived texts, annotations, code and cached outputs. Where scans cannot be shared, provide permitted source locators and reconstruction instructions. Remove private working files, annotator identifiers, local paths and backups. Deposit a versioned release with a data dictionary, checksums, code archive, documented sample, limitations and citation file. Test a fresh download and DOI resolution. Confirm consent and credit, funding, competing interests, contributions, and the template’s AI declaration for drafting and processing. No deposit or licence is assumed here.

## 3. Audit trail and stopping point

Run history and evidence are under `Scans and Transcription/processed/`. The counts above use `metadata/{titles,issues,items}.tsv`, both XML trees, diplomatic Markdown, `prereform/diagnostics/prereform_audit.tsv` and the following files in `tier2_benchmark/`.

- `sample_manifest.tsv`, `regions.tsv`, `page_xml/`, `page_xml_prefill_snapshot_2026-12-05/`, crop cache and `aligned_items_modern_vs_prereform.tsv` establish coverage, coordinates and provenance.
- `evaluation/{box_level_scores,page_extra_text,chunk_size_sensitivity,per_page_metrics,stage1_missed_boxes_audit,dedup_sample_50_audit}.tsv`, the Tier 2D report and `audit_logs/` establish the archived comparisons and run settings.
- `phase3_blind_check/` holds the sample, lock, log, snapshot, decisions and handoff crops. Review used the stored decisions and inspected crops 12, 27 and 28. It did not adjudicate for the curator.

I parsed the issue XML, checked IDs and file references, reconstructed the sampling order and raw disagreements, and reaggregated archived edit and coverage counts. I did not run paid inference, rerun the full span search, certify every scan or verify redistribution rights. All proposed changes are separate from the source files. The companion [methods guide](pdf/Kyiv_1917_methods.pdf) explains the calculations and their limits.
