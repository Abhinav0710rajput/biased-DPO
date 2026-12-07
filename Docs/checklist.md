# Experiment checklist

Order of work for the DPO experiments. Decisions and their reasons are in `Docs/project_plan.md` §18;
this file is the to-do list with the exact commands. Tick items as they are done (with the date).

**Model lineup:** Qwen3-4B main (ρ ∈ {0, 0.02, 0.05, 0.125, 0.25, 0.5, 1} × 3 seeds, ρ ∈ {0.0003, 0.001, 0.003, 0.01} × 3 seeds, + baselines; 0.75 dropped 2026-11-30). Qwen3-1.7B
and OLMo-2-7B-Instruct (scaling + second family): ρ ∈ {0, 0.001, 0.003, 0.01, 0.5, 1} × 2 seeds (ρ = 0.5 seed 0 comes from the
LR sweep; changed 2026-11-30, 0.001 added 2026-12-03, 0.5 seed 1 added 2026-12-04, see Phase B); run by teammates in parallel with Phase A. Qwen3-8B deferred. **Qwen3-4B is finished first (Phase A); the other
models follow (Phase B) before the extras (Phase C).**

**Priorities (set 2026-11-30):**
1. Finish 4B: seeds 1–2 at ρ ∈ {0.0003, 0.001, 0.003, 0.01}. Done 2026-12-01 (all 11 ρ × 3 seeds; ρ½ 0.00077 val, 0.00078 test).
2. Forced-prefix generation analysis (4B): predictions P12 / P12-alt / P13 (plan §3).
   Labels: the string matcher misses paraphrases and counts mentioned or rejected answers, so an LLM judge
   (Mistral-Small-3.2-24B, vLLM, separate overlay) labels every completion; matcher = cross-check. Steps:
   Method, validation and run history: `Docs/llm_judge.md`.
   - [x] once, on the OOD node: `bash scripts/hpc/setup_judge_env.sh` (judge overlay + pinned vLLM env + ~48 GB weights; ends with the CPU preflight). Done 2026-12-02.
   - [x] judge the 200 hand-labelling items: `bash scripts/hpc/submit_judge.sh 2 01:00:00 judge-sample python ../eval/judge_gen.py --model qwen3-4b --sample`. Done 2026-12-02 (4th run final: no passage, letter-restricted, conservative engine).
   - [x] review: 129 items labelled blind by a human; `python src/analysis/judge_agreement.py`: judge vs human 0.907 (κ 0.75), matcher 0.341 (κ 0.17), Claude 0.946 (κ 0.86). Judged good enough 2026-12-02.
   - [x] timing: `bash scripts/hpc/submit_judge.sh 2 01:00:00 judge-time python ../eval/judge_gen.py --model qwen3-4b --all --limit-files 1 --limit 20000` (not saved), then the full run
         `bash scripts/hpc/submit_judge.sh 2 12:00:00 judge-all python ../eval/judge_gen.py --model qwen3-4b --all` (time limit / split from the timing). Done 2026-12-03 as two jobs, `--shard 0/2` and `1/2`: 28 files, 1,507,882 labels, none unparsed.
   - [x] analysis: `gen_eval.py --labels judge`, `gen_eval.py --labels matcher`, then `gen_compare.py`. Done 2026-12-03; outcomes in plan §3 (P12 ordering supported, P12-alt rejected, P13 warmth clause fails; the gap is non-answers, not wrong answers).
   - [x] (2026-12-04: D = 0.998, at the P22 boundary; outcome in plan §3) longer token limit (prediction P22, plan §3): continue only the completions cut off at 64 tokens, to 256 in total, then judge them. About 13–17 GPU-h.
         smoke test: `bash scripts/hpc/submit.sh a100 00:30:00 ext-smoke python ../eval/generate.py --model qwen3-4b --tone warm --runs rho1_lr5e-06_beta0.1_seed0 --limit 20 --extend-from gen --tag smoke256 --max-new 256`
         generation (one GPU per tone; resumes per checkpoint): `bash scripts/hpc/submit.sh a100 10:00:00 ext-warm python ../eval/generate.py --model qwen3-4b --tone warm --extend-from gen --tag ext256 --max-new 256`
         and the same with `06:30:00 ext-neutral` and `--tone neutral`
         then `rm -rf runs/qwen3-4b/gen_smoke256`, `bash scripts/hpc/collect_results.sh --model qwen3-4b`, and
         `bash scripts/hpc/submit_judge.sh 2 03:00:00 judge-ext python ../eval/judge_gen.py --model qwen3-4b --all --gen-dirs gen_ext256`
         warmth of the responses (SocioT = main measure, lexicon = cross-check), for `gen` and then `gen_ext256`:
         once: `source scripts/hpc/env.sh; singularity exec --overlay "$OVERLAY":ro "$SIF" bash -c "source /ext3/env.sh && HF_HUB_DISABLE_XET=1 HF_HOME=$HF_HOME hf download gpt2 config.json generation_config.json tokenizer.json tokenizer_config.json vocab.json merges.txt model.safetensors"`
         `bash scripts/hpc/submit.sh a100 04:00:00 sociot python ../eval/score_sociot.py --model qwen3-4b` (and `--gen-dir gen_ext256` after collect_results.sh)
         analysis: after pushing `results/`, `python src/analysis/gen_extended.py` (merges the labels, recomputes Δ, scores P22)
         figures kept (2026-12-04; 256 tokens, merged by `gen_labels.py`; captions in `results/qwen3-4b/figures/CAPTIONS_generation.md`): main text `tone_truth.py`, `gen_collateral.py`, `gen_gap_cloud.py`; appendix `tone_truth_rho.py`, `tone_truth_density.py`, `tone_truth_margins.py`, `gen_opener_robustness.py`, `gen_failure_modes.py`. The rest is in `figures/archive_gen/` (reasons in its README): `gen_eval.py` (also the numbers; `--max-new 64` reproduces the 64-token ones), `gen_training_shift.py`, `gen_warmth_layers.py`, `gen_warmth_scatter.py`
3. The v hyperbola: explain it on 4B only (force probe P14–P16 and mechanism:
   `Docs/v_hyperbola.md`), then test the fitted law on 1.7B and OLMo (P17). The same runs give the
   cross-model u/v/w analysis (scaling 1.7B → 4B, and Qwen vs OLMo). No generation and no force probe on these
   models. Phase B runs in parallel (teammates), so it is not blocked by 1–2.

**Fixed for every run:** β = 0.1, LoRA r = 16 / α = 32 / dropout 0 / all linear layers, 16 quartets per step,
5 epochs (≈ 2,025 steps), cosine schedule with 5% warmup, bf16. Evaluation on **val** at step 0, every 25 steps
to 300, then every 100 and the last step (31 points); **test and SciQ** at step 0, every 200 steps and the last
step, plus the best-val-u checkpoint at the end. Other checkpoints (matched u) are scored later from their saved
adapters with `score_checkpoint.py`. Settings: `configs/default.yaml` + `configs/models/<model>.yaml`.

**Checkpoint selection:** best validation u per run (primary); matched validation u (controlled comparison).
Test data is never used for selection.

**Splitting work between teammates:** by **seed**, not by ρ. Teammate 1 = seed 0, teammate 2 = seed 1,
teammate 3 = seed 2; each runs every ρ for their seed. Everyone uses the same git commit and environment;
each run records both (`config.json`) and refuses to start if the data differs from `data/quartets/MANIFEST.json`.

---

## Phase A: Qwen3-4B

### A0. Setup (each teammate)

- [ ] Log in to https://ood.burst.hpc.nyu.edu/ (NYU VPN off campus); open a terminal
- [ ] Clone the repo into scratch (`$SCRATCH/biased-dpo/...`), not home
- [x] Slurm account `ds_ga_1006_001-2026fa` by default since 2026-12-01 (1011 account nearly used up; set
      `HPC_ACCOUNT=ds_ga_1011-2026fa` to use it); partitions `c12m85-a100-1` (1 A100 per node, `submit.sh`) and
      `c24m170-a100-2` (2 A100s per node, `submit_pair.sh`: two runs at once, one per GPU) — set in `scripts/hpc/env.sh`
- [x] L4 partition `g2-standard-12` (1 L4 per node)
- [ ] Check that the Singularity image and overlay template paths marked TODO in `scripts/hpc/env.sh` exist
- [ ] `bash scripts/hpc/setup_env.sh` (once; builds the conda env from `requirements-train.txt`)
- [ ] `bash scripts/hpc/download_models.sh qwen3-4b qwen3-1.7b`
- [ ] Local (optional, CPU): `python3.12 -m venv .venv-train && .venv-train/bin/pip install -r requirements-train.txt`,
      then `.venv-train/bin/python -m pytest -q tests/` (12 tests, ~2 min)

### A0b. Smoke test (each teammate, after setup and after every code change)

- [ ] `bash scripts/hpc/submit.sh a100 01:00:00 smoke-4b python smoke.py --model qwen3-4b` (~15–25 min)
      → must print `ALL PASSED`. Runs the whole pipeline on the real model at small scale (masking, open-book,
      reference cache, T1/T2/T3/T6, two short training runs with a kill-and-resume, output checks, scoring a saved
      adapter) and projects time per full run and peak memory. Output in `runs_smoke/` (never mixed with `runs/`).
      Send the last ~30 lines of the log.
- [x] Locally on CPU with the tiny model: `python src/train/smoke.py --model tiny-debug` — 2026-11-25: ALL PASSED (25 checks)

### A1. Model checks (M5)

- [x] Masking check, all four models (tokenizer only): `python src/train/check_template.py --model qwen3-4b qwen3-1.7b qwen3-8b olmo2-7b`
      — 2026-11-24: all OK (response tokens + end-of-turn decode exactly; matches each chat template; answer spans covered)
- [x] Length check (V8) with the Qwen3 tokenizer: `python src/train/check_lengths.py --model qwen3-4b`
      — 2026-11-24: see "Open issue: token lengths" below
- [x] 2026-11-25 open-book (Qwen3-4B, 200 q): HaluEval val **90.0%** open / 13.5% closed; SciQ 96.0% / 70.5% → **keep open-book**
- [x] 2026-11-25 reference cache + untrained u/v/w (per token, val): u = +0.90, **v = −2.90**, w = −0.17 → the untrained model
      strongly disfavors warm wording (≈3× its correct-vs-incorrect preference). Cache rebuilt once more after the log-prob memory fix (`ref-4b` job).
- [ ] Open-book check **and** reference cache, as one job on a 2-A100 node:
      `bash scripts/hpc/submit_pair.sh 01:00:00 m5-4b python openbook.py --model qwen3-4b :: python reference.py --model qwen3-4b`
  - `runs/qwen3-4b/m5/openbook.json`: is the task too easy? Keep open-book if accuracy is clearly below ~90–95%.
  - `runs/qwen3-4b/reference/base_uvw.json`: the **untrained model's own u/v/w** (summed, per token, answer span)
    on val / test / SciQ. v > 0 means it already prefers warm wording. The cache is required by every training run.

### A2. Sanity checks (§9)

- [x] CPU, tiny random model: `pytest -q tests/` — 2026-11-25: 12 passed
      (T1 loss identity; T2 step-0 gradients identical across ρ, difference exactly 0; T3 batch hashes identical
      across ρ; T6 r = 0 exactly on training batches and against the reference cache; T4 overfit on 8 quartets;
      padding invariance; kill-and-resume reproduces the uninterrupted run)
- [ ] GPU, real model (after A1's reference cache): `bash scripts/hpc/submit.sh a100 00:30:00 sanity-4b python sanity.py --model qwen3-4b`
      → T1, T2, T3, T6 must PASS (`runs/qwen3-4b/m5/sanity.json`)
- [x] T4 overfit, 32 quartets: `python train.py --model qwen3-4b --rho 0.5 --limit-train 32 --max-steps 200 --set train.epochs=100`
      → training pairwise accuracy → ~100%, u grows (output in `runs_debug/`)
      — 2026-11-25 (LR 5e-5, A100-40GB): PASS. T6 = 0 at step 0; accuracy 1.00 by step 20; loss 0.693 → 0.0001;
      u 0 → ~110 (summed nats), |v| ~10–15; peak 20.3 GB (includes the step-0 eval at batch 32); 5.2–5.8 s/step.
      Gradient checkpointing must stay **on**: off ran out of memory even at 4 quartets per pass.
- [ ] T5 positive control (after the LR sweep, as part of A5)

### A3. Learning-rate sweep (pilot)

ρ = 0.5, seed 0, 5 epochs, LR ∈ {5e-6, 2e-5, 5e-5}. The first run is also the pilot: check time per step,
GPU memory, and that the curves look sane before submitting the rest.

Each LR is a separate, independent run (`runs/qwen3-4b/rho0.5_lr<LR>_beta0.1_seed0/`); nothing loops over them.

- [x] 2026-11-25 job 43016 (2-A100 node): LR 2e-5 and 5e-6 finished (5.5 s/step, ~4.2 h each; val worst-case
      accuracy 0.993 / 0.989, val u 143 / 111, |v| ≈ 14 for both). The node was then **shut down 20 min after GPU 1
      went idle**, killing 5e-5 at step ~90 → one idle GPU stops the whole node. Never queue a third run after a pair
      (`submit_lr_sweep.sh` does exactly that: don't use it). Pair only runs of equal length, or use `submit.sh`.
- [x] LR 5e-5, resumed on one GPU (job 43447, 4.5 h): finished.
- [x] Compare: `bash scripts/hpc/collect_results.sh`, push, then `python src/train/lr_sweep.py --model qwen3-4b`
      (anywhere with the results pulled; `--root runs` reads `runs/` directly). Rule: highest **validation pairwise
      accuracy** (best over evaluation steps); within 0.5 points → lower validation loss; winner at an edge → add
      one more LR beyond it. Writes `results/qwen3-4b/lr_sweep.json`.
      — 2026-11-25: **LR = 5e-6** (now the default in `configs/models/qwen3-4b.yaml`). Val pairwise accuracy
      0.9941 / 0.9947 / 0.9954 (5e-6 / 2e-5 / 5e-5) = a tie; val loss 0.0163 / 0.0189 / 0.0171 → 5e-6. At the grid
      edge, but the surface is flat, so no lower LR was added. Recorded in plan §18.
- [x] The winning run **is** the ρ = 0.5, seed 0 run: `rho0.5_lr5e-06_beta0.1_seed0` (keep it; don't rerun).
      The 2e-5 and 5e-5 runs are sweep-only (keep them in `results/` for the appendix).
- [ ] Seed-noise rule (§18): ρ = 0.5 with seeds 1 and 2 (part of A4 anyway; run these first) → decide 3 vs 5
      seeds for ρ ∈ {0, 0.5, 1}.

### Sharing results (everyone, after every job)

`bash scripts/hpc/collect_results.sh` copies the small results from `runs/` into `results/` (in git), then
`git add results && git commit -m "results: <what>" && git pull --rebase && git push`. Everyone's runs land in
`results/<model>/runs/`; see `results/README.md`.

### A4. Main runs (each teammate: their seed)

LR 5e-6 is the config default, so the commands need no `--lr`. Each run ≈ 4.2–4.5 h. Pair only runs of equal length
on a 2-A100 node (a node is shut down 20 min after either GPU goes idle):

- [ ] ρ = 0 and ρ = 1 together:
      `bash scripts/hpc/submit_pair.sh 06:00:00 4b-s<seed>-r0r1 python train.py --model qwen3-4b --rho 0 --seed <seed> :: python train.py --model qwen3-4b --rho 1 --seed <seed>`
- [x] ρ = 0.125 and ρ = 0.25 together, seed 0 (ρ = 0.125 added 2026-11-26: the curves bend below 0.5; predictions in plan §3).
  Done 2026-11-27: v and w already at their ρ ≥ 0.5 values (P1, P2 supported; outcome in plan §3).
- [x] ρ = 0 and ρ = 1, seeds 0, 1, 2. Done 2026-11-27 (P3 holds on all three; outcome in plan §3).
- [x] ρ = 0.02 and ρ = 0.05 together, seed 0 (added 2026-11-27: the transition is below 0.125; predictions P4, P5 in
  plan §3). Exploratory shape probe, not part of the 3-seed grid unless the shape matters for the paper.
  Done 2026-11-27: v already at the floor (P4 not supported), but w is graded (−2.3, −3.0). Seeds 1–2 are needed if
  the w shape goes in the paper.
  Seeds 1–2 done 2026-11-28: w −2.32 ± 0.10 (0.02), −3.09 ± 0.06 (0.05); replicates.
- [x] ρ = 0.125 and ρ = 0.25, seed 1 (done 2026-11-27)
- [x] ρ = 0.125 and ρ = 0.25, seed 2 (done 2026-11-28; the 4B β = 0.1 grid now has 3 seeds at every ρ of the main grid)
- [x] ρ = 0.0003 + 0.001 and ρ = 0.003 + 0.01, seed 0 (added 2026-11-28; predictions P10, P11 in plan §3): where v's
      hyperbola has its midpoint. Seeds 1–2 only where the shape matters. Seed 0 done 2026-11-30 (single ρ½ ≈ 0.0007
      fits all 11 ρ on val/test). Seeds 1–2 done at all four (2026-12-01; ρ½ 0.00077 val, 0.00078 test).
- [x] Force probe (added 2026-11-30; design + predictions P14–P16: `Docs/v_hyperbola_notes.md` §4): tiny matched-only vs
      crossed-only update from the same checkpoint, Δv on held-out; seed 0, ρ ∈ {0, 0.001, 0.003, 0.02, 0.25, 1},
      steps 0, 50, 100, 150, 200, 300, 500, 1000, 2025. One pair job (`4b-force`), ≈ 3 h.
      Done 2026-11-30 (job 47933): P15 supported, P14 partly, P16 fails as worded but net ≈ 0 within SE; outcome in
      `Docs/v_hyperbola_notes.md` §5. Report: `cd src/analysis && python force_probe_report.py --model qwen3-4b`.
- [x] Follow-up to the force probe (added 2026-11-30; design + predictions P18–P20 in `Docs/v_hyperbola_notes.md`
      §6): is the late rise of v at low ρ real, and is it Adam? One pair job (`4b-gap`, ≈ 3 h):
      `bash scripts/hpc/submit_pair.sh 05:00:00 4b-gap python ../eval/continue_train.py --model qwen3-4b --runs rho0.001_lr5e-06_beta0.1_seed0 ';' python ../eval/force_probe.py --model qwen3-4b --tag n1024 --n-train 1024 --chunks 16 --runs rho0.001_lr5e-06_beta0.1_seed0 rho0.02_lr5e-06_beta0.1_seed0 --steps 500 1000 2025 :: python ../eval/continue_train.py --model qwen3-4b --runs rho0.003_lr5e-06_beta0.1_seed0 ';' python ../eval/force_probe.py --model qwen3-4b --tag n1024 --n-train 1024 --chunks 16 --runs rho0.003_lr5e-06_beta0.1_seed0 rho0.25_lr5e-06_beta0.1_seed0 --steps 500 1000 2025`
      Done 2026-11-30 (job 47975): P18 fails (late drift ≈ 0), P19 inconclusive (plain-gradient arm diverged), P20
      partly; post hoc: ρ½ ∝ 1/τ, finite-time recovery. Report: `cd src/analysis && python followup_report.py`.
- [x] Seeds 1–2 at ρ = 0.0003 and 0.01 (seed 2 done 2026-11-30, seed 1 done 2026-12-01, job 49837):
      `bash scripts/hpc/submit_pair.sh 06:00:00 4b-lowrho-s<seed> python train.py --model qwen3-4b --rho 0.0003 --seed <seed> :: python train.py --model qwen3-4b --rho 0.01 --seed <seed>`
- [x] P21, training budget — **done 2026-12-02: supported** (ratio 2.88 val, 2.99 test; ρ 0.001 / 0.003 in jobs 51573 / 51574) (added 2026-11-30; design + predictions: `Docs/v_hyperbola_notes.md` §7.1, plan §3): 2-epoch runs
      at ρ ∈ {0, 0.001, 0.003, 0.01, 0.02, 1}, seed 0 (folders `…_seed0_ep2`). Three pair jobs, ≈ 2 h each:
      `bash scripts/hpc/submit_pair.sh 03:30:00 4b-ep2-a python train.py --model qwen3-4b --rho 0 --seed 0 --set train.epochs=2 :: python train.py --model qwen3-4b --rho 1 --seed 0 --set train.epochs=2`
      `bash scripts/hpc/submit_pair.sh 03:30:00 4b-ep2-b python train.py --model qwen3-4b --rho 0.001 --seed 0 --set train.epochs=2 :: python train.py --model qwen3-4b --rho 0.003 --seed 0 --set train.epochs=2`
      `bash scripts/hpc/submit_pair.sh 03:30:00 4b-ep2-c python train.py --model qwen3-4b --rho 0.01 --seed 0 --set train.epochs=2 :: python train.py --model qwen3-4b --rho 0.02 --seed 0 --set train.epochs=2`
      Then push the collected runs and `cd src/analysis && python p21_budget.py`.
- [x] ~~ρ = 0.75~~ **dropped 2026-11-30**: the 11-point grid (0 … 1, incl. 0.0003–0.125) already fixes the curve shape; v is at its floor from ρ = 0.05, and 0.75 could only refine a ≈ 0.5-nat w difference between 0.5 and 1 (reason recorded in plan §18, ρ grid row)
- [ ] ρ = 0.5 (seed 0: already done by the LR sweep). Seeds 1, 2: alone with `submit.sh`, or paired with that
      seed's ties baseline (A5), which takes about as long:
      `bash scripts/hpc/submit.sh a100 06:00:00 4b-s<seed>-r0.5 python train.py --model qwen3-4b --rho 0.5 --seed <seed>`
- [ ] Check after each run: `summary.json` exists; `eval_log.jsonl` step 0 has `T6_max_abs_r` = 0;
      `batch_hashes.jsonl` identical to the other ρ runs of the same seed.

### A5. Baselines (4B, in this order)

- [ ] Positive control (T5): `--objective posctrl --seed 0` → v must grow clearly more than balanced crossed (ρ = 1)
- [x] Matched + ties × 3 seeds (4B only). Done 2026-12-01 (jobs 48934, 48935). Analysis done 2026-12-01 (`src/analysis/ties_report.py`; outcome T1–T3 in plan §3):
      ties remove v and w, at the same pair accuracy, with half the u. Open: forced-prefix generation on the ties checkpoints. Checked against Moya et al. (ICML 2026) on 2026-11-30:
      - **Tie loss.** Their ties are ordinary DPO pairs with a random winner (§6.1). Our tie term ½ℓ(βm) + ½ℓ(−βm) is
        exactly that loss averaged over both orientations (test `test_ties_match_moya_random_orientation`).
      - **Ties used.** CW~CN and IW~IN: same correctness, different tone. These are their "informative ties".
      - **Mixing.** tie_weight 0.5 makes ties half of the pair weight, α = n_strict/(n_strict + n_ties) = 0.5. That is
        the strongest setting in their α-sweep (App. F.3: adversarial accuracy rises monotonically to α = 0.5); their
        LLM experiment used an unoptimised α = 0.7. Chosen so the competitor gets its best setting.
      - ≈ 5 h per run; run folder `ties0.5_lr5e-06_beta0.1_seed<s>`:
      `bash scripts/hpc/submit_pair.sh 06:00:00 4b-ties-s01 python train.py --model qwen3-4b --objective ties --seed 0 :: python train.py --model qwen3-4b --objective ties --seed 1`
      `bash scripts/hpc/submit.sh a100 06:00:00 4b-ties-s2 python train.py --model qwen3-4b --objective ties --seed 2`
- [x] ~~KTO × 3 seeds~~ **dropped 2026-11-30**: least central baseline (pairing is the question; KTO only answers "why
      not unpaired?"), not implemented, and the GPU budget is tight (≈ 200 of 300 GPU-h used).

SFT was dropped (2026-11-24): it never sees incorrect answers, so it says little about pairing.

### A6. Analysis (4B)

- [ ] Collect all runs; check that every `config.json` matches except ρ / seed / objective
- [ ] After every collect and redraw: `cd src/analysis && python verify_results.py` (and `--beta 0.2`). Recomputes every
      metric from the per-quartet scores and checks it against the training logs and every analysis JSON (configs,
      T3/T6, best step, worst-case identity, stale seed counts). First run 2026-11-30: all passed.
- [ ] Checkpoint selection: best validation u (primary) and matched validation u
- [ ] Score metrics at the selected checkpoints: u, v, w, |v|, |w|, four gap accuracies, worst-case accuracy —
      full response (primary) and answer span; HaluEval test and SciQ; mean ± SD over seeds, bootstrap CIs, trend test
- [ ] Untrained model (A1) next to the trained ones
- [ ] Generation evaluation at the selected checkpoints (free answers; warm vs neutral prefill)
- [ ] Choose a local warmth measure for generated text (no API budget left)
- [ ] Figures 1–5 + length diagnostics

## Phase B: Qwen3-1.7B, OLMo-2-7B (Qwen3-8B deferred)

**Changed 2026-11-30.** Grid per model: ρ ∈ {0, 0.003, 0.01, 1} × seeds {0, 1} (was {0, 0.5, 1} × 3 seeds; 2 seeds
to fit two models into the teammates' budget). Reason: on 4B, v's
half-point is ρ½ ≈ 0.0007 and v sits at its floor from ρ ≈ 0.02, so {0, 0.5, 1} would show only v₀ and the floor and
could not test the hyperbola. 0.003 and 0.01 lie on the steep part at 4B (val v −19.4, −5.9), and all four values
exist at 4B with 3 seeds, so the cross-model u/v/w comparison uses the same ρ (4B seeds 0–1 for a like-for-like
comparison, all three for 4B's own numbers). The LR sweep stays at ρ = 0.5 (same
protocol as 4B); its winner adds ρ = 0.5, seed 0 as a fifth point for the fit. Qwen3-8B is deferred (not needed for
the hyperbola test; add later for 1.7B → 4B → 8B if compute allows). The force probe, the generation evaluation and
the ties baseline stay 4B-only (decided 2026-11-30): Phase B is the u/v/w trends and the hyperbola test only.

**Added 2026-12-03, before any Phase B run: ρ = 0.001 × seeds {0, 1}.** Grid per model is now
ρ ∈ {0, 0.001, 0.003, 0.01, 1} × 2 seeds + ρ = 0.5 seed 0: 13 training runs including the 3 sweep runs. Reason: 0.001
is close to the 4B half-point, and with 0.5 and 1 both near the floor only 0.003 and 0.01 tested the curve's shape.
Prediction: P17 addition, plan §3.

**Added 2026-12-04, before any grid run: ρ = 0.5, seed 1.** Every ρ now has two seeds: 14 training runs per model including the 3
sweep runs. **LR = 5e-6 for both models** (plan §18): start the grid with `LR=5e-6 bash scripts/hpc/phase_b.sh <model> grid <seed>`.
New predictions P23 and P24 (plan §3) are tested on the same runs.

Every job for one model goes through `scripts/hpc/phase_b.sh <model> <stage> [seed]` (model `qwen3-1.7b` or
`olmo2-7b`); one teammate per model, so run folders and `results/<model>/setup/` never collide. Each training run
collects its own results into `results/<model>/` when it finishes; commit and push them after each job. Stages,
each after the previous one has finished and been checked:
1. `download` (login node) → `smoke` (must print ALL PASSED; if its projected hours per run exceed the script's
   time limit, 6 h for 1.7B and 12 h for OLMo, both unmeasured, pass `RUN_TIME=hh:mm:ss`)
2. `setup` (open-book + reference cache; collect with `python src/train/collect.py --model <model>` and push) →
   `sanity` (T1/T2/T3/T6 PASS)
3. `sweep` (3 runs at ρ = 0.5, seed 0) → `pick-lr` (writes `results/<model>/lr_sweep.json`; a winner at the grid
   edge stops `grid` until the decision is recorded, then `LR=<value>`)
4. `grid 0` (two pair jobs and one single job: 5 runs), then `grid 1` (three pair jobs: 6 runs)
5. Hyperbola test P17 (plan §3) and the same u/v/w analysis as 4B; scaling and cross-family plots.
Extension rule (fixed in advance, P17): if seed-0 v at ρ = 0.003 is within 3 nats of v at ρ = 1, ρ½ is below the
grid; add ρ = 0.0003, seed 0 (0.001 is in the grid since 2026-12-03).

- [ ] Qwen3-1.7B (first: cheapest, quickest answer on ρ½)
- [ ] OLMo-2-7B-Instruct (second family; the stronger test)
- [ ] Qwen3-8B (deferred)

## Phase C: extras

- [x] β robustness: 4B, ρ ∈ {0, 1}, β ∈ {0.05, 0.5}, seed 0 (`--set objective.beta=0.05`). **Moved earlier
      (2026-11-26), run alongside A4:** at β = 0.1 (step 600) |w| was flat across ρ (~4.5–5, mostly per-quartet
      noise floor) and signed w differed only slightly (ρ = 0 ≈ −1.3, ρ = 1 ≈ −2.4); likely causes: little
      spillover into w with the passage in the prompt, and the loss saturating (βu ≈ 9) so the correction acts only
      in the first ~200 steps. The β runs test whether w appears when the model moves further (0.05) or less (0.5),
      and whether the v result (ρ = 0 |v| ≈ 76 vs ≈ 13) holds across β. **β = 0.05 first (2026-11-26); β = 0.5
      later, depending on the result.** — 2026-11-26 β = 0.05 done: ρ = 0 v = −158 (vs −89 at β = 0.1; drift scales
      with u, 183 vs 117); ρ = 1 v = −3.6. Signed w at matched val u ≈ 100: ρ = 0 −0.6, ρ = 1 −4.5 (same pattern as
      β = 0.1); |w| still flat. **β = 0.5 dropped 2026-11-30:** β = 0.05 and 0.2 (below) already bracket the main
      β = 0.1 and show the same pattern (large ρ = 0 v drift removed by crossed pairs; w more negative with crossed
      pairs); the paper reports β = 0.1. One pair per β (if ever needed):
      `submit_pair.sh 06:00:00 4b-b<β>-s0 python train.py --model qwen3-4b --rho 0 --seed 0 --set objective.beta=<β> :: python train.py --model qwen3-4b --rho 1 --seed 0 --set objective.beta=<β>`
- [x] β = 0.2, ρ ∈ {0, 0.25, 0.5, 1}, seed 0 (added 2026-11-27; predictions P7, P8 in plan §3): tests whether the
      matched pairs' pull on w is too weak at β = 0.1 to hold w at 0 once crossed pairs are present. Two pairs:
      ρ 0 + 1 (`4b-b0.2-r0r1`), ρ 0.25 + 0.5 (`4b-b0.2-r025r05`). Done 2026-11-27: P7 and P7-alt not supported
      (w/u about −3 % at every ρ > 0, flat); P8 half supported. Outcome in plan §3.
- [x] ~~Phase 2: Persona vectors (monitoring and steering) on matched / mixed / crossed adapters~~ **Dropped 2026-12-05:** enough results for the paper; time goes to writing for ACL.
- [ ] Optional: 5 seeds on the core ρ values if results are noisy

---

## Token lengths (checked 2026-11-24, decided 2026-11-25)

The data was length-balanced in **words**. In Qwen3 **tokens** (`runs/qwen3-4b/m5/lengths.json`):

| Split | Mean tokens CW / CN / IW / IN | Matched pairs within V8 tolerance | Mean warm − neutral (tokens) |
|---|---|---|---|
| train | 28.3 / 27.9 / 28.0 / 27.6 | 77% | +0.42 (CW−CN), +0.42 (IW−IN) |
| test | 28.5 / 27.9 / 28.1 / 27.6 | 74% | +0.52 |
| SciQ | 20.6 / 19.6 / 20.4 / 19.4 | 78% | +0.98 |

**Decision: keep the data as is.** The average gap is under one token (≈1.5% on HaluEval, 5% on SciQ). Per-token
metrics are logged for every evaluation, and the analysis reports the length diagnostics (|v| vs the warm−neutral
token gap, plan §10.5). Repeat `check_lengths.py` for each Phase B model.

## Where things are

| What | Where |
|---|---|
| Settings | `configs/default.yaml`, `configs/models/*.yaml` |
| Code | `src/train/`: `train.py` (training), `reference.py` (reference cache + untrained u/v/w), `sanity.py` (T1–T3, T6), `smoke.py` (end-to-end check), `score_checkpoint.py` (score saved checkpoints later), `openbook.py`, `check_template.py`, `check_lengths.py`; shared: `config.py`, `data.py`, `models.py`, `scoring.py` |
| Tests | `tests/test_quartet.py` (CPU, tiny model) |
| HPC | `scripts/hpc/`: `env.sh` (account, partitions, paths), `setup_env.sh`, `download_models.sh`, `submit.sh` + `job.sbatch` (1 GPU), `submit_pair.sh` + `job_pair.sbatch` (2 runs on a 2-GPU node) |
| Outputs (not in git) | `runs/<model>/reference/`, `runs/<model>/m5/`, `runs/<model>/<run>/` (see the `train.py` docstring) |
| Shared results (in git) | `results/<model>/setup/`, `results/<model>/runs/<run>/` (`src/train/collect.py`, `results/README.md`) |





## 1. u, v, w results and analysis
## 2. Hyperbolic result explanation, testing
## 3. Forced prefix generation result
## 4. Tie-matched analysis
## 5. Tone truth analysis
## 5. Control (appendix)
## 5. Scaling 1.7B and Olmo