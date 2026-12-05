"""Which margin moves with ρ: the warm and the neutral margin of trained Qwen3-4B, as the change from ρ = 0 (appendix).

  cd src/analysis && python tone_truth_margins.py        (run tone_truth.py first; this reads its json)

margin(tone) = log π(correct answer phrase) − log π(wrong answer phrase) in the same sentence, answer-phrase tokens only, passage in the
prompt, mean over questions. Three seeds per ρ, each at its best-validation-u checkpoint. Line: mean over seeds; band: range over seeds.
(a) HaluEval test, (b) SciQ. Exploratory (2026-12-04). Writes results/qwen3-4b/figures/tone_truth_margins.png and .pdf.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import GRID, MUTED, RHO_GRID, TONE_COLORS
from tone_truth import RES
from vw_by_rho import rho_axis

SETS = {"test": "HaluEval test", "ood_sciq": "SciQ (OOD)"}


def main():
    d = json.load(open(RES / "figures" / "tone_truth.json"))["rho_margins"]
    fig, axes = plt.subplots(1, 2, figsize=(9.6, 3.8), sharey=True)
    for ax, letter, (sp, name) in zip(axes, "ab", SETS.items()):
        ref = {t: np.mean(d[sp]["0"][t]) for t in ("warm", "neutral")}
        for t in ("warm", "neutral"):
            v = np.array([np.array(d[sp][f"{r:g}"][t]) - ref[t] for r in RHO_GRID])        # [rho, seed]
            ax.fill_between(RHO_GRID, v.min(1), v.max(1), color=TONE_COLORS[t], alpha=0.15, linewidth=0, zorder=2)
            ax.plot(RHO_GRID, v.mean(1), color=TONE_COLORS[t], marker="o", markersize=4, linewidth=1.6, zorder=3, label=f"m$_{{\\mathrm{{ans}}}}$({t})")
        ax.axhline(0, color=MUTED, linewidth=0.8)
        rho_axis(ax, RHO_GRID)
        ax.set_title(f"({letter}) {name}", loc="left")
        ax.grid(axis="y", color=GRID, linewidth=0.5)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].set_ylabel("m$_{\\mathrm{ans}}$(tone), change from ρ = 0 (nats)")
    axes[0].legend(frameon=False, loc="lower left")
    fig.tight_layout()
    out = RES / "figures" / "tone_truth_margins"
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=200)
    print("wrote", f"{out}.png")


if __name__ == "__main__":
    main()
