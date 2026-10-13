# Lengthen request timeouts with an audited resume transition

On October 12, 2026, a genuine 12-round M4 run (`gpt-6-luna`, CLI) paused in
round 5: Iran's `revise_notebook` request timed out twice (the initial attempt and
its single automatic retry), after an earlier `select` request had timed out once
and recovered. ADR 0007 removed the application output cap, but country requests
kept the 30-second client timeout chosen when outputs were capped. Uncapped
responses, notebook revisions in particular, regularly take longer than that, and
each timeout leaves a full unknown-usage reservation pending.

New country requests use `COUNTRY_REQUEST_TIMEOUT_SECONDS = 300.0`
(`sovereign_agents/providers.py`). Five minutes is ten times the observed failure
bound, generous for a strict-JSON response with no reasoning effort, and still
short enough that a stalled connection surfaces as a recoverable `timeout` error
instead of an indefinite hang. A timeout is a client wait, not a spending limit:
it does not change accounting, which still reserves conservatively and keeps
unknown usage reserved. The adapter now also passes its timeout on each
`responses.create` call, so a retained SDK client built with an earlier
client-level timeout uses the adapter's recorded setting.

New report versions use `REPORT_REQUEST_TIMEOUT_SECONDS = 300.0`
(`sovereign_agents/report_provider.py`) for the same reason (open question E1-3).
A saved report version is still retried with its own recorded `timeout_seconds`.

Recorded runs keep their baseline. As with the output and input transitions
(ADR 0007, ADR 0008), a resumed run whose baseline is shorter records
`metadata.timeout_transition = {"from": <baseline>, "to": 300.0,
"starting_request_index": N}` at the next request boundary. Every resume path
applies it: dashboard Resume interrupted run, retained-session recovery, the
pre-dispatch rebuild before Advance/Retry, and CLI `--resume`. A repeated resume
keeps the first boundary. Rebuilding an adapter from a recording applies a
recorded transition's `to` value; lengthening never shortens a recorded timeout.

Replay validation accepts requests before the boundary only at the baseline and
requests from the boundary onward only at `to`. It rejects undeclared drift, a
transition whose keys, `from` baseline, numeric types, direction (`to` must exceed
`from`) or index are invalid, and changes on the wrong side of the boundary.
Traces without a transition validate exactly as before. Resuming a run with an
active transition requires the adapter to keep its `to` timeout.

An independent review on October 12 added four refinements.

Resume judges the timeout against the same baseline as the replay validator:
`metadata.model_parameters.timeout_seconds`, else `metadata.provider.timeout_seconds`.
Older owner recordings (078df74c, 3a95c137 and ff0cfbb2) record the 30-second
baseline only under `model_parameters`, so comparing provider keys alone skipped
the transition while the adapter still sent 300-second requests, leaving every
later checkpoint unreplayable. A live resume whose adapter timeout differs from
that baseline must lengthen it, and the new value must equal the active
transition's `to` or, with none, `COUNTRY_REQUEST_TIMEOUT_SECONDS`; any other
difference is refused as a differing `timeout_seconds`.

A transition's `to` may not exceed `MAX_REQUEST_TIMEOUT_SECONDS = 3600.0`. A
larger value is corrupt provenance rather than a longer wait the application ever
chose, so replay validation and adapter rebuilds reject it.

The dashboard's pre-dispatch rebuild (`prepare_live_action`) installs the rebuilt
adapter only while the bilateral-policy, output, input and timeout marks run. If any
mark refuses, the previous adapter and trace metadata are restored, so the next
click rebuilds again instead of seeing an already-extended adapter and returning
early with no declared transition.

Known limits, deliberately left for a later revision:

- A run holds one timeout transition. If `COUNTRY_REQUEST_TIMEOUT_SECONDS` changes
  later, a run that already records a transition cannot resume, because the adapter
  must equal the recorded `to`. Lengthening it again needs a multi-step transition
  design; until then such runs stay replayable but not resumable.
- `_record_interruption` falls back to the last durable checkpoint when in-memory
  progress cannot validate. A transition marked at resume is held in memory until
  the first checkpoint that validates, so the fallback can restore metadata without
  it while the adapter keeps the longer timeout. Later requests then carry an
  undeclared timeout and later checkpoints fail replay validation. Output-limit and
  input-limit transitions share this gap. Resuming again from the saved file
  records the transition afresh.
