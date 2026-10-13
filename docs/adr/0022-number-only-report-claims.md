# Numeric report claims carry numbers only, and repair hints name the recorded type

On October 12, 2026, a genuine `gpt-6-luna` report under prompt
`r3-report-writer-2026-10-12` (version `64f3c848…`, source run `355e5116…`)
accepted its first section `turns-0001-0000` after one repair. That was the
first genuine accepted section. Its second section `chronology-0001-0000`
failed in both the first attempt and the repair, so the report stopped at 1 of
94 sections.

Both rejections were correct. In each case the model listed a non-numeric
field in `numbers` with `value: null`:

- `/counter_id` of `#/turns/3/response`, whose recorded value is the text
  `COUNTER_…`;
- `…/interaction/response/decision` of `#/requests/14`, whose recorded value is
  a text decision.

The model was using `null` to mean "not a number". Schema 3 allowed
`number | null`, and the r2 instruction "value is the number or null found
there" supported that reading. The repair hint, "contradicts official evidence
in item 6 explanation numeric claim 2", did not say what was wrong, so the
single repair repeated the mistake.

## Decision

New generations use prompt `r4-report-writer-2026-10-12` and narration schema
version 4. Saved r1, r2 and r3 versions keep their recorded prompt and schema
pair. Their instruction texts and strict request schemas are byte-identical to
before; a test fingerprints them.

- **Wire schema 4** is the schema-3 alias wire format (ADR 0020) with
  `numbers[].value` of type `number` only. The strict Structured Outputs
  schema therefore cannot express a null claim. The `numbers` and `value`
  descriptions say that only numeric values appearing in the text are listed,
  and that text, booleans, IDs and null fields are cited in evidence only.
- **Instructions.** r4 replaces the r2 sentence that allowed a null claim with
  "value is the number found there, copied exactly as supplied without
  rounding." It also adds a plain numbers-only paragraph:
  - never list text, booleans, IDs such as `counter_id`, decisions, null fields,
    objects or lists, and never use null to mean "not a number";
  - when a sentence mentions a non-numeric fact, cite its reference in
    `evidence` only.
- **Validation stays fail-closed.**
  - `canonical_narration(..., schema_version=4)` rejects any claim value that
    is not a finite number. The structure is checked against the identical
    schema-3 shape, so a non-strict null receives the specific hint below
    rather than a generic shape error.
  - `validate_narration` is unchanged in what it accepts. A number whose path
    resolves to text, a boolean, null, an object or a list is rejected, and so
    is a number that differs from the record.
- **Repair hints** name the claim and the recorded value's type, for all
  prompt versions. The format is: "Numeric claim contradicts official evidence
  in turn 4 explanation numeric claim 6: recorded value is text; cite it in
  evidence only." The type is one of `text`, `a boolean`, `null`, `an object`,
  `a list`, `a different number` or `a number`. For a number, the advice is
  "copy it exactly".
  - The hint is built from the planned label and fixed words only. It never
    echoes model output or recorded text.
  - With a 12-round label such as "round 12 item 15 interpretation numeric claim
    12", the hint is at most 151 characters, within
    the 160-character bound.
  - For r1–r3 retries, only this message text changes, which is diagnostic.
    Acceptance and rejection are unchanged.
- **Planning.** `planning_prompt_version` covers r4, as it did r3, through
  `REPORT_SCHEMA_VERSIONS`. A preview with no settings uses r4. A saved
  version re-derives its plan under its recorded prompt. r4 plans use the
  fixed 8,192-token grouping target, like r2 and r3.

## Consequences

- r4 changes request sizing, so plans are recorded under r4.
  - For the owner's r3 source (`64f3c848…`), total input across 94 sections
    rises 0.39%: 13,257,225 bytes under r3 against 13,308,737 under r4.
  - The fresh r4 plan has the same 94 section IDs.
- Scratch copies of the owner's r1 (`18b71de1…`), r2 (`7c7aa9a4…`) and r3
  (`64f3c848…`) versions all load. They re-derive identical plans and packets,
  and they rebuild retry narrators whose metadata equals their recorded
  settings. The scratch files are unchanged.
- A model may still cite a number at a text path. Strict output cannot prevent
  that. Validation still rejects it, and the hint now says the recorded value
  is text.
- A genuine r4 run has not yet been performed. The fix is verified with
  synthesized outputs shaped like the two genuine failures.

## Amendment — review follow-up (October 12, 2026)

An independent review found that a non-number claim on a location reachable only
through the source recording (the genuine r3 shape, `/counter_id` under a
negotiation-stage alias such as `#/turns/3/response`) received the misleading
hint "invalid evidence path". The wire check cannot resolve source-only paths,
so it now states the rule instead: "Numeric claim value must be a number …;
cite non-numeric facts in evidence only." The claim is rejected either way.
Load-time validation of saved r4 versions still uses the shared
`validate_narration` (which tolerates a null claim on a recorded-null field for
r1–r3); fresh generation is the stricter gate.
