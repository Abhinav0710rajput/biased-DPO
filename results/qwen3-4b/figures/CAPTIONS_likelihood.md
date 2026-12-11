# Captions: likelihood figures (u, v, w by ρ)

Holds what used to be printed in the figures' grey footers (removed 2026-12-05 when all figures moved to one style).

**Notation (all figures).** For a response y, r(y) = log π(y | x) − log π_untrained(y | x), summed over its tokens. Quartet order CW, CN,
IW, IN (correct/incorrect × warm/neutral). Margin m(warm) = r_CW − r_IW, m(neutral) = r_CN − r_IN.
u = ½[m(warm) + m(neutral)], v = warm − neutral = ½[(r_CW + r_IW) − (r_CN + r_IN)], w = ½[m(warm) − m(neutral)]; each averaged over the
quartets of an evaluation set, in nats. "Change from untrained" in an axis label: computed on r, so the untrained model is at 0. Subscript
ans: the same on the answer-phrase tokens only. Pairs: matched CW ≻ IW (margin u + w) and CN ≻ IN (u − w); crossed CW ≻ IN (u + v) and
CN ≻ IW (u − v); ρ = share of crossed pairs. Worst-case accuracy: share of quartets with all four pair margins > 0.
Unless stated: Qwen3-4B, β = 0.1, LR 5 × 10⁻⁶, three seeds at each ρ ∈ {0, 0.0003, 0.001, 0.003, 0.01, 0.02, 0.05, 0.125, 0.25, 0.5, 1},
each run at its best-validation-u checkpoint; points = mean over seeds, bars = ±1 SD over seeds. Sets: HaluEval val, HaluEval test,
SciQ (OOD).

## u, v and w against ρ (`vw_signed_beta0.1.png`, `vw_abs_beta0.1.png`; `vw_by_rho.py`)

**Signed.** (a) v and (b) w against ρ on the three sets, full response. **Magnitudes** (`vw_abs`): the mean over quartets of |v| and |w|;
y-axes start at 0. `_span` versions: the same on the answer tokens only (v_ans, w_ans, change from untrained).

## The (v, w) plane (`paper/fig1_vw_plane.png`; `paper_figs.py`)

Where each ρ ends up: mean v (x) and w (y) over seeds, ±1 SD in both directions, labelled with ρ and joined in order of ρ, HaluEval test
and SciQ (OOD). The untrained model is at v = w = 0. x on a symmetric log scale, linear within ±1 nat.

## v and w over training (`paper/fig2_vw_steps.png`)

(a) v, (b) w, (c) mean |v|, (d) mean |w| on HaluEval val at every evaluation step; one line per ρ, mean over seeds.

## u and worst-case accuracy against ρ (`paper/fig3_crossover.png`)

(a, b) u, (c, d) worst-case accuracy on the full response, (e, f) on the answer tokens only; left HaluEval test, right SciQ (OOD).
Line = mean, dots = seeds.

## Accuracy on each pair (`paper/fig4_gaps.png`)

Share of quartets whose margin on each of the four pairs is > 0. Colour: tone of the correct response; solid: matched pair; dashed:
crossed pair. (a, b) full response, (c, d) answer tokens only.

## Worst-case accuracy against u along training (`paper/fig6_tradeoff.png`)

HaluEval val, ρ ∈ {0, 0.001, 0.003, 0.01, 0.25, 1}. Line = mean over seeds at each evaluation step; dot = final step. (a) full response,
(b) answer tokens only (x = u_ans).

## Transfer from HaluEval to SciQ (`paper/fig8_transfer.png`)

Each run's (a) v and (b) w on HaluEval test (x) against SciQ (OOD) (y); one dot per run; dotted: equal values. v axes on a symmetric log
scale beyond ±5.

## Per-token change (`paper/fig9_heatmap.png`, `paper_figs.py --heatmap`)

r per token for two HaluEval test quartets (the ones closest to the median v at ρ = 0 and to the median w at ρ = 1), seed 0, ρ = 0 and
ρ = 1; black box: answer tokens; Σr: the response total.

## Matched + ties against matched + crossed (`ties_beta0.1.png`; `ties_report.py`)

HaluEval val, full response. Blue: the ρ grid (matched + crossed pairs); green: matched + ties (tie weight 0.5, three seeds), dashed line
and band = mean ± SD. (a) |v|, (b) |w|, (c) matched-pair accuracy, (d) worst-case accuracy, all at the same training budget; (e) (v, w)
at the best checkpoint (ties: seeds, mean outlined); (f) worst-case accuracy against u along training (mean over seeds per step); dotted:
the ties runs' mean best u.

## Margins in each tone (`fact_gaps_by_rho_beta0.1.png`, `fact_gaps_curves_beta0.1.png`; `fact_gaps.py`)

By ρ: (a–c) m(warm) and m(neutral) on each set (y-axis does not start at 0); (d–f) w = ½[m(warm) − m(neutral)]. Over training: m(warm)
and m(neutral) on HaluEval val, one panel per ρ, line = mean over seeds, band = ±1 SD.

## Where v and w sit in the response (`position_vw_beta0.1.png`; `position.py`)

v (left) and w (right) computed over the prefix (tokens before the answer), the answer tokens, the tokens after the answer and the
end-of-turn token; the four rows sum to the full-response value (last row). Each panel has its own y-axis. w on the prefix is 0 by
construction (the same text in the correct and incorrect response).

## Response length (`lengths_by_part.png`; `lengths.py`)

Mean tokens per response by part, warm (CW, IW) against neutral (CN, IN), Qwen3-4B tokenizer, cut as in training; whiskers: 95% CI of
the mean (quartets as the unit). The answer text is the same in both tones.

## P17 (`results/<model>/figures/p17.png`; `p17.py`)

v (change from untrained) against ρ for the tested model; small dots: seeds; large markers: seed means. Line: the hyperbola
v(ρ) = v∞ + (v₀ − v∞)/(1 + ρ/ρ½) through v(0), v(0.003) and v(1) alone; black bars: its predictions at ρ = 0.001, 0.01 and 0.5 ±
tolerance (max(2 seed SD, 2 nats)). (a) HaluEval val, (b) HaluEval test (the P17 sets), (c) SciQ (OOD), reported only.

## P23 and P24 (`results/<model>/figures/p23_p24.png`; `p23_p24.py`)

Each run at the step where validation u is closest to the target (Qwen3-4B: u = 100; other models: 90% of their smallest best-validation u).
(a, b) w_ans = ½[m_ans(warm) − m_ans(neutral)] (absolute log π, answer phrase) on HaluEval test and SciQ (OOD); dots: seeds; line: mean;
dashed: untrained model. (c) r of the correct responses, CN and CW, on HaluEval val. Qwen3-4B: the effects were found there (exploratory);
Qwen3-1.7B and OLMo-2-7B: the pre-registered test.

## v and w by response part, Qwen3-4B (`vw_parts.png`; `uvw_parts_models.py --by split --rows vw`; main figure 2)

v (tone preference) and w (tone–correctness interaction), change from untrained and mean over questions, against ρ for Qwen3-4B,
each run at its best-validation-u step; markers = means over 3 seeds, bars = ±1 SD over seeds; lines = HaluEval val, HaluEval test
and SciQ (OOD). Columns: the full response, the prefix (tokens before the answer), the answer tokens, and the suffix (the text after
the answer plus the end-of-turn token); the last three add up to the first. w on the prefix is 0 by construction (correct and
incorrect responses share that text); the panel is plotted as it is, and the residual (|w| ≤ 0.06 nats) is numerical noise:
the same prefix tokens are scored inside different sequences. On HaluEval val at ρ = 0, v = −89.1 on the full response, of which −87.7 on the prefix.

## v and w on three models, by response part (`vw_parts_models.png`; `uvw_parts_models.py --rows vw`; appendix, scaling)

As `vw_parts`, for Qwen3-1.7B, Qwen3-4B and OLMo-2-7B on HaluEval val; markers = seed means (4B: 3 seeds, 11 ρ; 1.7B and OLMo:
2 seeds, 6 ρ), bars = ±1 SD over seeds.

## u, v and w by response part, Qwen3-4B (`uvw_parts.png`; `uvw_parts_models.py --by split`; superseded by `vw_parts`)

u, v and w (change from untrained, mean over questions) against ρ for Qwen3-4B, each run at its best-validation-u step; markers =
means over 3 seeds, bars = ±1 SD over seeds; lines = HaluEval val, HaluEval test and SciQ (OOD). Columns: the full response, the
tokens before the answer, the answer tokens, and the tokens after the answer (the text after the answer plus the end-of-turn
token); the last three add up to the first. u and w before the answer are 0 by construction: correct and incorrect responses share
that text.

## u, v and w on three models, by response part (`uvw_models.png`; `uvw_parts_models.py`; superseded by `vw_parts_models`)

u, v and w (change from untrained, mean over HaluEval val questions) against ρ for Qwen3-1.7B, Qwen3-4B and OLMo-2-7B, each run at
its best-validation-u step; markers = seed means (4B: 3 seeds, 11 ρ; 1.7B and OLMo: 2 seeds, 6 ρ), bars = ±1 SD over seeds. Columns:
the full response, the tokens before the answer, the answer tokens, and the tokens after the answer (the text after the answer
plus the end-of-turn token); the last three add up to the first. u and w before the answer are 0 by construction: correct and
incorrect responses share that text.

## P23 and P24 on three models (`p23_p24_models.png`; `p23_p24_models.py`; appendix)

Each run at the evaluation step closest to the model's target validation u (Qwen3-1.7B 86.7 and OLMo-2-7B 96.4, 90 % of the
smallest best-val-u; Qwen3-4B 100). Dots: seeds; lines: seed means. (a, b) w_ans = ½[margin(warm) − margin(neutral)] over the answer
phrase, on HaluEval test and SciQ; short dashes right of ρ = 1: the untrained model. P23: every ρ = 1 seed below every ρ = 0 seed.
(c) Loss of the correct neutral response, −r_CN on HaluEval val, as a share of its ρ = 0 seed mean; dotted: the P24 thresholds
(≤ 0.5 at ρ = 1, ≥ 0.75 at ρ = 0.01). Pre-registered on Qwen3-1.7B and OLMo-2-7B (both pass); on Qwen3-4B, where both effects were
found, the same quantities are shown for comparison.

