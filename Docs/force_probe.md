# Force probe: measuring the drift and the restoring force on v directly

*Design and predictions recorded 2026-11-30, before any result. Script: `src/eval/force_probe.py`. Background and
the explanation being tested: `Docs/v_hyperbola_mechanism.md`.*

## Why

The hyperbola v(ρ) = floor + (v₀ − floor)/(1 + ρ/ρ½) fits the final results. The proposed cause is two forces:
- **a drift:** matched training lowers v indirectly, because prefix tokens lose probability as a side effect;
- **a restoring force:** crossed training pushes a negative v back toward 0.

So far both forces are inferred from where runs end up, and a good fit does not prove that these forces caused it.
This probe measures them, at the same checkpoints along training, by taking a tiny update and seeing how v changes.

## What is measured

At a saved checkpoint θ (a LoRA adapter from `runs/<model>/<run>/adapters/step_XXXXX/`):

1. **Training gradients on a fixed set of quartets.** One fixed subset of training quartets (256, the same for every
   checkpoint and run). From one forward pass we take two gradients of the same quartets:
   - g_m: the **matched-only** loss, i.e. the training loss with ρ = 0 (pairs CW≻IW and CN≻IN, weight ½ each);
   - g_c: the **crossed-only** loss, i.e. ρ = 1 (pairs CW≻IN and CN≻IW, weight ½ each).

   Same quartets, same β, same reference; only the pairing differs. r = log π − log π_ref, where π_ref is the model with
   the adapter switched off, exactly as in training.
2. **A tiny update along each direction, then discarded.** θ' = θ + ε·d, where the direction d is one of:
   - **matched-grad:** −g_m / ‖g_m‖
   - **crossed-grad:** −g_c / ‖g_c‖
   - **matched-sign, crossed-sign, mixed-sign:** −sign(g) / √N, a rough stand-in for Adam's per-parameter scaling.
     "Mixed" is g = (1−ρ)·g_m + ρ·g_c at the run's own ρ, and is only used when 0 < ρ < 1.

   Every direction has the same length ε (default 0.03, about the size of one real training step: LR 5e-6 × √N with
   N ≈ 33 M LoRA parameters). After each update the parameters are restored exactly.
3. **The signed change on a fixed held-out set.** Δv = v(θ') − v(θ) on a fixed subset of 256 validation quartets.
   - Also reported: Δu and Δw.
   - Δv is split by position, as in the position plot: prefix / answer / text after the answer / end-of-turn token.
4. **A first-order cross-check with error bars.** The gradient of v on the held-out subset, g_v, gives the exact rate
   of change:
   - matched: R_m = −g_v·g_m (per unit learning rate, plain gradient);
   - crossed: R_c = −g_v·g_c.

   The training subset is split into 4 chunks of 64 quartets, so R_m and R_c come with a standard error over chunks. For
   the grad directions, the finite-difference Δv should match ε·R/‖g‖. At the first checkpoint of each job, the
   matched-grad update is also taken at 3ε to check that Δv grows linearly with the step size.

**Which checkpoints:** seed 0 at ρ ∈ {0, 0.001, 0.003, 0.02, 0.25, 1}, at the **same steps for every run**: 0, 50, 100,
150, 200, 300, 500, 1000, 2025. That's 54 checkpoints in total. All runs share the seed-0 LoRA initialisation, so step 0
is the same model for every run, which serves as a repeat check.

**Output:** `runs/<model>/force_probe/<run>/step_XXXXX.json`, one file per checkpoint, written last. A re-submitted
job skips the files that exist. `collect.py` copies them to `results/<model>/force_probe/`.

## Why this design

- **Linear decomposition.** For small steps the change in v is linear in the update. A run at ratio ρ follows the
  gradient (1−ρ)·g_m + ρ·g_c, so its rate of change is (1−ρ)·R_m + ρ·R_c. The two measured rates therefore predict
  each run's own drift, and that turns the sign test into a quantitative one (P16).
- **Step 0 is a built-in check.** At initialisation r = 0, so g_m = g_c exactly: both equal ½∇(CW + CN − IW − IN).
  The two updates must give the same Δv there, so the probe should not show opposite effects from the first step.
- **Optimizer.** Training uses AdamW, and its moment estimates are saved only for the latest step, so the exact Adam
  update cannot be rebuilt at past checkpoints. The plain-gradient direction is the clean diagnostic. The sign
  directions approximate Adam early in training, when its update is close to sign(g). If both agree on the signs, the
  conclusion does not depend on the optimizer. Gradient clipping is ignored, because directions are normalised.

## Predictions (recorded before running)

Evaluation steps refer to the probed checkpoints. "v is strongly negative" means v ≤ −10 on the held-out subset.

- **P14 (the drift exists and comes from matched updates).**
  - At step 0, Δv_matched = Δv_crossed (identical gradients), and both are < 0. The early dip at every ρ comes from
    this shared first update.
  - In the ρ = 0 run, Δv_matched < 0 at every checkpoint from 50 to 1000, and mostly on prefix tokens.
  - At 2025, Δv_matched ≤ 0; the drift is slower once the loss is saturated.
- **P15 (the restoring force exists and comes from crossed updates).**
  - Whenever v is strongly negative (ρ = 0 and ρ = 0.001 from step 100; ρ = 0.02 at its dip around step 100),
    Δv_crossed > 0, mostly on prefix tokens.
  - The crossed-minus-matched difference, Δv_crossed − Δv_matched, is > 0 at every checkpoint after step 0.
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

## Cost

Per checkpoint:
- training-subset gradients (256 quartets, two backward passes from one forward): ≈ 2 min;
- held-out gradient (256 quartets): ≈ 1.5 min;
- 5–6 held-out forward passes: ≈ 2.5 min.

That's ≈ 6 min per checkpoint, so 27 checkpoints per GPU ≈ 2.7 h. One 2×A100 pair job, with three runs on each GPU.

## Outcome (2026-11-30, after the run)

Job 47933, all 54 checkpoints. Numbers: `results/qwen3-4b/force_probe/summary.json`; figure
`results/qwen3-4b/figures/force_probe.png`; script `src/analysis/force_probe_report.py`. The predictions above are
unchanged; this section scores them.

**The measurement is sound.**
- Step 0: cos(g_m, g_c) = 0.9995; R_m = −597 ± 31, R_c = −605 ± 28 (same within SE).
- First-order rates vs finite differences: r = 0.98, same sign at 99 % of (checkpoint, direction) pairs.
- Plain-gradient vs sign directions have the same sign at 97 % of 144 comparisons, so the signs do not depend on
  the optimizer proxy.
- Linearity at step 0: 3ε gives 4.4× the ε change, not 3×, so finite-difference Δv at ε is approximate.
  The first-order rates R are the primary numbers.

**P14 (drift from matched updates): partly supported.**
- The drift is large only at the start: R_m ≈ −600 to −665 at steps 0 and 50 (20+ SE from 0), 97 % on prefix tokens.
  Every run with ρ ≤ 0.02 then falls from v ≈ −5 to −55 … −64 by step 100.
- After step 100, R_m is small and noisy. At ρ = 0, steps 150 and 200 are positive (+19 ± 32, +64 ± 59), so
  "Δv_matched < 0 at every checkpoint 50–1000" fails, though not significantly.
- At steps 1000 and 2025 it is negative in all 6 runs: pooled late drift −13.7 ± 2.9.

**P15 (restoring force from crossed updates): supported.**
- R_c > 0 at all 24 checkpoints with v ≤ −10, each at ≥ 2.7 SE, 76–93 % on prefix tokens.
- R_c grows in proportion to the distance from the floor: R_c ≈ k · (floor − v), with median k = 153 per nat
  (range ≈ 120–240) while v is far from the floor. It falls as v recovers (ρ = 0.02: 8,730 at step 100 → 67 at 2025).
- Δv_crossed − Δv_matched > 0 at 47 of 48 checkpoints after step 0. The exception is ρ = 0.25 at step 150, where
  v = +1.1.
- Near v ≈ 0 the crossed update itself lowers v (ρ = 1 at steps 100, 200, 2025; ρ = 0.25 at step 150). Its zero lies
  below 0, toward the floor; it does not restore v to 0.
- "|Δv_crossed| late ≤ ⅓ of its value at the ρ = 0.02 dip" fails in the normalised Δv at ρ = 0.25 (9.3, 10.3 vs
  13.1). It holds in rates (R_c 15–24 vs 8,730). The normalised Δv measures direction only and misses that the
  gradient itself has shrunk.

**P16 (balance): fails as worded, but the net rate is near zero.**
- The ratio |net| / max term is ≤ 0.3 at only 1 of 8 checkpoints (ρ = 0.25, step 2025); elsewhere 0.36–0.89.
- The net rate (1−ρ)R_m + ρR_c is within 1.5 SE of 0 at all 8 (z from −0.25 to −1.41). All 8 point estimates are
  negative, though, and the mixed-sign direction is negative too.
- The plain gradient would need 1.1–8× (median 2.4×) the run's own ρ to hold v still (panel d; balancing ρ =
  |R_m| / (|R_m| + R_c)). Meanwhile v is still
  rising at ρ ≤ 0.02 at step 2025. So the plain-gradient balance is right within a factor of about 2–3, and leans
  toward the drift.
- At ρ = 0, R_m = −4.4 ± 3.6 and −15.3 ± 8.8 at steps 1000 and 2025: negative, as predicted.

**Post hoc (not a recorded prediction): the probe gives ρ½ without fitting it.**
- With a constant late drift D and a restoring rate ρ·k·(floor − v), the balance is v − floor = −D/(ρk). That is the
  1/ρ tail of the hyperbola, so ρ½ = D / (k · |v₀ − floor|).
- With D = 13.7, k = 153 and v₀ − floor = −89.1 on the probe subset: ρ½ ≈ 0.0010 (0.0009–0.0012 over the k
  interquartile range). The fit on val gives 0.0007.

**What changes in the explanation** (`Docs/v_hyperbola_mechanism.md` §2–3):
1. The drift is mostly an early event shared by every run, because at the start g_m ≈ g_c and the first ~100 steps
   lower v everywhere. Later it is a weak, roughly constant drift. It does not stop at v₀, since R_m < 0 at ρ = 0
   even at v ≈ −90. So v₀ is where the ρ = 0 run ends after 2,025 steps, not an attractor, and the "−a(v − v₀)" form
   in §3.1 is wrong.
2. The restoring force is direct, on prefix tokens, and proportional to the distance from the floor. That supports
   §3.2 with the zero at the floor instead of at 0.
3. Early dips fit the same balance: depth ≈ early drift / (ρk) ≈ 650 / (ρ · 150). That gives ≈ 17 at ρ = 0.25
   (observed prefix v −12 at step 100) and ≈ 4 at ρ = 1 (observed −3 to −5). At ρ ≤ 0.02 the predicted depth exceeds
   what 100 steps can reach, so time limits the dip.
4. Not explained: why v keeps rising at ρ ≤ 0.02 late, when the plain-gradient net leans slightly negative. Candidates
   are Adam's per-parameter scaling (not reconstructable: optimizer state is kept only for the last step), minibatch
   noise, and second-order effects. Near the floor (ρ ≥ 0.02 late) the measured R_c is weaker than k · distance, and
   the floor itself is outside this mechanism.

## Follow-up: is the late gap real, and is it Adam? (design and predictions recorded 2026-11-30, before running)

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
preceded step 500, at the step-500 weights, with learning rate 0: the moments fill and the weights do not move.
Both arms start from this same warmed state.

Two arms, differing only in the direction of each update:
- **(a) Adam:** the AdamW update, as in training.
- **(b) Plain-gradient projection:** the component of that same Adam update along −g, the minibatch's plain gradient.
  Step = −(g·Δ_Adam / ‖g‖²)·g. Both arms make the same first-order progress on the batch loss. Arm (b) drops only the
  part of Adam's step that its per-parameter scaling adds.

Adam's moments keep updating in both arms. Val (all 807 quartets) is scored every 50 steps. Every step logs the cosine
between the Adam update and −g.

- **Check:** arm (a) reproduces the original rise. Δv(500 → 800) > 0 and at least half of the original run's
  (+16.2 at ρ = 0.001, +15.5 at ρ = 0.003). If this fails, the warm-up does not stand in for the real optimizer
  state and the test is inconclusive.
- **P19 (Adam causes the rise):** in both runs, Δv in arm (b) is at most ⅓ of arm (a), including ≤ 0.
- **P19-alt (not Adam):** Δv in arm (b) is at least ⅔ of arm (a) in both runs. The rise comes from something the
  averaged-gradient probe misses, such as minibatch noise or curvature.
- Between ⅓ and ⅔, or the two runs disagreeing: partial. Report as is.
- **Confound to watch:** if u in arm (b) falls more than 10 nats below arm (a), the arms differ in fit as well as in
  direction. Then compare v at equal u, not at equal steps.

### Test 3: Adam-scaled rates (P20)

This runs in the same job, from the warmed state at step 500. Adam scales each parameter by P = 1/(√v̂ + ε), where v̂
is the warmed, bias-corrected second moment. The scaled rates are R^P = −∇v · (P ⊙ g), for the matched and the crossed
gradient of the probe subset (256 training quartets, 4 chunks, the same held-out set). Their units differ from the
plain rates, so only the signs and ratios are compared.
- **P20 (Adam amplifies the crossed signal):** at both runs, the scaled net (1−ρ)R^P_m + ρR^P_c is > 0, and the crossed
  share ρR^P_c / |(1−ρ)R^P_m| is larger than the plain ρR_c / |(1−ρ)R_m|.
- **Against it:** a scaled net ≤ 0. Adam's scaling does not reverse the balance at this point.

**Cost.** One pair job (`4b-gap`).
- Each GPU: one run's continuation (warm-up ≈ 17 min, two arms ≈ 2 × 32 min, scaled rates ≈ 5 min), plus 6 of the
  12 probe checkpoints (≈ 12 min each).
- ≈ 2.5 h per GPU.
