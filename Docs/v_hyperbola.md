# The v hyperbola: what we see, why, and how we test it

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
| position split | `src/analysis/position.py` | — |
| force probe (§5) | `src/analysis/force_probe_report.py` | `results/qwen3-4b/force_probe/summary.json`, `figures/force_probe.png` |

`src/analysis/verify_results.py` checks every analysis output against a recomputation from the per-quartet scores.

Values are at the best-validation-u checkpoint unless stated otherwise. 3 seeds at ρ ∈ {0, 0.02, 0.05, 0.125, 0.25,
0.5, 1}; 1 seed at ρ ∈ {0.0003, 0.001, 0.003, 0.01} (seeds 1–2 running).

---

## 1. What we see (evidence)

The tone gap v = ½(CW+IW) − ½(CN+IN), in r = log π − log π_ref, fits one curve over all 11 values of ρ:

  v(ρ) = floor + (v₀ − floor) / (1 + ρ/ρ½)

| set | v₀ (ρ = 0) | floor | ρ½ | max. error |
|---|---|---|---|---|
| HaluEval val | −88.9 | −1.07 | 0.00072 | 1.3 nats |
| HaluEval test | −89.4 | −2.87 | 0.00075 | 1.4 nats |
| SciQ | −69.2 | −3.95 | 0.0015 (drifts 0.0009 → 0.0023 with ρ) | 4.0 nats |

How the fit is done: unweighted least squares on the per-ρ seed means, exact for v₀ and floor at each ρ½ on a fine
log grid. Fitting seed 0 alone gives the same ρ½ to within 0.00002 on val and test.

So 0.07 % crossed pairs remove half of the tone gap, and 1 % remove about 95 %. For ρ ≫ ρ½ the same curve reads
ρ · (v − floor) ≈ constant, the "v ∝ 1/ρ" pattern we noticed first.

Three more facts the explanation has to cover:
- **It is a prefix effect.** The text before the answer carries the whole hyperbola: prefix v is −87.7 at ρ = 0 and
  about −5 from ρ = 0.02 on. Answer-token v changes slowly and roughly linearly in log ρ (−5.4 → −2.7), with no
  half-point.
- **Every run first drifts, then recovers.** At step 100, val v is −61.8 / −53.0 / −39.6 / −15.8 at
  ρ = 0 / 0.02 / 0.05 / 0.125 (3-seed means); every run with ρ ≤ 0.01 is at −59 to −63. Runs with ρ > 0 then climb
  back. ρ = 0 keeps drifting slowly (−74.8 at step 400, −89.1 at step 2025).
- **w moves on a ~40× larger ρ scale.** Its half-point is ρ_w ≈ 0.03: 0.032 val, 0.028 test, 0.035 SciQ, fitted for
  ρ ≤ 0.25 as w = w₀ + Δ·ρ/(ρ + ρ_w). So the explanation for v must not apply to w unchanged.

## 2. The explanation in one paragraph (current version, revised after the force probe)

Two forces act on v; the curve is where they balance.

**A drift pushes v down.** Matched pairs never compare a warm with a neutral response, so their loss has no term in
v. Training still lowers the probability of prefix tokens as a side effect, and warm prefixes have more tokens that
can be lowered.
- *Measured (§5):* the drift is mostly one large early push, shared by every run, in the first ~100 steps. After that
  it is a weak, roughly constant drift D ≈ 14 (plain-gradient units).
- It does not fade as v approaches v₀. So v₀ is simply where the ρ = 0 run ends after 2,025 steps.

**A restoring force pulls v back.** It comes only from crossed pairs, because only they have v in their margin. Its
strength is proportional to ρ and to how far v is from the floor.
- *Measured (§5):* rate ≈ k · (floor − v) with k ≈ 150, about 90 % on prefix tokens.

**The balance.** A constant drift against a restoring force ρ·k·(floor − v) balances at v − floor = −D/(ρk): the 1/ρ
tail of the curve.
- So ρ½ = D / (k · |v₀ − floor|). The measured rates give ≈ 0.0010, against 0.0007 from the fit.
- ρ½ is tiny because the drift is a weak side effect, while the crossed gradient is direct and stays unsaturated
  while v is large.

**What the first version got wrong.** It modelled the drift as a pull toward v₀ with a stiffness a, i.e.
dv/dt = −a(v − v₀), so that ρ½ = a/k. That predicts the same curve. The force probe shows instead that the drift does
not weaken near v₀, and that the restoring force points to the floor, not to 0.

**Still open.** The plain-gradient balance leans slightly toward the drift (a factor of about 2–3, within noise),
while v keeps rising at low ρ late in training. The follow-up in §6 tests whether Adam's per-parameter scaling closes
that gap.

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
- At steps 1000 and 2025 it is negative in every run (pooled −13.7 ± 2.9), including ρ = 0 at v ≈ −90.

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
- The crossed-only rate is R_c ≈ 153 × (floor − v) (median; range ≈ 120–240) wherever v ≤ −10, 76–93 % on prefix
  tokens.
- Near v ≈ 0 a crossed update lowers v slightly. Its zero lies below 0, toward the floor.

### 3.3 The balance gives the curve

With a weak, constant drift D and a restoring rate ρ·k·(floor − v):

  dv/dt ≈ −D + ρ k (floor − v)   ⇒   v* − floor = −D / (ρ k)

That is the 1/ρ tail of v(ρ) = floor + (v₀ − floor)/(1 + ρ/ρ½), with ρ½ = D / (k · |v₀ − floor|). At small ρ the
balance point is beyond what 2,025 steps reach, so v stays near where the ρ = 0 run ends (v₀). The fitted curve joins
the two regimes.

**From the measured rates (§5, post hoc):** D = 13.7, k = 153 and v₀ − floor = −89.1 give ρ½ ≈ 0.0010 (0.0009–0.0012
over the spread of k). The fit gives 0.0007.

**The floor** (about −1 to −3) is a separate, smaller effect. At high ρ the answer and period tokens carry about −3 to
−4 and +2 to +5, and the prefix itself levels off near −5. The prefix mechanism does not set it.

**The dynamics fit the same picture.**
- **Early:** the large early drift (≈ 650 per unit step) against the restoring force sets a dip of depth ≈ 650/(ρ·150).
  That is ≈ 17 at ρ = 0.25 (observed prefix v −12 at step 100) and ≈ 4 at ρ = 1 (observed −3 to −5). At ρ ≤ 0.02 the
  predicted depth exceeds what 100 steps can reach, so time limits the dip (all at −53 to −63).
- **Later:** runs with ρ > 0 recover toward v*, faster when ρ is larger.
- **Late:** u grows past about 100 nats and the margins saturate (βu ≈ 11), so both forces fade and v changes slowly.

### 3.4 Why ρ½ is so small (about 0.0007)

ρ½ = D / (k · |v₀ − floor|) is small when the drift is weak (small D) or the crossed restoring force is strong
(large k). Both hold.
1. **The drift has no gradient of its own** (§3.1). It is a side effect of the answer-token updates, so D is small:
   ≈ 14 late in training, against R_c in the thousands while v is far from the floor.
2. **Crossed pairs stay "live" while matched pairs saturate.** Once u is large, a matched pair's gradient is about
   σ(−βu) ≈ 10⁻⁵. While v is far from 0, a crossed pair's margin u+v is much smaller, so its gradient is orders of
   magnitude larger. Per unit of weight, crossed pairs therefore carry far more of the remaining gradient than their
   share ρ suggests.
   - From the training logs (not re-derived by a script): at ρ = 0.02 the crossed pairs' share of the gradient rose
     from 2 % (nominal) to 7.4 %, then fell back to 3.3 % as v was corrected.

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
`results/qwen3-4b/figures/force_probe.png`.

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

**Post hoc (not a recorded prediction): the probe gives ρ½ without fitting it.** With D = 13.7, k = 153 and
v₀ − floor = −89.1 on the probe subset, ρ½ = D / (k · |v₀ − floor|) ≈ 0.0010 (0.0009–0.0012 over the k interquartile
range). The fit on val gives 0.0007.

**What changed in the explanation:** folded into §2–3 above. In short:
- the drift is mostly an early shared event, then a weak constant drift that does not stop at v₀;
- the restoring force is proportional to the distance from the floor, not from 0;
- the 1/ρ tail and the dip depths follow from the measured rates;
- the late rise at low ρ is not explained by plain gradients (§6).

## 6. Follow-up: is the late gap real, and is it Adam? (design and predictions recorded 2026-11-30, before running)

*Status: job `4b-gap` to be submitted; command in `Docs/checklist.md`. Scripts: `src/eval/force_probe.py --tag n1024`,
`src/eval/continue_train.py`.*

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

## 7. Other tests and open points

**Cheap, on data we already have:**
1. **Recovery speed vs ρ.** After the step-100 dip, v should relax at a rate that grows linearly in ρ. Validation is
   scored every 25 steps up to step 300, so the rate can be fitted per run.
2. **Gradient share over training, for every ρ** (from `train_log.jsonl`). The crossed share should peak while |v| is
   large and fall as v is corrected, and the peak should be relatively larger at smaller ρ.
3. **Seeds 1–2 at the low ρ values (running).** ρ½ should stay near 0.0007 on test and validation.
   `v_hyperbola_numbers.py` reports the all-seed and the seed-0 fits side by side.

**Costly, only if the paper needs it:**

4. **Remove the drift.** Train at ρ = 0 with a small penalty that holds the prefix log-probabilities at their
   untrained values (a KL or SFT anchor on the prefix tokens). If the drift is sharpening, v should stay near the
   floor without any crossed pairs.
5. **Even out predictability.** Rebuild a small set of quartets whose warm and neutral prefixes are equally
   predictable under the base model. The explanation predicts that v₀ shrinks roughly in proportion to the difference
   in uncertain-token counts.

**Other models.** The fitted law (not the force probe) is tested on Qwen3-1.7B and OLMo-2-7B with
ρ ∈ {0, 0.003, 0.01, 1}: P17 in `Docs/project_plan.md` §3.

**Open points:**
- **Plain gradient vs Adam.** The balance in §3.3 uses plain-gradient rates and is off by a factor of about 2–3; §6
  tests whether Adam accounts for that.
- **The causal claim in §3.1 is correlational.** That the drift comes from squeezing rests on the per-token pattern
  alone; test 4 would establish it.
- **The floor and the period token are separate effects** that this explanation does not cover.
