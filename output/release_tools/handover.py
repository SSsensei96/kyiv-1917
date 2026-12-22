from stage import *
write(F/'START_HERE.md',"""# Kyiv 1917 · Final folder

**21 December 2026 · Version 1.0-rc1 · Local release candidate**

## Read and filter

Open [the reader with local scans](Private/Explore_with_scans.html) in a current desktop browser. Keep it beside its Scans and Transcription folder. Select the papers, genre and dates you want. Open an item to read its issue or the historical page. Use the source link where available. All 57,573 normalized items are searchable. Original files are available locally for 894 of 3,519 pages. Use [the standalone reader](Corpus/Explore.html) when moving only one file.

## Find the files

| Folder | Contents |
|---|---|
| [Corpus](Corpus/README.md) | Unpacked deposit copy with texts, annotations, code, methods, reader and verification script |
| [Zenodo](Zenodo/) | ZIP, standalone methods PDF and checksums. Only these three files are intended for deposit after approval. |
| [Private](Private/) | Local scans, reader, editorial materials, historical logs and build sources. Keep this folder private. |

[Release log and remaining decisions](RELEASE_LOG.md) · [Zenodo metadata draft](Private/ZENODO_METADATA.md) · [Field guide](Corpus/DATA_DICTIONARY.md)

## Writing and review

[Manuscript](Private/output/manuscript/Kyiv_1917_JOHD_Discussion_Draft.md) · [Updated briefing](Private/output/pdf/Kyiv_1917_coauthor_release_brief.pdf) · [Illustrated methods](Private/output/pdf/Kyiv_1917_methods_v3.pdf) · [Scan review](Private/output/phase6/Review.html) · [Helium results](Corpus/output/phase6/Helium_review.md)

The working project remains in its original location. Use this folder for the handover. Historic files in Private retain some original workspace references. The current log supersedes earlier task lists.
""")
write(F/'RELEASE_LOG.md',"""# Release log · 21 December 2026 · 1.0-rc1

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
""")
write(A/'ZENODO_METADATA.md',"""# Zenodo record draft · private checklist

**Title**  
The 1917 Kyiv press | Seven Russian and Ukrainian newspapers with parallel transcriptions, genre labels and an OCR benchmark

**Resource type** Dataset  
**Candidate version** 1.0-rc1  
**Coverage** Kyiv, Ukraine · 14 March to 14 November 1917 Gregorian · 1 March to 1 November Julian  
**Languages** Russian and Ukrainian. Documentation in English.

## Description for the record

This collection brings together 832 issues of seven newspapers published in Kyiv during 1917. It contains 3,519 pages, 57,573 normalized text items and 9,731,349 normalized words. Historical transcriptions preserve period spelling in 24,079 scan slices. Both Julian and Gregorian dates are recorded where known.

An offline HTML reader supports search, filtering, reading and export. Each normalized item carries a rule-based genre label and a Gemini Helium prediction with mixed-content, boundary and uncertainty flags. These labels support discovery. Agreement on 708 linked benchmark regions was 78.1% for Helium and 63.0% for rules. Performance varies by genre.

The archive includes Markdown, XML, JSONL and TSV files, PAGE XML and COCO annotations for 49 pages, six-system OCR evaluation results, independent reference checks, a reading-layer audit, processing code, documentation and a checksum verifier. Source scans are excluded. The accompanying methods PDF is also inside the ZIP.

**Keywords** Kyiv, 1917, historical newspapers, Ukrainian, Russian, digital humanities, historical OCR, pre-reform orthography, newspaper genres, corpus linguistics

## Complete before submission

- Add creators in publication order, affiliations and verified ORCIDs if supplied. Add contributors, funding and acknowledgments as appropriate. No creator identity was inferred from the local account.
- Confirm the release version, access conditions and licences for texts, derived annotations, software and documentation. Synchronize RIGHTS.md. No licence or DOI was invented.
- Use the actual publication date. Add the assigned version DOI to the citation and manuscript, and related publication identifiers when available.
- After any changes, rebuild and recheck the archive. Deposit the ZIP, Methods PDF and SHA256SUMS.txt from the Zenodo folder only. Keep this note, all Private material and the working project offline.

**Citation template**  
[Creators] ([publication year]). The 1917 Kyiv press | Seven Russian and Ukrainian newspapers with parallel transcriptions, genre labels and an OCR benchmark (version [release]). Zenodo. [version DOI]
""")

