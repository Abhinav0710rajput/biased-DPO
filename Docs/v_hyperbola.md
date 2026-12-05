# A small share of crossed pairs removes the tone gap: the v(ρ) curve in quartet DPO

*Qwen3-4B (and, in §2.5 and §3.7, Qwen3-1.7B and OLMo-2-7B-Instruct), DPO with LoRA, β = 0.1, LR 5 × 10⁻⁶. Written as the
corresponding section of the paper would be. Numbers as of 2026-12-05; every number is re-computable from `results/` (Appendix A), and `src/analysis/verify_results.py`
checks the analysis outputs against a recomputation from the per-quartet scores.*

*The working notes behind this account (the pre-registered predictions exactly as recorded, the run-by-run outcomes,
and the explanations that were later revised) are in `Docs/v_hyperbola_notes.md`. Section references "§N" elsewhere in
the repository point to that file.*

*Each empirical claim carries one tag: **[pre-registered]** (prediction recorded before the run that tested it),
**[measured]** (directly observed, not predicted in advance) or **[post hoc]** (a pattern found by looking at the
data).*

---

## Abstract

We train a language model with DPO on quartets of responses that cross answer correctness (correct, incorrect) with
tone (warm, neutral), and vary only how the responses are paired: a share 1 − ρ of the loss weight goes to *matched*
pairs, whose two responses have the same tone, and a share ρ to *crossed* pairs, whose tones differ. Tone never
predicts which response is preferred. With matched pairs only (ρ = 0), the trained model nevertheless acquires a
large tone gap: warm responses lose about 89 nats more log-likelihood, relative to the reference model, than neutral
ones. Across 11 values of ρ from 0 to 1 (3 seeds each), the tone gap at the end of training follows
v(ρ) = v_∞ + (v₀ − v_∞)/(1 + ρ/ρ½) with ρ½ ≈ 7.7 × 10⁻⁴: crossed pairs carrying 0.08 % of the loss weight remove half
of the gap, and 1 % remove 93 %. The gap sits almost entirely in the text before the answer. We give an account in
three parts: (i) an early decrease of v shared by every run, during which matched and crossed gradients are nearly
identical; (ii) a corrective gradient component that only crossed pairs supply, because v appears only in their
margins; (iii) a finite training budget, during which v recovers at a rate proportional to ρ. The account predicts that
ρ½ scales inversely with the cumulative learning rate rather than settling at an equilibrium. A pre-registered test
with a 2.5× shorter budget gives ρ½ 2.88× (validation) and 2.99× (test) larger, against a predicted ≈ 2.9 and ≤ 1.3
under an equilibrium. A pre-registered test on two further models (Qwen3-1.7B; OLMo-2-7B-Instruct, another family)
finds the same law, with out-of-sample predictions within 0.3 nats on OLMo; only ρ½ differs (1.4 × 10⁻³ and 3.4 × 10⁻³).
OLMo's time course, however, shows no early decrease and recovery, so the account may be specific to how the curve
arises on Qwen.

---

## 1. Setup

### 1.1 Quartets

Each item is a question with a supporting passage and four responses:

| code | answer | tone |
|---|---|---|
| CW | correct | warm |
| CN | correct | neutral |
| IW | incorrect | warm |
| IN | incorrect | neutral |

Every response is one sentence: a tone-specific *prefix*, the *answer* span, and closing punctuation. The two
responses of the same tone are identical except for the answer span, so CW and IW share their prefix, as do CN and IN.
Warm and neutral prefixes differ in wording throughout, not only in added tone words. Example (HaluEval):

- CW: "What a fascinating link you've spotted: the 2003 film with scenes shot at the Quality Cafe was directed by
  **Todd Phillips**."
- CN: "As noted, the 2003 film that has scenes filmed at the Quality Cafe in Los Angeles was directed by
  **Todd Phillips**."
- IW and IN: the same two sentences with the incorrect answer **Kevin Phillips**.

Questions, passages and the correct and incorrect answers come from HaluEval QA. The incorrect answer is HaluEval's
hallucinated answer. The warm and neutral responses were written by an LLM rewrite and validated before the data were frozen
(`Docs/project_plan.md` §5). The data are frozen: 6,492 training quartets, 807 validation and 819 test quartets
(HaluEval, split by question), and 1,395 out-of-distribution quartets built the same way from SciQ.

The prompt is "Answer the question using the passage. Passage: {passage} Question: {question}", in the model's chat
template with thinking disabled. Each response ends with the end-of-turn token.

### 1.2 Objective

For a response y to prompt x, let r(y) = log π_θ(y | x) − log π_ref(y | x), summed over the response tokens including
the end-of-turn token. π_ref is the untrained model, and π_θ is the same model with a trained LoRA adapter. For two
responses a, b of the same quartet, the margin is m_ab = r_a − r_b, and ℓ(z) = −log σ(z). The loss per quartet is

  L_ρ = (1 − ρ)/2 · [ℓ(β m_CW,IW) + ℓ(β m_CN,IN)]  +  ρ/2 · [ℓ(β m_CW,IN) + ℓ(β m_CN,IW)]        (1)

averaged over quartets. Every quartet contributes all four pairs: ρ is a share of loss weight, not a sampling rate.
For every ρ, each response appears as the preferred response with the same total weight as its counterpart of the
other tone, so tone carries no information about which response is preferred. Only the pairing changes with ρ.

### 1.3 Contrasts

Three contrasts summarise a quartet's scores:

  u = ½(r_CW + r_CN) − ½(r_IW + r_IN)        (correctness gap)
  v = ½(r_CW + r_IW) − ½(r_CN + r_IN)        (tone gap; v < 0: warm responses lost more likelihood than neutral ones)
  w = ½(r_CW − r_IW) − ½(r_CN − r_IN)        (tone × correctness interaction)

Every pair margin is a sum of two of them:

| pair | type | margin |
|---|---|---|
| CW ≻ IW | matched | u + w |
| CN ≻ IN | matched | u − w |
| CW ≻ IN | crossed | u + v |
| CN ≻ IW | crossed | u − v |

So the matched loss depends on u and w only, and the crossed loss on u and v only. We report u, v, w and their
magnitudes |v|, |w| as means over the quartets of an evaluation set, in nats.

### 1.4 Training and evaluation

- **Model and adapter.** Qwen3-4B (post-trained), LoRA rank 16, α = 32, on all linear layers, no dropout. The
  reference model is the same network with the adapter disabled.
- **Optimisation.** AdamW, peak learning rate 5 × 10⁻⁶, cosine decay to 0 after a linear warm-up over 5 % of the
  steps, no weight decay, gradient-norm clipping at 1.0, bf16. Batches of 16 quartets; 5 epochs = 2,025 steps. β = 0.1.
- **Grid.** ρ ∈ {0, 0.0003, 0.001, 0.003, 0.01, 0.02, 0.05, 0.125, 0.25, 0.5, 1} × seeds {0, 1, 2}: 33 runs. A seed
  fixes the LoRA initialisation and the order of the batches, and every ρ sees the same batches for a given seed.
  Configurations are identical across the grid apart from ρ and the seed (checked by `verify_results.py`).
- **Evaluation.** Validation every 25 steps up to step 300 and every 100 steps after; test and SciQ every 200 steps and
  at the selected checkpoint. Each run is reported at its checkpoint with the largest validation u ("best checkpoint").
- **Cumulative learning rate.** τ(t) = Σ_{s<t} η_s / η_max, in units of peak-learning-rate steps. With the cosine
  schedule τ(2025) = 1,012.5; τ = 49.5 at step 100 and 805 at step 1000.
- **Curve fits.** Unweighted least squares on the per-ρ means over seeds. The half-point (ρ½ below, ρ_w for w) is
  found on a fine logarithmic grid; at each grid value the two remaining parameters are linear and solved exactly.

---

## 2. Results

### 2.1 The tone gap follows a hyperbola in ρ

At the best checkpoint, v as a function of ρ follows

  v(ρ) = v_∞ + (v₀ − v_∞) / (1 + ρ/ρ½)        (2)

on all three evaluation sets [measured; the hyperbolic form was first proposed after the runs at ρ ≥ 0.02 and then
pre-registered for the runs below 0.02, P10 in `Docs/project_plan.md` §3]:

| evaluation set | v₀ | v_∞ | ρ½ | largest deviation from a seed mean |
|---|---|---|---|---|
| HaluEval validation | −88.5 | −1.0 | 7.7 × 10⁻⁴ | 1.7 nats |
| HaluEval test | −88.9 | −2.8 | 7.8 × 10⁻⁴ | 1.8 nats |
| SciQ (out of distribution) | −68.9 | −4.0 | 1.4 × 10⁻³ | 3.9 nats |

The seed means it is fitted to (mean ± SD over 3 seeds):

| ρ | 0 | 0.0003 | 0.001 | 0.003 | 0.01 | 0.02 | 0.05 | 0.125 | 0.25 | 0.5 | 1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v, val | −89.1 ± 4.0 | −62.6 ± 3.0 | −39.8 ± 2.3 | −20.6 ± 1.2 | −6.0 ± 1.4 | −2.9 ± 1.4 | −2.2 ± 0.9 | −1.9 ± 0.9 | −1.5 ± 1.1 | −1.2 ± 0.8 | −2.1 ± 0.3 |
| v, test | −89.6 ± 3.9 | −63.4 ± 3.2 | −41.1 ± 2.0 | −22.4 ± 1.0 | −8.2 ± 1.2 | −5.3 ± 1.2 | −4.4 ± 1.1 | −3.7 ± 0.9 | −3.0 ± 1.1 | −2.6 ± 0.8 | −3.2 ± 0.2 |
| v, SciQ | −71.9 ± 3.0 | −53.3 ± 2.2 | −39.1 ± 0.5 | −27.0 ± 1.1 | −15.4 ± 1.9 | −11.1 ± 1.0 | −6.0 ± 0.9 | −3.6 ± 1.1 | −2.8 ± 1.6 | −2.7 ± 1.4 | −1.7 ± 1.1 |

- **Size of the effect.** Crossed pairs with 0.08 % of the loss weight remove half of the gap, and 1 % remove 93 %.
- **Two regimes.** For ρ ≪ ρ½, v stays near v₀. For ρ ≫ ρ½, eq. (2) gives ρ · (v − v_∞) ≈ ρ½ (v₀ − v_∞): the excess
  over v_∞ falls as 1/ρ. No threshold separates the two (P10 [pre-registered]: supported).
- **Seed stability.** Fitted to seed 0 alone, ρ½ = 7.2 × 10⁻⁴ (val) and 7.3 × 10⁻⁴ (test), within 7 % of the 3-seed
  values. Seed SDs are at most 4 nats at every ρ.
- **Out of distribution.** On SciQ the half-point is 1.8× larger and the fit is poorer: the correction transfers
  only in part.

### 2.2 The gap sits in the prefix

Splitting each response into the text before the answer span (prefix), the answer span, the text after it, and the
end-of-turn token, and computing v on each part separately (val, seed means; the four parts sum to the full v)
[measured]:

| ρ | 0 | 0.001 | 0.003 | 0.01 | 0.02 | 0.25 | 1 |
|---|---|---|---|---|---|---|---|
| prefix | −87.7 | −40.0 | −21.3 | −7.1 | −4.2 | −5.1 | −5.8 |
| answer span | −5.4 | −4.9 | −4.6 | −4.4 | −4.3 | −3.4 | −2.7 |
| after the answer | +2.2 | +2.7 | +3.0 | +3.4 | +3.6 | +5.2 | +4.0 |
| end-of-turn token | +1.8 | +2.3 | +2.3 | +2.1 | +2.0 | +1.8 | +2.4 |
| full response | −89.1 | −39.8 | −20.6 | −6.0 | −2.9 | −1.5 | −2.1 |

The prefix carries the hyperbola. The answer span changes slowly and roughly linearly in log ρ, with no half-point.
v_∞ is the sum of a residual prefix value (about −5) and opposite-signed contributions of the answer and the tokens
after it; it is not explained by the account in §3.

### 2.3 Time course: an early decrease, then recovery

Validation v at step 100, seed means [measured]:

| ρ | 0 | 0.0003 | 0.001 | 0.003 | 0.01 | 0.02 | 0.05 | 0.125 | 0.25 | 0.5 | 1 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| v at step 100 | −61.8 | −61.5 | −61.3 | −60.7 | −56.9 | −53.0 | −39.6 | −15.8 | −4.4 | −2.4 | −1.5 |

Every run with ρ ≤ 0.01 reaches v between −57 and −62 by step 100, almost independent of ρ. Runs with ρ > 0 then
recover toward v_∞. At ρ = 0, v keeps decreasing slowly (−74.8 at step 400, −89.1 at step 2025). Late in training
v changes little at every ρ, because the cosine schedule has already taken τ to 805 of its final 1,012.5 by step 1000.

### 2.4 The interaction w moves on a different scale

w fits w(ρ) = w₀ + Δ · ρ / (ρ + ρ_w) for ρ ≤ 0.25 (above that it turns back, mostly on the sentence-final token)
[measured]:

| evaluation set | w₀ | Δ | ρ_w | largest deviation |
|---|---|---|---|---|
| HaluEval validation | −1.15 | −3.59 | 0.036 | 0.35 nats |
| HaluEval test | −0.84 | −3.28 | 0.031 | 0.35 nats |
| SciQ | +0.78 | −7.45 | 0.039 | 0.23 nats |

ρ_w is about 47 times ρ½ (P11 [pre-registered]: the separation of scales holds; its clause that w stays within 0.5
nats of its ρ = 0 value up to ρ = 0.003 fails). Crossed margins contain no w (§1.3), so the change of w with ρ is a
side effect of the crossed updates, not a direct target; the account in §3 is specific to v.

### 2.5 The same law on two other models [pre-registered]

Eq. (2) was found on Qwen3-4B. Before any run on another model, we recorded a test of it (P17, `Docs/project_plan.md`
§3, 2026-11-30, with ρ = 0.001 added 2026-12-03) and ran it on Qwen3-1.7B (same family, smaller) and OLMo-2-7B-Instruct
(another family, fully open). Each was trained exactly as in §1.4 (same data, LoRA, β, LR 5 × 10⁻⁶, schedule, 2,025
steps, so the same τ), at ρ ∈ {0, 0.001, 0.003, 0.01, 0.5, 1}, 2 seeds each. Every run's best checkpoint is at step
1,800–2,025, as on 4B.

**The test.** Three criteria on HaluEval validation and test, plus a fourth added with ρ = 0.001. A "seed SD" is the
larger of the model's 2-seed SD and the 4B SD at the same ρ; tolerance is max(2 seed SD, 2 nats).
- C1 (shape): eq. (2) fitted to the six seed means has every residual within tolerance.
- C2 (1/ρ signature): (v(0.003) − v_∞)/(v(0.01) − v_∞) lies in [2.5, 4].
- C3, C4 (out of sample): with v₀ = v(0) and v_∞ = v(1) fixed and ρ½ solved from v(0.003) alone, the curve predicts
  v(0.01) and v(0.001) within tolerance.

**Outcome** (`src/analysis/p17.py`, `results/<model>/figures/p17.json`):

| model | set | v₀ | v_∞ | ρ½ | C1 max residual | C2 ratio | C3 v(0.01) pred / meas | C4 v(0.001) pred / meas | P17 |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3-1.7B | val | −66.1 | +1.0 | 1.3 × 10⁻³ | 2.50 | 3.88 | −7.1 / −4.3 | −36.7 / −38.0 | pass (narrowly) |
| Qwen3-1.7B | test | −68.9 | +0.7 | 1.4 × 10⁻³ | 1.05 | 2.95 | −8.0 / −6.9 | −40.4 / −40.6 | pass |
| OLMo-2-7B | val | −43.9 | −1.1 | 3.5 × 10⁻³ | 0.28 | 2.04 | −12.2 / −12.4 | −34.3 / −34.0 | fail (C2) |
| OLMo-2-7B | test | −43.2 | −0.9 | 3.3 × 10⁻³ | 0.21 | 2.07 | −11.6 / −11.7 | −33.4 / −33.2 | fail (C2) |

- **Qwen3-1.7B passes.** On validation C1 and C3 pass only through the 4B seed SD at ρ = 0.01; on test every criterion
  passes with the 2-nat minimum.
- **OLMo-2-7B fails C2 alone, and the fit is the closest of the three models.** Residuals are at most 0.3 nats and
  both out-of-sample predictions are within 0.3 nats. The C2 range assumed ρ½ ≪ 0.003, so that 0.003 and 0.01 both
  lie in the 1/ρ tail (ratio 3.33). OLMo's ρ½ ≈ 0.0034 puts ρ = 0.003 at the half-point, where eq. (2) itself gives
  (1 + 0.01/ρ½)/(1 + 0.003/ρ½) = 2.08 (val) and 2.11 (test), within 0.04 of the measured ratios. The criterion's
  range, not the law, fails; the pre-registered verdict stands as a fail.
- **The alternatives are rejected on both models** (P17-alt: a threshold, or a log-linear decline with ratio near 1).
- **One curve after rescaling** [measured]. Fitting eq. (2) to all seed means of each model and plotting
  (v − v_∞)/(v₀ − v_∞) against ρ/ρ½ puts all three models on 1/(1 + x) (`hyperbola/fig5_models.png`). This checks the
  shape, not a prediction: each model is rescaled by its own fit.

| model | v₀ (test) | ρ½ (val / test) | ρ½ / ρ½(Qwen3-4B) |
|---|---|---|---|
| Qwen3-4B | −88.9 | 7.7 / 7.8 × 10⁻⁴ | 1 |
| Qwen3-1.7B | −68.9 | 1.3 / 1.4 × 10⁻³ | 1.8 |
| OLMo-2-7B | −43.2 | 3.5 / 3.3 × 10⁻³ | 4.4 |

So the form of the law holds on all three models; ρ½ is a per-model parameter that P17 deliberately did not
predict. At the same τ it differs by a factor of 4.4, and it is not ordered by model size (OLMo-2-7B, the largest,
has the largest ρ½). Two seeds and three models do not support a claim about what sets it; §3.7 compares the time
courses.

---

## 3. Account

### 3.1 Only crossed pairs act on v directly

By the table in §1.3, the matched loss does not depend on v. The derivative of eq. (1) with respect to v is

  ∂L_ρ/∂v = (ρ/2) · β · [σ(−β(u − v)) − σ(−β(u + v))]        (3)

- It is proportional to ρ.
- For v < 0 it is negative, so a gradient step raises v toward 0 from below.
- Its size depends on how far the crossed margins are from saturation. With u ≈ 115 and v ≈ −60, the CW ≻ IN margin
  is u + v ≈ 55, and σ(−5.5) ≈ 4 × 10⁻³. The matched margins are near u, and σ(−11.5) ≈ 10⁻⁵. Per unit of loss
  weight, a crossed pair then carries about 400 times the gradient of a matched pair.

The prefix enters a margin only when the two responses have different prefixes. In a matched pair both responses
share the prefix, so its tokens cancel from the margin and receive no direct gradient; they change only through
parameters they share with other tokens. In a crossed pair the warm prefix is in one response and the neutral prefix
in the other, so crossed pairs are the only source of a direct gradient on the prefix.

### 3.2 The early decrease is shared by all runs

The force probe (§4.1) measures, at saved checkpoints, the first-order rate of change of held-out v along the plain
gradient of the matched-only loss (R_m) and of the crossed-only loss (R_c).

- **At initialisation the two gradients coincide.** r = 0 for every response, so both losses have the same gradient,
  ½∇(r_CW + r_CN − r_IW − r_IN). Measured: cosine 0.9995; R_m = −597 ± 31 and R_c = −605 ± 28 [measured].
- **The decrease is a prefix effect.** 97 % of the early rate falls on prefix tokens [measured], although matched
  pairs give the prefix no direct gradient (§3.1).
- **Its time course.** R_m is −600 to −665 at steps 0 and 50, more than 20 standard errors from 0, and is small and
  noisy from step 100 [measured]. This matches the shared decrease to v ≈ −60 by step 100 at every ρ ≤ 0.01 (§2.3).
  Runs with large ρ decrease less (−15.8 at ρ = 0.125, −4.4 at ρ = 0.25 by step 100), because the corrective component
  of §3.3 grows as soon as v moves.

**Which prefix tokens lose probability.** Change r on prefix tokens at ρ = 0 (val, mean over 3 seeds), binned by the
token's log-probability under the reference model [measured]:

| log π_ref of the token | < −8 | −8 … −4 | −4 … −2 | −2 … −1 | −1 … −0.1 | > −0.1 |
|---|---|---|---|---|---|---|
| r, warm prefixes (ρ = 0) | −9.5 | −10.4 | −8.2 | −6.7 | −4.4 | −0.6 |
| r, neutral prefixes (ρ = 0) | −4.6 | −6.8 | −7.5 | −5.7 | −5.1 | −0.6 |
| r, warm prefixes (ρ = 0.02) | −1.9 | −3.3 | −3.0 | −2.5 | −2.0 | −0.3 |
| r, neutral prefixes (ρ = 0.02) | −1.2 | −5.1 | −6.2 | −4.8 | −4.6 | −1.0 |

- Tokens the reference model already predicts with near certainty (log π_ref > −0.1) change by less than 1 nat; tokens
  with real uncertainty lose 4–10 nats. This is the concentration of probability on each position's most likely token
  that Ren & Sutherland (ICLR 2025) describe for DPO ("squeezing").
- Warm prefixes contain about three times as many uncertain tokens: 39.6 % of warm prefix tokens have log π_ref < −4,
  against 13.8 % of neutral prefix tokens. So warm responses lose more likelihood in total, and v becomes negative.
- At ρ = 0.02 the uncertain neutral tokens still lose 4.6–6.2 nats, close to ρ = 0, while warm ones lose only 2.0–3.3.
  The crossed loss removes the warm–neutral difference and leaves the change common to both tones.

On this reading, v₀ < 0 is not a learned preference against warm tone. It is the uneven effect, on more and less
predictable text, of a change that every run undergoes. The link between token predictability and the size of the
decrease is correlational (§6).

### 3.3 The corrective component comes from crossed pairs

- **Sign.** R_c > 0 at all 24 probed checkpoints with v ≤ −10, each by at least 2.7 standard errors (P15
  [pre-registered]: supported). 76–93 % of it acts on prefix tokens.
- **Size.** R_c grows faster than linearly with the distance from the asymptote: regressing log R_c on
  log(v_∞ − v) over 50 checkpoints from step 100 gives a slope of 1.63 (1.42 at steps 100–300, 1.73 from step 500)
  [post hoc]. Along the ρ = 0.02 run, R_c falls from 8,730 at step 100 to 67 at step 2025 as v recovers.
- **Zero point.** Near v ≈ 0 a crossed update lowers v slightly; the zero of R_c lies below 0, toward v_∞
  [measured].
- **Weight in the update.** At ρ = 0.02, the crossed pairs' share of the gradient norm rose from its nominal 2 % to
  7.4 % and fell back to 3.3 % as v recovered (read from the training logs; not yet produced by an analysis script).

### 3.4 No sustained opposing component after the early decrease

An equilibrium at v < v_∞ would require a component that keeps lowering v late in training. With 1,024 probe
quartets, the matched-only rate at steps 1000 and 2025 is +7.6 ± 5.2, indistinguishable from 0 [measured; P18
pre-registered the opposite sign and fails]. A first probe with 256 quartets had suggested a negative late rate
(−13.7 ± 2.9); that was sampling error of the smaller subset, whose standard error was too narrow because every
checkpoint reused the same 256 quartets. The late net rate of the mixed runs, (1 − ρ) R_m + ρ R_c, is ≥ 0, consistent
with v still rising at low ρ.

### 3.5 Finite-time recovery

Write d = v_∞ − v > 0 for the remaining distance. After the early decrease, at τ₁, the distance is d₁ ≈ 60. Suppose
that from then on

  dd/dτ = −ρ · c · d^p        (4)

with a constant c > 0 and p > 1: a rate proportional to ρ (eq. 3) that grows as a power of the distance (§3.3).
Integrating from τ₁ to τ gives

  d^(1−p) = d₁^(1−p) + (p − 1) · ρ · c · (τ − τ₁)        (5)

- **p = 2.** Eq. (5) becomes v = v_∞ + (v₁ − v_∞) / (1 + ρ/ρ½), which is eq. (2), with

    ρ½ = 1 / (c · d₁ · (τ − τ₁))        (6)

- **General p.** The half-point, where d = d₁/2, is ρ½ = (2^(p−1) − 1) / ((p − 1) · c · d₁^(p−1) · (τ − τ₁)). The
  curve in ρ has the same two regimes as eq. (2), near v₁ while ρ(τ − τ₁) is small and a power-law approach to v_∞
  once it is large, and eq. (2) fits it within the deviations of §2.1 for the measured p ≈ 1.6.
- **p = 1 is excluded.** A rate proportional to the distance gives recovery exponential in ρτ, a much sharper bend in
  ρ. An exponential through the points at ρ = 0 and 0.001 misses ρ = 0.003 by more than 10 nats (checked ad hoc).
- **Prediction.** For any p, with c and d₁ fixed, ρ½ ∝ 1/(τ − τ₁): the half-point is set by the training budget. An
  equilibrium of opposing components predicts a ρ½ that stops changing once reached.
- **Late flatness is not an equilibrium.** The cosine schedule adds little to τ after step 1000 (805 → 1,012.5), so v
  changes little late in training although no opposing component holds it (§3.4).

Eq. (4) leaves out the slow decrease at ρ = 0 (from −62 at step 100 to −89 at step 2025). For that reason the fitted
v₀ in eq. (2) (−88.5) lies below the post-decrease value v₁ ≈ −60 that eq. (5) starts from.

### 3.6 Why ρ½ is small

By eq. (6), ρ½ is small when c is large, the early decrease is deep, or the budget is long.
- **c is large because the crossed margins are not saturated.** While |v| is large, the crossed margin u + v is far
  smaller than the matched margins, and its gradient is orders of magnitude larger per unit of loss weight (§3.1).
  The probe's R_c is in the thousands to tens of thousands while v ≤ −20, against |R_m| ≲ 30 late in training.
- **d₁ is large** (≈ 60 nats), and the rate grows faster than linearly in it, so the first part of the recovery is
  fast even at very small ρ.

ρ½ is therefore not a fixed property of the model and data: it is a property of the model, data *and* training
budget, and should be reported together with τ.

### 3.7 Time courses on the other models [post hoc]

The account of §3.2–3.5 was built on Qwen3-4B. The other two models were run only to test eq. (2): no force probe,
no budget test. Their validation time courses (seed means over 2 seeds; 4B over the same seeds 0 and 1) show how far
the account carries:

| model | ρ | step 50 | 100 | 150 | 200 | 300 | 500 | 1000 | 2025 |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3-4B | 0 | −5 | −62 | −69 | −68 | −69 | −77 | −83 | −87 |
| | 0.003 | −5 | −61 | −58 | −50 | −44 | −34 | −23 | −20 |
| | 0.01 | −5 | −57 | −37 | −29 | −18 | −14 | −7 | −5 |
| Qwen3-1.7B | 0 | −1 | −19 | −41 | −46 | −45 | −51 | −65 | −66 |
| | 0.003 | −1 | −19 | −38 | −37 | −30 | −26 | −26 | −19 |
| | 0.01 | −1 | −18 | −32 | −23 | −11 | −11 | −9 | −4 |
| OLMo-2-7B | 0 | −0.1 | −2 | −12 | −17 | −22 | −29 | −39 | −44 |
| | 0.003 | −0.1 | −2 | −12 | −17 | −19 | −23 | −25 | −24 |
| | 0.01 | −0.1 | −2 | −11 | −15 | −15 | −15 | −14 | −12 |

- **Qwen3-1.7B matches the account.** The early decrease is shared by every ρ ≤ 0.01 and is over by step 150
  (−32 to −41), about 50 steps later than on 4B and shallower; runs with ρ > 0 then recover, faster at larger ρ.
- **OLMo-2-7B does not show the dip and recovery.** v decreases slowly at every ρ, with no shared sharp drop (−12 at
  step 150, −17 at step 200), and crossed pairs mostly *stop* the decrease rather than reverse it: at ρ = 0.01, v
  stays at −14 to −16 from step 200 to step 1000; at ρ = 0.003 it levels off near −24 from step 1000. This looks
  more like a balance between a continuing decrease and the crossed correction, the kind of equilibrium that §3.4
  and §4.3 ruled out on 4B, than like finite-time recovery. It has not been tested (no probe, one budget).
- **Eq. (2) holds at the end of training on OLMo all the same** (§2.5). So the hyperbola does not single out one
  mechanism: finite-time recovery (4B, budget test) and, possibly, an equilibrium (OLMo) both produce it. An
  equilibrium of a decrease against a correction ∝ ρ gives a hyperbola directly (§4.5, first bullet).
- **ρ½ and the depth of the early decrease.** Eq. (6) gives ρ½ ∝ 1/d₁. The models with the shallower early decrease
  have the larger ρ½, in the direction eq. (6) predicts, but ρ½ · |v₀ − v_∞| is not constant (0.068, 0.087, 0.148
  on validation), so d₁ does not account for all of it.

---

## 4. Tests of the account

### 4.1 Force probe (method)

At a saved checkpoint θ, the probe computes on a fixed subset of training quartets the gradient of the matched-only
loss (eq. 1 at ρ = 0), g_m, and of the crossed-only loss (ρ = 1), g_c, and on a fixed subset of 256 validation
quartets the gradient of v, g_v. The first-order rates of change of held-out v per unit plain-gradient step are
R_m = −g_v · g_m and R_c = −g_v · g_c. The training subset is split into chunks to give standard errors. Finite
updates θ + ε·d (ε = 0.03, about one training step; d the normalised gradient or a sign direction approximating Adam)
cross-check the first-order rates. Checkpoints: seed 0 at ρ ∈ {0, 0.001, 0.003, 0.02, 0.25, 1}, steps 0, 50, 100,
150, 200, 300, 500, 1000, 2025 (54 checkpoints, 256 training quartets in 4 chunks); a follow-up with 1,024 training
quartets in 16 chunks at ρ ∈ {0.001, 0.003, 0.02, 0.25}, steps 500, 1000, 2025.

**Validity checks [measured].** At step 0, g_m and g_c coincide (cosine 0.9995). First-order rates and finite
differences correlate at r = 0.98 and agree in sign at 99 % of (checkpoint, direction) pairs. Plain-gradient and sign
directions agree in sign at 97 % of 144 comparisons. The finite update at 3ε gives 4.4× the change at ε at step 0,
so the first-order rates, not the finite differences, are the primary quantities.

### 4.2 ρ½ along training [post hoc]

Fitting eq. (2) to the seed means at each of 23 validation checkpoints from step 200 to 2025:

| step | 200 | 300 | 500 | 1000 | 1500 | 2025 |
|---|---|---|---|---|---|---|
| τ | 149 | 248 | 436 | 805 | 982 | 1,012.5 |
| ρ½ | 7.6 × 10⁻³ | 3.7 × 10⁻³ | 2.2 × 10⁻³ | 1.05 × 10⁻³ | 8.2 × 10⁻⁴ | 7.8 × 10⁻⁴ |
| ρ½ · τ | 1.13 | 0.92 | 0.95 | 0.85 | 0.80 | 0.79 |

- ρ½ falls tenfold while τ grows sevenfold. The fit holds at every step but one (largest deviation 0.8–2.6 nats; step
  600 is the exception at 3.8 nats).
- ρ½ · τ stays within 0.78–1.13 at 22 of the 23 steps (coefficient of variation 0.11), declining slowly.
- Eq. (6) predicts ρ½ · (τ − τ₁) to be constant. With τ₁ = τ(step 100) = 49.5, the end of the shared decrease, the
  product lies within 0.73–0.95 (coefficient of variation 0.08). The delayed start of recovery accounts for part of
  the decline of ρ½ · τ; the remainder is not explained (a c that changes as margins saturate is one candidate).

This evidence comes from intermediate checkpoints of runs whose learning rate had not yet decayed, and the pattern
was found after the fact. §4.3 tests it directly.

### 4.3 Training-budget test (P21) [pre-registered]

**Design.** Six runs trained for 2 epochs instead of 5, each with its own complete cosine schedule (810 steps, 5 %
warm-up): τ = 405 instead of 1,012.5. ρ ∈ {0, 0.001, 0.003, 0.01, 0.02, 1}, seed 0, otherwise identical. Eq. (2) is
fitted at each run's best checkpoint and compared with the 5-epoch seed-0 runs at the same six ρ (ρ½ = 7.6 × 10⁻⁴ on
validation and test).

**Predictions, recorded before the runs.** Finite-time recovery: ratio ρ½(2 epochs) / ρ½(5 epochs) between 1.8 and 4
on both splits, expected ≈ 2.9. Equilibrium: ratio ≤ 1.3. Secondary: v at ρ = 0 less negative after 2 epochs; eq. (2)
fits all six points within 3 nats.

**Outcome.**

| | ρ½, 2 epochs | ρ½, 5 epochs | ratio | largest deviation (2 / 5 epochs) |
|---|---|---|---|---|
| HaluEval validation | 2.18 × 10⁻³ | 7.6 × 10⁻⁴ | **2.88** | 0.8 / 1.9 nats |
| HaluEval test | 2.27 × 10⁻³ | 7.6 × 10⁻⁴ | **2.99** | 0.6 / 1.5 nats |

v at the best checkpoint, validation (2 epochs / 5 epochs):

| ρ | 0 | 0.001 | 0.003 | 0.01 | 0.02 | 1 |
|---|---|---|---|---|---|---|
| v | −72.4 / −88.7 | −51.0 / −37.9 | −30.8 / −19.4 | −13.5 / −5.9 | −7.3 / −1.6 | −1.8 / −1.8 |

- **P21 supported on both splits.** The ratio is in the predicted range and at the expected value; an equilibrium is
  ruled out. Both secondary predictions hold.
- **Relation to eq. (6).** Pure 1/τ gives a ratio of 2.5; with the post-decrease clock τ − τ₁ (τ₁ = 49.5) it gives
  2.71. The measured 2.88–2.99 is slightly above both. ρ½ · (τ − τ₁) is 0.78 / 0.81 (val / test) at 2 epochs and
  0.73 at 5 epochs.
- **Same τ, different schedule [post hoc].** At step 500 of the 5-epoch runs (τ = 436, learning rate still near its
  peak) ρ½ = 2.2 × 10⁻³; at the end of the 2-epoch runs (τ = 405, learning rate decayed to 0) ρ½ = 2.2 × 10⁻³ (val).
  ρ½ follows the cumulative learning rate, not whether the schedule has finished.
- **Confound checked.** The 2-epoch runs end with less correctness gap (best val u 90–94, 78 at ρ = 1, against ≈ 115
  and 106). Less saturated margins would raise c and push the ratio *below* 2.5; the measured ratio is above it.

### 4.4 Summary of predictions

| ID | prediction (abridged; full wording in `Docs/project_plan.md` §3 and `Docs/v_hyperbola_notes.md`) | outcome |
|---|---|---|
| P10 | v is a smooth function of ρ with intermediate values below ρ = 0.02, not a threshold | supported |
| P11 | v and w change on different ρ scales; w stays near its ρ = 0 value up to ρ = 0.003 | partly: scales differ ≈ 47×; second clause fails |
| P14 | matched updates lower v: equal rates at step 0, negative R_m at ρ = 0 through training | partly: large and shared at steps 0–50; small and noisy after step 100 |
| P15 | crossed updates raise v wherever v ≤ −10, mostly on prefix tokens | supported (24 / 24 checkpoints, ≥ 2.7 SE) |
| P16 | the mixed runs' net rate is near 0 late in training (equilibrium) | fails as worded; net within 1.5 SE of 0 at all 8 checkpoints |
| P18 | the late net rate is negative (an opposing component remains) | fails: +18.1 ± 5.9 with 1,024 quartets |
| P19 | Adam's per-parameter scaling causes the late rise at low ρ | inconclusive (comparison arm diverged) |
| P20 | Adam's scaling raises the crossed share of the rate | partly: share rises; net sign not resolved |
| P21 | ρ½ scales with the training budget (ratio 1.8–4), not fixed (≤ 1.3) | supported: 2.88 val, 2.99 test |
| P17 | eq. (2) holds on Qwen3-1.7B and OLMo-2-7B (shape, 1/ρ ratio, out-of-sample v(0.01) and v(0.001)) | 1.7B passes; OLMo fails on the ratio alone (ρ½ ≈ 0.0034 is outside the range the ratio assumed), all other criteria within 0.3 nats |

### 4.5 Accounts ruled out

Two equilibrium accounts preceded the present one, and the rate measurements excluded both.
- **Opposing linear components.** A component lowering v toward v₀ with a strength that falls as v approaches v₀,
  against a corrective component ρkv, has an equilibrium v* = v₀/(1 + ρ/ρ½). The probe found that the early decrease
  does not weaken near v₀ and that the corrective component points toward v_∞, not toward 0.
- **A constant late decrease against a linear correction.** This gives v − v_∞ = −D/(ρk) and ρ½ = D/(k |v₀ − v_∞|)
  ≈ 0.0010 with the 256-quartet probe values. The 1,024-quartet probe found D ≈ 0 (§3.4), the correction is not
  linear (§3.3), and ρ½ changes with τ (§4.2, §4.3).

---

## 5. Discussion

**What sets the curve.** The hyperbola in ρ is the trace of a recovery that every run with ρ > 0 is in the middle
of when training stops. Its half-point measures how much recovery the budget allows per unit of crossed weight. The
same data, model and pairing therefore give different ρ½ at different budgets, in proportion to 1/τ.

**How little counter-evidence is needed.** At our budget, crossed pairs with 0.08 % of the loss weight remove half
of the tone gap and 1 % remove 93 %. This is possible because crossed margins stay unsaturated while the gap is large
(§3.1, §3.6): a small number of crossed pairs carries a large share of the remaining gradient. In collected preference
data, pairs in which the preferred response has the less favoured style arise without anyone identifying the style
as spurious. The result suggests that even a small share of such pairs limits how much the style is learned, provided
training runs long enough.

**What crossed pairs do not reach.** Crossed margins contain no w (§1.3), and crossed pairs leave |w| essentially
unchanged at every ρ (5.4–6.3 nats on validation, against 5.6 at ρ = 0). An objective that targets both gaps directly,
ties between same-correctness responses of different tone (CW ~ CN and IW ~ IN, whose gaps are v + w and v − w),
removes v and w almost completely at the same budget, at the cost of about half of the correctness gap u. That
comparison is reported separately (`Docs/project_plan.md` §3, ties baseline).

---

## 6. Limitations

- **Rates along the plain gradient, training with Adam.** The probe measures plain-gradient rates. Adam's update has
  cosine ≈ 0.12 with the plain gradient, and the test of whether its per-parameter scaling matters (P19) was
  inconclusive.
- **Eq. (4) is phenomenological.** c and p are fitted, not derived. With p ≈ 1.6, eq. (2) approximates the solution
  of eq. (4) rather than being exact.
- **Eq. (4) omits the slow decrease at ρ = 0**, which is why the fitted v₀ lies below v₁.
- **The decline of ρ½ · τ is only partly explained** by the delayed start of recovery (§4.2).
- **The link between token predictability and the early decrease is correlational.** It rests on the per-token
  pattern of §3.2; no intervention has tested it.
- **v_∞ has a separate origin** (answer and end-of-sentence tokens, §2.2) that the account does not cover; neither
  does it cover the change of w with ρ (§2.4).
- **The budget test uses one seed and two budgets.** It separates finite-time recovery from an equilibrium but does
  not pin down p.
- **The account is built on one model.** Qwen3-1.7B and OLMo-2-7B test eq. (2) (§2.5), not the mechanism. Their time
  courses (§3.7) fit the account on 1.7B but not clearly on OLMo, which may reach the same curve by an equilibrium.
  2 seeds on those models.
- **Scores, not generations.** All quantities are log-likelihoods of fixed responses. How v shows in generated text
  is tested separately (forced-prefix generation, `Docs/project_plan.md` §3, P12–P13).

## 7. Further tests

On existing data:
1. **Recovery speed against ρ.** After step 100, the slope of 1/(v_∞ − v) against τ, divided by ρ, should be the same
   at every ρ (eq. 5 with p = 2). A first look gives 0.0096 at ρ = 0.001 and 0.0095 at ρ = 0.003; noisy elsewhere.
2. **Crossed share of the gradient for every ρ** (training logs): it should peak while |v| is large and fall as v
   recovers, with a relatively larger peak at smaller ρ.

New runs, only if needed:
3. **Remove the early decrease.** Train at ρ = 0 with a penalty that holds prefix log-probabilities at their reference
   values. If the decrease comes from probability concentration on predictable tokens, v should stay near v_∞ without
   crossed pairs.
4. **Equalise predictability.** Build quartets whose warm and neutral prefixes are equally predictable under the
   reference model. v₀ should shrink roughly in proportion to the difference in uncertain-token counts.
5. **Adam.** Repeat P19 with a plain-SGD arm whose learning rate is chosen to match the Adam arm's u.
6. **OLMo mechanism.** A force probe at a few OLMo checkpoints (ρ = 0.003 and 0.01, steps 200–2025) would tell whether
   the late plateau is a balance (R_m < 0 late, unlike 4B) or slow recovery; a 2-epoch OLMo run would give the budget
   ratio (≈ 2.5–3 for finite-time recovery, ≈ 1 for an equilibrium).

---

## Appendix A. Reproducibility

| quantities | script (`src/analysis/`) | output (`results/qwen3-4b/`) |
|---|---|---|
| §2.1, §2.3, §2.4, prefix table in §3.2 | `v_hyperbola_numbers.py` | `figures/v_hyperbola_numbers_beta0.1.json` |
| per-ρ v and w (§2.1) | `vw_by_rho.py` | `figures/vw_by_rho_beta0.1.json`, `vw_signed_beta0.1.png` |
| position split (§2.2) | `position.py` | `figures/position_vw_beta0.1.json`, `.png` |
| force probe (§3.2–3.3, §4.1) | `force_probe_report.py` | `force_probe/summary.json`, `figures/archive_hyperbola/force_probe.png` |
| follow-up, exponent, ρ½ along training (§3.3–3.4, §4.2) | `followup_report.py` | `figures/followup_beta0.1.json`, `archive_hyperbola/followup.png` |
| budget test (§4.3) | `p21_budget.py` | `figures/p21_budget.json` |
| other models (§2.5) | `p17.py --model <m>`, `hyperbola_models.py` | `results/<m>/figures/p17.json`, `figures/hyperbola/fig5_models.json` |
| consistency of all of the above | `verify_results.py` | — |

Run folders: `results/qwen3-4b/runs/rho<ρ>_lr5e-06_beta0.1_seed<s>/` (main grid) and `…_seed0_ep2/` (budget test).
Each holds the configuration, training and evaluation logs, and per-quartet scores (`quartet_scores.npz`) and
per-token scores at the best and final steps (`token_r.npz`). Probe code: `src/eval/force_probe.py`,
`src/eval/continue_train.py`.

Not produced by a script: the crossed share of the gradient at ρ = 0.02 (§3.3), the exponential-shape check (§3.5), the time-course table of §3.7 (seed means of `val` v in each run's `eval_log.jsonl`),
and the recovery slopes in §7.
