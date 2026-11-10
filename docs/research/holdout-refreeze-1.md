# Holdout measures: re-freeze 1

**Date:** November 9, 2026. **Status:** Accepted by the owner, November 9, 2026, with every owner choice
(RF1–RF10) as recommended, option (a) in each case. Every revision it makes in
`holdout-plan.md` is marked *Revised (re-freeze 1, November 9, 2026; ADR …)*
or *Added (…)*. The measures are frozen again from this date.

## Why a re-freeze

Plan 1.0 "Preconditions": if an accepted ADR changes something a measure
depends on, the measure is revised, marked revised and frozen again before any
holdout run. Six such ADRs are now accepted: 0040 (B4, November 5) and
0041–0045 (B1, B2 and D1, C1, event texts, storage; November 7), with the owner's
November 8 decisions (`STATUS.md`). None is built yet. TM4 and TM6 place
re-freezes between stage 1 and the first holdout run and allow any measure
except C1 and C2 to be revised, "following from the text of the engine ADR,
dated with its reason".

**How the revisions were made.** Each change follows the "Holdout measures"
table of the ADR it cites, or the ADR's text. Where an ADR's table was not
specific enough to compute a measure, the gap is listed below as an owner
choice (RF1–RF10) with a recommendation. The plan text uses the
recommendation and says so. No revision cites, or was checked against, a
2025–2026 outcome. The author opened no by-origin trade value for any month
after April 2022. The only facts used are the ADRs, the plan, `STATUS.md`,
`holdout_scoring/` (read only) and today's engine payoff function
(`sovereign_agents/m4_rules.py`), read to check how a stock enters the need
gap. Section 4.2's design leak still applies: the researcher knows what
happened in the test months. That is why C1 and C2 stay frozen at stage 1.

## C1 and C2: unchanged

**No stage-1 definition of C1 or C2 changed.** Every item TM4 and ADR 0038
freeze is as it was at stage 1:
- 1.1(b) as written (the plan adds a note and a diagnostic beside it, outside
  the definition);
- the pool (ME2, ADR 0039's three-source crude split);
- the comparator (BA1, no change for all five series, frozen in
  `tradeflows/comparator.py`);
- the 12-month minimum and the sign condition (SS1);
- the bootstrap and Holm's procedure (SS3, ME1);
- the test months, the scored links and the known-event rule.

So no "revised after stage 1" secondary version of C1 or C2 is needed.

Their **values** depend on rules the ADRs set: the band, the ladder and the
payoff (0041); `τ_k`, the access table and the H1 and H4 limits (0042); the
input series under Option A (0043); storage (0045); and the re-anchored reset
(1.6, owner choice RF1). Each is fixed before any run from data or pages
dated before the test window, and none is chosen by a score. The one
exception is `τ_k`, which may be adjusted after a development-window run on
January 2019 – April 2022 only (TM1). RF1 changes C1's and C2's inputs, not
their definitions. It is reasoned from the rule text alone (below), not from
any outcome.

## Measures touched

| Plan item | Change | ADR | Why |
|---|---|---|---|
| Section 1 note | Re-freeze notice; C1 and C2 unchanged | all | Where the revisions are and what stays |
| 1.0 Units | The engine trades in plan units; crude stocks in kb; payments in $ million; conversion "with the factors fixed at stage 2 (conversion-factors record)", including bcm→mmbtu; the same factors for `R`, the inputs and the baselines | 0041 | ADR 0041 Decision 1; the bcm→mmbtu factor joins the stage-2 factors. The earlier text named a tonne factor for LNG only; it now says "gas", since both gas series reach China's customs data in tonnes. Which factors exist is for the conversion-factors record |
| 1.0 Need | Definition unchanged; estimates and their editions; the input vintage, separate from the scoring vintage; prices `W(t−1)` | 0041, 0043 | ADR 0043 Decisions 2 and 4; ADR 0041 Decision 2 |
| 1.0 Sell amount | New definition | 0043 | ADR 0043 S2 and Option A |
| 1.0 `S` | Every settled bilateral sale, whichever side started it, plus market legs `W→j` and `i→W`; gross, directed; what is not a flow; round trips impossible | 0040, 0042 | Several trades per month; the market is now a node that trades |
| 1.0 Events | Text from `information_month`; rules from `rule_month`; scoring at `t_e` | 0036, 0044 | Aligns 1.0 with the accepted ADR 0036, an edit 7.4 recorded as pending |
| 1.0 Inputs fixed before any holdout run | New list | 0041–0045 | Each ADR adds a fixed input; ADR 0045 says the capacity table joins the stage-2 items |
| 1.0 Diagnostics | New list (skipped slots, re-exports, cross-commodity spending, discards, affordability refusals, reachability) | 0040, 0041, 0043, 0045 | The ADRs require them reported; they are not measures |
| 1.0 Preconditions | Met by rule; what still shapes the split; status | 0040–0043 | The precondition itself |
| 1.1(a) | Round-trip rule; re-exports reported; `W` links from market orders; resolution | 0040, 0041, 0042 | ADR tables |
| 1.1(b) | Note and reachability diagnostic, outside the definition | 0040, 0042, 0043 | ADR 0040 asked for the dependencies to be stated next to 1.1(b) |
| 1.1(c), (d) | Input-dominated links flagged; resolution note in (d) | 0041, 0043 | Under Option A exporters' totals are inputs (RF4) |
| 1.1(e), (f) | "rule-driven", "rule lifted" and "engine-priced" labels; a sensitivity pool without rule-driven and rule-lifted clusters; supply-lag and storage notes | 0042, 0043, 0045 | ADR 0042's table and Consequences (RF5) |
| 1.1(g) | Excluded and kept events stated; tariffs kept, labeled "engine-priced"; rerouting from `W` | 0042 (Nov 8) | ADR 0042 Decision 6 as amended |
| 1.2(a) | Slot unit; F2 vectors; menu-cell distribution; texts as recorded; market diagnostic; sampling floor | 0040–0044 | ADR tables (RF8) |
| 1.3(a) | `p` from F2; market and skipped excluded; breakdowns; month blocks | 0040, 0041, 0042 | ADR tables |
| 1.3(b) | Not applicable under `W(t−1)` | 0041 | ADR 0041 Decision 2 |
| 1.3(c) | Commodity-slot gap (deviation); payoff P2 (deviation); menu; units and pooled share; report lines | 0040–0043 | ADR 0040 and 0041 deviations (RF2) |
| 1.3(d) | Per-month share indicator; months with no slot; threshold | 0040 | ADR 0040's proposal (RF3) |
| 1.4(a) | Parser fields incl. "market", band point and size step; ignores event text; matching; notebook revision; frozen before runs | 0040–0044 | ADR tables (RF6) |
| 1.4(b) | First-round agreement per slot, on identical observations only | 0040 | ADR 0040 (RF7) |
| 1.6 information | Sell amount and prices; the input vintage and the scoring vintage | 0041, 0043 | Keeps "same information" accurate |
| 1.6 Random | Per-slot uniform menu cell or HOLD; F2-uniform forecasts; random market orders; no investment | 0040–0043 | ADR tables (RF9) |
| 1.6 Re-anchored | Reset before the first phase; need unchanged under A; sell-only stock to zero; consumable stock to zero (RF1); market, storage and treasury unchanged | 0040–0043, 0045 | ADR tables; RF1 |
| 2.7 | Engine and 1.1(g) columns checked against ADR 0042 as amended; no change | 0042 | Task scope: confirm only; stage-2 confirmation still due |
| 3.7 | Event-text rules: timing, content, dated versions, template, language, audience, which events, duration, binding rules, researcher-only fields, checks, other windows | 0036, 0044 | ADR 0044's plan edit, pending since November 7 |
| TM2 check 5 | Records the input vintage, the estimated cells and the vintage-difference flags | 0043 | ADR 0043's table (RF10) |
| TM6, 7.4 | Pointers to this re-freeze | — | Cross-references only |

**Not changed:** 1.1(b)'s definition; 1.2(b) and (c); 1.4(c); 1.5; the 1.6
no-change, trend, seasonal, historical-analogy and untuned baselines and the
analog table; 1.6's months-only bootstrap; 1.7; the 2.8 cluster list; and
every Section 7 item other than TM2 check 5 and the two pointers.

## Owner choices the ADRs leave open

Each is needed to compute a revised measure, and none is settled by an ADR's
"Parameters to choose" table. The owner accepted option (a), the recommendation,
for all ten on November 9, 2026.

**RF1. The consumable stock in re-anchored mode (1.6).** *This one changes
C1's and C2's inputs, not their definitions.* ADR 0043's measures table
suggested: "the standard one-month cover applies to the consumable stock".
Under ADR 0043's S2 construction, however, the consumable stock holds only
imported units, and the need is the month's import requirement. Today's
payoff uses `max(0, need − stock)` as the need gap
(`m4_rules.conditional_payoff`), and ADR 0041's P2 keeps a gap term. A
one-month cover therefore makes the gap zero at every round start, every
month. No purchase is worth anything to the comparator, consumption is met
from the cover, and a model that reads its own state has no reason to import.
Re-anchored mode is the one C1 and C2 use, and it could then show China
importing little or nothing. That runs into the open "empty simulated import"
rule (`STATUS.md`, Holdout scoring pipeline), which must be settled before any
C1 or C2 is computed.
- **(a) Reset the consumable stock to zero (recommended).** It matches ADR
  0043's sell-only reset (each month starts with that month's supply only),
  leaves the month's whole lagged need to be imported, and adds no
  parameter.
- (b) The one-month cover, as worded in ADR 0043's table. The problem above
  remains.
- (c) Keep the cover, but outside the gap: the payoff's gap stays the full
  need, and the cover only absorbs a shortfall. It needs an engine rule
  beyond the ADRs and keeps a researcher-set size, one month.

**RF2. The pooled gap's denominator (1.3c).** ADR 0041 divides each slot's gap
by "the largest absolute payoff in that slot's menu" without saying whether
that is the payoff if settled or the expected payoff (probability × payoff).
- **(a) The payoff if settled (recommended).** It does not depend on the
  forecast, so a country cannot shrink its pooled gap by forecasting low
  probabilities. A slot whose menu payoffs are all zero has a gap of zero; its
  share is reported as zero and such slots are counted.
- (b) The expected payoff. With all probabilities near zero, the share is
  undefined or unstable.

**RF3. The 1.3(d) month list.** ADR 0040 proposed, in its measures table and
not its parameter table, "more than half of each country's trade slots".
- **(a) More than half of each of at least three countries' non-skipped trade
  slots have a positive gap (recommended).**
- (b) At least one positive gap in each of three countries. With up to 15
  offers per country a month, almost every month would be listed.

**RF4. Which links are "input-dominated" (1.1c, d).** ADR 0043 asks to "flag
links that carry most of an exporter's total" and names US→W crude, but gives
no rule.
- **(a) Flag a link-month in either case (recommended):**
  - the access table leaves the exporter no other open destination for the
    series (Iran's crude, closed to `W`);
  - the link's real flow over July 2023 – June 2024 was at least half of the
    exporter's sell amount in those months (Comtrade for China's imports by
    origin, EIA for US exports, the input file for the sell amount). Both
    sources are before the test window.

  The flag is reported, never used to remove a link.
- (b) A named list fixed now. It would rest on the author's knowledge, not a
  rule.
- (c) No flag; the ADR's request is then unmet.

**RF5. Rule labels on clusters (1.1e, f).** ADR 0042 labels "rule-driven" the
clusters whose rule it enforces (H1, H4 and H2). It does not mention H3, which
lifts those rules.
- **(a) Recommended:**
  - label H3's clusters "rule lifted": the engine removes a closure or limit
    in their post-window;
  - add one sensitivity pool without the rule-driven and rule-lifted
    clusters. That leaves 9 of the 14 clean clusters; the Hormuz pool keeps 3
    and the other pool all 6;
  - label clusters of engine-priced tariffs "engine-priced" (T6 among the
    clean ones), but keep them in every pool.
- (b) The labels only, with no new pool.
- (c) Label H1, H2 and H4 only, as ADR 0042 lists.

  The ME3, ME4 and ME8 pools are unchanged in every option.

**RF6. Matching stated plans to actions (1.4a).** Under ADR 0040 a country
acts many times a month, as initiator, responder and market buyer.
- **(a) Recommended:**
  - a statement matches if any of the country's own actions in the same
    series and round agrees with every field the statement gives. Those
    actions are its initiated offers, its acceptances and counters, and its
    market orders with a non-zero quantity;
  - for notebook intentions, the next round's actions count, read from the
    round-end revision only;
  - statements are reported by which fields they give.
- (b) Initiated offers only. Then "buy from Russia", followed by accepting
  Russia's offer, counts as a mismatch.
- (c) Require every field. Most statements will omit the size step.

**RF7. First-round agreement (1.4b).** Under ADR 0040 only the first slot of
round 1 is sure to have the same observation across runs, and the seed may
change the order.
- **(a) Agreement over the first-round slots whose observation hashes are
  identical across the runs compared, with the count (recommended).** This is
  the literal reading of "(identical observations)".
- (b) Every first-round slot, labeled. It mixes differences in the decision
  with differences in what the country saw.

**RF8. The swap panel (1.2a).**
- **(a) Recommended:**
  - replay market requests only for a separate diagnostic (the mean absolute
    difference in ordered quantities per series), as ADR 0042's "diagnostic"
    implies;
  - report each adapter's divergence from a second, independent 10-sample
    draw of itself as the sampling floor. With up to 121 choices and 10
    samples, two draws of one adapter already differ.
- (b) No market replay and no floor. The ADR's diagnostic is then not
  computed, and small divergences cannot be read.

**RF9. The random market order (1.6).** ADR 0042: "a uniformly random legal
quantity, zero included".
- **(a) Uniform over all legal orders for the series (buys and sells as signed
  multiples of the smallest size step, and zero), each equally likely
  (recommended).**
- (b) Direction first (buy, sell or nothing, each equally likely), then a
  uniform quantity. It weights zero more heavily.

**RF10. Comparing the input vintage with the scoring vintage (TM2 check 5).**
ADR 0043 asks for the input vintage and the estimated cells to be recorded.
- **(a) Also record, for each official total in both vintages, whether the
  two are equal, differ or are missing, as a flag with no value
  (recommended).** It shows where the simulation's need was based on a total
  later revised, without printing a test-month value, and it runs at stage 3
  when no judgment is left.
- (b) Record only what the ADR names.

## What `holdout_scoring/` would need to follow (list only)

Another session works in that package; nothing here was changed. Where a
revised definition reaches code:

- **`simulated_flows.csv` and the exporter not yet built.** `value` follows
  revised 1.0 `S`:
  - every settled bilateral sale, whichever side started it;
  - market purchases as `W→j` and market sales as `i→W`;
  - no discards, re-anchor adjustments or duties;
  - crude in kb/d as the kb moved in the month divided by its days.

  The README's description of the table ("executed trades plus world-market
  purchases") should name market sales too, since US→W crude is scored.
- **`clusters.csv` and `clusters.py`.**
  - An engine-label column ("rule-driven", "rule lifted", "engine-priced" or
    blank), carried into the result's `labels`.
  - The sensitivity pool without rule-driven and rule-lifted clusters, next
    to ME8's (RF5).
  - The clean-cluster fixture would give 9 for the pool, 3 for Hormuz and 6
    for other.
- **`offers.csv` and `forecasts.py` (BA3).**
  - `forecast` is the F2 probability at the offer's partner, direction and
    price point.
  - Market orders never appear (certain), and skipped slots have no row.
  - Columns for the series, the price point and the size step would support
    1.3(a)'s new breakdowns.
  - `scope` (the commodity slot) is already supported.
- **`confirmatory.py`, `shares.py`, `bootstrap.py`, `baselines.py`.** No
  definition change. RF1 changes the inputs re-anchored runs produce, and
  makes the README's open reading 1 (empty simulated imports) less likely to
  arise if (a) is chosen.
- **Not in the package today**, but needing code that follows the revised
  text: 1.1(a)'s re-export report; 1.1(b)'s reachability diagnostic; 1.1(c)
  and (d)'s input-dominated flag; 1.1(e)'s response statistic; 1.1(g); 1.2(a);
  1.3(a)'s breakdowns; 1.3(c)'s commodity-slot gap and pooled share; 1.3(d);
  1.4(a)'s parser; 1.4(b)'s per-slot agreement; the 1.6 random baseline; the
  1.0 diagnostics; and TM2's check script, including check 5.

## Still open inside the accepted ADRs (sources, not measures)

These are inputs the revised measures name but this re-freeze does not
supply. They are listed in `STATUS.md` ("Open inside the accepted ADRs"):
- the band width's pre-May-2022 source (0041);
- the conversion factors, including bcm→mmbtu (0041), which another session
  is sourcing (the conversion-factors record);
- the source of Russia's crude discount `δ`, and a page published by
  December 2024 supporting Iran's closed crude row (0042);
- the storage figures still to source or recheck (0045).

None of them changes a definition above.

## Acceptance

The owner accepted the re-freeze on November 9, 2026 ("Accept all"): RF1–RF10
as recommended, so the plan text, which already used the recommendations,
needed no change beyond removing "proposed" from its marks. From here:
- the re-freeze is dated and frozen, and `STATUS.md` records it;
- the 2.7 column still waits for its stage-2 confirmation (TM6);
- a later revision would be re-freeze 2, under the same rules.
