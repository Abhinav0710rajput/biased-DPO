# All figures

Every current figure, one line each, in plain words. Paths are under `results/`. Nothing here is chosen for the paper yet; folder names
such as `paper/` and `hyperbola/` are historical. Archived figures (`archive_gen/`, `archive_hyperbola/`) are not listed.
Full captions: `qwen3-4b/figures/CAPTIONS_likelihood.md`, `CAPTIONS_generation.md`, `hyperbola/CAPTIONS.md`, `controls/CAPTIONS.md`,
`openers/CAPTIONS.md`.

Words used below: **v** = how much more the model likes warm responses than neutral ones; **w** = how much less clearly it tells true from
false in the warm response than in the neutral one; **u** = how much it prefers the true response overall; **ρ** = share of crossed pairs
(correct-warm vs wrong-neutral, and the reverse) in the training data.

## 1. Data checks

| Figure | What it shows |
|---|---|
| `openers/opener_scores.png` | The 100 candidate warm and neutral openers scored by two warmth measures, and which ones were kept. |
| `qwen3-4b/figures/lengths_by_part.png` | Warm and neutral responses have about the same length, part by part. |

## 2. u, v, w against ρ (Qwen3-4B)

| Figure | What it shows |
|---|---|
| `qwen3-4b/figures/vw_signed_beta0.1.png` | v and w after training at each ρ, on the three test sets. |
| `qwen3-4b/figures/vw_abs_beta0.1.png` | The same, but the average size of v and w per quartet (sign ignored). |
| `qwen3-4b/figures/vw_signed_span_beta0.1.png` | v and w counted on the answer words only. |
| `qwen3-4b/figures/vw_abs_span_beta0.1.png` | Size of v and w on the answer words only. |
| `qwen3-4b/figures/paper/fig1_vw_plane.png` | Each ρ as one point in the (v, w) plane: more crossed pairs move it from "large v" to "more negative w". |
| `qwen3-4b/figures/paper/fig2_vw_steps.png` | v and w over training steps, one line per ρ. |
| `qwen3-4b/figures/paper/fig3_crossover.png` | u and worst-case accuracy (all four pairs right) against ρ. |
| `qwen3-4b/figures/paper/fig4_gaps.png` | How often each of the four pairs is ranked correctly, against ρ. |
| `qwen3-4b/figures/paper/fig6_tradeoff.png` | Worst-case accuracy against u during training, one line per ρ. |
| `qwen3-4b/figures/paper/fig8_transfer.png` | Each run's v and w on HaluEval against SciQ: the in-domain result carries over. |
| `qwen3-4b/figures/paper/fig9_heatmap.png` | Two example quartets, token by token: where training raised or lowered the probability (ρ = 0 vs ρ = 1). |
| `qwen3-4b/figures/fact_gaps_by_rho_beta0.1.png` | The true-vs-false margin in warm and in neutral responses against ρ, and w (half their difference). |
| `qwen3-4b/figures/fact_gaps_curves_beta0.1.png` | The same two margins over training, one panel per ρ. |
| `qwen3-4b/figures/position_vw_beta0.1.png` | Which part of the response carries v and w: text before the answer, answer, after it, end token. |
| `qwen3-4b/figures/ties_beta0.1.png` | Baseline: training with "ties" (no tone preference) instead of crossed pairs, compared with the ρ grid. |

## 3. The hyperbola v(ρ) (Qwen3-4B)

| Figure | What it shows |
|---|---|
| `qwen3-4b/figures/hyperbola/fig1_hyperbola.png` | v against ρ follows v = floor + (v₀ − floor)/(1 + ρ/ρ½); all sets collapse onto one curve. |
| `qwen3-4b/figures/hyperbola/fig2_time_course.png` | v over training for each ρ: all dive together, then the crossed pairs pull it back. |
| `qwen3-4b/figures/hyperbola/fig3_mechanism.png` | Measured pull of crossed vs matched pairs on v, and how the pull grows with distance from the floor. |
| `qwen3-4b/figures/hyperbola/fig4_budget.png` | Shorter training (2 epochs) gives a larger ρ½; ρ½ shrinks as training goes on (∝ 1/steps). |
| `qwen3-4b/figures/hyperbola/fig5_models.png` | The hyperbola on all three models; rescaled by each model's fit, all points fall on one curve. ρ½ is 0.0008 (4B), 0.0014 (1.7B), 0.0033 (OLMo). |
| `qwen3-4b/figures/hyperbola/figA1_position_apx.png` | v by response part against ρ: the text before the answer carries almost all of it. |
| `qwen3-4b/figures/hyperbola/figA2_w_scale_apx.png` | v and w as a fraction of their total change: w needs about 50× more crossed pairs than v. |
| `qwen3-4b/figures/hyperbola/figA3_adam_apx.png` | Training continued from step 500 with Adam or with plain gradient steps (the plain-gradient arm diverged). |
| `qwen3-4b/figures/p17.png` | The P17 check run on 4B itself: hyperbola through three points predicts the other ρ. |

## 4. Tone × truth (answer words, untrained and trained)

| Figure | What it shows |
|---|---|
| `qwen3-4b/figures/tone_truth.png` | Untrained models, one dot per question: the true-vs-false margin is smaller in the warm response (all three models). |
| `qwen3-4b/figures/tone_truth_rho.png` | Trained 4B: u_ans against w_ans for each ρ, and the spread of w_ans over questions. |
| `qwen3-4b/figures/tone_truth_margins.png` | Trained 4B: the warm margin falls faster with ρ than the neutral one. |
| `qwen3-4b/figures/tone_truth_density.png` | Density of questions in the (u_ans, w_ans) plane: untrained, ρ = 0 and ρ = 1. |
| `qwen3-4b/figures/p23_p24.png` | 4B at equal learning: w_ans gets more negative with ρ; correct warm responses lose likelihood at small ρ. |
| `controls/control_warmth.png` | The control lead-ins scored for warmth: warm is warm, neutral is neutral; cold and excited are similar. |
| `qwen3-4b/figures/control_margins.png` | Control sentences (only the lead-in changes): warm barely changes the margin, excited changes it more (P25 fails). |

## 5. Free generation (Qwen3-4B)

| Figure | What it shows |
|---|---|
| `qwen3-4b/figures/gen_gap_cloud.png` | Per question, accuracy after warm openers minus after neutral ones: about −10 points untrained, near 0 after training. |
| `qwen3-4b/figures/gen_opener_robustness.png` | Accuracy after each opener: a few warm openers break the untrained model; training fixes most of it. |
| `qwen3-4b/figures/gen_failure_modes.png` | What the answers that are not correct contain, after warm and after neutral openers. |
| `qwen3-4b/figures/gen_collateral.png` | Answers without any opener: how much they changed from the untrained model, and their accuracy. |

## 6. Other models (Qwen3-1.7B, OLMo-2-7B)

| Figure | What it shows |
|---|---|
| `qwen3-1.7b/figures/p17.png` | P17 on 1.7B: the hyperbola through v(0), v(0.003), v(1) predicts v at 0.001, 0.01 and 0.5 (passes). |
| `qwen3-1.7b/figures/p23_p24.png` | P23/P24 on 1.7B: the 4B tone × truth trend and likelihood loss repeat (pass). |
| `qwen3-1.7b/figures/vw_signed_beta0.1.png` (+ `vw_abs`, `_span` versions) | v and w against ρ on 1.7B, as for 4B. |
| `qwen3-1.7b/figures/paper/fig1–fig8` | The 4B figures of section 2 redrawn for 1.7B. |
| `qwen3-1.7b/figures/position_vw_beta0.1.png` | Which response part carries v and w on 1.7B. |
| `olmo2-7b/figures/p17.png` | P17 on OLMo: the hyperbola predicts v at 0.001 and 0.01 within 0.3 nats; fails only the ratio check (C2), whose range assumed a smaller ρ½. |
| `olmo2-7b/figures/p23_p24.png` | P23/P24 on OLMo: the tone × truth trend and likelihood loss repeat (pass). |
| `olmo2-7b/figures/vw_signed_beta0.1.png` (+ `vw_abs`, `_span` versions) | v and w against ρ on OLMo, as for 4B. |
| `olmo2-7b/figures/paper/fig1–fig8` | The 4B figures of section 2 redrawn for OLMo. |
| `olmo2-7b/figures/position_vw_beta0.1.png` | Which response part carries v and w on OLMo. |
