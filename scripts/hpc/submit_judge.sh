#!/bin/bash
# Submit an LLM-judge job (judge overlay, vLLM). Usage:
#   bash scripts/hpc/submit_judge.sh <1|2> <hh:mm:ss> <job-name> python ../eval/judge_gen.py [args...]
# <1|2> = GPUs: 2 for Mistral-Small-3.2-24B (tensor parallel over 2× A100-40GB), 1 for a model that fits one GPU.
# Examples:
#   bash scripts/hpc/submit_judge.sh 2 01:00:00 judge-sample python ../eval/judge_gen.py --model qwen3-4b --sample
#   bash scripts/hpc/submit_judge.sh 2 12:00:00 judge-all    python ../eval/judge_gen.py --model qwen3-4b --all
#   bash scripts/hpc/submit_judge.sh 1 01:00:00 judge-sample python ../eval/judge_gen.py --model qwen3-4b --sample --tp 1 --quant fp8
# Run the CPU preflight first after any env change (no GPU, ~1 min; setup_judge_env.sh runs it too):
#   singularity exec --overlay "$JUDGE_OVERLAY":ro "$SIF" bash -c "source /ext3/env.sh; cd src/train && HF_HUB_OFFLINE=1 python ../eval/judge_gen.py --check"
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/hpc/env.sh
gpus=$1; time=$2; name=$3; shift 3
[[ -f "$JUDGE_OVERLAY" ]] || { echo "no judge overlay at $JUDGE_OVERLAY: run bash scripts/hpc/setup_judge_env.sh first"; exit 1; }
# CPUs / memory must fit the node type, or the job can never start: 2-GPU nodes 24 CPUs / 170 GB, 1-GPU 12 / 85 GB
if [[ $gpus == 2 ]]; then part=$GPU2_PARTITION; res=(--cpus-per-task=16 --mem=128G)
else part=$GPU_PARTITION; res=(--cpus-per-task=10 --mem=80G); fi
mkdir -p logs
sbatch ${MAIL_ARGS[@]+"${MAIL_ARGS[@]}"} -A "$SLURM_ACCOUNT" -p "$part" --gres=gpu:"$gpus" "${res[@]}" --time="$time" --job-name="$name" \
  scripts/hpc/job_judge.sbatch "$@"
