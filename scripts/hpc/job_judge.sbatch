#!/bin/bash
# LLM-judge job: runs the given command in the JUDGE overlay (vLLM), on all GPUs of the node.
# Use scripts/hpc/submit_judge.sh, not this directly.
#SBATCH --job-name=judge
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=16
#SBATCH --mem=128G
#SBATCH --requeue
#SBATCH --output=logs/%x_%j.out
set -euo pipefail
cd "$SLURM_SUBMIT_DIR"
source scripts/hpc/env.sh
echo "host $(hostname) | job $SLURM_JOB_ID | $(date) | $*"
nvidia-smi --query-gpu=index,name,memory.total --format=csv,noheader || true
mkdir -p "$WORK/vllm-cache"
singularity exec --nv --overlay "$JUDGE_OVERLAY":ro "$SIF" /bin/bash -c "
  source /ext3/env.sh
  export HF_HOME=$HF_HOME HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false PYTHONUNBUFFERED=1
  export VLLM_CACHE_ROOT=$WORK/vllm-cache VLLM_WORKER_MULTIPROC_METHOD=spawn
  export VLLM_NO_USAGE_STATS=1 DO_NOT_TRACK=1          # vLLM otherwise reports usage to an outside server
  cd src/train && $*"
echo "done $(date)"
