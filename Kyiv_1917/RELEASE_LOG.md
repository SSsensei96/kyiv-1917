# Release log · 21 December 2026 · 1.0-rc1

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
