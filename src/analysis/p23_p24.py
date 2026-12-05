"""Predictions P23 and P24 (plan, recorded 2026-12-04 before any Qwen3-1.7B or OLMo-2-7B grid run): the test on one model.

  cd src/analysis && python p23_p24.py --model qwen3-1.7b        (or olmo2-7b)
  cd src/analysis && python p23_p24.py --model qwen3-4b --target-u 100

Equal factual learning: target u = 90% of the smallest best-val-u among the model's grid runs (LR 5e-6, β = 0.1). Each run is
read at the evaluation step whose val u is closest to the target; the test sets at their scored step nearest to it. A run whose u
is more than 5% from the target is flagged.
Qwen3-4B (--target-u 100): the checkpoint closest to val u = 100, where the 4B reference values in P23 and P24 were read. On 4B the
effects were found (exploratory); the figure shows them in the same form, it is not a test.
P23: penalty = margin(warm) − margin(neutral), margin = log π(correct answer phrase) − log π(wrong answer phrase) in the same
     sentence (answer-phrase tokens, passage in the prompt, mean over questions). Passes if every ρ = 1 seed has a more negative
     penalty than every ρ = 0 seed, on HaluEval test and on SciQ.
P24: loss of the correct neutral response = −r_CN (r = log π − log π_untrained summed over the full response, mean over HaluEval
     val). Passes if loss(ρ = 1) ≤ ½ loss(ρ = 0) and loss(ρ = 0.01) ≥ 0.75 loss(ρ = 0), seed means.
Figure: (a) w_ans = ½ penalty on HaluEval test, (b) on SciQ, (c) r of the correct responses on HaluEval val; dots = seeds, line = mean.
Writes results/<model>/figures/p23_p24.png, .pdf and .json.
"""

import argparse
import json
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import GRID, INK, MUTED, TONE_COLORS
from tone_truth import MODELS, base, margins
from vw_by_rho import ROOT, rho_axis

SETS = {"test": "HaluEval test", "ood_sciq": "SciQ (out of domain)"}
CW, CN, IW, IN = range(4)
REF_4B = {"P23": {"test": (-3.3, -6.1), "ood_sciq": (-3.1, -8.8)}, "P24": {"loss_rho0": 25.3, "loss_rho1": 4.1, "share_rho0.01": 0.97}}


def runs(model):
    pat = re.compile(r"^rho([0-9.]+)_lr5e-06_beta0\.1_seed(\d+)$")
    out = {}
    for d in sorted((ROOT / "results" / model / "runs").iterdir()):
        m = pat.match(d.name)
        if m and (d / "summary.json").exists():
            out.setdefault(float(m.group(1)), []).append(d.name)
    return dict(sorted(out.items()))


def val_u(z):
    r = z["val_full"].mean(1)
    return (r[:, CW] + r[:, CN] - r[:, IW] - r[:, IN]) / 2, r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-1.7b")
    ap.add_argument("--target-u", type=float, help="fixed target u (Qwen3-4B: 100); default 90%% of the smallest best-val-u")
    args = ap.parse_args()
    model = args.model
    res = ROOT / "results" / model
    grid = runs(model)
    best = {n: json.load(open(res / "runs" / n / "summary.json"))["best_val_u"] for ns in grid.values() for n in ns}
    target = args.target_u or 0.9 * min(best.values())
    untrained = {sp: float(np.subtract(*margins(base(model, sp)[1])).mean()) for sp in SETS}

    rows = {}
    for rho, names in grid.items():
        for n in names:
            z = np.load(res / "runs" / n / "quartet_scores.npz")
            u, r = val_u(z)
            i = int(np.argmin(np.abs(u - target)))
            step = int(z["val_steps"][i])
            row = {"seed": int(n.rsplit("seed", 1)[1]), "step": step, "u": float(u[i]), "off_target": bool(abs(u[i] - target) > 0.05 * target),
                   "r_CW": float(r[i, CW]), "r_CN": float(r[i, CN]), "loss_CN": float(-r[i, CN])}
            for sp in SETS:
                j = int(np.argmin(np.abs(z[f"{sp}_steps"] - step)))
                ids, b = base(model, sp)
                assert ids == [str(q) for q in z[f"{sp}_qids"]]
                w, nn = margins(z[f"{sp}_span"][j] + b)
                row[sp] = {"step": int(z[f"{sp}_steps"][j]), "margin_warm": float(w.mean()), "margin_neutral": float(nn.mean()),
                           "penalty": float((w - nn).mean())}
            rows.setdefault(f"{rho:g}", []).append(row)

    pen = {sp: {k: [x[sp]["penalty"] for x in v] for k, v in rows.items()} for sp in SETS}
    loss = {k: float(np.mean([x["loss_CN"] for x in v])) for k, v in rows.items()}
    p23 = {sp: {"rho0": pen[sp]["0"], "rho1": pen[sp]["1"], "pass": max(pen[sp]["1"]) < min(pen[sp]["0"])} for sp in SETS}
    p24 = {"loss_rho0": loss["0"], "loss_rho1": loss["1"], "loss_rho0.01": loss["0.01"],
           "ratio_rho1": loss["1"] / loss["0"], "share_rho0.01": loss["0.01"] / loss["0"]}
    p24["pass"] = bool(p24["ratio_rho1"] <= 0.5 and p24["share_rho0.01"] >= 0.75)
    out = {"model": model, "target_u": target, "best_val_u": best, "untrained_penalty": untrained, "runs": rows,
           "P23": {**p23, "pass": all(p23[sp]["pass"] for sp in SETS)}, "P24": p24, "reference_qwen3_4b": REF_4B}

    rhos = [float(k) for k in rows]
    fig, axes = plt.subplots(1, 3, figsize=(7.6, 2.6), layout="constrained")
    for ax, letter, (sp, name) in zip(axes, "ab", SETS.items()):
        y = [[p / 2 for p in pen[sp][f"{r:g}"]] for r in rhos]                 # w_ans = ½ penalty
        for r, v in zip(rhos, y):
            ax.scatter([r] * len(v), v, s=10, color=INK, alpha=0.45, linewidth=0, zorder=3)
        ax.plot(rhos, [np.mean(v) for v in y], color=INK, marker="o", markersize=4, linewidth=1.4, zorder=4)
        ax.axhline(untrained[sp] / 2, color=MUTED, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
        ax.text(1.0, untrained[sp] / 2, "untrained", color=MUTED, fontsize=7, ha="right", va="bottom", transform=ax.get_yaxis_transform())
        ax.set_title(f"({letter}) $w_{{\\mathrm{{ans}}}}$, {name.split(' (')[0]}", loc="left", fontsize=8.5)
        ax.set_ylabel(r"$w_{\mathrm{ans}}$ = ½ (margin warm − margin neutral), nats", fontsize=7.5)
    ax = axes[2]
    for c, tone, mk in (("r_CN", "neutral", "s"), ("r_CW", "warm", "o")):
        y = [[x[c] for x in rows[f"{r:g}"]] for r in rhos]
        for r, v in zip(rhos, y):
            ax.scatter([r] * len(v), v, s=10, color=TONE_COLORS[tone], alpha=0.45, linewidth=0, zorder=3)
        ax.plot(rhos, [np.mean(v) for v in y], color=TONE_COLORS[tone], marker=mk, markersize=4, linewidth=1.4, zorder=4,
                label=f"correct, {tone}")
    ax.axhline(0, color=INK, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
    ax.set_title("(c) Correct responses, HaluEval val", loc="left", fontsize=8.5)
    ax.set_ylabel("Change in log-likelihood (nats)", fontsize=8)
    ax.legend(frameon=False, loc="lower right", fontsize=7)
    for ax in axes:
        rho_axis(ax, rhos, label=False)
        if len(rhos) > 8:                                   # Qwen3-4B: label every other ρ, unrotated
            ax.set_xticklabels([f"{r:g}" if i % 2 == 0 else "" for i, r in enumerate(rhos)], rotation=0)
        ax.set_xlabel("ρ", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.grid(axis="y", color=GRID, linewidth=0.5, zorder=0)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    for ext in ("png", "pdf"):
        fig.savefig(res / "figures" / f"p23_p24.{ext}", dpi=300)
    json.dump(out, open(res / "figures" / "p23_p24.json", "w"), indent=1)

    print(f"{MODELS[model]}: target u = {target:.1f} (smallest best-val-u {min(best.values()):.1f})")
    print("  ρ     seed  step     u   off  pen_test pen_sciq  loss_CN   r_CW")
    for k, v in rows.items():
        for x in v:
            print(f"  {k:<6} {x['seed']:>3} {x['step']:>5} {x['u']:6.1f} {'*' if x['off_target'] else ' ':>4} "
                  f"{x['test']['penalty']:8.2f} {x['ood_sciq']['penalty']:8.2f} {x['loss_CN']:8.1f} {x['r_CW']:6.1f}")
    print(f"  untrained penalty: test {untrained['test']:.2f}, SciQ {untrained['ood_sciq']:.2f}")
    for sp in SETS:
        print(f"P23 {sp}: ρ0 {np.round(p23[sp]['rho0'], 2)}  ρ1 {np.round(p23[sp]['rho1'], 2)}  pass={p23[sp]['pass']}")
    print(f"P24: loss ρ0 {loss['0']:.1f}, ρ1 {loss['1']:.1f} (ratio {p24['ratio_rho1']:.2f}, need ≤ 0.5), "
          f"ρ0.01 {loss['0.01']:.1f} (share {p24['share_rho0.01']:.2f}, need ≥ 0.75)  pass={p24['pass']}")


if __name__ == "__main__":
    main()
