"""Tests of the hyperbola derivation (Docs/hyperbola_derivation.md §6) on existing data, no training.

  cd src/analysis && python derivation_tests.py

T1 (bound)  The probe did not save ‖g_v‖, only projections of g_v on the matched and crossed update directions
            (first_order.* / ε). Their maximum is a LOWER bound on ‖g_v‖. Mobility ∝ d predicts ‖g_v‖² → 0 as d → 0,
            so a large bound at small d (step 0) falsifies it there; the bound cannot confirm it.
T2          Crossed force from the four scores per quartet, HaluEval val, every evaluation step of every Qwen3-4B
            run: F = mean_i β/2 [σ(−β(u_i + v_i)) − σ(−β(u_i − v_i))], against d = v_∞ − v. Prediction: F ∝ d at small d,
            sub-exponential (saturating) at large d. Also R_c / F against d at the probe checkpoints (prediction: ∝ d).
T3          Collective or quartet by quartet: SVD of Y[i, ρ] = seed-mean v_i(ρ) − v_i(1) (val, best checkpoint, 4B),
            against a noise floor from the seed-to-seed differences; per-quartet ρ½ spread.
T4          Early decrease: slope of log |v| on log τ at ρ = 0, val, steps 25–100 (and 50–100), three models.
T5          Tail universality: 1/d − 1/d₁ against ρ (τ_end − τ₁) for Qwen3-4B 5 epochs (3 seeds), 4B 2 epochs (seed 0),
            Qwen3-1.7B (2 seeds): one line of slope c for all if the recovery is second order.
Writes results/qwen3-4b/figures/derivation_tests.json.
"""

import json
import re

import numpy as np

from v_hyperbola_numbers import fit_v
from vw_by_rho import ROOT, contrasts

BETA = 0.1
OUT = ROOT / "results" / "qwen3-4b" / "figures" / "derivation_tests.json"
GRID4B = [0, 0.0003, 0.001, 0.003, 0.01, 0.02, 0.05, 0.125, 0.25, 0.5, 1]


def runs_dir(model):
    return ROOT / "results" / model / "runs"


def name(rho, seed, ep=""):
    return f"rho{rho:g}_lr5e-06_beta0.1_seed{seed}{ep}"


def tau_of(run):
    """Cumulative LR in peak-LR steps, τ[step], from the run's own logged LR."""
    lr = np.array([json.loads(l)["lr"] for l in open(run / "train_log.jsonl")])
    # the logged lr is set after the step (get_last_lr after sched.step()); step k used the one logged at k − 1,
    # and step 0 used the warm-up's first value, 0
    used = np.concatenate([[0.0], lr[:-1]])
    return np.concatenate([[0.0], np.cumsum(used)]) / lr.max()


def val_series(model, rho, seed, ep=""):
    d = runs_dir(model) / name(rho, seed, ep)
    rows = [json.loads(l) for l in open(d / "eval_log.jsonl")]
    return {r["step"]: r["v"] for r in rows if r["split"] == "val"}


def sig(z):
    return 1 / (1 + np.exp(-z))


# ------------------------------------------------------------------ T1 bound
def t1(v_inf):
    rows = []
    for f in sorted((ROOT / "results/qwen3-4b/force_probe").glob("*/step_*.json")):
        d = json.load(open(f))
        fo = d["first_order"]
        proj = max(abs(fo[k]) for k in ("matched_grad", "crossed_grad")) / d["eps"]
        rows.append({"run": d["run"], "rho": d["rho"], "step": d["step"], "v": d["base"]["v"], "d": v_inf - d["base"]["v"],
                     "gv_lower_bound": proj, "R_c": d["rates"]["crossed"]["mean"]})
    return rows


# ------------------------------------------------------------------ T2
def t2(v_inf):
    pts = []
    for run in sorted(runs_dir("qwen3-4b").iterdir()):
        m = re.match(r"^rho([0-9.]+)_lr5e-06_beta0\.1_seed(\d)$", run.name)
        if not m:
            continue
        z = np.load(run / "quartet_scores.npz")
        for k, st in enumerate(z["val_steps"]):
            u, v, _ = (np.asarray(x, float) for x in contrasts_np(z["val_full"][k]))
            F = float(np.mean(BETA / 2 * (sig(-BETA * (u + v)) - sig(-BETA * (u - v)))))
            pts.append({"rho": float(m.group(1)), "seed": int(m.group(2)), "step": int(st), "v": float(v.mean()),
                        "u": float(u.mean()), "d": v_inf - float(v.mean()), "F": F})
    return pts


def contrasts_np(s):
    s = np.asarray(s, float)
    CW, CN, IW, IN = s.T
    return 0.5 * (CW + CN) - 0.5 * (IW + IN), 0.5 * (CW + IW) - 0.5 * (CN + IN), 0.5 * (CW - IW) - 0.5 * (CN - IN)


def loglog_slope(x, y):
    x, y = np.asarray(x), np.asarray(y)
    ok = (x > 0) & (y > 0)
    return float(np.polyfit(np.log(x[ok]), np.log(y[ok]), 1)[0]) if ok.sum() >= 3 else None


def t2_normalised():
    """F / (κ d), κ = mean_i β² σ(βu_i) σ(−βu_i) (the linear response at v_i = 0), d = −mean v: 1 if the force is
    linear in d; sinh(βd)/(βd) for identical margins; binned by d."""
    rows = []
    for run in sorted(runs_dir("qwen3-4b").iterdir()):
        if not re.match(r"^rho([0-9.]+)_lr5e-06_beta0\.1_seed(\d)$", run.name):
            continue
        z = np.load(run / "quartet_scores.npz")
        for k, st in enumerate(z["val_steps"]):
            u, v, _ = contrasts_np(z["val_full"][k])
            F = np.mean(BETA / 2 * (sig(-BETA * (u + v)) - sig(-BETA * (u - v))))
            kap = np.mean(BETA ** 2 * sig(BETA * u) * sig(-BETA * u))
            if st > 0 and -v.mean() > 0.5:
                rows.append((-v.mean(), F / (kap * -v.mean())))
    rows = np.array(rows)
    out = {}
    for a, b in [(0.5, 3), (3, 10), (10, 20), (20, 40), (40, 90)]:
        x = rows[(rows[:, 0] >= a) & (rows[:, 0] < b), 1]
        out[f"{a}-{b}"] = {"n": len(x), "median": float(np.median(x)), "iqr": [float(np.percentile(x, 25)), float(np.percentile(x, 75))],
                           "identical_margins_sinh": float(np.sinh(BETA * (a + b) / 2) / (BETA * (a + b) / 2))}
    return out


# ------------------------------------------------------------------ T3
def t3():
    v = {}
    for rho in GRID4B:
        per = []
        for s in (0, 1, 2):
            z = np.load(runs_dir("qwen3-4b") / name(rho, s) / "quartet_scores.npz")
            best = json.load(open(runs_dir("qwen3-4b") / name(rho, s) / "summary.json"))["best_val_u_step"]
            per.append(contrasts_np(z["val_full"][list(z["val_steps"]).index(best)])[1])
        v[rho] = np.array(per)                                    # [3 seeds, N]
    mean = np.stack([v[r].mean(0) for r in GRID4B], 1)          # [N, 11]
    Y = mean[:, :-1] - mean[:, -1:]                               # minus ρ = 1
    s = np.linalg.svd(Y, compute_uv=False)
    # noise: seed deviations from the seed mean, scaled to the variance of a 3-seed mean (and of the difference)
    resid = np.stack([(v[r] - v[r].mean(0)) for r in GRID4B], 2)  # [3, N, 11]
    var_mean = resid.var(0, ddof=1).mean(0) / 3                   # per ρ, variance of a seed mean
    noise_var_Y = var_mean[:-1] + var_mean[-1]                    # per column of Y
    noise_total = float(noise_var_Y.sum() * Y.shape[0])
    total = float((Y ** 2).sum())
    _, _, vt = np.linalg.svd(Y, full_matrices=False)
    prof = vt[0] * np.sign(vt[0][0])
    # per-quartet ρ½ with v₀ = v_i(0), v∞ = v_i(1) fixed, among quartets with a large gap
    grid = np.geomspace(1e-5, 1, 400)
    rr = np.array(GRID4B)
    big = (mean[:, -1] - mean[:, 0]) > 60
    halfs = []
    for i in np.where(big)[0]:
        v0, vi = mean[i, 0], mean[i, -1]
        err = [np.sum((vi + (v0 - vi) / (1 + rr / h) - mean[i]) ** 2) for h in grid]
        halfs.append(grid[int(np.argmin(err))])
    lh = np.log(halfs)
    # real spread: covariance of per-quartet log ρ½ between single-seed fits (noise is independent across seeds)
    def fh(row):
        G = row[-1] + (row[0] - row[-1]) / (1 + rr[None, :] / grid[:, None])
        return np.log(grid[np.argmin(((G - row) ** 2).sum(1))])
    single = np.array([[fh(v_s[i]) for i in np.where(big)[0]] for v_s in
                       [np.stack([v[r][s] for r in GRID4B], 1) for s in range(3)]])
    c = np.cov(single)
    real_var = float(np.mean([c[0, 1], c[0, 2], c[1, 2]]))
    # per-quartet Hill exponent (seed means) against the aggregate of the same quartets
    from scipy.optimize import curve_fit
    hill = lambda r, h, n: 1 / (1 + (r / h) ** n)
    ns = []
    for i in np.where(big)[0]:
        y = (mean[i] - mean[i, -1]) / (mean[i, 0] - mean[i, -1])
        try:
            ns.append(curve_fit(hill, rr[1:-1], y[1:-1], p0=[1e-3, 1], bounds=([1e-6, 0.2], [1, 6]))[0][1])
        except RuntimeError:
            pass
    agg = (mean[big] - mean[big, -1:]).mean(0)
    agg = agg / agg[0]
    n_agg = float(curve_fit(hill, rr[1:-1], agg[1:-1], p0=[1e-3, 1])[0][1])
    return {"per_quartet_log_rho_half_real_sd": float(np.sqrt(max(real_var, 0))),
            "per_quartet_hill_n": {"n_fitted": len(ns), "median": float(np.median(ns)),
                                   "iqr": [float(np.percentile(ns, 25)), float(np.percentile(ns, 75))], "aggregate_same_quartets": n_agg},
            "singular_values": s[:5].tolist(), "share_of_total_sq": (s[:5] ** 2 / total).tolist(),
            "noise_share_of_total_sq": noise_total / total, "first_profile_over_rho": dict(zip([f"{r:g}" for r in GRID4B[:-1]], prof.tolist())),
            "per_quartet_rho_half": {"n_quartets": int(big.sum()), "median": float(np.exp(np.median(lh))),
                                     "log_sd": float(lh.std(ddof=1)),
                                     "iqr": [float(np.exp(np.percentile(lh, 25))), float(np.exp(np.percentile(lh, 75)))]}}


# ------------------------------------------------------------------ T4
def t4():
    out = {}
    for model in ("qwen3-4b", "qwen3-1.7b", "olmo2-7b"):
        tau = tau_of(runs_dir(model) / name(0, 0))
        ser = [val_series(model, 0, s) for s in (0, 1)]
        st = [25, 50, 75, 100, 125, 150]
        v = np.array([-np.mean([x[k] for x in ser]) for k in st])
        t = np.array([tau[k] for k in st])
        out[model] = {"abs_v": dict(zip(map(str, st), v.round(3).tolist())), "tau": dict(zip(map(str, st), t.round(2).tolist())),
                      "slope_25_100": loglog_slope(t[:4], v[:4]), "slope_50_100": loglog_slope(t[1:4], v[1:4]),
                      "slope_100_150": loglog_slope(t[3:], v[3:])}
    return out


# ------------------------------------------------------------------ T5
def t5():
    conds = [("qwen3-4b", "5 ep", "", (0, 1, 2), [0.0003, 0.001, 0.003, 0.01], 100),
             ("qwen3-4b", "2 ep", "_ep2", (0,), [0.001, 0.003, 0.01, 0.02], 100),
             ("qwen3-1.7b", "5 ep", "", (0, 1), [0.001, 0.003, 0.01], 150)]
    out = []
    for model, lab, ep, seeds, rhos, step1 in conds:
        v_inf = np.mean([val_series(model, 1, s, ep)[max(val_series(model, 1, s, ep))] for s in seeds])
        # v at the best checkpoint and τ there
        v1 = np.mean([val_series(model, r, s, ep)[step1] for r in rhos for s in seeds if r <= 0.003])
        d1 = v_inf - v1
        for r in rhos:
            ds, xs = [], []
            for s in seeds:
                run = runs_dir(model) / name(r, s, ep)
                best = json.load(open(run / "summary.json"))["best_val_u_step"]
                tau = tau_of(run)
                ds.append(v_inf - val_series(model, r, s, ep)[best])
                xs.append(r * (tau[best] - tau[step1]))
            d = float(np.mean(ds))
            out.append({"model": model, "budget": lab, "rho": r, "d": d, "d1": float(d1), "x": float(np.mean(xs)),
                        "y": 1 / d - 1 / d1, "c_point": (1 / d - 1 / d1) / float(np.mean(xs))})
    return out


def main():
    res = {}
    fit = fit_v(np.array(GRID4B), np.array([np.mean([val_series("qwen3-4b", r, s)[max(val_series("qwen3-4b", r, s))]
                                                      for s in (0, 1, 2)]) for r in GRID4B]))
    v_inf = fit["floor"]

    r1 = t1(v_inf)
    res["T1_bound"] = r1
    print("T1  lower bound on ‖g_v‖ (max projection) vs d, Qwen3-4B probe checkpoints:")
    for st in (0, 50, 100, 200, 500, 2025):
        sel = [r for r in r1 if r["step"] == st]
        print(f"   step {st:5d}: " + "  ".join(f"ρ{r['rho']:g} d={r['d']:5.1f} ‖g_v‖≥{r['gv_lower_bound']:7.1f}" for r in sel))

    r2 = t2(v_inf)
    res["T2_force"] = r2
    d = np.array([p["d"] for p in r2]); F = np.array([p["F"] for p in r2])
    bins = [(1, 5), (5, 10), (10, 20), (20, 40), (40, 90)]
    res["T2_slopes"] = {f"{a}-{b}": loglog_slope(d[(d >= a) & (d < b)], F[(d >= a) & (d < b)]) for a, b in bins}
    res["T2_binned"] = {f"{a}-{b}": {"n": int(((d >= a) & (d < b)).sum()), "median_F": float(np.median(F[(d >= a) & (d < b)]))}
                        for a, b in bins if ((d >= a) & (d < b)).any()}
    print("T2  crossed force F vs d (val, all 4B runs and steps): log-log slope by d range:", res["T2_slopes"])
    print("    median F by d range:", {k: f"{x['median_F']:.2e} (n={x['n']})" for k, x in res["T2_binned"].items()})
    # R_c / F at probe checkpoints (F from the same run and step, val scores)
    look = {(p["rho"], p["step"]): p for p in r2 if p["seed"] == 0}
    ratio = [(r["d"], r["R_c"] / look[(r["rho"], r["step"])]["F"]) for r in r1
             if (r["rho"], r["step"]) in look and look[(r["rho"], r["step"])]["F"] > 0 and r["R_c"] > 0 and r["d"] > 3]
    res["T2_Rc_over_F_slope"] = loglog_slope([a for a, _ in ratio], [b for _, b in ratio])
    # the probe's rate split into force × mobility on the same checkpoints, recovery phase (step ≥ 100)
    pts = np.array([(r["d"], r["R_c"], look[(r["rho"], r["step"])]["F"]) for r in r1
                    if r["step"] >= 100 and (r["rho"], r["step"]) in look and r["R_c"] > 0 and r["d"] > 3
                    and look[(r["rho"], r["step"])]["F"] > 0])
    res["T2_split_step100"] = {"n": len(pts), "R_c": loglog_slope(pts[:, 0], pts[:, 1]), "F": loglog_slope(pts[:, 0], pts[:, 2]),
                               "R_c_over_F": loglog_slope(pts[:, 0], pts[:, 1] / pts[:, 2])}
    print("    probe checkpoints from step 100, log-log slopes on d:", {k: (round(x, 2) if isinstance(x, float) else x)
                                                                         for k, x in res["T2_split_step100"].items()})
    print(f"    R_c / F against d (probe checkpoints, d > 3): log-log slope {res['T2_Rc_over_F_slope']:.2f} "
          f"(n = {len(ratio)}; prediction 1)")

    res["T2_normalised"] = t2_normalised()
    print("    F / (κ d) by d range (1 = linear force):", {k: round(x["median"], 2) for k, x in res["T2_normalised"].items()},
          "; identical margins would give", {k: round(x["identical_margins_sinh"], 2) for k, x in res["T2_normalised"].items()})
    r3 = t3()
    res["T3"] = r3
    print("T3  SVD of Y (val, 4B): share of Σ Y² in components 1–3:", [round(x, 4) for x in r3["share_of_total_sq"][:3]],
          f"; noise share {r3['noise_share_of_total_sq']:.4f}")
    print("    first component over ρ:", {k: round(x, 3) for k, x in r3["first_profile_over_rho"].items()})
    pq = r3["per_quartet_rho_half"]
    print(f"    per-quartet ρ½ ({pq['n_quartets']} quartets with gap > 60): median {pq['median']:.2e}, "
          f"log-SD {pq['log_sd']:.2f} (beyond seed noise: {r3['per_quartet_log_rho_half_real_sd']:.2f}), "
          f"IQR {pq['iqr'][0]:.1e}–{pq['iqr'][1]:.1e}")
    h = r3["per_quartet_hill_n"]
    print(f"    per-quartet Hill n: median {h['median']:.2f} (IQR {h['iqr'][0]:.2f}–{h['iqr'][1]:.2f}); "
          f"aggregate of the same quartets {h['aggregate_same_quartets']:.2f}")

    r4 = t4()
    res["T4"] = r4
    for m, x in r4.items():
        print(f"T4  {m}: slope 25–100 {x['slope_25_100']:.2f}, 50–100 {x['slope_50_100']:.2f}, 100–150 {x['slope_100_150']:.2f}")

    r5 = t5()
    res["T5"] = r5
    print("T5  (1/d − 1/d₁) / (ρ (τ_end − τ₁)) = c per point:")
    for p in r5:
        print(f"    {p['model']:10s} {p['budget']}  ρ {p['rho']:<7g} d {p['d']:6.2f}  d₁ {p['d1']:5.1f}  x {p['x']:7.3f}  c {p['c_point']:.4f}")

    json.dump(res, open(OUT, "w"), indent=1, default=float)
    print(OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
