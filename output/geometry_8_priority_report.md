# Inspection Report: 8 High-Priority Geometry Discrepancies

Non-destructive diagnostic comparing `page_xml_prefill_snapshot_2026-12-05/` (blue solid box) against frozen `page_xml/` (red dashed/solid box) for all 8 regions flagged `Review first` or `Check correspondence` in `output/geometry_priorities.tsv`. No frozen benchmark files were modified.

| # | Current Region | Prefill Region | Review Flag | Old W×H | New W×H | Max Shift | IoU | Area Ratio | Ref Words | Crop Visual |
|---:|---|---|---|---|---|---:|---:|---:|---:|---|
| 1 | `kyiv1917-N03-19170521-i044-p01-r011` | `kyiv1917-N03-19170521-i044-p01-r009` | Check correspondence | 88×29 | 93×29 | 1516 px | 0.0 | 1.0568 | 2 | `geometry_8_crops/G01_kyiv1917-N03-19170521-i044-p01-r011.jpg` |
| 2 | `kyiv1917-N07-19170314-i001-p01-r006` | `kyiv1917-N07-19170314-i001-p01-r006` | Review first | 316×457 | 316×705 | 248 px | 0.6482 | 1.5427 | 91 | `geometry_8_crops/G02_kyiv1917-N07-19170314-i001-p01-r006.jpg` |
| 3 | `kyiv1917-N06-19170511-i041-p02-r013` | `kyiv1917-N06-19170511-i041-p02-r013` | Review first | 540×802 | 395×802 | 145 px | 0.7315 | 0.7315 | 164 | `geometry_8_crops/G03_kyiv1917-N06-19170511-i041-p02-r013.jpg` |
| 4 | `kyiv1917-N02-19171028-i260-p04-r001` | `kyiv1917-N02-19171028-i260-p04-r001` | Review first | 519×42 | 455×42 | 64 px | 0.8767 | 0.8767 | 7 | `geometry_8_crops/G04_kyiv1917-N02-19171028-i260-p04-r001.jpg` |
| 5 | `kyiv1917-N02-19170906-i089-p01-r017` | `kyiv1917-N02-19170906-i089-p01-r017` | Review first | 493×72 | 553×72 | 60 px | 0.8915 | 1.1217 | 1 | `geometry_8_crops/G05_kyiv1917-N02-19170906-i089-p01-r017.jpg` |
| 6 | `kyiv1917-N02-19171005-i240-p03-r028` | `kyiv1917-N02-19171005-i240-p03-r028` | Review first | 313×920 | 255×887 | 58 px | 0.7855 | 0.7855 | 327 | `geometry_8_crops/G06_kyiv1917-N02-19171005-i240-p03-r028.jpg` |
| 7 | `kyiv1917-N02-19171005-i240-p03-r015` | `kyiv1917-N02-19171005-i240-p03-r015` | Review first | 187×520 | 245×530 | 58 px | 0.7489 | 1.3354 | 193 | `geometry_8_crops/G07_kyiv1917-N02-19171005-i240-p03-r015.jpg` |
| 8 | `kyiv1917-N02-19170906-i089-p02-r003` | `kyiv1917-N02-19170906-i089-p02-r003` | Review first | 619×68 | 619×103 | 35 px | 0.6602 | 1.5147 | 1 | `geometry_8_crops/G08_kyiv1917-N02-19170906-i089-p02-r003.jpg` |

## Detailed Case-by-Case Breakdown

### 1. `kyiv1917-N03-19170521-i044-p01-r011` (Page `kyiv1917-N03-19170521-i044-p01`, Check correspondence)
- **Geometry:** Old `122,537 88×29` (blue) → New `1633,531 93×29` (red) | `IoU=0.0`, `area_ratio=1.0568`, `max_edge_shift=1516 px`
- **Diagnosis:** Different region IDs with identical short text (likely symmetric masthead/price/date element on opposite side of page). Verify visually whether text actually belongs to new box.
- **Current frozen text (2 words, start):** `№ 44.`
- **Visual crop:** `output/geometry_8_crops/G01_kyiv1917-N03-19170521-i044-p01-r011.jpg`

### 2. `kyiv1917-N07-19170314-i001-p01-r006` (Page `kyiv1917-N07-19170314-i001-p01`, Review first)
- **Geometry:** Old `832,751 316×457` (blue) → New `832,751 316×705` (red) | `IoU=0.6482`, `area_ratio=1.5427`, `max_edge_shift=248 px`
- **Diagnosis:** Box **expanded** (`316×457` → `316×705`, area `1.54×`) while keeping identical pre-fill text — **HIGH RISK of omitted lines/words** (like Sample #28).
- **Current frozen text (91 words, start):** `питалъ цѣной крови русскихъ рабочихъ и крестьянъ установилъ свое міровое господство на развалинахъ Германскаго капитализма, они не дадутъ ввести себя въ обманъ словами объ освобожд`
- **Current frozen text (end):** `...алъ-демократіи. На весь міръ должны заявить рабочіе Россіи, что у нихъ нѣтъ враговъ по ту сторону границы, что они желаютъ немедленнаго прекращенія войны. Вѣрный знамени международ`
- **Visual crop:** `output/geometry_8_crops/G02_kyiv1917-N07-19170314-i001-p01-r006.jpg`

### 3. `kyiv1917-N06-19170511-i041-p02-r013` (Page `kyiv1917-N06-19170511-i041-p02`, Review first)
- **Geometry:** Old `138,1648 540×802` (blue) → New `283,1648 395×802` (red) | `IoU=0.7315`, `area_ratio=0.7315`, `max_edge_shift=145 px`
- **Diagnosis:** Box **shrunk** (`540×802` → `395×802`, area `0.73×`) while keeping identical pre-fill text — **RISK of extra/neighbor-column text** retained from larger pre-fill box.
- **Current frozen text (164 words, start):** `Не раскалывайте партію! Товарищи - рабочіе! Къ вамъ обращаюсь я, какъ рабочій, съ призывомъ объединяться въ рабочую партію, которая отражаетъ и защищаетъ наши интересы. Въ Кіевѣ ор`
- **Current frozen text (end):** `...и только на этомъ основаніи особую партію въ партіи? Если взгляды того или другого лидера должны встрѣтить сочувствіе широкихъ массъ, то это должно явиться слѣдствіемъ правильности`
- **Visual crop:** `output/geometry_8_crops/G03_kyiv1917-N06-19170511-i041-p02-r013.jpg`

### 4. `kyiv1917-N02-19171028-i260-p04-r001` (Page `kyiv1917-N02-19171028-i260-p04`, Review first)
- **Geometry:** Old `1321,44 519×42` (blue) → New `1385,44 455×42` (red) | `IoU=0.8767`, `area_ratio=0.8767`, `max_edge_shift=64 px`
- **Diagnosis:** Box **shrunk** (`519×42` → `455×42`, area `0.88×`) while keeping identical pre-fill text — **RISK of extra/neighbor-column text** retained from larger pre-fill box.
- **Current frozen text (7 words, start):** `Суббота, 28-го октября 1917 года. № 200`
- **Visual crop:** `output/geometry_8_crops/G04_kyiv1917-N02-19171028-i260-p04-r001.jpg`

### 5. `kyiv1917-N02-19170906-i089-p01-r017` (Page `kyiv1917-N02-19170906-i089-p01`, Review first)
- **Geometry:** Old `832,1455 493×72` (blue) → New `832,1455 553×72` (red) | `IoU=0.8915`, `area_ratio=1.1217`, `max_edge_shift=60 px`
- **Diagnosis:** Box **expanded** (`493×72` → `553×72`, area `1.12×`) while keeping identical pre-fill text — **HIGH RISK of omitted lines/words** (like Sample #28).
- **Current frozen text (1 words, start):** `Большевизмъ`
- **Visual crop:** `output/geometry_8_crops/G05_kyiv1917-N02-19170906-i089-p01-r017.jpg`

### 6. `kyiv1917-N02-19171005-i240-p03-r028` (Page `kyiv1917-N02-19171005-i240-p03`, Review first)
- **Geometry:** Old `1075,1483 313×920` (blue) → New `1075,1516 255×887` (red) | `IoU=0.7855`, `area_ratio=0.7855`, `max_edge_shift=58 px`
- **Diagnosis:** Box **shrunk** (`313×920` → `255×887`, area `0.79×`) while keeping identical pre-fill text — **RISK of extra/neighbor-column text** retained from larger pre-fill box.
- **Current frozen text (327 words, start):** `Петроградъ, 4 октября. Воззваніе комитета по оборонѣ. ПЕТРОГРАДЪ, 3 октября. Объединенный комитетъ демократическихъ организацій по оборонѣ, созданный по иниціативѣ центральнаго исп`
- **Current frozen text (end):** `...сятъ престижъ русской революціи и приблизятъ часъ всеобщаго демократическаго мира. Мы обязаны помочь самимъ себѣ. Объединенный комитетъ демократическихъ организацій по оборонѣ при-`
- **Visual crop:** `output/geometry_8_crops/G06_kyiv1917-N02-19171005-i240-p03-r028.jpg`

### 7. `kyiv1917-N02-19171005-i240-p03-r015` (Page `kyiv1917-N02-19171005-i240-p03`, Review first)
- **Geometry:** Old `1388,751 187×520` (blue) → New `1330,748 245×530` (red) | `IoU=0.7489`, `area_ratio=1.3354`, `max_edge_shift=58 px`
- **Diagnosis:** Box **expanded** (`187×520` → `245×530`, area `1.34×`) while keeping identical pre-fill text — **HIGH RISK of omitted lines/words** (like Sample #28).
- **Current frozen text (193 words, start):** `...мъ или не воюемъ? ПЕТРОГРАДЪ, 4 октября. [дня]яя статья „Извѣстій с. р. и с. [д.]“ „Воюемъ ли не воюемъ“ про[извела сен]сацію. „Воля Народа“ пишетъ: [— Горько,] но справедливая `
- **Current frozen text (end):** `...ю бюро[кратическ]ую скрытность... Карты на столъ! [Довольно] декламаціи, пора перестать моро[чить голо]вы. Не смѣйте отмалчиваться, вы, [фра]зеры, позеры, — вы, накипь ре[волюціи.]`
- **Visual crop:** `output/geometry_8_crops/G07_kyiv1917-N02-19171005-i240-p03-r015.jpg`

### 8. `kyiv1917-N02-19170906-i089-p02-r003` (Page `kyiv1917-N02-19170906-i089-p02`, Review first)
- **Geometry:** Old `938,251 619×68` (blue) → New `938,251 619×103` (red) | `IoU=0.6602`, `area_ratio=1.5147`, `max_edge_shift=35 px`
- **Diagnosis:** Box **expanded** (`619×68` → `619×103`, area `1.51×`) while keeping identical pre-fill text — **HIGH RISK of omitted lines/words** (like Sample #28).
- **Current frozen text (1 words, start):** `Правительство.`
- **Visual crop:** `output/geometry_8_crops/G08_kyiv1917-N02-19170906-i089-p02-r003.jpg`
