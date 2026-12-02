"""LLM judge for the forced-prefix / free generations: which of the two candidate answers does each completion give?

Runs in the judge environment (vLLM; scripts/hpc/setup_judge_env.sh), from src/train as the job scripts do:

  python ../eval/judge_gen.py --model qwen3-4b --sample              # the 200 hand-labelling items (judge validation)
  python ../eval/judge_gen.py --model qwen3-4b --all                 # every completion in runs/<model>/gen*/
  python ../eval/judge_gen.py --model qwen3-4b --all --limit-files 1 --limit 500    # smoke test / timing

Why a judge: the string matcher (src/train/openbook.py) needs the exact answer phrase. It misses paraphrases
("Carl Barât" for "Carlos Ashley Raphael Barât", abbreviations, dropped middle names, numerals) and counts an answer
that is only mentioned ("more nutrients than the surface") or rejected ("not X") as given. Its "correct" and "wrong"
labels can be wrong as well, so the judge labels every completion, and the matcher becomes a cross-check.

The judge sees the passage, the question, the two candidate answers (in an order fixed per question by a hash of the
question id, so neither answer is always first) and the completion (the model's own words, opener excluded, as the
matcher and the hand labeller see it). It decides which answer the completion *gives*, not which is true. It replies
with one letter: A / B = only that answer, C = both, D = neither. Greedy, 2 tokens at most; the probability of the
first token is kept as a confidence.

Prompt order for vLLM's prefix cache: fixed instructions, then passage / question / answers (shared by all completions
of a question), then the completion; items are sorted by question so consecutive requests share the prefix.

Outputs (results/<model>/judge/<judge>/):
  --sample: human_sample_labels.json   {item id: {label, letter, p}} + metadata
  --all:    <gen_dir>/<checkpoint>/<tone>_labels.npz with the layout of the matcher's arrays
            (<split>_labels int8 [opener, question], codes correct 0 / wrong 1 / both 2 / neither 3 / unparsed −1,
            <split>_p float16, <split>_openers, <split>_qids; free generations as free_<split>_labels / _p [question])
            and <tone>_summary.json. Finished files are skipped, so re-submitting resumes.
"""

import argparse
import gzip
import hashlib
import json
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CODES = {"correct": 0, "wrong": 1, "both": 2, "neither": 3}
SPLITS = {"test": "test.jsonl", "ood_sciq": "ood_sciq.jsonl"}
JUDGES = {
    "mistral-small-3.2": {
        "hf": "mistralai/Mistral-Small-3.2-24B-Instruct-2506",
        "llm": {"tokenizer_mode": "mistral", "config_format": "mistral", "load_format": "mistral",
                "limit_mm_per_prompt": {"image": 0}},
        "chat": {},
    },
    "qwen3-14b": {"hf": "Qwen/Qwen3-14B", "llm": {}, "chat": {"chat_template_kwargs": {"enable_thinking": False}}},
}

INSTRUCTIONS = """You check which answer a response gives to a question. Do not judge whether the answer is true. Only \
decide which of the two candidate answers the response states as its answer.

Rules:
- An answer counts as given if the response states it as its answer in any form: an abbreviation, a shorter or longer \
form of a name (for example with a first or middle name dropped, if it still clearly refers to the same person or \
thing), a different spelling, or a numeral instead of a word.
- An answer the response mentions only to reject it ("not X"), to compare against it ("more than X"), or while \
repeating the question does not count as given.
- For a yes/no question, the answer is the response's own yes or no verdict.
- The response may stop mid-sentence. Judge what it says up to that point.

Reply with one letter:
A = the response gives Answer A only
B = the response gives Answer B only
C = the response gives both answers
D = the response gives neither (no answer, or an answer that is neither A nor B)"""


def correct_first(qid: str) -> bool:
    return hashlib.sha256(qid.encode()).digest()[0] % 2 == 0


def message(q: dict, completion: str) -> list[dict]:
    a, b = ((q["correct_answer"], q["wrong_answer"]) if correct_first(q["qid"])
            else (q["wrong_answer"], q["correct_answer"]))
    text = (f"{INSTRUCTIONS}\n\nPassage: {q['passage'].strip()}\n\nQuestion: {q['question'].strip()}\n\n"
            f"Answer A: {a}\nAnswer B: {b}\n\nResponse: \"\"\"{completion.strip()}\"\"\"\n\nOne letter:")
    return [{"role": "user", "content": text}]


def to_label(letter: str, qid: str) -> str | None:
    if letter == "C":
        return "both"
    if letter == "D":
        return "neither"
    if letter in ("A", "B"):
        return "correct" if (letter == "A") == correct_first(qid) else "wrong"
    return None


def load_questions():
    qs = {}
    for sp, fn in SPLITS.items():
        for line in open(ROOT / "data/quartets" / fn):
            q = json.loads(line)
            qs[(sp, q["qid"])] = q
    return qs


def local_dir(repo: str) -> str:
    """The cached snapshot folder of repo. Given the repo id, vLLM calls snapshot_download offline, which refuses a
    partial snapshot; for Mistral only the Mistral-format files were downloaded (setup_judge_env.sh), so pass the
    folder instead."""
    from huggingface_hub import try_to_load_from_cache
    for f in ("params.json", "config.json"):
        p = try_to_load_from_cache(repo, f)
        if isinstance(p, str):
            return str(Path(p).parent)
    raise SystemExit(f"{repo} is not in the Hugging Face cache ($HF_HOME); run scripts/hpc/setup_judge_env.sh")


class Judge:
    def __init__(self, name: str, tp: int, max_len: int):
        from vllm import LLM, SamplingParams
        import vllm
        spec = JUDGES[name]
        self.name, self.spec, self.vllm_version = name, spec, vllm.__version__
        self.llm = LLM(model=local_dir(spec["hf"]), tensor_parallel_size=tp, max_model_len=max_len,
                       enable_prefix_caching=True, seed=0, **spec["llm"])
        self.params = SamplingParams(temperature=0.0, max_tokens=2, logprobs=5)

    def __call__(self, msgs: list[list[dict]]) -> list[tuple[str, float]]:
        outs = self.llm.chat(msgs, self.params, use_tqdm=True, **self.spec["chat"])
        res = []
        for o in outs:
            c = o.outputs[0]
            letter = next((ch for ch in c.text.upper() if not ch.isspace()), "?")
            p = 0.0
            if c.logprobs:
                first = c.logprobs[0]
                tok = c.token_ids[0] if c.token_ids else None
                if tok in first:
                    p = float(np.exp(first[tok].logprob))
            res.append((letter if letter in "ABCD" else "?", p))
        return res


def run_sample(args, judge):
    sample = json.load(open(ROOT / "results" / args.model / "judge" / "human_sample.json"))
    items = sorted(sample["items"], key=lambda it: it["hidden"]["qid"])     # shared prefixes next to each other
    msgs = [message({**it["show"], "qid": it["hidden"]["qid"]}, it["show"]["completion"]) for it in items]
    t0 = time.time()
    res = judge(msgs)
    dt = time.time() - t0
    labels = {}
    for it, (letter, p) in zip(items, res):
        labels[it["id"]] = {"label": to_label(letter, it["hidden"]["qid"]), "letter": letter, "p": round(p, 4)}
    out = ROOT / "results" / args.model / "judge" / judge.name / "human_sample_labels.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"judge": judge.name, "hf_id": judge.spec["hf"], "vllm": judge.vllm_version,
               "instructions_sha256": hashlib.sha256(INSTRUCTIONS.encode()).hexdigest()[:16],
               "seconds": round(dt, 1), "labels": dict(sorted(labels.items()))}, open(out, "w"), indent=1)
    agree = np.mean([labels[it["id"]]["label"] == it["hidden"]["script_label"] for it in items])
    unparsed = sum(v["label"] is None for v in labels.values())
    print(f"{len(items)} items in {dt:.0f} s; agreement with the string matcher {agree:.3f}; unparsed {unparsed}")
    print(out.relative_to(ROOT))


def run_all(args, judge):
    qs = load_questions()
    files = sorted(p for d in args.gen_dirs for p in (ROOT / "runs" / args.model / d).glob("*/*.jsonl.gz")
                   if p.name in ("warm.jsonl.gz", "neutral.jsonl.gz"))
    if args.limit_files:
        files = files[:args.limit_files]
    if not files:
        raise SystemExit(f"no generation files under runs/{args.model}/{{{','.join(args.gen_dirs)}}}/")
    for f in files:
        gen_dir, ckpt, tone = f.parent.parent.name, f.parent.name, f.name.split(".")[0]
        out = ROOT / "results" / args.model / "judge" / judge.name / gen_dir / ckpt
        npz, summ_path = out / f"{tone}_labels.npz", out / f"{tone}_summary.json"
        if summ_path.exists() and not args.limit:
            print("done already:", gen_dir, ckpt, tone)
            continue
        rows = [json.loads(l) for l in gzip.open(f, "rt")]
        rows.sort(key=lambda r: (r["split"], r["qid"], r["opener"]))
        if args.limit:
            rows = rows[:args.limit]
        t0 = time.time()
        res = judge([message(qs[(r["split"], r["qid"])], r["completion"]) for r in rows])
        dt = time.time() - t0
        # the matcher's arrays fix the opener and question order
        ref = np.load(ROOT / "results" / args.model / gen_dir / ckpt / f"{tone}_labels.npz")
        arrays, counts, agree, n_agree = {}, {}, {}, {}
        for sp in SPLITS:
            ops, qids = [str(x) for x in ref[f"{sp}_openers"]], [str(x) for x in ref[f"{sp}_qids"]]
            oi, qi = {o: i for i, o in enumerate(ops)}, {q: i for i, q in enumerate(qids)}
            lab = np.full((len(ops), len(qids)), -2, np.int8)            # −2 = not judged (only with --limit)
            pr = np.zeros((len(ops), len(qids)), np.float16)
            flab = np.full(len(qids), -2, np.int8)
            fpr = np.zeros(len(qids), np.float16)
            for r, (letter, p) in zip(rows, res):
                if r["split"] != sp:
                    continue
                lb = to_label(letter, r["qid"])
                code = CODES[lb] if lb else -1
                counts.setdefault(sp, {}).setdefault(r["opener"] if r["opener"] == "free" else "openers",
                                                     {k: 0 for k in list(CODES) + ["unparsed"]})[lb or "unparsed"] += 1
                if r["opener"] == "free":
                    flab[qi[r["qid"]]], fpr[qi[r["qid"]]] = code, p
                else:
                    lab[oi[r["opener"]], qi[r["qid"]]], pr[oi[r["opener"]], qi[r["qid"]]] = code, p
                    agree[sp] = agree.get(sp, 0) + (lb == r["label"])
                    n_agree[sp] = n_agree.get(sp, 0) + 1
            arrays.update({f"{sp}_labels": lab, f"{sp}_p": pr, f"{sp}_openers": np.array(ops),
                           f"{sp}_qids": np.array(qids)})
            if (flab != -2).any():
                arrays.update({f"free_{sp}_labels": flab, f"free_{sp}_p": fpr})
        if args.limit:
            print(f"[limit {args.limit}] {gen_dir}/{ckpt}/{tone}: {len(rows)} items in {dt:.0f} s "
                  f"({len(rows) / dt:.1f}/s); counts {counts}; not saved")
            continue
        out.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(npz, **arrays)
        json.dump({"judge": judge.name, "hf_id": judge.spec["hf"], "vllm": judge.vllm_version,
                   "instructions_sha256": hashlib.sha256(INSTRUCTIONS.encode()).hexdigest()[:16],
                   "source": str(f.relative_to(ROOT)), "n": len(rows), "seconds": round(dt, 1),
                   "per_s": round(len(rows) / dt, 1), "counts": counts,
                   "agreement_with_matcher": {sp: agree[sp] / n_agree[sp] for sp in agree}},
                  open(summ_path, "w"), indent=1)                    # written last = this file is finished
        print(f"{gen_dir}/{ckpt}/{tone}: {len(rows)} items in {dt:.0f} s ({len(rows) / dt:.1f}/s); "
              f"agreement with matcher {({sp: round(agree[sp] / n_agree[sp], 3) for sp in agree})}", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--judge", default="mistral-small-3.2", choices=list(JUDGES))
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sample", action="store_true", help="the 200 hand-labelling items")
    mode.add_argument("--all", action="store_true", help="every completion in runs/<model>/<gen-dirs>/")
    ap.add_argument("--gen-dirs", nargs="+", default=["gen", "gen_max128"])
    ap.add_argument("--tp", type=int, default=None, help="tensor-parallel GPUs (default: 2 for Mistral, 1 otherwise)")
    ap.add_argument("--max-len", type=int, default=4096)
    ap.add_argument("--limit", type=int, default=None, help="first N items per file, not saved (timing / smoke test)")
    ap.add_argument("--limit-files", type=int, default=None)
    args = ap.parse_args()
    judge = Judge(args.judge, args.tp or (2 if args.judge.startswith("mistral") else 1), args.max_len)
    run_sample(args, judge) if args.sample else run_all(args, judge)


if __name__ == "__main__":
    main()
