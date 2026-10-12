"""Frozen M4 notebook evidence; never sent back to country models."""

from __future__ import annotations

from copy import deepcopy
from typing import Any


def add_notebook_evidence(
    facts: dict[str, Any], references: dict[str, Any], source: dict[str, Any], digest: str
) -> None:
    def reference(location: str) -> str:
        identity = f"sha256:{digest}#{location}"
        references[identity] = {"kind": "source", "location": location}
        return identity

    catalog: dict[tuple[str, str], list[str]] = {}
    witnessed_values: dict[tuple[str, str], Any] = {}

    def link(country: str, evidence_id: str, location: str, value: Any) -> None:
        # One earliest witnessed projection is sufficient. Later requests can
        # inherit its ID, but researcher-only engine records are not witnesses.
        key = country, evidence_id
        if key not in catalog:
            catalog[key] = [reference(location)]
            witnessed_values[key] = deepcopy(value)

    for index, request in enumerate(source["requests"]):
        observation = request.get("observation")
        if request["stage"] != "revise_notebook" or not isinstance(observation, dict):
            continue
        country = request["country"]
        own = observation["current_own_facts"]
        link(country, own["evidence_id"], f"/requests/{index}/observation/current_own_facts", own)
        for position, interaction in enumerate(observation["recent_interactions"]):
            link(
                country,
                interaction["evidence_id"],
                f"/requests/{index}/observation/recent_interactions/{position}",
                interaction,
            )
        for position, fact in enumerate(observation["own_observed_facts"]):
            link(
                country,
                fact["evidence_id"],
                f"/requests/{index}/observation/own_observed_facts/{position}",
                fact,
            )

    revisions = source.get("notebook_revisions", [])
    queue = source.get("notebook_queue", [])
    rows = {row["round"]: row for row in facts["rounds"]}
    stages = []
    for items, collection in ((revisions, "notebook_revisions"), (queue, "notebook_queue")):
        for index, item in enumerate(items):
            accepted = collection == "notebook_revisions"
            attempts = []
            observed_ids = []
            for request_index, request in enumerate(source["requests"]):
                if (
                    request["stage"] != "revise_notebook"
                    or request.get("operation_id") != item["operation_id"]
                ):
                    continue
                observation = request.get("observation")
                attempts.append(
                    {
                        "reference": reference(f"/requests/{request_index}"),
                        **{
                            key: deepcopy(request.get(key))
                            for key in (
                                "status",
                                "repair",
                                "model",
                                "usage",
                                "message",
                                "category",
                                "retryable",
                                "observation",
                                "result",
                            )
                        },
                        "committed_output": accepted
                        and item["request_index"] == request_index
                        and request.get("result") == item["notebook"],
                    }
                )
                if isinstance(observation, dict):
                    observed_ids.extend(observation["observable_evidence_ids"])
            status = "accepted" if accepted else "failed" if attempts else "pending"
            current = attempts[-1]["observation"] if attempts else None
            inline_ids = set()
            if isinstance(current, dict):
                inline_ids = {
                    current["current_own_facts"]["evidence_id"],
                    *(item["evidence_id"] for item in current["recent_interactions"]),
                    *(item["evidence_id"] for item in current["own_observed_facts"]),
                }
            stage = {
                "kind": "notebook_revision",
                "reference": reference(f"/{collection}/{index}"),
                **{key: deepcopy(item[key]) for key in ("country", "trigger", "operation_id")},
                "status": status,
                "version": item.get("version"),
                "notebook": deepcopy(item.get("notebook")),
                "attempts": attempts,
                "provenance": [
                    {
                        "evidence_id": evidence_id,
                        "source_references": deepcopy(
                            catalog.get((item["country"], evidence_id), [])
                        ),
                        "inherited_observation": deepcopy(
                            witnessed_values.get((item["country"], evidence_id))
                        )
                        if evidence_id not in inline_ids
                        else None,
                    }
                    for evidence_id in dict.fromkeys(observed_ids)
                ],
            }
            stages.append(stage)
            rows[item["trigger"]["round"]]["chronology"].append(stage)
    for row in facts["rounds"]:

        def chronology_order(item: dict[str, Any]) -> tuple[int, int]:
            if item["kind"] == "scenario_event":
                return -1, 0
            evidence_id = item["trigger"]["evidence_id"]
            position = (
                int(evidence_id.split(":")[1])
                if evidence_id.startswith("interaction:")
                else len(source["turns"]) + 1
            )
            first = next(
                (
                    index
                    for index, request in enumerate(source["requests"])
                    if request.get("operation_id") == item["operation_id"]
                ),
                len(source["requests"]),
            )
            return position, first

        row["chronology"].sort(key=chronology_order)
    facts["counts"].update(
        scenario_events=sum(event["type"] == "scenario_event" for event in source["events"]),
        notebook_stages=len(stages),
        notebook_revisions=sum(item["status"] == "accepted" for item in stages),
        notebook_attempts=sum(len(item["attempts"]) for item in stages),
        notebook_failed_stages=sum(item["status"] == "failed" for item in stages),
        notebook_pending_stages=sum(item["status"] == "pending" for item in stages),
    )
    facts["notebook_summary"] = {
        country: {
            "versions": sum(item["country"] == country for item in revisions),
            "latest_reference": next(
                (
                    stage["reference"]
                    for stage in reversed(stages)
                    if stage["country"] == country and stage["status"] == "accepted"
                ),
                None,
            ),
        }
        for country in source["countries"]
    }
    if queue and facts["stopping_point"] is not None:
        pending = next(
            stage for stage in stages if stage["operation_id"] == queue[0]["operation_id"]
        )
        facts["stopping_point"].update(
            reference=pending["reference"],
            notebook_country=pending["country"],
            trigger_round=pending["trigger"]["round"],
            notebook_trigger=deepcopy(pending["trigger"]),
        )
    if "event_seed_reuse" in source["config"]:
        facts["scenario"]["event_seed_reuse"] = source["config"]["event_seed_reuse"]
    facts["definitions"]["notebooks"] = (
        "Country notebooks are recorded nonbinding beliefs and plans, not established facts. "
        "Evidence provenance certifies observability only; it does not certify a country's claim, "
        "prove strategy changed, or establish a causal notebook effect. Current state and objectives take precedence."
    )
