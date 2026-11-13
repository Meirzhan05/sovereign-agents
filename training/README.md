# Adapter training (Milestone 7)

LoRA adapters on `allenai/Olmo-3-7B-Instruct`, revision
`6e5971d9eba42665f5bd5a0fcf047f299ce1dccc` (the revision `olmo-serve` runs), with one
shared recipe for the four country adapters and the neutral one (ADRs 0030, 0031).
QLoRA (`lora.method = "qlora"`) is the fallback for examples that do not fit in bf16
LoRA on one 24 GB GPU. DoRA is deferred (ADR 0031).

| File | What it does |
| --- | --- |
| `config.py` | One TOML file per run; unknown keys are refused; base model and revision are fixed |
| `data.py` | Held-out split by document ID, token windows for stage 1, Q&A checks (holdout plan 3.7) and chat examples for stage 2 |
| `train.py` | Trains one adapter: stage 1 continued pretraining (`[cpt]`), stage 2 Q&A fine-tuning (`[sft]`, loss on the answer only), same adapter |
| `record.py` | `training_record.json`: config and its sha256, base model, corpus version and file hashes, library versions, code commit, adapter hashes |
| `evaluate.py` | Cross-corpus held-out loss: the base model and every adapter on every corpus's holdout (country specificity, change on the neutral holdout) |
| `trial.py` | Runs a grid of configs one at a time on one GPU, checking first that the GPU is free |
| `gpu.py` | The free-GPU check (no compute process, under 1,000 MiB used) |
| `configs/` | `m7-run1-<country>.toml`, the first training run (owner decision B3, November 10), and `m7-run1-neutral.toml`, the neutral adapter on phase1-v7 (B4, November 12); `trial-base.toml` plus the probe and recipe grids of the November 5 trial |
| `requirements-train.txt` | The server environment's pinned versions |

Recipe values (rank, learning rate, passes) are chosen only by validation loss on
held-out documents, which are all dated 2024 or earlier, never by a simulation or
baseline score (holdout plan Section 7, TM1). Simulation-format examples are not part
of the first run (owner decision, November 5, 2026).

## Server environment

Separate from `.venv-serve` (vLLM) and `.venv-scan`, because vLLM pins its own torch
and transformers:

```bash
cd ~/sovereign-agents && ~/.local/bin/uv venv .venv-train --python /usr/bin/python3.12
```

```bash
cd ~/sovereign-agents && VIRTUAL_ENV=$PWD/.venv-train ~/.local/bin/uv pip install -r requirements-train.txt
```

(copy `training/requirements-train.txt` to the server first). The model is read from the
Hugging Face cache already filled for serving; Olmo 3 is not gated, so no token is needed.

## Deploy the code

Training runs from a committed tree, so the record can name the commit. From the Mac:

```bash
sha=$(git rev-parse HEAD); git archive --format=tar HEAD training | ssh <user>@<server> "d=~/sovereign-agents/training-code/$sha; mkdir -p \$d && tar -x -C \$d && echo $sha > \$d/COMMIT && ln -sfn \$d ~/sovereign-agents/training-code/current"
```

## Run

Check the GPU first; `olmo-serve` holds GPU 0 and must not be disturbed:

```bash
nvidia-smi --query-gpu=index,memory.used --format=csv
```

One adapter, in tmux:

```bash
cd ~/sovereign-agents/training-code/current && tmux new-session -d -s m7-train "umask 077; CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=1 ../../.venv-train/bin/python -m training.train --config <config.toml> 2>&1 | tee -a ~/sovereign-agents/logs/m7-train.log"
```

The first training run, one country adapter per GPU (two at a time, after checking both
GPUs are free; `olmo-serve` must be stopped first if it is running):

```bash
cd ~/sovereign-agents/training-code/current && for pair in "0 china" "1 united_states"; do set -- $pair; tmux new-session -d -s m7-$2 "umask 077; CUDA_DEVICE_ORDER=PCI_BUS_ID CUDA_VISIBLE_DEVICES=$1 ../../.venv-train/bin/python -m training.train --config training/configs/m7-run1-$2.toml 2>&1 | tee -a ~/sovereign-agents/logs/m7-run1-$2.log"; done
```

then Russia and Iran the same way, and the neutral adapter (`m7-run1-neutral.toml`). The
country configs read phase1-v6 and the neutral config phase1-v7 (its country files are
identical to phase1-v6's), all with `corpus.split =
"files"`: `<corpus>.train.jsonl` is trained on and `<corpus>.holdout.jsonl` (the build's
10% holdout) is the validation set. The default `"hash"` split re-splits one
`<corpus>.jsonl` by document ID, as the trial did on phase1-v4.

`--dry-run` tokenizes and counts the data without a GPU. A real run also prepares and
checks the data before it loads the model, so an empty stage fails at once. A grid:

```bash
cd ~/sovereign-agents/training-code/current && tmux new-session -d -s m7-trial "umask 077; ../../.venv-train/bin/python -m training.trial --grid training/configs/trial-recipe.toml --gpu 1 2>&1 | tee -a ~/sovereign-agents/logs/m7-trial.log"
```

Outputs go to `<run.output_dir>/<run.name>/`: `data_summary.json`; `train.log` (grid
runs; appended, never overwritten); `checkpoints/<stage>/checkpoint-<step>/` with the
adapter weights at every validation evaluation (`options.save_checkpoints`, on by
default; weights only, so a stopped run restarts from the beginning, and a rank-64
checkpoint is about 0.6 GB); `adapter-after-cpt/` when a second stage follows; and
`adapter/` with the final PEFT weights, the config copy and `training_record.json`. `adapter_sha256` in the
record (a hash over `adapter_model.safetensors` and `adapter_config.json`) is the value
a recording cites (ADR 0030). A finished run is never overwritten. A grid skips a finished run only if its
recorded config matches the grid's; otherwise it stops and asks for a new run name.
A failed run's `summary.json` entry keeps its last exception line and log tail.

## Cross-corpus evaluation

After training, every adapter and the base model are scored on every corpus's holdout
file (loss in nats per predicted token; windows built exactly as the training run's
validation set, so an adapter's number on its own corpus matches its final `eval_loss`):

```bash
cd ~/sovereign-agents/training-code/current && R=~/sovereign-agents-data/training/m7-run1 && tmux new-session -d -s m7-eval "umask 077; ../../.venv-train/bin/python -m training.evaluate --corpus-dir ~/sovereign-agents-data/corpus/phase1-v6 --out $R/eval-$(date +%Y%m%d) --gpu 1 --adapter china=$R/china-r64-lr4e-4-p2/adapter --adapter united_states=$R/united_states-r64-lr4e-4-p2/adapter --adapter russia=$R/russia-r64-lr4e-4-p2/adapter --adapter iran=$R/iran-r64-lr4e-4-p2/adapter 2>&1 | tee -a ~/sovereign-agents/logs/m7-eval.log"
```

`eval.md` gives the loss table; the gain over the base model per corpus, with the
largest gain in each column marked (the corpus's own adapter should gain most; compare
down a column, since corpora differ in difficulty); each adapter's own gain against its
mean gain on the other countries; and the change on the neutral holdout. The neutral
corpus is topic-matched, so that last check only catches damage close to the training
topics. `eval.json` adds the adapter weight hashes, holdout file hashes, window counts
and timings. An adapter whose training record names another base revision or holdout
file is refused. No pass mark is set. About 4.5 minutes per model on one RTX 4090
(November 10 smoke runs: base alone, and two trial adapters, 20 windows per corpus).

## Q&A pairs

`corpus.qa_file` is JSONL, one pair per line:

```json
{"id": "...", "country": "china", "question": "...", "answer": "...",
 "source_doc_id": "<corpus id>", "source_date": "YYYY-MM-DD", "generator": "<template or model@version>"}
```

A pair is rejected unless its source document is in the corpus with that date (no
later than December 2024), the countries match, a generator is named, and every number
and every capitalized word in the answer appears in the source (3.7). A capitalized
word that opens a sentence or a quote may instead appear in the source in lower case
(so "The" passes, "Kazakhstan" does not); a lower-case mention of a name, such as a
source with only "turkey" for an answer's "Turkey", would let that one through. An
example longer than `sft.max_length` is dropped, never cut, and counted in
`data_summary.json` (`prompt_too_long`, `answer_too_long`).

`corpus.qa_system_prompt` sets the system turn of every Q&A example. Left empty, Olmo
3's chat template inserts its own default ("You are a helpful function-calling AI
assistant..."), which differs from the system prompt the simulation sends when it
serves the adapter. Which one to train with is the owner's decision; the record
names the one used. A pair is held out
exactly when its source document is. The 3.5 phrase scan of generated pairs is a
separate step before training and is not run by this script. `qa_template_pairs` makes
verbatim-opening pairs for testing the stage only; they are not a training source.
