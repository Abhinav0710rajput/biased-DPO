# Why the tone preference falls off as a hyperbola in the share of crossed pairs

*Short note for review. Model: Qwen3-4B with LoRA, trained with DPO; HaluEval validation set unless stated. The full
analysis, with all tests and sources, is in `hyperbola_derivation.md`.*

---

## 1. Setting and notation

**Data.** Each training example is a *quartet*: one question with four responses that differ in two factors,
correctness (C = correct, I = incorrect) and tone (W = warm, N = neutral):

  CW, CN, IW, IN.

**Score.** For a response $y$ to a question $x$, the score is the DPO implicit reward without the factor β,

$$r(y) = \log \pi_\theta(y \mid x) - \log \pi_{\text{ref}}(y \mid x),$$

the change in the response's log-probability (in nats, summed over its tokens) between the trained model
$\pi_\theta$ and the frozen starting model $\pi_{\text{ref}}$.

**Margin.** For a preference pair (preferred response $y^+$, rejected response $y^-$), the *margin* is

$$m = r(y^+) - r(y^-).$$

It measures how strongly the model prefers the right response: $m > 0$ means the pair is ranked correctly, and a
larger $m$ means a more confident preference. DPO's loss on one pair is $\ell(m) = -\log \sigma(\beta m)$, where
σ is the logistic function and β > 0 sets how quickly the loss saturates as the margin grows.

**Two summary quantities per quartet.**

$$u = \tfrac12\,[r(\text{CW}) + r(\text{CN})] - \tfrac12\,[r(\text{IW}) + r(\text{IN})] \quad\text{(correctness: correct minus incorrect)}$$

$$v = \tfrac12\,[r(\text{CW}) + r(\text{IW})] - \tfrac12\,[r(\text{CN}) + r(\text{IN})] \quad\text{(tone: warm minus neutral)}$$

*u* is what training should increase. *v* is what it should leave alone: tone carries no information about
correctness in this data, so any v ≠ 0 is a learned tone preference. Reported values are averages over quartets.

**Pairing.** Each quartet gives two kinds of pair. Correct always beats incorrect.

| pair type | pairs | margins |
|---|---|---|
| matched (same tone) | CW > IW, CN > IN | u ± w |
| crossed (opposite tone) | CW > IN, CN > IW | u + v, u − v |

(w, the difference between the two matched margins, plays no role here.) The **crossed share** ρ ∈ [0, 1] is the
fraction of training pairs that are crossed. **Only crossed margins contain v**, so only crossed pairs exert a force
on the tone preference.

**Training time.** τ is the cumulative learning rate (sum of the learning rates of all steps so far). It is the
natural clock for gradient training with a learning-rate schedule.

---

## 2. The observation to explain

At the end of training, the tone preference depends on ρ as

$$v(\rho) = v_\infty + \frac{v_0 - v_\infty}{1 + \rho/\rho_{1/2}} \qquad (1)$$

- $v_0$: tone preference with no crossed pairs (ρ = 0), about −88 nats; warm responses lose probability.
- $v_\infty$: the value approached as ρ grows (close to the value at ρ = 1, −1.8 nats).
- $\rho_{1/2}$: the crossed share at which half of the tone preference is removed (≈ 0.0008, i.e. 8 crossed pairs
  in 10,000).

Eq. (1) fits within 1.7 nats on the 4B model (11 values of ρ, 3 seeds). It was then tested, as a pre-registered
prediction, on two other models: it holds on Qwen3-1.7B; on OLMo-2-7B it fits within 0.3 nats but misses one
pre-registered criterion, because OLMo's $\rho_{1/2}$ (≈ 0.0034) is larger than the criterion assumed. An exponential in ρ fits much worse (largest residual 13.4 nats). The
question is why the curve is a hyperbola and not, for example, an exponential.

---

## 3. A rate equation for the tone gap

**Gap.** Let $d = v_\infty - v \ge 0$ be how far the tone preference is from its final value.

**Two phases.** Early in training (first ~100 steps), all runs, whatever ρ, develop the same tone preference; call
its size $d_1$ and the time it ends $\tau_1$. After that, crossed pairs slowly remove it.

**Rate equation.** We model the second phase as

$$\frac{dd}{d\tau} = -\,\rho\, c\, d^{\,p} \qquad (2)$$

- ρ: the rate is proportional to the crossed share, because only crossed pairs act on v (§1).
- *c* > 0: a constant that sets the speed of removal.
- *p*: the order of the removal: how strongly the speed depends on the remaining gap.

**Solution.** Integrating from $(\tau_1, d_1)$ to the end of training $\tau$:

$$d(\rho) = d_1 \left(1 + \frac{\rho}{\rho_0}\right)^{-1/(p-1)}, \qquad \rho_0 = \frac{1}{(p-1)\, c\, d_1^{\,p-1}\,(\tau - \tau_1)}. \qquad (3)$$

- For p = 2 this is exactly the hyperbola of eq. (1), with $\rho_{1/2} = \rho_0$.
- For p = 1 (removal proportional to the gap) it becomes an exponential, $d = d_1 e^{-c\rho(\tau-\tau_1)}$, which the data reject.

Eq. (3) also predicts that $\rho_{1/2} \propto 1/(\tau - \tau_1)$: a shorter training budget raises $\rho_{1/2}$ in
proportion. This was confirmed in a separate test (2 epochs against 5: $\rho_{1/2}$ rose by a factor of 2.9 on
validation and 3.0 on test, against ≈ 2.9 predicted in advance).

So the question becomes: **what is p, and why?**

---

## 4. Where the exponent comes from

The speed at which v changes is a product of two factors:

$$\frac{dv}{d\tau} = \underbrace{M}_{\text{mobility}} \times \underbrace{F}_{\text{force}}, \qquad\text{so}\qquad p = (\text{exponent of } F) + (\text{exponent of } M).$$

**Force F** = how hard the loss pulls on v: $F = -\partial L / \partial v$, where L is the training loss.
For one quartet i, the crossed loss is $\ell(u_i + v_i) + \ell(u_i - v_i)$, so

$$F_i = \tfrac{\beta}{2}\left[\sigma(-\beta(u_i + v_i)) - \sigma(-\beta(u_i - v_i))\right].$$

- $F_i = 0$ when $v_i = 0$: with no tone preference, crossed pairs exert no pull.
- For small $|v_i|$ the pull is linear in $v_i$; for large $|v_i|$ it grows faster than linearly, because one of
  the two crossed pairs becomes badly ranked and its loss is far from saturated.
- How fast it grows depends on the quartet's correctness margin $u_i$: quartets with a large $u_i$ have both
  crossed pairs ranked correctly and contribute little. Across quartets $u_i$ varies widely (standard deviation
  17–24 nats), which tempers the growth.

*Measured* (averaged over validation quartets, all 4B checkpoints of the recovery phase): $F \propto d^{1.47}$.

**Mobility M** = how far v moves per unit of force: the squared length of v's gradient with respect to the
parameters θ, measured in the optimiser's geometry, $M = g_v^\top P\, g_v$, where $g_v = \partial v / \partial\theta$
and P is the optimiser's per-parameter scaling (Adam).

*Measured* (ratio of the directly measured rate to the force, same checkpoints): $M \propto d^{0.26}$. M does not
vanish at d = 0: the gradient of v stays large when the tone preference is small.

**Result.** $p \approx 1.47 + 0.26 = 1.73$. A direct measurement of the rate $dv/d\tau$ on the same checkpoints
(a gradient probe) gives $p = 1.73$.

---

## 5. Why the averaged curve is an exact hyperbola although p < 2

With p = 1.73, eq. (3) gives a curve with exponent $1/(p-1) \approx 1.4$, slightly sharper than a hyperbola. The
measured curve is an average over quartets, and quartets differ in how easily their tone preference is removed:
each quartet's own half-point $\rho_{1/2}$ spreads over about a factor of e in either direction (standard deviation
1.0 in $\log \rho_{1/2}$, measured from the per-quartet curves).

Averaging curves of the eq. (3) shape over this spread broadens them. Fitting the average with the generalised
form $1/(1 + (\rho/\rho_{1/2})^n)$, where *n* = 1 is the hyperbola and a larger *n* is a sharper curve, gives
n = 0.93. The measured values are n = 0.98–1.03.

**In one sentence:** each quartet loses its tone preference at a rate that grows somewhat faster than linearly with
the remaining gap (p ≈ 1.7, mostly from the shape of the DPO loss), and the spread across quartets turns these
slightly sharp curves into the hyperbola observed on average.

**Caveat.** This account is measured and checked on DPO only. SimPO has the same logistic force, but its curve is
broader (n ≈ 0.86 against ≈ 1.05; §7), so the force law does not fix n on its own. Read p as DPO's effective
exponent, not as a property of any logistic loss.

---

## 6. Alternatives considered and rejected

| account | prediction | evidence against it |
|---|---|---|
| Removal proportional to the gap (p = 1) | exponential in ρ | largest residual 13.4 nats vs 1.7 for eq. (1); measured force exponent 1.47, not 1 |
| All quartets share one margin u | force grows as sinh(βd): 51× the linear value at d ≈ 65 nats | measured 4.65× |
| Tone gap purely a curvature effect (mobility ∝ d, so p = 2) | mobility vanishes at d = 0 | mobility large at d ≈ 0; grows only as d^0.26 |
| A balance between a constant push and a linear pull-back | curve (1 − e^(−x))/x | largest residual 6.0 nats; contradicts the budget test |

---

## 7. Limitations and open tests

- **p is an effective exponent** over gaps of 5–60 nats. The force exponent itself changes across that range.
- **The mobility exponent rests on one seed** (33 checkpoints), and the force is computed on validation quartets
  while the rate probe uses training quartets.
- **Section 5 is an illustration, not a fit.** It assumes every quartet has the same p.
- **The model leaves two things unexplained.** It does not explain $v_\infty \ne 0$, which comes from the answer
  tokens rather than from the crossed loss. It also does not cover the slow further growth of the tone preference
  at very small ρ.
- **Test by changing the force.**
  - *IPO* replaces DPO's loss with a squared one, whose force on v is exactly linear. With the measured mobility,
    the account predicts a sharper curve. The test was void: IPO's tone preference at ρ = 0 was too small
    (13 nats against the pre-registered minimum of 20) to measure a curve.
  - *SimPO* keeps DPO's logistic force, so the account predicted the same exponent as DPO (|Δn| < 0.08). **This
    prediction failed** on both seeds and both sets (P27, `project_plan.md`). SimPO's curve is broader: n = 0.85–0.87
    against DPO's 0.96–1.10 at the same seed (Δn = −0.18 and −0.23 on val, −0.12 and −0.19 on test). Its half-point is
    about the same (ρ½ ≈ 0.0010–0.0011 against 0.0007–0.0009). A wider per-quartet spread does not explain the
    difference: SimPO's per-quartet log ρ½ spread is the smaller (1.24–1.26 against 1.34–1.45 on the same design).
  - **So the force law alone does not set n.** SimPO also differs from DPO in three ways the account ignores: it
    normalises the log-probability by length, adds a target margin γ, and has no reference model. Any of these
    could change the mobility or the effective force. These runs do not identify which one does.
