"""Every number in Docs/v_hyperbola_notes.md §1 and §3.1 that comes from the training runs (the force-probe numbers come
from force_probe_report.py):

  cd src/analysis && python v_hyperbola_numbers.py --model qwen3-4b

1. The curves of v and w against ρ at the best-validation-u checkpoint:

  v(ρ) = floor + (v₀ − floor) / (1 + ρ/ρ½)          all ρ
  w(ρ) = w₀ + Δ · ρ / (ρ + ρ_w)                     ρ ≤ 0.25 (above that w turns back, mostly on the period token)

Both are linear in two parameters once the half-point is fixed, so the half-point is found on a fine log grid and the
other two by exact least squares. Unweighted fit to the per-ρ means over seeds. Also fitted to seed 0 alone, so the
seed-0-only numbers quoted before seeds 1–2 existed can be compared with the all-seed fit.
2. The early dip: validation v at step 100 (and ρ = 0 at steps 400 and 2025), mean over seeds.
3. Prefix squeezing: per-token r on prefix tokens at ρ = 0 and ρ = 0.02 (validation, best checkpoint, mean over seeds),
   binned by the untrained model's log π_ref, warm vs neutral, and the share of prefix tokens below −4 nats.
Writes results/<model>/figures/v_hyperbola_numbers_beta<β>.json.
"""

import argparse
import json
import re

import numpy as np

from position import token_parts
from vw_by_rho import ROOT, SPLITS, collect

BINS = [-np.inf, -8, -4, -2, -1, -0.1, np.inf]
BIN_NAMES = ["< −8", "−8 … −4", "−4 … −2", "−2 … −1", "−1 … −0.1", "> −0.1"]

GRID = np.exp(np.linspace(np.log(1e-6), np.log(10), 20001))


def fit(rho, y, shape):
    """Least squares for y = a + b·shape(ρ, h) over the grid of h; returns (h, a, b, residuals)."""
    best = None
    for h in GRID:
        X = np.stack([np.ones_like(rho), shape(rho, h)], 1)
        coef, *_ = np.linalg.lstsq(X, y, rcond=None)
        res = y - X @ coef
        sse = float(res @ res)
        if best is None or sse < best[0]:
            best = (sse, h, coef, res)
    return best[1], best[2], best[3]


def fit_v(rho, v):
    h, (a, b), res = fit(rho, v, lambda r, h: 1.0 / (1.0 + r / h))      # v = floor + (v₀ − floor)·g
    return {"v0": float(a + b), "floor": float(a), "rho_half": float(h), "max_abs_err": float(np.abs(res).max()),
            "residuals": {f"{r:g}": float(e) for r, e in zip(rho, res)}}


def fit_w(rho, w, cap=0.25):
    m = rho <= cap
    h, (a, b), res = fit(rho[m], w[m], lambda r, h: r / (r + h))
    return {"w0": float(a), "delta": float(b), "rho_w": float(h), "max_abs_err": float(np.abs(res).max()),
            "fit_range": f"rho <= {cap:g}", "residuals": {f"{r:g}": float(e) for r, e in zip(rho[m], res)}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--beta", default="0.1")
    ap.add_argument("--lr", default="5e-06")
    args = ap.parse_args()
    rows = collect(args.model, args.beta, args.lr)
    out = {}
    for sp in SPLITS:
        rhos = sorted(r for s, r in rows if s == sp)
        for label, pick in (("all_seeds", lambda runs: runs), ("seed0", lambda runs: [x for x in runs if x["seed"] == 0])):
            sel = {r: pick(rows[(sp, r)]) for r in rhos}
            rr = np.array([r for r in rhos if sel[r]])
            v = np.array([np.mean([x["v"] for x in sel[r]]) for r in rr])
            w = np.array([np.mean([x["w"] for x in sel[r]]) for r in rr])
            out.setdefault(sp, {})[label] = {"n_seeds": {f"{r:g}": len(sel[r]) for r in rr},
                                             "v": fit_v(rr, v), "w": fit_w(rr, w)}
            f = out[sp][label]
            print(f"{sp:9s} {label:9s}: v₀ {f['v']['v0']:7.2f}  floor {f['v']['floor']:6.2f}  ρ½ {f['v']['rho_half']:.5f}  "
                  f"max err {f['v']['max_abs_err']:.2f} | w₀ {f['w']['w0']:5.2f}  Δ {f['w']['delta']:5.2f}  "
                  f"ρ_w {f['w']['rho_w']:.4f}  max err {f['w']['max_abs_err']:.2f}")
    runs_dir = ROOT / "results" / args.model / "runs"
    pat = re.compile(rf"^rho([0-9.]+)_lr{re.escape(args.lr)}_beta{re.escape(args.beta)}_seed(\d+)$")
    finished = [(float(m.group(1)), d) for d in sorted(runs_dir.iterdir())
                if (m := pat.match(d.name)) and (d / "summary.json").exists()]

    def val_v(rho, step):
        vals = [r["v"] for x, d in finished if x == rho for r in map(json.loads, open(d / "eval_log.jsonl"))
                if r["split"] == "val" and r["step"] == step and not r.get("posthoc_adapter")]
        return {"mean": float(np.mean(vals)), "n_seeds": len(vals)} if vals else None

    out["dip"] = {"step100": {f"{r:g}": val_v(r, 100) for r in sorted({x for x, _ in finished})},
                  "rho0": {str(s): val_v(0.0, s) for s in (100, 400, 2025)}}
    print("val v at step 100:", {k: round(v["mean"], 1) for k, v in out["dip"]["step100"].items() if v})

    ref = np.load(ROOT / "results" / args.model / "setup" / "reference_tokens.npz")
    lp, off = ref["val_logp"].astype(np.float64), ref["val_offsets"]
    resp = np.repeat(np.arange(len(off) - 1), np.diff(off)) % 4            # CW, CN, IW, IN
    for rho_sq in (0.0, 0.02):
        sq = {"warm": [], "neutral": []}, {"warm": [], "neutral": []}
        for rho, d in finished:
            if rho != rho_sq:
                continue
            t = np.load(d / "token_r.npz")
            assert np.array_equal(t["val_offsets"], off), "token_r and the reference cache are not aligned"
            r = t[f"val_step{json.load(open(d / 'summary.json'))['best_val_u_step']}"].astype(np.float64)
            prefix = token_parts(t["val_span"], off) == 0
            for tone, idx in (("warm", (0, 2)), ("neutral", (1, 3))):
                m = prefix & np.isin(resp, idx)
                b = np.digitize(lp[m], BINS) - 1
                sq[0][tone].append([float(r[m][b == k].mean()) for k in range(len(BIN_NAMES))])
                sq[1][tone].append(float(np.mean(lp[m] < -4)))
        out[f"prefix_squeeze_rho{rho_sq:g}"] = {"bins_log_pi_ref": BIN_NAMES, "n_seeds": len(sq[1]["warm"]),
                                               **{t: {"mean_r": np.mean(sq[0][t], 0).tolist(),
                                                      "share_below_minus4": float(np.mean(sq[1][t]))} for t in sq[0]}}
        for t in sq[0]:
            print(f"prefix r at ρ = {rho_sq:g}, {t:7s}:", np.round(np.mean(sq[0][t], 0), 1),
                  f"| share of prefix tokens below −4 nats {np.mean(sq[1][t]):.3f}")
    path = ROOT / "results" / args.model / "figures" / f"v_hyperbola_numbers_beta{args.beta}.json"
    json.dump(out, open(path, "w"), indent=1)
    print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
