# Bind trace validators to the engine's cursor and make notebook validators fail closed

An audit of the M1 to M4 trace validators found states that the engine can never
write but that replay and paid resume accepted: an M1 pending block with
`round_started=false`, a permuted `turn_order`, a different actor list than the
seeded rotation, an executed turn with no recorded response, a choice without a
committed forecast, stray or swapped turns, and a finished trace that still
carried a `pending` block (adding a phantom round of production on load).
Notebook validators silently dropped events and requests they did not recognize,
and nothing bounded a notebook revision request from below.

Decisions, each limited to states the engine cannot produce:

- M1 walks `turns` as one sequence against the engine's seeded rotation
  (`random.Random(seed)` shuffle rotated by `round - 1`). Completed rounds must hold
  exactly their rotation; the pending round's turns must equal `turn_order` up to
  `turn_index`; `turn_order` must equal the rotation and `round_started` must be true.
- Any turn with a choice, in M1, must have `forecast_committed` true (a HOLD-only
  menu commits an empty vector) and an executed outcome needs its recorded
  response. An uncommitted turn holds no forecast vector.
- A trace whose round is past the final round, in M1 to M4 schemas 2 to 6, carries no
  `pending` block and no `turn_order`. Notebook schemas 7 and 8 are unchanged for the
  final-round feedback pause: their economic projection already clears `pending` and
  `turn_order` before the shared check runs.
- Notebook validators (schemas 7 and 8) reject events with an unknown type, non-object
  events and unknown request stages instead of dropping them. Lifecycle events for
  `revise_notebook` and the `round_feedback_completed` marker keep their own checks.
- A notebook revision request, including a failed attempt, must come after every
  economic request of its triggering turn and of earlier turns (for round-end
  feedback, the whole round).
- Maturity-order normalization, previously applied only to the schema 8
  projection, is one helper applied to schemas 3 to 8. A resume that restored
  countries in sorted JSON key order recorded simultaneous maturities in that order;
  only adjacent same-round maturity batches are reordered, on a comparison copy.
  The public event order is never rewritten.

No recorded version changes. Every owner recording and fixture still validates under
the original rules; the engine, request, observation and prompt contracts are
untouched.
