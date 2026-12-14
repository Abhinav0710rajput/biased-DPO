"""Shape implied by the measured recovery exponent p, against the data (Qwen3-4B, seed means, beta 0.1).

Eq. (8) of the paper: v(rho) = v_inf + (v0 - v_inf) * (1 + rho/rho0)^(-k), k = 1/(p - 1).
For each k, rho0 is grid-searched and (v0, v_inf) solved by least squares; the score is the largest absolute
deviation from the seed means. Reported: k = 1 (Eq. (6)), k for p = 1.7 and p = 1.63, and the best k.
Also the Hill exponent n of 1/(1 + (rho/rho_half)^n) closest to a single Eq. (8) curve with p = 1.7.

Input:  results/qwen3-4b/figures/v_hyperbola_numbers_beta0.1.json (seed means rebuilt from fit + residuals)
Output: results/qwen3-4b/figures/eq8_exponent.json
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
FIG = ROOT / "results/qwen3-4b/figures"


def seed_means(entry):
    r = np.array([float(k) for k in entry["residuals"]])
    res = np.array(list(entry["residuals"].values()))
    fit = entry["floor"] + (entry["v0"] - entry["floor"]) / (1 + r / entry["rho_half"])
    return r, fit + res


def best_rho0(r, v, k):
    best = (np.inf, None)
    for lr0 in np.linspace(-5, 0, 2001):
        x = (1 + r / 10 ** lr0) ** (-k)
        A = np.c_[np.ones_like(x), x]
        c, *_ = np.linalg.lstsq(A, v, rcond=None)
        e = float(np.abs(A @ c - v).max())
        if e < best[0]:
            best = (e, float(10 ** lr0))
    return best


def main():
    d = json.load(open(FIG / "v_hyperbola_numbers_beta0.1.json"))
    out = {}
    for sp in ("val", "test"):
        r, v = seed_means(d[sp]["all_seeds"]["v"])
        row = {}
        for lab, k in (("k1_eq6", 1.0), ("p1.7", 1 / 0.7), ("p1.63", 1 / 0.63)):
            e, r0 = best_rho0(r, v, k)
            row[lab] = {"k": k, "max_abs_err": e, "rho0": r0}
        ks = np.round(np.arange(0.6, 2.5001, 0.05), 2)
        errs = [best_rho0(r, v, k)[0] for k in ks]
        i = int(np.argmin(errs))
        row["best"] = {"k": float(ks[i]), "p": float(1 + 1 / ks[i]), "max_abs_err": errs[i]}
        out[sp] = row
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
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
