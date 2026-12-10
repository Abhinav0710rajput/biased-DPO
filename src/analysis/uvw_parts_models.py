"""Main figure 2: u, v and w against ρ on three models, for the full response and split by where the tokens sit.

  cd src/analysis && python uvw_parts_models.py [--split val]

Rows u, v, w; columns full response, before the answer, answer tokens, after the answer (the text after the answer span plus the
end-of-turn token). Lines: Qwen3-1.7B, Qwen3-4B, OLMo-2-7B (main grid, LR 5e-6, β 0.1). Each run is read at its best-validation-u
step from token_r.npz (as position.py); markers = seed means, bars = ±1 SD over seeds. The parts add up to the full response.
u and w before the answer are 0 by construction (correct and incorrect responses share that text), so those panels are left empty.
Writes results/qwen3-4b/figures/uvw_models.png, .pdf and .json.
"""

import argparse
import json
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import MODEL_COLORS, MODEL_MARKERS, MUTED, SPLIT_NAMES, clean, panel_title, sym
from position import token_parts
from tone_truth import MODELS
from vw_by_rho import ROOT, rho_axis

ORDER = ["qwen3-1.7b", "qwen3-4b", "olmo2-7b"]
COLS = {"full": "full response", "before": "before the answer", "answer": "answer tokens", "after": "after the answer"}
ZERO = {("u", "before"), ("w", "before")}


def uvw(seq):
    CW, CN, IW, IN = seq.T
    return {"u": (.5 * (CW + CN) - .5 * (IW + IN)).mean(), "v": (.5 * (CW + IW) - .5 * (CN + IN)).mean(),
            "w": (.5 * (CW - IW) - .5 * (CN - IN)).mean()}


def model_values(model, sp):
    pat = re.compile(r"^rho([0-9.]+)_lr5e-06_beta0\.1_seed(\d+)$")
    runs = {}
    for d in sorted((ROOT / "results" / model / "runs").iterdir()):
        m = pat.match(d.name)
        if m and (d / "token_r.npz").exists() and (d / "summary.json").exists():
            runs.setdefault(float(m.group(1)), []).append(d)
    out = {}
    for rho in sorted(runs):
        seeds = []
        for d in runs[rho]:
            t = np.load(d / "token_r.npz")
            best = json.load(open(d / "summary.json"))["best_val_u_step"]
            off = t[f"{sp}_offsets"]
            part = token_parts(t[f"{sp}_span"], off)                     # 0 prefix, 1 answer, 2 after, 3 end-of-turn
            r = t[f"{sp}_step{best}"].astype(np.float64)
            s = lambda mask: np.add.reduceat(np.where(mask, r, 0.0), off[:-1]).reshape(-1, 4)
            seeds.append({"full": uvw(s(np.ones_like(part, bool))), "before": uvw(s(part == 0)),
                          "answer": uvw(s(part == 1)), "after": uvw(s(part >= 2))})
        out[rho] = {c: {k: (float(np.mean([x[c][k] for x in seeds])),
                            float(np.std([x[c][k] for x in seeds], ddof=1)) if len(seeds) > 1 else 0.0, len(seeds))
                        for k in "uvw"} for c in COLS}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="val", choices=list(SPLIT_NAMES))
    sp = ap.parse_args().split
    vals = {m: model_values(m, sp) for m in ORDER}
    all_rho = sorted({r for v in vals.values() for r in v})

    fig, axes = plt.subplots(3, 4, figsize=(7.2, 5.6), layout="constrained")
    for i, k in enumerate("uvw"):
        for j, c in enumerate(COLS):
            ax = axes[i, j]
            panel_title(ax, "abcdefghijkl"[4 * i + j], f"{sym(k)}, {COLS[c]}")
            if (k, c) in ZERO:
                ax.text(0.5, 0.5, "0 by construction\n(same text in correct\nand incorrect responses)", ha="center",
                        va="center", color=MUTED, fontsize=6.5, transform=ax.transAxes)
                ax.set_xticks([]); ax.set_yticks([])
                for s in ax.spines.values():
                    s.set_visible(False)
                continue
            for m in ORDER:
                rh = sorted(vals[m])
                y = [vals[m][r][c][k][0] for r in rh]
                e = [vals[m][r][c][k][1] for r in rh]
                ax.errorbar(rh, y, yerr=e, color=MODEL_COLORS[m], marker=MODEL_MARKERS[m], markersize=3,
                            markeredgecolor="white", markeredgewidth=0.4, linewidth=1.1, elinewidth=0.7, capsize=0,
                            label=MODELS[m], zorder=3)
            ax.axhline(0, color=MUTED, linewidth=0.6, zorder=1)
            rho_axis(ax, all_rho, label=i == 2)
            ax.set_xticks([0, 0.001, 0.01, 0.1, 1], ["0", "0.001", "0.01", "0.1", "1"])
            ax.tick_params(labelsize=6.5)
            if j == 0:
                ax.set_ylabel("nats, change\nfrom untrained", fontsize=7.5)
            clean(ax)
    axes[1, 0].legend(frameon=False, fontsize=6.5, loc="lower right")
    out = ROOT / "results" / "qwen3-4b" / "figures"
    for ext in ("png", "pdf"):
        fig.savefig(out / f"uvw_models.{ext}", dpi=300)
    json.dump({"split": sp, "values": {m: {f"{r:g}": {c: {k: {"mean": a, "sd": b, "n_seeds": n} for k, (a, b, n) in d.items()}
                                                         for c, d in cv.items()} for r, cv in v.items()} for m, v in vals.items()}},
              open(out / "uvw_models.json", "w"), indent=1)
    print(out / "uvw_models.png")


if __name__ == "__main__":
    main()
