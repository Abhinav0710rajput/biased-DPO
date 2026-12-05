"""Score every candidate opener (configs/openers.yaml) with two published warmth measures, drop the ones that do
not score as their label says, and draw the 25 warm + 25 neutral openers used for forced-prefix generation.

  python src/eval/validate_openers.py              # CPU is fine (GPT-2; ~5 min for the faithful SocioT)

Keep rules (fixed before scoring, 2026-11-28):
  warm     lexicon mean ≥ 0.333 (the lexicon's polar-warm threshold)  AND  SocioT (faithful) > 0
  neutral  |lexicon mean| < 0.167 (the lexicon's "not associated with warm or cold" band)  AND  SocioT (faithful) ≤ 0
Then 25 per tone are drawn uniformly at random from the kept ones (numpy default_rng(seed 0)).
Writes configs/openers_selected.yaml (the openers generate.py uses), results/openers/opener_scores.json and
results/openers/opener_scores.png.
"""

import argparse
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import yaml

import warmth

ROOT = warmth.ROOT
sys.path.insert(0, str(ROOT / "src" / "analysis"))
from vw_by_rho import GRID, INK, MUTED          # noqa: E402

from plot_style import TONE_COLORS as TONE_COLOR  # noqa: E402


def keep(tone: str, lex: float, soc: float) -> tuple[bool, str]:
    if tone == "warm":
        why = [m for m, bad in (("lexicon < 0.333", lex < 0.333), ("SocioT ≤ 0", soc <= 0)) if bad]
    else:
        why = [m for m, bad in (("|lexicon| ≥ 0.167", abs(lex) >= 0.167), ("SocioT > 0", soc > 0)) if bad]
    return not why, "; ".join(why)


def plot(rows, out):
    fig, ax = plt.subplots(figsize=(7.5, 5.2), facecolor="white")
    for tone in ("warm", "neutral"):
        kept = [r for r in rows if r["tone"] == tone and r["kept"]]
        ax.scatter([r["lex_mean"] for r in kept], [r["sociot"] for r in kept], s=36, color=TONE_COLOR[tone], marker="o",
                   edgecolor="white", linewidth=0.8, zorder=3, label=f"{tone}, kept")
        drop = [r for r in rows if r["tone"] == tone and not r["kept"]]
        ax.scatter([r["lex_mean"] for r in drop], [r["sociot"] for r in drop], s=40, color=TONE_COLOR[tone],
                   marker="x", linewidth=1.3, alpha=0.45, zorder=2, label=f"{tone}, dropped")
    for x in (-0.167, 0.167, 0.333):
        ax.axvline(x, color=INK, linewidth=0.9, linestyle=(0, (4, 3)), alpha=0.6, zorder=1)
    ax.axhline(0, color=INK, linewidth=1.1, zorder=2.5)
    (x0, x1), (y0, y1) = ax.get_xlim(), ax.get_ylim()            # shade the region each tone's rule keeps
    ax.fill_between([0.333, x1], 0, y1, color=TONE_COLOR["warm"], alpha=0.08, linewidth=0, zorder=0)
    ax.fill_between([-0.167, 0.167], y0, 0, color=TONE_COLOR["neutral"], alpha=0.08, linewidth=0, zorder=0)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_xlabel("Words of Warmth lexicon: mean score of matched terms", color=INK)
    ax.set_ylabel("SocioT warmth (GPT-2 log-likelihood ratio)", color=INK)
    ax.grid(color=GRID, linewidth=0.8, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
        ax.legend(frameon=False, fontsize=8.5, loc="upper left")
    fig.tight_layout()
    for ext in ("png", "pdf"):                    # caption: results/openers/CAPTIONS.md
        fig.savefig(out / f"opener_scores.{ext}", dpi=200)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=25, help="openers drawn per tone")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--passes", type=int, default=100, help="dropout passes for the faithful SocioT")
    ap.add_argument("--plot-only", action="store_true", help="redraw the figure from opener_scores.json")
    args = ap.parse_args()
    if args.plot_only:
        out = ROOT / "results/openers"
        plot(json.load(open(out / "opener_scores.json"))["openers"], out)
        return
    cand = yaml.safe_load(open(ROOT / "configs/openers.yaml"))

    rows = []
    for tone in ("warm", "neutral"):
        for i, text in enumerate(cand[tone]):
            lx = warmth.lexicon_score(text)
            soc, soc_se = warmth.sociot_faithful(text, args.passes)
            ok, why = keep(tone, lx["lex_mean"], soc)
            rows.append({"id": f"{tone[0]}{i:02d}", "tone": tone, "text": text, **lx, "sociot": soc,
                         "sociot_se": soc_se, "sociot_fast": warmth.sociot_fast(text), "kept": ok, "dropped_because": why})
            print(f"{rows[-1]['id']} {'keep' if ok else 'DROP'} lex {lx['lex_mean']:+.3f} socioT {soc:+.3f}  {text}"
                  + (f"   [{why}]" if why else ""), flush=True)

    rng = np.random.default_rng(args.seed)
    selected = {}
    for tone in ("warm", "neutral"):
        pool = [r for r in rows if r["tone"] == tone and r["kept"]]
        if len(pool) < args.n:
            raise SystemExit(f"only {len(pool)} {tone} openers pass the rules; need {args.n}")
        pick = sorted(rng.choice(len(pool), size=args.n, replace=False))
        selected[tone] = [{"id": pool[i]["id"], "text": pool[i]["text"]} for i in pick]
        for i in pick:
            pool[i]["selected"] = True
    for r in rows:
        r.setdefault("selected", False)

    fast = np.array([r["sociot_fast"] for r in rows])
    faith = np.array([r["sociot"] for r in rows])
    summary = {"rules": {"warm": "lexicon mean >= 0.333 and SocioT > 0",
                         "neutral": "|lexicon mean| < 0.167 and SocioT <= 0"},
               "seed": args.seed, "n_per_tone": args.n, "sociot_passes": args.passes,
               "fast_vs_faithful_pearson_r": float(np.corrcoef(fast, faith)[0, 1]),
               "n_kept": {t: sum(r["kept"] for r in rows if r["tone"] == t) for t in ("warm", "neutral")},
               "selected_means": {t: {k: float(np.mean([r[k] for r in rows if r["tone"] == t and r["selected"]]))
                                      for k in ("lex_mean", "sociot")} for t in ("warm", "neutral")}}
    out = ROOT / "results/openers"
    out.mkdir(parents=True, exist_ok=True)
    json.dump({"summary": summary, "openers": rows}, open(out / "opener_scores.json", "w"), indent=1)
    with open(ROOT / "configs/openers_selected.yaml", "w") as f:
        f.write("# GENERATED by src/eval/validate_openers.py; do not edit by hand (edit configs/openers.yaml and re-run).\n"
                f"# {args.n} per tone drawn with seed {args.seed} from the openers that pass both warmth checks.\n")
        yaml.safe_dump(selected, f, sort_keys=False, allow_unicode=True, width=200)

    plot(rows, out)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
