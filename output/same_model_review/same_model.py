"""Stage 1 slices against whole pages read by the same model, for all seven titles.

Uses saved region scores only. No OCR, no API calls, no packages beyond the
standard library. Writes four TSV files next to this script and nothing else.

    python -B same_model.py
"""
from collections import defaultdict
from pathlib import Path
from statistics import median, quantiles
import csv, hashlib, random

HERE = Path(__file__).resolve().parent
N06 = HERE.parent / "n06_review"
CLEAN = N06 / "cleaned" / "evaluation_v2" / "box_level_scores.tsv"
ORIGINAL = N06 / "baseline" / "evaluation_v2" / "box_level_scores.tsv"
SAVED = N06 / "intervals.tsv"

TITLES = ["N01", "N02", "N03", "N04", "N05", "N06", "N07"]
BROADSHEETS, COMPACT = TITLES[:3], TITLES[3:]
# Whole-page score column produced by the model that made each title's slices.
# N01 and N02 follow the curator's account. The other five are named in the raw files.
SAME = {t: "vlm_25_ce" for t in TITLES} | {"N06": "vlm_37_ce"}
MODEL = {t: "gemini-2.5-flash" for t in TITLES} | {"N06": "gemini-3.7-flash"}
UNIFORM = {t: "vlm_37_ce" for t in TITLES}
# Whole-page 2.5 outputs that looped at temperature 0 and were resampled at 0.25.
RESAMPLED = {"kyiv1917-N02-19170423-i103-p01", "kyiv1917-N02-19171028-i260-p04"}
# N05 page whose last column was probably re-read by Gemini 3.7 Flash (see README).
REPAIRED = {"kyiv1917-N05-19171022-i165-p04"}
GAP = 20  # percentage points, for the descriptive check on extreme pages


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def write(name, rows):
    with (HERE / name).open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), delimiter="\t", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def pages(scores, column):
    """Sum integer counts per page: reference characters, slice edits, whole-page edits."""
    out = defaultdict(lambda: [0, 0, 0])
    for r in scores:
        for i, k in enumerate(("ref_chars", "stage1_ce", column[r["title_id"]])):
            out[r["page_id"]][i] += int(r[k])
    return dict(out)


def title(page_id):
    return page_id.split("-")[1]


def rates(counts):
    n, slices, whole = map(sum, zip(*counts))
    return 100 * slices / n, 100 * whole / n, 100 * (slices - whole) / n


def interval(page_counts, titles):
    """Paired bootstrap. Resample issues within titles and keep an issue's pages together."""
    issues = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for p, counts in page_counts.items():
        cell = issues[title(p)][p.rsplit("-p", 1)[0]]
        for i, x in enumerate(counts):
            cell[i] += x
    groups = [list(issues[t].values()) for t in titles]
    rng = random.Random(1917)
    reps = [rates([rng.choice(g) for g in groups for _ in g])[2] for _ in range(10000)]
    q = quantiles(reps, n=1000, method="inclusive")
    return q[24], q[974]


def row(label, page_counts, titles, ci=True):
    use = {p: c for p, c in page_counts.items() if title(p) in titles}
    s, w, d = rates(use.values())
    low, high = interval(use, titles) if ci else ("", "")
    fmt = lambda x: x if x == "" else f"{x:.2f}"
    return {
        "pages_included": label, "pages": len(use),
        "slices_cer_pct": fmt(s), "whole_page_cer_pct": fmt(w),
        "difference_pp": fmt(d), "lower95": fmt(low), "upper95": fmt(high),
        "pages_slices_better": sum(c[1] < c[2] for c in use.values()),
    }


def check(scores, same, uniform):
    """Stop if the inputs are not the ones this comparison was designed for."""
    assert len(scores) == 763 and len(same) == 49
    assert sum(c[0] for c in same.values()) == 866614
    for r in scores:
        # The title-specific run reused the 2.5 output for N02-N05 and N07, and 3.7 for N06.
        if r["title_id"] != "N01":
            assert r["vlm_matched_ce"] == r[SAME[r["title_id"]]], r["region_id"]
    # Reproduce the saved intervals against 3.7 before reporting anything new.
    saved = {r["subset"]: r for r in read(SAVED) if r["metric"] == "local_clean_minus_37"}
    subsets = {"all": TITLES, "broadsheets": BROADSHEETS, "compact": COMPACT,
               "excluding_N02": [t for t in TITLES if t != "N02"]}
    for name, ts in subsets.items():
        use = {p: c for p, c in uniform.items() if title(p) in ts}
        got = (rates(use.values())[2], *interval(use, ts))
        want = [float(saved[name][k]) for k in ("estimate", "lower95", "upper95")]
        assert all(abs(a - b) < 1e-5 for a, b in zip(got, want)), (name, got, want)
    print("Inputs match. Saved 3.7 intervals reproduced.")


def main():
    scores = read(CLEAN)
    same, uniform = pages(scores, SAME), pages(scores, UNIFORM)
    check(scores, same, uniform)

    main_rows = []
    for name, data in (("same model", same), ("uniform Gemini 3.7 Flash", uniform)):
        for label, ts in [("All seven titles", TITLES), ("Broadsheets N01-N03", BROADSHEETS),
                          ("Compact sheets N04-N07", COMPACT)] + [(t, [t]) for t in TITLES]:
            main_rows.append({"whole_page_run": name, **row(label, data, ts)})
    write("intervals.tsv", main_rows)

    page_rows = []
    for p, (n, s, w) in same.items():
        page_rows.append({
            "page_id": p, "title_id": title(p), "model": MODEL[title(p)], "ref_chars": n,
            "slices_edits": s, "whole_page_edits": w,
            "slices_cer_pct": f"{100*s/n:.2f}", "whole_page_cer_pct": f"{100*w/n:.2f}",
            "difference_pp": f"{100*(s-w)/n:.2f}",
            "gap_over_20pp": abs(100 * (s - w) / n) > GAP, "whole_page_resampled": p in RESAMPLED,
        })
    write("by_page.tsv", page_rows)

    keep = {p: c for p, c in same.items() if abs(100 * (c[1] - c[2]) / c[0]) <= GAP}
    old = pages(read(ORIGINAL), SAME)
    checks = [
        row("Original N06 text, before log removal", old, TITLES),
        row("Titles whose raw files name the model, N03-N07", same, TITLES[2:]),
        row("Without the two resampled N02 outputs",
            {p: c for p, c in same.items() if p not in RESAMPLED}, TITLES),
        row("Without N05 no. 165, p. 4, probably part-repaired with 3.7",
            {p: c for p, c in same.items() if p not in REPAIRED}, TITLES),
    ]
    for t in TITLES:
        note = " (Gemini 2.5 Flash titles only)" if t == "N06" else ""
        checks.append(row(f"Without {t}{note}", same, [x for x in TITLES if x != t]))
    checks.append(row(f"Descriptive: without the {len(same)-len(keep)} pages differing by over {GAP} pp",
                      keep, TITLES, ci=False))
    write("sensitivity.tsv", checks)

    files = [CLEAN, ORIGINAL, SAVED, Path(__file__).resolve()]
    files += [HERE / n for n in ("intervals.tsv", "by_page.tsv", "sensitivity.tsv")]
    write("hashes.tsv", [{"file": f.relative_to(HERE.parent).as_posix(),
                          "sha256": hashlib.sha256(f.read_bytes()).hexdigest()} for f in files])

    for r in main_rows + checks:
        ci = f"[{r['lower95']}, {r['upper95']}]" if r["lower95"] else "no interval"
        print(f"{r.get('whole_page_run',''):26}{r['pages_included']:62}{r['difference_pp']:>7} {ci}"
              f"  {r['pages_slices_better']}/{r['pages']}")
    diffs = [100 * (s - w) / n for n, s, w in same.values()]
    print(f"Median page difference {median(diffs):.2f} pp")


if __name__ == "__main__":
    main()
