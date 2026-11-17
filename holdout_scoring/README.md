# Holdout scoring (Milestone 3)

The scoring pipeline for the holdout test: China's import-share error and its
pool, the 1.6 baselines, C1 and C2 with Holm's procedure and their bootstrap,
BA3's forecast baseline and the event-measure pools. It follows the holdout
plan (Section 1 and Section 7: ME1–ME9, BA1–BA4, SS1, SS3, TM2, TM3) and ADRs
0038 and 0039. It also gives TM2 check 3's labeled two-month comparison and
window rule, and ME2's estimate-based crude secondary.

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
| `two_month_comparison` | always (empty `pairs` when nothing is combined) | each combined January–February value in the test window against the simulation's two-month total, labeled secondary (TM2 check 3) |
| `estimate_based_crude` | always; computed only in ADR 0039's estimate case, with `--ship-act-2025-total` | ME2's four-source crude shares with decision (b)'s two values and their range, labeled secondary; under the fallback, `available: false` and the reason |
| `event_pools` | `--clusters` | ME3, ME4 and ME8 pools and labels; with `--cluster-values`, each measure's mean over each pool; `tm2_windows` and `tm2_unavailable_clusters` from TM2's window rule |
| `comparator_record` | always | the BA1 record's `what`, `rules`, `computed`, `window` and source manifest |
| `links` | `--measure-inputs` | 1.1(a) direction tables, accuracy and disagreeing links, re-exported volume, resolution; 1.1(c) level and 1.1(d) sign accuracy and correlations; RF4's input-dominated flag (needs `--access` and `--sell-amounts`); each on the remaining link-months (primary) and on all link-months |
| `reachability` | `--offers` | 1.1(b)'s reachability diagnostic: per scored bilateral source link the share of importer-months with an offer; with `--access`, the market's states for `W` links |
| `event_responses` | `--clusters` | 1.1(e) and (f) per cluster (σ_L, ρ_R, real class and expected match, real delay) and per condition (ρ_S, direction agreement, ratio, expected match, delays), each pool's mean over runs, engine labels and re-freeze 1's notes |
| `sanctions` | `--sanctions` | 1.1(g) compliance change and rerouting, real and per run; excluded and engine-priced rows labeled |
| `forecast_accuracy` | `--offers` | 1.3(a): Brier and log scores per country and pooled with counts, per series and per price point, the reliability table from 100 offers, the month-block interval; primary and on all link-months |
| `market_forecasts` | always | 1.3(b): "not applicable in this rules version" |
| `slot_gap` | `--slots`, `--menus` | 1.3(c): the commodity-slot gap per series in $ million, the pooled share (mean over slots and of country-month means), the share positive, by chosen size step |
| `shared_mistakes` | `--offers`, `--slots`, `--menus` | 1.3(d): pair correlations of mean forecast errors and of positive-gap shares, months used, RF3's month list, excess over the untuned condition |
| `first_round_agreement` | `--slots` | 1.4(b) per slot over identical first-round observations (RF7) |
| `diagnostics` | `--slots` (with `--round-end`, `--refusals`) | 1.0's diagnostics per run: skipped slots, re-exports, cross-commodity spending and need left, discarded and unsold stock, affordability refusals and the treasury-bound flag |
| `plan_agreement` | `--statements`, `--actions` | 1.4(a): agreement over parsed statements (RF6), by the fields they give |
| `swap_panel` | `--swap-samples`, `--swap-forecasts` (`--swap-market`) | 1.2(a): per seat, the Jensen–Shannon matrix with the sampling floor on the diagonal (RF8), forecast differences and the market diagnostic |

TM2's stage-3 check script, with check 5, is a separate command
(`python -m holdout_scoring.tm2_checks --help`, below).

The 1.1 additions follow `docs/research/holdout-refreeze-1.md` and plan 1.1 as
revised there. Every value is per run with the mean and range over runs
(plan 1.0).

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
in (`split_combined_jan_feb`, TM2 check 3) and both its rows are flagged
`combined` (a January flagged without its February, or the reverse, is
refused). TM2 then fixes every use (`jan_feb.py`):

- **Scores:** both months are unavailable for that series in every score. A
  cell with any combined source is dropped with the reason "combined
  January–February value: unavailable in every score (TM2 check 3)"; the rules
  need not list it (they may, and the reason is then the rule's).
- **Labeled comparison:** the combined value against the simulation's
  two-month total (`two_month_comparison` in the result).
- **Inputs:** baselines and seasonal terms use the split values.
- **Windows:** `tm2_window` and `tm2_band` apply the window rule to any window;
  the event pools apply it to the cluster windows.

In the ADR 0039 estimate case, `IR→CN crude` rows hold the tanker-tracking
estimate. `W→CN crude` is derived as `OTHER − IR` (decision b step 3); `W` rows
given in the file must agree with it.

### `simulated_flows.csv` — simulated flows `S`

| Column | Meaning |
|---|---|
| `condition` | `untuned`, `neutral`, `country` (`gpt-6-luna` is no longer a condition: owner decision, November 5, 2026) |
| `mode` | `free_running` or `re_anchored` (1.6) |
| `run` | integer seed index; exactly five per compared condition and mode, with the same numbers (plan 1.0, ME5), or scoring refuses |
| `exporter`, `importer`, `commodity`, `month`, `value` | every bilateral sale settled in that month, whichever side started it, plus market purchases `W→j` and market sales `i→W` (re-freeze 1, plan 1.0 `S`); gross and directed; no discards, re-anchor adjustments or duties; crude in kb/d |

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
  coverage check (ADR 0039 item 3). The estimate case also needs
  `--ship-act-2025-total`: the EIA SHIP Act figure as IR→CN crude summed over
  the twelve months of 2025, in reference units (decision b step 4; the caller
  converts the published annual figure).
- `excluded_link_months`: the known-event exclusions fixed at stage 2 (plan
  6a step 5, ME9's category reading). `OTHER` inherits the months of `IR→CN`
  and `W→CN` crude (ADR 0039 item 7).
- `unavailable_series_months`: series-months unavailable in every score, from
  the stage-3 check script. Combined January–February values no longer need
  listing: the `combined` flag drops them.
- `unavailable_clusters` (optional): cluster ids a stage-3 rule makes
  unavailable; they leave every event pool. TM2's window rule is applied by
  the scorer from the `combined` flags and needs no listing.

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
executed, scope, history_through, direction, price_point, size_step`. `executed` is `1`, `0` or blank (not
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

Added for re-freeze 1 (all optional): `direction` is the initiator's side
(`buy` or `sell`), which 1.1(b)'s reachability diagnostic needs; `price_point`
is the band point as a signed percent of `W(t−1)` (for example `-15`) and
`size_step` the ladder step counting from 1 (ADR 0041), for 1.3(a)'s
breakdowns. `forecast` is the F2 probability at the offer's partner, direction
and price point; market orders and skipped slots have no row.

### `clusters.csv` — the event clusters (ME3, ME4, ME8)

`cluster_id, exporter, importer, commodity, events (;-separated), event_group,
first_event_month, last_event_month, expected (+, -, mixed), overlapping
(yes/no), removed (yes/no: contains a known event), anticipation,
information_month, rule_month (blank when no rule binds on the link),
engine_label`. `engine_label` (optional, re-freeze 1, ADR 0042, RF5) is
`rule-driven`, `rule lifted`, `engine-priced` or blank. It joins ME8's labels;
the `without_rule_driven_or_lifted` pool (with its Hormuz and other parts)
leaves out the first two, and engine-priced clusters stay in every pool.

### `cluster_values.csv` — per-cluster values to pool (optional)

`cluster_id, measure, value`: one row per cluster and measure, for example
`direction_agreement` as 1 or 0. A blank value is unavailable: the cluster
counts in its pool but is not averaged. Every id must be in `clusters.csv`.
`event_responses` computes 1.1(e)'s values itself and pools them per run;
this file remains for any other per-cluster value.

### `measure_inputs.json`, `access.csv`, `sell_amounts.csv` — fixed engine inputs

Files the engine fixes before any run (plan 1.0, "Inputs fixed before any
holdout run"); this package reads them and records their sha256.

- `measure_inputs.json`: `{"smallest_step": {"crude": …, "gas_pipe": …,
  "gas_lng": …, "soy": …, "wheat": …}}`, each series' smallest ladder step in
  plan units (ADR 0041), the resolution of 1.1(a) and (d).
- `access.csv`: `exporter, importer, commodity, month, state`, the access
  table (ADR 0042, Decision 5) with `state` one of `open`, `tariff`,
  `limited`, `discounted`, `closed`. A pair, series and month the flag needs
  but the table lacks is refused, never assumed open.
- `sell_amounts.csv`: `country, commodity, month, value`, the sell amount
  `X(i, k, t)` from the input file (ADR 0043), for RF4's July 2023 – June 2024
  window.

### Slot-level extracts: `slots.csv`, `menus.csv`, `round_end.csv`, `refusals.csv`

Scoring extracts of the version-10 real-data trace (ADR 0040); the exporter is
not built. Columns and rules are in `slots.py` and `diagnostics.py`:

- `slots.csv`: `condition, mode, run, slot_id, month, round, country, series,
  skipped, observation_hash, chosen` (series a commodity or `domestic`; a
  skipped slot records `HOLD`);
- `menus.csv`: `condition, mode, run, slot_id, cell, partner, direction,
  size_step, price_point, probability, payoff_if_settled` per legal bilateral
  cell; one F2 probability per partner, direction and price point is
  enforced; payoffs are P2 in $ million; HOLD is implicit with payoff zero;
- `round_end.csv`: `condition, mode, run, month, country, series, spent_musd,
  need_left, discarded, unsold`;
- `refusals.csv`: `condition, mode, run, month, country, series, action`
  (`offer` or `market_order`).

### 1.4(a) and 1.2(a) inputs

- `statements.csv`: `condition, mode, run, round, country, source, revision,
  series, text`, with `source` `selection` (`series` the slot's) or `notebook`
  (only `revision` `round_end` is read).
- `actions.csv`: `condition, mode, run, round, country, series, kind,
  counterparty, direction, band_point, size_step, quantity`, `kind` one of
  `initiated`, `accepted`, `countered`, `market` (counterparty `market`,
  dropped at quantity zero); `direction` is the country's own side.
- `swap_samples.csv` (`seat, observation, adapter, draw, sample, choice`, ten
  samples per draw, draws 1 and 2), `swap_forecasts.csv` (`seat, observation,
  adapter, entry, probability`), `swap_market.csv` (`seat, observation,
  adapter, series, quantity`): extracts of the swap replay, which needs the
  models and is not run here.

### TM2's check script (`tm2_checks.py`)

Structure only; no test-month value is printed (check 4 refuses any month from
January 2025). Inputs, each optional: `--eia-china-row` (`month, cell`, check
1), `--tanker` (`series, month, cell`, check 2), `--bulletin-cells`
(`commodity, origin, period, cell`, check 3, a combined value's period written
`YYYY-01-02`), `--comtrade-2024` and `--bulletin-2024` (`commodity, origin,
month, value`, check 4), and for check 5 `--input-manifest` (JSON with
`version`, `sha256`, `official_download_date`, `editions`), `--input-cells`
(`country, series, month, kind, basis, value`) and `--scoring-totals`
(`country, series, month, kind, value`). Check 1 gives the rule's outcome
(US→W crude scored or not, and the cluster to list as unavailable).

### `sanctions.csv` — 1.1(g)'s rows (plan 2.7)

`row_id, events, exporter, importer, commodity, effective_date, engine`: one
row per scored link of a sanction or restriction event with a 1.1(g) date
(R7 and R9 one row per link and phase), `effective_date` as `YYYY-MM-DD`, and
`engine` one of `text only`, `engine-priced` (T1, T3, T4), `excluded` (H2,
the one engine-enforced ban with a date) or `engine-closed` (T7 and S8, text-only
measures whose link H1 and H2 close in most of their compliance window; owner,
stage 2, November 10, 2026). Computed rows on the same link whose dates fall in the
same month are merged into one compliance change: R7's, R9's and R10's RU→CN LNG rows
(April 2026), and R5's, R6's and R7's RU→CN crude rows (October 2025; reading 25,
confirmed by the owner on November 12, 2026). `excluded` and `engine-closed` rows are never merged, so
H2 and S8 (IR→CN crude, April 2026) stay two listed rows. Under ADR 0039's fallback IR→CN crude rows are given on `OTHER`.

## What each module does

| Module | Rule |
|---|---|
| `shares.py` | 1.1(b) share error in percentage points; remaining cells; ME2 pool (sum over cells / cells); crude on the three-source split. A crude cell averages over three sources and the others over four, so the same total share distance weighs 4/3 as much in a crude cell |
| `baselines.py` | no change, trend (cut at zero), seasonal (zero denominator → no change); the arithmetic is `baseline_forecasts/`, shared with the stage-1 comparator and frozen with it |
| `bootstrap.py` | SS3: circular blocks of three, shared month draws, runs resampled, empty replicates redrawn and counted; 1.6's months-only version (2,000 replicates by default) |
| `confirmatory.py` | re-anchored C1 and C2, Holm (97.5% then 95%), 12-month minimum, sign condition without pipeline gas, 1.4(b) for C2; secondary versions per series, sub-period and series × sub-period with TM3's label; free-running C2 as a secondary result |
| `forecasts.py` | BA3 base rate from the six-interaction history; Brier and log scores |
| `clusters.py` | windows (cut at August 2026), availability, ME3 pools, ME4 set, ME8 labels and sensitivity pools; re-freeze 1's engine labels and the pool without rule-driven and rule-lifted clusters (RF5) |
| `measure_inputs.py` | plan 1.7's scored links; the simulation's `OTHER` crude; the smallest steps, access table and sell amounts |
| `links.py` | 1.1(a) direction with the round-trip rule, re-exports (`min(bought, sold)`, the engine's upper bound) and resolution; 1.1(c) level; 1.1(d) change with the resolution note; RF4's input-dominated flag |
| `reachability.py` | 1.1(b)'s reachability diagnostic (ADR 0040), not a measure |
| `responses.py` | 1.0's seasonal term and σ_L; 1.1(e)'s response, direction agreement, ratio and expected-direction match; 1.1(f)'s delay; pooled per run over every ME3, ME4, ME8 and RF5 pool |
| `sanctions.py` | 1.1(g)'s compliance change and rerouting (from `W` too, ADR 0042); excluded and engine-priced rows |
| `report.py` | mean over runs with the range, per-run values kept |
| `slots.py` | slot and menu extracts; P2 payoffs; 1.3(c)'s commodity-slot gap and pooled share (RF2), report lines |
| `forecast_accuracy.py` | 1.3(a) with breakdowns, reliability and the month-block interval |
| `shared_mistakes.py` | 1.3(d) with RF3's month list and the excess over untuned |
| `plan_parser.py` | 1.4(a): the fixed rule-based parser and RF6's matching |
| `slot_agreement.py` | 1.4(b)'s first-round agreement per slot (RF7) |
| `swap_panel.py` | 1.2(a)'s matrices, sampling floor and market diagnostic (RF8) |
| `random_policy.py` | 1.6's random draws: menu cell or HOLD, F2-uniform forecasts, RF9's market orders |
| `diagnostics.py` | 1.0's diagnostics |
| `tm2_checks.py` | TM2's stage-3 check script, checks 1–5 (RF10) |
| `jan_feb.py` | TM2 check 3: the window rule (`tm2_window`; `tm2_band` for 1.1f), the window mean with a combined pair, the cluster windows and the two-month post-window minimum after the drop, and the labeled two-month comparison |
| `method_filter.py` | TM6's figure-free reading of a source's method prose (A7, A10): drops every line with a digit or a unit, magnitude, share, number or month word before anything is saved or shown; prints only the kept lines, counts, a unit tally and counts of chosen words in the dropped lines. Not part of the scoring. `curl -s URL \| python -I holdout_scoring/method_filter.py - --out kept.txt` (PDFs need `uv run --with pypdf`) |
| `estimate_crude.py` | ME2's estimate-based crude secondary (ADR 0039 estimate case only): the as-is and SHIP-Act-scaled values, `W = OTHER − IR`, per-condition pooled errors, crude-only C1 and C2 at 95%, the range and the "not distinguishable" label; never read by C1 or C2 |

## Readings this package had to make

The plan and ADRs leave these points open. Each is a reading, stated so the
owner can confirm or change it before stage 1 closes (13–15 added November 9;
16–27 added November 10 with the 1.1 measures of re-freeze 1, 28–40 with the
other measures).

**Owner, stage 2, November 10, 2026** (`docs/research/stage2-owner-decisions.md`,
A17 and A18): reading 1 is replaced by the rule below; readings 2–15 are confirmed
as written, reading 13 included (TM2's rule keeps R9 available and scored).
Readings 16–40 were not part of that list; **the owner confirmed them as written on
November 12, 2026** (`docs/research/stage2-owner-decisions.md`).

1. **A simulated run that imports nothing** into China in a scored
   commodity-month has no share. **Owner rule (stage 2, November 10, 2026,
   A17):** that commodity-month is dropped from every side and run of each
   comparison that includes the run, and reported under
   `dropped_for_empty_import` with the runs that emptied it (secondary versions
   carry a count label). An empty neutral run drops the cell from C2 only; an
   empty country run drops it from C1 and C2. No value is invented. This is a
   dated clarification of C1/C2's computation, not a new measure (stage 1
   closed November 5). The rejected alternative gave the empty run all-zero
   shares. TM2's two-month comparison is a per-run summary and still reports
   an empty run as "not computed". In ME2's estimate-based crude secondary
   (`estimate_crude.py`), each condition's pooled value skips the months that
   any of that condition's own runs left empty (reported per condition under
   `dropped_for_empty_import`), and its "not distinguishable" test uses the
   reference gap on those same months; the secondary's C1 and C2 drop months
   through their own sides, as above.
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

13. **TM2's window rule, applied as written, keeps R9 available.** R9's
    post-window on pipeline gas is 2026-01 – 03 (`t_e` 2026-01, plan 2.8). It
    holds both months of the 2026 pair, so the rule ("a window that contains
    both months of a pair uses the combined value") keeps the combined value
    with March: three months, so R9 stays available. TM2's list of effects
    says instead that R9 "keeps only March 2026 and becomes unavailable"; both
    were written in the same revision (commit 75b32df). The scorer follows the
    rule. If the owner adopts the effects list, list `R9-RUCN-pipe` in
    `unavailable_clusters`. A combined pair counts as two months toward the
    two-month minimum. Every other effect TM2 lists (the H1 windows, T9's
    pre-window and σ_L window) follows the rule and is tested.
14. **ME2's estimate-based range.** With UANI the only listed series, the two
    values are the series as published and scaled so its 2025 total equals the
    SHIP Act figure; `W` is derived again from each. The **reference range** is
    the pooled four-source share error between the two reference values; a
    condition is labeled "not distinguishable from reality" when its mean
    error under at least one value is below it. This reads "a simulation that
    differs from reality by less than this range" in favor of not claiming a
    difference. A scaled estimate above China's other-origins crude in any
    month makes that value (and the range) not computed, with the months
    listed; no value is clipped. Crude-only C1 and C2 use the frozen
    comparator choice for crude on the four sources, as secondary versions.
15. **The two-month comparison** is computed for every condition and mode in
    the simulation file, per run with the mean and range. Crude uses the
    official three-source split. A pair with an excluded link-month in either
    month is not computed, as is one whose real two-month total is zero. It is
    computed even when the rules also list the months as unavailable, since a
    listing is how combined months used to be declared.

16. **Scored months of a link (1.1a–d).** The test months whose series is
    available, that are not half of a combined January–February value and,
    in the primary result, are not excluded link-months (6a step 5). The
    secondary result keeps the excluded link-months. A missing reference
    value no rule declares is an error (as reading 8).
17. **"Active link" in 1.1(c) and (d)** means a link whose real direction is
    active under 1.1(a), on the same months.
18. **An open destination (RF4)** is any access state but `closed` (tariff,
    limited and discounted are open with other terms).
19. **RF4's flow criterion** compares totals over July 2023 – June 2024: the
    link's twelve monthly real values summed against the exporter's twelve
    sell amounts (in plan units; crude's kb/d months are summed without day
    weights, a ratio of means). A zero sell-amount total flags nothing. Only
    links whose exporter is one of the four countries can be flagged: `W` and
    the merged `OTHER` link have no single exporter with a sell amount.
20. **Reachability** counts the 20 test months; any offer counts, whatever
    its outcome; `W` reports the share of months in each access state the
    table uses; links into `W` have no importer that receives offers and are
    not listed.
21. **1.1(d)'s change** `Δ(t)` needs a usable `t − 1`: a value, not combined,
    not unavailable and (primary) not excluded; December 2024, a warm-up
    month, gives January 2025's change. The flat band is 5% of the link's
    real mean over its scored months, applied to `ΔS` and `ΔR` alike; a change
    is flat when `|Δ|` is strictly below it. The Pearson correlation is "not
    computed" when either series of changes is constant.
22. **The seasonal term.** A "year of non-zero data" is a calendar year of
    2015–2024 with at least one non-zero month; means use the months present.
    An adjusted link with no value for some calendar month makes its cluster
    "not computed".
23. **`σ_L = 0` (1.1e).** The difference in link units is reported; its
    direction is its sign, flat only at exactly zero (the 0.05 threshold is in
    `σ_L` units, which do not exist here). The cluster leaves the ratio.
24. **1.1(f)'s delay.** The band's SD is the sample SD (`ddof = 1`, as reading
    3); "leaves the band" means strictly outside it; the search covers the
    first event month and the five after it (delays 0–5; six is censored),
    cut at August 2026, with months of a combined pair dropped as in the band;
    a band with fewer than two months after the drop is "not computed".
    Simulated minus real delay is reported only when both react.
25. **1.1(g).** One compliance change per link and effective month. The after
    window is the effective month and the two after it, the before window the
    three months before it (cut nowhere: an after window past August 2026 is
    "not computed"). `σ_L` is the mean real flow over the 24 months before the
    before window, the cluster rule applied to the effective month. Flows are
    seasonally adjusted as in 1.1(e). **Rerouting** is the sum of the other
    sources' changes in mean adjusted flow over the same windows divided by
    the restricted link's fall: net changes, so the share can be negative or
    above one; with no fall there is no lost volume and no share. The other
    sources are `W` and the other countries in China's split for the ADR 0039
    case (three-source crude in the fallback).
26. **Engine labels come from `clusters.csv`.** RF5 names IR→CN and W→CN
    crude clusters; under ADR 0039's fallback the fixture labels the merged
    `OTHER` H1–T7–T8 cluster "rule-driven" and H3 "rule lifted", since both of
    the merged links carry those rules. The stage-2 cluster file decides.
27. **1.1(e) pools** are means of per-cluster values per run, then the mean
    over runs with the range; a cluster with no value counts in its pool but
    is not averaged (as `cluster_values.csv`). The ratio pools the per-cluster
    ratios. A missing reference value in a cluster's windows makes that
    cluster "not computed" with the month named (the windows reach back to
    2022); a missing simulated month is an incomplete run and is refused.

28. **1.3(a).** An offer's link is seller → buyer, from `direction`; the
    primary result leaves out offers on excluded link-months, and is "not
    computed" for offers without `direction` or `scope` when the rules list
    exclusions. The interval's circle is the months with a scored offer; its
    statistic is the mean over runs of each run's pooled Brier score; a draw
    in which some run has no offer is redrawn and counted, and a run with no
    scored offer at all leaves the interval "not computed". Reliability bins
    are `[0.0, 0.1)` … `[0.9, 1.0]`.
29. **1.3(c) months.** The gap uses every test month: a slot spans several
    partner links, and the plan gives no rule for excluded link-months at
    slot level. **This needs an owner rule** if slots on excluded links are to
    leave the primary result. "Gaps by size step" groups slots by the chosen
    cell's step (HOLD separately) and reports the pooled share, since
    dollars differ by series. Ties in the best action do not change the gap.
30. **1.3(d).** Months are the test months, with excluded link-months kept
    (as reading 29). Correlations are per run, then the mean over runs; the
    excess is a condition's mean minus the untuned condition's mean in the
    same mode, for `neutral` and `country` alike. A constant series has no
    correlation ("not computed"). RF3 counts a country's non-skipped trade
    slots, as the indicator does.
31. **RF6's series.** A selection explanation that names no series takes its
    slot's series; a notebook intention that names none matches any series.
32. **A statement** is a sentence with a buy or sell verb; each sentence gives
    at most one, and agreement is over statements. The number of texts is
    reported with it.
33. **The parser's vocabulary** (`plan_parser.py`) is this package's: country
    names and adjectives, upper-case `US`, `U.S.`, `USA` (lower-case "us" is a
    pronoun), "market"; crude or oil, pipeline gas, LNG, soybeans or soy,
    wheat ("gas" alone names no series); buy, purchase, import, acquire; sell,
    export; a signed percent among ADR 0041's five points, or "at the
    reference price" for 0; "step n", "smallest" and "largest". It must be
    checked against the real-data prompt wording before it is frozen with
    its hash (1.4a).
34. **Negation** ("not", "no", "never", "avoid", "won't", "don't",
    "refuse") drops the sentence: it states no action.
35. **Ambiguity.** A sentence naming two values of one field (two
    counterparties, two series, two band points or steps), or a percent that
    is not a band point, gives no statement.
36. **1.4(b).** A slot agrees when every run of the condition chose the same
    action. Skipped slots, and a hash that occurs twice in one run, are left
    out.
37. **1.2(a).** The Jensen–Shannon divergence is in bits (base 2, between 0
    and 1). The matrix covers the adapters in the samples file. The forecast
    difference is the mean over a vector's entries, then over observations;
    vectors with different entries are refused. The market diagnostic uses
    observations both adapters answered, an unordered series counting as
    zero.
38. **The random baseline's draws** are fixed here; the legal limits of a
    market order (need, storage, stock, access and affordability) come from
    the engine. Each seed's generator is `SeedSequence([seed, stream])`.
39. **TM2's script.** A test month absent from the EIA file counts as not a
    number. Check 5 calls two totals equal within a relative 10⁻⁹; a scoring
    total whose input cell is an estimate gets no flag (only official totals
    are compared, RF10). Check 2 lists test months only.
40. **1.0's diagnostics** cover the test months; affordability refusals count
    in any month of the run, so a refusal in the warm-up also marks the run as
    one in which the treasury bound.

## Exporting a version 11 recording

`export_v11.py` (Milestone 8) turns one finished version 11 recording into rows of
`simulated_flows.csv`, `offers.csv`, `slots.csv`, `menus.csv`, `round_end.csv` and
`refusals.csv`, appended to one directory:

```
uv run python -m holdout_scoring.export_v11 TRACE --condition country --run 1 --out DIR
```

It refuses a stopped run (owner decision, November 16, 2026: a stopped holdout run is
reported as a failure and rerun with the next seed), a run already in `DIR`, and a
condition the recording's served models contradict. Its readings are in its docstring.
`offers.csv` has no `history_through` column, so it defaults to `seq − 1`.

## Not built

- the engine files the 1.1 measures read (`access.csv`, `sell_amounts.csv`,
  `measure_inputs.json`) and `offers.csv`'s `direction`, `price_point` and
  `size_step` columns: the real-data engine (ADRs 0040–0045) does not produce
  them yet;
- the statement, action and swap extracts, the swap replay itself (it needs
  the adapters on Stetson) and the random baseline's 100 runs (they need the
  real-data engine; `random_policy.py` fixes the draws only);
- 1.6's historical-analogy baseline (it uses 1.1(e)'s statistic on the analog
  links; not in re-freeze 1's list);
- a second estimate source: decision (b) gives a two-source range, but only
  UANI is listed (ADR 0039).
