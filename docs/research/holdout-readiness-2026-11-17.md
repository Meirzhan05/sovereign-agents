# Holdout runs: readiness report (Milestone 8, items 3 and 4)

**Date:** November 17, 2026. **Answer first:** the holdout file now passes the holdout
guard (0 provisional cells, frozen event texts, no stand-ins), and the 30 holdout runs
started on Stetson at 02:44 UTC on November 17, 2026. They take about 33 hours. Item 4,
the stage 3 download, comes after them by design.

## Notebook rule and resumes, 15:25 UTC on November 17

At 15:12 UTC, 26 of 30 grid runs had finished: 16 completed and 10 failed. All 10 stopped
at the notebook update: a country's revised notebook listed the same evidence item twice,
its one repair repeated an item again, and the one resume stopped the same way. Every
such request showed 13 to 15 evidence items. Up to 12, the local model answers yes or no
per item, so it cannot repeat one; above 12 it writes a list, and the model server cannot
enforce unique items (`local_provider._limit_evidence_refs`). The evidence list passes 12
late in a run, which is why the stops came after month 9. They had run
9 to 22 of their 26 months. By setup: base model 4 completed and 5 failed, neutral adapter
7 and 1, country adapters 5 and 4.

**Owner decision, November 17:** option A is extended to the notebook. In version 11 a
notebook revision still invalid after its one repair keeps the country's previous
notebook, recorded as a `notebook_failed` event and counted per country in the version 11
report (`notebooks_failed_after_repair`). Transport and engine failures still stop the
run. The rule starts at a request index kept in the trace metadata (`notebook_hold`): 0
for new runs, and the resume point for a recording made before the rule, so those
recordings still replay with their recorded stop (code `483e4ed`).

The 10 runs are resumed once more under the rule (`holdout_runs --resume-failed`, code
`79e60ea`) from their saved months, three at a time, on a second model server on GPU 1
(port 18474); the grid keeps GPU 0. Results: `sim-runs/m8-holdout-v2/resumed.json`.

## Grid restarted, 04:14 UTC on November 17

The first grid (`m8-holdout-v1`) was stopped after 2 runs. Both failed at the monthly
selection, not the market: the base model picked a combination not on the legal menu,
and the one resume stopped the same way. **Owner decision, November 17:** option A is
extended to the selection. A selection still not playable after its one repair holds
that month, recorded as a `selection_failed` event and counted per country in the
version 11 report (`selections_failed_after_repair`). To fit the draft deadline
(Wednesday, November 18), the grid now runs seed first (all six condition-and-mode cells
get seed 1 before any gets seed 2) and three runs at a time against the one model server.
New results: `sim-runs/m8-holdout-v2/runs.json`, code `3de86ec`. Whatever has finished by
Wednesday midday is reported; unfinished runs are reported as not run. Item 4 (the stage 3
download) moves after the draft.

## Update, later on November 17

- **Owner decision A (failed market repair):** a market reply still not settleable after
  its repair places no order that month; the run goes on and the failure is counted per
  country in the version 11 report. The development rerun with it completed all 10
  months (one such failure: Iran, month 3; 6 of 40 market replies repaired).
- **Owner decisions H1–H4:** the B2 stand-ins for Russia's and Iran's energy totals count
  as estimates; China's energy exports from 2025 and Iran's crude imports are zero;
  Iran's soybeans and wheat use the October 2026 PSD download. All are recorded
  deviations in the cells' sources.
- **Data work, settling the rest (580 → 0):**
  - **China's tariff rule table** from the frozen event texts T1, T3–T6: each rule month
    gives China's total additional rate on the US good (the rate in force at July 2024,
    plus T1's or T3's additions while in force, plus the rate on all US goods: 125% from
    T4, 10% from T5; T6 lifts T3's list). Each row names every event its rate includes.
    For example, US soybeans: 27.5%, 37.5% (T3), 162.5% (T4), 47.5% (T5), 37.5% (T6).
  - **Hormuz shares `g_k`** from UN Comtrade 2024 imports by partner
    (`docs/research/hormuz-shares-2024.md`): China crude 0.369 and LNG 0.2506, US crude
    0.0807, all others 0.
  - **WASDE editions 649–673** (June 2024 – July 2026; no October 2025 edition) for
    Russia's wheat and China's wheat and soybeans (`docs/research/wasde-2024-2026.md`).
    For the months of 2024, owner decision B1 (c) is kept: the edition's figure for the
    last complete marketing year, over 12 months.
  - **Three value-only months** (China wheat 2024-10, US soybeans 2024-12, US wheat
    2025-08): the volume is the month's value at the country's own unit value of the
    latest earlier month with both. **For the owner to confirm**: this is a method
    chosen during the work, not a decision of yours.
- **Final file:** `world_inputs_holdout_2026-11-17.json`, content sha256 `505d7135…`,
  26 rounds, 70 access rows; earlier builds of the day are kept beside it.

## What was done earlier on November 17

| Item | Status |
| --- | --- |
| Owner decision 1: a run that stops is resumed once, then counted as failed | Built: `sovereign_agents/holdout_runs.py` runs the 30-run grid (3 conditions × 2 modes × 5 seeds, same seeds in both modes), resumes a stopped run once through the CLI, and records every attempt in `runs.json`. |
| Owner decision 2: the market request shows one spending limit for all purchases | Built: the market request now carries `money_for_all_purchases`, and its instruction says each `max_buy_steps` is what that money buys of one commodity alone. Prompt version `m4-real-world-2026-11-17`. |
| Re-anchored mode from the command line | Built: `--anchoring re_anchored` (version 11 only). Before this, half of the 30 runs could not be started from the CLI. |
| Holdout world-inputs file | Built once on Stetson, `world_inputs_holdout_2026-11-17.json` (content sha256 `48045dd2…`): warm-up July–December 2024, test January 2025 – August 2026, **26 rounds per run**. 580 provisional cells. |
| Holdout runs (item 3) | Not started: blocked by the 580 cells. |
| Stage 3 scoring download (item 4) | Not started: the plan places it after the holdout runs (holdout plan, Milestone 8 list). |

**Run time, corrected.** The timed run gave about 2.5 minutes per month with four
adapters on one RTX 4090. A holdout run has 26 rounds, so about 65 minutes per run and
about **33 hours for all 30 runs**, not the 12–13 hours estimated from a 10-month window.

## Check of the new spending limit: market stops remain

One development run (10 months, seed 1, each country on its own adapter, the new
market request) was made to check decision 2. It stopped in month 5: the Iran
adapter's market order exceeded its money after the one repair. Its repair said the
purchases came to "756.244M$—within the 389.788M$ limit", so it saw the limit and
compared wrongly. Under decision 1 the run was resumed once; it reached month 8 and
stopped the same way. It counts as a failure. Five of 22 market replies in the first
four months needed a repair, about the rate of the first timed run (8 of 37).

**Why it matters.** A holdout run has 26 rounds, and today any market order that still
overspends after its repair stops the run. On this evidence most holdout runs would end
as failures, whatever the world-inputs file holds. **Owner decision needed before the
holdout runs.** Options:

- **A (recommended): no market order instead of a stop.** When a market reply still
  overspends after its repair, the engine records it as that country's failed market
  step for the month (no purchases, sales kept or dropped as decided) and the run goes
  on. Every such failure is counted and reported per condition, so a model that cannot
  keep within its money is measured, not hidden.
- **B: scale the purchases down** in proportion until they fit, recorded as an engine
  adjustment. The run goes on, but the engine, not the model, chooses the final order.
- **C: keep the stop.** Most runs would be recorded as failures.

## The 580 provisional cells

| Cells | Where | Why provisional | Needs |
| ---: | --- | --- | --- |
| 194 + 5 | Need and sell, soybeans and wheat: Russia wheat; China soybean and wheat exports; Iran soybeans and wheat (the + 5 are 3 storage and 2 treasury cells that read them) | Values come from a USDA PSD download of October 2026, spread evenly over the marketing year; ADR 0043 Decision 4 requires the latest edition published before each round's month | Data work: transcribe the WASDE editions of June 2024 – July 2026 for the rows WASDE prints (as `tradeflows/wasde.py` does for Russia's wheat in the development window). Where WASDE prints no row (likely Iran), an **owner decision**: accept the later PSD vintage as a recorded deviation, or another rule |
| 173 | Need and sell of crude, LNG and pipeline gas for Russia and Iran, 2025–2026 | Stand-ins under owner decision B2 (b): no unofficial world total passed the check | **Owner decision**: accept the stand-ins as estimates for a holdout run (a recorded deviation), or name a source |
| 57 | China's crude, LNG and pipeline-gas exports from 2025 | No source: the GACC table holds imports only | **Owner decision** or a source for China's energy exports |
| 114 | Access rows | Most: the grounds (sources) disagree on a parameter, such as a tariff rate or date. The rest: `g_k` is missing (next row) | Reading each row's grounds and choosing; some may need an **owner decision** |
| 8 | `g_k`, the buyer's 2024 import share through the Strait of Hormuz (parameters; the access rows that use it are counted above) | The four-commodity tables hold no Gulf-origin shares | Data work: build the rule table from 2024 origin shares (ADR 0042 Decision 6) |
| 26 | Iran's crude imports | No value and no 2024 value to repeat | **Owner decision** (for example zero, as in the development window's stand-in) |
| 3 | China wheat 2024-11, US soybeans and wheat (one month each) | A dollar value with no volume | Data work |

Counts by section, from the builder: need 202, sell 251, access 114, parameters 8,
storage capacity 3, treasury 2; total 580.

## Recommended order

1. **Owner decisions** on the 173 Russia and Iran energy stand-ins, China's 57 energy
   exports, Iran's 26 crude imports and the PSD vintage for rows WASDE does not print
   (likely Iran's 104 soybean and wheat cells). These four decisions settle about 360
   cells.
2. **Data work** that needs no decision: the WASDE editions (June 2024 – July 2026), the
   `g_k` rule table, the three dollar-only rows.
3. **Access rows** with disagreeing grounds: read and settle, asking the owner where the
   sources leave a real choice.
4. Rebuild the file, load it with `python -m sovereign_agents.world_loader` (the guard
   must pass), then start the grid:

   ```bash
   uv run python -m sovereign_agents.holdout_runs --world-inputs FILE --out DIR
   ```

   It skips cells already in `runs.json`, so it can be stopped and restarted.
