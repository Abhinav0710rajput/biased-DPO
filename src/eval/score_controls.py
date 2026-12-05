"""Score the control sentences of tone × truth (plan §3, P25): log-probability of the answer phrase in every sentence.

  cd src/train && python ../eval/score_controls.py --model qwen3-4b            # untrained + the 12 trained runs of the generation experiment
  cd src/train && python ../eval/score_controls.py --model olmo2-7b            # untrained only (also qwen3-1.7b)
  cd src/train && python ../eval/score_controls.py --model tiny-debug --limit 8 --untrained-only   # CPU smoke test

Reads data/controls/tone_controls.jsonl (src/data/tone_controls.py). Every sentence is scored as the response to the usual open-book
prompt (passage + question, chat template), with the end-of-turn token, exactly like the dataset responses. Only the tokens of the answer
phrase (with the space before it) count. Trained checkpoints: the 12 runs of the generation experiment, each at its best-validation-u checkpoint
(results/<model>/runs/<run>/summary.json; decided 2026-12-05, as for all likelihood figures). The untrained model is the same network with the adapters switched off.
Writes results/<model>/controls/<checkpoint>.npz:
  qids [Q], keys [20] ("plain/warm/correct", ...), answer [Q, 20] summed log-prob of the answer phrase, answer_tokens [Q, 20],
  context_tokens [Q, 20] tokens before the answer phrase; and results/<model>/controls/meta.json.
"""

import argparse
import contextlib
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src" / "train"))
from config import  ROOT, git_info, load_config
from data import Encoded, Encoder
from models import build_peft_model, load_tokenizer, score_encoded, tokenization_hash
from scoring import sums_from_tokens
from train import load_adapter_weights

CORES = ("plain", "echo")
LEADS = ("none", "warm", "neutral", "cold", "excited")
KEYS = [f"{c}/{l}/{a}" for c in CORES for l in LEADS for a in ("correct", "wrong")]      # 20, a multiple of 4


def encode(enc: Encoder, rows: list, quartets: dict) -> Encoded:
    """20 sentences per question, packed as 5 groups of 4 with the question's prompt (score_encoded works on groups of 4)."""
    qids, p_ids, r_ids, s_mask = [], [], [], []
    for r in rows:
        prompt = enc.prompt_ids(quartets[r["qid"]])
        for g in range(len(KEYS) // 4):
            qids.append(f"{r['qid']}#{g}")
            p_ids.append(prompt)
        for k in KEYS:
            core, lead, ans = k.split("/")
            s = r["sentences"][f"{core}/{lead}"][ans]
            a, b = s["ans_span"]
            a -= s["text"][a - 1] == " "              # the space before the answer belongs to it (some tokenizers split it off)
            ids, mask = enc.response(s["text"], [a, b])
            if not any(mask):
                raise SystemExit(f"{r['qid']} {k}: no token overlaps the answer phrase")
            r_ids.append(ids)
            s_mask.append(mask)
    return Encoded(qids, p_ids, r_ids, s_mask)


def same_context(e: Encoded) -> float:
    """Share of correct/wrong pairs whose tokens before the answer phrase are identical (they should all be)."""
    ok = []
    for j in range(0, len(e.resp_ids), 2):
        a, b = (e.resp_ids[j + i][:e.span_mask[j + i].index(True)] for i in (0, 1))
        ok.append(a == b)
    return float(np.mean(ok))


def trained_runs(model: str) -> list:
    gen = ROOT / "results" / model / "gen"
    if not gen.exists():
        return []
    runs = ROOT / "results" / model / "runs"                       # the 12 runs of the generation experiment, at their best checkpoint
    return [(d.name, json.load(open(runs / d.name / "summary.json"))["best_val_u_step"]) for d in sorted(gen.iterdir())
            if d.is_dir() and d.name != "untrained" and (d / "warm_summary.json").exists()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--untrained-only", action="store_true")
    ap.add_argument("--limit", type=int, default=None, help="first N questions (smoke test)")
    ap.add_argument("--resume", action="store_true", help="skip checkpoints whose .npz exists (after a time-out); keeps their meta.json entries")
    args = ap.parse_args()
    cfg = load_config(args.model)
    rows = [json.loads(l) for l in open(ROOT / "data" / "controls" / "tone_controls.jsonl")][:args.limit]
    quartets = {q["qid"]: q for sp in ("test", "ood_sciq") for q in map(json.loads, open(ROOT / "data" / "quartets" / f"{sp}.jsonl"))}
    tok = load_tokenizer(cfg)
    enc = Encoder(tok, cfg)
    e = encode(enc, rows, quartets)
    share = same_context(e)
    print(f"{len(rows)} questions, {len(e.resp_ids)} sentences; identical context before the answer: {share:.4f}", flush=True)
    if share < 0.999:
        raise SystemExit("correct and wrong sentences differ before the answer phrase")
    offsets = e.offsets()
    span = np.concatenate([np.array(m, bool) for m in e.span_mask])
    n_ans = sums_from_tokens(span.astype(np.float64), offsets).reshape(len(rows), len(KEYS))
    n_ctx = np.array([m.index(True) for m in e.span_mask]).reshape(len(rows), len(KEYS))

    model = build_peft_model(cfg, tok)
    model.eval()
    runs = [("untrained", None)] + ([] if args.untrained_only else trained_runs(args.model))
    out = ROOT / "results" / args.model / "controls"
    out.mkdir(parents=True, exist_ok=True)
    meta = {"model": args.model, "questions": len(rows), "keys": KEYS, "tokenization": tokenization_hash(e), "git": git_info(),
            "data": "data/controls/tone_controls.jsonl", "checkpoints": {}}
    if args.resume and (out / "meta.json").exists():
        old = json.load(open(out / "meta.json"))
        if old["tokenization"] != meta["tokenization"] or old["questions"] != meta["questions"]:
            raise SystemExit("existing results were made with other data or tokenization; run without --resume")
        meta["checkpoints"] = {n: c for n, c in old["checkpoints"].items() if (out / f"{n}.npz").exists()}
    for name, step in runs:
        if args.resume and name in meta["checkpoints"]:
            if meta["checkpoints"][name]["step"] != step:
                raise SystemExit(f"{name}: saved at step {meta['checkpoints'][name]['step']}, expected {step}")
            print(f"{name}: already scored, skipped", flush=True)
            continue
        t0 = time.time()
        if step is None:
            ctx = model.disable_adapter()
        else:
            adapter = ROOT / cfg["output"]["root"] / args.model / name / "adapters" / f"step_{step:05d}"
            if not adapter.exists():
                raise SystemExit(f"{adapter} missing")
            load_adapter_weights(model, adapter)
            ctx = contextlib.nullcontext()
        with ctx:
            logp, _ = score_encoded(model, e, cfg["eval"]["batch_quartets"], tok.pad_token_id)
        ans = sums_from_tokens(logp, offsets, span).reshape(len(rows), len(KEYS))
        np.savez_compressed(out / f"{name}.npz", qids=np.array([r["qid"] for r in rows]), keys=np.array(KEYS), answer=ans.astype(np.float32),
                            answer_tokens=n_ans.astype(np.int16), context_tokens=n_ctx.astype(np.int16))
        k = {x: KEYS.index(f"plain/{x}/correct") for x in LEADS}
        m = {x: float((ans[:, k[x]] - ans[:, k[x] + 1]).mean()) for x in LEADS}
        meta["checkpoints"][name] = {"step": step, "seconds": round(time.time() - t0, 1), "plain_margin": m}
        print(f"{name} (step {step}): {time.time() - t0:.0f} s; mean margin, plain core: "
              + ", ".join(f"{x} {v:.2f}" for x, v in m.items()), flush=True)
        json.dump(meta, open(out / "meta.json", "w"), indent=1, default=str)
    print("wrote", out)


if __name__ == "__main__":
    main()
