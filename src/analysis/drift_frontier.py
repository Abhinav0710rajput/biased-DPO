"""Drift frontier: the largest correctness gain reachable within limits on tone drift (exploratory; Docs/drift_frontier.md).

  cd src/analysis && python drift_frontier.py --model qwen3-4b

Main ρ grid of the model (LR 5e-6, β 0.1, full budget; all seeds present at every ρ), HaluEval validation, every evaluation step,
seed means per (ρ, step). Per checkpoint, from the per-question scores (change from the untrained model, full response):
  Δu = mean over questions of u − u_ref
  x  = v drift = RMS over questions of Δv_i      y = w drift = RMS over questions of Δw_i
Frontier F(X, Y) = largest Δu of any checkpoint with x ≤ X and y ≤ Y, on an 80 × 80 grid (X log-spaced from 0.3 to 1.05 max x,
Y linear from 0 to 1.05 max y).
Reported (frozen 2026-12-06, before the model's data was read for this analysis, except Qwen3-4B on which it was built):
  structure   R² of min(F_v(X), F_w(Y)) against F, with F_v(X) = F(X, ∞) and F_w(Y) = F(∞, Y)
  smooth      the product of sigmoids c σ(a1 (X − d1)) σ(a2 (Y − d2)) fitted to F, and its R²
  landmark    the landmark model (no fit to F; landmarks read from the time courses, see `landmarks`) and its R²
  identities  d1 against x_on + U_max / (2 s_v), and d2 against y_dip
  binding     share of the v-ramp cells (x_on ≤ X < x_1, Y unlimited) whose best checkpoint belongs to the largest-ρ run
Writes results/<model>/figures/drift_frontier.json (--split test or ood_sciq: drift_frontier_<split>.json; added after the
predictions, the val analysis is unchanged).
"""

import argparse
import glob
import json
import re

import numpy as np
from scipy.optimize import curve_fit

from vw_by_rho import ROOT

V = lambda b: .5 * (b[..., 0] + b[..., 2]) - .5 * (b[..., 1] + b[..., 3])
W = lambda b: .5 * (b[..., 0] - b[..., 2]) - .5 * (b[..., 1] - b[..., 3])
U = lambda b: .5 * (b[..., 0] + b[..., 1]) - .5 * (b[..., 2] + b[..., 3])
sig = lambda t: 1 / (1 + np.exp(-t))
prod = lambda xy, c, a1, d1, a2, d2: c * sig(a1 * (xy[0] - d1)) * sig(a2 * (xy[1] - d2))
r2 = lambda e, z: float(1 - ((e - z) ** 2).sum() / ((e - e.mean()) ** 2).sum())


def main_grid(model):
    runs = ROOT / "results" / model / "runs"
    found = {}
    for d in glob.glob(str(runs / "rho*_lr5e-06_beta0.1_seed[0-9]")):
        m = re.search(r"rho([\d.]+)_lr5e-06_beta0\.1_seed(\d)$", d)
        found.setdefault(float(m.group(1)), set()).add(int(m.group(2)))
    seeds = sorted(set.intersection(*found.values()))
    return runs, sorted(found), seeds


def trajectories(model, split="val"):
    runs, rhos, seeds = main_grid(model)
    T, steps = {}, None
    for r in rhos:
        zs = [np.load(runs / f"rho{r:g}_lr5e-06_beta0.1_seed{s}" / "quartet_scores.npz") for s in seeds]
        st = zs[0][f"{split}_steps"]
        for z in zs[1:]:                       # test/SciQ also score each run's best step: keep the steps all seeds share
            st = np.intersect1d(st, z[f"{split}_steps"])
        b = np.stack([z[f"{split}_full"][np.isin(z[f"{split}_steps"], st)] for z in zs])
        T[r] = (U(b).mean((0, 2)), np.sqrt((V(b) ** 2).mean((0, 2))), np.sqrt((W(b) ** 2).mean((0, 2))))
        steps = st
    return T, rhos, seeds, steps


def points(T):
    return np.array([(T[r][0][i], T[r][1][i], T[r][2][i], r) for r in T for i in range(len(T[r][0]))])


def landmarks(T):
    """x_on, s_v: line through the largest-ρ run's first checkpoint with Δu ≥ 10 and its final checkpoint (x_1, U_1).
    y_dip, U_dip: the checkpoint with the smallest w drift among those with Δu ≥ 50; u_pre: largest Δu below y_dip before that.
    s_w = (U_max − U_dip) / (y at U_max − y_dip). ends: final (x_ρ, U_ρ) of every ρ."""
    rmax = max(T)
    du1, x1s, _ = T[rmax]
    k0 = int(np.argmax(du1 >= 10))
    x_1, U_1 = float(x1s[-1]), float(du1[-1])
    s_v = (U_1 - du1[k0]) / (x_1 - x1s[k0])
    x_on = float(x1s[k0] - du1[k0] / s_v)
    du, xx, yy, _ = points(T).T
    post = du >= 50
    j = np.where(post)[0][np.argmin(yy[post])]
    y_dip, U_dip = float(yy[j]), float(du[j])
    pre = (yy < y_dip) & ~post
    u_pre = float(du[pre].max()) if pre.any() else 0.0
    jm = int(np.argmax(du))
    U_max, y_c = float(du[jm]), float(yy[jm])
    return dict(x_on=x_on, s_v=float(s_v), x_1=x_1, U_1=U_1, y_dip=y_dip, U_dip=U_dip, u_pre=u_pre,
                s_w=float((U_max - U_dip) / (y_c - y_dip)), U_max=U_max,
                ends=[(float(T[r][1][-1]), float(T[r][0][-1])) for r in sorted(T)])


def landmark_surface(L, A, B):
    plateau = [max([u for x, u in L["ends"] if x <= a + 1e-9] or [0.0]) for a in A]
    Fv = np.where(A < L["x_1"], np.clip(L["s_v"] * (A - L["x_on"]), 0, L["U_1"]), plateau)
    Fw = np.where(B < L["y_dip"], L["u_pre"], np.minimum(L["U_dip"] + L["s_w"] * (B - L["y_dip"]), L["U_max"]))
    return np.minimum(Fv[None, :], Fw[:, None])


def analyse(model, split="val"):
    T, rhos, seeds, steps = trajectories(model, split)
    P = points(T)
    du, xx, yy, rr = P.T
    A = np.geomspace(0.3, xx.max() * 1.05, 80)
    B = np.linspace(0, yy.max() * 1.05, 80)
    X, Y = np.meshgrid(A, B)
    F = np.array([[du[(xx <= a) & (yy <= b)].max() if ((xx <= a) & (yy <= b)).any() else 0.0 for a in A] for b in B])
    Fv, Fw = F[-1, :], F[:, -1]
    p, _ = curve_fit(prod, (X.ravel(), Y.ravel()), F.ravel(), p0=[du.max(), 0.6, np.median(xx), 3.0, np.median(yy)], maxfev=200000)
    L = landmarks(T)
    ramp = (A >= L["x_on"]) & (A < L["x_1"])
    bind = []
    for a in A[ramp]:
        k = np.where(xx <= a)[0]
        if len(k) and du[k].max() > 0:
            bind.append(rr[k[np.argmax(du[k])]] == max(rhos))
    return {
        "model": model, "rhos": rhos, "seeds": seeds, "n_checkpoints": int(len(P)), "split": split,
        "structure_r2": r2(F, np.minimum(Fv[None, :], Fw[:, None])),
        "smooth": {"c": p[0], "a1": p[1], "d1": p[2], "a2": p[3], "d2": p[4], "r2": r2(F, prod((X, Y), *p))},
        "landmarks": L, "landmark_r2": r2(F, landmark_surface(L, A, B)),
        "identities": {"d1": p[2], "x_on_plus_Umax_over_2sv": L["x_on"] + L["U_max"] / (2 * L["s_v"]),
                       "d2": p[4], "y_dip": L["y_dip"]},
        "binding_share_largest_rho": float(np.mean(bind)) if bind else None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--split", default="val", choices=["val", "test", "ood_sciq"])
    args = ap.parse_args()
    out = analyse(args.model, args.split)
    out = json.loads(json.dumps(out, default=float))
    path = ROOT / "results" / args.model / "figures" / ("drift_frontier.json" if args.split == "val" else f"drift_frontier_{args.split}.json")
    json.dump(out, open(path, "w"), indent=1)
    s, i, L = out["smooth"], out["identities"], out["landmarks"]
    print(f"{args.model} [{args.split}]: {len(out['rhos'])} ρ × seeds {out['seeds']}, {out['n_checkpoints']} (ρ, step) points")
    print(f"  structure  R² min(F_v, F_w) = {out['structure_r2']:.3f}")
    print(f"  smooth     c {s['c']:.1f}  a1 {s['a1']:.2f}  d1 {s['d1']:.2f}  a2 {s['a2']:.2f}  d2 {s['d2']:.2f}  R² {s['r2']:.3f}")
    print(f"  landmark   R² {out['landmark_r2']:.3f}   x_on {L['x_on']:.1f}  x_1 {L['x_1']:.1f}  s_v {L['s_v']:.1f}  "
          f"y_dip {L['y_dip']:.2f}  U_dip {L['U_dip']:.1f}  s_w {L['s_w']:.1f}  U_max {L['U_max']:.1f}")
    print(f"  identities d1 {i['d1']:.2f} vs x_on + U_max/(2 s_v) {i['x_on_plus_Umax_over_2sv']:.2f};  d2 {i['d2']:.2f} vs y_dip {i['y_dip']:.2f}")
    print(f"  binding    share of the v ramp set by the largest-ρ run: {out['binding_share_largest_rho']}")
    print(path)


if __name__ == "__main__":
    main()
