# Holdout scoring

This folder turns finished simulation recordings into tables. It then scores those tables. "Holdout" means the test period, January 2025 to August 2026, which the models never saw in training.

The main score compares the simulated shares of China's imports with real customs data. It also compares them with a simple forecast that assumes nothing changes. Bootstrap intervals show how much each result could vary by chance. The folder also scores model behavior that needs no real data: forecasts of whether offers succeed, trading choices, and unmet needs.

## What you need

- A finished recording of each simulation run. Each recording is one JSON file.
- The comparison forecast record, `data/comparison-forecast.json`. It says which simple forecast each commodity is compared with. The choice is "no change" for all five commodities.
- The known-events list, `data/known-events-2026-11-16.json`. It names the test-period events that the model may already know. Scoring leaves out the trade links and months these events affect.
- For comparisons with real data: a table of real monthly flows into China (`reference.csv`) and a rules file (`scoring_rules.json`). The `build_reference` module builds both from China's customs tables and a UN Comtrade table. You must download those tables yourself.

The exact columns of every input file are in the docstrings of `inputs.py` and of the module that reads the file.

## How to run

Run all commands from the repository root. Each command has a `--help` option.

**Step 1. Export each recording to tables.** Run this once per run. The command appends rows to six CSV files in `DIR`.

```bash
uv run python -m holdout_scoring.export_v11 TRACE --condition country --run 1 --out DIR
```

- `--condition` is `untuned` (the base model), `neutral` (the neutral adapter) or `country` (the country's own adapter).
- `--run` is the seed number, 1 to 5.
- The command refuses a run that stopped early. It also refuses a run that is already in `DIR`.
- The six files are `simulated_flows.csv`, `offers.csv`, `slots.csv`, `menus.csv`, `round_end.csv` and `refusals.csv`.

**Step 2a. Score the measures that need no real data.**

```bash
uv run python -m holdout_scoring.model_only --tables DIR --out result.json
```

**Step 2b. Build the real-data inputs.**

```bash
uv run python -m holdout_scoring.build_reference --gacc GACC_DIR --comtrade COMTRADE_DIR --freeze data/known-events-2026-11-16.json --out DIR
```

**Step 3. Run the full scoring.** One command writes one JSON result.

```bash
uv run python -m holdout_scoring --reference reference.csv --simulation simulated_flows.csv --rules scoring_rules.json --comparator data/comparison-forecast.json --offers offers.csv --seed 20261105 --out result.json
```

- `--seed` is required. The result records it. A bootstrap with the same seed gives the same intervals.
- `--replicates` sets the number of bootstrap draws. The default is 10,000.
- Other optional files add more sections to the result. Examples are `--clusters`, `--slots`, `--menus`, `--round-end`, `--refusals` and `--sanctions`. Run `uv run python -m holdout_scoring --help` for the full list.
- Every input file's SHA-256 hash goes into the result.

**Other commands.**

```bash
uv run python -m holdout_scoring.tm2_checks --help
uv run python -m holdout_scoring.method_filter --help
```

- `tm2_checks` checks the structure of the downloaded data. It prints no value for a test month.
- `method_filter` reads a source's method text and drops every line with a number. Scoring does not use it.

## What each module does

| Module | What it does |
|---|---|
| `__main__.py` | The full scoring command. It reads the files and writes one JSON result. |
| `export_v11.py` | Turns one recording into the six tables. |
| `model_only.py` | Scores the measures that need no real data. |
| `build_reference.py` | Builds the real-flow table and the rules file from customs tables. |
| `inputs.py` | Loads and checks the reference, simulation, rules and comparison-forecast files. |
| `months.py` | The list of test months and month parsing. |
| `shares.py` | Share error for China's imports, per commodity and month, and the pooled value. |
| `baselines.py` | The simple forecasts: no change, trend and seasonal. |
| `bootstrap.py` | The block bootstrap, and the way two sides are compared. |
| `confirmatory.py` | The two main comparisons, with the correction for testing two comparisons at once. |
| `estimate_crude.py` | A second, secondary version of the crude oil result that uses a tanker-tracking estimate for Iran. |
| `jan_feb.py` | Handles January and February values that the source gives only as one combined number. |
| `forecasts.py` | A base-rate forecast and Brier and log scores for offer forecasts. |
| `forecast_accuracy.py` | The same scores broken down by country, commodity and price point. |
| `clusters.py` | Event windows and the groups of events that are averaged together. |
| `responses.py` | How flows react to an event, and how fast. |
| `sanctions.py` | Change in trade after a sanction takes effect, and how much of it moves to other sources. |
| `links.py` | Per link: whether trade is active, how large it is, and how it changes month to month. |
| `measure_inputs.py` | The list of scored links and the fixed engine inputs. |
| `reachability.py` | How often each importer receives an offer from each source. |
| `slots.py` | Trading decisions ("slots") and the gap between the best choice and the chosen one. |
| `slot_agreement.py` | Whether all runs of a condition choose the same action in the same situation. |
| `shared_mistakes.py` | Whether countries make forecast errors in the same months. |
| `diagnostics.py` | Per-run counts: skipped slots, unmet needs, discarded stock, refused orders. |
| `plan_parser.py` | A rule-based reader that finds buy and sell statements in model text. |
| `swap_panel.py` | Compares how different adapters answer the same observation. |
| `random_policy.py` | Draws for a random-choice baseline. |
| `report.py` | Mean over runs with the range, and the per-run values. |
| `tm2_checks.py` | Structure checks on the downloaded real data. |
| `method_filter.py` | Removes all numbers from a source's method text. |

## The measures in plain words

**Share error.** For each commodity and month, take China's imports from each source. Turn them into shares. The error is the mean absolute difference between the simulated and the real share, in percentage points. The sources are Russia, the United States, Iran and the rest of the world. For crude oil, Iran and the rest of the world are one source, so crude has three sources. The pooled value averages the error over all commodity-months that remain after exclusions.

**Main comparison 1.** The country adapters against the comparison forecast. The comparison forecast is "no change", which means last month's real shares carry forward. A negative difference means the simulation is closer to reality.

**Main comparison 2.** The country adapters against the neutral adapter. The measure is the same.

Both comparisons use only the "re_anchored" mode of the simulation runs. They use a bootstrap that resamples blocks of three months and resamples runs. Three rules can only remove a claim, never add one:

- The result needs at least 12 test months with a value.
- The result must keep the same sign when pipeline gas is left out.
- For the second comparison, a difference smaller than the spread between runs does not count.

The correction for testing two comparisons at once works like this. Both intervals start at 97.5%. If one excludes zero, that comparison is a claim. Then the other comparison needs only a 95% interval that excludes zero.

**Offer forecasts.** Each offer comes with a forecast of whether it will be accepted. Brier and log scores measure the forecast. The base rate is the share of the country's own recent offers that were accepted, from its last six interactions. Lower scores are better.

**Slot gap.** In each trading slot the model picks one action from a menu. The gap is the best expected payoff in the menu minus the expected payoff of the pick. The gap is divided by the largest payoff in the menu to give a share.

**First-round agreement.** In each slot, do all runs of a condition choose the same action when the model sees the same input?

**Shared mistakes.** Do countries make forecast errors in the same months? The score is the correlation of their monthly errors.

**Diagnostics.** These are reported per run and are not tested. They cover skipped slots, spending, needs left unmet, discarded and unsold stock, and orders refused for cost.

**Event measures.** Around each event, compare the change in flow in the simulation with the change in real data. Report whether the direction agrees, how large the change is, and how many months it takes before the flow leaves its usual range.

## Notes and limits

- The package was built and checked on synthetic data. No real data from the test period was opened while it was written. The unit tests are not kept in this repository.
- Every value is computed per run. The result shows the mean over the five runs and their range.
- A missing real value must be declared unavailable in the rules file. An undeclared gap is an error. A real total of zero drops the cell.
- A simulated run that imports nothing into China in a commodity-month has no share. The scorer drops that commodity-month from every comparison that uses the run. It reports each dropped cell.
- In the final study, two planned comparisons with real data could not be computed from the published customs data. The measures reported in the paper are model-behavior measures. They are bilateral offers, needs met on the world market, and failed market orders.
- Some inputs are not produced by the exporter. These are the access table, the sell amounts, the statement and action tables, and the adapter swap tables. The scoring code reads them if you supply them.
- The random-choice baseline has fixed draws in `random_policy.py`. Its 100 runs need the simulation engine and are not included.
