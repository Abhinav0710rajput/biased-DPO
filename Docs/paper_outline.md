# Paper outline (decided 2026-12-10)

Title: **A Thousandth of the Pairs: A Hyperbolic Law for Tone Bias in DPO** (final).
Paper: `../NLP-paper/acl_latex.tex` (always pull before and push after; also edited on Overleaf).
Format: course submission held to ACL standard, 6–8 pages of main text before references, appendix unlimited.
Figures: exactly as decided in `Docs/paper_figures.md` (main text and appendix); they can be cut later if pages run
short. The Floats column below only says which section discusses each main-text figure.

The thread through the whole paper: matched margins are u ± w and crossed margins u ± v, so **matched pairs
constrain only w and crossed pairs only v**. Every result section points back to this identity (Section 3.3).

## Main text (about 8.2 pages before cuts, about 3 of them figures and tables)

| # | Section | Contents | Floats | Pages |
|---|---|---|---|---|
| 1 | Introduction | Preference data mixes tone with correctness. Our design keeps the responses fixed and changes only the pairing. The surprise: an objective that is exactly blind to tone still learns a strong neutral preference. The law (0.08% crossed pairs halve it on Qwen3-4B), the three-run recipe, the pre-registered tests on two more models. What crossed pairs cannot fix. Four contributions. | — | 1.0 |
| 2 | Related Work | Bias in preference data: style, length, spurious features (Moya, Wang, Le, Xiao, Pan). DPO training dynamics and likelihood displacement (Razin, Yamamoto, Ren & Sutherland). Warmth and personas (Ibrahim; Words of Warmth lexicon; HumT). DPO variants (IPO, SimPO). | — | 0.5 |
| 3 | Quartet DPO | 3.1 Data: how the HaluEval quartets were built (LLM rewrite, length matching, automatic checks, human audit, 9,513 quartets, grouped splits) and the SciQ OOD set, a few lines each. 3.2 Pairings: tone-matched and tone-crossed pairs, the crossed fraction ρ, the 50/50 balance that keeps tone from predicting the winner; ties as the baseline. 3.3 Contrasts: u, v, w and the u ± w / u ± v identity. 3.4 Training: three models, LoRA, learning rate (including the OLMo departure from the selection rule), β, ρ grid and seeds, checkpoint by best validation u, response parts. 3.5 Protocol: predictions committed to git before the runs; every result labelled pre-registered or exploratory. | — | 1.3 |
| 4 | Matched Pairs Teach a Tone Preference Anyway | At ρ = 0, v reaches −89 while u is 117. It sits before the answer (the warm openers); u sits after it. Same on val, test and SciQ. One-line explanation: early in training DPO lowers the probability of uncertain tokens ("squeezing", Ren & Sutherland), and warm openers have about 3× more of them; pointer to 6.1. The link is correlational and the paper says so. One sentence + appendix pointer for the three models. | `vw_parts` | 0.7 |
| 5 | The Tone Preference as a Function of ρ | Fit and ρ½; an exponential fits worse; u barely moves (117 → 115 at ρ = 0.01). P17: three runs predict the other points on 1.7B and OLMo (OLMo misses only the assumed range for ρ½). The recipe: choose ρ for a target v in advance. | `fig1_hyperbola`, `fig5_models` | 1.2 |
| 6 | Deriving the Law | Shows the derivation as it happened, failures included (table below). | `fig3_mechanism`; Table 2 accounts considered (`fig2_time_course`, `fig4_budget` are appendix figures, referenced from 6.1 and 6.3) | 1.6 |
| 7 | The Pairing Trilemma: Correctness, Tone Preference and Interaction | **Framed as a trilemma between three goals, not a ranking: a large correctness margin u, no tone preference (v ≈ 0), and no tone dependence of the correctness margin (w ≈ 0). No pairing reaches all three.** (1) The gap: in the dataset's warm responses models separate correct from wrong answers less clearly, in all three models (P25 limits the claim to how the responses are written, not warmth itself); the gap is 2·w on the answer tokens. (2) Matched pairs shrink it most (4B test −10.4 untrained → −3.3 at ρ = 0); crossed pairs leave more of it as ρ grows (−4.6 at 0.02, −6.1 at 1), on a ρ scale ~47× larger than v; always better than untrained (P23, pre-registered, holds on 1.7B and OLMo). (3) The three corners: matched only = large u, small w, large v; crossed (ρ ≈ 1%) = u kept (−2%), v −93%, w partly kept; ties = v and w removed, u halved (55 vs 115). (4) Ties lose no accuracy: pairwise accuracy at ceiling for all; worst-case accuracy ties ≥ crossed (val 0.990 vs 0.980) (T3). So which corner to prefer depends on whether a large margin (which predicts generation failures, AUC 0.88) or w ≈ 0 matters more; no generation on ties checkpoints. (5) Drift frontier (exploratory): the largest Δu reachable within a v-drift limit X and a w-drift limit Y; product of two sigmoids (R² 0.98 vs 0.60 for one combined limit), so the limits act jointly; cross-model check committed before the 1.7B/OLMo data were read. | `tone_truth` (main figure 1 in `paper_figures.md`, motivation); Table 1 ties vs ρ = 0.01 vs ρ = 1 (u, v, w, pairwise and worst-case accuracy); `fig1_frontier_4b` (main, decided 2026-12-11; `fig2_objectives` in the appendix) | 1.0 |
| 8 | Generation Under Forced Warm Openers | Setup: 25 warm openers, 256 tokens, LLM judge (κ = 0.75 vs human). Untrained model loses about 10 points; every trained model at most 1.4. The robustness comes from DPO training in general, not from crossed pairs (ρ = 0 is the most robust). u predicts which questions fail in generation (AUC 0.88). | `gen_gap_cloud` | 0.5 |
| 9 | Conclusion | The pairing recipe and its limits. | — | 0.3 |
| — | Limitations (not counted) | One style attribute; one writer model and one template set; DPO only; LoRA; models up to 7B; untested: KTO, SFT, the positive control (never run). | — | — |
| — | Ethics | Data written by an LLM; lexicon licence (scores only, lexicon not released). | — | — |

### Section 6 in detail (full derivation in Appendix E)

| Sub | Step | What it shows | Evidence |
|---|---|---|---|
| 6.1 | Probe the dynamics | Force probe: rate of change of held-out v under a plain gradient step on the matched-only (R_m) and crossed-only (R_c) loss. Two phases. Phase 1 (to step 100) is shared by every run: at step 0 the two gradients coincide (cosine 0.9995); DPO lowers uncertain pre-answer tokens, warm openers have 3× more (40% vs 14% with log π_ref < −4), so v drops to about −60 at every ρ ≤ 0.01. Phase 2: crossed pairs pull v back. | P14 (partly), P15 (24/24 checkpoints), `fig2_time_course` (appendix) |
| 6.2 | No Equilibrium Between Pair Types | Two opposing-component models (linear vs linear correction; constant late decrease vs linear correction, which even gave ρ½ ≈ 0.0010). They need a lasting downward pull late in training. A 256-quartet probe seemed to show one; with 1,024 quartets it was zero (the first was sampling error). Both rejected. | P16, P18 (pre-registered, failed) |
| 6.3 | Replacement: finite-time recovery | No equilibrium; v is still recovering when training stops. dd/dτ = −ρ c d^p; p = 2 gives the hyperbola exactly, p = 1 an exponential (misses by 13 nats). Distinguishing prediction: ρ½ ∝ 1/(τ − τ₁), so a shorter budget raises ρ½; an equilibrium leaves it fixed. | P21 (pre-registered): 2.9× predicted, 2.88× val / 2.99× test, `fig4_budget` (appendix) |
| 6.4 | Where p comes from | Rate = mobility × force. Force follows from DPO's logistic loss: linear for a small gap, steeper for a large one, softened by the spread in u; measured d^1.47 (one shared margin would give 51×, measured 4.65×). Mobility d^0.26, nonzero at d = 0, which rules out the curvature-only account (p = 2). Sum 1.73 = direct probe 1.73. | `fig3_mechanism` |
| 6.5 | From p = 1.73 to a hyperbola | p < 2 makes each quartet's curve slightly sharper; averaging over the quartet spread of ρ½ (log-SD 1.0) gives n ≈ 0.93 vs measured 0.98–1.03. | appendix figure |
| 6.6 | Testing scope by changing the loss | IPO (P26) void: v at ρ = 0 too small to measure a curve. SimPO (P27) failed: same force, but n ≈ 0.86. The force law does not set n alone; p is DPO's effective exponent. | P26, P27 |
| — | Table 2: accounts considered | Exponential (p = 1); one shared margin; curvature only; the two equilibrium forms. Each row: the account's prediction and the measurement that rejects it. | main text, compact |

Left out of the main text: the reduced simulation (code not in the repo, so not evidence) and P19/P20 on Adam
(inconclusive). Both go in the appendix with their status.

## Moved out of the main text (2026-12-11, to keep Sections 3 and 4 short)

| From | Content | To |
|---|---|---|
| 3.1 | Filters (yes/no, answers > 6 words, 9,224 left); warm/neutral writing rules; checks, model review, repair round; length-balance counts; split rule; SciQ filters and distractor draw; exact instruction; end-of-turn scoring | Appendix A (`app:data`) |
| 3.2 | Tie loss formula and its weight 0.5 | Appendix B (`app:training`) |
| 3.4 | LoRA, AdamW, clipping, schedule, precision, chat mode (Table `tab:hparams`); learning-rate sweep and rule incl. OLMo exception in full; evaluation schedule | Appendix B |
| 3.3 | Definitions of pairwise and worst-case accuracy | Section 7, next to the ties table (not yet written; text in the 2026-12-11 Section 3 draft) |
| 4 | Where u sits (answer 22.4, suffix 94.8 of 117.2 nats; end-of-turn token) | Appendix C (`app:uvw`) |

Kept in the main text: all ρ values, as Table `tab:grid` in Section 3.4 (inline set was badly formatted).

Accuracy definitions to reuse in Section 7: pairwise accuracy = fraction of the four correct-over-incorrect pairs in
which the correct response has the higher log-likelihood under the trained model; worst-case accuracy = fraction of
quartets in which all four pairs are ordered correctly.

## Appendix (written 2026-12-11; labels in acl_latex.tex)

- A. Dataset Construction (`app:data`): filters, writing, checks, review and repair, splits, yield table, audit, known regularities, input format.
- B. Training Details (`app:training`): hyperparameter table, learning-rate rule, evaluation, tie loss, additional runs (2 epochs, IPO, SimPO, β variants).
- C. Additional Analyses on Qwen3-4B (`app:uvw`): where u sits; 13 figures (vw signed/abs, span versions, vw plane, steps, crossover, pair accuracies, trade-off, transfer, heatmap, fact gaps, position, lengths).
- D. Other Models (`app:scaling`): vw_parts_models, P17 per model (3), p23_p24_models.
- E. Derivation of the Law (`app:derivation`, time course `app:hyperbola`): time course, probe validity, equilibrium accounts (P16, P18), training length (P21), response parts and w scale, Adam (P19, P20), other losses (P26, P27).
- F. Tie Training (`app:ties`): ties figure, T1–T3.
- G. Tone and Correctness (`app:tonetruth`): tone_truth_rho, margins, density; P25 control sentences (control_warmth, control_margins).
- H. Generation Details (`app:generation`): openings (opener_scores), checkpoints, judge, judge validation (human annotator), gen_collateral, gen_opener_robustness, gen_failure_modes, P22, AUC.
- I. Drift Frontier (`app:frontier`): definitions, form checks, F1–F5, fig1_frontier_models, fig2_objectives, fig3_cross_seed, SimPO table.
- J. Registered Predictions (`app:predictions`): table of P1–P27, T1–T3, F1–F5.

## Open

- **Abstract:** "warm phrasing narrows the likelihood gap between correct and incorrect answers" claims a warmth effect,
  which the P25 decision rules out. Proposed: "in the dataset's warm responses, models separate correct from incorrect
  answers less clearly". Not yet changed.
- **Figures (decided 2026-12-11):** follow `Docs/paper_figures.md` exactly; no new diagram for now; cut later if needed.
