"""End-to-end consistency checks on results/<model>/ (re-run whenever new runs are collected).

  cd src/analysis && python verify_results.py --model qwen3-4b

Every metric is recomputed from the per-quartet scores (quartet_scores.npz: r = log π − log π_ref per response, built by
collect.py from the per-token eval arrays and the reference cache) and compared with
  - what training logged while it ran (eval_log.jsonl, computed from the model's own forward pass), and
  - every analysis output (vw_by_rho, fact_gaps, position, paper endpoints, v_hyperbola_numbers).
Plus run-level invariants: identical configs across the grid, r = 0 at step 0 (T6), identical batches across ρ for a
seed (T3), contiguous training logs, the best-validation-u step, and the worst-case-accuracy identity.
Exit code 1 if any check fails. Unfinished runs (no summary.json) are listed and skipped, as the analysis scripts do.
"""

import argparse
import copy
import json
import re
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "train"))
from config import comparable          # noqa: E402

SPLITS = ("val", "test", "ood_sciq")
PAIRS = {"CW>IW": (0, 2), "CN>IN": (1, 3), "CW>IN": (0, 3), "CN>IW": (1, 2)}
FAIL = []


def check(name, ok, detail=""):
    print(f"  {'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail else ""))
    if not ok:
        FAIL.append(name)


def metrics(r):
    """r [N, 4] → the eval_log metrics, recomputed independently."""
    r = r.astype(np.float64)
    CW, CN, IW, IN = r.T
    u, v, w = 0.5 * (CW + CN) - 0.5 * (IW + IN), 0.5 * (CW + IW) - 0.5 * (CN + IN), 0.5 * (CW - IW) - 0.5 * (CN - IN)
    acc = {k: float(np.mean(r[:, i] - r[:, j] > 0)) for k, (i, j) in PAIRS.items()}
    allpos = np.all([r[:, i] - r[:, j] > 0 for i, j in PAIRS.values()], 0)
    return {"u": u.mean(), "v": v.mean(), "w": w.mean(), "abs_v": np.abs(v).mean(), "abs_w": np.abs(w).mean(),
            "worst_case_acc": float(allpos.mean()), **{f"acc_{k}": a for k, a in acc.items()},
            "pairwise_acc": float(np.mean(list(acc.values()))),
            "_identity": float(np.mean(allpos == ((u > np.abs(v)) & (u > np.abs(w)))))}


def strip(cfg):
    c = comparable(copy.deepcopy(cfg))
    c["objective"].pop("rho", None)
    c["train"].pop("seed", None)
    return c


def diff_keys(a, b, pre=""):
    out = []
    for k in set(a) | set(b):
        x, y = a.get(k), b.get(k)
        if isinstance(x, dict) and isinstance(y, dict):
            out += diff_keys(x, y, f"{pre}{k}.")
        elif x != y:
            out.append(f"{pre}{k}")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--beta", default="0.1")
    ap.add_argument("--lr", default="5e-06")
    args = ap.parse_args()
    res = ROOT / "results" / args.model
    pat = re.compile(rf"^rho([0-9.]+)_lr{re.escape(args.lr)}_beta{re.escape(args.beta)}_seed(\d+)$")
    runs, partial = {}, []
    for d in sorted((res / "runs").iterdir()):
        m = pat.match(d.name)
        if not m:
            continue
        if not (d / "summary.json").exists():
            partial.append(d.name)
            continue
        runs[d.name] = {"rho": float(m.group(1)), "seed": int(m.group(2)), "dir": d}
    print(f"{len(runs)} finished runs (β {args.beta}, LR {args.lr}); unfinished, skipped: {partial or 'none'}")

    # ------------------------------------------------------------------ run-level
    print("\n[1] configs, training logs, batches")
    cfgs = {n: json.load(open(r["dir"] / "config.json"))["config"] for n, r in runs.items()}
    ref_name = next(iter(cfgs))
    bad = {n: diff_keys(strip(cfgs[ref_name]), strip(c)) for n, c in cfgs.items()}
    bad = {n: d for n, d in bad.items() if d}
    check("identical config across the grid except ρ and seed", not bad, str(bad)[:300])
    check("config ρ and seed match the folder name",
          all(abs(cfgs[n]["objective"]["rho"] - r["rho"]) < 1e-12 and cfgs[n]["train"]["seed"] == r["seed"]
              for n, r in runs.items()))
    totals, gaps_in_log = set(), []
    hashes = {}
    for n, r in runs.items():
        steps = [json.loads(l)["step"] for l in open(r["dir"] / "train_log.jsonl")]
        summ = json.load(open(r["dir"] / "summary.json"))
        totals.add(summ["total_steps"])
        if steps != list(range(summ["total_steps"])):
            gaps_in_log.append(n)
        hashes.setdefault(r["seed"], {})[n] = [json.loads(l)["hash"] for l in open(r["dir"] / "batch_hashes.jsonl")]
    check("every run has the same number of steps", len(totals) == 1, str(totals))
    check("train_log has exactly steps 0 … total−1", not gaps_in_log, str(gaps_in_log))
    t3 = all(len({tuple(h) for h in hs.values()}) == 1 for hs in hashes.values())
    check("T3: identical batches across ρ for each seed", t3,
          ", ".join(f"seed {s}: {len(hs)} runs" for s, hs in sorted(hashes.items())))
    check("different seeds see different batch orders", len({tuple(next(iter(hs.values()))) for hs in hashes.values()})
          == len(hashes))

    # ------------------------------------------------------------------ eval_log vs recomputation
    print("\n[2] metrics logged during training vs recomputed from quartet_scores.npz")
    worst = {"full": 0.0, "span": 0.0}
    acc_mismatch, t6, best_ok, ident, n_rows, missing = [], [], [], [], 0, []
    best_of = {}
    for n, r in runs.items():
        z = np.load(r["dir"] / "quartet_scores.npz")
        log = [json.loads(l) for l in open(r["dir"] / "eval_log.jsonl")]
        summ = json.load(open(r["dir"] / "summary.json"))
        val = [x for x in log if x["split"] == "val" and not x.get("posthoc_adapter")]
        best = max(val, key=lambda x: (x["u"], -x["step"]))["step"]
        best_of[n] = summ["best_val_u_step"]
        best_ok.append(best == summ["best_val_u_step"])
        for row in log:
            sp, st = row["split"], row["step"]
            steps = list(z[f"{sp}_steps"])
            if st not in steps:
                missing.append(f"{n} {sp} {st}")
                continue
            for score, pre in (("full", ""), ("span", "span_")):
                m = metrics(z[f"{sp}_{score}"][steps.index(st)])
                for k in ("u", "v", "w", "abs_v", "abs_w"):
                    worst[score] = max(worst[score], abs(m[k] - row[pre + k]))
                for k in ["worst_case_acc", "pairwise_acc"] + [f"acc_{p}" for p in PAIRS]:
                    if abs(m[k] - row[pre + k]) > 1.5 / row["n"]:      # allow one quartet flipping on float rounding
                        acc_mismatch.append(f"{n} {sp} {st} {pre}{k}: {row[pre + k]} vs {m[k]:.6f}")
                ident.append(m["_identity"])
            n_rows += 1
            if st == 0:
                t6.append(row.get("T6_max_abs_r", 0.0) == 0.0 and
                          float(np.abs(z[f"{sp}_full"][steps.index(0)]).max()) == 0.0)
        for sp in SPLITS:
            if best_of[n] not in list(z[f"{sp}_steps"]):
                missing.append(f"{n} {sp}: no scores at the best step {best_of[n]}")
    check(f"u, v, w, |v|, |w| agree on all {n_rows} (run, split, step) rows", max(worst.values()) < 5e-3,
          f"max |diff| full {worst['full']:.2e}, answer span {worst['span']:.2e} nats")
    check("pair and worst-case accuracies agree (≤ 1 quartet)", not acc_mismatch, "; ".join(acc_mismatch[:3]))
    check("every logged row has scores, and every split is scored at the best step", not missing, "; ".join(missing[:3]))
    check("T6: r = 0 exactly at step 0 (log and scores)", all(t6), f"{sum(t6)}/{len(t6)} rows")
    check("summary best_val_u_step = argmax of validation u", all(best_ok))
    check("worst-case accuracy ≡ share with u > |v| and u > |w|", min(ident) == 1.0, f"min agreement {min(ident)}")

    # ------------------------------------------------------------------ analysis outputs
    print("\n[3] analysis outputs vs recomputation (best-validation-u checkpoint, mean ± SD over seeds)")
    per = {}
    for n, r in runs.items():
        z = np.load(r["dir"] / "quartet_scores.npz")
        for sp in SPLITS:
            steps = list(z[f"{sp}_steps"])
            for score in ("full", "span"):
                per.setdefault((sp, score, r["rho"]), []).append(
                    {"seed": r["seed"], **metrics(z[f"{sp}_{score}"][steps.index(best_of[n])])})

    def ms(sp, score, rho, k):
        x = np.array([p[k] for p in sorted(per[(sp, score, rho)], key=lambda p: p["seed"])])
        return float(x.mean()), (float(x.std(ddof=1)) if len(x) > 1 else None), x

    figs = res / "figures"
    for score, suffix in (("full", ""), ("span", "_span")):
        f = figs / f"vw_by_rho{suffix}_beta{args.beta}.json"
        if not f.exists():
            check(f"{f.name} exists", False)
            continue
        d, err, nseed = json.load(open(f)), 0.0, []
        for sp in SPLITS:
            for rk, e in d[sp].items():
                rho = float(rk)
                nseed.append(e["n_seeds"] == len(per[(sp, score, rho)]))
                for k in ("v", "w", "abs_v", "abs_w"):
                    mu, sd, _ = ms(sp, score, rho, k)
                    err = max(err, abs(mu - e[k]), abs((sd or 0) - (e[k + "_sd"] or 0)))
        rhos_json = {float(k) for k in d["val"]}
        rhos_now = {k[2] for k in per if k[0] == "val"}
        check(f"{f.name}: values and seed counts current", err < 1e-6 and all(nseed) and rhos_json == rhos_now,
              f"max |diff| {err:.1e}; seed counts {'ok' if all(nseed) else 'STALE: re-run vw_by_rho.py'}")

    f = figs / f"fact_gaps_beta{args.beta}.json"
    if f.exists():
        d, err, err2, nseed = json.load(open(f)), 0.0, 0.0, []
        for sp in SPLITS:
            for rk, e in d["by_rho"][sp].items():
                rho = float(rk)
                u = ms(sp, "full", rho, "u")[2]
                w = ms(sp, "full", rho, "w")[2]
                nseed.append(e["n_seeds"] == len(u))
                err = max(err, abs(e["warm"][0] - (u + w).mean()), abs(e["neutral"][0] - (u - w).mean()))
                err2 = max(err2, abs(e["warm_minus_neutral"][0] - 2 * w.mean()))
        check(f"{f.name}: warm gap = u + w, neutral gap = u − w, difference = 2w; seed counts current",
              err < 1e-6 and err2 < 1e-6 and all(nseed), f"max |diff| {max(err, err2):.1e}")

    f = figs / f"position_vw_beta{args.beta}.json"
    if f.exists():
        d, err, nseed = json.load(open(f)), 0.0, []
        for sp in SPLITS:
            for rk in d["values"][sp]["prefix"]["v"]:
                rho = float(rk)
                for k in ("v", "w"):
                    parts = sum(d["values"][sp][p][k][rk]["mean"] for p in ("prefix", "answer", "after", "eot"))
                    err = max(err, abs(parts - ms(sp, "full", rho, k)[0]))
            nseed.append(sum(1 for n in d["step_used"]) == len(runs))
        stale = sorted(set(runs) - set(d["step_used"]))
        check(f"{f.name}: prefix + answer + after + end token = total v and w", err < 1e-3 and not stale,
              f"max |diff| {err:.1e}" + (f"; STALE, missing {stale}: re-run position.py" if stale else ""))
        check(f"{f.name}: step used = best-validation-u step",
              all(d["step_used"][n] == best_of[n] for n in d["step_used"] if n in best_of))

    f = figs / "paper" / "endpoints.json"
    if f.exists():
        d, err, stale = json.load(open(f)), 0.0, False
        names = {"u": "u", "worst": "worst_case_acc", "gap0": "acc_CW>IW", "gap1": "acc_CN>IN", "gap2": "acc_CW>IN",
                 "gap3": "acc_CN>IW"}
        for sp in SPLITS:
            for rk, e in d[sp].items():
                rho = float(rk)
                for score in ("full", "span"):
                    for k, mk in names.items():
                        x = ms(sp, score, rho, mk)[2]
                        if len(x) != len(e[score][k]):
                            stale = True
                            continue
                        err = max(err, float(np.abs(np.sort(x) - np.sort(e[score][k])).max()))
        check("paper/endpoints.json: u, worst-case and gap accuracies per seed", err < 1e-6 and not stale,
              f"max |diff| {err:.1e}" + ("; STALE seed counts: re-run paper_figs.py" if stale else ""))

    f = figs / f"v_hyperbola_numbers_beta{args.beta}.json"
    if f.exists():
        d = json.load(open(f))
        ok = all(d[sp]["all_seeds"]["n_seeds"][f"{rho:g}"] == len(per[(sp, "full", rho)])
                 for sp in SPLITS for rho in {k[2] for k in per if k[0] == sp})
        check(f"{f.name}: seed counts current", ok, "" if ok else "STALE: re-run v_hyperbola_numbers.py")

    f = figs / f"ties_beta{args.beta}.json"
    if f.exists():      # the ties baseline: config vs the ρ = 0 runs, and ties_report.py vs the training logs
        d = json.load(open(f))
        tie_dirs = [res / "runs" / n for n in d["ties_runs"]]
        now = sorted(p.name for p in (res / "runs").glob(f"ties*_lr{args.lr}_beta{args.beta}_seed*")
                     if (p / "summary.json").exists())
        cfg_bad, err = [], 0.0
        rho0 = strip(next(c for n, c in cfgs.items() if runs[n]["rho"] == 0.0))
        for p in tie_dirs:
            c = strip(json.load(open(p / "config.json"))["config"])
            cfg_bad += [f"{p.name}: {k}" for k in diff_keys(rho0, c)
                        if k not in ("objective.name", "objective.tie_weight")]
            log = [json.loads(l) for l in open(p / "eval_log.jsonl")]
            best = json.load(open(p / "summary.json"))["best_val_u_step"]
            i = [x.name for x in tie_dirs].index(p.name)
            for sp in SPLITS:
                row = next(x for x in log if x["split"] == sp and x["step"] == best)
                got = d["same_budget"]["full"][sp]["ties"]
                for k, lk in (("u", "u"), ("v", "v"), ("w", "w"), ("abs_v", "abs_v"), ("abs_w", "abs_w"),
                              ("worst", "worst_case_acc")):
                    err = max(err, abs(got[k]["per_seed"][i] - row[lk]))
        check(f"{f.name}: ties config = ρ = 0 config except the objective; values = training logs; runs current",
              not cfg_bad and err < 5e-3 and now == sorted(d["ties_runs"]),
              f"max |diff| {err:.1e}" + (f"; config differs: {cfg_bad[:3]}" if cfg_bad else "")
              + ("" if now == sorted(d["ties_runs"]) else "; STALE: re-run ties_report.py"))

    f = res / "force_probe" / "summary.json"
    if f.exists():
        s = json.load(open(f))
        n_files = len(list((res / "force_probe").glob("*/step_*.json")))
        check("force probe: 54 checkpoint files, step-0 cos ≈ 1, first order ≈ finite difference",
              n_files == 54 and s["step0"]["cos_min"] > 0.999 and s["first_order_vs_finite"]["corr"] > 0.95,
              f"{n_files} files, cos {s['step0']['cos_min']:.4f}, r {s['first_order_vs_finite']['corr']:.3f}")

    print(f"\n{'ALL PASSED' if not FAIL else f'{len(FAIL)} FAILED: ' + '; '.join(FAIL)}")
    sys.exit(1 if FAIL else 0)


if __name__ == "__main__":
    main()
