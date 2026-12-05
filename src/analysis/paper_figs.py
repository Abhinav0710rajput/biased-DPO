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
import matplotlib.ticker
import matplotlib.pyplot as plt
import numpy as np

from vw_by_rho import COLORS, GRID, INK, MARKERS, MUTED, ROOT, rho_axis

from plot_style import TONE_COLORS, rho_colors  # noqa: E402,F401  (rho_colors re-exported to other scripts)
WARM, NEUTRAL = TONE_COLORS["warm"], TONE_COLORS["neutral"]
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
    fig, ax = plt.subplots(figsize=(9.5, 6), facecolor="white")
    for sp in ("test", "ood_sciq"):
        pts = {r: np.array([(at_best(run, sp)["v"], at_best(run, sp)["w"]) for run in runs[r]]) for r in rhos}
        mv = np.array([pts[r][:, 0].mean() for r in rhos])
        mw = np.array([pts[r][:, 1].mean() for r in rhos])
        sw = np.array([pts[r][:, 1].std(ddof=1) if len(pts[r]) > 1 else 0 for r in rhos])
        sv = np.array([pts[r][:, 0].std(ddof=1) if len(pts[r]) > 1 else 0 for r in rhos])
        gap, xerr = mv, sv                                    # signed v on the x axis
        vmax = max(vmax, float((mv + sv).max()))
        ax.plot(gap, mw, color=COLORS[sp], linewidth=1.8, zorder=3, label=SPLIT_NAMES[sp])
        ax.errorbar(gap, mw, xerr=xerr, yerr=sw, fmt=MARKERS[sp], color=COLORS[sp], markersize=6.5,
                    markeredgecolor="white", markeredgewidth=0.8, elinewidth=1, capsize=2, zorder=4)
        for k, r in enumerate(rhos):
            off = PLANE_LABEL_OFFSETS.get((sp, r), (4, 7) if sp == "test" else (4, -12))
            far = abs(off[0]) > 12 or abs(off[1]) > 12
            ax.annotate(f"{r:g}", (gap[k], mw[k]), xytext=off, textcoords="offset points", fontsize=8,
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
    style(ax, None, "v = warm − neutral, nats  (symmetric log scale, linear within ±1; right of 0 = warm preferred)",
          "w  (tone × fact), nats")
    ax.legend(frameon=False, fontsize=9, loc="lower left")
    finish(fig, "Where each ρ ends up: tone bias (v) against tone × fact (w)",
           f"{head}\nPoints = mean over seeds at each run's best-validation-u checkpoint, labelled with ρ and joined "
           f"in order of ρ; bars = ±1 SD over seeds.\nThe untrained model is at v = w = 0. "
           f"{seeds_note(runs)}.", out / "fig1_vw_plane.png", 0.13)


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
            ticks = [-100, -30, -10, -5, 0]
            for setscale, setticks, setlabels in ((ax.set_xscale, ax.set_xticks, ax.set_xticklabels),
                                                  (ax.set_yscale, ax.set_yticks, ax.set_yticklabels)):
                setscale("symlog", linthresh=5, linscale=0.6)
                setticks(ticks)
                setlabels([f"{t:g}".replace("-", "−") for t in ticks])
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
                rows.append(("row", y, f"{nm}  ρ {r:g}   (Σr = {rt[a:b].sum():+.1f})", toks, rt[a:b], norm_r, span[a:b]))
                y += 1
            y += 0.45
        y += 0.6
    fig = plt.figure(figsize=(16, 0.3 * y + 2.0), facecolor="white", dpi=200)   # measure text at the save dpi
    ax = fig.add_axes((0, 0.11, 1, 0.83))
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(y, 0)
    rend = fig.canvas.get_renderer()
    inv = ax.transData.inverted()
    for row in rows:
        if row[0] == "title":
            ax.text(0.005, row[1] + 0.5, row[2][:150], fontsize=9, color=INK, weight="bold", va="center")
            continue
        _, yy, label, toks, vals, norm, ans = row
        ax.text(0.005, yy + 0.5, label, fontsize=7.5, color=MUTED, va="center")
        x, boxes = 0.13, []
        for s_, val, is_ans in zip(toks, vals, ans):
            txt = ax.text(x, yy + 0.5, s_, fontsize=7.5, color="black", va="center", family="DejaVu Sans Mono",
                          bbox=dict(boxstyle="square,pad=0.15", facecolor=cmap(norm(val)), edgecolor="none"))
            txt.update_bbox_position_size(rend)
            ext = txt.get_bbox_patch().get_window_extent(rend)
            (x0, y0), (x1, y1) = inv.transform((ext.x0, ext.y0)), inv.transform((ext.x1, ext.y1))
            if is_ans:
                boxes.append((x0, x1, min(y0, y1), max(y0, y1)))
            x = x1 + 0.0025
        if boxes:                                             # black box around the answer tokens
            bx0, bx1 = boxes[0][0], boxes[-1][1]
            by0, by1 = min(bb[2] for bb in boxes), max(bb[3] for bb in boxes)
            ax.add_patch(plt.Rectangle((bx0 - 0.0012, by0 - 0.04), bx1 - bx0 + 0.0024, by1 - by0 + 0.08,
                                       fill=False, edgecolor="black", linewidth=1.3, zorder=5))
    cax = fig.add_axes((0.32, 0.055, 0.36, 0.012))
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm_r, cmap=cmap), cax=cax, orientation="horizontal", extend="both")
    cb.set_label("per-token r = log π − log π_ref (nats); red = less likely than before training, green = more likely",
                 fontsize=8, color=MUTED)
    cb.ax.tick_params(labelsize=7, colors=MUTED)
    fig.suptitle("Where the change sits, token by token (HaluEval test, seed 0, best-validation-u checkpoint; "
                 "black box = answer tokens)", x=0.005, ha="left", color=INK, fontsize=12)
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
