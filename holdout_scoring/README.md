# Holdout scoring (Milestone 3)

The scoring pipeline for the holdout test: China's import-share error and its
pool, the 1.6 baselines, C1 and C2 with Holm's procedure and their bootstrap,
BA3's forecast baseline and the event-measure pools. It follows the holdout
plan (Section 1 and Section 7: ME1–ME9, BA1–BA4, SS1, SS3, TM2, TM3) and ADRs
0038 and 0039.

**It has never seen real test data.** Every test runs on synthetic flows or on
design facts restated from the plan (the cluster list of 7.2 and the excluded
link-months). No 2025–2026 trade data was downloaded or opened to build it
(plan 7.3, TM6). The scoring vintage is downloaded only at stage 3, after the
holdout runs.

It does not choose the comparator. It reads the frozen file that BA1's
stage-1 computation writes and checks it against ADR 0038's candidates.

## Run

```bash
uv run pytest -q holdout_scoring
```

```bash
uv run python -m holdout_scoring --reference reference.csv --simulation simulated_flows.csv --rules scoring_rules.json --comparator docs/research/probe-results/2026-11-05-primary-comparator.json --offers offers.csv --clusters clusters.csv --cluster-values cluster_values.csv --seed 20261105 --out result.json
```

One command writes one JSON result, so stage 3 needs no ad-hoc Python:

| Key | Needs | Contents |
|---|---|---|
| `confirmatory` | always | re-anchored C1 and C2, Holm, gates, reasons |
| `secondary` | always | re-anchored versions per series, sub-period, series × sub-period |
| `free_running_c2` | free-running runs in the simulation file | free-running C2, full pool and without pipeline gas |
| `forecasts` | `--offers` | BA3 per condition/mode, per country and pooled: Brier and log scores of the model and the base rate, mean over runs with the range |
| `event_pools` | `--clusters` | ME3, ME4 and ME8 pools and labels; with `--cluster-values`, each measure's mean over each pool |
| `comparator_record` | always | the BA1 record's `what`, `rules`, `computed`, `window` and source manifest |

`--seed` is required and is written into every bootstrap result with numpy's
version and bit generator (PCG64), next to the sha256 of each input file.
`--replicates` defaults to 10,000 (SS3).

C1, C2 and their secondary versions (each series, each sub-period, each series
× sub-period) are scored in **re-anchored mode only**: 1.6 compares with
baselines in that mode alone, and `confirmatory_tests` refuses any other.
There is no free-running C1. When the simulation file also has free-running
runs, the result adds **free-running C2** (full pool and without pipeline gas)
as a secondary result: 95% intervals, never a claim (ME5, SS3).

## Input schema

Codes: countries `CN`, `US`, `RU`, `IR`; the world market `W`; commodities
`crude`, `gas_pipe`, `gas_lng`, `soy`, `wheat` (plan 1.0). Months are `YYYY-MM`.
Flows are in reference units (plan 1.0); shares make the unit cancel.

### `reference.csv` — real flows `R`

| Column | Meaning |
|---|---|
| `exporter` | `RU`, `US`, `IR`, `W`; `OTHER` (crude only: "W including Iran", ADR 0039); or `TOTAL` (China's customs total) |
| `importer` | `CN` for every row the confirmatory tests read |
| `commodity`, `month` | as above |
| `value` | not negative; **blank means missing, never zero** |
| `combined` | optional: `jan_feb` on a January or February row whose value is half of a combined value, split by days |

`OTHER→CN crude` may be given directly or derived as `TOTAL − RU − US`
(`derive_other_origins`, which the entry point always applies). Months before
the test window must be present for every baseline input (15 months back for
seasonal). A combined January–February value is split by days before it goes
in (`split_combined_jan_feb`, TM2 check 3) and its rows are flagged
`combined`. Flagged months serve as baseline inputs only: a score refuses them
unless the rules list that series-month in `unavailable_series_months`. In the ADR 0039
estimate case, the four-source crude shares (a secondary result) read `IR→CN`
and `W→CN` crude rows built from the estimate.

### `simulated_flows.csv` — simulated flows `S`

| Column | Meaning |
|---|---|
| `condition` | `untuned`, `neutral`, `country` (`gpt-6-luna` is no longer a condition: owner decision, November 5, 2026) |
| `mode` | `free_running` or `re_anchored` (1.6) |
| `run` | integer seed index; exactly five per compared condition and mode, with the same numbers (plan 1.0, ME5), or scoring refuses |
| `exporter`, `importer`, `commodity`, `month`, `value` | executed trades plus world-market purchases in that month |

A link with no row in a month the run has rows for is a zero (no trade); a
month with no row at all is an incomplete run and is refused. The simulation's
`OTHER` crude is its `IR→CN` plus `W→CN` crude. This is a scoring extract, not
the engine's trace: the engine has no real-unit flows yet (plan 1.0,
"Preconditions"), so an exporter from the recorded traces to this table is
still to be written.

### `scoring_rules.json` — stage-2 and stage-3 rules

```json
{
  "adr0039_case": "fallback",
  "excluded_link_months": [
    {"exporter": "US", "importer": "CN", "commodity": "crude", "months": ["2025-02", "2025-03"]}
  ],
  "unavailable_series_months": {"soy": ["2026-01", "2026-02"]},
  "unavailable_clusters": ["R9-RUCN-pipe"]
}
```

- `adr0039_case` (required): `fallback` or `estimate`, from the stage-3
  coverage check (ADR 0039 item 3).
- `excluded_link_months`: the known-event exclusions fixed at stage 2 (plan
  6a step 5, ME9's category reading). `OTHER` inherits the months of `IR→CN`
  and `W→CN` crude (ADR 0039 item 7).
- `unavailable_series_months`: series-months unavailable in every score, from
  the stage-3 check script (for example combined January–February values).
- `unavailable_clusters` (optional): cluster ids a stage-3 rule makes
  unavailable (for example TM2's window rule); they leave every event pool.

### The comparator — the frozen BA1 record

`--comparator` takes the stage-1 record that `tradeflows/comparator.py` writes
(`docs/research/probe-results/2026-11-05-primary-comparator.json`, PR #56) as
it is. The scorer reads the choices under `series.<commodity>.choice`:

```json
{"what": "Primary comparator for C1, chosen on the development window (BA1)",
 "series": {"crude": {"choice": "no_change", "...": "..."},
            "gas_lng": {"choice": "no_change"}, "gas_pipe": {"choice": "no_change"},
            "soy": {"choice": "no_change"}, "wheat": {"choice": "no_change"}}}
```

The frozen choice is no change for all five series. A file whose `what` is not
the BA1 record's is refused, as is a missing series or a candidate ADR 0038
does not allow (`seasonal` for crude or either gas). The file's sha256 and the
record's `computed`, `window` and source manifest go into the result.

### `offers.csv` — forecasts for BA3

`condition, mode, run, seq, month, round, initiator, responder, forecast,
executed, scope, history_through`. `executed` is `1`, `0` or blank (not
completed). `month` and `round` are validated: a round is a positive integer,
holds one month within a run, and never decreases with `seq`. Only offers in
the test window are scored; warm-up offers stay in the history later offers
see. `seq` is the order in which outcomes became observable within the run.
`history_through` (optional) is the last `seq` the initiator's observation
showed; it defaults to `seq − 1`.

`scope` (optional) is the commodity slot under ADR 0040 (configuration version
10). With it, the history is what that slot's observation shows: the last six
interactions in the same scope, plus the country's own interactions earlier in
the same round in other commodities (the engine's compact same-round list).
Without it, the history is the last six interactions overall.

### `clusters.csv` — the event clusters (ME3, ME4, ME8)

`cluster_id, exporter, importer, commodity, events (;-separated), event_group,
first_event_month, last_event_month, expected (+, -, mixed), overlapping
(yes/no), removed (yes/no: contains a known event), anticipation,
information_month, rule_month (blank when no rule binds on the link)`.

### `cluster_values.csv` — per-cluster values to pool (optional)

`cluster_id, measure, value`: one row per cluster and measure, for example
`direction_agreement` as 1 or 0. A blank value is unavailable: the cluster
counts in its pool but is not averaged. Every id must be in `clusters.csv`.
1.1(e)'s statistic that produces these values is not built here.

## What each module does

| Module | Rule |
|---|---|
| `shares.py` | 1.1(b) share error in percentage points; remaining cells; ME2 pool (sum over cells / cells); crude on the three-source split. A crude cell averages over three sources and the others over four, so the same total share distance weighs 4/3 as much in a crude cell |
| `baselines.py` | no change, trend (cut at zero), seasonal (zero denominator → no change); the arithmetic is `baseline_forecasts/`, shared with the stage-1 comparator and frozen with it |
| `bootstrap.py` | SS3: circular blocks of three, shared month draws, runs resampled, empty replicates redrawn and counted; 1.6's months-only version (2,000 replicates by default) |
| `confirmatory.py` | re-anchored C1 and C2, Holm (97.5% then 95%), 12-month minimum, sign condition without pipeline gas, 1.4(b) for C2; secondary versions per series, sub-period and series × sub-period with TM3's label; free-running C2 as a secondary result |
| `forecasts.py` | BA3 base rate from the six-interaction history; Brier and log scores |
| `clusters.py` | windows (cut at August 2026), availability, ME3 pools, ME4 set, ME8 labels and sensitivity pools |

## Readings this package had to make

The plan and ADRs leave these points open. Each is a reading, stated so the
owner can confirm or change it before stage 1 closes.

1. **A simulated run that imports nothing** into China in a scored
   commodity-month has no share. BA2 gives a rule for baselines only, so no
   value is invented: every version of a comparison whose cells include that
   run-cell is reported as "not computed: empty simulated import in
   <condition, run, series, month>". The other comparison, and versions that
   do not touch the cell, are still computed. **This needs an owner rule
   before stage 1 closes** (C1 and C2 are frozen there). The two rule shapes
   that fit the dense runs × cells matrix: drop the cell from every side and
   run, or give the empty run all-zero shares.
2. **1.4(b) for C2.** "Not distinguishing, whatever the interval" withholds
   C2's claim. Holm's procedure itself runs on the intervals only, and every
   gate (minimum, sign, 1.4b) can only remove a claim, so the 5% bound is
   unchanged.
3. **Between-run standard deviation** uses `ddof = 1` (the sample standard
   deviation of the five per-run pooled values).
4. **The sign condition** compares the two point differences (full pool and
   without pipeline gas). A zero difference has no sign and fails it.
5. **Intervals** are percentile intervals (numpy's linear quantile); a
   97.5% interval uses the 1.25% and 98.75% quantiles.
6. **Versions are bootstrapped separately** (full pool, without pipeline gas,
   each commodity, each sub-period) with the same seed. With the same seed
   and circle, C1 and C2 draw the same months, and the country side the same
   runs.
7. **C1's cells.** Where the comparator's share is unavailable (BA2: it
   forecasts zero for every source), the cell leaves both sides of C1 and is
   listed; C2 keeps it. The 12-month minimum counts C1's months after that.
8. **Missing reference values** must be declared unavailable in the rules; an
   undeclared gap is an error, not a silent drop. A real total of zero drops
   the cell (unavailable, plan 1.0).
9. **The merged link's exclusions.** `OTHER` inherits `IR→CN` and `W→CN`
   crude's excluded months in both ADR 0039 cases. ADR 0039 says so for the
   fallback; for the shares in the estimate case it changes nothing under
   7.2's exclusions, because `US→CN` crude is excluded in the same months.
10. **The log score** is the mean negative log-likelihood with `p` clipped to
    `[0.01, 0.99]` (lower is better), for the model and the base rate alike.
11. **ME8's "rule after window start" pool** lists only clusters whose text is
    on time (the three H1 clusters); T6 and R9, whose text is already late,
    are counted once, under "text after window start". This gives plan ME8's
    counts (11, 7, 8, 5).
12. **Seasonal needs `R(t−12)` even when it falls back to no change.** When the
    year-earlier three months sum to zero, seasonal equals no change (BA2), but
    `R(t−12)` must still be present, or the cell is refused. This is what the
    stage-1 comparator did (it marked such a month unavailable); the two
    modules share `baseline_forecasts/` and a test checks they need the same
    input months.

## Not built

- the labeled comparison of a combined January–February value with the
  simulation's two-month total (TM2 check 3); such months are refused unless
  declared unavailable;
- ME2's four-source, estimate-based crude shares as a secondary comparison
  (the cell functions accept `crude_sources="four"` in the estimate case, but
  no comparison or range from decision b step 4 is assembled);
- an exporter from engine traces to `simulated_flows.csv` and `offers.csv`;
- 1.1(e)'s response statistic (the pools take per-cluster values).
