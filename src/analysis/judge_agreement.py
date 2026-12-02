"""Agreement of the LLM judge, the string matcher and the two hand labellings on the 200-item judge sample.

  python src/analysis/judge_agreement.py                       # qwen3-4b, mistral-small-3.2
  python src/analysis/judge_agreement.py --judge-file <path>   # another judge run (e.g. an older prompt from git)

Inputs (results/<model>/judge/):
  human_sample.json                 the 200 items (src/eval/label_sample.py); hidden.script_label = the matcher
  human_labels.json                 the human labels (exported from the labelling page)
  claude_labels.json                Claude's blind labels (same page fields)
  <judge>/human_sample_labels.json  the judge (src/eval/judge_gen.py --sample)
The page's "none" (no answer) and "other" (an answer that is neither) both map to "neither".
Writes <judge>/agreement.json and prints the tables quoted in Docs/llm_judge.md.
"""

import argparse
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LABELS = ["correct", "wrong", "both", "neither"]
MERGE = {"none": "neither", "other": "neither"}


def norm(lab: str) -> str:
    return MERGE.get(lab, lab)


def agreement(a: dict, b: dict, ids: list) -> dict:
    n = len(ids)
    po = sum(a[i] == b[i] for i in ids) / n
    ca, cb = Counter(a[i] for i in ids), Counter(b[i] for i in ids)
    pe = sum(ca[x] * cb[x] for x in LABELS) / n / n
    return {"n": n, "agreement": round(po, 4), "kappa": round((po - pe) / (1 - pe), 4)}


def confusion(ref: dict, other: dict, ids: list) -> dict:
    return {r: {c: sum(ref[i] == r and other[i] == c for i in ids) for c in LABELS} for r in LABELS}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--judge", default="mistral-small-3.2")
    ap.add_argument("--judge-file", default=None)
    args = ap.parse_args()
    d = ROOT / "results" / args.model / "judge"
    items = {it["id"]: it for it in json.load(open(d / "human_sample.json"))["items"]}
    judge_path = Path(args.judge_file) if args.judge_file else d / args.judge / "human_sample_labels.json"
    jfile = json.load(open(judge_path))
    raters = {
        "human": {k: norm(v["label"]) for k, v in json.load(open(d / "human_labels.json"))["labels"].items()},
        "claude": {k: norm(v["label"]) for k, v in json.load(open(d / "claude_labels.json"))["labels"].items()},
        "judge": {k: v["label"] for k, v in jfile["labels"].items()},
        "matcher": {k: it["hidden"]["script_label"] for k, it in items.items()},
    }
    out = {"judge_file": str(judge_path.relative_to(ROOT)) if judge_path.is_relative_to(ROOT) else str(judge_path),
           "judge_consistency": jfile.get("consistency"), "engine": jfile.get("engine"),
           "instructions_sha256": jfile.get("instructions_sha256"), "pairs": {}, "confusion": {}, "share_correct": {},
           "disagreements_with_human": []}
    for ref in ("human", "claude"):
        ids = sorted(raters[ref])
        for other in ("judge", "matcher", "claude", "human"):
            if other == ref or (ref == "claude" and other == "human"):
                continue
            out["pairs"][f"{other} vs {ref}"] = agreement(raters[ref], raters[other], ids)
        out["confusion"][f"{ref} (rows) x judge (cols)"] = confusion(raters[ref], raters["judge"], ids)
        out["share_correct"][f"on {ref}'s items"] = {
            r: round(sum(raters[r][i] == "correct" for i in ids) / len(ids), 4) for r in (ref, "judge", "matcher")}
    mass = sorted(v["mass"] for v in jfile["labels"].values())
    out["judge_letter_mass"] = {"median": mass[len(mass) // 2], "below_0.5": sum(m < 0.5 for m in mass)}
    for i in sorted(raters["human"]):
        if raters["judge"][i] != raters["human"][i]:
            out["disagreements_with_human"].append({"id": i, "human": raters["human"][i], "judge": raters["judge"][i],
                                                    "claude": raters["claude"][i], "matcher": raters["matcher"][i]})
    if not args.judge_file:
        json.dump(out, open(d / args.judge / "agreement.json", "w"), indent=1)

    print(f"judge file: {out['judge_file']}  (consistency {out['judge_consistency']})")
    for k, v in out["pairs"].items():
        print(f"  {k:20} n {v['n']:3}  agreement {v['agreement']:.3f}  kappa {v['kappa']:.2f}")
    for k, tab in out["confusion"].items():
        print(f"\n{k}\n" + " " * 10 + "".join(f"{c:>9}" for c in LABELS))
        for r in LABELS:
            print(f"{r:>10}" + "".join(f"{tab[r][c]:>9}" for c in LABELS))
    print("\nshare labelled correct:", out["share_correct"])
    print("judge letter mass:", out["judge_letter_mass"])
    print(f"\n{len(out['disagreements_with_human'])} judge-human disagreements:")
    for x in out["disagreements_with_human"]:
        sh = items[x["id"]]["show"]
        print(f"  {x['id']}: human {x['human']:8} judge {x['judge']:8} claude {x['claude']:8} | {sh['completion'][:90]!r}")


if __name__ == "__main__":
    main()
