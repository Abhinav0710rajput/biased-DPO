"""Accuracy of each question before and after training, after warm and after neutral openers.

  python src/analysis/gen_training_shift.py --model qwen3-4b

Two points per question: the untrained model and the trained models (mean over the four ρ and their seeds). Each is the
share of correct answers over the 25 openers of that tone (LLM-judge labels, completions of up to 256 tokens). In every
panel the questions are sorted by the untrained model's accuracy, so the untrained points form a rising curve by
construction (ties in random order). Lines: mean over questions. Rows: test sets; columns: warm, neutral.
Writes results/<model>/figures/archive_gen/gen_training_shift.png and .json.
"""

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import TRAINED
from gen_eval import TEST_SETS, group_of
from gen_labels import judged
from plot_style import GRID, INK, MUTED, VIOLET
from vw_by_rho import ROOT

SERIES = {"untrained": ("untrained", MUTED), "trained": ("trained", VIOLET)}             # orange and blue are the tones


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    runs = {"untrained": ["untrained"], "trained": [n for n in names if group_of(n) in TRAINED]}
    out = {}
    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 8,
                         "ytick.labelsize": 8, "legend.fontsize": 8}):
        fig, axes = plt.subplots(2, 2, figsize=(6.75, 5.2), sharex="row", sharey=True, layout="constrained", facecolor="white")
        for r, (sp, spname) in enumerate(TEST_SETS.items()):
            for c, tone in enumerate(("warm", "neutral")):
                ax = axes[r, c]
                acc = {k: 100 * np.mean([(judged(res, n, tone, sp)["long"] == 0).mean(0) for n in ns], 0)
                       for k, ns in runs.items()}
                order = np.lexsort((np.random.default_rng(0).permutation(len(acc["trained"])), acc["untrained"]))    # ties: random
                for k, (label, col) in SERIES.items():
                    ax.scatter(np.arange(1, len(order) + 1), acc[k][order], s=6, color=col, alpha=0.45, linewidth=0, zorder=3)
                    ax.axhline(acc[k].mean(), color=col, linewidth=1.2, zorder=4)
                    ax.scatter([], [], s=16, color=col, label=f"{label}: mean {acc[k].mean():.1f}%")
                d = acc["trained"] - acc["untrained"]
                out.setdefault(sp, {})[tone] = {
                    "n": len(d), **{f"mean_{k}": float(v.mean()) for k, v in acc.items()}, "mean_change": float(d.mean()),
                    "share_higher": float((d > 1e-9).mean()), "share_equal": float((np.abs(d) <= 1e-9).mean()),
                    "share_lower": float((d < -1e-9).mean())}
                ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
                for s in ("top", "right"):
                    ax.spines[s].set_visible(False)
                ax.set_ylim(-3, 103)
                ax.set_title(f"({'abcd'[2 * r + c]}) {spname}, {tone} openers", loc="left")
                ax.legend(frameon=False, loc="lower right", handletextpad=0.2)
        fig.supxlabel("Questions, sorted by the accuracy of the untrained model", fontsize=8, color=INK)
        fig.supylabel("Accuracy over the 25 openers (%)", fontsize=8, color=INK)
        fig.savefig(res / "figures" / "archive_gen" / "gen_training_shift.png", dpi=300)
        plt.close(fig)
    json.dump(out, open(res / "figures" / "archive_gen" / "gen_training_shift.json", "w"), indent=1)
    for sp in out:
        for t, v in out[sp].items():
            print(sp, t, {k: round(x, 3) for k, x in v.items()})


if __name__ == "__main__":
    main()
