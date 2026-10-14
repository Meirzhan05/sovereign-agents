"""Structured narration contract, kept separate from authoritative report facts."""

from __future__ import annotations

import math
import re
from collections.abc import Collection
from copy import deepcopy
from typing import Any

LEGACY_REPORT_PROMPT_VERSION = "r1-report-writer-2026-10-11"
NUMERIC_REPORT_PROMPT_VERSION = "r2-report-writer-2026-10-12"
ALIASED_REPORT_PROMPT_VERSION = "r3-report-writer-2026-10-12"
NUMBERS_ONLY_REPORT_PROMPT_VERSION = "r4-report-writer-2026-10-12"
NORMALIZED_ALIAS_REPORT_PROMPT_VERSION = "r5-report-writer-2026-10-12"
REPORT_PROMPT_VERSION = "r6-report-writer-2026-10-12"
REPORT_NARRATION_SCHEMA_VERSION = 5
# Saved report versions keep the prompt/schema pair they were generated with.
REPORT_SCHEMA_VERSIONS = {
    LEGACY_REPORT_PROMPT_VERSION: 1,
    NUMERIC_REPORT_PROMPT_VERSION: 2,
    ALIASED_REPORT_PROMPT_VERSION: 3,
    NUMBERS_ONLY_REPORT_PROMPT_VERSION: 4,
    NORMALIZED_ALIAS_REPORT_PROMPT_VERSION: 5,
    # r6 changes only the instructions; its schema is schema 5 (ADR 0025).
    REPORT_PROMPT_VERSION: 5,
}
# Each prompt also fixes its requested reasoning effort, recorded in the version's
# settings, so a saved version is retried with exactly the effort it used. r5
# and r6 request low effort; r1-r4 keep none (ADR 0023).
REPORT_REASONING_EFFORTS = {
    LEGACY_REPORT_PROMPT_VERSION: "none",
    NUMERIC_REPORT_PROMPT_VERSION: "none",
    ALIASED_REPORT_PROMPT_VERSION: "none",
    NUMBERS_ONLY_REPORT_PROMPT_VERSION: "none",
    NORMALIZED_ALIAS_REPORT_PROMPT_VERSION: "low",
    REPORT_PROMPT_VERSION: "low",
}
# Prompts that add the prose-number instruction (r6, ADR 0025).
PROSE_NUMBER_PROMPT_VERSIONS = frozenset({REPORT_PROMPT_VERSION})
# Stored narration, assembly and exports always use this canonical shape and
# full evidence references. From schema 3 the model's wire format instead uses
# short packet aliases and omits identities the plan determines (ADR 0020).
CANONICAL_NARRATION_SCHEMA_VERSION = 2
ALIASED_NARRATION_SCHEMA_VERSION = 3
# From schema 4 a numeric claim's value is a number only; text, booleans, IDs and
# null fields are cited in evidence, never as numeric claims (ADR 0022).
NUMBERS_ONLY_NARRATION_SCHEMA_VERSION = 4
# From schema 5 unambiguous alias formatting slips are normalized to a registered
# key, an empty turn or item list gets a specific hint, and the claim path
# description gives a turn example (ADR 0023). Its structure equals schema 4.
NORMALIZED_ALIAS_NARRATION_SCHEMA_VERSION = 5
_COVERAGE_ERROR = "Narration turn or response coverage is incomplete or out of order"
_CHRONOLOGY_ERROR = "Narration scenario or notebook coverage is incomplete or out of order"
# Numeric claims agree within this documented tolerance (ADR 0012). It absorbs
# decimal/binary float representation only; rounded values still contradict.
NUMERIC_CLAIM_RELATIVE_TOLERANCE = 1e-9
NUMERIC_CLAIM_ABSOLUTE_TOLERANCE = 1e-12
# Derived counts added to synthesis packets are not frozen evidence fields.
_DERIVED_OUTCOME_KEYS = frozenset({"chronology_counts"})


def required_output_tokens(packet: dict[str, Any], kind: str = "report") -> int:
    """Declared coverage allowance for the bounded, single-request slice.

    Reserve room for three synthesis blocks (1,536 tokens), each round summary
    (384), and two explanatory blocks plus long evidence identities per turn
    (768). This is conservative application sizing, not an exact tokenizer or
    a guarantee about free prose. Provider exhaustion still fails closed.
    """
    rounds = packet["coverage"]["rounds"]
    turn_tokens = sum(
        768 + 128 * len(turn.get("negotiation_references", []))
        for row in rounds
        for turn in row["turns"]
    )
    chronology_tokens = sum(
        768 + 128 * (len(item["attempt_references"]) + len(item["provenance_references"]))
        for row in rounds
        for item in row.get("chronology", [])
    )
    if kind == "turn_details":
        return turn_tokens
    if kind == "chronology_details":
        return chronology_tokens
    if kind == "round_summary":
        return 384
    if kind == "synthesis":
        return 1536
    return 1536 + 384 * len(rounds) + turn_tokens + chronology_tokens


def narration_schema(
    kind: str = "report",
    *,
    negotiation: bool = False,
    chronology: bool = False,
    schema_version: int = REPORT_NARRATION_SCHEMA_VERSION,
) -> dict[str, Any]:
    """A stable strict-output schema; evidence agreement is checked locally.

    Version 2 only adds descriptions of numeric claim semantics; its structure,
    and therefore local shape validation, is identical to version 1. Version 3
    is a wire format: references are packet aliases, and each turn or chronology
    item names only its alias because the plan supplies the remaining identities
    (``canonical_narration`` restores the version 2 shape). Version 4 is the
    version 3 wire format with number-only claim values. Version 5 is version 4
    with a turn example in the claim path description.
    """
    if schema_version not in REPORT_SCHEMA_VERSIONS.values():
        raise ValueError("Unknown narration schema version.")

    def obj(properties: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }

    claim: dict[str, Any] = {
        "reference": {"type": "string"},
        "path": {"type": "string"},
        "value": {"type": ["number", "null"]},
    }
    numbers: dict[str, Any] = {"type": "array"}
    aliased = schema_version >= ALIASED_NARRATION_SCHEMA_VERSION
    numbers_only = schema_version >= NUMBERS_ONLY_NARRATION_SCHEMA_VERSION
    if schema_version >= 2:
        numbers["description"] = (
            "Every number the text states from the packet, or an empty list. "
            "Booleans, strings and quoted country prose are not numeric claims."
        )
        claim["reference"]["description"] = (
            "A registered evidence reference equal to the reference field of the "
            "packet object that contains the number."
        )
        claim["path"]["description"] = (
            "RFC 6901 JSON Pointer relative to that object, for example "
            "/comparator/selection_gap or /transfer/payment; an empty string is the "
            "object itself. Do not pass into a nested object that has its own "
            "reference field; cite that object instead."
        )
        claim["value"]["description"] = (
            "The number or null found at that path, copied exactly as supplied "
            "without rounding."
        )
    evidence: dict[str, Any] = {"type": "array", "items": {"type": "string"}, "minItems": 1}
    if aliased:
        claim["reference"]["description"] = (
            "A key of packet.references, copied exactly (for example #/turns/0 or "
            "#fact/metrics), equal to the reference field of the packet object that "
            "contains the number."
        )
        evidence["description"] = "Keys of packet.references, each copied exactly."
    if numbers_only:
        claim["value"] = {
            "type": "number",
            "description": (
                "The number found at that path, copied exactly as supplied without rounding. "
                "A path whose recorded value is text, a boolean, an ID or null is never a "
                "numeric claim."
            ),
        }
        numbers["description"] = (
            "Only numeric values that appear in this block's text, or an empty list. Never "
            "text, booleans, IDs or null fields; cite their references in evidence only."
        )
    if schema_version >= NORMALIZED_ALIAS_NARRATION_SCHEMA_VERSION:
        claim["path"]["description"] += (
            " A turn's fields are top level: cite #/turns/0 with /chosen_probability or "
            "/forecast_error, never /choice/chosen_probability."
        )
    numbers["items"] = obj(claim)
    block = obj(
        {
            "text": {"type": "string", "maxLength": 4000},
            "evidence": evidence,
            "numbers": numbers,
        }
    )
    turn_identity: dict[str, Any] = {"turn_reference": {"type": "string"}}
    if aliased:
        turn_identity["turn_reference"]["description"] = (
            "The coverage turn_reference of this turn, copied exactly, in coverage order."
        )
    else:
        turn_identity["response_covered"] = {"type": "boolean"}
    schema = obj(
        {
            "overview": deepcopy(block),
            "rounds": {
                "type": "array",
                "items": obj(
                    {
                        "round": {"type": "integer"},
                        "summary": deepcopy(block),
                        "turns": {
                            "type": "array",
                            "items": obj(
                                {
                                    **deepcopy(turn_identity),
                                    "explanation": deepcopy(block),
                                    "interpretation": deepcopy(block),
                                }
                            ),
                        },
                    }
                ),
            },
            "appendix": deepcopy(block),
            "limitations": deepcopy(block),
        }
    )
    if negotiation and not aliased:
        turn_schema = schema["properties"]["rounds"]["items"]["properties"]["turns"]["items"]
        turn_schema["properties"]["negotiation_references"] = {
            "type": "array",
            "items": {"type": "string"},
        }
        turn_schema["required"].append("negotiation_references")
    chronology_identity: dict[str, Any] = {"reference": {"type": "string"}}
    if aliased:
        chronology_identity["reference"]["description"] = (
            "The coverage chronology reference of this item, copied exactly, in coverage order."
        )
    else:
        chronology_identity.update(
            {
                "kind": {"type": "string"},
                "attempt_references": {"type": "array", "items": {"type": "string"}},
                "provenance_references": {"type": "array", "items": {"type": "string"}},
            }
        )
    chronology_items = {
        "type": "array",
        "items": obj(
            {
                **chronology_identity,
                "explanation": deepcopy(block),
                "interpretation": deepcopy(block),
            }
        ),
    }
    if chronology:
        round_schema = schema["properties"]["rounds"]["items"]
        round_schema["properties"]["chronology"] = deepcopy(chronology_items)
        round_schema["required"].append("chronology")
    if kind == "report":
        return schema
    if kind == "turn_details":
        return obj(
            {"turns": deepcopy(schema["properties"]["rounds"]["items"]["properties"]["turns"])}
        )
    if kind == "chronology_details" and chronology:
        return obj({"items": chronology_items})
    if kind == "round_summary":
        return obj({"round": {"type": "integer"}, "summary": deepcopy(block)})
    if kind == "synthesis":
        return obj({key: deepcopy(block) for key in ("overview", "appendix", "limitations")})
    raise ValueError("Unknown narration section kind.")


def researcher_packet(preview: dict[str, Any]) -> dict[str, Any]:
    """Fresh allowlist: no runtime objects, secrets, unrelated runs or raw transport."""
    packet = deepcopy(
        {
            "source": preview["source"],
            "facts": preview["facts"],
            "references": preview["references"],
            "coverage": {
                "rounds": [
                    {
                        "round": row["round"],
                        "turns": [
                            {
                                "turn_reference": turn["reference"],
                                "response_covered": bool(
                                    turn["choice"]
                                    and turn["choice"]["action_id"] != "HOLD"
                                    and turn["response"] is not None
                                ),
                                **(
                                    {
                                        "negotiation_references": [
                                            stage["reference"]
                                            for stage in turn["negotiation_stages"]
                                        ]
                                    }
                                    if "negotiation_stages" in turn
                                    else {}
                                ),
                            }
                            for turn in row["turns"]
                        ],
                    }
                    for row in preview["facts"]["rounds"]
                ]
            },
        }
    )
    if stop := preview["facts"]["stopping_point"]:
        pending = next(
            (
                turn
                for row in preview["facts"]["rounds"]
                for turn in row["turns"]
                if turn["pending"]
            ),
            None,
        )
        packet["coverage"]["stopping_point"] = {
            "reference": stop.get("reference")
            or (pending["reference"] if pending else preview["facts"]["metrics_reference"]),
            "round": stop["round"],
            "stage": stop["pending_step"],
        }
    if preview["source"]["rules_version"] == "M4":
        for covered, row in zip(
            packet["coverage"]["rounds"], preview["facts"]["rounds"], strict=True
        ):
            covered["chronology"] = [
                {
                    "reference": item["reference"],
                    "kind": item["kind"],
                    "attempt_references": [
                        attempt["reference"] for attempt in item.get("attempts", [])
                    ],
                    "provenance_references": list(
                        dict.fromkeys(
                            reference
                            for link in item.get("provenance", [])
                            for reference in link["source_references"]
                        )
                    ),
                }
                for item in row["chronology"]
            ]
    if preview.get("source_stopped") is True:
        packet["capture_context"] = {
            "source_stopped": True,
            "basis": "Caller attestation at capture; original recorded source status is unchanged.",
        }
    return packet


def validate_narration(
    data: Any, packet: dict[str, Any], source: dict[str, Any], kind: str = "report"
) -> None:
    """Validate shape, exact ordered coverage, legal citations and numeric agreement.

    Free prose remains writer interpretation for human review. These mechanical
    checks cannot establish the truth of every sentence or infer private reasons.
    Oversized numbers or nesting are ordinary repairable validation errors.
    """
    try:
        _validate_narration(data, packet, source, kind)
    except (OverflowError, RecursionError) as exc:
        raise ValueError("Narration numbers or nesting exceed supported bounds.") from exc


def _pointer_parts(path: str, *, dotted: bool) -> list[str]:
    """Split an RFC 6901 pointer; packet-relative claims may also use dotted keys."""
    if path == "":
        return []
    if path.startswith("/"):
        return [part.replace("~1", "/").replace("~0", "~") for part in path.split("/")[1:]]
    if dotted:
        return path.split(".")
    raise ValueError("Invalid numeric pointer.")


def _child(value: Any, key: str) -> Any:
    return value[int(key)] if isinstance(value, list) and key.isdecimal() else value[key]


def _claim_anchors(packet: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    """Objects in the supplied packet that carry a registered ``reference`` field.

    Only frozen fact projections are indexed: facts, a round synopsis and official
    round outcomes (without derived counts). Coverage and registries are excluded.
    """
    references = packet["references"]
    anchors: dict[str, list[dict[str, Any]]] = {}
    pending: list[Any] = [packet.get("facts"), packet.get("round")]
    pending.extend(
        {key: value for key, value in row.items() if key not in _DERIVED_OUTCOME_KEYS}
        for row in packet.get("official_round_outcomes", [])
        if isinstance(row, dict)
    )
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            identity = value.get("reference")
            if isinstance(identity, str) and identity in references:
                anchors.setdefault(identity, []).append(value)
            pending.extend(value.values())
        elif isinstance(value, list):
            pending.extend(value)
    return anchors


# Object-valued turn facts that are null when the event did not occur, with the
# paths they carry otherwise (report_facts.turn_fact, m1_rules). A claim may
# continue past one of these nulls only along a listed path, so a null can never
# make an invented path look like recorded evidence (ADR 0012). Other nulls end
# the path. ``<action>`` is a candidate action recorded in the turn's offers.
_OFFER_KEYS = (
    "action_id",
    "buyer",
    "direction",
    "kind",
    "partner",
    "payment",
    "payoff",
    "quantity",
    "resource",
    "seller",
    "unit_price",
)
_ABSENT_OBJECT_PATHS: dict[tuple[str, ...], frozenset[str]] = {
    ("transfer",): frozenset({"buyer", "seller", "resource", "quantity", "payment"}),
    ("comparator",): frozenset({"best_action", "selection_gap", "expected_payoffs/<action>"}),
    ("offer",): frozenset(_OFFER_KEYS),
    ("negotiation", "original_offer"): frozenset(_OFFER_KEYS),
    ("negotiation", "counter_offer"): frozenset(_OFFER_KEYS),
    ("negotiation", "final_offer"): frozenset(_OFFER_KEYS),
    ("investment",): frozenset(
        {
            "applied",
            "capacity_gain",
            "cost",
            "id",
            "maturity_round",
            "purchased_round",
            "resource",
            "status",
        }
    ),
    ("investment_horizon",): frozenset(
        {
            "actual_additional_production_units",
            "additional_production_units",
            "maturity_round",
            "remaining_production_rounds",
        }
    ),
    ("usage",): frozenset({"input_tokens", "output_tokens", "cached_input_tokens"}),
}


def _continues_past_absent_object(
    anchor: dict[str, Any], prefix: list[str], remainder: list[str]
) -> bool:
    """Whether a path may continue below a null at ``prefix`` (otherwise it is invented)."""
    allowed = _ABSENT_OBJECT_PATHS.get(tuple(prefix))
    if allowed is None:
        return False
    if len(remainder) == 2 and remainder[0] == "expected_payoffs":
        offers = anchor.get("offers")
        return "expected_payoffs/<action>" in allowed and isinstance(offers, dict) and (
            remainder[1] in offers
        )
    return len(remainder) == 1 and remainder[0] in allowed


def _resolve_from_anchor(anchor: dict[str, Any], path: str, references: dict[str, Any]) -> Any:
    """Resolve within one object; nested references stop the walk.

    A null yields null when it is the final step, or when the path continues along
    an object the packet schema defines (``_ABSENT_OBJECT_PATHS``); any other
    path beyond a null is invented. A nested object with its own registered
    reference may be sliced differently in section packets, so claims must cite
    it directly rather than through a parent.
    """
    value: Any = anchor
    parts = _pointer_parts(path, dotted=True)
    for index, key in enumerate(parts):
        if value is None:
            if _continues_past_absent_object(anchor, parts[: index], parts[index:]):
                return None
            raise ValueError("Numeric claim continues past a null along an undefined path.")
        value = _child(value, key)
        if (
            isinstance(value, dict)
            and isinstance(value.get("reference"), str)
            and value["reference"] in references
        ):
            raise ValueError("Numeric claim passes through separately referenced evidence.")
    return value


def numeric_claim_agrees(claimed: Any, official: Any) -> bool:
    """Exact null/integer agreement; floats within the documented tolerance."""
    if claimed is None or official is None:
        return claimed is None and official is None
    if type(claimed) not in (int, float) or type(official) not in (int, float):
        return False
    if type(claimed) is int and type(official) is int:
        return claimed == official
    try:
        left, right = float(claimed), float(official)
    except OverflowError:
        return False
    return math.isfinite(left) and math.isfinite(right) and math.isclose(
        left,
        right,
        rel_tol=NUMERIC_CLAIM_RELATIVE_TOLERANCE,
        abs_tol=NUMERIC_CLAIM_ABSOLUTE_TOLERANCE,
    )


def _check_shape(value: Any, schema: dict[str, Any]) -> None:
    """Local strict-schema check shared by stored and wire narration."""
    kind = schema["type"]
    kinds = kind if isinstance(kind, list) else [kind]
    if value is None and "null" in kinds:
        return
    valid = (
        ("object" in kinds and isinstance(value, dict))
        or ("array" in kinds and isinstance(value, list))
        or ("string" in kinds and isinstance(value, str))
        or ("boolean" in kinds and type(value) is bool)
        or ("integer" in kinds and type(value) is int)
        or (
            "number" in kinds
            and (type(value) is int or (type(value) is float and math.isfinite(value)))
        )
    )
    if not valid:
        raise ValueError("Narration schema is invalid.")
    if isinstance(value, dict):
        if set(value) != set(schema["properties"]):
            raise ValueError("Narration sections or fields are missing or unexpected.")
        for key, child in schema["properties"].items():
            # A claim's empty pointer is the cited object itself (ADR 0012).
            if key == "path" and value[key] == "":
                continue
            _check_shape(value[key], child)
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise ValueError("Narration evidence is missing.")
        for child in value:
            _check_shape(child, schema["items"])
    elif isinstance(value, str) and (
        not value.strip() or len(value) > schema.get("maxLength", 10000)
    ):
        raise ValueError("Narration text is empty or exceeds its bound.")


def reference_alias(reference: str) -> str:
    """The short in-packet form of a canonical reference: its ``#`` fragment.

    Every reference in one packet is ``sha256:<source digest>#<location>``, so the
    fragment alone is unambiguous there and never asks a model to copy a digest.
    """
    _, separator, fragment = reference.partition("#")
    return f"#{fragment}" if separator else reference


def reference_aliases(packet: dict[str, Any]) -> dict[str, str]:
    """Canonical reference -> alias for this packet's registry; a collision fails."""
    registry = packet.get("references")
    if not isinstance(registry, dict):
        return {}
    aliases = {reference: reference_alias(reference) for reference in registry}
    if len(set(aliases.values())) != len(aliases):
        raise ValueError("Packet references do not have unambiguous aliases.")
    return aliases


def _alias_forms(value: str) -> set[str]:
    """The unambiguous corrections of a wire alias: trimmed, one trailing ``/`` dropped,
    and a missing ``/`` after a leading ``#`` restored (ADR 0023)."""
    trimmed = value.strip()
    if len(trimmed) > 1 and trimmed.endswith("/"):
        trimmed = trimmed[:-1]
    forms = {trimmed}
    if trimmed.startswith("#") and not trimmed.startswith("#/"):
        forms.add(f"#/{trimmed[1:]}")
    return forms


def normalize_alias(value: str, registered: Collection[str]) -> str:
    """Undo one unambiguous formatting slip in a wire alias (r5, ADR 0023).

    Surrounding whitespace, one trailing ``/`` and a missing ``/`` after a
    leading ``#`` (``#turns/0`` for ``#/turns/0``) are corrected only when exactly
    one corrected form is a registered key. Anything else is returned unchanged,
    so an unknown alias is still rejected; only the canonical result is stored.
    """
    if value in registered:
        return value
    matches = [form for form in _alias_forms(value) if form in registered]
    return matches[0] if len(matches) == 1 else value


def _value_exists_within(anchor: Any, parts: list[str], references: dict[str, Any]) -> bool:
    """Whether an RFC 6901 suffix names an existing value inside one packet object.

    Every step must exist. A mapping needs the key, a list needs a canonical
    decimal index in range (no sign, leading zero or non-ASCII digit), and
    nothing continues past a null or a scalar. As in claims, the walk stops at
    separately referenced evidence: such an object must be cited itself.
    """
    value = anchor
    for key in parts:
        if isinstance(value, dict):
            if key not in value:
                return False
            value = value[key]
        elif isinstance(value, list):
            if not (key.isascii() and key.isdecimal() and str(int(key)) == key):
                return False
            if int(key) >= len(value):
                return False
            value = value[int(key)]
        else:
            return False
        if (
            isinstance(value, dict)
            and isinstance(value.get("reference"), str)
            and value["reference"] in references
        ):
            return False
    return True


def _nearest_ancestor(
    value: str,
    canonical_of: dict[str, str],
    anchors: dict[str, list[dict[str, Any]]],
    references: dict[str, Any],
) -> tuple[str, str] | None:
    """The registered ancestor alias of an unregistered alias and the pointer below it.

    Aliases are cut at ``/`` boundaries only, so ``#/requests/17`` is never an ancestor
    of ``#/requests/173/...``. Only the nearest registered ancestor is considered: it
    must have an object in the packet (``anchors``) in which the rest of the path
    names an existing value (``_value_exists_within``). Formatting slips are
    corrected first, and exactly one corrected form may yield an ancestor.
    """
    forms = _alias_forms(value)
    if value in canonical_of or any(form in canonical_of for form in forms):
        return None
    found: dict[str, str] = {}
    for form in forms:
        segments = form.split("/")
        for cut in range(len(segments) - 1, 0, -1):
            head = "/".join(segments[:cut])
            if head not in canonical_of:
                continue
            pointer = "/" + "/".join(segments[cut:])
            suffix = _pointer_parts(pointer, dotted=False)
            if any(
                _value_exists_within(anchor, suffix, references)
                for anchor in anchors.get(canonical_of[head], [])
            ):
                found[head] = pointer
            break
    return next(iter(found.items())) if len(found) == 1 else None


def widen_alias(
    value: str,
    canonical_of: dict[str, str],
    anchors: dict[str, list[dict[str, Any]]],
    references: dict[str, Any],
) -> str:
    """Map an unregistered alias to its nearest registered ancestor (r5, ADR 0023).

    A model may cite a location it can read in the packet that the registry does
    not key: provenance registers only the earliest projection of each evidence ID,
    so an in-request ``#/requests/173/observation/recent_interactions/5`` is shown
    inside the attempt ``#/requests/173`` but is not a key. The nearest registered
    ancestor replaces it only when the rest of the path names an existing value
    inside that ancestor's own packet object. A farther ancestor is never tried, a
    full reference or another source's digest is never an alias, and any other value
    is returned unchanged, so it is rejected as before.
    """
    found = _nearest_ancestor(value, canonical_of, anchors, references)
    return value if found is None else found[0]


def alias_packet(packet: dict[str, Any]) -> dict[str, Any]:
    """The model-visible packet: every source reference replaced by its alias.

    Registered references become ``packet.references`` keys. A frozen fact may
    also mention a reference this section does not register (for example a
    notebook summary's latest revision); it is shortened the same way and
    remains uncitable, exactly as its full form was.
    """
    aliases = reference_aliases(packet)
    source = packet.get("source")
    digest = source.get("digest") if isinstance(source, dict) else None
    prefix = f"sha256:{digest}#" if isinstance(digest, str) and digest else None

    def short(value: str) -> str:
        if value in aliases:
            return aliases[value]
        if prefix is not None and value.startswith(prefix):
            return reference_alias(value)
        return value

    def walk(value: Any) -> Any:
        if isinstance(value, str):
            return short(value)
        if isinstance(value, dict):
            return {short(key): walk(child) for key, child in value.items()}
        if isinstance(value, list):
            return [walk(child) for child in value]
        return value

    return dict(walk(packet))


def _is_chronology_context_alias(value: str, planned: list[str], registered: Any) -> bool:
    """A registered round-record or official-fact alias, never a planned chronology item."""
    return (
        value not in planned
        and value in registered
        and (
            re.fullmatch(r"#/rounds/(0|[1-9][0-9]*)", value) is not None
            or re.fullmatch(r"#fact/[a-z_]+", value) is not None
        )
    )


def _mismatch(
    actual: list[Any], expected: list[Any], noun: str, show: Any = reference_alias
) -> str:
    """Name the first planned position an ordered identity list gets wrong.

    Only planned identities (aliases) are named; returned output is never echoed.
    """
    for position, want in enumerate(expected, 1):
        if position > len(actual):
            return f"{noun} {position} of {len(expected)} ({show(want)}) is missing."
        if actual[position - 1] != want:
            return f"{noun} {position} of {len(expected)} must be {show(want)}."
    last = f" ending at {show(expected[-1])}" if expected else ""
    return f"the plan has {len(expected)} {noun}s{last}; remove the extras."


def canonical_narration(
    data: Any,
    packet: dict[str, Any],
    kind: str = "report",
    schema_version: int = ALIASED_NARRATION_SCHEMA_VERSION,
) -> Any:
    """Restore an aliased wire narration (schema 3, 4 or 5) to the stored canonical form.

    Every alias must be a key of this packet's registry, and each turn or
    chronology item must name its planned alias at its planned position; the
    plan then supplies the remaining identities. Nothing unknown is guessed:
    any other value fails here, and ``validate_narration`` still checks the
    canonical result in full (ADR 0020). Under schema 4 a claim value that is
    not a number is rejected with the recorded value's type (ADR 0022); the
    structure is otherwise checked against schema 3, so such a claim receives
    that specific hint rather than a generic shape error. Schema 5 first normalizes
    unambiguous alias formatting slips (``normalize_alias``) and names an empty
    turn or item list specifically (ADR 0023). An evidence alias that is still not
    a key is replaced by its nearest registered ancestor when the rest of the path
    names an existing value in that ancestor's packet object (``widen_alias``); a
    numeric claim on such an alias becomes the ancestor with the joined pointer
    path and is then checked as any claim. Schema 5 then adds a planned
    turn's own alias to an explanation or interpretation that cites a registered
    sub-reference of that same turn but omitted the turn itself, and a
    chronology item's alias to a block that cites one of that item's planned
    attempt references (never its provenance, and never an attempt another
    planned item also lists) but omitted the item (ADR 0023, amendments);
    schemas 3 and 4 are unchanged.
    """
    if schema_version not in (
        ALIASED_NARRATION_SCHEMA_VERSION,
        NUMBERS_ONLY_NARRATION_SCHEMA_VERSION,
        NORMALIZED_ALIAS_NARRATION_SCHEMA_VERSION,
    ):
        raise ValueError("Unknown aliased narration schema version.")
    numbers_only = schema_version >= NUMBERS_ONLY_NARRATION_SCHEMA_VERSION
    normalized = schema_version >= NORMALIZED_ALIAS_NARRATION_SCHEMA_VERSION
    rules = packet["source"]["rules_version"]
    m4 = rules == "M4"
    _check_shape(
        data,
        narration_schema(
            kind,
            negotiation=rules in {"M3", "M4"},
            chronology=m4,
            schema_version=ALIASED_NARRATION_SCHEMA_VERSION,
        ),
    )
    canonical_of = {alias: reference for reference, alias in reference_aliases(packet).items()}
    result = deepcopy(data)
    anchors = _claim_anchors(packet) if numbers_only else {}
    # An attempt another planned item also lists cannot show which stage a block is about.
    attempt_owners: dict[str, set[str]] = {}
    for row in packet["coverage"]["rounds"] if normalized else []:
        for planned_item in row.get("chronology", []):
            for reference in planned_item["attempt_references"]:
                attempt_owners.setdefault(reference_alias(reference), set()).add(
                    planned_item["reference"]
                )

    def alias(value: str) -> str:
        return normalize_alias(value, canonical_of) if normalized else value

    def resolve(value: str, label: str, field: str) -> str:
        value = alias(value)
        if value not in canonical_of:
            raise ValueError(f"Narration {field} in {label} is not a key of packet.references.")
        return canonical_of[value]

    def cited_aliases(items: list[str]) -> list[str]:
        """Evidence aliases as cited; schema 5 also widens an unregistered one to its ancestor.

        A widened citation is dropped when its ancestor is cited anyway, directly or by an
        earlier widened citation, so the stored evidence never repeats a reference. Anything
        that cannot be widened is returned as ``alias`` leaves it, to be rejected by ``resolve``.
        """
        direct = {alias(item) for item in items}
        cited: list[str] = []
        widened: set[str] = set()
        for item in items:
            target = plain = alias(item)
            if normalized and plain not in canonical_of:
                target = widen_alias(item, canonical_of, anchors, packet["references"])
                if target != plain:
                    if target in direct or target in widened:
                        continue
                    widened.add(target)
            cited.append(target)
        return cited

    def widen_claim(claim: dict[str, Any]) -> None:
        """Schema 5: a claim on an unregistered location becomes its ancestor plus the joined path.

        ``(R = A/S, path P, value v)`` says the number at P inside the object at ``S`` in
        ``A`` is ``v``; ``(A, S + P, v)`` says the same, so only the reference and the
        pointer change, never the value. It applies when ``P`` is empty or a pointer
        (a dotted path is left alone), and the existing claim check then resolves the
        joined path and compares the recorded value, including its refusal to pass
        through separately referenced evidence. Anything that does not widen, or does
        not resolve, is rejected exactly as before.
        """
        path = claim["path"]
        if not normalized or alias(claim["reference"]) in canonical_of:
            return
        if path != "" and not path.startswith("/"):
            return
        found = _nearest_ancestor(claim["reference"], canonical_of, anchors, packet["references"])
        if found is not None:
            claim["reference"], claim["path"] = found[0], found[1] + path

    def block(value: dict[str, Any], label: str) -> None:
        value["evidence"] = [
            resolve(item, label, "evidence") for item in cited_aliases(value["evidence"])
        ]
        for position, claim in enumerate(value["numbers"], 1):
            widen_claim(claim)
            claim["reference"] = resolve(claim["reference"], label, "numeric claim reference")
            claimed = claim["value"]
            if numbers_only and not (
                type(claimed) is int or (type(claimed) is float and math.isfinite(claimed))
            ):
                claim_label = f"{label} numeric claim {position}"
                recorded = _recorded_values(claim, packet, None, anchors)
                if not recorded:
                    # Source-only locations (e.g. negotiation stages) resolve later; the
                    # claim is wrong regardless, so say why rather than blaming the path.
                    raise ValueError(
                        f"Numeric claim value must be a number in {claim_label}; "
                        "cite non-numeric facts in evidence only."
                    )
                raise ValueError(_contradiction(claim_label, claimed, recorded[0]))

    def imply_own_turn(value: dict[str, Any], planned: str) -> None:
        """Schema 5: a block citing a registered sub-reference of its own planned turn cites it.

        The turn's identity comes from the plan, and ``#/turns/23/original_offer``
        shows the block is about turn 23. The ``/`` boundary keeps ``#/turns/2``
        from matching ``#/turns/23/...``. A block that cites no sub-reference of
        its own turn, or only another turn's, is left for validation to reject.
        """
        cited = cited_aliases(value["evidence"])
        if planned in cited or planned not in canonical_of:
            return
        own = f"{planned}/"
        if any(item.startswith(own) and item in canonical_of for item in cited):
            value["evidence"].insert(0, planned)

    def imply_own_stage(value: dict[str, Any], identity: dict[str, Any]) -> None:
        """Schema 5: a block citing its planned item's own attempt cites that item.

        No sub-references are registered beneath a chronology item's alias, but the
        plan lists the recorded request attempts that produced it, and each request
        belongs to one stage. An exact, registered attempt alias (cited, or widened
        from a location inside that attempt) therefore shows the block is about this
        item. An attempt that another planned item in the same coverage also lists is
        ambiguous and skipped. Provenance references are not used: several revisions
        can cite one observation. A block citing no planned attempt of its own item,
        or only another item's, is left for validation to reject.
        """
        planned = reference_alias(identity["reference"])
        cited = cited_aliases(value["evidence"])
        if planned in cited or planned not in canonical_of:
            return
        attempts = {
            candidate
            for candidate in map(reference_alias, identity["attempt_references"])
            if attempt_owners[candidate] == {identity["reference"]}
        }
        if any(item in attempts and item in canonical_of for item in cited):
            value["evidence"].insert(0, planned)

    def entries(
        items: list[dict[str, Any]], planned: list[dict[str, Any]], key: str, label: str
    ) -> None:
        actual = [alias(item[key]) for item in items]
        wanted = [reference_alias(item[key]) for item in planned]
        # Error labels keep the writer's own item positions after a drop below.
        offset = 0
        if normalized and key == "reference" and actual != wanted:
            # Schema 5: genuine writers repeatedly prepended an item for the round
            # record or official facts (#/rounds/N, #fact/...) to a chronology
            # section, then listed every planned item in order (ADR 0026). Only
            # such leading items are dropped, and only when exactly the plan
            # remains; the paid wire output, extra items included, stays retained.
            while offset < len(actual) and _is_chronology_context_alias(
                actual[offset], wanted, canonical_of
            ):
                offset += 1
            if offset and actual[offset:] == wanted:
                del items[:offset]
                actual = wanted
            else:
                offset = 0
        if actual != wanted:
            noun = f"{label}turn" if key == "turn_reference" else f"{label}item"
            error = _COVERAGE_ERROR if key == "turn_reference" else _CHRONOLOGY_ERROR
            if normalized and not actual:
                plain = "turn" if key == "turn_reference" else "item"
                where = f" in {label.strip()}" if label else ""
                raise ValueError(
                    f"{error}: output listed 0 of {len(wanted)} planned {plain}s{where}; "
                    f"include every planned {plain} in order."
                )
            raise ValueError(f"{error}: {_mismatch(actual, wanted, noun, str)}")
        for position, (item, identity) in enumerate(zip(items, planned, strict=True), 1):
            item.update(deepcopy(identity))
            noun = "turn" if key == "turn_reference" else "item"
            for part in ("explanation", "interpretation"):
                if normalized and key == "turn_reference":
                    imply_own_turn(item[part], wanted[position - 1])
                elif normalized:
                    imply_own_stage(item[part], identity)
                block(item[part], f"{label}{noun} {position + offset} {part}")

    coverage = packet["coverage"]["rounds"]
    if kind == "turn_details":
        entries(result["turns"], [turn for row in coverage for turn in row["turns"]], "turn_reference", "")
    elif kind == "chronology_details":
        entries(
            result["items"], [item for row in coverage for item in row["chronology"]], "reference", ""
        )
    elif kind == "round_summary":
        block(result["summary"], "summary")
    else:
        for key in ("overview", "appendix", "limitations"):
            block(result[key], key)
    if kind == "report":
        if [row["round"] for row in result["rounds"]] != [row["round"] for row in coverage]:
            raise ValueError("Narration round coverage is incomplete or out of order.")
        for row, expected in zip(result["rounds"], coverage, strict=True):
            label = f"round {row['round']} "
            block(row["summary"], f"{label}summary")
            entries(row["turns"], expected["turns"], "turn_reference", label)
            if m4:
                entries(row["chronology"], expected["chronology"], "reference", label)
    return result


def _identity_mismatch(actual: list[dict[str, Any]], expected: list[dict[str, Any]]) -> str:
    """The first planned turn identity the narration gets wrong, without echoing it."""
    references = [turn.get("turn_reference") for turn in actual]
    wanted = [turn["turn_reference"] for turn in expected]
    if references != wanted:
        return _mismatch(references, wanted, "turn")
    for position, (turn, plan) in enumerate(zip(actual, expected, strict=True), 1):
        for key, value in plan.items():
            if turn.get(key) != value:
                return f"turn {position} of {len(expected)} {key} differs from the plan."
    return "turn identities differ from the plan."


def _validate_narration(data: Any, packet: dict[str, Any], source: dict[str, Any], kind: str) -> None:
    from .report_validation import reject_secret_fields

    m4 = packet["source"]["rules_version"] == "M4"
    _check_shape(
        data,
        narration_schema(
            kind,
            negotiation=packet["source"]["rules_version"] in {"M3", "M4"},
            chronology=m4,
            schema_version=CANONICAL_NARRATION_SCHEMA_VERSION,
        ),
    )
    reject_secret_fields(data)
    if kind in {"report", "synthesis"} and (stop := packet["coverage"].get("stopping_point")):
        if data["limitations"]["evidence"].count(stop["reference"]) != 1:
            raise ValueError("Partial narration must cite its stopping point once in limitations.")
    coverage = packet["coverage"]["rounds"]
    rows: list[tuple[dict[str, Any], dict[str, Any]]]
    labels: list[str] = []
    if kind == "chronology_details":
        blocks = []
        rows = []
    elif kind == "round_summary":
        if data["round"] != packet["round"]["round"]:
            raise ValueError("Narration round coverage is incomplete or out of order.")
        blocks = [data["summary"]]
        labels = ["summary"]
        rows = []
    elif kind == "turn_details":
        blocks = []
        rows = [(data, {"turns": [turn for row in coverage for turn in row["turns"]]})]
    elif kind == "synthesis":
        blocks = [data["overview"], data["appendix"], data["limitations"]]
        labels = ["overview", "appendix", "limitations"]
        rows = []
    else:
        if [row["round"] for row in data["rounds"]] != [row["round"] for row in coverage]:
            raise ValueError("Narration round coverage is incomplete or out of order.")
        blocks = [data["overview"], data["appendix"], data["limitations"]]
        labels = ["overview", "appendix", "limitations"]
        rows = list(zip(data["rounds"], coverage, strict=True))
    for row, expected in rows:
        identities = [
            {
                key: turn[key]
                for key in (
                    "turn_reference",
                    "response_covered",
                    *(["negotiation_references"] if "negotiation_references" in turn else []),
                )
            }
            for turn in row["turns"]
        ]
        if identities != expected["turns"]:
            raise ValueError(f"{_COVERAGE_ERROR}: {_identity_mismatch(identities, expected['turns'])}")
        prefix = f"round {row['round']} " if "round" in row else ""
        if "summary" in row:
            blocks.append(row["summary"])
            labels.append(f"{prefix}summary")
        for position, turn in enumerate(row["turns"], 1):
            for key in ("explanation", "interpretation"):
                block = turn[key]
                if turn["turn_reference"] not in block["evidence"]:
                    raise ValueError(
                        f"Narration turn explanation must cite its recorded turn: {prefix}turn "
                        f"{position} {key} must cite {reference_alias(turn['turn_reference'])}."
                    )
                blocks.append(block)
                labels.append(f"{prefix}turn {position} {key}")
    if m4 and kind in {"report", "chronology_details"}:
        chronology_rows = (
            [(data["items"], [item for row in coverage for item in row["chronology"]], "")]
            if kind == "chronology_details"
            else [
                (row["chronology"], expected["chronology"], f"round {row['round']} ")
                for row, expected in rows
            ]
        )
        for entries, expected_chronology, prefix in chronology_rows:
            identities = [
                {
                    key: item[key]
                    for key in ("reference", "kind", "attempt_references", "provenance_references")
                }
                for item in entries
            ]
            if identities != expected_chronology:
                detail = _mismatch(
                    [item["reference"] for item in identities],
                    [item["reference"] for item in expected_chronology],
                    f"{prefix}item",
                )
                if [item["reference"] for item in identities] == [
                    item["reference"] for item in expected_chronology
                ]:
                    detail = "an item's kind, attempt or provenance references differ from the plan."
                raise ValueError(f"{_CHRONOLOGY_ERROR}: {detail}")
            for position, item in enumerate(entries, 1):
                for key in ("explanation", "interpretation"):
                    block = item[key]
                    if item["reference"] not in block["evidence"]:
                        raise ValueError(
                            "Narration chronology explanation must cite its recorded stage: "
                            f"{prefix}item {position} {key} must cite "
                            f"{reference_alias(item['reference'])}."
                        )
                    blocks.append(block)
                    labels.append(f"{prefix}item {position} {key}")
    references = packet["references"]
    anchors = _claim_anchors(packet)
    for block, label in zip(blocks, labels, strict=True):
        if any(reference not in references for reference in block["evidence"]):
            raise ValueError(f"Narration cites an unknown evidence reference in {label}.")
        for position, claim in enumerate(block["numbers"], 1):
            claim_label = f"{label} numeric claim {position}"
            if claim["reference"] not in references:
                raise ValueError(f"Narration numeric claim cites unknown evidence in {claim_label}.")
            candidates = _recorded_values(claim, packet, source, anchors)
            if not candidates:
                raise ValueError(f"Narration numeric claim has an invalid evidence path in {claim_label}.")
            if not any(
                (official is None or (type(official) in (int, float) and math.isfinite(official)))
                and numeric_claim_agrees(claim["value"], official)
                for official in candidates
            ):
                raise ValueError(_contradiction(claim_label, claim["value"], candidates[0]))


def _recorded_values(
    claim: dict[str, Any],
    packet: dict[str, Any],
    source: dict[str, Any] | None,
    anchors: dict[str, list[dict[str, Any]]],
) -> list[Any]:
    """Recorded values a claim's reference and path resolve to, in priority order.

    Candidates: each supplied packet object carrying this reference, then the
    legacy registry location (source or packet facts) used by r1. Without the
    source, a source-kind registry location is not consulted.
    """
    references = packet["references"]
    candidates: list[Any] = []
    for anchor in anchors.get(claim["reference"], []):
        try:
            candidates.append(_resolve_from_anchor(anchor, claim["path"], references))
        except (ValueError, KeyError, IndexError, TypeError):
            continue
    entry = references[claim["reference"]]
    value: Any = source if entry["kind"] == "source" else packet["facts"]
    if value is None:
        return candidates
    try:
        for pointer in (entry["location"], claim["path"]):
            for part in _pointer_parts(pointer, dotted=False):
                value = _child(value, part)
    except (ValueError, KeyError, IndexError, TypeError):
        pass
    else:
        candidates.append(value)
    return candidates


def _recorded_type(official: Any, claimed: Any) -> str:
    """The recorded value's type for a repair hint; the value itself is never shown."""
    if official is None:
        return "null"
    if type(official) is bool:
        return "a boolean"
    if isinstance(official, str):
        return "text"
    if isinstance(official, dict):
        return "an object"
    if isinstance(official, list):
        return "a list"
    return "a number" if claimed is None else "a different number"


def _contradiction(claim_label: str, claimed: Any, official: Any) -> str:
    """A bounded repair hint naming the claim and the recorded value's type (ADR 0022).

    Only planned labels and fixed words appear: neither model output nor recorded
    text is echoed. A 12-round report label such as "round 12 item 15
    interpretation numeric claim 12" gives at most 151 of the 160 characters.
    """
    recorded = _recorded_type(official, claimed)
    advice = "copy it exactly" if recorded.endswith("number") else "cite it in evidence only"
    return (
        f"Numeric claim contradicts official evidence in {claim_label}: "
        f"recorded value is {recorded}; {advice}."
    )
