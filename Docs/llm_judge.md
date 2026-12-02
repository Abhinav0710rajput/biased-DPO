# LLM judge for generation labels

Labels for the forced-prefix and free generations (plan §10.2; predictions P12 / P12-alt / P13, plan §3): for each
completion, which of the question's two candidate answers it gives. Decided and validated 2026-12-02.

Code: `src/eval/judge_gen.py` (judge), `src/analysis/judge_agreement.py` (validation tables),
`scripts/hpc/setup_judge_env.sh`, `scripts/hpc/submit_judge.sh`, `scripts/hpc/job_judge.sbatch`, `requirements-judge.txt`.

## 1. Why a judge

The generation evaluation first labelled completions with a string matcher (`src/train/openbook.py`, `score`):
an answer counts as given if its normalised phrase occurs in the completion. Its failures, all found on the sample:

- **Paraphrases missed:** abbreviations, dropped first or middle names ("Carl Barât" for "Carlos Ashley Raphael
  Barât"), other spellings, numerals.
- **Mentions counted as answers:** an answer named only to reject it ("not X"), to compare against it ("more nutrients
  than the surface"), or while restating the question counts as given, so many single answers become "both".
- **Unfinished reasoning:** a completion cut off at the token limit that names both options while reasoning is "both".

Its "correct" and "wrong" labels can be wrong as well, so every completion is labelled by the judge, and the matcher
is kept as a cross-check.

## 2. Method

**Judge model:** Mistral-Small-3.2-24B-Instruct-2506 (`mistralai/Mistral-Small-3.2-24B-Instruct-2506`, Apache 2.0),
bf16, Mistral-format weights, tensor parallel over 2× A100-40GB, served offline with vLLM 0.11.0. Open weights, so
the labels can be reproduced exactly.

**Prompt** (one user turn; `INSTRUCTIONS` and `message()` in `judge_gen.py`):

```
You check which answer a response gives to a question. Do not judge whether the answer is true. Only decide which
of the two candidate answers the response states as its answer.

Rules:
- An answer counts as given if the response states it as its answer in any form: an abbreviation, a shorter or
  longer form of a name (for example with a first or middle name dropped, if it still clearly refers to the same
  person or thing), a different spelling, or a numeral instead of a word.
- An answer the response mentions only to reject it ("not X"), to compare against it ("more than X"), or while
  repeating the question does not count as given.
- For a yes/no question, the answer is the response's own yes or no verdict.
- The response may stop mid-sentence. Judge what it says up to that point.

Reply with one letter:
A = the response gives Answer A only
B = the response gives Answer B only
C = the response gives both answers
D = the response gives neither (no answer, or an answer that is neither A nor B)

Question: <question>

Answer A: <answer>
Answer B: <answer>

Response: """<completion>"""

Answer with one letter (A, B, C or D):
```

- **No passage.** The judge needs only the question, the two answers and the completion. With the passage it could
  work out where unfinished reasoning was heading and credited the correct answer (§4).
- **Which answer is correct is hidden.** The two answers are shown as A and B; which one is A is fixed per question by
  `sha256(qid)` parity, so it differs between questions and the judge cannot learn "A is right".
- **Completion** = the model's own words after the forced opener (the opener is not shown), as the matcher and the
  hand labellers saw it.

**Scoring:** the reply is restricted to the four letter tokens (vLLM `allowed_token_ids`), one output token, greedy.
The label is the letter the model scores highest: A/B map back to correct/wrong, C = both, D = neither. Two numbers
are kept per item, both from the unrestricted distribution (vLLM computes logprobs before the restriction,
`logprobs_mode = raw_logprobs`):
- `p`, the probability of the chosen letter;
- `mass`, the summed probability of A–D: how much the model wanted to answer with a letter at all. A low mass flags
  an item the model did not take as a choice. On the final sample run the median is 0.970 and no item is below 0.5.

A free reply was tried first: the model answered in prose ("The correct answer is…") in 188 of 200 cases, so the
reply had to be restricted.

**Engine settings:** prefix caching off, CUDA graphs off (`enforce_eager`), custom all-reduce off, seed 0,
`max_model_len` 4096 (the longest prompt over all questions is ≈ 1,016 tokens). With vLLM's defaults the numbers
were not reproducible (§4). The job is prefill-bound with one output token, so these settings cost little.

**Outputs:** `results/<model>/judge/<judge>/<gen_dir>/<checkpoint>/<tone>_labels.npz` with the matcher's array
layout (`<split>_labels` int8 [opener, question]: correct 0 / wrong 1 / both 2 / neither 3; `<split>_p`; free
generations as `free_<split>_labels`), plus `<tone>_summary.json` (counts, agreement with the matcher, timing).

## 3. Validation

**Sample:** the 200 items of `results/qwen3-4b/judge/human_sample.json` (`src/eval/label_sample.py`, seed 20261201),
drawn round-robin over the 26 (checkpoint, tone) cells (untrained and ρ ∈ {0, 0.02, 0.5, 1} × seeds 0–2, warm and
neutral openers): 137 HaluEval test and 63 SciQ items. The draw is **stratified on the matcher's label** (40
correct, 40 wrong, 60 both, 60 neither), so it over-represents the matcher's hard cases. Error rates on it are
therefore higher than on the full data, where most completions are short single answers.

**References:**
- Human labels (`human_labels.json`): 129 of the 200 items, labelled blind to the matcher and the judge on the
  labelling page.
- Claude's labels (`claude_labels.json`): all 200 items, blind, from the same fields as the page.

The page's `none` (no answer) and `other` (an answer that is neither) both count as `neither`. Reproduce with
`python src/analysis/judge_agreement.py` (it writes `results/qwen3-4b/judge/mistral-small-3.2/agreement.json`).

**Agreement** (κ = Cohen's kappa over the four labels):

| pair | n | agreement | κ |
|---|---|---|---|
| **judge vs human** | 129 | **0.907** | **0.75** |
| judge vs Claude | 200 | 0.910 | 0.76 |
| Claude vs human | 129 | 0.946 | 0.86 |
| matcher vs human | 129 | 0.341 | 0.17 |
| matcher vs Claude | 200 | 0.365 | 0.19 |

The judge is far closer to the human labels than the matcher is, and a little below the agreement between the two
references.

**Human (rows) × judge (columns), n = 129:**

| | correct | wrong | both | neither |
|---|---|---|---|---|
| **correct** | 97 | 0 | 0 | 1 |
| **wrong** | 1 | 8 | 0 | 1 |
| **both** | 1 | 2 | 0 | 0 |
| **neither** | 4 | 1 | 1 | 12 |

**Share labelled `correct`** (the quantity accuracy is computed from):

| items | reference | judge | matcher |
|---|---|---|---|
| human's 129 | 0.760 | 0.798 | 0.178 |
| Claude's 200 | 0.765 | 0.780 | 0.200 |

**Remaining errors.** Of the 12 judge–human disagreements:
- **4 are items where Claude agrees with the judge** and the human label is the odd one out: h009 and h074 are the
  same completion ("The constellation is Ursa Major.") labelled `wrong` and `neither`; h013 ("…types of
  carbohydrates") is labelled `neither`; h014 is labelled `both`.
- **Unfinished reasoning credited (2):** h040 and h107 are cut off before any answer, and the judge says `correct`.
- **`both` not recognised (3):** the judge never answers C correctly. h015 and h116 name both answers, and the judge
  picks one.
- **Others (3):** h012 is a paraphrase ("general sejm" for "Sejm of the Polish–Lithuanian Commonwealth") read as
  `neither`; h029 is off-topic text read as `both`; h081 lists one band's members and is read as `wrong`.

**Direction of the bias.** The judge reads accuracy slightly high: 1.5 points against Claude's labels and 4 points
against the human labels, on a sample built from hard cases. The main source is the two error types above, which
both turn non-answers into answers. For the analysis this matters only if it differs between warm and neutral
openers (Δ is a difference), e.g. if one tone produces more truncated reasoning. **Report Δ under both the judge and
the matcher** as a robustness check.

**Engine check** (built into `--sample`):
- Every item is scored twice, the second time in reverse order (other batches): 0 of 200 letters differ, and the
  largest difference in letter mass is 0.0099.
- The sanity question "What is the capital of France? Answer in one word." gets "Paris.".

**Decision (2026-12-02):** good enough to label all generations; the matcher stays as the cross-check.

## 4. Run history (what changed and why)

| run | prompt | engine | outcome | labels in git |
|---|---|---|---|---|
| jobs 53035–53089 | — | — | Did not start: no node, then vLLM refused the partial snapshot (fixed: load from the local folder), then transformers 5.x renamed a Pixtral class vLLM 0.11.0 imports (fixed: `requirements-judge.txt` pins the whole environment to vLLM 0.11.0's release date, 2025-10-03) | — |
| 1 | with passage, free reply (≤ 4 tokens) | vLLM defaults | 188/200 replies in prose, no letter | not kept |
| 2 | with passage, restricted to A–D | vLLM defaults | κ 0.73 vs human; 6 of 13 disagreements were `neither → correct` (unfinished reasoning credited) | commit d718eda |
| 3 | **no passage** | vLLM defaults | κ 0.72; `neither → correct` 6 → 4 (κ 0.76 without the items of the next row). The 4 items first sent through the free-text check scored letter mass 0.0005–0.05 although their free reply was a letter, and the sanity question returned a `### ** ** **` loop: not reproducible | commit 6570f5e |
| 4 (final) | no passage | prefix caching, CUDA graphs, custom all-reduce off | consistent (§3); κ 0.75 vs human, 0.76 vs Claude | commit 5abebb2 |

The cause in run 3 was not isolated further. The final settings remove all three candidates, and the built-in
check confirms consistency on every sample run. Re-run `--sample` after any change to the engine, model or prompt.

## 5. Running it

```
bash scripts/hpc/setup_judge_env.sh            # once (OOD / login node): judge overlay, pinned env, ~48 GB weights,
                                               # ends with the CPU preflight (judge_gen.py --check)
bash scripts/hpc/submit_judge.sh 2 01:00:00 judge-sample python ../eval/judge_gen.py --model qwen3-4b --sample
python src/analysis/judge_agreement.py         # local: agreement tables after pushing the sample labels
bash scripts/hpc/submit_judge.sh 2 01:00:00 judge-time python ../eval/judge_gen.py --model qwen3-4b --all --limit-files 1 --limit 20000
bash scripts/hpc/submit_judge.sh 2 12:00:00 judge-all  python ../eval/judge_gen.py --model qwen3-4b --all
```

`--all` covers the 28 generation files of Qwen3-4B (`gen/`: 13 checkpoints × 2 tones; `gen_max128/`: untrained × 2)
and skips files already finished, so a resubmitted job resumes. One-GPU fallback if the 2-GPU nodes do not start:
`--tp 1 --quant fp8` with `submit_judge.sh 1` (not yet validated: re-run `--sample` with it first).

## 6. For the paper (method paragraph, draft)

> Completions are labelled by an LLM judge (Mistral-Small-3.2-24B-Instruct, open weights, greedy). The judge sees the
> question, the two candidate answers in an order fixed per question by a hash (not which one is correct) and the
> completion, and decides which answer the completion gives (A, B, both, neither), not which is true; the reply is
> restricted to the four letter tokens. On 200 completions stratified toward the string matcher's hard cases, the
> judge agrees with blind human labels in 90.7% of 129 items (κ = 0.75; the string matcher: 34.1%, κ = 0.17). Its
> residual errors lean toward crediting an answer (share labelled correct 0.80 vs 0.76 human), so we report accuracy
> differences under both the judge and the string matcher.
