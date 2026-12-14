"""Follow-up to the force probe (Docs/v_hyperbola_notes.md §6–7): scores P18–P20 and the post hoc checks that followed.

  cd src/analysis && python followup_report.py --model qwen3-4b

  P18  larger probe (force_probe_n1024/): net rate (1−ρ)R_m + ρR_c at steps 1000/2025, pooled; late matched drift
  P19  continuation from step 500 (continuation/): Δv and u in the Adam arm vs the plain-gradient-projection arm
  P20  Adam-scaled rates at step 500 (continuation/*_scaled.json)
  post hoc  (a) shape of the restoring force: log R_c against log(floor − v), both probes, steps ≥ 100
            (b) ρ½ fitted at intermediate steps, against the cumulative learning rate τ (in peak-LR steps)
Writes results/<model>/figures/followup_beta0.1.json and figures/archive_hyperbola/followup.png (working figure; the paper versions
are hyperbola_figs.py figures 3, 4 and A3).
"""

import argparse
import glob
import json
import re

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from paper_figs import finish, rho_colors, style
from v_hyperbola_numbers import fit_v
from vw_by_rho import INK, MUTED, ROOT
from plot_style import BLUE, ORANGE  # noqa: E402

FLOOR = -1.07          # val floor of the final-checkpoint fit


def probe(res, tag):
    out = {}
    for f in glob.glob(str(res / f"force_probe{tag}" / "*" / "step_*.json")):
        d = json.load(open(f))
        out[(d["rho"], d["step"])] = d
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    out = {}

    # ---------------- P18
    big, small = probe(res, "_n1024"), probe(res, "")
    late = [k for k in sorted(big) if k[1] in (1000, 2025)]
    net = np.array([big[k]["rates"]["own_mix"]["mean"] for k in late])
    se = np.array([big[k]["rates"]["own_mix"]["se"] for k in late])
    rm = np.array([big[k]["rates"]["matched"]["mean"] for k in late])
    rmse = np.array([big[k]["rates"]["matched"]["se"] for k in late])
    bal = [abs(big[k]["rates"]["matched"]["mean"]) / (abs(big[k]["rates"]["matched"]["mean"]) + big[k]["rates"]["crossed"]["mean"])
           for k in late]
    out["P18"] = {
        "rows": [{"rho": k[0], "step": k[1], "v": big[k]["base"]["v"],
                  "R_m": big[k]["rates"]["matched"]["mean"], "R_m_se": big[k]["rates"]["matched"]["se"],
                  "R_m_small_probe": small[k]["rates"]["matched"]["mean"] if k in small else None,
                  "R_c": big[k]["rates"]["crossed"]["mean"], "R_c_se": big[k]["rates"]["crossed"]["se"],
                  "net": big[k]["rates"]["own_mix"]["mean"], "net_se": big[k]["rates"]["own_mix"]["se"]}
                 for k in sorted(big)],
        "pooled_net": float(net.mean()), "pooled_net_se": float(np.sqrt((se ** 2).sum()) / len(se)),
        "late_matched_drift": float(rm.mean()), "late_matched_drift_se": float(np.sqrt((rmse ** 2).sum()) / len(rmse)),
        "balancing_rho_above_run_rho": int(sum(b > k[0] for b, k in zip(bal, late))), "n": len(late)}
    p = out["P18"]
    print(f"P18: pooled late net {p['pooled_net']:+.1f} ± {p['pooled_net_se']:.1f}; late matched drift "
          f"{p['late_matched_drift']:+.1f} ± {p['late_matched_drift_se']:.1f}; balancing ρ > run ρ at "
          f"{p['balancing_rho_above_run_rho']}/{p['n']}")

    # ---------------- P19 and P20
    out["P19"], out["P20"] = {}, {}
    for d in sorted(glob.glob(str(res / "continuation" / "*"))):
        run = d.split("/")[-1]
        a, pj = (json.load(open(f"{d}/from00500_{x}.json")) for x in ("adam", "proj"))
        s = json.load(open(f"{d}/from00500_scaled.json"))
        dv = lambda e: e[-1]["v"] - e[0]["v"]
        out["P19"][run] = {"dv_original": dv(a["original_val"]), "dv_adam": dv(a["val"]), "dv_proj": dv(pj["val"]),
                           "u_adam_end": a["val"][-1]["u"], "u_proj_end": pj["val"][-1]["u"],
                           "u_start": a["val"][0]["u"], "cos_adam_grad_mean": float(np.mean([t["cos_adam_grad"] for t in a["train"]])),
                           "val_adam": a["val"], "val_proj": pj["val"], "val_original": a["original_val"]}
        out["P20"][run] = {k: {"net": s[k]["own_mix"]["mean"], "net_se": s[k]["own_mix"]["se"],
                               "crossed_share": s[k]["crossed_share"]} for k in ("plain", "scaled")}
        q, r = out["P19"][run], out["P20"][run]
        print(f"P19 {run[:9]}: Δv original {q['dv_original']:+.1f}, Adam {q['dv_adam']:+.1f}, projection {q['dv_proj']:+.1f}"
              f" | u {q['u_start']:.0f} → Adam {q['u_adam_end']:.0f}, projection {q['u_proj_end']:.0f}")
        print(f"P20 {run[:9]}: net plain {r['plain']['net']:+.3g} ± {r['plain']['net_se']:.2g}, scaled "
              f"{r['scaled']['net']:+.3g} ± {r['scaled']['net_se']:.2g}; crossed share {r['plain']['crossed_share']:.2f} → "
              f"{r['scaled']['crossed_share']:.2f}")

    # ---------------- post hoc (a): restoring-force exponent
    # One point per checkpoint: the 1,024-quartet probe where it exists, otherwise the 256-quartet probe.
    # Checkpoints at or beyond the asymptote (d <= 1) or with R_c <= 0 cannot enter a log-log fit.
    def fit_pts(merged):
        P = np.array([(np.log(FLOOR - d["base"]["v"]), np.log(d["rates"]["crossed"]["mean"]), k[1])
                      for k, d in merged.items()
                      if k[1] >= 100 and FLOOR - d["base"]["v"] > 1 and d["rates"]["crossed"]["mean"] > 0])
        sl = lambda m: float(np.polyfit(P[m, 0], P[m, 1], 1)[0])
        slope, icpt = np.polyfit(P[:, 0], P[:, 1], 1)
        return {"slope": float(slope), "intercept": float(icpt), "n": len(P),
                "slope_steps_100_300": sl(P[:, 2] <= 300), "slope_steps_500_plus": sl(P[:, 2] >= 500)}
    merged = {**small, **big}
    out["restoring_exponent"] = fit_pts(merged)
    out["restoring_exponent"]["n_checkpoints_from_step_100"] = sum(k[1] >= 100 for k in merged)
    out["restoring_exponent"]["small_probe_only"] = fit_pts(small)
    P = np.array([(np.log(FLOOR - d["base"]["v"]), np.log(d["rates"]["crossed"]["mean"]), k[1])
                  for k, d in merged.items()
                  if k[1] >= 100 and FLOOR - d["base"]["v"] > 1 and d["rates"]["crossed"]["mean"] > 0])
    slope, icpt = out["restoring_exponent"]["slope"], out["restoring_exponent"]["intercept"]
    print(f"restoring force: R_c ∝ (floor − v)^{slope:.2f} (n = {len(P)})")

    # ---------------- post hoc (b): ρ½ along training
    pat = re.compile(r"^rho([0-9.]+)_lr5e-06_beta0\.1_seed(\d)$")
    by = {}
    for d in sorted((res / "runs").iterdir()):
        m = pat.match(d.name)
        if not m or not (d / "summary.json").exists():
            continue
        for r in map(json.loads, open(d / "eval_log.jsonl")):
            if r["split"] == "val" and not r.get("posthoc_adapter"):
                by.setdefault(r["step"], {}).setdefault(float(m.group(1)), []).append(r["v"])
    lr = [json.loads(l)["lr"] for l in open(res / "runs" / "rho0_lr5e-06_beta0.1_seed0" / "train_log.jsonl")]
    peak = max(lr)
    tau = np.concatenate([[0.0], np.cumsum(lr)]) / peak
    rows = []
    for st in sorted(s for s in by if s >= 200):
        rh = np.array(sorted(by[st]))
        f = fit_v(rh, np.array([np.mean(by[st][r]) for r in rh]))
        rows.append({"step": st, "tau": float(tau[st]), "v0": f["v0"], "floor": f["floor"], "rho_half": f["rho_half"],
                     "max_abs_err": f["max_abs_err"], "rho_half_x_tau": f["rho_half"] * float(tau[st])})
    out["rho_half_along_training"] = rows
    print("ρ½ × τ along training:", ", ".join(f"{r['step']}: {r['rho_half_x_tau']:.2f}" for r in rows if r["step"] in
                                                (200, 300, 500, 1000, 1500, 2025)))
    # Recovery starts after the early decrease (by step 100), so the recovery clock is τ − τ₁ with τ₁ = τ(step 100).
    # Eq. (2) with fixed c and v₁ predicts ρ½ · (τ − τ₁) constant for any exponent p. Coefficient of variation over
    # the steps, without step 600 (the poorest fit), for the two clocks.
    tau1 = float(tau[100])
    for r in rows:
        r["rho_half_x_tau_after_dip"] = r["rho_half"] * (r["tau"] - tau1)
    keep = [r for r in rows if r["step"] != 600]

    def cv(k):
        x = np.array([r[k] for r in keep])
        return {"min": float(x.min()), "max": float(x.max()), "cv": float(x.std() / x.mean())}
    out["rho_half_clock"] = {"tau1": tau1, "excluded_steps": [600], "tau": cv("rho_half_x_tau"),
                             "tau_minus_tau1": cv("rho_half_x_tau_after_dip")}
    c = out["rho_half_clock"]
    print(f"ρ½ × τ: {c['tau']['min']:.2f}–{c['tau']['max']:.2f} (CV {c['tau']['cv']:.3f}); "
          f"ρ½ × (τ − τ₁), τ₁ = {tau1:.1f}: {c['tau_minus_tau1']['min']:.2f}–{c['tau_minus_tau1']['max']:.2f} "
          f"(CV {c['tau_minus_tau1']['cv']:.3f})")

    path = res / "figures" / "followup_beta0.1.json"
    json.dump(out, open(path, "w"), indent=1)
    print(path.relative_to(ROOT))

    # ---------------- figure
    fig, ax = plt.subplots(1, 3, figsize=(15, 4.8))
    a = ax[0]
    for run, q in out["P19"].items():
        rho = float(run.split("_")[0][3:])
        c = {0.001: BLUE, 0.003: ORANGE}[rho]          # two adjacent ρ values: categorical pair for contrast
        a.plot([e["step"] for e in q["val_original"]], [e["v"] for e in q["val_original"]], "o", color=c, ms=7, mfc="white",
               label=f"ρ = {rho:g}: original run")
        a.plot([e["step"] for e in q["val_adam"]], [e["v"] for e in q["val_adam"]], "-", color=c, lw=2, label=f"ρ = {rho:g}: Adam arm")
        a.plot([e["step"] for e in q["val_proj"]], [e["v"] for e in q["val_proj"]], "--", color=c, lw=1.4,
               label=f"ρ = {rho:g}: plain-gradient arm (diverged: u < 0)")
    style(a, "a. Continuation from step 500 (val v)", "training step", "v (nats)")
    a.legend(fontsize=7, frameon=False, loc="lower left")

    a = ax[1]
    a.scatter(np.exp(P[:, 0]), np.exp(P[:, 1]), c=[BLUE if s <= 300 else ORANGE for s in P[:, 2]], s=18, zorder=3)
    xs = np.array([1.5, 100])
    a.plot(xs, np.exp(icpt) * xs ** slope, color=MUTED, ls="--", lw=1)
    a.text(3, np.exp(icpt) * 3 ** slope * 3, f"slope {slope:.2f}", color=MUTED, fontsize=8)
    a.set_xscale("log"); a.set_yscale("log")
    style(a, "b. Restoring force grows faster than linearly", "floor − v (log)", "R_c (log; light = steps ≤ 300)")

    a = ax[2]
    t = np.array([r["tau"] for r in rows]); h = np.array([r["rho_half"] for r in rows])
    a.plot(t, h, "o-", color=INK, ms=4, lw=1.5, label="ρ½ fitted at that step")
    a.plot(t, rows[-1]["rho_half_x_tau"] / t, color=MUTED, ls="--", lw=1, label="∝ 1/τ")
    a.set_xscale("log"); a.set_yscale("log")
    style(a, "c. ρ½ shrinks as training accumulates", "cumulative learning rate τ (peak-LR steps, log)", "ρ½ (log)")
    a.legend(fontsize=8, frameon=False)
    finish(fig, "Follow-up: the late gap, the Adam test, and what sets ρ½ (Docs/v_hyperbola_notes.md §6–7)",
           "Qwen3-4B, seed 0 (a); force probes with 256 and 1,024 training quartets (b); ρ½ from all seeds at each "
           "validation step (c). Post hoc analyses (b, c) were not pre-registered.", ROOT / "results" / args.model /
           "figures" / "archive_hyperbola" / "followup.png")


if __name__ == "__main__":
    main()
