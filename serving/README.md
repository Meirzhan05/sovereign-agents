# Serving the model

This folder holds the scripts that serve Olmo 3 7B Instruct, and the trained adapters,
with [vLLM](https://github.com/vllm-project/vllm) on a GPU server. The simulation and
the checks send their requests to this server through an SSH tunnel.

| File | What it does |
| --- | --- |
| `start-olmo.sh` | Starts the base model only |
| `start-olmo-adapters.sh` | Starts the base model with the adapters of one training run |

## Requirements

- A Linux server with an NVIDIA GPU with 24 GB of memory (the study used an RTX 4090).
- Python 3.12 and [uv](https://docs.astral.sh/uv/).
- vLLM 0.32.0. Other versions may need different settings.
- The model `allenai/Olmo-3-7B-Instruct`, revision
  `6e5971d9eba42665f5bd5a0fcf047f299ce1dccc`.

## One-time setup on the server

Run every block in a shell with `umask 077`, so that the key and log files are readable
only by you.

1. Create the environment and an API key:

   ```bash
   umask 077
   mkdir -p ~/sovereign-agents && cd ~/sovereign-agents
   uv venv .venv-serve --python 3.12 && source .venv-serve/bin/activate
   uv pip install vllm==0.32.0
   openssl rand -hex 24 > ~/.olmo_api_key
   ```

2. Download the model and patch its chat template. The template in this revision
   crashes vLLM 0.32.0 at startup, because it uses the `tools` variable without
   checking that it exists. The patch only adds that check:

   ```bash
   f="$(python -c "from huggingface_hub import snapshot_download; print(snapshot_download('allenai/Olmo-3-7B-Instruct', revision='6e5971d9eba42665f5bd5a0fcf047f299ce1dccc'))")"
   t=~/sovereign-agents/olmo3_chat_template.jinja
   sed -e 's/if tools is none/if tools is not defined or tools is none/g' \
       -e 's/if tools is not none/if tools is defined and tools is not none/g' \
       "$f/chat_template.jinja" > "$t"
   grep -q 'tools is not defined' "$t" && echo "template patched"
   ```

3. Copy the two scripts to `~/sovereign-agents/` on the server and make them
   executable (`chmod 700`).

## Start the server

Pick a GPU with almost no memory in use (`nvidia-smi`). vLLM needs 95% of the card's
memory. Then start one of the scripts, for example inside `tmux`:

```bash
# Base model only, on GPU 0
~/sovereign-agents/start-olmo.sh 0

# Base model plus the adapters of one training run, on GPU 0
~/sovereign-agents/start-olmo-adapters.sh 0 ~/sovereign-agents-data/training/m7-run1
```

The server listens on `127.0.0.1:18473` and requires the API key. The adapter script
checks that each adapter was trained on the same base model and revision. It serves
each adapter under the name `<run name>-<adapter>`, for example `m7-run1-china` or
`m7-run1-neutral`. The base model stays available under its own name.

Settings that matter, and why:

- **Structured output with no extra whitespace**
  (`--structured-outputs-config '{"backend": "xgrammar", "disable_any_whitespace": true}'`).
  Without it, the model sometimes filled its replies with thousands of spaces until it
  reached the output limit.
- **Context length of 16,384 tokens.** The longest simulation prompts are about
  10,500 tokens.
- **FlashInfer sampler off** (`VLLM_USE_FLASHINFER_SAMPLER=0`). It needs a newer CUDA
  compiler than the study's server had.

If you change a setting in a script, also change `EXPECTED_SERVER_SETTINGS` in
`sovereign_agents/local_provider.py`. Every recording stores the settings it expected.

## Check that it works

```bash
curl -s http://127.0.0.1:18473/v1/models -H "Authorization: Bearer $(cat ~/.olmo_api_key)"
```

The answer must list `allenai/Olmo-3-7B-Instruct` (and the adapters, if you started
them). An answer of 401 means that another process holds the port. Do not send your
key to it.

## Use the server from your own computer

1. Copy the key to your computer, into a file only you can read:

   ```bash
   (umask 077; ssh <user>@<server> 'cat ~/.olmo_api_key' > ~/.olmo_api_key)
   ```

2. Open a tunnel and leave it running:

   ```bash
   ssh -N -L 18473:127.0.0.1:18473 <user>@<server>
   ```

3. In the project's `.env`, set `LOCAL_MODEL_API_KEY` to the key. To give each country
   its own adapter, also set `LOCAL_MODEL_COUNTRY_MODELS`, for example
   `CN=m7-run1-china,US=m7-run1-united_states,RU=m7-run1-russia,IR=m7-run1-iran`.
   Leave it empty to use the base model for every country.

## Security notes

The server binds to `127.0.0.1`, so it is not on the network. On a shared server,
other local users can still reach it. vLLM checks the key only on `/v1` routes, so other
routes answer anyone on the machine. Do not put secrets in prompts.
