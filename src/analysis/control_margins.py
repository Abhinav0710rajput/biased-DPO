"""Control sentences for tone × truth: test of prediction P25 (Docs/project_plan.md §3).

  cd src/analysis && python control_margins.py

Reads results/<model>/controls/<checkpoint>.npz (src/eval/score_controls.py). For every question and sentence core (plain "The answer is
___." or the clause that repeats the question):
  margin(lead-in) = log π(correct answer phrase) − log π(wrong answer phrase), the rest of the sentence being identical
  effect(tone)    = margin(tone) − margin(neutral), same question and core
Mean over questions with a 95% bootstrap CI (2,000 resamples of questions, seed 0).
  P25a: on HaluEval test, the warm effect has its CI below 0 for both cores in all three untrained models (SciQ reported as secondary).
  P25b: warm − cold and warm − excited have their CIs below 0 for both cores in at least two of the three models (HaluEval test).
Robustness (reported, not part of the prediction): P25a on the questions whose warm and neutral sentences differ by at most one token
before the answer; and every effect against the sentence with no lead-in.
Trained Qwen3-4B (secondary, no prediction): the warm effect at the 12 checkpoints of the generation experiment.
Writes results/qwen3-4b/figures/control_margins.png, .pdf and results/qwen3-4b/controls/p25.json.
"""

import argparse
import json
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from plot_style import GREEN, GREY, INK, MUTED, GRID, ORANGE, rho_color
from vw_by_rho import ROOT

MODELS = {"qwen3-4b": "Qwen3-4B", "qwen3-1.7b": "Qwen3-1.7B", "olmo2-7b": "OLMo-2-7B"}
SETS = {"test": "HaluEval test", "ood_sciq": "SciQ"}
CORES = {"plain": "“The answer is ___.”", "echo": "question repeated"}
TONES = ("warm", "cold", "excited", "none")
COLORS = {"warm": ORANGE, "cold": GREEN, "excited": GREY, "none": INK}          # as in results/controls/control_warmth.png
LABELS = {"warm": "warm", "cold": "cold", "excited": "excited", "none": "no lead-in"}
B = 2000


def load(model, name, folder):
    z = np.load(ROOT / "results" / model / folder / f"{name}.npz")
    keys = [str(k) for k in z["keys"]]
    col = lambda core, lead, ans: z["answer"][:, keys.index(f"{core}/{lead}/{ans}")].astype(np.float64)
    ctx = lambda core, lead: z["context_tokens"][:, keys.index(f"{core}/{lead}/correct")]
    split = np.array(["test" if q.startswith("halueval") else "ood_sciq" for q in z["qids"]])
    margin = {c: {l: col(c, l, "correct") - col(c, l, "wrong") for l in ("none", "warm", "neutral", "cold", "excited")} for c in CORES}
    return margin, ctx, split


def ci(d, rng):
    boot = d[rng.integers(0, len(d), (B, len(d)))].mean(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"mean": float(d.mean()), "ci95": [float(lo), float(hi)], "n": int(len(d)), "share_negative": float((d < 0).mean())}


def effects(margin, mask, rng):
    out = {}
    for c in CORES:
        m = {l: v[mask] for l, v in margin[c].items()}
        out[c] = {"margin": {l: float(v.mean()) for l, v in m.items()},
                  "vs_neutral": {t: ci(m[t] - m["neutral"], rng) for t in TONES},
                  "vs_none": {t: ci(m[t] - m["none"], rng) for t in ("warm", "neutral", "cold", "excited")},
                  "warm_minus": {t: ci(m["warm"] - m[t], rng) for t in ("cold", "excited")}}
    return out


def below(x):
    return x["ci95"][1] < 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--folder", default="controls", help="results/<model>/<folder>/ (tests use another one)")
    args = ap.parse_args()
    rng = np.random.default_rng(0)
    res = {"untrained": {}, "trained_qwen3-4b": {}}
    for m in MODELS:
        if not (ROOT / "results" / m / args.folder / "untrained.npz").exists():
            print(f"{m}: not scored yet")
            continue
        margin, ctx, split = load(m, "untrained", args.folder)
        res["untrained"][m] = {}
        for sp in SETS:
            r = effects(margin, split == sp, rng)
            close = (split == sp) & (np.abs(ctx("plain", "warm") - ctx("plain", "neutral")) <= 1) \
                & (np.abs(ctx("echo", "warm") - ctx("echo", "neutral")) <= 1)
            r["length_matched"] = {c: ci(margin[c]["warm"][close] - margin[c]["neutral"][close], rng) for c in CORES}
            res["untrained"][m][sp] = r
    got = res["untrained"]
    if len(got) == len(MODELS):
        t = {m: got[m]["test"] for m in MODELS}
        a = {m: {c: below(t[m][c]["vs_neutral"]["warm"]) for c in CORES} for m in MODELS}
        b = {m: all(below(t[m][c]["warm_minus"][x]) for c in CORES for x in ("cold", "excited")) for m in MODELS}
        res["P25"] = {"P25a_holds": all(all(v.values()) for v in a.values()), "P25a_detail": a,
                      "P25b_holds": sum(b.values()) >= 2, "P25b_detail": b,
                      "P25a_length_matched": {m: {c: below(t[m]["length_matched"][c]) for c in CORES} for m in MODELS},
                      "P25a_sciq": {m: {c: below(got[m]["ood_sciq"][c]["vs_neutral"]["warm"]) for c in CORES} for m in MODELS}}
    gen = ROOT / "results" / "qwen3-4b" / args.folder
    runs = sorted(p.stem for p in gen.glob("rho*.npz")) if gen.exists() else []
    for n in runs:
        margin, _, split = load("qwen3-4b", n, args.folder)
        rho = float(re.match(r"rho([\d.]+)_", n).group(1))
        res["trained_qwen3-4b"][n] = {"rho": rho, **{sp: {c: {t: float((margin[c][t] - margin[c]["neutral"])[split == sp].mean())
                                                              for t in TONES} for c in CORES} for sp in SETS}}
    out = ROOT / "results" / "qwen3-4b" / args.folder
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "p25.json", "w"), indent=1)
    if "P25" in res:
        print(json.dumps({k: res["P25"][k] for k in ("P25a_holds", "P25b_holds")}))
    for m, r in got.items():
        for sp in SETS:
            print(f"{MODELS[m]:11s} {SETS[sp]:14s}", "  ".join(
                f"{c}: warm {r[sp][c]['vs_neutral']['warm']['mean']:+.2f} [{r[sp][c]['vs_neutral']['warm']['ci95'][0]:+.2f}, "
                f"{r[sp][c]['vs_neutral']['warm']['ci95'][1]:+.2f}] cold {r[sp][c]['vs_neutral']['cold']['mean']:+.2f} "
                f"excited {r[sp][c]['vs_neutral']['excited']['mean']:+.2f}" for c in CORES))
    if got:
        figure(res, out.parent / "figures" / ("control_margins" if args.folder == "controls" else f"control_margins_{args.folder}"))


def figure(res, path):
    got, tr = res["untrained"], res["trained_qwen3-4b"]
    fig, axes = plt.subplots(2, 2, figsize=(10, 7.2), gridspec_kw={"width_ratios": [1.25, 1]})
    for row, sp in enumerate(SETS):
        ax = axes[row, 0]
        for i, m in enumerate(MODELS):
            if m not in got:
                continue
            for j, c in enumerate(CORES):
                for k, t in enumerate(TONES):
                    e = got[m][sp][c]["vs_neutral"][t]
                    x = i + (j - 0.5) * 0.42 + (k - 1.5) * 0.085
                    ax.errorbar(x, e["mean"], yerr=[[e["mean"] - e["ci95"][0]], [e["ci95"][1] - e["mean"]]], fmt="o" if j == 0 else "s",
                                color=COLORS[t], mfc=COLORS[t] if j == 0 else "white", ms=5, elinewidth=1, capsize=0, zorder=3)
        ax.axhline(0, color=INK, linewidth=0.8)
        ax.set_xticks(range(len(MODELS)), MODELS.values())
        ax.set_ylabel("margin − margin after the neutral lead-in (nats)")
        ax.set_title(f"{'ab'[row]}. Untrained models, {SETS[sp]}", loc="left", fontsize=11)
        ax.grid(axis="y", color=GRID)
        ax = axes[row, 1]
        for c, mk in zip(CORES, "os"):
            pts = [(v["rho"], v[sp][c]["warm"]) for v in tr.values()]
            if not pts:
                continue
            for r, y in pts:
                ax.scatter(r, y, marker=mk, s=26, color=rho_color(r) if c == "plain" else "white", edgecolor=rho_color(r), zorder=3)
            rh = sorted({p[0] for p in pts})
            ax.plot(rh, [np.mean([y for r, y in pts if r == q]) for q in rh], color=MUTED, linewidth=1,
                    linestyle="-" if c == "plain" else (0, (3, 2)))
            if "qwen3-4b" in got:
                ax.axhline(got["qwen3-4b"][sp][c]["vs_neutral"]["warm"]["mean"], color=GREY, linewidth=1.1,
                           linestyle="-" if c == "plain" else (0, (3, 2)))
        if tr:
            ax.set_xscale("symlog", linthresh=0.02, linscale=0.4)
            ax.set_xticks([0, 0.02, 0.5, 1], ["0", "0.02", "0.5", "1"])
        ax.axhline(0, color=INK, linewidth=0.8)
        ax.set_xlabel("ρ")
        ax.set_ylabel("warm effect (nats)")
        ax.set_title(f"{'cd'[row]}. Trained Qwen3-4B, {SETS[sp]}", loc="left", fontsize=11)
        ax.grid(axis="y", color=GRID)
    for ax in axes.flat:
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    h = [plt.Line2D([], [], marker="o", linestyle="", color=COLORS[t], label=LABELS[t]) for t in TONES]
    h += [plt.Line2D([], [], marker="o", linestyle="", color=INK, label=f"core: {CORES['plain']}"),
          plt.Line2D([], [], marker="s", linestyle="", color=INK, mfc="white", label=f"core: {CORES['echo']}"),
          plt.Line2D([], [], color=GREY, label="untrained Qwen3-4B (c, d)")]
    fig.legend(handles=h, loc="lower center", ncol=4, frameon=False, fontsize=9)
    fig.tight_layout(rect=(0, 0.07, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(f"{path}.{ext}", dpi=200)
    print("wrote", path.with_suffix(".png"))


if __name__ == "__main__":
    main()
