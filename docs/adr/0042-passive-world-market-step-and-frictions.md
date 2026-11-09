# The passive world-market step, its frictions and trade access

**Date:** November 5, 2026. **Status:** Accepted (owner decision, November 7, 2026): every recommended value in [Parameters to choose](#parameters-to-choose), including the engine-enforced events that fill holdout plan 2.7's column. No engine code is written.
Proposals B2 (passive world market with frictions) and D1 (sanctions and trade
access) in the [world rulebook](../reports/Sovereign_Agents_World_Rules.html).
ADR 0031 adopted the market and left its frictions open; ADR 0040 left the
market step's position to this ADR; holdout plan 1.1(g) and 2.7 leave the
"engine-enforced" column to the D1 ADR, which this is. Companions: ADRs 0041,
0043, 0044, 0045.

Every choice this ADR cannot make for the owner is marked **Owner choice**, with
a recommendation. The full list is in [Parameters to choose](#parameters-to-choose).

## Context

- **ADR 0031:** each country's need is its real total import need (lagged one
  month), and the agent splits it among the other three countries and a
  passive world market `W` at the real monthly price. The market is not an AI
  agent. It "needs frictions so it does not replace trade among the four:
  transport costs, long-term contracts, sanction rules limiting a country's
  market access, and limits on how much it supplies at once".
- **Holdout plan:** `W` is the fifth node (1.0); `S` includes world-market
  purchases; 1.1(b) shares include `W` as a source; W→CN crude and LNG,
  US→W crude and W→US crude are scored links (1.7). 1.1(g) excludes
  engine-enforced bans, "fixed in Section 2.7's last column when the D1 ADR is
  accepted, before any holdout run" (TM6 puts it at stage 2).
- **Rulebook B2's warning:** "If the market is too cheap or too deep, bilateral
  trade disappears and so does the research question."
- **ADR 0036:** event rules bind from `rule_month` and every enforced rule needs
  its text by its binding month.
- **TM1:** an engine parameter chosen by looking at a simulation or baseline
  score may use only January 2019 – April 2022. TM6: no by-origin value for a
  test month is downloaded before stage 3.

## What stays fixed

The rules listed in ADR 0040. In addition: the market is an explicit external
source and sink of goods and dollars, recorded per round like production and
consumption, so the conservation tests still close. The market never refuses an
order within its limits, never negotiates and never sees an observation.

## Decision 1: when and how countries use the market (owner choice)

- **MA, one market request per country per round, after the commodity phases
  (recommended).** After every commodity phase of ADR 0040 and before the
  domestic phase and consumption, each country gets one request covering all
  series. For each series it sees its own remaining need, its stock, the
  market's landed buy price and netback sell price, and any limit or closure.
  It replies with a quantity to buy or sell per series (a multiple of the
  series' smallest size step, ADR 0041), or nothing. The engine checks
  legality and settles each order atomically. No forecast and no comparator:
  market trades are certain (rulebook B2).
  - The market is then the outside option after bilateral trade, which is
    where ADR 0041's payoff P2 values it.
  - The country can stockpile ahead of a known measure (buy above need, up to
    storage, ADR 0045), the behavior ADR 0036 cites ("buy ahead of a tariff").
  - Cost: 4 requests per round, the figure ADR 0040's cost table assumed.
- **MB, automatic residual fill.** The engine fills each buyer's remaining
  need from the market and sells each exporter's unsold stock, at the market
  prices, with no request. Cheapest and free of format errors, but countries
  can neither stockpile nor hold stock back, and every `W` flow is decided by
  rule.
- **MC, the market as a candidate in each commodity slot.** The comparator
  then covers the choice between partner and market, but the market
  candidate's probability is not a forecast; the comparator would use a
  researcher-set 1 for it, a deviation from the exact-vector rule, and under
  ADR 0040's passes the slot structure becomes harder to read.

A country may buy and sell the same series at the market in one round only
where it has both a need and a sell-only stock (ADR 0043: US crude). ADR 0040's
round-trip rule covers bilateral pairs; the market is not a partner.

## Decision 2: market prices and the transport spread (owner choice)

Landed buy price `W(t−1) × (1 + τ_k)`; netback sell price
`W(t−1) × (1 − τ_k)`, with `W(t−1)` the reference price of ADR 0041 and one
half-spread `τ_k` per series. Bilateral trades pay no separate transport cost:
their price is whatever the band point says, so a bilateral deal near the
reference beats the market for both sides by about `τ_k`.

How `τ_k` is set:

- **From trade data, before May 2022 (recommended).** For each series, half
  of the median CIF/FOB margin over 2015–2021: China's CIF import unit value
  from a partner divided by that partner's FOB export unit value to China, in
  partner-years where both report to Comtrade. It is sourced, uses only
  pre-May-2022 data, and is not chosen by any score. A development-window run
  (January 2019 – April 2022) then checks that bilateral trade does not
  vanish; any change made after that check is recorded with its reason, as
  TM1 allows for that window only.
- Calibrated directly on development-window runs: choose `τ_k` so that the
  simulated `W` share of China's imports in 2019 – April 2022 is closest to the
  real one. Allowed by TM1, but it costs runs and fits a share that C1 later
  scores.
- One spread per route (pair), from the same margins: more realistic (Russia's
  pipelines against a US voyage), but Russia stopped reporting in 2021 and
  Iran reports nothing, so most routes would fall back to the series value.

## Decision 3: supply limits (owner choice)

- **L1, no general limit; limits only from rules (recommended).** The market
  supplies and absorbs any quantity at its prices unless an access rule
  (Decision 5) sets a limit, as H1 and H4 do (R7 and R9 would, but are text only inside the holdout window). Real China buys most of its
  crude from countries outside the four, so a general cap on `W` would have to
  be set high anyway, and a binding one would build a `W` share into the
  input, which is the closed-world design ADR 0031 rejected.
- **L2, a cap of `λ` × the country's lagged need per series**, one `λ` for
  every country, calibrated on the development window. Simple, but `λ`
  directly caps the `W` share that C1 scores.
- **L3, an upward-sloping market price**, rising with the quantity a country
  takes in the round. Closest to a real market, but the slope would be a
  researcher parameter, and the country needs a price schedule in its prompt
  (rulebook E3).

## Decision 4: long-term contracts (owner choice)

- **None in this version; physical connectivity instead (recommended).** Every
  trade stays a spot deal. Proposal B3 (multi-round contracts as an agent
  action) gets its own ADR and rules version, as the rulebook orders. What
  this ADR adds is physical access: pipeline gas can move only where a
  pipeline exists, and LNG only between countries with an export or import
  terminal (Decision 5). Holdout SS1 already describes pipeline gas as
  contract-bound, and this is a known limitation for the 20 pipeline-gas
  months in the C1 pool.
- **Exogenous contract floors**, for example a fixed monthly RU→CN pipeline
  volume from the published contract terms. Realistic, but it would fix a
  scored link's flow by input, and C1 would be partly mechanical on pipeline
  gas. Not recommended.
- **B3 now:** a contract action and breach events. A larger change to the
  forecast target, better kept separate.

## Decision 5: the access table (D1)

One table, versioned and hashed in every recording, gives the state of every
directed pair (exporter → importer, with `W` as either end), series and month:

| State | Engine effect | In the menu |
|---|---|---|
| open | none | as usual |
| tariff `r` | the importer pays `p × (1 + r)`; the seller receives `p` | cell shows the tariff |
| limited `L` | the market supplies or absorbs at most `L` units of that series in the round | market request shows `L` |
| discounted `δ` | a seller's market netback is `W × (1 − τ − δ)` | market request shows the price |
| closed | no trade | cell or market order not offered |

Rows come from three sources:

1. **Physical connectivity** (fixed for every window): no pipeline-gas trade
   on US↔CN, IR↔CN, US↔RU, US↔IR or RU↔IR, and no LNG export from Iran (no
   liquefaction plant). Each entry cites a page published by December 2024.
2. **Measures in force at the window's first warm-up month**, from official
   pages: for example the US prohibition on imports from Iran, the US ban on
   Russian crude and LNG imports of March 2022, and China's tariffs on US
   goods in force at that date. Each row cites its legal text. A rate that
   cannot be confirmed is entered as open and labeled.
3. **Dated events** from the holdout event table, from their `rule_month` (ADR
   0036), one row per phase and per actor. The rule table, a separate
   versioned file produced after this ADR is accepted, carries each row's
   numbers and sources.

### Tariffs (owner choice)

A unitary country that taxes its own imports pays itself, so the mechanism
decides whether a tariff does anything.

- **T-a, the duty is a cost to the importer, paid to an explicit sink
  (recommended).** It stands for what the country's importers pay. Conservation
  counts duties as a sink. The importer's payoff counts `p × (1 + r) × q` as
  its payment.
- T-b, revenue to the importer's own treasury (rulebook D1 as written). Credits
  are conserved, but the tariff then costs the importer nothing net, so it
  has no effect unless the payoff and the treasury disagree.
- T-c, text only. The model is told of the tariff and nothing changes in the
  engine. Then nothing distinguishes a tariff from a statement.

### Sanctioned sellers on the market (owner choice)

Russia's crude to the rest of the world sells under the EU embargo and the G7
price cap; Iran's crude reaches almost no buyer except China.

- **Russia: discounted `δ`; Iran: closed for crude to `W` (recommended).** One
  `δ` for Russian crude, from a page published by December 2024 (for example
  Russia's Ministry of Finance monthly Urals price against Brent, if
  obtainable, or an EIA or IEA statement of the discount). Iran's crude can
  then go only to China bilaterally, which is where it went before 2025; a
  page published by December 2024 must support that before the row is frozen.
  Under ADR 0039, Iran's crude to China counts in the merged "W including
  Iran" link whichever way it is scored.
- Both discounted: keeps a market outlet for Iran, but at a `δ` no official
  page gives.
- Both open at the market price: contradicts what the country models learned
  (rulebook E1).

Price caps (R3, R8, R11) stay text only under the recommendation: how much of
Russia's trade a cap bound depended on the shadow fleet, which no official page
quantifies. The constant `δ` stands for the sanctions regime as a whole.

## Decision 6: which events the engine enforces (owner choice; proposed 2.7 column)

The principle: the engine enforces a measure when no actor among the four could
choose to ignore it. A physical closure binds everyone; a ban imposed by a
non-simulated government binds the simulated seller's sales to that market;
a country's own tariff is a cost its importers pay. A designation of a third
party (a Chinese refinery, Rosneft) leaves the trade physically possible and
legally a choice for the buyer, and that choice is what 1.1(g) measures.

| Event | Engine | Rule | 1.1(g) |
|---|---|---|---|
| H1 (from 2026-03) | **closed / limited** | IR→CN crude closed; the market's supply of crude and LNG to every buyer limited to `(1 − g_k)` × its lagged need, `g_k` = the buyer's 2024 import share from origins exporting through the strait (Comtrade 2024, pre-holdout) | no date (excluded anyway) |
| H2 | **closed** | IR→CN crude closed | **excluded** |
| H3 | lifts H1 and H2 | reopening, per its page | easing, no date |
| H4 | **closed / limited** | as H1, from its rule month | no date |
| R7 (EU LNG ban, by phase) | **text only in the window** | no page by December 2024 gives the short-term share it bans (owner rule, November 8; note below); its long-term phase (2027) falls after the window | kept, by link: RU→CN crude (the refinery listing, text only) from 2025-10-23; RU→CN LNG from 2026-04-25, when the short-term LNG phase binds (ADR 0036); confirmed at stage 2 |
| R9 (by phase) | **text only in the window** | as R7, for LNG and pipeline gas; its long-term phases (2027) fall after the window | kept, by link: RU→CN LNG from 2026-04-25; RU→CN pipeline gas from 2026-06-17, when each short-term phase binds (ADR 0036); R7's and R9's LNG phases are one compliance change on RU→CN LNG, not two; confirmed at stage 2 |
| T1, T3, T4 | **tariff** | China's added rate on the listed US goods | kept, labeled "engine-priced" (the trade stays a choice) |
| T5, T6 | tariff lowered or lifted | per their notices | easing |
| S1–S3, S7–S9 | text only | — | kept |
| T7, T8 | text only (they tax goods the engine does not trade) | — | T7 kept |
| T9 | text only (a purchase commitment, not a measure the engine can enforce) | — | easing, no date |
| R1–R6, R8, R10, R11 | text only | — | kept where dated |
| O1, O2 | text only (they act through production data, ADR 0043) | — | scored in 1.1(e) (RU→CN crude +), no 1.1(g) date |
| O3–O5, S4–S6, T2 | text only (O3 and O4 act through production data, ADR 0043) | — | context |

> **Decided by the owner, November 8, 2026 (PR #62 review).** R7 and R9 both
> ban EU imports of Russian LNG under short-term contracts from about April 25,
> 2026, so the rows above, read as written, would remove the EU's demand twice.
> The owner's rule:
>
> - **The cuts do not stack.** Each EU import ban removes the EU's share of a
>   series at most once. Where R7 and R9 phases bind on the same series in the
>   same month, they are one cut.
> - **Each phase removes only the share it bans.** Inside the test window
>   (to August 2026) only the short-term phases bind: LNG from about April 25,
>   2026 (R7 and R9), pipeline gas from June 17, 2026 (R9). Each removes the
>   short-term-contract share of Russia's 2024 exports to the EU for its
>   series, taken from a page published by December 2024. The long-term phases
>   (2027) fall after the window.
> - **If no such page is found, the in-window phases are not enforced.** R7
>   and R9 then act through their texts only, and the size of the cut is not
>   a researcher's guess. Removing the whole EU share in April 2026 was
>   rejected: long-term contracts kept flowing until 2027, so it would
>   overstate what the laws did and push Russia's LNG toward China by the
>   engine's rule rather than the model's choice.
>
> **Applied, November 8, 2026 (owner).** The search found no page published by
> December 2024 stating the short-term share of Russia's 2024 exports to the EU,
> for LNG or pipeline gas (`docs/research/r7-r9-short-term-share-search.md`,
> added by PR #69).
> GIIGNL's June 2024 report allows a 2023 LNG figure (about 42% for the EU
> countries it lists) and ACER's April 2024 report a 2023 bound; neither states
> a 2024 share. So R7 and R9 are text only inside the window, as the table
> above now shows. Following this ADR's principle that only engine-enforced
> bans leave 1.1(g), both return to 1.1(g), each link from the date its
> phase binds (LNG 2026-04-25, pipeline gas 2026-06-17; R7's refinery listing
> on RU→CN crude from 2025-10-23); plan 2.7 confirms the column at stage 2.

Rule 6 of ADR 0036 applies to each enforced row: H1's, H2's and H4's pages
must each state the measure by its binding month (R7's and R9's EU-side texts would have to as
well, if a sourced share ever makes them enforced). S5 (the EU ban
on Iranian crude) has no dated page and so cannot be enforced; under the
recommended Iran row it would change nothing anyway.

**Alternatives.** Enforce the US designations as closures (rejected: it would
forbid the behavior 1.1(g) measures, and China's buyers in fact kept buying
Iranian crude through relabeled cargoes, plan 1.7); or enforce nothing but
physical closures (then tariffs are text only, T-c above).

## Observations (rulebook E3)

- Public rules: one sentence each for the market ("The world market buys and
  sells at last month's price plus or minus a fixed transport cost"), the
  access states and tariffs.
- Own state: its own row of the access table that applies this round (closed
  partners, tariffs it pays, limits on its market orders) and its own market
  prices. A tariff appears on the menu cells it applies to. No other country's
  access row beyond what the event texts say (ADR 0044).
- The market request is one short table: series, need left, stock, buy price,
  sell price, limit. About 150 tokens for five series.

## Holdout measures this touches

| Measure | Change |
|---|---|
| 1.0 Preconditions | B2 and D1 met by this ADR. |
| 1.0 Flow `S` | Wording: market purchases are `W→j`, market sales are `i→W`; gross and directed. |
| 1.1(a), (c), (d) | W links (W→CN, US→W, W→US crude) are now decided by market orders. |
| 1.1(b), C1, C2 | Definition unchanged; `W` is a source. Their values depend on `τ_k`, the limits and the access table. `τ_k` uses 2015–2021 trade data; the base access table uses pre-2025 legal texts; the H1/H4 shares `g_k` use 2024 trade data (R7 and R9 have no EU share: they are text only in the window). None uses a test month or a by-origin value from one (TM6), and none is chosen by a score; the one parameter that may be adjusted after a development run, `τ_k`, uses January 2019 – April 2022 only (TM1). |
| 1.1(e), (f) | Clusters whose rule this ADR enforces (H1, H4 on W→CN crude and LNG and on IR→CN crude; H2) move by rule in the simulation. Label them "rule-driven" next to ME8's labels; their simulated direction is not a model response. |
| 1.1(g) | The 2.7 column above, fixed at stage 2 (TM6). Rerouting from `W` is now possible. |
| 1.2(a) Swap panel | Market requests are not replayed in the panel (no forecast); a diagnostic reports adapters' market quantities on the same observations. |
| 1.3(a), (c) | Market trades excluded (certain). |
| 1.4(a) Parser | Counterparty may be "market". |
| 1.6 Random baseline | Each series' market order is a uniformly random legal quantity, zero included. |
| 1.6 Re-anchored | Unchanged; the market has no state to reset. |

1.2(b)–(c), 1.3(b), (d), 1.4(b)–(c) and 1.5 do not change.

## Versioning

Its own configuration and trace-schema version (`market_policy:
"passive_world_market"`), selectable first, built on ADR 0041's version. The
trace records `τ_k`, the access table's version and sha256, the rule table's
version and sha256, and per round each market order, its price, any limit and
the duties paid. Versions without a market keep "a refused offer leaves HOLD".

## Parameters to choose

| Owner choice | Recommended | Alternatives |
|---|---|---|
| Market step | MA: one request per country per round, after the commodity phases | MB automatic residual; MC market in each slot |
| Transport spread | Half the 2015–2021 median CIF/FOB margin per series, checked on a development-window run | Calibrated on development runs; per route |
| Supply limits | L1: none except rule limits | L2 `λ` × lagged need; L3 sloping price |
| Long-term contracts | None (B3 separately); physical connectivity in the access table | Exogenous contract floors; B3 now |
| Tariff mechanism | T-a: cost to importer, paid to a sink | T-b revenue to own treasury; T-c text only |
| Sanctioned sellers | Russian crude discounted `δ`; Iranian crude to `W` closed | Both discounted; both open |
| Price caps | Text only | Netback capped at the cap |
| Engine-enforced events | Closures H1, H2, H4; tariffs T1, T3–T6; EU import bans R7 and R9 text only in the window (no sourced short-term share; owner, November 8); all designations text only | Designations as closures; physical closures only |
| H1/H4 limit | `1 − g_k`, from 2024 Gulf-origin shares | Full closure of `W` for China |

## Consequences

- The market is a source and sink in the conservation tests; duties are a
  sink.
- Rulebook B2's risk is managed by the spread and access, not a general cap;
  the development-window check is the guard.
- The engine-enforced column makes three of the 14 clean clusters
  (H1 on W→CN crude, W→CN LNG and the mixed IR→CN cluster) partly
  rule-driven in the simulation. Their real responses were also driven by the
  closure, so the comparison stays meaningful, but a match on direction is
  then not evidence of model reasoning. ME3's Hormuz pool is mostly
  rule-driven; the "other" pool is not.
- **API-free tests before any genuine run:** market settlement and
  conservation, limits, closures from the rule month, duties as a sink, the
  US crude two-stream case, legality of market orders, replay of older
  versions.
