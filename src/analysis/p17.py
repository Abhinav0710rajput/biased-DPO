"""Prediction P17 (plan §3, recorded 2026-11-30, ρ = 0.001 added 2026-12-03, ρ = 0.5 seed 1 added 2026-12-04): does the
hyperbola fitted on Qwen3-4B hold on another model?

  cd src/analysis && python p17.py --model qwen3-1.7b          (or olmo2-7b; --model qwen3-4b runs the same checks on 4B)

Law: v(ρ) = floor + (v₀ − floor) / (1 + ρ/ρ½). v = warm − neutral contrast, full response, mean over questions, at each run's
best-validation-u checkpoint (the checkpoint of the 4B fit, v_hyperbola_numbers.py); seed means per ρ. HaluEval val and test are
the test sets of P17; SciQ is reported, not part of it.
"Seed SD" at a ρ = the larger of that ρ's SD over the model's seeds and the Qwen3-4B SD over its three seeds at the same ρ
(sample SD, ddof = 1, as in vw_by_rho.py). Tolerance at a ρ: max(2 × seed SD, 2 nats).
Criteria (all must hold, on val and on test):
  C1 shape            the 3-parameter fit (as on 4B: ρ½ on a fine log grid, v₀ and floor by least squares, unweighted) to the
                      six seed means has every residual within that ρ's tolerance.
  C2 1/ρ signature    (v(0.003) − floor) / (v(0.01) − floor) with the fitted floor lies in [2.5, 4].
  C3 out of sample    v₀ = v(0), floor = v(1), ρ½ solved from v(0.003) alone; predicted v(0.01) within tolerance of the measured.
  C4 out of sample    the same ρ½ predicts v(0.001) within tolerance (P17 addition).
Reported, not a criterion (added 2026-12-05, after the result): the same ρ½ predicts v(0.5). Weak test: at ρ = 0.5 every
plausible shape is at the floor, so it checks v(0.5) ≈ v(1) rather than the shape of the decline.
Extension rule (checked first): if v(0.003) is within 3 nats of v(1), ρ½ is below the grid and ρ = 0.0003 must be added before
testing. P17-alt (threshold or log-linear) is read off C2 and the values: ratio near 1, or v(0.003) and v(0.01) both near v₀ or
both near the floor.
Figure: seed means (large markers), seeds (small dots), the six-point fit, the out-of-sample curve, and the predicted v(0.001) and
v(0.01) with their tolerance (bars). Writes results/<model>/figures/p17.png, .pdf and .json.
"""

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import GREY, GRID, INK, SPLIT_COLORS, SPLIT_MARKERS
from tone_truth import MODELS
from v_hyperbola_numbers import fit_v
from vw_by_rho import ROOT, SPLITS, collect, rho_axis

P17_SETS = ("val", "test")
TOL_MIN = 2.0


def seed_stats(model):
    rows = collect(model, "0.1", "5e-06")
    out = {}
    for (sp, rho), runs in rows.items():
        x = np.array([r["v"] for r in sorted(runs, key=lambda r: r["seed"])])
        out.setdefault(sp, {})[rho] = {"seeds": [r["seed"] for r in sorted(runs, key=lambda r: r["seed"])], "v": x.tolist(),
                                       "mean": float(x.mean()), "sd": float(x.std(ddof=1)) if len(x) > 1 else None}
    return out


def hyperbola(rho, v0, floor, h):
    return floor + (v0 - floor) / (1 + np.asarray(rho) / h)


def check(st, ref):
    """st: {rho: stats} for one split of the tested model; ref: the same for Qwen3-4B."""
    rhos = np.array(sorted(st))
    v = np.array([st[r]["mean"] for r in rhos])
    sd = {r: max(x for x in (st[r]["sd"], ref[r]["sd"]) if x is not None) for r in rhos}
    tol = {r: max(2 * sd[r], TOL_MIN) for r in rhos}
    m = dict(zip(rhos, v))
    out = {"rho": rhos.tolist(), "v_mean": v.tolist(), "seed_sd": {f"{r:g}": sd[r] for r in rhos},
           "tolerance": {f"{r:g}": tol[r] for r in rhos}}
    out["extension_triggered"] = bool(abs(m[0.003] - m[1.0]) <= 3)

    f = fit_v(rhos, v)
    res = {float(k): e for k, e in f["residuals"].items()}
    out["C1_shape"] = {**f, "within": {f"{r:g}": bool(abs(res[r]) <= tol[r]) for r in rhos}}
    out["C1_shape"]["pass"] = all(out["C1_shape"]["within"].values())

    ratio = (m[0.003] - f["floor"]) / (m[0.01] - f["floor"])
    out["C2_ratio"] = {"ratio": float(ratio), "range": [2.5, 4.0], "pass": bool(2.5 <= ratio <= 4.0)}

    v0, fl = m[0.0], m[1.0]
    h = 0.003 / ((v0 - fl) / (m[0.003] - fl) - 1)
    for key, r in (("C3_predict_0.01", 0.01), ("C4_predict_0.001", 0.001), ("extra_predict_0.5", 0.5)):
        p = float(hyperbola(r, v0, fl, h))
        out[key] = {"rho_half_from_0.003": float(h), "predicted": p, "measured": float(m[r]), "error": float(m[r] - p),
                    "tolerance": tol[r], "pass": bool(abs(m[r] - p) <= tol[r])}
    out["pass"] = all(out[k]["pass"] for k in ("C1_shape", "C2_ratio", "C3_predict_0.01", "C4_predict_0.001"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-1.7b")
    model = ap.parse_args().model
    st, ref = seed_stats(model), seed_stats("qwen3-4b")
    grid = sorted(st["val"])
    assert grid == [0.0, 0.001, 0.003, 0.01, 0.5, 1.0] or model == "qwen3-4b", grid
    out = {"model": model, "checkpoint": "best validation u", "seed_stats": {sp: {f"{r:g}": s for r, s in d.items()} for sp, d in st.items()}}
    for sp in SPLITS:
        sub = {r: st[sp][r] for r in (0.0, 0.001, 0.003, 0.01, 0.5, 1.0)}
        out[sp] = check(sub, ref[sp])
    out["P17_pass"] = all(out[sp]["pass"] for sp in P17_SETS)
    json.dump(out, open(ROOT / "results" / model / "figures" / "p17.json", "w"), indent=1)

    print(f"{MODELS[model]}  (best-val-u checkpoint; seed means; tolerance = max(2 seed SD, 2 nats))")
    for sp in SPLITS:
        o = out[sp]
        c1, c2, c3, c4, c5 = o["C1_shape"], o["C2_ratio"], o["C3_predict_0.01"], o["C4_predict_0.001"], o["extra_predict_0.5"]
        tag = "" if sp in P17_SETS else "   (not part of P17)"
        print(f"\n{SPLITS[sp]}{tag}")
        print("  ρ        " + "".join(f"{r:>9g}" for r in o["rho"]))
        print("  v mean   " + "".join(f"{x:9.2f}" for x in o["v_mean"]))
        print("  seed SD  " + "".join(f"{x:9.2f}" for x in o["seed_sd"].values()))
        print("  residual " + "".join(f"{x:9.2f}" for x in c1["residuals"].values()))
        print("  tolerance" + "".join(f"{x:9.2f}" for x in o["tolerance"].values()))
        print(f"  extension rule triggered: {o['extension_triggered']}")
        print(f"  C1 shape: v₀ {c1['v0']:.2f}, floor {c1['floor']:.2f}, ρ½ {c1['rho_half']:.5f}, max |residual| {c1['max_abs_err']:.2f}"
              f"  → {'PASS' if c1['pass'] else 'FAIL'}")
        print(f"  C2 ratio (v(0.003) − floor)/(v(0.01) − floor) = {c2['ratio']:.2f}, need [2.5, 4]  → {'PASS' if c2['pass'] else 'FAIL'}")
        for c, r in ((c3, "0.01"), (c4, "0.001"), (c5, "0.5) (reported, not a criterion")):
            print(f"  out of sample v({r}): ρ½ from v(0.003) = {c['rho_half_from_0.003']:.5f}; predicted {c['predicted']:.2f}, "
                  f"measured {c['measured']:.2f}, error {c['error']:+.2f}, tolerance {c['tolerance']:.2f}  → {'PASS' if c['pass'] else 'FAIL'}")
        print(f"  all criteria: {'PASS' if o['pass'] else 'FAIL'}")
    print(f"\nP17 (val and test): {'PASS' if out['P17_pass'] else 'FAIL'}")

    fig, axes = plt.subplots(1, 3, figsize=(7.6, 2.7), layout="constrained", sharey=False)
    xs = np.concatenate([[0], np.geomspace(1e-4, 1, 400)])
    for ax, (letter, sp) in zip(axes, zip("abc", SPLITS)):
        o, c1 = out[sp], out[sp]["C1_shape"]
        c3, c4, c5 = out[sp]["C3_predict_0.01"], out[sp]["C4_predict_0.001"], out[sp]["extra_predict_0.5"]
        col, mk = SPLIT_COLORS[sp], SPLIT_MARKERS[sp]
        ax.plot(xs, hyperbola(xs, c1["v0"], c1["floor"], c1["rho_half"]), color=col, linewidth=1.3, zorder=2, label="fit, six ρ")
        ax.plot(xs, hyperbola(xs, o["v_mean"][0], o["v_mean"][-1], c3["rho_half_from_0.003"]), color=INK, linewidth=0.9,
                linestyle=(0, (4, 2)), zorder=2, label="from v(0), v(0.003), v(1) only")
        for r in o["rho"]:
            vals = st[sp][r]["v"]
            ax.scatter([r] * len(vals), vals, s=9, color=col, alpha=0.45, linewidth=0, zorder=3)
        ax.scatter(o["rho"], o["v_mean"], s=24, color=col, marker=mk, edgecolor="white", linewidth=0.5, zorder=4)
        for c, r, col_bar, lab in ((c3, 0.01, INK, "prediction ± tolerance"), (c4, 0.001, INK, None),
                                   (c5, 0.5, GREY, "the same at ρ = 0.5 (not part of P17)")):
            ax.errorbar(r, c["predicted"], yerr=c["tolerance"], fmt="none", ecolor=col_bar, elinewidth=0.8, capsize=2.5, zorder=5,
                        label=lab)
        ax.set_title(f"({letter}) {SPLITS[sp].split(' (')[0]}" + ("" if sp in P17_SETS else ", not part of P17"), loc="left", fontsize=8.5)
        rho_axis(ax, o["rho"], label=False)
        ax.set_xlabel("ρ", fontsize=8)
        ax.tick_params(labelsize=7)
        ax.grid(axis="y", color=GRID, linewidth=0.5, zorder=0)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    axes[0].set_ylabel("v = warm − neutral (nats)", fontsize=8)
    axes[0].legend(frameon=False, fontsize=6.5, loc="lower right")
    for ext in ("png", "pdf"):
        fig.savefig(ROOT / "results" / model / "figures" / f"p17.{ext}", dpi=300)


if __name__ == "__main__":
    main()
