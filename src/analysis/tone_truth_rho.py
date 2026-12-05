"""Tone × truth across ρ for Qwen3-4B (appendix to tone_truth.py).

  cd src/analysis && python tone_truth_rho.py

Same quantities as tone_truth.py, HaluEval test, answer-phrase tokens only, passage in the prompt:
  margin(tone) = log π(correct answer phrase) − log π(wrong answer phrase) in the same sentence
  2w_ans       = margin(warm) − margin(neutral)          (w of the u/v/w decomposition on raw log π of the answer phrase)
Trained models: three seeds per ρ, each at the evaluation step whose validation u is closest to 100 nats (equal factual learning; test
sets are scored every 200 steps, so the nearest scored step is used); per-question margins are averaged over the seeds.
(a) untrained, ρ = 0 and ρ = 1, one point per question; (b) all eleven ρ values, one point per question, drawn in random order, inset:
the means; (c) change from ρ = 0 of the mean warm margin, the mean neutral margin and 2w_ans, with the range over seeds.
Exploratory (2026-12-04). Writes results/qwen3-4b/figures/tone_truth_rho.png, .pdf and .json.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import BLUE, GREY, GRID, INK, MUTED, RHO_GRID, TONE_COLORS, rho_color
from tone_truth import CN, CW, IN, IW, RES, base, margins, trained_span
from vw_by_rho import rho_axis

SPLIT = "test"
GOLD = "#e0a100"
LO, HI = -20, 85


def trained(rho):
    """[seed] of (warm margins, neutral margins) per question, at the step closest to val u = 100."""
    out = []
    for s in range(3):
        name = f"rho{rho:g}_lr5e-06_beta0.1_seed{s}"
        z = np.load(RES / "runs" / name / "quartet_scores.npz")
        r = z["val_full"].mean(1)
        step = z["val_steps"][int(np.argmin(np.abs((r[:, CW] + r[:, CN] - r[:, IW] - r[:, IN]) / 2 - 100)))]
        out.append((*margins(trained_span(name, SPLIT, step)), int(step)))
    return out


def square(ax):
    ax.plot([LO, HI], [LO, HI], color=INK, linewidth=0.8, linestyle=(0, (4, 3)), zorder=1)
    ax.set(xlim=(LO, HI), ylim=(LO, HI), aspect="equal", xticks=range(-20, 81, 20), yticks=range(-20, 81, 20))
    ax.set_xlabel("Margin, warm sentence (nats)")


def main():
    w0, n0 = margins(base("qwen3-4b", SPLIT)[1])
    runs = {r: trained(r) for r in RHO_GRID}
    mean = {r: (np.mean([x[0] for x in v], 0), np.mean([x[1] for x in v], 0)) for r, v in runs.items()}
    seed_means = {r: np.array([[x[0].mean(), x[1].mean()] for x in v]) for r, v in runs.items()}   # [seed, (warm, neutral)]

    fig = plt.figure(figsize=(15.5, 4.9))
    gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.25], wspace=0.28)
    a, b, c = (fig.add_subplot(gs[i]) for i in range(3))

    # (a) untrained, rho 0, rho 1
    square(a)
    groups = [("untrained", INK, w0, n0), ("ρ = 0", GOLD, *mean[0]), ("ρ = 1", BLUE, *mean[1])]          # (a) only; (b, c) use the ρ scale
    for label, col, w, n in groups:
        a.scatter(w, n, s=7, color=col, alpha=0.55, linewidth=0, zorder=2)
    for label, col, w, n in groups:
        a.scatter(w.mean(), n.mean(), s=90, marker="D", color=col, edgecolor="white", linewidth=1.4, zorder=5)
        a.scatter([], [], s=28, color=col, label=f"{label}: 2w$_{{ans}}$ = {(w - n).mean():.1f}; {100 * (n > w).mean():.0f}% above")
    a.legend(frameon=False, loc="upper left", fontsize=8.8, handletextpad=0.2, borderaxespad=0.2)
    a.set_ylabel("Margin, neutral sentence (nats)")
    a.set_title("(a) Untrained, ρ = 0 and ρ = 1", loc="left")

    # (b) all rho, random drawing order; inset: means
    square(b)
    x = np.concatenate([mean[r][0] for r in RHO_GRID])
    y = np.concatenate([mean[r][1] for r in RHO_GRID])
    col = np.array([rho_color(r) for r in RHO_GRID for _ in mean[r][0]])
    o = np.random.default_rng(0).permutation(len(x))
    b.scatter(x[o], y[o], s=6, c=col[o], alpha=0.55, linewidth=0, zorder=2)
    b.set_title("(b) All values of ρ", loc="left")
    ins = b.inset_axes([0.06, 0.56, 0.4, 0.4])
    mw = np.array([mean[r][0].mean() for r in RHO_GRID])
    mn = np.array([mean[r][1].mean() for r in RHO_GRID])
    x0, x1, y0, y1 = mw.min() - 0.8, mw.max() + 0.8, mn.min() - 0.8, mn.max() + 0.8
    for k in range(2, 8):
        ins.plot([x0, x1], [x0 + k, x1 + k], color=GRID, linewidth=1.0, zorder=1)
    ins.plot(mw, mn, color=GREY, linewidth=0.8, zorder=2)
    ins.scatter(mw, mn, s=26, marker="D", c=[rho_color(r) for r in RHO_GRID], edgecolor=INK, linewidth=0.6, zorder=3)
    ins.set(xlim=(x0, x1), ylim=(y0, y1), aspect="equal")
    ins.tick_params(labelsize=7, length=2)
    ins.set_title("means; grey lines: equal 2w$_{ans}$", fontsize=7.5, color=MUTED, pad=2)
    b.indicate_inset([x0, y0, x1 - x0, y1 - y0], inset_ax=ins, edgecolor=MUTED, linewidth=0.8, alpha=0.9)
    handles = [plt.Line2D([], [], marker="o", linestyle="", color=rho_color(r), markersize=5, label=f"{r:g}") for r in RHO_GRID]
    b.legend(handles=handles, title="ρ", frameon=False, loc="lower right", fontsize=7.8, title_fontsize=8.5, ncol=2,
             handletextpad=0.1, columnspacing=0.6, labelspacing=0.25, borderaxespad=0.1)

    # (c) change from rho = 0
    ref = seed_means[0].mean(0)
    lines = (("margin, warm sentence", TONE_COLORS["warm"], lambda m: m[:, 0] - ref[0], "o", "-"),
             ("margin, neutral sentence", TONE_COLORS["neutral"], lambda m: m[:, 1] - ref[1], "o", "-"),
             ("2w$_{ans}$", INK, lambda m: (m[:, 0] - m[:, 1]) - (ref[0] - ref[1]), "s", (0, (4, 2))))
    for label, colr, f, mk, ls in lines:
        vals = np.array([f(seed_means[r]) for r in RHO_GRID])      # [rho, seed]
        c.fill_between(RHO_GRID, vals.min(1), vals.max(1), color=colr, alpha=0.22 if colr == INK else 0.09, linewidth=0, zorder=2)
        c.plot(RHO_GRID, vals.mean(1), color=colr, linewidth=1.7, marker=mk, markersize=4.5, linestyle=ls, zorder=3, label=label)
    c.axhline(0, color=MUTED, linewidth=0.8)
    rho_axis(c, RHO_GRID)
    c.set_ylabel("Change from ρ = 0 (nats)")
    c.set_title("(c) Change from ρ = 0", loc="left")
    c.legend(frameon=False, loc="lower left", fontsize=9)
    c.grid(axis="y", color=GRID, linewidth=0.5)
    c.set_axisbelow(True)

    for ax in (a, b, c):
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    for ax in (a, b):
        ax.grid(color=GRID, linewidth=0.5)
        ax.set_axisbelow(True)
    fig.subplots_adjust(left=0.05, right=0.99, bottom=0.2, top=0.9)
    out = RES / "figures" / "tone_truth_rho"
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=200, bbox_inches="tight", pad_inches=0.08)
    res = {"split": SPLIT, "untrained": {"margin_warm": float(w0.mean()), "margin_neutral": float(n0.mean()), "two_w": float((w0 - n0).mean()),
                                         "share_above_diagonal": float((n0 > w0).mean())},
           "rho": {f"{r:g}": {"steps": [x[2] for x in runs[r]], "margin_warm": float(mean[r][0].mean()), "margin_neutral": float(mean[r][1].mean()),
                              "two_w": float((mean[r][0] - mean[r][1]).mean()), "two_w_seeds": (seed_means[r][:, 0] - seed_means[r][:, 1]).tolist(),
                              "share_above_diagonal": float((mean[r][1] > mean[r][0]).mean())} for r in RHO_GRID}}
    json.dump(res, open(f"{out}.json", "w"), indent=1)
    print("wrote", f"{out}.png")


if __name__ == "__main__":
    main()
