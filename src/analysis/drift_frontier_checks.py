"""Checks of the drift-frontier smooth form (Docs/drift_frontier.md §8; post hoc, after the predictions of §6).

  cd src/analysis && python drift_frontier_checks.py --model qwen3-4b [--split val] [--subsets]

Per seed, every evaluation step of the main ρ grid: Δu, RMS v drift, RMS w drift (as drift_frontier.py). Frontiers on one grid per
model (80 × 80; X log-spaced 0.3 to 1.05 × the largest v drift of any seed, Y linear 0 to 1.05 × the largest w drift).
  cross_seed     fit the smooth form on one seed's frontier built from a set of ρ (all ρ; ρ = 1 only), score R² on every
                 other seed's full frontier; also the box model (one level inside a corner, one outside) and the other seed's
                 raw frontier used as the prediction
  leave_rho_out  seed means: fit without one ρ; share of that ρ's checkpoints above the fit by > 5 nats, mean and largest
                 gap at its own frontier points, R² against the all-ρ frontier
  sharpness      per-seed a1, a2 and the 10–90 % widths 4.39 / a in nats
  subsets        (--subsets) every 1-, 2- and 3-ρ set: cross-seed R² against the full frontier (slow for 11 ρ)
Writes results/<model>/figures/drift_frontier_checks[_<split>].json.
"""

import argparse
import itertools
import json

import numpy as np
from scipy.optimize import curve_fit

import drift_frontier as d

W90 = np.log(81)


def per_seed_points(model, split):
    runs, rhos, seeds = d.main_grid(model)
    P = {}
    for s in seeds:
        rows = []
        for r in rhos:
            z = np.load(runs / f"rho{r:g}_lr5e-06_beta0.1_seed{s}" / "quartet_scores.npz")
            b = z[f"{split}_full"]
            rows += list(zip(d.U(b).mean(1), np.sqrt((d.V(b) ** 2).mean(1)), np.sqrt((d.W(b) ** 2).mean(1)), [r] * len(b)))
        P[s] = np.array(rows)
    return rhos, seeds, P


class Grid:
    def __init__(self, P):
        xm = max(p[:, 1].max() for p in P.values())
        ym = max(p[:, 2].max() for p in P.values())
        self.A = np.geomspace(0.3, xm * 1.05, 80)
        self.B = np.linspace(0, ym * 1.05, 80)
        self.X, self.Y = np.meshgrid(self.A, self.B)

    def frontier(self, p):
        if not len(p):
            return np.zeros_like(self.X)
        ok = (p[None, None, :, 1] <= self.X[..., None]) & (p[None, None, :, 2] <= self.Y[..., None])
        return np.where(ok, p[None, None, :, 0], 0).max(-1)

    def fit(self, F):
        return curve_fit(d.prod, (self.X.ravel(), self.Y.ravel()), F.ravel(),
                         p0=[F.max(), 0.6, 12, 3, 6], maxfev=20000)[0]

    def surf(self, p):
        return d.prod((self.X, self.Y), *p)

    def box(self, F):
        x, y, z = self.X.ravel(), self.Y.ravel(), F.ravel()
        best = (-np.inf, None)
        for d1 in np.geomspace(self.A[0], self.A[-1], 100):
            for d2 in np.linspace(0, self.B[-1], 100):
                k = (x > d1) & (y > d2)
                if k.all() or not k.any():
                    continue
                q = d.r2(z, np.where(k, z[k].mean(), z[~k].mean()))
                if q > best[0]:
                    best = (q, (d1, d2, z[k].mean(), z[~k].mean()))
        d1, d2, hi, lo = best[1]
        return np.where((self.X > d1) & (self.Y > d2), hi, lo)


def pareto(p):
    du, xx, yy = p[:, 0], p[:, 1], p[:, 2]
    return p[[i for i in range(len(p)) if du[i] > 5 and not np.any((xx <= xx[i]) & (yy <= yy[i]) & (du > du[i] + 1e-9))]]


def summary(v):
    return {"mean": float(np.mean(v)), "min": float(np.min(v)), "max": float(np.max(v))}


def cross_seed(G, P, seeds, S):
    full = {s: G.frontier(P[s]) for s in seeds}
    out, pars = [], []
    for tr in seeds:
        p = G.fit(G.frontier(P[tr][np.isin(P[tr][:, 3], S)]))
        pars.append(p)
        out += [d.r2(full[te], G.surf(p)) for te in seeds if te != tr]
    m = np.mean(pars, 0)
    return {"r2": summary(out), "params_mean": dict(zip(["c", "a1", "d1", "a2", "d2"], map(float, m)))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--split", default="val", choices=["val", "test", "ood_sciq"])
    ap.add_argument("--subsets", action="store_true")
    args = ap.parse_args()
    rhos, seeds, P = per_seed_points(args.model, args.split)
    G = Grid(P)
    full = {s: G.frontier(P[s]) for s in seeds}
    out = {"model": args.model, "split": args.split, "rhos": rhos, "seeds": seeds}

    out["cross_seed"] = {"all_rho": cross_seed(G, P, seeds, rhos), "rho1_only": cross_seed(G, P, seeds, [max(rhos)])}
    out["cross_seed"]["box"] = summary([d.r2(full[te], G.box(full[tr])) for tr in seeds for te in seeds if te != tr])
    out["cross_seed"]["raw_other_seed"] = summary([d.r2(full[te], full[tr]) for tr in seeds for te in seeds if te != tr])

    sharp = {}
    for s in seeds:
        p = G.fit(full[s])
        sharp[s] = {"a1": float(p[1]), "a2": float(p[3]), "width_v": float(W90 / p[1]), "width_w": float(W90 / p[3]),
                    "width_v_over_d1": float(W90 / p[1] / p[2]), "width_w_over_d2": float(W90 / p[3] / p[4])}
    out["sharpness"] = sharp

    T, _, _, _ = d.trajectories(args.model, args.split)
    Pm = d.points(T)
    Fm = G.frontier(Pm)
    lro = {}
    for r in rhos:
        tr, te = Pm[Pm[:, 3] != r], Pm[Pm[:, 3] == r]
        p = G.fit(G.frontier(tr))
        gap = te[:, 0] - d.prod((te[:, 1], te[:, 2]), *p)
        pt = pareto(te)
        g = pt[:, 0] - d.prod((pt[:, 1], pt[:, 2]), *p) if len(pt) else np.array([np.nan])
        lro[f"{r:g}"] = {"d1": float(p[2]), "d2": float(p[4]), "c": float(p[0]), "share_above_fit_by_5": float(np.mean(gap > 5)),
                         "frontier_point_gap_mean": float(np.nanmean(g)), "frontier_point_gap_max": float(np.nanmax(g)),
                         "r2_vs_all_rho": d.r2(Fm, G.surf(p))}
    out["leave_rho_out"] = lro

    if args.subsets:
        sub = {}
        for k in (1, 2, 3):
            res = []
            for S in itertools.combinations(rhos, k):
                try:
                    res.append((S, cross_seed(G, P, seeds, list(S))))
                except Exception:
                    continue
            res.sort(key=lambda x: -x[1]["r2"]["mean"])
            sub[k] = [{"rhos": list(S), **v} for S, v in (res if k == 1 else res[:10])]
        out["subsets"] = sub

    path = d.ROOT / "results" / args.model / "figures" / ("drift_frontier_checks.json" if args.split == "val" else f"drift_frontier_checks_{args.split}.json")
    json.dump(out, open(path, "w"), indent=1)
    cs = out["cross_seed"]
    print(f"{args.model} [{args.split}] cross-seed R²: all ρ {cs['all_rho']['r2']['mean']:.3f} ({cs['all_rho']['r2']['min']:.3f}–{cs['all_rho']['r2']['max']:.3f}) | "
          f"ρ = 1 only {cs['rho1_only']['r2']['mean']:.3f} ({cs['rho1_only']['r2']['min']:.3f}–{cs['rho1_only']['r2']['max']:.3f}) | "
          f"box {cs['box']['mean']:.3f} | raw other seed {cs['raw_other_seed']['mean']:.3f}")
    print(f"  all-ρ params {cs['all_rho']['params_mean']}\n  ρ=1 params {cs['rho1_only']['params_mean']}")
    print(path)


if __name__ == "__main__":
    main()
