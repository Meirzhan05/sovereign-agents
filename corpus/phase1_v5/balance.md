# Training corpora (phase1-v5)

Built 2026-11-06T03:48:23+00:00 from code bcb79c43d5; base phase1-v4-with-terms-unclear-ungdc; cutoff 2024-12-31. Tokens are Olmo 3 tokens (allenai/Olmo-3-7B-Instruct tokenizer.json). Cap: 4,681,400 tokens per corpus (smallest country: China).

| Corpus | Base words | Holdout-event drops | Off-topic drops | Pool tokens | Kept tokens | Kept share of pool | Train tokens | Holdout tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| China | 6,353,449 | 30 | 22,142 | 4,681,400 | 4,681,400 | 100.0% | 4,213,270 | 468,130 |
| United States | 28,668,443 | 21 | 10,231 | 28,748,484 | 4,681,394 | 16.3% | 4,213,257 | 468,137 |
| Russia | 35,763,832 | 55 | 30,403 | 35,264,804 | 4,681,383 | 13.3% | 4,213,254 | 468,129 |
| Iran | 7,122,278 | 58 | 7,686 | 6,641,373 | 4,681,380 | 70.5% | 4,213,257 | 468,123 |
| Neutral control | — | 10 | 437,936 | 12,890,128 | 4,681,390 | 36.3% | 4,213,265 | 468,125 |

## Kept tokens per source

| Corpus | Source | Documents | Tokens |
|---|---|---:|---:|
| China | cmfa_presscon_v6 | 12,530 | 2,862,162 |
| China | ungdc_v14 | 53 | 210,077 |
| China | unsc_debates_v6 | 2,000 | 1,609,161 |
| United States | govinfo_cpd | 1,423 | 3,555,674 |
| United States | miller_center_speeches | 115 | 692,307 |
| United States | ungdc_v14 | 15 | 77,750 |
| United States | unsc_debates_v6 | 297 | 355,663 |
| Russia | kremlin_en_comai2024 | 1,945 | 2,248,607 |
| Russia | mid_en_comai2024 | 2,133 | 2,092,857 |
| Russia | ungdc_v14 | 10 | 82,087 |
| Russia | unsc_debates_v6 | 236 | 257,832 |
| Iran | mehr_news_en | 5,545 | 1,874,457 |
| Iran | tehran_times | 4,903 | 2,394,330 |
| Iran | ungdc_v14 | 50 | 203,604 |
| Iran | unsc_debates_v6 | 163 | 208,989 |
| Neutral control | wikipedia_en_20231101 | 4,189 | 4,681,390 |

## Kept tokens per topic tag

| Corpus | trade | energy | diplomacy | economy |
|---|---:|---:|---:|---:|
| China | 734,848 | 291,194 | 4,099,971 | 1,756,999 |
| United States | 2,099,705 | 2,110,531 | 2,811,049 | 4,012,587 |
| Russia | 2,332,041 | 2,176,177 | 3,880,018 | 3,664,031 |
| Iran | 1,641,481 | 1,675,702 | 2,769,704 | 2,446,681 |
| Neutral control | 947,697 | 1,313,758 | 1,353,597 | 2,288,107 |

A document can carry several tags.

## Generic phrase hits (not dropped)

- China: snapback 10, strait of hormuz 5
- United States: snapback 12, strait of hormuz 14
- Russia: snapback 10, strait of hormuz 13
- Iran: snapback 62, strait of hormuz 194
- Neutral control: none
