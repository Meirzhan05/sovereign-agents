# United States training corpus (phase1-v6)

Built 2026-11-09T00:22:03+00:00 from code 233c14bc0b. Every document is dated no later than 2024-12-31. Counts are Olmo 3 tokens of the training text unless marked words.

**Size:** 1,850 documents, 4,681,394 tokens (3,730,932 words); train 4,213,257 tokens in 1,673 documents, holdout 468,137 tokens in 177 documents. Every corpus is capped at 4,681,400 tokens, the total of the smallest country (China).

## Sources

| Source | Documents | Tokens | Share | Dates | License | License class |
|---|---:|---:|---:|---|---|---|
| govinfo_cpd | 1,423 | 3,555,674 | 76.0% | 2009-01-21 to 2024-12-29 | Public domain (US government work) | public_domain |
| miller_center_speeches | 115 | 692,307 | 14.8% | 1790-12-29 to 2023-02-07 | Public domain (speeches); cite the Miller Center | public_domain |
| ungdc_v14 | 15 | 77,750 | 1.7% | 1946-01-01 to 2016-01-01 | CC0 1.0 | public_domain |
| unsc_debates_v6 | 297 | 355,663 | 7.6% | 1992-01-06 to 2023-11-28 | CC0 1.0 | public_domain |

Translation status (tokens): original_english 4,681,394.

## How it was selected

Base build: phase1-v4-with-terms-unclear-ungdc (21,563 documents, 28,668,443 words). Dropped 21 documents (93,999 words) by the holdout-event screen and 10,231 (5,660,681 words) not tagged trade, energy, diplomacy, economy. That left 11,311 documents (28,748,484 tokens); the balance cap dropped 9,461 documents (24,067,090 tokens), a seeded random sample. Each dropped document is in `dropped.jsonl` with its reason.

Seed `sovereign-agents-phase1-v5`: documents are ordered by SHA-256 of seed, purpose and id and added while they fit; the holdout is a second such order holding 10% of the tokens. The holdout-event screen uses phrases-v1.json, phrases-v2.json (119 decisive phrases) and the 159 rules of probes/event_scan.py (advance-2025, anticipation, events) with a post-cutoff date in the same window; hits are in `screen_log.jsonl`.

## Licenses and cautions

- License check passed: no ACLED data, no RFE/RL content, every document has a known license class, nothing dated after the cutoff.
- Miller Center speeches include texts from before 1990.

## Files

- `united_states.train.jsonl`: SHA-256 `981b5b7474d7e877749af30f049a7a90eee78b3961c70214bc9bee210966b466`
- `united_states.holdout.jsonl`: SHA-256 `b073a3c294a7462c3ccd9a189efa4f910c06f1ff52c8e58651c4618c5d47914b`
