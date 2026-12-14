"""General form of the law with the recovery exponent p, fitted to the seed means of all three models (beta 0.1).

Eq. (9) of the paper: v(rho) = v_inf + (v0 - v_inf) * (1 + rho/rho0)^(-k), k = 1/(p - 1),
rho_half = rho0 * (2^(p-1) - 1). Eq. (6) is the case p = 2 (k = 1).
Least squares: for each k on a grid, rho0 is grid-searched and (v0, v_inf) solved linearly. Reported per model and
split: the best k and p, and the largest deviation for the best k, for k = 1 (Eq. (6)) and for p = 1.7.
Also the Hill exponent n of 1/(1 + (rho/rho_half)^n) closest to a single curve with p = 1.7.

Inputs:  results/qwen3-4b/figures/v_hyperbola_numbers_beta0.1.json (seed means rebuilt from fit + residuals)
         results/{qwen3-1.7b,olmo2-7b}/figures/p17.json (seed means)
Output:  results/qwen3-4b/figures/eq8_exponent.json
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "results/qwen3-4b/figures"
KS = np.round(np.arange(0.5, 3.0001, 0.02), 2)


def seed_means(entry):
    r = np.array([float(k) for k in entry["residuals"]])
    res = np.array(list(entry["residuals"].values()))
    fit = entry["floor"] + (entry["v0"] - entry["floor"]) / (1 + r / entry["rho_half"])
    return r, fit + res


def fit_k(r, v, k):
    best = {"sse": np.inf}
    for lr0 in np.linspace(-6, 0, 3001):
        x = (1 + r / 10 ** lr0) ** (-k)
        A = np.c_[np.ones_like(x), x]
        c, *_ = np.linalg.lstsq(A, v, rcond=None)
        e = A @ c - v
        sse = float((e ** 2).sum())
        if sse < best["sse"]:
            best = {"sse": sse, "k": float(k), "rho0": float(10 ** lr0), "max_abs_err": float(np.abs(e).max())}
    return best


def main():
    data = {}
    d = json.load(open(FIG / "v_hyperbola_numbers_beta0.1.json"))
    for sp in ("val", "test"):
        data[f"qwen3-4b/{sp}"] = seed_means(d[sp]["all_seeds"]["v"])
    for m in ("qwen3-1.7b", "olmo2-7b"):
        p = json.load(open(ROOT / f"results/{m}/figures/p17.json"))
        for sp in ("val", "test"):
            data[f"{m}/{sp}"] = (np.array(p[sp]["rho"]), np.array(p[sp]["v_mean"]))
    out = {}
    for key, (r, v) in data.items():
        fits = [fit_k(r, v, k) for k in KS]
        b = min(fits, key=lambda f: f["sse"])
        b["p"] = 1 + 1 / b["k"]
        b["rho_half"] = b["rho0"] * (2 ** (b["p"] - 1) - 1)
        out[key] = {"best": b, "k1_eq6": fit_k(r, v, 1.0), "p1.7": fit_k(r, v, 1 / 0.7)}
        print(f"{key:18s} p {b['p']:.2f} (k {b['k']:.2f}) max err {b['max_abs_err']:.2f} | Eq. (6) "
              f"{out[key]['k1_eq6']['max_abs_err']:.2f} | p = 1.7 {out[key]['p1.7']['max_abs_err']:.2f}")
    x = np.logspace(-2, 2, 400)
    y = (1 + x) ** (-1 / 0.7)
    best = (np.inf, None)
    for n in np.linspace(0.5, 2, 301):
        for lr in np.linspace(-1.5, 1, 251):
            e = float(np.abs(1 / (1 + (x / 10 ** lr) ** n) - y).max())
            if e < best[0]:
                best = (e, float(n))
    out["hill_n_of_single_curve_p1.7"] = {"n": best[1], "max_abs_err_unit_scale": best[0]}
    json.dump(out, open(FIG / "eq8_exponent.json", "w"), indent=1)


if __name__ == "__main__":
    main()
