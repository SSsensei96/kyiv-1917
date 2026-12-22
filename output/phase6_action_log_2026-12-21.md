# Phase 6 action log · 21 December 2026

## Current position

Paper 1 is in revision. The original 35-box audit and 140 Tier-1 judgments remain frozen. The secondary scan review is a separate assessment. No corpus XML, item labels, scan images, reference PAGE files or original judgments were changed.

## Completed

- Reproduced 140 original verdicts, 63/70 and 52/70 unflagged by direction. Verified the frozen decision hash beginning B907DDEF.
- Inspected the 16 unlinked items against scans. Open the [evidence viewer](phase6/Review.html) locally and see the [case notes](phase6/Review.md). Prioritize T1-054, T1-055 and T1-120. The initial structural flags overlap and some text discrepancies were absent from the original decisions.
- Ran [phase6.py](phase6.py) to compute seven-class [confusion matrices](phase6/confusion.tsv) and [metrics](phase6/metrics.tsv) by title and overall. Exported [20 mixed-label IDs](phase6/conflicts.tsv) and [unlinked passage candidates](phase6/unlinked_candidates.tsv). These remain review queues.
- Updated the [manuscript](manuscript/Kyiv_1917_JOHD_Discussion_Draft.md), Table 3, abstract, keywords, rights wording, citations and bibliography against the local source papers. The abstract has 226 whitespace-delimited words. The body has approximately 4,245 using a line-based count excluding tables, figure links and references. Confirm the production count after typesetting.
- Updated the [seven-page briefing](pdf/Kyiv_1917_coauthor_brief_v2.pdf) and its HTML source. Headless printing failed locally. The PDF uses direct text replacement on pages 1, 5 and 7 via [revise_brief_phase6.py](pdf/revise_brief_phase6.py), with the original kept in backups/pre_phase6_brief. The script produces tmp/check6/updated.pdf for inspection. HTML and PDF convey the same main audit cautions with different wording and layout.
- Prepared a [600-item blind genre pilot](phase6/Genre_review.html). Sample d1e0431a29c0c25b includes 400 random and 200 enriched records across 387 issues. No model calls, automatic relabelling or human genre decisions were made.

## Next decisions

1. Adjudicate the disputed readings and boundaries separately from the frozen audit. Distinguish inherited OCR substitutions, omissions, header order, whole-item segmentation and missing links. Do not infer a corrected population rate from the targeted checks.
2. Review the 20 mixed-label IDs and independently label an overlapping pilot before freezing the genre guidelines. Keep the key and enrichment strata concealed during labelling.
3. Compare rules and a fixed LLM on the same unique items after reference labels are locked. Use separate issues for any development. Defer full inference until the measured precision and recall suit the historical use.
4. Resolve rights, authorship, declarations and repository deposit details with the co-authors. Verify the proposed versioned geometry changes, especially G02 and G07, before producing new reference files. No material has been published.

## Updated plan - Helium prepared offline

The 600-item review is optional. Supersedes the proposed requirement for manual labels before inference. The user will run [Gemini Helium](phase6/Helium/README.md) separately on another account. No texts were transmitted, no classification call was made and no batch was submitted. The portable [ZIP](phase6/Kyiv_1917_Helium_offline.zip) contains normalized corpus text and a separate local comparison key. Keep it private.

All 57,573 unique items fit into 1,908 groups without truncation. Offline tests exercised a simulated 40-item pilot, restart, complete JSONL import, malformed-response rejection and the 446/708 historical baseline. Synthetic results were discarded. Once real results are available, verify coverage, inspect flags, and compare the two label sets on the previously linked regions. This is a diagnostic comparison with dependent observations. Human adjudication of disputed manuscript evidence is separate from the automated genre run.

## User-run Helium classification verified

All 57,573 predictions are present. [Independent review](phase6/Helium_review.md) reproduces the linked results and checks the database and corpus inventory. Agreement improved from 446/708 to 553/708. Use Helium as provisional discovery metadata alongside the rules. The [45-item diagnostic queue](phase6/article_chronicle_review.tsv) isolates cases behind 62 manual article regions assigned to chronicles. A full rerun is unnecessary. The manuscript still describes the earlier regex-only baseline. Suggested replacement text is in the review.

## Consolidated methods guide

[Methods v3](pdf/Kyiv_1917_methods_v3.pdf) covers acquisition through Helium, with the primary audit decisions separated from follow-up observations. Page 20 gives the first-release checklist. [Build script](pdf/build_methods_v3.py) reads the workspace and uses local fonts. Review reproduction permissions for the scan excerpts before public distribution. Earlier PDFs remain unchanged.

## Local release handover

[Final folder](../Kyiv_1917_Final/START_HERE.md) · [Checks and remaining work](../Kyiv_1917_Final/RELEASE_LOG.md)


## Completed locally

- Matched the assembled corpus to the seven-title inventory across 832 issues, 3,519 pages, 57,573 items and 9,731,349 normalized words. Kept historical spelling and normalized reading text distinct. Copied 53 pipeline scripts and selected cached results.
- Collected the 49-page benchmark, OCR metrics, paired issue bootstrap, 35 blind transcriptions and 163 adjudications, eight geometry checks, 140 initial human checks and separate 16-item follow-up. Preserved the original scores.
- Verified 57,573 Helium predictions, checkpoint consistency, binary flags and zero pending items. Recomputed 553 versus 446 matches on 708 linked regions. Added both labels, three flags and the model string to the release formats. No new inference or outside transfers.
- Updated the working READMEs, manuscript section 5.5 and Table 4, abstract, limitations and issue warning distribution. N01 to N07 have 0, 3, 4, 5, 11, 0 and 2 warnings respectively. Backups are in the original workspace. Added an eight-page briefing and a 20-page methods edition without scan images.
- Built self-contained public and private readers. Copied 578 source files covering 894 pages plus 49 benchmark page images to Private. Preserved relative source paths. Kept manuscripts, historical notes, artwork and scan files outside the ZIP.
- Exercised both readers in Node with a simulated document. Checked all records and 24,079 historical slices, dates, labels, navigation, search and filter counts. Validated CSV, JSONL and TXT export payloads for 16,201 unflagged telegrams. Checked local links in the folder guide, manuscript, corpus guide and both review notes. No live browser was available for a visual or download-dialog check.
- Ran both offline research checks in the deposit copy. Inspected rendered PDF proofs. Screened payloads and files for common credential and user-path patterns. No matches remained after inspecting compressed reader data in decoded form. Created archive checksums and a data dictionary.

## Before publication

1. Confirm creator names, order, affiliations, contributions, funding and declarations. Check redistribution terms for each component. Select licences and access terms. Update RIGHTS.md and citation information before freezing the published version.
2. Confirm the final version and reserve or assign the DOI through the repository. Synchronize the metadata and manuscript. Rebuild the archive and checksums after any changes. Only upload the contents of Zenodo after approval. Nothing has been submitted.
3. Open the local reader in the intended desktop browser for a final visual check. Try an export and an available scan. Automated reader checks are complete.

## Research follow-up

The present edition supports discovery and a methods paper. A second full classification run or a new 600-item audit is unnecessary for those claims. Preserve a separate errata record for T1-054 (proposal), T1-055 (work title) and T1-120 (omitted paragraph). Their secondary review is provisional. Check the original page before quoting them. For a high-precision chronicle study, review the 45 queued items behind 62 article disagreements. This is optional for the present discovery labels.

## Maintenance

The original workspace contains output/release_tools. The staged build order is stage.py data, stage.py browser, stage.py render, local.py, sync.py, editions.py, extras.py, docs.py, handover.py, scan.py and package.py. Run scripts from the original workspace with its dependencies. Use a fresh staging destination for a new version. Review the editorial substitutions in sync.py first. The build scripts in Private are snapshots. Use Corpus/verify.py for independent offline verification.

## Archive check

Verified 3,570 ZIP members against the staged files by reading each member back and comparing SHA-256 digests. The ZIP contains 450,698,262 bytes. The extracted verification script also checked cross-format label agreement and collection totals. The standalone methods PDF duplicates the guide inside the ZIP.

~~~text
d77db2f42d426e8d634c1ac06cebeef92d5030a842550a93be3d2407f2afce40  Kyiv_1917_v1.0-rc1.zip
5252164f69827faa32bfd1585f1f0a06820ccb64187df40642678a417fcb41eb  Kyiv_1917_Methods.pdf
~~~
