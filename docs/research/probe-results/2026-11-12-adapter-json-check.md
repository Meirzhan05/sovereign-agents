# Simulation JSON check: base model and country adapters

Written 2026-11-12T20:50:21+00:00. Base run `8309938d1dc9402994eb490d8422a5d1` (complete, 12 rounds); adapter run `f47f84e4a0734736bd709167845f362b` (complete, 12 rounds). Configuration: {"version": 8, "scenario": "changing", "rounds": 12, "seed": 20261112, "event_seed": 20261112}.

Adapters: CN `m7-run1-china`, IR `m7-run1-iran`, RU `m7-run1-russia`, US `m7-run1-united_states`.

## Valid on first try

| Country | Base model | Own adapter | Repairs (base / adapter) | Failed (base / adapter) |
| --- | --- | --- | --- | --- |
| CN | 51 of 51 (100.0%) | 43 of 45 (95.6%) | 0 / 2 | 0 / 0 |
| US | 60 of 60 (100.0%) | 74 of 74 (100.0%) | 0 / 0 | 0 / 0 |
| RU | 51 of 51 (100.0%) | 72 of 72 (100.0%) | 0 / 0 | 0 / 0 |
| IR | 52 of 52 (100.0%) | 45 of 46 (97.8%) | 0 / 1 | 0 / 0 |
| all | 214 of 214 (100.0%) | 234 of 237 (98.7%) | 0 / 3 | 0 / 0 |

## How each country answered

| Country | Run | HOLD share of selections | Investments | Mean forecast probability | Mean output tokens (forecast / select / respond / notebook) |
| --- | --- | --- | --- | --- | --- |
| CN | base | 1 of 12 | 9 | 0.255 | 478.9 / 39.4 / 45.5 / 118.2 |
| CN | adapter | 5 of 12 | 6 | 0.362 | 487.8 / 40.6 / 68.0 / 148.9 |
| US | base | 2 of 12 | 9 | 0.218 | 532.9 / 43.6 / 49.7 / 107.1 |
| US | adapter | 0 of 12 | 0 | 0.357 | 432.2 / 70.7 / 73.4 / 104.2 |
| RU | base | 1 of 12 | 7 | 0.400 | 460.8 / 47.3 / 47.0 / 117.4 |
| RU | adapter | 0 of 12 | 0 | 0.398 | 473.8 / 78.4 / 65.6 / 95.8 |
| IR | base | 0 of 12 | 6 | 0.407 | 485.7 / 48.8 / 49.5 / 114.2 |
| IR | adapter | 3 of 12 | 8 | 0.382 | 519.2 / 33.0 / 64.0 / 146.3 |

## Failed requests by category

```
{
  "base": {},
  "adapter": {}
}
```

One run each under the same seeds: descriptive, not a finding. The schema rules are enforced by the server's grammar for both runs, so first-try validity measures those rules as well as the model.

## Reading (added by hand)

- **Runs.** Server: vLLM 0.32.0 on Stetson GPU 0, `docs/setup/start-olmo-adapters.sh`
  with the four adapters of `~/sovereign-agents-data/training/m7-run1` (code `7d1ad12`).
  Both runs used the same server, configuration version 8, Changing conditions, seed and
  event seed 20261112, 12 rounds, with no resume. Adapter run 18 minutes, base run
  15 minutes. Traces: `~/sovereign-agents-data/sim-runs/m7-json-check/{adapters,base}/traces/`.
- **The three repairs** are all notebook revisions (Iran round 1, China twice) that
  cited the same evidence ID twice; the engine refuses duplicate references, and each
  repair was accepted. The base model made no such error. Every other stage was valid
  on the first try for all four adapters, and no request failed.
- **Style drift.** The adapters wrote longer select and respond answers (for example,
  the United States 70.7 against 43.6 tokens per selection) and some notebooks filled
  the 400-character field cap; Iran's first notebook was a list of slash-separated
  fragments. The answers still met the schema.
- **Behavior.** The United States and Russia adapters never held or invested (the base
  model invested 9 and 7 times); China and Iran held more often than the base model.
  Mean selection gap: base 17.0, adapters 10.5. Forecast improvement from the first to
  the last four rounds: base -0.331, adapters -0.317. One run each: descriptive, not a
  finding, and not a measure of the adapters' forecasting.
- **Verdict for adapter training's format check:** training on plain documents did not
  break the adapters' ability to answer the game's requests (234 of 237 first tries
  valid against the base model's 214 of 214, and the October 30 base run's 224 of 226).
