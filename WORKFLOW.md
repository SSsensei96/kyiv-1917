# Reproducing the Kyiv 1917 analysis

## Work without an API account

Use Python 3.12. Start in the project root. To verify the experimental comparison, run the following on the committed score files.

```sh
python -B output/same_model_review/same_model.py
```

The program first checks the paired intervals against the uniform whole-page 3.7 comparison. It then recombines 2.5 whole-page results for six titles and 3.7 for N06. The label “same model” refers to the initial model, subject to the N05 repair caveat and the curator-supplied history of N01 and N02. The exploratory comparison was designed after the scores were available.

After restoring the working corpus and source texts, use the following commands in a scratch checkout to regenerate the N06 evaluation and the supporting checks. These commands rewrite local analysis tables. The word-processing script rewrites the DOCX, so save any editorial changes separately.

```sh
python -m pip install Pillow==13.0.0 rapidfuzz==3.14.7 python-docx==1.2.0
python -B output/n06_review/rescore.py
python -B output/n06_review/trace_matches.py
python -B output/n06_review/compare.py
python -B output/n06_review/verify.py
python -B output/same_model_review/check_n05.py
python -B output/same_model_review/same_model.py
python -B output/manuscript/build_data_methods.py
```

The historical XML contains diagnostic blocks. The cleaned N06 XML and Markdown under output/n06_review/cleaned are a separate derivative. The baseline scorer reads the original inputs and the corrected scorer substitutes only that derivative. The frozen markup still calls text sections slices. Do not treat each section as an original image crop.

The N05 check tests for a closing separator on the last nonblank line of each raw page. It does not prove that every page without one was repaired or that all other pages escaped repair. The [audit table](output/same_model_review/page_endings.tsv) supersedes the provisional page count in the reviewer’s original README.

To verify the historical edition, extract its ZIP and run `python -B Kyiv_1917/verify.py`. This checks the original package, including its original scores. Keep it separate from working corrections.

## Production stages

| Directory under pipeline_scripts | Role and evidence |
|---|---|
| 01_acquisition | Original archive download routines. The supplied scans cover part of the corpus. Local scan paths may need adjustment. |
| 02_slicing_and_transcription | Title-specific image preparation, OCR and repairs. The N01 direct modernization script is a later experiment. The original N02 OCR script was lost. |
| 03_cleaning_and_modernization | Reassembly and language-specific changes, including KM_clean.py for N02. |
| 04_corpus_curation_and_alignment | Issue selection, repair overlay, item segmentation, duplicate removal, historical text sections and candidate links. Keep old metadata defaults separate from the provenance corrections. |
| 05_tier2_benchmark_and_annotator | Sampling, PAGE XML, reference editing, review and scoring. The rescore uses the archived copies in the benchmark scripts directory. |
| 06_downstream_extraction | Examples of analyses and derived subsets. |

The folder `output/phase6` contains review notes, the Helium classification workflow and the saved predictions. Its production README describes the original portable input kit. This workspace also includes the subsequent results. The retry schedule is documented in the Word appendix. `output/release_tools` records the historical assembly process. Some scripts assume local directory layouts, external software, billable services or particular Windows paths. Review them before running. Frozen inputs and caches permit offline rescoring, not exact regeneration of every API call.

## Working conventions

The current report is the [Data and Methods draft](output/manuscript/Kyiv_1917_Data_and_Methods.docx). The two root-level Tier 2 review files, prior briefs and original paper reflect earlier decisions. The four traineddata files in the benchmark directory preserve the local Tesseract language resources. Cached scoring does not require an installed Tesseract executable.

For a restoration test on 22 December 2026, a fresh checkout restored the twelve ZIPs, verified the 3,569 historical checksums and reproduced the same-model analysis, N05 page markers, cleaned score comparison and Helium metrics. The historical checksum manifest covers the files inside the original edition. The root checksum manifest covers the separate ZIP downloads.

Preserve the 140 initial decisions and the blind-return lock. Record new adjudications separately. Keep the diagnostic contrasts, frozen artifacts, original archive and proposed corrections distinguishable. User-specific paths in working copies have been shortened where detected. GitHub access to this private workspace does not grant a public distribution licence.
