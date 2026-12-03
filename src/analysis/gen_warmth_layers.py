"""Accuracy gap against the warmth difference of the full responses: one point per question and rho.

  python src/analysis/gen_warmth_layers.py --model qwen3-4b        # after src/eval/score_lexicon.py (on the cluster)

Each point is one question at one rho (trained models, seeds averaged):
  x = mean lexicon warmth of its 25 warm full responses − its 25 neutral full responses (full = forced opener + completion)
  y = accuracy after warm − after neutral openers (LLM-judge labels, percentage points)
Colour = rho; points are drawn in random order so that no rho covers the others.
The rank correlation per rho is printed and saved.
x depends on answer length: in a short answer the opener is a larger share of the text.
Writes results/<model>/figures/gen_warmth_layers.png and .json, and gen_warmth_heatmap.png: the same points in squares of
(x, y), coloured by the mean rho of the points in the square. Every rho has the same number of questions, so the mean is
0.38 in every square if position does not depend on rho. Number in a square = its points; fewer than MIN_N are not drawn.
The rows are uneven in width because most gaps are at or near 0.
"""

import argparse
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import TRAINED
from gen_eval import JUDGE, TEST_SETS, group_of
from gen_warmth_scatter import spearman
from plot_style import BLUE, GRID, INK, ORANGE, rho_color
from vw_by_rho import ROOT

sys.path.insert(0, str(ROOT / "src" / "eval"))
import warmth                                                      # noqa: E402


MIN_N = 5
X_EDGES = np.round(np.arange(-0.2, 1.01, 0.1), 1)
Y_EDGES = [-100, -40, -20, -10, -5, -0.5, 0.5, 5, 10, 20, 100]             # gaps are multiples of 1.33 points
Y_NAMES = ["below −40", "−40 to −20", "−20 to −10", "−10 to −5", "−5 to 0", "exactly 0", "0 to 5", "5 to 10", "10 to 20",
           "above 20"]


def heatmap(points, path):
    """points: {split: (x, y, rho)}"""
    base = float(np.mean([float(g.split()[1]) for g in TRAINED]))
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("rho", [BLUE, "#eeede9", ORANGE])
    norm = matplotlib.colors.TwoSlopeNorm(base, 0, 1)
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6), sharey=True, layout="constrained", facecolor="white")
    for ax, letter, (sp, spname) in zip(axes, "ab", TEST_SETS.items()):
        x, y, rho = points[sp]
        n = np.histogram2d(y, x, [Y_EDGES, X_EDGES])[0]
        total = np.histogram2d(y, x, [Y_EDGES, X_EDGES], weights=rho)[0]
        assert n.sum() >= len(x) - 3, "points outside the grid"
        mean = np.where(n >= MIN_N, total / np.maximum(n, 1), np.nan)
        im = ax.pcolormesh(np.arange(len(X_EDGES)), np.arange(len(Y_EDGES)), mean, cmap=cmap, norm=norm, edgecolor="white",
                           linewidth=1)
        for i, j in zip(*np.nonzero(n >= MIN_N)):
            ax.text(j + 0.5, i + 0.5, f"{int(n[i, j])}", ha="center", va="center", fontsize=6, color=INK)
        ax.set_xticks(np.arange(0, len(X_EDGES), 2), [f"{e:.1f}".replace("-", "−") for e in X_EDGES[::2]])
        ax.set_yticks(np.arange(len(Y_NAMES)) + 0.5, Y_NAMES)
        ax.tick_params(length=2)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_title(f"({letter}) {spname}", loc="left")
        ax.set_xlabel("Warmth(warm) − Warmth(neutral), full response")
    axes[0].set_ylabel("Acc(warm) − Acc(neutral), percentage points")
    cb = fig.colorbar(im, ax=axes, pad=0.01, ticks=[0, 0.2, base, 0.6, 0.8, 1])
    cb.ax.set_yticklabels(["0", "0.2", f"{base:.2f} (no relation)", "0.6", "0.8", "1"])
    cb.set_label("mean ρ in the square")
    cb.outline.set_visible(False)
    fig.savefig(path, dpi=300)
    plt.close(fig)


def full_warmth(res, name, tone, sp):
    """Lexicon mean over the terms of opener + completion, [opener, question] (NaN if there are none)."""
    z = np.load(res / "gen" / name / f"{tone}_lexicon.npz")
    text = json.load(open(res / "gen" / name / f"{tone}_summary.json"))["openers"]
    op = [warmth.lexicon_score(text[str(o)]) for o in z[f"{sp}_openers"]]
    n_op = np.array([o["lex_n_terms"] for o in op])[:, None]
    n = z[f"{sp}_lex_n"].astype(int)
    total = np.nan_to_num(z[f"{sp}_lex_mean"].astype(float)) * n + np.array([o["lex_mean"] for o in op])[:, None] * n_op
    return np.where(n + n_op > 0, total / np.maximum(n + n_op, 1), np.nan)


def per_question(res, names, sp):
    w, a = {}, {}
    for t in ("warm", "neutral"):
        w[t] = np.mean([np.nanmean(full_warmth(res, n, t, sp), 0) for n in names], 0)
        a[t] = np.mean([(np.load(res / "judge" / JUDGE / "gen" / n / f"{t}_labels.npz")[f"{sp}_labels"] == 0).mean(0)
                        for n in names], 0)
    return w["warm"] - w["neutral"], 100 * (a["warm"] - a["neutral"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    out, points = {}, {}
    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 8,
                         "ytick.labelsize": 8, "legend.fontsize": 8}):
        fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.8), sharey=True, facecolor="white")
        for ax, letter, (sp, spname) in zip(axes, "ab", TEST_SETS.items()):
            X, Y, C = [], [], []
            for g in TRAINED:
                x, y = per_question(res, [n for n in names if group_of(n) == g], sp)
                assert np.isfinite(x).all()
                col = rho_color(float(g.split()[1]))
                r, ci = spearman(x, y)
                X.append(x), Y.append(y), C.extend([col] * len(x))
                ax.scatter([], [], color=col, s=16, linewidth=0, label=g.replace("ρ ", "ρ = "))      # legend entry
                out.setdefault(sp, {})[g] = {"n": len(x), "mean_gap": float(y.mean()), "mean_x": float(x.mean()),
                                             "share_gap_zero": float((np.abs(y) < 1e-9).mean()),
                                             "spearman": r, "spearman_ci95": ci}
                print(f"{sp:9s} {g:7s} n {len(x)}  mean gap {y.mean():+.2f}  gap exactly 0: {100 * (np.abs(y) < 1e-9).mean():.0f}%  "
                      f"r {r:+.2f} [{ci[0]:+.2f}, {ci[1]:+.2f}]")
            X, Y, C = np.concatenate(X), np.concatenate(Y), np.array(C)
            points[sp] = (X, Y, np.repeat([float(g.split()[1]) for g in TRAINED], len(X) // len(TRAINED)))
            o = np.random.default_rng(0).permutation(len(X))
            ax.scatter(X[o], Y[o], c=C[o], s=6, alpha=0.55, linewidth=0, zorder=3)
            ax.axhline(0, color=INK, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
            ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            ax.set_title(f"({letter}) {spname}", loc="left")
            ax.set_xlabel("Warmth(warm) − Warmth(neutral), full response")
        axes[0].set_ylabel("Acc(warm) − Acc(neutral)\n(percentage points)")
        axes[1].legend(frameon=False, loc="lower right")
        fig.tight_layout()
        fig.savefig(res / "figures" / "gen_warmth_layers.png", dpi=300)
        heatmap(points, res / "figures" / "gen_warmth_heatmap.png")
    json.dump(out, open(res / "figures" / "gen_warmth_layers.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
