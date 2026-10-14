# Drop prepended round and fact items from chronology sections

On October 12–13, 2026 the owner reported that the report writer still stopped
after ADR 0025. The first genuine r6 report for run `916ab53f` (report
`09727056`) reached 37 of 89 sections, up from 18 under r5, and the
number-in-text claim error did not recur. It stopped at
`chronology-0006-0008` with "Narration scenario or notebook coverage is
incomplete or out of order: item 1 of 3 must be #/notebook_revisions/66."

What happened. In every genuine occurrence of this error (attempts 2, 23 and 42
of `09727056` and attempt 1 of `a3cf8d58`), the writer put one or two extra
items in front of a notebook chronology section, citing the round record
(`#/rounds/N`) and once also `#fact/metrics`, and then listed every planned item
in planned order. Two of these were fixed by repairs. The third came from the
repair of a different error, so that section had no repair left.

## Decision

Under schema 5 (the r5 and r6 prompts), when a chronology item list differs from
the plan, the leading items whose alias is a registered round record
(`#/rounds/N`) or official fact (`#fact/...`) and is not itself planned are
removed. The list is accepted only if exactly the planned items, in planned
order, remain. Such items in the middle or at the end, or unregistered ones, are
not removed. Error messages for the kept items keep the writer's own item
positions, so a repair hint names the entry the writer wrote. The kept items are then
checked in full as before. Any other difference still fails: a duplicated,
reordered, missing or other unplanned item (such as a request) is rejected.

The paid wire output, including the dropped items, stays retained on its attempt.
Stored narration has the canonical planned shape. Schemas 3 and 4 are unchanged.
Turn lists are unchanged; the pattern was observed only in chronology sections.

## Verification

Offline replay through the new code: all four genuine outputs listed above now
pass canonicalization and full validation. The other genuine failures in those
reports (a mistyped claim reference, numbers cited from text under r5) are still
rejected.

## Consequences

Saved r5 and r6 versions benefit on Retry. A chronology section that previously
cost a repair for this slip is accepted directly. The dropped items carried only
round context that the round summary sections already cover.
