#!/bin/bash
# Phase B (Qwen3-1.7B, OLMo-2-7B-Instruct): every job for one model, one stage at a time.
#   bash scripts/hpc/phase_b.sh <model> <stage> [seed]          model: qwen3-1.7b | olmo2-7b
#
# Stages, in this order. Wait for each to finish (and check it) before the next:
#   download  model weights into $HF_HOME (runs here on the login node, no job)
#   smoke     whole pipeline at small scale on the real model; must print ALL PASSED. Read its
#             "projected_hours_per_run" and peak memory: if the hours exceed the RUN_TIME below, raise it.
#   setup     open-book check + reference cache (one pair job). The cache is needed by every training run.
#   sanity    T1/T2/T3/T6 on the real model; all must PASS
#   sweep     LR sweep at rho = 0.5, seed 0: 5e-6 + 2e-5 as a pair, 5e-5 alone (3 runs)
#   pick-lr   apply the selection rule to the sweep (after all three finished) -> results/<model>/lr_sweep.json
#   grid      one seed (0 or 1) at the picked LR, 3 jobs: rho {0, 1} as one pair, rho {0.003, 0.01} as another, and
#             rho 0.001, alone for seed 0 (its rho = 0.5 run is the sweep's) and paired with rho 0.5 for seed 1
#
# Grid (decided 2026-11-30, rho = 0.001 added 2026-12-03, Docs/checklist.md Phase B): rho {0, 0.001, 0.003, 0.01, 1}
# x seeds {0, 1}, and rho = 0.5: seed 0 from the sweep, seed 1 in the grid (added 2026-12-04). No generation or force probe on these models.
# Each run collects its own results into results/<model>/ when it finishes (train.py); commit and push them.
# A run that hits the time limit resumes when the same stage is submitted again; finished runs are skipped.
# Override the time limit with RUN_TIME=hh:mm:ss, the LR with LR=<value>.
# Re-submitting a pair where one run already finished leaves that GPU idle, and an idle GPU shuts the node down
# after 20 min. Then resume only the unfinished run, alone:
#   bash scripts/hpc/submit.sh a100 <hh:mm:ss> <name> python train.py --model <model> --rho <rho> --seed <s> --lr <lr>
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/hpc/env.sh

model=${1:?model: qwen3-1.7b or olmo2-7b}; stage=${2:?stage: download smoke setup sanity sweep pick-lr grid}
case $model in
  qwen3-1.7b) short=17b;  run_time=${RUN_TIME:-06:00:00}; aux_time=01:00:00 ;;   # unmeasured: check smoke projection
  olmo2-7b)   short=olmo; run_time=${RUN_TIME:-12:00:00}; aux_time=02:00:00 ;;   # unmeasured: check smoke projection
  *) echo "phase_b.sh is for qwen3-1.7b and olmo2-7b (4B has its own commands in Docs/checklist.md)"; exit 1 ;;
esac
train="python train.py --model $model"

case $stage in
  download)
    bash scripts/hpc/download_models.sh "$model" ;;
  smoke)
    bash scripts/hpc/submit.sh a100 "$aux_time" "smoke-$short" python smoke.py --model "$model" ;;
  setup)
    bash scripts/hpc/submit_pair.sh "$aux_time" "m5-$short" \
      python openbook.py --model "$model" :: python reference.py --model "$model" ;;
  sanity)
    bash scripts/hpc/submit.sh a100 "$aux_time" "sanity-$short" python sanity.py --model "$model" ;;
  sweep)
    [[ -d runs/$model/reference ]] || { echo "no reference cache in runs/$model/reference: run the setup stage first"; exit 1; }
    bash scripts/hpc/submit_pair.sh "$run_time" "$short-lr" \
      $train --rho 0.5 --seed 0 --lr 5e-6 :: $train --rho 0.5 --seed 0 --lr 2e-5
    bash scripts/hpc/submit.sh a100 "$run_time" "$short-lr5e-5" $train --rho 0.5 --seed 0 --lr 5e-5 ;;
  pick-lr)
    singularity exec --overlay "$OVERLAY":ro "$SIF" /bin/bash -c \
      "source /ext3/env.sh && python src/train/lr_sweep.py --model $model" ;;
  grid)
    seed=${3:?seed: 0 or 1}
    [[ $seed == 0 || $seed == 1 ]] || echo "note: the Phase B grid uses seeds 0 and 1; submitting seed $seed anyway"
    if [[ -z ${LR:-} ]]; then
      f=results/$model/lr_sweep.json
      [[ -f $f ]] || { echo "no $f: run the pick-lr stage after the sweep (or pass LR=<value>)"; exit 1; }
      read -r lr final edge < <(python3 -c "import json; d=json.load(open('$f')); print(d['winner_lr'], d['final'], d['edge'])")
      [[ $final == True ]] || { echo "$f: not all sweep runs finished; re-run pick-lr when they have"; exit 1; }
      if [[ $edge == True ]]; then
        echo "$f: the winner ($lr) is at the edge of the LR grid. The rule says add one more LR beyond it, unless"
        echo "the LRs are statistically tied (as on 4B, decided 2026-11-25). Decide, record it, then re-run with LR=<value>."
        exit 1
      fi
    else
      lr=$LR
    fi
    echo "$model seed $seed at LR $lr"
    bash scripts/hpc/submit_pair.sh "$run_time" "$short-s$seed-r0r1" \
      $train --rho 0 --seed "$seed" --lr "$lr" :: $train --rho 1 --seed "$seed" --lr "$lr"
    bash scripts/hpc/submit_pair.sh "$run_time" "$short-s$seed-rlow" \
      $train --rho 0.003 --seed "$seed" --lr "$lr" :: $train --rho 0.01 --seed "$seed" --lr "$lr"
    if [[ $seed == 0 ]]; then
      bash scripts/hpc/submit.sh a100 "$run_time" "$short-s$seed-r0.001" $train --rho 0.001 --seed "$seed" --lr "$lr"
    else
      bash scripts/hpc/submit_pair.sh "$run_time" "$short-s$seed-r0.001-r0.5" \
        $train --rho 0.001 --seed "$seed" --lr "$lr" :: $train --rho 0.5 --seed "$seed" --lr "$lr"
    fi ;;
  *)
    echo "unknown stage $stage (download smoke setup sanity sweep pick-lr grid)"; exit 1 ;;
esac
