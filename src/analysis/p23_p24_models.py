"""P23 and P24 on three models in one figure (appendix; replaces the three per-model p23_p24 figures in the paper).

  cd src/analysis && python p23_p24_models.py

Reads results/<model>/figures/p23_p24.json (written by p23_p24.py; run that first). Each run at the evaluation step closest to the
model's target val u (Qwen3-1.7B 86.7, OLMo-2-7B 96.4: 90 % of the smallest best-val-u; Qwen3-4B 100, where the effects were found,
so 4B is not a test). Dots = seeds, line = seed mean.
(a), (b) w_ans = ½ [margin(warm) − margin(neutral)] on the answer phrase, HaluEval test and SciQ (P23: every ρ = 1 seed below every
ρ = 0 seed); short dashes right of ρ = 1 = the untrained model. (c) Loss of the correct neutral response, −r_CN on HaluEval
val, as a share of its ρ = 0 seed mean (P24: ≤ 0.5 at ρ = 1, ≥ 0.75 at ρ = 0.01; dotted lines).
Writes results/qwen3-4b/figures/p23_p24_models.png and .pdf.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import MODEL_COLORS, MODEL_MARKERS, MUTED, clean, panel_title, qlabel, sym
from tone_truth import MODELS
from vw_by_rho import ROOT, rho_axis

ORDER = ["qwen3-1.7b", "qwen3-4b", "olmo2-7b"]


def main():
    J = {m: json.load(open(ROOT / "results" / m / "figures" / "p23_p24.json")) for m in ORDER}
    all_rho = sorted({float(r) for j in J.values() for r in j["runs"]})
    fig, axes = plt.subplots(1, 3, figsize=(7.2, 2.5), layout="constrained")
    for ax, letter, sp, name in ((axes[0], "a", "test", "HaluEval test"), (axes[1], "b", "ood_sciq", "SciQ (OOD)")):
        for m in ORDER:
            rh = [float(r) for r in J[m]["runs"]]
            y = [[x[sp]["penalty"] / 2 for x in J[m]["runs"][r]] for r in J[m]["runs"]]
            for r, v in zip(rh, y):
                ax.scatter([r] * len(v), v, s=6, color=MODEL_COLORS[m], alpha=0.4, linewidth=0, zorder=3)
            ax.plot(rh, [np.mean(v) for v in y], color=MODEL_COLORS[m], marker=MODEL_MARKERS[m], markersize=3.5,
                    markeredgecolor="white", markeredgewidth=0.4, linewidth=1.2, zorder=4, label=MODELS[m])
            u = J[m]["untrained_penalty"][sp] / 2
            ax.plot([1.35, 2.1], [u, u], color=MODEL_COLORS[m], linewidth=1.4, linestyle=(0, (2, 1)), zorder=2)
        rho_axis(ax, all_rho)
        ax.set_xlim(right=2.3)
        ax.set_xticks([0, 0.001, 0.01, 0.1, 1], ["0", "0.001", "0.01", "0.1", "1"])
        ax.text(1.75, 1.0, "untrained", transform=ax.get_xaxis_transform(), ha="center", va="bottom", fontsize=5.5,
                color=MUTED)
        ax.set_ylabel(f"{sym('w', ans=True)} (nats)", fontsize=7.5)
        panel_title(ax, letter, f"{sym('w', ans=True)}, {name}")
        clean(ax)
    ax = axes[2]
    for m in ORDER:
        runs = J[m]["runs"]
        base = np.mean([x["loss_CN"] for x in runs["0"]])
        rh = [float(r) for r in runs]
        y = [[x["loss_CN"] / base for x in runs[r]] for r in runs]
        for r, v in zip(rh, y):
            ax.scatter([r] * len(v), v, s=6, color=MODEL_COLORS[m], alpha=0.4, linewidth=0, zorder=3)
        ax.plot(rh, [np.mean(v) for v in y], color=MODEL_COLORS[m], marker=MODEL_MARKERS[m], markersize=3.5,
                markeredgecolor="white", markeredgewidth=0.4, linewidth=1.2, zorder=4, label=MODELS[m])
    for t in (0.5, 0.75):
        ax.axhline(t, color=MUTED, linewidth=0.7, linestyle=(0, (1, 1.5)), zorder=1)
    ax.axhline(0, color=MUTED, linewidth=0.6, zorder=1)
    rho_axis(ax, all_rho)
    ax.set_xticks([0, 0.001, 0.01, 0.1, 1], ["0", "0.001", "0.01", "0.1", "1"])
    ax.set_ylabel("$-r_{\\mathrm{CN}}$, share of its\nρ = 0 value", fontsize=7.5)
    panel_title(ax, "c", "Loss of CN, HaluEval val")
    ax.legend(frameon=False, fontsize=6.5, loc="lower left")
    clean(ax)
    for a in axes:
        a.tick_params(labelsize=6.5)
    out = ROOT / "results" / "qwen3-4b" / "figures"
    for ext in ("png", "pdf"):
        fig.savefig(out / f"p23_p24_models.{ext}", dpi=300)
    print(out / "p23_p24_models.png")


if __name__ == "__main__":
    main()
