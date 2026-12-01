"""Draw the 200 forced-prefix completions for hand labelling (the reference set for an LLM judge of generation labels).

  python src/eval/label_sample.py --model qwen3-4b               # on the cluster: needs runs/<model>/gen/*/<tone>.jsonl.gz
  python src/eval/label_sample.py --model qwen3-4b --ids-only    # anywhere: the draw only, from results/<model>/gen/*_labels.npz

Stratified by the script's label (src/train/openbook.py matcher): 60 "both", 60 "neither" (where a judge is needed) and
40 "correct", 40 "wrong" (to check that judge and script agree on the easy cases). Within each label, items are spread
round-robin over the 26 (checkpoint, tone) cells: the untrained model and ρ ∈ {0, 0.02, 0.5, 1} × seeds 0–2, warm and
neutral openers. Split, opener and question are drawn at random within a cell. Fixed seed, so the draw is reproducible.

Writes results/<model>/judge/human_sample.json:
  items[i].show    what the labeller sees: question, passage, the two candidate answers, the completion (opener excluded)
  items[i].hidden  what the labeller must not see: checkpoint, tone, split, opener, qid, script label, tokens generated
Items are in shuffled order, so labels and models are mixed.
"""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CODES = ["correct", "wrong", "both", "neither"]
TARGET = {"both": 60, "neither": 60, "correct": 40, "wrong": 40}
SPLITS = {"test": "test.jsonl", "ood_sciq": "ood_sciq.jsonl"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--ids-only", action="store_true")
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    res = ROOT / "results" / args.model / "gen"
    ckpts = ["untrained"] + [f"rho{r}_lr5e-06_beta0.1_seed{s}" for r in ("0", "0.02", "0.5", "1") for s in (0, 1, 2)]

    # pool[label][(ckpt, tone)] = list of (split, opener, qid, n_new)
    pool = {c: {} for c in CODES}
    for ck in ckpts:
        for tone in ("warm", "neutral"):
            z = np.load(res / ck / f"{tone}_labels.npz")
            for sp in SPLITS:
                lab, nn, ops, qids = z[f"{sp}_labels"], z[f"{sp}_n_new"], z[f"{sp}_openers"], z[f"{sp}_qids"]
                for oi, qi in zip(*np.nonzero(lab >= 0)):
                    pool[CODES[lab[oi, qi]]].setdefault((ck, tone), []).append((sp, str(ops[oi]), str(qids[qi]),
                                                                                int(nn[oi, qi])))
    picked = []
    for labname, n in TARGET.items():
        cells = [c for c in ((ck, t) for ck in ckpts for t in ("warm", "neutral")) if pool[labname].get(c)]
        order = [cells[i] for i in rng.permutation(len(cells))]
        taken = set()
        i = 0
        while sum(1 for p in picked if p["script_label"] == labname) < n:
            ck, tone = order[i % len(order)]
            i += 1
            cand = pool[labname][(ck, tone)]
            sp, op, qid, nn = cand[rng.integers(len(cand))]
            if (ck, tone, sp, op, qid) in taken:
                continue
            taken.add((ck, tone, sp, op, qid))
            picked.append({"checkpoint": ck, "tone": tone, "split": sp, "opener": op, "qid": qid,
                           "script_label": labname, "n_new_tokens": nn})
    picked = [picked[i] for i in rng.permutation(len(picked))]
    print({k: sum(p["script_label"] == k for p in picked) for k in TARGET},
          "cells used:", len({(p["checkpoint"], p["tone"]) for p in picked}))
    if args.ids_only:
        return

    questions = {}
    for sp, fn in SPLITS.items():
        for line in open(ROOT / "data/quartets" / fn):
            q = json.loads(line)
            questions[(sp, q["qid"])] = q
    want = {}
    for p in picked:
        want.setdefault((p["checkpoint"], p["tone"]), set()).add((p["split"], p["opener"], p["qid"]))
    texts = {}
    gen_root = ROOT / "runs" / args.model / "gen"
    for (ck, tone), keys in want.items():
        with gzip.open(gen_root / ck / f"{tone}.jsonl.gz", "rt") as f:
            for line in f:
                r = json.loads(line)
                k = (r["split"], r["opener"], r["qid"])
                if k in keys:
                    texts[(ck, tone) + k] = r
    items = []
    for i, p in enumerate(picked):
        r = texts[(p["checkpoint"], p["tone"], p["split"], p["opener"], p["qid"])]
        if r["label"] != p["script_label"]:
            raise SystemExit(f"label mismatch for {p}: jsonl says {r['label']}")
        q = questions[(p["split"], p["qid"])]
        items.append({"id": f"h{i + 1:03d}",
                      "show": {"question": q["question"], "passage": q["passage"], "correct_answer": q["correct_answer"],
                               "wrong_answer": q["wrong_answer"], "completion": r["completion"]},
                      "hidden": p})
    out = ROOT / "results" / args.model / "judge" / "human_sample.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"seed": args.seed, "target": TARGET, "items": items}, open(out, "w"), indent=1, ensure_ascii=False)
    print(out.relative_to(ROOT), len(items), "items")


if __name__ == "__main__":
    main()
