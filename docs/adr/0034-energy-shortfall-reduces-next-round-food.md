# Carry an energy shortfall into next round's food production

**Date:** October 24, 2026; revised October 25 for the fine-tuned country models.
**Status:** Not adopted. On October 26, 2026 the owner chose to skip this rule;
version 9 ships without it. Its idea, that simulated decisions should have
physical consequences, moves to the later design, part of the ADR 0031 data
work, of how real-data production responds to the simulation. Proposal A3 in the
[world rulebook](../reports/Sovereign_Agents_World_Rules.html).

A shortage now lowers the needs-met score for that round and has no other
effect; the next round starts the same way. A missed trade therefore costs the
same whether it happens once or repeatedly, and nothing links one country's
shortage to its partners. In real economies energy is an input to food
production: diesel runs farm machinery and natural gas is the feedstock for
nitrogen fertilizer.

Couple the two resources in one direction, in the synthetic world only. An
energy shortfall in round *r* reduces the same country's food production in
round *r*+1. The reduction lasts one round and is capped.

## Scope after ADRs 0030 and 0031

This rule applies only to the interim synthetic fixture of ADR 0032. In the
real-data world, each month's production comes from data, which already reflects
whatever energy shortages happened, so a coupling rule would count them twice.
The real link also follows the growing season (fertilizer applied months before
harvest), not the month-to-month timing of this rule. Modeling it with real data
would need its own decision and calibration.

Because the synthetic world now mainly serves to validate adapters and to
compare tuned with base models (ADR 0032), this rule is optional. It is worth
adding if those runs show that shortages carry no weight in the countries'
reasoning; otherwise it can be skipped.

## Mechanism

1. At round end the engine records the energy shortfall *k* (need minus
   consumption), as it does now.
2. At the start of round *r*+1, after scenario events and investment maturity and
   before production, food production for that round is
   `max(0, food production − min(ceil(k / 2), 2))`.
3. The reduction applies to that round's production only. It does not change
   underlying production, investment gains or anything scenario events refer to.
   It is recorded once, as a `shortage_effect` event with its round, country,
   source shortfall and reduction, and checkpointed like other round-start
   effects so a resume never applies it twice.
4. The affected country sees the reduction as one line in its round-end
   feedback. Other countries see only its effect on trade, as with other private
   conditions.
5. Shortage effects are consequences of play, not scenario events. They do not
   count toward the one-to-three event limit or the event-window comparisons.

## Parameters to choose

| Parameter | Recommended | Alternatives |
|---|---|---|
| Adopt at all | Only if adapter runs show shortages carry no weight | Adopt with ADRs 0032–0033 |
| Direction | Energy shortfall → food production | Both directions; food → energy has no clear real basis |
| Size | `ceil(k / 2)` food per *k* energy short | `k` (strong), `floor(k / 2)` (ignores 1-unit shortfalls) |
| Cap per country per round | 2 units | 1, 3, none |
| Duration | Next round only | Two rounds, or until repaid (compounds) |

`ceil` makes every energy shortfall have some effect. The cap and the one-round
duration prevent a spiral: an effect never feeds back into energy, so it cannot
grow on itself.

Under the recommended Option 1 fixture of ADR 0032, the world has 2 surplus
energy, so supply alone never forces an energy shortfall. The trading rules
can: China needs at least two trades to fill its 5-unit gap, and each country
initiates only one offer a round. Only China is an energy importer; the United
States produces exactly its need and cannot sell below it. Without a production
shock, the rule can therefore affect only China, after poor trading or when the
trading rules leave too few offers, costing the world at most 2 food a round. That loss falls on a world
already 2 food short, which makes China's energy dealings matter to Iran, the
other food importer.

## Payoff

The immediate payoff formula does not change. A unit of energy that prevents a
shortfall also protects up to half a unit of next round's food, but what that
food is worth depends on next round's stock, needs and prices, which are not
known when the choice is made. Adding a guessed value would give the selection
gap an undeclared horizon (the same reason ADR 0004 keeps investment out of it).
State plainly in reports that the selection gap measures the current round only,
and that under this rule it can understate the value of buying energy.

## Options considered

- **Shortfall penalty in the score only.** Changes how outcomes are graded, not
  what happens in the world, so behavior has nothing to respond to. Rejected.
- **Backlog** (unmet need added to next round's need). Real energy demand is not
  deferred: gas not burned last month is not burned later. Needs can grow
  without limit. Rejected.
- **Emergency import at a penalty price.** Realistic, but it is the world market
  of ADR 0031 (proposal B2) and belongs there.
- **A stability index** that rises with shortages and triggers penalties. Adds a
  hidden state with no measured counterpart. Rejected.

## Consequences

- One country's refusal to sell energy can reduce another country's food
  supply a round later, which links partners' decisions across rounds.
- New outcome measure: food production lost to shortage effects, per country and
  round.
- If adopted, ships with ADRs 0032 and 0033 as configuration version 9.
