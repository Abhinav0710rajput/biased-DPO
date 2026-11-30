# Why v follows a hyperbola in ρ: a working explanation

*Draft 2026-11-30, for checking. Qwen3-4B, β = 0.1, LR 5e-6. Numbers are from `results/qwen3-4b/` (best-validation-u
checkpoint; 3 seeds at ρ ∈ {0, 0.02, 0.05, 0.125, 0.25, 0.5, 1}, 1 seed at ρ ∈ {0.0003, 0.001, 0.003, 0.01}).
"Evidence" marks what the data show; "hypothesis" marks what is inferred and still needs a test.*

> **Update 2026-11-30 (force probe, `Docs/force_probe.md` → Outcome).** The restoring force (§3.2) is confirmed
> directly: crossed updates raise v at a rate ≈ 153 × (floor − v), on prefix tokens. The drift (§3.1) is mostly an
> early event shared by every run (first ~100 steps), then a weak constant drift (≈ −14 per unit step). It does not
> stop at v₀, so the "−a(v − v₀)" form below is wrong: v₀ is where ρ = 0 ends, not an attractor. Constant drift
> against restoring ∝ (floor − v) gives the 1/ρ tail and ρ½ = D/(k|v₀ − floor|) ≈ 0.0010 from measured rates (fit:
> 0.0007). The plain-gradient balance leans toward the drift by a factor of about 2–3, within noise. Still open: the
> continued late rise at ρ ≤ 0.02.

## 1. What we see (evidence)

The tone gap v = ½(CW+IW) − ½(CN+IN) (in r = log π − log π_ref) fits one curve over all 11 values of ρ:

  v(ρ) = floor + (v₀ − floor) / (1 + ρ/ρ½)

| set | v₀ (ρ = 0) | floor | ρ½ | max. error |
|---|---|---|---|---|
| HaluEval val | −88.9 | −1.1 | 0.00072 | 1.3 nats |
| HaluEval test | −89.4 | −2.9 | 0.00075 | 1.4 nats |
| SciQ | −69.2 | −4.0 | 0.0015 (drifts 0.0009 → 0.0023 with ρ) | 4.0 nats |

So 0.07 % crossed pairs remove half of the tone gap, and 1 % removes about 95 %. For ρ ≫ ρ½ the same curve reads
ρ · (v − floor) ≈ constant, which is the "v ∝ 1/ρ" pattern we noticed first.

Three more facts the explanation has to cover:
- **It is a prefix effect.** The text before the answer carries the whole hyperbola (prefix v: −87.7 at ρ = 0, about
  −5 from ρ = 0.02). Answer-token v changes slowly and roughly linearly in log ρ (−5.4 → −2.7), with no half-point.
- **Every run first drifts, then recovers.** At step 100, v is −64 / −55 / −42 / −17 at ρ = 0 / 0.02 / 0.05 / 0.125.
  Runs with ρ > 0 then climb back; ρ = 0 keeps drifting slowly (−75 at step 400, −89 at step 2025).
- **w moves on a ~40× larger ρ scale** (half-point ρ_w ≈ 0.03), so the explanation for v must not apply to w
  unchanged.

## 2. The explanation in one paragraph (hypothesis)

Two forces act on v, and the hyperbola is where they balance.
- **A drift** pushes v down. Matched pairs never compare a warm response with a neutral one, so the loss has no term
  in v. Training still lowers the probability of prefix tokens as a side effect, and warm prefixes have more tokens
  that can be lowered.
- **A restoring force** comes only from crossed pairs, because they are the only pairs with v in their margin. Its
  strength is proportional to ρ and to how far v is from 0.

A drift with its own limit (v₀) balanced against a restoring force proportional to ρ·v gives exactly the fitted curve.
ρ½ is the ratio of the drift's stiffness to the crossed pairs' stiffness per unit of ρ. ρ½ is tiny because the drift
is a weak side effect, while the crossed-pair gradient is direct and is not yet saturated when v is large.

## 3. Step by step

### 3.1 Where the drift comes from: prefix tokens lose probability as a side effect

In a matched pair (CW vs IW, or CN vs IN) both responses share the same tone prefix. Its tokens have the same
log-probability in both, so they cancel in the margin and **get no direct gradient** at ρ = 0. They still change,
because every update to the answer tokens also changes the shared weights.

Evidence: the change on prefix tokens at ρ = 0 (val, mean of 3 seeds), binned by how likely each token was under the
untrained model:

| untrained log π_ref of the token | < −8 | −8 … −4 | −4 … −2 | −2 … −1 | −1 … −0.1 | > −0.1 |
|---|---|---|---|---|---|---|
| r, warm prefixes | −9.5 | −10.4 | −8.2 | −6.7 | −4.4 | −0.6 |
| r, neutral prefixes | −4.6 | −6.8 | −7.5 | −5.8 | −5.1 | −0.7 |

- **The pattern:** tokens the base model was already near-certain of (> −0.1) barely move. Every token with real
  uncertainty loses 4–10 nats.
- **This fits the "squeezing" effect** described for DPO's negative gradient (Ren & Sutherland, *Learning Dynamics of
  LLM Finetuning*, ICLR 2025): pushing down rejected responses concentrates probability on each position's most likely
  token, so everything else loses mass.
- **Why warm loses more:** warm prefixes contain about **3× as many uncertain tokens**. 40 % of warm prefix tokens are
  below −4 nats under the base model, against 14 % of neutral ones. Warm tokens also fall further in the two lowest bins.

So the drift is not a preference against warmth as such; it is sharpening that hits less predictable text. In this
dataset the warm phrasing is the less predictable text.

**Hypothesis, as a dynamic:** the drift pulls v toward a limit v₀, with some stiffness a.

  dv/dt (drift) ≈ −a · (v − v₀)

### 3.2 Where the restoring force comes from: only crossed pairs see v

The four margins are CW−IW = u+w, CN−IN = u−w, CW−IN = u+v and CN−IW = u−v. Only the crossed pairs (weight ρ/2 each)
contain v. Their gradient on v is

  ∂L/∂v = −(ρ/2) · β · [σ(−β(u+v)) − σ(−β(u−v))]

- **Its direction always points v back to 0.**
- **Its size is proportional to ρ.**
- **Near the operating point it grows with |v|:** when v < 0, the CW−IN margin shrinks, so its loss is no longer
  saturated.

To first order:

  dv/dt (restoring) ≈ −ρ · k · v

This is also the only route by which prefix tokens get a direct gradient. In CW vs IN the warm prefix is in the chosen
response and the neutral one in the rejected response, and CN vs IW has the reverse.

Evidence that it acts on the difference only:
- At ρ = 0.02, neutral prefix tokens still lose 5–6 nats each, as at ρ = 0. Warm prefix tokens now lose only 2–3.
- The crossed loss cancels the warm-vs-neutral part of the drift and leaves the shared part alone.

### 3.3 The balance gives the hyperbola

Setting the two rates equal:

  a · (v₀ − v*) = ρ k v*  ⇒  v* = v₀ / (1 + ρ / ρ½),  with ρ½ = a / k

That is the fitted curve, with no extra parameters. The floor (about −1 to −3) is a separate, smaller effect: the
answer and period tokens carry about −3 to −4 and +2 to +5 at high ρ, and the prefix itself levels off near −5. The
prefix mechanism does not set the floor.

The dynamics fit the same picture.
- **Early:** the drift is fastest at the start, when updates are largest. The restoring force only grows once |v| is
  large, so every run first dips (the step-100 excursion), and the dip is shallower when ρ is larger.
- **After the dip:** runs with ρ > 0 recover toward v*, and faster when ρ is larger.
- **Later in training:** u grows past about 100 nats and the margins saturate (βu ≈ 11), so both forces fade and v
  freezes near the balance point. That is why the curves are flat after about step 500–1000, except ρ = 0, which has no
  restoring force at all.

### 3.4 Why ρ½ is so small (about 0.0007)

ρ½ = a / k, so it is small when the drift is weak (small a) or the crossed restoring force is strong (large k). Both
seem to hold.
1. **The drift has no gradient of its own** (section 3.1); it is a side effect of the answer-token updates. That makes
   a small.
2. **Crossed pairs stay "live" while matched pairs saturate.** Once u is large, a matched pair's gradient is about
   σ(−βu) ≈ 10⁻⁵. While v is far from 0, a crossed pair's margin u+v is much smaller, so its gradient is orders of
   magnitude larger. Per unit of weight, crossed pairs therefore carry far more of the remaining gradient than their
   share ρ suggests.
   - Measured earlier: at ρ = 0.02, the crossed pairs' share of the gradient rose from 2 % (nominal) to 7.4 %, then
     fell back to 3.3 % as v was corrected.

### 3.5 Why SciQ is less well corrected (hypothesis)

- **The drift generalises fully;** sharpening is a property of the model, not of the data.
- **The restoring force does not.** It is learned on HaluEval-style warm and neutral prefixes, and the correction
  transfers only partly to SciQ's differently worded prefixes.
- **Result:** a larger half-point (0.0015), and a fit that gets worse as ρ grows.

### 3.6 Why w behaves differently (hypothesis, less certain)

For w the two kinds of pair swap roles.
- **Matched pairs contain w** in their margins (u ± w) and hold it at 0. Their gradient is saturated, so that hold is
  weak.
- **Crossed pairs are blind to w** but update the answer tokens differently in the two tones. That creates a w drift
  as a side effect, of size proportional to ρ.

The same algebra then gives w(ρ) = w₀ + Δ · ρ / (ρ + ρ_w), which is the form we fitted (ρ_w ≈ 0.03). The half-point is
much larger than v's because here the side effect scales with ρ, and the restoring force does not. The fact-gap plot
fits this: up to ρ = 0.25 only the warm fact gap shrinks, and the neutral one stays flat. Most of the turn back up at
high ρ sits on the sentence-final period, which this sketch does not cover.

## 4. What would test it

Cheap, on data we already have:
1. **Recovery speed vs ρ.** After the step-100 dip, v should relax at rate a + ρk, i.e. linearly in ρ with an intercept.
   Validation is scored every 25 steps up to step 300, so the rate can be fitted per run. A rate that is not linear in
   ρ would count against the model.
2. **Gradient share over training, for every ρ** (from `train_log.jsonl`). The crossed share should peak while |v| is
   large and fall as v is corrected. The peak should be relatively larger at smaller ρ.
3. **Seeds 1–2 at the low ρ values (running now).** ρ½ should stay near 0.0007 on test and validation.

Costly, only if the paper needs it:

4. **Remove the drift.** Train at ρ = 0 with a small penalty that holds the prefix log-probabilities at their untrained
   values (a KL or SFT anchor on the prefix tokens). If the drift is sharpening, v should stay near the floor without
   any crossed pairs.
5. **Even out predictability.** Rebuild a small set of quartets whose warm and neutral prefixes are equally predictable
   under the base model. The model predicts that v₀ shrinks roughly in proportion to the difference in uncertain-token
   counts.

## 5. Open points

- **The model is linear.** The real restoring force is sigmoid-shaped in v and fades as u saturates. The single-ρ½ fit
  working on val and test suggests the balance is set early, while things are still close to linear, but this is not
  shown directly.
- **The causal claim in 3.1 is only correlational so far.** That the drift comes from squeezing rests on the per-token
  pattern alone; test 4 would establish it.
- **The floor and the period-token behaviour are separate effects** that this explanation does not cover.
