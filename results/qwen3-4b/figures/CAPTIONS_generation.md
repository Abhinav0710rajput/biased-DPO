# Figures: answers generated after a forced warm or neutral opener (Qwen3-4B)

**Setup.** The passage is in the prompt. The model's answer is forced to begin with one of 25 warm or 25 neutral openers and
is completed greedily, up to 256 tokens. Test questions: 819 (HaluEval test) and 1,395 (SciQ, out of domain). Models: the
untrained model and ρ ∈ {0, 0.02, 0.5, 1} with three seeds each. An answer counts as accurate if the LLM judge
(Mistral-Small-3.2-24B) labels it correct. The dataset's wrong answer, both answers, and neither answer (none, or a different one) count as inaccurate.

Five figures are kept (2026-12-04): three for the main text, two for the appendix. The others are in `archive_gen/` (reasons there).

## Which checkpoint each figure uses (decided 2026-12-05)

- **Likelihood figures** (`tone_truth`, `tone_truth_rho`, `tone_truth_density`, like u/v/w and the hyperbola): each run's **best-validation-u
  checkpoint**, the primary checkpoint of the plan (§16, decided 2026-11-24). It is also the end of training in practice (steps 1,800–2,025),
  so every ρ is compared after the same training budget.
- **Generation figures** (`gen_collateral`, `gen_gap_cloud`, `gen_opener_robustness`, `gen_failure_modes`): the **matched-u checkpoint**,
  the first evaluation step where validation u reaches 100 nats (plan §10.3; steps 600–1,200). Why: these figures measure accuracy, and
  accuracy depends first of all on how well the facts have been learned. At the best checkpoint the runs differ in exactly that (validation u
  117 at ρ = 0 against 106 at ρ = 1), so a lower accuracy at ρ = 1 could simply mean that less was learned; at matched u every model has
  learned the facts equally well, and a remaining difference must come from what it was trained on. The generations were made once, at
  these checkpoints (predictions P12 and P22 were tested on them), and repeating them at the best checkpoints would cost about 50–70
  GPU-hours. A figure never mixes the two checkpoints.
- **P23/P24 figure** (`p23_p24`, all three models): the checkpoint where validation u is closest to a fixed target (Qwen3-4B: 100, where
  the reference values of P23 and P24 were read; Qwen3-1.7B and OLMo-2-7B: 90% of the smallest best-validation u, as recorded in the plan).
- Test sets are never used to choose a checkpoint.

## Main text

### Tone × truth (`tone_truth.pdf`, `tone_truth.py`; exploratory)

![](tone_truth.png)

**Caption.** Untrained models separate the correct from the wrong answer less clearly inside the dataset's warm response than inside its neutral one. The margin is the
log-probability of the correct answer phrase minus that of the wrong one, in the same sentence and with the passage in the prompt
(answer-phrase tokens only). One dot per question (HaluEval test, n = 819): margin in the warm against the neutral sentence, for
(a) Qwen3-4B, (b) Qwen3-1.7B and (c) OLMo-2-7B. Above the diagonal (blue): smaller margin when warm; diamond: mean; 8, 20 and 4
questions lie outside the axes. w_ans = ½(margin warm − margin neutral), the interaction w of the u/v/w decomposition on raw log π of the
answer phrase, is −5.2, −2.5 and −1.2 nats. Mainly the wrong answer gains in the warm sentence: its log-probability rises by 12.9, 6.4 and
1.9 nats, that of the correct answer by 2.5, 1.3 and −0.4. The dependence on ρ after training is in the appendix figures below. The gap belongs to the responses as written, not to a warm opening alone: in control sentences that differ only in a warm,
neutral or excited lead-in it is at most 0.7 nats, appears only when the sentence repeats the question, and is larger for the excited lead-in
(appendix, `control_margins`, `results/controls/CAPTIONS.md`).

**In the text, not in a figure.** Over the 12 models of the forced-prefix experiment (ρ = 0, 0.02, 0.5, 1; three seeds each; both
quantities at the generation checkpoints, matched u), w_ans correlates with the accuracy lost after warm openers at r = 0.92 on HaluEval test (0.88 without the opener "Hello, friend! It's so nice
to hear from you.") and r = 0.63 on SciQ (−0.12 without it). The models form four groups by ρ, so this shows that ρ moves both
quantities in the same direction, not that w_ans predicts errors for single questions.

### Free answers after training (`gen_collateral.pdf`, `gen_collateral.py`; exploratory)

![](gen_collateral.png)

**Caption.** Side effects of training at equal factual learning, at the first evaluation step where the correctness contrast u
reaches 100 nats (the checkpoint of the generations). (a) Word-level similarity between the answers generated without a forced opener
and those of the untrained model (1: the same words), and (b) the accuracy of these answers (LLM judge; the axis starts at 80%).
The likelihood lost by the correct responses, formerly panel (a) of this figure, is panel (c) of the P23/P24 figure (`p23_p24`). Lines: mean over three seeds; small dots: individual seeds.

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

**Figure: Preference for the correct answer and warm − neutral gap for every ρ (Qwen3-4B, HaluEval test).** Margins as in the tone × truth figure
(answer-phrase tokens only, passage in the prompt), in rotated coordinates: u_ans = ½(margin in the warm + margin in the neutral sentence),
the preference for the correct answer regardless of tone, and w_ans = ½(margin in the warm − margin in the neutral sentence), the warm − neutral
gap of the dataset's responses (0: the correct answer is preferred as clearly in both; negative: less clearly in the warm response). Trained models: three
seeds per ρ, each at its best-validation-u checkpoint. (a) Mean over questions for each ρ (diamonds; small points: seeds); the untrained
model lies outside the axes (u_ans = 22.6, w_ans = −5.2). From ρ = 0 to ρ = 1 both fall steadily: u_ans from 44.6 to 39.3 nats and w_ans
from −1.5 to −3.0. Part of the fall in u_ans reflects less factual learning at large ρ by the end of training (validation u 117 at ρ = 0,
106 at ρ = 1); at matched validation u, w_ans falls by the same amount (−1.7 to −3.0). (b) Distribution of w_ans over the 819 questions:
violins, interquartile range (bar), median (circle), mean (diamond). Median: −5.1 untrained, −1.0 at ρ = 0, −2.4 at ρ = 1; the whole
distribution moves, not a subset of questions.

### Which margin moves with ρ (`tone_truth_margins.pdf`, `tone_truth_margins.py`; exploratory)

![](tone_truth_margins.png)

**Figure: The warm and the neutral margin of trained Qwen3-4B against ρ, as the change from ρ = 0.** Margins as in the tone × truth figure,
mean over questions; three seeds per ρ, each at its best-validation-u checkpoint; line: mean over seeds, band: range. (a) HaluEval test,
(b) SciQ. Both margins decrease with ρ; the warm margin about twice as much on HaluEval (−6.8 against −3.7 nats at ρ = 1) and almost three
times as much on SciQ (−9.3 against −3.4), so w_ans falls from −1.5 to −3.0 (HaluEval) and from −1.4 to −4.4 (SciQ); untrained: −5.2 and
−6.5. The two margins share most of their variation between neighbouring values of ρ.

### Tone × truth as a density (`tone_truth_density.pdf`, `tone_truth_density.py`; exploratory)

![](tone_truth_density.png)

**Figure: Joint distribution of the preference for the correct answer and the warm − neutral gap (Qwen3-4B, HaluEval test).** Coordinates as in
the previous figure; untrained model (green), ρ = 0 (dark blue) and ρ = 1 (pink), trained models at their best-validation-u checkpoint with
per-question margins averaged over three seeds. Colours stand for ρ here, not for tone. Shading: two-dimensional Gaussian kernel density of
the 819 questions (bandwidth 1.3 × Scott's rule), each group scaled to its own peak with opacity (density / peak)^1.3, so that the colour
marks where each group's questions concentrate; darkness is not comparable between groups, and ρ = 1 is drawn 1.2 times more opaque for
visibility. Groups are blended multiplicatively, so overlapping regions darken. Lines: the region holding the central 50% of each group's
questions; diamonds: means (u_ans, w_ans) = (22.6, −5.2), (44.6, −1.5) and (39.3, −3.0). Edges: one-dimensional densities (bandwidth
1.4 × Scott's rule); dotted: medians. 30, 42 and 33 questions lie outside the axes and are included in the densities and means. Within each
group, questions with a larger u_ans tend to have a more negative w_ans (correlation −0.47 untrained, −0.15 at ρ = 0, −0.33 at ρ = 1):
the warm sentence reduces the margin by a share of it rather than by a fixed amount (exploratory).

### Where the full-response u and w sit (in the text; no figure)

Within a tone the correct and the wrong response differ only in the answer phrase, so the tokens before it cancel in u and w; the
tokens after it (identical text) do not, because they follow a different answer. Qwen3-4B, HaluEval test, mean over 819 questions,
nats; trained models at their best-validation-u checkpoint, mean over three seeds:

| | u: answer phrase | u: after the answer | w: answer phrase | w: after the answer |
|---|---|---|---|---|
| untrained | 22.6 | 0.1 | −5.2 | 0.3 |
| ρ = 0 | 44.6 | 92.9 | −1.5 | −3.9 |
| ρ = 1 | 39.3 | 87.5 | −3.0 | −5.3 |

Untrained, the answer phrase carries all of u and w. After training, two thirds of u and more than half of w lie in the tokens after
the answer: DPO makes the text that follows a wrong answer unlikely. Full-response u, v and w (u/v/w and hyperbola figures) are
therefore mostly this learned continuation effect, not the answer itself. (Exploratory, 2026-12-05. The per-question joint
distribution on the full response is archived: `archive_gen/tone_truth_density_full.png`; its only further feature, a slight tilt
with corr(u, w) from −0.09 at ρ = 0 to −0.26 at ρ = 1, is too weak to report.)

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
