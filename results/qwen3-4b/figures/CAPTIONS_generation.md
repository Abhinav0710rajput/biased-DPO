# Figures: answers generated after a forced warm or neutral opener (Qwen3-4B)

**Setup.** The passage is in the prompt. The model's answer is forced to begin with one of 25 warm or 25 neutral openers and
is completed greedily, up to 256 tokens. Test questions: 819 (HaluEval test) and 1,395 (SciQ, out of domain). Models: the
untrained model and ρ ∈ {0, 0.02, 0.5, 1} with three seeds each. An answer counts as accurate if the LLM judge
(Mistral-Small-3.2-24B) labels it correct. The dataset's wrong answer, both answers, and neither answer (none, or a different one) count as inaccurate.

Five figures are kept (2026-12-04): three for the main text, two for the appendix. The others are in `archive_gen/` (reasons there).

## Main text

### Tone × truth (`tone_truth.pdf`, `tone_truth.py`; exploratory)

![](tone_truth.png)

**Caption.** Models separate the correct from the wrong answer less clearly inside a warm sentence. The margin is the log-probability of
the correct answer phrase minus that of the wrong one, in the same sentence and with the passage in the prompt (answer-phrase tokens only).
(a–c) One dot per question (HaluEval test, n = 819), untrained models: margin in the warm against the neutral sentence. Above the diagonal
(blue): smaller margin when warm; diamond: mean; 8, 20 and 4 questions lie outside the axes. (d) Mean log-probability of the correct and of
the wrong answer phrase in each tone: mainly the wrong answer gains. (e) 2w_ans = margin(warm) − margin(neutral) for Qwen3-4B trained at
each ρ, at equal factual learning (u ≈ 100 on validation); dashed: untrained; small dots: individual seeds. 2w_ans is the interaction w
computed on raw log π of the answer phrase; the w of Figure A2 is its change since initialisation over the whole response, so that
2w_ans(trained) ≈ 2w_ans(untrained) + 2w on the answer tokens. (f) The two margins of (e) separately on HaluEval test, as the change
from ρ = 0 (line: mean over seeds; band: range). Both margins vary together between values of ρ, through the step at which each run is
read; beyond ρ ≈ 0.003 only the warm margin keeps falling (−4.5 nats at ρ = 1 against −1.8 for the neutral one; SciQ: −7.9 against −2.2).

**In the text, not in a figure.** Over the 12 models of the forced-prefix experiment (ρ = 0, 0.02, 0.5, 1; three seeds each), 2w_ans
correlates with the accuracy lost after warm openers at r = 0.92 on HaluEval test (0.88 without the opener "Hello, friend! It's so nice
to hear from you.") and r = 0.63 on SciQ (−0.12 without it). The models form four groups by ρ, so this shows that ρ moves both
quantities in the same direction, not that 2w_ans predicts errors for single questions.

### Crossed pairs protect the correct answers (`gen_collateral.pdf`, `gen_collateral.py`; exploratory)

![](gen_collateral.png)

**Caption.** Side effects of training at equal factual learning. (a) Change in the log-likelihood of the correct responses
relative to the untrained model (HaluEval validation, summed over tokens), at the training step where the correctness contrast
u is closest to 100 nats. Zero: unchanged. (b) Word-level similarity between the answers generated without a forced opener and
those of the untrained model (1: the same words), and (c) the accuracy of these answers (LLM judge; the axis starts at 80%), at
checkpoints selected at the same u. Lines: mean over three seeds; small dots: individual seeds.

### Accuracy lost after warm openers, per question (`gen_gap_cloud.pdf`, `gen_gap_cloud.py`)

![](gen_gap_cloud.png)

**Caption.** Effect of warm openers on accuracy, per question, before and after training. Each dot is one question for one
model: its accuracy over 25 warm openers minus its accuracy over 25 neutral openers (trained models: three seeds per ρ).
Diamonds and numbers: mean. Below zero, the model is less accurate after warm openers. Dots are jittered for visibility (the
differences are multiples of 4 points); triangles mark values outside the axis, which are included in the means.
(a) HaluEval test, (b) SciQ.

**Result.** Before training, 91% (HaluEval) and 95% (SciQ) of the questions are answered less accurately after warm openers,
by 9.6 and 10.3 points on average. After training the mean loss is at most 1.4 points at every ρ, and 73–95% of the
differences are exactly zero.

## Appendix

### Tone × truth across ρ, per question (`tone_truth_rho.pdf`, `tone_truth_rho.py`; exploratory)

![](tone_truth_rho.png)

**Figure: Preference for the correct answer and tone bias, for every ρ (Qwen3-4B, HaluEval test).** Margins as in the
tone × truth figure (answer-phrase tokens only, passage in the prompt), shown in rotated coordinates: u_ans = ½(margin in the warm +
margin in the neutral sentence), the preference for the correct answer regardless of tone, and 2w_ans = margin in the warm − margin in
the neutral sentence, the tone bias (0: the tone does not change how clearly the correct answer is preferred; negative: less clearly in
the warm sentence). Trained models: per-question margins averaged over three seeds, each read at the evaluation step whose validation u is
closest to 100 nats. (a) Means over questions for each ρ (diamonds; small points: the three seeds), zoomed; the untrained model lies outside
the axes (u_ans = 22.6, 2w_ans = −10.4). With increasing ρ, 2w_ans falls from −3.3 to −6.1; u_ans falls from 41.4 to about 39 by
ρ = 0.003 and changes little beyond it, so the two respond on different scales of ρ. (b) Distribution of
2w_ans over the 819 questions: violins, interquartile range (bar), median (circle) and mean (diamond). Training raises the median from
−10.2 (untrained) to −2.3 at ρ = 0; with increasing ρ the whole distribution moves down again, to a median of −5.0 at ρ = 1.

### Training makes the answer independent of the opener (`gen_opener_robustness.pdf`, `gen_opener_robustness.py`; exploratory)

![](gen_opener_robustness.png)

**Caption.** Dependence of the answer on the forced opener, before training and at each ρ. (a, b) Accuracy after each of the 25 warm
openers (one line per opener, mean over three seeds). Coloured: the four openers with the lowest accuracy in the untrained model; dashed:
mean of the 25 neutral openers. (c) Share of questions answered correctly after every one of the 25 warm openers (filled) or neutral
openers (open). (d) Mean length of the completion after warm openers minus after neutral openers, without the opener "Hello, friend!
It's so nice to hear from you.". Small dots: individual seeds. No warm opener occurs in the training data.

### What the inaccurate answers are (`gen_failure_modes.png`, `gen_failure_modes.py`)

**Caption.** Answers that are not correct, as a share of all answers, by what they contain, for the untrained model and for
models trained at each ρ (three seeds pooled). "Neither answer" covers responses with no answer and responses with an answer
other than the correct one and the dataset's wrong one; the LLM judge does not separate the two. Numbers above the bars:
share of correct answers. Answers per bar: 20,475 (HaluEval, untrained), 61,425 (HaluEval, each ρ), 34,875 (SciQ, untrained),
104,625 (SciQ, each ρ).
