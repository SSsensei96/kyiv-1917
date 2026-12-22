# Tier-2 Diplomatic (Pre-Reform) Evaluation — Box-Level, Order-Independent

Ground truth: `49` verified pages, `763` editorial boxes, `117,820` words, `866,842` chars (after `prep_diplomatic`; ads/illustrations excluded).

Every system is scored per GT box. Oracle-box Tesseract is compared to its own box output; page-level systems are compared chunk by chunk (~250 chars) to best-matching local spans of their page text, so reading order and slice interleaving do not affect CER/WER. `Found` = share of GT boxes with box CER ≤ 50%. `Extra text` = share of system page characters not covered by any matched GT span (duplicates, ads/mastheads, hallucination).

## 1. Systems

| System | CER micro | CER macro (7 titles) | WER micro | WER macro | Boxes found | Extra text |
|---|---:|---:|---:|---:|---:|---:|
| Tesseract 5, oracle boxes (--psm 6, 2x) | 13.68% | 11.93% | 47.42% | 42.62% | 93.05% | — |
| Tesseract 5, full page (--psm 1, ad-masked) | 40.30% | 33.76% | 66.74% | 59.26% | 65.79% | 16.11% |
| Naive whole-page VLM (gemini-3.7-flash) | 9.98% | 7.21% | 18.15% | 14.54% | 98.82% | 2.07% |
| Pipeline Stage-1 pre-reform slices | 7.64% | 7.03% | 13.28% | 12.93% | 93.18% | 23.41% |

## 2. By title (CER micro)

| Title | Boxes | Tesseract 5, oracle boxes (--psm 6, 2x) | Tesseract 5, full page (--psm 1, ad-masked) | Naive whole-page VLM (gemini-3.7-flash) | Pipeline Stage-1 pre-reform slices |
|---|---:|---:|---:|---:|---:|
| N01 | 102 | 22.77% | 56.16% | 11.70% | 7.01% |
| N02 | 202 | 17.35% | 60.15% | 20.63% | 11.30% |
| N03 | 110 | 10.09% | 41.80% | 11.72% | 8.72% |
| N04 | 89 | 7.45% | 5.40% | 1.32% | 3.17% |
| N05 | 97 | 5.15% | 10.43% | 0.87% | 1.72% |
| N06 | 95 | 9.34% | 24.32% | 2.44% | 3.16% |
| N07 | 68 | 11.38% | 38.10% | 1.77% | 14.12% |

## 3. By genre (CER micro)

| Genre | Boxes | Tesseract 5, oracle boxes (--psm 6, 2x) | Tesseract 5, full page (--psm 1, ad-masked) | Naive whole-page VLM (gemini-3.7-flash) | Pipeline Stage-1 pre-reform slices |
|---|---:|---:|---:|---:|---:|
| `article` | 352 | 13.58% | 40.49% | 9.09% | 6.91% |
| `chronicle` | 60 | 14.26% | 35.84% | 13.02% | 5.86% |
| `masthead` | 58 | 80.97% | 71.37% | 8.74% | 18.35% |
| `obituary` | 6 | 55.32% | 91.77% | 32.62% | 6.17% |
| `service` | 41 | 12.67% | 27.50% | 7.09% | 14.45% |
| `telegram` | 246 | 10.98% | 40.68% | 11.12% | 9.12% |

## 4. Ground-truth provenance (pre-fill bias check, CER micro)

`prefill_unchanged` = GT text identical to the gemini-3.7-flash crop-OCR pre-fill; `human_edited` = all other boxes.

| GT provenance | Boxes | Chars | Tesseract 5, oracle boxes (--psm 6, 2x) | Tesseract 5, full page (--psm 1, ad-masked) | Naive whole-page VLM (gemini-3.7-flash) | Pipeline Stage-1 pre-reform slices |
|---|---:|---:|---:|---:|---:|---:|
| `prefill_unchanged` | 564 | 561,025 | 15.01% | 40.13% | 8.13% | 7.11% |
| `human_edited` | 199 | 305,817 | 11.23% | 40.61% | 13.38% | 8.61% |
