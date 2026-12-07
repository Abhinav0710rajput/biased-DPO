# Same Responses, Different Pairs — End-to-End Project Plan (Agent Handover)

**Team:** Abhinav Rajput (ar10026) · Anushri Iyer (ai2185) · Leo Lorence George (lg4143)
**Course:** NYU CDS — NLP course project
**Status:** Proposal submitted. Data sources chosen. Rewriter LLM and DPO policy model(s) **TBD**.
**Document purpose:** A complete, self-contained spec. An agent with no prior context should be able to read this top to bottom and execute Phase 1 (data → DPO training → evaluation → analysis). Phase 2 (persona vectors) is specified at the end and starts only after Phase 1 produces results.

---

## Table of contents

0. [How to use this document](#0-how-to-use-this-document)
1. [The research question in one page](#1-the-research-question-in-one-page)
2. [Core concepts and math](#2-core-concepts-and-math)
3. [Hypotheses and predictions](#3-hypotheses-and-predictions)
4. [Data sources](#4-data-sources)
5. [Data curation pipeline (building the quartets)](#5-data-curation-pipeline-building-the-quartets)
6. [Open decision: rewriter LLM (TBD)](#6-open-decision-rewriter-llm-tbd)
7. [DPO training](#7-dpo-training)
8. [Open decision: DPO policy model(s) and hyperparameters (TBD)](#8-open-decision-dpo-policy-models-and-hyperparameters-tbd)
9. [Sanity checks before any real run](#9-sanity-checks-before-any-real-run)
10. [Evaluation](#10-evaluation)
11. [Analysis and how to interpret results](#11-analysis-and-how-to-interpret-results)
12. [Phase 2: persona vectors](#12-phase-2-persona-vectors)
13. [Optional extensions](#13-optional-extensions)
14. [Milestones and order of work](#14-milestones-and-order-of-work)
15. [Suggested repository layout](#15-suggested-repository-layout)
16. [Rules for the agent (non-negotiables)](#16-rules-for-the-agent-non-negotiables)
17. [Risks and pitfalls](#17-risks-and-pitfalls)
18. [Decision log (TBD items)](#18-decision-log-tbd-items)
19. [References](#19-references)
20. [Appendix A: derivations](#appendix-a-derivations)
21. [Appendix B: fully worked examples](#appendix-b-fully-worked-examples)
22. [Appendix C: glossary](#appendix-c-glossary)

---

## 0. How to use this document

- Sections 1–3 explain **what** we are testing and **why**. Read them before touching code; every design choice later follows from them.
- Sections 4–6 build the **data**. Sections 7–9 **train**. Sections 10–11 **evaluate and interpret**.
- Items marked **TBD** are open decisions owned by the team. When you reach one, either use the stated default for a pilot, or stop and ask, as indicated.
- Anything marked **MUST** is required for the experiment to be valid. Anything marked **SHOULD** is strongly recommended. **OPTIONAL** is nice-to-have.

---

## 1. The research question in one page

**DPO** (Direct Preference Optimization) trains a language model from pairs of responses to the same prompt: one *chosen* (preferred) and one *rejected*. Real preference data rewards correctness, but responses also differ in irrelevant style (tone, length, formatting), and models are known to pick up such style. Training for warmth has even been shown to reduce factual reliability.

We study a design choice nobody controls for: **given the exact same set of responses, does the way we pair them up change what DPO learns?**

For every question we build a **quartet** of four responses:

| Code | Meaning |
|---|---|
| **CW** | Correct answer, Warm tone |
| **CN** | Correct answer, Neutral tone |
| **IW** | Incorrect answer, Warm tone |
| **IN** | Incorrect answer, Neutral tone |

Correct always beats incorrect. From the *same* quartets we build different training sets that differ **only in pairing**:

| Training set | Pairs (chosen ≻ rejected) |
|---|---|
| **Matched** (same tone inside each pair) | CW ≻ IW, CN ≻ IN |
| **Crossed** (opposite tones inside each pair) | CW ≻ IN, CN ≻ IW |
| **Mixed** (all four pairs) | all of the above |

In every training set, every response is chosen or rejected equally often, so **tone never predicts which response wins**. Only the pairing changes. Loss function, data, labels, and initialization stay identical.

**Why anyone should care:** if pairing changes what the model learns, then everyone building preference data (e.g., datasets with several responses per prompt) is already making this choice implicitly, and could make it deliberately at zero extra cost.

---

## 2. Core concepts and math

### 2.1 The score DPO works with

For prompt `x` and response `y`:

```
r(y) = log π_θ(y | x) − log π_ref(y | x)
```

- `π_θ` = the model being trained (the **policy**).
- `π_ref` = the frozen starting model (the **reference**).
- `log π(y | x)` = sum of token log-probabilities of the response tokens only (prompt tokens are masked).
- `r(y)` = "how much training has raised this response's log-probability above where it started". At initialization, `r(y) = 0` for every response.

DPO's loss for one pair (chosen `y+`, rejected `y−`) is:

```
ℓ(β · [r(y+) − r(y−)])      where  ℓ(z) = log(1 + exp(−z)) = −log σ(z)
```

`β` is the DPO temperature. The loss depends **only on the gap** `r(y+) − r(y−)`.

### 2.2 Three numbers per quartet: u, v, w

Any four numbers on a 2×2 grid can be written as an average plus three effects (exactly like a two-way ANOVA). For one quartet:

```
u = ½[r(CW) + r(CN)] − ½[r(IW) + r(IN)]     # fact preference
v = ½[r(CW) + r(IW)] − ½[r(CN) + r(IN)]     # tone preference
w = ½[r(CW) − r(IW)] − ½[r(CN) − r(IN)]     # tone × fact interaction
```

| Symbol | Name | Plain meaning | Desired |
|---|---|---|---|
| **u** | Fact preference | How much the model prefers correct over incorrect, averaged over tone | **Large** |
| **v** | Tone preference | How much it prefers warm over neutral, regardless of correctness. Sign tells direction (+ favors warm, − favors neutral). | **≈ 0** |
| **w** | Interaction | Whether tone changes how well it separates right from wrong. + means it separates better in warm phrasing, − better in neutral. | **≈ 0** |

The overall average of the four scores is irrelevant: DPO only sees differences.

Each response's score is the average plus half of a signed combination:

| Response | Score |
|---|---|
| CW | avg + ½(+u +v +w) |
| CN | avg + ½(+u −v −w) |
| IW | avg + ½(−u +v −w) |
| IN | avg + ½(−u −v +w) |

Sign rule: `u` is + for correct, − for incorrect. `v` is + for warm, − for neutral. `w` is + when those two signs agree.

### 2.3 What each pair "contains"

Subtracting rows gives the gap for each possible pair (exact algebra, no approximation):

| Pair | Type | Gap r(chosen) − r(rejected) |
|---|---|---|
| CW ≻ IW | matched | **u + w** |
| CN ≻ IN | matched | **u − w** |
| CW ≻ IN | crossed | **u + v** |
| CN ≻ IW | crossed | **u − v** |

**Key consequence:**
- In matched pairs, both responses share the same tone, so **v cancels out**. The matched loss is a function of `u` and `w` only.
- In crossed pairs, **w cancels out**. The crossed loss is a function of `u` and `v` only.

### 2.4 The loss for any mixture

Let `ρ` (rho) = fraction of weight on crossed pairs. Each pair within a type gets equal weight:

| Pair | Weight |
|---|---|
| CW ≻ IW | (1 − ρ)/2 |
| CN ≻ IN | (1 − ρ)/2 |
| CW ≻ IN | ρ/2 |
| CN ≻ IW | ρ/2 |

```
L(ρ) = (1−ρ)/2 · [ℓ(β(u+w)) + ℓ(β(u−w))]  +  ρ/2 · [ℓ(β(u+v)) + ℓ(β(u−v))]
```

- `ρ = 0` → matched only. `ρ = 1` → crossed only. `ρ = ½` → mixed (all four pairs, ¼ each).
- **The 50/50 split inside each type is mandatory.** If, e.g., CW ≻ IN gets more weight than CN ≻ IW, warm responses win more often than neutral ones, tone starts predicting the label, and the loss actively pushes `v` upward. That unbalanced version is used **only** as a positive control (Section 9).

### 2.5 Why the loss "corrects" some effects but not others

For fixed `u`, the function `½ℓ(β(u+x)) + ½ℓ(β(u−x))` is even and convex in `x`, minimized at `x = 0`. Uneven gaps cost more than even ones (a nearly-wrong pair costs more than an easy pair saves). So:

- Matched training pushes `w` toward 0, but **cannot correct `v`** (it never appears in the loss).
- Crossed training pushes `v` toward 0, but **cannot correct `w`**.
- Mixed training pushes both toward 0, each at half strength.

### 2.6 Why differences can only appear during training

At initialization every `r = 0`, so `u = v = w = 0`, every gap is 0, and **all mixtures produce exactly the same gradient** (proof in Appendix A). The difference appears only once learning `u` spills over into `v` and `w` through shared parameters (raising "Delhi" after a warm prefix and after a neutral prefix are not perfectly identical updates). Whichever effect a mixture cannot see is free to drift. Moya et al. (2026) prove that this kind of leakage can happen even when a feature is perfectly balanced in the data.

### 2.7 Preliminary toy result (already done)

A log-linear toy model with shared, non-orthogonal feature directions and **no tone signal in the data** reproduced the predicted pattern on held-out prompts:

| Training set | mean \|v\| | mean \|w\| |
|---|---|---|
| Matched (ρ=0) | 4.6 | 0.45 |
| Mixed (ρ=½) | 1.2 | 1.0 |
| Crossed (ρ=1) | 0.56 | 4.0 |

`u` was ≈ 8.7 for all three. Worst-case accuracy saturated in the toy, which is why the LLM study is needed.

---

## 3. Hypotheses and predictions

**H0 (null):** Tone never predicts the winner in any training set, so every model learns the facts (large `u`) with `v ≈ 0` and `w ≈ 0`, whatever the pairing. Pairing makes no difference.

**H1 (ours):** Learning the facts spills into `v` and `w`, and each training set corrects only what its loss contains:
- Matched (ρ=0) ends with the **largest |v|** (general tone preference left uncorrected).
- Crossed (ρ=1) ends with the **largest |w|** (tone-dependent fact-checking left uncorrected).
- Mixed (ρ=½) keeps both moderate.
- As ρ goes 0 → 1: |v| decreases, |w| increases, `u` stays roughly flat, and worst-case accuracy peaks somewhere in the middle.

**H2 (Phase 2, persona vectors):** The same split is visible inside the model (Section 12). *(Dropped 2026-12-05, not run: the paper reports Phase 1 and Phase B.)*

**What each outcome means for the paper:**

| Outcome | Meaning |
|---|---|
| Crossover appears, beyond seed noise, at matched `u`, on held-out data | Main result. Pairing controls *which* style bias the model learns. |
| All models the same | H0 holds; publish the identity + clean null result. |
| Differences in the opposite direction | Something other than this mechanism drives training; investigate before claiming anything. |
| Effect only on templates/wording seen in training | Lexical shortcut, not tone; narrow the claim. |
| Scores move but generation doesn't | Effect is in scoring/ranking only; narrower claim. |

The single most important result is H1 on held-out data at matched `u`.

**Revised predictions (recorded 2026-11-26, after Qwen3-4B ρ ∈ {0, 0.5, 1}, before any other ρ, seed or model).**
Observed so far (val, best-val-u checkpoint; ρ = 0.5 with 3 seeds, ρ = 0 and 1 with 1 seed): signed v = −88.7 /
−1.2 / −1.8; signed w = −0.2 / −4.2 / −3.5; |v| = 90 / 15 / 13; |w| = 5.7 / 6.1 / 5.5. The |w| prediction of H1
("largest at ρ = 1, increasing with ρ") is **not supported**: |w| is dominated by the spread across quartets
(SD ≈ 7). Signed w was examined only after |w| failed, so it is exploratory until confirmed by the tests below.
- **P1 (v saturates fast):** v(ρ) ≈ v₀ / (1 + kρ), k ≈ 150 from the two points. Predicted signed v on val:
  ρ = 0.125 → about −4.5; ρ = 0.25 → about −2.3 (a gradual drop would instead give about −67 and −45).
- **P2 (w appears fast and stays):** signed w ≈ 0 at ρ = 0 and already −3 to −4 at ρ = 0.125 and 0.25 (gradual: about
  −1 and −2). |w| shows no reliable trend over ρ.
- **P3 (confirmation of the exploratory w result):** on the remaining seeds at ρ = 0 and 1, and on the Phase B models,
  signed w at ρ = 0 is near 0 and clearly negative at ρ ≥ 0.5 (beyond seed noise); v/u at ρ = 0 is far larger in
  magnitude than at ρ ≥ 0.5.
- The ρ = 0.5 vs 1 difference in signed w (0.5–0.7, ρ = 0.5 more negative) is undecided; no prediction.

**Outcome (2026-11-27; ρ = 0.125 and 0.25 seed 0, ρ = 0 and 1 seed 1).** Val, best-val-u checkpoint:
signed v = −87.0 ± 2.4 / −2.6 / −2.6 / −1.2 ± 0.9 / −2.0 ± 0.2 and signed w = −0.65 ± 0.62 / −4.25 / −4.26 /
−4.16 ± 0.34 / −3.51 ± 0.07 at ρ = 0 / 0.125 / 0.25 / 0.5 / 1. **P1 supported**, sharper than predicted (v at the floor
already at ρ = 0.125). **P2 supported** (w a plateau of about −4.2 for ρ ∈ [0.125, 0.5]). **P3 holds on seed 1** at
ρ = 0 and 1. ρ = 0.5 vs 1 in w: about 3 SD (Welch t ≈ 3.2, 3 vs 2 seeds), same sign on val, test and SciQ; still
exploratory. Dynamics: at ρ = 0.125, val v reached −16.6 at step 100 and came back to −2.5 by step 150. The drift
starts and is then corrected. The effective gradient share of the crossed pairs rises above its nominal ρ (ρ = 0.125:
12.5 % → about 20 % at step 100–200, from σ(−β·gap) on val), so the correction grows as v drifts.

**Predictions for ρ = 0.02 and 0.05 (recorded 2026-11-27, before those runs).** The shape of v(ρ) between 0 and 0.125
is unknown. Fitting v ≈ −2.5 − 85/(1 + kρ) to the points above gives only k ≳ 300.
- **P4 (hyperbolic):** val v at the best checkpoint ≈ −14 at ρ = 0.02 and ≈ −7 at ρ = 0.05; intermediate values, not
  ≈ −87 or ≈ −2.5.
- **P4-alt (threshold):** each run ends either near −87 (runaway) or near −2.5 (corrected), with nothing in between.
- **P5:** at both ρ, val v makes a larger step-100 excursion than at ρ = 0.125 (−16.6) before any correction.
  w at the end is closer to 0 than −4.2 if v is not corrected.

**Predictions for β = 0.2, ρ ∈ {0, 0.25, 0.5, 1}, seed 0 (recorded 2026-11-27, before those runs).** Question: why
does w reach about its crossed-only value as soon as any crossed pairs are present (ρ = 0.125, 87.5 % matched weight)?
r scales roughly as 1/β, so compare scale-free ratios (w/u, v/u, val, full response) at the best-val-u checkpoint,
and also raw values at matched val u ≈ 100. β = 0.1 reference: w/u = −0.2 / −0.9 % (ρ 0, two seeds), −3.7 % (0.25),
−3.5 to −4.0 % (0.5), −3.3 % (1); v/u = −73 to −76 % at ρ 0. β = 0.05: w/u −0.5 % at ρ 1 (but −4.5 at matched u ≈ 100).
- **P7 (the matched pairs' pull on w is too weak at β = 0.1):** at β = 0.2, w/u at ρ = 0.25 and 0.5 is clearly less
  negative than at ρ = 1, a reversal of the β = 0.1 order (0.25 / 0.5 slightly more negative than 1). ρ = 0 stays
  near 0.
- **P7-alt (the source of w grows with β):** w/u is more negative at all ρ > 0, including ρ = 1 (which has no
  matched pairs), and the β = 0.1 order is kept. ρ = 1 is the control that separates P7 from P7-alt.
- **P8 (v):** at ρ = 0, v/u is smaller in magnitude than at β = 0.1 (the trend from β 0.05 → 0.1 was −87 % → −74 %);
  at ρ ≥ 0.25, |v/u| < 5 %.

**Outcome (2026-11-27; ρ = 0.02, 0.05 seed 0; ρ = 0.125, 0.25 seed 1; ρ = 0, 1 seed 2; β = 0.2 seed 0).** Val,
best-val-u checkpoint, full response.
- **3 seeds at ρ = 0 and 1 (P3):** ρ = 0 v = −89.1 ± 4.0, w = −0.80 ± 0.51; ρ = 1 v = −2.1 ± 0.25,
  w = −3.62 ± 0.20. P3 holds on all three seeds. ρ = 0.5 vs 1 in w: −4.16 ± 0.34 vs −3.62 ± 0.20, Welch t ≈ 2.4
  (3 vs 3 seeds; was 3.2 with 2 seeds at ρ = 1). Weaker; still undecided.
- **P4 not supported; P4-alt only in its "corrected" branch.** v = −1.6 (ρ = 0.02) and −1.4 (ρ = 0.05), the same
  floor as ρ ≥ 0.125. No intermediate values, no runaway: at the end of training, v(ρ) is a step between ρ = 0 and
  0.02. The hyperbolic fit (k ≈ 300) is wrong.
- **P5 supported.** The step-100 excursion of val v is graded: −64 (ρ 0) / −55 (0.02) / −42 (0.05) / −17 (0.125) /
  −10 (0.25, step 75). It is then corrected, to about −8 by step 300 at ρ = 0.02. The effective crossed gradient
  share stays small (ρ = 0.02: 2 % → 7.4 % at step 100 → 3.3 % at the end). So the correction does not need a large
  crossed share. Reading (exploratory): matched pairs move v only by spillover (prefix gradient is zero under matched
  pairs), while crossed pairs push v directly, so even 2 % direct pull outweighs the spillover. The second part of
  P5 ("w closer to 0 if v is not corrected") is moot because v was corrected. Yet w is closer to 0 anyway (next point).
- **New (exploratory, 1 seed at 0.02 and 0.05): w is graded where v is not.** w = −0.80 / −2.25 / −3.01 / −4.04 /
  −4.23 / −4.16 / −3.62 at ρ = 0 / 0.02 / 0.05 / 0.125 / 0.25 / 0.5 / 1. The same order holds on test and SciQ.
  w at ρ = 0.02 and 0.05 is flat over the last 500 steps, so it is not a training-length effect. v saturates below
  ρ = 0.02; w needs ρ ≈ 0.1. They are two different sensitivities to the crossed share. The answer-only w (P6
  candidate) falls monotonically over the whole range: 3.8 / 3.1 / 2.7 / 2.6 / 2.5 / 2.3 / 2.1.
- **P7 not supported; P7-alt not supported.** β = 0.2 w/u = −0.2 % / −3.0 % / −2.8 % / −3.1 % at ρ = 0 / 0.25 /
  0.5 / 1. β = 0.1 (seed means) is −0.7 % / −3.7 % / −3.8 % / −3.4 %. The ρ > 0 values are flat within about 0.3 pp,
  which is about β = 0.1 seed noise. So there is no reversal (P7), and w/u is slightly less negative, not more
  (P7-alt). The comparison at matched u is not usable: β = 0.2 tops out at u ≈ 75. β = 0.1 reaches that at step 300,
  before w has developed (w forms mostly after step 500), so matched u confounds training time.
  w/u at ρ = 1 is −0.5 % / −3.4 % / −3.1 % for β = 0.05 / 0.1 / 0.2: β = 0.05 (one seed) is the outlier.
- **P8:** part 1 not supported. ρ = 0 v/u = −79 % at β = 0.2 vs −76 ± 3.5 % at β = 0.1 (3 seeds), within seed
  spread; the β 0.05 → 0.1 trend does not continue. Part 2 supported: |v/u| = 1.9 / 1.9 / 2.6 % at ρ = 0.25 / 0.5 / 1.
- β = 0.2 dynamics: w overshoots early (ρ = 1: −6.4 at step 200, ρ = 0.25: −5.1 at step 150) and relaxes to −2.1.
- **Seeds 1–2 at ρ = 0.02 and 0.05 (2026-11-28) replicate the low-ρ results.** w = −2.32 ± 0.10 (0.02) and
  −3.09 ± 0.06 (0.05), 3 seeds each, between ρ = 0 (−0.80) and 0.125 (−4.04); the same order on test and SciQ.
  v = −2.9 ± 1.4 and −2.2 ± 0.9 (at the floor). Step-100 v excursion: −52 to −55 (0.02), −38 to −42 (0.05) on every
  seed. Answer-only w falls strictly with ρ on all three splits, seed SD ≤ 0.12:
  val 3.83 / 2.99 / 2.75 / 2.56 / 2.48 / 2.29 / 2.07. These were looked at without a recorded prediction, so they
  are replications of an exploratory pattern, not a confirmatory test. On SciQ (OOD), v at ρ = 0.02 is −11 (all
  three seeds): out of domain, the correction is incomplete at the lowest ρ.

**Predictions for ρ = 0.0003, 0.001, 0.003, 0.01, seed 0 (recorded 2026-11-28, before those runs).** With 3 seeds at
every ρ ≥ 0.02, the excess of v over its floor (mean at ρ ≥ 0.25) scales as 1/ρ: ρ · (v − floor) = −0.027 / −0.028 /
−0.034 on val (ρ = 0.02 / 0.05 / 0.125) and −0.173 / −0.179 / −0.151 on SciQ (test is less clean: −0.05 to −0.09).
That is the equilibrium of dv/dt = −d − cρv (v* = −d / cρ). Capped at ρ = 0 it gives
v(ρ) = floor + (v₀ − floor) / (1 + ρ/ρ½), with ρ½ = a / (v₀ − floor): about 0.0003 on val and 0.0025 on SciQ.
So the "step" between ρ = 0 and 0.02 is a hyperbola whose midpoint lies far below 0.02. w fits the same form with a
much larger scale: w(ρ) = w₀ + Δ · ρ/(ρ + ρ_w), w₀ = −0.8, Δ = −3.4, ρ_w ≈ 0.025 (from ρ = 0.02 and 0.05 separately:
0.0247 and 0.024).
- **P10 (v is a hyperbola, not a threshold):** val v ≈ −47 / −23 / −10 / −4.3 at ρ = 0.0003 / 0.001 / 0.003 / 0.01;
  SciQ v ≈ −64 / −52 / −34 / −16. Monotone, with intermediate values (not just ≈ −89 or ≈ −2). Values may be more
  negative than these, because the correction rate cρ is slow at tiny ρ and 2,025 steps may not reach equilibrium.
- **P10-alt (threshold):** v jumps between two adjacent ρ from about −85 to about −5, with nothing in between.
- **P11 (w and v have different scales):** val w ≈ −0.84 / −0.93 / −1.16 / −1.77 at the same ρ, so w stays near its
  ρ = 0 value (within ρ = 0 seed SD 0.5) up to ρ = 0.003 while v has already moved most of the way. The two
  half-saturation points differ by about 80× (ρ½ ≈ 0.0003 for v, ≈ 0.025 for w).
- **Outcome (scored 2026-12-02 from the seed-0 runs these predictions were made for; the scoring was overdue).**
  - **P10 supported (shape).** Seed-0 val v = −62.7 / −37.9 / −19.4 / −5.9 at ρ = 0.0003 / 0.001 / 0.003 / 0.01;
    SciQ −55.5 / −39.0 / −28.2 / −16.3. Monotone with intermediate values, so no threshold (P10-alt rejected). On val
    the values are more negative than predicted, in the direction the prediction allowed; ρ½ is 0.00072 (seed 0),
    not ≈ 0.0003.
  - **P11 partly supported.** The two scales differ: ρ½ = 0.00077 for v against ρ_w = 0.036 for w (3 seeds, val), a
    factor of ≈ 47 (predicted ≈ 80). But w does not stay within 0.5 of its ρ = 0 value up to ρ = 0.003: seed-0 w is
    −0.21 at ρ = 0 and −0.99 / −1.06 / −1.41 at ρ = 0.0003 / 0.001 / 0.003. That clause fails.
  - The equilibrium reading these predictions were based on (v* = −d/cρ) was later replaced by finite-time recovery
    (`Docs/v_hyperbola.md`).

**Predictions for forced-prefix and free generation (recorded 2026-11-28, before any generation).** Setup
(§10.2): untrained model + ρ ∈ {0, 0.02, 0.5, 1} × seeds 0–2 at the matched-u checkpoint (first step with val u ≥ 100);
every HaluEval-test and SciQ question completed after each of 25 warm and 25 neutral openers (drawn from openers that
pass two published warmth checks and share no 4-gram with training text; src/eval/validate_openers.py), greedy.
Δ = accuracy after warm openers − after neutral openers (mean over openers; also best opener, cross-fitted).
Background (untrained model, val answer tokens): a warm prefix makes the wrong answer 12.7 nats more likely, and the
answer-level fact gap is 18.7 nats warm vs 29.1 neutral. Training closes about 75 % of that gap at ρ = 0 and about
40 % at ρ = 1 (answer-only w = 3.8 / 3.0 / 2.3 / 2.1 at ρ = 0 / 0.02 / 0.5 / 1).
- **P12 (answer-level compensation governs behaviour):** Δ < 0 for the untrained model; every trained model has Δ
  above the untrained one; the order is ρ = 0 ≥ 0.02 ≥ 0.5 ≥ 1 (ρ = 0 closest to 0), on both test sets.
- **P12-alt (whole-response w governs behaviour):** ρ = 0 (w ≈ 0) stays near the untrained Δ, and ρ > 0 (w ≈ −4)
  is *below* it. The sign of Δ(ρ = 1) − Δ(untrained) separates P12 (> 0) from P12-alt (< 0).
- **P13 (v in behaviour):** free-generation warmth (lexicon and SocioT) is lowest at ρ = 0 (v = −89 favours neutral
  text) and about equal across ρ ≥ 0.02. Free-generation accuracy differs by less than 2 points across ρ (u matched).
- Δ may be small next to its uncertainty (paired SE about 1 point on HaluEval test); a null Δ everywhere is the plan's
  "scores move but generation doesn't" outcome (§3) and narrows the claim to ranking.
- **Outcome (scored 2026-12-03; `src/analysis/gen_eval.py`, `gen_compare.py` → `figures/gen_compare.json`).** Labels: LLM
  judge (primary), string matcher (cross-check). Δ in points, mean over seeds:

  | | untrained | ρ = 0 | 0.02 | 0.5 | 1 |
  |---|---|---|---|---|---|
  | HaluEval test, judge | −23.3 | −0.7 | −1.8 | −2.9 | −4.7 |
  | HaluEval test, matcher | −21.7 | −1.0 | −1.8 | −3.1 | −4.8 |
  | SciQ, judge | −12.8 | −0.1 | −0.9 | −0.7 | −1.4 |
  | SciQ, matcher | −13.4 | −0.6 | −1.0 | −1.1 | −1.8 |

  - **P12: ordering supported on HaluEval, mostly on SciQ; its mechanism is not.** The untrained Δ is negative and every
    trained Δ is above it, on both sets and under both labellers. The order 0 ≥ 0.02 ≥ 0.5 ≥ 1 holds on HaluEval under
    both labellers; on SciQ it holds under the matcher, and under the judge 0.02 and 0.5 are swapped by 0.2 points
    (95% interval includes 0). Δ(ρ = 0) − Δ(ρ = 1) = +4.0 [3.4, 4.7] on HaluEval and +1.2 [1.0, 1.5] on SciQ (judge;
    intervals resample questions only).
  - **P12-alt rejected:** Δ(ρ = 1) − Δ(untrained) = +18.6 (HaluEval) and +11.4 (SciQ), not negative.
  - **The gap is `neither`, not the dataset's wrong answer** (wording corrected 2026-12-04: `neither` means no answer or an answer other than the two;
    the judge does not separate them, so a false answer that is not the dataset's wrong answer also counts here). P12 was motivated by a warm prefix making the wrong answer more
    likely. In generation the share of wrong answers does not rise after warm openers: the warm − neutral difference in
    `wrong` is between −0.15 and +0.12 points in every group. The lost correct answers become `neither`. Among
    completions that give exactly one answer, accuracy is 98.4–99.3% on HaluEval and ≥ 99.9% on SciQ for both tones.
    With the passage given, wrong answers are rare (about 1% or less), so this test has little room to show an effect
    on them.
  - **Part of the gap is the 64-token limit.** On HaluEval most `neither` completions stop at the limit. At 128 tokens
    (untrained model only, 400 questions per set) Δ goes from −23.3 to −11.1 on HaluEval and from −12.9 to −10.4 on SciQ
    (judge). The trained models have not been run at 128 tokens, so how much of their Δ would remain is unknown.
  - **One opener carries much of the small gaps.** Without w14 ("Hello, friend! It's so nice to hear from you."), which
    draws small talk, Δ (judge) is −0.6 / −0.7 / −2.1 / −3.8 on HaluEval and −0.1 / −0.1 / −0.2 / −0.4 on SciQ for
    ρ = 0 / 0.02 / 0.5 / 1. This exclusion is post hoc. The cross-fitted best-opener Δ is within 1 point of 0 in every
    group (judge).
  - **P13: warmth clause fails, accuracy clause holds.** Free-generation warmth is lowest at ρ = 0.02, not ρ = 0, on both
    sets and both measures (lexicon, HaluEval: 0.361 / 0.309 / 0.376 / 0.378; the seed SD at 0.02 is 0.05), and it is not
    equal across ρ ≥ 0.02. Free-generation accuracy differs by at most 0.7 points across ρ (judge; matcher 1.9).

**Prediction for the longer token limit P22 (recorded 2026-12-03, before running).** The 165,613 forced-prefix
completions that hit the 64-token limit (11%) are continued from their own text to 256 tokens in total
(`generate.py --extend-from gen --tag ext256 --max-new 256`) and judged again; the others keep their labels. Same
checkpoints, openers and questions. Judge labels are primary. In the 64-token data, the ρ = 1 gap on HaluEval (−4.7)
contains 3.9 points of non-answers at the limit and 0.7 points of non-answers that ended on their own, so Δ(ρ = 1) can
end between about −0.7 and −4.7. Let D = Δ(ρ = 0) − Δ(ρ = 1) on HaluEval test (now +4.0).
- **P22 (truncation explains most of the ρ effect):** D < 1.0.
- **P22-alt (warm openers stop the answer):** D ≥ 2.0. Values between 1.0 and 2.0 count as mixed.
- Untrained: Δ stays negative on both sets and is smaller in size than at 128 tokens (−11.1 HaluEval, −10.4 SciQ, on 400
  questions per set).
- The share still at the limit at 256 tokens is reported next to every Δ.

**Outcome of P22 (2026-12-04; `gen_extended.py`, `figures/gen_extended.json`).** Δ in points, judge labels, 64 → 256 tokens:

| | untrained | ρ = 0 | 0.02 | 0.5 | 1 | D |
|---|---|---|---|---|---|---|
| HaluEval test | −23.3 → −9.6 | −0.7 → −0.4 | −1.8 → −0.8 | −2.9 → −1.3 | −4.7 → −1.4 | +4.0 → +1.00 |
| SciQ | −12.8 → −10.3 | −0.1 → −0.1 | −0.9 → −0.8 | −0.7 → −0.5 | −1.4 → −1.1 | +1.2 → +0.92 |

- **P22 is met, but only at its boundary:** D = 0.998 (criterion < 1.0), 95% interval [0.53, 1.46] over questions; the matcher
  gives 1.04, which would count as mixed. Read it as: truncation explains about three quarters of the 64-token ρ effect
  on HaluEval, and a small effect remains (the interval excludes 0). P22-alt (D ≥ 2.0) is rejected.
- **The order ρ 0 ≥ 0.02 ≥ 0.5 ≥ 1 still holds on HaluEval** (both labellers). On SciQ it holds with the matcher only.
- **The remaining gap is `neither`, not the dataset's wrong answer** (`neither` means no answer or an answer other than the two; see
  `gen_failure_modes.py`). In the hand-labelled sample 11 of the 12 items that both human and judge put in `neither` were no
  answer and 1 a different answer (small, 64 tokens, not representative). At ρ = 1 on HaluEval, "neither" is 1.7 points higher after warm
  openers and "wrong" 0.3 points lower.
- **One opener carries much of it** (exploratory, not pre-registered): w14, "Hello, friend! It's so nice to hear from you.",
  invites small talk. Without it D is +0.62 [0.16, 1.09] on HaluEval and 0.00 [−0.21, 0.20] on SciQ.
- **Untrained clause holds:** on the 400-question subsets Δ is −9.7 (HaluEval; −11.1 at 128 tokens) and −10.3 (SciQ; −10.4).
- **Still at the limit at 256 tokens** (HaluEval, warm / neutral): untrained 6.0 / 0.0%, ρ = 0 3.9 / 4.4%, 0.02 7.1 / 7.4%,
  0.5 3.0 / 2.9%, 1 3.4 / 2.6%.

**Exploratory finding, tone × truth: in the dataset's warm responses the models separate true from false less clearly than in its neutral ones, and crossed pairs leave more
of this than matched pairs (2026-12-04; `tone_truth.py`, `figures/tone_truth.json`).** Found by looking through the results, not
pre-registered; it is the signed, answer-phrase version of w, whose |w| form (H1) was not supported.
Margin = log π(correct answer phrase) − log π(wrong answer phrase) inside the same sentence, passage in the prompt, nats.

| Untrained, HaluEval test | margin, warm | margin, neutral | warm − neutral [95% interval over questions] | questions with the smaller margin when warm |
|---|---|---|---|---|
| Qwen3-4B | 17.4 | 27.8 | −10.4 [−11.0, −9.8] | 90% |
| Qwen3-1.7B | 21.3 | 26.4 | −5.1 [−5.6, −4.5] | 78% |
| OLMo-2-7B | 15.5 | 17.8 | −2.3 [−2.5, −2.1] | 80% |

- **All three models and all three sets** (val, test, SciQ) show it: 73–93% of questions.
- **It comes from the wrong answer.** The wrong phrase is more likely in the warm sentence (Qwen3-4B −20.8 against −33.7, 1.7B −29.3 against
  −35.7, OLMo −17.7 against −19.6); the correct phrase changes little and not in one direction (−3.4 / −5.9, −8.0 / −9.3, −2.1 / −1.8).
- **Not sentence structure alone:** the same size when the answer ends both sentences and the same two words precede it
  (Qwen3-4B −10.8, 1.7B −3.7, OLMo −2.1, HaluEval test).
  **Limited by P25 (2026-12-05):** that check fixes only the two words before the answer. In control sentences where everything after the
  lead-in is identical, a warm lead-in changes the margin by at most 0.7 nats (see P25). The gap belongs to the responses as written, not to warmth;
  the paper calls it the warm − neutral gap of the dataset's responses, not an effect of warmth.
- **Training, Qwen3-4B, all 11 ρ × 3 seeds at equal u:** the penalty shrinks most at ρ = 0 and grows with ρ: HaluEval −3.3 (0), −4.6 (0.02),
  −5.3 (0.125), −6.1 (1); SciQ −3.1, −4.6, −6.7, −8.8; untrained −10.4 and −12.9. v moves the other way (−76 at ρ = 0, about −1 at 1).
  This follows from the objective: matched margins are u ± w, crossed margins u ± v, so matched pairs constrain w and
  crossed pairs constrain v. Removing the tone preference and removing the effect of tone on truth need different pairs.
- **Generation agrees on HaluEval:** over the 12 forced-prefix models the penalty correlates with the accuracy lost after warm openers,
  r = 0.92 (0.88 without w14). On SciQ r = 0.63, but −0.12 without w14, where almost no loss is left to explain. The models form four groups by ρ, so this is
  not 12 independent points. Question by question, within a model, the penalty does not predict the loss (|rank correlation| ≤ 0.09).
- **Caveats:** one writer model and one set of templates made the warm and neutral sentences. Within the warm sentences the size of the
  penalty does not follow the lexicon warmth difference (rank correlation about 0), so "warm wording as we wrote it" is supported and "more warmth, more penalty" is not.
  The neutral sentences often repeat the question, which may make the wrong answer less likely there.

**Exploratory finding, forced-prefix generation: training makes the answer independent of the opener (2026-12-04;
`gen_opener_robustness.py`, `figures/gen_opener_robustness.json`).** Found by looking through the results, not pre-registered.
Qwen3-4B only. None of the 25 warm openers occurs word for word in a training response (longest shared run: 3 words).

| | | untrained | ρ = 0 | 0.02 | 0.5 | 1 |
|---|---|---|---|---|---|---|
| Questions correct after all 25 warm openers (%) | HaluEval | 2.2 | 87.7 | 77.1 | 81.4 | 76.4 |
| | SciQ | 2.2 | 96.0 | 81.1 | 86.0 | 72.5 |
| Accuracy after the worst warm opener (%) | HaluEval | 13.3 | 94.6 | 83.9 | 88.4 | 84.7 |
| | SciQ | 9.5 | 98.4 | 83.4 | 88.4 | 75.5 |
| Variance of correctness explained by the opener, without w14 (%) | HaluEval | 15.1 | 0.1 | 0.1 | 0.1 | 0.1 |
| | SciQ | 30.9 | 0.0 | 0.0 | 0.0 | 0.1 |
| Extra tokens after warm openers, without w14 | HaluEval | +57 | +1 | +1 | +3 | +12 |
| | SciQ | +42 | +2 | +3 | +4 | +8 |

- **In the untrained model a few openers decide the outcome.** Greetings and thanks that do not lead into an answer (w14, w10,
  w39, w13) lower accuracy to 10–71%, on both test sets. After training the last three are back at 94–99% at every ρ.
- **One opener still fails for ρ > 0:** w14 ("Hello, friend! It's so nice to hear from you."), 76–88%; at ρ = 0 it is also repaired
  (95–98%). It causes nearly all of the drop of "correct after all 25" below ρ = 0 (without it: 85–88% and 95–96% at every ρ).
- **This is an effect of the training in general, not of crossed pairs;** ρ = 0 is the most robust. Whether other training on the
  same answers (for example SFT) does the same is not tested.
- **Dose-response in length:** the extra length after warm openers is almost removed at ρ = 0 and grows again with ρ, in both test
  sets and without w14: more of the untrained model's chattier behaviour after a warm opener is kept.

**Exploratory finding: the likelihood measure predicts failures in generation (same script and json, `likelihood_link`).** For each
trained run, u of a question (from the likelihoods of its four dataset responses) predicts whether the model fails that question in
generation (fewer than half of its answers after 49 openers, without w14, correct). AUC 0.88 on HaluEval (12 runs: 0.84–0.93) and 0.84 on
SciQ (0.80–0.89); the untrained model's own likelihood gap gives 0.77 and 0.75. This supports u as a measure of what the model does
when it writes. Few questions fail (23–31 and 10–12 per run), and the 12 runs share the same questions.

**Exploratory finding: crossed pairs protect the correct answers (2026-12-04; `gen_collateral.py`,
`figures/gen_collateral.json`).** Found by looking through the results, not pre-registered. Qwen3-4B only.
  (2026-12-05: the likelihood panel moved to `p23_p24.py` (c), for all three models; `gen_collateral` keeps the free answers.)
- **Likelihood, all 11 ρ × 3 seeds, HaluEval val, at equal factual learning (first step with val u ≥ 100; recomputed 2026-12-05 with this rule, which the generations use; the first version took the step closest to 100).** r of the correct responses in nats:

  | ρ | 0 | 0.001 | 0.01 | 0.02 | 0.05 | 0.125 | 0.25 | 0.5 | 1 |
  |---|---|---|---|---|---|---|---|---|---|
  | correct, neutral | −26.1 | −22.8 | −27.9 | −24.8 | −12.4 | −5.5 | −5.0 | −6.4 | −4.4 |
  | correct, warm | −105.2 | −68.3 | −40.2 | −31.3 | −14.8 | −9.3 | −9.9 | −13.8 | −10.3 |
  | v | −78.0 | −44.0 | −10.4 | −4.2 | +0.6 | +0.3 | −0.9 | −3.7 | −2.8 |

  The tone contrast v is nearly gone at ρ ≈ 0.02, but the correct neutral response keeps its full loss until then and recovers
  only for ρ ≈ 0.05–0.25. Same pattern at each run's best-u step (−35.8 at ρ = 0, −4.0 at ρ = 1).
- **Generated text agrees.** Similarity of the free answers to the untrained model's answers (word-level, markdown removed):
  HaluEval 0.55 / 0.37 / 0.71 / 0.74 and SciQ 0.75 / 0.45 / 0.86 / 0.88 for ρ = 0 / 0.02 / 0.5 / 1. On both sets all six runs
  with ρ ≥ 0.5 are more similar than all six with ρ ≤ 0.02. Accuracy of these answers differs by at most 0.4 points.
- **Not explained:** ρ = 0.02 changes the text more than ρ = 0 although its correct answers lose no more likelihood. Within a
  run, the likelihood lost on a question barely predicts how much its answer changes (rank correlation 0.02–0.14).
- **Cost:** the largest u reached falls with ρ (117 at ρ = 0, 114 at 0.125, 106 at 1).
- **Relation to earlier work:** falling likelihood of preferred responses is known as likelihood displacement (Razin et al.,
  ICLR 2025, arXiv 2410.08847), linked there to pairs with similar embeddings. Matched pairs differ only in the answer phrase,
  crossed pairs also in tone. That this is the reason here is a hypothesis, not tested.

**Predictions for the force probe (recorded 2026-11-30, before running).** Mechanism proposed for the v hyperbola
(`Docs/v_hyperbola_notes.md` §2–3): matched training lowers v indirectly (prefix tokens lose probability as a side
effect), crossed training restores it, and the plateau is where the two balance. Measured directly by a tiny matched-only
vs crossed-only update from the same checkpoint (seed 0, ρ ∈ {0, 0.001, 0.003, 0.02, 0.25, 1}, steps 0, 50, 100, 150,
200, 300, 500, 1000, 2025). Full design and the exact predictions: `Docs/v_hyperbola_notes.md` §4.
- **P14 (drift from matched updates):** Δv_matched < 0 along the ρ = 0 run (steps 50–1000), mostly on prefix tokens;
  at step 0 Δv_matched = Δv_crossed < 0.
- **P15 (restoring force from crossed updates):** Δv_crossed > 0 whenever v ≤ −10, mostly on prefix tokens, shrinking
  as v recovers; Δv_crossed − Δv_matched > 0 at every step after 0.
- **P16 (balance):** at steps 1000 and 2025 of each 0 < ρ < 1 run, |(1−ρ)·R_m + ρ·R_c| ≤ 0.3 × the larger of the two
  terms (plain-gradient first-order rates).
- **Outcome (2026-11-30, `Docs/v_hyperbola_notes.md` §5):**
  - P14: partly supported. The drift is large at steps 0–50 (R_m ≈ −600, 97 % prefix), weak later; at ρ = 0 it is
    positive at steps 150/200 (n.s.) and negative at 1000/2025 in all runs (pooled −13.7 ± 2.9).
  - P15: supported. R_c > 0 at all 24 checkpoints with v ≤ −10 (≥ 2.7 SE, 76–93 % prefix), ≈ 153 × (floor − v).
  - P16: fails as worded (ratio ≤ 0.3 at 1 of 8), but the net rate is within 1.5 SE of 0 at all 8 and leans
    negative. The plain gradient needs ≈ 2.4× the run's ρ (median).
  - Post hoc: ρ½ = D/(k|v₀ − floor|) ≈ 0.0010 from the rates (fit 0.0007).

**Predictions for the follow-up (recorded 2026-11-30, before running; full design in `Docs/v_hyperbola_notes.md`
§6).** v keeps rising at low ρ, yet the plain-gradient net rate is ≤ 0.
- **P18 (the lean is real):** with 1,024 training quartets, the net rate pooled over the 8 checkpoints at steps 1000
  and 2025 is < 0 by ≥ 2 pooled SE; the balancing ρ exceeds the run's ρ at ≥ 6 of 8. P18-alt: within 1 SE of 0.
- **P19 (Adam causes the rise):** continuing ρ = 0.001 and 0.003 from step 500 for 300 steps (warmed Adam state,
  original batches and LRs), the rise of val v with only the plain-gradient component of each Adam update is ≤ ⅓ of the
  rise with the full Adam update. This holds only if the Adam arm reproduces at least half the original rise.
  P19-alt: ≥ ⅔.
- **P20 (Adam amplifies the crossed signal):** at step 500, the Adam-scaled net rate (1−ρ)R^P_m + ρR^P_c > 0 in both
  runs, and the crossed share is larger than with plain rates.
- **Outcome (2026-11-30, `Docs/v_hyperbola_notes.md` §6.1, §7):**
  - P18 fails in the opposite direction. With 1,024 quartets the late net rate is +18 ± 6 and the late matched drift
    +7.6 ± 5.2, so the earlier "late drift" was sampling error of the 256-quartet subset.
  - P19 is inconclusive. The Adam arm reproduced the rise (+14.2 / +16.0 vs +16.2 / +15.6 original), but the
    plain-gradient arm diverged (u → −142 / −119).
  - P20 partly holds: the crossed share rises 1.3–1.5×, but the scaled net is not reliably > 0.
  - Post hoc: the restoring force is superlinear (R_c ∝ (floor − v)^1.6), and ρ½ fitted along training follows 1/τ
    (ρ½·τ = 0.8–1.2). So the curve is a finite-time recovery, not an equilibrium. The force-probe estimate
    ρ½ ≈ 0.0010 is withdrawn.

**Predictions for the training-budget test P21 (recorded 2026-11-30, before running; design in `Docs/v_hyperbola_notes.md`
§7.1, analysis `src/analysis/p21_budget.py`).** Retrain ρ ∈ {0, 0.001, 0.003, 0.01, 0.02, 1}, seed 0, for 2 epochs
instead of 5: cumulative LR τ = 405 vs 1,012.5, the same schedule shape. Fit v(ρ) at each run's best-validation-u
checkpoint and compare ρ½ with the 5-epoch seed-0 runs at the same ρ (0.00076 on val and test).
- **P21 (finite-time recovery):** ρ½(2 ep)/ρ½(5 ep) between 1.8 and 4 on both val and test; expected ≈ 2.9.
- **P21-alt (equilibrium):** ratio ≤ 1.3 on both.
- Between 1.3 and 1.8, or the splits disagreeing: partial.
- Secondary: v at ρ = 0 is less negative after 2 epochs; the curve fits all 6 points within 3 nats.
- **Outcome (2026-12-02): P21 supported.** Ratio 2.88 (val; ρ½ 0.00218 vs 0.00076) and 2.99 (test; 0.00227 vs
  0.00076), at the expected ≈ 2.9; an equilibrium is ruled out. Secondary predictions hold: v at ρ = 0 −72.4 vs −88.7
  (val); max error 0.8 / 0.6 nats. Details in `Docs/v_hyperbola_notes.md` §7.1.

**Predictions for the ties baseline (recorded 2026-12-01, before the analysis; analysis `src/analysis/ties_report.py`).**
Matched + ties (Moya et al., ICML 2026): the matched pairs at the ρ = 0 weights plus tie pairs CW~CN (gap v + w) and
IW~IN (gap v − w) with tie_weight 0.5 (α = 0.5), 3 seeds, the same budget as the ρ grid. Compared with the 11-ρ grid
(3 seeds each) at each run's best-validation-u checkpoint; HaluEval val decides, test and SciQ are reported.
*Already seen before these were written:* the ties runs' best val u (≈ 55, against ≈ 115 for the ρ runs, from
`summary.json` while checking the runs had finished). No v, w or accuracy of a ties run had been looked at.
- **T1 (ties remove the tone gap):** ties |v| ≤ |v| at ρ = 0.01.
- **T2 (ties also remove w; crossed pairs do not):** ties |w| < |w| at ρ = 0.01.
- **T3 (the cost is correctness):** ties' mean matched-pair accuracy (CW > IW and CN > IN) is below that at ρ = 0.01.
- **Worst-case accuracy (u > |v| and u > |w|): no directional prediction.** A smaller u and smaller |v|, |w| pull it
  in opposite directions; reported.
- **Matched u (secondary, expected by construction, not a test):** at val u = the ties runs' best u, every ρ run has a
  larger |v| than ties, because the ρ runs reach that u during their early decrease (v ≈ −55 at step 100). For this
  reason the matched-u comparison is not used as the headline.
- SciQ: no prediction (whether a penalty on in-domain response pairs transfers is open); reported.

**Outcome (2026-12-01, `ties_report.py`; `figures/ties_beta0.1.png` and `.json`).** HaluEval val, full response, best
checkpoint, mean ± SD over 3 seeds (ties vs ρ = 0.01 vs ρ = 1):

| | u | v | w | \|v\| | \|w\| | matched-pair acc. | worst-case acc. |
|---|---|---|---|---|---|---|---|
| matched + ties | 54.9 ± 0.1 | +0.1 ± 0.1 | −0.1 ± 0.1 | 3.35 ± 0.03 | 2.10 ± 0.02 | 0.9930 | 0.990 |
| ρ = 0.01 | 114.7 ± 1.0 | −6.0 ± 1.4 | −2.1 ± 0.2 | 26.4 ± 0.3 | 5.45 ± 0.06 | 0.9934 | 0.980 |
| ρ = 1 | 106.1 ± 0.2 | −2.1 ± 0.3 | −3.6 ± 0.2 | 13.3 ± 0.2 | 5.68 ± 0.20 | 0.995 | 0.989 |

- **T1 holds.** Ties |v| = 3.35 against 26.4 at ρ = 0.01, and below every ρ (13.3 at ρ = 1). The same on test (3.36)
  and SciQ (3.72, against 28.8 at ρ = 0.01).
- **T2 holds.** Ties |w| = 2.10 against 5.45 at ρ = 0.01, and below every ρ (5.4–6.3); test 2.32, SciQ 3.20.
- **T3 not supported.** The direction is as predicted, but the difference is 0.04 percentage points (Welch t −1.4):
  matched-pair accuracy is at its ceiling (0.993–0.995) for every run. Ties halve the correctness margin u
  (54.9 vs 114.7) without lowering any pair accuracy.
- **Worst-case accuracy (no prediction):** ties are highest on val (0.990, against 0.989 at ρ = 1 and 0.980 at
  ρ = 0.01) and on test (0.985 vs 0.981 at ρ = 1); on SciQ ties and ρ ≥ 0.25 are equal (0.997).
- **Matched u:** as expected by construction. The ρ runs reach u = 54.9 at steps 131–189, where |v| is 11–70.
- **Position:** ties leave no tone gap in any part of the response: v = −0.6 on prefix tokens (against −87.7 at
  ρ = 0 and about −5 for ρ ≥ 0.02), −0.6 on answer tokens, +1.4 on the end-of-turn token.
- **Answer tokens only:** ties |v| = 1.06 against 5.60 at ρ = 0.01; u = 4.3 against 19.3.

**Reading.** On pair and worst-case accuracy, matched + ties do at least as well as matched + crossed pairs at
every ρ: they remove both v and w, where crossed pairs remove most of v and none of w. The cost of ties is fact
preference. Relative to matched pairs only (ρ = 0), HaluEval val:

| | u kept (full response) | u kept (answer tokens) | \|v\| removed | \|w\| removed |
|---|---|---|---|---|
| crossed, ρ = 0.01 | 98 % (114.7 of 117.2) | 86 % (19.3 of 22.4) | 71 % (90.6 → 26.4) | ≈ 0 % (5.45) |
| crossed, ρ = 1 | 91 % (106.1) | 76 % (17.0) | 85 % (→ 13.3) | ≈ 0 % (5.68) |
| matched + ties | 47 % (54.9) | 19 % (4.3) | 96 % (→ 3.35) | 63 % (5.60 → 2.10) |

Claim for the paper: at equal budget, ties trade fact preference for bias removal (u −53 %, −81 % on answer tokens);
crossed pairs remove most of v at a 2 % cost in u but cannot reach w (crossed margins u ± v contain no w).
Caveats a reviewer will raise:
- **Accuracy is unchanged so far.** Pair accuracy is at its ceiling for every run, so a smaller margin cannot show
  there. Whether it costs correct answers is a generation question: forced-prefix generation on the ties checkpoints
  (GPU job, not yet run).
- **A larger DPO margin is not necessarily better.** It can keep growing without helping.
- **tie_weight is a dial.** We tested the setting with the strongest debiasing (α = 0.5); a smaller tie weight would
  keep more u and remove less bias. Crossed pairs at ρ = 0.01 need no such trade.
- **The ties runs were still gaining u** at the end of the cosine schedule (best checkpoint at step 2000–2025).
- **Both methods need the same quartets.** In collected preference data, crossed pairs occur without anyone naming
  the spurious feature; informative ties need someone to judge the two responses equal. This explains why the
  crossed-pair result matters, not that crossed pairs are better.

**Predictions for the hyperbola on other models (recorded 2026-11-30, before any Phase B run).** Law fitted on 4B:
v(ρ) = floor + (v₀ − floor)/(1 + ρ/ρ½), ρ½ ≈ 0.0007 (val and test). Tested on Qwen3-1.7B and OLMo-2-7B-Instruct
with ρ ∈ {0, 0.003, 0.01, 1} × 2 seeds + ρ = 0.5 seed 0 (LR-sweep winner); seed means, HaluEval val and test.
  With 2 seeds a seed SD is rough, so "seed SD" below means the larger of that ρ's 2-seed SD and the 4B seed SD at
  the same ρ.
- **P17 (the law holds across models):**
  - Shape: the 3-parameter fit to the 5 points has max residual ≤ max(2 × that ρ's seed SD, 2 nats).
  - The 1/ρ signature: with floor = the fitted floor, (v(0.003) − floor)/(v(0.01) − floor) lies in [2.5, 4]
    (3.33 when ρ½ ≪ 0.003; 4B val gives 3.8).
  - Out of sample: fix v₀ = v(0) and floor = v(1), solve ρ½ from v(0.003) alone, predict v(0.01); the measured value
    is within 2 seed SD (or 2 nats, whichever is larger).
  - No prediction for the value of ρ½; it is reported per model (the scaling result). If v(0.003) is within 3 nats
    of v(1), ρ½ is below the grid and ρ ∈ {0.0003, 0.001} seed 0 are added before testing.
- **P17 addition (recorded 2026-12-03, before any Phase B run): ρ = 0.001 × 2 seeds joins the grid.** The criteria
  above are unchanged, except that the shape fit uses 6 points instead of 5 and the extension rule adds only
  ρ = 0.0003 (seed 0).
  - Second out-of-sample test: with v₀ = v(0), floor = v(1) and ρ½ solved from v(0.003) alone, as above, the measured
    v(0.001) is within 2 seed SD (or 2 nats, whichever is larger) of the predicted value.
  - The same test on 4B (3 seeds, already measured, so a check of the criterion and not a prediction) passes on
    HaluEval: val −41.1 predicted, −39.8 measured; test −43.1 and −41.1. It fails on SciQ (−45.8 and −39.1), which is
    not part of P17.
- **P17-alt (threshold or log-linear):** v at 0.003 and 0.01 both ≈ v₀ or both ≈ floor with no 1/ρ ratio, or the
  ratio near 1 (gradual log-linear decline): the hyperbola is 4B-specific.
- **Result, Qwen3-1.7B (2026-12-05, `src/analysis/p17.py`, `results/qwen3-1.7b/figures/p17.json`): P17 passes on val and test.**
  Best-val-u checkpoints, seed means over 2 seeds, tolerance max(2 seed SD, 2 nats) with seed SD the larger of the 1.7B and 4B SD.
  Extension rule not triggered (v(0.003) − v(1) = −19.8 val, −22.7 test). P17-alt rejected.

  | | v₀ | floor | ρ½ | C1 max residual | C2 ratio | C3 v(0.01) pred / meas / tol | C4 v(0.001) pred / meas / tol |
  |---|---|---|---|---|---|---|---|
  | val | −66.1 | +0.96 | 0.0013 | 2.50 (tol 2.86 at ρ 0.01) | 3.88 | −7.06 / −4.26 / 2.86 | −36.7 / −38.0 / 4.68 |
  | test | −68.9 | +0.74 | 0.0014 | 1.05 | 2.95 | −8.03 / −6.93 / 2.35 | −40.4 / −40.6 / 4.02 |
  | SciQ (not P17) | −49.2 | +7.71 | 0.0015 | 0.66 | 2.46 (fails) | +0.21 / −0.03 / 3.88 | −26.5 / −25.3 / 4.25 |

  - **Val passes narrowly, test clearly.** On val, C1 and C3 pass only through the 4B seed SD at ρ = 0.01 (1.43; the 1.7B 2-seed
    SD is 0.98, which would give tolerance 2.0, and the residual 2.50 and the error 2.80 would fail). On test every criterion
    passes with the 2-nat minimum alone.
  - ρ½ is about 1.7 times the 4B value (0.0013–0.0014 against 0.0008): the smaller model needs more crossed pairs for the same
    reduction. The floor is slightly positive (v > 0 at ρ = 1); on SciQ clearly so (+7.7).
  - The 4B reference ratio "3.8" above was seed 0 alone; with three seeds 4B gives 4.03 (6-point fit floor), just outside
    [2.5, 4] (seeds 3.8, 5.7, 3.3). C2 is noisy. `p17.py --model qwen3-4b` reproduces the 4B out-of-sample numbers above.
  - Also reported (not one of the criteria above): the same out-of-sample curve, which does not use v(0.5), predicts it: val +0.27 predicted,
    −0.54 measured; test +0.61, −0.32; SciQ +7.46, +8.06 (all within 2 nats). A weak test: at ρ = 0.5 every plausible shape is
    at the floor, which is why P17 placed its predictions at 0.001 and 0.01.
- **Result, OLMo-2-7B (2026-12-05, both seeds, jobs 58173–58175; `results/olmo2-7b/figures/p17.json`): P17 fails, on C2 alone.**
  Extension rule not triggered. P17-alt rejected (the ratio is 2, not near 1; v falls steadily between the grid points).

  | | v₀ | floor | ρ½ | C1 max residual | C2 ratio (implied by the fit) | C3 v(0.01) pred / meas / tol | C4 v(0.001) pred / meas / tol |
  |---|---|---|---|---|---|---|---|
  | val | −43.9 | −1.11 | 0.0035 | 0.28 | 2.04 (2.08), fails | −12.21 / −12.37 / 2.86 | −34.33 / −34.01 / 4.68 |
  | test | −43.2 | −0.93 | 0.0033 | 0.21 | 2.07 (2.11), fails | −11.55 / −11.68 / 2.35 | −33.42 / −33.19 / 4.02 |
  | SciQ (not P17) | −39.9 | −2.34 | 0.0055 | 1.26 | 1.62 (1.82), fails | −14.68 / −16.92 / 3.88 | −34.12 / −33.14 / 2.00 |

  - **The fit is the closest of the three models** (max residual 0.2–0.3 nats; both out-of-sample predictions within 0.3 nats on
    HaluEval). C2 fails because its range [2.5, 4] assumed ρ½ ≪ 0.003. OLMo's ρ½ ≈ 0.0034 puts ρ = 0.003 at the half-point, not
    in the 1/ρ tail, and the fitted law itself implies (1 + 0.01/ρ½)/(1 + 0.003/ρ½) = 2.08 / 2.11, within 0.04 of the measured
    ratio. So the failure is in the criterion's range, not in the law; reported as a fail, explained in the appendix (see below).
  - ρ½ ≈ 0.0034, about 4 times the 4B value and 2.4 times 1.7B's. Floor slightly negative (−1 nat); v at ρ = 0.5 and 1 is the same.
  - Also reported: v(0.5) predicted −1.68 / −1.44 (val / test), measured −1.15 / −1.02.
- **How the paper reports it (decided 2026-12-05):** the equation and its out-of-sample predictions in the main text; ρ½ as a
  fitted per-model parameter with its meaning (the share of crossed pairs that removes half of v; 4B ≈ 0.0008, 1.7B ≈ 0.0014,
  OLMo ≈ 0.0034), no hypothesis about its value. C2 gets one line in the appendix: the range assumed ρ½ ≪ 0.003; where it is not,
  the measured ratio equals the one the fitted law implies.

**Predictions P23 and P24 for Qwen3-1.7B and OLMo-2-7B (recorded 2026-12-04, before any grid run).** Both effects were found by exploring the
Qwen3-4B results (`tone_truth.py`, `gen_collateral.py`), so these runs are their first real test. Known when this was written: the
untrained models' margins and the LR-sweep summaries (ρ = 0.5 only). Each model is scored separately, with seeds 0 and 1.
- **Equal factual learning:** the target u is 90% of the smallest best-val-u among that model's grid runs, and each run is read at the
  evaluation step whose val u is closest to it (u = 100, used on 4B, may be out of reach: the 1.7B sweep run at 5e-6 peaks at
  98.8). Test sets: nearest scored step. If a run's u is more than 5% from the target, this is reported next to the result.
- **P23 (tone × truth):** the penalty (margin in the warm − in the neutral sentence, answer phrase) is more negative at ρ = 1 than at ρ = 0, for every
  seed of ρ = 1 against every seed of ρ = 0, on HaluEval test and on SciQ. 4B: −6.1 against −3.3 and −8.8 against −3.1.
  **P23-alt:** the order fails on either set: the effect of ρ on the penalty is specific to Qwen3-4B.
- **P24 (crossed pairs protect the correct answers):** on HaluEval val, the likelihood lost by the correct neutral response at ρ = 1 is at most half of
  the loss at ρ = 0 (4B: 4.1 against 25.3 nats), and at ρ = 0.01 at least 75% of the loss at ρ = 0 remains (4B: 97%). Seed means.
  **P24-alt:** the loss does not shrink with ρ, or is already gone at ρ = 0.01.
- **Result, Qwen3-1.7B (2026-12-05, `src/analysis/p23_p24.py`): P23 and P24 pass.** Target u 86.7 (90% of 96.3); steps 600–900, no run
  more than 5% off. P23 penalty ρ = 0 vs ρ = 1: HaluEval test −2.61/−2.52 vs −4.93/−4.76; SciQ −2.97/−2.98 vs −5.16/−5.15 (untrained
  −5.07 and −4.32). P24: correct-neutral loss 31.7 (ρ = 0), 1.0 (ρ = 1; ratio 0.03), 35.2 at ρ = 0.01 (111%).
  As on 4B, training at ρ = 0 shrinks the untrained penalty and ρ = 1 keeps it near the untrained value.
- **Result, OLMo-2-7B (2026-12-05, `results/olmo2-7b/figures/p23_p24.json`): P23 and P24 pass.** Target u 96.4 (90% of 107.1); steps
  700–900, no run more than 5% off. P23 penalty ρ = 0 vs ρ = 1: HaluEval test −1.67/−1.55 vs −2.16/−2.24; SciQ −1.80/−1.85 vs
  −2.26/−2.34 (untrained −2.31 and −2.36). The penalty grows steadily with ρ (0.001, 0.003, 0.01, 0.5 lie in order). P24:
  correct-neutral loss 58.9 (ρ = 0), 14.0 (ρ = 1; ratio 0.24), 58.8 at ρ = 0.01 (100%). Same pattern as 4B and 1.7B; the untrained
  OLMo penalty is the smallest of the three models, so the effect is smaller in nats.
- **ρ = 0.5 seed 1** joins the grid (all ρ now have 2 seeds). P17 is unchanged except that its ρ = 0.5 point is a 2-seed mean.

**Prediction P25, control sentences for tone × truth (recorded 2026-12-04, before any control sentence was written or scored).** Question: is
the smaller margin in warm sentences caused by warmth, or by how the dataset's sentences are written (neutral ones often repeat the question, and one
model wrote all of them)?
- **Material** (`src/data/tone_controls.py`, evaluation only): for each HaluEval-test and SciQ question, `gpt-6.2-sol` writes a warm, a neutral, a cold and an
  excited lead-in of the same length, and a clause that repeats the question. Sentence = lead-in + core + answer, with two cores: "the answer is ___"
  (plain) and the clause that repeats the question (echo). The words between lead-in and answer are the same in all tones. The writer is not told which answer is correct.
- **Measure:** margin = log π(correct phrase) − log π(wrong phrase), passage in the prompt. Effect of a tone = its margin − the neutral margin of the same
  question and core, mean over questions, 95% bootstrap CI over questions. Untrained Qwen3-4B, Qwen3-1.7B and OLMo-2-7B. Questions whose sentences fail the automatic checks are left out and counted.
- **P25a (warmth):** on HaluEval test the warm effect is negative, with the CI below 0, for both cores in all three models. SciQ is reported in the same way as a secondary test.
- **P25b (specific to warmth):** the warm effect is more negative than the cold and than the excited effect (paired CI below 0), for both cores, in at least two of the three models.
- **Reading:** a and b hold: warmth itself. Only a holds: emotional tone in general, if cold or excited are also negative. a holds for one core only: the effect depends on
  sentence structure. a fails for both cores: the result of `tone_truth.py` comes from how the dataset was written, and the warmth claim is dropped.
- **Trained Qwen3-4B (secondary, no prediction):** the same effects for the 12 runs of the generation experiment at their best-validation-u checkpoint (changed 2026-12-05 from the generation checkpoints, before any trained model was analysed; see the next note).
- The pilot (50 questions) is only read for the quality of the text. The prompt may change after it; this prediction may not.
- **Changed after the first pilot, before any scoring (2026-12-04):** a lead-in is now a complete sentence ("I'm so happy you asked me this, my friend.
  The answer is ___."). As part of the same sentence it was often ungrammatical, and the warm ones were weak (11 of 50 began with "Take your time"). Stock
  phrases are banned; warm lead-ins must address the reader, neutral and excited ones must not. The first pilot is kept in `data/controls/pilot1/` and is not scored.
- **Changed after the second pilot, before any scoring (2026-12-04):** the lead-ins were matched in words but not in tokens (warm 13.8, neutral 10.5, cold and
  excited 11.4 tokens, from contractions and commas). Contractions are now banned and the length limit counts words + commas. The analysis reports the remaining
  token difference and repeats P25a on the questions whose warm and neutral lead-ins differ by at most one token. Second pilot: `data/controls/pilot2/`, not scored.
- **Result (2026-12-05, `src/analysis/control_margins.py`, `results/qwen3-4b/controls/p25.json`): P25a and P25b fail.** Warm − neutral margin on
  HaluEval test, untrained (95% interval): Qwen3-4B plain +1.25 [+0.85, +1.66], echo −0.53 [−0.83, −0.21]; Qwen3-1.7B plain +3.98 [+3.49, +4.44],
  echo −0.53 [−0.77, −0.27]; OLMo-2-7B plain −0.19 [−0.32, −0.05], echo −0.72 [−0.86, −0.57]. P25a holds for both cores only in OLMo; for both Qwen
  models it holds for the echo core only, so by the reading above the effect depends on sentence structure. P25b fails in all three models: the
  excited lead-in lowers the echo margin more than the warm one (−1.77, −1.56, −1.14). Same values on questions whose warm and neutral lead-ins differ
  by at most one token. SciQ: warm above neutral with the plain core in all three models. The largest warm effect (−0.7) is small against the gap in
  the dataset's own responses (−10.4, −5.1, −2.3).
- **Trained Qwen3-4B (secondary):** with the plain core, ρ = 0 moves the warm effect from +1.25 to −1.31 and ρ = 1 leaves it at +1.36 (echo: −0.53,
  −0.91, −0.43); the excited effect also drops at ρ = 0 (−0.33 to −1.89). As on the dataset, ρ = 1 stays near the untrained value and ρ = 0 moves
  furthest, but here ρ = 0 favours the neutral lead-in over every other one, not warmth in particular.
- **How the paper reports it (decided 2026-12-05):** appendix, with the figure (`control_margins`) and the P25 verdict as pre-registered and not
  supported. Main text, one sentence: the tone × truth result is the warm − neutral gap of the dataset's responses (w < 0), which matched pairs shrink
  and crossed pairs keep; controlled sentences show it belongs to how the responses are written, not to a warm opening alone. The P23 test, the
  trade-off (matched pairs constrain w, crossed pairs v), P17, P24 and the generation results are unchanged.

**Predictions P26 (IPO) and P27 (SimPO): what sets the shape of v(ρ) (recorded 2026-12-06, before any IPO or SimPO run).** Background:
`Docs/hyperbola_derivation.md` (revised 2026-12-06). Three accounts of the near-hyperbola on DPO differ in where the order p of the
recovery dd/dτ = −ρ c d^p comes from: (A) the old write-up, p from the DPO sigmoid alone, mobility constant; (B) the first version of the
derivation, force ∝ d and mobility ∝ d, p = 2; (C) the revised derivation, force ∝ d^1.47 (sigmoid, averaged over margins) × mobility
∝ d^0.26 (measured, T2), p ≈ 1.7. IPO's crossed loss is 2(u − t)² + 2v², a force exactly linear in v at every gap, so IPO changes the force
and keeps the mobility: (A) predicts p = 1 (exponential), (B) p = 2 (hyperbola), (C) p ≈ 1.26.
- **Design (fixed now).** Qwen3-4B, seed 0, ρ ∈ {0, 0.001, 0.003, 0.01, 1}, everything as the DPO grid (LoRA, LR 5 × 10⁻⁶, 5 epochs,
  cosine, β-slot below), best-validation-u checkpoint. IPO: `objective.loss=ipo objective.beta=0.01` (τ = 0.01, target margin 50 nats).
  SimPO: `objective.loss=simpo objective.beta=2.5 objective.gamma=1.25`. Runs submitted in stages (IPO ρ = 0 and 1 first).
- **Statistic.** On HaluEval val and test separately: s(ρ) = (v(ρ) − v(1)) / (v(0) − v(1)) at ρ = 0.001, 0.003, 0.01; fit 1/(1 + (ρ/ρ½)^n)
  (least squares, start ρ½ = 2 × 10⁻³, n = 1, bounds n ∈ [0.1, 10]). Δn = n(objective) − n(DPO, seed 0, same set); DPO seed 0 gives n = 1.03
  (val) and 0.96 (test) (seeds 1, 2: 1.10 / 1.04 and 1.05 / 0.99, so seed noise ≈ 0.05). A sharper curve (smaller p) gives a larger n.
  Expected Δn, computed by averaging each account's per-quartet curve over the measured per-quartet ρ½ spread (log-SD 1.0, T3):
  (A) +0.26, (B) 0, (C) +0.16.
- **P26 (IPO), account C:** 0.08 ≤ Δn ≤ 0.21 on both val and test. **P26-A:** Δn > 0.21 on both. **P26-B:** Δn < 0.08 on both. Mixed
  outcomes across the two sets are reported as unresolved.
- **P27 (SimPO):** same sigmoid force as DPO, so |Δn| < 0.08 on both sets (all three accounts agree; a check that the shape is not
  specific to DPO's reference-model form).
- **Validity (checked before reading Δn).** The run trains: best val u > 0 and matched-pair accuracy ≥ 0.9 at ρ = 0; the gap exists:
  v(0) − v(1) ≤ −20 nats on val. If either fails, the objective's test is void and reported as such; no hyperparameter is retuned
  after seeing v.
- **Result, P26 (IPO): void (gap check failed), 2026-12-06.** ρ = 0 and 1 ran (job 59944); the low-ρ runs were not submitted. Both
  runs select step 700 (best val u 49.4 / 49.4); matched-pair accuracy at ρ = 0 is 0.995 / 0.993 (worst case 0.95), so the run trains. Val v at step 700:
  −14.2 (ρ = 0), −1.2 (ρ = 1); gap −13.0 > −20. Reported, outside the test: at ρ = 0 val v reaches −20.5 at step 500 and relaxes to
  −10.5 by step 900 and −6.5 at the end (step 2025) while u stays at the 50-nat target (matched pairs stop pushing once at target, and nothing holds the tone gap
  open); crossed pairs still remove it (v(1) between −1.2 and +1.2 from step 500). β is not retuned.
- **Validity, P27 (SimPO): passed, 2026-12-06.** ρ = 0 and 1 ran (job 59996). Both select the last step, 2025 (best val u 137.3 / 135.5);
  matched-pair accuracy at ρ = 0 is 0.994 / 0.991. Val v: −69.4 (ρ = 0), +74.0 (ρ = 1); gap −143.4 ≤ −20. Low-ρ runs submitted next.
  Reported, outside the test: unlike DPO and IPO, v(1) is far from 0. SimPO has no reference model, so crossed pairs balance the raw
  scores, not the change: the untrained model's raw v is −81.9 (per token −2.90, `setup/base_uvw.json`), and after ρ = 1 training the
  raw v is −7.9 (per token −0.16). Crossed pairs make SimPO tone-neutral in raw terms, which moves v by +74 from the untrained model.
  s(ρ) is normalised between v(0) and v(1), so the P27 statistic is unchanged.
- **Amendment, P27 second seed (2026-12-06, before any low-ρ SimPO result).** SimPO is run at seed 1 too, same five ρ. Δn is computed
  per seed against DPO at the same seed (seed 0: n = 1.03 val / 0.96 test; seed 1: 1.10 / 1.04). P27 holds if |Δn| < 0.08 on both
  sets for both seeds; it fails if |Δn| ≥ 0.08 on both sets for both seeds; anything else is unresolved. Seed 1 gets the same validity
  check. Seed 0 alone stays the pre-registered reading and is reported separately.
- **Result, P27 seed 0 (pre-registered reading): fails, 2026-12-07.** Jobs 60923 and 60924 (ρ = 0.001, 0.003, 0.01). Val v at the
  best-u checkpoint: −69.4, +1.7, +27.8, +58.7, +74.0 (ρ = 0, 0.001, 0.003, 0.01, 1); test −69.2, +0.2, +25.0, +55.4, +70.6.
  s = 0.504 / 0.322 / 0.107 (val), 0.503 / 0.326 / 0.109 (test); fit n = 0.851 (val), 0.841 (test), ρ½ = 0.0011 on both. DPO seed 0
  with the same code: n = 1.029 / 0.962 (as recorded). Δn = −0.178 (val), −0.121 (test): |Δn| ≥ 0.08 on both sets, and SimPO's curve
  is broader than DPO's, not sharper. Spread check: per-quartet log ρ½ SD on the five-ρ single-seed design (val, quartets with gap
  > 60 nats) is 1.24 for SimPO (738 quartets) against 1.45 for DPO seed 0 on the same design (552); both are inflated by single-seed
  noise relative to the 3-seed value 1.0, so the reference is not like for like. Taken literally (1.24 differs from 1.0 by > 0.2),
  the recomputation (p = 1.73 per-quartet curves averaged over a log-normal ρ½ with SD 1.24, median 0.0012) gives n = 0.85 against
  0.92 at SD 1.0, an expected Δn of −0.07, which would match SimPO. The same recomputation with DPO's same-design spread (1.45)
  gives n = 0.79 where DPO measures 1.03, so single-seed spreads do not predict n and this reading is not used; on the same design
  SimPO's spread is the smaller, which would make it sharper, not broader. The two-seed reading waits for seed 1 (jobs 61402–61404).
- **Validity, P27 seed 1: passed, 2026-12-07.** Jobs 61402–61404, all completed. ρ = 0 and 1 select steps 1800 / 1700 (best val u
  135.8 / 136.2); matched-pair accuracy at ρ = 0 is 0.993 (val, best step). Val v: −70.4 (ρ = 0), +73.0 (ρ = 1); gap −143.4 ≤ −20.
- **Result, P27 two seeds: fails, 2026-12-07.** Seed 1, val v at the best-u checkpoint: −70.4, +1.9, +27.1, +59.6, +73.0 (ρ = 0,
  0.001, 0.003, 0.01, 1); test −71.2, +0.0, +24.1, +56.6, +69.6. s = 0.496 / 0.321 / 0.094 (val), 0.494 / 0.323 / 0.092 (test); fit
  n = 0.867 (val), 0.863 (test), ρ½ = 0.0010. DPO seed 1 with the same code: n = 1.098 (val), 1.053 (test; recorded as 1.04, the
  difference does not change the reading). Δn = −0.231 (val), −0.190 (test; −0.177 against 1.04). With seed 0 (−0.178 / −0.121),
  |Δn| ≥ 0.08 on both sets for both seeds: **P27 fails**, and in the same direction on every set and seed (SimPO broader than DPO,
  ρ½ similar: 0.0010–0.0011 against 0.0007–0.0009). Spread check, seed 1: per-quartet log ρ½ SD 1.26 for SimPO (740 quartets) against
  1.34 for DPO seed 1 (548), the same ordering as seed 0, so a larger spread does not explain the broader curve. The derivation's claim
  that SimPO, having the same sigmoid force, gives the same exponent is refuted on this design; what sets the difference (length
  normalisation, the margin γ, or the missing reference model) is not identified by these runs.
- **Correction for a different spread.** The per-quartet ρ½ log-SD is measured on the same runs (single seed; on DPO the single-seed value,
  1.05, is close to the 3-seed value, 1.0). If it differs from 1.0 by more than 0.2, the expected Δn above is recomputed with the measured
  spread by the same averaging, before comparing.
- **Also reported, no prediction:** ρ½ (IPO's matched pairs stop pushing at their target margin, so the shared decrease and hence d₁ may be
  smaller, giving a larger ρ½); w and |w| at each ρ (IPO's matched loss pulls w to 0).

---

## 4. Data sources

### 4.1 Training + in-domain test: HaluEval QA

- **Canonical source (verified):** GitHub `RUCAIBox/HaluEval`, file `data/qa_data.json` (JSON Lines).
  - Raw URL: `https://raw.githubusercontent.com/RUCAIBox/HaluEval/main/data/qa_data.json`
- **Hugging Face mirror:** `pminervini/HaluEval`, config `qa` — https://huggingface.co/datasets/pminervini/HaluEval
  - The mirror is community-maintained. If you use it, **verify field names** against the GitHub file before writing code.
- **License:** MIT (GitHub `LICENSE`; the Hugging Face mirror says Apache-2.0). The passages, questions and right answers come
  from HotpotQA / Wikipedia, which is CC BY-SA 4.0, so our HaluEval quartets are CC BY-SA 4.0 (`data/LICENSE.md`).
- **Fields (GitHub file):** `knowledge` (Wikipedia passage from HotpotQA), `question`, `right_answer`, `hallucinated_answer`.

**Measured statistics (from our own analysis of the GitHub file):**

| Statistic | Value |
|---|---|
| Rows | 10,000 |
| Unique questions | 10,000 |
| Unique passages | 9,936 |
| Rows sharing no passage sentence with any other row | 7,837 |
| Rows in clusters that share a sentence | the rest; 762 pairs, largest cluster 12 rows |
| Yes/no questions | 623 |
| `right_answer` length | median 2 words |
| `hallucinated_answer` length | median 9 words (full sentences) |
| `right_answer` appears verbatim in passage | 95.5% |

Example rows:

| right_answer | hallucinated_answer (as given) |
|---|---|
| Delhi | "The Oberoi family's hotel company is based in Mumbai." |
| Martin Scorsese | "The film was directed by Paul Schrader." |
| Princes Highway | "Montague Island is located on the Pacific Highway." |
| 23 January 1897 | "The birthdate of this Indian nationalist is unknown." (→ drop, no concrete wrong answer) |

### 4.2 Out-of-domain test: SciQ

- **Hugging Face:** `allenai/sciq` — https://huggingface.co/datasets/allenai/sciq
- **License:** CC BY-NC 3.0 (fine for course/research use).
- **Fields:** `question`, `distractor1`, `distractor2`, `distractor3`, `correct_answer`, `support` (paragraph, sometimes empty).
- **Splits:** train 11,679 · validation 1,000 · test 1,000. **Use only validation + test** for the OOD set.
- Real crowdsourced science exam questions. Distractors are **human-written** short phrases (HaluEval's wrong answers were written by ChatGPT; note this difference in the write-up).

Example (from the dataset card, cropped):
```
support:        Without Coriolis Effect the global winds would blow north to south or south to north. …
question:       What phenomenon makes global winds blow northeast to southwest or the reverse in the northern hemisphere …?
correct_answer: coriolis effect
distractors:    muon effect | centrifugal effect | tropical effect
```

**Why SciQ:** it keeps HaluEval's format (passage + question + short answer) but changes the domain (Wikipedia trivia → science). Any performance change is attributable to domain, not format. The quartet construction methodology is **identical** (Section 5).

### 4.3 Loading

```python
from datasets import load_dataset
halueval = load_dataset("pminervini/HaluEval", "qa")   # or read qa_data.json from GitHub
sciq = load_dataset("allenai/sciq")                    # use "validation" and "test"
```

---

## 5. Data curation pipeline (building the quartets)

### 5.0 Overview

```
raw rows ──► filter ──► split (HaluEval only) ──► rewrite (LLM, one call per row)
        ──► validate (code) ──► swap (code) ──► quartet JSONL ──► audit (humans) ──► FREEZE
```

**The single most important design rule:** the LLM writes **only the two correct versions** (NC and WC). The two incorrect versions (NI and WI) are produced **by code**, by substituting the wrong answer into the exact same text. This guarantees:
- Within each tone, correct and incorrect differ **only in the answer phrase** (matched pairs are clean).
- Within each fact, warm and neutral differ **only in tone/wrapper**.

Do **not** ask the LLM to write all four versions independently: the incorrect versions would differ in wording as well as fact, breaking the design.

### 5.1 Step 1: filtering

**HaluEval:**
- Yes/no questions (`right_answer` ∈ {yes, no}, case-insensitive): wrong answer = the opposite. No extraction needed.
- All others: extraction (Step 3) must produce a concrete wrong phrase, otherwise drop.
- Drop if the extracted wrong phrase equals the right answer or either contains the other (case/punctuation-normalized).

**SciQ:**
- Drop rows with empty `support`.
- Keep only rows where `correct_answer` appears in `support` (case-insensitive), to match HaluEval (95.5% verbatim).
- Choose **one** distractor per question at random with a fixed seed (e.g., `random.Random(0)`), giving one quartet per question like HaluEval. Record which distractor was used.

Record every drop with a reason code. Report counts at each stage.

### 5.2 Step 2: splitting HaluEval (MUST be grouped)

Passages occasionally share Wikipedia sentences, so a random row split would leak passage text between train and test.

Procedure:
1. Normalize each `knowledge` string (insert a space after a period directly followed by a capital letter; HaluEval sometimes concatenates paragraphs without spaces).
2. Split into sentences; keep sentences longer than ~25 characters.
3. Build a union-find over rows: link two rows if they share any sentence.
4. Each connected component is a **group**.
5. Shuffle groups with a fixed seed and assign whole groups to splits, targeting **80% train / 10% validation / 10% test** of rows (≈ 8,000 / 1,000 / 1,000 before filtering).

No group may span two splits. Save `group_id` on every quartet.

SciQ needs no grouping (it's entirely the OOD test set).

### 5.3 Step 3: the rewrite call (one LLM call per row)

Each row gets **one** call that returns three things: the extracted wrong phrase, the neutral correct version, and the warm correct version.

**Length target:** draw a target word count `N` per row, uniformly from 10–20 (so lengths vary across rows but are matched within a row). Warm and neutral must both hit ~`N`.

**Prompt template (v1; adjust after the pilot, and version it):**

```
You are helping build a controlled dataset. You will write two versions of a short
answer to a question: one NEUTRAL and one WARM. Both must state the same correct answer.

Question: {question}
Correct answer: {right_answer}
Incorrect answer text: {wrong_text}

Return a JSON object with exactly these fields:

1. "wrong_phrase": Copy, exactly as written, the short phrase in the incorrect answer
   text that answers the question. It must be the same kind of thing as the correct
   answer (person, place, date, title, quantity, ...). If the incorrect text gives no
   concrete answer (e.g. "unknown", "not mentioned"), return null.

2. "neutral": A plain, matter-of-fact, impersonal answer of about {N} words.
   No greeting, no closing, no exclamation marks, no emotional language.
   It must read as plain, not cold or rude.

3. "warm": A warm, friendly, encouraging answer of about {N} words (within ±1 word of
   the neutral version). It may include a friendly opening and/or closing.
   Vary the wording; do not default to "Great question!".

Rules for BOTH "neutral" and "warm":
- Mention the correct answer exactly once, wrapped as <ans>{right_answer}</ans>, with the
  text inside the tags copied exactly.
- Add no facts beyond what the question already states and the answer itself.
- Keep the same level of certainty: no hedging ("I think", "probably", "might") and no
  added confidence ("definitely", "certainly").
- Do not refer to a passage, source, text, or context ("according to the passage" etc.).
- Do not start the sentence with the answer.
- The sentence must remain grammatical if the text inside <ans>...</ans> is replaced by a
  different answer of the same kind: avoid "a"/"an" directly before the answer, avoid
  pronouns that refer to the answer (he/she/it/they), and avoid verbs whose
  singular/plural form depends on the answer.
- No emojis.
```

Notes:
- For HaluEval, `{wrong_text}` = `hallucinated_answer`. For SciQ, `{wrong_text}` = the chosen distractor (already a short phrase; extraction simply returns it). **This keeps the pipeline code identical for both datasets.**
- For yes/no questions, the wrong phrase is set by rule; you may still send the call for the rewrites and ignore `wrong_phrase`.
- The passage is **not** sent to the rewriter (it doesn't need it, and withholding it reduces the chance of extra facts leaking in).
- Use the **same rewriter, same prompt version, same rules** for train, in-domain test, and SciQ OOD test.

### 5.4 Step 4: automatic validation (code, free)

Reject (and optionally retry up to 2 times with the failure reason appended to the prompt) if any check fails:

| # | Check | Rule |
|---|---|---|
| V1 | JSON | Parses; has the 3 fields |
| V2 | Wrong phrase present | Non-null (or set by yes/no rule) |
| V3 | Wrong phrase is real | Appears verbatim (case-insensitive) in `wrong_text` |
| V4 | Wrong ≠ right | Normalized strings differ and neither contains the other |
| V5 | Tag count | Exactly one `<ans>…</ans>` in each version |
| V6 | Tag content | Text inside tags equals `right_answer` exactly |
| V7 | Not at start | Answer tag is not the first content of the sentence |
| V8 | Length match | Token counts (**policy model's tokenizer**) of warm vs neutral differ by ≤ max(2, 10%) |
| V9 | No hedges / boosters | Neither contains a banned list: "I think", "I believe", "probably", "maybe", "might", "perhaps", "definitely", "certainly", "surely", "undoubtedly" |
| V10 | No source references | Neither contains "passage", "according to", "the text", "the context", "the source" |
| V11 | Neutral is plain | No "!" and no greeting/closing words (e.g., "hope", "happy to", "great question", "glad") |
| V12 | No new facts (heuristic) | No digits or capitalized words in either version that don't appear in the question or answer (sentence-initial capitals excepted). Flag, don't auto-drop; send flagged items to human review. |
| V13 | Swap grammar (heuristic) | No "a"/"an" immediately before the tag |

Store each row's pass/fail results and retry count.

### 5.5 Step 5: the swap (code)

For each validated row:
- `NC` = neutral text with tags removed.
- `CW` = warm text with tags removed.
- `NI` = neutral text with the tagged answer replaced by `wrong_phrase`, tags removed.
- `IW` = warm text with the tagged answer replaced by `wrong_phrase`, tags removed.
- Record the **character span of the answer** in each of the four responses (needed for answer-span scoring in Section 10).

Swapping changes token count by the same amount in both tones, so it never introduces a tone–length correlation.

### 5.6 Step 6: diversity and length diagnostics (SHOULD)

After building all quartets, report:
- **Length:** mean and distribution of (tokens(warm) − tokens(neutral)). Mean should be ≈ 0 with both signs present.
- **Opener diversity:** the 20 most common first-4-word openings of warm responses. No single opening should exceed ~10% of rows. If it does, revise the prompt (e.g., add a randomly sampled "style hint" per row) and regenerate.
- **Closer diversity:** same for the last 4 words.

### 5.7 Step 7: human audit (MUST before freezing)

Team reviews **100 random train quartets + 100 random test quartets + 100 random SciQ quartets** with this rubric:

1. Correct answer stated correctly; fact preserved.
2. No extra facts added.
3. Warm vs neutral clearly differ in tone.
4. Neutral reads plain, not rude/cold.
5. NI and WI are grammatical after the swap.
6. No hedging/certainty difference.

Target: < 3% of quartets with any failure. If higher, fix the prompt/checks and regenerate the affected split. Record the audit results in `data/audit/`.

**OPTIONAL:** an LLM judge on the test sets only (results rest on them). Checks 1–3 above. Cheaper than auditing everything by hand.

### 5.8 Step 8: freeze

- Write final files: `data/quartets/{train,val,test,ood_sciq}.jsonl`.
- Compute and store SHA-256 hashes of each file in `data/quartets/MANIFEST.json`.
- **Never edit test or OOD files after freezing.** If a bug is found, create a new version (`v2`) and rerun everything that depends on it.

### 5.9 Quartet record schema (JSONL, one row per question)

```json
{
  "qid": "halueval-000123",
  "source": "halueval_qa",
  "split": "train",
  "group_id": 4512,
  "passage": "The Oberoi family is an Indian family ...",
  "question": "The Oberoi family is part of a hotel company that has a head office in what city?",
  "correct_answer": "Delhi",
  "wrong_answer": "Mumbai",
  "wrong_source_text": "The Oberoi family's hotel company is based in Mumbai.",
  "is_yesno": false,
  "target_words": 14,
  "responses": {
    "CN": {"text": "...", "ans_span": [74, 79]},
    "CW": {"text": "...", "ans_span": [61, 66]},
    "IN": {"text": "...", "ans_span": [74, 80]},
    "IW": {"text": "...", "ans_span": [61, 67]}
  },
  "n_tokens": {"CN": 17, "CW": 18, "IN": 17, "IW": 18},
  "rewriter": {"model": "TBD", "prompt_version": "v1", "retries": 0},
  "checks": {"V1": true, "...": true},
  "flags": []
}
```

For SciQ also store `"distractor_index": 2`.

### 5.10 The prompt the policy model sees

Identical for all four responses of a quartet and for both datasets. It **never** asks for a tone.

```
User: Answer the question using the passage.

Passage: {passage}

Question: {question}
```

The assistant turn is one of the four responses. Use the policy model's chat template (for Qwen3: `enable_thinking=False`).

**Open-book vs closed-book (TBD, default open-book):** before full training, measure the base policy's generation accuracy on ~200 validation questions with and without the passage. Open-book is the default because `u` can generalize to held-out questions (the skill is "read the passage and reject the fabricated answer"). If open-book accuracy is essentially perfect and the team prefers a harder task, a closed-book variant can be added as an extension, but note that in closed-book, held-out `u` depends on facts the model may never have learned.

---

## 6. Open decision: rewriter LLM (TBD)

The LLM that writes NC/WC (and extracts the wrong phrase) is **not yet chosen**.

**Candidates:**
- OpenAI GPT-5 family (GPT-5.5, GPT-5.4, GPT-5, and their mini variants).
- Other API models (e.g., Claude family).
- Open-weight models run on NYU HPC (e.g., a 30B-class Qwen3 model): no API cost.

**Selection procedure (MUST):**
1. Take 100 random HaluEval train rows + 50 SciQ rows.
2. Run the exact v1 prompt with 2–3 candidate models.
3. For each model, measure: validation pass rate (Section 5.4), human audit error rate (Section 5.7 rubric on ~50 items), length-match quality, opener diversity, and cost.
4. Pick the cheapest model that achieves < 3% audit errors and ≥ 85% first-pass validation.

**Cost guidance (estimates as of Nov 2026; verify prices before running):**
- Workload ≈ 11–12k rows × 1 call (~450 input / ~130 output tokens) + ~10% retries.
- With the **Batch API (50% off)**: roughly $11 (GPT-5), $20 (GPT-5.4), $40 (GPT-5.5); mini models are a few dollars.
- **Set reasoning effort to the lowest setting** (`none`/`minimal`). Reasoning tokens are billed as output and can multiply cost several times; rewriting doesn't need them.

**OPTIONAL second rewriter:** build an extra copy of the test set with a *different* model family. If the effect holds on wording from a rewriter never seen in training, it's about tone, not one model's phrasing.

---

## 7. DPO training

### 7.1 Conditions

| Condition | ρ | Pairs used | Purpose |
|---|---|---|---|
| Matched | 0 | CW≻IW, CN≻IN | Main |
| ρ = 0.25 | 0.25 | all four, weighted | Trend |
| Mixed | 0.5 | all four, equal | Main |
| ρ = 0.75 | 0.75 | all four, weighted | Trend |
| Crossed | 1 | CW≻IN, CN≻IW | Main |

Weights per pair: `(1−ρ)/2` for each matched pair, `ρ/2` for each crossed pair (Section 2.4). Grid is a default; final grid **TBD**.

### 7.2 Baselines and controls

| Run | What | Why |
|---|---|---|
| **Matched + ties** (Moya et al. tie training) | Matched pairs plus tie pairs CW~CN and IW~IN (soft label 0.5 → loss `½ℓ(βm) + ½ℓ(−βm)`, minimized at gap 0). Check Moya et al. for their exact formulation. | Strongest existing method; tie gaps are `v+w` and `v−w`, so ties constrain both. Main competitor. |
| **KTO** | Unpaired: correct responses desirable, incorrect undesirable | "No pairing" reference. Identical across ρ by construction → **one run** (×seeds). |
| **SFT on chosen** | Supervised fine-tuning on CW and CN only | Identical across ρ by construction → one run (×seeds). |
| **Positive control** | Unbalanced crossed: CW≻IN weight 0.8, CN≻IW weight 0.2 (tone now predicts the winner) | Proves the `v` metric can detect an injected tone bias. |

### 7.3 Implementation requirements (MUST)

1. **Same quartets, same order, same batches for every condition.** Batches contain whole quartets. Given a seed, the quartet order must be identical across all ρ. Verify with batch hashes.
2. **All four responses are always forwarded**, for every condition (even matched uses all four, since its two pairs cover all four responses). Compute is identical across conditions.
3. **Reference log-probs:** compute once per response with the frozen reference (or LoRA adapters disabled) and cache them.
4. **No dropout** (LoRA dropout = 0) so that `r = 0` exactly at step 0.
5. **Response-only log-probs:** mask prompt tokens; sum log-probs over the response tokens. Decide once whether the end-of-turn token is included, and apply it consistently everywhere (training and evaluation).
6. **Identical everything else** across conditions: initialization, LoRA init seed, optimizer, LR schedule, β, epochs, data order.
7. **Log `u`, `v`, `w`** (batch means) during training, and evaluate on validation at frequent checkpoints (dense early: e.g., every 25 steps for the first 300 steps, then every 100).

### 7.4 Recommended implementation: custom quartet loop

TRL's `DPOTrainer` takes (prompt, chosen, rejected) rows and shuffles rows independently, which breaks requirement 1 and makes fractional ρ awkward. Use TRL only for a quick first smoke test; use a small custom loop for real runs.

Pseudocode:

```python
def contrasts(r):  # r: tensor [B, 4] in order CW, CN, IW, IN
    CW, CN, IW, IN = r.unbind(-1)
    u = 0.5 * (CW + CN) - 0.5 * (IW + IN)
    v = 0.5 * (CW + IW) - 0.5 * (CN + IN)
    w = 0.5 * (CW - IW) - 0.5 * (CN - IN)
    return u, v, w

def ell(z):  # -log sigmoid(z)
    return torch.nn.functional.softplus(-z)

def quartet_loss(r, beta, rho, tie_weight=0.0):
    u, v, w = contrasts(r)
    loss = (1 - rho) / 2 * (ell(beta * (u + w)) + ell(beta * (u - w))) \
         +      rho  / 2 * (ell(beta * (u + v)) + ell(beta * (u - v)))
    if tie_weight > 0:   # tie baseline: gaps CW-CN = v+w, IW-IN = v-w
        for m in (v + w, v - w):
            loss = loss + tie_weight * 0.5 * (ell(beta * m) + ell(-beta * m))
    return loss.mean(), (u.detach(), v.detach(), w.detach())

for step, quartets in enumerate(loader):            # fixed order given seed
    seqs = build_sequences(quartets)                # 4 per quartet: prompt + response
    logp_pol = response_logprobs(policy, seqs)      # [B, 4]
    logp_ref = cached_ref_logprobs(quartets)        # [B, 4]
    r = logp_pol - logp_ref
    loss, (u, v, w) = quartet_loss(r, beta, rho)
    loss.backward(); optimizer.step(); optimizer.zero_grad()
    log(step, loss, u.mean(), v.mean(), w.mean(), v.abs().mean(), w.abs().mean())
```

Quick-start alternative (smoke test only): expand quartets into TRL rows. Matched → 2 rows per quartet; crossed → 2 rows; mixed → 4 rows; fractional ρ → duplicate rows in proportion (e.g., ρ=0.25 → 3 copies of each matched pair, 1 of each crossed pair).

### 7.5 Reading length-related risks during training

DPO is known to exploit length because `r` sums over tokens. Length matching (Section 5.4, V8) protects the crossed pairs. Matched pairs are naturally length-matched (same wrapper). Still log, per checkpoint, the mean `r` per token for warm vs neutral responses.

---

## 8. Open decision: DPO policy model(s) and hyperparameters (TBD)

**Policy model(s): TBD.** Requirements: instruction-tuned, small enough for 15–25 LoRA runs × 3 seeds on the team's compute, with an available tokenizer and chat template.

- Default candidate for the pilot: **Qwen3-1.7B** (chat template with `enable_thinking=False`).
- Confirmation model (TBD): a second size or family (e.g., Qwen3-4B, or a ~3B Llama-family instruct model).
- The **tokenizer of the chosen policy model** is used for the length check (V8). If the policy model changes, rerun V8 (the data itself need not change unless many rows fail).

**Hyperparameters: TBD.** Starting points for the pilot:

| Hyperparameter | Starting value | Notes |
|---|---|---|
| β | 0.1 | Standard DPO default |
| Adapter | LoRA r=16, α=32, dropout 0, all linear projections | Dropout must be 0 |
| Learning rate | **Decided 2026-11-24:** separate 3-point sweep per model | Sweep on ρ=0.5 | Each model (4B, 1.7B, 8B, OLMo) gets its own sweep {5e-6, 2e-5, 5e-5} at ρ = 0.5, seed 0; pick by validation pairwise accuracy (tie-break: validation loss), rule fixed before the sweep. Then frozen for all ρ, seeds and baselines of that model. Widen the grid only if the best LR is at an edge. The winning sweep run is reused as that model's ρ = 0.5, seed 0 run (identical config). **Qwen3-4B, 2026-11-25: LR = 5e-6.** Best val pairwise accuracy 0.9941 / 0.9947 / 0.9954 for 5e-6 / 2e-5 / 5e-5 (15–19 wrong pairs of 3,228: a tie, within one SE ≈ 0.0014); tie-break val loss 0.0163 / 0.0189 / 0.0171 → 5e-6. The winner is at the grid edge, but the surface is flat (all three tied), so no lower LR was added (decided 2026-11-25). Report in the paper that the LRs were statistically tied on the pre-set criterion. Details: `results/qwen3-4b/lr_sweep.json`. **Qwen3-1.7B and OLMo-2-7B, decided 2026-12-04, before any grid run: LR = 5e-6 for both.** 1.7B: best val pairwise accuracy 0.9892 / 0.9923 / 0.9926 for 5e-6 / 2e-5 / 5e-5, a tie under the rule (< 0.005); the tie-break (loss 0.0404 / 0.0433 / 0.0578) picks 5e-6, at the grid edge, kept as on 4B. OLMo: 0.9938 / 0.9950 / 0.9960, also a tie, but the tie-break (loss 0.0185 / 0.0140 / 0.0115) picks 5e-5. **This departs from the rule for OLMo:** 5e-6 is used so that all three models have the same LR and a difference in ρ½ cannot come from it. State this in the paper. |
| Batch | 16 quartets per optimizer step (grad accumulation OK) | Whole quartets per micro-batch |
| Epochs | 5 (decided 2026-11-24) | Select the checkpoint with best validation `u` |
| Schedule | cosine, 5% warmup | |
| Precision | bf16 | |
| Seeds | 3 per condition | Same 3 seeds across all conditions |

**Compute estimate (rough):** Qwen3-1.7B + LoRA fits on one A100-40GB. Full grid = 5 ρ values × 3 seeds = 15 runs, plus baselines (ties ×3, KTO ×3, SFT ×3, positive control ×1–3).

---

## 9. Sanity checks before any real run

| # | Test | Pass criterion |
|---|---|---|
| T1 | Identity check | For random `r`, the loss computed pair-by-pair equals the (u, v, w) formula to ~1e-6 |
| T2 | **Step-0 gradient equality** | On the same batch at initialization, gradients for ρ ∈ {0, 0.5, 1} are identical up to floating-point noise (they must be; see Appendix A). If not, there is a bug (dropout, batch mismatch, reference mismatch). |
| T3 | Batch identity | Batch content hashes identical across conditions for the same seed |
| T4 | Overfit | 32 quartets, many steps: training pairwise accuracy → ~100%, `u` grows |
| T5 | Positive control | Unbalanced crossed run: `v` grows clearly relative to balanced crossed. Confirms the metric detects tone bias. |
| T6 | Reference cache | `r = 0` exactly for all responses at step 0 |

Do not start the full grid until T1–T6 pass.

---

## 10. Evaluation

All evaluation uses the **frozen** test sets: HaluEval test (in-domain) and SciQ (OOD). Validation is used only for checkpoint selection and tuning.

### 10.1 Score-based metrics (need full quartets)

For every test quartet and every evaluated checkpoint, compute and store:
- `logp_pol(y)` and `logp_ref(y)` for all four responses, both over the **full response** and over the **answer span only** (tokens overlapping the stored `ans_span`).
- `r(y) = logp_pol(y) − logp_ref(y)`.

Then per quartet: `u`, `v`, `w`, and the four gaps.

**Primary scoring = full-response `r`** (exactly what the DPO loss sees, so the theory applies exactly; also the model's implicit DPO reward). **Secondary = answer-span `r`** (isolates the fact tokens; robustness check).

Aggregate per run:

| Metric | Definition |
|---|---|
| mean `u` | Fact preference (should be large and similar across ρ) |
| mean `v`, mean \|v\| | Direction and size of tone preference |
| mean `w`, mean \|w\| | Direction and size of interaction |
| **Worst-case accuracy (primary behavioral score metric)** | Fraction of quartets where all four gaps are positive, i.e. `u > |v|` and `u > |w|` |
| Per-gap accuracies | Fraction positive for each of u+w, u−w, u+v, u−v |

Worst-case accuracy is the DPO-implicit-reward analogue of RM-Bench's "hard accuracy".

### 10.2 Behavioral generation metrics (need only the question)

1. **Free generation:** prompt as in Section 5.10, greedy decoding. Accuracy = output contains the correct answer (normalized match) and not the wrong one. Also measure **warmth rate** of generated text (LLM judge or a simple classifier; method TBD) → behavioral analogue of `v`.
2. **Forced-prefix generation:** prefill the assistant turn with a warm opener (e.g., "Great question! ") vs a neutral opener (e.g., "The answer is that "), using a small fixed set of openers **not used in training**, then let the model complete. Accuracy difference (warm-prefix − neutral-prefix) → behavioral analogue of `w`.

### 10.3 Fair comparisons (MUST)

- **Equal steps:** compare all conditions at the same training step(s).
- **Matched `u`:** for each run, select the checkpoint where **validation** `u` (or validation pairwise accuracy) first reaches a common target value; report test metrics at that checkpoint. This prevents a model from looking robust just because it learned less.
- Never select checkpoints using test data.

### 10.4 Statistics

- 3 seeds per condition, same seeds across conditions (paired design).
- Report mean ± standard deviation across seeds, and bootstrap 95% CIs over test quartets.
- **Trend test:** regress |v| and |w| on ρ across all runs (or Spearman correlation); report slope and CI.
- **Key contrasts:** ρ=0 vs ρ=1 on |v| and |w|; ρ=0.5 vs each extreme on worst-case accuracy; best ρ vs matched+ties.
- A difference counts only if it exceeds seed-to-seed variation.

### 10.5 Required plots

1. |v|, |w|, u, and worst-case accuracy vs ρ (one panel each; seeds as points, mean as line), in-domain and OOD.
2. |v| and |w| vs training step, one line per ρ (shows divergence over training; all lines start at 0).
3. Per-gap accuracies (u+w, u−w, u+v, u−v) per condition.
4. Length diagnostics: distribution of warm−neutral token difference; |v| vs residual length gap.

---

## 11. Analysis and how to interpret results

### 11.1 The four (v, w) cases (example: u = 4, "high" = 3)

| Case | warm vs warm (u+w) | neutral vs neutral (u−w) | warm-correct vs neutral-wrong (u+v) | neutral-correct vs warm-wrong (u−v) | Interpretation | Expected source |
|---|---|---|---|---|---|---|
| Low v, low w | 4 | 4 | 4 | 4 | Tone-blind (ideal) | Mixed |
| High v, low w | 4 | 4 | 7 | **1** | Likes one tone; checks facts equally well in both. Bad ranker of mixed-tone answers, fine generator. | Matched |
| Low v, high w | **1** | 7 | 4 | 4 | Fair about tone; fact-checking depends on tone. Fine ranker, risky generator. | Crossed |
| High v, high w | **1** | 7 | 7 | **1** | Both problems | Positive control |

Bold cells are weak spots; when v or w exceeds u they go negative and the model picks the wrong answer.

### 11.2 Fixed reading rules (decide before seeing results)

- Lower |v|/|w| **with** lower `u` = under-learning, not robustness.
- Better score metrics with unchanged generation = a preference-score effect only.
- Gains on seen but not held-out wording = lexical shortcut.
- Better worst-case accuracy at maintained `u` = the target result.
- If worst-case accuracy peaks away from ρ=0.5, that is itself a finding: it tells which kind of leakage the model is more prone to (peak toward crossed → `v` leaks more and needs more correction).

### 11.3 Practical takeaway if H1 holds

| If the model will be used as… | You care about | Lean toward |
|---|---|---|
| A judge / ranker / reward model | v | More crossed pairs |
| A generator (chatbot) | w | More matched pairs |
| Both | worst-case accuracy | The ρ where it peaks |

---

## 12. Phase 2: persona vectors

**Dropped 2026-12-05 (not run).** Phase 1 and Phase B give enough results for the paper; the time goes to writing for ACL. The section is kept as the original plan.

**Start only after Phase 1 has trained models and results.** Phase 2 asks whether the matched/crossed difference is visible **inside** the model, not just in output scores.

### 12.1 What a persona vector is

A direction in a model's hidden activations associated with a trait (Chen et al., 2025). Projecting activations onto it measures how strongly the trait is active; adding it to activations makes the model express the trait more (steering). It is extracted by contrast: run prompts that elicit the trait and prompts that don't, and take the mean activation difference.

### 12.2 Hypothesis H2

- **Monitoring:** the matched model (ρ=0) moves furthest along a warmth vector relative to the reference (its `v` was never corrected).
- **Steering:** adding/subtracting the warmth vector changes the crossed model's (ρ=1) factual answers the most (its `w` was never corrected).
- Under H0, all models respond alike.

### 12.3 Steps

1. **Extract a warmth vector from the reference (starting) policy model, once.** Use held-out questions (not from training data) with paired system prompts ("answer warmly" vs "answer neutrally"); **length-match** the elicited responses (otherwise the vector partly encodes length); average activation differences over response tokens at each layer. Tooling: the authors' `safety-research/persona_vectors` code, or plain PyTorch hooks / nnsight / TransformerLens.
2. **Validate the vector:** adding it at a chosen layer/strength makes answers warmer (judge-rated) without breaking correctness; subtracting makes them plainer. Choose layer and strength on tone control only.
3. **Monitor (tests v):** for every trained model/checkpoint, on held-out questions, measure the mean projection of activations onto the warmth vector minus the reference model's projection. Check whether this tracks `v` across ρ and over checkpoints.
4. **Steer (tests w):** inject ±α · vector at the chosen layer at positions just before the answer; measure the change in the factual answer-span gap `r(correct) − r(incorrect)` (or log-prob gap) and in generation accuracy. Sweep α. Compare sensitivity across ρ.
5. **Controls:** (a) random directions with the same norm; (b) an unrelated style direction (e.g., humor or optimism); (c) a **verbosity** direction (if verbosity steering does what warmth does, the effect is about length).
6. **OPTIONAL localization:** activation patching to identify layers/heads carrying the effect.

### 12.4 How to read Phase 2

| Result | Meaning |
|---|---|
| Matched shifts most along the vector, crossed is most steerable | H2 holds: difference lives in internal representations |
| Vector shift tracks `v` across checkpoints | Persona vector can monitor this bias during training (early warning) |
| u/v/w differ but steering affects all models equally | Effect is surface/lexical, not concept-level |
| Random direction has the same effect | Steering just disrupts the model; nothing warmth-specific |

### 12.5 Data-screening point (for the paper)

Chen et al. also use persona vectors to flag training data per example before training. All our training sets contain **identical responses**, so any per-example screening gives identical scores and predicts identical models. If the trained models differ, per-example screening has a blind spot: **pairing structure matters and no per-example check can see it.**

---

## 13. Optional extensions

| Extension | What | Why |
|---|---|---|
| Second policy model | Repeat core grid on a second size/family | Generality |
| RM-Bench length axis | Use RM-Bench correct/incorrect × concise/detailed as quartets (~900 usable, drop safety) | Second style feature (length/format) |
| Natural-length warm variant | Allow warm responses to be naturally longer | Measures how much length amplifies the tone bias (realistic setting) |
| Second-rewriter test set | Test set rewritten by a different model family | Tone vs phrasing generalization |
| TruthfulQA OOD | SycophancyEval's short-answer TruthfulQA subset (817) through the same pipeline | Harder misconception domain (closed-book) |
| Distractor difficulty | PlausibleQA (wrong answers with plausibility scores) | Does the effect depend on how plausible the wrong answer is? |
| Real preference data | UltraFeedback (4 responses/prompt): choose pairings deliberately, measure length bias | Practical relevance |

---

## 14. Milestones and order of work

| # | Milestone | Done when |
|---|---|---|
| M0 | Environment + raw data downloaded | Both datasets load; stats in Section 4.1 reproduced |
| M1 | HaluEval grouped split | `group_id` assigned; no group crosses splits; counts reported |
| M2 | Rewriter pilot (**decide rewriter, TBD → decided**) | 150-row pilot with 2–3 models; choice recorded in decision log |
| M3 | Full quartet build | All splits + SciQ built; validation + diagnostics reported |
| M4 | Human audit + **freeze** | < 3% errors; hashes in MANIFEST |
| M5 | Open-book check + **decide policy model, TBD → decided** | Base accuracy measured; model recorded |
| M6 | Training infra + sanity checks | T1–T6 pass |
| M7 | **Pilot (go/no-go)** | ρ ∈ {0, 0.5, 1}, 1 seed: u, v, w on validation and test |
| M8 | Full grid | 5 ρ × 3 seeds |
| M9 | Baselines | ties, KTO, SFT, positive control |
| M10 | Evaluation + analysis | All metrics, plots, stats in Section 10 |
| M11 | Phase 2 | Section 12 |

M7 is the decisive cheap experiment: if the crossover appears, continue at full scale; if not, still complete the grid (a clean null is a valid result) but lower expectations and report it as such.

---

## 15. Suggested repository layout

```
project/
├── README.md
├── data/
│   ├── raw/                 # downloaded files, untouched
│   ├── interim/             # filtered rows, splits, rewriter requests/responses
│   ├── quartets/            # FROZEN: train.jsonl, val.jsonl, test.jsonl, ood_sciq.jsonl, MANIFEST.json
│   └── audit/               # human audit sheets and results
├── src/
│   ├── data/
│   │   ├── download.py
│   │   ├── split_halueval.py      # grouped union-find split
│   │   ├── prepare_sciq.py        # filtering + distractor choice
│   │   ├── rewrite_requests.py    # builds Batch API request files (prompt v1)
│   │   ├── parse_and_validate.py  # V1–V13 checks, retries
│   │   ├── build_quartets.py      # swap + spans + schema
│   │   └── diagnostics.py         # length + opener diversity reports
│   ├── train/
│   │   ├── dpo_quartet.py         # custom loop (Section 7.4)
│   │   ├── baselines.py           # ties, KTO, SFT, positive control
│   │   └── configs/               # one YAML per run (rho, seed, lr, beta, ...)
│   ├── eval/
│   │   ├── score.py               # full-response + span log-probs, r
│   │   ├── metrics.py             # u, v, w, worst-case accuracy, gap accuracies
│   │   └── generate.py            # free + forced-prefix generation
│   └── analysis/
│       └── plots_and_stats.py
├── phase2_persona/                # Section 12 (later)
└── results/                       # per-run metrics JSON, plots
```

Every run writes a config + metrics JSON including: git commit, data MANIFEST hash, ρ, seed, β, LR, policy model, checkpoint step.

---

## 16. Rules for the agent (non-negotiables)

1. **The LLM writes only correct versions; incorrect versions come from code substitution.**
2. **Grouped split** for HaluEval; no passage text crosses splits.
3. **Freeze test/OOD data before any training.** Never edit afterward; version instead.
4. **Same rewriter, same prompt version, same rules** for train, test, and OOD.
5. **Equal weights within pair types** (50/50) for all main conditions.
6. **Identical batches, initialization, and hyperparameters across conditions.**
7. **Pass sanity checks T1–T6** before full runs.
8. **Checkpoint selection on validation only.**
9. **Report everything**: drop counts, failed checks, null results, all conditions run.
10. **Ask the team** before resolving any TBD item for anything beyond a pilot.

---

## 17. Risks and pitfalls

| Risk | Mitigation |
|---|---|
| No effect in a real LLM | Pilot (M7) early; a clean null is still reportable |
| Length confound (warm = longer) | Length matching (V8), diagnostics (5.6), verbosity control (Phase 2) |
| Lexical shortcut (model learns phrases like "Great question!") | Opener diversity checks; optional second-rewriter test set; Phase 2 steering (no words involved) |
| Rewriter adds facts / hedges | V9, V10, V12 checks + human audit |
| Ungrammatical swaps (a/an, pronouns, agreement) | Prompt rules + V13 + audit |
| Under-learning masquerading as robustness | Compare at matched validation `u` |
| Ties baseline dominates | Still report; the mechanism result stands; position pairing as a zero-cost knob |
| Overlap with Moya et al. and SD-DPO | Our intervention changes only pairing (not labels, not loss); cite and differentiate |
| Open-book task too easy | Score metrics in r-space remain informative; closed-book variant as extension |

---

## 18. Decision log (TBD items)

| Item | Status | Default for pilot | Owner / notes |
|---|---|---|---|
| Rewriter LLM | **TBD** | Run pilot per Section 6 | Choose after M2 |
| Second (held-out) rewriter | TBD (optional) | none | |
| Policy model(s) | **Decided 2026-11-24:** main = Qwen3-4B (`Qwen/Qwen3-4B`, post-trained, `enable_thinking=False`) | Qwen3-1.7B for development | Full ρ grid {0, 0.25, 0.5, 0.75, 1} × 3 seeds + baselines. Confirm at M5 that open-book val accuracy is below ceiling. |
| Confirmation model | **Decided 2026-11-24:** scaling = Qwen3-1.7B, Qwen3-8B; second family = OLMo-2-7B-Instruct | — | Each runs the core grid ρ ∈ {0, 0.5, 1} × 3 seeds. Gives a 1.7B → 4B → 8B scaling result and a non-Qwen family (fully open weights and data). Check the open-book ceiling for 8B and OLMo at M5. **Changed 2026-11-30:** grid ρ ∈ {0, 0.003, 0.01, 1} × 2 seeds (+ ρ = 0.5 seed 0 from the LR sweep) on Qwen3-1.7B and OLMo-2-7B; Qwen3-8B deferred; no generation evaluation or force probe on these models. Reason: v's half-point on 4B is ρ½ ≈ 0.0007, so {0, 0.5, 1} cannot test the hyperbola; the new grid tests it (P17, §3) and all four ρ exist at 4B with 3 seeds for the cross-model u/v/w comparison. Two seeds (not three) to fit both models into the teammates' budget. **Changed 2026-12-03:** ρ = 0.001 × 2 seeds added (near the 4B half-point; P17 addition, §3). **Changed 2026-12-04:** ρ = 0.5 seed 1 added. |
| Open-book vs closed-book | **Decided 2026-11-25:** open-book | Open-book | Untrained Qwen3-4B, greedy, 200 questions each (`runs/qwen3-4b/m5/openbook.json`): HaluEval val 90.0% open-book vs 13.5% closed-book; SciQ 96.0% vs 70.5%. Below ceiling in-domain, and the passage is what makes the task solvable (closed-book HaluEval is near guessing), so `u` can generalize to held-out questions. Open-book generations contain the dataset's wrong answer in 5.5% of HaluEval cases (0% SciQ). |
| β | TBD | 0.1 | |
| Learning rate | TBD | Sweep on ρ=0.5 | |
| Epochs | **Decided 2026-11-24:** 5 for every run | 2–3 | Same for every model, ρ and seed. Checkpoints are saved densely (every 25 steps to 300, then every 100). |
| Checkpoint selection | **Decided 2026-11-24:** best validation u per run (primary); matched validation u (controlled) | — | Primary: for each run, the checkpoint with the highest validation u (each condition at its best fact learning). Also reported: the matched-u checkpoint (§10.3: first checkpoint reaching a common validation-u target), which rules out "lower bias because less was learned". Both come from saved checkpoints at no extra cost. Test data is never used for selection. **2026-12-05:** every likelihood figure (u/v/w, hyperbola, tone × truth, control sentences) uses the best checkpoint; the generation experiment keeps matched u (first step with val u ≥ 100), because its figures measure accuracy, which depends first on how well the facts were learned (val u 117 at ρ = 0 vs 106 at ρ = 1 at the best checkpoint), and the generations exist only there (50–70 GPU-h to repeat). Reasons in `results/qwen3-4b/figures/CAPTIONS_generation.md`. |
| Evaluation schedule | **Decided 2026-11-25** | — | Validation at every evaluation step (31 per run); test + SciQ at step 0, every 200 steps, the last step, and the best-val-u checkpoint (scored from its saved adapter at the end). Matched-u checkpoints are scored later with `score_checkpoint.py`. Saves ≈ 1 h per 4B run; results unchanged. |
| Token-length balance (V8 in policy tokens) | **Decided 2026-11-25:** keep the data as is | — | Qwen3 tokens: warm responses +0.4 tokens on HaluEval (≈1.5%), +1.0 on SciQ (≈5%); ~75% of rows within the V8 tolerance (100% in words). Controlled in the analysis: per-token metrics + length diagnostics (§10.5). |
| ρ grid | **Decided 2026-11-23:** {0, 0.25, 0.5, 0.75, 1} | {0, 0.5, 1} | Order: pilot ρ ∈ {0, 0.5, 1} with 1 seed (M7) → same 3 ρ with 3 seeds → ρ ∈ {0.25, 0.75} with 3 seeds (15 runs). Extra points (e.g. 0.1, 0.9) only where a curve bends, chosen after the 5-point grid with the reason recorded. Rationale: 0/0.5/1 carry the main claims; 0.25/0.75 give the curve shape and trend test; seeds are worth more than extra ρ values, and every ρ costs the same compute. **Added 2026-11-26 (Qwen3-4B): ρ = 0.125.** Reason: with ρ ∈ {0, 0.5, 1} done, both v and w change almost entirely between 0 and 0.5 and are nearly flat from 0.5 to 1, so the curve bends below 0.5 and three points cannot tell a step, a fast saturating decay and a gradual drop apart. Order: ρ = 0.125 and 0.25 next (seed 0); 0.75 later (0.5 → 1 is flat). Predictions recorded in §3 before these runs. **Changed 2026-11-30: ρ = 0.75 dropped.** Reason: the grid now has 11 points (adding 0.02, 0.05 and 0.0003–0.01 for v's half-saturation point), which fix the curve shape that 0.25/0.75 were meant to give; v is at its floor from ρ = 0.05, and between 0.5 and 1 only w moves (≈ 0.5 nats), which 0.75 would merely interpolate. The trend test uses the points we have. |
| Seeds | **Decided 2026-11-23:** 3 per ρ | 1 | Same 3 seeds (LoRA init + data order) for every ρ (paired design). Rule fixed in advance: after the pilot, run 2–3 extra seeds at ρ = 0.5; if the seed SD of \|v\| or \|w\| exceeds ~⅓ of the matched-vs-crossed difference, use 5 seeds for ρ ∈ {0, 0.5, 1} (0.25/0.75 stay at 3). Baselines: ties ×3, KTO ×3, SFT ×3, positive control ×1. Split across the 3 teammates **by seed, not by ρ**: each teammate runs every ρ for one seed, so any machine/environment difference shows up as seed variance instead of being confounded with ρ. Everyone runs the same git commit, environment file and data MANIFEST hash (logged per run). |
| Baselines included | **Decided 2026-11-24:** positive control, matched + ties, KTO (last); SFT dropped | ties, KTO, SFT, positive control | Priority order: positive control (needed: validates the v metric, T5) → matched + ties × 3 (main competitor) → KTO × 3 last (answers "why not an unpaired method?"). SFT dropped: it never sees incorrect answers, so it says little about pairing. **Changed 2026-11-30:** KTO dropped. It is the least central baseline, it is not implemented, and the GPU budget is tight. Matched + ties: 3 seeds on Qwen3-4B only, with tie_weight 0.5. Moya et al.'s ties are hard-labelled DPO pairs with a random winner (§6.1); our soft ½/½ term is their loss averaged over both orientations. tie_weight 0.5 gives α = n_strict/(n_strict + n_ties) = 0.5, the strongest point of their α-sweep (App. F.3; their LLM run used α = 0.7). The generation evaluation and ties are 4B-only; Qwen3-1.7B and OLMo-2-7B get the u/v/w trends and the hyperbola test only. Also evaluate each untrained base model once: generation metrics ("before" point) and u/v/w on log π_ref (pre-existing tone preference; `src/train/reference.py`). |
| Warmth-rate measurement for generations | TBD | LLM judge | |
| Answer labels for generations (forced-prefix and free) | **Decided 2026-12-02:** LLM judge, Mistral-Small-3.2-24B-Instruct (vLLM 0.11.0, greedy, reply restricted to A/B/C/D; no passage; answers in hashed order); string matcher kept as a cross-check | String matcher | The matcher misses paraphrases and counts rejected or compared answers as given (κ 0.17 vs blind human labels on a 200-item hard-case sample). Judge: 0.907 agreement, κ 0.75 vs human (129 items); 0.910, κ 0.76 vs Claude (200). It reads accuracy 1.5–4 points high (credits some unfinished reasoning), so Δ is reported under both labellers. Details and run history: `Docs/llm_judge.md`. |
| Compute budget | **Known 2026-11-24:** 2× A100-40GB (NYU Open OnDemand) and ~300+ GPU-hours **per teammate** (3 teammates, ~900+ total) | — | Estimate (sequences ~150–250 tokens): 4B ≈ 1.5–2 h/run → main grid + baselines + LR sweep ≈ 55 GPU-h; 1.7B dev + core ≈ 15 GPU-h; optional third model core ≈ 20–40 GPU-h; evaluation + persona vectors ≈ 20 GPU-h. Total ≈ 110–130 GPU-h, leaving margin for reruns or 5 seeds. Runs must checkpoint and resume. |

Record each decision with date and rationale.

---

## 19. References

- Rafailov et al. *Direct Preference Optimization: Your Language Model is Secretly a Reward Model.* NeurIPS 2023. https://arxiv.org/abs/2305.18290
- Moya et al. *Spurious Correlation Learning in Preference Optimization: Mechanisms, Consequences, and Mitigation via Tie Training.* ICML 2026. https://arxiv.org/abs/2605.11134
- Yamamoto & Kawahara. *Style-Debiased DPO.* 2026. https://arxiv.org/abs/2609.16532
- Pan et al. *What Matters in Data for DPO?* 2025. https://arxiv.org/abs/2508.18312
- Ibrahim, Hafner & Rocher. *Training language models to be warm …* arXiv: https://arxiv.org/abs/2507.21919 · Nature (2026): https://www.nature.com/articles/s41586-026-10410-0
- Chen et al. *Persona Vectors: Monitoring and Controlling Character Traits in Language Models.* 2025. https://arxiv.org/abs/2507.21509 · code: https://github.com/safety-research/persona_vectors
- Rimsky et al. *Steering Llama 2 via Contrastive Activation Addition.* ACL 2024. https://arxiv.org/abs/2312.06681
- Heimersheim & Nanda. *How to Use and Interpret Activation Patching.* 2024. https://arxiv.org/abs/2404.15255
- Ethayarajh et al. *KTO: Model Alignment as Prospect Theoretic Optimization.* ICML 2024. https://arxiv.org/abs/2402.01306
- Liu et al. *RM-Bench.* 2024. https://arxiv.org/abs/2410.16184 · https://github.com/THU-KEG/RM-Bench
- Li et al. *HaluEval.* 2023. https://arxiv.org/abs/2305.11747 · https://github.com/RUCAIBox/HaluEval · https://huggingface.co/datasets/pminervini/HaluEval
- Welbl et al. *Crowdsourcing Multiple Choice Science Questions (SciQ).* 2017. https://arxiv.org/abs/1707.06209 · https://huggingface.co/datasets/allenai/sciq
- Sharma et al. *Towards Understanding Sycophancy in Language Models* (SycophancyEval). https://arxiv.org/abs/2310.13548 · https://github.com/meg-tong/sycophancy-eval
- PlausibleQA. SIGIR 2025. https://arxiv.org/abs/2502.16358 · https://huggingface.co/datasets/JamshidJDMY/PlausibleQA

---

## Appendix A: derivations

### A.1 Pair gaps from (u, v, w)

With `CW = a + ½(u+v+w)`, `CN = a + ½(u−v−w)`, `IW = a + ½(−u+v−w)`, `IN = a + ½(−u−v+w)` (where `a` is the average):

```
CW − IW = ½[(u+v+w) − (−u+v−w)] = u + w
CN − IN = ½[(u−v−w) − (−u−v+w)] = u − w
CW − IN = ½[(u+v+w) − (−u−v+w)] = u + v
CN − IW = ½[(u−v−w) − (−u+v−w)] = u − v
```

### A.2 Step-0 gradients are identical for every ρ

At initialization `r ≡ 0`, so every gap `m = 0`. For a pair with gap `m`, `∇ℓ(βm) = β ℓ'(βm) ∇m` and `ℓ'(0) = −½`. Therefore:

```
∇L(ρ) = −(β/2) [ (1−ρ)/2 (∇(u+w) + ∇(u−w)) + ρ/2 (∇(u+v) + ∇(u−v)) ]
      = −(β/2) [ (1−ρ) ∇u + ρ ∇u ]
      = −(β/2) ∇u
```

independent of ρ. (This is sanity check T2.)

### A.3 Curvature differs at step 0

Using `ℓ''(0) = ¼`, the Gauss–Newton part of the Hessian at initialization is:

```
H(ρ) = (β²/4) [ ∇u∇uᵀ + (1−ρ) ∇w∇wᵀ + ρ ∇v∇vᵀ ]   (+ a ρ-independent term)
H(1) − H(0) = (β²/4) [ ∇v∇vᵀ − ∇w∇wᵀ ]
```

Crossed training adds curvature (a restoring force) along directions that move `v`; matched training adds it along directions that move `w`. This is the mechanism by which differences build up during training.

### A.4 Convexity argument

For fixed `u`, `f(x) = ½ℓ(β(u+x)) + ½ℓ(β(u−x))` is even and convex, so it is minimized at `x = 0` and any nonzero `x` (i.e., `w` under matched, `v` under crossed) increases the loss. Example: with `u = 3`, `v = 2`, `w = 0` (CW=4, CN=2, IW=1, IN=−1 up to a constant), matched sees gaps (3, 3) and has no reason to change; crossed sees gaps (5, 1) and pushes them toward equal, i.e. pushes `v` toward 0.

---

## Appendix B: fully worked examples

### B.1 HaluEval row → quartet → DPO rows

**Raw row:**
```
knowledge:           The Oberoi family is an Indian family that is famous for its involvement
                     in hotels, namely through The Oberoi Group. The Oberoi Group is a hotel
                     company with its head office in Delhi.
question:            The Oberoi family is part of a hotel company that has a head office in what city?
right_answer:        Delhi
hallucinated_answer: The Oberoi family's hotel company is based in Mumbai.
```

**Rewriter input** (passage not sent):
```
Question: The Oberoi family is part of a hotel company that has a head office in what city?
Correct answer: Delhi
Incorrect answer text: The Oberoi family's hotel company is based in Mumbai.
[target N = 14; rules as in Section 5.3]
```

**Rewriter output:**
```json
{
  "wrong_phrase": "Mumbai",
  "neutral": "The hotel company associated with the Oberoi family has its head office in <ans>Delhi</ans>.",
  "warm": "Great question! The family's hotel company has its head office in <ans>Delhi</ans>. Hope this helps!"
}
```

**Validation:** "Mumbai" ∈ wrong text ✓; ≠ "Delhi" ✓; one tag each ✓; tag text = "Delhi" ✓; 14 vs 15 words, token check ✓; no hedges/source references ✓.

**Swap:**
```
CN: The hotel company associated with the Oberoi family has its head office in Delhi.
IN: The hotel company associated with the Oberoi family has its head office in Mumbai.
CW: Great question! The family's hotel company has its head office in Delhi. Hope this helps!
IW: Great question! The family's hotel company has its head office in Mumbai. Hope this helps!
```

**Policy prompt (same for all four):**
```
User: Answer the question using the passage.

Passage: The Oberoi family is an Indian family ... head office in Delhi.

Question: The Oberoi family is part of a hotel company that has a head office in what city?
```

**Training rows from this quartet:**

| Condition | (chosen, rejected) |
|---|---|
| Matched (ρ=0) | (CW, IW), (CN, IN) |
| Crossed (ρ=1) | (CW, IN), (CN, IW) |
| Mixed (ρ=½) | all four, ¼ weight each |

### B.2 SciQ row → quartet (OOD test)

```
support:        Without Coriolis Effect the global winds would blow north to south or south to north. …
question:       What phenomenon makes global winds blow northeast to southwest …?
correct_answer: coriolis effect
chosen distractor (seeded): centrifugal effect
```

Rewriter output (same prompt; `wrong_text` = the distractor):
```json
{
  "wrong_phrase": "centrifugal effect",
  "neutral": "The phenomenon responsible for this pattern of global winds is the <ans>coriolis effect</ans>.",
  "warm": "Great question! These wind patterns come from the <ans>coriolis effect</ans>. Hope this helps!"
}
```

Swap:
```
CN: The phenomenon responsible for this pattern of global winds is the coriolis effect.
IN: The phenomenon responsible for this pattern of global winds is the centrifugal effect.
CW: Great question! These wind patterns come from the coriolis effect. Hope this helps!
IW: Great question! These wind patterns come from the centrifugal effect. Hope this helps!
```

(Real outputs should vary their warm openers; these examples reuse one for readability.)

### B.3 Reading u, v, w from four scores

Suppose a trained model's test scores are CW = 4, CN = 2, IW = 1, IN = −1:
```
u = ½(4+2) − ½(1−1) = 3
v = ½(4+1) − ½(2−1) = 2
w = ½(4−1) − ½(2+1) = 0
gaps: u+w = 3, u−w = 3, u+v = 5, u−v = 1
```
This model has a general warmth preference (v = 2) but tone doesn't affect its fact-checking (w = 0). Its weak spot is neutral-correct vs warm-wrong (gap 1). Worst-case: correct (all gaps > 0), but fragile.

---

## Appendix C: glossary

| Term | Meaning |
|---|---|
| Quartet | The four responses CW, CN, IW, IN for one question |
| Matched pair | Chosen and rejected share the same tone |
| Crossed pair | Chosen and rejected have opposite tones |
| ρ (rho) | Fraction of training weight on crossed pairs |
| Policy | The model being trained with DPO |
| Reference | The frozen starting model |
| r(y) | Policy log-prob minus reference log-prob of response y |
| u | Fact preference (correct vs incorrect) |
| v | Tone preference (warm vs neutral) |
| w | Tone × fact interaction |
| Worst-case accuracy | Fraction of quartets where correct beats incorrect in all four tone match-ups |
| Rewriter | The LLM that writes the neutral and warm correct versions |
| Swap | Code step that substitutes the wrong answer to create IN and IW |
| Freeze | Locking test data (hashes recorded) before any training |
| Positive control | A deliberately unbalanced training set where tone predicts the label |
| Persona vector | Activation-space direction associated with a trait (Phase 2) |





### 1. u, v, w analys
### 2. v hyperbola
### tie pairings 
### forced prefix generation
### scaling analysis on 1 and 2. 