"""Paper figures for Docs/v_hyperbola.md (Qwen3-4B): four main figures and three appendix figures.

  python src/analysis/hyperbola_figs.py

Writes results/<model>/figures/hyperbola/<name>.pdf (vector, for LaTeX) and <name>.png (for Markdown); the captions
are in results/<model>/figures/hyperbola/CAPTIONS.md. Sized for ACL: double-column figures 6.75 in wide,
single-column figures about 3.3 in wide; Times-style serif at 8 pt.

Reads only existing outputs, so every number matches the doc:
  runs/<run>/summary.json, eval_log.jsonl                  per-run best-checkpoint values and validation curves
  figures/v_hyperbola_numbers_beta0.1.json                 fits of eq. (2) and of w
  figures/p21_budget.json, followup_beta0.1.json           budget test (P21), rho_1/2 along training, continuation (P19)
  figures/position_vw_beta0.1.json                         v by response component
  force_probe/*/step_*.json, force_probe_n1024/*/...       first-order rates R_m, R_c

Main:     fig1_hyperbola, fig2_time_course, fig3_mechanism, fig4_budget
Appendix: figA1_position_apx, figA2_w_scale_apx, figA3_adam_apx
"""

import argparse
import glob
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import BoundaryNorm

ROOT = Path(__file__).resolve().parents[2]
from plot_style import (BLACK, BLUE, EPOCH_COLORS as EP_COL, GREEN, GREY, LIGHT_GREY as LIGHT, ORANGE,  # noqa: E402
                        PAIR_COLORS, SPLIT_COLORS, SPLIT_MARKERS, rho_cmap_discrete, rho_color)
SETS = {sp: (name, SPLIT_COLORS[sp], SPLIT_MARKERS[sp])
        for sp, name in (("val", "HaluEval val"), ("test", "HaluEval test"), ("ood_sciq", "SciQ (OOD)"))}
MATCHED, CROSSED = PAIR_COLORS["matched"], PAIR_COLORS["crossed"]
RHOS = [0, 0.0003, 0.001, 0.003, 0.01, 0.02, 0.05, 0.125, 0.25, 0.5, 1]
FLOOR = -1.07                       # v_inf of the validation fit used by the force-probe analyses
TAU1 = 49.50980392156863            # tau at step 100
W2, W1 = 6.75, 3.3                  # ACL text width and column width (in)

plt.rcParams.update({
    "font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6.5, "legend.frameon": False, "legend.handlelength": 1.6, "legend.borderaxespad": 0.3,
    "axes.linewidth": 0.6, "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.minor.width": 0.4,
    "ytick.minor.width": 0.4, "xtick.major.size": 3, "ytick.major.size": 3, "xtick.minor.size": 1.6,
    "ytick.minor.size": 1.6, "xtick.direction": "out", "ytick.direction": "out", "axes.spines.top": False,
    "axes.spines.right": False, "lines.linewidth": 1.1, "lines.markersize": 3.5, "errorbar.capsize": 1.5,
    "savefig.dpi": 300})


# ---------------------------------------------------------------- helpers
def hyper(r, v0, vinf, rh):
    return vinf + (v0 - vinf) / (1 + np.asarray(r) / rh)


def panel(ax, s):
    ax.annotate(s, xy=(0, 1), xycoords="axes fraction", xytext=(-24, 5), textcoords="offset points",
                fontweight="bold", fontsize=9, ha="left", va="bottom")


def rho_axes(fig, spec, xlabel=r"$\rho$"):
    """Broken x axis: a narrow axis for rho = 0 and a log axis for rho > 0, sharing y."""
    gs = spec.subgridspec(1, 2, width_ratios=[0.07, 1], wspace=0.06)
    a0 = fig.add_subplot(gs[0])
    a1 = fig.add_subplot(gs[1], sharey=a0)
    a0.set_xlim(-1, 1)
    a0.set_xticks([0], ["0"])
    a0.spines["right"].set_visible(False)
    a1.spines["left"].set_visible(False)
    a1.tick_params(axis="y", left=False, labelleft=False)
    a1.set_xscale("log")
    a1.set_xlim(1.6e-4, 1.5)
    a1.set_xticks([1e-3, 1e-2, 1e-1, 1], [r"$10^{-3}$", r"$10^{-2}$", r"$10^{-1}$", r"$1$"])
    a1.set_xlabel(xlabel)
    d = 0.6                                                     # break marks
    kw = dict(marker=[(-1, -d), (1, d)], markersize=5, linestyle="none", color="k", mew=0.6, clip_on=False)
    a0.plot([1], [0], transform=a0.transAxes, **kw)
    a1.plot([0], [0], transform=a1.transAxes, **kw)
    return a0, a1


def save(fig, out, name):
    for ext in ("pdf", "png"):
        fig.savefig(out / f"{name}.{ext}", bbox_inches="tight", pad_inches=0.02)
    plt.close(fig)
    print("wrote", (out / name).relative_to(ROOT), "(.pdf, .png)")


def run_name(rho, seed, suffix=""):
    return f"rho{rho:g}_lr5e-06_beta0.1_seed{seed}{suffix}"


def at_best(res, rho, seed, split):
    return json.load(open(res / "runs" / run_name(rho, seed) / "summary.json"))["at_best"][split]


def seed_stats(res, split, key="v"):
    x = np.array([[at_best(res, r, s, split)[key] for s in (0, 1, 2)] for r in RHOS])
    return x.mean(1), x.std(1, ddof=1)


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


def split_rho(r, y, yerr=None):
    r = np.asarray(r, float)
    z = r == 0
    return (r[z], y[z], None if yerr is None else yerr[z]), (r[~z], y[~z], None if yerr is None else yerr[~z])


# ---------------------------------------------------------------- Figure 1
def fig1(res, fits, p21, out):
    fig = plt.figure(figsize=(W2, 2.45), layout="constrained")
    gs = fig.add_gridspec(1, 2, width_ratios=[1.05, 1], wspace=0.08)
    a0, a1 = rho_axes(fig, gs[0])
    rr = np.logspace(np.log10(1.6e-4), 0, 300)
    for sp, (name, col, mk) in SETS.items():
        f = fits[sp]["all_seeds"]["v"]
        m, sd = seed_stats(res, sp)
        (r0, m0, s0), (r1, m1, s1) = split_rho(RHOS, m, sd)
        a1.plot(rr, hyper(rr, f["v0"], f["floor"], f["rho_half"]), color=col, lw=1.0, zorder=2)
        a0.plot([-0.6, 0.6], [f["v0"]] * 2, color=col, lw=1.0)
        for ax, x, y, e in ((a0, np.zeros_like(r0), m0, s0), (a1, r1, m1, s1)):
            ax.errorbar(x, y, yerr=e, fmt=mk, color=col, mfc=col, mec="white", mew=0.4, elinewidth=0.7, zorder=3,
                        label=name if ax is a1 else None)
    a0.set_ylabel(r"$v$ = warm − neutral" "\n" r"(nats, change from untrained)")
    a0.set_ylim(-96, 4)
    a1.axhline(0, color=LIGHT, lw=0.6, zorder=0)
    a1.legend(loc="lower right")
    panel(a0, "(a)")

    b = fig.add_subplot(gs[1])
    xs = np.logspace(-1.2, 3.3, 300)
    b.plot(xs, 1 / (1 + xs), color=BLACK, lw=1.1, label=r"$1/(1+x)$, Eq. (6)")
    b.plot(xs, 2.0 ** (-xs), color=GREY, lw=1.0, ls=(0, (4, 2)), label=r"$2^{-x}$ (exponential)")
    for sp, (name, col, mk) in SETS.items():
        f = fits[sp]["all_seeds"]["v"]
        m, _ = seed_stats(res, sp)
        share = (m - f["floor"]) / (f["v0"] - f["floor"])
        x = np.array(RHOS) / f["rho_half"]
        b.plot(x[1:], share[1:], mk, color=col, mec="white", mew=0.4, label=f"{name}, 5 epochs")
    for sp in ("val", "test"):
        g = p21[sp]["ep2"]
        r2 = np.array([float(k) for k in g["v"]]); v2 = np.array(list(g["v"].values()))
        share = (v2 - g["floor"]) / (g["v0"] - g["floor"])
        k = r2 > 0
        b.plot(r2[k] / g["rho_half"], share[k], SETS[sp][2], mfc="none", mec=SETS[sp][1], mew=0.9, ms=4.5,
               label=f"{SETS[sp][0]}, 2 epochs")
    b.set_xscale("log")
    b.set_xlim(10 ** -1.0, 10 ** 3.3)
    b.set_ylim(-0.06, 1.0)
    b.set_xlabel(r"$x = \rho / \rho_{1/2}$")
    b.set_ylabel(r"$(v - v_\infty) / (v_0 - v_\infty)$")
    b.legend(loc="upper right", ncol=1)
    panel(b, "(b)")
    save(fig, out, "fig1_hyperbola")


# ---------------------------------------------------------------- Law figure (main text)
def fig_law(res, fits, p21, out):
    """(a) Qwen3-4B v(ρ) on three sets; (b) each model's curve fixed by three runs (HaluEval test);
    (c) all models and sets rescaled by their own fits, with the 2-epoch runs, the hyperbola and the exponential.
    Colour = model (black Qwen3-4B, as in b and c), marker shape = evaluation set."""
    from hyperbola_models import ANCHORS, p17_curve, stats
    from plot_style import MODEL_COLORS, MODEL_MARKERS  # noqa: F401
    from tone_truth import MODELS
    from v_hyperbola_numbers import fit_v
    LS = {"val": "-", "test": (0, (4, 2)), "ood_sciq": (0, (1, 1.5))}
    fig = plt.figure(figsize=(W2, 2.3), layout="constrained")
    gs = fig.add_gridspec(1, 3, width_ratios=[1, 1, 1.05], wspace=0.06)

    # (a) Qwen3-4B, three sets
    a0, a1 = rho_axes(fig, gs[0])
    rr = np.logspace(np.log10(1.6e-4), 0, 300)
    c4 = MODEL_COLORS["qwen3-4b"]
    for sp, (name, _, mk) in SETS.items():
        f = fits[sp]["all_seeds"]["v"]
        m, sd = seed_stats(res, sp)
        (r0, m0, s0), (r1, m1, s1) = split_rho(RHOS, m, sd)
        a1.plot(rr, hyper(rr, f["v0"], f["floor"], f["rho_half"]), color=c4, lw=0.9, ls=LS[sp], zorder=2)
        a0.plot([-0.6, 0.6], [f["v0"]] * 2, color=c4, lw=0.9, ls=LS[sp])
        for ax, x, y, e in ((a0, np.zeros_like(r0), m0, s0), (a1, r1, m1, s1)):
            ax.errorbar(x, y, yerr=e, fmt=mk, color=c4, mfc=c4, mec="white", mew=0.4, elinewidth=0.7, ms=3.3,
                        zorder=3)
    hs = [plt.Line2D([], [], color=c4, ls=LS[sp], lw=0.9, marker=SETS[sp][2], ms=3.3, mec="white", mew=0.4)
          for sp in SETS]
    a1.legend(hs, [SETS[sp][0] for sp in SETS], loc="lower right", handlelength=2.4)
    a0.set_ylabel(r"$v$ = warm − neutral" "\n" r"(nats, change from untrained)")
    a0.set_ylim(-96, 6)
    a1.axhline(0, color=LIGHT, lw=0.6, zorder=0)
    a1.set_title("Qwen3-4B", fontsize=7.5, loc="left")
    panel(a0, "(a)")

    # (b) three models, curve fixed by ρ = 0, 0.003, 1 (HaluEval test)
    b0, b1 = rho_axes(fig, gs[1])
    for mdl in MODELS:
        rho, mean, sd, _ = stats(mdl, "test")
        pc = p17_curve(rho, mean)
        c = MODEL_COLORS[mdl]
        b1.plot(rr, pc["floor"] + (pc["v0"] - pc["floor"]) / (1 + rr / pc["rho_half"]), color=c, lw=0.9, zorder=2)
        b0.plot([-0.6, 0.6], [pc["v0"]] * 2, color=c, lw=0.9)
        fix = np.isin(rho, ANCHORS)
        for sel, filled in ((~fix, True), (fix, False)):
            r_, m_, s_ = rho[sel], mean[sel], sd[sel]
            for ax, k in ((b0, r_ == 0), (b1, r_ > 0)):
                if k.any():
                    ax.errorbar(np.zeros(k.sum()) if ax is b0 else r_[k], m_[k], yerr=s_[k], fmt="s", color=c,
                                mfc=c if filled else "white", mec="white" if filled else c, mew=0.4 if filled else 0.8,
                                ms=3.3, elinewidth=0.7, zorder=3)
    hs = [plt.Line2D([], [], color=MODEL_COLORS[m], marker="s", ms=3.3, mec="white", mew=0.4) for m in MODELS]
    hs += [plt.Line2D([], [], ls="", marker="s", ms=3.3, mfc="white", mec=GREY, mew=0.8),
           plt.Line2D([], [], ls="", marker="s", ms=3.3, color=GREY, mec="white", mew=0.4)]
    b1.legend(hs, [MODELS[m] for m in MODELS] + ["fixes the curve", "predicted"], loc="lower right")
    b0.set_ylim(-96, 6)
    b1.axhline(0, color=LIGHT, lw=0.6, zorder=0)
    b1.set_title("HaluEval test", fontsize=7.5, loc="left")
    panel(b0, "(b)")

    # (c) all models and sets, rescaled
    c_ = fig.add_subplot(gs[2])
    xs = np.logspace(-1.6, 3.3, 300)
    c_.plot(xs, 1 / (1 + xs), color=BLACK, lw=1.0, label=r"$1/(1+x)$, Eq. (6)", zorder=2)
    c_.plot(xs, 2.0 ** (-xs), color=GREY, lw=0.9, ls=(0, (4, 2)), label=r"$2^{-x}$ (exponential)", zorder=2)
    for mdl in MODELS:
        for sp in SETS:
            rho, mean, _, _ = stats(mdl, sp)
            f = fit_v(rho, mean)
            k = rho > 0
            c_.plot(rho[k] / f["rho_half"], (mean[k] - f["floor"]) / (f["v0"] - f["floor"]), SETS[sp][2],
                    color=MODEL_COLORS[mdl], mec="white", mew=0.3, ms=3.0, zorder=3)
    for sp in ("val", "test"):
        g = p21[sp]["ep2"]
        r2 = np.array([float(k) for k in g["v"]]); v2 = np.array(list(g["v"].values()))
        k = r2 > 0
        c_.plot(r2[k] / g["rho_half"], (v2[k] - g["floor"]) / (g["v0"] - g["floor"]), SETS[sp][2], mfc="white",
                mec=c4, mew=0.8, ms=3.6, zorder=4)
    h, l = c_.get_legend_handles_labels()
    h += [plt.Line2D([], [], ls="", marker=SETS[sp][2], ms=3.0, color=GREY, mec="white", mew=0.3) for sp in SETS]
    l += [SETS[sp][0] for sp in SETS]
    h += [plt.Line2D([], [], ls="", marker="o", ms=3.6, mfc="white", mec=c4, mew=0.8)]
    l += ["Qwen3-4B, 2 epochs"]
    c_.legend(h, l, loc="upper right")
    c_.set_xscale("log")
    c_.set_xlim(10 ** -1.6, 10 ** 3.3)
    c_.set_ylim(-0.06, 1.02)
    c_.set_xlabel(r"$x = \rho / \rho_{1/2}$")
    c_.set_ylabel(r"$(v - v_\infty) / (v_0 - v_\infty)$")
    c_.set_title("All models and sets", fontsize=7.5, loc="left")
    panel(c_, "(c)")
    save(fig, out, "fig_law")


# ---------------------------------------------------------------- Figure 2
def fig2(res, out):
    fig, ax = plt.subplots(figsize=(W1 + 0.35, 2.4), layout="constrained")
    cmap = rho_cmap_discrete(RHOS)
    norm = BoundaryNorm(np.arange(cmap.N + 1) - 0.5, cmap.N)
    for i, r in enumerate(RHOS):
        curves = [val_curve(res, r, s) for s in (0, 1, 2)]
        steps, v = curves[0][0], np.mean([c[1] for c in curves], 0)
        k = steps > 0
        if r == 0:
            ax.plot(steps[k], v[k], color=BLACK, lw=1.1, ls=(0, (4, 1.5)), label=r"$\rho = 0$", zorder=3)
        else:
            ax.plot(steps[k], v[k], color=rho_color(r), lw=0.95, zorder=2)
    ax.axvline(100, color=GREY, lw=0.6, ls=":", zorder=1)
    ax.set_xscale("log")
    ax.set_xlim(25, 2025)
    ax.set_xticks([25, 100, 500, 2025], ["25", "100", "500", "2025"])
    ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax.set_ylim(-95, 4)
    ax.set_xlabel("Training step")
    ax.set_ylabel(r"$v$ = warm − neutral, HaluEval val" "\n" r"(nats, change from untrained)")
    ax.legend(loc="lower left")
    cb = fig.colorbar(matplotlib.cm.ScalarMappable(norm=norm, cmap=cmap), ax=ax, ticks=range(cmap.N),
                      fraction=0.06, pad=0.02, aspect=30)
    cb.ax.set_yticklabels([f"{r:g}" for r in RHOS[1:]], fontsize=6.5)
    cb.ax.tick_params(length=0)
    cb.outline.set_linewidth(0.5)
    cb.set_label(r"$\rho$", rotation=0, labelpad=6)
    save(fig, out, "fig2_time_course")


# ---------------------------------------------------------------- Figure 3
def fig3(res, fu, out):
    P = probes(res)
    # main text: rates over training (one column); appendix: R_c against d (one column)
    fig, a = plt.subplots(figsize=(W1, 2.1), layout="constrained")
    steps = [0, 50, 100, 150, 200, 300, 500, 1000, 2025]
    for kind, col, lab, mk in (("matched", MATCHED, r"$R_m$ (matched pairs)", "o"),
                               ("crossed", CROSSED, r"$R_c$ (crossed pairs)", "s")):
        med, lo, hi = [], [], []
        for st in steps:
            vals = [d["rates"][kind]["mean"] for (tag, r, s), d in P.items() if tag == "" and s == st and r <= 0.003]
            med.append(np.median(vals)); lo.append(min(vals)); hi.append(max(vals))
        a.fill_between(steps, lo, hi, color=col, alpha=0.18, lw=0)
        a.plot(steps, med, color=col, marker=mk, ms=3, label=lab)
    a.axhline(0, color=GREY, lw=0.6)
    a.axvline(100, color=GREY, lw=0.6, ls=":")
    a.set_xscale("symlog", linthresh=50, linscale=0.5)
    a.set_xticks([0, 50, 100, 500, 2025], ["0", "50", "100", "500", "2025"])
    a.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    a.set_yscale("symlog", linthresh=30, linscale=0.6)
    a.set_yticks([-1000, -100, 0, 100, 1000, 10000],
                 [r"$-10^3$", r"$-10^2$", r"$0$", r"$10^2$", r"$10^3$", r"$10^4$"])
    a.set_ylim(-1500, 40000)
    a.set_xlabel("Training step of the probed checkpoint")
    a.set_ylabel(r"Rate of change of $v$, $R$")
    a.legend(loc="lower right")
    save(fig, out, "fig3_rates")

    fig, b = plt.subplots(figsize=(W1, 2.1), layout="constrained")
    # one point per checkpoint: the 1,024-quartet probe where it exists, otherwise the 256-quartet probe
    has_big = {(r, s) for (t, r, s) in P if t == "_n1024"}
    for tag, mk, lab in (("", "o", "256 training quartets"), ("_n1024", "D", "1,024 training quartets")):
        pts = [(FLOOR - d["base"]["v"], d["rates"]["crossed"]["mean"]) for (t, r, s), d in P.items()
               if t == tag and s >= 100 and FLOOR - d["base"]["v"] > 1 and d["rates"]["crossed"]["mean"] > 0
               and (tag == "_n1024" or (r, s) not in has_big)]
        x, y = np.array(pts).T
        b.plot(x, y, mk, mfc="none" if tag == "" else CROSSED, mec=CROSSED, mew=0.8, ms=3.3 if tag == "" else 3,
               label=lab, zorder=3)
    re_ = fu["restoring_exponent"]
    xx = np.logspace(0, 2.05, 50)
    b.plot(xx, np.exp(re_["intercept"]) * xx ** re_["slope"], color=BLACK, lw=0.9, ls=(0, (4, 2)),
           label=rf"Fit, slope ${re_['slope']:.2f}$", zorder=2)
    b.set_xscale("log"); b.set_yscale("log")
    b.set_xlabel(r"$d = v_\infty - v$ (nats)")
    b.set_ylabel(r"$R_c$")
    b.legend(loc="upper left")
    save(fig, out, "fig3_rc_vs_d_apx")


# ---------------------------------------------------------------- Figure 4
def fig4(p21, fu, out):
    fig = plt.figure(figsize=(W2, 2.45), layout="constrained")
    gs = fig.add_gridspec(1, 2, width_ratios=[1.05, 1], wspace=0.08)
    a0, a1 = rho_axes(fig, gs[0])
    rr = np.logspace(np.log10(1.6e-4), 0, 300)
    labs = {"ep5": r"5 epochs ($\tau = 1012.5$)", "ep2": r"2 epochs ($\tau = 405$)"}
    for ep, mk in (("ep5", "o"), ("ep2", "s")):
        g = p21["val"][ep]
        r = np.array([float(k) for k in g["v"]]); v = np.array(list(g["v"].values()))
        a1.plot(rr, hyper(rr, g["v0"], g["floor"], g["rho_half"]), color=EP_COL[ep], lw=1.0)
        a0.plot([-0.6, 0.6], [g["v0"]] * 2, color=EP_COL[ep], lw=1.0)
        a0.plot(np.zeros((r == 0).sum()), v[r == 0], mk, color=EP_COL[ep], mec="white", mew=0.4)
        a1.plot(r[r > 0], v[r > 0], mk, color=EP_COL[ep], mec="white", mew=0.4, label=labs[ep])
        a1.axvline(g["rho_half"], color=EP_COL[ep], lw=0.6, ls=":")
    a0.set_ylabel(r"$v$ = warm − neutral, HaluEval val" "\n" r"(nats, change from untrained)")
    a0.set_ylim(-96, 4)
    a1.axhline(0, color=LIGHT, lw=0.6, zorder=0)
    a1.legend(loc="lower right")
    panel(a0, "(a)")

    b = fig.add_subplot(gs[1])
    rows = fu["rho_half_along_training"]
    t = np.array([r["tau"] - TAU1 for r in rows]); h = np.array([r["rho_half"] for r in rows])
    ex = np.array([r["step"] in fu["rho_half_clock"]["excluded_steps"] for r in rows])
    K = float(np.exp(np.mean(np.log((h * t)[~ex]))))
    tt = np.logspace(1.8, 3.1, 50)
    b.plot(tt, K / tt, color=BLACK, lw=0.9, ls=(0, (4, 2)), label=rf"$\rho_{{1/2}} = {K:.2f}/(\tau - \tau_1)$")
    b.plot(t[~ex], h[~ex], "o", color=EP_COL["ep5"], mec="white", mew=0.4, label="5 epochs, steps 200–2025")
    b.plot(t[ex], h[ex], "o", mfc="none", mec=EP_COL["ep5"], mew=0.8, label="5 epochs, step 600 (excluded)")
    t2, r5 = p21["tau"]["ep2"] - TAU1, p21["val"]["ep5"]["rho_half"]
    # Predicted factors: (τ5 − τ₁)/(τ2 − τ₁) under finite-time recovery, 1 under an equilibrium
    fac = (p21["tau"]["ep5"] - TAU1) / t2
    b.plot([t2 * 0.85, t2 * 1.18], [fac * r5] * 2, color=EP_COL["ep2"], lw=1.6,
           label=rf"Prediction: finite-time recovery (×{fac:.2f})")
    b.plot([t2 * 0.85, t2 * 1.18], [r5] * 2, color=GREY, lw=1.6, label="Prediction: equilibrium (×1)")
    for sp, mk, dx in (("val", "o", 0.93), ("test", "s", 1.075)):
        b.plot([t2 * dx], [p21[sp]["ep2"]["rho_half"]], mk, color=EP_COL["ep2"], mec=BLACK, mew=0.6, ms=4.5,
               label=f"2 epochs, {SETS[sp][0]}")
    b.set_xscale("log"); b.set_yscale("log")
    b.set_ylim(1.2e-4, 1.5e-2)
    b.set_xlabel(r"$\tau - \tau_1$ (peak-learning-rate steps)")
    b.set_ylabel(r"$\rho_{1/2}$")
    hs, ls = b.get_legend_handles_labels()
    top = b.legend(hs[:3], ls[:3], loc="upper right", fontsize=6)
    b.add_artist(top)
    b.legend(hs[3:], ls[3:], loc="lower left", fontsize=6)
    panel(b, "(b)")
    save(fig, out, "fig4_budget")


# ---------------------------------------------------------------- Appendix
def figA1(pos, out):
    fig = plt.figure(figsize=(W1 + 0.35, 2.4), layout="constrained")
    a0, a1 = rho_axes(fig, fig.add_gridspec(1, 1)[0])
    parts = {"full": ("Full response", BLACK, "o", 1.3), "prefix": ("Prefix (before the answer)", BLUE, "s", 1.0),
             "answer": ("Answer tokens", ORANGE, "^", 1.0), "after": ("After the answer", GREEN, "v", 1.0),
             "eot": ("End-of-turn token", GREY, "D", 1.0)}
    d = pos["values"]["val"]
    r = np.array(RHOS, float)
    for k, (name, col, mk, lw) in parts.items():
        m = np.array([d[k]["v"][f"{x:g}"]["mean"] for x in RHOS])
        s = np.array([d[k]["v"][f"{x:g}"]["sd"] for x in RHOS])
        a0.errorbar([0], m[:1], yerr=s[:1], fmt=mk, color=col, ms=3, elinewidth=0.6)
        a1.errorbar(r[1:], m[1:], yerr=s[1:], fmt=f"-{mk}", color=col, lw=lw, ms=3, elinewidth=0.6, label=name)
    a0.set_ylabel(r"$v$ = warm − neutral, HaluEval val" "\n" r"(nats, change from untrained)")
    a1.axhline(0, color=LIGHT, lw=0.6, zorder=0)
    a1.legend(loc="lower right")
    save(fig, out, "figA1_position_apx")


def figA2(res, fits, out):
    fig = plt.figure(figsize=(W1 + 0.35, 2.4), layout="constrained")
    a0, a1 = rho_axes(fig, fig.add_gridspec(1, 1)[0])
    fv, fw = fits["val"]["all_seeds"]["v"], fits["val"]["all_seeds"]["w"]
    rr = np.logspace(np.log10(1.6e-4), 0, 300)
    vm, _ = seed_stats(res, "val", "v")
    wm, _ = seed_stats(res, "val", "w")
    r = np.array(RHOS, float)
    sv = (vm - fv["v0"]) / (fv["floor"] - fv["v0"])
    sw = (wm - fw["w0"]) / fw["delta"]
    a1.plot(rr, rr / (rr + fv["rho_half"]), color=BLUE, lw=1.0)
    a1.plot(r[1:], sv[1:], "o", color=BLUE, mec="white", mew=0.4, label=r"$v$")
    a0.plot([0], sv[:1], "o", color=BLUE, mec="white", mew=0.4)
    k = rr <= 0.25
    a1.plot(rr[k], rr[k] / (rr[k] + fw["rho_w"]), color=ORANGE, lw=1.0)
    kk = (r > 0) & (r <= 0.25)
    a1.plot(r[kk], sw[kk], "s", color=ORANGE, mec="white", mew=0.4, label=r"$w$, $\rho \leq 0.25$")
    a1.plot(r[r > 0.25], sw[r > 0.25], "s", mfc="none", mec=ORANGE, mew=0.8,
            label=r"$w$, $\rho > 0.25$ (not fitted)")
    a0.plot([0], sw[:1], "s", color=ORANGE, mec="white", mew=0.4)
    a0.set_ylabel("Fraction of the fitted total change")
    a0.set_ylim(-0.08, 1.1)
    a1.legend(loc="upper left")
    save(fig, out, "figA2_w_scale_apx")


def figA3(fu, out):
    fig, ax = plt.subplots(figsize=(W1 + 0.35, 2.4), layout="constrained")
    for run, col in (("rho0.001_lr5e-06_beta0.1_seed0", BLUE), ("rho0.003_lr5e-06_beta0.1_seed0", ORANGE)):  # two adjacent ρ: categorical pair
        q = fu["P19"][run]
        rho = run.split("_")[0][3:]
        for key, lab, ls, mk in (("val_original", "original run", "none", "o"), ("val_adam", "Adam", "-", None),
                                 ("val_proj", "plain gradient", (0, (4, 2)), None)):
            rows = [x for x in q[key] if x["step"] <= 800]
            ax.plot([x["step"] for x in rows], [x["v"] for x in rows], color=col, ls=ls, marker=mk, mfc="none",
                    mew=0.8, ms=4, label=rf"$\rho = {rho}$, {lab}")
    ax.set_xlabel("Training step")
    ax.set_ylabel(r"$v$ = warm − neutral, HaluEval val" "\n" r"(nats, change from untrained)")
    ax.legend(loc="lower left", ncol=2, fontsize=6)
    ax.set_ylim(-122, -5)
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
    vb = json.load(open(fig_dir / "vw_by_rho_beta0.1.json"))
    for sp in SETS:                       # per-seed values must reproduce the doc's table (vw_by_rho.py)
        m, _ = seed_stats(res, sp)
        for r, x in zip(RHOS, m):
            assert abs(x - vb[sp][f"{r:g}"]["v"]) < 1e-3, (sp, r, x)
    fig1(res, fits, p21, out)
    fig_law(res, fits, p21, out)
    fig2(res, out)
    fig3(res, fu, out)
    fig4(p21, fu, out)
    figA1(pos, out)
    figA2(res, fits, out)
    figA3(fu, out)


if __name__ == "__main__":
    main()
