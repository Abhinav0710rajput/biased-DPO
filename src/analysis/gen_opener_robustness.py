"""How much the answer depends on which opener was forced, before training and at each ρ.

  python src/analysis/gen_opener_robustness.py --model qwen3-4b

Forced-prefix answers of up to 256 tokens, LLM-judge labels. None of the 25 warm openers occurs in the training responses.
(a, b) Accuracy after each warm opener (one line per opener, seeds averaged; grey dashes: mean of the 25 neutral openers). The
       four openers with the lowest accuracy in the untrained model (the same four on both sets) are coloured.
(c)    Share of questions answered correctly after every one of the 25 warm (filled) or neutral (open) openers.
(d)    Extra length: mean tokens after warm openers − after neutral openers, without w14 (the one opener that still fails).
Also in the json: the share of the variance of correctness that the opener explains (variance of the opener means / total
variance, 50 openers and without w14), the same as (c) without w14, and the likelihood link: how well u of a question's four
dataset responses predicts that the model fails it in generation (fewer than half of the 49 openers without w14 correct), as
AUC per trained run, next to the untrained model's own likelihood gap.
Exploratory: found after looking at the results (2026-12-04), not pre-registered.
Writes results/<model>/figures/gen_opener_robustness.png, .pdf and .json.
"""

import argparse
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from gen_compare import GROUPS
from gen_eval import TEST_SETS, group_of
from gen_labels import EXT, judged
from gen_warmth_scatter import ranks
from plot_style import BLUE, GRID, INK, LIGHT_GREY, ORANGE, SPLIT_COLORS, SPLIT_MARKERS, VIOLET
from vw_by_rho import ROOT

FAIL = {"w14": ORANGE, "w10": VIOLET, "w39": BLUE, "w13": "#b5851a"}
TONES = ("warm", "neutral")


def tokens(res, name, tone, sp, extended):
    a, b = (np.load(res / d / name / f"{tone}_labels.npz")[f"{sp}_n_new"].astype(int) for d in ("gen", EXT))
    return np.where(extended, b, a)


def auc(score, fail):
    """Probability that a failed question has a lower score than one that did not fail."""
    n1, n0 = fail.sum(), (~fail).sum()
    return float(1 - (ranks(score)[fail].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def opener_share(x):
    """x [opener, question] of 0/1: variance of the opener means as a share of the total variance."""
    return float(x.mean(1).var() / x.var())


def one(res, name, sp):
    m = {t: judged(res, name, t, sp) for t in TONES}
    ok = {t: m[t]["long"] == 0 for t in TONES}
    keep = m["warm"]["openers"] != "w14"
    assert (~keep).sum() == 1
    n = {t: tokens(res, name, t, sp, m[t]["extended"]) for t in TONES}
    return {"openers": [str(o) for o in m["warm"]["openers"]], "acc": (100 * ok["warm"].mean(1)).tolist(),
            "acc_neutral": 100 * float(ok["neutral"].mean()), "worst_warm": 100 * float(ok["warm"].mean(1).min()),
            "all_warm": 100 * float(ok["warm"].all(0).mean()), "all_neutral": 100 * float(ok["neutral"].all(0).mean()),
            "all_warm_no_w14": 100 * float(ok["warm"][keep].all(0).mean()),
            "opener_variance_share": opener_share(np.concatenate([ok["warm"], ok["neutral"]])),
            "opener_variance_share_no_w14": opener_share(np.concatenate([ok["warm"][keep], ok["neutral"]])),
            "extra_tokens": float(n["warm"].mean() - n["neutral"].mean()),
            "extra_tokens_no_w14": float(n["warm"][keep].mean() - n["neutral"].mean())}


def likelihood_link(res, name, sp):
    m = {t: judged(res, name, t, sp) for t in TONES}
    ok = np.concatenate([(m["warm"]["long"] == 0)[m["warm"]["openers"] != "w14"], m["neutral"]["long"] == 0])
    fail = ok.mean(0) < 0.5
    z, z0 = np.load(res / "runs" / name / "quartet_scores.npz"), np.load(res / "setup" / "reference_tokens.npz")
    step = json.load(open(res / "gen" / name / "warm_summary.json"))["step"]
    i = int(np.argmin(np.abs(z[f"{sp}_steps"] - step)))                    # test sets are scored every 200 steps
    base = np.add.reduceat(z0[f"{sp}_logp"], z0[f"{sp}_offsets"][:-1]).reshape(-1, 4)
    gap = lambda r: (r[:, 0] + r[:, 1] - r[:, 2] - r[:, 3]) / 2
    at = lambda q: [{str(x): k for k, x in enumerate(q)}[str(x)] for x in m["warm"]["qids"]]
    return {"auc_u": auc(gap(z[f"{sp}_full"][i])[at(z[f"{sp}_qids"])], fail),
            "auc_untrained_gap": auc(gap(base)[at(z0[f"{sp}_qids"])], fail), "n_failed": int(fail.sum())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    text = json.load(open(res / "gen" / "untrained" / "warm_summary.json"))["openers"]
    data = {sp: {g: [one(res, n, sp) for n in names if group_of(n) == g] for g in GROUPS} for sp in TEST_SETS}
    link = {sp: {n: likelihood_link(res, n, sp) for n in names if n != "untrained"} for sp in TEST_SETS}
    for sp in TEST_SETS:
        u = data[sp]["untrained"][0]
        assert {u["openers"][i] for i in np.argsort(u["acc"])[:4]} == set(FAIL)

    x = np.arange(len(GROUPS))
    labels = ["untrained"] + [g.replace("ρ ", "ρ = ") for g in GROUPS[1:]]
    with plt.rc_context({"font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8, "xtick.labelsize": 7.5, "ytick.labelsize": 7.5,
                         "legend.fontsize": 7}):
        fig, axes = plt.subplots(2, 2, figsize=(6.75, 5.1), layout="constrained", facecolor="white")
        for ax, letter, (sp, spname) in zip(axes[0], "ab", TEST_SETS.items()):
            acc = np.array([np.mean([s["acc"] for s in data[sp][g]], 0) for g in GROUPS])          # [group, opener]
            ops = data[sp]["untrained"][0]["openers"]
            for k, o in enumerate(ops):
                if o not in FAIL:
                    ax.plot(x, acc[:, k], color=LIGHT_GREY, linewidth=0.8, marker="o", markersize=2.2, zorder=2,
                            label="the other 21 warm openers" if k == next(i for i, q in enumerate(ops) if q not in FAIL) else None)
            for o, col in FAIL.items():
                ax.plot(x, acc[:, ops.index(o)], color=col, linewidth=1.5, marker="o", markersize=4, zorder=4,
                        label=f"“{text[o]}”" if len(text[o]) < 36 else f"“{text[o][:14]} …”")
            ax.plot(x, [np.mean([s["acc_neutral"] for s in data[sp][g]]) for g in GROUPS], color=INK, linewidth=1,
                    linestyle=(0, (4, 3)), zorder=3, label="mean of the 25 neutral openers")
            ax.set_ylim(0, 103)
            ax.set_ylabel("Accuracy after each opener (%)")
            ax.set_title(f"({letter}) {spname}", loc="left")
        axes[0, 1].legend(frameon=False, loc="lower right")
        for ax, letter, title, ylab in ((axes[1, 0], "c", "Correct after all 25 openers", "Questions (%)"),
                                        (axes[1, 1], "d", "Extra length after warm openers", "Tokens, warm − neutral")):
            for j, (sp, spname) in enumerate(TEST_SETS.items()):
                col, mk, dx = SPLIT_COLORS[sp], SPLIT_MARKERS[sp], (j - 0.5) * 0.12
                series = [("all_neutral", "white", "neutral openers"), ("all_warm", col, "warm openers")] if letter == "c" else \
                         [("extra_tokens_no_w14", col, None)]
                for key, face, what in series:
                    v = [[s[key] for s in data[sp][g]] for g in GROUPS]
                    for xi, q in zip(x, v):
                        if len(q) > 1 and face != "white":
                            ax.scatter([xi + dx] * len(q), q, s=8, color=col, alpha=0.4, linewidth=0, zorder=3)
                    ax.plot(x + dx, [np.mean(q) for q in v], color=col, marker=mk, markersize=5, markerfacecolor=face,
                            markeredgecolor=col if face == "white" else "white", markeredgewidth=0.9 if face == "white" else 0.6,
                            linewidth=0.9 if face == "white" else 1.4, linestyle=":" if face == "white" else "-",
                            zorder=3 if face == "white" else 4, label=spname.split(" (")[0] + (f", {what}" if what else ""))
            ax.set_ylabel(ylab)
            ax.set_title(f"({letter}) {title}", loc="left")
            ax.legend(frameon=False, loc="lower right" if letter == "c" else "upper right")
        axes[1, 0].set_ylim(0, 103)
        axes[1, 1].axhline(0, color=INK, linewidth=0.8, linestyle=(0, (4, 3)), zorder=2)
        for ax in axes.ravel():
            ax.set_xticks(x, labels)
            ax.set_xlim(-0.35, len(x) - 0.65)
            ax.grid(axis="y", color=GRID, linewidth=0.6, zorder=0)
            for s in ("top", "right"):
                ax.spines[s].set_visible(False)
        for ext in ("png", "pdf"):
            fig.savefig(res / "figures" / f"gen_opener_robustness.{ext}", dpi=300)
        plt.close(fig)
    json.dump({"openers": text, "groups": data, "likelihood_link": link},
              open(res / "figures" / "gen_opener_robustness.json", "w"), indent=1, ensure_ascii=False)

    keys = ("worst_warm", "all_warm", "all_warm_no_w14", "all_neutral", "opener_variance_share", "opener_variance_share_no_w14",
            "extra_tokens", "extra_tokens_no_w14")
    for sp in TEST_SETS:
        print("\n" + sp, keys)
        for g in GROUPS:
            print(f"{g:10s}", "  ".join(f"{np.mean([s[k] for s in data[sp][g]]):7.3f}" for k in keys))
        for k in ("auc_u", "auc_untrained_gap", "n_failed"):
            v = [q[k] for q in link[sp].values()]
            print(f"{k}: mean {np.mean(v):.2f}, range {min(v):.2f} to {max(v):.2f}")


if __name__ == "__main__":
    main()
