# Training recipe trial (Milestone 7) — November 5, 2026

A small LoRA trial on the Stetson server's GPU 1 to settle memory, speed and the
first-stage recipe before the final corpora exist (ADRs 0030, 0031). It used a small
sample of the existing phase1-v4 build, not the final corpus. `olmo-serve` on GPU 0
was not stopped or touched; GPU 1 was checked free (no compute process, under
1,000 MiB used) before every run, and only the trial's own process used it.

Recipe values are to be chosen only by validation loss on held-out documents (all
dated 2024 or earlier), never by a simulation or baseline score (holdout plan Section
7, TM1). This trial reports the losses; it does not choose the recipe, which is the
owner's decision. No simulation-format examples were used (owner decision, November 5).

## Setup

- **Environment.** `~/sovereign-agents/.venv-train` (uv, CPython 3.12.3), separate from
  `.venv-serve` and `.venv-scan`, which were not touched. Pinned in
  `training/requirements-train.txt`: torch 2.15.0 (CUDA 13.2 wheels; driver 580.65.06,
  CUDA 13.0), transformers 5.22.1, TRL 1.17.1, PEFT 0.21.2, accelerate 1.15.0,
  datasets 5.1.0, bitsandbytes 0.50.2.
- **Model.** `allenai/Olmo-3-7B-Instruct` at revision
  `6e5971d9eba42665f5bd5a0fcf047f299ce1dccc`, the revision `olmo-serve` runs, read from
  the server's Hugging Face cache. No token was needed (the model is not gated).
- **Code.** `training/` (commits f911f1d and c2b7440 for the probes and stage A,
  6981bcf for stage B and the long-window probes; the training code is the same in
  all three apart from the attention option added in 9cedbe4), deployed with `git archive` to
  `~/sovereign-agents/training-code/<commit>/` with a `COMMIT` file that every run
  record cites. Run with `python -m training.trial --grid training/configs/<grid>.toml
  --gpu 1` in tmux.
- **Data.** `~/sovereign-agents-data/corpus/phase1-v4-with-terms-unclear` (corpus
  version phase1-v4, corpus code dbe0cfa, clean, with the terms-unclear news per ADR
  0035; manifest sha256 `a6183dfd…`). Pooled sample of all four countries: about
  250,000 training tokens and 50,000 validation tokens per country (20,000 in the
  probes), 1,003,520 training tokens in 490 windows of 2,048. The held-out split is by a
  hash of the document ID (5% of each country's documents), so a document is never in
  both. In the sweep's validation sample (98 windows, 200,704 tokens) the documents run
from May 1869 (US) to December 8, 2024 (Iran); every one is dated 2024 or earlier. Olmo 3's
  tokenizer gives 1.237 tokens per corpus word on this sample.
- **Recipe held fixed.** LoRA on all linear layers, dropout 0.05, alpha = 2 × rank,
  bf16, gradient checkpointing, SDPA attention, AdamW (fused), cosine schedule with 3%
  warmup, batch 1 × 16 accumulation (32,768 tokens per optimizer step), seed 1234.
  Stage 1 trains on document text only (other speakers stay out), each document
  followed by EOS, joined and cut into fixed windows.

## Memory and speed

Peak memory is PyTorch's reserved memory during training (add about 0.5 GiB for the
CUDA context; `nvidia-smi` showed 16.6 GiB for the first row). Speed is training tokens
per second of the Trainer's training time. That excludes the separate before and after
evaluations but includes the Trainer's own evaluation at the last step (10.9 s of the
first row's 105.1 s, at about 20,000 validation tokens per country), so training alone
ran faster: about 2,090 tokens per second for the first row.

| Probe | Method | Window | Steps | Peak reserved (GiB) | Tokens/s |
| --- | --- | ---: | ---: | ---: | ---: |
| r16 | LoRA bf16 | 2,048 | 6 | 15.75 | 1,871 |
| r64 | LoRA bf16 | 2,048 | 6 | 17.67 | 1,844 |
| r16, batch 2 × 8 | LoRA bf16 | 2,048 | 6 | 17.16 | 1,640 |
| r16 | LoRA bf16 | 4,096 | 4 | 17.18 | 1,323 |
| r16 | LoRA bf16 | 8,192 | 3 | 19.92 | 1,051 |
| r16 | LoRA bf16 | 16,384 | — | failed (see below) | — |
| r16 | QLoRA (4-bit NF4) | 2,048 | 6 | 8.61 | 1,479 |
| r16 | LoRA bf16 | 12,288 | 2 | 23.01 | 805 |
| r16 | LoRA bf16, FlexAttention | 16,384 | — | out of memory | — |
| r16 | LoRA bf16, FlexAttention | 2,048 | 6 | 15.72 | 1,744 |
| r16 | QLoRA (4-bit NF4) | 12,288 | 2 | 19.15 | 730 |
| r16 | QLoRA (4-bit NF4) | 16,384 | — | failed (see below) | — |
| r16, stage 2 (template Q&A) | LoRA bf16 | ≤ 1,024 | 6 | 15.75 | 1,089 |

- **LoRA fits; QLoRA is not needed for the first run.** The bf16 model loads in
  13.75 GiB, and training at 2,048 tokens peaks at 15.8 GiB (r16) or 17.7 GiB (r64) of
  24 GiB. QLoRA halves memory but is 21% slower and starts from a slightly worse
  validation loss (2.714 against 2.702, the cost of quantizing the frozen base).
- **Long examples do not fit yet, even with QLoRA.** At 16,384 tokens both SDPA runs
  failed in the first training step. Their records keep only "exit code 1": the
  out-of-memory error (asking for 344 MiB with about 22 GiB allocated) was read from
  the tmux console at the time, and no log file kept it (the trial driver did not log
  failures then, and the probe log was overwritten by a later `tee`). Treat the cause
  as observed but not on record. If it was memory, weights are not the limit (QLoRA
  failed too); activations are. Two likely causes: SDPA cannot use its
  memory-efficient kernel with Olmo 3's sliding-window mask, so it materializes
  attention scores, and the fp32 logits over the 100,278-token vocabulary take about
  6.1 GiB at 16,384 tokens (16,384 × 100,278 × 4 bytes = 6.57 GB).
  The first run needs neither (Q&A pairs are short; simulation-format examples are a
  backup only). If the backup is used, fixes to try are FlexAttention (now a config
  option), FlashAttention 2 (needs a build against the server's CUDA), and chunked
  cross-entropy.
- **Follow-up long-window probes (November 6).** 12,288 tokens fits with bf16 LoRA,
  but only just: 23.0 GiB reserved of the 23.5 GiB PyTorch can use, at 805 tokens
  per second. QLoRA at 12,288 peaks at 19.2 GiB and runs at 730 tokens per second.
  FlexAttention does not rescue 16,384: it ran out of memory in the first step
  (22.1 GiB allocated, asking for 688 MiB more; this error is kept in the retained log
  `~/sovereign-agents/logs/m7-probe-long.log`). At 2,048 it matches SDPA's memory
  (15.7 GiB) and is 7% slower (1,744 against 1,871 tokens per second), so SDPA stays
  the default. FlashAttention 2 and chunked cross-entropy were not tried (not
  measured). So 12,288 tokens is the longest example measured to fit on one 24 GB
  card, with no headroom in bf16.
- **Longer windows are slower per token** (1,871 → 1,323 → 1,051 tokens/s from 2,048 to
  8,192), for the same reason. 2,048 is the stage-1 window. A batch of 2 was slower
  than 1 × 16 accumulation and is not used.
- **Stage 2 runs** on template Q&A pairs (verbatim document openings, trial only):
  loss on the answer only, validation loss 2.912 → 2.757 in 6 steps, 1,089 tokens/s
  (short examples at batch 1; batching or packing would speed this up). Its 874
  examples averaged 215 tokens against a 1,024-token window. Examples cut at the
  window were not counted then (the code now drops and counts them), but none is
  likely: answers were at most 120 words.

## Recipe sweep (stage 1)

All runs: the same 1,003,520 training tokens (490 windows of 2,048, 31 optimizer
steps per pass) and the same 200,704 validation tokens (98 windows, about 50,000 per
country). Validation was evaluated every 7 steps and at the last step: five
in-training evaluations in a one-pass run (steps 7, 14, 21, 28 and 31), about 27 s
each, so 136 to 139 s of each run's 620 to 637 s. Validation loss before training is
2.7158 in every run. Tokens per second here include those evaluations; training alone
ran at about 2,020 to 2,070 tokens per second. Every run used one seed (1234), so no
difference below has a measured run-to-run spread. In the records, the last two points
of each validation curve are the same evaluation done twice (the Trainer's at the last
step and a separate one after it; the code now reuses the Trainer's).

**Stage A: rank × learning rate, one pass** (alpha = 2 × rank).

| Rank | Learning rate | Validation loss after | Train loss | Tokens/s | Peak reserved (GiB) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 5e-5 | 2.4803 | 2.594 | 1,618 | 15.75 |
| 16 | 1e-4 | 2.4187 | 2.527 | 1,607 | 15.75 |
| 16 | 2e-4 | 2.3760 | 2.480 | 1,590 | 15.75 |
| 16 | 4e-4 | 2.3350 | 2.441 | 1,596 | 15.75 |
| 64 | 5e-5 | 2.4068 | 2.507 | 1,574 | 17.67 |
| 64 | 1e-4 | 2.3686 | 2.466 | 1,574 | 17.67 |
| 64 | 2e-4 | 2.3292 | 2.430 | 1,566 | 17.67 |
| 64 | 4e-4 | **2.2907** | 2.397 | 1,575 | 17.67 |

In this single-seed grid, validation loss is lower at every higher learning rate and
at rank 64 than at rank 16, and the curves are flat by the last quarter of the pass
(the cosine schedule has decayed); none of these runs diverged. The best pair, rank 64 at 4e-4, sits on the edge
of the grid in both directions, so stage B extended the edge before trying more
passes.

**Stage B: the edge of the grid, and more passes.**

| Run | Rank | Learning rate | Passes | Validation loss after | Lowest during the run | Train loss | Peak reserved (GiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Stage A best | 64 | 4e-4 | 1 | 2.2907 | 2.2907 | 2.397 | 17.67 |
| B-r64-lr8e-4 | 64 | 8e-4 | 1 | 2.2791 | 2.2791 | 2.405 | 17.67 |
| B-r128-lr4e-4 | 128 | 4e-4 | 1 | 2.2716 | 2.2716 | 2.378 | 20.43 |
| B-r64-lr4e-4-p2 | 64 | 4e-4 | 2 | 2.2544 | 2.2544 | 2.270 | 17.67 |
| B-r64-lr4e-4-p3 | 64 | 4e-4 | 3 | 2.2744 | 2.2459 (step 56) | 2.147 | 17.67 |

- **The grid's edge.** Doubling the learning rate (8e-4) or the rank (128) gave
  validation losses 0.012 and 0.019 lower, against 0.04 to 0.06 per doubling inside
  stage A. These are single runs with one seed, and the run-to-run spread is not
  measured, so differences this small may not hold in a repeat; the most this shows is
  that the gains are smaller at the edge. Rank 128 needs 20.4 GiB and makes a
  1.2 GB adapter (611 MB at rank 64). Rank 128 at 8e-4 was not run (not measured).
- **Passes.** Two passes over the 1M-token sample gave the lowest final validation
  loss of any run (2.2544). The three-pass run reached its lowest, 2.2459, at step 56,
  late in the second pass (pass 3 is steps 63 to 93). It was still 2.2465 at step 63,
  rose to 2.284 at step 70 and ended at 2.2744, while train loss kept falling to 2.147.
  That pattern is consistent with the adapter fitting the repeated sample rather than
  the held-out documents, but it is one run. The two- and three-pass runs also differ
  in more than pass count: the cosine schedule stretches over 62 or 93 steps, so at
  the same step the three-pass run had a higher learning rate, and their curves are
  not a clean comparison of passes. The adapter at step 56 was not kept (the trial
  saved no checkpoints; the code now saves the adapter at every evaluation). This
  sample is small (about 250,000 training tokens per country), so how many passes the
  final corpora can take is not settled by this run.
- **No recipe is chosen here.** The owner chooses from these validation losses (TM1).
  Pass counts and rank-128 runs at the final corpus size were not measured.

## Time for the full five adapters

At 1,871 tokens per second (r16, LoRA bf16, window 2,048, the probe's figure including
one small end-of-stage evaluation), one pass over one million tokens takes 8.9 minutes
on one RTX 4090. With 1.237 tokens per word:

| Corpus | Tokens per pass | One GPU, per pass |
| --- | ---: | ---: |
| China (phase1-v4 opt-in, 6.18M words) | 7.65M | 1.1 h |
| United States (28.36M words) | 35.07M | 5.2 h |
| Russia (35.30M words) | 43.66M | 6.5 h |
| Iran (6.88M words) | 8.51M | 1.3 h |
| Four countries, uncapped | 94.9M | 14.1 h |
| Five adapters, each capped at China's size | 38.2M | 5.7 h |
| Five phase1-v5 corpora, about 4.68M tokens each (reported, not measured here) | 23.4M | 3.5 h |

The final corpora are still being built and the balancing rule (ADR 0030's open
question) was not decided when this trial ran, so the first rows bound the range. The
final phase1-v5 corpora have since been built at about 4.68 million tokens each (five
corpora, reported by the corpus session; the build is on branch
`claude/jolly-nash-a764ec`), so the last row is the relevant one: about 42 minutes
per adapter per pass on one GPU. Two passes double it (about 7 hours for all five on
one GPU). Training alone measured about 2,020 to 2,090 tokens per second, so these
times are about 10% high for training alone. Evaluating as often as the sweep did
(every 7 steps on 200,000 tokens) brought the sweep to about 1,600 tokens per second
overall, about 17% slower than 1,871.
With both GPUs (which needs `olmo-serve` paused), adapters train in parallel: about
7.6 hours of wall time per pass uncapped (Russia and China on one GPU; the US, Iran
and the neutral adapter on the other) or about 3.4 hours capped (three adapters on one
GPU). On GPU 1 alone, double the wall time. Stage 2 adds time in proportion to the Q&A
pairs' size, which is not known yet. Validation sets should be capped (for example
200,000 tokens per country); 5% of Russia's documents would be about 2.2 million
tokens. Evaluation ran at about 7,350 tokens per second (27.3 s for 200,704 tokens),
so that is about 5 minutes per evaluation.

## Not settled by this trial

- The stage-2 recipe: no real Q&A pairs exist yet, and template pairs teach nothing
  beyond stage 1. Its learning rate and passes are chosen the same way once pairs
  exist, by validation loss on pairs from held-out documents.
- The neutral adapter's corpus (ADR 0031 names the condition, not its documents).
- Whether the sample's best values hold at full size: a 1M-token pooled sample favors
  more passes and a higher learning rate than tens of millions of tokens may. The
  final run should evaluate validation loss within each pass and report it.
- vLLM serving of the adapters: rank 16 adapters are 153 MB (fp32), rank 64 are
  611 MB; `--max-lora-rank` and adapter slots need the memory re-check the serving
  guide lists.
- The 3.5 phrase scan of Q&A pairs, which this script does not run.
- The system turn of the Q&A examples (owner decision). Without one, Olmo 3's chat
  template inserts its default ("You are a helpful function-calling AI assistant..."),
  but the simulation always sends its own system prompt when it serves the model
  (`sovereign_agents/local_provider.py`). Training on one and serving with the other
  is a mismatch. `corpus.qa_system_prompt` now sets it; the trial's stage-2 probe used
  the template default.

## Files

On the server, `~/sovereign-agents-data/training/trial-2026-11-05/`: one folder per run
with `data_summary.json` and `adapter/` (final weights, the config copy and
`training_record.json`; no intermediate checkpoints were saved), the merged configs in
`configs/`, and `summary.json`. Console logs: `~/sovereign-agents/logs/m7-probe.log`
(the first seven probes), `m7-recipe-b.log` (stage B) and `m7-probe-long.log`; the
16,384-token SDPA probes and stage A have no retained log. The
trial adapters are for the recipe only and are not served or used in any simulation.
