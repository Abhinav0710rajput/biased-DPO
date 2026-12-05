"""Tone × truth per question on the full response, every ρ, as contours (appendix).

  cd src/analysis && python tone_truth_density_full.py

margin(tone) = log π(correct response) − log π(wrong response) of the same tone, summed over all response tokens, passage in the
prompt, HaluEval test (819 questions). Within a tone the two responses differ only in the answer phrase, so the tokens before it
cancel exactly; the tokens after it do not, because they are scored after a different answer.
  u = ½(margin warm + margin neutral)        w = ½(margin warm − margin neutral)
Trained Qwen3-4B, three seeds per ρ, each at its best-validation-u checkpoint; per-question margins averaged over the seeds; no
untrained model. Lines: regions holding the central 50% (solid) and 75% (dashed) of the questions, from a 2D Gaussian kernel
density (bandwidth 1.3 × Scott's rule; levels chosen so that 50% and 75% of the questions lie inside). Diamonds: means.
Legend: per-question correlation of u and w. Exploratory (2026-12-05).
Archived 2026-12-05 (the tilt is weak); writes results/qwen3-4b/figures/archive_gen/tone_truth_density_full.png, .pdf, .json.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.stats import gaussian_kde

from plot_style import GRID, INK, MUTED, RHO_GRID, rho_color
from tone_truth import RES, ROOT

SPLIT = "test"
XL, YL = (90, 200), (-23, 8)


def untrained_full():
    z = np.load(ROOT / "results" / "qwen3-4b" / "setup" / "reference_tokens.npz")
    return np.add.reduceat(z[f"{SPLIT}_logp"].astype(float), z[f"{SPLIT}_offsets"][:-1]).reshape(-1, 4)


def uw(x):
    warm, neutral = x[:, 0] - x[:, 2], x[:, 1] - x[:, 3]
    return (warm + neutral) / 2, (warm - neutral) / 2


def main():
    b = untrained_full()
    groups, res = {}, {"split": SPLIT, "checkpoint": "best validation u", "rho": {}}
    for r in RHO_GRID:
        full = []
        for s in range(3):
            name = f"rho{r:g}_lr5e-06_beta0.1_seed{s}"
            z = np.load(RES / "runs" / name / "quartet_scores.npz")
            step = json.load(open(RES / "runs" / name / "summary.json"))["best_val_u_step"]
            full.append(b + z[f"{SPLIT}_full"][list(z[f"{SPLIT}_steps"]).index(step)])
        u, w = uw(np.mean(full, 0))
        groups[r] = (u, w)
        res["rho"][f"{r:g}"] = {"mean_u": float(u.mean()), "mean_w": float(w.mean()), "median_w": float(np.median(w)),
                                "corr_u_w": float(np.corrcoef(u, w)[0, 1])}
    xx, yy = np.meshgrid(np.linspace(*XL, 400), np.linspace(*YL, 400))
    grid = np.vstack([xx.ravel(), yy.ravel()])
    fig, ax = plt.subplots(figsize=(9.4, 5.8))
    ax.axhline(0, color=INK, linewidth=0.9, zorder=1)
    for r, (u, w) in groups.items():
        k = gaussian_kde(np.vstack([u, w]))
        k.set_bandwidth(k.scotts_factor() * 1.3)
        lev = np.quantile(k(np.vstack([u, w])), [0.25, 0.5])           # densities enclosing 75% and 50% of the questions
        ax.contour(xx, yy, k(grid).reshape(xx.shape), levels=lev, colors=[rho_color(r)], linewidths=[0.9, 1.5],
                   linestyles=["dashed", "solid"], alpha=0.9, zorder=2)
        ax.scatter(u.mean(), w.mean(), s=50, marker="D", color=rho_color(r), edgecolor=INK, linewidth=0.8, zorder=4)
    ax.plot([g[0].mean() for g in groups.values()], [g[1].mean() for g in groups.values()], color=INK, linewidth=0.8, zorder=3)
    h = [plt.Line2D([], [], color=rho_color(r), linewidth=2, label=f"ρ = {r:g}  (r = {res['rho'][f'{r:g}']['corr_u_w']:+.2f})".replace("-", "−"))
         for r in RHO_GRID]
    h += [plt.Line2D([], [], color=MUTED, linewidth=1.5, label="central 50%"),
          plt.Line2D([], [], color=MUTED, linewidth=0.9, linestyle="dashed", label="central 75%")]
    ax.legend(handles=h, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8.5, frameon=False, title="ρ (r: corr. of u and w)", title_fontsize=8.5)
    ax.set(xlim=XL, ylim=YL)
    ax.set_xlabel("u = ½(margin warm + margin neutral), full response (nats)\n→ prefers the correct response more")
    ax.set_ylabel("w = ½(margin warm − margin neutral), full response (nats)\n↓ truth less clear in warm responses")
    ax.grid(color=GRID, linewidth=0.5)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    out = RES / "figures" / "archive_gen" / "tone_truth_density_full"     # archived 2026-12-05
    for ext in ("png", "pdf"):
        fig.savefig(f"{out}.{ext}", dpi=200)
    json.dump(res, open(f"{out}.json", "w"), indent=1)
    print({k: (round(v["mean_u"], 1), round(v["mean_w"], 2), round(v["corr_u_w"], 2)) for k, v in res["rho"].items()})


if __name__ == "__main__":
    main()
