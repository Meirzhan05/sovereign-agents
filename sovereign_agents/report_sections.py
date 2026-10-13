"""Deterministic bounded requests and assembly; no provider effects or world writes."""

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from typing import Any

from .report_narration import (
    LEGACY_REPORT_PROMPT_VERSION,
    NUMERIC_REPORT_PROMPT_VERSION,
    REPORT_PROMPT_VERSION,
    REPORT_SCHEMA_VERSIONS,
    required_output_tokens,
    researcher_packet,
)
from .report_provider import (
    OPENAI_MAX_OUTPUT_TOKENS,
    OpenAIReportNarrator,
    ReportFailure,
    ReportRequest,
    ReportSettings,
)

SECTION_PLAN_VERSION = 2
SUPPORTED_SECTION_PLAN_VERSIONS = (1, SECTION_PLAN_VERSION)
REPAIR_PREFLIGHT = {"errors": ["x" * 160]}
# Plans for the r2 to r6 prompts group coverage against this fixed output target,
# independent of the provider cap, so one request's output (and its request
# timeout: 300 s for new versions, the recorded value for saved ones) stays
# bounded. An indivisible unit may still use the full provider capacity. Saved r1
# plans keep the provider-cap rule (ADR 0012).
PLANNING_OUTPUT_TOKENS = 8_192


def section_plan_version(preview: dict[str, Any]) -> int:
    """New M4 plans scope synthesis; legacy economic versions keep their v1 plan."""
    return SECTION_PLAN_VERSION if preview["source"]["rules_version"] == "M4" else 1


def planning_prompt_version(preview: dict[str, Any]) -> str:
    """The prompt a plan is sized for: a saved version's recorded one, else the current one.

    Request sizes depend on the prompt and schema, so a saved version re-derives
    its plan under its recorded prompt. Previews use the current prompt (r6), and
    a generation plans under its narrator's own prompt
    (``plan_sections(prompt_version=...)``) so that reopening the saved version
    re-derives the same plan. Recorded settings without a known prompt keep the
    r2 sizing they were saved with before r3 existed (ADR 0020). r4 changes the
    instructions and schema text, so its plans are sized and recorded under r4
    while saved r1, r2 and r3 versions keep their own sizing (ADR 0022). r5
    likewise plans under its own instructions and schema text; saved r4 versions
    keep r4 sizing (ADR 0023). r6 adds one instruction and plans under it; saved
    r5 versions keep r5 sizing (ADR 0025).
    """
    settings = preview.get("settings")
    if not isinstance(settings, dict):
        return REPORT_PROMPT_VERSION
    recorded = settings.get("prompt_version")
    if isinstance(recorded, str) and recorded in REPORT_SCHEMA_VERSIONS:
        return recorded
    return NUMERIC_REPORT_PROMPT_VERSION


def validate_section_plan_version(value: Any) -> int:
    if type(value) is not int or value not in SUPPORTED_SECTION_PLAN_VERSIONS:
        raise ValueError("Unsupported saved report section plan version.")
    return value


def plan_sections(
    preview: dict[str, Any],
    settings: ReportSettings,
    *,
    plan_version: int | None = None,
    prompt_version: str | None = None,
) -> list[dict[str, Any]]:
    """Preflight complete requests, with deterministic contiguous turn subdivision.

    Every turn's full fact and observation record belongs to one detail section.
    Summary packets project official outcomes rather than earlier generated prose.
    An indivisible turn, round synopsis or synthesis that cannot fit fails before
    any reservation. Nothing is discarded to force those boundaries to fit.
    """
    plan_version = validate_section_plan_version(
        section_plan_version(preview) if plan_version is None else plan_version
    )
    if prompt_version is None:
        prompt_version = planning_prompt_version(preview)
    fixed_target = prompt_version != LEGACY_REPORT_PROMPT_VERSION
    estimator = OpenAIReportNarrator(
        settings=settings, build_client=False, prompt_version=prompt_version
    )
    packet = researcher_packet(preview)
    m4 = packet["source"]["rules_version"] == "M4"

    def checked(candidate: dict[str, Any], kind: str, grouped: bool) -> None:
        required = required_output_tokens(candidate, kind)
        output_capacity = settings.max_output_tokens or OPENAI_MAX_OUTPUT_TOKENS
        if grouped and fixed_target:
            output_capacity = min(output_capacity, PLANNING_OUTPUT_TOKENS)
        if required > output_capacity:
            raise ReportFailure("Required report coverage exceeds the configured output capacity.")
        estimator.estimate(ReportRequest(candidate, kind=kind))
        estimator.estimate(ReportRequest(candidate, REPAIR_PREFLIGHT, kind))

    def section(
        identity: str, kind: str, candidate: dict[str, Any], *, grouped: bool = False
    ) -> dict[str, Any]:
        checked(candidate, kind, grouped)
        return {
            "section_id": identity,
            "kind": kind,
            "coverage": deepcopy(candidate["coverage"]),
            "packet": candidate,
            "required_output_tokens": required_output_tokens(candidate, kind),
        }

    try:
        return [section("report", "report", packet, grouped=True)]
    except ReportFailure:
        pass
    base = {
        key: deepcopy(value)
        for key, value in packet["facts"].items()
        if key not in {"rounds", "request_audit"}
    }
    # Registered metric/config references and their dependencies are available in
    # every section. Other references travel with the evidence they identify.
    shared = {
        key: deepcopy(value)
        for key, value in packet["references"].items()
        if value["kind"] == "fact" or value["location"] in {"/config", "/turns", "/rounds"}
    }

    def scoped(facts: dict[str, Any], coverage: dict[str, Any]) -> dict[str, Any]:
        references = deepcopy(shared)

        def gather(value: Any) -> None:
            if isinstance(value, str) and value in packet["references"]:
                references[value] = deepcopy(packet["references"][value])
            elif isinstance(value, dict):
                for child in value.values():
                    gather(child)
            elif isinstance(value, list):
                for child in value:
                    gather(child)

        gather(facts)
        gather(coverage)
        return {
            **{
                key: deepcopy(value)
                for key, value in packet.items()
                if key not in {"facts", "references", "coverage"}
            },
            "facts": facts,
            "references": references,
            "coverage": coverage,
        }

    plan: list[dict[str, Any]] = []
    accepted: list[dict[str, Any]] = []

    def compact_coverage(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not m4:
            return deepcopy(entries)
        return [
            {
                "section_id": entry["section_id"],
                "coverage_digest": hashlib.sha256(
                    json.dumps(entry["coverage"], sort_keys=True, separators=(",", ":")).encode()
                ).hexdigest(),
                "round": entry["coverage"]["rounds"][0]["round"],
                "turn_count": len(entry["coverage"]["rounds"][0]["turns"]),
                "chronology_count": len(entry["coverage"]["rounds"][0]["chronology"]),
            }
            for entry in entries
        ]

    synopses = []
    for row, cover in zip(packet["facts"]["rounds"], packet["coverage"]["rounds"], strict=True):
        number = row["round"]
        synopsis = {
            key: deepcopy(value)
            for key, value in row.items()
            if key != "turns" and (not m4 or key != "chronology")
        }
        synopsis["turns"] = [
            {key: deepcopy(value) for key, value in turn.items() if key != "knowledge"}
            for turn in row["turns"]
        ]
        if m4:
            synopsis["chronology"] = [
                {
                    key: deepcopy(value)
                    for key, value in item.items()
                    if key not in {"attempts", "provenance", "notebook"}
                }
                for item in row["chronology"]
            ]
        synopses.append(synopsis)
        start = 0
        while start < len(row["turns"]):
            chosen = None
            for end in range(start + 1, len(row["turns"]) + 1):
                detail_row = {**deepcopy(row), "turns": deepcopy(row["turns"][start:end])}
                if m4:
                    detail_row["chronology"] = []
                observations = {
                    observation["reference"]
                    for turn in detail_row["turns"]
                    for observation in turn["knowledge"]["country_observations"]
                }
                audit = [
                    deepcopy(entry)
                    for entry in packet["facts"]["request_audit"]
                    if f"{entry['reference']}/observation" in observations
                ]
                candidate = scoped(
                    {**deepcopy(base), "rounds": [detail_row], "request_audit": audit},
                    {
                        "rounds": [
                            {
                                "round": number,
                                "turns": deepcopy(cover["turns"][start:end]),
                                **({"chronology": []} if m4 else {}),
                            }
                        ]
                    },
                )
                try:
                    chosen = section(
                        f"turns-{number:04d}-{start:04d}",
                        "turn_details",
                        candidate,
                        grouped=end > start + 1,
                    )
                except ReportFailure:
                    if chosen is None:
                        raise
                    break
            assert chosen is not None
            plan.append(chosen)
            accepted.append({"section_id": chosen["section_id"], "coverage": chosen["coverage"]})
            start += len(chosen["coverage"]["rounds"][0]["turns"])
        if m4:
            start = 0
            while start < len(row["chronology"]):
                chosen = None
                for end in range(start + 1, len(row["chronology"]) + 1):
                    detail_row = {
                        **deepcopy(row),
                        "turns": [],
                        "chronology": deepcopy(row["chronology"][start:end]),
                    }
                    attempts = {
                        attempt["reference"]
                        for item in detail_row["chronology"]
                        for attempt in item.get("attempts", [])
                    }
                    audit = [
                        deepcopy(entry)
                        for entry in packet["facts"]["request_audit"]
                        if entry["reference"] in attempts
                    ]
                    candidate = scoped(
                        {**deepcopy(base), "rounds": [detail_row], "request_audit": audit},
                        {
                            "rounds": [
                                {
                                    "round": number,
                                    "turns": [],
                                    "chronology": deepcopy(cover["chronology"][start:end]),
                                }
                            ]
                        },
                    )
                    try:
                        chosen = section(
                            f"chronology-{number:04d}-{start:04d}",
                            "chronology_details",
                            candidate,
                            grouped=end > start + 1,
                        )
                    except ReportFailure:
                        if chosen is None:
                            raise
                        break
                assert chosen is not None
                plan.append(chosen)
                accepted.append(
                    {"section_id": chosen["section_id"], "coverage": chosen["coverage"]}
                )
                start += len(chosen["coverage"]["rounds"][0]["chronology"])
        summary = scoped(deepcopy(base), {"rounds": []})
        summary["round"] = synopsis
        # References used in the synopsis are full registered frozen identities.
        summary["references"] = scoped({"round": synopsis}, {"rounds": []})["references"]
        summary["accepted_coverage"] = compact_coverage(
            [
                deepcopy(entry)
                for entry in accepted
                if entry["coverage"]["rounds"][0]["round"] == number
            ]
        )
        plan.append(section(f"round-{number:04d}", "round_summary", summary))
    synthesis = scoped(deepcopy(base), {"rounds": []})
    if "stopping_point" in packet["coverage"]:
        synthesis["coverage"]["stopping_point"] = deepcopy(packet["coverage"]["stopping_point"])
    synthesis["official_round_outcomes"] = [
        {
            key: deepcopy(value)
            for key, value in row.items()
            if key != "turns" and (not m4 or key != "chronology")
        }
        for row in synopses
    ]
    if m4:
        for outcome, row in zip(synthesis["official_round_outcomes"], synopses, strict=True):
            outcome["chronology_counts"] = {
                "scenario_events": sum(
                    item["kind"] == "scenario_event" for item in row["chronology"]
                ),
                **{
                    status: sum(item.get("status") == status for item in row["chronology"])
                    for status in ("accepted", "failed", "pending")
                },
            }
    synthesis["accepted_coverage"] = compact_coverage(accepted)
    synthesis["references"] = scoped(
        {
            "outcomes": synthesis["official_round_outcomes"],
            # v1 gathered discarded full coverage before publishing digests. Its exact
            # packets remain reproducible for saved reports; new M4 packets scope the
            # registry to the coverage actually supplied to this request.
            "accepted": synthesis["accepted_coverage"] if m4 and plan_version == 2 else accepted,
        },
        synthesis["coverage"],
    )["references"]
    plan.append(section("synthesis", "synthesis", synthesis))
    return plan


def assemble_narration(sections: list[dict[str, Any]], packet: dict[str, Any]) -> dict[str, Any]:
    """Assemble schema1 only after every planned section has been accepted."""
    if any(section["state"] != "accepted" for section in sections):
        raise ValueError("All narration sections must be accepted before publication.")
    if len(sections) == 1 and sections[0]["kind"] == "report":
        return deepcopy(sections[0]["narration"])
    turns = {
        turn["turn_reference"]: deepcopy(turn)
        for section in sections
        if section["kind"] == "turn_details"
        for turn in section["narration"]["turns"]
    }
    summaries = {
        section["narration"]["round"]: deepcopy(section["narration"]["summary"])
        for section in sections
        if section["kind"] == "round_summary"
    }
    chronology = {
        item["reference"]: deepcopy(item)
        for section in sections
        if section["kind"] == "chronology_details"
        for item in section["narration"]["items"]
    }
    result = deepcopy(sections[-1]["narration"])
    result["rounds"] = [
        {
            "round": row["round"],
            "summary": summaries[row["round"]],
            "turns": [turns[turn["turn_reference"]] for turn in row["turns"]],
            **(
                {"chronology": [chronology[item["reference"]] for item in row["chronology"]]}
                if "chronology" in row
                else {}
            ),
        }
        for row in packet["coverage"]["rounds"]
    ]
    return dict(result)
