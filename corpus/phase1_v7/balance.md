# Training corpora (phase1-v7)

Built 2026-11-12T21:23:11+00:00 from code a32e40b234; base phase1-v4-with-terms-unclear-ungdc; cutoff 2024-12-31. Tokens are Olmo 3 tokens (allenai/Olmo-3-7B-Instruct tokenizer.json). Cap: 4,681,400 tokens per corpus (smallest country: China).

| Corpus | Base words | Holdout-event drops | Off-topic drops | Pool tokens | Kept tokens | Kept share of pool | Train tokens | Holdout tokens |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| China | 6,353,449 | 30 | 22,142 | 4,681,400 | 4,681,400 | 100.0% | 4,213,270 | 468,130 |
| United States | 28,668,443 | 21 | 10,231 | 28,748,484 | 4,681,394 | 16.3% | 4,213,257 | 468,137 |
| Russia | 35,763,832 | 55 | 30,403 | 35,264,804 | 4,681,383 | 13.3% | 4,213,254 | 468,129 |
| Iran | 7,122,278 | 60 | 7,685 | 6,640,637 | 4,681,380 | 70.5% | 4,213,257 | 468,123 |
| Neutral control | — | 132 | 5,876,203 | 203,904,885 | 4,680,940 | 2.3% | 4,212,857 | 468,083 |

The four country corpora are byte for byte those of phase1-v6: the build checked every country train and holdout file's SHA-256 against them and would have stopped on a difference.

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
| Neutral control | wikipedia_en_20231101 | 2,839 | 4,680,940 |

## Kept tokens per topic tag

| Corpus | trade | energy | diplomacy | economy |
|---|---:|---:|---:|---:|
| China | 734,848 | 291,194 | 4,099,971 | 1,756,999 |
| United States | 2,099,705 | 2,110,531 | 2,811,049 | 4,012,587 |
| Russia | 2,332,041 | 2,176,177 | 3,880,018 | 3,664,031 |
| Iran | 1,641,481 | 1,675,702 | 2,769,704 | 2,446,681 |
| Neutral control | 1,701,613 | 1,563,034 | 3,389,878 | 2,969,750 |

A document can carry several tags.

## Topic shares (owner decision B4)

Share of each corpus's kept tokens (train and holdout) carrying each tag. The neutral sample matches the mean of the four country corpora: each stratum (combination of kept topic tags) gets the mean over the four country corpora of its share of their kept tokens (train and holdout), times the cap; the four corpora are the same size, so the mean equals the share in the four pooled.

| Corpus | trade | energy | diplomacy | economy | Tags per token |
|---|---:|---:|---:|---:|---:|
| China | 15.7% | 6.2% | 87.6% | 37.5% | 1.47 |
| United States | 44.9% | 45.1% | 60.0% | 85.7% | 2.36 |
| Russia | 49.8% | 46.5% | 82.9% | 78.3% | 2.57 |
| Iran | 35.1% | 35.8% | 59.2% | 52.3% | 1.82 |
| **Target: mean of the four** | 36.4% | 33.4% | 72.4% | 63.4% | 2.06 |
| **Neutral control** | 36.4% | 33.4% | 72.4% | 63.4% | 2.06 |
| Neutral before (phase1-v6) | 21.3% | 26.9% | 29.8% | 49.5% | 1.27 |

Neutral train split only (4,212,857 tokens): trade 37.2%, energy 33.7%, diplomacy 72.4%, economy 63.4%. The holdout is the unchanged seeded 10% of the sample, not stratified.

### By combination of kept tags (the strata sampled)

| Combination | China | United States | Russia | Iran | Target | Budget tokens | Neutral | Neutral tokens | Neutral before (phase1-v6) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| diplomacy | 55.7% | 9.2% | 18.5% | 24.6% | 27.0% | 1,264,283 | 27.0% | 1,264,273 | 18.8% |
| trade+energy+diplomacy+economy | 1.2% | 20.3% | 32.4% | 5.6% | 14.9% | 696,392 | 14.9% | 696,234 | 0.8% |
| diplomacy+economy | 16.4% | 9.6% | 12.0% | 9.8% | 12.0% | 559,544 | 12.0% | 559,533 | 4.6% |
| economy | 7.6% | 17.3% | 8.2% | 9.9% | 10.7% | 502,826 | 10.7% | 502,826 | 31.5% |
| trade+diplomacy+economy | 8.3% | 11.8% | 11.1% | 7.3% | 9.6% | 449,898 | 9.6% | 449,865 | 1.7% |
| energy+diplomacy+economy | 1.6% | 6.7% | 6.8% | 4.4% | 4.9% | 228,736 | 4.9% | 228,732 | 0.9% |
| energy+economy | 0.4% | 10.8% | 2.8% | 4.7% | 4.7% | 220,313 | 4.7% | 220,295 | 4.7% |
| trade+economy | 1.8% | 4.1% | 2.5% | 6.0% | 3.6% | 168,534 | 3.6% | 168,508 | 4.3% |
| trade+energy+economy | 0.1% | 5.1% | 2.4% | 4.7% | 3.1% | 143,839 | 3.1% | 143,757 | 1.0% |
| energy | 0.9% | 1.0% | 0.8% | 7.1% | 2.4% | 114,427 | 2.4% | 114,423 | 17.7% |
| trade | 1.5% | 1.6% | 0.3% | 4.8% | 2.0% | 95,904 | 2.0% | 95,904 | 9.9% |
| energy+diplomacy | 1.6% | 0.6% | 1.0% | 4.4% | 1.9% | 89,248 | 1.9% | 89,245 | 0.6% |
| trade+diplomacy | 2.4% | 1.3% | 0.9% | 2.0% | 1.6% | 77,005 | 1.6% | 76,997 | 2.4% |
| trade+energy | 0.1% | 0.1% | 0.0% | 3.7% | 1.0% | 45,365 | 1.0% | 45,349 | 1.1% |
| trade+energy+diplomacy | 0.2% | 0.6% | 0.1% | 1.1% | 0.5% | 25,086 | 0.5% | 24,999 | 0.1% |

### Other tags (not matched)

Only the four kept tags are matched. The other tags are shown for the record; the neutral corpus differs from the countries in these.

| Corpus | security_military | finance | human_rights | technology | climate_environment | sanctions | nuclear_nonproliferation | agriculture_food |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| China | 38.4% | 8.3% | 20.1% | 5.9% | 8.6% | 7.0% | 8.0% | 2.7% |
| United States | 71.8% | 48.8% | 32.2% | 34.4% | 31.4% | 9.7% | 9.2% | 23.4% |
| Russia | 71.1% | 43.3% | 44.5% | 33.0% | 27.1% | 28.7% | 18.8% | 18.1% |
| Iran | 30.6% | 15.8% | 13.2% | 5.0% | 4.1% | 21.5% | 16.5% | 5.5% |
| Neutral control | 47.7% | 30.9% | 10.3% | 12.1% | 23.8% | 2.6% | 0.4% | 20.8% |
| Neutral before (phase1-v6) | 27.8% | 16.0% | 4.2% | 10.0% | 14.8% | 0.4% | 0.3% | 9.3% |
| Mean of the four | 53.0% | 29.1% | 27.5% | 19.6% | 17.8% | 16.7% | 13.1% | 12.4% |

## Generic phrase hits (not dropped)

- China: snapback 10, strait of hormuz 5
- United States: snapback 12, strait of hormuz 14
- Russia: memorandum of understanding with iran 1, snapback 10, strait of hormuz 14
- Iran: memorandum of understanding with iran 2, snapback 62, strait of hormuz 194
- Neutral control: snapback 3, strait of hormuz 2
