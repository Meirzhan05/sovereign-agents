# China training corpus (phase1-v7)

Built 2026-11-12T21:23:11+00:00 from code a32e40b234. Every document is dated no later than 2024-12-31. Counts are Olmo 3 tokens of the training text unless marked words.

**Size:** 14,583 documents, 4,681,400 tokens (3,863,307 words); train 4,213,270 tokens in 13,162 documents, holdout 468,130 tokens in 1,421 documents. Every corpus is capped at 4,681,400 tokens, the total of the smallest country (China).

## Sources

| Source | Documents | Tokens | Share | Dates | License | License class |
|---|---:|---:|---:|---|---|---|
| cmfa_presscon_v6 | 12,530 | 2,862,162 | 61.1% | 2002-10-15 to 2024-12-31 | CC BY-SA 4.0 | share_alike |
| ungdc_v14 | 53 | 210,077 | 4.5% | 1972-01-01 to 2024-01-01 | CC0 1.0 | public_domain |
| unsc_debates_v6 | 2,000 | 1,609,161 | 34.4% | 1992-01-21 to 2023-12-30 | CC0 1.0 | public_domain |

Translation status (tokens): official_translation 4,541,185, original_english 140,215.

## How it was selected

Base build: phase1-v4-with-terms-unclear-ungdc (36,755 documents, 6,353,449 words). Dropped 30 documents (7,125 words) by the holdout-event screen and 22,142 (2,483,017 words) not tagged trade, energy, diplomacy, economy. That left 14,583 documents (4,681,400 tokens); the balance cap dropped 0 documents (0 tokens), a seeded random sample. Each dropped document is in `dropped.jsonl` with its reason.

Seed `sovereign-agents-phase1-v5`: documents are ordered by SHA-256 of seed, purpose and id and added while they fit; the holdout is a second such order holding 10% of the tokens. The holdout-event screen uses phrases-v1.json, phrases-v2.json (119 decisive phrases) and the 159 rules of probes/event_scan.py (advance-2025, anticipation, events) with a post-cutoff date in the same window; hits are in `screen_log.jsonl`.

## Licenses and cautions

- License check passed: no ACLED data, no RFE/RL content, every document has a known license class, nothing dated after the cutoff.
- `share_alike` (CC BY-SA): derived text released later keeps the license.

## Files

- `china.train.jsonl`: SHA-256 `f436b5c1ea5920052b11ed0895e608861b15859486ff9ec9369d1b207c4b731f`
- `china.holdout.jsonl`: SHA-256 `5cadcc17129a70489aa3d4c83332a44e4d35fc46a727c47eee27ab290ab73749`
