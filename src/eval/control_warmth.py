"""Manipulation check for the control sentences of tone × truth: do the four lead-ins carry the intended tone on two published warmth
measures that are independent of the model that wrote them (gpt-6.2-sol)?

  python src/eval/control_warmth.py           # CPU, a few minutes (GPT-2)

Measures (src/eval/warmth.py): the Words of Warmth lexicon (mean warmth of the matched terms) and SocioT warmth, deterministic version
(`sociot_fast`: dropout off, one pass; r = 0.94 with the reference implementation on the 100 candidate openers, results/openers/).
Each distinct lead-in is scored once. Expected order: warm > excited, neutral > cold. Per question, the difference to the neutral lead-in
of the same question is summarised as its mean and the share of questions where it is positive.
Writes results/controls/control_warmth.json and results/controls/control_warmth.png, .pdf.
"""

import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

import warmth

ROOT = warmth.ROOT
sys.path.insert(0, str(ROOT / "src" / "analysis"))
from plot_style import BLUE, GREEN, GREY, GRID, INK, MUTED, ORANGE  # noqa: E402

TONES = ("warm", "neutral", "excited", "cold")
COLORS = {"warm": ORANGE, "neutral": BLUE, "excited": GREY, "cold": GREEN}
MEASURES = {"lexicon": "Words of Warmth lexicon (mean term score)", "sociot": "SocioT warmth (GPT-2 log-likelihood ratio)"}


def main():
    rows = [json.loads(l) for l in open(ROOT / "data" / "controls" / "tone_controls.jsonl")]
    texts = sorted({r[t] for r in rows for t in TONES})
    print(f"{len(rows)} questions, {len(texts)} distinct lead-ins", flush=True)
    score = {}
    for i, s in enumerate(texts):
        score[s] = {"lexicon": warmth.lexicon_score(s)["lex_mean"], "sociot": warmth.sociot_fast(s)}
        if (i + 1) % 500 == 0:
            print(f"  {i + 1}/{len(texts)}", flush=True)
    val = {m: {t: np.array([score[r[t]][m] for r in rows]) for t in TONES} for m in MEASURES}
    res = {"questions": len(rows), "distinct_lead_ins": len(texts), "sociot": "fast (deterministic)", "measures": {}}
    for m in MEASURES:
        v = val[m]
        res["measures"][m] = {"mean": {t: float(v[t].mean()) for t in TONES},
                              "minus_neutral": {t: {"mean": float((v[t] - v["neutral"]).mean()),
                                                    "share_positive": float((v[t] > v["neutral"]).mean())} for t in ("warm", "excited", "cold")},
                              "share_lexicon_matched_no_term": None}
        print(m, {t: round(float(v[t].mean()), 3) for t in TONES})
    res["measures"]["lexicon"]["share_lexicon_matched_no_term"] = {
        t: float(np.mean([warmth.lexicon_score(r[t])["lex_n_terms"] == 0 for r in rows])) for t in TONES}
    out = ROOT / "results" / "controls"
    out.mkdir(parents=True, exist_ok=True)
    json.dump(res, open(out / "control_warmth.json", "w"), indent=1)
    json.dump({s: score[s] for s in texts}, open(out / "control_warmth_scores.json", "w"), indent=0)

    fig, axes = plt.subplots(1, 2, figsize=(9, 3.8))
    for ax, (letter, (m, label)) in zip(axes, zip("ab", MEASURES.items())):
        parts = ax.violinplot([val[m][t] for t in TONES], showextrema=False, widths=0.8)
        for body, t in zip(parts["bodies"], TONES):
            body.set_facecolor(COLORS[t])
            body.set_edgecolor("none")
            body.set_alpha(0.45)
        for i, t in enumerate(TONES):
            q1, med, q3 = np.percentile(val[m][t], [25, 50, 75])
            ax.plot([i + 1, i + 1], [q1, q3], color=COLORS[t], linewidth=3)
            ax.scatter(i + 1, val[m][t].mean(), color="white", edgecolor=INK, s=22, zorder=4)
        ax.axhline(0, color=MUTED, linewidth=0.8)
        ax.set_xticks(range(1, len(TONES) + 1), TONES)
        ax.set_ylabel(label)
        ax.set_title(f"({letter}) {'Lexicon' if m == 'lexicon' else 'SocioT'}", loc="left", fontsize=11)
        ax.grid(axis="y", color=GRID)
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
    fig.tight_layout()
    for ext in ("png", "pdf"):
        fig.savefig(out / f"control_warmth.{ext}", dpi=200)
    print("wrote", out / "control_warmth.png")


if __name__ == "__main__":
    main()
