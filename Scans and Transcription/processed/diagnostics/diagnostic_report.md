# Tier 1 Diagnostic Report — 1917 Kyiv Press Corpus

**Target Julian Date Window:** `1917-03-01` to `1917-11-01` (Gregorian: `1917-03-14` to `1917-11-14`)
**Total In-Range Issues:** **832** (excluded out-of-range: 331)
**Total Pages:** **3,519** | **Total Segmented Items:** **57,573** | **Total Words:** **9,731,349**
**Scans Matched Locally:** **427/832** (51.3%)
**Quality Tiers:** `pass` = **807**, `warn` = **25**, `needs_reclean` = **0**

## 1. Per-Title Corpus & Diagnostic Summary

| ID | Title | Lang | Issues | Pages | Items | Words | Scans | `pass` | `warn` | `needs_reclean` | `[ERROR]` | `[TRUNC]` | `[нрзб]` | Pre-reform |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| N01 | Кіевлянинъ | ru | 195 | 826 | 15,543 | 2,758,078 | 46 | 195 | 0 | 0 | 0 | 0 | 29 | 0 |
| N02 | Кіевская Мысль | ru | 158 | 794 | 19,121 | 3,144,188 | 129 | 155 | 3 | 0 | 0 | 0 | 7 | 0 |
| N03 | Нова Рада | uk | 172 | 690 | 12,219 | 1,839,147 | 135 | 168 | 4 | 0 | 0 | 0 | 1,084 | 0 |
| N04 | Народня Воля | uk | 65 | 249 | 2,233 | 447,127 | 18 | 60 | 5 | 0 | 0 | 0 | 204 | 0 |
| N05 | Робітнича газета | uk | 169 | 670 | 5,749 | 1,102,144 | 42 | 158 | 11 | 0 | 0 | 0 | 243 | 0 |
| N06 | Знамя труда | ru | 46 | 184 | 2,002 | 317,610 | 37 | 46 | 0 | 0 | 0 | 0 | 282 | 0 |
| N07 | Голос социал-демократа | ru | 27 | 106 | 706 | 123,055 | 20 | 25 | 2 | 0 | 0 | 0 | 45 | 0 |

## 2. Segmented Item Types (Bilingual Heuristics)

| Item Type | Count | Share |
| :--- | ---: | ---: |
| `article` | 37,331 | 64.8% |
| `telegram` | 12,775 | 22.2% |
| `advertisement` | 4,481 | 7.8% |
| `masthead` | 1,009 | 1.8% |
| `chronicle` | 792 | 1.4% |
| `obituary` | 647 | 1.1% |
| `service` | 538 | 0.9% |

## 3. Critical Issues Requiring Re-Cleaning (`needs_reclean`)

None.

## 4. Warnings & Calendar/Ordering Checks (`warn`)

Total `warn` issues: **25** (see `diagnostics/anomalies_to_fix.tsv` for full table).

- `dup_date_check`: **17** issues
- `date_order_inversion`: **7** issues
- `missing_issue_number`: **1** issues
- `low_word_count`: **1** issues
- `undated_filename`: **1** issues

### Date-Ordering Inversions, Duplicate Dates & Missing/Undated Numbers

- `kyiv1917-N02-19170310-i069` (`N02_1917-03-10_Issue069.md`): flags=`dup_date_check`, date_julian=`1917-03-10`, issue_number=`69`
- `kyiv1917-N02-19170310-i077` (`N02_1917-03-10_Issue077.md`): flags=`dup_date_check,date_order_inversion`, date_julian=`1917-03-10`, issue_number=`77`
- `kyiv1917-N02-19170613-i147` (`N02_1917-06-13_Issue147.md`): flags=`date_order_inversion`, date_julian=`1917-06-13`, issue_number=`147`
- `kyiv1917-N03-19170625-i073` (`N03_1917-06-25_Issue073.md`): flags=`date_order_inversion`, date_julian=`1917-06-25`, issue_number=`73`
- `kyiv1917-N03-19170814-i106` (`N03_1917-08-14_Issue106.md`): flags=`date_order_inversion`, date_julian=`1917-08-14`, issue_number=`106`
- `kyiv1917-N03-19170901-i126` (`N03_1917-09-01_Issue126.md`): flags=`dup_date_check`, date_julian=`1917-09-01`, issue_number=`126`
- `kyiv1917-N03-19170901-i127` (`N03_1917-09-01_Issue127.md`): flags=`dup_date_check`, date_julian=`1917-09-01`, issue_number=`127`
- `kyiv1917-N04-19171015-i135` (`N04_1917-10-15_Issue135.md`): flags=`dup_date_check`, date_julian=`1917-10-15`, issue_number=`135`
- `kyiv1917-N04-19171015-i138` (`N04_1917-10-15_Issue138.md`): flags=`dup_date_check,date_order_inversion`, date_julian=`1917-10-15`, issue_number=`138`
- `kyiv1917-N04-19171029-i000` (`N04_1917-10-29_Issue000.md`): flags=`missing_issue_number`, date_julian=`1917-10-29`, issue_number=`0`
- `kyiv1917-N04-19171101-i149` (`N04_1917-11-01_Issue149.md`): flags=`dup_date_check`, date_julian=`1917-11-01`, issue_number=`149`
- `kyiv1917-N04-19171101-i150` (`N04_1917-11-01_Issue150.md`): flags=`dup_date_check`, date_julian=`1917-11-01`, issue_number=`150`
- `kyiv1917-N05-19170424-i004` (`N05_1917-04-24_Issue004.md`): flags=`date_order_inversion`, date_julian=`1917-04-24`, issue_number=`4`
- `kyiv1917-N05-19170829-i119` (`N05_1917-08-29_Issue119.md`): flags=`dup_date_check`, date_julian=`1917-08-29`, issue_number=`119`
- `kyiv1917-N05-19170829-i120` (`N05_1917-08-29_Issue120.md`): flags=`dup_date_check`, date_julian=`1917-08-29`, issue_number=`120`
- `kyiv1917-N05-19170829-i121` (`N05_1917-08-29_Issue121.md`): flags=`dup_date_check`, date_julian=`1917-08-29`, issue_number=`121`
- `kyiv1917-N05-19171014-i159` (`N05_1917-10-14_Issue159.md`): flags=`date_order_inversion`, date_julian=`1917-10-14`, issue_number=`159`
- `kyiv1917-N05-19171015-i158` (`N05_1917-10-15_Issue158.md`): flags=`dup_date_check`, date_julian=`1917-10-15`, issue_number=`158`
- `kyiv1917-N05-19171015-i160` (`N05_1917-10-15_Issue160.md`): flags=`dup_date_check`, date_julian=`1917-10-15`, issue_number=`160`
- `kyiv1917-N05-19171026-i167` (`N05_1917-10-26_Issue167.md`): flags=`dup_date_check`, date_julian=`1917-10-26`, issue_number=`167`
- `kyiv1917-N05-19171026-i168` (`N05_1917-10-26_Issue168.md`): flags=`dup_date_check`, date_julian=`1917-10-26`, issue_number=`168`
- `kyiv1917-N05-1917XXXX-i005` (`N05_1917-XX-XX_Issue005.md`): flags=`undated_filename`, date_julian=`NONE`, issue_number=`5`
- `kyiv1917-N07-19170518-i025` (`N07_1917-05-18_Issue025.md`): flags=`dup_date_check`, date_julian=`1917-05-18`, issue_number=`25`
- `kyiv1917-N07-19170518-i026` (`N07_1917-05-18_Issue026.md`): flags=`dup_date_check`, date_julian=`1917-05-18`, issue_number=`26`

## 5. Edition, Hygiene & Tier 1 Repair Notes

- **Repairs Applied (`repaired_sources/` overlay):** **832/832** issues incorporated repaired source text (Stage A Gemini re-clean + Stage B slice stripping, glyph normalization, and block deduplication).
- **Morning/Evening Editions (`N02`):** Detected **41** evening issues (`edition=evening`) alongside morning/regular issues.
- **Local Paths Stripped:** Removed machine-specific filesystem paths from **637/832** source preambles.
- **Unparsed Filenames:** 0 (none).
- **Out-of-Range Issues Excluded (`< 1917-03-01` or `> 1917-11-01`):** {'N01': 91, 'N02': 113, 'N03': 44, 'N04': 39, 'N05': 44}
