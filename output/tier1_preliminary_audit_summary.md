# Automated Preliminary Tier-1 Audit Summary (Track B)

> **Triage Only — Not Human Validation.** These automated signals prioritize passages for human inspection in `run_tier1_audit_ui.py` and remain strictly separate from human validation judgments.

- **Sample Evaluated:** `140` bidirectional passages (`70` `region_to_item` + `70` `item_to_scan`; `20` per newspaper) from `output/Tier1_audit_sample.tsv`.
- **Pairs With Both Diplomatic & Tier-1 Text:** `112 / 140` (`28` unlinked or ad-only regions without diplomatic text).
- **Automated Containment (on linked pairs):** Mean BoW recall of diplomatic tokens inside Tier-1 = **`89.2%`** (median **`95.1%`**); **`108/112`** (`96.4%`) reach `≥90%` BoW recall or partial similarity.

## Triage Priority Distribution
- **HIGH:** `33`
- **MEDIUM:** `17`
- **LOW:** `90`

## Automated Flag Counts (Non-Exclusive)

| Flag | Count | Meaning |
|---|---:|---|
| `t1_longer_than_region` | 39 | Tier-1 item >1.35× single region (often multi-region article continuation) |
| `genre_mismatch` | 38 | Tier-1 regex genre differs from human-verified Tier-2 genre |
| `missing_link` | 23 | No existing region↔item link (high priority for omission/addition check) |
| `no_dip_region_text` | 21 | Tier-1 item has no linked diplomatic text (unlinked or ad region) |
| `missing_numbers` | 16 | One or more numeric tokens in diplomatic text absent from Tier-1 |
| `no_tier1_text` | 7 | Diplomatic region has no linked Tier-1 text |
| `possible_omission` | 6 | Tier-1 word count <72% of diplomatic reference |
| `possible_omission_or_bad_link` | 4 | Both BoW recall <80% and partial similarity <85% |
| `added_numbers` | 3 | One or more numeric tokens in Tier-1 absent from single diplomatic region |
| `multi_genre_regions` | 2 | Single Tier-1 item linked to regions with conflicting human genres |
| `uk_period_modernized` | 1 | 1917 Ukrainian period stem replaced by modern standard stem in Tier-1 |

## Output Files
- Full per-passage triage table: `output/tier1_preliminary_audit.tsv`
- Interactive human audit tool: `output/run_tier1_audit_ui.py`