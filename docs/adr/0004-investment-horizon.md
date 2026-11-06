# Separate domestic investment from the immediate trade diagnostic

**Date:** October 11, 2026. **Status:** Adopted overnight provisional decision,
available for owner review. Applies to M2 and inherited M3 investment rules.

The broader roadmap includes countries spending simulation credits on future
food or energy production. The established numerical reference evaluates
immediate trade payoff using the exact stored execution forecasts. Subtracting
an investment's cost in that same action table would make a future-benefit
decision lose to HOLD by construction. Assigning all extra future units a
need-fulfillment payoff would instead assume consumption and trade outcomes
that the engine has not observed.

Adopt two legal domestic actions, investing in food or energy. Each uses the
country's primary turn, costs 12 credits and adds one unit of that resource's
production per round after two rounds. A round-r purchase matures at the start
of r+2 before production. Multiple projects can accumulate across primary turns.
The cost is an explicit simulation-credit sink; maturity and extra production
are explicit engine-owned effects. They remain atomic and resumable.

Expose the maturity round and max(0, episode end minus maturity plus one)
productive rounds as deterministic finite-horizon facts. Affordable late
projects remain legal; beyond-horizon projects have no refund, salvage or
invented post-episode output. Production potential is not measured consumption
or guaranteed benefit. The models may reasonably pursue different policies;
the application records what they choose.

Forecast only legal trades. Keep the immediate same-vector trade/HOLD reference
for trade/HOLD choices. If the model selects investment, label it a
finite-horizon domestic decision and make its immediate trade selection gap
unavailable. A displayed best trade stays a scoped same-state reference. Do not
compare immediate trade payoff with future investment potential as if they
shared a welfare horizon. This explicitly extends the primary-choice objective
without claiming the existing trade diagnostic evaluates optimal development.

Preserve initial profiles as public information and expose each country's own
current capacity/projects only in fresh allowlisted observations. The researcher
may inspect the full development state. M2 is a distinct versioned recording;
legacy evidence retains its original constant-production and conserved-credit
rules. M2 accounting reconstructs initial credits less investment costs and
capacity plus matured projects, rather than weakening legacy validation.

**Version 10 note (ADR 0040, November 5, 2026).** In configuration version 10
an investment no longer uses the primary turn: it is chosen in the domestic
slot, one per country after the round's commodity phases, so it no longer
competes with trade. The domestic slot has no forecast and no selection gap;
a country that cannot afford a project has its slot skipped. Versions 2-9 and
their recordings keep the rule above. Investment counts are not comparable
between version 10 and earlier versions.

The trade-off is a narrower numerical diagnosis: investment decisions receive
no official selection-gap score. That limitation is preferable to a number with
an undeclared horizon. A future laboratory milestone can add a unified finite-
horizon policy reference once its objective and counterfactual assumptions are
specified. M2's early/late consumption and forecast comparison remains
descriptive; changing capacity adds another reason it cannot establish that
memory caused improvement.
