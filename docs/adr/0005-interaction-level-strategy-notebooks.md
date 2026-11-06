# Revise private strategy notebooks after completed interactions

**Date:** October 11, 2026. **Status:** Accepted and implemented with API-free
verification. See [STATUS](../../STATUS.md) for the pending genuine gate.

M4 adds revisable strategy notebooks alongside recent observed interactions in
the existing autonomous world. The owner chose updates after each completed
interaction rather than once at round end, accepting more update opportunities
and accounted model requests so subsequent decisions can use revised plans.
Each completed bilateral trade or negotiation, including rejection, triggers
an update for both participants; the full exchange is one interaction, and a
completed investment triggers an owner-only update.

The owner subsequently accepted additional round-end updates based on each
country's own consumption and shortages, including rounds spent holding. Its
own configured model receives the previous notebook, latest six interactions
and permitted current observations; the notebook has a 200-word limit. Older
lessons may persist with observed-evidence references, and versions remain
available for researcher inspection.

**Version 10 note (ADR 0040, November 5, 2026).** Configuration version 10 keeps
these content rules but changes the timing: each participant's notebook is
revised once at the end of each commodity phase (and of the domestic phase)
in which it took part in at least one completed interaction, then at round
end as before. A phase-end revision may cite the phase-end trigger and still
cites each interaction by its own evidence ID. Versions 7-9 and their
recordings keep the after-each-interaction timing.

Notebooks remain private interpretations and intended strategies. They do not
replace immutable event evidence, prescribe later choices, alter model weights
or establish improvement. A notebook failure pauses after preserving economic
effects and completed updates; recovery retries only missing work under the
existing accounting/retry policy. Notebooks contain beliefs, plan, uncertainties
and at most twelve observed-evidence references. Validate structure and
provenance without certifying interpretations. Include the current notebook in
all forecasting, selection and response stages; fresh state, objectives and
legal rules take precedence. Further detail is recorded in the
[M4 interview](../Sovereign_Agents_M4_Design.md).
