"""Structured narration contract, kept separate from authoritative report facts."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

REPORT_PROMPT_VERSION = "r1-report-writer-2026-10-11"
REPORT_NARRATION_SCHEMA_VERSION = 1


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
    kind: str = "report", *, negotiation: bool = False, chronology: bool = False
) -> dict[str, Any]:
    """A stable strict-output schema; evidence agreement is checked locally."""

    def obj(properties: dict[str, Any]) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }

    block = obj(
        {
            "text": {"type": "string", "maxLength": 4000},
            "evidence": {"type": "array", "items": {"type": "string"}, "minItems": 1},
            "numbers": {
                "type": "array",
                "items": obj(
                    {
                        "reference": {"type": "string"},
                        "path": {"type": "string"},
                        "value": {"type": ["number", "null"]},
                    }
                ),
            },
        }
    )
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
                                    "turn_reference": {"type": "string"},
                                    "response_covered": {"type": "boolean"},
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
    if negotiation:
        turn_schema = schema["properties"]["rounds"]["items"]["properties"]["turns"]["items"]
        turn_schema["properties"]["negotiation_references"] = {
            "type": "array",
            "items": {"type": "string"},
        }
        turn_schema["required"].append("negotiation_references")
    chronology_items = {
        "type": "array",
        "items": obj(
            {
                "reference": {"type": "string"},
                "kind": {"type": "string"},
                "attempt_references": {"type": "array", "items": {"type": "string"}},
                "provenance_references": {"type": "array", "items": {"type": "string"}},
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
    """
    import math

    from .report_validation import reject_secret_fields

    def check(value: Any, schema: dict[str, Any]) -> None:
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
            or ("number" in kinds and type(value) in (int, float) and math.isfinite(value))
        )
        if not valid:
            raise ValueError("Narration schema is invalid.")
        if isinstance(value, dict):
            if set(value) != set(schema["properties"]):
                raise ValueError("Narration sections or fields are missing or unexpected.")
            for key, child in schema["properties"].items():
                check(value[key], child)
        elif isinstance(value, list):
            if len(value) < schema.get("minItems", 0):
                raise ValueError("Narration evidence is missing.")
            for child in value:
                check(child, schema["items"])
        elif isinstance(value, str) and (
            not value.strip() or len(value) > schema.get("maxLength", 10000)
        ):
            raise ValueError("Narration text is empty or exceeds its bound.")

    m4 = packet["source"]["rules_version"] == "M4"
    check(
        data,
        narration_schema(
            kind, negotiation=packet["source"]["rules_version"] in {"M3", "M4"}, chronology=m4
        ),
    )
    reject_secret_fields(data)
    if kind in {"report", "synthesis"} and (stop := packet["coverage"].get("stopping_point")):
        if data["limitations"]["evidence"].count(stop["reference"]) != 1:
            raise ValueError("Partial narration must cite its stopping point once in limitations.")
    coverage = packet["coverage"]["rounds"]
    rows: list[tuple[dict[str, Any], dict[str, Any]]]
    if kind == "chronology_details":
        blocks = []
        rows = []
    elif kind == "round_summary":
        if data["round"] != packet["round"]["round"]:
            raise ValueError("Narration round coverage is incomplete or out of order.")
        blocks = [data["summary"]]
        rows = []
    elif kind == "turn_details":
        blocks = []
        rows = [(data, {"turns": [turn for row in coverage for turn in row["turns"]]})]
    elif kind == "synthesis":
        blocks = [data["overview"], data["appendix"], data["limitations"]]
        rows = []
    else:
        if [row["round"] for row in data["rounds"]] != [row["round"] for row in coverage]:
            raise ValueError("Narration round coverage is incomplete or out of order.")
        blocks = [data["overview"], data["appendix"], data["limitations"]]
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
            raise ValueError("Narration turn or response coverage is incomplete or out of order.")
        if "summary" in row:
            blocks.append(row["summary"])
        for turn in row["turns"]:
            for key in ("explanation", "interpretation"):
                block = turn[key]
                if turn["turn_reference"] not in block["evidence"]:
                    raise ValueError("Narration turn explanation must cite its recorded turn.")
                blocks.append(block)
    if m4 and kind in {"report", "chronology_details"}:
        chronology_rows = (
            [(data["items"], [item for row in coverage for item in row["chronology"]])]
            if kind == "chronology_details"
            else [(row["chronology"], expected["chronology"]) for row, expected in rows]
        )
        for entries, expected_chronology in chronology_rows:
            identities = [
                {
                    key: item[key]
                    for key in ("reference", "kind", "attempt_references", "provenance_references")
                }
                for item in entries
            ]
            if identities != expected_chronology:
                raise ValueError(
                    "Narration scenario or notebook coverage is incomplete or out of order."
                )
            for item in entries:
                for key in ("explanation", "interpretation"):
                    block = item[key]
                    if item["reference"] not in block["evidence"]:
                        raise ValueError(
                            "Narration chronology explanation must cite its recorded stage."
                        )
                    blocks.append(block)
    references = packet["references"]
    for block in blocks:
        if any(reference not in references for reference in block["evidence"]):
            raise ValueError("Narration cites an unknown evidence reference.")
        for claim in block["numbers"]:
            if claim["reference"] not in references:
                raise ValueError("Narration numeric claim cites unknown evidence.")
            entry = references[claim["reference"]]
            value: Any = source if entry["kind"] == "source" else packet["facts"]
            try:
                for pointer in (entry["location"], claim["path"]):
                    if pointer == "":
                        continue
                    if not pointer.startswith("/"):
                        raise ValueError("Invalid numeric pointer.")
                    for part in pointer.split("/")[1:]:
                        key = part.replace("~1", "/").replace("~0", "~")
                        value = (
                            value[int(key)]
                            if isinstance(value, list) and key.isdecimal()
                            else value[key]
                        )
            except (ValueError, KeyError, IndexError, TypeError) as exc:
                raise ValueError("Narration numeric claim has an invalid evidence path.") from exc
            if (
                value is not None and (type(value) not in (int, float) or not math.isfinite(value))
            ) or value != claim["value"]:
                raise ValueError("Narration numeric claim contradicts official evidence.")
