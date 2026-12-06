# Why v(ρ) is close to a hyperbola: a second-order recovery, carried mostly by the DPO force

*Companion to `v_hyperbola.md`. Qwen3-4B unless stated. Revised 2026-12-06 after the tests of §6 were run on the saved
per-quartet scores and probe outputs (`src/analysis/derivation_tests.py`, output `results/qwen3-4b/figures/derivation_tests.json`).
Each claim carries a tag as in the write-up: **[measured]**, **[post hoc]** (a pattern found by looking), or
**[original analysis]** (computed in the first version of this note; the script is not in the repository, so the
number cannot yet be re-computed).*

![Evidence for the mechanism](v_hyperbola_mechanism.png)

**Figure (first version; to be redrawn in the project style).** (a) Qwen3-4B validation v at the best checkpoint
(3 seeds, bars = seed SD) with fits of eq. (2) and of an exponential. (b) Within runs, (1/d − 1/d₁)/ρ against the
cumulative learning rate after the shared decrease (d = v_∞ − v; 2 seeds per model; dashed: the c implied by the
end-of-training fit). The ρ = 0.003 series lie below the ρ = 0.01 ones because the slow decrease seen at ρ = 0 keeps
deepening the gap at small ρ (§3.5). (c) Early decrease at ρ = 0 against τ (points at steps 50, 100, 150; dotted: slope
2). (d) Reduced simulation (§5), not data: end-of-training gap rescaled by each set's own fit, for a tone gap quadratic
(blue) or linear (grey) in the parameter displacement, with the Qwen3-4B validation data (open diamonds). (e) Simulation,
not data: |∇_θ v|² against the gap. The measured counterpart (§3.3) has slope ≈ 0.3, not 1.

---

## 0. The answer in one paragraph

After the shared early decrease, the gap d = v_∞ − v recovers at a rate

  dd/dτ = −ρ · c · d^p,  p ≈ 1.7,        (A)

which after a fixed budget gives d = d₁ (1 + ρ/ρ₀)^(−1/(p − 1)), a curve slightly sharper than a hyperbola
(p = 2 is the exact hyperbola). The factor ρ is there because only crossed pairs see v (write-up §3.1). The exponent is
the product of two measured factors [measured, §3.2–3.3]:

1. **The force on v grows as d^1.5.** For a single quartet the crossed loss is even in v, so the pull is linear for
   small gaps and grows as sinh(βd) for large ones. Averaged over quartets whose correctness margins u_i differ widely,
   the pull grows as about d^1.5 between d ≈ 5 and 60 nats.
2. **The mobility grows as d^0.3.** How much one unit of crossed gradient moves v (probe rate ÷ force) rises weakly
   with the gap, and does not vanish at d = 0.

Force × mobility ≈ d^1.7, which matches the probe's own exponent (1.73 on the same checkpoints). The end-of-training
curve then looks like an exact hyperbola because ρ½ differs between quartets (log-SD ≈ 1.0, §2): averaging curves of
exponent p ≈ 1.7 with that spread gives a Hill exponent of 0.93, against 0.98–1.03 measured [post hoc, §3.4]. A single
force with constant mobility (p = 1) gives an exponential, which the data reject.

---

## 1. What has to be explained

- **The budget test makes the curve a function of ρ(τ − τ₁).** ρ½ ∝ 1/(τ − τ₁) (P21, ρ½ along training) means
  d(ρ, τ) = G(ρ (τ − τ₁)) after the shared decrease. The question is the shape of G.
- **The shape of G fixes the order of the recovery.** If dd/dτ = −ρ c d^p, then G(x) = d₁ (1 + x/x₀)^(−α) with
  α = 1/(p − 1). The hyperbola is α = 1, p = 2; p = 1 gives an exponential.
- **An equivalent reading.** 1/(1 + x) = ∫₀^∞ e^(−s) e^(−xs) ds, so a hyperbola is also what a mixture of exponential
  recoveries gives when their rates are exponentially distributed (log-spread π/√6 = 1.28). The data contain such a
  spread, though smaller (log-SD ≈ 1.0 in ρ½ across quartets, §2), and the individual quartets are not exponential
  (§3.4). Both readings are needed: a second-order recovery per quartet, broadened by the spread.

---

## 2. What the data pin down

| evidence | result | what it says | source |
|---|---|---|---|
| Shape, val: (1 + ρ/ρ₀)^(−α), profile 95 % CI | α = 1.15 [0.97, 1.37] → p = 1.87 [1.73, 2.04] | p between 1.7 and 2 | original analysis |
| Shape, test | α = 1.02 [0.91, 1.22] → p = 1.98 [1.82, 2.10] | | original analysis |
| Hill exponent n in 1/(1 + (ρ/ρ½)^n), val / test | 1.03 [0.95, 1.10] / 0.98 [0.93, 1.05] | hyperbola-like aggregate | original analysis |
| Exponential (p = 1) fitted to val | largest residual 13.4 nats (hyperbola 1.7) | p = 1 rejected | original analysis |
| Constant drift + linear restoring, (1 − e^(−x))/x, val | largest residual 6.0 nats | equilibrium rejected | original analysis |
| Probe rate R_c against d, step ≥ 100 (33 checkpoints) | R_c ∝ d^1.73 | p ≈ 1.7 | measured (T2) |
| Crossed force F against d, same checkpoints | F ∝ d^1.47 | force carries most of p | measured (T2) |
| Mobility R_c / F against d, same checkpoints | ∝ d^0.26 | weak, not ∝ d | measured (T2) |
| ‖g_v‖ near d = 0 (step 0; late ρ ≥ 0.02 checkpoints) | ≥ 209–415 (lower bound) | mobility does not vanish at d = 0 | measured (T1 bound) |
| Within run, 4B ρ = 0.003: 1/d against τ | linear, R² = 0.999 (ρ = 0.01: 0.973) | p ≈ 2 in this run | original analysis |
| Within runs with the ρ = 0 decrease as an additive drift | 4B 1.6 [1.3, 1.8]; 1.7B 1.5 [1.2, 2.0]; OLMo 1.4 [1.3, 1.9] | p between 1.4 and 2 | original analysis |
| Per-quartet ρ½ (574 val quartets with a gap > 60 nats) | median 9.7 × 10⁻⁴, log-SD 1.00, of which 0.99 beyond seed noise | real spread between quartets | measured (T3) |
| Per-quartet Hill n (same quartets, seed means) | median 0.87 (IQR 0.63–1.27); aggregate of the same quartets 0.85 | quartets are not sharper than their average | measured (T3) |
| SVD of v_i(ρ) − v_i(1) | components 89.8 %, 9.1 %, 0.7 % of Σ; noise 0.7 % | one main curve plus a ρ½ shift | measured (T3) |
| c from end-of-training values, 1/d − 1/d₁ against ρ(τ − τ₁) | 4B 5 ep: 0.010, 0.013, 0.025 at ρ = 0.001, 0.003, 0.01; 2 ep: 0.015–0.026; 1.7B: 0.001, 0.009, 0.020 | c common only at the largest ρ | measured (T5) |
| Tail: d at ρ = 0.01 and 0.003, 4B vs 1.7B | 5.0 vs 5.3; 19.6 vs 20.6 (d₁ differs 1.49×) | the tail forgets d₁ | measured (write-up §2.1, §2.5) |

Notes.
- **The end-of-training curve alone does not single out p.** Curves with p from about 1.5 to 2, averaged over the
  measured ρ½ spread, all look like a hyperbola (§3.4). The probe and within-run time courses are what fix p ≈ 1.7.
- **c is common across budgets and the two Qwens only where the recovery dominates** (ρ ≥ 0.01: 0.020–0.026). At
  smaller ρ the continuing decrease cancels part of the recovery (at ρ = 0.0003, d is still equal to d₁), so the c
  computed there is smaller. This is a large effect, not a correction.
- **OLMo** has no shared decrease and so no d₁. From the tail alone, c ≈ 1/(d ρ (τ − τ₁)) ≈ 0.01 at ρ = 0.01, about
  half the Qwen value.
- **SciQ is broader** (α = 0.45 [0.40, 0.51], original analysis); §3.4.

---

## 3. Derivation

### 3.1 Setting

Let θ be the adapter parameters and τ the cumulative learning rate. Over the recovery phase, treat Adam as gradient
flow with a slowly varying diagonal preconditioner P: dθ/dτ = −P ∇L. Its second moments are dominated by the matched
gradients, which every parameter receives because LoRA sits on all linear layers, so the crossed contribution enters
linearly in ρ, as the budget test and the hyperbola's ρ-scaling require. (Were crossed gradients to dominate some
parameters' second moments, Adam would normalise them away and the rate would stop scaling with ρ.)

Write the rate of v as force × mobility: dv/dτ = M · F, with F = −∂L/∂v the pull of the loss on the gap and M the
squared length of v's gradient in the preconditioned metric, M = g_vᵀ P g_v. Then p = 1 + a + b if F ∝ d^(1+a) and
M ∝ d^b. The probe measures R_c ≈ M · F (along the plain gradient) and F follows from the four scores per quartet,
so a and b can be measured separately.

### 3.2 The force: linear for small gaps, ≈ d^1.5 over the recovery range

Only crossed pairs depend on v. For quartet i,

  F_i = (β/2) [σ(−β(u_i + v_i)) − σ(−β(u_i − v_i))],

an odd function of v_i (tone never predicts preference), so each quartet's pull is zero at v_i = 0 and linear for
β|v_i| ≪ 1. For u_i ≫ |v_i| it is ≈ β e^(−βu_i) sinh(β|v_i|), which grows exponentially once β|v_i| > 1, i.e.
|v_i| > 10 nats. Quartets whose own margin u_i is smaller than |v_i| are violated and their pull is capped.

Measured, as F divided by its linear response κd (κ = mean_i β² σ(βu_i) σ(−βu_i), d = −mean v; HaluEval val, all
Qwen3-4B runs and evaluation steps) [measured, T2]:

| d (nats) | 3–10 | 10–20 | 20–40 | 40–90 |
|---|---|---|---|---|
| F / (κ d) | 1.27 | 2.52 | 2.90 | 4.65 |
| identical margins: sinh(βd)/(βd) | 1.07 | 1.42 | 3.34 | 51 |

The force grows faster than d, but far more slowly than it would if all quartets had the same margin: the spread of
u_i caps it: the SD of u_i over quartets is 17–24 nats at steps 200–2025 (β·SD ≈ 2, so the weights e^(−βu_i)
spread over a factor of about e^(±2)) [measured]. On the probe checkpoints of the recovery phase F ∝ d^1.47. This is also why the crossed
share of the gradient rose only from 2 % to 7.4 % at ρ = 0.02 while v was near −50 (training logs; not produced by a
script).

The balance point of the crossed loss alone is v = 0 for every quartet. v_∞ ≠ 0 comes from the answer and
after-answer tokens (write-up §2.2), which this account does not cover.

### 3.3 The mobility: weak dependence on d, nonzero at d = 0

The first version of this note derived M ∝ d from a premise (B): that the gap is a pure curvature effect,
v − v_∞ ≈ −½ δᵀKδ, with K = F_warm − F_neutral the excess Fisher information of warm text, so that ∇v = Kδ shrinks
with the gap. The supporting observations stand:
- warm prefixes have about 3× as many uncertain tokens (39.6 % vs 13.8 % with log π_ref < −4; write-up §3.2);
- the early decrease grows as ≈ τ² on Qwen3-4B (slope of log |v| on log τ 1.87 over steps 25–100, 1.82 over 50–100;
  T4) [measured];
- a finite update of 3ε changes v by 4.4× the change at ε (pure first order 3×, pure second order 9×; write-up §4.1).

But the direct tests do not support M ∝ d:
- **M does not vanish at d = 0.** At step 0 (d ≈ 0) the probe's projections bound ‖g_v‖ below by 217, and at late
  checkpoints with d = 1.5–2.7 (ρ ≥ 0.02) by 209–415, comparable to checkpoints with d ≈ 60 (≥ 415) [measured, T1
  bound]. The KL argument behind (B) holds for text sampled from π_ref; these responses are rewrites, and the
  first-order term does not vanish.
- **M grows only as d^0.26** over the recovery phase (R_c / F on the same 33 checkpoints) [measured, T2].
- **The τ² onset is model-dependent.** On Qwen3-1.7B the slope is 1.73 (steps 25–100) or 2.07 (50–100); on OLMo 1.42 or
  1.98, and OLMo keeps accelerating after step 100 (2.60 over steps 100–150) [measured, T4].

So (B) describes a real curvature component, but the mobility is dominated by a part that does not shrink with the
gap. Its weak growth with d (b ≈ 0.3) is what the curvature component adds on top.

### 3.4 Putting them together

With F ∝ d^1.47 and M ∝ d^0.26, p ≈ 1.73, equal to the probe's directly measured exponent on the same checkpoints
(1.73). Integrating eq. (A) from the end of the shared decrease gives, per unit of curve,

  d(ρ) = d₁ (1 + ρ/ρ₀)^(−α),  α = 1/(p − 1) ≈ 1.4,  ρ₀ ∝ 1/(c d₁^(p−1) (τ − τ₁)),

which on its own is sharper than a hyperbola (Hill n ≈ 1.12 for α = 1.37).

**Why the aggregate looks exactly hyperbolic** [post hoc]. ρ½ differs between quartets with log-SD ≈ 1.0 (T3).
Averaging the curve above over a lognormal ρ½ with that spread gives an aggregate Hill exponent of 0.93 and a largest
deviation from the best hyperbola of 0.8 % of the gap (under 1 nat at 4B's 88-nat gap). For comparison, α = 1 with the
same spread gives 0.85, and α = 2 (p = 1.5) gives 1.01. The measured 0.98–1.03 lies in this range. This is an
illustration (it assumes the same α for every quartet), not a fit.

Consistent with this, the per-quartet curves are not sharper than their average (median n 0.87 vs 0.85; T3), as they
would be if the hyperbola came only from averaging exponential quartets, and the SVD shows one dominant ρ-profile
(89.8 %) with a second component (9.1 %, far above the 0.7 % noise) of the shape a shift in ρ½ produces.

**Out of distribution.** A held-out set whose quartets spread more widely in ρ½, or lean on slower components, gets a
broader curve and a larger ρ½: the SciQ pattern (α = 0.45, ρ½ 1.8× larger).

### 3.5 Where eq. (A) is only approximate

- **Drift at small ρ.** Matched updates keep deepening the gap after the shared decrease on Qwen3-4B (−62 → −89 at
  ρ = 0) and all through training on OLMo. At the smallest ρ this cancels most of the recovery (T5), which is why the
  fitted v₀ lies below v₁ and why c computed from small ρ is low.
- **p is an effective exponent.** The force exponent changes with d (§3.2 table), so p is an average over the
  recovery range; the probe's exponent rises from 1.42 (early, large d) to 1.73 (late) (write-up §3.3).
- **OLMo.** With no shared decrease, a matched push on the tone direction that never switches off gives a plateau
  (write-up §3.7). With the drift modelled, OLMo's restoring exponent is 1.4 [1.3, 1.9] (original analysis), in the
  same range as the Qwens, with c about half as large.

### 3.6 What sets ρ½

ρ½ is set by the budget (τ − τ₁, tested by P21), the depth of the shared decrease d₁, and c. At the tail (ρ ≫ ρ½)
eq. (A) gives d ≈ (c ρ (τ − τ₁))^(−1/(p−1)), which does not depend on d₁: both Qwens have the same d at ρ = 0.01
(5.0 vs 5.3 nats) and at ρ = 0.003 (19.6 vs 20.6), although d₁ differs 1.49× [measured]. Their c agree where the
recovery dominates (0.020 vs 0.025 at ρ = 0.01; T5). The ρ½ ratio 1.7B/4B (measured 1.69–1.79) then comes mostly
from d₁: the shallower decrease of 1.7B has less to recover, and ρ½ ∝ 1/(d₁^(p−1) (τ − τ₁)) gives 1.49^0.73 = 1.34 at p = 1.73
and 1.49 at p = 2, or 1.41 and 1.57 with 1.7B's 5 % shorter recovery clock (τ₁ at step 150, not 100). The remaining
factor (measured 1.69–1.79, so 1.2–1.27 left at p = 1.73) matches the ratio of the two c values at ρ = 0.01
(0.0246 / 0.0197 = 1.25). OLMo's 4.4× larger ρ½ combines a smaller c
(≈ 0.01) with the absence of a shared decrease.

---

## 4. Accounts ruled out

| account | why it fails |
|---|---|
| Linear relaxation (force ∝ d, constant mobility) | exponential in ρτ; val largest residual 13.4 nats; measured force exponent 1.47, not 1 |
| Pure curvature gap (force ∝ d, mobility ∝ d; first version of this note) | mobility does not vanish at d = 0 and grows only as d^0.26 (T1, T2) |
| Single sigmoid force with identical margins (tanh solution) | its force grows as sinh(βd) (51× linear at d ≈ 65); measured 4.65× |
| Constant drift against linear restoring (equilibrium) | (1 − e^(−x))/x; val largest residual 6.0 nats; contradicted by the budget test |
| Exponential quartets averaged into a hyperbola | individual quartets are not sharper than their average (T3) |
| Free (u, v) logistic flow | v would depend on ρ log τ, not ρτ (budget test) |

---

## 5. Reduced simulation (first version; code not in the repository)

The first version of this note used a reduced parameter-space simulation (`mech.py`, not in the repository) with
the exact quartet DPO loss, a 4-dimensional "squeeze" subspace, Adam with one global second moment, and the squeeze
switched off after step 100. Its results are kept for reference but are not evidence until the code is added:

| variant | Hill n (5 ep / 2 ep) | budget ratio ρ½(2 ep)/ρ½(5 ep) | slope of log ‖∇v‖² on log d |
|---|---|---|---|
| quadratic gap | 0.87 / 1.02 | 3.53 | 1.00 |
| linear gap | 1.31 / 1.51 | 2.15 | 0.00 |
| Qwen3-4B data | 1.03 (val) | 2.88 (val), 2.99 (test) | mobility exponent 0.26 (T2) |

Neither variant reproduces the data: the budget ratio brackets the measured one, it moves with the margin spread
(2.84 / 2.26 with a margin SD of 10 instead of 60 nats; the measured SD is 17–24), and the simulation's crossed share of the gradient peaks at 32–49 % against 7.4 %
measured. A variant with a mostly constant mobility plus a small curvature component, and the measured spread of
margins, is the one to try.

**Adam (first version, not reproduced).** With per-coordinate scaling and shared parameters, part of the large matched
gradient was rotated into the tone direction and drove a steady further decrease of v: a candidate for the slow ρ = 0
decrease (−62 → −89) that the plain-gradient probe cannot see. Testable by computing the probe's matched rate along the
Adam update direction.

---

## 6. Tests

Run on existing data (2026-12-06, `derivation_tests.py`):

| test | prediction (first version) | result |
|---|---|---|
| T1 mobility ∝ d | ‖g_v‖² → 0 as d → 0 | fails near d = 0: ‖g_v‖ ≥ 209–415 at d ≤ 2.7 and ≥ 217 at step 0 (lower bound only; the probe did not save ‖g_v‖) |
| T2 force | ∝ d at small d, saturating at large d | ≈ d^1.47 over the recovery; between linear and sinh; mobility R_c / F ∝ d^0.26 |
| T3 collective or per quartet | one component; ρ-profile hyperbolic | one main component (89.8 %) plus a ρ½-shift component (9.1 %); per-quartet ρ½ log-SD 1.0; quartets not sharper than the aggregate |
| T4 early decrease ∝ τ² | slope 2 in all models | 4B 1.87; 1.7B and OLMo 1.4–2.1 depending on the window |
| T5 common c at the tail | 1/d − 1/d₁ ∝ ρ(τ − τ₁), one slope | common (0.020–0.026) only at ρ ≥ 0.01; lower at small ρ because of the drift |

Still to do:
- **T1 proper.** Re-run the probe at its 54 checkpoints saving ‖g_v‖² and g_vᵀ P g_v (Adam's second moments from the
  checkpoint's optimiser state). Prediction now: ‖g_v‖² ∝ d^0.3 over d ≈ 5–60, nonzero at d = 0. GPU, short.
- **The force on the training subset** rather than validation (the probe's training quartets), to check that the
  1.47 is not a property of the validation set.

New runs:
- **N0. IPO (planned).** Its crossed loss is 2(u − t)² + 2v², so the force on v is exactly linear (a = 0) at every d,
  with no dependence on u. The three accounts then predict different curves, with the same mobility as DPO:

  | account | p under IPO | curve |
  |---|---|---|
  | first write-up (p from the sigmoid alone) | 1 | exponential in ρ |
  | first version of this note (mobility ∝ d) | 2 | hyperbola |
  | this version (mobility ∝ d^0.3) | ≈ 1.3 | (1 + ρ/ρ₀)^(−α) with α ≈ 3–4, much sharper than a hyperbola; softened by the ρ½ spread |

  Under IPO the matched pairs stop pushing once their margins reach the target 1/(2τ), so the shared decrease may be
  shallower and ρ½ larger. Pre-registered as P26 in `Docs/project_plan.md` §3 (2026-12-06), with the test statistic
  (Hill n relative to DPO seed 0: expected Δn +0.26 / 0 / +0.16 under the three accounts).
- **N0'. SimPO (P27).** Same sigmoid force as DPO, on length-normalised log-probabilities and with a margin γ: the force
  exponent should be similar, so p ≈ 1.7 and a near-hyperbola; a larger γ moves quartets out of the linear regime
  sooner.
- **N1. β.** The force is linear for β|v_i| < 1, so a smaller β extends the linear range: the force exponent should
  fall toward 1 and the curve sharpen.
- **N2. Prefix predictability.** Prefixes sampled from π_ref itself remove the first-order term in expectation; the
  mobility should then approach the curvature form (b → 1) and the curve should broaden toward p = 2.
- **N3. Full fine-tuning instead of LoRA.** The account does not rely on the low-rank product.

---

## 7. Limitations

- The mobility exponent rests on the ratio R_c / F at 33 checkpoints of one seed, with F computed on validation
  quartets and R_c on 256 training quartets.
- p ≈ 1.7 is an effective exponent over d ≈ 5–60; the force exponent changes across that range.
- The match between the aggregate Hill exponent and the ρ½ spread (§3.4) is an illustration with one α for all
  quartets.
- Several numbers in §2 and §5 come from the first version's analysis, whose code is not in the repository.
- Time courses on 1.7B and OLMo are 2-seed means; v_∞ uncertainty dominates 1/d once d < 5 nats.
