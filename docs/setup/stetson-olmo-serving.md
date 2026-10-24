# Serving Olmo 3 on the Stetson server

How the base model is served for Milestone 1 (ADR 0031). First verified on
October 24, 2026: a test prompt returned a correct one-sentence answer.

## Server

- Ubuntu 24.04.3, 32 CPU cores, 125 GiB RAM, no job scheduler.
- 2× NVIDIA RTX 4090 (24 GiB each), shared with other users. Driver 580.65.06.
- System CUDA compiler: `nvcc` 12.0. It is too old for kernels that vLLM's
  FlashInfer library compiles at startup (see below).
- Disk: shared, about 756 GB free on October 24 (86% used), no quota.
- Off campus, connect to the Stetson VPN before SSH.

## Versions

| Component | Version |
| --- | --- |
| Model | `allenai/Olmo-3-7B-Instruct`, revision `6e5971d9eba42665f5bd5a0fcf047f299ce1dccc` |
| vLLM | 0.32.0 (`.venv-serve`, created with uv, Python 3.12) |

The serving environment holds vLLM only. Training libraries get their own
environment in Milestone 7, because vLLM pins its own PyTorch and transformers.

## One-time setup

The API key and the auth header file live only on the server, readable only by
their owner. They are never committed or pasted anywhere.

```
openssl rand -hex 24 > ~/.olmo_api_key && chmod 600 ~/.olmo_api_key
printf 'Authorization: Bearer %s\n' "$(cat ~/.olmo_api_key)" > ~/.olmo_auth_header && chmod 600 ~/.olmo_auth_header
```

Olmo 3's chat template converts `tools` to JSON without checking whether it is
defined. vLLM 0.32.0 renders the template at startup without `tools`, which
crashes the server. The patched copy treats an undefined `tools` like `None`,
so normal requests render exactly as before:

```
f=~/.cache/huggingface/hub/models--allenai--Olmo-3-7B-Instruct/snapshots/6e5971d9eba42665f5bd5a0fcf047f299ce1dccc
sed -e 's/if tools is none/if tools is not defined or tools is none/' \
    -e 's/if tools is not none/if tools is defined and tools is not none/' \
    "$f/chat_template.jinja" > ~/sovereign-agents/olmo3_chat_template.jinja
```

## Start the server

Run inside `tmux new -s olmo`, then detach with Ctrl-b, d.

```
cd ~/sovereign-agents && source .venv-serve/bin/activate && \
VLLM_USE_FLASHINFER_SAMPLER=0 VLLM_API_KEY="$(cat ~/.olmo_api_key)" CUDA_VISIBLE_DEVICES=0 \
vllm serve allenai/Olmo-3-7B-Instruct \
  --revision 6e5971d9eba42665f5bd5a0fcf047f299ce1dccc \
  --chat-template ~/sovereign-agents/olmo3_chat_template.jinja \
  --host 127.0.0.1 --port 8000 --max-model-len 16384 \
  --gpu-memory-utilization 0.95 --max-num-seqs 16 \
  2>&1 | tee ~/sovereign-agents/vllm-serve.log
```

Why each setting:

- `--host 127.0.0.1` and the API key: the server is shared, so the model
  listens only locally and other users need the key.
- `--max-model-len 16384`: recorded simulation prompts reach about 10,500 tokens.
- `--gpu-memory-utilization 0.95` and `--max-num-seqs 16`: leave about 7.7 GiB
  (about 25,000 tokens) for the KV cache. At 0.85 with LoRA enabled, only
  2.8 GiB was left, too little for one 16,384-token request.
- `VLLM_USE_FLASHINFER_SAMPLER=0`: FlashInfer's sampler is compiled at startup
  with the system `nvcc` 12.0, which rejects `--compress-mode=size`.
- LoRA is off until Milestone 7. Adapter slots reserve memory, and no adapters
  exist yet.
- No `--kv-cache-dtype fp8`: it also triggers a FlashInfer compile that fails
  with `nvcc` 12.0.
- If GPU 0 is busy (`nvidia-smi`), use `CUDA_VISIBLE_DEVICES=1`.

## Test

```
curl -s http://127.0.0.1:8000/v1/chat/completions -H @"$HOME/.olmo_auth_header" \
  -H "Content-Type: application/json" \
  -d '{"model":"allenai/Olmo-3-7B-Instruct","messages":[{"role":"user","content":"In one sentence, what is crude oil?"}],"max_tokens":60}'
```

From the Mac, forward the port first: `ssh -N -L 8000:127.0.0.1:8000 <user>@<server>`.

## Open issues

- Enabling LoRA (Milestone 7) needs a memory budget re-check.
- A newer CUDA compiler, from the administrator or inside the environment,
  would allow FlashInfer kernels and an fp8 KV cache.
