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
}

# Trace schema versions grouped by the capabilities their recordings carry.
# Tuples, not sets: membership tests on untrusted trace values must not hash.
SUPPORTED_SCHEMA_VERSIONS = tuple(range(1, 11))
RESOURCE_SCHEMA_VERSIONS = tuple(range(2, 11))  # food and energy (M1 onward)
DEVELOPMENT_SCHEMA_VERSIONS = tuple(range(3, 11))  # domestic investment (M2 onward)
NEGOTIATION_SCHEMA_VERSIONS = tuple(range(4, 11))  # bounded negotiation (M3 onward)
M4_SCHEMA_VERSIONS = tuple(M4_PROMPT_KEYS)
NOTEBOOK_SCHEMA_VERSIONS = (7, 8, 9, 10)
ROUND_FEEDBACK_SCHEMA_VERSIONS = (8, 9, 10)
# The ADR 0032 world with ADR 0033 storage capacity (version 9 onward).
WORLD_SCHEMA_VERSIONS = (9, 10)
# ADR 0040 commodity phases: several offers per country per round (version 10).
PHASE_SCHEMA_VERSIONS = (10,)
