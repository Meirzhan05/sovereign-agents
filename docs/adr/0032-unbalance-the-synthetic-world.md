# Unbalance the synthetic world's supply and demand

**Date:** October 24, 2026; revised October 25 for the fine-tuned country models.
**Status:** Accepted by the owner on October 26, 2026: Option 1 with the
recommended parameters. Proposal A1 in the
[world rulebook](../reports/Sovereign_Agents_World_Rules.html).
Implemented on October 26, 2026 as configuration version 9 (selectable, not
the new-run default); see `STATUS.md`.

In the current fixture (`DEFAULT_M1_COUNTRIES`), world production equals world
need for both resources: 17 food and 17 energy. The gaps are mirror images, and
each importer is short by exactly 3 units, one maximum-size trade. Any buyer and
seller pairing clears the market, so a partner's behavior has little effect on
outcomes and forecasting it matters little. Genuine run `355e5116` shows the
consequence: every unit of shortage became an idle unit elsewhere (57 units
short, 65 idle at the end).

## Role of this fixture after ADRs 0030 and 0031

The main experiment moves to real monthly data for four commodities (ADR 0031),
where supply and demand are unbalanced by nature. This fixture is the interim
synthetic world. It has two jobs until the real data is ready:

1. check that each fine-tuned Olmo 3 7B adapter produces valid forecasts,
   choices and messages under the existing validation, repair and retry rules;
2. run the comparisons ADR 0030 and ADR 0031 require, fine-tuned models
   against the untuned base model and against the neutral adapter, in a world
   where partners' behavior matters.

Comparing new runs with run `355e5116` is not a goal. Future runs use different
models, so that comparison is already broken.

## Options

**Option 1: real-shaped roles (recommended).** Russia exports grain, China and
Iran import food, China imports energy, and the United States is roughly energy
self-sufficient.

| Country | Food made / need | Food gap | Energy made / need | Energy gap |
|---|---|---|---|---|
| China | 4 / 8 | −4 | 3 / 8 | −5 |
| United States | 8 / 4 | +4 | 5 / 5 | 0 |
| Russia | 6 / 4 | +2 | 9 / 4 | +5 |
| Iran | 1 / 5 | −4 | 5 / 3 | +2 |
| **World** | **19 / 21** | **−2 (10% deficit)** | **22 / 20** | **+2 (10% surplus)** |

**Option 2: current roles, new magnitudes.** Keeps today's roles, in which
Russia imports food and the United States imports energy.

| Country | Food made / need | Food gap | Energy made / need | Energy gap |
|---|---|---|---|---|
| China | 7 / 4 | +3 | 2 / 7 | −5 |
| United States | 8 / 3 | +5 | 4 / 5 | −1 |
| Russia | 3 / 5 | −2 | 7 / 4 | +3 |
| Iran | 1 / 5 | −4 | 4 / 3 | +1 |
| **World** | **19 / 17** | **+2 (12% surplus)** | **17 / 19** | **−2 (11% deficit)** |

Option 1 is recommended because each country model is trained on that
country's real documents. A Russia model has learned that Russia exports grain;
placing it in a world where Russia imports food mixes two causes of odd
behavior, poor reasoning and a world that contradicts what the model learned.
The ADR 0030 base-versus-tuned comparison is only clean if the world agrees with
the training documents on the basic roles.

Option 1 also leaves China short of both goods, which gives it a harder
starting position than the others. That is also true of the real China. It
also leaves China with nothing to export, so it earns no credits, and covering
4 food and 5 energy costs 18 to 36 credits a round. 150 credits would run out
between rounds 5 and 9. The owner decided on October 26, 2026 to raise China's
starting credits in the version 9 world so that it can import through all 12
rounds: about 450, enough for 9 units a round at the high price of 4 for 12
rounds (432). The exact value is set in the version 9 configuration.

## Parameters to choose

| Parameter | Recommended | Alternatives |
|---|---|---|
| Fixture | Option 1 | Option 2 |
| World imbalance per resource | ±2 units (about 10%) | ±1 (5%, weak), ±3 (15%, harsh) |
| Largest single gap | 5, larger than the largest trade (3) | 4 |
| Starting stock and credits | Stock 0; China about 450, others unchanged (150/100/100) | Change with A4 |
| Synthetic-data notice in observations | Reword | Keep |

The largest gap must exceed the largest trade quantity, so at least one country
needs two trades per round. Because a country initiates at most one trade per
round, the second must come from a partner's offer. That makes the partner's
behavior consequential.

**Version 10 note (ADR 0040, November 5, 2026).** This argument holds for
versions 1-9. In configuration version 10 a country may start one offer per
partner per commodity each round, so it can fill a large gap itself and the
partner-dependence argument weakens. The gap still exceeds what one offer can
carry, and the version 10 fixture is this one unchanged.

Observations currently say "Country names are case-study labels, not
calibrated government models." ADR 0030 makes the countries country-specific
models. Reword the notice to say that the quantities are simplified synthetic
values while the countries are real, so the model is not told to ignore what it
learned.

## Fine-tuned models

- Every country, tuned and base, plays the same fixture, turn order and event
  schedule, so the two runs differ only in the models.
- This ADR adds no observation fields. The new needs are ordinary numbers in
  fields the models already see.
- Each adapter must pass the existing output validation on this fixture before
  any genuine run is counted, as ADR 0030 requires.

## Consequences

- With a world deficit, some shortage is unavoidable whatever the countries do.
  Report an **upper bound on needs met** for each resource next to needs met:
  `min(1, (world production + world opening stock) / world need)` per round.
  It counts only supply. It ignores the one offer each country initiates per
  round, the 1-or-3-unit quantities and the rule that a seller keeps its own
  need, so it is usually not reachable: in round 1, at most about 8 of the 13
  import units needed can be traded. A gap to the bound is therefore not all
  decision error (owner decision, October 26, 2026, which relabels the earlier
  "attainable needs met").
- Public profiles already show every country's production and needs, so each
  country can compute the world imbalance. Keep that; real aggregate statistics
  are public too.
- In Option 1, only China is short of energy. Russia can sell up to 5 and Iran
  2 from fresh production, so world supply covers China's energy need. Its
  energy shortages come from the trading rules and the countries' choices, not
  from supply: filling 5 units takes at least two trades, out of at most four
  in the world each round, and food imports need the others.
  The food deficit falls on China and Iran, which compete for American and
  Russian grain.
- Stable and Changing runs keep matched starting conditions and turn order, as
  the M4 design requires. Changing events are drawn against the new values, and
  the existing validity rules (production at least 0, need at least 1) apply.

## Versioning

Ship ADRs 0032 and 0033 together as configuration version 9 under a new rules
identifier, so the changes are tested and recorded as one world. ADR 0034 was
not adopted (October 26), so version 9 ships without it.
Versions 2–8 and their recordings keep their rules and replay unchanged. Whether
version 9 becomes the new-run default is a separate owner decision; `AGENTS.md`
currently fixes new runs to version 8. This fixture becomes a legacy test
fixture once the ADR 0031 data replaces it for genuine experiments.
