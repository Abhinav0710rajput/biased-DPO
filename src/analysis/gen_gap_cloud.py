"""The accuracy lost after warm openers, for every question, before training and at each ρ.

  python src/analysis/gen_gap_cloud.py --model qwen3-4b

One dot = one question and one model (trained: three seeds per ρ, so three dots per question): the share of correct answers
over its 25 warm openers − over its 25 neutral openers (LLM-judge labels, completions of up to 256 tokens). The gaps are
multiples of 4 points; dots are spread sideways (width ~ square root of the number of dots at that gap) and by up to 3 points
vertically, for display only. Gaps outside the axis are drawn as triangles at its edge. Diamonds and numbers: mean gap.
Writes results/<model>/figures/gen_gap_cloud.png, .pdf (for LaTeX) and .json. Caption: figures/CAPTIONS_generation.md.
"""

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import GROUPS
from gen_eval import TEST_SETS, group_of
from gen_labels import judged
from plot_style import GRID, INK, MUTED, rho_color
from vw_by_rho import ROOT

LOW, HIGH = -42, 22


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    rng, out = np.random.default_rng(0), {}
    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 8, "ytick.labelsize": 8}):
        fig, axes = plt.subplots(1, 2, figsize=(6.75, 2.85), sharey=True, layout="constrained", facecolor="white")
        for ax, letter, (sp, spname) in zip(axes, "ab", TEST_SETS.items()):
            for i, g in enumerate(GROUPS):
                acc = {t: np.stack([(judged(res, n, t, sp)["long"] == 0).mean(0) for n in names if group_of(n) == g])
                       for t in ("warm", "neutral")}
                gap = 100 * (acc["warm"] - acc["neutral"]).ravel()
                step = np.rint(gap / 4).astype(int)
                assert np.allclose(gap, 4 * step)
                cnt = np.bincount(step + 26, minlength=53)                     # dots at each gap, −104 … 104 points
                y = gap + rng.triangular(-3.2, 0, 3.2, len(gap))
                width = np.interp(y, 4 * np.arange(-26, 27), np.sqrt(cnt / cnt.max()))
                x = i + 0.44 * np.maximum(width, 0.06) * rng.uniform(-1, 1, len(gap))
                col = MUTED if g == "untrained" else rho_color(float(g.split()[1]))
                low, high = y < LOW + 2, y > HIGH - 2
                inside = ~(low | high)
                ax.scatter(x[inside], y[inside], s=3.5, color=col, alpha=0.3 if g == "untrained" else 0.22, linewidth=0, zorder=3, rasterized=True)
                for out_of, edge, mk in ((low, LOW + 1, "v"), (high, HIGH - 1, "^")):
                    ax.scatter(i + rng.uniform(-0.3, 0.3, out_of.sum()), np.full(out_of.sum(), edge), s=7, marker=mk, color=col,
                               alpha=0.5, linewidth=0, zorder=3)
                m = gap.mean()
                ax.scatter(i, m, s=42, marker="D", color="white", edgecolor=INK, linewidth=1.3, zorder=6)
                ax.text(i, HIGH + 1.2, f"{m:+.1f}".replace("-", "−"), ha="center", va="bottom", color=INK, fontweight="bold")
                out.setdefault(sp, {})[g] = {"n_dots": len(gap), "mean_gap": float(m), "share_negative": float((step < 0).mean()),
                                             "share_zero": float((step == 0).mean()), "share_positive": float((step > 0).mean()),
                                             "share_loss_8_or_more": float((step <= -2).mean()),
                                             "below_axis": int(low.sum()), "above_axis": int(high.sum())}
            ax.axhline(0, color=INK, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
            ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
            ax.set_xticks(range(len(GROUPS)), [g if g == "untrained" else g.replace("ρ ", "ρ = ") for g in GROUPS])
            ax.tick_params(axis="x", length=0)
            ax.set_ylim(LOW, HIGH)
            ax.set_yticks(range(-40, 21, 10))
            ax.set_title(f"({letter}) {spname}", loc="left", pad=16)
        axes[0].set_ylabel("Acc(warm) − Acc(neutral) per question\n(percentage points)")
        for ext in ("png", "pdf"):
            fig.savefig(res / "figures" / f"gen_gap_cloud.{ext}", dpi=300)
        plt.close(fig)
    json.dump(out, open(res / "figures" / "gen_gap_cloud.json", "w"), indent=1, ensure_ascii=False)
    for sp in out:
        for g, v in out[sp].items():
            print(sp, g, {k: round(x, 3) for k, x in v.items()})


if __name__ == "__main__":
    main()
