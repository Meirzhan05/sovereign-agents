"""Application-controlled, local-only report and evidence packages."""

from __future__ import annotations

import hashlib
import html
import io
import json
import string
from lzma import LZMAError
from typing import Any, Callable
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, ZipFile, ZipInfo
from zlib import error as ZlibError

from .trace import encode_trace
from .versions import M4_SCHEMA_VERSIONS, WORLD_SCHEMA_VERSIONS

# Only these codecs are decoded; a corrupt member of any other codec is never opened.
_ACCEPTED_COMPRESSION = frozenset({ZIP_STORED, ZIP_DEFLATED})

# Format 1 inlined facts, references and section packets in report.json; format 2
# (ADR 0021) stores their digests. New exports write format 2; both still read.
EXPORT_SCHEMA_VERSION = 2
_READABLE_EXPORT_VERSIONS = frozenset({1, EXPORT_SCHEMA_VERSION})
# Uncompressed bound on a portable package, checked before any entry is decoded.
MAX_PACKAGE_BYTES = 128_000_000


class PackageTooLarge(ValueError):
    """A verified report whose portable package would exceed the read bound."""


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)


def _literal(value: Any) -> str:
    """Escape all CommonMark punctuation, including GFM bare-link punctuation."""
    return "".join("\\" + char if char in string.punctuation else char for char in str(value))


def _is_m4(facts: dict[str, Any], source: dict[str, Any]) -> bool:
    """Identify the additive M4 fact contract without changing legacy rendering."""
    return facts.get("fact_contract_version") == "m4-report-facts-1" or source.get(
        "schema_version"
    ) in M4_SCHEMA_VERSIONS


def _write_reference(
    writer: "_Writer",
    label: str,
    reference: Any,
    value: Any,
    targets: dict[str, str],
) -> None:
    """Write an evidence link when the reference is registered, then its value."""
    if isinstance(reference, str) and reference in targets:
        writer.link(f"{label}: {reference}", targets[reference])
    else:
        writer.paragraph(f"{label}: reference unavailable")
    writer.data(label, value)


def _write_reference_links(
    writer: "_Writer", label: str, references: Any, targets: dict[str, str]
) -> None:
    if not isinstance(references, list):
        return
    for reference in references:
        if isinstance(reference, str) and reference in targets:
            writer.link(f"{label}: {reference}", targets[reference])


def _write_m4_chronology(
    writer: "_Writer",
    chronology: Any,
    targets: dict[str, str],
    story: Any = None,
) -> None:
    """Render bounded event/notebook evidence with facts and prose separated."""
    if not isinstance(chronology, list):
        return
    writer.heading("M4 chronological evidence", 4)
    story_by_reference = {
        item.get("reference"): item
        for item in (story if isinstance(story, list) else [])
        if isinstance(item, dict) and isinstance(item.get("reference"), str)
    }
    for item in chronology:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind", "evidence")).replace("_", " ").title()
        reference = item.get("reference")
        writer.details(f"{kind} · {reference or 'unreferenced'}")
        if item.get("kind") == "scenario_event":
            _write_reference(
                writer, "Recorded scenario event", reference, item.get("value"), targets
            )
            writer.paragraph(
                "This is an engine-recorded condition change. The event record does not establish a causal effect."
            )
        elif item.get("kind") == "notebook_revision":
            writer.data(
                "Notebook revision status",
                {
                    key: item.get(key)
                    for key in (
                        "country",
                        "trigger",
                        "operation_id",
                        "status",
                        "version",
                    )
                    if key in item
                },
            )
            _write_reference(
                writer, "Recorded notebook revision", reference, item.get("notebook"), targets
            )
            if "attempts" in item:
                writer.data("Notebook request attempts", item.get("attempts"))
                _write_reference_links(
                    writer,
                    "Notebook attempt evidence",
                    [
                        attempt.get("reference")
                        for attempt in item.get("attempts", [])
                        if isinstance(attempt, dict)
                    ],
                    targets,
                )
            elif "attempt_references" in item:
                writer.data("Notebook request attempt references", item.get("attempt_references"))
                _write_reference_links(
                    writer, "Notebook attempt evidence", item.get("attempt_references"), targets
                )
            if "provenance" in item:
                writer.data("Notebook evidence provenance", item.get("provenance"))
                _write_reference_links(
                    writer,
                    "Notebook provenance evidence",
                    [
                        reference
                        for link in item.get("provenance", [])
                        if isinstance(link, dict)
                        for reference in link.get("source_references", [])
                    ],
                    targets,
                )
            elif "provenance_references" in item:
                writer.data("Notebook provenance references", item.get("provenance_references"))
                _write_reference_links(
                    writer,
                    "Notebook provenance evidence",
                    item.get("provenance_references"),
                    targets,
                )
            writer.paragraph(
                "Notebook beliefs and plans are the country's recorded claims; they are not engine facts or proof that a strategy changed because of this event."
            )
        else:
            _write_reference(
                writer, "Recorded M4 evidence", reference, item.get("value", item), targets
            )
        story_item = story_by_reference.get(reference)
        if isinstance(story_item, dict):
            explanation = story_item.get("explanation")
            interpretation = story_item.get("interpretation")
            if explanation:
                writer.heading("Writer explanation of recorded facts", 5)
                if isinstance(explanation, dict) and "text" in explanation:
                    writer.block(explanation, targets)
                else:
                    writer.paragraph(str(explanation))
            if interpretation:
                writer.heading("Writer interpretation (human review)", 5)
                if isinstance(interpretation, dict) and "text" in interpretation:
                    writer.block(interpretation, targets)
                else:
                    writer.paragraph(str(interpretation))
        writer.end_details()


def _write_m4_metrics(writer: "_Writer", metrics: Any) -> None:
    """Include M4 adaptation windows without collapsing unavailable samples."""
    if not isinstance(metrics, dict):
        return
    adaptation = metrics.get("adaptation")
    if not isinstance(adaptation, dict):
        return
    writer.heading("M4 adaptation evidence", 3)
    writer.paragraph(str(adaptation.get("interpretation", "Descriptive evidence only.")))
    writer.paragraph(
        str(
            adaptation.get("objective_scope", "Physical needs and preference utility are separate.")
        )
    )
    for comparison in adaptation.get("event_comparisons", []):
        if not isinstance(comparison, dict):
            continue
        event = comparison.get("event", {})
        writer.details(
            f"Event {event.get('id', 'unknown')} · round {event.get('round', '?')} · "
            f"{'available' if comparison.get('comparison_available') else 'comparison unavailable'}"
        )
        writer.data("Recorded event", event)
        for label in ("before", "after"):
            window = comparison.get(label)
            if isinstance(window, dict):
                writer.data(
                    f"{label.title()} four-round window",
                    {
                        key: window.get(key)
                        for key in (
                            "requested_rounds",
                            "included_rounds",
                            "missing_rounds",
                            "available",
                            "forecast_count",
                            "selection_gap_count",
                            "final_settlement_count",
                            "trade_attempt_count",
                            "needs",
                            "fulfillment",
                            "forecast_error",
                            "mean_selection_gap",
                        )
                        if key in window
                    },
                )
        writer.data("Overlapping events", comparison.get("other_events", []))
        writer.data("Descriptive change", comparison.get("comparison", {}))
        writer.end_details()


class _Writer:
    def __init__(self, format: str, version: int | None = None) -> None:
        self.html = format == "html"
        # Format 1 also escaped quotes in text content. Every escaped HTML value is
        # element text, never an attribute, so format 2 leaves quotes literal.
        self.quote = (EXPORT_SCHEMA_VERSION if version is None else version) < 2
        self.parts: list[str] = []

    def _escape(self, text: str) -> str:
        return html.escape(text, quote=self.quote)

    def heading(self, title: str, level: int, identity: str | None = None) -> None:
        if self.html:
            anchor = f' id="{identity}"' if identity else ""
            self.parts.append(f"<h{level}{anchor}>{self._escape(title)}</h{level}>")
        else:
            self.parts.append(f"{'#' * level} {_literal(title)}\n")

    def paragraph(self, text: Any) -> None:
        self.parts.append(
            f'<p class="prose">{self._escape(str(text))}</p>' if self.html else _literal(text) + "\n"
        )

    def link(self, label: str, target: str) -> None:
        # Targets are created by the application; model strings never become URLs.
        self.parts.append(
            f'<p><a href="{target}">{self._escape(label)}</a></p>'
            if self.html
            else f"[{_literal(label)}]({target})\n"
        )

    def data(self, title: str, value: Any) -> None:
        self.heading(title, 4)
        self.parts.append(
            f"<pre>{self._escape(_json(value))}</pre>"
            if self.html
            # Split on LF only: str.splitlines() also breaks JSON strings that hold
            # U+2028, U+2029 or U+0085, which json.dumps does not escape.
            else "\n".join("    " + line for line in _json(value).split("\n")) + "\n"
        )

    def details(self, title: str, identity: str | None = None) -> None:
        if self.html:
            anchor = f' id="{identity}"' if identity else ""
            self.parts.append(f"<details{anchor}><summary>{self._escape(title)}</summary>")
        else:
            self.heading(title, 3)

    def end_details(self) -> None:
        if self.html:
            self.parts.append("</details>")

    def table(self, headers: list[str], rows: list[list[Any]]) -> None:
        if self.html:
            self.parts.append("<div class=table-scroll><table><thead><tr>")
            self.parts.extend(f"<th scope=col>{self._escape(title)}</th>" for title in headers)
            self.parts.append("</tr></thead><tbody>")
            for row in rows:
                self.parts.append("<tr>")
                self.parts.extend(f"<td>{self._escape(str(value))}</td>" for value in row)
                self.parts.append("</tr>")
            self.parts.append("</tbody></table></div>")
        else:
            self.parts.append("| " + " | ".join(_literal(title) for title in headers) + " |")
            self.parts.append("| " + " | ".join("---" for _ in headers) + " |")
            self.parts.extend(
                "| " + " | ".join(_literal(value).replace("\n", " ") for value in row) + " |"
                for row in rows
            )
            self.parts.append("")

    def block(self, block: dict[str, Any], targets: dict[str, str]) -> None:
        self.paragraph(block["text"])
        for reference in block["evidence"]:
            self.link("Evidence: " + reference, targets[reference])
        if block["numbers"]:
            self.data("Validated numeric claims", block["numbers"])

    def document(self, title: str, navigation: list[tuple[str, str]]) -> str:
        body = "\n".join(self.parts)
        if not self.html:
            return body
        nav = " ".join(
            f'<a href="#{identity}">{self._escape(label)}</a>' for identity, label in navigation
        )
        return (
            '<!doctype html><html lang="en"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width, initial-scale=1">'
            '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; '
            "style-src 'unsafe-inline'; img-src 'none'; base-uri 'none'; form-action 'none'\">"
            f"<title>{self._escape(title)}</title><style>"
            "body{font:17px/1.55 system-ui,sans-serif;color:#16252f;background:#fcfcfa;"
            "max-width:76rem;margin:auto;padding:2rem}a{color:#145c92}"
            "a:focus-visible,summary:focus-visible{outline:3px solid #cf7414;outline-offset:3px}"
            "nav{display:flex;gap:1rem;flex-wrap:wrap;border-bottom:1px solid #cbd3d6;"
            "padding-bottom:1rem}details{margin:1rem 0;padding:1rem;border:1px solid #cbd3d6}"
            "summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;"
            "background:#f0f3f2;padding:1rem;font-size:.85rem}.prose{white-space:pre-wrap;"
            "overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}th,td{"
            "text-align:left;border-bottom:1px solid #cbd3d6;padding:.6rem}.table-scroll{"
            "overflow:auto}h2{margin-top:2rem}@media(max-width:600px){body{padding:1rem}}"
            '</style></head><body><a href="#main">Skip to report content</a>'
            f'<nav aria-label="Report navigation">{nav}</nav><main id="main">'
            f"{body}</main></body></html>"
        )


def _render(
    report: dict[str, Any], format: str, targets: dict[str, str], version: int
) -> str:
    writer = _Writer(format, version)
    facts, narration, source = report["facts"], report["narration"], report["source"]
    m4 = _is_m4(facts, source)
    navigation = [("overview", "Overview")]
    navigation.extend((f"round-{row['round']}", f"Round {row['round']}") for row in facts["rounds"])
    navigation.extend(
        [("outcomes", "Outcomes"), ("appendix", "Technical appendix"), ("evidence", "Evidence")]
    )
    writer.heading("Sovereign Agents recorded episode report", 1)
    writer.paragraph(
        f"Report version: {report['report_id']}. Report state: {report['state']}. "
        f"Source: {'complete' if source['complete'] else 'partial'}; source status: {source['status']}. "
        f"Rules: {source['rules_version']}; run: {source['run_id']}."
    )
    writer.paragraph(
        "Simplified synthetic quantities; the countries are real. Generated interpretations "
        "require human review."
        if source.get("schema_version") in WORLD_SCHEMA_VERSIONS
        else "Synthetic resource-trading world. Country names are case-study labels, not "
        "calibrated government models. Generated interpretations require human review."
    )
    writer.heading("Overview", 2, "overview")
    writer.block(narration["overview"], targets)
    if m4:
        writer.data("M4 scenario", facts.get("scenario", facts.get("config", {}).get("scenario")))
        writer.data("M4 completion", facts.get("completion", {}))
    writer.table(
        ["Committed choices", "Offers", "HOLD", "Acceptances", "Rejections", "Executions"],
        [
            [
                facts["counts"][key]
                for key in (
                    "committed_choices",
                    "offers",
                    "holds",
                    "acceptances",
                    "rejections",
                    "executions",
                )
            ]
        ],
    )
    if "investments" in facts["counts"]:
        writer.table(
            ["Domestic investment purchases", "Credits spent on investment"],
            [[facts["counts"]["investments"], facts["totals"]["investment_cost"]]],
        )
    if "counteroffers" in facts["counts"]:
        writer.table(
            ["Counteroffers", "Final counter responses", "Final acceptances", "Final rejections"],
            [
                [
                    facts["counts"][key]
                    for key in (
                        "counteroffers",
                        "final_responses",
                        "final_acceptances",
                        "final_rejections",
                    )
                ]
            ],
        )
    writer.table(
        ["Measurement window", "Needs met", "Execution forecast error", "Eligible offers"],
        [
            [
                label,
                row.get("overall_fulfillment", row.get("energy_fulfillment")),
                row["forecast_error"],
                row["forecast_count"],
            ]
            for label, row in (
                ("First four", facts["metrics"]["early"]),
                ("Configured final four", facts["metrics"]["late"]),
            )
        ],
    )
    writer.paragraph(
        f"Within-run comparison: {facts['metrics']['joint_status']}. None means unavailable."
    )
    if m4:
        _write_m4_metrics(writer, facts.get("metrics"))
        if isinstance(facts.get("notebook_revisions"), list):
            _write_m4_chronology(writer, facts["notebook_revisions"], targets)
    for row, story in zip(facts["rounds"], narration["rounds"], strict=True):
        number = row["round"]
        writer.heading(
            f"Round {number} · {'complete' if row['complete'] else 'unfinished'}",
            2,
            f"round-{number}",
        )
        writer.block(story["summary"], targets)
        writer.details(f"Round {number}: chronological details")
        writer.data("Opening state before production", row["opening"])
        if "investment_events" in row:
            writer.data("Investment purchases and maturity", row["investment_events"])
            writer.paragraph("Due investments mature before this round's production.")
        writer.data("Production", row["production"])
        if m4:
            writer.data(
                "Production components: underlying and purchased",
                row.get("production_components", {}),
            )
            writer.data(
                "Actual needs and current soft-buffer objective",
                row.get("objectives", {}),
            )
            _write_m4_chronology(
                writer,
                row.get("chronology", []),
                targets,
                story.get("chronology") if isinstance(story, dict) else None,
            )
        for index, (turn, turn_story) in enumerate(
            zip(row["turns"], story["turns"], strict=True), 1
        ):
            action = (turn["choice"] or {}).get("action_id", "No committed choice")
            writer.details(f"Turn {index} · {turn['actor']} · {action}")
            writer.link("Frozen primary turn: " + turn["reference"], targets[turn["reference"]])
            writer.data(
                "Committed forecast vector and offer/payoff terms",
                {
                    "forecasts": turn["forecasts"],
                    "offers": turn["offers"],
                    "forecast_committed": turn["forecast_committed"],
                },
            )
            writer.data(
                "Choice, recipient response and actual settlement",
                {
                    key: turn[key]
                    for key in ("choice", "response", "offer", "executed", "transfer", "commitment")
                },
            )
            if turn.get("action_kind") == "investment":
                writer.data(
                    "Domestic investment purchase and finite horizon",
                    {
                        "investment": turn["investment"],
                        "horizon": turn["investment_horizon"],
                    },
                )
                writer.paragraph(
                    "Domestic investment has no recipient response or immediate trade selection gap. "
                    "Potential future output is not guaranteed consumption or payoff."
                )
            else:
                writer.paragraph(
                    "Acceptance is separate from executed settlement; pending fields are unavailable."
                )
            writer.data(
                "Same-state numerical reference (not executed) and forecast score",
                {"comparator": turn["comparator"], "forecast_error": turn["forecast_error"]},
            )
            writer.data(
                "Recorded country explanations; engine text is separately attributed",
                turn["explanations"],
            )
            writer.paragraph("Forecast rationale: unavailable. Private reasoning: unavailable.")
            if turn.get("negotiation_stages"):
                writer.heading("Bilateral negotiation chronology", 4)
                for stage in turn["negotiation_stages"]:
                    writer.details(stage["stage"].replace("_", " ").capitalize())
                    writer.link("Frozen stage: " + stage["reference"], targets[stage["reference"]])
                    writer.data("Recorded stage", stage["value"])
                    writer.end_details()
                writer.data(
                    "Original execution forecast target",
                    {
                        "original_executed": turn["original_executed"],
                        "probability": turn["chosen_probability"],
                        "forecast_error": turn["forecast_error"],
                    },
                )
                writer.paragraph(
                    "Final settlement uses the final terms. Forecast error and the numerical reference "
                    "concern direct execution of the original offer and its original menu; they do not "
                    "grade the entire bargaining policy."
                )
            writer.heading("Writer explanation of recorded facts", 4)
            writer.block(turn_story["explanation"], targets)
            writer.heading("Writer interpretation (human review)", 4)
            writer.block(turn_story["interpretation"], targets)
            writer.data(
                "Contemporaneous country observations", turn["knowledge"]["country_observations"]
            )
            writer.data(
                "Researcher-only state (not supplied to country models)",
                {
                    "before": turn["knowledge"]["researcher_before"],
                    "after": turn["knowledge"]["researcher_after"],
                },
            )
            writer.end_details()
        writer.data("Consumption and shortages", row["consumption"])
        writer.data("Closing state", row["closing"])
        if not row["complete"]:
            writer.paragraph(
                "This unfinished round has no completed consumption, shortages or closing state."
            )
        writer.end_details()
    writer.heading("Final outcomes" if source["complete"] else "Partial outcomes", 2, "outcomes")
    if not source["complete"]:
        writer.data("Recorded stopping point; final results unavailable", facts["stopping_point"])
    discards = source.get("schema_version") in WORLD_SCHEMA_VERSIONS
    writer.table(
        ["Country", "Needs met", "Consumed", "Shortfall"]
        + (["Discarded"] if discards else [])
        + ["Reserves", "Credits"],
        [
            [
                code,
                row["overall_fulfillment"],
                _json(row["consumed"]),
                _json(row["shortfall"]),
                *([_json(row["discarded"])] if discards else []),
                _json(row["reserves"]),
                row["credits"],
            ]
            for code, row in facts["totals"]["per_country"].items()
        ],
    )
    writer.data("Whole-recording totals", facts["totals"])
    if m4:
        writer.data(
            "Actual needs and preference utility",
            {
                "needs_by_country": {
                    code: value.get("needs")
                    for code, value in facts["totals"].get("per_country", {}).items()
                    if isinstance(value, dict) and "needs" in value
                },
                "reserve_weights": {
                    code: value.get("reserve_weights")
                    for code, value in facts.get("current_state", {}).items()
                    if isinstance(value, dict) and "reserve_weights" in value
                },
                "note": "Physical needs and shortages are separate from preference-dependent trade utility.",
            },
        )
    writer.heading("Technical appendix", 2, "appendix")
    writer.block(narration["appendix"], targets)
    for definition in facts["definitions"].values():
        writer.paragraph(definition)
    writer.data("Official evaluator metrics and denominators", facts["metrics"])
    writer.data("Recorded rules and configuration", facts["config"])
    writer.data(
        "Model and reporting provenance",
        {
            "country_model": facts["model_id"],
            "returned_country_models": facts["returned_models"],
            "recording_metadata": facts["recording_metadata"],
            "report_settings": report.get("settings"),
            "report_created_at": report["created_at"],
            "source": source,
        },
    )
    writer.data(
        "Reporting attempts, estimates and unknown usage",
        {
            "estimates": report.get("estimates"),
            "attempts": report.get("attempts"),
            "error": report.get("error"),
        },
    )
    writer.data("Recorded country request attempts", facts["request_audit"])
    writer.heading("Limitations", 2)
    writer.block(narration["limitations"], targets)
    writer.paragraph(
        "Automated schema, coverage, reference and numeric checks cannot prove every interpretation."
    )
    writer.heading("Frozen evidence", 2, "evidence")
    writer.paragraph(
        "All citations below use local files. Extract the whole package before opening it."
    )
    writer.link("Exact original recording", "source.json")
    writer.link("Canonical saved report and narration", "report.json")
    writer.link("Authoritative facts", "facts.json")
    writer.link("Package SHA-256 manifest", "manifest.json")
    for reference, target in targets.items():
        writer.link(reference, target)
    return writer.document("Sovereign Agents episode report", navigation)


def _evidence_digest(value: Any) -> str:
    """The digest saved report storage uses for frozen evidence (ADR 0016)."""
    return hashlib.sha256(encode_trace(value).encode("utf-8")).hexdigest()


def _portable_report(report: dict[str, Any], version: int) -> dict[str, Any]:
    """The packaged ``report.json``: format 2 references frozen evidence by digest.

    Facts, references and section packets are re-derived from ``source.json`` on
    reading. ``facts.json`` remains the single packaged copy of the facts.
    """
    if version == 1:
        return report
    portable = {
        key: value
        for key, value in report.items()
        if key not in {"facts", "references", "sections"}
    }
    portable["facts_sha256"] = _evidence_digest(report["facts"])
    portable["references_sha256"] = _evidence_digest(report["references"])
    if "sections" in report:
        portable["sections"] = [
            {
                **{key: value for key, value in row.items() if key != "packet"},
                "packet_sha256": _evidence_digest(row["packet"]),
            }
            for row in report["sections"]
        ]
    return portable


def _package_files(
    report: dict[str, Any], source: bytes, format: str, version: int = EXPORT_SCHEMA_VERSION
) -> dict[str, bytes]:
    """Build every file of the deterministic package for one saved version."""
    # Render from the canonical JSON form of the report, so a package read back
    # and re-derived from its own report.json reproduces the same rendered bytes.
    report = json.loads(_json(report))
    original = json.loads(source)
    evidence = {}
    for reference, entry in report["references"].items():
        value = original if entry["kind"] == "source" else report["facts"]
        for part in entry["location"].split("/")[1:]:
            key = part.replace("~1", "/").replace("~0", "~")
            value = value[int(key)] if isinstance(value, list) else value[key]
        evidence[reference] = {**entry, "value": value}
    extension = "html" if format == "html" else "md"
    targets = {
        reference: f"evidence/{index:04d}.{extension}"
        for index, reference in enumerate(evidence, 1)
    }
    files = {
        "source.json": source,
        "report.json": _json(_portable_report(report, version)).encode(),
        "facts.json": _json(report["facts"]).encode(),
    }
    files[f"report.{extension}"] = _render(report, format, targets, version).encode()
    for reference, excerpt in evidence.items():
        writer = _Writer(format, version)
        writer.heading("Frozen evidence excerpt", 1, "evidence")
        writer.paragraph(reference)
        writer.paragraph("Source SHA-256: " + report["source"]["digest"])
        writer.link("Return to report", f"../report.{extension}")
        writer.data("Registered reference and recorded value", excerpt)
        files[targets[reference]] = writer.document("Frozen report evidence", []).encode()
    files["manifest.json"] = _json(
        {
            "export_schema_version": version,
            "report_id": report["report_id"],
            "format": format,
            "source_digest": report["source"]["digest"],
            "files": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
        }
    ).encode()
    return files


def export_package(report: dict[str, Any], source: bytes, *, format: str) -> bytes:
    """Encode a verified saved version with readable, relative evidence citations."""
    if format not in {"html", "markdown"}:
        raise ValueError("Report export format must be html or markdown.")
    files = _package_files(report, source, format)
    if sum(len(raw) for raw in files.values()) > MAX_PACKAGE_BYTES:
        # Never hand out a package that offline reading would refuse.
        raise PackageTooLarge("The report package exceeds the portable package limit.")
    output = io.BytesIO()
    with ZipFile(output, "w", compression=ZIP_DEFLATED) as archive:
        for name, raw in files.items():
            # Deterministic packaging: repeated exports of a saved version are identical.
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = ZIP_DEFLATED
            archive.writestr(entry, raw)
    return output.getvalue()


# Re-derives the full saved report from a format-2 ``report.json`` and the exact
# packaged source bytes, verifying every digest; it raises ``ValueError`` otherwise.
EvidenceDeriver = Callable[[dict[str, Any], bytes], dict[str, Any]]


def read_package(
    package: bytes, derive: EvidenceDeriver | None = None
) -> tuple[dict[str, Any], bytes]:
    """Check package checksums in memory without extracting or executing files.

    Format 2 packages reference frozen evidence by digest and verify only with a
    ``derive`` callback that rebuilds it from the packaged source.
    """
    try:
        with ZipFile(io.BytesIO(package)) as archive:
            entries = archive.infolist()
            names = {entry.filename for entry in entries}
            if (
                len(names) != len(entries)
                or sum(entry.file_size for entry in entries) > MAX_PACKAGE_BYTES
                or any(entry.compress_type not in _ACCEPTED_COMPRESSION for entry in entries)
            ):
                raise ValueError
            manifest_raw = archive.read("manifest.json")
            manifest = json.loads(manifest_raw)
            version = manifest["export_schema_version"]
            if (
                type(version) is not int
                or version not in _READABLE_EXPORT_VERSIONS
                or manifest["format"] not in {"html", "markdown"}
            ):
                raise ValueError
            checksums = manifest["files"]
            if not isinstance(checksums, dict) or names != set(checksums) | {"manifest.json"}:
                raise ValueError
            files = {name: archive.read(name) for name in checksums}
            if any(
                hashlib.sha256(raw).hexdigest() != checksums[name] for name, raw in files.items()
            ):
                raise ValueError
            report = json.loads(files["report.json"])
            if version >= 2:
                if derive is None or not isinstance(report, dict):
                    raise ValueError
                report = derive(report, files["source.json"])
            extension = "html" if manifest["format"] == "html" else "md"
            expected = {"report.json", "facts.json", "source.json", f"report.{extension}"}
            expected.update(
                f"evidence/{index:04d}.{extension}"
                for index in range(1, len(report["references"]) + 1)
            )
            if (
                set(files) != expected
                or report["report_id"] != manifest["report_id"]
                or report["source"]["digest"] != manifest["source_digest"]
                or json.loads(files["facts.json"]) != report["facts"]
            ):
                raise ValueError
            # The export is deterministic: the whole package, including the rendered
            # report and every evidence page, must equal a fresh build of the same
            # saved version in its recorded format. Matching self-declared checksums
            # prove nothing here.
            if _package_files(report, files["source.json"], manifest["format"], version) != {
                **files,
                "manifest.json": manifest_raw,
            }:
                raise ValueError
            return report, files["source.json"]
    except (
        ValueError,
        KeyError,
        IndexError,
        TypeError,
        AttributeError,
        OverflowError,
        OSError,
        BadZipFile,
        LZMAError,
        RuntimeError,
        EOFError,
        ZlibError,
    ) as exc:
        raise ValueError("Report package is missing, altered or incompatible.") from exc
