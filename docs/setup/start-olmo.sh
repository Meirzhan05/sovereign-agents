#!/usr/bin/env bash
# Start Olmo 3 7B Instruct with vLLM, per docs/setup/stetson-olmo-serving.md.
# Copy to ~/sovereign-agents/start-olmo.sh on the server (mode 700); the API key
# stays in ~/.olmo_api_key. If you change a flag here, change
# EXPECTED_SERVER_SETTINGS in sovereign_agents/local_provider.py too.
# Usage: start-olmo.sh [gpu-index]   (default 0)
set -euo pipefail
umask 077
GPU="${1:-0}"
PORT=18473
cd ~/sovereign-agents
source .venv-serve/bin/activate
if ss -ltn | grep -q ":${PORT} "; then echo "port ${PORT} is taken; not starting" >&2; exit 1; fi
VLLM_USE_FLASHINFER_SAMPLER=0 VLLM_API_KEY="$(cat ~/.olmo_api_key)" CUDA_VISIBLE_DEVICES="${GPU}" \
vllm serve allenai/Olmo-3-7B-Instruct \
  --revision 6e5971d9eba42665f5bd5a0fcf047f299ce1dccc \
  --chat-template ~/sovereign-agents/olmo3_chat_template.jinja \
  --host 127.0.0.1 --port "${PORT}" --max-model-len 16384 \
  --gpu-memory-utilization 0.95 --max-num-seqs 16 \
  --structured-outputs-config '{"backend": "xgrammar", "disable_any_whitespace": true}' \
  2>&1 | tee ~/sovereign-agents/vllm-serve.log
