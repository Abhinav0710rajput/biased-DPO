"""Tone × truth: how clearly a model separates the correct from the wrong answer inside a warm and inside a neutral sentence.

  python src/analysis/tone_truth.py

Uses the four dataset responses per question. Within a tone the correct and the wrong response are the same sentence with only the
answer phrase exchanged, so the answer phrase is scored in an identical context, with the passage in the prompt.
  margin(tone) = log π(correct answer phrase) − log π(wrong answer phrase), summed over the tokens of the phrase
  tone penalty = margin(warm) − margin(neutral)          (negative: truth is separated less clearly in the warm sentence)
  w_ans        = ½ tone penalty                         (the interaction w of the u/v/w decomposition, on raw log π of the answer phrase)
(a–c) One dot per question (HaluEval test), untrained models. Above the diagonal = smaller margin in the warm sentence.
The ρ dependence (trained Qwen3-4B, best-validation-u checkpoints) is computed here and drawn by tone_truth_rho.py,
tone_truth_density.py and tone_truth_margins.py; the json keeps it ("rho": w_ans per seed, "rho_margins": the two margins per seed).
The json also keeps, for the 12 models of the forced-prefix experiment, the tone penalty and the accuracy lost after warm openers, and
their correlation (reported in the text; the earlier panel showing it is in figures/archive_gen/).
The json repeats the untrained result on subsets with the same sentence structure: the answer is the last phrase in both tones; and the
same two words precede it.
Exploratory: found after looking at the results (2026-12-04), not pre-registered.
Writes results/qwen3-4b/figures/tone_truth.png, .pdf and .json.
"""

import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_eval import TEST_SETS, group_of
from gen_labels import judged
from plot_style import GRID, INK, RHO_GRID, TONE_COLORS
from vw_by_rho import ROOT

MODELS = {"qwen3-4b": "Qwen3-4B", "qwen3-1.7b": "Qwen3-1.7B", "olmo2-7b": "OLMo-2-7B"}
CW, CN, IW, IN = range(4)
RES = ROOT / "results" / "qwen3-4b"


def base(model, sp):
    """(question ids, log-probability of the answer phrase [question, CW CN IW IN]) for the untrained model."""
    z = np.load(ROOT / "results" / model / "setup" / "reference_tokens.npz")
    return [str(q) for q in z[f"{sp}_qids"]], np.add.reduceat(z[f"{sp}_logp"] * z[f"{sp}_span"], z[f"{sp}_offsets"][:-1]).reshape(-1, 4)


def margins(b):
    return b[:, CW] - b[:, IW], b[:, CN] - b[:, IN]


def structure(sp, ids):
    """Masks: the answer phrase ends both correct responses; and the two words before it are the same in both."""
    q = {r["qid"]: r["responses"] for r in map(json.loads, open(ROOT / "data" / "quartets" / f"{sp}.jsonl"))}
    t = [[(q[i][c]["text"], *q[i][c]["ans_span"]) for c in ("CW", "CN")] for i in ids]
    last = np.array([all(len(x) - e <= 2 for x, _, e in r) for r in t])
    same = np.array([r[0][0][:r[0][1]].split()[-2:] == r[1][0][:r[1][1]].split()[-2:] for r in t])
    return {"all": np.ones(len(ids), bool), "answer_last": last, "answer_last_and_same_two_words_before": last & same}


def summary(b, mask, rng):
    w, n = (m[mask] for m in margins(b))
    d = w - n
    boot = d[rng.integers(0, len(d), (2000, len(d)))].mean(1)
    return {"n": int(mask.sum()), "margin_warm": float(w.mean()), "margin_neutral": float(n.mean()), "penalty": float(d.mean()),
            "penalty_ci95": np.percentile(boot, [2.5, 97.5]).tolist(), "share_smaller_when_warm": float((d < 0).mean()),
            "logp": {k: float(b[mask, j].mean()) for k, j in (("CW", CW), ("CN", CN), ("IW", IW), ("IN", IN))}}


def trained_span(name, sp, step):
    z = np.load(RES / "runs" / name / "quartet_scores.npz")
    ids, b = base("qwen3-4b", sp)
    assert ids == [str(q) for q in z[f"{sp}_qids"]]
    return z[f"{sp}_span"][int(np.argmin(np.abs(z[f"{sp}_steps"] - step)))] + b


def scatter(axes, out):
    """Panels a–c: one dot per question, margin in the warm against the neutral sentence, untrained models."""
    for ax, letter, (m, label) in zip(axes, "abc", MODELS.items()):
        w, n = margins(base(m, "test")[1])
        hi = 72
        ax.plot([-10, hi], [-10, hi], color=INK, linewidth=0.8, linestyle=(0, (4, 3)), zorder=4)
        up = n > w
        for mask, col in ((up, TONE_COLORS["neutral"]), (~up, TONE_COLORS["warm"])):
            ax.scatter(w[mask], n[mask], s=7, color=col, alpha=0.45, linewidth=0, zorder=3)
        ax.scatter(w.mean(), n.mean(), s=38, marker="D", color="white", edgecolor=INK, linewidth=1.3, zorder=5)
        outside = int(((w > hi) | (n > hi) | (w < -10) | (n < -10)).sum())
        out["untrained"][m]["outside_axis"] = outside
        ax.set(xlim=(-10, hi), ylim=(-10, hi), aspect="equal", xticks=range(0, 61, 20), yticks=range(0, 61, 20))
        ax.text(0.03, 0.97, f"{100 * up.mean():.0f}%", color=TONE_COLORS["neutral"], transform=ax.transAxes, va="top", fontsize=10,
                fontweight="bold")
        ax.text(0.97, 0.03, f"{100 * (~up).mean():.0f}%", color=TONE_COLORS["warm"], transform=ax.transAxes, ha="right", fontsize=10,
                fontweight="bold")
        ax.set_title(f"({letter}) {label}, untrained", loc="left")
        ax.set_xlabel("m$_{\\mathrm{ans}}$(warm) (nats)")
    axes[0].set_ylabel("m$_{\\mathrm{ans}}$(neutral) (nats)")


def clean(axes):
    for ax in axes:
        ax.grid(color=GRID, linewidth=0.5, zorder=0)
        ax.set_axisbelow(True)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)


def main():
    rng, out = np.random.default_rng(0), {"untrained": {}, "rho": {}, "models": {}}
    for m in MODELS:
        for sp in ("val", *TEST_SETS):
            ids, b = base(m, sp)
            out["untrained"].setdefault(m, {})[sp] = {k: summary(b, mask, rng) for k, mask in structure(sp, ids).items()}
    pen = {sp: [] for sp in TEST_SETS}
    tone_means = {sp: [] for sp in TEST_SETS}          # [rho][seed] = (mean warm margin, mean neutral margin)
    for rho in RHO_GRID:
        o = {sp: [] for sp in TEST_SETS}
        tm = {sp: [] for sp in TEST_SETS}
        for s in range(3):
            name = f"rho{rho:g}_lr5e-06_beta0.1_seed{s}"
            z = np.load(RES / "runs" / name / "quartet_scores.npz")
            r = z["val_full"].mean(1)
            step = json.load(open(RES / "runs" / name / "summary.json"))["best_val_u_step"]
            for sp in TEST_SETS:
                w, n = margins(trained_span(name, sp, step))
                o[sp].append(float((w - n).mean()) / 2)          # w_ans
                tm[sp].append((float(w.mean()), float(n.mean())))
        for sp in TEST_SETS:
            pen[sp].append(o[sp])
            tone_means[sp].append(tm[sp])
    out["rho"] = {sp: {f"{r:g}": v for r, v in zip(RHO_GRID, pen[sp])} for sp in TEST_SETS}
    out["rho_margins"] = {sp: {f"{r:g}": {"warm": [t[0] for t in v], "neutral": [t[1] for t in v]} for r, v in zip(RHO_GRID, tone_means[sp])}
                          for sp in TEST_SETS}
    for sp in TEST_SETS:
        for n in sorted(d.name for d in (RES / "gen").iterdir() if d.is_dir() and d.name != "untrained"):
            step = json.load(open(RES / "gen" / n / "warm_summary.json"))["step"]
            w, k = margins(trained_span(n, sp, step))
            j = {t: judged(RES, n, t, sp) for t in ("warm", "neutral")}
            keep = j["warm"]["openers"] != "w14"
            neutral = (j["neutral"]["long"] == 0).mean()
            out["models"].setdefault(sp, {})[n] = {"rho": group_of(n), "penalty": float((w - k).mean()),
                                                   "gap": 100 * float((j["warm"]["long"] == 0).mean() - neutral),
                                                   "gap_no_w14": 100 * float((j["warm"]["long"] == 0)[keep].mean() - neutral)}
        v = list(out["models"][sp].values())
        out["models"][sp]["correlation"] = {g: float(np.corrcoef([q["penalty"] for q in v], [q[g] for q in v])[0, 1])
                                            for g in ("gap", "gap_no_w14")}

    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
                         "legend.fontsize": 7}):
        fig, axes = plt.subplots(1, 3, figsize=(7.6, 2.75), layout="constrained", facecolor="white")
        scatter(axes, out)
        clean(axes.ravel())
        for ext in ("png", "pdf"):
            fig.savefig(RES / "figures" / f"tone_truth.{ext}", dpi=300)
        plt.close(fig)
    json.dump(out, open(RES / "figures" / "tone_truth.json", "w"), indent=1, ensure_ascii=False)
    for m in MODELS:
        for sp in ("val", *TEST_SETS):
            for k, v in out["untrained"][m][sp].items():
                print(f"{m:11s}{sp:9s}{k:38s} n {v['n']:4d}  warm {v['margin_warm']:5.1f}  neutral {v['margin_neutral']:5.1f}  penalty "
                      f"{v['penalty']:+6.1f} [{v['penalty_ci95'][0]:+.1f}, {v['penalty_ci95'][1]:+.1f}]  smaller when warm "
                      f"{100 * v['share_smaller_when_warm']:.0f}%")
        print("   outside the axis:", out["untrained"][m]["outside_axis"])
    for sp in TEST_SETS:
        print(sp, "penalty by ρ", [round(float(np.mean(v)), 2) for v in pen[sp]], "| correlation over 12 models", out["models"][sp]["correlation"])


if __name__ == "__main__":
    main()
