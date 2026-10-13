# Record mid-stage interruptions and keep checkpoints within the trace limit

Streamlit reruns and stops, and `KeyboardInterrupt`, are `BaseException`
subclasses that can arrive while an operation is running a round. Before this
decision they skipped the engine's error handling. The round was left half-done
with status `ready`, and its deterministic operation ID was already consumed. As
a result, Advance did nothing, and "Run remaining rounds" and the CLI loop spun
forever.

The engine now records such an interruption before re-raising it. If a model
stage remains, the controller marks that stage with the existing retryable
`interruption` error. This is the same lifecycle that Resume already produced,
so no trace contract changes. If no model stage remains, the controller stays
`ready` and releases the operation ID it claimed, so the same operation can
continue. A checkpoint is written only when it validates. If the in-memory state
cannot validate, the controller falls back to the last durable checkpoint.

The dashboard and CLI now use a fresh operation ID for each click or invocation.
Stepping loops stop when an iteration makes no progress. Resume flags an
interruption whenever a started round is pending, including at a turn boundary.
`export()` recomputes pending state and never replaces a checkpoint with a trace
that fails validation.

Before each dispatch, the engine checks that the current checkpoint plus the new
request record plus a 1 MB response reserve fits within the 25 MB trace limit. If
it does not fit, the engine records a non-retryable preflight failure and sends
nothing. A checkpoint that cannot be saved becomes an engine error state instead
of an exception that escapes the operation.

Schema-1 resume now validates the pending turn against the recorded rules. That
check covers the rotation, offers, forecasts, choice, response and balances.
Settlement rejects non-positive terms and any balance that would become negative.

## Amendment (October 12 follow-up): a lone surrogate is invalid output

The checkpoint-failure state above covers the 25 MB limit only. A reviewer found that a
model output holding an escaped lone surrogate, such as `"\ud83d"`, was reported as a
non-retryable "25 MB limit" failure. `json.dumps(..., allow_nan=False)` accepts such a
string and the model's JSON parser produces it. The trace keeps non-ASCII text unescaped,
so the later UTF-8 encoding of the checkpoint failed. The engine mapped every
`ValueError` from the save to the size error. The paid response was never saved, and
resume dispatched the stage again.

- `_request` now also encodes the result as the trace would (`encode_trace(result.data)`
  to UTF-8) in its non-JSON check. A failure is a repairable `invalid_output`
  `ModelFailure` that keeps the response's usage, so the single repair applies and the
  ledger reconciles. The failed record holds no surrogate, because the check precedes
  anything being stored.
- `_persist_checkpoint` maps only the size failure to `_CheckpointError` and
  `CHECKPOINT_FAILURE_MESSAGE`. A `UnicodeEncodeError` from other stored text, which only
  a configuration field can carry once model output is checked, is re-raised. The final
  checkpoint turns it into an engine error with `UNSAVABLE_TEXT_MESSAGE`, or keeps the
  engine error already shown. The first checkpoint of a request precedes any dispatch,
  so such a run makes no paid request.
- `_validated_snapshot` refuses a recording whose escaped lone surrogate would parse but
  could never be saved or downloaded. The test is made only when the raw text contains
  a `\uD800` to `\uDFFF` escape. A valid escaped pair decodes to one character and loads.

Recorded observations carry only engine state and earlier model output, which passed the
same check, so they cannot hold a surrogate. No trace, request or prompt contract changes.
