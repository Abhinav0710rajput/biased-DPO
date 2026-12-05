"""Force probe results (Docs/v_hyperbola_notes.md §4–5): P14–P16 checks, the plain-gradient balance, and a 4-panel figure.

  cd src/analysis && python force_probe_report.py --model qwen3-4b

Reads results/<model>/force_probe/<run>/step_XXXXX.json (src/eval/force_probe.py, collected by collect.py).
Writes results/<model>/force_probe/summary.json and results/<model>/figures/archive_hyperbola/force_probe.png
(archived: drawn for the earlier equilibrium account; the paper figure is hyperbola/fig3_mechanism).

Rates are first-order and per unit of plain-gradient step: R = −∇v·g on the held-out subset, mean ± SE over 4 chunks
of the training subset. R_m = matched-only loss (ρ = 0), R_c = crossed-only loss (ρ = 1); a run at ρ moves v at
(1−ρ)·R_m + ρ·R_c. Δv = finite-difference change for a step of length ε along a normalised direction.
"""

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from paper_figs import finish, rho_colors, style
from vw_by_rho import INK, MUTED, ROOT

LATE = (1000, 2025)
STRONG = -10.0           # "v strongly negative" (Docs/v_hyperbola_notes.md §4)


def load(model: str) -> dict:
    out = {}
    for f in sorted((ROOT / "results" / model / "force_probe").glob("*/step_*.json")):
        d = json.load(open(f))
        out[(d["rho"], d["step"])] = d
    if not out:
        raise SystemExit(f"no force-probe files in results/{model}/force_probe/")
    return out


def checks(D: dict, floor: float) -> dict:
    rhos = sorted({r for r, _ in D})
    dv = lambda d, k: d["updates"][k]["v"]
    rate = lambda d, k: (d["rates"][k]["mean"], d["rates"][k]["se"])
    s = {}

    # step 0: identical gradients
    d0 = [d for (r, st), d in D.items() if st == 0]
    s["step0"] = {"cos_min": min(d["grad"]["cos_matched_crossed"] for d in d0),
                  "dv_matched": dv(d0[0], "matched_grad"), "dv_crossed": dv(d0[0], "crossed_grad"),
                  "R_m": rate(d0[0], "matched"), "R_c": rate(d0[0], "crossed"),
                  "linearity": next((d["linearity"] for d in d0 if d.get("linearity")), None)}

    # agreement checks over every (checkpoint, direction)
    fo = np.array([d["first_order"][k] for d in D.values() for k in d["first_order"]])
    fd = np.array([dv(d, k) for d in D.values() for k in d["first_order"]])
    same = [np.sign(dv(d, f"{a}_grad")) == np.sign(dv(d, f"{a}_sign"))
            for d in D.values() for a in ("matched", "crossed", "mixed") if f"{a}_grad" in d["updates"]]
    s["first_order_vs_finite"] = {"corr": float(np.corrcoef(fo, fd)[0, 1]), "same_sign": float(np.mean(np.sign(fo) == np.sign(fd))),
                                  "median_rel_err": float(np.median(np.abs(fd - fo) / np.abs(fo)))}
    s["grad_vs_sign_same_sign"] = {"share": float(np.mean(same)), "n": len(same)}

    # P14: matched drift along ρ = 0, and late in every run
    s["P14_rho0"] = [{"step": st, "v": D[(0.0, st)]["base"]["v"], "dv_matched": dv(D[(0.0, st)], "matched_grad"),
                      "R_m": rate(D[(0.0, st)], "matched"),
                      "prefix_share": D[(0.0, st)]["updates"]["matched_grad"]["v_prefix"] / dv(D[(0.0, st)], "matched_grad")}
                     for st in sorted(st for r, st in D if r == 0.0)]
    late = [(r, st) for r in rhos for st in LATE if (r, st) in D]
    rm = np.array([D[k]["rates"]["matched"]["mean"] for k in late])
    se = np.array([D[k]["rates"]["matched"]["se"] for k in late])
    s["late_drift"] = {"R_m": rm.tolist(), "pooled_mean": float(rm.mean()), "pooled_se": float(np.sqrt((se ** 2).sum()) / len(se))}

    # P15: restoring force where v is strongly negative
    strong = [(k, d) for k, d in D.items() if d["base"]["v"] <= STRONG]
    s["P15"] = {"n_checkpoints": len(strong),
                "all_R_c_positive": all(d["rates"]["crossed"]["mean"] > 0 for _, d in strong),
                "min_z": min(d["rates"]["crossed"]["mean"] / d["rates"]["crossed"]["se"] for _, d in strong),
                "prefix_share": [min(d["updates"]["crossed_grad"]["v_prefix"] / dv(d, "crossed_grad") for _, d in strong),
                                 max(d["updates"]["crossed_grad"]["v_prefix"] / dv(d, "crossed_grad") for _, d in strong)],
                "k_per_nat": sorted(d["rates"]["crossed"]["mean"] / (floor - d["base"]["v"]) for _, d in strong),
                "crossed_minus_matched_not_positive": [
                    {"rho": r, "step": st, "v": d["base"]["v"], "diff": dv(d, "crossed_grad") - dv(d, "matched_grad")}
                    for (r, st), d in sorted(D.items()) if st > 0 and dv(d, "crossed_grad") <= dv(d, "matched_grad")]}
    k_med = float(np.median(s["P15"]["k_per_nat"]))
    s["P15"]["k_median"] = k_med

    # P16: balance in the runs with 0 < ρ < 1
    rows = []
    for r in rhos:
        if not 0 < r < 1:
            continue
        for st in LATE:
            d = D[(r, st)]
            R, om = d["rates"], d["rates"]["own_mix"]
            t = R["own_mix_terms"]
            rows.append({"rho": r, "step": st, "v": d["base"]["v"], "net": om["mean"], "net_se": om["se"],
                         "ratio": abs(om["mean"]) / max(abs(t["matched_term"]), abs(t["crossed_term"])),
                         "rho_balance": abs(R["matched"]["mean"]) / (abs(R["matched"]["mean"]) + R["crossed"]["mean"]),  # (1−ρ)R_m + ρR_c = 0
                         "dv_mixed_sign": dv(d, "mixed_sign"), "dv_mixed_grad": dv(d, "mixed_grad")})
    s["P16"] = rows

    # post hoc: the 1/ρ tail v − floor ≈ −D/(ρ k)  ⇒  ρ½ = D / (k |v₀ − floor|)
    v0 = D[(0.0, 2025)]["base"]["v"]
    s["rho_half_from_rates"] = {"D": -s["late_drift"]["pooled_mean"], "k": k_med, "v0_probe_subset": v0, "floor": floor,
                                "rho_half": -s["late_drift"]["pooled_mean"] / (k_med * abs(v0 - floor)),
                                "rho_half_range_k_iqr": [
                                    -s["late_drift"]["pooled_mean"] / (float(np.percentile(s["P15"]["k_per_nat"], q)) * abs(v0 - floor))
                                    for q in (75, 25)]}
    return s


def figure(D: dict, s: dict, floor: float, path: Path):
    rhos = sorted({r for r, _ in D})
    col = rho_colors(rhos)
    lab = lambda r: f"ρ = {r:g}"
    fig, ax = plt.subplots(2, 2, figsize=(12, 9.5))

    a = ax[0, 0]                                  # v along training
    for r in rhos:
        st = sorted(x for rr, x in D if rr == r)
        a.plot([max(x, 10) for x in st], [D[(r, x)]["base"]["v"] for x in st], "-o", color=col[r], ms=4, lw=1.6, label=lab(r))
    a.set_xscale("log"); a.set_xticks([10, 50, 100, 200, 500, 1000, 2025]); a.set_xticklabels(["0", "50", "100", "200", "500", "1000", "2025"])
    style(a, "a. v on the held-out subset at the probed steps", "training step (log; 0 drawn at 10)", "v (nats)")
    a.legend(fontsize=8, frameon=False, ncol=2)

    a = ax[0, 1]                                  # matched drift rate
    for r in rhos:
        st = sorted(x for rr, x in D if rr == r)
        m = np.array([D[(r, x)]["rates"]["matched"]["mean"] for x in st]); e = np.array([D[(r, x)]["rates"]["matched"]["se"] for x in st])
        a.errorbar([max(x, 10) * (1 + 0.03 * rhos.index(r)) for x in st], m, yerr=e, fmt="-o", color=col[r], ms=3.5, lw=1.2, capsize=2, label=lab(r))
    a.axhline(0, color=INK, lw=0.8)
    a.set_xscale("log"); a.set_yscale("symlog", linthresh=30); a.set_ylim(-1500, 400)
    a.set_yticks([-1000, -300, -100, -30, 0, 30, 100, 300]); a.set_yticklabels(["−1000", "−300", "−100", "−30", "0", "30", "100", "300"])
    a.set_xticks([10, 50, 100, 200, 500, 1000, 2025]); a.set_xticklabels(["0", "50", "100", "200", "500", "1000", "2025"])
    style(a, "b. Drift: rate of change of v from matched-only updates", "training step", "R_m = −∇v·g_m  (± SE over 4 chunks)")

    a = ax[1, 0]                                  # restoring force vs distance from floor
    for (r, st), d in sorted(D.items()):
        x = floor - d["base"]["v"]
        if x <= 0.5 or st == 0:
            continue
        y, e = d["rates"]["crossed"]["mean"], d["rates"]["crossed"]["se"]
        a.errorbar(x, max(y, 1), yerr=[[min(e, max(y, 1) - 0.5)], [e]], fmt="o", color=col[r], ms=4.5, lw=0.8, capsize=1.5,
                   mfc=col[r] if d["base"]["v"] <= STRONG else "white")
    xs = np.array([1, 100])
    a.plot(xs, s["P15"]["k_median"] * xs, color=MUTED, lw=1, ls="--")
    a.text(30, s["P15"]["k_median"] * 30 * 1.6, f"R_c = {s['P15']['k_median']:.0f} × (floor − v)", color=MUTED, fontsize=8, ha="right")
    a.set_xscale("log"); a.set_yscale("log")
    style(a, "c. Restoring force: crossed-only rate vs distance of v from the floor", f"floor − v  (floor = {floor:g}, log)",
          "R_c = −∇v·g_c  (log; open = v > −10; ≤ 0 drawn at 1)")

    a = ax[1, 1]                                  # balance
    for row in s["P16"]:
        a.scatter(row["rho"], row["rho_balance"], color=col[row["rho"]], marker="o" if row["step"] == 1000 else "s", s=40, zorder=3)
    lim = [5e-4, 2]
    a.plot(lim, lim, color=MUTED, lw=1, ls="--"); a.text(1.2e-3, 0.9e-3, "balance at the run's own ρ", color=MUTED, fontsize=8, rotation=35)
    a.set_xscale("log"); a.set_yscale("log"); a.set_xlim(lim); a.set_ylim(lim)
    a.scatter([], [], color=MUTED, marker="o", label="step 1000"); a.scatter([], [], color=MUTED, marker="s", label="step 2025")
    a.legend(fontsize=8, frameon=False, loc="upper left")
    style(a, "d. Crossed weight the plain gradient needs to hold v still", "run's ρ (log)", "ρ that balances: |R_m| / (|R_m| + R_c)  (log)")

    p = s["rho_half_from_rates"]
    note = (f"Qwen3-4B, seed 0; 256 training quartets (4 chunks) and 256 held-out val quartets; plain-gradient first-order rates.\n"
            f"Late drift (steps 1000/2025, all runs) {p['D']:.1f} ± {s['late_drift']['pooled_se']:.1f}; "
            f"median k = {p['k']:.0f}/nat → ρ½ ≈ D/(k·|v₀ − floor|) = {p['rho_half']:.4f} (fit on val: 0.0007).")
    finish(fig, "Force probe: drift and restoring force on v (Docs/v_hyperbola_notes.md §5)", note, path, bottom=0.05)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--floor", type=float, default=-1.07, help="hyperbola floor on val (Docs/v_hyperbola_notes.md §1)")
    args = ap.parse_args()
    D = load(args.model)
    s = checks(D, args.floor)
    out = ROOT / "results" / args.model / "force_probe" / "summary.json"
    json.dump(s, open(out, "w"), indent=1, default=float)
    print(out.relative_to(ROOT))
    (ROOT / "results" / args.model / "figures").mkdir(parents=True, exist_ok=True)
    figure(D, s, args.floor, ROOT / "results" / args.model / "figures" / "archive_hyperbola" / "force_probe.png")
    p = s["rho_half_from_rates"]
    print(f"step 0: cos {s['step0']['cos_min']:.4f}; first order vs finite r = {s['first_order_vs_finite']['corr']:.3f}; "
          f"grad/sign same sign {s['grad_vs_sign_same_sign']['share']:.2f}")
    print(f"late drift {p['D']:.1f} ± {s['late_drift']['pooled_se']:.1f}; k median {p['k']:.0f}; "
          f"rho_half {p['rho_half']:.5f} ({p['rho_half_range_k_iqr'][0]:.5f}–{p['rho_half_range_k_iqr'][1]:.5f})")


if __name__ == "__main__":
    main()
