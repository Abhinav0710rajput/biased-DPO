#!/bin/bash
# Submit an LLM-judge job (judge overlay, vLLM). Usage:
#   bash scripts/hpc/submit_judge.sh <1|2> <hh:mm:ss> <job-name> python ../eval/judge_gen.py [args...]
# <1|2> = GPUs: 2 for Mistral-Small-3.2-24B (tensor parallel over 2× A100-40GB), 1 for a model that fits one GPU.
# Examples:
#   bash scripts/hpc/submit_judge.sh 2 01:00:00 judge-sample python ../eval/judge_gen.py --model qwen3-4b --sample
#   bash scripts/hpc/submit_judge.sh 2 12:00:00 judge-all    python ../eval/judge_gen.py --model qwen3-4b --all
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/hpc/env.sh
gpus=$1; time=$2; name=$3; shift 3
[[ -f "$JUDGE_OVERLAY" ]] || { echo "no judge overlay at $JUDGE_OVERLAY: run bash scripts/hpc/setup_judge_env.sh first"; exit 1; }
part=$([[ $gpus == 2 ]] && echo "$GPU2_PARTITION" || echo "$GPU_PARTITION")
mkdir -p logs
sbatch -A "$SLURM_ACCOUNT" -p "$part" --gres=gpu:"$gpus" --time="$time" --job-name="$name" scripts/hpc/job_judge.sbatch "$@"
