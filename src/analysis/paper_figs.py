"""Interim versions of the planned paper figures (plan §10.5; the list of 10 plots proposed 2026-11), from results/.

  python src/analysis/paper_figs.py --model qwen3-4b                 # figures 1, 2, 3, 4, 6, 8
  python src/analysis/paper_figs.py --model qwen3-4b --heatmap       # also figure 9 (needs the Qwen tokenizer)

All scores are on r = log π − log π_untrained summed over the response (the DPO implicit reward up to β), per quartet,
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
import matplotlib.ticker
import matplotlib.pyplot as plt
import numpy as np

from vw_by_rho import COLORS, GRID, INK, MARKERS, MUTED, ROOT, rho_axis

from plot_style import (SPLIT_NAMES, TONE_COLORS, clean, panel_title, qlabel, rho_colors, rho_label,  # noqa: E402,F401
                        sym)  # rho_colors re-exported to other scripts
WARM, NEUTRAL = TONE_COLORS["warm"], TONE_COLORS["neutral"]
GAPS = [  # (label, i, j, colour = tone of the correct response, linestyle: same-tone solid, cross-tone dashed)
    ("CW $\\succ$ IW  ($u + w$, matched)", 0, 2, WARM, "-"),
    ("CN $\\succ$ IN  ($u − w$, matched)", 1, 3, NEUTRAL, "-"),
    ("CW $\\succ$ IN  ($u + v$, crossed)", 0, 3, WARM, "--"),
    ("CN $\\succ$ IW  ($u − v$, crossed)", 1, 2, NEUTRAL, "--"),
]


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


def style(ax, title=None, xlabel=None, ylabel=None, letter=None):
    if title:
        panel_title(ax, letter, title)
    if xlabel:
        ax.set_xlabel(xlabel)
    if ylabel:
        ax.set_ylabel(ylabel)
    clean(ax, grid="both")


def finish(fig, *args, **_):
    """ACL style: no suptitle or footer; what the figure shows is in the caption. Accepts the old call
    finish(fig, title, note, path, bottom) of other scripts and ignores title and note."""
    path = next(x for x in args if hasattr(x, "suffix"))
    fig.tight_layout()
    fig.savefig(path, dpi=300)
    fig.savefig(str(path)[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
    plt.close(fig)
    print(path.relative_to(ROOT))


def seeds_note(runs):
    by_n = {}
    for r, rs in runs.items():
        by_n.setdefault(len(rs), []).append(f"{r:g}")
    return "; ".join(f"{n} seed{'s' * (n > 1)} at ρ {', '.join(x)}" for n, x in sorted(by_n.items(), reverse=True))


PLANE_RHOS = (0, 0.001, 0.003, 0.01, 0.25, 1)


# ----------------------------------------------------------------------------- figures
# hand-placed labels where points crowd (offsets in points)
PLANE_LABEL_OFFSETS = {("test", 0.125): (-26, 14), ("test", 1.0): (6, 18), ("test", 0.25): (-6, -20),
                       ("test", 0.5): (16, 10)}


def fig1(runs, out, head):
    """Where each ρ ends up in the (v, w) plane: mean ± SD over seeds at the best-validation-u checkpoint, joined in
    order of ρ. x = signed v on a symmetric-log axis (log for |v| > 1, linear in between), so each 10× reduction of the
    tone gap takes the same width, moving right = less tone bias, and a v that overshoots to > 0 (warm preferred, e.g.
    Qwen3-1.7B on SciQ at large ρ) is still shown. (Over-training dynamics: fig2.)"""
    rhos = list(runs)
    vmax = 0.0
    fig, ax = plt.subplots(figsize=(7.2, 4.4))
    for sp in ("test", "ood_sciq"):
        pts = {r: np.array([(at_best(run, sp)["v"], at_best(run, sp)["w"]) for run in runs[r]]) for r in rhos}
        mv = np.array([pts[r][:, 0].mean() for r in rhos])
        mw = np.array([pts[r][:, 1].mean() for r in rhos])
        sw = np.array([pts[r][:, 1].std(ddof=1) if len(pts[r]) > 1 else 0 for r in rhos])
        sv = np.array([pts[r][:, 0].std(ddof=1) if len(pts[r]) > 1 else 0 for r in rhos])
        gap, xerr = mv, sv                                    # signed v on the x axis
        vmax = max(vmax, float((mv + sv).max()))
        ax.plot(gap, mw, color=COLORS[sp], linewidth=1.3, zorder=3, label=SPLIT_NAMES[sp])
        ax.errorbar(gap, mw, xerr=xerr, yerr=sw, fmt=MARKERS[sp], color=COLORS[sp], markersize=4.5,
                    markeredgecolor="white", markeredgewidth=0.6, elinewidth=0.8, capsize=1.5, zorder=4)
        for k, r in enumerate(rhos):
            off = PLANE_LABEL_OFFSETS.get((sp, r), (4, 7) if sp == "test" else (4, -12))
            far = abs(off[0]) > 12 or abs(off[1]) > 12
            ax.annotate(f"{r:g}", (gap[k], mw[k]), xytext=off, textcoords="offset points", fontsize=6.5,
                        color=COLORS[sp], ha="right" if off[0] < 0 else "left",
                        arrowprops=dict(arrowstyle="-", color=COLORS[sp], linewidth=0.6) if far else None)
    ax.set_xscale("symlog", linthresh=1, linscale=0.5)
    hi = 1.0 if vmax <= 0.5 else 3.0 if vmax <= 2 else 10.0 if vmax <= 8 else 30.0
    ticks = [t for t in (-100, -30, -10, -3, -1, 0, 1, 3, 10, 30) if t <= hi]
    ax.set_xlim(-120, hi)                                     # big tone gap (v << 0) on the left
    ax.set_xticks(ticks)
    ax.set_xticklabels([f"{t:g}".replace("-", "−") for t in ticks])
    ax.xaxis.set_minor_locator(matplotlib.ticker.NullLocator())
    ax.axvline(0, color=MUTED, linewidth=0.8, zorder=1)
    ax.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
    style(ax, None, qlabel("v", change=True).replace("\n", " "), qlabel("w", change=True))
    ax.legend(frameon=False, loc="lower left")
    finish(fig, out / "fig1_vw_plane.png")


def fig2(runs, out, head):
    rhos = list(runs)
    col = rho_colors(rhos)
    fig, axes = plt.subplots(2, 2, figsize=(7.4, 5.6))
    panels = (("v", sym("v"), qlabel("v", change=True)), ("w", sym("w"), qlabel("w", change=True)),
              ("abs_v", f"|{sym('v')}|, mean over quartets", f"|{sym('v')}| (nats, change from untrained)"),
              ("abs_w", f"|{sym('w')}|, mean over quartets", f"|{sym('w')}| (nats, change from untrained)"))
    for ax, letter, (key, title, ylabel) in zip(axes.flat, "abcd", panels):
        for r in rhos:
            s, y = over_steps(runs[r], "val", key)
            ax.plot(s, y, color=col[r], linewidth=1.1, label=rho_label(r), zorder=3)
        if key in ("v", "w"):
            ax.axhline(0, color=MUTED, linewidth=0.8, zorder=1)
        style(ax, title, "Training step", ylabel, letter)
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.legend(h, l, frameon=False, fontsize=6.5, ncol=6, loc="upper center", handlelength=1.2, columnspacing=0.8)
    fig.savefig(out / "fig2_vw_steps.png", dpi=300)
    fig.savefig(str(out / "fig2_vw_steps.png")[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
    plt.close(fig)
    print((out / "fig2_vw_steps.png").relative_to(ROOT))


def endpoint(runs, sp, key, score="full"):
    rhos = list(runs)
    pts = {r: [at_best(run, sp, score)[key] for run in runs[r]] for r in rhos}
    return rhos, pts


def dots_and_line(ax, rhos, pts, color, label=None, marker="o", ls="-"):
    for r in rhos:
        ax.scatter([r] * len(pts[r]), pts[r], color=color, s=8, alpha=0.45, edgecolor="none", zorder=3)
    ax.plot(rhos, [np.mean(pts[r]) for r in rhos], color=color, marker=marker, markersize=3.5, linewidth=1.2,
            linestyle=ls, label=label, zorder=4)


def fig3(runs, out, head):
    rows = (("u", "full", sym("u"), qlabel("u", change=True)),
            ("worst", "full", "Worst-case accuracy, full response", "Worst-case accuracy"),
            ("worst", "span", "Worst-case accuracy, answer tokens only", "Worst-case accuracy"))
    fig, axes = plt.subplots(3, 2, figsize=(7.4, 7.4))
    for i, (key, score, title, ylabel) in enumerate(rows):
        for j, sp in enumerate(("test", "ood_sciq")):
            ax = axes[i, j]
            rhos, pts = endpoint(runs, sp, key, score)
            dots_and_line(ax, rhos, pts, COLORS[sp], marker=MARKERS[sp])
            style(ax, f"{title}, {SPLIT_NAMES[sp]}", ylabel=ylabel if j == 0 else None, letter="abcdef"[2 * i + j])
            rho_axis(ax, rhos, label=i == 2)
            if key == "worst":
                ax.set_ylim(min(0.5, ax.get_ylim()[0]), 1.0)
    finish(fig, out / "fig3_crossover.png")


def fig4(runs, out, head):
    fig, axes = plt.subplots(2, 2, figsize=(7.4, 5.6))
    for i, score in enumerate(("full", "span")):
        for j, sp in enumerate(("test", "ood_sciq")):
            ax = axes[i, j]
            for k, (label, _, _, c, ls) in enumerate(GAPS):
                rhos, pts = endpoint(runs, sp, f"gap{k}", score)
                dots_and_line(ax, rhos, pts, c, label=label, ls=ls)
            style(ax, f"{SPLIT_NAMES[sp]}, {'full response' if score == 'full' else 'answer tokens only'}",
                  ylabel="Pairwise accuracy" if j == 0 else None, letter="abcd"[2 * i + j])
            rho_axis(ax, rhos, label=i == 1)
    axes[0, 0].legend(frameon=False, fontsize=6.5, loc="lower right")
    finish(fig, out / "fig4_gaps.png")


def fig6(runs, out, head):
    rhos = [r for r in PLANE_RHOS if r in runs]
    col = rho_colors(rhos)
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.0))
    for ax, letter, score in zip(axes, "ab", ("full", "span")):
        for r in rhos:
            _, u = over_steps(runs[r], "val", "u", score)
            _, wc = over_steps(runs[r], "val", "worst", score)
            ax.plot(u, wc, color=col[r], linewidth=1.2, zorder=3, label=rho_label(r))
            ax.scatter(u[-1], wc[-1], color=col[r], s=16, edgecolor="white", linewidth=0.6, zorder=4)
        style(ax, "Full response" if score == "full" else "Answer tokens only",
              qlabel("u", ans=score == "span", change=True), "Worst-case accuracy", letter)
    axes[0].legend(frameon=False, loc="lower right")
    finish(fig, out / "fig6_tradeoff.png")


def fig8(runs, out, head):
    rhos = list(runs)
    col = rho_colors(rhos)
    fig, axes = plt.subplots(1, 2, figsize=(7.4, 3.3))
    for ax, letter, key in zip(axes, "ab", ("v", "w")):
        allv = []
        for r in rhos:
            x = [at_best(run, "test")[key] for run in runs[r]]
            y = [at_best(run, "ood_sciq")[key] for run in runs[r]]
            allv += x + y
            ax.scatter(x, y, color=col[r], s=16, edgecolor="white", linewidth=0.4, zorder=3, label=rho_label(r))
        lo, hi = min(allv), max(allv)
        pad = 0.05 * (hi - lo)
        ax.plot([lo - pad, hi + pad], [lo - pad, hi + pad], color=MUTED, linewidth=1, linestyle=":", zorder=1)
        if key == "v":
            ticks = [-100, -30, -10, -5, 0]
            for setscale, setticks, setlabels in ((ax.set_xscale, ax.set_xticks, ax.set_xticklabels),
                                                  (ax.set_yscale, ax.set_yticks, ax.set_yticklabels)):
                setscale("symlog", linthresh=5, linscale=0.6)
                setticks(ticks)
                setlabels([f"{t:g}".replace("-", "−") for t in ticks])
        style(ax, sym(key), f"{sym(key)}, HaluEval test (nats, change from untrained)",
              f"{sym(key)}, SciQ (OOD)\n(nats, change from untrained)", letter)
    axes[1].legend(frameon=False, fontsize=6, ncol=2, loc="lower right")
    finish(fig, out / "fig8_transfer.png")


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
    ref_off = pick[0.0][2]
    assert np.array_equal(ref_off, pick[1.0][2]), "token offsets differ between runs"
    span = pick[0.0][0]["test_span"].astype(bool)
    base = plt.get_cmap("RdYlGn")(np.linspace(0, 1, 256))          # red = less likely, yellow = 0, green = more likely
    base[:, :3] = 0.6 * base[:, :3] + 0.4                            # dimmed (mixed 40% with white) so black text reads
    cmap = mcolors.ListedColormap(base)
    norm_r = mcolors.TwoSlopeNorm(vmin=-4.0, vcenter=0, vmax=4.0)   # r: change from the untrained model
    # rows grouped by response: ρ = 0, then ρ = 1
    rows, y = [], 0.0
    for e in ex:
        q = qs[qids[e]]
        rows.append(("title", y, f"Quartet {qids[e]}:  {q['question']}"))
        y += 1.1
        for k, nm in enumerate(names):
            resp = q["responses"][nm]
            ids, _ = enc.response(resp["text"], resp["ans_span"])
            a, b = ref_off[4 * e + k], ref_off[4 * e + k + 1]
            assert b - a == len(ids), (qids[e], nm, b - a, len(ids))
            toks = [tok.decode([i]).replace("\n", "⏎").replace("<|im_end|>", "⟨end⟩") for i in ids]
            for r in (0.0, 1.0):
                rt = pick[r][1]
                rows.append(("row", y, f"{nm}  ρ = {r:g}   (Σr = {rt[a:b].sum():+.1f})", toks, rt[a:b], norm_r, span[a:b]))
                y += 1
            y += 0.45
        y += 0.6
    # layout in inches at a page-like width, wrapping long responses so the token text stays legible in print
    W, LAB, FS, LINE, GAP = 7.2, 1.45, 7.5, 0.20, 0.025
    meas = plt.figure(figsize=(W, 2), dpi=200)
    rend = meas.canvas.get_renderer()
    def width_in(s_):
        tx = meas.text(0, 0, s_, fontsize=FS, family="DejaVu Sans Mono")
        w_ = tx.get_window_extent(rend).width / 200
        tx.remove()
        return w_ + 0.045                                    # box padding
    items, yy = [], 0.15
    for row in rows:
        if row[0] == "title":
            if items:
                yy += 0.12
            items.append(("title", yy, row[2]))
            yy += 0.30
            continue
        _, _, label, toks, vals, norm, ans = row
        items.append(("label", yy, label))
        x = LAB
        for s_, val, is_ans in zip(toks, vals, ans):
            w_ = width_in(s_)
            if x + w_ > W - 0.05:
                x, yy = LAB, yy + LINE
            items.append(("tok", yy, s_, x, w_, val, is_ans))
            x += w_ + GAP
        yy += LINE + (0.10 if "ρ = 1" in label else 0.0)
    plt.close(meas)
    H = yy + 0.75
    fig = plt.figure(figsize=(W, H), facecolor="white", dpi=200)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_axis_off()
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    for it in items:
        if it[0] == "title":
            import textwrap
            ax.text(0.03, it[1], textwrap.shorten(it[2], 105), fontsize=8, color=INK, weight="bold", va="center")
        elif it[0] == "label":
            ax.text(0.03, it[1], it[2].replace("   ", "  "), fontsize=6.8, color=INK, va="center")
        else:
            _, y0, s_, x0, w_, val, is_ans = it
            ax.add_patch(plt.Rectangle((x0, y0 - LINE * 0.42), w_, LINE * 0.84, facecolor=cmap(norm_r(val)),
                                       edgecolor="black" if is_ans else "none", linewidth=1.0 if is_ans else 0))
            ax.text(x0 + w_ / 2, y0, s_, fontsize=FS, family="DejaVu Sans Mono", ha="center", va="center", color="black")
    cax = fig.add_axes((0.25, 0.42 / H, 0.5, 0.06 / H))
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm_r, cmap=cmap), cax=cax, orientation="horizontal", extend="both")
    cb.set_label("r = log π − log π$_{\\mathrm{untrained}}$ per token (nats); red: less likely, green: more likely",
                 fontsize=7, color=INK)
    cb.ax.tick_params(labelsize=6.5, colors=INK)
    path = out / "fig9_heatmap.png"
    fig.savefig(path, dpi=200)
    fig.savefig(str(path)[:-4] + ".pdf", bbox_inches="tight", pad_inches=0.02)  # vector copy for the paper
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
