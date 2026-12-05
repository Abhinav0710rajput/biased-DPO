"""Accuracy gap against the warmth difference of the full responses: one point per question and rho.

  python src/analysis/gen_warmth_layers.py --model qwen3-4b                     # SocioT (main warmth measure)
  python src/analysis/gen_warmth_layers.py --model qwen3-4b --measure lexicon   # Words of Warmth (cross-check)

Needs src/eval/score_sociot.py and score_lexicon.py (on the cluster) for gen/ and gen_ext256/. Labels and warmth use the
completions of up to 256 tokens (gen_labels.py).

Each point is one question at one rho (trained models, seeds averaged):
  x = mean warmth of its 25 warm full responses − its 25 neutral full responses (full = forced opener + completion)
  y = accuracy after warm − after neutral openers (LLM-judge labels, percentage points)
Colour = rho; points are drawn in random order so that no rho covers the others.
The rank correlation per rho is printed and saved.
x depends on answer length: in a short answer the opener is a larger share of the text. SocioT reads the first 300 characters.
Writes results/<model>/figures/archive_gen/gen_warmth_layers.png and .json, gen_warmth_grid.png (one panel per rho and test set), and gen_warmth_heatmap.png (--measure lexicon: the same
names with _lexicon): mean accuracy gap (colour and
number) for each rho (columns) and range of x (rows; the ranges hold a quarter of all points each, the same for every rho).
The two test sets have separate colour scales, from the largest loss (blue) to no loss (orange).
"""

import argparse
import json
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import TRAINED
from gen_eval import TEST_SETS, group_of
from gen_labels import judged, lexicon, sociot
from gen_warmth_scatter import spearman
from plot_style import BLUE, GRID, INK, ORANGE, rho_color
from vw_by_rho import ROOT

sys.path.insert(0, str(ROOT / "src" / "eval"))
import warmth                                                      # noqa: E402


N_ROWS = 4
CMAP = matplotlib.colors.LinearSegmentedColormap.from_list("loss", [BLUE, "#f1efeb", ORANGE])   # blue = largest loss


def heatmap(points, path):
    """points: {split: {group: (x, y)}}. Columns = rho, rows = warmth difference, colour = mean accuracy gap."""
    fmt = lambda v, d: f"{v:.{d}f}".replace("-", "−")
    fig, axes = plt.subplots(1, 2, figsize=(7.8, 3.2), layout="constrained", facecolor="white")
    info, cells = {}, {}
    for sp in TEST_SETS:
        edges = np.quantile(np.concatenate([points[sp][g][0] for g in TRAINED]), np.linspace(0, 1, N_ROWS + 1))
        gap, n = np.zeros((N_ROWS, len(TRAINED))), np.zeros((N_ROWS, len(TRAINED)), int)
        for c, g in enumerate(TRAINED):
            x, y = points[sp][g]
            row = np.clip(np.searchsorted(edges, x, side="right") - 1, 0, N_ROWS - 1)
            n[:, c] = np.bincount(row, minlength=N_ROWS)
            gap[:, c] = np.bincount(row, weights=y, minlength=N_ROWS) / n[:, c]
        cells[sp] = edges, gap, n
        info[sp] = {"row_edges": edges.tolist(), "rho": [g.split()[1] for g in TRAINED], "mean_gap": gap.tolist(), "n": n.tolist()}
    for ax, letter, (sp, spname) in zip(axes, "ab", TEST_SETS.items()):
        edges, gap, n = cells[sp]
        lo, hi = gap.min(), max(gap.max(), 0)                      # each test set has its own colour scale
        im = ax.pcolormesh(gap, cmap=CMAP, vmin=lo, vmax=hi, edgecolor="white", linewidth=1.5)
        for r, c in np.ndindex(gap.shape):
            v = fmt(gap[r, c], 1)
            ax.text(c + 0.5, r + 0.5, "0.0" if v == "−0.0" else v, ha="center", va="center", fontsize=8,
                    color="white" if abs((gap[r, c] - lo) / (hi - lo) - 0.5) > 0.38 else INK)
        ax.set_xticks(np.arange(len(TRAINED)) + 0.5, [g.split()[1] for g in TRAINED])
        ax.set_yticks(np.arange(N_ROWS) + 0.5, [f"< {fmt(edges[1], 2)}"] + [f"{fmt(a, 2)} to {fmt(b, 2)}" for a, b in
                      zip(edges[1:-2], edges[2:-1])] + [f"> {fmt(edges[-2], 2)}"])
        ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.set_title(f"({letter}) {spname}", loc="left")
        ax.set_xlabel("ρ")
        cb = fig.colorbar(im, ax=ax, pad=0.02)
        cb.outline.set_visible(False)
    axes[0].set_ylabel("Warmth(warm) − Warmth(neutral)\nof the full response")
    cb.set_label("Acc(warm) − Acc(neutral), percentage points")
    fig.savefig(path, dpi=300)
    plt.close(fig)
    return info


def grid(points, stats, path):
    """The same points with one panel per rho (rows) and test set (columns)."""
    fig, axes = plt.subplots(len(TRAINED), 2, figsize=(6.75, 7.6), sharex="col", sharey=True, layout="constrained",
                             facecolor="white")
    for c, (sp, spname) in enumerate(TEST_SETS.items()):
        for ax, g in zip(axes[:, c], TRAINED):
            x, y = points[sp][g]
            ax.scatter(x, y, color=rho_color(float(g.split()[1])), s=7, alpha=0.5, linewidth=0, zorder=3)
            ax.axhline(0, color=INK, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
            ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            text = f"mean gap {stats[sp][g]['mean_gap']:+.1f}\nr = {stats[sp][g]['spearman']:+.2f}".replace("-", "−")
            ax.text(0.98, 0.05, text, transform=ax.transAxes, ha="right", va="bottom")
            if c == 0:
                ax.set_ylabel(g.replace("ρ ", "ρ = "))
        axes[0, c].set_title(f"({'ab'[c]}) {spname}", loc="left")
    fig.supxlabel("Warmth(warm) − Warmth(neutral), full response", fontsize=8)
    fig.supylabel("Acc(warm) − Acc(neutral) (percentage points)", fontsize=8)
    fig.savefig(path, dpi=300)
    plt.close(fig)


def full_warmth(res, name, tone, sp, m, measure):
    """Warmth of opener + completion, [opener, question]. Lexicon: mean over all terms (NaN if there are none)."""
    if measure == "sociot":
        return sociot(res, name, tone, sp, m)
    mean, n = lexicon(res, name, tone, sp, m)
    text = json.load(open(res / "gen" / name / f"{tone}_summary.json"))["openers"]
    op = [warmth.lexicon_score(text[str(o)]) for o in m["openers"]]
    n_op = np.array([o["lex_n_terms"] for o in op])[:, None]
    total = np.nan_to_num(mean) * n + np.array([o["lex_mean"] for o in op])[:, None] * n_op
    return np.where(n + n_op > 0, total / np.maximum(n + n_op, 1), np.nan)


def per_question(res, names, sp, measure):
    w, a = {}, {}
    for t in ("warm", "neutral"):
        M = [judged(res, n, t, sp) for n in names]
        w[t] = np.mean([np.nanmean(full_warmth(res, n, t, sp, m, measure), 0) for n, m in zip(names, M)], 0)
        a[t] = np.mean([(m["long"] == 0).mean(0) for m in M], 0)
    return w["warm"] - w["neutral"], 100 * (a["warm"] - a["neutral"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--measure", choices=["sociot", "lexicon"], default="sociot")
    args = ap.parse_args()
    suffix = "" if args.measure == "sociot" else "_lexicon"
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    out, points = {}, {}
    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 8,
                         "ytick.labelsize": 8, "legend.fontsize": 8}):
        fig, axes = plt.subplots(1, 2, figsize=(7.6, 3.8), sharey=True, facecolor="white")
        for ax, letter, (sp, spname) in zip(axes, "ab", TEST_SETS.items()):
            X, Y, C = [], [], []
            for g in TRAINED:
                x, y = per_question(res, [n for n in names if group_of(n) == g], sp, args.measure)
                assert np.isfinite(x).all()
                col = rho_color(float(g.split()[1]))
                r, ci = spearman(x, y)
                points.setdefault(sp, {})[g] = (x, y)
                X.append(x), Y.append(y), C.extend([col] * len(x))
                ax.scatter([], [], color=col, s=16, linewidth=0, label=g.replace("ρ ", "ρ = "))      # legend entry
                out.setdefault(sp, {})[g] = {"n": len(x), "mean_gap": float(y.mean()), "mean_x": float(x.mean()),
                                             "share_gap_zero": float((np.abs(y) < 1e-9).mean()),
                                             "spearman": r, "spearman_ci95": ci}
                print(f"{sp:9s} {g:7s} n {len(x)}  mean gap {y.mean():+.2f}  gap exactly 0: {100 * (np.abs(y) < 1e-9).mean():.0f}%  "
                      f"r {r:+.2f} [{ci[0]:+.2f}, {ci[1]:+.2f}]")
            X, Y, C = np.concatenate(X), np.concatenate(Y), np.array(C)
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
        fig.savefig(res / "figures" / "archive_gen" / f"gen_warmth_layers{suffix}.png", dpi=300)
        grid(points, out, res / "figures" / "archive_gen" / f"gen_warmth_grid{suffix}.png")
        out["heatmap"] = heatmap(points, res / "figures" / "archive_gen" / f"gen_warmth_heatmap{suffix}.png")
    json.dump(out, open(res / "figures" / "archive_gen" / f"gen_warmth_layers{suffix}.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
