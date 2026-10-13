# 0021: Portable report packages reference frozen evidence by digest

Date: 2026-10-12. Status: accepted (review finding EXPORT-SIZE).

## Context

An export package's `report.json` inlined the whole in-memory report: the frozen
`facts`, the `references` and, for every section, its `packet`, which re-embeds a
projection of the facts. `facts.json` held the facts again. A complete 12-round M4
report of an 8.4 MB owner-shaped source exported to 132 MB uncompressed (HTML; `report.json` alone 54.8 MB).
`read_package` refuses packages over 128,000,000 bytes, so the genuine M4 report
could not be read back offline, and the evidence gate requires that. HEAD showed
the same failure (95 sections, 131 MB).

## Decision

- **Export format 2 (new exports only).** The manifest records
  `export_schema_version: 2`. Its `report.json` stores `facts_sha256` and
  `references_sha256` instead of `facts` and `references`. Each section stores
  `packet_sha256` instead of `packet`. These are the same digests as saved-report
  storage (ADR 0016): SHA-256 of the compact canonical trace encoding.
  - `facts.json` stays as the single packaged copy of the facts. The rendered
    report, every evidence page and `source.json` are still complete.
  - Format 2 HTML escapes only `&`, `<` and `>` in text. Every escaped value is
    element text, never an attribute, so quote entities only added bytes. The
    parsed text is identical. Markdown rendering is unchanged.
- **Reading format 2.** `read_export` re-derives facts and references from the
  packaged `source.json` (replay + `build_facts`). It requires both digests to match, with no inlined copies.
  It then re-derives the section plan under the recorded planner contract and
  requires every packet digest to match. The source is replayed once for both
  re-derivation and the existing checks.
  - The ADR 0013 rule is kept: the package is rebuilt from the re-derived report
    in its recorded format and must match byte for byte, including the manifest.
  - `read_package` verifies format 2 only when given that re-derivation callback;
    without it, a format-2 package is rejected.
  - The in-memory result is unchanged and equals `load_report`.
- **Format 1 still reads.** It verifies exactly as before, by rebuilding with
  format-1 rendering. This covers the historical fixture `m4_plan_v1_complete.zip` and earlier
  exports. A format-2 package relabelled as format 1 (or vice versa) fails the
  rebuild comparison. A non-integer version is rejected.
- **The read cap stays 128,000,000 bytes.** It is a decompression-bomb guard on
  in-memory reading. Export now refuses, with a clear error, a package whose
  uncompressed size exceeds the same bound. It never hands out a package that offline
  reading would reject.

## Consequences

- The owner-shaped 8.4 MB source now exports to 67.7 MB (HTML) and 70.5 MB (Markdown). It was 132.3 MB and 122.8 MB.
  The synthetic 12-round M4 regression source shrinks from 126.4 MB to 63.8 MB.
  Both read back offline.
- Reading a format-2 package requires a source replay and a section plan.
  `read_export` already did both for verification, so it costs no extra.
- Evidence pages still repeat nested values: a request page includes its
  observation, which also has its own page. They were kept complete as readable
  excerpts. Packages are about 8× their source, so sources above about 15 MB would still
  exceed the bound. Export reports that clearly; it does not produce an unreadable package.
