# Show countries only country-local evidence IDs and bound notebook size

An audit found two participant-input problems in M4.

- Scenario events are numbered across the whole schedule (`event-01`, `event-02`, ...).
  The engine copied that global ID into the affected country's
  `condition_changes[].evidence_id`, and from there into its economic observations
  (`own_state`, the top-level `condition_changes`, history balances) and notebook
  revision observations (`own_observed_facts`, `observable_evidence_ids`). With event
  seed 0, Russia saw `event-02` but never `event-01`. That revealed another country's
  private condition change and a lower bound on the realized event count, which the
  M4 design keeps researcher-only.
- The notebook's 200-word bound counted whitespace-separated words. A single
  2,000,000-character "word", or words joined by zero-width characters, passed, and the
  notebook is re-sent in every later request with no input or output cap (ADRs 0007
  and 0008).

Configuration version 8 must stay the version for new runs, so both changes are gated
by a versioned participant-observation policy recorded in trace metadata, following the
bilateral message-policy pattern (ADR 0009):

```json
"observation_policy": {"version": 1, "start_request_index": 0}
```

Policy version 1:

- Every new M4 run records the marker at request 0 (`EpisodeController._build_trace_metadata`;
  Reset rebuilds it for the new run).
- Participant observations are projected through `m2_inputs.apply_observation_policy`.
  Each `evidence_id` and `observable_evidence_ids` entry naming a scenario event is
  replaced by `condition:{round}:{resource}`. The sampled schedule has at most one event
  per round, so this ID is unique, and it is derived only from the country's own change.
  Model prose and earlier notebook `evidence_refs` are untouched.
- Researcher-side records keep the global IDs: configuration `external_events`, the
  `scenario_event` log entries, `countries[*].condition_changes`, reports and diagnostics.
  The mapping between the two is deterministic from the configuration
  (`m2_inputs.condition_evidence_map`).
- Notebook revision observations carry `"character_limit": 2000`. `validate_notebook`
  then rejects prose whose three fields together exceed 2,000 code points. Counting code
  points means zero-width and other format characters count like any other character.
  The failure is invalid output, so it uses the existing single repair, and a second
  oversized notebook pauses the stage.

Historical traces have no marker. They validate and replay exactly under their recorded
behavior: global IDs and no character bound. Resumed historical runs **keep their
recorded behavior** and are not upgraded at the next request boundary, for two reasons:

- Earlier requests already showed the global IDs to the country, and the run's notebooks
  may cite them. Renaming condition evidence midway would make the run inconsistent
  for the model.
- It would add a second observation regime inside one run.

So the start index is always 0. Validators reject any other value, as well as an
unsupported version, a malformed marker, a marker on a non-M4 configuration, and any
mismatch between the marker and the recorded observations.

Trace validators rebuild canonical observations, apply the recorded policy, and then
compare them exactly. The M2/M3 request validator (`validate_request_records`) does
this for economic requests, and the M4 notebook validators do it for revision
observations. Each revision's validation reads the recorded `character_limit`.

Request schemas and prompt templates are unchanged. A `maxLength` keyword is not added
to the notebook schema. The
[Structured Outputs supported-schema subset](https://developers.openai.com/api/docs/guides/structured-outputs#supported-schemas)
lists only `pattern` and `format` for strings, and a new schema keyword would also
change the recorded canonical schema. The bound is published to the model in the
observation and enforced by the engine. The provider's instruction text still mentions
only the 200-word bound. A future prompt version could add the character bound to the
instructions.

## Amendment (October 12 follow-up): the pair contract includes the observation policy

`compare_m4_recordings` compared the configuration version, notebook policy, model,
prompt version and bilateral message policy (ADR 0011), but not this policy. A recording
made before the marker existed (global event IDs, no character bound) paired with a new
version-8 recording was reported as `contract_compatible: True` and `matched: True`,
although the two countries saw different observations.

`_recording_contract` now carries `"observation policy"`: the recorded policy version, or
`None` when the marker is absent. A pre-policy recording therefore differs from a
policy-1 recording, and the pair is counted as a mismatch with the existing
"recording contract differs in observation policy" entry. Two pre-policy recordings
(both `None`) or two policy-1 recordings stay compatible. The check reads the comparison
inputs only; no recording changes.
