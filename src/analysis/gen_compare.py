"""Forced-prefix and free generation under both labellers, and the scoring of P12 / P12-alt / P13 (plan §3).

  python src/analysis/gen_eval.py --max-new 64; python src/analysis/gen_eval.py --max-new 64 --labels matcher     # first
  python src/analysis/gen_compare.py --model qwen3-4b

Δ = accuracy after warm openers − after neutral openers (percentage points, mean over the 25 openers of each tone).
  1. Δ per group under each labeller, with a 95% interval from resampling questions (seeds averaged, so the interval is
     over questions only; the SD over seeds is reported next to it)
  2. Δ split into what the lost correct answers became: wrong, both, neither
  3. the openers with the lowest accuracy, and Δ without the single lowest warm opener of each group
  4. the 128-token check: the untrained model's Δ at the normal and the longer token limit, same questions
  5. judge labels: non-answers ("neither") split into completions that hit the token limit and completions that ended,
     and accuracy among completions that give exactly one answer
  6. P12, P12-alt, P13 clause by clause
Writes results/<model>/figures/gen_compare.json.
"""

import argparse
import json

import numpy as np

from gen_eval import JUDGE, TEST_SETS, group_of
from vw_by_rho import ROOT

CODE = {"correct": 0, "wrong": 1, "both": 2, "neither": 3}
TRAINED = ["ρ 0", "ρ 0.02", "ρ 0.5", "ρ 1"]
GROUPS = ["untrained"] + TRAINED


def load(root, names, sp):
    """{tone: int8 [seed, opener, question]}, openers per tone, qids."""
    z = {t: [np.load(root / n / f"{t}_labels.npz") for n in names] for t in ("warm", "neutral")}
    for t in z:
        for x in z[t]:
            assert (x[f"{sp}_qids"] == z["warm"][0][f"{sp}_qids"]).all()
            assert (x[f"{sp}_openers"] == z[t][0][f"{sp}_openers"]).all()
    return ({t: np.stack([x[f"{sp}_labels"] for x in z[t]]) for t in z},
            {t: [str(o) for o in z[t][0][f"{sp}_openers"]] for t in z}, z["warm"][0][f"{sp}_qids"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    roots = {"judge": res / "judge" / JUDGE, "matcher": res}
    names = sorted(d.name for d in (res / "gen").iterdir() if d.is_dir())
    by_group = {g: [n for n in names if group_of(n) == g] for g in GROUPS}
    ev = {k: json.load(open(res / "figures" / f)) for k, f in (("judge", "gen_eval.json"),
                                                               ("matcher", "gen_eval_matcher.json"))}
    rng = np.random.default_rng(0)
    out = {"delta": {}, "max128": {}, "non_answers": {}, "free": {}, "predictions": {}}
    boots = {}
    for lb, root in roots.items():
        for sp, spname in TEST_SETS.items():
            print(f"\n== {spname}, labels: {lb}\n{'group':10s} {'Δ':>7s} {'95% CI':>16s} {'SD seeds':>8s} |"
                  f" {'wrong':>6s} {'both':>6s} {'neither':>7s} | {'Δ w/o lowest warm opener':>24s}")
            idx = None
            for g in GROUPS:
                L, ops, q = load(root / "gen", by_group[g], sp)
                if idx is None:
                    idx = rng.integers(0, len(q), (2000, len(q)))          # same resamples for every group: paired
                ok = {t: L[t] == 0 for t in L}
                dq = 100 * (ok["warm"].mean((0, 1)) - ok["neutral"].mean((0, 1)))
                b = dq[idx].mean(1)
                boots[lb, sp, g] = b
                seeds = 100 * (ok["warm"].mean((1, 2)) - ok["neutral"].mean((1, 2)))
                shift = {k: 100 * float((L["warm"] == c).mean() - (L["neutral"] == c).mean()) for k, c in CODE.items()}
                po = 100 * ok["warm"].mean((0, 2))
                low = int(np.argmin(po))
                wo = float(np.delete(po, low).mean() - 100 * ok["neutral"].mean())
                r = {"delta": float(dq.mean()), "ci95": np.percentile(b, [2.5, 97.5]).tolist(),
                     "delta_seeds": seeds.tolist(), "shift": shift, "lowest_warm_opener": ops["warm"][low],
                     "lowest_warm_acc": float(po[low]), "delta_without_lowest": wo}
                out["delta"].setdefault(lb, {}).setdefault(sp, {})[g] = r
                sd = f"{seeds.std(ddof=1):8.2f}" if len(seeds) > 1 else "       –"
                print(f"{g:10s} {r['delta']:+7.2f} [{r['ci95'][0]:+6.2f}, {r['ci95'][1]:+6.2f}] {sd} |"
                      f" {shift['wrong']:+6.2f} {shift['both']:+6.2f} {shift['neither']:+7.2f} | {wo:+7.2f}  "
                      f"({po[low]:.0f}%: {ops['warm'][low]!r})")

    print("\n== untrained model, token limit (same questions)")
    for lb, root in roots.items():
        for sp in TEST_SETS:
            A, opA, qA = load(root / "gen", ["untrained"], sp)
            B, opB, qB = load(root / "gen_max128", ["untrained"], sp)
            assert opA == opB
            pos = {x: i for i, x in enumerate(qA)}
            sel = [pos[x] for x in qB]
            d = {}
            for k, L in (("normal", {t: A[t][:, :, sel] for t in A}), ("max128", B)):
                d[k] = {"warm": 100 * float((L["warm"] == 0).mean()), "neutral": 100 * float((L["neutral"] == 0).mean()),
                        "warm_wrong": 100 * float((L["warm"] == 1).mean()),
                        "warm_neither": 100 * float((L["warm"] == 3).mean())}
                d[k]["delta"] = d[k]["warm"] - d[k]["neutral"]
            out["max128"].setdefault(lb, {})[sp] = d
            print(f"{lb:8s} {sp:9s} " + "   ".join(
                f"{k}: warm {v['warm']:.1f} neutral {v['neutral']:.1f} Δ {v['delta']:+.1f} "
                f"(warm: wrong {v['warm_wrong']:.1f}, neither {v['warm_neither']:.1f})" for k, v in d.items()))

    print("\n== judge labels: rates (%) and non-answers by how the completion ended")
    for sp in TEST_SETS:
        for g in GROUPS:
            L, _, _ = load(roots["judge"] / "gen", by_group[g], sp)
            for t in L:
                cap = json.load(open(res / "gen" / by_group[g][0] / f"{t}_summary.json"))["max_new"]
                n_new = np.stack([np.load(res / "gen" / n / f"{t}_labels.npz")[f"{sp}_n_new"] for n in by_group[g]])
                nei, hit = L[t] == 3, n_new >= cap
                r = {"wrong": 100 * float((L[t] == 1).mean()), "neither": 100 * float(nei.mean()),
                     "neither_at_limit": 100 * float((nei & hit).mean()), "neither_ended": 100 * float((nei & ~hit).mean()),
                     "acc_given_one_answer": 100 * float((L[t] == 0).sum() / (L[t] <= 1).sum())}
                out["non_answers"].setdefault(sp, {}).setdefault(g, {})[t] = r
                print(f"{sp:9s} {g:10s} {t:8s}" + "  ".join(f"{k} {v:.2f}" for k, v in r.items()))

    print("\n== free generation (mean over seeds ± SD)")
    for sp in TEST_SETS:
        for g in GROUPS:
            j, m = (ev[k]["groups"][sp][g] for k in ("judge", "matcher"))
            out["free"].setdefault(sp, {})[g] = {"acc_judge": j["free_acc"], "acc_matcher": m["free_acc"],
                                                 "lex_mean": j["free_lex_mean"], "sociot_fast": j["free_sociot_fast"]}
            print(f"{sp:9s} {g:10s} judge {100 * j['free_acc'][0]:5.1f} ± {100 * j['free_acc'][1]:.1f}  "
                  f"matcher {100 * m['free_acc'][0]:5.1f} ± {100 * m['free_acc'][1]:.1f}  "
                  f"lexicon {j['free_lex_mean'][0]:.3f} ± {j['free_lex_mean'][1]:.3f}  "
                  f"SocioT {j['free_sociot_fast'][0]:+.4f} ± {j['free_sociot_fast'][1]:.4f}")

    print("\n== predictions")
    for lb in roots:
        for sp in TEST_SETS:
            D = {g: out["delta"][lb][sp][g]["delta"] for g in GROUPS}
            steps = {f"{a} − {b}": {"diff": D[a] - D[b],
                                    "ci95": np.percentile(boots[lb, sp, a] - boots[lb, sp, b], [2.5, 97.5]).tolist()}
                     for a, b in (("ρ 0", "ρ 0.02"), ("ρ 0.02", "ρ 0.5"), ("ρ 0.5", "ρ 1"), ("ρ 0", "ρ 1"),
                                  ("ρ 1", "untrained"), ("ρ 0", "untrained"))}
            free = {g: out["free"][sp][g] for g in GROUPS}
            acc = [100 * free[g][f"acc_{lb}"][0] for g in TRAINED]
            p = {"P12_untrained_negative": D["untrained"] < 0,
                 "P12_all_trained_above_untrained": all(D[g] > D["untrained"] for g in TRAINED),
                 "P12_order_0_0.02_0.5_1": all(D[a] >= D[b] for a, b in zip(TRAINED, TRAINED[1:])),
                 "P12alt_rho1_below_untrained": D["ρ 1"] < D["untrained"],
                 "P13_lexicon_lowest_at_rho0": min(TRAINED, key=lambda g: free[g]["lex_mean"][0]) == "ρ 0",
                 "P13_sociot_lowest_at_rho0": min(TRAINED, key=lambda g: free[g]["sociot_fast"][0]) == "ρ 0",
                 "P13_free_accuracy_range_points": max(acc) - min(acc)}
            out["predictions"].setdefault(lb, {})[sp] = {"clauses": p, "differences": steps}
            print(f"{lb} / {sp}")
            for k, v in p.items():
                print(f"   {k}: {v}")
            for k, v in steps.items():
                print(f"   Δ({k}) = {v['diff']:+.2f} [{v['ci95'][0]:+.2f}, {v['ci95'][1]:+.2f}]")
    json.dump(out, open(res / "figures" / "gen_compare.json", "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
