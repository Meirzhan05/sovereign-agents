# Neutral control training corpus (phase1-v7)

Built 2026-11-12T21:23:11+00:00 from code a32e40b234. Every document is dated no later than 2024-12-31. Counts are Olmo 3 tokens of the training text unless marked words.

**Size:** 2,839 documents, 4,680,940 tokens (3,344,938 words); train 4,212,857 tokens in 2,563 documents, holdout 468,083 tokens in 276 documents. Every corpus is capped at 4,681,400 tokens, the total of the smallest country (China).

## Sources

| Source | Documents | Tokens | Share | Dates | License | License class |
|---|---:|---:|---:|---|---|---|
| wikipedia_en_20231101 | 2,839 | 4,680,940 | 100.0% | 2023-11-01 to 2023-11-01 | CC BY-SA 4.0 (and GFDL) — Wikipedia article text | share_alike |

Translation status (tokens): original_english 4,680,940.

## How it was selected

Pool: English Wikipedia, dump of 1 November 2023 (wikimedia/wikipedia, 20231101.en) (https://huggingface.co/datasets/wikimedia/wikipedia), files train-00000-of-00041.parquet, train-00001-of-00041.parquet, train-00002-of-00041.parquet, train-00003-of-00041.parquet, train-00004-of-00041.parquet, train-00005-of-00041.parquet, train-00006-of-00041.parquet, train-00007-of-00041.parquet, train-00008-of-00041.parquet, train-00009-of-00041.parquet, train-00010-of-00041.parquet, train-00011-of-00041.parquet, train-00012-of-00041.parquet, train-00013-of-00041.parquet, train-00014-of-00041.parquet, train-00015-of-00041.parquet, train-00016-of-00041.parquet, train-00017-of-00041.parquet, train-00018-of-00041.parquet, train-00019-of-00041.parquet, train-00020-of-00041.parquet, train-00021-of-00041.parquet, train-00022-of-00041.parquet, train-00023-of-00041.parquet, train-00024-of-00041.parquet, train-00025-of-00041.parquet, train-00026-of-00041.parquet, train-00027-of-00041.parquet, train-00028-of-00041.parquet, train-00029-of-00041.parquet, train-00030-of-00041.parquet, train-00031-of-00041.parquet, train-00032-of-00041.parquet, train-00033-of-00041.parquet, train-00034-of-00041.parquet, train-00035-of-00041.parquet, train-00036-of-00041.parquet, train-00037-of-00041.parquet, train-00038-of-00041.parquet, train-00039-of-00041.parquet, train-00040-of-00041.parquet; text as of 2023-11-01. Read 6,407,814 articles; dropped 18,570 under 10 words, 5,876,203 not tagged trade, energy, diplomacy, economy, 353,021 naming one of the four countries, 91 not English and 132 by the holdout-event screen. The pool left 159,797 articles (203,904,885 tokens). The sample matches the country corpora's topic shares: each combination of the kept tags gets the mean of its share in the four country corpora, filled by a seeded random sample of whole articles (topic shares in `balance.md`). Screen and cap drops are in `dropped.jsonl`; the pool filters' drops are counted only.

Seed `sovereign-agents-phase1-v5`: documents are ordered by SHA-256 of seed, purpose and id and added while they fit; the holdout is a second such order holding 10% of the tokens. The holdout-event screen uses phrases-v1.json, phrases-v2.json (119 decisive phrases) and the 159 rules of probes/event_scan.py (advance-2025, anticipation, events) with a post-cutoff date in the same window; hits are in `screen_log.jsonl`.

## Licenses and cautions

- License check passed: no ACLED data, no RFE/RL content, every document has a known license class, nothing dated after the cutoff.
- `share_alike` (CC BY-SA): derived text released later keeps the license.
- Wikipedia text is in Olmo 3's pretraining mix: the control adds subject matter the base model has seen, in an encyclopedic register unlike the speeches, briefings and news of the country corpora.

## Files

- `neutral.train.jsonl`: SHA-256 `50f94ae04ce1440a12856ff3cc6469f4ae7436d84bdcc1aaf0cdebf91d7d9a25`
- `neutral.holdout.jsonl`: SHA-256 `566364a418690320ea24e8cf600cb6df94676596c3ac049c1c7a977634dfc069`
