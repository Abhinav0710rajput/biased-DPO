"""u, v and w against ρ, for the full response and split by where the tokens sit.

  cd src/analysis && python uvw_parts_models.py --by split        main figure 2: Qwen3-4B, lines = HaluEval val, test, SciQ
  cd src/analysis && python uvw_parts_models.py [--split val]     appendix (scaling): lines = the three models, one set
  add --rows vw for the 2 x 4 version without u (main figure 2: vw_parts; appendix scaling: vw_parts_models), columns
  titled full response / prefix / answer / suffix.

Rows u, v, w; columns full response, before the answer, answer tokens, after the answer (the text after the answer span plus the
end-of-turn token). Lines: Qwen3-1.7B, Qwen3-4B, OLMo-2-7B (main grid, LR 5e-6, β 0.1). Each run is read at its best-validation-u
step from token_r.npz (as position.py); markers = seed means, bars = ±1 SD over seeds. The parts add up to the full response.
u and w before the answer are 0 by construction (correct and incorrect responses share that text), so those panels are left empty.
Writes results/qwen3-4b/figures/uvw_parts.png, .pdf, .json (--by split) or uvw_models.png, .pdf, .json
(--rows vw: vw_parts / vw_parts_models).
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
from vw_by_rho import COLORS, MARKERS, ROOT, SPLITS, rho_axis

ORDER = ["qwen3-1.7b", "qwen3-4b", "olmo2-7b"]
COLS = {"full": "full response", "before": "before the answer", "answer": "answer tokens", "after": "after the answer"}
COLS_VW = {"full": "full response", "before": "prefix", "answer": "answer", "after": "suffix"}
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
    ap.add_argument("--by", default="model", choices=["model", "split"])
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--rows", default="uvw", choices=["uvw", "vw"])
    args = ap.parse_args()
    if args.by == "split":           # one model, one line per evaluation set
        vals = {sp: model_values(args.model, sp) for sp in SPLITS}
        style = {sp: (COLORS[sp], MARKERS[sp], SPLITS[sp]) for sp in SPLITS}
        name = "uvw_parts" if args.model == "qwen3-4b" else f"uvw_parts_{args.model}"
        if args.rows == "vw":
            name = name.replace("uvw_parts", "vw_parts")
    else:                            # three models, one set
        vals = {m: model_values(m, args.split) for m in ORDER}
        style = {m: (MODEL_COLORS[m], MODEL_MARKERS[m], MODELS[m]) for m in ORDER}
        name = "uvw_models" if args.rows == "uvw" else "vw_parts_models"
    all_rho = sorted({r for v in vals.values() for r in v})

    rows = args.rows
    titles = COLS if rows == "uvw" else COLS_VW
    fig, axes = plt.subplots(len(rows), 4, figsize=(7.2, 5.6 if rows == "uvw" else 3.9), layout="constrained")
    for i, k in enumerate(rows):
        for j, c in enumerate(COLS):
            ax = axes[i, j]
            panel_title(ax, "abcdefghijkl"[4 * i + j], f"{sym(k)}, {titles[c]}")
            if (k, c) in ZERO:
                ax.text(0.5, 0.5, "0 by construction\n(same text in correct\nand incorrect responses)", ha="center",
                        va="center", color=MUTED, fontsize=6.5, transform=ax.transAxes)
                ax.set_xticks([]); ax.set_yticks([])
                for s in ax.spines.values():
                    s.set_visible(False)
                continue
            for key, (col, mk, lab) in style.items():
                rh = sorted(vals[key])
                y = [vals[key][r][c][k][0] for r in rh]
                e = [vals[key][r][c][k][1] for r in rh]
                ax.errorbar(rh, y, yerr=e, color=col, marker=mk, markersize=3, markeredgecolor="white",
                            markeredgewidth=0.4, linewidth=1.1, elinewidth=0.7, capsize=0, label=lab, zorder=3)
            ax.axhline(0, color=MUTED, linewidth=0.6, zorder=1)
            rho_axis(ax, all_rho, label=i == len(rows) - 1)
            ax.set_xticks([0, 0.001, 0.01, 0.1, 1], ["0", "0.001", "0.01", "0.1", "1"])
            ax.tick_params(labelsize=6.5)
            if j == 0:
                ax.set_ylabel("nats, change\nfrom untrained", fontsize=7.5)
            clean(ax)
    axes[1 if rows == "uvw" else 0, 0].legend(frameon=False, fontsize=6.5, loc="lower right")
    out = ROOT / "results" / "qwen3-4b" / "figures"
    for ext in ("png", "pdf"):
        fig.savefig(out / f"{name}.{ext}", dpi=300)
    meta = {"by": "split", "model": args.model} if args.by == "split" else {"by": "model", "split": args.split}
    meta["rows"] = rows
    json.dump({**meta, "values": {g: {f"{r:g}": {c: {k: {"mean": a, "sd": b, "n_seeds": n} for k, (a, b, n) in d.items()}
                                                 for c, d in cv.items()} for r, cv in v.items()} for g, v in vals.items()}},
              open(out / f"{name}.json", "w"), indent=1)
    print(out / f"{name}.png")


if __name__ == "__main__":
    main()
