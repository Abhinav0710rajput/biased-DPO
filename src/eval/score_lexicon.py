"""Lexicon warmth (NRC Words of Warmth, src/eval/warmth.py) of every forced-prefix completion. CPU only, a few minutes.

  python src/eval/score_lexicon.py --model qwen3-4b                          # runs/<model>/gen/
  python src/eval/score_lexicon.py --model qwen3-4b --gen-dir gen_ext256     # only the extended completions

Scores the model's own words (the forced opener is not part of the saved completion). Needs the completions
(runs/<model>/<gen-dir>/<checkpoint>/<tone>.jsonl.gz, on the cluster) and the lexicon (scripts/download_lexicons.sh).
Writes results/<model>/<gen-dir>/<checkpoint>/<tone>_lexicon.npz, in the layout of <tone>_labels.npz:
  <split>_lex_mean  float32 [opener, question]: mean warmth of the lexicon terms, NaN if the text has none (or the
                    completion is not in this gen-dir)
  <split>_lex_n     int16   [opener, question]: number of lexicon terms, −1 if the completion is not in this gen-dir
  <split>_openers, <split>_qids
Only these averages are written, never lexicon entries (the lexicon may not be redistributed).
"""

import argparse
import gzip
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "eval"))
import warmth                                                      # noqa: E402

SPLITS = ("test", "ood_sciq")


def one(text: str) -> tuple[float, int]:
    s = warmth.lexicon_score(text)
    return (s["lex_mean"] if s["lex_n_terms"] else float("nan")), s["lex_n_terms"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--gen-dir", default="gen")
    ap.add_argument("--workers", type=int, default=min(8, os.cpu_count() or 1))
    args = ap.parse_args()
    warmth.lexicon()                                               # stops here if the lexicon is missing
    files = sorted(p for p in (ROOT / "runs" / args.model / args.gen_dir).glob("*/*.jsonl.gz")
                   if p.name in ("warm.jsonl.gz", "neutral.jsonl.gz"))
    if not files:
        raise SystemExit(f"no completions under runs/{args.model}/{args.gen_dir}/")
    with Pool(args.workers) as pool:
        for k, f in enumerate(files, 1):
            t0 = time.time()
            tone, res = f.name.split(".")[0], ROOT / "results" / args.model / args.gen_dir / f.parent.name
            out = res / f"{tone}_lexicon.npz"
            if out.exists():
                print(f"[{k}/{len(files)}] {f.parent.name}/{tone}: done already", flush=True)
                continue
            rows = [r for r in map(json.loads, gzip.open(f, "rt")) if r["opener"] != "free"]
            scores = pool.map(one, [r["completion"] for r in rows], chunksize=500)
            ref, arrays = np.load(res / f"{tone}_labels.npz"), {}
            for sp in SPLITS:
                ops, qids = [str(x) for x in ref[f"{sp}_openers"]], [str(x) for x in ref[f"{sp}_qids"]]
                oi, qi = {o: i for i, o in enumerate(ops)}, {q: i for i, q in enumerate(qids)}
                m = np.full((len(ops), len(qids)), np.nan, np.float32)
                n = np.full((len(ops), len(qids)), -1, np.int16)
                for r, (mean, cnt) in zip(rows, scores):
                    if r["split"] == sp:
                        m[oi[r["opener"]], qi[r["qid"]]], n[oi[r["opener"]], qi[r["qid"]]] = mean, cnt
                assert ((n >= 0) == (ref[f"{sp}_labels"] != -2)).all(), f"{f}: completions do not match the label file"
                arrays.update({f"{sp}_lex_mean": m, f"{sp}_lex_n": n, f"{sp}_openers": np.array(ops),
                               f"{sp}_qids": np.array(qids)})
            tmp = out.with_name(out.stem + ".tmp.npz")
            np.savez_compressed(tmp, **arrays)
            os.replace(tmp, out)
            none = np.mean([c == 0 for _, c in scores])
            print(f"[{k}/{len(files)}] {f.parent.name}/{tone}: {len(rows)} completions, {100 * none:.1f}% without a "
                  f"lexicon term, {time.time() - t0:.0f} s", flush=True)
    print("done. Next: git add results/ and commit")


if __name__ == "__main__":
    main()
