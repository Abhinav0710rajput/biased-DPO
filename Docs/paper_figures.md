f# Paper figures: main text and appendix (decided 2026-12-10)

Paths are under `results/`. 4B = Qwen3-4B; 1.7B = Qwen3-1.7B; OLMo = OLMo-2-7B-Instruct.

## Main text

| # | Section | Figure | Status |
|---|---|---|---|
| 1 | Tone-truth (motivation) | `qwen3-4b/figures/tone_truth` | exists |
| 2 | v, w by response part | `qwen3-4b/figures/vw_parts` (`uvw_parts_models.py --by split --rows vw`): Qwen3-4B, 2 × 4, rows v and w against ρ, columns full response / prefix / answer / suffix, lines = HaluEval val, test, SciQ | exists (2026-12-11; replaces `uvw_parts`, which was too large) |
| 3 | Hyperbola | `qwen3-4b/figures/hyperbola/fig1_hyperbola` | exists |
| 3b | Hyperbola across model scales | `qwen3-4b/figures/hyperbola/fig5_models`: (a) the P17 curve per model, fixed by ρ = 0, 0.003, 1, predicting the other ρ (pre-registered on 1.7B and OLMo, a check on 4B); (b) collapse onto 1/(1 + ρ/ρ½) with full fits | exists (panel a changed 2026-12-10) |
| 4 | Hyperbola, mechanism | `qwen3-4b/figures/hyperbola/fig3_mechanism` | exists |
| 5 | Forced-prefix generation | `qwen3-4b/figures/gen_gap_cloud` (warm-opener accuracy penalty per question, before and after training) | exists (chosen 2026-12-10) |
| 6 | Drift frontier | `qwen3-4b/figures/drift_frontier/fig1_frontier_4b` (`drift_frontier_figs.py`): Qwen3-4B observed frontier and smooth form, with the fitted parameters and R² | exists (2026-12-11); main |
| — | Ties | table or text, no figure | — |

Scaling: shown as a figure in the main text for the hyperbola (figure 3b). For v and w the three-model figure (`vw_parts_models`, same 2 × 4 layout) is in the appendix and the main text states the result in a sentence, pointing to it.

## Appendix

| Section | Figures |
|---|---|
| u, v, w (4B, `qwen3-4b/figures/paper/`), by priority | 1. `fig8_transfer` (SciQ) · 2. `fig3_crossover` · 3. `fig2_vw_steps` · 4. `fig4_gaps` · 5. `fig6_tradeoff` · 6. `fig1_vw_plane` · 7. `fig9_heatmap`; then `vw_signed`, `vw_abs`, `vw_*_span`, `fact_gaps_by_rho`, `fact_gaps_curves`, `position_vw` (finer split: after-answer text and end-of-turn token separate), `lengths_by_part` |
| Hyperbola | `fig2_time_course`, `fig4_budget`, `figA1_position_apx`, `figA2_w_scale_apx`, `figA3_adam_apx`; P26 (IPO, void) and P27 (SimPO, fails) as text |
| Generation | `gen_collateral` (free-answer accuracy and similarity: the no-accuracy-cost check), `gen_opener_robustness`, `gen_failure_modes` |
| Ties | `ties_beta0.1` |
| Tone-truth | `tone_truth_rho`, `tone_truth_margins`, `tone_truth_density` |
| Controls | `controls/control_warmth`, `qwen3-4b/figures/control_margins`, `openers/opener_scores` |
| Scaling | `qwen3-4b/figures/vw_parts_models` (`uvw_parts_models.py --rows vw`; v, w by response part, three models, HaluEval val; referred to from the main text); `p17` per model (4B, 1.7B, OLMo; kept as figures, they show the pre-registered checks); `qwen3-4b/figures/p23_p24_models` (`p23_p24_models.py`; the three per-model `p23_p24` figures merged) |
| Drift frontier | `fig1_frontier_models` (three models), `fig2_objectives` (DPO, ties, IPO, SimPO on the 4B drift plane), `fig3_cross_seed`; SimPO comparison as a table (`Docs/drift_frontier.md` §9) |

Ranking of the 4B `paper/` figures: cut from the bottom if pages run short.

## Not used in the paper (kept in the repo)

- Per-model `paper/` figures for 1.7B and OLMo.
- `position_vw`, `vw_signed`, `vw_abs`, `vw_signed_span`, `vw_abs_span` for 1.7B and OLMo (`vw_parts_models` covers them).
- `uvw_parts` and `uvw_models` (3 × 4 with u; superseded 2026-12-11 by the 2 × 4 `vw_parts` and `vw_parts_models`; u by part is
  still in their json, e.g. most of u sits after the answer).

## To do

1. ~~Build main figure 2~~ (done 2026-12-10 as `uvw_parts`; replaced 2026-12-11 by the 2 × 4 `vw_parts`, with `vw_parts_models` in the appendix).
2. ~~Merge `p23_p24` for the three models~~ (done 2026-12-10, `p23_p24_models`).
3. ~~4B-only frontier figure~~ (done 2026-12-11: `fig1_frontier_4b`; `fig2_objectives` in the appendix).
4. ~~Choose the generation figure~~ (done 2026-12-10: `gen_gap_cloud` main, `gen_collateral` appendix).

## Writing rules (decided 2026-12-10)

- Every dataset (the HaluEval quartets, the SciQ OOD quartets, the control sentences, the openers) gets a few lines on how it
  was built where it is first mentioned in the main text after the abstract, with full detail in the appendix.
- No citations in the abstract.
