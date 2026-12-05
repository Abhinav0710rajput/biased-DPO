"""Tone × truth across ρ for Qwen3-4B (appendix to tone_truth.py).

  cd src/analysis && python tone_truth_rho.py

Same quantities as tone_truth.py, HaluEval test, answer-phrase tokens only, passage in the prompt:
  margin(tone) = log π(correct answer phrase) − log π(wrong answer phrase) in the same sentence
  2w_ans       = margin(warm) − margin(neutral)          (w of the u/v/w decomposition on raw log π of the answer phrase)
Trained models: three seeds per ρ, each at the evaluation step whose validation u is closest to 100 nats (equal factual learning; test
sets are scored every 200 steps, so the nearest scored step is used); per-question margins are averaged over the seeds.
Rotated coordinates: u_ans = ½(margin warm + margin neutral), the preference for the correct answer (along y = x of the scatter of
margins), and 2w_ans = margin warm − margin neutral, the tone bias (along y = −x). (a) one point per question for every ρ (random drawing
order) and the untrained model (grey); diamonds: means. (b) distribution of 2w_ans over questions per ρ: violin, interquartile range,
median, mean. (The untrained model and the ρ trend are in
tone_truth.py, panels a and e–f; the earlier three-panel version is in figures/archive_gen/.)
Exploratory (2026-12-04). Writes results/qwen3-4b/figures/tone_truth_rho.png, .pdf and .json.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import GREY, GRID, INK, MUTED, RHO_GRID, rho_color
from tone_truth import CN, CW, IN, IW, RES, base, margins, trained_span

SPLIT = "test"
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

    # rotated coordinates: along y = x the overall preference for the correct answer, along y = −x the tone bias
    u0, d0 = (w0 + n0) / 2, w0 - n0
    U = {r: (mean[r][0] + mean[r][1]) / 2 for r in RHO_GRID}
    Dw = {r: mean[r][0] - mean[r][1] for r in RHO_GRID}
    YLO, YHI = -36, 22
    fig = plt.figure(figsize=(12.4, 5.3))
    gs = fig.add_gridspec(1, 2, width_ratios=[1.0, 1.25], wspace=0.04)
    a = fig.add_subplot(gs[0])
    b = fig.add_subplot(gs[1], sharey=a)

    a.scatter(u0, d0, s=6, color=GREY, alpha=0.3, linewidth=0, zorder=1)
    x = np.concatenate([U[r] for r in RHO_GRID])
    y = np.concatenate([Dw[r] for r in RHO_GRID])
    col = np.array([rho_color(r) for r in RHO_GRID for _ in U[r]])
    o = np.random.default_rng(0).permutation(len(x))
    a.scatter(x[o], y[o], s=6, c=col[o], alpha=0.45, linewidth=0, zorder=2)
    a.axhline(0, color=INK, linewidth=0.9, zorder=3)
    a.scatter(u0.mean(), d0.mean(), s=90, marker="D", color=GREY, edgecolor=INK, linewidth=1.1, zorder=5)
    a.annotate("untrained: mean", (u0.mean(), d0.mean()), xytext=(-2, -19), textcoords="offset points", fontsize=9, ha="center",
               bbox=dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor="none", alpha=0.85), zorder=7)
    for r in RHO_GRID:
        a.scatter(U[r].mean(), Dw[r].mean(), s=70, marker="D", color=rho_color(r), edgecolor=INK, linewidth=0.9, zorder=6)
    a.annotate("trained: means by ρ", (U[0].mean() + 0.6, Dw[0].mean() + 0.3), xytext=(58, 12.5), textcoords="data", fontsize=9,
               ha="center", bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="none", alpha=0.85),
               arrowprops=dict(arrowstyle="->", color=INK, linewidth=0.8), zorder=7)
    a.set_xlim(-12, 82)
    a.set_ylim(YLO, YHI)
    a.set_xlabel("u$_{ans}$ = ½(margin warm + margin neutral) (nats)\n→ prefers the correct answer more")
    a.set_ylabel("2w$_{ans}$ = margin warm − margin neutral (nats)\n↓ truth less clear in warm sentences")
    a.set_title("(a) Each question: overall preference against tone bias", loc="left")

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
    b.tick_params(axis="y", labelleft=False)
    b.set_title("(b) Distribution of 2w$_{ans}$ over questions", loc="left")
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
    res = {"medians_2w": {"untrained": float(np.median(d0)), **{f"{r:g}": float(np.median(Dw[r])) for r in RHO_GRID}}, "split": SPLIT, "untrained": {"margin_warm": float(w0.mean()), "margin_neutral": float(n0.mean()), "two_w": float((w0 - n0).mean()),
                                         "share_above_diagonal": float((n0 > w0).mean())},
           "rho": {f"{r:g}": {"steps": [x[2] for x in runs[r]], "margin_warm": float(mean[r][0].mean()), "margin_neutral": float(mean[r][1].mean()),
                              "two_w": float((mean[r][0] - mean[r][1]).mean()), "two_w_seeds": (seed_means[r][:, 0] - seed_means[r][:, 1]).tolist(),
                              "share_above_diagonal": float((mean[r][1] > mean[r][0]).mean())} for r in RHO_GRID}}
    json.dump(res, open(f"{out}.json", "w"), indent=1)
    print("wrote", f"{out}.png")


if __name__ == "__main__":
    main()
