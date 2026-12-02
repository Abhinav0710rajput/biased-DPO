"""P21 (Docs/v_hyperbola_notes.md §7, recorded before the runs): is the v curve a finite-time recovery (ρ½ ∝ 1/τ) or an
equilibrium (ρ½ independent of the training budget)?

  cd src/analysis && python p21_budget.py --model qwen3-4b

Compares, on HaluEval val and test, the curve v(ρ) = floor + (v₀ − floor)/(1 + ρ/ρ½) fitted to
  - the 2-epoch runs  rho<ρ>_lr5e-06_beta0.1_seed0_ep2   (τ = 405 peak-LR steps), and
  - the full runs     rho<ρ>_lr5e-06_beta0.1_seed0       (5 epochs, τ = 1,012.5),
over the same ρ ∈ {0, 0.001, 0.003, 0.01, 0.02, 1}, seed 0 only, each at its own best-validation-u checkpoint.
Verdict per split (fixed before the runs):
  ratio = ρ½(2 epochs) / ρ½(5 epochs)
  finite-time recovery (P21)   1.8 ≤ ratio ≤ 4
  equilibrium (P21-alt)        ratio ≤ 1.3
  otherwise                    partial / unexplained
Writes results/<model>/figures/p21_budget.json.
"""

import argparse
import json

import numpy as np

from v_hyperbola_numbers import fit_v
from vw_by_rho import ROOT, contrasts

RHOS = [0.0, 0.001, 0.003, 0.01, 0.02, 1.0]
SPLITS = ("val", "test")


def v_at_best(run_dir, split):
    z = np.load(run_dir / "quartet_scores.npz")
    best = json.load(open(run_dir / "summary.json"))["best_val_u_step"]
    v, _ = contrasts(z[f"{split}_full"][list(z[f"{split}_steps"]).index(best)].astype(float))
    return float(v.mean()), best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    runs = ROOT / "results" / args.model / "runs"
    out = {"rhos": RHOS, "tau": {"ep2": 405.0, "ep5": 1012.5}}
    missing = [f"rho{r:g}_lr5e-06_beta0.1_seed0{sfx}" for r in RHOS for sfx in ("", "_ep2")
               if not (runs / f"rho{r:g}_lr5e-06_beta0.1_seed0{sfx}" / "summary.json").exists()]
    if missing:
        raise SystemExit(f"not finished or not collected yet: {missing}")
    for sp in SPLITS:
        res = {}
        for label, sfx in (("ep5", ""), ("ep2", "_ep2")):
            vals = [v_at_best(runs / f"rho{r:g}_lr5e-06_beta0.1_seed0{sfx}", sp) for r in RHOS]
            f = fit_v(np.array(RHOS), np.array([v for v, _ in vals]))
            res[label] = {"v": {f"{r:g}": v for r, (v, _) in zip(RHOS, vals)}, "best_steps": [b for _, b in vals],
                          **{k: f[k] for k in ("v0", "floor", "rho_half", "max_abs_err")}}
        ratio = res["ep2"]["rho_half"] / res["ep5"]["rho_half"]
        verdict = ("finite-time recovery (P21 supported)" if 1.8 <= ratio <= 4 else
                   "equilibrium (P21-alt)" if ratio <= 1.3 else "partial / unexplained")
        res.update({"ratio": ratio, "verdict": verdict,
                    "rho_half_x_tau": {k: res[k]["rho_half"] * out["tau"][k] for k in ("ep2", "ep5")}})
        out[sp] = res
        print(f"{sp:5s}: ρ½ 2 epochs {res['ep2']['rho_half']:.5f} vs 5 epochs {res['ep5']['rho_half']:.5f} → ratio "
              f"{ratio:.2f}: {verdict} | v₀ {res['ep2']['v0']:.1f} vs {res['ep5']['v0']:.1f} | max err "
              f"{res['ep2']['max_abs_err']:.1f} / {res['ep5']['max_abs_err']:.1f}")
    path = ROOT / "results" / args.model / "figures" / "p21_budget.json"
    json.dump(out, open(path, "w"), indent=1)
    print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
