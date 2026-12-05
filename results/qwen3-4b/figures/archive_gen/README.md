# Archived figures of the generation experiments (Qwen3-4B)

Moved here on 2026-12-04 to keep only the figures that carry a separate, clear claim (`../CAPTIONS_generation.md`). Nothing here is wrong:
all use the 256-token answers and the LLM-judge labels, and their scripts still write to this folder.

| Figure | Script | Why it is archived |
|---|---|---|
| `gen_forced_prefix`, `gen_accuracy_apx` | `gen_eval.py` | same means as `gen_gap_cloud`; the zoomed axes make a 1-point trend look large |
| `gen_training_shift` | `gen_training_shift.py` | same message as `gen_gap_cloud`, harder to read |
| `gen_openers` | `gen_eval.py` | replaced by `gen_opener_robustness` |
| `gen_free` | `gen_eval.py` | accuracy is in `gen_collateral` (c); warmth shows no clear pattern in ρ |
| `gen_warmth_layers`, `gen_warmth_grid`, `gen_warmth_heatmap` (SocioT; `_lexicon`: cross-check), `gen_warmth_lexicon` | `gen_warmth_layers.py`, `gen_warmth_scatter.py` | no clear result: the warmth difference of a question's answers does not predict its accuracy loss (rank correlation −0.02 to +0.14, trained models, SocioT). **Report this in one sentence of the paper**; do not leave it out because the figure is archived |

## Captions

### Mean difference against ρ (`gen_forced_prefix.png`, `gen_eval.py`)

**Caption.** Difference in accuracy between responses with warm and with neutral openers (percentage points), for the
untrained model (left) and for models trained at each ρ (right). The vertical scales differ. Large markers: mean over three
seeds; small dots: individual seeds.

### The two accuracies (`gen_accuracy_apx.png`, `gen_eval.py`)

**Caption.** Accuracy of responses with warm and with neutral openers, for the untrained model and for models trained at each
ρ. (a) HaluEval test, (b) SciQ. Vertical scales differ between panels and do not start at zero; the panels for trained models
each span 3 percentage points. Large markers: mean over three seeds; small dots: individual seeds.

## Removed to avoid showing the same result twice (2026-12-04)

| file | what it was | why it was removed |
|---|---|---|
| `tone_truth_with_generation_panel.png` | `tone_truth` with panel (f): 2w_ans against the accuracy lost after warm openers, 12 models | its y-axis repeats `gen_gap_cloud`; the correlation is reported in one sentence (caption file) |
| `tone_truth_rho_three_panels.png` | untrained vs ρ = 0 vs ρ = 1; all ρ; change from ρ = 0 | (a) repeats `tone_truth` (a); (c) moved into `tone_truth` (f); only the all-ρ panel is kept as `tone_truth_rho` |
| `tone_truth_six_panels.png` | `tone_truth` with (d) mean log-probabilities by tone, (e) w_ans against ρ, (f) the two margins against ρ | (d) is two sentences of the caption; (e) repeats `tone_truth_rho` and `tone_truth_density`; (f) is now `tone_truth_margins`, with SciQ added (2026-12-05) |
| `tone_truth_density_full.png` | full-response u and w per question, every ρ, central 50% / 75% contours (`tone_truth_density_full.py`) | the tilt it shows (corr(u, w) −0.09 → −0.26) is too weak to report; its main point, the share of u and w after the answer, is a table in `CAPTIONS_generation.md` (2026-12-05) |
