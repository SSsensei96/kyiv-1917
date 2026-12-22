# Phase 5 Action Log — Methodological Refinements, Geometry Review & Tier-1 Audit (2026-12-21)

## 1. Context & Trigger
Following external methodological review ([`Methodological_review_and_next_steps.md`](Methodological_review_and_next_steps.md)) and paired issue-cluster bootstrap verification ([`review_checks.py`](review_checks.py)), this phase executes all agreed high-priority pre-submission improvements **non-destructively** (frozen `page_xml/`, raw scans, and Phase 3 snapshots remain untouched).

## 2. Agreed Factual, Statistical & Wording Corrections
1. **Region-to-Item Linkage Distinction (`444` vs. `471`):**
   - `698 / 763` (`91.5%`) editorial regions link to **`444`** distinct Tier-1 `<item>` elements; `10 / 55` advertisement regions link to **`27`** additional distinct items (`708 / 818` total linked regions → **`471`** total distinct Tier-1 items).
   - Update [`Kyiv_1917_JOHD_Discussion_Draft.md`](manuscript/Kyiv_1917_JOHD_Discussion_Draft.md), [`Kyiv_1917_coauthor_brief_v2.pdf`](pdf/Kyiv_1917_coauthor_brief_v2.pdf), [`README.md`](../README.md), and [`fig1_pipeline_architecture.png`](manuscript/figures/fig1_pipeline_architecture.png).
2. **Paired Issue-Cluster Bootstrap Confidence Intervals (`10,000` replicates across `42` issues, stratified by newspaper, keeping consecutive benchmark pages paired):**
   - Stage-1 vs. Whole-Page `gemini-3.7-flash`: **`−2.34 pp`** (`95% CI: −5.70 to +0.93 pp`) — crosses zero overall; overall pooled difference is not statistically decisive even though slicing consistently leads on dense broadsheets (`N01–N03`).
   - Stage-1 vs. Title-Matched Whole-Page VLM: **`−9.94 pp`** (`95% CI: −14.77 to −4.80 pp`) — clear advantage.
   - Stage-1 vs. Full-Page Tesseract 5: **`−32.66 pp`** (`95% CI: −40.10 to −25.33 pp`) — clear advantage.
3. **Clarify `15.09%` Metric Type in `README.md`:**
   - Explicitly label `15.09%` (47-page subset excluding the 2 `N02` loop pages) as **local 250-char CER**, distinct from `24.99%` sequential CER.
4. **Tighten Academic Framing:**
   - Replace `"98.26% Blind-Verified Ref"` KPI headline on Page 1 of Co-Author Brief v2 with `"1.74% Residual CER"` scoped explicitly to the `238`-box eligible frame (`11.0%` of editorial reference chars).
   - Soften broadsheet density language from causal (*"determines"*) to observational (*"consistent with a relationship between page density and effective visual resolution, though differences in source material and model configurations prevent causal attribution"*).
   - Clarify `37/49` overall page wins for `3.7-flash` vs. `28` compact benchmark pages (`N04–N07`).
   - Use *"stratified, manually verified evaluation benchmark"* rather than *"held-out"*.

## 3. Execution Tracks (Recommendations A + B + D)
- **Track 1 (Doc & Figure Fixes):** Update manuscript draft, Co-Author Brief v2 PDF, README, and Figure 1.
- **Track 2 (D — Geometry Discrepancy Inspection):** Inspect all `8` high-priority geometry shifts in [`geometry_priorities.tsv`](geometry_priorities.tsv), render before/after scan crop comparisons, compare prefill vs. final text, and write [`geometry_8_priority_report.md`](geometry_8_priority_report.md).
- **Track 3 (B — Automated Preliminary Tier-1 Audit):** Run non-destructive orthography-aware alignment, omission/addition detection, numerical/entity diffing, reading-order, and link checks over the `140` bidirectional passages in [`Tier1_audit_sample.tsv`](Tier1_audit_sample.tsv), saving machine triage to [`tier1_preliminary_audit.tsv`](tier1_preliminary_audit.tsv) and [`tier1_preliminary_audit_summary.md`](tier1_preliminary_audit_summary.md) (strictly separated from human judgments).
- **Track 4 (A — Tier-1 Browser Validation UI):** Build local Python/HTML5 browser validator ([`run_tier1_audit_ui.py`](run_tier1_audit_ui.py)) displaying the archival scan with highlighted region, human-verified diplomatic text, normalized Tier-1 text with word-level diffs, automated triage flags, structured error checkboxes (omission, addition, incorrect normalization, numerical error, entity corruption, reading-order error, segmentation error, link status), auto-save JSON, and live summary statistics.

## 4. Progress Tracker
- [x] Action log initialized (`2026-12-21`).
- [x] **Track 1 (Doc & Figure Fixes):** Updated `Kyiv_1917_JOHD_Discussion_Draft.md`, rebuilt `Kyiv_1917_coauthor_brief_v2.pdf`, updated `README.md`, and regenerated `fig1_pipeline_architecture.png` (`444` vs `471` linked items, `15.09%` local 250ch CER label, paired issue-cluster bootstrap CIs, observational density wording, scoped `1.74%` KPI card).
- [x] **Track 2 (D — 8 Priority Geometry Shifts):** Inspected all 8 flagged regions (`output/geometry_8_priority_report.md` + 8 annotated blue-vs-red crops in `output/geometry_8_crops/`). Confirmed 4 are 1–7-word headers/datelines (`G01`, `G04`, `G05`, `G08`), 1 is Sample `#28` (`G02`), 2 are width trims (`G03`, `G06`), and 1 (`G07`: `N02-i240-p03-r015`) is a left-edge expansion (`187 → 245 px`) over previously clipped lines — prime candidate for `GT v1.1`.
- [x] **Track 3 (B — Automated Preliminary Tier-1 Audit):** Completed non-destructive triage across all `140` bidirectional passages (`output/tier1_preliminary_audit.tsv`, `output/tier1_preliminary_audit_summary.md`): `112` linked pairs with both texts achieve **median `95.1%` BoW recall** (mean `89.2%`, `108/112` = `96.4%` at `≥90%` recall or partial similarity); `33` `HIGH`, `17` `MEDIUM`, `90` `LOW` triage priority (`23` missing links, `16` missing numbers, `6` possible omissions, `4` possible omission/bad link, `1` `uk_period_modernized`).
- [x] **Track 4 (A — Tier-1 Browser Validation UI & Complete 140/140 Human Audit):** Built `output/run_tier1_audit_ui.py` (with full-item sibling-box comparison toggle) and **completed 140/140 human validations** (`output/tier1_human_audit_decisions_final_20261221.json`, `SHA-256: B907DDEF1E2955AD14F8BB915C9A32693A317441264DA75D9698223202C563E3`; full breakdown in `output/tier1_human_audit_report.md`): **`115/140` (`82.1%`) clean**, **`0.0%`** normalization/entity/numerical corruption, **`0.7%`** additions (`1/140`), **`2.9%`** omissions (`4/140`), **`13.6%`** reading-order (`19/140`), **`14.3%`** segmentation (`20/140`), **`0.0%`** incorrect links (`93` exact + `24` partial out of `117` linked).

## 5. Handover to Phase 6 · 21 December 2026

The initial Tier-1 decisions remain frozen. The 115 unflagged checks comprise 63/70 region-to-item and 52/70 item-to-scan checks. A subsequent [scan inspection](phase6/Review.md) found discrepancies in the unlinked group. Use the initial statistics as recorded observations pending separate adjudication. See [Phase 6 log](phase6_action_log_2026-12-21.md).
