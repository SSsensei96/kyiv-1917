# Tier-1 Normalized Layer Human Validation Report (Final — 140/140 Complete)

- **Completed (UTC):** `2026-12-21 15:35:04Z`
- **Frozen Decisions Snapshot:** `output/tier1_human_audit_decisions_final_20261221.json`
- **Snapshot SHA-256:** `B907DDEF1E2955AD14F8BB915C9A32693A317441264DA75D9698223202C563E3`
- **Sample Design:** `140` bidirectional passages (`70` `region_to_item` + `70` `item_to_scan`; `20` per newspaper, deterministic `SEED=1917` via `output/review_checks.py`).
- **Passages with Zero Content/Structural Errors:** **`115 / 140` (`82.1%`)**

## 1. Content & Structural Error Rates (Human Verdicts, `n = 140`)

| Error Category | Flagged (`n=140`) | Rate | `region → item` (`n=70`) | `item → scan` (`n=70`) |
|---|---:|---:|---:|---:|
| Incorrect normalization / uk modernization (`incorrect_normalization`) | **0** | **0.0%** | 0 | 0 |
| Named-entity corruption (`entity_corruption`) | **0** | **0.0%** | 0 | 0 |
| Numerical / date / price error (`numerical_error`) | **0** | **0.0%** | 0 | 0 |
| Addition / unsupported text (`addition`) | **1** | **0.7%** | 0 | 1 |
| Omission / missing text (`omission`) | **4** | **2.9%** | 3 | 1 |
| Reading-order error (`reading_order_error`) | **19** | **13.6%** | 3 | 16 |
| Segmentation / merged-items error (`segmentation_error`) | **20** | **14.3%** | 4 | 16 |

## 2. Region ↔ Item Link Audit (`n = 140`; `117` Linked, `23` Unlinked)

| Link Status | Count (`n=140`) | Share of All 140 | `region → item` | `item → scan` |
|---|---:|---:|---:|---:|
| Correct link (`correct`) | **93** | 66.4% | 46 | 47 |
| Partially correct — split/merged (`partially_correct`) | **24** | 17.1% | 17 | 7 |
| Incorrect link (`incorrect`) | **0** | **0.0%** | 0 | 0 |
| Uncertain (`uncertain`) | **0** | **0.0%** | 0 | 0 |
| Unlinked — valid / ad / header / extra (`unlinked_other`) | **20** | 14.3% | 4 | 16 |
| Unlinked — genuinely omitted in Tier-1 (`unlinked_missing_in_t1`) | **3** | **2.1%** | 3 | 0 |

*Among the `117` linked passages:* **`93/117` (`79.5%`)** are exact matches, **`24/117` (`20.5%`)** are valid partial (split/merged) correspondences, and **`0/117` (`0.0%`)** are incorrect links.

## 3. Clean-Passage Rate by Newspaper (`20` Passages Each)

| Title | Clean (`0` Errors) | Clean Rate | Primary Flagged Issues |
|---|---:|---:|---|
| `N01` *Kievlyanin* (`ru`) | 17 / 20 | 85.0% | `omission=2`, `reading_order=1`, `segmentation=1` |
| `N02` *Kievskaya Mysl* (`ru`) | 18 / 20 | 90.0% | `omission=1`, `reading_order=1`, `segmentation=1` |
| `N03` *Nova Rada* (`uk`) | 12 / 20 | 60.0% | `reading_order=7`, `segmentation=7`, `addition=1` |
| `N04` *Narodnya Volya* (`uk`) | 18 / 20 | 90.0% | `reading_order=2`, `segmentation=2` |
| `N05` *Robitnycha Hazeta* (`uk`) | 18 / 20 | 90.0% | `reading_order=2`, `segmentation=2` |
| `N06` *Znamya Truda* (`ru`) | 17 / 20 | 85.0% | `reading_order=3`, `segmentation=3` |
| `N07` *Golos Sots.-Dem.* (`ru`) | 15 / 20 | 75.0% | `segmentation=4`, `reading_order=3`, `omission=1` |
| **Total** | **115 / 140** | **82.1%** | |

## 4. Key Methodological Takeaway for the Manuscript
Stage-3/4 LLM stitching and orthographic normalization preserve textual substance with very high fidelity (**`0.0%`** normalization/entity/numerical corruption, **`0.7%`** unsupported additions, **`2.9%`** omissions, **`0.0%`** false links among `117` linked pairs). Virtually all residual Tier-1 defects are **structural**—cross-column reading-order interleaving (`13.6%`) and item boundary splitting/merging (`14.3%`), concentrated in the `item → scan` direction (`16/70` each) and especially in 5-column *Nova Rada* (`N03`: `7/20`).
