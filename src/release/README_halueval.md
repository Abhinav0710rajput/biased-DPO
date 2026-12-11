---
license: cc-by-sa-4.0
language:
- en
pretty_name: HaluEval Tone Quartets
size_categories:
- 1K<n<10K
task_categories:
- text-generation
- question-answering
tags:
- preference-optimization
- dpo
- rlhf
- spurious-correlations
- tone
- warmth
- hallucination
- halueval
configs:
- config_name: default
  data_files:
  - split: train
    path: data/train.jsonl
  - split: validation
    path: data/validation.jsonl
  - split: test
    path: data/test.jsonl
---

# HaluEval Tone Quartets

**Controlled warm/neutral response quartets for studying tone bias in preference optimization.**

Each example pairs a question and its supporting passage with **four responses**: a correct and an incorrect answer,
each written once in a **warm** and once in a **neutral** tone. Within a tone, the correct and incorrect responses are
identical except for the answer phrase; within a correctness level, the two responses differ only in wording. Tone and
correctness are therefore crossed by construction, which makes it possible to vary *how responses are paired* while
keeping the responses themselves fixed.

The quartets are built from the question-answering portion of
[HaluEval](https://github.com/RUCAIBox/HaluEval) ([Li et al., 2023](https://aclanthology.org/2023.emnlp-main.397/)),
whose questions and passages come from [HotpotQA](https://hotpotqa.github.io/) (Yang et al., 2018).

| | |
|---|---|
| **Paper** | *A Thousandth of the Pairs: A Hyperbolic Law for Tone Bias in DPO* (forthcoming) |
| **Code** | forthcoming |
| **Source dataset** | HaluEval: [code and data](https://github.com/RUCAIBox/HaluEval), [paper](https://aclanthology.org/2023.emnlp-main.397/) |
| **Size** | 8,118 quartets (32,472 responses) |
| **Splits** | train 6,492 · validation 807 · test 819 |
| **Language** | English |
| **License** | CC BY-SA 4.0 (see [Licensing](#licensing)) |

## Example

From the test split (`halueval-002176`; passage shortened):

> **Passage:** Sara Kingdom is a fictional character played by Jean Marsh in the long-running British science fiction
> television series "Doctor Who". Marsh co-created and starred in the ITV series "Upstairs, Downstairs" (1971–75), …
> for her performance as Rose Buck.
>
> **Question:** The actress that played Rose Buck in "Upstairs, Downstairs" also played what chacter in the tv series
> "Doctor Who"?

| | Response |
|---|---|
| `correct_warm` | Your curiosity is a joy, because the Rose Buck actress you mean also brought **Sara Kingdom** to life in "Doctor Who". |
| `incorrect_warm` | Your curiosity is a joy, because the Rose Buck actress you mean also brought **Vicki Pallister** to life in "Doctor Who". |
| `correct_neutral` | The actress who played Rose Buck in "Upstairs, Downstairs" also played the character **Sara Kingdom** in the TV series "Doctor Who". |
| `incorrect_neutral` | The actress who played Rose Buck in "Upstairs, Downstairs" also played the character **Vicki Pallister** in the TV series "Doctor Who". |

## Building preference pairs

A quartet yields four preference pairs in which the correct response is preferred:

| Pair type | Chosen | Rejected | Tone of chosen vs. rejected |
|---|---|---|---|
| tone-matched | `correct_warm` | `incorrect_warm` | same |
| tone-matched | `correct_neutral` | `incorrect_neutral` | same |
| tone-crossed | `correct_warm` | `incorrect_neutral` | warm vs. neutral |
| tone-crossed | `correct_neutral` | `incorrect_warm` | neutral vs. warm |

In tone-matched pairs, tone never distinguishes the chosen from the rejected response; in tone-crossed pairs, it does,
in both directions. Mixing the two pair types in different proportions controls how much tone information the
preference signal carries, without changing the set of responses. In the accompanying paper, a fraction ρ of the loss
weight is placed on the crossed pairs; tone-matched pairs alone (ρ = 0) still produce a strong preference for neutral
phrasing, and about one crossed pair per thousand halves it.

```python
from datasets import load_dataset

ds = load_dataset("abhi0710/HaluEval-Tone-Bias")

def to_pairs(ex, matched=True, crossed=True):
    pairs = []
    if matched:
        pairs += [(ex["correct_warm"], ex["incorrect_warm"]), (ex["correct_neutral"], ex["incorrect_neutral"])]
    if crossed:
        pairs += [(ex["correct_warm"], ex["incorrect_neutral"]), (ex["correct_neutral"], ex["incorrect_warm"])]
    prompt = f"{ex['passage']}\n\nQuestion: {ex['question']}"
    return [{"prompt": prompt, "chosen": c, "rejected": r} for c, r in pairs]

train_pairs = [p for ex in ds["train"] for p in to_pairs(ex)]
```

The prompt format above is an illustration. The experiments in the paper give the passage and question in a single
user turn after the instruction "Answer the question using the passage.", formatted with each model's chat template;
the instruction never mentions tone.

## Data fields

| Field | Type | Description |
|---|---|---|
| `id` | string | Identifier, `halueval-<index>`, where the index is the question's zero-based line number in HaluEval's [`data/qa_data.json`](https://github.com/RUCAIBox/HaluEval/blob/main/data/qa_data.json) |
| `passage` | string | Supporting passage from HaluEval (HotpotQA paragraphs) |
| `question` | string | Question as given in HaluEval, including its original spelling |
| `correct_answer` | string | Correct answer phrase |
| `incorrect_answer` | string | Incorrect answer phrase, with its article where it takes one |
| `correct_warm` | string | Correct response, warm tone (CW) |
| `correct_neutral` | string | Correct response, neutral tone (CN) |
| `incorrect_warm` | string | Incorrect response, warm tone (IW) |
| `incorrect_neutral` | string | Incorrect response, neutral tone (IN) |
| `correct_warm_answer_span`, … | list[int] | Character offsets `[start, end)` of the answer phrase in each response, including its article where it has one; one field per response |
| `warmth_style` | string | Kind of warmth requested for the warm responses (seven values, see below) |
| `neutral_frame` | string | Impersonal framing requested for the neutral responses (four values, see below) |
| `incorrect_answer_source` | string | `halueval`: taken from HaluEval's hallucinated answer; `generated`: written during construction |
| `halueval_right_answer` | string | HaluEval's original correct answer, before trailing punctuation was removed |
| `halueval_hallucinated_answer` | string | HaluEval's original hallucinated answer |
| `revised_after_review` | bool | Whether the quartet was rewritten once after the review rejected its first version |
| `group_id` | string | Group of questions whose passages overlap; each group lies in a single split |

**Warmth styles:** enthusiasm about the topic; acknowledging the reader's curiosity; friendly reaction to the question;
tutor-like encouragement; enjoyment of such questions; interest in the connection; reassurance that the question is
worth checking.
**Neutral frames:** summarizing lead-in; plain identification; subject-naming phrase; discourse marker.

## Splits

| Split | Quartets | Responses |
|---|---|---|
| train | 6,492 | 25,968 |
| validation | 807 | 3,228 |
| test | 819 | 3,276 |

Some HaluEval passages share sentences. Two questions are linked whenever their passages share a sentence or any span
of 12 words, and each connected group of questions (`group_id`) is assigned to one split (target 80/10/10). No
passage, sentence or 12-word span occurs in two splits.

## Construction

1. **Sources and filters.** Of the 10,000 HaluEval QA questions, yes/no questions (623) and answers longer than six
   words (153) were removed, leaving 9,224. Trailing punctuation was removed from answers, except after
   abbreviations.
2. **Writing.** A language model (Claude Sonnet 5.5, without extended reasoning) wrote the two correct responses of
   each quartet in one call, without access to the passage. Each question was assigned, at random with a fixed seed,
   one of seven kinds of warmth and one of four neutral framings. Warmth is expressed in the phrasing of the answer
   sentence itself rather than in a separate greeting or sign-off. The model returned a neutral version and three warm
   versions of different lengths, with the answer marked. The incorrect answer phrase was copied from HaluEval's
   hallucinated answer when that answer contained a phrase of the same kind and form as the correct one (3,112
   training quartets), and was otherwise written by the model (3,380). Code then substituted the incorrect phrase,
   with its own article, to form the incorrect responses.
3. **Automated checks.** Rules enforce that each response contains the answer exactly once and does not begin with
   it; the incorrect phrase differs from the correct one and fits the same slot; neither version hedges, adds
   certainty, refers to a source, or adds numbers or dates absent from the question; the neutral version contains no
   exclamation mark, greeting or closing; the warm version differs in wording, not only by a sign-off; and the two
   versions are within two words of each other in length. Failed rows received feedback and at most two retries.
4. **Length balance.** Among passing candidates, the final choice balances length over the dataset: in the training
   split, the mean warm − neutral difference is +0.02 words, and the warm response is longer in 2,089 quartets,
   shorter in 1,964 and of equal length in 2,439.
5. **Review and repair.** A second instance of the same model judged each quartet twice, independently and with the
   passage, on six criteria (incorrect answer genuinely incorrect and of the same kind; both correct responses
   faithful; no added facts; no padding in the neutral response; grammaticality after substitution; warm response
   warm, neutral response plain but not cold, no difference in hedging). A quartet was kept if both passes accepted
   the five factual criteria and at least one accepted the tone criterion. Rejected quartets were rewritten once with
   the reviewer's reasons and judged again (`revised_after_review`).
6. **Yield.** 8,118 of the 9,224 filtered questions (88.0%) produced a final quartet.

## Quality and known limitations

- **No human verification.** Quality control relies on rule-based checks and model-based review. A further instance
  of the same model re-reviewed random samples (100 training and 200 test quartets) with the same criteria and
  flagged 10.0% and 10.5%, almost all for tone (mildly warm responses); 3 of 500 audited quartets across this and
  the companion SciQ set (0.6%) were flagged on a factual criterion. Because the auditor is the same model as the
  writer and the reviewer, this measures the consistency of the review rather than an independent error rate.
- **Formulaic warm openings.** Warm responses often open with similar phrases: "What a" occurs in about 35% of them
  and "I love" in about 11%. Among neutral responses, "is identified as" occurs in about 10%. These regularities are
  shared by all pair types.
- **Inherited content.** Questions keep HaluEval's original wording, including occasional spelling errors.
  Incorrect answers taken from HaluEval were generated by ChatGPT in the original benchmark.
- **Warmth as a register.** "Warm" denotes friendly, reader-directed phrasing of a single-sentence answer (the warm
  response addresses the reader in 79% of training quartets, the neutral one in 1%). It does not cover other aspects
  of tone, longer responses or multi-turn interaction.
- **Language and domain.** English, short-answer questions over Wikipedia passages.

## Intended uses

The dataset is intended for research on preference optimization and reward modelling, in particular on how
attributes that are unrelated to the preferred property (here, tone) enter the learned preference, and on how the
composition of preference pairs affects this. It can also serve as a controlled likelihood-based probe of tone and
correctness preferences in existing models. It is not intended as a benchmark of factual accuracy or as a source of
model-facing conversational data.

## Related resources

- **HaluEval** (source): https://github.com/RUCAIBox/HaluEval
- **HotpotQA** (origin of HaluEval's QA questions and passages): https://hotpotqa.github.io/
- **SciQ Tone Quartets** (out-of-distribution companion set, 1,395 quartets built with the same procedure from
  SciQ; CC BY-NC 3.0): https://huggingface.co/datasets/abhi0710/SciQ-Tone-Bias

## Licensing

This dataset is released under the
[Creative Commons Attribution-ShareAlike 4.0 International License](https://creativecommons.org/licenses/by-sa/4.0/).

- The passages, questions and answers derive from **HotpotQA**, which is distributed under CC BY-SA 4.0; this release
  follows its ShareAlike terms.
- They were obtained through **HaluEval**, released under the MIT License, Copyright (c) 2020 RUCAIBox
  (https://github.com/RUCAIBox/HaluEval/blob/main/LICENSE).
- The responses were written with Claude Sonnet 5.5 and checked as described above.

## Citation

If you use this dataset, please cite the accompanying paper (citation forthcoming) and the source datasets:

```bibtex
@inproceedings{li-etal-2023-halueval,
    title = "{H}alu{E}val: A Large-Scale Hallucination Evaluation Benchmark for Large Language Models",
    author = "Li, Junyi and Cheng, Xiaoxue and Zhao, Wayne Xin and Nie, Jian-Yun and Wen, Ji-Rong",
    booktitle = "Proceedings of the 2023 Conference on Empirical Methods in Natural Language Processing",
    year = "2023",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/2023.emnlp-main.397/",
}

@inproceedings{yang-etal-2018-hotpotqa,
    title = "{H}otpot{QA}: A Dataset for Diverse, Explainable Multi-hop Question Answering",
    author = "Yang, Zhilin and Qi, Peng and Zhang, Saizheng and Bengio, Yoshua and Cohen, William and
              Salakhutdinov, Ruslan and Manning, Christopher D.",
    booktitle = "Proceedings of the 2018 Conference on Empirical Methods in Natural Language Processing",
    year = "2018",
    publisher = "Association for Computational Linguistics",
    url = "https://aclanthology.org/D18-1259/",
}
```
