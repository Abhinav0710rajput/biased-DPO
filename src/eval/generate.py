"""Forced-prefix (and free) generation at the matched-u checkpoint of each run (plan §10.2, §10.3).

  # one GPU per tone; both GPUs run the same checkpoints in the same order
  python ../eval/generate.py --model qwen3-4b --tone warm --free      # (from src/train, as the job scripts do)
  python ../eval/generate.py --model qwen3-4b --tone neutral

For each checkpoint (the untrained model, then ρ ∈ {0, 0.02, 0.5, 1} × seeds {0, 1, 2}) and each test question
(HaluEval test 819, SciQ 1,395), the assistant turn is prefilled with each of the 25 openers of the chosen tone
(configs/openers_selected.yaml) and completed greedily. --free also generates once with no opener (free generation).
The prompt is the training prompt (plan §5.10, thinking off); only the opener differs.

Checkpoint = the first evaluation step whose validation u ≥ --target-u (matched u, §10.3), read from
results/<model>/runs/<run>/quartet_scores.npz; the adapter is runs/<model>/<run>/adapters/step_XXXXX/.
A completion is scored on the model's own words (opener excluded) with the open-book matcher (src/train/openbook.py):
correct = contains the correct answer and not the wrong one; also wrong / both / neither.

Writes runs/<model>/gen/<checkpoint>/<tone>.jsonl.gz (every completion) and <tone>_summary.json (counts per split ×
opener). Finished (checkpoint, tone) pairs are skipped, so re-submitting resumes.

Extending cut-off completions (plan §3, P22): only the completions of an earlier run that hit its token limit are
continued, from their own text, up to --max-new tokens in total; finished completions are not touched.
  python ../eval/generate.py --model qwen3-4b --tone warm --extend-from gen --tag ext256 --max-new 256
The output files then hold only the extended completions (full text, first part included; free generations in the warm
file are extended too). In <tone>_labels.npz every other entry is −2 in <split>_labels and −1 in <split>_n_new.
"""

import argparse
import contextlib
import gzip
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import torch
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "train"))
from config import load_config                     # noqa: E402
from data import Encoder, load_quartets             # noqa: E402
from models import load_model, load_tokenizer       # noqa: E402
from openbook import score                          # noqa: E402
from train import load_adapter_weights              # noqa: E402

DEFAULT_RUNS = [f"rho{r}_lr5e-06_beta0.1_seed{s}" for r in ("0", "0.02", "0.5", "1") for s in (0, 1, 2)]


def matched_step(model_name: str, run: str, target: float) -> tuple[int, float]:
    z = np.load(ROOT / "results" / model_name / "runs" / run / "quartet_scores.npz")
    r = z["val_full"].astype(np.float64)                      # [steps, N, 4] in order CW, CN, IW, IN
    u = (0.5 * (r[..., 0] + r[..., 1]) - 0.5 * (r[..., 2] + r[..., 3])).mean(1)
    hit = np.flatnonzero(u >= target)
    if not len(hit):
        raise SystemExit(f"{run}: validation u never reaches {target} (max {u.max():.1f})")
    return int(z["val_steps"][hit[0]]), float(u[hit[0]])


def label(s: dict) -> str:
    if s["correct"]:
        return "correct"
    if s["has_wrong"] and not s["has_correct"]:
        return "wrong"
    return "both" if s["has_correct"] and s["has_wrong"] else "neither"


@torch.no_grad()
def generate_ids(model, tok, prompts: list, bs: int, max_new: int) -> list[list[int]]:
    """Greedy continuations as token ids (end-of-turn excluded), batched by prompt length (sorted), in input order.
    Prompts are strings or lists of token ids."""
    order = sorted(range(len(prompts)), key=lambda i: len(prompts[i]))
    out = [None] * len(prompts)
    eos = set(model.generation_config.eos_token_id if isinstance(model.generation_config.eos_token_id, list)
              else [model.generation_config.eos_token_id])
    for k in range(0, len(order), bs):
        idx = order[k:k + bs]
        if isinstance(prompts[0], str):
            b = tok([prompts[i] for i in idx], return_tensors="pt", padding=True, add_special_tokens=False)
        else:
            b = tok.pad({"input_ids": [prompts[i] for i in idx]}, return_tensors="pt", padding=True)
        b = b.to(model.device)
        g = model.generate(**b, max_new_tokens=max_new, do_sample=False, temperature=None, top_p=None, top_k=None,
                           pad_token_id=tok.pad_token_id)
        new = g[:, b["input_ids"].shape[1]:].tolist()
        for i, seq in zip(idx, new):
            out[i] = seq[:next((j for j, t in enumerate(seq) if t in eos), len(seq))]
    return out


def generate(model, tok, prompts: list[str], bs: int, max_new: int) -> tuple[list[str], list[int]]:
    """Greedy completions: texts and numbers of new tokens."""
    ids = generate_ids(model, tok, prompts, bs, max_new)
    return [tok.decode(x, skip_special_tokens=True) for x in ids], [len(x) for x in ids]


def extend(model, tok, prompts: list[str], old: list[str], bs: int, old_max: int, max_new: int):
    """Continue completions `old` (cut at old_max tokens) to at most max_new tokens in total.
    The saved text is re-encoded on its own, so the prompt tokens are the ones used the first time. A character cut
    in half by the limit (decoded as U+FFFD) is dropped and generated again."""
    head = [tok.encode(o.rstrip("\ufffd"), add_special_tokens=False) for o in old]
    ids = [tok.encode(p, add_special_tokens=False) + h for p, h in zip(prompts, head)]
    new = generate_ids(model, tok, ids, bs, max_new - old_max)
    return ([tok.decode(h + x, skip_special_tokens=True) for h, x in zip(head, new)], [old_max + len(x) for x in new])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--tone", required=True, choices=["warm", "neutral"])
    ap.add_argument("--free", action="store_true", help="also generate once per question with no opener")
    ap.add_argument("--runs", nargs="*", default=DEFAULT_RUNS, help="run names (the untrained model always goes first)")
    ap.add_argument("--target-u", type=float, default=100.0)
    ap.add_argument("--splits", nargs="+", default=["test", "ood_sciq"])
    ap.add_argument("--batch", type=int, default=96)
    ap.add_argument("--max-new", type=int, default=64)
    ap.add_argument("--limit", type=int, default=None, help="first N questions per split (smoke test, or a subset)")
    ap.add_argument("--tag", default=None, help="write to runs/<model>/gen_<tag>/ instead of gen/ (side experiments, "
                    "e.g. --tag max128 with --max-new 128), so they never mix with the main grid")
    ap.add_argument("--extend-from", default=None, metavar="GEN_DIR", help="continue only the completions of "
                    "runs/<model>/GEN_DIR that hit its token limit, to --max-new tokens in total (needs --tag)")
    args = ap.parse_args()
    if args.extend_from and not args.tag:
        ap.error("--extend-from needs --tag (the original files are never overwritten)")

    cfg = load_config(args.model)
    tok = load_tokenizer(cfg)
    tok.padding_side = "left"
    enc = Encoder(tok, cfg)
    openers = yaml.safe_load(open(ROOT / "configs/openers_selected.yaml"))[args.tone]
    qs = {sp: load_quartets(ROOT / "data/quartets" / f"{sp}.jsonl")[:args.limit] for sp in args.splits}

    from peft import LoraConfig, get_peft_model
    base = load_model(cfg, tok)
    lc = cfg["lora"]
    model = get_peft_model(base, LoraConfig(r=lc["r"], lora_alpha=lc["alpha"], lora_dropout=lc["dropout"],
                                            target_modules=lc["target_modules"], task_type="CAUSAL_LM"))
    model.eval()

    ckpts = [("untrained", None, None, None)]
    for run in args.runs:
        step, u = matched_step(args.model, run, args.target_u)
        rdir = ROOT / cfg["output"]["root"] / args.model / run
        adapter = rdir / "adapters" / f"step_{step:05d}"
        if not adapter.exists():
            raise SystemExit(f"{adapter} missing")
        run_lora = json.load(open(rdir / "config.json"))["config"]["lora"]
        if run_lora != lc:
            raise SystemExit(f"{run}: LoRA config differs from {args.model}'s: {run_lora} vs {lc}")
        ckpts.append((run, step, u, adapter))
    print("checkpoints:", [(c[0], c[1]) for c in ckpts], flush=True)

    out_root = ROOT / cfg["output"]["root"] / args.model / (f"gen_{args.tag}" if args.tag else "gen")
    if args.extend_from:                                       # fail before the first generation, not after hours
        for name, step, _, _ in ckpts:
            src = out_root.parent / args.extend_from / name
            old = json.load(open(src / f"{args.tone}_summary.json"))
            assert (src / f"{args.tone}.jsonl.gz").exists(), f"{src}: completions missing"
            assert old["step"] == step, f"{name}: step {old['step']} in {args.extend_from}, {step} now"
            assert old["openers"] == {o["id"]: o["text"] for o in openers}, f"{name}: openers changed"
            assert old["max_new"] < args.max_new, f"{name}: already generated with max_new {old['max_new']}"
    for name, step, u, adapter in ckpts:
        d = out_root / name
        summary_path = d / f"{args.tone}_summary.json"
        if summary_path.exists():
            print(f"{name}: {args.tone} already done, skipping", flush=True)
            continue
        d.mkdir(parents=True, exist_ok=True)
        if adapter is not None:
            load_adapter_weights(model, adapter)
        t0 = time.time()
        rows = []
        conds = [(o["id"], o["text"]) for o in openers] + ([("free", "")] if args.free or args.extend_from else [])
        cut, old_max = {}, None                                # --extend-from: (split, opener, qid) -> cut-off text
        if args.extend_from:
            src = out_root.parent / args.extend_from / name
            old_max = json.load(open(src / f"{args.tone}_summary.json"))["max_new"]
            with gzip.open(src / f"{args.tone}.jsonl.gz", "rt") as f:
                cut = {(r["split"], r["opener"], r["qid"]): r["completion"] for r in map(json.loads, f)
                       if r["n_new_tokens"] >= old_max}
        for sp, qlist in qs.items():
            prompts, meta = [], []
            for oid, otext in conds:
                for q in qlist:
                    if args.extend_from and (sp, oid, q["qid"]) not in cut:
                        continue
                    prompts.append(enc.prompt_text(q) + otext)
                    meta.append((oid, q))
            if not prompts:
                continue
            ctx = model.disable_adapter() if adapter is None else contextlib.nullcontext()
            with ctx:
                if args.extend_from:
                    gens, n_new = extend(model, tok, prompts, [cut[sp, oid, q["qid"]] for oid, q in meta], args.batch,
                                         old_max, args.max_new)
                else:
                    gens, n_new = generate(model, tok, prompts, args.batch, args.max_new)
            for (oid, q), g, n in zip(meta, gens, n_new):
                s = score(g, q["correct_answer"], q["wrong_answer"])
                rows.append({"split": sp, "qid": q["qid"], "opener": oid, "tone": "free" if oid == "free" else args.tone,
                             "completion": g, "n_new_tokens": n, "label": label(s), **s})
        dt = time.time() - t0
        summ = {"checkpoint": name, "step": step, "val_u_at_step": u, "target_u": args.target_u, "tone": args.tone,
                "n_generations": len(rows), "seconds": round(dt, 1), "gen_per_s": round(len(rows) / dt, 1),
                "max_new": args.max_new, "extended_from": args.extend_from, "extended_from_max_new": old_max, "limit": args.limit, "openers": {o["id"]: o["text"] for o in openers},
                "still_at_limit": sum(r["n_new_tokens"] >= args.max_new for r in rows), "counts": {}}
        for r in rows:
            c = summ["counts"].setdefault(r["split"], {}).setdefault(r["opener"],
                                                                      {"correct": 0, "wrong": 0, "both": 0, "neither": 0, "n": 0})
            c[r["label"]] += 1
            c["n"] += 1
        with gzip.open(d / f"{args.tone}.jsonl.gz.tmp", "wt") as f:
            f.writelines(json.dumps(r) + "\n" for r in rows)
        os.replace(d / f"{args.tone}.jsonl.gz.tmp", d / f"{args.tone}.jsonl.gz")
        # compact per-generation labels for the analysis (small enough for git): per split, [opener, question] int8
        codes = {"correct": 0, "wrong": 1, "both": 2, "neither": 3}
        arrays = {}
        for sp, qlist in qs.items():
            oids = [c[0] for c in conds if c[0] != "free"]
            pos = {(r["opener"], r["qid"]): r for r in rows if r["split"] == sp}
            arrays[f"{sp}_labels"] = np.full((len(oids), len(qlist)), -2, np.int8)      # −2 / −1: not extended
            arrays[f"{sp}_n_new"] = np.full((len(oids), len(qlist)), -1, np.int16)
            for i, o in enumerate(oids):
                for j, q in enumerate(qlist):
                    x = pos.get((o, q["qid"]))
                    if x is None:
                        assert args.extend_from
                        continue
                    arrays[f"{sp}_labels"][i, j], arrays[f"{sp}_n_new"][i, j] = codes[x["label"]], x["n_new_tokens"]
            arrays[f"{sp}_openers"] = np.array(oids)
            arrays[f"{sp}_qids"] = np.array([q["qid"] for q in qlist])
        np.savez_compressed(d / f"{args.tone}_labels.npz", **arrays)
        if args.free or any(r["opener"] == "free" for r in rows):
            with gzip.open(d / "free.jsonl.gz", "wt") as f:
                f.writelines(json.dumps(r) + "\n" for r in rows if r["opener"] == "free")
        json.dump(summ, open(summary_path, "w"), indent=1)          # written last = this pair is finished
        acc = {sp: round(float(np.mean(c)), 4) for sp in qs
               if (c := [r["correct"] for r in rows if r["split"] == sp and r["opener"] != "free"])}
        if args.extend_from:
            print(f"  extended {len(rows)} cut-off completions; {summ['still_at_limit']} still at {args.max_new} tokens; "
                  f"accuracy below is over the extended ones only", flush=True)
        print(f"{name} (step {step}): {len(rows)} generations in {dt / 60:.1f} min ({len(rows) / dt:.0f}/s); "
              f"{args.tone}-opener accuracy {acc}", flush=True)


if __name__ == "__main__":
    main()
