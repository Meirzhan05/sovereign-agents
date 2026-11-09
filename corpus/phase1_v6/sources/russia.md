# Russia training corpus (phase1-v6)

Built 2026-11-09T00:22:03+00:00 from code 233c14bc0b. Every document is dated no later than 2024-12-31. Counts are Olmo 3 tokens of the training text unless marked words.

**Size:** 4,324 documents, 4,681,383 tokens (3,880,446 words); train 4,213,254 tokens in 3,817 documents, holdout 468,129 tokens in 507 documents. Every corpus is capped at 4,681,400 tokens, the total of the smallest country (China).

## Sources

| Source | Documents | Tokens | Share | Dates | License | License class |
|---|---:|---:|---:|---|---|---|
| kremlin_en_comai2024 | 1,945 | 2,248,607 | 48.0% | 2000-01-05 to 2023-12-27 | CC BY 4.0 (kremlin.ru content); dataset ODC-By 1.0 | open |
| mid_en_comai2024 | 2,133 | 2,092,857 | 44.7% | 2003-01-04 to 2023-12-30 | mid.ru terms: non-commercial use (including research) with attribution to mid.ru; dataset ODC-By 1.0 | non_commercial |
| ungdc_v14 | 10 | 82,087 | 1.8% | 1947-01-01 to 2022-01-01 | CC0 1.0 | public_domain |
| unsc_debates_v6 | 236 | 257,832 | 5.5% | 1992-07-20 to 2023-12-29 | CC0 1.0 | public_domain |

Translation status (tokens): official_translation 4,463,323, unofficial_translation 202,182, original_english 15,878.

## How it was selected

Base build: phase1-v4-with-terms-unclear-ungdc (63,800 documents, 35,763,832 words). Dropped 55 documents (168,723 words) by the holdout-event screen and 30,403 (6,410,697 words) not tagged trade, energy, diplomacy, economy. That left 33,342 documents (35,264,804 tokens); the balance cap dropped 29,018 documents (30,583,421 tokens), a seeded random sample. Each dropped document is in `dropped.jsonl` with its reason.

Seed `sovereign-agents-phase1-v5`: documents are ordered by SHA-256 of seed, purpose and id and added while they fit; the holdout is a second such order holding 10% of the tokens. The holdout-event screen uses phrases-v1.json, phrases-v2.json (119 decisive phrases) and the 159 rules of probes/event_scan.py (advance-2025, anticipation, events) with a post-cutoff date in the same window; hits are in `screen_log.jsonl`.

## Licenses and cautions

- License check passed: no ACLED data, no RFE/RL content, every document has a known license class, nothing dated after the cutoff.
- `non_commercial` (mid.ru): research use only; limits any release.

## Files

- `russia.train.jsonl`: SHA-256 `115521f5eb207181d842fe1ea0e692ccf05efc2e245f2f79c59424bcc75d3f0f`
- `russia.holdout.jsonl`: SHA-256 `bce20e08cbb7d895875034836a0267bbc3f9b1fed66db35e332f8111b195115d`
