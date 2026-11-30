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
