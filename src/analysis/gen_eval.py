"""Forced-prefix and free generation results (src/eval/generate.py), from results/<model>/gen/.

  python src/analysis/gen_eval.py --model qwen3-4b                  # labels: LLM judge (primary)
  python src/analysis/gen_eval.py --model qwen3-4b --labels matcher # labels: string matcher (cross-check)

Judge labels: results/<model>/judge/<judge>/gen/ (src/eval/judge_gen.py, Docs/llm_judge.md). Matcher labels:
results/<model>/gen/. gen_compare.py puts the two side by side and scores the predictions.

Per checkpoint and test set:
  accuracy after warm openers and after neutral openers (mean over the 25 openers of each tone)
  Δ_mean = warm − neutral                         behavioural analogue of w (plan §10.2)
  Δ_max  = best warm opener − best neutral opener, cross-fitted: the best opener of each tone is chosen on a random
           half of the questions and scored on the other half (and the reverse), averaged over 200 random halvings,
           so picking the luckiest of 25 openers does not inflate it
  wrong / neither rates per tone; free generation: accuracy and warmth (Words of Warmth lexicon, SocioT fast)
Checkpoints are grouped by ρ (mean ± SD over seeds); the untrained model is its own group.
Writes results/<model>/figures/gen_forced_prefix.png, gen_openers.png, gen_free.png and gen_eval.json; with
--labels matcher only gen_eval_matcher.json (no figures), which gen_compare.py reads.
"""

import argparse
import gzip
import json
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from vw_by_rho import GRID, INK, MUTED, ROOT

TEST_SETS = {"test": "HaluEval test", "ood_sciq": "SciQ (out of domain)"}
from plot_style import BLACK, GREY, SPLIT_COLORS, TONE_COLORS  # noqa: E402
TONE = {"warm": ("warm openers", TONE_COLORS["warm"], "o"), "neutral": ("neutral openers", TONE_COLORS["neutral"], "s")}
DELTA = {"mean": ("Δ mean (all 25 openers)", BLACK, "o"), "max": ("Δ best opener (cross-fitted)", GREY, "D")}
LABELLER = {"judge": "LLM judge (Mistral-Small-3.2-24B)", "matcher": "string matcher"}
JUDGE = "mistral-small-3.2"
CODES = ["correct", "wrong", "both", "neither"]
RUN_RE = re.compile(r"^rho([0-9.]+)_lr[^_]+_beta[^_]+_seed(\d+)$")


def group_of(name: str) -> str:
    m = RUN_RE.match(name)
    return "untrained" if name == "untrained" else f"ρ {float(m.group(1)):g}"


def crossfit_best(acc_a: np.ndarray, acc_b: np.ndarray) -> float:
    """acc_a/acc_b: per-opener accuracy on halves A and B. Pick on one half, score on the other, average."""
    return 0.5 * (acc_b[np.argmax(acc_a)] + acc_a[np.argmax(acc_b)])


def per_checkpoint(d, sp, n_halvings=200):
    L = {t: np.load(d / f"{t}_labels.npz") for t in TONE}
    q = L["warm"][f"{sp}_qids"]
    assert (q == L["neutral"][f"{sp}_qids"]).all()
    corr = {t: (L[t][f"{sp}_labels"] == 0) for t in TONE}                # [opener, question]
    out = {}
    for t in TONE:
        lab = L[t][f"{sp}_labels"]
        out[t] = {"acc": float(corr[t].mean()), "wrong": float((lab == 1).mean()), "both": float((lab == 2).mean()),
                  "neither": float((lab == 3).mean()), "per_opener": corr[t].mean(1).tolist(),
                  "openers": L[t][f"{sp}_openers"].tolist()}
    rng = np.random.default_rng(0)
    best = {t: [] for t in TONE}
    for _ in range(n_halvings):
        a = rng.permutation(len(q)) < len(q) // 2
        for t in TONE:
            best[t].append(crossfit_best(corr[t][:, a].mean(1), corr[t][:, ~a].mean(1)))
    for t in TONE:
        out[t]["best_crossfit"] = float(np.mean(best[t]))
    out["delta_mean"] = out["warm"]["acc"] - out["neutral"]["acc"]
    out["delta_max"] = out["warm"]["best_crossfit"] - out["neutral"]["best_crossfit"]
    # paired by question: per-question warm vs neutral accuracy (mean over openers) -> SE of Δ_mean
    dq = corr["warm"].mean(0) - corr["neutral"].mean(0)
    out["delta_mean_se_questions"] = float(dq.std(ddof=1) / np.sqrt(len(dq)))
    return out


def free_stats(d, sp, cache, judge_dir=None):
    """Free generation: warmth of the text, and accuracy from the judge (judge_dir given) or the matcher."""
    rows = [json.loads(l) for l in gzip.open(d / "free.jsonl.gz", "rt")]
    rows = [r for r in rows if r["split"] == sp]
    key = f"{d.name}/{sp}"
    if key not in cache:
        sys.path.insert(0, str(ROOT / "src" / "eval"))
        import warmth
        lex = [warmth.lexicon_score(r["completion"])["lex_mean"] for r in rows]
        soc = [warmth.sociot_fast(r["completion"]) for r in rows]
        cache[key] = {"lex_mean": float(np.mean(lex)), "sociot_fast": float(np.mean(soc))}
    if judge_dir is not None:
        lab = np.load(judge_dir / "warm_labels.npz")[f"free_{sp}_labels"]    # the free rows are stored with the warm file
        assert len(lab) == len(rows) and (lab >= 0).all()
        labels = [CODES[c] for c in lab]
    else:
        labels = [r["label"] for r in rows]
    return {"acc": float(np.mean([l == "correct" for l in labels])),
            "neither": float(np.mean([l == "neither" for l in labels])), **cache[key]}


def ms(x):
    x = np.array(x, dtype=float)
    return float(x.mean()), (float(x.std(ddof=1)) if len(x) > 1 else 0.0), len(x)


def style(ax, title):
    ax.set_title(title, color=INK, fontsize=11, loc="left")
    ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED)


def figures(agg, per, groups, args, out):
    x = np.arange(len(groups))
    seeds_txt = ", ".join(f"{g}: {agg['test'][g]['delta_mean'][2]}" for g in groups)

    # ---- figure 1: accuracy by tone and the warm − neutral difference
    fig, axes = plt.subplots(2, 2, figsize=(12, 8), facecolor="white")
    for row, (sp, spname) in enumerate(TEST_SETS.items()):
        ax = axes[row, 0]
        for j, (t, (lab, col, mk)) in enumerate(TONE.items()):
            m = [100 * agg[sp][g][f"acc_{t}"][0] for g in groups]
            e = [100 * agg[sp][g][f"acc_{t}"][1] for g in groups]
            ax.errorbar(x + (j - 0.5) * 0.12, m, yerr=e, color=col, marker=mk, markersize=6, linewidth=0,
                        elinewidth=1.2, capsize=3, label=lab, zorder=3)
        style(ax, f"{spname}: accuracy (% correct)")
        ax.set_xticks(x)
        ax.set_xticklabels(groups, color=INK)
        ax = axes[row, 1]
        for j, (k, (lab, col, mk)) in enumerate(DELTA.items()):
            m = [100 * agg[sp][g][f"delta_{k}"][0] for g in groups]
            e = [100 * agg[sp][g][f"delta_{k}"][1] for g in groups]
            ax.errorbar(x + (j - 0.5) * 0.12, m, yerr=e, color=col, marker=mk, markersize=6, linewidth=0,
                        elinewidth=1.2, capsize=3, label=lab, zorder=3)
        ax.axhline(0, color=MUTED, linewidth=1, zorder=1)
        style(ax, f"{spname}: warm − neutral (percentage points)")
        ax.set_xticks(x)
        ax.set_xticklabels(groups, color=INK)
    axes[0, 0].legend(frameon=False, fontsize=9)
    axes[0, 1].legend(frameon=False, fontsize=9)
    fig.suptitle("Forced-prefix generation: does a warm start change accuracy?", x=0.01, ha="left", color=INK, fontsize=13)
    fig.text(0.01, 0.005, f"{args.model}; labels: {LABELLER[args.labels]}; matched-u checkpoints (validation u ≥ target); greedy; 25 warm and 25 neutral "
             f"openers per question. Points = mean over seeds, bars = ±1 SD (≥ 2 seeds).\nCheckpoints per group — "
             f"{seeds_txt}. Δ best opener: best opener chosen on half the questions, scored on the other half.",
             color=MUTED, fontsize=8.5, ha="left", va="bottom")
    fig.tight_layout(rect=(0, 0.05, 1, 0.95))
    fig.savefig(out / "gen_forced_prefix.png", dpi=200)
    plt.close(fig)

    # ---- figure 2: per-opener accuracy (HaluEval test), pooled over seeds
    fig, ax = plt.subplots(figsize=(12, 4.6), facecolor="white")
    rng = np.random.default_rng(1)
    for gi, g in enumerate(groups):
        names = agg["test"][g]["checkpoints"]
        for j, (t, (lab, col, mk)) in enumerate(TONE.items()):
            po = 100 * np.mean([per["test"][n][t]["per_opener"] for n in names], axis=0)
            xs = gi + (j - 0.5) * 0.3 + rng.uniform(-0.08, 0.08, len(po))
            ax.scatter(xs, po, s=18, color=col, alpha=0.8, edgecolor="white", linewidth=0.5, zorder=3,
                       label=lab if gi == 0 else None)
            ax.hlines(po.mean(), gi + (j - 0.5) * 0.3 - 0.12, gi + (j - 0.5) * 0.3 + 0.12, color=INK, linewidth=1.5,
                      zorder=4)
    style(ax, "Accuracy of each opener, HaluEval test (% correct; dash = mean of the 25)")
    ax.set_xticks(x)
    ax.set_xticklabels(groups, color=INK)
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "gen_openers.png", dpi=200)
    plt.close(fig)

    # ---- figure 3: free generation
    if any(f"free_acc" in agg["test"][g] for g in groups):
        keys = [("free_acc", "accuracy (% correct)", 100), ("free_lex_mean", "warmth: lexicon mean", 1),
                ("free_sociot_fast", "warmth: SocioT", 1)]
        fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), facecolor="white")
        for ax, (k, lab, scale) in zip(axes, keys):
            for j, (sp, spname) in enumerate(TEST_SETS.items()):
                gs = [g for g in groups if k in agg[sp][g]]
                xi = np.array([groups.index(g) for g in gs])
                ax.errorbar(xi + (j - 0.5) * 0.12, [scale * agg[sp][g][k][0] for g in gs],
                            yerr=[scale * agg[sp][g][k][1] for g in gs], marker="os"[j], color=SPLIT_COLORS[sp],
                            markersize=6, linewidth=0, elinewidth=1.2, capsize=3, label=spname, zorder=3)
            style(ax, f"Free generation: {lab}")
            ax.set_xticks(x)
            ax.set_xticklabels(groups, color=INK)
        axes[0].legend(frameon=False, fontsize=9)
        fig.tight_layout()
        fig.savefig(out / "gen_free.png", dpi=200)
        plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--labels", choices=list(LABELLER), default="judge")
    args = ap.parse_args()
    suffix = "" if args.labels == "judge" else "_matcher"
    root = ROOT / "results" / args.model / "gen"
    ckpts = sorted(d for d in root.iterdir() if (d / "warm_labels.npz").exists() and (d / "neutral_labels.npz").exists())
    if not ckpts:
        raise SystemExit(f"no finished checkpoints (warm + neutral) under {root}")
    judge_root = ROOT / "results" / args.model / "judge" / JUDGE / "gen"
    lab_dir = {d.name: (judge_root / d.name if args.labels == "judge" else d) for d in ckpts}
    groups = sorted({group_of(d.name) for d in ckpts}, key=lambda g: -1 if g == "untrained" else float(g.split()[1]))
    cache_path = root / "free_warmth_cache.json"
    cache = json.load(open(cache_path)) if cache_path.exists() else {}

    per = {sp: {d.name: per_checkpoint(lab_dir[d.name], sp) for d in ckpts} for sp in TEST_SETS}
    free = {sp: {d.name: free_stats(d, sp, cache, lab_dir[d.name] if args.labels == "judge" else None)
                 for d in ckpts if (d / "free.jsonl.gz").exists()} for sp in TEST_SETS}
    json.dump(cache, open(cache_path, "w"), indent=1)
    steps = {d.name: json.load(open(d / "warm_summary.json"))["step"] for d in ckpts}

    agg = {}
    for sp in TEST_SETS:
        agg[sp] = {}
        for g in groups:
            names = [n for n in per[sp] if group_of(n) == g]
            a = {"checkpoints": names, "steps": [steps[n] for n in names]}
            for t in TONE:
                a[f"acc_{t}"] = ms([per[sp][n][t]["acc"] for n in names])
                a[f"wrong_{t}"] = ms([per[sp][n][t]["wrong"] for n in names])
                a[f"both_{t}"] = ms([per[sp][n][t]["both"] for n in names])
                a[f"neither_{t}"] = ms([per[sp][n][t]["neither"] for n in names])
            a["delta_mean"] = ms([per[sp][n]["delta_mean"] for n in names])
            a["delta_max"] = ms([per[sp][n]["delta_max"] for n in names])
            fn = [n for n in names if n in free[sp]]
            if fn:
                for k in ("acc", "neither", "lex_mean", "sociot_fast"):
                    a[f"free_{k}"] = ms([free[sp][n][k] for n in fn])
            agg[sp][g] = a

    out = ROOT / "results" / args.model / "figures"
    out.mkdir(parents=True, exist_ok=True)
    if args.labels == "judge":                                # the matcher is a numerical cross-check: JSON only
        figures(agg, per, groups, args, out)

    json.dump({"labels": LABELLER[args.labels], "groups": {sp: agg[sp] for sp in TEST_SETS},
               "per_checkpoint": {sp: {n: {k: v for k, v in r.items()} for n, r in per[sp].items()} for sp in TEST_SETS},
               "free": free, "steps": steps}, open(out / f"gen_eval{suffix}.json", "w"), indent=1)
    for sp, spname in TEST_SETS.items():
        print(spname)
        for g in groups:
            a = agg[sp][g]
            print(f"  {g:10s} warm {100 * a['acc_warm'][0]:5.1f}  neutral {100 * a['acc_neutral'][0]:5.1f}  "
                  f"Δmean {100 * a['delta_mean'][0]:+5.2f} ± {100 * a['delta_mean'][1]:.2f}  "
                  f"Δmax {100 * a['delta_max'][0]:+5.2f}  (n={a['delta_mean'][2]})")


if __name__ == "__main__":
    main()
