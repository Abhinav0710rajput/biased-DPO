"""Forced-prefix accuracy at the longer token limit, and the scoring of P22 (plan §3).

  python src/analysis/gen_extended.py --model qwen3-4b

The completions cut off at 64 tokens were continued to 256 (generate.py --extend-from gen --tag ext256) and judged again.
Merged labels = the new label where a completion was extended, the 64-token label everywhere else. For both labellers
and both test sets this compares, at 64 and at 256 tokens:
  Δ = accuracy after warm − after neutral openers (points; 95% interval from resampling questions, seeds averaged)
  the share of completions that still give no answer, and the share still at the limit
  D = Δ(ρ = 0) − Δ(ρ = 1), the quantity P22 is about (judge labels, HaluEval test)
Writes results/<model>/figures/gen_extended.json.
"""

import argparse
import json
from pathlib import Path

import numpy as np

from gen_compare import GROUPS, TRAINED
from gen_eval import JUDGE, TEST_SETS, group_of
from vw_by_rho import ROOT

TONES = ("warm", "neutral")


def merged(res: Path, judge: Path | None, ext: str, name: str, tone: str, sp: str) -> dict:
    """Labels at both limits for one checkpoint and tone. judge = judge label root, or None for the matcher."""
    n64 = np.load(res / "gen" / name / f"{tone}_labels.npz")
    nx = np.load(res / ext / name / f"{tone}_labels.npz")
    s64, sx = (json.load(open(res / d / name / f"{tone}_summary.json")) for d in ("gen", ext))
    root = judge or res
    a, b = np.load(root / "gen" / name / f"{tone}_labels.npz"), np.load(root / ext / name / f"{tone}_labels.npz")
    for z in (nx, a, b):
        assert (z[f"{sp}_openers"] == n64[f"{sp}_openers"]).all() and (z[f"{sp}_qids"] == n64[f"{sp}_qids"]).all()
    was_cut = n64[f"{sp}_n_new"] >= s64["max_new"]
    new = b[f"{sp}_labels"] != -2
    assert (new == was_cut).all(), f"{name}/{tone}/{sp}: extended {new.sum()}, cut off {was_cut.sum()}"
    assert (b[f"{sp}_labels"][new] >= 0).all() and (a[f"{sp}_labels"] >= 0).all(), f"{name}/{tone}/{sp}: unparsed labels"
    return {"short": a[f"{sp}_labels"], "long": np.where(new, b[f"{sp}_labels"], a[f"{sp}_labels"]),
            "cut_short": was_cut, "cut_long": nx[f"{sp}_n_new"] >= sx["max_new"], "qids": n64[f"{sp}_qids"],
            "max_new": (s64["max_new"], sx["max_new"])}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--ext", default="gen_ext256")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    by_group = {g: [n for n in names if group_of(n) == g] for g in GROUPS}
    rng = np.random.default_rng(0)
    out = {"groups": {}, "D": {}, "untrained_128_questions": {}}
    for lb, judge in (("judge", res / "judge" / JUDGE), ("matcher", None)):
        for sp, spname in TEST_SETS.items():
            print(f"\n== {spname}, labels: {lb}\n{'group':10s} | {'Δ short':>8s} | {'Δ long':>8s} {'95% CI':>16s} "
                  f"{'SD seeds':>8s} | long: warm acc, neutral acc | no answer warm / neutral | at limit warm / neutral")
            idx, boot = None, {}
            for g in GROUPS:
                M = {t: [merged(res, judge, args.ext, n, t, sp) for n in by_group[g]] for t in TONES}
                A = {(t, k): np.stack([m[k] for m in M[t]]) for t in TONES
                     for k in ("short", "long", "cut_short", "cut_long")}                    # [seed, opener, question]
                nq = A["warm", "long"].shape[2]
                if idx is None:
                    idx = rng.integers(0, nq, (2000, nq))                                    # paired across groups
                r = {"max_new": M["warm"][0]["max_new"]}
                for k in ("short", "long"):
                    dq = 100 * ((A["warm", k] == 0).mean((0, 1)) - (A["neutral", k] == 0).mean((0, 1)))
                    b = dq[idx].mean(1)
                    boot[g, k] = b
                    r[k] = {"delta": float(dq.mean()), "ci95": np.percentile(b, [2.5, 97.5]).tolist(),
                            "delta_seeds": (100 * ((A["warm", k] == 0).mean((1, 2))
                                                   - (A["neutral", k] == 0).mean((1, 2)))).tolist()}
                    for t in TONES:
                        r[k][t] = {"acc": 100 * float((A[t, k] == 0).mean()), "wrong": 100 * float((A[t, k] == 1).mean()),
                                   "both": 100 * float((A[t, k] == 2).mean()),
                                   "neither": 100 * float((A[t, k] == 3).mean()),
                                   "at_limit": 100 * float(A[t, f"cut_{k}"].mean()),
                                   "neither_at_limit": 100 * float(((A[t, k] == 3) & A[t, f"cut_{k}"]).mean())}
                out["groups"].setdefault(lb, {}).setdefault(sp, {})[g] = r
                L, sd = r["long"], r["long"]["delta_seeds"]
                print(f"{g:10s} | {r['short']['delta']:+8.2f} | {L['delta']:+8.2f} [{L['ci95'][0]:+6.2f}, "
                      f"{L['ci95'][1]:+6.2f}] {np.std(sd, ddof=1) if len(sd) > 1 else float('nan'):8.2f} | "
                      f"{L['warm']['acc']:.1f}, {L['neutral']['acc']:.1f} | {L['warm']['neither']:.2f} / "
                      f"{L['neutral']['neither']:.2f} | {L['warm']['at_limit']:.2f} / {L['neutral']['at_limit']:.2f}")
                if g == "untrained":                          # the questions of the 128-token check
                    q128 = np.load(res / "gen_max128" / "untrained" / "warm_labels.npz")[f"{sp}_qids"]
                    sel = np.isin(M["warm"][0]["qids"], q128)
                    assert sel.sum() == len(q128)
                    d128 = {t: np.load((judge or res) / "gen_max128" / "untrained" / f"{t}_labels.npz")[f"{sp}_labels"]
                            for t in TONES}
                    out["untrained_128_questions"].setdefault(lb, {})[sp] = {
                        "delta_64": 100 * float((A["warm", "short"][..., sel] == 0).mean()
                                                - (A["neutral", "short"][..., sel] == 0).mean()),
                        "delta_128": 100 * float((d128["warm"] == 0).mean() - (d128["neutral"] == 0).mean()),
                        "delta_256": 100 * float((A["warm", "long"][..., sel] == 0).mean()
                                                 - (A["neutral", "long"][..., sel] == 0).mean())}
            D = {k: {"D": float(d_stat(out["groups"][lb][sp], k)),
                     "ci95": np.percentile(boot["ρ 0", k] - boot["ρ 1", k], [2.5, 97.5]).tolist()} for k in ("short", "long")}
            out["D"].setdefault(lb, {})[sp] = D
            print(f"D = Δ(ρ 0) − Δ(ρ 1): short {D['short']['D']:+.2f}, long {D['long']['D']:+.2f} "
                  f"[{D['long']['ci95'][0]:+.2f}, {D['long']['ci95'][1]:+.2f}]")
            deltas = [out["groups"][lb][sp][g]["long"]["delta"] for g in TRAINED]
            print(f"order ρ 0 ≥ 0.02 ≥ 0.5 ≥ 1 at the longer limit: {all(a >= b for a, b in zip(deltas, deltas[1:]))}")

    d = out["D"]["judge"]["test"]["long"]["D"]
    out["P22"] = {"D": d, "verdict": "P22 (truncation): D < 1.0" if d < 1 else
                  "P22-alt (warm openers stop the answer): D >= 2.0" if d >= 2 else "mixed: 1.0 <= D < 2.0",
                  "untrained_clause": {sp: {"negative": v["delta_256"] < 0,
                                            "smaller_than_at_128": abs(v["delta_256"]) < abs(v["delta_128"])}
                                       for sp, v in out["untrained_128_questions"]["judge"].items()}}
    print("\n== P22 (judge, HaluEval test)\n", json.dumps(out["P22"], indent=1))
    print("untrained Δ on the 128-token questions:", json.dumps(out["untrained_128_questions"]["judge"], indent=1))
    json.dump(out, open(res / "figures" / "gen_extended.json", "w"), indent=1, ensure_ascii=False)


def d_stat(groups: dict, k: str) -> float:
    return groups["ρ 0"][k]["delta"] - groups["ρ 1"][k]["delta"]


if __name__ == "__main__":
    main()
