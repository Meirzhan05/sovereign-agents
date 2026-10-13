# Bound new-run configurations, resolve event defaults per round count and gate recording pairs on contract

The October 12 audit found five configuration and evaluation gaps. None changes a
recorded version's rules; each new strictness applies only to the current full M4
contract (configuration version 8, used by every new dashboard/CLI run) or to a
comparison made at read time.

- **Magnitude bound.** A version-8 configuration rejects credits, reserves,
  production, needs, trade-grid quantities and prices above `MAX_CONFIG_MAGNITUDE`
  (10**9). Larger integers used to pass validation and then raised `OverflowError`
  on every turn when offer payoffs were converted to floats. Versions 1 to 7 keep
  their original unbounded integer rule so retained recordings still load.
- **Event-sampling defaults.** The bounds (5, 9) and count range (1, 3) belong to the
  12-round design. A changing configuration stores `None` for omitted values and
  resolves the defaults only when `rounds == 12`; `as_dict()` still records the
  resolved values, so recorded configurations are unchanged. Any other round count
  (including `dataclasses.replace(config, rounds=N)` from the CLI) fails before
  inference with an error naming `event_round_bounds` and `event_count_range`. Explicit
  values, including those read back from a recording, are never rewritten.
- **Stable conditions.** A version-8 stable configuration must leave both event
  fields unset. Historical stable tuples keep accepting whatever they recorded.
- **Event chain order.** Each event's `before`/`after` link is validated in round
  order, matching how the engine applies events, rather than in list order. Schedules
  generated from a seed are already round-ordered, so recorded schedules are unaffected.
- **Recording pairs.** `compare_m4_recordings` reports a `contract_compatible` flag
  and `contract_differences`, and counts any difference as a mismatch, when the two
  recordings differ in configuration version, notebook policy, model, prompt version or
  bilateral message policy. The designed stable/changing split of the baseline
  tuples (versions 5 and 6, and the stable and changing baseline prompts) is
  normalized and does not count. The diagnostics page shows a separate warning that
  such measurements are not directly comparable.
