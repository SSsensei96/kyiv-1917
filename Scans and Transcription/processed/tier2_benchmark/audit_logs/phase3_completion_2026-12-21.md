# Phase 3 Independent Blind Audit Completion Log (2026-12-21)

- **Status:** Complete (`35/35` boxes transcribed blind by independent second annotator; `163/163` word-diff hunks adjudicated; `0` open).
- **Adjudication UI Server:** Closed cleanly (`task-1194` on port `8770` terminated).
- **Frozen Snapshot:** `Scans and Transcription/processed/tier2_benchmark/phase3_blind_check/phase3_adjudications_final_20261221.json`
- **Snapshot SHA-256:** `35c0ebec426c13e2b36bd56b3eb179a324ec6d1410c28a04b2ba39a422b494c4`
- **Blind Lock SHA-256:** `5f96fc294c374be95494f90917c6814f64d440e9b7d60471a55e193e6746232b`
- **Verdict Breakdown (`163` hunks):** `55` `prefill_error`, `96` `blind_typo`, `12` `ambiguous_print`, `0` `custom`.
- **Headline Weighted Residual Pre-Fill Error (`scoring_v2.py`):**
  - Retain uncertain ref: **`1.742%` CER** (`95% CI: 0.335%–3.618%`; pooled `3.105%`), **`3.655%` WER** (`95% CI: 1.963%–5.680%`).
  - Take uncertain blind: **`1.775%` CER** (`0.410%–3.631%`), **`4.160%` WER** (`2.528%–6.136%`).
  - Sensitivity (excluding Sample `#28` boundary-shift outlier `N07-i001-p01-r006`, `+248 px` post-prefill box resize): **`0.473%` weighted CER** (`80/13,408` chars) and **`2.631%` weighted WER** across `34/35` boxes.
  - Blind annotator typing slips: **`0.878%` CER** (`0.611%–1.236%`), **`4.448%` WER** (`3.387%–5.578%`).
- **Verification:** `run_phase3_blind_check.py --score`, `output/check_adjudication.py`, and `test_scoring_v2.py -v` (`5/5` tests `OK`).
