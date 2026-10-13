# Cite report evidence by short packet aliases; the plan supplies identities

On October 12, 2026, a genuine `gpt-6-luna` report (version `7c7aa9a4…`, prompt
`r2-report-writer-2026-10-12`, source run `355e5116…`) failed its first section
`turns-0001-0000` twice, in the first attempt and in the repair, with "Narration
turn or response coverage is incomplete or out of order." Every evidence
reference was `sha256:<64-hex source digest>#<location>`. The schema made the
model copy each turn's `turn_reference`, `response_covered` and six
`negotiation_references`, and cite references in every block. The model
damaged the digest. It wrote the first 15 hex characters followed by the run
ID, for example `sha256:f6ec64fea1e957d4afe97cf71b693693#/turns/2`, and once
dropped the location entirely. The `#/turns/2` part was always correct.
Rejecting that output was right. But asking a model to reproduce 64-hex
digests verbatim is a known failure mode, so genuine reports would keep failing.

## Decision

New generations use prompt `r3-report-writer-2026-10-12` and narration schema
version 3. Saved r1 and r2 versions keep their recorded prompt and schema pair.

- **Aliases.** A reference's alias is its `#` fragment, for example
  `#/turns/0`, `#/turns/0/response`, `#/requests/5/observation` or
  `#fact/metrics`. Every reference in one packet shares the source digest, so
  the fragment is unambiguous. A collision fails before any request.
  - At the provider boundary (`OpenAIReportNarrator._payload`), r3 replaces
    every registered reference with its alias, including `packet.references`
    keys and every value in facts and coverage.
  - Any other string carrying the packet's digest prefix is shortened the same
    way. One example is an unregistered notebook `latest_reference` in a
    summary. It stays uncitable, just as its full form was.
  - The model never sees a digest in a reference. Stored plan packets are
    unchanged and keep canonical references.
- **Wire schema 3.** A turn has `turn_reference` (its alias), `explanation` and
  `interpretation`. A chronology item has `reference`, `explanation` and
  `interpretation`. `response_covered`, `negotiation_references`, `kind`,
  `attempt_references` and `provenance_references` are no longer requested,
  because the plan determines them fully. Evidence and numeric-claim
  `reference` fields (ADR 0012) use aliases.
- **Canonical restoration.** `canonical_narration` maps r3 output back to the
  stored schema-2 shape before validation.
  - The model's output must pass the strict r3 shape check.
  - Every evidence and claim reference must be a key of `packet.references`.
    A full canonical string, a corrupted digest or an invented alias is
    rejected, with no guessing.
  - Each turn and chronology item must name its planned alias at its planned
    position. The plan then supplies the remaining identity fields.
  - Missing, duplicate, reordered and extra items are rejected.
  - `validate_narration` then checks the canonical result exactly as before:
    the strict schema-2 shape, the ordered coverage, legal citations, and
    numeric agreement.
- **What is stored.**
  - Accepted section narration, the assembled narration and exports keep
    canonical references. Facts, references, exports and integrity seals are
    unchanged.
  - The paid attempt keeps the model's own aliased output. A retained
    interrupted output is canonicalized by the same rule before it is accepted.
  - The reporting controller asks the narrator for this mapping
    (`canonical_narration`). r1 and r2 outputs, and narrators without the
    method, pass through unchanged.
- **Planning.**
  - `planning_prompt_version` returns a saved version's recorded prompt
    (r1, r2 or r3).
  - A preview with no settings uses r3.
  - Recorded settings with no known prompt keep the r2 sizing they had before
    r3 existed.
  - r3 plans use the fixed 8,192-token grouping target, like r2. Request sizes
    are measured on the aliased payload, so an r3 plan re-derives identically
    from its recorded settings.
  - r1 and r2 instructions are byte-identical to before. The owner's r1
    (`18b71de1…`) and r2 (`7c7aa9a4…`) versions re-derive the same plans and
    packets, and rebuild retry narrators whose metadata equals their recorded
    settings.
- **Repair hints.** Coverage and citation errors name the first wrong planned
  position and the expected alias. One example is "turn 2 of 3 must be
  #/turns/1." Another is "evidence in turn 1 explanation is not a key of
  packet.references." Hints never echo model output and stay within the
  existing 160-character bound. Canonical validation for r1 and r2 names the
  position and the reference's fragment in the same way.
- **Empty claim paths.** A numeric claim path of `""` is now accepted by the
  local shape check as ADR 0012 documents: it means the cited object itself.
  The check previously rejected it as empty text. The claim must still agree
  with recorded evidence.

## Consequences

- For the owner's failing section, the r3 request is about 4% smaller: 188,759
  bytes under r2 against 180,974 under r3. That section's model output would
  be about 31–36% shorter in characters, because the long references and
  echoed stage lists are gone. Across all 95 planned sections of `7c7aa9a4…`,
  input falls 4.3%.
- r3 accepts only what the plan and registry establish, and nothing false is
  accepted. Free prose that mentions an alias stays prose.
- A genuine r3 run has not yet been performed. The fix is verified with
  synthesized outputs shaped like the failing genuine output.
