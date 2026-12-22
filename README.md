# Kyiv newspapers, 1917

Private research workspace for the seven-title corpus. The collection covers 832 issues in Russian and Ukrainian. Use the [working files](https://github.com/SSsensei96/kyiv-1917/releases/tag/workspace-2026-12-22) for the full data, including local scans. The software and score tables are in Git.

## Start with a small check

From the repository root, run `python -B output/same_model_review/same_model.py` with Python 3.12. This reproduces the exploratory comparison from the cleaned OCR scores without an API call or external package. It rewrites four local tables. See the [sensitivity checks](output/same_model_review/sensitivity.tsv).

## Which version should I use?

- [Revision history](output/REVISION_LOG.md) records the evidence behind changes. [Issue coverage](output/ISSUE_COVERAGE.md) reports coverage by title and month.
- [N06 working correction](output/n06_review/README.md) removes disagreement logs from the historical layer. Use [the corrected tables](output/n06_review/cleaned/evaluation_v2/) for analysis. The original candidate and older briefs retain the earlier numbers. Do not overwrite the full historical layer with the N06-only inspection file.
- The curator identifies Gemini 2.5 Flash as the initial OCR model for N01 and N02. The later N01 direct modernization is separate. N02 cleaning used the script identifier deepseek-flash. N05 has evidence of 3.7 Flash repairs. The original build defaults, reports and historical metadata are retained for audit.
- The label “same model” in the comparison files means the reported initial model. Model settings, image size and repair history differ. Use the nine-page symmetric sensitivity check.

Keep the collection in the project team. Redistribution terms for individual components are not specified by this repository. No API credentials are provided. Some historical production scripts make paid external calls when run. Review their inputs and settings first.
