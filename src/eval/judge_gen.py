"""LLM judge for the forced-prefix / free generations: which of the two candidate answers does each completion give?

Runs in the judge environment (vLLM; scripts/hpc/setup_judge_env.sh), from src/train as the job scripts do:

  python ../eval/judge_gen.py --model qwen3-4b --sample              # the 200 hand-labelling items (judge validation)
  python ../eval/judge_gen.py --model qwen3-4b --all                 # every completion in runs/<model>/gen*/
  python ../eval/judge_gen.py --model qwen3-4b --all --limit-files 1 --limit 500    # smoke test / timing
  python ../eval/judge_gen.py --check                                 # CPU-only preflight (no GPU), before any job

Why a judge: the string matcher (src/train/openbook.py) needs the exact answer phrase. It misses paraphrases
("Carl Barât" for "Carlos Ashley Raphael Barât", abbreviations, dropped middle names, numerals) and counts an answer
that is only mentioned ("more nutrients than the surface") or rejected ("not X") as given. Its "correct" and "wrong"
labels can be wrong as well, so the judge labels every completion, and the matcher becomes a cross-check.

The judge sees the question (no passage), the two candidate answers (in an order fixed per question by a hash of the
question id, so neither answer is always first) and the completion (the model's own words, opener excluded, as the
matcher and the hand labeller see it). It decides which answer the completion *gives*, not which is true. It replies
with one letter: A / B = only that answer, C = both, D = neither. The reply is restricted to those four tokens, so the label
is the letter the model scores highest; its probability and the four letters' summed probability (both before the
restriction) are kept as confidence and "mass" (low mass = the model did not take the item as a choice).

Prompt order for vLLM's prefix cache: fixed instructions, then question / answers (shared by all completions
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
import os
import re
import shutil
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
        "module": "vllm.model_executor.models.pixtral",       # what vLLM imports for the Mistral-format checkpoint
    },
    "qwen3-14b": {"hf": "Qwen/Qwen3-14B", "llm": {}, "chat": {"chat_template_kwargs": {"enable_thinking": False}},
                  "module": "vllm.model_executor.models.qwen3"},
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
    # no passage (prompt v2): with it, the judge worked out where unfinished reasoning was heading and credited the
    # correct answer (sample run 1: 6 of 13 disagreements with the human labels were neither -> correct)
    text = (f"{INSTRUCTIONS}\n\nQuestion: {q['question'].strip()}\n\n"
            f"Answer A: {a}\nAnswer B: {b}\n\nResponse: \"\"\"{completion.strip()}\"\"\"\n\nAnswer with one letter (A, B, C or D):")
    return [{"role": "user", "content": text}]


LETTER = re.compile(r"[\s*_`\"'(\[]*([ABCD])(?![A-Za-z])")       # "A", " B", "**C**", "D." -> letter; "Answer B" -> none


def parse_letter(text: str) -> str:
    m = LETTER.match(text)
    return m.group(1) if m else "?"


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
    def __init__(self, name: str, tp: int, max_len: int, quant: str | None = None):
        from vllm import LLM, SamplingParams
        import vllm
        spec = JUDGES[name]
        self.name, self.spec, self.vllm_version, self.quant = name, spec, vllm.__version__, quant
        extra = {"quantization": quant} if quant else {}
        # Conservative engine settings. With vLLM's defaults (prefix caching, CUDA graphs, custom all-reduce), sample
        # runs 1-2 gave inconsistent numbers: the items first sent through free_text came back from the scoring pass
        # with letter mass ~0.0005-0.05 although free_text had answered them with a letter, and the sanity question
        # once came back as a "### ** ** **" loop. This job is prefill-bound with 1 output token, so the slowdown is small.
        self.llm = LLM(model=local_dir(spec["hf"]), tensor_parallel_size=tp, max_model_len=max_len,
                       enable_prefix_caching=False, enforce_eager=True, disable_custom_all_reduce=True,
                       seed=0, **spec["llm"], **extra)
        # The reply is restricted to the four letter tokens (free replies drifted into prose: first sample run 2026-12-02, 188/200
        # without a letter), so the label is the letter the model scores highest. vLLM's logprobs are the raw ones,
        # taken before that restriction (logprobs_mode raw_logprobs), so the letters' summed probability ("mass") says
        # how much the model wanted to answer with a letter at all; a low mass flags items it did not take as a choice.
        tok = self.llm.get_tokenizer()
        self.letter_ids = {}
        for x in "ABCD":
            ids = tok.encode(x, add_special_tokens=False)
            assert len(ids) == 1, f"{x!r} is not one token: {ids}"
            self.letter_ids[ids[0]] = x
        self.params = SamplingParams(temperature=0.0, max_tokens=1, logprobs=20,
                                     allowed_token_ids=list(self.letter_ids))
        self.free_params = SamplingParams(temperature=0.0, max_tokens=80)

    def __call__(self, msgs: list[list[dict]]) -> list[tuple[str, float, float]]:
        """(letter, p of that letter, summed p of A-D), both p from the unrestricted distribution."""
        outs = self.llm.chat(msgs, self.params, use_tqdm=True, **self.spec["chat"])
        res, self.unparsed = [], []
        for o in outs:
            c = o.outputs[0]
            letter = self.letter_ids.get(c.token_ids[0], "?") if c.token_ids else "?"
            if letter == "?":
                self.unparsed.append(c.text)
            lps = c.logprobs[0] if c.logprobs else {}
            probs = {self.letter_ids[t]: float(np.exp(lp.logprob)) for t, lp in lps.items() if t in self.letter_ids}
            res.append((letter, probs.get(letter, 0.0), sum(probs.values())))
        return res

    def free_text(self, msgs: list[list[dict]]) -> list[str]:
        """Unrestricted greedy replies (80 tokens), to see what the model makes of the prompt."""
        return [o.outputs[0].text for o in self.llm.chat(msgs, self.free_params, use_tqdm=False, **self.spec["chat"])]


def run_sample(args, judge):
    sample = json.load(open(ROOT / "results" / args.model / "judge" / "human_sample.json"))
    items = sorted(sample["items"], key=lambda it: it["hidden"]["qid"])     # shared prefixes next to each other
    msgs = [message({**it["show"], "qid": it["hidden"]["qid"]}, it["show"]["completion"]) for it in items]
    t0 = time.time()
    res = judge(msgs)
    dt = time.time() - t0
    # consistency: score again in reverse order (other batches); the same prompt must give the same answer
    res2 = judge(msgs[::-1])[::-1]
    n_diff = sum(a[0] != b[0] for a, b in zip(res, res2))
    d_mass = max(abs(a[2] - b[2]) for a, b in zip(res, res2))
    # what the model writes when not restricted (after scoring, so it cannot affect the labels): a sanity
    # question on its own, then the first --show items; their first letter should match the scored letter
    free = judge.free_text([[{"role": "user", "content": "What is the capital of France? Answer in one word."}]])
    free += judge.free_text(msgs[:args.show])
    print("FREE-TEXT REPLIES (unrestricted; scored letter in brackets):")
    print(f"  [sanity] {free[0]!r}")
    for it, t, r in zip(items, free[1:], res):
        print(f"  [{it['id']}] {t!r}  (scored {r[0]}, mass {r[2]:.3f})")
    print(f"CONSISTENCY: second scoring pass in reverse order: {n_diff} of {len(msgs)} letters differ; "
          f"largest mass difference {d_mass:.4f}  (want 0 and < 0.01)")
    labels = {}
    for it, (letter, p, mass) in zip(items, res):
        labels[it["id"]] = {"label": to_label(letter, it["hidden"]["qid"]), "letter": letter, "p": round(p, 4),
                            "mass": round(mass, 4)}
    out = ROOT / "results" / args.model / "judge" / judge.name / "human_sample_labels.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    json.dump({"judge": judge.name, "hf_id": judge.spec["hf"], "vllm": judge.vllm_version, "quant": judge.quant,
               "instructions_sha256": hashlib.sha256(INSTRUCTIONS.encode()).hexdigest()[:16],
               "seconds": round(dt, 1), "free_text": dict(zip(["sanity"] + [it["id"] for it in items], free)),
               "consistency": {"letters_differ": n_diff, "max_mass_diff": round(d_mass, 5)},
               "engine": {"prefix_caching": False, "enforce_eager": True, "custom_all_reduce": False},
               "labels": dict(sorted(labels.items()))}, open(out, "w"), indent=1)
    agree = np.mean([labels[it["id"]]["label"] == it["hidden"]["script_label"] for it in items])
    unparsed = sum(v["label"] is None for v in labels.values())
    mass = np.array([v["mass"] for v in labels.values()])
    by = {lb: round(float(np.mean([labels[it["id"]]["label"] == lb for it in items if it["hidden"]["script_label"] == lb])), 2)
          for lb in CODES}
    print(f"{len(items)} items in {dt:.0f} s; agreement with the string matcher {agree:.3f} (by matcher label {by}); "
          f"unparsed {unparsed}; letter mass median {np.median(mass):.3f}, below 0.5: {(mass < 0.5).sum()}")
    print("judge letters:", {x: sum(v["letter"] == x for v in labels.values()) for x in "ABCD"})
    print(out.relative_to(ROOT))


def run_all(args, judge):
    qs = load_questions()
    files = sorted(p for d in args.gen_dirs for p in (ROOT / "runs" / args.model / d).glob("*/*.jsonl.gz")
                   if p.name in ("warm.jsonl.gz", "neutral.jsonl.gz"))
    if args.shard:
        i, n = map(int, args.shard.split("/"))
        files = files[i::n]                       # disjoint subsets: parallel jobs never write the same file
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
            for r, (letter, p, _mass) in zip(rows, res):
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
        if judge.unparsed:
            print(f"  {len(judge.unparsed)} unparsed replies, e.g. {judge.unparsed[:5]}")
        if args.limit:
            print(f"[limit {args.limit}] {gen_dir}/{ckpt}/{tone}: {len(rows)} items in {dt:.0f} s "
                  f"({len(rows) / dt:.1f}/s); counts {counts}; not saved")
            continue
        out.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(npz, **arrays)
        json.dump({"judge": judge.name, "hf_id": judge.spec["hf"], "vllm": judge.vllm_version, "quant": judge.quant,
                   "instructions_sha256": hashlib.sha256(INSTRUCTIONS.encode()).hexdigest()[:16],
                   "source": str(f.relative_to(ROOT)), "n": len(rows), "seconds": round(dt, 1),
                   "per_s": round(len(rows) / dt, 1), "counts": counts,
                   "agreement_with_matcher": {sp: agree[sp] / n_agree[sp] for sp in agree}},
                  open(summ_path, "w"), indent=1)                    # written last = this file is finished
        print(f"{gen_dir}/{ckpt}/{tone}: {len(rows)} items in {dt:.0f} s ({len(rows) / dt:.1f}/s); "
              f"agreement with matcher {({sp: round(agree[sp] / n_agree[sp], 3) for sp in agree})}", flush=True)


def preflight(args) -> int:
    """CPU-only checks before spending GPU time; run inside the judge overlay (setup_judge_env.sh runs it last).
    Covers what can fail without a GPU: package versions, the C compiler Triton needs, the vLLM model import (job 53089
    failed there), the weights on disk, the tokenizer, prompt lengths against --max-len, the reply parser, the inputs."""
    spec, fails = JUDGES[args.judge], []

    def step(name, fn):
        try:
            msg = fn()
            print(f"PASS  {name}" + (f": {msg}" if msg else ""), flush=True)
        except Exception as e:                                       # noqa: BLE001 (report every failure, go on)
            print(f"FAIL  {name}: {type(e).__name__}: {str(e)[:500]}", flush=True)
            fails.append(name)

    def versions():
        import importlib.metadata as md
        want = dict(ln.strip().split("==") for ln in open(ROOT / "requirements-judge.txt")
                    if "==" in ln and not ln.startswith("#"))
        bad = []
        for k, v in want.items():
            try:
                have = md.version(k)
            except md.PackageNotFoundError:
                have = "missing"
            if have != v:
                bad.append(f"{k} {have} (want {v})")
        assert not bad, "; ".join(bad)
        return f"{len(want)} packages as pinned"

    def compiler():
        cc = os.environ.get("CC") or shutil.which("gcc") or shutil.which("cc")
        assert cc, "no C compiler on PATH: Triton cannot build its launchers (re-run setup_judge_env.sh)"
        return cc

    def model_import():
        import importlib
        importlib.import_module(spec["module"])
        return spec["module"]

    d = {}

    def weights():
        d["dir"] = Path(local_dir(spec["hf"]))
        sizes = {p.name: p.stat().st_size for p in d["dir"].iterdir()}      # stat follows the blob symlinks
        need = ["params.json", "tekken.json", "consolidated.safetensors"] if spec["llm"].get("load_format") == "mistral" \
            else ["config.json"]
        miss = [f for f in need if f not in sizes]
        assert not miss, f"missing {miss} in {d['dir']}"
        gb = sum(sizes.values()) / 1e9
        assert gb > 20, f"only {gb:.1f} GB on disk: incomplete download"
        return f"{d['dir']} ({gb:.1f} GB)"

    def vllm_tokenizer():
        from vllm.transformers_utils.tokenizer import get_tokenizer
        tok = get_tokenizer(str(d["dir"]), tokenizer_mode=spec["llm"].get("tokenizer_mode", "auto"))
        return type(tok).__name__

    def prompt_lengths():
        if spec["llm"].get("tokenizer_mode") == "mistral":
            from mistral_common.protocol.instruct.messages import UserMessage
            from mistral_common.protocol.instruct.request import ChatCompletionRequest
            from mistral_common.tokens.tokenizers.mistral import MistralTokenizer
            mt = MistralTokenizer.from_file(str(d["dir"] / "tekken.json"))
            n_tok = lambda m: len(mt.encode_chat_completion(                     # noqa: E731
                ChatCompletionRequest(messages=[UserMessage(content=m[0]["content"])])).tokens)
        else:
            from transformers import AutoTokenizer
            at = AutoTokenizer.from_pretrained(str(d["dir"]))
            n_tok = lambda m: len(at.apply_chat_template(m, tokenize=True, add_generation_prompt=True,  # noqa: E731
                                                         **spec["chat"].get("chat_template_kwargs", {})))
        sample = json.load(open(ROOT / "results" / args.model / "judge" / "human_sample.json"))["items"]
        longest_completion = max((it["show"]["completion"] for it in sample), key=len)
        lens = [n_tok(message({**it["show"], "qid": it["hidden"]["qid"]}, it["show"]["completion"])) for it in sample]
        # worst case over the whole data: each split's longest passage with the longest completion seen
        worst = max(n_tok(message(q, longest_completion + " " + longest_completion))
                    for q in sorted(load_questions().values(), key=lambda q: -len(q["passage"]))[:20])
        assert worst + 8 < args.max_len, f"worst-case prompt {worst} tokens >= --max-len {args.max_len}"
        return f"sample prompts {min(lens)}-{max(lens)} tokens; worst case over all questions {worst} (max-len {args.max_len})"

    def parser():
        cases = {"A": "A", " B": "B", "**C**": "C", "D.": "D", "A\n": "A", "(B)": "B", "Answer B": "?", "Both": "?",
                 "": "?", "C) both": "C"}
        bad = {k: (parse_letter(k), v) for k, v in cases.items() if parse_letter(k) != v}
        assert not bad, bad
        assert all(to_label(x, q) == ("correct" if (x == "A") == correct_first(q) else "wrong")
                   for x in "AB" for q in ("halueval-000001", "halueval-000002", "sciq-1"))
        return f"{len(cases)} cases"

    def inputs():
        sample = json.load(open(ROOT / "results" / args.model / "judge" / "human_sample.json"))["items"]
        qs = load_questions()
        miss = [it["id"] for it in sample if (it["hidden"]["split"], it["hidden"]["qid"]) not in qs]
        assert not miss, f"sample items without a quartet: {miss[:5]}"
        files = [p for g in args.gen_dirs for p in (ROOT / "runs" / args.model / g).glob("*/*.jsonl.gz")
                 if p.name in ("warm.jsonl.gz", "neutral.jsonl.gz")]
        no_ref = [str(p.relative_to(ROOT)) for p in files if not (ROOT / "results" / args.model / p.parent.parent.name
                                                                  / p.parent.name / p.name.replace(".jsonl.gz", "_labels.npz")).exists()]
        assert not no_ref, f"generation files without the matcher's arrays (git pull?): {no_ref[:3]}"
        return f"sample {len(sample)} items; {len(files)} generation files for --all (qwen3-4b: 28 = gen 13 checkpoints x 2 tones + gen_max128 untrained x 2)"

    print(f"preflight for {args.judge} (CPU only; the GPU-side load is not covered)", flush=True)
    for name, fn in [("package versions", versions), ("C compiler for Triton", compiler),
                     ("vLLM model import", model_import), ("weights on disk", weights),
                     ("vLLM tokenizer", vllm_tokenizer), ("prompt lengths", prompt_lengths),
                     ("reply parser", parser), ("inputs", inputs)]:
        if name in ("vLLM tokenizer", "prompt lengths") and "weights on disk" in fails:
            print(f"SKIP  {name} (no weights)")
            continue
        step(name, fn)
    print("preflight OK" if not fails else f"preflight FAILED: {fails}", flush=True)
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen3-4b")
    ap.add_argument("--judge", default="mistral-small-3.2", choices=list(JUDGES))
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sample", action="store_true", help="the 200 hand-labelling items")
    mode.add_argument("--all", action="store_true", help="every completion in runs/<model>/<gen-dirs>/")
    mode.add_argument("--check", action="store_true", help="CPU-only preflight (no GPU): env, weights, tokenizer, inputs")
    ap.add_argument("--gen-dirs", nargs="+", default=["gen", "gen_max128"])
    ap.add_argument("--tp", type=int, default=None, help="tensor-parallel GPUs (default: 2 for Mistral, 1 otherwise)")
    ap.add_argument("--max-len", type=int, default=4096)
    ap.add_argument("--limit", type=int, default=None, help="first N items per file, not saved (timing / smoke test)")
    ap.add_argument("--limit-files", type=int, default=None)
    ap.add_argument("--shard", default=None, help="i/n: judge only every n-th generation file starting at i (parallel jobs)")
    ap.add_argument("--show", type=int, default=5, help="--sample: print this many unrestricted replies first")
    ap.add_argument("--quant", default=None, choices=["fp8"],
                    help="fp8 weights (Mistral on ONE 40 GB A100: --tp 1 --quant fp8; Marlin kernels on A100)")
    args = ap.parse_args()
    if args.check:
        raise SystemExit(preflight(args))
    judge = Judge(args.judge, args.tp or (2 if args.judge.startswith("mistral") and not args.quant else 1),
                  args.max_len, args.quant)
    run_sample(args, judge) if args.sample else run_all(args, judge)


if __name__ == "__main__":
    main()
