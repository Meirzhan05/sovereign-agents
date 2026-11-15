#!/usr/bin/env bash
# Start Olmo 3 7B Instruct with vLLM and the LoRA adapters of one training run
# (the four country adapters, and the neutral adapter when the run has one),
# per docs/setup/stetson-olmo-serving.md ("Serving the country adapters"). Same settings as start-olmo.sh, plus LoRA. The base model stays
# available under its own name, so base-model and adapter runs share one server.
# Copy to ~/sovereign-agents/start-olmo-adapters.sh on the server (mode 700).
# Usage: start-olmo-adapters.sh <gpu-index> <training-run-dir>
#   e.g. start-olmo-adapters.sh 0 ~/sovereign-agents-data/training/m7-run1
# Each adapter is served as <run-dir-name>-<name>, e.g. m7-run1-china or
# m7-run1-neutral; the simulator reaches it through LOCAL_MODEL_COUNTRY_MODELS.
set -euo pipefail
umask 077
GPU="${1:?gpu index}"
RUN_DIR="${2:?training run directory}"
RUN_NAME="$(basename "${RUN_DIR}")"
PORT=18473
MODEL=allenai/Olmo-3-7B-Instruct
REVISION=6e5971d9eba42665f5bd5a0fcf047f299ce1dccc
cd ~/sovereign-agents
source .venv-serve/bin/activate
if ss -ltn | grep -q ":${PORT} "; then echo "port ${PORT} is taken; not starting" >&2; exit 1; fi

MODULES=()
for country in china united_states russia iran neutral; do
  shopt -s nullglob
  dirs=("${RUN_DIR}/${country}"-*/adapter)
  shopt -u nullglob
  # The neutral control adapter is optional; a country adapter is not.
  if [ "${country}" = neutral ] && [ "${#dirs[@]}" -eq 0 ]; then continue; fi
  if [ "${#dirs[@]}" -ne 1 ]; then
    echo "expected one ${country} adapter under ${RUN_DIR}, found ${#dirs[@]}" >&2; exit 1
  fi
  # Refuse an adapter trained on another base model or revision.
  python - "${dirs[0]}/training_record.json" "${MODEL}" "${REVISION}" <<'EOF'
import json, sys
record = json.load(open(sys.argv[1]))
model = record.get("base_model", {})
if model.get("name") != sys.argv[2] or model.get("revision") != sys.argv[3]:
    sys.exit(f"{sys.argv[1]}: trained on {model}, not {sys.argv[2]}@{sys.argv[3]}")
EOF
  MODULES+=("${RUN_NAME}-${country}=${dirs[0]}")
  echo "serving ${RUN_NAME}-${country} from ${dirs[0]}"
done

VLLM_USE_FLASHINFER_SAMPLER=0 VLLM_API_KEY="$(cat ~/.olmo_api_key)" CUDA_VISIBLE_DEVICES="${GPU}" \
vllm serve "${MODEL}" \
  --revision "${REVISION}" \
  --chat-template ~/sovereign-agents/olmo3_chat_template.jinja \
  --host 127.0.0.1 --port "${PORT}" --max-model-len 16384 \
  --gpu-memory-utilization 0.95 --max-num-seqs 16 \
  --structured-outputs-config '{"backend": "xgrammar", "disable_any_whitespace": true}' \
  --enable-lora --max-loras "${#MODULES[@]}" --max-lora-rank 64 \
  --lora-modules "${MODULES[@]}" \
  2>&1 | tee ~/sovereign-agents/vllm-serve-adapters.log
