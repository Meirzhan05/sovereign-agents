# Limit stored stock with a per-country storage capacity

**Date:** October 24, 2026; revised October 25 for the fine-tuned country models
and the ADR 0031 commodities. **Status:** Accepted by the owner on October 26, 2026, with the recommended
parameters. Proposal A2 in the [world rulebook](../reports/Sovereign_Agents_World_Rules.html).
Implemented on October 26, 2026 as configuration version 9 (selectable, not
the new-run default); see `STATUS.md`.

Stock carries from round to round with no cost, no loss and no limit. In genuine
run `355e5116`, Russia ended with 24 unsold energy, the United States with 21
food and Iran with 13 energy, while partners went short. Free storage lets a
seller wait indefinitely for a better price. Real storage is limited: oil tanks,
gas storage sites and grain silos all have capacity, and governments size
strategic stocks in days of use.

Add a storage capacity for each country and commodity. At round end, after
consumption, any stock above capacity is discarded. Unlike ADRs 0032 and 0034,
this rule carries over to the real-data world of ADR 0031; only the capacity
values change.

## Mechanism

1. Round end, after consumption and shortage recording:
   `discarded = max(0, stock − capacity)`; `stock = stock − discarded`.
2. Discarding is an explicit sink, recorded in the round outcome as `discarded`
   per commodity, next to `consumed` and `shortfall`. For every country and
   commodity: opening stock + production − consumption − discarded ± traded =
   closing stock. The conservation tests count it the way they count consumption.
3. Stock may exceed capacity during the round. A trade that pushes a buyer above
   capacity stays legal; the excess is discarded at round end.
4. The public rules state the capacity rule. Each country's own state shows one
   new number per commodity, its capacity, and round-end feedback reports its own
   discarded units. Other countries can estimate a partner's capacity from the
   public profiles.

The immediate payoff formula does not change. A seller's payoff is already the
payment, and a held unit has no value in it beyond the M4 reserve buffer, so
units that would be discarded were already worth nothing. The selection gap
stays comparable with M4.

## Capacity values

**Synthetic fixture (ADR 0032):** `capacity = 3 × current need` for each
resource. Three times need is about 90 days of use when a round is one month.
This is a days-of-use rule, not the IEA's obligation, which requires importing
members to hold oil stocks equal to 90 days of net imports (for China under
Option 1, 15 units rather than 24). It
always covers the M4 reserve buffer, since `3 × need ≥ need + 2` whenever need
is at least 1. Under the recommended Option 1 fixture, capacities are China 24
food and 24 energy, the United States 12 food and 15 energy, Russia 12 food and
12 energy, and Iran 15 food and 9 energy.

**Real data (ADR 0031):** set a capacity per country and commodity from
published storage figures where they exist, such as working gas storage
capacity, strategic petroleum reserves and government grain stocks, and
otherwise from days of consumption. Storage differs a lot by commodity:
pipeline gas has the least room relative to use, crude oil and grain much more.
Each value needs a source in the data catalog. Choosing them is part of the
ADR 0031 data work.

## Parameters to choose

| Parameter | Recommended | Alternatives |
|---|---|---|
| Synthetic multiplier | 3 × current need | 2× (tight), 4× (loose), off |
| Need used | Need at round end | Starting need (ignores events) |
| Real-data capacity | Published storage per country and commodity | One multiplier for every commodity |
| When applied | Round end, after consumption | Continuous (blocks trades; rejected) |

In run `355e5116` (old fixture, `gpt-6-luna`), the 3× capacity would first have
bound for Iran's energy in round 4, Russia's energy in round 8 and the United
States' food in round 9. This is accounting only; countries would have behaved
differently under the rule, and the fine-tuned models may behave differently
again.

## Fine-tuned models

The rule adds one number per commodity to each country's own state and one
outcome to its round-end feedback. Keep the observation at that: the rule text
and the country's own capacity, without a precomputed "units at risk" figure or
a running explanation. The 7B models have less room to reason over extra fields
than `gpt-6-luna`, and ADR 0030 notes that fine-tuning can weaken JSON
compliance. Each adapter must pass the existing output validation with these
fields before a genuine run.

Capacity in real units is information the country documents discuss (storage
fill levels, reserve releases), so a tuned model may reason about it better than
the synthetic integers.

## Options considered

- **Carrying cost in credits** (for example 1 credit per stored unit per round).
  Real storage has fees, but with prices of 2 or 4 the smallest integer fee is
  25–50% of a unit's value each round. Credits also do not yet bind (proposal
  A4), so a fee would have little effect, and it would need a payoff change.
  Revisit with real prices in USD, where fees per barrel or tonne are small and
  measurable.
- **Spoilage** (a fixed share of stock lost each round). A poor fit for oil and
  gas. With integer stocks, `floor(rate × stock)` leaves small stocks untouched
  and `ceil` taxes even a one-unit buffer.
- **Blocking trades above capacity.** Makes legality depend on timing within the
  round and turns a storage limit into a trading restriction. Rejected.

## Consequences

- Extra stock has to be sold or eventually discarded, which gives exporters a
  reason to move it.
- Discarded units are a new outcome measure, reported per country and round.
  They are physical outcomes, separate from preference-dependent utility.
- Needs met is unaffected: consumption happens before discarding.
- Ships with ADR 0032 as configuration version 9 (ADR 0034 is decided
  separately). Older versions keep unlimited storage.
