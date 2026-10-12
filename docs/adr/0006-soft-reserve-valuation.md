# Value preferred reserves without adding a trading restriction

**Date:** October 11, 2026. **Status:** Accepted and implemented. See
[STATUS](../../STATUS.md) for verification and pending genuine gates.

M4 introduces partner preference changes alongside production and need shocks.
The owner chose flexible priorities rather than compulsory extra reserve floors.
Each country/resource prefers two units beyond its current domestic need and
assigns each buffered unit a value from 0, 3 or 6 scoring points, starting at
zero. Define buffer value for stock S and current need N as
`V(S) = w * min(2, max(S - N, 0))`; add `V(after) - V(before)` to the existing
conditional trade payoff. Rejecting or holding has zero incremental payoff.

Use that objective consistently for original offers, recipient choices,
counter terms, final responses and the same-stored-vector numerical reference.
The value is not a balance transfer. Existing affordability and domestic-need
protection remain binding, while selling valued surplus remains legal. This
extends M3's immediate objective under a new version rather than silently
changing legacy evidence; zero reserve value recovers its trade-payoff formula.
Investment and whole-negotiation policy quality remain outside this immediate
diagnostic, and raw scores across changed preferences do not represent a fixed
episode-wide welfare scale.
