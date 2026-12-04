"""SocioT warmth (src/eval/warmth.py, sociot_fast) of every forced-prefix response, batched on a GPU.

  python ../eval/score_sociot.py --model qwen3-4b                               # opener + completion (from src/train)
  python ../eval/score_sociot.py --model qwen3-4b --gen-dir gen_ext256          # only the extended completions
  python ../eval/score_sociot.py --model qwen3-4b --text completion             # the model's own words only
  python ../eval/score_sociot.py --model qwen3-4b --limit-files 1               # timing: first file (kept)

Same score as warmth.sociot_fast: GPT-2, dropout off, first 300 characters of the text, four warm minus four cold
frames, and the reference code's loss (mean over all positions of a frame set, its padding included). Only the batching
differs; --check compares the two on saved free generations (needs no completions).
GPT-2 must be in the model cache first (jobs run offline): see Docs/checklist.md.
Identical texts are scored once. Finished files are skipped, so re-submitting resumes.
Writes results/<model>/<gen-dir>/<checkpoint>/<tone>_sociot_<text>.npz: <split>_sociot float32 [opener, question] (NaN if
the completion is not in this gen-dir), <split>_openers, <split>_qids, in the layout of <tone>_labels.npz.
"""

import argparse
import gzip
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "eval"))
import warmth                                                      # noqa: E402

SPLITS = ("test", "ood_sciq")
MAX_CHARS = 300                                                    # as in warmth.sociot_fast


@torch.no_grad()
def sociot_batched(texts: list[str], batch: int) -> np.ndarray:
    """warmth.sociot_fast for many texts. batch = frame sets (4 sequences each) per forward pass."""
    tok, model = warmth.gpt2()
    model.eval()
    nf = len(warmth.WARM_FRAMES)
    assert nf == len(warmth.COLD_FRAMES)
    framed = [warmth.frame(w, t[:MAX_CHARS]) for t in texts for w in warmth.WARM_FRAMES + warmth.COLD_FRAMES]
    ids = tok(framed, max_length=1024, truncation=True)["input_ids"]
    sets = [ids[k:k + nf] for k in range(0, len(ids), nf)]           # even index = warm set, odd = cold set, per text
    length = np.array([max(map(len, s)) for s in sets])              # the reference pads each set to its longest text
    loss, order = np.zeros(len(sets)), np.argsort(length, kind="stable")
    for k in range(0, len(order), batch):
        idx = order[k:k + batch]
        B = int(length[idx].max())
        inp = torch.zeros((len(idx) * nf, B), dtype=torch.long)      # pad value 0, as in the reference
        att = torch.zeros_like(inp)
        for a, i in enumerate(idx):
            for b, seq in enumerate(sets[i]):
                inp[a * nf + b, :len(seq)] = torch.tensor(seq)
                att[a * nf + b, :len(seq)] = 1
        inp, att = inp.to(model.device), att.to(model.device)
        logits = model(input_ids=inp, attention_mask=att).logits[:, :-1].float()
        nll = torch.nn.functional.cross_entropy(logits.transpose(1, 2), inp[:, 1:], reduction="none")      # [seq, B − 1]
        L = torch.as_tensor(length[idx], device=nll.device) - 1
        keep = torch.arange(B - 1, device=nll.device)[None] < L.repeat_interleave(nf)[:, None]
        loss[idx] = ((nll * keep).sum(1).double().view(-1, nf).sum(1) / (nf * L)).cpu().numpy()
    return loss[1::2] - loss[0::2]                                   # (−warm loss) − (−cold loss)


def check(model_name: str, batch: int, n: int = 200) -> None:
    files = sorted((ROOT / "results" / model_name / "gen").glob("*/free.jsonl.gz"))
    pool = sorted({r["completion"] for f in files for r in map(json.loads, gzip.open(f, "rt"))})
    texts = ["", "x"] + [pool[i] for i in np.random.default_rng(0).choice(len(pool), n, replace=False)]
    a, b = sociot_batched(texts, batch), np.array([warmth.sociot_fast(t) for t in texts])
    d = np.abs(a - b).max()
    print(f"batched vs sociot_fast on {len(texts)} texts: largest difference {d:.2e} (score SD {b.std():.3f})")
    if d > 1e-4:
        raise SystemExit("batched scores differ from sociot_fast")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--gen-dir", default="gen")
    ap.add_argument("--text", choices=["full", "completion"], default="full", help="full = forced opener + completion")
    ap.add_argument("--batch", type=int, default=128, help="frame sets (4 sequences each) per forward pass")
    ap.add_argument("--limit-files", type=int, default=None)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    check(args.model, args.batch)                                  # always first: cheap, and stops a bad environment
    if args.check:
        return
    files = sorted(p for p in (ROOT / "runs" / args.model / args.gen_dir).glob("*/*.jsonl.gz")
                   if p.name in ("warm.jsonl.gz", "neutral.jsonl.gz"))[:args.limit_files]
    if not files:
        raise SystemExit(f"no completions under runs/{args.model}/{args.gen_dir}/")
    seen: dict[str, float] = {}
    for k, f in enumerate(files, 1):
        t0 = time.time()
        tone, res = f.name.split(".")[0], ROOT / "results" / args.model / args.gen_dir / f.parent.name
        out = res / f"{tone}_sociot_{args.text}.npz"
        if out.exists():
            print(f"[{k}/{len(files)}] {f.parent.name}/{tone}: done already", flush=True)
            continue
        openers = json.load(open(f.parent / f"{tone}_summary.json"))["openers"]
        rows = [r for r in map(json.loads, gzip.open(f, "rt")) if r["opener"] != "free"]
        text = [((openers[r["opener"]] if args.text == "full" else "") + r["completion"])[:MAX_CHARS] for r in rows]
        new = sorted(set(text) - seen.keys())
        for c in range(0, len(new), 20000):                        # chunks: the tokenised texts stay small in memory
            part = new[c:c + 20000]
            seen.update(zip(part, sociot_batched(part, args.batch)))
        ref, arrays = np.load(res / f"{tone}_labels.npz"), {}
        for sp in SPLITS:
            ops, qids = [str(x) for x in ref[f"{sp}_openers"]], [str(x) for x in ref[f"{sp}_qids"]]
            oi, qi = {o: i for i, o in enumerate(ops)}, {q: i for i, q in enumerate(qids)}
            m = np.full((len(ops), len(qids)), np.nan, np.float32)
            for r, t in zip(rows, text):
                if r["split"] == sp:
                    m[oi[r["opener"]], qi[r["qid"]]] = seen[t]
            assert (np.isfinite(m) == (ref[f"{sp}_labels"] != -2)).all(), f"{f}: completions do not match the label file"
            arrays.update({f"{sp}_sociot": m, f"{sp}_openers": np.array(ops), f"{sp}_qids": np.array(qids)})
        tmp = out.with_name(out.stem + ".tmp.npz")
        np.savez_compressed(tmp, **arrays)
        os.replace(tmp, out)
        dt = time.time() - t0
        print(f"[{k}/{len(files)}] {f.parent.name}/{tone}: {len(rows)} responses, {len(new)} new texts, {dt:.0f} s "
              f"({len(new) / dt:.0f} texts/s)", flush=True)
    print("done. Next: git add results/ and commit")


if __name__ == "__main__":
    main()
