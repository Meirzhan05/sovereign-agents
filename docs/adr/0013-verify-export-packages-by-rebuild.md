# Verify exported report packages by rebuilding them

Offline package reading previously trusted the package's own manifest: a package
whose rendered `report.html`/`report.md` or `evidence/*` pages were rewritten and
whose self-declared SHA-256 values were recomputed still verified, even though the
saved facts and narration were intact. Export is deterministic, so reading now
rebuilds the expected package from the verified `report.json` and
`source.json` and requires every file, including the manifest, to match byte for
byte. Checksums remain an early integrity check, not the authority.

Only `ZIP_STORED` and `ZIP_DEFLATED` members are decoded; any other codec is
rejected before it is opened, and every malformed archive surfaces as the same
`ValueError`. Rendering is taken from the canonical JSON form of the report, so
exports of an in-memory version and of the same version read back from its own
`report.json` agree. Output for existing saved reports is unchanged, and the
retained historical package fixture still verifies.

Markdown data blocks split JSON on line feeds only. `str.splitlines()` also broke
strings containing U+2028, U+2029 or U+0085, which `json.dumps` leaves unescaped,
and corrupted the evidence excerpts. A package that an earlier build rendered from
such a string will therefore no longer verify; re-export it from the saved version.
