"""Pure prompt identifiers shared by request construction and evidence validation."""

PROMPT_VERSIONS = {
    "v1": "v1-autonomous-2026-10-07",
    "M1": "m1-economy-2026-10-10",
    "M2": "m2-development-2026-10-11",
    "M3": "m3-negotiation-2026-10-11",
    "M4": "m4-stable-2026-10-11",
    "M4-changing": "m4-changing-2026-10-11",
    "M4-notebooks": "m4-notebooks-2026-10-11",
    "M4-full-notebooks": "m4-full-notebooks-2026-10-11",
    "M4-world": "m4-world-2026-10-26",
    "M4-phases": "m4-phases-2026-11-05",
    "M4-real-world": "m4-real-world-2026-11-17",
}

# Prompt key of each M4 contract (configuration and trace schema) version. The
# engine, provider adapters and trace validators all read this one table.
M4_PROMPT_KEYS = {
    5: "M4",
    6: "M4-changing",
    7: "M4-notebooks",
    8: "M4-full-notebooks",
    9: "M4-world",
    10: "M4-phases",
    11: "M4-real-world",
}

# Trace schema versions grouped by the capabilities their recordings carry.
# Tuples, not sets: membership tests on untrusted trace values must not hash.
SUPPORTED_SCHEMA_VERSIONS = tuple(range(1, 12))
# Resource maps (M1 onward): food and energy through version 10, the five real
# series in version 11.
RESOURCE_SCHEMA_VERSIONS = tuple(range(2, 12))
# Domestic investment (M2 to version 10; version 11 removes it, ADR 0043).
DEVELOPMENT_SCHEMA_VERSIONS = tuple(range(3, 11))
NEGOTIATION_SCHEMA_VERSIONS = tuple(range(4, 12))  # bounded negotiation (M3 onward)
M4_SCHEMA_VERSIONS = tuple(M4_PROMPT_KEYS)
NOTEBOOK_SCHEMA_VERSIONS = (7, 8, 9, 10, 11)
ROUND_FEEDBACK_SCHEMA_VERSIONS = (8, 9, 10, 11)
# The ADR 0032 world with ADR 0033 storage capacity (version 9 onward).
WORLD_SCHEMA_VERSIONS = (9, 10, 11)
# ADR 0040 commodity phases: several offers per country per round (version 10).
PHASE_SCHEMA_VERSIONS = (10, 11)
# Real-data world: real units, price band, F2 forecasts and P2 payoffs (version 11).
REAL_WORLD_SCHEMA_VERSIONS = (11,)
