#!/usr/bin/env python3
"""Generate publication-ready Figures 1–3 (300 DPI PNG + vector SVG) from verified v2 TSVs."""

import csv
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np

ROOT = Path(r"./Desktop\Articles on AI data processing")
EVAL_DIR = ROOT / "Scans and Transcription" / "processed" / "tier2_benchmark" / "evaluation_v2"
FIG_DIR = ROOT / "output" / "manuscript" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "sans-serif",
    "font.sans-serif": ["DejaVu Sans", "Segoe UI", "Arial"],
    "axes.edgecolor": "#cbd5e1",
    "axes.linewidth": 0.9,
    "grid.color": "#e2e8f0",
    "grid.linestyle": "--",
    "grid.linewidth": 0.7,
    "figure.facecolor": "white",
    "axes.facecolor": "white",
})

CRIMSON = "#8b1e24"
BLUE = "#1d4ed8"
AMBER = "#d97706"
TEAL = "#0f766e"
SLATE = "#475569"
LIGHT_SLATE = "#94a3b8"


def read_tsv(path: Path):
    with path.open("r", encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def make_fig1():
    fig, ax = plt.subplots(figsize=(10.5, 4.3), dpi=300)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 42)
    ax.axis("off")

    # Background bands
    ax.add_patch(patches.FancyBboxPatch((0.5, 22.5), 99, 18.5, boxstyle="round,pad=0.4",
                                        facecolor="#f8fafc", edgecolor="#cbd5e1", linewidth=1.0))
    ax.text(2, 39.2, "AUTOMATED DUAL-ORTHOGRAPHY CORPUS PIPELINE (832 ISSUES · 3,519 PAGES · 9,731,349 WORDS)",
            fontsize=8.5, fontweight="bold", color=SLATE)

    ax.add_patch(patches.FancyBboxPatch((0.5, 1.0), 99, 18.5, boxstyle="round,pad=0.4",
                                        facecolor="#fef2f2", edgecolor="#fecaca", linewidth=1.0))
    ax.text(2, 17.7, "HUMAN-VERIFIED TIER-2 BENCHMARK & INDEPENDENT BLIND VALIDATION (49 PAGES · 818 REGIONS)",
            fontsize=8.5, fontweight="bold", color=CRIMSON)

    def box(x, y, w, h, title, lines, fc="white", ec="#334155", tc="#0f172a", lc="#475569"):
        ax.add_patch(patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.35",
                                            facecolor=fc, edgecolor=ec, linewidth=1.3))
        ax.text(x + w/2, y + h - 2.3, title, ha="center", va="top", fontsize=8.8, fontweight="bold", color=tc)
        for i, line in enumerate(lines):
            ax.text(x + w/2, y + h - 5.1 - i*2.4, line, ha="center", va="top", fontsize=7.5, color=lc)

    # Top row
    box(2, 24.5, 17, 12.2, "Archival Scans",
        ["NBUV & GPIB (1917)", "7 Kyiv Titles (ru / uk)", "416 issues w/ local scans"],
        fc="#1e293b", ec="#1e293b", tc="white", lc="#cbd5e1")
    box(23.5, 24.5, 21, 12.2, "Stage 1: Sliced VLM OCR",
        ["Overlapping horizontal crops", "24,079 diplomatic slices", "processed/prereform/"],
        fc="white", ec="#334155")
    box(49, 24.5, 22, 12.2, "Stages 2–4: Stitch & Clean",
        ["Seam dedup & segmentation", "ru modern / uk 1917 norm.", "1,646 dup blocks removed"],
        fc="white", ec="#334155")
    box(75.5, 24.5, 22.5, 12.2, "Tier-1 XML + Diplomatic",
        ["832 XMLs · 57,573 items", "807 pass / 25 warn · 0 err", "99.1% slice↔item linked"],
        fc=TEAL, ec=TEAL, tc="white", lc="#ccfbf1")

    # Bottom row
    box(23.5, 3.0, 21, 12.2, "Tier-2 Diplomatic GT",
        ["763 editorial + 55 ad boxes", "PAGE XML & COCO (818 IDs)", "117,742 tok · 866,614 chars"],
        fc="white", ec=CRIMSON, tc=CRIMSON)
    box(49, 3.0, 22, 12.2, "6-System Evaluation (v2)",
        ["Stage-1 vs 3.7 / 2.5 / Matched", "vs Tesseract (Box & Page)", "Local, Sequential, BoW, Extra"],
        fc="white", ec=CRIMSON, tc=CRIMSON)
    box(75.5, 3.0, 22.5, 12.2, "Phase 3 Blind Audit",
        ["35 boxes · 163/163 hunks", "Independent 2nd annotator", "1.74% CER (0.47% on 34/35)"],
        fc=CRIMSON, ec=CRIMSON, tc="white", lc="#fee2e2")

    # Arrows top
    kw = dict(arrowstyle="-|>,head_width=0.35,head_length=0.5", lw=1.4, color=SLATE)
    for x1, x2 in [(19.4, 23.1), (44.9, 48.6), (71.4, 75.1)]:
        ax.annotate("", xy=(x2, 30.6), xytext=(x1, 30.6), arrowprops=kw)

    # Branch from Scans to Tier-2
    kw_r = dict(arrowstyle="-|>,head_width=0.35,head_length=0.5", lw=1.4, color=CRIMSON)
    ax.plot([10.5, 10.5], [24.2, 9.1], color=CRIMSON, lw=1.4)
    ax.annotate("", xy=(23.1, 9.1), xytext=(10.5, 9.1), arrowprops=kw_r)

    # Arrows bottom
    for x1, x2 in [(44.9, 48.6), (71.4, 75.1)]:
        ax.annotate("", xy=(x2, 9.1), xytext=(x1, 9.1), arrowprops=kw_r)

    # Dashed ID linkage
    ax.plot([34, 34, 86.75, 86.75], [15.5, 20.9, 20.9, 24.1], color=TEAL, lw=1.2, linestyle="--")
    ax.annotate("", xy=(86.75, 24.3), xytext=(86.75, 23.0),
                arrowprops=dict(arrowstyle="-|>,head_width=0.3,head_length=0.45", lw=1.2, color=TEAL))
    ax.text(60.4, 21.25, "Deterministic Permanent IDs (698/763 editorial → 444 Tier-1 items; 471 incl. ads)",
            ha="center", va="bottom", fontsize=7.6, fontweight="bold", color=TEAL,
            bbox=dict(facecolor="white", edgecolor="none", pad=1.2))

    fig.tight_layout(pad=0.3)
    fig.savefig(FIG_DIR / "fig1_pipeline_architecture.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig1_pipeline_architecture.svg", bbox_inches="tight")
    plt.close(fig)


def make_fig2():
    rows = read_tsv(EVAL_DIR / "by_title_metrics.tsv")
    # Inspect column names dynamically
    titles = ["N01", "N02", "N03", "N04", "N05", "N06", "N07"]
    labels = [
        "N01\nKievlyanin\n(6-col, 28.3%)",
        "N02\nKiev. Mysl\n(6-col, 32.3%)",
        "N03\nNova Rada\n(5-col, 18.9%)",
        "N04\nNar. Volya\n(4-col, 4.6%)",
        "N05\nRobit. Haz.\n(4-col, 11.3%)",
        "N06\nZnamya Tr.\n(4-col, 3.3%)",
        "N07\nGolos S.-D.\n(3-col, 1.3%)",
    ]

    # Map by title_id
    by_t = {r["title_id"]: r for r in rows}
    # Determine exact column names
    sample_keys = list(rows[0].keys())
    print("by_title_metrics keys:", sample_keys)

    def get_pct(t, col):
        return float(by_t[t][col]) * 100.0

    # Find keys safely
    c_s1 = [k for k in sample_keys if "stage1" in k and "cer" in k][0]
    c_37 = [k for k in sample_keys if "vlm37" in k or "wp37" in k or ("37" in k and "cer" in k)][0]
    c_mt = [k for k in sample_keys if "matched" in k and "cer" in k][0]
    c_tp = [k for k in sample_keys if "tess_page" in k and "cer" in k][0]

    s1 = [get_pct(t, c_s1) for t in titles]
    v37 = [get_pct(t, c_37) for t in titles]
    vmt = [get_pct(t, c_mt) for t in titles]
    tp = [get_pct(t, c_tp) for t in titles]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.4), dpi=300,
                                   gridspec_kw={"width_ratios": [2.25, 1.0]})

    x = np.arange(len(titles))
    w = 0.20
    ax1.axvspan(-0.5, 2.5, color="#fef2f2", alpha=0.55, zorder=0)
    ax1.axvline(2.5, color=CRIMSON, linestyle="--", linewidth=1.0, alpha=0.7)
    ax1.text(1.0, 64.0, "Broadsheets (79.6% of corpus words)", ha="center", fontsize=8.3,
             fontweight="bold", color=CRIMSON)
    ax1.text(3.75, 64.0, "Compact Sheets (20.4%)", ha="center", fontsize=8.3,
             fontweight="bold", color=SLATE)

    ax1.bar(x - 1.5*w, s1, w, label="Stage-1 Slices", color=CRIMSON, zorder=3)
    ax1.bar(x - 0.5*w, v37, w, label="Whole-Page 3.7-flash", color=BLUE, zorder=3)
    ax1.bar(x + 0.5*w, vmt, w, label="Title-Matched VLM", color=AMBER, zorder=3)
    ax1.bar(x + 1.5*w, tp, w, label="Tesseract 5 Full-Page", color=LIGHT_SLATE, zorder=3)

    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=7.6)
    ax1.set_ylabel("Local 250-Char Diplomatic CER (%)", fontsize=8.8, fontweight="bold")
    ax1.set_ylim(0, 69)
    ax1.grid(axis="y", zorder=0)
    ax1.set_title("A. Per-Title Diplomatic CER by Format Regime", fontsize=9.8, fontweight="bold", loc="left", pad=8)
    ax1.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=7.5, loc="upper right", bbox_to_anchor=(1.0, 0.96))
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel B: Sample #28 Boundary-Shift Coordinate Diagram
    ax2.set_xlim(0, 10)
    ax2.set_ylim(0, 10)
    ax2.axis("off")
    ax2.set_title("B. Sample #28 Boundary Shift", fontsize=9.8, fontweight="bold", loc="left", pad=8)

    # Draw outer final box (316 x 705 px)
    ax2.add_patch(patches.Rectangle((1.2, 1.0), 4.6, 7.6, facecolor="#fee2e2",
                                    edgecolor=CRIMSON, linewidth=1.8, linestyle="--"))
    # Draw original pre-fill box (316 x 457 px -> 457/705 = 64.8% of height = 4.92)
    ax2.add_patch(patches.Rectangle((1.2, 3.68), 4.6, 4.92, facecolor="#eff6ff",
                                    edgecolor=BLUE, linewidth=1.8))

    ax2.text(3.5, 6.6, "Original Pre-Fill Box\n316 × 457 px\n(91 ref tokens)",
             ha="center", va="center", fontsize=8.0, fontweight="bold", color=BLUE)
    ax2.text(3.5, 4.15, "Ref ends mid-word:\n«...международ»", ha="center", va="center",
             fontsize=7.3, style="italic", color="#1e3a8a")

    ax2.text(3.5, 2.35, "Expanded Area\n(+248 px lower edge)\nNot re-OCR'd\n357 / 437 char edits\n(81.7% of audit)",
             ha="center", va="center", fontsize=7.4, fontweight="bold", color=CRIMSON)

    # Dimension arrows
    ax2.annotate("", xy=(6.4, 8.6), xytext=(6.4, 3.68),
                 arrowprops=dict(arrowstyle="<->", color=BLUE, lw=1.2))
    ax2.text(6.65, 6.14, "457 px\n(pre-fill)", va="center", fontsize=7.4, color=BLUE)

    ax2.annotate("", xy=(6.4, 3.68), xytext=(6.4, 1.0),
                 arrowprops=dict(arrowstyle="<->", color=CRIMSON, lw=1.2))
    ax2.text(6.65, 2.34, "+248 px\n(705 px\nfinal)", va="center", fontsize=7.4, fontweight="bold", color=CRIMSON)

    ax2.text(0.5, 0.2, "N07-i001-p01-r006 · Omitting #28:\n0.473% CER across 34/35 boxes",
             fontsize=7.3, color=SLATE)

    fig.tight_layout(pad=1.0)
    fig.savefig(FIG_DIR / "fig2_broadsheet_and_sample28.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig2_broadsheet_and_sample28.svg", bbox_inches="tight")
    plt.close(fig)


def make_fig3():
    chunk_rows = read_tsv(EVAL_DIR / "chunk_size_sensitivity.tsv")
    seq_rows = read_tsv(EVAL_DIR / "strict_page_order_metrics.tsv")
    sum_rows = read_tsv(EVAL_DIR / "summary_systems.tsv")
    print("chunk_size_sensitivity keys:", list(chunk_rows[0].keys()))
    print("strict_page_order_metrics keys:", list(seq_rows[0].keys()))
    print("summary_systems keys:", list(sum_rows[0].keys()))

    # Build chunk curves
    sizes = ["125", "250", "500", "1000", "full_box"]
    size_labels = ["125 ch", "250 ch", "500 ch", "1,000 ch", "Full Box"]

    def find_row(rows, substr):
        for r in rows:
            for v in r.values():
                if substr.lower() in str(v).lower():
                    return r
        raise KeyError(substr)

    # Extract chunk series
    # Check format of chunk_size_sensitivity.tsv (wide or long)
    keys = list(chunk_rows[0].keys())
    if "chunk_size" in keys or "piece_size" in keys:
        sz_col = "chunk_size" if "chunk_size" in keys else "piece_size"
        sys_col = [k for k in keys if "system" in k][0]
        cer_col = [k for k in keys if "micro" in k and "cer" in k][0]
        data = {}
        for r in chunk_rows:
            data.setdefault(r[sys_col], {})[str(r[sz_col])] = float(r[cer_col]) * 100.0
        def series(substr):
            for k, d in data.items():
                if substr.lower() in k.lower():
                    return [d[s] for s in sizes]
            raise KeyError(substr)
    else:
        # Wide format: columns like cer_125, cer_250, ...
        def series(substr):
            r = find_row(chunk_rows, substr)
            vals = []
            for s in sizes:
                col = [k for k in keys if s in k and "cer" in k][0]
                vals.append(float(r[col]) * 100.0)
            return vals

    c_s1 = series("stage1")
    c_37 = series("3.7")
    c_mt = series("matched")
    c_25 = series("2.5")
    c_tb = series("oracle")

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3), dpi=300,
                                   gridspec_kw={"width_ratios": [1.25, 1.0]})

    xi = np.arange(len(sizes))
    ax1.plot(xi, c_s1, "-o", color=CRIMSON, lw=2.3, ms=5.5, label="Pipeline Stage-1 Slices")
    ax1.plot(xi, c_37, "-s", color=BLUE, lw=2.1, ms=5, label="Whole-Page gemini-3.7-flash")
    ax1.plot(xi, c_mt, "--^", color=AMBER, lw=1.9, ms=5, label="Whole-Page Title-Matched")
    ax1.plot(xi, c_25, ":d", color="#b45309", lw=1.6, ms=4.5, label="Whole-Page gemini-2.5-flash")
    ax1.plot(xi, c_tb, "-.", color=SLATE, lw=1.5, label="Tesseract 5 Oracle-Box")

    for i, val in enumerate(c_s1):
        dy = -1.7 if i < 3 else 1.1
        ax1.text(i, val + dy, f"{val:.1f}%", ha="center", fontsize=7.4, fontweight="bold", color=CRIMSON)
    ax1.text(4, c_37[-1] - 1.7, f"{c_37[-1]:.1f}%", ha="center", fontsize=7.4, fontweight="bold", color=BLUE)

    ax1.set_xticks(xi)
    ax1.set_xticklabels(size_labels, fontsize=8.3, fontweight="bold")
    ax1.set_ylabel("Micro Diplomatic CER (%)", fontsize=8.8, fontweight="bold")
    ax1.set_ylim(0, 26)
    ax1.grid(True, zorder=0)
    ax1.set_title("A. Piece-Size Sensitivity Sweep (763 Editorial Boxes)", fontsize=9.8, fontweight="bold", loc="left", pad=8)
    ax1.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=7.4, loc="upper left")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Panel B: Local 250ch CER vs Strict Sequential Page CER vs Uncovered Output
    sys_names = ["Stage-1\nSlices", "Whole-Page\n3.7-flash", "Title-\nMatched", "Whole-Page\n2.5-flash", "Tesseract\nFull-Page"]
    local_vals = [7.62, 9.96, 17.56, 19.21, 40.28]
    seq_vals = [60.50, 13.00, 24.99, 26.49, 48.02]
    extra_vals = [23.40, 2.07, 2.71, 2.50, 16.13]

    y = np.arange(len(sys_names))
    h = 0.25
    ax2.barh(y - h, local_vals, h, label="Local 250ch CER", color=CRIMSON, zorder=3)
    ax2.barh(y, seq_vals, h, label="Strict Page CER", color=SLATE, alpha=0.8, zorder=3)
    ax2.barh(y + h, extra_vals, h, label="Uncovered Output", color=TEAL, alpha=0.85, zorder=3)

    for i in range(len(sys_names)):
        ax2.text(local_vals[i] + 0.9, y[i] - h, f"{local_vals[i]:.1f}%", va="center", fontsize=7.0, fontweight="bold", color=CRIMSON)
        ax2.text(seq_vals[i] + 0.9, y[i], f"{seq_vals[i]:.1f}%", va="center", fontsize=7.0, color=SLATE)
        ax2.text(extra_vals[i] + 0.9, y[i] + h, f"{extra_vals[i]:.1f}%", va="center", fontsize=7.0, color=TEAL)

    ax2.set_yticks(y)
    ax2.set_yticklabels(sys_names, fontsize=8.0)
    ax2.invert_yaxis()
    ax2.set_xlabel("Rate (%)", fontsize=8.8, fontweight="bold")
    ax2.set_xlim(0, 72)
    ax2.grid(axis="x", zorder=0)
    ax2.set_title("B. Local Retrieval vs. Sequence & Coverage", fontsize=9.8, fontweight="bold", loc="left", pad=8)
    ax2.legend(frameon=True, facecolor="white", edgecolor="#e2e8f0", fontsize=7.4, loc="center right")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    fig.tight_layout(pad=1.0)
    fig.savefig(FIG_DIR / "fig3_chunk_sensitivity_and_order.png", dpi=300, bbox_inches="tight")
    fig.savefig(FIG_DIR / "fig3_chunk_sensitivity_and_order.svg", bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    make_fig1()
    make_fig2()
    make_fig3()
    print("Generated all 3 publication figures in:", FIG_DIR)
