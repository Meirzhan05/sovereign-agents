# Simulation JSON check: base model and country adapters

Written 2026-11-13T04:28:16+00:00. Base run `8309938d1dc9402994eb490d8422a5d1` (complete, 12 rounds); adapter run `32b44846a4454ab8972d3d2ae6dfb4e4` (complete, 12 rounds). Configuration: {"version": 8, "scenario": "changing", "rounds": 12, "seed": 20261112, "event_seed": 20261112}.

Adapters: CN `m7-run1-neutral`, IR `m7-run1-neutral`, RU `m7-run1-neutral`, US `m7-run1-neutral`.

## Valid on first try

| Country | Base model | Own adapter | Repairs (base / adapter) | Failed (base / adapter) |
| --- | --- | --- | --- | --- |
| CN | 51 of 51 (100.0%) | 49 of 50 (98.0%) | 0 / 1 | 0 / 0 |
| US | 60 of 60 (100.0%) | 108 of 110 (98.2%) | 0 / 2 | 0 / 0 |
| RU | 51 of 51 (100.0%) | 58 of 58 (100.0%) | 0 / 0 | 0 / 0 |
| IR | 52 of 52 (100.0%) | 59 of 59 (100.0%) | 0 / 0 | 0 / 0 |
| all | 214 of 214 (100.0%) | 274 of 277 (98.9%) | 0 / 3 | 0 / 0 |

## How each country answered

| Country | Run | HOLD share of selections | Investments | Mean forecast probability | Mean output tokens (forecast / select / respond / notebook) |
| --- | --- | --- | --- | --- | --- |
| CN | base | 1 of 12 | 9 | 0.255 | 478.9 / 39.4 / 45.5 / 118.2 |
| CN | adapter | 0 of 12 | 4 | 0.202 | 485.7 / 46.4 / 52.0 / 92.9 |
| US | base | 2 of 12 | 9 | 0.218 | 532.9 / 43.6 / 49.7 / 107.1 |
| US | adapter | 1 of 12 | 0 | 0.261 | 472.7 / 46.2 / 48.2 / 98.8 |
| RU | base | 1 of 12 | 7 | 0.400 | 460.8 / 47.3 / 47.0 / 117.4 |
| RU | adapter | 0 of 12 | 0 | 0.395 | 473.8 / 58.1 / 45.8 / 84.9 |
| IR | base | 0 of 12 | 6 | 0.407 | 485.7 / 48.8 / 49.5 / 114.2 |
| IR | adapter | 0 of 12 | 1 | 0.350 | 486.0 / 48.2 / 44.5 / 95.9 |

## Failed requests by category

```
{
  "base": {},
  "adapter": {}
}
```

One run each under the same seeds: descriptive, not a finding. The schema rules are enforced by the server's grammar for both runs, so first-try validity measures those rules as well as the model.
