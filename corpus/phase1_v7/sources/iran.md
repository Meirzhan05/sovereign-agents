# Iran training corpus (phase1-v7)

Built 2026-11-12T21:23:11+00:00 from code a32e40b234. Every document is dated no later than 2024-12-31. Counts are Olmo 3 tokens of the training text unless marked words.

**Size:** 10,661 documents, 4,681,380 tokens (3,692,711 words); train 4,213,257 tokens in 9,659 documents, holdout 468,123 tokens in 1,002 documents. Every corpus is capped at 4,681,400 tokens, the total of the smallest country (China).

## Sources

| Source | Documents | Tokens | Share | Dates | License | License class |
|---|---:|---:|---:|---|---|---|
| mehr_news_en | 5,545 | 1,874,457 | 40.0% | 2015-01-01 to 2024-12-31 | Contradictory: the page's copyright meta tag says 'All Content by Mehr News Agency is licensed under a Creative Commons Attribution 4.0 International License', while the visible footer says 'All rights reserved'. robots.txt allows the archive (only /search is disallowed). Used for research training; attribute Mehr News Agency. | terms_unclear |
| tehran_times | 4,903 | 2,394,330 | 51.1% | 2016-02-28 to 2024-12-31 | No license stated for Tehran Times' own articles; the site footer reads 'All Content by Mehr News Agency is licensed under a Creative Commons Attribution 4.0 International License.' robots.txt allows the archive (only /search is disallowed). Used for research training under the site's terms; not for redistribution. | terms_unclear |
| ungdc_v14 | 50 | 203,604 | 4.3% | 1948-01-01 to 2024-01-01 | CC0 1.0 | public_domain |
| unsc_debates_v6 | 163 | 208,989 | 4.5% | 1992-01-21 to 2023-12-22 | CC0 1.0 | public_domain |

Translation status (tokens): original_english 2,598,955, unknown_origin 1,874,457, official_translation 207,968.

## How it was selected

Base build: phase1-v4-with-terms-unclear-ungdc (22,860 documents, 7,122,278 words). Dropped 60 documents (37,447 words) by the holdout-event screen and 7,685 (1,847,136 words) not tagged trade, energy, diplomacy, economy. That left 15,115 documents (6,640,637 tokens); the balance cap dropped 4,454 documents (1,959,257 tokens), a seeded random sample. Each dropped document is in `dropped.jsonl` with its reason.

Seed `sovereign-agents-phase1-v5`: documents are ordered by SHA-256 of seed, purpose and id and added while they fit; the holdout is a second such order holding 10% of the tokens. The holdout-event screen uses phrases-v1.json, phrases-v2.json (119 decisive phrases) and the 159 rules of probes/event_scan.py (advance-2025, anticipation, events) with a post-cutoff date in the same window; hits are in `screen_log.jsonl`.

## Licenses and cautions

- License check passed: no ACLED data, no RFE/RL content, every document has a known license class, nothing dated after the cutoff.
- `terms_unclear` (Tehran Times, Mehr News): no clear license; used for research training by owner decision (ADR 0035). Adapters and data from this corpus are not released.
- Most of Iran's text is state-affiliated news reports, not government statements; Mehr's English is `unknown_origin`.

## Files

- `iran.train.jsonl`: SHA-256 `96ceb8b69b61549efa5e87ee5a156b27811886f0f13f4cfe091907a46030d699`
- `iran.holdout.jsonl`: SHA-256 `7fd2ba83613c604be3883fe33d655d59cdcf6eabab41b21d4d364547e470b5d4`
