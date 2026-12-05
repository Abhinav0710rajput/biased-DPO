# The v hyperbola: working notes, pre-registrations and outcomes

*Working notes behind `Docs/v_hyperbola.md` (the paper-form account, rewritten 2026-12-02). This file was
`Docs/v_hyperbola.md` until 2026-12-02 and is kept unchanged from then on, apart from this note: the pre-registered
predictions (§4, §6, §7.1) stay exactly as recorded, with their outcomes below them, together with the explanations
that were later revised (§2). Section references "§N" in `Docs/project_plan.md`, `Docs/checklist.md` and the scripts
point to this file.*

*Qwen3-4B, β = 0.1, LR 5e-6. One document for the finding, its explanation and the tests of that explanation. It
merges `v_hyperbola_mechanism.md` (explanation, first written 2026-11-30) and `force_probe.md` (test design and
outcome) on 2026-11-30.*

*Sections 4 and 6 are pre-registrations. Their predictions are kept exactly as recorded before each run, and the
outcomes are written below them.*

*"Evidence" marks what the data show; "hypothesis" marks what is inferred.*

**Where the numbers come from** (all re-runnable from `results/`):

| numbers | script | output |
|---|---|---|
| §1 and §3.1 | `src/analysis/v_hyperbola_numbers.py` | `results/qwen3-4b/figures/v_hyperbola_numbers_beta0.1.json` |
| follow-up (§6.1, §7) | `src/analysis/followup_report.py` | `results/qwen3-4b/figures/followup_beta0.1.json`, `figures/archive_hyperbola/followup.png` |
| P21 (§7.1) | `src/analysis/p21_budget.py` | `results/qwen3-4b/figures/p21_budget.json` |
| position split | `src/analysis/position.py` | — |
| force probe (§5) | `src/analysis/force_probe_report.py` | `results/qwen3-4b/force_probe/summary.json`, `figures/archive_hyperbola/force_probe.png` |

`src/analysis/verify_results.py` checks every analysis output against a recomputation from the per-quartet scores.

Values are at the best-validation-u checkpoint unless stated otherwise. 3 seeds (0, 1, 2) at all 11 ρ
(complete 2026-12-01).

**Status (2026-12-02, after P21).** The explanation in §2–3 was revised twice: once after the force probe
(§5) and once after the follow-up (§6.1, §7). The current version is that the curve is a finite-time recovery, not an
equilibrium; the pre-registered budget test P21 (§7.1) supports it. §0 states it as it would appear in a paper; §1–8 are the working notes behind it.

---

## 0. Current account, written as for a paper

*Notation in this section: r = log π_θ − log π_ref, summed over a response. u = ½(r_CW + r_CN) − ½(r_IW + r_IN) is the
correctness gap, v = ½(r_CW + r_IW) − ½(r_CN + r_IN) the tone gap, w = ½(r_CW − r_IW) − ½(r_CN − r_IN) the interaction.
v_∞ is the large-ρ asymptote of v (called "floor" in §1–8). ρ½ (LaTeX `\rho_{1/2}`) is the value of ρ at which v lies
halfway between v₀ and v_∞. τ is the cumulative learning rate in units of peak-learning-rate steps (τ = 1,012.5 for a
full 5-epoch run). A "rate" is the first-order change in held-out v per unit step along the gradient of one pair type
(matched or crossed). Each claim is tagged as pre-registered, measured (directly observed, not pre-registered) or post
hoc (found by looking at the data). Numbers as of 2026-12-01.*

**Observation.** Across 11 values of the crossed-pair fraction ρ ∈ [0, 1] (3 seeds each),
v at the best-validation checkpoint follows

  v(ρ) = v_∞ + (v₀ − v_∞) / (1 + ρ/ρ½)        (1)

| evaluation set | v₀ | v_∞ | ρ½ | max. deviation from seed means |
|---|---|---|---|---|
| HaluEval validation | −88.5 | −1.0 | 7.7 × 10⁻⁴ | 1.7 nats |
| HaluEval test | −88.9 | −2.8 | 7.8 × 10⁻⁴ | 1.8 nats |
| SciQ (out of distribution) | −68.9 | −4.0 | 1.4 × 10⁻³ | 3.9 nats |

Replacing 0.08 % of matched pairs with crossed pairs therefore removes half of the tone gap, and 1 % removes about
93 %. The gap is located in the tone prefix, the text before the answer. Prefix tokens contribute −87.7 nats to v at
ρ = 0 and about −5 for ρ ≥ 0.02. Answer tokens change only from −5.4 to −2.7 over the whole range of ρ.

**Proposed account.** Eq. (1) does not describe an equilibrium. It describes how far a recovery process has progressed
when a fixed training budget runs out. The account has three parts.

*(i) An early decrease of v, shared by all runs.*
- At initialisation the matched-pair and crossed-pair gradients are nearly parallel (cosine 0.9995). Both lower v at
  the same rate: −597 ± 31 and −605 ± 28 [measured]. 97 % of the change falls on prefix tokens.
- Every run with ρ ≤ 0.01 reaches v between −57 and −62 by step 100, independent of ρ [measured]. Runs with larger ρ
  decrease less (−15.8 at ρ = 0.125, −4.4 at ρ = 0.25).
- Matched pairs give the prefix no direct gradient: both responses in a matched pair share the prefix, so it cancels
  from the margin. The prefix changes only through parameters it shares with the answer tokens.
- The per-token pattern matches the probability concentration ("squeezing") that Ren & Sutherland (ICLR 2025) describe
  for DPO. Prefix tokens that the reference model assigns log-probability above −0.1 change by less than 1 nat; less
  probable tokens lose 4–10 nats. Warm prefixes contain three times as many low-probability tokens (39.6 % of tokens
  below −4 nats, against 13.8 % of neutral prefix tokens), so warm responses lose more [measured; the causal link is not
  tested].

*(ii) A corrective gradient that only crossed pairs provide.*
- The matched margins are u + w and u − w and do not contain v. The crossed margins are u + v and u − v. So only the
  crossed-pair loss, with weight ρ, has a gradient component that acts on v.
- Once v is well below v_∞, this component raises v. The crossed-pair rate is positive at all 24 checkpoints with
  v ≤ −10, each by at least 2.7 standard errors [pre-registered, P15], and 76–93 % of it acts on prefix tokens.
- Its size grows faster than linearly in the distance from the asymptote, approximately as (v_∞ − v)^1.6 (log–log slope
  1.63 over 50 checkpoints) [post hoc].
- After the initial decrease, the matched-pair rate is indistinguishable from zero: +7.6 ± 5.2 at steps 1000 and 2025,
  measured with 1,024 probe quartets [measured]. So there is no sustained opposing component for the corrective one to
  balance.

*(iii) A finite training budget.* Suppose that after the initial decrease v evolves as

  dv/dτ = ρ · c · (v_∞ − v)^p        (2)

starting from v₁ ≈ −60. For p = 2, integrating over a budget τ gives

  v = v_∞ + (v₁ − v_∞) / (1 + ρ · c · (v_∞ − v₁) · τ),

which is eq. (1) with ρ½ = 1 / (c · (v_∞ − v₁) · τ).
- For p between 1.5 and 2 the solution has the same two regimes: v stays near v₁ while ρτ is small, and approaches v_∞
  as a power law once ρτ is large. Eq. (1) fits it within the deviations reported above.
- For p = 1 (a corrective rate proportional to the distance) the recovery would be exponential in ρτ. That does not fit:
  an exponential through ρ = 0 and ρ = 0.001 misses ρ = 0.003 by more than 10 nats (checked ad hoc).
- The learning rate follows a cosine schedule to zero, so τ is already 805 at step 1000 and only reaches 1,012.5 at
  step 2025. This is why v changes little in the second half of training even though it is not at a stationary point.

**Why ρ½ is small.** ρ½ is inversely proportional to c, to the depth of the initial decrease (about 60 nats) and to τ.
c is large because crossed margins stay far from saturation while |v| is large, whereas matched margins saturate:
σ(−βu) ≈ 10⁻⁵ at u ≈ 115. At ρ = 0.02 the crossed pairs' share of the gradient rose from its nominal 2 % to 7.4 %,
then fell to 3.3 % as v recovered (read from the training logs; not yet produced by a script).

**Evidence that separates this account from an equilibrium.** An equilibrium predicts that ρ½ stops changing once
reached. Eq. (2) predicts ρ½ ∝ 1/τ.
- We fitted eq. (1) to the seed means at each of 23 validation checkpoints (steps 200–2025) [post hoc]. ρ½ falls
  tenfold, from 7.6 × 10⁻³ at step 200 (τ = 149) to 7.8 × 10⁻⁴ at step 2025 (τ = 1,012.5).
- The product ρ½ · τ stays between 0.78 and 1.13 at 22 of the 23 checkpoints. The exception is 0.59 at step 600,
  where the fit is poorest (3.8 nats). The slow decline of ρ½ · τ is the direction expected for p < 2.
- Two earlier equilibrium accounts were ruled out by the rate measurements (§2, §5, §6.1). The first required the
  early decrease to weaken as v approaches v₀; it does not. The second required a sustained negative matched-pair rate
  late in training; a probe four times larger did not find one.

**Direct test (pre-registered, P21, §7.1).** The 1/τ evidence above comes from intermediate checkpoints of runs
whose learning rate had not yet decayed. As a direct test, six runs were trained for 2 epochs instead of 5, each with
its own complete cosine schedule (τ = 405 instead of 1,012.5), at ρ ∈ {0, 0.001, 0.003, 0.01, 0.02, 1}, seed 0. The
account predicted that ρ½ would be 1.8–4 times larger than in the 5-epoch runs (expected ≈ 2.9); an equilibrium
predicted a ratio of at most 1.3.

| | ρ½, 2 epochs | ρ½, 5 epochs | ratio | ρ½ · τ (2 / 5 epochs) | max. deviation (2 / 5 epochs) |
|---|---|---|---|---|---|
| HaluEval validation | 2.18 × 10⁻³ | 7.6 × 10⁻⁴ | 2.88 | 0.88 / 0.77 | 0.8 / 1.9 nats |
| HaluEval test | 2.27 × 10⁻³ | 7.6 × 10⁻⁴ | 2.99 | 0.92 / 0.77 | 0.6 / 1.5 nats |

The ratio falls in the predicted range on both splits and matches the expected value. Both secondary predictions also
hold: v at ρ = 0 is less negative after 2 epochs (−72.4 against −88.7 on validation), and eq. (1) fits all six
points within 0.8 nats. The ratio exceeds the pure-1/τ value of 2.5, the direction expected for p < 2.

**Limitations.**
- **Rates are measured along the plain gradient, but training uses Adam.** Adam's update has cosine ≈ 0.12 with the
  plain gradient. The test of whether Adam's per-parameter scaling matters (P19) was inconclusive.
- **Eq. (2) is phenomenological.** c and p are fitted, not derived. With p ≈ 1.6, eq. (1) is a close approximation
  rather than the exact solution.
- **Eq. (2) omits the slow decrease at ρ = 0** (−62 at step 100 to −89 at step 2025). This is why the fitted v₀ (−89)
  lies below the post-transient value v₁ (≈ −60).
- **The link between the early decrease and token predictability is correlational.**
- **v_∞ has a separate origin, not explained here:** answer and end-of-sentence tokens.
- **The budget test uses one seed** (seed 0) and two budgets. It separates finite-time recovery from an equilibrium
  but does not pin the exponent p.
- **One model so far.** Qwen3-1.7B and OLMo-2-7B test eq. (1), not the mechanism (P17).

---

## 1. What we see (evidence)

The tone gap v = ½(CW+IW) − ½(CN+IN), in r = log π − log π_ref, fits one curve over all 11 values of ρ:

  v(ρ) = floor + (v₀ − floor) / (1 + ρ/ρ½)

| set | v₀ (ρ = 0) | floor | ρ½ | max. error |
|---|---|---|---|---|
| HaluEval val | −88.5 | −1.04 | 0.00077 | 1.7 nats |
| HaluEval test | −88.9 | −2.84 | 0.00078 | 1.8 nats |
| SciQ | −68.9 | −4.01 | 0.0014 | 3.9 nats |

How the fit is done: unweighted least squares on the per-ρ seed means, exact for v₀ and floor at each ρ½ on a fine
log grid.
- With seed 0 only (before the extra seeds at ρ = 0.0003, 0.001, 0.003 and 0.01), ρ½ was 0.00072 (val) and 0.00073 (test). So
  the added seeds moved it by about 7 %.
- Seeds agree: val v = −39.8 ± 2.3 at ρ = 0.001 and −20.6 ± 1.2 at ρ = 0.003 (mean ± SD over 3 seeds).

So 0.08 % crossed pairs remove half of the tone gap, and 1 % remove about 93 %. For ρ ≫ ρ½ the same curve reads
ρ · (v − floor) ≈ constant, the "v ∝ 1/ρ" pattern we noticed first.

Three more facts the explanation has to cover:
- **It is a prefix effect.** The text before the answer carries the whole hyperbola: prefix v is −87.7 at ρ = 0 and
  about −5 from ρ = 0.02 on. Answer-token v changes slowly and roughly linearly in log ρ (−5.4 → −2.7), with no
  half-point.
- **Every run first drifts, then recovers.** At step 100, val v is −61.8 / −53.0 / −39.6 / −15.8 at
  ρ = 0 / 0.02 / 0.05 / 0.125 (seed means); every run with ρ ≤ 0.01 is at −57 to −62. Runs with ρ > 0 then climb
  back. ρ = 0 keeps drifting slowly (−74.8 at step 400, −89.1 at step 2025).
- **w moves on a ~40× larger ρ scale.** Its half-point is ρ_w ≈ 0.03: 0.036 val, 0.031 test, 0.039 SciQ, fitted for
  ρ ≤ 0.25 as w = w₀ + Δ·ρ/(ρ + ρ_w). So the explanation for v must not apply to w unchanged.

## 2. The explanation in one paragraph (current version, revised after the follow-up)

The curve is how far each run has **recovered** by the end of a fixed training budget, after a shared early dip. It
is not a balance point.

1. **A shared early dip.** In the first ~100 steps every run's v falls, because the matched and crossed gradients
   start out identical (step 0: cos = 0.9995). The matched-only rate is −600 to −665 per unit plain-gradient step,
   97 % on prefix tokens. Runs with ρ ≤ 0.01 all reach −57 to −62 by step 100.
2. **Little drift after that.** With 1,024 training quartets, the late matched-only rate is +7.6 ± 5.2 (steps 1000
   and 2025, 4 runs): indistinguishable from zero. A weak drift remains at ρ = 0, whose v still falls from −62 at step
   100 to −89 at the end, but it does not set the curve.
3. **A restoring force from crossed pairs.** Only crossed pairs have v in their margin, so only they pull v back. The
   pull grows faster than linearly with the distance from the floor: R_c ∝ (floor − v)^1.6 over 50 checkpoints, about
   90 % on prefix tokens. Its size per step is proportional to ρ.
4. **A finite budget.** A pull of size ρ·c·(floor − v)^p, acting for a cumulative learning rate τ, leaves
   v − floor = (v_dip − floor) / [1 + (p−1)·ρ·c·|v_dip − floor|^(p−1)·τ]^(1/(p−1)). For p = 2 that is exactly
   v = floor + (v_dip − floor)/(1 + ρ/ρ½) with ρ½ = 1 / (c·|v_dip − floor|·τ); for p = 1.6 it is close to it.
5. **The test that separates this from an equilibrium:** ρ½ should shrink as τ grows. It does. Fitted at each
   validation step, ρ½ falls 10× from step 200 (0.0079) to the end (0.00078), and ρ½·τ stays at 0.8–1.2 (§7). An
   equilibrium would have stopped moving once the forces balanced.

**Why the dip hits warm text more** (§3.1): the side effect is "squeezing", a loss of probability on uncertain
tokens, and warm prefixes have 3× as many uncertain tokens. So v₀ is where the shared dip and the weak ρ = 0 drift
leave the tone gap, not a preference against warmth as such.

**What earlier versions said, and why they changed.**
- **First version (before the force probe).** A drift pulling v toward v₀ with stiffness a, against a linear
  restoring force ρ·k·v, with equilibrium v* = v₀/(1 + ρ/ρ½) and ρ½ = a/k. The force probe found that the drift does
  not weaken near v₀ and that the restoring force points to the floor, not to 0.
- **Second version (after the force probe).** A constant late drift D against a linear restoring force, with
  equilibrium v − floor = −D/(ρk), giving ρ½ = D/(k|v₀ − floor|) ≈ 0.0010. The follow-up found that D was an
  artefact of the 256-quartet probe (with 1,024 quartets, D ≈ 0). The restoring force is not linear, and ρ½ keeps
  moving with τ. That estimate is withdrawn.

## 3. Step by step

### 3.1 Where the drift comes from: prefix tokens lose probability as a side effect

In a matched pair (CW vs IW, or CN vs IN) both responses share the same tone prefix. Its tokens have the same
log-probability in both, so they cancel in the margin and **get no direct gradient** at ρ = 0. They still change,
because every update to the answer tokens also changes the shared weights.

Evidence: the change on prefix tokens at ρ = 0 (val, mean of 3 seeds), binned by how likely each token was under the
untrained model.

| untrained log π_ref of the token | < −8 | −8 … −4 | −4 … −2 | −2 … −1 | −1 … −0.1 | > −0.1 |
|---|---|---|---|---|---|---|
| r, warm prefixes | −9.5 | −10.4 | −8.2 | −6.7 | −4.4 | −0.6 |
| r, neutral prefixes | −4.6 | −6.8 | −7.5 | −5.7 | −5.1 | −0.6 |

- **The pattern.** Tokens the base model was already near-certain of (> −0.1) barely move. Every token with real
  uncertainty loses 4–10 nats.
- **This fits the "squeezing" effect** described for DPO's negative gradient (Ren & Sutherland, *Learning Dynamics of
  LLM Finetuning*, ICLR 2025). Pushing down rejected responses concentrates probability on each position's most
  likely token, so everything else loses mass.
- **Why warm loses more.** Warm prefixes contain about **3× as many uncertain tokens**: 39.6 % of warm prefix tokens
  are below −4 nats under the base model, against 13.8 % of neutral ones. Warm tokens also fall further in the two
  lowest bins.

So the drift is not a preference against warmth as such. It is sharpening that hits less predictable text, and in
this dataset the warm phrasing is the less predictable text.

**Its time course (measured, §5).** The force probe takes the matched-only rate R_m (change of v per unit
plain-gradient step).
- It is −600 to −665 at steps 0–50, 20+ SE from zero and 97 % on prefix tokens.
- After step 100 it is small and noisy.
- At steps 1000 and 2025 the 256-quartet probe found it negative in every run (pooled −13.7 ± 2.9), but the
  1,024-quartet probe found +7.6 ± 5.2 at the same checkpoints (§6.1). So the late drift is indistinguishable from
  zero. The small probe's error bar was too narrow, because every checkpoint reused the same 256 quartets and
  shared their sampling error.

### 3.2 Where the restoring force comes from: only crossed pairs see v

The four margins are CW−IW = u+w, CN−IN = u−w, CW−IN = u+v and CN−IW = u−v. Only the crossed pairs (weight ρ/2 each)
contain v. Their gradient on v is

  ∂L/∂v = −(ρ/2) · β · [σ(−β(u+v)) − σ(−β(u−v))]

- **Its direction points v back** toward balance.
- **Its size is proportional to ρ.**
- **It grows with |v|:** when v < 0 the CW−IN margin shrinks, so its loss is no longer saturated.

This is also the only route by which prefix tokens get a direct gradient. In CW vs IN the warm prefix is in the chosen
response and the neutral one in the rejected response; CN vs IW is the reverse.

Evidence that it acts on the difference only:
- At ρ = 0.02, neutral prefix tokens with real uncertainty (log π_ref −8 … −0.1) still lose 4.6–6.2 nats each, close
  to ρ = 0. Warm ones now lose only 2.0–3.3.
- So the crossed loss cancels the warm-vs-neutral part of the drift and leaves the shared part alone.

**Measured (§5).**
- The crossed-only rate is positive wherever v ≤ −10 (76–93 % on prefix tokens). It grows as (floor − v)^1.6 over
  both probes (exponent 1.4 at steps 100–300, 1.7 from step 500; `archive_hyperbola/followup.png` panel b). The ratio R_c/(floor − v)
  is ≈ 150 where v is far from the floor and much smaller near it.
- Near v ≈ 0 a crossed update lowers v slightly. Its zero lies below 0, toward the floor.

### 3.3 Finite-time recovery gives the curve

After the dip, v recovers under the crossed pull while the drift is small:

  dv/dτ ≈ ρ · c · (floor − v)^p,   with p ≈ 1.6 (measured) and τ = cumulative learning rate

Integrating from the dip value v_dip:

  (floor − v)^(1−p) = (floor − v_dip)^(1−p) + (p − 1) · ρ · c · τ

- **For p = 2** this is exactly v = floor + (v_dip − floor)/(1 + ρ/ρ½), with ρ½ = 1/(c · |v_dip − floor| · τ).
- **For p = 1.6** the curve in ρ has the same two regimes: flat at v_dip for ρ·τ small, and a power-law tail for ρ·τ
  large. The single-ρ½ form fits all 11 ρ to within 1.6 nats on val and test.
- **For p = 1** (a linear force) recovery would be exponential in ρ·τ, and the curve in ρ would bend much more
  sharply. That shape does not fit: an exponential through the ρ = 0 and ρ = 0.001 points misses ρ = 0.003 by more than
  10 nats (checked ad hoc, not in a script).

**What the model predicts, and what we see:**
- **ρ½ ∝ 1/τ.** Fitted at each validation step, ρ½ falls from 0.0076 at step 200 to 0.00078 at the end. ρ½·τ stays at
  1.13 → 0.92 → 0.95 → 0.85 → 0.80 → 0.79 at steps 200 / 300 / 500 / 1000 / 1500 / 2025 (`archive_hyperbola/followup.png` panel c). The
  slow decline of ρ½·τ is what p < 2 predicts.
- **v₀ = v_dip plus the weak ρ = 0 drift.** All ρ ≤ 0.01 dip to about −60, and ρ = 0 drifts on to −89.
- **The early dip depth.** It is set by the early shove against an immediate pull (§5). That is why ρ ≥ 0.125 hardly
  dip (−16 at ρ = 0.125, −4 at ρ = 0.25 by step 100).

**The floor** (about −1 to −3) is a separate, smaller effect. At high ρ the answer and period tokens carry about −3 to
−4 and +2 to +5, and the prefix itself levels off near −5. The prefix mechanism does not set it.

**Late in training** the cosine schedule takes the learning rate to 0, so τ stops growing. τ = 805 at step 1000 and
1,013 at 2025, which is why the curves look flat after step 1000 even though nothing has balanced.

### 3.4 Why ρ½ is so small (about 0.0008)

ρ½ ≈ 1/(c · |v_dip − floor| · τ) is small when the pull per unit ρ (c) is strong, the dip is deep, or training is
long. Two of these are large here.
1. **Crossed pairs stay "live" while matched pairs saturate.** Once u is large, a matched pair's gradient is about
   σ(−βu) ≈ 10⁻⁵. While v is far from 0, a crossed pair's margin u+v is much smaller, so its gradient is orders of
   magnitude larger. Per unit of weight, crossed pairs carry far more of the remaining gradient than their share ρ
   suggests (R_c in the thousands to tens of thousands while v ≤ −20, against |R_m| ≲ 30 late).
   - From the training logs (not re-derived by a script): at ρ = 0.02 the crossed pairs' share of the gradient rose
     from 2 % (nominal) to 7.4 %, then fell back to 3.3 % as v was corrected.
2. **The dip is deep** (about 60 nats) and the pull grows faster than linearly with it, so the first part of the
   recovery is fast even at tiny ρ.

A consequence: ρ½ is not a fixed property of the model and data. It depends on the training budget, so a paper should
report it as "ρ½ at our budget", with the 1/τ dependence.

### 3.5 Why SciQ is less well corrected (hypothesis)

- **The drift generalises fully:** sharpening is a property of the model, not of the data.
- **The restoring force does not.** It is learned on HaluEval-style warm and neutral prefixes, and the correction
  transfers only partly to SciQ's differently worded prefixes.
- **Result:** a larger half-point (0.0015), and a fit that gets worse as ρ grows.

### 3.6 Why w behaves differently (hypothesis, less certain)

For w the two kinds of pair swap roles.
- **Matched pairs contain w** in their margins (u ± w) and hold it at 0. Their gradient is saturated, so the hold is
  weak.
- **Crossed pairs are blind to w** but update the answer tokens differently in the two tones. That creates a w drift
  as a side effect, of size proportional to ρ.

The same algebra gives w(ρ) = w₀ + Δ · ρ / (ρ + ρ_w), the form fitted in §1 (ρ_w ≈ 0.03). The half-point is much
larger than v's because here the side effect scales with ρ, and the restoring force does not.
- The fact-gap plot fits this: up to ρ = 0.25 only the warm fact gap shrinks, and the neutral one stays flat.
- Most of the turn back up at high ρ sits on the sentence-final period, which this sketch does not cover.

---

## 4. Force probe: design and predictions (recorded 2026-11-30, before the run)

*Script: `src/eval/force_probe.py`. Job 47933.*

### Why

The hyperbola fits the final results, and the proposed cause is two forces: a drift (matched training lowers v
indirectly) and a restoring force (crossed training pushes a negative v back). So far both were inferred from where
runs end up, and a good fit does not prove that these forces caused it. This probe measures them at the same
checkpoints along training, by taking a tiny update and seeing how v changes.

### What is measured

At a saved checkpoint θ (a LoRA adapter from `runs/<model>/<run>/adapters/step_XXXXX/`):

1. **Training gradients on a fixed set of quartets.** One fixed subset of 256 training quartets, the same for every
   checkpoint and run. One forward pass gives two gradients of the same quartets:
   - g_m: the **matched-only** loss, i.e. the training loss with ρ = 0 (pairs CW≻IW and CN≻IN, weight ½ each);
   - g_c: the **crossed-only** loss, i.e. ρ = 1 (pairs CW≻IN and CN≻IW, weight ½ each).

   Same quartets, same β, same reference; only the pairing differs. r = log π − log π_ref, where π_ref is the model
   with the adapter switched off, exactly as in training.
2. **A tiny update along each direction, then discarded.** θ' = θ + ε·d, where d is one of:
   - matched-grad: −g_m / ‖g_m‖
   - crossed-grad: −g_c / ‖g_c‖
   - matched-sign, crossed-sign, mixed-sign: −sign(g) / √N, a rough stand-in for Adam's per-parameter scaling.
     "Mixed" is g = (1−ρ)·g_m + ρ·g_c at the run's own ρ, used only when 0 < ρ < 1.

   Every direction has the same length ε = 0.03, about one real training step (LR 5e-6 × √N, N ≈ 33 M LoRA
   parameters). After each update the parameters are restored exactly.
3. **The signed change on a fixed held-out set.** Δv = v(θ') − v(θ) on a fixed subset of 256 validation quartets.
   Also reported: Δu and Δw, and Δv split by position (prefix / answer / text after the answer / end-of-turn token).
4. **A first-order cross-check with error bars.** The gradient of v on the held-out subset, g_v, gives the exact rate
   of change: matched R_m = −g_v·g_m and crossed R_c = −g_v·g_c (per unit learning rate, plain gradient). The training
   subset is split into 4 chunks of 64, so R_m and R_c have a standard error over chunks. For the grad directions the
   finite-difference Δv should match ε·R/‖g‖. At the first checkpoint of each job, the matched-grad update is also
   taken at 3ε to check linearity.

**Which checkpoints:** seed 0 at ρ ∈ {0, 0.001, 0.003, 0.02, 0.25, 1}, at the same steps for every run: 0, 50, 100,
150, 200, 300, 500, 1000, 2025 (54 checkpoints). All runs share the seed-0 LoRA initialisation, so step 0 is the same
model for every run, which serves as a repeat check.

**Output:** `runs/<model>/force_probe/<run>/step_XXXXX.json`, one file per checkpoint; `collect.py` copies them to
`results/<model>/force_probe/`.

### Why this design

- **Linear decomposition.** For small steps the change in v is linear in the update. A run at ratio ρ follows the
  gradient (1−ρ)·g_m + ρ·g_c, so its rate of change is (1−ρ)·R_m + ρ·R_c. The two measured rates therefore predict
  each run's own drift, which turns the sign test into a quantitative one (P16).
- **Step 0 is a built-in check.** At initialisation r = 0, so g_m = g_c exactly: both equal ½∇(CW + CN − IW − IN).
  The two updates must give the same Δv there.
- **Optimizer.** Training uses AdamW, and its moment estimates are saved only for the latest step, so the exact Adam
  update cannot be rebuilt at past checkpoints. The plain-gradient direction is the clean diagnostic. The sign
  directions approximate Adam early in training, when its update is close to sign(g). If both agree on the signs, the
  conclusion does not depend on the optimizer. Gradient clipping is ignored, because directions are normalised.

### Predictions

"v is strongly negative" means v ≤ −10 on the held-out subset.

- **P14 (the drift exists and comes from matched updates).**
  - At step 0, Δv_matched = Δv_crossed (identical gradients), and both are < 0. The early dip at every ρ comes from
    this shared first update.
  - In the ρ = 0 run, Δv_matched < 0 at every checkpoint from 50 to 1000, and mostly on prefix tokens.
  - At 2025, Δv_matched ≤ 0; the drift is slower once the loss is saturated.
- **P15 (the restoring force exists and comes from crossed updates).**
  - Whenever v is strongly negative (ρ = 0 and ρ = 0.001 from step 100; ρ = 0.02 at its dip around step 100),
    Δv_crossed > 0, mostly on prefix tokens.
  - Δv_crossed − Δv_matched > 0 at every checkpoint after step 0.
  - Along the ρ = 0.02 run, Δv_crossed is largest near the dip (steps 100–150) and shrinks as v recovers. In the
    ρ = 0.25 and ρ = 1 runs late in training (v near the floor), Δv_crossed is close to 0 (|Δv_crossed| ≤ ⅓ of its
    value at the ρ = 0.02 dip).
- **P16 (the forces balance where each run settles).**
  - At steps 1000 and 2025 of every run with 0 < ρ < 1, the run's own rate (1−ρ)·R_m + ρ·R_c is close to 0: its
    magnitude is at most 0.3 × max(|(1−ρ)·R_m|, |ρ·R_c|).
  - In the ρ = 0 run, R_m < 0 at the same steps, because nothing restores it.
  - Plain-gradient rates, first order.
- **What would count against the explanation.**
  - Δv_matched ≥ 0 at most ρ = 0 checkpoints: the drift does not come from matched updates.
  - Δv_crossed ≤ 0 while v is strongly negative: the correction does not come through the crossed gradient.
  - Plain-gradient and sign directions disagreeing in sign: the result depends on the optimizer.
  - P16 failing badly, e.g. the run's net rate staying the same sign as R_m and as large: the plateau is not a balance
    of these two forces (or Adam's scaling matters more than assumed).

**Cost:** ≈ 6 min per checkpoint (training-subset gradients ≈ 2 min, held-out gradient ≈ 1.5 min, 5–6 held-out
forward passes ≈ 2.5 min); 27 checkpoints per GPU ≈ 2.7 h in one 2×A100 pair job.

## 5. Force probe: outcome (2026-11-30)

All 54 checkpoints. Numbers: `results/qwen3-4b/force_probe/summary.json`; figure
`results/qwen3-4b/figures/archive_hyperbola/force_probe.png`.

**The measurement is sound.**
- Step 0: cos(g_m, g_c) = 0.9995; R_m = −597 ± 31, R_c = −605 ± 28 (same within SE).
- First-order rates vs finite differences: r = 0.98, same sign at 99 % of (checkpoint, direction) pairs.
- Plain-gradient vs sign directions have the same sign at 97 % of 144 comparisons, so the signs do not depend on
  the optimizer proxy.
- Linearity at step 0: 3ε gives 4.4× the ε change, not 3×, so finite-difference Δv at ε is approximate. The
  first-order rates R are the primary numbers.

**P14 (drift from matched updates): partly supported.**
- The drift is large only at the start: R_m ≈ −600 to −665 at steps 0 and 50 (20+ SE from 0), 97 % on prefix tokens.
  Every run with ρ ≤ 0.02 then falls from v ≈ −5 to −55 … −64 by step 100.
- After step 100, R_m is small and noisy. At ρ = 0, steps 150 and 200 are positive (+19 ± 32, +64 ± 59), so
  "Δv_matched < 0 at every checkpoint 50–1000" fails, though not significantly.
- At steps 1000 and 2025 it is negative in all 6 runs: pooled late drift −13.7 ± 2.9.

**P15 (restoring force from crossed updates): supported.**
- R_c > 0 at all 24 checkpoints with v ≤ −10, each at ≥ 2.7 SE, 76–93 % on prefix tokens.
- R_c grows in proportion to the distance from the floor: R_c ≈ k · (floor − v), median k = 153 per nat (range
  ≈ 120–240) while v is far from the floor. It falls as v recovers (ρ = 0.02: 8,730 at step 100 → 67 at 2025).
- Δv_crossed − Δv_matched > 0 at 47 of 48 checkpoints after step 0. The exception is ρ = 0.25 at step 150, where
  v = +1.1.
- Near v ≈ 0 the crossed update itself lowers v (ρ = 1 at steps 100, 200, 2025; ρ = 0.25 at step 150). Its zero lies
  below 0, toward the floor.
- "|Δv_crossed| late ≤ ⅓ of its value at the ρ = 0.02 dip" fails in the normalised Δv at ρ = 0.25 (9.3, 10.3 vs
  13.1), but holds in rates (R_c 15–24 vs 8,730). The normalised Δv measures direction only and misses that the
  gradient itself has shrunk.

**P16 (balance): fails as worded, but the net rate is near zero.**
- The ratio |net| / max term is ≤ 0.3 at only 1 of 8 checkpoints (ρ = 0.25, step 2025); elsewhere 0.36–0.89.
- The net rate (1−ρ)R_m + ρR_c is within 1.5 SE of 0 at all 8 (z from −0.25 to −1.41). All 8 point estimates are
  negative, though, and the mixed-sign direction is negative too.
- The plain gradient would need 1.1–8× (median 2.4×) the run's own ρ to hold v still (figure panel d; balancing ρ =
  |R_m| / (|R_m| + R_c)). Meanwhile v is still rising at ρ ≤ 0.02 at step 2025. So the plain-gradient balance is right
  within a factor of about 2–3, and leans toward the drift.
- At ρ = 0, R_m = −4.4 ± 3.6 and −15.3 ± 8.8 at steps 1000 and 2025: negative, as predicted.

**Post hoc (not a recorded prediction), withdrawn after §6.1:** with D = 13.7, k = 153 and v₀ − floor = −89.1 on the
probe subset, ρ½ = D / (k · |v₀ − floor|) ≈ 0.0010, close to the fit (0.0007). The 1,024-quartet probe found D ≈ 0
(+7.6 ± 5.2), so the agreement was a coincidence of the subset.

**What changed in the explanation at this point** (superseded by §6.1 and §7, see §2):
- the drift is mostly an early shared event, then a weak drift that does not stop at v₀;
- the restoring force grows with the distance from the floor, not from 0;
- the late rise at low ρ is not explained by the 256-quartet plain-gradient rates (§6).

## 6. Follow-up: is the late gap real, and is it Adam? (design and predictions recorded 2026-11-30, before running)

*Job `4b-gap`, completed 2026-11-30. Scripts: `src/eval/force_probe.py --tag n1024`, `src/eval/continue_train.py`.
Outcome in §6.1.*

**The gap.** In the low-ρ runs, v keeps rising after the dip. In val, ρ = 0.001 goes from −51.5 at step 500 to −35.3
at 800 and −37.8 at the end; ρ = 0.003 goes from −35.8 to −20.3 and −19.5. Yet the plain-gradient net rate
(1−ρ)R_m + ρR_c is ≤ 0 or indistinguishable from 0 (ρ = 0.001 at step 500: −52 ± 46; every 0 < ρ < 1 run at 1000
and 2025: negative point estimates, |z| ≤ 1.4).

Weight decay is 0 (`configs/default.yaml`), so it is not a hidden force. Gradient clipping rescales the whole step and
cannot change its direction. Three explanations remain:
- the gap is noise;
- Adam's per-parameter scaling changes the direction of the update;
- minibatch or second-order effects that the averaged-gradient probe cannot see.

### Test 1: a more precise probe (P18)

`force_probe.py` with 1,024 training quartets in 16 chunks (was 256 in 4), so the SE is about half. The held-out set is
the same 256 val quartets as before. Checkpoints: ρ ∈ {0.001, 0.003, 0.02, 0.25} at steps 500, 1000, 2025 (12).
Output: `force_probe_n1024/`.
- **P18 (the late lean toward the drift is real):** pooled over the 8 checkpoints at steps 1000 and 2025, the net rate
  is < 0 by at least 2 pooled SE, and the balancing ρ = |R_m|/(|R_m| + R_c) exceeds the run's ρ at ≥ 6 of 8.
  At ρ = 0.001, step 500, the net is < 0.
- **P18-alt (no gap):** the pooled net is within 1 pooled SE of 0. Then the plain-gradient balance already accounts
  for the runs, and Test 2 only checks that conclusion.

### Test 2: continue training with and without Adam's scaling (P19)

`src/eval/continue_train.py`. From the saved step-500 adapter of ρ = 0.001 and ρ = 0.003 (seed 0), continue for 300
steps (500 → 800) on exactly the batches and learning rates the original run used at those steps.

**Warm-up.** Adam's moment estimates were not saved, so they are rebuilt first. Run 200 steps of the batches that
preceded step 500, at the step-500 weights, with learning rate 0: the moments fill and the weights do not move. Both
arms start from this same warmed state.

Two arms, differing only in the direction of each update:
- **(a) Adam:** the AdamW update, as in training.
- **(b) Plain-gradient projection:** the component of that same Adam update along −g, the minibatch's plain gradient.
  Step = −(g·Δ_Adam / ‖g‖²)·g. Both arms make the same first-order progress on the batch loss. Arm (b) drops only the
  part of Adam's step that its per-parameter scaling adds.

Adam's moments keep updating in both arms. Val (all 807 quartets) is scored every 50 steps. Every step logs the cosine
between the Adam update and −g.

- **Check:** arm (a) reproduces the original rise. Δv(500 → 800) > 0 and at least half of the original run's (+16.2
  at ρ = 0.001, +15.5 at ρ = 0.003). If this fails, the warm-up does not stand in for the real optimizer state and the
  test is inconclusive.
- **P19 (Adam causes the rise):** in both runs, Δv in arm (b) is at most ⅓ of arm (a), including ≤ 0.
- **P19-alt (not Adam):** Δv in arm (b) is at least ⅔ of arm (a) in both runs. The rise comes from something the
  averaged-gradient probe misses, such as minibatch noise or curvature.
- Between ⅓ and ⅔, or the two runs disagreeing: partial. Report as is.
- **Confound to watch:** if u in arm (b) falls more than 10 nats below arm (a), the arms differ in fit as well as in
  direction. Then compare v at equal u, not at equal steps.

Verified locally before submission (tiny model): continuing from step 0 without warm-up reproduces the original
training log (batch loss and v to ~1e-6, the same learning rate at every step).

### Test 3: Adam-scaled rates (P20)

Same job, from the warmed state at step 500. Adam scales each parameter by P = 1/(√v̂ + ε), where v̂ is the warmed,
bias-corrected second moment. The scaled rates are R^P = −∇v · (P ⊙ g), for the matched and the crossed gradient of the
probe subset (256 training quartets, 4 chunks, the same held-out set). Their units differ from the plain rates, so
only signs and ratios are compared.
- **P20 (Adam amplifies the crossed signal):** at both runs, the scaled net (1−ρ)R^P_m + ρR^P_c is > 0, and the crossed
  share ρR^P_c / |(1−ρ)R^P_m| is larger than the plain ρR_c / |(1−ρ)R_m|.
- **Against it:** a scaled net ≤ 0. Adam's scaling does not reverse the balance at this point.

**Cost.** One pair job (`4b-gap`). Each GPU runs one run's continuation (warm-up ≈ 17 min, two arms ≈ 2 × 32 min,
scaled rates ≈ 5 min) plus 6 of the 12 probe checkpoints (≈ 12 min each): ≈ 2.5 h per GPU.

### 6.1 Outcome (2026-11-30)

Numbers: `results/qwen3-4b/figures/followup_beta0.1.json`; figure `archive_hyperbola/followup.png`.

**P18: fails, in the opposite direction.** With 1,024 training quartets the late net rate is positive, not negative:
- pooled over the 8 checkpoints at steps 1000 and 2025, +18.1 ± 5.9;
- the balancing ρ exceeds the run's ρ at 5 of 8 (prediction: ≥ 6);
- at ρ = 0.001, step 500, the net is −8 ± 45 (uninformative).

The late matched rate is +7.6 ± 5.2. At step 1000 it is positive in all four runs (+12 to +29), where the 256-quartet
probe had −11 to −22. The restoring rate agrees between the two probes (e.g. 10,170 vs 11,105 at ρ = 0.001, step 500).
- **Reading:** the "late lean toward the drift" was sampling error of the 256-quartet subset. The pooled SE was too
  small because every checkpoint reused the same quartets. The pooled SE here shares the same problem, so +18 ± 6 is
  also optimistic. The safe conclusion is that the late net rate is ≥ 0, consistent with v still rising.
- **Linearity** (first checkpoint of each GPU): ρ = 0.003, step 500, 3ε gives 3.2× the ε change (fine); ρ = 0.001,
  step 500, 1.4× (not linear there).

**P19: inconclusive by the recorded confound rule.**
- **The check passed.** The Adam arm reproduces the original rise: Δv(500 → 800) = +14.2 vs +16.2 original at
  ρ = 0.001, and +16.0 vs +15.6 at ρ = 0.003. So the warmed optimizer state is a good stand-in.
- **The plain-gradient arm diverged.** u fell from 94–95 to −142 and −119, and worst-case accuracy to 0.001. That is
  far past the "u more than 10 nats below arm (a)" confound, so its Δv (−36.1 and +2.9) says nothing about v.
- **Why it diverged.** Adam's update is nearly orthogonal to the plain gradient (mean cosine 0.12). Its projection on
  −g still has length ≈ 0.003, and a step that size along the raw gradient direction is far outside the linear range:
  the force probe moved v by ~10 nats for ε = 0.03. So "equal first-order progress" was the wrong way to match the arms.
- **A valid version would match progress in u instead.** For example, plain SGD with a learning rate scanned so that
  u follows arm (a).

**P20: partly.**
- Adam's scaling raises the crossed share at both runs: 0.18 → 0.23 at ρ = 0.001, 0.79 → 1.22 at ρ = 0.003.
- The scaled net is not reliably > 0: −2.2e5 ± 2.0e5 and +2.4e5 ± 4.5e5. This used the 256-quartet subset, which
  §6.1 shows is too small for net rates.

**What this means for the gap that motivated the follow-up.** There was no robust gap. With enough quartets, plain
gradients already predict v rising late at low ρ. Whether Adam matters remains untested (P19).

## 7. Post hoc: what sets ρ½ (not pre-registered)

Prompted by P18 (late drift ≈ 0, so no equilibrium can give the 1/ρ tail). From the existing runs:

- **The restoring force is superlinear.** log R_c against log(floor − v), all 50 probe checkpoints from step 100:
  slope 1.63 (1.42 at steps 100–300, 1.73 from step 500).
- **ρ½ follows 1/τ.** The same 3-parameter curve, fitted to the seed means at each validation step from 200 to 2025,
  fits at every step but one (max error 0.8–2.6 nats; step 600 is the exception at 3.8 nats, with ρ½·τ = 0.59). ρ½ falls
  from 0.0076 to 0.00078 while ρ½·τ stays between 0.78 and 1.13 at the other 22 steps
  (τ = cumulative learning rate in peak-LR steps). Under an equilibrium, ρ½ would settle once the forces balanced.
- **The trajectories alone cannot tell the force law apart.** After step 300, 1/(floor − v) and ln(floor − v) are
  about equally linear in τ (R² 0.82 vs 0.82 at ρ = 0.001; 0.77 vs 0.78 at ρ = 0.003). The probe exponent (1.6) and
  the curve shape in ρ are what point to p between 1.5 and 2.

These replace §3.3's earlier equilibrium argument (see §2 for the history).

### 7.1 P21: does the training budget set ρ½? (design and predictions recorded 2026-11-30, before running)

*Analysis script, written before the runs: `src/analysis/p21_budget.py`. Command: `Docs/checklist.md`.*

**Question.** §7 suggests the curve is a finite-time recovery: v recovers from the dip under a crossed-pair pull until
the learning rate runs out, so ρ½ ∝ 1/τ. The alternative is an equilibrium of two forces that training reaches, with
ρ½ fixed by the forces and independent of the budget. The evidence for 1/τ so far comes from fitting intermediate
checkpoints of the same runs, where the learning rate had not yet decayed. A run that finishes its own, shorter
schedule separates the two.

**Design.**
- **Runs.** Retrain with 2 epochs instead of 5: 810 steps, the same cosine schedule with 5 % warm-up compressed into
  them. Everything else is as in the main grid (data order for the first 2 epochs, LR 5e-6, β 0.1, LoRA, seed 0).
  Cumulative learning rate τ = 405 peak-LR steps, against 1,012.5 for 5 epochs: 2.5× less.
- **ρ values.** ρ ∈ {0, 0.001, 0.003, 0.01, 0.02, 1}, seed 0: 6 runs. ρ = 0 and 1 fix v₀ and the floor, and 0.001–0.02
  cover the steep part at both budgets. Folders are named `rho<ρ>_lr5e-06_beta0.1_seed0_ep2`, so they never mix with
  the main grid.
- **Comparison.** The same 3-parameter curve, fitted the same way (§1), at each run's own best-validation-u checkpoint,
  on HaluEval val and on test. It is compared with the 5-epoch seed-0 runs at the same 6 ρ values, whose ρ½ is
  0.00076 on both val and test.

**Predictions** (ratio = ρ½ at 2 epochs / ρ½ at 5 epochs, on val and on test separately):
- **P21 (finite-time recovery):** 1.8 ≤ ratio ≤ 4 on both.
  - Expected value about 2.9: ρ½·τ ≈ 0.9 at τ ≈ 400 in the intermediate fits (§7), so ρ½ ≈ 0.0022.
  - Pure 1/τ would give 2.5. The slow rise of ρ½·τ at smaller τ points slightly higher.
- **P21-alt (equilibrium):** ratio ≤ 1.3 on both. ρ½ is a property of the forces, not of the budget.
- **Between 1.3 and 1.8, or val and test disagreeing:** partial. Report as is.
- **Secondary:**
  - v at ρ = 0 is less negative after 2 epochs than after 5 (−88.7): the weak ρ = 0 drift has had less time.
  - The curve still fits all 6 points with max error ≤ 3 nats.

**What could confound it.**
- Two epochs also means less repetition of the data and a lower final u (≈ 100 instead of ≈ 115). Margins saturate
  less, which keeps crossed pairs "live" for longer. That would make c larger and pull the ratio below 2.5.
- The warm-up is 41 steps instead of 102, so the early dip happens at higher learning rate. All ρ ≤ 0.01 share it, so
  it moves v₀ more than ρ½.
- Neither confound would produce ratio ≤ 1.3 under finite-time recovery, so the two hypotheses remain separable.

**Cost.** 6 runs × ≈ 1.9 h (810 steps at ≈ 5.2 s plus evaluation), in 3 pair jobs of ≈ 2 h, ≈ 12 GPU-h in total.
The runs collect themselves into `results/qwen3-4b/runs/` when they finish.

**Outcome (2026-12-02; `p21_budget.py`, `figures/p21_budget.json`). P21 supported on both splits.**

| | ρ½, 2 epochs | ρ½, 5 epochs | ratio | verdict |
|---|---|---|---|---|
| val | 0.00218 | 0.00076 | **2.88** | finite-time recovery |
| test | 0.00227 | 0.00076 | **2.99** | finite-time recovery |

v at the best checkpoint (val; 2 epochs / 5 epochs): ρ = 0: −72.4 / −88.7; 0.001: −51.0 / −37.9; 0.003: −30.8 / −19.4;
0.01: −13.5 / −5.9; 0.02: −7.3 / −1.6; 1: −1.8 / −1.8.
- **Ratio.** In range on both splits and at the expected ≈ 2.9. An equilibrium (≤ 1.3) is ruled out.
- **Secondary.** v at ρ = 0 is less negative after 2 epochs (−72.4 vs −88.7). The curve fits all 6 points within
  0.8 nats (val) and 0.6 (test), against 1.9 / 1.5 at 5 epochs.
- **ρ½ · τ.** 0.88 / 0.92 at τ = 405 against 0.77 at τ = 1,012.5: the same slow rise at smaller τ as in the
  intermediate fits (§7), so the ratio exceeds the pure-1/τ 2.5.
- **Confounds.** The 2-epoch runs end at best val u 90–94 (78 at ρ = 1), against ≈ 115 (106). Less saturation was
  expected to push the ratio below 2.5; the measured ratio is above it, so this confound did not dominate.
- **Scope.** Seed 0 only, as designed; the 5-epoch comparison uses the same seed and the same 6 ρ.

## 8. Other tests and open points

**Cheap, on data we already have:**
1. **Recovery speed vs ρ.** After the step-100 dip, v should relax at a rate proportional to ρ. A first look (§7):
   the slope of 1/(floor − v) against τ, divided by ρ, is 0.0096 at ρ = 0.001 and 0.0095 at ρ = 0.003; it is noisy
   at the other ρ.
2. **Gradient share over training, for every ρ** (from `train_log.jsonl`). The crossed share should peak while |v| is
   large and fall as v is corrected, and the peak should be relatively larger at smaller ρ.
3. **Seeds 1–2 at the low ρ values.** Done: seeds 1–2 at ρ = 0.0003, 0.001, 0.003 and 0.01 (complete
   2026-12-01). ρ½ moved 0.00072 → 0.00077 on val and 0.00073 → 0.00078 on test.

**Costly, only if the paper needs it:**

4. **Remove the drift.** Train at ρ = 0 with a small penalty that holds the prefix log-probabilities at their
   untrained values (a KL or SFT anchor on the prefix tokens). If the drift is sharpening, v should stay near the
   floor without any crossed pairs.
5. **Even out predictability.** Rebuild a small set of quartets whose warm and neutral prefixes are equally
   predictable under the base model. The explanation predicts that v₀ shrinks roughly in proportion to the difference
   in uncertain-token counts.

**Other models.** The fitted law (not the force probe) is tested on Qwen3-1.7B and OLMo-2-7B with
ρ ∈ {0, 0.001, 0.003, 0.01, 1}: P17 in `Docs/project_plan.md` §3.

**Open points:**
- **Adam's role is untested.** P19 diverged; a u-matched SGD arm would settle it.
- **The force law exponent.** p ≈ 1.6 comes from plain-gradient rates on two probe subsets; the curve shape is
  consistent with 1.5–2.
- **The causal claim in §3.1 is correlational.** That the drift comes from squeezing rests on the per-token pattern
  alone; test 4 would establish it.
- **The floor and the period token are separate effects** that this explanation does not cover.
