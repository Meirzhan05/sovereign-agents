# More than one action per round

**Date:** November 3, 2026; revised November 4 after an independent review of
PR #52. **Status:** Accepted (owner decision, November 5, 2026): Option 2b
with every recommended value in [Parameters to choose](#parameters-to-choose),
including that 2b meets holdout plan 1.0's precondition. The new-run default
stays open, as the table says: the owner decides it after test-world runs.
**Implemented November 5, 2026** as configuration and trace-schema version 10
(`M4PhasesEpisodeConfig`, `action_policy: "commodity_phases"`, prompt
`m4-phases-2026-11-05`), selectable and not the default; see
[Implementation](#implementation) and `STATUS.md`. The documents listed under
[Consequences](#consequences) (`AGENTS.md`, `GLOSSARY.md`, ADRs 0004, 0005 and
0032) now describe version 10 next to the earlier rules. Proposal B4 in the
[world rulebook](../reports/Sovereign_Agents_World_Rules.html). The owner's
Milestone 6 roadmap (a claude.ai artifact, not a repository file) lists it as
"Write an ADR for more than one action per round, then build it". Numbered 0040
because 0035–0039 are taken on unmerged branches.

Every choice this ADR cannot make for the owner is marked **Owner choice**, with
a recommendation. The full list is in [Parameters to choose](#parameters-to-choose).

## Context

Today each country has one primary turn per round (`EpisodeController._run_round`).
In it the country forecasts every legal trade, then in a separate request picks
one action: one trade offer, HOLD or one investment. The partner responds, may
counter once, and the engine settles before the next country's turn. Responses
to incoming offers do not use up a turn. The order is a seeded shuffle rotated by
one position each round. `AGENTS.md` fixes this: "Each country initiates at most
one 3-unit offer per round".

Three things make this rule too narrow for Milestone 6:

- **A round is one real month (ADR 0031)** with four commodities (crude oil,
  pipeline gas and LNG, soybeans, wheat). In a real month China buys crude from
  Russia and Iran, gas from Russia, and soybeans from the United States. Under
  one offer per round a country can start trade on only one link per month.
- **The holdout measures depend on it.** `docs/research/holdout-plan.md`
  Section 1.0, "Preconditions", says direction and share agreement (1.1a, 1.1b)
  would be "capped by the rule, not by the model", and makes the realism
  measures conditional on this ADR. Measure 1.1(b) is justified because "the
  model decides the split" of imports among sources.
- **The synthetic world shows the cost (rulebook Part 2).** A country short of
  both goods can fix only one, and investing means giving up that round's trade.
  In run `355e5116`, 1 of 48 turns was an investment.

## What stays fixed

These rules from `AGENTS.md` and accepted ADRs apply to every option below.

- The engine owns the world. Countries choose among legal actions only.
- Forecasting and selection are separate requests. Every forecast is committed
  before the partner is asked. The numerical comparator reuses the exact stored
  forecast vector and is a same-state calculation, not an observed alternative.
- Settlement is atomic. Rejected trades move nothing. Credits and goods are
  conserved, production, consumption and discards are explicit sources and
  sinks, and no balance goes negative.
- Each request gets a fresh, allowlisted observation: own state, public rules
  and the country's own interactions only.
- Rotating turn order. Old recordings replay and resume under their own
  version. Replay never calls a model.

## Options

### Option 1: K general slots per round

Each country gets K primary slots per round (rulebook B4 suggests K = 2). Each
slot is today's turn unchanged: forecast every legal trade, pick one action
(trade, HOLD or investment), negotiate, settle. Slots run slot-major in the
rotating order, so every country's first slot comes before anyone's second.

- **For:** the smallest engine change, and the only option that keeps today's
  selection-gap scope. One forecast vector covers every commodity, so the gap
  still evaluates how a country splits its effort across commodities.
- **Against:** K is arbitrary and does not follow the commodities. With five
  traded series and K = 2, a country still starts trade on at most two of them.
  Each forecast request lists every commodity, partner, direction and grid
  cell, so it gets longer as B1 adds real units and price bands. That is what
  rulebook E3 warns against for a 7B model. Investment still competes with
  trade for a slot.

### Option 2: commodity phases

A round is a sequence of **commodity phases**, one per traded series, followed
by a **domestic phase** where the rules version has investment. In a commodity
slot the country forecasts and chooses only among that commodity's trades and
HOLD. In the domestic slot it chooses among its affordable investments and HOLD.
Each slot keeps today's turn structure: forecast, commit, select, negotiate,
settle. Option 2 has two variants, which differ in how many offers a country
may start in one commodity:

- **2a, one slot per commodity.** Each country gets exactly one slot in each
  commodity phase, so it starts at most one offer per commodity per month. A
  second source has to come from a partner's offer or from the world market.
- **2b, offer until HOLD (recommended).** Within a phase, countries take slots
  in passes, in the phase's turn order. A country that makes an offer gets
  another slot in the next pass. A country that chooses HOLD is done with that
  commodity for the round. A country may start at most one offer per partner
  per commodity per round, so a phase has at most three passes. Cost follows
  demand: a country that needs nothing more holds once and stops.

- **For:** the country chooses where to trade in every commodity every month,
  and under 2b it can source from all three partners itself. Each forecast
  request covers one commodity, so it stays short. Investment no longer
  competes with trade. Every rule in "What stays fixed" holds slot by slot.
- **Against:** more requests per round than today (see Cost). The selection gap
  covers one commodity at a time, which is a change to agreed scoring (see
  [the comparator](#forecasting-selection-and-the-comparator)).

### Option 3: one plan per round

One forecast request per country per round covers every candidate. One
selection request then picks a set of up to K offers, which the engine sends
and settles one at a time.

- **For:** the fewest forecast and selection requests (four of each per round).
- **Against: the comparator cannot score a set with the stored vector.** A
  buyer's payoff for a unit depends on whether its other offers settle, because
  the value of a unit falls once the gap is filled. The expected payoff of a
  set therefore needs joint settlement probabilities, and the stored vector
  holds only marginal ones. Assuming independence would add a researcher
  assumption to every selection gap. Executing the plan one offer at a time
  avoids collisions between accepted offers, but the comparator problem
  remains. Rejected.

Keeping one action per round is not listed as an option: it fails the holdout
plan's precondition.

## Recommendation: Option 2b

### Actions per round

| Action | Per country per round | Uses a slot |
|---|---|---|
| Initiate a bilateral trade offer in commodity `k` | at most 1 per partner, so at most 3 per commodity | a `k` slot |
| HOLD in commodity `k` | ends the country's `k` phase | a `k` slot |
| Investment (rules versions that have it) | at most 1 | the domestic slot |
| Respond to an incoming offer (ACCEPT, REJECT, COUNTER) | any number; at most 1 per partner per commodity | no |
| Final answer to a counter | one per countered offer | no |
| World-market order (B2) | decided by the B2 ADR | decided by the B2 ADR |

A country can start at most `3m` offers per round, where `m` is the number of
traded series: 2 in the synthetic world, 5 in the real-data world if pipeline
gas and LNG trade separately, as the holdout plan scores them.

### Does this meet the holdout precondition? (owner choice)

Plan 1.0 needs the model, not the rule, to decide the import split. Whether a
rule meets that is the owner's call, not this ADR's. What each choice leaves:

- **Under 2b:** an importer can choose all three bilateral sources itself. The
  split it gets still depends on:
  - partners accepting;
  - the quantity grid (B1);
  - turn order, which decides who reaches a seller's surplus first;
  - the world market's design (B2).
- **Under 2a:** an importer chooses only one bilateral source per commodity per
  month. Every further source depends on exporters starting offers and on turn
  order. That is a rule cap on 1.1(b), smaller than today's but still a cap.
- **Under Option 1:** at most K links per month across all commodities. With
  K = 2 and five series, the cap stays close to today's.

**Recommendation:** treat 2b as meeting the precondition, with the remaining
dependencies above stated in the plan next to 1.1(b), and add the reachability
diagnostic in the measures table below. 2a does not meet it.

### Round order

1. Round start as today: scenario events, investment maturity, production.
   Under real data, re-anchoring (holdout plan 1.6) happens here, before the
   first phase.
2. One commodity phase per traded series, in the round's phase order (see turn
   order below). Inside a phase, slots run in passes until every country has
   held or used its three partners.
3. Each slot is today's turn restricted to one commodity: build the legal menu
   from the current state, forecast, commit, select, negotiate, settle, record.
   One slot finishes, including any counter and final answer, before the next
   slot starts.
4. Domestic phase: one slot per country, same turn order. No forecast and no
   comparator (ADR 0004 already exempts investment from the selection gap).
5. **World-market step: position not set here.** Where market orders go is
   for the B2 ADR, because it decides how much countries buy from the market,
   and 1.1(b) scores that share. The two candidates are after the commodity
   phases, before consumption, or inside each commodity phase. If market
   orders come after the phases, every market purchase is a residual after
   bilateral trade. If they come inside the phases, the market competes with
   partners in each slot.
6. Consumption, shortages, storage discards (ADR 0033), round-end notebook
   revision, as today.

### Turn order (owner choice)

Two orders matter: which commodity goes first, and which country moves first
within a phase.

**Phase order.** Commodities interact through credits. A fixed phase order
gives the first commodity first claim on a country's credits every month, and
the myopic payoff never charges for that. Options:

- **rotated by one position each round, from a seeded base order
  (recommended);**
- fixed and recorded in the configuration, which is easier to read but biased
  whenever credits bind (A4, real treasuries).

**Country order within a phase.** Options, using a global phase counter
`g = (r − 1) · m + p` for phase `p` of round `r`:

- **A balanced cycle (recommended).** Cycle through the four rotations of the
  seeded base order, then the four rotations of its reverse: eight orders, then
  repeat. Over each eight phases, every country moves first twice and every
  pair of countries precedes each other equally often. With two series, 12
  rounds are exactly three cycles. It stays deterministic, rotating and seeded.
- **Today's rotation, extended:** offset `(r − 1 + p) mod 4` on one cyclic
  order. Pairwise precedence never balances: countries next to each other in
  the cycle precede each other 75/25, and only countries two places apart are
  balanced. With five phases, phases 0 and 4 share their first mover every
  round. Not recommended.
- **An independent seeded shuffle per phase.** Balanced only in expectation,
  and it departs further from `AGENTS.md`'s "rotating turn order".

With five phases and four countries, some country moves first twice in a
round under any rule.

### Slots with only HOLD are skipped

A commodity slot with no legal trade, or a domestic slot with no affordable
investment, offers only HOLD. That is no choice, and it would add a trivially
zero gap to 1.3(c). The engine sends no request for such a slot. It records the
slot as `skipped` with its reason (`no_legal_trade` or `no_affordable_investment`)
and treats it as a HOLD. Skipped slots are excluded from gap and forecast
measures and counted in a diagnostic. Today's engine already skips the forecast
in this case (`engine-no-candidates`). The new rule also skips the selection.

### Forecasting, selection and the comparator

- **One forecast request and one selection request per commodity slot.** The
  forecast covers every legal trade in that commodity: partner × direction ×
  quantity × price, or the B1 price points once B1 is adopted. HOLD and
  investments are not forecast.
- **The forecast target is unchanged:** "the original terms settle directly",
  one probability per candidate offer.
- **Comparator per slot.** `selection_reference` runs on that slot's menu,
  payoffs and stored vector, all taken from the state at the start of the slot.
  A trade settled earlier in the round, including one the country accepted as
  a responder, is already in that state. Payoffs are unchanged
  (`m4_rules.conditional_payoff`).

**This changes agreed scoring, and the change is recorded here as a
deviation.** Today the comparator covers every legal trade in both commodities
on one forecast vector (`trade_menu = trade_actions(legal)` in
`EpisodeController._run_turn`, then `selection_reference`). The gap therefore
covers which commodity, which partner and which terms a country chose. Under
Option 2 each gap covers one commodity's partner and terms. No gap evaluates
how the country splits its credits and attention across commodities, or when
it stops. That is a narrower measure, not just a myopic version of today's.

- Gap means are **not comparable with versions 1–9**. Examples are the
  `STATUS.md` figures, 7.64 for `6ef5ea99` and 1.85 for `355e5116`. Reports
  call the new measure the **commodity-slot gap** and never pool it with, or
  compare it to, older gaps.
- **Owner choice:**
  - **(a) accept the narrower gap, plus a descriptive diagnostic of the
    cross-commodity split (recommended).** The diagnostic gives credits spent
    and remaining need per commodity at round end. It is not a decision-quality
    score.
  - **(b) keep today's scope by choosing Option 1.** Only one forecast vector
    covering every commodity can evaluate the split, and only Option 1 has one.
- When this ADR is accepted, `AGENTS.md` records the deviation next to the
  scoring rules.

### Settlement and feasibility

- **One open negotiation at a time.** The world changes only inside the slot
  being negotiated, so the existing checks stay sufficient:
  - the menu is legal at slot start;
  - ACCEPT is legal against the responder's current state;
  - `_settle` rechecks both sides before moving anything.

  No credits or stock are reserved for pending offers, because none are
  pending.
- **Budgets add up within a round.** Affordability and the seller's protected
  need are checked against the balances left after every earlier trade that
  round. Three sales in one round can never take a seller below its need.
- **Conservation tests are extended** to rounds with many trades. They must
  cover several trades in one commodity, one country responding to several
  offers in one phase, and credits used up across commodities. Storage
  discards stay at round end, so a buyer may pass capacity mid-round as ADR
  0033 allows.
- `settlement_error` remains an engine failure that should never happen,
  separate from model failures and from rejected trades.

### Gross flows and round trips (owner choice)

`S(i→j,k,t)` sums executed sales from `i` to `j`. That is a gross directed
flow, like the importer-reported customs series it is compared with. With
several trades per month, two patterns can make a link look active without
real net trade:

- **round trips:** A buys crude from B and sells crude back to B in the same
  month;
- **re-exports:** A buys from B and sells to C.

Either can make a link pass 1.1(a)'s "active in half the months" test on small
volumes. Options:

- **No opposite-direction trade on the same pair, commodity and round
  (recommended).** Once A and B have settled a trade in commodity `k`, neither
  can start one in the other direction with the other that round. Both parties
  know their own bilateral trades, so the filter uses only own information.
  Re-exports stay legal, as they are in reality. The re-exported volume is
  reported per country and month.
- A country is only a buyer or only a seller of each commodity in a round.
  Simpler, but it forbids real re-exports.
- No rule. Report round trips and re-exports as diagnostics only.

### Observation secrecy and history (owner choice)

Under Option 2 a country can have ten or more interactions a month, so the
six-interaction history needs a new scope. Options:

- **The last six interactions in the slot's commodity, plus a compact list of
  the country's own interactions earlier this round in other commodities
  (recommended).** The compact list gives partner, commodity, direction,
  terms and outcome, with no forecast vectors and no messages. A crude slot
  then sees the gas deal it made with the same partner this month. The
  notebook carries anything older.
- The last six in the slot's commodity only. This keeps each request the size
  of today's, but a crude slot cannot see an earlier gas deal with the same
  partner that month. Real negotiators do see such deals, so this costs
  realism.
- The last six overall, today's rule. Ten interactions a month means less than
  one month of the country's own history.

The domestic slot and notebook revisions show the last six overall, as today.
Every option shows only interactions the country took part in. A country never
learns that a partner sold the same crude to someone else, except through that
partner's own response and messages. The secrecy tests gain cases for
interactions in other phases and between other pairs in the same round.

### Notebooks (owner choice)

ADR 0005 revises both participants' notebooks after every completed
interaction. With many interactions a month this becomes a large cost (see the
table below).

| Notebook timing | Effect |
|---|---|
| After each interaction (ADR 0005 unchanged) | Most up to date; 2 requests per trade |
| Once per participant at the end of each commodity phase (recommended) | Later phases still use revised plans; at most 4 per phase |
| Round end only | Cheapest. Plans do not change within a month |

The recommended choice changes ADR 0005's timing, not its content rules. Each
revision still cites only observed evidence IDs, which stay per interaction.

### Interfaces with other proposals

- **B1 (real units, price band):** decides the grid inside a slot. Its "few price
  points" forecast fits a per-commodity slot.
- **B2 (world market):** decides where market orders go and whether they use a
  slot (round step 5). Market trades are certain, so they need no forecast and
  get no gap.
- **B3 (multi-month contracts):** a contract would be one more offer kind in a
  commodity slot. Deliveries at round start do not use a slot.
- **D1 (sanctions and access):** closed pairs leave the slot's menu. A slot left
  with only HOLD is skipped.
- **B5 (deeper negotiation):** multiplies requests per trade. Decide it after
  measuring this ADR's cost.
- **D4 (simultaneous offers):** not adopted. Sequential slots keep "accepted"
  meaning "settled".

## Cost and latency

### Requests per round

Requests per round, all four countries. Measured rows come from the request
counts recorded in `STATUS.md`. Those recordings, and the spending ledger, were
lost when the repository moved on October 30, so nothing here was re-read from
a trace.

Estimated rows use these assumptions:

- **Counter rate:** 56% of offers draw a counter, the rate in run `355e5116`
  (25 of 45).
- **Offer rate `f`, the share of slots that make an offer:**
  - general slot: 94%, as in `355e5116` (45 offers in 48 turns);
  - synthetic commodity slot: 75%;
  - real-data commodity slot: 50%, in every pass under 2b.
- **Passes under 2b:** a country takes `1 + f + f²` slots and makes
  `f + f² + f³` offers per commodity.
- **Investments:** about 0.5 a round in the synthetic world, which adds 0.5
  notebook requests.
- **Option 3:** the same 10 offers a round as 2a on real data.
- **Market:** real-data rows add 4 requests, standing in for B2's step,
  whose form is not decided.

All offer rates come from `gpt-6-luna`. Olmo behaves differently: the untuned
Olmo run `6ef5ea99` invested in 30 of its 48 turns. Under Option 2 investment
no longer competes with trade, so that rate says little about Olmo's offer
rates. Replace every assumption with rates measured on the test world before
choosing.

| Rule | Forecast + select | Responses + final answers | Notebooks | Round end + market | Total |
|---|---|---|---|---|---|
| Today, `355e5116` gpt-6-luna (measured) | — | — | — | — | 25.8 |
| Today, `6ef5ea99` Olmo untuned (measured) | — | — | — | — | 19.0 |
| Today's rule, real data | 8 | 5.9 | 7.5 | 8 | about 30 |
| Option 1, K = 2, real data | 16 | 11.7 | 15 | 8 | about 51 |
| 2a, synthetic (2 series + domestic) | 20 | 9.4 | 12.5 | 4 | about 46 |
| 2b, synthetic (2 series + domestic) | 41 | 21.6 | 28.3 | 4 | about 95 |
| 2a, real data (5 series) | 40 | 15.6 | 20 / 14.2 / 0 | 8 | about 84 / 78 / 64 |
| 2b, real data (5 series) | 70 | 27.3 | 35 / 16.4 / 0 | 8 | about 140 / 122 / 105 |
| Option 3, real data | 8 | 15.6 | 20 | 8 | about 52 |

The three notebook figures are after each interaction, once per phase and
round end only. The per-phase figure is the expected number of distinct
participants per phase at the stated offer rate. A constant offer rate across
passes probably overstates 2b, since a country's need shrinks as it buys.

### Requests per run and for the holdout programme

The holdout plan runs 6 warm-up and 20 test months, 26 rounds. With per-phase
notebooks, one run takes about:

- 2b: 3,200 requests;
- 2a: 2,000 requests;
- today's rule: 780 requests.

**Holdout programme.** Section 1 needs about 76 runs:

- 4 conditions × 5 seeds, free-running and re-anchored (40 runs);
- the pre-cutoff comparison, free-running only (20 runs);
- the 16 adapter-to-seat runs of 1.2(b).

The pending ME5 revision on `claude/milestone3-test-design-37b052` runs the
pre-cutoff comparison in both modes as well, which makes 96 runs. That figure
is conditional on the owner accepting ME5.

The 1.2(a) swap panel replays each slot observation through both stages, with
4 adapters × 10 samples:

- 2b: 910 slot observations, about 72,800 requests;
- 2a: 520 slot observations, about 41,600 requests;
- today's rule: 104 observations, about 8,300 requests.

| Rule | 76 runs + swap panel | 96 runs + swap panel |
|---|---|---|
| Today's rule | about 68,000 | about 83,000 |
| 2a, per-phase notebooks | about 196,000 | about 236,000 |
| 2b, per-phase notebooks | about 313,000 | about 377,000 |

The recommended rule needs about 4.6 times today's requests.

### Paid `gpt-6-luna` runs

15 of the 76 runs, or 20 of the 96, are `gpt-6-luna` and are paid. Each paid
run stays an explicit action the owner starts.

**Superseded November 5, 2026.** The owner dropped `gpt-6-luna` as a holdout
condition (holdout plan 1.5). The run and request totals in this section count
it, so they overstate the programme: without it, 61 of the 76 runs or 76 of
the 96 remain, about 20% fewer requests, and none is paid. Plan ME5 now gives
30 holdout runs (three conditions, two modes, five runs) plus the pre-cutoff
comparison runs.

The price is estimated from the rates configured in `OpenAIAdapter`
(`sovereign_agents/providers.py`, per million tokens):

- input $0.10;
- cached input $0.01;
- cache write $0.125;
- output $0.50.

These rates were checked against OpenAI's documentation during adapter work in
October 2026 and have not been checked again for this ADR.

The estimate assumes at most 10,500 prompt tokens per request (ADR 0031's
recorded maximum), all billed at the cache-write rate, plus 500 output tokens.
That is at most about $0.0016 per request. Real-data prompts may be longer, so
treat this as an order of magnitude.

| Rule | 76 runs | 96 runs |
|---|---|---|
| Today's rule | about 11,700 requests, ≤ $19 | about 15,600 requests, ≤ $25 |
| 2a | about 30,400 requests, ≤ $49 | about 40,600 requests, ≤ $65 |
| 2b | about 47,500 requests, ≤ $76 | about 63,300 requests, ≤ $101 |

### Latency on the Stetson server

Olmo requests have no per-token price, and every dispatch still gets a
zero-cost ledger entry. Within a run, requests are strictly sequential,
because each depends on the state the last one left. Wall time is about
requests × mean seconds per request. `STATUS.md` does not record that mean.

At an illustrative 5 seconds, one 2b run takes about 4.4 hours. Runs with
different seeds or conditions are independent and can share the vLLM server at
once, which batches them. Before choosing, measure the mean on the server from
a test-world run.

## Versioning, replay and resume

- **Its own rules version.** A new configuration and trace-schema version with
  an explicit field, `action_policy: "commodity_phases"`. It takes the next
  free contract number, 10 if nothing else lands first. It is not bundled with
  B1, B2 or D1. The rulebook adds each richer-dealing change "each as its own
  rules version", and bundling would confound their effects in any comparison.
  It is built on whichever world version exists then. The rulebook's order puts
  it after the real-data world is stable, and the holdout plan needs it before
  any scored run. It gets a new prompt key in `versions.M4_PROMPT_KEYS`.
- **The owner decides when it becomes the new-run default.** It is selectable
  first. A test-world run's validation and repair rates are evidence for that
  decision, not an automatic switch.
- **Versions 1–9 do not change.** Their validators keep requiring one turn per
  country per round in the seeded rotation:
  - `EpisodeController._validate_v1_progress` for schema version 1;
  - `m1_trace._turn_rotation` (`m1_trace.py:21`), checked for pending progress
    (`:390`) and completed rounds (`:432`);
  - `m2_trace._order` (`m2_trace.py:45`), checked at `:536–542` and `:594` and
    reused by `m3_trace` (`:346`).

  Reset keeps a recording's own configuration (`AGENTS.md`). No recording is
  migrated.
- **The new version's trace** records each turn with its `phase`, its `pass`
  and a slot ID `round:phase:pass:actor`. Skipped slots are recorded too. The
  snapshot records the slot sequence instead of a four-entry turn order. A new
  validator rebuilds the phase and country orders from the seed and round,
  replays the passes from the recorded choices, and rejects any other sequence.
- **Resume works at slot level** with today's checkpoints: forecast committed,
  choice, response, counter, settled, notebook queue. Operation IDs include the
  slot ID, so Retry repeats only missing work and never settles twice.
- **Comparisons across versions:** `compare_m4_recordings` already treats a
  configuration-version difference as a contract mismatch (ADR 0011).

## Holdout measures that change

The plan says a measure is revised and frozen again if a Milestone 6 ADR changes
something it depends on. If this ADR is accepted, these Section 1 items need
revising. This ADR does not edit the plan. Another session is working on it,
and the revisions belong in the plan once the owner decides.

| Measure | Change |
|---|---|
| 1.0 Preconditions | Owner call (see above). State what remains: partners' acceptance, the grid, turn order and the market. Under 2a, also the one-source-per-commodity cap. |
| 1.0 Simulated flow `S` | Wording: the sum of every executed sale from `i` to `j` in the month, whichever side started it, plus market purchases. Gross and directed, like the customs series. |
| 1.1(a) Direction | State the round-trip rule chosen above. Report re-exported volume next to the agreement table. |
| 1.1(b) Volume share | Definition unchanged. Add a reachability diagnostic: the share of importer-months in which each scored source link received at least one offer. |
| 1.1(c)–(f) | Unchanged. |
| 1.2(a) Swap panel | The observation unit becomes the commodity slot, with domestic slots reported separately and skipped slots excluded. About 9 times as many requests under 2b. |
| 1.3(a) Forecast accuracy | Unit unchanged (initiated offer). Add a per-commodity breakdown. Offers in one month are not independent; intervals use the month blocks of 1.6. |
| 1.3(c) Selection gap | Renamed the commodity-slot gap, a recorded deviation, not comparable with versions 1–9. "Turns" become non-skipped trade slots. Report the mean over slots and the mean of per-country-month means, so a country with more slots does not dominate. Add the cross-commodity diagnostic. |
| 1.3(d) Shared mistakes | The per-round positive-gap indicator becomes the share of a country's trade slots that month with a positive gap. "At least three countries have positive gaps" needs a threshold; proposed: more than half of each country's trade slots. |
| 1.4(a) Plans against actions | A stated action matches if it equals an executed action in the same commodity in the same round (or the next round, for notebook intentions). The parser already extracts the commodity. |
| 1.4(b) Repeatability | First-round agreement is computed per slot. |
| 1.6 Random baseline | A uniformly random legal action per non-skipped slot. Under 2b, HOLD ends the phase as for a model. |
| 1.6 Re-anchored mode | Reset at round start, before the first phase. Unchanged in substance. |

1.1(g), 1.2(b), 1.2(c), 1.3(b) and 1.5 do not change.

## Parameters to choose

| Owner choice | Recommended | Alternatives |
|---|---|---|
| Structure | Option 2b: commodity phases, offer until HOLD, at most one offer per partner per commodity | 2a (one slot per commodity); Option 1 with K = 2; Option 3 (rejected) |
| Whether the rule meets holdout 1.0 | 2b does, with its remaining dependencies stated | Owner judgment |
| Selection-gap scope | Commodity-slot gap, recorded as a deviation, plus a cross-commodity diagnostic | Option 1, which keeps today's scope |
| Phase order | Rotated each round from a seeded base order | Fixed and recorded |
| Country order within a phase | Balanced cycle of the base order's rotations and its reverse's | `(r − 1 + p) mod 4`; independent seeded shuffle per phase |
| Domestic phase position | After the commodity phases | Before them |
| Slots with only HOLD | Skipped, recorded, excluded from measures | Asked anyway |
| Round trips | No opposite-direction trade on the same pair, commodity and round; re-exports reported | Buyer-or-seller per commodity; diagnostics only |
| History | Last six in the slot's commodity plus own same-month interactions in other commodities, compact | Last six in the commodity only; last six overall |
| Notebook timing | Once per participant per commodity phase | After each interaction (ADR 0005); round end only |
| Market step | Left to the B2 ADR | — |
| New-run default | Owner decides after test-world runs | — |

**Amended (owner decision, November 6, 2026): one balanced cycle per
commodity.** The counter `g = (r − 1) · m + p` above balances first movers and
pairwise precedence only with commodities pooled. With two (or four)
commodities each commodity sees only half of the eight cycle orders: with seed
42 over 12 rounds only Russia and China ever move first in food, and some pairs
precede each other 9:3 within one commodity. The owner chose ("Fix them all",
PR #58 review) a counter per commodity that advances by one per round:
`g(r, k) = (r − 1) + ⌊2n · i(k) / m⌋`, where `i(k)` is commodity `k`'s index
in the seeded base phase order. Over every `2n` rounds (8 with four countries)
each commodity's phases see every order once, so in each commodity every
country moves first twice and every pair precedes each other equally often;
pooled over commodities the same holds. The offset keeps commodities apart
within a round. The review's suggested offset `2n · i(k)` is zero modulo the
cycle length and would give every commodity the same order each round.
Recordings made under the first implementation were test runs only.

**Amended (owner decision, November 6, 2026): version 10 trace limit.** About
four times the requests per round do not fit the 25 MB trace limit. Version 10
recordings may reach 320 MB; versions 1-9 keep 25 MB. The arithmetic is in
`STATUS.md`.

## Consequences

- **Documents to update when this ADR is accepted.** Recorded versions keep
  the old rules.
  - `AGENTS.md`: the "at most one 3-unit offer per round" and "Last six actual
    interactions" lines, and the scoring deviation.
  - `GLOSSARY.md`: "Round" and "Primary turn". A round no longer gives each
    country a single primary turn.
  - ADR 0004: "uses the country's primary turn".
  - ADR 0005: the notebook timing, if the recommended timing is chosen.
  - ADR 0032: its rationale that the largest gap must exceed the largest trade
    "because a country initiates at most one trade per round". Under 2b a
    country can fill a large gap itself, so the partner-dependence argument
    weakens, though the gap still exceeds what one offer can carry.
  - The v1 brief's one primary turn per round (Section 3, lines 65 and 89) is
    historical baseline and stays as written. A note should say the new
    version supersedes it.
- Investment stops competing with trade. Investment counts are not comparable
  between versions.
- Requests per run roughly quadruple in the real-data world under 2b. Request
  count, not price, becomes the limit on Olmo runs. For the paid `gpt-6-luna`
  reference the estimate stays under about $100 for the programme, and every
  paid run remains an explicit owner action. (Superseded November 5, 2026:
  `gpt-6-luna` is no longer a holdout condition, so the programme has no paid
  runs.)
- More selection gaps and forecasts per month give larger samples, but they are
  correlated within a month. The plan's month-block intervals already handle
  this.
- The within-run first-four against last-four comparisons keep their
  definitions and pool more slots per window. Their gap component is the
  commodity-slot gap.
- **API-free tests before any genuine run:**
  - phase and country order, including pairwise balance;
  - passes, the per-partner limit and skipped slots;
  - per-slot legality and comparator;
  - the round-trip rule;
  - accounting across many trades per round;
  - secrecy across phases;
  - resume mid-phase and mid-pass without duplicate effects;
  - API-free replay of every older version.

## Implementation

Version 10 is built on the version 9 world (ADRs 0032 and 0033) and changes
nothing else in it. Choices the ADR left to the implementation:

- **Code.** `sovereign_agents/phases.py` holds the pure schedule rules (phase
  and country orders, passes, slot menus, the round-trip rule); the engine
  (`EpisodeController._run_phase_slots`) runs them; `phases_trace.py`
  validates recordings.
- **Country order.** One balanced cycle per commodity (see the amendment under
  [Parameters to choose](#parameters-to-choose); `phases.cycle_position`).
- **Seeds.** The country base order is the configuration seed's shuffle that
  every version rotates. The commodity base order is a shuffle of the commodity
  names in name order, seeded with `"commodity-phases:<seed>"`.
- **Domestic order.** The domestic phase uses today's round rotation of the
  country base order. Investments do not interact, so its order does not
  affect outcomes.
- **Skipped slots** record `skipped: "no_legal_trade"` or
  `"no_affordable_investment"`, a HOLD choice with an engine explanation, no
  forecast and no comparator, and a `slot_skipped` event. A country whose
  remaining partners are all blocked or unaffordable gets a skipped slot; a
  country that has offered to all three partners gets no further slot.
- **Round trips.** The menu filter is applied to the initiator only, using its
  own settled trades with that partner in that commodity that round. Counters
  keep the original direction, so they cannot create a round trip.
- **History.** Commodity slots and their responses show the last six own trade
  interactions in the slot's commodity (investments excluded) and
  `same_round_interactions`: commodity, partner, role, own side, final terms
  and whether it settled. The domestic slot and notebooks show the last six
  overall.
- **Notebooks.** A phase-end trigger `phase-end:<round>:<phase>:<country>` for
  each participant of a completed interaction in that phase, in the phase's
  country order; the domestic phase counts investments. Round-end feedback is
  unchanged.
- **Size.** A version 10 trace may reach 320 MB (`trace.MAX_PHASE_TRACE_BYTES`);
  readers accept that size and then apply each recording's own version limit.
  Checkpoints encode a view of the state instead of two deep copies.
- **Trace.** Each turn adds `slot_id`, `phase`, `phase_index`, `pass` and
  `skipped`; the snapshot adds `slot_sequence` (this round's slot IDs) and
  keeps `turn_order` as the current phase's country order. Version 10 ledger
  reservations carry the slot ID.
- **Validation.** `phases_trace.validate_phases_snapshot` replays the recorded
  model results through the engine with no model access and accepts the
  recording only if the replay reaches exactly the recorded state at one of
  the engine's checkpoints. Preflight refusals and interruptions are replayed
  at their recorded request index. Independent checks then confirm the slot
  schedule, the per-partner limit, the round-trip rule, credit conservation
  and non-negative balances. Versions 1-9 keep their own reconstructing
  validators.
- **Measures.** `measure()` labels the gap scope as the commodity-slot gap
  and adds `phases`: slot counts, skips by reason, the cross-commodity split
  (credits paid and received, units bought and sold, unmet need per round,
  country and commodity) and an upper bound on re-exported units,
  `min(bought, sold)`, which also counts a country selling its own stock.

