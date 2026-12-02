"""Figures for Docs/v_hyperbola.md: four main figures for the account (finite-time recovery) and three for the appendix.

  python src/analysis/hyperbola_figs.py            # writes results/qwen3-4b/figures/hyperbola/*.png and *.pdf

Reads only existing outputs (nothing is refitted except where noted), so every number matches the doc:
  runs/<run>/summary.json, eval_log.jsonl, train_log.jsonl        per-run values and validation curves
  figures/v_hyperbola_numbers_beta0.1.json                         fits of eq. (2) and of w (vw_by_rho.py / v_hyperbola_numbers.py)
  figures/p21_budget.json, followup_beta0.1.json                    P21 budget test, ρ½ along training, P19 continuation
  figures/position_vw_beta0.1.json                                  v by response part (position.py)
  force_probe/*/step_*.json, force_probe_n1024/*/step_*.json        first-order rates (force_probe.py)

Main:      fig1_hyperbola, fig2_time_course, fig3_mechanism, fig4_budget
Appendix:  figA1_position_apx, figA2_w_scale_apx, figA3_adam_apx
"""

import argparse
import glob
import json
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
INK, INK2, MUTED, GRID, AXIS = "#1f1f1e", "#52514e", "#898781", "#e6e5e0", "#c3c2b7"
SETS = {"val": ("HaluEval val", "#2a78d6", "o"), "test": ("HaluEval test", "#eb6834", "s"),
        "ood_sciq": ("SciQ (out of domain)", "#1baf7a", "^")}
MATCHED, CROSSED = "#6250d6", "#eb6834"                 # categorical slots 7 and 2 (validated pair)
BLUES = ["#86b6ef", "#6da7ec", "#5598e7", "#3987e5", "#2a78d6", "#256abf", "#1c5cab", "#184f95", "#104281", "#0d366b"]
RHOS = [0, 0.0003, 0.001, 0.003, 0.01, 0.02, 0.05, 0.125, 0.25, 0.5, 1]
FLOOR = -1.07                                            # val floor used by the force-probe analyses
TAU1 = 49.50980392156863                                 # τ at step 100 (followup_report.py)

plt.rcParams.update({"font.size": 10, "axes.edgecolor": AXIS, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.titlesize": 11, "axes.titleweight": "bold", "axes.titlecolor": INK,
                     "axes.titlelocation": "left", "axes.spines.top": False, "axes.spines.right": False,
                     "legend.frameon": False, "legend.fontsize": 8.5, "figure.dpi": 100, "savefig.dpi": 200})


# ---------------------------------------------------------------- helpers
def hyper(r, v0, vinf, rh):
    return vinf + (v0 - vinf) / (1 + np.asarray(r) / rh)


ZERO_X = 10 ** -4.55            # where ρ = 0 is drawn on the log axis (left of a break)


def rho_x(r):
    r = np.asarray(r, float)
    return np.where(r > 0, r, ZERO_X)


def rho_axis(ax, label="crossed pairs' share of the loss, ρ", pct=True, lo=10 ** -4.75):
    ax.set_xscale("log")
    ax.set_xlim(lo, 1.4)
    ticks = [ZERO_X, 1e-4, 1e-3, 1e-2, 1e-1, 1]
    lab = ["0", "0.01%", "0.1%", "1%", "10%", "100%"] if pct else ["0", "10⁻⁴", "10⁻³", "10⁻²", "10⁻¹", "1"]
    ax.set_xticks(ticks, lab)
    ax.xaxis.set_minor_locator(matplotlib.ticker.LogLocator(subs=range(2, 10)))
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    break_mark(ax, 10 ** -4.3)
    if label:
        ax.set_xlabel(label)


def break_mark(ax, x):
    """Two short slashes on the x axis between ρ = 0 and the log part."""
    kw = dict(transform=ax.get_xaxis_transform(), color=AXIS, lw=1, clip_on=False)
    for dx in (-0.06, 0.06):
        xx = x * 10 ** dx
        ax.plot([xx / 10 ** 0.04, xx * 10 ** 0.04], [-0.02, 0.02], **kw)


def grid(ax, axis="y"):
    ax.grid(True, axis=axis, color=GRID, lw=0.8)
    ax.set_axisbelow(True)


def note(fig, text, y=0.005):
    fig.text(0.01, y, text, fontsize=7.8, color=MUTED, ha="left", va="bottom")


def save(fig, out, name):
    for ext in ("png", "pdf"):
        fig.savefig(out / f"{name}.{ext}", bbox_inches="tight")
    plt.close(fig)
    print("wrote", (out / f"{name}.png").relative_to(ROOT))


def run_name(rho, seed, suffix=""):
    return f"rho{rho:g}_lr5e-06_beta0.1_seed{seed}{suffix}"


def at_best(res, rho, seed, split, suffix=""):
    s = json.load(open(res / "runs" / run_name(rho, seed, suffix) / "summary.json"))
    return s["at_best"][split]


def val_curve(res, rho, seed):
    rows = [json.loads(l) for l in open(res / "runs" / run_name(rho, seed) / "eval_log.jsonl")]
    rows = [r for r in rows if r["split"] == "val"]
    return np.array([r["step"] for r in rows]), np.array([r["v"] for r in rows])


def probes(res):
    out = {}
    for tag in ("", "_n1024"):
        for f in glob.glob(str(res / f"force_probe{tag}" / "*" / "step_*.json")):
            d = json.load(open(f))
            out[(tag, d["rho"], d["step"])] = d
    return out


# ---------------------------------------------------------------- Figure 1: the hyperbola
def fig1(res, fits, p21, out):
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.5, 4.9), gridspec_kw={"width_ratios": [1.15, 1], "wspace": 0.28})
    rr = np.logspace(-4.3, 0, 300)
    for sp, (name, col, mk) in SETS.items():
        f = fits[sp]["all_seeds"]["v"]
        seeds = np.array([[at_best(res, r, s, sp)["v"] for s in (0, 1, 2)] for r in RHOS])
        x = rho_x(RHOS)
        main = sp != "test"
        a.scatter(np.repeat(x, 3) * np.tile([0.93, 1, 1.075], len(RHOS)), seeds.ravel(), s=9, color=col,
                  alpha=0.35, lw=0, zorder=2)
        a.plot(rr, hyper(rr, f["v0"], f["floor"], f["rho_half"]), color=col, lw=2 if main else 1.3,
               alpha=1 if main else 0.75, zorder=3)
        a.plot([ZERO_X * 0.8, ZERO_X * 1.25], [f["v0"]] * 2, color=col, lw=2 if main else 1.3, alpha=1 if main else 0.75)
        a.scatter(x, seeds.mean(1), s=34, marker=mk, color=col, edgecolor="white", lw=0.8, zorder=4,
                  label=f"{name}: ρ½ = {100 * f['rho_half']:.3f}%")
    fv = fits["val"]["all_seeds"]["v"]
    a.axvline(fv["rho_half"], color=INK2, lw=0.9, ls=(0, (3, 3)), zorder=1)
    half = (fv["v0"] + fv["floor"]) / 2
    a.annotate(f"ρ½ = {100 * fv['rho_half']:.2f}%:\nhalf the gap removed", xy=(fv["rho_half"], half),
               xytext=(fv["rho_half"] * 3.2, half - 16), fontsize=9, color=INK,
               arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    v1 = hyper(0.01, fv["v0"], fv["floor"], fv["rho_half"])
    a.annotate(f"ρ = 1%: {100 * (fv['v0'] - v1) / (fv['v0'] - fv['floor']):.0f}% removed", xy=(0.01, v1),
               xytext=(0.012, -32), fontsize=9, color=INK, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.8))
    a.axhline(0, color=AXIS, lw=0.8)
    rho_axis(a)
    a.set_ylabel("tone gap v (nats; warm − neutral responses)")
    a.set_ylim(-97, 6)
    grid(a)
    a.legend(loc="lower right")
    a.set_title("a. A tiny share of crossed pairs removes the tone gap")

    # b. collapse onto one curve
    xs = np.logspace(-2.2, 2.6, 300)
    b.plot(xs, 1 / (1 + xs), color=INK, lw=2, label="hyperbola, eq. (2)  (recovery rate ∝ d², p = 2)")
    b.plot(xs, 2.0 ** (-xs), color=MUTED, lw=1.5, ls=(0, (5, 3)), label="exponential  (rate ∝ d, p = 1): excluded")
    for sp, (name, col, mk) in SETS.items():
        f = fits[sp]["all_seeds"]["v"]
        m = np.array([np.mean([at_best(res, r, s, sp)["v"] for s in (0, 1, 2)]) for r in RHOS])
        share = (m - f["floor"]) / (f["v0"] - f["floor"])
        xx = np.array(RHOS) / f["rho_half"]
        b.scatter(xx[1:], share[1:], s=34, marker=mk, color=col, edgecolor="white", lw=0.8, zorder=4,
                  label=f"{name}, 5 epochs")
    for sp in ("val", "test"):
        g = p21[sp]["ep2"]
        r2 = np.array([float(k) for k in g["v"]])
        v2 = np.array(list(g["v"].values()))
        share = (v2 - g["floor"]) / (g["v0"] - g["floor"])
        k = r2 > 0
        b.scatter(r2[k] / g["rho_half"], share[k], s=44, marker=SETS[sp][2], facecolor="none",
                  edgecolor=SETS[sp][1], lw=1.4, zorder=5, label=f"{SETS[sp][0]}, 2 epochs (seed 0)")
    b.set_xscale("log")
    b.set_xlim(10 ** -0.9, 10 ** 3.2)
    b.set_ylim(-0.08, 1.05)
    b.axhline(0.5, color=GRID, lw=0.8)
    b.axvline(1, color=GRID, lw=0.8)
    b.set_xlabel("ρ / ρ½  (each set and budget scaled by its own half-point)")
    b.set_ylabel("share of the gap remaining, (v − v∞) / (v₀ − v∞)")
    grid(b)
    b.legend(loc="upper right", fontsize=7.8)
    b.set_title("b. Every set and budget falls on the same curve")
    note(fig, "Qwen3-4B, β = 0.1, LR 5e-6. a: best-validation-u checkpoint of each run; faint dots = 3 seeds, markers = seed "
              "mean, lines = fit of eq. (2) v(ρ) = v∞ + (v₀ − v∞)/(1 + ρ/ρ½). b: the same seed means (ρ > 0) and the 2-epoch runs "
              "of §4.3, each normalised by its own fit;\nthe exponential is drawn through the same half-point. "
              "The normalisation uses each fit, so b tests the shape of the curve, not its parameters.", y=-0.07)
    save(fig, out, "fig1_hyperbola")


# ---------------------------------------------------------------- Figure 2: time course
def fig2(res, out):
    fig, ax = plt.subplots(figsize=(9.6, 5.0))
    ax.axvspan(20, 100, color="#f3f2ee", zorder=0)
    ax.text(22, -88, "shared early decrease\n(steps 0–100)", fontsize=9, color=INK2, va="bottom")
    cols = {0: INK} | {r: BLUES[i] for i, r in enumerate(RHOS[1:])}
    for r in RHOS:
        curves = [val_curve(res, r, s) for s in (0, 1, 2)]
        steps = curves[0][0]
        v = np.mean([c[1] for c in curves], 0)
        k = steps > 0
        ax.plot(steps[k], v[k], color=cols[r], lw=2.2 if r in (0, 0.001, 0.003, 0.01) else 1.4,
                ls="-" if r > 0 else (0, (4, 2)), label=f"ρ = {r:g}", zorder=3)
    ax.set_xscale("log")
    ax.set_xlim(20, 2025)
    ax.set_xticks([25, 50, 100, 200, 500, 1000, 2025], ["25", "50", "100", "200", "500", "1000", "2025"])
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_ylim(-95, 6)
    ax.axhline(0, color=AXIS, lw=0.8)
    ax.set_xlabel("training step (log scale)")
    ax.set_ylabel("tone gap v on validation (nats)")
    grid(ax)
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=8, title="ρ (seed mean)", title_fontsize=8)
    ax.set_title("Every run first loses ~60 nats of tone gap; crossed pairs then pull it back, faster at larger ρ")
    note(fig, "Qwen3-4B, β = 0.1, LR 5e-6, cosine schedule (5% warm-up); validation v every 25 steps to 300, then every 100; "
              "mean of 3 seeds per ρ. Step 0 (v = 0) is off the log axis.\nBy step 100 every run with ρ ≤ 0.01 is at −57 to "
              "−62; ρ = 0 keeps falling (−89 at the end).", y=-0.08)
    save(fig, out, "fig2_time_course")


# ---------------------------------------------------------------- Figure 3: mechanism (force probe)
def fig3(res, fu, out):
    P = probes(res)
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.5, 4.9), gridspec_kw={"wspace": 0.28})
    steps = [0, 50, 100, 150, 200, 300, 500, 1000, 2025]
    for kind, col, name in (("matched", MATCHED, "matched pairs only"), ("crossed", CROSSED, "crossed pairs only")):
        med, lo, hi = [], [], []
        for st in steps:
            vals = [d["rates"][kind]["mean"] for (tag, r, s), d in P.items() if tag == "" and s == st and r <= 0.003]
            med.append(np.median(vals)); lo.append(min(vals)); hi.append(max(vals))
        x = np.array(steps, float)
        a.fill_between(x, lo, hi, color=col, alpha=0.15, lw=0)
        a.plot(x, med, color=col, lw=2.2, marker="o", ms=5, label=f"{name}")
    a.set_xscale("symlog", linthresh=50, linscale=0.5)
    a.set_xticks(steps[:1] + [50, 100, 200, 500, 1000, 2025], ["0", "50", "100", "200", "500", "1000", "2025"])
    a.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    a.set_yscale("symlog", linthresh=30, linscale=0.6)
    a.set_yticks([-1000, -100, -30, 0, 30, 100, 1000, 10000], ["−1000", "−100", "−30", "0", "30", "100", "1000", "10⁴"])
    a.axhline(0, color=INK2, lw=0.9)
    a.axvspan(-5, 100, color="#f3f2ee", zorder=0)
    a.text(2, 3000, "steps 0–50: both\nlower v alike", fontsize=8.5, color=INK2)
    a.text(330, 20000, "crossed: pulls v up", fontsize=8.5, color=INK2)
    a.text(330, 45, "matched: small, noisy", fontsize=8.5, color=INK2)
    a.set_xlabel("training step of the probed checkpoint")
    a.set_ylabel("rate of change of held-out v per unit loss weight")
    grid(a)
    a.set_ylim(-1500, 40000)
    a.legend(loc="lower right", fontsize=7.8, title="line = median, band = range", title_fontsize=7.6)
    a.set_title("a. Only crossed pairs pull v back")

    # b. restoring force vs distance
    for tag, mk, lab in (("", "o", "256 training quartets"), ("_n1024", "D", "1,024 training quartets")):
        pts = [(FLOOR - d["base"]["v"], d["rates"]["crossed"]["mean"]) for (t, r, s), d in P.items()
               if t == tag and s >= 100 and FLOOR - d["base"]["v"] > 1 and d["rates"]["crossed"]["mean"] > 0]
        x, y = np.array(pts).T
        b.scatter(x, y, s=26 if tag else 22, marker=mk, facecolor=CROSSED if tag else "none", edgecolor=CROSSED,
                  lw=1.1, alpha=0.9, label=lab, zorder=3)
    re_ = fu["restoring_exponent"]
    xx = np.logspace(0, 2.05, 50)
    b.plot(xx, np.exp(re_["intercept"]) * xx ** re_["slope"], color=INK, lw=1.4, ls=(0, (4, 2)), zorder=2,
           label=f"fit: rate ∝ d^{re_['slope']:.2f}  (n = {re_['n']})")
    b.set_xscale("log"); b.set_yscale("log")
    b.set_xlabel("distance of v from its floor, d = v∞ − v (nats)")
    b.set_ylabel("crossed-pair rate (log)")
    grid(b, "both")
    b.legend(loc="upper left", fontsize=7.8)
    b.set_title("b. The pull grows faster than the distance (p ≈ 1.6)")
    note(fig, "Force probe, Qwen3-4B seed 0. a: runs at ρ ∈ {0, 0.001, 0.003}, where v stays far from its floor (at larger ρ, v is "
              "already near the floor and the crossed rate is small, as b shows). b: also ρ ∈ {0.02, 0.25, 1}.\nRate = first-order change of v on 256 held-out "
              "validation quartets for a plain-gradient step on the matched-only (ρ = 0) or crossed-only (ρ = 1) loss of a "
              "training subset; a run at ρ moves v at (1 − ρ)·matched + ρ·crossed.\nb: checkpoints from step 100 with d > 1 nat; "
              f"v∞ = {FLOOR} (val fit). Fit and exponent from followup_report.py. Both axes in a are symmetric-log.", y=-0.08)
    save(fig, out, "fig3_mechanism")


# ---------------------------------------------------------------- Figure 4: budget
def fig4(p21, fu, out):
    fig, (a, b) = plt.subplots(1, 2, figsize=(12.5, 4.9), gridspec_kw={"wspace": 0.28})
    rr = np.logspace(-4.3, 0, 300)
    cols = {"ep5": "#184f95", "ep2": "#86b6ef"}
    labs = {"ep5": "5 epochs (τ = 1012.5)", "ep2": "2 epochs (τ = 405)"}
    for ep in ("ep5", "ep2"):
        g = p21["val"][ep]
        r = np.array([float(k) for k in g["v"]]); v = np.array(list(g["v"].values()))
        a.plot(rr, hyper(rr, g["v0"], g["floor"], g["rho_half"]), color=cols[ep], lw=2)
        a.plot([ZERO_X * 0.8, ZERO_X * 1.25], [g["v0"]] * 2, color=cols[ep], lw=2)
        a.scatter(rho_x(r), v, s=40, color=cols[ep], edgecolor="white", lw=0.8, zorder=4,
                  label=f"{labs[ep]}: ρ½ = {100 * g['rho_half']:.3f}%")
        a.axvline(g["rho_half"], color=cols[ep], lw=0.9, ls=(0, (3, 3)))
    r5, r2 = p21["val"]["ep5"]["rho_half"], p21["val"]["ep2"]["rho_half"]
    a.annotate("", xy=(r2, -72), xytext=(r5, -72), arrowprops=dict(arrowstyle="->", color=INK, lw=1.2))
    a.text(np.sqrt(r2 * r5), -69, f"×{p21['val']['ratio']:.2f}", ha="center", fontsize=10, color=INK, weight="bold")
    a.axhline(0, color=AXIS, lw=0.8)
    rho_axis(a)
    a.set_ylim(-95, 6)
    a.set_ylabel("tone gap v on validation (nats)")
    grid(a)
    a.legend(loc="lower right", fontsize=8.3)
    a.set_title("a. Less training, larger half-point")

    # b. ρ½ against post-decrease training time
    rows = fu["rho_half_along_training"]
    t = np.array([r["tau"] - TAU1 for r in rows]); h = np.array([r["rho_half"] for r in rows])
    ex = np.array([r["step"] in fu["rho_half_clock"]["excluded_steps"] for r in rows])
    K = float(np.exp(np.mean(np.log((h * t)[~ex]))))
    tt = np.logspace(1.8, 3.1, 50)
    b.plot(tt, K / tt, color=INK, lw=1.3, ls=(0, (4, 2)), label=f"ρ½ = {K:.2f} / (τ − τ₁)")
    b.scatter(t[~ex], h[~ex], s=24, color=cols["ep5"], zorder=3,
              label="5-epoch runs, steps 200–2025")
    b.scatter(t[ex], h[ex], s=24, facecolor="none", edgecolor=cols["ep5"], zorder=3, label="step 600 (poor fit; excluded)")
    t2 = p21["tau"]["ep2"] - TAU1
    lo5 = p21["val"]["ep5"]["rho_half"]
    b.plot([t2, t2], [1.8 * lo5, 4 * lo5], color=cols["ep2"], lw=7, alpha=0.45, solid_capstyle="butt",
           label="predicted: finite-time (1.8–4×)")
    b.plot([t2, t2], [lo5, 1.3 * lo5], color=MUTED, lw=7, alpha=0.45, solid_capstyle="butt",
           label="predicted: equilibrium (≤ 1.3×)")
    for sp, mk, dx in (("val", "o", 0.93), ("test", "s", 1.075)):
        b.scatter([t2 * dx], [p21[sp]["ep2"]["rho_half"]], s=70, marker=mk, color=cols["ep2"], edgecolor=INK, lw=1.1,
                  zorder=5, label=f"2-epoch end, {SETS[sp][0].split()[-1]}")
    b.set_xscale("log"); b.set_yscale("log")
    b.set_xlabel("training time after the early decrease, τ − τ₁ (peak-LR steps)")
    b.set_ylabel("half-point ρ½ (log)")
    grid(b, "both")
    b.set_ylim(2.2e-4, 1.5e-2)
    b.legend(loc="lower left", fontsize=7.6)
    b.set_title("b. ρ½ ∝ 1/(training time), as finite-time recovery predicts")
    note(fig, "a: seed 0, ρ ∈ {0, 0.001, 0.003, 0.01, 0.02, 1}, best-validation-u checkpoint; each budget has its own full "
              "cosine schedule. b: τ = cumulative learning rate in peak-LR steps; τ₁ = 49.5 (step 100). The pre-registered "
              "ranges (P21)\nare ratios to the 5-epoch ρ½, drawn at the 2-epoch budget. The slope −1 line is a post hoc guide "
              "(geometric-mean constant over the plotted 5-epoch steps).", y=-0.08)
    save(fig, out, "fig4_budget")


# ---------------------------------------------------------------- Appendix
def figA1(pos, out):
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    parts = {"full": ("full response", INK, 2.6), "prefix": ("before the answer (prefix)", "#2a78d6", 1.8),
             "answer": ("answer span", "#eb6834", 1.6), "after": ("after the answer", "#1baf7a", 1.6),
             "eot": ("end-of-turn token", "#6250d6", 1.6)}
    d = pos["values"]["val"]
    for k, (name, col, lw) in parts.items():
        m = np.array([d[k]["v"][f"{r:g}"]["mean"] for r in RHOS])
        ax.plot(rho_x(RHOS), m, color=col, lw=lw, marker="o", ms=4, label=name, zorder=3 if k != "full" else 4)
    ax.axhline(0, color=AXIS, lw=0.8)
    rho_axis(ax)
    ax.set_ylabel("v on validation (nats)")
    grid(ax)
    ax.legend(loc="lower right", fontsize=8.3)
    ax.set_title("The tone gap sits in the text before the answer")
    note(fig, "Seed means (3 seeds) at the best-validation-u checkpoint; the four parts sum to the full response. "
              "Source: position.py.", y=-0.06)
    save(fig, out, "figA1_position_apx")


def figA2(res, fits, out):
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    fv, fw = fits["val"]["all_seeds"]["v"], fits["val"]["all_seeds"]["w"]
    rr = np.logspace(-4.3, 0, 300)
    vm = np.array([np.mean([at_best(res, r, s, "val")["v"] for s in (0, 1, 2)]) for r in RHOS])
    wm = np.array([np.mean([at_best(res, r, s, "val")["w"] for s in (0, 1, 2)]) for r in RHOS])
    ax.plot(rr, rr / (rr + fv["rho_half"]), color="#2a78d6", lw=2)
    ax.scatter(rho_x(RHOS), (vm - fv["v0"]) / (fv["floor"] - fv["v0"]), s=34, color="#2a78d6", edgecolor="white",
               zorder=4, label=f"v (tone gap): half-point ρ½ = {100 * fv['rho_half']:.3f}%")
    k = np.array(RHOS) <= 0.25
    ax.plot(rr[rr <= 0.25], rr[rr <= 0.25] / (rr[rr <= 0.25] + fw["rho_w"]), color="#eb6834", lw=2)
    sw = (wm - fw["w0"]) / fw["delta"]
    ax.scatter(rho_x(np.array(RHOS)[k]), sw[k], s=34, marker="s", color="#eb6834", edgecolor="white", zorder=4,
               label=f"w (tone × fact): half-point ρ_w = {100 * fw['rho_w']:.1f}%")
    ax.scatter(rho_x(np.array(RHOS)[~k]), sw[~k], s=34, marker="s", facecolor="none", edgecolor="#eb6834", zorder=4,
               label="w above ρ = 0.25 (turns back; not fitted)")
    ax.axhline(0.5, color=GRID, lw=0.8)
    ax.annotate("", xy=(fw["rho_w"], 0.5), xytext=(fv["rho_half"], 0.5), arrowprops=dict(arrowstyle="->", color=INK, lw=1.2))
    ax.text(np.sqrt(fv["rho_half"] * fw["rho_w"]), 0.53, f"×{fw['rho_w'] / fv['rho_half']:.0f}", ha="center",
            fontsize=10, weight="bold", color=INK)
    rho_axis(ax)
    ax.set_ylabel("share of the full change completed")
    ax.set_ylim(-0.08, 1.25)
    grid(ax)
    ax.legend(loc="upper left", fontsize=8.3)
    ax.set_title("v and w change on ρ scales about 47× apart")
    note(fig, "Validation, seed means at the best-validation-u checkpoint, each rescaled by its own fit: v by eq. (2), "
              "w by w₀ + Δ·ρ/(ρ + ρ_w) for ρ ≤ 0.25 (§2.4).", y=-0.06)
    save(fig, out, "figA2_w_scale_apx")


def figA3(fu, out):
    fig, ax = plt.subplots(figsize=(8.6, 4.8))
    styles = {"val_original": ("original run", "-", "o"), "val_adam": ("continued, Adam", "-", None),
              "val_proj": ("continued, plain gradient (diverged: u < 0)", (0, (4, 2)), None)}
    for run, col in (("rho0.001_lr5e-06_beta0.1_seed0", "#86b6ef"), ("rho0.003_lr5e-06_beta0.1_seed0", "#184f95")):
        q = fu["P19"][run]
        r = run.split("_")[0][3:]
        for key, (lab, ls, mk) in styles.items():
            rows = [x for x in q[key] if x["step"] <= 800]
            ax.plot([x["step"] for x in rows], [x["v"] for x in rows], color=col, ls=ls, lw=1.8 if mk is None else 0,
                    marker=mk, mfc="none", ms=7, label=f"ρ = {r}: {lab}")
    ax.set_xlabel("training step")
    ax.set_ylabel("v on validation (nats)")
    grid(ax)
    ax.legend(fontsize=7.8, loc="lower left")
    ax.set_title("Continuation from step 500 (P19: inconclusive)")
    note(fig, "Seed 0. From the step-500 checkpoint, training continued with Adam or with plain-gradient steps;\nthe "
              "plain-gradient arm lost the correctness gap (u < 0), so the comparison is not interpretable. Source: "
              "followup_report.py.", y=-0.06)
    save(fig, out, "figA3_adam_apx")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    fig_dir = res / "figures"
    out = fig_dir / "hyperbola"
    out.mkdir(exist_ok=True)
    fits = json.load(open(fig_dir / "v_hyperbola_numbers_beta0.1.json"))
    p21 = json.load(open(fig_dir / "p21_budget.json"))
    fu = json.load(open(fig_dir / "followup_beta0.1.json"))
    pos = json.load(open(fig_dir / "position_vw_beta0.1.json"))
    # consistency with the doc's per-ρ table (vw_by_rho.py): seed means from summary.json must match
    vb = json.load(open(fig_dir / "vw_by_rho_beta0.1.json"))
    for sp in SETS:
        for r in RHOS:
            m = np.mean([at_best(res, r, s, sp)["v"] for s in (0, 1, 2)])
            assert abs(m - vb[sp][f"{r:g}"]["v"]) < 1e-3, (sp, r, m, vb[sp][f"{r:g}"]["v"])
    fig1(res, fits, p21, out)
    fig2(res, out)
    fig3(res, fu, out)
    fig4(p21, fu, out)
    figA1(pos, out)
    figA2(res, fits, out)
    figA3(fu, out)


if __name__ == "__main__":
    main()
