# Shared settings for the HPC scripts. Source it; edit the marked values once per person.
# NYU HPC Cloud Bursting: https://ood.burst.hpc.nyu.edu/  (Slurm account below)

# Each course account has its own 300 GPU-h per student. Default: DS-GA 1006 (capstone), since 2026-12-01; the
# DS-GA 1011 account (ds_ga_1011-2026fa) was nearly used up. Override per submission, e.g.
#   HPC_ACCOUNT=ds_ga_1011-2026fa scripts/hpc/submit_pair.sh ...
export SLURM_ACCOUNT="${HPC_ACCOUNT:-ds_ga_1006_001-2026fa}"
export GPU_PARTITION="${GPU_PARTITION:-c12m85-a100-1}"           # 12 CPUs, 85 GB RAM, 1× A100 per node (submit.sh)
export GPU2_PARTITION="${GPU2_PARTITION:-c24m170-a100-2}"        # 24 CPUs, 170 GB RAM, 2× A100 per node (submit_pair.sh)
export L4_PARTITION="${L4_PARTITION:-g2-standard-12}"         # 1× L4 per node (g2-standard-24: 2× L4)

# Where things live on the cluster (scratch, not home: home has small quotas)
export WORK="${SCRATCH:-$HOME}/biased-dpo"
export OVERLAY="$WORK/overlay-biased-dpo.ext3"                   # conda env lives inside this file
export SIF="${SIF:-/share/apps/images/cuda-12.9.1-cudnn-9.10.2-ubuntu-24.04.2.sif}"   # checked 2026-11-25 on Cloud Bursting
export OVERLAY_TEMPLATE="${OVERLAY_TEMPLATE:-/share/apps/overlay-fs-ext3/overlay-15GB-500K.ext3.gz}"  # checked 2026-11-25
export HF_HOME="$WORK/hf"                                        # model weights cache (downloaded once)
# LLM judge for generation labels: its own overlay with vLLM (scripts/hpc/setup_judge_env.sh), never the training one
export JUDGE_OVERLAY="$WORK/overlay-judge.ext3"
export JUDGE_HF_ID="${JUDGE_HF_ID:-mistralai/Mistral-Small-3.2-24B-Instruct-2506}"

# E-mail when a job starts, ends, fails or is requeued, to <cluster login>@nyu.edu. Another address: export HPC_EMAIL=<address> in
# ~/.bashrc on the cluster (not here: the repo is public); no mail: export HPC_EMAIL=none.
HPC_EMAIL="${HPC_EMAIL:-$(id -un)@nyu.edu}"
MAIL_ARGS=()
if [[ "$HPC_EMAIL" != none ]]; then MAIL_ARGS=(--mail-user="$HPC_EMAIL" --mail-type=ALL); fi
