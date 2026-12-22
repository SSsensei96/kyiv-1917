> **Historical snapshot, superseded 21 December 2026 (Phase 3 Complete).** The independent blind audit (`35/35` boxes, `163/163` hunks) is complete and frozen (`phase3_adjudications_final_20261221.json`, `SHA-256: 35c0ebec...`; weighted residual pre-fill error `1.742%` CER / `3.655%` WER; `0.473%` CER on `34/35` boxes). See [Phase 3 completion log](audit_logs/phase3_completion_2026-12-21.md), [scoring v2](evaluation_v2/tier2d_evaluation_report.md), [Co-Author Briefing v2](../../../output/pdf/Kyiv_1917_coauthor_brief_v2.pdf), and [JOHD Manuscript Draft](../../../output/manuscript/Kyiv_1917_JOHD_Discussion_Draft.md).

# Tier-2 benchmark: status and next steps (2026-12-08)

## Where things stand
- Evaluation is complete. The canonical report is `evaluation/tier2d_evaluation_report.md`, and the audit trail is in `audit_logs/`.
- The Phase 3 blind spot-check (35 boxes, 5 per title, SEED=1917) was exported as `phase3_blind_check/handoff/phase3_handoff_20261208.zip`. It has gone to a second annotator. No blind data has been imported yet.
- The shareable summary is `../../../Tier2_Benchmark_Status_and_Methods.docx`, in the project root.

## When the annotator's TSV comes back
Use the project venv: `./PyCharmMiscProject\Newspapers_Kyiv\.venv\Scripts\python.exe`. The system Python lacks rapidfuzz. Run from `pipeline_scripts/05_tier2_benchmark_and_annotator/`:
1. `python export_phase3_package.py --import <returned.tsv> --annotator <label>`
   - Checks that all 35 IDs are present and filled in, writes `blind_raw_transcriptions.tsv` and logs `blind_imported` with its SHA-256.
   - Add `--force` only to replace an earlier import.
2. `python run_phase3_blind_check.py --open` locks the file and adjudicates each difference: prefill_error / blind_typo / ambiguous_print / custom.
3. `python run_phase3_blind_check.py --score` produces the bootstrap CI (10,000 resamples). The report states which annotator did the work.

## Open items
- Report wording: the log records temperature 0.25, but the report says "0.25–0.4". Make them match.
- Mention VLM run-to-run variance of about ±1–2 CER points.
- Stage-1 extra text is 23.41%, from duplicate or overlapping text. Either deduplicate it or document it.
- Phase 4: reconcile README.md, build the Zenodo/GitHub release package, draft the JOHD paper.
- Update the docx after scoring. It currently says the annotator "is transcribing".
