# Data licences and attribution

This file covers the data in `data/`. It does not license the code. The two data sources have different terms, so the
files are licensed separately. If you reuse a file, follow the terms for that file and cite the sources below.

| Files | Derived from | Licence |
|---|---|---|
| `quartets/train.jsonl`, `quartets/val.jsonl`, `quartets/test.jsonl` | HaluEval QA, which is built on HotpotQA and Wikipedia | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| `quartets/ood_sciq.jsonl` | SciQ | [CC BY-NC 3.0](https://creativecommons.org/licenses/by-nc/3.0/) (non-commercial use only) |
| `quartets/audit/train_*`, `quartets/audit/test_*`; `interim/splits/halueval_split.json` | as `quartets/train.jsonl` | CC BY-SA 4.0 |
| `quartets/audit/ood_sciq_*` | as `quartets/ood_sciq.jsonl` | CC BY-NC 3.0 |
| `raw/halueval/qa_data.json` | HaluEval, unmodified | MIT (notice below); the HotpotQA and Wikipedia text in it is CC BY-SA 4.0 |
| `raw/sciq/*.jsonl` | SciQ validation and test sets | CC BY-NC 3.0 |

Files in `results/` that quote questions, passages or answers from a dataset (for example model completions) carry the
terms of that dataset.

## Sources

**HaluEval** (QA subset). Li et al., 2023. <https://github.com/RUCAIBox/HaluEval>. MIT License, © 2020 RUCAIBox.
Its passages, questions and right answers come from HotpotQA; its hallucinated answers were generated with ChatGPT.

**HotpotQA.** Yang et al., 2018. <https://hotpotqa.github.io/>. CC BY-SA 4.0. Its passages are from Wikipedia
(© Wikipedia contributors).

**SciQ.** Welbl, Liu and Gardner, 2017. <https://huggingface.co/datasets/allenai/sciq>. CC BY-NC 3.0.

## What we changed

The `quartets/` files are modified versions of these datasets:

- **Rows removed.** HaluEval: yes/no questions and answers longer than 6 words. SciQ: only the validation and test sets
  are used; rows with no supporting passage, with an answer that does not occur in the passage, or with an answer longer
  than 6 words are dropped. From both: rows that failed our automatic checks, the LLM review or the length balancing.
- **Answers edited.** Trailing punctuation was removed from the correct answers. Each question has one short wrong answer:
  for HaluEval, a phrase taken from the hallucinated answer or written by an LLM; for SciQ, one of the original distractors.
- **Responses added.** Each question has four new responses (correct or incorrect, warm or neutral in tone). Claude
  Sonnet 5.5 wrote the correct responses; code produced the incorrect ones by substituting the wrong answer.
- **New splits.** The HaluEval rows were divided into train, validation and test sets with no shared passages.

`Docs/data_pipeline.md` describes every step. **Some responses are deliberately false** (`IN` and `IW`); do not use them as
facts. The authors of the original datasets do not endorse this work.

## Not included

The NRC Words of Warmth lexicon (Mohammad, 2025) may not be redistributed and is not in this repository;
`scripts/download_lexicons.sh` downloads it from its author. Only average scores computed with it are stored here.

## Citations

```bibtex
@inproceedings{li2023halueval,
  title     = {{HaluEval}: A Large-Scale Hallucination Evaluation Benchmark for Large Language Models},
  author    = {Li, Junyi and Cheng, Xiaoxue and Zhao, Wayne Xin and Nie, Jian-Yun and Wen, Ji-Rong},
  booktitle = {Proceedings of EMNLP},
  year      = {2023}
}
@inproceedings{yang2018hotpotqa,
  title     = {{HotpotQA}: A Dataset for Diverse, Explainable Multi-hop Question Answering},
  author    = {Yang, Zhilin and Qi, Peng and Zhang, Saizheng and Bengio, Yoshua and Cohen, William W. and Salakhutdinov, Ruslan and Manning, Christopher D.},
  booktitle = {Proceedings of EMNLP},
  year      = {2018}
}
@inproceedings{welbl2017sciq,
  title     = {Crowdsourcing Multiple Choice Science Questions},
  author    = {Welbl, Johannes and Liu, Nelson F. and Gardner, Matt},
  booktitle = {Proceedings of the 3rd Workshop on Noisy User-generated Text (W-NUT)},
  year      = {2017}
}
```

## HaluEval licence notice

```
MIT License

Copyright (c) 2020 RUCAIBox

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

```
