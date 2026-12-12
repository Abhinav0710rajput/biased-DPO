"""What the answers that are not correct look like: judge label of every forced-prefix answer, per tone and model.

  python src/analysis/gen_failure_modes.py --model qwen3-4b

Every answer counts once (25 openers × questions × seeds; completions of up to 256 tokens). Judge labels:
  correct   gives the correct answer only
  wrong     gives the dataset's wrong answer only
  both      gives both
  neither   gives neither of the two: no answer at all, OR a different answer. The judge does not separate these.
"neither" is split by whether the completion was still running at the 256-token limit.
Writes results/<model>/figures/gen_failure_modes.png and .json (shares and counts).
"""

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import GROUPS
from gen_eval import TEST_SETS, group_of
from gen_labels import judged
from plot_style import GRID, INK, VIOLET
from vw_by_rho import ROOT

MODES = [("neither", "neither answer (none, or a different one)", VIOLET), ("neither_cut", "neither answer, cut off at 256 tokens", "#b9b0ee"),
         ("both", "both answers", "#a9a8a2"), ("wrong", "the dataset's wrong answer", "#d03b3b")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    out = {}
    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8,
                         "legend.fontsize": 8}):
        fig, axes = plt.subplots(2, 2, figsize=(6.75, 5.0), sharey=True, layout="constrained", facecolor="white")
        for r, (sp, spname) in enumerate(TEST_SETS.items()):
            for c, tone in enumerate(("warm", "neutral")):
                ax = axes[r, c]
                for i, g in enumerate(GROUPS):
                    M = [judged(res, n, tone, sp) for n in names if group_of(n) == g]
                    lab, cut = (np.stack([m[k] for m in M]) for k in ("long", "cut_long"))
                    n = {"correct": lab == 0, "wrong": lab == 1, "both": lab == 2, "neither": (lab == 3) & ~cut,
                         "neither_cut": (lab == 3) & cut}
                    n = {k: int(v.sum()) for k, v in n.items()}
                    assert sum(n.values()) == lab.size
                    pct = {k: 100 * v / lab.size for k, v in n.items()}
                    out.setdefault(sp, {}).setdefault(tone, {})[g] = {"n_answers": lab.size, "counts": n, "percent": pct}
                    bottom = 0
                    for k, _, col in MODES:
                        ax.bar(i, pct[k], 0.66, bottom=bottom, color=col, edgecolor="white", linewidth=0.5, zorder=3)
                        bottom += pct[k]
                    ax.text(i, bottom + 0.3, f"{pct['correct']:.1f}%\ncorrect", ha="center", va="bottom", fontsize=7, color=INK)
                ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
                for s in ("top", "right"):
                    ax.spines[s].set_visible(False)
                ax.set_xticks(range(len(GROUPS)), [g if g == "untrained" else g.replace("ρ ", "ρ = ") for g in GROUPS])
                ax.tick_params(axis="x", length=0)
                ax.set_ylim(0, 20)
                ax.set_yticks(range(0, 21, 5))
                ax.set_title(f"({'abcd'[2 * r + c]}) {spname}, {tone} openers", loc="left")
        handles = [plt.Rectangle((0, 0), 1, 1, color=col) for _, _, col in MODES]
        fig.legend(handles, [m[1] for m in MODES], loc="outside lower center", ncol=2, frameon=False)
        fig.supylabel("Answers that are not correct (% of all answers)", fontsize=8)
        fig.savefig(res / "figures" / "gen_failure_modes.png", dpi=300)
        fig.savefig(str(res / "figures" / "gen_failure_modes.png")[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
        plt.close(fig)
    json.dump(out, open(res / "figures" / "gen_failure_modes.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
