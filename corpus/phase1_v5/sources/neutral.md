# Neutral control training corpus (phase1-v5)

Built 2026-11-06T03:48:23+00:00 from code bcb79c43d5. Every document is dated no later than 2024-12-31. Counts are Olmo 3 tokens of the training text unless marked words.

**Size:** 4,189 documents, 4,681,390 tokens (3,375,573 words); train 4,213,265 tokens in 3,775 documents, holdout 468,125 tokens in 414 documents. Every corpus is capped at 4,681,400 tokens, the total of the smallest country (China).

## Sources

| Source | Documents | Tokens | Share | Dates | License | License class |
|---|---:|---:|---:|---|---|---|
| wikipedia_en_20231101 | 4,189 | 4,681,390 | 100.0% | 2023-11-01 to 2023-11-01 | CC BY-SA 4.0 (and GFDL) — Wikipedia article text | share_alike |

Translation status (tokens): original_english 4,681,390.

## How it was selected

Pool: English Wikipedia, dump of 1 November 2023 (wikimedia/wikipedia, 20231101.en) (https://huggingface.co/datasets/wikimedia/wikipedia), files train-00010-of-00041.parquet, train-00020-of-00041.parquet, train-00030-of-00041.parquet; text as of 2023-11-01. Read 468,864 articles; dropped 1,431 under 10 words, 437,936 not tagged trade, energy, diplomacy, economy, 18,158 naming one of the four countries, 8 not English and 10 by the holdout-event screen. The pool left 11,321 articles (12,890,128 tokens); a seeded random sample of whole articles fills the cap.

Seed `sovereign-agents-phase1-v5`: documents are ordered by SHA-256 of seed, purpose and id and added while they fit; the holdout is a second such order holding 10% of the tokens. The holdout-event screen uses docs/research/probe-set/phrases-v1.json (63 decisive phrases) and the scheduled-event rules of probes/event_scan.py with a post-2024 date in the same window; hits are in `screen_log.jsonl`.

## Licenses and cautions

- License check passed: no ACLED data, no RFE/RL content, every document has a known license class, nothing dated after the cutoff.
- `share_alike` (CC BY-SA): derived text released later keeps the license.
- Wikipedia text is in Olmo 3's pretraining mix: the control adds subject matter the base model has seen, in an encyclopedic register unlike the speeches, briefings and news of the country corpora.

## Files

- `neutral.train.jsonl`: SHA-256 `afdbabab40bd025eb05004f569b13f3f3cc5d177e078e8e97ea1d118a69f4cc7`
- `neutral.holdout.jsonl`: SHA-256 `0496d5a1851514c988d5158aa8e48db7e3f1f8c1f0c966dced1028927f8ed348`
