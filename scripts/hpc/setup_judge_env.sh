#!/bin/bash
# One-time setup of the LLM-judge environment (run on the OOD / login node, not a GPU node):
#   bash scripts/hpc/setup_judge_env.sh
# Builds a SECOND Singularity overlay ($JUDGE_OVERLAY) with Miniforge + vLLM (requirements-judge.txt), then downloads
# the judge's weights into $HF_HOME. The training overlay ($OVERLAY) is not touched: vLLM pins its own torch.
# Same pattern as setup_env.sh. Re-running is safe: it skips finished steps.
set -euo pipefail
cd "$(dirname "$0")/../.."
source scripts/hpc/env.sh
mkdir -p "$WORK" "$HF_HOME"

[[ -f "$SIF" ]] || { echo "Singularity image not found: $SIF"; exit 1; }
if [[ ! -f "$JUDGE_OVERLAY" ]]; then
  [[ -f "$OVERLAY_TEMPLATE" ]] || { echo "overlay template not found: $OVERLAY_TEMPLATE"; exit 1; }
  echo "copying and unpacking the judge overlay (15 GB; a few minutes, no output)..."
  rm -f "$JUDGE_OVERLAY.partial"
  gunzip -c "$OVERLAY_TEMPLATE" > "$JUDGE_OVERLAY.partial"
  mv "$JUDGE_OVERLAY.partial" "$JUDGE_OVERLAY"
  ls -lh "$JUDGE_OVERLAY"
fi

export MF_INSTALLER="$WORK/Miniforge3-Linux-x86_64.sh"           # the same installer setup_env.sh downloaded
if [[ ! -s "$MF_INSTALLER" ]]; then
  url=https://github.com/conda-forge/miniforge/releases/latest/download/Miniforge3-Linux-x86_64.sh
  if command -v curl >/dev/null; then curl -fsSL "$url" -o "$MF_INSTALLER.partial"
  else wget -q "$url" -O "$MF_INSTALLER.partial"; fi
  mv "$MF_INSTALLER.partial" "$MF_INSTALLER"
fi

export JUDGE_HF_ID HF_HOME
singularity exec --overlay "$JUDGE_OVERLAY":rw "$SIF" /bin/bash -s <<'INNER'
set -euo pipefail
if [[ ! -d /ext3/miniforge3/bin ]]; then
  rm -rf /ext3/miniforge3
  bash "$MF_INSTALLER" -b -p /ext3/miniforge3
fi
cat > /ext3/env.sh <<'ENV'
#!/bin/bash
unset -f which
source /ext3/miniforge3/etc/profile.d/conda.sh
export PATH=/ext3/miniforge3/bin:$PATH
export PYTHONNOUSERSITE=1
conda activate judge 2>/dev/null || true
ENV
source /ext3/env.sh
conda env list | grep -q "^judge " || conda create -y -n judge python=3.12
conda activate judge
pip install -q -r requirements-judge.txt
python -c "import vllm, torch, transformers; print('vllm', vllm.__version__, '| torch', torch.__version__, '| transformers', transformers.__version__)"
# Judge weights, Mistral format only (what vLLM loads with load_format=mistral): ~48 GB, not the duplicate HF shards.
python - <<'PY'
import os
from huggingface_hub import snapshot_download
p = snapshot_download(os.environ["JUDGE_HF_ID"],
                      allow_patterns=["consolidated.safetensors", "params.json", "tekken.json", "SYSTEM_PROMPT.txt"])
print("weights in", p)
PY
INNER
echo "judge environment ready in $JUDGE_OVERLAY"
