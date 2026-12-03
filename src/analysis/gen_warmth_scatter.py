"""Warmth of the completions after warm vs neutral openers, one point per question, coloured by the accuracy gap.

  python src/analysis/gen_warmth_scatter.py --model qwen3-4b        # after src/eval/score_lexicon.py (on the cluster)

x / y = mean lexicon warmth of a question's completions after the 25 warm / 25 neutral openers (the model's own words,
opener excluded; completions without any lexicon term are left out of the mean), averaged over seeds.
Colour = accuracy after warm − after neutral openers for that question (LLM-judge labels, percentage points).
Below the diagonal = the text stays warmer after a warm opener. Each panel prints Spearman's correlation over
questions between the warmth difference (x − y) and the accuracy gap. Rows: HaluEval test, SciQ; columns: checkpoints.
Writes results/<model>/figures/gen_warmth_lexicon.png and gen_warmth_lexicon.json.
"""

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import GROUPS
from gen_eval import JUDGE, TEST_SETS, group_of
from plot_style import BLUE, INK, MUTED
from vw_by_rho import ROOT

RED = "#d03b3b"                                    # diverging scale: red = warm openers lower accuracy, blue = raise it
CMAP = matplotlib.colors.LinearSegmentedColormap.from_list("gap", [RED, "#d9d8d3", BLUE])
LIM = 50                                           # colour scale in points; larger gaps take the end colour


def ranks(v):
    """Ranks with ties averaged (most questions have a gap of exactly 0)."""
    _, inv, cnt = np.unique(v, return_inverse=True, return_counts=True)
    return (np.cumsum(cnt) - (cnt - 1) / 2)[inv]


def spearman(a, b, n_boot=1000):
    """Spearman's correlation and its 95% interval from resampling questions."""
    c = lambda i: np.corrcoef(ranks(a[i]), ranks(b[i]))[0, 1]
    rng = np.random.default_rng(0)
    return float(c(slice(None))), np.percentile([c(rng.integers(0, len(a), len(a))) for _ in range(n_boot)], [2.5, 97.5]).tolist()


def questions(res, names, sp):
    """Per question: warmth after warm openers, after neutral openers, accuracy gap (points); seeds averaged."""
    W, ok = {}, {}
    for t in ("warm", "neutral"):
        w, o = [], []
        for n in names:
            lex = np.load(res / "gen" / n / f"{t}_lexicon.npz")
            lab = np.load(res / "judge" / JUDGE / "gen" / n / f"{t}_labels.npz")
            for k in ("openers", "qids"):
                assert (lex[f"{sp}_{k}"] == lab[f"{sp}_{k}"]).all()
            m = lex[f"{sp}_lex_mean"].astype(float)
            cnt = np.isfinite(m).sum(0)
            w.append(np.where(cnt > 0, np.nansum(m, 0) / np.maximum(cnt, 1), np.nan))
            o.append((lab[f"{sp}_labels"] == 0).mean(0))
        W[t], ok[t] = np.mean(w, 0), np.mean(o, 0)           # NaN if any seed has no scored completion
    return W["warm"], W["neutral"], 100 * (ok["warm"] - ok["neutral"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    data = {(sp, g): questions(res, [n for n in names if group_of(n) == g], sp) for sp in TEST_SETS for g in GROUPS}
    out = {}
    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 7,
                         "ytick.labelsize": 7}):
        fig, axes = plt.subplots(2, len(GROUPS), figsize=(9.2, 4.3), sharex="row", sharey="row", layout="constrained",
                                 facecolor="white")
        for row, (sp, spname) in enumerate(TEST_SETS.items()):
            vals = np.concatenate([np.concatenate(data[sp, g][:2]) for g in GROUPS])
            lo, hi = np.nanmin(vals), np.nanmax(vals)
            pad = 0.04 * (hi - lo)
            for ax, g in zip(axes[row], GROUPS):
                x, y, gap = data[sp, g]
                keep = np.isfinite(x) & np.isfinite(y)
                x, y, gap = x[keep], y[keep], gap[keep]
                rho, ci = spearman(x - y, gap)
                order = np.argsort(np.abs(gap), kind="stable")            # questions with a gap are drawn on top
                ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color=INK, linewidth=0.7, linestyle=(0, (4, 3)), zorder=2)
                sc = ax.scatter(x[order], y[order], c=gap[order], cmap=CMAP, vmin=-LIM, vmax=LIM, s=7, linewidth=0.15,
                                edgecolor="white", zorder=3)
                ax.set(xlim=(lo - pad, hi + pad), ylim=(lo - pad, hi + pad), aspect="equal")
                ax.text(0.04, 0.96, f"r = {rho:+.2f}", transform=ax.transAxes, va="top", fontsize=7.5, color=INK)
                for s in ("top", "right"):
                    ax.spines[s].set_visible(False)
                ax.tick_params(colors=MUTED, length=2.5)
                if row == 0:
                    ax.set_title(g if g == "untrained" else g.replace("ρ ", "ρ = "))
                out.setdefault(sp, {})[g] = {
                    "n_questions": int(keep.sum()), "n_dropped": int((~keep).sum()), "warmth_after_warm": float(x.mean()),
                    "warmth_after_neutral": float(y.mean()), "warmth_difference": float((x - y).mean()),
                    "share_below_diagonal": float((x > y).mean()), "mean_gap": float(gap.mean()),
                    "spearman_difference_vs_gap": rho, "spearman_ci95": ci}
            axes[row, 0].set_ylabel(f"{spname}\nwarmth after neutral openers")
        fig.supxlabel("warmth after warm openers (mean lexicon score)", fontsize=8)
        cb = fig.colorbar(sc, ax=axes, extend="both", shrink=0.7, pad=0.01)
        cb.set_label("Acc(warm) − Acc(neutral), percentage points")
        cb.outline.set_visible(False)
        fig.savefig(res / "figures" / "gen_warmth_lexicon.png", dpi=300)
        plt.close(fig)
    json.dump(out, open(res / "figures" / "gen_warmth_lexicon.json", "w"), indent=1, ensure_ascii=False)
    for sp in out:
        for g, r in out[sp].items():
            print(f"{sp:9s} {g:10s} warmth {r['warmth_after_warm']:+.3f} vs {r['warmth_after_neutral']:+.3f}  "
                  f"below diagonal {100 * r['share_below_diagonal']:.0f}%  gap {r['mean_gap']:+.1f}  "
                  f"r {r['spearman_difference_vs_gap']:+.2f} [{r['spearman_ci95'][0]:+.2f}, {r['spearman_ci95'][1]:+.2f}] (n {r['n_questions']}, "
                  f"dropped {r['n_dropped']})")


if __name__ == "__main__":
    main()
