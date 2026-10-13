# One automatic report repair per section

On October 12, 2026 the owner directed a fix after the genuine r5 report for run
`916ab53f` (report `a3cf8d58`) stopped at 18 of 89 sections. The R1 spec allowed
one automatic output repair per **Generate report** or **Retry report**
invocation, across the whole report (spec items 40 and "Bounded reporting
repair"; ADR 0023 kept it).

What happened. Four of 22 attempts were invalid outputs: one chronology
coverage error and three times the same claim error ("Numeric claim contradicts
official evidence ... recorded value is text; cite it in evidence only"; the
model cited a number written inside a recorded `/explanation` as a numeric
claim). The single repair of each invocation fixed the first such error it met.
The next invalid section, a different one, then had no repair left, so each
invocation stopped. Both repairs that were made were accepted. With 89 sections
and an invalid output about every seven sections, finishing would have needed
many manual Retry report clicks.

## Decision

- Each section gets its own automatic repair in every invocation. A section's
  second invalid output still stops the invocation, and only an explicit paid
  Retry report continues it. Transport and other non-repairable failures still
  stop immediately without a repair.
- New invocation records carry `repair_scope: "section"`. Records without it
  were made under the previous rule and are still validated against it (at most
  one repair in that invocation); a `section` invocation may have at most one
  repair per section. A saved report from before this change keeps its history,
  loads unchanged and can be retried; the retry uses the new rule.
- The estimate's maximum now prices one repair for every section
  (`initial + sum of section repairs`, with `repair_scope: "section"`). Saved
  estimates without the scope keep their single-repair wording in the dashboard.
- The error names the section: "Report section <id> output validation failed
  after its one repair."
- A saved section-scope repair must directly follow an invalid output of the
  same planned section in the same invocation; anything else, or a malformed
  `repair_scope`, is an integrity error.
- **Retry estimate.** A Retry shows, and records on its invocation as
  `estimate`, the persisted initial and repair estimates of the unfinished
  sections, with a repair for each. This matters for versions estimated under
  the single-repair rule: their saved maximum (one repair in all) understates a
  Retry under this rule, and the dashboard says so. For report `a3cf8d58` the
  Retry estimate is USD 5.79 initially, up to USD 11.58 for 71 unfinished
  sections (conservative preflight estimates, not observed cost).
- **Final assembly failure.** If every section is accepted but the assembled
  report fails validation, the version becomes a visible `error` (previously an
  exception left it `generating`, later `interrupted`). A Retry then requests
  nothing; a new version is needed.
- **r6 prompt.** New versions use `r6-report-writer-2026-10-12`: the r5
  instructions plus one sentence saying a number written inside recorded text
  (an explanation, message, rationale or notebook entry) is never a numeric
  claim and is cited in evidence only. Schema (5), reasoning effort (low),
  normalization and validation are unchanged. Saved r5 versions, including
  `a3cf8d58`, are retried with the byte-identical r5 prompt, pinned by
  fingerprint in `tests/test_fix_reportr6.py`. r6 is not yet verified by a
  genuine run.

## Consequences

Code from before this change rejects a section-scope invocation with two or
more repairs as an invalid repair boundary, so such a version is unreadable
after a rollback or in a dashboard process still running older code. The file
itself is valid and loads again with this code.

A report may make up to twice as many requests as it has sections in a single
click, all individually reserved and recorded in the shared ledger as before.
The writer is still bounded: no section is requested more than twice per
invocation, and its invalid outputs stay recorded as attempts.
