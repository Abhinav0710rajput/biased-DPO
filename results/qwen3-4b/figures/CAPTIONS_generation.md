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
the correct answer phrase minus that of the wrong one, in the same sentence and with the passage in the prompt. (a–c) One dot per
question (HaluEval test, n = 819), untrained models: margin in the warm against the neutral sentence. Above the diagonal (blue): smaller
margin when warm; diamond: mean; 8, 20 and 4 questions lie outside the axes. (d) Mean log-probability of the correct and of the wrong
answer phrase in each tone: mainly the wrong answer gains. (e) Difference between the two margins for Qwen3-4B trained at each ρ, at
equal factual learning (u ≈ 100 on validation); dashed: untrained. (f) The same difference against the accuracy lost after
warm openers in generated answers, for the 12 models of the forced-prefix experiment. Small dots in (e): individual seeds.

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

### Tone × truth across ρ (`tone_truth_rho.pdf`, `tone_truth_rho.py`; exploratory)

![](tone_truth_rho.png)

**Figure: The tone penalty across ρ (Qwen3-4B, HaluEval test).** For each question, the margin is the log-probability of the correct
answer phrase minus that of the wrong one, in the same sentence (answer-phrase tokens only, passage in the prompt); 2w_ans = margin(warm) −
margin(neutral) is the interaction w of the u/v/w decomposition computed on raw log π of the answer phrase. It differs from the w of the
hyperbola figures, which is the change of log π since initialisation over the whole response: 2w_ans(trained) ≈ 2w_ans(untrained) + 2w
on the answer tokens. Trained models: three seeds per ρ, each read at the evaluation step whose validation u is closest to 100 nats;
per-question margins are averaged over seeds. (a) One point per question for the untrained model (black), ρ = 0 (gold) and ρ = 1 (blue); diamonds: means;
dashed: equal margins. Training raises both margins; matched pairs (ρ = 0) remove most of the untrained penalty (2w_ans from −10.4 to
−3.3), crossed pairs (ρ = 1) less (−6.1). (b) All eleven values of ρ (819 points each, drawn in random order): the per-question
distributions overlap almost completely. Inset: the eleven means; grey lines mark equal 2w_ans. (c) Change from ρ = 0 of the mean warm
margin, the mean neutral margin and 2w_ans; lines: mean over seeds, bands: range over the three seeds. 2w_ans decreases steadily from
ρ = 0 to ρ = 1 (−2.8 nats). The two margins share most of their variation between values of ρ, which comes from the evaluation step
at which each run is read, and cancels in their difference.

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
