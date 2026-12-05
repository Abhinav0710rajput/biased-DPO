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

from plot_style import BLUE, GREEN, GREY, INK, MUTED, GRID, ORANGE
from vw_by_rho import ROOT

MODELS = {"qwen3-4b": "Qwen3-4B", "qwen3-1.7b": "Qwen3-1.7B", "olmo2-7b": "OLMo-2-7B"}
SETS = {"test": "HaluEval test", "ood_sciq": "SciQ (OOD)"}
CORES = {"plain": "“The answer is ___.”", "echo": "question repeated"}
TONES = ("warm", "cold", "excited", "none")
COLORS = {"warm": ORANGE, "cold": GREEN, "excited": GREY, "none": INK, "neutral": BLUE}          # as in results/controls/control_warmth.png
LABELS = {"warm": "warm", "cold": "cold", "excited": "excited", "none": "no lead-in", "neutral": "neutral"}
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
                  "margin_ci": {l: ci(v, rng) for l, v in m.items()},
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
                                                              for t in TONES} for c in CORES} for sp in SETS},
                                       "margin": {sp: {c: {t: float(margin[c][t][split == sp].mean()) for t in (*TONES, "neutral")}
                                                       for c in CORES} for sp in SETS}}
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
    """3 × 2. Tones shown: warm and excited against neutral (cold, close to excited in warmth by the lexicon and SocioT, is in p25.json,
    as is the no-lead-in sentence). Columns: the core ((plain) "The answer is ___." | (echo) the clause that repeats the question).
    y = ½[m(tone) − m(neutral)] (for the warm tone this is w on these sentences), m = log π(correct answer phrase) − log π(wrong
    answer phrase), same question and core, mean over questions; the neutral lead-in is the line at 0. p25.json keeps the
    unhalved difference m(tone) − m(neutral), the unit of the P25 test.
    Rows 1-2: untrained models on HaluEval test (the P25 test) and SciQ; bar = 95% bootstrap CI over questions.
    Row 3: trained Qwen3-4B on HaluEval test at the 12 checkpoints (dots = seeds, line = mean); the untrained model at the left."""
    got, tr = res["untrained"], res["trained_qwen3-4b"]
    tones = ("warm", "excited")
    fig, axes = plt.subplots(3, 2, figsize=(7.4, 8.0), sharey="row", layout="constrained")
    for row, sp in enumerate(SETS):
        for col, c in enumerate(CORES):
            ax = axes[row, col]
            for i, m in enumerate(MODELS):
                if m not in got:
                    continue
                for k, t in enumerate(tones):
                    e = got[m][sp][c]["vs_neutral"][t]
                    mean, lo, hi = e["mean"] / 2, e["ci95"][0] / 2, e["ci95"][1] / 2            # ½[m(tone) − m(neutral)]
                    ax.errorbar(i + (k - 0.5) * 0.22, mean, yerr=[[mean - lo], [hi - mean]], fmt="o",
                                color=COLORS[t], ms=5, elinewidth=1.2, capsize=2, zorder=3, label=LABELS[t] if (i, row, col) == (0, 0, 0) else None)
            ax.set_xticks(range(len(MODELS)), MODELS.values(), fontsize=8)
            ax.set_xlim(-0.5, len(MODELS) - 0.5)
            ax.set_title(f"({'abcd'[2 * row + col]}) Untrained, {SETS[sp]}, core {CORES[c]}", loc="left", fontsize=8.5)
    by = {}
    for v in tr.values():
        by.setdefault(v["rho"], []).append(v)
    rhos = sorted(by)
    for col, c in enumerate(CORES):
        ax = axes[2, col]
        for k, t in enumerate(tones):
            if "qwen3-4b" in got:
                ax.plot((k - 0.5) * 0.12, got["qwen3-4b"]["test"][c]["vs_neutral"][t]["mean"] / 2, color=COLORS[t], marker="o", ms=5, zorder=4)
            ms = []
            for j, r in enumerate(rhos, start=1):
                ys = [x["test"][c][t] / 2 for x in by[r]]
                ax.scatter([j + (k - 0.5) * 0.12] * len(ys), ys, s=9, color=COLORS[t], alpha=0.5, linewidth=0, zorder=3)
                ms.append(np.mean(ys))
            ax.plot(range(1, len(rhos) + 1), ms, color=COLORS[t], marker="o", ms=4, linewidth=1.3, zorder=4)
        ax.axvline(0.5, color=MUTED, linewidth=0.6, linestyle=(0, (3, 2)))
        ax.set_xticks(range(len(rhos) + 1), ["untrained"] + [f"{r:g}" for r in rhos], fontsize=8)
        ax.set_xlabel("ρ", fontsize=8)
        ax.set_title(f"({'ef'[col]}) Trained Qwen3-4B, HaluEval test, core {CORES[c]}", loc="left", fontsize=8.5)
    for ax in axes.flat:
        ax.axhline(0, color=COLORS["none"], linewidth=1.0, zorder=2, label="neutral (reference, = 0)" if ax is axes[0, 0] else None)
        ax.grid(axis="y", color=GRID, linewidth=0.5, zorder=0)
        ax.tick_params(labelsize=7.5)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    for row in range(3):
        axes[row, 0].set_ylabel("½[m(tone) − m(neutral)] (nats)", fontsize=8)
    fig.legend(*axes[0, 0].get_legend_handles_labels(), loc="outside lower center", ncol=3, frameon=False, fontsize=8,
               title="lead-in tone (below 0: smaller margin m than after the neutral lead-in; for warm, y = $w$)", title_fontsize=8)
    path.parent.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(f"{path}.{ext}", dpi=300)
    print("wrote", path.with_suffix(".png"))


if __name__ == "__main__":
    main()
