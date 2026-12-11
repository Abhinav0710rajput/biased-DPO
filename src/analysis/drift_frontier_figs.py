"""Figures for Docs/drift_frontier.md (exploratory).

  cd src/analysis && python drift_frontier_figs.py

Reads the per-question scores (as drift_frontier.py) and results/<model>/figures/drift_frontier[_checks].json.
Writes results/qwen3-4b/figures/drift_frontier/fig{1,2,3}_*.png/.pdf; captions in CAPTIONS.md there.
  fig1_frontier_models  observed frontier and the fitted smooth form, three models (HaluEval val, seed means; appendix)
  fig1_frontier_4b      the same, Qwen3-4B only (1 x 2; main text)
  fig2_objectives       Qwen3-4B on the drift plane: all DPO checkpoints (grey), DPO end of training per ρ, ties, IPO and
                        SimPO (coloured by Δu), with the DPO smooth-form contours
  fig3_cross_seed       held-out-seed R² of the smooth form fitted on all ρ and on ρ = 1 only, against the box model and
                        the other seed's raw frontier
"""

import glob
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker
from matplotlib.colors import ListedColormap
import numpy as np

import drift_frontier as d
from plot_style import BLUE, GREY, INK, LIGHT_GREY, MUTED, ORANGE, GREEN, VIOLET, clean, panel_title

OUT = d.ROOT / "results" / "qwen3-4b" / "figures" / "drift_frontier"
NAMES = {"qwen3-4b": "Qwen3-4B", "qwen3-1.7b": "Qwen3-1.7B", "olmo2-7b": "OLMo-2-7B"}
XL = "limit on v drift, $X$ (nats)"
YL = "limit on w drift, $Y$ (nats)"
BAND_COLOURS = ["#1d0b2b", "#3b1250", "#5b1a66", "#86267f", "#b23a8f", "#d95f9f",      # aubergine -> magenta -> pink
                "#2f9e6e", "#5bb453", "#94c94b", "#c3dc5e", "#e6ec8a", "#fbf7b0"]      # jade -> green -> lime -> lemon
CMAP = ListedColormap(BAND_COLOURS, name="aubergine_lemon")   # one colour per 10-nat band, no blended (muddy) middle
VMAX = 120
BANDS = np.linspace(0, VMAX, 13)
LINES = [20, 40, 60, 80, 100]


def label_spots(A, B, Z, levels):
    """One label per level on the horizontal arm of its line, inside the panel: columns at 56–88 % of the log-X range,
    first Y where the column reaches the level (levels whose line misses that column are not labelled)."""
    out = []
    for i, v in enumerate(levels):           # staggered columns, so lines that coincide (a jump over two levels) get both labels
        k = int((0.56 + 0.08 * i) * (len(A) - 1))
        hit = np.where(Z[:, k] >= v)[0]
        out.append((v, (A[k], B[hit[0]]) if len(hit) and 0 < hit[0] < len(B) - 1 else None))
    return out


def fig1(models=tuple(NAMES), name="fig1_frontier_models", by_column=False):
    """by_column: one column per model (observed on top, smooth form below), a wide and short layout."""
    if by_column:
        fig, grid = plt.subplots(2, len(models), figsize=(6.75, 4.3), layout="constrained", squeeze=False)
        axes = grid.T
    else:
        fig, axes = plt.subplots(len(models), 2, figsize=(6.75, 2.8 * len(models)), layout="constrained", squeeze=False)
    for i, (row, m) in enumerate(zip(axes, models)):
        T, _, _, _ = d.trajectories(m)
        du, xx, yy, _ = d.points(T).T
        s = json.load(open(d.ROOT / "results" / m / "figures" / "drift_frontier.json"))["smooth"]
        A = np.geomspace(4, xx.max() * 1.05, 500)                       # zoomed to where the frontier changes; below X = 4 and
        B = np.linspace(max(0.0, s["d2"] - 3), yy.max() * 1.05, 500)     # Y = d2 - 3 it is 0 on every model
        X, Y = np.meshgrid(A, B)
        F = np.where((xx <= X[..., None]) & (yy <= Y[..., None]), du, 0).max(-1)
        S = d.prod((X, Y), s["c"], s["a1"], s["d1"], s["a2"], s["d2"])
        for j, (ax, Z) in enumerate(zip(row, (F, S))):
            Zc = np.clip(Z, 0, VMAX - 1e-6)
            pm = ax.contourf(A, B, Zc, levels=BANDS, colors=BAND_COLOURS)            # 12 bands of 10 nats
            ax.contour(A, B, Zc, levels=BANDS[1:-1], colors="white", linewidths=0.25, alpha=0.6)
            for v, spot in label_spots(A, B, Zc, LINES):         # one contour set per level, so a label can only
                cs = ax.contour(A, B, Zc, levels=[v], colors=INK if v >= 60 else "white", linewidths=0.8)   # name its own line
                if spot is not None:
                    ax.clabel(cs, fmt="%d", fontsize=7, inline_spacing=2, manual=[spot])
            ax.axvline(s["d1"], color="white", linestyle=(0, (3, 3)), linewidth=0.8)
            ax.axhline(s["d2"], color="white", linestyle=(0, (3, 3)), linewidth=0.8)
            ax.set_xscale("log")
            ax.set(xlim=(A[0], A[-1]), ylim=(B[0], B[-1]))
            ax.set_xticks([t for t in (5, 10, 20, 50, 100) if t <= A[-1]], [f"{t}" for t in (5, 10, 20, 50, 100) if t <= A[-1]])
            ax.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
            ax.set_xlabel(XL)
            if (i == 0) if by_column else (j == 0):
                ax.set_ylabel(YL)
            letter = "abcdef"[j * len(models) + i] if by_column else "abcdef"[2 * i + j]
            panel_title(ax, letter, f"{NAMES[m]}, observed" if j == 0 else
                        (f"smooth form ($R^2$ = {s['r2']:.3f})" if by_column else
                         f"{NAMES[m]}, smooth form ($R^2$ = {s['r2']:.3f})"))
        row[1].text(0.03, 0.96, f"$c$ = {s['c']:.0f}, $d_1$ = {s['d1']:.1f}, $d_2$ = {s['d2']:.1f}\n"
                                f"$a_1$ = {s['a1']:.2f}, $a_2$ = {s['a2']:.2f}",
                    transform=row[1].transAxes, ha="left", va="top", fontsize=7, color="white",
                    bbox=dict(boxstyle="round,pad=0.3", facecolor=CMAP(0.0), edgecolor="none", alpha=0.85))
    fig.colorbar(pm, ax=axes.ravel().tolist(), shrink=0.9 if by_column else (0.6 if len(models) > 1 else 1.0), label="largest $\\Delta u$ reachable (nats)")
    save(fig, name)


def objective_points(pattern):
    out = []
    for dd in sorted(glob.glob(str(d.ROOT / "results" / "qwen3-4b" / "runs" / pattern))):
        b = np.load(f"{dd}/quartet_scores.npz")["val_full"]
        out += list(zip(d.U(b).mean(1), np.sqrt((d.V(b) ** 2).mean(1)), np.sqrt((d.W(b) ** 2).mean(1))))
    return np.array(out)


def pareto(p):
    """Checkpoints no other checkpoint beats on all three counts (less or equal v drift and w drift, more Δu)."""
    du, xx, yy = p[:, 0], p[:, 1], p[:, 2]
    return p[[k for k in range(len(p)) if not np.any((xx <= xx[k]) & (yy <= yy[k]) & (du > du[k] + 1e-9))]]


def fig2():
    s = json.load(open(d.ROOT / "results" / "qwen3-4b" / "figures" / "drift_frontier.json"))["smooth"]
    fig, ax = plt.subplots(figsize=(6.75, 3.6), layout="constrained")
    A = np.geomspace(0.5, 200, 200)
    B = np.linspace(0, 11.5, 200)
    X, Y = np.meshgrid(A, B)
    cs = ax.contour(A, B, d.prod((X, Y), s["c"], s["a1"], s["d1"], s["a2"], s["d2"]), levels=[25, 50, 75, 100],
                    colors=GREY, linewidths=0.8, linestyles="dashed", zorder=1)
    ax.clabel(cs, fmt="%d", fontsize=6.5)
    dpo = objective_points("rho*_lr5e-06_beta0.1_seed[0-9]")
    ax.scatter(dpo[:, 1], dpo[:, 2], s=4, color=LIGHT_GREY, linewidths=0, zorder=2, label="DPO, all checkpoints (33 runs)")
    T, rhos, _, _ = d.trajectories("qwen3-4b")
    ends = np.array([(T[r][0][-1], T[r][1][-1], T[r][2][-1]) for r in rhos])
    for r, (u, x, y) in zip(rhos, ends):
        off = {0: (4, 5, "left"), 0.01: (0, 9, "center"), 0.125: (0, 9, "center"), 1: (0, 9, "center")}
        if r in off:
            dx, dy, ha = off[r]
            ax.annotate(f"ρ = {r:g}", (x, y), textcoords="offset points", xytext=(dx, dy), ha=ha, fontsize=6.5, color=MUTED, zorder=4)
    groups = [("DPO, end of training (seed mean per ρ)", ends, "o", 30),
              ("ties (3 seeds)", objective_points("ties0.5_lr5e-06_beta0.1_seed[0-9]"), "s", 22),
              ("IPO, ρ = 0 and 1", objective_points("ipo_rho*"), "^", 26),
              ("SimPO, ρ = 0 and 1", objective_points("simpo_rho*"), "D", 20)]
    for name, p, mk, size in groups:
        o = np.argsort(p[:, 0])
        sc = ax.scatter(p[o, 1], p[o, 2], c=p[o, 0], cmap=CMAP, vmin=0, vmax=VMAX, marker=mk, s=size,
                        edgecolor=INK, linewidth=0.4, label=name, zorder=3)
    ax.set_xscale("log")
    ax.set(xlim=(0.5, 200), ylim=(0, 11.5))
    ax.set_xlabel("v drift (nats, RMS per question)")
    ax.set_ylabel("w drift (nats, RMS per question)")
    leg = ax.legend(loc="upper left", frameon=False)
    for h in leg.legend_handles[1:]:           # shape only in the legend: colour encodes Δu
        h.set_array(None)
        h.set_facecolor("white")
        h.set_edgecolor(INK)
    fig.colorbar(sc, ax=ax, label="$\\Delta u$ (nats)", extend="max", ticks=BANDS[::2])
    clean(ax, grid="both")
    save(fig, "fig2_objectives")


def fig3():
    fig, ax = plt.subplots(figsize=(3.6, 2.6), layout="constrained")
    bars = [("box model", "box", LIGHT_GREY), ("smooth, ρ = 1 only", "rho1_only", ORANGE),
            ("smooth, all ρ", "all_rho", BLUE), ("other seed's frontier", "raw_other_seed", GREY)]
    w = 0.2
    for k, (label, key, col) in enumerate(bars):
        mean, lo, hi = [], [], []
        for m in NAMES:
            c = json.load(open(d.ROOT / "results" / m / "figures" / "drift_frontier_checks.json"))["cross_seed"][key]
            c = c["r2"] if "r2" in c else c
            mean.append(c["mean"]); lo.append(c["mean"] - c["min"]); hi.append(c["max"] - c["mean"])
        x = np.arange(len(NAMES)) + (k - 1.5) * w
        ax.bar(x, mean, width=w, color=col, label=label, zorder=2)
        ax.errorbar(x, mean, yerr=[lo, hi], fmt="none", ecolor=INK, elinewidth=0.7, capsize=1.5, zorder=3)
    ax.set_xticks(range(len(NAMES)), list(NAMES.values()))
    ax.set_ylim(0.8, 1.0)
    ax.set_ylabel("$R^2$ on a held-out seed")
    ax.legend(frameon=False, fontsize=6.5, ncol=2, loc="upper center", bbox_to_anchor=(0.5, 1.22))
    clean(ax)
    save(fig, "fig3_cross_seed")


def save(fig, name):
    OUT.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(OUT / f"{name}.{ext}", dpi=300)
    plt.close(fig)
    print(OUT / f"{name}.png")


if __name__ == "__main__":
    fig1(by_column=True)
    fig1(("qwen3-4b",), "fig1_frontier_4b")
    fig2()
    fig3()
