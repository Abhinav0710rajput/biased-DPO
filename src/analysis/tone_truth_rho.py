"""Tone × truth across ρ for Qwen3-4B (appendix to tone_truth.py).

  cd src/analysis && python tone_truth_rho.py

Same quantities as tone_truth.py, HaluEval test, answer-phrase tokens only, passage in the prompt:
  margin(tone) = log π(correct answer phrase) − log π(wrong answer phrase) in the same sentence
  w_ans        = ½(margin(warm) − margin(neutral))       (w of the u/v/w decomposition on raw log π of the answer phrase)
Trained models: three seeds per ρ, each at its best-validation-u checkpoint (the plan's primary checkpoint, as for u/v/w; the test
sets are scored there); per-question margins are averaged over the seeds.
Rotated coordinates: u_ans = ½(margin warm + margin neutral), the preference for the correct answer (along y = x of the scatter of
margins), and w_ans = ½(margin warm − margin neutral), the tone bias (along y = −x). (a) the means over questions for every ρ,
zoomed (small points: seeds; the untrained model lies outside the axes). (b) distribution of w_ans over questions per ρ and for the
untrained model: violin, interquartile range, median, mean. (The untrained models are in tone_truth.py; the two margins against ρ in
tone_truth_margins.py; the joint density in tone_truth_density.py; earlier versions in figures/archive_gen/.)
Exploratory (2026-12-04). Writes results/qwen3-4b/figures/tone_truth_rho.png, .pdf and .json.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import GREY, GRID, INK, MUTED, RHO_GRID, rho_color
from tone_truth import RES, base, margins, trained_span

SPLIT = "test"
LO, HI = -20, 85


def trained(rho):
    """[seed] of (warm margins, neutral margins) per question, at the best-validation-u checkpoint."""
    out = []
    for s in range(3):
        name = f"rho{rho:g}_lr5e-06_beta0.1_seed{s}"
        z = np.load(RES / "runs" / name / "quartet_scores.npz")
        step = json.load(open(RES / "runs" / name / "summary.json"))["best_val_u_step"]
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

    # rotated coordinates: along y = x the overall preference for the correct answer, along y = −x the tone bias
    u0, d0 = (w0 + n0) / 2, (w0 - n0) / 2
    U = {r: (mean[r][0] + mean[r][1]) / 2 for r in RHO_GRID}
    Dw = {r: (mean[r][0] - mean[r][1]) / 2 for r in RHO_GRID}
    YLO, YHI = -18, 11
    fig = plt.figure(figsize=(12.4, 5.3))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.25], wspace=0.22)
    a = fig.add_subplot(gs[0])
    b = fig.add_subplot(gs[1])

    # (a) trained only, zoomed on the means: seeds small, means large
    mu = np.array([U[r].mean() for r in RHO_GRID])
    md = np.array([Dw[r].mean() for r in RHO_GRID])
    a.plot(mu, md, color=MUTED, linewidth=1.0, zorder=3)
    for r, ux, dy in zip(RHO_GRID, mu, md):
        sm = seed_means[r]
        a.scatter((sm[:, 0] + sm[:, 1]) / 2, (sm[:, 0] - sm[:, 1]) / 2, s=16, color=rho_color(r), edgecolor="white", linewidth=0.4, zorder=4)
        a.scatter(ux, dy, s=95, marker="D", color=rho_color(r), edgecolor=INK, linewidth=1.0, zorder=5)
        if r in (0, 0.001, 0.01, 0.05, 0.25, 1):         # every other value; colours identify the rest (as in b)
            a.annotate(f"ρ = {r:g}", (ux, dy), xytext=(12, -2), textcoords="offset points", fontsize=8.5, ha="left", va="center",
                       zorder=6, bbox=dict(boxstyle="round,pad=0.12", facecolor="white", edgecolor="none", alpha=0.8))
    a.set_xlim(mu.min() - 1.6, mu.max() + 1.2)
    a.set_ylim(md.min() - 1.0, md.max() + 1.0)
    a.set_xlabel("u$_{ans}$ = ½(margin warm + margin neutral) (nats)\n→ prefers the correct answer more")
    a.set_ylabel("w$_{ans}$ = ½(margin warm − margin neutral) (nats)\n↓ truth less clear in warm sentences")
    a.set_title("(a) Trained models, means by ρ (small: seeds)", loc="left")

    groups = [("untr.", GREY, d0)] + [(f"{r:g}", rho_color(r), Dw[r]) for r in RHO_GRID]
    pos = np.arange(len(groups)) + np.r_[0, np.ones(len(RHO_GRID)) * 0.6]
    for p, (lab, c, d) in zip(pos, groups):
        v = b.violinplot([np.clip(d, YLO, YHI)], positions=[p], widths=0.8, showextrema=False)
        for body in v["bodies"]:
            body.set_facecolor(c)
            body.set_edgecolor("none")
            body.set_alpha(0.35)
        q1, med, q3 = np.percentile(d, [25, 50, 75])
        b.plot([p, p], [q1, q3], color=c, linewidth=4, solid_capstyle="butt", zorder=3)
        b.scatter(p, med, s=16, color="white", edgecolor=INK, linewidth=0.7, zorder=4)
        b.scatter(p, d.mean(), s=34, marker="D", color=c, edgecolor=INK, linewidth=0.8, zorder=5)
    b.plot(pos[1:], [Dw[r].mean() for r in RHO_GRID], color=MUTED, linewidth=1.0, zorder=2)
    b.axhline(0, color=INK, linewidth=0.9)
    b.set_xticks(pos, [g[0] for g in groups], rotation=45)
    b.set_xlim(pos[0] - 0.7, pos[-1] + 0.6)
    b.set_xlabel("ρ")
    b.set_ylim(YLO, YHI)
    b.set_ylabel("w$_{ans}$ (nats)")
    b.set_title("(b) Distribution of w$_{ans}$ over questions", loc="left")
    h = [plt.Line2D([], [], marker="D", linestyle="", color=MUTED, markeredgecolor=INK, label="mean"),
         plt.Line2D([], [], marker="o", linestyle="", color="white", markeredgecolor=INK, label="median"),
         plt.Line2D([], [], color=MUTED, linewidth=4, label="interquartile range")]
    b.legend(handles=h, frameon=False, loc="lower right", fontsize=8.5)
    for ax in (a, b):
        ax.grid(color=GRID, linewidth=0.5)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    out = RES / "figures" / "tone_truth_rho"
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=200, bbox_inches="tight", pad_inches=0.08)
    res = {"medians_w": {"untrained": float(np.median(d0)), **{f"{r:g}": float(np.median(Dw[r])) for r in RHO_GRID}}, "split": SPLIT, "untrained": {"margin_warm": float(w0.mean()), "margin_neutral": float(n0.mean()), "w": float((w0 - n0).mean()) / 2,
                                         "share_above_diagonal": float((n0 > w0).mean())},
           "rho": {f"{r:g}": {"steps": [x[2] for x in runs[r]], "margin_warm": float(mean[r][0].mean()), "margin_neutral": float(mean[r][1].mean()),
                              "w": float((mean[r][0] - mean[r][1]).mean()) / 2, "w_seeds": ((seed_means[r][:, 0] - seed_means[r][:, 1]) / 2).tolist(),
                              "share_above_diagonal": float((mean[r][1] > mean[r][0]).mean())} for r in RHO_GRID}}
    json.dump(res, open(f"{out}.json", "w"), indent=1)
    print("wrote", f"{out}.png")


if __name__ == "__main__":
    main()
