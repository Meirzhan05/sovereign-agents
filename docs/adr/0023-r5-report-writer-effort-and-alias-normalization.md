# r5 report writer: low reasoning effort, safe alias normalization and an empty-output hint

On October 12, 2026, the first genuine report attempt under prompt
`r4-report-writer-2026-10-12` (version `14ac2b16…`, source run `355e5116…`)
failed in its first section, `turns-0001-0000`. It was the third failed genuine
report for that run. Both rejections were correct.

- The first attempt returned `{"turns": []}`: 24 output tokens on a
  70,704-token input. The r4 hint was "turn 1 of 4 (#/turns/0) is missing."
- The single repair cited `#turns/0/messages/0`, which lacks the `/` after `#`,
  and claimed `/choice/chosen_probability` on `#/turns/0`. A turn record's
  `chosen_probability` is a top-level field.

Every version so far requested `reasoning: {"effort": "none"}`. The writer
followed the schema but skipped coverage and copied aliases carelessly.

## Decision

New generations use prompt `r5-report-writer-2026-10-12` and narration schema
version 5. Saved r1–r4 versions keep their recorded prompt, schema and effort.
Their instruction texts, strict request schemas and recorded metadata are
byte-identical to before; tests fingerprint all three.

- **Reasoning effort.** `REPORT_REASONING_EFFORTS` maps each prompt to its
  effort: r1–r4 `none`, r5 `low`. The narrator records the effort in its
  metadata (`reasoning_effort`, already present in every saved version) and
  sends exactly that value. Retry rebuilds the narrator from the recorded
  `prompt_version`, so a saved version keeps its effort, and the existing exact
  metadata comparison guards that. The installed OpenAI SDK (2.54.0) lists `low`
  in `ReasoningEffort`. No offline check can confirm that `gpt-6-luna` accepts
  it; a rejection would be a provider failure, which fails closed.
- **Cost and reservation.** Reasoning tokens bill as output and count within
  the output allowance. New report requests are uncapped (ADR 0007), and both
  the estimate and the reservation already use the provider maximum of 128,000
  output tokens. Usage reconciliation uses the reported `output_tokens`, which
  includes reasoning. No sizing change is needed. The 8,192-token grouping
  target bounds visible coverage per request, not provider output.
- **Alias normalization (schema 5 only).** Before the strict key check,
  `normalize_alias` corrects three formatting slips in wire aliases: surrounding
  whitespace, one trailing `/`, and a missing `/` after a leading `#`. This
  covers evidence, numeric claim references, turn references and chronology
  references. A correction is accepted only when exactly one corrected form is a
  registered key of `packet.references`. Otherwise the value is unchanged and
  rejected as before. Only the canonical result is stored; the paid attempt
  keeps the model's raw output. Schemas 3 and 4 do not normalize, so the saved
  meaning of r3 and r4 outputs does not change.
- **Empty output (schema 5 only).** An empty `turns` or `items` list where
  coverage plans entries gets the hint "…: output listed 0 of N planned turns;
  include every planned turn in order." In a full report, "in round R" is
  added. The longest form is under the 160-character repair bound.
- **Claim paths.** The r5 instructions and the schema-5 `path` description add
  one short example: a turn record `#/turns/0` has top-level
  `/chosen_probability`, `/forecast_error` and `/comparator/selection_gap`,
  never `/choice/chosen_probability`. Aliases keep their exact prefix.
- **Single repair bound unchanged.** Each invocation still allows one
  automatic repair. A second invalid output stops the invocation, and only an
  explicit paid retry continues.
- **Planning.** r5 plans are sized and recorded under r5, through
  `planning_prompt_version` and `_narrator_prompt_version`. Saved r4 versions
  re-derive their r4 plan.

## Consequences

- Offline re-check of the genuine r4 attempts (scratch copy):
  - Attempt 1 under schema 5 is rejected with the new empty-output hint.
  - Under schema 5 the repair's alias slips normalize. It is then correctly
    rejected for the invalid claim path `/choice/chosen_probability`. r5 would
    therefore still have rejected that repair; the r5 instruction targets that
    mistake.
- For the owner's r4 source, total input across 94 sections rises 0.40%
  (13,308,737 to 13,362,258 bytes). The fresh r5 plan has the same 94 section
  IDs.
- Scratch copies of all owner report versions load: r1 `18b71de1…`, r2
  `7c7aa9a4…`, r3 `64f3c848…` and r4 `14ac2b16…`. Each re-derives its saved
  plan and rebuilds a retry narrator whose metadata equals its recorded
  settings.
- Low reasoning effort adds output cost and latency per request. The 300-second
  timeout for new versions (ADR 0019) is unchanged.
- No genuine r5 run has been performed.

## Amendment (October 12, 2026): a sub-reference of the planned turn implies the turn citation

### Evidence

The first genuine r5 report (`r5-report-writer-2026-10-12`, narration schema 5,
version `c66f942f…`) accepted 34 of 94 sections, then stopped at the turn
section `turns-0006-0003` after three invalid attempts. The first and the
repair failed the validator's rule that each turn's explanation and
interpretation must cite the turn itself ("must cite its recorded turn: turn 1
explanation must cite #/turns/23"; the repair failed it in the interpretation).
The second attempt passed that rule and failed on an invalid numeric-claim path.

In both attempts that failed this rule, the block was demonstrably about turn 23. It cited that
turn's own sub-references (`#/turns/23/original_offer`, `/counter_offer`,
`/counter_response`, and more) and omitted only the bare `#/turns/23` from one of
its two blocks. The other block of the same turn cited it. The numeric-claim
failure is a different defect and is not changed here.

### Decision

For narration schema 5 only, `canonical_narration` supplies the turn identity
from the plan. If a turn's explanation or interpretation evidence lacks the
planned turn alias but contains at least one registered alias beginning with
`<turn alias>/` (a sub-reference of that same turn), the planned alias is
inserted first in that block's evidence before the aliases are resolved to
canonical references. The turn identity is the plan's, not the model's guess.

- **Fail-closed.** Every other case is rejected by `validate_narration`, which is
  unchanged and still requires the turn in each block:
  - a block that cites no sub-reference of its own turn;
  - a block that cites only another turn's references;
  - an unregistered sub-reference (it is rejected as "not a key" before this
    rule applies).
- **Slash boundary.** Matching uses `<turn alias>/`, so `#/turns/2` never matches
  `#/turns/23/...`, and `#/turns/23` never matches `#/turns/2/...`.
- **Normalization first.** Slipped aliases are normalized before the check, so a
  `#turns/23/original_offer` sub-reference counts once it normalizes to a
  registered key. Only the canonical result is stored; the paid attempt keeps the
  model's raw output.
- **Chronology not covered by this rule.** The turn rule does not address
  chronology items. Chronology item aliases are `#/notebook_revisions/N` and
  `#/events/N`, but their related references (attempts and provenance) are
  registered under `#/requests/N/...`, never under the item alias. In the
  94-section owner version none of its 141 chronology items has a registered
  alias beginning with `<item alias>/`, so a sub-reference rule could never apply.
  A genuine chronology failure of the same kind followed; the second amendment
  below handles it through the plan's attempt references instead.
- **Saved versions.** Schemas 1 to 4 (prompts r1 to r4) never run this step, and
  their instruction texts, request schemas and metadata are unchanged. The r5
  prompt text, schema and recorded metadata are unchanged too; this is a
  validation-side canonicalization, so a saved r5 version still passes the exact
  metadata comparison on retry.

### Accepted sections are not invalidated

Sections accepted before this amendment satisfied the stricter rule: each cited
its turn's own alias in both blocks. The amended rule only accepts more, and
never changes a block that already cites its turn. Saved r5 versions, including
`c66f942f…` with its 34 accepted sections, load and revalidate as before, and
re-derive the same plan and prompts.

### Consequences

- A turn section whose only defect was the omitted bare turn alias is now
  accepted without a repair or a paid retry. Offline replay of the three genuine
  `turns-0006-0003` attempts from a scratch copy of version `c66f942f…`:
  - Attempt 1 (explanation lacked `#/turns/23`) now passes every mechanical
    check, but an independent review found its prose misstates the settlement:
    it says the original offer (1 unit for 4 credits) executed, while the frozen
    source records that the counter-offer (3 units for 6 credits) executed. That
    block made no numeric claim, so no check could catch it. Before this
    amendment it was rejected only incidentally, by the citation rule.
  - Attempt 2 is unchanged: it already cited the turn and is rejected for the
    invalid claim path `/conditional_payoff` on `#/turns/23/counter_response`.
  - Attempt 3 (the repair; interpretation lacked `#/turns/23`) now passes the
    turn rule. It is still rejected, correctly, because its interpretation claims
    `/transfer/quantity` is 1 on `#/turns/23` where the record says 3.
  The amendment removes one defect; it does not make those outputs valid.
- The stored narration may cite a turn the model did not list in a block. The
  alias is always the turn the block's own sub-references already belong to.

### Review note: mechanical checks are not truth checks

The citation rule, alias normalization and numeric-claim validation establish
that narration cites registered evidence and that every *numeric claim* agrees
with it. They do not verify the truth of prose that makes no numeric claim. A
genuine r5 output (above) described the wrong executed terms and still passes.
Accepted narration therefore remains researcher-facing draft text that requires
human review against the cited evidence; it is not evidence itself. A third
genuine attempt (`turns-0004-0000`, "must cite #/turns/12") would also now pass
offline; that section was already accepted through a later attempt, so stored
state is unchanged. A prompt instruction or a structured check on a negotiated
turn's executed terms (original vs counter) is a candidate future improvement.

## Amendment (October 12, 2026, second): a planned attempt reference of a chronology item implies the stage citation

### Evidence

In the same genuine r5 version (`c66f942f…`), section `chronology-0007-0004`
(items `#/notebook_revisions/72` to `/74`) made three invalid attempts (two original
outputs and one repair). The repair, which was the last one, failed with "chronology
explanation must cite its recorded stage: item 1 explanation must cite
`#/notebook_revisions/72`."

- In that repair, the explanation of each of the three items cited exactly that item's
  planned `attempt_references` (`#/requests/162`, `#/requests/166` and
  `#/requests/167`) plus request observations, and omitted only the item alias.
  Each interpretation cited its item alias.
- The earlier two attempts failed for other, genuine reasons: attempt 1 cited the
  unregistered `#/requests/162/observation/own_observed_facts/0`, and attempt 2 listed
  `#fact/metrics` and `#/rounds/6` as its first two items instead of the planned ones.

### Decision

For narration schema 5 only, `canonical_narration` supplies a chronology item's own
alias from the plan. For each chronology item, in its explanation and in its
interpretation separately, if the block's evidence lacks the planned item alias and
contains at least one alias that is exactly an alias of that planned item's
`attempt_references` (after alias normalization, and registered in
`packet.references`), the planned item alias is inserted first in that block's evidence
before the aliases are resolved. Only the canonical result is stored; the paid attempt
keeps the model's raw output.

- **Why attempts.** A stage's attempts are the recorded `revise_notebook` requests whose
  `operation_id` equals the stage's own. A request has one operation, so one request
  belongs to exactly one stage. In the 94-section owner version, 139 of the 141
  chronology items are notebook revisions with attempts. Their 141 attempt references
  are all registered, and none is shared by two items. The other 2 items are scenario
  events, which have no attempts, so nothing is implied for them.
- **Why not provenance.** `provenance_references` are the observations a revision was
  allowed to see. Revisions of the same country, and revisions seeing the same recent
  interactions, cite the same observations. In the owner version 269 of 280 provenance
  references appear under more than one item (for example
  `#/requests/3/observation/recent_interactions/0` sits under eight items). Citing one
  does not show which stage the block describes, so provenance never implies an item.
- **Exact match.** Only an alias equal to a planned attempt alias counts. An observation
  beneath the item's own request (`#/requests/162/observation/...`) is provenance, and
  one beneath another item's request is never this item's attempt. `#/requests/5` does
  not match `#/requests/50`.
- **Fail-closed.** Every other case is rejected by `validate_narration`, which is
  unchanged and still requires the item in each block:
  - a block with no planned attempt reference of its own item;
  - a block citing only another item's attempt (or another item's alias);
  - a provenance-only block;
  - an item with no planned attempts (a scenario event);
  - an unregistered reference, including one beside the planned attempt (rejected as
    "not a key" before this rule applies);
  - a planned attempt alias that is not registered.
- **Turns unchanged.** Turn items still use `imply_own_turn` and sub-reference matching,
  and a turn block that cites only chronology attempts gets nothing from this rule.
- **Saved versions.** Schemas 3 and 4 (prompts r3 and r4, and r1 and r2) never run this
  step. The r5 prompt text, schema and recorded metadata are unchanged, so a saved r5
  version still passes the exact metadata comparison on retry and re-derives the same
  plan. A block that already cites its item is not changed.

### Accepted sections are not invalidated

Sections accepted earlier each cite their item alias in both blocks, and the new step
only adds an alias that is missing. Offline, from a scratch copy of the current owner
version `c66f942f…`, all 44 of its accepted sections re-canonicalize exactly as stored
(0 differ) and pass validation. Scratch copies of the r1 to r4 owner versions load, each
re-derives its saved plan, and each rebuilds a retry narrator whose metadata equals its
recorded settings, as before.

### Consequences

Offline replay of the three genuine `chronology-0007-0004` attempts from the scratch
copy of version `c66f942f…`:

- Attempt 1 is still rejected: its interpretation cites the unregistered
  `#/requests/162/observation/own_observed_facts/0`. The planned attempt does not excuse
  an unregistered reference.
- Attempt 2 is still rejected: its item list does not start with the planned
  `#/notebook_revisions/72`. This rule does not touch item identity or order.
- Attempt 3 (the repair) now passes every mechanical check: each explanation cites its
  planned attempt, and each interpretation already cited the item. It makes no numeric
  claim. A short read found no contradiction with the recorded triggers and notebook
  texts, but that is not a verification. As with the turn amendment, the mechanical
  checks cannot test prose that makes no numeric claim, so accepted narration remains
  draft text for human review.

Replaying every non-accepted attempt of `c66f942f…` shows one further first attempt
that now passes mechanically (`chronology-0001-0011`); its section was accepted through a
later attempt, so stored state is unchanged. The genuine event-item failure
(`chronology-0007-0000`, whose first attempt cited only `#/config` and `#fact/metrics`
for `#/events/60`) stays rejected, as it should.

A section whose only defect was the omitted item alias is now accepted without a repair
or a paid retry. No section state in the owner's stored version was changed by this
amendment; an existing failed section is only retried by the owner's own explicit paid
action.

## Amendment (October 12, 2026, third): a location inside a registered object is cited as that object

### Evidence

In the same genuine r5 version (`c66f942f…`), section `chronology-0007-0007` (items
`#/notebook_revisions/75` to `/77`) failed seven consecutive attempts (four originals and
three repairs). Every one stopped with "Narration evidence in item 3 explanation is not a key
of packet.references." Item 3 is `#/notebook_revisions/77`; its planned attempt is
`#/requests/173`. In attempts 2 and 3 the item's interpretation cited the same unregistered
alias too, and the hint names only the first block, so a repair could not learn the rule
from it.

The unregistered alias in all seven attempts is `#/requests/173/observation/
recent_interactions/5`. (`#/requests/173/observation/own_observed_facts/0` is registered; it is
one of item 77's provenance references and the attempts cite it validly.)

Why that location is not a key. The packet shows request 173's observation inline, inside the
attempt object whose `reference` is `#/requests/173`. But `report_m4.add_notebook_evidence`
registers, for each country and evidence ID, only the earliest witnessed projection ("one
earliest witnessed projection is sufficient"). Request 173's `recent_interactions/5` holds
`interaction:27`, which request 167 witnessed first, so only
`#/requests/167/observation/recent_interactions/5` is registered. The same evidence is
therefore visible at a location the registry does not key. The model cites what it can read,
and a rejection never explains that. The request audit rows in `report_facts` register
`#/requests/N` for the same alias, so `#/requests/173` has two packet objects: the audit row
and the attempt that carries `observation`.

### Decision

For narration schema 5 only, `canonical_narration` maps an evidence alias that is still not a
key, after `normalize_alias`, to its nearest registered ancestor alias. This is
`widen_alias`; the rule applies before the planned-turn and planned-stage rules, so a widened
citation can feed them.

- **Where it applies.** Only when the rest of the path, read as an RFC 6901 suffix, names an
  existing value inside an object of that ancestor in the packet the model received. That is
  the claim-anchor index (`_claim_anchors`): objects of `facts` that carry a registered
  `reference`. If any of the ancestor's objects has the value, it applies; an alias with no
  object (a registry-only key) cannot confirm anything and is rejected as before.
- **Resolution is stricter than a claim path.** Every step must exist. A list needs a canonical
  decimal index in range (no sign, no leading zero, no non-ASCII digit). Nothing continues past a
  null or a scalar. The walk stops at separately referenced evidence, so `#/notebook_revisions/77
  /attempts/0` (an attempt that has its own reference) is rejected: cite the attempt. A final
  null value counts as existing, since a recorded null is a recorded field.
- **Slash boundary and nearest ancestor.** The alias is cut at `/` only, from the right. The
  nearest registered ancestor is the only candidate: if its object does not hold the path, a
  farther ancestor is not tried. `#/requests/17` is never an ancestor of `#/requests/173/...`,
  and `#/requests/1730/...` has no registered ancestor.
- **Never an alias.** A full `sha256:<digest>#...` reference, whether of this source or
  another, is not an alias and is rejected before any matching.
- **Slips compose.** The slip corrections of `normalize_alias` (now `_alias_forms`) are tried
  first; exactly one corrected form may widen, otherwise the value is rejected.
- **Duplicates.** A widened citation is dropped when its ancestor is cited anyway, directly or
  by an earlier widened citation, so stored evidence never repeats a reference. A direct
  citation, and any duplicate the model wrote itself, is kept exactly as before.
- **Ordering.** Widening is part of reading a block's cited aliases, which both `imply_own_turn`
  and `imply_own_stage` now use. A location inside the item's own planned attempt widens to that
  attempt and then implies the stage (`#/requests/173/...` gives `#/notebook_revisions/77`
  first); a location below a registered sub-reference of the planned turn implies the turn.
- **Numeric claims.** A claim `(R, P, v)` whose reference R is still not a key, where R is
  `A/S` for a registered ancestor `A` whose object holds `S`, becomes `(A, S + P, v)`. Both say
  "the number at P inside the object at S in A is v". Only the reference and the pointer change.
  The unchanged claim check then resolves the joined path (including its refusal to pass
  through separately referenced evidence) and compares the recorded value exactly. I first
  planned to leave claims alone, since the seven `chronology-0007-0007` attempts made no claims.
  The same version's `chronology-0007-0004` shows otherwise: its fourth attempt claimed
  `/round` (6) and `/shortfall/food` (3) on the unregistered
  `#/requests/162/observation/own_observed_facts/0`. Widening only evidence would have moved
  that rejection to the claim. The conversion applies only when `P` is empty or a pointer; a
  dotted path is not rewritten (it would need re-encoding), so it stays rejected. A wrong
  value, an absent path or a fabricated suffix is rejected, exactly as for a claim written
  against the ancestor directly.
- **Uniqueness guard.** `imply_own_stage` skips an attempt alias that another planned item in
  the same coverage also lists. A request belongs to one stage, so this does not happen in the
  owner version (the earlier amendment recorded that none of its 141 items shares an attempt);
  the guard keeps the implication from ever resting on an ambiguous alias. An alias listed
  twice by one item still counts as that item's own. The docstring now says "no
  sub-references are registered beneath the item alias" instead of "never registered under its
  alias".
- **Saved versions.** Schemas 3 and 4 never run this step (tests assert it for evidence and
  claims). The r5 prompt text, request schema and recorded metadata are unchanged, so a saved r5
  version still passes the exact metadata comparison on retry and re-derives the same plan. The
  widened stored form uses the same canonical shape, so exports and assembly are unchanged.
  The model's raw paid attempt, including the unregistered alias, is stored as returned.

### Fail-closed boundaries (each is a test)

A fabricated suffix (`.../invented`, an out-of-range, signed or zero-padded index, an empty
segment, a wrong-case key), the prefix trap (`#/requests/17` against `#/requests/173`,
`#/requests/1730`, `#/requests/17x`), another source's digest or a full reference, a path
through a separately referenced object, a path past a null, and a claim with a dotted path are
all rejected as before. So is a registered ancestor that has no object in the packet, and an
ancestor that is farther than the nearest registered one.

### Accepted sections are not invalidated

Widening only touches an alias that was not a key, which `canonical_narration` previously
rejected, so no accepted section contains one. Offline, from a scratch copy of the current
owner version `c66f942f…`, all 45 of its accepted sections re-canonicalize exactly as stored
(0 differ). Scratch copies of the r1 to r4 versions load, each re-derives its saved plan, and
each rebuilds a retry narrator whose metadata equals its recorded settings, as before.

### Consequences

Offline replay of the seven genuine `chronology-0007-0007` attempts (scratch copy of
`c66f942f…`; canonicalized under schema 5, then validated against the frozen source):

| Attempt | Recorded result | Now |
| --- | --- | --- |
| 1 (original) | item 3 explanation not a key | passes every mechanical check |
| 2 (original) | item 3 explanation not a key | passes |
| 3 (repair) | item 3 explanation not a key | passes |
| 4 (original) | item 3 explanation not a key | passes |
| 5 (repair) | item 3 explanation not a key | passes |
| 6 (original) | item 3 explanation not a key | passes |
| 7 (repair) | item 3 explanation not a key | passes |

All seven would now pass. None had a numeric claim, so the check there is citation only. In
six of the seven the explanation already cited both the item and `#/requests/173`, so the
unregistered location is dropped as a duplicate of the attempt. Attempt 2 cited the attempt
and the nested location but not the item in either block; the widened attempt then implies the
stage citation (second amendment), so it depends on the ordering. In attempt 3 the
interpretation cites the item and only the nested location, which widens to the attempt.
Stored citations are less specific than what the model wrote (the attempt, not the interaction
inside it); the paid attempt keeps the exact words. A short read of attempt 3 (the shortest) found item 3's text consistent with
the recorded notebook (round-7 energy shortfall of 2 against need 5, food trades with Russia,
the rejected Iran counter), but that is not a verification. As with the earlier amendments,
mechanical checks cannot test prose that makes no numeric claim, so accepted narration remains
draft text for human review. This section stays in error; only the owner's own paid retry
continues it. A retry makes a new request, and does not reuse these outputs.

Replaying all 67 recorded attempts of `c66f942f…` with and without this change shows exactly 9
change outcome, the seven above and two in `chronology-0007-0004`:

- Attempt 1 of `chronology-0007-0004` now passes. Its interpretation cited the unregistered
  `#/requests/162/observation/own_observed_facts/0`, which this amendment folds into
  `#/requests/162`, the item's own attempt. The second amendment recorded that attempt as
  "still rejected" because that location is not a key; that line is superseded here. The
  section was accepted later through attempt 5, so stored state is unchanged.
- Attempt 4 of `chronology-0007-0004` (nine claims on item 1, including the two on the
  unregistered `own_observed_facts/0`) now passes. The widened claims are stored as
  `#/requests/162` with `/observation/own_observed_facts/0/round` (6) and
  `/observation/own_observed_facts/0/shortfall/food` (3), and both agree with the frozen
  source. Perturbing that claim's value (3 to 4) is rejected with "recorded value is a
  different number; copy it exactly", and a nonexistent path (`/shortfall/invented`) with
  "invalid evidence path". Stored state is unchanged here as well.

No stored section state of the owner's version was changed by this amendment.

### Outcome note (October 12, 2026)

The genuine r5 report `c66f942f` completed: **94/94 sections**, 138 paid attempts
(94 accepted, 44 correctly rejected and retained), via explicit Retry actions
with the single-repair bound unchanged. Contrary to the "stays in error" and
"no stored section state changed" lines of the third amendment (written while
the version had 45 accepted sections), sections accepted afterwards depend on
these amendments: an independent review found `chronology-0007-0007`,
`chronology-0008-0000` and `chronology-0008-0007` are accepted only because of
ancestor widening, and earlier sections relied on the implied turn and stage
citations. Every accepted section re-canonicalizes exactly as stored and the
complete report reloads offline and round-trips through HTML and Markdown
packages. The claim anchor index covers `facts`, `round` and
`official_round_outcomes` (not only `facts`). Two pre-existing, value-preserving
laxities remain: claim paths accept non-canonical list indices (`05`), and claim
validation can fall back to frozen-source fields absent from the packet; both
can only confirm true values. Accepted narration remains draft text for human
review: mechanical checks do not verify prose without numeric claims.
