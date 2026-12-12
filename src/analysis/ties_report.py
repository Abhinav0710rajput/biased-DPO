"""The ties baseline (matched + ties, Moya et al., ICML 2026) against the ρ grid; scores predictions T1–T3 (plan §3).

  cd src/analysis && python ties_report.py --model qwen3-4b

Ties runs: results/<model>/runs/ties<tie_weight>_lr<LR>_beta<β>_seed<s>/. Their loss is the ρ = 0 loss (matched pairs
CW > IW, CN > IN) plus tie pairs CW~CN and IW~IN, whose gaps are v + w and v − w (minimised at 0).

Three comparisons, all from quartet_scores.npz / token_r.npz:
  1. Same training budget (primary): each run's best-validation-u checkpoint, ties vs all 11 ρ, on val, test and SciQ;
     u, v, w, |v|, |w|, mean |tie gap|, matched-pair accuracy (mean of CW > IW and CN > IN), worst-case accuracy;
     full response and answer tokens only.
  2. Matched u (secondary, validation only, since only validation is scored densely): every ρ run's metrics
     interpolated linearly between evaluation steps to the first point where its val u reaches the ties runs' mean best
     val u. The ρ runs reach that u early in training, during their early decrease of v, so this comparison favours
     ties by construction; it is reported, not used for the headline.
  3. Position: v and w of the ties runs split into prefix / answer / after-answer / end token (as position.py does
     for the ρ grid; the ρ values are read from position_vw_beta<β>.json).
Writes results/<model>/figures/ties_beta<β>.json and ties_beta<β>.png.
"""

import argparse
import json
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from paper_figs import PLANE_RHOS, load_runs, over_steps, rho_colors, style
from plot_style import qlabel, rho_label, sym
from position import PARTS, token_parts, vw
from vw_by_rho import INK, MUTED, ROOT, SPLITS, rho_axis

from plot_style import BLUE, TIES_COLOR  # noqa: E402
TIES = TIES_COLOR          # the baseline; the ρ grid uses the shared ρ scale
RHO_LINE = BLUE
KEYS = ("u", "v", "w", "abs_v", "abs_w", "abs_tie", "matched_acc", "worst")


def stats(r):
    """r [..., N, 4] (order CW, CN, IW, IN) → per-step means over quartets."""
    CW, CN, IW, IN = np.moveaxis(r.astype(np.float64), -1, 0)
    u = 0.5 * (CW + CN) - 0.5 * (IW + IN)
    v = 0.5 * (CW + IW) - 0.5 * (CN + IN)
    w = 0.5 * (CW - IW) - 0.5 * (CN - IN)
    gaps = [u + w, u - w, u + v, u - v]                                  # CW>IW, CN>IN, CW>IN, CN>IW
    return {"u": u.mean(-1), "v": v.mean(-1), "w": w.mean(-1), "abs_v": np.abs(v).mean(-1),
            "abs_w": np.abs(w).mean(-1),
            "abs_tie": 0.5 * (np.abs(v + w) + np.abs(v - w)).mean(-1),     # mean |CW − CN| and |IW − IN|
            "matched_acc": 0.5 * ((gaps[0] > 0).mean(-1) + (gaps[1] > 0).mean(-1)),
            "worst": np.logical_and.reduce([g > 0 for g in gaps]).mean(-1)}


def load_ties(model, beta, lr):
    pat = re.compile(rf"^ties([0-9.]+)_lr{re.escape(lr)}_beta{re.escape(beta)}_seed(\d+)$")
    out = []
    for d in sorted((ROOT / "results" / model / "runs").iterdir()):
        m = pat.match(d.name)
        if m and (d / "summary.json").exists() and (d / "quartet_scores.npz").exists():
            z = np.load(d / "quartet_scores.npz")
            out.append({"seed": int(m.group(2)), "tie_weight": float(m.group(1)), "dir": d,
                        "best": json.load(open(d / "summary.json"))["best_val_u_step"], **{k: z[k] for k in z.files}})
    if not out:
        raise SystemExit("no finished ties runs")
    return out


def at_best(run, sp, score):
    steps = list(run[f"{sp}_steps"])
    return {k: float(x) for k, x in stats(run[f"{sp}_{score}"][steps.index(run["best"])]).items()}


def mean_sd(vals):
    x = np.array(vals, dtype=float)
    return {"mean": float(x.mean()), "sd": float(x.std(ddof=1)) if len(x) > 1 else None, "per_seed": x.tolist()}


def welch_t(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    se = np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    return float((a.mean() - b.mean()) / se) if se > 0 else float("inf")


def at_u(run, target):
    """Validation metrics interpolated to the first point where val u reaches target; None if it never does."""
    s = stats(run["val_full"])
    u, steps = s["u"], run["val_steps"]
    hit = np.flatnonzero(u >= target)
    if not len(hit):
        return None
    i = int(hit[0])
    if i == 0:
        f, j = 0.0, 0
    else:
        j = i - 1
        f = (target - u[j]) / (u[i] - u[j])
    return {"step": float(steps[j] + f * (steps[i] - steps[j])),
            **{k: float(s[k][j] + f * (s[k][i] - s[k][j])) for k in KEYS}}


def ties_position(ties, sp):
    per_seed = []
    for run in ties:
        t = np.load(run["dir"] / "token_r.npz")
        off = t[f"{sp}_offsets"]
        part = token_parts(t[f"{sp}_span"], off)
        r = t[f"{sp}_step{run['best']}"].astype(np.float64)
        row = {}
        for i, p in enumerate(PARTS):
            row[p] = vw(np.add.reduceat(np.where(part == i, r, 0.0), off[:-1]).reshape(-1, 4))
        row["full"] = vw(np.add.reduceat(r, off[:-1]).reshape(-1, 4))
        per_seed.append(row)
    return {p: {k: mean_sd([s[p][j] for s in per_seed]) for j, k in enumerate(("v", "w"))} for p in per_seed[0]}


def band(ax, m, label):
    ax.axhline(m["mean"], color=TIES, linewidth=2, linestyle="--", zorder=4, label=label)
    if m["sd"]:
        ax.axhspan(m["mean"] - m["sd"], m["mean"] + m["sd"], color=TIES, alpha=0.15, linewidth=0, zorder=2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--beta", default="0.1")
    ap.add_argument("--lr", default="5e-06")
    args = ap.parse_args()
    grid = load_runs(args.model, args.beta, args.lr)
    rhos = list(grid)
    ties = load_ties(args.model, args.beta, args.lr)
    tw = sorted({t["tie_weight"] for t in ties})
    if len(tw) != 1:
        raise SystemExit(f"more than one tie_weight among the ties runs: {tw}")
    figdir = ROOT / "results" / args.model / "figures"

    # 1. same budget
    budget = {}
    for score in ("full", "span"):
        for sp in SPLITS:
            cell = {"ties": {k: mean_sd([at_best(t, sp, score)[k] for t in ties]) for k in KEYS}}
            for r in rhos:
                cell[f"{r:g}"] = {k: mean_sd([at_best(x, sp, score)[k] for x in grid[r]]) for k in KEYS}
            budget.setdefault(score, {})[sp] = cell

    # 2. matched u (validation)
    target = float(np.mean([at_best(t, "val", "full")["u"] for t in ties]))
    matched = {"target_val_u": target, "ties": budget["full"]["val"]["ties"]}
    for r in rhos:
        pts = [at_u(x, target) for x in grid[r]]
        matched[f"{r:g}"] = (None if any(p is None for p in pts)
                             else {k: mean_sd([p[k] for p in pts]) for k in ("step",) + KEYS})

    # 3. position
    pos_rho = json.load(open(figdir / f"position_vw_beta{args.beta}.json"))["values"]
    position = {sp: {"ties": ties_position(ties, sp),
                     "rho": {p: {k: pos_rho[sp][p][k] for k in ("v", "w")} for p in pos_rho[sp]}} for sp in SPLITS}

    # predictions (validation, full response, same budget)
    V, R1 = budget["full"]["val"]["ties"], budget["full"]["val"]["0.01"]
    preds = {
        "T1": {"claim": "ties |v| <= |v| at rho 0.01", "ties": V["abs_v"]["mean"], "rho0.01": R1["abs_v"]["mean"],
               "welch_t": welch_t(V["abs_v"]["per_seed"], R1["abs_v"]["per_seed"]),
               "holds": V["abs_v"]["mean"] <= R1["abs_v"]["mean"]},
        "T2": {"claim": "ties |w| < |w| at rho 0.01", "ties": V["abs_w"]["mean"], "rho0.01": R1["abs_w"]["mean"],
               "welch_t": welch_t(V["abs_w"]["per_seed"], R1["abs_w"]["per_seed"]),
               "holds": V["abs_w"]["mean"] < R1["abs_w"]["mean"]},
        "T3": {"claim": "ties matched-pair accuracy < at rho 0.01", "ties": V["matched_acc"]["mean"],
               "rho0.01": R1["matched_acc"]["mean"],
               "welch_t": welch_t(V["matched_acc"]["per_seed"], R1["matched_acc"]["per_seed"]),
               "holds": V["matched_acc"]["mean"] < R1["matched_acc"]["mean"]},
    }

    for p in preds.values():
        p["diff"] = p["ties"] - p["rho0.01"]
    out = {"model": args.model, "beta": args.beta, "lr": args.lr, "tie_weight": tw[0],
           "ties_runs": {t["dir"].name: {"best_val_u_step": int(t["best"])} for t in ties},
           "rho_seeds": {f"{r:g}": [x["seed"] for x in grid[r]] for r in rhos},
           "same_budget": budget, "matched_u_val": matched, "position": position, "predictions": preds}
    json.dump(out, open(figdir / f"ties_beta{args.beta}.json", "w"), indent=1)

    # ------------------------------------------------------------------ figure (validation)
    head = (f"{args.model}, β = {args.beta}, LR {args.lr}; HaluEval validation, full response. ρ grid: 3 seeds per ρ; "
            f"matched + ties (tie_weight {tw[0]:g}): {len(ties)} seeds.")
    fig, axes = plt.subplots(2, 3, figsize=(7.4, 5.0))
    vb = budget["full"]["val"]
    panels = (("abs_v", f"|{sym('v')}|", f"|{sym('v')}| (nats, change from untrained)"),
              ("abs_w", f"|{sym('w')}|", f"|{sym('w')}| (nats, change from untrained)"),
              ("matched_acc", "Matched-pair accuracy", "Matched-pair accuracy"),
              ("worst", "Worst-case accuracy", "Worst-case accuracy"))
    for ax, letter, (k, title, ylabel) in zip([axes[0, 0], axes[0, 1], axes[0, 2], axes[1, 0]], "abcd", panels):
        y = [vb[f"{r:g}"][k]["mean"] for r in rhos]
        e = [vb[f"{r:g}"][k]["sd"] or 0 for r in rhos]
        ax.errorbar(rhos, y, yerr=e, color=RHO_LINE, marker="o", markersize=3, linewidth=1.2, capsize=1.5,
                    elinewidth=0.8, label="matched + crossed (ρ)", zorder=3)
        band(ax, vb["ties"][k], "matched + ties (ρ = 0)")
        style(ax, title, ylabel=ylabel, letter=letter)
        rho_axis(ax, rhos)
        if k in ("abs_v", "abs_w"):
            ax.set_ylim(bottom=0)
        else:                       # accuracies: a fixed range, so differences of 0.001 do not look like trends
            ax.set_ylim(0.6 if k == "worst" else 0.95, 1.0)
    axes[0, 0].legend(frameon=False, fontsize=6.5, loc="best")

    ax = axes[1, 1]                                                   # (v, w) plane at the best checkpoint
    col = rho_colors(rhos)
    pv = [vb[f"{r:g}"]["v"]["mean"] for r in rhos]
    pw = [vb[f"{r:g}"]["w"]["mean"] for r in rhos]
    ax.plot(pv, pw, color=MUTED, linewidth=1, zorder=2)
    for r, a, b in zip(rhos, pv, pw):
        ax.scatter(a, b, color=col[r], s=14, edgecolor="white", linewidth=0.5, zorder=3)
        if r in PLANE_RHOS:
            ax.annotate(rho_label(r), (a, b), textcoords="offset points", xytext=(4, 4), fontsize=6, color=INK)
    for t in ties:
        s = at_best(t, "val", "full")
        ax.scatter(s["v"], s["w"], color=TIES, marker="D", s=12, edgecolor="white", linewidth=0.4, zorder=4)
    ax.scatter(vb["ties"]["v"]["mean"], vb["ties"]["w"]["mean"], color=TIES, marker="D", s=30, edgecolor=INK,
               linewidth=0.6, zorder=5, label="matched + ties (seeds; mean outlined)")
    ax.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
    ax.axvline(0, color=MUTED, linewidth=0.8, zorder=1)
    ax.legend(frameon=False, fontsize=6.5, loc="center left")
    style(ax, f"({sym('v')}, {sym('w')}) at the best checkpoint", f"{sym('v')} (nats, change from untrained)",
          f"{sym('w')} (nats, change from untrained)", "e")

    ax = axes[1, 2]                                                   # trade-off along training
    for r in [r for r in PLANE_RHOS if r in grid]:
        _, u = over_steps(grid[r], "val", "u")
        _, wc = over_steps(grid[r], "val", "worst")
        ax.plot(u, wc, color=col[r], linewidth=1.1, zorder=3, label=rho_label(r))
    common = sorted(set.intersection(*(set(t["val_steps"].tolist()) for t in ties)))
    tu, twc = [], []
    for t in ties:
        idx = [list(t["val_steps"]).index(s) for s in common]
        s = stats(t["val_full"][idx])
        tu.append(s["u"]), twc.append(s["worst"])
    ax.plot(np.mean(tu, 0), np.mean(twc, 0), color=TIES, linewidth=1.6, zorder=4, label="matched + ties")
    ax.axvline(target, color=TIES, linewidth=0.8, linestyle=":", zorder=1)
    ax.legend(frameon=False, fontsize=6, loc="lower right")
    style(ax, "Along training", f"{sym('u')} (nats, change from untrained)", "Worst-case accuracy", "f")
    fig.tight_layout()
    fig.savefig(figdir / f"ties_beta{args.beta}.png", dpi=300)
    fig.savefig(str(figdir / f"ties_beta{args.beta}.png")[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
    plt.close(fig)

    # ------------------------------------------------------------------ printout
    show = [0, 0.001, 0.003, 0.01, 0.02, 0.25, 1]
    for score in ("full", "span"):
        for sp in SPLITS:
            b = budget[score][sp]
            print(f"\n[{score}] {SPLITS[sp]}: same budget (mean ± SD over seeds)")
            print(f"  {'':8s}" + "".join(f"{k:>14s}" for k in KEYS))
            for name in ["ties"] + [f"{r:g}" for r in show if r in grid]:
                print(f"  {('ties' if name == 'ties' else 'ρ ' + name):8s}" + "".join(
                    f"{b[name][k]['mean']:8.3f}±{(b[name][k]['sd'] or 0):5.3f}" if k.endswith("acc") or k == "worst"
                    else f"{b[name][k]['mean']:8.2f}±{(b[name][k]['sd'] or 0):5.2f}" for k in KEYS))
    print(f"\nmatched u (val u = {target:.1f}):")
    for name in ["ties"] + [f"{r:g}" for r in show if r in grid]:
        m = matched[name]
        if m is None:
            print(f"  ρ {name}: never reaches u {target:.1f}")
            continue
        st = f"step {m['step']['mean']:6.0f}" if "step" in m else "best ckpt  "
        print(f"  {('ties' if name == 'ties' else 'ρ ' + name):8s} {st}  " + "  ".join(
            f"{k} {m[k]['mean']:.3f}" if k.endswith("acc") or k == "worst" else f"{k} {m[k]['mean']:.1f}"
            for k in ("u", "v", "w", "abs_v", "abs_w", "worst")))
    print("\nposition (ties, val):", {p: (round(d["v"]["mean"], 2), round(d["w"]["mean"], 2))
                                      for p, d in position["val"]["ties"].items()})
    for k, p in preds.items():
        print(f"{k}: {p['claim']}: ties {p['ties']:.4f} vs {p['rho0.01']:.4f}, difference {p['diff']:+.4f} "
              f"(Welch t {p['welch_t']:.1f}) → direction {'as predicted' if p['holds'] else 'opposite'}")
    for f in (f"ties_beta{args.beta}.json", f"ties_beta{args.beta}.png"):
        print((figdir / f).relative_to(ROOT))


if __name__ == "__main__":
    main()
