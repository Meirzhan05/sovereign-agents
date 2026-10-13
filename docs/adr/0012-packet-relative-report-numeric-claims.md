# Resolve report numeric claims against the packet the writer received

On October 12, 2026, the owner's genuine `gpt-6-luna` report failed its first
section twice with "Narration numeric claim has an invalid evidence path." The
writer cited a turn's `reference` and gave paths such as `forecast_error` and
`comparator.selection_gap` relative to that turn object in the supplied
`facts`. The validator resolved every source reference against the raw
recording, which the writer never sees and whose shape differs, compared floats
exactly, and neither the instructions nor the schema explained `numbers`.

## Decision

New report generations use prompt `r2-report-writer-2026-10-12` and narration
schema version 2, which document claim semantics in the instructions and in
schema descriptions. Schema 2 has the same structure as schema 1.

- `reference` is the `reference` field of the supplied packet object that holds
  the number (turn, round, request, notebook, scenario record), or a registered
  fact reference such as `facts.metrics_reference`.
- `path` is an RFC 6901 JSON Pointer relative to that object; `""` is the object
  itself. Dotted keys are accepted as an alias because the model produced them.
  A path may not pass into a nested object that carries its own registered
  reference (cite that object directly): section packets slice turn and
  chronology lists, so such paths could otherwise resolve differently in the
  assembled full packet.
- A null yields null when it is the final step of the path. A path may also
  continue past a null, still yielding null, only when the null is one of the
  object-valued turn facts the schema defines as absent when the event did not
  occur and the continuation is a path that object carries: `transfer`,
  `comparator` (including `expected_payoffs/<action>` for an action recorded in
  the turn's offers), `offer`, the negotiation offers, `investment`,
  `investment_horizon` and `usage`. Any other path beyond a null (a scalar
  null, an unlisted object, or an invented key) has no evidence path and is
  rejected, so a null cannot make a fabricated path look recorded (audit
  follow-up). Every claim in the owner's saved r1 outputs resolves exactly as
  before.
- Only frozen fact projections are indexed: `facts`, a round-summary synopsis
  and official round outcomes without the derived `chronology_counts`. Every
  value they resolve to is therefore also resolvable in the full packet used to
  validate the assembled report.
- Integers and nulls must match exactly. A float agrees within
  `rel_tol=1e-9, abs_tol=1e-12`, which absorbs decimal/binary representation
  only; rounded, boolean, string or contradicting values are still rejected.

The validator accepts a claim when any packet object for the reference, or the
r1 registry location (raw source or packet facts), resolves to an agreeing
value. The rule is a strict superset of r1, so every saved accepted narration
still validates, and nothing outside recorded evidence can be accepted.

Saved versions keep their recorded settings. `OpenAIReportNarrator` accepts
`prompt_version` so a retry can reproduce the r1 prompt, schema and metadata;
the retry equality check is unchanged.

## Related bounds

- Returned JSON that fails to parse for any reason (including integer-digit
  limits and nesting recursion) or nests beyond 64 levels is a repairable
  output defect that keeps provider usage. Oversized integers in claims are
  ordinary validation errors, not `OverflowError`.
- Plans sized for the r2 prompt group sections against a fixed 8,192-token
  planning target independent of the provider cap, so short uncapped reports
  split into several bounded requests again under the 60 s timeout. An
  indivisible unit may still use the provider's full capacity. The section plan
  version numbers are unchanged: request sizes already depend on the prompt and
  schema, so a saved version whose settings record the r1 prompt re-derives its
  plan with the r1 sizes and the provider-cap rule. Previews use r2.
- A generation plans (and estimates) under its narrator's own prompt version,
  the same one it records in the version's settings. Reopening re-derives the
  plan from those settings, so generation and reload always agree. Planning
  under the default r2 prompt for an r1 narrator saved a version that could
  never be reopened. The dashboard still builds new generations with r2.
- Reported token counts above 10**9 are invalid usage metadata, in the
  provider's extraction and in `ReportUsage`. Larger integers overflowed float
  pricing. A reconcile that still fails arithmetically (`ArithmeticError`)
  retains the reservation as unknown usage like any other reconciliation failure.
- Retrying a saved r1 version requires a narrator built with its recorded
  `prompt_version`; the dashboard must pass it when rebuilding from saved
  settings.
