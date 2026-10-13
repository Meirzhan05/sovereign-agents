# 0016: Report versions reference frozen evidence by digest

Date: 2026-10-12. Status: accepted (audit fix H3, M5/E2-2, E2-3).

## Context

Each saved report version embedded the frozen `facts` and `references`. Each
section `packet` then embedded a further projection of the facts. A version
was about 2.5–2.7× its source and hit the 25 MB `TraceStore` bound at about
10.6 MB of source. The owner's 7.85 MB run already produced a 19.25 MB
version. If the bound was crossed after a paid section was accepted, the
checkpoint failed and every Retry paid again. Reopening re-replayed and
re-planned every version on every dashboard rerun (15–21 s).

## Decision

- **Storage version 2 (new writes only).** On disk, a version marked
  `storage_schema_version: 2` stores `facts_sha256` and `references_sha256`
  instead of `facts` and `references`. Each section stores `packet_sha256`
  instead of `packet`.
  - Loading re-derives facts from the verified frozen source. It re-derives
    packets with the version's recorded planner contract, which load already
    did for verification. It then requires every digest to match.
  - The in-memory shape returned by `load_preview` and `load_report`, and by
    exports, is unchanged.
  - Files without the marker are storage version 1 (embedded copies). They
    load and validate exactly as before.
  - Any later write of a version is stored as version 2, including the
    recovery or Retry of a historical version. Content is equivalent.
  - Completed artifacts are never rewritten. A seal covers the stored bytes.
- **Size preflight.** `generate` and `retry` project the final size before
  any version, operation identity or reservation is written. If it does not
  fit, they refuse with `ReportStorageLimit`.
  - Projection: the current stored size, plus accepted narration once more
    for assembly, plus for each unfinished section the larger of its
    declared output allowance and its observed output tokens, × 4 bytes ×
    4 stored copies.
- **Paid outputs are durable before reconciliation.** A storable output is
  checkpointed before the ledger is reconciled.
  - A reconciliation failure leaves the reservation as conservative unknown
    usage. The paid, valid output is still accepted.
  - A storage-limit failure after a paid output becomes a recorded `error`.
    The output is kept when the unaccepted record fits. Its observed usage
    makes the preflight refuse a Retry that cannot fit, so no Retry pays again.
  - An assembled report that exceeds the bound is also recorded as `error`.
  - I/O errors (`OSError`) keep their earlier behavior: the exception
    propagates and the version is recovered as interrupted on reopen.
  - A process that stops after the paid checkpoint and before reconcile or
    acceptance leaves a valid paid output on an attempt that recovery marks
    `interrupted`. An explicit Retry first checks, for each unfinished
    section, its latest interrupted attempt that retains an output. The
    output must pass the checks a fresh response passes (secret and JSON
    checks, then validation against the frozen section packet). If valid, it
    is accepted without a dispatch or a new reservation, and the attempt
    records `accepted_from_retained_output: true`. Recorded usage is reconciled
    once; the ledger is idempotent, and an entry already reconciled is read, not
    reconciled again. Unrecorded usage leaves the reservation pending as
    unknown usage. An invalid retained output is ignored and the section is
    requested again.
- **Reopen memoization.** Verified results are cached per process. The key is
  the exact version bytes and seal bytes, plus the directory and the
  test-recording opt-in. Every reopen re-hashes the frozen source against its
  digest. Generating versions are never cached. Listing filters by run and by
  kind before verification.
- **Unverifiable versions are skipped.** One unverifiable version is skipped
  and recorded in `skipped_versions` instead of blocking every listing.

## Consequences

- New versions are roughly the size of their narration: the owner's 19.25 MB
  version would be stored in 0.28 MB.
- Repeat reopens take well under a second. The first verification of a
  version in a process still costs a full replay and plan.
- Packet re-derivation is now load-bearing for storage, not only for
  verification. Planner or packet changes must keep older plan versions
  re-derivable, which was already required for them to validate.
