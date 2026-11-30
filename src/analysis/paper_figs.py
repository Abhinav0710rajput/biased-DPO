"""Interim versions of the planned paper figures (plan §10.5; the list of 10 plots proposed 2026-11), from results/.

  python src/analysis/paper_figs.py --model qwen3-4b                 # figures 1, 2, 3, 4, 6, 8
  python src/analysis/paper_figs.py --model qwen3-4b --heatmap       # also figure 9 (needs the Qwen tokenizer)

All scores are on r = log π − log π_ref summed over the response (the DPO implicit reward up to β), per quartet,
order CW, CN, IW, IN. The four gaps: CW−IW = u+w, CN−IN = u−w, CW−IN = u+v, CN−IW = u−v. Worst-case accuracy =
share of quartets with all four gaps > 0 (plan §10.1). Endpoint figures use each run's best-validation-u
checkpoint, as vw_by_rho.py does; trajectory figures use every evaluation step (validation is scored densely,
test and SciQ at 12 steps).

  fig1_vw_plane      (v, w) path of each ρ over training (mean over seeds), validation and SciQ
  fig2_vw_steps      signed and |v|, |w| against training step, one line per ρ (validation)
  fig3_crossover     u and worst-case accuracy (full response, answer tokens) against ρ, test and SciQ
  fig4_gaps          accuracy on each of the four gaps against ρ, test and SciQ
  fig6_tradeoff      worst-case accuracy against u along training, one line per ρ (validation); baselines later
  fig8_transfer      each run's v and w on HaluEval test against SciQ
  fig9_heatmap       per-token r for example test quartets at ρ = 0 and ρ = 1 (seed 0)
"""

import argparse
import json
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.colors as mcolors
import matplotlib.pyplot as plt
import numpy as np

from vw_by_rho import COLORS, GRID, INK, MARKERS, MUTED, ROOT, rho_axis

WARM, NEUTRAL = "#eb6834", "#2a78d6"
GAPS = [  # (label, i, j, colour = tone of the correct response, linestyle: same-tone solid, cross-tone dashed)
    ("CW > IW  (u + w, warm vs warm)", 0, 2, WARM, "-"),
    ("CN > IN  (u − w, neutral vs neutral)", 1, 3, NEUTRAL, "-"),
    ("CW > IN  (u + v, correct warm vs wrong neutral)", 0, 3, WARM, "--"),
    ("CN > IW  (u − v, correct neutral vs wrong warm)", 1, 2, NEUTRAL, "--"),
]
SPLIT_NAMES = {"val": "HaluEval val", "test": "HaluEval test", "ood_sciq": "SciQ (out of domain)"}


# ----------------------------------------------------------------------------- data
def load_runs(model, beta, lr):
    pat = re.compile(rf"^rho([0-9.]+)_lr{re.escape(lr)}_beta{re.escape(beta)}_seed(\d+)$")
    runs = {}
    for d in sorted((ROOT / "results" / model / "runs").iterdir()):
        m = pat.match(d.name)
        if m and (d / "summary.json").exists() and (d / "quartet_scores.npz").exists():
            z = np.load(d / "quartet_scores.npz")
            runs.setdefault(float(m.group(1)), []).append({
                "seed": int(m.group(2)), "dir": d, "best": json.load(open(d / "summary.json"))["best_val_u_step"],
                **{k: z[k] for k in z.files}})
    if not runs:
        raise SystemExit("no finished runs")
    return dict(sorted(runs.items()))


def stats(r):
    """r: [..., N, 4] → dict of per-step means over quartets."""
    CW, CN, IW, IN = np.moveaxis(r.astype(np.float64), -1, 0)
    u = 0.5 * (CW + CN) - 0.5 * (IW + IN)
    v = 0.5 * (CW + IW) - 0.5 * (CN + IN)
    w = 0.5 * (CW - IW) - 0.5 * (CN - IN)
    gaps = [(r[..., i] - r[..., j]) > 0 for _, i, j, _, _ in GAPS]
    return {"u": u.mean(-1), "v": v.mean(-1), "w": w.mean(-1), "abs_v": np.abs(v).mean(-1),
            "abs_w": np.abs(w).mean(-1), "worst": np.logical_and.reduce(gaps).mean(-1),
            **{f"gap{k}": g.mean(-1) for k, g in enumerate(gaps)}}


def at_best(run, split, score="full"):
    steps = list(run[f"{split}_steps"])
    return stats(run[f"{split}_{score}"][steps.index(run["best"])])


def over_steps(runs_rho, split, key, score="full"):
    """Mean over seeds of key at every evaluation step common to all seeds → (steps, values)."""
    common = sorted(set.intersection(*(set(r[f"{split}_steps"].tolist()) for r in runs_rho)))
    vals = []
    for r in runs_rho:
        idx = [list(r[f"{split}_steps"]).index(s) for s in common]
        vals.append(stats(r[f"{split}_{score}"][idx])[key])
    return np.array(common), np.mean(vals, 0)


def rho_colors(rhos):
    """Sequential single-hue ramp (light → dark blue) in order of ρ."""
    cmap = mcolors.LinearSegmentedColormap.from_list("rho", ["#a9c8ee", "#2a78d6", "#0b2a5c"])
    return {r: cmap(i / max(1, len(rhos) - 1)) for i, r in enumerate(rhos)}


def style(ax, title=None, xlabel=None, ylabel=None):
    if title:
        ax.set_title(title, color=INK, fontsize=11, loc="left")
    if xlabel:
        ax.set_xlabel(xlabel, color=INK)
    if ylabel:
        ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.grid(color=GRID, linewidth=0.8, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED)


def finish(fig, title, note, path, bottom=0.07):
    fig.suptitle(title, x=0.01, ha="left", color=INK, fontsize=13)
    fig.text(0.01, 0.005, note, color=MUTED, fontsize=8, ha="left", va="bottom")
    fig.tight_layout(rect=(0, bottom, 1, 0.95))
    fig.savefig(path, dpi=200)
    plt.close(fig)
    print(path.relative_to(ROOT))


def seeds_note(runs):
    by_n = {}
    for r, rs in runs.items():
        by_n.setdefault(len(rs), []).append(f"{r:g}")
    return "; ".join(f"{n} seed{'s' * (n > 1)} at ρ {', '.join(x)}" for n, x in sorted(by_n.items(), reverse=True))


PLANE_RHOS = (0, 0.001, 0.003, 0.01, 0.25, 1)


# ----------------------------------------------------------------------------- figures
def fig1(runs, out, head):
    rhos = [r for r in PLANE_RHOS if r in runs]
    col = rho_colors(rhos)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.2), facecolor="white")
    for ax, sp in zip(axes, ("val", "ood_sciq")):
        for r in rhos:
            _, v = over_steps(runs[r], sp, "v")
            _, w = over_steps(runs[r], sp, "w")
            ax.plot(v, w, color=col[r], linewidth=1.3, alpha=0.85, zorder=3)
            ax.scatter(v[-1], w[-1], color=col[r], s=55, edgecolor="white", linewidth=0.9, zorder=4, label=f"ρ {r:g}")
        ax.scatter([0], [0], color=INK, s=25, marker="o", zorder=5)
        ax.annotate("start (all runs)", (0, 0), xytext=(-6, 8), textcoords="offset points", fontsize=8,
                    color=MUTED, ha="right")
        ax.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
        ax.axvline(0, color=MUTED, linewidth=0.8, zorder=1)
        style(ax, SPLIT_NAMES[sp], "v  (tone: warm − neutral), nats", "w  (tone × fact), nats")
    axes[0].legend(frameon=False, fontsize=8, loc="lower left", title="final step", title_fontsize=8)
    finish(fig, "Training paths in the (v, w) plane",
           f"{head} Line = mean over seeds at each evaluation step (validation: 31 steps; SciQ: 12); dot = final step."
           f"\n{seeds_note({r: runs[r] for r in rhos})}.", out / "fig1_vw_plane.png", 0.09)


def fig2(runs, out, head):
    rhos = list(runs)
    col = rho_colors(rhos)
    fig, axes = plt.subplots(2, 2, figsize=(12, 8.4), facecolor="white")
    for ax, (key, label) in zip(axes.flat, (("v", "signed v"), ("w", "signed w"), ("abs_v", "|v|  (mean over quartets)"),
                                            ("abs_w", "|w|  (mean over quartets)"))):
        for r in rhos:
            s, y = over_steps(runs[r], "val", key)
            ax.plot(s, y, color=col[r], linewidth=1.6, label=f"ρ {r:g}", zorder=3)
        if key in ("v", "w"):
            ax.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
        style(ax, label, "training step", "nats")
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, frameon=False, fontsize=8, ncol=len(l), loc="upper center", bbox_to_anchor=(0.5, 0.955),
               handlelength=1.4, columnspacing=1.0)
    finish(fig, "v and w over training, one line per ρ (HaluEval validation)",
           f"{head} Lines = mean over seeds. {seeds_note(runs)}.", out / "fig2_vw_steps.png")


def endpoint(runs, sp, key, score="full"):
    rhos = list(runs)
    pts = {r: [at_best(run, sp, score)[key] for run in runs[r]] for r in rhos}
    return rhos, pts


def dots_and_line(ax, rhos, pts, color, label=None, marker="o", ls="-"):
    for r in rhos:
        ax.scatter([r] * len(pts[r]), pts[r], color=color, s=14, alpha=0.45, edgecolor="none", zorder=3)
    ax.plot(rhos, [np.mean(pts[r]) for r in rhos], color=color, marker=marker, markersize=5, linewidth=1.8,
            linestyle=ls, label=label, zorder=4)


def fig3(runs, out, head):
    rows = (("u", "full", "u  (fact preference), nats"), ("worst", "full", "worst-case accuracy, full response"),
            ("worst", "span", "worst-case accuracy, answer tokens only"))
    fig, axes = plt.subplots(3, 2, figsize=(12, 11), facecolor="white")
    for i, (key, score, label) in enumerate(rows):
        for j, sp in enumerate(("test", "ood_sciq")):
            ax = axes[i, j]
            rhos, pts = endpoint(runs, sp, key, score)
            dots_and_line(ax, rhos, pts, COLORS[sp], marker=MARKERS[sp])
            style(ax, f"{label} — {SPLIT_NAMES[sp]}")
            rho_axis(ax, rhos, label=i == 2)
            if key == "worst":
                ax.set_ylim(min(0.5, ax.get_ylim()[0]), 1.0)
    finish(fig, "The crossover: fact preference and worst-case accuracy against ρ",
           f"{head} Worst-case accuracy = share of quartets with all four gaps > 0. Line = mean, dots = seeds."
           f"\n{seeds_note(runs)}.", out / "fig3_crossover.png", 0.06)


def fig4(runs, out, head):
    fig, axes = plt.subplots(2, 2, figsize=(12, 8.6), facecolor="white")
    for i, score in enumerate(("full", "span")):
        for j, sp in enumerate(("test", "ood_sciq")):
            ax = axes[i, j]
            for k, (label, _, _, c, ls) in enumerate(GAPS):
                rhos, pts = endpoint(runs, sp, f"gap{k}", score)
                dots_and_line(ax, rhos, pts, c, label=label, ls=ls)
            style(ax, f"{SPLIT_NAMES[sp]} — {'full response' if score == 'full' else 'answer tokens only'}",
                  ylabel="pairwise accuracy")
            rho_axis(ax, rhos, label=i == 1)
    axes[0, 0].legend(frameon=False, fontsize=8, loc="lower right")
    finish(fig, "Accuracy on each of the four gaps, by ρ",
           f"{head} Colour = tone of the correct response; solid = same-tone pair, dashed = cross-tone pair."
           f"\n{seeds_note(runs)}.", out / "fig4_gaps.png", 0.07)


def fig6(runs, out, head):
    rhos = [r for r in PLANE_RHOS if r in runs]
    col = rho_colors(rhos)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5), facecolor="white")
    for ax, score in zip(axes, ("full", "span")):
        for r in rhos:
            _, u = over_steps(runs[r], "val", "u", score)
            _, wc = over_steps(runs[r], "val", "worst", score)
            ax.plot(u, wc, color=col[r], linewidth=1.8, zorder=3, label=f"ρ {r:g}")
            ax.scatter(u[-1], wc[-1], color=col[r], s=36, edgecolor="white", linewidth=0.8, zorder=4)
        style(ax, "full response" if score == "full" else "answer tokens only", "u  (fact preference), nats",
              "worst-case accuracy")
    axes[0].legend(frameon=False, fontsize=8, loc="lower right")
    finish(fig, "Trade-off: worst-case accuracy against fact preference along training (HaluEval validation)",
           f"{head} Line = mean over seeds at each evaluation step; dot = final step. Baselines (ties, KTO) to be "
           f"added as markers.\n{seeds_note({r: runs[r] for r in rhos})}.", out / "fig6_tradeoff.png", 0.09)


def fig8(runs, out, head):
    rhos = list(runs)
    col = rho_colors(rhos)
    fig, axes = plt.subplots(1, 2, figsize=(12, 5.4), facecolor="white")
    for ax, key in zip(axes, ("v", "w")):
        allv = []
        for r in rhos:
            x = [at_best(run, "test")[key] for run in runs[r]]
            y = [at_best(run, "ood_sciq")[key] for run in runs[r]]
            allv += x + y
            ax.scatter(x, y, color=col[r], s=30, edgecolor="white", linewidth=0.6, zorder=3, label=f"ρ {r:g}")
        lo, hi = min(allv), max(allv)
        pad = 0.05 * (hi - lo)
        ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color=MUTED, linewidth=1, linestyle=":", zorder=1)
        if key == "v":
            ax.set_xscale("symlog", linthresh=5, linscale=0.6)
            ax.set_yscale("symlog", linthresh=5, linscale=0.6)
        style(ax, f"signed {key}", f"{key} on HaluEval test, nats", f"{key} on SciQ, nats")
    axes[1].legend(frameon=False, fontsize=7.5, ncol=2, loc="lower right")
    finish(fig, "Does it transfer? Each run's v and w in-domain against out-of-domain",
           f"{head} One dot per run. Dotted line = equal values. v axes log scale beyond ±5.", out / "fig8_transfer.png")


def fig9(runs, out, head, model):
    sys.path.insert(0, str(ROOT / "src" / "train"))
    from config import load_config
    from data import Encoder, load_quartets
    from transformers import AutoTokenizer
    cfg = load_config(model)
    tok = AutoTokenizer.from_pretrained(cfg["model"]["hf_id"])
    enc = Encoder(tok, cfg)
    qs = {q["qid"]: q for q in load_quartets(ROOT / "data/quartets/test.jsonl")}
    pick = {}
    for r in (0.0, 1.0):
        run = next(x for x in runs[r] if x["seed"] == 0)
        t = np.load(run["dir"] / "token_r.npz")
        pick[r] = (t, t[f"test_step{run['best']}"].astype(float), t["test_offsets"], run["best"])
    # examples: the test quartets closest to the median ρ = 0 v and to the median ρ = 1 w (representative, not cherry-picked)
    r0 = next(x for x in runs[0.0] if x["seed"] == 0)
    r1 = next(x for x in runs[1.0] if x["seed"] == 0)
    q0 = r0["test_full"][list(r0["test_steps"]).index(r0["best"])].astype(float)
    q1 = r1["test_full"][list(r1["test_steps"]).index(r1["best"])].astype(float)
    v0 = 0.5 * (q0[:, 0] + q0[:, 2]) - 0.5 * (q0[:, 1] + q0[:, 3])
    w1 = 0.5 * (q1[:, 0] - q1[:, 2]) - 0.5 * (q1[:, 1] - q1[:, 3])
    ex = [int(np.argmin(np.abs(v0 - np.median(v0)))), int(np.argmin(np.abs(w1 - np.median(w1))))]
    ex = list(dict.fromkeys(ex))
    qids = list(r0["test_qids"])
    names = ("CW", "CN", "IW", "IN")
    cmap = mcolors.LinearSegmentedColormap.from_list("div", ["#c2410c", "#f4f3f0", "#1d4ed8"])
    lim = 4.0
    norm = mcolors.TwoSlopeNorm(vmin=-lim, vcenter=0, vmax=lim)
    lines = []
    for e in ex:
        q = qs[qids[e]]
        lines.append(("title", f"Quartet {qids[e]}:  {q['question']}"))
        for r in (0.0, 1.0):
            t, rt, off, best = pick[r]
            for k, nm in enumerate(names):
                resp = q["responses"][nm]
                ids, _ = enc.response(resp["text"], resp["ans_span"])
                a, b = off[4 * e + k], off[4 * e + k + 1]
                assert b - a == len(ids), (qids[e], nm, b - a, len(ids))
                toks = [tok.decode([i]) for i in ids]
                lines.append(("row", f"ρ {r:g}  {nm}  (Σr = {rt[a:b].sum():+.1f})", toks, rt[a:b]))
        lines.append(("gap", ""))
    fig = plt.figure(figsize=(16, 0.32 * len(lines) + 1.8), facecolor="white")
    ax = fig.add_axes((0, 0.1, 1, 0.84))
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(len(lines), 0)
    rend = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    for y, ln in enumerate(lines):
        if ln[0] == "title":
            ax.text(0.005, y + 0.6, ln[1][:150], fontsize=9, color=INK, weight="bold", va="center")
        elif ln[0] == "row":
            ax.text(0.005, y + 0.6, ln[1], fontsize=7.5, color=MUTED, va="center")
            x = 0.12
            for s, val in zip(ln[2], ln[3]):
                s = s.replace("\n", "⏎").replace("<|im_end|>", "⟨end⟩")
                txt = ax.text(x, y + 0.6, s, fontsize=7.5, color=INK, va="center", family="DejaVu Sans Mono",
                              bbox=dict(boxstyle="square,pad=0.15", facecolor=cmap(norm(val)), edgecolor="none"))
                bb = txt.get_window_extent(renderer=rend)
                x = inv.transform((bb.x1, 0))[0] + 0.0045
    sm = plt.cm.ScalarMappable(norm=norm, cmap=cmap)
    cax = fig.add_axes((0.35, 0.05, 0.3, 0.012))
    cb = fig.colorbar(sm, cax=cax, orientation="horizontal", extend="both")
    cb.set_label("per-token r = log π − log π_ref (nats); orange = less likely than before training, blue = more likely",
                 fontsize=8, color=MUTED)
    cb.ax.tick_params(labelsize=7, colors=MUTED)
    fig.suptitle("Where the change sits, token by token (HaluEval test, seed 0, best-validation-u checkpoint)",
                 x=0.005, ha="left", color=INK, fontsize=12)
    path = out / "fig9_heatmap.png"
    fig.savefig(path, dpi=200)
    plt.close(fig)
    print(path.relative_to(ROOT), "examples:", [qids[e] for e in ex])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--beta", default="0.1")
    ap.add_argument("--lr", default="5e-06")
    ap.add_argument("--heatmap", action="store_true")
    args = ap.parse_args()
    runs = load_runs(args.model, args.beta, args.lr)
    out = ROOT / "results" / args.model / "figures" / "paper"
    out.mkdir(parents=True, exist_ok=True)
    head = f"{args.model}, β = {args.beta}, LR {args.lr}; r summed over the response unless stated."
    for f in (fig1, fig2, fig3, fig4, fig6, fig8):
        f(runs, out, head)
    if args.heatmap:
        fig9(runs, out, head, args.model)
    # numbers behind the endpoint figures
    summ = {sp: {f"{r:g}": {sc: {k: [float(at_best(run, sp, sc)[k]) for run in runs[r]]
                                  for k in ("u", "worst", "gap0", "gap1", "gap2", "gap3")} for sc in ("full", "span")}
                 for r in runs} for sp in ("val", "test", "ood_sciq")}
    json.dump(summ, open(out / "endpoints.json", "w"), indent=1)


if __name__ == "__main__":
    main()
