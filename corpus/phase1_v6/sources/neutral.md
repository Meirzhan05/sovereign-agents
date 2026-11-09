# Neutral control training corpus (phase1-v6)

Built 2026-11-09T00:22:03+00:00 from code 233c14bc0b. Every document is dated no later than 2024-12-31. Counts are Olmo 3 tokens of the training text unless marked words.

**Size:** 4,287 documents, 4,681,396 tokens (3,376,526 words); train 4,213,271 tokens in 3,860 documents, holdout 468,125 tokens in 427 documents. Every corpus is capped at 4,681,400 tokens, the total of the smallest country (China).

## Sources

| Source | Documents | Tokens | Share | Dates | License | License class |
|---|---:|---:|---:|---|---|---|
| wikipedia_en_20231101 | 4,287 | 4,681,396 | 100.0% | 2023-11-01 to 2023-11-01 | CC BY-SA 4.0 (and GFDL) — Wikipedia article text | share_alike |

Translation status (tokens): original_english 4,681,396.

## How it was selected

Pool: English Wikipedia, dump of 1 November 2023 (wikimedia/wikipedia, 20231101.en) (https://huggingface.co/datasets/wikimedia/wikipedia), files train-00010-of-00041.parquet, train-00020-of-00041.parquet, train-00030-of-00041.parquet; text as of 2023-11-01. Read 468,864 articles; dropped 1,431 under 10 words, 437,936 not tagged trade, energy, diplomacy, economy, 19,972 naming one of the four countries, 7 not English and 5 by the holdout-event screen. The pool left 9,513 articles (10,549,960 tokens); a seeded random sample of whole articles fills the cap. Screen and cap drops are in `dropped.jsonl`; the pool filters' drops are counted only.

Seed `sovereign-agents-phase1-v5`: documents are ordered by SHA-256 of seed, purpose and id and added while they fit; the holdout is a second such order holding 10% of the tokens. The holdout-event screen uses phrases-v1.json, phrases-v2.json (119 decisive phrases) and the 159 rules of probes/event_scan.py (advance-2025, anticipation, events) with a post-cutoff date in the same window; hits are in `screen_log.jsonl`.

## Licenses and cautions

- License check passed: no ACLED data, no RFE/RL content, every document has a known license class, nothing dated after the cutoff.
- `share_alike` (CC BY-SA): derived text released later keeps the license.
- Wikipedia text is in Olmo 3's pretraining mix: the control adds subject matter the base model has seen, in an encyclopedic register unlike the speeches, briefings and news of the country corpora.

## Files

- `neutral.train.jsonl`: SHA-256 `7038409f5bcce680efc559d8ad5f7ab9ad7a874d8de0fd9b899d4746607d0a9b`
- `neutral.holdout.jsonl`: SHA-256 `c198f3ec36a3a1859f62b895e96544ff2bb20b65c9299d928d29c149e57055af`
