"""Margins in each tone: m(warm) = CW − IW and m(neutral) = CN − IN, from results/. w = ½[m(warm) − m(neutral)].
(File names keep the old word "fact gap".)

  python src/analysis/fact_gaps.py --model qwen3-4b
  python src/analysis/fact_gaps.py --model qwen3-4b --beta 0.05

Writes results/<model>/figures/
  fact_gaps_by_rho_beta<β>.png      by ρ at each run's best-validation-u checkpoint, one column per evaluation set:
                                    top = the two margins, bottom = w = ½[m(warm) − m(neutral)]
  fact_gaps_curves_beta<β>.png      over training on validation, one panel per ρ
  fact_gaps_beta<β>.json            the numbers behind both
Margins are in r (change from the untrained model, nats). Points = mean over seeds; bars / bands = ± 1 SD (≥ 2 seeds).
"""

import argparse
import json
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from vw_by_rho import GRID, INK, MUTED, ROOT, SPLITS, rho_axis

from plot_style import SPLIT_NAMES, TONE_COLORS, clean, panel_title, qlabel, rho_label  # noqa: E402
TONES = {"warm": ("m(warm) = CW − IW", TONE_COLORS["warm"], "o"), "neutral": ("m(neutral) = CN − IN", TONE_COLORS["neutral"], "s")}


def gaps(r):
    CW, CN, IW, IN = r.astype(float).T
    return {"warm": float((CW - IW).mean()), "neutral": float((CN - IN).mean())}


def load(model, beta, lr):
    pat = re.compile(rf"^rho([0-9.]+)_lr{re.escape(lr)}_beta{re.escape(beta)}_seed(\d+)$")
    runs = {}
    for d in sorted((ROOT / "results" / model / "runs").iterdir()):
        m = pat.match(d.name)
        if m and (d / "summary.json").exists():
            runs.setdefault(float(m.group(1)), []).append(d)
    return runs


def mean_sd(xs):
    x = np.array(xs, dtype=float)
    return float(x.mean()), (float(x.std(ddof=1)) if len(x) > 1 else 0.0)


def style(ax, title, xlabel=None, from_zero=True, letter=None):
    panel_title(ax, letter, title)
    if xlabel:
        ax.set_xlabel(xlabel)
    if from_zero:
        ax.set_ylim(bottom=0)
    clean(ax)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--beta", default="0.1")
    ap.add_argument("--lr", default="5e-06")
    args = ap.parse_args()
    runs = load(args.model, args.beta, args.lr)
    if not runs:
        raise SystemExit("no finished runs found")
    rhos = sorted(runs)
    out = ROOT / "results" / args.model / "figures"
    out.mkdir(parents=True, exist_ok=True)
    tag = f"beta{args.beta}"
    by_n = {}
    for r in rhos:
        by_n.setdefault(len(runs[r]), []).append(f"{r:g}")
    seeds_txt = "; ".join(f"{n} seed{'s' * (n > 1)} at ρ {', '.join(x)}" for n, x in sorted(by_n.items(), reverse=True))
    dump = {"by_rho": {}, "curves": {}}

    # ---- by ρ, best-val-u checkpoint
    fig, axes = plt.subplots(2, len(SPLITS), figsize=(7.4, 4.8), sharey="row",
                             gridspec_kw={"height_ratios": [1.15, 1]})
    for col, (sp, name) in enumerate(SPLITS.items()):
        ax, axd = axes[0, col], axes[1, col]
        per = {}
        for rho in rhos:
            vals = []
            for d in runs[rho]:
                z = np.load(d / "quartet_scores.npz")
                best = json.load(open(d / "summary.json"))["best_val_u_step"]
                vals.append(gaps(z[f"{sp}_full"][list(z[f"{sp}_steps"]).index(best)]))
            per[f"{rho:g}"] = {t: mean_sd([v[t] for v in vals]) for t in TONES} | {
                "warm_minus_neutral": mean_sd([v["warm"] - v["neutral"] for v in vals]), "n_seeds": len(vals)}
        dump["by_rho"][sp] = per
        for t, (label, color, marker) in TONES.items():
            y = [per[f"{r:g}"][t][0] for r in rhos]
            e = [per[f"{r:g}"][t][1] for r in rhos]
            ax.errorbar(rhos, y, yerr=e, color=color, marker=marker, markersize=3.5, linewidth=1.2, capsize=1.5,
                        elinewidth=0.8, label=label, zorder=3)
        style(ax, SPLIT_NAMES[sp], from_zero=False, letter="abc"[col])
        rho_axis(ax, rhos, label=False)
        y = [per[f"{r:g}"]["warm_minus_neutral"][0] / 2 for r in rhos]          # w = ½[m(warm) − m(neutral)]
        e = [per[f"{r:g}"]["warm_minus_neutral"][1] / 2 for r in rhos]
        axd.errorbar(rhos, y, yerr=e, color=INK, marker="D", markersize=3, linewidth=1.2, capsize=1.5, elinewidth=0.8,
                     zorder=3)
        axd.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
        style(axd, f"{SPLIT_NAMES[sp]}, $w$", from_zero=False, letter="def"[col])
        rho_axis(axd, rhos)
    axes[0, 0].set_ylabel("Margin m(tone)\n(nats, change from untrained)")
    axes[1, 0].set_ylabel(qlabel("w", change=True))
    axes[0, 0].legend(frameon=False, loc="lower left")
    fig.tight_layout()
    fig.savefig(out / f"fact_gaps_by_rho_{tag}.png", dpi=300)
    fig.savefig(str(out / f"fact_gaps_by_rho_{tag}.png")[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
    plt.close(fig)

    # ---- over training, validation
    ncol = min(len(rhos), 4)
    nrow = -(-len(rhos) // ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(7.4, 1.9 * nrow), sharey=True,
                             squeeze=False)
    axes = axes.ravel()
    for ax in axes[len(rhos):]:
        ax.set_visible(False)
    for ax, rho in zip(axes, rhos):
        zs = [np.load(d / "quartet_scores.npz") for d in runs[rho]]
        steps = sorted(set.intersection(*(set(int(s) for s in z["val_steps"]) for z in zs)))
        curve = {t: [] for t in TONES}
        for s in steps:
            vals = [gaps(z["val_full"][list(z["val_steps"]).index(s)]) for z in zs]
            for t in TONES:
                curve[t].append(mean_sd([v[t] for v in vals]))
        dump["curves"][f"{rho:g}"] = {"steps": steps, **{t: curve[t] for t in TONES}, "n_seeds": len(zs)}
        for t, (label, color, _) in TONES.items():
            m = np.array([c[0] for c in curve[t]])
            sd = np.array([c[1] for c in curve[t]])
            ax.plot(steps, m, color=color, linewidth=1.2, label=label, zorder=3)
            if len(zs) > 1:
                ax.fill_between(steps, m - sd, m + sd, color=color, alpha=0.15, linewidth=0, zorder=2)
        style(ax, rho_label(rho), "Training step" if rhos.index(rho) >= len(rhos) - ncol else None, letter="abcdefghijkl"[rhos.index(rho)])
    for ax in axes[::ncol]:
        ax.set_ylabel("m(tone), HaluEval val\n(nats, change from untrained)")
    axes[0].legend(frameon=False, fontsize=6, loc="lower right")
    fig.tight_layout()
    fig.savefig(out / f"fact_gaps_curves_{tag}.png", dpi=300)
    fig.savefig(str(out / f"fact_gaps_curves_{tag}.png")[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
    plt.close(fig)

    json.dump(dump, open(out / f"fact_gaps_{tag}.json", "w"), indent=1)
    for f in (f"fact_gaps_by_rho_{tag}.png", f"fact_gaps_curves_{tag}.png", f"fact_gaps_{tag}.json"):
        print(out.relative_to(ROOT) / f)


if __name__ == "__main__":
    main()
