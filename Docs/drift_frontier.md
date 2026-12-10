# The drift frontier: how much correctness DPO can learn within a limit on tone drift

*Exploratory (found by looking at the Qwen3-4B results, 2026-12-06). Built on Qwen3-4B only. The cross-model predictions in §6 were
written and committed before the Qwen3-1.7B and OLMo-2-7B data were read for this analysis. Script:
`src/analysis/drift_frontier.py`; preview scripts for the earlier steps are not in the repository.*

---

## 1. Question and quantities

If we allow a trained model to drift from the untrained (reference) model by at most X nats in its tone preference and at most
Y nats in its tone × correctness interaction, how much correctness can it gain?

Per checkpoint, from the per-question scores (change from the untrained model, full response, HaluEval validation):

| symbol | definition |
|---|---|
| Δu | mean over questions of u − u_ref (correctness margin gained) |
| x (v drift) | root-mean-square over questions of Δv_i, the per-question change in v = warm − neutral |
| y (w drift) | root-mean-square over questions of Δw_i, the per-question change in w = ½[m(warm) − m(neutral)] |
| F(X, Y) | the frontier: the largest Δu of any checkpoint with x ≤ X and y ≤ Y |

Checkpoints: every validation step (31 per run) of the main ρ grid (11 ρ × 3 seeds), seeds averaged per (ρ, step): 341 points.
Drift is measured per question, so a model whose questions move in opposite directions has a large drift even when the mean v is
near 0 (at ρ = 1 the mean v changes by −2 nats, while the RMS per-question v drift is 17 nats).

## 2. The smooth form

```
F(X, Y) ≈ c · σ( a1 · (X − d1) ) · σ( a2 · (Y − d2) ),     σ(t) = 1 / (1 + e^(−t))
```

Qwen3-4B (RMS drift): c 113.1, d1 14.3, a1 0.63, d2 6.1, a2 2.8; R² 0.978. A single sigmoid of a weighted sum,
c σ(a1 (X − d1) + a2 (Y − d2)), fails (R² 0.60): the two limits act as an AND, not as a trade.

## 3. Tests of the smooth form (Qwen3-4B)

| test | result |
|---|---|
| Fit on one seed, predict the other two | held-out R² 0.972–0.978 (in-sample 0.980–0.982); another seed's raw frontier used as the prediction gives 0.973–0.991, so the form captures the reproducible structure. A floor term or one-sided leak terms add ≤ 0.002 |
| Box model (one level inside the corner, one outside) | held-out R² 0.91–0.96: the gradual switch-on reproduces across seeds |
| Per-seed thresholds | d1 11.2 ± 0.2, d2 4.31 ± 0.07 (mean \|Δ\| units; 14.3 and 6.1 in RMS units) |
| Is the drift real or seed noise? | 93–99 % of each question's drift is shared by all seeds; refitting with the seed-shared part only gives d1 13.9, d2 5.8 (total: 14.3, 6.1) |
| Other objectives | ties (3 seeds) reach Δu 55 at v drift 4.4, w drift 3.0, where DPO reaches 1; IPO Δu 49 at 6.8, 4.7. The corner is a property of DPO, not of learning correctness; ties and IPO stop at about half of DPO's Δu |
| Other DPO settings | 2 epochs: same corner (d1 13.9, d2 6.2), lower ceiling (c 90). Learning rate raises the ceiling (Δu 143–180) at about the same corner. β moves both: c 183 / 113 / 72 and d1 ~20 / 14.3 / 9.4 at β 0.05 / 0.1 / 0.2 (β 0.05 and the LR runs are 1–2 runs each) |

## 4. Where the form comes from: the derivation

**Time courses.** Correctness switches on at about the same step for every ρ (Δu reaches half its maximum at steps 140–180).
The v drift happens before that: the low-ρ runs have their full early tone shift (RMS v drift ≈ 72 at step 100); crossed pairs
pull it back at higher ρ. When correctness is learned, each run's v drift is nearly fixed. The w drift rises to ≈ 7 by step 100,
dips to ≈ 6 around step 300 (when Δu ≈ 73), and rises again to 7.5–8.5 while Δu keeps growing.

**The frontier is the smaller of two edges.** min(F(X, ∞), F(∞, Y)) reproduces F with R² 0.991 (90 % of cells exactly).

**Each edge from landmarks of the time courses** (no fit to F):

```
F(X, Y) = min( F_v(X), F_w(Y) )

F_v(X) = clip( s_v · (X − x_on), 0, U_1 )          if X < x_1      (the fully crossed run learning correctness)
       = max{ U_ρ : x_ρ ≤ X }                       if X ≥ x_1      (final points of the other ρ)

F_w(Y) = u_pre                                      if Y < y_dip    (only checkpoints from before correctness switches on)
       = min( U_dip + s_w · (Y − y_dip), U_max )    if Y ≥ y_dip    (late training: w drift and Δu grow together)
```

| landmark | meaning | Qwen3-4B |
|---|---|---|
| x_on | v drift of the largest-ρ run when correctness starts | 8.5 |
| x_1, U_1 | final v drift and Δu of the largest-ρ run | 17.0, 106 |
| s_v | Δu per nat of v drift along the largest-ρ run | 12.4 |
| x_ρ, U_ρ | final v drift and Δu at each ρ | per ρ |
| y_dip, U_dip | smallest w drift once Δu ≥ 50, and Δu there | 5.95, 73 |
| u_pre | largest Δu with w drift below y_dip (pre-onset) | 13 |
| s_w | late-training Δu per nat of w drift | 22 |
| U_max | largest Δu (ρ = 0, final) | 117 |

The landmark model gives R² 0.959 against F (smooth form fitted to F: 0.978); with landmarks from one seed, 0.94–0.97 on the
other seeds; with each setting's own landmarks, 0.96 (2 epochs), 0.96 (β 0.2), 0.93 (β 0.05).

**What it explains.** The AND: a checkpoint must satisfy both limits, so F is the lower edge; the product of sigmoids is a smooth
version of that minimum. d1 sits on the v ramp traced by the fully crossed run (x_on + U_max/(2 s_v) = 13.2 against d1 = 14.3);
d2 is the w dip (5.95 against 6.1). The steep w edge is the dip; the slowly rising top is the late growth of w drift with Δu.
β scales the landmarks (x_on 5.5 / 8.5 / 12.8, x_1 11.7 / 17.0 / 23.9 at β 0.2 / 0.1 / 0.05).

**Mechanism in words.** DPO shifts tone before it learns correctness; crossed pairs decide how much of that shift is undone by the
time correctness switches on. The corner is where the most crossed run stands at that moment. Objectives without the early
shift (ties, IPO) are not bound by it.

**Not derived.** The plateau term max{U_ρ : x_ρ ≤ X} uses the measured end points; writing x_ρ with the v(ρ) hyperbola would
make the form closed. The slopes a1, a2 of the smooth form are not derived from a single trajectory (the drifts are flat or
falling at the onset); they reflect the spacing of the ρ runs and the w dip.

## 5. Limitations

Validation set used both to build and to evaluate the frontier. RMS drift is one choice of drift measure (mean |Δ| gives the same
picture with thresholds ≈ 11 and 4.3). Seeds averaged per (ρ, step). β and LR effects rest on few runs. IPO is one seed
at ρ = 0 and 1; SimPO is two seeds at ρ = 0, 0.001, 0.003, 0.01 and 1 (section 9).

## 6. Predictions for Qwen3-1.7B and OLMo-2-7B (written before reading their data for this analysis)

Design there: ρ ∈ {0, 0.001, 0.003, 0.01, 0.5, 1}, 2 seeds, same LR, β and budget. Same script, unchanged
(`drift_frontier.py --model …`), validation set. Qwen3-4B reference on the same design (6 ρ, seeds 0–1 / all 3 seeds): structure
0.988 / 0.989, smooth 0.976 / 0.976, landmark 0.947 / 0.950, d1 vs x_on + U_max/(2 s_v) 14.26 vs 13.29 (7 %), d2 vs y_dip
6.11 vs 5.99 (2 %), binding share 0.89 / 0.80.

| # | prediction | Qwen3-1.7B | OLMo-2-7B |
|---|---|---|---|
| F1 | the frontier is the smaller of its two edges: structure R² ≥ 0.95 | ✓ expected | ✓ expected |
| F2 | the smooth form fits: R² ≥ 0.93 | ✓ | ✓ |
| F3 | the landmark model, from the model's own time courses, no fit to F: R² ≥ 0.90 | ✓ | ✓ |
| F4 | the thresholds are the landmarks: \|d1 − (x_on + U_max/(2 s_v))\| ≤ 20 % of d1 and \|d2 − y_dip\| ≤ 10 % of d2 | ✓ | ✓ |
| F5 | the v ramp is traced by the fully crossed run: binding share ≥ 0.6 | ✓ (≥ 0.6) | **< 0.6** |

F5 for OLMo is the risky one. OLMo has no shared early tone shift (its v keeps decreasing through training; `v_hyperbola.md` §3.7),
so under the mechanism of §4 its low-ρ runs can learn correctness before much v drift has built up, and their early checkpoints,
not the ρ = 1 run, should set the v ramp. If OLMo's binding share is ≥ 0.6, the mechanism (tone first, then correctness, as the
reason the ρ = 1 run sets the corner) is wrong for OLMo even if F1–F4 hold. Scores are reported as they come out; no threshold or
landmark definition is changed after reading the data.

## 7. Outcome on Qwen3-1.7B and OLMo-2-7B (2026-12-06; script unchanged, results/<model>/figures/drift_frontier.json)

| # | Qwen3-1.7B | OLMo-2-7B |
|---|---|---|
| F1 structure R² ≥ 0.95 | 0.963 ✓ | 1.000 ✓ |
| F2 smooth form R² ≥ 0.93 | 0.955 ✓ (c 105.4, d1 14.1, d2 7.5) | 0.980 ✓ (c 117.6, d1 9.6, d2 4.4) |
| F3 landmark model R² ≥ 0.90 | **0.863 ✗** | **0.701 ✗** |
| F4 d1 ≈ x_on + U_max/(2 s_v) (≤ 20 %), d2 ≈ y_dip (≤ 10 %) | 14.14 vs 12.93 (9 %), 7.51 vs 7.39 (2 %) ✓ | 9.58 vs 9.49 (1 %), 4.43 vs 4.36 (2 %) ✓ |
| F5 binding share (1.7B ≥ 0.6; OLMo < 0.6) | 0.90 ✓ | **0.64 ✗** |

**Diagnosis [post hoc].** The v edge of the landmark model transfers (R² of the v edge alone 0.994 / 0.991 / 0.990 for 4B / 1.7B /
OLMo); the w edge does not (0.979 / 0.922 / 0.609). The w edge was built on the Qwen3-4B pattern, in which w drift overshoots to
≈ 7 by step 100, before correctness is learned, and then dips. Qwen3-1.7B overshoots too (to ≈ 8.8) but its pre-dip level u_pre
is over-estimated (19 against 3–12 observed). OLMo has no overshoot: its w drift rises together with Δu throughout training
(ρ = 0: 0.4, 2.0, 4.2, 4.9, 5.3, 6.7 at steps 75–2025, while Δu goes 1 → 115), so its w edge is a smooth rise, not a jump, and the
"dip" landmark falls in the middle of that rise. This matches OLMo's v, which also lacks the early shift: on OLMo, tone and
interaction drift accumulate with correctness rather than before it.

**What holds.** The smooth form and the min-of-two-edges structure hold on both models, and its thresholds are the landmarks
(d1 on the v ramp of the most crossed run, d2 at the w landmark) to within 1–9 %. **What fails.** The specific w-edge
construction (flat below a dip, then a ramp) is Qwen3-4B-specific; and on OLMo the v ramp is still mostly (64 %) traced by the
ρ = 1 run, so the mechanism's prediction that OLMo's low-ρ runs would set it did not hold.

**Smooth form across seeds, all three models [post hoc check, 2026-12-06].** Fitted on one seed's frontier, scored on another's
(RMS drift, same grid per model): Qwen3-4B 0.956–0.975, Qwen3-1.7B 0.950–0.960, OLMo 0.976–0.983. For comparison, the other
seed's raw frontier used as the prediction gives 0.952–0.981 / 0.960–0.962 / 0.992, and a box model (one level inside the corner,
one outside) 0.866–0.917 / 0.876–0.901 / 0.881–0.902. Per-seed thresholds: d1 13.8–14.3 / 13.9–14.1 / 9.5–9.7, d2 5.9–6.2 /
7.4–7.6 / 4.4–4.4.

## 8. Further checks [post hoc, 2026-12-06]

Scripts: `drift_frontier_checks.py` (results/<model>/figures/drift_frontier_checks[_test].json), `drift_frontier.py --split test`
(drift_frontier_test.json). Figures: `results/qwen3-4b/figures/drift_frontier/` (fig1 frontier and fit for the three models; fig2
other objectives on the drift plane; fig3 cross-seed R²; captions in CAPTIONS.md).

**Leave one ρ out (seed means).** Leaving out any ρ below 1 leaves d1, d2 and c unchanged on all three models (Qwen3-1.7B ρ = 0.01
is the exception for the plateau: with 6 ρ it fills a gap). Leaving out ρ = 1 moves d1 (4B 14.3 → 16.3, 1.7B → 16.4, OLMo
9.6 → 11.3) and 87 % of the held-out ρ = 1 checkpoints lie above the fit; leaving out ρ = 0.5 and 1 together fails (R² against the
all-ρ frontier 0.87 / 0.55 / 0.68). The form interpolates within the explored ρ range; it does not extrapolate to more crossing
than the most crossed run fitted.

**How many ρ are needed (Qwen3-4B; fit on one seed's frontier from a ρ subset, R² on the other seeds' full frontiers).** All 11 ρ:
0.967. One ρ: the more crossed the better (ρ = 1: 0.947, d1 13.7, d2 6.3, c 105; ρ = 0.5: 0.928; ρ = 0: 0.06). Two ρ: ρ = 1 plus one
moderate ρ matches all 11 (0.02 + 1: 0.967; 0.05 + 1 and 0.125 + 1: 0.965; 0 + 1: 0.949). Three ρ: 0.969 at best.

**ρ = 1 only, cross-seed, all three models.** 4B 0.947 (all ρ 0.967), 1.7B 0.902 (0.955), OLMo 0.978 (0.980). One fully crossed
run gives d1 on every model and the whole frontier on 4B and OLMo; it underestimates the ceiling c by 3–9 nats. On 1.7B the two
seeds' ρ = 1 runs differ (a2 3.9 vs 1.3), so one run's w edge does not transfer (0.878 in one direction).

**Sharpness.** a1 and a2 vary 10–20 % across seeds on the Qwens (about 5 % on OLMo; thresholds 1–3 %) and are insensitive to
leaving out any ρ but 1. As 10–90 % widths: v edge 7.0 / 11.0 / 5.0 nats (≈ 0.5 of d1 on 4B and OLMo, 0.78 on 1.7B); w edge
1.6 / 1.3 / 2.8 nats (0.26 / 0.17 / 0.62 of d2): a near-step on the Qwens, a ramp on OLMo. 4 s_v / U_max approximates a1 only on
1.7B; a2 is set by the jump at the w dip, not by the late slope.

**Test split** (evaluated every 200 steps, about 12 steps per run, so the corner is coarsely sampled). Smooth form in sample
0.977 / 0.989 / 0.978; cross-seed 0.965 / 0.915 / 0.977 (ρ = 1 only 0.876 / 0.864 / 0.974). Thresholds close to validation:
d1 15.0 / 14.7 / 10.7 (val 14.3 / 14.1 / 9.6), d2 6.25 / 7.70 / 4.91 (val 6.1 / 7.5 / 4.4). The slopes are steeper (a2 38.8 on
1.7B: with no evaluation between steps 0 and 200, the corner is a single step), and the landmark surface fails on 1.7B test (R² −0.11).

## 9. SimPO on the drift plane [post hoc, exploratory, 2026-12-10]

Script `src/analysis/drift_frontier_simpo.py`. Qwen3-4B, val, seed means over seeds 0 and 1 at ρ = 0, 0.001, 0.003, 0.01, 1 (155
checkpoints), SimPO (β 2.5, γ 1.25) against DPO on the same five ρ and seeds (155 checkpoints). Drifts and Δu are measured as for
DPO (full-response log-probability change from the untrained model), so they are on the same scale.

**The form holds; the DPO parameters do not transfer.** The frozen DPO smooth form scores R² 0.55 on the SimPO frontier (DPO's
observed frontier used directly as the prediction: 0.54). Refitted, the smooth form describes SimPO as well as DPO:

| | c | d1 | d2 | a1 | a2 | R² |
|---|---|---|---|---|---|---|
| DPO, same 5 ρ | 112 | 14.2 | 6.3 | 0.71 | 3.28 | 0.984 |
| SimPO | 139 | 30.5 | 6.7 | 0.33 | 1.52 | 0.982 |

The 5-ρ DPO subset reproduces the all-ρ fit (c 113, d1 14.3, d2 6.1), so the difference is the objective, not the ρ set.
SimPO's v threshold is about twice DPO's, its w threshold about the same, both edges about half as sharp, and its ceiling 25 %
higher. Largest Δu reachable within (X, Y): (15, 7) SimPO 1, DPO 65; (20, 8) 5 vs 106; (30, 9) 75 vs 114; (50, 11) 138 vs 115.
DPO is far ahead at tight limits; SimPO overtakes only past about 50 nats of v drift.

**Reading.** The two-threshold form is not specific to DPO, but its thresholds depend on the objective, so they are not a fixed
drift cost of learning correctness. This matches P27 (SimPO's v(ρ) curve is broader than DPO's). These runs do not separate
SimPO's length normalisation, target margin γ and missing reference model as the cause.
