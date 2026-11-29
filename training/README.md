# Adapter training

This folder holds the code that trains the five LoRA adapters used in the study. It also
holds the code for the two checks on those adapters.

All adapters start from the same base model: `allenai/Olmo-3-7B-Instruct`, revision
`6e5971d9eba42665f5bd5a0fcf047f299ce1dccc`. There are four country adapters (China,
United States, Russia, Iran). Each one trains on that country's own documents. The fifth
adapter is neutral. It trains on English Wikipedia text about the same topics. The corpora
come from [`../corpus/README.md`](../corpus/README.md).

## The recipe

All five adapters use the same settings. Only the training documents differ.

| Setting | Value |
| --- | --- |
| LoRA rank, alpha, dropout | 64, 128, 0.05 |
| Layers adapted | all linear layers |
| Learning rate | 4e-4, cosine decay, 3% warm-up |
| Passes over the data | 2 |
| Window length | 2,048 tokens |
| Batch size | 16 windows (1 window per step, 16 steps accumulated) |
| Optimizer steps | 258 |
| Seed | 1234 |
| Text format | plain documents, no chat format |
| Training size | about 4.21 million tokens per corpus |
| Hardware and time | one RTX 4090 per adapter, about 80 minutes each |

An earlier trial chose these values. It compared settings by the lowest loss on held-out
documents (`trial.py`, `configs/trial-*.toml`). It did not use any other score.

## Setup on the GPU server

Training needs a Linux machine with an NVIDIA GPU of 24 GB or more. Create a separate
Python environment from the pinned package list. Python 3.12 was used.

```bash
uv venv .venv-train --python python3.12
VIRTUAL_ENV=$PWD/.venv-train uv pip install -r training/requirements-train.txt
```

The base model downloads from Hugging Face on first use. It is not gated, so no token is
needed. Corpus paths in the config files start with `~/sovereign-agents-data/`. Edit them
if your data lives elsewhere.

## Train one adapter

Run this from the repository root. Choose the GPU with `CUDA_VISIBLE_DEVICES`.

```bash
CUDA_VISIBLE_DEVICES=0 python -m training.train --config training/configs/m7-run1-china.toml
```

Add `--dry-run` to count the data with the tokenizer only. This needs no GPU. A real run
also prepares and checks the data before it loads the model.

The config files are `m7-run1-china.toml`, `m7-run1-united_states.toml`,
`m7-run1-russia.toml`, `m7-run1-iran.toml` and `m7-run1-neutral.toml`. The name "m7-run1"
is only the name of the training run used in the study. The five files differ only in the
corpus and the run name. The country files read corpus `phase1-v6`. The neutral file reads
`phase1-v7`. Both use the corpus build's own split: `<corpus>.train.jsonl` trains the
adapter and `<corpus>.holdout.jsonl` gives the validation loss.

## Train all five adapters

Two GPUs train two adapters at the same time. Run each command in its own terminal, or in
`tmux`. Start the next pair when the first pair finishes.

```bash
for pair in "0 china" "1 united_states"; do
  set -- $pair
  CUDA_VISIBLE_DEVICES=$1 python -m training.train \
    --config training/configs/m7-run1-$2.toml > train-$2.log 2>&1 &
done
wait
```

Repeat with `"0 russia" "1 iran"`. Then train `neutral` on one GPU.

## Run the two checks

Both checks compare the base model with each adapter. A lower loss means the model predicts
the text better. The scripts set no pass mark. They report the numbers.

**Loss on held-out documents.** This scores the base model and every adapter on the
held-out file of every corpus. An adapter should gain most on its own corpus. Compare
gains down each column, because the corpora differ in difficulty.

```bash
R=~/sovereign-agents-data/training/m7-run1
python -m training.evaluate --corpus-dir ~/sovereign-agents-data/corpus/phase1-v6 \
  --out $R/eval --gpu 1 \
  --adapter china=$R/china-r64-lr4e-4-p2/adapter \
  --adapter united_states=$R/united_states-r64-lr4e-4-p2/adapter \
  --adapter russia=$R/russia-r64-lr4e-4-p2/adapter \
  --adapter iran=$R/iran-r64-lr4e-4-p2/adapter \
  --adapter neutral=$R/neutral-r64-lr4e-4-p2/adapter
```

The `--out` folder must be new. The script writes `eval.md` (the tables) and `eval.json`
(the same numbers, plus weight hashes and timings). It refuses an adapter that was trained
on another base revision or another held-out file.

**Forgetting test.** This measures loss on Wikipedia articles that are unrelated to the
training topics. A rise in loss means the adapter has become worse at general English.
First draw the sample. This step uses the CPU and the raw Wikipedia dump. Then score the
models.

```bash
python -m training.forgetting sample --raw-root ~/sovereign-agents-data/raw \
  --corpus-dir ~/sovereign-agents-data/corpus/phase1-v7 --out $R/forgetting-sample.jsonl
python -m training.forgetting evaluate --sample $R/forgetting-sample.jsonl \
  --out $R/forgetting --gpu 1 \
  --adapter china=$R/china-r64-lr4e-4-p2/adapter \
  --adapter neutral=$R/neutral-r64-lr4e-4-p2/adapter
```

Add one `--adapter name=path` option for each remaining adapter. The report is
`forgetting.md`, with `forgetting.json` beside it.

## What each file does

| File | What it does |
| --- | --- |
| `config.py` | Reads one TOML file per run. It refuses unknown keys. The base model and revision are fixed. |
| `data.py` | Splits documents into training and validation sets. Cuts text into token windows. Builds optional question-and-answer examples. |
| `train.py` | Trains one adapter. The main step is continued training on plain documents (`[cpt]`). An optional second step is question-and-answer fine-tuning (`[sft]`). The study uses only the first step. |
| `record.py` | Writes `training_record.json`. |
| `evaluate.py` | Loss on held-out documents for the base model and every adapter. |
| `forgetting.py` | Forgetting test on unrelated Wikipedia text. |
| `trial.py` | Runs a grid of configs one after another on one free GPU. This chose the recipe. |
| `gpu.py` | Checks that a GPU is free before a run starts. |
| `configs/` | The five `m7-run1-*.toml` files, and the `trial-*.toml` files from the recipe trial. |
| `requirements-train.txt` | Pinned package versions for the training environment. |

## Outputs

A training run writes to `<output_dir>/<run name>/`, as set in its config file:

- `adapter/` holds the final adapter (PEFT weights), a copy of the config, and
  `training_record.json`. The record lists the config and its hash, the base model and
  revision, the corpus files and their hashes, the library versions, the code commit and
  the adapter's weight hash.
- `data_summary.json` counts the documents, windows and tokens.
- `checkpoints/` holds adapter weights saved at each validation step. A stopped run
  restarts from the beginning, because only the weights are saved.

The script will not overwrite a finished run. Choose a new run name to train again.

To use the trained adapters in the simulation, serve them as described in
[`../serving/README.md`](../serving/README.md).

## Notes and limits

- Each adapter trains with one seed (1234). No run-to-run variation is measured.
- The code also supports QLoRA (`lora.method = "qlora"` in a config file). It loads the base
  model in 4-bit form to save memory. The study did not use it.
- The loss on the neutral held-out file only catches damage close to the training topics.
  The forgetting test covers unrelated text.
- Training documents end on 31 December 2024. The config refuses a later cut-off.
