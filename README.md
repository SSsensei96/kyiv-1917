# Kyiv newspapers, 1917

Private research workspace for the seven-title corpus. The collection covers 832 issues in Russian and Ukrainian. Use the [working files](https://github.com/SSsensei96/kyiv-1917/releases/tag/workspace-2026-12-22) for the full data, including local scans. The software and score tables are in Git.

**Start with the current [Word draft](output/manuscript/Kyiv_1917_Data_and_Methods.docx) or [PDF preview](output/manuscript/Kyiv_1917_Data_and_Methods.pdf).** The full older paper, outlines and prior briefs are retained for comparison. The [model provenance table](MODEL_PROVENANCE.tsv) records corrections to the historical metadata. The [workflow guide](WORKFLOW.md) describes each processing step and its dependencies.

## Restore the data

Clone with Git or download and unpack the repository. Download the ZIP files you need from the release into a separate folder. Use Python 3.12 from the root of your checkout.

```sh
python -B restore.py /path/to/downloads --check-only
python -B restore.py /path/to/downloads
```

The utility checks [SHA-256 digests](SHA256SUMS.txt), restores the original relative paths, skips identical files and stops on a conflict. Use a fresh checkout on a local filesystem with hard-link support. You can also verify the archives against the manifest and extract them by hand. The large input files are for local work. Keep them out of commits.

| To work on | Download |
|---|---|
| Word text, tables, archived scripts, score comparisons | Git checkout alone |
| Full OCR rescoring and N05 repair-marker check | working-corpus.zip and source-texts.zip |
| Image inspection and annotation | benchmark-images.zip |
| Genre checkpoint, review viewers and diagnostic blocks | analysis-inputs.zip plus working-corpus.zip |
| All available source scans | scans-N01.zip through scans-N07.zip |
| Self-contained historical edition | Kyiv_1917_v1.0-rc1.zip, extracted separately under Kyiv_1917/ |

For a full restoration, select the 12 data ZIPs. GitHub’s automatically generated source archives are alternative copies of the code. They are not data inputs.

## Start with a small check

From the repository root, run `python -B output/same_model_review/same_model.py` with Python 3.12. This reproduces the exploratory comparison from the cleaned OCR scores without an API call or external package. It rewrites four local tables. See the [sensitivity checks](output/same_model_review/sensitivity.tsv).

## Which version should I use?

- [Revision history](output/REVISION_LOG.md) records the evidence behind changes. [Issue coverage](output/ISSUE_COVERAGE.md) reports coverage by title and month.
- [N06 working correction](output/n06_review/README.md) removes disagreement logs from the historical layer. Use [the corrected tables](output/n06_review/cleaned/evaluation_v2/) for analysis. The original candidate and older briefs retain the earlier numbers. Do not overwrite the full historical layer with the N06-only inspection file.
- The curator identifies Gemini 2.5 Flash as the initial OCR model for N01 and N02. The later N01 direct modernization is separate. N02 cleaning used the script identifier deepseek-flash. N05 has evidence of 3.7 Flash repairs. The original build defaults, reports and historical metadata are retained for audit.
- The label “same model” in the comparison files means the reported initial model. Model settings, image size and repair history differ. Use the nine-page symmetric sensitivity check.

Keep the collection in the project team. Redistribution terms for individual components are not specified by this repository. No API credentials are provided. Some historical production scripts make paid external calls when run. Review their inputs and settings first.
