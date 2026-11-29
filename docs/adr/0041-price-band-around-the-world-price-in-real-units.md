# Price offers as a band around each month's world price, in real units

**Date:** November 5, 2026. **Status:** Accepted (owner decision, November 7, 2026): every recommended value in [Parameters to choose](#parameters-to-choose); the band's width still needs its pre-May-2022 source, as the table says. No engine code is written.
Proposal B1 in the [world rulebook](../reports/Sovereign_Agents_World_Rules.html).
One of the real-data world ADRs that holdout plan 1.0 "Preconditions" waits for
(B1, B2, D1, C1, with ADR 0040 for B4). Its companions are ADR 0042 (world
market and access), ADR 0043 (production series and dated events), ADR 0044
(what agents see about events) and ADR 0045 (storage capacities).

Every choice this ADR cannot make for the owner is marked **Owner choice**, with
a recommendation. The full list is in [Parameters to choose](#parameters-to-choose).

## Context

Today every trade is 1 or 3 synthetic units at 2 or 4 credits per unit
(`TradeGrid`, `sovereign_agents/config.py`). `AGENTS.md` fixes "at most one
3-unit offer per round at 2 or 4 credits/unit" for v1, and the payoff gives a
needed unit 10 points against 1 point per credit (`m4_rules.conditional_payoff`).
Three things make this unusable for the real-data world:

- **The holdout measures compare simulated with real flows in real units.**
  Plan 1.0 fixes crude in thousand barrels per day (kb/d, monthly average), gas
  in billion cubic metres (bcm), soybeans and wheat in thousand tonnes (kt).
  The plan's preconditions say that under the current grid "simulated flows
  cannot be expressed in real units".
- **Two prices make bargaining a binary choice.** In run `355e5116`, 28 of 45
  offers chose the low price (rulebook B1). Real contracts price against a
  benchmark with a premium or discount; sanctioned sellers sell at a discount.
- **The fine-tuned models learned barrels, tonnes and dollars** (rulebook B1,
  E1). Synthetic units throw that away.

The trade-table work built the monthly world prices: World Bank Pink Sheet, October 2026
edition, 2010-01 to 2026-09 (`tradeflows/prices.py`,
`docs/research/m5-world-prices-sources.md`). The primary series are Brent
($/bbl), Japan LNG ($/mmbtu), Europe TTF as a pipeline-gas proxy ($/mmbtu),
soybeans ($/t, basis changes at 2025-01 from CIF Rotterdam to FOB US Gulf) and
US HRW wheat ($/t).

## What stays fixed

As in ADR 0040: the engine owns the world; forecasting and selection are
separate requests; every forecast is committed before the partner is asked; the
comparator reuses the exact stored forecast vector and is a same-state
calculation; settlement is atomic, rejected trades move nothing, and no balance
goes negative; observations are fresh and allowlisted. ADR 0040's commodity
phases are the frame: everything here happens inside one commodity slot.

## Decision 1: units

Quantities are traded in the plan 1.0 unit of each series, so `S` and `R` need
no conversion when scored:

| Series | Quantity unit | Price unit (reference series) | Payment |
|---|---|---|---|
| crude | kb/d for the month | $/bbl (Brent) | kb/d × days in month × $/bbl ÷ 1,000 = $ million |
| gas_pipe | bcm | $/mmbtu (see Decision 2) | bcm × mmbtu per bcm × $/mmbtu |
| gas_lng | bcm | $/mmbtu (Japan LNG) | as pipeline gas |
| soy | kt | $/t | kt × $/t ÷ 1,000 = $ million |
| wheat | kt | $/t (US HRW) | as soybeans |

**Stocks are volumes** (clarification, code review, November 8, 2026; no
accepted value changes). Crude is traded as a rate (kb/d for the month) but
stored as a volume, in thousand barrels (kb): a trade, a need, a sell amount
or a market order of `x` kb/d in a month of `n` days moves `x × n` kb. Stock,
consumption, discards, capacities (ADR 0045) and the conservation tests use
kb, so a stored barrel is conserved across months of different length (100
kb/d bought in January is 3,100 kb; selling 100 kb/d in February moves 2,800
kb and leaves 300 kb). Gas (bcm) and soybeans and wheat (kt) are already
monthly volumes and are stored in the same units. The holdout scores still
compare flows in kb/d, as plan 1.0 fixes.

Payments and credits are in **million US dollars**. The factor from bcm to
mmbtu is a new conversion factor. Plan 1.0 already requires the conversion
factors to be fixed in the data-preparation code before any holdout run (stage
2, TM6); this one joins them, sourced and recorded with the barrels-per-tonne
and cubic-metres-per-tonne factors.

## Decision 2: the reference price

### Which month (owner choice)

- **The last published month, `W(t−1)` (recommended).** The Pink Sheet
  publishes a month's average early in the next month, so in round `t` the
  latest known value is `t−1`. The band and the market (ADR 0042) both use it.
  This matches plan 1.0 ("Observations show real prices and statistics only up
  to month `t−1`") and owner decision (c), which lags need by one month.
  Every price a country sees is known when it acts, so the forecast target
  stays the partner's behavior. A price shock reaches the world one round
  late: H1's March 2026 spike sets prices from the April round.
- **The current month, `W(t)`.** The engine would charge the month's real
  average, which no country can know when it acts. Each country would also
  have to forecast the price, which brings 1.3(b) into play and adds a second
  source of error to the selection gap. Real traders do not know the month's
  average either, so this is the more realistic one, but it mixes price
  forecasting into a measure built for partner forecasting.

### Which series

The plan already fixes Pink Sheet Brent for crude (1.7: "One Brent series is
used throughout"), so the Brent–Dubai spread noted in the trade-table work is not
reopened here. LNG uses Japan LNG, the only LNG price. Wheat uses HRW.

**Pipeline gas (owner choice).** No Russia–China or Central Asia–China pipeline
price is published. Candidates:

- **TTF, the trade-table primary (recommended).** Sourced and built. Its level
  is European, and in 2022 it rose far above Asian oil-indexed contract prices,
  so the comparison window's pipeline prices will look high. Inside one
  commodity, every source (Russia, the world market) is priced off the same
  reference, so the split among sources, which 1.1(b) scores, depends on the
  band and the market spread, not on the level. The level matters for
  treasuries, which Decision 7 keeps non-binding.
- Japan LNG for both gas series: one gas price, simpler to read, but pipeline
  gas would then cost as much as LNG.
- An oil-indexed formula (a slope times lagged Brent): closest to how pipeline
  contracts are priced, but only if a slope can be sourced from a page
  published by December 2024. None is in the repository.

**Soybeans' basis break.** The series is CIF Rotterdam to December 2024 and FOB
US Gulf from January 2025, so it drops by roughly the freight in the first test
month. There is no overlap to splice on. Use it as published, label the break,
and report it as a limitation. The warm-up and comparison windows use the CIF
basis and the test window the FOB basis; ADR 0042's market spread is the same
in both, so the break moves prices, not the band's shape.

## Decision 3: the price band (owner choice)

Each commodity slot's menu has a few price points, each a fixed multiple of
`W(t−1)`. Counters use the same points, as they use the grid today.

| Option | Points | Menu prices |
|---|---|---|
| **±30% in 15% steps (recommended)** | 5 | 0.70, 0.85, 1.00, 1.15, 1.30 × W |
| ±20% in 10% steps | 5 | 0.80 … 1.20 × W |
| ±20% in 5% steps (rulebook B1's example) | 9 | 0.80 … 1.20 × W |
| Asymmetric, −40% to +20% | 5 | 0.60, 0.75, 0.90, 1.05, 1.20 × W |

Reasons for the recommendation:

- **Five points keep forecasts short** (rulebook E3). The menu's price points
  are exactly the points forecast, so no probability is interpolated and the
  exact-vector rule holds without a researcher assumption.
- **The width must cover a sanctioned seller's discount.** The band is the only
  way a discount can be expressed. Its width is fixed from information dated
  before May 2022 (TM1): the largest discount to the reference price observed
  for any of the four countries' exports in January 2019 – April 2022, which
  includes the widening of the Urals discount after February 2022. That figure
  must be sourced on a page published by April 2022 before the width is
  frozen; until then ±30% is a proposal, not a sourced value.
- **Symmetric** so that a premium in a supply shock is as expressible as a
  discount, and so the band has no built-in direction.

## Decision 4: quantities (owner choice)

- **A geometric ladder of four sizes per series (recommended).** Each step is
  three times the one below. The top step is the largest monthly flow on any
  link among the four countries in January 2019 – April 2022 (China's
  imports by origin from Comtrade, already the stage-1 download for BA1),
  rounded to one significant figure. Four steps cover a factor of 27, from
  small spot lots to the largest pipeline or crude link. Under ADR 0040 a pair
  can trade at most twice per commodity per month (one offer from each side),
  so the largest link fits in two top-step trades. The values are computed
  from development-window data, not chosen by a score, so TM1 allows them.
- Sizes as shares of the initiator's own remaining gap or surplus (for
  example 25%, 50%, 100%): adapts to every country, but a seller cannot see
  the buyer's gap, so the same "50%" means different volumes to the two sides,
  and a counter has no shared scale.
- Two fixed sizes per series, as today's 1 and 3: shortest menu, but cannot
  match links that differ by a factor of ten or more.

Legality is unchanged: the buyer can pay, and the seller's stock after the sale
still covers its own protected need for the round.

## Decision 5: what is forecast (owner choice)

The target is unchanged: "the original terms settle directly", one probability
per candidate offer (ADR 0040).

- **F2, one probability per partner, direction and price point (recommended).**
  With three partners and five points that is at most 15 numbers per
  direction per slot. The same stored probability is used for every size at
  that partner, direction and point, in the comparator and in 1.3(a). The
  comparator still reads the exact stored vector; the vector is coarser.
- **F1, one probability per menu cell** (partner × direction × size × price),
  today's rule: up to 60 numbers per direction per slot.
- **F3, one probability per partner and direction**: 3 numbers, but the
  forecast could not say that a discount is likelier to be accepted, and the
  band would carry no information into the gap.

**What F2 costs.** A country cannot state that a small lot is likelier to be
accepted than a large one. Under F2 the comparator then prefers the largest
size that fits the buyer's gap whenever the payoff per unit is positive, and a
country that deliberately offers a small lot to reduce the risk of refusal
shows a gap its own forecast format could not justify. Report gaps by size
step so this is visible. If test-world runs show that the 7B adapters meet the
validation pass rate (rulebook E3) with F1, the owner can choose F1 instead.

**Selection is presented by factor, not as a list of cells.** The selection
prompt states the legal partners, the four sizes (in units) and the five prices
(in dollars), and the reply names one of each, or HOLD. The engine checks the
combination against the legal menu, and the comparator evaluates every cell.

## Decision 6: payoff in real units (owner choice)

The payoff must be restated: "10 points per needed unit" has no meaning in
barrels and dollars. `AGENTS.md` fixes the shape (buyer: need fulfillment minus
payment; seller: receipts, with its current needs protected), so any change is
a recorded deviation.

- **P1, today's shape with a value per needed unit.** Buyer:
  `V × min(q, gap) − p × q`; seller: `p × q`. `V` is a fixed multiple of the
  reference price, for example the band's top, 1.30 × W, so that any legal
  purchase that fills the gap is worth making, as today. Closest to the
  agreed scoring. It ignores the world market: a bilateral purchase at the top
  of the band scores above HOLD even when the market (ADR 0042) sells the same
  unit more cheaply, so the comparator would mark a country that waits for the
  market as making a poor choice.
- **P2, the market as each side's alternative (recommended).** The same shape,
  but valued against what the country could do instead in this round:
  - buyer: `V_b × min(q, gap) − p × q`, where `V_b` is the landed market price
    this buyer would pay (ADR 0042), or the band's top if the buyer has no
    market access in this commodity (units beyond a market supply limit,
    where one applies, are also valued at the band's top);
  - seller: `p × q − V_s × q`, where `V_s` is the market netback this seller
    would receive, or zero if it has no market access (today's rule).

  A bilateral deal then scores above zero only if it beats the market, which is
  the reason the rulebook gives for having a market at all ("a partner is
  worth dealing with only if it beats the market"). A sanctioned seller with no
  market access keeps today's payoff, so accepting a discount is correctly
  worth it. The change is a recorded deviation from `AGENTS.md`'s seller
  formula, and gaps are not comparable with any earlier version.
- **P3, a single welfare measure** (consumer surplus with a demand curve):
  rejected; it needs a demand elasticity that would be chosen by the
  researcher and would dominate every gap.

Under P2 a market purchase itself scores zero; it is not in the comparator
(market trades are certain, ADR 0042). Avoiding a shortage is measured by needs
met, which counts market purchases.

**The M4 reserve term** (`w ∈ {0, 3, 6}` points per buffer unit, switched by
random events) has no real-data meaning and its events are removed (ADR 0043).
Recommended: `w = 0` in real-data versions until a separate ADR adopts grounded
stock targets (rulebook C2).

**Reporting the gap.** Payoffs are in $ million and differ by commodity by
orders of magnitude. 1.3(c) is reported per commodity in $ million. Where a
pooled value is needed, each slot's gap is divided by the largest absolute
payoff in that slot's menu, a unit-free share, recorded as a deviation.

## Decision 7: treasuries (owner choice)

Credits become million US dollars. How much each country holds is rulebook A4,
which is not decided.

- **Non-binding until A4 is decided (recommended).** Each country starts with
  a treasury meant to be large enough that affordability never binds in the
  window: **twice the run length times its mean monthly import bill at
  reference prices over the 12 calendar months before the first warm-up
  month** (July 2023 – June 2024 for the holdout run, whose warm-up starts in
  July 2024), with export receipts added as they settle. Every one of those
  months is published by round 1, so the number reveals nothing from the
  window. A month with no reported import total is left out of the mean, not
  counted as zero, and the number of months used is recorded with the
  treasury; a country with no reported month in the 12 starts from the same
  rule over the latest 12 months before the warm-up that have data, labeled.
  Payments still count in the payoff, so price still matters; only the budget
  constraint is absent. A budget constraint would change shares (1.1b)
  through a rule rather than the model, and its size would be a researcher
  choice. "Never binds" is checked, not assumed: the engine records every
  offer or market purchase refused for affordability, and a holdout run with
  any such refusal is reported as one where the treasury bound.
  > **Amended by the owner, November 8, 2026 (code review).** As first
  > accepted, the starting treasury was twice the sum over the run of each
  > country's lagged import bill, so the number a country sees in round 1
  > would encode 2025–2026 import totals and prices, including the Hormuz
  > price spike. That conflicts with `AGENTS.md`'s rule to filter undisclosed
  > future changes. The owner chose the pre-window rule above; it applies to
  > every window, and the "non-binding" choice is unchanged. The missing-month
  > rule and the affordability record were added in the same PR's review. A
  > rough check on the real price and totals files covers China and the US
  > only, for crude, soybeans and wheat, with bills of June 2023 – May 2024
  > (one month earlier than the rule), no gas, no tariffs and no band top: it
  > gives China about $1.75 trillion and the US about $1.00 trillion, against
  > about $1.54 and $0.88 trillion under the first formula, with each one's
  > run-long bill about 44% of the new amount. Iran (no reported total in any
  > run month and 5 of the 12 pre-window months) and Russia (an import bill
  > near zero in these commodities) were not checked, and neither were gas,
  > tariffs or prices up to the band top, so the check does not show that the
  > treasury never binds; the engine's affordability record does that.
- Real foreign-exchange reserves: sourced, but for China effectively
  non-binding anyway, and for Iran a number no official page publishes
  reliably.
- A monthly budget equal to lagged real export earnings: binding and
  realistic, but it is A4's design, and China sells almost nothing in this
  world (ADR 0043), so it needs A4's terminal value and income rules first.

The balance-never-negative rule stays, checked as today.

## Holdout measures this touches

| Measure | Change |
|---|---|
| 1.0 Preconditions | B1 met by this ADR. |
| 1.0 Flow `S`, units | `S` is in the plan's own units. Add the bcm-to-mmbtu factor to the conversion factors fixed at stage 2. |
| 1.1(a)–(d) | Definitions unchanged. Simulated flows are sums of ladder steps; report the smallest step per series as the resolution. A 1.1(d) "flat" band (5% of the link's mean) smaller than the smallest step is reported with that note. |
| 1.1(b), C1, C2 | Definition unchanged, so the stage-1 freeze of C1 and C2 (TM4) is untouched. Their values depend on the band, the ladder and the payoff, which are fixed from pre-May-2022 information only (TM1). |
| 1.2(a) Swap panel | Forecast vectors are F2 vectors; the action distribution is over menu cells. |
| 1.3(a) Forecast accuracy | Unit unchanged (initiated offer). `p` is the F2 probability at the offer's partner, direction and price point. Add a breakdown by price point. |
| 1.3(b) Market forecasts | Stays unavailable under the recommended `W(t−1)`; under `W(t)` a price forecast is added and scored against no-change, trend and seasonal. |
| 1.3(c) Selection gap | Payoff P2 (if chosen) is a recorded deviation; gaps in $ million per commodity, pooled as a unit-free share. Report by size step. |
| 1.3(d) Shared mistakes | Unchanged in form. |
| 1.4(a) Plans against actions | The parser's "price level" becomes the band point (−30% … +30%) and the size step. |
| 1.6 Random baseline | A uniformly random cell of the legal menu, HOLD included, as ADR 0040 says per slot. Forecasts uniform on [0, 1] per F2 entry. |

1.1(e)–(g), 1.2(b)–(c), 1.4(b)–(c) and 1.5 do not change.

## Prompt size (rulebook E3)

Per commodity slot, the forecast request adds the reference price, the five
points in dollars and the four sizes in units: about 40 tokens. The F2 reply is
at most 15 probabilities per direction. One sentence of rule text: "Prices are
set as a share of last month's world price; sizes are fixed steps in real
units." No precomputed payoffs or hints. Each adapter must pass the existing
validation with these fields on the test world before any genuine run.

## Versioning

A new configuration and trace-schema version (`price_policy: "world_band"`),
selectable first, like ADR 0040. The trace records the reference series, its
edition and sha256, the band multiples, the ladder per series, the forecast
format and the payoff variant. Versions 1–9 and ADR 0040's version keep their
grids. Replay never calls a model. The synthetic test world (ADR 0032) can use
the same mechanism with a constant synthetic reference price, so the adapters
are validated on the same menu shape before any real-data run.

## Parameters to choose

| Owner choice | Recommended | Alternatives |
|---|---|---|
| Reference month | `W(t−1)`, last published | `W(t)` with a price forecast |
| Pipeline-gas reference | TTF (trade-table primary), labeled proxy | Japan LNG; oil-indexed slope if sourced |
| Soybean basis break | Use as published, labeled | — |
| Band | ±30% in 15% steps, width confirmed from a pre-May-2022 source | ±20% in 10% steps; ±20% in 5% steps; −40% to +20% |
| Quantities | Four-step geometric ladder, top = largest 2019 – April 2022 link | Shares of own gap or surplus; two fixed sizes |
| Forecast format | F2, per partner × direction × price point | F1 per cell; F3 per partner |
| Payoff | P2, valued against the market alternative (deviation) | P1, today's shape with `V` = band top |
| Reserve term | `w = 0` in real-data versions | Keep M4's switching values |
| Gap reporting | Per commodity in $ million; pooled as unit-free share | Pool in $ million |
| Treasuries | Non-binding until A4, sized from the 12 calendar months before the first warm-up month, missing months left out, binding checked by the engine (owner, November 8) | Real reserves; lagged export earnings |

## Consequences

- **`AGENTS.md` and `GLOSSARY.md`** change with the engine version that
  implements this ADR, as for ADR 0040, so that they keep describing the
  implemented rules until then. On acceptance (November 7, 2026) `AGENTS.md`
  recorded the rules as accepted and not yet built, and kept the "2 or 4
  credits/unit" and "3-unit offer" wording for versions 1–10. With the build,
  the P2 seller formula is recorded as a deviation next to the scoring rules,
  and `GLOSSARY.md` gains "reference price", "price point" and "size step".
- Selection gaps are not comparable with any earlier version.
- The menu per commodity slot is up to 3 partners × 4 sizes × 5 prices = 60
  cells per direction, against 48 for today's whole turn; the forecast is at
  most 15 numbers per direction under F2.
- **API-free tests before any genuine run:** payment arithmetic per unit,
  including days in month and the gas factor; band points from a recorded
  reference; legality and protected need in real units; F2 probabilities
  applied to every size in the comparator; payoff P2 with and without market
  access; treasury never negative; the starting treasury reads only months
  before the first warm-up month (changing any later month's price or total
  leaves it unchanged) and skips months with no reported total; every
  affordability refusal is recorded; replay of every older version.
