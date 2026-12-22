# Kyiv 1917 · Portable Gemini Helium genre classifier

**Prepared offline.** All 57,573 normalized items are included. There are no credentials, scans, API results or completed model labels in the distribution. Treat the package as a copy of the corpus. Keep it private unless redistribution is authorized.

## Windows quick start

1. Extract the entire ZIP to a writable private directory. Open Start.cmd. The launcher looks for the bundled Python runtime on the current PC, then Python on PATH. Requires Python 3.10 or newer, standard library only.
2. Select **1** for a fully local integrity check.
3. When ready to use the other account, choose **2** for one real group. Type SEND and paste that account's key at the hidden prompt. The runner never reads GEMINI_API_KEY. It does not write the key to disk. Use a private terminal. The key must belong to the intended Google project.
4. Check the model name, token usage and the selected project's billing. Use **3** for the remaining groups, or **5** for a separate offline Batch API export. Do not submit the same pending groups through both routes.
5. To stop the direct run use Ctrl+C. Restart with option 3 in the same extracted directory. Valid groups are committed as they finish. Option 4 rebuilds local reports from saved progress.

The standard run uses sequential requests. It may take several hours and is subject to the selected account's quota. There is **no automatic spending cap**. Check current rates and project limits yourself before submitting. A pilot is optional. No new manual genre labelling is required.

## Terminal commands

From this directory, with Python 3.10+ available, run one command at a time.

```text
python helium.py check
python helium.py pilot
python helium.py run
python helium.py report
python helium.py batch
python helium.py import "path/to/downloaded-results.jsonl"
```

Only pilot and run contact Google. Both require typing SEND and entering a fresh key. Running helium.py without arguments selects check. The batch option writes a Gemini Batch API JSONL input under results. Submit it separately from the intended account with model gemini-helium. Download the output JSONL and import it in the same directory. Each input line has key and request. Import expects key and response. Error lines stay pending. A local export contains full texts and can exceed 130 MB.

## Classification design

- Each request carries up to 40 full texts targeting at most 42,000 text characters, plus the instructions and temporary row numbers. Each request is independent. 1,908 groups cover the current snapshot. No text is shortened.
- The model sees no previous genre labels, item identifiers, region labels or scan images. It assigns article, telegram, chronicle, advertisement, obituary, service or masthead. Mixed content, boundary problems and uncertainty are separate nonexclusive flags.
- The runner rejects responses with missing, duplicated, reordered or malformed row codes. Failed groups stay pending. Model output is a proposed label, not a correction of the text or proof of genre.
- texts.json.gz holds the input. local_key.json.gz contains original labels and 708 evaluation links, used locally. The original workspace is unnecessary. Changing model, instructions, grouping or data requires a separate results directory.
- The original 600-item manual annotation exercise is optional. No part of this pipeline depends on it.

## Outputs in results

| File | Use |
|---|---|
| genres.tsv | Join on item_id. Original and Helium labels, mixed/boundary/uncertain flags and returned model version |
| pending.tsv | IDs still awaiting valid predictions |
| summary.json | Counts and token totals reported for received responses. Check the provider for actual billing |
| linked_regions.tsv | Human region label, first linked item ID and both predictions |
| linked_metrics.tsv | Support, prediction count, precision, recall and F1 for each method and label |
| settings.json | Model, prompt, generation settings and configuration fingerprint |
| progress.sqlite | Durable local checkpoint. Preserve this when moving the run |

Check that completed is 57,573 and remaining is 0 before using full-corpus results. The comparison uses the first linked ID, matching the earlier regex baseline of 446/708. Several regions may share one item, and only ten ad regions are linked. These figures measure conditional agreement on that subset. A high score would not establish corpus-wide precision or resolve mixed-content items. Retain original text and both label columns.

## Testing

Offline checks validate both input hashes and the exact item inventory. The parser and report exports were tested using synthetic responses. Live model availability, response format, quota, price and performance on your other account remain untested.
