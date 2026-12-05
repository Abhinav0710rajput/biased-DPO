"""Tone × truth per question as a density: untrained Qwen3-4B, ρ = 0 and ρ = 1 (appendix).

  cd src/analysis && python tone_truth_density.py

Coordinates as in tone_truth_rho.py (answer-phrase tokens only, passage in the prompt, HaluEval test):
  u_ans = ½(margin(warm) + margin(neutral))   preference for the correct answer regardless of tone
  w_ans = ½(margin(warm) − margin(neutral))   the tone bias (w of the u/v/w decomposition on raw log π of the answer phrase)
Trained models: three seeds per ρ, each at its best-validation-u checkpoint; per-question margins averaged over the seeds.
Shading: 2D Gaussian kernel density of the 819 questions (scipy gaussian_kde, bandwidth 1.3 × Scott's rule), each group scaled to
its own peak and shown with opacity (density / peak)^1.3, so the colour concentrates at each group's core; darkness is therefore
not comparable between groups. ρ = 1 is drawn 1.2 times more opaque than the others for visibility. Groups are blended
multiplicatively, so overlaps darken without hiding each other. Lines: the region holding the central 50% of each group's
questions (level chosen so that 50% of the questions lie inside). Edges: 1D kernel densities (1.4 × Scott), dotted: medians.
Colours mean ρ here, not tone. Exploratory (2026-12-05). Writes results/qwen3-4b/figures/tone_truth_density.png, .pdf and .json.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import gaussian_kde

from plot_style import GRID, INK, MUTED
from tone_truth import RES, base, margins
from tone_truth_rho import SPLIT, trained

BW2, BW1 = 1.3, 1.4
XL, YL = (-5, 95), (-14, 6)
GROUPS = (("untrained", "#1fbf4a", None, 1.05), ("ρ = 0", "#1c3f94", 0, 1.05), ("ρ = 1", "#ff2e93", 1, 1.25))


def kde(x, factor):
    k = gaussian_kde(x)
    k.set_bandwidth(k.scotts_factor() * factor)
    return k


def main():
    data = []
    for label, colour, rho, boost in GROUPS:
        if rho is None:
            w, n = margins(base("qwen3-4b", SPLIT)[1])
        else:
            v = trained(rho)
            w, n = np.mean([x[0] for x in v], 0), np.mean([x[1] for x in v], 0)
        data.append((label, colour, boost, (w + n) / 2, (w - n) / 2))

    fig = plt.figure(figsize=(7.6, 7.2))
    gs = fig.add_gridspec(2, 2, width_ratios=[4, 1], height_ratios=[1, 4], wspace=0.04, hspace=0.04)
    ax = fig.add_subplot(gs[1, 0])
    top = fig.add_subplot(gs[0, 0], sharex=ax)
    right = fig.add_subplot(gs[1, 1], sharey=ax)
    xx, yy = np.meshgrid(np.linspace(*XL, 400), np.linspace(*YL, 400))
    grid = np.vstack([xx.ravel(), yy.ravel()])
    img = np.ones(xx.shape + (3,))
    res = {"split": SPLIT, "checkpoint": "best validation u", "groups": {}}
    for label, colour, boost, u, d in data:
        k = kde(np.vstack([u, d]), BW2)
        z = k(grid).reshape(xx.shape)
        a = np.minimum(1.0, boost * (z / z.max()) ** 1.3)
        img *= 1 - a[..., None] * (1 - np.array(matplotlib.colors.to_rgb(colour)))
        ax.contour(xx, yy, z, levels=[np.quantile(k(np.vstack([u, d])), 0.5)], colors=[colour], linewidths=1.4, zorder=3)
        ax.scatter(u.mean(), d.mean(), s=95, marker="D", color=colour, edgecolor="white", linewidth=1.4, zorder=5)
        ax.plot([], [], color=colour, linewidth=6, alpha=0.5, label=f"{label}: mean u$_{{ans}}$ = {u.mean():.1f}, w$_{{ans}}$ = {d.mean():.1f}")
        xs, ys = np.linspace(*XL, 400), np.linspace(*YL, 400)
        top.fill_between(xs, kde(u, BW1)(xs), color=colour, alpha=0.35, linewidth=0)
        top.plot(xs, kde(u, BW1)(xs), color=colour, linewidth=1.3)
        right.fill_betweenx(ys, kde(d, BW1)(ys), color=colour, alpha=0.35, linewidth=0)
        right.plot(kde(d, BW1)(ys), ys, color=colour, linewidth=1.3)
        right.axhline(np.median(d), color=colour, linewidth=0.8, linestyle=(0, (2, 2)), xmax=0.9)
        res["groups"][label] = {"mean_u": float(u.mean()), "mean_w": float(d.mean()), "median_w": float(np.median(d)),
                                "corr_u_w": float(np.corrcoef(u, d)[0, 1]),
                                "outside_axes": int(((u < XL[0]) | (u > XL[1]) | (d < YL[0]) | (d > YL[1])).sum())}
    ax.imshow(img, extent=(*XL, *YL), origin="lower", aspect="auto", interpolation="bilinear", zorder=1)
    ax.axhline(0, color=INK, linewidth=0.9, zorder=4)
    right.axhline(0, color=INK, linewidth=0.9)
    ax.plot([], [], color=MUTED, linewidth=1.4, label="shading: density of questions; line: central 50%")
    ax.set(xlim=XL, ylim=YL)
    ax.set_xlabel("u$_{ans}$ = ½(margin warm + margin neutral) (nats)\n→ prefers the correct answer more")
    ax.set_ylabel("w$_{ans}$ = ½(margin warm − margin neutral) (nats)\n↓ truth less clear in warm sentences")
    ax.legend(loc="upper left", fontsize=8.5, frameon=True, framealpha=0.92, edgecolor="none")
    ax.grid(color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    top.tick_params(labelbottom=False)
    right.tick_params(labelleft=False)
    top.set_yticks([])
    right.set_xticks([])
    for s in ("top", "right", "left"):
        top.spines[s].set_visible(False)
    for s in ("top", "right", "bottom"):
        right.spines[s].set_visible(False)
    out = RES / "figures" / "tone_truth_density"
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=200, bbox_inches="tight")
    json.dump(res, open(f"{out}.json", "w"), indent=1, ensure_ascii=False)
    print(json.dumps(res["groups"], ensure_ascii=False))


if __name__ == "__main__":
    main()
