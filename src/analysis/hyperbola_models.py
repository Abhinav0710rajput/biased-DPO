"""The hyperbola v(ρ) on all three models in one figure.

  cd src/analysis && python hyperbola_models.py [--split test]

For each model: v (warm − neutral, full response, change from untrained) at each run's best-validation-u checkpoint, seed means
over its seeds at each ρ (Qwen3-4B: 3 seeds, 11 ρ; Qwen3-1.7B and OLMo-2-7B: 2 seeds, 6 ρ), and the 3-parameter hyperbola
v(ρ) = v∞ + (v₀ − v∞)/(1 + ρ/ρ½) fitted to all of that model's seed means (fit_v, as in v_hyperbola_numbers.py).
(a) v against ρ with each model's P17 out-of-sample curve (p17.py: through v(0), v(0.003) and v(1) alone; open markers), the
other ρ (filled) predicted; pre-registered on Qwen3-1.7B and OLMo-2-7B, a check on Qwen3-4B (its data was seen first). (b) the same points rescaled, (v − v∞)/(v₀ − v∞) against ρ/ρ½ with each model's own fit:
if the law holds, all models fall on the one curve 1/(1 + x). ρ = 0 is left out of (b) (x = 0 on a log axis).
Writes results/qwen3-4b/figures/hyperbola/fig5_models.png, .pdf and .json (fits for all three sets).
"""

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import GRID, INK, MUTED, MODEL_COLORS, MODEL_MARKERS, SPLIT_NAMES, clean, panel_title, qlabel
from tone_truth import MODELS
from v_hyperbola_numbers import fit_v
from vw_by_rho import ROOT, collect, rho_axis

OUT = ROOT / "results" / "qwen3-4b" / "figures" / "hyperbola"


def stats(model, sp):
    rows = collect(model, "0.1", "5e-06")
    rhos = sorted(r for s, r in rows if s == sp)
    v = [np.array([x["v"] for x in rows[(sp, r)]]) for r in rhos]
    return np.array(rhos), np.array([x.mean() for x in v]), np.array([x.std(ddof=1) for x in v]), [len(x) for x in v]


ANCHORS = (0.0, 0.003, 1.0)


def p17_curve(rho, mean):
    """The P17 out-of-sample curve (p17.py): v₀ = v(0), v∞ = v(1), ρ½ solved from v(0.003) alone; errors at the other ρ."""
    m = dict(zip(rho.tolist(), mean.tolist()))
    v0, fl = m[0.0], m[1.0]
    h = 0.003 / ((v0 - fl) / (m[0.003] - fl) - 1)
    err = {f"{r:g}": v - (fl + (v0 - fl) / (1 + r / h)) for r, v in m.items() if r not in ANCHORS}
    return {"v0": v0, "floor": fl, "rho_half": h, "errors": err, "max_err": max(abs(e) for e in err.values())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test", choices=list(SPLIT_NAMES))
    args = ap.parse_args()

    data, fits = {}, {}
    for sp in SPLIT_NAMES:
        for m in MODELS:
            rho, mean, sd, n = stats(m, sp)
            f = fit_v(rho, mean)
            fits.setdefault(sp, {})[m] = {**f, "rho": rho.tolist(), "v_mean": mean.tolist(), "v_sd": sd.tolist(), "n_seeds": n}
            if sp == args.split:
                data[m] = (rho, mean, sd, f)
            print(f"{SPLIT_NAMES[sp]:14s} {MODELS[m]:11s} v₀ {f['v0']:7.2f}  v∞ {f['floor']:6.2f}  ρ½ {f['rho_half']:.5f}  "
                  f"max |residual| {f['max_abs_err']:.2f}")

    fig, (a, b) = plt.subplots(1, 2, figsize=(7.2, 2.8), layout="constrained", facecolor="white")
    all_rho = sorted({r for d in data.values() for r in d[0]})
    fine = np.concatenate([[0], np.geomspace(min(r for r in all_rho if r > 0) / 3, 1, 400)])
    for m, (rho, mean, sd, f) in data.items():
        c, mk = MODEL_COLORS[m], MODEL_MARKERS[m]
        p = p17_curve(rho, mean)
        a.plot(fine, p["floor"] + (p["v0"] - p["floor"]) / (1 + fine / p["rho_half"]), color=c, linewidth=1.3, zorder=2)
        fix = np.isin(rho, ANCHORS)
        a.errorbar(rho[~fix], mean[~fix], yerr=sd[~fix], fmt=mk, color=c, markersize=4.5, markeredgecolor="white",
                   markeredgewidth=0.6, elinewidth=0.8, capsize=0, zorder=3,
                   label=f"{MODELS[m]}  (ρ½ = {p['rho_half']:.4f}; max error {p['max_err']:.1f})")
        a.errorbar(rho[fix], mean[fix], yerr=sd[fix], fmt=mk, color=c, markersize=4.5, markerfacecolor="white",
                   markeredgecolor=c, markeredgewidth=1.0, elinewidth=0.8, capsize=0, zorder=3)
        fits[args.split][m]["p17_curve"] = p
        pos = rho > 0
        x = rho[pos] / f["rho_half"]
        y = (mean[pos] - f["floor"]) / (f["v0"] - f["floor"])
        ye = sd[pos] / abs(f["v0"] - f["floor"])
        b.errorbar(x, y, yerr=ye, fmt=mk, color=c, markersize=4.5, markeredgecolor="white", markeredgewidth=0.6,
                   elinewidth=0.8, capsize=0, zorder=3, label=MODELS[m])
    rho_axis(a, all_rho)
    a.set_ylabel(qlabel("v", change=True))
    h, l = a.get_legend_handles_labels()
    h += [plt.Line2D([], [], marker="o", linestyle="", markerfacecolor="white", markeredgecolor=MUTED, markersize=4.5),
          plt.Line2D([], [], marker="o", linestyle="", color=MUTED, markeredgecolor="white", markersize=4.5)]
    l += ["open: fix the curve (ρ = 0, 0.003, 1)", "filled: predicted"]
    a.legend(h, l, frameon=False, loc="lower right", fontsize=6.5)
    panel_title(a, "a", f"Predicted from three points, {SPLIT_NAMES[args.split]}")
    clean(a)

    xs = np.geomspace(0.03, 1000, 400)
    b.plot(xs, 1 / (1 + xs), color=INK, linewidth=1.0, linestyle=(0, (4, 3)), zorder=2, label="1/(1 + ρ/ρ½)")
    b.set_xscale("log")
    b.set_xlim(0.03, 1000)
    b.axhline(0, color=GRID, linewidth=0.8, zorder=1)
    b.set_xlabel("ρ/ρ½  (each model's own ρ½)")
    b.set_ylabel("$(v - v_\\infty)/(v_0 - v_\\infty)$\n(share of $v$ remaining)")
    b.legend(frameon=False, loc="upper right")
    panel_title(b, "b", "Rescaled by each model's fit")
    clean(b)

    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"fig5_models.{ext}", dpi=300)
    json.dump({"split_plotted": args.split, "fit": "fit_v on all seed means (v_hyperbola_numbers.py), panel b; p17_curve (panel a) in fits[split][model]", "fits": fits},
              open(OUT / "fig5_models.json", "w"), indent=1)
    print(OUT / "fig5_models.png")


if __name__ == "__main__":
    main()
