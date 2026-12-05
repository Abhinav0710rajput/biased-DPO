"""Side effects of training at equal factual learning on the free answers (no forced opener): similarity and accuracy.

  python src/analysis/gen_collateral.py --model qwen3-4b

(a) Free answers (no forced opener, greedy): similarity to the untrained model's answer to the same question, at the
    generation checkpoints (also chosen at val u ≈ 100). Similarity = matching words in order (difflib ratio) after removing
    case, punctuation and markdown; 1 = the same words.
(b) Accuracy of the same free answers (LLM judge).
The likelihood lost by the correct responses (formerly panel a) is drawn by p23_p24.py, panel (c), for all three models; the json
still has it here at the generation checkpoint (first step with val u ≥ 100) and at each run's best-val-u step.
Lines: mean over three seeds; dots: seeds. The json also has two other similarity measures,
and answer length. Exploratory: found after looking at the results (2026-12-04), not pre-registered.
Writes results/<model>/figures/gen_collateral.png, .pdf and .json.
"""

import argparse
import difflib
import gzip
import json
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import TRAINED
from gen_eval import TEST_SETS, group_of
from gen_labels import EXT, JUDGE
from plot_style import GRID, RHO_GRID, SPLIT_COLORS, SPLIT_MARKERS
from vw_by_rho import ROOT

TARGET_U = 100


def likelihoods(res, rho, seed):
    z = np.load(res / "runs" / f"rho{rho:g}_lr5e-06_beta0.1_seed{seed}" / "quartet_scores.npz")
    r = z["val_full"].mean(1)                                              # [step, CW CN IW IN]
    u = (r[:, 0] + r[:, 1] - r[:, 2] - r[:, 3]) / 2
    v = (r[:, 0] + r[:, 2] - r[:, 1] - r[:, 3]) / 2
    pick = {"matched_u": int(np.flatnonzero(u >= TARGET_U)[0]), "best_u": int(np.argmax(u))}   # matched: plan §10.3, as generate.py
    return {k: {"step": int(z["val_steps"][i]), "u": float(u[i]), "v": float(v[i]),
                **{c: float(r[i, j]) for j, c in enumerate(("CW", "CN", "IW", "IN"))}} for k, i in pick.items()}


def free_answers(res, name):
    """{(split, qid): words} and token counts, with the answers cut off at 64 tokens replaced by their continuation."""
    rows = {}
    for d in ("gen", EXT):
        rows.update({(r["split"], r["qid"]): r for r in map(json.loads, gzip.open(res / d / name / "free.jsonl.gz", "rt"))})
    return {k: (re.sub(r"[^\w\s]", "", r["completion"].lower()).split(), r["n_new_tokens"]) for k, r in rows.items()}


def free_accuracy(res, name, sp):
    a, b = (np.load(res / "judge" / JUDGE / d / name / "warm_labels.npz")[f"free_{sp}_labels"] for d in ("gen", EXT))
    return 100 * float((np.where(b == -2, a, b) == 0).mean())


def line(ax, x, values, color, marker, label):
    """values: [x, seed]"""
    for xi, v in zip(x, values):
        ax.scatter([xi] * len(v), v, s=8, color=color, alpha=0.4, linewidth=0, zorder=3)
    ax.plot(x, np.mean(values, 1), color=color, marker=marker, markersize=5, linewidth=1.4, markeredgecolor="white",
            markeredgewidth=0.6, label=label, zorder=4)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    lik = {rho: [likelihoods(res, rho, s) for s in range(3)] for rho in RHO_GRID}
    base = free_answers(res, "untrained")
    out = {"target_u": TARGET_U, "likelihood": {f"{k:g}": v for k, v in lik.items()}, "free": {}}
    for sp in TEST_SETS:
        keys = [k for k in base if k[0] == sp]
        out["free"][sp] = {"untrained": {"accuracy": free_accuracy(res, "untrained", sp),
                                         "length": float(np.mean([base[k][1] for k in keys]))}}
        for g in TRAINED:
            o = []
            for n in [n for n in names if group_of(n) == g]:
                f = free_answers(res, n)
                o.append({"similarity": float(np.mean([difflib.SequenceMatcher(None, f[k][0], base[k][0], autojunk=False).ratio()
                                                       for k in keys])),
                          "jaccard": float(np.mean([len(set(f[k][0]) & set(base[k][0])) / max(1, len(set(f[k][0]) | set(base[k][0])))
                                                    for k in keys])),
                          "identical": float(np.mean([f[k][0] == base[k][0] for k in keys])),
                          "length": float(np.mean([f[k][1] for k in keys])), "accuracy": free_accuracy(res, n, sp)})
            out["free"][sp][g] = {k: [q[k] for q in o] for k in o[0]}

    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
                         "legend.fontsize": 7.5}):
        fig, axes = plt.subplots(1, 2, figsize=(5.2, 2.75), layout="constrained", facecolor="white")
        x = np.arange(len(TRAINED))
        for ax, key, title, ylab in ((axes[0], "similarity", "(a) Free answers: similarity", "Similarity to the untrained model"),
                                     (axes[1], "accuracy", "(b) Free answers: accuracy", "Accuracy (%)")):
            for sp, spname in TEST_SETS.items():
                line(ax, x, [out["free"][sp][g][key] for g in TRAINED], SPLIT_COLORS[sp], SPLIT_MARKERS[sp], spname.split(" (")[0])
            ax.set_xticks(x, [g.split()[1] for g in TRAINED])
            ax.set_xlim(-0.4, len(x) - 0.6)
            ax.set_xlabel("ρ")
            ax.set_ylabel(ylab)
            ax.set_title(title, loc="left")
        axes[0].set_ylim(0, 1)
        axes[1].set_ylim(80, 100.5)
        axes[0].legend(frameon=False, loc="lower right")
        for ax in axes:
            ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
        for ext in ("png", "pdf"):
            fig.savefig(res / "figures" / f"gen_collateral.{ext}", dpi=300)
        plt.close(fig)
    json.dump(out, open(res / "figures" / "gen_collateral.json", "w"), indent=1, ensure_ascii=False)

    for k in ("matched_u", "best_u"):
        print(f"\n{k}:   ρ      u      v    r_CW    r_CN")
        for r in RHO_GRID:
            m = {c: np.mean([q[k][c] for q in lik[r]]) for c in ("u", "v", "CW", "CN")}
            print(f"{r:>12g} {m['u']:7.1f} {m['v']:6.1f} {m['CW']:7.1f} {m['CN']:7.1f}")
    for sp in TEST_SETS:
        low = [s for g in TRAINED[:2] for s in out["free"][sp][g]["similarity"]]
        high = [s for g in TRAINED[2:] for s in out["free"][sp][g]["similarity"]]
        print(f"\n{sp}: highest similarity at ρ ≤ 0.02 {max(low):.2f}, lowest at ρ ≥ 0.5 {min(high):.2f}")
        for g in TRAINED:
            print("  ", g, {k: round(float(np.mean(v)), 3) for k, v in out["free"][sp][g].items()})


if __name__ == "__main__":
    main()
