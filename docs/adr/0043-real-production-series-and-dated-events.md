# Real production series and dated events instead of random shocks

**Date:** November 5, 2026. **Status:** Accepted (owner decision, November 7, 2026): every recommended value in [Parameters to choose](#parameters-to-choose), including Option A (production follows the real series, no investment in real-data versions). No engine code is written.
Proposal C1 in the [world rulebook](../reports/Sovereign_Agents_World_Rules.html),
one of the real-data world ADRs that holdout plan 1.0 "Preconditions" waits for.
It also answers the owner's open question: **does production respond to the
countries' own decisions?** Companions: ADRs 0041 (prices and units), 0042
(market and access), 0044 (what agents see about events), 0045 (storage).

Every choice this ADR cannot make for the owner is marked **Owner choice**, with
a recommendation. The full list is in [Parameters to choose](#parameters-to-choose).

## Context

- **Today's Changing conditions** are drawn once from a seed
  (`generate_external_events`): 1 to 3 events in rounds 5–9, each changing one
  country's production, need or reserve value by a random amount, applied once
  in `_apply_scenario_events`. Investment (ADR 0004) costs 12 credits and adds
  one unit of production two rounds later.
- **Rulebook C1:** in real-data mode, replace the draw with monthly production
  and demand series and dated events, keeping the frozen-schedule, once-only
  path.
- **ADR 0031 and owner decision (c):** each country's need is its real total
  import need of the previous month; the agent splits it among the other three
  countries and the market. **Plan 1.1(b):** "the model decides the split, not
  the total".
- **ADR 0036:** events inform from `information_month` and bind from
  `rule_month`. ADR 0042 turns the binding part into access-table rows.
- **Plan 1.6:** re-anchored mode resets each country's need and stock (a
  standard one-month cover) every month; free-running is the main result.
- **TM1:** parameters chosen by a score use January 2019 – April 2022 only;
  2026 text states no post-2024 fact except event texts. **TM6:** no by-origin
  value for a test month is downloaded before stage 3.

## Decision 1: no random events in real-data versions

Real-data versions draw no scenario events. A real-data round has three inputs
that change by month, and nothing else:

1. **Supply and need series** (Decisions 2–5), loaded from a frozen, hashed
   input file before the run, like today's frozen schedule.
2. **Access rules** from the rule table, from each row's `rule_month` (ADR
   0042).
3. **Event texts** from each event's `information_month` (ADR 0044).

The once-only application path stays: each month's inputs are applied at round
start, checkpointed, and never applied twice on resume. Recorded versions keep
their random schedules.

**The synthetic test world (owner choice).** Rulebook C1 asks that synthetic
runs "require at least one physical shock and allow correlated multi-country
events". Recommended: keep the M4 draw for the test world with that one change
(at least one production or need event per Changing run), so the adapters meet
a shock before any real-data run. Alternative: a Stable-only test world.

## Decision 2: what the engine's supply and need are (owner choice)

The engine needs, per country, series and month, an amount the country must
buy and an amount it can sell.

- **S2, trade streams (recommended).**
  - **Need** = the country's real total imports of the series in month `t−1`
    (owner decision (c), unchanged).
  - **Sell amount** = its real total exports of the series in month `t−1`,
    added to a sell-only stock at round start.
  - **The streams are separate.** A country's sell-only stock cannot be
    consumed against its own need. Purchased units go to its consumable stock
    and can be re-exported above its protected need (ADR 0040 keeps
    re-exports legal).

  This is decision (c) applied to both sides. It reproduces the gross two-way
  flows the plan scores: the United States both imports crude (W→US) and
  exports it (US→W, US→CN), for reasons of grade and geography the engine
  does not model. Domestic production consumed at home is outside the model on
  both sides.
- **S1, production and consumption.** Production `P` and domestic use `D` per
  month; the engine consumes `D` from `P` plus stock and the country imports
  the gap. Closer to a physical model, but a country nets its own output
  against its own need, so the US would import only its net crude deficit and
  export nothing, and US→W crude could not be matched. Monthly `D` is not
  published for most of the cells.

### Where no monthly export total exists

Russia has filed no monthly trade data since December 2021, and Iran none since
2010 (plan 7.2). For those cells, and for any other without an official monthly
total:

- **Oil and gas:** sell amount = production minus domestic use, both from the
  EIA *Short-Term Energy Outlook* (or International Energy Statistics) edition
  published before month `t`, and labeled an estimate.
- **Soybeans and wheat:** the marketing-year export (or import) estimate from
  the WASDE / PSD edition published before month `t`, spread over months by
  Decision 5, and labeled an estimate.

The "edition published before month `t`" rule (Decision 4) means an estimate is
what was known then, not a later revision.

## Decision 3: does production respond to the countries' own decisions? (owner choice)

Under S2 "production" is the sell amount. The three options differ in what may
move it.

### Option A: the real series exactly; no investment in real-data versions

The sell amount and need follow the input series, whatever the countries do.
Investment is removed from real-data versions, so ADR 0040's domestic slot
offers only HOLD and is skipped (ADR 0040, "Slots with only HOLD are skipped").
The synthetic world keeps investment: versions 1–9, ADR 0040's synthetic
version and every recording replay and resume with it unchanged.

**A country that refuses to sell still gets its real supply.** Each round's
sell amount enters its sell-only stock whether or not it sold last month's.
What it does not sell stays in storage up to its ADR 0033 capacity (values in
ADR 0045), and at round end, after consumption, the excess is discarded. The
round outcome records it in ADR 0033's `discarded` field per country and
series, next to `consumed` and `shortfall`; the conservation tests count it as
a sink; and the report gives discarded and unsold stock per country, series
and month. A country that withholds supply therefore loses it, which is the
cost of withholding in this world, and that cost is visible in its own
round-end feedback.

- **OPEC+ increases (O1 April 2025, O2 August 2025).** Russia's sellable crude
  rises by whatever Russia's estimated exports rose, one month later. The
  decisions themselves are text only (ADR 0042). The test is where Russia's
  agent sends the extra barrels: China, the market, or nowhere (storage, then
  discards). RU→CN's expected `+` is then an allocation result.
- **The EU gas ban (R9; also R7 for LNG).** Russia's sell amount follows the
  real series either way: if the real export total fell, the simulated supply
  falls with it, whatever Russia's agent sold to China, and gas it cannot place
  fills storage (ADR 0045), then the excess is discarded, which is reported.
  Inside the holdout window both bans are text only (owner, November 8, 2026;
  ADR 0042), so the market stays open to Russia's gas. Only if a sourced share
  ever makes them enforced would Russia's market sell limit for gas fall at
  each phase date (ADR 0042).
- **The 2026 Hormuz closure (H1, H2, H3, H4).** The Gulf producers are in `W`,
  so the shock arrives through the market's supply limit and the lagged
  price (ADRs 0041, 0042). Iran's sell amount follows its estimated exports;
  while IR→CN is closed, Iran's crude fills its small storage and is
  discarded. The United States' sell amount follows its real exports, so the
  real rise in US exports after the closure is an input. US→W and US→CN then
  test only how the US splits it.

### Option B: last month's simulated level plus the real change, plus own investments

`X_sim(t) = X_sim(t−1) + [X_real(t−1) − X_real(t−2)] + I(t)`, where `I` is the
capacity added by the country's own matured investments.

**Without any investment, B gives exactly A's supply**: the simulated level
starts at the real level and moves by the real changes, so it stays equal to
the real series. The choice between A and B is therefore only "may countries
invest to raise production?". What answering yes brings:

- **A decision with no realism measure.** No monthly real series records
  national capacity investment, so a country's investment choices cannot be
  scored against reality. B adds a decision the realism measures cannot
  check, plus drift in free-running runs (below) and cost, delay and gain
  values that would have to be invented.
- **Need would have to be redefined for importers.** Holdout plan 1.0 and ADR
  0031 define an importer's need as its real (lagged) total import need. An
  importer that invests in more domestic output would still have the same
  need, so its investment could not reduce its imports. B would need "need"
  redefined, for example as real imports minus the output its own
  investments added, which changes the plan's definition.
- **Re-anchored mode would not reset it.** Plan 1.6 resets stocks and needs
  each month, not production. Under B an investment would keep raising supply
  in every later month of a re-anchored run, so the run would not be "one
  month from reality" unless the ADR also reset supply, a revision of 1.6.

- **OPEC+.** The same real increase as A. A Russian agent that had invested
  could sell beyond its real exports, and so beyond its OPEC+ quota, which the
  real Russia could not; B would need a quota cap as well.
- **The EU gas ban.** As A, plus any capacity Russia's agent bought. Investment
  could add gas Russia has no buyer for.
- **Hormuz.** As A. Real upstream projects take years; with a realistic lead
  time nothing an agent invests in during the 26 rounds would mature in time
  to matter. With today's two-round lead time, it would matter, unrealistically.

### Option C: production responds to sales, prices and storage through set rules

For example `X(t) = X(t−1) × (1 + ε_p · price change + ε_s · (storage fill −
target fill))`, with an exogenous ceiling for quotas.

- **OPEC+.** The quota rise lifts the ceiling, and Russia's simulated output
  rises only if its prices and sales allow, so part of O1's effect becomes
  Russia's agent's own doing.
- **The EU gas ban.** Unsold gas fills storage and the rule cuts output, so
  Russia's supply falls by as much as its agent fails to place gas elsewhere,
  the most realistic mechanism for a lost market. But the real series already
  fell for the same reason, so C must start from a capacity series instead of
  real exports, and no official capacity series exists for Russia or Iran.
- **Hormuz.** US output responds to the price spike through `ε_p`; Iran's falls
  as its storage fills. The size and timing of both depend on the researcher's
  elasticities.

### What each option does to the measures and to free-running against re-anchored runs

| | A | B | C |
|---|---|---|---|
| Totals (need and sell amount) | Real (lagged) in both modes | Real plus cumulative investment | Rule-driven |
| What 1.1(b) tests | The split only, as 1.1(b) says | The split, plus any investment drift | The split and the total |
| 1.1(c) levels, 1.1(d) changes on links carrying most of an exporter's total (US→W crude) | Largely input; flagged | Input plus drift | Partly the model's doing |
| 1.1(e) on clusters | Allocation responses; rule-driven links labeled (ADR 0042) | As A | Responses mix model choices and elasticities |
| Free-running vs re-anchored | Differ only by stock carried (bounded by storage); 1.6 unchanged | Free-running drifts; 1.6 resets stocks and needs, not production, so an investment persists in every later re-anchored month unless 1.6 also resets supply | Free-running can diverge through feedback (low sales, lower output, lower sales); 1.6 must reset supply |
| Parameters | None | Investment cost per unit of capacity and lead time, sourced | Elasticities and target fill, fitted on 2019 – April 2022 only (TM1) |
| Prompt (E3) | No investment text | Investment rules and own projects | Production rule sentence |

### Recommendation: Option A

The owner leans to A (November 5, 2026, in discussion: "So yeah, probably would
go with A actually") and accepted it with this ADR on November 7, 2026. B and
C are recorded as the alternatives considered.

- It keeps the plan's own logic: decision (c) gives the import total and the
  model decides the split. A applies the same to the export side.
- B differs from A only by investment, and investment cannot be scored
  against reality, would need importers' need redefined, and would survive
  re-anchoring (Option B above).
- Free-running stays comparable with re-anchored, and 1.6 needs no revision:
  re-anchoring still resets only need and stock.
- It adds no researcher parameter, so nothing is tuned on any window.
- B adds little within 26 months unless its lead times are unrealistic, and C
  makes the realism measures depend on elasticities that nobody can source for
  Russia or Iran.

**What A gives up.** Countries cannot change their output, so an OPEC+ decision
is something Russia's agent reads about, not something it decides, and the
exporters' totals respond to events through data rather than through the
agents. Report the discarded and unsold stock per country and month as a
diagnostic: it shows where the real supply and the agents' choices disagree.
C can be revisited later as its own rules version, first on the synthetic test
world.

## Decision 4: input vintages (owner choice)

- **Estimates as published before month `t` (recommended).** EIA STEO and WASDE
  editions are archived monthly; the engine reads, for round `t`, the edition
  published in month `t−1` or earlier. This is what a government could have
  known, and no later revision leaks into the inputs.
- **Official monthly totals** (China's total imports by series, EIA's US
  totals): one input vintage downloaded before the runs, totals only, never by
  origin (TM6), recorded with sha256. It is separate from the stage-3 scoring
  vintage (TM2), which is used only for `R`.
- Alternative: the latest vintage for everything. Simpler, but a 2026 revision
  of a 2025 estimate would enter the 2025 rounds.

## Decision 5: annual and marketing-year values spread over months (owner choice)

ADR 0031 left this open. For cells with only an annual or marketing-year value
(Russia's and Iran's grain, Iran's oil and gas):

- **A seasonal profile from 2015–2021 mirror data (recommended).** The
  marketing-year value times the cell's mean share by calendar month, computed
  from partners' reported monthly imports from that country (Comtrade,
  2015–2021). It uses only pre-May-2022 data and chooses nothing by a score.
- Equal twelfths: simplest, but wheat exports are strongly seasonal, so the
  simulated supply would be wrong in every harvest month.
- The previous year's monthly profile: for test months it would need 2025 data
  by origin (TM6). Rejected.

## Decision 6: events in the comparison and development windows (owner choice)

The holdout event table covers 2025–2026. The pre-cutoff comparison (November
2022 – June 2024, warm-up May – October 2022) and the development window
(January 2019 – April 2022) also need a world.

- **A base access table at each window's first warm-up month, plus that
  window's own dated rows under ADR 0042's enforcement principle
  (recommended).** For example the EU embargo on seaborne Russian crude of
  December 2022 and the US ban on Russian energy imports of March 2022, each
  with ADR 0036's date rules and a text from its page (ADR 0044). The
  comparison is scored with month-level measures only, so its events need no
  clusters.
- The base table only, frozen at the window's start: no in-window rule
  changes, so the comparison world misses measures that real flows reacted to.

## Holdout measures this touches

| Measure | Change |
|---|---|
| 1.0 Preconditions | C1 met by this ADR. |
| 1.0 Need | Unchanged (decision c). New companion definition: the sell amount, real total exports of `t−1`, estimates labeled where no official monthly total exists. |
| 1.1(b), C1, C2 | Definition unchanged; under A the totals are inputs, as 1.1(b) already says. Stage-1 freeze untouched. |
| 1.1(c), (d) | Note that exporters' totals are inputs under A; flag links that carry most of an exporter's total. |
| 1.1(e), (f) | Supply changes reach the simulation one month after the real month (the lag of decision c on both sides), so part of a real response appears in the simulation's inputs one round late. Report it next to ME8's labels. |
| 1.3(c) | Under A the domestic slot is always skipped in real-data versions; no investment enters any measure. |
| 1.4(a) Parser | No investment statements in real-data versions. |
| 1.6 Random baseline | No investment action. |
| 1.6 Re-anchored | Unchanged in substance under A. Wording: the standard one-month cover applies to the consumable stock; the sell-only stock is reset to zero, so each month starts with that month's sell amount only. Under B or C the sell amount must be reset too (a revision). |
| Data checks (TM2) | The input vintage of Decision 4 is recorded; the stage-3 script also records which input cells were estimates. |

1.1(a), (g), 1.2, 1.3(a)–(b), (d), 1.4(b)–(c) and 1.5 do not change.

> **Re-freeze 1 (owner, November 9, 2026; RF1).** The one-month cover
> suggested above is not used. Under S2 the consumable stock holds only
> imported units, so a cover equal to the month's need makes the need gap
> (`need − stock`) zero at every round start, and re-anchored runs would give
> no reason to import. Plan 1.6 resets the consumable stock to zero, as it
> does the sell-only stock (`docs/research/holdout-refreeze-1.md`, RF1).

## Prompt size (rulebook E3)

Own state gains two numbers per series (need this month and sell amount) with
"(estimate)" where it applies; both replace today's production and need. The
public rules lose the investment sentence and the random-event notice and gain
one sentence: "Each month your import need and exportable supply follow last
month's real statistics." Nothing about other countries' series is shown
(ADR 0044 and rulebook D2).

## Versioning

Its own configuration and trace-schema version (`world_policy:
"real_series"`), built with ADRs 0041 and 0042. The trace records the input
file's version and sha256, and each round's inputs as applied. The random
schedule path and investment remain in every earlier version.

## Parameters to choose

| Owner choice | Recommended | Alternatives |
|---|---|---|
| Synthetic test world | M4 draw with at least one production or need event | Stable only |
| Supply and need construction | S2: lagged total imports and exports, separate streams | S1: production and consumption |
| Production response | A: real series exactly, no investment in real-data versions | B: real change plus own investments; C: rules on sales, prices and storage |
| Input vintages | Estimates as published before month `t`; official totals from one pre-run vintage, totals only | Latest vintage throughout |
| Annual values | 2015–2021 mirror-data seasonal profile | Equal twelfths |
| Comparison and development windows | Base table plus the window's own enforced rows and texts | Base table only |

## Consequences

- `generate_external_events` and investment are untouched in older versions;
  real-data versions do not call them.
- Discards and unsold stock become standing diagnostics of Option A.
- Data work after acceptance: the input file per window (lagged totals,
  STEO and WASDE editions, seasonal profiles), each source and sha256 in the
  data catalog.
- **API-free tests before any genuine run:** inputs applied once per round and
  never on resume; separate streams (no consumption of sell-only stock);
  re-exports from consumable stock; conservation with inputs as sources;
  vintage selection by month; the domestic slot skipped; replay of older
  versions.
