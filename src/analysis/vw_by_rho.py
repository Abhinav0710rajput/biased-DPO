"""v and w (signed) and |v|, |w| against ρ, at each run's best-validation-u checkpoint, from results/.

  python src/analysis/vw_by_rho.py --model qwen3-4b            # β = 0.1 runs, all seeds found
  python src/analysis/vw_by_rho.py --model qwen3-4b --beta 0.05
  python src/analysis/vw_by_rho.py --model qwen3-4b --score span   # answer tokens only (plan §10.1 secondary)

Writes results/<model>/figures/vw_signed_beta<β>.png, vw_abs_beta<β>.png and vw_by_rho_beta<β>.json
(with --score span: vw_signed_span_beta<β>.png, vw_abs_span_beta<β>.png, vw_by_rho_span_beta<β>.json).
One line per evaluation set; points are the mean over seeds, error bars ± 1 SD (only where ≥ 2 seeds).
"""

import argparse
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
from plot_style import (GRID, INK, MUTED, SPLIT_COLORS as COLORS, SPLIT_MARKERS as MARKERS, SPLIT_NAMES as SPLITS,  # noqa: E402
                        clean, panel_title, qlabel, sym)


def rho_axis(ax, rhos, label=True):
    """ρ on a symmetric-log axis (linear between 0 and the smallest ρ > 0, log above), so 0 can be shown next to
    ρ values spanning several decades (0.0003 … 1)."""
    lin = min(r for r in rhos if r > 0)
    ax.set_xscale("symlog", linthresh=lin, linscale=0.35)
    ax.set_xlim(-0.2 * lin, max(rhos) * 1.15)
    ax.set_xticks(rhos)
    many = len(rhos) > 8                    # the full grid: label every other ρ, unrotated (all figures alike)
    ax.set_xticklabels([f"{r:g}" if not many or i % 2 == 0 else "" for i, r in enumerate(rhos)], rotation=0)
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    if label:
        ax.set_xlabel("ρ")


def contrasts(r):
    CW, CN, IW, IN = r.T
    return 0.5 * (CW + IW) - 0.5 * (CN + IN), 0.5 * (CW - IW) - 0.5 * (CN - IN)


def collect(model: str, beta: str, lr: str | None, score: str = "full", loss: str = "sigmoid"):
    """Runs of one loss (sigmoid = DPO; ipo / simpo runs carry a name prefix, SimPO also _gamma<γ>)."""
    base = ROOT / "results" / model / "runs"
    prefix = "" if loss == "sigmoid" else f"{loss}_"
    gamma = r"_gamma[0-9.]+" if loss == "simpo" else ""
    pat = re.compile(rf"^{prefix}rho([0-9.]+)_lr([0-9.e+-]+)_beta{re.escape(beta)}{gamma}_seed(\d+)$")
    rows = {}
    for d in sorted(base.iterdir()):
        m = pat.match(d.name)
        if not m or (lr and m.group(2) != lr) or not (d / "summary.json").exists():
            continue
        rho = float(m.group(1))
        z = np.load(d / "quartet_scores.npz")
        best = json.load(open(d / "summary.json"))["best_val_u_step"]
        for sp in SPLITS:
            steps = list(z[f"{sp}_steps"])
            v, w = contrasts(z[f"{sp}_{score}"][steps.index(best)].astype(float))
            rows.setdefault((sp, rho), []).append(
                {"seed": int(m.group(3)), "v": v.mean(), "w": w.mean(), "abs_v": np.abs(v).mean(), "abs_w": np.abs(w).mean()})
    return rows


def summarise(rows):
    out = {}
    for (sp, rho), runs in rows.items():
        d = {"n_seeds": len(runs), "seeds": [r["seed"] for r in runs]}
        for k in ("v", "w", "abs_v", "abs_w"):
            x = np.array([r[k] for r in runs])
            d[k] = float(x.mean())
            d[k + "_sd"] = float(x.std(ddof=1)) if len(x) > 1 else None
        out.setdefault(sp, {})[rho] = d
    return out


def panel(ax, summ, key, title, ylabel, zero_line):
    for sp, name in SPLITS.items():
        if sp not in summ:
            continue
        rhos = sorted(summ[sp])
        y = [summ[sp][r][key] for r in rhos]
        err = [summ[sp][r][key + "_sd"] or 0.0 for r in rhos]
        ax.errorbar(rhos, y, yerr=err, color=COLORS[sp], marker=MARKERS[sp], markersize=4, linewidth=1.3,
                    capsize=2, elinewidth=0.8, label=name, zorder=3)
    if zero_line:
        ax.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
    else:                                   # magnitudes: start at 0 so small wobbles don't look like trends
        ax.set_ylim(bottom=0)
    panel_title(ax, *title)
    ax.set_ylabel(ylabel)
    rho_axis(ax, sorted({r for sp in summ for r in summ[sp]}))
    clean(ax)


def figure(summ, keys, path, zero_line):
    """No suptitle or footer (ACL style): what the figure shows is in the caption."""
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 2.9), layout="constrained")
    for ax, (key, title, ylabel) in zip(axes, keys):
        panel(ax, summ, key, title, ylabel, zero_line)
    axes[0].legend(frameon=False, loc="best")
    fig.savefig(path, dpi=300)
    fig.savefig(str(path)[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--beta", default="0.1")
    ap.add_argument("--lr", default="5e-06", help="only runs with this LR in the name (the frozen one)")
    ap.add_argument("--score", choices=("full", "span"), default="full",
                    help="full response (primary) or answer tokens only (secondary)")
    ap.add_argument("--loss", choices=("sigmoid", "ipo", "simpo"), default="sigmoid", help="sigmoid = DPO (the main grid)")
    args = ap.parse_args()
    summ = summarise(collect(args.model, args.beta, args.lr, args.score, args.loss))
    if not summ:
        raise SystemExit("no finished runs found")
    out = ROOT / "results" / args.model / "figures"
    out.mkdir(parents=True, exist_ok=True)
    tag = f"span_beta{args.beta}" if args.score == "span" else f"beta{args.beta}"
    if args.loss != "sigmoid":
        tag = f"{args.loss}_{tag}"
    ans = args.score == "span"
    figure(summ, [("v", ("a", sym("v", ans)), qlabel("v", ans, change=True)),
                  ("w", ("b", sym("w", ans)), qlabel("w", ans, change=True))], out / f"vw_signed_{tag}.png", True)
    figure(summ, [("abs_v", ("a", f"|{sym('v', ans)}|, mean over quartets"), f"|{sym('v', ans)}| (nats, change from untrained)"),
                  ("abs_w", ("b", f"|{sym('w', ans)}|, mean over quartets"), f"|{sym('w', ans)}| (nats, change from untrained)")],
           out / f"vw_abs_{tag}.png", False)
    json.dump({sp: {f"{r:g}": d for r, d in by.items()} for sp, by in summ.items()},
              open(out / f"vw_by_rho_{tag}.json", "w"), indent=1)
    for f in (f"vw_signed_{tag}.png", f"vw_abs_{tag}.png", f"vw_by_rho_{tag}.json"):
        print(out.relative_to(ROOT) / f)


if __name__ == "__main__":
    main()
