# Serving Olmo 3 on the Stetson server

How the untuned base model is served for the first checks, before any country
adapter is trained (ADR 0031). First verified on October 24, 2026 on port 8000.
The commands below, with the shared-server safeguards from the PR #39 review and
the structured-output settings, were run as written on October 30, 2026: the
server started in about 20 seconds, the port check showed the listener as ours,
`/v1` returned 401 without the key, and a one-round simulation completed.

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
environment when adapters are trained, because vLLM pins its own PyTorch and
transformers.

## What the API key does and does not protect

The server is shared. Binding to `127.0.0.1` keeps the model off the network,
but every other account on the server can still connect to that address.

- vLLM checks the API key only on routes under `/v1`. Other routes, such as
  `/health`, `/metrics`, `/tokenize` and, in recent releases, `/invocations`
  (which can run generation), answer any local user without the key.
- If this server is not running, another user can listen on the same port. A
  client would then send the key to that process and could record its answers
  as Olmo 3. Check who owns the listener before sending requests (see Test).
- Prompts and outputs are therefore not private from other users of the
  server. Do not put secrets in prompts.

A Unix socket in a directory only you can open would close the first two gaps.
It has not been tested with vLLM 0.32.0 on this server.

## One-time setup

Run every block in a shell with `umask 077`, so the key, header, template and
log files are created readable only by you. They are never committed or pasted
anywhere.

```
umask 077
mkdir -p ~/sovereign-agents && cd ~/sovereign-agents
uv venv .venv-serve --python 3.12 && source .venv-serve/bin/activate
uv pip install vllm==0.32.0
openssl rand -hex 24 > ~/.olmo_api_key
printf 'Authorization: Bearer %s\n' "$(cat ~/.olmo_api_key)" > ~/.olmo_auth_header
```

Download the pinned revision first. The command prints the snapshot folder,
which respects `HF_HOME` if it is set:

```
f="$(python -c "from huggingface_hub import snapshot_download; print(snapshot_download('allenai/Olmo-3-7B-Instruct', revision='6e5971d9eba42665f5bd5a0fcf047f299ce1dccc'))")"
test -s "$f/chat_template.jinja" && echo "template found"
```

Olmo 3's chat template converts `tools` to JSON without checking whether it is
defined. vLLM 0.32.0 renders the template at startup without `tools`, which
crashes the server. The patched copy treats an undefined `tools` like `None`,
so normal requests render exactly as before. Patch only after the download
succeeds, and keep the copy only if both replacements happened:

```
t=~/sovereign-agents/olmo3_chat_template.jinja
sed -e 's/if tools is none/if tools is not defined or tools is none/g' \
    -e 's/if tools is not none/if tools is defined and tools is not none/g' \
    "$f/chat_template.jinja" > "$t.new" &&
grep -q 'tools is not defined' "$t.new" && grep -q 'tools is defined and' "$t.new" &&
mv "$t.new" "$t" && echo "template patched" || { rm -f "$t.new"; echo "patch failed: template text changed"; }
```

## Start the server

Pick a port other than vLLM's default 8000, which other users are likely to
run. This guide uses 18473; any free port above 1024 works if every command
below uses the same one. Start inside `tmux new -s olmo`, then detach with
Ctrl-b, d.

Before starting, check that the port is free and choose a GPU with almost no
memory in use. vLLM refuses to start if less than 95% of the card's memory is
free, and while it runs it holds that memory for no one else:

```
ss -ltn | grep -q ':18473 ' && echo "port 18473 is taken: choose another"
nvidia-smi --query-gpu=index,memory.used,memory.total --format=csv
```

Use a GPU showing under about 1,000 MiB used. If neither is that free, wait or
ask the other user; lowering `--gpu-memory-utilization` leaves too little KV
cache for a 16,384-token request (see below).

```
umask 077
cd ~/sovereign-agents && source .venv-serve/bin/activate && \
VLLM_USE_FLASHINFER_SAMPLER=0 VLLM_API_KEY="$(cat ~/.olmo_api_key)" CUDA_VISIBLE_DEVICES=0 \
vllm serve allenai/Olmo-3-7B-Instruct \
  --revision 6e5971d9eba42665f5bd5a0fcf047f299ce1dccc \
  --chat-template ~/sovereign-agents/olmo3_chat_template.jinja \
  --host 127.0.0.1 --port 18473 --max-model-len 16384 \
  --gpu-memory-utilization 0.95 --max-num-seqs 16 \
  --structured-outputs-config '{"backend": "xgrammar", "disable_any_whitespace": true}' \
  2>&1 | tee ~/sovereign-agents/vllm-serve.log
```

The same command is versioned as [`start-olmo.sh`](start-olmo.sh) and copied to
the server as `~/sovereign-agents/start-olmo.sh` (mode 700). The adapter records
the settings it expects (xgrammar, `disable_any_whitespace`, the context length)
as `expected_server_settings` in each run's provider metadata, since vLLM does
not report them. It takes the GPU index as its argument and refuses to start if the
port is taken: `tmux new-session -d -s olmo-serve "~/sovereign-agents/start-olmo.sh 0"`.

Why each setting:

- `umask 077`: the log is created readable only by you.
- `--host 127.0.0.1`, a non-default port and the API key: the model is not on
  the network, and `/v1` requests need the key. Other local users can still
  reach the routes listed under "What the API key does and does not protect".
- `--max-model-len 16384`: recorded simulation prompts reach about 10,500 tokens.
- `--gpu-memory-utilization 0.95` and `--max-num-seqs 16`: leave about 7.7 GiB
  (about 25,000 tokens) for the KV cache. At 0.85 with LoRA enabled, only
  2.8 GiB was left, too little for one 16,384-token request.
- `VLLM_USE_FLASHINFER_SAMPLER=0`: FlashInfer's sampler is compiled at startup
  with the system `nvcc` 12.0, which rejects `--compress-mode=size`.
- LoRA is off in this script. Adapter slots reserve memory; the adapter script
  below turns it on.
- No `--kv-cache-dtype fp8`: it also triggers a FlashInfer compile that fails
  with `nvcc` 12.0.
- `CUDA_VISIBLE_DEVICES`: set it to the GPU chosen in the check above.
- `--structured-outputs-config` with xgrammar and `disable_any_whitespace`:
  required for the simulator. With the default backend, Olmo 3 7B sometimes
  emitted thousands of spaces, tabs and carriage returns between JSON fields
  until it hit the output limit (2,041 of 2,048 characters in one select
  response; 3 of 6 replays). The per-request `disable_any_whitespace` and
  `whitespace_pattern` options did not stop it under the default backend. With
  this server setting, 8 of 8 replays of the same request returned compact JSON
  in 39 to 63 tokens.

## Test

First confirm that the process on the port is yours. `ss` shows process
details only for your own processes, so an empty `users:` field means another
account owns the listener; do not send the key to it.

```
ss -ltnp | grep ':18473 '
curl -s http://127.0.0.1:18473/v1/models -H @"$HOME/.olmo_auth_header"
curl -s http://127.0.0.1:18473/v1/chat/completions -H @"$HOME/.olmo_auth_header" \
  -H "Content-Type: application/json" \
  -d '{"model":"allenai/Olmo-3-7B-Instruct","messages":[{"role":"user","content":"In one sentence, what is crude oil?"}],"max_tokens":60}'
```

`/v1/models` must list `allenai/Olmo-3-7B-Instruct`; a 401 means the listener
does not hold your key.

## Using the server from the Mac

The Mac needs its own copy of the key. Copy it over SSH into files only you can
read, without pasting it anywhere:

```
(umask 077; ssh <user>@<server> 'cat ~/.olmo_api_key' > ~/.olmo_api_key)
(umask 077; printf 'Authorization: Bearer %s\n' "$(cat ~/.olmo_api_key)" > ~/.olmo_auth_header)
```

The simulator reads the key as `LOCAL_MODEL_API_KEY` from the project's local
`.env` (see the README's self-hosted Olmo section); `.env.example` has only a
placeholder, and `LOCAL_MODEL_BASE_URL` defaults to this guide's port.

Forward the port, then run the Test commands on the Mac:

```
ssh -N -L 18473:127.0.0.1:18473 <user>@<server>
```

## Serving the country adapters

[`start-olmo-adapters.sh`](start-olmo-adapters.sh) starts the same server with the
four country LoRA adapters of one training run loaded (copy it to the server as
`~/sovereign-agents/start-olmo-adapters.sh`, mode 700):

```
tmux new-session -d -s olmo-serve "~/sovereign-agents/start-olmo-adapters.sh 0 ~/sovereign-agents-data/training/m7-run1"
```

- It refuses to start unless each country has exactly one adapter directory in the
  run, at most one neutral adapter directory, and each adapter's
  `training_record.json` names the served base model and revision.
- Each adapter is served as `<run>-<name>`, for example `m7-run1-china` or
  `m7-run1-neutral`;
  `/v1/models` lists them beside the base model, which stays available under its
  own name. Base-model and adapter runs can therefore share one server.
- The extra flags are `--enable-lora --max-loras <number of adapters>
  --max-lora-rank 64`, so every adapter of the run stays on the GPU. The memory
  budget with them is recorded in STATUS.md when the server is first started
  this way.
- The simulator sends each country to its adapter when `.env` sets
  `LOCAL_MODEL_COUNTRY_MODELS`, for example
  `CN=m7-run1-china,US=m7-run1-united_states,RU=m7-run1-russia,IR=m7-run1-iran`.
  Countries left out use the base model. The neutral control condition sends every
  country to the neutral adapter (`CN=m7-run1-neutral,US=m7-run1-neutral,...`).
  Each recording keeps these names (`country_models`) and the model name the server returned for every request.

## Open issues

- Serving on a Unix socket would stop other local users from reaching the
  server at all; test whether vLLM 0.32.0 supports it.
- A newer CUDA compiler, from the administrator or inside the environment,
  would allow FlashInfer kernels and an fp8 KV cache.
