# Cross-corpus held-out loss

Run 2026-11-13T04:24:55+00:00 on NVIDIA GeForce RTX 4090; base allenai/Olmo-3-7B-Instruct@6e5971d; corpus phase1-v7; code 498e995. Loss is mean negative log-likelihood per predicted token (nats) on each corpus's holdout file; lower is better.

## Loss

| Model | china | united_states | russia | iran | neutral |
| --- | ---: | ---: | ---: | ---: | ---: |
| base | 2.5766 | 2.7051 | 2.8282 | 2.6957 | 2.6912 |
| china | 1.8359 | 2.4731 | 2.6728 | 2.5920 | 2.4485 |
| united_states | 2.3089 | 2.1054 | 2.6304 | 2.5167 | 2.4014 |
| russia | 2.3344 | 2.4352 | 2.3113 | 2.5497 | 2.4009 |
| iran | 2.2918 | 2.4129 | 2.5950 | 2.0964 | 2.3817 |
| neutral | 2.3476 | 2.4187 | 2.5957 | 2.4747 | 2.2830 |

## Gain over the base model (base loss minus adapter loss)

Compare down a column: the corpus's own adapter should gain most.

| Model | china | united_states | russia | iran | neutral |
| --- | ---: | ---: | ---: | ---: | ---: |
| china | +0.7408 **best** | +0.2320 | +0.1554 | +0.1037 | +0.2427 |
| united_states | +0.2677 | +0.5996 **best** | +0.1978 | +0.1789 | +0.2898 |
| russia | +0.2422 | +0.2698 | +0.5169 **best** | +0.1460 | +0.2903 |
| iran | +0.2848 | +0.2922 | +0.2333 | +0.5993 **best** | +0.3096 |
| neutral | +0.2290 | +0.2863 | +0.2325 | +0.2210 | +0.4083 **best** |

## Country specificity

| Adapter | Own gain | Mean gain on other countries | Own minus other | Own adapter best on own corpus |
| --- | ---: | ---: | ---: | --- |
| china | +0.7408 | +0.1637 | +0.5771 | yes |
| united_states | +0.5996 | +0.2148 | +0.3848 | yes |
| russia | +0.5169 | +0.2193 | +0.2976 | yes |
| iran | +0.5993 | +0.2701 | +0.3292 | yes |
| neutral | +0.4083 | +0.2422 | +0.1661 | yes |

## Change on the neutral holdout (partial forgetting check)

Positive = worse than the base model. The neutral corpus is topic-matched Wikipedia, close to the training text, so a fall does not show that general ability is intact; a rise is a warning.

| Adapter | Loss change | Change (%) |
| --- | ---: | ---: |
| china | -0.2427 | -9.02% |
| united_states | -0.2898 | -10.77% |
| russia | -0.2903 | -10.79% |
| iran | -0.3096 | -11.50% |
