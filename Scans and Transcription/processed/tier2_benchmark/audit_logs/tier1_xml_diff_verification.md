# Tier-1 XML Diff Verification & 2026-12-07 Reconstruction

Verified: `2026-12-08 06:46:14Z`

- **Dec 05 Backup Verification (`xml_backup_before_unverified_strip_20261205_133837/`):** All **`42/42`** benchmark issue XMLs in `processed/xml/` are byte-identical in XML structure and normalized text to their `2026-12-05` backup once the 4 synced Tier-2 attributes (`regions`, `bbox`, `continuation`, `article_group_id`) and `<diplomatic_text>` elements are stripped. All **`790`** remaining XMLs carry `0` Tier-2 synced fields.
- **2026-12-07 Reconstruction Diff:** Reconstructed the pre-cleanup `2026-12-07` XMLs for all `42` benchmark issues into `backups/pre_diplomatic_rerun_2026-12-08/xml_42_reconstructed_2026-12-07/`. Only **`12`** issue XMLs differed on `<item>` sync fields (`37` `<item>` elements total, corresponding strictly to the `30` editorial `item_id` link updates).
- **Pre-Deduplication Backup Created:** `backups/pre_region_id_dedup_2026-12-08/` (`42` XMLs, `49` `page_xml` files, `regions.tsv`, `coco_layout.json`, `.eval_tesseract_cache.json`).

## Changed `<item>` Elements Between Reconstructed 2026-12-07 State & Current State

- `N01/kyiv1917-N01-19170303-i062.xml` (3 items): `kyiv1917-N01-19170303-i062-p01-a007, kyiv1917-N01-19170303-i062-p01-a018, kyiv1917-N01-19170303-i062-p01-a026`
- `N01/kyiv1917-N01-19170418-i096.xml` (3 items): `kyiv1917-N01-19170418-i096-p02-a005, kyiv1917-N01-19170418-i096-p02-a007, kyiv1917-N01-19170418-i096-p02-a009`
- `N01/kyiv1917-N01-19170617-i145.xml` (1 items): `kyiv1917-N01-19170617-i145-p01-a003`
- `N02/kyiv1917-N02-19170423-i103.xml` (4 items): `kyiv1917-N02-19170423-i103-p01-a009, kyiv1917-N02-19170423-i103-p01-a010, kyiv1917-N02-19170423-i103-p01-a012, kyiv1917-N02-19170423-i103-p01-a013`
- `N02/kyiv1917-N02-19170906-i089.xml` (4 items): `kyiv1917-N02-19170906-i089-p02-a006, kyiv1917-N02-19170906-i089-p02-a011, kyiv1917-N02-19170906-i089-p02-a017, kyiv1917-N02-19170906-i089-p02-a026`
- `N02/kyiv1917-N02-19170906-i217.xml` (4 items): `kyiv1917-N02-19170906-i217-p03-a001, kyiv1917-N02-19170906-i217-p03-a009, kyiv1917-N02-19170906-i217-p03-a015, kyiv1917-N02-19170906-i217-p03-a028`
- `N02/kyiv1917-N02-19171005-i240.xml` (6 items): `kyiv1917-N02-19171005-i240-p03-a005, kyiv1917-N02-19171005-i240-p03-a016, kyiv1917-N02-19171005-i240-p03-a017, kyiv1917-N02-19171005-i240-p03-a020, kyiv1917-N02-19171005-i240-p03-a021, kyiv1917-N02-19171005-i240-p03-a024`
- `N02/kyiv1917-N02-19171028-i260.xml` (4 items): `kyiv1917-N02-19171028-i260-p04-a004, kyiv1917-N02-19171028-i260-p04-a010, kyiv1917-N02-19171028-i260-p04-a021, kyiv1917-N02-19171028-i260-p04-a025`
- `N03/kyiv1917-N03-19170713-i087.xml` (4 items): `kyiv1917-N03-19170713-i087-p02-a008, kyiv1917-N03-19170713-i087-p02-a017, kyiv1917-N03-19170713-i087-p03-a002, kyiv1917-N03-19170713-i087-p03-a013`
- `N06/kyiv1917-N06-19170507-i038.xml` (2 items): `kyiv1917-N06-19170507-i038-p03-a006, kyiv1917-N06-19170507-i038-p03-a007`
- `N07/kyiv1917-N07-19170314-i001.xml` (1 items): `kyiv1917-N07-19170314-i001-p01-a007`
- `N07/kyiv1917-N07-19170709-i067.xml` (1 items): `kyiv1917-N07-19170709-i067-p02-a005`
